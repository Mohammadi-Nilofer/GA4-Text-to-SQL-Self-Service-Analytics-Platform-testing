import re
from typing import Optional, Tuple
from google.cloud import bigquery
import pandas as pd

from config import CONFIG


FORBIDDEN_SQL_PATTERN = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|MERGE|TRUNCATE|GRANT|REVOKE|ATTACH|CALL|EXECUTE)\b",
    re.IGNORECASE,
)


class QueryValidationError(Exception):
    """Raised when generated SQL fails safety or dry-run checks."""


def is_safe_select_sql(sql: str) -> bool:
    cleaned = sql.strip().rstrip(";").strip()
    if not cleaned:
        return False
    if not re.match(r"^(SELECT|WITH)\b", cleaned, re.IGNORECASE):
        return False
    if FORBIDDEN_SQL_PATTERN.search(cleaned):
        return False
    return True


def get_bigquery_client(
    project_id: Optional[str] = None,
    service_account_info: Optional[dict] = None,
) -> bigquery.Client:
    if service_account_info:
        from google.oauth2 import service_account

        credentials = service_account.Credentials.from_service_account_info(
            service_account_info,
            scopes=["https://www.googleapis.com/auth/bigquery"],
        )
        return bigquery.Client(
            project=project_id or service_account_info.get("project_id"),
            credentials=credentials,
        )

    if project_id:
        return bigquery.Client(project=project_id)
    return bigquery.Client()


def dry_run_sql(
    client: bigquery.Client,
    sql: str,
    max_bytes: int = CONFIG.max_bytes_processed,
) -> int:
    """Validates SQL syntax and estimates bytes processed without running the full query."""
    cleaned_sql = sql.strip().rstrip(";")
    if not is_safe_select_sql(cleaned_sql):
        raise QueryValidationError("Only read-only SELECT or WITH queries are permitted.")

    job_config = bigquery.QueryJobConfig(
        dry_run=True,
        use_query_cache=False,
    )
    query_job = client.query(cleaned_sql, job_config=job_config)
    bytes_processed = int(query_job.total_bytes_processed or 0)

    if bytes_processed > max_bytes:
        gb_est = bytes_processed / 1_000_000_000
        gb_cap = max_bytes / 1_000_000_000
        raise QueryValidationError(
            f"Query would scan ~{gb_est:.2f} GB, which exceeds the {gb_cap:.2f} GB limit. "
            "Try narrowing the date range or asking for a specific metric."
        )

    return bytes_processed


def execute_sql_to_dataframe(client: bigquery.Client, sql: str) -> Tuple[pd.DataFrame, int]:
    """Runs dry-run validation first, then executes the query and returns (DataFrame, bytes_processed)."""
    cleaned_sql = sql.strip().rstrip(";")
    estimated_bytes = dry_run_sql(client, cleaned_sql)
    df = client.query(cleaned_sql).to_dataframe()
    return df, estimated_bytes

from dataclasses import dataclass


@dataclass(frozen=True)
class AppConfig:
    # Default to public GA4 sample data while awaiting analytics_368298858 access.
    # Update to your project/dataset or flattened view once access is granted.
    target_table: str = "bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*"

    # Maximum bytes allowed per BigQuery dry run (2 GB default)
    max_bytes_processed: int = 2_000_000_000

    # Primary and fallback LLM models routed via LiteLLM
    llm_model: str = "gemini/gemini-3.8-flash"
    fallback_llm_model: str = "gemini/gemini-3.1-pro-preview"

    # Governance & data caveats shown in UI
    caveats: tuple[str, ...] = (
        "Data reflects daily GA4 BigQuery exports and may have export lag (including late-arriving events).",
        "Counts and metrics may differ slightly from the GA4 web interface due to reporting thresholds, attribution, or filtering.",
        "Only aggregated web analytics data is queried—no personally identifiable information (PII) or raw user-level exports are returned.",
    )

    sample_prompts: tuple[str, ...] = (
        "What are the top 10 most frequent events in the last 30 days?",
        "How many daily events occurred over the last 14 days?",
        "What are the top 10 pages by event count?",
        "Show event counts broken down by device category.",
    )


SCHEMA_GUIDE = """
You are generating GoogleSQL (Standard SQL) for Google BigQuery on GA4 event export data.

Target table/view reference:
Use `{target_table}` in the FROM clause.

Typical GA4 `events_*` schema:
- `event_date` (STRING, format 'YYYYMMDD', e.g., '20210131')
- `event_timestamp` (INT64, microseconds since epoch)
- `event_name` (STRING)
- `user_pseudo_id` (STRING)
- `event_params` (REPEATED RECORD with `key` STRING and `value` RECORD containing `string_value`, `int_value`, `float_value`, `double_value`)
- `device.category` (STRING)
- `geo.country` (STRING)
- `traffic_source.source` (STRING), `traffic_source.medium` (STRING)

Helper pattern to extract an event parameter safely when querying `event_params`:
(SELECT ep.value.string_value FROM UNNEST(event_params) AS ep WHERE ep.key = 'page_location' LIMIT 1) AS page_location

Strict SQL Rules:
1. Return ONLY a single read-only SELECT or WITH query—never INSERT, UPDATE, DELETE, DROP, ALTER, CREATE, or MERGE.
2. Always include a date filter using `event_date` (or an explicit date range if requested).
3. Always include a reasonable `LIMIT` (e.g., `LIMIT 100`) on non-aggregated row listings or top-N rankings.
4. Never select or expose PII (emails, names, phone numbers, IP addresses, exact street addresses).
5. If a question cannot be answered from this GA4 schema, asks for PII, or requires data not present in GA4, respond with:
   OUT_OF_SCOPE: <short, clear explanation>
"""

CONFIG = AppConfig()

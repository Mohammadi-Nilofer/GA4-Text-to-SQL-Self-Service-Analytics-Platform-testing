import os
import re
from typing import Optional
from litellm import completion
import pandas as pd

from config import CONFIG, SCHEMA_GUIDE


def configure_llm_keys(
    gemini_api_key: Optional[str] = None,
    anthropic_api_key: Optional[str] = None,
) -> None:
    if gemini_api_key:
        os.environ["GEMINI_API_KEY"] = gemini_api_key
    if anthropic_api_key:
        os.environ["ANTHROPIC_API_KEY"] = anthropic_api_key


def _strip_code_fences(text: str) -> str:
    text = text.strip()
    match = re.search(r"```(?:sql)?\s*(.*?)\s*```", text, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return text


def generate_sql_from_question(
    question: str,
    target_table: str = CONFIG.target_table,
    model: str = CONFIG.llm_model,
    fallback_model: str = CONFIG.fallback_llm_model,
    previous_sql: Optional[str] = None,
    error_feedback: Optional[str] = None,
) -> str:
    """Translates a plain-English analytics question into BigQuery SQL or an OUT_OF_SCOPE message."""
    system_prompt = SCHEMA_GUIDE.format(target_table=target_table)

    user_parts = [f"Question: {question}"]
    if previous_sql and error_feedback:
        user_parts.append(
            f"Your previous SQL query was:\n{previous_sql}\n\n"
            f"It failed validation/execution with this error:\n{error_feedback}\n\n"
            "Please fix the SQL query while following all rules."
        )

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": "\n\n".join(user_parts)},
    ]

    try:
        resp = completion(model=model, messages=messages, temperature=0.1)
    except Exception:
        resp = completion(model=fallback_model, messages=messages, temperature=0.1)

    content = (resp.choices[0].message.content or "").strip()
    if content.upper().startswith("OUT_OF_SCOPE:"):
        return content.strip()
    return _strip_code_fences(content)


def summarize_results_in_plain_english(
    question: str,
    sql: str,
    df: pd.DataFrame,
    model: str = CONFIG.llm_model,
    fallback_model: str = CONFIG.fallback_llm_model,
) -> str:
    """Turns query results into a concise, plain-English answer grounded strictly in the returned rows."""
    if df.empty:
        return "No matching records were found for that question and time range."

    preview_csv = df.head(25).to_csv(index=False)
    row_count = len(df)

    messages = [
        {
            "role": "system",
            "content": (
                "You are a helpful analytics assistant explaining query results to non-technical staff. "
                "Answer clearly and concisely in plain English using ONLY the provided data. "
                "Do not invent numbers or extrapolate beyond the rows shown. "
                "Mention any important timeframe or row-count context briefly."
            ),
        },
        {
            "role": "user",
            "content": (
                f"User question: {question}\n"
                f"Total rows returned: {row_count}\n"
                f"SQL executed:\n{sql}\n\n"
                f"Data preview (CSV):\n{preview_csv}"
            ),
        },
    ]

    try:
        resp = completion(model=model, messages=messages, temperature=0.2)
    except Exception:
        resp = completion(model=fallback_model, messages=messages, temperature=0.2)

    return (resp.choices[0].message.content or "").strip()

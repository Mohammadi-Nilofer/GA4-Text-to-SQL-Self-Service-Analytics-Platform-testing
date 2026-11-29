import json
import os
import streamlit as st

from bq_service import QueryValidationError, execute_sql_to_dataframe, get_bigquery_client
from chart_service import build_auto_chart
from config import CONFIG
from llm_service import configure_llm_keys, generate_sql_from_question, summarize_results_in_plain_english


st.set_page_config(page_title="GA4 Text-to-SQL Analytics", layout="wide")


def _get_secret_or_env(key: str):
    try:
        if key in st.secrets:
            return st.secrets[key]
    except Exception:
        pass
    return os.environ.get(key)


def load_bigquery_client():
    gemini_key = _get_secret_or_env("GEMINI_API_KEY")
    anthropic_key = _get_secret_or_env("ANTHROPIC_API_KEY")
    bq_project = _get_secret_or_env("GCP_PROJECT_ID")
    raw_sa = _get_secret_or_env("GCP_SERVICE_ACCOUNT_JSON")

    sa_info = None
    if raw_sa:
        sa_info = json.loads(raw_sa) if isinstance(raw_sa, str) else dict(raw_sa)

    configure_llm_keys(gemini_api_key=gemini_key, anthropic_api_key=anthropic_key)
    return get_bigquery_client(project_id=bq_project, service_account_info=sa_info)


def run_question_pipeline(question: str, bq_client, target_table: str, model: str, show_chart: bool):
    with st.spinner("Translating question to SQL and validating query..."):
        sql = generate_sql_from_question(
            question=question,
            target_table=target_table,
            model=model,
        )

        if sql.upper().startswith("OUT_OF_SCOPE:"):
            reason = sql.split(":", 1)[1].strip()
            st.warning(f"**This question is outside what I can answer right now:** {reason}")
            st.caption("Try asking about event counts, top pages, daily trends, or device breakdowns.")
            return

        df = None
        estimated_bytes = 0
        last_error = None

        for attempt in range(2):
            try:
                df, estimated_bytes = execute_sql_to_dataframe(bq_client, sql)
                last_error = None
                break
            except Exception as exc:
                last_error = str(exc)
                if attempt == 0:
                    sql = generate_sql_from_question(
                        question=question,
                        target_table=target_table,
                        model=model,
                        previous_sql=sql,
                        error_feedback=last_error,
                    )
                    if sql.upper().startswith("OUT_OF_SCOPE:"):
                        reason = sql.split(":", 1)[1].strip()
                        st.warning(f"**This question is outside what I can answer right now:** {reason}")
                        return

        if last_error is not None or df is None:
            st.error("I couldn't run a safe or valid query for that question.")
            st.caption(f"Details: {last_error}")
            return

        if df.empty:
            st.info("The query ran successfully, but returned **0 rows** for that question and date range.")
            return

        answer_text = summarize_results_in_plain_english(
            question=question,
            sql=sql,
            df=df,
            model=model,
        )

    st.markdown("### Answer")
    st.write(answer_text)

    if show_chart:
        chart = build_auto_chart(df)
        if chart is not None:
            st.plotly_chart(chart, use_container_width=True)

    with st.expander("View Data Table, Generated SQL & Scan Estimate"):
        st.caption(f"Estimated scan: ~{estimated_bytes / 1_000_000:.2f} MB  |  Rows returned: {len(df)}")
        st.dataframe(df, use_container_width=True)
        st.code(sql, language="sql")


def main():
    st.title("Self-Service Website Analytics (Text-to-SQL)")
    st.write("Ask a plain-English question about website events and traffic.")

    with st.expander("Data Caveats & Governance Notes", expanded=False):
        for note in CONFIG.caveats:
            st.markdown(f"- {note}")

    with st.sidebar:
        st.header("Settings")
        target_table = st.text_input("BigQuery Table / View", value=CONFIG.target_table)
        model = st.text_input("LiteLLM Model", value=CONFIG.llm_model)
        show_chart = st.checkbox("Show automatic chart (when applicable)", value=True)

    st.markdown("**Sample Questions:**")
    cols = st.columns(2)
    selected_sample = None
    for idx, prompt in enumerate(CONFIG.sample_prompts):
        if cols[idx % 2].button(prompt, key=f"sample_{idx}", use_container_width=True):
            selected_sample = prompt

    user_question = st.chat_input("Ask a question about website analytics...")
    question_to_run = user_question or selected_sample

    if question_to_run:
        st.markdown(f"**Question:** {question_to_run}")
        try:
            bq_client = load_bigquery_client()
            run_question_pipeline(
                question=question_to_run,
                bq_client=bq_client,
                target_table=target_table,
                model=model,
                show_chart=show_chart,
            )
        except QueryValidationError as qve:
            st.warning(str(qve))
        except Exception as exc:
            st.error("Setup or connection issue while running the query.")
            st.caption(f"Details: {exc}")


if __name__ == "__main__":
    main()

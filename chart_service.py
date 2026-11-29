from typing import Optional
import pandas as pd
import plotly.express as px
from plotly.graph_objs import Figure


def build_auto_chart(df: pd.DataFrame) -> Optional[Figure]:
    """Creates a simple Plotly chart if df has 1 label/date column and >=1 numeric column."""
    if df is None or df.empty or len(df) < 2:
        return None

    numeric_cols = df.select_dtypes(include=["number"]).columns.tolist()
    non_numeric_cols = [c for c in df.columns if c not in numeric_cols]

    if not numeric_cols or not non_numeric_cols:
        return None

    x_col = non_numeric_cols[0]
    y_col = numeric_cols[0]

    if any(token in x_col.lower() for token in ("date", "day", "week", "month", "time")):
        df_sorted = df.sort_values(by=x_col)
        fig = px.line(df_sorted, x=x_col, y=y_col, title=f"{y_col} by {x_col}")
    else:
        fig = px.bar(df.head(20), x=x_col, y=y_col, title=f"{y_col} by {x_col}")

    fig.update_layout(margin=dict(l=20, r=20, t=45, b=20))
    return fig

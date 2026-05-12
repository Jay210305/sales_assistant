import json
from pathlib import Path
from datetime import datetime
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import pandas as pd

CHARTS_DIR = Path("charts")
CHARTS_DIR.mkdir(exist_ok=True)

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "generate_chart",
            "description": "Generate a chart (line, bar, pie, scatter, histogram, area, heatmap, boxplot).",
            "parameters": {
                "type": "object",
                "properties": {
                    "chart_type": {"type": "string"},
                    "x_col": {"type": "string"},
                    "y_col": {"type": "string"},
                    "title": {"type": "string"},
                    "group_by": {"type": "string"},
                    "agg_func": {"type": "string"},
                    "top_n": {"type": "integer"},
                    "sort": {"type": "boolean"},
                },
                "required": ["chart_type", "title"],
            },
        },
    }
]


def _apply_style(fig, ax):
    ax.set_facecolor("#1a1d27")
    ax.tick_params(colors="#c8ccd8")
    ax.title.set_color("white")


def _generate_chart(args: dict, df: pd.DataFrame | None) -> str:
    if df is None:
        return json.dumps({"error": "No file loaded."})
    chart_type = args.get("chart_type", "bar")
    x_col = args.get("x_col")
    y_col = args.get("y_col")
    title = args.get("title", "Chart")
    group_by = args.get("group_by")
    agg_func = args.get("agg_func", "sum")
    top_n = args.get("top_n")

    plot_df = df.copy()
    if group_by and y_col:
        plot_df = plot_df.groupby(group_by)[y_col].agg(agg_func).reset_index()
        x_col = group_by

    try:
        fig, ax = plt.subplots(figsize=(10, 6))
        _apply_style(fig, ax)

        if chart_type == "bar":
            x = plot_df[x_col].astype(str)
            y = plot_df[y_col]
            bars = ax.bar(x, y, color="#5b8dee")
        elif chart_type == "line":
            y = plot_df[y_col]
            ax.plot(range(len(plot_df)), y, marker="o", color="#5b8dee")
            if x_col: plt.xticks(range(len(plot_df)), plot_df[x_col].astype(str), rotation=40)
        elif chart_type == "pie":
            ax.pie(plot_df[y_col], labels=plot_df[x_col].astype(str), autopct="%1.1f%%")
        elif chart_type == "scatter":
            ax.scatter(plot_df[x_col], plot_df[y_col], color="#5b8dee")
        elif chart_type == "histogram":
            col = y_col or x_col
            ax.hist(plot_df[col].dropna(), bins=25, color="#5b8dee")
        elif chart_type == "area":
            y = plot_df[y_col]
            ax.fill_between(range(len(plot_df)), y, alpha=0.3, color="#5b8dee")
            ax.plot(range(len(plot_df)), y, color="#5b8dee")
        elif chart_type == "heatmap":
            import seaborn as sns
            if "value" in df.columns and x_col and y_col:
                pivot = df.pivot_table(index=y_col, columns=x_col, values="value", aggfunc="mean").fillna(0)
                sns.heatmap(pivot, ax=ax, cmap="viridis")
            else:
                sns.histplot(x=df[x_col], y=df[y_col], ax=ax, cmap="viridis")
        elif chart_type == "boxplot":
            import seaborn as sns
            sns.boxplot(x=plot_df[x_col] if x_col else None, y=plot_df[y_col], ax=ax)

        ax.set_title(title)
        plt.tight_layout()

        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:19]
        filename = f"chart_{ts}.png"
        filepath = CHARTS_DIR / filename
        plt.savefig(filepath, dpi=140, bbox_inches="tight", facecolor=fig.get_facecolor())
        plt.close(fig)
        return json.dumps({"chart_file": filename, "success": True})
    except Exception as e:
        plt.close("all")
        return json.dumps({"error": str(e)})


FN_MAP = {"generate_chart": _generate_chart}

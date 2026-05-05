"""
tools.py — Tool implementations for the Sales AI Assistant.
Each tool is callable by the LLM via function calling.
"""

import json
import pandas as pd
import matplotlib
matplotlib.use("Agg")  # non-interactive backend for server use
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
from matplotlib.figure import Figure
from matplotlib.axes import Axes
from pathlib import Path
from datetime import datetime

CHARTS_DIR = Path("charts")
CHARTS_DIR.mkdir(exist_ok=True)

# ─────────────────────────────────────────────
#  Tool schema definitions (OpenAI format)
# ─────────────────────────────────────────────

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "analyze_data",
            "description": (
                "Analyze the loaded sales DataFrame. Use this to compute statistics, "
                "aggregations, group-bys, filters, rankings, correlations, or totals. "
                "Always call this before generate_chart when you need to verify columns exist."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "operation": {
                        "type": "string",
                        "enum": ["summary", "group_by", "filter", "top_n", "correlation", "custom"],
                        "description": (
                            "summary: overview of columns, dtypes, nulls, and numeric stats. "
                            "group_by: aggregate by a column. "
                            "filter: filter rows by a condition. "
                            "top_n: get top or bottom N rows by a column. "
                            "correlation: numeric column correlation matrix. "
                            "custom: run a safe pandas expression."
                        ),
                    },
                    "params": {
                        "type": "object",
                        "description": (
                            "Parameters for the chosen operation:\n"
                            "- group_by: {\"by\": \"col\", \"agg\": {\"sales_col\": \"sum\"}}\n"
                            "- filter: {\"column\": \"col\", \"operator\": \">\", \"value\": 100}\n"
                            "- top_n: {\"by\": \"col\", \"n\": 10, \"ascending\": false}\n"
                            "- custom: {\"code\": \"df['col'].value_counts()\"}"
                        ),
                    },
                },
                "required": ["operation"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "generate_chart",
            "description": (
                "Generate a chart from the sales data and save it as a PNG. "
                "Returns the filename so it is displayed in the UI. "
                "Use group_by + agg_func to aggregate before plotting when needed."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "chart_type": {
                        "type": "string",
                        "enum": ["bar", "line", "pie", "scatter", "histogram", "area"],
                    },
                    "x_col": {"type": "string", "description": "Column for X axis"},
                    "y_col": {"type": "string", "description": "Column for Y axis (or value column for pie)"},
                    "title": {"type": "string", "description": "Chart title"},
                    "group_by": {
                        "type": "string",
                        "description": "Group the data by this column before plotting (replaces x_col after grouping)",
                    },
                    "agg_func": {
                        "type": "string",
                        "enum": ["sum", "mean", "count", "max", "min"],
                        "description": "Aggregation function applied to y_col when group_by is used",
                    },
                    "top_n": {
                        "type": "integer",
                        "description": "Keep only the top N values after aggregation",
                    },
                    "sort": {
                        "type": "boolean",
                        "description": "Sort bars/lines descending by y value (default true for bar)",
                    },
                },
                "required": ["chart_type", "title"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_files",
            "description": (
                "Search for files in the project directory by name pattern or extension. "
                "Useful to discover available reports, exports, or documents."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {
                        "type": "string",
                        "description": "Glob pattern, e.g. '*.xlsx', 'sales_*', '*.pdf', 'report*'",
                    },
                    "directory": {
                        "type": "string",
                        "description": "Directory to search in. Defaults to project root '.'",
                    },
                    "recursive": {
                        "type": "boolean",
                        "description": "Search subdirectories recursively (default: true)",
                    },
                },
                "required": ["pattern"],
            },
        },
    },
]


# ─────────────────────────────────────────────
#  Dispatcher
# ─────────────────────────────────────────────

def execute_tool(name: str, args: dict, df: pd.DataFrame | None = None) -> str:
    """Route a tool call to the correct implementation."""
    try:
        if name == "analyze_data":
            return _analyze_data(args, df)
        elif name == "generate_chart":
            return _generate_chart(args, df)
        elif name == "search_files":
            return _search_files(args)
        else:
            return json.dumps({"error": f"Unknown tool: {name}"})
    except Exception as e:
        return json.dumps({"error": f"Tool '{name}' raised an exception: {str(e)}"})


# ─────────────────────────────────────────────
#  analyze_data
# ─────────────────────────────────────────────

def _analyze_data(args: dict, df: pd.DataFrame | None) -> str:
    if df is None:
        return json.dumps({"error": "No file loaded. Ask the user to upload a file first."})

    op = args.get("operation", "summary")
    params = args.get("params", {})

    try:
        if op == "summary":
            result = {
                "rows": int(df.shape[0]),
                "columns": int(df.shape[1]),
                "column_types": df.dtypes.astype(str).to_dict(),
                "null_counts": df.isnull().sum().to_dict(),
                "numeric_summary": df.describe().round(2).to_dict(),
                "sample_rows": df.head(3).to_dict(orient="records"),
            }
            return json.dumps(result, default=str)

        elif op == "group_by":
            by = params.get("by")
            agg = params.get("agg", {})
            if not by or not agg:
                return json.dumps({"error": "group_by requires 'by' (column name) and 'agg' (dict)"})
            result_df = df.groupby(by).agg(agg).round(2).reset_index()
            return result_df.to_json(orient="records", default_handler=str)

        elif op == "filter":
            col = params.get("column")
            op_str = params.get("operator", "==")
            val = params.get("value")
            if op_str == "contains":
                filtered = df[df[col].astype(str).str.contains(str(val), case=False, na=False)]
            else:
                filtered = df.query(f"`{col}` {op_str} @val", local_dict={"val": val})
            return json.dumps({
                "matched_rows": int(len(filtered)),
                "data": filtered.head(20).to_dict(orient="records"),
            }, default=str)

        elif op == "top_n":
            by = params.get("by")
            n = int(params.get("n", 10))
            ascending = params.get("ascending", False)
            result_df = df.nsmallest(n, by) if ascending else df.nlargest(n, by)
            return result_df.to_json(orient="records", default_handler=str)

        elif op == "correlation":
            numeric_df = df.select_dtypes(include="number")
            return numeric_df.corr().round(3).to_json()

        elif op == "custom":
            code = params.get("code", "")
            # Restricted eval — only pandas ops on df
            result = eval(code, {"__builtins__": {}}, {"df": df, "pd": pd})
            if isinstance(result, pd.DataFrame):
                return result.head(30).to_json(orient="records", default_handler=str)
            elif isinstance(result, pd.Series):
                return result.head(30).to_json(default_handler=str)
            return json.dumps({"result": str(result)})

        else:
            return json.dumps({"error": f"Unknown operation: {op}"})

    except Exception as e:
        return json.dumps({"error": str(e)})


# ─────────────────────────────────────────────
#  generate_chart
# ─────────────────────────────────────────────

# Dark theme palette
_BG_DARK = "#0f1117"
_BG_PANEL = "#1a1d27"
_ACCENT = "#5b8dee"
_COLORS = ["#5b8dee", "#43c59e", "#f4a642", "#e05c6b", "#a78bfa", "#38bdf8", "#fb923c"]
_GRID_COLOR = "#2a2d3a"
_TEXT_COLOR = "#c8ccd8"


def _apply_dark_theme(fig: Figure, ax: Axes) -> None:
    fig.patch.set_facecolor(_BG_DARK)
    ax.set_facecolor(_BG_PANEL)
    ax.tick_params(colors=_TEXT_COLOR, labelsize=9)
    ax.xaxis.label.set_color(_TEXT_COLOR)
    ax.yaxis.label.set_color(_TEXT_COLOR)
    ax.title.set_color("white")
    for spine in ax.spines.values():
        spine.set_edgecolor(_GRID_COLOR)
    ax.yaxis.grid(True, color=_GRID_COLOR, linewidth=0.7, linestyle="--", alpha=0.6)
    ax.set_axisbelow(True)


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
    do_sort = args.get("sort", chart_type == "bar")

    try:
        plot_df = df.copy()

        # Aggregate if group_by is requested
        if group_by and y_col:
            agg_map = {"sum": "sum", "mean": "mean", "count": "count", "max": "max", "min": "min"}
            plot_df = (
                plot_df.groupby(group_by)[y_col]
                .agg(agg_map.get(agg_func, "sum"))
                .reset_index()
            )
            x_col = group_by

        # Validate columns
        if x_col and x_col not in plot_df.columns:
            return json.dumps({"error": f"Column '{x_col}' not found. Available: {plot_df.columns.tolist()}"})
        if y_col and y_col not in plot_df.columns:
            return json.dumps({"error": f"Column '{y_col}' not found. Available: {plot_df.columns.tolist()}"})

        # Sort & trim
        if do_sort and x_col and y_col and chart_type not in ("pie", "scatter"):
            plot_df = plot_df.sort_values(y_col, ascending=(chart_type == "line"))
        if top_n and x_col and y_col:
            plot_df = plot_df.tail(top_n) if chart_type == "line" else plot_df.nlargest(top_n, y_col)

        fig, ax = plt.subplots(figsize=(11, 6))
        _apply_dark_theme(fig, ax)

        x_vals = plot_df[x_col].astype(str) if x_col else None
        y_vals = plot_df[y_col] if y_col else None

        # Ensure x_vals is present for bar charts (avoids passing None to ax.bar)
        if chart_type == "bar" and y_vals is not None and x_vals is not None:
            bars = ax.bar(x_vals, y_vals, color=_COLORS[0], alpha=0.88, width=0.65, zorder=3)
            # Value labels on bars
            for bar in bars:
                h = bar.get_height()
                ax.text(
                    bar.get_x() + bar.get_width() / 2,
                    h * 1.01,
                    f"{h:,.0f}",
                    ha="center", va="bottom", fontsize=8, color=_TEXT_COLOR,
                )
            plt.xticks(rotation=40, ha="right", color=_TEXT_COLOR, fontsize=8)

        elif chart_type == "line":
            # Use integer x positions for plotting to avoid passing None to ax.plot when x_col is absent
            if y_vals is None:
                raise ValueError("y_col is required for line charts")
            ax.plot(range(len(plot_df)), y_vals, color=_COLORS[0], linewidth=2.5, marker="o", markersize=5, zorder=3)
            ax.fill_between(range(len(plot_df)), y_vals, alpha=0.12, color=_COLORS[0])
            plt.xticks(range(len(plot_df)), x_vals, rotation=40, ha="right", color=_TEXT_COLOR, fontsize=8)

        elif chart_type == "area":
            if y_vals is None:
                raise ValueError("y_col is required for area charts")
            ax.fill_between(range(len(plot_df)), y_vals, alpha=0.3, color=_COLORS[0])
            ax.plot(range(len(plot_df)), y_vals, color=_COLORS[0], linewidth=2.5)
            plt.xticks(range(len(plot_df)), x_vals, rotation=40, ha="right", color=_TEXT_COLOR, fontsize=8)

        elif chart_type == "pie":
            if y_vals is None:
                raise ValueError("y_col is required for pie charts")
            pie_result = ax.pie(
                y_vals,
                labels=x_vals,
                autopct="%1.1f%%",
                colors=_COLORS[: len(plot_df)],
                startangle=140,
                wedgeprops={"edgecolor": _BG_DARK, "linewidth": 1.5},
            )
            _, texts = pie_result[:2]
            autotexts = pie_result[2] if len(pie_result) > 2 else []
            for t in texts:
                t.set_color(_TEXT_COLOR)
                t.set_fontsize(9)
            for at in autotexts:
                at.set_color("white")
                at.set_fontsize(8)

        elif chart_type == "scatter":
            ax.scatter(plot_df[x_col], plot_df[y_col], color=_COLORS[0], alpha=0.75, s=55, zorder=3)
            if x_col:
                ax.set_xlabel(str(x_col), color=_TEXT_COLOR)

        elif chart_type == "histogram":
            col = y_col or x_col
            ax.hist(plot_df[col].dropna(), bins=25, color=_COLORS[0], alpha=0.85, edgecolor=_BG_DARK, zorder=3)

        ax.set_title(title, fontsize=14, fontweight="bold", color="white", pad=16)
        if y_col and chart_type not in ("pie",):
            ax.set_ylabel(y_col, color=_TEXT_COLOR)
            ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))

        plt.tight_layout(pad=1.5)

        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:19]
        filename = f"chart_{ts}.png"
        filepath = CHARTS_DIR / filename
        plt.savefig(filepath, dpi=140, bbox_inches="tight", facecolor=fig.get_facecolor())
        plt.close(fig)

        return json.dumps({"chart_file": filename, "success": True})

    except Exception as e:
        plt.close("all")
        return json.dumps({"error": str(e)})


# ─────────────────────────────────────────────
#  search_files
# ─────────────────────────────────────────────

def _search_files(args: dict) -> str:
    pattern = args.get("pattern", "*")
    directory = args.get("directory", ".")
    recursive = args.get("recursive", True)

    try:
        base = Path(directory).resolve()
        if not base.exists():
            return json.dumps({"error": f"Directory '{directory}' does not exist."})

        matches = list(base.rglob(pattern) if recursive else base.glob(pattern))
        # Exclude hidden, __pycache__, .git
        matches = [
            f for f in matches
            if f.is_file()
            and not any(part.startswith(".") or part == "__pycache__" for part in f.parts)
        ][:60]

        results = []
        for f in sorted(matches, key=lambda x: x.stat().st_mtime, reverse=True):
            stat = f.stat()
            results.append({
                "path": str(f.relative_to(base)),
                "name": f.name,
                "size_kb": round(stat.st_size / 1024, 2),
                "modified": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M"),
            })

        return json.dumps({"files": results, "total_found": len(results), "directory": str(base)})

    except Exception as e:
        return json.dumps({"error": str(e)})
import json
from pathlib import Path
import pandas as pd


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "load_file",
            "description": "Load a CSV or Excel file.",
            "parameters": {"type": "object", "properties": {"filepath": {"type": "string"}}, "required": ["filepath"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_schema",
            "description": "Discover column names, types, and null counts from loaded data.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_sample",
            "description": "Preview the first N rows of the dataset.",
            "parameters": {"type": "object", "properties": {"n": {"type": "integer"}}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_query",
            "description": "Filter, group, aggregate, or compute any metric from the data.",
            "parameters": {"type": "object", "properties": {"query_str": {"type": "string"}, "group_by": {"type": "string"}, "agg_col": {"type": "string"}, "agg_func": {"type": "string"}}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_kpis",
            "description": "Compute top-level KPIs automatically (total revenue, units, etc).",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "detect_datetime_column",
            "description": "Identify and parse date/time columns for time-series analysis.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "summarize_insights",
            "description": "Generate a short business-focused summary from query results or chart data.",
            "parameters": {"type": "object", "properties": {"data": {"type": "string"}}, "required": ["data"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_columns",
            "description": "Return the list of columns with their types.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_top_n",
            "description": "Get the top or bottom N values by a metric and dimension.",
            "parameters": {"type": "object", "properties": {"dimension": {"type": "string"}, "metric": {"type": "string"}, "n": {"type": "integer"}, "ascending": {"type": "boolean"}}, "required": ["dimension", "metric"]},
        },
    },
]


def _load_file(args: dict):
    filepath = args.get("filepath")
    if not filepath:
        return json.dumps({"error": "filepath is required."})
    try:
        p = Path(filepath)
        if not p.exists():
            return json.dumps({"error": f"File '{filepath}' not found."})
        if p.suffix.lower() == ".csv":
            df = pd.read_csv(p)
        else:
            df = pd.read_excel(p)
        return json.dumps({"success": True, "rows": int(df.shape[0]), "columns": df.columns.tolist()})
    except Exception as e:
        return json.dumps({"error": str(e)})


def _get_schema(args, df):
    if df is None:
        return json.dumps({"error": "No file loaded."})
    return json.dumps({"rows": int(df.shape[0]), "columns": int(df.shape[1]), "types": df.dtypes.astype(str).to_dict(), "null_counts": df.isnull().sum().to_dict()})


def _get_sample(args: dict, df):
    if df is None:
        return json.dumps({"error": "No file loaded."})
    n = int(args.get("n", 5))
    return df.head(n).to_json(orient="records", default_handler=str)


def _run_query(args: dict, df):
    if df is None:
        return json.dumps({"error": "No file loaded."})
    res = df.copy()
    qs = args.get("query_str")
    if qs:
        try:
            res = res.query(qs)
        except Exception as e:
            return json.dumps({"error": f"Query error: {e}"})
    gb = args.get("group_by")
    ac = args.get("agg_col")
    if gb and ac:
        try:
            res = res.groupby(gb)[ac].agg(args.get("agg_func", "sum")).reset_index()
        except Exception as e:
            return json.dumps({"error": str(e)})
    return res.head(500).to_json(orient="records", default_handler=str)


def _get_kpis(args, df):
    if df is None:
        return json.dumps({"error": "No file loaded."})
    nums = df.select_dtypes(include="number")
    kpis = {}
    for col in nums.columns:
        kpis[col] = {"total": float(nums[col].sum()), "avg": float(nums[col].mean())}
    return json.dumps(kpis)


def _detect_datetime_column(args, df):
    if df is None:
        return json.dumps({"error": "No file loaded."})
    date_cols = df.select_dtypes(include=["datetime64"]).columns.tolist()
    if not date_cols:
        for c in df.select_dtypes(include=["object", "string", "category"]).columns:
            try:
                pd.to_datetime(df[c])
                date_cols.append(c)
                break
            except Exception:
                continue
    return json.dumps({"datetime_columns": date_cols})


def _summarize_insights(args):
    data = args.get("data", "")
    return json.dumps({"summary": f"Provide a concise business summary for: {data}"})


def _list_columns(args, df):
    if df is None:
        return json.dumps({"error": "No file loaded."})
    return json.dumps({"columns": df.dtypes.astype(str).to_dict()})


def _get_top_n(args: dict, df):
    if df is None:
        return json.dumps({"error": "No file loaded."})
    dim = args.get("dimension")
    met = args.get("metric")
    n = int(args.get("n", 10))
    asc = bool(args.get("ascending", False))
    if not dim or not met:
        return json.dumps({"error": "dimension and metric required."})
    try:
        agg = df.groupby(dim)[met].sum().reset_index()
        top = agg.nsmallest(n, met) if asc else agg.nlargest(n, met)
        return top.to_json(orient="records", default_handler=str)
    except Exception as e:
        return json.dumps({"error": str(e)})


# Mapping of function names to callables
FN_MAP = {
    "load_file": _load_file,
    "get_schema": _get_schema,
    "get_sample": _get_sample,
    "run_query": _run_query,
    "get_kpis": _get_kpis,
    "detect_datetime_column": _detect_datetime_column,
    "summarize_insights": _summarize_insights,
    "list_columns": _list_columns,
    "get_top_n": _get_top_n,
}

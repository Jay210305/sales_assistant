"""
main.py — FastAPI backend for the Sales AI Assistant.

Endpoints:
    GET  /                → serves the web UI
    GET  /models          → lists models loaded in LM Studio
    POST /upload          → parse an Excel / CSV file
    GET  /data-info       → current loaded file metadata
    POST /chat            → run one chat turn with the LLM
    GET  /charts/{name}   → serve a generated chart image
"""

import json
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from llm import chat_with_tools, list_loaded_models

# ── App setup ──────────────────────────────────────────────────────────────────

app = FastAPI(title="Sales AI Assistant", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = Path("uploads")
CHARTS_DIR = Path("charts")
UPLOAD_DIR.mkdir(exist_ok=True)
CHARTS_DIR.mkdir(exist_ok=True)

# ── In-memory state (single user; extend with sessions for multi-user) ─────────
_state: dict[str, Any] = {
    "df": None,
    "filename": None,
    "columns": [],
    "shape": None,
    "dtypes": {},
}

# ── Static files ───────────────────────────────────────────────────────────────

app.mount("/charts", StaticFiles(directory=str(CHARTS_DIR)), name="charts")
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/", include_in_schema=False)
async def root():
    return FileResponse("static/index.html")


# ── Models endpoint ────────────────────────────────────────────────────────────

@app.get("/models")
async def get_models():
    models = await list_loaded_models()
    return {"models": models}


# ── File upload ────────────────────────────────────────────────────────────────

ALLOWED_EXTENSIONS = {".xlsx", ".xls", ".csv"}


@app.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(400, f"Unsupported file type '{ext}'. Use .xlsx, .xls, or .csv")

    dest = UPLOAD_DIR / file.filename
    content = await file.read()
    dest.write_bytes(content)

    try:
        if ext == ".csv":
            df = pd.read_csv(dest)
        else:
            df = pd.read_excel(dest)
    except Exception as exc:
        raise HTTPException(400, f"Could not read file: {exc}") from exc

    _state["df"] = df
    _state["filename"] = file.filename
    _state["columns"] = df.columns.tolist()
    _state["shape"] = df.shape
    _state["dtypes"] = df.dtypes.astype(str).to_dict()

    preview = df.head(5).to_dict(orient="records")

    return {
        "success": True,
        "filename": file.filename,
        "rows": int(df.shape[0]),
        "columns": df.columns.tolist(),
        "dtypes": _state["dtypes"],
        "preview": preview,
    }


# ── Data info ──────────────────────────────────────────────────────────────────

@app.get("/data-info")
async def data_info():
    if _state["df"] is None:
        return {"loaded": False}
    return {
        "loaded": True,
        "filename": _state["filename"],
        "rows": int(_state["shape"][0]),
        "columns": _state["columns"],
        "dtypes": _state["dtypes"],
    }


# ── Chat ───────────────────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    message: str
    history: list[dict] = []


@app.post("/chat")
async def chat(req: ChatRequest):
    df = _state["df"]

    if df is not None:
        data_context = (
            f"Loaded file: '{_state['filename']}' — "
            f"{_state['shape'][0]:,} rows × {_state['shape'][1]} columns. "
            f"Columns: {', '.join(_state['columns'])}. "
            f"Column types: {json.dumps(_state['dtypes'])}."
        )
    else:
        data_context = "No file is loaded yet. Remind the user to upload an Excel or CSV file."

    system = f"""You are a professional sales data analyst AI assistant. 
You have access to three tools:
  • analyze_data — compute statistics, aggregations, filters, rankings, correlations
  • generate_chart — create bar, line, pie, scatter, histogram, or area charts  
  • search_files — find files in the project directory

Current data context:
{data_context}

Guidelines:
- Always use analyze_data first if you are unsure about column names or data shape.
- Use generate_chart to produce visuals when the user asks for a graph or chart.
- After every tool result, explain the findings clearly in plain language.
- Format numbers with thousand separators when presenting totals.
- If a tool returns an error, explain what went wrong and suggest a fix.
- Do NOT invent data or numbers. Always derive answers from the tool results."""

    result = await chat_with_tools(
        system=system,
        history=req.history,
        message=req.message,
        df=df,
    )

    return JSONResponse(content=result)
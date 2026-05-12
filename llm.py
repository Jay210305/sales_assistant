"""
llm.py — LM Studio client with agentic tool-call loop.

LM Studio exposes an OpenAI-compatible API at http://localhost:1234/v1
Mistral Nemo supports function calling in OpenAI format.
"""

import json
import httpx
import pandas as pd
from tools import execute_tool, TOOL_DEFINITIONS

# ── Configuration ──────────────────────────────────────────────────────────────
LM_STUDIO_BASE = "http://localhost:1234/v1"
CHAT_ENDPOINT = f"{LM_STUDIO_BASE}/chat/completions"

# Set this to the exact model ID shown in LM Studio → "My Models"
# Common values: "mistral-nemo-instruct-2407", "bartowski/Mistral-Nemo-Instruct-2407-GGUF"
MODEL_ID = "mistralai/mistral-nemo-instruct-2407"

MAX_TOOL_ITERATIONS = 6   # safety cap on the agentic loop
REQUEST_TIMEOUT = 180     # seconds — adjust if your GPU is slow

SYSTEM_PROMPT = open("system_prompt.txt").read()  # initial system prompt for the agent

# ── Main entry point ────────────────────────────────────────────────────────────

async def chat_with_tools(
    system: str,
    history: list[dict],
    message: str,
    df: pd.DataFrame | None = None,
) -> dict:
    """
    Run one user turn through the LLM with full tool-use loop.

    Returns:
        {
            "reply":  str,           # final assistant text
            "charts": list[str],     # chart filenames generated this turn
            "error":  str | None,    # error message if something failed
        }
    """
    messages = [{"role": "system", "content": system}]
    messages.extend(history)
    messages.append({"role": "user", "content": message})

    charts_generated: list[str] = []

    async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
        for iteration in range(MAX_TOOL_ITERATIONS):
            payload = {
                "model": MODEL_ID,
                "messages": messages,
                "tools": TOOL_DEFINITIONS,
                "tool_choice": "auto",
                "temperature": 0.25,
                "max_tokens": 2048,
            }

            try:
                resp = await client.post(CHAT_ENDPOINT, json=payload)
                resp.raise_for_status()
            except httpx.ConnectError:
                return {
                    "reply": "",
                    "charts": charts_generated,
                    "error": (
                        "Cannot connect to LM Studio at http://localhost:1234. "
                        "Make sure LM Studio is running and the local server is started."
                    ),
                }
            except httpx.HTTPStatusError as e:
                return {
                    "reply": "",
                    "charts": charts_generated,
                    "error": f"LM Studio returned HTTP {e.response.status_code}: {e.response.text[:300]}",
                }

            data = resp.json()
            choice = data["choices"][0]
            assistant_msg = choice["message"]
            finish_reason = choice.get("finish_reason", "stop")

            # Append assistant message to history
            messages.append(assistant_msg)

            # ── Tool calls requested ────────────────────────────────────────────
            if finish_reason == "tool_calls" and assistant_msg.get("tool_calls"):
                for tc in assistant_msg["tool_calls"]:
                    fn_name = tc["function"]["name"]
                    try:
                        fn_args = json.loads(tc["function"]["arguments"])
                    except json.JSONDecodeError:
                        fn_args = {}

                    tool_result_str = execute_tool(fn_name, fn_args, df)

                    # Track any charts that were generated
                    try:
                        res_data = json.loads(tool_result_str)
                        if isinstance(res_data, dict) and "chart_file" in res_data:
                            charts_generated.append(res_data["chart_file"])
                    except (json.JSONDecodeError, TypeError):
                        pass

                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "content": tool_result_str,
                    })
                # Loop again so the LLM can reason over the tool results

            # ── Final text response ─────────────────────────────────────────────
            else:
                reply_text = assistant_msg.get("content") or ""
                return {
                    "reply": reply_text,
                    "charts": charts_generated,
                    "error": None,
                }

    # Reached max iterations without a final text response
    return {
        "reply": "I ran too many tool calls without reaching a conclusion. Please try a more specific question.",
        "charts": charts_generated,
        "error": None,
    }


# ── Model list helper ───────────────────────────────────────────────────────────

async def list_loaded_models() -> list[str]:
    """Return model IDs currently loaded in LM Studio."""
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(f"{LM_STUDIO_BASE}/models")
            resp.raise_for_status()
            data = resp.json()
            return [m["id"] for m in data.get("data", [])]
    except Exception:
        return []
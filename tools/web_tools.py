import json

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_web",
            "description": "Search the web for knowledge retrieval (simulated).",
            "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
        }
    }
]


def _search_web(args: dict) -> str:
    q = args.get("query")
    if not q:
        return json.dumps({"error": "query is required"})
    # NOTE: This is a simulated search. Integrate Bing/Google/API for real results.
    return json.dumps({"query": q, "results": [f"Simulated result explaining: {q}"]})


FN_MAP = {"search_web": _search_web}

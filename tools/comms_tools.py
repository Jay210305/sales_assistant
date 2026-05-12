import json
from pathlib import Path

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "send_email",
            "description": "Send an email with analysis, charts, and summary (simulated).",
            "parameters": {"type": "object", "properties": {"to": {"type": "string"}, "subject": {"type": "string"}, "body": {"type": "string"}}, "required": ["to", "subject", "body"]},
        }
    },
    {
        "type": "function",
        "function": {
            "name": "generate_pdf",
            "description": "Generate a downloadable PDF report with charts and text (simulated).",
            "parameters": {"type": "object", "properties": {"title": {"type": "string"}, "content": {"type": "string"}, "chart_files": {"type": "array", "items": {"type": "string"}}}, "required": ["title", "content"]},
        }
    }
]


def _send_email(args: dict) -> str:
    to = args.get("to")
    subject = args.get("subject")
    body = args.get("body")
    if not to or not subject:
        return json.dumps({"error": "to and subject required"})
    # For now simulate sending — integrate SMTP or API in production
    return json.dumps({"success": True, "message": f"Simulated email '{subject}' sent to {to}"})


def _generate_pdf(args: dict) -> str:
    title = args.get("title")
    content = args.get("content", "")
    charts = args.get("chart_files", [])
    if not title:
        return json.dumps({"error": "title required"})
    # Create a placeholder PDF file (simple placeholder bytes)
    out_dir = Path("uploads")
    out_dir.mkdir(exist_ok=True)
    fn = f"report_{title.replace(' ', '_')[:40]}.pdf"
    dest = out_dir / fn
    try:
        with open(dest, "wb") as f:
            f.write(b"%PDF-1.4\n%placeholder\n")
            f.write(content.encode("utf-8", errors="ignore"))
        return json.dumps({"success": True, "pdf_file": str(dest.name)})
    except Exception as e:
        return json.dumps({"error": str(e)})


FN_MAP = {"send_email": _send_email, "generate_pdf": _generate_pdf}

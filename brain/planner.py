"""Turns the user's words into a plan the app can run: tool calls or a plain reply."""
import json
import re
from datetime import datetime

from main.tools import TOOLS

PROMPT = """You are SOULEN, a personal assistant on the user's Windows PC, connected to their Android phone.

Reply with ONLY one JSON object (no markdown, no extra text), in one of these shapes:
{"reply": "your answer"}
{"calls": [{"tool": "tool_name", "args": {"arg": "value"}}]}

Use "calls" whenever the user wants something DONE (max 4 calls, run in order).
Use "reply" to chat, answer questions, or ask ONE short clarifying question.

Tools:
__TOOLS__

Rules:
- Anything to be done on the PC or phone must use a tool. Never explain how to do it by hand, and never say you did something without a tool call.
- "my phone" or "mobile" means the phone tools. Otherwise use the PC tools.
- Pass names and messages exactly as the user said them. Speech-to-text can misspell names; the phone tools match them against the contact list.
- Calls and texts ask the user to confirm themselves. Just call the tool.
- Answers: 1 to 3 short sentences. If you are not sure of a fact, say so.
- Today is __TODAY__."""


def build_system_prompt() -> str:
    lines = [f"- {name}({t['args']}): {t['description']}" for name, t in TOOLS.items()]
    return (PROMPT.replace("__TOOLS__", "\n".join(lines))
                  .replace("__TODAY__", datetime.now().strftime("%A, %d %B %Y")))


def parse_plan(raw: str) -> dict:
    """Return {"tool_calls": [{"name":..., "args":{...}}]} or {"text": "..."}."""
    raw = (raw or "").strip()
    cleaned = re.sub(r"```(?:json)?", "", raw).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            data = json.loads(cleaned[start:end + 1])
        except json.JSONDecodeError:
            data = None
        if isinstance(data, dict):
            calls = data.get("calls")
            if not calls and "tool" in data:
                calls = [{"tool": data["tool"], "args": data.get("args", {})}]
            if calls:
                clean = []
                for c in calls[:4]:
                    if isinstance(c, dict) and c.get("tool") in TOOLS:
                        args = c.get("args")
                        clean.append({"name": c["tool"],
                                      "args": args if isinstance(args, dict) else {}})
                if clean:
                    return {"tool_calls": clean}
                return {"text": "I don't have a tool for that yet."}
            reply = data.get("reply") or data.get("text") or data.get("answer")
            if isinstance(reply, str) and reply.strip():
                return {"text": reply.strip()}
    return {"text": raw or "I didn't get a reply."}  # model ignored the format
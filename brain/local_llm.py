"""Local offline brain via Ollama. No internet, no API keys."""
import json
import os
import urllib.error
import urllib.request

from brain.planner import build_system_prompt, parse_plan

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434/api/chat")


def _chat_messages(messages: list[dict]) -> list[dict]:
    chat = [{"role": "system", "content": build_system_prompt()}]
    for m in messages:
        if m["role"] in ("user", "assistant"):
            chat.append({"role": m["role"], "content": m["content"]})
    return chat


def local_brain(messages: list[dict]) -> dict:
    """Returns a plan: {"text": ...} or {"tool_calls": [...]}."""
    model = os.environ.get("LOCAL_MODEL", "qwen3.5:2b")
    payload = {
        "model": model,
        "messages": _chat_messages(messages),
        "stream": False,
        "think": False,      # skip the slow reasoning phase
        "format": "json",    # force valid JSON
        "keep_alive": "2m",  # unload from RAM after 2 idle minutes
        "options": {"num_predict": 300, "temperature": 0.2},
    }
    request = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            data = json.load(response)
        return parse_plan(data["message"]["content"])
    except urllib.error.HTTPError:
        return {"text": f"Model not found. Run: ollama pull {model}"}
    except urllib.error.URLError:
        return {
            "text": (
                "Can't reach Ollama at " + OLLAMA_URL + ". "
                "Make sure Ollama is running (run: ollama serve) "
                "and the model is pulled (run: ollama pull " + model + "). "
                "You can set OLLAMA_URL in .env if it's on a different port."
            )
        }
    except Exception as e:
        return {"text": f"Local brain error: {e}"}
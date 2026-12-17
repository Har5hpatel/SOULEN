"""SOULEN main loop: offline rules first, then the AI brain, which can call tools."""
from pathlib import Path

from brain.router import route
from commands import dispatch
from main.tools import TOOLS, run_tool

EXIT_COMMANDS = {"exit", "quit", "bye"}
MAX_HISTORY = 6     # remember the last few messages for context
HISTORY: list[dict] = []
LEARN_LOG = Path(__file__).resolve().parent.parent / "unmatched_commands.txt"


def _remember(user_text: str, reply: str) -> None:
    HISTORY.append({"role": "user", "content": user_text})
    HISTORY.append({"role": "assistant", "content": reply})
    del HISTORY[:-MAX_HISTORY]


def handle_input(text: str) -> str:
    """Offline rules first (instant, free). Otherwise the brain makes a plan."""
    text = text.strip()
    if not text:
        return ""

    reply = dispatch(text, intercept=False)
    if reply is not None:
        _remember(text, reply)
        return reply

    print("  [brain] thinking...")
    plan = route(HISTORY + [{"role": "user", "content": text}])

    if "tool_calls" in plan:
        results = []
        for call in plan["tool_calls"]:
            shown = ", ".join(f"{k}={v}" for k, v in call["args"].items())
            print(f"  [tool] {call['name']}({shown})")
            results.append(run_tool(call["name"], call["args"]))
        reply = "\n".join(results)
        # Sentences the rules missed but the AI handled. Useful for adding rules later.
        with open(LEARN_LOG, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    else:
        reply = plan["text"]

    _remember(text, reply)
    return reply


def main() -> None:
    speak_on = False
    print(f"SOULEN online. {len(TOOLS)} tools loaded. Type 'exit' to quit.")
    print("Voice: '/v' = talk to me | '/speak on' or '/speak off' = spoken replies | "
          "'/tools' = list tools")

    while True:
        try:
            user_text = input("You > ")
        except (EOFError, KeyboardInterrupt):
            print("\nSOULEN offline. Goodbye.")
            break

        command = user_text.strip().lower()

        if command in EXIT_COMMANDS:
            print("SOULEN offline. Goodbye.")
            break

        if command == "/tools":
            for name, t in TOOLS.items():
                print(f"  {name}({t['args']}) - {t['description']}")
            continue

        if command in ("/speak on", "/speak off"):
            speak_on = command.endswith("on")
            print(f"SOULEN > Spoken replies {'on' if speak_on else 'off'}.")
            continue

        if command in ("/v", "/voice"):
            try:
                from main.voice import listen
                user_text = listen()
            except ImportError:
                print("SOULEN > Voice libraries missing. Run: pip install sounddevice numpy faster-whisper")
                continue
            except Exception as e:
                print(f"SOULEN > Couldn't use the microphone: {e}")
                continue
            if not user_text:
                print("SOULEN > I didn't catch anything.")
                continue
            print(f"You (voice) > {user_text}")

        reply = handle_input(user_text)
        if reply:
            print(f"SOULEN > {reply}")
            if speak_on:
                from main.voice import speak
                speak(reply)


if __name__ == "__main__":
    main()
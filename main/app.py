"""SOULEN main loop: offline rules first, then the cloud/local brain. Voice optional."""
from brain.router import route
from commands import dispatch
from main.tools import TOOLS, run_tool

EXIT_COMMANDS = {"exit", "quit", "bye"}
MAX_STEPS = 5       # safety limit so the loop can never run forever
MAX_HISTORY = 6     # remember the last few messages for context
HISTORY: list[dict] = []


def handle_input(text: str) -> str:
    """Offline rules first. If none match, ask the brain."""
    text = text.strip()
    if not text:
        return ""

    offline_reply = dispatch(text)
    if offline_reply is not None:
        return offline_reply

    user_msg = {"role": "user", "content": text}
    messages = HISTORY[-MAX_HISTORY:] + [user_msg]
    print("  [brain] thinking...")

    for _ in range(MAX_STEPS):
        response = route(messages)

        if "text" in response:
            HISTORY.append(user_msg)
            HISTORY.append({"role": "assistant", "content": response["text"]})
            return response["text"]

        call = response["tool_call"]
        print(f"  [tool] calling {call['name']}")
        result = run_tool(call["name"], call.get("args"))
        messages.append({"role": "assistant", "content": f"called {call['name']}"})
        messages.append({"role": "tool", "content": result})

    return "Sorry, I got stuck in a loop."


def main() -> None:
    speak_on = False
    print(f"SOULEN online. {len(TOOLS)} tools loaded. Type 'exit' to quit.")
    print("Voice: '/v' = talk to me | '/speak on' or '/speak off' = spoken replies")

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
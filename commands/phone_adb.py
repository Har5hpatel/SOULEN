"""SOULEN phone control over ADB. Android only. Whitelisted actions only."""
import difflib
import os
import re
import shutil
import subprocess
import time
import xml.etree.ElementTree as ET
import json
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SCREENSHOT_DIR = Path.home() / "Pictures" / "SOULEN"
ACTION_LOG = ROOT / "action_log.txt"
RAW = {"text": ""}  # the sentence as typed (original case), set by dispatch()


def set_raw(text: str) -> None:
    RAW["text"] = text


def _raw(fallback: str) -> str:
    return RAW["text"].strip() or fallback


# Only these apps can be opened/closed. Add your own: "name": "package.id"
# Nicknames you can say -> Android package names.
PHONE_APPS = {
    "youtube": "com.google.android.youtube",
    "youtube music": "com.google.android.apps.youtube.music",
    "whatsapp": "com.whatsapp",
    "whatsapp business": "com.whatsapp.w4b",
    "chrome": "com.android.chrome",
    "spotify": "com.spotify.music",
    "instagram": "com.instagram.android",
    "facebook": "com.facebook.katana",
    "messenger": "com.facebook.orca",
    "snapchat": "com.snapchat.android",
    "twitter": "com.twitter.android",
    "telegram": "org.telegram.messenger",
    "linkedin": "com.linkedin.android",
    "discord": "com.discord",
    "reddit": "com.reddit.frontpage",
    "pinterest": "com.pinterest",
    "netflix": "com.netflix.mediaclient",
    "flipkart": "com.flipkart.android",
    "swiggy": "in.swiggy.android",
    "zomato": "com.application.zomato",
    "uber": "com.ubercab",
    "phonepe": "com.phonepe.app",
    "paytm": "net.one97.paytm",
    "google pay": "com.google.android.apps.nbu.paisa.user",
    "maps": "com.google.android.apps.maps",
    "gmail": "com.google.android.gm",
    "drive": "com.google.android.apps.docs",
    "meet": "com.google.android.apps.tachyon",
    "zoom": "us.zoom.videomeetings",
    "truecaller": "com.truecaller",
    "play store": "com.android.vending",
    "photos": "com.google.android.apps.photos",
    "Auris": "com.dev.bitchord"
}

# Other ways to say the same app.
ALIASES = {
    "watsapp": "whatsapp", "whats app": "whatsapp", "whatsap": "whatsapp",
    "wa": "whatsapp", "insta": "instagram", "ig": "instagram", "yt": "youtube",
    "fb": "facebook", "snap": "snapchat", "tg": "telegram", "gpay": "google pay",
    "yt music": "youtube music", "google maps": "maps", "gmaps": "maps",
    "play": "play store", "google drive": "drive", "google meet": "meet",
    "x": "twitter", "browser app": "browser",
}

# Default apps: your phone picks the right one, whatever the brand.
CATEGORY_APPS = {
    "music": "android.intent.category.APP_MUSIC",
    "music player": "android.intent.category.APP_MUSIC",
    "gallery": "android.intent.category.APP_GALLERY",
    "calculator": "android.intent.category.APP_CALCULATOR",
    "messages": "android.intent.category.APP_MESSAGING",
    "messaging": "android.intent.category.APP_MESSAGING",
    "sms": "android.intent.category.APP_MESSAGING",
    "contacts": "android.intent.category.APP_CONTACTS",
    "email": "android.intent.category.APP_EMAIL",
    "browser": "android.intent.category.APP_BROWSER",
    "calendar": "android.intent.category.APP_CALENDAR",
}

# Apps opened with a special command instead.
SPECIAL_APPS = {
    "dialer": ["am", "start", "-a", "android.intent.action.DIAL"],
    "keypad": ["am", "start", "-a", "android.intent.action.DIAL"],
    "phone app": ["am", "start", "-a", "android.intent.action.DIAL"],
    "clock": ["am", "start", "-a", "android.intent.action.SHOW_ALARMS"],
}

GENERIC_SEGMENTS = {
    "com", "org", "net", "io", "in", "co", "app", "apps", "android", "google",
    "mobile", "www", "free", "lite", "main", "client", "release", "prod", "ui",
}

# (pattern, Android keycode, reply)
KEYS = [
    (r"volume up|louder|increase (the )?volume|turn it up", 24, "Volume up."),
    (r"volume down|quieter|decrease (the )?volume|lower (the )?volume|turn it down", 25, "Volume down."),
    (r"\bmute\b", 164, "Muted."),
    (r"\bpause\b|\bplay\b|\bresume\b", 85, "Play/pause sent."),
    (r"\bnext\b|\bskip\b", 87, "Next track."),
    (r"\bprevious\b", 88, "Previous track."),
    (r"\block\b|\bsleep\b", 223, "Phone screen off."),
    (r"\bwake\b", 224, "Phone woken."),
    (r"\bhome\b", 3, "Going home."),
    (r"\bback\b", 4, "Going back."),
]


class PhoneError(Exception):
    pass


# ---------------------------------------------------------------- ADB basics
def _find_adb() -> str:
    """Look for ADB: .env path, PATH, then Android Studio's default folder."""
    candidates = [os.environ.get("ADB_PATH"), shutil.which("adb")]
    for root in (
        os.environ.get("ANDROID_HOME"),
        os.environ.get("ANDROID_SDK_ROOT"),
        str(Path.home() / "AppData" / "Local" / "Android" / "Sdk"),
    ):
        if root:
            candidates.append(str(Path(root) / "platform-tools" / "adb.exe"))
    for candidate in candidates:
        if candidate:
            candidate = candidate.strip().strip('"')
            if Path(candidate).exists():
                return candidate
    raise PhoneError("ADB not found. Set ADB_PATH in .env to the full path of adb.exe.")


def _run(args: list[str], binary: bool = False):
    adb = _find_adb()
    try:
        result = subprocess.run([adb, *args], capture_output=True, timeout=20)
    except subprocess.TimeoutExpired:
        raise PhoneError("the phone took too long to respond.")
    if result.returncode != 0:
        msg = result.stderr.decode(errors="ignore").strip()
        raise PhoneError(msg or "ADB command failed.")
    return result.stdout if binary else result.stdout.decode(errors="ignore")


def _check_device() -> None:
    lines = _run(["devices"]).splitlines()[1:]
    states = [ln.split("\t")[1] for ln in lines if "\t" in ln]
    if "unauthorized" in states:
        raise PhoneError("unlock the phone and tap Allow on the USB debugging popup.")
    ready = [s for s in states if s == "device"]
    if not ready:
        raise PhoneError("no phone connected. Plug it in with USB debugging on.")
    if len(ready) > 1:
        raise PhoneError("more than one device connected. Unplug the extras.")


def _rule(pattern: str):
    """Rule only runs if the sentence matches pattern. Errors become replies."""
    def decorator(func):
        def wrapper(text: str):
            if not re.search(pattern, text):
                return None
            try:
                return func(text)
            except PhoneError as e:
                return f"Phone: {e}"
        wrapper.__name__ = func.__name__
        return wrapper
    return decorator


_phone_only = _rule(r"\b(phone|mobile)\b")
_call_words = _rule(r"\b(call|calls|phone|mobile|dial|ring|hang|hangup)\b")


# ----------------------------------------------------------- safety helpers
def _confirm(prompt: str) -> bool:
    """Ask for a typed yes before anything that costs money or messages people."""
    try:
        answer = input(f"  [confirm] {prompt} [y/N] ")
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.strip().lower() in ("y", "yes")


def _log(action: str) -> None:
    with open(ACTION_LOG, "a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {action}\n")


def _sh_quote(s: str) -> str:
    """Quote text for the phone's shell so spaces and apostrophes survive."""
    return "'" + s.replace("'", "'\\''") + "'"


# ---------------------------------------------------- reading the phone screen
def _ui_nodes() -> list:
    """Return [(label, x, y)] for every labelled button/text on the phone screen."""
    _run(["shell", "uiautomator", "dump", "/sdcard/soulen_ui.xml"])
    xml_text = _run(["exec-out", "cat", "/sdcard/soulen_ui.xml"])
    try:
        root = ET.fromstring(xml_text[xml_text.find("<"):])
    except ET.ParseError:
        raise PhoneError("couldn't read the phone screen. Keep it unlocked.")
    nodes = []
    for n in root.iter("node"):
        b = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", n.get("bounds", ""))
        if not b:
            continue
        x1, y1, x2, y2 = map(int, b.groups())
        for label in (n.get("content-desc"), n.get("text")):
            if label and label.strip():
                nodes.append((label.strip().lower(), (x1 + x2) // 2, (y1 + y2) // 2))
    return nodes


def _find(nodes: list, pattern: str):
    for node in nodes:
        if re.match(pattern, node[0]):
            return node
    return None


def _tap(node) -> None:
    _run(["shell", "input", "tap", str(node[1]), str(node[2])])


# ------------------------------------------------------------------ contacts
CONTACTS_CACHE = ROOT / "contacts_cache.json"


def _read_contacts() -> list:
    """Return [(display name, number)] from the phone's contacts."""
    out = _run(["shell", "content", "query", "--uri",
                "content://com.android.contacts/data/phones",
                "--projection", "display_name:data1"])
    contacts = []
    for line in out.splitlines():
        m = re.search(r"display_name=(.*?), data1=(.*)$", line)
        if m:
            contacts.append((m.group(1).strip(), m.group(2).strip()))
    return contacts


def contact_names(limit: int = 500) -> list:
    """Contact names for the speech model. Uses a saved copy if no phone is plugged in."""
    names = []
    try:
        names = sorted({c[0] for c in _read_contacts()})
        if names:
            CONTACTS_CACHE.write_text(json.dumps(names), encoding="utf-8")
    except Exception:
        pass
    if not names:
        try:
            names = json.loads(CONTACTS_CACHE.read_text(encoding="utf-8"))
        except Exception:
            names = []
    return names[:limit]


def _skeleton(s: str) -> str:
    """Rough 'sound' of a name: no vowels, no repeats. neelu / nilu / an ilu -> nl."""
    s = re.sub(r"[^a-z]", "", s.lower())
    s = re.sub(r"[aeiouyh]", "", s)
    return re.sub(r"(.)\1+", r"\1", s)


def _score(query: str, name: str) -> float:
    """How well a spoken name matches a contact (1.0 = exact full name)."""
    q, n = query.lower().strip(), name.lower().strip()
    if q == n:
        return 1.0
    qs = _skeleton(q)
    best = difflib.SequenceMatcher(None, q, n).ratio()
    for part in n.split():
        best = max(best, min(difflib.SequenceMatcher(None, q, part).ratio(), 0.95))
        if len(qs) >= 2 and qs == _skeleton(part):
            best = max(best, 0.9)
    if len(qs) >= 2 and qs == _skeleton(n):
        best = max(best, 0.9)
    if len(q) >= 3 and q in n:
        best = max(best, 0.85)
    return min(best, 0.99)


def _choose(options: list):
    print("  [confirm] Which one did you mean?")
    for i, (name, number) in enumerate(options, 1):
        print(f"    {i}) {name} ({number})")
    try:
        answer = input("  Number, or Enter to cancel: ").strip()
    except (EOFError, KeyboardInterrupt):
        answer = ""
    if answer.isdigit() and 1 <= int(answer) <= len(options):
        return options[int(answer) - 1]
    raise PhoneError("cancelled.")


def _find_contact(name: str):
    """Find a contact, tolerating speech-to-text mistakes. Asks if it's ambiguous."""
    contacts = _read_contacts()
    if not contacts:
        raise PhoneError("I couldn't read your contacts. Say the number instead, "
                         "for example: call 98765 43210.")
    unique = {}
    for c in contacts:
        unique.setdefault(c[0].lower(), c)
    scored = sorted(((_score(name, c[0]), c) for c in unique.values()),
                    key=lambda x: -x[0])
    if scored[0][0] >= 1.0:
        return scored[0][1]
    good = [c for s, c in scored if s >= 0.8][:4]
    if not good:
        raise PhoneError(f"I couldn't find '{name}' in your contacts.")
    if len(good) == 1:
        return good[0]
    return _choose(good)


def _resolve(target: str):
    """Turn 'mom', 'n e e l u' or '98765 43210' into (label, number)."""
    target = target.strip().rstrip(".!?")
    if re.fullmatch(r"(?:[A-Za-z][\s.\-]+)+[A-Za-z]\.?", target):  # spelled-out letters
        target = re.sub(r"[^A-Za-z]", "", target)
    if re.fullmatch(r"[\d\s+\-()]{5,}", target):
        number = re.sub(r"[^\d+]", "", target)
        return number, number
    return _find_contact(target)


# --------------------------------------------------------------------- calls
@_rule(r"\b(call|dial|ring)\b")
def phone_make_call(text: str):
    m = re.match(
        r"^(?:please\s+)?(?:make\s+a\s+(?:phone\s+)?call\s+to|place\s+a\s+call\s+to|call|dial|ring)"
        r"\s+(.+?)(?:\s+(?:on|from|using|with)\s+(?:my\s+)?(?:phone|mobile))?$",
        _raw(text), re.I)
    if not m or not m.group(1).strip():
        return None
    _check_device()
    label, number = _resolve(m.group(1))
    if not _confirm(f"Call {label} ({number})?"):
        return "Call cancelled."
    _run(["shell", "am", "start", "-a", "android.intent.action.CALL",
          "-d", f"tel:{quote(number, safe='')}"])
    _log(f"CALL {label} {number}")
    return f"Calling {label}..."


@_rule(r"\b(text|message|sms|msg)\b")
def phone_sms(text: str):
    m = re.match(
        r"^(?:please\s+)?(?:send\s+(?:a\s+)?(?:text|message|sms|msg)\s+to|text|message|sms|msg)"
        r"\s+(.+?)\s*(?:saying|that says|says|:)\s*(.+?)"
        r"(?:\s+(?:on|from|using)\s+(?:my\s+)?(?:phone|mobile))?$",
        _raw(text), re.I)
    if not m:
        return None
    _check_device()
    label, number = _resolve(m.group(1))
    body = m.group(2).strip()
    if not _confirm(f"Text {label} ({number}): \"{body}\"?"):
        return "Message cancelled."
    _run(["shell", "am", "start", "-a", "android.intent.action.SENDTO",
          "-d", f"sms:{quote(number, safe='')}",
          "--es", "sms_body", _sh_quote(body), "--ez", "exit_on_sent", "true"])
    time.sleep(2.5)  # let the messages app open
    try:
        send = _find(_ui_nodes(), r"^send")
    except PhoneError:
        send = None
    _log(f"SMS {label} {number}: {body}")
    if send:
        _tap(send)
        return f"Message sent to {label}."
    return f"Message to {label} is written. Tap Send on your phone to finish."


@_call_words
def phone_answer(text: str):
    if not re.match(r"^(?:please\s+)?(?:answer|accept|receive|attend|pick up|"
                    r"pick (?:the )?(?:phone|call) up)\b", text):
        return None
    _check_device()
    try:
        node = _find(_ui_nodes(), r"^(answer|accept)")
    except PhoneError:
        node = None
    if node:
        _tap(node)
    else:
        _run(["shell", "input", "keyevent", "5"])
    return "Answering the call."


@_call_words
def phone_hangup(text: str):
    if not re.match(r"^(?:please\s+)?(?:hang\s?up|end|cut|disconnect|decline|reject|drop)\b", text):
        return None
    _check_device()
    _run(["shell", "input", "keyevent", "6"])
    return "Call ended."


@_rule(r"\bhold\b|\bunhold\b|\bresume\b")
def phone_hold(text: str):
    resume = re.search(r"\bunhold\b|\boff hold\b|resume (the |this )?call", text)
    hold = re.search(r"\bon hold\b|\bhold (the |this |my )?call\b|^hold\b(?! on\b)", text)
    if not resume and not hold:
        return None
    _check_device()
    nodes = _ui_nodes()
    if resume:
        node = _find(nodes, r"^(resume|unhold)")
        if node:
            _tap(node)
            return "Call resumed."
        if _find(nodes, r"^hold"):
            return "The call isn't on hold."
    else:
        node = _find(nodes, r"^hold")
        if node:
            _tap(node)
            return "Call on hold."
        if _find(nodes, r"^(resume|unhold)"):
            return "The call is already on hold."
    return "I couldn't find the Hold button. Is a call on screen?"


@_rule(r"\b(mute|unmute|mic|microphone)\b")
def phone_call_mute(text: str):
    want_unmute = "unmute" in text
    if not want_unmute and not re.search(r"\b(call|mic|microphone|myself)\b", text):
        return None  # plain "phone mute" is handled as a volume mute
    _check_device()
    nodes = _ui_nodes()
    mute_btn, unmute_btn = _find(nodes, r"^mute"), _find(nodes, r"^unmute")
    if want_unmute:
        if unmute_btn:
            _tap(unmute_btn)
            return "Mic unmuted."
        if mute_btn:
            return "Your mic is already on."
    else:
        if mute_btn:
            _tap(mute_btn)
            return "Mic muted."
        if unmute_btn:
            return "Your mic is already muted."
    _run(["shell", "input", "keyevent", "91"])  # mic-mute key as a fallback
    return "Sent the mic mute key. Check the call screen."


@_rule(r"\bspeaker(phone)?\b|\bloudspeaker\b")
def phone_speaker(text: str):
    _check_device()
    node = _find(_ui_nodes(), r"^(speaker|loudspeaker)")
    if not node:
        return "I couldn't find the Speaker button. Is a call on screen?"
    _tap(node)
    return "Toggled the speaker."


# ---------------------------------------------------------- everyday actions
def _on_off(text: str):
    # Drop "on my phone" first, or its "on" is mistaken for the word ON.
    text = re.sub(r"\b(?:on|in|from) (?:my |the )?(?:phone|mobile)\b", " ", text)
    if re.search(r"\b(off|disable|stop)\b", text):
        return False
    if re.search(r"\b(on|enable|start)\b", text):
        return True
    return None


@_phone_only
def phone_alarm(text: str):
    if "alarm" not in text:
        return None
    m = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", text)
    if not m:
        return "What time? Try: set an alarm on my phone for 7:30 am."
    hour, minute, meridian = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if meridian == "pm" and hour < 12:
        hour += 12
    elif meridian == "am" and hour == 12:
        hour = 0
    if hour > 23 or minute > 59:
        return "That doesn't look like a valid time."
    _check_device()
    _run([
        "shell", "am", "start", "-a", "android.intent.action.SET_ALARM",
        "--ei", "android.intent.extra.alarm.HOUR", str(hour),
        "--ei", "android.intent.extra.alarm.MINUTES", str(minute),
        "--ez", "android.intent.extra.alarm.SKIP_UI", "true",
    ])
    label = f"{hour % 12 or 12}:{minute:02d} {'AM' if hour < 12 else 'PM'}"
    return f"Phone alarm set for {label}. Check the clock app to confirm."


@_phone_only
def phone_battery(text: str):
    if "battery" not in text:
        return None
    _check_device()
    out = _run(["shell", "dumpsys", "battery"])
    level = re.search(r"level:\s*(\d+)", out)
    status = re.search(r"status:\s*(\d+)", out)
    if not level:
        return "I couldn't read the phone battery."
    charging = " (charging)" if status and status.group(1) == "2" else ""
    return f"Phone battery is {level.group(1)}%{charging}."


@_phone_only
def phone_screenshot(text: str):
    if "screenshot" not in text:
        return None
    _check_device()
    data = _run(["exec-out", "screencap", "-p"], binary=True)
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    path = SCREENSHOT_DIR / f"phone_{datetime.now():%Y%m%d_%H%M%S}.png"
    path.write_bytes(data)
    return f"Screenshot saved to {path}"


def _read_volume():
    """Return (current, max) media volume, or None if the phone won't say."""
    for cmd in (["cmd", "media_session", "volume", "--stream", "3", "--get"],
                ["media", "volume", "--stream", "3", "--get"]):
        try:
            out = _run(["shell", *cmd])
        except PhoneError:
            continue
        m = re.search(r"volume is (\d+) in range \[(\d+)\.\.(\d+)\]", out)
        if m:
            return int(m.group(1)), int(m.group(3))
    return None


@_phone_only
def phone_volume_set(text: str):
    if "volume" not in text:
        return None
    if re.search(r"\b(max|maximum|full)\b", text):
        percent = 100
    else:
        m = (re.search(r"(\d{1,3})\s*(?:%|percent)", text)
             or re.search(r"\bto\s+(\d{1,3})\b", text))
        if not m:
            return None  # no number, so the up/down rules handle it
        percent = min(int(m.group(1)), 100)
    _check_device()
    state = _read_volume()
    max_level = state[1] if state else 15
    level = round(max_level * percent / 100)
    for cmd in (["cmd", "media_session", "volume", "--stream", "3", "--set", str(level)],
                ["media", "volume", "--stream", "3", "--set", str(level)]):
        try:
            _run(["shell", *cmd])
        except PhoneError:
            continue
        now = _read_volume()
        if now and now[0] == level:
            return f"Phone media volume set to {percent}%."
    _run(["shell", "input", "keyevent", *(["25"] * (max_level + 2))])
    if level > 0:
        _run(["shell", "input", "keyevent", *(["24"] * level)])
    return (f"Phone volume set to about {percent}% using the volume keys. "
            "If nothing was playing, this may have changed the ringer instead.")


@_phone_only
def phone_brightness(text: str):
    if "brightness" not in text:
        return None
    m = (re.search(r"(\d{1,3})\s*(?:%|percent)", text)
         or re.search(r"\bto\s+(\d{1,3})\b", text))
    if re.search(r"\b(max|maximum|full)\b", text):
        percent = 100
    elif m:
        percent = min(int(m.group(1)), 100)
    else:
        return "What level? Try: set phone brightness to 50%."
    _check_device()
    _run(["shell", "settings", "put", "system", "screen_brightness_mode", "0"])
    _run(["shell", "settings", "put", "system", "screen_brightness",
          str(round(255 * percent / 100))])
    return f"Phone brightness set to {percent}%."


@_phone_only
def phone_wifi_bluetooth(text: str):
    target = "wifi" if re.search(r"wi-?fi", text) else (
        "bluetooth" if "bluetooth" in text else None)
    if not target:
        return None
    state = _on_off(text)
    if state is None:
        return f"Say on or off, for example: phone {target} off."
    _check_device()
    _run(["shell", "svc", target, "enable" if state else "disable"])
    return f"Phone {target} {'on' if state else 'off'}."


@_phone_only
def phone_dark_mode(text: str):
    if not re.search(r"dark mode|night mode", text):
        return None
    state = _on_off(text)
    if state is None:
        return "Say on or off: phone dark mode on."
    _check_device()
    _run(["shell", "cmd", "uimode", "night", "yes" if state else "no"])
    return f"Phone dark mode {'on' if state else 'off'}."


@_phone_only
def phone_dnd(text: str):
    if not re.search(r"do not disturb|don'?t disturb|\bdnd\b|silent mode", text):
        return None
    state = _on_off(text)
    if state is None:
        return "Say on or off: phone do not disturb on."
    _check_device()
    _run(["shell", "cmd", "notification", "set_dnd", "on" if state else "off"])
    return f"Do not disturb {'on' if state else 'off'}."


@_phone_only
def phone_airplane(text: str):
    if not re.search(r"airplane|flight mode", text):
        return None
    state = _on_off(text)
    if state is None:
        return "Say on or off: phone airplane mode on."
    _check_device()
    _run(["shell", "cmd", "connectivity", "airplane-mode", "enable" if state else "disable"])
    return f"Airplane mode {'on' if state else 'off'}."


@_phone_only
def phone_rotation(text: str):
    if not re.search(r"rotat", text):
        return None
    state = _on_off(text)
    if state is None:
        return "Say on or off: phone auto rotate on."
    _check_device()
    _run(["shell", "settings", "put", "system", "accelerometer_rotation", "1" if state else "0"])
    return f"Auto-rotate {'on' if state else 'off'}."


@_phone_only
def phone_settings(text: str):
    if "settings" not in text or not re.search(r"\b(open|show)\b", text):
        return None
    _check_device()
    _run(["shell", "am", "start", "-a", "android.settings.SETTINGS"])
    return "Settings opened on your phone."


@_phone_only
def phone_take_photo(text: str):
    if not re.search(r"\b(take|snap|click)\b.*\b(photo|picture|selfie)\b", text):
        return None
    _check_device()
    _run(["shell", "am", "start", "-a", "android.media.action.STILL_IMAGE_CAMERA"])
    time.sleep(2.5)
    _run(["shell", "input", "keyevent", "27"])
    return "Photo taken."


@_phone_only
def phone_unlock(text: str):
    if "unlock" not in text:
        return None
    _check_device()
    _run(["shell", "input", "keyevent", "224"])
    time.sleep(0.5)
    _run(["shell", "input", "swipe", "540", "1800", "540", "600", "300"])
    return "Swiped to unlock. A PIN or fingerprint will still need you."


@_phone_only
def phone_notifications(text: str):
    if "notification" not in text:
        return None
    _check_device()
    if re.search(r"\b(close|hide|clear|collapse)\b", text):
        _run(["shell", "cmd", "statusbar", "collapse"])
        return "Notifications closed."
    _run(["shell", "cmd", "statusbar", "expand-notifications"])
    return "Notifications opened on your phone."


@_phone_only
def phone_recents(text: str):
    if not re.search(r"\b(recents?|recent apps|multitask)\b", text):
        return None
    _check_device()
    _run(["shell", "input", "keyevent", "187"])
    return "Showing recent apps."


@_phone_only
def phone_camera(text: str):
    if "camera" not in text:
        return None
    _check_device()
    _run(["shell", "am", "start", "-a", "android.media.action.STILL_IMAGE_CAMERA"])
    return "Camera opened on your phone."


@_phone_only
def phone_search(text: str):
    m = re.search(r"\b(?:search|google)\b(?: for)?\s+(.+?)\s*(?:on|in)?\s*(?:my\s+)?(?:phone|mobile)?$", text)
    if not m or not m.group(1).strip():
        return None
    query = re.sub(r"\b(on|in|my|the)\b\s*$", "", m.group(1)).strip()
    if not query:
        return None
    _check_device()
    _run(["shell", "am", "start", "-a", "android.intent.action.VIEW",
          "-d", f"https://www.google.com/search?q={quote(query)}"])
    return f"Searching Google for '{query}' on your phone."


APPS_FILE = ROOT / "phone_apps.json"          # your own nicknames
APPS_LIST_FILE = ROOT / "phone_apps_list.txt"  # written by "scan phone apps"
_installed_cache = {"at": 0.0, "pkgs": []}


def _custom_apps() -> dict:
    try:
        data = json.loads(APPS_FILE.read_text(encoding="utf-8"))
        return {str(k).lower().strip(): str(v).strip() for k, v in data.items()}
    except Exception:
        return {}


def _installed(third_party_only: bool = False) -> list:
    if (not third_party_only and _installed_cache["pkgs"]
            and time.time() - _installed_cache["at"] < 300):
        return _installed_cache["pkgs"]
    args = ["shell", "pm", "list", "packages"] + (["-3"] if third_party_only else [])
    out = _run(args)
    pkgs = sorted(ln.split(":", 1)[1].strip()
                  for ln in out.splitlines() if ln.startswith("package:"))
    if not third_party_only:
        _installed_cache.update(at=time.time(), pkgs=pkgs)
    return pkgs


def _resolve_app(name: str):
    """Turn what you said into ("package"|"category"|"special", value), or None."""
    name = re.sub(r"\s+", " ", name.strip().lower())
    name = re.sub(r"^(the|my)\s+", "", name)
    name = re.sub(r"\s+(app|application)$", "", name)
    name = ALIASES.get(name, name)

    custom = _custom_apps()
    if name in custom:
        return ("package", custom[name])
    if name in PHONE_APPS:
        return ("package", PHONE_APPS[name])
    if name in CATEGORY_APPS:
        return ("category", CATEGORY_APPS[name])
    if name in SPECIAL_APPS:
        return ("special", SPECIAL_APPS[name])

    known = list(custom) + list(PHONE_APPS) + list(CATEGORY_APPS) + list(SPECIAL_APPS)
    close = difflib.get_close_matches(name, known, n=1, cutoff=0.8)
    if close:
        return _resolve_app(close[0])

    # Last resort: match against every package installed on the phone.
    squashed = name.replace(" ", "")
    if len(squashed) >= 3:
        pkgs = _installed()
        best = None
        for pkg in pkgs:
            for seg in (s for s in pkg.lower().split(".") if s not in GENERIC_SEGMENTS):
                if squashed == seg:
                    return ("package", pkg)
                if (len(squashed) >= 4
                        and difflib.SequenceMatcher(None, squashed, seg).ratio() >= 0.85):
                    best = best or pkg
        if best:
            return ("package", best)
        if len(squashed) >= 4:
            subs = [p for p in pkgs if squashed in p.lower().replace(".", "")]
            if subs:
                return ("package", min(subs, key=len))
    return None


def _launch(kind: str, value: str, label: str) -> None:
    if kind == "package":
        out = _run(["shell", "monkey", "-p", value,
                    "-c", "android.intent.category.LAUNCHER", "1"])
        if "No activities found" in out or "monkey aborted" in out:
            raise PhoneError(f"{label} isn't installed on the phone.")
    elif kind == "category":
        out = _run(["shell", "am", "start", "-a", "android.intent.action.MAIN", "-c", value])
        if "Error" in out:
            raise PhoneError(f"your phone has no default {label} app.")
    else:
        _run(["shell", *value])


def _category_package(category: str):
    out = _run(["shell", "cmd", "package", "resolve-activity", "--brief",
                "-a", "android.intent.action.MAIN", "-c", category])
    for line in reversed(out.splitlines()):
        if "/" in line:
            return line.strip().split("/")[0]
    return None


def _target(text: str, verbs: str):
    """Pull the app name out of a sentence like 'open watsapp on my phone'."""
    t = re.sub(r"^(?:please\s+)?(?:on\s+)?(?:my\s+)?(?:phone|mobile)\s*,?\s*", "", text.strip())
    m = re.match(
        rf"^(?:please\s+)?(?:{verbs})\s+(.+?)"
        r"(?:\s+(?:on|in|from)\s+(?:my\s+|the\s+)?(?:phone|mobile))?\s*[.!?]*$", t)
    return m.group(1).strip() if m else None


@_phone_only
def phone_scan_apps(text: str):
    if not re.search(r"\b(scan|list)\b.*\bapps?\b|\binstalled apps\b|\bwhat apps\b", text):
        return None
    _check_device()
    pkgs = _installed(third_party_only=True)
    APPS_LIST_FILE.write_text("\n".join(pkgs), encoding="utf-8")
    return (f"Found {len(pkgs)} apps you installed. Saved the list to {APPS_LIST_FILE}. "
            "To add a nickname, put it in phone_apps.json.")


@_phone_only
def phone_current_app(text: str):
    if not re.search(r"\bcurrent app\b|\b(what|which)\b.*\bapp\b.*\b(open|running|screen)\b", text):
        return None
    _check_device()
    out = _run(["shell", "dumpsys", "window"])
    m = (re.search(r"mCurrentFocus=.*?\s([\w.]+)/", out)
         or re.search(r"mFocusedApp=.*?\s([\w.]+)/", out))
    if not m:
        return "I couldn't tell which app is on screen."
    return (f"The app on screen is {m.group(1)}. To teach me a nickname, "
            "add it to phone_apps.json.")


@_phone_only
def phone_close_app(text: str):
    name = _target(text, "close|quit|kill|exit|stop|force stop")
    if not name:
        return None
    _check_device()
    found = _resolve_app(name)
    if not found:
        return f"I couldn't find an app called '{name}' on your phone."
    kind, value = found
    if kind == "category":
        value = _category_package(value)
        if not value:
            return f"I couldn't work out which app is your {name} app."
    elif kind == "special":
        return f"I can't close {name}. Try: phone home."
    _run(["shell", "am", "force-stop", value])
    return f"Closed {name} on your phone."


@_phone_only
def phone_open_app(text: str):
    name = _target(text, "open|launch|start|run")
    if not name:
        return None
    _check_device()
    found = _resolve_app(name)
    if not found:
        return (f"I couldn't find an app called '{name}' on your phone. "
                "Say 'scan phone apps' to see what's installed, "
                "then add a nickname to phone_apps.json.")
    kind, value = found
    _launch(kind, value, name)
    return f"Opening {name} on your phone."


@_phone_only
def phone_keys(text: str):
    for pattern, code, reply in KEYS:
        if re.search(pattern, text):
            _check_device()
            _run(["shell", "input", "keyevent", str(code)])
            return reply
    return None


# Order matters: first rule that returns a reply wins.
# Calls and texts go first because their sentences can contain other keywords.
PHONE_RULES = [
    phone_make_call, phone_sms, phone_answer, phone_hangup, phone_hold,
    phone_call_mute, phone_speaker,
    phone_alarm, phone_battery, phone_screenshot, phone_volume_set,
    phone_brightness, phone_wifi_bluetooth, phone_dark_mode, phone_dnd,
    phone_airplane, phone_rotation, phone_settings, phone_take_photo,
    phone_unlock, phone_notifications, phone_recents, phone_camera,
    phone_scan_apps, phone_current_app,
    phone_search, phone_close_app, phone_open_app, phone_keys,
]
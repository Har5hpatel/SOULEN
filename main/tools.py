"""SOULEN tools: everything the brain is allowed to do. Whitelist only."""
import inspect
import json
import os
import re
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

from commands.file_ops import _edit_append_side_by_side, _edit_overwrite, _edit_append_newline, copy_file_content, notedown

ROOT = Path(__file__).resolve().parent.parent
ACTION_LOG = ROOT / "action_log.txt"

TOOLS: dict[str, dict] = {}


def tool(description: str, args: str = ""):
    """Decorator that registers a function as a tool the brain can call."""
    def decorator(func):
        TOOLS[func.__name__] = {"func": func, "description": description, "args": args}
        return func
    return decorator


def _fit_args(func, args: dict) -> dict:
    """Forgive a wrong argument name when the tool only takes one argument."""
    params = list(inspect.signature(func).parameters)
    if set(args) <= set(params):
        return args
    if len(params) == 1 and len(args) == 1:
        return {params[0]: next(iter(args.values()))}
    return args


def run_tool(name: str, args: dict | None = None) -> str:
    """Run a registered tool. Never crashes, always returns text."""
    if name not in TOOLS:
        return f"Error: unknown tool '{name}'"
    func = TOOLS[name]["func"]
    args = _fit_args(func, args or {})
    try:
        result = str(func(**args))
    except TypeError as e:
        result = f"Error: wrong arguments for {name} ({e})"
    except Exception as e:
        result = f"Error running {name}: {e}"
    try:
        with open(ACTION_LOG, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  TOOL {name} {json.dumps(args)}\n")
    except OSError:
        pass
    return result


def _do(sentence: str) -> str:
    """Run a sentence through the offline rule engine (which holds the real actions)."""
    from commands import dispatch
    reply = dispatch(sentence, intercept=False)
    return reply if reply is not None else "That action isn't supported yet."


def _num(value) -> int:
    return max(0, min(100, int(float(re.sub(r"[^\d.]", "", str(value)) or 0))))


# ------------------------------------------------------------------ PC tools
@tool("Current local time on the PC")
def get_time():
    return _do("what time is it")


@tool("Today's date")
def get_date():
    return _do("what is the date")


@tool("PC CPU, RAM and disk usage")
def system_stats():
    return _do("cpu and ram stats")


@tool("Set a countdown timer on the PC", "amount: number, unit: seconds|minutes|hours")
def set_timer(amount, unit="minutes"):
    return _do(f"set a timer for {int(float(amount))} {unit}")


@tool("Set an alarm at a clock time", "time: like 7:30 am, device: pc or phone (default pc)")
def set_alarm(time, device="pc"):
    suffix = " on my phone" if str(device).lower() == "phone" else ""
    return _do(f"set an alarm for {time}{suffix}")


@tool("Open an app on the PC", "name: like notepad, chrome, calculator, spotify")
def open_pc_app(name):
    return _do(f"open {name}")


@tool("Open a folder on the PC", "path: like C:\\Users\\me\\Documents")
def open_pc_folder(path):
    return _do(f"open folder {path}")


@tool("Open a common place on the PC", "name: like this pc, c drive, desktop, documents, downloads, pictures, music, videos, recycle bin")
def open_pc_place(name):
    return _do(f"open {name}")


@tool("Open a file in its default app", "path: like C:\\notes.txt")
def open_pc_file(path):
    return _do(f"open file {path}")


@tool("Create a file on the PC", "path: like C:\\notes.txt, content: optional text to put inside")
def create_pc_file(path, content=""):
    return _do(f"create file {path}" + (f" with content {content}" if content else ""))


@tool("Create a folder on the PC", "path: like C:\\Projects")
def create_pc_folder(path):
    return _do(f"create folder {path}")


@tool("Rename a file or folder on the PC", "old: current path, new: new path")
def rename_pc_file(old, new):
    return _do(f"rename {old} to {new}")


@tool("Copy a file or folder on the PC", "src: source path, dst: destination path")
def copy_pc_file(src, dst):
    return _do(f"copy {src} to {dst}")


@tool("Move (cut/paste) a file or folder on the PC", "src: source path, dst: destination path")
def move_pc_file(src, dst):
    return _do(f"move {src} to {dst}")


@tool("Open a file with a specific app", "path: file path, app: app name like notepad, chrome")
def open_file_with_app(path, app):
    return _do(f"open {path} with {app}")


@tool("Read the contents of a file", "path: like C:\\notes.txt")
def read_pc_file(path):
    return _do(f"read {path}")


@tool("Write or append text to a file", "path: like C:\\notes.txt, content: text to write")
def write_pc_file(path, content):
    return _edit_append_side_by_side(path, content)


@tool("Paste text into a file on a new line", "path: like C:\\notes.txt, content: text to paste")
def paste_pc_file(path, content):
    return _edit_append_newline(path, content)


@tool("Copy content from one file to another", "src: source file path, dst: destination file path")
def copy_file_content_tool(src, dst):
    return copy_file_content(f"copy everything in {src} to {dst}")


@tool("Save clipboard to a new note file on D drive and open in Notepad", "content: optional text, if empty uses clipboard")
def notedown_pc(content=""):
    return notedown(f"notedown {content}" if content else "notedown this")


@tool("Close a running PC app", "name: like chrome, notepad, spotify, brave")
def close_pc_app(name):
    return _do(f"close {name}")


@tool("List currently running PC apps")
def list_pc_apps():
    return _do("what apps are running")


@tool("Force kill a process by name", "name: like chrome.exe, notepad.exe")
def kill_pc_process(name):
    return _do(f"kill process {name}")


@tool("Show how long the PC has been running")
def pc_uptime():
    return _do("system uptime")


@tool("Show top processes by CPU or RAM", "sort: cpu or ram (default cpu)")
def top_pc_processes(sort="cpu"):
    return _do(f"top {sort}")


@tool("Show network info: IP addresses and internet status")
def pc_network_info():
    return _do("network info")


@tool("Delete a file or folder", "path: like C:\\notes.txt")
def delete_pc_file(path):
    return _do(f"delete {path}")


@tool("List folder contents", "path: like C:\\Users\\me\\Documents")
def list_pc_folder(path):
    return _do(f"list folder {path}")


@tool("Search the web on the PC in a browser", "query: what to search for, browser: optional like chrome, brave, edge")
def search_pc(query, browser=""):
    return _do(f"search {query}" + (f" on {browser}" if browser else ""))


# --------------------------------------------------------------- weather tool
WEATHER_CODES = {
    0: "clear sky", 1: "mostly clear", 2: "partly cloudy", 3: "overcast",
    45: "foggy", 48: "foggy", 51: "light drizzle", 53: "drizzle", 55: "heavy drizzle",
    61: "light rain", 63: "rain", 65: "heavy rain", 71: "light snow", 73: "snow",
    75: "heavy snow", 80: "rain showers", 81: "rain showers", 82: "heavy rain showers",
    95: "thunderstorm", 96: "thunderstorm with hail", 99: "thunderstorm with hail",
}


def _get_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "SOULEN/0.1"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)


@tool("Current weather and today's forecast (needs internet)",
      "city: optional, defaults to the user's home city")
def get_weather(city=""):
    city = (city or os.environ.get("HOME_CITY", "")).strip()
    if not city:
        return "Which city? (Set HOME_CITY in .env and I'll always know.)"
    geo = _get_json("https://geocoding-api.open-meteo.com/v1/search?"
                    + urllib.parse.urlencode({"name": city, "count": 1}))
    if not geo.get("results"):
        return f"I couldn't find a city called '{city}'."
    place = geo["results"][0]
    query = urllib.parse.urlencode({
        "latitude": place["latitude"], "longitude": place["longitude"],
        "current": "temperature_2m,apparent_temperature,weather_code",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "timezone": "auto", "forecast_days": 1,
    })
    data = _get_json("https://api.open-meteo.com/v1/forecast?" + query)
    cur, day = data["current"], data["daily"]
    desc = WEATHER_CODES.get(cur["weather_code"], "unsettled weather")
    rain = day["precipitation_probability_max"][0] or 0
    return (f"{place['name']}: {cur['temperature_2m']:.0f}C (feels like "
            f"{cur['apparent_temperature']:.0f}C), {desc}. Today "
            f"{day['temperature_2m_min'][0]:.0f} to {day['temperature_2m_max'][0]:.0f}C, "
            f"rain chance {rain}%.")


# ---------------------------------------------------------------- phone tools
@tool("Open an app on the phone. Any app name, or: music player, gallery, calculator, "
      "messages, contacts, email, browser, calendar, clock, dialer, camera, settings",
      "name")
def phone_open_app(name):
    return _do(f"open {name} on my phone")


@tool("Close (force-stop) an app on the phone", "name")
def phone_close_app(name):
    return _do(f"close {name} on my phone")


@tool("Call a contact or number. The user is asked to confirm before it dials.",
      "contact: name or number")
def phone_call(contact):
    return _do(f"call {contact} on my phone")


@tool("Send an SMS. The user is asked to confirm before it sends.",
      "contact: name or number, message: the text to send")
def phone_text(contact, message):
    return _do(f"text {contact} saying {message} on my phone")


CALL_ACTIONS = {
    "answer": "answer the call on my phone",
    "hangup": "hang up the call on my phone",
    "hold": "put the call on hold on my phone",
    "resume": "resume the call on my phone",
    "mute": "mute my mic on my phone",
    "unmute": "unmute my mic on my phone",
    "speaker": "toggle the speaker on my phone",
}


@tool("Control a phone call", "action: answer|hangup|hold|resume|mute|unmute|speaker")
def phone_call_control(action):
    key = str(action).strip().lower()
    if key not in CALL_ACTIONS:
        return "Unknown call action. Options: " + ", ".join(CALL_ACTIONS)
    return _do(CALL_ACTIONS[key])


@tool("Set phone media volume", "level: number 0-100, or up, or down, or mute")
def phone_volume(level):
    s = str(level).strip().lower()
    if re.search(r"\d", s):
        return _do(f"set my phone volume to {_num(s)}%")
    if s in ("up", "louder", "increase"):
        return _do("phone volume up")
    if s in ("down", "quieter", "decrease", "lower"):
        return _do("phone volume down")
    return _do("phone mute")


@tool("Set phone screen brightness", "percent: number 0-100")
def phone_brightness(percent):
    return _do(f"set phone brightness to {_num(percent)}%")


@tool("Turn a phone setting on or off",
      "setting: wifi|bluetooth|dark mode|do not disturb|airplane mode|auto rotate, "
      "state: on|off")
def phone_toggle(setting, state):
    state = "off" if str(state).strip().lower() in ("off", "disable", "false", "0") else "on"
    return _do(f"phone {setting} {state}")


PHONE_ACTIONS = {
    "home": "phone home", "back": "phone back", "recents": "phone recent apps",
    "lock": "lock my phone", "unlock": "unlock my phone", "wake": "phone wake",
    "notifications": "phone notifications",
    "close notifications": "close phone notifications",
    "camera": "open camera on my phone", "take photo": "take a photo on my phone",
    "settings": "open settings on my phone", "play": "phone play", "pause": "phone pause",
    "next": "phone next", "previous": "phone previous",
}


@tool("Press a phone navigation or media button",
      "action: " + "|".join(PHONE_ACTIONS))
def phone_action(action):
    key = str(action).strip().lower()
    if key not in PHONE_ACTIONS:
        return "Unknown phone action. Options: " + ", ".join(PHONE_ACTIONS)
    return _do(PHONE_ACTIONS[key])


PHONE_INFO = {
    "battery": "phone battery", "screenshot": "phone screenshot",
    "current app": "what app is open on my phone", "scan apps": "scan phone apps",
}


@tool("Get info from the phone", "what: battery|screenshot|current app|scan apps")
def phone_info(what):
    key = str(what).strip().lower()
    if key not in PHONE_INFO:
        return "Unknown phone info. Options: " + ", ".join(PHONE_INFO)
    return _do(PHONE_INFO[key])


@tool("Google something in the phone's browser", "query")
def phone_search(query):
    return _do(f"search {query} on my phone")
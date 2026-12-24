"""SOULEN offline PC commands (Step 2). No internet, no tokens."""
import re
import subprocess
import threading
import urllib.parse
from datetime import datetime, timedelta

import psutil

try:
    import winsound
except ImportError:  # not on Windows
    winsound = None


def _confirm(prompt: str) -> bool:
    """Ask for a typed yes before anything destructive."""
    try:
        answer = input(f"  [confirm] {prompt} [y/N] ")
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.strip().lower() in ("y", "yes")


# Only apps in this list can be opened. Add your own here.
APPS = {
    "notepad": "notepad",
    "calculator": "calc",
    "paint": "mspaint",
    "file explorer": "explorer",
    "explorer": "explorer",
    "chrome": "chrome",
    "browser": "chrome",
    "brave": "brave",
    "vs code": "code",
    "spotify": "spotify:",
    "task manager": "taskmgr",
    "settings": "ms-settings:",
    "Brave": "brave",
}

UNIT_SECONDS = {"second": 1, "sec": 1, "minute": 60, "min": 60, "hour": 3600, "hr": 3600}


def _ring(message: str) -> None:
    """Called when a timer or alarm fires."""
    print(f"\n  *** {message} ***")
    if winsound:
        for _ in range(3):
            winsound.Beep(1000, 300)
    print("You > ", end="", flush=True)


def _schedule(seconds: float, message: str) -> None:
    t = threading.Timer(seconds, _ring, args=(message,))
    t.daemon = True  # won't block SOULEN from exiting
    t.start()


def current_time(text: str):
    if re.search(r"\btime\b", text):
        return datetime.now().strftime("It's %I:%M %p.")
    return None


def current_date(text: str):
    if re.search(r"\bdate\b|what day", text):
        return datetime.now().strftime("Today is %A, %d %B %Y.")
    return None


def system_stats(text: str):
    if not re.search(r"\b(cpu|ram|memory|battery|disk|stats|system)\b", text):
        return None
    cpu = psutil.cpu_percent(interval=0.5)
    ram = psutil.virtual_memory()
    disk = psutil.disk_usage("C:\\")
    lines = [
        f"CPU: {cpu}%",
        f"RAM: {ram.percent}% used ({ram.used / 1e9:.1f} of {ram.total / 1e9:.1f} GB)",
        f"Disk C: {disk.percent}% used",
    ]
    battery = psutil.sensors_battery()
    if battery:
        lines.append(f"Battery: {battery.percent:.0f}%")
    return "\n".join(lines)


def set_timer(text: str):
    if "timer" not in text:
        return None
    m = re.search(r"(\d+)\s*(second|sec|minute|min|hour|hr)s?", text)
    if not m:
        return "How long? Try: set a timer for 5 minutes."
    amount, unit = int(m.group(1)), m.group(2)
    _schedule(amount * UNIT_SECONDS[unit], f"Timer done ({amount} {unit})")
    return f"Timer set for {amount} {unit}."


def set_alarm(text: str):
    if "alarm" not in text:
        return None
    m = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", text)
    if not m:
        return "What time? Try: set an alarm for 7:30 am."
    hour, minute, meridian = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if meridian == "pm" and hour < 12:
        hour += 12
    elif meridian == "am" and hour == 12:
        hour = 0
    if hour > 23 or minute > 59:
        return "That doesn't look like a valid time."

    now = datetime.now()
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    _schedule((target - now).total_seconds(), f"ALARM {target.strftime('%I:%M %p')}")
    return f"Alarm set for {target.strftime('%I:%M %p')} ({target.strftime('%A')})."


def open_app(text: str):
    m = re.match(r"\s*(?:open|launch)\s+(.+)", text)
    if not m:
        return None
    name = re.sub(r"^(the|my)\s+", "", m.group(1).strip())

    # Handle compound commands: "open brave and search Dark Souls"
    search_match = re.search(
        r"\b(?:and\s+search|to\s+search|and\s+google)\b\s+(.+?)\s*$", name, re.I
    )
    search_query = None
    if search_match:
        # strip a leading "for" so "search for dark souls" -> "dark souls"
        search_query = re.sub(r"^for\s+", "", search_match.group(1), flags=re.I)
        search_query = re.sub(r"\b(on|in|my|the)\b\s*$", "", search_query).strip()
        name = name[: search_match.start()].strip()

    for key, target in APPS.items():
        if key in name:
            subprocess.Popen(f'start "" "{target}"', shell=True)
            if search_query:
                url = f"https://www.google.com/search?q={urllib.parse.quote(search_query)}"
                # Open the search in the same app if it looks like a browser
                if key in ("chrome", "browser", "brave", "edge", "firefox", "opera"):
                    subprocess.Popen(f'start {target} "{url}"', shell=True)
                else:
                    subprocess.Popen(f'start "" "{url}"', shell=True)
                return f"Opening {key} and searching for '{search_query}'."
            return f"Opening {key}."
    return f"I don't know an app called '{name}'. Add it to APPS in pc_commands.py."


def search_web(text: str):
    """Search the web in a browser. Matches 'search X' or 'search X on brave/chrome'."""
    m = re.search(
        r"\bsearch\b(?:\s+for)?\s+(.+?)(?:\s+(?:on|in)\s+(.+?))?\s*$", text
    )
    if not m or not m.group(1).strip():
        return None
    query = re.sub(r"\b(on|in|my|the)\b\s*$", "", m.group(1)).strip()
    browser = (m.group(2) or "").strip()
    if not query:
        return None

    target = None
    browser_name = "default browser"
    if browser:
        for key, app in APPS.items():
            if key in browser:
                target = app
                browser_name = key
                break

    url = f"https://www.google.com/search?q={urllib.parse.quote(query)}"
    if target and target in ("chrome", "brave", "edge", "firefox", "opera"):
        subprocess.Popen(f'start {target} "{url}"', shell=True)
    elif target:
        subprocess.Popen(f'start "" "{target}"', shell=True)
        subprocess.Popen(f'start "" "{url}"', shell=True)
    else:
        subprocess.Popen(f'start "" "{url}"', shell=True)
    return f"Searching for '{query}' on {browser_name}."

def browser_search(text: str):
    """'search for X' / 'google X' / 'look up X' -> opens the results in your browser."""
    import os
    import webbrowser
    from pathlib import Path
    from urllib.parse import quote_plus

    from commands.phone_adb import _raw  # the sentence exactly as you said it

    raw = _raw(text)
    m = re.match(
        r"^\s*(?:please\s+)?(?:search|google|look\s*up)(?:\s+for|\s+up)?\s+(.+?)"
        r"(?:\s+(?:on|in|using)\s+(?:the\s+)?(brave|chrome|edge|firefox|opera))?\s*[.!?]*$",
        raw, re.I)
    if not m:
        return None
    if re.search(r"\b(?:on|in|from)\s+(?:my\s+)?(?:phone|mobile)\b", raw, re.I):
        return None  # phone searches are handled by the phone rules
    query = m.group(1).strip()
    browser = (m.group(2) or "").strip()
    if not query:
        return None

    url = os.environ.get("SEARCH_URL", "https://www.google.com/search?q=") + quote_plus(query)
    choice = browser or os.environ.get("BROWSER", "default").strip().lower()
    home = Path.home()
    paths = {
        "brave": [r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
                  r"C:\Program Files (x86)\BraveSoftware\Brave-Browser\Application\brave.exe",
                  str(home / "AppData" / "Local" / "BraveSoftware" / "Brave-Browser" / "Application" / "brave.exe")],
        "chrome": [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                   r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                   str(home / "AppData" / "Local" / "Google" / "Chrome" / "Application" / "chrome.exe")],
    }
    for p in paths.get(choice, []):
        if Path(p).exists():
            subprocess.Popen([p, url])
            return f"Searching for '{query}' in {choice.title()}."
    webbrowser.open(url)
    note = "" if choice == "default" else f" ({choice} not found, used your default browser)"
    return f"Searching for '{query}'{note}."

def close_app(text: str):
    """Close one or more running apps. 'close chrome', 'close chrome and explorer'"""
    m = re.search(r"\b(?:close|kill|exit|quit)\s+(?:the\s+)?(?:app\s+)?(.+?)\s*$", text, re.I)
    if not m:
        return None
    names_raw = m.group(1).strip().lower()
    if not names_raw:
        return None

    # Split multiple apps: "chrome and explorer", "chrome, notepad", "chrome & brave", "chrome,notepad"
    parts = re.split(r"\s*[,&]\s*|\s+and\s+", names_raw)

    # Map friendly names to process names
    proc_map = {
        "notepad": "notepad.exe",
        "calculator": "Calculator.exe",
        "calc": "Calculator.exe",
        "paint": "mspaint.exe",
        "chrome": "chrome.exe",
        "browser": "chrome.exe",
        "brave": "brave.exe",
        "edge": "msedge.exe",
        "firefox": "firefox.exe",
        "opera": "opera.exe",
        "spotify": "Spotify.exe",
        "task manager": "taskmgr.exe",
        "vs code": "Code.exe",
        "code": "Code.exe",
        "file explorer": "explorer.exe",
        "windows explorer": "explorer.exe",
        "explorer": "explorer.exe",
        "settings": "SystemSettings.exe",
    }

    targets = []
    for part in parts:
        part = part.strip()
        if not part:
            continue
        proc_name = proc_map.get(part, part if part.endswith(".exe") else part + ".exe")
        targets.append(proc_name)

    if not targets:
        return None

    target_list = ", ".join(targets)
    if not _confirm(f"Close {target_list}?"):
        return "Cancelled."

    results = []
    for target_proc in targets:
        found = False
        try:
            for proc in psutil.process_iter(["pid", "name"]):
                try:
                    if proc.info["name"] and proc.info["name"].lower() == target_proc.lower():
                        proc.terminate()
                        found = True
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
        except Exception:
            pass
        if found:
            results.append(f"Closed {target_proc}.")
        else:
            results.append(f"No running process found for {target_proc}.")

    return "\n".join(results)


def list_running_apps(text: str):
    """List currently running user applications. 'what apps are running'"""
    if not re.search(r"\b(?:running\s+apps|running\s+processes|what\s+apps|open\s+apps|list\s+processes)\b", text, re.I):
        return None

    # Common system processes to hide (keeps output readable)
    hide = {
        "system idle process", "system", "registry", "smss.exe", "csrss.exe",
        "wininit.exe", "services.exe", "lsass.exe", "svchost.exe", "fontdrvhost.exe",
        "dwm.exe", "ctfmon.exe", "conhost.exe", "explorer.exe", "searchindexer.exe",
        "dllhost.exe", "taskhostw.exe", "spoolsv.exe", "wmiprvse.exe",
    }

    apps = []
    try:
        for proc in psutil.process_iter(["pid", "name", "cpu_percent", "memory_info"]):
            try:
                name = proc.info["name"]
                if not name:
                    continue
                if name.lower() in hide:
                    continue
                cpu = proc.info["cpu_percent"] or 0
                mem = proc.info["memory_info"]
                mem_mb = mem.rss / 1e6 if mem else 0
                apps.append((name, cpu, mem_mb))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
    except Exception as e:
        return f"Couldn't list processes: {e}"

    if not apps:
        return "No user applications running."

    apps.sort(key=lambda x: x[2], reverse=True)
    lines = ["Running apps (top by memory):"]
    for name, cpu, mem in apps[:15]:
        lines.append(f"  {name} — CPU: {cpu:.1f}% RAM: {mem:.0f}MB")
    return "\n".join(lines)


def kill_process(text: str):
    """Force-kill one or more processes. 'kill process chrome.exe', 'kill process chrome and notepad'"""
    m = re.search(r"\bkill\s+process\s+(.+?)\s*$", text, re.I)
    if not m:
        return None
    names_raw = m.group(1).strip()
    if not names_raw:
        return None

    # Split multiple processes: "chrome.exe and notepad.exe", "chrome.exe, notepad.exe"
    parts = re.split(r"\s*[,&]\s*|\s+and\s+", names_raw)

    targets = []
    for part in parts:
        part = part.strip()
        if not part:
            continue
        if not part.endswith(".exe"):
            part += ".exe"
        targets.append(part)

    if not targets:
        return None

    target_list = ", ".join(targets)
    if not _confirm(f"Force kill {target_list}?"):
        return "Cancelled."

    results = []
    for proc_name in targets:
        found = False
        try:
            for proc in psutil.process_iter(["pid", "name"]):
                try:
                    if proc.info["name"] and proc.info["name"].lower() == proc_name.lower():
                        proc.kill()
                        found = True
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
        except Exception:
            pass
        if found:
            results.append(f"Force killed {proc_name}.")
        else:
            results.append(f"No process found: {proc_name}")

    return "\n".join(results)


def system_uptime(text: str):
    """How long the PC has been running. 'system uptime', 'how long since boot'"""
    if not re.search(r"\b(uptime|since\s+boot|how\s+long\s+(?:has\s+)?(?:the\s+)?(?:pc|computer|system)\s+(?:been\s+)?(?:on|running|up))\b", text, re.I):
        return None

    try:
        boot_time = psutil.boot_time()
        now = datetime.now().timestamp()
        diff = now - boot_time
        hours = int(diff // 3600)
        minutes = int((diff % 3600) // 60)
        days = hours // 24
        hours = hours % 24
        parts = []
        if days:
            parts.append(f"{days} day{'s' if days != 1 else ''}")
        if hours:
            parts.append(f"{hours} hour{'s' if hours != 1 else ''}")
        if minutes:
            parts.append(f"{minutes} minute{'s' if minutes != 1 else ''}")
        if not parts:
            parts.append("less than a minute")
        return f"PC has been up for {', '.join(parts)}."
    except Exception as e:
        return f"Couldn't get uptime: {e}"


def top_processes(text: str):
    """Top CPU or RAM consumers. 'top processes', 'top cpu', 'top ram'"""
    if not re.search(r"\b(top\s+(?:cpu|ram|memory|processes)|processes\s+by\s+(?:cpu|ram|memory))\b", text, re.I):
        return None

    sort_by_cpu = bool(re.search(r"\bcpu\b", text, re.I))
    try:
        procs = []
        for proc in psutil.process_iter(["pid", "name", "cpu_percent", "memory_info"]):
            try:
                cpu = proc.info["cpu_percent"] or 0
                mem = proc.info["memory_info"]
                mem_mb = mem.rss / 1e6 if mem else 0
                procs.append((proc.info["name"] or "unknown", cpu, mem_mb))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
    except Exception as e:
        return f"Couldn't get processes: {e}"

    procs.sort(key=lambda x: x[1 if sort_by_cpu else 2], reverse=True)
    label = "CPU" if sort_by_cpu else "RAM"
    lines = [f"Top processes by {label}:"]
    for name, cpu, mem in procs[:10]:
        lines.append(f"  {name} — CPU: {cpu:.1f}% RAM: {mem:.0f}MB")
    return "\n".join(lines)


def network_info(text: str):
    """Network info: IP addresses and connectivity. 'network info', 'my ip', 'internet status'"""
    if not re.search(r"\b(?:network\s+info|my\s+ip|ip\s+address|internet\s+status|network\s+status)\b", text, re.I):
        return None

    lines = []
    try:
        import socket
        hostname = socket.gethostname()
        local_ip = socket.gethostbyname(hostname)
        lines.append(f"Hostname: {hostname}")
        lines.append(f"Local IP: {local_ip}")
    except Exception as e:
        lines.append(f"Couldn't get local IP: {e}")

    # Check internet connectivity
    try:
        socket.create_connection(("1.1.1.1", 53), timeout=3).close()
        lines.append("Internet: online")
    except OSError:
        lines.append("Internet: offline")

    # Show network interfaces
    try:
        addrs = psutil.net_if_addrs()
        for iface, iface_addrs in addrs.items():
            for addr in iface_addrs:
                if addr.family == socket.AF_INET:
                    lines.append(f"{iface}: {addr.address}")
    except Exception as e:
        lines.append(f"Couldn't list interfaces: {e}")

    return "\n".join(lines)


# Order matters: first rule that returns a reply wins.
RULES = [
    set_timer,
    set_alarm,
    open_app,
    search_web,
    close_app,
    kill_process,
    list_running_apps,
    top_processes,
    system_uptime,
    network_info,
    system_stats,
    current_time,
    current_date,
]
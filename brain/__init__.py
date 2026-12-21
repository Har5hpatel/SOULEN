"""Command dispatcher: fixes small typos, then runs offline rules in order."""
import re
from pathlib import Path

from commands.pc_commands import APPS, RULES as PC_RULES
from commands.phone_adb import PHONE_APPS, PHONE_RULES, set_raw

RULES = PHONE_RULES + PC_RULES

VOCAB = sorted(
    {"time", "date", "what", "cpu", "ram", "memory", "battery", "disk",
     "stats", "system", "timer", "alarm", "open", "launch",
     "second", "seconds", "minute", "minutes", "hour", "hours",
     "phone", "screenshot", "volume", "brightness", "bluetooth",
     "notifications", "camera", "recent", "recents", "close", "unlock",
     "settings", "call", "answer", "speaker", "message", "mute", "unmute"}
    | {w for a in APPS for w in a.split()}
    | {w for a in PHONE_APPS for w in a.split()}
)
MANUAL = {"tme": "time", "opn": "open", "rma": "ram", "pcu": "cpu", "wat": "what", "wht": "what"}
PROTECTED = {"lunch", "state", "states", "status", "tamer", "stars", "data"}
UNMATCHED_LOG = Path(__file__).resolve().parent.parent / "unmatched_commands.txt"
ACTION_START = re.compile(
    r"^(open|close|turn|set|switch|enable|disable|take|show|go|lock|unlock|"
    r"increase|decrease|put|start|stop|launch|toggle|play|pause|skip|call|send|text)\b")


def _distance(a, b):
    d = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1): d[i][0] = i
    for j in range(len(b) + 1): d[0][j] = j
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            cost = 0 if a[i-1] == b[j-1] else 1
            d[i][j] = min(d[i-1][j] + 1, d[i][j-1] + 1, d[i-1][j-1] + cost)
            if i > 1 and j > 1 and a[i-1] == b[j-2] and a[i-2] == b[j-1]:
                d[i][j] = min(d[i][j], d[i-2][j-2] + 1)
    return d[len(a)][len(b)]


def _is_typo_of(word, target):
    d = _distance(word, target)
    if len(target) <= 4:
        return d == 1 and sorted(word) == sorted(target)
    if len(target) >= 9:
        return d <= 2
    return d <= 1


def fix_typos(text):
    def fix(match):
        word = match.group(0)
        if word in VOCAB or word in PROTECTED: return word
        if word in MANUAL: return MANUAL[word]
        if len(word) < 4: return word
        for target in VOCAB:
            if abs(len(word) - len(target)) <= 2 and _is_typo_of(word, target):
                return target
        return word
    return re.sub(r"[a-z]+", fix, text)


def dispatch(text: str, intercept: bool = True):
    """Offline rules. intercept=False lets unknown phrasing reach the AI brain."""
    text = re.sub(r"^(\w+),\s*", r"\1 ", text.strip())  # "Call, Mommy." -> "Call Mommy."
    set_raw(text)
    cleaned = fix_typos(text.lower())
    for rule in RULES:
        reply = rule(cleaned)
        if reply is not None:
            return reply
    if intercept and re.search(r"\b(phone|mobile)\b", cleaned) and ACTION_START.match(cleaned):
        with open(UNMATCHED_LOG, "a", encoding="utf-8") as f:
            f.write(text.strip() + "\n")
        return "I don't have a phone command for that yet. I saved it to unmatched_commands.txt."
    return None
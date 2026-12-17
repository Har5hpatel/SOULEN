"""SOULEN voice: push-to-talk, Whisper speech-to-text, Windows text-to-speech."""
import os
import subprocess
import time
from pathlib import Path

SAMPLE_RATE = 16000
ROOT = Path(__file__).resolve().parent.parent
NAMES_FILE = ROOT / "voice_names.txt"  # optional: one name per line, highest priority

BASE_PROMPT = ("Voice commands for a phone and PC assistant: call, text, open, close, "
               "set an alarm, set a timer, WhatsApp, YouTube, Instagram, Spotify, "
               "Chrome, volume, brightness.")

_whisper = None
_prompt = {"at": 0.0, "text": BASE_PROMPT}


def speak(text: str) -> None:
    """Say text out loud using Windows' built-in voice (no install needed)."""
    if not text:
        return
    ps = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.Speak($env:SOULEN_TEXT)"
    )
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            env={**os.environ, "SOULEN_TEXT": text},
            timeout=120,
        )
    except Exception as e:
        print(f"  [voice] speak failed: {e}")


def _vocab_prompt() -> str:
    """A hint for Whisper listing your contact names, so it spells them right."""
    if time.time() - _prompt["at"] < 600:
        return _prompt["text"]
    names = []
    if NAMES_FILE.exists():
        names += [ln.strip() for ln in
                  NAMES_FILE.read_text(encoding="utf-8").splitlines() if ln.strip()]
    try:
        from commands.phone_adb import contact_names
        names += [n.split()[0] for n in contact_names() if n.split()]
    except Exception:
        pass
    seen, unique = set(), []
    for n in names:
        if n.lower() not in seen:
            seen.add(n.lower())
            unique.append(n)
    text = BASE_PROMPT
    if unique:
        text += " Names: " + ", ".join(unique[:45]) + "."
    _prompt.update(at=time.time(), text=text)
    return text


def _get_whisper():
    """Load the speech model once. A new model downloads on first use."""
    global _whisper
    if _whisper is None:
        from faster_whisper import WhisperModel
        name = os.environ.get("WHISPER_MODEL", "small")
        print(f"  [voice] loading speech model '{name}'...")
        _whisper = WhisperModel(name, device="cpu", compute_type="int8")
    return _whisper


def listen() -> str:
    """Record from the mic until you press Enter, then return the text."""
    import numpy as np
    import sounddevice as sd

    chunks = []

    def callback(indata, frames, time_info, status):
        chunks.append(indata.copy())

    print("  [voice] listening... speak, then press Enter")
    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32", callback=callback):
        input()

    if not chunks:
        return ""
    audio = np.concatenate(chunks).flatten()
    if len(audio) < SAMPLE_RATE * 0.5:  # shorter than half a second
        return ""

    print("  [voice] transcribing...")
    segments, _ = _get_whisper().transcribe(
        audio,
        language="en",
        beam_size=5,
        temperature=0.0,
        vad_filter=True,
        condition_on_previous_text=False,
        initial_prompt=_vocab_prompt(),
    )
    return " ".join(s.text.strip() for s in segments).strip()
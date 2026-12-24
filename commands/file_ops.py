"""SOULEN file operations: folders, files, rename, copy, move, read, write."""
import os
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _expand_common(path_str: str) -> str:
    """Expand common folder names like downloads, desktop to real user paths."""
    s = path_str.strip().strip('"').strip("'")
    lower = s.lower()
    home = Path.home()
    mapping = {
        "downloads": home / "Downloads",
        "desktop": home / "Desktop",
        "documents": home / "Documents",
        "pictures": home / "Pictures",
        "music": home / "Music",
        "videos": home / "Videos",
    }
    for name, path in mapping.items():
        if lower == name:
            return str(path)
        if lower.startswith(name + "\\") or lower.startswith(name + "/"):
            rest = s[len(name):].strip("\\/")
            return str(path / rest) if rest else str(path)
    return s


def _clean_path_fillers(path_str: str) -> str:
    """Strip filler words from a spoken path: 'test.txt file located in downloads' -> 'test.txt downloads'"""
    s = path_str
    # Remove specific filler phrases first
    s = re.sub(r"\bfile\s+(?:located\s+in|named|called)\b", " ", s, flags=re.I)
    s = re.sub(r"\bthe\s+file\b(?!\s*\.\w+)", " ", s, flags=re.I)
    s = re.sub(r"\bmy\s+file\b(?!\s*\.\w+)", " ", s, flags=re.I)
    s = re.sub(r"\blocated\s+in\b", " ", s, flags=re.I)
    s = re.sub(r"\bfolder\b", " ", s, flags=re.I)
    s = re.sub(r"\bdirectory\b", " ", s, flags=re.I)
    s = re.sub(r"\bnamed\b", " ", s, flags=re.I)
    s = re.sub(r"\bcalled\b", " ", s, flags=re.I)
    s = re.sub(r"\bat\b", " ", s, flags=re.I)
    # Remove standalone "file" only if NOT part of a filename (not followed by .ext)
    s = re.sub(r"\bfile\b(?!\s*\.\w+)", " ", s, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _resolve(path: str) -> Path:
    """Turn a typed path into an absolute Path object."""
    p = Path(_expand_common(path))
    if not p.is_absolute():
        p = Path.cwd() / p

    # Replace fake user path placeholders like C:\Users\me\Downloads\...
    # with the real home folder so the AI's guessed paths actually work.
    try:
        parts = p.parts
        if (
            len(parts) >= 4
            and len(parts[0]) >= 2
            and parts[0][1] == ":"
            and parts[1].lower() == "users"
        ):
            real_home = Path.home()
            if parts[2].lower() != real_home.parts[2].lower():
                p = Path(*parts[:2], real_home.parts[2], *parts[3:])
    except Exception:
        pass

    return p


def _resolve_spoken_path(path_str: str) -> Path:
    r"""Resolve a path spoken in natural language.
    Handles: 'test.txt file located in downloads' -> Downloads/test.txt
             'downloads/test.txt' -> Downloads/test.txt
             'C:\Users\me\file.txt' -> real home folder
    """
    cleaned = _clean_path_fillers(path_str)
    parts = [x for x in cleaned.split() if x]

    # If last part is a known folder name and first part looks like a filename,
    # combine them: folder/filename
    if len(parts) >= 2:
        last = parts[-1].lower().rstrip(":")
        home = Path.home()
        folder_map = {
            "downloads": home / "Downloads",
            "desktop": home / "Desktop",
            "documents": home / "Documents",
            "pictures": home / "Pictures",
            "music": home / "Music",
            "videos": home / "Videos",
        }
        if last in folder_map:
            filename = " ".join(parts[:-1])
            return folder_map[last] / filename

    return _resolve(cleaned)


def _confirm(prompt: str) -> bool:
    """Ask for a typed yes before anything destructive."""
    try:
        answer = input(f"  [confirm] {prompt} [y/N] ")
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.strip().lower() in ("y", "yes")


def open_special(text: str):
    """Open common places: this pc, c drive, desktop, documents, etc."""
    m = re.match(r"\s*open\s+(.+)\s*$", text, re.I)
    if not m:
        return None
    name = re.sub(r"^(the|my|folder)\s+", "", m.group(1).strip().lower())

    # Drive shortcuts: c drive, d drive, e drive, ...
    dm = re.match(r"^([a-z])\s*(?:drive|disk)?\s*$", name)
    if dm:
        letter = dm.group(1).upper()
        p = Path(f"{letter}:\\")
        if p.exists():
            subprocess.Popen(f'explorer "{p}"', shell=True)
            return f"Opened {letter} drive."
        return f"{letter} drive isn't plugged in."

    special = {
        "this pc": ("shell:MyComputerFolder", "This PC"),
        "my computer": ("shell:MyComputerFolder", "This PC"),
        "computer": ("shell:MyComputerFolder", "This PC"),
        "recycle bin": ("shell:RecycleBinFolder", "Recycle Bin"),
    }
    if name in special:
        shell_cmd, label = special[name]
        subprocess.Popen(f'explorer "{shell_cmd}"', shell=True)
        return f"Opened {label}."

    home = Path.home()
    user_folders = {
        "desktop": home / "Desktop",
        "documents": home / "Documents",
        "downloads": home / "Downloads",
        "pictures": home / "Pictures",
        "music": home / "Music",
        "videos": home / "Videos",
    }
    if name in user_folders:
        p = user_folders[name]
        if p.exists():
            subprocess.Popen(f'explorer "{p}"', shell=True)
            return f"Opened {name}."
        return f"{name} folder not found."

    return None


def open_folder(text: str):
    """Open a folder in File Explorer. 'open folder C:\\Users\\me\\Documents'"""
    m = re.search(r"\bopen\s+folder\s+(.+)\s*$", text, re.I)
    if not m:
        return None
    p = _resolve_spoken_path(m.group(1))
    if not p.exists():
        return f"Folder not found: {p}"
    if not p.is_dir():
        return f"That's not a folder: {p}"
    subprocess.Popen(f'explorer "{p}"', shell=True)
    return f"Opened folder {p}"


def open_file(text: str):
    """Open a file in its default app. 'open file C:\\notes.txt'"""
    m = re.search(r"\bopen\s+file\s+(.+)\s*$", text, re.I)
    if not m:
        return None
    p = _resolve_spoken_path(m.group(1))
    if not p.exists() or not p.is_file():
        return f"File not found: {p}"
    os.startfile(str(p))
    return f"Opened {p}"


def create_file(text: str):
    """Create a file. 'create file C:\\notes.txt' or 'create file ... with content hello'"""
    m = re.search(r"\bcreate\s+file\s+(.+?)(?:\s+with\s+content\s+(.+))?\s*$", text, re.I)
    if not m:
        m = re.search(r"\bmake\s+file\s+(.+)\s*$", text, re.I)
        if not m:
            return None
        path_str, content = m.group(1), ""
    else:
        path_str, content = m.group(1), m.group(2) or ""
    p = _resolve_spoken_path(path_str)
    if p.exists() and not _confirm(f"Overwrite existing file {p}?"):
        return "Cancelled."
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return f"Created file {p}" + (f" with content: {content}" if content else "")
    except Exception as e:
        return f"Couldn't create file: {e}"


def create_folder(text: str):
    """Create a folder. 'create folder C:\\Projects'"""
    m = re.search(r"\b(?:create|make|new)\s+folder\s+(.+)\s*$", text, re.I)
    if not m:
        return None
    p = _resolve_spoken_path(m.group(1))
    try:
        p.mkdir(parents=True, exist_ok=True)
        return f"Created folder {p}"
    except Exception as e:
        return f"Couldn't create folder: {e}"


def rename_file(text: str):
    """Rename a file/folder. 'rename C:\\old.txt to C:\\new.txt'"""
    m = re.search(r"\brename\s+(.+)\s+to\s+(.+)\s*$", text, re.I)
    if not m:
        return None
    src = _resolve_spoken_path(m.group(1))
    dst = _resolve_spoken_path(m.group(2))
    if not src.exists():
        return f"Not found: {src}"
    if not _confirm(f"Rename {src} to {dst}?"):
        return "Cancelled."
    try:
        src.rename(dst)
        return f"Renamed {src} to {dst}"
    except Exception as e:
        return f"Couldn't rename: {e}"


def copy_file(text: str):
    """Copy a file/folder. 'copy C:\\src.txt to C:\\dst.txt'"""
    m = re.search(r"\bcopy\s+(.+)\s+to\s+(.+)\s*$", text, re.I)
    if not m:
        return None
    src = _resolve_spoken_path(m.group(1))
    dst = _resolve_spoken_path(m.group(2))
    if not src.exists():
        return f"Not found: {src}"
    if not _confirm(f"Copy {src} to {dst}?"):
        return "Cancelled."
    try:
        if src.is_dir():
            shutil.copytree(src, dst, dirs_exist_ok=True)
        else:
            shutil.copy2(src, dst)
        return f"Copied {src} to {dst}"
    except Exception as e:
        return f"Couldn't copy: {e}"


def move_file(text: str):
    """Move (cut/paste) a file/folder. 'move C:\\src.txt to C:\\dst.txt'"""
    m = re.search(r"\b(?:move|cut|paste)\s+(.+)\s+to\s+(.+)\s*$", text, re.I)
    if not m:
        return None
    src = _resolve_spoken_path(m.group(1))
    dst = _resolve_spoken_path(m.group(2))
    if not src.exists():
        return f"Not found: {src}"
    if not _confirm(f"Move {src} to {dst}?"):
        return "Cancelled."
    try:
        shutil.move(str(src), str(dst))
        return f"Moved {src} to {dst}"
    except Exception as e:
        return f"Couldn't move: {e}"


def copy_file_content(text: str):
    """Copy content from one file and paste into another.
    'copy everything in test.txt to test2.txt'
    'copy contents of test.txt in test2.txt'
    'copy test.txt and paste in test2.txt'
    'paste test.txt into test2.txt'
    """
    m = re.match(
        r"\s*(?:please\s+)?"
        r"(?:"
        r"copy\s+(?:everything\s+in|contents?\s+of|the\s+contents?\s+of)\s*"
        r"(?:'([^']*)'|\"([^\"]*)\"|(.+?))"
        r"\s+(?:and\s+)?(?:paste|to|into|in)\s+"
        r"(?:the\s+)?(?:file\s+)?(.+?)\s*$"
        r"|"
        r"copy\s+(?:'([^']*)'|\"([^\"]*)\"|(.+?))\s+and\s+paste\s+in\s+"
        r"(?:the\s+)?(?:file\s+)?(.+?)\s*$"
        r"|"
        r"paste\s+(?:'([^']*)'|\"([^\"]*)\"|(.+?))\s+into\s+"
        r"(?:the\s+)?(?:file\s+)?(.+?)\s*$"
        r")",
        text, re.I | re.S)
    if not m:
        return None
    # Group mapping: 3 alt patterns
    # Pattern 1: groups 1,2,3 = src, group 4 = dst
    # Pattern 2: groups 5,6,7 = src, group 8 = dst
    # Pattern 3: groups 9,10,11 = src, group 12 = dst
    src_str = (m.group(1) or m.group(2) or m.group(3) or
               m.group(5) or m.group(6) or m.group(7) or
               m.group(9) or m.group(10) or m.group(11) or "").strip()
    dst_str = (m.group(4) or m.group(8) or m.group(12) or "").strip()
    # Strip leading prepositions that may have leaked into the destination
    dst_str = re.sub(r"^(?:in|to|into|at|on|from)\s+", "", dst_str, flags=re.I).strip()
    if not src_str or not dst_str:
        return None

    src = _resolve_spoken_path(src_str)
    dst = _resolve_spoken_path(dst_str)
    if not src.exists() or not src.is_file():
        return f"Source file not found: {src}"
    if not _confirm(f"Copy content from {src} to {dst}?"):
        return "Cancelled."
    try:
        content = src.read_text(encoding="utf-8", errors="replace")
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(content, encoding="utf-8")
        return f"Copied content from {src} to {dst}"
    except Exception as e:
        return f"Couldn't copy content: {e}"


def open_file_with_app(text: str):
    """Open a file with a specific app. 'open C:\\file.txt with notepad'"""
    m = re.search(r"\bopen\s+(.+)\s+(?:with|using)\s+(.+)\s*$", text, re.I)
    if not m:
        return None
    p = _resolve_spoken_path(m.group(1))
    app = m.group(2).strip()
    if not p.exists():
        return f"Not found: {p}"
    try:
        subprocess.Popen(f'start "" "{app}" "{p}"', shell=True)
        return f"Opened {p} with {app}"
    except Exception as e:
        return f"Couldn't open: {e}"


def read_file(text: str):
    """Read a file's contents. 'read C:\\notes.txt'"""
    m = re.search(r"\b(?:read|show|cat)\s+(.+)\s*$", text, re.I)
    if not m:
        return None
    p = _resolve_spoken_path(m.group(1))
    if not p.exists() or not p.is_file():
        return f"File not found: {p}"
    try:
        data = p.read_text(encoding="utf-8", errors="replace")
        if len(data) > 2000:
            data = data[:2000] + "\n... (truncated)"
        return f"Contents of {p}:\n{data}"
    except Exception as e:
        return f"Couldn't read: {e}"


def _extract_quoted(text: str):
    """Pull out quoted text if present, else return the raw capture groups."""
    m = re.match(r"\s*(?:'([^']*)'|\"([^\"]*)\"|(.+?))\s*$", text, re.S)
    if not m:
        return ""
    return (m.group(1) or m.group(2) or m.group(3) or "").strip()


def _edit_insert_under(path_str: str, content: str, anchor: str) -> str:
    """Insert content on the line right after the line containing anchor."""
    p = _resolve_spoken_path(path_str)
    if not _confirm(f"Write '{content}' under '{anchor}' in {p}?"):
        return "Cancelled."
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        existing = p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""
        lines = existing.splitlines(keepends=True)
        new_lines = []
        inserted = False
        for line in lines:
            new_lines.append(line)
            if anchor in line and not inserted:
                if not line.endswith("\n"):
                    new_lines.append("\n")
                new_lines.append(content + "\n")
                inserted = True
        if not inserted:
            # Anchor not found: append side-by-side with space at end
            if existing and not existing.endswith((" ", "\n")):
                existing += " "
            existing += content
            new_lines = [existing]
        p.write_text("".join(new_lines), encoding="utf-8")
        where = f"under '{anchor}'" if inserted else "(anchor not found, appended)"
        return f"Wrote '{content}' {where} in {p}"
    except Exception as e:
        return f"Couldn't write: {e}"


def _edit_append_side_by_side(path_str: str, content: str) -> str:
    """Append content to the end of file with a space separator."""
    p = _resolve_spoken_path(path_str)
    if not _confirm(f"Write to {p}?"):
        return "Cancelled."
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        existing = p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""
        if existing and not existing.endswith((" ", "\n", "\t")):
            existing += " "
        new_content = existing + content
        p.write_text(new_content, encoding="utf-8")
        return f"Wrote '{content}' to {p}"
    except Exception as e:
        return f"Couldn't write: {e}"


def _edit_append_newline(path_str: str, content: str) -> str:
    """Append content to the end of file on a new line."""
    p = _resolve_spoken_path(path_str)
    if not _confirm(f"Append to {p}?"):
        return "Cancelled."
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        existing = p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""
        if existing and not existing.endswith("\n"):
            existing += "\n"
        new_content = existing + content
        p.write_text(new_content, encoding="utf-8")
        return f"Appended '{content}' to {p}"
    except Exception as e:
        return f"Couldn't append: {e}"


def _edit_replace(path_str: str, old_text: str, new_text: str) -> str:
    """Replace old_text with new_text inside the file."""
    p = _resolve_spoken_path(path_str)
    if not _confirm(f"Replace '{old_text}' with '{new_text}' in {p}?"):
        return "Cancelled."
    try:
        if not p.exists():
            return f"File not found: {p}"
        existing = p.read_text(encoding="utf-8", errors="replace")
        if old_text not in existing:
            return f"Couldn't find '{old_text}' in {p}"
        new_content = existing.replace(old_text, new_text)
        p.write_text(new_content, encoding="utf-8")
        return f"Replaced '{old_text}' with '{new_text}' in {p}"
    except Exception as e:
        return f"Couldn't replace: {e}"


def _edit_overwrite(path_str: str, content: str) -> str:
    """Completely overwrite the file with new content."""
    p = _resolve_spoken_path(path_str)
    if not _confirm(f"Overwrite {p}?"):
        return "Cancelled."
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return f"Overwrote {p}"
    except Exception as e:
        return f"Couldn't overwrite: {e}"


def write_file(text: str):
    """Flexible file writer/editor using simple English.

    Examples:
      write "welcome harsh" in test.txt
      write hello in downloads\notes.txt
      write "hello" under "Harsh Hemik" in file.txt
      add "hello" after "Harsh" in notes.txt
      paste "hello" in test.txt
      replace "old" with "new" in file.txt
      overwrite file.txt with "brand new content"
    """
    text = text.strip()

    # --- Pattern 1: write/append/add <content> under/after/below <anchor> in/to <file> ---
    m = re.match(
        r"\s*(?:please\s+)?(write|append|add|modify|put)\s+"
        r"(?:'([^']*)'|\"([^\"]*)\"|(.+?))"
        r"\s+(?:under|after|below|beneath)\s+"
        r"(?:'([^']*)'|\"([^\"]*)\"|(.+?))"
        r"\s+(?:in|to|into|inside|with|on|at)\s+"
        r"(?:the\s+)?(?:file\s+)?(.+?)\s*$",
        text, re.I | re.S)
    if m:
        content = (m.group(2) or m.group(3) or m.group(4) or "").strip()
        anchor = (m.group(5) or m.group(6) or m.group(7) or "").strip()
        path_str = m.group(8).strip()
        if content and anchor and path_str:
            return _edit_insert_under(path_str, content, anchor)

    # --- Pattern 2: paste <content> in/to <file> (append with newline) ---
    m = re.match(
        r"\s*(?:please\s+)?paste\s+"
        r"(?:'([^']*)'|\"([^\"]*)\"|(.+?))"
        r"\s+(?:in|to|into|inside|with|on|at)\s+"
        r"(?:the\s+)?(?:file\s+)?(.+?)\s*$",
        text, re.I | re.S)
    if m:
        content = (m.group(1) or m.group(2) or m.group(3) or "").strip()
        path_str = m.group(4).strip()
        if content and path_str:
            return _edit_append_newline(path_str, content)

    # --- Pattern 3: replace <old> with <new> in/to <file> ---
    m = re.match(
        r"\s*(?:please\s+)?(replace|modify|change)\s+"
        r"(?:'([^']*)'|\"([^\"]*)\"|(.+?))"
        r"\s+(?:with|to|into)\s+"
        r"(?:'([^']*)'|\"([^\"]*)\"|(.+?))"
        r"\s+(?:in|to|into|inside|with|on|at)\s+"
        r"(?:the\s+)?(?:file\s+)?(.+?)\s*$",
        text, re.I | re.S)
    if m:
        old_text = (m.group(2) or m.group(3) or m.group(4) or "").strip()
        new_text = (m.group(5) or m.group(6) or m.group(7) or "").strip()
        path_str = m.group(8).strip()
        if old_text and new_text and path_str:
            return _edit_replace(path_str, old_text, new_text)

    # --- Pattern 4: overwrite <file> with <content> ---
    m = re.match(
        r"\s*(?:please\s+)?overwrite\s+"
        r"(?:the\s+)?(?:file\s+)?(.+?)\s+"
        r"with\s+"
        r"(?:'([^']*)'|\"([^\"]*)\"|(.+?))"
        r"\s*$",
        text, re.I | re.S)
    if m:
        path_str = m.group(1).strip()
        content = (m.group(2) or m.group(3) or "").strip()
        if content and path_str:
            return _edit_overwrite(path_str, content)

    # --- Pattern 5: plain write/append/add <content> in/to <file> (side-by-side with space) ---
    m = re.match(
        r"\s*(?:please\s+)?(write|append|add|modify|put)\s+"
        r"(?:'([^']*)'|\"([^\"]*)\"|(.+?))"
        r"\s+(?:in|to|into|inside|with|on|at)\s+"
        r"(?:the\s+)?(?:file\s+)?(.+?)\s*$",
        text, re.I | re.S)
    if m:
        content = (m.group(2) or m.group(3) or m.group(4) or "").strip()
        path_str = m.group(5).strip()
        if content and path_str:
            return _edit_append_side_by_side(path_str, content)

    return None


def delete_file(text: str):
    """Delete a file or folder. 'delete C:\\notes.txt'"""
    m = re.search(r"\b(?:delete|remove|erase)\s+(.+)\s*$", text, re.I)
    if not m:
        return None
    p = _resolve_spoken_path(m.group(1))
    if not p.exists():
        return f"Not found: {p}"
    if not _confirm(f"Delete {p}?"):
        return "Cancelled."
    try:
        if p.is_dir():
            shutil.rmtree(p)
        else:
            p.unlink()
        return f"Deleted {p}"
    except Exception as e:
        return f"Couldn't delete: {e}"


def list_folder(text: str):
    """List folder contents. 'list C:\\Users\\me\\Documents'"""
    m = (re.search(r"\b(?:list|show)\s+(?:folder\s+)?(.+)\s*$", text, re.I)
         or re.search(r"\bwhat's?\s+in\s+(.+)\s*$", text, re.I)
         or re.search(r"\bcontents\s+of\s+(.+)\s*$", text, re.I))
    if not m:
        return None
    p = _resolve_spoken_path(m.group(1))
    if not p.exists() or not p.is_dir():
        return f"Folder not found: {p}"
    try:
        items = sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))
        if not items:
            return f"Folder {p} is empty."
        lines = [f"Contents of {p}:"]
        for item in items:
            mark = " [DIR]" if item.is_dir() else ""
            lines.append(f"  {item.name}{mark}")
        return "\n".join(lines)
    except Exception as e:
        return f"Couldn't list: {e}"


def notedown(text: str):
    """Copy clipboard contents to a new timestamped .txt file, open in Notepad, save to D drive.
    'notedown this url' | 'notedown this text' | 'save clipboard to file' | 'take a note'"""
    if not re.search(r"\b(notedown|take\s+a\s+note|save\s+clipboard|clipboard\s+to\s+file)\b", text, re.I):
        return None

    # Read clipboard via PowerShell (Windows, no extra deps)
    ps = "Add-Type -AssemblyName System.Windows.Forms; [System.Windows.Forms.Clipboard]::GetText()"
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True, text=True, timeout=15
        )
        clipboard_text = result.stdout.strip()
    except Exception as e:
        return f"Couldn't read clipboard: {e}"

    if not clipboard_text:
        return "Clipboard is empty. Copy some text or a URL first, then say 'notedown this'."

    # Build save folder: D:\SOULEN\Notes, fall back to C:\SOULEN\Notes, then current dir
    save_dir = Path("D:/SOULEN/Notes")
    if not Path("D:/").exists():
        save_dir = Path("C:/SOULEN/Notes")
    try:
        save_dir.mkdir(parents=True, exist_ok=True)
    except Exception:
        save_dir = Path.cwd() / "Notes"
        save_dir.mkdir(parents=True, exist_ok=True)

    from datetime import datetime
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    note_file = save_dir / f"note_{stamp}.txt"

    try:
        note_file.write_text(clipboard_text, encoding="utf-8")
    except Exception as e:
        return f"Couldn't save note: {e}"

    # Open in Notepad
    try:
        subprocess.Popen(f'notepad "{note_file}"', shell=True)
    except Exception as e:
        return f"Saved to {note_file} but couldn't open Notepad: {e}"

    return f"Saved clipboard to {note_file} and opened it in Notepad."


# Order matters: first rule that returns a reply wins.
FILE_RULES = [
    open_special,
    open_folder,
    open_file,
    create_file,
    create_folder,
    rename_file,
    copy_file_content,   # must come before copy_file (broader pattern)
    copy_file,
    move_file,
    open_file_with_app,
    read_file,
    write_file,
    delete_file,
    list_folder,
    notedown,
]

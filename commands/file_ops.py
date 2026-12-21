"""SOULEN file operations: folders, files, rename, copy, move, read, write."""
import os
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _resolve(path: str) -> Path:
    """Turn a typed path into an absolute Path object."""
    p = Path(path.strip().strip('"').strip("'"))
    if not p.is_absolute():
        p = Path.cwd() / p
    return p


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
    p = _resolve(m.group(1))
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
    p = _resolve(m.group(1))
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
    p = _resolve(path_str)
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
    p = _resolve(m.group(1))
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
    src = _resolve(m.group(1))
    dst = _resolve(m.group(2))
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
    src = _resolve(m.group(1))
    dst = _resolve(m.group(2))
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
    src = _resolve(m.group(1))
    dst = _resolve(m.group(2))
    if not src.exists():
        return f"Not found: {src}"
    if not _confirm(f"Move {src} to {dst}?"):
        return "Cancelled."
    try:
        shutil.move(str(src), str(dst))
        return f"Moved {src} to {dst}"
    except Exception as e:
        return f"Couldn't move: {e}"


def open_file_with_app(text: str):
    """Open a file with a specific app. 'open C:\\file.txt with notepad'"""
    m = re.search(r"\bopen\s+(.+)\s+(?:with|using)\s+(.+)\s*$", text, re.I)
    if not m:
        return None
    p = _resolve(m.group(1))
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
    p = _resolve(m.group(1))
    if not p.exists() or not p.is_file():
        return f"File not found: {p}"
    try:
        data = p.read_text(encoding="utf-8", errors="replace")
        if len(data) > 2000:
            data = data[:2000] + "\n... (truncated)"
        return f"Contents of {p}:\n{data}"
    except Exception as e:
        return f"Couldn't read: {e}"


def write_file(text: str):
    """Write/modify a file. 'write hello world to C:\\notes.txt'"""
    m = re.search(r"\bwrite\s+(.+)\s+to\s+(.+)\s*$", text, re.I)
    if not m:
        return None
    content = m.group(1)
    p = _resolve(m.group(2))
    if not _confirm(f"Write to {p}?"):
        return "Cancelled."
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return f"Wrote to {p}"
    except Exception as e:
        return f"Couldn't write: {e}"


def delete_file(text: str):
    """Delete a file or folder. 'delete C:\\notes.txt'"""
    m = re.search(r"\b(?:delete|remove|erase)\s+(.+)\s*$", text, re.I)
    if not m:
        return None
    p = _resolve(m.group(1))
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
    p = _resolve(m.group(1))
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


# Order matters: first rule that returns a reply wins.
FILE_RULES = [
    open_special,
    open_folder,
    open_file,
    create_file,
    create_folder,
    rename_file,
    copy_file,
    move_file,
    open_file_with_app,
    read_file,
    write_file,
    delete_file,
    list_folder,
]

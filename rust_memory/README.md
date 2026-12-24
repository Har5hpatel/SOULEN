# SOULEN Memory — Rust Service (Phase 6)

A lightweight, fast memory layer for SOULEN written in Rust. Uses SQLite for
conversation history, user preferences, and document retrieval.

## Architecture

```
SOULEN (Python)  ──subprocess──►  soulen-memory (Rust binary)  ──►  soulen_memory.db (SQLite)
```

Python calls the Rust binary via CLI, passing arguments and receiving JSON
responses on stdout.

## Build

Requires [Rust](https://rustup.rs/) installed.

```powershell
# From D:\SOULEN\rust_memory
cargo build --release
```

The compiled binary lands at:
```
D:\SOULEN\rust_memory\target\release\soulen-memory.exe
```

## CLI Usage

The binary prints exactly one JSON object to stdout per invocation.

```powershell
# Save a conversation message
.\target\release\soulen-memory.exe save-message --session "sess_123" --role user --content "hello"

# Get recent history
.\target\release\soulen-memory.exe get-history --session "sess_123" --limit 10

# Set a preference
.\target\release\soulen-memory.exe set-preference --key "user_name" --value "Harsh"

# Get a preference
.\target\release\soulen-memory.exe get-preference --key "user_name"

# List all preferences
.\target\release\soulen-memory.exe list-preferences

# Add a document
.\target\release\soulen-memory.exe add-document --filename "notes.txt" --path "C:\Notes\notes.txt" --content "meeting notes..."

# Search documents
.\target\release\soulen-memory.exe search-documents --query "meeting" --limit 5

# List all sessions
.\target\release\soulen-memory.exe list-sessions
```

## Python Integration

Import the bridge in SOULEN:

```python
from main.memory_bridge import bridge

# Save a message
bridge.save_message("sess_123", "user", "hello")

# Get history
result = bridge.get_history("sess_123", limit=20)
# result = {"status": "ok", "data": [...]}

# Set preference
bridge.set_preference("user_name", "Harsh")

# Search documents
result = bridge.search_documents("dark souls", limit=5)
```

## Database

SQLite file at `D:\SOULEN\rust_memory\data\soulen_memory.db` (configurable
with `--db`). Tables:
- `conversations` — chat history with session_id, role, content, timestamp
- `preferences` — key-value user settings
- `documents` — indexed file contents for retrieval

## Memory Footprint

Rust binary: ~2-5 MB RSS at idle
SQLite: minimal, grows with data
vs Python equivalent: ~50-100 MB baseline

"""SOULEN Memory Bridge — Python wrapper for the Rust memory service.

Calls the compiled `soulen-memory` binary via subprocess and parses JSON
responses. Falls back gracefully if the binary isn't compiled yet.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
# Look for the binary next to this file's parent (rust_memory/target/release/)
RUST_BIN = ROOT / "rust_memory" / "target" / "release" / "soulen-memory.exe"
RUST_DB = ROOT / "rust_memory" / "data" / "soulen_memory.db"


class MemoryBridge:
    """Thin client around the Rust `soulen-memory` CLI binary."""

    def __init__(self, binary: Path | None = None, db: Path | None = None):
        self.binary = Path(binary) if binary else RUST_BIN
        self.db = Path(db) if db else RUST_DB
        self._available = self.binary.exists()

    @property
    def available(self) -> bool:
        return self._available

    def _run(self, *args: str) -> dict[str, Any]:
        """Run the binary with args, return parsed JSON response."""
        if not self._available:
            return {"status": "error", "data": "Rust memory binary not compiled. Run: cargo build --release"}

        cmd = [str(self.binary), "--db", str(self.db), *args]
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=15,
            )
            if result.returncode != 0:
                return {"status": "error", "data": f"binary exited {result.returncode}: {result.stderr.strip()}"}
            return json.loads(result.stdout.strip())
        except subprocess.TimeoutExpired:
            return {"status": "error", "data": "memory binary timed out"}
        except json.JSONDecodeError as e:
            return {"status": "error", "data": f"invalid JSON from binary: {e}"}
        except Exception as e:
            return {"status": "error", "data": f"binary error: {e}"}

    # ------------------------------------------------------------------
    # Conversation history
    # ------------------------------------------------------------------

    def save_message(self, session_id: str, role: str, content: str) -> dict[str, Any]:
        return self._run(
            "save-message",
            "--session", session_id,
            "--role", role,
            "--content", content,
        )

    def get_history(self, session_id: str, limit: int = 20) -> dict[str, Any]:
        return self._run(
            "get-history",
            "--session", session_id,
            "--limit", str(limit),
        )

    def list_sessions(self) -> dict[str, Any]:
        return self._run("list-sessions")

    # ------------------------------------------------------------------
    # Preferences
    # ------------------------------------------------------------------

    def set_preference(self, key: str, value: str) -> dict[str, Any]:
        return self._run(
            "set-preference",
            "--key", key,
            "--value", value,
        )

    def get_preference(self, key: str) -> dict[str, Any]:
        return self._run("get-preference", "--key", key)

    def list_preferences(self) -> dict[str, Any]:
        return self._run("list-preferences")

    # ------------------------------------------------------------------
    # Documents
    # ------------------------------------------------------------------

    def add_document(self, filename: str, path: str, content: str) -> dict[str, Any]:
        return self._run(
            "add-document",
            "--filename", filename,
            "--path", path,
            "--content", content,
        )

    def search_documents(self, query: str, limit: int = 10) -> dict[str, Any]:
        return self._run(
            "search-documents",
            "--query", query,
            "--limit", str(limit),
        )

    def list_documents(self) -> dict[str, Any]:
        return self._run("list-documents")

    def delete_document(self, path: str) -> dict[str, Any]:
        return self._run("delete-document", "--path", path)


# Singleton instance for easy importing
bridge = MemoryBridge()

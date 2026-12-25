"""Shared helpers for slash command handlers."""
from __future__ import annotations

import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

VAULT = Path("__HARNESS_HOME__")
INBOX = VAULT / "Inbox"


def get_option(interaction: dict, name: str, default: Any = None) -> Any:
    """Pull a top-level slash command option by name."""
    data = interaction.get("data") or {}
    for opt in data.get("options") or []:
        if opt.get("name") == name:
            return opt.get("value", default)
    return default


def today_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def read_file_safe(path: Path, max_chars: int = 1800) -> str:
    """Return file content truncated for Discord (2000 char limit)."""
    if not path.exists():
        return ""
    try:
        text = path.read_text(encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        return f"(read error: {exc})"
    if len(text) > max_chars:
        return text[:max_chars] + "\n... [truncated]"
    return text


def run_script(cmd: list[str], timeout: int = 60) -> tuple[int, str]:
    """Run a subprocess and return (rc, combined stdout+stderr)."""
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        out = (proc.stdout or "") + (proc.stderr or "")
        return proc.returncode, out.strip()
    except subprocess.TimeoutExpired:
        return 124, f"timeout after {timeout}s"
    except Exception as exc:  # noqa: BLE001
        return 1, f"error: {exc}"


def latest_in_dir(root: Path, pattern: str = "*.md") -> Path | None:
    if not root.exists():
        return None
    matches = sorted(root.glob(pattern))
    return matches[-1] if matches else None


def response(content: str, ephemeral: bool = False) -> dict:
    """Build the followup PATCH body."""
    body: dict[str, Any] = {"content": content[:1900]}
    if ephemeral:
        body["flags"] = 1 << 6
    return body

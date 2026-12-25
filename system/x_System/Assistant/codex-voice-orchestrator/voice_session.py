"""Local, vault-backed identity for the Discord-independent voice lane."""
from __future__ import annotations

import json
import os
import uuid
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
VAULT_ROOT = Path(os.environ.get("VAULT_ROOT", "__HARNESS_HOME__"))
CONFIG = Path(os.environ.get("CODEX_VOICE_SESSION_CONFIG", str(HERE / "voice_session.json")))
LANE_ID = "codex-voice-local"


def ensure() -> dict:
    """Return one stable local session and create its vault transcript once."""
    if CONFIG.exists():
        return json.loads(CONFIG.read_text())
    session_id = str(uuid.uuid4())
    transcript = VAULT_ROOT / "x_System/Assistant/conversations/active" / f"{session_id}.md"
    transcript.parent.mkdir(parents=True, exist_ok=True)
    transcript.write_text("---\nsession_id: " + session_id + "\ntitle: Codex Voice Local\nsource: codex-voice\n---\n\n# Codex Voice Local\n\n")
    data = {"session_id": session_id, "lane_id": LANE_ID, "title": "Codex Voice Local", "transcript": str(transcript), "created_at": datetime.now().astimezone().isoformat(timespec="seconds"), "note": "Local-only voice session. No Discord dependency."}
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(data, indent=2) + "\n")
    return data

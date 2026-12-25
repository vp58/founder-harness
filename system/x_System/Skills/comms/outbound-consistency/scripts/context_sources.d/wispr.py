"""Wispr Flow notetaker context source (local SQLite, read-only).

Searches Wispr Flow meeting titles, AI summaries, typed notes, and speaker-labelled
transcripts through wispr_meetings.py. Non-core: a missing app install or read
failure is reported as a labeled warning, never a hold.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

WISPR = Path(__file__).resolve().parents[4] / "utilities/call-recordings/scripts/wispr_meetings.py"
MAX_LINES = 8
TIMEOUT = 25


def _run_search(query: str, limit: int = 4) -> list[dict]:
    proc = subprocess.run(
        [sys.executable, str(WISPR), "search", query, "--limit", str(limit), "--json"],
        capture_output=True,
        text=True,
        timeout=TIMEOUT,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"wispr_meetings.py search failed: {(proc.stderr or proc.stdout)[-300:]}")
    data = json.loads(proc.stdout or "{}")
    return data.get("meetings") or []


def _format_line(m: dict) -> str:
    date = (m.get("created_utc") or "")[:10]
    title = m.get("title") or "Untitled meeting"
    snippet = " ".join((m.get("snippet") or m.get("summary") or "").split())[:220]
    return f"{date} | Wispr Flow meeting: {title} | {snippet}"


def search(terms, person, domains):
    out: list[str] = []
    seen: set[str] = set()
    queries: list[str] = []
    if person and len(person.strip()) > 2:
        queries.append(person.strip())
    for t in (terms or []):
        ts = (t or "").strip()
        if len(ts) > 2 and ts.lower() not in {q.lower() for q in queries}:
            queries.append(ts)
    for d in (domains or []):
        base = (d or "").split(".")[0].strip()
        if len(base) > 2 and base.lower() not in {q.lower() for q in queries}:
            queries.append(base)

    for q in queries[:5]:
        for m in _run_search(q, limit=4):
            mid = m.get("id")
            if mid and mid not in seen:
                seen.add(mid)
                out.append(_format_line(m))
                if len(out) >= MAX_LINES:
                    return out
    return out


SOURCE = {
    "id": "wispr",
    "label": "Wispr Flow meeting notes (local read-only SQLite)",
    "core": False,
    "search": search,
}

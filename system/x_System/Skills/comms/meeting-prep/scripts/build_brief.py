#!/usr/bin/env python3
"""build_brief.py: assemble a meeting-prep brief vault note from a bundle and
optional synthesized sections, and (optionally) print a Discord-ready summary.

The script writes the scaffold note (Inbox/Meeting Prep - <Event> - YYYY-MM-DD.md)
with system-coverage and any structured data the pullers returned. The skill
driver (LLM) fills the prose sections (Last Meeting Recap, Attendee Dossiers,
Decisions Needed, Agenda, Talking Points) by editing the note after the MCP
follow-ups run. This script never sends anything outbound.

Usage:
  build_brief.py --bundle <bundle.json> [--meeting <meeting.json>]
                 [--recap-file f] [--dossiers-file f] [--actions-file f]
                 [--out <path>]

Output: prints the written note path and a Discord summary block to stdout.
"""

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
INBOX = VAULT / "Inbox"

# Full system roster from the plan (Part 2), for the coverage table.
ROSTER = [
    ("Google Calendar", "calendar"),
    ("Gmail (work+personal)", "gmail"),
    ("Google Drive", "drive"),
    ("Obsidian vault", "vault"),
    ("meeting-followup open loops", "_meeting_followup"),
    ("call-recordings / transcripts", "_call_recordings"),
    ("Wispr Flow notetaker", "wispr_meetings"),
    ("Attio (CRM)", "_attio"),
    ("HubSpot (CRM)", "hubspot"),
    ("Apollo enrichment", "_apollo"),
    ("Gong", "gong"),
    ("Zoom", "zoom"),
    ("Slack", "_slack"),
    ("Microsoft Teams", "_teams"),
    ("Linear", "linear"),
    ("GitHub (your repo)", "github"),
    ("Metabase", "_metabase"),
    ("ChartMogul", "chartmogul"),
    ("Web / news", "_web_news"),
    ("calendar-management", "_calendar_mgmt"),
]


def _slug(s):
    s = re.sub(r"[^\w\s-]", "", s or "Meeting").strip()
    return re.sub(r"\s+", " ", s)[:60]


def _read(path):
    if path and Path(path).exists():
        return Path(path).read_text().strip()
    return None


def coverage_row(label, key, systems):
    # Calendar is always the source of the meeting (resolved in Step 1), so it
    # is a guaranteed hit by the time we build a brief.
    if key == "calendar":
        return f"| {label} | hit | event resolved in Step 1 |"
    # synthesized/MCP systems (prefixed _) are reported as the driver fills them
    if key.startswith("_"):
        return f"| {label} | (driver-filled) | see notes below |"
    r = systems.get(key)
    if not r:
        return f"| {label} | not-run | |"
    status = r.get("status", "unknown")
    note = ""
    if status == "unavailable":
        note = (r.get("error") or "")[:120]
    elif status == "hit":
        d = r.get("data", {})
        note = json.dumps(d)[:100] if d else ""
    emoji = {"hit": "hit", "no-hit": "no-hit", "unavailable": "UNAVAILABLE / needs creds"}.get(status, status)
    return f"| {label} | {emoji} | {note} |"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle", required=True)
    ap.add_argument("--meeting", default=None)
    ap.add_argument("--recap-file", default=None)
    ap.add_argument("--dossiers-file", default=None)
    ap.add_argument("--actions-file", default=None)
    ap.add_argument("--decisions-file", default=None)
    ap.add_argument("--agenda-file", default=None)
    ap.add_argument("--talking-file", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    bundle = json.loads(Path(args.bundle).read_text())
    meeting = json.loads(Path(args.meeting).read_text()) if args.meeting else {}

    title = meeting.get("title") or bundle.get("meeting_title") or "Meeting"
    subtype = bundle.get("subtype", meeting.get("subtype", "team-sync"))
    start = meeting.get("start", "")
    date = (start[:10] if start else datetime.now().strftime("%Y-%m-%d"))
    systems = bundle.get("systems", {})
    needs = bundle.get("needs_creds", [])
    ts = datetime.now().strftime("%Y-%m-%d %H:%M %Z") or datetime.now().strftime("%Y-%m-%d %H:%M")

    out_path = Path(args.out) if args.out else INBOX / f"Meeting Prep - {_slug(title)} - {date}.md"

    recap = _read(args.recap_file) or "_To be synthesized by the skill driver from call-recordings + prior vault note._"
    dossiers = _read(args.dossiers_file) or "_To be synthesized from Apollo / Attio / vault / web._"
    actions = _read(args.actions_file) or "_Pull from meeting-followup open loops (owed-to-you vs owed-by-you)._"
    decisions = _read(args.decisions_file) or "_What must be resolved in this meeting._"
    agenda = _read(args.agenda_file) or "1. \n2. \n3. "
    talking = _read(args.talking_file) or "_Smart questions / talking points._"

    attendees = meeting.get("attendees", [])
    att_lines = "\n".join(
        f"- {a.get('name') or a.get('email')} ({a.get('email','')}) [{a.get('response','')}]"
        for a in attendees) or "- (none listed on invite)"

    cov = "\n".join(coverage_row(l, k, systems) for l, k in ROSTER)

    mcp = bundle.get("mcp_followups", {})
    mcp_block = "\n".join(f"- **{k}**: {v}" for k, v in mcp.items())

    note = f"""---
date: {date}
tags:
  - Work/Meeting
  - MeetingPrep
meeting_type: {subtype}
prep_run: {ts}
---

# Meeting Prep: {title}

**When**: {start or '(time TBD)'}
**Type**: {subtype}
**External**: {bundle.get('external', False)}
**Prep run**: {ts}

## Meeting Context

_What/why/when. Agenda from the invite below._

**Invite description**:
{(meeting.get('description') or '(none)')[:1500]}

**Attendees**:
{att_lines}

## Last Meeting Recap

{recap}

## Open Action Items

{actions}

## Attendee Dossiers

{dossiers}

## Relevant Docs / Linear / GitHub

_Linked docs from Drive, open Linear issues, recent repo PRs (project-review meetings only)._

## Decisions Needed

{decisions}

## Suggested Agenda

{agenda}

## Talking Points / Smart Questions

{talking}

## Risks / Watchouts

_Anything to be careful about going in._

## System Coverage

| System | Status | Notes |
|--------|--------|-------|
{cov}

**Systems needing creds (degraded gracefully, not fabricated)**: {', '.join(needs) if needs else 'none'}

### MCP follow-ups (run by the skill driver, merge results above)
{mcp_block}

## Sources

_Public web sources and internal-system links, kept separate per the public-vs-internal guardrail._

[[Work]]
"""

    out_path.parent.mkdir(parents=True, exist_ok=True)
    made, n = out_path, 2
    while out_path.exists():      # an earlier brief may hold your own lines by now
        out_path = made.with_name(f"{made.stem} ({n}){made.suffix}")
        n += 1
    out_path.write_text(note)

    # Discord summary block (the skill posts this; this only prints it)
    disc = (f"Meeting Prep: {title} ({subtype}) for {start or date}\n"
            f"Systems hit: " +
            ", ".join(k for k, r in systems.items() if r.get("status") == "hit") + "\n"
            f"Needs creds: {', '.join(needs) if needs else 'none'}\n"
            f"Brief note: {out_path.relative_to(VAULT)}")

    print(json.dumps({"note_path": str(out_path),
                      "note_rel": str(out_path.relative_to(VAULT)),
                      "discord_summary": disc}, indent=2))


if __name__ == "__main__":
    main()

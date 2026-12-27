#!/usr/bin/env python3
"""Read-only reader for Wispr Flow meeting notes and scratchpad notes on this Mac.

Wispr Flow (desktop app) keeps its meeting notetaker data locally:
  ~/Library/Application Support/Wispr Flow/flow.sqlite
    - Meetings table: title, times, summary, typed notes, speakerAssignments/speakerMap, calendarEventExternalId
    - CalendarEvents table: synced calendar titles and participants
    - Notes table: Wispr Flow scratchpad notes
  ~/Library/Application Support/Wispr Flow/meetings/<id>/refined.ndjson (preferred)
  ~/Library/Application Support/Wispr Flow/meetings/<id>/live.ndjson (fallback while refining)

Dictation history (the History table) is Owner's own speech only, never both sides of a call.

The database is opened with SQLite mode=ro, so nothing in the app changes.
No login, Keychain, or network access.

Usage:
  wispr_meetings.py list [--hours N | --days N | --all | --since ISO --until ISO] [--limit N] [--json]
  wispr_meetings.py latest [--count N] [--json]
  wispr_meetings.py show <meeting_id> [--summary-only] [--no-transcript] [--json]
  wispr_meetings.py search <text> [--limit N] [--json]
  wispr_meetings.py notes [--limit N] [--json]
  wispr_meetings.py export <meeting_id> [--out-dir DIR]
"""
import argparse
import datetime as dt
import json
import os
import re
import sqlite3
import sys
from pathlib import Path

DEFAULT_ROOT = Path.home() / "Library/Application Support/Wispr Flow"
VAULT = Path(__file__).resolve().parents[5]
DEFAULT_OUT = VAULT / "x_System/Attachments/wispr-meetings"
SPEAKER_TAG_RE = re.compile(r"<@speaker:(\d+)>")


def get_root(override=None):
    if override:
        return Path(override).expanduser()
    env_root = os.environ.get("WISPR_FLOW_ROOT")
    if env_root:
        return Path(env_root).expanduser()
    return DEFAULT_ROOT


def conn(root=None):
    r = get_root(root)
    db = r / "flow.sqlite"
    if not db.exists():
        sys.exit(f"Wispr Flow database not found at {db} (app not installed on this host?)")
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    return c


def _table_columns(c, table):
    try:
        return {row["name"] for row in c.execute(f'PRAGMA table_info("{table}")')}
    except sqlite3.Error:
        return set()


def to_utc_str(d):
    return d.astimezone(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _parse_json(raw):
    if not raw or not isinstance(raw, str):
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return None


def resolve_speaker_names(speaker_assignments_raw, speaker_map_raw=None):
    """Build {speaker_id_str: display_name} from Wispr speakerAssignments and speakerMap."""
    names = {}
    smap = _parse_json(speaker_map_raw) or {}
    people = smap.get("people") if isinstance(smap, dict) else {}
    if not isinstance(people, dict):
        people = {}

    # Priority order per speaker slot: manual user edit > mic (local user) > DOM > LLM
    priority = ("user", "mic", "dom", "llm")

    sa = _parse_json(speaker_assignments_raw)
    if isinstance(sa, dict):
        for sid, entry in sa.items():
            if not isinstance(entry, dict):
                continue
            for key in priority:
                val = entry.get(key)
                if isinstance(val, dict) and val.get("name"):
                    names[str(sid)] = str(val["name"]).strip()
                    break
                if isinstance(val, str) and val in people and isinstance(people[val], dict) and people[val].get("name"):
                    names[str(sid)] = str(people[val]["name"]).strip()
                    break

    # Backfill from speakerMap.assignments if speakerAssignments missed any slot
    assignments = smap.get("assignments") if isinstance(smap, dict) else {}
    if isinstance(assignments, dict):
        for sid, entry in assignments.items():
            if str(sid) in names or not isinstance(entry, dict):
                continue
            for key in priority:
                ref = entry.get(key)
                if isinstance(ref, str) and ref in people and isinstance(people[ref], dict) and people[ref].get("name"):
                    names[str(sid)] = str(people[ref]["name"]).strip()
                    break
    return names


def resolve_speaker_tags(text, speaker_names):
    """Replace Wispr <@speaker:N> placeholders with resolved display names."""
    if not text:
        return ""

    def _sub(match):
        sid = match.group(1)
        return speaker_names.get(sid) or f"Speaker {sid}"

    return SPEAKER_TAG_RE.sub(_sub, text)


def _transcript_file(root, mid):
    mdir = get_root(root) / "meetings" / mid
    refined = mdir / "refined.ndjson"
    if refined.exists():
        return refined, "refined"
    live = mdir / "live.ndjson"
    if live.exists():
        return live, "live"
    return None, "none"


def transcript(mid, root=None, speaker_names=None):
    """Return list of (timestamp, speaker_display, text) tuples for a meeting."""
    p, _src = _transcript_file(root, mid)
    if not p:
        return []
    snames = speaker_names or {}
    lines = []
    for raw in p.read_text(encoding="utf-8", errors="replace").splitlines():
        raw = raw.strip()
        if not raw:
            continue
        try:
            e = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(e, dict) or "text" not in e:
            continue
        txt = (e.get("text") or "").strip()
        if not txt:
            continue
        spk = e.get("speaker") or {}
        sid = spk.get("id")
        sid_str = str(sid) if sid is not None else ""
        who = (
            (spk.get("name") or "").strip()
            or snames.get(sid_str)
            or (f"Speaker {sid_str}" if sid_str else "Speaker ?")
        )
        lines.append((e.get("timestamp", ""), who, txt))
    return lines


def rows(where="1=1", args=(), order="createdAt ASC", limit=None, root=None):
    r = get_root(root)
    c = conn(r)
    cols = _table_columns(c, "Meetings")
    select_fields = ["id", "title", "createdAt", "endedAt", "recordedMs", "summary"]
    optional = ["notes", "speakerAssignments", "speakerMap", "participantNames", "calendarEventExternalId", "refineStatus"]
    for col in optional:
        if col in cols:
            select_fields.append(col)
        else:
            select_fields.append(f"NULL AS {col}")

    sql = f"SELECT {', '.join(select_fields)} FROM Meetings WHERE isDeleted=0 AND ({where}) ORDER BY {order}"
    if limit is not None:
        sql += f" LIMIT {int(limit)}"

    cal_cols = _table_columns(c, "CalendarEvents")
    cal_map = {}
    if {"externalId", "title"} <= cal_cols:
        pcol = "participantNames" if "participantNames" in cal_cols else "NULL AS participantNames"
        for cr in c.execute(f"SELECT externalId, title, {pcol} FROM CalendarEvents"):
            cal_map[cr["externalId"]] = {
                "title": cr["title"] or "",
                "participantNames": cr["participantNames"] or "",
            }

    out = []
    for row in c.execute(sql, args):
        mid = row["id"]
        tpath, tsrc = _transcript_file(r, mid)
        snames = resolve_speaker_names(row["speakerAssignments"], row["speakerMap"])
        raw_summary = row["summary"] or ""
        clean_summary = resolve_speaker_tags(raw_summary, snames)
        raw_notes = (row["notes"] or "").strip()
        clean_notes = resolve_speaker_tags(raw_notes, snames)

        cal_id = row["calendarEventExternalId"]
        cal_info = cal_map.get(cal_id) if cal_id else None

        participants = []
        seen_p = set()
        for name in snames.values():
            if name and name not in seen_p:
                seen_p.add(name)
                participants.append(name)
        for p_raw in (row["participantNames"], cal_info["participantNames"] if cal_info else None):
            if not p_raw:
                continue
            parsed = _parse_json(p_raw)
            items = parsed if isinstance(parsed, list) else [x.strip() for x in str(p_raw).split(",")]
            for item in items:
                nm = item.get("name") if isinstance(item, dict) else str(item).strip()
                if nm and nm not in seen_p:
                    seen_p.add(nm)
                    participants.append(nm)

        out.append({
            "id": mid,
            "title": row["title"] or (cal_info["title"] if cal_info else "") or "Untitled meeting",
            "created_utc": row["createdAt"] or "",
            "ended_at": row["endedAt"],
            "minutes": round((row["recordedMs"] or 0) / 60000, 1),
            "has_transcript": tpath is not None,
            "transcript_source": tsrc,
            "transcript_path": str(tpath) if tpath else None,
            "has_summary": bool(clean_summary.strip()),
            "summary": clean_summary,
            "has_notes": bool(clean_notes),
            "notes": clean_notes,
            "participants": participants,
            "speaker_names": snames,
            "calendar_event_id": cal_id,
            "refine_status": row["refineStatus"] or "",
        })
    c.close()
    return out


def scratchpad_notes(limit=20, root=None):
    r = get_root(root)
    c = conn(r)
    cols = _table_columns(c, "Notes")
    if not cols:
        c.close()
        return []
    where = "isDeleted=0" if "isDeleted" in cols else "1=1"
    sql = f"SELECT id, title, content, createdAt, modifiedAt FROM Notes WHERE {where} ORDER BY modifiedAt DESC LIMIT ?"
    out = []
    for row in c.execute(sql, (int(limit),)):
        content = (row["content"] or "").strip()
        if not content and not (row["title"] or "").strip():
            continue
        out.append({
            "id": row["id"],
            "title": (row["title"] or "").strip(),
            "created_utc": row["createdAt"] or "",
            "modified_utc": row["modifiedAt"] or "",
            "content": content,
        })
    c.close()
    return out


def _snippet(text, needle, radius=140):
    low = text.lower()
    idx = low.find(needle)
    if idx < 0:
        return ""
    start = max(0, idx - radius)
    end = min(len(text), idx + len(needle) + radius)
    frag = " ".join(text[start:end].split())
    if start > 0:
        frag = "..." + frag
    if end < len(text):
        frag = frag + "..."
    return frag


def search_meetings(query, limit=25, root=None):
    needle = query.strip().lower()
    if not needle:
        return []
    hits = []
    for r in rows(order="createdAt DESC", root=root):
        matched_in = []
        snippet = ""
        title = r["title"] or ""
        if needle in title.lower():
            matched_in.append("title")
            snippet = title
        if needle in r["summary"].lower():
            matched_in.append("summary")
            if not snippet:
                snippet = _snippet(r["summary"], needle)
        if needle in r["notes"].lower():
            matched_in.append("notes")
            if not snippet:
                snippet = _snippet(r["notes"], needle)
        t_lines = transcript(r["id"], root=root, speaker_names=r["speaker_names"])
        body = "\n".join(f"{who}: {txt}" for _, who, txt in t_lines)
        if needle in body.lower():
            matched_in.append("transcript")
            if not snippet:
                snippet = _snippet(body, needle)
        if matched_in:
            item = dict(r)
            item["matched_in"] = matched_in
            item["snippet"] = snippet
            hits.append(item)
            if len(hits) >= limit:
                break
    return hits


def format_meeting_markdown(r, lines=None, include_transcript=True):
    md = [
        "---",
        "source: wispr",
        f"meeting_id: {r['id']}",
        f"created_utc: {r['created_utc']}",
        f"minutes: {r['minutes']}",
        f"transcript_source: {r['transcript_source']}",
        "---",
        "",
        f"# {r['title']}",
        "",
    ]
    if r["participants"]:
        md.append(f"**Participants:** {', '.join(r['participants'])}")
        md.append("")
    if r["notes"]:
        md.append("## Typed notes")
        md.append("")
        md.append(r["notes"])
        md.append("")
    if r["summary"]:
        md.append("## Wispr summary")
        md.append("")
        md.append(r["summary"])
        md.append("")
    if include_transcript:
        md.append("## Transcript")
        md.append("")
        if lines:
            md.extend(f"**{ts} {who}:** {txt}" for ts, who, txt in lines)
        else:
            md.append("(No local transcript file found.)")
    return "\n".join(md) + "\n"


def _print_meeting_row(r):
    tflag = r["transcript_source"] if r["has_transcript"] else "no"
    nflag = "yes" if r["has_notes"] else "no"
    print(
        f"{r['created_utc'][:19]}  {r['minutes']:>5.1f} min  "
        f"transcript={tflag:<7}  notes={nflag:<3}  {r['title']}  [{r['id']}]"
    )


def main(argv=None):
    ap = argparse.ArgumentParser(description="Read-only Wispr Flow meeting notes reader")
    ap.add_argument("--root", default=None, help="Override Wispr Flow data directory")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list", help="List meetings in a time window or all meetings")
    p_list.add_argument("--hours", type=float)
    p_list.add_argument("--days", type=float)
    p_list.add_argument("--all", action="store_true", dest="show_all")
    p_list.add_argument("--since")
    p_list.add_argument("--until")
    p_list.add_argument("--limit", type=int)
    p_list.add_argument("--json", action="store_true")

    p_latest = sub.add_parser("latest", help="List the most recent meetings (newest first)")
    p_latest.add_argument("--count", type=int, default=5)
    p_latest.add_argument("--json", action="store_true")

    p_show = sub.add_parser("show", help="Print a single meeting's summary, typed notes, and transcript")
    p_show.add_argument("meeting_id")
    p_show.add_argument("--summary-only", action="store_true")
    p_show.add_argument("--no-transcript", action="store_true")
    p_show.add_argument("--json", action="store_true")

    p_search = sub.add_parser("search", help="Search titles, summaries, typed notes, and transcripts")
    p_search.add_argument("text")
    p_search.add_argument("--limit", type=int, default=25)
    p_search.add_argument("--json", action="store_true")

    p_notes = sub.add_parser("notes", help="List Wispr Flow scratchpad notes")
    p_notes.add_argument("--limit", type=int, default=20)
    p_notes.add_argument("--json", action="store_true")

    p_exp = sub.add_parser("export", help="Export a meeting to markdown")
    p_exp.add_argument("meeting_id")
    p_exp.add_argument("--out-dir", default=str(DEFAULT_OUT))

    a = ap.parse_args(argv)
    root = get_root(a.root)

    if a.cmd == "list":
        now = dt.datetime.now(dt.timezone.utc)
        if a.show_all and not a.since and not a.hours and not a.days:
            order = "createdAt DESC" if a.limit else "createdAt ASC"
            res = rows(order=order, limit=a.limit, root=root)
            since_iso = None
            until_iso = now.isoformat()
        else:
            if a.since:
                since = dt.datetime.fromisoformat(a.since)
            elif a.days is not None:
                since = now - dt.timedelta(days=a.days)
            else:
                since = now - dt.timedelta(hours=a.hours or 48)
            until = dt.datetime.fromisoformat(a.until) if a.until else now
            if since.tzinfo is None:
                since = since.replace(tzinfo=dt.timezone.utc)
            if until.tzinfo is None:
                until = until.replace(tzinfo=dt.timezone.utc)
            order = "createdAt DESC" if a.limit and not a.since and not a.hours and not a.days else "createdAt ASC"
            res = rows(
                "createdAt >= ? AND createdAt <= ?",
                (to_utc_str(since), to_utc_str(until)),
                order=order,
                limit=a.limit,
                root=root,
            )
            since_iso = since.isoformat()
            until_iso = until.isoformat()
        if a.json:
            print(json.dumps({
                "source": "wispr",
                "db": str(root / "flow.sqlite"),
                "since": since_iso,
                "until": until_iso,
                "meetings": res,
            }, indent=2))
        else:
            for r in res:
                _print_meeting_row(r)
            print(f"{len(res)} meeting(s)")

    elif a.cmd == "latest":
        res = rows(order="createdAt DESC", limit=a.count, root=root)
        if a.json:
            print(json.dumps({"source": "wispr", "db": str(root / "flow.sqlite"), "meetings": res}, indent=2))
        else:
            for r in res:
                _print_meeting_row(r)
            print(f"{len(res)} meeting(s)")

    elif a.cmd == "show":
        res = rows("id = ?", (a.meeting_id,), root=root)
        if not res:
            # Allow unique prefix lookup for convenience
            pref = rows("id LIKE ?", (f"{a.meeting_id}%",), root=root)
            if len(pref) == 1:
                res = pref
            else:
                sys.exit("meeting not found")
        r = res[0]
        include_tr = not (a.summary_only or a.no_transcript)
        lines = transcript(r["id"], root=root, speaker_names=r["speaker_names"]) if include_tr else []
        if a.json:
            payload = dict(r)
            if include_tr:
                payload["transcript"] = [
                    {"timestamp": ts, "speaker": who, "text": txt} for ts, who, txt in lines
                ]
            print(json.dumps(payload, indent=2))
        else:
            print(format_meeting_markdown(r, lines=lines, include_transcript=include_tr))

    elif a.cmd == "search":
        hits = search_meetings(a.text, limit=a.limit, root=root)
        if a.json:
            print(json.dumps({"source": "wispr", "query": a.text, "meetings": hits}, indent=2))
        else:
            for r in hits:
                where = ",".join(r["matched_in"])
                print(f"{r['created_utc'][:19]}  [{where}]  {r['title']}  [{r['id']}]")
                if r["snippet"]:
                    print(f"    {r['snippet']}")
            print(f"{len(hits)} match(es)")

    elif a.cmd == "notes":
        items = scratchpad_notes(limit=a.limit, root=root)
        if a.json:
            print(json.dumps({"source": "wispr_notes", "db": str(root / "flow.sqlite"), "notes": items}, indent=2))
        else:
            for n in items:
                heading = n["title"] or "(untitled note)"
                preview = " ".join(n["content"].split())[:140]
                print(f"{n['modified_utc'][:19]}  {heading}  [{n['id']}]")
                print(f"    {preview}")
            print(f"{len(items)} note(s)")

    elif a.cmd == "export":
        res = rows("id = ?", (a.meeting_id,), root=root)
        if not res:
            sys.exit("meeting not found")
        r = res[0]
        out = Path(a.out_dir)
        out.mkdir(parents=True, exist_ok=True)
        safe_title = "".join(ch for ch in (r["title"] or "meeting") if ch not in "/:\\*?\"<>|")[:80].strip() or "meeting"
        f, n = out / f"{r['created_utc'][:10]} {safe_title}.md", 2
        lines = transcript(r["id"], root=root, speaker_names=r["speaker_names"])
        text = format_meeting_markdown(r, lines=lines, include_transcript=True)
        while f.exists():      # an earlier export may hold your own lines by now
            if f.is_file() and f.read_text(encoding="utf-8", errors="replace") == text:      # the same one again
                print(f)
                return
            f = out / f"{r['created_utc'][:10]} {safe_title} ({n}).md"
            n += 1
        f.write_text(text, encoding="utf-8")
        print(f)


if __name__ == "__main__":
    main()

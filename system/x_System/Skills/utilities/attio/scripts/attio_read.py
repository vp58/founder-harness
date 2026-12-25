#!/usr/bin/env python3
"""Read-only Attio CRM reads via the direct Attio REST API (NOT MCP).

Attio v2 REST API. Bearer token lives in macOS Keychain (service
`harness-secret`, account `attio-api-key`) and is read via
x_System/Scripts/get-secret.sh. NEVER read the deprecated plaintext file.

SECURITY: the token is read inside this process and only placed in the
Authorization header. It is NEVER passed on a shell command line, so the
vault security-validator hook does not trip.

READS ONLY. This script never creates, updates, or deletes records.
Writes stay on the Attio MCP / write paths per the attio SKILL.md.

Subcommands:
  whoami
      Hit /v2/self to confirm the token works (used as the pulse preflight).
  query   --object people|companies|deals [--limit 20] [--filter '<json>'] [--offset 0] [--all]
      POST /v2/objects/{object}/records/query (read). Optional Attio filter
      JSON. Returns recently-touched records by default (sorted by
      created/updated where supported).
  notes   [--limit 50] [--offset 0]
      GET /v2/notes (read). Each note may carry a `meeting_id` that links it
      to a call recording (see recordings/transcript below).
  meetings [--limit 50] [--cursor <cursor>] [--sort start_desc|start_asc]
           [--ends-from <ISO8601>] [--starts-before <ISO8601>]
      GET /v2/meetings (read). Lists meetings; `id.meeting_id` is the anchor
      for call recordings and transcripts. The endpoint DEFAULTS to oldest
      first (the workspace can hold a very large meeting history), so an unbounded
      sweep never reaches the recent window. For a recent-window sweep use
      `--sort start_desc --ends-from <window-start> --starts-before
      <window-end>`, which returns the target dates directly. Note: unbounded
      `--sort start_desc` surfaces far-future placeholder/recurring events
      (year 2099) first, so always pair start_desc with the date window.
  recordings --meeting-id <uuid> [--limit 50]
      GET /v2/meetings/{meeting_id}/call_recordings (read). Attio call
      recordings ARE exposed over REST (recording audio/video metadata,
      status, web_url, and the call_recording_id needed for the transcript).
  transcript --meeting-id <uuid> --recording-id <uuid>
      GET /v2/meetings/{meeting_id}/call_recordings/{call_recording_id}
      (read, Get call recording). The transcript comes back INLINE in that
      response. Avoid the old `/transcript` sub-path.
      Returns the FULL transcript: `raw_transcript`
      (plain text) plus a structured `transcript` segment list (speech,
      start_time, end_time, speaker.name). Requires token scopes meeting:read + call_recording:read (verify your key has them).
  list-attributes --list <uuid-or-slug> [--limit 100] [--offset 0]
      GET /v2/lists/{list}/attributes (read). Used to resolve the canonical
      status attribute and its live configuration before list-entry writes.
  statuses --target lists|objects --identifier <uuid-or-slug>
           --attribute <uuid-or-slug>
      GET the live status options for a status attribute.
  list-entries --list <uuid-or-slug> [--limit 500] [--offset 0]
      POST /v2/lists/{list}/entries/query (read). Returns current list rows.
  record-entries --object people|companies --record-id <uuid>
      GET /v2/objects/{object}/records/{record_id}/entries (read). Resolves a
      record's entry IDs across lists without scanning every row.
  tasks [--limit 500] [--offset 0] [--linked-object people]
        [--linked-record-id <uuid>] [--is-completed true|false]
      GET /v2/tasks (read). Used to prove exactly one open follow-up task.

Examples:
  python3 attio_read.py whoami
  python3 attio_read.py query --object companies --limit 10
  python3 attio_read.py meetings --limit 50
  python3 attio_read.py recordings --meeting-id <meeting_uuid>
  python3 attio_read.py transcript --meeting-id <meeting_uuid> --recording-id <rec_uuid>
"""
from __future__ import annotations
import argparse
import json
import subprocess
import sys
from pathlib import Path
from urllib import error, parse, request

API_BASE = "https://api.attio.com/v2"


def xsystem_dir() -> Path:
    # scripts/attio_read.py -> attio -> utilities -> Skills -> x_System
    return Path(__file__).resolve().parents[4]


def load_token() -> str:
    get_secret = xsystem_dir() / "Scripts" / "get-secret.sh"
    if not get_secret.exists():
        raise SystemExit(f"get-secret.sh not found at {get_secret}")
    result = subprocess.run(
        ["bash", str(get_secret), "attio-api-key"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(
            f"Could not read Keychain secret 'attio-api-key' "
            f"(rc={result.returncode}): {result.stderr.strip()}"
        )
    token = result.stdout.strip()
    if not token:
        raise SystemExit("Keychain secret 'attio-api-key' was empty.")
    return token


def attio_request(token: str, method: str, path: str, body: dict | None = None) -> dict:
    url = f"{API_BASE}{path}"
    data = json.dumps(body).encode() if body is not None else None
    req = request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    try:
        with request.urlopen(req, timeout=30) as resp:
            return {"ok": True, "status": resp.status, "data": json.loads(resp.read())}
    except error.HTTPError as e:
        detail = e.read().decode(errors="replace")
        return {"ok": False, "status": e.code, "error": detail}
    except error.URLError as e:
        return {"ok": False, "status": None, "error": str(e)}


def cmd_whoami(token: str, args) -> None:
    res = attio_request(token, "GET", "/self")
    if res["ok"]:
        # /v2/self returns a flat object (no "data" envelope). Reading only
        # Read workspace identity directly from res["data"] to avoid null values
        # that can make CRM coverage appear incomplete.
        body = res["data"] if isinstance(res["data"], dict) else {}
        d = body.get("data") if isinstance(body.get("data"), dict) else body
        print(json.dumps({
            "ok": True,
            "workspace_id": d.get("workspace_id"),
            "workspace_name": d.get("workspace_name"),
            "active": d.get("active"),
        }))
    else:
        print(json.dumps({"ok": False, "status": res["status"], "error": res["error"][:300]}))
        sys.exit(1)


def cmd_query(token: str, args) -> None:
    body: dict = {"limit": args.limit}
    if args.filter:
        try:
            body["filter"] = json.loads(args.filter)
        except json.JSONDecodeError as e:
            raise SystemExit(f"--filter is not valid JSON: {e}")
    records: list = []
    offset = args.offset
    complete = False
    while True:
        page_body = dict(body, offset=offset)
        res = attio_request(token, "POST", f"/objects/{args.object}/records/query", page_body)
        if not res["ok"]:
            print(json.dumps({"ok": False, "object": args.object, "status": res["status"],
                              "error": res["error"][:300], "count_before_error": len(records)}))
            sys.exit(1)
        page = res["data"].get("data", [])
        records.extend(page)
        if len(page) < args.limit:
            complete = True
            break
        if not args.all or len(records) >= args.max_records:
            break
        offset += len(page)
    # pagination_complete is True only when the last page came back short, so
    # the caller may treat the filtered set as exhaustive for its window.
    print(json.dumps({"ok": True, "object": args.object, "count": len(records),
                      "pagination_complete": complete, "records": records}))


def cmd_notes(token: str, args) -> None:
    res = attio_request(token, "GET", f"/notes?limit={args.limit}&offset={args.offset}")
    if res["ok"]:
        notes = res["data"].get("data", [])
        print(json.dumps({"ok": True, "count": len(notes), "notes": notes}))
    else:
        print(json.dumps({"ok": False, "status": res["status"], "error": res["error"][:300]}))
        sys.exit(1)


def cmd_meetings(token: str, args) -> None:
    query = {"limit": args.limit}
    if args.cursor:
        query["cursor"] = args.cursor
    if getattr(args, "sort", None):
        query["sort"] = args.sort
    if getattr(args, "ends_from", None):
        query["ends_from"] = args.ends_from
    if getattr(args, "starts_before", None):
        query["starts_before"] = args.starts_before
    path = f"/meetings?{parse.urlencode(query)}"
    res = attio_request(token, "GET", path)
    if res["ok"]:
        data = res["data"]
        print(json.dumps({
            "ok": True,
            "count": len(data.get("data", [])),
            "next_cursor": (data.get("pagination") or {}).get("next_cursor"),
            "meetings": data.get("data", []),
        }))
    else:
        print(json.dumps({"ok": False, "status": res["status"], "error": res["error"][:300]}))
        sys.exit(1)


def cmd_recordings(token: str, args) -> None:
    res = attio_request(
        token, "GET",
        f"/meetings/{args.meeting_id}/call_recordings?limit={args.limit}",
    )
    if res["ok"]:
        recs = res["data"].get("data", [])
        print(json.dumps({"ok": True, "meeting_id": args.meeting_id, "count": len(recs), "recordings": recs}))
    else:
        print(json.dumps({"ok": False, "meeting_id": args.meeting_id, "status": res["status"], "error": res["error"][:300]}))
        sys.exit(1)


def cmd_transcript(token: str, args) -> None:
    """Read the full transcript for one call recording.

    Do not use the dedicated
    `/call_recordings/{id}/transcript` endpoint. The transcript
    is returned inline by Get call recording
    (`GET /v2/meetings/{meeting_id}/call_recordings/{call_recording_id}`) as
    `data.transcript = {segments: [...], raw_transcript: str}` (or null when
    no transcript exists). Output shape is unchanged for callers.
    """
    path = f"/meetings/{args.meeting_id}/call_recordings/{args.recording_id}"
    res = attio_request(token, "GET", path)
    if not res["ok"]:
        print(json.dumps({
            "ok": False,
            "meeting_id": args.meeting_id,
            "recording_id": args.recording_id,
            "endpoint": f"GET /v2{path}",
            "status": res["status"],
            "error": res["error"][:300],
        }))
        sys.exit(1)

    payload = res["data"]
    data = payload.get("data", payload)
    if not isinstance(data, dict):
        print(json.dumps({
            "ok": False,
            "meeting_id": args.meeting_id,
            "recording_id": args.recording_id,
            "endpoint": f"GET /v2{path}",
            "status": res["status"],
            "error": "Call recording response data was not an object.",
        }))
        sys.exit(1)

    tx = data.get("transcript")
    if not isinstance(tx, dict):
        # null transcript: recording still processing, failed, or empty.
        print(json.dumps({
            "ok": False,
            "meeting_id": args.meeting_id,
            "recording_id": args.recording_id,
            "endpoint": f"GET /v2{path}",
            "recording_status": data.get("status"),
            "web_url": data.get("web_url"),
            "error": "Attio returned no transcript for this call recording "
                     "(transcript is null).",
        }))
        sys.exit(1)

    segments = tx.get("segments") or []
    raw = (tx.get("raw_transcript") or "").strip()
    print(json.dumps({
        "ok": True,
        "meeting_id": args.meeting_id,
        "recording_id": args.recording_id,
        "endpoint": f"GET /v2{path}",
        "recording_status": data.get("status"),
        "page_count": 1,
        "segment_count": len(segments),
        "raw_transcript": raw,
        "transcript": segments,
        "web_url": data.get("web_url"),
    }))


def cmd_list_attributes(token: str, args) -> None:
    path = f"/lists/{args.list_id}/attributes?limit={args.limit}&offset={args.offset}"
    res = attio_request(token, "GET", path)
    if res["ok"]:
        attrs = res["data"].get("data", [])
        print(json.dumps({"ok": True, "list": args.list_id, "count": len(attrs), "attributes": attrs}))
    else:
        print(json.dumps({"ok": False, "list": args.list_id, "status": res["status"], "error": res["error"][:300]}))
        sys.exit(1)


def cmd_list_entries(token: str, args) -> None:
    res = attio_request(token, "POST", f"/lists/{args.list_id}/entries/query", {
        "limit": args.limit,
        "offset": args.offset,
    })
    if res["ok"]:
        entries = res["data"].get("data", [])
        print(json.dumps({"ok": True, "list": args.list_id, "count": len(entries), "entries": entries}))
    else:
        print(json.dumps({"ok": False, "list": args.list_id, "status": res["status"], "error": res["error"][:300]}))
        sys.exit(1)


def cmd_statuses(token: str, args) -> None:
    path = f"/{args.target}/{args.identifier}/attributes/{args.attribute}/statuses"
    res = attio_request(token, "GET", path)
    if res["ok"]:
        statuses = res["data"].get("data", [])
        print(json.dumps({"ok": True, "count": len(statuses), "statuses": statuses}))
    else:
        print(json.dumps({"ok": False, "status": res["status"], "error": res["error"][:300]}))
        sys.exit(1)


def cmd_record_entries(token: str, args) -> None:
    path = f"/objects/{args.object}/records/{args.record_id}/entries"
    res = attio_request(token, "GET", path)
    if res["ok"]:
        entries = res["data"].get("data", [])
        print(json.dumps({"ok": True, "object": args.object, "record_id": args.record_id, "count": len(entries), "entries": entries}))
    else:
        print(json.dumps({"ok": False, "object": args.object, "record_id": args.record_id, "status": res["status"], "error": res["error"][:300]}))
        sys.exit(1)


def cmd_tasks(token: str, args) -> None:
    query = {"limit": args.limit, "offset": args.offset, "sort": "created_at:desc"}
    if args.linked_object:
        query["linked_object"] = args.linked_object
    if args.linked_record_id:
        query["linked_record_id"] = args.linked_record_id
    if args.is_completed is not None:
        query["is_completed"] = "true" if args.is_completed else "false"
    res = attio_request(token, "GET", f"/tasks?{parse.urlencode(query)}")
    if res["ok"]:
        tasks = res["data"].get("data", [])
        print(json.dumps({"ok": True, "count": len(tasks), "tasks": tasks}))
    else:
        print(json.dumps({"ok": False, "status": res["status"], "error": res["error"][:300]}))
        sys.exit(1)


def main() -> None:
    p = argparse.ArgumentParser(description="Read-only Attio reads via direct Attio REST API.")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("whoami")

    pq = sub.add_parser("query")
    pq.add_argument("--object", required=True, help="people | companies | deals | ...")
    pq.add_argument("--limit", type=int, default=20)
    pq.add_argument("--filter", default=None, help="Attio filter JSON")
    pq.add_argument("--offset", type=int, default=0)
    pq.add_argument("--all", action="store_true",
                    help="Follow offset pages until a short page (or --max-records).")
    pq.add_argument("--max-records", type=int, default=5000)

    pn = sub.add_parser("notes")
    pn.add_argument("--limit", type=int, default=50)
    pn.add_argument("--offset", type=int, default=0)

    pm = sub.add_parser("meetings")
    pm.add_argument("--limit", type=int, default=50)
    pm.add_argument("--cursor", default=None)
    pm.add_argument("--sort", default=None,
                    choices=["start_desc", "start_asc"],
                    help="Meeting sort order. Use start_desc for a recent-window sweep.")
    pm.add_argument("--ends-from", dest="ends_from", default=None,
                    help="Lower bound ISO8601, e.g. 2026-07-20T00:00:00Z.")
    pm.add_argument("--starts-before", dest="starts_before", default=None,
                    help="Upper bound ISO8601, e.g. 2026-07-26T00:00:00Z.")

    pr = sub.add_parser("recordings")
    pr.add_argument("--meeting-id", dest="meeting_id", required=True)
    pr.add_argument("--limit", type=int, default=50)

    pt = sub.add_parser("transcript")
    pt.add_argument("--meeting-id", dest="meeting_id", required=True)
    pt.add_argument("--recording-id", dest="recording_id", required=True)
    pt.add_argument("--limit", type=int, default=200,
                    help="Ignored; kept for caller compatibility (the inline "
                         "transcript is not paginated).")

    pla = sub.add_parser("list-attributes")
    pla.add_argument("--list", dest="list_id", required=True)
    pla.add_argument("--limit", type=int, default=100)
    pla.add_argument("--offset", type=int, default=0)

    ple = sub.add_parser("list-entries")
    ple.add_argument("--list", dest="list_id", required=True)
    ple.add_argument("--limit", type=int, default=500)
    ple.add_argument("--offset", type=int, default=0)

    pst = sub.add_parser("statuses")
    pst.add_argument("--target", choices=["lists", "objects"], required=True)
    pst.add_argument("--identifier", required=True)
    pst.add_argument("--attribute", required=True)

    pre = sub.add_parser("record-entries")
    pre.add_argument("--object", required=True)
    pre.add_argument("--record-id", dest="record_id", required=True)

    pts = sub.add_parser("tasks")
    pts.add_argument("--limit", type=int, default=500)
    pts.add_argument("--offset", type=int, default=0)
    pts.add_argument("--linked-object", dest="linked_object", default=None)
    pts.add_argument("--linked-record-id", dest="linked_record_id", default=None)
    pts.add_argument("--is-completed", dest="is_completed", choices=["true", "false"], default=None)

    args = p.parse_args()
    token = load_token()
    if args.cmd == "whoami":
        cmd_whoami(token, args)
    elif args.cmd == "query":
        cmd_query(token, args)
    elif args.cmd == "notes":
        cmd_notes(token, args)
    elif args.cmd == "meetings":
        cmd_meetings(token, args)
    elif args.cmd == "recordings":
        cmd_recordings(token, args)
    elif args.cmd == "transcript":
        cmd_transcript(token, args)
    elif args.cmd == "list-attributes":
        cmd_list_attributes(token, args)
    elif args.cmd == "list-entries":
        cmd_list_entries(token, args)
    elif args.cmd == "statuses":
        cmd_statuses(token, args)
    elif args.cmd == "record-entries":
        cmd_record_entries(token, args)
    elif args.cmd == "tasks":
        if args.is_completed is not None:
            args.is_completed = args.is_completed == "true"
        if bool(args.linked_object) != bool(args.linked_record_id):
            raise SystemExit("--linked-object and --linked-record-id must be provided together")
        cmd_tasks(token, args)


if __name__ == "__main__":
    main()

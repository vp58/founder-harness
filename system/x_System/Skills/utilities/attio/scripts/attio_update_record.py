#!/usr/bin/env python3
"""WRITE helper: update field values on an Attio record or a list entry via REST.

Canonical write path per x_System/Skills/utilities/attio/SKILL.md ("Writing via
REST"). When interactive authentication is unavailable in
worker sessions and the authentication policy
forbids browser OAuth, use this REST helper.

Store the bearer token in macOS Keychain under a configured service and
account. Read it via x_System/Scripts/get-secret.sh.

SECURITY: the token is read inside this process and only placed in the
Authorization header. It is NEVER passed on a shell command line, so the vault
security-validator hook does not trip.

SCOPE: this script updates EXISTING records and list entries only. It never
creates or deletes a record, and it never sends outbound anything. Notes go
through attio_write_note.py; reads go through attio_read.py.

MULTISELECT SAFETY: a PATCH on a multiselect attribute REPLACES the whole
value, so sending only the new option silently strips the others (this is how
the `tag_1` / `YourCompany Team` rule gets broken). Use --merge-multiselect <slug> and
the script reads the record first and sends existing options PLUS yours.

VERIFICATION: every write is followed by an automatic read-back, and the
printed `verified` block contains the live server value. Compare it with
`sent` to detect mismatches. A mismatch alone does not cause a non-zero exit.

Subcommands:
  attributes --object people|companies [--limit 100]
      GET /v2/objects/{object}/attributes. Enumerate live slugs BEFORE writing;
      slugs change and writing from memory of the schema is a defect (P0
      "Build The Most Complete Profile Possible").
  show --object people|companies --record-id <uuid> [--slugs a,b,c]
      GET the record and print its current values. Read before you write.
  update --object people|companies --record-id <uuid>
         [--set slug=value ...] [--set-json slug=<json> ...]
         [--values-file <path>] [--merge-multiselect slug ...] [--dry-run]
      PATCH /v2/objects/{object}/records/{record_id}, then read back.
  update-entry --list <uuid-or-slug> --entry-id <uuid>
         [--set slug=value ...] [--set-json slug=<json> ...]
         [--values-file <path>] [--dry-run]
      PATCH /v2/lists/{list}/entries/{entry_id}, then read back. This is the
      path for funnel status / stage fields, which live on the LIST ENTRY, not
      on the person record. Resolve the entry id with
      `attio_read.py record-entries` and the attribute with
      `attio_read.py list-attributes`.

Values:
  --set takes a plain string   (--set job_title="Chief Executive Officer")
  --set-json takes raw JSON    (--set-json email_addresses='["person@example.com"]')
  --values-file takes a JSON object of {slug: value}, which is the safest form
  for anything with quotes, newlines, or non-ASCII. Em-dash hygiene is the
  caller's responsibility.

Examples:
  python3 attio_update_record.py attributes --object people
  python3 attio_update_record.py show --object people --record-id <uuid>
  python3 attio_update_record.py update --object people --record-id <uuid> \
      --set twitter=https://x.com/realhandle
  python3 attio_update_record.py update --object people --record-id <uuid> \
      --set tag_1="YourCompany Team" --merge-multiselect tag_1
"""

from __future__ import annotations
import argparse
import json
import subprocess
import sys
from pathlib import Path
from urllib import error, request

API_BASE = "https://api.attio.com/v2"


def xsystem_dir() -> Path:
    # scripts/attio_update_record.py -> attio -> utilities -> Skills -> x_System
    return Path(__file__).resolve().parents[4]


def load_token() -> str:
    get_secret = xsystem_dir() / "Scripts" / "get-secret.sh"
    if not get_secret.exists():
        raise SystemExit(f"get-secret.sh not found at {get_secret}")
    result = subprocess.run(
        ["bash", str(get_secret), "attio-api-key"],
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        raise SystemExit(
            f"Could not read the configured Attio Keychain secret "
            f"(rc={result.returncode}): {result.stderr.strip()}"
        )
    token = result.stdout.strip()
    if not token:
        raise SystemExit("The configured Attio Keychain secret was empty.")
    return token


def attio_request(token: str, method: str, path: str, body: dict | None = None) -> dict:
    url = f"{API_BASE}{path}"
    data = json.dumps(body).encode() if body is not None else None
    req = request.Request(
        url, data=data, method=method,
        headers={"Authorization": f"Bearer {token}",
                 "Content-Type": "application/json"},
    )
    try:
        with request.urlopen(req, timeout=30) as resp:
            return {"ok": True, "status": resp.status, "data": json.loads(resp.read())}
    except error.HTTPError as e:
        return {"ok": False, "status": e.code, "error": e.read().decode(errors="replace")}
    except error.URLError as e:
        return {"ok": False, "status": None, "error": str(e)}


def fail(status, err) -> None:
    print(json.dumps({"ok": False, "status": status, "error": str(err)[:600]}))
    sys.exit(1)


def flatten(vals):
    """Flatten one Attio attribute value list into comparable plain JSON."""
    out = []
    for v in vals or []:
        if not isinstance(v, dict):
            out.append(v)
            continue
        d = {k: val for k, val in v.items()
             if k not in ("active_from", "active_until", "created_by_actor",
                          "attribute_type")}
        if set(d) == {"value"}:
            d = d["value"]
        elif "option" in d and isinstance(d["option"], dict):
            d = d["option"].get("title")
        elif "status" in d and isinstance(d["status"], dict):
            d = d["status"].get("title")
        out.append(d)
    if len(out) == 1:
        return out[0]
    return out or None


def flatten_values(values: dict) -> dict:
    return {k: flatten(v) for k, v in (values or {}).items()}


def build_values(args) -> dict:
    values: dict = {}
    if getattr(args, "values_file", None):
        p = Path(args.values_file)
        if not p.exists():
            raise SystemExit(f"--values-file not found: {p}")
        loaded = json.loads(p.read_text())
        if not isinstance(loaded, dict):
            raise SystemExit("--values-file must contain a JSON object of {slug: value}")
        values.update(loaded)
    for pair in getattr(args, "set", None) or []:
        if "=" not in pair:
            raise SystemExit(f"--set expects slug=value, got: {pair}")
        k, v = pair.split("=", 1)
        values[k.strip()] = v
    for pair in getattr(args, "set_json", None) or []:
        if "=" not in pair:
            raise SystemExit(f"--set-json expects slug=<json>, got: {pair}")
        k, v = pair.split("=", 1)
        try:
            values[k.strip()] = json.loads(v)
        except json.JSONDecodeError as e:
            raise SystemExit(f"--set-json value for {k} is not valid JSON: {e}")
    if not values:
        raise SystemExit("No values given. Use --set, --set-json or --values-file.")
    return values


def as_list(v):
    return v if isinstance(v, list) else ([] if v is None else [v])


def cmd_attributes(token, args) -> None:
    res = attio_request(token, "GET",
                        f"/objects/{args.object}/attributes?limit={args.limit}")
    if not res["ok"]:
        fail(res["status"], res["error"])
    rows = []
    for a in res["data"].get("data", []):
        rows.append({
            "api_slug": a.get("api_slug"),
            "title": a.get("title"),
            "type": a.get("type"),
            "is_multiselect": a.get("is_multiselect"),
            "is_writable": a.get("is_writable"),
            "is_archived": a.get("is_archived"),
        })
    rows = [r for r in rows if not r.get("is_archived")]
    print(json.dumps({"ok": True, "object": args.object,
                      "count": len(rows), "attributes": rows}, indent=1))


def get_record(token, obj, record_id) -> dict:
    res = attio_request(token, "GET", f"/objects/{obj}/records/{record_id}")
    if not res["ok"]:
        fail(res["status"], res["error"])
    return res["data"].get("data", {})


def cmd_show(token, args) -> None:
    rec = get_record(token, args.object, args.record_id)
    vals = flatten_values(rec.get("values", {}))
    if args.slugs:
        want = {s.strip() for s in args.slugs.split(",") if s.strip()}
        vals = {k: v for k, v in vals.items() if k in want}
    print(json.dumps({"ok": True, "object": args.object,
                      "record_id": args.record_id, "values": vals}, indent=1))


def cmd_update(token, args) -> None:
    values = build_values(args)

    before_rec = get_record(token, args.object, args.record_id)
    before = flatten_values(before_rec.get("values", {}))

    merged_note = {}
    for slug in args.merge_multiselect or []:
        if slug not in values:
            raise SystemExit(f"--merge-multiselect {slug} given but {slug} is not in the values")
        existing = as_list(before.get(slug))
        incoming = as_list(values[slug])
        combined = list(existing)
        for item in incoming:
            if item not in combined:
                combined.append(item)
        values[slug] = combined
        merged_note[slug] = {"existing": existing, "incoming": incoming, "sent": combined}

    touched = sorted(values)
    if args.dry_run:
        print(json.dumps({
            "ok": True, "dry_run": True, "object": args.object,
            "record_id": args.record_id,
            "before": {k: before.get(k) for k in touched},
            "would_send": values, "multiselect_merges": merged_note,
        }, indent=1))
        return

    res = attio_request(token, "PATCH",
                        f"/objects/{args.object}/records/{args.record_id}",
                        {"data": {"values": values}})
    if not res["ok"]:
        fail(res["status"], res["error"])

    after_rec = get_record(token, args.object, args.record_id)
    after = flatten_values(after_rec.get("values", {}))
    verified = {k: after.get(k) for k in touched}
    changed = {k: {"before": before.get(k), "after": after.get(k)}
               for k in touched if before.get(k) != after.get(k)}

    print(json.dumps({
        "ok": True, "object": args.object, "record_id": args.record_id,
        "web_url": f"https://link.example/removed"
                   f"{'person' if args.object == 'people' else 'company'}/"
                   f"{args.record_id}/overview",
        "sent": values, "verified": verified, "changed": changed,
        "multiselect_merges": merged_note,
        "note": "verified is a fresh read-back from Attio, not the write echo",
    }, indent=1))


def cmd_update_entry(token, args) -> None:
    values = build_values(args)
    path = f"/lists/{args.list}/entries/{args.entry_id}"

    res_before = attio_request(token, "GET", path)
    if not res_before["ok"]:
        fail(res_before["status"], res_before["error"])
    before = flatten_values(res_before["data"].get("data", {}).get("entry_values", {}))

    touched = sorted(values)
    if args.dry_run:
        print(json.dumps({
            "ok": True, "dry_run": True, "list": args.list, "entry_id": args.entry_id,
            "before": {k: before.get(k) for k in touched}, "would_send": values,
        }, indent=1))
        return

    res = attio_request(token, "PATCH", path, {"data": {"entry_values": values}})
    if not res["ok"]:
        fail(res["status"], res["error"])

    res_after = attio_request(token, "GET", path)
    if not res_after["ok"]:
        fail(res_after["status"], res_after["error"])
    after = flatten_values(res_after["data"].get("data", {}).get("entry_values", {}))

    print(json.dumps({
        "ok": True, "list": args.list, "entry_id": args.entry_id,
        "sent": values,
        "verified": {k: after.get(k) for k in touched},
        "changed": {k: {"before": before.get(k), "after": after.get(k)}
                    for k in touched if before.get(k) != after.get(k)},
        "note": "verified is a fresh read-back from Attio, not the write echo",
    }, indent=1))


def add_value_args(p) -> None:
    p.add_argument("--set", action="append",
                   help="slug=value (plain string). Repeatable.")
    p.add_argument("--set-json", dest="set_json", action="append",
                   help="slug=<json> for lists/objects. Repeatable.")
    p.add_argument("--values-file", dest="values_file",
                   help="Path to a JSON object of {slug: value}. Safest form.")
    p.add_argument("--dry-run", dest="dry_run", action="store_true",
                   help="Show current values and what would be sent, write nothing.")


def main() -> None:
    p = argparse.ArgumentParser(
        description="Update Attio record / list-entry field values via REST (write helper).")
    sub = p.add_subparsers(dest="cmd", required=True)

    pa = sub.add_parser("attributes")
    pa.add_argument("--object", required=True, choices=["people", "companies", "deals"])
    pa.add_argument("--limit", type=int, default=100)

    ps = sub.add_parser("show")
    ps.add_argument("--object", required=True, choices=["people", "companies", "deals"])
    ps.add_argument("--record-id", dest="record_id", required=True)
    ps.add_argument("--slugs", help="Comma-separated slugs to print. Default all.")

    pu = sub.add_parser("update")
    pu.add_argument("--object", required=True, choices=["people", "companies", "deals"])
    pu.add_argument("--record-id", dest="record_id", required=True)
    pu.add_argument("--merge-multiselect", dest="merge_multiselect", action="append",
                    help="Slug to MERGE instead of replace (multiselect safety). Repeatable.")
    add_value_args(pu)

    pe = sub.add_parser("update-entry")
    pe.add_argument("--list", required=True)
    pe.add_argument("--entry-id", dest="entry_id", required=True)
    add_value_args(pe)

    args = p.parse_args()
    token = load_token()
    {"attributes": cmd_attributes, "show": cmd_show,
     "update": cmd_update, "update-entry": cmd_update_entry}[args.cmd](token, args)


if __name__ == "__main__":
    main()

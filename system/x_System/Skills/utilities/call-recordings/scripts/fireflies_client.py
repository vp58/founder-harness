#!/usr/bin/env python3
"""Fireflies.ai GraphQL read client for call summaries and transcripts.

Why this exists
---------------
The
Fireflies web UI sits behind a login wall, so unauthenticated meeting page reads
return an HTTP 200 summary shell with no transcript. The GraphQL API is
reachable directly and answers `auth_failed` whenever no API key is configured,
distinguishing a missing credential from a service outage.


This client removes the web UI from the path entirely, so Fireflies joins
Zoom as a first-class API source instead of a manual screen-scrape.

Auth
----
Read access requires a Fireflies API key. Get it from
  https://app.fireflies.ai/integrations/custom/fireflies   (Integrations > Fireflies API)
then store it in this computer's key store as `fireflies-api-key`. This asks for the key:
  python3 x_System/Scripts/keychain_login_write.py --prompt --allow-agents fireflies-api-key
The key is read via x_System/Scripts/get-secret.sh
and is never printed or logged. Never write it to disk in plaintext.

API shape
---------
Base: https://api.fireflies.ai/graphql   header: Authorization: Bearer <key>
  query user            -> user_id, email, name, num_transcripts, minutes_consumed
  query transcripts     -> list, filterable by title / host_email / participant_email
  query transcript(id:) -> summary + sentences (the full transcript body)

VERIFICATION STATUS: the endpoint, the auth scheme and the `auth_failed` behaviour
were verified live against api.fireflies.ai. The FIELD NAMES below come
from the Fireflies public API docs and are not verified against a live account,
because Fireflies gates GraphQL introspection behind the same auth as everything else
(an unauthenticated `__schema` query returns auth_failed). So the field set is treated
as unproven: `_query` retries with a reduced field set when the API rejects an unknown
field, and `schema` runs live introspection once an API key is configured. Run
`fireflies_client.py schema` right after storing the key to confirm the shape.

Usage
-----
  fireflies_client.py probe                       # reachability, NO key needed
  fireflies_client.py whoami                      # verify the stored key works
  fireflies_client.py list [--limit N] [--mine]
  fireflies_client.py search <title-substring> [--limit N]
  fireflies_client.py get <transcript_id>         # metadata + summary, no sentences
  fireflies_client.py transcript <transcript_id>  # summary + full transcript text
  fireflies_client.py schema [--type Transcript]  # introspection, once a key exists

Exit codes: 0 ok, 2 missing/invalid key, 3 API error, 4 usage error.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from urllib import error, request

# scripts/ -> call-recordings/ -> utilities/ -> Skills/ -> x_System/ -> vault root
_VAULT_ROOT = Path(__file__).resolve().parents[5]
GET_SECRET = _VAULT_ROOT / "x_System/Scripts/get-secret.sh"

BASE_URL = "https://api.fireflies.ai/graphql"
KEY_ACCOUNT = os.environ.get("FIREFLIES_KEY_ACCOUNT", "fireflies-api-key")
TIMEOUT_SEC = float(os.environ.get("FIREFLIES_TIMEOUT_SEC", "45"))


class FirefliesError(Exception):
    pass


class FirefliesAuthError(FirefliesError):
    """No usable API key (missing, empty, or rejected by Fireflies)."""


# Field sets are ordered widest-first. When Fireflies rejects a field as unknown the
# client falls back to the next narrower set rather than failing the whole read, so a
# docs/workspace schema drift degrades the output instead of breaking the source.
TRANSCRIPT_LIST_FIELDS = [
    "id title dateString duration host_email organizer_email participants",
    "id title dateString duration",
    "id title",
]

TRANSCRIPT_META_FIELDS = [
    "id title dateString duration host_email organizer_email participants "
    "transcript_url meeting_link "
    "summary { overview short_summary keywords action_items outline bullet_gist }",
    "id title dateString duration transcript_url summary { overview action_items keywords }",
    "id title dateString summary { overview }",
    "id title",
]

TRANSCRIPT_FULL_FIELDS = [
    "id title dateString duration host_email participants transcript_url meeting_link "
    "summary { overview short_summary keywords action_items outline bullet_gist } "
    "sentences { index speaker_name text raw_text start_time end_time }",
    "id title dateString duration transcript_url "
    "summary { overview action_items keywords } "
    "sentences { index speaker_name text start_time }",
    "id title dateString sentences { speaker_name text }",
]

USER_FIELDS = [
    "user_id email name num_transcripts minutes_consumed is_admin",
    "user_id email name num_transcripts",
    "email name",
]


def _get_key() -> str:
    """Read the Fireflies key from Keychain/1Password. Fail loud with a fix-it message."""
    if not GET_SECRET.exists():
        raise FirefliesAuthError(f"get-secret.sh not found at {GET_SECRET}")
    try:
        proc = subprocess.run(
            [str(GET_SECRET), KEY_ACCOUNT],
            capture_output=True, text=True, timeout=15,
        )
    except subprocess.TimeoutExpired:
        raise FirefliesAuthError("Timed out reading the Fireflies key from the secret store")
    key = (proc.stdout or "").strip()
    if proc.returncode != 0 or not key or key.startswith("ERROR"):
        raise FirefliesAuthError(
            f"No `{KEY_ACCOUNT}` in the secret store. Fireflies read access is BLOCKED.\n"
            "Fix: open https://app.fireflies.ai/integrations/custom/fireflies, copy the API\n"
            "key, then store it:\n"
            f"  python3 x_System/Scripts/keychain_login_write.py --prompt --allow-agents {KEY_ACCOUNT}\n"
            "Then verify with: fireflies_client.py whoami\n"
            "Never write the key to disk in plaintext."
        )
    return key


def _post(payload: dict, key: str | None) -> dict:
    """POST a GraphQL document. key=None sends no auth header (used by `probe`)."""
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "harness-fireflies-client/1.0",
    }
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = request.Request(
        BASE_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=TIMEOUT_SEC) as resp:
            body = resp.read().decode("utf-8", "replace")
    except error.HTTPError as e:
        try:
            body = e.read().decode("utf-8", "replace")
        except Exception:
            body = ""
        if e.code in (401, 403):
            raise FirefliesAuthError(f"HTTP {e.code} from Fireflies: {body or e.reason}")
        # Fireflies returns GraphQL errors with a non-200 in some cases; if the body
        # parses as GraphQL, let the caller classify it rather than guessing here.
        if body.strip().startswith("{"):
            try:
                return json.loads(body)
            except json.JSONDecodeError:
                pass
        raise FirefliesError(f"HTTP {e.code} from Fireflies: {body or e.reason}")
    except error.URLError as e:
        raise FirefliesError(f"Network error calling Fireflies: {e.reason}")
    try:
        return json.loads(body) if body.strip() else {}
    except json.JSONDecodeError as e:
        raise FirefliesError(f"Non-JSON response from Fireflies: {e}")


def _classify(errors: list) -> tuple[bool, str]:
    """Return (is_unknown_field, message) for a GraphQL error array."""
    msgs = [str(e.get("message", "")) for e in errors if isinstance(e, dict)]
    joined = "; ".join(m for m in msgs if m) or "unknown GraphQL error"
    unknown_field = any(
        "cannot query field" in m.lower() or "unknown field" in m.lower()
        or "did you mean" in m.lower()
        for m in msgs
    )
    return unknown_field, joined


def _query(document_fn, field_sets: list, key: str) -> dict:
    """Run a query, walking to a narrower field set if Fireflies rejects a field."""
    last_msg = ""
    for i, fields in enumerate(field_sets):
        resp = _post({"query": document_fn(fields)}, key)
        errors = resp.get("errors")
        if not errors:
            data = resp.get("data")
            if data is None:
                raise FirefliesError("Fireflies returned neither data nor errors")
            if i > 0:
                data["_note"] = (
                    f"reduced field set #{i + 1} used; the wider set was rejected: {last_msg}"
                )
            return data
        unknown_field, msg = _classify(errors)
        last_msg = msg
        if any(str(e.get("extensions", {}).get("code", "")).lower() == "auth_failed"
               or "auth" in str(e.get("message", "")).lower() and "key" in str(e.get("message", "")).lower()
               for e in errors if isinstance(e, dict)):
            raise FirefliesAuthError(
                f"Fireflies rejected the stored `{KEY_ACCOUNT}`: {msg}\n"
                "The key may be revoked or mistyped. Re-copy it from\n"
                "https://app.fireflies.ai/integrations/custom/fireflies and re-store it."
            )
        if not unknown_field or i == len(field_sets) - 1:
            raise FirefliesError(msg)
    raise FirefliesError(last_msg or "query failed")


def cmd_probe(_args) -> dict:
    """Reachability check that needs NO key.

    This diagnostic separates a Fireflies outage from a missing API key.
    An `auth_failed` reply is the expected unauthenticated response: it proves
    the service is up and DNS and TLS are working without needing a credential.
    """
    resp = _post({"query": "{ user { email } }"}, key=None)
    errors = resp.get("errors") or []
    codes = [str((e.get("extensions") or {}).get("code", "")) for e in errors
             if isinstance(e, dict)]
    reachable = bool(resp)
    auth_gated = any(c == "auth_failed" for c in codes)
    try:
        key_present = bool(_get_key())
    except FirefliesAuthError:
        key_present = False
    return {
        "endpoint": BASE_URL,
        "reachable": reachable,
        "auth_gated": auth_gated,
        "key_present": key_present,
        "verdict": (
            "ready" if key_present and reachable
            else "service up, key missing" if reachable and auth_gated
            else "service unreachable or unexpected response"
        ),
        "raw_errors": codes or None,
    }


def cmd_whoami(_args) -> dict:
    return _query(lambda f: f"{{ user {{ {f} }} }}", USER_FIELDS, _get_key())


def cmd_list(args) -> dict:
    filters = [f"limit: {int(args.limit)}"]
    if getattr(args, "mine", False):
        filters.append("mine: true")
    arg_str = ", ".join(filters)
    return _query(
        lambda f: f"{{ transcripts({arg_str}) {{ {f} }} }}",
        TRANSCRIPT_LIST_FIELDS,
        _get_key(),
    )


def cmd_search(args) -> dict:
    title = json.dumps(args.query)  # JSON-quote to escape quotes in the title
    return _query(
        lambda f: f"{{ transcripts(title: {title}, limit: {int(args.limit)}) {{ {f} }} }}",
        TRANSCRIPT_LIST_FIELDS,
        _get_key(),
    )


def cmd_get(args) -> dict:
    tid = json.dumps(args.transcript_id)
    return _query(
        lambda f: f"{{ transcript(id: {tid}) {{ {f} }} }}",
        TRANSCRIPT_META_FIELDS,
        _get_key(),
    )


def cmd_transcript(args) -> dict:
    """Summary + full transcript for one meeting, flattened to a readable shape."""
    tid = json.dumps(args.transcript_id)
    data = _query(
        lambda f: f"{{ transcript(id: {tid}) {{ {f} }} }}",
        TRANSCRIPT_FULL_FIELDS,
        _get_key(),
    )
    t = data.get("transcript") or {}
    sentences = t.get("sentences") or []
    lines = []
    for s in sentences:
        if not isinstance(s, dict):
            continue
        speaker = s.get("speaker_name") or "Unknown"
        text = s.get("text") or s.get("raw_text") or ""
        if text:
            lines.append(f"{speaker}: {text}")
    return {
        "id": t.get("id") or args.transcript_id,
        "title": t.get("title"),
        "date": t.get("dateString"),
        "duration": t.get("duration"),
        "participants": t.get("participants"),
        "transcript_url": t.get("transcript_url"),
        "summary": t.get("summary"),
        "transcript_text": "\n".join(lines) or None,
        "sentence_count": len(lines),
        "_note": data.get("_note"),
    }


def cmd_schema(args) -> dict:
    """Real introspection. Only works once a key exists; confirms the field names above."""
    if args.type:
        tname = json.dumps(args.type)
        doc = f'{{ __type(name: {tname}) {{ name fields {{ name }} }} }}'
    else:
        doc = "{ __schema { queryType { fields { name } } } }"
    resp = _post({"query": doc}, _get_key())
    if resp.get("errors"):
        _, msg = _classify(resp["errors"])
        raise FirefliesError(msg)
    return resp.get("data") or {}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Fireflies.ai GraphQL read client")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("probe", help="Reachability + key presence (no key needed)")
    sp.set_defaults(func=cmd_probe)

    sp = sub.add_parser("whoami", help="Verify the stored key works")
    sp.set_defaults(func=cmd_whoami)

    sp = sub.add_parser("list", help="List recent transcripts")
    sp.add_argument("--limit", type=int, default=20)
    sp.add_argument("--mine", action="store_true", help="Only meetings you own")
    sp.set_defaults(func=cmd_list)

    sp = sub.add_parser("search", help="Find transcripts by title substring")
    sp.add_argument("query")
    sp.add_argument("--limit", type=int, default=20)
    sp.set_defaults(func=cmd_search)

    sp = sub.add_parser("get", help="Metadata + summary for one transcript")
    sp.add_argument("transcript_id")
    sp.set_defaults(func=cmd_get)

    sp = sub.add_parser("transcript", help="Summary + full transcript text")
    sp.add_argument("transcript_id")
    sp.set_defaults(func=cmd_transcript)

    sp = sub.add_parser("schema", help="Introspect the live schema (needs a key)")
    sp.add_argument("--type", default="", help="Introspect one type, e.g. Transcript")
    sp.set_defaults(func=cmd_schema)

    args = p.parse_args(argv)
    try:
        result = args.func(args)
    except FirefliesAuthError as e:
        print(str(e), file=sys.stderr)
        return 2
    except FirefliesError as e:
        print(f"Fireflies API error: {e}", file=sys.stderr)
        return 3
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

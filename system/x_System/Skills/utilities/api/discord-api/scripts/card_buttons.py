#!/usr/bin/env python3
"""One place that decides whether a card's Approve button is live.

Rule ready-before-shown, button form (P0, from an owner request:
"Whenever checks are failing, run all of those
checks first before showing me the card" and "A system where I
press send and it does not work is unacceptable").

A card whose draft still owes a send check (or failed one at staging) shows its
Approve button DISABLED, labelled "Approve (not ready)", with the exact reason
on the card. Reject stays live. Before this, a not-ready card still carried a working Approve button and a line saying the checks re-run at send, so several taps
were refused. Nothing here sends, skips or loosens a
check: the send gate still re-runs every owed, hold, duplicate and recency
check after a tap and fails closed. This only stops a button from being offered
when we already know the send will be refused.

Readiness source of truth: the send-time check record (send_time_checks.py).
Owed checks in it = not ready. A pending record may also carry ready=false
from staging (readiness failures).

CLI:
  card_buttons.py sweep [--recheck] [--dry-run] [--channel ID]
      Every live pending card in every thread: re-read readiness, optionally
      re-run owed checks (bounded), and set the Approve button to match.
  card_buttons.py list
      Every live pending card, its thread and whether Approve is live.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
PENDING_DIR = VAULT / "x_System/Assistant/discord-gateway/pending"
STC_PATH = VAULT / "x_System/Skills/comms/outbound-consistency/scripts/send_time_checks.py"
SCRIPT_DIR = Path(__file__).resolve().parent
_LIVE = re.compile(r"^[0-9a-f]{12}\.json$")


def button_payload(sha_prefix: str, ready: bool = True, reason: str = "") -> dict:
    """The token message body. Not ready: Approve disabled, no typed token offered."""
    if ready:
        return {"content": f"send sha:{sha_prefix}",
                "components": [{"type": 1, "components": [
                    {"type": 2, "style": 3, "label": "Approve", "custom_id": f"approve:{sha_prefix}"},
                    {"type": 2, "style": 4, "label": "Reject", "custom_id": f"reject:{sha_prefix}"}]}]}
    why = (reason or "a send check has not passed").strip()[:300]
    return {"content": f"**Not ready, Approve is off:** {why}. This card cannot send. "
                       f"A fixed draft comes as a new card. (ref {sha_prefix})",
            "components": [{"type": 1, "components": [
                {"type": 2, "style": 2, "label": "Approve (not ready)",
                 "custom_id": f"approve:{sha_prefix}", "disabled": True},
                {"type": 2, "style": 4, "label": "Reject", "custom_id": f"reject:{sha_prefix}"}]}]}


def _stc():
    spec = importlib.util.spec_from_file_location("send_time_checks_cb", STC_PATH)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(STC_PATH.parent))
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


def owed_checks(rec: dict, stc=None) -> list[str]:
    """Checks this card's draft still owes, from the send-time check record."""
    full = str(rec.get("full_sha") or rec.get("sha256") or "")
    owed = list(rec.get("send_time_checks") or [])
    if full:
        try:
            stc = stc or _stc()
            p = stc.record_path(full)
            if p.exists():
                owed = list(json.loads(p.read_text()).get("checks") or [])
        except Exception:  # noqa: BLE001  fall back to the pending copy
            pass
    return owed


def readiness(rec: dict, stc=None) -> tuple[bool, str]:
    """(ready, reason). Not ready if any check is owed or staging recorded a failure."""
    owed = owed_checks(rec, stc)
    fails = list((rec.get("readiness") or {}).get("failures") or [])
    stale_owed = "owes the" in str(rec.get("not_ready_reason") or "")
    # A card marked not ready only because it owed checks is ready once those
    # checks have cleared (preclear). Restore the buttons so the owner can act.
    
    if rec.get("ready") is False and not owed and not fails and not stale_owed:
        return False, str(rec.get("not_ready_reason") or "marked not ready at staging")
    if owed or fails:
        names = ", ".join(c.replace("_", " ") for c in owed) or "staging check"
        detail = f"; {fails[0][:200]}" if fails else ""
        return False, f"owes the {names} check{'s' if len(owed) > 1 else ''}{detail}"
    return True, ""


def is_ready_by_sha(sha_prefix: str) -> tuple[bool, str]:
    try:
        rec = json.loads((PENDING_DIR / f"{sha_prefix}.json").read_text())
    except Exception:  # noqa: BLE001  no record: default to the staging decision
        return True, ""
    return readiness(rec)


def _token() -> str:
    sys.path.insert(0, str(SCRIPT_DIR))
    import request_approval as ra  # noqa: E402
    return ra.load_discord_token_retry()


def _http(method: str, path: str, token: str, body: dict | None = None):
    req = urllib.request.Request(
        f"https://discord.com/api/v10{path}", method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bot {token}", "Content-Type": "application/json",
                 "User-Agent": "HarnessCardButtons/1.0"})
    for i in range(4):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                raw = r.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(float(json.loads(e.read() or b"{}").get("retry_after", 2)) + 0.5)
                continue
            raise
    raise RuntimeError("Discord rate limited")


def live_records(channel: str = "") -> list[tuple[Path, dict]]:
    out = []
    for p in sorted(PENDING_DIR.iterdir()):
        if not _LIVE.match(p.name):
            continue
        try:
            d = json.loads(p.read_text())
        except Exception:  # noqa: BLE001
            continue
        if d.get("claimed_at") or d.get("batch_full_sha"):
            continue
        if channel and str(d.get("discord_prompt_channel_id")) != channel:
            continue
        out.append((p, d))
    return out


def set_button(path: Path, rec: dict, ready: bool, reason: str, token: str, dry: bool) -> str:
    sha = path.stem
    ch = str(rec.get("discord_prompt_channel_id") or "")
    mid = str(rec.get("discord_token_message_id") or "")
    if not (ch and mid):
        return "no button message on record"
    if dry:
        return "would set " + ("live" if ready else "off")
    try:
        msg = _http("GET", f"/channels/{ch}/messages/{mid}", token)
    except urllib.error.HTTPError as e:
        return f"button message unreadable (HTTP {e.code})"
    comps = msg.get("components") or []
    if not comps:
        return "card already has no buttons (retired)"
    btns = (comps[0].get("components") or []) if comps else []
    live_now = any(b.get("custom_id", "").startswith("approve:") and not b.get("disabled") for b in btns)
    if live_now == ready:
        state = "unchanged"
    else:
        _http("PATCH", f"/channels/{ch}/messages/{mid}", token, button_payload(sha, ready, reason))
        state = "Approve " + ("enabled" if ready else "disabled")
    # Re-read before writing: a tap may have claimed it meanwhile.
    if path.exists():
        fresh = json.loads(path.read_text())
        fresh["ready"] = ready
        fresh["not_ready_reason"] = "" if ready else reason
        tmp = path.with_suffix(".tmp-cb")
        tmp.write_text(json.dumps(fresh, indent=2))
        os.replace(tmp, path)
    return state


def plain(raw: str) -> str:
    try:
        gw = VAULT / "x_System/Assistant/discord-gateway/scripts"
        if str(gw) not in sys.path:
            sys.path.insert(0, str(gw))
        import plain_reason  # noqa: PLC0415
        return plain_reason.short_reason(raw)
    except Exception:  # noqa: BLE001
        return "a final check did not pass"


def take_down(path: Path, rec: dict, raw_failure: str) -> str:
    """Void a card whose draft failed a real check and say why in one line."""
    import subprocess  # noqa: PLC0415
    sys.path.insert(0, str(SCRIPT_DIR))
    import card_lifecycle  # noqa: PLC0415
    why = plain(raw_failure)
    res = card_lifecycle.void(path.stem, f"held: {why}", display="delete")
    ch = str(rec.get("discord_prompt_channel_id") or "")
    to = str((rec.get("email") or {}).get("to") or "this person") if isinstance(rec.get("email"), dict) else "this person"
    if ch:
        subprocess.run([sys.executable, str(SCRIPT_DIR / "send_message.py"), "--channel-id", ch, "--message",
                        f"I took down the draft to {to}: {why}. Nothing was sent. The draft is still in Gmail."],
                       capture_output=True, text=True, timeout=120, env={**os.environ, "CARD_TO_BOTTOM_DISABLE": "1"})
    subprocess.run([sys.executable, str(SCRIPT_DIR / "send_message.py"), "--channel-id", ERRORS_CHANNEL_ID,
                    "--message", f"card_buttons took down card {path.stem} ({to}): {raw_failure[:900]}"],
                   capture_output=True, text=True, timeout=120, env={**os.environ, "CARD_TO_BOTTOM_DISABLE": "1"})
    return f"taken down ({res.get('status')})"


def sweep(recheck: bool = False, dry: bool = False, channel: str = "", budget: float = 900.0) -> list[dict]:
    stc = _stc()
    token = "" if dry else _token()
    t0 = time.monotonic()
    rows = []
    for path, rec in live_records(channel):
        owed = owed_checks(rec, stc)
        note = ""
        # Checks cleared long ago get re-run before they go stale, so an old
        # card stays a working card (refresh_due, send_time_checks.py).
        refresh = []
        if recheck and rec.get("full_sha"):
            try:
                p = stc.record_path(rec["full_sha"])
                if p.exists():
                    refresh = stc.refresh_due(json.loads(p.read_text()))
            except Exception:  # noqa: BLE001  nothing to refresh
                refresh = []
        if (owed or refresh) and recheck and rec.get("full_sha") and time.monotonic() - t0 < budget:
            try:
                res = stc.preclear(rec["full_sha"], dnc_budget_sec=180)
                note = f"recheck cleared {res.get('cleared')} still {res.get('still_owed')}"
                if res.get("failures"):
                    rec.setdefault("readiness", {})["failures"] = res["failures"]
            except Exception as exc:  # noqa: BLE001  stays owed
                note = f"recheck could not run ({exc})"
        ready, reason = readiness(rec, stc)
        fails = [str(f) for f in ((rec.get("readiness") or {}).get("failures") or [])]
        real_fail = bool(fails) and not any(w in f for f in fails for w in
                                            ("did not finish", "timed out", "timeout", "could not run"))
        if not ready and real_fail and not dry and rec.get("operation") == "gmail_send":
            # No greyed-out cards (owner preference: a card they cannot act on
            # should not be an option). A card that failed a real check is taken
            # down with one plain line; the draft stays in Gmail for the worker.
            state = take_down(path, rec, fails[0])
        else:
            state = set_button(path, rec, ready, reason, token, dry)
        rows.append({"sha": path.stem, "thread": rec.get("discord_prompt_channel_id"),
                     "op": rec.get("operation"), "to": str((rec.get("email") or {}).get("to") or rec.get("target") or "")[:60],
                     "ready": ready, "reason": reason, "button": state, "note": note})
        if not dry:
            time.sleep(0.4)
    rows += sweep_batches(stc, token, dry, channel)
    return rows


def sweep_batches(stc, token: str, dry: bool, channel: str = "") -> list[dict]:
    """Batch cards: one Approve sends every member, so any member that owes a
    check makes the whole batch button not ready."""
    groups: dict[tuple, list[tuple[Path, dict]]] = {}
    for p in sorted(PENDING_DIR.iterdir()):
        if not _LIVE.match(p.name):
            continue
        try:
            d = json.loads(p.read_text())
        except Exception:  # noqa: BLE001
            continue
        if d.get("claimed_at") or not d.get("batch_full_sha"):
            continue
        ch = str(d.get("discord_prompt_channel_id") or "")
        if channel and ch != channel:
            continue
        key = (str(d["batch_full_sha"])[:12], ch, str(d.get("discord_token_message_id") or ""))
        groups.setdefault(key, []).append((p, d))
    rows = []
    for (b12, ch, mid), members in groups.items():
        owing = [p.stem for p, d in members if not readiness(d, stc)[0]]
        ready = not owing
        reason = "" if ready else f"{len(owing)} of {len(members)} drafts in this batch owe a send check"
        state = "would set " + ("live" if ready else "off") if dry else "no button message on record"
        if not dry and ch and mid:
            try:
                msg = _http("GET", f"/channels/{ch}/messages/{mid}", token)
                btns = ((msg.get("components") or [{}])[0].get("components") or []) if msg.get("components") else []
                live_now = any(b.get("custom_id", "").startswith("approve:") and not b.get("disabled") for b in btns)
                if not btns:
                    state = "card already has no buttons (retired)"
                elif live_now == ready:
                    state = "unchanged"
                else:
                    _http("PATCH", f"/channels/{ch}/messages/{mid}", token, button_payload(b12, ready, reason))
                    state = "Approve " + ("enabled" if ready else "disabled")
            except urllib.error.HTTPError as e:
                state = f"button message unreadable (HTTP {e.code})"
        rows.append({"sha": b12, "thread": ch, "op": "batch", "to": f"{len(members)} drafts",
                     "ready": ready, "reason": reason, "button": state, "note": ""})
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sweep")
    s.add_argument("--recheck", action="store_true")
    s.add_argument("--dry-run", action="store_true")
    s.add_argument("--channel", default="")
    s.add_argument("--budget", type=float, default=900.0)
    sub.add_parser("list")
    a = ap.parse_args()
    if a.cmd == "list":
        stc = _stc()
        for p, d in live_records():
            r, why = readiness(d, stc)
            print(json.dumps({"sha": p.stem, "thread": d.get("discord_prompt_channel_id"),
                              "ready": r, "reason": why}))
        return 0
    rows = sweep(a.recheck, a.dry_run, a.channel, a.budget)
    print(json.dumps(rows, indent=1))
    if a.recheck and not a.dry_run and not a.channel:
        # Every live email card keeps its Gmail copy (owner preference: "All these
        # drafts should be added to my Gmail as well by default"). Re-creates a missing
        # copy once, never for an email already sent; failures never break the sweep.
        try:
            import subprocess
            heal = Path(__file__).resolve().parents[2] / "gmail-api/scripts/mirror_card_draft.py"
            r = subprocess.run([sys.executable, str(heal), "--heal-live"], capture_output=True,
                               text=True, timeout=600)
            print("gmail heal:", (r.stdout or r.stderr or "").strip()[-1500:])
        except Exception as exc:  # noqa: BLE001
            print(f"gmail heal could not run: {exc}", file=sys.stderr)
        # Then reconcile cards with Gmail to keep drafts in sync with the inbox:
        # void cards already sent from Gmail, flag cards
        # whose Gmail copy they edited (their version wins, no send), clear provably stale copies.
        try:
            rec = Path(__file__).resolve().parents[2] / "gmail-api/scripts/mirror_reconcile.py"
            r = subprocess.run([sys.executable, str(rec), "--apply"], capture_output=True,
                               text=True, timeout=600)
            print("gmail reconcile:", (r.stdout or r.stderr or "").strip()[-1500:])
        except Exception as exc:  # noqa: BLE001
            print(f"gmail reconcile could not run: {exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

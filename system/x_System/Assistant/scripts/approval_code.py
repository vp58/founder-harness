#!/usr/bin/env python3
"""Issue and redeem single-use two-digit Discord approval codes."""

import argparse
import contextlib
import datetime as dt
import fcntl
import hashlib
import json
from pathlib import Path
import re
import secrets
import sys

ROOT = Path(__file__).resolve().parents[1]
STATE_DIR = ROOT / "approval-codes"
STATE = STATE_DIR / "state.json"


LOCK = STATE_DIR / "state.lock"


class StateError(SystemExit):
    pass


def load_state():
    """Read the ledger. A corrupt or unreadable ledger is a loud error, never an empty pool."""
    if not STATE.exists():
        return {"approvals": []}
    try:
        data = json.loads(STATE.read_text())
    except (OSError, ValueError) as exc:
        raise StateError(f"approval code ledger unreadable at {STATE}: {exc}")
    if not isinstance(data, dict) or not isinstance(data.get("approvals"), list):
        raise StateError(f"approval code ledger malformed at {STATE}: no approvals list")
    return data


def save_state(data):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    temp = STATE.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2) + "\n")
    temp.replace(STATE)


@contextlib.contextmanager
def locked():
    """One writer at a time: concurrent workers can never hand out the same code."""
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with open(LOCK, "a+") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def validate_auto_marketing_receipt(manifest, receipt_path):
    if "Workflow: Auto Marketing" not in manifest:
        return
    if not receipt_path:
        raise SystemExit("Auto Marketing approval requires --dedup-receipt")
    receipt = json.loads(Path(receipt_path).read_text())
    digest = hashlib.sha256(manifest.encode()).hexdigest()
    if receipt.get("passed") is not True or receipt.get("complete_tracker_scan") is not True:
        raise SystemExit("Auto Marketing duplicate gate did not pass")
    if receipt.get("manifest_sha256") != digest:
        raise SystemExit("Auto Marketing duplicate receipt does not match manifest")
    checked = dt.datetime.fromisoformat(receipt["checked_at"].replace("Z", "+00:00"))
    if dt.datetime.now(dt.timezone.utc) - checked > dt.timedelta(hours=2):
        raise SystemExit("Auto Marketing duplicate receipt is stale")


def validate_meta_manifest(manifest):
    """Meta ads manifests must pass meta_manifest_lint (rule meta-ads-recommendation-safety)."""
    lint_dir = Path(__file__).resolve().parents[2] / "Skills" / "marketing" / "meta-ads" / "scripts"
    sys.path.insert(0, str(lint_dir))
    try:
        import meta_manifest_lint
    except Exception as exc:  # fail closed: a Meta manifest with no lint gets no code
        if re.search(r"meta marketing api|act_\d{6,}|\bad ?set", manifest, re.I):
            raise SystemExit(f"Meta manifest lint unavailable: {exc}")
        return
    if not meta_manifest_lint.is_meta(manifest):
        return
    problems = meta_manifest_lint.lint_manifest(manifest)
    if problems:
        raise SystemExit("Meta manifest refused by meta_manifest_lint:\n" + "\n".join(problems))


def validate_harness_manifest(manifest):
    """A public version of this system gets a code only after its own reverse check passed on that exact content."""
    if not re.search(r"founder[- ]harness", manifest, re.I) or not re.search(r"\bcontent tree\b|\bcommit\b", manifest, re.I):
        return
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Skills/founder-harness-export/scripts"))
    try:
        import system_shared
    except Exception as exc:  # fail closed
        raise SystemExit(f"No code: the reverse check could not be loaded: {exc}")
    if why := system_shared.refuse(manifest):
        raise SystemExit("No code: " + why)


# Pool rules to prevent pool exhaustion from blocking pending jobs.
# If unredeemed active codes never expire and
# every code issued in 14 days stays blocked, the 90-code pool runs out.
ACTIVE_TTL = dt.timedelta(days=7)        # an unredeemed code dies after 7 days
REUSE_COOLDOWN = dt.timedelta(days=14)   # preferred gap before a number is reused
MIN_REUSE_GAP = dt.timedelta(hours=48)   # hard floor: never reuse a number seen in 48 hours
LOW_POOL_WARN = 15


def _issued(item):
    try:
        return dt.datetime.fromisoformat(item["issued_at"].replace("Z", "+00:00"))
    except (KeyError, ValueError, AttributeError):
        return None


def _is_live(item, now):
    """Active and inside its TTL. An active code past its TTL approves nothing."""
    if item.get("status") != "active":
        return False
    issued = _issued(item)
    return issued is not None and now - issued <= ACTIVE_TTL


def expire_stale(data, now=None):
    """Mark active codes past ACTIVE_TTL as expired. Returns the codes expired."""
    now = now or dt.datetime.now(dt.timezone.utc)
    gone = []
    for item in data["approvals"]:
        if item.get("status") == "active" and not _is_live(item, now):
            item["status"] = "expired"
            item["expired_at"] = now.isoformat()
            item["expired_reason"] = f"unredeemed after {ACTIVE_TTL.days} days"
            gone.append(item["code"])
    return gone


def _pool(data, now):
    """Return (preferred, fallback) code lists.

    preferred: never live, not issued in REUSE_COOLDOWN.
    fallback: never live, not issued in MIN_REUSE_GAP, oldest last-issue first.
    A live code is never reused. A code Owner saw in the last 48 hours is never
    reused, so two live manifests in one thread can never share a number
    (preventing a code from being reissued hours after an earlier use).
    """
    live, last = set(), {}
    for item in data["approvals"]:
        code = item.get("code")
        if _is_live(item, now):
            live.add(code)
            continue
        issued = _issued(item)
        if issued is None:
            if item.get("status") == "active":
                live.add(code)  # unknown age, treat as live: fail safe
            continue
        if code not in last or issued > last[code]:
            last[code] = issued
    preferred, fallback = [], []
    for n in range(10, 100):
        code = f"{n:02d}"
        if code in live:
            continue
        seen = last.get(code)
        if seen is None or now - seen >= REUSE_COOLDOWN:
            preferred.append(code)
        elif now - seen >= MIN_REUSE_GAP:
            fallback.append(code)
    fallback.sort(key=lambda c: last[c])
    return preferred, fallback


def available_codes(data, now=None):
    """Every issuable code, preferred first. Callers use len() as the pool size."""
    now = now or dt.datetime.now(dt.timezone.utc)
    preferred, fallback = _pool(data, now)
    return preferred + fallback


def pick_code(data, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    preferred, fallback = _pool(data, now)
    if preferred:
        return secrets.choice(preferred)
    if fallback:
        return fallback[0]  # least recently issued number
    live = sum(1 for item in data["approvals"] if _is_live(item, now))
    raise SystemExit(
        "No two-digit approval codes available: "
        f"{live} codes are live (under {ACTIVE_TTL.days} days old) and every other number "
        f"was issued in the last {int(MIN_REUSE_GAP.total_seconds() // 3600)} hours. "
        "Unblock: void finished approvals by setting their status to voided, then retry."
    )


def health(now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    data = load_state()
    stale = sum(1 for i in data["approvals"] if i.get("status") == "active" and not _is_live(i, now))
    preferred, fallback = _pool(data, now)
    free = len(preferred) + len(fallback)
    return {
        "ok": free > 0,
        "low": free < LOW_POOL_WARN,
        "live": sum(1 for i in data["approvals"] if _is_live(i, now)),
        "stale_active": stale,
        "free_preferred": len(preferred),
        "free_total": free,
    }


def validate_clarity(manifest):
    """Rule approval-asks-stand-alone: a code is never issued on a list
    that does not say, per item, what is true now and after, why, the case against, and
    what happens if they say no. Fails closed if the checker cannot load."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import approval_clarity
    ok, missing = approval_clarity.check_manifest(manifest)
    if not ok:
        raise SystemExit(approval_clarity.manifest_error(missing))


def issue(path, label, dedup_receipt=None):
    manifest = Path(path).read_text()
    if not manifest.strip():
        raise SystemExit("Manifest is empty")
    validate_auto_marketing_receipt(manifest, dedup_receipt)
    validate_meta_manifest(manifest)
    validate_harness_manifest(manifest)
    validate_clarity(manifest)
    digest = hashlib.sha256(manifest.encode()).hexdigest()
    with locked():
        data = load_state()
        now = dt.datetime.now(dt.timezone.utc)
        expired = expire_stale(data, now)
        for item in data["approvals"]:
            if _is_live(item, now) and item["sha256"] == digest:
                if expired:
                    save_state(data)
                print(item["code"])
                return
        code = pick_code(data, now)
        data["approvals"].append({
            "code": code,
            "label": label,
            "sha256": digest,
            "manifest": manifest,
            "status": "active",
            "issued_at": now.isoformat(),
        })
        save_state(data)
        free = len(available_codes(data, now))
    if free < LOW_POOL_WARN:
        print(f"warning: approval code pool low ({free} free)", file=sys.stderr)
    print(code)


def redeem(code, *, attachment_gate=False):
    with locked():
        _redeem(code, attachment_gate)


def _redeem(code, attachment_gate):
    data = load_state()
    now = dt.datetime.now(dt.timezone.utc)
    if expire_stale(data, now):
        save_state(data)
    matches = [item for item in data["approvals"] if item["code"] == code and _is_live(item, now)]
    if len(matches) != 1:
        raise SystemExit("Approval code is not active (unknown, used, voided or older than 7 days)")
    item = matches[0]
    # Attachment codes are redeemed only after the upload guard verifies the
    # authenticated Discord response and claims its replay ledger. Generic
    # listener redemption may inspect the proposal but must not consume it early.
    # This flag conveys no authorization; the guard independently fetches proof.
    if item.get("label") == "Discord exact attachments" and not attachment_gate:
        print(json.dumps({key: item[key] for key in ("code", "label", "sha256", "manifest")}, indent=2))
        return
    item["status"] = "redeemed"
    item["redeemed_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    save_state(data)
    print(json.dumps({key: item[key] for key in ("code", "label", "sha256", "manifest")}, indent=2))


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("issue")
    create.add_argument("--manifest-file", required=True)
    create.add_argument("--label", required=True)
    create.add_argument("--dedup-receipt")
    approve = sub.add_parser("redeem")
    approve.add_argument("code")
    sub.add_parser("health", help="self-check: pool size, stale codes; exit 1 when empty")
    args = parser.parse_args()
    if args.command == "issue":
        issue(args.manifest_file, args.label, args.dedup_receipt)
    elif args.command == "health":
        report = health()
        print(json.dumps(report, indent=2))
        sys.exit(0 if report["ok"] else 1)
    else:
        redeem(args.code)


if __name__ == "__main__":
    main()

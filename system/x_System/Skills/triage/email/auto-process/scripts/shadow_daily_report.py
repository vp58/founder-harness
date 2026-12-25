#!/usr/bin/env python3
"""Daily shadow-judge update to the local-models Discord thread.

Runs via launchd (com.harness.shadow-judge-daily-report) once a day.
Posts a short digest of the shadow ledger to a configured Discord thread.
Idempotent per day via a lastrun marker; --force overrides (for manual runs).
Posting to the owner's own Discord thread needs no approval gate.
"""
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

TRIAGE_DIR = Path("__HARNESS_HOME__/x_System/Assistant/triage")
LEDGER = TRIAGE_DIR / "shadow-judge-ledger.jsonl"
SPOOL_DIR = TRIAGE_DIR / "shadow-120b-spool"
MARKER = TRIAGE_DIR / "shadow-daily-report.lastrun"
THREAD_ID = "<DISCORD_THREAD_ID>"
SEND = "__HARNESS_HOME__/x_System/Scripts/notify.py"


def rows():
    out = []
    if not LEDGER.exists():
        return out
    for line in LEDGER.open():
        try:
            out.append(json.loads(line))
        except Exception:
            continue
    return out


def main() -> int:
    force = "--force" in sys.argv
    today = datetime.now().strftime("%Y-%m-%d")
    if not force and MARKER.exists() and MARKER.read_text().strip() == today:
        return 0  # already posted today

    all_rows = rows()
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    def is_new(r):
        try:
            return datetime.fromisoformat(r["ts"]) >= cutoff
        except Exception:
            return False
    new = [r for r in all_rows if is_new(r)]

    def stats(rs):
        scored = [r for r in rs if r.get("agree") is not None]
        agree = sum(1 for r in scored if r.get("agree"))
        dangerous = [r for r in scored if r.get("dangerous_disagreement")]
        errs = len(rs) - len(scored)
        return scored, agree, dangerous, errs

    scored_all, agree_all, dang_all, _ = stats(all_rows)
    scored_new, agree_new, dang_new, errs_new = stats(new)

    lines = [f"**Daily shadow update ({today})**"]
    if not all_rows:
        lines.append("Ledger is empty: no judge calls were shadowed yet.")
    else:
        pct_all = f"{agree_all/len(scored_all)*100:.1f}%" if scored_all else "n/a"
        pct_new = f"{agree_new/len(scored_new)*100:.1f}%" if scored_new else "n/a"
        lines.append(
            f"Last 24h: {len(new)} shadowed calls, {len(scored_new)} scored, "
            f"agreement {pct_new}, local-call errors {errs_new}."
        )
        lines.append(
            f"All-time: {len(scored_all)} scored, agreement {pct_all}, "
            f"dangerous disagreements {len(dang_all)}."
        )
        for r in dang_new:
            lines.append(
                f"DANGEROUS disagreement: {r.get('from_domain','?')} | "
                f"{r.get('subject','?')[:70]} | prod {r['prod'].get('disposition')} "
                f"vs local {r['local'].get('disposition')}/{r['local'].get('confidence')}"
            )
        spool_n = len(list(SPOOL_DIR.glob("*.json"))) if SPOOL_DIR.exists() else 0
        lines.append(f"120B batch queue: {spool_n} prompt(s) spooled.")
        if not dang_new and scored_new:
            lines.append("No dangerous disagreements in the last 24h.")
    # Self-healing health pass: check the local serving
    # layer and heal it if needed; triage-side problems alert, never auto-edit.
    try:
        import importlib.util as _ilu
        _hp = Path(__file__).resolve().parent / "shadow_health.py"
        _hs = _ilu.spec_from_file_location("shadow_health", _hp)
        _hm = _ilu.module_from_spec(_hs)
        _hs.loader.exec_module(_hm)
        lines.append(_hm.run_health_pass())
    except Exception as exc:
        lines.append(f"Health: health pass itself errored ({str(exc)[:100]})")

    lines.append("(Promotion bar: 14 days, 200+ samples, zero dangerous, 95%+ agreement.)")

    msg = "\n".join(lines)
    r = subprocess.run(["python3", SEND, "--channel-id", THREAD_ID, "--message", msg],
                       capture_output=True, text=True, timeout=120)
    if r.returncode == 0:
        try:
            MARKER.write_text(today)
        except Exception:
            pass
        print("posted")
        return 0
    print(f"send failed: {r.stderr[-300:]}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

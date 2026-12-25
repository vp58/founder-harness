#!/usr/bin/env python3
"""Self-healing, self-learning control loop for the site-b weekly email agent.

Strictly read-only over HubSpot, DNS, and logs. Never schedules, sends, or mutates
HubSpot lists or emails. Tracks source failure streaks, evaluates the Gmail entry
gate against live HubSpot statistics and DNS/Postmaster readiness, audits learning
and experiment ledgers, and emits a concrete repair list.

Run:
  python3 x_System/Skills/marketing/websites/site-b/email/scripts/control_loop.py
  python3 x_System/Skills/marketing/websites/site-b/email/scripts/control_loop.py --offline
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SKILL_DIR = HERE.parent
VAULT = SKILL_DIR.parents[5]
STATE_DIR = SKILL_DIR / "state"
WEEKLY_STATE_DIR = VAULT / "x_System/Assistant/state/site-b-weekly-email"
GET_SECRET = VAULT / "x_System/Scripts/get-secret.sh"
SCRIPTS_DIR = VAULT / "x_System/Scripts"
VERIFY_LOG = HERE / "verify-new-signups.log"
SCHEMA = "site-b-email-control-loop/v1"
HS = "https://api.hubapi.com"

CORE_LISTS = ("LIST_A", "LIST_B", "LIST_C", "LIST_D", "DEAD_MAILBOX_LIST_ID", "LIST_F", "LIST_G", "LIST_H", "LIST_I", "LIST_J")
DEAD_MAILBOX_LIST = "DEAD_MAILBOX_LIST_ID"
GMAIL_GATE_THRESHOLDS = {
    "hardbounce_max": 2.0,
    "softbounce_max": 5.0,
    "spam_max": 0.1,
    "unsub_max": 0.5,
    "delivered_min": 97.0,
    "gmail_delivered_min": 95.0,
}

sys.path.insert(0, str(SCRIPTS_DIR))
import active_agent_contract as aac  # noqa: E402
sys.path.insert(0, str(HERE))
import postmaster  # noqa: E402


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not path.exists():
        return rows
    for idx, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                rows.append(obj)
        except json.JSONDecodeError as exc:
            rows.append({"_invalid_line": idx, "_error": str(exc)})
    return rows


def evaluate_gmail_gate(
    stats_ratios: dict[str, Any] | None,
    postmaster_verified: bool,
    dead_mailbox_suppressed: bool,
    gmail_delivered_ratio: float | None = None,
    gmail_spam_pct: float | None = None,
) -> dict[str, Any]:
    """Decide whether the next weekly send is clear to start or widen Gmail."""
    blockers: list[str] = []
    warnings: list[str] = []

    if not stats_ratios:
        blockers.append("no verified post-send HubSpot statistics for the latest send")
    else:
        hb = float(stats_ratios.get("hardbounceratio", 99.0))
        sb = float(stats_ratios.get("softbounceratio", 99.0))
        sp = float(stats_ratios.get("spamreportratio", 99.0))
        un = float(stats_ratios.get("unsubscribedratio", 99.0))
        dl = float(stats_ratios.get("deliveredratio", 0.0))
        if hb >= GMAIL_GATE_THRESHOLDS["hardbounce_max"]:
            blockers.append(f"hard bounce rate {hb:.2f}% is at or above {GMAIL_GATE_THRESHOLDS['hardbounce_max']}% limit")
        if sb >= GMAIL_GATE_THRESHOLDS["softbounce_max"]:
            blockers.append(f"soft bounce rate {sb:.2f}% is at or above {GMAIL_GATE_THRESHOLDS['softbounce_max']}% limit")
        if sp >= GMAIL_GATE_THRESHOLDS["spam_max"]:
            blockers.append(f"spam report rate {sp:.3f}% is at or above {GMAIL_GATE_THRESHOLDS['spam_max']}% limit")
        if un >= GMAIL_GATE_THRESHOLDS["unsub_max"]:
            blockers.append(f"unsubscribe rate {un:.2f}% is at or above {GMAIL_GATE_THRESHOLDS['unsub_max']}% limit")
        if dl < GMAIL_GATE_THRESHOLDS["delivered_min"]:
            blockers.append(f"delivery rate {dl:.2f}% is below {GMAIL_GATE_THRESHOLDS['delivered_min']}% minimum")

    if not dead_mailbox_suppressed:
        blockers.append("required recipient suppression list is not active yet")

    if gmail_delivered_ratio is not None and gmail_delivered_ratio < GMAIL_GATE_THRESHOLDS["gmail_delivered_min"]:
        blockers.append(
            f"Gmail delivery rate {gmail_delivered_ratio:.2f}% is below {GMAIL_GATE_THRESHOLDS['gmail_delivered_min']}% minimum"
        )

    if gmail_spam_pct is not None and gmail_spam_pct >= GMAIL_GATE_THRESHOLDS["spam_max"]:
        blockers.append(
            f"Gmail's own spam rate for us {gmail_spam_pct:.2f}% is at or above {GMAIL_GATE_THRESHOLDS['spam_max']}% limit"
        )

    if not postmaster_verified:
        warnings.append("Google Postmaster Tools does not show news.site-b.example as verified")

    if blockers:
        status = "hold_gmail"
        next_step = "Complete one send to the cleaned business list under 2% hard bounce first, then add the initial cohort of verified Gmail openers."
    elif warnings:
        status = "ready_for_pilot_verify_postmaster"
        next_step = "Verify news.site-b.example in Google Postmaster Tools, then start Gmail warm-up with the initial cohort of verified openers."
    else:
        status = "ready_for_gmail"
        next_step = "Clear to open or advance Gmail warm-up ladder on the next approved send."

    return {
        "status": status,
        "ready": len(blockers) == 0,
        "blockers": blockers,
        "warnings": warnings,
        "next_step": next_step,
        "thresholds": GMAIL_GATE_THRESHOLDS,
    }


def _hs_token() -> str:
    res = subprocess.run([str(GET_SECRET), "hubspot-private-app-token"], capture_output=True, text=True, timeout=20)
    if res.returncode != 0 or not res.stdout.strip():
        raise RuntimeError("hubspot-private-app-token unavailable via get-secret.sh")
    return res.stdout.strip()


def _hs_req(method: str, path: str, tok: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    last_err: Exception | None = None
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Authorization": f"Bearer {tok}"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    for _ in range(2):
        req = urllib.request.Request(HS + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as exc:
            last_err = exc
    raise RuntimeError(f"HubSpot {method} {path} failed: {last_err}")


def _hs_get(path: str, tok: str) -> dict[str, Any]:
    return _hs_req("GET", path, tok)


def _hs_post(path: str, tok: str, body: dict[str, Any]) -> dict[str, Any]:
    return _hs_req("POST", path, tok, body)


def check_dns() -> dict[str, Any]:
    def dig(rtype: str, name: str) -> list[str]:
        res = subprocess.run(["dig", "+short", rtype, name], capture_output=True, text=True, timeout=15)
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip() or f"dig {rtype} {name} failed")
        return [line.strip().strip('"') for line in res.stdout.splitlines() if line.strip()]

    txt_root = dig("TXT", "news.site-b.example")
    dmarc = dig("TXT", "_dmarc.news.site-b.example")
    dkim1 = dig("CNAME", "hs1-ACCOUNT-ID._domainkey.news.site-b.example")
    dkim2 = dig("CNAME", "hs2-ACCOUNT-ID._domainkey.news.site-b.example")
    spf_ok = any("v=spf1" in t and "hubspotemail.net" in t for t in txt_root)
    dmarc_ok = any(t.startswith("v=DMARC1") for t in dmarc)
    dkim_ok = bool(dkim1 and dkim2)
    return {
        "ok": spf_ok and dmarc_ok and dkim_ok,
        "spf_ok": spf_ok,
        "dkim_ok": dkim_ok,
        "dmarc_ok": dmarc_ok,
    }


def check_verify_log(now: dt.datetime, log_path: Path = VERIFY_LOG) -> dict[str, Any]:
    if not log_path.exists():
        return {"ok": False, "error": f"missing {log_path.name}", "last_run": None}
    lines = [l for l in log_path.read_text(encoding="utf-8", errors="ignore").splitlines() if l.strip()]
    ts_re = re.compile(r"^\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\]")
    last_ts = None
    for line in reversed(lines):
        m = ts_re.match(line)
        if m:
            last_ts = dt.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")
            break
    if last_ts is None:
        return {"ok": False, "error": "no timestamped entries in verify-new-signups.log", "last_run": None}
    age_hours = (now.replace(tzinfo=None) - last_ts).total_seconds() / 3600.0
    return {
        "ok": age_hours <= 48.0,
        "last_run": last_ts.isoformat(sep=" "),
        "age_hours": round(age_hours, 1),
        "error": None if age_hours <= 48.0 else f"signup verifier stale ({age_hours:.1f}h since last run)",
    }


def latest_sent_state(weekly_dir: Path = WEEKLY_STATE_DIR) -> dict[str, Any] | None:
    sent_rows: list[dict[str, Any]] = []
    for p in sorted(weekly_dir.glob("20*-W*.json")):
        if "-manifest" in p.name:
            continue
        data = read_json(p, None)
        if isinstance(data, dict) and data.get("email_id") and data.get("sent_at_utc"):
            sent_rows.append(data)
    return sent_rows[-1] if sent_rows else None


def update_source_health(
    previous: dict[str, Any],
    observed: dict[str, dict[str, Any]],
    today_iso: str,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    sources = dict(previous.get("sources", {}))
    repairs: list[dict[str, Any]] = []
    for name, info in observed.items():
        ok = bool(info.get("ok"))
        prev = sources.get(name, {})
        streak = 0 if ok else int(prev.get("failure_streak", 0)) + 1
        entry = {
            "ok": ok,
            "failure_streak": streak,
            "last_checked": today_iso,
            "last_error": None if ok else info.get("error", "unknown failure"),
        }
        sources[name] = entry
        if not ok:
            repairs.append({
                "kind": "source_failure",
                "source": name,
                "failure_streak": streak,
                "error": entry["last_error"],
                "escalate_to_errors": streak >= 2,
            })
    return {"schema": SCHEMA, "sources": sources}, repairs


def audit(
    today: dt.date,
    offline: bool = False,
    state_dir: Path = STATE_DIR,
    weekly_dir: Path = WEEKLY_STATE_DIR,
    verify_log: Path = VERIFY_LOG,
    write: bool = True,
) -> dict[str, Any]:
    now = dt.datetime.combine(today, dt.time(12, 0))
    observed: dict[str, dict[str, Any]] = {}
    lists_summary: dict[str, Any] = {}
    live_ratios: dict[str, Any] | None = None
    dead_mailbox_suppressed = False
    postmaster_verified = False
    pm: dict[str, Any] = {}

    last_sent = latest_sent_state(weekly_dir)
    if last_sent and last_sent.get("stats", {}).get("ratios"):
        live_ratios = last_sent["stats"]["ratios"]

    # 1. Verify-new-signups log recency (local)
    vlog = check_verify_log(now, verify_log)
    observed["verify_new_signups"] = vlog

    # 2. Live DNS & HubSpot checks (unless --offline)
    if not offline:
        try:
            dns = check_dns()
            observed["dns_auth"] = {
                "ok": dns["ok"],
                "error": None if dns["ok"] else f"DNS auth incomplete: {dns}",
                "details": dns,
            }
        except Exception as exc:  # noqa: BLE001
            observed["dns_auth"] = {"ok": False, "error": str(exc)}

        # Gmail's own view. A TXT record alone is not proof, only Google's API state is.
        # A missing consent waits on Owner, so it is a gate warning, not a broken source.
        pm = postmaster.read(today=today)
        postmaster_verified = bool(pm.get("verified"))
        if not pm.get("needs_consent"):
            observed["postmaster"] = {"ok": pm["ok"], "error": pm["error"]}

        try:
            tok = _hs_token()
            list_problems: list[str] = []
            for lid in CORE_LISTS:
                lst = _hs_get(f"/crm/v3/lists/{lid}", tok).get("list", {})
                lists_summary[lid] = {
                    "name": lst.get("name"),
                    "size": lst.get("size"),
                    "status": lst.get("processingStatus"),
                }
                if lst.get("processingStatus") != "COMPLETE":
                    list_problems.append(f"list {lid} status={lst.get('processingStatus')}")
            # Confirm Dead Mailbox Suppression list is COMPLETE and populated
            dead_meta = lists_summary.get(DEAD_MAILBOX_LIST) or {}
            dead_mailbox_suppressed = (
                dead_meta.get("status") == "COMPLETE" and int(dead_meta.get("size") or 0) > 0
            )
            observed["hubspot_lists"] = {
                "ok": len(list_problems) == 0,
                "error": "; ".join(list_problems) if list_problems else None,
            }

            if last_sent and last_sent.get("email_id"):
                eid = last_sent["email_id"]
                st = _hs_get(
                    f"/marketing/v3/emails/statistics/list?emailIds={eid}"
                    f"&startTimestamp=2026-12-18T00:00:00Z&endTimestamp={(today + dt.timedelta(days=2)).isoformat()}T00:00:00Z",
                    tok,
                )
                agg = st.get("aggregate", {})
                if agg.get("ratios"):
                    live_ratios = agg["ratios"]
                observed["hubspot_stats"] = {"ok": bool(agg.get("ratios")), "error": None if agg.get("ratios") else "empty stats"}
            else:
                observed["hubspot_stats"] = {"ok": True, "error": None}
        except Exception as exc:  # noqa: BLE001
            observed["hubspot_lists"] = {"ok": False, "error": str(exc)}
            observed["hubspot_stats"] = {"ok": False, "error": str(exc)}

    # 3. Learning and experiment contract checks
    learning_rows = read_jsonl(state_dir / "active-agent-learning.jsonl")
    learning_eval = aac.evaluate_learning_loop([r for r in learning_rows if "_invalid_line" not in r])
    exp_rows = read_jsonl(state_dir / "experiments.jsonl")
    experiment_errors: list[dict[str, Any]] = []
    for row in exp_rows:
        if row.get("_invalid_line"):
            experiment_errors.append({"line": row["_invalid_line"], "errors": [row["_error"]]})
            continue
        errs = aac.validate_experiment(row)
        if errs:
            experiment_errors.append({"experiment_id": row.get("experiment_id"), "errors": errs})

    skill_contract_errors = aac.validate_skill_text((SKILL_DIR / "SKILL.md").read_text(encoding="utf-8"))

    # 4. Update failure streaks and compute Gmail gate
    health_path = state_dir / "source-health.json"
    prev_health = read_json(health_path, {"sources": {}})
    new_health, repairs = update_source_health(prev_health, observed, today.isoformat())

    gmail_gate = evaluate_gmail_gate(
        stats_ratios=live_ratios,
        postmaster_verified=postmaster_verified,
        dead_mailbox_suppressed=dead_mailbox_suppressed,
        gmail_spam_pct=pm.get("max_spam_pct"),
    )

    status = "healthy"
    if repairs or learning_eval["errors"] or experiment_errors or skill_contract_errors:
        status = "repair_needed"

    result = {
        "schema": SCHEMA,
        "date": today.isoformat(),
        "status": status,
        "offline": offline,
        "lists": lists_summary,
        "latest_sent_email_id": last_sent.get("email_id") if last_sent else None,
        "latest_ratios": live_ratios,
        "dead_mailbox_suppressed": dead_mailbox_suppressed,
        "postmaster_verified": postmaster_verified,
        "postmaster": pm,
        "gmail_gate": gmail_gate,
        "source_health": new_health["sources"],
        "repairs": repairs,
        "learning_eval": learning_eval,
        "experiment_errors": experiment_errors,
        "skill_contract_errors": skill_contract_errors,
    }

    if write:
        state_dir.mkdir(parents=True, exist_ok=True)
        weekly_dir.mkdir(parents=True, exist_ok=True)
        health_path.write_text(json.dumps(new_health, indent=2) + "\n", encoding="utf-8")
        (weekly_dir / "control-loop-latest.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--no-write", action="store_true")
    args = ap.parse_args(argv)
    res = audit(dt.date.fromisoformat(args.date), offline=args.offline, write=not args.no_write)
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

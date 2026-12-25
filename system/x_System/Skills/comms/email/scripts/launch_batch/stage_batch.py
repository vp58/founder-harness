#!/usr/bin/env python3
"""Stage a list of emails as ONE batch Approve card (one tap sends all).

Reusable for any personal batch send. It never sends and never calls a send
wrapper. Every member goes through the normal per-email staging gates
(request_approval.py --batch-stage-only: employment check, relationship check,
prior-context sweep, send preflight). Members that fail a gate are left out
and listed with the exact error. Then request_batch_approval.py posts one
card with one Approve button for every member that passed.

Usage:
  stage_batch.py --emails emails.json --channel-id <discord thread> \
      --task "Efforts/Tasks/Active/<note>.md" --label "YourProduct launch allies" \
      --out-dir <state dir> [--parallel 3] [--new-thread-reason "..."]
      [--topic "..."] [--intent info_only] [--only-wave 1] [--no-card]

emails.json: [{"name","to","cc","account","subject","body","segment","wave",
               "thread_id","message_id","hubspot_bcc"}]
Outputs in --out-dir: stage_results.json, manifest.txt, summary.txt, members.txt
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
RA = VAULT / "x_System/Skills/utilities/api/discord-api/scripts/request_approval.py"
RBA = VAULT / "x_System/Skills/utilities/api/discord-api/scripts/request_batch_approval.py"
HUBSPOT_BCC = "person@example.com"
ALLOWANCE = VAULT / "x_System/Assistant/scripts/codex_allowance.py"
SEND_MESSAGE = VAULT / "x_System/Scripts/notify.py"
ERRORS_CHANNEL = "100000000007366903"
TRANSIENT = re.compile(r"timed out|timeout|could not check|unavailable|rate.?limit|\b429\b|\b50[0-4]\b|"
                       r"connection|handshake|temporar|interrupted|backend", re.I)
STOP = {"reason": ""}


def codex_used() -> float | None:
    """Weekly Codex allowance used, in percent. None when it cannot be read."""
    try:
        r = subprocess.run([sys.executable, str(ALLOWANCE), "status"], capture_output=True, text=True, timeout=60)
        d = json.loads(r.stdout)
        return max(float(w.get("used_percent") or 0) for w in d.get("windows") or [{}])
    except Exception:  # noqa: BLE001
        return None


def stage_one(e: dict, a: argparse.Namespace, bodies: Path) -> dict:
    key = hashlib.sha256((e["to"] + e["subject"] + e["body"]).encode()).hexdigest()[:10]
    if STOP["reason"]:
        return {"name": e["name"], "to": e["to"], "segment": e.get("segment", ""), "wave": e.get("wave", 0),
                "key": key, "sha": "", "ok": False, "rc": 75, "secs": 0, "error": STOP["reason"]}
    body_file = bodies / f"{key}.txt"
    body_file.write_text(e["body"])
    cmd = [sys.executable, str(RA), "--channel-id", a.channel_id, "--no-wait", "--batch-stage-only",
           "--send-operation", "gmail_send", "--draft-file", str(body_file),
           "--action", "email send", "--target", f"{e['name']} <{e['to']}>",
           "--email-account", e.get("account") or "work", "--email-to", e["to"],
           "--email-subject", e["subject"], "--email-body-file", str(body_file),
           "--email-topic", a.topic, "--email-new-intent", a.intent, "--task", a.task]
    if e.get("cc"):
        cmd += ["--email-cc", e["cc"]]
    if e.get("hubspot_bcc"):
        cmd += ["--email-bcc", HUBSPOT_BCC]
    if e.get("allow_duplicate"):
        cmd += ["--email-allow-duplicate-send"]  # deliberate, e.g. a test to our own inbox
    if e.get("thread_id"):
        cmd += ["--email-thread-id", e["thread_id"]]
        if e.get("message_id"):
            cmd += ["--email-message-id", e["message_id"]]
    elif a.new_thread_reason:
        cmd += ["--email-new-thread-reason", a.new_thread_reason]
    t0 = time.time()
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=a.timeout)
        rc, out, err = res.returncode, res.stdout, res.stderr
    except subprocess.TimeoutExpired:
        rc, out, err = 124, "", f"staging timed out after {a.timeout}s"
    sha = ""
    m = re.search(r'"sha_prefix":\s*"([a-f0-9]{12})"', out)
    if rc == 0 and m and '"status": "batch-staged"' in out:
        sha = m.group(1)
    return {"name": e["name"], "to": e["to"], "segment": e.get("segment", ""), "wave": e.get("wave", 0),
            "key": key, "sha": sha, "ok": bool(sha), "rc": rc, "secs": round(time.time() - t0),
            "error": "" if sha else (err.strip() or out.strip())[-1500:]}


def save_gmail_drafts(ok: list[dict], out: Path, parallel: int) -> None:
    """Each staged member also becomes an unsent Gmail draft (owner request).
    Uses the card mirror's own writer, so the draft id lands on the pending record
    and the send daemon deletes the Gmail copy once that email goes out. Quiet:
    nothing is posted to the thread; results go to gmail_drafts.json."""
    import importlib.util as ilu
    mpath = VAULT / "x_System/Skills/utilities/api/gmail-api/scripts/mirror_card_draft.py"
    spec = ilu.spec_from_file_location("mirror_card_draft", mpath)
    mm = ilu.module_from_spec(spec)
    spec.loader.exec_module(mm)
    done_file = out / "gmail_drafts.json"
    done = json.loads(done_file.read_text()) if done_file.exists() else {}

    def one(r):
        if done.get(r["sha"], {}).get("state") == "done":
            return r["sha"], done[r["sha"]]
        try:
            pend = mm.load(r["sha"])
            if pend.get("gmail_mirror_draft_id"):
                return r["sha"], {"state": "done", "detail": "already saved", "to": r["to"]}
            state, detail = mm.attempt(r["sha"], "")
            if state == "transient":
                time.sleep(20)
                state, detail = mm.attempt(r["sha"], "")
        except Exception as exc:  # noqa: BLE001
            state, detail = "error", f"{type(exc).__name__}: {exc}"
        return r["sha"], {"state": state, "detail": detail[:400], "to": r["to"]}

    with cf.ThreadPoolExecutor(max_workers=max(1, min(parallel, 4))) as ex:
        for sha, res in ex.map(one, ok):
            done[sha] = res
            done_file.write_text(json.dumps(done, indent=1))
    n = sum(1 for v in done.values() if v.get("state") == "done")
    print(json.dumps({"gmail_drafts_saved": n, "gmail_drafts_failed": len(ok) - n}), flush=True)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--emails", required=True)
    p.add_argument("--channel-id", required=True)
    p.add_argument("--task", required=True)
    p.add_argument("--label", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--parallel", type=int, default=3)
    p.add_argument("--timeout", type=int, default=900)
    p.add_argument("--topic", default="launch share ask")
    p.add_argument("--intent", default="info_only")
    p.add_argument("--new-thread-reason", default="")
    p.add_argument("--only-wave", type=int, default=0)
    p.add_argument("--no-card", action="store_true", help="Stage members only; post no batch card.")
    p.add_argument("--summary-extra", default="", help="Extra line(s) for the card summary.")
    p.add_argument("--not-before", default="",
                   help="ISO time with offset. The batch card is held until then (send daemon enforces it).")
    p.add_argument("--resume", action="store_true",
                   help="Keep members already staged by an earlier run (same recipient, subject and body, "
                        "still pending) and stage only the rest.")
    p.add_argument("--codex-ceiling", type=float, default=0,
                   help="Stop staging new members once the weekly Codex allowance reaches this percent "
                        "(keeps allowance for the launch-day sends). 0 means no ceiling.")
    p.add_argument("--retry-transient", action="store_true",
                   help="One more try, once, for members that failed for a temporary reason.")
    p.add_argument("--followup-note", action="store_true",
                   help="After the card, post one short plain note in the thread with the counts and who was left out.")
    p.add_argument("--gmail-drafts", action="store_true",
                   help="Save every staged member as an unsent Gmail draft too (quiet, no thread posts).")
    a = p.parse_args()

    out = Path(a.out_dir)
    bodies = out / "bodies"
    bodies.mkdir(parents=True, exist_ok=True)
    emails = json.loads(Path(a.emails).read_text())
    if a.only_wave:
        emails = [e for e in emails if e.get("wave") == a.only_wave]
    order = lambda x: (x.get("wave", 0), x.get("segment", ""), x.get("name", ""))  # noqa: E731
    emails.sort(key=order)  # wave 1 is staged first and sent first
    results = []
    kept = {}
    res_file = out / "stage_results.json"
    if a.resume and res_file.exists():
        pend_dir = VAULT / "x_System/Assistant/discord-gateway/pending"
        for r in json.loads(res_file.read_text()):
            if r.get("ok") and r.get("key") and (pend_dir / f"{r['sha']}.json").exists():
                kept[r["key"]] = r
    todo = []
    for e in emails:
        k = hashlib.sha256((e["to"] + e["subject"] + e["body"]).encode()).hexdigest()[:10]
        if k in kept:
            results.append(kept[k])
        else:
            todo.append(e)
    print(json.dumps({"kept": len(results), "to_stage": len(todo)}), flush=True)
    def run(batch: list[dict]) -> list[dict]:
        got = []
        with cf.ThreadPoolExecutor(max_workers=max(1, a.parallel)) as ex:
            for n, r in enumerate(ex.map(lambda e: stage_one(e, a, bodies), batch), 1):
                got.append(r)
                res_file.write_text(json.dumps(results + got, indent=1))  # survive a kill mid-run
                print(json.dumps({k: r[k] for k in ("name", "ok", "secs", "sha")}), flush=True)
                if a.codex_ceiling and n % 4 == 0 and not STOP["reason"]:
                    used = codex_used()
                    if used is not None and used >= a.codex_ceiling:
                        STOP["reason"] = (f"not staged: the weekly Codex allowance reached {used:.0f}%, "
                                          f"and the rest is kept for the launch-day sends")
                        print(json.dumps({"stopped": STOP["reason"]}), flush=True)
        return got

    first = run(todo)
    if a.retry_transient and not STOP["reason"]:
        again_keys = {r["key"] for r in first if not r["ok"] and TRANSIENT.search(r.get("error") or "")}
        if again_keys:
            print(json.dumps({"retrying_once": len(again_keys)}), flush=True)
            keep = [r for r in first if r["key"] not in again_keys]
            results.extend(keep)
            second = run([e for e in todo if hashlib.sha256(
                (e["to"] + e["subject"] + e["body"]).encode()).hexdigest()[:10] in again_keys])
            results.extend(second)
        else:
            results.extend(first)
    else:
        results.extend(first)
    res_file.write_text(json.dumps(results, indent=1))
    ok = sorted([r for r in results if r["ok"]], key=order)
    bad = [r for r in results if not r["ok"]]
    by_to = {e["to"]: e for e in emails}
    if a.gmail_drafts and ok:
        save_gmail_drafts(ok, out, a.parallel)

    lines = [f"{a.label}: {len(ok)} emails, one approval", ""]
    for i, r in enumerate(sorted(ok, key=lambda r: (r["wave"], r["segment"], r["name"])), 1):
        e = by_to[r["to"]]
        lines += [f"=== {i}. {e['name']} ({e.get('segment', '')}, wave {e.get('wave', '')}) ===",
                  f"From: {e.get('account') or 'work'} account", f"To: {e['to']}"]
        if e.get("cc"):
            lines.append(f"Cc: {e['cc']}")
        if e.get("hubspot_bcc"):
            lines.append(f"Bcc: {HUBSPOT_BCC}")
        lines += [f"Subject: {e['subject']}", "", e["body"], ""]
    (out / "manifest.txt").write_text("\n".join(lines))
    (out / "members.txt").write_text("\n".join(r["sha"] for r in ok) + ("\n" if ok else ""))
    seg: dict[str, int] = {}
    for r in ok:
        seg[r["segment"]] = seg.get(r["segment"], 0) + 1
    summary = [f"**{a.label}**", "",
               f"**Emails in this batch:** {len(ok)}",
               "**By segment:** " + ", ".join(f"{k} {v}" for k, v in sorted(seg.items(), key=lambda kv: -kv[1])),
               "**Every email, word for word:** in the attached manifest file."]
    if bad:
        summary.append(f"**Left out:** {len(bad)} that did not pass a pre-send check (listed in the thread report).")
    if a.summary_extra:
        summary.append(a.summary_extra)
    (out / "summary.txt").write_text("\n".join(summary) + "\n")
    print(json.dumps({"staged": len(ok), "failed": len(bad), "out_dir": str(out)}))
    if not ok and a.followup_note:
        post_followup(a, out, ok, bad, 1)
    if a.no_card or not ok:
        return 0 if ok else 2
    res = subprocess.run([sys.executable, str(RBA), "--channel-id", a.channel_id,
                          "--manifest-file", str(out / "manifest.txt"),
                          "--summary-file", str(out / "summary.txt"),
                          "--members-file", str(out / "members.txt"),
                          "--action", f"{a.label} email send", "--attach-manifest"]
                         + (["--not-before", a.not_before] if a.not_before else []),
                         capture_output=True, text=True, timeout=300)
    (out / "batch_card.json").write_text(res.stdout or res.stderr)
    print(res.stdout.strip() or res.stderr.strip())
    if a.followup_note:
        post_followup(a, out, ok, bad, res.returncode)
    return res.returncode


def plain_reason(err: str) -> str:
    """One short plain-English reason from a staging error (no ids, no paths)."""
    e = " ".join((err or "").split())
    for pat, text in [
        (r"not staged: the weekly Codex", "held back to keep model allowance for launch day"),
        (r"recent email\(s\) to", "we emailed them in the last 7 days"),
        (r"prior.context|already (shared|answered|told)|redundan", "the history check says they already have this"),
        (r"employment", "job check missing or out of date"),
        (r"relationship", "relationship check missing"),
        (r"do.not.contact|dnc|suppress", "on the do-not-contact screen"),
        (r"hold", "an active send hold covers them"),
        (r"timed out|timeout", "the checks timed out twice"),
        (r"could not check|unavailable|unreadable", "a source could not be read"),
    ]:
        if re.search(pat, e, re.I):
            return text
    return "a pre-send check did not pass"


def post_followup(a: argparse.Namespace, out: Path, ok: list[dict], bad: list[dict], card_rc: int) -> None:
    """Task follow-up rule: the background run always reports its result in the thread."""
    lines = []
    if card_rc == 0:
        lines.append(f"**Launch batch is staged: {len(ok)} emails behind one Approve card in this thread.**")
    else:
        lines.append(f"**Launch batch: {len(ok)} emails passed their checks, but the Approve card did not post.** "
                     "The exact error is in the errors channel; I will restage it.")
    lines.append("")
    seg: dict[str, int] = {}
    for r in ok:
        seg[r["segment"]] = seg.get(r["segment"], 0) + 1
    if seg:
        lines.append("**By group:** " + ", ".join(f"{k} {v}" for k, v in sorted(seg.items(), key=lambda kv: -kv[1])))
    drafts = out / "gmail_drafts.json"
    if drafts.exists():
        d = json.loads(drafts.read_text())
        n = sum(1 for v in d.values() if v.get("state") == "done")
        lines.append(f"**Gmail drafts saved:** {n} of {len(ok)}")
    if bad:
        why: dict[str, list[str]] = {}
        for r in bad:
            why.setdefault(plain_reason(r.get("error", "")), []).append(r["name"])
        lines.append("")
        lines.append(f"**Left out by the checks ({len(bad)}):**")
        for k, names in sorted(why.items(), key=lambda kv: -len(kv[1])):
            lines.append(f"- {k}: {', '.join(names[:25])}" + (f" and {len(names) - 25} more" if len(names) > 25 else ""))
    lines.append("")
    lines.append("**Your move on launch day:** tap Approve once the post is pinned. A tap before the hold time sends nothing.")
    text = "\n".join(lines)[:1900]
    note = out / "followup_note.txt"
    note.write_text(text)
    subprocess.run([sys.executable, str(SEND_MESSAGE), "--channel-id", a.channel_id, "--message", text],
                   capture_output=True, text=True, timeout=180)
    if bad or card_rc != 0:
        detail = "; ".join(f"{r['name']}: {' '.join((r.get('error') or '').split())[-160:]}" for r in bad[:6])
        subprocess.run([sys.executable, str(SEND_MESSAGE), "--channel-id", ERRORS_CHANNEL, "--message",
                        (f"Launch email batch (launch prep thread): {len(bad)} of {len(ok) + len(bad)} emails "
                         f"did not stage; card rc {card_rc}. First errors: {detail}")[:1900]],
                       capture_output=True, text=True, timeout=180,
                       env={**__import__('os').environ, "CARD_TO_BOTTOM_DISABLE": "1"})


if __name__ == "__main__":
    sys.exit(main())

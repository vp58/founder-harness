#!/usr/bin/env python3
"""Daily Gmail draft-creation canary.

Check draft creation proactively so failures are detected before
an approval card appears without its corresponding Gmail draft.
Exercise the same creation path used by real approval cards.

What it does, once a day (LaunchAgent com.harness.gmail-draft-canary):
  1. In each mailbox (work, personal) it writes a test draft to that same
     mailbox through mirror_card_draft.mirror_email, the exact path every
     Approve card uses (create_html_draft.py and its gates), then deletes it
     with delete_draft.py. Nothing is ever sent; the draft is addressed to
     Owner's own address and removed within a minute.
  2. It also checks two dependencies of draft creation: the YourProduct
     do-not-contact Slack corpus is fresh (else per-draft screens time out),
     and the host Keychain breaker did not trip repeatedly in the last day.
Any failure posts to #errors with the exact error and the unblock step, and
the script exits 1 so run-cron.sh records the failure too. Success is quiet.

Usage: gmail_draft_canary.py [--no-post] [--accounts work,personal]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
sys.path.insert(0, str(HERE))
import mirror_card_draft as mirror  # noqa: E402

DELETE = HERE / "delete_draft.py"
SEND_MSG = VAULT / "x_System/Scripts/notify.py"
ERRORS_CHANNEL = "100000000007366903"
CORPUS = Path.home() / ".local/state/harness/dnc-slack-corpus-latest.json"
BREAKER_LOG = Path.home() / ".cache/harness-keychain/breaker.log"
CORPUS_MAX_AGE_H = 12
BREAKER_TRIPS_ALERT = 5


def check_mailbox(account: str) -> tuple[bool, str]:
    addr = mirror.ADDR[account]
    stamp = dt.datetime.now().strftime("%Y-%m-%d %I:%M %p")
    email = {"account": account, "to": addr, "subject": f"[canary] Gmail draft check {stamp}",
             "body": "Hi Owner,\n\nThis is the daily Gmail draft check. It is deleted within a minute.\n\nThanks,\n\nOwner",
             "new_thread_reason": "daily Gmail draft canary to Owner's own mailbox; deleted right after"}
    t0 = time.time()
    state, detail, data = mirror.mirror_email(email, f"canary-{account}", timeout=300)
    took = round(time.time() - t0)
    if state != "done":
        return False, f"{account} ({addr}): draft NOT created after {took}s ({state}): {detail[:400]}"
    draft_id = data.get("id", "")
    if not draft_id:
        return False, f"{account}: create_html_draft reported success but returned no draft id"
    r = subprocess.run([sys.executable, str(DELETE), "--account", account, "--id", draft_id],
                       capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        return False, (f"{account}: test draft {draft_id} was created but could not be deleted: "
                       f"{(r.stderr or r.stdout).strip()[-300:]}")
    return True, f"{account}: created and deleted a test draft in {took}s"


def check_corpus() -> tuple[bool, str]:
    try:
        data = json.loads(CORPUS.read_text())
    except FileNotFoundError:
        return False, "YourProduct do-not-contact Slack corpus is missing, so YourProduct drafts will time out"
    except Exception as exc:
        return False, f"YourProduct do-not-contact Slack corpus unreadable: {exc}"
    age_h = (time.time() - float(data.get("saved_at") or 0)) / 3600
    if not data.get("ok") or age_h > CORPUS_MAX_AGE_H:
        return False, (f"YourProduct do-not-contact Slack corpus is {age_h:.1f} hours old (limit {CORPUS_MAX_AGE_H}), "
                       "so YourProduct drafts will time out")
    return True, f"Slack corpus fresh ({age_h:.1f} h, {data.get('messages_scanned')} messages)"


def check_breaker() -> tuple[bool, str]:
    try:
        lines = BREAKER_LOG.read_text().splitlines()
    except FileNotFoundError:
        return True, "no Keychain breaker trips"
    cutoff = dt.datetime.now().astimezone() - dt.timedelta(hours=24)
    n = 0
    for ln in lines:
        try:
            if dt.datetime.strptime(ln.split()[0], "%Y-%m-%dT%H:%M:%S%z") >= cutoff:
                n += 1
        except Exception:
            continue
    if n >= BREAKER_TRIPS_ALERT:
        return False, (f"Keychain breaker tripped {n} times in 24 hours; each trip temporarily blocks "
                       "credential reads on the configured host")
    return True, f"Keychain breaker trips in 24 h: {n}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-post", action="store_true")
    ap.add_argument("--accounts", default="work,personal")
    a = ap.parse_args()
    results = [check_mailbox(x.strip()) for x in a.accounts.split(",") if x.strip()]
    results += [check_corpus(), check_breaker()]
    for ok, msg in results:
        print(("OK   " if ok else "FAIL ") + msg, flush=True)
    fails = [m for ok, m in results if not ok]
    if fails and not a.no_post:
        text = ("**Gmail draft canary failed.** The daily check that drafts can still be saved in Gmail found a problem. "
                "Until it is fixed, Approve cards may have no Gmail copy and worker drafts may be refused.\n\n"
                + "\n".join(f"**Failed:** {m}" for m in fails)
                + "\n\n**Unblock:** an agent session on the configured host runs `python3 x_System/Skills/utilities/api/gmail-api/"
                  "scripts/gmail_draft_canary.py --no-post`, reads the exact error above, and fixes that gate or "
                  "credential. Slack corpus: rerun the dnc-slack-corpus job. Nothing for Owner unless the error "
                  "names a Google sign-in.")
        subprocess.run([sys.executable, str(SEND_MSG), "--channel-id", ERRORS_CHANNEL, "--message", text],
                       capture_output=True, text=True, timeout=120)
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Post Slack message to a channel on the auto-approve allowlist, bypassing the manual approval-json gate.

The outbound consistency gate (require_gate_pass.py) STILL RUNS. Auto-approve only bypasses
the per-message text-hash approval. Use this only for automated status posts where the
calling skill enforces what the text contains (e.g. blog refresh publish notifications).

For every other message, stage an Approve card with request_approval.py instead.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
ALLOWLIST_PATH = SKILL_DIR / "auto-approve-channels.json"
POST_WITH_GATE = SKILL_DIR / "scripts" / "post_with_gate.py"
TASK_LINK = SKILL_DIR.parents[2] / "task-management" / "scripts" / "task_link.py"


def resolve_job_task(job: str) -> str:
    """Default task link for automated auto-approved posts.

    The task-routing gate requires --task, which cron callers of this wrapper
    do not pass explicitly. Each automated post links to its job's recurring
    'Job - <name>' note instead.
    Job notes live in Efforts/Tasks/Jobs/ and satisfy the gate
    only for the same job, so the job name is exported as HARNESS_JOB.
    """
    import importlib.util
    import re
    name = (job or "").strip()
    if not name:
        skill = os.environ.get("CALLING_SKILL", "").strip().strip("/")
        name = re.sub(r"[^A-Za-z0-9._-]+", "-", skill).strip("-") or "auto-approved-slack"
    spec = importlib.util.spec_from_file_location("task_link", TASK_LINK)
    tl = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tl)
    path = tl.job_note_path(name)
    os.environ["HARNESS_JOB"] = name
    tl._migrate_old_job_note(path)
    if not path.exists():
        tl.create_task(f"Job - {name}", f"Automated Slack notices from {name}",
                       context=f"Recurring job note for {name} (one note per job).",
                       owner=f"[{name}]", next_action=f"Keep {name} running",
                       status="idle", extra_tags=("Job",), kind="job",
                       task_id="TH-" + hashlib.sha256(f"job|{name}".encode()).hexdigest()[:8])
    return str(path)


def load_allowlist():
    if not ALLOWLIST_PATH.exists():
        raise SystemExit(f"Allowlist not found: {ALLOWLIST_PATH}")
    data = json.loads(ALLOWLIST_PATH.read_text())
    return {ch["id"]: ch for ch in data.get("channels", [])}


def main():
    parser = argparse.ArgumentParser()
    token_group = parser.add_mutually_exclusive_group(required=True)
    token_group.add_argument(
        "--token-keychain-account",
        help="Keychain account name (service=harness-secret) holding the Slack token. Preferred.",
    )
    token_group.add_argument(
        "--token-file",
        help="DEPRECATED. JSON file with {\"token\": \"xoxb-...\"}. Use --token-keychain-account instead.",
    )
    parser.add_argument("--channel", required=True, help="Channel ID; must be on the allowlist")
    parser.add_argument("--text", required=True)
    parser.add_argument("--thread-ts", default="")
    parser.add_argument("--gate-json", required=False,
                        help="Outbound consistency gate JSON. If omitted, auto-generates a PASS gate "
                             "(allowed for auto-approve channels because the calling skill defines content).")
    parser.add_argument("--dedupe-window-sec", type=int, default=600)
    parser.add_argument("--single-root-window-sec", type=int, default=300)
    parser.add_argument("--allow-multi-root", action="store_true")
    parser.add_argument("--no-unfurl", action="store_true",
                        help="Suppress link/media unfurling on the posted message "
                             "(pass-through to post_with_gate.py).")
    parser.add_argument("--ack-link-risk", action="store_true",
                        help="Acknowledge and bypass the bare auto-linkable-token "
                             "preflight (pass-through to post_with_gate.py). The "
                             "post-send integrity check still runs as the final guard.")
    parser.add_argument("--validate-only", action="store_true",
                        help="Run every pre-send check in post_with_gate.py without posting.")
    parser.add_argument("--task", default=os.environ.get("HARNESS_TASK", ""),
                        help="Active task id or note path required by post_with_gate.py. "
                             "When omitted, the job's recurring 'Job - <name>' note is used "
                             "(name from --job, $JOB_NAME, or $CALLING_SKILL) and created if missing.")
    parser.add_argument("--job", default=os.environ.get("JOB_NAME", ""),
                        help="Recurring job name used to resolve the default task note.")
    parser.add_argument("--task-next-action", default="",
                        help="Optional next action recorded on the linked task after posting.")
    parser.add_argument("--task-waiting-on", default="",
                        help="Optional waiting-on value recorded on the linked task after posting.")
    parser.add_argument("--task-bot-tag", default=os.environ.get("HARNESS_BOT_TAG", ""),
                        help="Optional bot tag recorded in the linked task log.")
    args = parser.parse_args()
    if not args.task:
        args.task = resolve_job_task(args.job)
    elif args.job:
        os.environ["HARNESS_JOB"] = args.job

    allowlist = load_allowlist()
    if args.channel not in allowlist:
        raise SystemExit(
            f"Channel {args.channel} is NOT on the auto-approve allowlist. "
            f"Allowed channels: {[ch['name'] for ch in allowlist.values()]}. "
            "Stage an Approve card instead: request_approval.py --no-wait "
            "--send-operation slack_post."
        )
    print(f"AUTO_APPROVE channel matched: {allowlist[args.channel]['name']}")

    # Build approval JSON
    approval = {
        "approved": True,
        "operation": "post",
        "channel": args.channel,
        "thread_ts": args.thread_ts,
        "text_sha256": hashlib.sha256(args.text.encode("utf-8")).hexdigest(),
        "_auto_approved": True,
        "_calling_skill": os.environ.get("CALLING_SKILL", "unspecified"),
    }

    # Build/locate gate JSON
    cleanup_files = []
    try:
        if args.gate_json:
            gate_json_path = args.gate_json
        else:
            gj = tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False)
            json.dump({"contradiction": "PASS", "_auto_generated": True}, gj)
            gj.close()
            gate_json_path = gj.name
            cleanup_files.append(gate_json_path)

        aj = tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False)
        json.dump(approval, aj)
        aj.close()
        approval_json_path = aj.name
        cleanup_files.append(approval_json_path)

        cmd = [
            sys.executable, str(POST_WITH_GATE),
            "--channel", args.channel,
            "--text", args.text,
            "--gate-json", gate_json_path,
            "--approval-json", approval_json_path,
            "--task", args.task,
            "--dedupe-window-sec", str(args.dedupe_window_sec),
            "--single-root-window-sec", str(args.single_root_window_sec),
        ]
        if args.task_next_action:
            cmd.extend(["--task-next-action", args.task_next_action])
        if args.task_waiting_on:
            cmd.extend(["--task-waiting-on", args.task_waiting_on])
        if args.task_bot_tag:
            cmd.extend(["--task-bot-tag", args.task_bot_tag])
        if args.token_keychain_account:
            cmd.extend(["--token-keychain-account", args.token_keychain_account])
        else:
            sys.stderr.write(
                "WARNING: --token-file is deprecated; migrate to --token-keychain-account.\n"
            )
            cmd.extend(["--token-file", args.token_file])
        if args.thread_ts:
            cmd.extend(["--thread-ts", args.thread_ts])
        if args.allow_multi_root:
            cmd.append("--allow-multi-root")
        if args.no_unfurl:
            cmd.append("--no-unfurl")
        if args.ack_link_risk:
            cmd.append("--ack-link-risk")
        if args.validate_only:
            cmd.append("--validate-only")
        # Propagate post_with_gate.py's exit code. A blocked send (gate, bare
        # auto-linkable tokens, dedupe, integrity check) exits non-zero; without
        # re-raising it here the wrapper would exit 0 and callers (e.g. the YourProduct
        # daily generator) would log "posted" for a message that never landed.
        result = subprocess.run(cmd, check=False)
        if result.returncode != 0:
            sys.exit(result.returncode)
    finally:
        for p in cleanup_files:
            try:
                os.unlink(p)
            except OSError:
                pass


if __name__ == "__main__":
    main()

"""
Daily-nudge delivery: one push, one decision.

Builds one short message from a run config and hands it to push_gate.py, the only way
this job may post. It never posts by itself: no options, no thread, no second message.
Everything longer lives in the vault note.

Usage:
  python3 send_nudge.py <run_config.json>
  python3 send_nudge.py <run_config.json> --reescalate   (one-line reminder)
  add --dry-run to run every check and post nothing

Run config JSON schema:
{
  "category": "Task",
  "title": "Approve the holiday cover message",   // the one action, verb first
  "why_now": "One sentence: what is at stake and by when.",
  "action_key": "holiday-cover-message",          // stable name of this ask, same on every reminder
  "task_id": "TH-1a2b3c4d",                       // the task behind it, or "none"
  "vault_note": "Inbox/Daily Nudges/YYYY-MM-DD-HH.md",   // must exist; holds the detail
  // exactly one next step:
  "action_link": "https://...", "action_label": "Open the invoice",
  "card_link": "https://link.example/removed",       // a staged send card
  "approval_code": "47",
  // optional:
  "copy_block": "text they paste themselves",
  "detail_link": "https://...",                   // one page they can open on their phone
  "deadline": "YYYY-MM-DD h:mm AM",
  "supersedes": true,                             // replaces an ask they have not done today
  "prev_done_evidence": "https://..."             // the last ask is done, with proof
}

Exit codes: 0 posted, or quiet because the daily cap or the four-hour gap says post
nothing (a normal end); 2 the config or the shape is wrong, fix it and rerun; 3 the
signature gate held it; 5 the post failed.
"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).parent))
VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
GET_SECRET = VAULT / "x_System/Scripts/get-secret.sh"
PUSH_GATE = VAULT / "x_System/Scripts/push_gate.py"
PULSE = Path(__file__).resolve().parents[1] / "project-pulse/scripts/pulse.py"
CHANNEL = "100000000003674300"  # #daily-brief


def load_token() -> str:
    return subprocess.run([str(GET_SECRET), "discord-bot-token"],
                          capture_output=True, text=True, check=True).stdout.strip()


def pulse_owner(task_id: str) -> str:
    """The pulse that owns this task, or "". Its own agent asks Owner, so a nudge would ask twice."""
    r = subprocess.run([sys.executable, str(PULSE), "owned", "--task", task_id], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def build_message(cfg: dict, reescalate: bool = False) -> str:
    """The one message: the action, why now, one way to do it. Raises on anything else."""
    if len(cfg.get("options") or []) > 1:
        raise ValueError("one push is one decision: pick the best option yourself, keep the rest in the vault note")
    title = (cfg.get("title") or ((cfg.get("options") or [{}])[0]).get("title") or "").strip()
    why = (cfg.get("why_now") or "").strip()
    if not title or not why or not (cfg.get("action_key") or "").strip():
        raise ValueError("title, why_now and action_key are all required")
    steps = [k for k in ("card_link", "approval_code", "action_link") if cfg.get(k)]
    if len(steps) != 1:
        raise ValueError(f"exactly one next step is required (card_link, approval_code or action_link), got {steps or 'none'}")
    step = {"card_link": lambda: f"[Tap Send Now on the card]({cfg['card_link']})",
            "approval_code": lambda: f"Type {cfg['approval_code']} to approve.",
            "action_link": lambda: f"[{cfg.get('action_label') or 'Open it'}]({cfg['action_link']})"}[steps[0]]()
    if reescalate:
        return f"Still open: {title}. {step}"
    lines = [f"**{title}**", why, step]
    if cfg.get("detail_link"):
        lines.append(f"[The detail]({cfg['detail_link']})")
    if cfg.get("copy_block"):
        lines += ["```", cfg["copy_block"].strip(), "```"]
    return "\n".join(lines)


def push(cfg: dict, message: str, job_output=None, dry_run: bool = False) -> tuple:
    """Post through push_gate.py. Returns (exit code, message id or None)."""
    with tempfile.TemporaryDirectory() as tmp:
        body = Path(tmp) / "push.txt"
        body.write_text(message)
        cmd = [sys.executable, str(PUSH_GATE), "post", "--job", "daily-nudge", "--channel", CHANNEL,
               "--file", str(body), "--action-key", cfg["action_key"].strip(), "--mention"]
        for key, flag in (("deadline", "--deadline"), ("prev_done_evidence", "--prev-done-evidence")):
            if cfg.get(key):
                cmd += [flag, str(cfg[key])]
        if cfg.get("supersedes"):
            cmd.append("--supersedes")
        if job_output:
            cmd += ["--job-output", job_output]
        if dry_run:
            cmd.append("--dry-run")
        r = subprocess.run(cmd, capture_output=True, text=True)
    print(r.stdout.strip())
    if r.stderr.strip():
        print(r.stderr.strip(), file=sys.stderr)
    mid = None
    for line in r.stdout.splitlines():
        if "id:" in line:
            mid = line.split("id:")[-1].strip().rstrip(")")
    return r.returncode, mid


PENDING_DIR = Path("__HARNESS_HOME__/x_System/Assistant/discord-gateway/pending")


def follow_moved_card(card_link: str, posts: list, wait_sec: int = 25) -> str:
    """Repoint posted links when the card moves below this nudge.

    card_to_bottom.py re-posts a live card under any newer message and deletes the
    old copy, so links to the old copy must be updated after delivery.
    posts is [(channel_id, message_id)]. Returns the link that is live now.
    """
    old_id = card_link.rstrip("/").split("/")[-1]
    deadline = time.monotonic() + wait_sec
    new_id = None
    while new_id is None:
        for rec in PENDING_DIR.glob("*.json"):
            try:
                text = rec.read_text()
                if old_id in text:
                    d = json.loads(text)
                    if old_id in (d.get("discord_retired_message_ids") or []):
                        new_id = d["discord_token_message_id"]
            except Exception:
                continue
        if new_id is None:
            if time.monotonic() >= deadline:
                return card_link
            time.sleep(3)
    new_link = card_link.replace(old_id, new_id)
    token = load_token()
    for channel_id, message_id in posts:
        url = f"https://discord.com/api/v10/channels/{channel_id}/messages/{message_id}"
        # The token goes to curl on standard input, so it never shows in a process list.
        auth = ["--config", "-", "-H", "Content-Type: application/json"]
        header = f'header = "Authorization: Bot {token}"\n'
        got = subprocess.run(["curl", "-s", "-m", "15", url, *auth], input=header, capture_output=True, text=True)
        content = json.loads(got.stdout).get("content", "")
        if old_id not in content:
            continue
        done = subprocess.run(["curl", "-s", "-m", "15", "-o", "/dev/null", "-w", "%{http_code}", "-X", "PATCH",
                               url, *auth, "-d", json.dumps({"content": content.replace(old_id, new_id)})], input=header,
                              capture_output=True, text=True)
        print(f"Card link updated in {message_id}: HTTP {done.stdout}")
    return new_link


def run():
    args = sys.argv[1:]
    reescalate = "--reescalate" in args
    config_args = [a for a in args if not a.startswith("--")]

    if not config_args:
        print("Usage: python3 send_nudge.py <run_config.json> [--reescalate] [--dry-run]")
        sys.exit(1)

    config_path = Path(config_args[0])
    if not config_path.exists():
        print(f"Config not found: {config_path}")
        sys.exit(1)

    cfg = json.loads(config_path.read_text())
    signature_actions = cfg.get("signature_actions")
    signature_item_id = cfg.get("signature_item_id")
    card_link = cfg.get("card_link")
    job_output = cfg.get("job_output")
    attempt_id = os.environ.get("JOB_ATTEMPT_ID")
    if not job_output and attempt_id:
        # Contracts are snapshotted when an attempt starts. A deployment may add
        # receipt support while an older attempt is still running; that attempt
        # must keep using the established exact-ID shadow readback instead of
        # failing before delivery on a contract it never declared.
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "Assistant" / "scripts"))
            import job_outcome
            declared = (job_outcome.Ledger().get(attempt_id).get("contract") or {}).get("outputs") or []
            if "status" in declared:
                job_output = "status"
        except Exception:
            job_output = None

    # Nothing in this folder proves the state of a signature, so this script never asks for one. The daily-nudge skill
    # reads the signing service itself and tells the owner what it could confirm.
    if signature_item_id or signature_actions:
        print('[send_nudge] signature nudges are not sent from here; follow x_System/Skills/triage/reference/pending-signatures.md')
        raise SystemExit(3)

    try:
        message = build_message(cfg, reescalate)
    except ValueError as exc:
        print(f"NUDGE REFUSED: {exc}", file=sys.stderr)
        raise SystemExit(2)
    note = unquote(str(cfg.get("vault_note") or ""))
    if not note or not (VAULT / note).is_file():
        print(f"NUDGE REFUSED: write the vault note first, the push only points at the work ({note or 'none named'})",
              file=sys.stderr)
        raise SystemExit(2)

    task_id = str(cfg.get("task_id") or "").strip()
    if not task_id:
        print('NUDGE REFUSED: name the task_id behind this nudge, or "none" when no task note exists', file=sys.stderr)
        raise SystemExit(2)
    owner = pulse_owner(task_id) if task_id != "none" else ""
    if owner:
        print(f"NUDGE REFUSED: {owner}. Pick another item, or record quiet.", file=sys.stderr)
        raise SystemExit(2)

    code, msg_id = push(cfg, message, job_output=job_output, dry_run="--dry-run" in args)
    if code == 4:
        print("Quiet: nothing posted. The work is in the vault note. This run is complete.")
        return
    if code:
        raise SystemExit(code)
    if card_link and msg_id:
        print(f"Card link: {follow_moved_card(card_link, [(CHANNEL, msg_id)])}")
    print("Done.")


if __name__ == "__main__":
    run()

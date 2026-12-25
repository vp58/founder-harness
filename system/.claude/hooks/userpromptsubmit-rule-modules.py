#!/usr/bin/env python3
"""Entry point for the task rule module hook (UserPromptSubmit, SessionStart compact/clear,
SubagentStart). Usage: `userpromptsubmit-rule-modules.py <slot>`; the logic is in rule_modules.py.

Keep this file small and stable. It is the fail-closed layer: if rule_modules.py fails to import,
raises, or runs past WATCHDOG seconds, this script injects EVERY module file it can find, read
straight from disk with no index, so a broken index, a crash or a hang loads every rule instead of
none. When uncertain, load the rule.

  echo '{"prompt": "draft an email to Sam", "session_id": "t"}' | userpromptsubmit-rule-modules.py 0
  userpromptsubmit-rule-modules.py --select "draft an email to Sam"   # matched modules, no state
"""
import json
import os
import signal
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RULES = Path(os.environ.get("RULE_MODULES_DIR") or HERE.parents[1] / "x_System/Assistant/bootstrap/generated/rules")
SLOTS, CHUNK, WATCHDOG = 28, 9000, 6


def fallback(event, slot, reason):
    """Every module, straight from disk, sliced the same way."""
    try:
        files = sorted(RULES.glob("*.md"))
        text = ("RULES LOADED FOR THIS TASK (fail-safe: the rule module hook failed (" + reason[:200] + "), so EVERY "
                "vault rule module is loaded). They are as binding as CLAUDE.md.\n\n"
                + "\n\n".join(f.read_text(encoding="utf-8", errors="replace") for f in files))
        if not files:
            text = ("RULE MODULES UNREADABLE: the rule module hook failed and found no module files in " + str(RULES)
                    + ". Read x_System/Assistant/bootstrap/generated/claude-root.md (the full rule set) before acting.")
    except BaseException as e:  # noqa: BLE001
        text = ("RULE MODULES UNREADABLE (" + repr(e)[:200] + "). Read x_System/Assistant/bootstrap/generated/"
                "claude-root.md (the full rule set) before acting.")
    out, cur = [], ""
    for line in text.splitlines(keepends=True):
        while len(line) > CHUNK:
            if cur:
                out.append(cur); cur = ""
            out.append(line[:CHUNK]); line = line[CHUNK:]
        if len(cur) + len(line) > CHUNK:
            out.append(cur); cur = ""
        cur += line
    if cur.strip():
        out.append(cur)
    n = min(len(out), SLOTS)
    out = [f"[Rule modules part {k + 1} of {n} (fail-safe, all modules). If any part is missing, read every file in "
           f"x_System/Assistant/bootstrap/generated/rules/ before acting.]\n" + s for k, s in enumerate(out[:SLOTS])]
    emit(event, slot, out)


def emit(event, slot, sl):
    if slot < len(sl):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": sl[slot]}}))
    else:
        print("{}")


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--select":
        sys.path.insert(0, str(HERE))
        import rule_modules as rm
        print(", ".join(rm.select(" ".join(sys.argv[2:]), rm.load_index())) or "none")
        return 0
    try:
        slot = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    except ValueError:
        slot = 0
    raw = sys.stdin.read()
    event = "UserPromptSubmit"
    try:
        ev = json.loads(raw).get("hook_event_name")
        if ev in ("UserPromptSubmit", "SessionStart", "SubagentStart"):
            event = ev
    except BaseException:  # noqa: BLE001
        pass

    def on_alarm(signum, frame):
        raise TimeoutError(f"rule module hook ran past {WATCHDOG}s")

    try:
        signal.signal(signal.SIGALRM, on_alarm)
        signal.alarm(WATCHDOG)
        sys.path.insert(0, str(HERE))
        import rule_modules as rm
        event, sl = rm.run(raw)
        signal.alarm(0)
    except BaseException as e:  # noqa: BLE001  (import error, crash, bad index, watchdog)
        signal.alarm(0)
        fallback(event, slot, f"{type(e).__name__}: {e}")
        return 0
    emit(event, slot, sl)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

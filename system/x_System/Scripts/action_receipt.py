"""Record tool boundaries for one managed run, without saving arguments or results."""
import hashlib
import json
import os
from pathlib import Path
import sys


def main():
    folder = os.getenv("HARNESS_RECEIPTS")
    if not folder:
        return 0
    event = json.load(sys.stdin)
    tool = event["tool_name"]
    if tool in ("Read", "Glob", "Grep", "WebSearch", "WebFetch"):
        return 0
    args = event["tool_input"]
    if os.getenv("HARNESS_FINISH_ONLY") and event["hook_event_name"] == "PreToolUse":
        # Only allow a new document, never a second edit or a different command
        # with the same effect. All ordinary project hooks still run as well.
        if tool == "Write" and isinstance(args, dict) and args.get("file_path"):
            root = Path(os.environ["HARNESS_HOME"]).resolve()
            target = (root / args["file_path"]).resolve()
            if (root not in target.parents or target.exists() or target.suffix.lower() not in (".md", ".txt")
                    or any(part.startswith(".") for part in target.relative_to(root).parts)):
                return 2
            for record in Path(folder).glob("*.done"):
                old = json.loads(record.with_suffix("").read_text())
                if old.get("path") and (root / old["path"]).resolve() == target:
                    return 2
        else:
            print("Review existing results and report remaining actions to the owner.", file=sys.stderr)
            return 2
    # Match shell operations across the two adapters, ignoring cosmetic descriptions.
    if tool in ("Bash", "shell", "exec_command") and isinstance(args, dict):
        args = args.get("command") or args.get("cmd") or args
        tool = "shell"
    key = hashlib.sha256(json.dumps([tool, args], sort_keys=True).encode()).hexdigest()
    path = Path(folder) / key
    if event["hook_event_name"] == "PreToolUse":
        try:
            with path.open("x") as f:
                json.dump({"tool": tool, "attempt": os.environ["HARNESS_ATTEMPT"],
                           "path": args.get("file_path") if isinstance(args, dict) else None}, f)
                f.flush()
                os.fsync(f.fileno())
        except FileExistsError:
            print("Already attempted in this run. Check the result and continue without repeating it.", file=sys.stderr)
            return 2
    elif event["hook_event_name"] == "PostToolUse":
        if json.loads(path.read_text())["attempt"] != os.environ["HARNESS_ATTEMPT"]:
            return 2
        path.with_suffix(".done").touch(exist_ok=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())

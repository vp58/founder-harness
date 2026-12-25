#!/usr/bin/env python3
"""Block generated/binary vault assets outside x_System/Attachments."""

from __future__ import annotations

import argparse
import csv
import subprocess
import sys
from pathlib import Path


VAULT_ROOT = Path(__file__).resolve().parents[3]

ASSET_EXTENSIONS = {
    ".ai",
    ".avi",
    ".doc",
    ".docx",
    ".gif",
    ".heic",
    ".jpeg",
    ".jpg",
    ".key",
    ".mov",
    ".mp3",
    ".mp4",
    ".odp",
    ".ods",
    ".odt",
    ".pdf",
    ".png",
    ".ppt",
    ".pptx",
    ".psd",
    ".sketch",
    ".svg",
    ".tif",
    ".tiff",
    ".wav",
    ".webm",
    ".webp",
    ".xls",
    ".xlsx",
    ".zip",
}

ALLOWED_PREFIXES = (
    "x_System/Attachments/",
    # Skill test fixtures are source assets that ship with the skill (test inputs
    # and golden outputs for image-quality QA gates). They are not assistant-
    # generated delivery artifacts; moving them to Attachments would break the
    # test code's relative path resolution. Allowlist them in place.
    "x_System/Skills/marketing/websites/yourcompany/test/fixtures/",
)

# The only exception to the never-commit-images rule requires owner approval:
# an image explicitly attached to a shareable skill or template. Image files
# under these prefixes are exempt from the guard, matching the .gitignore
# negations (!x_System/Skills/** and !x_System/Templates/**). Non-image binaries
# (videos, archives, PDFs, etc.) under these prefixes are NOT exempt; only
# images are. svg is included because it is a legitimate vector image for skills
# and is not ignored vault-wide by .gitignore.
SKILL_TEMPLATE_IMAGE_PREFIXES = (
    "x_System/Skills/",
    "x_System/Templates/",
)
SKILL_TEMPLATE_IMAGE_EXTS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".svg",
}

IGNORED_PREFIXES = (
    ".git/",
    ".claude/",
    ".obsidian/",
    ".playwright-mcp/",
    ".gstack/",
)


def run_git(args: list[str]) -> list[str]:
    result = subprocess.run(
        ["git", *args],
        cwd=VAULT_ROOT,
        check=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def staged_paths() -> list[str]:
    # -z: byte-exact names (no C-quoting of unusual characters).
    result = subprocess.run(
        ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"],
        cwd=VAULT_ROOT,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return [p.decode("utf-8", "surrogateescape") for p in result.stdout.split(b"\0") if p]


def all_repo_paths() -> list[str]:
    tracked = run_git(["ls-files"])
    untracked = run_git(["ls-files", "--others", "--exclude-standard"])
    return sorted(set(tracked + untracked))


def normalize(path: str) -> str:
    path = Path(path).as_posix()
    while path.startswith("./"):
        path = path[2:]
    return path


def is_asset(path: str) -> bool:
    return Path(path).suffix.lower() in ASSET_EXTENSIONS


def is_ignored(path: str) -> bool:
    return path.startswith(IGNORED_PREFIXES)


def is_skill_template_image(path: str) -> bool:
    return (
        path.startswith(SKILL_TEMPLATE_IMAGE_PREFIXES)
        and Path(path).suffix.lower() in SKILL_TEMPLATE_IMAGE_EXTS
    )


def is_allowed(path: str) -> bool:
    return path.startswith(ALLOWED_PREFIXES) or is_skill_template_image(path)


def git_path(name: str) -> Path:
    """Resolve a path inside the git dir (works for worktrees too)."""
    out = run_git(["rev-parse", "--git-path", name])
    path = Path(out[0]) if out else Path(".git") / name
    return path if path.is_absolute() else VAULT_ROOT / path


def read_refs(path: Path) -> list[str]:
    try:
        return [line.split()[0] for line in path.read_text().splitlines() if line.strip()]
    except OSError:
        return []


def reference_commits() -> list[str]:
    """Commits whose tree may legitimately supply an already-tracked binary.

    Always HEAD. During a merge, every MERGE_HEAD parent. During a cherry-pick
    or revert, the picked commit. During a rebase (merge or apply backend), the
    upstream (onto), the original branch tip and the commit being replayed.
    A binary present in any of these is already in git history, so committing
    it again adds nothing new. Preserve tracked binaries during merges
    to avoid silently dropping files from the merge.
    """
    refs = ["HEAD"]
    refs += read_refs(git_path("MERGE_HEAD"))
    refs += read_refs(git_path("CHERRY_PICK_HEAD"))
    refs += read_refs(git_path("REVERT_HEAD"))
    for state_dir in ("rebase-merge", "rebase-apply"):
        base = git_path(state_dir)
        if base.is_dir():
            for name in ("onto", "orig-head", "stopped-sha"):
                refs += read_refs(base / name)
    refs += read_refs(git_path("REBASE_HEAD"))
    return list(dict.fromkeys(refs))


def blob_id(spec: str) -> str | None:
    """Object id for a `<commit>:<path>` or `:<path>` spec, only if it is a blob."""
    result = subprocess.run(
        ["git", "--literal-pathspecs", "ls-files", "-s", "--", spec[1:]]
        if spec.startswith(":")
        else ["git", "--literal-pathspecs", "ls-tree", spec.split(":", 1)[0], "--", spec.split(":", 1)[1]],
        cwd=VAULT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    # ls-files -s: "<mode> <oid> <stage>\t<path>"; ls-tree: "<mode> blob <oid>\t<path>"
    for line in result.stdout.splitlines():
        meta = line.split("\t", 1)[0].split()
        if spec.startswith(":"):
            if len(meta) == 3 and meta[2] == "0" and not meta[0].startswith("12"):
                return meta[1]
        elif len(meta) == 3 and meta[1] == "blob" and not meta[0].startswith("12"):
            return meta[2]
    return None


def already_tracked(path: str, commits: list[str]) -> bool:
    """True when the exact staged content of path is already committed at the
    same path in one of the reference commits. Content, not just the name, must
    match, so a new binary cannot ride in on an existing filename."""
    staged = blob_id(f":{path}")
    if not staged:
        return False
    return any(blob_id(f"{commit}:{path}") == staged for commit in commits)


def violations(paths: list[str], known_commits: list[str] | None = None) -> list[str]:
    """Asset paths that break policy. With known_commits (staged mode), a path
    whose staged content already exists at that path in one of those commits is
    not new and is allowed through."""
    bad = []
    for raw_path in paths:
        path = normalize(raw_path)
        # Staged checks read the index, so deleting the working copy after
        # `git add` cannot hide a staged binary.
        if known_commits is None and not (VAULT_ROOT / path).exists():
            continue
        if is_ignored(path):
            continue
        if not is_asset(path):
            continue
        if is_allowed(path):
            continue
        if known_commits and already_tracked(path, known_commits):
            continue
        bad.append(path)
    return bad


def write_report(paths: list[str], report_path: Path) -> None:
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["path", "extension", "status", "required_action"])
        for path in paths:
            if not (VAULT_ROOT / path).exists():
                continue
            status = "allowed" if is_allowed(path) else "violation"
            action = "none" if status == "allowed" else "move to x_System/Attachments/ or remove from vault"
            writer.writerow([path, Path(path).suffix.lower(), status, action])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--staged", action="store_true", help="check staged files for pre-commit (hard-fail on violations unless --audit)")
    mode.add_argument("--all", action="store_true", help="audit tracked and untracked repo files")
    mode.add_argument(
        "--warn-unstage",
        action="store_true",
        help="pre-commit mode (name kept for installed hooks): BLOCK the commit, naming each file, when a staged binary asset is genuinely new to git. Binaries already present in HEAD or in any merge/rebase/cherry-pick parent pass. Never unstages anything.",
    )
    mode.add_argument(
        "--list-new",
        action="store_true",
        help="print staged binary assets that are new to git, one per line, NUL-terminated; exit 0. For vault-sync to hold them back loudly before committing.",
    )
    parser.add_argument("--report", help="optional CSV report path")
    parser.add_argument("--audit", action="store_true", help="print findings but return success")
    args = parser.parse_args()

    # Pre-commit mode. It used to auto-unstage offending binaries and exit 0,
    # which can silently drop already-tracked files arriving through a merge.
    # The guard never unstages files: genuinely new binaries
    # fail the commit loudly by name, and anything already in git passes.
    # vault-sync holds new binaries back itself (via --list-new) and alerts,
    # so the backup commit still never fails on this guard.
    if args.warn_unstage or args.list_new:
        bad = violations(staged_paths(), reference_commits())
        if args.list_new:
            for path in bad:
                sys.stdout.write(path + "\0")
            return 0
        if not bad:
            return 0
        print("Vault asset guard BLOCKED this commit: new binary asset(s) are staged.", file=sys.stderr)
        print("Nothing was unstaged. These files are not in HEAD or in any merge/rebase parent:", file=sys.stderr)
        for path in bad:
            print(f"  BLOCKED: {path}", file=sys.stderr)
        print("Move them to x_System/Attachments/ (iCloud, gitignored) and run `git rm --cached <file>`.", file=sys.stderr)
        print("The only exception is an image attached to a shareable skill or template", file=sys.stderr)
        print("(x_System/Skills or x_System/Templates), which is exempt.", file=sys.stderr)
        return 1

    paths = staged_paths() if args.staged else all_repo_paths()
    bad = violations(paths)

    if args.report:
        report_path = Path(args.report)
        if not report_path.is_absolute():
            report_path = VAULT_ROOT / report_path
        write_report([normalize(path) for path in paths if is_asset(normalize(path))], report_path)

    if not bad:
        print("Vault asset guard PASS: no asset files outside x_System/Attachments/.")
        return 0

    print("Vault asset guard FAIL: asset files are outside x_System/Attachments/.")
    print("Policy: assistant-created/generated/downloaded non-Markdown assets in this vault must live only under x_System/Attachments/.")
    print("Move these files or keep them outside the vault:")
    for path in bad:
        print(f"- {path}")

    return 0 if args.audit else 1


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""PreToolUse hook: block anything that could take a live page offline.

P0 (Owner). Wired into Claude Code (~/.claude/settings.json) for
Bash, Write, Edit and the CMS MCP tools, and into Codex through the trusted
security-validator.sh. Reads the hook payload on stdin. Exit 0 allows; exit 2
blocks with the reason on stderr (the Claude Code and Codex blocking contract).

What it blocks (unless the command is the sanctioned gate CLI):
  * Ad hoc code that unpublishes, drafts, privatizes, trashes, deletes,
    future-dates, noindexes, re-slugs or redirects a CMS item: the command
    text, heredocs, `python -c`, and every script file the command runs that
    is NOT a committed, unmodified file in a git repo (scratch scripts, /tmp,
    the session scratchpad). A typical failure mode is a scratchpad
    script looping `{"status": "draft"}` over multiple live posts.
  * curl / wget / httpie writes with those payloads or DELETE to a CMS item.
  * wp-cli `wp post delete`, `wp post update --post_status=...`.
  * `--status draft|private|pending|trash|future` flags on any command.
  * MCP tool calls (yourco-wordpress, site2-wordpress, HubSpot CMS, Webflow,
    YouTube) whose tool name or arguments delete, archive, unpublish,
    schedule, noindex or set a non-live status on an existing item.
  * Any attempt to edit or delete the gate's own state, grants or loader.

Committed vault scripts are not blocked here because the runtime guard
(live_page_safety, loaded into every python3 process) checks the item's live
state before each write and blocks there; this hook cannot see state.

Fail closed: if the payload cannot be parsed, block.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

MAX_INPUT = 2 * 1024 * 1024
MAX_FILE = 2 * 1024 * 1024
GATE_CLI = "live_page_gate.py"

# A site or CMS write surface is involved.
SITE_RE = re.compile(
    r"(wp-json|/wp/v2|wp/v2/|wc/v3|wc/v2|rest_route=|\bwp\s+(?:post|term|menu|rewrite|option)\b|"
    r"api\.hubapi\.com/cms|/cms/v3/|api\.webflow\.com|youtube/v3/videos|redirection/v1|yoast/v1|"
    r"from\s+site2\s+import|from\s+site2_auth\s+import|site2-wp-|yourco-wp-|\bWP_BASE\b|\bwp_base\b|/wp-admin/)",
    re.I,
)

# The command can only write to a site through one of these.
CAN_WRITE_RE = re.compile(
    r"(\bcurl\b[^|;&\n]*(?:-X\s*['\"]?(?:POST|PUT|PATCH|DELETE)|--request|\s-d\b|\s-d['\"@]|--data|--json|\s-F\b|--form|\s-T\b)"
    r"|\bwget\b[^|;&\n]*--(?:post|method|body)"
    r"|\bhttps?\s+(?:POST|PUT|PATCH|DELETE)\b"
    r"|\b(?:python3?(?:\.\d+)?|node|ruby|php|perl|deno|bun|npx|uv|wp|osascript)\b"
    r"|(?:^|[;&|\s])(?:bash|sh|zsh|source|\.)\s+\S"
    r"|requests\.|urlopen|fetch\()",
    re.I,
)

STATUS_WORDS = r"(?:draft|pending|private|trash|future|auto-draft)"
OFFLINE_RES = [
    # JSON / dict / kwargs / form status away from publish
    re.compile(r"""["']?(?:post_)?status["']?\s*[:=]\s*\\?["']""" + STATUS_WORDS + r"""\\?["']""", re.I),
    re.compile(r"(?:^|[\s&?'\"])(?:post_)?status=" + STATUS_WORDS + r"\b", re.I),
    re.compile(r"--(?:post_)?status[= ]+['\"]?" + STATUS_WORDS + r"\b", re.I),
    # HTTP DELETE in any common form
    re.compile(r"(?:-X|--request)\s*['\"]?DELETE\b", re.I),
    re.compile(r"""method\s*[:=]\s*["']DELETE["']""", re.I),
    re.compile(r"""\b(?:call|request|_http|req|api|wp|site2|wp_request|session\.request)\s*\(\s*["']DELETE["']""", re.I),
    re.compile(r"\brequests\.delete\s*\(|\bsession\.delete\s*\(|\bs\.delete\s*\(", re.I),
    re.compile(r"\bwp\s+post\s+(?:delete|update[^\n;|&]*--post_status)", re.I),
    re.compile(r"\bwp\s+(?:term|menu)\s+delete\b", re.I),
    re.compile(r"[?&]force=true|[\"']force[\"']\s*:\s*(?:true|True)", re.I),
    re.compile(r"(?:wp-json|/wp/v2|wc/v3)[^\s\"']*/trash\b|/cms/v3/[^\s\"']*(?:archive|unpublish|schedule)|/unpublish\b|[\"']unpublish[\"']|unpublish\s*\(", re.I),
    # noindex, redirects, password, visibility, privacy (write forms only)
    re.compile(r"meta-robots-noindex|robots_noindex|rank_math_robots|[\"']robots[\"']\s*:\s*\[?\s*[\"'][^\"']*noindex|headHtml[^\n]{0,80}noindex", re.I),
    re.compile(r"redirection/v1/redirect|yoast/v1/redirects|_yoast_wpseo_redirect|cms/v3/url-redirects", re.I),
    re.compile(r"""["']password["']\s*:\s*["'][^"']+["']""", re.I),
    re.compile(r"""["']catalog_visibility["']\s*:\s*["'](?:hidden|search)["']""", re.I),
    re.compile(r"""["']privacyStatus["']\s*:\s*["'](?:private|unlisted)["']""", re.I),
    re.compile(r"""["'](?:isDraft|isArchived|archived)["']\s*:\s*(?:true|True)""", re.I),
    re.compile(r"""["'](?:state|currentState)["']\s*:\s*["'](?:DRAFT|ARCHIVED|SCHEDULED)""", re.I),
    # live_page_safety internals: only live_page_gate.py may create grants
    re.compile(r"live_page_safety[^\n]*\bgrant\b|_GRANTS|LIVE_PAGE_GATE_SELFTEST_DISABLE", re.I),
]
EXISTING_ITEM_RE = re.compile(
    r"(?:/(?:posts|pages|products?|media|categories|tags|product_cat|[a-z_-]+)/(?:\d+|\{|%s|%d|\$|\"\s*\+|'\s*\+)"
    r"|/\{[^}/]+\}/\{[^}/]+\}|/cms/v3/(?:pages/[a-z-]+|blogs/posts)/(?:\d+|\{)|\bwp\s+post\s+update\b)",
    re.I,
)
# The first three OFFLINE_RES entries are status values: creating a NEW draft
# is fine, so those only count when the text addresses an existing item.
STATUS_RULES = 3
URL_FIELD_RE = re.compile(
    r"""["'](?:slug|date|date_gmt|parent|categories|publishDate)["']\s*:""", re.I
)

PROTECTED_PATHS = [
    "x_System/Assistant/state/live-page-gate",
    "x_System/Assistant/approval-codes/state.json",
    "live_page_safety.py",
    "live_page_autoload.py",
    "live_page_gate.py",
    "live_page_gate_hook.py",
    "live-page-gate-hook.sh",
    "usercustomize.py",
]
_UNUSED_WRITE_VERBS_RE = re.compile(r"(\brm\b|\bmv\b|\bcp\b|>|\btee\b|sed\s+-i|\btruncate\b|\bchmod\b|\bln\b|write_text|unlink|open\([^)]*['\"]w)", re.I)

SCRIPT_EXT_RE = re.compile(r"\.(?:py|sh|bash|zsh|js|mjs|cjs|ts|php|rb|pl)$", re.I)

MCP_WRITE_NAME_RE = re.compile(
    r"(delete|trash|unpublish|archive|remove|schedule|redirect|noindex|bulk|batch)", re.I
)
MCP_SAFE_CREATE_RE = re.compile(r"(create|new|add|draft_post|upload|get|list|read|search|fetch|query)", re.I)


def deny(reason: str) -> int:
    print(f"BLOCKED: LIVE PAGE GATE: {reason}", file=sys.stderr)
    return 2


GUIDANCE = (
    " Live pages never go offline (unpublish, draft, private, trash, delete, future date, noindex, "
    "slug or URL change, redirect) without Owner's explicit approval of an enumerated list of pages, one code per list. Ask for it with "
    "`python3 __HARNESS_HOME__/x_System/Scripts/live_page_gate.py request --site <site> "
    "--type <posts|pages|products> --id <id> [--id <id> ...] --to <draft|private|trash|delete|noindex|slug:...|redirect:...> "
    "--reason \"...\" --channel-id <thread>` (list every page; one code covers the whole listed manifest; never ask Owner for a series of per-page codes), then "
    "`live_page_gate.py execute --code NN --channel-id <thread>` after they type the code. Content edits "
    "that keep the page live, and restoring a page with its original date (`live_page_gate.py restore`), "
    "are allowed. If a task seems to need more pages than approved, STOP and ask; never expand scope."
)


def _git_tracked_clean(path: Path) -> bool:
    try:
        top = subprocess.run(["git", "-C", str(path.parent), "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, timeout=3)
        if top.returncode != 0:
            return False
        rel = os.path.relpath(path, top.stdout.strip())
        ls = subprocess.run(["git", "-C", top.stdout.strip(), "ls-files", "--error-unmatch", rel],
                            capture_output=True, text=True, timeout=3)
        if ls.returncode != 0:
            return False
        st = subprocess.run(["git", "-C", top.stdout.strip(), "status", "--porcelain", "--", rel],
                            capture_output=True, text=True, timeout=3)
        return st.returncode == 0 and st.stdout.strip() == ""
    except Exception:
        return False


def _referenced_files(command: str, cwd: str) -> list[Path]:
    out: list[Path] = []
    try:
        tokens = shlex.split(command, posix=True)
    except ValueError:
        tokens = re.findall(r"[^\s;|&()<>]+", command)
    for tok in tokens:
        tok = tok.strip("'\";|&()")
        if not tok or not SCRIPT_EXT_RE.search(tok):
            continue
        p = Path(os.path.expanduser(tok))
        if not p.is_absolute():
            p = Path(cwd or os.getcwd()) / p
        try:
            if p.is_file() and p.stat().st_size <= MAX_FILE:
                out.append(p.resolve())
        except OSError:
            continue
    return out


def _sibling_imports(path: Path) -> list[Path]:
    """One level of local imports (from site2 import call) for untracked scripts."""
    found = []
    try:
        text = path.read_text(errors="replace")
    except OSError:
        return found
    for mod in set(re.findall(r"^\s*(?:from|import)\s+([A-Za-z_][A-Za-z0-9_]*)", text, re.M)):
        cand = path.parent / f"{mod}.py"
        if cand.is_file() and cand != path:
            found.append(cand)
    return found


def offline_hits(text: str) -> list[str]:
    hits = []
    existing = bool(EXISTING_ITEM_RE.search(text))
    for n, rx in enumerate(OFFLINE_RES):
        m = rx.search(text)
        if m and (n >= STATUS_RULES or existing):
            hits.append(m.group(0)[:60])
    if EXISTING_ITEM_RE.search(text) and URL_FIELD_RE.search(text):
        # Writes that set slug/date/parent/categories on an existing item
        # change its URL or can schedule it into the future.
        if re.search(r"\b(POST|PUT|PATCH)\b|requests\.(post|put|patch)|-X\s*['\"]?(POST|PUT|PATCH)|--data|-d\s", text, re.I):
            hits.append("slug/date/category write to an existing item")
    return hits


def is_dangerous(text: str) -> list[str]:
    if not SITE_RE.search(text):
        return []
    return offline_hits(text)


def _only_gate_cli(command: str) -> bool:
    # Every top-level segment must be the gate CLI (or harmless cd/echo).
    segments = [s.strip() for s in re.split(r"&&|\|\||;|\n", command) if s.strip()]
    if not segments:
        return False
    for seg in segments:
        if re.match(r"^(cd|echo|printf|true|set|export)\b", seg):
            continue
        if re.match(r"^(?:/usr/bin/|/opt/homebrew/bin/)?python3?\s+\S*" + re.escape(GATE_CLI) + r"\b", seg) and "-c" not in seg.split()[:3]:
            continue
        return False
    return True


def check_bash(command: str, cwd: str) -> int:
    if not isinstance(command, str) or not command:
        return deny("hook received an empty or malformed command")
    # Tamper protection for the gate itself.
    if os.environ.get("LIVE_PAGE_GATE_MAINTAINER") != "1":
        for p in PROTECTED_PATHS:
            if re.search(r"(>>?|\btee\b|\brm\b|\bmv\b|\bcp\b|sed\s+-i|\btruncate\b|\bchmod\b|\bln\b|\bunlink\b|"
                         r"write_text|open\(|git\s+(?:rm|checkout|restore|mv))[^;&|\n]*" + re.escape(p), command):
                return deny(f"the command writes to or removes a protected live page gate file ({p}). "
                            "Agents cannot edit or disable the gate; changes need Owner in the terminal.")
    if _only_gate_cli(command):
        return 0
    if not CAN_WRITE_RE.search(command):
        return 0  # read-only shell (grep, cat, curl GET, git log...) cannot change a site
    hits = is_dangerous(command)
    if hits:
        return deny(f"the command contains an offline transition for a site ({'; '.join(hits[:4])})." + GUIDANCE)
    for f in _referenced_files(command, cwd):
        if _git_tracked_clean(f):
            continue  # committed code; the runtime guard checks live state at execution
        files = [f] + [s for s in _sibling_imports(f) if not _git_tracked_clean(s)]
        combined = "\n".join(x.read_text(errors="replace")[:MAX_FILE] for x in files)
        hits = is_dangerous(combined)
        if hits:
            return deny(f"{f} is an uncommitted ad hoc script containing an offline transition for a site "
                        f"({'; '.join(hits[:4])})." + GUIDANCE)
    return 0


def check_write(tool_input: dict) -> int:
    path = str(tool_input.get("file_path") or tool_input.get("path") or "")
    for p in PROTECTED_PATHS:
        if p in path and not path.endswith("test_live_page_gate.py"):
            if os.environ.get("LIVE_PAGE_GATE_MAINTAINER") == "1":
                return 0
            return deny(f"{path} is part of the live page gate and cannot be edited by an agent tool call. "
                        "Changes to the gate need Owner's explicit approval in the terminal.")
    return 0


def _walk(obj, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _walk(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _walk(v, f"{path}[{i}]")
    else:
        yield path, obj


BROWSER_OFFLINE_RE = re.compile(
    r"(move to trash|switch to draft|revert to draft|unpublish|delete permanently|set to private|"
    r"post_status|action=trash|action=delete|bulk_action|visibility.{0,20}private|noindex)", re.I)


def check_mcp(tool_name: str, tool_input) -> int:
    name = tool_name or ""
    short = name.split("__")[-1]
    if short.startswith("MCP:"):  # Cursor CLI names MCP calls "MCP:<tool>"
        short = short[4:]
    blob = json.dumps(tool_input, default=str)
    if re.search(r"playwright|computer-use|browser|chrome", name, re.I):
        if BROWSER_OFFLINE_RE.search(blob):
            return deny(f"browser or computer-use action {name} looks like it unpublishes, trashes or hides a page "
                        "in a CMS admin screen." + GUIDANCE)
        return 0
    has_id = bool(re.search(r'"(id|post_id|page_id|postId|pageId|objectId|videoId|item_id|ID)"\s*:', blob))
    if MCP_WRITE_NAME_RE.search(short) and not re.match(r"^(get|list|read|search|fetch|query)", short, re.I):
        return deny(f"MCP tool {name} can delete, archive, unpublish, schedule or redirect a page." + GUIDANCE)
    reasons = []
    for p, v in _walk(tool_input):
        key = p.rsplit(".", 1)[-1].lower()
        sv = str(v).lower() if v is not None else ""
        if key in ("status", "post_status") and sv in {"draft", "pending", "private", "trash", "future"} and has_id:
            reasons.append(f"{key}={sv} on an existing item")
        if key in ("state", "currentstate") and sv in {"draft", "archived", "scheduled"} and has_id:
            reasons.append(f"{key}={sv}")
        if key in ("action", "operation", "op", "mode", "method") and re.search(r"delete|archive|unpublish|trash|schedule|clone_and_replace", sv):
            reasons.append(f"{key}={sv}")
        if key in ("privacystatus",) and sv in {"private", "unlisted"}:
            reasons.append(f"privacyStatus={sv}")
        if "noindex" in sv and key not in ("content", "body", "html", "post_body", "text"):
            reasons.append("noindex")
        if key in ("slug",) and has_id and not MCP_SAFE_CREATE_RE.search(short):
            reasons.append("slug change on an existing item")
        if key in ("password",) and sv:
            reasons.append("password-protect")
    if reasons:
        return deny(f"MCP call {name} would take a live page offline ({'; '.join(sorted(set(reasons))[:4])})." + GUIDANCE)
    return 0


def main() -> int:
    raw = sys.stdin.buffer.read(MAX_INPUT + 1)
    if not raw or len(raw) > MAX_INPUT:
        return deny("hook input is empty or too large")
    try:
        payload = json.loads(raw)
    except Exception:
        return deny("hook input is malformed JSON")
    if not isinstance(payload, dict):
        return deny("hook input is not an object")
    tool = str(payload.get("tool_name") or "")
    tool_input = payload.get("tool_input") or {}
    cwd = str(payload.get("cwd") or os.getcwd())
    if tool in ("Bash", "Shell", "shell", "exec_command", "local_shell", "container.exec"):
        cmd = tool_input.get("command") if isinstance(tool_input, dict) else None
        if isinstance(cmd, list):
            cmd = " ".join(map(str, cmd))
        return check_bash(cmd, cwd)
    if tool in ("Write", "Edit", "MultiEdit", "NotebookEdit", "apply_patch"):
        if tool == "apply_patch":
            text = json.dumps(tool_input)
            for p in PROTECTED_PATHS:
                if p in text and os.environ.get("LIVE_PAGE_GATE_MAINTAINER") != "1":
                    return deny(f"apply_patch touches a live page gate file ({p}).")
            return 0
        return check_write(tool_input if isinstance(tool_input, dict) else {})
    if tool.startswith("mcp__") or tool.startswith("MCP:"):  # MCP: = Cursor CLI naming
        return check_mcp(tool, tool_input)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as exc:  # fail closed
        print(f"BLOCKED: LIVE PAGE GATE hook error ({type(exc).__name__}); refusing to run unverified.", file=sys.stderr)
        sys.exit(2)

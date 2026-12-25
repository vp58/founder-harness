#!/usr/bin/env python3
"""Validator called by product-inline-image-validator.sh.

Reads the bash command text from stdin (full Bash tool input JSON), extracts the
picture path being uploaded, and checks the record beside it with
image_truth.py. The upload scripts use the same file, so they agree.

Exit codes:
    0 = allow (not a picture upload we can read, or the record passes)
    2 = block (write reason to stderr)
"""
import json
import re
import sys
from pathlib import Path

RULE_DIR = Path(__file__).resolve().parents[2] / "x_System/Skills/marketing/websites/yourcompany/scripts"
sys.path.insert(0, str(RULE_DIR))

# Match path arguments passed to open() or to --image-path style flags.
# Tolerant of shell escapes: \" or \\\" inside python -c "..." strings.
PATH_PATTERNS = [
    re.compile(r"""open\(\\?["\']([^"\'\\]+\.png)\\?["\']"""),
    re.compile(r"--image-path[=\s]+\\?[\"\']?([^\"\'\\\s]+\.png)"),
    # Generic absolute /tmp/.../file.png path token anywhere in the command,
    # only used as a last-resort signal alongside the filename pattern below.
    re.compile(r"(/tmp/[\w./-]+\.png)"),
]

# Demand-page filename signal: filename starts with a known demand-page slug or with `dp_`/`dp-`.
DEMAND_PAGE_FILENAME_PATTERNS = [
    re.compile(r"best-ai-coding-agents-[a-z0-9_-]*\.png", re.IGNORECASE),
    re.compile(r"dp[_-][a-z0-9_-]+\.png", re.IGNORECASE),
    re.compile(r"[a-z0-9]+(?:-[a-z0-9]+){2,}-\d{2}-[a-z0-9-]+(?:-v\d+)?\.png", re.IGNORECASE),
    # Add new demand-page slug prefixes here as they ship.
]

EXEMPT_FILENAME_PATTERNS = [
    re.compile(r"blog_hero_final_[a-z0-9_.-]+\.png", re.IGNORECASE),  # blog hero pipeline
    re.compile(r"quote-card[a-z0-9_.-]*\.png", re.IGNORECASE),         # blog quote cards
]


def filename_is_demand_page(name: str) -> bool:
    base = name.split("/")[-1]
    if any(p.search(base) for p in EXEMPT_FILENAME_PATTERNS):
        return False
    return any(p.search(base) for p in DEMAND_PAGE_FILENAME_PATTERNS)



def extract_paths(cmd: str) -> list[str]:
    paths = []
    for pat in PATH_PATTERNS:
        paths.extend(pat.findall(cmd))
    return paths


def extract_target_filename(cmd: str) -> str:
    # Tolerate shell-escaped quotes: filename=\"x.png\" inside python -c "...".
    for pat in (
        re.compile(r'filename=\\?"([^"\\]+)\\?"'),
        re.compile(r"filename=\\?'([^'\\]+)\\?'"),
    ):
        m = pat.search(cmd)
        if m:
            return m.group(1)
    # As a last resort, scan for any demand-page-pattern filename anywhere in the
    # command text (catches heavily-escaped multi-line python -c invocations).
    for pat in DEMAND_PAGE_FILENAME_PATTERNS:
        m = pat.search(cmd)
        if m:
            return m.group(0)
    return ""


def problems_with(image: Path) -> list[str]:
    try:
        import image_truth
    except ImportError:
        return [f"the picture check is not installed at {RULE_DIR}"]
    return image_truth.check_file(image)


def main() -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return 0

    cmd = payload.get("tool_input", {}).get("command", "")
    if not cmd:
        return 0

    # Detect WP media POST. We match a broad family of forms so the agent
    # cannot route around the gate by URL-concatenation or by hiding the URL
    # inside a Python script file:
    #   1. Direct URL substring in the command: curl, python3 -c, etc.
    #   2. Tokens that strongly imply a media POST (wp/v2/media plus posting
    #      tokens).
    #   3. python3 <file.py> where the file's source contains wp/v2/media.
    URL_TOKENS = ("company.example/wp-json/wp/v2/media", "wp-json/wp/v2/media", "wp/v2/media")
    matched = any(tok in cmd for tok in URL_TOKENS)

    if not matched:
        # Inspect any python3 <script.py> invocation: read the script and
        # check its content. Skip the canonical wrapper.
        py_match = re.search(r"python3?\s+(\S+\.py)", cmd)
        if py_match:
            script_path = Path(py_match.group(1))
            if (
                script_path.exists()
                and "qa_and_upload_image.py" not in script_path.name
            ):
                try:
                    body = script_path.read_text(errors="ignore")
                except OSError:
                    body = ""
                if any(tok in body for tok in URL_TOKENS):
                    matched = True
                    sys.stderr.write(
                        "[product-inline-image-validator] BLOCKED: ad-hoc Python "
                        f"script {script_path} contains a WP media endpoint "
                        "and is not the canonical qa_and_upload_image.py wrapper. "
                        "Use scripts/qa_and_upload_image.py for all uploads.\n"
                    )
                    return 2

    if not matched:
        return 0

    # The upload script runs the same check itself.
    if re.search(r"python3?\s+\S*qa_and_upload_image\.py", cmd):
        return 0

    # Find candidate image paths and the Content-Disposition target filename.
    paths = extract_paths(cmd)
    target = extract_target_filename(cmd)

    is_demand_page = filename_is_demand_page(target) or any(
        filename_is_demand_page(p) for p in paths
    )
    if not paths:
        if not is_demand_page:
            return 0  # no picture in this command that we can read
        sys.stderr.write(
            "[product-inline-image-validator] BLOCKED: a page picture upload was found "
            "but its file could not be read from the command. "
            "Use demand-page/scripts/qa_and_upload_image.py.\n"
        )
        return 2

    src = Path(paths[0]).resolve()


    if not src.exists():
        sys.stderr.write(
            f"[product-inline-image-validator] BLOCKED: image file does not exist: {src}\n"
        )
        return 2

    errors = problems_with(src)
    if errors:
        sys.stderr.write(
            f"[product-inline-image-validator] BLOCKED: {src} may not be published.\n"
            + "".join(f"  - {e}\n" for e in errors)
            + "Correct the picture or its record, then upload it with\n"
            "demand-page/scripts/qa_and_upload_image.py or scripts/upload_blog_hero.py.\n"
            "The rules are in yourcompany/references/image-system.md. There is no override.\n"
        )
        return 2

    return 0


if __name__ == "__main__":
    sys.exit(main())

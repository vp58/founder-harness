#!/usr/bin/env python3
"""blog-refresh-backfill-shape.py - One-time classifier for the content_shape column.

Reads the live WP post for every blog row in the master sheet that has an
empty content_shape value, classifies it heuristically, and writes the
result back to column BC of the 'Blog Posts' tab.

Classification rules (first match wins):
  1. listicle           - 3+ H2s match a tool-title regex
                          ('1. Name', 'Name: descriptor', 'Name - descriptor')
  2. q-and-a-listicle   - 3+ H2s end with '?' or start with what/why/how/...
  3. step-by-step       - 3+ H2s start with 'Step <N>' or are a sequence of
                          ordered numeric prefixes covering distinct steps
  4. framework          - the live URL or title contains framework / playbook /
                          methodology and the post has 4-8 H2s
  5. prose              - everything else

By default runs in dry-run mode and prints the classification table. Pass
`--apply` to write back to the sheet.

Usage:
    blog-refresh-backfill-shape.py [--apply] [--limit N] [--only-empty]
                                   [--slug <slug>] [--shape-only <value>]

Examples:
    # Dry-run preview of the first 25 unclassified rows
    python3 blog-refresh-backfill-shape.py --limit 25

    # Classify and write everything that has no value yet
    python3 blog-refresh-backfill-shape.py --only-empty --apply

    # Classify a single slug, dry-run
    python3 blog-refresh-backfill-shape.py --slug employee-development
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

import requests

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
# gws_fallback is a sibling module in this same directory after the Phase 0
# relocation; Python sets sys.path[0] to the script's own dir, so no manual
# sys.path manipulation is needed.
from gws_fallback import gws_run  # noqa: E402

SHEET_ID = "GOOGLE_FILE_ID"
TAB = "Blog Posts"
WP_BASE = "https://company.example/wp-json/wp/v2"

H2_RE = re.compile(r"<h2[^>]*>(.*?)</h2>", re.IGNORECASE | re.DOTALL)
TAG_RE = re.compile(r"<[^>]+>")

TOOL_TITLE_PATTERNS = [
    re.compile(r"^\s*\d+\.\s+\S"),
    re.compile(r"^\s*[A-Z][\w &\-+]{1,40}:\s+\w"),
    re.compile(r"^\s*[A-Z][\w &\-+]{1,40}\s+-\s+"),
    # Match "Gmail Tip #1:", "Step 1:", "Alternative 1:"
    # formats. Keep in sync with verifier checks.
    re.compile(r"^\s*[A-Z][\w &\-+]{0,40}\s+#?\d+:\s+\w"),
]
QUESTION_LEAD_RE = re.compile(
    r"^\s*(what|why|how|when|where|which|who|is|are|do|does|can|should)\b",
    re.IGNORECASE,
)
STEP_PREFIX_RE = re.compile(r"^\s*step\s+\d+\b", re.IGNORECASE)
NUMBERED_PREFIX_RE = re.compile(r"^\s*\d+[.):]\s+\S")

LISTICLE_THRESHOLD = 3  # Keep in sync with verifier checks.
STEP_THRESHOLD = 3       # Keep in sync with verifier checks.
FRAMEWORK_KEYWORDS = ("framework", "playbook", "methodology", "model")

# Title patterns that strongly signal a listicle regardless of H2 structure.
# Catches posts like "14 Top GRC Tools" where tools are under H3s, not H2s.
LISTICLE_TITLE_RE = re.compile(
    r"^\s*\d+\s+(Best|Top|Essential|Leading|Must-Have|Popular)\b", re.IGNORECASE
)


def _read_cred(name: str) -> str:
    import subprocess
    return subprocess.run([str(VAULT / "x_System/Scripts/get-secret.sh"), name], capture_output=True, text=True, check=True).stdout.strip()


def _h2_texts(raw: str) -> list[str]:
    return [TAG_RE.sub("", h).strip() for h in H2_RE.findall(raw)]


def _is_tool_h2(text: str) -> bool:
    return any(p.match(text) for p in TOOL_TITLE_PATTERNS)


def _is_question_h2(text: str) -> bool:
    if not text:
        return False
    if text.rstrip().endswith("?"):
        return True
    return bool(QUESTION_LEAD_RE.match(text))


def _is_step_h2(text: str) -> bool:
    return bool(STEP_PREFIX_RE.match(text)) or bool(NUMBERED_PREFIX_RE.match(text))


def classify(title: str, url: str, raw: str) -> tuple[str, str]:
    """Return (shape, reason)."""
    # Gate 0: title-pattern check. Catches listicles where tools are under
    # H3s or prose blocks, not individual H2s (e.g. "14 Top GRC Tools").
    if LISTICLE_TITLE_RE.match(title.strip()):
        return "listicle", f"title matches numbered-listicle pattern: {title.strip()!r}"

    h2s = [h for h in _h2_texts(raw) if h and "faq" not in h.lower()]
    n = len(h2s)
    tool_ct = sum(1 for h in h2s if _is_tool_h2(h))
    q_ct = sum(1 for h in h2s if _is_question_h2(h))
    step_ct = sum(1 for h in h2s if _is_step_h2(h))

    if tool_ct >= LISTICLE_THRESHOLD:
        return "listicle", f"{tool_ct} tool-title H2s out of {n}"
    if step_ct >= STEP_THRESHOLD:
        return "step-by-step", f"{step_ct} step-prefixed H2s out of {n}"
    if q_ct >= LISTICLE_THRESHOLD:
        return "q-and-a-listicle", f"{q_ct} question H2s out of {n}"
    lower = (title + " " + url).lower()
    if any(k in lower for k in FRAMEWORK_KEYWORDS) and 4 <= n <= 8:
        return "framework", f"title/url framework keyword + {n} H2s"
    return "prose", f"no listicle/step/q&a/framework signal across {n} H2s (tool={tool_ct}, q={q_ct}, step={step_ct})"


def col_letter(idx_zero_based: int) -> str:
    n = idx_zero_based + 1
    s = ""
    while n > 0:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def sheet_read(rng: str) -> list[list[str]]:
    p = gws_run(["sheets", "+read", "--spreadsheet", SHEET_ID, "--range", rng], timeout=60)
    if p.returncode != 0:
        raise RuntimeError(f"gws +read failed: {p.stderr[:300]}")
    text = p.stdout
    try:
        d = json.loads(text)
    except json.JSONDecodeError:
        lines = [ln for ln in text.splitlines() if ln.startswith(("{", "}", " "))]
        d = json.loads("\n".join(lines))
    return d.get("values", [])


def sheet_write_cell(row_number: int, col_idx_zero_based: int, value: str) -> None:
    rng = f"{TAB}!{col_letter(col_idx_zero_based)}{row_number}"
    body = {"range": rng, "majorDimension": "ROWS", "values": [[value]]}
    payload = {"spreadsheetId": SHEET_ID, "range": rng, "valueInputOption": "USER_ENTERED"}
    p = gws_run(
        [
            "sheets", "spreadsheets", "values", "update",
            "--params", json.dumps(payload),
            "--json", json.dumps(body),
        ],
        timeout=30,
    )
    if p.returncode != 0:
        raise RuntimeError(f"gws update failed: {p.stderr[:300]}")


def fetch_post_raw(slug: str, auth) -> tuple[str, str, str] | None:
    r = requests.get(
        f"{WP_BASE}/posts",
        params={"slug": slug, "context": "edit", "_fields": "id,title,link,content"},
        auth=auth,
        timeout=30,
    )
    r.raise_for_status()
    arr = r.json()
    if not arr:
        return None
    p = arr[0]
    return (
        p.get("title", {}).get("rendered", "") or "",
        p.get("link", "") or "",
        p.get("content", {}).get("raw", "") or "",
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="Actually write to the sheet")
    ap.add_argument("--limit", type=int, default=0, help="Process at most N rows")
    ap.add_argument("--only-empty", action="store_true",
                    help="Only consider rows with empty content_shape (default: True for --apply)")
    ap.add_argument("--slug", help="Process exactly one slug")
    ap.add_argument("--shape-only", help="Only print rows that classify to this shape")
    ap.add_argument("--sleep", type=float, default=0.2, help="Seconds between sheet writes")
    args = ap.parse_args(argv)

    auth = (_read_cred("yourco-wp-username"), _read_cred("yourco-wp-app-password"))
    rows = sheet_read(f"{TAB}!A1:BZ5000")
    if not rows:
        print("empty sheet", file=sys.stderr)
        return 1
    header = rows[0]
    idx = {h: i for i, h in enumerate(header)}
    if "content_shape" not in idx:
        print("ERROR: 'content_shape' header not found. Add the column at BC1 first.", file=sys.stderr)
        return 2
    shape_col_idx = idx["content_shape"]

    def get(row, name):
        i = idx.get(name, -1)
        return (row[i] if 0 <= i < len(row) else "") or ""

    only_empty = args.only_empty or args.apply

    todo: list[tuple[int, str, str]] = []
    for r_no, row in enumerate(rows[1:], start=2):
        if not row:
            continue
        if get(row, "content_family") != "blog":
            continue
        if get(row, "status") != "published":
            continue
        slug = (get(row, "target_slug") or "").strip("/")
        url = get(row, "published_url") or get(row, "canonical_url")
        if not slug and url:
            slug = url.rstrip("/").rsplit("/", 1)[-1]
        if not slug:
            continue
        existing_shape = (get(row, "content_shape") or "").strip().lower()
        if only_empty and existing_shape:
            continue
        if args.slug and slug != args.slug:
            continue
        todo.append((r_no, slug, existing_shape))

    if args.limit:
        todo = todo[: args.limit]

    print(f"Will classify {len(todo)} row(s). apply={args.apply}")
    classified_count = 0
    by_shape: dict[str, int] = {}
    for r_no, slug, existing in todo:
        try:
            fetched = fetch_post_raw(slug, auth)
        except Exception as e:
            print(f"  row {r_no} slug={slug}: WP fetch error {e}")
            continue
        if not fetched:
            print(f"  row {r_no} slug={slug}: no live post found, skipping")
            continue
        title, link, raw = fetched
        shape, reason = classify(title, link, raw)
        by_shape[shape] = by_shape.get(shape, 0) + 1
        if args.shape_only and shape != args.shape_only:
            continue
        print(f"  row {r_no:>5} slug={slug:<60} -> {shape:<18}  ({reason})")
        if args.apply and shape != existing:
            try:
                sheet_write_cell(r_no, shape_col_idx, shape)
                classified_count += 1
                if args.sleep > 0:
                    time.sleep(args.sleep)
            except Exception as e:
                print(f"    write failed: {e}")

    print()
    print("Distribution:")
    for k in sorted(by_shape):
        print(f"  {k}: {by_shape[k]}")
    if args.apply:
        print(f"Wrote content_shape to {classified_count} row(s).")
    else:
        print("(dry run; pass --apply to write)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

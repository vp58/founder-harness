#!/usr/bin/env python3
"""fact_gate.py - fail-closed pre-publish fact-verification gate for YourCompany demand pages.

WHY THIS EXISTS
---------------
AI-drafted alternatives pages risk shipping fabricated specifics: invented
engine or model names, wrong launch dates, misstated pricing models,
and inaccurate integration counts. Any unsourced claim can be a
model-generated specific with NO primary source. The existing deterministic
verifier (verifier/verify.py) checks structure, SEO, images, and word count, but
NOTHING about factual accuracy. This script closes that gap.

WHAT IT DOES
------------
1. Fetches the draft page body from WP REST (same creds as the verifier).
2. Scans the body for HIGH-RISK claim patterns that are the ones that get
   fabricated: named engines/models/versions, exact prices, exact integration /
   connector counts, exact G2/Capterra ratings, and funding-round language.
3. Parses the Competitor Fact Table out of the run's working document. Each table
   row must carry a non-empty primary source_url.
4. FAILS CLOSED: if a high-risk specific appears in the body and is NOT backed by
   a fact-table row whose source_url is present, the gate blocks (exit non-zero).
   The agent must either add the real primary-source row (only if actually
   verified this run) or remove/generalize the unsourced specific.

This is intentionally a heuristic pattern scanner, not a semantic fact-checker.
Its job is to make it impossible to silently ship an UNSOURCED high-risk specific.
It can be tightened over time (see the FOLLOW-UP note in SKILL.md Step 2b).

COMPARISON-TABLE SCAN (--scan-table)
------------------------------------
On alternatives/listicle pages the top comparison table (columns
Tool | Best for | Standout feature | Pricing) is the single highest-risk surface:
it concentrates competitor pricing and feature claims in one scannable block that
featured snippets and AI engines lift. With --scan-table the gate ALSO:
  1. Extracts the cells of every HTML/Gutenberg table in the body.
  2. Applies the same high-risk-pattern + sourcing check to each factual cell, so a
     fabricated price or count inside a table cell fails closed exactly like a body
     claim.
  3. Flags any competitor row whose cell text reads as ranking that competitor as
     the category winner over YourCompany / YourProduct (the `category_position` flag),
     consistent with the never-position-a-competitor rule.

USAGE
-----
  python3 fact_gate.py --post-id <draft_id> --fact-table "<working_doc_path>"
  python3 fact_gate.py --post-id <draft_id> --fact-table "<path>" --scan-table

Exit codes:
  0  pass (no unsourced high-risk specific in the body or scanned table)
  1  fail-closed (unsourced high-risk specifics found, fact table missing, or a
     competitor table cell positions a competitor over YourCompany/YourProduct)
  2  operational error (could not fetch page, bad args)
"""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import requests

GET_SECRET = Path("__HARNESS_HOME__/x_System/Scripts/get-secret.sh")
WP_BASE = "https://company.example/wp-json/wp/v2"


def _secret(name: str) -> str:
    env = dict(os.environ)
    env["THE_SYSTEM_SECRET_DISABLE_FILE_FALLBACK"] = "1"
    out = subprocess.run(
        [str(GET_SECRET), name],
        check=True, capture_output=True, text=True, env=env,
    ).stdout.strip()
    if not out:
        raise RuntimeError(f"empty secret for {name}")
    return out


def fetch_body(post_id: int) -> str:
    auth = (_secret("yourco-wp-username"), _secret("yourco-wp-app-password"))
    r = requests.get(
        f"{WP_BASE}/pages/{post_id}",
        params={"context": "edit", "status": "any"},
        auth=auth, timeout=30,
    )
    r.raise_for_status()
    data = r.json()
    content = data.get("content", {})
    if isinstance(content, dict):
        return content.get("raw") or content.get("rendered") or ""
    return content or ""


def strip_html(html: str) -> str:
    # Drop Gutenberg block comments and tags so we scan visible prose + alt text.
    text = re.sub(r"<!--.*?-->", " ", html, flags=re.DOTALL)
    # Preserve a sentence boundary between adjacent structural blocks. Without
    # this, numbered listicle headings collapse into false version claims such
    # as "YourCompany 2" when one list item ends before the next begins.
    text = re.sub(
        r"</(?:li|h[1-6]|p|td|th|tr|div|figure)>",
        ". ",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"&amp;", "&", text)
    return re.sub(r"\s+", " ", text)


# High-risk claim patterns. Each is the kind of specific that gets fabricated.
# (label, compiled regex). Matches are surfaced as "claims" that must be sourced.
HIGH_RISK_PATTERNS = [
    # Named engine / model / version with a code suffix, e.g. "Engine-1", "GPT-4o",
    # "Model X-2". This is the invented-engine fabrication class.
    ("named_engine_or_version",
     re.compile(r"\b[A-Z][A-Za-z]{1,}[- ]?\d+[a-zA-Z]?\b(?:\s+(?:engine|model|browser|agent|runtime|version))?")),
    # Exact prices: $50, $19.99, "from $50/mo", "49/month".
    ("exact_price",
     re.compile(r"(?:\$\s?\d[\d,]*(?:\.\d+)?|\b\d[\d,]*(?:\.\d+)?\s?(?:/\s?(?:mo|month|seat|user|year))|\bUSD\s?\d[\d,]*)", re.IGNORECASE)),
    # Exact integration / connector counts: "8,000+ integrations", "200 connectors".
    ("integration_count",
     re.compile(r"\b\d[\d,]*\s?\+?\s?(?:integrations|connectors|apps|app integrations)\b", re.IGNORECASE)),
    # G2 / Capterra ratings: "4.7 on G2", "rated 4.5".
    ("rating",
     re.compile(r"\b[0-5](?:\.\d)\b(?:\s?(?:stars?|/\s?5|on\s+(?:g2|capterra)|rating))", re.IGNORECASE)),
    # Funding-round language: "Series A", "$75M round", "raised $75 million".
    ("funding",
     re.compile(r"\b(?:Series\s+[A-E]\b|raised\s+\$?\d|\$\d[\d.,]*\s?(?:M|B|million|billion)\b)", re.IGNORECASE)),
]

# Generic tokens that should not count as a fabricated engine/version on their own
# (years, common date-ish numbers, headings). Keeps false-positive noise down.
_ENGINE_STOPWORDS = re.compile(
    r"^(?:20\d{2}|19\d{2}|Q[1-4]|H[12]|Step\s?\d+|Top\s?\d+|No\.?\s?\d+)$",
    re.IGNORECASE,
)


def extract_claims(text: str):
    """Return list of (label, matched_text) high-risk specifics found in body."""
    claims = []
    for label, pat in HIGH_RISK_PATTERNS:
        for m in pat.finditer(text):
            frag = m.group(0).strip()
            if not frag:
                continue
            if label == "named_engine_or_version" and _ENGINE_STOPWORDS.match(frag):
                continue
            claims.append((label, frag))
    # De-dupe on normalized fragment.
    seen = set()
    out = []
    for label, frag in claims:
        key = (label, frag.lower())
        if key in seen:
            continue
        seen.add(key)
        out.append((label, frag))
    return out


def parse_fact_table(path: Path):
    """Parse Competitor Fact Table markdown rows from the working doc.

    Returns (sourced_values, has_table). A row counts as SOURCED only if its
    source_url column is a non-empty URL. We collect the lowercased text of the
    claim column for sourced rows so body claims can be matched against them.
    """
    if not path.exists():
        return set(), False
    raw = path.read_text(errors="ignore")
    sourced = set()
    has_table = False
    url_re = re.compile(r"https?://\S+")
    for line in raw.splitlines():
        if "|" not in line:
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 3:
            continue
        # Skip header + separator rows.
        joined = " ".join(cells).lower()
        if set(joined) <= set("-| :"):
            continue
        if "source_url" in joined and "claim" in joined:
            has_table = True
            continue
        # A data row: find the claim text and whether any cell holds a real URL.
        has_url = any(url_re.search(c) for c in cells)
        if has_url:
            has_table = True
            for c in cells:
                if url_re.search(c):
                    continue
                if c:
                    sourced.add(c.lower())
            # Also index the full row text for loose substring matching.
            sourced.add(joined)
    return sourced, has_table


# --- Comparison-table scan (--scan-table) ----------------------------------

# YourCompany / YourCompany-product brand tokens. A row about one of these is "our" row; it does not
# trip the category-position flag.
_PS_TOKENS = ("yourcompany", "company.example", "yourproduct-alias", "yourproduct")

# Tokens that, applied to a competitor cell, read as ceding the category to that
# competitor (claiming the competitor is the best / winner overall).
_CATEGORY_WIN_TOKENS = re.compile(
    r"\b(?:best\s+(?:overall|tool|choice|option|platform|in\s+class)"
    r"|the\s+best\b|#\s?1\b|number\s+one|category\s+(?:leader|winner|king)"
    r"|top\s+pick|winner\s+overall|beats?\s+(?:yourproduct|yourcompany)"
    r"|better\s+than\s+(?:yourproduct|yourcompany)|outperforms?\s+(?:yourproduct|yourcompany))\b",
    re.IGNORECASE,
)


def extract_table_cells(html: str):
    """Return a list of rows, each a list of cell texts, from every <table> in html.

    Handles both <!-- wp:table --> Gutenberg tables and raw <!-- wp:html --> tables
    (demand pages can use both). Block comments and inline tags inside a cell are
    stripped so we scan the visible cell text.
    """
    rows = []
    for table in re.findall(r"<table\b.*?</table>", html, flags=re.DOTALL | re.IGNORECASE):
        for tr in re.findall(r"<tr\b.*?</tr>", table, flags=re.DOTALL | re.IGNORECASE):
            cells = re.findall(r"<t[dh]\b.*?</t[dh]>", tr, flags=re.DOTALL | re.IGNORECASE)
            row = []
            for c in cells:
                inner = re.sub(r"<!--.*?-->", " ", c, flags=re.DOTALL)
                inner = re.sub(r"<[^>]+>", " ", inner)
                inner = re.sub(r"&amp;", "&", inner)
                inner = re.sub(r"\s+", " ", inner).strip()
                row.append(inner)
            if row:
                rows.append(row)
    return rows


def scan_table_claims(html: str, sourced_blob: set):
    """Scan comparison-table cells for unsourced high-risk specifics and for cells
    that position a competitor over YourCompany/YourProduct.

    Returns (unsourced_cells, category_flags).
    """
    unsourced_cells = []
    category_flags = []
    for row in extract_table_cells(html):
        # The row's SUBJECT is its first cell (the Tool column). Whether the row is
        # "ours" is decided by the subject cell, not by any later cell that merely
        # mentions YourProduct/YourCompany (e.g. a competitor cell saying "better than YourProduct" must
        # still be flagged, not excused).
        subject = row[0].lower() if row else ""
        is_yourco_row = any(tok in subject for tok in _PS_TOKENS)
        for cell in row:
            if not cell:
                continue
            # Unsourced high-risk specifics inside the cell.
            for label, frag in extract_claims(cell):
                if not claim_is_sourced(frag, sourced_blob):
                    unsourced_cells.append({"type": label, "claim": frag, "cell": cell})
            # Category-position: a competitor cell that reads as the category winner.
            if not is_yourco_row and _CATEGORY_WIN_TOKENS.search(cell):
                category_flags.append({"cell": cell})
    return unsourced_cells, category_flags


def claim_is_sourced(frag: str, sourced_blob: set) -> bool:
    f = frag.lower()
    for s in sourced_blob:
        if f in s or s in f:
            return True
    # Number-level match: the same numeric specific appearing in a sourced row.
    nums = re.findall(r"\d[\d,.]*", f)
    for n in nums:
        if not n:
            continue
        for s in sourced_blob:
            if n in s:
                return True
    return False


def main():
    ap = argparse.ArgumentParser(description="Fail-closed fact-verification gate for YourCompany demand pages.")
    ap.add_argument("--post-id", type=int, required=True)
    ap.add_argument("--fact-table", required=True, help="path to the run's working doc holding the Competitor Fact Table")
    ap.add_argument("--scan-table", action="store_true",
                    help="also scan the top comparison table cells (mandatory on alternatives/listicle pages)")
    ap.add_argument("--json", action="store_true", help="emit machine-readable JSON result")
    args = ap.parse_args()

    try:
        body_html = fetch_body(args.post_id)
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"ok": False, "stage": "fetch", "error": str(e)}))
        sys.exit(2)

    text = strip_html(body_html)
    claims = extract_claims(text)
    sourced_blob, has_table = parse_fact_table(Path(args.fact_table))

    unsourced = []
    for label, frag in claims:
        if not claim_is_sourced(frag, sourced_blob):
            unsourced.append({"type": label, "claim": frag})

    # Comparison-table scan (alternatives/listicle pages).
    table_unsourced = []
    category_flags = []
    if args.scan_table:
        table_unsourced, category_flags = scan_table_claims(body_html, sourced_blob)

    # Fail-closed conditions:
    #  - body has high-risk specifics but no Competitor Fact Table with sources
    #  - any high-risk specific in the body is not backed by a sourced row
    #  - any comparison-table cell has an unsourced high-risk specific (--scan-table)
    #  - any comparison-table cell positions a competitor over YourCompany/YourProduct (--scan-table)
    table_missing = bool(claims or table_unsourced) and not has_table
    ok = (not unsourced and not table_missing
          and not table_unsourced and not category_flags)

    result = {
        "ok": ok,
        "post_id": args.post_id,
        "high_risk_claims_found": len(claims),
        "fact_table_present": has_table,
        "unsourced_claims": unsourced,
        "table_missing": table_missing,
        "scan_table": bool(args.scan_table),
        "table_unsourced_claims": table_unsourced,
        "category_position_flags": category_flags,
    }

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        if ok:
            extra = " (incl. comparison-table cells)" if args.scan_table else ""
            print(f"fact_gate PASS: {len(claims)} body high-risk specifics{extra}, all backed by a primary-sourced fact-table row.")
        else:
            print("fact_gate FAIL (fail-closed):")
            if table_missing:
                print("  - Page contains high-risk specifics but NO Competitor Fact Table with source URLs was found.")
            for u in unsourced:
                print(f"  - UNSOURCED {u['type']}: {u['claim']!r}  (add a primary-source row or generalize/remove it)")
            for u in table_unsourced:
                print(f"  - UNSOURCED TABLE CELL {u['type']}: {u['claim']!r} in cell {u['cell']!r}  (source it in the fact table or generalize)")
            for f in category_flags:
                print(f"  - CATEGORY POSITION: competitor table cell reads as winning the category over YourCompany/YourProduct: {f['cell']!r}  (reframe neutrally)")
            print("  Fix: add the real primary-source row (verified THIS run) or remove/generalize the specific. Reframe any cell that cedes the category. Never add a fake URL.")

    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()

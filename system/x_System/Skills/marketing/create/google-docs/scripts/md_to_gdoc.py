#!/usr/bin/env python3
"""
Reusable markdown-to-Google-Doc converter.

Converts a markdown file (or inline text) into a properly formatted Google Doc
using the Docs API via gws CLI batchUpdate. Handles headings, bullets, numbered
lists, bold text, paragraphs, tables, and spacing.

Usage:
    python3 md_to_gdoc.py --title "My Document" --content-file /path/to/content.md --account work
    python3 md_to_gdoc.py --title "Quick Note" --content "## Hello\n\nSome text" --account personal
"""
from __future__ import annotations


import argparse
import json
import os
from pathlib import Path
import pwd
import re
import subprocess
import sys
import time

BATCH_SIZE = 30

GWS_WRAPPER = Path(__file__).resolve().parents[5] / "Scripts/gws-acct"
PROFILE_KEY = "HARNESS_DOCS_REQUESTED_PROFILE"


# Spacing presets: (spaceAbove_pt, spaceBelow_pt, lineSpacing_pct)
SPACING = {
    "HEADING_1": (0, 12, 120),
    "HEADING_2": (20, 6, 120),
    "HEADING_3": (14, 4, 120),
    "NORMAL_TEXT": (0, 8, 115),
}


# ---------------------------------------------------------------------------
# gws helpers
# ---------------------------------------------------------------------------

def make_env(account: str) -> dict:
    """Carry explicit account intent alongside a clean, nonsecret environment."""
    if account not in ("work", "personal"):
        raise ValueError("Explicit work or personal account required")
    return {PROFILE_KEY: account, "HOME": pwd.getpwuid(os.getuid()).pw_dir,
            "PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "LANG": "en_US.UTF-8"}


def run_gws(args: list, json_data: dict | None = None, *, env: dict) -> str:
    """Use the canonical account wrapper; stop on any uncertain operation."""
    account = env.get(PROFILE_KEY)
    if account not in ("work", "personal"):
        raise ValueError("Explicit work or personal account required")
    child_env = make_env(account)
    del child_env[PROFILE_KEY]
    cmd = ["/bin/bash", str(GWS_WRAPPER), account, *args]
    if json_data is not None:
        cmd += ["--json", json.dumps(json_data)]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True,
                                stdin=subprocess.DEVNULL, env=child_env)
    except OSError:
        raise RuntimeError("Google Workspace launcher unavailable") from None
    if result.returncode != 0:
        # Do not publish an incomplete document as successful or replay writes.
        # Arbitrary child diagnostics are kept private.
        reason = result.stderr.strip()
        allowed = {"google_request_failed", "google_request_timed_out", "google_request_rejected",
                   "google_operation_failed", "google_operation_timed_out", "google_request_invalid",
                   "google_permission_denied", "google_api_not_enabled", "system_credential_unavailable"}
        code = reason.removeprefix("gws unavailable: ")
        detail = code if code in allowed else "operation_failed"
        raise RuntimeError("Google Workspace " + detail + "; document completion is unverified")
    return result.stdout


def batch_update(doc_id: str, requests: list, *, env: dict) -> None:
    """Send batchUpdate requests in chunks of BATCH_SIZE."""
    for i in range(0, len(requests), BATCH_SIZE):
        chunk = requests[i : i + BATCH_SIZE]
        style_only = all(set(request).issubset({"updateTextStyle", "updateParagraphStyle",
                                               "createParagraphBullets"}) for request in chunk)
        for attempt in range(3 if style_only else 1):
            try:
                run_gws(
                    ["docs", "documents", "batchUpdate", "--params", json.dumps({"documentId": doc_id})],
                    {"requests": chunk}, env=env)
                break
            except RuntimeError as error:
                transient = any(code in str(error) for code in
                                ("google_operation_timed_out", "google_request_failed", "google_request_timed_out"))
                if not style_only or not transient or attempt == 2:
                    raise
                # Reapplying styles is safe. Bullet creation can remove leading
                # tabs, so verify there are none before replaying such a batch.
                if any("createParagraphBullets" in request for request in chunk):
                    current = fetch_doc(doc_id, env=env)
                    for item in current.get("body", {}).get("content", []):
                        text = "".join(part.get("textRun", {}).get("content", "")
                                       for part in item.get("paragraph", {}).get("elements", []))
                        if text.startswith("\t"):
                            raise RuntimeError("Formatting retry stopped: tab-sensitive bullet ranges")
                time.sleep(1)
        print(f"  Batch {i // BATCH_SIZE + 1}: {len(chunk)} requests")


# ---------------------------------------------------------------------------
# Markdown preprocessing
# ---------------------------------------------------------------------------

def strip_frontmatter(text: str) -> str:
    """Remove YAML frontmatter delimited by --- lines."""
    if text.startswith("---"):
        end = text.find("---", 3)
        if end != -1:
            text = text[end + 3:].lstrip("\n")
    return text


def strip_wiki_links(text: str) -> str:
    """Convert [[Page|display]] or [[Page]] to plain text."""
    return re.sub(r"\[\[([^\]|]+?)(?:\|([^\]]+?))?\]\]", lambda m: m.group(2) or m.group(1), text)


_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")


def strip_markdown_links(text: str) -> str:
    """Convert Markdown links to readable plain-text labels plus URLs."""
    return re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1: \2", text)


def strip_html_tags(text: str) -> str:
    """Remove HTML tags, keeping inner text."""
    return re.sub(r"<[^>]+>", "", text)


def replace_em_dashes(text: str) -> str:
    """Replace em dashes with commas (hard rule: never use em dashes)."""
    text = text.replace("\u2014", ", ")  # \u2014
    # Clean up doubled spaces or leading comma-space patterns
    text = re.sub(r" , ", ", ", text)
    return text


def clean_text(text: str) -> str:
    """Apply all text-level sanitization."""
    text = strip_wiki_links(text)
    text = strip_html_tags(text)
    text = replace_em_dashes(text)
    text = text.replace("`", "")
    return text


def parse_markdown_table(lines: list[str], start: int) -> tuple[dict, int]:
    """
    Parse a markdown table starting at 'start' into a structured table element.
    Returns (table_element, next_index_after_table).

    The table_element has:
        type: TABLE
        rows: list of rows, each a list of {text, bold_ranges} cell dicts
        n_cols: column count (max across rows)
    """
    rows: list[list[dict]] = []
    i = start
    while i < len(lines):
        stripped = lines[i].strip()
        if not stripped.startswith("|"):
            break
        if re.match(r"^\|[\s\-:|]+\|$", stripped):
            i += 1
            continue
        cells_raw = [c.strip() for c in stripped.strip("|").split("|")]
        cells = []
        for c in cells_raw:
            txt, bolds, cell_links = extract_inline(c)
            cells.append({"text": txt, "bold_ranges": bolds, "link_ranges": cell_links})
        rows.append(cells)
        i += 1
    n_cols = max((len(r) for r in rows), default=0)
    for r in rows:
        while len(r) < n_cols:
            r.append({"text": "", "bold_ranges": []})
    return {"type": TABLE, "rows": rows, "n_cols": n_cols}, i


# ---------------------------------------------------------------------------
# Markdown parser
# ---------------------------------------------------------------------------

# Element types
HEADING = "heading"
BULLET = "bullet"
NUMBERED = "numbered"
PARAGRAPH = "paragraph"
QUOTE = "quote"
BLANK = "blank"
TABLE = "table"

TABLE_PLACEHOLDER = "TABLE_PLACEHOLDER_X9F2K7M4"


def parse_markdown(text: str) -> list[dict]:
    """
    Parse markdown text into a list of structured elements.

    Each element is a dict with keys:
        type: heading | bullet | numbered | paragraph | blank
        level: 1/2/3 for headings
        raw: cleaned text (with ** markers preserved for bold detection)
        text: final text with bold markers stripped
        bold_ranges: list of (start, end) offsets within 'text'
    """
    text = strip_frontmatter(text)
    text = clean_text(text)
    lines = text.split("\n")
    elements: list[dict] = []
    i = 0

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # Blank line
        if not stripped:
            elements.append({"type": BLANK, "text": "", "bold_ranges": []})
            i += 1
            continue

        # Horizontal rule (--- / *** / ___) becomes a blank separator
        if re.match(r"^([-*_])\1{2,}$", stripped):
            elements.append({"type": BLANK, "text": "", "bold_ranges": []})
            i += 1
            continue

        # Markdown table
        if stripped.startswith("|") and "|" in stripped[1:]:
            table_elem, i = parse_markdown_table(lines, i)
            if table_elem["rows"]:
                elements.append(table_elem)
                elements.append({"type": BLANK, "text": "", "bold_ranges": []})
            continue

        # Headings
        heading_match = re.match(r"^(#{1,3})\s+(.*)", stripped)
        if heading_match:
            level = len(heading_match.group(1))
            raw = heading_match.group(2)
            txt, bolds, lks = extract_inline(raw)
            elements.append({"type": HEADING, "level": level, "text": txt, "bold_ranges": bolds, "link_ranges": lks})
            i += 1
            continue

        # Blockquote (verbatim quote line)
        quote_match = re.match(r"^>\s?(.*)", stripped)
        if quote_match:
            raw = quote_match.group(1)
            txt, bolds, lks = extract_inline(raw)
            elements.append({"type": QUOTE, "text": txt, "bold_ranges": bolds, "link_ranges": lks})
            i += 1
            continue

        # Bullet list item (- or *)
        bullet_match = re.match(r"^[-*]\s+(.*)", stripped)
        if bullet_match:
            raw = bullet_match.group(1)
            txt, bolds, lks = extract_inline(raw)
            elements.append({"type": BULLET, "text": txt, "bold_ranges": bolds, "link_ranges": lks})
            i += 1
            continue

        # Numbered list item
        numbered_match = re.match(r"^\d+[.)]\s+(.*)", stripped)
        if numbered_match:
            raw = numbered_match.group(1)
            txt, bolds, lks = extract_inline(raw)
            elements.append({"type": NUMBERED, "text": txt, "bold_ranges": bolds, "link_ranges": lks})
            i += 1
            continue

        # Plain paragraph
        txt, bolds, lks = extract_inline(stripped)
        elements.append({"type": PARAGRAPH, "text": txt, "bold_ranges": bolds, "link_ranges": lks})
        i += 1

    return elements


def extract_inline(text: str) -> tuple[str, list[tuple[int, int]], list[tuple[int, int, str]]]:
    """
    Strip inline markup, returning (clean_text, bold_ranges, link_ranges).

    Handles **bold** and [label](url). Link ranges carry the url so the caller
    can apply a real hyperlink on the label, per the interlinking contract.
    """
    ranges: list[tuple[int, int]] = []
    links: list[tuple[int, int, str]] = []
    clean = ""
    i = 0
    while i < len(text):
        m = _LINK_RE.match(text, i)
        if m:
            label = m.group(1)
            # a label may itself contain **bold**
            lab_clean, lab_bold, _ = extract_inline(label)
            start_pos = len(clean)
            clean += lab_clean
            for bs, be in lab_bold:
                ranges.append((start_pos + bs, start_pos + be))
            links.append((start_pos, start_pos + len(lab_clean), m.group(2)))
            i = m.end()
            continue
        if text[i : i + 2] == "**":
            end = text.find("**", i + 2)
            if end != -1:
                start_pos = len(clean)
                bold_text = text[i + 2 : end]
                clean += bold_text
                ranges.append((start_pos, start_pos + len(bold_text)))
                i = end + 2
                continue
        clean += text[i]
        i += 1
    return clean, ranges, links


def extract_bold(text: str) -> tuple[str, list[tuple[int, int]]]:
    """Backwards-compatible wrapper returning only (clean_text, bold_ranges)."""
    clean, bold, _ = extract_inline(text)
    return clean, bold


# ---------------------------------------------------------------------------
# Google Doc builder
# ---------------------------------------------------------------------------

def fetch_doc(doc_id: str, *, env: dict) -> dict:
    raw = run_gws(
        ["docs", "documents", "get", "--params", json.dumps({"documentId": doc_id})],
        env=env,
    )
    if not raw:
        print("Failed to read document.", file=sys.stderr)
        sys.exit(1)
    return json.loads(raw)


def find_placeholder_paragraphs(doc: dict) -> list[dict]:
    """Locate every paragraph whose text equals TABLE_PLACEHOLDER\\n."""
    out = []
    for el in doc.get("body", {}).get("content", []):
        if "paragraph" not in el:
            continue
        text = "".join(
            r.get("textRun", {}).get("content", "")
            for r in el["paragraph"].get("elements", [])
            if "textRun" in r
        )
        if text.strip() == TABLE_PLACEHOLDER:
            out.append({"startIndex": el["startIndex"], "endIndex": el["endIndex"]})
    return out


def find_inserted_table(doc: dict, near_index: int) -> dict | None:
    """Find the first table whose startIndex is at or after near_index."""
    for el in doc.get("body", {}).get("content", []):
        if "table" not in el:
            continue
        if el["startIndex"] >= near_index:
            return el
    return None


def materialize_tables(doc_id: str, table_specs: list[dict], *, env: dict) -> None:
    """Reconcile placeholders, empty cells and completed tables without duplication."""
    def representations(doc):
        out = []
        for item in doc.get("body", {}).get("content", []):
            text = "".join(x.get("textRun", {}).get("content", "")
                           for x in item.get("paragraph", {}).get("elements", []))
            if "table" in item or text.strip() == TABLE_PLACEHOLDER:
                out.append(item)
        if len(out) != len(table_specs):
            raise RuntimeError("Table count differs from source; reconciliation stopped")
        return out

    def entries(table):
        result = []
        for ri, row in enumerate(table["table"]["tableRows"]):
            for ci, cell in enumerate(row["tableCells"]):
                paragraphs = [p for p in cell.get("content", []) if "paragraph" in p]
                if not paragraphs:
                    raise RuntimeError("Table cell has no paragraph")
                text = "".join(x.get("textRun", {}).get("content", "")
                               for p in paragraphs for x in p["paragraph"].get("elements", []))
                result.append((ri, ci, paragraphs[0]["startIndex"], text.rstrip("\n")))
        return result

    print(f"Reconciling {len(table_specs)} tables...")
    for number in reversed(range(len(table_specs))):
        spec = table_specs[number]
        for attempt in range(4):
            item = representations(fetch_doc(doc_id, env=env))[number]
            if "table" not in item:
                requests = [
                    {"deleteContentRange": {"range": {"startIndex": item["startIndex"], "endIndex": item["endIndex"] - 1}}},
                    {"insertTable": {"location": {"index": item["startIndex"]}, "rows": len(spec["rows"]), "columns": spec["n_cols"]}},
                ]
            else:
                if item["table"]["rows"] != len(spec["rows"]) or item["table"]["columns"] != spec["n_cols"]:
                    raise RuntimeError("Table dimensions differ from source")
                requests = []
                for ri, ci, index, actual in reversed(entries(item)):
                    expected = spec["rows"][ri][ci]["text"]
                    if actual == expected:
                        continue
                    if actual:
                        raise RuntimeError("Table cell differs from source; existing text preserved")
                    if expected:
                        requests.append({"insertText": {"location": {"index": index}, "text": expected}})
                if not requests:
                    break
            try:
                batch_update(doc_id, requests, env=env)
            except RuntimeError as error:
                if not any(code in str(error) for code in
                           ("google_operation_timed_out", "google_request_failed", "google_request_timed_out")):
                    raise
                # The next pass reads the actual table state before deciding
                # whether any insertion is still needed. No blind write retry.
        item = representations(fetch_doc(doc_id, env=env))[number]
        if "table" not in item:
            raise RuntimeError("Table reconciliation did not finish; resume from saved document")
        styling = []
        for ri, ci, index, actual in entries(item):
            cell = spec["rows"][ri][ci]
            if actual != cell["text"]:
                raise RuntimeError("Table verification failed")
            if actual:
                styling.append({"updateTextStyle": {"range": {"startIndex": index, "endIndex": index + len(actual)},
                                                     "textStyle": {"bold": ri == 0}, "fields": "bold"}})
            for start, end in cell.get("bold_ranges", []):
                styling.append({"updateTextStyle": {"range": {"startIndex": index + start, "endIndex": index + end},
                                                     "textStyle": {"bold": True}, "fields": "bold"}})
            for start, end, url in cell.get("link_ranges", []):
                styling.append({"updateTextStyle": {"range": {"startIndex": index + start, "endIndex": index + end},
                                                     "textStyle": {"link": {"url": url}}, "fields": "link"}})
        if styling:
            batch_update(doc_id, styling, env=env)
        print(f"  Table {number + 1}: content verified")


def fit_tables(doc_id: str, *, env: dict) -> None:
    """Keep generated tables inside a readable document width."""
    doc = fetch_doc(doc_id, env=env)
    widths = {4: [60, 65, 153, 154], 3: [86, 151, 195], 2: [121, 311]}
    requests = []
    for item in doc.get("body", {}).get("content", []):
        if "table" not in item:
            continue
        count = item["table"]["columns"]
        for index, width in enumerate(widths.get(count, [432 / count] * count)):
            requests.append({"updateTableColumnProperties": {
                "tableStartLocation": {"index": item["startIndex"]}, "columnIndices": [index],
                "tableColumnProperties": {"widthType": "FIXED_WIDTH", "width": {"magnitude": width, "unit": "PT"}},
                "fields": "widthType,width"}})
        span = {"startIndex": item["startIndex"], "endIndex": item["endIndex"]}
        requests.append({"updateTextStyle": {"range": span,
            "textStyle": {"fontSize": {"magnitude": 9, "unit": "PT"}}, "fields": "fontSize"}})
        requests.append({"updateParagraphStyle": {"range": span,
            "paragraphStyle": {"spaceAbove": {"magnitude": 0, "unit": "PT"},
                               "spaceBelow": {"magnitude": 4, "unit": "PT"}, "lineSpacing": 115},
            "fields": "spaceAbove,spaceBelow,lineSpacing"}})
    if requests:
        batch_update(doc_id, requests, env=env)


def clear_doc_body(doc_id: str, *, env: dict) -> None:
    """
    Delete every element after the leading paragraph so the doc is ready for
    fresh content. Index 1 is always the implicit start; the doc's endIndex
    sits one past the final newline of the body, which cannot be deleted.
    """
    raw = run_gws(
        ["docs", "documents", "get", "--params", json.dumps({"documentId": doc_id})],
        env=env,
    )
    if not raw:
        print("Failed to read document for clear.", file=sys.stderr)
        sys.exit(1)

    doc = json.loads(raw)
    body = doc.get("body", {}).get("content", [])
    if not body:
        return

    end_index = body[-1].get("endIndex", 1)
    if end_index <= 2:
        return

    print(f"Clearing existing body content (1, {end_index - 1})...")
    batch_update(
        doc_id,
        [{"deleteContentRange": {"range": {"startIndex": 1, "endIndex": end_index - 1}}}],
        env=env,
    )


# Call and meeting prep holds customer history: named people only, never an open link
# Confidential data goes only to people with a need to know.
PREP_DOC_RE = re.compile(r"\bprep\b|\bpre-?(?:call|read|meeting)\b|\bcall[ -]brief\b", re.I)
TEAM_DOMAINS = ("@company.example", "@product.example")


def is_prep_doc(*names: str | None) -> bool:
    return any(PREP_DOC_RE.search(name or "") for name in names)


def share_doc(doc_id: str, *, env: dict, private: bool = False, share_with: list[str] | None = None) -> None:
    """Named readers when given, owner only when private, otherwise anyone with the link."""
    outside = [e for e in share_with or [] if not e.lower().endswith(TEAM_DOMAINS)]
    if outside:
        raise ValueError("Outside addresses go through x_System/Scripts/share_gate.py share: " + ", ".join(outside))
    params = json.dumps({"fileId": doc_id, "supportsAllDrives": True, "sendNotificationEmail": False})
    if share_with:
        for email in share_with:
            run_gws(["drive", "permissions", "create", "--params", params],
                    {"role": "reader", "type": "user", "emailAddress": email}, env=env)
            print(f"Shared with {email} (reader)")
    elif private:
        # Some Workspace domains add org-wide link sharing to every new file by default, so private
        # has to remove any default org-wide link and read the sharing back.
        look = json.dumps({"fileId": doc_id, "supportsAllDrives": True, "fields": "permissions(id,type,role)"})
        opened = lambda: [q for q in json.loads(run_gws(["drive", "permissions", "list", "--params", look], env=env) or "{}")["permissions"]
                          if q["type"] in ("domain", "anyone")]
        for q in opened():
            run_gws(["drive", "permissions", "delete", "--params", json.dumps(
                {"fileId": doc_id, "permissionId": q["id"], "supportsAllDrives": True})], env=env)
        if opened():
            raise RuntimeError("Private document still has an open link; sharing was not removed")
        print("Private: open links removed and read back. Use --share-with for the people who need it.")
    else:
        print("Setting sharing permissions...")
        run_gws(["drive", "permissions", "create", "--params", params],
                {"role": "reader", "type": "anyone"}, env=env)


def build_doc(
    title: str,
    elements: list[dict],
    account: str,
    *,
    doc_id: str | None = None,
    folder_id: str | None = None,
    resume_existing: bool = False,
    private: bool = False,
    share_with: list[str] | None = None,
) -> str:
    """
    Create a new Google Doc (or update the given doc_id in place), insert
    content, apply styles, and share it. Returns the Google Doc URL.
    """
    env = make_env(account)

    # 1. Resolve doc: create new or clear existing
    if doc_id:
        print(f"Updating doc in place: {doc_id}")
        if not resume_existing:
            clear_doc_body(doc_id, env=env)
    else:
        print(f"Creating doc: {title}")
        if folder_id:
            raw = run_gws(["drive", "files", "create", "--params",
                           json.dumps({"supportsAllDrives": True, "fields": "id"})],
                          {"name": title, "mimeType": "application/vnd.google-apps.document",
                           "parents": [folder_id]}, env=env)
        else:
            raw = run_gws(["docs", "documents", "create"], {"title": title}, env=env)
        if not raw:
            print("Failed to create document.", file=sys.stderr)
            sys.exit(1)

        doc = json.loads(raw)
        doc_id = doc["id"] if folder_id else doc["documentId"]
        print(f"  Doc ID: {doc_id}")

    # 2. Build full text and track indices
    full_text = ""
    # Each record: (type, level_or_none, start_idx, end_idx, bold_ranges_absolute)
    index_map: list[dict] = []
    table_specs: list[dict] = []

    for elem in elements:
        if elem["type"] == BLANK:
            # Markdown blank lines are parser hints (paragraph separators), not
            # rendered content. Visual separation comes from the mandatory
            # spaceAbove/spaceBelow values on each named style. Emitting an
            # empty paragraph here compounds with named-style spacing and
            # produces visibly excessive gaps above/below headers and lists.
            continue

        if elem["type"] == TABLE:
            placeholder_line = TABLE_PLACEHOLDER + "\n"
            full_text += placeholder_line
            table_specs.append({"rows": elem["rows"], "n_cols": elem["n_cols"]})
            continue

        start = len(full_text)
        line_text = elem["text"] + "\n"
        full_text += line_text
        end = len(full_text)

        index_map.append({
            "type": elem["type"],
            "level": elem.get("level"),
            "start": start + 1,  # +1 because doc starts at index 1
            "end": end,          # end is exclusive (includes the \n)
            # Bold offsets from the parser are local to the paragraph. Convert
            # them to absolute document indices before issuing batchUpdate.
            "bold_ranges": [
                (start + b[0] + 1, start + b[1] + 1)
                for b in elem.get("bold_ranges", [])
            ],
            "link_ranges": [
                (start + l[0] + 1, start + l[1] + 1, l[2])
                for l in elem.get("link_ranges", [])
            ],
        })

    if not full_text:
        print("No content to insert.", file=sys.stderr)
        sys.exit(1)

    # Pre-publish trace-marker gate (shared check; see trace_marker_check.py).
    # A document is a reader-facing artifact, never an audit trail.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from trace_marker_check import assert_no_trace_markers
    assert_no_trace_markers(title + "\n" + full_text, context=f"Google Doc '{title}'")

    # 3. Insert all text at once at index 1
    print("Inserting text...")
    insert_requests = [{"insertText": {"location": {"index": 1}, "text": full_text}}]
    if resume_existing:
        existing = fetch_doc(doc_id, env=env)
        present = "".join(part.get("textRun", {}).get("content", "")
                          for item in existing.get("body", {}).get("content", [])
                          for part in item.get("paragraph", {}).get("elements", []))
        if present.rstrip("\n") != full_text.rstrip("\n"):
            raise RuntimeError("Existing content differs; automatic formatting resume stopped")
    else:
        batch_update(doc_id, insert_requests, env=env)

    # 4. Build style requests
    style_requests: list[dict] = []

    for entry in index_map:
        start = entry["start"]
        end = entry["end"]
        etype = entry["type"]
        level = entry.get("level")

        if etype == HEADING:
            named = f"HEADING_{level}"
            style_requests.append({
                "updateParagraphStyle": {
                    "range": {"startIndex": start, "endIndex": end},
                    "paragraphStyle": {"namedStyleType": named},
                    "fields": "namedStyleType",
                }
            })
        elif etype == BULLET:
            style_requests.append({
                "createParagraphBullets": {
                    "range": {"startIndex": start, "endIndex": end},
                    "bulletPreset": "BULLET_DISC_CIRCLE_SQUARE",
                }
            })
        elif etype == NUMBERED:
            style_requests.append({
                "createParagraphBullets": {
                    "range": {"startIndex": start, "endIndex": end},
                    "bulletPreset": "NUMBERED_DECIMAL_ALPHA_ROMAN",
                }
            })
        elif etype == QUOTE:
            # Indented italic quote block
            style_requests.append({
                "updateParagraphStyle": {
                    "range": {"startIndex": start, "endIndex": end},
                    "paragraphStyle": {
                        "namedStyleType": "NORMAL_TEXT",
                        "indentStart": {"magnitude": 36, "unit": "PT"},
                        "indentEnd": {"magnitude": 36, "unit": "PT"},
                    },
                    "fields": "namedStyleType,indentStart,indentEnd",
                }
            })
            style_requests.append({
                "updateTextStyle": {
                    "range": {"startIndex": start, "endIndex": end - 1},
                    "textStyle": {"italic": True},
                    "fields": "italic",
                }
            })
        else:
            # Explicit NORMAL_TEXT for paragraphs
            style_requests.append({
                "updateParagraphStyle": {
                    "range": {"startIndex": start, "endIndex": end},
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "fields": "namedStyleType",
                }
            })

        # Bold ranges
        for bs, be in entry.get("bold_ranges", []):
            if bs < be:
                style_requests.append({
                    "updateTextStyle": {
                        "range": {"startIndex": bs, "endIndex": be},
                        "textStyle": {"bold": True},
                        "fields": "bold",
                    }
                })

        # Hyperlinks on the referenced resource's name
        for ls, le, url in entry.get("link_ranges", []):
            if ls < le:
                style_requests.append({
                    "updateTextStyle": {
                        "range": {"startIndex": ls, "endIndex": le},
                        "textStyle": {"link": {"url": url}},
                        "fields": "link",
                    }
                })

    # Send style requests in batches
    if style_requests:
        print(f"Applying {len(style_requests)} style requests...")
        batch_update(doc_id, style_requests, env=env)

    # 5. Apply spacing in a final pass
    spacing_requests: list[dict] = []

    for entry in index_map:
        start = entry["start"]
        end = entry["end"]
        etype = entry["type"]
        level = entry.get("level")

        if etype == HEADING:
            named = f"HEADING_{level}"
        else:
            named = "NORMAL_TEXT"

        above, below, line_sp = SPACING.get(named, SPACING["NORMAL_TEXT"])

        spacing_requests.append({
            "updateParagraphStyle": {
                "range": {"startIndex": start, "endIndex": end},
                "paragraphStyle": {
                    "spaceAbove": {"magnitude": above, "unit": "PT"},
                    "spaceBelow": {"magnitude": below, "unit": "PT"},
                    "lineSpacing": line_sp,
                },
                "fields": "spaceAbove,spaceBelow,lineSpacing",
            }
        })

    if spacing_requests:
        print(f"Applying {len(spacing_requests)} spacing requests...")
        batch_update(doc_id, spacing_requests, env=env)

    # 6. Materialize tables: replace each TABLE_PLACEHOLDER paragraph with a real table
    if table_specs:
        materialize_tables(doc_id, table_specs, env=env)
        fit_tables(doc_id, env=env)

    # 7. Share. A prep document never gets an open link, whatever the caller passed.
    share_doc(doc_id, env=env, private=private or is_prep_doc(title), share_with=share_with)

    doc_url = f"https://docs.google.com/document/d/{doc_id}/edit"
    print(f"\nGoogle Doc URL: {doc_url}")
    return doc_url


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Convert markdown content to a formatted Google Doc via gws CLI."
    )
    parser.add_argument("--title", required=True, help="Title for the Google Doc")
    parser.add_argument(
        "--content-file",
        help="Path to a markdown file to convert",
    )
    parser.add_argument(
        "--content",
        help="Inline markdown text to convert (use \\n for newlines)",
    )
    parser.add_argument(
        "--account",
        choices=["work", "personal"],
        default="work",
        help="Google account to use (default: work)",
    )
    parser.add_argument(
        "--doc-id",
        help="Existing Google Doc ID to update in place. If omitted, a new doc is created.",
    )

    parser.add_argument("--folder-id", help="Create the document directly in this existing Drive folder")
    parser.add_argument("--private", action="store_true", help="Keep the document private to the owner (skip anyone-with-link sharing)")
    parser.add_argument("--share-with", action="append", default=[], metavar="EMAIL",
                        help="Share with this named teammate only, as reader, no notification (repeatable). "
                             "Prep documents are never opened to anyone with the link.")
    parser.add_argument("--resume-existing", action="store_true", help="Verify existing text and resume formatting without reinsertion")
    args = parser.parse_args()

    # Resolve content
    if args.content_file:
        path = os.path.expanduser(args.content_file)
        if not os.path.isfile(path):
            print(f"ERROR: file not found: {path}", file=sys.stderr)
            sys.exit(1)
        with open(path, "r") as f:
            raw_content = f.read()
    elif args.content:
        # Allow literal \n in inline content
        raw_content = args.content.replace("\\n", "\n")
    else:
        print("ERROR: provide either --content-file or --content", file=sys.stderr)
        sys.exit(1)

    elements = parse_markdown(raw_content)
    try:
        url = build_doc(args.title, elements, args.account, doc_id=args.doc_id, folder_id=args.folder_id, resume_existing=args.resume_existing, private=args.private or is_prep_doc(args.content_file), share_with=args.share_with)
    except (RuntimeError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print(url)


if __name__ == "__main__":
    raise SystemExit(main())

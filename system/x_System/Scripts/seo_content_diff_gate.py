#!/usr/bin/env python3
"""Shared SEO content diff gate: block any live edit that silently drops material.

Compares a page's BEFORE body (the backup of what is live) with the AFTER body
(what is about to go live) and fails when the edit loses ranking material:

  FAIL  any table dropped              (table count down)
  FAIL  any FAQ item dropped           (FAQ item count down)
  FAIL  any JSON-LD schema type removed
  FAIL  H2 section count down
  FAIL  word count down more than 15%  (--max-word-drop)
  FAIL  a required key term missing from AFTER
  WARN  H3 count, image count, internal or external link count down

Origin: an industry report described an agent silently deleting a client's live ranking
tables while editing a page. Apply this gate to every site
being edited. Callers:
  - site-b blog refresh verifier (check `content_diff_gate`)
  - YourCompany blog refresh verifier (check `content_diff_gate`)
  - product-website CI keeps a self-contained copy (scripts/content-diff-gate.py)

Override: a deliberate loss (e.g. a merged FAQ, a retired table) needs an
explicit reason via --override-reason or env SEO_CONTENT_DIFF_OVERRIDE. The
override is logged to x_System/Assistant/logs/seo-content-diff-overrides.jsonl
and the result reports OVERRIDDEN, never PASS.

Input may be HTML or Markdown. Stdlib only, so CI and every host can run it.

CLI:
  python3 seo_content_diff_gate.py --before old.html --after new.html \
      [--key-term "quality manual"]... [--site site-b.example] [--label slug] [--json]
Exit: 0 pass or overridden, 1 fail, 2 usage or input error.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

VAULT = Path(__file__).resolve().parents[2]
OVERRIDE_LOG = VAULT / "x_System/Assistant/logs/seo-content-diff-overrides.jsonl"
OVERRIDE_ENV = "SEO_CONTENT_DIFF_OVERRIDE"
DEFAULT_MAX_WORD_DROP = 0.15

FAQ_HEADING_RE = re.compile(r"\b(faq|faqs|frequently asked)\b", re.I)
FAQ_CLASS_RE = re.compile(
    r"(schema-faq-section|rank-math-faq-item|wp-block-yoast-faq-block__item|faq-item|faq__item)", re.I)
WORD_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9'\-]*")


# ---------------------------------------------------------------- HTML metrics
class _Collector(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.h2: list[str] = []
        self.h3: list[str] = []
        self.tables = 0
        self.images = 0
        self.links: list[str] = []
        self.details = 0
        self.faq_class_items = 0
        self.jsonld: list[str] = []
        self.text: list[str] = []
        self._heading: str | None = None
        self._buf: list[str] = []
        self._in_script = False
        self._script_ld = False
        self._script_buf: list[str] = []
        self._in_style = False
        # Questions posed as headings after an FAQ section heading.
        self._in_faq_section = False
        self.faq_heading_questions = 0

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag in ("h2", "h3", "h4"):
            self._heading, self._buf = tag, []
        elif tag == "table":
            self.tables += 1
        elif tag == "img":
            self.images += 1
        elif tag == "a" and a.get("href"):
            self.links.append(a["href"])
        elif tag == "details":
            self.details += 1
        elif tag == "script":
            self._in_script = True
            self._script_ld = "ld+json" in a.get("type", "").lower()
            self._script_buf = []
        elif tag == "style":
            self._in_style = True
        cls = a.get("class", "")
        if cls and FAQ_CLASS_RE.search(cls) and tag in ("div", "li", "section", "details"):
            self.faq_class_items += 1

    def handle_endtag(self, tag):
        if tag == self._heading:
            title = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            if tag == "h2":
                self.h2.append(title)
                self._in_faq_section = bool(FAQ_HEADING_RE.search(title))
            elif tag == "h3":
                self.h3.append(title)
            if tag in ("h3", "h4") and self._in_faq_section and title.endswith("?"):
                self.faq_heading_questions += 1
            self._heading = None
        elif tag == "script" and self._in_script:
            if self._script_ld:
                self.jsonld.append("".join(self._script_buf))
            self._in_script = self._script_ld = False
        elif tag == "style":
            self._in_style = False

    def handle_data(self, data):
        if self._in_script:
            self._script_buf.append(data)
            return
        if self._in_style:
            return
        if self._heading:
            self._buf.append(data)
        self.text.append(data)


def _schema_types(blobs: list[str]) -> list[str]:
    """Top-level and @graph member @type values. Nested types (Answer, Person
    inside Article) are left out so a reshuffle inside a node is not noise."""
    types: set[str] = set()
    faq_q = 0

    def add(node):
        nonlocal faq_q
        if not isinstance(node, dict):
            return
        t = node.get("@type")
        for x in (t if isinstance(t, list) else [t]):
            if isinstance(x, str) and x:
                types.add(x)
        if "FAQPage" in (t if isinstance(t, list) else [t]):
            me = node.get("mainEntity") or []
            faq_q = max(faq_q, len(me) if isinstance(me, list) else 1)

    for blob in blobs:
        try:
            data = json.loads(blob.strip())
        except (ValueError, TypeError):
            types.add("__invalid_jsonld__")
            continue
        for node in (data if isinstance(data, list) else [data]):
            add(node)
            if isinstance(node, dict) and isinstance(node.get("@graph"), list):
                for g in node["@graph"]:
                    add(g)
    # An unparseable block contributes no types, so breaking valid schema in
    # AFTER shows up as "schema types removed".
    types.discard("__invalid_jsonld__")
    return sorted(types), faq_q


def _is_html(text: str) -> bool:
    return bool(re.search(r"<(p|h[1-6]|div|table|ul|ol|a|img|section|article|script|!--)\b", text, re.I))


def _md_to_metrics(text: str) -> dict:
    lines = text.splitlines()
    h2 = [l[3:].strip() for l in lines if re.match(r"^##\s+(?!#)", l)]
    h3 = [l[4:].strip() for l in lines if re.match(r"^###\s+(?!#)", l)]
    tables = sum(1 for i, l in enumerate(lines[:-1])
                 if l.strip().startswith("|") and re.match(r"^\s*\|?\s*:?-{3,}", lines[i + 1])
                 and (i == 0 or not lines[i - 1].strip().startswith("|")))
    images = len(re.findall(r"!\[[^\]]*\]\([^)]+\)", text))
    links = re.findall(r"(?<!!)\[[^\]]*\]\(([^)\s]+)", text)
    faq_q, in_faq = 0, False
    for l in lines:
        if re.match(r"^##\s+(?!#)", l):
            in_faq = bool(FAQ_HEADING_RE.search(l))
        elif in_faq and re.match(r"^#{3,4}\s+.*\?\s*$", l):
            faq_q += 1
        elif in_faq and re.match(r"^\*\*.+\?\*\*\s*$", l.strip()):
            faq_q += 1
    blobs = re.findall(r"<script[^>]*ld\+json[^>]*>(.*?)</script>", text, re.S | re.I)
    types, schema_faq = _schema_types(blobs)
    plain = re.sub(r"<script.*?</script>", " ", text, flags=re.S | re.I)
    plain = re.sub(r"!\[[^\]]*\]\([^)]+\)|\]\([^)]+\)|[#*_`|>\[\]-]", " ", plain)
    return {"h2": h2, "h3": h3, "tables": tables, "images": images, "links": links,
            "faq_items": max(faq_q, schema_faq), "schema_types": types, "text": plain}


def analyze(content: str, site: str | None = None) -> dict:
    """Return the content metrics for one body (HTML or Markdown)."""
    content = content or ""
    if _is_html(content):
        c = _Collector()
        c.feed(content)
        c.close()
        types, schema_faq = _schema_types(c.jsonld)
        m = {"h2": c.h2, "h3": c.h3, "tables": c.tables, "images": c.images, "links": c.links,
             "faq_items": max(c.faq_heading_questions, c.details, c.faq_class_items, schema_faq),
             "schema_types": types, "text": " ".join(c.text)}
    else:
        m = _md_to_metrics(content)
    host = (site or "").lower().removeprefix("https://").removeprefix("http://").split("/")[0]
    host = host.removeprefix("www.")
    internal = external = 0
    for href in m.pop("links"):
        if href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        h = urlsplit(href).netloc.lower().removeprefix("www.")
        if not h or (host and (h == host or h.endswith("." + host))):
            internal += 1
        else:
            external += 1
    text = m.pop("text")
    words = WORD_RE.findall(text)
    return {"h2_count": len(m["h2"]), "h3_count": len(m["h3"]), "h2_titles": m["h2"], "h3_titles": m["h3"],
            "tables": m["tables"], "faq_items": m["faq_items"], "schema_types": m["schema_types"],
            "images": m["images"], "internal_links": internal, "external_links": external,
            "word_count": len(words), "_text": re.sub(r"\s+", " ", text).lower()}


# ---------------------------------------------------------------- comparison
def compare(before: str, after: str, key_terms: list[str] | None = None, site: str | None = None,
            max_word_drop: float = DEFAULT_MAX_WORD_DROP, override_reason: str | None = None,
            label: str = "", log_path: Path | None = None) -> dict:
    b, a = analyze(before, site), analyze(after, site)
    failures, warnings = [], []
    if a["tables"] < b["tables"]:
        failures.append(f"tables dropped: {b['tables']} -> {a['tables']}")
    if a["faq_items"] < b["faq_items"]:
        failures.append(f"FAQ items dropped: {b['faq_items']} -> {a['faq_items']}")
    lost = sorted(set(b["schema_types"]) - set(a["schema_types"]))
    if lost:
        failures.append(f"schema types removed: {', '.join(lost)}")
    if a["h2_count"] < b["h2_count"]:
        # An H2 demoted to an H3 with the same title keeps its material, so it
        # does not count as a lost section.
        h3_now = {t.lower() for t in a["h3_titles"]}
        h2_now = {t.lower() for t in a["h2_titles"]}
        gone = [t for t in b["h2_titles"] if t.lower() not in h2_now]
        demoted = [t for t in gone if t.lower() in h3_now]
        if a["h2_count"] + len(demoted) < b["h2_count"]:
            missing = [t for t in gone if t not in demoted][:5]
            failures.append(f"H2 sections down: {b['h2_count']} -> {a['h2_count']}"
                            + (f" (missing e.g. {missing})" if missing else ""))
        else:
            warnings.append(f"H2 sections down {b['h2_count']} -> {a['h2_count']} but demoted to H3: {demoted}")
    if b["word_count"]:
        drop = (b["word_count"] - a["word_count"]) / b["word_count"]
        if drop > max_word_drop:
            failures.append(f"word count down {drop:.0%}: {b['word_count']} -> {a['word_count']}"
                            f" (limit {max_word_drop:.0%})")
    for term in key_terms or []:
        t = term.strip().lower()
        if t and t not in a["_text"]:
            failures.append(f"key term missing: {term!r}")
    for k, name in (("h3_count", "H3 count"), ("images", "image count"),
                    ("internal_links", "internal links"), ("external_links", "external links")):
        if a[k] < b[k]:
            warnings.append(f"{name} down: {b[k]} -> {a[k]}")

    reason = (override_reason or os.environ.get(OVERRIDE_ENV, "")).strip()
    status = "PASS" if not failures else ("OVERRIDDEN" if reason else "FAIL")
    if status == "OVERRIDDEN":
        _log_override(label, reason, failures, log_path)
    strip = lambda m: {k: v for k, v in m.items() if not k.startswith("_") and k not in ("h2_titles", "h3_titles")}
    return {"status": status, "passed": status != "FAIL", "label": label, "failures": failures,
            "warnings": warnings, "override_reason": reason if status == "OVERRIDDEN" else "",
            "before": strip(b), "after": strip(a)}


def _log_override(label, reason, failures, log_path=None):
    path = Path(log_path or OVERRIDE_LOG)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as fh:
            fh.write(json.dumps({"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                                 "label": label, "reason": reason, "overridden_failures": failures,
                                 "host": os.uname().nodename}) + "\n")
    except OSError as exc:  # logging must never silently turn an override into a pass
        raise RuntimeError(f"override could not be logged to {path}: {exc}") from exc


def verifier_result(before: str, after: str, *, site: str, label: str, key_terms=None) -> dict:
    """Convenience for blog-refresh verifier checks: one call, one summary line."""
    r = compare(before, after, key_terms=key_terms, site=site, label=label)
    summary = "; ".join(r["failures"]) if r["failures"] else "no content lost"
    if r["status"] == "OVERRIDDEN":
        summary = f"OVERRIDDEN ({r['override_reason']}): {summary}"
    if r["warnings"]:
        summary += " | warnings: " + "; ".join(r["warnings"])
    r["summary"] = summary
    return r


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--before", required=True, help="file with the live (backup) body, HTML or Markdown")
    ap.add_argument("--after", required=True, help="file with the body about to go live")
    ap.add_argument("--key-term", action="append", default=[], help="term that must appear in AFTER")
    ap.add_argument("--site", default="", help="site host, for internal vs external link counts")
    ap.add_argument("--max-word-drop", type=float, default=DEFAULT_MAX_WORD_DROP)
    ap.add_argument("--override-reason", default="")
    ap.add_argument("--label", default="")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        before = Path(args.before).read_text(errors="replace")
        after = Path(args.after).read_text(errors="replace")
    except OSError as exc:
        print(f"seo_content_diff_gate: {exc}", file=sys.stderr)
        return 2
    r = compare(before, after, key_terms=args.key_term, site=args.site, max_word_drop=args.max_word_drop,
                override_reason=args.override_reason, label=args.label or Path(args.after).name)
    if args.json:
        print(json.dumps(r, indent=2))
    else:
        print(f"CONTENT_DIFF_GATE {r['status']} {r['label']}")
        for f in r["failures"]:
            print(f"  FAIL {f}")
        for w in r["warnings"]:
            print(f"  WARN {w}")
        print("  before " + json.dumps(r["before"]))
        print("  after  " + json.dumps(r["after"]))
    return 0 if r["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())

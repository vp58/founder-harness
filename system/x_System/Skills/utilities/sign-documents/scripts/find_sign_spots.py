#!/usr/bin/env python3
"""Find every spot in a PDF that Owner must sign, initial, date or fill, and verify
that a signed copy covers all of them. Fails closed.

Rule sign-every-spot: Verify that every required signature field
assigned to the signer has been completed.

Usage:
  find_sign_spots.py detect ORIGINAL.pdf [--json]
  find_sign_spots.py verify ORIGINAL.pdf SIGNED.pdf [--ack-unattributed]

detect
  Scans every page (pdftotext -bbox-layout). Splits each line into segments on wide
  gaps so two-column signature blocks separate. Groups label segments (By:, Signature:,
  Signed:, Sign here, Authorized Signature, Initials:, Date:, Dated:, Name:, Print Name:,
  Title:) and bare signature rules (a run of underscores) into blocks by column and
  vertical proximity. A block belongs to Owner when any of its segments, or the party
  heading just above it, names Owner, Owner or YourCompany. Prints each spot with
  page, kind (signature, initial, date, name, title), status (blank or prefilled) and a
  suggested stamp position in PDF points (bottom-left origin) for sign_pdf.py.
  Exit 0 when at least one Owner spot was found, 4 when none was found (fail closed:
  read the document and place it by hand, then verify), 5 when a signature, initial or
  date field could not be tied to any party (resolve it, then pass --ack-unattributed).

verify
  For every Owner spot that was blank in ORIGINAL, renders that page of both files and
  checks that new ink landed in the spot (signature or initial: the area on and just
  above the line; date, name, title: the area after the label). Exit 0 only when every
  spot is covered. Exit 3 lists each uncovered spot. Never treat exit 3 as signed.
"""
import argparse
import html
import json
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, asdict
from pathlib import Path

OWNER_RE = re.compile(r"owner|your\s*company", re.I)
LABEL_RE = re.compile(
    r"^\s*(?P<label>authori[sz]ed\s+signature|sign\s+here|signature|signed|by|initials?|"
    r"date\s+signed|dated|date|print(?:ed)?\s+name|name|title)\s*(?::|_{3,})",
    re.I,
)
# A label preceded by a role ("Client Initials:", "YourCompany, Inc. Signature:").
INLINE_LABEL_RE = re.compile(
    r"(?P<pre>.*?)\b(?P<label>authori[sz]ed\s+signature|signature|initials?|date)\s*:\s*(?P<rest>_*\s*)$",
    re.I,
)
UNDERSCORES_RE = re.compile(r"^\s*_{8,}\s*$")
KIND = {
    "authorized signature": "signature", "sign here": "signature", "signature": "signature",
    "signed": "signature", "by": "signature", "initial": "initial", "initials": "initial",
    "date": "date", "dated": "date", "date signed": "date", "name": "name",
    "print name": "name", "printed name": "name", "title": "title",
}
INK_KINDS = {"signature", "initial", "date"}
SEG_GAP = 30.0  # points of horizontal gap that split one text line into two segments


@dataclass
class Seg:
    page: int
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    label_x1: float = 0.0


@dataclass
class Spot:
    page: int
    kind: str
    status: str  # blank | prefilled
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    label_x1: float
    page_h: float
    stamp_x: float = 0.0
    stamp_y: float = 0.0


def _bbox_pages(pdf: Path):
    out = subprocess.run(["pdftotext", "-bbox-layout", str(pdf), "-"], capture_output=True,
                         text=True, check=True).stdout
    pages = []
    for pm in re.finditer(r'<page width="([\d.]+)" height="([\d.]+)">(.*?)</page>', out, re.S):
        h = float(pm.group(2))
        lines = []
        for lm in re.finditer(r"<line [^>]*>(.*?)</line>", pm.group(3), re.S):
            words = [(float(a), float(b), float(c), float(d), html.unescape(t)) for a, b, c, d, t in
                     re.findall(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>',
                                lm.group(1))]
            if words:
                lines.append(words)
        pages.append((h, lines))
    return pages


def _segments(pdf: Path):
    """Yield (page_no, page_h, [Seg]) with lines split on wide gaps."""
    for i, (h, lines) in enumerate(_bbox_pages(pdf), start=1):
        segs = []
        for words in lines:
            words.sort(key=lambda w: w[0])
            cur = [words[0]]
            for w in words[1:]:
                if w[0] - cur[-1][2] > SEG_GAP:
                    segs.append(cur)
                    cur = [w]
                else:
                    cur.append(w)
            segs.append(cur)
        out = []
        for ws in segs:
            text = " ".join(w[4] for w in ws)
            s = Seg(i, text, min(w[0] for w in ws), min(w[1] for w in ws), max(w[2] for w in ws), max(w[3] for w in ws))
            out.append(s)
        yield i, h, out


def _label(seg: Seg):
    m = LABEL_RE.match(seg.text)
    if m:
        key = re.sub(r"\s+", " ", m.group("label").lower())
        return KIND.get(key), seg.text[m.end():].strip(" _:"), m
    m = INLINE_LABEL_RE.match(seg.text)
    if m and m.group("pre").strip():
        key = re.sub(r"\s+", " ", m.group("label").lower())
        return KIND.get(key), "", m
    if UNDERSCORES_RE.match(seg.text):
        return "signature", "", None
    return None, None, None


def _same_col(a: Seg, b: Seg) -> bool:
    return min(a.x1, b.x1) - max(a.x0, b.x0) > -10 or abs(a.x0 - b.x0) < 40


def detect(pdf: Path):
    spots, unattributed = [], []
    for page, h, segs in _segments(pdf):
        fields = []
        for s in segs:
            kind, value, m = _label(s)
            if kind:
                fields.append((s, kind, value, m))
        used = set()
        for idx, (s, kind, value, m) in enumerate(fields):
            if idx in used:
                continue
            # grow a block: fields in the same column, each within 45pt of the previous
            block = [idx]
            used.add(idx)
            changed = True
            while changed:
                changed = False
                for j, (t, *_rest) in enumerate(fields):
                    if j in used:
                        continue
                    if any(_same_col(fields[k][0], t) and abs(fields[k][0].y0 - t.y0) <= 45 for k in block):
                        block.append(j)
                        used.add(j)
                        changed = True
            # split a chained block wherever a field kind repeats (stacked party blocks)
            block.sort(key=lambda k: (fields[k][0].y0, fields[k][0].x0))
            subs, cur, seen = [], [], set()
            for k in block:
                kd = fields[k][1]
                if kd in seen:
                    subs.append(cur)
                    cur, seen = [], set()
                cur.append(k)
                seen.add(kd)
            subs.append(cur)
            prev_bottom = None
            for sub in subs:
                _attribute(sub, fields, segs, h, page, prev_bottom, spots, unattributed)
                prev_bottom = max(fields[k][0].y1 for k in sub)
    return spots, unattributed


def _attribute(sub, fields, segs, h, page, prev_bottom, spots, unattributed):
    bsegs = [fields[k][0] for k in sub]
    top = min(b.y0 for b in bsegs)
    bottom = max(b.y1 for b in bsegs)
    has_name = any(fields[k][1] == "name" for k in sub)
    lo = top - 80 if prev_bottom is None else max(top - 80, prev_bottom + 1)
    hi = bottom if has_name else bottom + 40
    ctx = [c for c in segs if any(_same_col(c, b) for b in bsegs) and lo <= c.y0 <= hi]
    owner_texts = [c.text for c in ctx if OWNER_RE.search(c.text)]
    other_party = [c.text for c in ctx if re.match(r"^\s*(print(ed)?\s+)?name\s*:\s*\S", c.text, re.I)
                   and not OWNER_RE.search(c.text)]
    for k in sub:
        s, kind, value, m = fields[k]
        pre = (m.group("pre") or "").strip() if m is not None and "pre" in m.groupdict() else ""
        inline_owner = bool(pre) and bool(OWNER_RE.search(pre))
        if pre and not inline_owner:
            continue  # a role-prefixed field for another party ("CompanyB Initials:")
        is_owner = bool(inline_owner) or (bool(owner_texts) and not other_party)
        if m is not None and m.end() <= len(s.text):
            # x of the end of the label: estimate from character share of the segment width
            frac = m.end() / max(1, len(s.text))
            label_x1 = s.x0 + (s.x1 - s.x0) * frac if value else s.x0 + (s.x1 - s.x0) * min(frac, 0.25)
        else:
            label_x1 = s.x0
        status = "prefilled" if value else "blank"
        spot = Spot(page, kind, status, s.text, s.x0, s.y0, s.x1, s.y1, label_x1, h)
        if kind in ("signature", "initial"):
            spot.stamp_x = round(label_x1 + 6, 1)
            spot.stamp_y = round(h - s.y1 + 2, 1)
        elif kind == "date":
            spot.stamp_x = round(label_x1 + 4, 1)
            spot.stamp_y = round(h - s.y1 + 2.5, 1)
        if is_owner:
            spots.append(spot)
        elif not owner_texts and not other_party and kind in INK_KINDS:
            unattributed.append(spot)


def _render_gray(pdf: Path, page: int, dpi: int, tmp: Path, tag: str):
    from PIL import Image
    prefix = tmp / f"{tag}-p{page}"
    subprocess.run(["pdftoppm", "-r", str(dpi), "-f", str(page), "-l", str(page), "-gray", "-png",
                    "-singlefile", str(pdf), str(prefix)], check=True)
    return Image.open(prefix.with_suffix(".png")).convert("L")


def _dark(img, box) -> int:
    crop = img.crop(tuple(int(round(v)) for v in box))
    return sum(1 for p in crop.tobytes() if p < 110)


def ink_region(spot: Spot, scale: float):
    if spot.kind in ("signature", "initial"):
        x0, x1 = spot.x0 - 4, max(spot.x1, spot.x0 + 160) + 4
        y0, y1 = spot.y0 - 60, spot.y1 + 4
    else:
        x0, x1 = spot.label_x1 + 1, max(spot.x1, spot.label_x1 + 90) + 6
        y0, y1 = spot.y0 - 4, spot.y1 + 4
    return (x0 * scale, max(0, y0) * scale, x1 * scale, y1 * scale)


def verify(original: Path, signed: Path, ack_unattributed: bool = False, dpi: int = 72, min_ink: int = 12):
    spots, unattributed = detect(original)
    problems = []
    if not spots:
        problems.append("no spot for Owner found in the original; place by hand and check the screenshots")
    if unattributed and not ack_unattributed:
        for u in unattributed:
            problems.append(f"p{u.page} {u.kind} field not tied to any party: {u.text!r}")
    todo = [s for s in spots if s.status == "blank"]
    covered = []
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        cache = {}
        scale = dpi / 72.0
        for s in todo:
            if s.page not in cache:
                cache[s.page] = (_render_gray(original, s.page, dpi, tmp, "o"), _render_gray(signed, s.page, dpi, tmp, "s"))
            o, n = cache[s.page]
            box = ink_region(s, scale)
            gain = _dark(n, box) - _dark(o, box)
            if gain >= min_ink:
                covered.append((s, gain))
            else:
                problems.append(f"p{s.page} {s.kind} still blank: {s.text!r} (ink gain {gain})")
    return spots, unattributed, covered, problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("detect")
    d.add_argument("pdf")
    d.add_argument("--json", action="store_true")
    v = sub.add_parser("verify")
    v.add_argument("original")
    v.add_argument("signed")
    v.add_argument("--ack-unattributed", action="store_true")
    args = ap.parse_args()

    if args.cmd == "detect":
        spots, unattributed = detect(Path(args.pdf))
        if args.json:
            print(json.dumps({"spots": [asdict(s) for s in spots],
                              "unattributed": [asdict(u) for u in unattributed]}, indent=2))
        else:
            for s in spots:
                hint = f"  stamp at X={s.stamp_x} Y={s.stamp_y}" if s.status == "blank" and s.stamp_x else ""
                print(f"OWNER p{s.page} {s.kind:9} {s.status:9} {s.text!r}{hint}")
            for u in unattributed:
                print(f"UNATTRIBUTED p{u.page} {u.kind} {u.text!r}")
            print(f"total Owner spots: {len(spots)} ({sum(1 for s in spots if s.status == 'blank')} blank)")
        if not spots:
            return 4
        return 5 if unattributed else 0

    spots, unattributed, covered, problems = verify(Path(args.original), Path(args.signed), args.ack_unattributed)
    for s, gain in covered:
        print(f"OK p{s.page} {s.kind} {s.text!r} (ink gain {gain})")
    for s in spots:
        if s.status == "prefilled":
            print(f"PREFILLED p{s.page} {s.kind} {s.text!r}")
    if problems:
        for p in problems:
            print(f"FAIL {p}", file=sys.stderr)
        print("NOT FULLY SIGNED: do not call this document signed", file=sys.stderr)
        return 3
    print(f"ALL SPOTS SIGNED: {len(covered)} blank spot(s) filled, {len(spots)} Owner field(s) total")
    return 0


if __name__ == "__main__":
    sys.exit(main())

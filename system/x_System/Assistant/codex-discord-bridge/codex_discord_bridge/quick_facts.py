"""Narrow, read-only proofs. No fuzzy matching or user-supplied paths."""
from pathlib import Path
import re

_ROLES = {"dad":"father", "mum":"mother", "mom":"mother", "father":"father",
          "mother":"mother", "brother":"brother", "sister":"sister"}
_RELATION = re.compile(
    r"(?i)\s*(?:who is|who['’]s|what is|what['’]s) my "
    r"(dad|mom|mum|father|mother|brother|sister)(?:['’]s name)?\s*[?.!]*\s*"
)
_NAME = r"[A-Z][a-zA-Z'’-]+(?: [A-Z][a-zA-Z'’-]+){1,3}"


def _text(path: Path):
    if path.resolve() != path or not path.is_file() or path.stat().st_size > 512000:
        return ""
    return path.read_text()


def relative(workspace, content):
    """None = unrelated; empty = specific question without an unambiguous proof."""
    match = _RELATION.fullmatch(content)
    if not match:
        return None
    role = _ROLES[match[1].lower()]
    context = _text(workspace / "x_System/Assistant/USER.md")
    blocks = re.findall(r"(?ms)^## Family\n+### Immediate\n(.*?)(?=^#|\Z)", context)
    if len(blocks) != 1:
        return ""
    entries = [line for line in blocks[0].splitlines()
               if re.search(rf"(?i)\b{role}\b", line)]
    if len(entries) != 1:
        return ""
    entry = re.match(rf"^- \*\*\[\[({_NAME})\]\]\*\*(?: \([^()]+\))? -- {role.title()}\.", entries[0])
    if not entry:
        return ""
    name = entry[1]
    base = workspace / "Atlas/People"
    files = [p for p in base.glob("*/*.md") if p.stem.casefold() == name.casefold()]
    if len(files) != 1 or files[0].parent != base / "Personal":
        return ""
    profile = _text(files[0])
    intro = re.split(r"(?m)^## ", profile, maxsplit=1)[0]
    if len(re.findall(r"(?m)^# ", profile)) != 1:
        return ""
    if not re.search(rf"(?m)^# {re.escape(name)}\n+{role.title()}\.(?:\s|$)", intro):
        return ""
    return name


def confirmed_place(workspace, rows):
    """Require a current profile summary and a corroborating statement.
    A trip or past move alone can never establish a location.
    """
    if len(rows) != 1:
        return None
    ref, sentence, place = rows[0]
    if not place or not re.fullmatch(r"[A-Z][a-z]+(?: [A-Z][a-z]+){0,2}, [A-Z][a-z]+(?: [A-Z][a-z]+){0,2}", place):
        return None
    file, number = ref.rsplit(":", 1)
    path = workspace / file
    if path.parent not in (workspace / "Atlas/People/Work", workspace / "Atlas/People/Personal"):
        return None
    text = _text(path)
    lines = text.splitlines()
    n = int(number)
    if not 1 <= n <= min(30, len(lines)) or sentence not in lines[n-1]:
        return None
    if not re.fullmatch(r"(?:Based in|Currently based in|Lives in|Resides in) " + re.escape(place) + r"\.", sentence):
        return None
    headings = [s for s in lines if s.startswith("# ")]
    if headings not in ([f"# {path.stem}"], [f"# [[{path.stem}]]"]):
        return None
    if any(s.startswith("##") and s not in ("## Role","## Overview","## Summary") for s in lines[:n]):
        return None
    if re.search(r"(?i)\b(?:no longer|moved away|moved out|relocated|now lives|now based|moving to|moved back|former residence)\b", text):
        return None
    city = re.escape(place.split(",")[0])
    first = re.escape(path.stem.split()[0])
    # Require a second, present-tense residence statement about the same
    # person, not an event, a former move, or a workplace in the city.
    evidence = False
    for i, line in enumerate(lines, 1):
        claims = re.findall(r"(?i)\b(?:based in|lives in|resides in|location:)\s", line)
        if len(claims) > 1:
            return None
        if i == n:
            continue
        if claims:
            if not re.search(rf"\b(?:lives|resides) in {city}(?:, {re.escape(place.split(', ')[1])})?\.(?:\s|$)", line):
                return None
            if re.search(r"(?i)\b(?:if|never|rumor|maybe|might|would|could|planned|visit|trip|previously|formerly|denied)\b|[?`]", line):
                return None
            # A short copular clause may connect the subject to "and lives".
            # No intervening proper names or pronoun changes.
            subject = rf"\b{first}(?: {re.escape(path.stem.split()[-1])})?"
            clause = r"(?: is(?: (?:[a-z]+|[A-Z]{2,4})){1,6} and)?"
            if re.search(subject + clause + rf" (?:lives|resides) in {city}\b", line):
                evidence = True
    return place if evidence else None

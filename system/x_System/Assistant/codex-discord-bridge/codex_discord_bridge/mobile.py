"""Mobile Discord presentation. Operates on scrubbed prose, not attachment markers."""
import re


STYLE = (
    "Write for Discord on a phone. Lead with the answer. Use short paragraphs, "
    "simple bullets and occasional short bold headings. No Markdown tables, pipe "
    "columns, ASCII dividers, decorative symbols or wiki-style brackets. Compare "
    "items in a list with labels and values instead. Preserve required links, "
    "file markers, code and exact drafts; put literal table syntax in a fenced "
    "code block only when the user needs it verbatim. "
)


def _row(line):
    """Split table cells without splitting inline code or escaped pipes."""
    s = line.strip()
    if "|" not in s or line.startswith(("    ", "\t")) or s.startswith(">"):
        return []
    cells = []
    start = 1 if s.startswith("|") else 0
    ticks = 0
    for match in _TOKENS.finditer(s, start):
        token = match[0]
        if token.startswith("`"):
            if not ticks:
                ticks = len(token)
            elif ticks == len(token):
                ticks = 0
        elif token == "|" and not ticks:
            cells.append(s[start:match.start()].strip())
            start = match.end()
    if start < len(s):
        cells.append(s[start:].strip())
    return cells if not ticks and len(cells) >= 2 else []


_TOKENS = re.compile(r"\\.|`+|\|")


def _bold(text):
    return text if "**" in text else f"**{text}**"


def _list(headers, rows):
    if len(headers) == 2:
        if any(headers):
            yield _bold(" / ".join(h for h in headers if h))
        for label, value in rows:
            yield f"- {_bold(label or 'Unspecified')}: {value or '\u2014'}"
    else:
        for i, row in enumerate(rows):
            if i:
                yield ""
            label = row[0] or "Unspecified"
            yield _bold(f"{headers[0]}: {label}" if headers[0] else label)
            for field, value in zip(headers[1:], row[1:]):
                yield f"- {field or 'Value'}: {value or '\u2014'}"


def mobile_lists(text):
    if "|" not in text:
        return text
    lines = text.split("\n")
    out = []
    i = 0
    fence = None
    while i < len(lines):
        line = lines[i]
        marker = re.match(r"^\s*(`{3,}|~{3,})", line)
        if marker or fence:
            if not fence:
                fence = marker[1]
            elif marker and marker[1].startswith(fence) and not line[marker.end():].strip():
                fence = None
            out.append(line)
            i += 1
            continue
        if i + 2 < len(lines) and "|" in line and "-" in lines[i+1]:
            headers = _row(line)
            rule = _row(lines[i+1])
            if (headers and len(headers) == len(rule) and sum(map(len, headers)) <= 300
                    and all(re.fullmatch(r":?-{3,}:?", cell) for cell in rule)):
                j = i + 2
                rows = []
                while j < len(lines):
                    cells = _row(lines[j])
                    if len(cells) != len(headers):
                        break
                    rows.append(cells)
                    j += 1
                if rows:
                    out.extend(_list(headers, rows))
                    i = j
                    continue
        out.append(line)
        i += 1
    return "\n".join(out)

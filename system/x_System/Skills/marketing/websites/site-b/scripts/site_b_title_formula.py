"""site-b alternatives SEO title formula.

Title = "{N} Best {Tool} Alternatives", plus ONE modifier only when Ahrefs shows
real US searches for that modifier on that tool. With no evidence the title is
the plain formula. The modifier can never be defaulted ("for Small Business",
"for Small Teams", or "& Competitors" must each be supported by search evidence).

Evidence = Ahrefs keywords-explorer/matching-terms for "{tool} alternatives":
sum the volumes of every matching term that contains all of the modifier's
content words. The sum must reach MIN_MODIFIER_VOLUME.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

MIN_MODIFIER_VOLUME = 50
MAX_TITLE_CHARS = 60
STOP = {"for", "and", "the", "a", "an", "of", "with", "incl", "incl.", "&", "to", "paid", "or"}
SUFFIX_RE = re.compile(r"^(\d{1,2}) Best (.+?) Alternatives(.*)$")


def modifier_words(modifier: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", modifier.lower().replace("competitors", "competitors"))
    return [w for w in words if w not in STOP]


def modifier_volume(modifier: str, terms: list[dict]) -> int:
    words = modifier_words(modifier)
    if not words:
        return 0
    total = 0
    for t in terms:
        kw = (t.get("keyword") or "").lower()
        if all(re.search(r"\b" + re.escape(w), kw) for w in words):
            total += int(t.get("volume") or 0)
    return total


def build_title(n: int, tool: str, terms: list[dict], modifier: str | None = None) -> tuple[str, int]:
    """Return (title, evidenced_volume). Falls back to the plain formula unless
    the proposed modifier is backed by >= MIN_MODIFIER_VOLUME searches."""
    plain = f"{n} Best {tool} Alternatives"
    if modifier:
        vol = modifier_volume(modifier, terms)
        sep = "" if modifier.startswith((",", " ")) else " "
        candidate = f"{plain}{sep}{modifier}"
        if vol >= MIN_MODIFIER_VOLUME and len(candidate) <= MAX_TITLE_CHARS:
            return candidate, vol
    return plain, 0


def fetch_terms(tool: str) -> list[dict]:
    sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "utilities/api/ahrefs-api/scripts"))
    import ahrefs_client
    data = ahrefs_client.call("keywords-explorer/matching-terms",
                              {"keywords": f"{tool.lower()} alternatives", "country": "us",
                               "select": "keyword,volume", "limit": "40", "order_by": "volume:desc"},
                              note="site-b-title-formula")
    return data.get("keywords", [])


def check_title(title: str, terms: list[dict] | None) -> tuple[bool, str]:
    """Verifier hook. Plain formula always passes. A modifier passes only with
    Ahrefs evidence; terms=None (Ahrefs unavailable) fails a modified title closed."""
    m = SUFFIX_RE.match(title.strip())
    if not m:
        return False, "title does not follow '{N} Best {Tool} Alternatives'"
    if len(title.strip()) > MAX_TITLE_CHARS:
        return False, f"title over {MAX_TITLE_CHARS} chars"
    mod = m.group(3).strip()
    if not mod:
        return True, "plain formula"
    if terms is None:
        return False, f"modifier '{mod}' has no Ahrefs evidence (Ahrefs unavailable)"
    vol = modifier_volume(mod, terms)
    if vol < MIN_MODIFIER_VOLUME:
        return False, f"modifier '{mod}' has {vol} searches/mo, needs {MIN_MODIFIER_VOLUME}"
    return True, f"modifier '{mod}' evidenced at {vol}/mo"

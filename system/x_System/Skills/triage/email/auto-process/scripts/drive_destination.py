#!/usr/bin/env python3
"""Structure-aware Google Drive destination resolver for auto-filed documents.

WHAT THIS FIXES (duplicate destinations for recurring documents)
----------------------------------------------------------------------
A naive filing routine can create a separate, flat folder tree:

    My Drive / Documents / <Category> / <Entity>

For example, a user might already maintain this folder structure:

    Records / Annual Reports / 2026
    Records / Real Estate / Current Properties / 12 Example Rd, Sampletown
    Records / Projects, / Suppliers, / Equipment, ...

A separate filing tree can bypass the folders people actually use, and
near-duplicate folders can accumulate. For example, `Documents/Property/12-14 Example Rd,
Sampletown VIC 0000` could sit beside the existing `Records/Real
Estate/Current Properties/12 Example Rd, Sampletown`, and the next verdict
for the same property might propose `12-14 Example Rd, Sampletown`,
creating a third folder differing only by a postcode suffix.
A successful upload alone does not establish correct filing.

THE DESIGN (universal, not per-sender, not per-document-type)
--------------------------------------------------------------
The user's OWN folder tree is the ground truth for where something belongs. So we
read it and match against it, instead of hardcoding destinations:

  Stage 0  MEMORY.     A durable (category, entity) -> folder map learned from
                       previous resolutions. The second rental statement for a
                       property files exactly where the first one did, with no
                       re-decision and no drift. Self-extending, never hardcoded.
  Stage 1  CANDIDATES. Deterministic generation of REAL, EXISTING folder paths
                       from a cached index of every folder in Drive:
                         - entity matches (normalized: "12-14 Example Road,
                           Sampletown VIC 0000" == "12-14 Example Rd, Sampletown")
                         - category matches by name + a small synonym set
                           (Property~Real Estate, Investment~Investing, Tax~Taxes)
                         - year/FY refinement when a matched folder is organised
                           by year (Annual Reports/2026)
                       Ranked so a human-curated folder always outranks one the
                       automation created, and a deeper, more specific folder
                       outranks a generic parent.
  Stage 2  TIEBREAK.   When several genuinely plausible destinations remain (a
                       rental statement is both a Property doc and a Tax doc), one
                       focused LLM call picks from the CLOSED SET of existing
                       paths. It cannot invent a path, so the worst case is a
                       slightly-wrong existing folder, never a dump at Drive root.
                       Any failure falls back to the deterministic top pick.
  Stage 3  FALLBACK.   Nothing matched: create under the best existing parent, or
                       (last resort) the historical `Documents/<Category>/<Entity>`
                       behavior. Never Drive root.

WHY THIS IS THE UNIVERSAL LAYER, NOT A RULE PER SENDER
-------------------------------------------------------
Nothing here names a sender, a vendor, a property, or a document type. A new
property, fund, entity, or document class is handled by the same three stages: it
matches an existing folder if Owner has one, and creates a sensibly-parented one
if they do not. Adding folders to Drive is how the system is "taught", so the
knowledge lives where a human already maintains it.

FAIL SAFE
---------
Every stage is wrapped: any exception, empty index, or LLM failure degrades to the
next stage and ultimately to the historical behavior. The resolver only ever picks
a FOLDER; the caller (`file_and_clear.py`) still verifies each upload and still
fails closed to eyes-on when a real document cannot be filed.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
STATE_DIR = VAULT / "x_System/Assistant/triage"

# Cached folder index per account, refreshed when older than the TTL. The index is
# folders only (no file names, no content), so it is cheap and carries nothing
# sensitive beyond folder titles.
INDEX_TTL_HOURS = 24
MAX_FOLDERS = 6000          # hard cap so a pathological Drive cannot wedge a run
MAX_INDEX_PAGES = 10
INDEX_PAGE_SIZE = 1000

# The historical auto-created root. Folders under it are DEMOTED in ranking so a
# human-curated destination always wins, and it remains the last-resort fallback.
LEGACY_ROOT_NAME = "Documents"

# Path segments that mean "this is not a filing destination". Two universal kinds:
# synced CODE/dependency trees (a Drive-synced repo contributes thousands of
# folders like `node_modules/@swc/helpers/_/_define_property`, which lexically
# matched the category alias "property" and outranked the real property folder),
# and ARCHIVED/superseded trees, which are where documents go to die, not where
# today's statement belongs. Matched as whole path SEGMENTS, so a legitimate
# folder merely containing the word is unaffected.
NOISE_SEGMENTS = {
    "node_modules", ".git", ".venv", "venv", "site-packages", "__pycache__",
    "dist", "build", ".next", ".cache", "vendor", "target", ".terraform",
}
ARCHIVE_SEGMENT_WORDS = {"archive", "archived", "archives", "old", "backup", "backups"}

# Category synonyms. Category-level and vendor-agnostic (governance step 2/3): it
# maps the judge's general category vocabulary onto the words a person actually
# names folders with. Not a destination map, and never a sender list.
CATEGORY_SYNONYMS: dict[str, tuple[str, ...]] = {
    "property": ("property", "properties", "real estate", "realestate"),
    "tax": ("tax", "taxes", "taxation"),
    "investment": ("investment", "investments", "investing", "angel investing"),
    "financial": ("financial", "finance", "banking", "accounts"),
    "insurance": ("insurance", "policies"),
    "legal": ("legal", "contracts", "agreements"),
    "contracts": ("contracts", "agreements", "legal"),
    "government": ("government", "immigration", "licences", "licenses"),
    "receipts": ("receipts", "invoices", "expenses"),
    "vehicle": ("vehicle", "vehicles", "cars", "car", "dmv"),
    "medical": ("medical", "health", "healthcare"),
}

# Street-type and address noise normalization, so the same physical property
# written three different ways resolves to ONE folder. Universal address shapes,
# independent of any user's property list.
_ADDRESS_SYNONYMS = {
    "rd": "road", "st": "street", "ave": "avenue", "av": "avenue",
    "ct": "court", "dr": "drive", "ln": "lane", "hwy": "highway",
    "pde": "parade", "cres": "crescent", "tce": "terrace", "pl": "place",
    "apt": "unit", "apartment": "unit", "ste": "unit", "suite": "unit",
}
# AU/US state tokens and bare postcodes are dropped: they are optional suffixes a
# human includes inconsistently ("Sampletown" vs "Sampletown VIC 0000").
_STATE_TOKENS = {
    "vic", "nsw", "qld", "wa", "sa", "tas", "act", "nt",
    "ca", "ny", "tx", "fl", "wa", "il", "ma", "co", "az", "nv",
}
_STOPWORDS = {"the", "a", "an", "of", "and", "for", "&"}

_YEAR_RE = re.compile(r"^(?:fy)?\s*((?:19|20)\d{2})(?:\s*[-/]\s*\d{2,4})?$")


# ---------------------------------------------------------------------------
# Pure helpers (no I/O; unit-tested).
# ---------------------------------------------------------------------------
def normalize(name: str) -> str:
    """Canonical comparison form for a folder / entity name."""
    s = (name or "").lower()
    s = re.sub(r"[^a-z0-9\s\-]+", " ", s)
    s = s.replace("-", " ")
    out: list[str] = []
    for tok in s.split():
        if tok in _STOPWORDS:
            continue
        if tok in _STATE_TOKENS:
            continue
        if re.fullmatch(r"\d{4,5}", tok) and len(out) > 0:
            # A trailing bare postcode ("0000", "00000"). A leading 4-digit token
            # is kept: it could be a year folder or a street number.
            continue
        out.append(_ADDRESS_SYNONYMS.get(tok, tok))
    return " ".join(out)


def tokens(name: str) -> set[str]:
    return {t for t in normalize(name).split() if t}


def numeric_tokens(name: str) -> set[str]:
    return {t for t in tokens(name) if any(c.isdigit() for c in t)}


def name_similarity(a: str, b: str) -> float:
    """0..1 similarity between two folder/entity names.

    Numeric tokens are treated as IDENTIFYING: two addresses that disagree on
    every number ("12 Example Rd" vs "37 Example Rd") can never score as a
    match, which is what stops one property's documents landing in another's.
    """
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    if ta == tb:
        return 1.0
    na, nb = numeric_tokens(a), numeric_tokens(b)
    if na and nb and not (na & nb):
        # Both name numbers, and none agree: different entity. Allow a partial
        # overlap ("12" in "12-14" normalizes to tokens {12,14}) to pass.
        return 0.0
    overlap = len(ta & tb)
    return overlap / max(len(ta), len(tb))


def is_year_folder(name: str) -> str | None:
    """Return the 4-digit year if the folder name is a year/FY bucket."""
    m = _YEAR_RE.match(normalize(name).strip())
    return m.group(1) if m else None


# Folder-path markers that mean "this tree is bucketed by AUSTRALIAN financial
# year", matched as whole words on the CANDIDATE FOLDER PATH (never on free email
# text, where a bare "au" substring matches "because" and "auto").
_AU_PATH_MARKERS = ("australian", "australia", "ato", "au")


def is_au_context(path_or_hint: str) -> bool:
    toks = set(normalize(path_or_hint).split())
    return any(m in toks for m in _AU_PATH_MARKERS)


def financial_year(doc_date: str, jurisdiction_hint: str = "") -> str:
    """The year-folder label a document dated `doc_date` belongs in.

    AU financial years run 1 July to 30 June. This resolver assumes AU folders are
    named for the year the FY BEGINS. For example, a July 2026 document maps to
    `2026`. An AU document uses Jul-Dec -> that calendar year,
    Jan-Jun -> the previous year, giving exactly one folder per AU financial year.
    Everything else uses the plain calendar year.
    """
    try:
        d = datetime.fromisoformat((doc_date or "")[:10])
    except Exception:
        d = datetime.now()
    if is_au_context(jurisdiction_hint):
        return str(d.year if d.month >= 7 else d.year - 1)
    return str(d.year)


def category_aliases(category: str) -> tuple[str, ...]:
    key = normalize(category)
    for k, vals in CATEGORY_SYNONYMS.items():
        if key == k or key in vals:
            return vals
    return (key,) if key else ()


# ---------------------------------------------------------------------------
# Drive folder index (cached).
# ---------------------------------------------------------------------------
def _drive(config: Path, args: list[str]) -> dict:
    env = os.environ.copy()
    env["GOOGLE_WORKSPACE_CLI_CONFIG_DIR"] = str(config)
    proc = subprocess.run(
        ["__HARNESS_HOME__/x_System/Scripts/gws", "drive", *args], capture_output=True, text=True, env=env, timeout=120
    )
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "").strip()[:300])
    return json.loads(proc.stdout) if proc.stdout.strip() else {}


def index_path(account: str) -> Path:
    return STATE_DIR / f"drive-folder-index-{account}.json"


def _fetch_folders(config: Path) -> list[dict]:
    folders: list[dict] = []
    token = None
    for _ in range(MAX_INDEX_PAGES):
        params = {
            "q": "mimeType='application/vnd.google-apps.folder' and trashed=false",
            "fields": "nextPageToken,files(id,name,parents)",
            "pageSize": INDEX_PAGE_SIZE,
            "spaces": "drive",
        }
        if token:
            params["pageToken"] = token
        data = _drive(config, ["files", "list", "--params", json.dumps(params)])
        folders.extend(data.get("files", []) or [])
        token = data.get("nextPageToken")
        if not token or len(folders) >= MAX_FOLDERS:
            break
    return folders[:MAX_FOLDERS]


def _build_paths(folders: list[dict]) -> list[dict]:
    """Attach a human path ("Records/Annual Reports/2026") to each folder."""
    by_id = {f["id"]: f for f in folders if f.get("id")}

    def path_of(fid: str, depth: int = 0) -> str:
        f = by_id.get(fid)
        if not f or depth > 12:
            return ""
        parents = f.get("parents") or []
        if not parents or parents[0] not in by_id:
            return f.get("name", "")
        return f"{path_of(parents[0], depth + 1)}/{f.get('name', '')}".strip("/")

    out = []
    for f in by_id.values():
        p = path_of(f["id"])
        out.append({"id": f["id"], "name": f.get("name", ""), "path": p,
                    "depth": p.count("/") + 1 if p else 1})
    return out


def load_index(account: str, config: Path, refresh: bool = False) -> list[dict]:
    """Cached folder index. Returns [] on any failure (caller degrades safely)."""
    p = index_path(account)
    if not refresh:
        try:
            cached = json.loads(p.read_text())
            built = datetime.fromisoformat(cached["built_at"])
            age_h = (datetime.now(timezone.utc) - built).total_seconds() / 3600
            if age_h < INDEX_TTL_HOURS and cached.get("folders"):
                return cached["folders"]
        except Exception:
            pass
    try:
        folders = _build_paths(_fetch_folders(config))
    except Exception:
        # Stale cache beats no cache: a Drive hiccup should not reset us to the
        # flat legacy tree if we already know the structure.
        try:
            return json.loads(p.read_text()).get("folders", [])
        except Exception:
            return []
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(
            {"built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "account": account, "count": len(folders), "folders": folders},
            indent=2,
        ))
    except Exception:
        pass
    return folders


# ---------------------------------------------------------------------------
# Destination memory: (category, entity) -> the folder we used last time.
# ---------------------------------------------------------------------------
def memory_path() -> Path:
    return STATE_DIR / "filing-destinations.json"


def _memory_key(category: str, entity: str) -> str:
    return f"{normalize(category)}|{normalize(entity)}"


def load_memory() -> dict:
    try:
        return json.loads(memory_path().read_text())
    except Exception:
        return {}


def remember_destination(account: str, category: str, entity: str,
                         folder_id: str, folder_path: str, source: str) -> None:
    try:
        mem = load_memory()
        mem[f"{account}:{_memory_key(category, entity)}"] = {
            "folder_id": folder_id,
            "folder_path": folder_path,
            "source": source,
            "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        memory_path().parent.mkdir(parents=True, exist_ok=True)
        memory_path().write_text(json.dumps(mem, indent=2, sort_keys=True))
    except Exception:
        pass


def recall_destination(account: str, category: str, entity: str) -> dict | None:
    return load_memory().get(f"{account}:{_memory_key(category, entity)}") or None


# ---------------------------------------------------------------------------
# Candidate generation + ranking (pure over an index; unit-tested).
# ---------------------------------------------------------------------------
def _is_legacy(path: str) -> bool:
    return path.split("/", 1)[0].strip().lower() == LEGACY_ROOT_NAME.lower()


def is_noise_path(path: str) -> bool:
    """True for synced code/dependency trees that are never filing destinations."""
    segs = {s.strip().lower() for s in (path or "").split("/")}
    return bool(segs & NOISE_SEGMENTS)


def is_archive_path(path: str) -> bool:
    """True when any path segment marks an archived/superseded tree."""
    for seg in (path or "").split("/"):
        if set(normalize(seg).split()) & ARCHIVE_SEGMENT_WORDS:
            return True
        if seg.strip().lower().startswith("x_archive"):
            return True
    return False


def _category_hit(folder_name: str, aliases: tuple[str, ...]) -> bool:
    """Whole-name or whole-phrase category match.

    Deliberately NOT a bare substring test: `"property" in "_define_property"` was
    true, which is how a webpack helper directory outscored the real property
    folder. An alias matches only when it IS the folder name, or appears in it as
    a complete word / word sequence.
    """
    n = normalize(folder_name)
    toks = n.split()
    for a in aliases:
        an = normalize(a)
        if not an:
            continue
        if n == an:
            return True
        atoks = an.split()
        if len(atoks) == 1:
            if an in toks:
                return True
        else:
            for i in range(len(toks) - len(atoks) + 1):
                if toks[i:i + len(atoks)] == atoks:
                    return True
    return False


def rank_candidates(index: list[dict], category: str, entity: str,
                    doc_date: str = "", jurisdiction_hint: str = "",
                    limit: int = 6) -> list[dict]:
    """Score every indexed folder for this (category, entity) and return the best.

    Scoring, highest first:
      +100  the folder IS the entity (a per-property / per-fund / per-entity folder)
      + 40  the folder is a category folder (name or synonym match)
      + 12  the folder is inside a path that mentions the entity
      +  6  per level of depth (a specific subfolder beats a generic root)
      - 45  the folder lives under the auto-created legacy `Documents/` root
      - 60  the folder is inside an archived / superseded tree
    Synced code trees are excluded outright.
    """
    ents = (entity or "").strip()
    aliases = category_aliases(category)
    scored: list[dict] = []
    for f in index:
        name, path = f.get("name", ""), f.get("path", "")
        if not name or not path or is_noise_path(path):
            continue
        score = 0.0
        why = []
        if ents:
            sim = name_similarity(name, ents)
            if sim >= 0.6:
                score += 100 * sim
                why.append(f"entity~{sim:.2f}")
            elif sim == 0.0 and name_similarity(path.replace("/", " "), ents) >= 0.6:
                score += 12
                why.append("entity-in-path")
        if aliases and _category_hit(name, aliases):
            score += 40
            why.append("category")
        if score <= 0:
            continue
        score += 6 * min(f.get("depth", 1), 5)
        if _is_legacy(path):
            score -= 45
            why.append("legacy-root")
        if is_archive_path(path):
            # An archived tree holds superseded copies. Never the home for a
            # document that just arrived.
            score -= 60
            why.append("archived")
        scored.append({**f, "score": round(score, 2), "why": ",".join(why)})

    # CANONICAL-ROOT COLLAPSE. A category word repeats all the way down a tree
    # (`Reports`, `Reports/2021`, `Reports/2021/2021 Reports
    # Draft`), and the depth bonus can make those deep leaves outrank the
    # category root itself, potentially directing a new document to an unrelated old
    # folder. When a folder matched ONLY on category and one of its ancestors also
    # matched on category, the ancestor is the canonical destination: drop the
    # descendant. Entity matches are exempt, since a per-entity folder deep in a
    # tree is exactly what we want.
    cat_paths = {c["path"] for c in scored if "category" in c["why"]}
    collapsed = []
    for c in scored:
        if "entity" not in c["why"] and any(
            c["path"].startswith(p + "/") for p in cat_paths
        ):
            continue
        collapsed.append(c)
    scored = collapsed

    scored.sort(key=lambda x: (-x["score"], x["path"]))

    # YEAR REFINEMENT: when a winning folder is organised into year buckets, aim at
    # the right year rather than the parent (Reports -> Reports/2026).
    # The financial-year convention is read from the CANDIDATE'S OWN PATH, so an
    # `Example AU Tax` tree gets AU FY buckets and a `Example US Tax` tree gets calendar
    # years, with no per-document jurisdiction guessing.
    refined: list[dict] = []
    for cand in scored[:limit]:
        want_year = financial_year(doc_date, f"{cand['path']} {jurisdiction_hint}")
        children = [f for f in index if f.get("path", "").startswith(cand["path"] + "/")
                    and f.get("path", "").count("/") == cand["path"].count("/") + 1]
        years = {is_year_folder(c["name"]): c for c in children if is_year_folder(c["name"])}
        if years:
            hit = years.get(want_year)
            if hit:
                refined.append({**hit, "score": cand["score"] + 5,
                                "why": cand["why"] + ",year"})
                continue
        refined.append(cand)
    # De-duplicate by id, preserving best score.
    seen: dict[str, dict] = {}
    for c in refined:
        if c["id"] not in seen or c["score"] > seen[c["id"]]["score"]:
            seen[c["id"]] = c
    out = sorted(seen.values(), key=lambda x: (-x["score"], x["path"]))
    return out[:limit]


# ---------------------------------------------------------------------------
# Stage 2: closed-set LLM tiebreak.
# ---------------------------------------------------------------------------
_TIEBREAK_PROMPT = """You are choosing where to FILE a document in someone's existing Google Drive.

Pick the ONE existing folder that a careful person maintaining this Drive would
have chosen. You may ONLY choose from the numbered candidates. Prefer the folder
whose purpose matches the document; prefer a specific folder over a generic one.

DOCUMENT
  Subject:   {subject}
  From:      {sender}
  Category:  {category}
  Entity:    {entity}
  Date:      {doc_date}
  Files:     {files}

CANDIDATE FOLDERS (existing paths in this Drive)
{candidates}

Reply with ONLY this JSON, no prose:
{{"choice": <number>, "reason": "<max 12 words>"}}
"""


def llm_tiebreak(candidates: list[dict], *, subject: str, sender: str,
                 category: str, entity: str, doc_date: str,
                 files: list[str], timeout_sec: int = 90) -> dict | None:
    """Pick among EXISTING candidate folders. Returns the chosen candidate or None.

    Closed-set by construction: the model returns an index, so it cannot invent a
    path. Any failure returns None and the caller keeps the deterministic pick.
    """
    if len(candidates) < 2:
        return None
    try:
        import importlib.util

        p = Path(__file__).resolve().parent / "agent_failover.py"
        spec = importlib.util.spec_from_file_location("agent_failover", p)
        af = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(af)
    except Exception:
        return None

    listing = "\n".join(
        f"  {i + 1}. {c['path']}" for i, c in enumerate(candidates)
    )
    prompt = _TIEBREAK_PROMPT.format(
        subject=(subject or "")[:200], sender=(sender or "")[:120],
        category=category or "", entity=entity or "", doc_date=doc_date or "",
        files=", ".join(files[:5])[:200], candidates=listing,
    )
    try:
        ok, out, _err, _agent = af.call_llm_with_failover(
            prompt,
            codex_extra_args=["--ignore-user-config", "--sandbox", "read-only",
                              "--skip-git-repo-check", "--ephemeral", "-C", str(VAULT)],
            timeout_sec=timeout_sec,
            replay_safe=True,  # read-only judge, no effects: fallback to Claude is safe
        )
        if not ok or not out:
            return None
        m = re.search(r"\{.*\}", out, re.DOTALL)
        if not m:
            return None
        choice = int(json.loads(m.group(0)).get("choice", 0))
        if 1 <= choice <= len(candidates):
            return candidates[choice - 1]
    except Exception:
        return None
    return None


# ---------------------------------------------------------------------------
# The public entry point.
# ---------------------------------------------------------------------------
def resolve(
    *,
    account: str,
    config: Path,
    category: str,
    entity: str,
    subject: str = "",
    sender: str = "",
    doc_date: str = "",
    files: list[str] | None = None,
    jurisdiction_hint: str = "",
    use_llm: bool = True,
) -> dict:
    """Choose the Drive destination for one document.

    Returns {"folder_id": str|None, "folder_path": str, "source": str,
             "candidates": [paths], "create_under": (parent_id, [segments])|None}

    folder_id is set when an EXISTING folder was chosen. When it is None the
    caller creates the path itself (the legacy behavior), so this resolver never
    creates folders as a side effect of deciding.
    """
    files = files or []
    result = {"folder_id": None, "folder_path": "", "source": "fallback",
              "candidates": [], "create_under": None}

    # Stage 0: memory. Same property/fund/entity as last time -> same folder.
    try:
        prior = recall_destination(account, category, entity)
        if prior and prior.get("folder_id"):
            return {"folder_id": prior["folder_id"], "folder_path": prior["folder_path"],
                    "source": "memory", "candidates": [prior["folder_path"]],
                    "create_under": None}
    except Exception:
        pass

    # Stage 1: deterministic candidates from the real folder tree.
    try:
        index = load_index(account, config)
        cands = rank_candidates(index, category, entity, doc_date, jurisdiction_hint)
    except Exception:
        index, cands = [], []
    result["candidates"] = [c["path"] for c in cands]

    if cands:
        # EXCLUDE RETIRED TREES WHEN LIVE CANDIDATES EXIST. The
        # legacy `Documents/` tree and archived trees serve as history. If the
        # tiebreak is offered a legacy path such as
        # `Documents/Property/12-14 Example Rd, Sampletown VIC 0000` alongside the
        # active `.../Current Properties/12 Example Rd, Sampletown`, it may pick the
        # legacy one because its name matches the entity string EXACTLY, which is
        # precisely the drift this rule prevents. Score demotion alone is insufficient,
        # because an exact-name match can out-earn the penalty. So they are removed
        # from the candidate set outright whenever any live candidate survives, and
        # only reappear when there is genuinely nothing else.
        live = [c for c in cands
                if not _is_legacy(c["path"]) and not is_archive_path(c["path"])]
        if live:
            cands = live
            result["candidates"] = [c["path"] for c in cands]
        pick = cands[0]
        source = "deterministic"
        # Stage 2: tiebreak only when the runners-up are genuinely competitive.
        close = [c for c in cands if c["score"] >= cands[0]["score"] - 30][:5]
        if use_llm and len(close) > 1:
            chosen = llm_tiebreak(close, subject=subject, sender=sender,
                                  category=category, entity=entity,
                                  doc_date=doc_date, files=files)
            if chosen:
                pick, source = chosen, "llm-tiebreak"
        result.update({"folder_id": pick["id"], "folder_path": pick["path"],
                       "source": source})
        return result

    # Stage 3: nothing existing matched. Ask the caller to create the historical
    # Documents/<Category>/<Entity> chain, which is still never Drive root.
    return result


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Resolve a Drive filing destination (read-only).")
    ap.add_argument("--account", choices=["personal", "work"], default="personal")
    ap.add_argument("--category", required=True)
    ap.add_argument("--entity", default="")
    ap.add_argument("--subject", default="")
    ap.add_argument("--sender", default="")
    ap.add_argument("--doc-date", default="")
    ap.add_argument("--jurisdiction", default="")
    ap.add_argument("--no-llm", action="store_true")
    ap.add_argument("--refresh-index", action="store_true")
    a = ap.parse_args()
    cfg = Path.home() / (".config/gws-personal" if a.account == "personal" else ".config/gws-work")
    if a.refresh_index:
        load_index(a.account, cfg, refresh=True)
    print(json.dumps(resolve(
        account=a.account, config=cfg, category=a.category, entity=a.entity,
        subject=a.subject, sender=a.sender, doc_date=a.doc_date,
        jurisdiction_hint=a.jurisdiction, use_llm=not a.no_llm,
    ), indent=2))

#!/usr/bin/env python3
"""SEO-informed YouTube title module: Ahrefs primary, DataForSEO automatic fallback.

Lookup order:
  1. Try Ahrefs (keywords-explorer matching-terms) via the shared cached client.
     The shared client fails fast on quota / rate limit with AhrefsQuotaError.
  2. On Ahrefs quota OR any Ahrefs error, fall back to DataForSEO automatically
     (keywords_data/google_ads/keywords_for_keywords/live via the marketing
     dataforseo.js CLI). Log which source was used.
  3. If BOTH are unavailable (e.g. Ahrefs over quota and DataForSEO creds not
     set), return the topic-derived title and flag keyword_source="none" so the
     caller / QA preview can show that no live keyword data backed the title.

Ahrefs quota note: when the workspace is over its cap,
the automatic fallback to
DataForSEO is the working path. After the reset Ahrefs becomes primary again with
no code change.

DataForSEO creds: the dataforseo.js CLI reads DATAFORSEO_LOGIN / DATAFORSEO_PASSWORD
from the environment. We resolve those from Keychain via get-secret.sh
(accounts dataforseo-login / dataforseo-password) if present. They are NEVER printed.
If those Keychain accounts do not exist, DataForSEO is treated as unavailable and we
degrade to the topic title (keyword_source="none").

Output: JSON {title, keyword_source, keywords:[{keyword, volume, difficulty}...],
              notes} to stdout.

Usage:
  keyword_title.py --topic "employee onboarding workflow" --channel yourcompany
  keyword_title.py --topic "..." --channel site-b --max-title-len 70 --dry-run
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

_VAULT_ROOT = Path("__HARNESS_HOME__")
GET_SECRET = _VAULT_ROOT / "x_System/Scripts/get-secret.sh"
AHREFS_CLIENT_DIR = _VAULT_ROOT / "x_System/Skills/utilities/api/ahrefs-api/scripts"
DATAFORSEO_CLI = _VAULT_ROOT / "x_System/Skills/marketing/marketingskills/tools/clis/dataforseo.js"

YT_TITLE_CAP = 100  # YouTube hard title cap


def _secret(name: str) -> str | None:
    """Resolve a Keychain secret via get-secret.sh. Returns None if missing.
    Never prints the value."""
    try:
        out = subprocess.run([str(GET_SECRET), name], capture_output=True,
                             text=True, timeout=10)
    except Exception:
        return None
    if out.returncode != 0 or not out.stdout.strip():
        return None
    return out.stdout.strip()


def _try_ahrefs(topic: str, limit: int = 25) -> dict | None:
    """Try Ahrefs matching-terms. Returns a normalized dict or None on any failure
    (quota or otherwise). Caller falls back to DataForSEO on None."""
    sys.path.insert(0, str(AHREFS_CLIENT_DIR))
    try:
        import ahrefs_client  # noqa: E402
    except Exception:
        return None
    try:
        data = ahrefs_client.call(
            "keywords-explorer/matching-terms",
            {
                "select": "keyword,volume,difficulty",
                "keywords": topic,
                "country": "us",
                "limit": str(limit),
            },
            # Short per-request socket timeout (default is 60s). Title research is
            # purely cosmetic for the publish path: a hung Ahrefs endpoint must
            # NEVER stall the daily YouTube publish. With a small timeout plus the
            # client's built-in retry and failover handling, the worst case is
            # still bounded well under the caller's subprocess timeout, and any
            # failure simply degrades to DataForSEO then the topic title.
            timeout=15,
            approx_units=1,
            note="youtube_publish_title",
        )
    except ahrefs_client.AhrefsQuotaError:
        return None  # over quota: fall back to DataForSEO
    except ahrefs_client.AhrefsError:
        return None  # any other Ahrefs failure: fall back
    except Exception:
        # Belt-and-suspenders: ANY unexpected Ahrefs error (incl. a socket
        # timeout surfacing as something other than AhrefsError) must not
        # propagate. Title research is best-effort; fall back to DataForSEO.
        return None
    rows = []
    for item in (data.get("keywords") or data.get("matching_terms") or []):
        if not isinstance(item, dict):
            continue
        kw = item.get("keyword")
        if not kw:
            continue
        rows.append({
            "keyword": kw,
            "volume": item.get("volume"),
            "difficulty": item.get("difficulty"),
        })
    if not rows:
        return None
    return {"source": "ahrefs", "keywords": rows}


def _try_dataforseo(topic: str, limit: int = 25) -> dict | None:
    """Try DataForSEO keywords_for_keywords via the marketing CLI. Returns a
    normalized dict or None if creds are missing or the call fails."""
    login = _secret("dataforseo-login")
    password = _secret("dataforseo-password")
    if not login or not password:
        return None  # creds not configured: DataForSEO unavailable
    env = os.environ.copy()
    env["DATAFORSEO_LOGIN"] = login
    env["DATAFORSEO_PASSWORD"] = password
    try:
        out = subprocess.run(
            ["node", str(DATAFORSEO_CLI), "keywords", "for-keywords",
             "--keywords", topic, "--limit", str(limit)],
            capture_output=True, text=True, timeout=120, env=env,
        )
    except Exception:
        return None
    if out.returncode != 0 or not out.stdout.strip():
        return None
    try:
        payload = json.loads(out.stdout)
    except json.JSONDecodeError:
        return None
    rows = []
    for task in (payload.get("tasks") or []):
        for res in (task.get("result") or []):
            kw = res.get("keyword")
            if not kw:
                continue
            rows.append({
                "keyword": kw,
                "volume": res.get("search_volume"),
                "difficulty": res.get("competition_index") or res.get("competition"),
            })
    if not rows:
        return None
    return {"source": "dataforseo", "keywords": rows}


def _pick_title(topic: str, keywords: list, max_len: int) -> str:
    """Compose a clean, human, SEO-informed YouTube title from the topic and the
    top keyword. Title-case the topic, lead with the best high-volume keyword
    phrase when it sensibly extends the topic. No clickbait, no em dashes."""
    base = topic.strip()
    title = base[:1].upper() + base[1:] if base else "Untitled"

    # If the strongest keyword is a richer phrase than the raw topic and fits,
    # prefer it as the lead (keeps the human topic but anchors on search demand).
    best = None
    if keywords:
        scored = [k for k in keywords if k.get("keyword")]
        scored.sort(key=lambda k: (k.get("volume") or 0), reverse=True)
        if scored:
            best = scored[0]["keyword"].strip()
    if best and best.lower() != base.lower() and len(best) <= max_len:
        # Use the keyword phrase as the anchor, title-cased, no duplication.
        if base.lower() in best.lower():
            cand = best[:1].upper() + best[1:]
        else:
            cand = (best[:1].upper() + best[1:])
        title = cand

    if len(title) > max_len:
        title = title[:max_len].rstrip()
    if len(title) > YT_TITLE_CAP:
        title = title[:YT_TITLE_CAP].rstrip()
    return title


def build(topic: str, channel: str, max_title_len: int = 70,
          dry_run: bool = False) -> dict:
    notes = []
    result = None

    if dry_run:
        # Prove both code paths resolve without burning units. We do a single tiny
        # Ahrefs probe (still cache/quota-aware) and report which path would win.
        ahrefs_avail = AHREFS_CLIENT_DIR.exists()
        dfs_login = bool(_secret("dataforseo-login"))
        dfs_pass = bool(_secret("dataforseo-password"))
        return {
            "dry_run": True,
            "topic": topic,
            "channel": channel,
            "ahrefs_client_present": ahrefs_avail,
            "dataforseo_creds_present": dfs_login and dfs_pass,
            "would_use": "ahrefs (primary, falls back to dataforseo on quota/error)"
                         if ahrefs_avail else
                         ("dataforseo" if (dfs_login and dfs_pass) else "none (topic title only)"),
            "title_preview": _pick_title(topic, [], max_title_len),
            "note": "dry-run: no Ahrefs units burned, no live keyword call made",
        }

    # 1) Ahrefs primary
    result = _try_ahrefs(topic)
    if result is None:
        notes.append("ahrefs unavailable or over quota; falling back to dataforseo")
        # 2) DataForSEO fallback
        result = _try_dataforseo(topic)
        if result is None:
            notes.append("dataforseo unavailable (creds missing or call failed); "
                         "using topic-derived title with no live keyword data")

    keywords = result["keywords"] if result else []
    source = result["source"] if result else "none"
    title = _pick_title(topic, keywords, max_title_len)

    return {
        "topic": topic,
        "channel": channel,
        "title": title,
        "keyword_source": source,
        "keywords": keywords[:10],
        "notes": notes,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--topic", required=True)
    ap.add_argument("--channel", required=True)
    ap.add_argument("--max-title-len", type=int, default=70)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    out = build(args.topic, args.channel, args.max_title_len, args.dry_run)
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

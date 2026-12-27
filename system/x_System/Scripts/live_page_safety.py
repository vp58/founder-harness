#!/usr/bin/env python3
"""Live page safety: runtime checks intended to prevent unauthorized changes to live pages.

P0 policy (Owner). No agent, worker, script, cron, Codex run or MCP call may
take a live page offline without Owner's explicit approval of THAT ONE PAGE.
"Offline" means any of: unpublish (draft, pending, private), trash, delete,
schedule into the future, password-protect, noindex, change its slug or URL
(slug, parent, categories on a live item), add a redirect away from it, hide a
product from the catalogue, or make a video private or unlisted.

Why it exists: a cleanup that finds more pages than were approved must stop and ask, and a
rule written in prose cannot stop a script that is already running. This module is the
pre-execution block.

Three layers use this one policy:
  1. live_page_gate_hook.py (Claude Code and Codex PreToolUse): blocks ad hoc
     commands and scripts that contain an offline transition before they run.
  2. Runtime transport guard (install(), loaded into every python3 process by
     usercustomize via live_page_autoload.py): inspects every outgoing HTTP
     write made through requests or urllib. For a write to a CMS item it reads
     the item's live state first; if the item is live and the write would take
     it offline, it raises LivePageGateBlocked BEFORE the request is sent.
     For any other write to a live item it records status, date and URL first,
     re-reads after, and if the item is no longer live (or its URL changed, or
     it became future-dated) it restores the original state with the original
     date immediately and alerts #errors.
  3. live_page_gate.py: the only sanctioned way to perform an approved
     transition (one page, one change, one single-use Discord approval).

Restoring a page to publish with its original date is always allowed: that is
the safe direction. Scheduling into the future is treated as unpublishing.

This module never reads credentials itself. It reuses the caller's own auth
headers for the read-before-write, and never logs header values.
"""
from __future__ import annotations
import os as _os
_HARNESS = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))      # this folder, wherever it is

import base64
import datetime as dt
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.parse
from pathlib import Path

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path(_HARNESS))      # this folder, wherever it is
STATE_DIR = VAULT / "x_System/Assistant/state/live-page-gate"
LOG_FILE = VAULT / "x_System/Assistant/logs/live-page-gate.jsonl"
SEND = VAULT / "x_System/Scripts/notify.py"
ERRORS_CHANNEL = "100000000007366903"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) live-page-gate"

OFFLINE_STATUSES = {"draft", "pending", "private", "trash", "future", "auto-draft"}
LIVE_STATUSES = {"publish"}
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
FUTURE_SLACK = dt.timedelta(minutes=5)

# WordPress REST: any host, any content type. wc/v3 covers WooCommerce.
WP_ITEM_RE = re.compile(
    r"/wp-json/(?P<ns>wp/v2|wc/v3|wc/v2|wc/store/v1)/(?P<type>[a-z0-9_-]+)/(?P<id>\d+)(?P<rest>/[a-z0-9_/-]*)?$",
    re.I,
)
# ?rest_route= form of the same API.
WP_ROUTE_RE = re.compile(
    r"^/(?P<ns>wp/v2|wc/v3|wc/v2)/(?P<type>[a-z0-9_-]+)/(?P<id>\d+)(?P<rest>/[a-z0-9_/-]*)?$", re.I
)
WP_BATCH_RE = re.compile(r"/wp-json/(batch/v1|wc/v3/[a-z_-]+/batch|wc/v2/[a-z_-]+/batch)", re.I)
WP_REDIRECT_RE = re.compile(
    r"/wp-json/(redirection/v1/(?:redirect|bulk/redirect/(?:delete|enable|disable|reset))|"
    r"yoast/v1/redirects|rankmath/v1/[a-z/]*redirect)",
    re.I,
)
# Types that are not public pages; writes to them are never gated.
WP_UNGATED_TYPES = {"users", "comments", "settings", "block-renderer", "search", "themes",
                    "plugins", "orders", "customers", "coupons", "webhooks", "reports",
                    "data", "system_status", "payment_gateways", "shipping", "taxes",
                    "templates", "template-parts", "navigation", "global-styles",
                    "revisions", "autosaves", "blocks", "menu-items", "menus"}

HUBSPOT_ITEM_RE = re.compile(
    r"api\.hubapi\.com/cms/v3/(?P<kind>pages/site-pages|pages/landing-pages|blogs/posts)/(?P<id>\d+)(?P<rest>/[a-z0-9/_-]*)?$",
    re.I,
)
HUBSPOT_REDIRECT_RE = re.compile(r"api\.hubapi\.com/cms/v3/url-redirects", re.I)
HUBSPOT_BATCH_ARCHIVE_RE = re.compile(r"api\.hubapi\.com/cms/v3/(pages/[a-z-]+|blogs/posts)/batch/archive", re.I)
YOUTUBE_VIDEOS_RE = re.compile(r"(googleapis\.com/youtube/v3/videos|youtube\.googleapis\.com/youtube/v3/videos)", re.I)
WEBFLOW_ITEM_RE = re.compile(r"api\.webflow\.com/v2/(collections/[^/]+/items|sites/[^/]+/pages|pages)/?(?P<rest>.*)$", re.I)
GENERIC_UNPUBLISH_RE = re.compile(r"(unpublish|/archive\b|/trash\b)", re.I)

NOINDEX_META_KEYS = re.compile(r"(meta-robots-noindex|robots_noindex|_robots|noindex)", re.I)


class LivePageGateBlocked(RuntimeError):
    """Raised before an HTTP write that would take a live page offline."""


# ---------------------------------------------------------------------------
# Grants: only live_page_gate.py creates them, after verifying Owner's
# single-use Discord approval. The runtime matches grants by host, kind and item ID.
# They live in this process only and are consumed on first use.
# ---------------------------------------------------------------------------
_GRANTS: list[dict] = []
_LOCAL = threading.local()


def _host(h: str) -> str:
    h = (h or "").lower()
    return h[4:] if h.startswith("www.") else h


def _grant_matches(g: dict, host: str, kind: str, item_id: str) -> bool:
    return (_host(g["host"]) == _host(host)
            and g["kind"] == kind and str(g["id"]) == str(item_id)
            and g["expires"] > time.time() and not g.get("used"))


class grant:  # noqa: N801  (context manager, used by live_page_gate.py only)
    def __init__(self, host: str, kind: str, item_id: str, transition: str, approval_ref: str):
        if not approval_ref:
            raise LivePageGateBlocked("a grant needs a verified approval reference")
        self.g = {"host": host, "kind": kind, "id": str(item_id), "transition": transition,
                  "approval": approval_ref, "expires": time.time() + 300, "used": False}

    def __enter__(self):
        _GRANTS.append(self.g)
        return self.g

    def __exit__(self, *exc):
        self.g["used"] = True
        try:
            _GRANTS.remove(self.g)
        except ValueError:
            pass
        return False


def _take_grant(host: str, kind: str, item_id: str) -> dict | None:
    for g in _GRANTS:
        if _grant_matches(g, host, kind, item_id):
            g["used"] = True
            return g
    return None


# ---------------------------------------------------------------------------
# Logging and alerts (never include header values or bodies with secrets)
# ---------------------------------------------------------------------------

def log_event(event: dict) -> None:
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        event = dict(event)
        event["at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        event["pid"] = os.getpid()
        event["argv0"] = " ".join(sys.argv[:3])[:300]
        with LOG_FILE.open("a") as fh:
            fh.write(json.dumps(event, default=str) + "\n")
    except Exception:
        pass


def alert(message: str) -> None:
    if os.environ.get("LIVE_PAGE_GATE_NO_ALERT") == "1":
        return
    try:
        subprocess.Popen(
            ["/usr/bin/python3", str(SEND), "--channel-id", ERRORS_CHANNEL, "--message", message],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
        )
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Pure policy (no network). Shared by the hook, the runtime guard and tests.
# ---------------------------------------------------------------------------

def _parse_dt(value) -> dt.datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    s = value.strip().replace("Z", "+00:00")
    try:
        d = dt.datetime.fromisoformat(s)
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=dt.timezone.utc)
    return d


def is_future(value, *, is_gmt: bool = True, offset_hours: float = 0.0) -> bool:
    """True if value is later than now (+5 min slack).

    A naive site-local time (is_gmt=False) is read as if the site were
    offset_hours ahead of UTC, the most lenient reading, so a past local date
    is never a false alarm. date_gmt fields are exact.
    """
    d = _parse_dt(value)
    if d is None:
        return False
    if not is_gmt:
        d = d - dt.timedelta(hours=offset_hours)
    return d > dt.datetime.now(dt.timezone.utc) + FUTURE_SLACK


def _meta_sets_noindex(meta) -> bool:
    if not isinstance(meta, dict):
        return False
    for k, v in meta.items():
        if not NOINDEX_META_KEYS.search(str(k)) or "redirect" in str(k).lower():
            continue
        sv = json.dumps(v).lower() if not isinstance(v, str) else v.lower()
        if "noindex" in sv or sv.strip('"') in {"1", "true", "yes"}:
            return True
    return False


def _meta_sets_redirect(meta) -> bool:
    if not isinstance(meta, dict):
        return False
    return any("redirect" in str(k).lower() and v not in (None, "", [], {}) for k, v in meta.items())


def _cat_ids(value) -> list:
    out = []
    for v in value or []:
        if isinstance(v, dict):
            v = v.get("id")
        try:
            out.append(int(v))
        except (TypeError, ValueError):
            out.append(str(v))
    return sorted(out, key=str)


def wp_offline_changes(body: dict, current: dict | None, method: str) -> list[str]:
    """Which offline transitions this WordPress write would cause.

    current is the item's live state (status, slug, date_gmt, link, parent,
    categories) or None if unknown. With current=None every potentially
    offline field counts, which is the fail-closed reading.
    """
    changes: list[str] = []
    if method == "DELETE":
        return ["delete"]
    if not isinstance(body, dict):
        return changes
    st = body.get("status")
    if isinstance(st, str) and st.lower() in OFFLINE_STATUSES:
        changes.append(f"status:{st.lower()}")
    for key in ("date_gmt", "date_created_gmt", "date", "date_created", "date_on_sale_from"):
        if key == "date_on_sale_from":
            continue
        # Local "date" fields: assume the most ahead timezone (UTC+14) so a
        # past local date is never a false alarm; date_gmt is checked exactly
        # and post-flight catches anything that still lands in the future.
        if key in body and is_future(body[key], is_gmt=key.endswith("_gmt"), offset_hours=14):
            changes.append(f"future-date:{body[key]}")
            break
    if body.get("password"):
        changes.append("password-protect")
    if "slug" in body and (current is None or str(body["slug"]) != str(current.get("slug", ""))):
        changes.append(f"slug:{body['slug']}")
    if "parent" in body and current is not None and "parent" in current and body["parent"] != current.get("parent"):
        changes.append("parent-change(url)")
    if "categories" in body and current is not None and "categories" in current:
        if _cat_ids(body["categories"]) != _cat_ids(current.get("categories")):
            changes.append("categories-change(url)")
    if _meta_sets_noindex(body.get("meta")) or _meta_sets_noindex(body):
        changes.append("noindex")
    if _meta_sets_redirect(body.get("meta")):
        changes.append("redirect")
    cv = body.get("catalog_visibility")
    if isinstance(cv, str) and cv.lower() in {"hidden", "search"}:
        changes.append(f"catalog_visibility:{cv}")
    if body.get("force") in (True, "true", "1", 1) and method in ("POST", "PUT", "PATCH"):
        changes.append("force-delete")
    return changes


def hubspot_offline_changes(body, current: dict | None, method: str, rest: str) -> list[str]:
    if method == "DELETE":
        return ["archive/delete"]
    changes = []
    rest = (rest or "").lower()
    if "schedule" in rest:
        changes.append("schedule")
    if not isinstance(body, dict):
        return changes
    for key in ("state", "currentState"):
        v = body.get(key)
        if isinstance(v, str) and not v.upper().startswith("PUBLISHED") and v.upper() != "PUBLISHED_OR_SCHEDULED":
            changes.append(f"{key}:{v}")
    if body.get("archived") in (True, "true"):
        changes.append("archived")
    if "slug" in body and (current is None or body.get("slug") != current.get("slug")):
        changes.append(f"slug:{body['slug']}")
    if "publishDate" in body and is_future(body.get("publishDate")):
        changes.append("future-publishDate")
    if "noindex" in str(body.get("headHtml", "")).lower():
        changes.append("noindex")
    if body.get("password") or body.get("pageRedirected") in (True, "true"):
        changes.append("password/redirect")
    return changes


def youtube_offline_changes(body, method: str, query: str) -> list[str]:
    if method == "DELETE":
        return ["delete-video"]
    status = (body or {}).get("status") if isinstance(body, dict) else None
    if isinstance(status, dict):
        ps = str(status.get("privacyStatus", "")).lower()
        if ps in {"private", "unlisted"}:
            return [f"privacyStatus:{ps}"]
        if status.get("publishAt"):
            return ["scheduled-publishAt"]
    return []


def webflow_offline_changes(body, method: str, rest: str) -> list[str]:
    rest = (rest or "").lower()
    if method == "DELETE":
        return ["delete/unpublish"]
    changes = []
    if isinstance(body, dict):
        flat = json.dumps(body).lower()
        if '"isdraft": true' in flat:
            changes.append("isDraft")
        if '"isarchived": true' in flat:
            changes.append("isArchived")
        if '"slug"' in flat:
            changes.append("slug")
    if "unpublish" in rest:
        changes.append("unpublish")
    return changes


def classify(method: str, url: str) -> dict | None:
    """Return which gated surface a write targets, or None if not gated."""
    method = (method or "GET").upper()
    if method not in WRITE_METHODS:
        return None
    parsed = urllib.parse.urlsplit(url)
    host = parsed.hostname or ""
    path = parsed.path or ""
    q = urllib.parse.parse_qs(parsed.query)
    if WP_REDIRECT_RE.search(path):
        return {"surface": "wp-redirect", "host": host}
    if WP_BATCH_RE.search(path):
        return {"surface": "wp-batch", "host": host}
    m = WP_ITEM_RE.search(path)
    if not m and "rest_route" in q:
        m = WP_ROUTE_RE.search(q["rest_route"][0])
    if m:
        if m.group("type").lower() in WP_UNGATED_TYPES:
            return None
        return {"surface": "wp-item", "host": host, "ns": m.group("ns"), "type": m.group("type"),
                "id": m.group("id"), "rest": m.group("rest") or "",
                "base": url[: url.lower().find("/wp-json/") + len("/wp-json/")] if "/wp-json/" in url.lower() else None}
    full = f"{host}{path}"
    m = HUBSPOT_ITEM_RE.search(full)
    if m:
        return {"surface": "hubspot-item", "host": host, "kind": m.group("kind"), "id": m.group("id"),
                "rest": m.group("rest") or ""}
    if HUBSPOT_BATCH_ARCHIVE_RE.search(full):
        return {"surface": "hubspot-batch-archive", "host": host}
    if HUBSPOT_REDIRECT_RE.search(full) and method in ("POST", "PUT", "PATCH"):
        return {"surface": "hubspot-redirect", "host": host}
    if YOUTUBE_VIDEOS_RE.search(full):
        return {"surface": "youtube-video", "host": host, "query": parsed.query}
    m = WEBFLOW_ITEM_RE.search(full)
    if m:
        return {"surface": "webflow", "host": host, "rest": m.group("rest") or ""}
    if GENERIC_UNPUBLISH_RE.search(path) and "api.hubapi.com/crm" not in full:
        return {"surface": "generic-unpublish", "host": host}
    return None


# ---------------------------------------------------------------------------
# Network helpers for the read-before-write. Uses the caller's auth header.
# ---------------------------------------------------------------------------

def _bypass():
    return getattr(_LOCAL, "bypass", False)


class _Bypass:
    def __enter__(self):
        _LOCAL.bypass = True

    def __exit__(self, *exc):
        _LOCAL.bypass = False
        return False


def _http(method: str, url: str, headers: dict, body: dict | None = None, timeout: int = 45):
    import urllib.request
    data = None
    h = {k: v for k, v in headers.items() if k.lower() in ("authorization", "cookie", "x-wp-nonce")}
    h["User-Agent"] = UA
    if body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    with _Bypass():
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, json.loads(r.read().decode("utf-8", "replace") or "null")
        except urllib.error.HTTPError as e:  # type: ignore[attr-defined]
            try:
                return e.code, json.loads(e.read().decode("utf-8", "replace") or "null")
            except Exception:
                return e.code, None


def _public_status(url: str, timeout: int = 30) -> int:
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with _Bypass():
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status
        except urllib.error.HTTPError as e:  # type: ignore[attr-defined]
            return e.code
        except Exception:
            return 0


def _item_url(c: dict) -> str:
    return f"{c['base']}{c['ns']}/{c['type']}/{c['id']}"


def wp_current(c: dict, headers: dict) -> dict | None:
    if not c.get("base"):
        return None
    fields = "id,status,slug,link,date,date_gmt,parent,categories,permalink,type"
    code, data = _http("GET", _item_url(c) + f"?context=edit&_fields={fields}", headers)
    if code != 200 or not isinstance(data, dict):
        code, data = _http("GET", _item_url(c) + f"?_fields={fields}", headers)
    if code != 200 or not isinstance(data, dict):
        return None
    if "link" not in data and "permalink" in data:
        data["link"] = data.get("permalink")
    return data


def hubspot_current(c: dict, headers: dict) -> dict | None:
    code, data = _http("GET", f"https://api.hubapi.com/cms/v3/{c['kind']}/{c['id']}", headers)
    if code != 200 or not isinstance(data, dict):
        return None
    return {"state": str(data.get("currentState") or data.get("state") or ""),
            "slug": data.get("slug"), "url": data.get("url")}


# ---------------------------------------------------------------------------
# The gate itself, called with the request about to be sent.
# ---------------------------------------------------------------------------

def _body_to_dict(data, json_body=None):
    if json_body is not None:
        return json_body
    if data is None:
        return {}
    if isinstance(data, dict):
        return data
    if isinstance(data, (bytes, bytearray)):
        data = bytes(data).decode("utf-8", "replace")
    if isinstance(data, str):
        s = data.strip()
        if s.startswith("{") or s.startswith("["):
            try:
                return json.loads(s)
            except Exception:
                return {"_raw": s}
        try:
            return {k: v[-1] for k, v in urllib.parse.parse_qs(s).items()}
        except Exception:
            return {"_raw": s}
    return {"_raw": str(data)[:2000]}


def _is_redirect_removal(method: str, url: str, body) -> bool:
    """True only for a narrowly scoped redirect deletion.

    Most redirect APIs use DELETE. The WordPress Redirection plugin instead
    deletes through POST/PUT/PATCH to ``bulk/redirect/delete``. Treat that
    exact operation as safe only when it names one explicit numeric rule and
    does not request a global/filter-based action.
    """
    if method == "DELETE":
        return True
    path = urllib.parse.urlsplit(url).path.rstrip("/").lower()
    if not path.endswith("/wp-json/redirection/v1/bulk/redirect/delete"):
        return False
    if method not in ("POST", "PUT", "PATCH") or not isinstance(body, dict):
        return False
    if body.get("global") not in (None, False, 0, "0", "false", "False"):
        return False
    if set(body) - {"items", "global"}:
        return False
    items = body.get("items")
    return (
        isinstance(items, list)
        and len(items) == 1
        and not isinstance(items[0], bool)
        and str(items[0]).isdigit()
    )


def _block(c: dict, changes: list[str], url: str, current) -> None:
    msg = (f"LIVE PAGE GATE BLOCKED: this write would take a live page offline "
           f"({', '.join(changes)}) on {c.get('host')} {c.get('type') or c.get('kind') or ''} "
           f"{c.get('id', '')}. Live pages never go offline without Owner's explicit approval "
           f"of the exact pages, listed. Request it with: python3 __HARNESS_HOME__/x_System/"
           f"Scripts/live_page_gate.py request ... (one code per enumerated list of pages). Restoring a page to "
           f"publish with its original date is allowed: live_page_gate.py restore.")
    log_event({"event": "blocked", "surface": c.get("surface"), "host": c.get("host"),
               "type": c.get("type") or c.get("kind"), "id": c.get("id"), "changes": changes,
               "current_status": (current or {}).get("status") if isinstance(current, dict) else current,
               "url": url.split("?")[0]})
    key = f"{c.get('host')}|{c.get('id')}"
    if key not in _ALERTED:
        _ALERTED.add(key)
        alert(f":no_entry: **LIVE PAGE GATE blocked a write that would take a live page offline**\n"
              f"{c.get('host')} {c.get('type') or c.get('kind') or ''} {c.get('id', '')}: {', '.join(changes)}\n"
              f"Process: {' '.join(sys.argv[:3])[:200]}\nNothing was changed. If this was intended, it needs "
              "Owner's approval for that one page via live_page_gate.py.")
    raise LivePageGateBlocked(msg)


_ALERTED: set = set()


def check_request(method: str, url: str, headers: dict | None, body) -> dict | None:
    """Pre-flight. Raises LivePageGateBlocked, or returns a post-flight token."""
    if _bypass():
        return None
    method = (method or "GET").upper()
    c = classify(method, url)
    if c is None:
        return None
    headers = headers or {}
    body = body if isinstance(body, (dict, list)) else _body_to_dict(body)
    s = c["surface"]
    if s in ("wp-redirect", "hubspot-redirect"):
        if _is_redirect_removal(method, url, body):
            return None  # removing a redirect is not taking a page offline
        _block(c, ["redirect"], url, None)
    if s == "hubspot-batch-archive":
        _block(c, ["batch-archive"], url, None)
    if s == "wp-batch":
        reqs = body.get("requests") if isinstance(body, dict) else None
        items = []
        if isinstance(reqs, list):
            items = [(str(r.get("method", "POST")).upper(), r.get("body") or {}) for r in reqs if isinstance(r, dict)]
        elif isinstance(body, dict):
            if body.get("delete"):
                items.append(("DELETE", {}))
            for r in (body.get("update") or []):
                items.append(("PUT", r))
        bad = []
        for m, b in items:
            bad += wp_offline_changes(b, None, m)
        if bad:
            _block(c, ["batch"] + sorted(set(bad)), url, None)
        return None
    if s == "youtube-video":
        ch = youtube_offline_changes(body, method, c.get("query", ""))
        if ch:
            _block(c, ch, url, None)
        return None
    if s == "webflow":
        ch = webflow_offline_changes(body, method, c.get("rest", ""))
        if ch:
            _block(c, ch, url, None)
        return None
    if s == "generic-unpublish":
        _block(c, ["unpublish/archive/trash endpoint"], url, None)
    if s == "hubspot-item":
        rest_l = (c.get("rest") or "").lower()
        if rest_l.startswith("/draft") or rest_l.startswith("/revisions"):
            return None  # edits the unpublished draft buffer, never the live page
        cur = hubspot_current(c, headers)
        live = cur is None or str(cur.get("state", "")).upper().startswith("PUBLISHED")
        ch = hubspot_offline_changes(body, cur, method, c.get("rest", ""))
        if ch and live:
            if _take_grant(c["host"], c["kind"], c["id"]):
                log_event({"event": "granted", **{k: c.get(k) for k in ("host", "kind", "id")}, "changes": ch})
                return None
            _block(c, ch, url, {"status": (cur or {}).get("state")})
        return None
    # wp-item
    rest = (c.get("rest") or "").lower()
    if rest and rest.strip("/") in ("revisions", "autosaves"):
        return None
    cur = wp_current(c, headers)
    potential = wp_offline_changes(body, cur, method)
    if cur is None:
        if potential:
            # Cannot prove the item is not live: fail closed.
            _block(c, potential + ["(could not read current state)"], url, None)
        return None
    live = str(cur.get("status", "")).lower() in LIVE_STATUSES
    if not live:
        return None  # draft edits and restores are not gated
    if potential:
        g = _take_grant(c["host"], c["type"], c["id"])
        if g:
            log_event({"event": "granted", "host": c["host"], "type": c["type"], "id": c["id"],
                       "changes": potential, "approval": g.get("approval")})
            return {"c": c, "before": cur, "headers": headers, "granted": True}
        _block(c, potential, url, cur)
    return {"c": c, "before": cur, "headers": headers, "granted": False}


def restore_body(before: dict, offset_hours: float | None = None) -> dict:
    """Publish with the ORIGINAL date so no scheduling plugin can future-date it."""
    body = {"status": "publish"}
    if before.get("date_gmt"):
        body["date_gmt"] = before["date_gmt"]
    if before.get("date"):
        body["date"] = before["date"]
    for k in ("slug", "parent", "categories"):
        if k in before and before[k] not in (None, ""):
            body[k] = before[k]
    return body


def post_flight(token: dict | None) -> None:
    """After any write to a live item: still live, same URL, not future-dated."""
    if not token or token.get("granted"):
        return
    c, before, headers = token["c"], token["before"], token["headers"]
    after = wp_current(c, headers)
    problems = []
    if after is None:
        problems.append("item unreadable after write")
    else:
        if str(after.get("status", "")).lower() not in LIVE_STATUSES:
            problems.append(f"status became {after.get('status')}")
        if before.get("link") and after.get("link") and after["link"] != before["link"]:
            problems.append(f"URL changed {before['link']} -> {after['link']}")
        if is_future(after.get("date_gmt")):
            problems.append(f"future-dated {after.get('date_gmt')}")
    if not problems:
        log_event({"event": "postflight-ok", "host": c["host"], "type": c["type"], "id": c["id"]})
        return
    code, data = _http("POST", _item_url(c), headers, restore_body(before))
    restored = None
    if isinstance(data, dict):
        restored = data.get("status")
    live_code = _public_status(before.get("link", "")) if before.get("link") else 0
    ok = code < 300 and restored == "publish" and live_code == 200
    log_event({"event": "postflight-restore", "host": c["host"], "type": c["type"], "id": c["id"],
               "problems": problems, "restore_http": code, "restored_status": restored,
               "live_http": live_code, "ok": ok})
    alert((":rotating_light: **LIVE PAGE GATE: a write knocked a live page offline and was "
           f"auto-reverted**\n{before.get('link', c['id'])}\nProblems: {'; '.join(problems)}\n"
           f"Restore: {'OK, live again HTTP 200' if ok else f'FAILED (status {restored}, live {live_code}); act now'}\n"
           f"Process: {' '.join(sys.argv[:3])[:200]}"))


# ---------------------------------------------------------------------------
# Runtime install: wrap requests and urllib in this process.
# ---------------------------------------------------------------------------
_INSTALLED = {"requests": False, "urllib": False, "httplib2": False}


def _auth_headers_from_requests(session, kwargs) -> dict:
    headers = {}
    try:
        headers.update({k: v for k, v in (getattr(session, "headers", {}) or {}).items()})
    except Exception:
        pass
    headers.update(kwargs.get("headers") or {})
    auth = kwargs.get("auth") or getattr(session, "auth", None)
    if isinstance(auth, tuple) and len(auth) == 2:
        tok = base64.b64encode(f"{auth[0]}:{auth[1]}".encode()).decode()
        headers["Authorization"] = f"Basic {tok}"
    return headers


def patch_requests(module) -> None:
    if _INSTALLED["requests"]:
        return
    Session = getattr(module, "Session", None)
    if Session is None or getattr(Session.request, "_live_page_gate", False):
        return
    original = Session.request

    def request(self, method, url, *args, **kwargs):
        if _bypass():
            return original(self, method, url, *args, **kwargs)
        token = None
        m = str(method).upper()
        if m in WRITE_METHODS and classify(m, str(url)) is not None:
            data = kwargs.get("data") if "data" in kwargs else (args[1] if len(args) > 1 else None)
            body = _body_to_dict(data, kwargs.get("json"))
            full_url = str(url)
            params = kwargs.get("params")
            if params:
                full_url += ("&" if "?" in full_url else "?") + urllib.parse.urlencode(params, doseq=True)
            token = check_request(m, full_url, _auth_headers_from_requests(self, kwargs), body)
        resp = original(self, method, url, *args, **kwargs)
        if token is not None:
            try:
                post_flight(token)
            except Exception as exc:
                log_event({"event": "postflight-error", "error": type(exc).__name__})
        return resp

    request._live_page_gate = True  # type: ignore[attr-defined]
    Session.request = request
    _INSTALLED["requests"] = True


def patch_urllib(module) -> None:
    if _INSTALLED["urllib"]:
        return
    Opener = getattr(module, "OpenerDirector", None)
    if Opener is None or getattr(Opener.open, "_live_page_gate", False):
        return
    original = Opener.open

    def open_(self, fullurl, data=None, *args, **kwargs):
        if _bypass():
            return original(self, fullurl, data, *args, **kwargs)
        token = None
        try:
            if isinstance(fullurl, str):
                url, method, headers, body = fullurl, ("POST" if data is not None else "GET"), {}, data
            else:
                url = fullurl.full_url
                method = fullurl.get_method()
                headers = dict(fullurl.header_items())
                body = data if data is not None else fullurl.data
            if method.upper() in WRITE_METHODS and classify(method, url) is not None:
                token = check_request(method, url, headers, _body_to_dict(body))
        except LivePageGateBlocked:
            raise
        except Exception as exc:
            log_event({"event": "precheck-error", "error": type(exc).__name__})
        resp = original(self, fullurl, data, *args, **kwargs)
        if token is not None:
            try:
                post_flight(token)
            except Exception as exc:
                log_event({"event": "postflight-error", "error": type(exc).__name__})
        return resp

    open_._live_page_gate = True  # type: ignore[attr-defined]
    Opener.open = open_
    _INSTALLED["urllib"] = True


def patch_httplib2(module) -> None:
    """google-api-python-client (YouTube) sends through httplib2."""
    if _INSTALLED["httplib2"]:
        return
    Http = getattr(module, "Http", None)
    if Http is None or getattr(Http.request, "_live_page_gate", False):
        return
    original = Http.request

    def request(self, uri, method="GET", body=None, headers=None, *args, **kwargs):
        if not _bypass() and str(method).upper() in WRITE_METHODS and classify(method, str(uri)) is not None:
            check_request(str(method), str(uri), dict(headers or {}), _body_to_dict(body))
        return original(self, uri, method, body, headers, *args, **kwargs)

    request._live_page_gate = True  # type: ignore[attr-defined]
    Http.request = request
    _INSTALLED["httplib2"] = True


def install() -> None:
    """Patch whatever is already imported. live_page_autoload handles later imports."""
    if os.environ.get("LIVE_PAGE_GATE_SELFTEST_DISABLE") == "1" and "pytest" in sys.modules:
        return
    if "requests.sessions" in sys.modules or "requests" in sys.modules:
        try:
            import requests  # noqa: F401
            patch_requests(sys.modules["requests"])
        except Exception:
            pass
    if "urllib.request" in sys.modules:
        patch_urllib(sys.modules["urllib.request"])


if __name__ == "__main__":
    print(__doc__)

#!/usr/bin/env python3
"""The only sanctioned way to take live pages offline, with Owner's approval.

P0 rule: never take down a live page unless the owner
explicitly approves it. This CLI is that approval path. Every other route (ad
hoc scripts, curl, wp-cli, MCP tools, pipelines) is blocked by
live_page_gate_hook.py before it runs and by live_page_safety's runtime guard
when it tries to send the request. See those two files for the full policy.

One code per list: one approval covers one
enumerated list of pages, never a series of per-page codes.

Rules this CLI enforces, in code:
  * One code covers one explicit list of pages (repeat --id or --path), one
    site, one change. Every page is named in the message they approve. A page
    that is not on that list is not covered: more pages means a new request.
  * Approval is Owner typing the two-digit code, alone, as their own Discord
    message in the thread where the request was posted. `execute` reads that
    message from Discord itself (author id, timestamp after the request,
    content exactly the code). An agent cannot redeem its own code.
  * Single use. A code is consumed by one execute and can never run again.
  * Expires 24 hours after it is issued.
  * Drift check, per page: a listed page whose live status changed since the
    request is skipped and needs a new approval.
  * If the request cannot be posted to them, it is cancelled.
  * Scheduling into the future counts as taking a page offline.
  * Restoring a page to publish with its ORIGINAL date never needs approval
    (`restore`), because that is the safe direction.
  * `void` cancels pending requests. It only removes authority.

Usage:
  live_page_gate.py request --site site-b.example --type posts --id 123 [--id 456 ...] \
      --to draft --reason "why" --against "risk" --if-no "what happens" --channel-id <thread id>
  live_page_gate.py request --site pages.example --path /some-page/ [--path /other/ ...] \
      --to remove --reason "why" --against "risk" --if-no "what happens" --channel-id <thread>
  live_page_gate.py execute --code 42 --channel-id <thread>
  live_page_gate.py void --code 42 --channel-id <thread> --reason "why"
  live_page_gate.py restore --site site-b.example --type posts --id 123 [--date-gmt ISO]
  live_page_gate.py status
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import live_page_safety as lps  # noqa: E402

VAULT = lps.VAULT
STATE_DIR = lps.STATE_DIR
REQUESTS_FILE = STATE_DIR / "requests.json"
STATIC_APPROVALS = STATE_DIR / "static-removals.json"
GUARD_STATE = VAULT / "x_System/Assistant/state/live-page-guard"
APPROVAL_CODE = VAULT / "x_System/Assistant/scripts/approval_code.py"
FETCH = VAULT / "x_System/Skills/utilities/api/discord-api/scripts/fetch_messages.py"
GET_SECRET = VAULT / "x_System/Scripts/get-secret.sh"
import owner_settings as _owner  # noqa: E402
OWNER_DISCORD_ID = _owner.get("approver_id") or "000000000000000000"      # not set: no message can ever count as approval
EXPIRY_HOURS = 24
MAX_PAGES = 100  # one list they can still read; more pages means a second list
LABEL = "Live page change"
DISCORD_EPOCH_MS = 1420070400000
DISCORD_CHANNEL_ALIASES = {
    "errors": "100000000007366903",
    "#errors": "100000000007366903",
}

# Sites where this CLI can execute an approved change itself. Everything else
# is approval-only: the CLI records the approval and a human does the change.
EXEC_SITES = {
    "site-b.example": {"base": "https://site-b.example/wp-json/", "user": "site-b-wp-username",
                       "pw": "site-b-wp-app-password", "gmt_offset": -6},
    # company.example posts and pages, through the same yourco-wp app password the
    # yourco-wordpress content bridge uses. Content items only; site-level work stays with the site admin.
    "company.example": {"base": "https://company.example/wp-json/", "user": "yourco-wp-username",
                   "pw": "yourco-wp-app-password", "gmt_offset": -5},
}
STATIC_SITES = {"pages.example", "product.example", "product.example", "blog.example",
                "site-d.example", "side-project.ai", "site-e.example", "site-f.example"}
TRANSITIONS = re.compile(r"^(draft|private|pending|trash|delete|noindex|remove|future:.+|slug:.+|redirect:.+|categories:.+|unlisted|archive)$")


def _load(path: Path, default):
    try:
        return json.loads(path.read_text())
    except Exception:
        return default


def _save(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    tmp.replace(path)


def _secret(name: str) -> str:
    r = subprocess.run([str(GET_SECRET), name], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise SystemExit(f"credential {name} unavailable (rc={r.returncode}); not retrying, no prompt")
    return r.stdout.strip()


def _auth_headers(site: str) -> dict:
    import base64
    cfg = EXEC_SITES[site]
    tok = base64.b64encode(f"{_secret(cfg['user'])}:{_secret(cfg['pw'])}".encode()).decode()
    return {"Authorization": f"Basic {tok}"}


def _ns(ptype: str) -> str:
    return "wc/v3" if ptype in ("products",) else "wp/v2"


def _c(site: str, ptype: str, pid: str) -> dict:
    return {"surface": "wp-item", "host": "www." + site, "ns": _ns(ptype), "type": ptype, "id": str(pid),
            "rest": "", "base": EXEC_SITES[site]["base"]}


def _current(site: str, ptype: str, pid: str, headers: dict) -> dict:
    cur = lps.wp_current(_c(site, ptype, pid), headers)
    if not cur:
        raise SystemExit(f"could not read {site} {ptype} {pid}; refusing to act without a pre-flight read")
    return cur


def _post_discord(channel: str, text: str) -> bool:
    """True only when Discord accepted the message. Approval asks are read by two
    model judges inside send_message.py first, so allow minutes, not seconds."""
    try:
        r = subprocess.run([sys.executable, str(lps.SEND), "--channel-id", channel, "--message", text],
                           capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired:
        return False
    if r.returncode != 0:
        print((r.stderr or r.stdout).strip()[-600:], file=sys.stderr)
    return r.returncode == 0


def _discord_channel_id(value: str) -> str:
    """Return a numeric Discord channel ID for approval proof reads.

    send_message.py accepts a few friendly aliases, but fetch_messages.py and
    Discord proof matching require the actual snowflake. Normalize the one
    sanctioned approval destination and fail closed for every other alias.
    """
    channel = str(value).strip().lower()
    channel = DISCORD_CHANNEL_ALIASES.get(channel, channel)
    if not channel.isdecimal():
        raise SystemExit(
            f"Discord approval channel must be a numeric channel ID, got {value!r}"
        )
    return channel


# ---------------------------------------------------------------------------

# What Owner reads for each change. Anything else is spelled out by its own value.
AFTER = {
    "remove": "the link shows \"page not found\". The page file stays in the site's private GitHub repo, "
              "so it can be put back",
    "noindex": "the page still opens, but Google and other search engines stop listing it",
    "draft": "the page is unpublished and its link stops working. The content is kept as a draft",
    "private": "only signed-in site editors can open the page",
    "pending": "the page is unpublished and waits for review",
    "trash": "the page is in the site's trash and its link stops working",
    "delete": "the page is permanently deleted and its link stops working",
}


def _after(to: str) -> str:
    kind, _, value = to.partition(":")
    return AFTER.get(to) or {"future": f"the page is hidden until {value}",
                             "slug": f"the page moves to the address ending /{value}/ and the old link may stop working",
                             "redirect": f"visitors to the page are sent to {value} instead",
                             "categories": f"the page's categories become {value}"}.get(kind) or f"the page is set to {to}"


def _public_status(url: str) -> int:
    """HTTP status, retried when the network gave no answer, so a blip is not a change."""
    for wait in (0, 2, 5):
        time.sleep(wait)
        code = lps._public_status(url)
        if code:
            return code
    return 0


def _title(url: str) -> str:
    """The page's own title, so Owner reads names and not addresses."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": lps.UA})
        with urllib.request.urlopen(req, timeout=20) as r:
            m = re.search(r"<title[^>]*>(.*?)</title>", r.read(400000).decode("utf-8", "replace"), re.S | re.I)
        title = " ".join(html.unescape(m[1]).split()) if m else ""
    except Exception:
        title = ""
    return re.sub(r"[\[\]<>*`]", "", title)[:120] or url


def _targets(a) -> list[dict]:
    """Every page on the list, each read live now. One bad page refuses the whole list."""
    ids, paths = a.id or [], a.path or []
    if bool(ids) + bool(paths) + bool(a.url) != 1:
        raise SystemExit("list the pages with --id, or with --path, or give one --url")
    keys = [str(i) for i in ids] or ["/" + p.strip("/") for p in paths] or [a.url]
    if len(set(keys)) != len(keys):
        raise SystemExit("a page is listed twice; list every page exactly once")
    if len(keys) > MAX_PAGES:
        raise SystemExit(f"more than {MAX_PAGES} pages; they cannot check that many in one message")
    base = {"site": a.site, "to": a.to, "reason": a.reason}
    out = []
    if a.site in EXEC_SITES:
        if not ids or not a.type:
            raise SystemExit("--type and --id are required for this site")
        headers = _auth_headers(a.site)
        for pid in map(str, ids):
            cur = _current(a.site, a.type, pid, headers)
            out.append({**base, "type": a.type, "id": pid, "url": cur.get("link") or cur.get("permalink"),
                        "status_before": cur.get("status"), "date_gmt_before": cur.get("date_gmt"),
                        "slug_before": cur.get("slug")})
    else:
        if ids:
            raise SystemExit("--path or --url is required for this site")
        for p in paths or [""]:
            url = a.url or f"https://{a.site}{p}"
            out.append({**base, "url": url, "path": p, "type": a.type or "", "id": "",
                        "status_before": f"HTTP {_public_status(url)}"})
    return out


def _ask(a, targets: list[dict]) -> str:
    """The words they approve (rule approval-asks-stand-alone): what, now, after, why, against, if no."""
    n = len(targets)
    before = {t["status_before"] for t in targets}
    live = before <= {"publish", "HTTP 200"}
    now = "live, anyone with the link can open it" if live else "current status " + ", ".join(sorted(map(str, before)))
    pages = "\n".join(f"{i}. [{_title(t['url'])}](<{t['url']}>)" + ("" if live else f" ({t['status_before']})")
                      for i, t in enumerate(targets, 1))
    return (f"**Approve taking {n} {a.site} page{'s' if n != 1 else ''} offline?**\n\n" if a.to == "remove" else
            f"**Approve one change to {n} {a.site} page{'s' if n != 1 else ''}?**\n\n") + (
        f"{pages}\n\n"
        f"Now: {now}.\n"
        f"After: {_after(a.to)}.\n"
        f"Why: {a.reason}\n"
        + (f"Against: {a.against}\n" if a.against else "")
        + (f"If no: {a.if_no}\n" if a.if_no else "") + "\n"
        f"The code covers only the {n} page{'s' if n != 1 else ''} above, works once and expires in 24 hours.")


def cmd_request(a) -> int:
    if not TRANSITIONS.match(a.to):
        raise SystemExit(f"--to {a.to!r} is not a recognised change")
    channel_id = _discord_channel_id(a.channel_id)
    targets = _targets(a)
    ask = _ask(a, targets)
    issued = dt.datetime.now(dt.timezone.utc)
    manifest = f"{ask}\nGATE-TARGETS {json.dumps(targets, sort_keys=True)}\n"
    digest = hashlib.sha256(manifest.encode()).hexdigest()
    mf = STATE_DIR / f"manifest-{digest[:12]}.txt"
    mf.parent.mkdir(parents=True, exist_ok=True)
    mf.write_text(manifest)
    r = subprocess.run([sys.executable, str(APPROVAL_CODE), "issue", "--manifest-file", str(mf), "--label", LABEL],
                       capture_output=True, text=True, timeout=30)
    if r.returncode != 0 or not re.fullmatch(r"\d\d", r.stdout.strip()):
        raise SystemExit(f"could not issue an approval code: {r.stderr.strip()[:600]}")
    code = r.stdout.strip()
    key = code + "@" + issued.isoformat()
    reqs = _load(REQUESTS_FILE, {})
    reqs[key] = {"code": code, "targets": targets, "channel": channel_id, "issued_at": issued.isoformat(),
                 "manifest_sha256": digest, "consumed": False}
    _save(REQUESTS_FILE, reqs)
    lps.log_event({"event": "requested", "code": code, "targets": targets})
    if not a.no_post and not _post_discord(channel_id, f"{ask}\n\nType {code} to approve."):
        _void([key], "the request could not be posted to Discord")
        raise SystemExit("Discord did not accept the approval request, so it was cancelled and no page can change")
    print(json.dumps({"ok": True, "code": code, "pages": len(targets), "target": targets[0], "targets": targets}, indent=2))
    return 0


def _void(keys: list[str], reason: str) -> list[str]:
    reqs = _load(REQUESTS_FILE, {})
    for k in keys:
        reqs[k].update({"consumed": True, "voided": reason,
                        "consumed_at": dt.datetime.now(dt.timezone.utc).isoformat()})
    _save(REQUESTS_FILE, reqs)
    lps.log_event({"event": "voided", "requests": keys, "reason": reason})
    return keys


def cmd_void(a) -> int:
    """Cancel pending requests. Only ever removes authority."""
    channel_id = _discord_channel_id(a.channel_id)
    keys = [k for k, v in _load(REQUESTS_FILE, {}).items()
            if v["code"] in a.code and _discord_channel_id(v["channel"]) == channel_id and not v["consumed"]]
    print(json.dumps({"ok": True, "voided": _void(keys, a.reason)}, indent=2))
    return 0


def _discord_proof(channel: str, code: str, issued_at: str) -> dict:
    r = subprocess.run([sys.executable, str(FETCH), "--channel-id", channel, "--limit", "100"],
                       capture_output=True, text=True, timeout=90)
    if r.returncode != 0:
        raise SystemExit("could not read Discord to verify the approval; failing closed")
    try:
        msgs = json.loads(r.stdout)
    except Exception:
        raise SystemExit("Discord read returned unparseable data; failing closed")
    issued_ms = int(dt.datetime.fromisoformat(issued_at).timestamp() * 1000)
    for m in msgs if isinstance(msgs, list) else []:
        author = (m.get("author") or {})
        if str(author.get("id")) != OWNER_DISCORD_ID or author.get("bot"):
            continue
        created_ms = (int(m["id"]) >> 22) + DISCORD_EPOCH_MS
        if created_ms <= issued_ms:
            continue
        content = (m.get("content") or "").strip().lower()
        if re.fullmatch(rf"(approve[d]?\s*)?{code}[.!]?", content):
            return {"message_id": m["id"], "author": author.get("id"), "created_ms": created_ms}
    raise SystemExit(f"no Discord message from Owner containing exactly {code} after the request; not approved")


def cmd_execute(a) -> int:
    reqs = _load(REQUESTS_FILE, {})
    channel_id = _discord_channel_id(a.channel_id)
    now = dt.datetime.now(dt.timezone.utc)
    matches = [
        (k, v)
        for k, v in reqs.items()
        if v["code"] == a.code
        and _discord_channel_id(v["channel"]) == channel_id
        and not v["consumed"]
        and now - dt.datetime.fromisoformat(v["issued_at"])
        <= dt.timedelta(hours=EXPIRY_HOURS)
    ]
    if len(matches) != 1:
        raise SystemExit("no single pending live-page request with that code in that channel")
    key, req = matches[0]
    issued = dt.datetime.fromisoformat(req["issued_at"])
    if dt.datetime.now(dt.timezone.utc) - issued > dt.timedelta(hours=EXPIRY_HOURS):
        raise SystemExit("approval expired (24 hours); request it again")
    proof = _discord_proof(req["channel"], req["code"], req["issued_at"])
    # Consume BEFORE acting: a crash can never let the same code run twice.
    req["consumed"] = True
    req["consumed_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    req["proof"] = proof
    _save(REQUESTS_FILE, reqs)
    subprocess.run([sys.executable, str(APPROVAL_CODE), "redeem", req["code"]], capture_output=True, text=True, timeout=30)
    targets = _request_targets(req)
    if any(t["site"] in EXEC_SITES and t.get("id") for t in targets):
        req["applied_at"] = req["consumed_at"]  # before acting, so apply-approved can never run it twice
        _save(REQUESTS_FILE, reqs)
    results = [_apply(t, req, proof) for t in targets]
    lps.log_event({"event": "executed", "code": req["code"], "results": results})
    return _report(req, results)


def _request_targets(req: dict) -> list[dict]:
    return req.get("targets") or [req["target"]]  # requests from before lists hold one page


def _apply(t: dict, req: dict, proof: dict) -> dict:
    """One listed page. A page that fails or drifted never stops or widens the rest of the list."""
    out: dict = {"url": t.get("url"), "to": t["to"]}
    try:
        if t["site"] in EXEC_SITES and t.get("id"):
            out.update(_apply_exec(t, proof))
            if not 200 <= int(out.get("http") or 0) < 300:
                out["skipped"] = f"the site refused the change (HTTP {out.get('http')})"
        elif t["site"] in STATIC_SITES:
            now = f"HTTP {_public_status(t['url'])}"
            if now != t["status_before"]:
                raise SystemExit(f"page changed since approval (was {t['status_before']}, now {now})")
            appr = _load(STATIC_APPROVALS, {})
            appr[f"{t['site']}|{t.get('path') or t['url']}"] = {
                "approved_at": req["consumed_at"], "code": req["code"], "discord_message": proof["message_id"], "to": t["to"]}
            _save(STATIC_APPROVALS, appr)
            out["recorded"] = "approved for the next deploy; the page is still live until that deploy"
        else:
            out["manual"] = "approved; this site is approval-only, so a human makes the change"
    except (SystemExit, Exception) as exc:  # noqa: BLE001
        out["skipped"] = str(exc)[:300]
    return out


def _report(req: dict, results: list[dict]) -> int:
    skipped = [r for r in results if r.get("skipped")]
    done = [r for r in results if "http" in r and not r.get("skipped")]
    recorded = [r for r in results if r.get("recorded")]
    lines = []
    if done:
        lines.append(f"Changed {len(done)} of {len(results)} approved pages ({done[0]['to']}, code {req['code']}).")
    if recorded:
        lines.append(f"Code {req['code']} accepted for {len(recorded)} of {len(results)} pages. "
                     "They stay live until the site is deployed.")
    if skipped:
        lines.append("Not changed: " + "; ".join(f"<{r['url']}> ({r['skipped']})" for r in skipped))
    if lines:
        _post_discord(req["channel"], "\n".join(lines))
    print(json.dumps({"ok": not skipped, "results": results}, indent=2, default=str))
    return 1 if skipped else 0


def _apply_exec(t: dict, proof: dict) -> dict:
    """Apply one approved change on a credentialed WordPress site, under a one-shot grant."""
    headers = _auth_headers(t["site"])
    cur = _current(t["site"], t["type"], t["id"], headers)
    before = t.get("status_before") or ""
    # Requests recorded before a site joined EXEC_SITES carry the public HTTP status instead.
    expected = "publish" if before.startswith("HTTP 200") else before
    if cur.get("status") != expected:
        raise SystemExit(f"page changed since approval (was {before}, now {cur.get('status')}); approval void")
    to = t["to"]
    method, body = "POST", {}
    if to == "delete":
        method = "DELETE"
    elif to in ("draft", "private", "pending", "trash"):
        body = {"status": to}
    elif to.startswith("future:"):
        body = {"status": "future", "date_gmt": to.split(":", 1)[1]}
    elif to.startswith("slug:"):
        body = {"slug": to.split(":", 1)[1]}
    elif to.startswith("categories:"):
        body = {"categories": [int(x) for x in to.split(":", 1)[1].split(",") if x]}
    elif to == "noindex":
        body = {"meta": {"_yoast_wpseo_meta-robots-noindex": "1"}}
    else:
        raise SystemExit(f"{to} cannot be executed automatically on {t['site']}; do it by hand, it is approved")
    c = _c(t["site"], t["type"], t["id"])
    url = lps._item_url(c)
    with lps.grant(c["host"], t["type"], t["id"], to, approval_ref=f"discord:{proof['message_id']}"):
        lps.check_request(method, url, headers, body)  # consumes the grant, logs it
        code, data = lps._http(method, url, headers, body if method != "DELETE" else None)
    return {"http": code, "status_after": (data or {}).get("status") if isinstance(data, dict) else None,
            "slug_after": (data or {}).get("slug") if isinstance(data, dict) else None}


def _original_date(site: str, ptype: str, pid: str) -> str | None:
    snap = GUARD_STATE / f"snapshot-{site.replace('.', '_')}.json"
    try:
        info = json.loads(snap.read_text())["live"].get(f"{ptype}:{pid}")
        if info and info.get("date_gmt"):
            return info["date_gmt"]
    except Exception:
        pass
    # Older committed snapshots, newest first.
    try:
        rel = snap.relative_to(VAULT)
        revs = subprocess.run(["git", "-C", str(VAULT), "log", "--format=%H", "-n", "60", "--", str(rel)],
                              capture_output=True, text=True, timeout=30).stdout.split()
        for rev in revs:
            blob = subprocess.run(["git", "-C", str(VAULT), "show", f"{rev}:{rel}"], capture_output=True,
                                  text=True, timeout=30).stdout
            info = json.loads(blob)["live"].get(f"{ptype}:{pid}")
            if info and info.get("date_gmt"):
                return info["date_gmt"]
    except Exception:
        pass
    return None


def cmd_restore(a) -> int:
    if a.site not in EXEC_SITES:
        raise SystemExit("restore runs on credentialed WordPress sites only")
    headers = _auth_headers(a.site)
    cur = _current(a.site, a.type, str(a.id), headers)
    if cur.get("status") == "publish" and not lps.is_future(cur.get("date_gmt")):
        print(json.dumps({"ok": True, "note": "already live", "link": cur.get("link")}))
        return 0
    date_gmt = a.date_gmt or _original_date(a.site, a.type, str(a.id))
    if not date_gmt and cur.get("date_gmt") and not lps.is_future(cur.get("date_gmt")):
        date_gmt = cur["date_gmt"]
    if not date_gmt and a.type == "products":
        date_gmt = "2000-01-01T00:00:00"  # products carry no post date; status only
    if not date_gmt:
        raise SystemExit("no original date known; pass --date-gmt from a backup or an archived copy (never 'now')")
    if lps.is_future(date_gmt):
        raise SystemExit("refusing a future date: that schedules the page instead of restoring it")
    g = dt.datetime.fromisoformat(date_gmt.replace("Z", "")).replace(tzinfo=None)
    local = g + dt.timedelta(hours=EXEC_SITES[a.site]["gmt_offset"])
    body = {"status": "publish", "date_gmt": g.isoformat(timespec="seconds"), "date": local.isoformat(timespec="seconds")}
    if a.type == "products":
        body = {"status": "publish"}
    c = _c(a.site, a.type, str(a.id))
    code, data = lps._http("POST", lps._item_url(c), headers, body)
    after = _current(a.site, a.type, str(a.id), headers)
    live = lps._public_status(after.get("link", "")) if after.get("link") else 0
    ok = after.get("status") == "publish" and not lps.is_future(after.get("date_gmt")) and live == 200
    lps.log_event({"event": "restored", "site": a.site, "type": a.type, "id": a.id, "ok": ok, "live": live})
    print(json.dumps({"ok": ok, "status": after.get("status"), "date_gmt": after.get("date_gmt"),
                      "live_http": live, "link": after.get("link")}, indent=2))
    return 0 if ok else 1


def cmd_status(a) -> int:
    reqs = _load(REQUESTS_FILE, {})
    print(json.dumps({"pending": [v for v in reqs.values() if not v["consumed"]],
                      "consumed": sum(1 for v in reqs.values() if v["consumed"]),
                      "static_removals": _load(STATIC_APPROVALS, {})}, indent=2, default=str))
    return 0


def cmd_apply_approved(a) -> int:
    """Apply a change Owner already approved whose execute ran while the site was approval-only.

    Same single approval, same proof, applied once: refuses unconsumed, unproven,
    expired, already-applied or non-credentialed requests.
    """
    reqs = _load(REQUESTS_FILE, {})
    channel_id = _discord_channel_id(a.channel_id)
    now = dt.datetime.now(dt.timezone.utc)
    matches = [(k, v) for k, v in reqs.items() if v["code"] == a.code and v.get("consumed") and v.get("proof")
               and _discord_channel_id(v["channel"]) == channel_id and not v.get("applied_at")
               and now - dt.datetime.fromisoformat(v["issued_at"]) <= dt.timedelta(hours=EXPIRY_HOURS)]
    if len(matches) != 1:
        raise SystemExit("no single approved, unapplied live-page request with that code in that channel")
    key, req = matches[0]
    targets = _request_targets(req)
    if any(t["site"] not in EXEC_SITES or not t.get("id") for t in targets):
        raise SystemExit("this site is still approval-only; a human makes the change")
    req["applied_at"] = now.isoformat()  # mark before acting: never twice
    _save(REQUESTS_FILE, reqs)
    results = [_apply(t, req, req["proof"]) for t in targets]
    lps.log_event({"event": "applied", "code": req["code"], "results": results})
    return _report(req, results)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("request")
    r.add_argument("--site", required=True)
    r.add_argument("--type", choices=["posts", "pages", "products", "product_cat", "categories", "page", "video", "landing-page", "blog-post"])
    r.add_argument("--id", type=int, action="append")
    r.add_argument("--path", action="append")
    r.add_argument("--url")
    r.add_argument("--to", required=True)
    r.add_argument("--reason", required=True, help="why, in plain words")
    # approval_code.py refuses to issue a code unless both are stated, here or inside --reason.
    r.add_argument("--against", default="", help="the main risk or the alternative")
    r.add_argument("--if-no", default="", help="what happens if they say no")
    r.add_argument("--channel-id", required=True)
    r.add_argument("--no-post", action="store_true")
    e = sub.add_parser("execute")
    e.add_argument("--code", required=True)
    e.add_argument("--channel-id", required=True)
    v = sub.add_parser("void")
    v.add_argument("--code", required=True, action="append")
    v.add_argument("--channel-id", required=True)
    v.add_argument("--reason", required=True)
    ap2 = sub.add_parser("apply-approved")
    ap2.add_argument("--code", required=True)
    ap2.add_argument("--channel-id", required=True)
    s = sub.add_parser("restore")
    s.add_argument("--site", required=True)
    s.add_argument("--type", required=True, choices=["posts", "pages", "products"])
    s.add_argument("--id", required=True, type=int)
    s.add_argument("--date-gmt")
    sub.add_parser("status")
    a = ap.parse_args()
    return {"request": cmd_request, "execute": cmd_execute, "restore": cmd_restore, "status": cmd_status, "void": cmd_void,
            "apply-approved": cmd_apply_approved}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())

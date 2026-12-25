#!/usr/bin/env python3
"""Dropbox Sign (formerly HelloSign) read client for the vault.

Read-only by design: account, list, get, files. There is no send, cancel,
remind or update command. Sending a document for signature is a one-way
action that needs Owner's approval of the exact document and recipients
(see SKILL.md), so it is deliberately not wired here.

The API key comes from Keychain through get-secret.sh (slot
dropbox-sign-api-key, no prompt, bounded failure). It is held in process
memory only: never printed, never in argv, env or a file.

Usage:
  dropbox_sign.py account
  dropbox_sign.py list [--all-team] [--query Q] [--page N] [--page-size N] [--pending] [--json]
  dropbox_sign.py get <signature_request_id> [--json]
  dropbox_sign.py files <signature_request_id> [--type pdf|zip] [--out DIR]
  dropbox_sign.py probe          # one live read; prints no names, emails or document titles
  dropbox_sign.py lookup <name|email|domain> [...] [--json] [--refresh]
                                 # research lookup: every agreement with a company or person
  dropbox_sign.py index [--refresh]   # rebuild the local team index

Every HTTP call takes a cross-process lock first, so callers never need to
run lists "one at a time" themselves: Dropbox Sign refuses parallel list
calls with "409 conflict ... need to be run in serial".
"""
import argparse
import base64
import contextlib
import fcntl
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

VAULT = os.path.abspath(os.path.join(os.path.dirname(__file__), *[".."] * 6))
GET_SECRET = os.path.join(VAULT, "x_System/Scripts/get-secret.sh")
SLOT = "dropbox-sign-api-key"
BASE = "https://api.hellosign.com/v3"
DEFAULT_OUT = os.path.join(VAULT, "x_System/Attachments/Dropbox Sign")
# Local state lives outside the vault (third-party names and emails, never git).
STATE_DIR = os.environ.get("DROPBOX_SIGN_STATE_DIR", os.path.expanduser("~/.cache/harness/dropbox-sign"))
LOCK_PATH = os.path.join(STATE_DIR, "api.lock")
INDEX_PATH = os.path.join(STATE_DIR, "team-index.json")
INDEX_MAX_AGE = 24 * 3600


@contextlib.contextmanager
def api_lock(timeout=300):
    """Serialize every Dropbox Sign call across processes on this host."""
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(LOCK_PATH, "a") as fh:
        t0 = time.time()
        while True:
            try:
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.time() - t0 > timeout:
                    raise DropboxSignError(0, "lock_timeout", "another Dropbox Sign call held the lock for %ss" % timeout)
                time.sleep(0.5)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


class DropboxSignError(Exception):
    def __init__(self, status, code, message):
        super().__init__("%s %s: %s" % (status, code, message))
        self.status, self.code, self.message = status, code, message


def read_key():
    try:
        out = subprocess.run([GET_SECRET, SLOT], capture_output=True, timeout=20)
    except subprocess.TimeoutExpired:
        raise DropboxSignError(0, "keychain_timeout", "get-secret.sh timed out")
    key = out.stdout.decode().strip()
    if out.returncode != 0 or not key:
        raise DropboxSignError(0, "key_missing",
                               "Keychain slot %s is empty or unreadable. The owner saves the key with "
                               "keychain_login_write.py --prompt (see SKILL.md)." % SLOT)
    return key


class Client:
    def __init__(self, key=None, opener=None):
        self._key = key
        self._open = opener or urllib.request.urlopen

    def _auth(self):
        if self._key is None:
            self._key = read_key()
        return "Basic " + base64.b64encode((self._key + ":").encode()).decode()

    def get(self, path, params=None, raw=False, retries=4):
        url = BASE + path
        if params:
            url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        for attempt in range(retries):
            req = urllib.request.Request(url, headers={"Authorization": self._auth(),
                                                       "User-Agent": "vault-dropbox-sign/1.0"})
            try:
                with api_lock(), self._open(req, timeout=60) as r:
                    body = r.read()
                    return body if raw else json.loads(body)
            except urllib.error.HTTPError as e:
                if e.code in (409, 429, 500, 502, 503) and attempt < retries - 1:
                    time.sleep(3 * (attempt + 1))  # 409 = files still being prepared
                    continue
                try:
                    err = json.loads(e.read()).get("error", {})
                except Exception:
                    err = {}
                raise DropboxSignError(e.code, err.get("error_name", "http_error"),
                                       err.get("error_msg", str(e.reason)))
            except urllib.error.URLError as e:
                if attempt < retries - 1:
                    time.sleep(2)
                    continue
                raise DropboxSignError(0, "network", str(e.reason))

    def account(self):
        return self.get("/account")["account"]

    def list(self, all_team=False, query=None, page=1, page_size=100):
        return self.get("/signature_request/list", {
            "account_id": "all" if all_team else None, "query": query,
            "page": page, "page_size": page_size})

    def list_all(self, all_team=False, query=None, max_pages=50):
        out, page = [], 1
        while page <= max_pages:
            d = self.list(all_team, query, page, 100)
            out += d.get("signature_requests", [])
            info = d.get("list_info", {})
            if page >= info.get("num_pages", 1):
                break
            page += 1
        return out

    def request(self, rid):
        return self.get("/signature_request/" + urllib.parse.quote(rid))["signature_request"]

    def files(self, rid, file_type="pdf"):
        return self.get("/signature_request/files/" + urllib.parse.quote(rid),
                        {"file_type": file_type}, raw=True)


def status_of(sr):
    if sr.get("is_declined"):
        return "declined"
    if sr.get("is_complete"):
        return "complete"
    sigs = sr.get("signatures", [])
    done = sum(1 for s in sigs if s.get("status_code") == "signed")
    return "pending %d/%d signed" % (done, len(sigs))


def when(ts):
    return time.strftime("%Y-%m-%d", time.localtime(ts)) if ts else "?"


def summary_line(sr):
    signers = ", ".join("%s <%s> %s" % (s.get("signer_name") or "", s.get("signer_email_address"),
                                         s.get("status_code")) for s in sr.get("signatures", []))
    return "%s | %s | %s | from %s | %s | id %s" % (
        when(sr.get("created_at")), status_of(sr), sr.get("title"),
        sr.get("requester_email_address"), signers, sr.get("signature_request_id"))


def signed_dates(sr):
    return sorted({when(s.get("signed_at")) for s in sr.get("signatures", []) if s.get("signed_at")})


def slim(sr):
    """Compact record for the local index and research output (no file contents)."""
    return {"id": sr.get("signature_request_id"), "title": sr.get("title"),
            "created": when(sr.get("created_at")), "status": status_of(sr),
            "complete": bool(sr.get("is_complete")), "from": sr.get("requester_email_address"),
            "signed": signed_dates(sr),
            "signers": [{"name": s.get("signer_name") or "", "email": s.get("signer_email_address") or "",
                         "status": s.get("status_code"), "signed": when(s.get("signed_at")) if s.get("signed_at") else ""}
                        for s in sr.get("signatures", [])],
            "cc": [c for c in (sr.get("cc_email_addresses") or [])],
            "url": "https://app.hellosign.com/home/manage?guid=%s" % sr.get("signature_request_id")}


def refresh_in_background():
    """Start one detached index rebuild unless one started in the last hour."""
    os.makedirs(STATE_DIR, exist_ok=True)
    marker = os.path.join(STATE_DIR, "refresh.started")
    if os.path.exists(marker) and time.time() - os.path.getmtime(marker) < 3600:
        return
    open(marker, "w").close()
    log = open(os.path.join(STATE_DIR, "refresh.log"), "a")
    subprocess.Popen([sys.executable, os.path.abspath(__file__), "index", "--refresh"],
                     stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)


def load_index(client, refresh=False, cached_only=False):
    """The local team index. A stale index is still used (live queries cover recent requests)
    while a background rebuild runs; only `index --refresh` or --refresh rebuilds inline."""
    exists = os.path.exists(INDEX_PATH)
    if exists and not refresh:
        if time.time() - os.path.getmtime(INDEX_PATH) > INDEX_MAX_AGE:
            refresh_in_background()
        with open(INDEX_PATH) as f:
            return json.load(f)
    if cached_only:
        refresh_in_background()
        raise DropboxSignError(0, "index_building", "team index not built yet; a rebuild started")
    rows = {}
    # Plain paging over the whole team drifts (returning duplicates and
    # dropping records), so walk small date slices instead: a year, split into months when it is large.
    for year in range(2012, int(time.strftime("%Y")) + 1):
        q = "created:[%d-01-01 TO %d-12-31]" % (year, year)
        first = client.list(True, q, 1, 100)
        if first.get("list_info", {}).get("num_results", 0) <= 200:
            slices = [q]
        else:
            slices = ["created:[%d-%02d-01 TO %d-%02d-31]" % (year, m, year, m) for m in range(1, 13)]
        for sq in slices:
            for r in client.list_all(all_team=True, query=sq, max_pages=20):
                rows[r["signature_request_id"]] = slim(r)
    # Pages often hold fewer rows than their size even mid-list (the API hides some requests from
    # this key), so take the union of the date-slice walk and one plain walk for the widest net.
    for r in client.list_all(all_team=True, max_pages=100):
        rows.setdefault(r["signature_request_id"], slim(r))
    rows = sorted(rows.values(), key=lambda r: r["created"], reverse=True)
    os.makedirs(STATE_DIR, exist_ok=True)
    tmp = INDEX_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(rows, f)
    os.chmod(tmp, 0o600)
    os.replace(tmp, INDEX_PATH)
    return rows


def _norm(t):
    return " ".join("".join(ch.lower() if ch.isalnum() or ch in "@." else " " for ch in t).split())


def matches(rec, term):
    """Does an index record mention this company, person, email or domain?"""
    t = _norm(term)
    if not t:
        return False
    emails = [s["email"].lower() for s in rec["signers"]] + [c.lower() for c in rec.get("cc", [])]
    if "@" in t:
        return t in emails
    if "." in t and " " not in t:  # a domain: acme.com matches person@example.com or @sub.acme.com
        return any(e.endswith("@" + t) or e.endswith("." + t) for e in emails)
    hay = _norm(" ".join([rec.get("title") or ""] + [s["name"] for s in rec["signers"]]))
    toks = set(hay.split())
    return all(w in toks for w in t.split())


def lookup(client, terms, refresh=False, cached_only=False):
    """Live API query per term (fresh), plus the local team index (domains, fuzzy names)."""
    found, notes = {}, []
    for t in terms:
        q = t if "@" not in t else "to:" + t
        if "." in t and "@" not in t and " " not in t:
            q = None  # the API cannot search by domain; the index does
        if q:
            try:
                for r in client.list_all(all_team=True, query=q, max_pages=5):
                    found[r["signature_request_id"]] = slim(r)
            except DropboxSignError as e:
                notes.append("live query %r failed: %s" % (t, e))
    try:
        idx = load_index(client, refresh, cached_only)
        for rec in idx:
            if any(matches(rec, t) for t in terms):
                found.setdefault(rec["id"], rec)
    except DropboxSignError as e:
        notes.append("team index unavailable: %s" % e)
    rows = sorted(found.values(), key=lambda r: r["created"], reverse=True)
    return rows, notes


def lookup_line(r):
    who = "; ".join("%s <%s> %s%s" % (s["name"], s["email"], s["status"], (" " + s["signed"]) if s["signed"] else "")
                    for s in r["signers"])
    return "%s | %s | %s | sent by %s | %s | id %s" % (r["created"], r["status"], r["title"], r["from"], who, r["id"])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("account")
    sub.add_parser("probe")
    pl = sub.add_parser("list")
    pl.add_argument("--all-team", action="store_true", help="every team member's requests (account_id=all)")
    pl.add_argument("--query")
    pl.add_argument("--page", type=int)
    pl.add_argument("--page-size", type=int, default=100)
    pl.add_argument("--pending", action="store_true", help="only requests not complete and not declined")
    pl.add_argument("--json", action="store_true")
    pg = sub.add_parser("get")
    pg.add_argument("id")
    pg.add_argument("--json", action="store_true")
    pf = sub.add_parser("files")
    pf.add_argument("id")
    pf.add_argument("--type", choices=["pdf", "zip"], default="pdf")
    pf.add_argument("--out", default=DEFAULT_OUT)
    pk = sub.add_parser("lookup", help="every agreement with a company, person, email or domain")
    pk.add_argument("terms", nargs="+")
    pk.add_argument("--json", action="store_true")
    pk.add_argument("--refresh", action="store_true", help="rebuild the team index first")
    pi = sub.add_parser("index", help="build or refresh the local team index")
    pi.add_argument("--refresh", action="store_true")
    a = ap.parse_args(argv)
    c = Client()
    try:
        if a.cmd in ("account", "probe"):
            acct = c.account()
            safe = {k: acct.get(k) for k in ("email_address", "account_id", "role_code", "team_id",
                                               "is_paid_hs", "quotas", "is_locked")}
            if a.cmd == "probe":
                d = c.list(all_team=bool(acct.get("team_id")), page_size=5)
                safe = {"ok": True, "has_team": bool(acct.get("team_id")), "is_paid": acct.get("is_paid_hs"),
                        "requests_visible": d.get("list_info", {}).get("num_results")}
            print(json.dumps(safe, indent=1))
        elif a.cmd == "list":
            if a.page:
                rows = c.list(a.all_team, a.query, a.page, a.page_size).get("signature_requests", [])
            else:
                rows = c.list_all(a.all_team, a.query)
            if a.pending:
                rows = [r for r in rows if not r.get("is_complete") and not r.get("is_declined")]
            if a.json:
                print(json.dumps(rows, indent=1))
            else:
                for r in rows:
                    print(summary_line(r))
                print("(%d requests)" % len(rows))
        elif a.cmd == "lookup":
            rows, notes = lookup(c, a.terms, a.refresh)
            if a.json:
                print(json.dumps({"terms": a.terms, "results": rows, "notes": notes}, indent=1))
            else:
                for r in rows:
                    print(lookup_line(r))
                for n in notes:
                    print("NOTE " + n)
                print("(%d agreements for %s; signed copy: dropbox_sign.py files <id>)" % (len(rows), ", ".join(a.terms)))
        elif a.cmd == "index":
            rows = load_index(c, refresh=a.refresh)
            print(json.dumps({"index": INDEX_PATH, "requests": len(rows)}))
        elif a.cmd == "get":
            sr = c.request(a.id)
            print(json.dumps(sr, indent=1) if a.json else summary_line(sr))
        elif a.cmd == "files":
            sr = c.request(a.id)
            data = c.files(a.id, a.type)
            os.makedirs(a.out, exist_ok=True)
            name = "".join(ch if ch.isalnum() or ch in " -_." else "_" for ch in (sr.get("title") or a.id))
            path = os.path.join(a.out, "%s %s.%s" % (when(sr.get("created_at")), name[:120].strip(), a.type))
            with open(path, "wb") as f:
                f.write(data)
            print(json.dumps({"saved": path, "bytes": len(data), "status": status_of(sr)}))
    except DropboxSignError as e:
        print("ERROR %s %s: %s" % (e.status, e.code, e.message), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

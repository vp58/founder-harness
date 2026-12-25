"""Sheet-backed Site B alternatives queue, using the existing content-cron GWS adapter.

The existing Posts tab is authoritative. The old AEO JSON is historical only.
All writes resolve columns by fresh headers and re-read the complete edited row.
"""
from __future__ import annotations
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs

import datetime as dt
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from zoneinfo import ZoneInfo

VAULT = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(VAULT / "x_System/Skills/marketing/websites/yourcompany/scripts"))
from gws_fallback import gws_run


class WritebackFailed(RuntimeError):
    """The page is LIVE; only the sheet bookkeeping failed.

    Raised instead of a bare RuntimeError so a caller, a log reader or an
    alert can tell "the publish failed" (a real failure) apart from "the
    publish worked and the sheet write did not" (a bookkeeping problem).
    A successfully published page can be misclassified as verify_failed
    when a Google timeout during writeback is indistinguishable from the
    publishing process failing. The message always names the live URL when available.
    """


# Writebacks that could not land are journalled here; the next run's recover()
# path re-reads WordPress and repairs the row without a human touching it.
JOURNAL_PATH = Path(
    os.environ.get("XDG_STATE_HOME", os.path.expanduser("~/.local/state"))
) / "harness" / "sheet-writeback" / "site-b-alternatives.json"


def journal_pending(slug, fields, reason):
    try:
        JOURNAL_PATH.parent.mkdir(parents=True, exist_ok=True)
        entries = []
        if JOURNAL_PATH.exists():
            loaded = json.loads(JOURNAL_PATH.read_text() or "[]")
            entries = [e for e in loaded if e.get("slug") != slug]
        entries.append({"slug": slug, "fields": {k: str(v) for k, v in fields.items()},
                        "reason": str(reason)[:400], "recorded_at": now()})
        JOURNAL_PATH.write_text(json.dumps(entries, indent=2))
    except Exception as exc:  # noqa: BLE001 - journalling must never fail a run
        print(f"[writeback] could not journal {slug}: {exc}", file=sys.stderr)

SHEET = "GOOGLE_FILE_ID"
TAB = "Posts"
SHEET_URL = f"https://docs.google.com/spreadsheets/d/{SHEET}/edit#gid=0"
THREAD = "100000000006033909"
HEADERS = ["Post Title", "Type", "Target Keyword", "Status", "Published URL",
           "Publish Date", "WP ID", "Notes", "Target Slug", "Lane", "Priority",
           "Scheduled Publish Date", "Claim Token", "Claimed At", "Updated At",
           "QA Status", "QA Report", "Discord Message ID", "Discord URL",
           "Discord Status", "Last Error", "Source URL", "Completed At",
           "Page Type", "Attempt Count", "Competitor"]
ET = ZoneInfo(_owner_settings.time_zone())


def now():
    return dt.datetime.now(ET).isoformat(timespec="seconds")


def preflight():
    subprocess.run(["bash", str(VAULT / "x_System/Skills/utilities/gws-auth/scripts/preflight.sh")],
                   check=True, stdout=sys.stderr, timeout=60)


def api(args):
    p = gws_run(args, timeout=90)
    if p.returncode:
        raise RuntimeError(f"GWS failed: {p.stderr[-600:]}")
    data = json.loads(p.stdout[p.stdout.find("{"):])
    if "error" in data:
        raise RuntimeError(f"GWS API error: {data['error']}")
    return data


def col(n):
    value = ""
    while n:
        n, rem = divmod(n - 1, 26)
        value = chr(65 + rem) + value
    return value


def read_values(sheet=SHEET, tab=TAB):
    return api(["sheets", "+read", "--spreadsheet", sheet, "--range", f"'{tab}'!A1:AZ10000"]).get("values", [])


def batch_write(sheet, data):
    return api(["sheets", "spreadsheets", "values", "batchUpdate", "--params",
                json.dumps({"spreadsheetId": sheet}), "--json",
                json.dumps({"valueInputOption": "RAW", "data": data})])


def eligibility(row):
    """Reject broad AEO, own-brand, unrelated, malformed and undated targets."""
    slug = row.get("Target Slug", "")
    return (row.get("Type", "").lower() == "alternative"
            and row.get("Lane") in {"yourco", "product"}
            and row.get("Page Type") == "page"
            and bool(row.get("Competitor"))
            and bool(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*-alternatives", slug))
            and slug not in {"yourcompany-alternatives", "yourproduct-alternatives", "your-other-product-alternatives"}
            and bool(re.search(r"\balternatives?\b", row.get("Target Keyword", ""), re.I)))


class Sheet:
    def read(self):
        values = read_values()
        if not values or len(values[0]) != len(set(values[0])):
            raise RuntimeError("Missing or duplicate sheet headers")
        missing = set(HEADERS) - set(values[0])
        if missing:
            raise RuntimeError(f"Missing sheet columns: {sorted(missing)}")
        self.headers = values[0]
        self.rows = [dict(zip(self.headers, r + [""] * (len(self.headers) - len(r))), _row=i)
                     for i, r in enumerate(values[1:], 2) if any(r)]
        slugs = [r["Target Slug"] for r in self.rows if r["Target Slug"]]
        if len(slugs) != len(set(slugs)):
            raise RuntimeError("Duplicate Target Slug in tracker; resolve before publishing")
        return self.rows

    def get(self, slug):
        self.read()
        matches = [r for r in self.rows if r["Target Slug"] == slug]
        if len(matches) != 1:
            raise RuntimeError(f"Expected exactly one sheet row for {slug}")
        return matches[0]

    def update(self, slug, fields, token=None):
        before = self.get(slug)  # fresh schema and key immediately before every write
        if token is not None and before["Claim Token"] != token:
            raise RuntimeError("Claim ownership changed; refusing write")
        fields = {**fields, "Updated At": now()}
        if set(fields) - set(self.headers):
            raise RuntimeError("Unknown column")
        payload = [{"range": f"'{TAB}'!{col(self.headers.index(k)+1)}{before['_row']}",
                    "values": [[str(v)]]} for k, v in fields.items()]
        live_url = str(fields.get("Published URL") or before.get("Published URL") or "")
        published = str(fields.get("Status") or "").lower().startswith("published")
        try:
            batch_write(SHEET, payload)
            after = self.get(slug)
        except Exception as exc:  # noqa: BLE001
            # gws_run already retried a transient Google failure a bounded
            # number of times before getting here, so this is the real outcome.
            journal_pending(slug, fields, exc)
            if published or live_url:
                raise WritebackFailed(
                    "PUBLISHED OK, SHEET WRITEBACK FAILED for "
                    + slug
                    + (f" (live at {live_url})" if live_url else "")
                    + ". The page is live; only the sheet row is unmarked. "
                    "Journalled; the next run's recover() repairs the row from "
                    f"WordPress. Underlying error: {exc}") from exc
            raise
        for key in self.headers:
            if after[key] != str(fields.get(key, before[key])):
                raise RuntimeError(f"Sheet readback mismatch: {slug}, column {key}")
        return after

    def next(self, on_date=None):
        rows = self.read()
        today = on_date or dt.datetime.now(ET).date().isoformat()
        # A prior publish or unresolved current run blocks another new page today.
        if any(r["Completed At"].startswith(today) for r in rows):
            return None
        active = [r for r in rows if r["Status"].lower() == "in-progress"]
        if active:
            # Never silently requeue: recovery must first check WordPress for a
            # completed page, including when the last agent lost its output.
            return active[0]
        eligible = []
        for row in rows:
            if not eligibility(row) or row["Status"].lower() != "queued":
                continue
            if row["WP ID"] or row["Published URL"]:
                continue
            date = row["Scheduled Publish Date"]
            if date and (not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date) or date > today):
                continue
            eligible.append(row)
        published = sorted([r for r in rows if r["Completed At"] and r["Lane"] in {"yourco", "product"}],
                           key=lambda r: r["Completed At"], reverse=True)
        last_lane = published[0]["Lane"] if published else "product"
        return min(eligible, key=lambda r: (r["Lane"] == last_lane, r["Priority"] or "P2", r['_row'])) if eligible else None

    def claim(self, slug, token):
        row = self.get(slug)
        if not eligibility(row) or row["Status"].lower() != "queued" or row["WP ID"] or row["Published URL"]:
            raise RuntimeError("Row is not a claimable competitor alternative")
        return self.update(slug, {"Status": "in-progress", "Claim Token": token,
                                 "Claimed At": now(), "Last Error": "",
                                 "Attempt Count": str(int(row["Attempt Count"] or 0) + 1)})


def sync_master(page):
    """Upsert Pages inventory, preserving all pre-existing audit/refresh fields."""
    master = "GOOGLE_FILE_ID"
    values = read_values(master, "Pages")
    h = values[0]
    fields = {"id": str(page["id"]), "slug": page["slug"], "url": page["link"],
              "title": page["title"]["rendered"], "status": page["status"],
              "published_date": page["date"], "modified_date": page["modified"],
              "parent_id": str(page.get("parent", 0)), "featured_media": str(page.get("featured_media", 0)),
              "content_type": "page"}
    if set(fields) - set(h):
        raise RuntimeError("Master Pages schema changed")
    matches = [(i, r) for i, r in enumerate(values[1:], 2)
               if (len(r) > h.index("id") and r[h.index("id")] == str(page["id"]))
               or (len(r) > h.index("url") and r[h.index("url")].rstrip('/') == page['link'].rstrip('/'))]
    if len(matches) > 1:
        raise RuntimeError("Duplicate master inventory rows")
    n = matches[0][0] if matches else len(values) + 1
    batch_write(master, [{"range": f"'Pages'!{col(h.index(k)+1)}{n}", "values": [[v]]} for k, v in fields.items()])
    after = read_values(master, "Pages")
    if after[0] != h or any(after[n-1][h.index(k)] != v for k, v in fields.items()):
        raise RuntimeError("Master inventory readback failed")
    if matches:
        old = matches[0][1] + [""] * (len(h) - len(matches[0][1]))
        new = after[n-1] + [""] * (len(h) - len(after[n-1]))
        if any(new[i] != old[i] for i, k in enumerate(h) if k not in fields):
            raise RuntimeError("Adjacent master inventory field changed")

#!/usr/bin/env python3
"""Pre-draft prior-context check: was this news or ask already shared with this person?

Rule `prior-context-sweep-before-any-draft` (P0): before suggesting actions or drafting,
check full context across all systems, keywords, people, and companies so
recipients are never sent updates they already received or asks already
handled in another thread or
channel.

Incident: an outreach workflow staged several "heads-up" emails to external
contacts as replies in existing update threads, re-announcing a new
product capability as news even though an earlier update in those
same threads had already announced it across those channels
and a recipient had already replied. The
workflow read the task note and the Attio list, never the email history with the
person, so it re-announced old news inside the very thread that held it.

What this does, for every external recipient, before a card is staged:
  1. Pulls the person's real history, by ADDRESS not keyword: every message
     from, to or cc that address in BOTH Gmail accounts (personal and work),
     sent and received, last LOOKBACK_DAYS, full plain-text bodies with quoted
     replies stripped. Plus a search by the person's display name, which
     catches mail sent to their other addresses.
  2. Searches Slack for the person's name over the same window (coverage is
     recorded on the card; Slack failure is shown, not hidden).
  3. Gives the draft plus that history to a model judge, two independent
     samples, veto first: does the draft present as new any fact, update or
     ask the person already received, already answered, or already acted on?
     Any fail, disagreement, parse error or backend failure blocks (fail closed).

Multi-source coverage (when context lives outside email, in
Microsoft Teams, or other messaging platforms): every path also runs the source
REGISTRY in context_sources.py (Teams, Attio, Drive, calendar, HubSpot, Linear, Outlook,
WhatsApp, Signal, plugins in context_sources.d). Every source is listed as searched,
unchecked with the exact error, or banned (iMessage and SMS). A core source that cannot be
read fails the check closed.

Gmail history is mandatory: if either account cannot be read, the check fails
closed. An empty history is fine (a true first touch) and says so.

Vault sweep (after an already-handled item was re-proposed): every path also sweeps
Owner's own assistant threads, task files and MEMORY suppressions over up to three
rounds of fanned-out terms (names, proper nouns, numbers, distinctive words; each
round adds terms found in the best snippets). Slack and Teams cards use check_chat;
anything about to be PRESENTED to Owner as open uses check_proposal (--propose).

CLI:
  prior_context_check.py --to person@example.com [--cc person@example.com] --body-file F
  prior_context_check.py --chat-target "PersonH (DM)" --body-file F
  prior_context_check.py --propose --person "PersonH" --body "Send the partner shipping details"
Exit codes: 0 pass, 1 already-shared or redundant, 3 unavailable (treat as fail).
Library: check(to, cc, body) -> dict(status, findings, coverage, lines, errors)
"""
from __future__ import annotations

import argparse
import base64
import bisect
import concurrent.futures as cf
import hashlib
import importlib.util as _ilu
import json
import os
import re
import subprocess
import sys
import time as _time
from pathlib import Path

VAULT = Path(__file__).resolve().parents[5]
GWS = VAULT / "x_System/Scripts/gws-acct"
SLACK_SEARCH = VAULT / "x_System/Skills/utilities/api/slack-api/scripts/slack_search.py"
_AF_PATH = VAULT / "x_System/Skills/triage/email/auto-process/scripts/agent_failover.py"
_CS_PATH = Path(__file__).resolve().parent / "context_sources.py"
FREE_MAIL = {"gmail.com", "googlemail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com", "me.com", "aol.com", "proton.me", "protonmail.com"}
CACHE_DIR = Path.home() / ".cache/harness/prior_context_check"
JUDGE_VERSION = "v9-2026-12-15-code31-sentence-or-same-ask-14d"
OWNER_SLACK_ID = os.environ.get("OWNER_SLACK_ID", "U0EXNZX000")  # Atlas/Reference/Accounts and Profiles.md
SLACK_READ = VAULT / "x_System/Skills/utilities/api/slack-api/scripts/slack_read.py"
JUDGE_MODEL = os.environ.get("PRIOR_CONTEXT_JUDGE_MODEL", os.environ.get("VOICE_JUDGE_MODEL", "gpt-5.6-terra"))
JUDGE_EFFORT = os.environ.get("PRIOR_CONTEXT_JUDGE_REASONING", "low")
TIMEOUT_SEC = int(os.environ.get("PRIOR_CONTEXT_JUDGE_TIMEOUT", "240"))
LOOKBACK_DAYS = int(os.environ.get("PRIOR_CONTEXT_LOOKBACK_DAYS", "365"))
MAX_MESSAGES = 25
MAX_CHARS_PER_MSG = 3500
SAMPLES = 2
ACCOUNTS = ("personal", "work")
INTERNAL_DOMAINS = {
    "company.example", "product.example", "product.example", "ops.example", "site-b.example",
    "owner.com", "blog.example",
}
CONV_DIR = VAULT / "x_System/Assistant/conversations/active"
TASK_DIR = VAULT / "Efforts/Tasks/Active"
DONE_TASK_DIR = VAULT / "Efforts/Tasks/Completed"
DAILY_DIR = VAULT / "x_System/Assistant/daily"
DAILY_LOOKBACK_DAYS = int(os.environ.get("PRIOR_CONTEXT_DAILY_DAYS", "14"))
MEMORY_MD = VAULT / "x_System/Assistant/MEMORY.md"
VAULT_ROUNDS = 3
# Enforce a hard time budget for the vault scan.
VAULT_BUDGET_SEC = float(os.environ.get("PRIOR_CONTEXT_VAULT_BUDGET", "60"))
MAX_VAULT_SNIPPETS = 20
ANCHOR_WINDOW = 25  # lines around Owner's words that must name the person
STOPWORDS = set("""
the and for that this with from have will your you our are was were been about would could should there their they them
what when where which while just like into also than then here more most some such only very really thanks thank hope
please quick note happy great today tomorrow yesterday week next last want wanted share sharing let know send sending sent
hey hello cheers best regards owner yourcompany message draft need needs there these those thing things
got i'll i'm it's through sending sorted care mum dad
""".split())
# Check whether a commitment has already been fulfilled before
# staging a reply that promises to handle it.
# job had already paid the bill (receipt in Drive, completed task, daily log). The draft
# itself held no topic words, so the sweep searched only the recipient name and never found the payment.
COMMIT_RE = re.compile(
    r"\b(i'?ll|i will|we'?ll|we will|i'?m going to|will)\s+(?:\w+\s+){0,2}"
    r"(take care|handle|sort|pay|deal with|look into|check|follow up|get (?:it|this|that|on)|"
    r"fix|arrange|book|send|transfer|settle|cover|process|file|lodge|submit|get back)\b"
    r"|\b(on it|leave it with me|consider it done|i'?ve got (?:it|this))\b", re.I)
# Done-signals: words that show an item already happened. Added to the fan-out whenever a
# draft commits Owner to act, so a payment, receipt or closure anywhere is found.
DONE_SIGNALS = ["paid", "receipt", "payment", "confirmation", "completed", "closed", "settled",
                "already", "transfer", "processed", "lodged", "done"]
# Semantic expansion: a topic word in the subject, the incoming mail or the task pulls in its
# synonyms and related systems (rule intelligent-fan-out-system-design: never one keyword).
SEMANTIC = {
    "tax": ["ATO", "IRS", "HMRC", "activity statement", "instalment", "assessment", "BPAY", "EasyPay", "PRN", "accountant", "lodgement"],
    "ato": ["Australian Taxation", "activity statement", "PAYG", "BPAY", "EasyPay", "PRN", "myGov"],
    "bill": ["invoice", "payment", "due", "overdue", "receipt", "paid", "statement"],
    "invoice": ["bill", "payment", "receipt", "paid", "remittance", "due"],
    "payment": ["paid", "receipt", "transfer", "Wise", "Amex", "card", "confirmation"],
    "rent": ["lease", "landlord", "payment", "paid", "transfer"],
    "insurance": ["policy", "premium", "renewal", "claim", "paid"],
    "fine": ["penalty", "infringement", "paid", "notice"],
    "notice": ["letter", "overdue", "due", "paid"],
    "booking": ["reservation", "confirmation", "booked", "itinerary"],
    "flight": ["booking", "itinerary", "confirmation", "ticket"],
    "contract": ["agreement", "signed", "CompanyC", "countersigned"],
    "form": ["submitted", "filed", "lodged", "confirmation"],
}
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def _addresses(*fields: str | None) -> list[str]:
    out: list[str] = []
    for f in fields:
        for a in EMAIL_RE.findall(f or ""):
            a = a.lower()
            if a.split("@")[1] in INTERNAL_DOMAINS or a in out:
                continue
            out.append(a)
    return out


def _context_sources():
    spec = _ilu.spec_from_file_location("context_sources", _CS_PATH)
    mod = _ilu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def registry_sweep(terms: list[str], person: str, addresses: list[str] | None = None) -> dict:
    """Every registered source (Teams, Attio, Drive, calendar, HubSpot, Linear, every mailbox,
    messaging bridges, plugins in context_sources.d). Core source unreadable = unavailable."""
    domains = []
    for a in addresses or []:
        d = a.split("@")[-1].lower()
        if d not in FREE_MAIL and d not in INTERNAL_DOMAINS and d not in domains:
            domains.append(d)
    try:
        cs = _context_sources()
        left = _left()
        if left is not None:
            # Two rounds at most (first pass, then one retry of failed core sources): each
            # gets at most half of what is left of the whole check.
            cs.PER_SOURCE_TIMEOUT = int(max(5, min(cs.PER_SOURCE_TIMEOUT, left / 2)))
        return cs.sweep(terms, person, domains)
    except Exception as e:  # noqa: BLE001
        return {"status": "unavailable", "lines": [], "coverage": [], "errors": [f"registry sweep crashed: {e}"]}


def _cov(reg: dict) -> str:
    try:
        return _context_sources().coverage_line(reg)
    except Exception:  # noqa: BLE001
        return "registry coverage unknown"


GWS_ATTEMPTS = int(os.environ.get("PRIOR_CONTEXT_GWS_ATTEMPTS", "3"))
_gws_sleep = __import__("time").sleep  # patched in tests


def _gws(account: str, route: list[str], params: dict, timeout: int = 60) -> dict:
    """Retry a Gmail API call on a transient failure,
    including `rc=78 system_credential_unavailable`.
    Still fails closed after the last attempt: Gmail is a core source."""
    cmd = [str(GWS), account, "gmail", "users", *route, "--params", json.dumps({"userId": "me", **params})]
    last = ""
    for attempt in range(1, GWS_ATTEMPTS + 1):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
            if r.returncode == 0:
                return json.loads(r.stdout or "{}")
            last = f"{account} gmail {'/'.join(route)} rc={r.returncode}: {(r.stderr or r.stdout)[-300:]}"
        except subprocess.TimeoutExpired:
            last = f"{account} gmail {'/'.join(route)} timed out after {timeout}s"
        if attempt < GWS_ATTEMPTS:
            _gws_sleep(3 * attempt)
    raise RuntimeError(last + f" (after {GWS_ATTEMPTS} attempts)")


def _gmail_fast():
    """gmail_fast.py, loaded once per process so every caller shares one token per account."""
    name = "harness_gmail_fast"
    mod = sys.modules.get(name)
    if mod is None:
        spec = _ilu.spec_from_file_location(name, Path(__file__).resolve().parent / "gmail_fast.py")
        mod = _ilu.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


_FAST_TRIED: set[str] = set()


def _gmail(account: str, route: list[str], params: dict, timeout: int = 60) -> dict:
    """One Gmail read. First the one-token reader (one Keychain read per account per run,
    to avoid repeated Keychain access). On failure, fall back to `gws-acct`.
    Repeated `gws-acct` starts read the Keychain again and can slow the check.
    reads fail with system_credential_unavailable on a loaded host."""
    try:
        gf = _gmail_fast()
        if account not in _FAST_TRIED:
            _FAST_TRIED.add(account)
            gf.prefetch((account,))  # main thread only; a no-op error map elsewhere
        t = min(timeout, 25)
        if route == ["messages", "list"]:
            return gf.messages_list(account, params["q"], params.get("maxResults", MAX_MESSAGES), t)
        if route == ["messages", "get"]:
            return gf.messages_get(account, params["id"], params.get("format", "full"), t)
    except Exception:  # noqa: BLE001  any fast-path problem: use the reviewed command instead
        pass
    return _gws(account, route, params, timeout)


class CheckDeadline(RuntimeError):
    """The whole prior-context check ran past its deadline."""


# Hard deadline for the whole check, all recipients together. Every step also
# has its own limit; this is the ceiling over all of them. Past it the check answers
# `unavailable` with "timed out" and the step it was in, so an email card posts with a
# warning (rule drafts-never-blocked-by-send-gates) and a chat card retries, instead of a
# staging run that never returns.
CHECK_DEADLINE_SEC = float(os.environ.get("PRIOR_CONTEXT_DEADLINE", "420"))
MAX_PARALLEL_RECIPIENTS = int(os.environ.get("PRIOR_CONTEXT_PARALLEL", "4"))
JOIN_GRACE_SEC = 15.0  # how long past the deadline a recipient thread may still report


def _trace(step: str, **kw) -> None:
    """Append one line to the staging trace when request_approval.py asked for one, so a
    running or killed staging run always shows which step it was in."""
    path = os.environ.get("STAGE_TRACE_FILE")
    if not path:
        return
    try:
        with open(path, "a") as fh:
            fh.write(json.dumps({"t": round(_time.time(), 1), "step": step, **kw}) + "\n")
    except Exception:  # noqa: BLE001  tracing never breaks a check
        pass


def _plain(payload: dict) -> str:
    if payload.get("mimeType") == "text/plain" and payload.get("body", {}).get("data"):
        return base64.urlsafe_b64decode(payload["body"]["data"]).decode(errors="ignore")
    for p in payload.get("parts") or []:
        t = _plain(p)
        if t:
            return t
    return ""


def _strip_quoted(text: str) -> str:
    keep = []
    for line in text.splitlines():
        if line.lstrip().startswith(">"):
            continue
        if re.match(r"^On .{5,120} wrote:\s*$", line.strip()):
            break
        keep.append(line)
    return "\n".join(keep).strip()


def _quoted_from(text: str, address: str) -> str:
    """The part of a reply that quotes a message written by `address`, or "".
    A message the person sent only to someone else reaches us only quoted inside that
    person's reply, and _strip_quoted drops it. Preserve relevant quoted evidence
    when a revision or other important update appears only in a
    later reply so the judge can assess the latest information."""
    addr = (address or "").lower().strip()
    lines = text.splitlines()
    for i, line in enumerate(lines):
        flat = line.replace(" ", "").lower()
        if flat.endswith("wrote:") and (addr in flat if addr else "@" in flat):
            out = []
            for q in lines[i + 1:]:
                st = q.lstrip()
                if not st.startswith(">"):
                    if out and st:
                        break
                    continue
                inner = st[1:].strip()
                if re.match(r"^On .{5,160} wrote:\s*$", inner):
                    break
                if inner:
                    out.append(inner)
            if out:
                return line.strip() + "\n" + "\n".join(out)
    return ""


def gmail_history(address: str, name: str = "") -> tuple[list[dict], list[str]]:
    """All messages with this person across both accounts. Returns (messages, errors)."""
    q = f"(from:{address} OR to:{address} OR cc:{address}) newer_than:{LOOKBACK_DAYS}d"
    if name and len(name.split()) >= 2:
        q = f"({q}) OR (\"{name}\" newer_than:{LOOKBACK_DAYS}d -category:promotions -category:updates)"
    msgs: list[dict] = []
    errors: list[str] = []
    for acct in ACCOUNTS:
        try:
            lst = _gmail(acct, ["messages", "list"], {"q": q, "maxResults": MAX_MESSAGES})
            for ref in lst.get("messages") or []:
                m = _gmail(acct, ["messages", "get"], {"id": ref["id"], "format": "full"})
                labels = m.get("labelIds") or []
                if "DRAFT" in labels:
                    continue  # unsent drafts are not history
                h = {x["name"].lower(): x["value"] for x in m.get("payload", {}).get("headers", [])}
                msgs.append({
                    "account": acct, "id": m["id"], "thread": m.get("threadId"),
                    "date": h.get("date", ""), "from": h.get("from", ""), "to": h.get("to", ""),
                    "subject": h.get("subject", ""), "sent": "SENT" in labels,
                    "body": _strip_quoted(_plain(m.get("payload", {})))[:MAX_CHARS_PER_MSG],
                    "ts": int(m.get("internalDate", "0")),
                })
                quoted = _quoted_from(_plain(m.get("payload", {})), "")
                q_from = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", quoted.split("\n", 1)[0].replace(" ", "")) if quoted else None
                if q_from and q_from.group(0).lower() not in h.get("from", "").lower():
                    if quoted:
                        msgs.append({
                            "account": acct, "id": m["id"] + ":quoted", "thread": m.get("threadId"),
                            "date": f"(quoted in the {h.get('date', '')} reply from {h.get('from', '')})",
                            "from": q_from.group(0), "to": "", "subject": h.get("subject", ""), "sent": False,
                            "body": quoted[:MAX_CHARS_PER_MSG],
                            "ts": int(m.get("internalDate", "0")) - 1,
                        })
        except Exception as e:  # noqa: BLE001
            errors.append(f"{acct}: {e}")
    msgs.sort(key=lambda x: x["ts"])
    return msgs[-MAX_MESSAGES:], errors


_SLACK_IDS_CACHE: dict[str, list[str]] = {}


def slack_user_ids(name: str) -> list[str]:
    """Slack user ids for a person's name (users.list, read-only, cached per run).
    Slack messages tag people as <@U...>, never by name: a recognition post tagging a user ID
    and a short welcome DM carry no display name, so
    a name-only search finds neither and an assistant may re-suggest both.
    Matches full name, or a first name that is unique."""
    key = (name or "").strip().lower()
    if not key or key.startswith("#") or "@" in key:
        return []
    if key in _SLACK_IDS_CACHE:
        return _SLACK_IDS_CACHE[key]
    ids: list[str] = []
    try:
        if "__all__" not in _SLACK_IDS_CACHE:
            spec = _ilu.spec_from_file_location("slack_read_pc", SLACK_READ)
            sr = _ilu.module_from_spec(spec)
            spec.loader.exec_module(sr)
            tok = sr.load_user_token()
            users, cursor = [], None
            for _ in range(20):
                d = sr.slack_get(tok, "users.list", {"limit": 500, "cursor": cursor})
                if not d.get("ok"):
                    break
                users += [u for u in d.get("members") or [] if not u.get("deleted") and not u.get("is_bot")]
                cursor = (d.get("response_metadata") or {}).get("next_cursor")
                if not cursor:
                    break
            _SLACK_IDS_CACHE["__all__"] = [
                f"{u['id']}\t" + "\t".join(x.lower() for x in (
                    u.get("real_name") or "", (u.get("profile") or {}).get("display_name") or "",
                    (u.get("profile") or {}).get("real_name") or "") if x)
                for u in users]
        rows = _SLACK_IDS_CACHE["__all__"]
        full = [r.split("\t")[0] for r in rows if key in r.split("\t")[1:]]
        if full:
            ids = full
        else:
            first = key.split()[0]
            firsts = [r.split("\t")[0] for r in rows
                      if any(n.split()[:1] == [first] for n in r.split("\t")[1:])]
            ids = firsts if len(firsts) == 1 else []
    except Exception:  # noqa: BLE001
        ids = []
    _SLACK_IDS_CACHE[key] = ids
    return ids


def slack_mentions(name: str, extra_terms: list[str] | None = None) -> tuple[list[str], str]:
    # User ids go first so the 8-term cap never drops them.
    terms = [t for t in slack_user_ids(name) + ([name] if name else []) + list(extra_terms or []) if t]
    if not terms or not SLACK_SEARCH.exists():
        return [], "skipped (no name)"
    try:
        r = subprocess.run([sys.executable, str(SLACK_SEARCH), "--terms", ",".join(dict.fromkeys(terms[:8])), "--hours", str(LOOKBACK_DAYS * 24),
                            "--json", "--deadline-seconds", str(int(_cap(60)))], capture_output=True, text=True,
                           timeout=_cap(90))
        data = json.loads(r.stdout or "{}")
        hits = data.get("matches") or data.get("results") or []
        lines = []
        for h in hits[:15]:
            lines.append(f"[{h.get('ts') or h.get('date','')}] #{h.get('channel','')} {h.get('user','')}: {str(h.get('text',''))[:400]}")
        cov = f"searched {len(terms[:8])} terms"
        if data.get("incomplete"):
            # Say it plainly: on long windows the sweep times out and can return zero hits
            # (e.g., over a 365-day window, hundreds of conversations can go unscanned with 0 hits). Direct DM
            # and thread reads above are the reliable part; this line keeps the gap visible.
            cov += f" (partial: {data.get('conversations_unscanned', '?')} conversations unscanned before the deadline)"
        return lines, cov
    except Exception as e:  # noqa: BLE001
        return [], f"error: {e}"


def slack_mentions_checked(name: str, extra_terms: list[str] | None = None) -> tuple[list[str], str]:
    """Slack is a core source (Codex audit #11): retry once, then report `error:` so the
    caller fails closed instead of judging with Slack silently missing."""
    lines, cov = slack_mentions(name, extra_terms)
    if cov.startswith("error"):
        _gws_sleep(5)
        lines, cov = slack_mentions(name, extra_terms)
    return lines, cov


def fan_out_terms(person: str, draft: str, extra: list[str] | None = None) -> list[str]:
    """Round-1 terms: every name part, proper noun, number run and distinctive word in the draft.
    Never one keyword (rule intelligent-fan-out-system-design)."""
    terms: list[str] = []

    def add(t: str) -> None:
        t = t.strip(" .,;:!?()[]\"'").strip()
        if len(t) < 3 or t.lower() in STOPWORDS or t.lower() in (x.lower() for x in terms):
            return
        terms.append(t)

    for part in re.split(r"[\s(),#@]+", person or ""):
        if part and part.lower() not in ("dm", "channel", "thread", "reply", "in"):
            add(part)
    for t in extra or []:
        add(t)
    body = draft or ""
    for m in re.findall(r"\b[A-Z][a-zA-Z&'-]{2,}(?:\s+[A-Z][a-zA-Z&'-]{2,})*", body):
        add(m)
        for w in m.split():
            add(w)
    for m in re.findall(r"\b\d{3,}\b", body):
        add(m)
    for w in re.findall(r"\b[a-z]{6,}\b", body.lower()):
        add(w)
    return terms[:30]


def commits_owner(draft: str) -> bool:
    return bool(COMMIT_RE.search(draft or ""))


def semantic_expand(text: str) -> list[str]:
    """Synonyms and related systems for every topic word found in the text."""
    low = (text or "").lower()
    out: list[str] = []
    for k, vs in SEMANTIC.items():
        if re.search(rf"\b{re.escape(k)}\b", low):
            for v in [k] + vs:
                if v.lower() not in (x.lower() for x in out):
                    out.append(v)
    return out


GENERIC_TOPIC = {"bill", "invoice", "payment", "due", "overdue", "receipt", "paid", "statement", "transfer",
                 "card", "confirmation", "notice", "letter", "policy", "premium", "renewal", "claim", "booking",
                 "reservation", "booked", "itinerary", "ticket", "agreement", "signed", "submitted", "filed",
                 "lodged", "penalty", "lease", "landlord", "accountant", "assessment", "instalment", "tax", "form"}


TZ_ABBR = {"UTC", "GMT", "EST", "EDT", "CET", "CEST", "PST", "PDT", "AEDT", "AEST", "BST", "IST", "ET", "PT"}


def topic_terms(history: list[dict], address: str, thread_id: str = "", topic: str = "",
                subject: str = "") -> tuple[list[str], list[str], list[str]]:
    """Terms for WHAT the conversation is about, not just who it is with: the subject and body of
    the latest received messages, the caller's topic line, and the vault task files tied to this
    Gmail thread (or, when none, to this address within the subject's topic), followed one
    wikilink hop so a reply task leads to its payment task, even in Completed.
    Returns (anchor terms, weak terms, linked task names). Anchors are specific (ATO, amounts,
    reference numbers, proper nouns); weak terms are synonyms and done-signals that only count
    next to an anchor."""
    texts = [topic or "", subject or ""]
    recv = [m for m in history if not m.get("sent")][-3:]
    for m in recv:
        texts += [m.get("subject", ""), (m.get("body") or "")[:1200]]
    linked: list[str] = []
    tasks = []
    for d in (TASK_DIR, DONE_TASK_DIR):
        if d.exists():
            for f in d.glob("*.md"):
                try:
                    tasks.append((f, f.read_text(errors="ignore")))
                except Exception:  # noqa: BLE001
                    pass
    hits = [(f, t) for f, t in tasks if thread_id and thread_id in t]
    if not hits and address:
        subj_words = {w.lower() for w in re.findall(r"[A-Za-z]{3,}", subject or "") if w.lower() not in ("re", "fwd")}
        hits = [(f, t) for f, t in tasks if address in t and subj_words and
                any(re.search(rf"\b{re.escape(w)}\b", t[:3000].lower()) for w in subj_words)]
    for f, t in hits[:4]:
        linked.append(f.stem)
        texts.append(t[:4000])
    if linked:  # one wikilink hop from the linked task files
        by_stem = {f.stem: t for f, t in tasks}
        for wl in dict.fromkeys(w.strip() for w in re.findall(r"\[\[([^\]|#]+)", "\n".join(texts))):
            if wl in by_stem and wl not in linked and len(linked) < 8:
                linked.append(wl)
                texts.append(by_stem[wl][:3000])
    blob = "\n".join(texts)
    anchors: list[str] = []
    weak: list[str] = []

    def add(lst: list[str], t: str) -> None:
        t = t.strip(" .,;:!?()[]\"'").strip()
        if len(t) < 3 or t.lower() in STOPWORDS or t.lower() in (x.lower() for x in anchors + weak):
            return
        lst.append(t)

    for m in re.findall(r"\d[\d,]*\.\d{2}\b", blob):
        add(anchors, m)
    for m in re.findall(r"\b\d{9,}\b", blob):
        add(anchors, m)
    low_words = set(re.findall(r"\b[a-z]{3,6}\b", blob))
    for m in re.findall(r"\b[A-Z]{3,6}\b", blob):
        # An acronym (ATO, PRN, BPAY) never appears as a lowercase word; NEW or PUSHED do.
        if m.lower() not in GENERIC_TOPIC and m.lower() not in low_words and m not in TZ_ABBR:
            add(anchors, m)
    for t in semantic_expand("\n".join(texts[:2 + 2 * len(recv)] + texts[-len(hits[:4]) or len(texts):][:1])):
        add(weak if t.lower() in GENERIC_TOPIC else anchors, t)
    return anchors[:20], weak[:20], linked


# Our own staged-draft notes are never evidence that something was SENT (e.g.,
# the judge once blocked a card citing an internal launch task note and
# the assistant transcript holding the same unsent draft, or a task note citing
# the task section "Staged Slack Draft"). Assistant-written snippets that copy the draft, or
# describe a staged, pending or unsent card, are dropped before the judge sees them. Owner's
# own words are always kept.
OWN_DRAFT_RE = re.compile(
    r"\b(staged|staging|unsent|not sent|nothing (?:was )?sent|approve (?:card|button)|tap approve|"
    r"awaiting (?:your |owner'?s )?approval|pending card|restag\w*|draft(?:s|ed)?|the card)\b", re.I)
# Only the daemon's own verified-live receipt counts as proof (Codex audit #10).
DELIVERY_PROOF_RE = re.compile(r"\bverified live\b", re.I)


def _shingles(text: str, n: int = 5) -> set[str]:
    w = re.findall(r"[a-z0-9']+", (text or "").lower())
    return {" ".join(w[i:i + n]) for i in range(max(0, len(w) - n + 1))}


def is_own_draft_note(snippet: str, header: str, draft_shingles: set[str]) -> bool:
    """True when an assistant-written snippet is our own unsent draft or a note about staging it."""
    if draft_shingles and len(_shingles(snippet) & draft_shingles) >= 3:
        return True
    blob = f"{header} {snippet}"
    return bool(OWN_DRAFT_RE.search(blob)) and not DELIVERY_PROOF_RE.search(blob)


# Assistant-written notes are never evidence about a third party (e.g., when
# the judge failed a reply citing a stale task "Current state" showing an older
# version and a research refresh over live Slack showing a newer deliverable). Notes are
# background only. A finding that cites only an assistant note is dropped, unless the draft
# makes a commitment line (rule commitment-lines-need-a-done-check), where a Completed task or
# daily log entry can prove the work is already done.
NOTE_CITE_RE = re.compile(
    r"(\.md\b|task (?:note|file)|research refresh|current state|handoff|daily log|transcript|"
    r"assistant (?:thread|note)|vault)", re.I)
LIVE_CITE_RE = re.compile(
    r"(OWNER SAID|slack|\bp\d{10,}|\b\d{10}\.\d{6}\b|gmail|email|\b[0-9a-f]{16}\b|teams|sent by owner|received)", re.I)


def is_note_only_finding(f: dict) -> bool:
    cite = f"{f.get('already_in', '')}"
    return bool(NOTE_CITE_RE.search(cite)) and not LIVE_CITE_RE.search(cite)


# A finding whose own citation says nothing was found is not evidence (e.g.,
# "already in No matching message or record in the supplied history").
NO_EVIDENCE_CITE_RE = re.compile(
    r"^\s*(no\b|not found|none\b|n/?a\b|nothing\b|unknown\b)", re.I)


def is_no_evidence_finding(f: dict) -> bool:
    cite = f"{f.get('already_in', '')}".strip()
    return (not cite) or bool(NO_EVIDENCE_CITE_RE.search(cite))


def filter_no_evidence_findings(sample: dict) -> dict:
    """Drop findings that cite no source; a fail left with no cited finding becomes a pass."""
    if "error" in sample:
        return sample
    fs = sample.get("findings") or []
    kept = [f for f in fs if not (isinstance(f, dict) and is_no_evidence_finding(f))]
    if len(kept) == len(fs):
        return sample
    out = {**sample, "findings": kept, "no_evidence_dropped": len(fs) - len(kept)}
    if str(sample.get("verdict", "")).lower() != "pass" and not kept:
        out["verdict"] = "pass"
    return out


# CODE 31 (strict repeats-old-news bar).
# The repeats-old-news bar: block only a sentence Owner already sent this person, or
# the same ask within 14 days; a short thank-you note passes both. The judge is told
# so in the prompt, and these code checks hold it to that bar. They only ever DROP a
# criterion 1 or 7 finding the evidence cannot back; every other criterion, and any
# finding with no criterion number, is kept as before (fail closed).
# Rule repeats-old-news-sentence-or-same-ask.
SAME_ASK_DAYS = 14
SHORT_THANKS_WORDS = 80
_SIG_LINE = re.compile(r"^\s*(--|best|cheers|thanks|thank you|many thanks|regards|warmly|talk soon)[,.!]?\s*$", re.I)
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


def _now_ms() -> int:
    return int(_time.time() * 1000)


def _content_words(sentence: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9']+", sentence.lower()) if len(w) >= 4 and w not in STOPWORDS}


def _sentences(text: str) -> list[set[str]]:
    out = []
    for sent in _SENT_SPLIT.split(text or ""):
        cw = _content_words(sent)
        if len(cw) >= 5:
            out.append(cw)
    return out


def repeats_sent_sentence(draft: str, sent_texts: list[str], threshold: float = 0.6) -> bool:
    """True when some draft sentence is near word for word a sentence already sent."""
    mine = _sentences(draft)
    if not mine:
        return False
    theirs = [c for t in sent_texts for c in _sentences(t)]
    for a in mine:
        for b in theirs:
            if len(a & b) / max(1, len(a | b)) >= threshold:
                return True
    return False


def is_short_thanks(draft: str) -> bool:
    body = []
    for line in (draft or "").splitlines():
        if _SIG_LINE.match(line) and body:
            break
        body.append(line)
    text = "\n".join(body)
    return bool(re.search(r"\bthank", text, re.I)) and len(re.findall(r"\S+", text)) <= SHORT_THANKS_WORDS


def _criterion(f: dict) -> int | None:
    m = re.search(r"\d+", str(f.get("criterion", "")))
    return int(m.group()) if m else None


_OWNER_FROM = re.compile(r"owner|owner|@(?:company\.example|yourproduct\.ai|ops\.example|site-b\.example)\b", re.I)


def from_owner(m: dict) -> bool:
    """Sent by Owner's side: the SENT label, or their own address as sender. A scheduled
    send has no SENT label until it goes out, and still counts (e.g., when
    a second intro was staged while the first sat scheduled for the next morning)."""
    return bool(m.get("sent")) or bool(_OWNER_FROM.search(str(m.get("from", ""))))


def filter_repeat_findings(sample: dict, draft: str, history: list[dict],
                           extra_sent: list[str] | None = None) -> dict:
    """Hold criterion 1 and 7 findings to the code-31 bar; a fail left with none becomes a pass."""
    if "error" in sample:
        return sample
    fs = sample.get("findings") or []
    sent = [m.get("body", "") for m in history if from_owner(m)] + list(extra_sent or [])
    # A scheduled send carries a future time: it counts as inside the window.
    recent_ask_window = any(from_owner(m) and _now_ms() - int(m.get("ts") or 0) <= SAME_ASK_DAYS * 86400000
                            for m in history)
    short_thanks = is_short_thanks(draft)
    verbatim = None
    kept = []
    for f in fs:
        c = _criterion(f) if isinstance(f, dict) else None
        if c in (1, 7) and short_thanks:
            continue
        if c == 1:
            if verbatim is None:
                verbatim = repeats_sent_sentence(draft, sent)
            if not verbatim:
                continue
        if c == 7 and not recent_ask_window:
            continue
        kept.append(f)
    if len(kept) == len(fs):
        return sample
    out = {**sample, "findings": kept, "repeat_bar_dropped": len(fs) - len(kept)}
    if str(sample.get("verdict", "")).lower() != "pass" and not kept:
        out["verdict"] = "pass"
    return out


def filter_note_findings(sample: dict, draft: str, mode: str = "draft") -> dict:
    """Drop note-only findings; a fail whose every finding was note-only becomes a pass."""
    sample = filter_no_evidence_findings(sample)
    if mode != "draft" or commits_owner(draft) or "error" in sample:
        return sample
    fs = sample.get("findings") or []
    kept = [f for f in fs if not (isinstance(f, dict) and is_note_only_finding(f))]
    out = {**sample, "findings": kept, "note_only_dropped": len(fs) - len(kept)}
    if str(sample.get("verdict", "")).lower() != "pass" and fs and not kept:
        out["verdict"] = "pass"
    return out


_SLACK_USER_ID = re.compile(r"^[UW][0-9A-Z]{8,11}$")


def slack_dm_channel(user_id: str) -> tuple[str, str]:
    """A Slack send may name a person (U...) instead of a conversation. Slack opens the DM
    when it posts, but a history read only takes a conversation id, so the check answered
    channel_not_found and the card could never stage (previously causing repeated failed
    staging retries). Find the DM with that person in Owner's own DM list, read-only.
    Returns (conversation id or "", coverage). A complete list with no such DM is a fact,
    not an error: there is no history to read. Anything else fails closed."""
    try:
        spec = _ilu.spec_from_file_location("slack_read_pc", SLACK_READ)
        sr = _ilu.module_from_spec(spec)
        spec.loader.exec_module(sr)
        tok = sr.load_user_token()
        cursor = None
        for _ in range(20):
            d = sr.slack_get(tok, "users.conversations", {"types": "im", "limit": 999, "cursor": cursor})
            if not d.get("ok"):
                return "", f"error: {d.get('error') or 'DM list unreadable'}"
            for c in d.get("channels") or []:
                if c.get("user") == user_id and c.get("id"):
                    return c["id"], "resolved"
            cursor = (d.get("response_metadata") or {}).get("next_cursor")
            if not cursor:
                return "", f"no direct message conversation exists with {user_id}"
        return "", "error: DM list did not finish paging"
    except Exception as e:  # noqa: BLE001
        return "", f"error: {e}"


def slack_channel_history(channel: str) -> tuple[list[str], str]:
    """The real conversation with a Slack recipient (DM or channel), read directly, because a
    name search never finds a person's own posts (they carry user ids, not names)."""
    if not channel or not SLACK_READ.exists():
        return [], "skipped (no channel)"
    if _SLACK_USER_ID.match(channel):
        dm, why = slack_dm_channel(channel)
        if not dm:
            return [], why  # an "error: ..." fails closed in the caller; "no DM exists" reads as no history
        channel = dm
    try:
        cmd = [sys.executable, str(SLACK_READ), "history", "--channel", channel,
               "--hours", str(min(LOOKBACK_DAYS, 21) * 24), "--limit", "60"]
        # slack_read now waits out 429 Retry-After itself; a busy channel can
        # take about 90 seconds, so the hard deadline here is 180 seconds.
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=_cap(180))
        if "429" in (r.stderr or "") and not (r.stdout or "").strip():
            _gws_sleep(20)  # Slack rate limit: one bounded retry, then fail closed
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=_cap(90))
        data = json.loads(r.stdout or "{}")
        if not data.get("ok"):
            return [], f"error: {data.get('error') or r.stderr[-200:]}"
        lines = []
        for m in sorted(data.get("messages") or [], key=lambda x: float(x.get("ts") or 0)):
            lines.append(f"[DIRECT {channel} ts {m.get('ts')}] {m.get('user','')}: {str(m.get('text',''))[:600]}")
            for rp in m.get("replies") or []:
                lines.append(f"  [DIRECT reply ts {rp.get('ts')}] {rp.get('user','')}: {str(rp.get('text',''))[:600]}")
        return lines[-60:], f"read {len(lines)} messages directly"
    except Exception as e:  # noqa: BLE001
        return [], f"error: {e}"


def slack_user_legend(lines: list[str], limit: int = 12) -> str:
    """Resolve Slack user ids seen in the direct lines to real names (users.info, read-only)."""
    ids = []
    for ln in lines:
        for u in re.findall(r"\b(U[0-9A-Z]{8,11})\b", ln):
            if u != OWNER_SLACK_ID and u not in ids:
                ids.append(u)
    if not ids:
        return ""
    try:
        spec = _ilu.spec_from_file_location("slack_read_pc", SLACK_READ)
        sr = _ilu.module_from_spec(spec)
        spec.loader.exec_module(sr)
        tok = sr.load_user_token()
        names = []
        for u in ids[:limit]:
            d = sr.slack_get(tok, "users.info", {"user": u})
            prof = (d.get("user") or {}).get("profile") or {}
            nm = prof.get("real_name") or (d.get("user") or {}).get("real_name") or ""
            if nm:
                names.append(f"{u} is {nm}")
        return (" " + "; ".join(names) + ".") if names else ""
    except (Exception, SystemExit):  # noqa: BLE001  load_user_token exits when Keychain is busy
        return ""


def slack_thread_lines(spec: str, cap: int = 600) -> tuple[list[str], str]:
    """A related Slack thread given as CHANNEL:TS (the recipient posted the work there, not in
    the DM; e.g., deliverables posted in a shared channel thread)."""
    ch, _, ts = (spec or "").partition(":")
    if not ch or not ts:
        return [], f"error: bad thread spec {spec!r}, want CHANNEL:TS"
    cmd = [sys.executable, str(SLACK_READ), "thread", "--channel", ch, "--ts", ts]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        if "429" in (r.stderr or "") and not (r.stdout or "").strip():
            _gws_sleep(20)
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        data = json.loads(r.stdout or "{}")
        if not data.get("ok"):
            return [], f"error: {data.get('error') or r.stderr[-200:]}"
        # slack_read returns the opening message as "parent", apart from the replies; without it
        # the message being answered was never read (otherwise a thread with no replies yet can read as empty).
        msgs = data.get("messages") or ([data["parent"]] if data.get("parent") else []) + (data.get("replies") or [])
        return [f"[DIRECT thread {ch} ts {m.get('ts')}] {m.get('user','')}: {str(m.get('text',''))[:cap]}" for m in msgs], \
            f"read thread {spec} ({len(msgs)} messages)"
    except Exception as e:  # noqa: BLE001
        return [], f"error: {e}"


def _turn_header(lines: list[str], i: int) -> str:
    for j in range(i, max(-1, i - 400), -1):
        if lines[j].startswith("### ") or lines[j].startswith("## "):
            return lines[j].lstrip("# ").strip()
    return ""


class VaultSweepTimeout(RuntimeError):
    """The vault scan could not finish its first round inside its time budget."""


class _VaultFile:
    """One vault file, read once per process: its lines, its lowercased text and where each
    line starts in that text, so a term is found with a fast substring search instead of a
    Python test on every line."""
    __slots__ = ("path", "lines", "low", "starts", "_headers", "_hits")

    def __init__(self, path: Path, text: str):
        self.path = path
        self.lines = text.splitlines()
        low = text.lower()
        low_lines = low.splitlines(keepends=True)
        if len(low_lines) != len(self.lines):  # lowering changed the line count (rare Unicode)
            low_lines = [ln.lower() + "\n" for ln in self.lines]
            low = "".join(low_lines)
        self.low = low
        starts, pos = [], 0
        for ln in low_lines:
            starts.append(pos)
            pos += len(ln)
        self.starts = starts
        self._headers = None
        self._hits: dict[tuple, list[int]] = {}


_VAULT_CACHE: dict = {"sig": None, "corpus": []}
_VAULT_LOCK = __import__("threading").Lock()
_VAULT_SCAN_LOCK = __import__("threading").Lock()


def _vault_files() -> list[Path]:
    files: list[Path] = []
    for d, pat in ((CONV_DIR, "*.md"), (TASK_DIR, "*.md"), (DONE_TASK_DIR, "*.md")):
        if d.exists():
            files += sorted(d.glob(pat))
    # Recent daily logs: the CFO, task and triage jobs record payments and closures there
    # (some completed payments live only there and in a Completed task).
    if DAILY_DIR.exists():
        files += sorted(DAILY_DIR.glob("20??-??-??.md"))[-DAILY_LOOKBACK_DAYS:]
    if MEMORY_MD.exists():
        files.append(MEMORY_MD)
    return files


def _vault_corpus() -> list[_VaultFile]:
    """Every file the sweep reads, loaded once per process and reused for each recipient and
    each round. Rebuilt when any file changes (path, size or modified time)."""
    with _VAULT_LOCK:
        return _vault_corpus_locked()


def _vault_corpus_locked() -> list[_VaultFile]:
    files = _vault_files()
    sig = []
    for f in files:
        try:
            st = f.stat()
            sig.append((str(f), st.st_mtime_ns, st.st_size))
        except OSError:
            sig.append((str(f), 0, 0))
    sig_t = tuple(sig)
    if _VAULT_CACHE["sig"] == sig_t:
        return _VAULT_CACHE["corpus"]
    old = {str(e.path): (s, e) for s, e in zip(_VAULT_CACHE["sig"] or (), _VAULT_CACHE["corpus"])}
    corpus = []
    kept_sig = []
    for f, s in zip(files, sig_t):
        prev = old.get(str(f))
        if prev and prev[0] == s:
            corpus.append(prev[1])
            kept_sig.append(s)
            continue
        try:
            text = f.read_text(errors="ignore")
        except Exception:  # noqa: BLE001  moved or completed by another job mid-sweep
            continue
        corpus.append(_VaultFile(f, text))
        kept_sig.append(s)
    _VAULT_CACHE["sig"] = sig_t if len(corpus) == len(files) else None
    _VAULT_CACHE["corpus"] = corpus
    return corpus


def _is_word(ch: str) -> bool:
    return ch.isalnum() or ch == "_"


def _word_bounded_at(text: str, pos: int, n: int) -> bool:
    r"""True when text[pos:pos+n] sits between word boundaries, exactly as \b...\b does."""
    before = pos > 0 and _is_word(text[pos - 1])
    after = pos + n < len(text) and _is_word(text[pos + n])
    return _is_word(text[pos]) != before and _is_word(text[pos + n - 1]) != after


def _word_bounded_in(text: str, t: str) -> bool:
    pos = text.find(t)
    while pos != -1:
        if _word_bounded_at(text, pos, len(t)):
            return True
        pos = text.find(t, pos + 1)
    return False


def _term_lines(e: _VaultFile, t: str, whole_word: bool) -> list[int]:
    """Indexes of the lines of this file that hold the lowered term t (cached per file)."""
    key = (t, whole_word)
    got = e._hits.get(key)
    if got is not None:
        return got
    low, starts, n, out = e.low, e.starts, len(t), []
    last = len(starts) - 1
    pos = low.find(t)
    while pos != -1:
        if whole_word and not _word_bounded_at(low, pos, n):
            pos = low.find(t, pos + 1)
            continue
        i = bisect.bisect_right(starts, pos) - 1
        out.append(i)
        if i >= last:
            break
        pos = low.find(t, starts[i + 1])  # one hit per line is enough: jump to the next line
    e._hits[key] = out
    return out


def _header_at(e: _VaultFile, i: int) -> str:
    """Same answer as _turn_header(e.lines, i): the nearest heading at or above line i, within
    400 lines. Uses a per-file list of heading lines instead of walking back every time."""
    if e._headers is None:
        e._headers = [j for j, ln in enumerate(e.lines) if ln.startswith("### ") or ln.startswith("## ")]
    k = bisect.bisect_right(e._headers, i) - 1
    if k >= 0 and e._headers[k] > i - 400:
        return e.lines[e._headers[k]].lstrip("# ").strip()
    return ""


def vault_context(terms: list[str], rounds: int = VAULT_ROUNDS, draft: str = "",
                  weak: list[str] | None = None,
                  anchors: list[str] | None = None,
                  budget_sec: float | None = None) -> tuple[list[str], list[dict]]:
    """Multi-round sweep of Owner's own record: every Discord conversation transcript
    (their words there are authoritative: "already sent", "closed", "done"), MEMORY.md
    suppressions and active task files. A snippet counts only when it matches two or
    more distinct terms. Each round adds proper nouns found in the best snippets, until
    a round finds nothing new. Returns (snippet lines, search log)."""
    # Performance fix: the old scan tested every term against
    # every line in Python for each recipient without a time limit.
    # Keep the scan within the staging deadline to avoid blocking delivery.
    # Find each term with one fast pass over
    # each file's lowercased text and only then looks at the lines that hold a term. Same
    # snippets, same order (tests/test_vault_scan_fast.py compares old and new on the real
    # vault). It also runs under a hard time budget: a first round that cannot finish raises
    # VaultSweepTimeout (the vault is a core source, so callers fail closed fast with a clear
    # error); a later round that runs out of time stops there and says so in the log.
    budget = VAULT_BUDGET_SEC if budget_sec is None else budget_sec
    t_end = _time.monotonic() + budget
    corpus = _vault_corpus()
    lines_of = {str(e.path): e.lines for e in corpus}
    weak_l = {t.lower() for t in (weak or [])}
    seen_terms = {t.lower() for t in terms} | weak_l
    original = {t.lower() for t in terms} - weak_l
    active = list(dict.fromkeys(list(terms) + list(weak or [])))
    found: dict[tuple, tuple] = {}
    log: list[dict] = []
    for rnd in range(1, rounds + 1):
        low_terms = [t.lower() for t in active]
        # One entry per distinct lowered term. Short terms (ATO, PRN, IRS) match whole words
        # only, so "ato" never hits "automation". A term holding a line break can never sit
        # on one line or in the three-line window (joined with spaces), so it never matches.
        uniq = [t for t in dict.fromkeys(low_terms) if t and len(("x" + t + "x").splitlines()) == 1]
        phrases = [t for t in uniq if " " in t]  # may also match across a line break in the window
        new_hits = 0
        timed_out = False
        for e in corpus:
            if _time.monotonic() > t_end:
                timed_out = True
                break
            direct: dict[int, set[str]] = {}
            for t in uniq:
                for i in _term_lines(e, t, len(t) <= 4):
                    s = direct.get(i)
                    if s is None:
                        direct[i] = {t}
                    else:
                        s.add(t)
            if not direct:
                continue
            lines = e.lines
            for i in sorted(direct):
                matched = set(direct[i])
                if i - 1 in direct:
                    matched |= direct[i - 1]
                if i + 1 in direct:
                    matched |= direct[i + 1]
                if phrases:
                    # A phrase can straddle a line break inside the window ("... acme" then
                    # "corp ..."), which the old scan counted. Checked only on lines that
                    # already hold a term.
                    missing = [t for t in phrases if t not in matched]
                    if missing:
                        window = " ".join(lines[max(0, i - 1): i + 2]).lower()
                        for t in missing:
                            if (_word_bounded_in(window, t) if len(t) <= 4 else t in window):
                                matched.add(t)
                orig = matched & original
                if len(orig) < 2 and not (orig and len(matched) >= 3):
                    continue
                if weak_l and not orig:
                    continue
                score = 2 * len(orig) + min(3, 0.5 * len(matched - original))
                is_owner = _header_at(e, i).lower().endswith("user")
                key = (str(e.path), i // 3)
                prev = found.get(key)
                if prev is None:
                    new_hits += 1
                if prev is None or score > prev[0]:
                    found[key] = (score, e.path, i, lines[i], sorted(matched), is_owner)
        if timed_out:
            if rnd == 1:
                raise VaultSweepTimeout(
                    f"vault scan timed out: round 1 did not finish within {budget:.0f}s "
                    f"({len(corpus)} files). The host is overloaded; retry.")
            log.append({"deadline": f"stopped in round {rnd} after {budget:.0f}s; rounds 1 to {rnd - 1} complete"})
            break
        log.append({"round": rnd, "terms": active, "new_snippets": new_hits})
        best = sorted(found.values(), key=lambda x: -x[0])[:10]
        nxt = []
        for _, _, _, line, _, _ in best:
            for m in re.findall(r"\b[A-Z][a-zA-Z&'-]{3,}\b", line):
                if m.lower() not in seen_terms and m.lower() not in STOPWORDS:
                    seen_terms.add(m.lower())
                    nxt.append(m)
        if not nxt or new_hits == 0:
            break
        active = active + nxt[:8]
    entry_of = {str(e.path): e for e in corpus}
    _mt: dict[str, float] = {}

    def _mtime(path):
        # A vault file can be moved or completed by another job mid-sweep; never crash on it.
        k = str(path)
        if k not in _mt:
            try:
                _mt[k] = path.stat().st_mtime
            except OSError:
                _mt[k] = 0.0
        return _mt[k]
    order = sorted(found.values(), key=lambda x: (-x[0], -_mtime(x[1])))
    if draft:
        dsh = _shingles(draft)
        kept, dropped = [], 0
        for x in order:
            _, f, i, _, _, is_owner = x
            lines = lines_of[str(f)]
            snip = " ".join(l.strip() for l in lines[max(0, i - 1): i + 2] if l.strip())
            if not is_owner and is_own_draft_note(snip, _header_at(entry_of[str(f)], i), dsh):
                dropped += 1
                continue
            kept.append(x)
        order = kept
        log.append({"own_draft_notes_excluded": dropped})
    # Owner's own words get reserved slots: "already sent" from them outranks any bot summary.
    # Owner's newest words about THIS person win the reserved slots (previously,
    # those slots could fill with duplicate, unrelated lines that matched only
    # signature words (e.g., sign-offs or company name), hiding Owner's latest
    # explicit instruction and causing the judge to block a requested email).
    # Dedupe by text, then give up to 5 slots to the newest Owner turns in transcripts that name
    # the person, and the rest by score.
    seen_txt: set[str] = set()
    vin_all = []
    for x in order:
        if not x[5]:
            continue
        k = re.sub(r"\s+", " ", x[3].strip().lower())[:200]
        if k in seen_txt:
            continue
        seen_txt.add(k)
        vin_all.append(x)
    anc = [a.lower() for a in (anchors or []) if a and len(a) >= 4]

    def _near_anchor(x) -> bool:
        # The person is named within ANCHOR_WINDOW lines of Owner's words (their turn, or the bot
        # turns around it), so the words are about this person, not just the same file.
        ls = lines_of[str(x[1])]
        near = "\n".join(ls[max(0, x[2] - ANCHOR_WINDOW): x[2] + ANCHOR_WINDOW]).lower()
        return any(a in near for a in anc)

    anchored = [x for x in vin_all if anc and _near_anchor(x)]
    anchored.sort(key=lambda x: (_turn_header(lines_of[str(x[1])], x[2]), x[2]), reverse=True)
    owner = anchored[:5]
    owner += [x for x in vin_all if x not in owner][:8 - len(owner)]
    # Done-evidence slots: a specific anchor next to a done-signal (paid, receipt, closed) is what
    # decides whether a commitment line is still true (e.g., an already-paid bill).
    done_l = {d.lower() for d in DONE_SIGNALS}
    done_ev = [x for x in order if x not in owner and (set(x[4]) & done_l) and len(set(x[4]) & original) >= 2][:6]
    rest = [x for x in order if x not in owner and x not in done_ev
            and (not x[5] or x in vin_all)]  # duplicate Owner lines stay out
    ranked = owner + done_ev + rest[:max(0, MAX_VAULT_SNIPPETS - len(owner) - len(done_ev))]
    out = []
    for score, f, i, line, matched, is_owner in ranked:
        lines = lines_of[str(f)]
        snippet = " ".join(l.strip() for l in lines[max(0, i - 1): i + 2] if l.strip())[:700]
        rel = f.relative_to(VAULT) if str(f).startswith(str(VAULT)) else f
        who = "OWNER SAID" if is_owner else "note"
        out.append(f"[{who} | {rel.name} | {_turn_header(lines, i)} | matched {', '.join(matched)}] {snippet}")
    return out, log


def gmail_by_name(name: str) -> tuple[list[dict], list[str]]:
    """Name-only Gmail history (chat cards and proposals have no address)."""
    if not name or len(name) < 3:
        return [], []
    global_q = f"\"{name}\" newer_than:{LOOKBACK_DAYS}d -category:promotions -category:updates"
    msgs: list[dict] = []
    errors: list[str] = []
    for acct in ACCOUNTS:
        try:
            lst = _gmail(acct, ["messages", "list"], {"q": global_q, "maxResults": 15})
            for ref in lst.get("messages") or []:
                m = _gmail(acct, ["messages", "get"], {"id": ref["id"], "format": "full"})
                labels = m.get("labelIds") or []
                if "DRAFT" in labels:
                    continue
                h = {x["name"].lower(): x["value"] for x in m.get("payload", {}).get("headers", [])}
                msgs.append({
                    "account": acct, "id": m["id"], "thread": m.get("threadId"),
                    "date": h.get("date", ""), "from": h.get("from", ""), "to": h.get("to", ""),
                    "subject": h.get("subject", ""), "sent": "SENT" in labels,
                    "body": _strip_quoted(_plain(m.get("payload", {})))[:MAX_CHARS_PER_MSG],
                    "ts": int(m.get("internalDate", "0")),
                })
        except Exception as e:  # noqa: BLE001
            errors.append(f"{acct}: {e}")
    msgs.sort(key=lambda x: x["ts"])
    return msgs[-MAX_MESSAGES:], errors


def build_prompt(draft: str, person: str, history: list[dict], slack: list[str],
                 vault: list[str] | None = None, mode: str = "draft", other: list[str] | None = None) -> str:
    hist = "\n\n".join(
        f"--- {'SENT BY OWNER' if m['sent'] else 'RECEIVED'} | {m['date']} | {m['account']} | from {m['from']} | to {m['to']} | subject: {m['subject']} | id {m['id']}\n{m['body']}"
        for m in history) or "(no email history with this person)"
    sl = "\n".join(slack) or "(no Slack mentions found)"
    vl = "\n".join(vault or []) or "(no matching notes in Owner's assistant threads, task files or suppressions)"
    v_said = [x for x in (vault or []) if x.startswith("[OWNER SAID")]
    v_notes = [x for x in (vault or []) if not x.startswith("[OWNER SAID")]
    vsl = "\n".join(v_said) or "(none)"
    vnl = "\n".join(v_notes) or "(none)"
    ol = "\n".join(other or []) or "(no matches in Teams, Attio, Drive, calendar, HubSpot, Linear or other registered sources)"
    if mode == "propose":
        return f"""You are checking an item an assistant wants to present to the owner as open and needing action
(a task, nudge, follow-up, brief line or recommendation) involving {person}.
Core rule: check all available context across every channel before presenting
any recommendation, so items already sent, resolved, or discussed in a prior
thread are never re-proposed.
FAIL (do not present) if ANY evidence below shows the item was already sent, done, answered, declined, handed off,
parked or closed, by Owner or anyone on their side, in any channel. Owner's own words in their assistant threads are
authoritative even when no email or Slack trace exists. Also FAIL if the item misreads what is actually being asked.
PASS only if the item is still genuinely open given all the evidence.

--- OWNER'S ASSISTANT THREADS, TASK FILES AND SUPPRESSIONS (their words are authoritative) ---
{vl}
--- EMAIL HISTORY (both Gmail accounts) ---
{hist}
--- SLACK ---
{sl}
--- EVERY OTHER SOURCE (Microsoft Teams, Attio, Drive, calendar, HubSpot, Linear, messaging bridges) ---
{ol}
--- PROPOSED ITEM ---
{draft.strip()}
--- END ITEM ---

Reply with ONLY one JSON object:
{{"verdict": "pass" or "fail", "findings": [{{"draft_phrase": "...", "already_in": "source and date", "evidence": "short quote"}}], "suggestion": "one sentence"}}
"""
    return f"""You are checking a draft that an assistant prepared for the owner to send to {person}.
Core rule: consider all context across every channel before suggesting an action or
drafting a message, so recipients are never re-sent an update they already saw.

Your job: using the REAL history below, decide whether the draft is redundant or out of context. FAIL it if any of:
1. It repeats a sentence Owner already sent this person, word for word or nearly (the same claim in mostly the
   same words). Quote that earlier sentence as evidence. Mentioning again a topic, product, launch, feature or
   channel in NEW words is NOT a finding (code 31).
2. It asks for something the person already did, already answered, or already declined.
7. It makes the same ask Owner already made this person within the last 14 days. An ask last made more than
   14 days ago is a fair follow-up and is not a finding.
3. It ignores the latest message in the history (an unanswered question from them, a change in their situation)
   in a way that makes THIS draft's content wrong or tone-deaf. Only a latest message about the SAME topic as the
   draft counts here.
4. It thanks them for, or refers to, a SPECIFIC thing that does not match what the history shows. General warmth
   or appreciation for their ongoing help ("thanks for keeping things moving") is required courtesy, never a finding.
5. Owner's assistant threads or suppressions show they already sent, handled or closed this item.
6. It promises that Owner will do, pay, handle, check or "take care of" something (a commitment line) when any
   evidence (a payment or receipt, a completed task, a daily log entry, a Drive file, a calendar event, a Slack or
   Teams message) shows it is already done, or shows someone else already did it. The fitting reply then says
   it is done (for example "already paid earlier this week, all sorted"), it never promises the work again. Also FAIL a
   commitment line when the evidence never shows what the item even is (for example an attachment nobody read).
PASS only if every claim of news in the draft is genuinely new to this person given the history, and the draft
fits where the conversation actually stands. A genuinely new item (a date or event never mentioned) can pass even
when older context exists, as long as the draft does not re-announce the old parts as new.
Not redundancy (never FAIL for these):
- A short thank-you note (a few lines whose purpose is to thank them) never fails criterion 1 or 7, even when it
  mentions the launch or news again (code 31). Criteria 2 to 6 still apply to it.
- Answering the person's own question, or correcting something they assumed (for example they proposed January
  and the draft says February). A different value is new information, not a repeat.
- Phrases that appear only in assistant notes, task files, research refreshes or unsent drafts. Only text actually
  SENT to or RECEIVED from this person counts as "already told" or "already asked".
- Following Owner's latest instruction in their assistant threads about what this draft must say. Their newest words
  there decide the draft's content.
- Anything that only an ASSISTANT NOTE says. Assistant notes (task files, research refreshes, "Current state"
  blocks, handoffs, daily logs, bot turns in Owner's threads) are often stale and were never seen by this person.
  They are never evidence of what this person sent, received, saw or asked, and never outrank live Slack or email.
  If a note says the latest version is X but the draft mentions a later Y, that is not a finding.
- A word budget, length budget or time budget in a creative brief. That is not pricing.
- Answering the person's latest question in the form they asked for (for example a high-level description when
  they asked for one, with no files or records attached). That is following their message, not ignoring it.
- Agreeing to, confirming or accepting the scope of a proposal the person made in their own later message (they
  wrote "X is a good place to start", the draft says "starting with X works for us"), even when Owner named X to
  them earlier. A reply to their proposal is not a re-announcement of Owner's older message.
- A worry about wording, scope, tone, strategy or policy that the history does not show is already said, done or
  contradicted. This check is only about redundancy and fit with the history; other checks judge wording.
- An unanswered question from the person about a DIFFERENT, unrelated topic (e.g., an open
  question about one matter should not block a new ask on an unrelated topic). People handle several topics at
  once with the same person. A new, different ask never has to wait for an unrelated open question, and never
  FAIL a draft only because it does not answer one. Criterion 3 applies only when the open message is about the
  same matter as the draft.
Self-consistency: if your suggestion would keep the draft as written, or calls it fitting or
appropriate, the verdict
is "pass". Every finding must name the criterion number (1 to 7) it breaks and quote the history text that the
draft repeats or contradicts.
Your suggestion must never add wording that commits Owner to buy, book, proceed, accept or check availability for
booking (never accept a proposal without explicit owner approval).

--- EMAIL HISTORY WITH THIS PERSON (oldest first, both Gmail accounts, sent and received) ---
{hist}
--- SLACK MENTIONS OF THIS PERSON ---
{sl}
--- EVERY OTHER SOURCE (Microsoft Teams, Attio, Drive, calendar, HubSpot, Linear, messaging bridges; a share
there counts exactly like an email: if Owner already told or sent this person the same thing there, FAIL) ---
{ol}
--- OWNER'S OWN WORDS IN HIS ASSISTANT THREADS (authoritative: anything they called already sent, done or closed
there FAILS a draft that sends, repeats or chases it) ---
{vsl}
--- ASSISTANT NOTES (background only, possibly stale, never seen by this person; never cite them as already_in,
except as proof that a commitment line's work is already done) ---
{vnl}
--- DRAFT ---
{draft.strip()}
--- END DRAFT ---

Reply with ONLY one JSON object:
{{"verdict": "pass" or "fail", "findings": [{{"criterion": 1, "draft_phrase": "...", "already_in": "message id and date", "evidence": "short quote from history"}}], "suggestion": "one sentence: drop the draft, or what a fitting message would do instead"}}
"""


def _load_failover():
    spec = _ilu.spec_from_file_location("agent_failover", _AF_PATH)
    mod = _ilu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _parse(stdout: str) -> dict | None:
    for c in reversed(re.findall(r"\{.*\}", stdout or "", re.S)):
        try:
            obj = json.loads(c)
        except Exception:
            continue
        if isinstance(obj, dict) and "verdict" in obj:
            return obj
    return None


def _one_sample(prompt: str) -> dict:
    af = _load_failover()
    ok, out, err, agent = af.call_llm_with_failover(
        prompt,
        codex_extra_args=[
            "--ignore-user-config", "--model", JUDGE_MODEL,
            "-c", f'model_reasoning_effort="{JUDGE_EFFORT}"',
            "--sandbox", "read-only", "--skip-git-repo-check", "--ephemeral", "-C", str(VAULT),
        ],
        timeout_sec=int(_cap(TIMEOUT_SEC, floor=20)),
        replay_safe=True,
    )
    if not ok:
        return {"error": f"backend failure: {err}", "agent": agent}
    v = _parse(out)
    if v is None:
        return {"error": "unparseable judge output", "agent": agent}
    v["agent"] = agent
    return v


def judge(draft: str, person: str, history: list[dict], slack: list[str],
          vault: list[str] | None = None, mode: str = "draft", other: list[str] | None = None) -> dict:
    prompt = build_prompt(draft, person, history, slack, vault, mode, other)
    key = hashlib.sha256((JUDGE_VERSION + "\0" + prompt).encode()).hexdigest()
    cache_file = CACHE_DIR / f"{key}.json"
    if cache_file.exists():
        try:
            return {**json.loads(cache_file.read_text()), "cached": True}
        except Exception:
            pass
    with cf.ThreadPoolExecutor(max_workers=SAMPLES) as ex:
        samples = list(ex.map(lambda _: _one_sample(prompt), range(SAMPLES)))
    samples = [filter_note_findings(s, draft, mode) for s in samples]
    if mode == "draft":
        samples = [filter_repeat_findings(s, draft, history, list(slack or []) + list(other or []))
                   for s in samples]
    errors = [s["error"] for s in samples if "error" in s]
    answered = [s for s in samples if "error" not in s]
    real_fail = any(str(s.get("verdict", "")).lower() != "pass" for s in answered)
    status = "fail" if real_fail else ("unavailable" if errors else "pass")
    findings = []
    for s in answered:
        for f in s.get("findings") or []:
            if f not in findings:
                findings.append(f)
    sugg = next((s.get("suggestion") for s in answered if s.get("suggestion")), "")
    res = {"status": status, "findings": findings[:6], "suggestion": sugg if status != "pass" else "", "errors": errors,
           "note_only_findings_dropped": sum(s.get("note_only_dropped", 0) for s in answered)}
    # Only passes are cached (audit finding): a cached false "fail" re-blocked every retry.
    if status == "pass" and not errors:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(res))
    return res


_ACTIVE: dict = {"end": None, "seconds": 0.0}


def _left() -> float | None:
    """Seconds left before the running check's deadline, or None when no deadline is set."""
    return None if _ACTIVE["end"] is None else _ACTIVE["end"] - _time.monotonic()


def _cap(default: float, floor: float = 5) -> float:
    """A step's own time limit, never longer than what is left of the whole check."""
    left = _left()
    return default if left is None else max(floor, min(default, left))


def _need(step: str) -> None:
    left = _left()
    if left is not None and left <= 0:
        raise CheckDeadline(f"prior-context check timed out: past its {_ACTIVE['seconds']:.0f}s "
                            f"deadline before {step}")


def _check_one(addr: str, name: str, hist: list[dict], body: str, thread_id: str, topic: str,
               subject: str, progress: dict) -> dict:
    """Everything after the Gmail read for one recipient: Slack, the vault, every registered
    source and the judge. Runs in its own thread so three recipients take the time of one."""
    part: dict = {"errors": [], "timings": {}}
    t0 = _time.monotonic()

    def step(label: str) -> None:
        nonlocal t0
        now = _time.monotonic()
        if progress.get(addr):
            part["timings"][progress[addr]] = round(now - t0, 1)
        t0 = now
        progress[addr] = label
        _trace(f"prior_context:{label}", addr=addr)
        _need(f"{label} for {addr}")

    try:
        step("topic")
        # Topic terms come from the thread and linked tasks, not only the draft text: a short
        # reply ("Got it, I'll take care of it") carries no topic words of its own.
        tterms, tweak, linked = topic_terms(hist, addr, thread_id, topic, subject)
        commit = commits_owner(body)
        weak = tweak + (DONE_SIGNALS if commit else [])
        terms = fan_out_terms(name or addr.split("@")[0], body, [addr.split("@")[1].split(".")[0]])
        terms = list(dict.fromkeys(terms + tterms))[:40]
        step("slack")
        slack, slack_cov = slack_mentions_checked(name, (tterms or terms[1:])[:5])
        if slack_cov.startswith("error"):
            part["errors"].append(f"{addr}: core source slack unreadable: {slack_cov}")
            return part
        anchors = [t for t in re.split(r"[\s<>@.\"]+", f"{name} {addr}") if len(t) >= 4
                   and t.lower() not in ("gmail", "com", "process", "street")]
        step("vault")
        try:
            # The scan is CPU-bound, so parallel scans only slow each other down
            # when they compete for CPU time. Running one at a time
            # keeps every scan inside its own budget however many recipients there are.
            with _VAULT_SCAN_LOCK:
                _need(f"vault for {addr}")
                vault, vlog = vault_context(terms, draft=body, weak=weak, anchors=anchors)
        except VaultSweepTimeout as e:
            part["errors"].append(f"{addr}: core source vault unreadable: {e}")
            return part
        step("registry")
        reg = registry_sweep(terms + [w for w in weak if w.lower() not in ("already", "done")], name, [addr])
        part["coverage"] = reg["coverage"]
        if reg["status"] != "pass":
            part["errors"] += [f"{addr}: {e}" for e in reg["errors"]]
            return part
        step("judge")
        res = judge(body, name or addr, hist, slack, vault, other=reg["lines"])
        step("done")
        rounds = sum(1 for x in vlog if "round" in x)
        cut = next((x["deadline"] for x in vlog if "deadline" in x), "")
        res.update({"email": addr, "messages_read": len(hist), "slack": slack_cov,
                    "vault_snippets": len(vault), "vault_rounds": rounds, "sources": _cov(reg),
                    "terms": terms, "linked_tasks": linked, "commitment": commit})
        part["result"] = res
        part["line"] = (
            f"{addr}: read {len(hist)} emails (both Gmail accounts, sent and received), Slack {slack_cov}, "
            f"vault threads and tasks {len(vault)} snippets over {rounds} rounds"
            f"{' (vault scan ' + cut + ')' if cut else ''}; "
            f"topic terms {', '.join(tterms[:8]) or 'none'}; linked tasks {', '.join(linked) or 'none'}"
            f"{'; commitment line checked against done-signals' if commit else ''}; "
            f"all sources: {_cov(reg)}; prior-context judge {res['status']}")
    except CheckDeadline as e:
        part["errors"].append(f"{addr}: {e}")
    except Exception as e:  # noqa: BLE001  one recipient's crash is `unavailable`, never a hang
        part["errors"].append(f"{addr}: check could not run in step {progress.get(addr, '?')} "
                              f"({type(e).__name__}: {e})")
    return part


def check(to: str, cc: str | None, body: str, names: dict[str, str] | None = None,
          thread_id: str = "", topic: str = "", subject: str = "",
          deadline_sec: float | None = None) -> dict:
    """Prior-context check for an email draft. Always returns inside its deadline
    (CHECK_DEADLINE_SEC): a step that runs out of time makes the check `unavailable` with
    "timed out" and the step named, never a run that does not come back."""
    import threading
    names = names or {}
    out = {"status": "pass", "results": [], "errors": [], "lines": [], "timings": {}}
    seconds = CHECK_DEADLINE_SEC if deadline_sec is None else deadline_sec
    _ACTIVE.update(end=_time.monotonic() + seconds, seconds=seconds)
    addrs = _addresses(to, cc)
    progress: dict = {}
    parts: dict = {}
    try:
        # Phase A, on the main thread (the token supplier needs it): each person's real
        # Gmail history by address, both accounts.
        ready = []
        for addr in addrs:
            name = names.get(addr, "")
            t0 = _time.monotonic()
            _trace("prior_context:gmail", addr=addr)
            left = _left()
            if left is not None and left <= 0:
                parts[addr] = {"errors": [f"{addr}: prior-context check timed out: past its "
                                          f"{seconds:.0f}s deadline before the Gmail read"], "timings": {}}
                continue
            hist, gerr = gmail_history(addr, name)
            if gerr:
                parts[addr] = {"errors": [f"{addr} gmail {e}" for e in gerr],
                               "timings": {"gmail": round(_time.monotonic() - t0, 1)}}
                continue
            if not name:
                for m in hist:
                    if addr in m["from"].lower():
                        name = m["from"].split("<")[0].strip().strip('"')
                        break
            ready.append((addr, name, hist, round(_time.monotonic() - t0, 1)))
        # The thread this draft replies in goes out with the reply, so every recipient's
        # history holds it, quotes included. Example: if a recipient was dropped from a
        # reply carrying a revised document, their check would see only the earlier version.
        if thread_id:
            shared = {m["id"]: m for _a, _n, h, _t in ready for m in h if m.get("thread") == thread_id}
            for _a, _n, h, _t in ready:
                have = {m["id"] for m in h}
                h.extend(m for i, m in shared.items() if i not in have)
                h.sort(key=lambda x: x["ts"])
        # Phase B: one thread per recipient, a few at a time.
        gate = threading.Semaphore(max(1, MAX_PARALLEL_RECIPIENTS))
        threads = []

        def run(addr, name, hist):
            with gate:
                parts[addr] = _check_one(addr, name, hist, body, thread_id, topic, subject, progress)

        for addr, name, hist, _ in ready:
            t = threading.Thread(target=run, args=(addr, name, hist), daemon=True,
                                 name=f"prior-context-{addr}")
            t.start()
            threads.append((addr, t))
        for addr, t in threads:
            t.join(timeout=max(0.0, (_left() or 0.0)) + JOIN_GRACE_SEC)  # steps cap themselves; a little grace
            if t.is_alive():
                parts[addr] = {"errors": [f"{addr}: prior-context check timed out after {seconds:.0f}s "
                                          f"in step {progress.get(addr, 'start')}"], "timings": {}}
        gmail_secs = {a: g for a, _, _, g in ready}
        for addr in addrs:  # merge in recipient order, same rules as before
            part = parts.get(addr) or {"errors": [f"{addr}: check did not run"], "timings": {}}
            tm = dict(part.get("timings") or {})
            if addr in gmail_secs:
                tm["gmail"] = gmail_secs[addr]
            out["timings"][addr] = tm
            if part.get("coverage") is not None:
                out.setdefault("coverage", part["coverage"])
            res = part.get("result")
            if res is None:
                out["status"] = "unavailable"
                out["errors"] += part["errors"]
                continue
            out["results"].append(res)
            if res["status"] == "fail":
                out["status"] = "fail"
            elif res["status"] == "unavailable" and out["status"] == "pass":
                out["status"] = "unavailable"
                out["errors"] += res["errors"]
            out["lines"].append(part["line"])
    finally:
        _ACTIVE.update(end=None)
        _trace("prior_context:end", status=out["status"], timings=out["timings"])
    return out


def _person_from_target(target: str) -> str:
    t = re.sub(r"\((?:dm|DM|thread|reply)[^)]*\)", " ", target or "")
    t = re.sub(r"\b(?:DM|dm|to|with|in|thread|reply)\b", " ", t)
    return re.sub(r"\s+", " ", t.replace("#", " ")).strip(" ,:-")


def _bounded(fn):
    """Run a check under the whole-check deadline: past it, the answer is `unavailable` with
    "timed out", never a run that does not come back."""
    import functools

    @functools.wraps(fn)
    def wrapper(*a, deadline_sec: float | None = None, **k):
        seconds = CHECK_DEADLINE_SEC if deadline_sec is None else deadline_sec
        _ACTIVE.update(end=_time.monotonic() + seconds, seconds=seconds)
        try:
            return fn(*a, **k)
        except (CheckDeadline, VaultSweepTimeout) as e:
            return {"status": "unavailable", "results": [], "errors": [str(e)], "lines": []}
        finally:
            _ACTIVE.update(end=None)
    return wrapper


@_bounded
def check_chat(target: str, body: str, channel: str = "", threads: list[str] | None = None) -> dict:
    """Slack and Teams cards: same sweep keyed by the recipient's name or channel."""
    person = _person_from_target(target)
    out = {"status": "pass", "results": [], "errors": [], "lines": []}
    terms = fan_out_terms(person, body)
    hist, gerr = gmail_by_name(person) if person and not target.strip().startswith("#") else ([], [])
    if gerr:
        out["status"] = "unavailable"
        out["errors"] += [f"gmail {e}" for e in gerr]
        return out
    _need("the Slack search")
    slack, slack_cov = slack_mentions_checked(person, terms[1:6])
    if slack_cov.startswith("error"):
        out["status"] = "unavailable"
        out["errors"].append(f"core source slack unreadable: {slack_cov}")
        return out
    if channel and not channel.startswith("19:"):
        direct, dcov = slack_channel_history(channel)
        if dcov.startswith("error"):
            out["status"] = "unavailable"
            out["errors"].append(f"core source slack conversation {channel} unreadable: {dcov}")
            return out
        slack = direct + slack
        slack_cov = f"{slack_cov}; {dcov}"
    if channel or threads:
        # Slack posts carry user ids, not names: tell the judge who is who.
        legend = f"[legend] {OWNER_SLACK_ID} is Owner (SENT BY OWNER)." + slack_user_legend(slack)
        if channel.startswith("D") or _SLACK_USER_ID.match(channel):
            legend += f" In DM {channel} every other user id is {person or target}."
        slack = [legend] + slack
    for spec in threads or []:
        tl, tcov = slack_thread_lines(spec)
        if tcov.startswith("error"):
            out["status"] = "unavailable"
            out["errors"].append(f"core source slack thread unreadable: {tcov}")
            return out
        slack = tl + slack
        slack_cov = f"{slack_cov}; {tcov}"
    _need("the vault scan")
    vault, vlog = vault_context(terms, draft=body)
    _need("the registry sweep")
    reg = registry_sweep(terms, person)
    out["coverage"] = reg["coverage"]
    if reg["status"] != "pass":
        out["status"] = "unavailable"
        out["errors"] += reg["errors"]
        return out
    _need("the judge")
    res = judge(body, person or target, hist, slack, vault, other=reg["lines"])
    res.update({"email": person or target, "messages_read": len(hist), "slack": slack_cov,
                "vault_snippets": len(vault), "sources": _cov(reg)})
    out["results"].append(res)
    if res["status"] != "pass":
        out["status"] = res["status"]
        out["errors"] += res.get("errors") or []
    out["lines"].append(f"{person or target}: read {len(hist)} emails by name, Slack {slack_cov}, "
                        f"vault threads and tasks {len(vault)} snippets over {sum(1 for x in vlog if 'round' in x)} rounds; "
                        f"all sources: {_cov(reg)}; prior-context judge {res['status']}")
    return out


@_bounded
def check_proposal(item: str, people: list[str] | None = None, addresses: list[str] | None = None) -> dict:
    """Before presenting any task, nudge, follow-up or recommendation to Owner: is it still open?"""
    people = people or []
    out = {"status": "pass", "results": [], "errors": [], "lines": []}
    hist: list[dict] = []
    for a in addresses or []:
        h, e = gmail_history(a)
        hist += h
        out["errors"] += e
    for n in people:
        h, e = gmail_by_name(n)
        hist += h
        out["errors"] += e
    if out["errors"]:
        out["status"] = "unavailable"
        return out
    terms = fan_out_terms(" ".join(people), item)
    _need("the Slack search")
    slack, slack_cov = slack_mentions(people[0] if people else "", terms[:6])
    # Read each person's own DM with Owner and search every person by Slack user id: what
    # Owner already told someone usually lives in a DM or a post that tags them by id
    # (e.g., an assistant may re-suggest a welcome DM or recognition post Owner already sent).
    legend = [f"{OWNER_SLACK_ID} is Owner (SENT BY OWNER); a post saying 'Sent by YourProduct on behalf of Owner' is also Owner's own"]
    for n in people:
        for uid in slack_user_ids(n)[:2]:
            legend.append(f"{uid} is {n}")
            if n != (people[0] if people else ""):
                more, mcov = slack_mentions(n, [])
                slack += more
                slack_cov = f"{slack_cov}; {n}: {mcov}"
            direct, dcov = slack_channel_history(uid)
            if direct:
                slack = [f"[DM between Owner and {n}]"] + direct + slack
            slack_cov = f"{slack_cov}; DM {n}: {dcov}"
    if len(legend) > 1:
        slack = ["[legend] " + ". ".join(legend) + "."] + slack
    _need("the vault scan")
    vault, vlog = vault_context(terms)
    _need("the registry sweep")
    reg = registry_sweep(terms, people[0] if people else "", addresses)
    out["coverage"] = reg["coverage"]
    if reg["status"] != "pass":
        out["status"] = "unavailable"
        out["errors"] += reg["errors"]
        return out
    res = judge(item, ", ".join(people) or "the people involved", hist[-MAX_MESSAGES:], slack, vault,
                mode="propose", other=reg["lines"])
    out["results"].append({**res, "email": ", ".join(people), "vault_snippets": len(vault)})
    out["status"] = res["status"]
    out["errors"] += res.get("errors") or []
    out["lines"].append(f"proposal sweep: {len(hist)} emails, Slack {slack_cov}, vault {len(vault)} snippets "
                        f"over {sum(1 for x in vlog if 'round' in x)} rounds, terms {', '.join(terms[:12])}; all sources: {_cov(reg)}; judge {res['status']}")
    return out


def failure_message(res: dict) -> str:
    if res["status"] == "unavailable":
        return ("Prior-context check unavailable (fail closed): " + "; ".join(res["errors"])[:600]
                + ". Retry. Never stage a draft without reading the person's history (rule prior-context-sweep-before-any-draft).")
    parts = []
    for r in res["results"]:
        if r["status"] != "fail":
            continue
        f = "; ".join(f"\"{x.get('draft_phrase','')}\" vs {x.get('already_in','')}: {x.get('evidence','')}" for x in r["findings"])
        parts.append(f"{r['email']}: {f}. {r.get('suggestion','')}")
    # Lead with the real finding: the old fixed prefix ("Recipient topic line") filled the
    # truncated error on every card and hid what the judge actually flagged.
    return ("Prior-context check failed: " + " | ".join(parts)
            + " Drop the draft or rewrite it to fit where the conversation stands (rule prior-context-sweep-before-any-draft).")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--to", default="")
    ap.add_argument("--cc", default="")
    ap.add_argument("--chat-target", default="", help="Slack or Teams recipient or channel (no email address)")
    ap.add_argument("--chat-channel", default="", help="Slack channel or DM id the card posts to (read directly)")
    ap.add_argument("--chat-thread", action="append", default=[], help="related Slack thread CHANNEL:TS to read (repeatable)")
    ap.add_argument("--propose", action="store_true",
                    help="body is an item about to be presented to Owner; fail = already handled, do not present")
    ap.add_argument("--person", action="append", default=[], help="person name (repeatable), with --propose")
    ap.add_argument("--thread-id", default="", help="Gmail thread being replied in")
    ap.add_argument("--topic", default="", help="what the email is about (card topic line)")
    ap.add_argument("--subject", default="")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--body-file")
    g.add_argument("--body")
    a = ap.parse_args()
    body = Path(a.body_file).read_text() if a.body_file else a.body
    if a.propose:
        res = check_proposal(body, a.person, _addresses(a.to, a.cc))
    elif a.chat_target:
        res = check_chat(a.chat_target, body, a.chat_channel, a.chat_thread)
    elif a.to:
        res = check(a.to, a.cc, body, thread_id=a.thread_id, topic=a.topic, subject=a.subject)
    else:
        ap.error("give --to, --chat-target or --propose")
    print(json.dumps({k: v for k, v in res.items()}, indent=2, default=str))
    sys.exit({"pass": 0, "fail": 1}.get(res["status"], 3))


if __name__ == "__main__":
    main()

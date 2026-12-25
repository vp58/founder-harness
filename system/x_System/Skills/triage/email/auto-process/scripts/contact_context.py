"""CONTACT CONTEXT: Triage needs to check other
conversations with the same contact before considering what to do with an email.

Before triage decides anything about a thread (standing rules, reply owed, the shape
judge, the brief line), it looks at every OTHER recent Gmail thread with the same
contact, in BOTH inboxes, both directions, over the last 90 days. Four facts come
out of that look:

  handled_elsewhere : they answered this contact after their latest message, in a
                      different thread that is a real conversation with them (they
                      wrote in it too, or their message is a reply). A one-way
                      broadcast (newsletter or update) never counts.
  superseded_by     : a NEWER thread with the same contact on the same matter (same
                      subject once Re:/Fwd: is stripped) where they wrote later. The
                      matter lives there now; this older copy is archived.
  active_relationship: a two-way conversation with this exact contact exists in the
                      window (they wrote to them and they wrote to them). A known human,
                      never a cold pitch or bulk mail.
  also_talking_in   : up to two other subjects with this contact (or their company
                      domain, for non-freemail domains), shown on the brief line.

Pure summarise() plus a small per-run cached fetcher. The fetcher is read-only
(threads.list and threads.get metadata) and NEVER raises: any failure yields None,
and None changes nothing (the thread is judged exactly as before).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable

WINDOW_DAYS = 90
MAX_THREADS_PER_ACCOUNT = 6
MAX_REPLY_RECIPIENTS = 6
FREEMAIL = {
    "gmail.com", "googlemail.com", "icloud.com", "me.com", "mac.com", "yahoo.com",
    "hotmail.com", "outlook.com", "live.com", "msn.com", "aol.com", "proton.me",
    "protonmail.com", "gmx.com", "hey.com", "fastmail.com", "yandex.com",
}
INTERNAL_DOMAINS = {"company.example", "product.example", "ops.example"}
_AUTO = re.compile(r"^\s*(automatic reply|auto(-|\s)?reply|out of (the )?office|accepted:|declined:|"
                   r"tentative:|canceled:|cancelled:|event accepted|invitation:|updated invitation)", re.I)
_PREFIX = re.compile(r"^\s*((re|fw|fwd|aw|sv|tr)\s*(\[\d+\])?\s*:\s*)+", re.I)


def _addr(value: str) -> str:
    m = re.search(r"<([^>]+)>", value or "")
    return (m.group(1) if m else (value or "")).strip().strip('"').lower()


def _hdrs(m: dict[str, Any]) -> dict[str, str]:
    return {(h.get("name") or "").lower(): h.get("value") or ""
            for h in ((m.get("payload") or {}).get("headers") or [])}


def _rcpts(h: dict[str, str]) -> list[str]:
    return [_addr(p) for f in ("to", "cc")
            for p in re.split(r",(?![^<]*>)", h.get(f, "")) if _addr(p)]


def subject_root(subject: str) -> str:
    s = _PREFIX.sub("", subject or "").strip().lower()
    return re.sub(r"\s+", " ", s)


def company_domain(addr: str) -> str:
    d = (addr or "").rpartition("@")[2].lower()
    if not d or d in FREEMAIL or d in INTERNAL_DOMAINS:
        return ""
    return d


def _sent(thread: dict[str, Any]) -> list[dict[str, Any]]:
    return [m for m in (thread or {}).get("messages", []) or []
            if "DRAFT" not in (m.get("labelIds") or [])]


def _ms(m: dict[str, Any]) -> int:
    try:
        return int(m.get("internalDate") or 0)
    except Exception:
        return 0


@dataclass
class ContactContext:
    contact: str = ""
    other_threads: int = 0
    handled_elsewhere: bool = False
    handled_in: str = ""
    superseded_by: str = ""
    active_relationship: bool = False
    also_talking_in: list[str] = field(default_factory=list)

    def as_facts(self) -> str:
        """Lines for the judge prompt. Facts, not conclusions."""
        if not self.contact:
            return ""
        L = [f"- Other conversations with {self.contact} in both inboxes, last "
             f"{WINDOW_DAYS} days: {self.other_threads}"]
        if self.also_talking_in:
            L.append("- Also talking with this contact in: "
                     + "; ".join(f'"{s}"' for s in self.also_talking_in))
        L.append("- Two-way conversation with this contact elsewhere (they wrote, they wrote): "
                 + ("yes" if self.active_relationship else "no"))
        if self.handled_elsewhere:
            L.append(f'- Owner already answered this contact after this message, in "{self.handled_in}"')
        if self.superseded_by:
            L.append(f'- A newer thread with this contact on the same matter exists: "{self.superseded_by}"')
        return "\n".join(L)

    def brief_suffix(self) -> str:
        if not self.also_talking_in:
            return ""
        return " Also talking in: " + "; ".join(self.also_talking_in) + "."


def contact_of(thread: dict[str, Any], self_addresses: Iterable[str]) -> str:
    """The person this thread is with: the newest non-self sender."""
    selfs = {s.lower() for s in self_addresses}
    for m in reversed(_sent(thread)):
        a = _addr(_hdrs(m).get("from", ""))
        if a and a not in selfs:
            return a
    return ""


def summarise(thread: dict[str, Any], others: Iterable[dict[str, Any]], contact: str,
              self_addresses: Iterable[str]) -> ContactContext:
    """Pure. `others` are Gmail threads (metadata format) touching the contact or
    their domain, in either account; the current thread is skipped by id."""
    ctx = ContactContext(contact=(contact or "").lower())
    try:
        selfs = {s.lower() for s in self_addresses}
        contact = ctx.contact
        if not contact or contact in selfs:
            return ContactContext()
        cur_id = (thread or {}).get("id", "")
        cur = _sent(thread)
        cur_root = subject_root(_hdrs(cur[0]).get("subject", "")) if cur else ""
        cur_last = max((_ms(m) for m in cur), default=0)
        their_last = max((_ms(m) for m in cur
                          if _addr(_hdrs(m).get("from", "")) == contact), default=0)
        dom = company_domain(contact)
        seen: set[str] = set()
        ranked: list[tuple[int, str]] = []
        for t in others or []:
            tid = t.get("id", "")
            if not tid or tid == cur_id or tid in seen:
                continue
            msgs = _sent(t)
            if not msgs:
                continue
            seen.add(tid)
            subj = (_hdrs(msgs[0]).get("subject") or "(no subject)").strip()
            froms = [_addr(_hdrs(m).get("from", "")) for m in msgs]
            exact = contact in froms or any(contact in _rcpts(_hdrs(m)) for m in msgs)
            domain_hit = bool(dom) and any(
                a.endswith("@" + dom) for m in msgs
                for a in [_addr(_hdrs(m).get("from", ""))] + _rcpts(_hdrs(m)))
            if not (exact or domain_hit):
                continue
            ctx.other_threads += 1
            last = max(_ms(m) for m in msgs)
            ranked.append((last, subj))
            if not exact:
                continue
            they_wrote = contact in froms
            his = [m for m in msgs if _addr(_hdrs(m).get("from", "")) in selfs
                   and contact in _rcpts(_hdrs(m))
                   and len(_rcpts(_hdrs(m))) <= MAX_REPLY_RECIPIENTS]
            if they_wrote and his:
                ctx.active_relationship = True
            if their_last and not ctx.handled_elsewhere:
                for m in his:
                    h = _hdrs(m)
                    is_reply = bool(h.get("in-reply-to", "").strip()) or bool(
                        _PREFIX.match(h.get("subject", "")))
                    if _ms(m) > their_last and (they_wrote or is_reply):
                        ctx.handled_elsewhere, ctx.handled_in = True, subj
                        break
            if (cur_root and len(cur_root) >= 4 and subject_root(subj) == cur_root
                    and they_wrote and last > cur_last and not ctx.superseded_by):
                ctx.superseded_by = subj
        ranked.sort(reverse=True)
        out: list[str] = []
        for _, s in ranked:
            s = re.sub(r"\s*[\u2014\u2013]\s*", ", ", s)  # no em dashes in the brief
            if _AUTO.match(s) or s in out or subject_root(s) == cur_root:
                continue
            out.append(s[:80])
            if len(out) == 2:
                break
        ctx.also_talking_in = out
        return ctx
    except Exception:
        return ContactContext()


class Fetcher:
    """Per-run cache of other-thread lookups, keyed on contact address. `gws` is the
    runner's read-only Gmail caller: gws(config, argv) -> dict."""

    def __init__(self, gws: Callable[..., dict], configs: Iterable[Any],
                 self_addresses: Iterable[str]):
        self.gws = gws
        self.configs = list(configs)
        self.selfs = {s.lower() for s in self_addresses}
        self._threads: dict[str, list[dict[str, Any]] | None] = {}
        self._ctx: dict[str, ContactContext | None] = {}

    def query(self, contact: str) -> str:
        terms = [f"from:{contact}", f"to:{contact}", f"cc:{contact}"]
        dom = company_domain(contact)
        if dom:
            terms += [f"from:{dom}", f"to:{dom}"]
        return "{" + " ".join(terms) + "} newer_than:%dd -in:chats" % WINDOW_DAYS

    def threads_for(self, contact: str) -> list[dict[str, Any]] | None:
        if contact in self._threads:
            return self._threads[contact]
        got: list[dict[str, Any]] = []
        ok = False
        for cfg in self.configs:
            try:
                data = self.gws(cfg, ["users", "threads", "list", "--params", json.dumps(
                    {"userId": "me", "q": self.query(contact),
                     "maxResults": MAX_THREADS_PER_ACCOUNT})])
                ok = True
                for t in (data.get("threads") or [])[:MAX_THREADS_PER_ACCOUNT]:
                    try:
                        got.append(self.gws(cfg, ["users", "threads", "get", "--params", json.dumps(
                            {"userId": "me", "id": t["id"], "format": "metadata"})]))
                        # (metadataHeaders as a list is dropped by the gws CLI and
                        # returns header-less payloads; plain metadata is reliable.)
                    except Exception:
                        continue
            except Exception:
                continue
        self._threads[contact] = got if ok else None
        return self._threads[contact]

    def for_thread(self, thread: dict[str, Any], *, skip: Callable[[dict], bool] | None = None
                   ) -> ContactContext | None:
        """Context for this thread, or None (unknown). `skip(last_message)` lets the
        runner avoid lookups for machine mail."""
        try:
            msgs = _sent(thread)
            if not msgs:
                return None
            contact = contact_of(thread, self.selfs)
            if not contact:
                return None
            if skip is not None:
                last_theirs = next((m for m in reversed(msgs)
                                    if _addr(_hdrs(m).get("from", "")) == contact), msgs[-1])
                if skip(last_theirs):
                    return None
            key = f"{contact}|{thread.get('id', '')}"
            if key in self._ctx:
                return self._ctx[key]
            others = self.threads_for(contact)
            ctx = None if others is None else summarise(thread, others, contact, self.selfs)
            self._ctx[key] = ctx
            return ctx
        except Exception:
            return None

    def peek(self, thread: dict[str, Any]) -> ContactContext | None:
        """Cached context only, never a network call (for brief lines)."""
        try:
            contact = contact_of(thread, self.selfs)
            return self._ctx.get(f"{contact}|{thread.get('id', '')}")
        except Exception:
            return None


__all__ = ["ContactContext", "Fetcher", "summarise", "contact_of", "subject_root",
           "company_domain", "WINDOW_DAYS"]

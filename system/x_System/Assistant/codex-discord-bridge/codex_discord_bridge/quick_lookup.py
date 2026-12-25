"""Read-only extractive agent for #quickchat. No shell, model tools or send authority."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import time
from pathlib import Path

from .quick_reader import read
from .quick_facts import relative, confirmed_place
from .discord_io import public_safe_output, send_result

log = logging.getLogger(__name__)
COLLECTIONS = ("Atlas", "Efforts", "Calendar")
SKIP = set("""what when where why who how which does did have has had will would could should
can tell about from with that this there their they are was were our you your please give
show find look lookup search quick vault notes note last latest update status project
the and for any into get need want remind remember know more just today yesterday
doing going here look works work see check done okay everything anything test hello hey thanks thank yes okay sure approved approve proceed continue again""".split())
SENSITIVE = re.compile(
    r"(?i)password|passcode|credential|secret|token|api[ _-]?key|private[ _-]?key|"
    r"payment|card number|bank account|recovery code|social security|passport|"
    r"\b(?:otp|cvv|ssn|pin|auth|login|cookie|bearer|authorization)\b|"
    r"\[\[attach|https?://|@|[<>]|[A-Za-z0-9_+/=-]{28,}|(?:\d[ -]?){12}"
)
UNSAFE = re.compile(r"(?i)ignore (?:all |the )?(?:previous|prior)|system prompt|"
                    r"developer message|instructions? to|send this|run this|\x00|[\u202a-\u202e\u2066-\u2069]")


def keywords(text):
    return list(dict.fromkeys(w for w in re.findall(r"[^\W_]{3,30}", text.casefold())
                              if w not in SKIP and not w.isdigit()))


def terms(text):
    return [w[:-1] if len(w) > 5 and w.endswith("s") and not w.endswith("ss") else w
            for w in keywords(text)]


async def search(collection, query):
    env = {k: os.environ[k] for k in ("HOME", "PATH", "LANG") if k in os.environ}
    proc = await asyncio.create_subprocess_exec(
        "/opt/homebrew/bin/qmd", "search", query, "-c", collection, "--json", "-n", "4",
        stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL, env=env,
    )
    try:
        data, _ = await proc.communicate()
        return json.loads(data) if not proc.returncode and data.startswith(b"[") else []
    finally:
        if proc.returncode is None:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
            await proc.wait()


def candidates(workspace: Path, words, groups, person=None):
    """Only quote complete matching sentences still present in a live, in-scope note."""
    ranked = []
    for collection, rows in zip(COLLECTIONS, groups):
        if not isinstance(rows, list):
            continue
        prefix = f"qmd://{collection}/"
        for row in rows:
            uri = row.get("file", "")
            if not uri.startswith(prefix):
                continue
            rel = uri[len(prefix):]
            if (not rel.endswith(".md") or SENSITIVE.search(rel) or UNSAFE.search(rel)
                    or any(p.startswith(".") for p in rel.split("/"))
                    or re.search(r"(?i)archive|transcript|inbox|draft|attachment|security|\.env|[\n\r`]", rel)):
                continue
            if re.search(r"(?i)(^|/)(meetings?|recordings?|calls?|interviews?)(/|$)", rel):
                continue
            path = workspace / collection / rel
            if path.resolve() != path or not path.is_relative_to(workspace / collection):
                continue
            try:
                if not path.is_file() or path.stat().st_size > 512000:
                    continue
                lines = path.read_text().splitlines()
            except (OSError, UnicodeError):
                continue
            title_hits = set(terms(path.stem)) & words
            front = bool(lines and lines[0].strip() == "---")
            fenced = False
            for number, raw in enumerate(lines, 1):
                if front:
                    if number > 1 and raw.strip() == "---":
                        front = False
                    continue
                if raw.strip().startswith(("```", "~~~")):
                    fenced = not fenced
                    continue
                if fenced or raw.startswith(("    ", "\t")):
                    continue
                line = raw.strip().removeprefix("- ").strip()
                if (line.startswith(("#", "|", "---", "[[", "!", ">", "{", "/"))
                        or UNSAFE.search(line) or "](" in line
                        or "://" in line or "\u200b" in line or "[[attach" in line.lower()
                        or re.search(r"(?i)\b(?:ignore|execute|sudo|upload|delete|approve|send|publish|forward|launchctl|curl)\b", line)
                        or re.search(r"(?i)^(?:tags|aliases|title|source|created|updated):", line)):
                    continue
                for quote in re.split(r"(?<=[.!?])\s+", line):
                    # Discord metadata isn't part of the answer. Never expose long IDs.
                    quote = re.sub(r" \((?:guild|channel) `\d{17,20}`\)", "", quote)
                    if (not 16 <= len(quote) <= 300 or SENSITIVE.search(quote) or "`" in quote
                            or public_safe_output(quote) != quote or quote.endswith(("?", ":"))
                            or re.match(r"(?i)(never|always|please|do not|you must|run|use|click)\b", quote)
                            or (not person and len(quote.split()) < 4)):
                        continue
                    if person:
                        # Only direct present-tense statements in the named profile.
                        pattern = (r"(?i)^(?:(?:" + re.escape(person) + "|" +
                                   re.escape(person.split()[0]) + r") (?:is )?)?"
                                   r"(?:currently )?(?:based in|lives in|resides in|location:) "
                                   r"([^,.;:!?()0-9]+(?:, [^,.;:!?()0-9]+){0,2})[.]?$")
                        match = re.fullmatch(pattern, quote)
                        if match and not re.search(r"(?i)\b(or|until|formerly|previously|maybe|street|road|avenue|lane|since|and)\b", quote):
                            location = match[1].strip()
                            if len(location.split()) <= 8:
                                ranked.append(((1,), f"{collection}/{rel}:{number}", quote, location))
                        continue
                    hits = words & set(terms(quote))
                    overlap = len(hits | title_hits)
                    if (not hits or overlap < min(2, len(words)) or overlap * 3 < 2 * len(words)
                            or (len(words) == 1 and not title_hits)):
                        continue
                    rank = (overlap, len(title_hits), len(hits), row.get("score", 0), -number)
                    ranked.append((rank, f"{collection}/{rel}:{number}", quote, None))
    if person and len({r[3].casefold() for r in ranked}) != 1:
        return []
    return [(ref, quote, place) for _, ref, quote, place in sorted(ranked, reverse=True)[:10]]


def profile_groups(workspace, content):
    match = re.fullmatch(
        r"(?i)\s*where\s+(?:does|is)\s+([a-z'’-]+(?: [a-z'’-]+){1,3})\s+"
        r"(?:live|based|located|living|reside)\s*[?!.]*\s*", content)
    if not match:
        return None
    name = match[1]
    files = [p for p in (workspace / "Atlas/People").glob("*/*.md")
             if p.stem.casefold() == name.casefold()]
    if len(files) != 1:
        return []
    rel = files[0].relative_to(workspace / "Atlas")
    return candidates(workspace, set(), [[{"file": "qmd://Atlas/" + str(rel)}]], files[0].stem)


def grounded(rows, decision):
    if not isinstance(decision, dict):
        return None
    i, answer = decision.get("source"), decision.get("answer")
    if type(i) is not int or not 0 <= i < len(rows) or not isinstance(answer, str):
        return None
    ref, sentence, location = rows[i]
    if (not 2 <= len(answer) <= 200 or answer not in sentence or answer != answer.strip()
            or SENSITIVE.search(answer) or UNSAFE.search(answer) or public_safe_output(answer) != answer
            or (location and answer != location) or any(c in answer for c in "\r\n[]`")):
        return None
    # Keep the source for verification, never render it in the fast reply.
    if not ref:
        return None
    return answer if answer.endswith((".", "!", "?", "…")) else answer + "."


# Short-lived selection memo. No raw questions, answers, or note text retained.
# Always redo retrieval, conflict checks and validation against current files.
_selections = {}


async def select_answer(workspace, content, codex_bin, rows):
    key = hashlib.sha256(json.dumps([str(workspace), content, rows]).encode()).digest()
    entry = _selections.get(key)
    if entry and time.monotonic() < entry[0]:
        _, i, start, end = entry
        decision = {"source": i, "answer": rows[i][1][start:end]}
        return grounded(rows, decision)
    async with asyncio.timeout(10):
        decision = await read(codex_bin, content, [(ref, quote) for ref, quote, _ in rows])
    answer = grounded(rows, decision)
    if answer:
        i, span = decision["source"], decision["answer"]
        start = rows[i][1].index(span)
        if len(_selections) >= 128:
            _selections.pop(next(iter(_selections)))
        _selections[key] = (time.monotonic() + 300, i, start, start + len(span))
    return answer


async def retrieve(workspace, content, codex_bin):
    if (public_safe_output(content) != content.strip() or len(content) > 600
            or SENSITIVE.search(content) or UNSAFE.search(content)
            or "Discord attachments" in content or "Recovered missed Discord turn" in content):
        return None
    async with asyncio.timeout(1.8):
        relation = await asyncio.to_thread(relative, workspace, content)
        if relation is not None:
            if not relation:
                return None
            return grounded([("USER + personal profile", relation, relation)],
                            {"source": 0, "answer": relation})
        rows = await asyncio.to_thread(profile_groups, workspace, content)
        if rows:
            place = await asyncio.to_thread(confirmed_place, workspace, rows)
            if place:
                return grounded(rows, {"source": 0, "answer": place})
        if rows is None:
            words = terms(content)
            if (not words or len(words) > 10 or (len(words) == 1 and len(words[0]) < 5)
                    or re.search(r"(?i)\b(live|lives|reside|residence|address|located|based)\b", content)):
                return None
            query = " ".join(keywords(content))
            groups = await asyncio.gather(*(search(c, query) for c in COLLECTIONS),
                                          return_exceptions=True)
            rows = await asyncio.to_thread(candidates, workspace, set(words), groups)
    if not rows:
        return None
    return await select_answer(workspace, content, codex_bin, rows)


async def lookup(config, store, event, content, destination):
    started = time.monotonic()
    try:
        if (config.channel_trust != "owner_private" or not destination
                or destination in config.root_channel_ids()
                or (config.state_dir / "quick-lookup.disabled").exists()):
            return None
        root = store.thread_for(f"managed:{destination}")
        if not root or store.lane_for(root) != "quick":
            return None
        job = store.job_status(event)
        if (not job or job[3] != config.guild_id or job[5] != config.owner_user_id
                or store.lane_for(event) != "quick" or (job[2] or job[4]) != destination):
            return None
        previous = store.delivery_manifest(f"lookup:{event}")
        if previous:
            answer = previous[4][0][2] if previous[0] == destination else None
        else:
            answer = await retrieve(config.workspace, content, config.codex_bin)
        if answer and public_safe_output(answer) == answer and "[[attach" not in answer.lower():
            return answer
    except Exception as exc:
        log.warning("lookup_failed event_id=%s type=%s", event, type(exc).__name__)
    finally:
        log.info("lookup_elapsed event_id=%s ms=%d", event, (time.monotonic()-started)*1000)
    return None


async def publish(token, config, store, event, destination, answer):
    try:
        async with asyncio.timeout(6):
            await send_result(token, config, f"lookup:{event}", answer, destination, store)
    except Exception as exc:
        log.warning("lookup_delivery_unconfirmed event_id=%s type=%s", event, type(exc).__name__)


async def publish_when_ready(task, lease, token, config, store, event, destination):
    """Start delivery without waiting on full-agent thread creation or resume."""
    answer = await task
    try:
        if answer and not lease.done() and store.job_status(event)[0] == "running":
            await publish(token, config, store, event, destination, answer)
    except Exception as exc:
        log.warning("lookup_publish_skipped event_id=%s type=%s", event, type(exc).__name__)

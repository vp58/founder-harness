"""Optional owner-only search hints and a single public progress update."""
import asyncio
import hashlib
import json
import logging
import re
import time
from pathlib import Path

from . import quick_lookup as q

log = logging.getLogger(__name__)
_cache = {}
PULSES = "x_System/Skills/automations/project-pulse/state/pulses"


def generation():
    try:
        index = Path.home() / ".cache/qmd/index.sqlite"
        return tuple((s.st_ino, s.st_size, s.st_mtime_ns)
                     for s in (index.stat(), Path(str(index) + "-wal").stat()))
    except OSError:
        return None


async def hits(workspace, query):
    # Cache only ranked paths, never snippets or answers. Always reread live files.
    key = (workspace, hashlib.sha256(query.encode()).digest())
    stamp = generation()
    cached = _cache.get(key)
    if stamp and cached and cached[0] == stamp and cached[1] > time.monotonic():
        return cached[2]
    groups = await asyncio.gather(*(q.search(c, query) for c in q.COLLECTIONS),
                                  return_exceptions=True)
    if not all(isinstance(group, list) for group in groups):
        return []
    paths = [[dict(file=r["file"], score=r.get("score", 0)) for r in group[:4]]
             for group in groups]
    if stamp and any(paths) and stamp == generation():
        if len(_cache) >= 64:
            _cache.pop(next(iter(_cache)))
        _cache[key] = stamp, time.monotonic() + 60, paths
    return paths


def managed(config, store, event, dest):
    if config.channel_trust != "owner_private" or not dest or dest in config.root_channel_ids():
        return False
    root = store.thread_for(f"managed:{dest}")
    job = store.job_status(event)
    return (root and job and job[0] == "running" and job[3] == config.guild_id
            and job[5] == config.owner_user_id and (job[2] or job[4]) == dest
            and store.lane_for(root) == store.lane_for(event) == "cloud")


def pulse_posts(workspace, dest):
    """What the default pulse posted in this thread. This conversation did not write it, so it cannot know."""
    try:
        d = json.loads((Path(workspace) / PULSES / f"chat-{int(dest)}.json").read_text())
        rows = [f"[{p['at'][:16]}] {p['text']}" for p in d.get("posts", [])[-3:]]
    except (OSError, ValueError, KeyError, TypeError):
        return ""
    return ("Already posted to Owner in this thread by the automatic task pulse, so their message may answer it:\n"
            + "\n".join(rows)) if rows else ""


async def evidence(config, store, event, content, dest):
    try:
        said = pulse_posts(config.workspace, dest) if managed(config, store, event, dest) else ""
    except Exception as exc:
        log.info("pulse_posts_skipped type=%s", type(exc).__name__)
        said = ""
    found = await _search(config, store, event, content, dest)
    return "\n\n".join(x for x in (said, found) if x) or None


async def _search(config, store, event, content, dest):
    try:
        if (not managed(config, store, event, dest)
                or (config.state_dir / "quick-lookup.disabled").exists()
                or len(content) > 320 or q.SENSITIVE.search(content) or q.UNSAFE.search(content)
                or q.public_safe_output(content) != content.strip()
                or not re.match(r"(?i)^(who|where|what|when|which|how|find|look up|recall)\b", content)
                or re.search(r"(?i)Discord attachments|\b(approve[d]?|send|delete|publish)\b", content)):
            return
        words = set(q.terms(content))
        if not 1 <= len(words) <= 10:
            return
        async with asyncio.timeout(1.8):
            rows = await asyncio.to_thread(q.profile_groups, config.workspace, content)
            if rows is None:
                groups = await hits(config.workspace, " ".join(q.keywords(content)))
                rows = await asyncio.to_thread(q.candidates, config.workspace, words, groups)
            if rows:
                text = json.dumps([row[:2] for row in rows[:3]], ensure_ascii=False)
                if len(text) <= 1600 and q.public_safe_output(text) == text:
                    return text
    except Exception as exc:
        log.info("cloud_search_skipped type=%s", type(exc).__name__)


async def progress(token, config, store, event, dest, lease, owner, generation, text):
    try:
        key = f"progress:{event}"
        if (lease.done() or not managed(config, store, event, dest)
                or store.delivery_manifest(key) or not 25 <= len(text) <= 480
                or q.SENSITIVE.search(text) or q.UNSAFE.search(text)
                or q.public_safe_output(text) != text
                or not store.renew(event, owner, generation)):
            return
        async with asyncio.timeout(4):
            await q.send_result(token, config, key, text, dest, store)
    except Exception as exc:
        log.info("cloud_update_skipped type=%s", type(exc).__name__)

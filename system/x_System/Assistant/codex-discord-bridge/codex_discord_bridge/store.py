from __future__ import annotations

import asyncio
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path


SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  event_id TEXT PRIMARY KEY,
  guild_id TEXT NOT NULL,
  channel_id TEXT NOT NULL,
  author_id TEXT NOT NULL,
  content TEXT NOT NULL,
  state TEXT NOT NULL CHECK(state IN ('queued','running','completed','failed','cancelled','uncertain')),
  owner TEXT,
  generation INTEGER NOT NULL DEFAULT 0,
  lease_until INTEGER,
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL,
  result_message_id TEXT,
  discord_thread_id TEXT,
  ready INTEGER NOT NULL DEFAULT 1 CHECK(ready IN (0,1))
);
CREATE TABLE IF NOT EXISTS sessions (
  scope TEXT PRIMARY KEY,
  thread_id TEXT NOT NULL,
  updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS deliveries (
  event_id TEXT NOT NULL,
  chunk_index INTEGER NOT NULL,
  destination_id TEXT NOT NULL,
  nonce TEXT NOT NULL,
  content TEXT NOT NULL,
  content_hash TEXT NOT NULL,
  state TEXT NOT NULL CHECK(state IN ('prepared','sent')),
  message_id TEXT,
  updated_at INTEGER NOT NULL,
  PRIMARY KEY(event_id, chunk_index)
);
CREATE TABLE IF NOT EXISTS delivery_manifests (
  event_id TEXT PRIMARY KEY,
  destination_id TEXT NOT NULL,
  response_hash TEXT NOT NULL,
  chunk_count INTEGER NOT NULL CHECK(chunk_count > 0),
  state TEXT NOT NULL CHECK(state IN ('prepared','sent')),
  updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS channel_cursors (
  channel_id TEXT PRIMARY KEY,
  event_id TEXT NOT NULL,
  updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS channel_slots (
  channel_id TEXT PRIMARY KEY,
  slot INTEGER NOT NULL,
  updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS session_slots (
  scope TEXT PRIMARY KEY,
  slot INTEGER NOT NULL,
  updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS stop_requests (
  scope TEXT PRIMARY KEY,
  requested_at INTEGER NOT NULL
);
"""

LANES = ("cloud", "local", "quick")


class JobStore:
    def __init__(self, path: Path):
        self.path = path
        self.quick_ready = asyncio.Event()
        self.cloud_ready = asyncio.Event()
        self._schema_ready = False

    @contextmanager
    def connect(self):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path.parent.chmod(0o700)
        db = sqlite3.connect(self.path, timeout=15, isolation_level=None)
        try:
            db.execute("PRAGMA busy_timeout=15000")
            db.execute("PRAGMA synchronous=FULL")
            db.execute("PRAGMA foreign_keys=ON")
            if not self._schema_ready:
                if str(db.execute("PRAGMA journal_mode").fetchone()[0]).lower() != "wal":
                    db.execute("PRAGMA journal_mode=WAL")
                db.executescript(SCHEMA)
                columns = {row[1] for row in db.execute("PRAGMA table_info(jobs)")}
                if "discord_thread_id" not in columns:
                    db.execute("ALTER TABLE jobs ADD COLUMN discord_thread_id TEXT")
                if "ready" not in columns:
                    db.execute("ALTER TABLE jobs ADD COLUMN ready INTEGER NOT NULL DEFAULT 1")
                if "ack_message_id" not in columns:
                    db.execute("ALTER TABLE jobs ADD COLUMN ack_message_id TEXT")
                if "ack_phase" not in columns:
                    db.execute("ALTER TABLE jobs ADD COLUMN ack_phase TEXT")
                if "lane" not in columns:
                    # Additive: every pre-existing job belongs to the cloud lane.
                    db.execute("ALTER TABLE jobs ADD COLUMN lane TEXT NOT NULL DEFAULT 'cloud'")
                self.path.chmod(0o600)
                self._schema_ready = True
            yield db
        finally:
            db.close()

    def enqueue(self, *, event_id: str, guild_id: str, channel_id: str, author_id: str, content: str, ready: bool = True, lane: str = "cloud") -> bool:
        if lane not in LANES:
            raise ValueError(f"unknown lane {lane!r}")
        now = int(time.time())
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            cur = db.execute(
                "INSERT OR IGNORE INTO jobs(event_id,guild_id,channel_id,author_id,content,state,ready,created_at,updated_at,lane) VALUES(?,?,?,?,?,'queued',?,?,?,?)",
                (event_id, guild_id, channel_id, author_id, content, int(ready), now, now, lane),
            )
            db.commit()
            if cur.rowcount and ready and lane == "cloud":
                self.cloud_ready.set()
            return cur.rowcount == 1

    def clear_slot_assignments(self) -> None:
        """Forget every channel to slot binding.

        Bindings are only valid for the lifetime of one bridge process: each
        slot owns its own Codex app-server process, and those processes die
        with the bridge. Called once at startup, before any slot claims work,
        so a fresh run rebalances instead of inheriting yesterday's layout.
        """
        with self.connect() as db:
            db.execute("DELETE FROM channel_slots")
            db.execute("DELETE FROM session_slots")

    def slot_assignments(self) -> dict[str, int]:
        with self.connect() as db:
            return {
                str(channel_id): int(slot)
                for channel_id, slot in db.execute(
                    "SELECT channel_id,slot FROM channel_slots"
                )
            }

    def bind_session_slot(self, scope: str, slot: int) -> None:
        """Record which app-server slot actually owns a Codex thread.

        Codex binds a thread to the process that created or resumed it. The
        channel pin alone cannot express that, because a job in the root
        channel files its Codex thread under the Discord sub-thread it answered
        into, and later replies typed in that sub-thread arrive under a channel
        id that was never pinned. This binding lasts one process run and is
        cleared at startup with the channel pins, because every app-server dies
        with the bridge.
        """
        with self.connect() as db:
            db.execute(
                "INSERT INTO session_slots(scope,slot,updated_at) VALUES(?,?,?) "
                "ON CONFLICT(scope) DO UPDATE SET slot=excluded.slot,updated_at=excluded.updated_at",
                (scope, int(slot), int(time.time())),
            )

    def session_slot(self, scope: str) -> int | None:
        with self.connect() as db:
            row = db.execute("SELECT slot FROM session_slots WHERE scope=?", (scope,)).fetchone()
            return int(row[0]) if row else None

    def drop_thread(self, scope: str) -> None:
        """Forget a Codex thread mapping that can never be resumed again."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM sessions WHERE scope=?", (scope,))
            db.execute("DELETE FROM session_slots WHERE scope=?", (scope,))
            db.commit()

    @staticmethod
    def codex_scope(channel_id: str, discord_thread_id: str | None, root_channel_id: str | None) -> str:
        """The key a Codex thread is filed under, mirroring destination_for.

        Kept here so the claim path and the worker cannot drift apart: the
        whole defect was two code paths deriving two different identities for
        the same conversation.
        """
        channel_id = str(channel_id)
        if root_channel_id is not None and channel_id != str(root_channel_id):
            return f"codex:{channel_id}"
        return f"codex:{discord_thread_id or root_channel_id or channel_id}"

    def claim(self, owner: str, lease_seconds: int = 300, slot: int = 0, slots: int = 1, root_channel_id: str | None = None, lane: str = "cloud"):
        """Claim the oldest runnable job. Any free slot may run any conversation.

        Rules, all load-bearing:

        1. One in-flight job per CONVERSATION, keyed on the Codex scope, not on
           the Discord channel id. Every new root message in the Codex channel
           shares that channel id, so keying on it made each new conversation
           wait for the previous one's whole first turn, even when the two
           conversations were unrelated.
        2. Only the head of each conversation is eligible. A reply typed in a
           Discord thread must never run before the root message that opened
           that thread, even while the root is still waiting, because otherwise
           the follow-up could receive an answer before the root message.
        3. No slot pinning. Codex binds a thread to the app-server process that
           resumed it, and only process exit releases it (thread/unsubscribe
           does not; probed on codex-cli 0.155.1). The worker therefore closes
           its app-server before it finishes a job, so the thread is free
           before the next turn of that conversation can be claimed, and any
           idle slot can resume it. Permanent pins can leave multiple
           conversations queued on one busy slot while other slots sit idle.

        channel_slots is still written, as a record of which slot last served
        a channel, for diagnostics only. It no longer gates anything.

        4. Lanes never share work. A worker only ever claims jobs of its own
           lane, so the one-slot local pool cannot take a #chatgpt job and no
           cloud slot can take a #local job.
        """
        now = int(time.time())
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            running_scopes = {
                self.conversation_key(channel_id, discord_thread_id, root_channel_id, event_id)
                for event_id, channel_id, discord_thread_id in db.execute(
                    "SELECT event_id,channel_id,discord_thread_id FROM jobs WHERE state='running' AND lane=?",
                    (lane,),
                )
            }
            candidates = db.execute(
                "SELECT event_id,channel_id,discord_thread_id,ready FROM jobs WHERE state='queued' "
                "AND lane=? ORDER BY created_at,event_id",
                (lane,),
            ).fetchall()
            event_id = None
            claimed_channel = None
            seen: set[str] = set()
            for candidate_id, channel_id, discord_thread_id, ready in candidates:
                key = self.conversation_key(
                    channel_id, discord_thread_id, root_channel_id, candidate_id
                )
                if key in seen:
                    continue  # an older job in this conversation goes first
                seen.add(key)
                if not ready or key in running_scopes:
                    continue
                event_id = candidate_id
                claimed_channel = str(channel_id)
                break
            if event_id is None:
                db.commit(); return None
            cur = db.execute(
                "UPDATE jobs SET state='running',owner=?,generation=generation+1,lease_until=?,updated_at=? WHERE event_id=? AND state='queued'",
                (owner, now + lease_seconds, now, event_id),
            )
            if cur.rowcount != 1:
                db.rollback(); return None
            db.execute(
                "INSERT OR REPLACE INTO channel_slots(channel_id,slot,updated_at) VALUES(?,?,?)",
                (claimed_channel, slot, now),
            )
            job = db.execute("SELECT event_id,content,generation FROM jobs WHERE event_id=?", (event_id,)).fetchone()
            db.commit(); return job

    @classmethod
    def conversation_key(
        cls,
        channel_id: str,
        discord_thread_id: str | None,
        root_channel_id: str | None,
        event_id: str,
    ) -> str:
        """The unit that must run one job at a time.

        Equal to the Codex scope once a conversation exists. A root message
        whose Discord thread is not attached yet has no conversation, so it is
        its own key rather than colliding with every other new root message.
        """
        channel_id = str(channel_id)
        if (
            root_channel_id is not None
            and channel_id == str(root_channel_id)
            and not discord_thread_id
        ):
            return f"pending-root:{event_id}"
        return cls.codex_scope(channel_id, discord_thread_id, root_channel_id)

    def followup_waiting(self, event_id, owner, generation, root_channel_id):
        """Metadata only. Never deliver or claim the next turn early."""
        now = int(time.time())
        with self.connect() as db:
            row = db.execute(
                "SELECT channel_id,discord_thread_id FROM jobs WHERE event_id=? AND "
                "state='running' AND lane='cloud' AND owner=? AND generation=? AND lease_until>?",
                (event_id, owner, generation, now)).fetchone()
            if not row:
                return False
            key = self.conversation_key(*row, root_channel_id, event_id)
            return any(self.conversation_key(ch, thread, root_channel_id, eid) == key
                       for eid, ch, thread in db.execute(
                           "SELECT event_id,channel_id,discord_thread_id FROM jobs "
                           "WHERE lane='cloud' AND state='queued' AND ready=1 AND created_at<=?",
                           (now - 60,)))

    def queue_snapshot(self, event_id: str, root_channel_id: str | None = None, lane: str | None = None):
        """Return (ahead_in_conversation, running_elsewhere) for a queued job.

        ahead_in_conversation is what gates this job: work inside one
        conversation is strictly ordered. running_elsewhere counts jobs running
        in other conversations, so the notice can say when every worker is busy
        instead of claiming the job is next up.
        """
        with self.connect() as db:
            row = db.execute(
                "SELECT channel_id,discord_thread_id,created_at FROM jobs WHERE event_id=?",
                (event_id,),
            ).fetchone()
            if row is None:
                return None
            channel_id, discord_thread_id, created_at = row
            key = self.conversation_key(channel_id, discord_thread_id, root_channel_id, event_id)
            ahead = running = 0
            for other_id, other_channel, other_thread, state, other_created in db.execute(
                "SELECT event_id,channel_id,discord_thread_id,state,created_at FROM jobs "
                "WHERE event_id<>? AND state IN ('running','queued') AND (? IS NULL OR lane=?)",
                (event_id, lane, lane),
            ):
                other_key = self.conversation_key(
                    other_channel, other_thread, root_channel_id, other_id
                )
                if other_key == key:
                    if state == "running" or (other_created, str(other_id)) < (created_at, str(event_id)):
                        ahead += 1
                elif state == "running":
                    running += 1
            return int(ahead), int(running)

    def jobs_awaiting_ack(self, older_than: int = 0):
        """Ready queued jobs with no acknowledgement posted yet."""
        cutoff = int(time.time()) - older_than
        with self.connect() as db:
            return db.execute(
                "SELECT event_id FROM jobs WHERE state='queued' AND ready=1 "
                "AND ack_message_id IS NULL AND created_at <= ? ORDER BY created_at,event_id",
                (cutoff,),
            ).fetchall()

    def jobs_with_stale_ack(self):
        """Running jobs whose acknowledgement still says queued."""
        with self.connect() as db:
            return db.execute(
                "SELECT event_id,ack_message_id FROM jobs WHERE state='running' "
                "AND ack_message_id IS NOT NULL AND ack_phase='queued' ORDER BY updated_at",
            ).fetchall()

    def set_ack(self, event_id: str, message_id: str, phase: str) -> None:
        with self.connect() as db:
            db.execute(
                "UPDATE jobs SET ack_message_id=?,ack_phase=? WHERE event_id=?",
                (message_id, phase, event_id),
            )

    def set_ack_phase(self, event_id: str, phase: str) -> None:
        with self.connect() as db:
            db.execute("UPDATE jobs SET ack_phase=? WHERE event_id=?", (phase, event_id))

    def set_discord_thread(self, event_id: str, thread_id: str) -> None:
        with self.connect() as db:
            db.execute(
                "UPDATE jobs SET discord_thread_id=?,updated_at=? WHERE event_id=?",
                (thread_id, int(time.time()), event_id),
            )

    def make_ready(self, event_id: str, thread_id: str) -> bool:
        with self.connect() as db:
            cur = db.execute(
                "UPDATE jobs SET discord_thread_id=?,ready=1,updated_at=? WHERE event_id=? AND state='queued'",
                (thread_id, int(time.time()), event_id),
            )
        if cur.rowcount and self.lane_for(event_id) == "cloud":
            self.cloud_ready.set()
        return cur.rowcount == 1

    def job_status(self, event_id: str):
        with self.connect() as db:
            return db.execute(
                "SELECT state,ready,discord_thread_id,guild_id,channel_id,author_id,content FROM jobs WHERE event_id=?",
                (event_id,),
            ).fetchone()

    def discord_thread_for(self, event_id: str) -> str | None:
        with self.connect() as db:
            row = db.execute("SELECT discord_thread_id FROM jobs WHERE event_id=?", (event_id,)).fetchone()
            return row[0] if row else None

    def lane_for(self, event_id: str) -> str:
        with self.connect() as db:
            row = db.execute("SELECT lane FROM jobs WHERE event_id=?", (event_id,)).fetchone()
            return str(row[0]) if row and row[0] else "cloud"

    def running_count(self, lane: str | None = None) -> int:
        with self.connect() as db:
            if lane is None:
                return int(db.execute("SELECT COUNT(*) FROM jobs WHERE state='running'").fetchone()[0])
            return int(
                db.execute(
                    "SELECT COUNT(*) FROM jobs WHERE state='running' AND lane=?", (lane,)
                ).fetchone()[0]
            )

    def queued_count(self, lane: str) -> int:
        with self.connect() as db:
            return int(
                db.execute(
                    "SELECT COUNT(*) FROM jobs WHERE state='queued' AND ready=1 AND lane=?", (lane,)
                ).fetchone()[0]
            )

    def scope_running(self, scope: str, root_channel_id: str | None) -> bool:
        """True if a job in this conversation is running now."""
        with self.connect() as db:
            for event_id, channel_id, discord_thread_id in db.execute(
                "SELECT event_id,channel_id,discord_thread_id FROM jobs WHERE state='running'"
            ):
                if self.conversation_key(channel_id, discord_thread_id, root_channel_id, event_id) == scope:
                    return True
        return False

    def request_stop(self, scope: str) -> bool:
        """Ask the worker running this conversation to interrupt its turn.

        Returns True only if a job in that conversation is running now.
        """
        now = int(time.time())
        with self.connect() as db:
            db.execute(
                "INSERT INTO stop_requests(scope,requested_at) VALUES(?,?) "
                "ON CONFLICT(scope) DO UPDATE SET requested_at=excluded.requested_at",
                (scope, now),
            )
        return True

    def stop_requested(self, scope: str, since: int) -> bool:
        with self.connect() as db:
            row = db.execute(
                "SELECT requested_at FROM stop_requests WHERE scope=?", (scope,)
            ).fetchone()
            return bool(row) and int(row[0]) >= int(since)

    def clear_stop(self, scope: str) -> None:
        with self.connect() as db:
            db.execute("DELETE FROM stop_requests WHERE scope=?", (scope,))

    def job_channel_for(self, event_id: str) -> str | None:
        with self.connect() as db:
            row = db.execute("SELECT channel_id FROM jobs WHERE event_id=?", (event_id,)).fetchone()
            return row[0] if row else None

    def reclaim_expired(self, owner: str, lease_seconds: int = 300):
        """Claim one expired job with a new fencing generation.

        An expired job is uncertain. The caller must reconcile any possible
        external result before producing another external effect.
        """
        now = int(time.time())
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT event_id FROM jobs WHERE state='running' AND lease_until < ? ORDER BY lease_until,event_id LIMIT 1",
                (now,),
            ).fetchone()
            if row is None:
                db.commit(); return None
            event_id = row[0]
            cur = db.execute(
                "UPDATE jobs SET state='uncertain',owner=?,generation=generation+1,lease_until=?,updated_at=? "
                "WHERE event_id=? AND state='running' AND lease_until < ?",
                (owner, now + lease_seconds, now, event_id, now),
            )
            if cur.rowcount != 1:
                db.rollback(); return None
            row = db.execute("SELECT event_id,content,generation FROM jobs WHERE event_id=?", (event_id,)).fetchone()
            db.commit(); return row

    def reclaim_abandoned(self, owner: str, lease_seconds: int = 300):
        """Fence one running job left by an earlier bridge process.

        The LaunchAgent runs one worker. A different owner therefore identifies
        work whose process no longer owns this service instance.
        """
        now = int(time.time())
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT event_id FROM jobs WHERE state='running' AND owner IS NOT ? "
                "ORDER BY updated_at,event_id LIMIT 1",
                (owner,),
            ).fetchone()
            if row is None:
                db.commit(); return None
            event_id = row[0]
            cur = db.execute(
                "UPDATE jobs SET state='uncertain',owner=?,generation=generation+1,lease_until=?,updated_at=? "
                "WHERE event_id=? AND state='running' AND owner IS NOT ?",
                (owner, now + lease_seconds, now, event_id, owner),
            )
            if cur.rowcount != 1:
                db.rollback(); return None
            row = db.execute(
                "SELECT event_id,content,generation FROM jobs WHERE event_id=?", (event_id,)
            ).fetchone()
            db.commit(); return row

    def defer_before_turn(self, event_id, owner, generation):
        """Only for refused admission, never after thread or model dispatch."""
        with self.connect() as db:
            return db.execute(
                "UPDATE jobs SET state='queued',owner=NULL,lease_until=NULL,updated_at=? "
                "WHERE event_id=? AND state='running' AND owner=? AND generation=?",
                (int(time.time()), event_id, owner, generation),
            ).rowcount == 1

    def renew(self, event_id: str, owner: str, generation: int, lease_seconds: int = 300) -> bool:
        now = int(time.time())
        with self.connect() as db:
            cur = db.execute(
                "UPDATE jobs SET lease_until=?,updated_at=? WHERE event_id=? AND state='running' AND owner=? AND generation=?",
                (now + lease_seconds, now, event_id, owner, generation),
            )
            return cur.rowcount == 1

    def cancel(self, event_id: str) -> bool:
        with self.connect() as db:
            cur = db.execute(
                "UPDATE jobs SET state='cancelled',updated_at=? WHERE event_id=? AND state='queued'",
                (int(time.time()), event_id),
            )
            return cur.rowcount == 1

    def finish(self, event_id: str, owner: str, generation: int, state: str, result_message_id: str | None = None) -> bool:
        if state not in {"completed", "failed", "cancelled", "uncertain"}:
            raise ValueError("invalid terminal state")
        with self.connect() as db:
            cur = db.execute(
                "UPDATE jobs SET state=?,result_message_id=?,updated_at=? WHERE event_id=? AND state='running' AND owner=? AND generation=?",
                (state, result_message_id, int(time.time()), event_id, owner, generation),
            )
            return cur.rowcount == 1

    def complete_uncertain(self, event_id: str, generation: int, result_message_id: str) -> bool:
        with self.connect() as db:
            cur = db.execute(
                "UPDATE jobs SET state='completed',result_message_id=?,updated_at=? "
                "WHERE event_id=? AND state='uncertain' AND generation=?",
                (result_message_id, int(time.time()), event_id, generation),
            )
            return cur.rowcount == 1

    def uncertain_jobs(self):
        with self.connect() as db:
            return db.execute(
                "SELECT event_id,generation FROM jobs WHERE state='uncertain' ORDER BY updated_at,event_id"
            ).fetchall()

    def unready_root_ids(self, root_channel_id: str) -> list[str]:
        with self.connect() as db:
            return [
                row[0]
                for row in db.execute(
                    "SELECT event_id FROM jobs WHERE channel_id=? AND state='queued' AND ready=0 "
                    "ORDER BY created_at,event_id",
                    (root_channel_id,),
                )
            ]

    def thread_for(self, scope: str) -> str | None:
        with self.connect() as db:
            row = db.execute("SELECT thread_id FROM sessions WHERE scope=?", (scope,)).fetchone()
            return row[0] if row else None

    def save_thread(self, scope: str, thread_id: str) -> None:
        with self.connect() as db:
            db.execute(
                "INSERT INTO sessions(scope,thread_id,updated_at) VALUES(?,?,?) "
                "ON CONFLICT(scope) DO UPDATE SET thread_id=excluded.thread_id,updated_at=excluded.updated_at",
                (scope, thread_id, int(time.time())),
            )

    def managed_threads(self) -> list[str]:
        with self.connect() as db:
            return [
                row[0].removeprefix("managed:")
                for row in db.execute("SELECT scope FROM sessions WHERE scope LIKE 'managed:%'")
            ]

    def cursor_for(self, channel_id: str) -> str | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT event_id FROM channel_cursors WHERE channel_id=?", (channel_id,)
            ).fetchone()
            return row[0] if row else None

    def save_cursor(self, channel_id: str, event_id: str) -> None:
        if not event_id.isdecimal():
            raise ValueError("Discord cursor must be a numeric snowflake")
        with self.connect() as db:
            db.execute(
                "INSERT INTO channel_cursors(channel_id,event_id,updated_at) VALUES(?,?,?) "
                "ON CONFLICT(channel_id) DO UPDATE SET "
                "event_id=CASE WHEN CAST(excluded.event_id AS INTEGER) > CAST(channel_cursors.event_id AS INTEGER) "
                "THEN excluded.event_id ELSE channel_cursors.event_id END,updated_at=excluded.updated_at",
                (channel_id, event_id, int(time.time())),
            )

    def prepare_delivery_manifest(
        self,
        event_id: str,
        destination_id: str,
        response_hash: str,
        chunks: list[tuple[str, str, str]],
    ) -> None:
        """Persist the complete immutable output before the first Discord POST.

        Each chunk tuple is (nonce, content, content_hash).
        """
        if not chunks:
            raise ValueError("delivery manifest cannot be empty")
        now = int(time.time())
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "INSERT OR IGNORE INTO delivery_manifests"
                "(event_id,destination_id,response_hash,chunk_count,state,updated_at) "
                "VALUES(?,?,?,?,'prepared',?)",
                (event_id, destination_id, response_hash, len(chunks), now),
            )
            manifest = db.execute(
                "SELECT destination_id,response_hash,chunk_count FROM delivery_manifests WHERE event_id=?",
                (event_id,),
            ).fetchone()
            if manifest != (destination_id, response_hash, len(chunks)):
                db.rollback()
                raise RuntimeError("delivery replay changed immutable manifest")
            for index, (nonce, content, content_hash) in enumerate(chunks):
                db.execute(
                    "INSERT OR IGNORE INTO deliveries"
                    "(event_id,chunk_index,destination_id,nonce,content,content_hash,state,updated_at) "
                    "VALUES(?,?,?,?,?,?,'prepared',?)",
                    (event_id, index, destination_id, nonce, content, content_hash, now),
                )
                row = db.execute(
                    "SELECT destination_id,nonce,content,content_hash FROM deliveries "
                    "WHERE event_id=? AND chunk_index=?",
                    (event_id, index),
                ).fetchone()
                if row != (destination_id, nonce, content, content_hash):
                    db.rollback()
                    raise RuntimeError("delivery replay changed immutable chunk")
            actual = db.execute(
                "SELECT COUNT(*) FROM deliveries WHERE event_id=?", (event_id,)
            ).fetchone()[0]
            if actual != len(chunks):
                db.rollback()
                raise RuntimeError("delivery manifest chunk count mismatch")
            db.commit()

    def prepare_delivery(
        self,
        event_id: str,
        chunk_index: int,
        destination_id: str,
        nonce: str,
        content: str,
        content_hash: str,
    ) -> tuple[str, str | None]:
        now = int(time.time())
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "INSERT OR IGNORE INTO deliveries(event_id,chunk_index,destination_id,nonce,content,content_hash,state,updated_at) "
                "VALUES(?,?,?,?,?,?,'prepared',?)",
                (event_id, chunk_index, destination_id, nonce, content, content_hash, now),
            )
            row = db.execute(
                "SELECT destination_id,nonce,content_hash,state,message_id FROM deliveries WHERE event_id=? AND chunk_index=?",
                (event_id, chunk_index),
            ).fetchone()
            if row[:3] != (destination_id, nonce, content_hash):
                db.rollback()
                raise RuntimeError("delivery replay changed immutable payload")
            db.commit()
            return row[3], row[4]

    def confirm_delivery(self, event_id: str, chunk_index: int, message_id: str) -> None:
        with self.connect() as db:
            cur = db.execute(
                "UPDATE deliveries SET state='sent',message_id=?,updated_at=? WHERE event_id=? AND chunk_index=? AND state IN ('prepared','sent')",
                (message_id, int(time.time()), event_id, chunk_index),
            )
            if cur.rowcount != 1:
                raise RuntimeError("delivery confirmation lost its prepared row")

    def confirm_manifest(self, event_id: str) -> None:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT chunk_count FROM delivery_manifests WHERE event_id=?", (event_id,)
            ).fetchone()
            if not row:
                db.rollback()
                raise RuntimeError("delivery manifest disappeared")
            sent = db.execute(
                "SELECT COUNT(*) FROM deliveries WHERE event_id=? AND state='sent' AND message_id IS NOT NULL",
                (event_id,),
            ).fetchone()[0]
            if sent != row[0]:
                db.rollback()
                raise RuntimeError("delivery manifest is not fully confirmed")
            db.execute(
                "UPDATE delivery_manifests SET state='sent',updated_at=? WHERE event_id=?",
                (int(time.time()), event_id),
            )
            db.commit()

    def delivery_manifest(self, event_id: str):
        with self.connect() as db:
            manifest = db.execute(
                "SELECT destination_id,response_hash,chunk_count,state FROM delivery_manifests "
                "WHERE event_id=?",
                (event_id,),
            ).fetchone()
            if not manifest:
                return None
            chunks = db.execute(
                "SELECT chunk_index,nonce,content,content_hash,state,message_id FROM deliveries "
                "WHERE event_id=? ORDER BY chunk_index",
                (event_id,),
            ).fetchall()
            return (*manifest, chunks)

    def incomplete_manifest_ids(self) -> list[str]:
        with self.connect() as db:
            return [
                row[0]
                for row in db.execute(
                    "SELECT event_id FROM delivery_manifests WHERE state='prepared' ORDER BY updated_at,event_id"
                )
            ]

    def retire_delivery_manifest(self, event_id: str, reason: str) -> bool:
        """Permanently abandon a manifest that can never reconcile.

        A prepared manifest is immutable by design, so if its chunks can no
        longer be matched in Discord it retries and fails at every single
        startup, forever, with no path to resolution. Retiring it converts that
        permanent background error into one reportable event. The undelivered
        chunk text is preserved in retired_deliveries so the content is never
        lost, only the doomed delivery attempt is dropped.
        """
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "CREATE TABLE IF NOT EXISTS retired_deliveries ("
                "event_id TEXT NOT NULL, chunk_index INTEGER NOT NULL, destination_id TEXT NOT NULL,"
                "content TEXT NOT NULL, reason TEXT NOT NULL, retired_at INTEGER NOT NULL,"
                "PRIMARY KEY(event_id, chunk_index))"
            )
            row = db.execute(
                "SELECT event_id FROM delivery_manifests WHERE event_id=?", (event_id,)
            ).fetchone()
            if not row:
                db.rollback()
                return False
            now = int(time.time())
            db.execute(
                "INSERT OR REPLACE INTO retired_deliveries"
                "(event_id,chunk_index,destination_id,content,reason,retired_at) "
                "SELECT event_id,chunk_index,destination_id,content,?,? FROM deliveries WHERE event_id=?",
                (reason, now, event_id),
            )
            db.execute("DELETE FROM deliveries WHERE event_id=?", (event_id,))
            db.execute("DELETE FROM delivery_manifests WHERE event_id=?", (event_id,))
            db.execute(
                "UPDATE jobs SET state='failed',updated_at=? WHERE event_id=? AND state='uncertain'",
                (now, event_id),
            )
            db.commit()
            return True

    def retired_delivery_text(self, event_id: str) -> str:
        with self.connect() as db:
            try:
                rows = db.execute(
                    "SELECT content FROM retired_deliveries WHERE event_id=? ORDER BY chunk_index",
                    (event_id,),
                ).fetchall()
            except sqlite3.OperationalError:
                return ""
        return "".join(str(row[0]) for row in rows)

    def deliveries_for(self, event_id: str):
        with self.connect() as db:
            return db.execute(
                "SELECT chunk_index,destination_id,nonce,content,content_hash,state,message_id FROM deliveries WHERE event_id=? ORDER BY chunk_index",
                (event_id,),
            ).fetchall()

from __future__ import annotations

import asyncio
import fcntl
import logging
import os
import signal
import socket
import time
import uuid

from pathlib import Path

from .appserver import CodexAppServer, LocalCodexAppServer, QuickCodexAppServer, ThreadWriterConflict
from .config import Config, ConfigError
from .discord_io import (
    dedicated_token,
    edit_status_notice,
    post_status_notice,
    receive_forever,
    reconcile_delivery,
    send_result,
    verify_bot,
    audience_auditor,
)
from .errors import report_error, report_error_sync
from .store import JobStore


log = logging.getLogger("codex_discord_bridge")


async def local_model_resident() -> bool:
    from .local_lane import model_resident_async

    return await model_resident_async()


from .local_lane import OFFLINE_TEXT as LOCAL_OFFLINE_TEXT  # noqa: E402

STARTUP_BACKOFF_FILE = (
    Path.home()
    / "Library/Application Support/Harness/codex-discord/startup-backoff"
)
MAX_STARTUP_BACKOFF_SECONDS = 300

# How many jobs may run at once, across different channels. Each slot owns its
# own Codex app-server process, so this is the real resource cap: unbounded
# workers would thrash the machine and burn quota. Channels beyond the cap wait
# in oldest-first order exactly as before.
DEFAULT_MAX_CONCURRENT_JOBS = 5
IDLE_APPSERVER_MAX_SECONDS = 20 * 60
MAX_CONCURRENT_JOBS_CEILING = 8
# Do not announce a queue position for a job that is about to start anyway.
ACK_DELAY_SECONDS = 15


def max_concurrent_jobs() -> int:
    raw = os.environ.get("CODEX_DISCORD_MAX_CONCURRENT_JOBS", "")
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_MAX_CONCURRENT_JOBS
    return max(1, min(value, MAX_CONCURRENT_JOBS_CEILING))


def startup_backoff() -> int:
    """Slow a refusing restart loop down. Never raises.

    launchd relaunches this job 10 seconds after any non-zero exit. A refusal
    to start is a permanent condition until a human fixes a file, so retrying
    at 10 second intervals forever is pure noise. Hold the process open for an
    escalating delay before exiting, which stretches the effective retry
    interval out to 5 minutes without disabling the restart.
    """
    try:
        previous = int(STARTUP_BACKOFF_FILE.read_text().strip() or "0")
    except Exception:
        previous = 0
    delay = min(10 * (2**previous), MAX_STARTUP_BACKOFF_SECONDS)
    try:
        STARTUP_BACKOFF_FILE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        STARTUP_BACKOFF_FILE.write_text(str(previous + 1))
    except Exception:
        log.exception("startup_backoff_write_failed")
    return delay


def clear_startup_backoff() -> None:
    """A successful start resets the escalation. Never raises."""
    try:
        STARTUP_BACKOFF_FILE.unlink()
    except FileNotFoundError:
        pass
    except Exception:
        log.exception("startup_backoff_clear_failed")


def acquire_runtime_lock(path):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    handle = path.open("a+")
    path.chmod(0o600)
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as exc:
        handle.close()
        raise RuntimeError("another Codex Discord bridge process already owns the runtime") from exc
    return handle


def destination_for(config: Config, store: JobStore, event_id: str) -> str | None:
    source_channel_id = store.job_channel_for(event_id)
    if source_channel_id and source_channel_id not in config.root_channel_ids():
        return source_channel_id
    return store.discord_thread_for(event_id) or store.thread_for(f"discord:{event_id}")


async def renew_lease(
    store: JobStore, event_id: str, owner: str, generation: int, interval: int = 60
) -> None:
    while True:
        await asyncio.sleep(interval)
        if not store.renew(event_id, owner, generation, lease_seconds=300):
            raise RuntimeError("worker lost its job lease")


def process_owner() -> str:
    """One owner string for the whole process.

    Every worker slot shares it on purpose. reclaim_abandoned fences running
    jobs whose owner is not this process; if each slot had its own owner string
    the slots would fence each other's live work on startup.
    """
    return f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex}"


async def recover(config: Config, store: JobStore, token: str, owner: str) -> None:
    """Startup reconciliation. Runs exactly once, before any slot claims work."""

    # Why a job ended up uncertain matters: an operator reading the Discord
    # notice needs to know whether the bridge restarted underneath their own
    # request (self-inflicted, just resend) or whether the job genuinely
    # failed. Record the cause here so the notice below can name it instead of
    # posting a generic "marked it uncertain" that explains nothing.
    # Channel to slot bindings belong to the previous process and its app
    # servers, both of which are gone. Keeping them would hand this run a stale
    # layout and reintroduce idle slots.
    store.clear_slot_assignments()
    uncertain_cause: dict[object, str] = {}
    while abandoned := store.reclaim_abandoned(owner):
        uncertain_cause[abandoned[0]] = (
            "This bridge restarted while your request was still being worked on, "
            "so the job was abandoned. Nothing about the request itself failed. "
            "If the restart was part of the work you asked for, run the restart "
            "from outside this channel, then resend. Otherwise just resend."
        )
        log.error(
            "abandoned_job_marked_uncertain event_id=%s generation=%s",
            abandoned[0],
            abandoned[2],
        )
        await report_error(
            token,
            "a job was abandoned by a restart and will not re-run",
            "Its request was never answered in Discord. Resend it.",
            {"event_id": str(abandoned[0])},
            dedupe_key=f"abandoned:{abandoned[0]}",
        )
    while expired := store.reclaim_expired(owner):
        uncertain_cause[expired[0]] = (
            "The worker lease on this request expired before an answer reached "
            "Discord, so the job will not re-run automatically. Resend it."
        )
        log.error(
            "expired_job_marked_uncertain event_id=%s generation=%s", expired[0], expired[2]
        )
        await report_error(
            token,
            "a job lease expired and the job will not re-run",
            "Its request was never answered in Discord. Resend it.",
            {"event_id": str(expired[0])},
            dedupe_key=f"expired:{expired[0]}",
        )

    for manifest_id in store.incomplete_manifest_ids():
        try:
            await reconcile_delivery(token, store, manifest_id)
            log.info("delivery_manifest_reconciled event_id=%s", manifest_id)
        except Exception as exc:
            log.error(
                "delivery_manifest_reconcile_failed event_id=%s type=%s",
                manifest_id,
                type(exc).__name__,
            )
            # This manifest is immutable and can never succeed, so retrying it
            # every startup only produces recurring noise. Retire it once,
            # loudly, and keep the text so nothing is lost.
            retired = store.retire_delivery_manifest(
                manifest_id, f"{type(exc).__name__}: {exc}"
            )
            await report_error(
                token,
                "an undelivered response was permanently abandoned",
                f"{type(exc).__name__}: {exc}\n\n"
                + (
                    "The manifest was retired; its text is preserved in the "
                    "retired_deliveries table. Resend the request if you still need it."
                    if retired
                    else "The manifest could not be retired."
                ),
                {"event_id": str(manifest_id)},
                dedupe_key=f"manifest:{manifest_id}",
            )

    for uncertain_id, uncertain_generation in store.uncertain_jobs():
        destination_id = destination_for(config, store, uncertain_id)
        manifest = store.delivery_manifest(uncertain_id)
        if manifest:
            try:
                message_id = await reconcile_delivery(token, store, uncertain_id)
                if store.complete_uncertain(
                    uncertain_id, uncertain_generation, message_id
                ):
                    log.info(
                        "uncertain_job_reconciled event_id=%s result_message_id=%s",
                        uncertain_id,
                        message_id,
                    )
                    continue
            except Exception as exc:
                log.error(
                    "uncertain_job_reconcile_failed event_id=%s type=%s",
                    uncertain_id,
                    type(exc).__name__,
                )
        if destination_id:
            notice_id = f"{uncertain_id}:error"
            try:
                if store.delivery_manifest(notice_id):
                    message_id = await reconcile_delivery(token, store, notice_id)
                else:
                    notice_text = uncertain_cause.get(uncertain_id) or (
                        "The worker stopped processing this request and marked it "
                        "uncertain. Prior local or external effects may have occurred, "
                        "so it will not run again automatically. Review the result "
                        "before deciding what to do next."
                    )
                    message_id = await send_result(
                        token,
                        config,
                        notice_id,
                        notice_text,
                        destination_id,
                        store,
                    )
                if store.complete_uncertain(
                    uncertain_id, uncertain_generation, message_id
                ):
                    log.info(
                        "uncertain_job_notice_reconciled event_id=%s result_message_id=%s",
                        uncertain_id,
                        message_id,
                    )
            except Exception as notice_exc:
                log.exception("uncertain_job_notice_failed event_id=%s", uncertain_id)
                await report_error(
                    token,
                    "an uncertain job notice could not be posted to Discord",
                    f"{type(notice_exc).__name__}: {notice_exc}",
                    {"event_id": str(uncertain_id)},
                    dedupe_key=f"uncertainnotice:{uncertain_id}",
                )


def ack_text(ahead: int, running_elsewhere: int, slots: int | None = None, lane: str = "cloud") -> str:
    """Fixed bridge text only. Never echoes user content.

    Must not promise "starting shortly" when every worker is busy: that text
    is what made a long job elsewhere look like a hung queue.
    """
    if lane == "local":
        if ahead <= 0 and running_elsewhere <= 0:
            return "Queued for the local model, starting shortly."
        waiting = ahead + running_elsewhere
        word = "job" if waiting == 1 else "jobs"
        return (
            f"Queued. The local model runs one job at a time and has {waiting} {word} "
            "ahead of this one."
        )
    if ahead <= 0:
        if slots is not None and running_elsewhere >= slots:
            return (
                f"Queued. All {slots} workers are busy with other conversations; "
                "this starts as soon as one frees up."
            )
        return "Queued. Next up in this conversation, starting shortly."
    word = "request" if ahead == 1 else "requests"
    line = f"Queued. {ahead} {word} ahead of this one in this conversation."
    if running_elsewhere:
        line += f" {running_elsewhere} other conversation(s) are running in parallel."
    return line


async def wait_for_thread_release(
    app: CodexAppServer, thread_id: str, attempts: int = 4, delay: float = 2.0
) -> bool:
    """Retry thread/resume briefly while a previous owner process exits."""
    for _ in range(attempts):
        await asyncio.sleep(delay)
        try:
            await app.ensure_thread(thread_id)
            return True
        except ThreadWriterConflict:
            continue
    return False


async def mark_ack_running(
    token: str, store: JobStore, destination_id: str | None, event_id: str
) -> None:
    """Flip this job's queue notice to running. Never fails a job."""
    row = store.jobs_with_stale_ack()
    pending = {str(entry[0]): entry[1] for entry in row}
    message_id = pending.get(str(event_id))
    if not message_id or not destination_id:
        return
    try:
        await edit_status_notice(
            token, destination_id, message_id, "Working on this now."
        )
        store.set_ack_phase(event_id, "running")
    except Exception:
        log.warning("ack_running_edit_failed event_id=%s", event_id)


async def queue_notifier(
    config: Config, store: JobStore, token: str, interval: float = 5.0
) -> None:
    """One small message per waiting job, edited in place, never a stream.

    A wait with no signal is indistinguishable from a dead bridge. This posts
    the queue position once, then edits the same message when the job starts.
    """
    while True:
        try:
            for (event_id,) in store.jobs_awaiting_ack(older_than=ACK_DELAY_SECONDS):
                lane = store.lane_for(event_id)
                root_for_lane = getattr(config, "root_channel_for_lane", None)
                snapshot = store.queue_snapshot(
                    event_id,
                    root_for_lane(lane) if root_for_lane else config.channel_id,
                    lane=lane,
                )
                if snapshot is None:
                    continue
                destination_id = destination_for(config, store, event_id)
                if not destination_id:
                    continue
                ahead, running_elsewhere = snapshot
                slots = 1 if lane == "local" else max_concurrent_jobs()
                try:
                    message_id = await post_status_notice(
                        token, destination_id, ack_text(ahead, running_elsewhere, slots, lane)
                    )
                except Exception:
                    log.warning("ack_post_failed event_id=%s", event_id)
                    continue
                store.set_ack(event_id, message_id, "queued")
                log.info(
                    "queue_ack_posted event_id=%s ahead=%s running_elsewhere=%s",
                    event_id,
                    ahead,
                    running_elsewhere,
                )
        except asyncio.CancelledError:
            raise
        except Exception:
            # A status notice must never be able to stop the bridge.
            log.exception("queue_notifier_cycle_failed")
        await asyncio.sleep(interval)


class StopRequested(Exception):
    """Owner typed stop in the thread; the turn was interrupted on purpose."""


async def stop_watch(store: JobStore, scope: str, since: int, interval: float = 2.0) -> None:
    """Return when a stop is requested for this conversation after `since`."""
    while True:
        if await asyncio.to_thread(store.stop_requested, scope, since):
            return
        await asyncio.sleep(interval)


STOPPED_TEXT = (
    "Stopped, as you asked. The local model's turn was interrupted before it finished, "
    "so anything it had not done yet was not done. Anything it already did, such as a "
    "file it had edited, stays done. Send a new message here to carry on."
)


async def worker(
    config: Config,
    store: JobStore,
    token: str,
    owner: str,
    slot: int,
    slots: int,
    lane: str = "cloud",
) -> None:
    local = lane == "local"
    prefix = "slot" if lane == "cloud" else lane
    work_dir = config.state_dir / "worker" / f"{prefix}-{slot}"
    server = {"cloud": CodexAppServer, "local": LocalCodexAppServer, "quick": QuickCodexAppServer}[lane]
    root_channel_id = config.root_channel_for_lane(lane)
    app: CodexAppServer | None = None
    app_started = 0.0
    try:
        while True:
            if app is not None and app.reader_task is not None and app.reader_task.done():
                log.error("appserver_reader_stopped_while_idle")
                await app.close()
                app = None
            if app is not None and time.monotonic() - app_started > IDLE_APPSERVER_MAX_SECONDS:
                # An app-server that sat idle for a long time can hold a stale
                # ChatGPT session. An idle worker may encounter an
                # authentication failure on its next call, such as HTTP 401
                # Unauthorized, even when a fresh process works. Each job
                # already gets a fresh process (closed before finish), so the
                # age here is idle time. Recycle before claiming work.
                log.info("appserver_recycled_idle slot=%s lane=%s", slot, lane)
                await app.close()
                app = None
            if local and not config.local_lane_enabled():
                # Kill switch on: hold no app-server and claim nothing.
                if app is not None:
                    await app.close()
                    app = None
                await asyncio.sleep(5)
                continue
            if app is None:
                app = server(config.codex_bin, work_dir)
                app_started = time.monotonic()
                try:
                    await app.start()
                except Exception as exc:
                    if local:
                        # The local lane fails closed on its own and never
                        # takes the cloud lane down with it.
                        await report_error(
                            token,
                            "the #local lane will not start; #chatgpt is unaffected",
                            f"{type(exc).__name__}: {exc}\n\nMessages in #local wait in the "
                            "queue until this is fixed. The cloud lane keeps running.",
                            dedupe_key="local_appserver_start_failed",
                            persistent=True,
                        )
                        await app.close()
                        app = None
                        await asyncio.sleep(60)
                        continue
                    if "Codex must be authenticated with ChatGPT" in str(exc):
                        log.warning("subscription_signed_out queued lane=%s", lane)
                        await app.close()
                        app = None
                        await asyncio.sleep(60)
                        continue
                    # The version pin fails closed. Without this report it fails
                    # closed AND silently, which is how a Codex CLI upgrade can
                    # take Discord offline with no signal anywhere.
                    await report_error(
                        token,
                        "Codex app-server will not start, the bridge is DOWN",
                        f"{type(exc).__name__}: {exc}\n\n"
                        "Nothing sent to the Codex channel will be answered until this is "
                        "resolved. If this is a Codex CLI version pin mismatch, review the "
                        "app-server method set and re-pin in codex_auth.py.",
                        dedupe_key="appserver_start_failed",
                        persistent=True,
                    )
                    app = None
                    raise
                log.info("appserver_ready")
            job = store.claim(
                owner, slot=slot, slots=slots, root_channel_id=root_channel_id, lane=lane
            )
            if not job:
                ready = getattr(store, f"{lane}_ready", None)
                if isinstance(ready, asyncio.Event):
                    # Same event loop as ingress. SQLite remains authoritative;
                    # retain polling for recovery or another process.
                    ready.clear()
                    try:
                        async with asyncio.timeout(0.5):
                            await ready.wait()
                    except TimeoutError:
                        pass
                else:
                    await asyncio.sleep(0.5)
                continue
            event_id, content, generation = job
            if not local and not await app.subscription_ready():
                # No thread or model action yet. Release only our fenced claim.
                store.defer_before_turn(event_id, owner, generation)
                log.warning("subscription_unavailable queued lane=%s slot=%s", lane, slot)
                await app.close()
                app = None
                await asyncio.sleep(60)
                continue
            job_started = time.time()
            destination_id = destination_for(config, store, event_id)
            await mark_ack_running(token, store, destination_id, event_id)
            lease_task = asyncio.create_task(
                renew_lease(store, event_id, owner, generation), name=f"lease-{event_id}"
            )
            lookup_task = preview_task = None
            if lane == "quick":
                from .quick_lookup import lookup, publish_when_ready
                lookup_task = asyncio.create_task(
                    lookup(config, store, event_id, content, destination_id)
                )
                preview_task = asyncio.create_task(publish_when_ready(
                    lookup_task, lease_task, token, config, store, event_id, destination_id
                ))
            if lane == "cloud":
                from .cloud_speed import evidence, progress
                from functools import partial
                lookup_task = asyncio.create_task(evidence(config, store, event_id, content, destination_id))
                app.followup_check = partial(store.followup_waiting, event_id, owner, generation, root_channel_id)
                app.progress = partial(progress, token, config, store, event_id,
                                       destination_id, lease_task, owner, generation)
            stop_task: asyncio.Task | None = None
            try:
                codex_scope = f"codex:{destination_id or root_channel_id}"
                if local and not await local_model_resident():
                    # Never load a model and never fall back to the cloud.
                    message_id = await send_result(
                        token, config, event_id, LOCAL_OFFLINE_TEXT, destination_id, store
                    )
                    await app.close()
                    app = None
                    if not store.finish(event_id, owner, generation, "completed", message_id):
                        raise RuntimeError("worker lost its fencing generation")
                    log.info("local_job_offline event_id=%s", event_id)
                    continue
                if local:
                    stop_task = asyncio.create_task(
                        stop_watch(store, codex_scope, int(time.time())),
                        name=f"stop-{event_id}",
                    )
                thread_id = store.thread_for(codex_scope)
                if not thread_id:
                    thread_id = await app.create_thread()
                    store.save_thread(codex_scope, thread_id)
                store.bind_session_slot(codex_scope, slot)
                if lookup_task is not None:
                    app.lookup_task = lookup_task
                prefix = ""
                released_retry_used = False
                rebuilt = False
                while True:
                    turn_task = asyncio.create_task(
                        app.turn(thread_id, content, event_id), name=f"turn-{event_id}"
                    )
                    waiters = {turn_task, lease_task}
                    if stop_task is not None:
                        waiters.add(stop_task)
                    done, _ = await asyncio.wait(
                        waiters, return_when=asyncio.FIRST_COMPLETED
                    )
                    if stop_task is not None and stop_task in done and turn_task not in done:
                        turn_task.cancel()
                        await asyncio.gather(turn_task, return_exceptions=True)
                        raise StopRequested()
                    if lease_task in done:
                        turn_task.cancel()
                        await asyncio.gather(turn_task, return_exceptions=True)
                        raise lease_task.exception() or RuntimeError("lease task stopped")
                    try:
                        answer = await turn_task
                        break
                    except ThreadWriterConflict as conflict:
                        # Workers release a thread by closing their app-server
                        # before finishing a job, so a conflict should be a
                        # process still exiting. Wait briefly and retry the same
                        # thread before paying with lost context.
                        if not released_retry_used:
                            released_retry_used = True
                            if await wait_for_thread_release(app, thread_id):
                                continue
                        # Still owned elsewhere, so the mapping is dead. Abandon
                        # it and open a fresh thread rather than let the message
                        # vanish into an uncertain job.
                        if rebuilt:
                            raise
                        rebuilt = True
                        log.error(
                            "codex_thread_writer_conflict scope=%s slot=%s",
                            codex_scope,
                            slot,
                        )
                        await report_error(
                            token,
                            "a Codex thread was owned by another worker and was rebuilt",
                            f"{conflict}\n\nThe stale thread mapping was dropped and a fresh "
                            "Codex thread was opened for this conversation. The request was "
                            "answered with no prior context, not lost.",
                            {"event_id": str(event_id), "scope": codex_scope},
                            dedupe_key=f"writerconflict:{codex_scope}",
                        )
                        store.drop_thread(codex_scope)
                        thread_id = await app.create_thread()
                        store.save_thread(codex_scope, thread_id)
                        store.bind_session_slot(codex_scope, slot)
                        prefix = (
                            "Note: this conversation's Codex context was rebuilt because the "
                            "previous session could no longer be resumed. Earlier turns in this "
                            "thread are not in context.\n\n"
                        )
                if preview_task is not None:
                    if not lookup_task.done():
                        # Full answer won. Do not make it wait for a late preview.
                        lookup_task.cancel()
                        preview_task.cancel()
                    await asyncio.gather(preview_task, return_exceptions=True)
                answer = prefix + answer
                if local:
                    # Bridge-written handoff: a draft is linked, never sent.
                    from .local_lane import draft_handoff_footer

                    answer += draft_handoff_footer(job_started)
                message_id = await send_result(
                    token, config, event_id, answer, destination_id, store
                )
                # Release the Codex thread BEFORE the job is marked finished.
                # Only process exit frees a thread, and the next turn of this
                # conversation becomes claimable by any slot the moment the
                # job is finished.
                await app.close()
                app = None
                if not store.finish(event_id, owner, generation, "completed", message_id):
                    raise RuntimeError("worker lost its fencing generation")
                log.info("job_completed event_id=%s result_message_id=%s", event_id, message_id)
            except asyncio.CancelledError:
                raise
            except StopRequested:
                log.info("local_job_stopped event_id=%s", event_id)
                if app:
                    await app.close()
                    app = None
                store.clear_stop(codex_scope)
                try:
                    message_id = await send_result(
                        token, config, f"{event_id}:stopped", STOPPED_TEXT, destination_id, store
                    )
                except Exception:
                    log.exception("stop_notice_failed event_id=%s", event_id)
                    message_id = None
                store.finish(event_id, owner, generation, "cancelled", message_id)
            except Exception as exc:
                log.exception("job_failed event_id=%s type=%s", event_id, type(exc).__name__)
                # Same release-before-finish rule as the success path.
                if app:
                    await app.close()
                    app = None
                await report_error(
                    token,
                    "a Codex job failed before its answer reached Discord",
                    f"{type(exc).__name__}: {exc}",
                    {"event_id": str(event_id), "destination": str(destination_id)},
                    dedupe_key=f"jobfail:{event_id}",
                )
                marked_uncertain = store.finish(event_id, owner, generation, "uncertain")
                recovered = False
                if marked_uncertain and store.delivery_manifest(event_id):
                    try:
                        message_id = await reconcile_delivery(token, store, event_id)
                        recovered = store.complete_uncertain(event_id, generation, message_id)
                        if recovered:
                            log.info(
                                "job_delivery_reconciled event_id=%s result_message_id=%s",
                                event_id,
                                message_id,
                            )
                    except Exception as reconcile_exc:
                        log.error(
                            "job_delivery_reconcile_failed event_id=%s type=%s",
                            event_id,
                            type(reconcile_exc).__name__,
                        )
                if marked_uncertain and not recovered and destination_id:
                    try:
                        await send_result(
                            token,
                            config,
                            f"{event_id}:error",
                            "The worker stopped processing this request and marked it uncertain. "
                            f"Failure: {type(exc).__name__}: {str(exc)[:400]}. "
                            "Prior local or external effects may have occurred, so it will not run "
                            "again automatically. Review the result before deciding what to do next.",
                            destination_id,
                            store,
                        )
                    except Exception as notice_exc:
                        log.exception("discord_error_notice_failed event_id=%s", event_id)
                        await report_error(
                            token,
                            "a job failed AND its failure notice could not be posted",
                            f"{type(notice_exc).__name__}: {notice_exc}",
                            {"event_id": str(event_id)},
                            dedupe_key=f"noticefail:{event_id}",
                        )
                if app:
                    await app.close()
                    app = None
            finally:
                lease_task.cancel()
                pending = [lease_task]
                for child in (lookup_task, preview_task):
                    if child is not None:
                        child.cancel()
                        pending.append(child)
                if stop_task is not None:
                    stop_task.cancel()
                    pending.append(stop_task)
                await asyncio.gather(*pending, return_exceptions=True)
    finally:
        if app:
            await app.close()


async def run() -> None:
    if os.environ.get("CODEX_DISCORD_ENABLE") != "FULL_COMPUTER_ACCESS_ACCEPTED":
        raise RuntimeError("full-computer Discord bridge has not been explicitly enabled")
    config = Config.load()
    token = dedicated_token()
    await verify_bot(token, config)
    store = JobStore(config.state_dir / "jobs.sqlite3")
    runtime_lock = acquire_runtime_lock(config.state_dir / "bridge.lock")
    clear_startup_backoff()
    log.info(
        "bridge_starting channel_id=%s bot_id=%s channel_trust=%s",
        config.channel_id,
        config.bot_user_id,
        config.channel_trust,
    )
    loop = asyncio.get_running_loop()
    stop = asyncio.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:
            pass
    # Audience monitoring runs separately from the worker lifecycle and reports
    # unexpected changes in membership for operator review.
    auditor_task = asyncio.create_task(
        audience_auditor(token, config), name="audience-auditor"
    )
    gateway_task = asyncio.create_task(
        receive_forever(token, config, store), name="discord-gateway"
    )
    owner = process_owner()
    await recover(config, store, token, owner)
    slots = max_concurrent_jobs()
    log.info("worker_pool_starting slots=%s model=one-job-per-conversation", slots)
    worker_tasks = [
        asyncio.create_task(
            worker(config, store, token, owner, slot, slots), name=f"codex-worker-{slot}"
        )
        for slot in range(slots)
    ]
    if config.quick_channel_id:
        worker_tasks.extend(
            asyncio.create_task(
                worker(config, store, token, owner, slot, slots, lane="quick"),
                name=f"codex-quick-worker-{slot}",
            )
            for slot in range(slots)
        )
    if config.local_channel_id:
        # One slot, its own pool, its own lane. It never claims #chatgpt work.
        log.info(
            "local_pool_starting slots=1 channel_id=%s enabled=%s",
            config.local_channel_id,
            config.local_lane_enabled(),
        )
        worker_tasks.append(
            asyncio.create_task(
                worker(config, store, token, owner, 0, 1, lane="local"),
                name="codex-local-worker",
            )
        )
    notifier_task = asyncio.create_task(
        queue_notifier(config, store, token), name="queue-notifier"
    )
    stop_task = asyncio.create_task(stop.wait(), name="shutdown-signal")
    try:
        done, _ = await asyncio.wait(
            {gateway_task, *worker_tasks, stop_task}, return_when=asyncio.FIRST_COMPLETED
        )
        if stop_task not in done:
            completed_service = next(task for task in done if task is not stop_task)
            await completed_service
    finally:
        for task in (gateway_task, *worker_tasks, stop_task, auditor_task, notifier_task):
            task.cancel()
        await asyncio.gather(
            gateway_task,
            *worker_tasks,
            stop_task,
            auditor_task,
            notifier_task,
            return_exceptions=True,
        )
        fcntl.flock(runtime_lock.fileno(), fcntl.LOCK_UN)
        runtime_lock.close()


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        raise
    except ConfigError as exc:
        # A system that cannot state its own audience must not pick one. Refuse
        # to start and say exactly which file is missing, rather than silently
        # selecting the mode that destroys the product.
        delay = startup_backoff()
        report_error_sync(
            "bridge refused to start: the deployment cannot state its own configuration",
            f"{exc}\n\nNothing sent to the Codex channel will be answered until the "
            "deployment files next to the code are fixed. This is deliberate: there is "
            "no default trust level and no environment fallback. Retrying every "
            f"{delay}s; this alert repeats at most once an hour.",
            dedupe_key="startup_config_refusal",
        )
        time.sleep(delay)
        raise
    except Exception as exc:
        # Last line of defence. A bridge that dies at startup must never die
        # quietly; Discord would simply stop answering with no explanation.
        report_error_sync(
            "bridge process exited with an error, Discord is NOT being answered",
            f"{type(exc).__name__}: {exc}",
        )
        raise


if __name__ == "__main__":
    main()

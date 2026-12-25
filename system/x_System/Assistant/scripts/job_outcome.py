#!/usr/bin/env python3
"""Durable, host-local completion facts. No worker execution or send retries.

SQLite is authoritative. JSON views are replaceable compatibility projections.
Network verification runs outside transactions. A CAS prevents late verification
from changing a newer attempt. Shadow observations never stamp success files.
"""
from __future__ import annotations
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs
import argparse
import contextlib
import datetime as dt
import hashlib
import fcntl
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import signal
import socket
import sqlite3
import subprocess
import sys
import time
import uuid
from zoneinfo import ZoneInfo
import job_recovery as recovery
import evidence_result as evidence

SCRIPTS = Path(__file__).resolve().parent
VAULT = SCRIPTS.parents[2]
REGISTRY = SCRIPTS / 'job-contracts.json'
STATE_DIR = Path.home() / '.local/state/harness'
VERSION = 1
RECOVERY_SCHEMA = 2
COMPLETE = {'complete', 'complete_with_warnings'}
TERMINAL = COMPLETE | {'verified_noop'}
BRIEF_CHECKER = SCRIPTS.parents[1] / 'Skills/triage/reference/validate_daily_brief.py'


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def digest(value):
    return hashlib.sha256(value if isinstance(value, bytes) else value.encode()).hexdigest()


def discord_content_matches(content, expected_sha256):
    """Accept Discord's observed trimming of boundary spaces and line breaks."""
    if not isinstance(content, str):
        return False
    prefixes = tuple(line + ' ' * count for line in ('', '\n', '\r\n') for count in range(9))
    suffixes = ('', '\n', '\r\n')
    return any(digest(prefix + content + suffix) == expected_sha256
               for prefix in prefixes for suffix in suffixes)


def components_digest(value):
    def normalize(item):
        if isinstance(item, list):
            return [normalize(x) for x in item]
        if isinstance(item, dict):
            return {k: normalize(v) for k, v in item.items() if k != 'id'}
        return item
    return digest(json.dumps(normalize(value or []), sort_keys=True))


def safe(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,180}', value):
        raise ValueError('invalid_identifier')
    return value


def contracts(path=REGISTRY):
    data = json.loads(Path(path).read_text())
    if data['schema_version'] != VERSION:
        raise ValueError('contract_version_unsupported')
    for job, cfg in data['jobs'].items():
        safe(job)
        recovery_policy(cfg)
        source_requirements(cfg)
        if (cfg['mode'] not in ('shadow', 'enforced') or cfg['cadence_hours'] <= 0 or
                cfg['adapter'] not in ('unverified', 'morning_pulse', 'task_helper', 'status_output') or
                not isinstance(cfg['allowed_exits'], list) or
                any(type(code) is not int or code not in (0, 3) for code in cfg['allowed_exits'])):
            raise ValueError('invalid_contract')
        outputs = [d['output'] for d in cfg['deliveries']]
        # v1 receipts support one destination per named output. Require separate
        # output names for future adapters; duplicate keys must never hide a failure.
        if len(outputs) != len(set(outputs)) or not set(outputs) <= set(cfg['outputs']):
            raise ValueError('ambiguous_delivery_contract')
    return data['jobs']


def contract(job, path=REGISTRY):
    safe(job)
    return contracts(path).get(job, dict(mode='shadow', owner='unverified', cadence_hours=24,
        occurrence='attempt', allowed_exits=[0], adapter='unverified', outputs=[], deliveries=[],
        approval='not_required', allow_noop=False, inventory='unregistered'))


def recovery_policy(cfg):
    policy = dict(read_max_attempts=3, read_budget_seconds=60, read_retries=False,
                  rerun_incomplete=False, rerun_max_attempts=2)
    policy.update(cfg.get('recovery', {}))
    if (type(policy['read_max_attempts']) is not int or not 1 <= policy['read_max_attempts'] <= 3 or
            type(policy['read_budget_seconds']) not in (float, int) or not 0 < policy['read_budget_seconds'] <= 60 or
            type(policy['read_retries']) is not bool or type(policy['rerun_incomplete']) is not bool or
            type(policy['rerun_max_attempts']) is not int or not 1 <= policy['rerun_max_attempts'] <= 3):
        raise ValueError('invalid_recovery_policy')
    return policy


# Failure causes that a fresh worker cannot fix by running again. Everything else
# (a worker that exited early with a half-written artifact, a timeout, an unknown
# non-zero exit) is a candidate for one bounded rerun when the contract opts in.
RERUN_BLOCKING_CAUSES = ('auth_unavailable', 'permission_denied', 'state_unavailable')


def source_requirements(cfg):
    requirements = cfg.get('source_evidence', {})
    if not isinstance(requirements, dict):
        raise ValueError('invalid_source_contract')
    for key, spec in requirements.items():
        safe(key)
        if (not isinstance(spec, dict) or type(spec.get('required')) is not bool or
                not isinstance(spec.get('scope'), dict) or not spec['scope'] or
                type(spec.get('max_age_seconds')) not in (int, float) or
                not 0 < spec['max_age_seconds'] <= 86400):
            raise ValueError('invalid_source_requirement')
        safe(spec['source']); safe(spec['account'])
        if spec.get('not_required_if_absent') and spec['not_required_if_absent'] not in requirements:
            raise ValueError('invalid_source_dependency')
    return requirements


def legacy_quota_status(path, backend):
    """Compatibility admission hint, never a claim of verified quota availability."""
    if backend not in ('codex', 'claude', 'cursor', 'agy'):
        return dict(status='unknown', reason='backend_unrecognized')
    if backend == 'codex':
        # Never run on paid Codex credits; paid credits must not be used automatically.
        try:
            import sys as _sys
            _sys.path.insert(0, str(Path(__file__).resolve().parent))
            import codex_allowance
            blocked, snap = codex_allowance.is_blocked(job=os.environ.get('JOB_NAME'), alert=True)
        except Exception:
            blocked, snap = False, {}
        if blocked:
            return dict(status='deferred', reason='codex_allowance_used_credits_blocked',
                        next_eligible_at=snap.get('blocked_until'))
    try:
        entry = json.loads(Path(path).read_text()).get(backend)
        if entry is None:
            return dict(status='eligible', reason='quota_not_observed', verified=False)
        if not isinstance(entry, dict) or type(entry.get('rate_limited')) is not bool:
            raise ValueError('invalid_quota')
        if entry['rate_limited']:
            until = dt.datetime.fromisoformat(entry['rate_limit_until'].replace('Z', '+00:00'))
            if until.tzinfo is None:
                raise ValueError('quota_time_unzoned')
            if until > dt.datetime.now(dt.timezone.utc):
                return dict(status='deferred', reason='legacy_quota_hint', next_eligible_at=until.isoformat())
        return dict(status='eligible', reason='legacy_hint_not_blocking', verified=False)
    except FileNotFoundError:
        return dict(status='eligible', reason='quota_not_observed', verified=False)
    except (ValueError, KeyError, TypeError, AttributeError, OSError):
        return dict(status='unknown', reason='legacy_quota_unavailable')


def update_legacy_quota(path, backend, failure=None):
    """Retain legacy schema until the separate bridge writer is migrated.

    A missing reset uses the existing compatibility delay, explicitly unverified.
    This JSON file is not the authority for operation recovery or safe replay.
    """
    if backend not in ('codex', 'claude', 'cursor', 'agy'):
        raise ValueError('invalid_backend')
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    guard = os.open(str(path) + '.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        deadline = time.monotonic() + 2
        while True:
            try:
                fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise ValueError('quota_lock_unavailable')
                time.sleep(.02)
        try:
            if path.is_symlink():
                raise ValueError('quota_path_unsafe')
            values = json.loads(path.read_text())
            if not isinstance(values, dict):
                raise ValueError('invalid_quota')
        except FileNotFoundError:
            values = {a: dict(rate_limited=False, rate_limit_until=None, consecutive_extensions=0) for a in ('codex', 'claude', 'cursor', 'agy')}
        old = values.get(backend, {})
        if not isinstance(old, dict):
            raise ValueError('invalid_quota')
        if failure:
            if failure['cause'] not in ('quota_exhausted', 'throttled'):
                return
            reset = failure.get('reset_at')
            delay = failure.get('retry_after_seconds')
            verified = bool(reset is not None or delay is not None)
            if type(reset) in (float, int):
                if not math.isfinite(reset) or reset < 0:
                    raise ValueError('invalid_reset_time')
                reset = dt.datetime.fromtimestamp(reset, dt.timezone.utc).isoformat()
            if reset is None:
                reset = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=delay if delay is not None else 86400)).isoformat()
            old.update(rate_limited=True, rate_limit_until=reset,
                consecutive_extensions=int(old.get('consecutive_extensions', 0)) + 1,
                reset_verified=verified, reason='provider_reset' if verified else 'legacy_24h_hint_reset_unknown')
        else:
            old.update(rate_limited=False, rate_limit_until=None, consecutive_extensions=0,
                       reset_verified=False, reason='backend_execution_succeeded')
        values[backend] = old
        tmp = path.with_name('.' + path.name + '.' + uuid.uuid4().hex)
        try:
            with open(tmp, 'x', opener=lambda p, f: os.open(p, f, 0o600)) as handle:
                json.dump(values, handle)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)
    finally:
        os.close(guard)


def occurrence(job, cfg, date=None, mode='normal', instant=None):
    instant = instant or dt.datetime.now(dt.timezone.utc)
    local = instant.astimezone(ZoneInfo(_owner_settings.time_zone()))
    day = dt.date.fromisoformat(date) if date else local.date()
    if mode not in ('normal', 'catch-up'):
        raise ValueError('invalid_mode')
    if mode == 'normal' and day != local.date():
        raise ValueError('historical_date_requires_catch_up')
    if mode == 'catch-up' and (day >= local.date() or job != 'morning-pulse'):
        raise ValueError('catch_up_requires_historical_pulse')
    kind = cfg.get('occurrence', 'attempt')
    if kind == 'daily':
        key = day.isoformat()
    elif kind == 'two_hour':
        # Offset included so a repeated DST hour cannot collide.
        fixed = local.astimezone(dt.timezone(local.utcoffset()))
        key = fixed.replace(hour=local.hour // 2 * 2, minute=0, second=0, microsecond=0).isoformat()
    elif kind == 'hourly':
        fixed = local.astimezone(dt.timezone(local.utcoffset()))
        key = fixed.replace(minute=0, second=0, microsecond=0).isoformat()
    else:
        key = uuid.uuid4().hex
    return f'{job}:{key}:{mode}', day.isoformat()


def brief_problems(text):
    """The brief has one checker, beside its format. Nothing here repeats its rules."""
    spec = importlib.util.spec_from_file_location('brief_checker', BRIEF_CHECKER)
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    return checker.problems(text)


def brief_facts(vault, day, run=None, mode=None):
    """The page for this day is there, carries this date once, and passes the brief checker.
    There is one page a day, brought up to date by every run, so run and mode are noted and not looked for in the page."""
    path = Path(vault) / f'Inbox/Daily Briefs/Daily Brief {day}.md'
    result = dict(status='failed', reason='brief_missing', path=str(path), version=VERSION)
    if not BRIEF_CHECKER.is_file():
        return dict(result, status='unavailable', reason='brief_checker_missing')
    try:
        raw = path.read_bytes()
        result['sha256'] = digest(raw)
        text = raw.decode('utf-8')
        # Only the header counts. A date in the text of the page is not the date of the page.
        header = re.match(r'\A---\r?\n(.*?)\r?\n---(?:\r?\n|$)', text, re.S)
        if not header:
            raise ValueError('frontmatter_missing')
        keys = re.findall(r'^([\w-]+):', header.group(1), re.M)
        if len(keys) != len(set(keys)):
            raise ValueError('frontmatter_duplicate')
        date = re.search(r'^date:[ \t]*["\']?([\d-]+)', header.group(1), re.M)
        if not date or date.group(1) != day:
            raise ValueError('brief_date')
        found = brief_problems(text)
        if found:
            result['problems'] = found[:10]
            raise ValueError('brief_has_problems')
        result.update(status='passed', reason='brief_verified', run_id=run, mode=mode)
    except FileNotFoundError:
        pass
    except (OSError, UnicodeError):
        result.update(status='unavailable', reason='brief_read_unavailable')
    except ValueError as exc:
        result['reason'] = str(exc)
    return result


def derive(cfg, execution, checks, deliveries, approval, noop=False):
    if execution == 'running':
        return 'running'
    if execution in ('interrupted', 'skipped', 'failed', 'not_started'):
        return 'blocked' if execution in ('interrupted', 'not_started') else 'incomplete'
    if approval == 'awaiting':
        return 'awaiting_approval'
    if approval in ('denied', 'expired', 'unavailable'):
        return 'blocked'
    if cfg.get('adapter') == 'unverified' or not checks:
        return 'blocked'
    if any(x['status'] == 'unavailable' for x in checks.values()):
        return 'blocked'
    if any(x['status'] != 'passed' for x in checks.values()):
        return 'incomplete'
    if any(x['status'] != 'confirmed' for x in deliveries.values()):
        return 'incomplete'
    if noop:
        return 'verified_noop' if cfg.get('allow_noop') else 'blocked'
    return 'complete_with_warnings' if execution == 'exited_warning' or any(x.get('warning') for x in checks.values()) else 'complete'


class Ledger:
    def __init__(self, directory=STATE_DIR, registry=REGISTRY, require_existing=False):
        self.directory, self.registry = Path(directory), Path(registry)
        if require_existing and not (self.directory / 'job-outcomes.sqlite3').is_file():
            raise ValueError('state_missing_no_replay')
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.directory.is_symlink():
            raise ValueError('unsafe_state_directory')
        os.chmod(self.directory, 0o700)
        self.path = self.directory / 'job-outcomes.sqlite3'
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        os.close(fd)
        os.chmod(self.path, 0o600)
        self.db = sqlite3.connect(self.path, timeout=15)  # A 2s timeout can lose the lock under heavy host load (OperationalError across many jobs)
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA busy_timeout=15000')
        user_version = self.db.execute('PRAGMA user_version').fetchone()[0]
        if user_version > RECOVERY_SCHEMA:
            self.db.close()
            raise ValueError('state_version_unsupported')
        self.db.execute('PRAGMA synchronous=FULL')
        # Switch to WAL once and skip the DDL write lock when schema is already at RECOVERY_SCHEMA.
        # Previously every Ledger() open ran BEGIN IMMEDIATE + PRAGMA user_version=2 on a large DELETE-mode DB,
        # causing OperationalError admission blocks across cron bursts when scheduled jobs overlap.
        has_schema = (user_version == RECOVERY_SCHEMA and bool(
            self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='evidence_observations'").fetchone()
        ))
        if not has_schema:
            self.db.execute('PRAGMA journal_mode=WAL')
            self.db.executescript('''
              BEGIN IMMEDIATE;
              CREATE TABLE IF NOT EXISTS occurrences(id TEXT PRIMARY KEY, job TEXT NOT NULL, latest TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS attempts(id TEXT PRIMARY KEY, occurrence TEXT NOT NULL, data TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS receipts(attempt TEXT, output TEXT, data TEXT NOT NULL, PRIMARY KEY(attempt,output));
              CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, attempt TEXT, ts TEXT, kind TEXT, reason TEXT);
              CREATE TABLE IF NOT EXISTS recovery_operations(id TEXT PRIMARY KEY, occurrence TEXT NOT NULL, data TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS recovery_cooldowns(scope TEXT PRIMARY KEY, data TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS evidence_observations(
                id INTEGER PRIMARY KEY, attempt TEXT NOT NULL, source_key TEXT NOT NULL,
                identity TEXT NOT NULL, artifact_hash TEXT NOT NULL, checked_at TEXT,
                observation_hash TEXT NOT NULL, recorded_at TEXT NOT NULL, data TEXT NOT NULL,
                UNIQUE(attempt,source_key,observation_hash));
              CREATE INDEX IF NOT EXISTS evidence_latest ON evidence_observations(attempt,source_key,id DESC);
              PRAGMA user_version=2;
              COMMIT;
            ''')
        elif str(self.db.execute('PRAGMA journal_mode').fetchone()[0]).lower() != 'wal':
            self.db.execute('PRAGMA journal_mode=WAL')

    @contextlib.contextmanager
    def transaction(self):
        # sqlite3's implicit transaction starts at the first write, too late for
        # revision/lineage checks. Acquire the writer reservation before reads.
        self.db.execute('BEGIN IMMEDIATE')
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def get(self, attempt):
        row = self.db.execute('SELECT data FROM attempts WHERE id=?', (safe(attempt),)).fetchone()
        if not row:
            raise ValueError('attempt_missing')
        return json.loads(row[0])

    def event(self, attempt, kind, reason):
        self.db.execute('INSERT INTO events(attempt,ts,kind,reason) VALUES(?,?,?,?)',
                        (attempt, now(), safe(kind), safe(reason)))

    def save(self, data):
        self.db.execute('UPDATE attempts SET data=? WHERE id=?', (json.dumps(data), data['attempt_id']))

    def begin(self, job, date=None, mode='normal', trigger='manual', pid=None, skipped=False):
        cfg = contract(job, self.registry)
        oid, day = occurrence(job, cfg, date, mode)
        aid = uuid.uuid4().hex
        if mode == 'catch-up':
            cfg = dict(cfg, deliveries=[])
        data = dict(schema_version=VERSION, job=job, occurrence_id=oid, occurrence_date=day,
            attempt_id=aid, run_id=f'{job}-{day}-{aid[:8]}', mode=mode, rollout=cfg['mode'],
            contract=cfg, contract_sha256=digest(json.dumps(cfg, sort_keys=True)), trigger=trigger,
            host=socket.gethostname(), pid=pid or os.getppid(), started_at=now(), execution='skipped' if skipped else 'running',
            owner=recovery.process_identity(pid or os.getppid()), worker_started=False,
            overall='incomplete' if skipped else 'running', reason='lock_skip' if skipped else 'admitted', checks={}, deliveries={}, approval=cfg.get('approval', 'not_required'))
        with self.transaction():
            if not skipped:
                # The wrapper holds the job lock. Recover dead owners without replaying work.
                for row in self.db.execute('SELECT data FROM attempts'):
                    old = json.loads(row[0])
                    if old['job'] != job or old['execution'] != 'running':
                        continue
                    if recovery.owner_status(old.get('owner', {})) == 'dead':
                        old.update(execution='interrupted', overall='blocked', candidate_outcome='blocked',
                                   reason='owner_disappeared', finished_at=now(), worker_exit_code=143,
                                   revision=old.get('revision', 0) + 1)
                        self.save(old)
                        self.event(old['attempt_id'], 'interrupted', 'owner_disappeared')
                    else:
                        raise ValueError('active_attempt_requires_reconciliation')
                if trigger == 'catch-up':
                    verdict = self.recovery_disposition(job, date, inspect_owner=False)
                    if verdict['action'] == 'retry_partial':
                        data.update(rerun_authorized=True, rerun_of=verdict['attempt_id'],
                                    rerun_index=verdict.get('rerun_count', 0) + 1)
                    elif verdict['action'] != 'retry_unstarted':
                        raise ValueError('catch_up_requires_safe_disposition')
            self.db.execute('INSERT INTO attempts VALUES(?,?,?)', (aid, oid, json.dumps(data)))
            if not skipped:
                self.db.execute('INSERT INTO occurrences VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET latest=excluded.latest', (oid, job, aid))
            self.event(aid, 'begin', 'lock_skip' if skipped else 'admitted')
        return data

    def worker_start(self, aid, backend):
        """Commit intent before invoking any opaque worker, including its child tools."""
        with self.transaction():
            data = self.get(aid)
            if data['execution'] != 'running' or data.get('worker_started'):
                raise ValueError('worker_already_started')
            latest = self.db.execute('SELECT latest FROM occurrences WHERE id=?', (data['occurrence_id'],)).fetchone()
            prior = [json.loads(r[0]) for r in self.db.execute(
                'SELECT data FROM attempts WHERE occurrence=? AND id!=?', (data['occurrence_id'], aid))]
            if not latest or latest[0] != aid:
                raise ValueError('prior_effects_require_reconciliation')
            if any(r.get('worker_started') is not False for r in prior) and not data.get('rerun_authorized'):
                raise ValueError('prior_effects_require_reconciliation')
            if self.db.execute('SELECT 1 FROM receipts JOIN attempts ON receipts.attempt=attempts.id WHERE attempts.occurrence=?',
                               (data['occurrence_id'],)).fetchone():
                raise ValueError('prior_delivery_requires_reconciliation')
            data.update(worker_started=True, agent=safe(backend), revision=data.get('revision', 0) + 1)
            self.save(data)
            self.event(aid, 'worker_start', safe(backend))
        return data

    def worker_refused(self, aid, backend, evidence='zero_effect_transcript'):
        """Release a worker start the provider refused before the worker acted.

        worker_start is one-shot because an opaque worker may act before it
        fails. The wrapper calls this ONLY with proof that it did not: the
        backend's own transcript shows no model turn and no tool call (see
        agent_quota.py zero-effect), e.g. a codex usage-limit refusal on the
        first request. The refused start is kept in `refused_workers` for audit
        and the same attempt may then start the fallback backend once.
        Previously, multiple jobs failed on a codex quota refusal while
        claude sat eligible, because a refused start still consumed the attempt.
        """
        with self.transaction():
            data = self.get(aid)
            if data['execution'] != 'running' or 'finished_at' in data:
                raise ValueError('refusal_attempt_no_longer_running')
            if data.get('worker_started') is not True or data.get('agent') != safe(backend):
                raise ValueError('refusal_backend_not_started')
            if self.db.execute('SELECT 1 FROM receipts WHERE attempt=?', (aid,)).fetchone():
                raise ValueError('refusal_after_delivery_intent')
            refused = list(data.get('refused_workers') or [])
            if any(r.get('backend') == safe(backend) for r in refused):
                raise ValueError('refusal_already_recorded')
            refused.append(dict(backend=safe(backend), at=now(), evidence=safe(evidence)[:120],
                                failure=data.get('failure')))
            data.pop('failure', None)
            data.pop('recovery', None)
            data.pop('effects', None)
            data.update(worker_started=False, refused_workers=refused, revision=data.get('revision', 0) + 1)
            self.save(data)
            self.event(aid, 'worker_refused', safe(backend))
        return data

    def record_failure(self, aid, code, backend='none', stderr='', phase='worker', provider=None, watchdog=False):
        failure = recovery.classify_failure(code, phase=phase, backend=backend,
            stderr=stderr, watchdog=watchdog, provider=provider)
        with self.transaction():
            data = self.get(aid)
            if data['execution'] != 'running' or 'finished_at' in data:
                raise ValueError('failure_attempt_no_longer_running')
            effect = 'not_started' if phase == 'admission' and data.get('worker_started') is False else 'unknown'
            if self.db.execute('SELECT 1 FROM receipts WHERE attempt=?', (aid,)).fetchone():
                effect = 'write_intent'
            decision = recovery.decide(failure, effects=effect)
            data.update(failure=failure, recovery=decision, effects=effect, revision=data.get('revision', 0) + 1)
            self.save(data)
            self.event(aid, 'failure', failure['cause'])
        return dict(failure=failure, recovery=decision)

    def recover_owner(self, aid):
        """Only mark a verified dead local owner interrupted. Never signal a process."""
        with self.transaction():
            data = self.get(aid)
            if data['execution'] == 'running' and recovery.owner_status(data.get('owner', {})) == 'dead':
                data.update(execution='interrupted', worker_exit_code=143, overall='blocked',
                    candidate_outcome='blocked', reason='owner_disappeared', finished_at=now(),
                    revision=data.get('revision', 0) + 1,
                    failure=recovery.classify_failure(143, watchdog=True),
                    recovery=dict(action='reconcile_only', reason='owner_disappeared'))
                self.save(data)
                self.event(aid, 'interrupted', 'owner_disappeared')
        return data

    def notify_recovery(self, job, date=None, sender=None):
        """One existing-channel notice per occurrence/cause/action, never a resend loop."""
        oid, _ = occurrence(job, contract(job, self.registry), date)
        with self.transaction():
            row = self.db.execute('SELECT latest FROM occurrences WHERE id=?', (oid,)).fetchone()
            if not row:
                return dict(status='unavailable', reason='attempt_missing')
            data = self.get(row[0])
            if data['execution'] == 'running' or data.get('candidate_outcome') in TERMINAL:
                return dict(status='suppressed', reason='no_finished_incident')
            failure = data.get('source_failure') or data.get('failure') or {}
            cause = failure.get('cause', 'unknown')
            cause = cause if cause in recovery.CAUSES else 'unknown'
            action = safe((data.get('recovery') or {}).get('action', 'stop'))
            # Name the real blocker when there is no failure record: a required
            # source the worker could not fully cover (e.g. CRM coverage_incomplete).
            # Catch-up cannot repair those, so "Cause: unknown" told Owner nothing.
            label = lambda v: v if isinstance(v, str) and re.fullmatch(r'[A-Za-z0-9_.:-]{1,80}', v) else 'unknown'
            gaps = sorted(label(k[len('source:'):]) + ' ' + label(c.get('reason'))
                          for k, c in (data.get('checks') or {}).items()
                          if k.startswith('source:') and c.get('status') == 'unavailable')
            delivered = bool(data.get('deliveries')) and all(
                d.get('status') == 'confirmed' for d in data['deliveries'].values())
            key = digest(oid + ':recovery-notice:' + cause + ':' + action +
                         (':gaps:' + ','.join(gaps) if cause == 'unknown' and gaps else ''))
            if self.db.execute('SELECT 1 FROM recovery_operations WHERE id=?', (key,)).fetchone():
                return dict(status='suppressed', reason='incident_already_claimed')
            operation = dict(kind='notice', count=1, status='intent', cause=cause, action=action,
                             attempt_id=data['attempt_id'], claimed_at=now())
            self.db.execute('INSERT INTO recovery_operations VALUES(?,?,?)', (key, oid, json.dumps(operation)))
        if cause == 'unknown' and gaps:
            message = (f"Recovery incomplete: {safe(job)} ({data['occurrence_date']}). "
                       f"{'Output delivered and read back. ' if delivered else ''}"
                       f"Blocked on required source coverage: {', '.join(gaps)}. "
                       f"Catch-up cannot repair a source gap. Action: {action}.")
        else:
            message = (f"Recovery incomplete: {safe(job)} ({data['occurrence_date']}). "
                       f"Cause: {cause}. Action: {action}. Saved evidence remains unverified.")
        status = 'unavailable'
        try:
            if sender is not None:
                status = sender(message)
            else:
                helper = VAULT / 'x_System/Scripts/notify.py'
                if helper.is_file():
                    code, _ = bounded([sys.executable, str(helper), '--channel-id', 'errors',
                                          '--mention-owner', '--no-retry', '--message', message], 45)
                    status = 'sent' if code == 0 else 'failed'
        except Exception:
            status = 'failed'
        if status not in ('sent', 'failed', 'unavailable'):
            status = 'unavailable'
        with self.transaction():
            operation.update(status=status, finished_at=now())
            self.db.execute('UPDATE recovery_operations SET data=? WHERE id=?', (json.dumps(operation), key))
            self.event(data['attempt_id'], 'recovery_notice', status)
        return dict(status=status, cause=cause, action=action)

    def recovery_disposition(self, job, date=None, inspect_owner=True):
        cfg = contract(job, self.registry)
        oid, _ = occurrence(job, cfg, date)
        row = self.db.execute('SELECT latest FROM occurrences WHERE id=?', (oid,)).fetchone()
        if not row:
            return dict(action='stop', reason='attempt_missing_no_replay', outcome='unverified')
        data = self.recover_owner(row[0]) if inspect_owner else self.get(row[0])
        base = dict(attempt_id=data['attempt_id'], occurrence_id=oid, outcome=data['overall'],
                    failure=data.get('failure'), recovery=data.get('recovery'))
        if data['execution'] == 'running':
            return dict(base, action='wait_for_owner', reason='owner_live_or_unverified')
        if inspect_owner and self.projection_needs_repair(data):
            checkpoint = self.prepare_projection_repair(data['attempt_id'])
            if checkpoint:
                return dict(base, action='resume_checkpoint', reason='completion_projection_invalid', checkpoint=checkpoint)
        if data.get('approval') not in ('not_required', 'approved'):
            return dict(base, action='stop', reason='approval_required')
        failure = data.get('source_failure') or data.get('failure') or {}
        prior = [json.loads(r[0]) for r in self.db.execute('SELECT data FROM attempts WHERE occurrence=?', (oid,))]
        rerun = self.rerun_eligibility(cfg, data, prior, failure)
        if rerun['eligible']:
            return dict(base, action='retry_partial', reason=rerun['reason'], rerun_count=rerun['count'],
                        rerun_max=rerun['max'])
        if failure.get('cause') in ('auth_unavailable', 'permission_denied', 'state_unavailable', 'budget_exhausted', 'context_exhausted', 'invalid_output'):
            return dict(base, action='stop', reason=failure['cause'])
        checks, deliveries = data.get('checks') or {}, data.get('deliveries') or {}
        if (data.get('finished_at') and deliveries and
                all(d.get('status') == 'confirmed' for d in deliveries.values()) and
                all(c.get('status') == 'passed' for k, c in checks.items() if not k.startswith('source:')) and
                any(k.startswith('source:') and c.get('status') == 'unavailable' for k, c in checks.items())):
            # Artifact verified and delivery read back; only a required source was
            # partial (e.g. HubSpot recent feed capped). Re-reading Discord cannot
            # fix that, and a later reconcile only trips the spent read budget or
            # an in-place brief merge. Stop once; the notice names the source.
            return dict(base, action='stop', reason='source_coverage_gap')
        if any(r.get('worker_started') is not False for r in prior):
            # Even without final delivery intent, an opaque worker may have changed tasks/CRM/drafts.
            return dict(base, action='reconcile_only', reason='prior_effects_require_reconciliation')
        if self.db.execute('SELECT 1 FROM receipts r JOIN attempts a ON a.id=r.attempt WHERE a.occurrence=?', (oid,)).fetchone():
            return dict(base, action='reconcile_only', reason='delivery_intent_recorded')
        if data.get('failure', {}).get('cause') in ('auth_unavailable', 'permission_denied', 'state_unavailable'):
            return dict(base, action='stop', reason=data['failure']['cause'])
        return dict(base, action='retry_unstarted', reason='worker_conclusively_not_started')

    def rerun_eligibility(self, cfg, data, prior, failure):
        """Bounded whole-run retry of an INCOMPLETE occurrence.

        Previously, when a morning-pulse worker exited 0 with a half-written brief,
        the artifact verifier correctly failed it, and every catch-up tick then
        returned `stop` (artifact_repair_adapter_required) because any started
        worker made the day terminal. No brief was ever produced. A job that owns
        an idempotent artifact (the brief is rewritten in place, never appended,
        and its Discord delivery is receipt-guarded) may opt in via
        `recovery.rerun_incomplete`; the rerun is refused when a delivery receipt
        exists, when the cause is credential/state related, when the artifact
        already verifies, or once `rerun_max_attempts` reruns have been spent.
        """
        policy = recovery_policy(cfg)
        started = sorted([r for r in prior if r.get('worker_started') is not False and r.get('reason') != 'lock_skip'],
                         key=lambda r: r.get('started_at', ''))
        count = max(0, len(started) - 1)
        base = dict(eligible=False, count=count, max=policy['rerun_max_attempts'])
        if not policy['rerun_incomplete']:
            return dict(base, reason='rerun_not_enabled')
        if data.get('worker_started') is False and started:
            # A refused or admission-only attempt (e.g. a manual run-cron that was
            # blocked at worker start) says nothing about the artifact; judge the
            # last attempt that really ran a worker.
            data = started[-1]
            failure = data.get('source_failure') or data.get('failure') or {}
        if data.get('execution') == 'running' or not data.get('finished_at'):
            return dict(base, reason='owner_live_or_unverified')
        if data.get('candidate_outcome') in TERMINAL or data.get('overall') in TERMINAL:
            return dict(base, reason='occurrence_complete')
        artifact_checks = {k: c for k, c in (data.get('checks') or {}).items() if not k.startswith('source:') and k != 'legacy'}
        if artifact_checks and all(c.get('status') == 'passed' for c in artifact_checks.values()):
            return dict(base, reason='artifact_verified_reconcile_delivery')
        if failure.get('cause') in RERUN_BLOCKING_CAUSES:
            return dict(base, reason=failure['cause'])
        if self.db.execute('SELECT 1 FROM receipts r JOIN attempts a ON a.id=r.attempt WHERE a.occurrence=?',
                           (data['occurrence_id'],)).fetchone():
            return dict(base, reason='delivery_intent_recorded')
        if count >= policy['rerun_max_attempts']:
            return dict(base, reason='rerun_budget_exhausted')
        return dict(base, eligible=True, reason='incomplete_artifact_rerun_authorized')

    def projection_needs_repair(self, data):
        """Inspect a local compatibility artifact; this makes no new source claim."""
        if (data['mode'] != 'normal' or not data.get('finished_at') or data.get('reason') == 'lock_skip' or
                data.get('candidate_outcome') not in TERMINAL):
            return False
        latest = self.db.execute("SELECT id FROM attempts WHERE json_extract(data,'$.job')=? AND json_extract(data,'$.mode')='normal' AND json_extract(data,'$.reason')!='lock_skip' ORDER BY rowid DESC LIMIT 1", (data['job'],)).fetchone()
        if not latest or latest[0] != data['attempt_id']:
            return False
        try:
            view = json.loads((self.directory / (data['job'] + '.last-attempt.json')).read_text())
            return view != data
        except (OSError, ValueError, TypeError):
            return True

    def prepare_projection_repair(self, aid):
        """Only the fixed local projection adapter may create this checkpoint."""
        with self.transaction():
            data = self.get(aid)
            if not self.projection_needs_repair(data):
                return None
            key = digest(data['occurrence_id'] + ':completion-projection')
            row = self.db.execute('SELECT data FROM recovery_operations WHERE id=?', (key,)).fetchone()
            prior = json.loads(row[0]) if row else {}
            if prior.get('count', 0):
                return None
            checkpoint = dict(validated=True, supported=True, fresh=True, approval_valid=True,
                occurrence_id=data['occurrence_id'], operation_id=key, resource_id=data['job'] + '.last-attempt.json',
                input_hash=digest(json.dumps(data, sort_keys=True)), contract_hash=data['contract_sha256'],
                resume_step='rebuild_completion_projection', effects='local_artifact')
            failure = dict(cause='invalid_output', phase='verification', classification_source='projection_reader')
            if recovery.decide(failure, effects='verified_checkpoint', checkpoint=checkpoint)['action'] != 'resume_checkpoint':
                return None
            operation = dict(kind='projection', count=0, checkpoint=checkpoint, prepared_at=time.time(), attempt_id=aid)
            self.db.execute('INSERT INTO recovery_operations VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data',
                            (key, data['occurrence_id'], json.dumps(operation)))
        return checkpoint

    def resume_projection(self, aid):
        """One local artifact rewrite, bound to the exact latest committed snapshot.

        No worker, credentials, source fetch, outbound action or completion upgrade.
        A stale checkpoint or prior failed repair requires an explicit new diagnosis.
        """
        with self.transaction():
            data = self.get(aid)
            key = digest(data['occurrence_id'] + ':completion-projection')
            row = self.db.execute('SELECT data FROM recovery_operations WHERE id=?', (key,)).fetchone()
            if not row:
                raise ValueError('projection_checkpoint_missing')
            operation = json.loads(row[0])
            checkpoint = operation.get('checkpoint', {})
            if (operation.get('kind') != 'projection' or operation.get('count') != 0 or
                    time.time() - operation['prepared_at'] < 0 or time.time() - operation['prepared_at'] > 300 or
                    checkpoint.get('input_hash') != digest(json.dumps(data, sort_keys=True)) or
                    checkpoint.get('contract_hash') != data['contract_sha256'] or
                    checkpoint.get('resource_id') != data['job'] + '.last-attempt.json' or
                    checkpoint.get('resume_step') != 'rebuild_completion_projection' or
                    not self.projection_needs_repair(data)):
                raise ValueError('projection_checkpoint_stale_or_spent')
            operation.update(count=1, owner=recovery.process_identity(os.getpid()), status='claimed')
            self.db.execute('UPDATE recovery_operations SET data=? WHERE id=?', (json.dumps(operation), key))
        # Recheck under the commit reservation before writing. Only local bounded
        # JSON I/O is performed while holding this transaction, never network I/O.
        with self.transaction():
            current = self.get(aid)
            if checkpoint['input_hash'] != digest(json.dumps(current, sort_keys=True)) or not self.projection_needs_repair(current):
                raise ValueError('projection_changed_before_resume')
            self.export(current)
            if self.projection_needs_repair(current):
                raise ValueError('projection_readback_failed')
            operation['status'] = 'verified'
            self.db.execute('UPDATE recovery_operations SET data=? WHERE id=?', (json.dumps(operation), key))
            self.event(aid, 'recovery', 'completion_projection_rebuilt')
        return dict(repair_complete=True, action='stop', reason='completion_projection_rebuilt',
                    outcome=current['overall'], candidate_outcome=current.get('candidate_outcome'))

    def reconcile(self, job, date=None, reader=None):
        disposition = self.recovery_disposition(job, date)
        if not disposition.get('attempt_id') or disposition['action'] == 'wait_for_owner':
            return disposition
        aid = disposition['attempt_id']
        data = self.get(aid)
        value = self.finish(aid, data.get('worker_exit_code', 143), reader=reader, reconcile=True)
        verified = value.get('candidate_outcome') in TERMINAL and not value.get('discarded')
        return dict(value, action='stop' if verified else 'reconcile_only',
                    recovery_reason='source_verified' if verified else 'completion_still_unverified',
                    recovery_complete=verified)

    def claim_read(self, aid, resource, timeout=45):
        """Reserve one read attempt before I/O. Crashes spend the reservation, never reset it."""
        if type(timeout) not in (float, int) or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError('invalid_read_timeout')
        stamp = time.time()
        with self.transaction():
            data = self.get(aid)
            policy = recovery_policy(data['contract'])
            key = digest(data['occurrence_id'] + ':' + safe(resource))
            latest = self.db.execute('SELECT latest FROM occurrences WHERE id=?', (data['occurrence_id'],)).fetchone()
            if not latest or latest[0] != aid:
                return dict(allowed=False, reason='stale_attempt')
            row = self.db.execute('SELECT data FROM recovery_operations WHERE id=?', (key,)).fetchone()
            operation = json.loads(row[0]) if row else dict(kind='read', count=0, spent=0,
                deadline=stamp + policy['read_budget_seconds'], contract_hash=data['contract_sha256'])
            if operation['contract_hash'] != data['contract_sha256']:
                return dict(allowed=False, reason='recovery_contract_changed')
            if operation.get('token') and recovery.owner_status(operation.get('owner', {})) != 'dead':
                return dict(allowed=False, reason='read_in_progress')
            if operation.get('blocked'):
                return dict(allowed=False, reason=operation['blocked'], failure=operation.get('failure'))
            if operation.get('next_eligible_at', 0) > stamp:
                return dict(allowed=False, reason='dependency_deferred', next_eligible_at=operation['next_eligible_at'], failure=operation.get('failure'))
            budget = min(float(timeout), policy['read_budget_seconds'] - operation['spent'], operation['deadline'] - stamp)
            if operation['count'] >= policy['read_max_attempts'] or budget <= 0:
                return dict(allowed=False, reason='read_budget_exhausted')
            token = uuid.uuid4().hex
            operation.update(count=operation['count'] + 1, spent=operation['spent'] + budget,
                token=token, owner=recovery.process_identity(os.getpid()), reserved=budget, claimed_at=stamp,
                resource=resource, attempt_id=aid, attempt_revision=data.get('revision', 0))
            self.db.execute('INSERT INTO recovery_operations VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data',
                (key, data['occurrence_id'], json.dumps(operation)))
        return dict(allowed=True, key=key, token=token, timeout=budget, count=operation['count'])

    def finish_read(self, claim, result, elapsed):
        if type(elapsed) not in (float, int) or not math.isfinite(elapsed) or elapsed < 0:
            raise ValueError('invalid_read_elapsed')
        with self.transaction():
            row = self.db.execute('SELECT data FROM recovery_operations WHERE id=?', (claim['key'],)).fetchone()
            operation = json.loads(row[0])
            if operation.get('token') != claim['token']:
                return False
            data = self.get(operation['attempt_id'])
            latest = self.db.execute('SELECT latest FROM occurrences WHERE id=?', (data['occurrence_id'],)).fetchone()
            if not latest or latest[0] != operation['attempt_id'] or data.get('revision', 0) != operation['attempt_revision']:
                # Keep the consumed reservation, but do not let late reads alter
                # current evidence, dependency cooldowns or the next owner's budget.
                operation.pop('token', None)
                operation['status'] = 'discarded'
                self.db.execute('UPDATE recovery_operations SET data=? WHERE id=?', (json.dumps(operation), claim['key']))
                self.event(operation['attempt_id'], 'recovery', 'late_read_discarded')
                return False
            operation['spent'] -= max(0, operation['reserved'] - max(0, elapsed))
            operation.pop('token', None)
            operation['status'] = result['status']
            failure = result.get('failure')
            operation['failure'] = failure
            if failure:
                decision = recovery.decide(failure, effects='read_only')
                operation['decision'] = decision
                if decision['action'] not in ('retry_read', 'defer'):
                    operation['blocked'] = failure['cause']
                delay = recovery.retry_delay(operation['count'], failure)
                operation['next_eligible_at'] = time.time() + delay
                # Observations only until every legacy shared quota writer is migrated.
                scope = safe(failure.get('dependency', 'discord'))
                self.db.execute('INSERT INTO recovery_cooldowns VALUES(?,?) ON CONFLICT(scope) DO UPDATE SET data=excluded.data',
                    (scope, json.dumps(dict(mode='shadow', failure=failure, observed_at=now(),
                        next_eligible_at=operation['next_eligible_at'], operation=claim['key']))))
            else:
                operation['next_eligible_at'] = 0
            self.db.execute('UPDATE recovery_operations SET data=? WHERE id=?', (json.dumps(operation), claim['key']))
        return True

    def record_quiet(self, aid, reason):
        """The run ended with nothing to post. Marks only a running, current attempt
        whose contract allows it; the verifier ignores the mark once a post was begun."""
        with self.transaction():
            data = self.get(aid)
            latest = self.db.execute('SELECT latest FROM occurrences WHERE id=?', (data['occurrence_id'],)).fetchone()
            if (data['execution'] != 'running' or not latest or latest[0] != aid or
                    not data['contract'].get('allow_noop') or not str(reason).strip()):
                return False
            data['quiet'] = dict(at=now(), reason=str(reason).strip()[:300])
            self.save(data)
            self.event(aid, 'quiet', 'no_news')
        return True

    def ended_quiet(self, data):
        # A begun or failed post always wins: a quiet mark can never hide it.
        return bool(data.get('quiet') and data['contract'].get('allow_noop') and
                    not any(self.receipt(data['attempt_id'], output) for output in data['contract']['outputs']))

    def receipt(self, aid, output):
        row = self.db.execute('SELECT data FROM receipts WHERE attempt=? AND output=?', (aid, output)).fetchone()
        return json.loads(row[0]) if row else None

    def evidence_context(self, aid):
        data = self.get(aid)
        return source_context(data, self.receipt(aid, 'status'))

    def record_evidence(self, aid, envelope):
        """Append observations, invalidate an older verdict, never change worker facts."""
        if (not isinstance(envelope, dict) or set(envelope) != {'schema_version', 'run_id', 'artifact_hash', 'sources'} or
                type(envelope['schema_version']) is not int or envelope['schema_version'] != 1 or
                not isinstance(envelope['sources'], list) or not 1 <= len(envelope['sources']) <= 30 or
                not isinstance(envelope['artifact_hash'], str) or not re.fullmatch('[0-9a-f]{64}', envelope['artifact_hash'])):
            raise ValueError('invalid_evidence_envelope')
        observations = []
        for row in envelope['sources']:
            if not isinstance(row, dict) or set(row) != {'key', 'evidence', 'disclosed'} or type(row['disclosed']) is not bool:
                raise ValueError('invalid_evidence_source')
            safe(row['key'])
            normalized = evidence.normalize(row['evidence'])
            observations.append(dict(key=row['key'], evidence=normalized, disclosed=row['disclosed']))
        if len({row['key'] for row in observations}) != len(observations):
            raise ValueError('duplicate_evidence_source')
        with self.transaction():
            data = self.get(aid)
            latest = self.db.execute('SELECT latest FROM occurrences WHERE id=?', (data['occurrence_id'],)).fetchone()
            if not latest or latest[0] != aid or envelope['run_id'] != data['run_id']:
                raise ValueError('stale_evidence_attempt')
            context = source_context(data, self.receipt(aid, 'status'))
            if context['artifact_hash'] != envelope['artifact_hash']:
                raise ValueError('evidence_artifact_mismatch')
            if any(row['key'] not in context['sources'] for row in observations):
                raise ValueError('evidence_source_outside_contract')
            inserted = 0
            for row in observations:
                payload = json.dumps(row, sort_keys=True)
                inserted += self.db.execute('''INSERT OR IGNORE INTO evidence_observations
                    (attempt,source_key,identity,artifact_hash,checked_at,observation_hash,recorded_at,data)
                    VALUES(?,?,?,?,?,?,?,?)''', (aid, row['key'], evidence.identity(row['evidence']),
                    envelope['artifact_hash'], row['evidence']['checked_at'], digest(payload), now(), payload)).rowcount
            if inserted:
                # A verifier already in flight cannot commit over a new observation.
                data['revision'] = data.get('revision', 0) + 1
                data['source_evidence'] = source_view(data, self.db, self.receipt(aid, 'status'))
                if data.get('candidate_outcome') in TERMINAL:
                    data['historical_verified_outcome'] = dict(outcome=data['candidate_outcome'], verified_at=data.get('finished_at'), rollout=data['contract']['mode'])
                data['candidate_outcome'] = 'blocked'
                data['overall'] = 'unverified' if data['contract']['mode'] == 'shadow' else 'blocked'
                self.save(data)
                self.event(aid, 'evidence', 'new_observation_recheck_required')
        return dict(recorded=inserted, attempt_id=aid, source_evidence=data.get('source_evidence'))

    def prepare_delivery(self, aid, output, destination, parts, artifact_hash='', components_hash=''):
        if not parts or len(parts) > 50:
            raise ValueError('delivery_parts_invalid')
        with self.transaction():
            data = self.get(aid)
            spec = next((x for x in data['contract']['deliveries'] if x['output'] == output and x['destination'] == destination), None)
            latest = self.db.execute('SELECT latest FROM occurrences WHERE id=?', (data['occurrence_id'],)).fetchone()
            if data['execution'] != 'running' or not spec or not latest or latest[0] != aid:
                raise ValueError('delivery_outside_contract')
            receipt = dict(occurrence_id=data['occurrence_id'], run_id=data['run_id'], output=safe(output),
                destination=safe(destination), artifact_sha256=artifact_hash, components_sha256=components_hash,
                disclosed_sources=sorted({key for part in parts for key in disclosed_sources(part)}),
                created_at=now(), parts=[dict(sha256=digest(p), id=None, author_id=None) for p in parts])
            # A new attempt ID is not permission to repeat the same occurrence's
            # external effect. Source reconciliation owns unknown/previous sends.
            prior = self.db.execute('''SELECT 1 FROM receipts r JOIN attempts a ON a.id=r.attempt
                WHERE a.occurrence=? AND r.output=?''', (data['occurrence_id'], output)).fetchone()
            if prior:
                raise ValueError('reconcile_before_replay')
            self.db.execute('INSERT INTO receipts VALUES(?,?,?)', (aid, output, json.dumps(receipt)))
            self.event(aid, 'delivery_intent', output)

    def delivery_part(self, aid, output, index, response):
        with self.transaction():
            receipt = self.receipt(aid, output)
            if not receipt or index < 0 or index >= len(receipt['parts']) or receipt['parts'][index]['id']:
                raise ValueError('delivery_part_invalid')
            part = receipt['parts'][index]
            if (response.get('channel_id') != receipt['destination'] or
                    not discord_content_matches(response.get('content', ''), part['sha256'])):
                raise ValueError('send_response_mismatch')
            author = response.get('author') or {}
            if not author.get('bot'):
                raise ValueError('send_author_invalid')
            part.update(id=safe(response['id']), author_id=safe(author['id']))
            self.db.execute('UPDATE receipts SET data=? WHERE attempt=? AND output=?', (json.dumps(receipt), aid, output))
            self.event(aid, 'delivery_part', output)

    def commit(self, aid, data):
        with self.transaction():
            latest = self.db.execute('SELECT latest FROM occurrences WHERE id=?', (data['occurrence_id'],)).fetchone()
            if not latest or latest[0] != aid:
                self.event(aid, 'ignored', 'stale_attempt')
                return False
            prior = self.get(aid)
            data['revision'] = prior.get('revision', 0) + 1
            # Duplicate finalizers cannot replace an already committed result; reconcile is explicit.
            if data.get('expected_revision', 0) != prior.get('revision', 0):
                self.event(aid, 'ignored', 'stale_verifier')
                return False
            self.save(data)
            self.event(aid, 'outcome', data['candidate_outcome'])
        with self.transaction():
            # A newer normal attempt may have committed while the verifier read
            # sources. Never let this projection race regress its compatibility view.
            latest = self.db.execute("SELECT data FROM attempts WHERE json_extract(data,'$.job')=? AND json_extract(data,'$.mode')='normal' AND json_extract(data,'$.reason')!='lock_skip' ORDER BY rowid DESC LIMIT 1", (data['job'],)).fetchone()
            if latest:
                current = json.loads(latest[0])
                if current['attempt_id'] == aid and current.get('revision') == data['revision']:
                    self.export(data)
        return True

    def export(self, data):
        """Called after commit. Consumers prefer the DB if a projection write fails."""
        if data['mode'] != 'normal':
            return
        job = data['job']
        def atomic(name, payload):
            tmp = self.directory / f'.{name}.{uuid.uuid4().hex}.tmp'
            try:
                with open(tmp, 'x', opener=lambda p, f: os.open(p, f, 0o600)) as handle:
                    json.dump(payload, handle, indent=2)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(tmp, self.directory / name)
            finally:
                tmp.unlink(missing_ok=True)
        atomic(f'{job}.last-attempt.json', data)
        if data['overall'] in COMPLETE:
            atomic(f'{job}.last-success.json', dict(job=job, agent=data['agent'], completed_at=data['finished_at'],
                duration_ms=data['duration_ms'], status=data['overall'], outcome=data['overall'],
                occurrence_id=data['occurrence_id'], attempt_id=data['attempt_id'], schema_version=VERSION))
        if data['overall'] == 'verified_noop':
            atomic(f'{job}.last-noop.json', data)

    def prune(self, keep_days=30, vacuum=False):
        """Prune completed attempts/occurrences/events older than keep_days while preserving
        every job's latest occurrence/attempt and every running attempt."""
        keep_days = max(1, int(keep_days))
        cutoff = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=keep_days)).isoformat()
        with self.transaction():
            latest_per_job = {
                r[0] for r in self.db.execute(
                    'SELECT id FROM occurrences WHERE rowid IN (SELECT MAX(rowid) FROM occurrences GROUP BY job)'
                )
            }
            keep_attempts = set()
            for occ_id in latest_per_job:
                row = self.db.execute('SELECT latest FROM occurrences WHERE id=?', (occ_id,)).fetchone()
                if row:
                    keep_attempts.add(row[0])
            old_attempts = []
            for aid, occ_id, raw in self.db.execute('SELECT id, occurrence, data FROM attempts'):
                if aid in keep_attempts:
                    continue
                try:
                    d = json.loads(raw)
                except ValueError:
                    continue
                if d.get('execution') == 'running':
                    keep_attempts.add(aid)
                    continue
                ts = d.get('finished_at') or d.get('started_at') or ''
                if ts and ts < cutoff:
                    old_attempts.append(aid)
            deleted = {'attempts': 0, 'events': 0, 'receipts': 0, 'evidence_observations': 0, 'occurrences': 0}
            for i in range(0, len(old_attempts), 500):
                chunk = old_attempts[i:i + 500]
                ph = ','.join('?' * len(chunk))
                deleted['events'] += self.db.execute(f'DELETE FROM events WHERE attempt IN ({ph})', chunk).rowcount
                deleted['receipts'] += self.db.execute(f'DELETE FROM receipts WHERE attempt IN ({ph})', chunk).rowcount
                deleted['evidence_observations'] += self.db.execute(
                    f'DELETE FROM evidence_observations WHERE attempt IN ({ph})', chunk
                ).rowcount
                deleted['attempts'] += self.db.execute(f'DELETE FROM attempts WHERE id IN ({ph})', chunk).rowcount
            deleted['occurrences'] = self.db.execute(
                'DELETE FROM occurrences WHERE latest NOT IN (SELECT id FROM attempts)'
            ).rowcount
        self.db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        if vacuum:
            self.db.execute('VACUUM')
        return dict(keep_days=keep_days, cutoff=cutoff, deleted=deleted)

    def finish(self, aid, code, agent='none', duration=0, reason='worker_exit', legacy='not_run', reader=None, reconcile=False):
        data = self.get(aid)
        if 'finished_at' in data and not reconcile:
            return data
        data['expected_revision'] = data.get('revision', 0)
        cfg = data['contract']
        if not reconcile:
            pre_execution = (reason in ('not_started', 'state_unavailable', 'all_agents_rate_limited', 'lock_skip') or reason.startswith('backend_missing'))
            if code not in cfg['allowed_exits'] and not data.get('failure'):
                provider = ({'error_code': 'backend_missing'} if reason.startswith('backend_missing') else
                            {'error_code': 'state_unavailable'} if reason == 'state_unavailable' else None)
                self.record_failure(aid, code, agent, phase='admission' if pre_execution else 'worker', provider=provider,
                                    watchdog=reason == 'timeout')
                data = self.get(aid)
                data['expected_revision'] = data.get('revision', 0)
            if not pre_execution and data.get('worker_started') is not True:
                # Legacy/direct callers that report an exit without worker-start
                # cannot establish that no work ran before the result.
                data['worker_started'] = None
            execution = ('not_started' if reason == 'not_started' else 'interrupted' if reason == 'timeout' or code in (130, 137, 143) else
                'skipped' if reason in ('all_agents_rate_limited', 'lock_skip') or reason.startswith('backend_missing') else
                'exited_success' if code == 0 and code in cfg['allowed_exits'] else
                'exited_warning' if code in cfg['allowed_exits'] else 'failed')
            data.update(execution=execution, worker_exit_code=code, agent=safe(agent), duration_ms=duration,
                        reason=safe(reason), legacy_verification=legacy)
        data['finished_at'] = now()
        checks, deliveries = verify(data, self, reader)
        data.update(checks=checks, deliveries=deliveries, verifier_version=VERSION)
        data['source_evidence'] = source_view(data, self.db, self.receipt(aid, 'status'))
        if not data.get('failure') and any(c['status'] != 'passed' for k, c in checks.items() if not k.startswith('source:')):
            data['failure'] = dict(cause='invalid_output', phase='verification', code=65,
                backend=agent, classification_source='artifact_verifier')
            data['recovery'] = dict(action='stop', reason='artifact_repair_adapter_required')
        if any(d['status'] != 'confirmed' for d in deliveries.values()):
            if not data.get('recovery') or data['recovery']['action'] != 'stop':
                data['recovery'] = dict(action='reconcile_only', reason='delivery_unverified')
            failures = [d['failure'] for d in deliveries.values() if d.get('failure')]
            if failures:
                data['source_failure'] = failures[0]
                decision = recovery.decide(failures[0], effects='read_only')
                if decision['action'] == 'stop':
                    data['recovery'] = decision
        if data.get('legacy_verification') in ('failed', 'unavailable'):
            data['checks']['legacy'] = dict(status=data['legacy_verification'], reason='additional_verifier_failed')
        candidate = derive(cfg, data['execution'], data['checks'], deliveries, data['approval'],
                           noop=self.ended_quiet(data))
        data['candidate_outcome'] = candidate
        if candidate in TERMINAL and data.get('recovery'):
            data['resolved_failure'] = dict(failure=data.pop('failure', None),
                source_failure=data.pop('source_failure', None), resolved_at=now())
            data['recovery'] = dict(action='stop', reason='recovery_verified', resolved=True)
        data['overall'] = 'unverified' if cfg['mode'] == 'shadow' else candidate
        if not self.commit(aid, data):
            return dict(self.get(aid), overall='unverified', candidate_outcome='blocked',
                        reason='stale_verification_ignored', discarded=True)
        return data


def disclosed_sources(content):
    """Check a visible disclosure line, not its substantive prose quality."""
    visible = re.sub(r'<!--.*?-->', '', content, flags=re.S)
    visible = re.sub(r'```.*?```', '', visible, flags=re.S)
    return sorted(set(re.findall(r'^Source coverage: ([A-Za-z0-9_.:-]+) '
        r'(?:partial|unavailable|not_checked|unknown|stale|conflicted); impact: [^\n;]+; '
        # The skill allows "a timezone-qualified historical timestamp"; workers
        # write either ISO 8601 or "2026-10-09 07:15". Accept both.
        r'last verified: (?:unknown|[0-9T:.+Z-]+|'
        r'[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}(?::[0-9]{2})? [A-Z]{2,5})\.?\s*$',
        visible, re.M)))


def source_context(data, status_receipt=None):
    cfg = data['contract']
    if cfg['adapter'] == 'morning_pulse':
        try:
            artifact = digest((VAULT / f"Inbox/Daily Briefs/Daily Brief {data['occurrence_date']}.md").read_bytes())
        except OSError:
            artifact = None
    elif cfg['adapter'] in ('task_helper', 'status_output') and status_receipt:
        artifact = digest(json.dumps([part['sha256'] for part in status_receipt['parts']], sort_keys=True))
    else:
        artifact = data.get('artifact_hash')
    required = {key: dict(spec, scope_hash=evidence.scope_hash(dict(
        job=data['job'], occurrence=data['occurrence_id'], key=key, scope=spec['scope'])))
        for key, spec in source_requirements(cfg).items()}
    return dict(schema_version=1, run_id=data['run_id'], artifact_hash=artifact, sources=required)


def source_view(data, db, status_receipt=None, instant=None):
    """Current source facts at exact output/scope; old success remains history only."""
    context = source_context(data, status_receipt)
    requirements = context['sources']
    if not requirements:
        return dict(schema_version=1, status='not_required', sources={}, required_missing=[], optional_missing=[])
    disclosed = set((status_receipt or {}).get('disclosed_sources', []))
    if data['contract']['adapter'] == 'morning_pulse':
        try:
            disclosed = set(disclosed_sources((VAULT / f"Inbox/Daily Briefs/Daily Brief {data['occurrence_date']}.md").read_text()))
        except (OSError, UnicodeError):
            disclosed = set()
    try:
        raw = [dict(json.loads(row[0]), artifact_hash=row[1]) for row in
            db.execute('SELECT data,artifact_hash FROM evidence_observations WHERE attempt=? ORDER BY id', (data['attempt_id'],))]
        if any(set(row) != {'key', 'evidence', 'disclosed', 'artifact_hash'} or
                not isinstance(row['key'], str) or not isinstance(row['evidence'], dict) or
                type(row['disclosed']) is not bool for row in raw):
            raise ValueError('evidence_store_invalid')
    except (sqlite3.Error, ValueError, TypeError):
        raw = []
    views = {}
    for key, spec in requirements.items():
        candidates = [row for row in raw if row['key'] == key]
        selected = None
        latest_time = None
        for row in candidates:
            checked = evidence.timestamp(row['evidence'].get('checked_at'))
            valid_time = checked is not None and checked <= (instant or dt.datetime.now(dt.timezone.utc))
            if selected is None or not valid_time or latest_time is None or checked >= latest_time:
                if selected and valid_time and checked == latest_time and row['evidence'] != selected['evidence']:
                    row = dict(row, evidence=dict(row['evidence'], finding='conflicted', value=None, reason='same_time_conflict'))
                selected = row
                if valid_time:
                    latest_time = checked
        value = evidence.normalize(selected['evidence'] if selected else {}, now=instant, max_age_seconds=spec['max_age_seconds'])
        value['applicability'] = 'required' if spec['required'] else 'optional'
        def matches(row, item):
            return (row is not None and row['artifact_hash'] == context['artifact_hash'] and
                item['artifact_hash'] == context['artifact_hash'] and item['source'] == spec['source'] and
                item['account'] == spec['account'] and item['scope_hash'] == spec['scope_hash'])
        bound = matches(selected, value)
        # Reconstruct history from stored verified observations even when a failed
        # adapter omits its last value. Never treat that history as the new finding.
        prior = []
        for row in candidates:
            checked = evidence.timestamp(row['evidence'].get('checked_at'))
            if checked is None or checked > (instant or dt.datetime.now(dt.timezone.utc)):
                continue
            historical = evidence.verdict(row['evidence'], now=checked, max_age_seconds=spec['max_age_seconds'])
            if historical['usable'] and matches(row, historical['evidence']):
                prior.append(historical['evidence'])
        if value['finding'] == 'conflicted':
            cutoff = evidence.timestamp(value['checked_at'])
            prior = [item for item in prior if cutoff and evidence.timestamp(item['checked_at']) < cutoff]
        history = evidence.latest(prior, now=max((evidence.timestamp(item['checked_at']) for item in prior), default=instant))
        history = [item for item in history if item['finding'] in ('present', 'absent')]
        may_restore_history = (value['read_status'] != 'ok' or value['finding'] in ('unknown', 'conflicted') or
            evidence.verdict(value, now=instant, max_age_seconds=spec['max_age_seconds'])['usable'])
        if history and may_restore_history:
            previous = max(history, key=lambda item: evidence.timestamp(item['last_verified_at']))
            value.update(last_verified_value=previous['value'], last_verified_at=previous['last_verified_at'])
            value = evidence.normalize(value, now=instant, max_age_seconds=spec['max_age_seconds'])
        result = evidence.verdict(value, now=instant, max_age_seconds=spec['max_age_seconds'])
        views[key] = dict(evidence=value, usable=bound and result['usable'],
                          reason=result['reason'] if bound else 'source_scope_or_artifact_unbound',
                          disclosed=bool(selected and selected['disclosed'] and key in disclosed), required=spec['required'])
    for key, spec in requirements.items():
        dependency = views.get(spec.get('not_required_if_absent'))
        if dependency and dependency['usable'] and dependency['evidence']['finding'] == 'absent':
            views[key].update(usable=True, required=False, reason='policy_not_required_for_verified_empty_queue')
            views[key]['evidence']['applicability'] = 'not_required'
    required_missing = [key for key, row in views.items() if row['required'] and not row['usable']]
    optional_missing = [key for key, row in views.items() if not row['required'] and not row['usable']]
    return dict(schema_version=1, status='unavailable' if required_missing else 'partial' if optional_missing else 'complete',
                sources=views, required_missing=required_missing, optional_missing=optional_missing)


def bounded(command, timeout=45, env=None):
    """Deadline covers descendants; never leave a verifier/credential helper running."""
    p = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         start_new_session=True, env=env)
    try:
        out, _ = p.communicate(timeout=timeout)
        return p.returncode, out
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        p.communicate()
        return 124, ''


def read_message(destination, message_id, timeout=45):
    if timeout <= 0:
        return dict(schema_version=1, status='unavailable', value=None,
            failure=dict(cause='transient_transport', phase='read', code=124, dependency='discord'))
    rc, out = bounded([sys.executable, str(VAULT / 'x_System/Skills/utilities/api/discord-api/scripts/fetch_messages.py'),
        '--channel-id', destination, '--message-id', message_id, '--job-verification-result',
        '--timeout-seconds', str(min(timeout, 45))], timeout=min(timeout, 45))
    try:
        value = json.loads(out)
        if (isinstance(value, dict) and value.get('schema_version') == 1 and
                value.get('status') in ('ok', 'absent', 'unavailable') and
                (not rc or value['status'] == 'unavailable')):
            status, failure = value['status'], value.get('failure')
            if status == 'ok' and isinstance(value.get('value'), dict) and failure is None:
                message = value['value']
                if (message.get('id') == message_id and message.get('channel_id') == destination and
                        isinstance(message.get('content'), str) and isinstance(message.get('author'), dict) and
                        isinstance(message.get('timestamp'), str) and 'absent' not in message):
                    return value
            if status == 'absent' and value.get('value') is None and failure is None:
                return value
            if (status == 'unavailable' and isinstance(failure, dict) and
                    {'cause', 'phase', 'code', 'dependency'} <= failure.keys() and
                    isinstance(failure.get('cause'), str) and failure['cause'] in recovery.CAUSES and
                    failure.get('phase') == 'read' and failure.get('dependency') == 'discord' and
                    (failure.get('code') is None or type(failure.get('code')) is int)):
                clean = {k: failure[k] for k in ('cause', 'phase', 'code', 'dependency')}
                delay = failure.get('retry_after_seconds')
                if delay is not None:
                    if type(delay) not in (int, float) or not math.isfinite(delay) or delay < 0:
                        raise ValueError('source_timing_invalid')
                    clean['retry_after_seconds'] = delay
                return dict(schema_version=1, status='unavailable', value=None, failure=clean)
    except (ValueError, TypeError):
        pass
    return dict(schema_version=1, status='unavailable', value=None,
        failure=dict(cause='transient_transport' if rc == 124 else 'unknown', phase='read',
                     code=rc, dependency='discord'))


def verify_delivery(data, spec, receipt, checks, reader):
    result = dict(status='uncertain', reason='receipt_missing', destination=spec['destination'], ids=[])
    if not receipt:
        return result
    if receipt['occurrence_id'] != data['occurrence_id'] or receipt['run_id'] != data['run_id'] or receipt['destination'] != spec['destination']:
        return dict(result, status='failed', reason='receipt_identity_mismatch')
    output = checks.get(spec['output'], {})
    if spec.get('artifact') and (output.get('status') != 'passed' or output.get('sha256') != receipt.get('artifact_sha256')):
        return dict(result, status='failed', reason='artifact_version_mismatch')
    confirmed = 0
    for index, part in enumerate(receipt['parts']):
        if not part['id']:
            continue
        message = reader(spec['destination'], part['id'])
        if isinstance(message, dict) and message.get('schema_version') == 1:
            if message['status'] == 'unavailable':
                return dict(result, status='uncertain', reason='source_unavailable', failure=message.get('failure'))
            message = {'absent': True} if message['status'] == 'absent' else message.get('value')
        if not isinstance(message, dict):
            return dict(result, status='uncertain', reason='source_unavailable')
        if message.get('absent'):
            return dict(result, status='pending', reason='message_absent_no_resend')
        author = message.get('author') or {}
        if not isinstance(author, dict) or not isinstance(message.get('content'), str):
            return dict(result, status='uncertain', reason='source_malformed')
        if (message.get('id') != part['id'] or message.get('channel_id') != spec['destination'] or
                author.get('id') != part['author_id'] or not author.get('bot') or
                not discord_content_matches(message.get('content', ''), part['sha256'])):
            return dict(result, status='failed', reason='message_mismatch')
        try:
            timestamp = evidence.timestamp(message['timestamp'])
            if timestamp is None or timestamp > dt.datetime.now(dt.timezone.utc):
                return dict(result, status='uncertain', reason='message_timestamp_invalid')
            if timestamp < dt.datetime.fromisoformat(data['started_at']):
                return dict(result, status='failed', reason='message_predates_attempt')
        except (KeyError, ValueError, TypeError):
            return dict(result, status='uncertain', reason='message_timestamp_invalid')
        if index == len(receipt['parts']) - 1 and receipt.get('components_sha256'):
            if components_digest(message.get('components')) != receipt['components_sha256']:
                return dict(result, status='failed', reason='message_components_mismatch')
        confirmed += 1
        result['ids'].append(part['id'])
    if confirmed == len(receipt['parts']) and confirmed:
        return dict(result, status='confirmed', reason='all_parts_read_back')
    return dict(result, status='partial' if confirmed else 'uncertain', reason='parts_unconfirmed')


def verify(data, ledger, reader=None):
    cfg, aid = data['contract'], data['attempt_id']
    checks, deliveries = {}, {}
    quiet = cfg['adapter'] == 'status_output' and ledger.ended_quiet(data)
    if cfg['adapter'] == 'morning_pulse':
        checks['brief'] = brief_facts(VAULT, data['occurrence_date'], data['run_id'], data['mode'])
    elif cfg['adapter'] in ('task_helper', 'status_output'):
        receipt = ledger.receipt(aid, 'status')
        checks['status'] = dict(status='passed' if receipt or quiet else 'failed',
            reason='status_receipt' if receipt else 'quiet_no_news' if quiet else 'status_missing')
    else:
        checks['contract'] = dict(status='unavailable', reason='verifier_missing')
    for output in cfg['outputs']:
        checks.setdefault(output, dict(status='unavailable', reason='output_adapter_missing'))
    coverage = source_view(data, ledger.db, ledger.receipt(aid, 'status'))
    for key, value in coverage['sources'].items():
        warning = not value['usable'] and not value['required'] and value['disclosed']
        checks['source:' + key] = dict(status='passed' if value['usable'] or warning else 'unavailable',
            reason=value['reason'], warning=warning)
    # Bound the total separately from each source read. No HTTP inside a transaction.
    deadline = time.monotonic() + cfg.get('verify_timeout_seconds', 120)
    def limited(dest, mid):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return None
        if reader:
            return reader(dest, mid)
        if not recovery_policy(cfg)['read_retries']:
            return read_message(dest, mid, timeout=remaining)
        while remaining > 0:
            claim = ledger.claim_read(aid, 'discord:' + dest + ':' + mid, min(remaining, 45))
            if not claim['allowed']:
                return dict(schema_version=1, status='unavailable', value=None,
                    failure=claim.get('failure') or dict(cause='budget_exhausted' if claim['reason'] == 'read_budget_exhausted' else 'state_unavailable',
                        phase='read', code=74, dependency='discord', reason=claim['reason']))
            started = time.monotonic()
            result = read_message(dest, mid, timeout=claim['timeout'])
            if not ledger.finish_read(claim, result, time.monotonic() - started):
                return dict(schema_version=1, status='unavailable', value=None,
                    failure=dict(cause='state_unavailable', phase='read', code=74, dependency='discord', reason='late_read_discarded'))
            if result['status'] != 'unavailable':
                return result
            decision = recovery.decide(result['failure'], effects='read_only')
            if decision['action'] not in ('retry_read', 'defer'):
                return result
            operation = json.loads(ledger.db.execute('SELECT data FROM recovery_operations WHERE id=?', (claim['key'],)).fetchone()[0])
            delay = max(0, operation['next_eligible_at'] - time.time())
            remaining = min(deadline - time.monotonic(), operation['deadline'] - time.time())
            if (operation['count'] >= recovery_policy(cfg)['read_max_attempts'] or
                    delay >= remaining or remaining <= 0):
                return result
            # No transaction during backoff. The next claim arbitrates concurrent verifiers.
            time.sleep(delay)
            remaining = deadline - time.monotonic()
        return None
    for spec in [] if quiet else cfg['deliveries']:
        receipt = ledger.receipt(aid, spec['output'])
        result = verify_delivery(data, spec, receipt, checks, limited)
        # The read budget is durable per message (3 reads inside one
        # 60-second window from the first claim). The runner's own verifier spends
        # it and confirms every part; a later catch-up reconcile then cannot read
        # again and used to downgrade an already source-confirmed delivery to
        # "uncertain / budget_exhausted", which posted a false "Recovery
        # incomplete: budget_exhausted" alert on subsequent catch-up reconciles.
        # Keep the earlier confirmation for this exact attempt, receipt and
        # artifact; any other read outcome (absent, mismatch, auth) still wins.
        prior = (data.get('deliveries') or {}).get(spec['output']) or {}
        if (result.get('status') != 'confirmed' and receipt and
                (result.get('failure') or {}).get('reason') == 'read_budget_exhausted' and
                prior.get('status') == 'confirmed' and prior.get('destination') == spec['destination'] and
                prior.get('ids') == [part['id'] for part in receipt['parts'] if part['id']]):
            result = dict(prior, reason='confirmed_earlier_read_budget_spent')
        deliveries[spec['output']] = result
    # Detect edits during source verification, not only before it.
    if cfg['adapter'] == 'morning_pulse' and checks['brief'].get('status') == 'passed':
        after = brief_facts(VAULT, data['occurrence_date'], data['run_id'], data['mode'])
        if after != checks['brief']:
            checks['brief'] = dict(status='failed', reason='artifact_changed_during_verification')
    after_sources = source_view(data, ledger.db, ledger.receipt(aid, 'status'))
    if after_sources != coverage:
        checks['source:concurrent'] = dict(status='unavailable', reason='evidence_changed_during_verification')
    return checks, deliveries


def summaries(directory=STATE_DIR, registry=REGISTRY, owner=None):
    """Read committed facts without creating state. Enumerate expected jobs, even missing."""
    path = Path(directory) / 'job-outcomes.sqlite3'
    attempts, operations, error, db = [], [], None, None
    try:
        db = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=15)
        db.execute('PRAGMA busy_timeout=15000')
        attempts = [json.loads(r[0]) for r in db.execute('SELECT data FROM attempts ORDER BY rowid')]
        # Older completion databases have no recovery table. Its absence means
        # no recovery observations, without creating/migrating state in a reader.
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='recovery_operations'").fetchone():
            operations = [dict(occurrence=r[0], **json.loads(r[1])) for r in db.execute('SELECT occurrence,data FROM recovery_operations')]
    except (sqlite3.Error, OSError, ValueError):
        error = 'state_unavailable'
    report = []
    for job, cfg in contracts(registry).items():
        if owner and cfg['owner'] != owner:
            continue
        rows = [r for r in attempts if r['job'] == job and r.get('reason') != 'lock_skip' and r['mode'] == 'normal']
        latest = dict(rows[-1]) if rows else {}
        coverage = dict(status='unavailable', sources={}, required_missing=list(source_requirements(cfg)), optional_missing=[])
        if latest and db:
            try:
                receipt = db.execute('SELECT data FROM receipts WHERE attempt=? AND output=?', (latest['attempt_id'], 'status')).fetchone()
                current = dict(latest, contract=cfg)
                coverage = source_view(current, db, json.loads(receipt[0]) if receipt else None)
            except (sqlite3.Error, ValueError, TypeError, KeyError):
                error = 'state_unavailable'
            if coverage['required_missing'] or any(not coverage['sources'][key]['disclosed'] for key in coverage['optional_missing']):
                latest.update(candidate_outcome='blocked', overall='unverified' if cfg['mode'] == 'shadow' else 'blocked')
            elif coverage['optional_missing'] and latest.get('candidate_outcome') in COMPLETE:
                latest.update(candidate_outcome='complete_with_warnings',
                    overall='unverified' if cfg['mode'] == 'shadow' else 'complete_with_warnings')
        if latest.get('execution') == 'running' and recovery.owner_status(latest.get('owner', {})) == 'dead':
            latest.update(execution='interrupted', overall='blocked', candidate_outcome='blocked')
        def last(predicate, field):
            values = [r[field] for r in rows if predicate(r) and r.get(field)]
            return max(values) if values else None
        previous_complete = [r['historical_verified_outcome']['verified_at'] for r in rows
            if r.get('historical_verified_outcome', {}).get('rollout') == 'enforced' and
            r['historical_verified_outcome'].get('outcome') in COMPLETE and r['historical_verified_outcome'].get('verified_at')]
        current_complete = last(lambda r: r['overall'] in COMPLETE, 'finished_at')
        if current_complete:
            previous_complete.append(current_complete)
        report.append(dict(job=job, owner=cfg['owner'], cadence_hours=cfg['cadence_hours'],
            last_attempt_at=latest.get('started_at'), last_execution_at=last(lambda r: r['execution'] in ('exited_success', 'exited_warning', 'failed', 'interrupted'), 'finished_at'),
            last_verified_complete_at=max(previous_complete) if previous_complete else None,
            last_verified_noop_at=last(lambda r: r['overall'] == 'verified_noop', 'finished_at'),
            outcome=latest.get('overall', 'missing'), candidate_outcome=latest.get('candidate_outcome'),
            execution=latest.get('execution'), deliveries=latest.get('deliveries', {}), error=error,
            failure=latest.get('failure'), source_failure=latest.get('source_failure'), recovery=latest.get('recovery'),
            source_evidence=coverage,
            recovery_operations=[dict(kind=o.get('kind'), count=o.get('count'), spent_seconds=o.get('spent'),
                deadline=o.get('deadline'), next_eligible_at=o.get('next_eligible_at'), status=o.get('status'),
                blocked=o.get('blocked')) for o in operations if o['occurrence'] == latest.get('occurrence_id')],
            occurrence_id=latest.get('occurrence_id'), rollout=cfg['mode'], adapter=cfg['adapter']))
    if db:
        db.close()
    return report


def readiness(ledger):
    """One latest attempt per occurrence; current source evidence can invalidate it."""
    report = []
    for job, cfg in contracts(ledger.registry).items():
        if cfg['adapter'] == 'unverified':
            continue
        rows = [json.loads(row[0]) for row in ledger.db.execute('''SELECT a.data FROM occurrences o
            JOIN attempts a ON a.id=o.latest WHERE o.job=?''', (job,))]
        observed = set()
        for row in rows:
            # Readiness is historical evidence of a successful occurrence at its
            # verification time. Current health still uses current freshness.
            # Later observations invalidate candidate_outcome until reverified.
            verified_at = evidence.timestamp(row.get('finished_at'))
            coverage = source_view(row, ledger.db, ledger.receipt(row['attempt_id'], 'status'), instant=verified_at)
            sources_valid = not coverage['required_missing'] and not any(
                not coverage['sources'][key]['disclosed'] for key in coverage['optional_missing'])
            if (verified_at is not None and verified_at <= dt.datetime.now(dt.timezone.utc) and
                    row['trigger'] == 'scheduled' and row.get('candidate_outcome') in TERMINAL and sources_valid and
                    row.get('contract_sha256') == digest(json.dumps(cfg, sort_keys=True))):
                observed.add(row['occurrence_id'])
        report.append(dict(job=job, observed_scheduled_occurrences=len(observed), required=3,
            observations_ready=len(observed) >= 3, inventory_verified=cfg.get('inventory') == 'verified',
            enforcement_ready=False, reason='operator_review_and_host_inventory_required'))
    return report


def health_status(row, instant=None):
    """Fresh execution and complete delivery are separate claims."""
    instant = instant or dt.datetime.now(dt.timezone.utc)
    if row.get('error'):
        return 'WARN', 'completion state unavailable; prior heartbeat is not proof'
    if not row.get('last_attempt_at'):
        return 'WARN', 'expected job has no attempt record; schedule ownership needs verification'
    try:
        age = (instant - dt.datetime.fromisoformat(row['last_attempt_at'])).total_seconds() / 3600
    except (ValueError, TypeError):
        return 'WARN', 'invalid attempt timestamp'
    if age < 0:
        return 'WARN', 'attempt timestamp is in the future'
    if age > row['cadence_hours']:
        return 'ISSUE', f'scheduler stale: last attempt {age:.1f}h ago'
    if row.get('execution') == 'interrupted':
        return 'ISSUE', 'worker interrupted; reconcile evidence before retry'
    if row.get('execution') == 'running':
        return ('ISSUE', 'attempt still running beyond verification window') if age > 3 else ('WARN', 'attempt running; completion pending')
    if row.get('source_evidence', {}).get('required_missing'):
        return 'ISSUE', 'required source evidence unavailable; delivered output does not establish complete information'
    if row.get('recovery') and not row['recovery'].get('resolved'):
        failure = row.get('source_failure') or row.get('failure') or {}
        reads = [o for o in row.get('recovery_operations', []) if o.get('kind') == 'read']
        detail = ''
        if reads:
            detail = '; read attempts=' + str(sum(o['count'] for o in reads))
            delays = [o['next_eligible_at'] for o in reads if o.get('next_eligible_at')]
            if delays:
                detail += '; earliest eligibility=' + dt.datetime.fromtimestamp(max(delays), dt.timezone.utc).isoformat()
        return 'ISSUE', f"{failure.get('cause', 'unverified')}; recovery={row['recovery']['action']}: {row['recovery']['reason']}" + detail
    if row.get('rollout') == 'shadow' and row.get('adapter') == 'unverified' and row.get('execution') != 'failed':
        return 'WARN', 'execution observed; source verifier not yet implemented'
    if row.get('candidate_outcome') in ('incomplete', 'blocked', 'awaiting_approval'):
        return 'ISSUE', f"latest attempt {row['candidate_outcome']}; execution freshness does not prove delivery"
    if row.get('source_evidence', {}).get('optional_missing'):
        return 'WARN', 'optional source evidence incomplete; inspect disclosure and delivery separately'
    if row.get('outcome') not in TERMINAL:
        return 'WARN', 'execution observed; completion unverified during rollout'
    return 'OK', 'latest occurrence source-verified'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='cmd', required=True)
    b = sub.add_parser('begin'); b.add_argument('job'); b.add_argument('--date'); b.add_argument('--mode', default='normal')
    b.add_argument('--trigger', choices=['manual', 'scheduled', 'catch-up'], default='manual'); b.add_argument('--pid', type=int); b.add_argument('--skipped', action='store_true')
    f = sub.add_parser('finish'); f.add_argument('attempt'); f.add_argument('--code', type=int, required=True); f.add_argument('--agent', default='none'); f.add_argument('--duration', type=int, default=0)
    f.add_argument('--reason', default='worker_exit'); f.add_argument('--legacy', choices=['passed', 'failed', 'unavailable', 'not_run'], default='not_run')
    f.add_argument('--alert', choices=['not_required', 'sent', 'failed', 'unavailable'], default='not_required')
    a = sub.add_parser('alert'); a.add_argument('attempt'); a.add_argument('status', choices=['sent', 'failed', 'unavailable'])
    r = sub.add_parser('reconcile'); r.add_argument('job'); r.add_argument('--date')
    rd = sub.add_parser('recovery'); rd.add_argument('job'); rd.add_argument('--date')
    rp = sub.add_parser('resume-projection'); rp.add_argument('attempt')
    notice = sub.add_parser('notify-recovery'); notice.add_argument('job'); notice.add_argument('--date')
    ws = sub.add_parser('worker-start'); ws.add_argument('attempt'); ws.add_argument('backend')
    wr = sub.add_parser('worker-refused'); wr.add_argument('attempt'); wr.add_argument('backend'); wr.add_argument('--evidence', default='zero_effect_transcript')
    fail = sub.add_parser('failure'); fail.add_argument('attempt'); fail.add_argument('--code', type=int, required=True)
    fail.add_argument('--backend', default='none'); fail.add_argument('--stderr-file'); fail.add_argument('--watchdog', action='store_true')
    qs = sub.add_parser('quota-status'); qs.add_argument('backend', choices=['codex', 'claude', 'cursor', 'agy'])
    qr = sub.add_parser('quota-result'); qr.add_argument('backend', choices=['codex', 'claude', 'cursor', 'agy']); qr.add_argument('--code', type=int, required=True); qr.add_argument('--stderr-file')
    v = sub.add_parser('brief'); v.add_argument('date', nargs='?'); v.add_argument('--run-id'); v.add_argument('--mode')
    s = sub.add_parser('summary'); s.add_argument('--owner')
    sub.add_parser('readiness')
    ec = sub.add_parser('evidence-context'); ec.add_argument('attempt')
    ev = sub.add_parser('evidence'); ev.add_argument('attempt'); ev.add_argument('--file', type=Path, required=True)
    pr = sub.add_parser('prune'); pr.add_argument('--keep-days', type=int, default=30); pr.add_argument('--vacuum', action='store_true')
    t = sub.add_parser('retry-safety'); t.add_argument('job')
    args = parser.parse_args()
    try:
        if args.cmd == 'brief':
            value = brief_facts(VAULT, args.date or dt.datetime.now(ZoneInfo(_owner_settings.time_zone())).date().isoformat(), args.run_id, args.mode)
            print(json.dumps(value)); return 0 if value['status'] == 'passed' else 1
        if args.cmd == 'summary':
            print(json.dumps(summaries(owner=args.owner), indent=2)); return 0
        def stderr_text():
            path = getattr(args, 'stderr_file', None)
            if not path:
                return ''
            with open(path, 'rb') as handle:
                handle.seek(0, os.SEEK_END)
                handle.seek(max(0, handle.tell() - 65536))
                return handle.read(65536).decode('utf-8', errors='replace')
        if args.cmd == 'quota-status':
            print(json.dumps(legacy_quota_status(STATE_DIR / 'agent-quota.json', args.backend))); return 0
        if args.cmd == 'quota-result':
            failure = recovery.classify_failure(args.code, backend=args.backend, stderr=stderr_text())
            update_legacy_quota(STATE_DIR / 'agent-quota.json', args.backend, None if args.code == 0 else failure)
            print(json.dumps(failure)); return 0
        ledger = Ledger(require_existing=args.cmd in ('reconcile', 'recovery', 'retry-safety', 'worker-start', 'worker-refused', 'failure', 'resume-projection', 'notify-recovery', 'evidence-context', 'evidence'))
        if args.cmd == 'begin':
            print(json.dumps(ledger.begin(args.job, args.date, args.mode, args.trigger, args.pid, args.skipped)))
        elif args.cmd == 'finish':
            with ledger.db:
                ledger.event(args.attempt, 'alert', args.alert)
            print(json.dumps(ledger.finish(args.attempt, args.code, args.agent, args.duration, args.reason, args.legacy)))
        elif args.cmd == 'alert':
            with ledger.db:
                ledger.event(args.attempt, 'alert', args.status)
        elif args.cmd == 'worker-start':
            print(json.dumps(ledger.worker_start(args.attempt, args.backend)))
        elif args.cmd == 'worker-refused':
            print(json.dumps(ledger.worker_refused(args.attempt, args.backend, args.evidence)))
        elif args.cmd == 'failure':
            print(json.dumps(ledger.record_failure(args.attempt, args.code, args.backend, stderr_text(), watchdog=args.watchdog)))
        elif args.cmd == 'notify-recovery':
            print(json.dumps(ledger.notify_recovery(args.job, args.date)))
        elif args.cmd == 'recovery':
            print(json.dumps(ledger.recovery_disposition(args.job, args.date)))
        elif args.cmd == 'resume-projection':
            print(json.dumps(ledger.resume_projection(args.attempt)))
        elif args.cmd == 'reconcile':
            value = ledger.reconcile(args.job, args.date)
            print(json.dumps(value)); return 0 if value.get('recovery_complete') else 3
        elif args.cmd == 'retry-safety':
            value = ledger.recovery_disposition(args.job)
            print(json.dumps(value)); return 0 if value['action'] in ('retry_unstarted', 'retry_partial') else 3
        elif args.cmd == 'readiness':
            print(json.dumps(readiness(ledger), indent=2))
        elif args.cmd == 'evidence-context':
            print(json.dumps(ledger.evidence_context(args.attempt), sort_keys=True))
        elif args.cmd == 'evidence':
            if not args.file.is_file() or args.file.stat().st_size > 262144:
                raise ValueError('evidence_input_unavailable')
            print(json.dumps(ledger.record_evidence(args.attempt, json.loads(args.file.read_text())), sort_keys=True))
        elif args.cmd == 'prune':
            print(json.dumps(ledger.prune(keep_days=args.keep_days, vacuum=args.vacuum), sort_keys=True))
        return 0
    except (sqlite3.Error, OSError, ValueError, KeyError) as exc:
        # Never echo raw DB/transport payloads or exception strings into health metadata.
        print(json.dumps(dict(outcome='blocked', reason='state_or_contract_unavailable', error_type=type(exc).__name__)), file=sys.stderr)
        return 74


if __name__ == '__main__':
    sys.exit(main())

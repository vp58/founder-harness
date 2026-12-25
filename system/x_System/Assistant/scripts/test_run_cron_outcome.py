#!/usr/bin/env python3
"""Hermetic runner integration tests: copied code, fake workers, no real services."""
import json
import os
from pathlib import Path
import shlex
import shutil
import signal
import sqlite3
import subprocess
import tempfile
import time
import unittest

SOURCE = Path(__file__).resolve().parent


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='outcome-runner-tests-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.vault = self.root / 'vault'
        self.scripts = self.vault / 'x_System/Assistant/scripts'
        self.scripts.mkdir(parents=True)
        for name in ('agent_quota.py', 'run-cron.sh', 'job_outcome.py', 'job_recovery.py', 'evidence_result.py'):
            shutil.copyfile(SOURCE / name, self.scripts / name)
        for name in ('Scripts/owner_settings.py', 'Skills/triage/reference/validate_daily_brief.py'):
            (self.vault / 'x_System' / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(SOURCE.parents[1] / name, self.vault / 'x_System' / name)
        (self.scripts / 'codex_allowance.py').write_text("def is_blocked(**kwargs): return False, {}\n")
        self.router = self.scripts.parent / 'router/route.py'
        self.router.parent.mkdir()
        self.router.write_text("import os\nassert os.environ['ROUTER_BACKGROUND'] == '1'\n"
                               "print(os.environ.get('CANDIDATES', 'codex claude'))\n")
        self.runner = self.scripts / 'run-cron.sh'
        self.home = self.root / 'home'
        self.state = self.home / '.local/state/harness'
        self.state.mkdir(parents=True)
        self.logs = self.vault / 'x_System/Assistant/logs'
        self.env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=str(self.home),
                        LANG='en_US.UTF-8', PIN_AGENT='claude', JOB_TIMEOUT_SECS='20',
                        JOB_VERIFY_TIMEOUT_SECS='3')
        self.shell(self.scripts / 'check-auth-health.sh', 'exit 0')
        self.shell(self.vault / 'x_System/Scripts/export-mcp-env.sh', ':')
        self.sender = self.vault / 'x_System/Scripts/notify.py'
        self.sender.parent.mkdir(parents=True, exist_ok=True)
        self.sender.write_text('import pathlib,os\np=pathlib.Path(os.environ["HOME"])/"alerts"\np.open("a").write("alert\\n")\n')
        # The fallback reader must fail loudly if a fixture accidentally asks for a live read.
        (self.sender.parent / 'fetch_messages.py').write_text('raise RuntimeError("fixture has no network")\n')
        self.worker = self.root / 'worker.sh'
        self.shell(self.worker, 'exit 0')
        self.shell(self.scripts / 'agents/claude.sh', 'exec ' + shlex.quote(str(self.worker)))
        self.shell(self.scripts / 'agents/codex.sh', 'exec ' + shlex.quote(str(self.worker)))
        self.verifier = self.root / 'verify.sh'
        self.count = self.root / 'verify-count'
        self.shell(self.verifier, 'echo called >> ' + shlex.quote(str(self.count)) + '\nexit 0')
        self.configure()

    def shell(self, path, body):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('#!/bin/bash\n' + body + '\n')
        path.chmod(0o700)

    def configure(self, mode='enforced'):
        cfg = dict(mode=mode, owner='test', cadence_hours=24, occurrence='daily',
                   allowed_exits=[0, 3], adapter='morning_pulse', outputs=['brief'],
                   deliveries=[], approval='not_required', allow_noop=False, inventory='verified')
        (self.scripts / 'job-contracts.json').write_text(json.dumps(dict(schema_version=1, jobs={'morning-pulse': cfg})))

    def run_job(self, prompt='EXEC true', env=None):
        return subprocess.run(['/bin/bash', str(self.runner), 'morning-pulse', prompt],
                              env={**self.env, **(env or {})}, cwd=self.vault,
                              capture_output=True, text=True, timeout=30)

    def records(self):
        path = self.logs / 'agent-runs.jsonl'
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def attempts(self):
        db = sqlite3.connect(self.state / 'job-outcomes.sqlite3')
        try:
            return [json.loads(row[0]) for row in db.execute('SELECT data FROM attempts ORDER BY rowid')]
        finally:
            db.close()

    def assert_no_success(self):
        self.assertFalse((self.state / 'morning-pulse.last-success.json').exists())

    def test_direct_zero_missing_artifact_enforced(self):
        result = self.run_job()
        self.assertEqual(result.returncode, 65, result.stderr)
        self.assertEqual(self.records()[-1]['outcome'], 'incomplete')
        self.assert_no_success()

    def test_shadow_preserves_worker_exit_but_never_success_heartbeat(self):
        self.configure('shadow')
        self.assertEqual(self.run_job().returncode, 0)
        record = self.records()[-1]
        self.assertEqual(record['outcome'], 'unverified')
        self.assertEqual(record['candidate_outcome'], 'incomplete')
        self.assert_no_success()

    def test_agent_matches_direct_missing_artifact(self):
        result = self.run_job('Perform fixture task')
        self.assertEqual(result.returncode, 65, result.stderr)
        record = self.records()[-1]
        self.assertEqual(record['agent'], 'claude')
        self.assertEqual(record['outcome'], 'incomplete')
        self.assert_no_success()

    def test_legacy_verifier_once_cannot_bypass_required_contract(self):
        result = self.run_job(env={'JOB_VERIFY_CMD': str(self.verifier)})
        self.assertEqual(result.returncode, 65, result.stderr)
        self.assertEqual(self.count.read_text().splitlines(), ['called'])
        self.assertEqual(self.records()[-1]['legacy_verification'], 'passed')
        self.assert_no_success()

    def test_warning_three_still_runs_required_legacy_verifier(self):
        result = self.run_job('EXEC exit 3', {'JOB_VERIFY_CMD': str(self.verifier)})
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.count.read_text().splitlines(), ['called'])
        self.assertEqual(self.records()[-1]['worker_exit_code'], 3)
        self.assertNotIn(self.records()[-1]['outcome'], ('complete', 'complete_with_warnings'))
        self.assert_no_success()

    def test_worker_error_is_recorded(self):
        result = self.run_job('EXEC exit 7')
        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertEqual(self.records()[-1]['worker_exit_code'], 7)
        self.assertEqual(self.records()[-1]['execution'], 'failed')
        self.assert_no_success()

    def test_timeout_is_recorded(self):
        result = self.run_job('EXEC sleep 20', {'JOB_TIMEOUT_SECS': '1'})
        self.assertEqual(result.returncode, 124, result.stderr)
        self.assertEqual(self.records()[-1]['execution'], 'interrupted')
        self.assert_no_success()

    def test_missing_backend_is_not_success(self):
        (self.scripts / 'agents/claude.sh').unlink()
        result = self.run_job('Perform fixture task')
        self.assertEqual(result.returncode, 69, result.stderr)
        self.assertNotIn(self.records()[-1]['outcome'], ('complete', 'complete_with_warnings'))
        self.assert_no_success()

    def quota(self):
        # Simulate no route until the fixture's quota state is removed.
        self.router.write_text("from pathlib import Path\n"
                               "if not (Path.home()/'.local/state/harness/agent-quota.json').exists(): print('codex claude')\n")
        value = dict(rate_limited=True, rate_limit_until='2099-01-01T00:00:00Z', consecutive_extensions=0)
        (self.state / 'agent-quota.json').write_text(json.dumps(dict(claude=value, codex=value)))

    def test_quota_skips_agent_but_direct_exec_still_runs(self):
        self.quota()
        result = self.run_job('Perform fixture task')
        self.assertEqual(result.returncode, 78, result.stderr)
        self.assertEqual(self.records()[-1]['execution'], 'skipped')
        marker = self.root / 'worker-ran'
        result = self.run_job('EXEC touch ' + shlex.quote(str(marker)))
        self.assertTrue(marker.exists(), result.stderr)
        self.assertEqual(self.records()[-1]['agent'], 'direct')
        self.assert_no_success()

    def test_lock_skip_records_attempt_without_releasing_other_lock(self):
        lock = self.state / 'morning-pulse.lock.d'
        lock.mkdir()
        (lock / 'pid').write_text(str(os.getpid()))
        result = self.run_job()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(lock.exists())
        self.assertEqual(self.attempts()[-1]['execution'], 'skipped')
        self.assert_no_success()

    def test_sigterm_records_interruption_and_releases_lock(self):
        started = self.root / 'started'
        self.shell(self.worker, 'touch ' + shlex.quote(str(started)) + '\nsleep 20')
        proc = subprocess.Popen(['/bin/bash', str(self.runner), 'morning-pulse', 'fixture task'],
                                env=self.env, cwd=self.vault, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, start_new_session=True)
        try:
            deadline = time.monotonic() + 10
            while not started.exists() and proc.poll() is None and time.monotonic() < deadline:
                time.sleep(.05)
            self.assertTrue(started.exists())
            proc.send_signal(signal.SIGTERM)
            _, err = proc.communicate(timeout=15)
            self.assertEqual(proc.returncode, 143, err)
            self.assertEqual(self.attempts()[-1]['execution'], 'interrupted')
            self.assertFalse((self.state / 'morning-pulse.lock.d').exists())
            self.assert_no_success()
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.communicate()

    def test_jsonl_keeps_legacy_fields_and_explicit_outcome(self):
        self.run_job()
        record = self.records()[-1]
        for key in ('ts', 'job', 'agent', 'exit_code', 'duration_ms', 'reason', 'outcome', 'attempt_id'):
            self.assertIn(key, record)
        self.assertEqual(record['exit_code'], 0)
        self.assertEqual(record['reason'], 'execution_only')

    def valid_artifact_worker(self, code=0):
        writer = self.root / 'write-fixture.py'
        writer.write_text('''import os, pathlib
vault = pathlib.Path(__file__).parent / 'vault'
day = os.environ['JOB_OCCURRENCE_DATE']
brief = vault / f'Inbox/Daily Briefs/Daily Brief {day}.md'
brief.parent.mkdir(parents=True, exist_ok=True)
brief.write_text(f'---\\ndate: {day}\\n---\\n\\n# Daily Brief {day}\\n\\n## Today\\n**Today:** book the pallets, because the shop runs out\\n')
''')
        self.shell(self.worker, '/usr/bin/python3 ' + shlex.quote(str(writer)) + f'\nexit {code}')

    def test_valid_artifact_success_direct_and_agent(self):
        # These are independent entrypoint cases, each with its own occurrence.
        registry = self.scripts / 'job-contracts.json'
        config = json.loads(registry.read_text())
        config['jobs']['morning-pulse']['occurrence'] = 'attempt'
        registry.write_text(json.dumps(config))
        self.valid_artifact_worker()
        for prompt in ['EXEC ' + shlex.quote(str(self.worker)), 'fixture task']:
            with self.subTest(prompt=prompt):
                result = self.run_job(prompt)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.records()[-1]['outcome'], 'complete')
                stamp = json.loads((self.state / 'morning-pulse.last-success.json').read_text())
                self.assertEqual(stamp['attempt_id'], self.records()[-1]['attempt_id'])

    # Change gate: job-gate.d/<job> runs before
    # any lock, admission or model call. 10 skips, 0 runs, anything else fails open.
    def gate(self, check_rc):
        self.gate_log = self.root / 'gate-calls'
        self.shell(self.scripts / 'job-gate.d/morning-pulse',
                   'echo "$1" >> ' + shlex.quote(str(self.gate_log)) + '\n'
                   '[ "$1" = check ] && { echo "gate says"; exit ' + str(check_rc) + '; }\nexit 0')

    def gate_calls(self):
        return self.gate_log.read_text().split() if self.gate_log.exists() else []

    def test_gate_skip_runs_no_worker_and_records_nothing(self):
        self.gate(10)
        marker = self.root / 'worker-ran'
        self.shell(self.worker, 'touch ' + shlex.quote(str(marker)))
        result = self.run_job('fixture task')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(marker.exists())
        self.assertEqual(self.records(), [])
        self.assertEqual(self.gate_calls(), ['check'])
        self.assertIn('skipped by change gate', (self.logs / 'morning-pulse.log').read_text())

    def test_gate_run_records_after_verified_success(self):
        registry = self.scripts / 'job-contracts.json'
        config = json.loads(registry.read_text())
        config['jobs']['morning-pulse']['occurrence'] = 'attempt'
        registry.write_text(json.dumps(config))
        self.valid_artifact_worker()
        self.gate(0)
        result = self.run_job('fixture task')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.gate_calls(), ['check', 'record'])

    def test_gate_failed_run_does_not_record(self):
        self.gate(0)
        self.shell(self.worker, 'exit 7')
        result = self.run_job('fixture task')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.gate_calls(), ['check'])

    def test_gate_error_fails_open_and_alerts(self):
        self.gate(3)
        marker = self.root / 'worker-ran'
        self.shell(self.worker, 'touch ' + shlex.quote(str(marker)))
        self.run_job('fixture task')
        self.assertTrue(marker.exists())
        self.assertTrue((self.home / 'alerts').exists())

    def test_gate_never_applies_to_exec_jobs(self):
        self.gate(10)
        self.run_job('EXEC true')
        self.assertEqual(self.gate_calls(), [])

    def test_valid_warning_agent_does_not_report_hard_error(self):
        self.valid_artifact_worker(3)
        result = self.run_job('fixture task', {'JOB_VERIFY_CMD': str(self.verifier)})
        self.assertEqual(result.returncode, 3, result.stderr)
        self.assertEqual(self.records()[-1]['outcome'], 'complete_with_warnings')
        self.assertEqual(self.count.read_text().splitlines(), ['called'])
        self.assertFalse((self.home / 'alerts').exists(), 'Allowed warning exit must not send a hard-error alert')


    CODEX_QUOTA = ("OpenAI Codex v0.155.1\n--------\nmodel: gpt-5.6-sol\nsession id: 01a0\n--------\n"
                   "user\nprompt\nhook: UserPromptSubmit\nhook: UserPromptSubmit Completed\n"
                   "ERROR: You\u2019ve hit your usage limit. Try again at Oct 3rd, 2099 1:00 PM.\n")

    def codex_fixture(self, stderr_text):
        shutil.copyfile(SOURCE / 'agent_quota.py', self.scripts / 'agent_quota.py')
        err = self.root / 'codex-err.txt'
        err.write_text(stderr_text)
        self.shell(self.scripts / 'agents/codex.sh', 'cat ' + shlex.quote(str(err)) + ' >&2\nexit 1')

    def test_codex_quota_refusal_falls_back_to_claude_in_same_run(self):
        # Regression: curly-apostrophe codex quota refusal must not fail scheduled jobs.
        self.valid_artifact_worker()
        self.codex_fixture(self.CODEX_QUOTA)
        result = self.run_job('fixture task', {'PIN_AGENT': ''})
        self.assertEqual(result.returncode, 0, result.stderr)
        record = self.records()[-1]
        self.assertEqual((record['agent'], record['outcome']), ('claude', 'complete'))
        attempt = self.attempts()[-1]
        self.assertEqual([r['backend'] for r in attempt['refused_workers']], ['codex'])
        quota = json.loads((self.state / 'agent-quota.json').read_text())
        self.assertTrue(quota['codex']['rate_limited'])
        self.assertFalse((self.home / 'alerts').exists(), 'quota fallback that succeeded must not alert')

    def test_codex_that_acted_is_not_replayed(self):
        self.valid_artifact_worker()
        self.codex_fixture(self.CODEX_QUOTA.replace('hook: UserPromptSubmit Completed\n',
                                                    "hook: UserPromptSubmit Completed\nexec\n/bin/zsh -lc post\n"))
        result = self.run_job('fixture task', {'PIN_AGENT': ''})
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.records()[-1]['agent'], 'codex')
        self.assert_no_success()

    def test_codex_zero_effect_error_falls_back_and_warns(self):
        self.valid_artifact_worker()
        self.codex_fixture(self.CODEX_QUOTA.replace('You\u2019ve hit your usage limit', 'stream disconnected'))
        result = self.run_job('fixture task', {'PIN_AGENT': ''})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.records()[-1]['agent'], 'claude')
        self.assertEqual((self.home / 'alerts').read_text().splitlines(), ['alert'])
        quota = json.loads((self.state / 'agent-quota.json').read_text()) if (self.state / 'agent-quota.json').exists() else {}
        self.assertFalse(quota.get('codex', {}).get('rate_limited', False))

    def test_prefer_codex_falls_back_when_codex_parked(self):
        # Regression: a job hard-pinned codex when codex was
        # parked on its weekly quota, and the run skipped (78) with claude eligible.
        self.valid_artifact_worker()
        parked = dict(rate_limited=True, rate_limit_until='2099-01-01T00:00:00Z', consecutive_extensions=0)
        (self.state / 'agent-quota.json').write_text(json.dumps(dict(codex=parked, claude=dict(rate_limited=False))))
        pinned = self.run_job('fixture task', {'PIN_AGENT': 'codex'})
        self.assertEqual(pinned.returncode, 78, pinned.stderr)
        result = self.run_job('fixture task', {'PIN_AGENT': '', 'PREFER_AGENT': 'codex'})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.records()[-1]['agent'], 'claude')

    def test_invalid_prefer_agent_is_rejected(self):
        result = self.run_job('fixture task', {'PIN_AGENT': '', 'PREFER_AGENT': '../x'})
        self.assertEqual(result.returncode, 64)

    @unittest.skipUnless((SOURCE / 'agents/cursor.sh').is_file(), 'the cursor launcher is not part of this package')
    def test_logout_at_cursor_dispatch_releases_start_for_claude(self):
        self.valid_artifact_worker()
        shutil.copy2(SOURCE / 'agents/cursor.sh', self.scripts / 'agents/cursor.sh')
        cursor = self.root / 'fake-cursor'
        self.shell(cursor, 'if [ "$1" = status ]; then echo "signed out"; exit 1; fi\ntouch "$HOME/acted"')
        result = self.run_job('fixture', dict(PIN_AGENT='', CURSOR_BIN=str(cursor), CANDIDATES='cursor claude'))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.home / 'acted').exists())
        self.assertEqual(self.attempts()[-1]['refused_workers'][0]['backend'], 'cursor')
        self.assertEqual(self.records()[-1]['agent'], 'claude')
        self.assertEqual(self.records()[-1]['outcome'], 'complete')

    @unittest.skipUnless((SOURCE / 'agents/codex.sh').is_file(), 'the codex launcher is not part of this package')
    def test_final_refusal_is_recoverable_without_replaying_an_acted_worker(self):
        self.valid_artifact_worker()
        shutil.copy2(SOURCE / 'agents/codex.sh', self.scripts / 'agents/codex.sh')
        # The profile disappears between worker-order and dispatch.
        self.router.write_text("import sys\nif '--codex-home' in sys.argv: sys.exit(78)\nprint('codex claude')\n")
        result = self.run_job('fixture', dict(PIN_AGENT='codex'))
        self.assertEqual(result.returncode, 78, result.stderr)
        self.assertIs(self.attempts()[-1]['worker_started'], False)
        self.assert_no_success()
        self.assertEqual(self.run_job('fixture').returncode, 0)
        self.assertEqual(self.records()[-1]['outcome'], 'complete')

    def test_post_dispatch_exit_78_and_receipt_prose_are_not_proof(self):
        self.valid_artifact_worker()
        self.shell(self.scripts / 'agents/codex.sh', "echo codex:78:refused >&2; exit 78")
        result = self.run_job('fixture', dict(PIN_AGENT=''))
        self.assertEqual(result.returncode, 78)
        self.assertIs(self.attempts()[-1]['worker_started'], True)
        self.assert_no_success()

    @unittest.skipUnless((SOURCE / 'agents/claude.sh').is_file(), 'the claude launcher is not part of this package')
    def test_claude_backend_disables_background_tasks(self):
        # Regression: scheduled claude -p runs previously ended
        # their turn on a background task, exited 0, and never posted. The
        # backend must make every Agent and Bash call block inside the one turn.
        text = (SOURCE / 'agents/claude.sh').read_text()
        self.assertIn('export CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1', text)
        # The first model call is now RUN_MODEL "${PRIMARY_MODEL}" (was RUN_MODEL opus).
        first_call = text.index('\n  RUN_MODEL ')
        self.assertLess(text.index('export CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1'), first_call)

if __name__ == '__main__':
    unittest.main()

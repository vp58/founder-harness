#!/usr/bin/env python3
"""Run the existing sync engine for explicitly enrolled private repositories."""
from __future__ import annotations
import concurrent.futures
import datetime
import fcntl
import json
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import sys

VAULT = Path(__file__).resolve().parents[2]
CONFIG = VAULT / 'x_System/Assistant/repo-sync.json'
ENGINE = VAULT / 'x_System/Scripts/vault-sync.sh'
SECRET = re.compile(rb'(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{35,}|-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----)')


def run(args, cwd, env, timeout=35):
    return subprocess.run(args, cwd=cwd, env=env, capture_output=True, timeout=timeout)


def run_net(args, cwd, env, timeout=35, attempts=3):
    """Retry network Git calls to handle transient SSH failures."""
    import time
    for attempt in range(attempts):
        try:
            result = run(args, cwd, env, timeout)
        except subprocess.TimeoutExpired:
            result = None
        if result is not None and result.returncode == 0:
            return result
        time.sleep(3 * (attempt + 1))
    return result if result is not None else subprocess.CompletedProcess(args, 124, b'', b'')


NEW_FILE_LIMIT = 5 * 1024 * 1024
# An already-tracked plain-text file (a growing .jsonl/.log) may exceed the new-file
# limit up to GitHub's 50 MB warning size. Once a tracked triage
# log crossed 5 MB and stalled vault sync.
TRACKED_TEXT_LIMIT = 50 * 1024 * 1024


def in_repo_relative_symlink(root, p):
    """A relative symlink whose target stays inside the repository is safe to sync:
    git records only the link text. Video workers routinely link a vertical cut's
    assets to the horizontal cut's folder (../x/assets); blocking those stalled the
    whole vault sync until someone committed them by hand.
    Absolute links and links that climb out of the repository still need review."""
    try:
        target = os.readlink(p)
    except OSError:
        return False
    if not target or os.path.isabs(target):
        return False
    root_abs = os.path.abspath(root)
    resolved = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(p)), target))
    return resolved != root_abs and resolved.startswith(root_abs + os.sep)


def pending_gate(root, env):
    """Never silently add binaries, large files, symlinks or obvious credentials.
    Returns '<reason>: <path>' so the #errors alert names the file to act on."""
    paths, untracked = set(), set()
    for args in (['diff', '--name-only', '-z'], ['diff', '--cached', '--name-only', '-z'],
                 ['ls-files', '--others', '--exclude-standard', '-z']):
        result = run(['git', *args], root, env)
        if result.returncode:
            return 'pending_file_inventory_failed'
        found = {p for p in result.stdout.split(b'\0') if p}
        paths.update(found)
        if args[0] == 'ls-files':
            untracked = found
    for raw in paths:
        p = root / os.fsdecode(raw)
        name = os.fsdecode(raw)
        if p.is_symlink():
            if in_repo_relative_symlink(root, p):
                continue  # git stores only the relative path text; no content enters the repo
            return 'symlink_requires_review: ' + name
        if not p.exists():
            continue
        if not p.is_file():
            return 'large_file_requires_cloud_asset_storage: ' + name
        size = p.stat().st_size
        limit = NEW_FILE_LIMIT if raw in untracked else TRACKED_TEXT_LIMIT
        if size > limit:
            return 'large_file_requires_cloud_asset_storage: ' + name
        data = p.read_bytes()
        if b'\0' in data or p.suffix.lower() in {'.mp4', '.mov', '.zip', '.pdf', '.png', '.jpg', '.jpeg', '.webp', '.pyc'}:
            return 'binary_requires_cloud_asset_storage: ' + name
        if size > NEW_FILE_LIMIT:
            print('warning: tracked text file over 5 MB, rotate it: ' + name, file=sys.stderr)
        if p.name == '.env' or p.suffix.lower() in {'.pem', '.p12', '.pfx'} or SECRET.search(data):
            return 'credential_material_requires_review: ' + name
    return None


HOST = socket.gethostname().split('.')[0]
ALERT_AFTER_FAILED_CYCLES = 5          # about five minutes of consecutive failure
ALERT_REPEAT_SECONDS = 3600            # then at most one alert an hour while it persists


def effective(entry):
    """Apply a per-host override: host_modes maps a short hostname to a mode."""
    mode = entry.get('host_modes', {}).get(HOST)
    return {**entry, 'mode': mode} if mode else entry


def sync_one(entry):
    entry = effective(entry)
    root = Path.home() / entry['path']
    row = {'path': entry['path'], 'repository': entry['repository'], 'branch': entry['branch']}
    try:
        if entry.get('mode') == 'skip':
            return {**row, 'status': 'skipped', 'reason': 'not_enrolled_on_this_host'}
        if entry.get('mode') == 'follow':
            return follow_one(entry, root, row)
        if entry.get('mode') != 'sync':
            return {**row, 'status': 'pending', 'reason': entry.get('reason', 'not_enrolled')}
        if not re.fullmatch(r'your-github-user/[A-Za-z0-9_.-]+', entry['repository']):
            return {**row, 'status': 'pending', 'reason': 'not_an_enrolled_personal_repository'}
        if not root.is_dir() or not (root / '.git').is_dir():
            return {**row, 'status': 'pending', 'reason': 'checkout_missing_or_worktree_requires_review'}
        env = {'HOME': str(Path.home()), 'PATH': '/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin',
               'GH_PROMPT_DISABLED': '1', 'GIT_TERMINAL_PROMPT': '0',
               'GIT_SSH_COMMAND': 'ssh -o BatchMode=yes -o ConnectTimeout=10 -o ServerAliveInterval=15 -o ServerAliveCountMax=2'}
        reason = pending_gate(root, env)
        if reason:
            return {**row, 'status': 'pending', 'reason': reason}
        # Use the already-authorized existing GitHub login, only in child memory.
        auth = run(['/opt/homebrew/bin/gh', 'auth', 'token', '--hostname', 'github.com', '--user', 'your-github-user'], root, env, 10)
        if auth.returncode or not auth.stdout.strip():
            return {**row, 'status': 'failed', 'reason': 'github_account_unavailable'}
        env['GH_TOKEN'] = auth.stdout.decode().strip()
        slug = entry['repository'].replace('/', '-')
        log_name = 'vault-sync.log' if entry['repository'] == 'your-github-user/harness' else slug + '-sync.log'
        env.update(HARNESS_SYNC_ROOT=str(root), HARNESS_SYNC_REPO=entry['repository'],
                   HARNESS_SYNC_BRANCH=entry['branch'],
                   HARNESS_SYNC_LOG=str(VAULT / 'x_System/Assistant/logs' / log_name))
        process = subprocess.Popen(['/bin/bash', str(ENGINE)], cwd=root, env=env,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            rc = process.wait(timeout=240)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
            return {**row, 'status': 'failed', 'reason': 'sync_timeout_work_preserved'}
        if rc:
            if rc == 75:
                return {**row, 'status': 'failed', 'reason': 'sync_busy'}
            # Quote the engine's own CRITICAL line (names conflicting or overlapping
            # files) so the #errors alert says what to fix, not just "check the log".
            detail = ''
            try:
                with open(env['HARNESS_SYNC_LOG'], 'rb') as fh:
                    fh.seek(max(0, os.path.getsize(env['HARNESS_SYNC_LOG']) - 20000))
                    lines = [l for l in fh.read().decode('utf-8', 'replace').splitlines() if 'CRITICAL:' in l]
                detail = lines[-1].split('CRITICAL:', 1)[1].strip()[:300] if lines else ''
            except OSError:
                pass
            return {**row, 'status': 'failed', 'reason': 'sync_failed: ' + detail if detail else 'sync_failed_check_repository_log'}
        head = run(['git', 'rev-parse', 'HEAD'], root, env)
        if head.returncode:
            return {**row, 'status': 'failed', 'reason': 'local_head_unavailable'}
        remote = run_net(['git', 'ls-remote', '--exit-code', 'origin', 'refs/heads/' + entry['branch']], root, env)
        if remote.returncode or not remote.stdout.split() or remote.stdout.split()[0] != head.stdout.strip():
            return {**row, 'status': 'failed', 'reason': 'cloud_readback_mismatch_or_unavailable'}
        return {**row, 'status': 'verified', 'commit': head.stdout.decode().strip()}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {**row, 'status': 'failed', 'reason': 'sync_operation_unavailable'}


def follow_one(entry, root, row):
    """Refresh a reviewed checkout without ever publishing to its upstream."""
    allowed = {'your-github-user/discoparty', 'remotion-dev/skills', 'AbubakrChan/product-launch-motion',
               'AKCodez/promo-video-skill', 'your-github-user/owner-pages',
               'EveryInc/product-launch-video', 'Vincentwei1021/video-shotcraft',
               'AgriciDaniel/claude-seo', 'pchalasani/claude-code-tools',
               'hesreallyhim/awesome-claude-code', 'ComposioHQ/awesome-claude-skills',
               'VoltAgent/awesome-agent-skills', 'AgriciDaniel/claude-ads',
               'anthropics/claude-code-security-review', 'alirezarezvani/claude-skills'}
    if entry['repository'] not in allowed or not (root / '.git').exists():
        return {**row, 'status': 'pending', 'reason': 'follow_checkout_not_enrolled'}
    env = {'HOME': str(Path.home()), 'PATH': '/opt/homebrew/bin:/usr/bin:/bin',
           'GIT_TERMINAL_PROMPT': '0',
           'GIT_SSH_COMMAND': 'ssh -o BatchMode=yes -o ConnectTimeout=10 -o ServerAliveInterval=15 -o ServerAliveCountMax=2'}
    remote = run(['git', 'remote', 'get-url', 'origin'], root, env)
    expected = entry['repository']
    if remote.returncode or remote.stdout.decode().strip() not in {
        'https://github.com/' + expected + '.git', 'git@github.com:' + expected + '.git'}:
        return {**row, 'status': 'pending', 'reason': 'follow_remote_mismatch'}
    fetched = run_net(['git', '-c', 'credential.helper=', 'fetch', '--all', '--prune'], root, env, 60)
    if fetched.returncode:
        return {**row, 'status': 'failed', 'reason': 'public_upstream_fetch_failed'}
    status = run(['git', 'status', '--porcelain'], root, env)
    branch = run(['git', 'branch', '--show-current'], root, env)
    expected_local_branch = '' if entry.get('detached') else entry['branch']
    if status.returncode or branch.returncode or status.stdout.strip() or branch.stdout.decode().strip() != expected_local_branch:
        return {**row, 'status': 'pending', 'reason': 'local_edits_or_branch_need_preservation'}
    merged = run(['git', 'merge', '--ff-only', '--no-stat', 'origin/' + entry['branch']], root, env)
    if merged.returncode:
        return {**row, 'status': 'pending', 'reason': 'local_commits_need_reconciliation'}
    after = run(['git', 'status', '--porcelain'], root, env)
    if after.returncode or after.stdout.strip():
        return {**row, 'status': 'pending', 'reason': 'upstream_update_left_local_changes'}
    head = run(['git', 'rev-parse', 'HEAD'], root, env)
    remote_head = run_net(['git', '-c', 'credential.helper=', 'ls-remote', '--exit-code', 'origin',
                           'refs/heads/' + entry['branch']], root, env)
    if head.returncode or remote_head.returncode or not remote_head.stdout.split() or remote_head.stdout.split()[0] != head.stdout.strip():
        return {**row, 'status': 'failed', 'reason': 'public_upstream_readback_failed'}
    return {**row, 'status': 'verified', 'commit': head.stdout.decode().strip(), 'publication': 'never_push_upstream'}


def main():
    state = Path.home() / '.local/state/harness'
    state.mkdir(parents=True, exist_ok=True)
    with (state / 'repo-sync.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print('Repository sync already running; no new verification.', file=sys.stderr)
            return 75
        config = json.loads(CONFIG.read_text())
        entries = config['repositories']
        vault_entry = next(e for e in entries if e['repository'] == 'your-github-user/harness')
        others = [e for e in entries if e is not vault_entry]
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            rows = list(pool.map(sync_one, others))
        # Host-specific evidence travels in the shared vault; it never executes commands.
        host = re.sub(r'[^a-zA-Z0-9_.-]', '_', socket.gethostname())
        report = {'schema': 1, 'host': host, 'checked_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  'scope': 'configured repositories on this host only', 'repositories': rows}
        directory = VAULT / 'x_System/Assistant/github-sync'
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / (host + '.json')
        temporary = target.with_suffix('.json.tmp')
        temporary.write_text(json.dumps(report, indent=2) + '\n')
        temporary.replace(target)
        # Sync the vault last so this report reaches GitHub in the same cycle.
        rows.append(sync_one(vault_entry))
        for row in rows:
            print(row['path'] + ' (' + row['repository'] + '): ' + row['status'] + ' ' + row.get('reason', row.get('commit', '')))
        # Pending and skipped rows are expected configuration states and are listed in
        # the host report. A cycle fails only if something enrolled failed or the vault
        # itself did not verify. One transient miss is not an incident: exit nonzero
        # (so run-cron.sh alerts #errors) only after several consecutive failed cycles,
        # then at most hourly while it persists.
        failed = [r for r in rows if r['status'] == 'failed']
        if rows[-1]['status'] != 'verified' and rows[-1] not in failed:
            failed.append(rows[-1])
        health_path = state / 'repo-sync-health.json'
        try:
            health = json.loads(health_path.read_text())
        except (OSError, ValueError):
            health = {}
        now = datetime.datetime.now(datetime.timezone.utc).timestamp()
        if not failed:
            health = {'consecutive_failed_cycles': 0, 'last_alert': health.get('last_alert', 0), 'last_ok': now}
            health_path.write_text(json.dumps(health))
            return 0
        streak = health.get('consecutive_failed_cycles', 0) + 1
        health.update(consecutive_failed_cycles=streak, last_failed=now,
                      failing=[r['path'] + ': ' + r.get('reason', r['status']) for r in failed])
        alert = streak >= ALERT_AFTER_FAILED_CYCLES and now - health.get('last_alert', 0) >= ALERT_REPEAT_SECONDS
        if alert:
            health['last_alert'] = now
        health_path.write_text(json.dumps(health))
        print('failing for %d consecutive cycles: %s' % (streak, '; '.join(health['failing'])), file=sys.stderr)
        return 1 if alert else 0


if __name__ == '__main__':
    raise SystemExit(main())

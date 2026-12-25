#!/usr/bin/env python3
"""de_daily.py: one YourProduct Everywhere remake a day, for the next use case in the sheet.
  launch          (LaunchAgent) claim the next Queued row and start one detached worker. Does nothing while config enabled=false.
  worker --row N  (internal) run the build agent; the row never stays on Building.
  peek            show the next row, change nothing.
  enable --code NN   switch the daily job on; refuses unless Owner's redeemed code lists it.
  autopublish --code NN   let checked videos publish by themselves; refuses unless their redeemed code lists it."""
import argparse, datetime as dt, fcntl, json, os, subprocess, sys
from pathlib import Path
from de_common import CFG_PATH, SKILL, VAULT, cfg, redeemed, rows, setcells
STATE = Path.home() / '.local/state/harness/product-everywhere-daily'
SEND = VAULT / 'x_System/Scripts/notify.py'
SWITCH_LINE = 'Switch on: product-everywhere-daily'
AUTO_LINE = 'Publish by itself: product-everywhere-daily'
RATE = ('rate limit', 'usage limit', 'limit reached', 'overloaded', '429')


def say(channel, text):
    subprocess.run(['python3', str(SEND), '--channel-id', channel, '--message', text], check=False)


def pick(all_rows, opener_ready):
    ok = {'Queued'} | ({'Needs new opening'} if opener_ready else set())
    todo = sorted((r for r in all_rows if r[1]['Status'].strip() in ok), key=lambda r: int(r[1]['Queue #']))
    return (todo[0] if todo else None), len(todo)


def alive(pid):
    try:
        os.kill(int(pid), 0); return True
    except (OSError, ValueError, TypeError):
        return False


def launch():
    c = cfg()
    if not c['enabled']:
        print('switched off: waiting for Owner'); return 0
    STATE.mkdir(parents=True, exist_ok=True)
    lock = open(STATE / 'launch.lock', 'w')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print('another launch is running'); return 0
    cur, today = STATE / 'current.json', dt.date.today().isoformat()
    if cur.exists() and alive(json.loads(cur.read_text()).get('pid')):
        print('a worker is still running'); return 0
    if (STATE / f'{today}.launched').exists():
        print('already launched today'); return 0
    _, rs = rows()
    for n, r in rs:                      # no worker is alive, so a Building row was orphaned
        if r['Status'] == 'Building':
            setcells(n, Status='Queued'); r['Status'] = 'Queued'
    nxt, left = pick(rs, c['opener_ready'])
    if not nxt:
        say(c['errors'], 'YourProduct Everywhere daily video: no use case is left in the queue.')
        return 0
    if left <= c['low_queue_warning'] and not c['opener_ready']:
        say(c['errors'], f'YourProduct Everywhere daily video: {left} use cases left before the new opening card is needed (skill product-everywhere-daily, "Opening card").')
    n, r = nxt
    setcells(n, **{'Status': 'Building', 'Built date': today})
    log = open(STATE / f"{today}-{r['Slug']}.log", 'a')
    p = subprocess.Popen([sys.executable, __file__, 'worker', '--row', str(n)], stdout=log, stderr=subprocess.STDOUT,
                         cwd=str(VAULT), start_new_session=True)
    cur.write_text(json.dumps({'pid': p.pid, 'row': n, 'slug': r['Slug']})); (STATE / f'{today}.launched').write_text(str(p.pid))
    print(f"launched {r['Slug']} (row {n}), pid {p.pid}"); return 0


def worker(n):
    c = cfg(); r = dict(rows()[1])[n]; slug = r['Slug']
    prompt = (SKILL / 'worker_prompt.md').read_text()
    for k, v in {'SLUG': slug, 'USECASE': r['Use case'], 'PAGE': r['Page URL'], 'KEYWORD': r['Keyword'], 'NOTES': r.get('Notes', '').strip() or 'none', 'ROW': str(n),
                 'THREAD': c['thread'], 'ERRORS': c['errors'], 'SKILL': str(SKILL)}.items():
        prompt = prompt.replace('{{' + k + '}}', v)
    sys.path[:0] = [str(VAULT / 'x_System/Skills/marketing/create/video/_contracts/scripts'), str(VAULT / 'x_System/Assistant/router')]
    import ai_account, route
    why = 'no Claude subscription login was free'
    pin = os.environ.get('DE_PROFILE')  # set by de_loop.py: one login, picked from its live usage
    chain = ([None if pin == 'default' else os.path.expanduser(pin)] if pin else ai_account.video_chain('company'))
    for prof in chain:
        log = STATE / f'{slug}.{ai_account.account_id(prof)}.log'
        with open(log, 'w') as f:
            p = subprocess.Popen(['claude', '-p', '--model', route.model_for('claude') or 'opus'],
                                 stdin=subprocess.PIPE, stdout=f, stderr=subprocess.STDOUT, cwd=str(VAULT),
                                 env=ai_account.env_for(prof, dict(os.environ, ROUTER_BACKGROUND='1')), start_new_session=True)
            try:
                p.communicate(prompt.encode(), timeout=c['timeout_sec']); why = f'the worker ended with exit {p.returncode}'
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, 15); why = f"the worker hit the {c['timeout_sec'] // 60} minute limit"; break
        tail = log.read_text(errors='ignore')[-3000:]
        if p.returncode and any(k in tail.lower() for k in RATE):
            ai_account.note_limit(prof, tail, 'product-everywhere-daily'); why = 'every Claude login hit its limit'; continue
        break
    if dict(rows()[1])[n]['Status'] == 'Building':
        waiting = 'login' in why
        setcells(n, Status='Queued' if waiting else 'Failed', Notes=f'{dt.date.today()}: {why}')
        say(c['errors'], f"YourProduct Everywhere daily video for {r['Use case']} did not finish: {why}. " +
            ('It stays in the queue for tomorrow.' if waiting else 'To retry, set its Status to Queued in the sheet.'))
    (STATE / 'current.json').unlink(missing_ok=True)
    return 0


def enable(code):
    if not redeemed(code, SWITCH_LINE):
        raise SystemExit('refused: that code was not redeemed for switching this job on')
    c = cfg(); c['enabled'] = True; CFG_PATH.write_text(json.dumps(c, indent=2) + '\n')
    print('switched on. Now install launchd/com.harness.product-everywhere-daily.plist (SKILL.md, "Switching on")')


def autopublish(code):
    if not redeemed(code, AUTO_LINE):
        raise SystemExit('refused: that code was not redeemed for publishing by itself')
    c = cfg(); c['auto_publish'] = True; CFG_PATH.write_text(json.dumps(c, indent=2) + '\n')
    print('new videos now publish by themselves once every check passes')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['launch', 'worker', 'peek', 'enable', 'autopublish']); ap.add_argument('--row', type=int); ap.add_argument('--code')
    a = ap.parse_args()
    if a.cmd == 'peek':
        print(pick(rows()[1], cfg()['opener_ready']))
    elif a.cmd in ('enable', 'autopublish'):
        {'enable': enable, 'autopublish': autopublish}[a.cmd](a.code)
    else:
        sys.exit(worker(a.row) if a.cmd == 'worker' else launch())

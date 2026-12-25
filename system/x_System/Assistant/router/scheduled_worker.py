"""Subscription admission for scheduled jobs with engine-specific CLI options."""
import os
from pathlib import Path

import route


def codex_env(job, scope, *, headroom=100, base=None):
    """Select a full cron worker, not a public or isolated brief profile.

    Re-run at each dispatch, including a retry with a different model. An
    inherited CODEX_HOME, stale snapshot or missing guard cannot grant access.
    """
    if Path(route.REGISTRY).resolve() != Path(__file__).with_name('accounts.yaml').resolve():
        return None
    reg = route.load_registry()
    if route.disabled(reg) or scope not in ('personal', 'company') or not 0 < headroom <= 100:
        return None
    accounts = reg['accounts']
    choice = route.chain('cron', scope, ['coding'], reg, background=True, job=job)
    for key in choice['chain']:
        account = accounts[key]
        home = route.config_dir(account)
        allow_company_work = (scope == 'company' and account.get('scope') == 'company'
                              and 'cron' in account.get('allowed_lanes', []))
        if (account['launcher'] != 'codex' or (account.get('work_brief') and not allow_company_work)
                or account.get('public_only') or not home or route.cooling(key)):
            continue
        live = route.codex_status(account)
        usage = [w.get('used_percent') for w in live.get('windows') or []]
        if live.get('eligible') is not True or not usage or not all(
                type(v) in (int, float) and 0 <= v < headroom for v in usage):
            continue
        env = {k: v for k, v in (os.environ if base is None else base).items()
               if k not in route.STRIP_ENV}
        env.update(CODEX_HOME=home, JOB_SCOPE=scope, JOB_NAME=job, ROUTER_BACKGROUND='1')
        return env
    return None


def pinned_marketing(state, browser=False):
    """Retain the activating engine and profile. No isolated seat gets the vault."""
    reg = route.load_registry()
    if (Path(route.REGISTRY).resolve() != Path(__file__).with_name('accounts.yaml').resolve()
            or route.disabled(reg) or not state.get('set_at')):
        return None
    launcher = {'antigravity':'agy'}.get(state['engine'], state['engine'])
    folder = state.get('config_dir') or ''
    if launcher == 'codex':
        folder = folder or '~/.codex'
    keys = []
    for key in reg['lanes']['cron']:
        a = reg['accounts'][key]
        allow_company_work = (a.get('scope') == 'company' and 'cron' in a.get('allowed_lanes', []))
        if a['launcher'] != launcher or a.get('public_only') or (a.get('work_brief') and not allow_company_work):
            continue
        if launcher not in ('claude','codex') or a.get('scope') not in ('both','company'):
            continue
        if not a.get('enabled'):
            continue
        if Path(route.config_dir(a) or '~/.claude').expanduser().resolve() == Path(folder or '~/.claude').expanduser().resolve():
            keys.append(key)
    if len(keys) > 1 and launcher == 'codex':
        non_reserve = [k for k in keys if not route.reserve_rank(reg['accounts'][k])]
        if len(non_reserve) == 1:
            keys = non_reserve
    if len(keys) != 1:
        return None
    key = keys[0]
    a = reg['accounts'][key]
    if not route.reserve_rank(a):
        reg['lanes']['cron'] = keys
    # Playwright is provided over the local MCP server, not a desktop plugin.
    decision = route.chain('cron', 'company', ['mcp_local'] if browser else [], reg, background=True)
    if decision['chosen'] != key or route.cooling(key):
        return None
    if launcher == 'codex':
        if not route.codex_status(a)['eligible']:
            return None
        return key, {'CODEX_HOME':route.config_dir(a)}
    status = route.login_status(key,a,refresh=True)
    if status.get('logged_in') is not True or route._login_expired(status) or not route.signed_in(a):
        return None
    return key, {'CLAUDE_CONFIG_DIR':route.config_dir(a) or str(Path.home()/'.claude')}


def managed_text(prompt, job, model='sonnet', timeout=600):
    """Private, tool-free review. Retries are safe only for a refused text request."""
    import json
    import subprocess
    import tempfile
    import credit_meter
    reg = route.load_registry()
    if (Path(route.REGISTRY).resolve() != Path(__file__).with_name('accounts.yaml').resolve()
            or route.disabled(reg)):
        raise RuntimeError('subscription routing disabled')
    # Voice samples and harvested messages can mix business and private material.
    original = list(reg['lanes']['qa'])
    eligible = [key for key in original
        if reg['accounts'][key]['launcher'] in ('codex','claude')
        and not any(reg['accounts'][key].get(f) for f in ('work_brief','public_only','only_lane'))]
    excluded = [dict(account=k,why='requires unrestricted-scope tool-free review') for k in original if k not in eligible]
    # Only re-admit lower tiers through the router after a failed attempt.
    while eligible:
        reg['lanes']['qa'] = list(eligible)
        decision = route.chain('qa','personal',[],reg,background=True,job=job,excluded=excluded)
        if not decision['chain'] or decision['chain'][0] not in eligible:
            break
        key = decision['chain'][0]
        eligible.remove(key)
        excluded.append(dict(account=key,why='prior attempt or live recheck failed'))
        a = reg['accounts'][key]
        fresh = route.load_registry()
        if (route.disabled(fresh) or fresh['accounts'].get(key) != a or key not in fresh['lanes']['qa']
                or route.cooling(key) or a.get('scope')=='company'):
            continue
        # Preserve USER and LOGNAME so macOS Keychain lookup for Claude CLI succeeds
        # while still stripping every API key and unrelated secret from the environment.
        env = {k:os.environ[k] for k in ('HOME','TMPDIR','PATH','LANG','USER','LOGNAME') if k in os.environ}
        env['ROUTER_BACKGROUND']='1'
        claude = a['launcher']=='claude'
        if claude:
            status=route.login_status(key,a,refresh=True)
            if status.get('logged_in') is not True or route._login_expired(status) or not route.signed_in(a):
                continue
            if route.config_dir(a):
                env['CLAUDE_CONFIG_DIR']=route.config_dir(a)
            cmd=['claude','-p','--model',model,'--tools','','--no-session-persistence',
                 '--strict-mcp-config','--mcp-config',route.EMPTY_MCP,'--output-format','json']
        else:
            if not route.codex_status(a)['eligible']:
                continue
            env['CODEX_HOME']=route.config_dir(a)
            cmd=['codex','exec','--json','--ephemeral','--ignore-user-config','--skip-git-repo-check',
                 '--sandbox','read-only','--disable','shell_tool','--disable','unified_exec',
                 '--disable','apps','--disable','plugins','--disable','memories',
                 '-c','features.multi_agent=false','-c','features.multi_agent_v2=false','-']
        # Keep caller prompts out of argv, session archives and operational logs.
        text=''; usage={}; failed=False
        try:
            with tempfile.TemporaryDirectory() as cwd:
                p=subprocess.run(cmd,env=env,cwd=cwd,input=prompt,capture_output=True,text=True,timeout=timeout)
            if claude:
                response=json.loads(p.stdout)
                failed=response.get('is_error') is not False
                text=response.get('result','')
                usage=response.get('usage') or {}
                if 'cache_read_input_tokens' in usage:
                    usage['cached_input_tokens']=usage['cache_read_input_tokens']
                    usage['input_tokens']=sum(usage.get(k,0) for k in ('input_tokens','cached_input_tokens','cache_creation_input_tokens'))
            else:
                complete=False
                for line in p.stdout.splitlines():
                    event=json.loads(line)
                    item=event.get('item',{})
                    if event.get('type')=='item.completed' and item.get('type')=='agent_message':
                        text=item.get('text','')
                    if event.get('type')=='turn.completed':
                        complete=True
                        usage=event.get('usage') or {}
                    if event.get('type')=='turn.failed':
                        failed=True
                failed=failed or not complete
        except (ValueError,TypeError,OSError,subprocess.TimeoutExpired):
            route.log(route.DECISIONS,dict(event='run',job=job,served_by=key,rc=75,route_id=decision.get('route_id'),task_type='qa',result='unverified'))
            credit_meter.record(job,key,'unverified')
            continue
        success=p.returncode==0 and not failed and isinstance(text,str) and bool(text.strip())
        credit_meter.record(job,key,'ok' if success else 'failed',usage)
        route.log(route.DECISIONS,dict(event='run',job=job,served_by=key,route_id=decision.get('route_id'),empty=not bool(str(text).strip()),rc=0 if success else 1,
                                      task_type='qa',model=model if claude else 'cli-default'))
        if success:
            return text
        if route.is_limit(p.stderr) or (failed and claude and route.is_limit(str(text))):
            route.record_limit(key,'usage limit',reason=job)
    credit_meter.record(job,'none','deferred')
    raise RuntimeError('no verified subscription reviewer; hold for next run')

"""Fail-closed adapter for legacy model-specific commands; never evaluate a shell string."""
import os
from pathlib import Path
import shutil
import sys
import route


def select(engine, job, scope):
    if scope not in ('company','personal') or engine not in ('codex','claude'):
        return None
    if Path(route.REGISTRY).resolve() != Path(__file__).with_name('accounts.yaml').resolve():
        return None
    reg = route.load_registry()
    if route.disabled(reg) or os.environ.get('PIN_AGENT') not in (None,'',engine):
        return None
    needs = [n for k in ('AGENT_NEEDS','ROUTER_NEEDS') for n in os.environ.get(k,'').split(',') if n]
    if os.environ.get('AGENT_MCP_CONFIG'):
        needs.append('mcp_local')
    dec = route.chain('cron', scope, needs, reg, background=True, job=job)
    for key in dec['chain']:
        acct = reg['accounts'][key]
        if (scope != 'company' and acct.get('scope')=='company') or acct['launcher'] != engine or acct.get('public_only') or route.cooling(key):
            continue
        if acct.get('work_brief') and not (scope == 'company' and 'cron' in acct.get('allowed_lanes',[])):
            continue
        home = route.config_dir(acct)
        if engine == 'codex':
            if not home or not route.codex_status(acct).get('eligible'):
                continue
        else:
            live = route.login_status(key,acct,refresh=True)
            if live.get('logged_in') is not True or route._login_expired(live) or not route.signed_in(acct):
                continue
        env = {k:v for k,v in os.environ.items() if k not in route.STRIP_ENV and k not in
               ('CODEX_HOME','CLAUDE_CONFIG_DIR','ANTHROPIC_AUTH_TOKEN','CLAUDE_CODE_OAUTH_TOKEN',
                'ANTHROPIC_BASE_URL','OPENAI_BASE_URL','CLAUDE_CODE_USE_BEDROCK','CLAUDE_CODE_USE_VERTEX','CLAUDE_CODE_USE_FOUNDRY')}
        if home:
            env['CODEX_HOME' if engine=='codex' else 'CLAUDE_CONFIG_DIR'] = home
        env.update(ROUTER_BACKGROUND='1',JOB_SCOPE=scope,JOB_NAME=job,ROUTER_RUN_ID=dec['route_id'])
        return key,env
    return None


def main(argv):
    if len(argv)<3:
        return 78
    engine,job,*args=argv
    if not ((engine=='codex' and (args[:1]==['exec'] or args[:2]==['--no-daemon','exec']))
            or (engine=='claude' and args[:1]==['-p'])):
        return 78
    scope=os.environ.get('JOB_SCOPE','personal')
    choice=select(engine,job,scope)
    if not choice:
        print('No eligible subscription worker; deferred before dispatch.',file=sys.stderr)
        return 78
    key,env=choice
    binary=route._claude_bin() if engine=='claude' else shutil.which('codex')
    if not binary:
        return 127
    model=next((args[i+1] for i,v in enumerate(args[:-1]) if v=='--model'),'cli-default')
    route.log(route.DECISIONS,dict(event='dispatch',account=key,job=job,route_id=env['ROUTER_RUN_ID'],
                                  model=model,task_type='cron',source='legacy_worker'))
    # Preserve stdin, streaming and caller SIGTERM/timeout behavior.
    os.execve(binary,[binary,*args],env)


if __name__=='__main__':
    sys.exit(main(sys.argv[1:]))


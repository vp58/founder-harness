#!/usr/bin/env python3
"""Render the private "YourProduct Engagement on X" tracker page if owner-pages is configured.

Reads the engagement state (engagement_pull.py) plus a drafts JSON keyed by
post id, works out who Owner already answered, ranks by value and writes a
self-contained Astro page (noindex). Ticks persist on the phone via localStorage.

Usage: engagement_page.py --state S --drafts D --out <astro file>
"""
from __future__ import annotations
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs
import argparse, datetime as dt, html, json
from pathlib import Path
from zoneinfo import ZoneInfo

OWN = {'owner', 'yourproductai'}


def build(state: dict, drafts: dict) -> list[dict]:
    """Status is per post, matched by the exact post id our reply threads under.
    A reply to one of someone's posts never closes another post of theirs."""
    items = [i for i in state['items'] if not i['text'].startswith('RT @')]
    own = state.get('own_replies') or []
    own += [{'by': i['handle'].lower(), 'in_reply_to': i['in_reply_to']}
            for i in items if (i['handle'] or '').lower() in OWN and i.get('in_reply_to')]
    answered = {o['in_reply_to'] for o in own if o['by'] == 'owner'}
    product_done = {o['in_reply_to'] for o in own if o['by'] == 'yourproductai'}
    root = state['post_id']
    rows = []
    for i in items:
        h = (i['handle'] or '').lower()
        if h in OWN:
            continue
        # team replies inside other people's threads are side-chat, not engagement with the post
        if i['kind'] == 'reply' and i.get('in_reply_to') not in (None, root) and h == 'teammate':
            continue
        r = dict(i)
        r['draft'] = drafts.get(i['id'], '')
        if i['id'] in product_done:
            r['status'] = 'replied'; r['why'] = 'YourProduct replied to this post on X'
        elif i['id'] in answered:
            r['status'] = 'to reply'; r['why'] = 'Owner replied; YourProduct has not'
        else:
            r['status'] = 'to reply'; r['why'] = 'Nobody has answered yet'
        score = i.get('followers', 0) ** 0.5 + 40 * i.get('likes', 0)
        if not r['draft']:
            r['why'] += ' (no draft yet)'
        r['score'] = score
        rows.append(r)
    rows.sort(key=lambda r: (r['status'] != 'to reply', -r['score']))
    return rows


def card(r: dict) -> str:
    e = html.escape
    kind = 'Quote post' if r['kind'] == 'quote' else 'Reply'
    draft = e(r['draft']) or '<em>No draft yet</em>'
    return f'''<article class="c" data-id="{r['id']}" data-default="{e(r['status'])}">
<div class="top"><button type="button" class="box" aria-label="Mark done"></button><div><b>{e(r['name'] or '')}</b> <a href="https://x.com/{e(r['handle'])}">@{e(r['handle'])}</a><div class="m">{kind} · {r.get('followers',0):,} followers · {r.get('likes',0)} likes</div></div></div>
<p class="said">{e(r['text'])}</p>
<p class="m">{e(r['why'])} · <a href="{e(r['url'])}">Open their post</a></p>
<div class="dr"><div class="lbl">YourProduct reply</div><p class="dt">{draft}</p>
<div class="row"><button class="cp">Copy</button><select class="st"><option>to reply</option><option>replied</option><option>skip</option></select></div></div>
</article>'''


def render(state: dict, rows: list[dict]) -> str:
    now = dt.datetime.now(ZoneInfo(_owner_settings.time_zone())).strftime('%b %-d, %Y %-I:%M %p ET')
    todo = sum(1 for r in rows if r['status'] == 'to reply')
    batch = [r for r in rows if r['status'] == 'to reply']
    rest = [r for r in rows if r['status'] != 'to reply']
    body = (f'<h2 class="nb">New batch · {now} · {len(batch)} to post</h2>\n' + '\n'.join(card(r) for r in batch)
            + f'\n<h2 class="nb old">Already answered by YourProduct on X · {len(rest)}</h2>\n' + '\n'.join(card(r) for r in rest))
    return f'''---
---
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow,noarchive"><title>YourProduct Engagement on X</title>
<style>
body{{margin:0;background:#f7f5f0;color:#141414;font:15px/1.45 Inter,system-ui,sans-serif}}
main{{max-width:680px;margin:0 auto;padding:18px 14px 80px}} h1{{font-size:24px;margin:4px 0}}
.m{{color:#666;font-size:13px;margin:2px 0}} a{{color:#e2561b}}
.c{{background:#fff;border:1px solid #e4e0d8;border-radius:12px;padding:12px;margin:12px 0}}
.c.done{{opacity:.6}} .c.done .said{{text-decoration:line-through}} .top{{display:flex;gap:10px;align-items:flex-start}}
.box{{flex:none;width:30px;height:30px;border-radius:8px;border:2px solid #e2561b;background:#fff;padding:0;position:relative;cursor:pointer;-webkit-tap-highlight-color:transparent}}
.done .box{{background:#e2561b}} .done .box::after{{content:'';position:absolute;left:9px;top:3px;width:7px;height:15px;border:solid #fff;border-width:0 3px 3px 0;transform:rotate(45deg)}}
.prog{{font-weight:700;color:#e2561b;display:inline-block;margin:6px 0}}
.said{{margin:8px 0;white-space:pre-wrap}} .dr{{background:#fbf3ee;border-radius:10px;padding:10px}}
.lbl{{font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:#e2561b;font-weight:700}}
.dt{{margin:6px 0;font-size:16px}} .row{{display:flex;gap:8px}} button,select{{font:inherit;padding:8px 14px;border-radius:8px;border:1px solid #ccc;background:#fff}}
button.cp{{background:#141414;color:#fff;border:0;flex:1}} .filters button.on{{background:#141414;color:#fff}} .nb{{font-size:17px;margin:22px 0 4px;color:#e2561b}} .nb.old{{color:#666}}
</style></head><body><main>
<div class="m">Private tracker · updated {now}</div>
<h1>YourProduct Engagement on X</h1>
<p class="m">Everyone who replied to or quoted the <a href="https://x.com/{state['owner']}/status/{state['post_id']}">YourProduct launch post</a>, highest value first. Status comes from X itself: a card shows replied only when the YourProduct account answered that exact post. Copy the reply, post it from the YourProduct account, tick it. Ticked cards fold into Done at the bottom; Undo or tap them there to bring them back. {todo} to reply. {len(state.get('reposters') or [])} reposts are not listed (nothing to reply to).</p>
<div class="prog" id="progress"></div>
<section id="cards">
{body}
</section>
</main>
<script is:inline src="/tickoff-v1.js"></script>
<script is:inline>
const K='product-eng-x-';
const cards=[...document.querySelectorAll('.c')];
cards.forEach(c=>{{const s=c.querySelector('.st');s.value=localStorage.getItem(K+c.dataset.id)||c.dataset.default;c.classList.toggle('done',s.value!=='to reply');}});
const count=()=>{{const d=cards.filter(c=>c.classList.contains('done')).length;document.getElementById('progress').textContent=d+' of '+cards.length+' done';}};
const tk=TickOff({{items:cards,box:c=>c.querySelector('.box'),isDone:c=>c.classList.contains('done'),
 setDone:(c,on)=>{{const s=c.querySelector('.st');if(on&&s.value==='to reply')s.value='replied';if(!on)s.value='to reply';localStorage.setItem(K+c.dataset.id,s.value);c.classList.toggle('done',on);}},
 label:c=>'@'+c.querySelector('.top a').textContent.replace('@',''),counter:count,counterEl:document.getElementById('progress')}});
cards.forEach(c=>{{const s=c.querySelector('.st');
 s.onchange=()=>{{if(s.value==='to reply')tk.restore(c);else if(c.dataset.tkState==='done')localStorage.setItem(K+c.dataset.id,s.value);else tk.complete(c);}};
 c.querySelector('.cp').onclick=e=>{{navigator.clipboard.writeText(c.querySelector('.dt').innerText);e.target.textContent='Copied';setTimeout(()=>e.target.textContent='Copy',1200);}};}});
</script></body></html>
'''


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument('--state', required=True); p.add_argument('--drafts', required=True); p.add_argument('--out', required=True)
    a = p.parse_args()
    state = json.loads(Path(a.state).read_text())
    drafts = json.loads(Path(a.drafts).read_text()) if Path(a.drafts).exists() else {}
    rows = build(state, drafts)
    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(state, rows))
    print(json.dumps({'rows': len(rows), 'to_reply': sum(r['status'] == 'to reply' for r in rows),
                      'missing_drafts': sum(1 for r in rows if not r['draft'] and r['status'] != 'skip'),
                      'top5': [(r['handle'], r['kind'], r['why']) for r in rows[:5]]}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

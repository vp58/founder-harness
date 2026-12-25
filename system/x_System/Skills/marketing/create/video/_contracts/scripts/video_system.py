#!/usr/bin/env python3
"""Living video system: learn what Owner likes and keep the router on the best workflow.

Subcommands
  parse   --text "..."                       show how a reply is read (rating, pick, sentiment)
  record  --recipe ID --rating N --quote ".." [--video T]   add a rating by hand
  pick    --winner ID --loser ID --brief ".."               add a head-to-head result by hand
  scan    [--days 14] [--dry-run]            mine video threads for reactions to delivered videos
  rerank  [--dry-run]                        apply tier rules, write proposals and stale flags
  scout   [--dry-run]                        find new video skills, models and X workflows (Experimental)
  digest  [--post] [--channel ID]            weekly digest plus an A or B pick request
  weekly                                      scan, rerank, scout, digest --post (enable scheduled posting only with the owner's approval)
  tests-ingest --file PATH [--dry-run]       read a skill-test results file, update test status, queue A or B picks vs Production
  tests-status                               one line per tested entry
  post-pick                                   post the next queued A or B pick now, if none is open
  batch-publish                               put every open A or B pair on one page; a "1A 2B" reply records them all

State (all in the vault, small text, git tracked):
  ../../registry.json              entries, tiers, ratings, quotes, picks, candidates, proposals
  ../../feedback/feedback.jsonl    every parsed reaction, with source turn
  ../../feedback/pending-pick.json the open A or B question, so a bare "A" reply maps to it
Never installs anything. New scouted items are Experimental candidates only; installing
needs a security read (router section 5). Never promotes to or demotes from Production on
its own: those are proposals for Owner's go.
"""
import argparse, glob, hashlib, json, os, re, subprocess, sys, urllib.request
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
VIDEO = os.path.normpath(os.path.join(HERE, '..', '..'))
VAULT = os.path.normpath(os.path.join(VIDEO, '..', '..', '..', '..', '..'))
REG = os.path.join(VIDEO, 'registry.json')
FB_DIR = os.path.join(VIDEO, 'feedback')
FB = os.path.join(FB_DIR, 'feedback.jsonl')
PENDING = os.path.join(FB_DIR, 'pending-pick.json')
TESTS_DIR = os.path.join(FB_DIR, 'skill-tests')
BRIEF_GOAL = {'TB-EXPLAINER': 'yourco-explainer', 'TB-AD': 'yourco-meta-ad', 'TB-EDIT': 'yourco-social-short'}
CONVOS = os.path.join(VAULT, 'x_System/Assistant/conversations')
LAB = '__HOME__/Websites/pages/src/data/video-lab.json'
SEND = os.path.join(VAULT, 'x_System/Scripts/notify.py')
DIGEST_THREAD = 'YOUR_THREAD_ID'  # video system plan thread
GUILD = 'YOUR_GUILD_ID'
LAB_URL = 'https://pages.example/your-page/'
PLAN_URL = 'https://pages.example/your-page/'
TODAY = datetime.now().strftime('%Y-%m-%d')


def load(p, default):
    try:
        return json.load(open(p))
    except FileNotFoundError:
        return default


def save_reg(r):
    r['updated'] = TODAY
    json.dump(r, open(REG, 'w'), indent=2, ensure_ascii=False)


# ---------------------------------------------------------------- parsing
POS5 = r"\b(love|loved|amazing|incredible|perfect|stunning|blown away|best one|chef'?s kiss)\b"
POS4 = r"\b(awesome|great|good|nice|(i|we) (really )?like (it|this|these|that)|much better|approved|make (all|more) of (them|these)|ship it|looks? good)\b"
NEG1 = r"\b(sucks|terrible|awful|hate|made no sense|makes no sense|garbage|unusable|horrible)\b"
NEG2 = r"\b(worse|bad|ugly|cheap|generic|boring|not good|off.?brand|don'?t like|meh|looks? off)\b"


DIRECTION = re.compile(r"(?i)\s*(i want you to|i want|remake|redo|make (another|a |an |\d)|create|build|change|fix|do |try |don'?t|when you|can you|could you|please|okay,? \d|\d+ more|use |add |turn |research|start|put |post |hand off|go )")
SENT_LEAD = r"^\W*(good|great|love|nice|awesome|amazing|perfect|wow|yes|these (look|are)|this (looks|is)|that (looks|is)|looks|hmm|meh|ugh|no,|not good|bad|worse|better|terrible)"


def parse(text, pending=None):
    t = ' '.join(text.split())
    out = {'rating': None, 'pick': None, 'sentiment': None, 'explicit': False}
    m = re.search(r'\brate\s*(?:it|this|that)?\s*:?\s*([1-5])\b', t, re.I) or re.fullmatch(r'\s*([1-5])\s*(?:/\s*5)?\s*', t)
    if m:
        out.update(rating=int(m.group(1)), explicit=True, sentiment='explicit')
        return out
    mab = re.match(r'\s*(option\s*)?([AB])(\s*[.!,:]|\s*$|\s+(is|looks|for|please|definitely))', t, re.I) if pending else None
    if mab:
        out.update(pick=mab.group(2).upper(), explicit=True)
        return out
    if DIRECTION.match(t) and not re.match(SENT_LEAD, t, re.I):
        return out
    if len(t) > 220:
        # long dictated messages: judge only the clauses about the video itself
        parts = re.split(r'[.;!?]|,\s*but\b|\bbut\b', t)
        about = [c for c in parts if re.search(r'\b(videos?|clips?|renders?|cuts?|animation|reels?)\b', c, re.I)]
        if not about:
            return out
        t = ' '.join(about)
    if pending:
        for side in ('a', 'b'):
            words = [w for w in re.findall(r'[a-z]{4,}', pending[side]['title'].split(':')[-1].lower()) if w not in ('film', 'story', 'case', 'study')]
            if words and sum(w in t.lower() for w in words) >= max(1, len(words) // 2) and re.search(POS4 + '|' + POS5 + r'|\b(better|prefer|pick|go with|this one|that one)\b', t, re.I):
                out.update(pick=side.upper(), explicit=True)
                return out
    m = re.search(r'\b(better|worse) than\b', t, re.I)
    if m:
        out['pick'] = 'current-wins' if m.group(1).lower() == 'worse' else 'new-wins'
    if re.search(NEG1, t, re.I):
        out.update(rating=1, sentiment='negative')
    elif re.search(NEG2, t, re.I) and not re.search(r'\b(not|less) (bad|worse)\b', t, re.I):
        out.update(rating=2, sentiment='negative')
    elif re.search(r"\bnot bad\b", t, re.I):
        out.update(rating=3, sentiment='neutral')
    elif re.search(POS5, t, re.I):
        out.update(rating=5, sentiment='positive')
    elif re.search(POS4, t, re.I):
        out.update(rating=4, sentiment='positive')
    return out


# ---------------------------------------------------------------- mapping a reaction to entries
def recipe_by_alias(reg, text):
    hits = []
    for x in reg['recipes']:
        names = [x['id'], x.get('name', '')] + x.get('aliases', []) + x.get('lab_labels', [])
        for n in names:
            if n and len(n) > 6 and n.lower() in text.lower():
                hits.append((x['id'], n.lower()))
    keep = [h for h in hits if not any(h[1] != o[1] and h[1] in o[1] for o in hits)]
    return list(dict.fromkeys(h[0] for h in keep))


def lab_entries_for(thread_id, when, delivered_at):
    lab = load(LAB, {'videos': []})['videos']
    lo = (datetime.strptime(delivered_at, '%Y-%m-%d %H:%M') - timedelta(minutes=90)).strftime('%Y-%m-%d %H:%M')
    return [v for v in lab if v.get('session', {}).get('url', '').endswith('/' + thread_id)
            and lo <= (v['date'] + ' ' + v['time']) <= when]


DELIVERY = re.compile(r'video-lab|drive\.google\.com/file|\.mp4\b|\bRendered\b|\bvideos? (is|are) (up|live|done|ready)', re.I)


def scan(days=14, dry=False):
    reg = load(REG, None)
    os.makedirs(FB_DIR, exist_ok=True)
    seen = set()
    if os.path.exists(FB):
        for line in open(FB):
            try:
                seen.add(json.loads(line)['key'])
            except Exception:
                pass
    pending = load(PENDING, None)
    cutoff = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')
    new = []
    for f in glob.glob(os.path.join(CONVOS, 'active', '*.md')):
        if os.path.getmtime(f) < (datetime.now() - timedelta(days=days)).timestamp():
            continue
        s = open(f).read()
        tid = (re.search(r'^discord_thread_id: (\d+)', s, re.M) or re.search(r'^discord_channel_id: (\d+)', s, re.M))
        tid = tid.group(1) if tid else ''
        sid = os.path.basename(f)[:-3]
        turns = re.findall(r'^### (\d{4}-\d\d-\d\d \d\d:\d\d) \w+, (user|claude)\n(.*?)(?=^### |\Z)', s, re.S | re.M)
        last_delivery = None
        last_named = None
        for when, who, body in turns:
            if when[:10] < cutoff:
                if who == 'claude' and DELIVERY.search(body):
                    last_delivery = (when, body)
                continue
            if who == 'claude':
                if DELIVERY.search(body) or 'A or B' in body:
                    last_delivery = (when, body)
                elif recipe_by_alias(reg, body):
                    last_named = (when, body)
                continue
            ctx = last_delivery
            if re.search(r'\bvideos?\b', body, re.I) and last_named and (not ctx or last_named[0] > ctx[0]):
                ctx = last_named  # reaction to videos posted by a render job, named in an earlier turn
            is_pick_thread = pending and pending.get('thread') == tid and when >= pending.get('asked', '')
            if is_pick_thread and (not ctx or ctx[0] < pending['asked']):
                ctx = (pending['asked'], 'A or B pick request')
            if not ctx:
                continue
            if is_pick_thread and pending.get('batch'):
                hits = [(int(n), side.upper()) for n, side in BATCH_RE.findall(body) if 1 <= int(n) <= len(pending['batch'])]
                for n, side in dict(hits).items():
                    key = f'{sid}|{when}|{n}'
                    if key in seen:
                        continue
                    new.append({'key': key, 'at': when, 'session': sid, 'thread': tid, 'text': body.strip()[:400],
                                'parsed': {'rating': None, 'pick': side, 'sentiment': None, 'explicit': True, 'pair': n},
                                'recipes': [], 'videos': [], 'delivery_at': pending['asked'], 'source': 'scan batch'})
                    seen.add(key)
                if hits:
                    continue
            p = parse(body, pending if is_pick_thread and not pending.get('batch') else None)
            if p['rating'] is None and p['pick'] is None:
                continue
            key = f'{sid}|{when}'
            if key in seen:
                continue
            entries = lab_entries_for(tid, when, ctx[0]) if ctx is last_delivery else []
            recipes = list(dict.fromkeys(v.get('recipe') for v in entries if v.get('recipe')))
            if not recipes:
                recipes = recipe_by_alias(reg, ctx[1])
            if not recipes and p['pick'] not in ('A', 'B'):
                continue
            rec = {'key': key, 'at': when, 'session': sid, 'thread': tid, 'text': body.strip()[:400],
                   'parsed': p, 'recipes': recipes, 'videos': [v['title'] for v in entries][:12],
                   'delivery_at': ctx[0], 'source': 'scan'}
            new.append(rec)
            seen.add(key)
    applied = 0
    for rec in new:
        pair = rec['parsed'].get('pair')
        applied += apply(reg, rec, pending['batch'][pair - 1] if pair and pending and pending.get('batch') else pending)
    if not dry:
        with open(FB, 'a') as fh:
            for rec in new:
                fh.write(json.dumps(rec, ensure_ascii=False) + '\n')
        save_reg(reg)
        if pending and pending.get('batch'):
            if any(r['parsed'].get('pair') for r in new):
                if open_pairs(reg):
                    batch_publish(pending.get('thread', DIGEST_THREAD))  # page shows only what is still open
                else:
                    os.remove(PENDING)
        elif pending and any(r['parsed'].get('pick') in ('A', 'B') for r in new):
            os.remove(PENDING)
    return new, applied


def apply(reg, rec, pending=None):
    R = {x['id']: x for x in reg['recipes']}
    p = rec['parsed']
    n = 0
    if p.get('pick') in ('A', 'B') and pending:
        w, l = (pending['a'], pending['b']) if p['pick'] == 'A' else (pending['b'], pending['a'])
        pk = {'date': rec['at'][:10], 'winner': w['recipe'], 'loser': l['recipe'], 'brief': pending.get('brief', ''),
              'goal': pending.get('goal'), 'source': 'A or B reply'}
        if w['recipe'] in R:
            R[w['recipe']].setdefault('picks', []).append(pk)
        for rid in (w['recipe'], l['recipe']):
            if rid in R:
                R[rid]['last_tested'] = rec['at'][:10]
        q = reg.get('pick_queue', [])
        reg['pick_queue'] = [x for x in q if not (x.get('brief') == pending.get('brief') and
                             {x['a']['recipe'], x['b']['recipe']} == {w['recipe'], l['recipe']})]
        return 1
    for rid in rec['recipes']:
        if rid not in R:
            continue
        if p.get('rating'):
            R[rid].setdefault('ratings', []).append({'date': rec['at'][:10], 'value': p['rating'],
                'source': ('explicit' if p.get('explicit') else 'inferred') + ' reply: "' + rec['text'][:140] + '"',
                'videos': rec.get('videos', [])})
            R[rid].setdefault('quotes', []).append({'date': rec['at'][:10], 'text': rec['text'][:240], 'sentiment': p.get('sentiment')})
            R[rid]['last_tested'] = max(R[rid].get('last_tested') or '', rec['at'][:10])
            n += 1
    return n


# ---------------------------------------------------------------- re-ranking
def avg(xs):
    return round(sum(xs) / len(xs), 2) if xs else None


def rerank(dry=False):
    reg = load(REG, None)
    R = {x['id']: x for x in reg['recipes']}
    proposals, flags, changes = [], [], []
    for x in reg['recipes']:
        rs = [r['value'] for r in x.get('ratings', [])]
        x['avg_rating'] = avg(rs[-5:])
        last = x.get('last_tested') or x.get('added') or ''
        if x['tier'] in ('Experimental', 'Candidate') and (not last or last < (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')):
            flags.append(f"{x.get('name', x['id'])}: no test or rating for 30 days")
        if x['tier'] == 'Experimental' and rs and rs[-1] >= 4:
            x['tier'] = 'Candidate'
            changes.append(f"{x['id']}: Experimental to Candidate (rated {rs[-1]})")
        if x['tier'] == 'Production' and len(rs) >= 2 and rs[-1] <= 2 and rs[-2] <= 2:
            proposals.append({'id': x['id'], 'action': 'demote to Candidate', 'why': 'two ratings of 2 or lower in a row'})
    # skill tests (same brief as the Production control): head-to-head picks move lower tiers
    allpicks = [p for y in reg['recipes'] for p in y.get('picks', [])]
    for x in reg['recipes']:
        if not x.get('test'):
            continue
        prods = {g['default'] for g in reg['goals'].values()}
        wins = [p for p in allpicks if p['winner'] == x['id'] and p['loser'] in prods]
        losses = [p for p in allpicks if p['loser'] == x['id'] and p['winner'] in prods]
        x['test']['wins'], x['test']['losses'] = len(wins), len(losses)
        if x['tier'] == 'Experimental' and wins:
            x['tier'] = 'Candidate'
            changes.append(f"{x['id']}: Experimental to Candidate (beat Production on {wins[-1].get('brief', 'a test brief')})")
        elif x['tier'] == 'Experimental' and len(losses) >= 2 and not wins:
            x['tier'] = 'Retired'
            changes.append(f"{x['id']}: Experimental to Retired (lost both test briefs to Production)")
        elif x['tier'] == 'Candidate' and len(losses) >= 2 and not wins:
            proposals.append({'id': x['id'], 'action': 'retire', 'why': 'lost both skill-test briefs to Production'})
        for goal in {p.get('goal') for p in wins if p.get('goal')}:
            gw = [p for p in wins if p.get('goal') == goal and p['loser'] == reg['goals'][goal]['default']]
            if len(gw) >= 2 and x['tier'] != 'Production':
                proposals.append({'id': x['id'], 'goal': goal, 'action': f'make default for {goal}', 'why': f'beat Production in {len(gw)} head-to-heads'})
    for goal, g in reg['goals'].items():
        prod = g['default']
        for alt in g['alternates']:
            if alt not in R:
                continue
            wins = [p for p in R[alt].get('picks', []) if p['winner'] == alt and p['loser'] == prod]
            if len(wins) >= 2:
                proposals.append({'id': alt, 'goal': goal, 'action': f'make default for {goal}', 'why': f'beat {prod} in {len(wins)} head-to-heads'})
            ar, ap = R[alt].get('avg_rating'), R[prod].get('avg_rating') if prod in R else None
            if ar and ap and len(R[alt].get('ratings', [])) >= 3 and ar > ap + 0.5:
                proposals.append({'id': alt, 'goal': goal, 'action': f'make default for {goal}', 'why': f'averages {ar} vs {ap}'})
    reg['proposals'] = proposals
    reg['flags'] = flags
    if not dry:
        save_reg(reg)
    return changes, proposals, flags


# ---------------------------------------------------------------- scouting
GH_QUERIES = ['hyperframes skill', 'remotion claude skill', 'video generation claude skill', 'seedance prompt',
              'veo 3 prompt workflow', 'kling prompt', 'ai video agent skill', 'motion graphics claude code']


def gh_search(q, since):
    url = 'https://api.github.com/search/repositories?' + urllib.parse.urlencode(
        {'q': f'{q} pushed:>={since} stars:>=15', 'sort': 'stars', 'order': 'desc', 'per_page': 5})
    req = urllib.request.Request(url, headers={'Accept': 'application/vnd.github+json', 'User-Agent': 'harness-video-scout'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r).get('items', [])


def scout(dry=False):
    import urllib.parse  # noqa: F401
    reg = load(REG, None)
    known = {c.get('url') for c in reg.get('candidates', [])}
    known |= {x.get('source', {}).get('url') for x in reg['recipes']}
    since = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
    found, errors = [], []
    import time
    for i, q in enumerate(GH_QUERIES):
        if i:
            time.sleep(8)  # unauthenticated search allows 10 a minute; no keychain token by design
        try:
            for it in gh_search(q, since):
                u = it['html_url']
                if u in known:
                    continue
                known.add(u)
                found.append({'added': TODAY, 'kind': 'github', 'name': it['full_name'], 'url': u,
                              'note': (it.get('description') or '')[:160], 'stars': it.get('stargazers_count'),
                              'tier': 'Experimental', 'installed': False, 'security_read': False})
        except Exception as e:
            errors.append(f'github {q}: {e}')
    # X workflows and people Owner or the team already brought in (no paid X reads)
    for f in glob.glob(os.path.join(VAULT, 'Atlas/Sources/*.md')) + glob.glob(os.path.join(VAULT, 'Inbox/*.md')):
        if os.path.getmtime(f) < (datetime.now() - timedelta(days=7)).timestamp():
            continue
        s = open(f, errors='ignore').read()
        if not re.search(r'\b(video|veo|seedance|kling|hyperframes|remotion|motion design|motion graphics|animation|sora|runway|higgsfield)\b', os.path.basename(f) + ' ' + s[:600], re.I):
            continue
        for u in re.findall(r'https://(?:x|twitter)\.com/[A-Za-z0-9_]+/status/\d+', s)[:1]:
            if u in known:
                continue
            known.add(u)
            found.append({'added': TODAY, 'kind': 'x', 'name': os.path.basename(f)[:-3][:90], 'url': u,
                          'note': 'saved to the vault this week', 'tier': 'Experimental', 'installed': False, 'security_read': False})
    found = [c for c in found if c['kind'] == 'x'][:8] + [c for c in found if c['kind'] == 'github'][:10]
    reg.setdefault('candidates', []).extend(found)
    if not dry:
        save_reg(reg)
    return found, errors


# ---------------------------------------------------------------- digest
PICK_DEFAULT = {
    'brief': 'Example case study, same short script',
    'a': {'recipe': 'hf-studio-cut', 'title': 'Example Case Study: Brand Palette Story', 'drive': 'GOOGLE_FILE_ID'},
    'b': {'recipe': 'hf-artedeingenio', 'title': 'Example Case Study: Data Film', 'drive': 'GOOGLE_FILE_ID'},
}


def next_pick(reg):
    """Pick the oldest undecided same-brief pair: the current default vs a challenger."""
    decided = {(p['winner'], p['loser'], p.get('brief', '')) for x in reg['recipes'] for p in x.get('picks', [])}
    def open_(q):
        a, b, br = q['a']['recipe'], q['b']['recipe'], q.get('brief', '')
        return (a, b, br) not in decided and (b, a, br) not in decided
    if open_(PICK_DEFAULT):
        return PICK_DEFAULT
    for q in reg.get('pick_queue', []):
        if open_(q):
            return q
    return None


BATCH_URL = 'https://pages.example/your-page/'
BATCH_DATA = '__HOME__/Websites/pages/src/data/video-picks.json'
BATCH_RE = re.compile(r'(?<![\w])(\d{1,2})\s*[:.)-]?\s*([AB])(?![\w])', re.I)


def open_pairs(reg):
    """Every undecided same-brief pair, oldest first: the default comparison, then the skill-test queue."""
    decided = {(p['winner'], p['loser'], p.get('brief', '')) for x in reg['recipes'] for p in x.get('picks', [])}
    def open_(q):
        a, b, br = q['a']['recipe'], q['b']['recipe'], q.get('brief', '')
        return (a, b, br) not in decided and (b, a, br) not in decided
    return [q for q in [PICK_DEFAULT] + reg.get('pick_queue', []) if open_(q)]


def batch_publish(channel=DIGEST_THREAD):
    """Lesson: one pick a week left many pairs stuck behind one unanswered question. Put every open
    pair on one page, numbered, and accept one reply such as "1A 2B 3A" for all of them."""
    reg = load(REG, None)
    pairs = open_pairs(reg)
    data = {'updated': datetime.now().strftime('%Y-%m-%d %H:%M'), 'pairs': [
        {'n': i + 1, 'brief': q['brief'], 'goal': q.get('goal'),
         'a': {'title': q['a']['title'], 'drive': q['a']['drive']},
         'b': {'title': q['b']['title'], 'drive': q['b']['drive']}} for i, q in enumerate(pairs)]}
    json.dump(data, open(BATCH_DATA, 'w'), indent=2, ensure_ascii=False)
    os.makedirs(FB_DIR, exist_ok=True)
    json.dump({'batch': pairs, 'brief': 'batch', 'thread': channel, 'asked': datetime.now().strftime('%Y-%m-%d %H:%M')},
              open(PENDING, 'w'), indent=2)
    return len(pairs)


def plain_note(note, limit=110):
    """English, whole-word repo blurb. Non-English blurbs get a plain label instead of raw text cut mid-character."""
    note = ' '.join(str(note or '').split())
    if not note:
        return 'no description'
    if sum(1 for ch in note if ord(ch) > 0x2E7F) > len(note) * 0.15:
        return 'description not in English, open the repo to read it'
    if len(note) <= limit:
        return note
    cut = note[:limit].rsplit(' ', 1)[0].rstrip(' ,;:-')
    return cut + '...'


def digest(post=False, channel=DIGEST_THREAD):
    reg = load(REG, None)
    R = {x['id']: x for x in reg['recipes']}
    week = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
    L = ['**Weekly video check-in:** here is what we always use, what is new, and one quick pick for you.', '']
    L.append('**Always use (current defaults)**')
    seen = {}
    for goal, g in reg['goals'].items():
        seen.setdefault(g['default'], []).append(goal.replace('-', ' '))
    for rid, goals in seen.items():
        x = R.get(rid, {})
        a = x.get('avg_rating')
        L.append(f"**{x.get('name', rid)}:** {', '.join(goals)}" + (f", avg {a} of 5" if a else ''))
    new = [c for c in reg.get('candidates', []) if c.get('added', '') >= week]
    L += ['', f'**New to test this week:** {len(new)}']
    for c in new[:5]:
        L.append(f"**{c['name'][:60]}:** {plain_note(c.get('note', ''))} <{c['url']}>")
    if reg.get('proposals'):
        L += ['', '**Needs your go**']
        for p in reg['proposals'][:4]:
            L.append(f"**{R.get(p['id'], {}).get('name', p['id'])}:** {p['action']}, because it {p['why']}")
    tested = [x for x in reg['recipes'] if x.get('test')]
    if tested:
        from collections import Counter
        c = Counter(x['test'].get('status', 'queued') for x in tested)
        L += ['', f"**Skill tests:** {len(tested)} entries, " + ', '.join(f'{n} {k}' for k, n in c.most_common()),
              f"{len(reg.get('pick_queue', []))} head-to-heads against the studio kit are waiting for your A or B"]
    if reg.get('flags'):
        L += ['', f"**Going stale:** {len(reg['flags'])} workflows have no test or rating in 30 days"]
    pend = load(PENDING, None) or {}
    q = None if pend.get('batch') else next_pick(reg)
    if pend.get('batch') and open_pairs(reg):
        L += ['', f"**A or B picks:** {len(open_pairs(reg))} pairs on one page: {BATCH_URL}",
              'Tap A or B on each, then paste the line it gives you here (like 1A 2B 3A).']
    if q:
        L += ['', f"**Quick pick, {q['brief']}.** Which is better?",
              f"A: {q['a']['title']} https://drive.google.com/file/d/{q['a']['drive']}/view",
              f"B: {q['b']['title']} https://drive.google.com/file/d/{q['b']['drive']}/view",
              'Reply A or B. You can also reply "rate N" to any video, or just say what you think.']
    L += ['', f'Favourites: {LAB_URL}#favourites']
    text = '\n'.join(L)
    if chr(0x2014) in text:
        text = text.replace(chr(0x2014), ',')
    if post:
        r = subprocess.run([sys.executable, SEND, '--channel-id', channel, '--message', text], capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            raise SystemExit('digest post failed: ' + (r.stderr or r.stdout)[-400:])
        cli = os.path.join(VAULT, 'x_System/Assistant/conversations/scripts/cli.py')
        sid = subprocess.run([sys.executable, cli, 'thread-lookup', channel], capture_output=True, text=True).stdout.strip()
        if sid:
            subprocess.run([sys.executable, cli, 'append-turn', sid, '--speaker', 'claude', '--text', text], capture_output=True, text=True, timeout=60)
        if q:
            os.makedirs(FB_DIR, exist_ok=True)
            json.dump(dict(q, thread=channel, asked=datetime.now().strftime('%Y-%m-%d %H:%M')), open(PENDING, 'w'), indent=2)
        elif pend.get('batch'):
            batch_publish(pend.get('thread', channel))
        reg['last_digest'] = datetime.now().strftime('%Y-%m-%d %H:%M')
        save_reg(reg)
    return text


def export_favourites(path='__HOME__/Websites/pages/src/data/video-favourites.json'):
    """Write the Favourites view data for the Video Lab page (commit and deploy the pages site after)."""
    reg = load(REG, None)
    R = {x['id']: x for x in reg['recipes']}
    lab = load(LAB, {'videos': []})['videos']
    def example(x):
        for t in x.get('examples', []):
            for v in lab:
                if v['title'] == t:
                    return {'title': v['title'], 'driveId': v.get('driveId'), 'aspect': v['aspect'], 'private': v.get('private', False)}
        for v in lab:
            if v.get('recipe') == x['id']:
                return {'title': v['title'], 'driveId': v.get('driveId'), 'aspect': v['aspect'], 'private': v.get('private', False)}
        return None
    jobs = {}
    for goal, g in reg['goals'].items():
        jobs.setdefault(g['default'], []).append(goal.replace('-', ' '))
    def row(rid, goals=None):
        x = R[rid]
        q = [qq for qq in x.get('quotes', []) if qq.get('sentiment') in ('positive', 'negative', 'direction')]
        rs = [r['value'] for r in x.get('ratings', [])]
        return {'id': rid, 'name': x.get('name', rid), 'tier': x['tier'], 'jobs': goals or x.get('use_cases', []),
                'what': x.get('what', ''), 'avg': avg(rs[-5:]), 'ratings': len(rs),
                'wins': sum(1 for x2 in reg['recipes'] for p in x2.get('picks', []) if p['winner'] == rid),
                'quote': q[-1]['text'] if q else '', 'example': example(x), 'last_tested': x.get('last_tested')}
    out = {'updated': TODAY,
           'always': [row(rid, goals) for rid, goals in jobs.items()],
           'challengers': [row(x['id']) for x in reg['recipes'] if x['tier'] == 'Candidate' and x['id'] not in jobs],
           'retired': [row(x['id']) for x in reg['recipes'] if x['tier'] == 'Retired'],
           'experimental': len([x for x in reg['recipes'] if x['tier'] == 'Experimental']) + len(reg.get('candidates', [])),
           'pick': load(PENDING, None)}
    json.dump(out, open(path, 'w'), indent=2, ensure_ascii=False)
    return out


# ---------------------------------------------------------------- skill tests
def tests_ingest(path, dry=False):
    """Read a results file written by a render job (data only, parsed as JSON, never executed).

    Shape: {"batch": "2026-09-27", "control": {"TB-EXPLAINER": {"recipe": "hf-studio-cut", "title": "..", "drive": "<id>"}, ...},
            "entries": [{"id": "<registry id>", "status": "rendered|failed|blocked|skipped|rejected|queued",
                         "reason": "..", "outputs": {"TB-EXPLAINER": {"title": "..", "drive": "<id>", "qa": "pass|fail", "qa_note": ".."}}}]}
    Each QA-passed output becomes an A or B pick against the Production control on the same brief.
    """
    res = json.load(open(path))
    reg = load(REG, None)
    R = {x['id']: x for x in reg['recipes']}
    raw = res.get('control', {}) or {}
    # The results file specifies the control recipe once at the top level. Per-brief blocks may omit it.
    control = {}
    for bid, c in raw.items():
        if not isinstance(c, dict):
            continue
        rec = c.get('recipe') or raw.get('recipe')
        if rec and re.fullmatch(r'[A-Za-z0-9_-]{20,}', str(c.get('drive') or '')):
            control[bid] = dict(c, recipe=rec)
    q = reg.setdefault('pick_queue', [])
    have = {(frozenset((p['a']['recipe'], p['b']['recipe'])), p.get('brief')) for p in q}
    queued, updated, unknown = 0, 0, []
    for e in res.get('entries', []):
        rid = e.get('id')
        if rid is None:
            continue  # parked scout items with no registry entry
        if rid not in R:
            unknown.append(str(rid))
            continue
        t = R[rid].setdefault('test', {})
        t.update(batch=res.get('batch', TODAY), status=str(e.get('status', 'queued'))[:20], reason=str(e.get('reason', ''))[:300], updated=TODAY)
        updated += 1
        for bid, o in (e.get('outputs') or {}).items():
            if not isinstance(o, dict):
                continue
            t.setdefault('outputs', {})[bid] = {k: str(o.get(k, ''))[:200] for k in ('title', 'drive', 'qa', 'qa_note')}
            if bid not in control or str(o.get('qa')) != 'pass' or not re.fullmatch(r'[A-Za-z0-9_-]{20,}', str(o.get('drive', ''))):
                continue
            R[rid]['last_tested'] = TODAY
            c = control[bid]
            brief = f"Skill test {bid} ({BRIEF_GOAL.get(bid, bid)}), same storyboard"
            if (frozenset((c['recipe'], rid)), brief) in have:
                continue
            ctl = {'recipe': c['recipe'], 'title': str(c.get('title', ''))[:120], 'drive': str(c.get('drive', ''))}
            new = {'recipe': rid, 'title': str(o.get('title', rid))[:120], 'drive': str(o['drive'])}
            a, b = (ctl, new) if int(hashlib.md5((rid + bid).encode()).hexdigest(), 16) % 2 else (new, ctl)
            q.append({'brief': brief, 'goal': BRIEF_GOAL.get(bid), 'batch': res.get('batch'), 'a': a, 'b': b})
            have.add((frozenset((c['recipe'], rid)), brief))
            queued += 1
    if not dry:
        save_reg(reg)
    return updated, queued, unknown


def post_pick(channel=DIGEST_THREAD):
    if os.path.exists(PENDING):
        return 'a pick is already open: ' + load(PENDING, {}).get('brief', '')
    reg = load(REG, None)
    q = next_pick(reg)
    if not q:
        return 'no picks waiting'
    left = len(reg.get('pick_queue', [])) - 1
    text = '\n'.join([f"**Quick pick, {q['brief']}.** Which is better?",
                      f"A: {q['a']['title']} https://drive.google.com/file/d/{q['a']['drive']}/view",
                      f"B: {q['b']['title']} https://drive.google.com/file/d/{q['b']['drive']}/view",
                      'Reply A or B.' + (f' {left} more after this one.' if left > 0 else '')])
    r = subprocess.run([sys.executable, SEND, '--channel-id', channel, '--message', text], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise SystemExit('pick post failed: ' + (r.stderr or r.stdout)[-400:])
    os.makedirs(FB_DIR, exist_ok=True)
    json.dump(dict(q, thread=channel, asked=datetime.now().strftime('%Y-%m-%d %H:%M')), open(PENDING, 'w'), indent=2)
    return text


# ---------------------------------------------------------------- cli
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('parse'); s.add_argument('--text', required=True)
    s = sub.add_parser('record'); s.add_argument('--recipe', required=True); s.add_argument('--rating', type=int, required=True, choices=range(1, 6)); s.add_argument('--quote', default=''); s.add_argument('--video', action='append', default=[])
    s = sub.add_parser('pick'); s.add_argument('--winner', required=True); s.add_argument('--loser', required=True); s.add_argument('--brief', required=True)
    s = sub.add_parser('scan'); s.add_argument('--days', type=int, default=14); s.add_argument('--dry-run', action='store_true')
    s = sub.add_parser('rerank'); s.add_argument('--dry-run', action='store_true')
    s = sub.add_parser('scout'); s.add_argument('--dry-run', action='store_true')
    s = sub.add_parser('digest'); s.add_argument('--post', action='store_true'); s.add_argument('--channel', default=DIGEST_THREAD)
    sub.add_parser('weekly')
    s = sub.add_parser('tests-ingest'); s.add_argument('--file', required=True); s.add_argument('--dry-run', action='store_true')
    sub.add_parser('tests-status')
    s = sub.add_parser('post-pick'); s.add_argument('--channel', default=DIGEST_THREAD)
    sub.add_parser('export-favourites')
    s = sub.add_parser('batch-publish'); s.add_argument('--channel', default=DIGEST_THREAD)
    a = ap.parse_args()
    if a.cmd == 'parse':
        print(json.dumps(parse(a.text, load(PENDING, None)), indent=1))
    elif a.cmd == 'record':
        reg = load(REG, None)
        n = apply(reg, {'at': TODAY + ' 00:00', 'text': a.quote or f'rate {a.rating}', 'recipes': [a.recipe],
                        'parsed': {'rating': a.rating, 'explicit': True, 'sentiment': 'explicit'}, 'videos': a.video})
        save_reg(reg); print('recorded', n)
    elif a.cmd == 'pick':
        reg = load(REG, None)
        for x in reg['recipes']:
            if x['id'] == a.winner:
                x.setdefault('picks', []).append({'date': TODAY, 'winner': a.winner, 'loser': a.loser, 'brief': a.brief, 'source': 'manual'})
        save_reg(reg); print('recorded pick')
    elif a.cmd == 'scan':
        new, n = scan(a.days, a.dry_run)
        for r in new:
            print(r['at'], r['recipes'], r['parsed'], '|', r['text'][:100].replace('\n', ' '))
        print(f'{len(new)} new reactions, {n} applied')
    elif a.cmd == 'rerank':
        c, p, f = rerank(a.dry_run); print(json.dumps({'changes': c, 'proposals': p, 'flags': f}, indent=1))
    elif a.cmd == 'scout':
        found, errs = scout(a.dry_run)
        for c in found:
            print(c['kind'], c['name'], c['url'])
        print(f'{len(found)} new candidates'); [print('ERROR', e, file=sys.stderr) for e in errs]
    elif a.cmd == 'digest':
        print(digest(a.post, a.channel))
    elif a.cmd == 'export-favourites':
        o = export_favourites(); print(len(o['always']), 'always-use,', len(o['challengers']), 'challengers')
    elif a.cmd == 'tests-ingest':
        u, n, unk = tests_ingest(a.file, a.dry_run)
        print(f'{u} entries updated, {n} picks queued' + (f', unknown ids: {unk}' if unk else ''))
    elif a.cmd == 'tests-status':
        for x in load(REG, None)['recipes']:
            t = x.get('test')
            if t:
                print(f"{x['id']:28} {x['tier']:12} {t.get('status', ''):10} w{t.get('wins', 0)} l{t.get('losses', 0)} {t.get('reason', '')[:80]}")
    elif a.cmd == 'batch-publish':
        print(batch_publish(a.channel), 'open pairs written to the picks page and pending')
    elif a.cmd == 'post-pick':
        print(post_pick(a.channel))
    elif a.cmd == 'weekly':
        new, n = scan(14)
        c, p, f = rerank()
        found, errs = scout()
        print(digest(post=True))
        print(f'scan {len(new)} ({n} applied), changes {len(c)}, proposals {len(p)}, flags {len(f)}, scouted {len(found)}')
        if errs and not found:
            raise SystemExit('scout failed: ' + '; '.join(errs)[:500])


if __name__ == '__main__':
    import urllib.parse  # noqa: F401
    main()

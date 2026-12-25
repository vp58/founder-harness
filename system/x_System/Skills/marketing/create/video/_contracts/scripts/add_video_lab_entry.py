#!/usr/bin/env python3
"""If you use the owner-pages Video Lab catalog, append one video to src/data/video-lab.json.

Also makes the card's thumbnail (a frame from the middle of the video,
public/images/video-lab/<driveId>.jpg) with make_video_lab_thumb.py. The page
never embeds the Drive player; the thumbnail opens the Drive file in a new tab.
Pass --local-master to skip the Drive download. YourProduct (--private) gets no
thumbnail. The normal path does not upload, share, commit or deploy. Only with the owner's approval, after it
runs: commit the JSON and the thumbnail in the owner-pages repo, push, then
./deploy.sh.

TWO-PHASE REGISTRATION (P0). Avoid a circular dependency between
catalog registration and posting. The delivery gate in
video_delivery_gate.py requires registration before posting, while the
final catalog link requires --message-id, which exists only AFTER the
post. Register first and finalize the link afterward.

  Phase 1, BEFORE posting: run this script with --thread-id but no
  --message-id. It uploads (you do the Drive upload yourself first, same as
  always) and adds the catalog entry with `"pendingPost": true` and a
  thread-only session link, writes the thumbnail, and writes the
  <local-master>.videolab.json marker. video_delivery_gate.py checks for that
  marker, not for a finished entry, so this satisfies the gate and the post
  can proceed.

  Phase 2, AFTER posting: run with --finalize --local-master <same file>
  --thread-id <id> --message-id <id from send_message.py's own output>. This
  finds the pending entry by its file hash, fills in the real message link,
  clears pendingPost, and (best effort) commits, pushes and redeploys
  owner-pages. Enable this workflow only with the owner's approval. send_message.py calls this automatically after a successful
  video post, so the message id fills in with no extra step.

--message-id, when given, is the numeric Discord id of the message that
actually carries the video attachment, not the thread id (from
send_message.py's "Sent to channel ... (id: <msg_id>)" output). A thread-only
link is only acceptable during the pendingPost window; --finalize always
requires it.
Contract: ../video-lab-catalog.md
"""
import argparse, hashlib, json, os, re, subprocess, sys
from datetime import date
DATA = '__HOME__/Websites/owner-pages/src/data/video-lab.json'
REGISTRY = __import__('os').path.join(__import__('os').path.dirname(__file__), '..', '..', 'registry.json')
GUILD = '100000000004640619'


def _resolve_lookup_hash(path, catalog_videos):
    """Return the fileHash to look up in the catalog for this path. If path's own hash matches an
    entry directly (the normal case: --local-master is the same master file used in phase 1), use it.
    Otherwise path may be a compressed Discord copy (send_message.py --finalize's --local-master is
    whatever file it just posted, which is the Discord copy, not the master registered in phase 1).
    Resolve it through stamp_discord_copy.py's mapping: <master>.gate.json carries both master_md5 and
    discord_md5 once stamped; find a sibling *.gate.json whose discord_md5 matches this file and use
    its master_md5 instead. This resolves compressed copies automatically.
    """
    own_hash = _file_hash(path)
    if any(v.get('fileHash') == own_hash for v in catalog_videos):
        return own_hash
    d = __import__('pathlib').Path(path).resolve().parent
    for f in d.glob('*.gate.json'):
        try:
            s = json.load(open(f))
        except Exception:
            continue
        if (s.get('copy_md5') or s.get('discord_md5')) == own_hash and s.get('master_md5'):
            if any(v.get('fileHash') == s['master_md5'] for v in catalog_videos):
                return s['master_md5']
    return own_hash


def _file_hash(path):
    h = hashlib.md5()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--finalize', action='store_true',
                help='phase 2: fill in the real message link on an existing pendingPost entry, '
                     'found by --local-master file hash. Requires --local-master, --thread-id, --message-id.')
p.add_argument('--date', help='YYYY-MM-DD (ET, when finished); required unless --finalize')
p.add_argument('--time', help='HH:MM ET; required unless --finalize')
p.add_argument('--title', help='required unless --finalize')
p.add_argument('--series', help='required unless --finalize')
p.add_argument('--length', help='m:ss; required unless --finalize')
p.add_argument('--aspect', help='16:9, 9:16, 4:3, 1:1; required unless --finalize')
p.add_argument('--product', help='required unless --finalize')
p.add_argument('--drive', help='Drive file URL or id (omit with --private); required unless --finalize or --private')
p.add_argument('--description', help='what the video says; required unless --finalize')
p.add_argument('--how', help='2-3 sentences: prompt or workflow, what changed; required unless --finalize')
p.add_argument('--skill', help='required unless --finalize')
p.add_argument('--recipe', help='recipe id from marketing/create/video/registry.json; required unless --finalize')
p.add_argument('--model', default='Claude Opus 5.5 in Claude Code')
p.add_argument('--tools', default='', help='comma separated')
p.add_argument('--session-label', help='required unless --finalize')
p.add_argument('--thread-id', required=True, help='Discord thread id')
p.add_argument('--message-id',
                help='Discord MESSAGE id of the post that contains this video attachment '
                     '(printed by send_message.py as "... (id: <msg_id>)" after it posts). '
                     'Omit for phase 1 (pendingPost); required for --finalize.')
p.add_argument('--private', action='store_true', help='private entry (only when Owner asks): omits the thumbnail and Drive link but retains the session URL, title, product and workflow metadata')
p.add_argument('--local-master', help='local mp4 of this video, used for the mid-video thumbnail instead of downloading it from Drive, and as the phase-1/phase-2 lookup key')
p.add_argument('--allow-no-gate', action='store_true', help='explicit override: add an entry with no final_delivery_gate pass stamp (documents the skip in the catalog entry itself)')
p.add_argument('--allow-failed-qa', action='store_true', help='explicit override: list a cut whose QA stamp FAILED (record the failure explicitly in the catalog)')
p.add_argument('--no-redeploy', action='store_true', help='--finalize only: skip the best-effort commit/push/redeploy')
a = p.parse_args()

if a.message_id and not re.fullmatch(r'[0-9]{5,25}', a.message_id):
    sys.exit('add_video_lab_entry.py: --message-id must be the numeric Discord MESSAGE id of the '
              'post carrying this video (from send_message.py output), not the thread id')

# ---------------------------------------------------------------------------
# Phase 2: finalize a pending entry with the real message id. Short-circuits
# before any of the phase-1 required-field validation below, since finalize
# only needs the lookup key (file hash) and the message link.
# ---------------------------------------------------------------------------
if a.finalize:
    if not a.local_master:
        sys.exit('add_video_lab_entry.py --finalize: --local-master is required (used as the lookup key)')
    if not a.message_id:
        sys.exit('add_video_lab_entry.py --finalize: --message-id is required')
    d = json.load(open(DATA))
    file_hash = _resolve_lookup_hash(a.local_master, d['videos'])
    match = next((v for v in d['videos'] if v.get('fileHash') == file_hash), None)
    if not match:
        sys.exit(f'add_video_lab_entry.py --finalize: no pending entry found for {a.local_master} '
                  f'(hash {file_hash}, resolved through stamp_discord_copy mapping if applicable). '
                  f'Run phase 1 (no --message-id) before posting, not after.')
    match['session']['url'] = f'https://discord.com/channels/{GUILD}/{a.thread_id}/{a.message_id}'
    match.pop('pendingPost', None)
    d['updated'] = date.today().isoformat()
    json.dump(d, open(DATA, 'w'), indent=2, ensure_ascii=False)
    print(f"finalized {match['title']}: session link now points at message {a.message_id}")
    if not a.no_redeploy:
        try:
            repo = '__HOME__/Websites/owner-pages'
            subprocess.run(['git', 'add', 'src/data/video-lab.json'], cwd=repo, check=True, capture_output=True)
            subprocess.run(['git', 'commit', '-m',
                             f"Video Lab: finalize session link for {match['title']}"],
                            cwd=repo, check=True, capture_output=True)
            subprocess.run(['git', 'push'], cwd=repo, check=True, capture_output=True)
            log = open(os.path.expanduser('~/.claude/video-lab-finalize-deploy.log'), 'a')
            subprocess.Popen(['./deploy.sh'], cwd=repo, stdout=log, stderr=log, start_new_session=True)
            print('committed, pushed, and redeploy started in the background (best effort)')
        except Exception as ex:  # noqa: BLE001
            print(f'finalize saved locally but commit/push/redeploy failed (non-fatal): {ex}', file=sys.stderr)
    sys.exit(0)

# ---------------------------------------------------------------------------
# Phase 1 (or a legacy single-shot call that already has a message id): the
# normal required-field validation for a brand new entry.
# ---------------------------------------------------------------------------
for _f in ('date', 'time', 'title', 'series', 'length', 'aspect', 'product', 'description', 'how', 'skill', 'recipe', 'session_label'):
    if not getattr(a, _f):
        sys.exit(f'add_video_lab_entry.py: --{_f.replace("_", "-")} is required (unless --finalize)')

# Gate check (P0). Keep the catalog and Drive synchronized with posted videos.
# Every video gets a catalog entry and a Drive upload the moment it is posted
# to Discord, pass or fail; a passing final_delivery_gate stamp is no longer a precondition for being listed. The
# card shows the real QA status (Passed, or Failed with findings) instead of silently omitting failing cuts. This
# ensures that each entry has an explicit QA status. Read the QA stamp to
# label the entry, not to gate it. --allow-no-gate still exists for a video with literally no stamp at all (QA never
# ran), and records that skip in the entry so it is never silently missing.
_qa_status = 'Unknown'
_qa_findings = []
if not a.private:
    import subprocess, os as _os
    if not a.local_master:
        sys.exit('add_video_lab_entry.py: --local-master is required (to read its QA stamp) unless --private')
    gate = _os.path.join(_os.path.dirname(__file__), 'final_delivery_gate.py')
    r = subprocess.run([sys.executable, gate, '--check-stamp', a.local_master], capture_output=True, text=True)
    if r.returncode == 0:
        _qa_status = 'Passed'
    else:
        stamp_path = a.local_master + '.gate.json'
        if _os.path.exists(stamp_path):
            _qa_status = 'Failed'
            # Verify that laptop and mobile screens show the current product UI.
            # The general override for failed QA does not apply to device screen checks.
            # A device_screens failure is a hard block with no override.
            try:
                _failed = [g['gate'] for g in (json.load(open(stamp_path)).get('gates') or []) if g.get('rc') not in (0, None)]
            except Exception:  # noqa: BLE001
                _failed = []
            if 'device_screens' in _failed:
                sys.exit('add_video_lab_entry.py: REFUSED, %s failed the device_screens check (fake-looking phone or '
                         'laptop screen). No override: rebuild the screens with device-screens/render.py and comp.py '
                         'and re-gate (cinematic-live-action-ad rule 29).' % a.local_master)
            # Check the QA result before adding a cut to the catalog.
            # A failed QA stamp now blocks the entry unless the caller explicitly says it is listing a known fail.
            if not getattr(a, 'allow_failed_qa', False):
                sys.exit('add_video_lab_entry.py: QA stamp FAILED for %s; fix and re-gate, or pass --allow-failed-qa '
                         'to list it as a known failure' % a.local_master)
            try:
                _stamp = json.load(open(stamp_path))
                _qa_findings = [g['gate'] for g in (_stamp.get('gates') or []) if g.get('rc') not in (0, None)]
            except Exception:  # noqa: BLE001
                pass
        elif a.allow_no_gate:
            _qa_status = 'Not gated (--allow-no-gate)'
        else:
            sys.exit('add_video_lab_entry.py: REFUSED, no final_delivery_gate stamp at all for ' + a.local_master +
                      ' (' + (r.stdout.strip() or r.stderr.strip()) + '). Run final_delivery_gate.py first, '
                      'or pass --allow-no-gate to add it anyway with the skip recorded in the entry.')

_ids = {x['id'] for x in json.load(open(REGISTRY))['recipes']}
if a.recipe not in _ids:
    sys.exit(f'unknown recipe {a.recipe!r}; add it to registry.json first (as Experimental)')

if '\u2014' in ''.join(vars(a).get(k) or '' for k in ('title', 'description', 'how')):
    sys.exit('no em dashes')
if not a.private and not a.drive:
    sys.exit('--drive is required unless --private')
# session link: a real message link when we already have --message-id (legacy
# single-shot call, or a caller that somehow already knows it), otherwise a
# thread-only link plus pendingPost, filled in later by --finalize.
if a.message_id:
    session_url = f'https://discord.com/channels/{GUILD}/{a.thread_id}/{a.message_id}'
else:
    session_url = f'https://discord.com/channels/{GUILD}/{a.thread_id}'
e = {'date': a.date, 'time': a.time, 'title': a.title, 'series': a.series, 'length': a.length,
     'aspect': a.aspect, 'product': a.product,
     'description': 'Private.' if a.private else a.description,
     'how': a.how, 'skill': a.skill, 'recipe': a.recipe, 'rating': None, 'model': a.model,
     'tools': [t.strip() for t in a.tools.split(',') if t.strip()],
     'session': {'label': a.session_label, 'url': session_url},
     'private': a.private}
if not a.message_id:
    e['pendingPost'] = True
if a.local_master:
    e['fileHash'] = _file_hash(a.local_master)
if not a.private:
    e['qaStatus'] = _qa_status
    if _qa_findings:
        e['qaFindings'] = _qa_findings
    if _qa_status == 'Failed':
        e['how'] = e['how'] + f' QA FAILED: {", ".join(_qa_findings) or "see gate stamp"}. Listed per the hard rule that every posted video gets a Video Lab entry.'
if not a.private:
    m = re.search(r'/d/([^/?]+)', a.drive)
    e['driveId'] = m.group(1) if m else a.drive
d = json.load(open(DATA))
if any(v.get('driveId') and v.get('driveId') == e.get('driveId') for v in d['videos']):
    sys.exit('already in catalog: ' + e['driveId'])
if e.get('fileHash') and any(v.get('fileHash') == e['fileHash'] for v in d['videos']):
    sys.exit('already in catalog (same file hash), use --finalize instead of re-registering: ' + e['fileHash'])
d['videos'].append(e)
d['videos'].sort(key=lambda v: (v['date'], v['time']), reverse=True)
d['updated'] = date.today().isoformat()
json.dump(d, open(DATA, 'w'), indent=2, ensure_ascii=False)
print(f"added {a.title}; catalog now {len(d['videos'])} videos")
# Registration marker (P0): video_delivery_gate.py reads this sidecar
# before allowing a Discord post, so it can require both a Drive upload
# and a Video Lab entry as part of the same delivery.
if a.local_master:
    marker = {'title': a.title, 'driveId': e.get('driveId'), 'private': a.private,
              'qaStatus': e.get('qaStatus'), 'fileHash': e.get('fileHash'),
              'pendingPost': e.get('pendingPost', False)}
    try:
        json.dump(marker, open(a.local_master + '.videolab.json', 'w'), indent=2)
    except Exception:  # noqa: BLE001
        pass
if not a.private:
    sys.path.insert(0, __import__('os').path.dirname(__file__))
    from make_video_lab_thumb import thumb, REPO
    try:
        print(thumb(e['driveId'], REPO, a.local_master))
    except Exception as ex:
        sys.exit(f'entry added but THUMBNAIL FAILED, rerun make_video_lab_thumb.py {e["driveId"]}: {ex}')

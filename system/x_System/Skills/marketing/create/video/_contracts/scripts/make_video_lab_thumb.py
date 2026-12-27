#!/usr/bin/env python3
"""Make the Video Lab thumbnail for one or more Drive videos.

The Video Lab page (pages.example/your-page) shows a still frame from
the middle of each video plus a link that opens the Drive file in a new tab.
It never embeds the Drive player.

For each Drive file id: read its duration from Drive metadata, take the local
master if one is given (--local) or download the file to a temp dir with gws
(work account, then personal), grab the frame at 50 percent with ffmpeg, and
write public/images/video-lab/<driveId>.jpg in the owner-pages repo:
640 px wide for landscape and square, 360 px wide for vertical, aspect kept.
Downloads are deleted straight after the frame is taken.

Skip it only for entries marked private.

Usage:
  make_video_lab_thumb.py <driveId> [<driveId> ...] [--local PATH] [--repo DIR] [--force]
  make_video_lab_thumb.py --all [--repo DIR] [--jobs 4]   # every catalog entry missing a thumbnail
"""
import argparse, concurrent.futures as cf, json, os, subprocess, sys, tempfile

REPO = '__HOME__/Websites/owner-pages'
ACCOUNTS = ['~/.config/gws-work', '~/.config/gws-personal']
MAX_BYTES = 120_000  # a thumbnail must stay small; quality steps down until it fits


def gws(acct, params, out=None):
    env = dict(os.environ, GOOGLE_WORKSPACE_CLI_CONFIG_DIR=os.path.expanduser(acct))
    cmd = ['gws', 'drive', 'files', 'get', '--params', json.dumps(params)]
    if out:
        cmd += ['-o', out]
    return subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=1800)


def meta(fid):
    for acct in ACCOUNTS:
        r = gws(acct, {'fileId': fid, 'supportsAllDrives': True,
                       'fields': 'id,name,size,videoMediaMetadata'})
        if r.returncode == 0 and '{' in r.stdout:
            m = json.loads(r.stdout[r.stdout.index('{'):])
            if m.get('id') == fid:
                return acct, m
    raise RuntimeError(f'{fid}: not readable from work or personal Drive')


# Keep individual thumbnails compact rather than relying on a total folder cap, because the
# Video Lab folder grows with every video and a folder-size cap blocks new thumbnail commits.
# Every thumbnail is re-saved as a progressive JPEG at this quality when that is smaller; at card
# size it looks the same, and it keeps the average near 11 KB. A re-save that would make a
# near-blank frame read as flat to the QA keeps the original bytes.
THUMB_QUALITY = 45


def shrink(path):
    import io
    from PIL import Image
    im = Image.open(path).convert('RGB')
    buf = io.BytesIO()
    im.save(buf, 'JPEG', quality=THUMB_QUALITY, optimize=True, progressive=True)
    if buf.tell() >= os.path.getsize(path):
        return
    tmp = path + '.small'
    with open(tmp, 'wb') as fh:
        fh.write(buf.getvalue())
    if is_flat(tmp) and not is_flat(path):
        os.remove(tmp)
        return
    os.replace(tmp, path)


def is_flat(path):
    from PIL import Image, ImageStat
    # Judge the middle 70 percent only, so a HUD or border on an otherwise
    # empty transition frame does not count as content.
    im = Image.open(path).convert('L')
    w, h = im.size
    core = im.crop((int(w * .15), int(h * .15), int(w * .85), int(h * .85)))
    return ImageStat.Stat(core).stddev[0] < 6


def probe_duration(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                        '-of', 'default=nw=1:nk=1', path], capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def thumb(fid, repo=REPO, local=None, force=False):
    outdir = os.path.join(repo, 'public', 'images', 'video-lab')
    os.makedirs(outdir, exist_ok=True)
    out = os.path.join(outdir, f'{fid}.jpg')
    if os.path.exists(out) and not force:
        return f'{fid}: exists'
    try:
        acct, m = meta(fid)
    except RuntimeError:
        if not local:
            raise
        acct, m = None, {'name': os.path.basename(local)}   # the master is here: its size and length are read from the file below
    vm = m.get('videoMediaMetadata') or {}
    w, h = int(vm.get('width') or 16), int(vm.get('height') or 9)
    with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as td:
        src = local
        if not src:
            src = os.path.join(td, 'src' + os.path.splitext(m.get('name', 'x.mp4'))[1])
            r = gws(acct, {'fileId': fid, 'alt': 'media', 'supportsAllDrives': True}, out=src)
            if r.returncode != 0 or not os.path.exists(src) or os.path.getsize(src) == 0:
                raise RuntimeError(f'{fid}: download failed: {(r.stdout + r.stderr)[-200:]}')
        dur = int(vm.get('durationMillis') or 0) / 1000 or probe_duration(src)
        # Drive may lack videoMediaMetadata for minutes after an upload; falling back to 16x9 produces
        # wrong dimensions for vertical thumbnails (640x1138 fails thumb QA). Read the real size
        # from the file itself whenever Drive has not reported it.
        if not vm.get('width') or not vm.get('height'):
            pr = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height',
                                 '-of', 'csv=p=0', src], capture_output=True, text=True).stdout.strip().split(',')
            if len(pr) >= 2 and pr[0].isdigit() and pr[1].isdigit():
                w, h = int(pr[0]), int(pr[1])
        width = 360 if h > w else 640
        # Middle of the video first. If that frame is flat (a fade or a black or
        # white transition), step outwards from the middle until a real frame.
        for frac in (0.5, 0.45, 0.55, 0.4, 0.6, 0.35, 0.65, 0.3, 0.7):
            mid = dur * frac
            for q in (4, 6, 8, 11):
                r = subprocess.run(['ffmpeg', '-y', '-v', 'error', '-ss', f'{mid:.3f}', '-i', src,
                                    '-frames:v', '1', '-vf', f'scale={width}:-2', '-q:v', str(q), out],
                                   capture_output=True, text=True)
                if r.returncode != 0 or not os.path.exists(out):
                    raise RuntimeError(f'{fid}: ffmpeg failed: {r.stderr[-200:]}')
                if os.path.getsize(out) <= MAX_BYTES:
                    break
            if not is_flat(out):
                break
    shrink(out)
    return f'{fid}: ok {os.path.getsize(out)//1024} KB at {mid:.1f}s ({m.get("name")})'


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('ids', nargs='*')
    p.add_argument('--all', action='store_true', help='every public catalog entry and favourite example')
    p.add_argument('--local', help='local master for a single id (skips the download)')
    p.add_argument('--repo', default=REPO)
    p.add_argument('--force', action='store_true')
    p.add_argument('--jobs', type=int, default=4)
    a = p.parse_args()
    ids = list(a.ids)
    if a.all:
        d = json.load(open(os.path.join(a.repo, 'src/data/video-lab.json')))
        ids += [v['driveId'] for v in d['videos'] if v.get('driveId') and not v.get('private')]
        f = json.load(open(os.path.join(a.repo, 'src/data/video-favourites.json')))
        for k in ('always', 'challengers', 'retired'):
            for x in f.get(k, []):
                ex = x.get('example') or {}
                if ex.get('driveId') and not ex.get('private'):
                    ids.append(ex['driveId'])
    ids = list(dict.fromkeys(ids))
    if not ids:
        p.error('give drive ids or --all')
    if a.local and len(ids) != 1:
        p.error('--local works with exactly one id')
    fails = 0
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        futs = {ex.submit(thumb, i, a.repo, a.local, a.force): i for i in ids}
        for fu in cf.as_completed(futs):
            try:
                print(fu.result(), flush=True)
            except Exception as e:
                fails += 1
                print('FAIL', e, flush=True)
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()

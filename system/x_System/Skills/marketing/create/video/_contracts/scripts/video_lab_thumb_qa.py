#!/usr/bin/env python3
"""Image QA for Video Lab thumbnails (measurement only, never changes a pixel).

Runs before any commit of public/images/video-lab/*.jpg in the owner-pages repo
and writes /tmp/image-qa-report.json, the report the image QA commit gate reads
(same pattern as the blog-refresh image QA script). A thumbnail
is a real frame from the middle of our own video, so the AI-image checks in
image-qa-wrapper.py (background whitening) do not apply; these checks do:

  coverage      every public catalog entry and favourite example has a thumbnail
  privacy       no thumbnail exists for a private entry, and
                no orphan thumbnail exists for an id that is not in the catalog
  decodes       each file is a real, non-empty JPEG that opens
  dimensions    640 px wide (landscape or square) or 360 px wide (vertical),
                height within 3 percent of the entry's aspect ratio
  weight        each file under 120 KB. The folder total is reported, never judged:
                thumbnails lazy-load, so it does not affect page speed, and the
                host (Cloudflare Pages) has no folder or total size limit. It
                grows with every video, so a cap only blocks good commits.

  not_blank     the frame is not a flat black, white or single-colour frame
                (a mid-video fade would give a blank card); judged on the middle
                70 percent so a HUD or border does not count as content

Overall PASS only if every check passes. Exit code 0 on PASS, 1 on FAIL.

Usage: video_lab_thumb_qa.py [--repo DIR]
"""
import argparse, json, os, sys
from datetime import datetime
from PIL import Image, ImageStat

REPORT = '/tmp/image-qa-report.json'
MAX_BYTES = 120_000


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--repo', default='__HOME__/Websites/owner-pages')
    a = p.parse_args()
    d = json.load(open(os.path.join(a.repo, 'src/data/video-lab.json')))
    fav = json.load(open(os.path.join(a.repo, 'src/data/video-favourites.json')))
    folder = os.path.join(a.repo, 'public/images/video-lab')
    want, private_ids = {}, set()
    for v in d['videos']:
        if not v.get('driveId'):
            continue
        (private_ids.add(v['driveId']) if v.get('private') else want.setdefault(v['driveId'], v['aspect']))
    for k in ('always', 'challengers', 'retired'):
        for x in fav.get(k, []):
            ex = x.get('example') or {}
            if ex.get('driveId'):
                (private_ids.add(ex['driveId']) if ex.get('private') else want.setdefault(ex['driveId'], ex.get('aspect', '16:9')))
    have = {f[:-4] for f in os.listdir(folder) if f.endswith('.jpg')} if os.path.isdir(folder) else set()
    checks, bad = {}, {k: [] for k in ('decodes', 'dimensions', 'weight', 'not_blank')}
    missing = sorted(set(want) - have)
    leaked = sorted(have & private_ids)
    orphan = sorted(have - set(want) - private_ids)
    total = 0
    for i in sorted(have & set(want)):
        f = os.path.join(folder, i + '.jpg')
        n = os.path.getsize(f)
        total += n
        if n == 0 or n > MAX_BYTES:
            bad['weight'].append(f'{i} {n} bytes')
        try:
            im = Image.open(f)
            im.verify()
            im = Image.open(f).convert('RGB')
            if Image.open(f).format != 'JPEG':
                raise ValueError('not a JPEG')
        except Exception as e:
            bad['decodes'].append(f'{i} {e}')
            continue
        w, h = im.size
        aw, ah = map(float, want[i].split(':'))
        exp_w = 360 if ah > aw else 640
        exp_h = exp_w * ah / aw
        if w != exp_w or abs(h - exp_h) / exp_h > 0.03:
            bad['dimensions'].append(f'{i} {w}x{h}, expected {exp_w}x{round(exp_h)} for {want[i]}')
        g = im.convert('L')
        st = ImageStat.Stat(g.crop((int(w * .15), int(h * .15), int(w * .85), int(h * .85))))
        if st.stddev[0] < 6:
            bad['not_blank'].append(f'{i} flat frame (luma mean {st.mean[0]:.0f}, spread {st.stddev[0]:.1f})')
    checks['coverage'] = {'status': 'FAIL' if missing else 'PASS',
                          'detail': f'{len(want) - len(missing)} of {len(want)} public videos have a thumbnail' + (f'; missing {missing[:10]}' if missing else '')}
    checks['privacy'] = {'status': 'FAIL' if leaked or orphan else 'PASS',
                         'detail': f'{len(private_ids)} private entries, 0 thumbnails allowed; leaked {leaked}; orphans {orphan[:10]}'}
    for k, lst in bad.items():
        checks[k] = {'status': 'FAIL' if lst else 'PASS', 'detail': f'{len(lst)} problem(s)' + (f': {lst[:10]}' if lst else '')}
    checks['weight']['detail'] += f'; folder {total // 1024} KB (no limit)'
    overall = 'PASS' if all(c['status'] == 'PASS' for c in checks.values()) else 'FAIL'
    report = {'overall': overall, 'timestamp': datetime.now().isoformat(timespec='seconds'),
              'runner': 'marketing/create/video/_contracts/scripts/video_lab_thumb_qa.py',
              'note': 'measurement only; no pixel mutation performed', 'scope': folder, 'checks': checks}
    json.dump(report, open(REPORT, 'w'), indent=2)
    print(json.dumps(report, indent=2))
    sys.exit(0 if overall == 'PASS' else 1)


if __name__ == '__main__':
    main()

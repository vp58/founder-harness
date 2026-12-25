#!/usr/bin/env python3
"""Record the owner's 1 to 5 rating for a Video Lab video (Video System Plan step 3).

Usage: rate_video.py --title "<exact Lab title>" --rating 4 [--note "their words"] [--aspect 9:16]
Writes rating, ratedAt and ratingNote into the Lab data file. Does not commit or deploy:
afterwards commit in the your-pages repo, push, then ./deploy.sh.
A 4 or 5 (or an explicit pick) also belongs in reference/preferences.md under
"What they picked"; a 1 or 2 under "What they rejected". The router explains the rules.
"""
import argparse, json, sys
from datetime import datetime
DATA = '__HOME__/Websites/your-pages/src/data/video-lab.json'

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument('--title', required=True, help='exact title as shown in the Video Lab')
p.add_argument('--rating', required=True, type=int, choices=[1, 2, 3, 4, 5])
p.add_argument('--note', default='', help="the owner's reason, in their words")
p.add_argument('--aspect', help='only rate the cut with this aspect when a title has several')
a = p.parse_args()
if chr(0x2014) in a.note:
    sys.exit('no em dashes')
d = json.load(open(DATA))
hits = [v for v in d['videos'] if v['title'] == a.title and (not a.aspect or v.get('aspect') == a.aspect)]
if not hits:
    close = [v['title'] for v in d['videos'] if a.title.lower() in v['title'].lower()][:10]
    sys.exit('no exact title match. Close matches: ' + '; '.join(close))
now = datetime.now().strftime('%Y-%m-%d %H:%M')
for v in hits:
    v['rating'] = a.rating
    v['ratedAt'] = now
    if a.note:
        v['ratingNote'] = a.note
json.dump(d, open(DATA, 'w'), indent=2, ensure_ascii=False)
print(f"rated {len(hits)} entr{'y' if len(hits) == 1 else 'ies'} '{a.title}' = {a.rating}")

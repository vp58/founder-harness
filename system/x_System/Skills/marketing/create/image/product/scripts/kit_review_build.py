"""Rebuild the YourProduct team social kit review page from the live kit Drive tree.

If using Drive, run after a new kit batch arrives. Commit owner-pages and run ./deploy.sh only with the owner's approval.
Example page: https://pages.example/your-page/ (require private access and noindex).

Output: catalog.json (groups of size variants under one source image) and
thumbnails in <site>/public/<slug>/img/<fileId>.webp (gitignored, never committed).
"""
import io, json, re, sys, urllib.request, urllib.parse, concurrent.futures as cf, pathlib
sys.path.insert(0, '__HARNESS_HOME__/x_System/Scripts')
from google_token_supplier import PROFILES, supply
from PIL import Image

HERE = pathlib.Path(__file__).resolve().parent
SLUG = 'kit-review-PRIVATE-SLUG'
CATALOG = HERE.parent / 'data' / 'kit_review_catalog.json'
SITE = pathlib.Path('__HOME__/Websites/review-pages')
IMG = SITE / 'public' / SLUG / 'img'
IMG.mkdir(parents=True, exist_ok=True)
ROOT = 'GOOGLE_FILE_ID'

t = supply(PROFILES['work'], 'https://www.googleapis.com/auth/drive'); tok = getattr(t, 'value', None) or t
H = {'Authorization': 'Bearer ' + tok}


def ls(fid):
    out, pt = [], None
    while True:
        q = {'q': f"'{fid}' in parents and trashed=false", 'pageSize': 1000, 'supportsAllDrives': 'true',
             'includeItemsFromAllDrives': 'true',
             'fields': 'nextPageToken,files(id,name,mimeType,webViewLink,thumbnailLink,md5Checksum,size,modifiedTime,imageMediaMetadata(width,height))'}
        if pt: q['pageToken'] = pt
        d = json.load(urllib.request.urlopen(urllib.request.Request(
            'https://www.googleapis.com/drive/v3/files?' + urllib.parse.urlencode(q), headers=H), timeout=60))
        out += d['files']; pt = d.get('nextPageToken')
        if not pt: return out


rows, folders = [], {}
def walk(fid, path):
    for f in ls(fid):
        if f['mimeType'] == 'application/vnd.google-apps.folder':
            folders['/'.join(path + [f['name']])] = f['webViewLink']
            walk(f['id'], path + [f['name']])
        elif f['mimeType'].startswith('image/'):
            f['path'] = path; rows.append(f)
walk(ROOT, [])

SUFFIXES = sorted(['zoom-meet-background', 'youtube-banner', 'x-post', 'x-header', 'story', 'linkedin-post',
    'linkedin-banner', 'instagram-facebook-square', 'instagram-linkedin-facebook-portrait', 'facebook-post',
    'facebook-cover', 'instagram-story', 'instagram-portrait', 'instagram-square', 'instagram', 'video-call-background',
    'linkedin', 'x'], key=len, reverse=True)
TYPES = ['launch-day-post-image', 'video-call-background', 'linkedin-featured', 'linkedin-banner', 'x-header',
         'post-image', 'profile-frame']
IND_THEME = {'b': 'Banner scenes', 'p': 'Post images', 'f': 'LinkedIn Featured cards', 'm': 'Video call backgrounds'}
TYPE_THEME = {'linkedin-banner': 'Banner scenes', 'x-header': 'Banner scenes', 'post-image': 'Post images',
              'video-call-background': 'Video call backgrounds', 'linkedin-featured': 'LinkedIn Featured cards',
              'profile-frame': 'Profile photo frames', 'launch-day-post-image': 'Post images'}
TYPE_LABEL = {'linkedin-banner': 'LinkedIn banner', 'x-header': 'X header', 'post-image': 'Post image',
              'video-call-background': 'Video call background', 'linkedin-featured': 'LinkedIn Featured',
              'profile-frame': 'Profile frame', 'launch-day-post-image': 'Launch day post'}

ind_scene_theme = {}
for r in rows:
    m = re.match(r'product-more20-([a-z])\d+-(.+?)(-\d+x\d+)?\.\w+$', r['name'])
    if m:
        base = m.group(2)
        for s in SUFFIXES:
            if base.endswith('-' + s): base = base[:-len(s) - 1]; break
        ind_scene_theme[base] = IND_THEME[m.group(1)]
dt1 = set()
for r in rows:
    if r['path'][-1:] == ['YourProduct Time adventures']:
        n = re.sub(r'-\d+x\d+\.\w+$', '', r['name'])
        for ty in TYPES:
            if n.startswith('product-' + ty + '-'): dt1.add(n[len('product-' + ty + '-'):])


def strip_suffix(n):
    for s in SUFFIXES:
        if n.endswith('-' + s): return n[:-len(s) - 1], s
    return n, ''


def classify(r):
    path = '/'.join(r['path']); name = r['name']
    n = re.sub(r'\.\w+$', '', name); n = re.sub(r'-(\d+x\d+|1080)$', '', n)
    w = (r.get('imageMediaMetadata') or {}).get('width'); h = (r.get('imageMediaMetadata') or {}).get('height')
    folder = r['path'][-1] if r['path'] else ''
    size_label = re.sub(r'\s*\d+x\d+$', '', folder) if re.search(r'\d+x\d+$', folder) else ''
    if 'Archive' in path:
        base, _ = strip_suffix(n.replace('product-abstract-', ''))
        return 'abstract', 'Abstract set', 'abs:' + base, base, size_label or 'Banner'
    if path.startswith('Images/Covers'):
        m = re.match(r'product-cover-(youtube|x|linkedin|facebook)-(.+)$', n)
        theme = m.group(2)
        abstract = {'blue-tide', 'the-eyes', 'peek', 'paw-trail', 'paw-pattern', 'night-sky'}
        return 'covers', ('Abstract covers' if theme in abstract else 'YourProduct scene covers'), 'cover:' + theme, theme, size_label
    if path.startswith('Images/Meet YourProduct'):
        return 'meetdash', 'Email hero', 'meet:' + n, n.replace('meet-product-email-hero', 'hero').strip('-') or 'hero', f'{w}x{h}'
    if n.startswith('product-more20-'):
        m = re.match(r'product-more20-([a-z])\d+-(.+)$', n)
        base, _ = strip_suffix(m.group(2))
        return 'industry', IND_THEME[m.group(1)], 'ind:' + base, base, size_label
    if n.startswith('product-time-'):
        base, _ = strip_suffix(n[len('product-time-'):])
        b = 'dashtime' if base in dt1 else 'dashtime2'
        return b, 'Adventure scenes', 'dt:' + base, base, size_label
    ty = next((t for t in TYPES if n == 'product-' + t or n.startswith('product-' + t + '-')), None)
    scene = n[len('product-' + ty):].strip('-') if ty else n
    label = TYPE_LABEL.get(ty, 'Image')
    if folder == 'YourProduct Time adventures':
        return 'dashtime', 'Adventure scenes', 'dt:' + scene, scene, label
    if scene in ind_scene_theme:
        return 'industry', ind_scene_theme[scene], 'ind:' + scene, scene, label
    if ty == 'profile-frame':
        return 'kit', 'Profile photo frames', 'kit:frame-' + scene, 'frame ' + scene, label
    return 'kit', TYPE_THEME.get(ty, 'Images'), 'kit:' + (scene or ('launch-day' if ty == 'launch-day-post-image' else 'video-call')), scene or ('launch day' if ty == 'launch-day-post-image' else 'video call'), label


BATCHES = [
    ('covers', 'Generated social covers', 'Platform-specific covers for LinkedIn, X, Facebook and YouTube.', 'Images/Covers'),
    ('dashtime2', 'YourProduct Time adventures 2', 'Adventure scenes in every social size.', 'Images/Every social size'),
    ('dashtime', 'YourProduct Time adventures', 'Adventure scenes.', 'Images/YourProduct Time adventures'),
    ('industry', 'Industry scenes', 'Industry scenes based on the character bible and the YourProduct image skill.', 'Images'),
    ('kit', 'Original kit', 'Banners, post image, video call background and profile frames.', 'Images'),
    ('meetdash', 'Meet YourProduct email hero', 'Hero options for the Meet YourProduct email, kept in the kit folder.', 'Images/Meet YourProduct email hero'),
    ('abstract', 'Abstract set, code-drawn (archived)', 'Archived for reference.', 'Images/Archive - code-drawn abstract set (do not use)'),
]
PREF = ['X post', 'Post image', 'LinkedIn post', 'Facebook post', 'Zoom and Meet background', 'Video call background',
        'YouTube banner', 'YouTube channel art', 'X header', 'Facebook cover', 'LinkedIn banner']

groups = {}
for r in rows:
    b, theme, key, title, label = classify(r)
    g = groups.setdefault(key, {'id': re.sub(r'[^a-z0-9]+', '-', key.lower()).strip('-'), 'batch': b, 'theme': theme,
                                'title': title.replace('-', ' ').strip(), 'variants': []})
    md = r.get('imageMediaMetadata') or {}
    g['variants'].append({'fid': r['id'], 'name': r['name'], 'label': label or 'Image', 'w': md.get('width'),
                          'h': md.get('height'), 'view': r['webViewLink'], 'thumb': r.get('thumbnailLink'),
                          'folder': '/'.join(r['path'])})

for g in groups.values():
    seen = set(); vs = []
    for v in sorted(g['variants'], key=lambda v: (v['label'] in ('Banner', 'Image'), v['label'], v['name'])):
        k = (v['w'], v['h'])
        if k in seen: continue
        seen.add(k); vs.append(v)
    g['variants'] = vs
    g['primary'] = min(range(len(vs)), key=lambda i: PREF.index(vs[i]['label']) if vs[i]['label'] in PREF else 99)
    t = g['title']
    t = re.sub(r'^\d+\s+', '', t)
    g['title'] = t[:1].upper() + t[1:]


def thumb(v):
    out = IMG / (v['fid'] + '.webp')
    if out.exists() and out.stat().st_size > 0: return True
    url = re.sub(r'=s\d+$', '', v['thumb'] or '') + '=s960' if v.get('thumb') else None
    data = None
    for u in [url, f"https://www.googleapis.com/drive/v3/files/{v['fid']}?alt=media&supportsAllDrives=true"]:
        if not u: continue
        try:
            data = urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=120).read(); break
        except Exception:
            continue
    if not data: return False
    im = Image.open(io.BytesIO(data)).convert('RGB'); im.thumbnail((960, 960))
    im.save(out, 'WEBP', quality=80, method=5)
    return True

allv = [v for g in groups.values() for v in g['variants']]
with cf.ThreadPoolExecutor(8) as ex:
    ok = list(ex.map(thumb, allv))
fail = [v['name'] for v, o in zip(allv, ok) if not o]
for v in allv: v.pop('thumb', None)

order = {b[0]: i for i, b in enumerate(BATCHES)}
gl = sorted(groups.values(), key=lambda g: (order[g['batch']], g['theme'], g['title']))
cat = {'slug': SLUG, 'built': __import__('datetime').datetime.now().isoformat(timespec='minutes'),
       'drive_root': 'https://drive.google.com/drive/folders/' + ROOT,
       'batches': [{'id': b, 'title': t, 'blurb': d, 'folder': folders.get(p, 'https://drive.google.com/drive/folders/' + ROOT)} for b, t, d, p in BATCHES],
       'groups': gl}
CATALOG.write_text(json.dumps(cat, indent=1))
t = (HERE / 'kit_review_template.html').read_text().replace('<script type="application/json" id="catalog">', '<script type="application/json" id="catalog" is:inline>')
t = t.replace('__CATALOG__', json.dumps(cat, separators=(',', ':')).replace('</', '<\\/'))
(SITE / 'src' / 'pages' / SLUG).mkdir(exist_ok=True)
(SITE / 'src' / 'pages' / SLUG / 'index.astro').write_text(t)
from collections import Counter
print('files', len(rows), 'variants', len(allv), 'groups', len(gl), 'thumb fails', fail[:5], len(fail))
print(Counter(g['batch'] for g in gl))

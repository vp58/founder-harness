#!/usr/bin/env python3
"""Prove a copy job changed only words.

usage: copy_only_diff.py BEFORE_DIR AFTER_DIR   (same file names in both, raw HTML)
Compares the tag structure of each page (tags, nesting, classes, ids, links, images) and
lists the words that changed. Exit 0: structure identical. Exit 1: something else moved.
"""
import difflib, re, sys
from html.parser import HTMLParser
from pathlib import Path

WORD_ATTRS = {'alt', 'title', 'aria-label', 'placeholder', 'content', 'datetime'}
HASH = re.compile(r'(/_astro/[^"\'\s]*)\.[A-Za-z0-9_-]{8}(?=\.(?:js|css|webp|png|svg|jpg|woff2?)\b)')
SCOPE = re.compile(r'(data-astro-cid-|astro-)[a-z0-9]{6,}')


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags, self.words, self.skip = [], [], None

    def handle_starttag(self, tag, attrs):
        keep = []
        for k, v in attrs:
            v = SCOPE.sub('scope', HASH.sub(r'\1.H', v or ''))
            if k in WORD_ATTRS:
                self.words.append(f'[{k}] {v}')
                v = ''
            keep.append(f'{SCOPE.sub("scope", k)}={v}')
        self.tags.append(f'<{tag} {" ".join(sorted(keep))}>')
        if tag in ('script', 'style'):
            self.skip = tag

    def handle_endtag(self, tag):
        self.tags.append(f'</{tag}>')
        self.skip = None

    def handle_data(self, data):
        t = ' '.join(data.split())
        if t and not self.skip:
            self.words.append(t)


def load(path):
    p = Page()
    p.feed(path.read_text())
    return p


def main(before, after):
    bad = 0
    files = sorted(Path(before).glob('*.html'))
    if not files:
        sys.exit('no pages in ' + before)
    for f in files:
        g = Path(after) / f.name
        if not g.exists():
            print(f'{f.name}: MISSING after'); bad = 1; continue
        a, b = load(f), load(g)
        moved = [l for l in difflib.unified_diff(a.tags, b.tags, lineterm='', n=0) if l[:1] in '+-' and l[:3] not in ('+++', '---')]
        words = [l for l in difflib.unified_diff(a.words, b.words, lineterm='', n=0) if l[:1] in '+-' and l[:3] not in ('+++', '---')]
        print(f'{f.name}: {len(a.tags)} tags, structure {"IDENTICAL" if not moved else "CHANGED"}, {len(words)} word lines differ')
        for l in moved[:20]:
            print('   STRUCTURE', l[:220])
        if '-v' in sys.argv:
            for l in words:
                print('  ', l[:260])
        bad |= bool(moved)
    return bad


if __name__ == '__main__':
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1], sys.argv[2]))

#!/usr/bin/env python3
"""Create a Google Doc from a Markdown or text file through the headless guard.

    create_google_doc.py --title "YourProduct Teams Video Audit" --file note.md \
        [--profile work] [--share anyone-reader] [--share user:reader:name@example.com]

Runs only reviewed routes via x_System/Scripts/gws-acct (explicit profile, no
native gws, no keychain dialog): docs documents create, docs documents
batchUpdate (text insertion plus heading, bold and link styling), drive
permissions create (anyone-with-link reader, or a named user with
notifications forced off), then reads the document and its permissions back.
Prints one JSON object: documentId, url, title, permission verdicts and an
unauthenticated HTTP status for the link.

Markdown handled: `#`/`##`/`###` headings, `**bold**`, `[text](https://url)`,
`- ` and `* ` bullets (rendered as a bullet character, no list structure),
blank lines. YAML front matter (a leading --- block) is dropped. Everything
else is inserted as plain text. Docs indexes count UTF-16 code units, so the
offsets below are computed on UTF-16 lengths.
"""
import os, argparse
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

VAULT = Path(__file__).resolve().parents[6]
GWS_ACCT = VAULT / 'x_System' / 'Scripts' / 'gws-acct'
HEADING = {1: 'HEADING_1', 2: 'HEADING_2', 3: 'HEADING_3', 4: 'HEADING_4'}
INLINE = re.compile(r'\*\*(.+?)\*\*|\[([^\]]+)\]\((https://[^\s)]+)\)')
MAX_PER_INSERT = 100_000


def u16(text):
    return len(text.encode('utf-16-le')) // 2


def gws(profile, *route_and_options):
    proc = subprocess.run(['/bin/bash', str(GWS_ACCT), profile, *route_and_options],
                          capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=90)
    if proc.returncode:
        sys.exit('guard refused %s: %s' % (' '.join(route_and_options[:4]), proc.stderr.strip()[:200]))
    try:
        return json.loads(proc.stdout)
    except ValueError:
        sys.exit('guard returned non-JSON for %s' % ' '.join(route_and_options[:4]))


def strip_front_matter(text):
    if text.startswith('---\n'):
        end = text.find('\n---\n', 4)
        if end != -1:
            return text[end + 5:]
    return text


def render(markdown):
    """Return (plain_text, paragraph_styles, text_styles) with 1-based Doc indexes."""
    plain, para, spans = [], [], []
    cursor = 1  # Docs body starts at index 1
    for raw in strip_front_matter(markdown).splitlines():
        line = raw.rstrip()
        style = None
        m = re.match(r'^(#{1,4})\s+(.*)$', line)
        if m:
            style, line = HEADING[len(m.group(1))], m.group(2).strip()
        elif re.match(r'^\s*[-*]\s+', line):
            line = re.sub(r'^\s*[-*]\s+', '• ', line)
        # Inline markup -> plain text plus style spans.
        out, pos = '', 0
        for im in INLINE.finditer(line):
            out += line[pos:im.start()]
            if im.group(1) is not None:
                start = cursor + u16(out)
                out += im.group(1)
                spans.append((start, cursor + u16(out), {'bold': True}))
            else:
                start = cursor + u16(out)
                out += im.group(2)
                spans.append((start, cursor + u16(out), {'link': {'url': im.group(3)}}))
            pos = im.end()
        out += line[pos:]
        out += '\n'
        if style:
            para.append((cursor, cursor + u16(out), style))
        plain.append(out)
        cursor += u16(out)
    return ''.join(plain), para, spans


def requests_for(text, para, spans):
    reqs, index, offset = [], 1, 0
    while offset < len(text):
        chunk = text[offset:offset + MAX_PER_INSERT]
        reqs.append({'insertText': {'location': {'index': index}, 'text': chunk}})
        index += u16(chunk)
        offset += len(chunk)
    for start, end, style in para:
        reqs.append({'updateParagraphStyle': {'range': {'startIndex': start, 'endIndex': end},
                                              'paragraphStyle': {'namedStyleType': style},
                                              'fields': 'namedStyleType'}})
    for start, end, style in spans:
        if end > start:
            reqs.append({'updateTextStyle': {'range': {'startIndex': start, 'endIndex': end},
                                             'textStyle': style, 'fields': ','.join(style)}})
    return reqs


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--title', required=True)
    ap.add_argument('--file', required=True)
    ap.add_argument('--profile', default='work', choices=['work', 'personal'])
    ap.add_argument('--folder', help='destination folder id; My Drive root is never a home (routing.md). '
                    'YourProduct content, trackers and strategy go to their YourProduct drive folder.')
    ap.add_argument('--share', action='append', default=[],
                    help='anyone-reader, or user:<reader|commenter|writer>:<email>')
    args = ap.parse_args()
    markdown = Path(args.file).read_text(encoding='utf-8')
    sys.path.insert(0, str(VAULT / 'x_System/Scripts'))
    import owner_settings
    if 'operator-style' in owner_settings.packs():      # wording checks belong to that pack
        if '\u2014' in markdown or '\u2014' in args.title:
            sys.exit('em dash found in the source; fix the note before publishing')
        sys.path.insert(0, str(VAULT / 'x_System/Skills/marketing/create/google-docs/scripts'))
        from trace_marker_check import assert_no_trace_markers
        assert_no_trace_markers(args.title + '\n' + markdown, context=f"Google Doc '{args.title}'")
    text, para, spans = render(markdown)
    if not text.strip():
        sys.exit('nothing to insert')

    created = gws(args.profile, 'docs', 'documents', 'create', '--json', json.dumps({'title': args.title}))
    doc_id = created.get('documentId')
    if not doc_id:
        sys.exit('create returned no documentId')
    reqs = requests_for(text, para, spans)
    for start in range(0, len(reqs), 400):
        gws(args.profile, 'docs', 'documents', 'batchUpdate', '--params', json.dumps({'documentId': doc_id}),
            '--json', json.dumps({'requests': reqs[start:start + 400]}))

    url = 'https://docs.google.com/document/d/%s/edit' % doc_id
    folder_ok = None
    if args.folder:      # before anyone gets access, so a failure here leaves a private document
        print('created %s, now moving it to its folder' % url, file=sys.stderr)
        def parents():
            return gws(args.profile, 'drive', 'files', 'get', '--params', json.dumps({'fileId': doc_id, 'fields': 'parents', 'supportsAllDrives': True})).get('parents') or []
        gws(args.profile, 'drive', 'files', 'update', '--params', json.dumps({
            'fileId': doc_id, 'addParents': args.folder, 'removeParents': ','.join(parents()), 'supportsAllDrives': True}))
        folder_ok = args.folder in parents()

    shares = []
    for spec in args.share:
        if spec == 'anyone-reader':
            body = {'role': 'reader', 'type': 'anyone'}
        elif spec.startswith('user:'):
            _, role, email = spec.split(':', 2)
            body = {'role': role, 'type': 'user', 'emailAddress': email}
        else:
            sys.exit('unknown --share form: %s' % spec)
        result = gws(args.profile, 'drive', 'permissions', 'create', '--params',
                     json.dumps({'fileId': doc_id, 'sendNotificationEmail': False,
                                 'fields': 'id,type,role,emailAddress'}), '--json', json.dumps(body))
        shares.append(result)

    doc = gws(args.profile, 'docs', 'documents', 'get', '--params', json.dumps({'documentId': doc_id}))
    body_text = ''.join(
        run.get('textRun', {}).get('content', '')
        for el in doc.get('body', {}).get('content', [])
        for run in el.get('paragraph', {}).get('elements', []))
    perms = gws(args.profile, 'drive', 'permissions', 'list', '--params',
                json.dumps({'fileId': doc_id, 'fields': 'permissions(id,type,role,emailAddress)'}))
    status = None
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=20) as resp:
            status = resp.status
            html = resp.read(200_000).decode('utf-8', 'replace')
            anonymous_render = ('docs.google.com/document/d/' in html and 'accounts.google.com' not in resp.geturl())
    except Exception as error:  # noqa: BLE001
        status, anonymous_render = 'error: %s' % error, False
    if not args.folder and re.search(r'\byourproduct\b', args.title, re.I):
        print('WARNING: YourProduct doc created in My Drive root. Pass --folder with its YourProduct drive folder (routing.md).', file=sys.stderr)
    print(json.dumps({
        'documentId': doc_id, 'url': url, 'title': doc.get('title'), 'folder': args.folder, 'folder_verified': folder_ok,
        'inserted_chars': len(text), 'readback_chars': len(body_text),
        'readback_matches': body_text.strip() == text.strip(),
        'permissions': perms.get('permissions', []), 'shares_applied': shares,
        'anonymous_http_status': status, 'anonymous_render': anonymous_render,
    }, indent=1))


if __name__ == '__main__':
    main()

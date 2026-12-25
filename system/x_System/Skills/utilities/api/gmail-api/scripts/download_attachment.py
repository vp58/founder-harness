#!/usr/bin/python3
"""Download Gmail attachments (PDFs, Office files, images) headlessly, read-only.

Uses the reviewed account-bound token supplier (gmail.readonly) and the Gmail
v1 REST API. No gws binary, no keyring, no prompt; a credential problem fails
with a fixed reason code. Read the saved PDF afterwards with the Read tool
(pages param for long files) or pdftotext; scanned PDFs need page images
(pdftoppm) because pdftotext returns nothing for them.

Usage:
  download_attachment.py <message-id> <out-dir> [--account work|personal]
                         [--match SUBSTRING]   # only filenames containing it
"""
import os as _os
_HARNESS = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../../../../.."))      # this folder, wherever it is
import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, (_HARNESS + "/x_System/Scripts"))
from google_token_supplier import PROFILES, TokenUnavailable, supply  # noqa: E402

SCOPE = 'https://www.googleapis.com/auth/gmail.readonly'
BASE = 'https://gmail.googleapis.com/gmail/v1/users/me/messages/'


def get(url, token):
    last = None
    for seconds in (15, 30, 45):
        req = urllib.request.Request(url, headers={'Authorization': 'Bearer ' + token})
        try:
            with urllib.request.urlopen(req, timeout=seconds) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            sys.exit('gmail failed: google http %s' % e.code)
        except Exception as e:  # transient transport failure, retry
            last = type(e).__name__
    sys.exit('gmail failed: transport %s' % last)


def parts(payload):
    yield payload
    for p in payload.get('parts', []) or []:
        yield from parts(p)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('message_id')
    ap.add_argument('out_dir')
    ap.add_argument('--account', default='work', choices=sorted(PROFILES))
    ap.add_argument('--match', default='')
    a = ap.parse_args()
    try:
        token = supply(PROFILES[a.account], SCOPE).value
    except TokenUnavailable as e:
        sys.exit('gmail unavailable: %s' % e)
    msg = get(BASE + a.message_id + '?format=full', token)
    os.makedirs(a.out_dir, exist_ok=True)
    saved = 0
    for p in parts(msg.get('payload', {})):
        name = p.get('filename') or ''
        body = p.get('body', {})
        if not name or a.match.lower() not in name.lower():
            continue
        if body.get('attachmentId'):
            data = get(BASE + a.message_id + '/attachments/' + body['attachmentId'], token)['data']
        elif body.get('data'):
            data = body['data']
        else:
            continue
        raw = base64.urlsafe_b64decode(data + '=' * (-len(data) % 4))
        path = os.path.join(a.out_dir, os.path.basename(name))
        # Inline images often share one filename (image.png); never overwrite
        # an earlier part, or attachments are silently lost.
        stem, ext = os.path.splitext(path)
        n = 1
        while os.path.exists(path):
            path = '%s-%d%s' % (stem, n, ext)
            n += 1
        with open(path, 'wb') as f:
            f.write(raw)
        saved += 1
        print('saved %d bytes %s' % (len(raw), path))
    if not saved:
        print('no attachments matched')


if __name__ == '__main__':
    main()

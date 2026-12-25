#!/usr/bin/python3
"""Export a Google Doc, Sheet or Slides file (PDF by default), or download a
stored Drive file such as an uploaded PDF (--download), headlessly.

Uses the reviewed account-bound token supplier and the Drive v3 REST export
endpoint. Use this route for headless exports. `gws-acct ... drive files
export` is refused by the headless guard with `route_not_reviewed`, and bare
`gws` can block on the native keyring. Never prompts; a credential problem
fails with a fixed reason code.

Usage:
  export_file.py <file-id-or-url> <out-path|-> [--account work|personal]
                 [--mime application/pdf | text/markdown | text/plain | text/csv]
                 [--download]
Read the PDF afterwards with the Read tool (pages param for long files) or
pdftotext.
Then render pages for a screenshot, for example:
  pdftoppm -png -r 110 out.pdf x_System/Attachments/<name>
"""
import os as _os
_HARNESS = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../../../../.."))      # this folder, wherever it is
import argparse
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, (_HARNESS + "/x_System/Scripts"))
from google_token_supplier import PROFILES, TokenUnavailable, supply  # noqa: E402

SCOPE = 'https://www.googleapis.com/auth/drive.readonly'
ATTEMPT_SECONDS = (15, 30, 45)


def file_id(raw):
    m = re.search(r'/d/([A-Za-z0-9_-]+)', raw)
    return m.group(1) if m else raw


class ExportFailed(Exception):
    """Fixed reason text, never a credential."""


def export(file, account='work', mime='application/pdf', download=False):
    """Return (bytes, account_email). Raises ExportFailed with a reason.

    download=True fetches a stored binary (an uploaded PDF, docx, image)
    as-is via alt=media instead of converting a Google-native file.
    """
    try:
        token = supply(PROFILES[account], SCOPE)
    except TokenUnavailable as e:
        raise ExportFailed('export unavailable: %s' % e) from None
    if download:
        url = 'https://www.googleapis.com/drive/v3/files/%s?%s' % (
            file_id(file), urllib.parse.urlencode({'alt': 'media', 'supportsAllDrives': 'true'}))
    else:
        url = 'https://www.googleapis.com/drive/v3/files/%s/export?%s' % (
            file_id(file), urllib.parse.urlencode({'mimeType': mime}))
    last = None
    for seconds in ATTEMPT_SECONDS:
        req = urllib.request.Request(url, headers={'Authorization': 'Bearer ' + token.value})
        try:
            with urllib.request.urlopen(req, timeout=seconds) as r:
                return r.read(), token.email
        except urllib.error.HTTPError as e:
            raise ExportFailed('export failed: google http %s' % e.code) from None
        except Exception as e:  # transient transport failure, retry
            last = type(e).__name__
    raise ExportFailed('export failed: transport %s' % last)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('file')
    ap.add_argument('out')
    ap.add_argument('--account', default='work', choices=sorted(PROFILES))
    ap.add_argument('--mime', default='application/pdf',
                    help='application/pdf, text/markdown, text/plain, text/csv, '
                         'application/vnd.openxmlformats-officedocument.wordprocessingml.document, ...')
    ap.add_argument('--download', action='store_true',
                    help='fetch a stored file (uploaded PDF, docx, image) as-is instead of exporting')
    a = ap.parse_args()
    try:
        data, email = export(a.file, a.account, a.mime, a.download)
    except ExportFailed as e:
        sys.exit(str(e))
    if a.out == '-':
        sys.stdout.buffer.write(data)
        return
    with open(a.out, 'wb') as f:
        f.write(data)
    print('exported %d bytes as %s to %s' % (len(data), email, a.out))


if __name__ == '__main__':
    main()

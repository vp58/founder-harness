#!/usr/bin/env python3
"""Set a YouTube channel's profile through the API, then read it back.

Covers what the API can write: banner, description, search keywords, country,
default language and the "not made for kids" setting. YouTube has no API for the
profile picture, the profile links or the contact email: those stay in YouTube
Studio > Customization.

Profiles live in a JSON file: {label: {channel_id, refresh_secret, lang, country,
description, keywords[], banner}}. Banner is a 2560x1440 image under 6 MB;
desktop shows only the middle 423 pixels of its height.

  channel_profile.py PROFILES.json LABEL            apply, read back
  channel_profile.py PROFILES.json LABEL --check    read only, list differences
  channel_profile.py PROFILES.json LABEL --text-only   everything but the banner

Refuses to write unless the token resolves to the profile's channel_id.
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import yt_publish as y  # noqa: E402

API = "https://www.googleapis.com/youtube/v3/"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3/channelBanners/insert?uploadType=media"


def call(tok, url, body=None, method=None, ctype="application/json"):
    data = body if isinstance(body, bytes) or body is None else json.dumps(body).encode()
    for i in range(6):
        req = urllib.request.Request(url, data=data, method=method,
                                     headers={"Authorization": f"Bearer {tok}", "Content-Type": ctype})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code < 500:
                raise SystemExit(f"YouTube refused ({e.code}): {e.read().decode()[:600]}")
        except (urllib.error.URLError, OSError) as e:
            print(f"retry {i + 1}: {e}", file=sys.stderr)
        time.sleep(3)
    raise SystemExit("no answer from YouTube after 6 tries")


def read(tok):
    q = urllib.parse.urlencode({"part": "id,snippet,brandingSettings,status", "mine": "true"})
    return call(tok, API + "channels?" + q)["items"][0]


def keywords(words):
    return " ".join(f'"{w}"' if " " in w else w for w in words)


def differences(p, ch):
    c = ch["brandingSettings"]["channel"]
    want = {"description": p["description"], "country": p["country"],
            # YouTube stores a channel's pt-BR as pt
            "defaultLanguage": p["lang"].split("-")[0],
            "keywords": keywords(p["keywords"])}
    bad = [k for k, v in want.items() if (c.get(k) or "").strip() != v.strip()]
    if not ch["brandingSettings"].get("image", {}).get("bannerExternalUrl"):
        bad.append("banner")
    if ch["status"].get("selfDeclaredMadeForKids") is not False:
        bad.append("selfDeclaredMadeForKids")
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("profiles")
    ap.add_argument("label")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--text-only", action="store_true", help="leave the banner as it is")
    a = ap.parse_args()
    p = json.loads(Path(a.profiles).read_text())[a.label]
    tok = y.access_token(p["refresh_secret"])
    ch = read(tok)
    if ch["id"] != p["channel_id"]:
        raise SystemExit(f"wrong channel: token opens {ch['id']}, profile is {p['channel_id']}")
    if not a.check:
        url = ch["brandingSettings"].get("image", {}).get("bannerExternalUrl")
        if not a.text_only:
            img = Path(p["banner"]).expanduser()
            raw = img.read_bytes()
            if not 0 < len(raw) < 6 * 1024 * 1024:
                raise SystemExit(f"banner must be under 6 MB, got {len(raw)} bytes")
            url = call(tok, UPLOAD, raw, "POST", "image/png" if img.suffix == ".png" else "image/jpeg")["url"]
        body = {"channel": {"title": ch["snippet"]["title"], "description": p["description"],
                            "country": p["country"], "defaultLanguage": p["lang"],
                            "keywords": keywords(p["keywords"])}}
        if url:
            body["image"] = {"bannerExternalUrl": url}
        call(tok, API + "channels?part=brandingSettings", {"id": ch["id"], "brandingSettings": body}, "PUT")
        call(tok, API + "channels?part=status", {"id": ch["id"], "status": {"selfDeclaredMadeForKids": False}}, "PUT")
        for _ in range(6):  # YouTube shows new values after a few seconds
            time.sleep(5)
            ch = read(tok)
            if not differences(p, ch):
                break
    bad = differences(p, ch)
    print(json.dumps({"label": a.label, "channel": ch["snippet"]["title"], "id": ch["id"],
                      "handle": ch["snippet"].get("customUrl"), "differs": bad}, ensure_ascii=False))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

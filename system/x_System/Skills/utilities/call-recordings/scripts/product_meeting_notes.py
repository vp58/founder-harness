#!/usr/bin/env python3
"""Read one YourProduct notetaker meeting (summary plus full transcript), read-only.

YourProduct ("YourProduct (AI notetaker)") can join meetings, including calls hosted on other
people's Zoom, and send the participant a short recap with a "Full notes" link:
  https://product.example/workspace/meetings/<id>
Find the link with slack_search.py (the notetaker's DM channel), then run:
  product_meeting_notes.py <id or url> --out <file.txt>

Signs in through "Continue with email" as you@company.example in a throwaway headless
browser (requires authorization under browser-access SKILL.md). Each run
sends one sign-in email to that inbox, so run it once per meeting. The sign-in link
is never printed. The page is only read: Export, Delete and sharing are never used.
"""
import argparse, base64, html, json, re, subprocess, sys, time
from pathlib import Path

# Use the reviewed Google wrapper to protect existing sign-in files.
GWS_ACCT = str(Path(__file__).resolve().parents[4] / "Scripts/gws-acct")
ACCOUNT = "you@company.example"
BASE = "https://product.example/workspace/meetings/"


def gmail(verb, params):
    r = subprocess.run([GWS_ACCT, "work", "gmail", "users", "messages", verb, "--params", json.dumps(params)],
                       capture_output=True, text=True, timeout=45).stdout
    return json.loads(r[r.index("{"):]) if "{" in r else {}


def body(p):
    o = ""
    if p.get("body", {}).get("data"):
        o += base64.urlsafe_b64decode(p["body"]["data"] + "==").decode("utf8", "ignore")
    return o + "".join(body(q) for q in p.get("parts", []))


def signin_link(since):
    for _ in range(12):
        q = {"userId": "me", "q": f"from:product.example subject:sign-in after:{since}", "maxResults": 3}
        for m in gmail("list", q).get("messages", []):
            text = body(gmail("get", {"userId": "me", "id": m["id"], "format": "full"})["payload"])
            for u in re.findall(r'https://[^\s"<>)]+', text):
                if re.search(r"magic|token", u, re.I) and re.match(r"https://[\w.-]*yourproduct\.ai/", u):
                    return html.unescape(u)
        time.sleep(4)
    return None


def clean(text):
    """Merge the page's one-line-per-caption transcript into speaker turns."""
    if "\nTranscript\n" not in text:
        return text, 0
    head, tr = text.split("\nTranscript\n", 1)
    head = head.split("\nNotes\nSummary\n", 1)[-1]
    tr = tr.split("\nDash's voice\n", 1)[0]
    names = {n for n in re.findall(r"^\d\d:\d\d(?::\d\d)?\n+([A-Z][\w.'-]*(?: \([\w.]+\)| [A-Z][\w'-]+)?) ", tr, re.M)}
    # "Speaker We ..." also matches as a two-word name: keep the shorter repeated form.
    names = {n for n in names if not any(n != m and n.startswith(m + " ") and "(" not in n for m in names)}
    out, ts = [], ""
    for l in (x.strip() for x in tr.split("\n")):
        if not l:
            continue
        if re.fullmatch(r"\d\d:\d\d(:\d\d)?", l):
            ts = l
            continue
        who = next((n for n in sorted(names, key=len, reverse=True) if l.startswith(n + " ")), None)
        said = l[len(who) + 1:] if who else l
        if out and (who is None or out[-1][1] == who):
            out[-1][2] += " " + said
        else:
            out.append([ts, who or "Unknown", said])
    return head.strip() + "\n\nTranscript\n\n" + "\n".join(f"[{a}] {b}: {c}" for a, b, c in out), len(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("meeting")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    m = re.search(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", a.meeting)
    if not m:
        sys.exit("no meeting id found")
    url = BASE + m[0]
    from playwright.sync_api import sync_playwright
    since = int(time.time()) - 5
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True, channel="chrome")
        try:
            pg = b.new_page()
            pg.set_default_timeout(12000)
            pg.goto(url)
            pg.wait_for_timeout(3000)
            pg.get_by_text("Sign in", exact=True).last.click()
            pg.wait_for_timeout(2500)
            pg.get_by_text("email", exact=False).filter(visible=True).first.click()
            pg.wait_for_timeout(2000)
            box = pg.locator("input:visible").first
            box.fill(ACCOUNT)
            box.press("Enter")
            link = signin_link(since)
            if not link:
                sys.exit("sign-in email did not arrive")
            pg.goto(link)
            pg.wait_for_timeout(2500)
            pg.get_by_role("button", name=re.compile("sign in", re.I)).or_(
                pg.get_by_role("link", name=re.compile("sign in", re.I))).first.click()
            pg.wait_for_timeout(5000)
            pg.goto(url)
            pg.wait_for_timeout(7000)
            if "/login" in pg.url or "/signin" in pg.url:
                sys.exit("sign-in did not hold")
            for _ in range(40):  # long transcripts load in pages
                more = pg.get_by_text("Show more", exact=True).filter(visible=True)
                if not more.count():
                    break
                more.first.click()
                pg.wait_for_timeout(1500)
            raw = pg.inner_text("body")
        finally:
            b.close()
    text, turns = clean(raw)
    with open(a.out, "w") as f:
        f.write(text)
    print(json.dumps({"ok": turns > 0, "turns": turns, "chars": len(text), "truncated": "Show more" in raw, "url": url}))
    sys.exit(0 if turns else 1)


if __name__ == "__main__":
    main()

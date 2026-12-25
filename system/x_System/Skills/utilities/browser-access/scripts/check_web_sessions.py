#!/usr/bin/env python3
"""Flag an expired web login in the configured agent browser before a worker hits it.

Opens the agent browser profile HEADLESS, loads one signed-in page per site and
looks at where it lands. It never types, signs in, reads or prints cookies, and
never touches a running browser: if the profile is in use it reports UNCHECKED
(which is not "expired") and exits 3.

  check_web_sessions.py            check and alert #errors (once a day per site)
  check_web_sessions.py --no-post  check only
  check_web_sessions.py --cron     as default, but exit 0 once the result is recorded
                                   (run-cron.sh would otherwise post a second alert)

A site that stays unchecked for 3 days is also posted, so a check that never runs
cannot look healthy.

Exit: 0 all live, 1 expired, 3 could not check.
"""
import json, os, subprocess, sys, time
from urllib.parse import urlparse

VAULT = "__HARNESS_HOME__"
PROFILE = os.path.expanduser("~/Library/Caches/ms-playwright-mcp/mcp-chrome-148d944")
SEND = f"{VAULT}/x_System/Scripts/notify.py"
ERRORS_CHANNEL = "YOUR_ERRORS_CHANNEL_ID"
STATE = f"{VAULT}/x_System/Assistant/logs/web-sessions-state.json"
REPOST_SEC = 20 * 3600
STALE_SEC = 3 * 86400
SITES = [{
    "name": "HubSpot",
    "url": "https://app.hubspot.com/email/YOUR_PORTAL_ID/manage/state/all",
    "account": "you@company.example",
    "breaks": "agents cannot look at HubSpot screens (the HubSpot API still works)",
}]


def classify(url, site):
    """live only when still on the requested host and off any login path."""
    u, want = urlparse(url), urlparse(site["url"])
    if "/login" in u.path or "authFailureReason" in u.query:
        return "expired"
    if u.hostname == want.hostname and u.path.startswith("/email/"):
        return "live"
    return "unchecked"


def profile_in_use():
    r = subprocess.run(["pgrep", "-f", f"user-data-dir={PROFILE}"], capture_output=True)
    return r.returncode == 0


ULTRA_SITES = [
    {"name":"Gemini","url":"https://gemini.google.com/app"},
    {"name":"Flow","url":"https://labs.google/fx/tools/flow"},
    {"name":"Colab","url":"https://colab.research.google.com/"},
]


def ultra_status(page, site):
    """Read only public account labels. No session data, history or URLs logged."""
    current = urlparse(page.url)
    if current.hostname == "accounts.google.com":
        return "sign-in-required"
    if current.hostname != urlparse(site["url"]).hostname:
        return "unverified"
    if page.locator('[aria-label*="Google Account"][aria-label*="you@personal.example" i]:visible').count() == 1:
        return "account-visible"
    return "unverified"


def check(sites=None):
    sites = SITES if sites is None else sites
    if not os.path.isdir(PROFILE):
        return {s["name"]: ("unchecked", "agent profile folder not found") for s in sites}
    if profile_in_use():
        return {s["name"]: ("unchecked", "agent browser is in use") for s in sites}
    from playwright.sync_api import sync_playwright
    out = {}
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(PROFILE, channel="chrome", headless=True, timeout=60000)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            for s in sites:
                try:
                    page.goto(s["url"], wait_until="domcontentloaded", timeout=45000)
                    page.wait_for_timeout(8000)  # client-side redirect to login
                    if sites is ULTRA_SITES:
                        status = ultra_status(page, s)
                        out[s["name"]] = (status, "")
                        if status == "sign-in-required":
                            break
                        continue
                    out[s["name"]] = (classify(page.url, s), urlparse(page.url).path)
                except Exception as e:
                    out[s["name"]] = ("unchecked", str(e).splitlines()[0][:200])
        finally:
            ctx.close()
    return out


def main():
    if "--ultra" in sys.argv:
        # One bounded local check; never post or modify the scheduled monitor.
        end = time.monotonic() + (3600 if "--wait-for-close" in sys.argv else 0)
        while profile_in_use() and time.monotonic() < end:
            time.sleep(10)
        try:
            results = check(ULTRA_SITES)
            statuses = {s["name"]: results.get(s["name"], ("not-checked",))[0] for s in ULTRA_SITES}
        except Exception:
            statuses = {s["name"]:"unchecked" for s in ULTRA_SITES}
        print(json.dumps(statuses), flush=True)
        sys.exit(0 if all(v == "account-visible" for v in statuses.values()) else 3)

    try:
        res = check()
    except Exception as e:
        res = {s["name"]: ("unchecked", str(e).splitlines()[0][:200]) for s in SITES}
    try:
        state = json.load(open(STATE))
    except Exception:
        state = {}
    rc, now = 0, time.time()
    for s in SITES:
        status, detail = res[s["name"]]
        print(f"{s['name']}: {status} ({detail})")
        prev = state.get(s["name"], {})
        posted = prev.get("posted", 0) if status != "live" else 0
        if status == "expired":
            rc = 1
            if "--no-post" not in sys.argv and now - posted > REPOST_SEC:
                msg = (f"**{s['name']} login expired in the configured agent browser.** Effect: {s['breaks']}.\n"
                       f"Unblock: ask an agent to open the sign-in window on the computer running the agent browser, then sign in there as {s['account']}. "
                       "Agents never sign in themselves.")
                r = subprocess.run([sys.executable, SEND, "--channel-id", ERRORS_CHANNEL, "--message", msg])
                if r.returncode == 0:
                    posted = now
        elif status == "unchecked":
            rc = rc or 3
        proven = now if status != "unchecked" else prev.get("proven", now)
        if status == "unchecked" and "--no-post" not in sys.argv and now - proven > STALE_SEC and now - posted > REPOST_SEC:
            msg = f"**{s['name']} login not checked for 3 days** in the configured agent browser. Last reason: {detail}."
            if subprocess.run([sys.executable, SEND, "--channel-id", ERRORS_CHANNEL, "--message", msg]).returncode == 0:
                posted = now
        state[s["name"]] = {"status": status, "detail": detail, "checked": now, "proven": proven, "posted": posted}
    if "--no-post" not in sys.argv:
        json.dump(state, open(STATE, "w"), indent=1)
    sys.exit(0 if "--cron" in sys.argv else rc)


if __name__ == "__main__":
    main()

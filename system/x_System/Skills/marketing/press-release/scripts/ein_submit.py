#!/usr/bin/env python3
"""EIN Presswire submission driver (Playwright, no API exists).

Use this script for EIN submissions.
Keep the single-shot submission guard active
between runs.

Usage:
  python3 ein_submit.py --release-file /path/to/release.txt            # dry run
  python3 ein_submit.py --release-file /path/to/release.txt --publish  # submits

Release file shape (blank line separated paragraphs), matching the drafts we
copy out of the Google Doc of record:
  [0] any preamble line (ignored)
  [1] title
  [2] subtitle
  [3..] body paragraphs

A dateline of the form "YOURCITY, State, Month D, YYYY - " is stripped
from the first body paragraph, because EIN prepends its own.

Single-shot guard: before the final publish click the script claims a sentinel
keyed on the sha of the headline plus body under
  x_System/Skills/marketing/press-release/state/submissions/<sha12>.json
If a sentinel already exists the script refuses and prints the existing release
id instead of submitting again. The check also runs at startup in dry mode, so a
duplicate is caught before any browser work.
"""

import argparse
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import submission_guard as guard  # noqa: E402

GET_SECRET = "__HARNESS_HOME__/x_System/Scripts/get-secret.sh"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36")

DEFAULTS = {
    "city": "YourCity",
    "country_value": "United States:unitedstates",
    "state_value": "CA:california",
    "contact_name": "the owner",
    "contact_organization": "YourCompany",
    "contact_email": "support@company.example",
    "industry_channel": "g:technology",
}


def sec(name):
    return subprocess.run([GET_SECRET, name], capture_output=True, text=True,
                          check=True).stdout.strip()


def parse_release(path):
    text = open(path, encoding="utf-8-sig").read()
    paras = [p.strip() for p in text.split("\n\n") if p.strip()]
    if len(paras) < 4:
        raise SystemExit("release file needs at least title, subtitle and one body paragraph")
    title, subtitle = paras[1], paras[2]
    body = list(paras[3:])
    body[0] = re.sub(r"^[A-Z][A-Za-z .,]+,\s*[A-Za-z.]+\.?,\s*\w+ \d{1,2}, \d{4}\s*[-–]\s*", "", body[0])
    return title, subtitle, "\n\n".join(body)


def clean(page):
    try:
        b = page.query_selector("button.close_popup")
        if b and b.is_visible():
            b.click()
    except Exception:
        pass
    page.evaluate("()=>{const blockers=document.querySelectorAll('.footer-gdpr,.blockUI,.blockOverlay,"
                  ".blockMsg,.for-introduction-overlay');if([...blockers].some(e=>e.getClientRects().length))throw new Error('Resolve blocking prompts through the site controls');}")


def click_visible(page, selector):
    """EIN renders several copies of every submit button and hides all but one."""
    els = [e for e in page.query_selector_all(selector) if e.is_visible()]
    if not els:
        page.eval_on_selector_all(
            selector,
            "els=>els.some(e=>e.getClientRects().length>0)")
        els = [e for e in page.query_selector_all(selector) if e.is_visible()]
    if not els:
        raise SystemExit("no visible element for {0}".format(selector))
    els[0].click()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--release-file", required=True)
    ap.add_argument("--publish", action="store_true",
                    help="actually submit; without it the run stops before the final click")
    ap.add_argument("--city", default=DEFAULTS["city"])
    ap.add_argument("--phone", default=None,
                    help="contact phone, required by EIN even when set to Do not show")
    ap.add_argument("--industry-channel", default=DEFAULTS["industry_channel"])
    ap.add_argument("--artifact-dir", default="/tmp")
    ap.add_argument("--link", action="append", default=[],
                    help="anchor link as 'keyword text|https://url'; EIN allows at most 3. "
                         "The keyword text must appear verbatim in the body.")
    ap.add_argument("--extra-channel", action="append", default=[],
                    help="additional industry channel value for step 3 selects 1..4 "
                         "(Corporate package only); see ein_step3_channels.txt from a dry run")
    args = ap.parse_args()

    title, subtitle, body = parse_release(args.release_file)
    print("TITLE {0} chars | SUBTITLE {1} chars | BODY {2} words".format(
        len(title), len(subtitle), len(body.split())))

    ok, sha, existing = guard.check(title, body)
    if not ok:
        print(guard.describe(existing), file=sys.stderr)
        return guard.BLOCKED
    print("guard: CLEAR sha={0}".format(sha[:12]))

    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        # EIN_CHROMIUM_PATH: use a cached headless-shell build when the
        # Chrome channel launch hangs.
        exe = os.environ.get("EIN_CHROMIUM_PATH")
        if exe:
            br = p.chromium.launch(executable_path=exe, headless=True)
        else:
            br = p.chromium.launch(channel="chrome", headless=True)
        ctx = br.new_context(user_agent=UA, viewport={"width": 1440, "height": 1200})
        page = ctx.new_page()
        page.set_default_timeout(60000)
        page.on("dialog", lambda d: d.accept())

        page.goto("https://www.einpresswire.com/login-email", wait_until="domcontentloaded")
        page.fill("#login", sec("einpresswire-email"))
        page.fill("#password", sec("einpresswire-password"))
        page.query_selector("#password").evaluate_handle(
            "e=>e.closest('form')").as_element().evaluate("f=>f.submit()")
        page.wait_for_timeout(2500)

        page.goto("https://www.einpresswire.com/account/invoices", wait_until="domcontentloaded")
        page.wait_for_timeout(2000)
        before = re.search(r"(\d+) press releases? left[^.]*\.[^.]*\.", page.inner_text("body"))
        print("credits before:", before.group(0) if before else "unknown")
        if not before or int(before.group(1)) < 1:
            print("NO UNUSED CREDIT. Stopping before any submission; buying is Owner's call.",
                  file=sys.stderr)
            br.close()
            return 4

        profile_phone = None
        if not args.phone:
            # EIN requires contact[phone] but does not prefill it. Read the number from
            # the account profile in-session; it is never printed or written to disk.
            for purl in ["https://www.einpresswire.com/account/fill-info/e",
                         "https://www.einpresswire.com/account/profile"]:
                try:
                    page.goto(purl, wait_until="domcontentloaded")
                    page.wait_for_timeout(1500)
                    el = page.query_selector("input[name='phone']")
                    if el and el.input_value().strip():
                        profile_phone = el.input_value().strip()
                        print("phone: read from EIN account profile")
                        break
                except Exception:
                    pass

        page.goto("https://www.einpresswire.com/press-releases/create",
                  wait_until="domcontentloaded")
        page.wait_for_timeout(2500)
        clean(page)
        print("step 1:", page.url)

        page.fill("#title", title)
        page.fill("#subtitle", subtitle)
        page.fill("#text", body)
        page.fill("#location_city", args.city)
        page.select_option("#location_country_select", value=DEFAULTS["country_value"])
        page.wait_for_timeout(4000)
        page.select_option("#location_state_select", value=DEFAULTS["state_value"])
        page.fill("#contact_name", DEFAULTS["contact_name"])
        page.fill("#contact_organization", DEFAULTS["contact_organization"])
        page.fill("#contact_email", DEFAULTS["contact_email"])
        phone = args.phone or profile_phone or (sec("einpresswire-contact-phone") if os.environ.get("EIN_PHONE_FROM_KEYCHAIN") else None)
        if not page.input_value("#contact_phone").strip():
            if not phone:
                raise SystemExit("contact[phone] is required by EIN. Pass --phone with the "
                                 "number from the EIN account profile. Do not invent one.")
            page.fill("#contact_phone", phone)
        for radio in ["#contact_show_email_link", "#contact_show_phone_not"]:
            el = page.query_selector(radio)
            if el:
                el.evaluate("e=>e.click()")
        rd = page.query_selector("#release_date_active_no")
        if rd:
            rd.evaluate("e=>e.click()")

        if len(args.link) > 3:
            raise SystemExit("EIN allows at most 3 anchor links")
        for i, spec in enumerate(args.link):
            key, url = spec.split("|", 1)
            if key not in body:
                raise SystemExit("anchor text not found verbatim in body: {0}".format(key))
            page.fill("input[name='links[{0}][key]']".format(i), key)
            page.fill("input[name='links[{0}][url]']".format(i), url)

        click_visible(page, "button[name='save_and_choose'], form button[type=submit]")
        page.wait_for_timeout(5000)
        clean(page)
        print("after step 1:", page.url)
        preview = page.inner_text("body")
        open(os.path.join(args.artifact_dir, "ein_step2.txt"), "w").write(preview)
        if "/preview" not in page.url:
            errs = [e.inner_text() for e in page.query_selector_all(".error,.a-error,.o-error,.is-error")][:10]
            print("NOT ON PREVIEW. errors:", errs, file=sys.stderr)
            br.close()
            return 1

        page.goto("https://www.einpresswire.com/press-releases/edit-location",
                  wait_until="domcontentloaded")
        page.wait_for_timeout(3000)
        clean(page)
        sels = page.query_selector_all("select[name='channels[]']")
        print("step 3 channel selects:", len(sels))
        with open(os.path.join(args.artifact_dir, "ein_step3_channels.txt"), "w") as fh:
            for i, s_el in enumerate(sels):
                opts = s_el.evaluate("e=>Array.from(e.options).map(o=>o.value+' = '+o.text)")
                fh.write("select {0}: {1}\n".format(i, " ; ".join(opts)))
        if sels:
            sels[0].select_option(value=args.industry_channel)
        for i, ch in enumerate(args.extra_channel[:4], start=1):
            if i < len(sels):
                sels[i].select_option(value=ch)
        page.wait_for_timeout(1000)

        if not args.publish:
            print("DRY RUN: stopping before the final submit. No credit consumed, no sentinel written.")
            br.close()
            return 0

        # Claim BEFORE the click. A crash between the click and the confirmation
        # read leaves an in_flight sentinel, which is what blocks a blind retry.
        guard.claim(title, body, extra={"city": args.city})
        click_visible(page, "button[name='save_and_publish']")
        page.wait_for_timeout(8000)
        print("after publish:", page.url)
        confirm = page.inner_text("body")
        open(os.path.join(args.artifact_dir, "ein_confirm.txt"), "w").write(confirm)

        m = re.search(r"/press-releases/publish-confirmed/(\d+)", page.url)
        release_id = m.group(1) if m else None
        path = guard.mark_submitted(sha, release_id=release_id, url=page.url)
        print("release id:", release_id or "unparsed, check /press-releases")
        print("sentinel:", path)

        page.goto("https://www.einpresswire.com/account/invoices",
                  wait_until="domcontentloaded")
        page.wait_for_timeout(2000)
        left = re.search(r"(\d+) press releases? left", page.inner_text("body"))
        print("credits left:", left.group(0) if left else "unknown")
        br.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

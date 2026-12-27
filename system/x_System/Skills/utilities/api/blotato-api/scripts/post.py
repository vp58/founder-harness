#!/usr/bin/env python3
"""Post to social media via Blotato API.

Usage:
    python3 post.py --platform linkedin --text "Post content here"
    python3 post.py --platform twitter --text "Tweet 1" --text "Tweet 2"  # thread
    python3 post.py --platform linkedin --text "Post" --page "YourCompany"
    python3 post.py --platform linkedin --text "Post" --page "YourCompany" --media "https://url/image.png"  # pages only
    python3 post.py --platform linkedin --text "Post" --schedule "2026-03-10T15:00:00Z"
    python3 post.py --platform youtube --text "Title" --media "https://url/video.mp4" --title "Video title" --privacy unlisted --no-notify-subscribers
    python3 post.py --dry-run --platform linkedin --text "Preview only"
    python3 post.py --list-accounts
"""

import argparse, json, os, re, subprocess, sys, time, urllib.request, urllib.error

GET_SECRET = "__HARNESS_HOME__/x_System/Scripts/get-secret.sh"

# ---------------------------------------------------------------------------
# P0 HARD GATE: X posts and X threads must NEVER ship with
# thread-position / sequence numbering in the live content.
# tweet-position markers like "1/11", "1/", "(2/11)", a leading "1." or "2)"
# enumeration, or a "Thread:" + count header are banned from published X copy.
# This gate runs at publish time on the twitter platform and BLOCKS the send.
# Scope: thread-position / enumeration numbers ONLY.
# It does NOT block years, stats, percentages, or numbers inside prose.
# To override for a genuine edge case, pass --allow-tweet-numbering.
# ---------------------------------------------------------------------------

# Leading thread-position markers at the very start of a tweet.
# Matches: "1/", "1/11", "(1/11)", "[1/11]", "1 /", "1 / 11",
#          leading "1." or "2)" enumeration, and "1 of 11".
_TWEET_NUMBER_PATTERNS = [
    re.compile(r"^\s*[\(\[]?\s*\d{1,3}\s*/\s*\d{0,3}\s*[\)\]]?[\s\.\:\-–\u2014]"),  # 1/ , 1/11, (1/11)
    re.compile(r"^\s*[\(\[]?\s*\d{1,3}\s*/\s*\d{0,3}\s*[\)\]]?\s*$"),                    # tweet that is only "1/11"
    re.compile(r"^\s*\d{1,3}\s*[\.\)]\s+\S"),                                              # 1.  or 2)  enumeration
    re.compile(r"^\s*\d{1,3}\s+of\s+\d{1,3}\b", re.IGNORECASE),                            # 1 of 11
]
# A "Thread:" + count style header anywhere in the lead tweet.
_THREAD_HEADER_PATTERN = re.compile(r"\bthread\b\s*[:\-–\u2014]?\s*\d{1,3}\b", re.IGNORECASE)


def check_x_numbering(texts):
    """Return a list of (index, reason, snippet) for any tweet carrying
    thread-position / enumeration numbering. Empty list means clean."""
    violations = []
    for i, t in enumerate(texts):
        if not t:
            continue
        first_line = t.lstrip().splitlines()[0] if t.strip() else ""
        for pat in _TWEET_NUMBER_PATTERNS:
            if pat.match(t):
                violations.append((i + 1, "thread-position/enumeration number", first_line[:60]))
                break
        else:
            if _THREAD_HEADER_PATTERN.search(first_line):
                violations.append((i + 1, "'Thread: N' header", first_line[:60]))
    return violations


def enforce_x_numbering_gate(platform, texts, allow=False):
    """P0 publish gate: block any X post/thread that carries tweet numbering."""
    if platform != "twitter":
        return
    violations = check_x_numbering(texts)
    if not violations:
        return
    if allow:
        print(
            "WARN: X numbering gate OVERRIDDEN by --allow-tweet-numbering. "
            "Publishing tweets that contain position numbering.",
            file=sys.stderr,
        )
        return
    print(
        "BLOCKED: X publish gate (P0). One or more tweets contain thread-position "
        "or enumeration numbering, which is banned from live X content.",
        file=sys.stderr,
    )
    for idx, reason, snippet in violations:
        print(f"  tweet {idx}: {reason} -> {snippet!r}", file=sys.stderr)
    print(
        "Strip the numbering (remove leading '1/', '2/', '1.', 'Thread: N', etc.) "
        "and republish. To intentionally override, pass --allow-tweet-numbering.",
        file=sys.stderr,
    )
    sys.exit(2)
BASE = "https://backend.blotato.com/v2"
VAULT_ROOT = "__HARNESS_HOME__"
SLACK_AUTO_APPROVED_SCRIPT = (
    VAULT_ROOT + "/x_System/Skills/utilities/api/slack-api/scripts/post_to_auto_approved_channel.py"
)
LINKEDIN_SLACK_FEED_CHANNEL_ID = os.environ.get(
    "LINKEDIN_SLACK_FEED_CHANNEL_ID",
    "YOUR_SLACK_CHANNEL_ID",
)

# Connected accounts (cached from API)
ACCOUNTS = {
    "linkedin":  {"id": "YOUR_LINKEDIN_ACCOUNT_ID",  "fullname": "the owner"},
    "twitter":   {"id": "YOUR_TWITTER_ACCOUNT_ID",  "username": "owner"},
    "facebook":  {"id": "YOUR_FACEBOOK_ACCOUNT_ID",  "fullname": "the owner"},
    "youtube":   {"id": "YOUR_YOUTUBE_ACCOUNT_ID",  "fullname": "Owner"},
    "tiktok":    {"id": "YOUR_TIKTOK_ACCOUNT_ID",  "username": "owner"},
}

# LinkedIn pages
LINKEDIN_PAGES = {
    "YourCompany": "YOUR_LINKEDIN_PAGE_ID",
    "CompanyPage2": "YOUR_LINKEDIN_PAGE_ID_2",
    "CompanyPage3": "YOUR_LINKEDIN_PAGE_ID_3",
    "CompanyPage4": "YOUR_LINKEDIN_PAGE_ID_4",
}


def load_api_key():
    return subprocess.run(
        [GET_SECRET, "blotato-api-key"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()


def api(method, path, body=None, api_key=None):
    url = f"{BASE}{path}"
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("blotato-api-key", api_key)
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        err = e.read().decode()
        print(f"API error {e.code}: {err}", file=sys.stderr)
        sys.exit(1)


FACEBOOK_PAGES = {
    "ExamplePage1": "YOUR_FACEBOOK_PAGE_ID_1",
    "ExamplePage2": "YOUR_FACEBOOK_PAGE_ID_2",
    "ExamplePage3": "YOUR_FACEBOOK_PAGE_ID_3",
    "ExamplePage4": "YOUR_FACEBOOK_PAGE_ID_4",
    "ExamplePage5": "YOUR_FACEBOOK_PAGE_ID_5",
    "ExamplePage6": "YOUR_FACEBOOK_PAGE_ID_6",
    "ExamplePage7": "YOUR_FACEBOOK_PAGE_ID_7",
    "ExamplePage8": "YOUR_FACEBOOK_PAGE_ID_8",
    "ExamplePage9": "YOUR_FACEBOOK_PAGE_ID_9",
}


def build_post(
    platform,
    texts,
    media_urls,
    page_name=None,
    schedule=None,
    use_next_slot=False,
    title=None,
    privacy=None,
    notify_subscribers=True,
    tiktok_privacy="PUBLIC_TO_EVERYONE",
    ai_generated=False,
):
    account = ACCOUNTS.get(platform)
    if not account:
        print(f"Unknown platform: {platform}. Options: {list(ACCOUNTS.keys())}", file=sys.stderr)
        sys.exit(1)

    content = {
        "text": texts[0],
        "mediaUrls": media_urls,
        "platform": platform,
    }

    # Threading (twitter, bluesky, threads)
    if len(texts) > 1:
        content["additionalPosts"] = [{"text": t, "mediaUrls": []} for t in texts[1:]]

    target = {"targetType": platform}

    # LinkedIn page posting
    if platform == "linkedin" and page_name:
        page_id = LINKEDIN_PAGES.get(page_name)
        if not page_id:
            print(f"Unknown LinkedIn page: {page_name}. Options: {list(LINKEDIN_PAGES.keys())}", file=sys.stderr)
            sys.exit(1)
        target["pageId"] = page_id

    if platform == "facebook":
        if not page_name:
            print(
                f"Facebook posting requires --page. Options: {list(FACEBOOK_PAGES.keys())}",
                file=sys.stderr,
            )
            sys.exit(1)
        page_id = FACEBOOK_PAGES.get(page_name)
        if not page_id:
            print(f"Unknown Facebook page: {page_name}. Options: {list(FACEBOOK_PAGES.keys())}", file=sys.stderr)
            sys.exit(1)
        target["pageId"] = page_id

    # TikTok requires privacy fields
    if platform == "tiktok":
        target.update({
            "privacyLevel": tiktok_privacy,
            "disabledComments": False,
            "disabledDuet": False,
            "disabledStitch": False,
            "isBrandedContent": False,
            "isYourBrand": False,
            "isAiGenerated": ai_generated,
        })

    # YouTube requires title and privacy
    if platform == "youtube":
        target.update({
            "title": (title or texts[0])[:100],
            "privacyStatus": privacy or "unlisted",
            "shouldNotifySubscribers": notify_subscribers,
        })

    payload = {"post": {"accountId": account["id"], "content": content, "target": target}}

    if schedule:
        payload["scheduledTime"] = schedule
    elif use_next_slot:
        payload["useNextFreeSlot"] = True

    return payload


def poll_status(post_id, api_key, max_wait=120):
    for _ in range(max_wait // 3):
        time.sleep(3)
        result = api("GET", f"/posts/{post_id}", api_key=api_key)
        status = result.get("status", "unknown")
        if status == "published":
            url = result.get("publicUrl", "")
            print(f"Published: {url}")
            return result
        elif status == "failed":
            print(f"Failed: {result.get('errorMessage', 'unknown error')}", file=sys.stderr)
            sys.exit(1)
        print(f"  Status: {status}...")
    print("Timed out waiting for publish", file=sys.stderr)
    sys.exit(1)


def slack_link(url: str, label: str) -> str:
    """Format a URL for Slack so post-send integrity checks do not trip on auto-linking."""
    return f"<{url}|{label}>" if url else label


def notify_linkedin_slack_feed(public_url: str, title: str, dry_run: bool = False):
    """Post the approved LinkedIn publish notification to #mkt-social-med-mgmt."""
    if not public_url:
        print("WARN: LinkedIn Slack feed skipped because no public URL was captured.", file=sys.stderr)
        return

    message = (
        "New LinkedIn post from Owner:\n"
        f"{title or 'Published LinkedIn post'}\n"
        f"{slack_link(public_url, 'View post')}\n"
        "Source: Harness Blotato publisher"
    )

    if dry_run:
        print(f"DRY RUN - would post LinkedIn Slack feed notification to {LINKEDIN_SLACK_FEED_CHANNEL_ID}:")
        print(message)
        return

    cmd = [
        sys.executable,
        SLACK_AUTO_APPROVED_SCRIPT,
        "--token-keychain-account",
        "slack-user-token",
        "--channel",
        LINKEDIN_SLACK_FEED_CHANNEL_ID,
        "--text",
        message,
    ]
    env = os.environ.copy()
    env["CALLING_SKILL"] = "utilities/api/blotato-api"
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=VAULT_ROOT, env=env)
    if r.returncode != 0:
        print(
            f"WARN: LinkedIn Slack feed notification failed: {r.stderr.strip() or r.stdout.strip()}",
            file=sys.stderr,
        )
        return
    print(f"LinkedIn Slack feed notification posted to {LINKEDIN_SLACK_FEED_CHANNEL_ID}.")


def enforce_no_utm_gate(texts):
    """P0 rule (no-utm-in-social-posts): never include UTM tracking parameters in social posts.
    Every social post on every platform and account (personal and company pages) uses clean links. Fails closed."""
    import importlib.util, pathlib
    sc = pathlib.Path(__file__).resolve().parents[4] / "marketing/voice-lab/scripts/social_checks.py"
    spec = importlib.util.spec_from_file_location("social_checks", sc)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    hits = [u for t in texts for u in mod.utm_hits(t)]
    if hits:
        sys.exit("BLOCKED (no-utm-in-social-posts): remove the utm_ tracking from: " + ", ".join(hits))


def enforce_linkedin_text_only(platform, media, page, allowed_words=None, allowed_source=None):
    """P0 gate: personal LinkedIn posts are text-only unless explicitly allowed. Company pages and every
    other platform keep their media. To allow media on a specific personal post, pass the owner's explicit
    approval words for that exact post plus a link to the approval source. Runs on dry runs too."""
    if platform != "linkedin" or page or not [m for m in (media or []) if m and m.strip()]:
        return
    words, source = (allowed_words or "").strip(), (allowed_source or "").strip()
    if len(words.split()) >= 3 and re.match(r"https://\S+\.\S+/\S+", source):
        print(f"NOTE: media on Owner's LinkedIn, lifted for this post by them: {words!r} ({source})", file=sys.stderr)
        return
    sys.exit(
        "BLOCKED (linkedin-text-only): Owner's personal LinkedIn posts carry no image, carousel or video. "
        "Drop --media and post the text. Only if Owner themselves lifted this for this exact post, pass "
        "--owner-allowed-media \"<their words>\" --owner-allowed-source <https link to them>. "
        "Company pages use --page and are not affected."
    )


def enforce_slop_gate(platform, texts, page):
    """P0 anti-slop gate: require judge-based anti-slop verification before publishing personal posts.
    Any text published to Owner's personal LinkedIn, X or Facebook needs a PASS receipt from the
    judge-based anti-slop gate (voice-lab `voice_lab.py slop`) for those exact bytes. Fails closed."""
    if platform not in {"linkedin", "twitter", "facebook"} or page:
        return
    import importlib.util, pathlib
    vl = pathlib.Path(__file__).resolve().parents[4] / "marketing/voice-lab/scripts/voice_lab.py"
    spec = importlib.util.spec_from_file_location("voice_lab", vl)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    missing = [i for i, t in enumerate(texts) if not mod.slop_receipt_ok(t)]
    if missing:
        sys.exit(
            "BLOCKED: no anti-slop PASS receipt for text part(s) " + ", ".join(str(i + 1) for i in missing)
            + ". Run: python3 x_System/Skills/marketing/voice-lab/scripts/voice_lab.py slop --channel "
            + ("x" if platform == "twitter" else "linkedin") + " --file <exact text file>, fix what it flags, rerun until PASS."
        )
    # P0 writing-system gate: never publish copy written without a registered writing system; every text also
    # needs a PASS receipt showing it was written with a named system from the writing-systems registry.
    ws = pathlib.Path(__file__).resolve().parents[4] / "marketing/create/writing-systems/scripts/writing_systems.py"
    spec = importlib.util.spec_from_file_location("writing_systems", ws)
    wmod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wmod)
    missing = [i for i, t in enumerate(texts) if not wmod.receipt_ok(t)]
    if missing:
        sys.exit(
            "BLOCKED: no writing-system receipt for text part(s) " + ", ".join(str(i + 1) for i in missing)
            + ". Write it with a system from marketing/create/writing-systems/registry.json, then run: python3 "
            "x_System/Skills/marketing/create/writing-systems/scripts/writing_systems.py tag --system <id> --file <exact text file>"
        )


def enforce_live_stats(texts, label):
    """P0 rule live-stats-in-drafts: always verify cited post stats against live API counts.
    Right before publishing, every post stat figure in the text (views, bookmarks, reposts and so on of a
    tracked post) is re-read live from the X API. A figure above the live count, or behind it by more than
    1 percent, blocks the publish; so does a failed read. Text with no tracked stats passes untouched."""
    import importlib.util, pathlib
    ls = pathlib.Path(__file__).resolve().parents[2] / "x-api/scripts/live_stats.py"
    spec = importlib.util.spec_from_file_location("live_stats", ls)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.guard(list(texts or []), label=f"blotato:{label}")


def main():
    parser = argparse.ArgumentParser(description="Post to social media via Blotato")
    parser.add_argument("--platform", choices=list(ACCOUNTS.keys()), help="Target platform")
    parser.add_argument("--text", action="append", help="Post text (repeat for threads)")
    parser.add_argument("--media", action="append", default=[], help="Media URL(s)")
    parser.add_argument("--page", help="LinkedIn/Facebook page name (omit for personal)")
    parser.add_argument("--schedule", help="ISO 8601 datetime for scheduled post")
    parser.add_argument("--next-slot", action="store_true", help="Use next free scheduling slot")
    parser.add_argument("--title", help="Video title for YouTube")
    parser.add_argument("--privacy", choices=["private", "unlisted", "public"], help="YouTube privacy status")
    parser.add_argument("--no-notify-subscribers", action="store_true", help="Disable YouTube subscriber notifications")
    parser.add_argument(
        "--tiktok-privacy",
        default="PUBLIC_TO_EVERYONE",
        help="TikTok privacyLevel, for example SELF_ONLY or PUBLIC_TO_EVERYONE",
    )
    parser.add_argument("--ai-generated", action="store_true", help="Mark TikTok post as AI generated")
    parser.add_argument(
        "--allow-tweet-numbering",
        action="store_true",
        help="Override the P0 X gate that blocks thread-position numbering (1/, 1/11, etc.) in live tweets",
    )
    parser.add_argument("--owner-allowed-media", help="Personal LinkedIn only: Owner's own words lifting the text-only rule for this exact post")
    parser.add_argument("--owner-allowed-source", help="Link to the message holding those words")
    parser.add_argument("--dry-run", action="store_true", help="Show payload without posting")
    parser.add_argument("--list-accounts", action="store_true", help="List connected accounts")
    parser.add_argument("--list-posts", action="store_true", help="Read-only: list published posts (history)")
    parser.add_argument("--since", default="2020-01-01T00:00:00Z", help="With --list-posts: earliest post time")
    parser.add_argument("--out", help="With --list-posts: write JSON to this file")
    parser.add_argument("--no-poll", action="store_true", help="Don't poll for status")
    parser.add_argument(
        "--skip-linkedin-slack-feed",
        action="store_true",
        help="Skip the approved Slack notification after a personal LinkedIn publish",
    )
    args = parser.parse_args()

    api_key = load_api_key()

    if args.list_accounts:
        result = api("GET", "/users/me/accounts", api_key=api_key)
        for acc in result.get("items", []):
            print(f"  {acc['platform']:12} | id={acc['id']:6} | {acc.get('fullname') or acc.get('username')}")
        return

    if args.list_posts:
        # Read-only history (GET /v2/posts). Writes JSON to --out or stdout.
        items, cursor = [], None
        while True:
            params = {"limit": 250, "status": "published", "since": args.since}
            if cursor:
                params["cursor"] = cursor
            import urllib.parse
            result = api("GET", "/posts?" + urllib.parse.urlencode(params), api_key=api_key)
            page = result.get("items", [])
            items += page
            cursor = result.get("cursor")
            if not cursor or not page:
                break
        out = json.dumps(items, indent=1)
        if args.out:
            with open(args.out, "w") as f:
                f.write(out)
            print(json.dumps({"items": len(items), "out": args.out}))
        else:
            print(out)
        return

    if not args.platform or not args.text:
        parser.error("--platform and --text are required")

    if args.platform in {"youtube", "tiktok", "facebook"} and not args.media:
        parser.error(f"{args.platform} posting requires --media with a public video URL")

    # P0 HARD GATE: block X posts/threads that carry thread-position numbering.
    # Runs before build_post so it also fires on --dry-run previews.
    enforce_x_numbering_gate(args.platform, args.text, allow=args.allow_tweet_numbering)
    enforce_no_utm_gate(list(args.text) + list(getattr(args, "comment", None) or []))

    enforce_linkedin_text_only(args.platform, args.media, args.page, args.owner_allowed_media, args.owner_allowed_source)

    payload = build_post(
        args.platform,
        args.text,
        args.media,
        args.page,
        args.schedule,
        args.next_slot,
        args.title,
        args.privacy,
        not args.no_notify_subscribers,
        args.tiktok_privacy,
        args.ai_generated,
    )

    if args.dry_run:
        print("DRY RUN - would send:")
        print(json.dumps(payload, indent=2))
        return

    enforce_slop_gate(args.platform, args.text, args.page)
    enforce_live_stats(args.text, args.platform)

    print(f"Posting to {args.platform}...", flush=True)      # the publisher reads this as: from here on it may be out
    result = api("POST", "/posts", body=payload, api_key=api_key)
    post_id = result.get("postSubmissionId")
    print(f"Submitted: {post_id}")

    if not args.no_poll:
        published = poll_status(post_id, api_key)
        if (
            args.platform == "linkedin"
            and not args.page
            and not args.skip_linkedin_slack_feed
        ):
            notify_linkedin_slack_feed(
                published.get("publicUrl", ""),
                args.title or args.text[0].splitlines()[0][:120],
            )


if __name__ == "__main__":
    main()

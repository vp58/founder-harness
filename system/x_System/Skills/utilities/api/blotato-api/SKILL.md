---
name: blotato-api
description: CANONICAL programmatic path for publishing to LinkedIn (and X/Twitter, Facebook, YouTube, TikTok) via the Blotato relay. Text, images, carousels, threads, scheduling. If the question is whether we can publish to LinkedIn, the answer is here and it is yes.
user-invocable: false
allowed-tools: Read, Bash, Edit
version: 1.3
last_updated: 2026-12-22
exportable: true
---

> **No UTM in social posts.** Every post, reply, first comment, quote post and caption uses the clean link with no utm_ tags, on every platform and account. Ads and emails keep their own rules. Enforced by `voice-lab/scripts/social_checks.py` in `voice_lab.py slop` and `blotato-api/scripts/post.py`. Rule no-utm-in-social-posts.

> **Every relevant skill before any social post.** Run `voice_lab.py voice --channel <platform> --brand yourproduct` (brand flag for any YourProduct copy). It prints the voice guide, this platform skill, the writing-systems, publishing and Blotato skills and the YourProduct brand files, and records them. Read and run every step. `voice_lab.py slop` refuses a social post whose receipt lacks them. Lock only lines the owner wrote as copy, never an instruction they gave a worker. Rule every-skill-before-social-post.


> **Credentials (P0):** the Blotato API key lives in macOS Keychain, service `harness-secret`. Read it only via `x_System/Scripts/get-secret.sh blotato-api-key`. There is NO plaintext credential file for this skill and none may be created. `scripts/post.py` already does this correctly. See [[Secrets Management]].

# Blotato API

Post to the owner's social media accounts via the Blotato REST API.

## P0: THIS IS THE LINKEDIN PATH. Read this before concluding LinkedIn is unavailable

**Yes, we can publish to LinkedIn programmatically.** Blotato is a sanctioned server-side relay. It is not browser automation, so it does not touch the LinkedIn browser hard block, which stays fully in force.

Two different things, constantly confused:

| Action | Path | Status |
|---|---|---|
| Publish a post to the LinkedIn feed, personal profile or a page | Blotato relay, this skill | **AVAILABLE, verified live** |
| Drive linkedin.com in a browser: log in, scrape, read a profile, resolve a URL, check connection state, compose or read a direct message | none | **HARD BLOCKED, no exception** |

There is no `linkedin-api` directory in `utilities/api/`, and its absence has produced a wrong answer before. Absence of that directory does NOT mean no path exists. The path is here. A pointer stub lives at `utilities/api/linkedin/SKILL.md`.

### Verified capability

- **LinkedIn personal profile** connected and live (the owner, account <ACCOUNT_ID>), read back from the live accounts list. The YourCompany page and the legacy pages are reachable as subaccounts.
- **Writes work.** Live posts can be published to LinkedIn through this relay.
- **Images: company pages by default.** `post.py` restricts personal LinkedIn posts to text only unless the owner explicitly approves media for that post. Never use the Blotato MCP post tool to get around it. On pages, images are supported via public URLs. Two to ten images auto build a LinkedIn document carousel.
- **Tagging is NOT supported.** Verified from the API documentation: there is no mention, annotation or entity field for LinkedIn anywhere in the API, and a real LinkedIn mention requires a person URN the relay gives no way to pass. A typed at-name will almost certainly render as plain text. **Unproven either way:** whether LinkedIn resolves a plain typed at-name on ingest. Proving it needs one real live item under the owner's name, which requires their explicit go. Until then the workaround is to publish through Blotato and tag by hand in a comment afterwards.
- **Credits:** tracked per workspace and consumed per post. **Buying credits is barred by the zero-spend rule.** If the balance runs out, report the amount and vendor to the owner and let them buy it themselves.

### The 401 trap

A worker called `GET /v2/accounts`, got a 401, and reported the Blotato key as dead and LinkedIn as unavailable. The key was fine. **The account listing endpoint is `GET /v2/users/me/accounts`.** `/v2/accounts` does not exist and answers 401, not 404. Never read a 401 from this API as a dead key without first checking the path. `scripts/post.py --list-accounts` already uses the correct endpoint, so prefer it over a hand-rolled curl.

## P0: No title/subject/header line + mandatory platform-format QA before ANY post

This is the actual post gate, so enforce it here regardless of which skill composed the copy. Social posts for X and LinkedIn (and every non-blog platform) are BODY-ONLY. They must NEVER open with a subject line, a header, a blog-style title, or a label like `LINKEDIN 2:` / `X 3:` / `Blog-style title here...`. The post starts with the first line of the body (the hook). If the text handed to you (from the content pipeline, a conversation transcript, or another skill) has a title line above the body, STRIP it before posting and post from the body.

Run this platform-format QA on the exact `text` for EVERY `blotato_create_post` call, before the call:
1. First line is the hook, not a title, subject, header, or label.
2. Length valid for the target platform.
3. X: no thread-position numbering (`1/`, `2/`, `1.`) in the visible copy.
4. Structure fits THIS specific platform (body-only social copy, not a blog post, doc, or email).
5. No em dashes.

Ask explicitly: is this the right, correctly formatted, correctly structured kind of post for the specific place I am posting to? If not, fix it before calling the API. Never put a blog-style title line above the body on X or LinkedIn; start directly from the body hook.

## Connected Accounts

| Platform | Account ID | Identity | Personal/Page |
|----------|-----------|----------|---------------|
| LinkedIn | <ACCOUNT_ID> | the owner | Personal profile |
| X/Twitter | <ACCOUNT_ID> | @owner | Personal |
| Facebook | <ACCOUNT_ID> | the owner (login only) | Pages only. Their personal profile CANNOT be posted to: The owner pastes it by hand |
| YouTube | <ACCOUNT_ID> | the owner | Personal channel |
| TikTok | <ACCOUNT_ID> | @owner | Personal |

### LinkedIn Pages (via subaccounts)

| Page Name | Page ID | Use for |
|-----------|---------|---------|
| YourCompany | <PAGE_ID> | Company announcements, product launches |
| LegacyCompanyA | <PAGE_ID> | Legacy |
| LegacyCompanyB | <PAGE_ID> | Legacy |
| LegacyCompanyC | <PAGE_ID> | Legacy |

Default to the owner's personal LinkedIn profile. Only use the YourCompany page for official company announcements.

## Blotato Is Publishing Infrastructure, Not the Social Data Layer

Blotato proves that an account is connected for publishing. It does not prove that posts, comments, messages, profiles, audiences, or analytics can be read. Never cite a successful account listing or publish as evidence that engagement analytics are available.

Social reads and performance measurement must use the independent, sanctioned source for each platform:

| Platform | Blotato provides | Required external access |
|---|---|---|
| X | Publishing | Official X API for post reads and engagement metrics. Use `x_System/Skills/utilities/api/x-api/`. |
| LinkedIn | Personal-profile and page publishing | A sanctioned analytics provider or official LinkedIn API access for impressions, reactions, comments, reposts, clicks, follower outcomes, and page analytics. Verify that a sanctioned analytics path is configured before citing metrics. LinkedIn browser automation remains hard blocked. |
| YouTube | Video publishing | YouTube Data API for public video statistics. YouTube Analytics API for impressions, click-through rate, watch time, retention, traffic sources, and subscriber outcomes. |
| Facebook | Publishing | Meta Graph API and Page Insights access for page performance. Never assume personal-profile analytics are available. |
| Instagram | Publishing once an eligible account is connected | Instagram Graph API access for professional-account media and insights. Account presence and permissions must be verified independently. |
| TikTok | Video publishing | TikTok-authorized analytics access for views, watch time, completion rate, engagement, traffic, and follower outcomes. |

### External-access status (verify per workspace)

- **X:** configure and verify the official read path through `utilities/api/x-api`.
- **YouTube Data API:** configure and verify OAuth access per channel with a real channel and video read.


- **YouTube Analytics:** require verified owner-level analytics scopes and reads per channel; public Data API statistics are not a substitute.
- **LinkedIn analytics:** require a sanctioned read path; Blotato remains publish-only for this purpose.
- **Facebook, Instagram, and TikTok analytics:** configure and verify an independent analytics path before reporting metrics.

### Verification contract for new access

1. Treat Blotato account discovery as publishing-connectivity evidence only.
2. Verify every independent social integration with a real, non-destructive read from the target account or channel. Configuration, code, scopes, and stored credentials are not end-to-end proof.
3. Record exactly which identity was read, which metric families are available, and which remain unavailable.
4. Keep publishing and analytics credentials in their owning API skills. Do not add third-party credentials to Blotato or store them in this skill.
5. If the independent read cannot be completed, report the capability as unverified or unavailable. Never convert missing metrics to zero.

## Credentials

API key: Keychain only, via `x_System/Scripts/get-secret.sh blotato-api-key`. Never a file on disk, never printed, never echoed into a log.

Auth header: `blotato-api-key: <key>`

Base URL: `https://backend.blotato.com/v2`

### Endpoints that bite

| Want | Correct path | Wrong path that answers 401 |
|---|---|---|
| List connected accounts | `GET /v2/users/me/accounts` | `GET /v2/accounts` |

## Posting Script

Use `scripts/post.py` for all social media posting:

```bash
# Simple LinkedIn post (personal profile)
python3 scripts/post.py --platform linkedin --text "Post content"

# LinkedIn company page post
python3 scripts/post.py --platform linkedin --text "Post content" --page "YourCompany"

# LinkedIn company page post with image (the personal profile is text only)
python3 scripts/post.py --platform linkedin --text "Post content" --page "YourCompany" --media "https://public-url/image.png"

# Twitter post
python3 scripts/post.py --platform twitter --text "Tweet content"

# Twitter thread (numbering is STRIPPED, see the P0 gate below)
python3 scripts/post.py --platform twitter --text "Tweet 1" --text "Tweet 2" --text "Tweet 3"

# Schedule a post
python3 scripts/post.py --platform linkedin --text "Post content" --schedule "2026-03-10T15:00:00Z"

# Use next free scheduling slot
python3 scripts/post.py --platform linkedin --text "Post content" --next-slot

# Dry run (preview payload)
python3 scripts/post.py --dry-run --platform linkedin --text "Post content"

# List connected accounts
python3 scripts/post.py --list-accounts
```

## P0 HARD GATE: No numbering in live X content

X posts and X threads must NEVER ship with thread-position or sequence numbering in the live content. This is the owner's explicit hard rule. `scripts/post.py` enforces it at publish time, before the Blotato API call, for `--platform twitter` only.

What is blocked (the send exits `rc=2` and nothing is posted):
- Leading tweet-position markers: `1/`, `1/11`, `(1/11)`, `[1/11]`, `1 / 11`
- A tweet whose entire body is just `1/11`
- Leading list enumeration: `1.` or `2)` at the start of a tweet
- `1 of 11` style markers
- A `Thread: N` count header in the lead tweet

What is NOT blocked (intentionally, to avoid over-blocking): years, stats, percentages, prices, or any number that appears inside the prose of a tweet. The gate only targets thread-position / enumeration numbering, not all digits.

Scope: this gate applies only to thread-position and enumeration numbers, not to all digits. Do not widen it without the owner's explicit instruction.

The gate also fires on `--dry-run`, so previews catch numbered drafts too. To intentionally override for a genuine edge case, pass `--allow-tweet-numbering` (prints a WARN and proceeds). Number your tweets only in the working-copy draft for editing; strip the numbers before this script ever runs.

IMPORTANT (MCP bypass): the `mcp__blotato__blotato_create_post` MCP tool does NOT route through `scripts/post.py`, so it is NOT covered by this gate. For X posts and X threads, always publish via `scripts/post.py --platform twitter` (the gated path), not the MCP tool. If you must use the MCP tool for X, you are responsible for manually stripping all thread-position numbering first; the gate cannot protect you there. Wiring the gate into the MCP path is a TODO if X publishing ever moves to MCP.

### LinkedIn Slack Feed

For personal LinkedIn publishes, if Slack notifications are configured and approved by the owner, `scripts/post.py` can post a one-line notification to the configured Slack channel after Blotato returns the live LinkedIn URL. This uses `x_System/Skills/utilities/api/slack-api/scripts/post_to_auto_approved_channel.py`, which stays off until the owner explicitly adds their target channel to `x_System/Skills/utilities/api/slack-api/auto-approve-channels.json`.

This does not run for dry runs, `--no-poll`, scheduled posts that do not return a published URL immediately, or LinkedIn page posts. Use `--skip-linkedin-slack-feed` for an explicit one-off exception.

## Media Handling

No upload step needed. Pass any **public URL** in `--media`. Google Drive share links work if the file is set to "anyone with the link can view."

For images generated by the image skill and uploaded to Drive, use the direct download URL format:
`https://drive.google.com/uc?export=download&id=FILE_ID`

## Platform Rules

### LinkedIn
- Default: personal profile (no `--page` flag)
- Company page: add `--page "YourCompany"`
- Images: public URL via `--media`

### X/Twitter
- Threading: repeat `--text` for each tweet
- Blotato handles reply chaining automatically

### Facebook
- Blotato requires a page ID for every Facebook post, so there is no route to the owner's personal profile. Never offer it in an approval list. Give them the exact text to paste instead.
- Never substitute a connected company or topic Facebook page for a personal profile. Only pages explicitly configured in the `FACEBOOK_PAGES` list in `post.py` are postable, and the script requires video media for Facebook.
- Do not promise posting to a personal Facebook profile or any account that is not both connected in Blotato and supported by `post.py`.

### TikTok
- Script auto-sets required privacy fields (public, comments enabled)
- Video content only

### YouTube
- Video content only
- Script auto-sets title from first 100 chars of text, public, notify subscribers

## Async Publishing

All posts are async. The script:
1. Submits the post
2. Polls `GET /posts/:id` every 3 seconds
3. Returns the `publicUrl` when published
4. Exits with error if failed

Use `--no-poll` to submit without waiting.

## Rate Limits

| Endpoint | Limit |
|----------|-------|
| POST /posts | 30/min |
| GET /posts/:id | 60/min |

## API Reference

Full LLM-optimized docs: https://help.blotato.com/api/llm

[[Work]]

## Workspace slot limits and MCP connector notes

Automated posting scripts should target only explicitly allowed accounts and fail loudly if none are connected. Verify target accounts are connected in the Blotato workspace before enabling scheduled jobs. If the Blotato MCP connector rejects its API key, verify the separate key configured for the local scripts before assuming posting is down. Blotato workspaces have a fixed number of account slots by plan, so adding new channels may require freeing a slot, upgrading the plan (requiring the owner's spend approval), or using a separate workspace. When a scheduled job finds zero matching accounts, exit 2 with a FAIL line so run-cron.sh triggers its configured failure alert instead of exiting 0 silently.

## Video limits and long Stories

Blotato takes one video per Story (`mediaType: "story"`, 3 to 60 seconds) and never splits, trims or segments a long video. It converts a video only when it runs 120 seconds or less. For any video, follow "Platform fit, Stories and AI labels" in `x_System/Skills/marketing/channels/social/blotato-post/SKILL.md`: check with `platform_fit_qa.py`, skip platforms that do not fit, and split long Stories losslessly with `story_split.py`. Limits and sources: `x_System/Skills/marketing/create/video/_contracts/platform-rules.json`.

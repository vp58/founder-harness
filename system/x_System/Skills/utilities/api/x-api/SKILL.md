---
name: x-api
description: Read and post to X/Twitter through the OFFICIAL X API. Fetch tweet content by URL or ID via `scripts/fetch_x.py` (app-only bearer, minted at runtime). Publish posts or threads via `scripts/post_x.py` (OAuth 1.0a static portal keys, with OAuth2 refresh tokens as a fallback if configured). Use this skill any time a tweet or x.com URL is referenced and you need its content, or when publishing to X. Browser cookie and bird CLI paths are unsupported.
user-invocable: false
allowed-tools: Read, Bash
exportable: true
---

# X Api

> **Standing rule:** official APIs with real keys only. The
> `auth_token`/`ct0` browser cookie path and the `npx @steipete/bird` CLI are
> RETIRED and removed. Nothing in this skill falls back to a session. If a
> credential is missing, every script fails closed with an explicit reason.
> A credential that needs a human every few weeks is exactly what we escaped.

## Costs, because every call spends real money

X charges per use. Fund the developer account only with the owner's approval and set an owner-approved
**monthly spend cap at X**.

| Action | Price | Notes |
| --- | --- | --- |
| Post read | $0.005 per post returned | `fetch_x.py`, and the harvester's X search |
| Post, plain | $0.015 | `post_x.py` |
| Post containing a URL | $0.20 | 13x a plain post. Account for links when estimating spend. |

Spend is logged to `x_System/Assistant/state/x-api-usage.json` with a running
daily and monthly total. Read it with `python3 scripts/post_x.py --usage`.

**Hard ceilings, enforced in `scripts/x_client.py` before any request leaves:**

- `POST_DAILY_CAP = 5` posts a day
- `POST_MONTHLY_CAP = 50` posts a month
- `READ_DAILY_CAP = 400` reads a day

Calculate maximum monthly posting spend using the configured cap and URL-post rate. Automated search reads add
variable monthly cost. Raising any of these numbers costs money and needs the owner.

## Account reference, not secret

- X account id: `100000000005672321`
- Project id: `100000000001123979`
- Billing console: https://console.x.com
  Browser authenticated, the owner only. No agent opens it, buys credits, changes a
  limit or edits a payment method. Ever.

Our own spend ledger is `x_System/Assistant/state/x-api-usage.json` plus the
harvester's `x_System/Assistant/auto-marketing/state/x_api_usage.json`. X's
`GET /2/usage/tweets` (`x_client.usage_remote()`) reports posts against the
3,000,000 project cap and is NOT a billing figure; there is no public endpoint
for credit balance or dollars.

## Credentials, all in Keychain service `harness-secret`

| Account | Used for | Required |
| --- | --- | --- |
| `x-api-consumer-key` | mints the app-only bearer for READS | yes, for reads |
| `x-api-consumer-secret` | same | yes, for reads |
| `x-api-access-token` | Access Token, OAuth 1.0a, for POSTING | yes, for posting |
| `x-api-access-token-secret` | Access Token Secret | yes, for posting |
| `x-api-bearer-token` | optional pre-stored bearer | no, minting is preferred |

The **OAuth 2.0 Client ID is not the consumer/API key.** It is in the X portal
under your app, User authentication settings. Mixing them up is the usual way
this wastes an hour.

Never paste a credential into Discord, Slack, or a chat window. Store it locally
with the prompting form, which keeps it out of shell history:

```
python3 x_System/Scripts/keychain_login_write.py --prompt --allow-agents <account>
```

Anything read by an unattended launchd job must also be in the System keychain:

```
__HARNESS_HOME__/x_System/Scripts/mirror-secrets-to-system-keychain.sh <account>
```

## Reading

> **Full post, always:** the API `text` field is TRUNCATED on long posts. `fetch_x.py` and `search_x.py` now request `note_tweet` and `article` and print `x_client.full_text()` (full body, t.co links expanded). Never summarise from raw `text` in `--json` output; call `full_text()`. Verified on a long-form post with 50 links: 50 of 50 links returned (was 9).

> **Standing rule:** when they send an x.com link with little
> or no commentary, FETCH THE FULL CONTENT HERE FIRST, then respond. Do not
> summarise off the preview card, the post text, or an article abstract and then
> offer to pull the rest. Pulling the rest is step one. If the official read does
> not return the long-form article body, go straight to `--resolver fxtwitter`,
> which can return full X Article bodies for free.
> Say plainly if only a partial body came back; never infer the
> rest. Class-level version of this rule: AGENTS.md, "Shared Links: Fetch the
> Full Article by Default".

```
python3 scripts/fetch_x.py --url https://x.com/user/status/123
python3 scripts/fetch_x.py --id 123 --raw
python3 scripts/fetch_x.py --url <url> --resolver fxtwitter   # free, unofficial
```

Default resolver is `official`: `GET /2/tweets` with an app-only bearer minted
at runtime from the consumer pair, so no bearer sits in storage going stale.
Costs $0.005 per lookup.

`fxtwitter` is a free unofficial public mirror kept as a deliberate zero-cost
opt in. It is never the automatic default and never a silent fallback. Choose it
consciously when cost matters more than using the official interface.

Do not scrape x.com via WebFetch. WebFetch against x.com returns 402. Do not
invent tweet content.

## Posting

Posting uses **OAuth 1.0a with four static keys**, all copied from the portal.
No browser flow, no consent screen, no refresh token, no expiry.
The OAuth 2.0 PKCE browser flow and its
loopback listener were DELETED, not disabled, so nobody drifts back to them.

The four keys, all on the same page (your app, **Keys and tokens**):

| Portal label | Keychain account |
| --- | --- |
| API Key | `x-api-consumer-key` |
| API Key Secret | `x-api-consumer-secret` |
| Access Token | `x-api-access-token` |
| Access Token Secret | `x-api-access-token-secret` |

**Prerequisite, and it is the usual blocker.** The "Access Token and Secret"
section only appears once **User authentication settings** is switched on for
the app. Until then the portal will not issue the pair, and every user-context
call fails. With that setting off, the OAuth 2.0 consent
page returns "Something went wrong. You weren't able to give access to the App"
and OAuth 1.0a `request_token` returns "Could not authenticate you", while the
app-only read path keeps working perfectly on the same credentials. That
contrast is the fingerprint of this specific gap.

```
python3 scripts/post_x.py "text"                  # DRY RUN, shows cost
python3 scripts/post_x.py "part 1" "part 2"       # dry run of a thread
python3 scripts/post_x.py "text" --confirm        # publishes
python3 scripts/post_x.py --whoami                # verify identity, posts nothing
```

Dry run is the default. `--confirm` is the only way anything publishes, and it
means the owner approved that exact text.

## Articles (long form)

X Articles publish via the v2 API and the SAME OAuth 1.0a keys.
Publishing requires
Premium on the account.

Use `x_client.py`:

```python
aid = x_client.create_article_draft('Title', ['para one', 'para two'])
pid = x_client.publish_article(aid, confirm=True)   # confirm-gated, counts against post ceilings
x_client.delete_post(pid)                           # also deletes published articles
```

**Schema trap, learned from the API's own 400s (do not rediscover this):** the
documented/blogged DraftJS `content_state` shape is WRONG. The API rejects
`entityMap`, `key`, `depth`, `inlineStyleRanges`, `entityRanges` and `data`
with "not defined in the schema". The accepted shape is exactly:

```json
{"title": "t", "content_state": {"blocks": [{"text": "...", "type": "unstyled"}], "entities": []}}
```

blocks carry `text` + `type` only; a top-level `entities` ARRAY is required
(an `entityMap` object is refused). `article_content_state()` builds this
correctly; always go through it.

Endpoints: `POST /2/articles/draft` returns `data.id`;
`POST /2/articles/{id}/publish` returns `data.post_id`; the published article
is a post, so `GET /2/tweets/{post_id}` (with `tweet.fields=article`) reads it
back and `DELETE /2/tweets/{post_id}` removes it.

## Searching (research workers use this)

```
python3 scripts/search_x.py --query '"example.com" -is:retweet' --max 20
python3 scripts/search_x.py --query 'claude code subscription lang:en' --max 50 --json
```

Official `GET /2/tweets/search/recent` (last 7 days) with the same app-only
bearer. $0.005 per post returned, `--max` 10 to 100, `READ_DAILY_CAP` checked
before the request leaves, spend recorded in the usage ledger. This is the
sanctioned X rung of the research ladder
(`x_System/Skills/utilities/research-routing/SKILL.md`). Zero results is a
real answer for the 7-day window, not an error.

## Failure behaviour

Every script fails closed with the reason named. There is no session fallback to
discover mid-publish:

- reads without a consumer pair: `no app credential`
- posting without the access token pair: names the missing accounts and the
  User authentication settings gate
- over a ceiling: refuses, says which ceiling, publishes nothing

### Status and the "402" diagnosis

- **Verify official reads.** Check whether `fetch_x.py --id 20` returns the post and
  `search_x.py` returns a clean result set before treating the consumer pair
  in Keychain as valid.
- **The 402 a research worker hit was WebFetch against x.com, not this skill.**
  X answers any non-API scrape with HTTP 402. That is expected and permanent; it
  says nothing about our credentials. Route X research through `search_x.py`
  and `fetch_x.py`, never WebFetch.
- **If this skill itself ever returns 402** (`HTTP 402 from /2/...`), that is X's
  pay per usage account out of credit or over the spend cap. Unblock: The owner
  opens the billing console (link in Account reference, signed in as the X
  developer account owner), checks the credit balance and the monthly cap, and
  tops up if they choose. Agents never buy credits or change the cap. Success
  check: `python3 scripts/fetch_x.py --id 20` prints the post.
- **401 or 403 error 99** means the consumer key or secret was rotated or
  revoked: The owner reissues them in the X developer portal and stores them with the
  `keychain_login_write.py --prompt --allow-agents <name>` command. Success check is the same.

## Related

The auto-marketing harvester (`x_System/Skills/marketing/aio-outreach/`) uses
the same official app-only auth for its five X search sources, with its own
per-run and per-day read ceilings, and verifies the posting account identity via
`x_client.whoami()`.

---
name: loom-community-post
description: Convert a Loom demo into a review-gated YourCompany Community topic with an embedded Loom video, screenshot breakdown, and bottom FAQ. Runs comms/loom first, drafts a community-safe post, previews it, and posts through Codex computer/browser use only after explicit approval.
user-invocable: true
allowed-tools: Read, Edit, Bash, Grep, Glob, WebFetch, Browser
deps: [comms/loom, comms, outbound-consistency, claim-verification, marketing/seo]
version: 1.4
last_updated: 2026-05-25
exportable: true
---

# Skill: Loom Community Post

Turn a Loom demo into a YourCompany Community topic at `https://community.company.example`.

Use this skill when the owner asks to take a Loom video, Slack thread with a Loom link, or existing Loom note and post it to the YourCompany Community.

## Hard Rules

**Every offsite post goes to PrimeIndexer:** every YouTube community post, third-party post and video placed on another site is submitted to PrimeIndexer once it is live and has passed `x_System/Scripts/offsite_third_party_check.py`. Team posts are read daily from the Daily Video Queue Posting Log tab (column F) and the job writes the date into column M (Indexed). Anything else, including community posts, goes on one line in `utilities/api/primeindexer-api/state/offsite-manual-queue.txt`, or submit at once with `utilities/api/primeindexer-api/scripts/submit_urls.py <url>`. The daily `offsite_sync.py` job (1:15 PM) picks up both. Never buy credits.

1. Never post to the community by default.
2. Always run `x_System/Skills/comms/loom/SKILL.md` first unless an existing processed Loom note is explicitly supplied and verified.
3. Always show the owner the exact title, category, tags, and full body before any publish attempt.
4. Never include internal-only details: API keys, internal Slack mentions, private channel names, localhost URLs, employee-only caveats, hidden roadmap details, or unapproved launch/status claims.
5. Do not say "out of the box", "released", "available", "launched", or "built in" unless the source material explicitly supports it and the owner approves that exact wording.
6. Label uncertain product work as a demo, prototype, test, or concept based only on the source evidence.
7. Run claim verification for the draft as Tier 2 external communication.
8. Run outbound consistency as `info_only` before presenting the final draft if the post is written as the owner or on behalf of YourCompany.
9. Publishing uses Codex computer/browser use as the primary path and requires a fresh explicit approval in the current session.
10. Do not use Discourse API credentials as the default path. The API helper is a legacy fallback only when browser posting is unavailable and the owner explicitly approves the fallback.
11. The Loom video must be embedded in the post, not presented as a labeled text link. Prefer Discourse onebox embedding by placing the bare Loom share URL on its own line. If Discourse fails to embed it, use the Loom embed HTML only if the community accepts and renders it.
12. The post must include the processed Loom breakdown with screenshots so readers can skim the full video without watching it.
13. The post must end with an AEO-style FAQ section after the full video breakdown, following the local SEO FAQ pattern: 5-8 questions, answers of roughly 30-60 words, standalone answers that an AI search engine can lift, and at least one honest negative answer when relevant.

## Inputs

Accepted inputs:

- Slack permalink containing a Loom URL.
- Direct Loom URL.
- Existing processed Loom note path.

If the input is a Slack permalink:

1. Fetch the Slack message and thread.
2. Extract all Loom URLs.
3. Capture source context: author, timestamp, channel permalink, and any warnings or positioning caveats.
4. If there are multiple Loom URLs, deduplicate exact duplicates. If different videos remain, ask which one to process.

## Community Defaults

Default category routing:

| Category | Use When | Public URL |
|---|---|---|
| Advanced Uses | API, MCP, automations, data sets, integrations, advanced workflow patterns | `https://community.company.example/c/advanced-uses/27` |
| Use Cases | Customer-style examples, practical workflow examples, non-technical product usage | `https://community.company.example/c/use-cases/22` |
| Announcements | Official product releases only, requires explicit approval | `https://community.company.example/c/announcements/10` |
| How To | Step-by-step tutorial or support answer | `https://community.company.example/c/how-to/23` |

Default tags for API/MCP demos:

- `api`
- `workflows`
- `automations`
- `ai`

Only use tags accepted by the community. If the API rejects tags, retry without nonessential tags after review.

## Workflow

### Step 1: Resolve Source

Resolve the input to one Loom URL and one source context block.

Record:

- Loom URL.
- Slack source permalink, if applicable.
- Source author and timestamp, if available.
- Any caveat in the source, especially whether the demo is still being tested.

### Step 2: Run Loom Skill

Load and execute:

`x_System/Skills/comms/loom/SKILL.md`

Required output:

- Processed Loom note in `Efforts/Work/Loom/`.
- Saved screenshots in `x_System/Attachments/`.
- Updated Loom state file.
- A section-by-section breakdown with screenshots, timestamps, short explanations, and key points.

If the Loom was already processed, read the existing note and verify it matches the current Loom URL before using it.

### Step 3: Extract Public-Safe Brief

From the Loom note, extract:

- One-sentence demo premise.
- 3-5 concrete things shown.
- What the viewer can learn.
- One clear question or CTA for the community.
- Any caveats from the Slack source that constrain wording.
- Every useful screenshot section from the Loom note, including title, timestamp range, screenshot path, explanation, and key point.
- 5-8 FAQ questions and answers based only on the Loom note and verified source context.

Remove or soften any claim that is not supported by the Loom note or source Slack thread.

### Step 4: Draft Community Topic

Write a Discourse-ready topic with:

- Title under 90 characters.
- Category.
- Tags.
- Body in plain Markdown.
- An opening line that says the post includes a summary and an embedded video.
- The bare Loom URL on its own line near the top so Discourse can render it as an embedded video.
- 1-2 short paragraphs of summary context.
- A short numbered or bulleted list only if it genuinely improves scanability.
- One closing question for community feedback.
- A final breakdown section introduced with: "Below is the breakdown of the full video if you prefer to skim it."
- The full Loom breakdown after that intro, using each selected screenshot from `x_System/Attachments/` and the section text from the processed Loom note.
- A final `## FAQ` section after the full video breakdown.

Required body structure:

```markdown
Here's a summary and an embedded video of the demo.

[short summary]

https://www.loom.com/share/...

[what the demo shows]

[community question]

Below is the breakdown of the full video if you prefer to skim it.

## Video breakdown

### 1. Section title

![Short alt text](uploaded-or-renderable-image-url)

[section explanation]

**Key point:** ...

<small>00:00 to 00:37</small>

## FAQ

<details>
<summary>Question phrased the way an operator would search</summary>

Standalone 30-60 word answer.

</details>
```

Screenshot rules:

- Do not leave Obsidian wiki image links such as `![[image.png]]` in the community body.
- Before publishing, convert every screenshot to a Discourse-renderable Markdown image URL.
- Use the screenshot titles as alt text.
- Include only screenshots that add useful visual context. Six screenshots is acceptable for a 3-4 minute Loom.
- If an image upload fails, stop and ask the owner whether to publish without screenshots. Do not silently drop the breakdown.

FAQ rules:

- Use 5-8 questions.
- Phrase questions the way a non-technical operator would search or ask in a community.
- Keep answers factual, specific, and source-grounded.
- Make each answer readable as a standalone answer.
- Include at least one honest negative answer when it builds trust, especially around availability, autonomy, or limits.
- Do not add FAQ schema or JSON-LD to Discourse posts unless the platform explicitly supports it.
- Do not use FAQ answers to introduce unsupported release, availability, customer, security, or performance claims.

Tone:

- Practical, direct, and specific.
- Community-facing, not marketing-heavy.
- No hype words such as "game-changing" or "revolutionary".
- No em dashes.

### Step 5: Verification Gates

Run these gates before presenting the draft:

1. Claim verification: classify as Tier 2 external communication.
2. Confidentiality: confirm no internal-only details are included.
3. Link check: Loom URL and community category URL open.
4. Character check: title under 90 characters, body under 12,000 characters.
5. Outbound consistency: `info_only`, unless the post has a different explicit intent.

### Step 6: Browser Preview

Use Codex computer/browser use as the primary publishing surface.

1. Open `https://community.company.example/new-topic`.
2. Confirm the browser is logged into the correct YourCompany Community account. If login is required, pause and ask the owner to complete login in the browser. Do not handle passwords or 2FA secrets in chat.
3. Upload or paste each screenshot needed by the approved breakdown so Discourse returns renderable image Markdown or URLs.
4. Fill the exact approved title and body into the new topic editor, including the embedded bare Loom URL and the screenshot Markdown.
5. Select the target category.
6. Add tags only if the UI accepts them without creating new tags.
7. Wait for the preview pane to render.
8. Confirm the Loom appears as an embedded playable preview, not just a labeled link.
9. Confirm the FAQ section renders at the bottom, after the full video breakdown, with all questions visible and answers readable.
10. Confirm every screenshot renders in the preview.
11. Capture a screenshot or visible preview summary before the final publish click.

Fallback only: if Codex Browser is not exposed in the current session, use a local browser automation path such as Playwright with an existing authenticated browser profile. If that is unavailable or not logged in, stop and return the manual posting package.

Legacy API dry run remains available for debugging only:

```bash
python3 x_System/Skills/social/loom-community-post/scripts/post_discourse_topic.py \
  --dry-run \
  --title "Topic title" \
  --category advanced-uses \
  --tag api --tag workflows --tag automations --tag ai \
  --body-file /path/to/body.md
```

The API dry run must print the exact payload without using credentials. It is not the normal publish path.

### Step 7: Human Gate

Show the owner:

- Destination: `https://community.company.example`
- Category and category URL.
- Tags.
- Exact title.
- Exact full body.
- Browser preview screenshot or visible preview summary, including whether the Loom embed, FAQ, and screenshots rendered.

Ask for explicit approval to publish. Do not accept vague continuation from a preview context. Approval must name the action, for example: "publish this to YourCompany Community".

### Step 8: Publish

After approval, click the Discourse publish/create-topic button in the browser.

If the browser shows a warning, validation error, login screen, category/tag problem, or changed preview, stop and show the owner the exact issue. Do not silently change copy to make it post.

If the Loom renders only as a text link, stop and either adjust the embed format for approval or ask the owner whether a link-only post is acceptable. Do not publish a link-only Loom post under this skill.

If screenshots do not render, stop and fix the upload/Markdown before publishing.

API fallback is allowed only if all are true:

1. Browser/computer-use posting is unavailable.
2. The owner explicitly approves API fallback.
3. Credentials exist in Keychain through `x_System/Scripts/get-secret.sh`.
4. The API payload exactly matches the approved browser-preview copy.

### Step 9: Verify and Log

After posting:

1. Capture the returned topic URL.
2. Open the topic URL in the browser and verify the title/body rendered.
3. Update the working note with the published URL and date.
4. Add an entry to today's daily log.
5. Report the Loom note, community draft note, and published URL.

## First-Run Reference

First test input:

- Slack source: `https://link.example/removed
- Loom: `https://www.loom.com/share/<video-id>`
- Processed note: `Efforts/Work/Loom/YYYY-MM-DD - YourCompany Example Demo.md`
- Recommended category: Advanced Uses.
- Required caveat: describe as a demo/prototype being tested, not as a released out-of-the-box feature.

## Related

- [[x_System/Skills/comms/loom/SKILL.md]]
- [[x_System/Skills/comms/SKILL.md]]
- [[x_System/Skills/comms/outbound-consistency/SKILL.md]]
- [[x_System/Skills/comms/claim-verification/SKILL.md]]

[[Work]]

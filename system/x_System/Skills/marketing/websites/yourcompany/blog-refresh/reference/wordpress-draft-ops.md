# WordPress Draft Ops Reference

Use this file when reading the source post, backing it up, creating or updating the draft, preserving fields, verifying the result, and protecting the live post.

## Contents

- Read the Existing Post
- Save Original HTML Backup to Inbox
- Preserve the Base Post
- Endpoint Rule for Iframes and Categories
- Carry-Forward Rule
- Date Rule
- More Tag Rule
- Live-Post Safety Rules
- Validation Expectations

## Read the Existing Post

- fetch the current post by slug, URL, or ID
- capture title, slug, status, categories, featured_media, excerpt, seo, and full content
- capture author and publish/update dates
- identify whether the target is published or already a draft

## Save Original HTML Backup to Inbox

Before touching any draft or creating any cloned draft:
- save the original raw HTML of the source post to a new file in `Inbox/`
- filename format: `Inbox/YYYY-MM-DD {Post Title} Original HTML Backup.md`
- include frontmatter with:
  - `title`
  - `date`
  - `source_url`
  - `source_post_id`
  - `source_status`
  - `source_categories` (the live post's categories array as JSON, e.g. `[13, 15]`; required for the categories_preserved verifier check)
  - `source_featured_media` (integer attachment ID at backup time)
  - `source_seo` (the live post's SEO meta block if present, captured verbatim)
  - `backup_type: original-html`
- include a short header noting this is the pre-refresh backup
- store the exact original raw HTML in a fenced code block labeled `html`

This backup is mandatory for every refresh run. Do not create or edit the draft until the backup file exists.

## Preserve the Base Post

If the target post is published:
- do not modify the live post until explicit human approval is given
- use the working document as the default planning surface
- create or use a separate draft cloned from the current live post before making content changes
- preserve the original title unless explicitly requested otherwise
- preserve the original canonical slug unless explicitly requested otherwise
- only touch the live post after the owner explicitly approves the exact live action

If the target is already a draft:
- update that draft directly

## Endpoint Rule for Iframes and Categories

Avoid custom endpoints that cannot reliably preserve iframes or categories.

Reason:
- custom endpoints may sanitize post content through `wp_kses_post`
- sanitization may silently strip `<iframe>` tags
- custom endpoints may silently drop unmatched category slugs

For posts that must preserve iframes or set categories, use the standard WP REST API instead.

After every update to a post with iframes or categories:
- re-fetch the post
- assert iframe count
- assert categories length

## Carry-Forward Rule

Before any update call, preserve:
- `categories`
- `featured_media`
- `seo`

If one of those fields is changing, carry forward the other two unchanged.

Featured image rule:
- every refreshed draft must have a real WordPress featured image set in `featured_media`
- if the source post has `featured_media: 0`, do not preserve that state on the refreshed draft
- preserving an inline hero `<img>` does not satisfy the featured image requirement
- when the inline hero is still good, keep it in the body if appropriate, but still upload/select a featured image and set `featured_media`

## Date Rule

Update the post date under the archetype rule in `../SKILL.md`. Evergreen posts
Feature announcements, case studies, and signed guest
posts preserve the original `date` and `date_gmt`.

When the archetype calls for a date update, set both:
- `date`
- `date_gmt`

Use a sensible morning time:
- 09:00 local
- 13:00 to 14:00 UTC depending on DST

Verify the date in the refetched draft before reporting completion.

## More Tag Rule

ALWAYS validate the `<!--more-->` tag placement.

It must:
- appear exactly as `<!--more-->`
- sit on its own line
- come directly after the closing of paragraph 2 of body text
- appear before any iframe, TOC, CTA, or `<h2>`
- treat the hero `<img>` as not counting as a paragraph

Verify the final position in the refetched raw content.

## Live-Post Safety Rules

- NEVER edit the live published post in place
- NEVER publish without explicit human approval
- NEVER leave a temporary staging draft behind after a successful live replacement

If a staging draft is used and live replacement later succeeds:
- verify the live URL first
- delete only the no-longer-needed staging draft
- record the deleted staging draft ID

## Validation Expectations

Required checks after update:
- title and slug preserved unless intentionally changed
- categories preserved
- featured_media is set to a real media ID after refresh and is not `0`
- seo preserved
- date/date_gmt correct
- `<!--more-->` correct
- iframe count correct where relevant
- preview URL and edit URL captured

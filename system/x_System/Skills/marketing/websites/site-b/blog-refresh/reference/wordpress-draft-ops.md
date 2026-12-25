# WordPress Draft Operations (site-b)

How to read, mutate, and publish site-b.example posts. Two layers: the `site-b-wordpress` MCP (validate, draft, publish, taxonomy) and direct WP REST API (media uploads, metadata, publish, date, author, and JSON-LD-preserving body saves).

## The hybrid pattern (READ THIS FIRST)

The `site-b-wordpress` MCP at `https://wordpress-mcp.example/mcp` enforces a JSON-RPC body-parser limit of ~100KB. After base64 inflation, raw images > ~73KB hit HTTP 413. Photo-realistic blog images at 1200x672 are 200-650KB typical.

**Rule**: use the MCP for reads, validation, and draft operations when the body does not need JSON-LD script preservation. Use direct WP REST for media uploads and for the final content save of any post body containing Article, Person, or FAQPage JSON-LD. Verify that the save path preserves valid `<script type="application/ld+json">` wrappers to prevent `schema_in_script_tags` failures and visible raw JSON. Use appropriately scoped WordPress application credentials for each path.

| Operation | Path |
|---|---|
| Read post / page | `mcp__bm-wordpress__get_ai_post_draft` / `get_ai_page_draft` |
| Validate payload | `mcp__bm-wordpress__validate_ai_post_payload` / `validate_ai_page_payload` |
| Create draft | `mcp__bm-wordpress__create_ai_post_draft` / `create_ai_page_draft` |
| Update draft without JSON-LD | `mcp__bm-wordpress__update_ai_post_draft` / `update_ai_page_draft` |
| Final body save with JSON-LD | `scripts/save_site_b_post.py --post-id <id> --body-path <body-file>` |
| Publish draft | Direct WP REST `POST /wp-json/wp/v2/posts/<id>` with `{"status":"publish","date":"...","date_gmt":"..."}` |
| Search content | `mcp__bm-wordpress__search_ai_content` |
| List taxonomy | `mcp__bm-wordpress__list_categories` / `list_tags` / `list_pages` |
| Schema fetch | `mcp__bm-wordpress__get_ai_post_schema` / `get_ai_page_schema` |
| Upload image <= 70KB | `mcp__bm-wordpress__upload_media_image` (base64) |
| Upload image > 70KB | Direct WP REST `POST /wp-json/wp/v2/media` (multipart binary) |
| Delete media (test cleanup) | Direct WP REST `DELETE /wp-json/wp/v2/media/{id}?force=true` |
| Fetch all posts (queue backfill) | Direct WP REST `GET /wp-json/wp/v2/posts?...` (public read, no auth) |

For posts and pages, the MCP remains useful for schema validation and AI-friendly reads. For Site B refresh posts, use `save_site_b_post.py` for JSON-LD-bearing content. Use the approved authenticated REST endpoint and stop for review if a security control blocks the request. The helper preserves TLS hostname verification and refetches the post to require exact body survival.

## Authentication

| Path | Auth method | Source |
|---|---|---|
| MCP HTTP headers | `X-WP-Username`, `X-WP-App-Password` | Keychain entries for the configured username and application password |
| WP REST authenticated | HTTP Basic Auth with an application password | Keychain |
| WP REST public reads | None | n/a |

In scripts, always use the shared resolver. It checks Keychain first, then
authenticates any registered Site B MCP credential pairs before selecting one:

```python
from site_b_auth import get_wp_credentials
SITE_B_USER, SITE_B_PASS = get_wp_credentials()
```

For a Bash-driven operation, resolve the pair inside Python and perform the
authenticated HTTP request in the same process. Do not export or print either
credential.

NEVER write either value to a plaintext file in the vault, /tmp scripts, env files, or anywhere else. Keychain only.

## Reading a post

### Via MCP (preferred, returns AI-friendly schema)

```python
# mcp__bm-wordpress__get_ai_post_draft({"id": <post_id>})
# Returns: {"success": true, "data": {"result": {"id":..., "title":..., "post_content":..., "featured_media":..., "seo":..., "categories":[...], "tags":[...], "status":..., "slug":..., "date":..., "modified":...}}}
```

### Via search by slug (when ID unknown)

```python
# mcp__bm-wordpress__search_ai_content({"query": "<slug or partial title>", "type": "post", "per_page": 5})
```

## Refresh manifest carry-forward fields

Every `update_ai_post_draft` payload MUST carry forward these fields explicitly:

```json
{
  "id": <post_id>,
  "title": "<original or explicitly-refreshed title>",
  "slug": "<original slug, NEVER changed>",
  "post_content": "<refreshed HTML>",
  "excerpt": "<original or refreshed>",
  "featured_media": <new hero attachment id, NEVER 0>,
  "categories": ["<existing category slug>", "<existing category slug>"],
  "tags": ["<existing tag slug>", "..."],
  "seo": {
    "title": "<seo title>",
    "description": "<seo description, refreshed if intro rewritten>"
  },
  "requested_by": "claude-code-owner",
  "source": "site-b-blog-refresh"
}
```

Validate before updating:

```python
# mcp__bm-wordpress__validate_ai_post_payload({"operation": "update", "payload": {...}})
```

Fix validation errors before calling update.

## Author and date metadata

Read shared editorial and `site-b/reference/content-evidence-contract.md`. The MCP does not expose all author/date fields; use authenticated direct WP REST for required metadata. Preserve existing attribution on refresh unless verified contribution supports a change. Never automatically assign a fixed author account. Align the visible byline and Article author with the real attribution.

New posts use actual first-publication timestamps. Refreshes preserve original `date`/`date_gmt`; record real substantive updates through visible last-updated and `dateModified`. Never randomize dates. Re-fetch raw metadata and bare live output to verify agreement. If a publish transition produces `status=future`, resolve the timezone/hook issue while preserving the truthful timestamp; do not cosmetically backdate to bypass it. Existing published pages stay live during repair.

## Uploading media (the WP REST path)

### Hero or inline image > 70KB (the common case)

```bash
curl -s -X POST \
  -u "$SITE_B_USER:$SITE_B_PASS" \
  -H "Content-Disposition: attachment; filename=<post-slug>-hero.jpg" \
  -H "Content-Type: image/jpeg" \
  --data-binary @/tmp/<post-slug>_hero.jpg \
  "https://site-b.example/wp-json/wp/v2/media"
```

Returns the standard WP attachment JSON:

```json
{
  "id": 12345,
  "source_url": "https://site-b.example/wp-content/uploads/2026/05/post-slug-hero.jpg",
  "alt_text": "",
  "title": {"rendered": "post-slug-hero"},
  "media_details": {"width": 1200, "height": 672, "filesize": 400000, "file": "2026/05/post-slug-hero.jpg"}
}
```

The `alt_text` comes back EMPTY by default. Set it via a follow-up PATCH:

```bash
curl -s -X POST -u "$SITE_B_USER:$SITE_B_PASS" \
  -H "Content-Type: application/json" \
  -d "{\"alt_text\":\"<descriptive alt text >= 10 chars>\",\"title\":\"<descriptive title>\"}" \
  "https://site-b.example/wp-json/wp/v2/media/<attachment_id>"
```

Use the `id` as `featured_media` in the subsequent MCP `update_ai_post_draft` payload, OR embed the `source_url` inline in `post_content` for inline images.

### Tiny icon or thumbnail <= 70KB (rare)

```python
# mcp__bm-wordpress__upload_media_image({
#   "base64_data": "<base64 string>",
#   "mime_type": "image/jpeg",
#   "filename": "<post-slug>-icon",
#   "alt_text": "<descriptive alt>",
#   "title": "<descriptive title>"
# })
```

The MCP returns the attachment_id, source_url, etc. Same downstream usage.

## Hero image placement (DO NOT embed in body)

The Site B theme **does auto-render `featured_media`** as a hero above the article body. Setting `featured_media` to a valid attachment ID is sufficient. The body must NOT embed the same image as a `<figure>` block, or the same hero will render twice stacked at the top of the live page.

Inspect the fully rendered page because a body-only WebFetch result can omit the theme-rendered hero. Prevent duplicate heroes by keeping the hero exclusively in `featured_media`.

The verifier check `hero_inline_in_body` enforces the inverse: the body MUST NOT contain an `<img>` whose class or src filename references `featured_media`. The check name was kept for registry compatibility but the semantics are now "hero must NOT be inline in body".

Inline images at H3 boundaries are still embedded as `<figure>` blocks in body. The rule only applies to the hero / featured_media.

## More-tag placement

WordPress treats the first `<!--more-->` in the body as the excerpt cutoff. Site B convention: directly after body paragraph 2 (the intro hook + bridge paragraph), before any iframe or H2.

```html
<!-- wp:paragraph --><p>Paragraph 1 content.</p><!-- /wp:paragraph -->
<!-- wp:paragraph --><p>Paragraph 2 content.</p><!-- /wp:paragraph -->
<!--more-->
<!-- wp:heading {"level":2} --><h2>First H2</h2><!-- /wp:heading -->
```

The verifier check `more_tag_after_p2` enforces this.

## Optional FAQ schema

FAQs are optional and have no fixed count. If present, use useful unresolved questions with direct answers. If FAQPage JSON-LD is supplied, match the visible content exactly and save it through the script-preserving direct REST path. Re-fetch both raw content and live rendered HTML; ensure valid JSON, no conflicting duplicate graph and no visible raw JSON. See shared editorial for the full rule.

## Mid-article product card removal

The original Site B blog has a single product card widget inserted mid-article (typically after the intro or after the first major section). Pattern detection: an HTML block containing both a manual code like `ABR\d+M` and a price `\$\d+(\.\d+)?`, often inside `<aside>` or `<div class="product-card">` or as a shortcode.

During refresh, strip this entire block. Keep the top banner product widget (above the article) and the bottom product grid widget (below the article).

The verifier check `mid_article_product_card_removed` flags refreshes that leave the mid-article product widget in place.

## Iframe and YouTube embeds

Preserve all iframes from the original. If a YouTube iframe lacks a responsive wrapper, wrap it:

```html
<div style="position:relative;padding-bottom:56.25%;height:0;overflow:hidden;margin:0 0 1.5em;">
  <iframe src="//www.youtube.com/embed/<VIDEO_ID>" style="position:absolute;top:0;left:0;width:100%;height:100%;border:0;" frameborder="0" allowfullscreen></iframe>
</div>
```

The verifier check `youtube_iframe_responsive_wrapper` flags bare YouTube iframes.

## Headings inside Gutenberg blocks

Every H2 and H3 in the refreshed body must be wrapped in a `<!-- wp:heading -->` block when the post contains any Gutenberg block markers. Bare `<h2>` tags interleaved with `<!-- wp:image -->` blocks render INLINE with the preceding paragraph due to `wpautop` disruption.

```html
<!-- wp:heading {"level":2} -->
<h2>Section Title</h2>
<!-- /wp:heading -->
```

The verifier check `headings_in_wp_block` enforces this.

## Publish

```python
# mcp__bm-wordpress__publish_ai_post({"id": <post_id>, "requested_by": "claude-code-owner", "source": "site-b-blog-refresh"})
```

Then re-fetch with `get_ai_post_draft` to verify `status == "publish"`. Note: there is no `restore_to_draft` operation in the MCP. To revert a published post, the tripwire script uses `update_ai_post_draft` with status omitted (returns to whatever state WP keeps it in) and re-publishes if needed.

## Restore (revert via tripwire)

If the post-publish tripwire fails, restore from backup:

1. Read the backup file (`Efforts/site-b/Marketing/Blog Refresh Backups/<date>_<slug>.md`) for the restore payload.
2. Call `mcp__bm-wordpress__update_ai_post_draft` with the original title, post_content, featured_media, categories, tags, seo.
3. Optionally update date via WP REST PATCH to restore the original date.
4. Call `mcp__bm-wordpress__publish_ai_post` to flip back to published.
5. Re-fetch and verify.

`scripts/restore_live_post.py` automates this.

## Backup format

The backup file under `Efforts/site-b/Marketing/Blog Refresh Backups/<YYYY-MM-DD>_<slug>.md`:

```markdown
---
post_id: <post_id>
slug: <post-slug>
backed_up_at: <iso-timestamp>
run_id: <run-id>
restore_payload_path: <relative-path-to-json>
---

# Backup of "<title>"

URL: <live-url>
Original date: <iso>
Original featured_media: <attachment_id>
Original categories: <slugs>
Original tags: <slugs>

## Restore payload

(see <restore-payload-path>.json for the exact MCP update payload)

## Original post_content (raw)

<full HTML content here>

## Featured media metadata

<JSON dump of GET /wp/v2/media/<id>>
```

A separate `<YYYY-MM-DD>_<slug>.restore.json` file alongside it holds the exact payload for `update_ai_post_draft`.

## Cold-start tolerance

The Render-hosted MCP server cold-starts after idle. First call after 15+ minutes can take 30-60 seconds. Scripts must:
- Use a 90-second timeout on the first call of each run
- Retry once on connection timeout
- Log latency for diagnostic purposes

A pre-run warm-up call to `get_ai_post_schema` is a cheap way to wake the server before the real work begins.

## Public WP REST for queue backfill

For the picker and one-off discovery work, the public WP REST endpoint requires no auth:

```bash
curl -s "https://site-b.example/wp-json/wp/v2/posts?per_page=100&page=<n>&orderby=date&order=desc&_fields=id,date,modified,slug,link,title,categories,tags,featured_media,status&status=publish"
```

Headers `X-WP-TotalPages` and `X-WP-Total` give pagination metadata. Use the returned totals to determine how many pages to fetch.

## Test cleanup

Test uploads created during smoke tests or QA failures must be cleaned up to avoid orphan media:

```bash
curl -s -X DELETE -u "$SITE_B_USER:$SITE_B_PASS" \
  "https://site-b.example/wp-json/wp/v2/media/<attachment_id>?force=true"
```

`force=true` skips the trash, immediate hard delete.

## Related

- Parent Site B skill: `marketing/websites/site-b/SKILL.md`
- Image generation: `site-b/blog-refresh/reference/image-system.md`
- Editorial pass: `site-b/blog-refresh/reference/editorial-refresh.md`
- Backup script: `site-b/blog-refresh/scripts/backup_live_post.py`
- Upload helpers: `site-b/blog-refresh/scripts/upload_site_b_hero.py`, `upload_site_b_inline.py`

## Trailing newline breaks the save verification

`save_site_b_post.py` byte-compares the body it sent against the body WordPress
returns. WordPress trims a single trailing newline, so a body file that ends in
`\n` always reports `Post-save verification failed: WordPress content differs
from the requested body` even though the save landed correctly. Strip the
trailing newline from the body file before calling the script. Verify the
saved content against the normalized input.

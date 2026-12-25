# YourCompany Website UAT Testing

User Acceptance Testing for the YourCompany website. Run after every content change (publish, refresh, hero replacement, inline image swap, content edit, metadata update) to verify the live page is correct and functional.

This is a cross-lane concern. Every child skill that modifies a live page must run UAT before reporting success.

## When to Run

- After publishing a new page or post
- After refreshing an existing page or post
- After replacing a hero image
- After replacing or adding inline images
- After editing content, metadata, or SEO fields
- After any WP REST API update to a live page
- Before reporting success to the owner or Slack

## UAT Test Suite

### 1. Page Load Test

Navigate to the live URL with Playwright. Verify:

- [ ] HTTP status is 200 (not 404, 500, or redirect loop)
- [ ] Page title matches expected title
- [ ] No JavaScript console errors (warnings are acceptable)
- [ ] Page loads within 10 seconds

### 2. Hero Image Test

Find the hero/featured image on the page:

- [ ] Hero image loads (`complete: true`, `naturalWidth > 0`)
- [ ] Hero image dimensions are correct (1920x1080 source, displayed at content width)
- [ ] Hero alt text is present and descriptive (not empty, not just the slug)
- [ ] og:image meta tag matches the hero URL
- [ ] No visible artifacts in the hero (take screenshot, inspect at 100%)

**Visual inspection (mandatory):** Download and crop the hero person area. Check for:

- [ ] Face is fully visible (not washed out by background removal)
- [ ] No white blotches or discoloration on skin, hair, or clothing
- [ ] Arms, hands, and prop geometry are physically plausible
- [ ] No background removal residue (gray smudge around edges)
- [ ] Person reads as a real photographic human, not cartoon or AI-distorted

### 3. Inline Image Test

For every inline content image (excluding hero):

- [ ] Image loads (`complete: true`, `naturalWidth > 0`)
- [ ] Image has alt text (not empty)
- [ ] Image file size is >= 100KB (catches template-assembled primitives)
- [ ] No duplicate image URLs or media IDs across inline images
- [ ] Image count matches expected count (for listicles: one per H2 tool entry)

**Visual inspection (mandatory):** Download and visually inspect every inline image. Check for:

- [ ] Real photographic B&W human (not gray stick-figure silhouettes)
- [ ] Section-specific content (not the same template with only the label/color swapped)
- [ ] No repeated composition across sibling images (each must be visually distinct)
- [ ] No AI rendering artifacts on person (white blotches, discoloration, impossible geometry)
- [ ] No smudged, hallucinated, or nonsensical text in UI elements
- [ ] Product UI surface is recognizable and section-specific (not a generic kanban/dashboard skeleton)

For posts with 5+ inline images, spawn a sub-agent to download and inspect each image in parallel. The sub-agent reads each image file and reports PASS/FAIL per image with specific defects found. Any single image FAIL blocks the UAT.

### 4. Content Integrity Test

Extract the rendered page text and verify:

- [ ] H2 headings match the table of contents / anchor links
- [ ] All anchor links (`#section-id`) resolve to elements on the page
- [ ] No broken internal links (href to company.example that 404)
- [ ] No editorial meta-commentary: no refresh meta-commentary ("This refreshed list", "I re-centered"), no self-referential internal linking rationale ("YourCompany already has related resources on", "We already cover"), no first-person editorial voice describing curation process
- [ ] No empty paragraphs or orphaned HTML tags visible to the reader
- [ ] Iframes present and loading (YouTube embeds, YourCompany template embeds)
- [ ] YouTube iframes use `width="100%"` (no fixed pixel width)
- [ ] YourCompany template iframes use `width="100%" height="600"`

### 5. SEO and Metadata Test

Check meta tags and structured data:

- [ ] `<title>` tag is present and correct
- [ ] `meta[name="description"]` is present and non-empty
- [ ] og:title, og:description, og:image are present
- [ ] Canonical URL is correct (no trailing slash mismatch, no duplicate)
- [ ] No `noindex` tag (unless the page is intentionally de-indexed)
- [ ] FAQ schema blocks have `schemaBlockId` attributes (for demand pages with FAQ)

### 6. Mobile Responsiveness Test

Resize the viewport to mobile (375x812) and verify:

- [ ] No horizontal overflow / horizontal scrollbar
- [ ] Images scale within the viewport (no fixed-width overflow)
- [ ] Text is readable without zooming
- [ ] YouTube/iframe embeds do not overflow
- [ ] Navigation is accessible

### 7. Link Validation Test

Check all links on the page:

- [ ] Internal links (company.example) return 200
- [ ] External links are LIVE (not 404, 410, DNS failure, or connection refused)
- [ ] No `javascript:void(0)` or empty `href="#"` links (except anchor navigation)
- [ ] No links to staging, localhost, or dev environments

**Do NOT use a bare HEAD fetch to decide an external link is broken.** Reputable
publishers (mckinsey.com, gartner.com, pmi.org, hbr.org, forbes.com, and peers)
sit behind bot protection that returns 403 / 405 / 429 or hangs on a HEAD request
from a non-browser client. A 403 from a bot wall is NOT a broken link, and
Do not hold a page in DRAFT on this check alone when its citations work.


Run external-link validation through `scripts/check_links.py`, which does the
correct tiered check: browser-UA HEAD, then a browser-UA GET retry on a bot-block
signature, then a small trusted-publisher allowlist that treats a bot wall on a
reachable, high-authority host as live (a genuine 404 / 410 / DNS failure still
fails, even on a trusted host). Only mark a link broken if `check_links.py` marks
it broken.

Facebook can return HTTP 400 with a rendered `Temporarily Blocked` page to
automated checks even for a live public profile URL. `check_links.py` treats
Facebook HTTP 400 as a live social bot wall when the HTTP layer returned a
response. A genuine Facebook 404, DNS failure, or connection failure still fails.

```
# collect the external hrefs from the page (via browser_evaluate), then:
python3 .../yourcompany/scripts/check_links.py --json <url> <url> ...
# exit 0 = all live; exit 1 = one or more genuinely broken (gate to DRAFT)
```

## Execution Method

Use Playwright MCP tools to execute all tests against the live page:

1. `browser_navigate` to the URL
2. `browser_evaluate` to extract page data (images, links, meta tags, headings, console errors)
3. `browser_take_screenshot` for visual inspection (desktop viewport)
4. `browser_resize` to 375x812, then `browser_take_screenshot` for mobile
5. `browser_evaluate` to extract every external href on the page, then validate
   liveness with `scripts/check_links.py` (see Link Validation Test above). Do NOT
   decide an external link is broken from a bare `fetch(url, {method: 'HEAD'})`:
   reputable publishers bot-block HEAD with a 403, and that is not a broken link.

### Browser backend recovery

If Browser discovery exposes zero backends, do not mark rendered UAT unavailable
until the Node Playwright MCP runtime has also been tested. Import `playwright`
through `mcp__node_repl__js` and launch Chromium against the installed Google
Chrome binary:

`/Applications/Google Chrome.app/Contents/MacOS/Google Chrome`

This is the required recovery path when Playwright is installed but its default
bundled executable points to a missing cache revision. Prove the recovery with a
real navigation to the live URL, HTTP 200, expected rendered title, and a desktop
screenshot before continuing. The explicit Chrome executable changes only the
browser backend. All desktop, mobile, screenshot, console, image, metadata,
content, and link-validation gates remain mandatory.

## Result Format

Report results as a structured UAT report:

```
UAT REPORT: <page URL>
Date: YYYY-MM-DD HH:MM PT
Trigger: <what change was made>

1. Page Load:        PASS/FAIL  [detail]
2. Hero Image:       PASS/FAIL  [detail]
3. Inline Images:    PASS/FAIL  [detail]
4. Content Integrity: PASS/FAIL [detail]
5. SEO & Metadata:   PASS/FAIL  [detail]
6. Mobile Response:  PASS/FAIL  [detail]
7. Link Validation:  PASS/FAIL  [detail]

Overall: PASS/FAIL (X/7 sections passed)
```

Any FAIL blocks the success report. Fix the issue and re-run UAT.

## Integration with Lane Skills

Every lane skill that publishes or updates a live page must include a UAT step:

- Blog creation: UAT after publish (Step 13)
- Blog refresh: UAT after publish and before Slack notification
- Demand page creation: UAT after publish
- Demand page refresh: UAT after publish
- BOFU: UAT after publish
- Landing/page: UAT after publish
- Any ad-hoc edit: UAT before reporting done

The UAT step is a hard gate. Do not report success or post Slack notifications until UAT passes. If UAT fails, fix the issue and re-run. If the fix requires a content change, the change itself triggers another UAT run.

## What UAT Does NOT Cover

- SEO ranking or indexation (that is page-performance)
- Content quality or editorial judgment (that is the lane skill's editorial pass)
- Image generation quality (that is the image contract system QA)
- Verifier checks (those run pre-publish; UAT runs post-publish on the live page)

UAT is the final confirmation that what the reader sees on the live page is correct and functional.

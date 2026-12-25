---
name: social-media-post
description: Publish content to social media via Blotato. Central posting skill referenced by all content creation sub-skills (LinkedIn, X, TikTok, YouTube, Facebook, Instagram). Enforces pre-publish character cap verification using marketing/create/reference/character-limits.md.
argument-hint: "[platform] [content or working doc path]"
user-invocable: false
allowed-tools: Read, Bash, Edit
version: 1.2
last_updated: 2026-12-22
exportable: true
---

> **No UTM in social posts.** Every post, reply, first comment, quote post and caption uses the clean link with no utm_ tags, on every platform and account. Ads and emails keep their own rules. Enforced by `voice-lab/scripts/social_checks.py` in `voice_lab.py slop` and `blotato-api/scripts/post.py`. Rule no-utm-in-social-posts.

> **Every relevant skill before any social post.** Run `voice_lab.py voice --channel <platform> --brand yourproduct` (brand flag for any YourProduct copy). It prints the voice guide, this platform skill, the writing-systems, publishing and Blotato skills and the YourProduct brand files, and records them. Read and run every step. `voice_lab.py slop` refuses a social post whose receipt lacks them. Lock only lines the owner wrote as copy, never an instruction they gave a worker (for example, an internal instruction given in conversation must not be used verbatim to open a launch draft). Rule every-skill-before-social-post.

> **Writing paths.** Before drafting, offer the writing paths printed at the end of the voice pack, Storyworthy first (`storyworthy-five-second-moment`, a true story built on one five-second moment of change). A path the owner names wins; otherwise rotate and label each variation with its path. Picking Storyworthy: rerun `voice_lab.py voice --channel <c> --system storyworthy-five-second-moment`. Canonical: `marketing/create/writing-systems/SKILL.md` (Writing paths).


> **Anti-slop gate:** every draft under the owner's name passes `marketing/voice-lab/scripts/voice_lab.py slop` after every revision, before any code, card or publish. Judge-based, two samples, either FAIL vetoes. `blotato-api/scripts/post.py` refuses their personal LinkedIn, X and Facebook without a PASS receipt for the exact bytes. Details: `marketing/voice-lab/SKILL.md`.

# Social Media Posting

Central skill for publishing content to social media. All content creation sub-skills (LinkedIn, tweet, thread, blog, etc.) route here when the user says "post it" or "publish."

## How It Works

Publishing goes through the Blotato API via `x_System/Skills/utilities/api/blotato-api/SKILL.md`.

## Connected Accounts

| Platform | Account | Default posting target |
|----------|---------|----------------------|
| LinkedIn | the owner (personal) | Personal profile |
| LinkedIn | YourCompany (company page) | Company announcements only |
| X/Twitter | @owner | Personal |
| Facebook | the owner | Personal profile |
| YouTube | the owner | Personal channel |
| TikTok | @owner | Personal |

## Pre-Publish Character Verification (Mandatory)

This is a hard gate. The publish skill MUST run this check before calling any post API (Blotato, X API, native LinkedIn, etc.). The compose-time check in each channel skill is the primary defense; this is the safety net.

### Procedure

1. Read the final post text from the working doc.
2. Run exact byte count: `echo -n "$TEXT" | wc -c`
3. Look up the platform's hard cap from `marketing/create/reference/character-limits.md`.
4. **If count > cap:** STOP. Do NOT call the post API. Return to the channel skill drafting flow with the over-cap finding. Notify the owner the draft needs trimming and explicit re-approval before re-attempting.
5. **If count > (cap - 50):** Warn the owner before posting. Confirm they have read the count and accept. The buffer absorbs emoji multi-byte encoding, trailing whitespace, URL auto-shortening, and last-mile typo fixes.
6. **If count <= (cap - 50):** Proceed.

### Why this gate exists

Platform APIs reject over-limit posts at publish time (for example, LinkedIn rejects posts over 3,000 characters with a 422 error), which risks rushed edits after approval. This pre-publish gate prevents the API call from happening in the first place when the draft is over cap.

### Never trim and re-post without explicit re-approval

If the draft exceeds the cap and a trim is required, the trimmed draft is a NEW draft. It needs explicit the owner approval before posting. Do NOT auto-trim and post.

---

## Posting Workflow

1. **Read the working document.** Get the final post copy, selected image, and platform from the working doc in `Efforts/Personal/Brand/Social Media/{channel}/`.

2. **Run Pre-Publish Character Verification (above).** Hard gate. Do not proceed if over cap.

3. **Confirm with the owner.** Show the exact text and image that will be posted. Get explicit "post it" or "ok" before proceeding.

4. **Prepare media.** If the post has an image, get the Google Drive direct download URL:
   - Take the Drive share link file ID
   - Format as: `https://drive.google.com/uc?export=download&id={FILE_ID}`

5. **Post via Blotato script:**
   ```bash
   python3 x_System/Skills/utilities/api/blotato-api/scripts/post.py \
     --platform {platform} \
     --text "Post content here" \
     --media "https://drive.google.com/uc?export=download&id=FILE_ID"
   ```

6. **Capture the public URL.** The script polls and returns the live post URL.

7. **Update the working document:**
   - Set `status: published`
   - Add `published-url: {url}`
   - Add `published-date: {date}`
   - Add `published-char-count: {final byte count}`
   - Voice Lab: `python3 x_System/Skills/marketing/voice-lab/scripts/voice_lab.py capture --id <working doc slug> --channel <linkedin|x> --stage final --file <final text> --url <live url>`, then `voice_lab.py reveal --id <slug>` (see `marketing/voice-lab/SKILL.md`).

8. **Update content ideas.** If the post is linked to a content idea, move it to `published` in `x_System/Assistant/content/_master.md`, append `published:{date}` and the live URL, then run:
   ```bash
   python3 x_System/Skills/content/scripts/content_markdown_tools.py fix-state
   python3 x_System/Skills/content/scripts/content_markdown_tools.py validate
   ```

9. **Post first comment if needed.** Some posts (LinkedIn especially) need a first comment with a link. Post this as a follow-up if noted in the working doc.

10. **Post publish confirmation to Discord #content.** After successful publishing, post a confirmation to the owner's channel via the Discord API skill with the format: `✅ PUBLISHED: "{post title}", {platform}, {live URL}`

11. **Confirm Slack notification (if enabled).** Slack feed notifications are off until the owner configures a target channel and turns them on. If enabled for personal LinkedIn publishes, `x_System/Skills/utilities/api/blotato-api/scripts/post.py` posts a notification to the configured Slack channel after the live URL is captured; verify the script output confirms delivery to that channel. If it prints a warning, log the warning in the working doc and task context before marking the publish workflow complete.

## Platform-Specific Image Dimensions (Mandatory)

When cross-posting content to multiple platforms, generate a **separate image optimized for each platform**. Never reuse the same image file across platforms with different optimal dimensions. Each platform's algorithm rewards native dimensions and penalizes non-native aspect ratios via cropping or letterboxing.

| Platform | Optimal Image Size | Aspect Ratio | Notes |
|----------|-------------------|-------------|-------|
| LinkedIn | 1080 x 1350 | 4:5 portrait | Maximum mobile feed real estate. Default for all LinkedIn posts. |
| X/Twitter | 1600 x 900 | 16:9 landscape | Displays natively in feed. Portrait images get cropped badly. |
| Instagram feed | 1080 x 1080 | 1:1 square | Or 1080x1350 (4:5) for maximum feed space. |
| Instagram Stories/Reels | 1080 x 1920 | 9:16 vertical | Full-screen vertical. |
| Facebook | 1200 x 630 | 1.91:1 landscape | Optimal for feed and link previews. |
| YouTube thumbnail | 1280 x 720 | 16:9 landscape | Bold text, faces, high contrast at small size. |
| TikTok | 1080 x 1920 | 9:16 vertical | Video content only. |
| Blog/website | 1200 x 675 | 16:9 landscape | Standard hero image. |
| Threads | 1080 x 1350 | 4:5 portrait | Shares the Instagram 4:5 feed image. |

### Launch or blog social sets

A social set for a blog post or launch is never the blog hero resized or retitled. Each platform gets its own scene, drawn from a different point in the post, rendered at that platform's native ratio. For any YourProduct image, every scene goes through `marketing/create/image/yourproduct/SKILL.md` (`yourproduct_scene.py generate`, anatomy gate plus two-sample judge) and ships clean, with the words in the post copy (no-overlay P0 in that skill). Give 2 to 3 lead options on X and LinkedIn, an Instagram 4:5 feed image and a 3-frame 9:16 story sequence, a Facebook 1.91:1 image, and reuse the Instagram 4:5 for Threads. When the piece runs on both YourProduct and YourCompany accounts, make two sets, a YourProduct set in the launch video style and a YourCompany set in the blog hero style, and run the variety check in `marketing/create/image/yourproduct/SKILL.md`.

Where the YourProduct workspace skill `branded-social-post` disagrees with this vault, the vault wins for the owner's accounts: it sizes LinkedIn and Facebook at 1200x627 and puts a headline on the image, while this table uses 4:5 for LinkedIn and the YourProduct image skill bans overlays. The owner's personal LinkedIn stays text-only (`marketing/create/linkedin/SKILL.md` P0), so LinkedIn images are for the company and YourProduct pages unless they lift it for that post.

**Workflow when posting to multiple platforms:**
1. Generate the primary image for the primary platform (e.g., LinkedIn at 4:5)
2. For each additional platform, either: (a) generate a new image at that platform's optimal dimensions using the same concept but adapted composition, or (b) re-render the same concept at the target dimensions if the subject works at both ratios
3. Upload each version to Drive separately and attach the correct version to each platform's post

## Platform-Specific Rules

### LinkedIn
- Default to personal profile (omit `--page`)
- Use `--page "YourCompany"` only for official company announcements
- First comment with link: post manually (Blotato doesn't support comments via API)
- **The owner's personal profile: text only, never `--media`** (`marketing/create/linkedin/SKILL.md` P0; `post.py` refuses it)
- **Company pages, image: 1080x1350 (4:5 portrait)**

### X/Twitter
- Single tweets: one `--text`
- Threads: repeat `--text` for each tweet in order
- Blotato handles reply chaining automatically
- **Image: 1600x900 (16:9 landscape)**

### Instagram
- Feed posts: 1080x1080 (1:1) or 1080x1350 (4:5)
- Stories/Reels: 1080x1920 (9:16)

### TikTok
- Video content only
- Script auto-sets privacy to public with comments enabled
- **Video: 1080x1920 (9:16)**

### YouTube
- Video content only
- Script auto-sets title, public visibility, subscriber notification
- **Thumbnail: 1280x720 (16:9)**

### Facebook
- Currently personal profile only
- **Image: 1200x630 (1.91:1)**

## Scheduling

```bash
# Schedule for a specific time
--schedule "2026-03-10T15:00:00Z"

# Use next free slot in Blotato calendar
--next-slot
```

## Dry Run

Always available. Shows the exact payload without posting:

```bash
python3 x_System/Skills/utilities/api/blotato-api/scripts/post.py --dry-run --platform linkedin --text "Post content"
```

## Safety

- Never post without the owner's explicit approval of the exact content
- Always dry-run first if there's any uncertainty
- The Blotato API is async. Wait for the `published` status and capture the URL before marking done.

[[Work]]

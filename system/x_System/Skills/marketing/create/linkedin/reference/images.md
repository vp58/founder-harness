# LinkedIn image reference

LinkedIn posts are TEXT-ONLY by default (P0 in SKILL.md). This file holds the image rules for the logged exceptions and company pages only. Moved here so the main skill is short enough to be read in full.

## Image Generation (Mandatory)

> Follow the owner's media policy in `SKILL.md`. If the owner chooses text-only posts, skip the image steps unless the owner explicitly approves an exception.

Every LinkedIn post must include visuals. The default is a carousel (highest-performing format) plus single-image alternatives. After drafting the post copy, generate visual options and present them to the owner for selection.

**No placeholders or editable elements.** Every generated image must be 100% complete and final as delivered. The owner should never have to open, edit, or modify any image. Never generate images with placeholder zones, "insert photo here" areas, empty boxes for user-added content, dotted outlines, or any element that requires manual editing. If a concept calls for a real photo (e.g. headshot on CTA slide), use a stylized abstract representation, geometric avatar, or silhouette instead. Never leave a blank space where a photo would go.

**Images before review channel.** When the deliverable is going to the Discord review channel, generate and upload all images to Google Drive BEFORE sending the review channel post. The review channel message must include Drive links to the actual generated images, not just text descriptions of proposed concepts. Never send a review channel post with "proposed image ideas" or "images to generate." The images must exist first.

### LinkedIn Image Performance Data (2026 / 360Brew Algorithm)

| Format                        | Avg Engagement Rate | Notes                                                                              |
| ----------------------------- | ------------------- | ---------------------------------------------------------------------------------- |
| Document/PDF carousel         | 6.60%               | Highest performing. 596% above text baseline. 15-20s dwell time from swiping.      |
| Multi-image post (3-4 images) | 6.60%               | Tied for highest. 2x comment rates vs single image. Post ALL images, not pick-one. |
| Native video                  | 5.60%               | Growing 2x faster than other formats. +69% boost with brand in first 4s.           |
| Text-only                     | ~4.00%              | Baseline. Still works if writing is exceptional.                                   |
| Single image                  | 4.85%               | **Now underperforms text-only by ~30%.** Major reversal from pre-2026.             |
| Link post                     | ~1.6%               | **60% reach penalty.** Effectively dead. Never put links in post body.             |

**Critical shift:** LinkedIn's 360Brew algorithm now prioritizes dwell time over reactions. Single images get glanced at and scrolled past. Carousels force swiping (= time on post). Multi-image posts force studying (= time on post). Saves are weighted far higher than likes. Design for bookmark-worthy content, not quick reactions.

**AI image fatigue is real.** Posts with recognizable AI-generated patterns see ~47% less organic reach. Pure AI slop is penalized. The hybrid approach (AI base + human annotation/customization) works; pure AI output does not. See Hybrid Generation section below.

### Optimal Dimensions

| Format | Dimensions | Aspect Ratio | When to Use |
|--------|-----------|--------------|-------------|
| Portrait (best reach) | 1080 x 1350 | 4:5 | Mobile-first. Takes up more feed space. Best for single-image posts. |
| Square | 1080 x 1080 | 1:1 | Versatile. Works on desktop and mobile. Good for quote cards and data graphics. |
| Landscape | 1200 x 627 | 1.91:1 | Link previews and sponsored content. Less feed real estate on mobile. |

Default to **4:5 portrait (1080x1350)** for maximum feed presence on mobile (60% of LinkedIn traffic is mobile). Use 1:1 for quote cards. Never use landscape unless it's a link preview.

File format: PNG for text-heavy graphics (quote cards, data viz). JPEG for photos. Max 5MB.

### Visual Options Workflow

After writing the post copy, automatically generate three visual options for the post. Upload all to Drive and present the links so the owner can see all options and pick their favorite. Do not propose ideas first. Just generate.

**Default format mix:** Generate 3 visual options, and one of the three must be an infographic. Default: 1 carousel concept (5-8 slides as PDF) or one bold visual-metaphor single + 1 infographic + 1 additional single image. This gives the owner one save-worthy information design option plus two visual alternatives. If the post is a short personal story (under 400 words, no framework/data), still include a lightweight infographic/visual-summary option unless the owner explicitly requests photos/singles only.

**Mandatory infographic option:** Every LinkedIn visual set must include exactly one image labeled `infographic1`. This is not optional. The infographic should turn the post's core idea into a useful, save-worthy visual artifact: a simple framework, before/after comparison, flow, map, checklist, operating model, or data/story diagram. It must be generated/uploaded/presented alongside the other two options, not created later after the owner asks.

**Infographics must be generated from the post or source-article content itself.** Do not start from a fixed infographic layout or a generic AI diagram template. The required flow for `infographic1` is:

1. Ingest the actual post copy and any source article/report/thread it is based on.
2. Extract the core thesis, domain, human stakes, best visual mode, strongest editorial metaphor, dominant hierarchy, secondary elements, and what to avoid.
3. Use those extracted decisions to write the final image-generation prompt.
4. Render the infographic through `marketing/create/image/SKILL.md`.

This replaces the old NotebookLM-only rule. NotebookLM can still be used as fallback ideation if needed, but the default and preferred path is the **content-to-concept meta-prompt architecture** described above. The point is that the prompt should be able to ingest whatever the content of the article or post is and come up with the right graphic, rather than needing the operator to hand-specify the infographic details up front.

**Infographic quality bar:**
- Native LinkedIn portrait: 1080x1350, 4:5.
- Designed for saves and screenshots, not decoration.
- One clear title, one clear argument, and 3-5 supporting elements maximum.
- Text must be large, readable on mobile, and manually QA'd for spelling.
- No tiny paragraphs, dense tables, or wall-of-text diagrams.
- No em dashes anywhere in on-image text.
- The visual concept must clearly come from the source content. If the word `AI` were removed from the source, the image should still make conceptual sense for the actual topic.
- Do not default to circuit boards, robot heads, holograms, cyberpunk control rooms, generic floating dashboards, or weak line-art icon filler unless the content explicitly calls for them.
- Inspect the output for watermarks, OCR/text artifacts, misspellings, malformed labels, weird icon lines, and generic AI visual cliches. If any public-facing quality issue remains, regenerate or recreate the infographic before presenting it as an option.
- The working document must distinguish `infographic1` from normal `option1`. Do not call a non-infographic image "image 1" when the intended selection is the infographic.

**For multi-image posts:** When the post makes multiple distinct points, generate 3-4 complementary images designed to be posted together as a set (not pick-one). Label these clearly as "multi-image set" vs "pick-one options."

Pick from different categories for each option so there's real visual variety. **The subject matter must be creative, unexpected, and compelling.** Never default to generic "person at desk" or "man walking forward" concepts. Think metaphors, humor, cultural references, and visual storytelling.

#### Image Categories (Pick Different Ones Per Option)

**AI-Generated Categories:**

| Category | Description | Example Concepts | Best For |
|----------|-------------|-----------------|----------|
| Visual metaphor | An unexpected, surreal metaphor that makes the viewer pause and think. The concept should be clever enough to share. | Goldfish in a shark suit (fake it till you make it). Tightrope walker over a canyon of open browser tabs. House of cards made of org charts. Iceberg (flashy tip, boring ops underneath). | Systems thinking, frameworks, contrarian takes |
| Humor / meme energy | A concept with inherent humor or irony. Should make someone smirk and tag a colleague. Can reference trending meme formats. | CEO's "strategic vision" vs actual Slack messages. "This is fine" dog but surrounded by Jira tickets. Motivational poster that says "Meetings: because none of us is as dumb as all of us." | Hot takes, relatable pain points, industry humor |
| Bold data/stat hero | One massive number or striking before/after contrast. The number IS the image. | "47 meetings, 0 decisions" in giant type. "$0 marketing budget" with a rocket behind it. Before/after side-by-side with dramatic color shift. | Posts with metrics, ROI, before/after |
| Cultural / trending | References to current events, pop culture, trending memes, or recognizable cultural moments adapted to the post's message. | Movie poster parody for "The Reorg." Album cover but it's your product roadmap. Sports highlight reel but it's closing a deal. | Trend-jacking, reach expansion, shareability |
| Face + emotion | Close-up of a person with a strong emotional expression. The face tells the story before the caption. | The face of reading "per my last email." Joy of deleting a legacy system. The 1000-yard stare of a founder after board meeting. | Lessons learned, confessions, behind the scenes |
| Split/contrast | Two halves showing a dramatic transformation. Different color temperatures, moods, or states. | LinkedIn profile vs actual day job. What investors see vs what founders see. Sunday night dread vs Monday morning energy. | Transformation stories, comparison posts |
| Meme format remix | A recognized meme template adapted to the post's specific business insight. Must be current, not stale. | "How it started / How it's going" with real life photos. Distracted boyfriend but it's shiny new tool vs actual priorities. Galaxy brain format for escalating levels of delegation. | Hot takes, relatable pain, industry humor, virality |

**Real & Raw Categories (No AI Generation):**

| Category | Description | Example Concepts | Best For |
|----------|-------------|-----------------|----------|
| Annotated screenshot | Real screenshot of a dashboard, email, tweet, article, or tool with red circles, arrows, and handwritten-style annotations. "Let me break down what's happening here" energy. | Slack thread with key insight circled. Tweet with margin notes disagreeing. Calendar screenshot showing meeting chaos. Competitor's pricing page with annotations. | Data-driven posts, build-in-public, industry analysis |
| Whiteboard / napkin sketch | Hand-drawn framework, diagram, or mental model. Messy = authentic = high trust. The brain reads this as "real insight from a real person" not "marketing content." | Napkin sketch of a hiring framework. Hand-drawn 2x2 matrix of founder archetypes. Scribbled decision tree for "should I take this meeting?" | Frameworks, systems thinking, teaching posts |
| Behind-the-scenes photo | Real photo from workspace, daily life, or travel. Phone-quality is fine. Authenticity > production value. | Photo of actual desk at 2 AM during a crisis. Surfboard next to laptop. Dog under desk during a board call. Messy notebook with real planning notes. | Personal stories, founder journey, humor |
| Data storytelling | Original chart or visualization using YOUR actual data. Napkin-math style, not polished infographic. Raw but insightful. | Hand-drawn bar chart of hiring funnel conversion. Spreadsheet screenshot showing revenue milestone. Simple sketch of how time allocation changed over 5 years as CEO. | Posts with metrics, ROI, industry analysis |
| Infographic | A structured visual explanation of the post's central argument. Save-worthy and useful as a standalone artifact. | 3-step operating model. Before/after governance comparison. Agent permission flow. Risk map with one clear takeaway. | Arguments, frameworks, warnings, systems thinking, technical explainers |

**Category selection guidance:**
- For maximum engagement, prioritize: humor/meme > annotated screenshot > whiteboard > visual metaphor
- Funny posts get 65% more engagement than serious ones
- "Real & raw" categories build trust and fight AI fatigue
- Rotate categories across posts. Check recent posts in `Efforts/Work/Create/linkedin/` before selecting.

### Scroll-Stopping Image Principles

People decide within 0.4 seconds whether to engage or scroll past. The brain processes visuals 60,000x faster than text. Your image must win before your words even register.

1. **Faces with emotion outperform everything.** Human faces with clear expressions (surprise, relief, frustration) get 20% higher engagement. Eye contact with the camera creates direct connection.
2. **One idea per image.** The brain rejects cognitive overload. One emotion, one focal point, one message. No busy compositions.
3. **Vivid color and high contrast.** Bright foreground against dark/muted background. LinkedIn feeds are gray and blue. Your image needs to break that pattern. Use warm oranges, deep teals, vivid reds, or dramatic lighting to pop.
4. **No corporate aesthetic.** No stock photos, no clip art, no flat vector illustrations, no boring checklists. Think editorial photography, cinematic scenes, or striking graphic design.
5. **Drama and tension.** Images that suggest a story, create curiosity, or show contrast between two states. Before/after, struggle/triumph, chaos/order.
6. **Text overlay must be huge.** If the image has text, it must be 3-5 words maximum, enormous, and readable at thumbnail size on a phone. Not a paragraph on a background.
7. **Design for saves, not likes.** Framework visualizations, checklists, reference cards, and "screenshot this" content gets saved. Saves are weighted far higher than likes in 360Brew. Create images people will want to come back to.
8. **Design for comments.** Deliberately incomplete or provocative visuals drive discussion. A chart with a counterintuitive finding. A framework with a blank box labeled "What am I missing?" 50 thoughtful comments > 500 likes in the algorithm.
9. **Imperfection signals authenticity.** Hand-drawn elements, casual annotations, and rough edges outperform polished graphics. The brain reads messy as "real insight from a real person" and polished as "marketing content." Deliberately add human touches.
10. **Pattern interrupt the feed.** People scroll in a predictable rhythm. They stop when something breaks the pattern: unexpected context (an image that doesn't "belong" on LinkedIn), cognitive dissonance ("wait, what?"), or incomplete information (forces the click).

### Brand Routing (Mandatory)

When the post is about a specific product (YourCompany), use that product's brand style for image generation. When the post is personal brand only (founder journey, personal lessons), use the scroll-stopping categories and principles above without brand constraints.

**YourCompany content:** Use the YourCompany brand image formula from `Efforts/YourCompany/Marketing/yourco-brand.md`:
- Grayscale (B&W) photo cutouts of people/objects
- 1-2 flat geometric shapes (circles, triangles, squares) in YourCompany brand colors
- YourCompany brand colors: Primary Blue (#2F6FED), Green (#16A34A), Purple (#7C3AED), Orange (#EA580C)
- Minimal composition, generous white space, no text/labels/annotations
- **LinkedIn background rule:** Use the **light/pastel tints** of YourCompany brand colors as backgrounds (not the full-saturation versions). This creates a clean, premium look where the B&W cutouts and colored geometric shapes pop. Reference tints from yourco-brand.md:
  - Blue pastel: #EFF6FF / Blue light: #DBEAFE
  - Green pastel: #F0FDF4 / Green light: #DCFCE7
  - Purple pastel: #F5F3FF / Purple light: #EDE9FE
  - Yellow pastel: #FFFBEB / Yellow light: #FEF3C7
  - Orange pastel: #FFF7ED / Orange light: #FFEDD5
- Do not use photographic/environmental backgrounds. The pastel background + B&W cutout + geometric shapes formula creates the distinctive YourCompany look while being scroll-stopping.

**Retired product content:** When a product is sunset and removed from the lineup, update routing rules explicitly. Never create content branded for a retired product or use its design system. Topics formerly routed to a retired product route to personal brand, or to YourCompany when YourCompany is the subject.

**YourCompany topic routing:** The following topics are YourCompany-branded even when posted from the owner's personal profile: core product categories, target industry verticals, industry conference content, customer-count milestones, or any post that mentions YourCompany by name. Industry conferences where YourCompany has a booth or presence are YourCompany content. If the post is about YourCompany's core product domain or target customer workflows, it's YourCompany content.

**Personal brand content:** No brand constraints. Use the full spectrum of scroll-stopping categories (cinematic, face+emotion, metaphor, split/contrast, etc.) with vivid palettes. Personal brand is for: founder journey, leadership lessons, management philosophy, personal stories, second brain, AI employees, Claude Code, agentic computing, and industry commentary (when YourCompany is not the subject).

**Routing priority:** YourCompany topic routing > Personal brand.

### Generation Rules

1. **Image generation is mandatory for every LinkedIn post. Never present a post draft without images.** After writing the post copy, immediately generate all visual options in the same turn. Do not ask, propose, or wait for a separate request.
2. Each option should be a different category so the owner has real variety to choose from.
3. **Default format mix: 3 options including 1 infographic.** Use: `infographic1` + either 1 carousel and 1 single, or 2 singles. For short personal stories, use 2 singles + 1 lightweight infographic/visual summary instead. For multi-point posts, consider a multi-image set (3-4 images posted together), but still include an infographic option unless the owner explicitly asks for a different mix. Always label the format clearly.
4. Default to 4:5 portrait (1080x1350) for single images and carousel slides. **This is LinkedIn-specific. Do not reuse these images for other platforms.** When cross-posting to X/Twitter, generate separate 16:9 (1600x900) images. When cross-posting to Instagram, generate separate 1:1 (1080x1080) images. See `marketing/post/SKILL.md` for the full platform dimension table.
5. Apply brand routing (see above) to determine visual style. For YourCompany content, use the B&W cutout + geometric shapes formula with pastel brand color backgrounds. For YourCompany brand, you may add casual handwritten-style annotations on top of the brand formula to break the corporate feel while maintaining brand recognition.
6. **Upload or share images only with the owner's approval.** Use the approved destination and return the links. Otherwise, provide the local files. Post to an external channel or mention a recipient only with the owner's approval. If delivery fails, do not try another channel. Report the error and return any approved links in the conversation.
7. Present all files or approved links together with a short label (e.g. "infographic1: agent governance flow, option2: meme remix, option3: annotated screenshot") so the owner can review and pick. If the owner says "infographic 1," that means the asset labeled `infographic1`, not whichever file happens to appear first in the images list.
8. **Apply the screenshot test, not the share test.** Every image must pass: "Would someone screenshot this and save it to their camera roll?" If not, the concept isn't bookmark-worthy enough.

### Image Generation Implementation

Follow `marketing/create/image/SKILL.md` for the daisy chain model selection and crop-and-resize pattern. Key implementation details for LinkedIn images:

**API key:** `OPENAI_API_KEY` must be loaded from the key store, under the name `openai-api-key` (it is not in the environment by default). Load it at the start of the generation script.

**Model and size:** Use `gpt-image-2` (Priority 1 in daisy chain) with native `size="1088x1360"` for the infographic option. Do not crop-and-resize the infographic after generation.

**Parallel generation:** Generate all 3 images as parallel background tasks to minimize wait time. Each task should be a self-contained Python script that loads the API key, generates, and saves to `/tmp/`. One of these tasks must be the `infographic1` task. The `infographic1` task itself is two-stage inside the same task: concept derivation from the content, then final prompt generation, then render.

**Local storage guard:** Do not save LinkedIn generated images under `Efforts/Work/Create/linkedin/images` or any other vault working folder. Use `/tmp/` for temporary renders. If a retained local vault copy is needed, save it under `x_System/Attachments/content/linkedin/{YYYY-MM-DD-slug}/`. Working documents must reference Drive links and may reference attachment paths, never local `Efforts/Work/**/images` paths.

**Drive upload:** After all 3 images render, upload in a single batch to `Efforts/Work/Images/` on Drive (personal account, `x_System/Scripts/gws-acct personal`). Set "anyone with link can view" sharing. Return all 3 Drive links. Preserve the labels in filenames and frontmatter, especially `infographic1`, so the selected asset cannot be confused during posting.

**Review channel:** Post all 3 Drive links to the owner's channel via the Discord API skill (`x_System/Skills/utilities/api/discord-api/SKILL.md`) with a short description so the owner can preview on mobile. Always include `<@000000000000000000>` (@owner) mention. This is the ONLY channel approved for automatic image posting. If review channel fails, do NOT search for or post to any other channel. Share Drive links in the conversation instead and report the error.

**Mandatory Discord readability (every channel, every post-related message):** The post copy must be pasted INLINE in the Discord message, not only linked (send_message.py splits past 2000 chars automatically). Obsidian URIs do not open on Discord mobile, so the working-doc Obsidian link by itself is not sufficient. Always include:
1. The full post copy inline in the Discord message body. No manual splitting: send_message.py handles the 2000-char limit in code.
2. The 3 Drive image links labelled `infographic1` / `option2` / `option3`.
3. The 3 image files attached to the Discord message so they preview on mobile.
4. The Obsidian URI to the working doc for terminal/desktop review.
5. A 1-2 sentence summary of stats (char count, word count, hook type, pillar).

This rule applies to every channel the assistant is communicating with the owner through, not only review. If the same draft is referenced in a different Discord channel (e.g. #content), it must be re-posted inline in that channel, with all the same elements. Never leave the owner holding a path or URI they cannot open from where they are reading. See `x_System/Skills/comms/SKILL.md` "Resource Referencing Policy" for the universal rule.

**Fallback:** If `gpt-image-2` fails (rate limit, safety filter), fall down the daisy chain per the image skill: `gpt-image-1.5` > `chatgpt-image-latest` > `gpt-image-1-mini` > `gemini-3-pro-image-preview` > `gemini-3.1-flash-image-preview` > `ideogram-3-0`.

```python
# Minimal generation pattern for LinkedIn images
import os, base64
from openai import OpenAI
from PIL import Image
from io import BytesIO

VAULT = "__HARNESS_HOME__"
os.environ["OPENAI_API_KEY"] = __import__("subprocess").run([f"{VAULT}/x_System/Scripts/get-secret.sh", "openai-api-key"], capture_output=True, text=True, check=True).stdout.strip()
client = OpenAI()

def crop_and_resize(raw_bytes, target_w, target_h, output_path):
    img = Image.open(BytesIO(raw_bytes))
    src_w, src_h = img.size
    target_ratio = target_w / target_h
    src_ratio = src_w / src_h
    if src_ratio > target_ratio:
        new_w = int(src_h * target_ratio)
        left = (src_w - new_w) // 2
        img = img.crop((left, 0, left + new_w, src_h))
    elif src_ratio < target_ratio:
        new_h = int(src_w / target_ratio)
        top = (src_h - new_h) // 2
        img = img.crop((0, top, src_w, top + new_h))
    img = img.resize((target_w, target_h), Image.LANCZOS)
    img.save(output_path, "PNG")

# Generation ALWAYS goes through the canonical image generator, never a direct API call.
# python3 x_System/Skills/marketing/create/image/scripts/image_provider.py \
#   --prompt "[4:5 aspect ratio. Your detailed concept here. No text overlays.]" \
#   --size 1024x1536 --quality high --output /tmp/linkedin_raw.png
#
# In-process equivalent:
import sys
sys.path.insert(0, "__HARNESS_HOME__/x_System/Skills/marketing/create/image/scripts")
from image_provider import generate_bytes

raw = generate_bytes(
    "[4:5 aspect ratio. Your detailed concept here. No text overlays.]",
    size="1024x1536",
    quality="high",
)
crop_and_resize(raw, 1080, 1350, "/tmp/linkedin_image.png")
```

### Human-Made Feel Without Post-Processing

Generated LinkedIn images should feel specific and human, but the image itself must be achieved through prompt design or a real source asset. Do not use Pillow, ImageMagick, SVG overlays, background cleanup, logo masking, or any other post-generation editing to make an image pass. If the result needs annotations, rough texture, handwritten marks, or a less polished feel, regenerate with those details in the prompt. If the result is wrong, regenerate. Do not edit pixels.

### Carousel Design Rules

Carousels are the highest-performing format on LinkedIn (6.60% engagement, 596% above baseline). When generating a carousel option:

**The visual bar: expensive and intricate.** Every slide must look like it was designed by a creative agency, not generated by a chatbot. Think editorial magazine layouts, rich textures, cinematic lighting, layered compositions with depth. "Text on a flat dark background" is a failure state. If a slide looks like a Google Slides draft, the prompt needs more visual detail.

**100% prompt-only.** Never post-process, composite text, add overlays, or edit generated images with code (Pillow, ImageMagick, etc.). The only allowed post-processing is crop-and-resize for aspect ratio. If an image has issues, regenerate it with a better prompt. Never edit it.

**Prompt engineering for visual richness:** Every carousel slide prompt must describe:
- **Background treatment:** Not "dark background." Instead: textured concrete with dramatic side-lighting, deep ocean gradient with caustic light patterns, dark brushed metal with subtle reflections, moody atmospheric fog with volumetric light rays, abstract topographic contour lines, rich fabric or paper textures.
- **Typography style:** Not "bold white text." Instead: 3D extruded text with subtle shadows, embossed metallic lettering, text with a soft glow or backlight, editorial serif typography with tracked spacing, text integrated into the scene (carved, projected, floating with depth).
- **Compositional depth:** Foreground elements, mid-ground content, background atmosphere. Parallax layering. Objects or shapes at different focal depths. Bokeh, lens flare, or depth-of-field effects.
- **Color and light:** Specific color temperatures, accent lighting, rim light on text, complementary color contrasts, gradients that feel cinematic not flat.
- **Texture and materiality:** Every surface should have a material quality: glass, metal, paper, fabric, stone, liquid. Flat solid colors are banned.

**Structure:**
- **5-8 slides** (sweet spot). Fewer feels thin, more loses attention.
- **Slide 1 = hook.** Bold claim, question, or promise. This is the thumbnail in the feed. It must earn the swipe. Include a striking visual scene, not just text.
- **Slide 2 = pattern interrupt.** The biggest drop-off is between slide 1 and 2. Change the visual mood entirely: different color temperature, different texture, different compositional approach. Re-engage the brain before it decides to scroll.
- **Middle slides = one idea per slide.** Large text (28px+) integrated into a visually rich scene. Each slide should feel like a standalone poster.
- **Last slide = CTA.** Follow, comment, save, or "share with someone who needs this." Use a stylized avatar, geometric silhouette, or abstract representation for personal connection. Never a placeholder photo area.

**Visual continuity tricks:**
- Design elements that bleed off one slide edge and continue on the next (a line, shape, or sentence cut in half). This creates an irresistible visual incentive to swipe.
- Consistent color palette and typography across all slides (instant brand recognition).
- Progress indicators (subtle slide numbers or progress dots) give a sense of investment.
- A recurring visual motif (a shape, a texture, a lighting angle) that ties the deck together while each slide feels unique.

**Dimensions:** 1080x1350 (4:5 portrait) per slide. Export as PDF for upload via "Add a document."

**Carousel QA (Mandatory, run after generating, before uploading):**

After generating all carousel slides, visually inspect every slide using the Read tool before combining into PDF. Check each slide against these rules:

1. **Text cutoff check.** Every piece of text on every slide must be fully visible with clear margin on all four edges. Pay special attention to bottom text (handles, attributions, "swipe" prompts) which AI models consistently place too low. If any text is clipped or touching an edge, regenerate that slide with explicit margin instructions (minimum 150px from any edge for bottom/top text).
2. **Placeholder check.** No empty boxes, dotted outlines, "Photo" labels, "insert here" zones, or any element requiring manual editing. Every slide must be 100% complete.
3. **Factual accuracy check.** Verify all dates, years, numbers, names, and quotes match the post copy exactly. AI models frequently hallucinate years (e.g. 2025 instead of 2026).
4. **Title/header clipping check.** Titles at the top of slides are often clipped by the model. Verify the full title text is visible with proper top margin.
5. **Readability check.** All text must be large enough to read on a phone at thumbnail size. No text smaller than 28px equivalent.

If any slide fails, regenerate only that slide and rebuild the PDF. Do not ship a carousel with known QA failures.

**Carousel + text post:** Always pair the carousel with a short text post (3-5 lines) that hooks the reader and tells them what they'll get from swiping through. The text post should NOT duplicate the carousel content.

### Subject Matter Rules

The #1 failure mode is generic, literal subject matter. "Tired person at desk" and "man walking confidently" are stock photo concepts. Every image must pass the **screenshot test**: **Would someone screenshot this and save it to their camera roll?** If not, the concept isn't compelling enough.

**How to generate compelling concepts:**
1. Start with the post's core tension or insight (e.g., "the boring work is where the leverage is")
2. Brainstorm 5+ metaphors, cultural references, or absurd juxtapositions that capture it
3. Pick the 3 most unexpected, bookmark-worthy ones
4. Think about: meme formats, movie references, trending cultural moments, absurd visual humor, clever visual puns, surreal juxtapositions, recognizable pop culture adapted to business
5. For at least one option, consider a "real & raw" approach: what would this look like as a whiteboard sketch, annotated screenshot, or behind-the-scenes photo?

**Inspiration styles to try:**
- **The "ugly genius" whiteboard**: A messy whiteboard/napkin where the framework is brilliant. Looks snapped mid-thought.
- **The annotated receipt**: Screenshot of a real thing (email, tweet, calendar, metric) with casual markup explaining the insight.
- **The visual punchline**: Post builds a serious argument, image is the unexpected funny payoff. Humor-first.
- **The data napkin**: Hand-drawn graph/chart on what looks like a napkin or notebook page. Raw but insightful.
- **The "zoom out" reveal**: Carousel where each slide zooms out to reveal more context, building to a surprising bigger picture.
- **The comparison collage**: 3-4 real examples side by side with minimal annotation. "Spot the difference" energy.
- **The reaction face**: Real human expression that captures the post's emotional core. Not stock, not AI-generated.
- **The absurd juxtaposition**: Two things that shouldn't be together but make a perfect point. Surfboard in a boardroom. Dog wearing a "CEO" badge. Toddler's finger painting next to a product roadmap.
- **The honest photo**: A real, unpolished moment from the owner's actual life that tells the story better than any generated image could. The 2 AM laptop glow. The post-surf parking lot. The empty office on a Sunday.

**Kill list (never generate these):**
- Generic person at desk looking tired/happy/confident
- Man in suit walking forward
- Woman holding tablet smiling
- Abstract swooshes or lines
- Handshake stock photo energy
- Any concept that could illustrate ANY LinkedIn post (it must be specific to THIS post)
- AI-generated photorealistic people (uncanny valley, trust erosion)
- "Pointing at nothing" stock photo poses
- Overly polished corporate graphics that scream "marketing department"
- Generic motivational quote cards with face + gradient background

### Prompt Crafting Rules

When writing prompts for the image generation skill, follow these rules for LinkedIn images specifically:

- **Lead with the concept, not the scene.** First decide WHAT the metaphor or visual idea is, then describe how to render it. "A humanoid robot in a janitor uniform proudly mopping a server room" not "an image about AI automation."
- **For infographic1, lead with the content before the concept.** The prompt must first ingest the article/post content, derive the right editorial concept, and only then describe the visual. Do not hand-author a rigid infographic layout before the content-to-concept step happens.
- **For YourCompany brand content:** Always specify flat solid color or gradient background using YourCompany brand colors. Always specify B&W photo cutout style for subjects. Always include 1-2 flat geometric shapes in brand colors.
- **Specify camera angle.** "Close-up," "wide establishing shot," "overhead," "looking up at." This creates visual variety.
- **No text in images unless specifically requested.** Always include "No text, no words, no labels, no annotations" in the prompt.
- **Exception for infographic option:** Infographics require text. For `infographic1`, use only concise, large, QA-friendly text. Keep the title and labels simple enough to verify manually.
- **Avoid: environmental/photographic backgrounds for YourCompany content, centered text layouts, bullet point lists, clip art, corporate stock photo aesthetic, generic "professional" scenes, and generic AI/circuit-board design unless explicitly justified by the content.**

### Image QA

Before delivering the image:
- [ ] Text is spelled correctly and readable at mobile size
- [ ] No em dashes (---) in any on-image text. Zero exceptions.
- [ ] Dimensions match the target format (4:5 or 1:1)
- [ ] The 3 LinkedIn visual options include exactly one clearly labeled `infographic1`
- [ ] `infographic1` is a real save-worthy infographic/visual explanation, not a normal illustration renamed as an infographic
- [ ] `infographic1` has been checked for watermarks, malformed text, spelling errors, and tiny unreadable labels
- [ ] `infographic1` concept clearly comes from the source content, not from a recycled AI infographic template
- [ ] `infographic1` avoids generic circuit-board / robot / hologram / control-room imagery unless the content truly calls for it
- [ ] Any screenshot, mockup, or device-based image keeps UI only on real visible screen surfaces, never on lids, bezels, keyboards, backs, or other impossible placements
- [ ] Image uploaded to Drive and link returned (enforced by image skill)
- [ ] Drive link posted to Discord #review (with @owner) (enforced by image skill)

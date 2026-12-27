# Motion Reference Style Guide (launch-video grammar)

Source library: `x_System/Attachments/motion-reference-launch-frames/` (1,635 real frames
from viral product launch videos: Claude, Cloudflare, Firecrawl, Figma, Shopify, OpenAI,
Superhuman, Lovable, Conduit and 40+ more). Reference and inspiration ONLY per the
library README licence: take the GRAMMAR, never the pixels. Never composite, trace or
ship a frame.

This guide is CONSUMED by video generation: every new yourco-daily composition and every
script/shot plan must pick its shot language against these techniques. It complements
`marketing/create/video/reference/format-slate.md` (which formats exist); this file says
HOW each frame should look and move. YourCompany brand rules still bind: YourCompany Clean Kinetic tokens
(`src/themes/yourco.ts`), logo bookends, 2 colors + 1-2 shapes per video, B&W photoreal
cutouts for people.

## The nine techniques (each cites its evidence frame)

1. QUIET STATEMENT ON DARK. One short sentence, small (48-64px), centered in a huge
   dark field. Confidence through restraint. Ref: `02-text-treatment/keep-thinking-serif-on-dark-teal.jpg`.
   YourCompany mapping: ink `#1F2937` ground, white Manrope or Inter, nothing else in frame.

2. ONE WORD FILLS THE FRAME. A single word at 300-500px, near edge-to-edge, hard cut
   in and out. Words become the imagery. Ref: `02-text-treatment/directly-one-word-full-frame.jpg`.
   YourCompany mapping: white ground + ink type, or inverted. One word per cut, series of cuts.

3. FULL-BLEED BRAND-COLOR FIELD + LINE-WORK SHAPE. Saturated single-color ground with
   thin white geometric line-work (concentric circles/ellipses) behind a white headline.
   Ref: `04-product-ui-reveal/choose-agent-full-bleed-blue-field.jpg`. YourCompany mapping:
   YourCompany blue `#2F6FED` field, 1px white ellipses at 25-40% opacity, white Manrope headline.

4. UI VIGNETTE IN THE DARK. Product UI shown small, glowing, on a near-black ground,
   one element at a time (a URL bar, one card, one button), never a full busy screen.
   Refs: `04-product-ui-reveal/app-url-typing-atelier-caret.jpg`, `new-alert-tracker-chip-detail.jpg`,
   sheets 05/20 (Atelier, aistudio). YourCompany mapping: one approval card or one field on
   ink, soft blue glow, cursor or caret doing exactly one thing.

5. GIANT DATA MOMENT. One number owns the frame at 300px+, claim as a one-line caption,
   on a saturated gradient ground. Ref: `05-data-number-moment/powering-20-percent-of-the-internet-orange-gradient.jpg`.
   YourCompany mapping: blue gradient ground, white number, one-line Inter caption.

6. CAPTION STRIP, NOT HERO HEADLINE. When UI or footage leads, copy drops to a small
   lower-third strip (mono or small Inter), never a competing 100px headline.
   Ref: sheets 01/05 (Compliance Agent chips, "Running your recap" chips).

7. HARD CUTS ON THE BEAT. The reference videos cut, they do not crossfade. Fades are
   reserved for the bookends. Ban the default 8-frame `fade()` chain inside the body.

8. LOGO RESOLVE END CARD. The video ends on the mark alone, centered, on a clean
   ground, arriving with one simple resolve. Refs: `06-end-card/firecrawl-logo-resolve-on-white.jpg`,
   `claude-wordmark-on-cream.jpg`, `cloudflare-logo-orange-full-bleed.jpg`. YourCompany mapping:
   the existing Scale Snap closer already is this; keep it, never add clutter around it.

9. NEGATIVE SPACE IS THE LAYOUT. Every reference frame holds ONE idea. If a frame
   needs a second card, chip or headline, it is two frames.

## Rules of use

- Pick 3-5 techniques per video, sequenced; never all nine.
- A composition may not reuse the exact technique sequence of the previous shipped video.
- Cite the reference frame(s) used in the composition's header comment.
- Browse `_contact-sheets/sheet_NN.jpg` + manifest before designing any new comp.

Proof of concept: `src/sandbox/YourCoApprovalsStatement/` (techniques 1,2,3,4,5,7,8).

## Script quality bar (P0, the copy equivalent of the visuals above)

Review feedback noted stronger visuals paired with weak copy. The failed script reused a prior
approved opening verbatim, then went label-generic ("Approvals", "follow-up messages
sent"). The bar for every yourco-daily script:

1. Hook in the first 2 seconds of copy: a specific moment, not a category truth.
   "Deal closed Tuesday. Legal signed Wednesday." beats "Every process waits."
2. Concrete operator pain: name the day, the amount, the object. Never abstract
   ("efficiency", "visibility", "streamline").
3. One idea per beat. If a line carries two ideas, it is two beats or one is cut.
4. No feature lists and no feature-name-as-copy. A frame that just says the feature
   name ("Approvals") is a placeholder, not a script.
5. Register is EXPLAINER PROSE, conversational educator style (after reviews flagged overly
   fragmented, haiku-like copy): complete conversational sentences that teach a smart
   friend how the thing works, step by step. Hook as a question or relatable pain,
   then walk the mechanism, then why it matters. Never fragmentary display-copy haiku
   ("Buried." / "Again." / "Route the yes."). A lone word on screen is a VISUAL choice
   and must sit inside a narrative that reads as explanation; the script itself is
   prose. Still mechanism not feeling ("that one tap starts the next task
   automatically"), no robotic transitions, no marketing fluff.
6. Never reuse a shipped script's lines. Openings and CTAs included. The novelty
   gate applies to words, not just visuals.
7. REAL USE CASES ONLY (P0, after reviews flagged invented scenarios as
   unrealistic). Every script's scenario must come from `reference/REAL-USE-CASES.md`, the
   verified library sourced from internal docs and published case studies. Invented
   scenarios, made-up companies, and imagined situations are banned. Cite the library
   entry number in the composition's header comment.
8. NO SPARSE SCENES (P0, after reviews flagged sparse layouts:
   isolated controls lack context; scenes need detailed, polished environments
   rather than bare boxes). No beat may be a single small element floating on
   an empty ground. Every scene carries a full environment: layered depth
   (background context, midground subject, foreground detail), supporting
   context elements (app chrome, sidebars, activity feeds, form fields, avatars,
   charts, ambient shapes), and ambient motion (drift, pulse, staggered
   entrances). Technique 9 (negative space) means ONE IDEA per frame, never one
   tiny object; the idea itself must be rendered with rich detail. A UI beat
   shows the product inside real app chrome (browser bar, sidebar task list,
   assignees, activity), never a lone floating card.
9. SANITIZATION IS MANDATORY. Never put real customer names (unless the entry is
   PUBLIC and naming is deliberate), real conversation or transcript text, real
   workflow content, real people, real deals, or internal-only numbers into a video.
   Generalize to industry plus scenario; UI mock data is invented illustrative
   values; metrics quoted only from PUBLIC entries. Full rules at the top of
   REAL-USE-CASES.md.

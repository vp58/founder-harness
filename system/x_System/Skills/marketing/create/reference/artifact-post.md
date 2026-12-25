# Content Type: Artifact Post (`format:artifact-post`)

Standing instruction: include this format whenever generating content ideas and post variations.

An artifact post is one real thing from the owner's work, shown as one vertical image, plus two lines that open a loop before LinkedIn's "see more" fold. It is a standing content type: every idea batch and every variation set offers it whenever a real, cleared artifact exists.

Researched winner (per the LinkedIn P0 "build from researched winners"): Tom Alder, post, self-reported about 130K LinkedIn followers, 11.86M impressions over 365 days, top 15 posts at 256K to 763K impressions each. Breakdown: `Atlas/Sources/Tom Alder - LinkedIn Artifact Image and Open Loop Hook Format.md`.

## What is at stake

An artifact image is a picture of a real company record. Once posted it is public, screenshotted and indexed, and cannot be pulled back. So the type has two hard parts: the artifact must be real (the whole format's value is that it is not designed), and it must be cleared for sharing before anyone sees it as a draft.

## The shape (every element traces to the winner)

| Element | Rule | From the winner |
|---|---|---|
| Image | One vertical image (1080x1350, 4:5) of a real artifact: a rule written after an incident, a checklist, an approval card, a results sheet, a chart export, a page of notes, a whiteboard photo. | Their Apple memo, Porsche results sheet, charts |
| Line 1 | Opens a loop. A story opener ("Last Tuesday. Our checklist caught a mistake right before launch.") or a promise ("The most underrated rule in my company:"). | "1980. A memo lands on every desk at Apple." |
| Line 2 | Raises the stakes, then the fold. | "The company was dying." |
| Body | Pays off the loop in first person, short lines, one lesson, ends on a line that lands. Text rules from the LinkedIn skill apply (body only, no title line, under 2,950 characters). | Their story bodies |
| Reuse | A proven artifact can come back later with a new hook. | Their Apple adaptor story ranks 1st, 2nd and 8th |

The owner's edge: their own artifacts, told in first person. Never a borrowed, stock or invented artifact.

## Real, not designed (hard)

- Allowed: a plain screenshot, a photo, or a direct export of the thing as it exists. Cropping to the relevant region is allowed.
- Banned: AI-generated images, redrawn or retyped versions, mockups, designed cards, added arrows or highlights, blurring or pixelating to hide data. If part of an artifact must be hidden, pick a different artifact or a different crop that does not contain it.

## Where artifacts come from: the Artifact Bank

`Efforts/Personal/Brand/Artifact Bank.md` is the running list. One line per artifact: id, what it is, where the real thing lives, the story behind it, pillar, sharing status, image path once captured.

Sources the idea engines scan for new bank entries (same sweep as `personal/content-idea-generation` Step 2):
- Rules written after an incident (the rule text plus the dated incident behind it).
- YourCompany checklists and workflow templates that are already public, or contain no customer data.
- Approval cards, agent receipts, job logs and dashboards, cropped to the non-sensitive part.
- The owner's sketches, whiteboards and notebook pages (Inbox captures, voice-note photos).
- Public results they already shared (a published chart, a live page).

## Sharing check (before any artifact image is shown or drafted)

Run `python3 x_System/Skills/content/scripts/artifact_share_check.py <image> --story "<one line>"`. It reads the image text with OCR, runs a hard pattern screen, then two independent model judges on the text and the story. It fails closed: any fail or any judge that cannot answer means the artifact is held.

Fails on:
- Customer, prospect, investor, vendor or third-party names, emails, phone numbers, logos or data.
- Secrets: keys, tokens, passwords, Keychain names, internal URLs, account ids.
- Vault links or paths, private GitHub links, Obsidian links, pages.example.
- Internal numbers that are not public: revenue, ARR, margins, burn, customer counts, headcount, pricing, deal values.
- Anything private or personal about another person.

The owner is the second check: they see the exact image and text before anything goes out.

## How the idea and variation engines use it

- `personal/content-idea-generation`: each daily batch includes at least one artifact-post idea when the bank holds a cleared artifact, or proposes a new bank entry from the run's internal sources. Artifact ideas use `format:artifact-post` and `type:image`, `channel:linkedin`, plus `artifact:<bank id>`.
- `marketing/create/x-article` idea method and `personal/daily-content-driver`: every idea written as X Article plus LinkedIn version also gets an artifact-post variation when a cleared artifact fits the idea.
- `content` pipeline: `format:artifact-post` routes to `marketing/create/linkedin/SKILL.md` (template A) with this file as the type spec.

## Output of one artifact-post variation

1. Bank id and what the artifact is.
2. The image (path in `x_System/Attachments/artifact-posts/<date>-<slug>/`, never git), with dimensions verified.
3. The sharing check result.
4. Line 1, line 2, and the full body.
5. The winner citation (Tom Alder link and proof above) and which element borrows what.

## What this type does not decide

Producing artifact-post ideas, variations and unsent drafts is allowed. Publishing one is not decided here. LinkedIn is text-only by default unless the owner lifts that rule for a specific post or approves a trial. Nothing is published or scheduled without their approval of the exact text and image, and feed publishing goes only through the Blotato relay. No agent drives LinkedIn through a browser.

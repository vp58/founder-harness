# YourProduct Easter Egg Check

Canonical statement of the Easter egg rule for all YourProduct content. Every content-creation, QA, and feedback pipeline points here.

Core principle:

> Every piece of YourProduct content goes through an Easter egg check during creation, QA, and feedback to confirm that one or more Easter eggs are included.
>
> High-quality videos should include an Easter egg in every main scene, faster productions should include at least one, and the same standard applies to written content and websites.

## The rule

Easter eggs are mandatory in YourProduct content. Three moments trigger the check, not one:

1. Creating content. Plan the Easter eggs up front, alongside the script or layout, not as a bolt-on at the end.
2. Running QA. "Did we create an Easter egg here, or multiple?" is a QA line item. Zero Easter eggs is a QA failure, not a nice-to-have miss.
3. Giving feedback on content. Every feedback pass names the Easter eggs found and calls out scenes that have none.

## Tiering

| Content | Target |
|---|---|
| High-quality video (hero, launch, YouTube, customer story) | Ideally one Easter egg per main scene |
| Fast production (short, clip, quick social cut, turnaround edit) | At least one Easter egg |
| Written content (blog, post, article, docs, email) | At least one, worked into the copy |
| Websites and pages (product.example, demos, use case pages) | At least one per page, ideally in a place a reader has to look for |

## What counts as a YourProduct Easter egg

The bar: something a careful viewer notices on a second pass and enjoys. It never blocks or confuses the primary message, and it never breaks brand rules.

- A mascot silhouette or YourProduct shape hidden in a background, skyline, cloud, coffee foam, or wall art.
- A paw print in a UI mockup: a favicon, an avatar, a cursor, a loading spinner, a chart marker.
- Recurring named characters or in-jokes carried across pieces, so regulars spot the continuity.
- A named detail in written copy: a fake-but-consistent teammate name, a repeat number, a callback line from an earlier piece.
- A hidden element on a page: a hover state, a console message, alt text, a footer line, a 404 gag.

Rules of thumb: subtle over loud, recurring over one-off, discoverable over hidden-forever. Never fake a customer, a metric, a logo, or a claim to land an Easter egg.

## Exception: transparent-background assets carry no stamps

Rule: do not add standalone Easter egg stamps to transparent-background assets.

Transparent-background images (cutouts, stickers, mascot assets made for placement on a page, anything exported with alpha) never carry Easter egg stamps: no small paw print, no mascot silhouette, no free-floating mark in a corner. Once the asset sits on a page those marks read as stray dirt, not a hidden joke. For example, a transparent mascot cutout shipped with corner stamps that looked like stray artifacts on the page and had to be cleaned up.

- An Easter egg may still live inside the scene itself when it is part of the drawing, never as a detached stamp.
- The page that hosts the asset still owes its own Easter egg; put it in the page (alt text, a hover state, a footer line, a console message), not on the cutout.
- Opaque, full-bleed images (heroes, thumbnails, social cards, video frames) keep the normal rule.
- Gate: `python3 x_System/Skills/marketing/create/image/scripts/check_transparent_stamps.py <file>` must pass on every transparent export (PNG and WebP) before it ships.

## In review

When reporting on any YourProduct content, state the Easter egg count and where they are. If a piece shipped with none, say so explicitly and propose where one goes.

## Integration

The egg is part of the picture: a paw print or mascot silhouette formed by a flower, cloud, shadow, tattoo, fabric pattern, coffee stain, sign or similar scene element. Never a floating standalone mark, never a stamp on a plain background. Plan the scene so there is somewhere to hide it. QA counts anatomical paws only; `character_qa.py` excludes paw-print egg motifs from the paw count, so never strip an egg to pass the paw check.

# Brand-Guide Spec (the look-conditioning input)

> Defines the `brand-guide` input named in `engine-contract.md`. Every branded render is conditioned on a brand-guide so output stays on-brand and engines stay swappable (the guide is engine-shaped data, not engine code).
> Status: shared brand input specification. Use this alongside the selected brand's current brand and video guidance.

## What it is

The brand-guide is the aesthetic source of truth for a video: colors, type, motion language, logo usage, composition rules, do/don't. It is a video-tuned design system, per-brand (e.g. YourCompany or YourProduct).

## Per-engine form (same intent, engine-native carrier)

- HyperFrames (HTML/CSS/GSAP): a `frame.md` brand-guide (the video-tuned version of `design.md`, e.g. produced at hyperframes.dev/design). Describes palette, type scale, motion easing/timing, component library references.
- Remotion: the theme constants module (e.g. YourCompany Clean Kinetic `src/themes/yourco.ts`, `YOURCO_GEN`) plus the brand system doc (e.g. `Efforts/YourCompany/Marketing/Brand/YourCompany Brand System - yourco-brand.md`). Carries the same palette/type/motion intent in code + doc form.

## Required contents (engine-agnostic)

- Palette: brand hexes (primary, text, accent), background rule (e.g. pure-white hard rule for white-to-white scene blending where the engine inherits the bg).
- Type: heading + body families and weights (e.g. Manrope Bold headlines, Ink text).
- Motion language: easing, timing, allowed/banned motion (e.g. continuous eased motion on Bezier paths, no spring-teleports; bold kinetic metaphors over static desk poses).
- Logo usage: real brand marks only, never placeholder letters/monograms/reserved-corner boxes. Logo source-of-truth waterfall (installed app icon first, never approximate).
- Composition / safe zones: where text and important content may sit, what stays clear.
- Do / don't: brand-integrity constraints (e.g. punctuation rules for on-screen and VO copy, or product names excluded by the selected brand guide).
- End card / closing screen: never place a typed or static text line spelling out a domain (e.g. "company.example") next to a logo lockup that already shows that domain visually. The logo alone is the URL callout. A closing screen carries logo, one short value line or CTA badge, and the CTA pill only; a redundant typed domain line is a fatal end-card defect, same severity class as a vision-gate layout finding. Checked by `_contracts/scripts/onscreen_url_qa.py` (extend its check to flag a `label(...)` call whose text is the bare site domain when a logo element is also present in the same end-card scene).

## How engines consume it

The engine reads the brand-guide as the conditioning input alongside the brief and assets. It does NOT hardcode brand values; changing the brand-guide changes the look without touching engine logic. This is what keeps engines swappable: the same brief + brand-guide can be re-rendered by a different engine and stay on-brand.

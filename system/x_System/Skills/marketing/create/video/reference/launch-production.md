# Launch and explainer production

Shared guidance for explicit product launch, hype, feature demo and explainer requests. Read the canonical `script-writing-system.md`, `format-slate.md`, and `../../../channels/youtube/automation/yourco-daily/reference/MOTION-REFERENCE.md` first. Product truth and current brand instructions take precedence over third-party templates. Keep scheduled publishing unchanged and reject unverified conversion claims.

## Run in order

1. Establish one audience, feature argument and visible result from current product sources. Choose the visual format before writing. For YourCompany, ground the scenario in REAL-USE-CASES.md plus current official help. Separate illustrative UI values from claims. Do not imply an existing feature is newly launched.
2. Record brief, target length, aspect ratios, CTA, brand references, sources and data sanitization. Use an existing clear request as authorization for routine choices. A hype teaser can be 20-35 seconds; a narrated explanation can be longer if the mechanism needs it. These are starting points, not conversion facts.
3. Choose a workflow profile from pipeline-registry.md. Remotion and HyperFrames are engines; Every, shotcraft, AKCodez and product-launch-motion are creative workflows. Do not count renamed exports or different colors as different pipelines.
4. Write a concrete script and storyboard. No default PAS template. Show the product or concrete mechanism early; for short launch cuts aim within three seconds. Carry one action to its visible result and end with one CTA. Make the story understandable muted. For AI features use input, visible action, usable output only when the feature actually uses AI.
5. Capture real UI and brand assets. Source screenshots/GIFs may be supplied by official product documentation; record their date and provenance. Never invent labels and represent them as live UI. Follow shotcraft's exact shot implementation when a recipe is selected; preserve YourCompany palette/type rather than importing another brand's skin.
6. Follow the chosen upstream production stages. Narration-led films derive key cues from actual word timestamps; music-led films derive editorial cuts from the beat. Let the message decide the clock. YourCompany narrated series uses approved voice and music. Silent-first teaser profiles may use designed music/SFX without narration; label audio mode explicitly.
7. Render a separate composition/source per requested workflow. Assets and the feature brief can be shared, shot order and implementation must be distinct. Native aspect-ratio layouts are preferred over cropping; produce only the pack requested, not a mandatory large campaign.
8. Validate source, render previews, review frames per scene and boundaries, then inspect the encoded final. Check accurate behavior, correct UI, readable text, intentional editorial cuts, no accidental layout flicker, no voice overlap, audible non-clipping audio, dimensions, duration, playable file and deterministic output. Follow each workflow's independent review requirements. Mark evidence PASS, FAIL, BLOCKED or not applicable with a reason.
9. Save versioned source and media, record provenance/QA, deliver here. Follow the existing authorized archival path. Do not send notifications, publish to social or submit to upstream showcases unless the user explicitly authorized that destination.

## Brand and timing conflict resolution

- For YourCompany the YourCompany theme overrides legacy side-project dark/cyan defaults.
- Logo bookends can be integrated over an active opening scene so they do not delay the feature. Keep the exact logo unmodified.
- Intentional scene cuts in a launch edit are allowed. Accidental geometry jumps, clipping or flicker within a shot are defects.
- Narrated product-series voice is required. A no-VO launch profile is a separate, explicitly recorded mode, not a silent fallback for a failed voice API.
- Platform lengths and vendor conversion claims must be freshly sourced when they matter. Do not encode the pasted post's universal duration/conversion claims as facts.
- Hosted Motion.so and the local HyperFrames motion-agent are distinct systems. Never use a local substitute to close a hosted Motion task.

## Sources and installation

See pipeline-registry.md for upstream pins and local entrypoints. Official Remotion and HyperFrames domain skills are installed locally from their upstream repositories (see the pipeline registry). No upstream binary assets are committed into the vault.

## Implementation notes

- New portable profiles keep version, last_updated, lane, engine and look under the standard skill `metadata` mapping; this passes the Codex skill validator. Existing production metadata remains compatible with its current vault readers.
- Credential presence in the keychain is insufficient. Verify authenticated API access. Keep a documented fallback voice provider; when used, record provider and actual returned alignment rather than claiming ElevenLabs success.
Never run them with a real key unless a reviewed local copy replaces that output with a boolean/redacted status. A failed provider must not be labeled a missing local environment variable.
- HyperFrames0.8.29 requires exit hard kills for deterministic seeks at clip boundaries. Animate an inner wrapper, add a boundary set, then re-run check.
- Website capture can work on a public help URL without a vision key. Vision captioning and avatar-tool auth are optional when real captured assets and approved local audio are supplied.

# Sub-skill: Page Scroll Recording

Turn a web page into a social video by recording a smooth top-to-bottom scroll of it. Idea -> page -> 15 to 30s scroll recording -> native video on LinkedIn, X, or Instagram.

## Command

```
python3 record_page_scroll.py --url <page url> --duration 20 --out <path>.mp4
python3 record_page_scroll.py --url <page url> --mobile --duration 15 --out <path>.mp4
```

Flags: `--duration` (seconds, exact), `--width` / `--height` (default 1920x1080), `--mobile` (1080x1920 vertical), `--fps` (30), `--settle`, `--hold-start`, `--hold-end`, `--keep-frames`.

Requires playwright chromium and ffmpeg. Headless, no spend, no network writes.

## How it works

1. Load the page at the target viewport, wait for `networkidle` plus a settle beat.
2. Warm pass: scroll the full document once so lazy-loaded media renders, return to top, settle.
3. Capture N still frames at even scroll offsets, N = duration * fps.
4. ffmpeg assembles at 30fps, libx264, yuv420p, faststart. Duration is exact because frame count is fixed.

## Rules

- Renders go to `x_System/Attachments/` or scratch. Never commit video to git.
- Use a local or hosted page and verify HTTP 200 before recording it. Publish only with the owner's approval through the configured hosting service.
- Consult the owner's format guide, if available, for platform specs, use cases and open questions.
- The vertical 9:16 variant is untested.

## Related

- `marketing/create/linkedin/SKILL.md`
- `marketing/create/tweet/SKILL.md`
- `marketing/create/instagram/SKILL.md`


## Video Lab catalog (optional)

Cataloging is off until the owner enables it. When enabled, archive the master in the approved storage location (never git or page hosting) at delivery. Record the skill, model, tools, changes and session link in the configured catalog. Upload, publish or share the video and links only with the owner's approval. Steps: `__HARNESS_HOME__/x_System/Skills/marketing/create/video/_contracts/video-lab-catalog.md`.

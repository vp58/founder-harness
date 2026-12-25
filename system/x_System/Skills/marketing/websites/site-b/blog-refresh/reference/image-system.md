# site-b useful image system

Read shared `site-b/reference/editorial.md`. Choose assets for what they explain: readable process maps, annotated actual templates, worked examples and verified screenshots. There is no mandatory inline count, per-tool photograph or photographic style requirement. Preserve useful existing images. Generated illustrations must not pretend to be real customers, testing evidence or genuine product UI.

## Creation and provenance

For AI-generated raster assets use `x_System/Skills/marketing/create/image/SKILL.md`. Use normal diagram/SVG/HTML tools for precise process diagrams, and actual captured interfaces for screenshots. Never reconstruct fictional UI and label it a screenshot. Record purpose, source/capture date, license/permission where relevant, and any illustrative or hypothetical data. Label hypothetical examples. Inspect every asset's pixels for accuracy and legibility before upload. Apply photographic realism checks only to photographic assets.

## Encoding and upload

For standard hero/inline bitmap images retain the tested 1200x672 placement convention, JPEG quality 85. Resize or encode generated PNGs before upload. If above 800KB, use a smaller compressed version (1024x576 JPEG q85 is the proven fallback). If text cannot remain legible at the placement size, provide an accessible full-size companion download and textual explanation. Do not crop away essential labels to fit a photo ratio. Check actual dimensions, nonzero size, text legibility and HTTP serving, not a minimum file-byte threshold.

Use direct WP REST `/wp/v2/media` through `blog-refresh/scripts/upload_site_b_hero.py` or `upload_site_b_inline.py`. The MCP's approximately 100KB request limit makes it unsuitable for larger media. Read `wordpress-draft-ops.md` for authentication and save mechanics. Keep asset files under `x_System/Attachments/`; temporary work may live under `/tmp/`.

## Rendering

For posts, use featured_media for the theme-rendered hero and do not duplicate it in the body. For alternatives PAGEs, embed a useful hero in the body when one is used because the page template does not render featured_media reliably; set featured_media for social. Place explanatory images near their supporting text. Use descriptive alt text, accurate captions where needed, responsive dimensions and companion text for diagrams. Verify the actual desktop and 390px mobile output and all download URLs. Do not replace an accurate image solely because it is older than the hero or compresses below 50KB.

## Evidence

Record the asset's purpose, source, path, dimensions and visual QA observation in the run manifest. Do not claim a general byte/entropy heuristic proves useful content. If a verifier is inapplicable to a diagram, record that reason and perform diagram accuracy/legibility review; do not mark a skipped required check as a pass.

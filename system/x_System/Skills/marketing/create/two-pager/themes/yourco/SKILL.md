---
name: yourco-theme-router
description: Routes two-pager generation to the correct YourCompany theme. Load this file first when product=yourco, then follow the routing logic to pick and load the specific sub-theme.
user-invocable: false
allowed-tools: Read
version: 1.3
last_updated: 2026-03-06
---

# YourCompany Theme Router

When generating a two-pager for YourCompany, load this file first. Select the sub-theme that best fits the request context, then load that sub-theme's `SKILL.md` for the full identity block and prompt enrichment.

## Sub-Themes

| Theme | File | Style | Header | Logo Asset |
|-------|------|-------|--------|-----------|
| yourco-theme-1 | `yourco-theme-1/SKILL.md` | Classic white | White bg, top-right anchor | `logos/original/original-logo.png` |
| yourco-theme-2 | `yourco-theme-2/SKILL.md` | Blue header | Primary blue top third, white cards | `logos/white/logo-white.png` |
| yourco-theme-3 | `yourco-theme-3/SKILL.md` | Dark header | Ink top half, white cards | `logos/white/logo-white.png` |
| yourco-theme-4 | `yourco-theme-4/SKILL.md` | Diagonal split | Blue diagonal block, white headline zone | `logos/white/logo-white.png` |
| yourco-theme-5 | `yourco-theme-5/SKILL.md` | Metro column | Left mint utility column with white body | `logos/original/original-logo.png` |
| yourco-theme-6 | `yourco-theme-6/SKILL.md` | Orchid control | Purple top band, white card zone | `logos/white/logo-white.png` |
| yourco-theme-7 | `yourco-theme-7/SKILL.md` | Coral stripe system | Red stripe separators on white | `logos/original/original-logo.png` |
| yourco-theme-8 | `yourco-theme-8/SKILL.md` | Mint command | Green top band, white card zone | `logos/original/original-logo.png` |
| yourco-theme-9 | `yourco-theme-9/SKILL.md` | Slate and amber audit | Neutral slate with yellow control accents | `logos/original/original-logo.png` |
| yourco-theme-10 | `yourco-theme-10/SKILL.md` | Orange workflow map | Orange connectors and process-map cues | `logos/original/original-logo.png` |
| yourco-theme-11 | `yourco-theme-11/SKILL.md` | Twin rail frame | Slim blue rails on left and right edges | `logos/original/original-logo.png` |
| yourco-theme-12 | `yourco-theme-12/SKILL.md` | Audit ledger spine | Left ledger spine with amber checkpoints | `logos/original/original-logo.png` |

**Best for:**
- yourco-theme-1: Default. All general use cases. Conference handouts, event leave-behinds.
- yourco-theme-2: Bold brand presence. Trade shows, cold outreach leave-behinds.
- yourco-theme-3: Executive audiences. Premium feel. CIO, CFO, board-level.
- yourco-theme-4: Modern, tech-forward audiences. Startup and innovation contexts.
- yourco-theme-5: Ops-first handouts with a utility column and high scan-speed body.
- yourco-theme-6: Premium executive narrative with purple as the lead brand signal.
- yourco-theme-7: High scan-speed handouts with clear red section separation.
- yourco-theme-8: Operations and enablement messaging with green-led control feel.
- yourco-theme-9: Audit and governance collateral with restrained yellow emphasis.
- yourco-theme-10: Process and workflow storytelling with orange directional motifs.
- yourco-theme-11: Framed layouts that need structure without heavy header bands.
- yourco-theme-12: Governance and audit narratives with checkpoint visuals.

## Selection Logic

```
IF user specifies a theme by name or number → load that theme directly

IF user specifies a tone or audience:
  "executive", "CIO", "CFO", "board"     → yourco-theme-3
  "bold", "trade show", "event"           → yourco-theme-2
  "modern", "tech", "startup"             → yourco-theme-4
  "structured", "reference", "long-form"  → yourco-theme-5
  "purple", "premium", "orchid"           → yourco-theme-6
  "red", "stripe", "scan", "fast"         → yourco-theme-7
  "green", "ops", "enablement"            → yourco-theme-8
  "audit", "governance", "yellow"         → yourco-theme-9
  "workflow map", "orange", "flow"        → yourco-theme-10
  "frame", "rails", "bordered"            → yourco-theme-11
  "ledger", "checkpoint", "compliance"    → yourco-theme-12
  "column", "utility", "operations hub"   → yourco-theme-5
  default / everything else               → yourco-theme-1
```

## Logo Selection Rule (applies to all themes)

```
IF logo_zone_background == white or light tint:
    logos/original/original-logo.png

IF logo_zone_background == colored or dark:
    logos/white/logo-white.png
```

Never instruct the image model to generate, approximate, or describe a logo.
Never include the word "logo" anywhere in a page generation prompt.
Never allow model-generated product wordmarks (for example, "company.example" or "yourcompany") in final output.
Always reserve top-right header space for post-generation compositing.
Always composite the real logo asset after page generation using the correct asset path.
Never add any patch, rectangle, mask, or background fill behind the logo.

## Asset Paths

| Asset | Path |
|-------|------|
| Original (color) logo | `Efforts/YourCompany/Marketing/Brand/logos/original/original-logo.png` |
| White logo | `Efforts/YourCompany/Marketing/Brand/logos/white/logo-white.png` |
| Black logo | `Efforts/YourCompany/Marketing/Brand/logos/black/logo-black.png` |

[[Work]]

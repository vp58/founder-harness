---
name: side-project-deck-theme
description: SideProject deck theme. Dark slate with cyan/blue gradient accents. Modern B2B SaaS positioning. Linear/Vercel aesthetic applied to enterprise tech.
user-invocable: false
allowed-tools: Read
version: 1.0
last_updated: 2026-05-09
---

# SideProject Deck Theme

Load this theme when generating decks for SideProject. Dark, technical, modern aesthetic inspired by Linear and Vercel, applied to enterprise technology.

## Design System

All SideProject decks use a single dark mode with accent gradients.

## Deck Identity Block Values

- **art_direction**: Ultra-modern dark tech aesthetic inspired by Linear, Vercel, and Stripe. Every slide feels like a premium product launch. Dark slate backgrounds with cyan-to-blue gradient accents. Clean, minimal compositions with generous whitespace. Data visualizations use glowing cyan/blue on dark. Diagrams use thin lines and rounded shapes. The vibe is category-defining tech startup, not legacy enterprise. Think product launch keynote with perfect typography and sparse, high-impact visuals.

- **palette**:
  - bg #0f172a (slate-900, primary dark background)
  - bg_alt #020617 (slate-950, deeper variant for emphasis slides)
  - headlines #ffffff (pure white)
  - body #94a3b8 (slate-400)
  - muted #64748b (slate-500)
  - accent_primary #22d3ee (cyan-400, primary accent)
  - accent_secondary #2563eb (blue-600, secondary accent)
  - accent_gradient "linear gradient from #22d3ee to #2563eb" (cyan to blue)
  - cards #1e293b (slate-800) with borders #334155 (slate-700)
  - success #34d399 (emerald-400)
  - warning #fbbf24 (amber-400)
  - danger #f87171 (red-400)
  - No warm tones. Entirely cool palette. Cyan is the signature color.

- **typography_direction**: Inter for all text. Inter 800 (ExtraBold) for headlines and large numbers. Inter 600 (SemiBold) for subheads and labels. Inter 400 (Regular) for body text. Large numbers use Inter ExtraBold in cyan-400. Clean, tight tracking for headlines. Relaxed line-height for body. No serif fonts. No display fonts.

- **layout_grammar**: Generous margins (100px+ top, 80px+ sides, 60px+ bottom). One idea per slide. Content left-aligned or centered. Cards use slate-800 backgrounds with slate-700 borders and 12px rounded corners. Tables use thin slate-700 borders with alternating row backgrounds. Stats and metrics use large cyan numbers with small slate-400 labels below. Comparison tables highlight the SideProject column with cyan accent. All multi-element layouts must be perfectly centered with equal margins.

- **visual_richness**: Slides should be predominantly typographic with strategic use of visuals. Dark slides with glowing cyan/blue data visualizations, network diagrams, and abstract tech imagery. No stock photography. No illustrations of people. Use abstract representations: flowing data streams, neural network nodes, circuit-like process diagrams, glowing connection lines. When showing process flows, use clean node-and-edge diagrams with cyan highlights on dark backgrounds. Keep visuals to 30-40% of slide area. The typography and data should be the hero.

- **motifs**: Rounded pill badges for categories (cyan text on cyan/10% background with cyan/20% border). Thin divider lines in slate-700. Dot grid patterns as subtle background texture (very faint, slate-800). Comparison tables with the "SideProject" column highlighted. "SP" logo mark in cyan-to-blue gradient rounded square. Glowing pulse dots for "active" or "live" indicators.

- **logo**: SideProject logo on every slide. Simple: gradient cyan-to-blue rounded square (8px radius at slide scale) with "SP" in white bold Inter. Position top-right, approximately 40px from edges, roughly 36px height. Generate the logo in-render since it is purely typographic (no complex brand asset). Alternatively, keep area clear and composite after.

## Slide Types

### Title / Section Divider
- Slate-950 background (#020617)
- Large headline in white, centered or left-aligned
- Key phrase in cyan-400 or gradient text
- Minimal: just text and maybe a subtle glow effect

### Content Slide
- Slate-900 background (#0f172a)
- Left-aligned content
- Cards or bullet points in slate-800 containers
- Accent elements in cyan-400

### Data / Metrics Slide
- Slate-900 background
- Large numbers in cyan-400 (Inter ExtraBold, 72px+)
- Small labels in slate-400 below each number
- Grid layout for multiple metrics

### Comparison Slide
- Slate-900 background
- Table with slate-700 borders
- SideProject column highlighted with cyan-500/10 background
- Competitor columns in default slate

### Process / Flow Slide
- Slate-950 background for contrast
- Numbered steps in cyan circles
- Connection lines in slate-600
- Descriptions in slate-400

## Product Context

SideProject is a B2B workflow automation platform for enterprise operations. Key talking points:
- "[Primary category positioning tagline]"
- Core operational workflow automation across key functions
- AI agents with shared operational context
- Human-in-loop oversight at decision points
- Embedded compliance guardrails
- Unified platform positioning versus point tools
- Credibility proof point (company track record and customer scale)

[[Work]]

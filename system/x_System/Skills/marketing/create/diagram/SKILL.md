---
name: diagram
description: BACKUP path for diagrams. Renders diagrams and infographics as generated IMAGES through the canonical image skill. The primary path for editorial and explanatory diagrams is the diagram-design plugin (HTML plus SVG).
argument-hint: [subject/topic] [diagram-type] [audience]
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch, WebSearch
version: 2.0
last_updated: 2026-09-10
exportable: true
---

# Sub-skill: Diagram (backup image path)

## Routing: diagram-design is PRIMARY, this skill is BACKUP

For any structural or explanatory diagram (architecture, flowchart, sequence, state machine, ER, data flow, layer stack, timeline, swimlane, quadrant, Sankey, fishbone, Wardley map, user journey, dependency graph, org chart, funnel, Gantt), use the **`diagram-design` plugin** (`diagram-design@diagram-design`) if installed. Otherwise, use this skill. The plugin produces self-contained HTML with inline SVG: text is always correct, the output is editable and theme aware, and the brand skin is set once in its style guide rather than re-prompted every time. The output can be embedded directly in HTML explainers and websites.

Use THIS skill instead when:

- the deliverable must be a raster image (a deck slide, a social card, a WordPress hero, a thumbnail),
- the visual is illustrative or stylised rather than structural (an infographic scene, a metaphorical concept visual),
- or the diagram-design path is unavailable.

Generate diagrams as images. This skill handles prompt engineering for diagram-specific generation and delegates ALL rendering to `marketing/create/image/SKILL.md` and its script `marketing/create/image/scripts/image_provider.py`. Never call an image API directly from here: model choice, the daisy chain, credentials, pacing and the native-size rule all live in the image skill (P0, see its "All Image Generation Routes Through This Skill" section).

## Before Writing

1. Clarify the diagram type (see Diagram Types below).
2. Identify the subject, key components/nodes, and relationships.
3. Determine the audience (technical, executive, general).
4. If product-related, resolve the product slug from `reference/registry.md` and load relevant brand/facts files.

## Diagram Types

### Flowcharts & Process
| Type | When to use |
|------|------------|
| Basic Flowchart | Linear or branched sequential steps |
| Decision Tree | Multi-level conditional logic with yes/no branches |
| Swimlane / Cross-Functional | Multiple actors or departments in parallel lanes |
| Loop Flowchart | Iterative processes with return arrows |
| Timeline Flowchart | Temporal sequences with milestones |

### Architecture & Systems
| Type | When to use |
|------|------------|
| System Architecture | Services, databases, APIs, data flow |
| Network Diagram | Infrastructure, servers, connections |
| Data Flow Diagram | How data moves through a system |
| Pipeline Diagram | Sequential processing stages |
| Encoder-Decoder | ML model architecture |

### Strategy & Business
| Type | When to use |
|------|------------|
| Prioritization Matrix | 2x2 grid (Impact vs Effort, Eisenhower, RICE, BCG) |
| Product Roadmap | Timeline, swimlane, or Now/Next/Later format |
| Stakeholder Map | Influence vs interest grid |
| User Journey Map | End-to-end experience with touchpoints and emotions |
| Funnel Diagram | Conversion stages with narrowing flow |
| Comparison Table | Side-by-side feature or option comparison |

### Infographic Styles
| Style | Description |
|-------|------------|
| Whiteboard Flowchart | Hand-drawn whiteboard style with pastel markers and line-art icons |
| Modular Explainer | Central hub with connected component cards |
| Flat-lay Sketchnote | Hand-drawn notes on paper with brand colors |
| Grid Cheat Sheet | Structured grid for processes with lots of text |
| Vertical Process | Top-to-bottom sequential flowchart |
| Bento Box Grid | Grid arrangement for sharing multiple tips or categories |
| Iceberg Diagram | Surface vs hidden layers of a concept |
| Pyramid / Hierarchy | Layered importance or priority structure |

## Prompt Engineering

### Core Prompt Structure

Diagram prompts must be 500-1000 words. Short prompts produce generic, low-quality output. Write prompts as rich narrative descriptions, not keyword lists.

```
Create a [diagram-type] diagram showing [subject].

VISUAL STYLE: [specific aesthetic - e.g. "whiteboard with dry-erase markers",
"dark developer blog with crisp typography and restrained accents", "premium conference poster on textured paper",
"executive presentation with glowing elements"]. Reference real-world contexts.

BACKGROUND: [specific color hex, texture, effects - e.g. "deep navy #0f172a with
subtle dot grid pattern" or "off-white textured paper #faf8f5 with paper grain"]

LAYOUT: [precise spatial arrangement - columns, tiers, hub-and-spoke, top-to-bottom]

NODES/ELEMENTS (describe each individually):
- [Node 1]: [shape, fill color hex, border style, icon description, exact label text
  in quotes, size relative to others]
- [Node 2]: ...

CONNECTIONS: [arrow styles, colors, gradients, labels, glow effects, line weights]

TYPOGRAPHY: [font style, weights, colors per element type, size hierarchy]

DECORATIVE ELEMENTS: [particles, shadows, gradients, grid lines, badges, legends]

SPACING: generous whitespace, nothing cramped, [padding notes]

All text must be perfectly legible, crisp, and correctly spelled.
[Target ratio and purpose context]
```

### Diagram-Specific Templates

**Flowchart:**
```
Create a [basic/decision/swimlane] flowchart showing [process].
Steps: [numbered list of steps with exact labels in quotes].
Decision points: [list conditions and yes/no branches].
Style: rounded rectangles for steps, diamonds for decisions,
arrows showing flow direction. Clean flat design, [color] palette.
Background: white. 16:9 aspect ratio.
```

**System Architecture:**
```
Create a system architecture diagram showing [system name].
Components: [list services, databases, APIs, queues].
Data flow: [describe directional connections between components].
Style: clean technical illustration, rounded containers with labels,
directional arrows, subtle color coding by component type.
Background: white. 16:9 aspect ratio.
```

**Prioritization Matrix:**
```
Create a 2x2 prioritization matrix.
X-axis: "[dimension 1]" (Low to High).
Y-axis: "[dimension 2]" (Low to High).
Quadrant labels: [top-left, top-right, bottom-left, bottom-right].
Items plotted: [list items with their quadrant placement].
Clean corporate style, color-coded quadrants. 1:1 aspect ratio.
```

**Infographic:**
```
Create a [style] infographic explaining [topic].
Key points: [3-6 main concepts with short descriptions].
Visual metaphor: [if applicable].
Style: [whiteboard/flat-lay/modular/grid], [color palette],
professional information design, maximum clarity.
All text must be legible and correctly spelled.
16:9 aspect ratio.
```

### Prompting Rules

1. **Prompts must be 500-1000 words.** Short prompts produce generic output. More detail = better results.
2. **Use quotation marks** for all text that must appear exactly as written in the diagram.
3. **Limit to 5-10 elements** per diagram for readability. Complex systems should be split into multiple diagrams.
4. **Specify flow direction** explicitly (left-to-right, top-to-bottom, radial).
5. **Use hex color codes**, not vague color names. Specify exact codes for backgrounds, fills, borders, and text.
6. **Anchor the visual style** to a real-world reference: "whiteboard in a tech office", "developer platform engineering blog", "executive strategy presentation", "conference poster on textured paper".
7. **Describe each node individually** with shape, color, icon, label, and relative size.
8. **Specify materials and textures**: paper grain, marker strokes, glass effects, gradients, glow, shadows.
9. **State the purpose**: "for a technical audience", "for an executive presentation", "for a blog post".
10. **Use emphatic warnings for frequently omitted labels.** GPT Image 1.5 drops labels on concentric rings, multi-layer diagrams, and elements beyond 4-5 in a composition. For each label, list it individually with exact text and placement. Use formatting like: `"Employee Brains" (ring 2, dark text on muted coral) -- THIS LABEL IS FREQUENTLY MISSING. IT MUST BE VISIBLE.` The emphatic style significantly reduces omission rates.
11. **Anti-patterns to avoid**:
    - Short prompts under 200 words (produces bland output)
    - Keyword lists without narrative flow
    - Generic style terms like "clean" or "professional" without specifics
    - More than 10-12 nodes in a single diagram
    - Vague subjects without specific components
    - Missing relationship/flow descriptions

## Visual Rules

- Default to 16:9 landscape for presentation/blog diagrams
- Use 1:1 for matrices and radial diagrams
- Use 3:4 portrait for tall flowcharts or vertical processes
- White or light backgrounds unless dark theme is requested
- High contrast between nodes and background
- Connectors/arrows must be clearly directional
- Text labels must be legible at the target display size
- Limit color palette to 3-5 colors per diagram
- No decorative elements that compete with information

## Density Rules

| Element | Budget |
|---------|--------|
| Nodes/components | 5-10 per diagram |
| Text per label | 2-6 words |
| Title | 3-8 words |
| Subtitle/description | 10-20 words (optional) |
| Legend items | 3-5 max |

## Cut Priority

When a diagram is too complex:

1. Split into multiple diagrams (overview + detail views)
2. Remove secondary connections (keep primary flow)
3. Collapse related nodes into groups
4. Remove legend if colors are self-explanatory
5. Remove subtitle/description

## Generation Notes

Diagrams are generated as image renders via `marketing/create/image/SKILL.md`:
- **Primary model**: GPT Image 1.5 (best text rendering and prompt adherence for diagrams)
- **Aspect ratio**: Include in both prompt text and API parameters
- **Standard dimensions**: 1920x1080 (16:9), 1080x1080 (1:1), or 1080x1440 (3:4)
- Use `crop_and_resize()` for final output

For complex multi-part diagrams, generate each section separately and describe the set.

## Storage & Delivery (Mandatory Completion Gate)

Generate to `/tmp/` for rendering, then upload the final asset to the approved Google Drive folder. Restrict access to authorized recipients and return the Drive share link.

**Hard rule: The task is not complete until the Drive link is returned to the user.** Do not stop at `/tmp/`. Verify the destination and sharing permissions before uploading. Return the authorized share link.

**Discord review channel posting:** After uploading to Drive, post the Drive link to the owner's channel via the Discord API skill (`x_System/Skills/utilities/api/discord-api/SKILL.md`). Mention the designated recipient using their configured Discord user ID. Include a short description of the diagram. This is the only channel approved for automatic diagram posting.

**Discord Drive notification:** Post a summary and link to the owner's channel per the Google Drive API skill's mandatory notification rule.

## QA Checklist

Before final delivery:
- [ ] All text labels are legible, correctly spelled, and match the requested content
- [ ] Flow direction is clear and consistent (arrows, connectors)
- [ ] Color palette is cohesive (3-5 colors max)
- [ ] Element count is within budget (5-10 nodes)
- [ ] Diagram type matches the information being conveyed
- [ ] White space is sufficient for readability
- [ ] No orphaned nodes (everything is connected or grouped)
- [ ] Target aspect ratio is correct for the use case
- [ ] Design audit passed (run `x_System/Skills/utilities/design-auditor/SKILL.md` quick audit)
- [ ] Any device mockup or screen illustration places UI only on the actual visible screen area, never on lids, bezels, backs, or other impossible surfaces

## Related

- `marketing/create/image/SKILL.md` (image generation and rendering)
- `marketing/create/pitch-deck/SKILL.md` (diagrams within decks)
- `marketing/create/two-pager/SKILL.md` (diagrams within collateral)
- Parent skill: `marketing/SKILL.md`

[[Work]]

## Personal Brand Content System Integration

When content is for the owner personal brand, integrate with:
- `Efforts/Personal/Brand/Content Ideas - Master.md`
- `x_System/Skills/personal/content-ideas/SKILL.md`

Rules:
1. If the request is idea capture (for example "add this to content ideas"), log it in the master file before drafting. If it came from a specific article, social post, newsletter, report, or URL, the master idea line must include `trend_post:` or `source_post:`.
2. When this sub-skill produces a draft tied to an idea, move that idea to `drafting`.
3. When publishing is confirmed, move the idea to `published` with URL/date.
4. Keep the idea ID unchanged across statuses for traceability.

## Taste checkpoint

At this skill's taste step, after the build and this skill's own checks and before its final QA and shipping, call `marketing/taste/SKILL.md` as a checkpoint. Pass it the rendered asset or captures, the property, the medium and any QA receipts this skill already has. Taste returns PASS or FAIL with exact fixes, then hands control back. Taste never ships, publishes, deploys or delivers. This skill applies the fixes it accepts (max 3 taste rounds), re-runs its own final QA on the final asset, and ships under its own rules. This skill's rules win any conflict with taste. Put the taste verdict line in the delivery message. The skip rule lives in the taste skill only.

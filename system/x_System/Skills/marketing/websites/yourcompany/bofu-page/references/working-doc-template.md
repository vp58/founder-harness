# BOFU Working Doc Template

Use this reference when creating the run-specific planning document.

## Pre-Flight Checklist

```text
[ ] Step 0: Live BOFU plus hub MCP surface discovered and captured in the working document
[ ] Step 1: Cluster topic confirmed
[ ] Step 2: Hub architecture confirmed, existing hub, manual hub, or MCP hub
[ ] Step 3: Duplicate and overlap check run across existing YourCompany pages plus drafts
[ ] Step 4: Canonical review completed against relevant taxonomy or decision docs
[ ] Step 5: Keyword, SERP, GSC, GA, competitor, and GEO research captured for the hub and child pages
[ ] Step 6: Working document created
[ ] Step 7: Hub brief written
[ ] Step 8: Child-page brief matrix written
[ ] Step 9: BOFU outline pattern written
[ ] Step 9.5: Each child page has a yourco-illustrations hero generated, QA hard-fail subset passed, remote URL recorded, alt-text recorded
[ ] Step 10: Draft content written, content.hero.image_alt set per child
[ ] Step 11: Payload validated against live schema (featured_media exposed on child create/update; fallback decision recorded if not)
[ ] Step 12: Draft created, preview and edit URLs recorded, featured_media passed per child, get_ai_bofu re-fetch confirmed featured_media != 0, WP attachment id recorded
[ ] Step 12b: BOFU master-sheet rows upserted and read back
[ ] Step 13: QA completed, including field carry-forward check and per-child hero uniqueness
[ ] Step 14: Draft surfaced for review with clear publish recommendation
[ ] Verifier: featured_media_set passed for every child object
```

## Working Doc Frontmatter

```yaml
date: YYYY-MM-DD
status: draft
platform: BOFU Cluster
cluster:
hub-slug:
hub-url:
hub-mode:          # existing-live | manual-first | full-mcp
cluster-type:
child-count-target:
child-terms:
canonical-verdict:
cluster-intent:
launch-shape:      # refresh-led | new-led | mixed
cta-goal:
proof-plan:
schema-notes:
response-shape:
research-confidence:
ahrefs-notes:
gsc-notes:
ga-notes:
geo-notes:
master-sheet-tab: BOFU
master-sheet-row-summary:
```

## Required Sections

- BOFU MCP discovery
- Cluster decision
- Hub architecture
- Pre-flight checklist
- Canonical decision
- Keyword and performance intelligence
- Hub brief
- Child-page brief matrix
- Shared outline pattern
- Draft copy
- Master sheet sync
- Proof inventory
- QA notes
- Publish recommendation

## Default BOFU Spine

Use this unless the live template clearly forces a different shape:

1. sharp commercial-intent opener
2. what the category does, in buyer language
3. who needs it and when
4. evaluation criteria or comparison frame
5. why YourCompany fits this category
6. competitive or category comparison section
7. use-case or workflow examples
8. proof block
9. FAQ or objection handling
10. strong CTA

## Buyer Questions Every Child Must Answer

1. What does this category or solution family actually cover?
2. What problem should I solve with it?
3. Why is YourCompany a fit for this use case?
4. Where is YourCompany stronger than category competitors?
5. What kind of team or workflow gets value first?
6. What is the next action, demo, template, signup, or contact path?

## Research Section Template

Use this section for the hub and for every child-page candidate:

```text
Target:
- Primary keyword:
- Close variants:
- Tangential or long-tail terms:
- Refresh vs net-new:
- Existing YourCompany URL match:
- Ahrefs:
  - Volume:
  - KD:
  - Traffic potential:
  - CPC:
  - Parent topic:
  - Intent:
  - Trend notes:
- SERP:
  - Top archetypes:
  - AI Overview risk:
  - Competitor leaders:
- GSC:
  - Protect:
  - Strengthen:
  - Ignore:
- GA or GA4:
  - Organic baseline:
  - Conversion baseline:
- GEO note:
- Internal-link candidates:
- Proof modules likely needed:
```

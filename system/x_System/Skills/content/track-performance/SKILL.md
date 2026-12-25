---
name: content-track-performance
description: Collect and normalize measurable outcomes for published personal-brand content, preserve timestamped snapshots, and rebuild the content performance summary. Use for content analytics checks, backfills, and post-publication measurement.
user-invocable: true
argument-hint: collect | backfill | summary | test
allowed-tools: Read, Write, Edit, Bash
deps: [content, x-api, blotato-api]
version: 2.1
last_updated: 2026-09-24
exportable: false
---

# Content Performance Tracking

Use `scripts/track_performance.py` as the deterministic entry point.

## Operations

```bash
python3 x_System/Skills/content/track-performance/scripts/track_performance.py collect
python3 x_System/Skills/content/track-performance/scripts/track_performance.py backfill
python3 x_System/Skills/content/track-performance/scripts/track_performance.py summary
python3 x_System/Skills/content/track-performance/scripts/track_performance.py test
```

`collect` measures due 24-hour, 7-day, and 30-day checkpoints. `backfill` can add a `90d+` checkpoint for older records. `summary` rebuilds the derived Markdown report without network access. `test` runs offline fixture coverage and never touches live files.

## Contracts

- `_master.md` remains the canonical content record.
- `_performance_snapshots.jsonl` is append-only measurement history. Identity is idea ID plus platform plus exact live URL plus checkpoint.
- `_performance_summary.md` is derived and may be rebuilt at any time.
- `_performance_state.json` records the latest run, coverage, and source health.
- X metrics come from the official X API helper. Paid reads are off until the owner enables them and sets cost and daily ceilings.
- YouTube public statistics use the YouTube Data API tokens configured for the owner's channels. Some YouTube channels and owner-only analytics metrics may be unavailable until the matching grant and scope are verified.
- YouTube views remain labeled `views`; they are never relabeled as impressions. Ranking uses each platform's honest primary reach measure: impressions, views, or pageviews.
- If configured, use GA4 and Google Search Console for YourCompany website metrics at the matching 1-day, 7-day, 30-day, or 90-day window. Sites without a configured GA4 property ID and read permission remain unavailable.
- If you use Blotato, it verifies connected publishing accounts but does not provide engagement analytics. LinkedIn records are therefore `unavailable` until a sanctioned read path exists or metrics are imported manually. Never convert unavailable data to zero.
- Verified content-linked business outcomes may be appended only through `content/scripts/record_business_outcome.py`, with a HubSpot or Attio evidence URL. They stay separate from engagement metrics.
- Scores compare only the same platform, checkpoint, and format. Fewer than three measurable posts is `insufficient-sample`; structured selection guidance requires five.
- A successful script run is not proof that a platform metric is available. Read `_performance_state.json` and the generated summary.

## Published Record Fields

The collector maintains compact latest-state fields on measurable records:

`performance_status`, `performance_checked`, `impressions`, `views`, `pageviews`, `web_sessions`, `search_clicks`, `reactions`, `comments`, `reposts`, `saves`, `engagement_rate`, and `performance_percentile`.

Historical measurements belong only in the snapshot ledger.

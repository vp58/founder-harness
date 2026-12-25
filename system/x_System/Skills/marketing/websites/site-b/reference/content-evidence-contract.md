# Content evidence contract

New posts and refreshes read this with `reference/editorial.md`. After the final WordPress content save, write `/tmp/site-b-evidence-<post-id>.json` or pass a durable evidence file with `--evidence-path`. Keep the archival copy under the run's `x_System/Attachments/` directory. Recompute the SHA-256 of the exact final raw body after each change. Never reuse a receipt for different content.

```json
{
  "post_id": 12345,
  "body_sha256": "<sha256 of exact final raw WordPress body>",
  "intent": "Help a small-business operations manager assign purchase approvals",
  "useful_asset": "<working URL or artifact path and what it helps the reader do>",
  "original_contribution": "Worked purchase example and editable approval matrix",
  "editorial_review": {
    "reviewer": "<actual reviewing agent ID or actual human reviewer>",
    "reviewed_at": "<actual ISO timestamp>",
    "claims_complete": true
  },
  "authorship": {
    "author_id": 3,
    "basis": "<actual evidence for this author's contribution or preserved attribution>"
  },
  "claims": [
    {
      "claim": "<material factual statement appearing in this exact body>",
      "source_url": "<exact supporting primary-source URL>",
      "source_excerpt": "<short supporting passage or recorded observation>",
      "checked_at": "<actual ISO timestamp>"
    }
  ],
  "dates": {"original_date": "<original WordPress date for refresh, actual first publication for new>"}
}
```

Replace every example value with actual evidence, including the author ID. ID 3 is illustrative, not the default requirement. `editorial_review` records the real reviewer and can be an agent; it does not establish a named human's authorship or review. A qualitative recommendation needs reasoned explanation, not an unnecessary citation. The ledger covers material factual claims, including numbers, regulations, vendor capabilities and reported test results. If there are no external factual claims, use an empty `claims` array and provide `editorial_review.no_external_claims_reason` explaining why. Do not use that field to excuse unsupported claims.

This receipt verifies content evidence. It does not replace live canonical, schema, sitemap, image/download, status or desktop/mobile checks, and it does not prove GA4/GSC outcomes. Preserve access gaps explicitly.

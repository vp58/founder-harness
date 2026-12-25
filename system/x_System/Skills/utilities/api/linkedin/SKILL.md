---
name: utilities/api/linkedin
description: Pointer. LinkedIn publishing is real and available, via the Blotato relay. Read this before concluding LinkedIn has no programmatic path.
user-invocable: false
allowed-tools: Read
version: 1.0
last_updated: 2026-09-18
exportable: true
---

# LinkedIn (pointer, not an API of its own)

**Can we publish to LinkedIn programmatically? Yes.**

There is no direct LinkedIn API integration in this vault and there does not need to be. Publishing goes through the sanctioned Blotato relay.

**Canonical doc:** `x_System/Skills/utilities/api/blotato-api/SKILL.md`
**Script:** `x_System/Skills/utilities/api/blotato-api/scripts/post.py --platform linkedin`
**Composition rules:** `x_System/Skills/marketing/create/linkedin/SKILL.md`
**Direct message policy:** `x_System/Skills/comms/linkedin/SKILL.md`

## Why this file exists

Check the documented programmatic LinkedIn access path before concluding that none exists. Keep the hard block on LinkedIn browser automation in effect.

## The distinction that matters

| Action | Path | Status |
|---|---|---|
| Publish a post to the LinkedIn feed, personal profile or a page | Blotato relay | **Available, verified live** |
| Drive linkedin.com in a browser: log in, scrape, read a profile, resolve a URL, check connection or reply state, compose or read a direct message | none | **Hard blocked, P0, no exception** |

The browser block is unchanged and unweakened. Blotato is a server-side relay and never touches linkedin.com from a browser, which is exactly why it is permitted.

## Known limits (do not overstate the capability)

- **Tagging is not supported** through the relay. No mention or annotation field exists in the API, and a real LinkedIn mention needs a person URN the relay cannot accept. Tag by hand in a comment after publishing.
- **Reply state, connection state and whether someone answered are unverifiable** to any agent. The owner is the only source. Fail closed.
- **Publishing is still outbound.** Every post needs the owner's explicit approval of the exact copy before it goes out.
- **Credits are metered and buying more is barred by the zero-spend rule.**

[[Work]]

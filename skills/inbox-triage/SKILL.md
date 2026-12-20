---
name: inbox-triage
description: Preview-first inbox triage with exact action manifests before archiving, labeling, or drafting replies
triggers: inbox, triage, email, unread, archive
entities: gmail, outlook
---

# Inbox Triage (Preview-First)

1. Operate in read-only mode during triage and preview. Never archive, delete, label, or send automatically.
2. Group threads into: Needs Reply, Waiting On Others, FYI / Archive, and Unverified.
3. For every thread marked Needs Reply, run `pre-send-check` across connected chat and CRM sources first so already-handled threads drop out automatically.
4. Present one exact action manifest (item count, exact recipients, proposed action, reversibility) before executing any state change.

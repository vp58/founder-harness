---
name: handoff
description: Compress a slice of the current session into a portable markdown handoff doc that a fresh agent session (Claude Code, Codex, Copilot CLI, etc.) can pick up cleanly. Use mid-session when an out-of-scope refactor, bug, or sub-problem should be spun off in parallel without polluting the current context window, or when the parent session is approaching the dumb zone (~120k+ tokens) and would benefit from offloading scoped work. Trigger phrases include "handoff", "hand off", "/handoff", "compress this for another session", "spin this off to another agent", "give me a handoff doc", "pass this to a new session", "send this to codex".
user-invocable: true
argument-hint: "<focus for next session>"
allowed-tools: Read, Write, Edit, Glob, Grep, Bash
version: 1.0
last_updated: 2026-05-25
origin_source: https://www.youtube.com/watch?v=dtAJ2dOd3ko
exportable: false
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Handoff

Write a one-shot handoff document that summarizes a slice of the current session so a fresh agent in a new session can continue the work without inheriting the parent context window.

This is not a checkpoint, not a log, not a task. It is a disposable transfer artifact written to the OS temp directory. The point is to keep the current session pure while spinning a parallel session that takes a specific scoped task off your plate.

---

## When to Run

Trigger phrases: "handoff", "hand off", "/handoff", "compress this for another session", "spin this off to another agent", "give me a handoff doc", "pass this to a new session", "send this to codex".

Trigger conditions:
- Mid-session, an out-of-scope refactor, bug, or sub-problem appears and should be done in parallel without polluting the current session.
- Context window is approaching the dumb zone (~120k+ tokens) and continuing in-place will degrade output quality.
- A planning or grilling session needs to spawn a prototype session, then receive learnings back (prototype-then-return pattern).
- Adversarial cross-agent review (Claude session to Codex session and back).

Do NOT run when:
- The owner just wants to save the conversation. That is the `log` skill.
- The work is a multi-step task that needs tracking. That is `task-management`.
- The next session will be unrelated. Just start fresh.

---

## Procedure

### Step 1: Capture the focus

Before writing anything, identify the focus of the next session.

If the owner passed an argument with `/handoff <focus>`, use that verbatim. If not, ask one short question: "What is the next session going to focus on?" Do not write the doc until focus is explicit. A handoff doc with no defined focus is a glorified compact and not worth the round trip.

### Step 2: Pick the slice

Read back the current session and identify only the slice relevant to the focus. Exclude:
- General session history
- Tool calls unrelated to the focus
- Decisions about other features
- Tangential discussion

Include only what the next agent needs to start working immediately on the focus.

### Step 3: Build the doc

Resolve the temp dir:
```
TMPDIR_RESOLVED=$(echo "${TMPDIR:-/tmp/}")
SLUG=<lowercase-hyphenated focus, max 6 words>
DATE=$(date -u +"%Y-%m-%dT%H%M%SZ")
HANDOFF_PATH="${TMPDIR_RESOLVED%/}/handoff-${SLUG}-${DATE}.md"
```

Write the file at `$HANDOFF_PATH`. The doc must contain these sections in order:

1. `# Handoff: <focus>`, single-line title matching the focus.
2. `## Context`, 2-4 sentence summary of where the parent session is and why this slice is being spun off. Concrete, not abstract.
3. `## Goal`, one sentence: what the next session must accomplish.
4. `## Relevant Files / Artifacts`, bullet list of pointers (file paths, links to issues, records or documents). Do NOT duplicate content. Pointers only.
5. `## What Has Been Decided`, bullet list of decisions already made in the parent session that the next session should treat as fixed.
6. `## What Is Open`, bullet list of open questions or known unknowns the next session must resolve.
7. `## Suggested Skills`, list of vault skills the next agent should invoke, with absolute paths like `__HARNESS_HOME__/x_System/Skills/<area>/<name>/SKILL.md`. Skip if no skill applies.
8. `## Constraints`, hard rules carried over from the parent session (P0 vault rules, channel-specific rules, do-not-touch lists).
9. `## Done When`, checklist of success criteria for the next session.
10. `## Return Handoff` (optional), if the next session is expected to hand learnings back to the parent (prototype-then-return pattern), describe the structure and target path of the return handoff doc. Free-form is fine in v1.

### Step 4: Redaction pass

Before saving, scan the doc for:
- API keys, tokens, passwords (any value matching `sk-`, `ghp_`, `xox`, `eyJ`, AWS-style keys, OpenAI-style keys, etc.)
- Personally identifying information about third parties (emails, phone numbers, addresses)
- Customer-deal-specific financials, deal-stage info, or contract terms if the doc will be passed cross-agent

Replace each with `<REDACTED: type>` and note the redaction in `## Context`. If the next session genuinely needs a secret, instruct it to fetch from Keychain via `__HARNESS_HOME__/x_System/Scripts/get-secret.sh <name>`, never inline.

If the focus area touches the second brain (storage, sync, backup, transmission, disposal), run `__HARNESS_HOME__/x_System/Skills/security/second-brain-guard/SKILL.md` and include its review block in `## Constraints`.

### Step 5: Length check

Target: 200-600 words. Hard ceiling: 1000 words. If the doc is longer, it is over-replicating content that should be pointers. Cut and re-pointer.

### Step 6: Write and announce

Write the file. Then print to the current session:
- Absolute path to the file
- Word count
- The exact paste command the next session should use, e.g.: `Read /var/folders/.../handoff-fix-rate-import-2026-05-25T143000Z.md`

Do not auto-send the handoff anywhere. The owner decides which agent gets it.

### Step 7: Sharpen the parent session

After handing off, restate the parent session's remaining scope in one sentence. The point of handoff is that the parent gets sharper, not just that the child gets context.

---

## Rules

- NEVER save the handoff doc inside the vault repo or any tracked codebase. Temp directory only.
- NEVER include API keys, tokens, passwords, or third-party PII. Redact and document the redaction.
- NEVER auto-send the doc to another agent, a chat app, email, or anywhere external. Print the path; let the owner route it.
- NEVER write a handoff without a defined focus. Ask once if missing.
- NEVER duplicate content already captured in artifacts. Use pointers.
- The doc is disposable. Do not link it from any vault note. Do not add it to the Inbox.

---

## Output

- File: `$TMPDIR/handoff-<slug>-<UTC-ISO-date>.md`
- Console: absolute path, word count, paste command for next session
- No vault writes, no external sends, no state changes

---

## Failure Modes

- Focus unclear and the owner did not pass one: ask once, then stop. Do not invent a focus.
- Slice would exceed 1000 words: cut, re-pointer, retry. If still over, the focus is too broad and should be split into two handoffs.
- Secret detected and cannot be replaced cleanly: abort the write, surface the line to the owner, get instructions.
- Temp dir unwritable: fall back to `/tmp/`; if that also fails, abort and surface the error.

---

## Origin

Source video: https://www.youtube.com/watch?v=dtAJ2dOd3ko.

The video walks through the `/handoff` skill. Core insight: large context windows (1M tokens) have a smart zone (under ~120k) and a dumb zone above it. Built-in compaction works for single-session continuation but clobbers progress when you want to spin a parallel session for an out-of-scope bug or refactor. A handoff doc takes a slice of the current context and passes it to a new session, letting both run independently. Bonus pattern: the prototype-then-return loop, where a planning session spawns a prototype session, which writes its own return handoff back to the planner.

The pattern works with any agent.

---

## References

- Source video: https://www.youtube.com/watch?v=dtAJ2dOd3ko
- Related skills:
  - `__HARNESS_HOME__/x_System/Skills/log/SKILL.md` (archives the session into the daily log; not a substitute)
  - `__HARNESS_HOME__/x_System/Skills/task-management/SKILL.md` (tracks multi-step work; not a substitute)
  - `__HARNESS_HOME__/x_System/Skills/utilities/recap/SKILL.md` (briefs an existing session; opposite direction)
  - `__HARNESS_HOME__/x_System/Skills/security/second-brain-guard/SKILL.md` (mandatory review when focus touches the second brain)

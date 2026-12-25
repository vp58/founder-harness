---
name: eli5
description: Explain something to someone who knows nothing about it, as a visual HTML artifact with big pictures and few words rather than a wall of prose.
user-invocable: true
argument-hint: "<what you want explained>"
version: 1.3
last_updated: 2026-08-28
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# ELI5

Explains a thing to someone who knows nothing about it. The output is a visual HTML artifact carried by big pictures and few words, not a paragraph of simplified prose.

The point is the format. Shortening dense prose alone does not make an explanation visual. Diagrams, one big number, a before-and-after, a short labelled sequence: those land. Prose is the fallback, not the default.

Source: a prompt pattern shared by Thariq (Claude Code, Anthropic) on 2026-08-21, reported as heavily used inside Anthropic. This skill adds no third-party runtime or package installation. The page can still disclose private information when published, so review its content and destination before publishing.

Run it when the owner asks for something in simple English, says "eli5", says they do not follow, or when an explanation has already been given once in detail and did not land.

## Shared resources and portability

- Read [Visual design and diagrams](references/visual-design.md) before building. It contains the design and diagram guidance required by this workflow.
- This vault folder is the canonical source for both Claude and Codex. Read its files using the host's available filesystem tools; no proprietary Artifact or Skill tool is required. Do not maintain separate agent-specific copies.
- Build with HTML, CSS and inline SVG using the existing website stack. No additional skill or package installation is required. If a future task needs a reusable capability, add it to the shared vault and verify its references before making it a dependency.

## Workflow

1. Pin the audience: someone who knows nothing about this topic. Not a beginner in the field. Nothing.
2. Decide what the reader must walk away knowing. Usually one to three things. Cut everything else.
3. Choose the visual that carries each one before writing any copy. If a point has no visual, it is probably not one of the three.
4. Read the shared visual reference, then build and inspect the page at desktop and mobile widths. Verify labels, contrast, reading order and any interactions. Keep source links and decision-changing caveats accessible without turning the page into a report.
5. Review the exact page for sensitive content and applicable publication approval. Noindex and a random suffix are not access controls. Do not publish secrets, private identifiers or exploitable system details. If approval is missing, show the local preview and ask before deployment.
6. After publication approval, use the host the owner chose for pages like this, and give the owner the verified live link. For company work intended for teammates, use the team's approved shared drive or publishing platform unless the owner specifies another approved destination. When publication is requested and approved, a local preview is an intermediate step, not the completed deliverable.
   - No publishing place set up: give the owner the HTML file. That is a finished result.
   - After publishing, open the live link and look at it before you report it.
   - If publishing fails, keep the local file and say what failed. Do not switch to another host without asking.


## Rules

- Big pictures, few words. If a section is a paragraph, it has failed and needs redrawing.
- No jargon, no file paths, no script names, no internal vocabulary. Name things the way a person would recognize them.
- Numbers only when the number itself carries the meaning. One real number beats five.
- Lead with the substance, never with a description of the tool or method used to produce it.
- Do not open by announcing that this is the simplified version. Just be the simplified version.
- Honest simplification only. Dropping detail is the job; implying something false to make it tidy is not. If the real answer has a caveat that changes the decision, the caveat stays.

## Error Handling

| Failure Mode | Detection | Recovery |
|---|---|---|
| Subject too abstract to draw | No visual suggests itself for any point | Explain by analogy to something physical, or by before-and-after |
| Explanation is really a decision | Reader needs to choose, not understand | Answer the question first in one line, then explain |
| Deployment broken | The deployment command or live checks fail | Tell the owner what failed, keep the local HTML file and say it is not published |
| Public sharing not authorized | Sensitive content or missing exact publication approval | Keep the preview local and ask before publishing |
| Rendering unavailable | No working browser or rendering tool | Deliver the HTML file and state that visual verification is pending; do not claim it rendered correctly |

## Taste checkpoint

Look at the finished page once more as a stranger. Is the main point clear in five seconds? Is anything crowded, repeated or decorative? Fix it, at most three rounds. With the marketing pack on, `marketing/taste/SKILL.md` can give that second look.

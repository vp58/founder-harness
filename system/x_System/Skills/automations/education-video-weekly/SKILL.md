---
name: education-video-weekly
description: Weekly AI education video agent (Mondays 9:00 AM once installed). Takes the next unmade idea from the Education Video Ideas doc, writes a plain-language script and beat sheet, builds the video draft through marketing/create/video, saves it to the Education Video Series Drive folder, and posts one draft report to the "Weekly AI Education Videos" Discord thread. Drafts only; never publishes.
user-invocable: true
allowed-tools: Read, Write, Edit, Bash, Grep, Glob
deps: [utilities/notebooklm, marketing/create/video, utilities/api/google-drive-api, utilities/api/discord-api]
version: 0.3
last_updated: 2026-12-22
exportable: false
status: template (unscheduled until enabled)
---

# Weekly AI education video agent

Goal: launch a weekly series of short educational videos about AI apps: what each app does, how it works, and a quick real example, in plain language for viewers with no technical background.

## Canonical files

| Thing | Where |
|---|---|
| Ideas doc (source of truth) | https://docs.google.com/document/d/GOOGLE_FILE_ID/edit |
| Drive folder (YourProduct shared drive, 05 Content, Education Video Series) | https://drive.google.com/drive/folders/GOOGLE_FILE_ID |
| Vault mirrors and plan | `Efforts/Personal/Brand/Content Ideas/Education Videos/` (README, Ideas List, Beat Sheet notes, Weekly Channel Plan) |
| Task | `Efforts/Tasks/Active/Launch weekly AI education video series.md` |
| Discord thread | "Weekly AI Education Videos" under #chat; id written into the plist by `install.sh` |
| Schedule | `x_System/Assistant/launchagents/com.harness.education-video-weekly.plist` (template), installed by `install.sh` only after the owner says go |
| Proof-of-work gate | `x_System/Assistant/scripts/job-verify.d/education-video-weekly` (post starting "WEEKLY EDUCATION VIDEO" in the thread since the Monday slot), added by `install.sh` |

## P0 hard limits (every run)

- **Never publish, never post outside the series thread.** No YouTube, LinkedIn, X, blog, email or Slack. Anything public is staged as an Approve card with `discord-api/scripts/request_approval.py --no-wait` and goes out only on the owner's tap. There is no standing publish authorization.
- **Subscriptions only.** Video builds go through the router `video` lane (`task_type: video`). Any paid generation (Kling, Veo, Hailuo credits, any billed API) needs the paid generation preflight and the owner's OK first; never in the same run. The free route is stills from the image skill plus code-built motion, and the report must say when real motion was not possible.
- **Script rules.** Every narration script follows `marketing/create/video/reference/script-writing-system.md`, including the visual-first section and the pre-render checklist. Plain English: every term a non-technical viewer might not know gets a one-line explainer the first time.
- **No invented claims.** No customer names, numbers or results that are not public and sourced. YourProduct product claims follow the YourProduct claims handbook; any launch or availability claims must reflect current public status.
- **No em dashes** in any script, caption, note or post.
- **Never trigger a login, Keychain or Touch ID prompt.** Google reads go through `x_System/Scripts/gws-acct work`.

## Optional source check before scripting

For an idea requiring several public sources, follow `utilities/notebooklm/SKILL.md` and test Google AI Ultra for a cited explanation and one worked example when eligible. Supply only approved public references, not the ideas document or Drive folder. Verify claims against the original references. If unavailable, research from the originals. This is an input to the beat sheet, not a substitute for the scripted draft, actual demo, review or existing video pipeline. No schedule or publishing change.

## Steps (one run)

1. **Read the ideas doc** (Drive, `gws-acct work docs documents get`). Pick the first idea without a "Made:" status line. If none is left, write three new idea candidates under the doc's Ideas heading marked "Proposed by agent, Dec N" (topics: one AI app explained, how it works, one real example), pick the first, and say so in the report. Never skip the week.
2. **Beat sheet.** Reuse the vault beat sheet when one exists for the idea (e.g., `Beat Sheet - <Topic>.md`); otherwise write an 6 to 8 beat sheet in the same shape and save it next to the others.
3. **Script.** Write the narration script (60 to 120 seconds) from the beat sheet under the script-writing system. Run its pre-render checklist and record the result.
4. **Build the draft video** through `marketing/create/video` (pick the explainer recipe from `registry.json`; render locally or use that skill's handoff to another computer if one is labelled `render`). Run its QA gates. If a gate fails, fix and re-run once; if it still fails, the report leads with the failure.
5. **Save** the cut, script and beat sheet to the Drive folder in a subfolder named `NN - <title>` (NN = video number). Mark the idea in the ideas doc: "Made: draft <date>, <Drive link>". Refresh the vault Ideas List mirror.
6. **Report** one post to the series thread with ``notify.py` --channel-id <thread id> --job-output status`, first line `WEEKLY EDUCATION VIDEO: <title>`, then: the Drive link to the cut, the QA result in one line, the next idea in the queue, and one line for the owner ("Reply 'post it' to stage a public post, or tell me what to change"). Short lines, no paragraphs.
7. **Log and commit.** Daily log entry `## [education-video-weekly] h:mm AM/PM - <title>`; update the task note's Current state; commit only this run's paths with `[education-video-weekly]` and push.

## Install (after the owner says go)

`bash x_System/Skills/automations/education-video-weekly/install.sh` creates the thread under #chat, posts the welcome post, writes the thread id into the plist and verifier, adds the job to `router/job-scopes.json` as company video work, lints, copies the plist to `~/Library/LaunchAgents/`, loads it and prints the next Monday run. Run only on the computer designated to run this job. `--dry-run` prints every step without doing any of them.

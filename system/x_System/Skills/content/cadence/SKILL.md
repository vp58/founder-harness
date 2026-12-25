---
name: content/cadence
description: Posting cadence tracker and experiment manager. Use when the owner wants to view or update posting frequency, start a new cadence experiment, log results, or see which experiments are running. Manages the Google Sheet at https://docs.google.com/spreadsheets/d/GOOGLE_FILE_ID/edit
argument-hint: status | update [property] [channel] [freq] | experiment start | experiment result [id] | log [change]
user-invocable: true
allowed-tools: Read, Bash, Glob
version: 1.0
last_updated: 2026-04-05
exportable: true
---

# Skill: Content Posting Cadence & Experiments

Manages a single Google Sheet that tracks posting frequency across all properties and runs structured experiments to improve views, reach, and engagement by changing frequency, format, or content type.

**Sheet URL**: https://docs.google.com/spreadsheets/d/GOOGLE_FILE_ID/edit
**Sheet ID**: `GOOGLE_FILE_ID`
**GWS account**: personal (`~/.config/gws-personal`)

## Sheet Structure

### Tab 1: Cadence
Current state of posting frequency per property + channel.

| Column | Description |
|--------|-------------|
| Property | slug from registry.md (owner, company, ...) |
| Channel | linkedin, twitter, instagram, youtube, blog, tiktok |
| Format | post, carousel, thread, article, reel, long-form |
| Current Freq | e.g. "3x/week", "1x/day", "2x/month", "0" |
| Post Days | e.g. "Mon,Wed,Fri", "daily", blank if irregular |
| Active Experiment | Exp ID if this row is under test, else blank |
| Notes | context, rationale, blockers |
| Last Updated | YYYY-MM-DD of last change |
| Scheduled Tool | blotato, buffer, manual, or blank |

### Tab 2: Experiments
One row per experiment. Run time-boxed experiments (minimum 14 days) to test hypotheses.

| Column | Description |
|--------|-------------|
| Exp ID | EXP-NNN (auto-incremented) |
| Property | slug |
| Channel | channel name |
| Format | content format |
| Hypothesis | specific prediction: "Posting 5x/week instead of 3x/week will increase impressions by 20%+" |
| Baseline Freq | frequency before experiment |
| Test Freq | frequency being tested |
| Start Date | YYYY-MM-DD |
| End Date | YYYY-MM-DD (start + duration) |
| Status | planned, running, complete, cancelled |
| Primary Metric | impressions, views, followers-gained, engagement-rate, comments, reposts |
| Baseline Value | metric value before experiment (pull from analytics) |
| Test Value | metric value at end of experiment |
| Delta % | formula: =(M-L)/L*100 |
| Duration (days) | number of days |
| Winner | baseline, test, inconclusive |
| Decision | e.g. "adopt test freq", "revert to baseline", "run again longer" |
| Notes | observations, confounds, context |

### Tab 3: Log
Audit trail of all cadence changes and experiment transitions.

| Column | Description |
|--------|-------------|
| Date | YYYY-MM-DD |
| Property | slug |
| Channel | channel name |
| Action | change description |
| Reason | why the change was made |
| Exp ID | linked experiment if applicable |

## Operations

### `status`
Read the Cadence tab and display:
- Active rows per property
- Any experiments currently running (Status = "running")
- Rows where Current Freq = "0" flagged as inactive channels

Command:
```bash
x_System/Scripts/gws-acct personal sheets spreadsheets values get \
  --params '{"spreadsheetId": "GOOGLE_FILE_ID", "range": "Cadence!A:I"}'
```

### `update [property] [channel] [new_freq]`
Update the Current Freq cell for a specific property+channel row.

Steps:
1. Read Cadence tab to find the row
2. Update Current Freq, Post Days, Notes, Last Updated
3. Log the change to Tab 3

### `experiment start`
Start a new experiment. Prompt for:
- Property, Channel, Format
- Hypothesis (must be specific and measurable)
- Baseline freq + baseline metric value (pull from analytics if available)
- Test freq
- Duration in days (minimum 14)
- Primary metric

Steps:
1. Read Experiments tab to get next EXP-NNN ID
2. Write new row to Experiments tab with Status="running"
3. Update matching Cadence row: set Current Freq to test freq, Active Experiment to new ID
4. Log to Tab 3

### `experiment result [id]`
Record results for a completed experiment.

Steps:
1. Find experiment row by ID
2. Prompt for: test value, winner, decision
3. Update experiment row: Test Value, Delta %, Status="complete", Winner, Decision
4. Update Cadence row: if winner=test, keep Current Freq; if winner=baseline, revert; clear Active Experiment
5. Log to Tab 3
6. Suggest repurpose: "Want to run a follow-up experiment?"

### `experiment list`
Show all experiments with Status="running" or "planned".

### `log [free text]`
Append a manual entry to the Log tab.

## GWS Commands Reference

Read Cadence tab:
```bash
x_System/Scripts/gws-acct personal sheets spreadsheets values get \
  --params '{"spreadsheetId": "GOOGLE_FILE_ID", "range": "Cadence!A:I"}'
```

Append row to Experiments:
```bash
x_System/Scripts/gws-acct personal sheets spreadsheets values append \
  --params '{"spreadsheetId": "GOOGLE_FILE_ID", "range": "Experiments!A:R", "valueInputOption": "USER_ENTERED"}' \
  --json '{"values": [["EXP-001", "owner", "linkedin", "post", "...", ...]]}'
```

Update a specific cell:
```bash
x_System/Scripts/gws-acct personal sheets spreadsheets values update \
  --params '{"spreadsheetId": "GOOGLE_FILE_ID", "range": "Cadence!D2", "valueInputOption": "USER_ENTERED"}' \
  --json '{"values": [["5x/week"]]}'
```

## Experiment Design Guidelines

**Good hypothesis**: "Increasing LinkedIn post frequency from 3x to 5x/week for 14 days will increase average impressions per post by 15%+"
**Weak hypothesis**: "More posts = more views"

**Metrics to track by channel:**
- LinkedIn: impressions per post, followers gained, avg engagement rate
- Twitter/X: impressions per tweet, profile visits, follower gain
- YouTube: views per video, subscriber gain, avg watch time
- Instagram: reach per reel, follower gain, saves
- Blog: organic sessions, avg time on page

**Minimum experiment window**: 14 days (to account for algorithmic warm-up and day-of-week variance)
**Ideal window**: 28 days (full 4-week cycle)

**Confound watch**: big news events, algorithm changes, viral posts, product launches can skew results. Note these in the Notes column.

**After completing an experiment:**
- If winner=test: adopt and optionally run a follow-up to push further
- If inconclusive: increase duration or sample size before deciding
- If winner=baseline: document why and archive the hypothesis

## Integration

- `content/SKILL.md`: cadence status should inform `surface [property]` -- ideas in next-14-days should align with active posting slots
- `personal/daily-content-written/SKILL.md`: reads cadence to know what channels need content today
- `marketing/SKILL.md`: cadence data informs content creation priority
- Registry (`marketing/reference/registry.md`): valid property slugs come from here

[[Work]]

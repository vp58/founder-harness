---
name: personal-podcast
description: Turn any topic or source content into an audio episode with NotebookLM and publish it to the owner's Personal Podcast, a private RSS feed on pages.example that the owner subscribes to in Overcast.
user-invocable: true
allowed-tools: Read, Bash
deps: [utilities/notebooklm, utilities/api/teams-api]
argument-hint: "the topic or source to make a podcast about"
version: 1.5
last_updated: 2026-12-20
---

# Skill: Personal Podcast

Generate a podcast episode from whatever the owner points at (a topic, a set of notes, a file, a URL, their Morning Briefs) using NotebookLM, then publish it as a new episode on **The owner's Personal Podcast**, the private feed they listen to in Overcast.

## Triggers

Route here when the owner says any of:

- "create a podcast about X" / "make a podcast about X"
- "create a personal podcast about X" / "make me a personal podcast on X"
- "podcast this" (in a thread where the subject is clear)
- "add an episode to my personal podcast about X"
- any request to produce an audio episode for their own listening feed

If the subject is ambiguous ("podcast this" with no clear referent), ask one short clarifying question before generating.

## Feed facts (source of truth)

- Feed name: **The owner's Personal Podcast**
- Feed URL (subscribe/serve): https://pages.example/your-page/feed.xml
- Overcast one-tap subscribe (if you use Overcast): `overcast://x-callback-url/add?url=https%3A%2F%2Fpages.example%2Fyour-page%2Ffeed.xml`
- Site repo: `__HOME__/Websites/owner-pages/`
- Feed source file (edit this): `public/your-page/feed.xml`
- Episode audio dir: `public/your-page/` (mp3 files here; gitignored by the `public/your-page/*.mp3` rule, NEVER committed)
- Episode audio URL pattern: `https://pages.example/your-page/episode-<slug>.mp3`
- Privacy model: verify that the feed and all episode assets have access controls appropriate to their content. Keep the feed URL confidential.

## Dependencies

- `x_System/Skills/utilities/notebooklm/SKILL.md` - the NotebookLM CLI wrapper that generates the audio.
- `x_System/Skills/marketing/websites/owner-pages/` - the pages.example site + deploy conventions.
- `x_System/Scripts/get-secret.sh` - reads `cloudflare-api-token` from Keychain for the deploy.

## Ultra audio routing (manual and weekly)

Read `utilities/notebooklm/SKILL.md` before either path. Use the confirmed personal Google AI Ultra profile for eligible audio. Keep the episode's curated source isolated; a private feed does not authorize uploading restricted customer material. If the content is not cleared for that profile, hold it locally. Never move personal or mixed inputs to Workspace for extra quota. Check the original notebook for matching pending or completed audio before a retry. Keep the foreground wait, feed checks and publication gates.

## Workflow

### 1. Assemble the source

Gather what the episode is about into one local source (a Markdown file or a URL is easiest for NotebookLM):

- If the topic is vault content (e.g. Morning Briefs), collect it into a single Markdown file under `x_System/Attachments/` (binary and large assets always live there, never in git). Example precedent: `x_System/Attachments/morning-briefs-last-14-days.md`.
- If it is a URL or an existing file, use it directly.

### 1b. Research and context pass (SECOND PASS, mandatory for the weekly CEO update; recommended for any episode with people/orgs)

NotebookLM narrates whatever the source says, verbatim entities and all. If the raw source names a close contact by full name or an unfamiliar company, the audio will too, with zero idea who they are and no relationship to the owner. So before generating audio you MUST run a second pass over the assembled source that (a) resolves every entity against the owner's brain and (b) rewrites the source so the episode carries the right context and drops what they already know. Feed the REWRITTEN source to NotebookLM, never the raw bundle.

**P0 anti-pollution rule.** NotebookLM reads the top of the source FIRST and voices any framing text it finds there as the episode opening. So the curated file must contain ONLY the substantive content, in its rawest cleanest form, with NO conditions or meta text of any kind. Do NOT write an "Editorial contract", a "how to read this", a "this brief excludes / deliberately skips / does not list", a "the raw-source pass extracted..." note, a glossary dump, or any other preamble into the file. Every one of those becomes a "here is what this podcast is not" opening that burns the owner's minutes telling them things they already know. The curation is SILENT: you shape the content (drop their own activity from the data, name family by relationship, address them as "you", fix garbles) but you never announce the rules in the file. Any extra information you send to NotebookLM pollutes the podcast, so send only what they need to hear.

Procedure:

1. **Extract every proper noun and acronym** from the assembled source: people, companies, customers, deals, products/projects, places, tools/vendors, financial figures, and acronyms (409A, SOX, MCP, SSO, etc.).

2. **Resolve each entity against the vault**, in this priority order, and stop at the first authoritative hit:
   - `x_System/Assistant/USER.md` (family tree, personal relationships, close people). This is where mappings like "<name> = family member" live.
   - `Atlas/People/Work/` and `Atlas/People/Personal/` (person profiles), `Atlas/Companies/<name>.md` (company profiles).
   - `Efforts/` entity folders (YourCompany, YourProduct, Personal, etc.) for projects and internal context.
   - `x_System/Assistant/MEMORY.md` for locked facts and naming decisions.
   - `qmd` lexical search (`mcp__qmd__query` type:'lex') for anything still unresolved.
   - `product-brain` MCP (`search_brain`) for YourCompany internal people/customers/deals.
   - If an entity resolves nowhere and is not obviously external public context, treat the name as possibly voice/transcription-garbled (see the transcription-error table in the listener rules) and either reinterpret by nearest match or drop it, never invent a fact.

3. **Build an entity glossary**, one line each: `canonical name | what it is | relationship to the owner | one-line current context`.

4. **Rewrite the source into a curated brief** using the glossary, applying these rules:
   - Personal/known people become their relationship, not their name: a relative's full name -> their relationship (e.g. "your partner"); an outside advisor -> their role (e.g. "your outside counsel"); a named teammate stays named but gets a half-clause role tag on first mention ("<Name> on customer success").
   - External orgs (customers, partners, regulators, market players) keep their real name but get a half-clause of context on first mention ("CompanyA, the enterprise prospect we have an active pilot with").
   - **Drop, do not contextualize, anything that is the owner's own activity or personal admin** per the CEO-update rule below: their own travel schedule, personal errands and household admin, the searches/calls/negotiations they personally run, and their own directives. They lived it; it is not an update.
   - Address the listener as "you" throughout. The curated brief and the NotebookLM direction must speak TO the owner, never narrate a third-person documentary ABOUT them.
   - Fix obvious factual garbles found during resolution (one person named two ways, a misspelled org).
   - Write the curated brief to `x_System/Attachments/<basename>-curated.md` and use THAT path as the NotebookLM source. The file starts DIRECTLY with the actual content (the first real update or the first section heading). It has NO title-page framing, NO editorial-contract / how-to-read / excludes note, NO extraction summary, NO glossary block. If you built an entity glossary while resolving, keep it in your own working notes, not in the file NotebookLM reads.

5. **Keep the generation direction minimal and positive.** The `generate audio "<direction>"` argument is also read aloud/absorbed by NotebookLM, so it must NOT contain any "do not", "never", "skip", "exclude", "this is not" framing (that framing is exactly what leaks into the opening). Pass only a short positive tone/format hint, e.g. `deep dive into the key developments, energetic weekend-listen tone`. All the exclusion logic already happened silently when you curated the source; the direction does not restate it. Do not pass the glossary or the CEO-rule text as the direction.

Known limit: NotebookLM does not let us control the final script word-for-word, so this pass controls the INPUT and the DIRECTION, not the exact output. If exact-script control is ever required, see the alternatives note tracked in the origin thread (script-first TTS such as ElevenLabs text-to-dialogue). For now, a clean curated source plus a strong direction removes ~90 percent of the slips.

### 1c. Deal and customer deep-research enrichment (SECOND-PASS ADDON, mandatory whenever the content names a specific deal, customer, prospect, or account, or surfaces anything new, notable, or future-interesting worth going deeper on)

When the podcast talks about a specific deal or customer, do NOT just narrate the thin one-line the brief happened to contain. Go pull the real context from the live systems and fold the material facts into that section, so the episode carries what actually happened on the account. This pass runs AFTER 1b resolves entities and BEFORE NotebookLM generates. It is a content-enrichment pass, not a framing pass: it obeys the same P0 anti-pollution rule (silent, woven into the section as plain content, never announced).

**Which entities to enrich (use broad intelligence, never a fixed condition).** Do NOT gate enrichment on deal size, a dollar figure, or any single hardcoded rule. Read across the WHOLE source with judgment and ask: is there anything here that is new, notable, anomalous, or otherwise of particular interest, that breaks a past pattern and is worth going deeper on? This covers every named deal, customer, prospect, account, or company that is the subject of a section (an active opportunity, renewal, customer-execution item, churn or loss, expansion), but it is deliberately wider than that: a brand-new customer or account, a new idea, concept, direction, or campaign, an unexpected signal, or anything interesting for the FUTURE rather than for obvious revenue today (for example, a small YourProduct customer who happens to be an influencer is worth knowing more about even with no deal attached). Catch the novel and the future-interesting, not just the big-and-obvious-today. Skip only what is genuinely noise: a pure external market player named only as a signal (monday.com, ServiceNow, a competitor mentioned in passing) or anything that is the owner's own activity (already dropped in 1b).

**For each such entity, sweep the systems below and use ONLY what a real system actually returns this run:**

1. **Deal state (stage, amount, owner, movement, close date).** Pull current deal state from the CRM named in USER.md. If you use HubSpot, read deals with `python3 x_System/Skills/utilities/api/hubspot/scripts/hubspot_deals.py search --query "<account>"`. Always query the live CRM of record rather than a stale or archived mirror.
2. **Call recordings and transcripts.** Run the call-recordings sweep defined in `x_System/Skills/utilities/call-recordings/CALL_SOURCES.md`, filtered to the customer name, and obey its fail-closed rule (sweep every `confirmed` source, never fabricate a transcript). If you use Gong, find calls with `python3 x_System/Skills/utilities/api/gong-api/scripts/gong_calls.py calls --from <iso> --to <iso> --company "<name>"`, then read the `brief`, `keyPoints`, and `callOutcome` with `... extensive --from <iso> --to <iso> --company "<name>"`. Also sweep whichever other sources are configured for you (such as Attio recordings, HubSpot call summaries (`hs_call_summary`), Google Meet Gemini notes, or notetaker recaps like Otter, Fireflies, Fathom, Read.ai, or Circleback) exactly as that skill describes.
3. **HubSpot contacts + associated calls** (reachable, HTTP 200): search companies by name, list associated calls, read `hs_call_summary`. Use `x_System/Skills/utilities/api/hubspot/SKILL.md`; PAT `hubspot-private-app-token`, never the dead `hubspot-api-key`.
4. **Workplace communications (read-only, mandatory).** Search the customer name in both Slack and Microsoft Teams over the same time window. In Slack, active deals usually have a dedicated `#opp-<customer>` channel, plus mentions in `#solutions-engineering`, `#gong-sales`, and `#sales-calendar`. In Teams, list joined teams and channels, read matching channel messages and chats with `utilities/api/teams-api`, and include replies where relevant. Teams MUST use the verified YourCompany tenant `00000000-0000-4000-8000-218408146937`, Graph CLI client `14d82eec-204b-4c2f-b7e8-296a70dab67e`, and refresh account `ms-graph-refresh-token-yourcompany`. Never post to either system. Record Slack and Teams coverage independently; one source failing must not discard the other's results.
5. **Meetings.** The calendar event for the account gives attendees, organizer, and the HubSpot deal link (older events may carry an SFDC link, which is historical; available from `#sales-calendar` in Slack or the Google Calendar API).
6. **Attio company/people profile** and **`product-brain`** (`search_brain`) for internal YourCompany context on the account (customer vs prospect status, history, owner).

**Then WEAVE the material facts into that entity's section as plain content**, in the same silent, second-person, content-only voice 1b requires. Add the real deal figures, the specific blocker, the buyer stakeholders by name and role, the timeline or deadline, and any commercial nuance (payment terms, funding, competing vendor). NEVER announce the research: do not write "I pulled the Gong call", "additional context", "research shows", "per HubSpot", or a sources line. Keep every citation (call URL, Slack permalink, SFDC id) in your OWN working notes, never in the file NotebookLM reads. Any such meta-line becomes exactly the pollution the anti-pollution rule forbids.

**Fail closed, zero fabrication (P0).** Include ONLY facts a real system returned this run. If your configured CRM, call, chat, and analytics systems have nothing on the entity, leave the brief's original line as-is and add nothing. Never invent a call, a quote, a deal amount, a stakeholder, or a date. A wrong customer or deal fact in the podcast is worse than a thin one, because the owner acts on what they hear.

**Depth default.** 2 to 4 sentences of material context per enriched item, drawn from the single richest call plus the current state. Do not transcribe the call or balloon the episode. Do not cap by deal size or any fixed threshold: the broad intelligence scan above decides what earns a place, so a small but novel or future-interesting account earns its few sentences the same as a large deal.

**Made-up example, showing the style only (an invented bakery chain, not a real customer):**

- Before (the thin brief line): "Example Bakery moved to Trial, with one open question about its store list."
- After (enriched, woven, content-only): "Example Bakery, a made-up chain of twelve shops, is in Trial. On Tuesday's call the head of stores asked for one opening checklist that every shop shares. The team showed a sample and the shop managers liked the photo step. One question is open: the store list sits in an old spreadsheet, and the head of stores is sending a clean copy on Friday."

In a real episode, every fact in the "after" comes from a live system in that run: the call summary, the deal's chat channel and the CRM record. Note it reads as clean content: no "I researched", no glossary, no sources line.

### 2. Generate the audio with NotebookLM

Read `utilities/notebooklm/SKILL.md` first, then:

```bash
notebooklm status
notebooklm create "Personal Podcast: <short subject>" --json          # -> NOTEBOOK_ID
notebooklm source add "<path-or-url>" --notebook NOTEBOOK_ID --json    # -> SOURCE_ID
notebooklm source wait SOURCE_ID -n NOTEBOOK_ID --json
notebooklm generate audio "<direction, e.g. deep dive covering the key themes>" \
  --notebook NOTEBOOK_ID --format deep-dive --length long --wait --json   # -> ARTIFACT_ID
notebooklm download audio "__HOME__/Websites/owner-pages/public/your-page/episode-<slug>.mp3" \
  -n NOTEBOOK_ID -a ARTIFACT_ID
```

Notes:
- `<slug>` should be short and descriptive, unique per episode (e.g. a date range `2026-07-06-to-07-13` or a topic slug). It must match what you write into the feed enclosure.
- `--format` options: `deep-dive` (default choice), `brief`, `critique`, `debate`. Pick to fit the ask.
- Audio generation is long-running; keep `--wait`.
- NotebookLM titles the episode itself; capture that title from the `--json` output for the feed `<title>`.
- Compress if oversized: keep episodes at mono ~32-48kbps mp3 to stay small (the reference 40-min episode is 9.3MB). Overcast streams fine at that bitrate.

### 2b. Generate the episode artwork (mandatory, every episode)

Every episode gets its own square cover image in the owner's **owner-blog** house style (their blog's signature look). This is a hard step, not optional.

- Style source of truth: `x_System/Skills/marketing/websites/owner-blog/image-generation/SKILL.md`. Aesthetic: chunky, friendly, toy-like 3D sculptural figurine/scene in a single matte orange `#EF6655` (deeper orange for shadows/grooves, lighter for raised surfaces) on a pure white `#FFFFFF` background, no text, no environment. Not a cartoon, a physical resin/vinyl designer toy (Kidrobot, BE@RBRICK). Pick a charming, metaphorical subject that fits the episode's theme, not a literal boring object (see that skill's Creative Subject Selection and Kill List).
- Difference from the blog: podcast covers are **1:1 perfect square** (not 16:9). Single centered subject, generous white margin on all four sides, subject occupies no more than ~70 percent of the frame.
- Render through the canonical image generator only (`marketing/create/image/SKILL.md`, script `marketing/create/image/scripts/image_provider.py`). It owns model selection, the daisy chain, credentials, pacing and retries. Request the native square size `1536x1536` (fall back to `1024x1024`). Save to `public/your-page/cover-<slug>.png` (same `<slug>` as the mp3).
- QA before using: file exists and non-zero, image is actually square (`width == height`), corners near-white, visibly on-brand orange. Regenerate on failure, never post-process pixels.
- Cover URL pattern: `https://pages.example/your-page/cover-<slug>.png`.

Reference render (adapt the subject/prompt per episode). All generation goes through the canonical image generator; never call an image API directly from this skill.

```bash
python3 __HARNESS_HOME__/x_System/Skills/marketing/create/image/scripts/image_provider.py \
  --size 1536x1536 \
  --output "__HOME__/Websites/owner-pages/public/your-page/cover-<slug>.png" \
  --prompt "Create a minimal abstract editorial illustration. 1:1 square aspect ratio. Subject: <charming metaphorical subject for this episode>. Style and palette: <use your brand colors and visual style from USER.md, or a clean minimal editorial style>. Composition: 1:1 square, single centered subject, clean uncluttered background matching your brand palette, no text, subject occupies no more than 70 percent of frame, generous margin on all four sides, nothing touches any edge. Rendering: clean studio lighting, soft shadows on the object only."
```

The provider handles model selection, the daisy chain, keys, pacing and retries. If `1536x1536` is rejected, rerun with `--size 1024x1024`; do not add retry logic here.

### 3. Add the episode to the feed

Edit `public/your-page/feed.xml` and add a NEW `<item>` block inside `<channel>` (newest item first is fine). Fill every field:

```xml
    <item>
      <title><![CDATA[<episode title, e.g. NotebookLM's title>]]></title>
      <description><![CDATA[<one-line summary of the episode>]]></description>
      <itunes:summary><![CDATA[<same one-line summary>]]></itunes:summary>
      <itunes:author>the owner</itunes:author>
      <enclosure url="https://pages.example/your-page/episode-<slug>.mp3" length="<mp3-bytes>" type="audio/mpeg"/>
      <itunes:image href="https://pages.example/your-page/cover-<slug>.png"/>
      <guid isPermaLink="false">owner-pages-private-podcast-<slug></guid>
      <pubDate><RFC-822 date, e.g. Sun, 13 Jul 2026 09:00:00 -0400></pubDate>
      <itunes:duration><MM:SS or HH:MM:SS></itunes:duration>
      <itunes:explicit>false</itunes:explicit>
    </item>
```

- `length` must be the real byte size: `wc -c < public/your-page/episode-<slug>.mp3`.
- Every item MUST carry its own `<itunes:image href=".../cover-<slug>.png"/>` (the per-episode artwork from step 2b). Also update the channel-level `<itunes:image>` and `<image>` blocks to the newest episode's cover so the feed thumbnail stays current.
- `guid` must be unique and stable per episode. Never reuse a guid.
- Do NOT change the channel `<title>` (it is `the owner's Personal Podcast`) or the channel identity when adding an episode.

### 4. Deploy

Deploy the whole site the ONLY supported way (do not run astro build + wrangler by hand):

```bash
cd __HOME__/Websites/owner-pages
export CLOUDFLARE_ACCOUNT_ID=YOUR_CLOUDFLARE_ACCOUNT_ID
export CLOUDFLARE_API_TOKEN="$(__HARNESS_HOME__/x_System/Scripts/get-secret.sh cloudflare-api-token)"
./deploy.sh
```

`deploy.sh` runs astro build (which copies `public/` into `dist/`), regenerates standalone pages, deploys via wrangler to Cloudflare Pages project `owner-pages`, and verifies critical URLs. The mp3 in `public/your-page/` ships as a static asset; it is gitignored so it never enters the repo.

### 5. Verify at the end asset (mandatory, P0)

Do not report success until the live feed and the live audio both check out:

```bash
# New item present in the served feed (retry a few times for propagation)
curl -s https://pages.example/your-page/feed.xml | grep -A2 "episode-<slug>.mp3"
# Audio reachable
curl -s -o /dev/null -w '%{http_code} %{content_type}\n' \
  https://pages.example/your-page/episode-<slug>.mp3     # expect 200 audio/mpeg
```

### 6. Report to the owner

Give them: the episode title + duration, and the feed link `https://pages.example/your-page/feed.xml` (plus the Overcast one-tap link if they are on their phone). The new episode auto-appears in Overcast on the feed's next refresh.

## Weekly Cron Workflow (automated Friday episode)

A launchd cron produces one episode per week automatically: a digest of the owner's last seven Daily Briefs plus the morning-brief run logs.

**Cron facts (source of truth):**
- Label: `com.harness.weekly-podcast`
- Plist: `~/Library/LaunchAgents/com.harness.weekly-podcast.plist`
- Schedule: every Friday 20:00 (8pm) US Eastern local time (launchd `Weekday 5`, `Hour 20`). Fires in the machine's local timezone, so it shifts with DST automatically.
- Wrapper: `x_System/Assistant/scripts/run-cron.sh weekly-podcast "<prompt>"`. This is the same agent-agnostic wrapper the other content crons use. Cron jobs run Claude Code (`claude -p`) first and fall back to Codex (`codex exec`) on Claude rate limits. Logging, locking, timeout, and Discord `#errors` alerting are all handled by the wrapper.
- Logs: `x_System/Assistant/logs/weekly-podcast.log` and `weekly-podcast-error.log`.
- Timeout: `JOB_TIMEOUT_SECS=7200` (2h) in the plist, because NotebookLM audio generation is long-running.

**What the cron does each run (this is the workflow the agent follows):**

1. Compute the 7-day window: today minus 6 days through today, inclusive (Saturday through Friday when it fires on Friday). Derive a unique episode slug and a human-readable date range.
2. Assemble the source bundle into one Markdown file under `x_System/Attachments/weekly-podcast-<slug>.md` (Attachments is a symlink to iCloud, so pass `--follow-symlinks` when adding it to NotebookLM). The bundle has two parts:
   - Part 1, the Daily Briefs themselves: concatenate `Inbox/Daily Briefs/Daily Brief <each date in window>.md` (skip any missing date).
   - Part 2, the morning-brief run logs: append a tail of `x_System/Assistant/logs/morning-pulse.log` (the run stdout, ~120KB tail). Do NOT include `morning-pulse-error.log` (it is tens of MB of stderr noise and too large for NotebookLM).

   **CEO-update curation rule (P0 editorial).** This podcast is the owner's private weekly CEO update, consumed only by them. It must NOT recap things they obviously already know or did themselves, because they lived it and do not need it told back to them. Concrete example: if an episode spends a long section recapping a vendor or agency search the CEO is personally running, they are running that search and those calls and already know its scope; that is not new information and must be excluded. Same logic applies to any other search, vendor evaluation, deal negotiation, hire, or conversation they personally are conducting. Its purpose is to tell them what is going on in the rest of the organization OUTSIDE their own activity, things they have NOT already seen. When curating the bundle, strip or heavily de-emphasize the owner's own activities and keep: team and org activity, automated-system activity (what the crons, agents, and pipelines did), things awaiting their action or decision, and external events (market, customers, competitors, inbound). The curator may draw on anything in the vault to enrich the org-wide picture, not just the briefs.
2b. **Run the research and context pass from step 1b above (mandatory).** Extract every proper noun and acronym from the assembled bundle, resolve each against USER.md, Atlas/People, Atlas/Companies, Efforts, MEMORY.md, qmd (if configured), and any product knowledge base you use, build the entity glossary (in your working notes only), then rewrite the bundle into `x_System/Attachments/weekly-podcast-<slug>-curated.md`: family by relationship (e.g. a relative's full name -> their relationship), external orgs named with a half-clause of context, the owner's own activity and personal admin dropped, second-person "you" throughout, garbles fixed. This prevents episodes from introducing a close family member like a stranger or narrating the owner's own travel and personal admin back to them. **The curated file must START DIRECTLY with the actual content and contain ONLY that content: no "Editorial contract", no "how to read this", no "this brief excludes / deliberately skips / does not list", no "raw-source pass extracted" note, no glossary block, no title-page framing (see the P0 anti-pollution rule in step 1b).** Any such preamble causes NotebookLM to open the episode by telling the owner what the podcast is not; the curation must be silent. Feed the `-curated.md` file to NotebookLM in step 3, NOT the raw bundle.
2c. **Run the deal and customer deep-research enrichment from step 1c above (mandatory).** Select what to enrich with broad intelligence, not a fixed condition: scan the whole curated bundle for anything new, notable, anomalous, or future-interesting that breaks a past pattern (a new customer, account, idea, direction, or campaign, or a small-but-interesting signal like an influencer customer with no deal attached), not just deals above a size threshold. Then for each such item (including every named deal, customer, prospect, or account with an active opportunity, renewal, customer-execution item, loss, or expansion) pull the live context and weave the material facts into that section as clean content: deal state from the CRM named in USER.md, call context from your configured call-recording sources (for example Gong via `gong_calls.py ... --company "<name>"` for `brief`/`keyPoints`/`callOutcome`, or whichever call summaries, meeting notes, and notetaker recaps you use), relevant internal chat channels (read-only, e.g. Slack if you use it), calendar events, and any product knowledge base or secondary CRM you use. Fold in the real deal figures, the specific blocker, the buyer stakeholders by name and role, and the deadline, silently and in the second person, with citations kept only in your working notes. FAIL CLOSED: include only what a real system returned this run; never invent a call, quote, figure, stakeholder, or date. This is what turns a thin one-line ("CompanyA in negotiation, ERP integration blocking") into the real account context (the packaging options discussed, the month-end partner funding deadline, and the specific API-key blocker).
3. Generate the audio with NotebookLM using the same commands as the on-demand workflow above: `create` a notebook, `source add --follow-symlinks`, `source wait`, then `generate audio "<direction>" --format deep-dive --length long --wait --json`, then `download audio` to `__HOME__/Websites/owner-pages/public/your-page/episode-<slug>.mp3`. Because you already curated the source silently in step 2b, the source itself is clean, so the generation direction must be MINIMAL and POSITIVE. Do NOT restate the CEO-update rule, and do NOT put any "do not / never / skip / exclude / this is not" framing in the direction: NotebookLM voices that framing as a "here is what this podcast is not" opening. Pass only a short positive hint, e.g.: `A deep dive into the key developments of the week, conversational, energetic, weekend-listen tone.` Nothing else. Compress the downloaded mp3 to mono ~32kbps with ffmpeg if it exceeds ~15MB (NotebookLM downloads can be ~256kbps and 80MB+).
4. Generate the episode artwork exactly as in step 2b of the on-demand workflow above: a 1:1 square cover matching your brand style (or a clean minimal editorial illustration), subject chosen metaphorically from the week's dominant theme, rendered via gpt-image-2 at `1536x1536`, saved to `public/your-page/cover-<slug>.png`. QA it is square and on-brand before use.
5. Add a new `<item>` to `public/your-page/feed.xml` titled `Weekly Brief: <human range>` (use NotebookLM's own generated title in the description). Fill `enclosure` url + real byte `length` (`wc -c`), `<itunes:image href=".../cover-<slug>.png"/>`, a unique stable `guid` `owner-pages-private-podcast-<slug>`, `pubDate` (RFC-822, the run time), and `itunes:duration`. Also point the channel-level `<itunes:image>`/`<image>` at this newest cover.
6. Deploy via `cd __HOME__/Websites/owner-pages && export CLOUDFLARE_ACCOUNT_ID=YOUR_CLOUDFLARE_ACCOUNT_ID && export CLOUDFLARE_API_TOKEN="$(__HARNESS_HOME__/x_System/Scripts/get-secret.sh cloudflare-api-token)" && ./deploy.sh`.
7. Verify at the end asset: `curl` the feed XML (expect the new slug present), the mp3 URL (HTTP 200, audio/mpeg), AND the `cover-<slug>.png` URL (HTTP 200, image/png, non-trivial size; retry once for edge propagation). Only then is the run a success.
8. On any failure, post a short status to the owner's channel (the podcast thread) via `x_System/Scripts/notify.py` rather than dying silently. The run-cron.sh wrapper also alerts `#errors` on a hard failure.

The mp3 stays in `public/your-page/` which is gitignored (`public/your-page/*.mp3`), so it never enters git. The `cover-<slug>.png` files ship as static assets from `public/` too; they are small, not gitignored, and MUST be committed and pushed to the owner-pages repo (publish_episode.py does this for the cover and feed.xml before deploying). An uncommitted cover only exists in one checkout, so any deploy from another worktree or checkout ships a feed pointing at a 404 cover. deploy.sh refuses to ship a feed whose referenced covers are missing from dist/, and verifies every live cover returns 200 after deploy.

## Rules

- Never change the channel title away from "the owner's Personal Podcast" when publishing an episode.
- Never share or index the feed URL publicly; it is a private unlisted feed.
- mp3 (and any audio/video/binary) lives in `public/your-page/` and `x_System/Attachments/`, NEVER committed to git.
- Every episode needs a unique, stable `guid` and a correct `length` byte count.
- Every episode needs its own 1:1 square owner-blog orange cover at `cover-<slug>.png`, referenced via `<itunes:image href>` on the item and mirrored to the channel-level image. No episode ships without artwork.
- Verify the served feed + audio + cover image all return 200 before telling the owner it is live. Reading the local file is not proof.
- **P0 BLOCK UNTIL PUBLISHED.** NotebookLM audio generation is long-running. You MUST block on it in the foreground: kick off `generate audio`, then poll `notebooklm artifact list -n <NB> --json` (or `artifact wait`) in a loop until the audio artifact status is `completed`, then download, update the feed, deploy, and verify the LIVE feed shows the new item with its mp3 at HTTP 200. You are FORBIDDEN from ending the run while the audio artifact is still `pending`, or before the live feed actually carries the new episode. Never say "standing by", "will post when done", or "generating in the background" and then exit, because doing so silently drops the episode before anything publishes. If generation truly does not finish in the timeout, that is a FAILURE: notify the owner (and your error channel, if configured), and never exit as if it succeeded.
- **Append-only feed (P0).** Never write or deploy a `feed.xml` with FEWER `<item>` blocks than the currently live feed. A new episode is ADDED to the existing catalogue, never a republish that drops back-catalogue items. Before deploying, sanity-check the live item count (`curl -s <feed> | grep -c '<item>'`) and confirm your new file has at least that many plus one.
- Feed NotebookLM ONLY the clean curated content. The curated source file and the generation direction must carry NO framing, editorial contract, "what this excludes / is not" preamble, extraction summary, glossary, or "do not / never / skip" instruction. Curation is silent: shape the content, never announce the rules. Any extra text pollutes the opening of the episode.
- Select what to enrich with broad intelligence, never a fixed condition: scan the whole source for anything new, notable, anomalous, or future-interesting that breaks a past pattern (new customers, accounts, ideas, directions, campaigns, a small influencer customer with no deal attached), not just deals above a size threshold. Then ENRICH each with live deep research (step 1c/2c) woven in as clean content: real deal state, call context, blockers, buyer stakeholders, deadlines, pulled from your configured CRM, call-recording, chat, calendar, and knowledge-base sources. Enrichment is content, never meta-commentary; keep citations in working notes only. Fail closed and never fabricate a fact.
- **Provisioning gaps (enrichment).** Check which CRM, call-recording, chat, and analytics sources are configured and what account scopes are authorized. Use email recaps where direct API access is unavailable.

- Deploy only via `./deploy.sh`.

## Fail-safes (so the podcast never silently disappears)

The weekly generation is fragile at exactly one point: the long NotebookLM audio job. If a run dies or exits mid-generation, the episode never publishes and the feed goes stale, which is how the whole podcast can look "gone" in your podcast app (podcast apps only show what the feed serves). The failure mode is an LLM worker exiting while NotebookLM audio is still pending. FOUR independent safety nets guard against this, and the mechanical publish is a deterministic script with NO LLM in the loop:

1. **Deterministic publisher `publish_episode.py`** (`x_System/Assistant/scripts/podcast/publish_episode.py`). This is the mechanical tail (audio gen -> transcode -> feed append-only -> deploy -> verify live -> post link), decoupled from the fragile creative LLM step. It BLOCKS on NotebookLM in the foreground with retries, is idempotent and resumable (skips generation if the mp3 already exists, skips feed insertion if the guid is already present), enforces append-only feed safety, verifies the live feed + mp3 + cover all return HTTP 200, and on success AUTO-POSTS the published link to the podcast the owner's channel so the owner never has to chase it. The weekly cron now calls it as its mandatory finisher. Run by hand to publish/recover any week: `python3 x_System/Assistant/scripts/podcast/publish_episode.py --slug <slug> --title "Weekly Brief: <range>" --alert-on-fail` (the curated brief and cover for that slug must already exist).

2. **Self-healing monitor `podcast_selfheal.py`** (`com.harness.podcast-selfheal`, runs every 3 hours). It fetches the LIVE feed, computes staleness, and if a weekly episode is missing it AUTO-RECOVERS instead of just alerting: if the curated brief for the missing week already exists (the usual orphan-exit case) it runs `publish_episode.py` deterministically with NO LLM until the episode is live; if the brief is missing (the creative step itself never ran) it kickstarts the weekly LLM cron to regenerate, and only escalates to Discord after repeated failure. This is the loop that would have auto-recovered both incidents with zero human involvement. State: `podcast_selfheal.state.json`.

3. **Block-until-published rule** (Rules section + the `com.harness.weekly-podcast` cron prompt): the run may not exit while audio is pending or before the live feed shows the new item, and it must call `publish_episode.py` as its finisher. Closes the orphan-exit root cause directly.

4. **Independent daily feed healthcheck** (`com.harness.podcast-healthcheck`, runs 09:30 and 21:00 local; the 21:00 run is one hour after the Friday generation so a same-night failure is caught within the hour). Script: `x_System/Assistant/scripts/healthcheck/podcast-feed-healthcheck.py`. It fetches the LIVE feed and asserts: HTTP 200, valid non-empty RSS, item count not below a persisted high-water baseline (catches a deploy that drops the catalogue), every enclosure mp3 and every cover resolve HTTP 200, and the newest episode is not older than 8 days (catches a missed weekly run). On any failure it posts to the podcast thread AND `#errors` and exits non-zero.

QA suite: `x_System/Assistant/scripts/podcast/test_podcast_pipeline.py` (17 tests) covers append-only feed, idempotent re-insert, slug/date math, staleness detection, resume-skips-existing-mp3, missing-brief hard error, empty-mp3 rejection, live-verification requiring feed+mp3+cover all 200, duration formatting, and the deploy/healthcheck static guards. Run: `python3 x_System/Assistant/scripts/podcast/test_podcast_pipeline.py`.

If the healthcheck or self-heal ever reports "newest episode is N days old", a weekly run failed to publish. The self-heal monitor will normally already be recovering it. To force it now: `python3 x_System/Assistant/scripts/podcast/podcast_selfheal.py` (curated brief usually already at `x_System/Attachments/weekly-podcast-<slug>-curated.md`, cover at `public/<private-podcast-dir>/cover-<slug>.png`, so only audio + feed + deploy remain).

## Error Handling

| Failure Mode | Detection | Recovery |
|-------------|-----------|----------|
| NotebookLM auth expired | `notebooklm status` auth error | Hold; follow the credential-access and NotebookLM checks before resuming. |
| Audio gen timeout | `generate audio --wait` times out | Poll the existing request first with `notebooklm artifact list -n NOTEBOOK_ID --json` |
| Cloudflare token missing | get-secret returns empty | Re-check Keychain `cloudflare-api-token`; do not proceed without it |
| Feed item not live after deploy | curl grep misses the slug | Wait and retry (propagation), confirm the edit is in `public/`, redeploy |
| Audio 404 | curl returns non-200 | Confirm mp3 is in `public/<private-podcast-dir>/` and the enclosure URL slug matches the filename, redeploy |

## Related

- [[NotebookLM]] - audio generation engine


## Active-agent contract

Loads `x_System/Skills/thinking/proactive-skill-design/SKILL.md` first. Applies to `weekly-podcast` (`routine_type: goal_driven`).

- **Outcome:** Deliver one verified, high-signal weekly personal audio briefing every Friday evening covering the canonical Saturday-to-Friday week with zero duplicate or pending-audio exits. **Owner role:** CEO (personal). **Primary measure:** Weekly episode published and live-verified on the feed before Saturday morning with full 7-day brief coverage. **Review horizon:** 14 days. **Harm if stalled:** the owner misses their weekly audio synthesis or receives an incomplete or duplicate episode.
- **Move:** Check the live feed first (exit with one line if already published), assemble the canonical 7-day source bundle, generate and live-verify the episode through publish_episode.py.
- **Experiment:** When testing episode pacing, segment ordering, or script depth with uncertain listener completion, log one bounded experiment in state/experiments.jsonl (never publish private secrets outside the private feed). Required fields: `hypothesis`, `baseline`, `changed_variable`, `primary_measure`, `guardrail_measure`, `review_date_or_min_sample`, `stop_rule`, and `result_and_next_decision`.
- **Learning:** Before each run, read state/active-agent-learning.jsonl and replies in the owner's channel since the last run. Mark prior moves `used`, `ignored`, `corrected`, `successful`, `failed`, or `still_running`. Apply direct corrections immediately; update playbook rules after two repeated results.
- **Discovery:** Collect the 7 Daily Briefs, morning-brief logs, and weekly highlights across up to 3 rounds so major threads are never omitted.
- **Output:** Confirm live-verified episode publication (or report concrete failure) in the owner's channel;.

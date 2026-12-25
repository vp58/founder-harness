# Weekly Press Release Cycle

Run by the LaunchAgent `com.harness.press-release-weekly`, every Monday 09:00, via `x_System/Assistant/scripts/run-cron.sh`. Proof of work is `x_System/Assistant/scripts/check-press-release-weekly.sh`, which reads the actual Discord thread and fails the run if nothing landed.

Output surface: the owner's channel (the designated press release status thread). Failures go to `#errors` automatically via run-cron.sh.

## Hard boundary (P0)

**This job never submits and never pays.** It proposes and reports only. Any actual submission is a separate human-approved run of the main `press-release` SKILL.md, on Claude (never Codex), through the Discord approval gate, because it involves a paid irreversible publish. If this job ever finds itself about to open a wire checkout, it is malfunctioning: stop and post to the thread instead.

Paid distribution requires a separate spending decision. Compare annual costs across available plans using the expected publication cadence. Allow for the wire service's current review turnaround when planning publication.

## Half one: five press release ideas

Reuse the existing idea engine rather than writing a new one. Load and follow `x_System/Skills/personal/content-idea-generation/SKILL.md` (mining steps and quality playbook), then apply the press release filter below. Do not duplicate that skill's logic here.

**Press release shape filter.** A release requires genuine news. Only these qualify:

1. A launch or general availability.
2. A new product capability shipped.
3. A partnership or integration.
4. A company milestone (funding, customer count, certification, hire).
5. Data we can publish (original research, aggregate product data).
6. A named customer outcome, with the customer's consent on record.

Explicitly disqualified: opinion pieces, how-to content, thought leadership, trend commentary, roundups, anything that would be a blog post.

**Grounding rule.** Every idea must point at something that actually happened or is committed to happen, with the evidence named (the shipped feature, the signed partner, the dated milestone, the dataset). Never invent news, never soften a maybe into a fact.

**Honest empty week.** If there is no real news this week, say so plainly as the headline of the post, then propose the strongest available angle and what would have to be true to make it a release. An honest "no release this week" is a correct output, not a failure.

**Current-year awards only.** An award, shortlist, FrontRunners placement, badge or ranking qualifies as a release hook only if its edition year is the current calendar year (in 2026, a 2026 edition). Any 2025 or earlier award is excluded, even when it is still the current edition the review site serves and even when YourCompany is verifiably on it. Before showing any idea list, after the dedupe below: verify each award hook live at its source, read the edition year (page title, "Date published", or the FrontRunners report date), and drop any idea whose only hook is an award from a prior year. List those drops by name with the reason "prior-year award", same as duplicates. In the award inventory, mark prior-year entries EXCLUDED with the date; never delete them. A release already drafted on a prior-year award is held, never submitted. Apply this rule even when the draft is already complete.

**Already-covered dedupe (P0, mandatory).** Never show an idea whose topic has already gone out as a release. Before ranking or posting any idea list, run this check:

1. Pull every release already sent or published, from all three sources every time:
   - PR Newswire / EIN submission history: the live wire dashboard plus every sentinel file in `state/submissions/`.
   - The vault record of truth, `Efforts/YourCompany/Marketing/Press Release Log.md`, and every Google Doc in the Press Releases Drive folder (`GOOGLE_FILE_ID`), including a release that was written or submitted but later held, killed, or superseded. A held or superseded release is still a release that already ran that topic; do not re-propose its subject just because it never shipped live.
   - Any live newsroom or press page on company.example and on the YourProduct site.
2. Build the covered-topics list from that pull: one line per past release with its headline, its topic, and its date.
3. For each candidate idea, run a judge-based comparison against every covered topic (per memory `feedback_no_rule_bandages_judge_based_outbound_gates`: no keyword or exact-string match). Ask: does this idea cover the same underlying subject, angle, or award/claim as a past release, even if the headline wording differs? Match on topic, not phrasing. Two ideas about the MCP server launch are the same topic even with different headlines; a SOC 2 release and an ISO 27001 release are different topics even though both are certifications.
4. Drop any idea that matches. Do not silently drop it: list what was removed, naming the matching past release and its date, right in the post, so the owner can see the exclusion working rather than just a shorter list.
5. Only after that filter runs does the shape filter and ranking below apply.

This step is mandatory on every idea list this skill produces, not just the Monday cron: a manual "give me ideas" request goes through the same pull and judge comparison first.

Post five ideas, ranked, each with: the news hook, the evidence it is grounded in, the target audience or industry, and a one-line reason it clears the shape filter, and the excluded-as-duplicate list from step 4 above.

## Half two: report on the previous release

For the most recent submitted release in `Efforts/YourCompany/Marketing/Press Release Log.md`:

1. Check publication status at the wire dashboard.
2. If published, capture the live URL and **load it** to confirm HTTP 200 and a real render. The dashboard saying published is not proof; the page is.
3. Record the live URL in the Press Release Log.
4. Search for pickups and syndication: the exact headline in quotes on Google and Bing, Google News, and the company name plus the announcement term. Count distinct domains, name the notable ones.
5. Report what it actually achieved: where it landed, what it did not reach, and whether that justifies the cost of another release.

**First target:** The latest submission awaiting publication. This job owns verification when no other watcher is assigned. Until it publishes, report the current review status and say so; do not assert it published without loading the page.

## Reporting

The post MUST begin with the exact line `WEEKLY PRESS RELEASE <date>`. The proof-of-work gate greps the live thread for that marker, so a post without it is scored a failed run. Other bots may post in the same thread, so freshness alone cannot prove this job ran.

Post one message to the Discord thread with both halves. Terse. Lead with whether last week's release published and whether there is real news this week. No em dashes. If the post would exceed 1800 characters, split it.

---

## Production lanes

Ideation alone is not a cadence. Example schedule: Monday pick, Tuesday write, Wednesday approve and submit, following Monday verify. These lanes are what the Monday post feeds into.

**Example cadence: every two weeks.** Submit a release every second week when there is genuine news. The lanes and their days are unchanged; the cycle simply runs on alternate weeks. A skip cycle is still legal when nothing clears the shape filter, but it is the exception. When skipping, the Monday post must name what would have to be true to run.

**The Monday ideation cron stays WEEKLY.** `com.harness.press-release-weekly` is not rescheduled. Ideas every Monday are useful even in an off week, and half two (the verify and pickup report) needs to run weekly regardless. In an off week the post still lands; it simply does not expect a pick.

**Optional second product track.** Confirm that the product is cleared for public promotion before picking or drafting an idea. For two biweekly tracks, offset the same four lanes by one week so the brands alternate. Neither brand runs weekly on its own.

**Product press clearance.** Check the current authorization before proceeding. Record the scope of any authorization in the internal approval log. Once promotion is cleared, ideas may be picked and drafted. Approval of the exact release and every payment gate still apply.

### SKIP CHECK (run first, every lane)

Before the PICK, WRITE or SUBMIT lane does anything, run:

```
python3 x_System/Skills/marketing/press-release/scripts/check_skip.py
```

`SKIP <week> <reason>` means the production lanes are off for that ISO week: no pick is expected, nothing is written, nothing is submitted. Do not resurrect a pick from a skipped week later in the week. `RUN <week>` means proceed as normal.

Skips are recorded in `state/skip-weeks.json`, keyed on ISO week, so each one expires by itself when the calendar moves on. Nothing about a skip touches the LaunchAgent. `com.harness.press-release-weekly` stays loaded and still posts every Monday with its `WEEKLY PRESS RELEASE` marker, because the proof-of-work gate fails the run and alerts `#errors` if that post does not land. In a skipped week the Monday post is still correct and still useful: it carries half two, the verify and pickup report.

To record a skip, add an entry to `state/skip-weeks.json` with `iso_week`, `week_of`, `reason` and the date recorded. Never disable, unload or reschedule the agent to achieve a skip.

### PICK (Monday of a release week, same thread)

The owner replies with the idea number, or "skip". In an off week there is simply no pick. No pick, no write. Do not infer a pick from enthusiasm or from silence.

### WRITE (Tuesday, event-driven, no new scheduler)

Triggered by their pick reply through the existing cx-chat listener. Do NOT create a Tuesday LaunchAgent; `com.harness.press-release-weekly` remains the only scheduled job in this system.

1. Establish every fact at the live end asset, not from the idea text. A listing must load, a feature must be usable, a number must have a documented cohort and method.
2. Write to EIN Basic constraints per the main `SKILL.md`.
3. Create the Google Doc as the draft of record.
4. Post the full text inline in the thread for approval, with the Doc link.

If the facts do not hold up at the asset, kill it and say so in the thread. A picked idea that turns out not to be true is a skip, not a rewrite into vagueness.

### APPROVE and SUBMIT (Wednesday)

The owner approves the exact text in the thread. Only then does a human-approved Claude run submit, copying from the Doc, never retyping. Zero spend still binds: credits are bought by the owner themselves, never by an agent, and a submission that would require a purchase stops and reports the amount and link instead. When budgeting credits, compare expected usage with the current expiration terms.

### VERIFY (following Monday)

Half two of this job already does it. Load the live page, count pickups, update the Press Release Log row.

## Active-agent contract

Loads `x_System/Skills/thinking/proactive-skill-design/SKILL.md` first. Applies to `press-release-weekly` (`routine_type: goal_driven`).

- **Outcome:** Maintain a steady pipeline of grounded YourCompany and YourProduct press releases and verify live syndication outcomes for every submitted release. **Owner role:** CEO (fallback: Marketing Lead). **Primary measure:** Verified published releases and live media pickups per month with zero invented news. **Review horizon:** 30 days. **Harm if stalled:** Newsworthy company milestones go unannounced or paid distribution goes unverified.
- **Move:** Generate 5 ranked press-release-shaped ideas grounded in real company news (or state plainly if none) AND live-verify the latest release in Press Release Log.md at HTTP 200 plus pickups.
- **Experiment:** When testing press-release headline angles or syndication hooks with uncertain pickup lift, log one bounded experiment in x_System/Skills/marketing/press-release/state/experiments.jsonl (never submit or pay for a release without approval). Required fields: `hypothesis`, `baseline`, `changed_variable`, `primary_measure`, `guardrail_measure`, `review_date_or_min_sample`, `stop_rule`, and `result_and_next_decision`.
- **Learning:** Before each run, read x_System/Skills/marketing/press-release/state/active-agent-learning.jsonl and replies in the owner's channel since the last run. Mark prior moves `used`, `ignored`, `corrected`, `successful`, `failed`, or `still_running`. Apply direct corrections immediately; update playbook rules after two repeated results.
- **Discovery:** Sweep recent launches, partnerships, customer milestones, live press URLs, and syndication search results across up to 3 rounds.
- **Output:** Post both halves in the owner's channel with the required proof-of-work marker and direct live links;.

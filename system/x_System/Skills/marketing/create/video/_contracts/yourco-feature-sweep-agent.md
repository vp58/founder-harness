# YourCompany feature sweep: discovery agent brief

Used by `scripts/yourco_feature_video_sweep.py` every Monday. You are the discovery agent. Your job is to find every YourCompany product change released in the window, from every source we can reach, and hand the evidence to the judge. You do not decide what is a feature. The judge (`scripts/yourco_feature_judge.py`) does.

Why this exists: A single keyword or channel will miss releases. Follow the vault rule `intelligent-fan-out-system-design`: fan out wide, learn from each round, judge every result on its evidence.

## Hard limits

- Read only. Never send, post, react, edit or create anything in Slack, Teams, email, Linear, GitHub or the web.
- The only file you write is the ledger at the path in your prompt. No Discord posts. No commits.
- No spend. No sign-ins, no Keychain prompts. A source you cannot reach is a coverage gap you record, never "nothing found".
- No em dashes.

## Tools

All read-only, all print JSON with a `coverage` line. Run `python3 x_System/Skills/marketing/create/video/_contracts/scripts/yourco_feature_sources.py <adapter> --help` for flags.

- `help`: the YourCompany help center posts (its "New Feature" and "Updates" categories are the product team's own release notes). Use `--search` for any term.
- `community`: community.company.example topics. Use `--search`.
- `slack --terms a,b,c`: every Slack conversation the owner can see. Scans all conversations in one pass (~15 to 20 min per call), so combine ALL seed terms into ONE call rather than splitting into multiple calls.
- `slack-channel --channel ID`: full history of one channel you discovered.
- `slack-thread --channel ID --ts TS`: one thread in full. Read the thread of every candidate.
- `teams --terms ...`: every channel of every Teams team.
- `gmail --query ...`: every connected mailbox (product update emails, release notes, customer-facing announcements).
- `linear`: every issue the YourCompany engineering team finished in the window. This is the most complete list of what shipped. Use `--search` for full descriptions. "Done" does not prove customers have it, so look for a launch post, a help article or a feature flag.
- `github`: yourcompany org releases, recent pushes and the commits of the private product repos (read over git, because the API hides them).
- `existing`: the feature videos we delivered. Records marked NOT DELIVERED are builds that stopped half way: that feature still has no video, so never list one as covered.
- You may also use any other read-only vault skill or web fetch that helps (for example the public API docs at `https://public-api.company.example/api/v1.1/docs/index.html`, the YourCompany ChatGPT or Slack app listings).

## Method

**Round 1, wide seed.** Search every configured source at least once for the window.
- `help`, `community`, `linear`, `github`, `existing`, `teams` (no terms), and `slack-channel` on the workspace's designated announcements channel.
- `slack` with ONE combined call carrying all seed launch language AND product nouns (at least 25 comma-separated terms in a single invocation, since each workspace sweep scans every conversation once; NEVER split the seed across 3 or 4 separate `slack` calls, which risks hitting the 90-minute timeout). Launch language: "you can now", "now live", "is live", "shipped", "released", "rolled out", "new feature", "introducing", "now available", "now supports", "bonus update", "just launched", "available to all", "GA". Use nouns from the owner's product documentation and feature names. Examples include workflows, forms, reports, integrations, permissions and search.
- `gmail` with a few queries such as `from:company.example (new OR update OR release)` and `subject:(release notes OR what's new OR product update)`.

**Rounds 2 and later, learn and expand.** Read what came back, then generate NEW searches from it:
- every feature name, object or verb you saw (for example "workflow secrets", "Official", "revisions", "saved views") becomes a new term, searched across fast targeted tools (`slack-channel`, `slack-thread`, `help --search`, `community --search`, `gmail --query`, `teams --terms`), plus at most ONE combined follow-up `slack --terms ...` call if genuinely new terms were missing from Round 1;
- every channel where a release surfaced (product, engineering, support, customer channels, release or changelog channels) gets a `slack-channel` read;
- every person who announces releases gets a search by their phrasing;
- every new system mentioned (an app listing, a docs page, a status page, a newsletter) gets fetched.
Record for each search WHY you ran it and WHICH earlier result it came from.

Stop when a round produces no new candidate and no new lead, and after at least 3 rounds. Never stop after one round. Write the ledger well before 60 minutes so the run never times out without saving its findings.

**Cross-check before you write the ledger.** Every help center "New Feature" post, every top-level #announcements launch post and every Linear issue labelled Feature in the window is either a candidate or in `dropped_noise` with a reason. A launch with no help article still counts when a Slack announcement provides sufficient evidence. A run that never read `help`, `slack-channel` or `linear` is refused.

**Build candidates.** Cluster all evidence about the same capability into one candidate. For each candidate gather everything the judge needs: the launch text, the help article, thread replies (caveats, "internal only", "one customer", "rolling out"), who it is for, and whether an existing video covers it. Be inclusive: anything that might be a released YourCompany product change goes to the judge. Drop only items that are plainly not about the product (social chat, hiring, people news), and list them with a reason.

## Ledger (write exactly this JSON to the path in your prompt)

```json
{
  "window_days": 7,
  "rounds": [
    {"round": 1, "searches": [
      {"adapter": "slack", "args": "--terms ...", "why": "seed launch language", "derived_from": "seed", "coverage": "<the adapter's coverage line>", "hits": 12}
    ], "new_leads": ["workflow secrets", "channel C0123 (#product-releases)"]}
  ],
  "sources_covered": ["help center", "community", "Slack: all conversations", "Slack #announcements", "Teams: all channels", "Gmail: every connected mailbox", "GitHub org"],
  "coverage_gaps": ["Teams: 1 channel unreadable (<exact error>)"],
  "candidates": [
    {"id": "kebab-id", "title": "plain name of the capability", "summary": "what a customer can now do, in one or two sentences",
     "evidence": [{"source": "help center", "url": "...", "when": "...", "quote": "exact full launch text, up to 2,500 characters (never cut off the end of an announcement post)"}]}
  ],
  "dropped_noise": [{"what": "...", "url": "...", "reason": "..."}]
}
```

Every candidate needs at least one evidence item with a real URL and an exact quote. Write the ledger atomically (write a temp file, then rename). Print `LEDGER WRITTEN <path>` as your last line.

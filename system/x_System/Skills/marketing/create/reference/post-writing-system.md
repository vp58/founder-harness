<!-- voice-first-step -->
> **Step 0, voice first.** Before writing a word in the owner's name, run `python3 x_System/Skills/marketing/voice-lab/scripts/voice_lab.py voice --channel linkedin|x|blog|article --locked <file of their own words, optional> --task <label>` and read the whole pack it prints. It puts their voice guide first (`Atlas/Reference/Writing as Owner.md`; for email, `comms/email/VOICE.md` first), then the measured layers and real pieces that went out under their name, and ends with a VOICE RECEIPT id. This step comes before every other step in this file. The anti-slop checker refuses to run without the receipt, and their public posts and pasted social copy are refused without a voice-backed PASS. Their guide and their locked lines outrank every checker, writing system and template below. Entry point and routing: `marketing/voice-lab/SKILL.md` (Voice first).


> **Anti-slop gate:** every draft under the owner's name passes `marketing/voice-lab/scripts/voice_lab.py slop` after every revision, before any code, card or publish. Judge-based, two samples, either FAIL vetoes. `blotato-api/scripts/post.py` refuses their personal LinkedIn, X and Facebook without a PASS receipt for the exact bytes. Details: `marketing/voice-lab/SKILL.md`.
# Default Post-Writing System (canonical)

## P0: Build from researched winners, never agent judgment

Study successful posts for evidence about effective communication. Write original copy grounded in the author's own material.

- Every social post and launch piece (X, threads, articles, LinkedIn, Instagram, TikTok, YourProduct launch posts and launch blogs) is built from a specific researched winning example.
- Identify which editorial choices the research supports. Develop original hooks and angles.
- Choose the length and structure that best serve the original material and intended audience.
- Document research sources, available engagement figures and the editorial lessons drawn from each. Attribute any quotations in the published copy.
- Adapt only with cleared claims. If a winner's element needs an uncleared claim (revenue, customers, price), drop that element and say so. Never fill the gap with an invented one.
- If no researched winner fits, research more first. Do not draft from judgment.
- Show the evidence per element. For the opening line, line two, body structure and CTA, give the count of researched winning posts that share that structure (only real matches from the researched set) and list those example posts with links.


> Status: DEFAULT for every personal-brand post in the owner's name on every surface.
> Use this system as the
> standing default for LinkedIn posts, X posts, X threads, X Articles, and the owner's blog
> posts. Each surface skill layers its own platform rules on top of this; nothing
> here overrides a platform's hard format rule (LinkedIn text-only, X no thread-position
> numbering, owner-blog essay + orange-clay hero, char caps).

The thing that made those posts good was NOT "use the LinkedIn skill." It was four disciplines
applied together. Any surface that writes an owner post must apply all four by default.

## Voice Lab (measurement, every post, every surface)

Every draft runs through `x_System/Skills/marketing/voice-lab/SKILL.md`: capture the draft, run the judge (top 3 fixes, max 3 rounds, `[YOUR TAKE: ...]` placeholders instead of invented opinions), and capture the final once it is live. The edit rate between draft and final is the quality score.

## The four disciplines (apply on every post, every surface)

### 1. Source ideas from real material, not shallow recaps

Do not draft from a topic label, a podcast recap, or a headline. Start from real, specific
business/vault/CRM material and build the idea from there. Mine, in order of value:

- The owner's real operating context and locked strategy: the owner's pillars (below), YourCompany/YourProduct
  positioning memories, real decisions, real numbers you are allowed to use.
- Team activity: recent customer calls and sales calls (Attio, HubSpot, Google Meet "Meet
  Recordings" via `utilities/call-recordings`), Slack threads/debates, shipped features, competitor
  moves. See the "Content Sourcing: Team Activity" table in `marketing/create/linkedin/SKILL.md`.
- The seven source categories from the idea-quality playbook: customer pain, sales-call objections,
  market confusion, founder conviction, competitor sameness, personal scars, category shifts.
- The vault: `Inbox/`, `Calendar/`, `Atlas/Stories/`, daily logs, for the real-life backstory.
- **Personality content, the part only the owner can supply:** `Atlas/Reference/Personality Content Library.md` indexes their stories,
  opinions, life facts, lessons and insights, and points at the raw seams. Commodity content is the explainer scaffolding that AI
  writes fine and nobody owns; the personality layer is what makes a post theirs. A draft carrying none of it is unowned by
  definition, so pull at least one specific lived detail from here before drafting. When mining a voice note, quote the
  `## Original Transcript` section, which is their actual first-person voice, never the `## Summary` or `## Key points`,
  which are third-person AI paraphrase.

A post grounded in one real, specific, verifiable detail beats ten posts spun from a summary.
Never fabricate a story, number, event, or quote (see the Factual Plausibility Rule in the LinkedIn
skill). A vague-but-true detail beats a specific-but-invented one.

### 2. Run the idea through the idea-quality playbook

Canonical: `x_System/Skills/personal/content-idea-generation/reference/idea-quality-playbook.md`
(mandatory for the owner personal-brand posts).

Before drafting, convert the raw material into a real idea:

- Map to one of the owner's pillars in `x_System/Assistant/content/pillars.md` (or mark
  `pillar_exception:true` with a reason).
- Pick an `angle_type` from the 10-angle matrix and state the pillar argument.
- Produce the sharp sentence: what specific thing happened, what the market misunderstands, the owner's
  sharper interpretation, the simplest way to say it. If the sharp sentence is weak, STOP and
  sharpen the idea before writing a polished weak draft.
- If the idea came from the content pipeline, respect its `idea_score` / `quality_gate`.

Fewer, stronger ideas beat a larger queue of generic posts.

### 3. Run the QA discipline before presenting

Every draft, initial and every revision, must pass:

- No em dashes anywhere. Zero exceptions.
- AI word blacklist and AI phrase blacklist (see the LinkedIn skill for the canonical lists).
- Banned internal framing vocabulary: no `scar`/`scars`, no pillar labels in body, no five-decisions
  labels, no skill-internal process terms. Run the grep from
  `marketing/create/reference/banned-internal-vocabulary.md` and resolve every hit.
- No sensitive business data: ARR, MRR, revenue, churn, customer counts, deal sizes, team size.
- YourProduct/yourproduct: YourProduct is launched and may be named in these posts, following every YourProduct copy rule. Internal strategic frames
  stay internal and are never published.
- YourCompany brand framing (if YourCompany is named): no tenure/age anchors. Run the grep from
  `marketing/create/reference/yourco-brand-framing.md`.
  category position. See the LinkedIn skill's Competitor Promotion Gate.
- Outbound-consistency check: `x_System/Skills/comms/outbound-consistency/SKILL.md`.
- Platform format rule for THIS surface (LinkedIn/X body-only, no title/header line; X no thread
  numbering; correct char cap). Nothing here overrides a platform hard rule.
- **Concrete, named headlines:** for any surface with titles or section headers (X Articles, LinkedIn Articles, blogs, title lists), every headline must name the exact thing inside and pass the skim test on its own. Never hide a specific format, tool, company, or takeaway behind an abstract wrapper word ("rule", "opening", "memo", "method", "framework", "approach", "strategy"). For example: "For a status update, use the Army's rule" -> "For a status update, use the Army's BLUF"; "For a decision, use the opening from McKinsey" -> "For a decision, use SCQA from McKinsey"; "For a big plan, use Amazon's memo" -> "For a big plan, use Amazon's 6 page memo". Keep the recognizable shorthand or defining detail in the heading and never withhold the name for a reveal in the body.
- **Never re-insert what the owner already cut:** when the owner gives a cut-down draft to clean up or tighten, keep their exact structure and never re-insert material they already cut.

### 4. Write in the owner's voice

Load `Atlas/Reference/Writing as Owner.md` and `Efforts/Personal/Brand/owner-voice.md`. Apply the
editorial rules (avoid repetitive templates, vary rhythm, use one verified
detail from the owner's experience and avoid manufactured drama). Would the owner
say this to a peer, and does it accurately express their views? If
the draft misrepresents their experience or opinions, revise it. Be transparent about AI assistance.

## Can a stranger follow it, and is it worth their time?

The drafts had passed every check and still read badly, because sounding human and being easy to follow are different things. The readers were AI and the posts were never published, so treat these as writing principles, not measured reach. Apply them while drafting and read the finished post once as someone who has never heard of us:

1. **Speech is raw material, not copy.** What they said on a call or in a voice note makes sense with the room around it and falls apart on a page. Keep the idea and rewrite the words. Never put raw transcript lines in the `--locked` file: that file is for lines they typed as copy or approved as copy, and locking speech stops the checker from failing it. Example: a rambling spoken remark about one-off monthly usage costs was rewritten as "Trying something once or twice barely costs anything. It gets expensive when a job runs every day for a year."
2. **The post pays off its first line.** Whatever the opener asks or promises, the body delivers in full. If it can't, change the opener, even when the writing system supplied it. "Why do people cap" never said why, and nobody in the story had capped anything.
3. **Give away the most useful thing in the source.** Before drafting, write down the one piece of advice or result a reader would keep, then check it is in the post. That was the answer to the worry in the post, and both drafts left it out.
4. **Assume the reader knows nothing about us.** Say what a product is in a few words the first time ("YourProduct, our AI teammate"), make it clear who is speaking, and follow one person's question, not two.
5. **Lead with what only they have: a real event and a real number.** The live post that beat every draft is a few short lines built on a real company result (exact counts of items updated, share improved, and percentage change in outcomes). Tell one scene, not a log of dates. If the number is missing, look for it, then ask. Never invent it.
6. **Stop when the point is made.** No product tease at the end about something the reader has not been shown.
7. **Check what the story gives away.** Before using a real deal, customer or person, ask what a reader, the other side or a competitor learns from it, and whether they have a tie to them that the post should state or that rules the story out. Flag it to them with the draft.

## The owner's pillars

Read them from `x_System/Assistant/content/pillars.md`. Every surface uses the same list. The idea-quality playbook says how to use them.

## The word "leverage"

The word list bans `leverage` as a vague verb: "leverage AI to", "leverage our network". Use a plain verb. It is fine as the real noun, when borrowing, bargaining power or output per person is what the sentence is about.

## Per-platform adaptation (do not break platform rules)

| Surface | Adaptation |
|---|---|
| LinkedIn post | Text-only. Body-only, no title line. 3,000 cap. This skill already embodies the full system. |
| X post / tweet | Body-only, no thread-position numbering, no hashtags. Compression lens. 25,000 Premium cap. Add sourcing + idea-quality (this file) on top of the algorithm gate. |
| X thread | Same as tweet, sequenced. Per-tweet cap 25,000. |
| X Article | Long-form essay: real paragraphs, essay depth, feed-native packaging. Keep the five-decisions/social-proof structure; add real-material sourcing on top. |
| owner-blog | Long-form essay in the owner's blog voice; orange-clay hero (P0), essay-not-report, inline 1-3 word links, no sources block. Apply the four disciplines to the WRITING; keep the deploy/hero/isolation mechanics unchanged. |

## Easter egg check (YourProduct content)

Written YourProduct content carries Easter eggs too. At least one per piece, worked into the copy, and checked at creation, at QA, and in feedback. Canonical rule and examples: `x_System/Skills/marketing/create/reference/product-easter-eggs.md`.

## Where this is wired

`marketing/create/linkedin`, `marketing/create/tweet`, `marketing/create/twitter-thread`,
`marketing/create/x-article`, and `marketing/websites/owner-blog` each point here as their
default writing system. If you add a new owner-post surface, wire it here too.

## YourProduct messaging rules

- **Canonical feature or channel order.** If your brand guide defines a fixed order for listing YourProduct's channels or features, follow that order consistently across all docs.
- **Retired taglines and positioning.** Check your brand guide for any retired taglines, outdated comparisons, or superseded messaging, and remove them from drafts in favour of your current positioning.

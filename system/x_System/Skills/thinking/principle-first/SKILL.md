---
name: principle-first
description: Standing operating principle for writing rules. Before writing or proposing any rule, conditional, check, score, classifier or recommendation, find the verb and name the stakes (what actually happens, to whom, and whether it can be undone, not the category it showed up in), write the rule at that level, and keep the triggering case as an example. Use when you are about to add a rule, write a new rule, record a standing rule or hard gate, act on "from now on" or "never do X again", capture a correction, edit rules.yaml, or design scoring, prioritization criteria, a classifier, a QA check or a job prompt.
argument-hint: "[rule, check, score or recommendation to test]"
user-invocable: true
allowed-tools: Read, Grep, Glob
version: 1.1
last_updated: 2026-12-02
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Skill: Principle First

Standing operating principle, not a style guide. A rule is a compressed answer to one question: what is at stake here? When the author skips that question, the rule gets written at the level of whatever was in front of them (a tax bill, a vendor, an internal message). It then misses the next case that has the same stakes and a different label, and someone writes another rule.

The readers of these rules are language models. A model that is given the reason can handle a case nobody listed. A model that is given only a label either misses the new case or over-applies the label. The stakes are the part of the rule that does the work on unseen cases.

## Two names

- **The method is "find the verb".** The noun is the label (vendor, tax bill, enterprise client). The verb is what actually happens (gets enforced, breaks, blocks, lapses). Thesis line: "Nouns are labels. Verbs are stakes. Skip the noun, find the verb."
- **The measure is "stakes".** Stakes is a scale with a natural low end: a tax bill is high stakes, a refactor nobody is waiting on is low stakes. A task with no verb has no stakes.

"Invariant" is the name of the field in the rules file and of the check line below. It means the same as the stakes.

Canonical for every agent: also stated as a T0 rule, `principle-first-design`, in `x_System/Assistant/bootstrap/rules.yaml` (rendered into `CLAUDE.md`). Sibling of `x_System/Skills/thinking/right-problem-first/SKILL.md`.

## The check

Fill this in before writing the rule. It goes in the change plan, the correction record or the `invariant:` field, wherever the rule is being written.

- **Invariant:** the stakes, in one sentence with no category nouns: what happens, to whom, and whether it can be undone.
- **Rule derived:** the rule, conditional, check or score that protects it.
- **Triggering case:** what actually happened, kept beside the rule as an example.
- **Neighbor case:** one differently labelled situation the rule must also handle. If the rule would miss it, the rule is still too narrow.

## Three outcomes

Not every specific line is a failed abstraction. Sort the line first.

| What the line is | Test | What to do |
|---|---|---|
| **A behavior rule** (what to do when something happens) | It has an invariant and a neighbor case | Write it at the invariant level. Keep the trigger as an example. |
| **A fact or decision** (a date, a name, a number, a wording choice, an account) | It is true or false, with no "when X then Y" | Keep it specific. Record it as a fact (`invariant: fact`). No abstraction needed. |
| **A bright line** (send gate, payments, credentials, live pages, the two-factor channel) | It has an invariant, and it is deliberately absolute | State the invariant for understanding. Keep the rule absolute (`bright_line: true`). No case-by-case judgment. |

If a line is a behavior rule and no invariant can be named, it is too specific. Rewrite it at the invariant level before it is saved.

## Guardrails

1. **Naming the stakes widens, it never loosens.** Naming the stakes behind a gate is for covering cases the gate's wording missed. It is never a way to decide the gate does not apply this time. "This message is low stakes, so the send gate does not apply" is exactly the reasoning this guardrail forbids. Send, payment, security and live-page gates stay absolute whatever invariant is named for them.
2. **Abstract only with evidence, and keep the example.** The invariant must trace to what the owner actually said or to a real incident, with the source link. Do not promote a narrow correction into a sweeping principle they never stated. Every rule written at the invariant level keeps its concrete triggering case next to it, in the order invariant, rule, example.
3. **This governs new writing.** A missing invariant is not a reason to delete or rewrite an existing rule on sight. Rewrites of existing rules go through their own audit and the owner's approval.

A set of dimensions that expresses an invariant is rarely the whole model. In the worked case below the three dimensions say nothing about time (when the consequence lands); the deadline score covers that, so the two are combined and neither replaces the other. When you write a rule at the invariant level, say what it leaves to other rules.

## Where it is enforced

- `x_System/Assistant/bootstrap/build.py` refuses to build `CLAUDE.md` when a rule in `rules.yaml` has no `invariant:` field, unless the rule id is in `invariant_grandfathered.txt` (the list of exempt rules). The field is metadata and is never rendered into `CLAUDE.md`.
- `x_System/Skills/skill-update/SKILL.md` carries the hard gate, and its audit report and change plan each have an invariant line.
- `x_System/Skills/skill-update/reference/correction-contract.md` requires the invariant in the diagnosis of every correction.

## Worked case: stakes for tasks

The category rule that was nearly written: "service vendors can wait". The verb, once found: what happens if it slips. So a task matters in proportion to its stakes: where the consequence lands, whether it can be undone, and whether someone is stuck waiting. That gives three questions asked of every task, whatever its label:

1. Who feels the consequence if it slips.
2. Whether the consequence is reversible.
3. Whether someone else is blocked waiting on the owner.

A tax bill scores high on all three and goes to the top. A vendor proposal for optional future work that has not started yet, with no dependencies waiting on it, scores low on all three and can be sequenced later. Neither answer needed a "tax" rule or a "vendor" rule, and the same three questions handle a landlord, a regulator or a teammate.

The applied version, with the scale for each question and its limits, lives in `x_System/Skills/task-management/SKILL.md` under "Stakes". This section is only the illustration.

## Rules already written this way

- "Validate the assumption in the real execution context" is the general form of the keychain-specific rule above it in `CLAUDE.md`.
- "Intelligent fan-out system design": when a classifier gets something wrong, fix the reasoning or widen the evidence, never bolt on another keyword or blocklist entry.
- Rule 1 of the task ranking prompt: no keyword rules, every score comes from reading the situation.
- "Commitment lines need a done-check": search the topic, not only the person.

Each of these was reached after repeated corrections. This principle moves that step to before the first rule is written.

## What this is not

- It is not permission to reason around a gate. See guardrail 1.
- It is not a reason to turn facts and decisions into abstractions. A launch date is a date.
- It is not an audit instruction. It does not ask anyone to rewrite the existing rules.
- It does not replace `skill-update`, which is still the procedure for changing a skill. This principle is the first question that procedure asks.

## Related

- `x_System/Skills/thinking/right-problem-first/SKILL.md`: the sibling. That one is for work aimed at a buyer (is this their most painful problem?). This one is for work aimed at the system (what is at stake that this rule protects?). Both mean: go up one level before doing the detailed work.
- `x_System/Skills/skill-update/SKILL.md`
- `x_System/Skills/skill-drafts/SKILL.md`
- `x_System/Skills/task-management/SKILL.md`
- `x_System/Skills/thinking/council/SKILL.md`

[[Work]]

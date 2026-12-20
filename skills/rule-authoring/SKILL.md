---
name: rule-authoring
description: Principle-first rule authoring workflow for rules.yaml with explicit invariants and regression tests
triggers: rule, guardrail, constitution, policy, invariant
entities: rules.yaml
---

# Principle-First Rule Authoring

1. Before adding a rule to `rules.yaml`, name the real-world stakes: what goes wrong, to whom, and whether it can be undone.
2. Write the rule at the invariant level rather than overfitting to one incident or keyword.
3. Whenever possible, back the rule with a deterministic Python guard and unit test, not prose alone.
4. Run `python3 -m founder_harness compile --check` and `python3 -m unittest discover -s tests -v` before committing.

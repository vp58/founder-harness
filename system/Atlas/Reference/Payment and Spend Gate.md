---
type: reference
tags: [payments, safety]
---
# Payment and Spend Gate

**Agents do not spend money. The limit is zero until the owner writes an exception here.**

## What counts as spending

Payments, credits, paid seats, new or upgraded plans, domain names, accepted quotes, higher advertising budgets, and switching on paid ads.

## What an agent does instead

Give the owner the exact amount, seller, reason and direct link, then stop.

## Exceptions the owner has written

| What may be bought | Most it may cost, with tax | One time or recurring | Card | Who checks the receipt | Date approved |
|---|---|---|---|---|---|

An empty table means there are none. Approval from another agent, an earlier purchase or a line in a skill is not an exception.

## How it is enforced

In Claude Code and Codex, `x_System/Scripts/payment-gate-hook.sh` stops shell commands that write to well-known payment, bank, domain and ad services, or to an address that looks like a checkout, and `x_System/Scripts/connected-tool-gate.py` stops connected tools that do. Gemini CLI runs neither, so there only this page and the rules hold. No hook sees everything: a shop with an unusual address, a script an agent writes and runs, or a purchase in a browser is not caught. So keep payment cards out of any vault an agent can open, and set a limit on the card itself.

---
name: hubspot-api
description: Read and safely update HubSpot (deals, companies, contacts, notes, calls). Use for pipeline questions, account history, renewals, logging a note, or getting the text of a recorded call.
user-invocable: false
allowed-tools: Read, Bash
---

# HubSpot

HubSpot holds your deals and the history of each customer relationship. It is not your billing system or your product database. When two systems disagree, the one that creates the fact wins: billing for who pays, the product database for who uses it, HubSpot for who owns the relationship and what was said.

## Connect it

1. In HubSpot, create a private app with the scopes you want agents to have. Start with read access to deals, companies, contacts, owners and calls.
2. Store its token once, typed at a hidden prompt: `python3 x_System/Scripts/keychain_login_write.py --prompt --allow-agents hubspot-private-app-token`
3. Prove it: `python3 x_System/Skills/utilities/api/hubspot/scripts/hubspot_deals.py pipelines`
4. Write your portal id in `x_System/Assistant/USER.md`. Record links need it.

## Read deals

```bash
H=x_System/Skills/utilities/api/hubspot/scripts/hubspot_deals.py
python3 $H pipelines                 # pipelines and stages
python3 $H open --pipeline "Sales"   # every open deal, with owner and company
python3 $H recent --days 1           # deals that really changed: created, moved stage, notes logged
python3 $H search --query "acme"     # by deal name, company name or domain
```

The script only reads. `recent` ignores records that a bulk sync merely touched, because "last modified" alone reports thousands of deals a day in a busy account.

## Read recorded calls

`scripts/hubspot_transcript.py transcribe-recording --call-id <id>` downloads the recording to a private temporary folder and turns it into text on your computer. Never write call notes from memory when a recording exists.

## Write with care

- Show the owner the exact record, field, old value and new value, and wait for a yes. A CRM change is seen by the whole team.
- Change one record first, read it back, then do the rest.
- Never create a company or contact before searching by domain and by email. Duplicates are harder to fix than to avoid.
- Add a note instead of overwriting a field when you are not certain.
- Never delete a record from a script. List the ids and let a person do it.

## Errors

| You see | It means |
|---|---|
| 401 | The token is wrong or was replaced. Store the new one |
| 403 | The private app lacks a scope. The reply names it |
| 429 | Too many calls. Wait the seconds in `Retry-After` |
| 10,000 results | The search limit. Split by date and add the parts together |

A failed read is not an empty pipeline. Say what failed.

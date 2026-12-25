---
name: dropbox-sign-api
description: Read YourCompany's Dropbox Sign (formerly HelloSign) account through the official API. List signature requests across the whole team, read each one's status and signers, and download signed copies. Use for "did X sign", "is the contract signed", "get the signed copy", pending signatures, or any app.hellosign.com or Dropbox Sign link. Sending for signature is a gated one-way action.
user-invocable: false
allowed-tools: Read, Bash
version: 1.2
last_updated: 2026-12-20
---

# Dropbox Sign API

If you use Dropbox Sign, use this skill, never the browser, for Dropbox Sign operations.

## Whose account it is

- Search Dropbox Sign across authorized senders for relevant agreements, order forms and acknowledgements.
- Search the appropriate signing account. Older agreements may be associated with a different authorized email address.
- The key belongs to the account that generated it. With `--all-team`, a team member's key also lists every other member's requests (`account_id=all`). Run `probe` first: it prints the account email, role and team id.

## Connection and access

Use `probe` to verify the configured account and its access. If the key is already configured, do not ask the owner for it again. Accounts without a paid API quota show 0 API signature requests left, so sending through the API requires a paid API plan. A full `list --all-team` pages through many pages and takes minutes: use `--query` or `--page 1` first, or run it in the background. Run one list at a time: parallel lists fail with `409 conflict ... need to be run in serial`.

## Setup (one time)

1. Sign in at https://app.hellosign.com/home/myAccount?current_tab=integrations#api as **you@company.example**.
2. Click **Generate key** (the API key section). Every Dropbox Sign account can hold up to four keys, on any plan.
3. The owner saves the key in Terminal with `python3 x_System/Scripts/keychain_login_write.py --prompt dropbox-sign-api-key`. It asks for the value and shows nothing.
4. Prove it: `get-secret.sh dropbox-sign-api-key` (length only), then `dropbox_sign.py probe` must return real requests.

Use the named login exception for Keychain slot `dropbox-sign-api-key` in `keychain_login_write.py`, `keychain_read_login.py` and `get-secret.sh` only with the owner's approval. A missing key is a bounded failure (`key_missing`), never a reason to try 1Password, a browser or another account.

Scopes: an API key carries the full account (requests, templates, team, account). That meets the full-scope rule. An OAuth app is not needed.

## Commands

```bash
S=x_System/Skills/utilities/api/dropbox-sign-api/scripts/dropbox_sign.py
python3 $S probe                          # account, role, team, 3 latest requests
python3 $S list --all-team --pending      # every open request across the team
python3 $S list --all-team --query "Acme Corp"   # search by title, signer, etc.
python3 $S get <signature_request_id> --json   # full status per signer
python3 $S files <signature_request_id>   # signed PDF to x_System/Attachments/Dropbox Sign/
```

Status rule: `is_complete` true means everyone signed. Per signer, `status_code` is `signed`, `awaiting_signature`, `declined` and so on. A 409 on `files` means Dropbox Sign is still preparing the PDF; the script retries.

Signed PDFs are binaries: they go to `x_System/Attachments/` only, never git.

## Research and legal lookups (the shared contract)

Every research, account, call-prep, deal, vendor and legal skill checks Dropbox Sign for signed agreements, through one command:

```bash
python3 x_System/Skills/utilities/api/dropbox-sign-api/scripts/dropbox_sign.py lookup "<company>" <domain> <email>
```

- Pass every key you have: company name, email domain, contact emails, contact full names. Names and emails run a live API query (fresh to the minute); domains and partial names match a local index of every team request (`~/.cache/harness/dropbox-sign/team-index.json`, outside the vault).
- The index rebuilds itself in the background when it is over 24 hours old (about 10 minutes, one rebuild at a time). Force one with `dropbox_sign.py index --refresh`.
- Every HTTP call takes a cross-process lock, so parallel callers queue instead of hitting `409 ... need to be run in serial`.
- Output per agreement: created date, status (`complete`, `pending n/m signed`, `declined`), title, sender, each signer with status and signed date, request id. Add `--json` for scripts.
- Treat a hit as evidence, not the whole contract: open the PDF (`files <id>`, then the Read tool) before quoting terms, prices, dates or renewal clauses. Contract terms and prices are internal: they never go in an outbound message without the usual gates.
- A miss means "no Dropbox Sign request found for these keys", not "no contract". Check other authorized contract repositories and email attachments. State which sources were searched.
- The pre-draft context sweep (`comms/outbound-consistency/scripts/context_sources.py`) runs this lookup on every draft and proposal through the `dropbox-sign` plugin, so anything signed with a recipient shows up in the sweep.
- Coverage limit: the API can report a higher total team request count than it returns to a given key (some pages come back short). The index keeps everything the API returns. An old request can be missing: when a contract should exist and is not found, say so and check the other sources.

## Plan and spend

- Reading (list, get, files) needs only a key. The docs say "Each Dropbox Sign account (regardless of subscription tier) may have up to four API keys."
- Sending production requests through the API needs a paid API plan. If a call fails for plan reasons, report the exact error and the pricing link (https://sign.dropbox.com/form/api-pricing) to the owner and stop. Never upgrade, never contact sales.

## Sending for signature (one-way door)

This client has no send, cancel, remind or update command, on purpose. Sending a document asks third parties to sign, so it needs the owner's approval of the exact file and recipients: show the file, signer names and emails, order, title and message as a manifest, issue a two-digit code with `approval_code.py issue`, and act only after they type it. The designated sender normally uses the web app. Signing a document as the owner is `utilities/sign-documents`, not this skill.

## Used by

- `triage/reference/pending-signatures.md`: read the live request here before telling the owner anything is waiting on their signature (rule: verify before asserting they must act).
- `task-management/scripts/task-liveness.py`: a Dropbox Sign task is done when `is_complete` is true here.
- Research and legal skills: research-routing, company-research, person-research (both), customer-research, call-prep, meeting-prep (`pull_systems.py` system `dropbox_sign`), pipeline-review, negotiation, sign-documents, pdf-forms, update-profile, record-enrichment. Each points to "Research and legal lookups" above.
- Entity routes (`x_System/Assistant/bootstrap/skill_subjects.yaml`): contract, customer, vendor and deal all route here.
- Pre-draft context sweep: `comms/outbound-consistency/scripts/context_sources.d/dropbox_sign.py`.

## Tests

`python3 x_System/Skills/utilities/api/dropbox-sign-api/tests/test_dropbox_sign.py` (offline: auth header, team paging, status, read-only surface).

---
name: github-api
description: GitHub CLI (gh) operations, covering repo creation, pushing, per-call account routing, and safety rules for the multi-account personal and work setup.
user-invocable: false
allowed-tools: Read, Bash
version: 1.1
last_updated: 2026-09-06
exportable: true
---

## Finding a repo (Mandatory: never declare one missing off a partial list)

To check whether a repo exists or to enumerate repos, NEVER trust a single `gh repo list <org>` or a bare `gh api /user/repos`. The org list shows only a SUBSET (e.g. `gh repo list yourcompany` returns only a subset of legacy repos and misses private org repos), and a bare api call may not get the work token injected by the account shim. Always enumerate ALL repos across BOTH accounts (owner + collaborator + organization_member, paginated):

```bash
# Full table: owner/name  visibility  pushed_at  account  (across owner + your-github-user)
scripts/list_all_repos.sh
# Filter (case-insensitive):
scripts/list_all_repos.sh yourproduct
```

A 404 or "Could not resolve to a Repository" is almost always WRONG-ACCOUNT or SSO, not a missing repo. Try the other account and try `git clone` (clone can succeed even when a REST contents endpoint 404s under SSO). Ground-truth map: `Atlas/Reference/GitHub Repo Inventory.md`. For example, a worker can mistakenly report a private org repo as inaccessible when it is readable under the work account. See the 'GitHub accounts and how agents reach each' section of the inventory note for the account list. Similarly, running only `gh repo list yourcompany` can miss most private org repos that the work account actually reaches, leading to a false "does not exist" conclusion.

## Safety Rules (Mandatory)

- **NEVER create a public repo.** Always use `--private`. If the owner explicitly asks for public, confirm before proceeding.
- **NEVER create a repo without asking first.** Before `gh repo create`, confirm with the owner:
  1. Which GitHub account or organization will own the repository
  2. Repo name
  3. Visibility (default: private)
- **NEVER push to a repo without verifying the remote is correct.** Run `git remote -v` first.
- These rules apply equally to `gh repo create`, `git push`, and any GitHub API calls that create or modify repos.

## Accounts

| Account | Purpose | Use For |
|---------|---------|---------|
| `your-github-user` | Personal | Personal projects, websites, side projects |
| `owner` | Work (YourCompany) | Work repos only, with explicit approval |

Default account for personal repos: **your-github-user**

## Authentication

**Computers can be set up differently. Check the one you are on before following any account advice.**

**If an account-switching shim is installed at `~/.local/share/gh-account-shim/gh`:** check its repository-to-account mapping before use. **Do not `gh auth switch` by hand here.** The shim injects `GH_TOKEN` for a single invocation, so manual switching only creates global state that races with it. Use the configured credential store.

**Without a shim:** use `gh auth switch --user <account>` when switching between authenticated accounts.

```bash
# Check both accounts (auth subcommands pass straight through the shim)
gh auth status
```

Healthy output shows BOTH accounts with a `gho_` token and scopes `gist, read:org, repo, workflow`.

### `gh api` is cwd-sensitive, and a 404 is usually the wrong token

The shim skips any argument containing two or more slashes, so `gh api repos/OWNER/REPO` gives it nothing to route on, and `gh api` does not accept `-R`. It then falls back to the `origin` remote of the current directory. Run from inside the vault, whose origin is `your-github-user/harness`, it injects the PERSONAL token and every private `yourcompany` repo returns 404 even when work auth is perfectly healthy.

**Always test or script work-repo API calls from a non-git directory or from the work repo itself, never from the vault.** For a 404, check the active account, SSO access and repository path before concluding that the repository is missing.

### Re-authenticating an expired account

```bash
gh auth login -h github.com -w
```

Answer HTTPS for the git protocol and Yes to the credential-helper prompt, and make sure the browser is signed in as the account you intend to fix. Use this browser OAuth flow rather than a classic PAT: PATs default to 30 day expiry and guarantee a repeat outage, while the `gho_` token does not expire on a schedule.

## Creating a Repo

After getting confirmation from the owner on account, name, and visibility:

```bash
# Create repo (ALWAYS --private). No account switching needed: the shim reads
# the your-github-user/ owner prefix off this positional argument and injects that token
# for this one call.
gh repo create your-github-user/<repo-name> --private --source=. --push
```

If the repo already exists and just needs a remote set:

```bash
git remote set-url origin git@github.com:your-github-user/<repo-name>.git
# or for new remote:
git remote add origin git@github.com:your-github-user/<repo-name>.git
```

## Git Protocol

**Use the Git transport configured for your organization.**

- HTTPS (`https://github.com/`) is what every local `yourcompany` clone already uses, and `credential.https://github.com.helper` is wired to `gh auth git-credential`, so git operations reuse the same gh token the shim manages. One credential, no separate lifecycle.
- SSH (`git@github.com:`) works only for the PERSONAL account here. There is a single key, `~/.ssh/id_ed25519`, bound to `your-github-user`, which `ssh -T git@github.com` confirms by answering "Hi your-github-user!". GitHub refuses the same key on two accounts, so using SSH for work would require generating and managing a second key plus `Host` aliases in `~/.ssh/config`.
- Some older personal repos still use SSH remotes. That is fine and needs no change.

## Pushing to Existing Repos

```bash
# 1. Verify remote
git remote -v

# 2. Push
git push -u origin main
```

## Key Paths

| Path | Purpose |
|------|---------|
| `__HOME__/Websites/` | Personal website projects |

## Error Handling

| Error | Cause | Fix |
|-------|-------|-----|
| `cannot create a repository for X` | Shim could not read an owner off the command | Pass the full `owner/repo` as a positional argument so the shim routes it |
| `404 Not Found` on a work repo | Almost always wrong token, not a missing repo. Running `gh api repos/OWNER/REPO` from the vault makes the shim fall back to the cwd origin and inject the personal token | Re-run from a non-git directory or from the work repo, then check `gh auth status` for an invalid token |
| `Repository not found` on push | Work account token expired or revoked | `gh auth login -h github.com -w`, answer HTTPS, browser signed in as the right account |
| `Name already exists` | Repo already created | Just set remote and push |
| `Must have admin rights` | Token missing `delete_repo` scope | `gh auth refresh -h github.com -s delete_repo` |

[[Work]]

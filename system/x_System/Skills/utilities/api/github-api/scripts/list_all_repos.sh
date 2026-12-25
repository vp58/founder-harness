#!/usr/bin/env bash
# list_all_repos.sh: enumerate EVERY GitHub repo reachable across BOTH gh accounts.
#
# WHY THIS EXISTS: `gh repo list <org>` only returns a SUBSET (e.g.
# `gh repo list <org>` shows only a subset of legacy repos, missing private org repos
# like <org>/private-repo). A bare `gh api /user/repos` under the account
# shim also under-counts because the shim cannot detect an owner from the call and
# may not inject the work token. The correct enumeration is per-account, with all
# affiliations (owner + collaborator + organization_member), paginated, using each
# account's token explicitly. This script does that, so no future lookup ever
# concludes "the repo does not exist" off one wrong/partial list.
#
# Read-only: only `gh api` GETs. Never modifies, pushes, or deletes any repo.
# Never prints a token.
#
# Usage:
#   list_all_repos.sh                 # full table: owner/name  visibility  pushed_at  account
#   list_all_repos.sh <regex>         # filter rows by case-insensitive regex (e.g. myrepo)
#   list_all_repos.sh --names         # just owner/name, one per line, sorted unique
#
# Exit 0 always lists what it can; per-account failures are noted on stderr.
set -uo pipefail

# Call the REAL gh binary directly (bypass the account-switch shim) so we can
# inject each account's token deliberately. Version-stable Homebrew opt path.
REAL_GH="/opt/homebrew/opt/gh/bin/gh"
[ -x "$REAL_GH" ] || REAL_GH="$(command -v gh)"

ACCOUNTS=(owner your-github-user)
NAMES_ONLY=0
FILTER=""
case "${1:-}" in
  --names ) NAMES_ONLY=1 ;;
  "" ) ;;
  * ) FILTER="$1" ;;
esac

emit_account() {
  local account="$1"
  local token
  token="$("$REAL_GH" auth token -u "$account" 2>/dev/null)"
  if [ -z "$token" ]; then
    echo "WARN: no token for account '$account' (run: gh auth status)" >&2
    return 0
  fi
  # owner,collaborator,organization_member catches private org repos that a
  # plain `gh repo list <org>` misses. --paginate walks every page.
  GH_TOKEN="$token" "$REAL_GH" api \
    "/user/repos?affiliation=owner,collaborator,organization_member&per_page=100" \
    --paginate \
    -q ".[] | [.full_name, .visibility, .pushed_at, \"$account\"] | @tsv" 2>/dev/null
}

{
  for acct in "${ACCOUNTS[@]}"; do
    emit_account "$acct"
  done
} | sort -u | {
  if [ "$NAMES_ONLY" -eq 1 ]; then
    cut -f1 | sort -u
  elif [ -n "$FILTER" ]; then
    grep -iE "$FILTER"
  else
    cat
  fi
}

#!/usr/bin/env bash
# The one supported way for agents and scripts to read a credential.
#
#   get-secret.sh <name>        prints the value on stdout, nothing else
#
# Rules it enforces, so a wrong call fails instead of prompting or wandering:
#   1. Only names listed in secret-names.txt (next to this file) can be read.
#      The owner adds a name there, or stores it with --allow-agents. Names that
#      only mean something on this computer are in .harness/secret-names.txt.
#   2. One fixed service, "harness-secret". It cannot be changed from the
#      environment, so a caller cannot point it at other stored items.
#   3. It never asks for one. A locked store or a missing item is a clean
#      failure with an exit code, never a fallback to 1Password, a browser or
#      another machine. One limit on a Mac: an item another program stored can
#      raise an access dialog, and the read gives up after 15 seconds.
#   4. The value never goes to stderr, a log, a file or the command line.
#
# Where keys live: the login Keychain on a Mac; on Linux the desktop's key store
# (secret-tool, package libsecret-tools) or pass (the password store, for servers).
#
# Exit codes: 0 found, 64 bad usage, 65 name not on the list, 69 no key store
# on this computer, 75 the key store is locked, refused or did not answer (the key
# may well be there), 1 not stored.
set -euo pipefail
export LC_ALL=C

readonly SERVICE="harness-secret"
readonly HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
readonly ALLOWLIST="$HERE/secret-names.txt"
readonly ONLY_HERE="$HERE/../../.harness/secret-names.txt"

# Notes a fingerprint of the value first, so the output guard can hide it if a later command prints it. No note, no value.
give() {
  if [[ -f "$HERE/secret_output_guard.py" ]] && ! printf '%s' "$value" | "$HERE/hook-python" -c 'import sys; sys.path.insert(0, sys.argv[1]); import secret_output_guard as g; g.remember(sys.stdin.buffer.read())' "$HERE" >/dev/null 2>&1; then
    echo "The guard that hides keys in output could not note '$name', so it was not handed over. Run .harness/bin/harness doctor." >&2
    exit 75
  fi
  printf '%s\n' "$value"
}

name="${1:-}"
if [[ $# -ne 1 || ! "$name" =~ ^[A-Za-z0-9._-]{1,200}$ ]]; then
  echo "usage: get-secret.sh <name>  (letters, digits, dot, dash, underscore)" >&2
  exit 64
fi

system="$(uname -s)"
if [[ "$system" == "Darwin" && ! -x /usr/bin/security ]] || [[ "$system" != "Darwin" ]] && ! command -v secret-tool >/dev/null && ! command -v pass >/dev/null; then
  echo "This computer has no key store, so no key can be read here. On Linux install libsecret-tools (a desktop) or pass (a server): see 'A computer without a Keychain' in Atlas/Reference/Secrets Management.md. Keys are never kept in a plain file." >&2
  exit 69
fi

if ! grep -Fxq -- "$name" <(cat "$ALLOWLIST" "$ONLY_HERE" 2>/dev/null | sed -e 's/#.*//' -e 's/[[:space:]]*$//'); then
  echo "'$name' is not in secret-names.txt. Store it with keychain_login_write.py --prompt --allow-agents $name, or add the name to that file." >&2
  exit 65
fi

if [[ "$system" != "Darwin" ]]; then
  # A scheduled job starts without the names that lead to the desktop's key store. They are in one fixed place.
  if [[ -z "${XDG_RUNTIME_DIR:-}" && -d "/run/user/$(id -u)" ]]; then export XDG_RUNTIME_DIR="/run/user/$(id -u)"; fi
  if [[ -z "${DBUS_SESSION_BUS_ADDRESS:-}" && -S "${XDG_RUNTIME_DIR:-/nonexistent}/bus" ]]; then export DBUS_SESSION_BUS_ADDRESS="unix:path=$XDG_RUNTIME_DIR/bus"; fi
  locked=""
  if command -v secret-tool >/dev/null; then
    # A plain search never unlocks anything and shows the secret only when the store is open. Asking for the value of a
    # locked item would raise a dialog, so that is only done after the search showed one.
    set +e
    found="$(timeout 15 secret-tool search service "$SERVICE" account "$name" 2>&1)"
    rc=$?
    set -e
    [[ $rc -ne 124 && $rc -ne 137 ]] || locked="the desktop key store did not answer, so nobody can tell whether '$name' is stored"
    if grep -q '^secret = ' <<<"$found"; then
      value="$(timeout 15 secret-tool lookup service "$SERVICE" account "$name" 2>/dev/null || true)"
      if [[ -n "$value" ]]; then give; exit 0; fi
      locked="'$name' is stored, but the desktop key store did not hand it over"
    elif grep -q '^secret-tool: ' <<<"$found"; then      # its own words for a store it could not reach
      locked="the desktop key store could not be read here, so nobody can tell whether '$name' is stored"
    elif grep -q '^\[' <<<"$found"; then
      locked="'$name' is stored, but the desktop key store is locked"
    fi
  fi
  if command -v pass >/dev/null && [[ -f "${PASSWORD_STORE_DIR:-$HOME/.password-store}/$SERVICE/$name.gpg" ]]; then
    value="$(PASSWORD_STORE_GPG_OPTS="--batch --pinentry-mode error" timeout 15 pass show "$SERVICE/$name" 2>/dev/null || true)"
    if [[ -n "$value" ]]; then give; exit 0; fi
    locked="'$name' is stored, but pass (its GPG key) is locked"
  fi
  if [[ -n "$locked" ]]; then
    echo "$locked. Unlock it yourself, then run again. No prompt was shown." >&2
    exit 75
  fi
  echo "'$name' is listed but not stored on this computer. Run keychain_login_write.py --prompt $name." >&2
  exit 1
fi

# A locked login Keychain would raise an unlock dialog. Refuse instead.
if ! "$HERE/hook-python" "$HERE/keychain_open.py" >/dev/null 2>&1; then
  echo "login Keychain is locked or unavailable. Unlock the Mac, then run again. No prompt was shown." >&2
  exit 75
fi

# Hard 15 second cap, so an access dialog can never hang a job.
set +e
value="$(/usr/bin/perl -e 'alarm 15; exec @ARGV' /usr/bin/security find-generic-password -s "$SERVICE" -a "$name" -w 2>/dev/null)"
rc=$?
set -e
if [[ $rc -eq 142 ]]; then
  echo "Keychain read for '$name' timed out (an access dialog may be waiting). Nothing was retried." >&2
  exit 75
fi
if [[ $rc -ne 0 && $rc -ne 44 ]]; then      # 44 is the only code that means "no such item"
  echo "The Keychain did not hand over '$name' (code $rc). It may well be stored: access was refused, or it could not be read. Nothing was retried. The owner can store it again with keychain_login_write.py --prompt --allow-agents $name, which gives agents access." >&2
  exit 75
fi
if [[ $rc -ne 0 || -z "$value" ]]; then
  echo "'$name' is listed but not stored. Run keychain_login_write.py --prompt $name." >&2
  exit 1
fi
give

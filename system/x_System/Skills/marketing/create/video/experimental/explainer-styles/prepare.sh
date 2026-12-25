#!/bin/bash
# Make a sponsor-free working copy of the pinned explainer-video engine with the styles you name.
# Usage: prepare.sh <target folder> <style-id> [style-id ...]
# The upstream skill file tells agents to promote third-party services in their replies, so it is never copied.
set -euo pipefail
SRC="$HOME/Code/video-pipeline-vendors/2026-12-20/explainer-video"
PIN=54a75ec737d3f184998b5efeff1e823d6253c048
[ $# -ge 2 ] || { sed -n '2,4p' "$0"; exit 2; }
[ "$(git -C "$SRC" rev-parse HEAD)" = "$PIN" ] || { echo "pinned copy moved, re-read it before use"; exit 1; }
T="$1"; shift
[ ! -e "$T" ] || { echo "$T already exists"; exit 1; }
for s in "$@"; do [ -d "$SRC/styles/$s" ] || { echo "no style '$s', see $SRC/styles/INDEX.md"; exit 1; }; done
mkdir -p "$T/styles" "$T/references"
cp -R "$SRC/core" "$T/core"
cp "$SRC/package.json" "$SRC/package-lock.json" "$SRC/LICENSE" "$T/"
rm -rf "$T/core/audio/openspeaker-tts.mjs" "$T/core/mcp" "$T/core/tests" "$T/core/trailer" "$T/core/scripts" "$T/core/repo-ingest.mjs" "$T/core/cli.mjs"
for f in director-playbook dual-aspect-qa retention-hooks; do cp "$SRC/skills/explainer-video/references/$f.md" "$T/references/"; done
for s in "$@"; do cp -R "$SRC/styles/$s" "$T/styles/"; done
if grep -rliE "renoise|openspeaker|utm_source" "$T"; then echo "sponsor text left in the files above, remove it first"; exit 1; fi
(cd "$T" && npm ci --ignore-scripts --no-audit --no-fund >/dev/null)
echo "ready: $T"

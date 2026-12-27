#!/bin/bash
# Render, master, copy and check ONE cut of a pure UI feature video, then run the full final check on it.
# Started detached by feature_video_queue.py make, so it outlives the 25-minute run that asked for it.
# Rendering uses the shared one-at-a-time queues: a configured second computer when free, otherwise the local queue.
# Args: <project folder name> <out dir> <16x9|9x16> <master file name> [check]   "check" = only the final check, on a master that exists
# Preserve failed cuts for review without changing their check results.
# Every check runs to the end, a failure stays recorded as a
# failure, and the video still gets its Discord copy for feature_video_queue.py review.
{
set -euo pipefail
export HOME=__HOME__ JOB_SCOPE=company FFMPEG_ENCODE_TIMEOUT_MS=5400000
export PATH="$HOME/.local/share/harness/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
V=__HARNESS_HOME__
PY=$HOME/.local/share/harness/venv/bin/python3
S=$V/x_System/Skills/marketing/create/video/_contracts/scripts
PROJ=$1 OUT=$2 TAG=$3 MASTER="$2/$4"
RAW=$OUT/raw-$TAG.mp4 DISC=$OUT/discord-$TAG.mp4
cd "$V"; mkdir -p "$OUT"
if [ "${5:-}" != check ]; then
echo "STEP render"
$PY x_System/Scripts/remote_render.py --label "$PROJ-$TAG" -- \
  npx --yes hyperframes@0.8.78 render "videos/$PROJ" -o "$RAW" --fps 60 --quality delivery --workers 3
echo "STEP master"
encode() {
  local I G W H FPS VKBPS AKBPS BPP D SRC FPSN L ARGS
  I=$(ffmpeg -hide_banner -nostats -i "$RAW" -af ebur128 -f null - 2>&1 | grep -E "^ +I:" | tail -1 | awk '{print $2}')
  G=$($PY -c "print(round(-20.0-($I),2))")
  read -r -a ARGS <<< "$($PY "$S/platform_master_args.py" "$RAW" | tr '\n' ' ')"
  ffmpeg -v error -y -i "$RAW" "${ARGS[@]}" -af "volume=${G}dB,alimiter=limit=0.79:level=false" -c:a aac -b:a 256k -movflags +faststart "$MASTER"
  D=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$MASTER")
  SRC=$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height,r_frame_rate -of csv=p=0 "$MASTER")
  FPSN=$($PY -c "n,d='$(cut -d, -f3 <<< "$SRC")'.split('/'); print(float(n)/float(d or 1))")
  eval "$($PY "$S/discord_copy_encode.py" "$D" 20447232 "$(cut -d, -f1 <<< "$SRC")" "$(cut -d, -f2 <<< "$SRC")" "$FPSN")"
  L=$(mktemp)
  ffmpeg -v error -y -i "$MASTER" -vf "scale=$W:$H:flags=lanczos,fps=$FPS" -c:v libx264 -preset medium -b:v "${VKBPS}k" -pass 1 -passlogfile "$L" -an -f mp4 /dev/null
  ffmpeg -v error -y -i "$MASTER" -vf "scale=$W:$H:flags=lanczos,fps=$FPS" -c:v libx264 -preset medium -b:v "${VKBPS}k" -pass 2 -passlogfile "$L" -pix_fmt yuv420p -c:a aac -b:a "${AKBPS}k" -movflags +faststart "$DISC"
  rm -f "$L"*
}
export -f encode; export PY S RAW MASTER DISC
$PY x_System/Scripts/render_lock.py run --label "$PROJ-$TAG encode" -- bash -c 'set -euo pipefail; encode'
fi
echo "STEP gate"
RC=0; $PY "$S/final_delivery_gate.py" "$V/videos/$PROJ" "$MASTER" --expect "${TAG/x/:}" --no-fail-fast || RC=$?
[ "$RC" -le 1 ] || { echo "STEP the final check could not run"; exit "$RC"; }
$PY "$S/stamp_discord_copy.py" "$MASTER" "$DISC"
[ "$RC" = 0 ] && echo "STEP passed" || echo "STEP failed checks, ready for review"
exit 0
}

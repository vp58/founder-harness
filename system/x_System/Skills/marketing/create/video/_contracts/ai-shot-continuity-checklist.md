# Continuity Checklist for AI-Generated Shot Sequences

Applies to every video assembled from generated shots (Pexo, Veo, Seedance, Kling or any successor).

Generated shots usually look right one by one and fail where they join: a shot too short to read, a pose that jumps, a character who swaps sides, a sound that lands late, light that changes between shots, a move with no landing.

## Before generation (prompt)

1. **One shot, one action, with the end pose written down.** Every shot prompt ends with the pose it finishes on, and the next shot starts on that pose ("ends: YourProduct crouched low, weight on left paw, facing left").
2. **Screen direction per shot.** State who is left and who is right in every shot, and name any shot where they swap (and why, for example "YourProduct lands behind them").
3. **Minimum shot length.** 12 frames (0.5s) for an insert, 24 frames for anything with action. Tell the vendor.
4. **Match cuts on action.** Where a cut falls mid-move, the outgoing shot ends partway through the move and the incoming shot picks it up from the same point.
5. **Keyframes at both ends when the engine supports it** (Veo `lastFrame`), per `product-character-anchoring.md`.
6. **Sound brief.** Every contact gets a hit sound on the contact frame. Name the frames if the vendor accepts it.

## After generation (edit pass)

Sample every frame at 8 fps across plus or minus 0.5s of every shot boundary (`ffmpeg select='gt(scene,0.25)'` finds the boundaries) and check each boundary for:

| Check | Fix without regenerating |
|---|---|
| Shot under 12 frames | Drop it, or slow it to 0.5s if it carries a beat |
| Pose or position jump | Trim to a matching pose, or a 3 to 4 frame directional motion blur whip across the cut |
| Screen direction flip | Mirror the shot (only when it carries no text or logos), or reorder |
| Unscripted outcome (knock-down, sitting, lying) | Trim the shot before it happens |
| Cut straight into an impact | 2 to 3 frame impact flash on the contact frame |
| Hit sound late or early | Slip that shot's audio so the transient lands within 2 frames of contact; add a hit where there is none |
| Hard audio edges | J-cut: the next shot's sound leads its picture by 2 frames |
| Brightness or colour jump | Per-shot colour balance measured on background pixels only (exclude the character), luminance matched between wides |
| Missing action (landing, turn) | Slow the last beat, then a short dip to black to mark the time jump |

Then run the drift gates again on the re-edit and watch it once at full speed with sound.

Reference implementation: keep your own re-edit script alongside the project.

## When the edit cannot fix it

Regenerate only the broken shot, anchored on the approved keyframe for its start and the next shot's first frame for its end. Regenerated shots cost vendor credits. Get approval before spending credits on regenerations.

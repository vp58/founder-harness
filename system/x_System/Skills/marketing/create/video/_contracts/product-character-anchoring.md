# YourProduct Character Anchoring for Generated Video

Applies to every YourProduct video that uses a generative video model (Veo, Seedance, Kling or any successor): recipe `product-character-veo` and any other recipe that animates YourProduct from stills.

Without this, small drift adds up from clip to clip until the character no longer looks like itself.

## The rules

1. **Approved keyframes are mandatory start frames.** Every keyframe the owner has seen (in the thread, the gallery or an animatic) is a mandatory anchor. Each clip starts on its beat's approved keyframe and, where the model supports it, ends on the next beat's approved keyframe (Veo `lastFrame`). A run that does not use every approved keyframe fails. Say which keyframes anchored which clip in the delivery.
2. **Never chain blindly.** Never start a clip on the previous clip's last frame. The last frame can guide the pose for continuity only, as a reference when composing a new keyframe. The look is always re-anchored from the bible.
3. **Re-feed Character Bible v2 on every frame and every clip.** Bible v2: the internal character bible page (reference images stored with the project assets). Use 2 to 4 of these every time: `turnaround-reference`, `user-front-reference`, one action pose, plus a pose that fits the shot.
   - Every new keyframe, including each native-aspect recompose, is generated image to image from those references plus the approved keyframe for the same beat.
   - Each video call carries them where the API allows. Veo 3.1 `referenceImages` is rejected on Lite, and on Lite and Fast it cannot be combined with a first frame (HTTP 400). There, the bible-anchored keyframes carry the look, and the prompt opens with the character lock.
4. **Missing keyframe for a beat or an aspect.** Generate it from the bible plus the nearest approved keyframe, check it against the bible, then use it. Never animate from an unchecked frame.
5. **Drift gate on every clip, before it is accepted.** Both must pass:
   - `_contracts/scripts/product_drift_color.py <clip> --main <the mascot's body colour> [--ban <a colour that must not appear in it>]`: catches colour drift.
   - `_contracts/scripts/product_drift_judge.py <clip> <approved keyframe>`: Gemini vision judge on 10 sampled frames against the bible sheet (`x_System/Attachments/product-brand-refs/product-bible-v2-drift-sheet.jpg`). It fails on any of these: 3D or muscular body, navy or costume look, wrong face colours, lying down or on all fours, or ANY on-screen text.
   - Reject means regenerate the clip from its anchors. Never cut a rejected clip in. Keep rejects as `*-rejected-*` for the record.
6. **One more human check at the cut.** Pull one frame per second from each master and refuse to upload if any second is off model.
7. **Prompt hygiene.** Camera words from a script ("EXTREME SLOW MOTION", "WIDE SHOT") get rendered as on-screen text. Every clip prompt states that there is no on-screen text of any kind, and that those phrases are camera directions only.

8. **Character limits go in the prompt and the reference frames.** Whatever the character guide says the character never does, holds or wears must be absent from every reference picture too, because the models copy what they see.

## Reference implementation

Build it as four small steps: a script that animates from the first and last approved keyframe with the character lock; a runner with the gates, one retry and a hard spend cap; a recompose step for the tall version from the approved wide frames; and an assembly step.

Veo list prices (Gemini API, per second of output):

| Model | 720p | 1080p |
|---|---|---|
| Veo 3.1 Lite | $0.05 | $0.08 |
| Veo 3.1 Fast | $0.10 | $0.12 |
| Veo 3.1 Standard | $0.40 | $0.40 |

- **Quotas:** each tier has its own daily quota on the single `gemini-api-key`, resetting at midnight Pacific.
- **Clip length:** Lite with a last frame needs `durationSeconds` 8. Fast at 1080p also needs 8.

## Model ids

Do not use the discontinued Gemini API preview ids (`veo-3.1-*-generate-preview`). See `veo-model-status.md` for the documented replacements (`gemini-omni-1.2-flash` on the Gemini API, or `veo-3.1-*-generate-001` on Gemini Enterprise) and the list-only check. Prices must be confirmed live before use. Every paid run still goes through `paid-generation-preflight.md`.

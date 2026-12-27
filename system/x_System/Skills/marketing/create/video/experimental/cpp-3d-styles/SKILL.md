---
name: cpp-3d-styles
description: "Cinematic 3D shots rendered entirely from C++ code at no generation cost. Use for code-built 3D b-roll, hero shots and looks (wet streets, paper theatre, stop motion, print, miniature, optics) picked from 630 working examples, and as a style source when a brief needs a 3D or filmic look."
metadata:
  version: 1.1
  last_updated: 2026-12-26
  lane: candidate
  engine: cpp
  look: cpp-3d-styles
---

# C++ 3D styles (candidate)

630 six-second films, each with a written recipe and the C++ that draws it, by Peter Gostev
([repo](https://github.com/petergpt/cpp-3d-styles), [viewer](https://cpp-3d-styles.petergostev.chatgpt.site/), MIT).
It gives us filmic 3D shots with lighting,
reflections and depth on our own machine, with no video-model credits. HyperFrames and Remotion do not do this well.

- Example location for the pinned copy outside the vault: `~/Code/video-pipeline-vendors/2026-12-20/cpp-3d-styles`, commit `21d98c164488e72c8a36d21b4824247d39ea9118`.
- Review the source, scripts and shell files before use and whenever the pin changes. Verify there are no network calls, no credential reads and no launches beyond `clang++`,
  `ffmpeg`, `ffprobe` and `bash`. Verify that writes stay in the extracted folder.
- Needs only `clang++` (C++20), `ffmpeg` and Python 3.9 or later. Check each on the computer that renders.
- If you use a second computer, keep the same pinned copy and `adaptations/` at the same path on every computer you use.
  When the pin changes, use `rsync` to push the new copy from this computer. Do not initiate connections from another computer to this computer.

## Steps

1. **Find a look.** Search by material, light or movement, never by plot:
   `cd ~/Code/video-pipeline-vendors/2026-12-20/cpp-3d-styles && python3 -I styles.py find "rain soaked neon reflections"`.
   `show 503` prints one recipe. Open only the chosen example.
2. **Extract a working copy** into a scratch folder from `x_System/Scripts/video_work_path.py scratch <job>`:
   `python3 -I styles.py extract 503 <folder>/study-503`. Never edit the pinned copy.
3. **Brief the build model** with STORY, FEEL, LOOK, LIMITS and CHECK (video `SKILL.md`, "Build model", point 5). Launch it with the argv from
   `_contracts/scripts/video_model.py codex-cmd`, but replace the sandbox with `workspace-write`, since it is compiling third-party code.
   Say what to keep from the recipe's `entry.keep` and what to replace from `entry.change`.
4. **Compose for the real shape.** Every library example is 1024x576 at 24 fps, and its printer only makes 16:9. A vertical cut needs its own
   `main` that takes width and height, and its own framing. Never crop or rotate a 16:9 shot.
5. **Contact sheet and grey block-out first**, at nine frames. A stranger must be able to say what is happening before any detail work starts.
6. **One-flaw-per-pass realism loop (`reference/3d-realism-pass.md`)**, fixing one CGI flaw per round in strict order (light and shadows first, then materials/specularity, camera/framing, secondary motion/contacts, color/atmosphere), at most 3 full render rounds. Compare every pass side by side with `_contracts/scripts/cgi_compare.py --before <prev> --after <next> --pass-stage <stage> --label "<flaw>"` (outputs go to `~/VideoWork/scratch/cgi-compare/`, never git). Cap render processes at 8 and use fewer if needed to leave capacity for other jobs.
7. **Gate it as a film (plus opt-in 3D / loop / X checks).** `final_delivery_gate.py` reads only HyperFrames and Remotion projects. A standalone C++ cut uses
   `formats/cinematic-live-action-ad/scripts/film_qa.py` plus `_contracts/scripts/still_space_qa.py`. Set loudness to -16 LUFS first.
   - For determinism, looping shots, or kinematics/contact checks: run `_contracts/scripts/loop_kinematics_qa.py` (`--repeat`, `--loop`, `--kinematics`).
   - Before posting thin-line or fine-detail shots to X: run `_contracts/scripts/x_compress_qa.py <master.mp4> --crop-out ~/VideoWork/scratch/<job>/x-3m-crop.png`.
8. **Finish in the normal pipeline.** Use the MP4 as a clip inside a HyperFrames or Remotion project (captions, voice, music, end card), so the
   delivery gate, brand rules and Video Lab steps apply as usual.

## Review checklist

"The van is already here": 8 s, native 1080x1920, adapted from style 503 (wet streets at night), unbranded, sound also made in code.

- Run `film_qa.py` and `still_space_qa.py`. Obtain the owner's approval before promotion.
- Check that the story reads without words, the composition fits the intended aspect ratio and reflections look convincing.
- Check for unintended clipping at frame edges, unnatural turns and artificial-looking surfaces in close-ups.


## Limits

- Never the base for a YourCompany video (`hf-studio-cut` stays the default) and never a replacement for live-action YourProduct ads
  (`cinematic-live-action-ad` stays the default). Use it for a shot or a look inside them, or for an unbranded piece.
- No YourProduct character from this library. YourProduct follows `_contracts/product-character-anchoring.md`.
- Library scenes carry invented shop names and signs. Remove all lettering that is not ours.
- Keep the MIT notice with any copied source.

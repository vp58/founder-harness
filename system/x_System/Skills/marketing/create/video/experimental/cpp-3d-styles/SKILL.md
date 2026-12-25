---
name: cpp-3d-styles
description: "Cinematic 3D shots rendered entirely from C++ code at no generation cost. Use for code-built 3D b-roll, hero shots and looks (wet streets, paper theatre, stop motion, print, miniature, optics) picked from 630 working examples, and as a style source when a brief needs a 3D or filmic look."
metadata:
  version: 1.0
  last_updated: 2026-12-20
  lane: candidate
  engine: cpp
  look: cpp-3d-styles
---

# C++ 3D styles (candidate)

630 six-second films, each with a written recipe and the C++ that draws it, by Peter Gostev
([repo](https://github.com/petergpt/cpp-3d-styles), [viewer](https://cpp-3d-styles.petergostev.chatgpt.site/), MIT). Added as a candidate
after public repo review. It gives us filmic 3D shots with lighting,
reflections and depth on our own machine, with no video-model credits. HyperFrames and Remotion do not do this well.

- Pinned copy, outside the vault: `~/Code/video-pipeline-vendors/2026-12-20/cpp-3d-styles`, commit `21d98c164488e72c8a36d21b4824247d39ea9118`.
- Review source, scripts and shell files for network calls, credential reads and launches beyond `clang++`,
  `ffmpeg`, `ffprobe` and `bash`. Verify that writes stay in the extracted folder. Repeat the review before moving the pin.
- Needs only `clang++` (C++20), `ffmpeg` and Python 3.9 or later. Check each on the computer that renders.

  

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
5. **Contact sheet first**, at nine frames. A stranger must be able to say what is happening before any detail work starts.
6. **Render, watch, fix**, at most 3 rounds. Limit concurrent render processes to the capacity available after accounting for other jobs.
7. **Gate it as a film.** `final_delivery_gate.py` reads only HyperFrames and Remotion projects. A standalone C++ cut uses
   `formats/cinematic-live-action-ad/scripts/film_qa.py` plus `_contracts/scripts/still_space_qa.py`. Set loudness to -16 LUFS first.
8. **Finish in the normal pipeline.** Use the MP4 as a clip inside a HyperFrames or Remotion project (captions, voice, music, end card), so the
   delivery gate, brand rules and Video Lab steps apply as usual.

## Visual quality checks

"The van is already here": 8 s, native 1080x1920, adapted from style 503 (wet streets at night), unbranded, sound also made in code.
- GPT-6.3 Astra at medium effort took 10.5 minutes from brief to film, in two render rounds. The last full render took 132 s with six workers.
- Passed `film_qa.py` (8 of 8 checks) and `still_space_qa.py`. Approved in review: recorded as inferred 4/5 in Video Lab and `registry.json`, promoted from Experimental to Candidate. Not yet run against a Production control on TB-AD.
- Good: the story reads without words, real vertical framing, convincing wet road and reflections.
- Check for edge clipping during turns, natural turning radii and convincing surface detail in close-ups.


## Limits

- Never the base for a YourCompany video (`hf-studio-cut` stays the default) and never a replacement for live-action YourProduct ads
  (`cinematic-live-action-ad` stays the default). Use it for a shot or a look inside them, or for an unbranded piece.
- No YourProduct character from this library. YourProduct follows `_contracts/product-character-anchoring.md`.
- Library scenes carry invented shop names and signs. Remove all lettering that is not ours.
- Keep the MIT notice with any copied source.

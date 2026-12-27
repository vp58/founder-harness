# 3D Realism Pass Playbook (One Flaw Per Pass)

Applies to code-rendered 3D, Three.js, C++ 3D (`experimental/cpp-3d-styles`), narrated 3D/canvas explainers (`experimental/explainer-styles`), and looping web hero animations. If you use `hf-studio-cut` v4 for 2D pure-UI YourCompany feature videos, that workflow stays unchanged.

## Core Rule: Fix One Flaw Per Pass, Verify Side by Side

Changing lighting, materials, camera, and post-processing in the same edit hides which change helped and which change caused a regression. Every 3D look-dev round isolates **one flaw**, follows the strict stage order below, and proves the improvement side by side with `_contracts/scripts/cgi_compare.py`.

## Stage 0: Grey Block-Out Before Any Look-Dev

Before touching textures, shaders, bloom, or color grade:
1. Render flat untextured clay/grey stills at key beats (opening, hero action, close).
2. Confirm real-world object scale, silhouette clarity, and clear negative space.
3. Confirm a stranger can tell what is happening in one glance. If the silhouette fails in flat grey, shaders will not save it.

## Strict 5-Stage Fix Order

Always resolve the highest-priority open flaw first. Do not skip down to color or bloom while light and contact shadows are broken.

### 1. Light and Shadows First (`--pass-stage light-shadows`)
- **Single motivated key light:** Establish clear light direction and a readable light-to-shadow ratio instead of flat uniform fill.
- **Grounded contact shadows / ambient occlusion:** Every object resting on a floor, desk, or road must cast a tight dark contact shadow right at the seam. Floating objects are the number-one CGI giveaway.
- **Shadow softness matches light size:** Hard sun throws crisp shadows; softbox or overcast sky throws soft penumbrae.
- **Rim or catchlight separation:** Separate dark hero silhouettes from dark backgrounds without turning the whole scene flat.

### 2. Materials and Specularity (`--pass-stage materials`)
- **Break uniform roughness:** Real surfaces never have one constant gloss value across a whole plane. Add subtle roughness variation or texture breakup so walls, roads, and plastics do not look like bare primitives.
- **Micro-bevel hard edges:** Real metal, glass, and molded plastic never meet at razor-sharp 0 mm corners. Add slight edge bevels or normal rounding so edges catch thin specular highlights.
- **Subtle wear and imperfection:** Match surface grain, anisotropy, and reflectivity to real physical materials (dielectric vs conductor) instead of metallic-looking plastic.

### 3. Camera and Framing (`--pass-stage camera`)
- **Real lens behavior:** Choose a deliberate focal length (35 mm environmental, 50 mm natural, 85 mm compressed hero) rather than wide distorted defaults.
- **Edge and safe-zone clearance:** Confirm moving objects do not accidentally clip the frame edge (or vertical platform UI zones in 9:16).
- **Restrained depth of field:** Keep the hero crisp; avoid heavy toy-miniature blur unless miniature scale is the goal.

### 4. Secondary Motion and Contact Points (`--pass-stage motion-contact`)
- **Zero sliding contact points:** Feet, tires, pedestals, and resting props must stay planted during stance intervals. Verify mathematically with `_contracts/scripts/loop_kinematics_qa.py --kinematics --probe probe.json` (default tolerance: drift <= 1% of `hero_size`).
- **No velocity snaps or jerk kinks:** Catch accidental teleports, hard stops, or sharp curve corners outside declared impact `hits` via `loop_kinematics_qa.py --kinematics`.
- **Weight and secondary follow-through:** Heavy bodies accelerate and settle with inertia; loose parts, cloth, fluid, or particles lag slightly behind primary motion.
- **Determinism and seamless loop check:** For looping hero clips, verify same-frame repeatability (`loop_kinematics_qa.py --repeat`) and first-to-last frame continuity (`loop_kinematics_qa.py --loop`).

### 5. Color and Atmosphere (`--pass-stage color-atmosphere`)
- **Cohesive color temperature:** Balance warm key light against cooler shadow fill (or intentional monochrome/brand restraint).
- **Depth falloff:** Add subtle atmospheric haze or contrast roll-off on distant geometry so foreground separates from background.
- **Filmic tone mapping and restraint:** Protect highlight roll-off and shadow detail; keep bloom subtle and avoid crushed pure-black or clipped pure-white regions.

## The Per-Pass Verification Loop

For every polish round `N`:
1. Name **one specific flaw** from the earliest open stage above.
2. Edit **only** the code/parameters that address that flaw, then re-render the check still or clip.
3. Generate a labeled side-by-side `hstack` diff and SSIM delta (outputs stay outside tracked git folders, defaulting to `~/VideoWork/scratch/cgi-compare/`):
   ```bash
   python3 x_System/Skills/marketing/create/video/_contracts/scripts/cgi_compare.py \
     --before ~/VideoWork/scratch/<job>/pass0.png \
     --after ~/VideoWork/scratch/<job>/pass1.png \
     --pass-stage light-shadows \
     --label "Pass 1: ground van tires with contact AO shadow"
   ```
   For motion comparisons, pass two MP4s directly (or `--mode image --at 2.0` to inspect one timestamp).
4. Inspect the side-by-side output using the **4 Fast Visual Diagnostics**:
   - **120 px squint test:** Shrink the frame to 120 px wide. Do the focal subject, light direction, and primary shapes still read cleanly?
   - **Greyscale value check:** Strip color mentally or in preview. Is foreground-to-background contrast clear in luminance alone?
   - **Horizontal flip test:** Mirror left to right. Does unbalanced weight or awkward lean jump out immediately?
   - **100% corner and contact crop:** Inspect frame corners and object-to-ground seams at 1:1 scale for edge clipping, aliasing, or floating gaps.
5. **Keep or revert:** Keep pass `N` only if the target flaw clearly improved without regressing any earlier stage. Record the SSIM delta so unintentional full-frame shifts are spotted immediately.

## Pre-Upload Social Check (Thin Lines on X)

Before publishing any 3D, Three.js, or fine-line motion graphic to X, run the `3M` bitrate survival test and inspect a zoomed hairline crop:
```bash
python3 x_System/Skills/marketing/create/video/_contracts/scripts/x_compress_qa.py \
  ~/VideoWork/masters/<job>/master.mp4 \
  --crop-out ~/VideoWork/scratch/<job>/x-3m-crop.png
```
If thin lines smear or vanish under `3M` H.264 compression, thicken 1 px strokes to >= 2 px, boost stroke contrast, or reduce fine background grain competing for bitrate.

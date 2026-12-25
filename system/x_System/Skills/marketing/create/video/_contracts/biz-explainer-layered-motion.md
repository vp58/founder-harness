# Business Explainer: Layered 2D Motion (RETIRED, see biz-explainer-motion-design.md)

The brief requires visible motion within each illustrated scene.
A still board with a push-in and dissolves (Ken Burns) is NOT animation and fails this series.

## Route selection

- **Pexo:** verify plan access and available credits before scheduling generation.
- **Veo:** when troubleshooting 404 responses, check the retirement of the Gemini API preview ids (`veo-3.1-generate-preview`, `veo-3.1-fast-generate-preview`, `veo-3.1-lite-generate-preview`) on October 22, 2026. Documented replacements are Gemini Omni Flash (`gemini-omni-1.2-flash`) or Veo 3.1 GA ids on Gemini Enterprise (`veo-3.1-generate-001` and the Fast/Lite `-001` ids). Verify model availability with the configured key before use. See `veo-model-status.md`. Do not generate a paid clip from this retired contract.
- **Sora:** verify video model access for the configured OpenAI or Azure account.
- **Chosen:** layered 2D animation in HyperFrames. It preserves the approved artwork without regenerating faces.
- If image-to-video generation is available, the per-board motion briefs are ready in `videos/biz-daily-shared/motion_briefs.py`, `veo_shot.py` and `pexo_shots.py`.

## Method, per board and per aspect

1. Upscale the approved board to 1920x1080 or 1080x1920 (`motion/layers.py` does the crop the same way `build_boards.py` frames it).
2. Write down coordinates from a 100 px grid overlay: each moving object, each head (ellipse plus neck pivot), each moving hand (skin by HSV plus a pen or tool axis line).
3. `layers.py` cuts each piece as a feathered RGBA layer. It rebuilds the board under the piece (board-texture fill for open background, Telea inpaint for small areas under hands), so moving a piece never shows a ghost copy.
4. `comp.py` writes the HyperFrames composition: a plate, layers and GSAP motion that matches the narration (write, slam, topple, turn, nod, point, gears spin, papers fly), chalk-dust bursts, SVG chalk strokes drawn on (signatures, seals, ticks, cracks), and a gentle camera push.
5. Every board needs at least two characters or objects that move with intent. Heads move 2 to 5 degrees around the neck pivot, and hands travel at most about 30 px, so no inpaint seam shows.
6. QA at 1 fps plus zoomed crops around every moving layer. Fail on any ghost outline, dark box behind a layer, seam across a tie or collar, or visible smear. Then `final_delivery_gate.py` as usual.

## Reference

The first passing example is the SOX Section 302 signing scene test (stamp slam, signature, seal, nods), 12 s, in 16:9 and 9:16. Its layers are in `x_System/Attachments/business-explainer-art/sox-motion/`.

---
name: higgsfield
description: "Experimental Higgsfield provider option for the video router. Check connector availability before use. Tool inventory (free lookups, paid generation, never-use tools) below. Behind the paid-generation preflight. Do not spend beyond plan credits or sign up in this skill."
lane: experimental
engine: higgsfield
version: 1.3
last_updated: 2026-12-26
---

> **Google AI Ultra.** If the owner has Google AI Ultra and the shot is provider-flexible, check direct Flow/Veo before a new paid route or on confirmed Higgsfield shortage or outage. Follow [the independent fallback check](../../_contracts/paid-generation-preflight.md#google-ai-ultra). This is not Veo via Higgsfield. Never switch a pinned model, bypass a pause, or resubmit an unresolved job.

# Higgsfield (Experimental provider)

> Connection, accounts, sign-in and verification live in `x_System/Skills/utilities/api/higgsfield-api/SKILL.md`. This file only covers Higgsfield as a video-router provider option.

**Higgsfield** is a hosted video studio that sits on top of several generative models (often Seedance and Kling). It is known for keeping a character consistent across shots (Soul ID) and, in some agent setups, for analyzing a reference ad and then generating a similar 9:16 cut.

Manage the provider connection separately from the routing skill. This skill only adds Higgsfield as a provider option in the vault video system.

> **Connector reference.** Tool names, credit prices and the full film pipeline are in `../../formats/cinematic-live-action-ad/SKILL.md`. Seedance 2.5 supports draft mode (`draft: true`, 480p, finalize with `draft_job_id`). For a free quote, pass `"get_cost": true` inside `params` on `generate_video`.

## Rules

1. Experimental only. Never a YourCompany or daily-explainer default.
2. Every generate call waits on the paid-generation preflight (`../../_contracts/paid-generation-preflight.md`) and the owner's yes on that estimate.
3. Do not sign up, store a password, or spend from this skill.
4. Do not invent tool names. When the connector is live, list the real tools here (name, what it does, whether it spends), then use only those tools.
5. Character work still follows `product-character-anchoring.md` and the continuity checklist. Finished films still go through HyperFrames when we need brand typography, captions, or native aspect rebuilds, then the usual QA gates and Video Lab.

## Tool inventory

Read with the free `python3 x_System/Scripts/higgsfield_bridge.py tools` on a configured host (no generate call, no credits). Re-run that command before relying on a tool not listed here. Full model prices and the film pipeline stay in `../../formats/cinematic-live-action-ad/SKILL.md`.

**Free lookups and quotes (safe to call any time):**

- `balance`, `transactions`, `show_plans_and_credits`, `get_account_overview`: plan, credits, history.
- `estimate_image_cost`, `estimate_video_cost`, `estimate_audio_cost`: price a request with the same `params` as the generate call. Same job as `"get_cost": true` inside `params`; use either for the preflight.
- `models_explore`, `get_presets`, `get_preset_instructions`, `list_voices`, `search_sound_effects`, `preview_sound_effect`, `visual_effects_list`, `visual_effects_samples`, `animation_actions`, `marketing_list_avatars`, `marketing_studio_v2_presets`, `marketing_studio_v2_costs`, `ads_studio_quote`, `editing_room_get_prices`, `gpu_job_quote`: catalogs and quotes.
- `job_status`, `jobs_wait`, `job_display`, `show_generations`, `show_generation_by_ids`, `list_projects`, `list_folders`, `list_project_assets`, `get_project`, `list_workspaces`, `get_preferences`: read job and project state.

**Paid generation (plan credits; preflight rules apply):**

- `generate_image`, `generate_video`, `generate_audio` and their `_batch` forms (1 to 12 jobs in parallel; the batch forms are what the cinematic recipe uses).
- `upscale_image`, `upscale_video`, `remove_background`, `outpaint_image`, `reframe`, `motion_control`, `voice_change`, `create_voice`, `separate_stems`, `generate_3d`.
- Bundled studios that spend: `marketing_studio_v2_create`, `ads_studio_generate`, `ai_influencer_generate`, `execute_preset`, `scene_builder_3d_generate_video`, `scene_builder_3d_generate_angles`, `editing_room_render_timeline`, `video_analysis_create`, `gpu_generate`, `gpu_job_start`.

**Never call from an agent (billing, one-way or outbound):**

- Billing and plan: `confirm_billing_purchase`, `cancel_trial_auto_renewal`, `confirm_trial_cancel`, `gpu_rent`, `gpu_rental_*`. Payments gate: report to the owner, never execute.
- Publishing or posting outside the vault (send and live-page gates): `tiktok_publish`, `tiktok_prepare_publish`, `tiktok_connect`, `meta_ads_write`, `meta_ads_connect`, `publish_project`, `publish_website`, `deploy_website`, `publish_katana_preset`, `publish_playable_game`, `participate_in_contest`, `share_project`, `update_project_sharing`.
- Destructive: `delete_project`, `delete_folder`, `elements_delete`, `archive_project`, `unpublish_project`.

## What Higgsfield is useful for

Example uses include Kling 3.0 clips, GPT Image 2.6 stills and ElevenLabs v4 audio. Typical jobs:

- Generate short UGC or product motion clips, often via Seedance, with a consistent face or character.
- Image-to-video from an approved still.
- Optional: break down a reference ad (pacing, shots) to plan a variant. That is planning, not a license to copy someone else's ad.
- Act as one provider behind the Seedance/Kling add-on recipe (`experimental/seedance-kling-addon`).

## Muse Video 2

- Model id `muse_video_2_0`, Meta. Supports 4 to 30 seconds, native 720p with audio and 9:16. Obtain a current quote before generation.
- It takes `image_references` only (up to 20), not a start frame. Shot 1 still opened almost exactly on its storyboard frame. Say in the prompt which image belongs to which shot.
- It holds three shots, an upright YourProduct and the neckerchief in one pass, and speaks a short quoted line clearly.
- It copies the face in the storyboard frames, so an off-model keyframe gives an off-model clip. Check keyframes against Character Bible V2 first.
- It did not render in-shot transformations (carpet to lava): they became hard cuts. Fast background people smear.
- Do not apply `product_drift_color.py` to photoreal characters without validating it against approved reference frames. Read the frames by eye. `product_drift_judge.py` also expects flat 2D art, so it does not apply.
- Raw loudness ran from -29 to -17 LUFS, so level to -16 before `film_qa.py`.

## Keeping the inventory current

1. Re-run `higgsfield_bridge.py tools` when a needed capability is missing; the tool count grows.
2. Classify any new tool as free lookup, paid generation or never-use before first use, and add it above.
3. Example preflight prices (model, seconds, credits) live in the cinematic skill's Prices section.

## Reference workflow: consistent animated characters

Use a consistent style and reference set across an animated series. Techniques worth reusing for YourProduct ads:

1. **Style first, as a skill.** Feed 5 to 10 inspiration frames to Claude, get one detailed style description (line work, shapes, proportions, color, shading), and save it as a master style skill. Every later prompt calls it, so every ad in a batch shares one look.
2. **Supporting skills.** Separate character sheet, location plate, prop and animation prompt skills, all built on the master style.
3. **Character sheet, then lock.** Generate the character sheet in Higgsfield image (Nano Banana 2.1, 16:9 or 9:16, 4K), fix outfit or details by image edit with the sheet as reference, then lock it. For YourProduct, this is the approved mascot sheet from `product-character-anchoring.md`.
4. **Scene stills before video.** Combine the character sheets, location plate and props into one start frame image first, then animate from it.
5. **Video call inputs.** Start frame, the same image again as a location reference, every character sheet, and a short voice reference per speaking character (under 10 s). Prompt states static camera, image description, performance and dialogue.
6. **Draft mode first.** Generate in 480p draft to judge the shot cheaply, upscale to 1080p only for the take we keep.
7. **Continuity past the clip limit.** Cut the last 3 s of the previous clip, upload it as a motion reference for the next clip, keep every other reference the same.
8. **One model per series.** Do not switch models mid-batch, because each model renders the style differently.

All generation still waits on the paid-generation preflight and the owner's yes. I could not confirm from the connector tool list that draft mode or voice references are exposed through the MCP. Check the live tool list before planning around them.

## Reference workflow: 12 camera movements plus Character and Location sheets (HeyGen Computer)

This workflow combines 12 named camera movements with a 4-view Character Sheet and a 6-panel Location Sheet. Full playbook, prompt rules, and executable library live in `../../formats/cinematic-live-action-ad/reference/heygen-12-camera-moves-2026-12.md` and `../../formats/cinematic-live-action-ad/scripts/camera_moves.py` (Hard Rule 31):

1. **Generate dual Round 0 sheets for dynamic camera shots:** a 4-view Character Sheet (3/4 portrait + front, walking side profile, back) and a 6-panel multi-angle Location Sheet (`char_sheet()` and `loc_sheet()` in `videos/product-pm9-shared/films.py`, check current generation costs for `gpt_image_2_6` or Azure during preflight).
2. **Pass both sheets into multi-reference calls:** pass both sheet job IDs in `medias` for start frames (`pm9.py` multi-ref lists), and pass them in `image_references` on `muse_video_2_0` (which accepts up to 20 references) or `seedance` clips when orbiting, craning, or tracking through 180 to 360 degrees.
3. **Recall from the 12 moves instead of defaulting every clip to locked-off:** `/Vertical Arc`, `/Backward Tracking`, `/Crane Down`, `/POV`, `/Backward Orbit`, `/Dolly In`, `/Fly-through`, `/360° Arc`, `/Selfie`, `/Tilt`, `/Side Tracking`, `/Drone`. Expand slash tokens into plain cinematography prose with `camera_moves.py compose` (never paste raw slash strings into video prompts), keep readable sign-plate shots text-safe, and lint with `pm9.py camcheck <n>` before spending plan credits.

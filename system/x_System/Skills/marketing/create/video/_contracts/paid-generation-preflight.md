# Paid generation preflight

Rule: before any paid video generation run, estimate the cost, stay under a hard spending cap, and get the owner's explicit OK.

This is a shared layer of the video router (`marketing/create/video/SKILL.md`). It applies to every recipe, including Experimental ones.

## What counts as a paid video run

Any call that generates moving video clips or talking-head ads and is billed per second, per clip, per credit, or per subscription spend. That includes:

- Google Veo and Gemini Omni Flash video
- Seedance, Kling, Sora, Runway, Hailuo, Grok video
- Pexo, varg, Arcads, Pika, Creatify, Higgsfield, fal.ai, or any other video API or hosted UGC tool
- Retakes, extensions, and upscales of those clips

This preflight does **not** cover:

- HyperFrames or Remotion renders on a local machine (no per-clip video-model bill)
- Voice narration already covered by an existing subscription
- Still-image generation (`marketing/create/image`), unless the owner asks to cap that too

If you are unsure, treat it as paid and stop.

## Google AI Ultra

For an authorized trial, record the observed result with `python3 x_System/Assistant/router/route.py ultra` using the usage log instructions in `automations/subscription-router/SKILL.md`. This is not a live allowance check.

Avoid an unnecessary purchase without paying twice or sending material to an unauthorized account. Apply this check before choosing another paid vendor, not just when the renderer changes.

1. Reuse approved footage first. For an unpinned public establishing shot, cutaway or neutral plate, compare direct Google Flow/Veo with the planned provider. If Higgsfield is confirmed unavailable or short on plan credits before submission, check Flow first. For a still, use the image router. Never substitute for real UI, a protected launch asset, a locked character or an explicit model requirement. A project cap, pause, safety refusal, privacy restriction or permission error means stop.
2. Reconcile prior requests, receipts, downloads and pending jobs before retrying. A timeout is not an outage. Verify the exact inputs are approved for the account you plan to use. Check the live model, region, reference support, aspect, duration, download rights, marks, remaining included allowance and overages off. Unknown means hold. Neither Veo through Higgsfield nor a Gemini API key proves Ultra access. Do not buy credits.
3. Prepare a separate estimate below, even at $0 incremental cost. Record units including retakes, observed balance with time, provider, account, shot IDs, compatibility and prior submission status. Require exact approval of the new route, inputs and estimate. Without an approved interface, hand off the plan only. Never upload or dispatch on the basis of a queue marker. After approved use, log the receipt and remaining units, inspect motion and fidelity, then run normal audio, edit, format, QA and delivery gates.

**Cinematic queue.** When blocked, the worker writes its normal blocked/NN.json with reason, stop_queue true, provider "higgsfield", failure ("outage", "shortage" or another reason), and submission ("none" only when confirmed, otherwise "unknown" or "pending"). The runner pauses for review. A last recorded balance below the floor prompts a live recheck, not a claim of exhaustion. Resolve the original job and document the decision before archiving the marker and resuming under existing authorization. PAUSED.json always wins.

## Hard cap

Default cap: **a fixed amount per production run** (one brief, including planned retakes), set by the owner.

The owner can name a different cap when they approve a specific estimate. Never raise the cap yourself. If the estimate is above the cap, stop and ask them to raise it or shrink the job.

## What you must present before any call

Write the estimate in the working thread and in the project folder as `PAID-PREFLIGHT.md` (or run `_contracts/scripts/paid_generation_preflight.py`). Include:

1. Recipe id and why a paid model is needed (paid clips are an add-on, never the base, for studio work and recurring explainers).
2. Provider, exact model id, resolution, duration, and number of clips including planned retakes.
3. Unit price and the **all-in estimate** (clips + retakes + any audio or lip-sync that is billed).
4. The cap in force and whether the estimate fits.
5. What happens if the model is blocked or 404s (no silent fallback to another paid provider).
6. A clear ask: "OK to spend up to $X on this run, cap $Y?"

Then **end the turn**. Do not start the job in the same response.

## Approval

Approval is the owner saying yes to that estimate (in the thread, or by writing `approved: yes` plus their name and the dollar cap in the preflight file). An earlier "go ahead and make videos" does not cover a later paid run. Cloud steps may be prepared, but the paid generate call waits.

Record the approval in the preflight file and in the Video Lab "how" line: model, seconds, estimate, cap, and who approved it.

## Script gate

`_contracts/scripts/paid_generation_preflight.py` writes or checks the preflight file. Any new or updated generation script should call it and refuse to spend when the status is not `approved`. Existing scripts that still default to shut-down Veo preview ids must also fail closed (see `veo-model-status.md`).

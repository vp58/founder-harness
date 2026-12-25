#!/usr/bin/env python3
"""
character_qa.py - Anatomy and consistency QA gate for character images.

HEADLINE P0 RULE: a character image must NEVER have more than four paws.
paw_count > 4 is a HARD FAIL (exit code 2). This is the most common AI artifact
(duplicated or extra limbs/paws on a four-legged mascot like the YourProduct mascot).

The paw count is NOT trusted from a single vision pass. A 5th paw frequently
blends into the body and reads as 4 on one look. To make the gate reliable the
paw count comes from MULTIPLE independent full-frame passes PLUS one leg-region
crop pass, and the STRICTEST (max) count wins. If any reliable signal shows
paw_count > 4, the image hard-fails. (This mirrors the proven approach in the
standalone paw-audit script that caught the 5-paw images the old
single-pass gate let through.)

Additional HARD checks (an animal mascot, not a human, and uses real devices):
- PAWS NOT HANDS / MALFORMED LIMB: fail if the character has human-like hands or
  fingers instead of paws, or any malformed / broken / fused paw or limb.
- NO BACK-OF-LID SCREEN: if the image contains a laptop or tablet, fail if a
  screen / display is rendered on the OUTWARD (back) face of the lid. The outside
  of the lid should be a solid shell or a logo, never a glowing display.

Also flags: extra/missing legs, extra eyes, malformed face, duplicated or merged
body parts, off-model drift versus the brand reference.

Vision check runs on the Claude subscription, then Codex (x_System/Scripts/subscription_vision.py).
It never calls a paid API. Returns a structured JSON
verdict on stdout and sets the exit code so it is usable as a gate in a generate
loop or from a shell.

Usage:
  python3 character_qa.py --image /path/to/img.png [--reference /path/ref.png] \
      [--expected-paws 4] [--character "brand mascot"] [--model sonnet] \
      [--json-out /tmp/verdict.json] [--paw-passes 3]

Exit codes:
  0  PASS (all anatomy checks ok, on-model)
  2  FAIL (paw_count > expected, paws-not-hands/malformed limb, back-of-lid
         screen, or other hard anatomy error, or off-model)
  3  ERROR (could not run the check: missing file, judge unreachable)
"""
import argparse
import base64
import io
import json
import os
import sys
import tempfile

# Paw-count reliability knobs (mirror an earlier paw audit that proved robust).
N_FULL_PASSES = 3          # independent full-frame paw-count passes
LEG_CROP_PASSES = 1        # lower-region crop passes
PAW_PASS_TEMP = 0.4        # nonzero so the independent passes vary slightly

SYSTEM_PROMPT = (
    "You are a strict anatomy and brand-consistency QA inspector for cartoon "
    "character / mascot images. You look ONLY at what is actually rendered in "
    "the image, count carefully, and never assume. You return ONLY valid JSON, "
    "no prose, no markdown fences."
)

EGG_MOTIF_EXCLUSION = (
    " ANATOMICAL PAWS vs EGG MOTIFS: YourProduct content carries an Easter egg, a paw-print "
    "or mascot silhouette MOTIF integrated into the scene or character (a flower "
    "shape, a tattoo, a fabric pattern, a cloud, a shadow, a coffee stain, a sign, "
    "a sticker). Such motifs are NOT paws. Count ONLY anatomical paws attached to "
    "the character's own limbs. Never count a printed, drawn, patterned or "
    "decorative paw-print shape, wherever it appears, as a paw."
)

PAW_SYSTEM_PROMPT = (
    "You are a strict anatomy QA inspector for a cartoon four-legged animal mascot. "
    "You count ONLY what is actually rendered. A normal four-legged mascot has EXACTLY 4 paws "
    "(feet). Extra, duplicated, merged, or ghosted paws are a common AI artifact "
    "and you must catch them. Return ONLY valid JSON, no prose, no fences."
) + EGG_MOTIF_EXCLUSION

PAW_USER_FULL = (
    "This image shows a cartoon animal mascot. Count EVERY visible paw/foot on the "
    "mascot, including any extra, duplicated, partial, or ghosted ones. A correct "
    "mascot has exactly 4 paws. If you see 5 or more, say so. If some paws are "
    "hidden behind the body or furniture, count only what is visible and note "
    "it.\n\n"
    "Return ONLY this JSON:\n"
    '{"visible_paw_count": <int>, "looks_like_extra_paws": <true/false>, '
    '"locations": "<brief where each paw is>", "confident": <true/false>}'
)

PAW_USER_CROP = (
    "This is a CROP of the LOWER portion of an image of a cartoon animal mascot "
    "(the leg/paw region, zoomed in). Count EVERY visible paw/foot, including "
    "extra, duplicated, partial, or ghosted ones. A correct mascot has at most 4 "
    "paws total but in a crop you may see fewer. Report exactly how many distinct "
    "paws you see in THIS crop.\n\n"
    "Return ONLY this JSON:\n"
    '{"visible_paw_count": <int>, "looks_like_extra_paws": <true/false>, '
    '"confident": <true/false>}'
)

BIPED_CONTEXT = (
    "The target is the upright mascot from the reference. Its approved "
    "body plan is TWO ARMS ending in rounded cartoon paws and TWO LEGS ending "
    "in feet, four limb endpoints total. Arms, crossed arms, clothing and "
    "anthropomorphic poses are intentional, not extra limbs or off-model by "
    "themselves. Count arm paws as well as feet. Rounded short cartoon paw "
    "digits are allowed; human hands means elongated human finger anatomy "
    "unlike the reference. Count ONLY this character, excluding other "
    "animals and human companions. Judge the supplied reference proportions, "
    "accounting for pose, perspective, expression, clothing and intentional "
    "head-only crops. Do not infer missing limbs beyond the crop. "
)


def b64_image(path):
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode("ascii")


def b64_bytes(data):
    return base64.b64encode(data).decode("ascii")


def png_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def lower_crop_bytes(path):
    """Lower ~55% of the image, full width, upscaled 1.6x. Where paws live."""
    from PIL import Image
    im = Image.open(path).convert("RGB")
    w, h = im.size
    crop = im.crop((0, int(h * 0.45), w, h))
    cw, ch = crop.size
    crop = crop.resize((int(cw * 1.6), int(ch * 1.6)), Image.LANCZOS)
    buf = io.BytesIO()
    crop.save(buf, format="PNG")
    return buf.getvalue()


def _strip_fences(raw):
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("```", 2)[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()
    return raw


def build_user_prompt(character, expected_paws, has_ref, body_plan="quadruped"):
    if has_ref:
        ref_clause = (
            "The FIRST image is the canonical brand REFERENCE of the character. "
            "The SECOND image is the GENERATED image under review. Compare the "
            "generated image to the reference for off-model drift (fur color, "
            "outline weight, eye shape, face geometry, body proportions). "
        )
    else:
        ref_clause = "The image under review is the only image provided. "

    anatomy = (BIPED_CONTEXT if body_plan == "biped" else
               "It is a four-legged animal. ")
    return (
        f"{ref_clause}"
        f"The character is a {character}. {anatomy}A "
        f"correct image has at most {expected_paws} paws/feet total and exactly "
        f"two eyes. It is an ANIMAL MASCOT: it has PAWS, never human hands or fingers.\n\n"
        "Inspect the GENERATED image carefully and report what is ACTUALLY "
        "drawn. Look specifically for these common AI artifacts:\n"
        "1. extra, duplicated, or merged limbs and paws;\n"
        "2. human-like HANDS or FINGERS where the mascot should have a paw, or a "
        "malformed / broken / fused paw or limb;\n"
        "3. a laptop or tablet whose OUTWARD (back) face of the lid shows a "
        "screen or glowing display instead of a solid shell or logo (the back of "
        "a real laptop lid is never a screen).\n\n"
        "Return ONLY this JSON object (no markdown, no commentary):\n"
        "{\n"
        '  "paw_count": <integer, number of distinct ANATOMICAL paws/feet attached to the character (never count paw-print Easter egg motifs). If some '
        'are hidden behind the body, count only what is visible and note it in '
        'reasoning>,\n'
        '  "leg_count": <integer, number of distinct legs visible>,\n'
        '  "eye_count": <integer, number of eyes visible>,\n'
        '  "extra_limbs": <true if there appear to be more limbs/paws than '
        'anatomically correct, else false>,\n'
        '  "missing_limbs": <true if a clearly expected limb is missing in a '
        'pose where it should be visible, else false>,\n'
        '  "extra_eyes": <true if more than two eyes, else false>,\n'
        '  "malformed_face": <true if face/eyes/nose/mouth are distorted, '
        'merged, or wrong, else false>,\n'
        '  "duplicated_or_merged_parts": <true if any body part is duplicated, '
        'fused, or merged abnormally, else false>,\n'
        '  "human_hands_or_fingers": <true if the character has human-like '
        'hands or fingers instead of paws, else false>,\n'
        '  "malformed_paw_or_limb": <true if any paw or limb is malformed, '
        'broken, fused, or anatomically wrong (claws/fingers/extra digits where '
        'a clean paw belongs), else false>,\n'
        '  "has_laptop_or_tablet": <true if the image contains a laptop or '
        'tablet, else false>,\n'
        '  "screen_on_back_of_lid": <true if a laptop/tablet shows a screen or '
        'glowing display on the OUTWARD/back face of the lid (the side facing '
        'away from the user), else false>,\n'
        '  "off_model": <true if the character clearly does not match the brand '
        'reference / expected design, else false>,\n'
        '  "off_model_reasons": <short string, empty if on-model>,\n'
        '  "other_anatomy_issues": <short string of any other clear anatomy '
        'problem, empty if none>,\n'
        '  "reasoning": <one or two sentences on what you counted and saw>\n'
        "}"
    )


def vision_json(client, model, system, content, temperature, max_tokens):
    """Ask the subscription picture judge rather than a paid OpenAI route, so
    consumption_guard does not block runs. client, temperature and max_tokens are unused and stay so
    the callers read the same. Raises on any failure; run_check fails closed on that."""
    sys.path.insert(0, "__HARNESS_HOME__/x_System/Scripts")
    from subscription_vision import ask_json
    text = "\n\n".join(c["text"] for c in content if c["type"] == "text")
    with tempfile.TemporaryDirectory(prefix="character-qa-") as tmp:
        images = []
        for c in content:
            if c["type"] == "image_url":
                path = os.path.join(tmp, f"{len(images)}.png")
                with open(path, "wb") as f:
                    f.write(base64.b64decode(c["image_url"]["url"].split(",", 1)[1]))
                images.append(path)
        need = ("visible_paw_count",) if "visible_paw_count" in text else ("paw_count",)
        verdict = ask_json(system + "\n\n" + text, images, need=need, job="character-qa",
                           model=model or None)
    return verdict, json.dumps(verdict)


def paw_pass(client, model, img_bytes, prompt, body_plan="quadruped"):
    system = PAW_SYSTEM_PROMPT
    if body_plan == "biped":
        system = SYSTEM_PROMPT + " " + BIPED_CONTEXT + EGG_MOTIF_EXCLUSION
        prompt = BIPED_CONTEXT + EGG_MOTIF_EXCLUSION + " " + prompt
    content = [
        {"type": "text", "text": prompt},
        {"type": "image_url", "image_url": {
            "url": f"data:image/png;base64,{b64_bytes(img_bytes)}",
            "detail": "high"}},
    ]
    v, _ = vision_json(client, model, system, content,
                       PAW_PASS_TEMP, 300)
    return v


def robust_paw_count(client, model, image_path, n_full, body_plan="quadruped"):
    """Multiple independent full-frame passes + a leg-crop pass.

    Returns a dict with the strictest (max) reliable paw count and the raw
    sub-counts, so the gate can hard-fail on any pass that sees > expected.
    """
    full_counts = []
    crop_counts = []
    extra_flags = []
    errors = []

    full_b = png_bytes(image_path)
    crop_b = None
    try:
        crop_b = lower_crop_bytes(image_path)
    except Exception as e:  # noqa: BLE001
        errors.append(f"crop_fail:{e}")

    for _ in range(n_full):
        try:
            v = paw_pass(client, model, full_b, PAW_USER_FULL, body_plan)
            c = int(v.get("visible_paw_count", -1))
            if c >= 0:
                full_counts.append(c)
            extra_flags.append(bool(v.get("looks_like_extra_paws")))
        except Exception as e:  # noqa: BLE001
            errors.append(f"full:{e}")

    if crop_b is not None:
        for _ in range(LEG_CROP_PASSES):
            try:
                v = paw_pass(client, model, crop_b, PAW_USER_CROP, body_plan)
                c = int(v.get("visible_paw_count", -1))
                if c >= 0:
                    crop_counts.append(c)
                extra_flags.append(bool(v.get("looks_like_extra_paws")))
            except Exception as e:  # noqa: BLE001
                errors.append(f"crop:{e}")

    all_counts = full_counts + crop_counts
    strictest = max(all_counts) if all_counts else None
    full_disagree = len(set(full_counts)) > 1 if full_counts else False
    any_extra = any(extra_flags)
    return {
        "strictest_paw_count": strictest,
        "full_counts": full_counts,
        "crop_counts": crop_counts,
        "full_passes_disagree": full_disagree,
        "any_extra_paw_flag": any_extra,
        "paw_pass_errors": errors,
    }


def run_check(args):
    body_plan = getattr(args, "body_plan", "quadruped")
    if not os.path.isfile(args.image):
        print(json.dumps({"error": f"image not found: {args.image}"}))
        sys.exit(3)
    has_ref = bool(args.reference) and os.path.isfile(args.reference)

    client = None

    # ---- Main structured anatomy / consistency pass (single, temp 0) ----
    content = [{"type": "text", "text": build_user_prompt(
        args.character, args.expected_paws, has_ref, body_plan)}]
    if has_ref:
        content.append({"type": "image_url", "image_url": {
            "url": f"data:image/png;base64,{b64_image(args.reference)}",
            "detail": "high"}})
    content.append({"type": "image_url", "image_url": {
        "url": f"data:image/png;base64,{b64_image(args.image)}",
        "detail": "high"}})

    try:
        verdict, raw = vision_json(
            client, args.model, SYSTEM_PROMPT, content, 0, 700)
    except json.JSONDecodeError:
        print(json.dumps({"error": "model returned non-JSON"}))
        sys.exit(3)
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"error": f"vision api error: {e}"}))
        sys.exit(3)

    # ---- Robust multi-pass + leg-crop paw count (the reliable P0 signal) ----
    try:
        paw = robust_paw_count(client, args.model, args.image, args.paw_passes, body_plan)
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"error": f"paw multi-pass failed: {e}"}))
        sys.exit(3)
    verdict["_paw_multipass"] = paw

    # ---- Gate logic ----
    fails = []

    # Single-pass count (kept for the verdict; the strictest multipass count is
    # what actually fires the P0 rule).
    paw_count = verdict.get("paw_count")
    try:
        single_paw = int(paw_count)
    except Exception:  # noqa: BLE001
        single_paw = None

    strict_paw = paw.get("strictest_paw_count")

    # HEADLINE P0: more than four paws is a hard fail. Trust the STRICTEST count
    # across the multipass + leg-crop AND the single structured pass.
    candidates = [c for c in (strict_paw, single_paw) if c is not None]
    worst_paw = max(candidates) if candidates else None
    if worst_paw is not None and worst_paw > args.expected_paws:
        fails.append(
            f"PAW COUNT {worst_paw} > {args.expected_paws} (P0 hard fail; "
            f"strictest multipass={strict_paw}, single={single_paw}, "
            f"full_counts={paw.get('full_counts')}, "
            f"crop_counts={paw.get('crop_counts')})")

    # If the paw passes could not produce ANY reliable count, fail closed: we
    # cannot certify <= 4, so do not silently pass.
    if strict_paw is None and single_paw is None:
        fails.append("paw count unavailable (all passes failed); fail closed")

    if verdict.get("extra_limbs"):
        fails.append("extra_limbs flagged")
    if verdict.get("extra_eyes"):
        fails.append("extra_eyes flagged")
    if verdict.get("malformed_face"):
        fails.append("malformed_face flagged")
    if verdict.get("duplicated_or_merged_parts"):
        fails.append("duplicated_or_merged_parts flagged")

    # PAWS NOT HANDS / malformed limb (always fires, the mascot has paws only).
    if verdict.get("human_hands_or_fingers"):
        fails.append("human_hands_or_fingers flagged (YourProduct has paws, not hands)")
    if verdict.get("malformed_paw_or_limb"):
        fails.append("malformed_paw_or_limb flagged (broken/fused/wrong paw)")

    # NO screen on the back of a laptop/tablet lid (always fires).
    if verdict.get("screen_on_back_of_lid"):
        fails.append("screen_on_back_of_lid flagged (lid back must be a solid "
                     "shell or logo, not a display)")

    if not args.allow_off_model and verdict.get("off_model"):
        fails.append(
            "off_model: " + str(verdict.get("off_model_reasons", "")))
    other = verdict.get("other_anatomy_issues", "")
    if other and str(other).strip().lower() not in ("", "none", "n/a"):
        fails.append("other: " + str(other))

    verdict["_gate"] = {
        "passed": len(fails) == 0,
        "fails": fails,
        "expected_paws": args.expected_paws,
        "body_plan": body_plan,
        "strictest_paw_count": strict_paw,
        "single_pass_paw_count": single_paw,
        "model": args.model,
        "image": args.image,
        "reference": args.reference if has_ref else None,
    }

    out = json.dumps(verdict, indent=2)
    print(out)
    if args.json_out:
        with open(args.json_out, "w") as f:
            f.write(out)

    sys.exit(0 if not fails else 2)


def main():
    ap = argparse.ArgumentParser(description="Character anatomy/consistency QA gate")
    ap.add_argument("--image", required=True, help="generated image to check")
    ap.add_argument("--reference", default="", help="brand reference image (optional)")
    ap.add_argument("--expected-paws", type=int, default=4,
                    help="max allowed paws (default 4)")
    ap.add_argument("--character", default="brand mascot",
                    help="character description for context")
    ap.add_argument("--body-plan", choices=("quadruped", "biped"), default="quadruped",
                    help="approved anatomy; biped counts two arm paws plus two feet")
    ap.add_argument("--model", default="", help="Claude model name (default: the shared judge's)")
    ap.add_argument("--paw-passes", type=int, default=N_FULL_PASSES,
                    help="independent full-frame paw-count passes (default 3)")
    ap.add_argument("--allow-off-model", action="store_true",
                    help="do not fail on off-model drift (still checks anatomy)")
    ap.add_argument("--json-out", default="", help="also write verdict JSON here")
    args = ap.parse_args()
    run_check(args)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
generate_character.py - Reference-conditioned character image generation
with an anatomy/consistency QA gate and auto-regenerate-on-failure.

Builds ON the locked YourProduct reference-conditioning method (image skill SKILL.md
"Brand-Character Reference-Conditioning"): the image skill IMAGE EDIT path with
the real brand mascot as SOURCE, a PRESERVE clause leading the prompt, NO
input_fidelity (the edit path rejects it), custom 16:9 size accepted, on our
own OpenAI key.

After each generation it runs character_qa.py. The HEADLINE P0 gate: paw_count > 4
=> reject. On any QA fail it regenerates (up to --max-tries) and only accepts an
image that passes. Rejected attempts are logged.

Usage:
  python3 generate_character.py \
      --scene "YourProduct sitting at a desk reviewing a checklist on a laptop" \
      --out /tmp/character_desk.png \
      [--reference <mascot ref>] [--size 2048x1152] [--max-tries 4] \
      [--character "brand mascot"]

Exit codes: 0 accepted (passed QA), 2 exhausted retries without a pass, 3 error.
"""
import argparse
import base64
import json
import os
import subprocess
import sys
from io import BytesIO

IMAGE_SKILL = "__HARNESS_HOME__/x_System/Skills/marketing/create/image/scripts"
if IMAGE_SKILL not in sys.path:
    sys.path.insert(0, IMAGE_SKILL)
from image_provider import generate_bytes  # noqa: E402
QA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "character_qa.py")
DEFAULT_REF = ("__HARNESS_HOME__/x_System/Attachments/"
               "product-brand-refs/character-v2-fullbody-ref.png")

# DEFAULT ART STYLE (locked default brand art style). Selected from the graphic
# comic illustration
# styles batch: bold confident brush line, clean flat colour, no rendering.
# Live copy: https://pages.example/your-page/default-style-ref.webp
DEFAULT_STYLE_REF = ("__HARNESS_HOME__/x_System/Attachments/"
                     "product-brand-refs/character-default-style-ref.png")

PRODUCT_STYLE = (
    "ART STYLE (mandatory, match the second reference image): bold confident "
    "brush-inked comic line of even weight, clean flat colour fills with no "
    "gradients and no 3D shading, only sparse hatch marks where a shadow is "
    "needed, generous negative space, simple readable silhouette, warm off-white "
    "paper-cream background unless the scene says otherwise. Economical and "
    "graphic, never painted, never glossy, never photoreal. "
)

PRODUCT_PRESERVE = (
    "Use the provided character EXACTLY as drawn in the first reference: keep "
    "the identical colours, outline weight, eyes, face, ears, body shape and "
    "proportions. STRICT ANATOMY: the same number of arms, legs, hands or paws "
    "as the reference, and the same kind (an animal mascot keeps its paws, "
    "never human hands or fingers), no extra, duplicated, malformed or broken limbs; "
    "any laptop or tablet has a solid lid back with NO screen on the outward "
    "face (the outside of the lid is a plain shell or logo, never a display). "
    "Do NOT redesign the character. Same character identity as the first reference, "
    "same art style as the style reference. "
)


def generate(client, reference, prompt, size, style_reference=None):
    """Reference-conditioned character render through THE image skill.

    `reference` carries character identity, `style_reference` carries the
    locked default art style. `client` is unused and kept only for call-site
    compatibility.
    """
    from PIL import Image  # noqa: F401
    refs = [reference]
    if style_reference and os.path.isfile(style_reference) \
            and os.path.abspath(style_reference) != os.path.abspath(reference):
        refs.append(style_reference)
    raw, _provider = generate_bytes(prompt, size=size, quality="high",
                                    image_paths=refs,
                                    caller="generate_character.py")
    return Image.open(BytesIO(raw)).convert("RGBA")


def run_qa(image_path, reference, character, expected_paws, body_plan="quadruped"):
    cmd = [sys.executable, QA, "--image", image_path,
           "--reference", reference, "--character", character,
           "--expected-paws", str(expected_paws), "--body-plan", body_plan]
    res = subprocess.run(cmd, capture_output=True, text=True)
    try:
        verdict = json.loads(res.stdout) if res.stdout.strip() else {}
    except Exception:  # noqa: BLE001
        verdict = {"raw": res.stdout, "stderr": res.stderr}
    return res.returncode, verdict


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scene", required=True, help="new pose/scene/background")
    ap.add_argument("--out", required=True, help="output path for accepted image")
    ap.add_argument("--reference", default=DEFAULT_REF)
    ap.add_argument("--style-reference", default=DEFAULT_STYLE_REF,
                    help="art style reference fed in alongside the identity "
                         "reference (default: bundled comic-style YourProduct). Pass "
                         "an empty string to generate without a style ref.")
    ap.add_argument("--style", default=PRODUCT_STYLE,
                    help="art style clause appended to the PRESERVE clause")
    ap.add_argument("--preserve", default=PRODUCT_PRESERVE,
                    help="PRESERVE clause leading the prompt")
    ap.add_argument("--size", default="2048x1152")
    ap.add_argument("--character", default="brand mascot")
    ap.add_argument("--expected-paws", type=int, default=4)
    ap.add_argument("--body-plan", choices=["quadruped", "biped"], default="biped",
                    help="passed to character_qa.py; use biped for the upright "
                         "canonical build (arms with rounded paws, two legs)")
    ap.add_argument("--max-tries", type=int, default=4)
    ap.add_argument("--dry-run", action="store_true",
                    help="print the first-attempt and retry prompts plus the "
                         "reference images, generate nothing")
    args = ap.parse_args()

    if not os.path.isfile(args.reference):
        print(json.dumps({"error": f"reference not found: {args.reference}"}))
        sys.exit(3)

    client = None  # generation is delegated to the image skill

    style_clause = args.style or ""

    def build_prompt(retry=False):
        """First-attempt and retry prompts, both carrying the style clause.

        The style clause is part of the locked art style and must never be
        dropped on regeneration, otherwise a retried frame silently comes
        back off-style.
        """
        body = ""
        if retry and args.body_plan == "biped":
            body = (
                "IMPORTANT: YourProduct stands upright on two legs with two arms, "
                "exactly four paws total (two paw-hands, two feet), two eyes, "
                "one head, no duplicated or extra limbs, paw-hands not human "
                "fingers, no malformed paw; any laptop or tablet lid is solid "
                "on the outward back face with no screen. "
            )
        elif retry:
            body = (
                "IMPORTANT: the mascot must have EXACTLY four legs and four paws, "
                "two eyes, one head, no duplicated or extra limbs, paws not "
                "hands (no human fingers), no malformed or broken paw; any "
                "laptop or tablet lid is solid on the outward back face with "
                "no screen. "
            )
        return args.preserve + style_clause + body + "Scene: " + args.scene

    if args.dry_run:
        print(json.dumps({
            "reference": args.reference,
            "style_reference": args.style_reference,
            "style_clause": style_clause,
            "first_prompt": build_prompt(),
            "retry_prompt": build_prompt(retry=True),
            "style_clause_in_retry": bool(
                style_clause and style_clause in build_prompt(retry=True)),
        }, indent=2))
        sys.exit(0)

    prompt = build_prompt()
    attempts = []
    tmp = args.out + ".attempt.png"

    for i in range(1, args.max_tries + 1):
        try:
            img = generate(client, args.reference, prompt, args.size,
                           style_reference=args.style_reference)
            img.save(tmp, "PNG")
        except Exception as e:  # noqa: BLE001
            attempts.append({"try": i, "stage": "generate", "error": str(e)})
            continue
        rc, verdict = run_qa(tmp, args.reference, args.character,
                             args.expected_paws, args.body_plan)
        gate = verdict.get("_gate", {})
        attempts.append({"try": i, "qa_rc": rc,
                         "paw_count": verdict.get("paw_count"),
                         "fails": gate.get("fails", []),
                         "passed": gate.get("passed", rc == 0)})
        if rc == 0:
            os.replace(tmp, args.out)
            print(json.dumps({"accepted": True, "out": args.out,
                              "tries_used": i, "attempts": attempts,
                              "final_verdict": verdict}, indent=2))
            sys.exit(0)
        # else regenerate; strengthen prompt slightly on anatomy fail.
        # Keeps the same style clause and the same --style-reference image as
        # the first attempt, so retries stay style-locked.
        prompt = build_prompt(retry=True)

    if os.path.exists(tmp):
        os.remove(tmp)
    print(json.dumps({"accepted": False,
                      "reason": "exhausted retries without QA pass",
                      "tries_used": args.max_tries, "attempts": attempts},
                     indent=2))
    sys.exit(2)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
product_scene.py - the YourProduct image layer: scene direction first, pixels second.

Owner guidance: "When designing images about the mascot, you really need to
consider the character bible and you need to think about all the things ...
All of that needs to be explicit in the prompt when we're generating images
for YourProduct."

Every YourProduct image starts from a filled SCENE DIRECTION (JSON). This script:

  template  print a blank direction to fill in
  check     validate a direction; exit 2 with every missing or weak field
  build     validate, then print the compiled prompt (refuses on any gap)
  generate  build, render through character/generate_character.py
            (reference-conditioned, anatomy QA), then run the scene judge;
            regenerate with the judge's fixes until it passes
  judge     run the scene judge alone on an existing image

The judge runs on the Claude subscription (claude -p, Read tool), two
independent samples, veto first. It never falls over to a metered API
(rule subscription-only-no-consumption-fallback). If the judge cannot
answer, the image is NOT accepted (fail closed).

Exit codes: 0 pass, 2 direction invalid or image failed, 3 error.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
GEN = VAULT / "x_System/Skills/marketing/create/image/character/scripts/generate_character.py"
IDENTITY_REF = VAULT / "x_System/Attachments/product-brand-refs/product-v2-fullbody-ref.png"
STYLE_REF = VAULT / "x_System/Attachments/product-brand-refs/product-default-style.png"

# ---------------------------------------------------------------------------
# Canon (Character Bible V2, https://pages.example/your-page/)
# ---------------------------------------------------------------------------
V2_PRESERVE = (
    "CHARACTER (match the first reference image exactly, do not redesign): YourProduct, "
    "the owner's mascot, drawn as an upright character on two legs. Keep the "
    "species, colours, markings, face, ears, body proportions and head size of "
    "the reference sheet; do not stretch the legs or body. Hands or paws are the "
    "kind the reference shows, never swapped for human fingers. Exactly two "
    "eyes, two ears, two arms, two legs, one head. The character is a capable "
    "adult professional, quietly playful, never childish. Dressed for the scene; no sweater or "
    "knitwear, no bow tie, no cape, no chest emblem, nothing red on the body, "
    "no collar or leash. "
)
V2_STYLE = (
    "ART STYLE (match the second reference image): bold confident brush-inked "
    "comic line of even weight, flat colour fills, no gradients, no 3D shading, "
    "no drop shadows, no sheen, sparse hatching only where a shadow is needed, "
    "generous negative space, readable silhouettes. Full illustrated scene edge "
    "to edge, never a plain background. No text, letters, numbers or logos "
    "anywhere in the art; screens show simple abstract shapes only. "
)
PHYSICS = (
    "PHYSICS (hard rule): every object rests on a surface, hangs from a fixing "
    "or is gripped by a paw or hand that visibly closes around it. Nothing "
    "floats. Nobody stands or sits on a table or desk. Chair legs and feet meet "
    "the floor. Cups sit flat. Screens face their user; any laptop lid back is "
    "a plain shell. Every person has exactly two arms and two hands attached at "
    "the shoulders, five fingers each. "
)
SCALE_CANON = (
    "SCALE CANON: YourProduct is small, about the height of a desk top plus his head. "
    "Standing next to a standing adult, the top of his head reaches about her "
    "chest. Standing beside a seated adult, the top of his head is about level "
    "with her eyes, so they talk face to face. A standard desk top sits at about "
    "his waist. Keep his canon proportions; never stretch his legs or body to "
    "make him taller. "
)

STANCES = ("standing", "sitting", "walking", "leaning", "kneeling", "other")

# Field spec: path, min words, help text. Every field is required.
PRODUCT_FIELDS = [
    ("moment", 8, "the story beat: what just happened and what happens next"),
    ("product.thought", 5, "YourProduct's inner thought, one line in his voice"),
    ("product.emotion", 2, "the emotion and its intensity"),
    ("product.facial_expression", 6, "eyes, brows, mouth, ears, specifically"),
    ("product.gaze", 4, "the exact thing his eyes point at"),
    ("product.attention", 5, "what he is paying attention to in the room and why"),
    ("product.stance", 1, "one of: " + ", ".join(STANCES)),
    ("product.posture", 6, "spine, shoulders, head angle, weight, what he sits or stands on"),
    ("product.body_language", 6, "what the pose communicates and how"),
    ("product.left_paw", 3, "what his left paw does or holds"),
    ("product.right_paw", 3, "what his right paw does or holds"),
    ("product.outfit", 3, "clothing for the scene (never a sweater)"),
    ("product.scale", 10, "his height against named people and objects in this room"),
    ("product.position", 5, "where he is in the room and in the frame"),
    ("interaction", 10, "how the exchange works: who leads, what passes between them, peer framing"),
    ("setting.place", 4, "the room or location"),
    ("setting.audience", 3, "who the image is for (industry match)"),
    ("setting.time_and_light", 3, "time of day and light"),
    ("camera.shot", 3, "shot size and framing"),
    ("camera.angle", 3, "camera height and angle"),
    ("camera.composition", 5, "where the eye goes first and second"),
    ("easter_egg", 6, "the integrated paw print or mascot silhouette and where it hides"),
]
PERSON_FIELDS = [
    ("role", 1, "who they are"),
    ("position", 4, "where they are relative to YourProduct"),
    ("stance", 1, "standing, sitting, etc."),
    ("posture", 4, "body posture"),
    ("gaze", 3, "what their eyes point at"),
    ("attention_on_product", 4, "how and why they are (or are not) attending to YourProduct"),
    ("expression", 3, "face"),
    ("hands", 4, "what each hand does or holds"),
]
PROP_FIELDS = [("item", 1, "the object"), ("support", 3, "what holds it up: surface, fixing, or whose paw or hand")]

BANNED = [
    (r"\bsweater|jumper|knit", "no sweater or knitwear on YourProduct"),
    (r"all fours|on four legs|quadruped", "YourProduct is always bipedal"),
    (r"\bcollar\b|\bleash\b|\btreat\b|\bpett?ing\b|\bpats? (his|product)|carried by|carrying product|on (her|his|their) lap\b", "no pet framing"),
    (r"\bbow ?tie\b|\bcape\b", "IP steer: no bow tie or cape"),
    (r"\bfloat(s|ing)? in (the )?(mid-?)?air|hover(s|ing)\b", "nothing floats"),
    (r"example artist|exampleartist", "describe the style, never name the artist"),
    (r"no credit card|nothing sends until you approve|approval-first", "banned YourProduct copy"),
    # Owner guidance: paper checklists make the mascot look low tech
    (r"clipboard|paper (check)?list|checklist on paper|printed (list|checklist|form|schedule|sheet)|paper form|sign-?off sheet",
     "no paper checklists or clipboards: show YourProduct's work on a screen (email, text, Slack, Teams, a sheet)"),
]
# Owner guidance: the mascot should not drink coffee, if that is the owner's rule for it
PRODUCT_DRINK = re.compile(r"\b(coffees?|espressos?|lattes?|cappuccinos?|flat whites?|mugs?|teacups?|tea|cocoa|hot chocolate)\b", re.I)
DRINK_NEGATED = re.compile(r"\b(no|never|not|without)\b[^.,;]{0,25}$", re.I)
DRINK_FOR_PERSON = re.compile(r"\b(tray|hand(s|ing)|pass(es|ing)|deliver(s|ing)|serv(es|ing)|pour(s|ing))\b", re.I)
VAGUE = re.compile(r"^(n/?a|none|tbd|todo|\?+|-|default|normal|neutral|happy|sad|nice|looking|standing|sitting)\.?$", re.I)


def _get(d, path):
    cur = d
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def _words(s):
    return len(re.findall(r"[A-Za-z0-9']+", s or ""))


def validate(spec: dict) -> list[str]:
    errs: list[str] = []

    def need(path, minw, label, value):
        if not isinstance(value, str) or not value.strip():
            errs.append(f"{path}: missing ({label})")
        elif VAGUE.match(value.strip()) and minw > 1:
            errs.append(f"{path}: too vague '{value}' ({label})")
        elif _words(value) < minw:
            errs.append(f"{path}: needs at least {minw} words ({label}), got '{value}'")

    for path, minw, label in PRODUCT_FIELDS:
        need(path, minw, label, _get(spec, path))
    stance = (_get(spec, "product.stance") or "").strip().lower()
    if stance and stance not in STANCES:
        errs.append(f"product.stance: '{stance}' is not one of {', '.join(STANCES)}")

    people = spec.get("people")
    if not isinstance(people, list):
        errs.append("people: missing; list every person in frame, or [] and say why in 'interaction'")
        people = []
    for i, p in enumerate(people):
        for f, minw, label in PERSON_FIELDS:
            need(f"people[{i}].{f}", minw, label, (p or {}).get(f))

    props = spec.get("props")
    if not isinstance(props, list) or not props:
        errs.append("props: list every object in the scene with what supports it (physics check)")
        props = []
    for i, p in enumerate(props):
        for f, minw, label in PROP_FIELDS:
            need(f"props[{i}].{f}", minw, label, (p or {}).get(f))

    scale = (_get(spec, "product.scale") or "").lower()
    if scale and not re.search(r"shoulder|chest|waist|hip|knee|eye level|eye-level|head|desk|table|chair|counter|door", scale):
        errs.append("product.scale: anchor his height to a named body part or object (shoulder, desk top, chair, door)")

    for path in ("product.left_paw", "product.right_paw"):
        text = _get(spec, path) or ""
        for m in PRODUCT_DRINK.finditer(text if isinstance(text, str) else ""):
            if not DRINK_NEGATED.search(text[:m.start()]) and not DRINK_FOR_PERSON.search(text):
                errs.append(f"{path}: YourProduct never drinks or holds coffee, tea or cocoa (matched '{m.group(0)}'); "
                            "give him water, or say he is handing it to a named person")
                break

    blob = json.dumps(spec).lower()
    for pat, why in BANNED:
        if re.search(pat, blob):
            # allow the banned word only inside explicit negations like "no sweater"
            hits = [m for m in re.finditer(pat, blob)
                    if not re.search(r"\b(no|never|not|without)\b[^.,;\"]{0,25}$", blob[max(0, m.start() - 30):m.start()])]
            if hits:
                errs.append(f"banned content: {why} (matched '{hits[0].group(0)}')")
    return errs


def compile_prompt(spec: dict) -> str:
    d = spec["product"]
    s = spec["setting"]
    c = spec["camera"]
    lines = [
        f"SCENE: {s['place']}, made for {s['audience']}. {s['time_and_light']}.",
        f"MOMENT: {spec['moment']}",
        f"YOURPRODUCT IS THINKING: \"{d['thought']}\" Let that thought drive his face and body.",
        f"YOURPRODUCT EMOTION: {d['emotion']}.",
        f"YOURPRODUCT FACE: {d['facial_expression']}.",
        f"YOURPRODUCT GAZE: his eyes look at {d['gaze']}.",
        f"YOURPRODUCT ATTENTION: {d['attention']}.",
        f"YOURPRODUCT STANCE: {d['stance']}, upright on two legs. POSTURE: {d['posture']}.",
        f"YOURPRODUCT BODY LANGUAGE: {d['body_language']}.",
        f"YOURPRODUCT LEFT PAW: {d['left_paw']}. YOURPRODUCT RIGHT PAW: {d['right_paw']}.",
        f"YOURPRODUCT OUTFIT: {d['outfit']}.",
        f"YOURPRODUCT SCALE: {d['scale']}.",
        f"YOURPRODUCT POSITION: {d['position']}.",
    ]
    for i, p in enumerate(spec.get("people", []), 1):
        lines.append(
            f"PERSON {i} ({p['role']}): {p['position']}; {p['stance']}; posture {p['posture']}; "
            f"eyes on {p['gaze']}; attention on YourProduct: {p['attention_on_product']}; "
            f"face {p['expression']}; hands: {p['hands']}. Drawn in the same flat ink style.")
    if not spec.get("people"):
        lines.append("NO PEOPLE in frame.")
    lines.append(f"INTERACTION: {spec['interaction']} Everyone treats YourProduct as a peer colleague, never a pet.")
    lines.append("PROPS AND WHAT HOLDS EACH ONE UP: " + "; ".join(
        f"{p['item']} ({p['support']})" for p in spec["props"]) + ".")
    lines.append(f"CAMERA: {c['shot']}, {c['angle']}. COMPOSITION: {c['composition']}.")
    lines.append(f"EASTER EGG (integrated, never a floating stamp): {spec['easter_egg']}.")
    if spec.get("extra_avoid"):
        lines.append("ALSO AVOID: " + spec["extra_avoid"])
    lines.append("NO PAPER: no clipboards, paper checklists, printed lists or paper forms anywhere in frame; "
                 "any list or task shows on a laptop, tablet, phone or monitor.")
    lines.append("NO COFFEE FOR YOURPRODUCT: he never drinks, sips or keeps a mug or cup of coffee, tea or cocoa, and none "
                 "is set out as his. Any mug belongs to a person and stays in their hands or on their side.")
    return V2_PRESERVE + V2_STYLE + PHYSICS + SCALE_CANON + " ".join(lines)


TEMPLATE = {
    "purpose": "where this image is used (blog hero, social, ad, deck)",
    "moment": "",
    "product": {k.split(".", 1)[1]: "" for k, _, _ in PRODUCT_FIELDS if k.startswith("product.")},
    "people": [{f: "" for f, _, _ in PERSON_FIELDS}],
    "interaction": "",
    "setting": {"place": "", "audience": "", "time_and_light": ""},
    "props": [{"item": "", "support": ""}],
    "camera": {"shot": "", "angle": "", "composition": ""},
    "easter_egg": "",
    "size": "2048x1152",
    "extra_avoid": "",
}

# ---------------------------------------------------------------------------
# Scene judge (Claude subscription, two samples, veto first)
# ---------------------------------------------------------------------------
JUDGE_CHECKS = [
    "bipedal", "stance", "posture", "gaze", "attention", "people_attention",
    "expression_emotion", "paws", "proportions", "scale", "interaction", "physics",
    "no_pet_framing", "easter_egg", "no_text", "full_scene", "no_paper",
    "held_object_orientation", "structure_logic", "no_product_coffee",
]


def judge_prompt(image: Path, spec: dict) -> str:
    return (
        f"Use the Read tool to open the image at {image.resolve()}. You are a strict art "
        "director checking a YourProduct illustration against its written scene direction. YourProduct is "
        "a cartoon mascot who must be upright on two legs. Veto first: look "
        "for what is WRONG. FAIL an item only for a contradiction a viewer would notice: "
        "wrong stance, gaze on the wrong person or object, a floating or unsupported "
        "object, human fingers, a clearly different height class, long human legs, pet "
        "framing, a missing Easter egg, readable text. PASS small placement differences "
        "(which row a paw is level with, which way a paw pad faces, a few degrees of tilt, "
        "a desk a little higher or lower than stated). Items:\n"
        "bipedal: YourProduct upright on two legs, never on all fours.\n"
        "stance: matches product.stance.\n"
        "posture: matches product.posture (what he sits or stands on is correct; never on a desk or table).\n"
        "gaze: YourProduct's pupils point at product.gaze.\n"
        "attention: YourProduct's attention matches product.attention.\n"
        "people_attention: each person's gaze and attention matches their entry.\n"
        "expression_emotion: YourProduct's face and the overall emotion match.\n"
        "paws: left and right paw actions match; paw-hands, never human fingers or a pointing index finger; four paws total.\n"
        "proportions: YourProduct the same head, body and leg proportions as the reference sheet; fail on a stretched body.\n"
        "scale: YourProduct's height against people and objects matches product.scale.\n"
        "interaction: the exchange reads as described, as peers.\n"
        "physics: nothing floats; every object is on a surface, fixed, or visibly gripped; "
        "no one on furniture tops; people have two arms and two hands each.\n"
        "no_pet_framing: no petting, collar, leash, carrying, treats.\n"
        "easter_egg: an integrated paw print or mascot silhouette is present as described.\n"
        "no_text: no readable text, numbers or logos in the art.\n"
        "full_scene: illustrated edge to edge, not a plain background.\n"
        "held_object_orientation: every screen, tablet, phone, book, sign or list faces the one who is "
        "reading or using it: if YourProduct reads a tablet, its screen faces YourProduct and the viewer sees its back or "
        "edge; FAIL a screen or list that faces the viewer while its holder is meant to read it, and FAIL any "
        "mirrored or reversed marks (golden fail: a tablet list faced the viewer, "
        "the held object looked backwards).\n"
        "structure_logic: built things work as built: a fence meant to enclose has no open way around it, a "
        "gate hangs on hinges with a gap to its latch post and can open, rails and braces are coherent, doors "
        "and furniture are buildable; FAIL a contradiction a viewer would spot.\n"
        "no_paper: no paper checklist, clipboard, printed list, printed schedule or paper form anywhere "
        "in frame (it makes YourProduct look low tech); lists belong on screens.\n"
        "no_product_coffee: YourProduct is not drinking, sipping or holding a mug or cup of coffee, tea or cocoa as his own, and none is "
        "set out as his drink. People may have coffee. PASS if he is plainly handing or carrying it to a person.\n\n"
        "SCENE DIRECTION:\n" + json.dumps(spec, indent=1) + "\n\n"
        "Respond with ONLY a JSON object: {\"checks\": {<item>: {\"pass\": true|false, "
        "\"note\": \"<what you see>\"} for every item}, \"fixes\": \"<one paragraph of "
        "concrete prompt fixes for every failed item, or empty>\"}"
    )


def _ask_claude(image: Path, spec: dict, model: str) -> dict:
    claude = shutil.which("claude") or str(Path.home() / ".local/bin/claude")
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY",)}
    proc = subprocess.run(
        ['python3', '__HARNESS_HOME__/x_System/Assistant/router/legacy_worker.py', 'claude', 'product_scene', "-p", "--model", model, "--allowedTools", "Read", "--output-format", "text",
         judge_prompt(image, spec)],
        capture_output=True, text=True, timeout=420, cwd=str(image.resolve().parent), env=env)
    out = proc.stdout or ""
    for blob in reversed(re.findall(r"\{.*\}", out, flags=re.S)):
        try:
            v = json.loads(blob)
            if isinstance(v, dict) and "checks" in v:
                return v
        except json.JSONDecodeError:
            continue
    raise RuntimeError(f"scene judge returned no verdict (rc={proc.returncode}): {(out or proc.stderr)[-300:]!r}")


def judge(image: Path, spec: dict, samples: int = 2, model: str = "sonnet") -> dict:
    verdicts, failed, fixes = [], {}, []
    for _ in range(samples):
        v = _ask_claude(image, spec, model)
        verdicts.append(v)
        checks = v.get("checks") or {}
        for item in JUDGE_CHECKS:
            c = checks.get(item)
            if not isinstance(c, dict) or c.get("pass") is not True:
                failed.setdefault(item, (c or {}).get("note", "not answered"))
        if v.get("fixes"):
            fixes.append(v["fixes"])
    return {"passed": not failed, "failed": failed, "fixes": " ".join(fixes),
            "samples": len(verdicts), "model": model, "verdicts": verdicts}


# ---------------------------------------------------------------------------
def load(path):
    try:
        return json.loads(Path(path).read_text())
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"error": f"cannot read direction {path}: {e}"}))
        sys.exit(3)


def cmd_check(args, quiet=False):
    spec = load(args.spec)
    errs = validate(spec)
    if errs:
        print(json.dumps({"valid": False, "refused": "fill every scene-direction field first",
                          "errors": errs}, indent=2))
        sys.exit(2)
    if not quiet:
        print(json.dumps({"valid": True}))
    return spec


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("template")
    for name in ("check", "build"):
        p = sub.add_parser(name)
        p.add_argument("spec")
    g = sub.add_parser("generate")
    g.add_argument("spec")
    g.add_argument("--out", required=True)
    g.add_argument("--rounds", type=int, default=3, help="scene-judge rounds")
    g.add_argument("--max-tries", type=int, default=3, help="anatomy QA tries per round")
    g.add_argument("--judge-model", default="sonnet")
    j = sub.add_parser("judge")
    j.add_argument("spec")
    j.add_argument("--image", required=True)
    j.add_argument("--judge-model", default="sonnet")
    args = ap.parse_args()

    if args.cmd == "template":
        print(json.dumps(TEMPLATE, indent=2))
        return
    if args.cmd == "check":
        cmd_check(args)
        return
    spec = cmd_check(args, quiet=True)
    if args.cmd == "build":
        print(compile_prompt(spec))
        return
    if args.cmd == "judge":
        try:
            v = judge(Path(args.image), spec, model=args.judge_model)
        except Exception as e:  # noqa: BLE001
            print(json.dumps({"passed": False, "error": str(e)}))
            sys.exit(3)
        print(json.dumps(v, indent=2))
        sys.exit(0 if v["passed"] else 2)

    # generate
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    log = {"spec": args.spec, "rounds": []}
    fixes = ""
    for r in range(1, args.rounds + 1):
        scene = compile_prompt(spec)
        if fixes:
            scene += " FIX FROM LAST REVIEW: " + fixes
        cand = out.with_name(f"{out.stem}.r{r}{out.suffix}")
        cmd = [sys.executable, str(GEN), "--scene", scene, "--out", str(cand),
               "--reference", str(IDENTITY_REF), "--style-reference", str(STYLE_REF),
               "--preserve", "", "--style", "", "--body-plan", "biped",
               "--expected-paws", "4", "--size", spec.get("size", "2048x1152"),
               "--max-tries", str(args.max_tries)]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=3000)
        entry = {"round": r, "anatomy_rc": res.returncode}
        if res.returncode != 0 or not cand.exists():
            entry["anatomy"] = (res.stdout or res.stderr)[-1500:]
            log["rounds"].append(entry)
            fixes = "keep exactly four paws, paw-hands not fingers, upright on two legs."
            continue
        try:
            v = judge(cand, spec, model=args.judge_model)
        except Exception as e:  # noqa: BLE001
            entry["judge_error"] = str(e)
            log["rounds"].append(entry)
            print(json.dumps({"accepted": False, "reason": "scene judge unavailable, failing closed",
                              "candidate": str(cand), **log}, indent=2))
            sys.exit(3)
        entry.update({"candidate": str(cand), "scene_passed": v["passed"], "failed": v["failed"]})
        log["rounds"].append(entry)
        if v["passed"]:
            shutil.copyfile(cand, out)
            Path(str(out) + ".direction.json").write_text(json.dumps(
                {"direction": spec, "prompt": scene, "judge": v, "log": log}, indent=2))
            print(json.dumps({"accepted": True, "out": str(out), **log}, indent=2))
            return
        fixes = v["fixes"] or "; ".join(f"{k}: {n}" for k, n in v["failed"].items())
    print(json.dumps({"accepted": False, "reason": "no round passed the scene judge", **log}, indent=2))
    sys.exit(2)


if __name__ == "__main__":
    main()

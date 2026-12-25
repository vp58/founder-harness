#!/usr/bin/env python3
"""The one rule for pictures on the owner's site: a picture never passes for something it is not.

    image_truth.py template <kind>                  print an empty record to fill in
    image_truth.py check --image a.png              read a.png.qa.json and check it (exit 0 pass, 1 fail)

Kinds:
    own_capture          a real captured screen of the owner's own product
    third_party_capture  a real capture of someone else's product, which the owner has the right to show, with its source
    photo                a real photograph the owner has the right to use
    diagram              drawn in code from facts in the text (steps, a table, a chart)
    illustration         generated or drawn, labelled as an illustration, showing nothing and nobody real

The upload scripts and the hook all use this file, so they cannot disagree. Standard library only.
A record is a statement by whoever made it. The checks catch a missing or contradictory record and most files that carry
a generator's own mark. They cannot see everything, so look at the picture too.
"""
import argparse, hashlib, json, re, sys
from pathlib import Path

RIGHTS = {"own_account", "press_kit", "written_permission", "licence"}
REAL_THINGS = ("person", "product", "screen", "customer", "place")
CAPTURE_EDITS = {"crop", "resize", "blur", "redact", "arrow", "box", "number"}
KINDS = {
    "own_capture": {"screen": "", "captured_on": "YYYY-MM-DD", "account": "demo", "private_data_removed": False, "edits": []},
    "third_party_capture": {"url": "https://", "captured_on": "YYYY-MM-DD", "right": "", "right_proof": "", "private_data_removed": False, "edits": []},
    "photo": {"from": "", "right": "", "right_proof": "", "people_agreed": ""},
    "diagram": {"facts_from": "", "drawn_with": ""},
    "illustration": {"made_with": ""},
}
# Marks that image generators leave in a file. Finding none proves nothing.
MADE_BY_MODEL = re.compile(rb"trainedAlgorithmicMedia|gpt-image|dall-?e[ -]?\d|midjourney|stable.?diffusion|sd-metadata|"
                           rb"comfyui|adobe firefly|nano.?banana|made with google ai", re.I)


def sha256(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def template(kind: str) -> dict:
    record = {"kind": kind, "image_sha256": "", "generated": kind == "illustration", "alt_text": "", "caption": "",
              "source": dict(KINDS[kind]), "looked_at_full_size": False, "what_is_visible": ""}
    if kind == "illustration":
        record["shows_real"] = {t: None for t in REAL_THINGS}
        record["alt_text"] = record["caption"] = "Illustration: "
    return record


def _text(d: dict, key: str) -> str:
    return str(d.get(key) or "").strip()


def check_record(record, image) -> list[str]:
    """Every reason this picture may not be published. An empty list means it may."""
    if not isinstance(record, dict):
        return ["the record must be a JSON object"]
    kind, bad = record.get("kind"), []
    if kind not in KINDS:
        return [f"kind must be one of {sorted(KINDS)}, got {kind!r}"]
    source = record.get("source") if isinstance(record.get("source"), dict) else {}
    alt, caption = _text(record, "alt_text"), _text(record, "caption")
    if record.get("image_sha256") != sha256(image):
        bad.append("image_sha256 does not match the file: look at the picture again and rewrite the record")
    if record.get("looked_at_full_size") is not True or len(_text(record, "what_is_visible")) < 20:
        bad.append("open the picture at full size, then say what is visible in it (what_is_visible)")
    if len(alt) < 10:
        bad.append("alt_text must say what the picture shows")
    generated = record.get("generated")
    if not isinstance(generated, bool):
        bad.append("generated must be true or false")
    if kind != "illustration":
        if generated is not False:
            bad.append(f"a generated picture can never be a {kind}: use illustration, or use the real thing")
        if MADE_BY_MODEL.search(Path(image).read_bytes()):
            bad.append(f"the file carries an image generator's mark, so it is not a {kind}")
    if kind in ("own_capture", "third_party_capture"):
        if not re.fullmatch(r"20\d\d-[01]\d-[0-3]\d", _text(source, "captured_on")):
            bad.append("source.captured_on must be the date of the capture (YYYY-MM-DD)")
        if source.get("private_data_removed") is not True:
            bad.append("remove or blur customer names, emails and other private data, then set source.private_data_removed")
        edits = source.get("edits", [])
        if not isinstance(edits, list) or set(map(str, edits)) - CAPTURE_EDITS:
            bad.append(f"a capture may only be changed by {sorted(CAPTURE_EDITS)}: never repaint or invent any of the screen")
    if kind == "own_capture" and not (_text(source, "screen") and _text(source, "account") in {"demo", "own", "customer_agreed"}):
        bad.append("own_capture needs source.screen (which screen) and source.account (demo, own or customer_agreed)")
    if kind == "third_party_capture" and not re.match(r"https?://[^/\s]+\.", _text(source, "url")):
        bad.append("third_party_capture needs source.url, the page or product it was captured from")
    if kind in ("third_party_capture", "photo"):
        if _text(source, "right") not in RIGHTS or not _text(source, "right_proof"):
            bad.append(f"say why the owner may show this: source.right {sorted(RIGHTS)} and source.right_proof. No right, no picture")
        if not re.search(r"\b(source|photo|credit)\s*:", caption, re.I):
            bad.append("the caption must name the source, for example 'Source: Example App, captured 3 May'")
    if kind == "photo" and _text(source, "people_agreed") not in {"nobody_pictured", "signed_release", "licence_covers_it"}:
        bad.append("photo needs source.people_agreed: nobody_pictured, signed_release or licence_covers_it")
    if kind == "diagram" and not _text(source, "facts_from"):
        bad.append("diagram needs source.facts_from: the section or source its steps and numbers come from")
    if kind == "illustration":
        if not (re.match(r"illustration\b", alt, re.I) and re.search(r"\billustration\b", caption, re.I)):
            bad.append("alt_text must start with 'Illustration' and the visible caption must say it is an illustration")
        shows = record.get("shows_real") if isinstance(record.get("shows_real"), dict) else {}
        real = [t for t in REAL_THINGS if shows.get(t) is not False]
        if real:
            bad.append(f"an illustration may not show a real {', '.join(real)}: set each to false only after looking")
    return bad


def record_path(image) -> Path:
    first, second = Path(str(image) + ".qa.json"), Path(image).with_suffix(".qa.json")
    return second if second.exists() and not first.exists() else first


def check_file(image, record_file=None) -> list[str]:
    image = Path(image)
    record_file = Path(record_file) if record_file else record_path(image)
    if not image.is_file():
        return [f"picture not found: {image}"]
    if not record_file.is_file():
        return [f"no record at {record_file}. Make one with: image_truth.py template <kind>"]
    try:
        record = json.loads(record_file.read_text())
    except (OSError, ValueError) as err:
        return [f"the record cannot be read: {err}"]
    return check_record(record, image)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("template").add_argument("kind", choices=sorted(KINDS))
    c = sub.add_parser("check"); c.add_argument("--image", required=True); c.add_argument("--record")
    a = ap.parse_args()
    if a.cmd == "template":
        print(json.dumps(template(a.kind), indent=2)); return 0
    bad = check_file(a.image, a.record)
    print("\n".join(f"NOT READY: {b}" for b in bad) or "ready to publish")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

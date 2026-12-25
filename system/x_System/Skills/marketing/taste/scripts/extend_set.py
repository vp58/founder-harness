#!/usr/bin/env python3
"""Add one more medium to the active calibration set without rebuilding it.

The first outside round was websites only. This adds approved catalog entries of
another medium (film stills, images, posts) to the same set, so one sitting covers
more than one kind of work. Existing pairs keep their ids and order; new pairs are
spread through the set. Same rules as build_reference_set.py: our own work only
ever meets an outside reference, outside pairs cross two style families, and the
set refuses to save if our own work is over config max_own_share.

  extend_set.py --medium video --prefix f [--set-id cal-2026-11-18b]
"""
import argparse, json, os, random

VT = os.path.expanduser("~/Websites/owner-pages")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VAULT = os.path.abspath(os.path.join(HERE, "../../../.."))
SRC = os.path.join(VAULT, "x_System/Attachments/taste-references")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--medium", required=True)
    ap.add_argument("--prefix", required=True)
    ap.add_argument("--set-id", default=None)
    ap.add_argument("--aspect", default="16:9")
    ap.add_argument("--seed", type=int, default=2026111803)
    a = ap.parse_args()
    from PIL import Image
    rnd = random.Random(a.seed)
    cfg = json.load(open(f"{HERE}/config.json"))["calibration"]
    set_id = a.set_id or cfg["active_set"]
    keyp = f"{HERE}/calibration/pairs-key-{set_id}.json"
    key = json.load(open(keyp))
    if any(p["pair_id"].startswith(a.prefix) and p["pair_id"][len(a.prefix):len(a.prefix) + 2].isdigit()
           and key["assets"].get(p["left"]["id"], {}).get("medium") == a.medium for p in key["pairs"]):
        raise SystemExit(f"{a.medium} pairs are already in {set_id}")
    cat = json.load(open(f"{HERE}/references/catalog.json"))
    ok = [r for r in cat["references"] if r["status"] == "approved" and r["medium"] == a.medium
          and r["id"] not in key["assets"] and os.path.exists(f"{SRC}/{r['id']}.jpg")]
    ext = [r for r in ok if r["pool"] == "external"]
    own = [r for r in ok if r["pool"] == "own"]
    rnd.shuffle(ext); rnd.shuffle(own)

    def differ(x, y):
        return x["family"] != y["family"] and sum(x["traits"][d] != y["traits"][d] for d in x["traits"]) >= 2

    pairs = []
    for o in own:
        if ext:
            pairs.append((o, ext.pop()))
    while len(ext) >= 2:
        x = ext.pop()
        j = next((i for i, y in enumerate(ext) if differ(x, y)), None)
        if j is None:
            continue
        pairs.append((x, ext.pop(j)))
    if not pairs:
        raise SystemExit("no pairs possible")
    new = []
    os.makedirs(f"{HERE}/calibration/private/taste-calibration/refs", exist_ok=True)
    for i, (x, y) in enumerate(pairs, 1):
        if rnd.random() < 0.5:
            x, y = y, x
        new.append({"pair_id": f"{a.prefix}{i:02d}", "aspect": a.aspect,
                    "left": {"id": x["id"], "img": f"/taste-calibration/refs/{x['id']}.jpg"},
                    "right": {"id": y["id"], "img": f"/taste-calibration/refs/{y['id']}.jpg"}})
        for r in (x, y):
            key["assets"][r["id"]] = {"pool": r["pool"], "medium": r["medium"], "family": r["family"], "traits": r["traits"],
                                      "url": r["url"], "property": r.get("property"), "technique": r.get("technique")}
            im = Image.open(f"{SRC}/{r['id']}.jpg").convert("RGB")
            im = im.resize((1200, round(im.height * 1200 / im.width)))
            im.save(f"{HERE}/calibration/private/taste-calibration/refs/{r['id']}.jpg", quality=80)
    own_share = sum(v["pool"] == "own" for v in key["assets"].values()) / len(key["assets"])
    if own_share > cfg["max_own_share"]:
        raise SystemExit(f"own work would be {own_share:.0%} of the set, over the {cfg['max_own_share']:.0%} limit")
    final = list(key["pairs"])
    step = max(2, len(final) // len(new))
    for j, p in enumerate(new):  # spread the new medium through the sitting
        final.insert(min(len(final), 1 + j * (step + 1)), p)
    key["pairs"], key["own_share"] = final, round(own_share, 3)
    key.setdefault("media", ["web"])
    if a.medium not in key["media"]:
        key["media"].append(a.medium)
    json.dump({"set_id": set_id, "pairs": final}, open(f"{HERE}/calibration/private/taste-calibration/pairs.json", "w"), indent=1)
    json.dump(key, open(keyp, "w"), indent=1)
    print(f"added {len(new)} {a.medium} pairs; set now {len(final)} pairs, {len(key['assets'])} images, own share {own_share:.0%}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Build the blind calibration set from the OUTSIDE reference pool.

Why: calibrating only on internal past work pulls designs toward existing output
instead of raising quality toward stronger outside standards, so this set draws
mostly from outside reference work:

  - 22 pairs of outside reference against outside reference, always from two
    different style families that differ on at least two traits. Each pick is a
    direction signal about traits, never a template.
  - 4 pairs of one of our own live pages against an outside reference, so the
    system learns how our work stands against the outside bar.
  - 4 repeats with sides swapped, to measure how consistent their picks are.

Only references with status "approved" in references/catalog.json are used
(captured, then looked at by the agent: no bot walls, cookie walls or blanks).
The script refuses to build if our own work is more than config max_own_share.

Writes:
  - calibration/private/taste-calibration/pairs.json and refs/<id>.jpg (blind)
  - taste/calibration/pairs-key-<set-id>.json (traits and families; vault only)
"""
import argparse, json, os, random, collections

VT = os.path.expanduser("~/Websites/owner-pages")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VAULT = os.path.abspath(os.path.join(HERE, "../../../.."))
SRC = os.path.join(VAULT, "x_System/Attachments/taste-references")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=2026111802)
    ap.add_argument("--set-id", default="cal-2026-11-18b")
    ap.add_argument("--prefix", default="x")
    ap.add_argument("--ext-pairs", type=int, default=22)
    ap.add_argument("--own-pairs", type=int, default=4)
    a = ap.parse_args()
    from PIL import Image
    rnd = random.Random(a.seed)
    cfg = json.load(open(f"{HERE}/config.json"))["calibration"]
    cat = json.load(open(f"{HERE}/references/catalog.json"))
    ok = [r for r in cat["references"] if r["status"] == "approved" and os.path.exists(f"{SRC}/{r['id']}.jpg")]
    ext = [r for r in ok if r["pool"] == "external"]
    own = [r for r in ok if r["pool"] == "own"][:a.own_pairs]

    def differ(x, y):
        return x["family"] != y["family"] and sum(x["traits"][d] != y["traits"][d] for d in x["traits"]) >= 2

    best = None
    for attempt in range(400):
        uses = collections.Counter()
        pairs, seen = [], set()
        pool = ext[:]
        rnd.shuffle(pool)
        for _ in range(a.ext_pairs):
            cands = sorted(pool, key=lambda r: (uses[r["id"]], rnd.random()))
            done = False
            for x in cands:
                if uses[x["id"]] >= 2:
                    continue
                for y in cands:
                    if y is x or uses[y["id"]] >= 2 or frozenset((x["id"], y["id"])) in seen or not differ(x, y):
                        continue
                    pairs.append((x, y))
                    seen.add(frozenset((x["id"], y["id"])))
                    uses[x["id"]] += 1
                    uses[y["id"]] += 1
                    done = True
                    break
                if done:
                    break
            if not done:
                break
        if best is None or len(pairs) > len(best[0]):
            best = (pairs, uses)
        if len(pairs) == a.ext_pairs:
            break
    pairs, uses = best
    if len(pairs) < a.ext_pairs:
        raise SystemExit(f"only {len(pairs)} outside pairs possible from {len(ext)} approved references")
    for o in own:
        y = min([r for r in ext], key=lambda r: (uses[r["id"]], rnd.random()))
        uses[y["id"]] += 1
        pairs.append((o, y))
    rnd.shuffle(pairs)
    images = [r for p in pairs for r in p]
    own_share = sum(r["pool"] == "own" for r in images) / len(images)
    if own_share > cfg["max_own_share"]:
        raise SystemExit(f"own work is {own_share:.0%} of the set, over the {cfg['max_own_share']:.0%} limit")
    os.makedirs(f"{HERE}/calibration/private/taste-calibration/refs", exist_ok=True)
    out, key = [], {}
    for i, (x, y) in enumerate(pairs, 1):
        if rnd.random() < 0.5:
            x, y = y, x
        out.append({"pair_id": f"{a.prefix}{i:02d}", "aspect": "16:10",
                    "left": {"id": x["id"], "img": f"/taste-calibration/refs/{x['id']}.jpg"},
                    "right": {"id": y["id"], "img": f"/taste-calibration/refs/{y['id']}.jpg"}})
        for r in (x, y):
            key[r["id"]] = {"pool": r["pool"], "medium": r["medium"], "family": r["family"], "traits": r["traits"],
                            "url": r["url"], "property": r.get("property")}
            dst = f"{HERE}/calibration/private/taste-calibration/refs/{r['id']}.jpg"
            im = Image.open(f"{SRC}/{r['id']}.jpg").convert("RGB")
            im = im.resize((1200, round(im.height * 1200 / im.width)))
            im.save(dst, quality=80)
    reps = rnd.sample(out[:12], 4)
    final = list(out)
    for j, p in enumerate(reps):
        final.insert(14 + j * 4, {"pair_id": p["pair_id"] + "r", "aspect": p["aspect"], "repeat_of": p["pair_id"],
                                  "left": p["right"], "right": p["left"]})
    json.dump({"set_id": a.set_id, "pairs": final}, open(f"{HERE}/calibration/private/taste-calibration/pairs.json", "w"), indent=1)
    json.dump({"set_id": a.set_id, "pool": "external", "built": cat["updated"], "own_share": round(own_share, 3),
               "pairs": final, "assets": key}, open(f"{HERE}/calibration/pairs-key-{a.set_id}.json", "w"), indent=1)
    fam = collections.Counter(key[k]["family"] for k in key)
    print(f"{len(final)} pairs ({len(out)} unique + {len(reps)} repeats); {len(key)} images; own share {own_share:.0%}")
    print("families:", dict(fam))


if __name__ == "__main__":
    main()

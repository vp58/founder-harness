#!/usr/bin/env python3
"""Build the 30-pair blind calibration set for the taste system.

Pairs are real past videos from the Video Lab catalog, matched on the same
product and aspect ratio but made by DIFFERENT techniques (recipes), so each
pick is evidence about techniques. 26 unique pairs plus 4 repeats shown with
sides swapped, to measure how consistent Owner's own picks are.

Writes:
  - <owner-pages>/public/taste-calibration/pairs.json  (blind: image URLs and ids only)
  - taste/calibration/pairs-key.json                  (asset id -> technique, title; vault only)

Private videos are excluded.
"""
import json, os, random, collections, argparse

VT = os.path.expanduser("~/Websites/owner-pages")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20261118)
    ap.add_argument("--set-id", default="cal-2026-11-18")
    a = ap.parse_args()
    rnd = random.Random(a.seed)
    vids = json.load(open(f"{VT}/src/data/video-lab.json"))["videos"]
    ok = [v for v in vids if not v.get("private") and v.get("driveId") and v.get("recipe")
          and os.path.exists(f"{VT}/public/images/video-lab/{v['driveId']}.jpg")]
    # Plan: (pool filter, count)
    def grp(f):
        g = collections.defaultdict(list)
        for v in ok:
            if f(v):
                g[v["recipe"]].append(v)
        return g
    plan = [
        ("Test-brief runs, 16:9", lambda v: v["aspect"] == "16:9" and (v["recipe"].startswith("t-") or v["recipe"].startswith("exp-")), 6),
        ("Business explainers", lambda v: v["recipe"].startswith("biz-explainer"), 6),
        ("YourCompany 16:9", lambda v: v["product"] == "YourCompany" and v["aspect"] == "16:9" and not v["recipe"].startswith(("t-", "exp-")), 9),
        ("YourCompany 9:16", lambda v: v["product"] == "YourCompany" and v["aspect"] == "9:16" and not v["recipe"].startswith(("t-", "exp-")), 5),
    ]
    used, pairs = set(), []
    for label, f, n in plan:
        g = grp(f)
        made, tries = 0, 0
        while made < n and tries < 500:
            tries += 1
            recs = [r for r in g if any(v["driveId"] not in used for v in g[r])]
            if len(recs) < 2:
                break
            r1, r2 = rnd.sample(recs, 2)
            v1 = rnd.choice([v for v in g[r1] if v["driveId"] not in used])
            v2 = rnd.choice([v for v in g[r2] if v["driveId"] not in used])
            if v1["aspect"] != v2["aspect"]:
                continue
            used |= {v1["driveId"], v2["driveId"]}
            pairs.append((label, v1, v2))
            made += 1
    rnd.shuffle(pairs)
    out, key = [], {}
    for i, (label, v1, v2) in enumerate(pairs, 1):
        if rnd.random() < 0.5:
            v1, v2 = v2, v1
        pid = f"p{i:02d}"
        out.append({"pair_id": pid, "group": label, "aspect": v1["aspect"],
                    "left": {"id": v1["driveId"], "img": f"/images/video-lab/{v1['driveId']}.jpg"},
                    "right": {"id": v2["driveId"], "img": f"/images/video-lab/{v2['driveId']}.jpg"}})
        for v in (v1, v2):
            key[v["driveId"]] = {"technique": f"video:{v['recipe']}", "skill": v.get("skill"),
                                 "title": v["title"], "product": v["product"], "date": v["date"],
                                 "rating": v.get("rating")}
    # 4 repeats, sides swapped, spread through the second half
    reps = rnd.sample(out[:12], 4)
    final = list(out)
    for j, p in enumerate(reps):
        rp = {"pair_id": p["pair_id"] + "r", "group": p["group"], "aspect": p["aspect"], "repeat_of": p["pair_id"],
              "left": p["right"], "right": p["left"]}
        final.insert(14 + j * 4, rp)
    os.makedirs(f"{VT}/public/taste-calibration", exist_ok=True)
    blind = {"set_id": a.set_id, "pairs": [{k: v for k, v in p.items() if k != "group"} for p in final]}
    json.dump(blind, open(f"{VT}/public/taste-calibration/pairs.json", "w"), indent=1)
    json.dump({"set_id": a.set_id, "pairs": final, "assets": key}, open(f"{HERE}/calibration/pairs-key.json", "w"), indent=1)
    print(f"{len(final)} pairs ({len(out)} unique + {len(reps)} repeats)")
    print(collections.Counter(p[0] for p in pairs))

if __name__ == "__main__":
    main()

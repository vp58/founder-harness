#!/usr/bin/env python3
"""Shared single-browser DOM audit pass.

Runs 5 deterministic Playwright DOM gates in ONE Chromium launch, ONE HTTP server, and
ONE unified timeline sweep instead of spawning 5 separate browsers:
  - vertical_layout (9:16 only, 4/s + end_hold)
  - text_clip       (8/s)
  - legibility      (2/s)
  - typography      (2/s)
  - transitions     (10/s)

Zero rule duplication: imports SCAN_JS, thresholds, and check functions directly from the
canonical gate scripts. Emits identical per-gate JSON reports and per-gate rc/secs/tail
results so final_delivery_gate.py and preflight_check.py stay 100% compatible and fail-closed.
"""
import argparse
import json
import os
import re
import sys
import time
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from motion_qa_gate import serve, comp_meta  # noqa: E402
import vertical_layout_lint as vl  # noqa: E402
import text_clip_qa as tc  # noqa: E402
import legibility_qa as lg  # noqa: E402
import typography_qa as ty  # noqa: E402
import transition_qa as tr  # noqa: E402

CONSOLIDATED_GATES = ("vertical_layout", "text_clip", "legibility", "typography", "transitions")


def _runs_from_times(ts, dt):
    out, cur = [], []
    for x in ts:
        if cur and x - cur[-1] > dt * 1.5:
            out.append(cur)
            cur = []
        cur.append(x)
    if cur:
        out.append(cur)
    return out


def _build_schedule(dur, is_vert):
    """Build one sorted list of unique seek timestamps tagged with which gates evaluate at each t."""
    tags = {}

    def add(rate, key):
        step = 1.0 / rate
        for i in range(int(dur * rate)):
            t = round(i * step, 3)
            tags.setdefault(t, set()).add(key)

    add(8.0, "text_clip")
    add(2.0, "legibility")
    add(2.0, "typography")
    add(10.0, "transitions")
    end_ts = []
    if is_vert:
        add(4.0, "vertical_layout")
        ew = vl.ZONES["end_hold"]["window_s"]
        end_ts = [round(max(0, dur - ew), 3), round(dur - ew / 2, 3), round(dur - 0.05, 3)]
        for t in end_ts:
            tags.setdefault(t, set()).add("vertical_end")
    return sorted(tags.items()), end_ts


def run_shared_dom(project, json_outs=None):
    """Run all 5 deterministic DOM gates in one Chromium session.
    Returns list of gate result dicts: [{"gate": name, "rc": int, "secs": int, "tail": [str, ...]}, ...]
    """
    json_outs = json_outs or {}
    proj = os.path.abspath(project)
    idx = os.path.join(proj, "index.html")
    if not os.path.exists(idx):
        return [{"gate": g, "rc": 2, "secs": 0, "tail": [f"no index.html in {proj}"]} for g in CONSOLIDATED_GATES]

    t_all = time.time()
    meta = comp_meta(idx)
    W, H, DUR = meta["W"], meta["H"], meta["DUR"]
    is_vert = H > W
    safe_tc = round(min(W, H) * 0.03)

    # Legibility floor
    phone_w = 360.0
    leg_floor = 9.0
    if is_vert:
        leg_floor = max(leg_floor, 36.0 * phone_w / 1080.0)

    # Typography defaults (identical to typography_qa.py)
    ty_args = SimpleNamespace(pad_v=0.5, pad_h=0.75, stack_gap=0.35, min_hold=0.5)

    # Transition wipes-only spec
    tr_spec = tr.spec_says_wipes_only(proj)

    # Per-gate accumulators
    vl_agg, vl_heavy, vl_bars, vl_end_sig = {}, [], [], []
    vl_cf = vl.ZONES["content_fill"]
    tc_agg = {}
    lg_runs, lg_best = {}, {}
    ty_runs = {}
    tr_events, tr_cur = [], None

    schedule, end_ts = _build_schedule(DUR, is_vert)
    tc_samples = 0

    try:
        from playwright.sync_api import sync_playwright
    except Exception as ex:  # noqa: BLE001
        return [{"gate": g, "rc": 2, "secs": 0, "tail": [f"tool error: playwright unavailable: {ex}"]} for g in CONSOLIDATED_GATES]

    srv = serve(proj)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(channel="chrome")
            pg = b.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
            pg.route(re.compile(r".*\.(mp3|wav|m4a|aac|mp4|webm|mov)(\?.*)?$"), lambda route: route.abort())
            pg.goto("http://127.0.0.1:%d/index.html" % srv.server_address[1], wait_until="load", timeout=60000)
            pg.wait_for_function("!!(window.__timelines && window.__timelines.main)", timeout=30000)
            pg.evaluate("document.fonts && document.fonts.ready")

            for t, which in schedule:
                pg.evaluate("(t)=>{window.__timelines.main.seek(t,false);}", t)

                if "vertical_layout" in which or "vertical_end" in which:
                    r = pg.evaluate(vl.SCAN_JS, [W, H, vl.ZONES])
                    if "vertical_end" in which:
                        vl_end_sig.append(sorted(r["sig"]))
                    if "vertical_layout" in which:
                        for it in r["items"]:
                            e = vl_agg.setdefault((it["id"], it["kind"], it["why"]),
                                                  {"text": it["text"], "times": [], "box": it["box"]})
                            e["times"].append(t)
                        c = r["content"]
                        if c and 0.6 < t < DUR - 0.6 and c[3] < H * vl_cf["min_bottom_frac"] and c[1] < H * vl_cf["top_heavy_top_frac"]:
                            vl_heavy.append((t, c))
                        if not r["sceneCover"] and 0.2 < t < DUR - 0.2:
                            vl_bars.append(t)

                if "text_clip" in which:
                    tc_samples += 1
                    for r in pg.evaluate(tc.SCAN_JS, [W, H, safe_tc]):
                        for kind, why in r["issues"]:
                            k = (r["id"], kind)
                            e = tc_agg.setdefault(k, {"text": r["text"], "kind": kind, "why": why, "times": [], "box": r["box"]})
                            e["times"].append(t)

                if "legibility" in which:
                    for r in pg.evaluate(lg.SCAN_JS, [phone_w]):
                        if r.get("win"):  # whole app window, see legibility_qa.py point 7
                            lg.window_note(lg_best, r); continue
                        if r["phone"] >= (6.8 if r.get("quiet") else leg_floor):  # quiet app text, see legibility_qa.py point 6
                            continue
                        k = r["text"]
                        e = lg_runs.get(k)
                        if e and t - e["t1"] <= 0.75:
                            e["t1"] = t
                            e["min_phone"] = min(e["min_phone"], r["phone"])
                            e["fs"] = min(e["fs"], r["fs"])
                            e["n"] += 1
                        else:
                            lg_runs[k] = {"t0": t, "t1": t, "min_phone": r["phone"], "fs": r["fs"], "n": 1}

                if "typography" in which:
                    runs = pg.evaluate(ty.SCAN_JS)
                    for kind, text, msg in ty.check(runs, ty_args):
                        k = (kind, text)
                        e = ty_runs.get(k)
                        if e and t - e["t1"] <= 0.75:
                            e["t1"] = t
                            e["n"] += 1
                        else:
                            ty_runs[k] = {"kind": kind, "text": text, "msg": msg, "t0": t, "t1": t, "n": 1}

                if "transitions" in which:
                    vis = pg.evaluate(tr.SCAN_JS)
                    xfade = len(vis) >= 2 and any(0.05 < v["op"] < 0.95 for v in vis) and not any(v["clip"] for v in vis)
                    if xfade:
                        pair = " + ".join(sorted({v["id"] for v in vis}))
                        if tr_cur and t - tr_cur["t1"] <= 0.15:
                            tr_cur["t1"] = t
                        else:
                            tr_cur = {"t0": t, "t1": t, "scenes": pair}
                            tr_events.append(tr_cur)

            b.close()
    except Exception as ex:  # noqa: BLE001
        return [{"gate": g, "rc": 2, "secs": round(time.time() - t_all), "tail": [f"shared_dom_qa tool error: {ex}"]} for g in CONSOLIDATED_GATES]
    finally:
        srv.shutdown()

    total_secs = round(time.time() - t_all)
    per_secs = max(0, round(total_secs / len(CONSOLIDATED_GATES)))
    results = []

    # 1. vertical_layout
    if not is_vert:
        vl_tail = [f"PASS vertical_layout: {W}x{H} is not a 9:16 composition, nothing to lint"]
        results.append({"gate": "vertical_layout", "rc": 0, "secs": 0, "tail": vl_tail})
    else:
        vl_dt = 0.25
        vl_findings = []
        for (eid, kind, why), e in vl_agg.items():
            need = 0.5 if kind == "off_frame" else 0.3
            for rn in _runs_from_times(e["times"], vl_dt):
                held = len(rn) * vl_dt
                if held >= need:
                    vl_findings.append({"kind": kind, "t_range": [rn[0], rn[-1]], "held_s": round(held, 2),
                                        "text": e["text"], "box": e["box"],
                                        "msg": "%s: %r %s for %.2fs (t=%.2f-%.2f, box %s)" % (kind, e["text"], why, held, rn[0], rn[-1], e["box"])})
                    break
        for rn in _runs_from_times([x for x, _ in vl_heavy], vl_dt):
            if len(rn) * vl_dt >= vl_cf["min_hold_s"]:
                c = dict(vl_heavy)[rn[0]]
                vl_findings.append({"kind": "top_heavy", "t_range": [rn[0], rn[-1]], "held_s": round(len(rn) * vl_dt, 2), "box": c,
                                    "msg": "top_heavy: all content sits in the top %d%% of the frame (content box %s) for %.2fs at t=%.2f-%.2f" % (round(100 * c[3] / H), c, len(rn) * vl_dt, rn[0], rn[-1])})
        for rn in _runs_from_times(vl_bars, vl_dt):
            if len(rn) * vl_dt >= 0.5:
                vl_findings.append({"kind": "not_full_bleed", "t_range": [rn[0], rn[-1]], "held_s": round(len(rn) * vl_dt, 2),
                                    "msg": "not_full_bleed: no scene background at a frame edge for %.2fs at t=%.2f-%.2f" % (len(rn) * vl_dt, rn[0], rn[-1])})
        if len(vl_end_sig) == 3 and vl_end_sig[0] == vl_end_sig[1] == vl_end_sig[2] and vl_end_sig[0]:
            ew = vl.ZONES["end_hold"]["window_s"]
            vl_findings.append({"kind": "end_static", "t_range": end_ts[::2], "held_s": ew,
                                "msg": "end_static: nothing moves in the last %.1fs of the end card" % ew})
        vl_findings.sort(key=lambda f: f["t_range"][0])
        vl_res = {"pass": not vl_findings, "samples": int(DUR * 4.0), "rate": 4.0, "zones": vl.ZONES, "findings": vl_findings}
        if json_outs.get("vertical_layout"):
            with open(json_outs["vertical_layout"], "w") as f:
                json.dump(vl_res, f, indent=1)
        vl_lines = [("%s vertical_layout: %d samples at 4/s, %d finding(s)" % ("PASS" if vl_res["pass"] else "FAIL", vl_res["samples"], len(vl_findings)))]
        vl_lines += ["  HIGH " + f["msg"] for f in vl_findings[:5]]
        results.append({"gate": "vertical_layout", "rc": 0 if vl_res["pass"] else 1, "secs": per_secs, "tail": vl_lines[-6:]})

    # 2. text_clip
    tc_dt = 0.125
    tc_findings = []
    for e in tc_agg.values():
        ts = e["times"]
        best, run = 1, 1
        for x, y in zip(ts, ts[1:]):
            run = run + 1 if y - x <= tc_dt * 1.5 else 1
            best = max(best, run)
        held = best * tc_dt
        if held < 0.25:
            continue
        tc_findings.append({"severity": "high", "kind": e["kind"], "text": e["text"], "t_range": [ts[0], ts[-1]],
                            "held_s": round(held, 2), "box": e["box"], "frame": None,
                            "msg": "%r %s for %.2fs (t=%.2f-%.2f, box %s)" % (e["text"], e["why"], held, ts[0], ts[-1], e["box"])})
    tc_findings.sort(key=lambda f: f["t_range"][0])
    tc_res = {"pass": not tc_findings, "samples": tc_samples, "rate": 8.0, "safe_px": safe_tc, "findings": tc_findings}
    if json_outs.get("text_clip"):
        with open(json_outs["text_clip"], "w") as f:
            json.dump(tc_res, f, indent=1)
    tc_lines = [("%s text_clip: %d samples at 8/s, %d finding(s)" % ("PASS" if tc_res["pass"] else "FAIL", tc_samples, len(tc_findings)))]
    tc_lines += ["  HIGH " + f["msg"] for f in tc_findings[:5]]
    results.append({"gate": "text_clip", "rc": 0 if tc_res["pass"] else 1, "secs": per_secs, "tail": tc_lines[-6:]})

    # 3. legibility
    lg_findings = lg.window_findings(lg_best, W, H)
    for txt, e in lg_runs.items():
        held = (e["t1"] - e["t0"]) + 0.5
        if held < 1.0:
            continue
        lg_findings.append({"severity": "high", "text": txt, "phone_px": e["min_phone"], "frame_px": e["fs"],
                            "t_range": [e["t0"], e["t1"]], "held_s": round(held, 2),
                            "msg": "%r is %.1f phone px (%.0fpx in frame, floor %.1f) for %.1fs at t=%.2f-%.2f" % (
                                txt, e["min_phone"], e["fs"], leg_floor, held, e["t0"], e["t1"])})
    lg_findings.sort(key=lambda f: f["t_range"][0])
    lg_res = {"pass": not lg_findings, "floor_phone_px": leg_floor, "findings": lg_findings}
    if json_outs.get("legibility"):
        with open(json_outs["legibility"], "w") as f:
            json.dump(lg_res, f, indent=1)
    lg_lines = [("%s legibility: floor %.1f phone px, %d finding(s)" % ("PASS" if lg_res["pass"] else "FAIL", leg_floor, len(lg_findings)))]
    lg_lines += ["  HIGH " + f["msg"] for f in lg_findings[:5]]
    results.append({"gate": "legibility", "rc": 0 if lg_res["pass"] else 1, "secs": per_secs, "tail": lg_lines[-6:]})

    # 4. typography
    ty_findings = []
    for e in ty_runs.values():
        held = (e["t1"] - e["t0"]) + 0.5
        if held < ty_args.min_hold:
            continue
        ty_findings.append({"severity": "high", "kind": e["kind"], "text": e["text"], "t_range": [e["t0"], e["t1"]],
                            "held_s": round(held, 2),
                            "msg": "%s %r: %s (t=%.2f-%.2f)" % (e["kind"], e["text"], e["msg"], e["t0"], e["t1"])})
    ty_findings.sort(key=lambda f: f["t_range"][0])
    ty_res = {"pass": not ty_findings, "findings": ty_findings}
    if json_outs.get("typography"):
        with open(json_outs["typography"], "w") as f:
            json.dump(ty_res, f, indent=1)
    ty_lines = [("%s typography: %d finding(s)" % ("PASS" if ty_res["pass"] else "FAIL", len(ty_findings)))]
    ty_lines += ["  HIGH " + f["msg"] for f in ty_findings[:5]]
    results.append({"gate": "typography", "rc": 0 if ty_res["pass"] else 1, "secs": per_secs, "tail": ty_lines[-6:]})

    # 5. transitions
    sev = "high" if tr_spec else "info"
    tr_findings = [{"severity": sev, "t_range": [e["t0"], e["t1"]], "scenes": e["scenes"],
                    "msg": "plain crossfade between %s at t=%.2f-%.2f%s" % (
                        e["scenes"], e["t0"], e["t1"], (" but %s says %r" % (tr_spec[0], tr_spec[1])) if tr_spec else "")}
                   for e in tr_events]
    tr_highs = [f for f in tr_findings if f["severity"] == "high"]
    tr_res = {"pass": not tr_highs, "spec": tr_spec, "findings": tr_findings}
    if json_outs.get("transitions"):
        with open(json_outs["transitions"], "w") as f:
            json.dump(tr_res, f, indent=2)
    if tr_highs:
        tr_lines = ["TRANSITIONS: FAIL, %d crossfade(s) where the spec says wipes only" % len(tr_highs)] + [" - " + f["msg"] for f in tr_highs[:5]]
    else:
        tr_lines = ["TRANSITIONS: pass" + (" (%d crossfade(s), no wipes-only rule in the spec)" % len(tr_findings) if tr_findings else "")]
    results.append({"gate": "transitions", "rc": 0 if not tr_highs else 1, "secs": per_secs, "tail": tr_lines[-6:]})

    return results


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("--json-dir", help="directory to write per-gate JSON outputs")
    ap.add_argument("--run-id", default="shared")
    a = ap.parse_args()
    outs = {}
    if a.json_dir:
        os.makedirs(a.json_dir, exist_ok=True)
        outs = {
            "vertical_layout": os.path.join(a.json_dir, f"fg-vlayout-{a.run_id}.json"),
            "text_clip": os.path.join(a.json_dir, f"fg-textclip-{a.run_id}.json"),
            "legibility": os.path.join(a.json_dir, f"fg-legibility-{a.run_id}.json"),
            "typography": os.path.join(a.json_dir, f"fg-typography-{a.run_id}.json"),
            "transitions": os.path.join(a.json_dir, f"fg-transitions-{a.run_id}.json"),
        }
    res = run_shared_dom(a.project, json_outs=outs)
    print(json.dumps(res, indent=1))
    if any(r["rc"] == 2 for r in res):
        return 2
    return 1 if any(r["rc"] != 0 for r in res) else 0


if __name__ == "__main__":
    sys.exit(main())

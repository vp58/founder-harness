#!/usr/bin/env python3
"""Listicle tool scene gate (feedback: "the animations and UIs are still not rich or related to the product,
like one is a checklist. they are all checklists").

Fails a video when: a tool scene uses a row-and-status layout or a thin one-widget wireframe; two tools share one
screen structure; a product screen lacks researched structure (brand colours, navigation, 2+ panels, a basis with the
vendor URL); or a scene's on-screen words do not use its product category's vocabulary. Usage: ui_variety_qa.py <project-dir>.
Non-listicle projects pass untouched. Exit 0 pass, 1 fail.
"""
import json, os, re, sys

# Patterns for hand-built scenes that are not rows. Reject other legacy scenes that flip three rows.
LEGACY = {"yourco-run": "agent-run", "appian-lanes": "flow", "bpmn-model": "flow", "camunda-flow": "flow",
          "pipe-board": "board", "monday-board": "board", "logicgate-heatmap": "heat", "form-builder": "editor"}
EXEMPT_VOCAB = {"yourco-run"}
VOCAB = {
    "property-management": "payables bill income expenses profit loss budget charge deposit balances insured rent roll unit units lease leases tenant tenants work order orders vacant occupied vacancy owner owners maintenance leasing inspection renewal delinquent listing residents applicant ledger",
    "ehs-environmental": "environment environmental aspect aspects impact impacts emissions emission permit permits waste water air chemical chemicals safety incident incidents audit audits obligation obligations legal register compliance sustainability risk resources site sites",   # ISO 14001 (EHS and environmental management suites)
    "grc-compliance": "control controls evidence risk risks audit framework soc iso gdpr policy test tests vendor issue remediation trust",
    "audit-finance": "audit workpaper workpapers ledger trial balance sign-off signoff tick request requests sample filing xbrl close journal variance",
    "policy-training": "policy policies attestation attest version course quiz lesson training onboarding sop role read learner",
    "quality": "capa deviation nonconformance batch change document documents training supplier complaint audit design",
    "itsm-support": "ticket tickets incident sla queue request catalog agent asset change priority",
    "bpm-lowcode": "process workflow form gateway task case app rule bpmn lane step connector agent",
    "work-management": "board sprint task tasks project timeline status owner automation doing done backlog",
    "financial-regulatory": "license licenses trade review archive surveillance appointment filing disclosure marketing adviser kyc aml",
    "hr-onboarding": "hire onboarding offer payroll benefits manager employee new role",
    "procurement": "supplier suppliers vendor vendors onboarding onboard portal risk spend invoice invoices payment payments pay approval approved request requests contract contracts tax screening diligence purchase order orders intake renewal",
    "kyc-aml": "kyc kyb aml customer customers identity verify verified verification screening sanctions pep peps alert alerts case cases risk monitoring transaction transactions onboarding watchlist fraud review approved document documents entity client clients",
    "manufacturing": "production work order orders batch batches deviation deviations yield station stations shift shifts operator operators line inspection material materials release dispense weigh standard guide guides skills assets downtime make stock training workforce workflows apps",
    "healthcare": "patient patients referral referrals intake schedule scheduling capacity bed beds surgery surgical cases discharge care gap gaps chart charts authorization claims credentialing provider providers privileges enrollment staffing shift shifts quality incident incidents infusion rooms census queue tasks agents access throughput workforce document documents forms records approval approvals project projects dashboard requests flows plans verified review",
    "legal-ops": "matter matters intake intakes case cases caseload conflict request requests review approval approved triage filing deadline contract counsel sign-off signed documents agent",
}
PANELS = {"stat", "donut", "hbars", "vbars", "ledger", "record", "insight"}
SHELLS = {"sidebar", "rail", "tabs", "none"}
BRAND_KEYS = {"bar", "barInk", "side", "sideInk", "bg", "panel", "ink", "accent"}


def app_errors(nm, m):
    d, errs = m.get("data") or {}, []
    if d.get("shell") not in SHELLS:
        errs.append("%s: shell must be one of %s, matching the real product's navigation" % (nm, sorted(SHELLS)))
    if BRAND_KEYS - set(d.get("brand") or {}):
        errs.append("%s: brand colours missing %s" % (nm, sorted(BRAND_KEYS - set(d.get("brand") or {}))))
    if d.get("shell") != "none" and len(d.get("nav") or []) < 3:
        errs.append("%s: needs 3+ of the product's real navigation items" % nm)
    pt = [p.get("type") for p in d.get("panels") or []]
    if len(pt) < 2 or len(set(pt)) < 2 or set(pt) - PANELS:
        errs.append("%s: needs 2+ different panels from %s, got %s" % (nm, sorted(PANELS), pt))
    if "http" not in m.get("basis", ""):
        errs.append("%s: basis must name the vendor page URL the screen was researched from" % nm)
    return errs


def words(m):
    def walk(x):
        if isinstance(x, str):
            yield x
        elif isinstance(x, dict):
            for v in x.values():
                yield from walk(v)
        elif isinstance(x, list):
            for v in x:
                yield from walk(v)
    return set(re.findall(r"[a-z][a-z0-9-]+", " ".join([m.get("title", "")] + list(walk(m.get("data", {}))) + list(walk(m.get("items", [])))).lower()))


def check(spec):
    errs, seen = [], {}
    for e in spec["entries"]:
        m, nm = e.get("mock") or {}, e["name"]
        if m.get("type") == "shot":
            # Real vendor screenshot (approved by the owner). It is the product's own interface, so
            # variety is real by construction; it must carry its file and a dated public source.
            if not m.get("src") or "http" not in (m.get("basis") or ""):
                errs.append("%s: a real screen needs mock.src and a basis naming its public source page" % nm)
            if m.get("src") in seen:
                errs.append("%s and %s use the same screenshot" % (seen[m["src"]], nm))
            seen.setdefault(m.get("src"), nm)
            continue
        if m.get("scene") == "rich":
            if m.get("ui") != "app":
                errs.append("%s: ui %s is a thin wireframe; build its real screen with ui app" % (nm, m.get("ui"))); continue
            errs += app_errors(nm, m)
            d = m.get("data") or {}
            pat = "%s:%s" % (d.get("shell"), "+".join(sorted(p.get("type", "") for p in d.get("panels") or [])))
        elif m.get("scene") in LEGACY:
            pat = LEGACY[m["scene"]]
        else:
            errs.append("%s: scene %s is a retired row-and-status layout; use a rich interface for its product" % (nm, m.get("scene"))); continue
        if pat in seen:
            errs.append("%s and %s share the %s interface" % (seen[pat], nm, pat))
        seen.setdefault(pat, nm)
        if m.get("scene") in EXEMPT_VOCAB:
            continue
        cat = m.get("category")
        if cat not in VOCAB:
            errs.append("%s: mock.category %s is not one of %s" % (nm, cat, sorted(VOCAB))); continue
        hits = words(m) & set(VOCAB[cat].split())
        if len(hits) < 2:
            errs.append("%s: on-screen words do not read as %s (matched %s)" % (nm, cat, sorted(hits)))
    return errs


def main():
    proj = os.path.abspath(sys.argv[1])
    look = os.path.join(proj, "look.json")
    if not os.path.exists(look) or "listicle" not in open(look).read():
        print("ui_variety: not a listicle, skipped"); return 0
    slug = re.sub(r"-vertical$", "", os.path.basename(proj))
    sp = os.path.join(os.path.dirname(proj), "listicle-shared", "specs", slug + ".json")
    if not os.path.exists(sp):
        print("FAIL ui_variety: no spec for " + slug); return 1
    spec = json.load(open(sp))
    errs = [] if spec.get("trial_of") else check(spec)
    for x in errs:
        print("FAIL ui_variety: " + x)
    print("ui_variety: %s" % ("FAIL" if errs else "PASS"))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())

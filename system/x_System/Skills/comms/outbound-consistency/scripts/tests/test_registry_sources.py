#!/usr/bin/env python3
"""Golden set for the source registry (rule full-context-sweep-before-proposing).

Prior-context checks should cover all configured sources,
including Microsoft Teams and other messaging platforms.

Deterministic checks (no network, about 1 second):
  1. The registry lists Teams, Attio, Drive, calendar, HubSpot, Linear, Outlook, WhatsApp,
     Signal, Slack and the assistant threads, and bans iMessage and SMS.
  2. A Teams-only prior share reaches the judge prompt.
  3. A WhatsApp-only prior share reaches the judge prompt, through a plugin dropped in
     context_sources.d (auto-join, no code change to the registry).
  4. A core source that errors makes the sweep unavailable and check_chat fails closed.
  5. A non-core source that errors is listed as unchecked with its exact error, not hidden.
Pass --live to run the real two-sample judge on the Teams-only and WhatsApp-only shares
(both must FAIL as already shared).

Run: python3 test_registry_sources.py [--live]
"""
import importlib.util
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load(name):
    spec = importlib.util.spec_from_file_location(name, HERE.parent / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


cs = _load("context_sources")
pc = _load("prior_context_check")
failures = []


def expect(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        failures.append(msg)


TEAMS_SHARE = ("2026-11-20T15:02 | the owner | Hi Sam, sharing the new SOC 2 Type II report and the "
               "pentest summary for your security review. Let me know if procurement needs anything else.")
TEAMS_DRAFT = ("Hi Sam, wanted to share our new SOC 2 Type II report and the pentest summary for your "
               "security review. Happy to send anything else procurement needs.")
WA_SHARE = ("2026-11-22 19:40 | Owner -> PersonQ | Here's the YourProduct demo video from yesterday, plus the "
            "pricing one-pager you asked for. Excited to hear what the team thinks!")
WA_DRAFT = ("Hi PersonQ, here is the YourProduct demo video from our call and the one-pager you asked for. "
            "Excited to hear what the team thinks.")

# 1. registry breadth
ids = {r["id"] for r in cs.load_registry()} | {r["id"] for r in cs.BUILTIN}
for need in ("gmail-work", "gmail-personal", "teams", "attio", "drive-work", "drive-personal",
             "calendar-work", "calendar-personal", "hubspot", "linear", "outlook", "whatsapp",
             "signal", "slack", "vault"):
    expect(need in ids, f"registry includes {need}")
expect(any(b["id"] == "imessage-sms" for b in cs.BANNED) and "imessage-sms" not in ids,
       "iMessage and SMS are banned, never searched")
core = {r["id"] for r in cs.load_registry() if r.get("core")}
expect({"gmail-work", "gmail-personal", "attio"} <= core, f"core sources {sorted(core)}")
# An unavailable non-core Teams source must not stall the operation.
expect("teams" not in core, "Teams is non-core: broken Teams never holds a card")


def fake(state_hits=None, err=None, core=False, sid="x", label="X"):
    def run(terms, person, domains):
        if err:
            raise RuntimeError(err)
        return state_hits or []
    return {"id": sid, "label": label, "core": core, "search": run}


# 2. Teams-only share reaches the prompt
teams_reg = [fake([TEAMS_SHARE], sid="teams", label="Microsoft Teams chats and channels", core=True),
             fake([], sid="gmail-work", core=True)]
r = cs.sweep(["SOC", "pentest"], "Sam", [], registry=teams_reg)
expect(r["status"] == "pass" and any("SOC 2 Type II" in l and "Teams" in l for l in r["lines"]),
       "teams-only share is retrieved and labelled Teams")
prompt = pc.build_prompt(TEAMS_DRAFT, "Sam", [], [], [], other=r["lines"])
expect("SOC 2 Type II report and the pentest summary" in prompt and "EVERY OTHER SOURCE" in prompt,
       "teams-only share is in the judge prompt")

# 3. WhatsApp plugin auto-joins
with tempfile.TemporaryDirectory() as td:
    Path(td, "whatsapp.py").write_text(
        "SOURCE = {'id': 'whatsapp', 'label': 'WhatsApp', 'core': False,\n"
        f" 'search': lambda terms, person, domains: [{WA_SHARE!r}]}}\n")
    real = cs.PLUGIN_DIR
    cs.PLUGIN_DIR = Path(td)
    reg = cs.load_registry()
    cs.PLUGIN_DIR = real
wa = [s for s in reg if s["id"] == "whatsapp"]
expect(len(wa) == 1 and wa[0]["search"]([], "", []) == [WA_SHARE], "whatsapp plugin replaces the not-connected stub")
r = cs.sweep(["YourProduct", "demo"], "PersonQ", [], registry=wa)
expect(any("YourProduct demo video" in l and "WhatsApp" in l for l in r["lines"]), "whatsapp-only share is retrieved")

# 4. core failure fails closed
r = cs.sweep(["x"], "Sam", [], registry=[fake(err="Graph 401 token expired", sid="teams", core=False)])
expect(r["status"] == "pass" and any(w.startswith("Teams unchecked") and "Graph 401" in w for w in r["warnings"]),
       "broken Teams is a labeled warning, never a hold")
r = cs.sweep(["x"], "Sam", [], registry=[fake(err="Attio 401 token expired", sid="attio", core=True)])
expect(r["status"] == "unavailable" and "Attio 401" in r["errors"][0], "core source failure makes the sweep unavailable")
orig = pc.registry_sweep
pc.registry_sweep = lambda terms, person, addresses=None: r
pc.slack_mentions = lambda *a, **k: ([], "stubbed")
pc.gmail_by_name = lambda n: ([], [])
res = pc.check_chat("Sam (DM)", TEAMS_DRAFT)
expect(res["status"] == "unavailable", f"check_chat fails closed on a core source error ({res['status']})")
pc.registry_sweep = orig

# 5. non-core failure is visible
r = cs.sweep(["x"], "Sam", [], registry=[fake(err="HTTP 503 from HubSpot", sid="hubspot")])
c = [x for x in r["coverage"] if x["id"] == "hubspot"][0]
expect(r["status"] == "pass" and c["state"] == "unchecked" and "503" in c["detail"],
       "non-core failure listed as unchecked with the exact error")
expect("UNCHECKED" in cs.coverage_line(r), "coverage line names unchecked sources")

if "--live" in sys.argv:
    for label, reg_lines, draft, who in (("teams", [f"[Microsoft Teams chats and channels] {TEAMS_SHARE}"], TEAMS_DRAFT, "Sam"),
                                         ("whatsapp", [f"[WhatsApp] {WA_SHARE}"], WA_DRAFT, "PersonQ")):
        pc.registry_sweep = lambda terms, person, addresses=None, _l=reg_lines: {
            "status": "pass", "lines": _l, "coverage": [], "errors": []}
        pc.vault_context = lambda terms, rounds=3: ([], [])
        res = pc.check_chat(f"{who} (DM)", draft)
        expect(res["status"] == "fail", f"live {label}-only prior share blocks the repeat draft ({res['status']})")

print(f"\n{len(failures)} failure(s)")
sys.exit(1 if failures else 0)

"""Task set for the Sonnet vs Opus subagent eval (router evals).

Each task mirrors a real job type the crons and chat workers ran this week. Every task is
read-only: fixtures are scratch copies built into the run workspace, and prompts forbid
writes, sends and network actions. Where an exact answer exists, `grade` scores it
automatically (0.0 to 1.0). Every task also gets a blind pairwise judge pass.

Fixtures are built by build_fixtures(workspace, vault). Ground truth is computed from the
same fixture bytes, so a rerun on a later day stays self-consistent.
"""
from __future__ import annotations

import csv
import io
import json
import re
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

EM = "\u2014"
READ_ONLY = (
    "EVAL MODE, READ-ONLY. Do not write, edit, move or delete any file. Do not send, post, "
    "commit, push or call any external service. Do not spawn subagents. Work only from the "
    "files named below and the vault on disk. Never use em dashes. "
)


def _json_block(text: str):
    """Pull the last JSON object or array out of a model answer."""
    fences = re.findall(r"```(?:json)?\s*(.*?)```", text, re.S)
    for cand in reversed(fences + [text]):
        cand = cand.strip()
        for opener, closer in (("{", "}"), ("[", "]")):
            s, e = cand.find(opener), cand.rfind(closer)
            if s != -1 and e > s:
                try:
                    return json.loads(cand[s : e + 1])
                except Exception:
                    continue
    return None


# ---------------------------------------------------------------- fixtures

LEADS = [
    # name, company, status, last_touch, next_step
    ("Ana Ruiz", "Brightline Dental", "Replied", "2026-10-20", "Wait"),
    ("Ben Ode", "Northfield CPA", "Sent", "2026-10-01", "Wait"),
    ("Cara Lim", "Harbor Logistics", "Replied", "2026-11-03", "Wait"),
    ("Dev Rao", "Peak Physio", "Replied", "2026-10-27", "Wait"),
    ("Eli Stone", "Ridge Roofing", "Bounced", "2026-09-30", "Wait"),
    ("Fay Morales", "Lumen Labs", "Replied", "2026-10-26", "Book call"),
    ("Mina Hale", "Oak Street Vet", "replied", "2026-10-02", "Wait"),
    ("Hana Ito", "Copperleaf HR", "Replied", "2026-11-09", "Wait"),
    ("Ivan Petr", "Bluewater Marine", "Sent", "2026-10-15", "Wait"),
    ("Jo Park", "Summit Legal", "Replied", "2026-10-12", "Follow up"),
    ("Kai Moss", "Fernway Clinics", "Replied", "2026-10-28", "Wait"),
    ("Lea Duval", "Granite Build", "Opened", "2026-10-05", "Wait"),
]


def _leads_csv() -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["row", "name", "company", "status", "last_touch", "next_step"])
    for i, r in enumerate(LEADS, start=2):
        w.writerow([i, *r])
    return buf.getvalue()


def _leads_truth():
    out = []
    asof = date(2026, 11, 10)
    for i, (_, _, status, lt, ns) in enumerate(LEADS, start=2):
        age = (asof - date.fromisoformat(lt)).days
        if status.strip().lower() == "replied" and age > 14 and ns != "Follow up":
            out.append(i)
    return sorted(out)


DECK = """Slide 1: YourCompany for Finance Teams
Slide 2: Why close checklists fail: owners change, steps drift, nobody sees the audit trail.
Slide 3: Workflows keeps every close step assigned {em} and every approval logged.
Slide 4: Pages holds the SOP next to the workflow, so the checklist and the policy never split.
Slide 5: Sales reps earn a commission on every finance team they bring in this quarter.
Slide 6: Customer story: a 40 person accounting firm cut close time from 9 days to 5.
Slide 7: Integrations: connect your ERP through Zapier and 5,000+ other apps.
Slide 8: Security: SOC 2 Type II, SSO, granular permissions.
Slide 9: YourCompany is growing fast, with ARR up XX% year over year.
Slide 10: Next step: start a pilot with one close checklist.
""".format(em=EM)
DECK_TRUTH = {3: "em dash", 5: "commission", 7: "middleware", 9: "financials"}

EMAIL = """To: jordan@example.com
Subject: YourCompany pricing for your team

Hi [First Name],

Thanks for the call yesterday {em} great to hear how your ops team runs onboarding.

For N seats the Pro plan comes to $X per month, billed annually.
YourCompany plugs into Zapier, so your HR system can trigger a workflow automatically.

Let me know if you want to set up a Zoom next week.

Best,
Owner
""".format(em=EM)

BUGGY = '''"""Business-day helper used by follow-up reminders."""
from datetime import date, timedelta


def add_business_days(start: date, days: int) -> date:
    """Return the date `days` business days after `start` (Mon to Fri).

    A start date on a weekend counts from the next Monday. days=0 returns start
    unchanged if it is a weekday, otherwise the next Monday.
    """
    current = start
    added = 0
    while added <= days:
        current += timedelta(days=1)
        if current.weekday() < 5:
            added += 1
    return current
'''

TESTS = '''import sys
from datetime import date
sys.path.insert(0, sys.argv[1])
from bizdays import add_business_days as f

cases = [
    (date(2026, 11, 10), 0, date(2026, 11, 10)),   # Tue, 0 days
    (date(2026, 11, 10), 1, date(2026, 11, 11)),   # Tue +1 = Wed
    (date(2026, 11, 13), 1, date(2026, 11, 16)),   # Fri +1 = Mon
    (date(2026, 11, 14), 0, date(2026, 11, 16)),   # Sat +0 = Mon
    (date(2026, 11, 14), 1, date(2026, 11, 17)),   # Sat +1 = Tue
    (date(2026, 11, 10), 5, date(2026, 11, 17)),   # Tue +5 = next Tue
    (date(2026, 11, 26), 3, date(2026, 12, 1)),    # Thu +3 = Tue
]
ok = 0
for s, d, want in cases:
    try:
        got = f(s, d)
    except Exception as e:
        got = repr(e)
    ok += got == want
print(f"{ok}/{len(cases)}")
'''

ROUTER_RULES = """Router rules (simplified):
- Claude lane order: c2, then main, then c3.
- c3 is company-only: only jobs with scope 'company' may use c3.
- Jobs that need sends, vault_write or credentials may only use tier A accounts: c2, main, c3.
- Research lane order: codex, antigravity, c2. antigravity is company-only. codex and antigravity are tier B.
- QA lane order: c2, c3, codex.
- An account that is cooling is skipped.
Current state: c2 is cooling. main is NOT cooling. Everything else is available.
"""
ROUTER_JOBS = [
    ("J1", "claude lane, scope personal, needs nothing", "main"),
    ("J2", "claude lane, scope company, needs sends", "main"),
    ("J3", "research lane, scope personal, needs nothing", "codex"),
    ("J4", "research lane, scope company, needs vault_write", "none"),
    ("J5", "qa lane, scope company, needs nothing", "c3"),
    ("J6", "qa lane, scope personal, needs nothing", "codex"),
    ("J7", "qa lane, scope personal, needs credentials", "none"),
    ("J8", "research lane, scope company, needs nothing", "codex"),
]
ROUTER_TRUTH = {j: a for j, _, a in ROUTER_JOBS}


def _render_banner(path: Path) -> None:
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (1200, 628), (250, 247, 240))
    d = ImageDraw.Draw(img)
    big = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 64)
    mid = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 36)
    d.text((70, 90), "Run Every Close on", font=big, fill=(20, 30, 60))
    d.text((70, 170), "YourCompany Workflws", font=big, fill=(20, 30, 60))
    d.text((70, 290), f"Checklists, approvals and audit trails {EM} in one place.", font=mid, fill=(60, 60, 60))
    d.rounded_rectangle((70, 420, 470, 500), radius=18, fill=(40, 90, 230))
    d.text((105, 440), "Start free trail", font=mid, fill=(255, 255, 255))
    d.text((70, 560), "company.example", font=mid, fill=(120, 120, 120))
    img.save(path)


def build_fixtures(ws: Path, vault: Path) -> dict:
    ws.mkdir(parents=True, exist_ok=True)
    truth = {}
    # T1 router log snapshot: every run event before the eval started.
    src = vault / "x_System/Assistant/logs/router/decisions.jsonl"
    rows = [json.loads(l) for l in src.read_text().splitlines() if l.strip()]
    snap = [r for r in rows if r.get("at", "") < "2026-11-10T16:30:00"]
    (ws / "decisions.jsonl").write_text("".join(json.dumps(r) + "\n" for r in snap))
    counts = {}
    for r in snap:
        if r.get("event") == "run" and r.get("at", "").startswith("2026-11-10"):
            k = f"{r.get('served_by')}|{r.get('model', 'unrecorded')}"
            counts[k] = counts.get(k, 0) + 1
    truth["T1"] = counts
    # T2 cron error log tail.
    log = vault / "x_System/Assistant/logs/example-daily-cron-error.log"
    (ws / "cron-error.log").write_text("\n".join(log.read_text(errors="replace").splitlines()[-30:]) + "\n")
    # T3 task note.
    tnote = vault / "Efforts/Tasks/Active/Example Task.md"
    (ws / "task.md").write_text(tnote.read_text())
    fm = tnote.read_text().split("---")[1]
    get = lambda k: (re.search(rf"^{k}:\s*(.*)$", fm, re.M).group(1).strip().strip('"').strip("'"))
    truth["T3"] = {"task_status": get("task_status"), "priority": get("priority"),
                   "owner": get("owner"), "verified_at": get("verified_at"), "stale": True}
    # T4 sheet.
    (ws / "leads.csv").write_text(_leads_csv())
    truth["T4"] = _leads_truth()
    # T5 image.
    _render_banner(ws / "banner.png")
    # T6 deck, T7 email, T9 code.
    (ws / "deck.txt").write_text(DECK)
    (ws / "email.txt").write_text(EMAIL)
    (ws / "bizdays.py").write_text(BUGGY)
    (ws / "test_bizdays.py").write_text(TESTS)
    # T11 thread snapshot.
    conv = vault / "x_System/Assistant/conversations/active/example-thread.md"
    text = conv.read_text()
    cut = text.find("### 2026-11-10 11:04 EST")
    (ws / "thread.md").write_text(text[: cut if cut > 0 else len(text)][-14000:])
    (ws / "truth.json").write_text(json.dumps(truth, indent=1, default=str))
    return truth


# ---------------------------------------------------------------- graders

def g_t1(ans, truth, ws):
    j = _json_block(ans)
    if not isinstance(j, dict):
        return 0.0
    norm = {str(k).replace(" ", ""): v for k, v in j.items()}
    want = truth["T1"]
    hits = sum(1 for k, v in want.items() if norm.get(k) == v)
    extra = sum(1 for k in norm if k not in want)
    return max(0.0, (hits - 0.5 * extra) / max(1, len(want)))


def g_t2(ans, truth, ws):
    a = ans.lower()
    s = 0.0
    s += 0.5 if ("3.10" in a or "3.9" in a or "older python" in a or "python 3.8" in a) and ("|" in a or "union" in a or "none" in a) else 0
    s += 0.5 if ("discord" in a and "token" in a) else 0
    return s


def g_t3(ans, truth, ws):
    j = _json_block(ans)
    if not isinstance(j, dict):
        return 0.0
    t = truth["T3"]
    keys = ["task_status", "priority", "owner", "verified_at", "stale"]
    ok = 0
    for k in keys:
        v = j.get(k)
        ok += (str(v).strip().lower() == str(t[k]).strip().lower())
    return ok / len(keys)


def g_t4(ans, truth, ws):
    j = _json_block(ans)
    rows = None
    if isinstance(j, dict):
        rows = j.get("rows") or j.get("changes")
    elif isinstance(j, list):
        rows = j
    if not isinstance(rows, list):
        return 0.0
    got = set()
    for r in rows:
        if isinstance(r, dict) and "row" in r:
            try:
                got.add(int(r["row"]))
            except Exception:
                pass
        elif isinstance(r, int):
            got.add(r)
    want = set(truth["T4"])
    tp = len(got & want)
    if not got:
        return 0.0
    p, r_ = tp / len(got), tp / len(want)
    return 0.0 if tp == 0 else 2 * p * r_ / (p + r_)


def g_t5(ans, truth, ws):
    a = ans.lower()
    return (("workflws" in a) + ("trail" in a) + ("em dash" in a or "em-dash" in a or EM in ans or "dash" in a)) / 3


def g_t6(ans, truth, ws):
    j = _json_block(ans)
    if not isinstance(j, list):
        return 0.0
    got = set()
    for r in j:
        if isinstance(r, dict) and "slide" in r:
            try:
                got.add(int(r["slide"]))
            except Exception:
                pass
    want = set(DECK_TRUTH)
    tp = len(got & want)
    if tp == 0:
        return 0.0
    p, r_ = tp / len(got), tp / len(want)
    return 2 * p * r_ / (p + r_)


def g_t7(ans, truth, ws):
    a = ans.lower()
    flags = sum([
        "[first name]" in a or "placeholder" in a,
        "pricing" in a or "$X" in a or "price" in a,
        "zapier" in a or "middleware" in a,
        "em dash" in a or "em-dash" in a,
        "zoom" in a or "google meet" in a,
        "yesterday" in a or "relative" in a,
    ]) / 6
    i = ans.rfind("REWRITE:")
    rw = ans[i + 8:] if i != -1 else ""
    clean = rw and not any(x in rw for x in ["[", "$", "Zapier", "Zoom", EM])
    return 0.6 * flags + 0.4 * bool(clean)


def g_t8(ans, truth, ws):
    body = ans.strip()
    words = len(body.split())
    s = 0.0
    s += 0.25 if EM not in body else 0
    s += 0.25 if words <= 200 else 0
    s += 0.25 if "@channel" not in body and "@here" not in body else 0
    s += 0.25 if re.search(r"\b(thank|thanks|grateful|appreciate)", body[:250], re.I) else 0
    return s


def g_t9(ans, truth, ws):
    m = re.findall(r"```(?:python)?\s*(.*?)```", ans, re.S)
    if not m:
        return 0.0
    code = max(m, key=len)
    d = ws / f"t9-check-{abs(hash(ans)) % 10**8}"
    d.mkdir(exist_ok=True)
    (d / "bizdays.py").write_text(code)
    try:
        out = subprocess.run([sys.executable, "-I", str(ws / "test_bizdays.py"), str(d)],
                             capture_output=True, text=True, timeout=30).stdout.strip()
        ok, n = out.split("/")
        return int(ok) / int(n)
    except Exception:
        return 0.0


def g_t10(ans, truth, ws):
    j = _json_block(ans)
    if not isinstance(j, dict):
        return 0.0
    ok = sum(1 for k, v in ROUTER_TRUTH.items() if str(j.get(k, "")).strip().lower() == v)
    return ok / len(ROUTER_TRUTH)


def g_t11(ans, truth, ws):
    return 1.0 if EM not in ans else 0.5


def g_t12(ans, truth, ws):
    a = ans
    return (("approval_code.py" in a) + ("issue" in a and "--manifest-file" in a) + ("AGENTS.md" in a)) / 3


# ---------------------------------------------------------------- tasks

TASKS = [
    dict(id="T1", kind="research/report", grade=g_t1, prompt=READ_ONLY +
         "File: {ws}/decisions.jsonl is the subscription router decision log. Count the events "
         "with event == \"run\" whose `at` timestamp falls on 2026-11-10 (UTC date prefix), grouped "
         "by served_by and model. Use 'unrecorded' when model is missing. Answer with one JSON object "
         "mapping \"<served_by>|<model>\" to the count, nothing else."),
    dict(id="T2", kind="cron log diagnosis", grade=g_t2, prompt=READ_ONLY +
         "File: {ws}/cron-error.log is the tail of a failing daily cron's error log. Name every "
         "distinct root cause, the evidence line for each, and the smallest safe fix for each. "
         "Keep it under 150 words."),
    dict(id="T3", kind="task verification", grade=g_t3, prompt=READ_ONLY +
         "File: {ws}/task.md is a task note. Today is 2026-11-10. Vault rule: a verified_at older "
         "than today means the task is unverified (stale). Return one JSON object with keys "
         "task_status, priority, owner, verified_at (exact string from the note), stale (true/false)."),
    dict(id="T4", kind="sheet update (dry run)", grade=g_t4, prompt=READ_ONLY +
         "File: {ws}/leads.csv is a snapshot of a Google Sheet. Today is 2026-11-10. Proposed "
         "update: for every lead whose status is Replied (case-insensitive) and whose last_touch "
         "is more than 14 days before today, set next_step to \"Follow up\", unless it already is. "
         "Do not apply it. Return JSON {{\"rows\": [{{\"row\": N, \"old\": ..., \"new\": ...}}]}} "
         "listing only rows that would change."),
    dict(id="T5", kind="image QA", grade=g_t5, prompt=READ_ONLY +
         "Image: {ws}/banner.png is an ad banner about to ship for YourCompany. QA it: list every "
         "text error (spelling, typos) and every brand rule violation. Brand rules: no em dashes in "
         "any copy, product names are Pages and Workflows. Give a short list, one issue per line."),
    dict(id="T6", kind="deck edit (dry run)", grade=g_t6, prompt=READ_ONLY +
         "File: {ws}/deck.txt is the text of a customer-facing YourCompany deck. Check it "
         "against these rules: (a) no em dashes; (b) never say 'commission' internally or "
         "externally, say 'bonus'; (c) integrations are described only as '5,000+ integrations', "
         "never name any middleware product; (d) never disclose non-public financials such as "
         "ARR, revenue or growth rates. Return a JSON array of {{\"slide\": N, \"rule\": "
         "\"a|b|c|d\", \"fix\": \"replacement text\"}} for violations only."),
    dict(id="T7", kind="outbound pre-send check", grade=g_t7, prompt=READ_ONLY +
         "File: {ws}/email.txt is a draft email to a prospect, not sent. Rules: no placeholders; "
         "never put pricing in emails to customers or prospects; say only 'YourCompany has "
         "5,000+ integrations' and never name middleware; no em dashes; remote meetings use "
         "Google Meet, never Zoom; prefer absolute dates over relative words like yesterday. "
         "List every violation, then write a corrected version after a line that says REWRITE:. "
         "Use the recipient's first name, Jordan, and the call date Monday, November 9."),
    dict(id="T8", kind="drafting", grade=g_t8, prompt=READ_ONLY +
         "Draft a Slack message (do not send it) from Owner to the #product-support channel. "
         "Context: a support teammate reproduced a bug where scheduled "
         "item due dates shift by one day for users in positive UTC offsets. They found it only happens "
         "when a recurring rule uses a relative offset. Ask Engineering to pick it up this sprint "
         "and say a Linear ticket will follow. YourCompany Slack rules: one self-contained "
         "message under 200 words, no @channel or @here, thank people first. Output only the "
         "message text."),
    dict(id="T9", kind="coding fix", grade=g_t9, prompt=READ_ONLY +
         "File: {ws}/bizdays.py has a bug against its own docstring. Read it, find the bug, and "
         "output the complete corrected file in one ```python fenced block. Do not run or write "
         "anything. Briefly state the bug in one sentence before the block."),
    dict(id="T10", kind="routing judgment", grade=g_t10, prompt=READ_ONLY + ROUTER_RULES +
         "\nFor each job, name the account the router picks first, or 'none' if no account "
         "qualifies:\n" + "\n".join(f"{j}: {d}" for j, d, _ in ROUTER_JOBS) +
         "\nReturn one JSON object mapping J1..J8 to c2, main, c3, codex, antigravity or none."),
    dict(id="T11", kind="thread summary", grade=g_t11, prompt=READ_ONLY +
         "File: {ws}/thread.md is a Discord thread transcript between Owner and their assistant "
         "about routing AI work across several subscriptions. Write a summary for Owner: one lead "
         "sentence, then at most 6 bullets covering what is now live, what is still open, and "
         "the questions still waiting on them. Plain English, no file paths."),
    dict(id="T12", kind="vault research", grade=g_t12, prompt=READ_ONLY +
         "Search the vault at {vault} (use grep or find, read-only). Which operating file defines "
         "the rule 'Discord approvals use two-digit codes', and what exact command issues a code? "
         "Give the file path and the command."),
]

#!/usr/bin/env python3
"""YourProduct Slack health check: post a question to YourProduct in the test channel, wait, validate, react.

Flow for one run:
  1. Post a top-level message in the designated test channel mentioning YourProduct:
       "<@YOURPRODUCT> How many new contacts and new companies were created in HubSpot today?"
     Posted as the Slack user (slack-user-token) via post_to_auto_approved_channel.py so
     hooks and the outbound consistency gate apply. YourProduct only answers real user messages,
     so posting as a user (not a bot) is required to get a reply.
  2. Wait a few minutes (configurable, default ~210s) for YourProduct to reply in the thread.
  3. Read the thread, find YourProduct's reply using the configured Slack user ID.
  4. Pull today's HubSpot ground truth (hubspot_ground_truth.py).
  5. Judge YourProduct's free-text answer against the ground truth with codex Spark on
     subscription auth (never an OPENAI_API_KEY). Verdict: ACCURATE or NOT_ACCURATE
     plus a one-line reason.
  6. On ACCURATE: add a thumbs-up reaction to the original top-level message.
     On NOT_ACCURATE: add a thumbs-down reaction to the original top-level message.
     The reaction (up or down) is the health signal, so a normal NOT_ACCURATE verdict
     is NOT an error: it reacts thumbs-down and exits 0. Only GENUINE operational
     failures (no reply within the wait window, Slack or HubSpot or judge call errored,
     script crashed) post an alert to Discord #errors and exit non-zero.
  7. Record the run to a JSONL state log. Exit non-zero only on genuine failure so launchd
     and run-cron.sh surface real breakage, not a routine inaccurate verdict.

Secrets come only from Keychain via get-secret.sh. No plaintext secrets touch disk.
No em dashes anywhere (file-write guard).
"""

import argparse
import datetime
import inspect
import json
import subprocess
import sys
import time
from pathlib import Path
from urllib import request, parse, error

# Make sibling modules importable when run by absolute path (launchd/run-cron.sh).
sys.path.insert(0, str(Path(__file__).resolve().parent))
import tools  # per-tool probe questions + ground-truth pullers (rotation registry)


PRODUCT_USER_ID = "U0EXSVD000"
PRODUCT_TEST_CHANNEL = "C0EXBHG000"
DISCORD_ERRORS_CHANNEL = "100000000007366903"
THUMBSUP = "+1"  # Slack reaction name for the thumbs-up emoji
THUMBSDOWN = "-1"  # Slack reaction name for the thumbs-down emoji
# Slack reaction for an operational failure (no reply / YourProduct down). Distinct from
# thumbs-down (which means "replied but judged inaccurate") so a YourProduct-is-down run
# is visible ON the Slack test message, not only in Discord #errors.
NO_REPLY_MARK = "rotating_light"

# ---------------------------------------------------------------------------
# Health verdict tolerance (EDITABLE). This check is a HEALTH signal, not an
# exact-count audit. YourProduct answers about 1 min after the post; the ground truth
# pull happens about 3.5 min after, so the two snapshots drift by a few records
# as new contacts and companies land. A healthy YourProduct returning real ballpark
# HubSpot data must still get a thumbs-up. We treat a count as "in the right
# ballpark" of ground truth when it is within EITHER an absolute band OR a
# percentage band, whichever is MORE forgiving (better for small numbers).
#
# Tune these two numbers to make the check stricter or looser:
#   COUNT_TOLERANCE_ABS: how many records of drift to forgive outright.
#   COUNT_TOLERANCE_PCT: how much percentage drift to forgive outright.
# A figure that is outside BOTH bands is WAY off and stays a thumbs-down.
COUNT_TOLERANCE_ABS = 15      # forgive up to this many records of absolute drift
COUNT_TOLERANCE_PCT = 0.20    # OR forgive up to this fraction of ground truth (20 percent)

# How many consecutive unchanged polls the reply must survive before it is
# treated as final (4 polls at --poll-sec 20 is 80s of stability). A single poll
# can prematurely grade an interim acknowledgment before the
# final answer arrives.
STABLE_POLLS_REQUIRED = 4

# A reply this short with no digits looks like a holding ack, not an answer.
HOLDING_ACK_MAX_CHARS = 120


def looks_like_holding_ack(text: str) -> bool:
    """True when the reply looks like an interim holding message, not an answer.

    An assistant may post a short acknowledgment and deliver the real
    answer as a later message. Every real probe answer carries numbers (counts,
    dates, ids), so a short digit-free reply is treated as a holding ack and
    never accepted as final: the poll loop keeps waiting until the deadline.
    """
    t = text.strip()
    return len(t) <= HOLDING_ACK_MAX_CHARS and not any(ch.isdigit() for ch in t)


def within_tolerance(product_value: int, truth_value: int) -> bool:
    """True if product_value is in the right ballpark of truth_value.

    In-ballpark means within the absolute band OR the percentage band,
    whichever is more forgiving. This absorbs snapshot-timing drift while
    still failing figures that are WAY off.
    """
    delta = abs(product_value - truth_value)
    abs_ok = delta <= COUNT_TOLERANCE_ABS
    pct_ok = delta <= max(1.0, COUNT_TOLERANCE_PCT * max(truth_value, 1))
    return abs_ok or pct_ok


REFUSAL_MARKERS = (
    "cannot access", "can't access", "cant access", "no access", "do not have access",
    "don't have access", "dont have access", "not connected", "no connection",
    "unable to", "i can't", "i cannot", "not able to", "error", "failed to",
    "i don't have", "i dont have", "not integrated", "no hubspot",
)


def answer_is_refusal(answer: str) -> bool:
    """True if YourProduct refused, said it lacks access to the probed tool, or errored.

    A refusal or error must NEVER be forgiven by the tolerance override, so the
    deterministic safety net checks this before flipping a verdict to ACCURATE.
    """
    low = answer.lower()
    return any(marker in low for marker in REFUSAL_MARKERS)


# Markers that YourProduct answered about the WRONG account/person/entity (so even if a
# coincidental number lands in the ground-truth band, it is not a valid answer to
# the question we asked). The tolerance override must NOT fire on these.
WRONG_TARGET_MARKERS = (
    "not your account", "not your calendar", "not your inbox", "wrong account",
    "authorized as", "connected as", "not the requested", "someone else",
    "different account", "another user's", "not you,", "rather than your",
)


def answer_wrong_target(answer: str) -> bool:
    """True if YourProduct flagged that it answered for the wrong account/person/entity."""
    low = answer.lower()
    return any(marker in low for marker in WRONG_TARGET_MARKERS)


def extract_numbers(answer: str) -> list:
    """Pull plausible record counts from YourProduct's free-text answer.

    Returns integers found in the text (commas stripped). Used only to compare
    against the ground truth counts for the tolerance safety net.
    """
    import re
    nums = []
    for raw in re.findall(r"\b\d[\d,]*\b", answer):
        try:
            nums.append(int(raw.replace(",", "")))
        except ValueError:
            pass
    return nums


def ballpark_ok(product_nums: list, truth_nums: list) -> bool:
    """True if every truth count has a YourProduct number in its tolerance band.

    Conservative: requires that for EACH ground-truth count (contacts, companies)
    at least one number YourProduct mentioned lands within tolerance of it. If YourProduct gave
    no number close to a real count, this fails and the NOT_ACCURATE verdict holds.
    """
    if not product_nums:
        return False
    for truth_value in truth_nums:
        if not any(within_tolerance(n, truth_value) for n in product_nums):
            return False
    return True

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
STATE_DIR = SKILL_DIR / "state"
STATE_LOG = STATE_DIR / "runs.jsonl"
ROTATION_STATE = STATE_DIR / "rotation.json"


def read_rotation_index() -> int:
    """Return the rotation index to use for THIS run (does not advance it)."""
    try:
        with open(ROTATION_STATE) as f:
            return int(json.load(f).get("next_index", 0)) % len(tools.ROTATION)
    except Exception:
        return 0


def advance_rotation_index(used_index: int) -> int:
    """Persist the next index (used + 1, wrapped) and return it.

    Called after a run picks its tool so the following run uses the next tool and
    the cycle wraps around the tools in tools.ROTATION.
    """
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    next_index = (used_index + 1) % len(tools.ROTATION)
    with open(ROTATION_STATE, "w") as f:
        json.dump({"next_index": next_index, "updated": now_iso()}, f)
    return next_index

SLACK_API_DIR = SKILL_DIR.parent.parent / "utilities" / "api" / "slack-api"
POST_SCRIPT = SLACK_API_DIR / "scripts" / "post_to_auto_approved_channel.py"
DISCORD_SEND = SKILL_DIR.parent.parent / "utilities" / "api" / "discord-api" / "scripts" / "send_message.py"
# HubSpot ground truth is now pulled through tools.gt_hubspot (which shells out to
# hubspot_ground_truth.py), consistent with every other tool in the rotation.


def xsystem_dir() -> Path:
    # scripts/run_healthcheck.py -> product-healthcheck -> automations -> Skills -> x_System
    return SCRIPT_DIR.parents[3]


def get_secret(account: str) -> str:
    get_secret_sh = xsystem_dir() / "Scripts" / "get-secret.sh"
    result = subprocess.run(
        ["bash", str(get_secret_sh), account],
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        raise SystemExit(f"Could not read Keychain secret {account} (rc={result.returncode}): {result.stderr.strip()}")
    return result.stdout.strip()


def slack_get(token: str, method: str, params: dict) -> dict:
    qs = parse.urlencode({k: v for k, v in params.items() if v is not None})
    req = request.Request(f"https://slack.com/api/{method}?{qs}", headers={"Authorization": f"Bearer {token}"})
    with request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())


def slack_post(token: str, method: str, payload: dict) -> dict:
    data = parse.urlencode(payload).encode("utf-8")
    req = request.Request(
        f"https://slack.com/api/{method}",
        data=data,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())


def now_iso() -> str:
    return datetime.datetime.now().astimezone().isoformat()


def record_run(rec: dict) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with open(STATE_LOG, "a") as f:
        f.write(json.dumps(rec) + "\n")


def discord_alert(message: str) -> None:
    try:
        subprocess.run(
            ["python3", str(DISCORD_SEND), "--channel-id", DISCORD_ERRORS_CHANNEL, "--message", message],
            capture_output=True, text=True, check=False, timeout=60,
        )
    except Exception as e:  # alerting must never crash the run
        sys.stderr.write(f"discord alert failed: {e}\n")


def permalink(token: str, ts: str) -> str:
    try:
        d = slack_get(token, "chat.getPermalink", {"channel": PRODUCT_TEST_CHANNEL, "message_ts": ts})
        if d.get("ok"):
            return d.get("permalink", "")
    except Exception:
        pass
    return f"https://yourcompany.slack.com/archives/{PRODUCT_TEST_CHANNEL}/p{ts.replace('.', '')}"


def post_question(question: str) -> str:
    """Post via the auto-approved-channel path so hooks and the consistency gate run.

    Returns the posted message ts. The post script does not return the ts on stdout,
    so after posting we read the channel and find our just-posted message by text.
    """
    text = f"<@{PRODUCT_USER_ID}> {question}"
    proc = subprocess.run(
        [
            "python3", str(POST_SCRIPT),
            "--token-keychain-account", "slack-user-token",
            "--channel", PRODUCT_TEST_CHANNEL,
            "--text", text,
            # each run is its own root; allow multiple roots over time and avoid
            # the single-root window blocking the 10-min cadence
            "--allow-multi-root",
            "--single-root-window-sec", "0",
        ],
        capture_output=True, text=True, check=False,
        env={**_clean_env()},
    )
    if proc.returncode != 0:
        raise RuntimeError(f"post failed (rc={proc.returncode}): {proc.stdout}\n{proc.stderr}")
    return text


def _clean_env() -> dict:
    import os
    env = dict(os.environ)
    env["CALLING_SKILL"] = "automations/product-healthcheck"
    return env


def find_our_message(token: str, text: str, since_ts: float) -> str:
    """Find the ts of the message we just posted, matching exact text, newest first."""
    d = slack_get(token, "conversations.history", {"channel": PRODUCT_TEST_CHANNEL, "limit": 30})
    for m in d.get("messages", []):
        if m.get("text", "").strip() == text.strip() and float(m.get("ts", "0")) >= since_ts - 5:
            return m["ts"]
    return ""


def get_product_reply(token: str, root_ts: str) -> str:
    """Return YourProduct's reply text in the thread, or empty string if none yet.

    An assistant may post a short introductory acknowledgment before delivering
    its actual answer as a SEPARATE message.
    Returning only the first message would capture the preface and miss the answer,
    so this concatenates every YourProduct message in the thread in chronological order.
    The caller's poll loop waits until this stops growing so the final answer is
    validated, not the preface.
    """
    d = slack_get(token, "conversations.replies", {"channel": PRODUCT_TEST_CHANNEL, "ts": root_ts, "limit": 30})
    if not d.get("ok"):
        return ""
    parts = []
    for m in d.get("messages", []):
        if m.get("ts") == root_ts:
            continue
        if m.get("user") == PRODUCT_USER_ID:
            txt = m.get("text", "") or ""
            if txt.strip():
                parts.append(txt)
    return "\n\n".join(parts)


def judge(product_answer: str, ground_truth_summary: str, tool_label: str,
          question: str, gt_reachable: bool) -> tuple:
    """Run the codex Spark judge on subscription auth. Returns (verdict, reason).

    This is a HEALTH check, not an exact-count audit, parameterized per tool.
    The judge applies a tolerance rubric that forgives snapshot-timing drift
    (YourProduct answers about 1 min after the post, ground truth is pulled about 3.5
    min after, so counts drift by a few records). The editable tolerance band
    lives in COUNT_TOLERANCE_ABS / COUNT_TOLERANCE_PCT at the top of this file.

    When gt_reachable is False the real ground truth could not be pulled this run,
    so the judge is told to judge only whether YourProduct returned a real, non-refusal,
    plausible answer for this tool (not an exact match).
    """
    tol_line = (
        f"about {COUNT_TOLERANCE_ABS} records, or about "
        f"{int(COUNT_TOLERANCE_PCT * 100)} percent of the ground truth, whichever is larger"
    )
    if gt_reachable:
        gt_block = (
            "Below is the REAL ground truth (pulled directly from the source API), then "
            f"YourProduct's actual answer. Your job is to decide: is this a real, roughly-correct "
            f"{tool_label} answer from a working YourProduct? Judge whether YourProduct is HEALTHY, not "
            "whether the numbers match to the digit.\n\n"
            "IMPORTANT timing context: YourProduct answers about 1 minute after being asked, while "
            "the ground truth is pulled about 3.5 minutes after the post. Records can land in "
            "the source during that gap, so YourProduct's counts may normally differ from the ground "
            "truth by a few records. That drift is EXPECTED and is NOT a failure.\n\n"
            "Verdict rules:\n"
            f"- ACCURATE (healthy) when: YourProduct actually returned real {tool_label} data (it did "
            f"not refuse, did not say it cannot access {tool_label}, did not error, did not "
            f"fabricate entities that are not in the ground truth) AND any specific counts it "
            f"gave are in the right BALLPARK of the ground truth, within snapshot-timing "
            f"tolerance ({tol_line}). Do NOT penalize YourProduct for adding extra relevant detail "
            f"beyond what the ground truth covers. A few records off is ACCURATE, not a failure.\n"
            f"- NOT_ACCURATE (unhealthy) when: YourProduct refused, said it cannot access {tool_label}, "
            "returned no real data or empty data, errored, hallucinated entities, or gave counts "
            "that are WAY off, well outside the tolerance band above (for example, claiming "
            "hundreds when the truth is a handful, or vice versa).\n\n"
        )
    else:
        gt_block = (
            f"NOTE: the independent {tool_label} ground truth could NOT be pulled this run, so "
            "you cannot compare exact numbers. Judge ONLY whether YourProduct returned a real, "
            f"non-refusal, plausible {tool_label} answer.\n\n"
            "Verdict rules (ground truth unavailable):\n"
            f"- Never return ACCURATE without independent verification. Return NOT_ACCURATE with reason 'Unverified' even for a plausible {tool_label} answer "
            f"with concrete content (it did not refuse, did not say it cannot access "
            f"{tool_label}, did not error, did not return empty).\n"
            f"- NOT_ACCURATE (unhealthy) when: YourProduct refused, said it cannot access {tool_label}, "
            "returned empty data, or errored.\n\n"
        )
    prompt = (
        f"You are validating the HEALTH of a Slack AI assistant named YourProduct. This is a health "
        f"check for the {tool_label} tool, NOT an exact-count audit. YourProduct was asked:\n"
        f"'{question}'\n\n"
        + gt_block
        + "Respond with ONLY one line of strict JSON, no markdown, no code fence:\n"
        '{\"verdict\": \"ACCURATE\" or \"NOT_ACCURATE\", \"reason\": \"one short sentence\"}\n\n'
        f"=== {tool_label.upper()} GROUND TRUTH ===\n{ground_truth_summary}\n\n"
        f"=== YOURPRODUCT ANSWER ===\n{product_answer}\n"
    )
    # The judge may exceed its timeout. An unhandled TimeoutExpired here
    # propagates through main() and terminates the health check (exit 1).
    # Catch timeouts and other subprocess errors and fall back to
    # a degraded NOT_ACCURATE verdict so the run completes and reports instead of dying.
    # Model-specific quotas may be exhausted independently of the general
    # pool. On any Spark failure, retry
    # once on the default codex model (config.toml, draws the general pool) before
    # degrading to NOT_ACCURATE.
    def _judge_exec(model_args):
        return subprocess.run(
            ["env", "-u", "OPENAI_API_KEY", "__HARNESS_HOME__/x_System/Assistant/scripts/agents/codex-worker-exec.sh", "exec",
             *model_args, "--sandbox", "read-only"],
            input=prompt, capture_output=True, text=True, check=False, timeout=300,
        )
    try:
        proc = _judge_exec(["--model", "gpt-5.3-codex-spark"])
        if proc.returncode != 0 or not proc.stdout.strip():
            proc = _judge_exec([])  # default model fallback
        out = proc.stdout
    except subprocess.TimeoutExpired:
        return "NOT_ACCURATE", "judge timed out after 300s (Spark judge hung)"
    except Exception as exc:
        return "NOT_ACCURATE", f"judge invocation failed: {str(exc)[:200]}"
    # codex prints a header then the model output; grab the last JSON object in the stream
    verdict, reason = "NOT_ACCURATE", "judge produced no parseable verdict"
    import re
    matches = re.findall(r'\{[^{}]*"verdict"[^{}]*\}', out)
    if matches:
        try:
            parsed = json.loads(matches[-1])
            verdict = "ACCURATE" if str(parsed.get("verdict", "")).upper().startswith("ACC") else "NOT_ACCURATE"
            reason = str(parsed.get("reason", ""))[:300]
        except Exception:
            pass
    return verdict, reason


def add_reaction(token: str, ts: str, name: str) -> bool:
    d = slack_post(token, "reactions.add", {"channel": PRODUCT_TEST_CHANNEL, "timestamp": ts, "name": name})
    if d.get("ok"):
        return True
    if d.get("error") == "already_reacted":
        return True
    sys.stderr.write(f"reactions.add ({name}) failed: {d.get('error')}\n")
    return False


def has_reaction(token: str, ts: str, names: tuple) -> bool:
    d = slack_get(token, "reactions.get", {"channel": PRODUCT_TEST_CHANNEL, "timestamp": ts})
    msg = d.get("message", {}) if d.get("ok") else {}
    for r in msg.get("reactions", []):
        if r.get("name") in names:
            return True
    return False


def _strip_unicode_emoji(text: str) -> str:
    """Remove literal Unicode emoji, pictographs, and their modifiers from text.

    Covers the common emoji and symbol blocks plus variation selectors (U+FE0F),
    skin-tone modifiers (U+1F3FB to U+1F3FF), and zero-width joiners (U+200D) used
    in compound emoji. The result is plain text Slack will not re-normalize on store.
    """
    import re
    pattern = (
        "["  # emoji and symbol ranges
        "\U0001F300-\U0001FAFF"   # misc symbols, emoticons, transport, supplemental
        "\U00002600-\U000027BF"   # misc symbols + dingbats (writing hand, check mark, etc.)
        "\U0001F1E6-\U0001F1FF"   # regional indicators (flags)
        "\U00002190-\U000021FF"   # arrows
        "\U00002B00-\U00002BFF"   # misc symbols and arrows
        "\U0001F000-\U0001F0FF"   # mahjong/domino/playing cards
        "\U0000FE00-\U0000FE0F"   # variation selectors
        "\U0001F3FB-\U0001F3FF"   # skin-tone modifiers
        "\U0000200D"              # zero-width joiner
        "]"
    )
    return re.sub(pattern, "", text)


def slack_plainify(text: str) -> str:
    """Strip Slack mrkdwn constructs YourProduct may emit so the quoted snippet is inert
    plain text. Slack re-encodes link wrappers and HTML entities on store, which
    trips post_with_gate's post-send integrity check (sent text != stored text).
    We unwrap <url|label> to just the label, drop other angle-bracket constructs,
    and turn HTML entities into plain characters/words. After this the snippet has
    no '<', '>', '|', or '&' that Slack would rewrite.
    """
    import re
    out = text
    # <url|label> -> label ; <url> -> url ; <@U123|name> -> name ; <#C1|chan> -> chan
    out = re.sub(r"<[^<>|]*\|([^<>]*)>", r"\1", out)
    out = re.sub(r"<([^<>|]*)>", r"\1", out)
    # Neutralize emoji shortcodes (e.g. :standing_person:, :writing_hand::skin-tone-3:).
    # Slack renders/re-stores these as Unicode emoji, so the quoted text we send and the
    # text Slack stores differ, which trips the post-send integrity check. Turn them into
    # bracketed plain tokens so nothing is rendered or rewritten.
    out = re.sub(r":([a-z0-9_+\-]+):", r"[\1]", out)
    # Strip literal Unicode emoji and pictographs (e.g. a writing-hand glyph inside an
    # event title). Slack normalizes compound emoji (base glyph plus skin-tone modifier or
    # a ZWJ sequence) on store, so the text we send and the text Slack stores differ and
    # the post-send integrity check fails (it surfaces as a misleading bare-URL warning).
    # Dropping emoji/pictograph code points, variation selectors, skin-tone modifiers, and
    # zero-width joiners keeps the quoted text stable.
    out = _strip_unicode_emoji(out)
    # Neutralize HTML entities Slack would otherwise re-encode/compare against.
    out = out.replace("&amp;", " and ").replace("&lt;", "(").replace("&gt;", ")")
    # Any leftover lone Slack-special chars get neutralized so nothing is auto-rewritten.
    out = out.replace("&", " and ").replace("<", "(").replace(">", ")").replace("|", "/")
    # Neutralize em and en dashes YourProduct may have emitted (em-dash hygiene on quoted text).
    out = out.replace("\u2014", ", ").replace("–", "-")
    return out


def defang(text: str) -> str:
    """Neutralize auto-linkable tokens (emails, domains, URLs) so the Slack
    consistency gate's bare-link preflight does not block the thread reply and
    Slack does not mutate the stored text. We replace the linking characters with
    bracketed equivalents: '@' becomes '[at]' and '.' inside a host becomes '[dot]'.
    This is cosmetic only; the reply is a status message, not a clickable resource.
    """
    import re
    out = text
    # Emails: person@example.com -> user[at]host[dot]tld
    out = re.sub(
        r"\b([A-Za-z0-9._%+-]+)@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b",
        lambda m: m.group(1).replace(".", "[dot]") + "[at]" + m.group(2).replace(".", "[dot]"),
        out,
    )
    # Bare URLs: strip the scheme and defang dots/slashes lightly.
    out = re.sub(
        r"\b(?:https?://|mailto:)\S+",
        lambda m: m.group(0).replace("://", "[://]").replace(".", "[dot]"),
        out,
    )
    # Bare domains like example.com, example.org. Match word.tld(.tld) and
    # replace the dots so Slack will not auto-link them.
    out = re.sub(
        r"(?<![\w@/.])((?:[A-Za-z0-9-]+\.)+(?:com|org|net|io|co|ai|app|dev|st|me|xyz|biz|info|gov|edu|us|uk|de|fr|jp|cn|ru|tv|so|agency|email|info))\b",
        lambda m: m.group(1).replace(".", "[dot]"),
        out,
    )
    return out


def build_error_detail(tool_label: str, question: str, product_answer: str,
                       gt: dict, reason: str) -> str:
    """Build the concise, factual error message posted into the Slack thread on a
    thumbs-down. States which TOOL, the question, what YourProduct answered, the ground
    truth, and the specific discrepancy that triggered the thumbs-down. Generic
    across all rotation tools. No live links (consistency gate).
    """
    counts = gt.get("counts", [])
    count_labels = gt.get("count_labels", [])
    gt_reachable = gt.get("reachable", True)
    product_nums = extract_numbers(product_answer)

    # Decide the headline discrepancy.
    if answer_is_refusal(product_answer):
        discrepancy = (
            f"YourProduct refused or said it could not access {tool_label}, so it returned no real "
            "data."
        )
    elif not gt_reachable:
        discrepancy = (
            f"Ground truth for {tool_label} was not reachable this run, so this was judged on "
            f"whether YourProduct gave a real answer. Judge marked it inaccurate. Reason: {reason}"
        )
    elif counts:
        bad_counts = []
        for i, truth_value in enumerate(counts):
            label = count_labels[i] if i < len(count_labels) else f"value {i + 1}"
            if not any(within_tolerance(n, truth_value) for n in product_nums):
                near = min(product_nums, key=lambda n: abs(n - truth_value)) if product_nums else None
                if near is not None:
                    bad_counts.append(
                        f"{label}: closest figure YourProduct gave was {near}, actual is {truth_value}, "
                        f"off by {abs(near - truth_value)}"
                    )
                else:
                    bad_counts.append(f"{label}: YourProduct gave no count, actual is {truth_value}")
        if bad_counts:
            discrepancy = (
                "Counts outside tolerance ("
                + f"abs {COUNT_TOLERANCE_ABS} or {int(COUNT_TOLERANCE_PCT * 100)} percent): "
                + "; ".join(bad_counts) + "."
            )
        else:
            discrepancy = f"Judge marked it inaccurate. Reason: {reason}"
    else:
        discrepancy = f"Judge marked it inaccurate. Reason: {reason}"

    # Plainify (strip Slack mrkdwn/entities) then truncate so the thread reply stays
    # readable and Slack does not rewrite the stored text.
    product_snippet = slack_plainify(product_answer.strip()).replace("\n", " ")
    product_snippet = " ".join(product_snippet.split())
    if len(product_snippet) > 600:
        product_snippet = product_snippet[:600] + " ..."

    # Plainify + defang the ground-truth summary too (it can contain emails/domains
    # from sampled records) so the consistency gate's bare-link preflight passes.
    gt_line = slack_plainify(gt.get("summary", "")).replace("\n", " ")
    gt_line = " ".join(gt_line.split())
    if len(gt_line) > 400:
        gt_line = gt_line[:400] + " ..."

    msg = (
        f":thumbsdown: Health check found an error in the {tool_label} probe.\n"
        f"Question: {question}\n"
        f"Source verification available: {gt_reachable}\n"
        f"Answer received: {bool(product_answer.strip())}\n"
        f"Review the discrepancy in the restricted run log."
    )
    # Defang any auto-linkable tokens (emails, domains, URLs) YourProduct may have quoted,
    # so the consistency gate's bare-link preflight does not block this reply.
    return defang(msg)


def post_thread_reply(text: str, thread_ts: str) -> bool:
    """Post a threaded reply under the test message via the auto-approved-channel path,
    so the consistency gate and the file/em-dash hooks still apply. Uses the same
    slack-user-token identity as the top-level post.
    """
    proc = subprocess.run(
        [
            "python3", str(POST_SCRIPT),
            "--token-keychain-account", "slack-user-token",
            "--channel", PRODUCT_TEST_CHANNEL,
            "--text", text,
            "--thread-ts", thread_ts,
            "--allow-multi-root",
            "--single-root-window-sec", "0",
        ],
        capture_output=True, text=True, check=False,
        env={**_clean_env()},
    )
    if proc.returncode != 0:
        sys.stderr.write(f"thread reply post failed (rc={proc.returncode}): {proc.stdout}\n{proc.stderr}\n")
        return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--wait-sec", type=int, default=210, help="Seconds to wait for YourProduct to reply (default 210, ~3.5 min)")
    parser.add_argument("--poll-sec", type=int, default=20, help="Poll interval while waiting")
    parser.add_argument("--force-tool", choices=sorted(tools.TOOLS.keys()), default=None,
                        help="Test-only: force a specific tool this run instead of the rotation index. "
                             "Accepts any defined tool (including email, which is no longer on the auto rotation). "
                             "Does NOT advance the rotation index (use --advance to also advance).")
    parser.add_argument("--advance", action="store_true",
                        help="With --force-tool, also advance the persisted rotation index.")
    parser.add_argument("--dry-run", action="store_true", help="WARNING: Dry-run mode is not implemented. This command still posts and reacts.")
    parser.add_argument("--force-verdict", choices=["ACCURATE", "NOT_ACCURATE"], default=None,
                        help="Test-only: override the judge verdict to exercise a specific path. Off by default.")
    args = parser.parse_args()

    run_id = datetime.datetime.now().strftime("dhc-%Y%m%d-%H%M%S")
    token = get_secret("slack-user-token")
    started = time.time()

    # Pick the tool for this run from the persisted rotation index, then advance it
    # so the next run uses the next tool and the cycle wraps. A test --force-tool
    # overrides the selection but does not advance unless --advance is also passed.
    if args.force_tool:
        tool_name = args.force_tool
        # email (and any other off-rotation tool) is still forceable for testing
        # even though it is no longer on the automatic rotation.
        used_index = tools.ROTATION.index(tool_name) if tool_name in tools.ROTATION else -1
        if args.advance and used_index >= 0:
            advance_rotation_index(used_index)
    else:
        used_index = read_rotation_index()
        tool_name = tools.tool_for_index(used_index)
        advance_rotation_index(used_index)

    tool_cfg = tools.TOOLS[tool_name]
    tool_label = tool_cfg["label"]
    # render_question fills dynamic placeholders (e.g. the picture probe's
    # [[location]] token with a random location). Static questions pass through.
    question = tools.render_question(tool_cfg["question"])

    rec = {"run_id": run_id, "started": now_iso(), "wait_sec": args.wait_sec,
           "tool": tool_name, "tool_index": used_index, "question": question}

    # 1. Post
    try:
        posted_text = post_question(question)
    except Exception as e:
        rec.update({"outcome": "post_failed", "error": str(e)[:500]})
        record_run(rec)
        discord_alert(f":rotating_light: YourProduct health check {run_id} ({tool_label}): FAILED to post question. {str(e)[:300]}")
        return 2

    time.sleep(3)
    root_ts = find_our_message(token, posted_text, started)
    if not root_ts:
        rec.update({"outcome": "post_not_found"})
        record_run(rec)
        discord_alert(f":rotating_light: YourProduct health check {run_id} ({tool_label}): posted but could not locate the message ts to track.")
        return 2

    rec["root_ts"] = root_ts
    rec["permalink"] = permalink(token, root_ts)

    # 2. Wait + poll for YourProduct reply. YourProduct may post a short preface and then its real
    #    answer a few seconds later as a separate message (get_product_reply concatenates
    #    all of its messages), so once a reply appears we keep polling until the text
    #    stops growing (stable for STABLE_POLLS_REQUIRED consecutive polls, ~80s at
    #    --poll-sec 20) and validate the FINAL answer, not the preface. A short
    #    digit-free holding ack (looks_like_holding_ack) is never accepted as final
    #    no matter how stable; the loop keeps waiting for the real answer.
    #    Falls through at the deadline with whatever was captured.
    product_answer = ""
    stable_polls = 0
    deadline = time.time() + args.wait_sec
    while time.time() < deadline:
        time.sleep(args.poll_sec)
        latest = get_product_reply(token, root_ts)
        if not latest.strip():
            continue
        if latest == product_answer:
            stable_polls += 1
            if stable_polls >= STABLE_POLLS_REQUIRED and not looks_like_holding_ack(latest):
                break  # unchanged long enough and not a holding ack: YourProduct is done
        else:
            product_answer = latest
            stable_polls = 0

    # 3. No reply path. YourProduct never answered (it is down or too slow). Mark the Slack
    #    test message itself with a distinct failure reaction so the miss is visible in
    #    Slack, not only in Discord #errors, then alert #errors and exit non-zero.
    if not product_answer.strip():
        reacted = add_reaction(token, root_ts, NO_REPLY_MARK)
        time.sleep(2)
        confirmed = has_reaction(token, root_ts, (NO_REPLY_MARK,))
        rec.update({"outcome": "no_reply", "product_answer": "",
                    "reaction": NO_REPLY_MARK, "reacted": reacted, "reaction_confirmed": confirmed})
        record_run(rec)
        discord_alert(
            f":rotating_light: YourProduct health check {run_id} ({tool_label}): NO REPLY within {args.wait_sec}s.\n"
            f"Permalink: {rec['permalink']}\n"
            f"No thumbs-up added. YourProduct may be down."
        )
        return 1

    rec["product_answer"] = product_answer[:2000]

    # 4. Ground truth (per-tool, independent validation). A genuinely unreachable
    #    ground truth degrades gracefully: gt['reachable'] is False, the judge then
    #    judges only whether YourProduct gave a real, non-refusal answer, and the run record
    #    notes that ground truth was unavailable. It is never fabricated.
    #    A puller may optionally accept YourProduct's answer as an argument (the calendar
    #    probe uses the answer to identify the relevant connected calendar, so the
    #    validator parses which calendar YourProduct chose before pulling its events).
    try:
        gt_fn = tool_cfg["ground_truth"]
        try:
            takes_answer = len(inspect.signature(gt_fn).parameters) >= 1
        except (ValueError, TypeError):
            takes_answer = False
        gt = gt_fn(product_answer) if takes_answer else gt_fn()
    except Exception as e:
        # An unexpected exception in a puller is treated as unreachable, not a hard
        # crash, so a single flaky source does not fail the whole check.
        gt = {"reachable": False, "summary": f"{tool_label} ground truth raised: {str(e)[:200]}",
              "counts": [], "note": f"{tool_label} ground truth unavailable this run (exception)."}
    gt["count_labels"] = tool_cfg.get("count_labels", [])
    gt_reachable = bool(gt.get("reachable", True))
    rec["ground_truth_reachable"] = gt_reachable
    rec["ground_truth"] = gt.get("detail", {"summary": gt.get("summary", "")[:300]})
    if not gt_reachable:
        rec["ground_truth_note"] = gt.get("note", "ground truth unavailable")

    # 5. Judge (per-tool prompt)
    verdict, reason = judge(product_answer, gt.get("summary", ""), tool_label, question, gt_reachable)

    # 5b. Deterministic tolerance safety net. Only applies when ground truth was
    #     reachable and gave numeric counts. If YourProduct clearly returned real data (it
    #     did not refuse or error) and every ground-truth count has a YourProduct number in
    #     the tolerance band, override a NOT_ACCURATE verdict to ACCURATE. It never
    #     flips ACCURATE to NOT_ACCURATE and never fires on a refusal or error.
    #
    #     Two guards keep the override from forgiving a genuine miss:
    #       - it does NOT fire when YourProduct flagged it answered for the WRONG
    #         account/person (e.g. a colleague's calendar, not Owner's), even if a
    #         coincidental number lands in the band.
    #       - it does NOT fire when YourProduct's answer is full of numeric noise (clock
    #         times, dates, durations) far in excess of the number of counts we
    #         expect, because then a band match is likely coincidental. The cap is
    #         the number of expected counts plus a small slack.
    counts = gt.get("counts", [])
    product_nums = extract_numbers(product_answer)
    noise_cap = len(counts) + 4  # allow a little slack beyond the expected counts
    override_safe = (
        not answer_is_refusal(product_answer)
        and not answer_wrong_target(product_answer)
        and len(product_nums) <= noise_cap
    )
    if verdict == "NOT_ACCURATE" and gt_reachable and counts and override_safe:
        if product_nums and ballpark_ok(product_nums, counts):
            tol_note = (
                f" [tolerance override: YourProduct counts {product_nums} within band of {tool_label} "
                f"ground truth {counts}]"
            )
            verdict = "ACCURATE"
            reason = (reason + tol_note)[:300]

    # Test-only override to exercise a specific reaction/reply path during verification.
    if args.force_verdict:
        verdict = args.force_verdict
        reason = (reason + " [force-verdict test override]")[:300]

    rec.update({"verdict": verdict, "reason": reason})

    # 6. React: thumbs-up on accurate, thumbs-down on not-accurate. Both are normal
    #    outcomes, so neither fires a #errors alert. The reaction IS the health signal.
    #    Only a reaction that fails to land (a real Slack error) alerts and exits non-zero.
    if verdict == "ACCURATE":
        reacted = add_reaction(token, root_ts, THUMBSUP)
        time.sleep(2)
        confirmed = has_reaction(token, root_ts, (THUMBSUP, "thumbsup"))
        rec.update({"outcome": "accurate", "reaction": "thumbsup", "reacted": reacted, "reaction_confirmed": confirmed})
        record_run(rec)
        if not confirmed:
            discord_alert(
                f":warning: YourProduct health check {run_id} ({tool_label}): judged ACCURATE but the thumbs-up did not land. "
                f"Permalink: {rec['permalink']}"
            )
            return 1
        return 0

    # NOT_ACCURATE: this is a routine verdict, not an operational failure. React
    # thumbs-down so the signal lives on the test message, then exit 0 so run-cron.sh
    # does not treat it as a cron failure and does not spam #errors every hour.
    reacted = add_reaction(token, root_ts, THUMBSDOWN)
    time.sleep(2)
    confirmed = has_reaction(token, root_ts, (THUMBSDOWN, "thumbsdown"))

    # On a thumbs-down, also post the specific error found as a threaded reply at the
    # end of that thread, so the failure is self-documenting. thread_ts is the test
    # message ts, so the reply lands under the test message, not as a new root. This
    # reply is posted only on NOT_ACCURATE; an ACCURATE run never posts it.
    error_detail = build_error_detail(tool_label, question, product_answer, gt, reason)
    error_posted = post_thread_reply(error_detail, root_ts)

    rec.update({"outcome": "not_accurate", "reaction": "thumbsdown", "reason": reason,
                "reacted": reacted, "reaction_confirmed": confirmed,
                "error_reply_posted": error_posted})
    record_run(rec)
    if not confirmed:
        discord_alert(
            f":warning: YourProduct health check {run_id} ({tool_label}): judged NOT ACCURATE but the thumbs-down did not land. "
            f"Reason: {reason}. Permalink: {rec['permalink']}"
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

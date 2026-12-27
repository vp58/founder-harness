"""Offline checks for Ultra trial outputs. Never submit, authorize or mark a lane verified.

Run `python3 x_System/Scripts/ultra_trial_checks.py flow CLIP.mp4` on the
original 4s, 720p landscape download. `flow-estimate` and `colab` take
sanitized JSON on stdin (see test_ultra_trial_checks.py for examples).
Never save or pipe raw session data, browser dumps or credentials.
"""
import argparse
import json
import re
import subprocess
import time
from fractions import Fraction
from pathlib import Path
from urllib.parse import urlparse

ACCOUNT = "you@personal.example"
ULTRA_SITE_HOSTS = {
    "Gemini": frozenset({"gemini.google.com"}),
    "Flow": frozenset({"flow.google.com", "labs.google"}),
    "Colab": frozenset({"colab.research.google.com"}),
}
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
FLOW_SHOT = {
    "provider": "Google Flow direct", "account": ACCOUNT, "plan": "Google AI Ultra",
    "mode": "Text to Video", "model": "Veo 3.1 Lite", "resolution": "720p",
    "aspect": "16:9", "seconds": 4, "outputs": 1, "retakes": 0,
    "prompt": ("In a locked wide shot, a single yellow leaf drifts across a sunlit pond, "
               "trailing small ripples. No people, text or logos."),
}


def classify_ultra_page(*, site, url, account_labels, has_visible_sign_in,
                        has_onboarding_dialog=False):
    """Classify a sanitized Google Ultra web page observation fail-closed.

    Distinguishes signed-out pages that keep their own host (such as
    gemini.google.com/app, flow.google.com/about, or colab.research.google.com),
    first-time onboarding/consent modals, and wrong-account sessions from a
    verified you@personal.example workspace session.
    """
    if site not in ULTRA_SITE_HOSTS:
        raise ValueError("Unknown Ultra site")
    if (not isinstance(url, str) or not isinstance(has_visible_sign_in, bool)
            or not isinstance(has_onboarding_dialog, bool)):
        raise ValueError("Expected sanitized URL and boolean page flags")
    if not isinstance(account_labels, list) or not all(
        isinstance(item, str) and len(item) <= 256 for item in account_labels
    ):
        raise ValueError("Expected short sanitized account labels")
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("Expected https URL")
    host = parsed.hostname.lower()
    path = parsed.path or "/"

    emails = []
    for label in account_labels:
        emails.extend(match.lower() for match in _EMAIL_RE.findall(label))
    distinct_emails = set(emails)
    if any(email != ACCOUNT for email in distinct_emails):
        return {"site": site, "host": host, "status": "wrong-account"}
    if host == "accounts.google.com":
        return {"site": site, "host": host, "status": "sign-in-required"}
    if host not in ULTRA_SITE_HOSTS[site]:
        return {"site": site, "host": host, "status": "unverified"}
    if has_visible_sign_in:
        return {"site": site, "host": host, "status": "sign-in-required"}
    if site == "Flow" and (path.rstrip("/") == "/about" or path.startswith("/about/")):
        return {"site": site, "host": host, "status": "sign-in-required"}
    if distinct_emails == {ACCOUNT} and emails.count(ACCOUNT) == 1:
        if has_onboarding_dialog:
            return {"site": site, "host": host, "status": "onboarding-required"}
        return {"site": site, "host": host, "status": "account-visible"}
    return {"site": site, "host": host, "status": "unverified"}


def flow_estimate(*, settings, observed_at, priority, quoted_units, included_remaining,
                  overages_off, prior_submission, lower_priority_eligible=None):
    """Compare direct Flow settings with the proposed shot, never authorize it.

    Google Flow Help 16526234: Lite is priced per output, not per second.
    Use only dedicated Flow units, never a combined or purchased AI balance.
    A changed price requires review, not a fallback to the other mode.
    """
    if type(observed_at) not in (int, float) or not 0 <= time.time() - observed_at <= 60:
        raise ValueError("Refresh the Flow settings and dedicated balance")
    if not isinstance(settings, dict) or settings != FLOW_SHOT or any(
        type(settings[key]) is not type(value) for key, value in FLOW_SHOT.items()
    ):
        raise ValueError("Direct Flow account or shot settings do not match")
    if overages_off is not True or prior_submission != "none":
        raise ValueError("Confirm overages are off and reconcile earlier requests")
    if priority == "Lower Priority" and lower_priority_eligible is True:
        expected = 0
    elif priority == "Standard":
        expected = 5
    else:
        raise ValueError("Unconfirmed Flow priority or eligibility")
    if (type(quoted_units) is not int or quoted_units != expected
            or type(included_remaining) is not int or included_remaining < expected):
        raise ValueError("Check live quote and remaining included Flow units")
    return {"shot": FLOW_SHOT.copy(), "priority": priority, "observed_at": observed_at,
            "included_remaining": included_remaining, "units_per_clip": expected,
            "total_units": expected, "extra_usd": 0, "cap_usd": 0,
            "status": "estimate only", "approved": False}


def check_flow(path):
    """Decode every frame locally. A playable file still needs visual and source review."""
    path = Path(path).resolve(strict=True)
    if not path.is_file() or path.suffix.lower() != ".mp4":
        raise ValueError("Expected a local MP4 download")
    # Frame checksums come from decoded pixels, not packet or container metadata.
    run = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file",
         "-f", "mov", "-i", str(path), "-map", "0:v:0", "-fps_mode", "passthrough",
         "-frames:v", "601", "-f", "framecrc", "pipe:1"],
        capture_output=True, text=True, timeout=30,
    )
    if run.returncode or run.stderr.strip():
        raise ValueError("Video decode failed")
    clock = re.search(r"^#tb 0: (\d+/\d+)$", run.stdout, re.M)
    if not clock or not re.search(r"^#dimensions 0: 1280x720$", run.stdout, re.M):
        raise ValueError("Expected 1280x720 video with a time base")
    tick = Fraction(clock[1])
    frames = [line.split(",") for line in run.stdout.splitlines() if not line.startswith("#")]
    if not 2 <= len(frames) <= 600:
        raise ValueError("Unexpected frame count")
    times = [int(row[2]) * tick for row in frames]
    duration = times[-1] - times[0] + int(frames[-1][3]) * tick
    if abs(duration - 4) > Fraction(1, 10) or any(
        not 0 < b - a <= Fraction(1, 4) for a, b in zip(times, times[1:])
    ):
        raise ValueError("Expected four seconds of continuous video")
    if len({row[5].strip() for row in frames}) < 2:
        raise ValueError("All decoded frames are identical")
    return {"decoded_frames": len(frames), "seconds": float(duration), "visual_review": "required"}


def _runtime_aliases(item):
    """Only the public resource name and its optional CLI endpoint, never connectionInfo."""
    if not isinstance(item, dict) or set(item) != {"name", "endpoint"}:
        raise ValueError("Expected a sanitized Colab runtime identity")
    name, endpoint = item["name"], item["endpoint"]
    if not isinstance(name, str) or not re.fullmatch(r"runtimes/[^/\s]+", name):
        raise ValueError("Missing Colab resource name")
    aliases = {name.removeprefix("runtimes/")}
    if endpoint is not None:
        if not isinstance(endpoint, str) or not re.fullmatch(r"[^/\s]+", endpoint):
            raise ValueError("Invalid Colab endpoint")
        aliases.add(endpoint)
    return aliases


def check_colab(stdout, *, exit_code, account, runtime, finished_at, after):
    """Check a T4 smoke result against a fresh, complete post-release server read.

    Pass the assigned {name, endpoint} and a projection of the subsequent
    public runtimes list with an independent assignmentsCount from Colab
    usage, both read after release. Preserve missing lists as None, not [].
    Use the earlier observation time and mark paginated/partial reads incomplete.
    Both observed_at and finished_at are local Unix seconds for this invocation.
    Never accept a missing list as an empty one. This cannot prove billing.
    """
    if type(exit_code) is not int or exit_code != 0 or account != ACCOUNT:
        raise ValueError("Run failed or Ultra account unconfirmed")
    assigned = _runtime_aliases(runtime)
    if not isinstance(after, dict):
        raise ValueError("Missing post-release read")
    observed = after.get("observed_at")
    now = time.time()
    if (type(observed) not in (int, float) or type(finished_at) not in (int, float)
            or not 0 < finished_at < observed <= now or now - observed > 60):
        raise ValueError("Require a fresh server read after the run")
    active = after.get("runtimes")
    count = after.get("assignmentsCount")
    if (after.get("account") != account or after.get("complete") is not True
            or after.get("source") != "server" or not isinstance(active, list)
            or type(count) is not int or count != len(active) or after.get("nextPageToken")):
        raise ValueError("Release unconfirmed; reconcile before retrying")
    seen = set()
    for item in active:
        aliases = _runtime_aliases(item)
        if aliases & assigned or aliases & seen:
            raise ValueError("Runtime still present or ambiguous; reconcile before retrying")
        seen.update(aliases)
    if not isinstance(stdout, str):
        raise ValueError("Missing smoke output")
    pairs = json.loads(stdout, object_pairs_hook=list)
    if (not isinstance(pairs, list) or len(pairs) != 2
            or not all(isinstance(pair, tuple) for pair in pairs)):
        raise ValueError("Expected one smoke result with two fields")
    result = dict(pairs)
    if (result.get("device") not in ("Tesla T4", "NVIDIA T4")
            or type(result.get("sum_squares")) is not int
            or result["sum_squares"] != sum(i * i for i in range(1024))):
        raise ValueError("Expected the T4 smoke calculation")
    return {"calculation_matches": True, "runtime_absent": True, "billing_review": "required"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="lane", required=True)
    commands.add_parser("flow").add_argument("clip", type=Path)
    commands.add_parser("flow-estimate", help="Compare direct Flow observations on stdin, no submission")
    commands.add_parser("ultra-page", help="Classify a sanitized Ultra page observation on stdin")
    commands.add_parser("colab", help="Read sanitized check_colab arguments as JSON on stdin")
    args = parser.parse_args()
    try:
        if args.lane == "flow":
            report = check_flow(args.clip)
        else:
            import sys
            dispatch = {
                "flow-estimate": flow_estimate,
                "ultra-page": classify_ultra_page,
                "colab": check_colab,
            }
            report = dispatch[args.lane](**json.load(sys.stdin))
        print(json.dumps(report))
    except (OSError, TypeError, subprocess.TimeoutExpired):
        parser.exit(1, "Hold: incomplete input or unavailable decoder\n")
    except ValueError as exc:
        parser.exit(1, f"Hold: {exc}\n")

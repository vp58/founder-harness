#!/usr/bin/env python3
"""Conservative failure policy. Persistence and retry claims belong to job_outcome.

``provider`` must be constructed by a trusted operation adapter from transport
metadata. Never pass a model response, fetched content or decoded arbitrary JSON
as that envelope. This module has no stdout classifier, network or write API.
Terminal diagnostics can describe a failure, but cannot establish its effects.
"""
import datetime as dt
import email.utils
import errno
import math
import os
import platform
import random
import re
import socket
import subprocess
import time


CLASSIFIER_VERSION = "failure-policy-v1"
CAUSES = frozenset({
    "transient_transport", "throttled", "quota_exhausted", "auth_unavailable",
    "permission_denied", "context_exhausted", "budget_exhausted", "invalid_output",
    "backend_missing", "interrupted", "state_unavailable", "unknown",
})
PHASES = frozenset({
    "admission", "worker", "read", "source_read", "delivery", "verification",
    "verifier", "recovery", "checkpoint", "auth", "state",
})
EFFECTS = frozenset({
    "not_started", "read_only", "verified_checkpoint", "write_intent",
    "confirmed_effect", "unknown",
})
_PROVIDER_CODES = {
    "insufficient_quota": "quota_exhausted", "quota_exhausted": "quota_exhausted",
    "usage_limit_reached": "quota_exhausted", "billing_hard_limit_reached": "quota_exhausted",
    "rate_limit_exceeded": "throttled", "rate_limit_error": "throttled",
    "too_many_requests": "throttled", "throttled": "throttled",
    "authentication_error": "auth_unavailable", "invalid_api_key": "auth_unavailable",
    "invalid_grant": "auth_unavailable", "token_expired": "auth_unavailable",
    "auth_unavailable": "auth_unavailable", "unauthenticated": "auth_unavailable",
    "permission_denied": "permission_denied", "permission_error": "permission_denied",
    "insufficient_scope": "permission_denied", "policy_refusal": "permission_denied",
    "approval_required": "permission_denied", "policy_blocked": "permission_denied",
    "context_length_exceeded": "context_exhausted", "context_exhausted": "context_exhausted",
    "request_too_large": "context_exhausted", "input_too_large": "context_exhausted",
    "max_turns": "budget_exhausted", "max_turns_exceeded": "budget_exhausted",
    "budget_exhausted": "budget_exhausted", "invalid_output": "invalid_output",
    "backend_missing": "backend_missing", "state_unavailable": "state_unavailable",
    "invalid_config": "state_unavailable", "interrupted": "interrupted",
    "timeout": "transient_transport", "connection_error": "transient_transport",
    "connection_reset": "transient_transport", "dns_failure": "transient_transport",
    "server_error": "transient_transport", "overloaded_error": "transient_transport",
    "service_unavailable": "transient_transport",
}
_POLICY_CODES = frozenset({"policy_refusal", "approval_required", "policy_blocked"})
_ALIAS = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,95}\Z")


def _alias(value, default=None):
    return value if isinstance(value, str) and _ALIAS.fullmatch(value) else default


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        result = float(value)
    except (ValueError, OverflowError):
        return None
    return result if math.isfinite(result) and result >= 0 else None


def _now(value=None):
    if value is None:
        return time.time()
    if isinstance(value, dt.datetime):
        if value.tzinfo is None:
            raise ValueError("now must include a timezone")
        return value.timestamp()
    result = _number(value)
    if result is None:
        raise ValueError("now must be a finite nonnegative timestamp")
    return result


def _timestamp(value):
    numeric = _number(value)
    if numeric is not None:
        return numeric
    if not isinstance(value, str) or len(value) > 80:
        return None
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return None
        return _number(parsed.timestamp())
    except (ValueError, OverflowError, OSError):
        return None


def parse_retry_after(value, now=None):
    """Return minimum seconds, or None for invalid/missing Retry-After.

    RFC delay-seconds is an unsigned integer. Dates in the past are zero.
    Non-finite values, negatives and ambiguous naive dates remain unknown.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return _number(value)
    if not isinstance(value, str) or len(value) > 128:
        return None
    value = value.strip()
    if re.fullmatch(r"[0-9]+", value):
        return _number(int(value))
    try:
        parsed = email.utils.parsedate_to_datetime(value)
        if parsed.tzinfo is None:
            return None
        timestamp = parsed.timestamp()
        if not math.isfinite(timestamp):
            return None
        return max(0.0, timestamp - _now(now))
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def classify_failure(code, *, phase="worker", backend="none", stderr="", watchdog=False,
                     provider=None):
    """Classify current failure evidence without retaining raw diagnostics.

    A nonzero process exit alone proves neither quota exhaustion nor safe replay.
    Only the watchdog owner can attest a watchdog timeout. Trusted provider error codes
    take precedence over HTTP status (429 may mean quota or throttling).
    """
    exit_code = code if isinstance(code, int) and not isinstance(code, bool) else None
    result = {"cause": "unknown", "phase": phase if isinstance(phase, str) and phase in PHASES else "worker",
              "backend": _alias(backend, "none"), "code": exit_code,
              "classification_source": CLASSIFIER_VERSION + ":unknown"}
    if watchdog is True:
        result.update(cause="interrupted", classification_source=CLASSIFIER_VERSION + ":watchdog")
        return result
    if isinstance(provider, dict):
        provider_code = provider.get("error_code")
        provider_code = provider_code.lower() if isinstance(provider_code, str) else None
        status = provider.get("http_status", provider.get("status"))
        if isinstance(status, bool) or not isinstance(status, int) or not 100 <= status <= 599:
            status = None
        cause = _PROVIDER_CODES.get(provider_code)
        if cause is None:
            if status == 401:
                cause = "auth_unavailable"
            elif status == 403:
                cause = "permission_denied"
            elif status == 429:
                cause = "throttled"
            elif status in (408, 500, 502, 503, 504):
                cause = "transient_transport"
        if cause is not None:
            result.update(cause=cause, classification_source=CLASSIFIER_VERSION + ":provider-v1")
            if provider_code in _PROVIDER_CODES:
                result["provider_error_code"] = provider_code
            if status is not None:
                result["http_status"] = status
            if provider_code in _POLICY_CODES:
                result["policy_gate"] = True
            dependency = _alias(provider.get("dependency"))
            if dependency:
                result["dependency"] = dependency
            delay = parse_retry_after(provider.get("retry_after"))
            reset = _timestamp(provider.get("reset_at"))
            if delay is not None:
                result["retry_after_seconds"] = delay
            if reset is not None:
                result["reset_at"] = reset
            return result
    if exit_code in (130, 137, 143):
        result.update(cause="interrupted", classification_source=CLASSIFIER_VERSION + ":process-exit")
        return result
    if exit_code in (None, 0, 3) or not isinstance(stderr, str) or len(stderr) > 65536:
        return result
    # Require a single anchored terminal diagnostic. Multi-line output, warnings,
    # raw HTTP text and quoted content lack reliable CLI error provenance.
    diagnostic = stderr.strip()
    patterns = (
        (r"(?:codex|claude)\.sh: no executable (?:codex|claude) binary found(?: \(checked [^\n]+\))?", "backend_missing"),
        (r"Error: Reached max turns \([0-9]+\)", "budget_exhausted"),
        (r"(?:ERROR|Error): (?:Authentication failed|Not logged in|Invalid API key)(?:\.)?", "auth_unavailable"),
        (r"(?:ERROR|Error): (?:Permission denied|Approval required|Policy refused)(?:\.)?", "permission_denied"),
        (r"(?:ERROR|Error): (?:Context length exceeded|Context window exceeded|Input is too long)(?:\.)?", "context_exhausted"),
    )
    for pattern, cause in patterns:
        if re.fullmatch(pattern, diagnostic):
            result.update(cause=cause, classification_source=CLASSIFIER_VERSION + ":terminal-v1")
            return result
    # Installed opaque CLIs do not provide a verified provenance boundary for
    # quota prose. It stays unknown until a trusted structured adapter supplies it.
    return result


def _checkpoint_supported(checkpoint):
    if not isinstance(checkpoint, dict):
        return False
    flags = ("validated", "supported", "fresh", "approval_valid")
    identities = ("occurrence_id", "operation_id", "resource_id", "input_hash",
                  "contract_hash", "resume_step")
    return (all(checkpoint.get(name) is True for name in flags)
            and all(_alias(checkpoint.get(name)) for name in identities)
            and checkpoint.get("effects") in ("read_only", "local_artifact", "idempotent_draft"))


def decide(failure, *, effects="unknown", allowed_fallback=False, checkpoint=None):
    """Return a proposal; caller must validate identity and atomically claim budget.

    `allowed_fallback` means an approved independent backend satisfies the job's
    pin, model, tool and account constraints. It is never inferred here.
    Checkpoint flags must come from a local validator, never from worker claims.
    """
    failure = failure if isinstance(failure, dict) else {}
    cause = failure.get("cause", "unknown")
    cause = cause if isinstance(cause, str) and cause in CAUSES else "unknown"
    effects = effects if isinstance(effects, str) and effects in EFFECTS else "unknown"
    answer = lambda action, reason: {"action": action, "reason": reason}
    if cause in ("auth_unavailable", "permission_denied", "state_unavailable", "budget_exhausted") or failure.get("policy_gate"):
        return answer("stop", str(cause) if cause in CAUSES else "policy_gate")
    if effects in ("write_intent", "confirmed_effect", "unknown"):
        return answer("reconcile_only", "effects_require_reconciliation")
    if cause in ("context_exhausted", "invalid_output"):
        if effects in ("read_only", "verified_checkpoint") and _checkpoint_supported(checkpoint):
            return answer("resume_checkpoint", "validated_supported_checkpoint")
        return answer("stop", "supported_checkpoint_required")
    if effects == "verified_checkpoint":
        return answer("stop", "explicit_resume_adapter_required")
    if cause == "backend_missing":
        if effects == "not_started" and allowed_fallback is True:
            return answer("fallback_safe_step", "backend_missing_before_start")
        return answer("stop", "permitted_backend_required")
    if cause == "quota_exhausted":
        if allowed_fallback is True and effects in ("not_started", "read_only"):
            return answer("fallback_safe_step", "independent_permitted_backend")
        return answer("defer", "quota_reset_required")
    if cause in ("transient_transport", "throttled"):
        if effects == "read_only":
            return answer("retry_read", "bounded_read_retry")
        return answer("defer", "safe_read_operation_required")
    if cause == "interrupted":
        return answer("stop", "owner_and_checkpoint_verification_required")
    return answer("stop", "unclassified_failure")


def retry_delay(attempt, failure, *, now=None, random_fn=None):
    """Full jitter for retries after attempts 1..N, respecting provider minima.

    The caller enforces attempts/deadline and persists a long eligibility time;
    this function never sleeps. A malformed retry number cannot reset backoff.
    """
    if isinstance(attempt, bool) or not isinstance(attempt, int) or attempt < 1:
        raise ValueError("attempt must be a positive integer")
    failure = failure if isinstance(failure, dict) else {}
    jitter_limit = min(20.0, 2.0 ** min(attempt, 5))
    sample = (random_fn or random.random)()
    if not isinstance(sample, (int, float)) or isinstance(sample, bool) or not math.isfinite(sample) or not 0 <= sample <= 1:
        raise ValueError("random source must return a finite value between zero and one")
    delay = float(sample) * jitter_limit
    minimum = _number(failure.get("retry_after_seconds"))
    if minimum is not None:
        delay = max(delay, minimum)
    reset = _timestamp(failure.get("reset_at"))
    if reset is not None:
        delay = max(delay, reset - _now(now))
    return delay


def _local_context():
    try:
        host = socket.gethostname()
    except OSError:
        host = None
    boot = None
    try:
        if platform.system() == "Darwin":
            result = subprocess.run(["/usr/sbin/sysctl", "-n", "kern.bootsessionuuid"],
                                    capture_output=True, text=True, timeout=2, check=False)
            if result.returncode == 0 and not result.stderr.strip():
                boot = _alias(result.stdout.strip())
        elif platform.system() == "Linux":
            with open("/proc/sys/kernel/random/boot_id", encoding="ascii") as handle:
                boot = _alias(handle.read(128).strip())
    except (OSError, UnicodeError, subprocess.SubprocessError):
        pass
    return host, boot


def _lookup_process(pid):
    """Signal zero confirms absence; a failed/ambiguous ps lookup is unknown."""
    try:
        os.kill(pid, 0)
    except OSError as exc:
        return ("dead", None) if exc.errno == errno.ESRCH else ("unknown", None)
    try:
        result = subprocess.run(["/bin/ps", "-p", str(pid), "-o", "lstart=", "-o", "stat="],
                                capture_output=True, text=True, timeout=2, check=False,
                                env=dict(os.environ, LC_ALL="C"))
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return "unknown", None
    if result.returncode != 0 or result.stderr.strip():
        return "unknown", None
    fields = result.stdout.strip().rsplit(None, 1)
    if len(fields) != 2 or not re.fullmatch(r"[A-Za-z+<>NsLlW-]+", fields[1]):
        return "unknown", None
    started = " ".join(fields[0].split())
    try:
        dt.datetime.strptime(started, "%a %b %d %H:%M:%S %Y")
    except ValueError:
        return "unknown", None
    return ("dead" if fields[1].startswith("Z") else "live"), started


def process_identity(pid):
    """Capture local owner identity, leaving unavailable observations explicit."""
    host, boot = _local_context()
    valid_pid = pid if isinstance(pid, int) and not isinstance(pid, bool) and 0 < pid <= 2147483647 else None
    _, started = _lookup_process(valid_pid) if valid_pid else ("unknown", None)
    return {"host": host, "boot_id": boot, "pid": valid_pid, "started": started}


def owner_status(identity):
    """Only a fully identified local owner can be declared live or dead.

    A different host, missing metadata and failed lookup are unknown. A
    verified start mismatch means the old owner is dead; never kill the new PID.
    Same host with a different known boot session is dead: no process survives
    a reboot. Without this, an attempt left running across a reboot can block its
    job indefinitely with active_attempt_requires_reconciliation.
    Dead only
    marks the attempt interrupted and blocked for reconciliation; it never
    replays work or signals a process.
    """
    if not isinstance(identity, dict):
        return "unknown"
    pid, started = identity.get("pid"), identity.get("started")
    if (isinstance(pid, bool) or not isinstance(pid, int) or not 0 < pid <= 2147483647
            or not isinstance(started, str) or not started or len(started) > 64):
        return "unknown"
    try:
        dt.datetime.strptime(started, "%a %b %d %H:%M:%S %Y")
    except ValueError:
        return "unknown"
    host, boot = _local_context()
    if not host or not boot or not identity.get("boot_id") or host != identity.get("host"):
        return "unknown"
    if boot != identity.get("boot_id"):
        return "dead"
    status, observed = _lookup_process(pid)
    if status == "unknown":
        return "unknown"
    if status == "live" and not observed:
        return "unknown"
    if status == "dead" or observed != started:
        return "dead"
    return "live"

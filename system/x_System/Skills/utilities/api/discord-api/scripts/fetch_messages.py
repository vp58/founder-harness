#!/usr/bin/env python3
"""Fetch recent Discord messages or a single message via Harness bot."""

import argparse
from contextlib import contextmanager
from email.utils import parsedate_to_datetime
import http.client
import json
import math
import os
import re
import signal
import ssl
import sys
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from send_message import CHANNEL_ALIASES, load_token  # noqa: E402


MAX_VERIFICATION_SECONDS = 45
MAX_RESPONSE_BYTES = 1024 * 1024


def _unavailable(cause, code=None, retry_after_seconds=None):
    # Deliberately exclude exception messages, response bodies and credentials.
    failure = {"phase": "read", "code": code, "cause": cause, "dependency": "discord"}
    if retry_after_seconds is not None:
        failure["retry_after_seconds"] = retry_after_seconds
    return {"schema_version": 1, "status": "unavailable", "value": None, "failure": failure}


def _canonical_id(value):
    return (isinstance(value, str) and re.fullmatch(r"[1-9][0-9]{0,19}", value) is not None
            and int(value) <= (1 << 64) - 1)


def _retry_after(headers, body):
    """Read server metadata only; never infer a cooldown from error prose."""
    raw = headers.get("Retry-After") if headers is not None else None
    if raw is not None:
        try:
            seconds = float(raw)
            if math.isfinite(seconds) and seconds >= 0:
                return seconds
        except (TypeError, ValueError, OverflowError):
            try:
                reset = parsedate_to_datetime(raw)
                if reset.tzinfo is not None:
                    seconds = max(0.0, reset.timestamp() - time.time())
                    if math.isfinite(seconds):
                        return seconds
            except (TypeError, ValueError, OverflowError, AttributeError):
                pass
    if isinstance(body, dict):
        raw = body.get("retry_after")
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            try:
                seconds = float(raw)
                if math.isfinite(seconds) and seconds >= 0:
                    return seconds
            except (ValueError, OverflowError):
                pass
    return None


class _ReadDeadlineExceeded(TimeoutError):
    pass


@contextmanager
def _total_deadline(seconds):
    """Bound credential retrieval, DNS, headers and body by one wall deadline.

    urllib's socket timeout alone is per blocking operation, so a slow response
    could otherwise overrun the budget. This CLI runs on macOS in its main thread.
    Refuse unsupported invocation contexts instead of silently losing the bound.
    """
    previous_handler = signal.getsignal(signal.SIGALRM)
    previous_timer = signal.getitimer(signal.ITIMER_REAL)
    if previous_timer[0] > 0:
        raise ValueError("deadline_already_owned")

    def expire(signum, frame):
        raise _ReadDeadlineExceeded()

    signal.signal(signal.SIGALRM, expire)
    try:
        signal.setitimer(signal.ITIMER_REAL, seconds)
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous_handler)


def _remaining(deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise _ReadDeadlineExceeded()
    return remaining


def _bounded_json(response):
    raw = response.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ValueError("response_too_large")

    def reject_constant(value):
        raise ValueError("invalid_json_constant")

    return json.loads(raw, parse_constant=reject_constant)


def _exact_message(value, channel_id, message_id):
    return (isinstance(value, dict) and value.get("id") == message_id
            and value.get("channel_id") == channel_id
            and isinstance(value.get("content"), str)
            and isinstance(value.get("timestamp"), str) and bool(value["timestamp"])
            and isinstance(value.get("author"), dict)
            and _canonical_id(value["author"].get("id"))
            and isinstance(value.get("components", []), list))


def verification_result(channel_id, message_id, timeout_seconds=MAX_VERIFICATION_SECONDS):
    """One exact protected read, with typed results and no automatic retries."""
    if not _canonical_id(channel_id) or not _canonical_id(message_id):
        return _unavailable("state_unavailable")
    try:
        if isinstance(timeout_seconds, bool):
            raise ValueError("invalid_timeout")
        timeout_seconds = float(timeout_seconds)
        if not math.isfinite(timeout_seconds) or not 0 < timeout_seconds <= MAX_VERIFICATION_SECONDS:
            raise ValueError("invalid_timeout")
    except (ValueError, TypeError, OverflowError):
        return _unavailable("state_unavailable")

    from send_message import VAULT
    deadline = time.monotonic() + timeout_seconds
    credential_loaded = False
    try:
        with _total_deadline(_remaining(deadline)):
            # Never call load_token: it still supports legacy credential paths.
            try:
                secret = subprocess.run(
                    [os.path.join(VAULT, "x_System/Scripts/get-secret.sh"), "discord-bot-token"],
                    capture_output=True, text=True, timeout=_remaining(deadline), check=True)
                token = secret.stdout.strip()
                if not token:
                    return _unavailable("auth_unavailable")
            except _ReadDeadlineExceeded:
                raise
            except subprocess.SubprocessError:
                return _unavailable("auth_unavailable")
            except OSError:
                return _unavailable("state_unavailable")
            credential_loaded = True
            _remaining(deadline)
            req = urllib.request.Request(
                f"https://discord.com/api/v10/channels/{channel_id}/messages/{message_id}",
                headers={"Authorization": f"Bot {token}",
                         "User-Agent": "DiscordBot (https://harness.local, 1.0)"})
            try:
                with urllib.request.urlopen(req, timeout=_remaining(deadline)) as response:
                    value = _bounded_json(response)
                _remaining(deadline)
                if not _exact_message(value, channel_id, message_id):
                    return _unavailable("unknown", 200)
                if token in json.dumps(value, ensure_ascii=False):
                    return _unavailable("unknown", 200)
                return {"schema_version": 1, "status": "ok", "value": value, "failure": None}
            except urllib.error.HTTPError as exc:
                try:
                    body = _bounded_json(exc)
                except (ValueError, OSError):
                    body = None
                finally:
                    exc.close()
                _remaining(deadline)
                provider_code = body.get("code") if isinstance(body, dict) else None
                if type(provider_code) is not int:
                    provider_code = None
                if exc.code == 404 and provider_code == 10008:
                    return {"schema_version": 1, "status": "absent", "value": None, "failure": None}
                if exc.code == 401:
                    cause = "auth_unavailable"
                elif exc.code == 403 or provider_code in (50001, 50013):
                    cause = "permission_denied"
                elif exc.code == 429:
                    cause = "throttled"
                elif 500 <= exc.code <= 599:
                    cause = "transient_transport"
                elif provider_code == 10003:
                    cause = "state_unavailable"
                else:
                    cause = "unknown"
                return _unavailable(cause, exc.code, _retry_after(exc.headers, body))
    except _ReadDeadlineExceeded:
        return _unavailable("transient_transport" if credential_loaded else "auth_unavailable")
    except ssl.SSLCertVerificationError:
        return _unavailable("unknown")
    except urllib.error.URLError as exc:
        cause = "unknown" if isinstance(exc.reason, ssl.SSLCertVerificationError) else "transient_transport"
        return _unavailable(cause)
    except (TimeoutError, OSError, http.client.HTTPException):
        return _unavailable("transient_transport" if credential_loaded else "state_unavailable")
    except (ValueError, TypeError, AttributeError):
        return _unavailable("unknown" if credential_loaded else "state_unavailable")


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        if self.typed_result:
            print(json.dumps(_unavailable("state_unavailable")))
            self.exit(74)
        super().error(message)


def request_json(url, token):
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bot {token}",
            "User-Agent": "DiscordBot (https://harness.local, 1.0)",
        },
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read())


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = _ArgumentParser(description="Fetch Discord messages")
    parser.typed_result = '--job-verification-result' in argv
    parser.add_argument(
        "--channel-id",
        required=True,
        help="Discord channel ID or alias",
    )
    parser.add_argument("--message-id", default="", help="Optional specific message ID")
    parser.add_argument("--limit", type=int, default=10, help="Recent message limit")
    parser.add_argument('--job-verification', action='store_true',
                        help='Use only the protected System Keychain reader; no credential fallback')
    parser.add_argument('--job-verification-result', action='store_true',
                        help='Return a typed exact-message result using only the protected secret reader')
    parser.add_argument('--timeout-seconds', default=MAX_VERIFICATION_SECONDS,
                        help='Total typed verification deadline, positive and at most 45 seconds')
    args = parser.parse_args(argv)

    if args.job_verification_result:
        result = verification_result(args.channel_id, args.message_id, args.timeout_seconds)
        print(json.dumps(result, ensure_ascii=False))
        return 74 if result['status'] == 'unavailable' else 0

    channel_id = CHANNEL_ALIASES.get(args.channel_id, args.channel_id)
    if args.job_verification:
        from send_message import VAULT
        # This canonical helper disables authentication UI in its reader process.
        # Do not try environment, plaintext, login keychain or another host.
        try:
            result = subprocess.run([os.path.join(VAULT, 'x_System/Scripts/get-secret.sh'),
                'discord-bot-token'], capture_output=True, text=True, timeout=35, check=True)
            token = result.stdout.strip()
            if not token:
                raise ValueError('credential_unavailable')
        except (subprocess.SubprocessError, OSError, ValueError):
            print('verification_source_unavailable', file=sys.stderr)
            return 74
    else:
        token = load_token()

    base_url = f"https://discord.com/api/v10/channels/{channel_id}/messages"
    if args.message_id:
        data = request_json(f"{base_url}/{args.message_id}", token)
    else:
        query = urllib.parse.urlencode({"limit": max(1, min(args.limit, 100))})
        data = request_json(f"{base_url}?{query}", token)

    print(json.dumps(data, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except urllib.error.HTTPError as exc:
        # 404 is affirmative absence; denied/timeouts remain uncertainty.
        if exc.code == 404:
            print(json.dumps({'absent': True}))
            sys.exit(0)
        print('verification_source_unavailable', file=sys.stderr)
        sys.exit(74)
    except (OSError, ValueError):
        print('verification_source_unavailable', file=sys.stderr)
        sys.exit(74)

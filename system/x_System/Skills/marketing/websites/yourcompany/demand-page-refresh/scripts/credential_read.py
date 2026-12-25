#!/usr/bin/env python3
"""Bounded, labelled credential reads for the demand-page-refresh scripts.

WHY: A full host disk can prevent credential access because
get-secret.sh may be unable to create its here-document temp file. A caller that
uses subprocess.run(check=True) may receive a bare CalledProcessError. In a
failsafe restore, an unhandled exception can prevent alerting
and silently interrupt content rollback. A subsequent crash alert
may misidentify the underlying storage failure as a missing credential.

This helper keeps the one supported reader (x_System/Scripts/get-secret.sh,
System keychain only, no UI, no fallback) and changes only what a failure looks
like: a CredentialUnavailable exception carrying a constant category, the
secret NAME and the host. It never returns, prints or logs a secret value, and
it never retries, escalates or tries another store.

Categories (constant strings, safe to put in an alert):
  host_disk_full      the reader could not run because the disk is full
  transient_store_busy reader deadline, mutex or circuit breaker (host load)
  unreadable          item may exist but was locked, denied or otherwise unreadable
  missing             item not present in the System keychain
  timeout             the reader itself exceeded our deadline
  launch_failed       the reader could not be started at all
  empty               the reader exited 0 but returned nothing
  unknown             anything else
"""
from __future__ import annotations

import errno
import shutil
import socket
import subprocess
from pathlib import Path

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
GET_SECRET = VAULT / "x_System/Scripts/get-secret.sh"
READ_TIMEOUT_SEC = 90


class CredentialUnavailable(RuntimeError):
    """A credential read failed. Carries metadata only, never a value."""

    def __init__(self, name: str, category: str, detail: str = "") -> None:
        self.name = name
        self.category = category
        self.host = socket.gethostname().split(".")[0]
        self.detail = detail
        super().__init__(
            f"CREDENTIAL_UNAVAILABLE name={name} category={category} host={self.host}"
            + (f" detail={detail}" if detail else "")
        )


def _classify(stderr: str) -> str:
    s = stderr or ""
    if "No space left on device" in s:
        return "host_disk_full"
    if "TRANSIENT" in s or "circuit breaker" in s:
        return "transient_store_busy"
    if "not found in macOS Keychain" in s:
        return "missing"
    if "FAILED (not a miss" in s:
        return "unreadable"
    return "unknown"


# Below this much free space the reader's own temp files and here-documents
# fail, and get-secret.sh reports a generic "FAILED (not a miss)". A
# full disk can therefore be incorrectly classified as
# "unreadable", suggesting a Keychain problem. Check the disk directly.
DISK_FULL_FLOOR_BYTES = 256 * 1024 * 1024


def _disk_nearly_full() -> bool:
    for path in ("/tmp", str(Path.home())):
        try:
            if shutil.disk_usage(path).free < DISK_FULL_FLOOR_BYTES:
                return True
        except OSError:
            continue
    return False


def get_secret(name: str) -> str:
    """Return the secret or raise CredentialUnavailable. Never prints the value."""
    try:
        proc = subprocess.run(
            [str(GET_SECRET), name],
            capture_output=True,
            text=True,
            timeout=READ_TIMEOUT_SEC,
        )
    except subprocess.TimeoutExpired:
        raise CredentialUnavailable(name, "timeout") from None
    except OSError as exc:
        cat = "host_disk_full" if exc.errno == errno.ENOSPC else "launch_failed"
        raise CredentialUnavailable(name, cat, exc.strerror or "") from None
    if proc.returncode != 0:
        # get-secret.sh stderr is value-free by design; only the category and
        # the exit code travel onward, never stdout.
        category = _classify(proc.stderr)
        if category in ("unreadable", "unknown") and _disk_nearly_full():
            category = "host_disk_full"
        raise CredentialUnavailable(name, category, f"exit {proc.returncode}")
    value = proc.stdout.strip()
    if not value:
        raise CredentialUnavailable(name, "empty")
    return value

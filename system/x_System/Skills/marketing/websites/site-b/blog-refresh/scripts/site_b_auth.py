"""site-b credentials come only from the guarded macOS Keychain resolver.

A locked keychain, prompt timeout or missing item must stop the caller. Never
read credential copies from application configs, other hosts or browsers.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
_RESOLVED_CREDENTIALS: tuple[str, str] | None = None


_SECRET_CACHE: dict[str, str] = {}


def _keychain_secret(name: str) -> str:
    """Read one secret through the guarded resolver.

    Avoid direct calls to `security find-generic-password`.
    On a headless Mac, a raw `security` call may block
    when authorization requires a SecurityAgent dialog nobody can
    answer. Going through get-secret.sh inherits its three guards: a per-call
    timeout, a host-wide mutex so only one `security` runs at a time, and a
    circuit breaker that stops after 3 consecutive prompt/timeout failures.
    A direct call would bypass all three guards and allow concurrent
    scheduled jobs to accumulate unanswered authorization dialogs.

    Cached per process so repeated lookups do not re-spawn the resolver.
    """
    if name in _SECRET_CACHE:
        return _SECRET_CACHE[name]
    try:
        proc = subprocess.run(
            [str(VAULT / "x_System/Scripts/get-secret.sh"), name],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (subprocess.TimeoutExpired, OSError):
        return ""
    value = proc.stdout.strip() if proc.returncode == 0 else ""
    if value:
        _SECRET_CACHE[name] = value
    return value


def get_wp_credentials() -> tuple[str, str]:
    global _RESOLVED_CREDENTIALS
    if _RESOLVED_CREDENTIALS is not None:
        return _RESOLVED_CREDENTIALS
    values = []
    for name in ("site-b-wp-username", "site-b-wp-app-password"):
        value = _keychain_secret(name)
        if not value:
            raise RuntimeError(
                f"Required Keychain secret unavailable: {name}. "
                "Restore Keychain access; credential fallback is disabled."
            )
        values.append(value)
    _RESOLVED_CREDENTIALS = (values[0], values[1])
    return _RESOLVED_CREDENTIALS


def get_secret(name: str) -> str:
    mapping = {
        "site-b-wp-username": 0,
        "site-b-wp-app-password": 1,
    }
    if name not in mapping:
        value = _keychain_secret(name)
        if value:
            return value
        raise RuntimeError(f"Secret {name!r} unavailable in Keychain")
    return get_wp_credentials()[mapping[name]]

from __future__ import annotations

import os
import json
import hashlib
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path


SAFE_ENV_VARS = {"LANG", "LC_ALL", "LC_CTYPE", "TERM", "TZ"}
# Reviewed Codex pins live in codex_pins.json, regenerated after each Codex
# upgrade by scripts/repin_codex.py (which refuses a changed ServerRequest
# method set). The bridge still fails closed on any mismatch.
_PINS = json.loads((Path(__file__).with_name("codex_pins.json")).read_text())
SUPPORTED_CODEX_VERSION = _PINS["version"]
SUPPORTED_LAUNCHER_REALPATH = Path(_PINS["launcher_realpath"])
SUPPORTED_LAUNCHER_SHA256 = _PINS["launcher_sha256"]
SUPPORTED_NATIVE_REALPATH = Path(_PINS["native_realpath"])
SUPPORTED_NATIVE_SHA256 = _PINS["native_sha256"]
SUPPORTED_EXPERIMENTAL_SCHEMA_SHA256 = _PINS["schema_bundle_sha256"]
EXPECTED_SERVER_REQUEST_METHODS = {
    "item/commandExecution/requestApproval",
    "item/fileChange/requestApproval",
    "item/tool/requestUserInput",
    "mcpServer/elicitation/request",
    "item/permissions/requestApproval",
    "item/tool/call",
    "account/chatgptAuthTokens/refresh",
    "attestation/generate",
    # Codex 0.177.4 does not support currentTime/read.
    "applyPatchApproval",
    "execCommandApproval",
}


def child_environment(
    worker_home: Path | None = None,
    codex_home: Path | None = None,
    extra: dict[str, str] | None = None,
) -> dict[str, str]:
    env = {k: os.environ[k] for k in SAFE_ENV_VARS if k in os.environ}
    env["PATH"] = "/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"
    if worker_home is None:
        worker_home = Path.home()
    env["HOME"] = str(worker_home)
    env["CODEX_HOME"] = str(codex_home or (worker_home / ".codex"))
    # A custom CODEX_HOME (the #local lane) lives under Application Support,
    # whose path is too long for the unix sockets Codex and Playwright create
    # in TMPDIR, so that lane uses a short private directory in HOME instead.
    env["TMPDIR"] = str((worker_home / ".tsl-tmp") if codex_home else (worker_home / "tmp"))
    if extra:
        env.update(extra)
    return env


def require_chatgpt_login(codex_bin: Path, worker_home: Path | None = None) -> None:
    result = subprocess.run(
        [str(codex_bin), "login", "status"],
        env=child_environment(worker_home), text=True, capture_output=True, timeout=15,
    )
    combined = f"{result.stdout}\n{result.stderr}"
    if result.returncode != 0 or "Logged in using ChatGPT" not in combined:
        raise RuntimeError("Codex must be authenticated with ChatGPT; API-key mode is forbidden")


def require_supported_cli(codex_bin: Path, worker_home: Path | None = None, codex_home: Path | None = None) -> str:
    result = subprocess.run(
        [str(codex_bin), "--version"],
        env=child_environment(worker_home, codex_home),
        text=True,
        capture_output=True,
        timeout=15,
    )
    version = result.stdout.strip()
    if result.returncode != 0 or version != SUPPORTED_CODEX_VERSION:
        raise RuntimeError(
            f"Codex App Server protocol is pinned to {SUPPORTED_CODEX_VERSION}; got {version or 'unknown'}"
        )
    try:
        launcher = codex_bin.resolve(strict=True)
    except OSError as exc:
        raise RuntimeError("Codex launcher cannot be resolved") from exc
    if launcher != SUPPORTED_LAUNCHER_REALPATH:
        raise RuntimeError(f"Codex launcher path changed: {launcher}")
    if hashlib.sha256(launcher.read_bytes()).hexdigest() != SUPPORTED_LAUNCHER_SHA256:
        raise RuntimeError("Codex launcher hash changed")
    if not SUPPORTED_NATIVE_REALPATH.is_file():
        raise RuntimeError("Codex native binary is unavailable")
    if hashlib.sha256(SUPPORTED_NATIVE_REALPATH.read_bytes()).hexdigest() != SUPPORTED_NATIVE_SHA256:
        raise RuntimeError("Codex native binary hash changed")
    return version


def _schema_bundle_hash(root: Path) -> str:
    digest = hashlib.sha256()
    files = sorted(root.rglob("*.json"))
    for path in files:
        relative = path.relative_to(root).as_posix().encode()
        content = path.read_bytes()
        digest.update(len(relative).to_bytes(4, "big"))
        digest.update(relative)
        digest.update(len(content).to_bytes(8, "big"))
        digest.update(content)
    return digest.hexdigest()


def require_supported_protocol(codex_bin: Path, worker_home: Path | None = None, codex_home: Path | None = None) -> set[str]:
    with TemporaryDirectory(prefix="codex-app-schema-") as tmp:
        result = subprocess.run(
            [
                str(codex_bin),
                "app-server",
                "generate-json-schema",
                "--experimental",
                "--out",
                tmp,
            ],
            env=child_environment(worker_home, codex_home),
            text=True,
            capture_output=True,
            timeout=30,
        )
        if result.returncode != 0:
            raise RuntimeError("Codex could not generate its official experimental protocol schema")
        schema_root = Path(tmp)
        schema = json.loads((schema_root / "ServerRequest.json").read_text())
        bundle_hash = _schema_bundle_hash(schema_root)
        if bundle_hash != SUPPORTED_EXPERIMENTAL_SCHEMA_SHA256:
            raise RuntimeError(
                f"Codex experimental schema bundle changed: {bundle_hash}"
            )
    methods: set[str] = set()
    for variant in schema.get("oneOf", []):
        methods.update(variant.get("properties", {}).get("method", {}).get("enum", []))
    if methods != EXPECTED_SERVER_REQUEST_METHODS:
        added = sorted(methods - EXPECTED_SERVER_REQUEST_METHODS)
        removed = sorted(EXPECTED_SERVER_REQUEST_METHODS - methods)
        raise RuntimeError(
            f"Codex experimental ServerRequest schema changed; added={added}, removed={removed}"
        )
    return methods


def app_server_command(codex_bin: Path, worker_home: Path) -> list[str]:
    require_chatgpt_login(codex_bin, worker_home)
    require_supported_cli(codex_bin, worker_home)
    require_supported_protocol(codex_bin, worker_home)
    return [str(codex_bin), "app-server", "--listen", "stdio://", "--strict-config"]


def local_app_server_command(codex_bin: Path, codex_home: Path, extra_args: list[str] | None = None) -> list[str]:
    """The #local lane's app-server. Same binary and protocol pins as the cloud
    lane, but no ChatGPT login: the local CODEX_HOME holds no credential and
    the thread forbids provider fallback, so there is no cloud path at all.

    The worker verifies the live MCP set and every hook's trust at each start."""
    require_supported_cli(codex_bin, Path.home(), codex_home)
    require_supported_protocol(codex_bin, Path.home(), codex_home)
    return [str(codex_bin), "app-server", "--listen", "stdio://", "--strict-config", *(extra_args or [])]

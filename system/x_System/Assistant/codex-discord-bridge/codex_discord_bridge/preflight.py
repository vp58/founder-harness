from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path

from .codex_auth import (
    require_chatgpt_login,
    require_supported_cli,
    require_supported_protocol,
)
from .config import Config
from .discord_io import (
    dedicated_token,
    discord_request,
    verify_bot,
    audit_channel_audience,
)


def main() -> int:
    codex = Path(os.environ.get("CODEX_BIN", "/opt/homebrew/bin/codex"))
    checks: dict[str, str] = {}
    warnings: dict[str, str] = {}
    config: Config | None = None
    try:
        require_chatgpt_login(codex)
        checks["chatgpt_subscription_auth"] = "pass"
    except Exception as exc:
        checks["chatgpt_subscription_auth"] = f"block: {type(exc).__name__}"
    checks["openai_api_key_absent"] = (
        "pass" if "OPENAI_API_KEY" not in os.environ else "block"
    )
    try:
        version = require_supported_cli(codex)
        checks["codex_cli"] = f"pass: {version}"
    except Exception as exc:
        checks["codex_cli"] = f"block: {type(exc).__name__}"
    try:
        methods = require_supported_protocol(codex)
        checks["official_experimental_app_server_schema"] = f"pass: {len(methods)} methods"
    except Exception as exc:
        checks["official_experimental_app_server_schema"] = f"block: {type(exc).__name__}"
    try:
        config = Config.load()
        token = dedicated_token()
        asyncio.run(verify_bot(token, config))
        channel = asyncio.run(discord_request(token, "GET", f"/channels/{config.channel_id}"))
        if str(channel.get("guild_id")) != config.guild_id:
            raise RuntimeError("configured channel belongs to the wrong guild")
        checks["discord_bot_identity_and_channel"] = "pass"
    except Exception as exc:
        checks["discord_bot_identity_and_channel"] = f"block: {type(exc).__name__}"
    # Preflight reports audience audit findings as
    # a warning so operators can review unexpected membership
    # during installation.
    if config is not None:
        try:
            finding = asyncio.run(audit_channel_audience(token, config))
        except Exception as exc:
            finding = f"audit unavailable: {type(exc).__name__}"
        warnings["discord_audience_audit"] = finding or "no second human found in the guild"
    workspace = config.workspace if config is not None else Path(
        os.environ.get("CODEX_DISCORD_WORKSPACE", "")
    )
    checks["workspace"] = (
        "pass" if workspace == Path("__HARNESS_HOME__") and workspace.is_dir() else "block"
    )
    checks["full_computer_access_enabled"] = (
        "pass"
        if os.environ.get("CODEX_DISCORD_ENABLE") == "FULL_COMPUTER_ACCESS_ACCEPTED"
        else "block"
    )
    warnings["same_user_full_access"] = (
        "Review local authority carefully when granting Codex the same permissions as another orchestrator"
    )
    warnings["discord_audience"] = (
        "ingress is locked by authorize() to one immutable user ID in one channel; "
        "egress is credential-scrubbed at every trust level because Discord retains "
        f"content indefinitely. Declared trust: "
        f"{config.channel_trust if config is not None else 'undeclared'}"
    )
    warnings["discord_mfa"] = "manual account-level verification remains required"
    print(json.dumps({"checks": checks, "warnings": warnings}, indent=2))
    return 0 if all(value.startswith("pass") for value in checks.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())

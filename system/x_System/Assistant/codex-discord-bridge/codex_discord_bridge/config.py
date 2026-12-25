from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os


CHANNEL_TRUST_LEVELS = ("public", "owner_private")

PACKAGE_ROOT = Path(__file__).resolve().parent.parent

# The declared audience lives in a checked-in file next to the code, never in
# the launchd plist. launchctl caches a job's environment at load time, so a
# behavioural value carried in the plist can be stale, reverted by a config
# regeneration, or disagree with the running process without anything noticing.
# Prevent silent fallback to the "public" trust level.
# A file the process reads directly cannot
# drift, which is why the plist now carries only PATH, HOME, PYTHONPATH and the
# enable flag, and why the plist-vs-live drift detector was deleted rather than
# maintained.
TRUST_INTENT_FILE = PACKAGE_ROOT / "deployment.trust"
DEPLOYMENT_CONFIG_FILE = PACKAGE_ROOT / "deployment.conf"


class ConfigError(RuntimeError):
    """The deployment cannot state its own configuration, so it must not serve."""


def declared_channel_trust() -> str:
    """Resolve the channel trust level. One reader, one source, no default.

    There is deliberately no environment fallback and no default value. A
    missing or unparseable file means refuse to start, because in this
    deployment "public" is the mode that destroys the product: a config value
    whose absence silently selects the broken mode is a silent downgrade with a
    reassuring name, not a safe default. A system that cannot state its own
    audience should say so loudly instead of picking one.
    """
    try:
        value = TRUST_INTENT_FILE.read_text().strip().lower()
    except OSError as exc:
        raise ConfigError(
            f"channel trust is undeclared: {TRUST_INTENT_FILE} is missing or unreadable. "
            "Write exactly 'public' or 'owner_private' into that file."
        ) from exc
    if value not in CHANNEL_TRUST_LEVELS:
        raise ConfigError(
            f"channel trust in {TRUST_INTENT_FILE} must be one of "
            + ", ".join(CHANNEL_TRUST_LEVELS)
            + f", got {value!r}"
        )
    return value


def load_deployment_config(path: Path | None = None) -> dict[str, str]:
    """Read the checked-in KEY=VALUE deployment file.

    Public identifiers only. Secrets stay in the Keychain and are never read
    from, or written to, this file.
    """
    target = path or DEPLOYMENT_CONFIG_FILE
    values: dict[str, str] = {}
    try:
        raw = target.read_text()
    except OSError as exc:
        raise ConfigError(
            f"deployment configuration is missing or unreadable: {target}"
        ) from exc
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        if not sep:
            raise ConfigError(f"malformed line in {target}: {line!r}")
        values[key.strip()] = value.split("#", 1)[0].strip()
    return values


@dataclass(frozen=True)
class Config:
    guild_id: str
    channel_id: str
    owner_user_id: str
    bot_user_id: str
    application_id: str
    channel_trust: str
    workspace: Path = Path("__HARNESS_HOME__")
    codex_bin: Path = Path("/opt/homebrew/bin/codex")
    state_dir: Path = Path.home() / "Library/Application Support/Harness/codex-discord"
    # Second root channel served by the one-slot local-model lane (#local).
    # None means the lane is not configured and the bridge runs without it.
    # See the local-lane addendum in SECURITY-REVIEW.
    local_channel_id: str | None = None
    quick_channel_id: str | None = None

    def root_channel_ids(self) -> tuple[str, ...]:
        """Every root channel this process accepts new conversations in."""
        return tuple(c for c in (self.channel_id, self.local_channel_id, self.quick_channel_id) if c)

    def lane_for_root(self, channel_id: str) -> str | None:
        channel_id = str(channel_id)
        if channel_id == self.channel_id:
            return "cloud"
        if self.quick_channel_id and channel_id == self.quick_channel_id:
            return "quick"
        if self.local_channel_id and channel_id == self.local_channel_id:
            return "local"
        return None

    def root_channel_for_lane(self, lane: str) -> str:
        if lane == "quick":
            if not self.quick_channel_id:
                raise ConfigError("quickchat root not configured")
            return self.quick_channel_id
        if lane == "local" and self.local_channel_id:
            return self.local_channel_id
        return self.channel_id

    def for_root(self, channel_id: str) -> "Config":
        """This config with channel_id set to one of the two root channels."""
        from dataclasses import replace

        if self.lane_for_root(channel_id) is None:
            raise ConfigError(f"{channel_id} is not a configured root channel")
        return replace(self, channel_id=str(channel_id))

    def local_lane_enabled(self) -> bool:
        """Route-level kill switch. Rollback disables only #local.

        The lane runs only when a local channel is configured AND the kill
        switch file is absent. Touching the file stops new local jobs being
        accepted without touching #chatgpt, its queue or any transcript.
        """
        return bool(self.local_channel_id) and not (
            self.state_dir / "local-lane.disabled"
        ).exists()

    @classmethod
    def load(cls) -> "Config":
        declared = load_deployment_config()
        required = {
            "guild_id": "CODEX_DISCORD_GUILD_ID",
            "channel_id": "CODEX_DISCORD_CHANNEL_ID",
            "owner_user_id": "CODEX_DISCORD_OWNER_USER_ID",
            "bot_user_id": "CODEX_DISCORD_BOT_USER_ID",
            "application_id": "CODEX_DISCORD_APPLICATION_ID",
        }
        values: dict[str, str] = {}
        for field, key in required.items():
            value = declared.get(key, "").strip()
            if not value.isdecimal():
                raise ConfigError(
                    f"{key} must be an immutable numeric Discord ID in {DEPLOYMENT_CONFIG_FILE}"
                )
            values[field] = value
        workspace = Path(
            declared.get("CODEX_DISCORD_WORKSPACE", "__HARNESS_HOME__")
        )
        # The app-server reads the workspace from the environment; the file, not
        # the plist, is now what decides it.
        os.environ["CODEX_DISCORD_WORKSPACE"] = str(workspace)
        if declared.get("CODEX_DISCORD_USE_SHARED_LOGIN"):
            os.environ["CODEX_DISCORD_USE_SHARED_LOGIN"] = declared[
                "CODEX_DISCORD_USE_SHARED_LOGIN"
            ]
        # Parallel job cap is behavioural, so it lives in this file, not the plist.
        if declared.get("CODEX_DISCORD_MAX_CONCURRENT_JOBS"):
            os.environ["CODEX_DISCORD_MAX_CONCURRENT_JOBS"] = declared[
                "CODEX_DISCORD_MAX_CONCURRENT_JOBS"
            ]
        local_channel_id = declared.get("CODEX_DISCORD_LOCAL_CHANNEL_ID", "").strip() or None
        if local_channel_id is not None:
            if not local_channel_id.isdecimal():
                raise ConfigError(
                    "CODEX_DISCORD_LOCAL_CHANNEL_ID must be an immutable numeric Discord ID"
                )
            if local_channel_id == values["channel_id"]:
                raise ConfigError("the local channel must differ from the Codex channel")
        quick = declared.get("CODEX_DISCORD_QUICK_CHANNEL_ID", "").strip() or None
        if quick and (not quick.isdecimal() or quick in (values["channel_id"], local_channel_id)):
            raise ConfigError("quickchat requires a distinct numeric Discord channel ID")
        return cls(
            quick_channel_id=quick,
            channel_trust=declared_channel_trust(),
            workspace=workspace,
            local_channel_id=local_channel_id,
            **values,
        )

    # Back-compat alias for callers and tests that predate the file-based load.
    from_env = load

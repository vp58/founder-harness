"""Local-CLI router with cooldown failover and fail-closed consumption guard.

Routes tasks across official local coding CLIs (Claude Code, Codex, Gemini CLI, Ollama)
using their own local subscription/auth sessions. Hard-blocks silent spillover onto
metered pay-per-use API keys unless explicitly authorized for that exact call.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Mapping


METERED_API_ENV_VARS: tuple[str, ...] = (
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "CODEX_API_KEY",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "XAI_API_KEY",
    # not keys, but each one moves Claude Code from the subscription to an account that is billed per use
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_BASE_URL",
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
    "CLAUDE_CODE_USE_FOUNDRY",
)


class ConsumptionBlockedError(RuntimeError):
    """Raised when an execution attempt would silently draw on metered API billing."""


@dataclass
class CLIRunner:
    name: str
    command: str
    scope: str = "general"  # general | coding | research | local
    allowance_pct_used: float = 0.0
    max_pct_used: float = 98.0
    cooldown_until: datetime | None = None
    metered: bool = False

    def is_eligible(self, now: datetime | None = None) -> tuple[bool, str]:
        now = now or datetime.now(timezone.utc)
        if self.metered:
            return False, "metered billing blocked by consumption guard"
        if self.cooldown_until and now < self.cooldown_until:
            return False, f"cooling down until {self.cooldown_until.isoformat()}"
        if self.allowance_pct_used >= self.max_pct_used:
            return False, f"allowance at {self.allowance_pct_used:.1f}% (cap {self.max_pct_used:.1f}%)"
        return True, "eligible"


def sanitize_subprocess_env(
    env: Mapping[str, str],
    allow_metered_api: bool = False,
) -> dict[str, str]:
    """Strip metered API keys from subprocess env, or fail closed if metered spend is attempted."""
    cleaned = dict(env)
    if allow_metered_api:
        return cleaned
    for key in METERED_API_ENV_VARS:
        cleaned.pop(key, None)
    return cleaned


def assert_no_metered_spillover(
    env: Mapping[str, str],
    runner: CLIRunner,
    allow_metered_api: bool = False,
) -> dict[str, str]:
    """Enforce zero silent metered API overages before invoking a local CLI."""
    if runner.metered and not allow_metered_api:
        raise ConsumptionBlockedError(
            f"Refused metered runner '{runner.name}'. Explicit approval is required for pay-per-use API spend."
        )
    present_keys = [k for k in METERED_API_ENV_VARS if env.get(k)]
    if present_keys and not allow_metered_api:
        return sanitize_subprocess_env(env, allow_metered_api=False)
    return dict(env)


@dataclass
class LocalCLIRouter:
    runners: list[CLIRunner] = field(default_factory=list)

    def pick(self, scope: str = "general", now: datetime | None = None) -> CLIRunner:
        now = now or datetime.now(timezone.utc)
        reasons: list[str] = []
        candidates = [r for r in self.runners if r.scope in (scope, "general")]
        if not candidates:
            candidates = list(self.runners)
        for runner in candidates:
            ok, reason = runner.is_eligible(now=now)
            if ok:
                return runner
            reasons.append(f"{runner.name}: {reason}")
        raise ConsumptionBlockedError(
            "All local subscription CLIs unavailable; failing closed instead of spilling to metered APIs. "
            + "; ".join(reasons)
        )

    def record_rate_limit(self, runner_name: str, minutes: int = 30, now: datetime | None = None) -> None:
        now = now or datetime.now(timezone.utc)
        for runner in self.runners:
            if runner.name == runner_name:
                runner.cooldown_until = now + timedelta(minutes=minutes)
                return
        raise KeyError(f"Unknown runner: {runner_name}")

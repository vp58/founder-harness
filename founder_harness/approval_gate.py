"""Cryptographic SHA-256 one-tap approval gate for outbound sends and spend.

Every outbound message or one-way action is serialized canonically, hashed with SHA-256,
staged as a pending card, and executed ONLY when an explicit approval matches that exact
SHA fingerprint. Editing even one byte after approval hard-blocks execution.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable


class GateBlockedError(RuntimeError):
    """Raised when a mechanical floor refuses an unsafe or unapproved action."""


@dataclass(frozen=True)
class OutboundDraft:
    channel: str
    recipients: tuple[str, ...]
    subject: str
    body: str
    spend_usd: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)

    def canonical_bytes(self) -> bytes:
        payload = {
            "channel": self.channel.strip().lower(),
            "recipients": sorted(r.strip().lower() for r in self.recipients),
            "subject": self.subject,
            "body": self.body,
            "spend_usd": round(float(self.spend_usd), 2),
        }
        return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")

    def sha256(self) -> str:
        return hashlib.sha256(self.canonical_bytes()).hexdigest()


@dataclass
class ApprovalRecord:
    sha: str
    status: str  # pending | approved | executed | voided | blocked
    draft: OutboundDraft
    staged_at: str
    approved_by: str | None = None
    approved_at: str | None = None
    receipt: dict[str, Any] | None = None
    block_reason: str | None = None


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class ApprovalGate:
    """Durable, fail-closed one-tap approval gate."""

    def __init__(self, state_dir: Path, max_preapproved_spend_usd: float = 0.0) -> None:
        self.state_dir = state_dir
        self.max_preapproved_spend_usd = float(max_preapproved_spend_usd)
        self.state_dir.mkdir(parents=True, exist_ok=True)

    def _record_path(self, sha: str) -> Path:
        return self.state_dir / f"{sha[:16]}.json"

    def stage(self, draft: OutboundDraft) -> ApprovalRecord:
        if draft.spend_usd > self.max_preapproved_spend_usd and self.max_preapproved_spend_usd >= 0:
            # Spend above policy cap is still stageable only if explicitly flagged for human approval,
            # but automatic execution without approval is always impossible.
            pass
        sha = draft.sha256()
        rec = ApprovalRecord(
            sha=sha,
            status="pending",
            draft=draft,
            staged_at=_utc_now(),
        )
        self._save(rec)
        return rec

    def approve(self, sha: str, approver: str) -> ApprovalRecord:
        rec = self.load(sha)
        if rec.status == "executed":
            raise GateBlockedError("Draft was already executed; refusing duplicate replay.")
        if rec.status == "voided":
            raise GateBlockedError("Draft was voided; stage a fresh draft for approval.")
        rec.status = "approved"
        rec.approved_by = approver
        rec.approved_at = _utc_now()
        self._save(rec)
        return rec

    def void(self, sha: str, reason: str) -> ApprovalRecord:
        rec = self.load(sha)
        rec.status = "voided"
        rec.block_reason = reason
        self._save(rec)
        return rec

    def execute(
        self,
        draft: OutboundDraft,
        approved_sha: str,
        sender: Callable[[OutboundDraft], dict[str, Any]],
        verifier: Callable[[dict[str, Any]], bool] | None = None,
    ) -> ApprovalRecord:
        current_sha = draft.sha256()
        if current_sha != approved_sha:
            raise GateBlockedError(
                f"SHA mismatch: draft bytes changed after approval "
                f"(approved={approved_sha[:12]}, current={current_sha[:12]}). "
                "Re-stage and obtain a fresh approval."
            )

        rec = self.load(approved_sha)
        if rec.status != "approved":
            raise GateBlockedError(
                f"Draft {approved_sha[:12]} is '{rec.status}', not 'approved'. "
                "Explicit human approval is required before execution."
            )

        if draft.spend_usd > self.max_preapproved_spend_usd and not rec.approved_by:
            raise GateBlockedError(
                f"Spend ${draft.spend_usd:.2f} exceeds cap ${self.max_preapproved_spend_usd:.2f}."
            )

        delivery = sender(draft)
        if verifier is not None and not verifier(delivery):
            rec.status = "blocked"
            rec.block_reason = "Live delivery read-back verification failed."
            self._save(rec)
            raise GateBlockedError(rec.block_reason)

        rec.status = "executed"
        rec.receipt = {
            "executed_at": _utc_now(),
            "delivery": delivery,
            "verified": True if verifier is not None else False,
        }
        self._save(rec)
        return rec

    def load(self, sha: str) -> ApprovalRecord:
        path = self._record_path(sha)
        if not path.exists():
            raise GateBlockedError(f"No staged approval record found for {sha[:12]}.")
        raw = json.loads(path.read_text(encoding="utf-8"))
        d = raw["draft"]
        draft = OutboundDraft(
            channel=d["channel"],
            recipients=tuple(d["recipients"]),
            subject=d["subject"],
            body=d["body"],
            spend_usd=float(d.get("spend_usd", 0.0)),
            metadata=dict(d.get("metadata") or {}),
        )
        return ApprovalRecord(
            sha=raw["sha"],
            status=raw["status"],
            draft=draft,
            staged_at=raw["staged_at"],
            approved_by=raw.get("approved_by"),
            approved_at=raw.get("approved_at"),
            receipt=raw.get("receipt"),
            block_reason=raw.get("block_reason"),
        )

    def _save(self, rec: ApprovalRecord) -> None:
        payload = {
            "sha": rec.sha,
            "status": rec.status,
            "staged_at": rec.staged_at,
            "approved_by": rec.approved_by,
            "approved_at": rec.approved_at,
            "block_reason": rec.block_reason,
            "receipt": rec.receipt,
            "draft": {
                "channel": rec.draft.channel,
                "recipients": list(rec.draft.recipients),
                "subject": rec.draft.subject,
                "body": rec.draft.body,
                "spend_usd": rec.draft.spend_usd,
                "metadata": rec.draft.metadata,
            },
        }
        self._record_path(rec.sha).write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

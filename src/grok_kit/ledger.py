"""Append-only draft-and-approval ledger.

Agents may stage drafts. Only an explicit human approval record unlocks
execution. The log is JSON Lines with a SHA-256 hash chain so later edits
are detectable.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

from grok_kit.hashing import entry_hash, payload_hash

GENESIS_HASH = "0" * 64
HUMAN_KINDS = frozenset({"human", "operator", "founder"})
AGENT_KINDS = frozenset({"agent", "bot"})


class LedgerError(RuntimeError):
    """Raised when a ledger operation violates policy or integrity."""


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _normalize_kind(kind: str) -> str:
    value = (kind or "").strip().lower()
    if value in HUMAN_KINDS:
        return "human"
    if value in AGENT_KINDS:
        return "agent"
    raise LedgerError(f"Unknown actor kind `{kind}`. Use `human` or `agent`.")


@dataclass
class DraftView:
    draft_id: str
    status: str
    actor: str
    action: str
    payload: Any
    payload_digest: str
    staged_at: str
    approved_by: str | None = None
    rejected_by: str | None = None
    executed_by: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "draft_id": self.draft_id,
            "status": self.status,
            "actor": self.actor,
            "action": self.action,
            "payload": self.payload,
            "payload_digest": self.payload_digest,
            "staged_at": self.staged_at,
            "approved_by": self.approved_by,
            "rejected_by": self.rejected_by,
            "executed_by": self.executed_by,
        }


class ApprovalLedger:
    """File-backed append-only ledger."""

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def exists(self) -> bool:
        return self.path.is_file()

    def init(self, *, overwrite: bool = False) -> dict[str, Any]:
        if self.path.exists() and not overwrite:
            raise LedgerError(f"Ledger already exists: {self.path}")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        genesis = self._build_entry(
            seq=1,
            event_type="ledger_initialized",
            actor="system",
            actor_kind="human",
            prev_hash=GENESIS_HASH,
            extra={"note": "Append-only draft-and-approval ledger initialized."},
        )
        self.path.write_text(self._dump(genesis) + "\n", encoding="utf-8")
        return genesis

    def read_entries(self) -> list[dict[str, Any]]:
        if not self.path.is_file():
            raise LedgerError(f"Ledger not found: {self.path}. Run `approval-ledger init` first.")
        entries: list[dict[str, Any]] = []
        for line_no, raw in enumerate(self.path.read_text(encoding="utf-8").splitlines(), start=1):
            if not raw.strip():
                continue
            try:
                entry = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise LedgerError(f"Corrupt ledger line {line_no}: {exc}") from exc
            if not isinstance(entry, dict):
                raise LedgerError(f"Ledger line {line_no} is not an object.")
            entries.append(entry)
        return entries

    def verify(self) -> list[dict[str, Any]]:
        entries = self.read_entries()
        if not entries:
            raise LedgerError("Ledger is empty.")
        prev = GENESIS_HASH
        for index, entry in enumerate(entries, start=1):
            if int(entry.get("seq") or 0) != index:
                raise LedgerError(f"Sequence break at entry {index}.")
            if entry.get("prev_hash") != prev:
                raise LedgerError(f"Hash chain break at seq {index}.")
            expected = entry_hash(entry)
            if entry.get("entry_hash") != expected:
                raise LedgerError(f"Entry hash mismatch at seq {index}.")
            prev = entry["entry_hash"]
        return entries

    def stage(
        self,
        *,
        actor: str,
        actor_kind: str,
        action: str,
        payload: Any,
        draft_id: str | None = None,
    ) -> dict[str, Any]:
        kind = _normalize_kind(actor_kind)
        if not actor.strip():
            raise LedgerError("Actor is required to stage a draft.")
        if not action.strip():
            raise LedgerError("Action is required to stage a draft.")
        entries = self.verify()
        draft_id = draft_id or f"draft-{uuid.uuid4().hex[:12]}"
        if self._draft_events(entries, draft_id):
            raise LedgerError(f"Draft `{draft_id}` already exists.")
        return self._append(
            entries,
            event_type="draft_staged",
            actor=actor,
            actor_kind=kind,
            extra={
                "draft_id": draft_id,
                "action": action,
                "payload": payload,
                "payload_digest": payload_hash(payload),
            },
        )

    def approve(self, *, draft_id: str, approver: str, actor_kind: str = "human") -> dict[str, Any]:
        kind = _normalize_kind(actor_kind)
        if kind != "human":
            raise LedgerError("Only a human approval record can unlock execution.")
        if not approver.strip():
            raise LedgerError("Approver is required.")
        entries = self.verify()
        view = self._require_draft(entries, draft_id)
        if view.status == "approved":
            raise LedgerError(f"Draft `{draft_id}` is already approved.")
        if view.status == "rejected":
            raise LedgerError(f"Draft `{draft_id}` was rejected and cannot be approved.")
        if view.status == "executed":
            raise LedgerError(f"Draft `{draft_id}` has already been executed.")
        return self._append(
            entries,
            event_type="human_approved",
            actor=approver,
            actor_kind="human",
            extra={"draft_id": draft_id, "payload_digest": view.payload_digest},
        )

    def reject(
        self,
        *,
        draft_id: str,
        approver: str,
        reason: str,
        actor_kind: str = "human",
    ) -> dict[str, Any]:
        kind = _normalize_kind(actor_kind)
        if kind != "human":
            raise LedgerError("Only a human can reject a draft.")
        entries = self.verify()
        view = self._require_draft(entries, draft_id)
        if view.status in {"executed", "rejected"}:
            raise LedgerError(f"Draft `{draft_id}` is already {view.status}.")
        return self._append(
            entries,
            event_type="human_rejected",
            actor=approver,
            actor_kind="human",
            extra={"draft_id": draft_id, "reason": reason},
        )

    def execute(self, *, draft_id: str, actor: str, actor_kind: str = "agent") -> dict[str, Any]:
        kind = _normalize_kind(actor_kind)
        entries = self.verify()
        view = self._require_draft(entries, draft_id)
        if view.status == "staged":
            raise LedgerError(
                f"Draft `{draft_id}` is staged but not approved. Execution is locked."
            )
        if view.status == "rejected":
            raise LedgerError(f"Draft `{draft_id}` was rejected and cannot be executed.")
        if view.status == "executed":
            raise LedgerError(f"Draft `{draft_id}` has already been executed.")
        if view.status != "approved":
            raise LedgerError(f"Draft `{draft_id}` is not approved.")
        return self._append(
            entries,
            event_type="executed",
            actor=actor,
            actor_kind=kind,
            extra={"draft_id": draft_id, "payload_digest": view.payload_digest},
        )

    def status(self, draft_id: str | None = None) -> list[DraftView]:
        entries = self.verify()
        drafts = self._all_drafts(entries)
        if draft_id:
            if draft_id not in drafts:
                raise LedgerError(f"Unknown draft `{draft_id}`.")
            return [drafts[draft_id]]
        return [drafts[key] for key in drafts]

    def _require_draft(self, entries: Iterable[Mapping[str, Any]], draft_id: str) -> DraftView:
        drafts = self._all_drafts(entries)
        if draft_id not in drafts:
            raise LedgerError(f"Unknown draft `{draft_id}`.")
        return drafts[draft_id]

    def _draft_events(
        self, entries: Iterable[Mapping[str, Any]], draft_id: str
    ) -> list[Mapping[str, Any]]:
        return [entry for entry in entries if entry.get("draft_id") == draft_id]

    def _all_drafts(self, entries: Iterable[Mapping[str, Any]]) -> dict[str, DraftView]:
        drafts: dict[str, DraftView] = {}
        for entry in entries:
            event = entry.get("type")
            draft_id = entry.get("draft_id")
            if not draft_id:
                continue
            if event == "draft_staged":
                drafts[draft_id] = DraftView(
                    draft_id=draft_id,
                    status="staged",
                    actor=str(entry.get("actor") or ""),
                    action=str(entry.get("action") or ""),
                    payload=entry.get("payload"),
                    payload_digest=str(entry.get("payload_digest") or ""),
                    staged_at=str(entry.get("ts") or ""),
                )
            elif draft_id in drafts and event == "human_approved":
                drafts[draft_id].status = "approved"
                drafts[draft_id].approved_by = str(entry.get("actor") or "")
            elif draft_id in drafts and event == "human_rejected":
                drafts[draft_id].status = "rejected"
                drafts[draft_id].rejected_by = str(entry.get("actor") or "")
            elif draft_id in drafts and event == "executed":
                drafts[draft_id].status = "executed"
                drafts[draft_id].executed_by = str(entry.get("actor") or "")
        return drafts

    def _append(
        self,
        entries: list[dict[str, Any]],
        *,
        event_type: str,
        actor: str,
        actor_kind: str,
        extra: Mapping[str, Any],
    ) -> dict[str, Any]:
        prev = entries[-1]["entry_hash"] if entries else GENESIS_HASH
        entry = self._build_entry(
            seq=len(entries) + 1,
            event_type=event_type,
            actor=actor,
            actor_kind=actor_kind,
            prev_hash=prev,
            extra=extra,
        )
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(self._dump(entry) + "\n")
        return entry

    def _build_entry(
        self,
        *,
        seq: int,
        event_type: str,
        actor: str,
        actor_kind: str,
        prev_hash: str,
        extra: Mapping[str, Any],
    ) -> dict[str, Any]:
        entry: dict[str, Any] = {
            "seq": seq,
            "ts": utc_now(),
            "type": event_type,
            "actor": actor,
            "actor_kind": actor_kind,
            "prev_hash": prev_hash,
        }
        entry.update(extra)
        entry["entry_hash"] = entry_hash(entry)
        return entry

    @staticmethod
    def _dump(entry: Mapping[str, Any]) -> str:
        return json.dumps(entry, sort_keys=True, ensure_ascii=True)

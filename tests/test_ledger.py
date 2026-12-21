from __future__ import annotations

from pathlib import Path

import pytest

from grok_kit.ledger import ApprovalLedger, LedgerError


def test_init_and_verify(ledger_path: Path) -> None:
    ledger = ApprovalLedger(ledger_path)
    ledger.init()
    entries = ledger.verify()
    assert len(entries) == 1
    assert entries[0]["type"] == "ledger_initialized"


def test_init_twice_fails(ledger_path: Path) -> None:
    ledger = ApprovalLedger(ledger_path)
    ledger.init()
    with pytest.raises(LedgerError, match="already exists"):
        ledger.init()


def test_agent_can_stage_but_not_approve(ledger_path: Path) -> None:
    ledger = ApprovalLedger(ledger_path)
    ledger.init()
    ledger.stage(
        actor="ops-ledger",
        actor_kind="agent",
        action="external_send",
        payload={"subject": "hello"},
        draft_id="draft-1",
    )
    with pytest.raises(LedgerError, match="Only a human"):
        ledger.approve(draft_id="draft-1", approver="builder-code", actor_kind="agent")


def test_execute_locked_until_human_approval(ledger_path: Path) -> None:
    ledger = ApprovalLedger(ledger_path)
    ledger.init()
    ledger.stage(
        actor="ops-ledger",
        actor_kind="agent",
        action="external_send",
        payload={"subject": "hello"},
        draft_id="draft-1",
    )
    with pytest.raises(LedgerError, match="Execution is locked"):
        ledger.execute(draft_id="draft-1", actor="outreach-sender")

    ledger.approve(draft_id="draft-1", approver="human-operator")
    entry = ledger.execute(draft_id="draft-1", actor="outreach-sender")
    assert entry["type"] == "executed"
    view = ledger.status("draft-1")[0]
    assert view.status == "executed"
    assert view.approved_by == "human-operator"


def test_rejected_draft_cannot_execute(ledger_path: Path) -> None:
    ledger = ApprovalLedger(ledger_path)
    ledger.init()
    ledger.stage(
        actor="ops-ledger",
        actor_kind="agent",
        action="publish",
        payload={"text": "draft"},
        draft_id="draft-2",
    )
    ledger.reject(draft_id="draft-2", approver="human-operator", reason="tone")
    with pytest.raises(LedgerError, match="rejected"):
        ledger.execute(draft_id="draft-2", actor="social-publisher")
    with pytest.raises(LedgerError, match="rejected"):
        ledger.approve(draft_id="draft-2", approver="human-operator")


def test_duplicate_draft_id(ledger_path: Path) -> None:
    ledger = ApprovalLedger(ledger_path)
    ledger.init()
    ledger.stage(
        actor="ops-ledger",
        actor_kind="agent",
        action="external_send",
        payload={},
        draft_id="draft-1",
    )
    with pytest.raises(LedgerError, match="already exists"):
        ledger.stage(
            actor="ops-ledger",
            actor_kind="agent",
            action="external_send",
            payload={},
            draft_id="draft-1",
        )


def test_tamper_breaks_hash_chain(ledger_path: Path) -> None:
    ledger = ApprovalLedger(ledger_path)
    ledger.init()
    ledger.stage(
        actor="ops-ledger",
        actor_kind="agent",
        action="external_send",
        payload={"n": 1},
        draft_id="draft-1",
    )
    lines = ledger_path.read_text(encoding="utf-8").splitlines()
    lines[1] = lines[1].replace("external_send", "spend")
    ledger_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(LedgerError, match="hash"):
        ledger.verify()


def test_unknown_draft(ledger_path: Path) -> None:
    ledger = ApprovalLedger(ledger_path)
    ledger.init()
    with pytest.raises(LedgerError, match="Unknown draft"):
        ledger.status("missing")


def test_missing_ledger(tmp_path: Path) -> None:
    ledger = ApprovalLedger(tmp_path / "nope.jsonl")
    with pytest.raises(LedgerError, match="not found"):
        ledger.verify()


def test_double_execute_fails(ledger_path: Path) -> None:
    ledger = ApprovalLedger(ledger_path)
    ledger.init()
    ledger.stage(
        actor="ops-ledger",
        actor_kind="agent",
        action="spend",
        payload={"amount_role": "approved-purchase"},
        draft_id="draft-3",
    )
    ledger.approve(draft_id="draft-3", approver="human-operator")
    ledger.execute(draft_id="draft-3", actor="finance-spend")
    with pytest.raises(LedgerError, match="already been executed"):
        ledger.execute(draft_id="draft-3", actor="finance-spend")


def test_agent_cannot_reject(ledger_path: Path) -> None:
    ledger = ApprovalLedger(ledger_path)
    ledger.init()
    ledger.stage(
        actor="ops-ledger",
        actor_kind="agent",
        action="publish",
        payload={},
        draft_id="draft-4",
    )
    with pytest.raises(LedgerError, match="Only a human"):
        ledger.reject(
            draft_id="draft-4",
            approver="judge-adversarial",
            reason="no",
            actor_kind="agent",
        )

from __future__ import annotations

import json
from pathlib import Path

from grok_kit.cli import main
from grok_kit.constants import EXIT_BLOCKED, EXIT_FAIL, EXIT_OK, EXIT_USAGE


def test_cli_validate_roster_pass(roster_ok: Path, capsys) -> None:
    code = main(["validate-roster", str(roster_ok)])
    captured = capsys.readouterr()
    assert code == EXIT_OK
    assert "PASS" in captured.out


def test_cli_validate_roster_json(roster_ok: Path, capsys) -> None:
    code = main(["validate-roster", str(roster_ok), "--format", "json"])
    captured = capsys.readouterr()
    assert code == EXIT_OK
    payload = json.loads(captured.out)
    assert payload["ok"] is True
    assert payload["bot_count"] >= 15


def test_cli_validate_roster_fail(roster_unsafe: Path, capsys) -> None:
    code = main(["validate-roster", str(roster_unsafe)])
    captured = capsys.readouterr()
    assert code == EXIT_FAIL
    assert "FAIL" in captured.out


def test_cli_validate_roster_missing(tmp_path: Path, capsys) -> None:
    code = main(["validate-roster", str(tmp_path / "missing.yaml")])
    captured = capsys.readouterr()
    assert code == EXIT_USAGE
    assert "not found" in captured.err


def test_cli_strict_warnings(tmp_path: Path, roster_ok: Path, capsys) -> None:
    text = roster_ok.read_text(encoding="utf-8")
    noisy = tmp_path / "noisy.yaml"
    noisy.write_text(
        text.replace("      runs_per_week: 5", "      runs_per_week: 80", 1),
        encoding="utf-8",
    )
    assert main(["validate-roster", str(noisy)]) == EXIT_OK
    capsys.readouterr()
    assert main(["validate-roster", str(noisy), "--strict"]) == EXIT_FAIL


def test_cli_gate_check_pass(application_ok: Path, capsys) -> None:
    code = main(["gate-check", str(application_ok)])
    captured = capsys.readouterr()
    assert code == EXIT_OK
    assert "PASS" in captured.out


def test_cli_gate_check_json(application_ok: Path, capsys) -> None:
    code = main(["gate-check", str(application_ok), "--format", "json"])
    captured = capsys.readouterr()
    assert code == EXIT_OK
    payload = json.loads(captured.out)
    assert payload["verdict"] == "PASS"


def test_cli_gate_check_fix_first(application_fix_first: Path, capsys) -> None:
    code = main(["gate-check", str(application_fix_first)])
    captured = capsys.readouterr()
    assert code == EXIT_FAIL
    assert "FIX-FIRST" in captured.out


def test_cli_gate_check_blocked(application_blocked: Path, capsys) -> None:
    code = main(["gate-check", str(application_blocked)])
    captured = capsys.readouterr()
    assert code == EXIT_BLOCKED
    assert "BLOCKED" in captured.out


def test_cli_gate_check_custom_blocklist(application_ok: Path, examples_dir: Path, capsys) -> None:
    code = main(
        [
            "gate-check",
            str(application_ok),
            "--blocklist",
            str(examples_dir / "blocklist.txt"),
            "--limits",
            str(examples_dir / "field-limits.yaml"),
        ]
    )
    capsys.readouterr()
    assert code == EXIT_OK


def test_cli_gate_check_missing(tmp_path: Path, capsys) -> None:
    code = main(["gate-check", str(tmp_path / "missing.json")])
    captured = capsys.readouterr()
    assert code == EXIT_USAGE
    assert "not found" in captured.err


def test_cli_ledger_happy_path(ledger_path: Path, examples_dir: Path, capsys) -> None:
    path = str(ledger_path)
    assert main(["approval-ledger", "--path", path, "init"]) == EXIT_OK
    capsys.readouterr()
    payload = examples_dir / "sample-draft-payload.json"
    assert (
        main(
            [
                "approval-ledger",
                "--path",
                path,
                "stage",
                "--actor",
                "ops-ledger",
                "--action",
                "external_send",
                "--payload",
                f"@{payload}",
                "--draft-id",
                "draft-cli-1",
            ]
        )
        == EXIT_OK
    )
    capsys.readouterr()
    locked = main(
        [
            "approval-ledger",
            "--path",
            path,
            "execute",
            "--draft-id",
            "draft-cli-1",
            "--actor",
            "outreach-sender",
        ]
    )
    captured = capsys.readouterr()
    assert locked == EXIT_FAIL
    assert "locked" in captured.err.lower() or "not approved" in captured.err.lower()

    assert (
        main(
            [
                "approval-ledger",
                "--path",
                path,
                "approve",
                "--draft-id",
                "draft-cli-1",
                "--approver",
                "human-operator",
            ]
        )
        == EXIT_OK
    )
    capsys.readouterr()
    assert (
        main(
            [
                "approval-ledger",
                "--path",
                path,
                "execute",
                "--draft-id",
                "draft-cli-1",
                "--actor",
                "outreach-sender",
            ]
        )
        == EXIT_OK
    )
    capsys.readouterr()
    assert main(["approval-ledger", "--path", path, "verify"]) == EXIT_OK
    captured = capsys.readouterr()
    assert "hash chain intact" in captured.out
    assert main(["approval-ledger", "--path", path, "status", "--format", "json"]) == EXIT_OK
    captured = capsys.readouterr()
    drafts = json.loads(captured.out)
    assert drafts[0]["status"] == "executed"


def test_cli_agent_cannot_approve(ledger_path: Path, capsys) -> None:
    path = str(ledger_path)
    main(["approval-ledger", "--path", path, "init"])
    capsys.readouterr()
    main(
        [
            "approval-ledger",
            "--path",
            path,
            "stage",
            "--actor",
            "ops-ledger",
            "--action",
            "publish",
            "--payload",
            '{"text":"draft"}',
            "--draft-id",
            "draft-cli-2",
        ]
    )
    capsys.readouterr()
    code = main(
        [
            "approval-ledger",
            "--path",
            path,
            "approve",
            "--draft-id",
            "draft-cli-2",
            "--approver",
            "builder-code",
            "--kind",
            "agent",
        ]
    )
    captured = capsys.readouterr()
    assert code == EXIT_FAIL
    assert "human" in captured.err.lower()


def test_cli_ledger_reject(ledger_path: Path, capsys) -> None:
    path = str(ledger_path)
    main(["approval-ledger", "--path", path, "init"])
    main(
        [
            "approval-ledger",
            "--path",
            path,
            "stage",
            "--actor",
            "ops-ledger",
            "--action",
            "publish",
            "--payload",
            '{"text":"draft"}',
            "--draft-id",
            "draft-cli-3",
        ]
    )
    capsys.readouterr()
    code = main(
        [
            "approval-ledger",
            "--path",
            path,
            "reject",
            "--draft-id",
            "draft-cli-3",
            "--approver",
            "human-operator",
            "--reason",
            "needs sources",
        ]
    )
    capsys.readouterr()
    assert code == EXIT_OK
    status = main(
        ["approval-ledger", "--path", path, "status", "--draft-id", "draft-cli-3"]
    )
    captured = capsys.readouterr()
    assert status == EXIT_OK
    assert "rejected" in captured.out


def test_cli_help(capsys) -> None:
    try:
        main(["--help"])
    except SystemExit as exc:
        assert exc.code == 0
    captured = capsys.readouterr()
    assert "validate-roster" in captured.out
    assert "gate-check" in captured.out
    assert "approval-ledger" in captured.out

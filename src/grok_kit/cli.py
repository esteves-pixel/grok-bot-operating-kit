"""Command-line interface for grok-kit."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from grok_kit.constants import EXIT_BLOCKED, EXIT_FAIL, EXIT_OK, EXIT_USAGE
from grok_kit.gate import GateError, check_submission
from grok_kit.ledger import ApprovalLedger, LedgerError
from grok_kit.roster import RosterError, validate_roster

DEFAULT_LEDGER_PATH = Path(".grok-kit") / "approval-ledger.jsonl"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="grok-kit",
        description=(
            "Human-gated operating kit for multi-agent teams: roster validation, "
            "adversarial pre-flight checks, and an append-only approval ledger."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    roster = sub.add_parser(
        "validate-roster",
        help="Validate a multi-bot org YAML manifest.",
    )
    roster.add_argument("manifest", help="Path to the org manifest YAML.")
    roster.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Scorecard format (default: markdown).",
    )
    roster.add_argument(
        "--strict",
        action="store_true",
        help="Treat cost-risk warnings as failures.",
    )

    gate = sub.add_parser(
        "gate-check",
        help="Run the Application Adversarial Gate on a submission JSON file.",
    )
    gate.add_argument("submission", help="Path to the submission JSON.")
    gate.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Scorecard format (default: markdown).",
    )
    gate.add_argument(
        "--blocklist",
        help="Optional path to a newline-delimited forbidden-term list.",
    )
    gate.add_argument(
        "--limits",
        help="Optional JSON or YAML file of per-field character limits.",
    )
    gate.add_argument(
        "--check-urls",
        action="store_true",
        help="Check live HTTP(S) reachability of URLs in the submission.",
    )

    ledger = sub.add_parser(
        "approval-ledger",
        help="Append-only draft-and-approval ledger.",
    )
    ledger.add_argument(
        "--path",
        default=str(DEFAULT_LEDGER_PATH),
        help=f"Ledger JSONL path (default: {DEFAULT_LEDGER_PATH}).",
    )
    ledger_sub = ledger.add_subparsers(dest="ledger_command", required=True)

    init_cmd = ledger_sub.add_parser("init", help="Create a new empty ledger.")
    init_cmd.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace an existing ledger file.",
    )

    stage = ledger_sub.add_parser("stage", help="Stage a draft. Agents may do this.")
    stage.add_argument("--actor", required=True, help="Bot or human id staging the draft.")
    stage.add_argument(
        "--kind",
        default="agent",
        choices=("agent", "human"),
        help="Actor kind (default: agent).",
    )
    stage.add_argument("--action", required=True, help="Proposed action, e.g. external_send.")
    stage.add_argument(
        "--payload",
        required=True,
        help="JSON payload or @path to a JSON file.",
    )
    stage.add_argument("--draft-id", help="Optional stable draft id.")

    approve = ledger_sub.add_parser("approve", help="Record an explicit human approval.")
    approve.add_argument("--draft-id", required=True)
    approve.add_argument("--approver", required=True, help="Human operator id.")
    approve.add_argument(
        "--kind",
        default="human",
        choices=("agent", "human"),
        help="Must be human. Agents are rejected.",
    )

    reject = ledger_sub.add_parser("reject", help="Record an explicit human rejection.")
    reject.add_argument("--draft-id", required=True)
    reject.add_argument("--approver", required=True)
    reject.add_argument("--reason", required=True)
    reject.add_argument("--kind", default="human", choices=("agent", "human"))

    execute = ledger_sub.add_parser(
        "execute",
        help="Execute a draft. Fails unless a human approval record exists.",
    )
    execute.add_argument("--draft-id", required=True)
    execute.add_argument("--actor", required=True)
    execute.add_argument("--kind", default="agent", choices=("agent", "human"))

    status = ledger_sub.add_parser("status", help="Show draft status.")
    status.add_argument("--draft-id", help="Limit output to one draft.")
    status.add_argument("--format", choices=("markdown", "json"), default="markdown")

    verify = ledger_sub.add_parser("verify", help="Verify the hash chain.")
    verify.add_argument("--format", choices=("markdown", "json"), default="markdown")

    return parser


def _print(text: str) -> None:
    sys.stdout.write(text if text.endswith("\n") else text + "\n")


def _load_payload(raw: str) -> Any:
    if raw.startswith("@"):
        path = Path(raw[1:])
        if not path.is_file():
            raise LedgerError(f"Payload file not found: {path}")
        raw = path.read_text(encoding="utf-8")
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise LedgerError(f"Payload must be valid JSON: {exc}") from exc


def _cmd_validate_roster(args: argparse.Namespace) -> int:
    try:
        report = validate_roster(args.manifest)
    except RosterError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return EXIT_USAGE

    if args.format == "json":
        _print(json.dumps(report.to_dict(), indent=2))
    else:
        _print(report.to_markdown())

    if not report.ok:
        return EXIT_FAIL
    if args.strict and report.warnings:
        return EXIT_FAIL
    return EXIT_OK


def _cmd_gate_check(args: argparse.Namespace) -> int:
    try:
        result = check_submission(
            args.submission,
            blocklist_path=args.blocklist,
            limits_path=args.limits,
            check_urls=args.check_urls,
        )
    except GateError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return EXIT_USAGE

    if args.format == "json":
        _print(json.dumps(result.to_dict(), indent=2))
    else:
        _print(result.to_markdown())

    if result.verdict == "PASS":
        return EXIT_OK
    if result.verdict == "BLOCKED":
        return EXIT_BLOCKED
    return EXIT_FAIL


def _render_status(views: list[Any], fmt: str) -> str:
    payload = [view.to_dict() for view in views]
    if fmt == "json":
        return json.dumps(payload, indent=2)
    if not payload:
        return "No drafts staged.\n"
    lines = ["# Approval ledger", ""]
    for item in payload:
        lines.append(f"## `{item['draft_id']}` — {item['status']}")
        lines.append("")
        lines.append(f"- Action: `{item['action']}`")
        lines.append(f"- Staged by: `{item['actor']}` at {item['staged_at']}")
        if item.get("approved_by"):
            lines.append(f"- Approved by: `{item['approved_by']}`")
        if item.get("rejected_by"):
            lines.append(f"- Rejected by: `{item['rejected_by']}`")
        if item.get("executed_by"):
            lines.append(f"- Executed by: `{item['executed_by']}`")
        lines.append("")
    return "\n".join(lines)


def _cmd_ledger(args: argparse.Namespace) -> int:
    ledger = ApprovalLedger(args.path)
    try:
        if args.ledger_command == "init":
            entry = ledger.init(overwrite=args.overwrite)
            _print(json.dumps({"ok": True, "path": str(ledger.path), "entry": entry}, indent=2))
            return EXIT_OK

        if args.ledger_command == "stage":
            entry = ledger.stage(
                actor=args.actor,
                actor_kind=args.kind,
                action=args.action,
                payload=_load_payload(args.payload),
                draft_id=args.draft_id,
            )
            _print(json.dumps(entry, indent=2))
            return EXIT_OK

        if args.ledger_command == "approve":
            entry = ledger.approve(
                draft_id=args.draft_id,
                approver=args.approver,
                actor_kind=args.kind,
            )
            _print(json.dumps(entry, indent=2))
            return EXIT_OK

        if args.ledger_command == "reject":
            entry = ledger.reject(
                draft_id=args.draft_id,
                approver=args.approver,
                reason=args.reason,
                actor_kind=args.kind,
            )
            _print(json.dumps(entry, indent=2))
            return EXIT_OK

        if args.ledger_command == "execute":
            entry = ledger.execute(
                draft_id=args.draft_id,
                actor=args.actor,
                actor_kind=args.kind,
            )
            _print(json.dumps(entry, indent=2))
            return EXIT_OK

        if args.ledger_command == "status":
            views = ledger.status(args.draft_id)
            _print(_render_status(views, args.format))
            return EXIT_OK

        if args.ledger_command == "verify":
            entries = ledger.verify()
            if args.format == "json":
                _print(json.dumps({"ok": True, "entries": len(entries)}, indent=2))
            else:
                _print(f"Ledger verified: {len(entries)} append-only entries, hash chain intact.\n")
            return EXIT_OK
    except LedgerError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return EXIT_FAIL

    sys.stderr.write("error: unknown ledger command\n")
    return EXIT_USAGE


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.command == "validate-roster":
        return _cmd_validate_roster(args)
    if args.command == "gate-check":
        return _cmd_gate_check(args)
    if args.command == "approval-ledger":
        return _cmd_ledger(args)
    parser.error(f"unknown command {args.command}")
    return EXIT_USAGE


if __name__ == "__main__":
    raise SystemExit(main())

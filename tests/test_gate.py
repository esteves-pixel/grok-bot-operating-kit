from __future__ import annotations

import json
from pathlib import Path

import pytest

from grok_kit.gate import (
    GateError,
    check_submission,
    check_submission_data,
    default_url_checker,
    load_blocklist,
    load_json,
    load_limits,
)


def test_sample_application_passes(application_ok: Path) -> None:
    result = check_submission(application_ok)
    assert result.verdict == "PASS"
    assert result.findings == []


def test_fix_first_sample(application_fix_first: Path) -> None:
    result = check_submission(application_fix_first)
    assert result.verdict == "FIX-FIRST"
    codes = {item.code for item in result.findings}
    assert "unverified_placeholder" in codes


def test_blocked_sample(application_blocked: Path) -> None:
    result = check_submission(application_blocked)
    assert result.verdict == "BLOCKED"
    assert any(item.code == "forbidden_term" for item in result.findings)


def test_over_character_limit() -> None:
    submission = {
        "application_id": "limit-1",
        "title": "Short title",
        "fields": {"summary": {"value": "x" * 20, "max_chars": 10}},
    }
    result = check_submission_data(submission, blocklist=[])
    assert result.verdict == "FIX-FIRST"
    assert result.findings[0].code == "over_character_limit"


def test_empty_required_field_is_blocked() -> None:
    submission = {
        "application_id": "empty-1",
        "title": "Title",
        "fields": {"summary": {"value": "   ", "required": True}},
    }
    result = check_submission_data(submission, blocklist=[])
    assert result.verdict == "BLOCKED"
    assert result.findings[0].code == "empty_required_field"


def test_missing_application_id_is_blocked() -> None:
    result = check_submission_data({"title": "No id", "fields": {"summary": "ok"}}, blocklist=[])
    assert result.verdict == "BLOCKED"
    assert any(item.code == "missing_application_id" for item in result.findings)


def test_custom_blocklist(tmp_path: Path, application_ok: Path) -> None:
    blocklist = tmp_path / "block.txt"
    blocklist.write_text("workshop series\n", encoding="utf-8")
    result = check_submission(application_ok, blocklist_path=blocklist)
    assert result.verdict == "BLOCKED"


def test_placeholder_confirm_token() -> None:
    submission = {
        "application_id": "ph-1",
        "title": "Title",
        "fields": {"summary": "Need [CONFIRM] from the operator."},
    }
    result = check_submission_data(submission, blocklist=[])
    assert result.verdict == "FIX-FIRST"


def test_url_check_uses_injected_checker(application_ok: Path) -> None:
    def fake_checker(url: str) -> tuple[bool, str]:
        if "iana.org" in url:
            return False, "HTTP 404"
        return True, "HTTP 200"

    result = check_submission(application_ok, check_urls=True, url_checker=fake_checker)
    assert result.verdict == "FIX-FIRST"
    assert any(item.code == "unreachable_url" for item in result.findings)


def test_url_check_all_reachable(application_ok: Path) -> None:
    result = check_submission(
        application_ok,
        check_urls=True,
        url_checker=lambda url: (True, "HTTP 200"),
    )
    assert result.verdict == "PASS"
    assert result.checked_urls is True


def test_invalid_json_raises(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("{", encoding="utf-8")
    with pytest.raises(GateError, match="Invalid JSON"):
        load_json(path)


def test_missing_submission_raises(tmp_path: Path) -> None:
    with pytest.raises(GateError, match="not found"):
        load_json(tmp_path / "nope.json")


def test_load_default_blocklist() -> None:
    terms = load_blocklist()
    assert "CONFIDENTIAL" in terms
    assert all(not term.startswith("#") for term in terms)


def test_load_limits_yaml(examples_dir: Path) -> None:
    limits = load_limits(examples_dir / "field-limits.yaml")
    assert limits["summary"] == 500


def test_blocked_beats_fix_first() -> None:
    submission = {
        "application_id": "mix-1",
        "title": "Title",
        "fields": {"summary": "TODO and CONFIDENTIAL"},
    }
    result = check_submission_data(submission, blocklist=["CONFIDENTIAL"])
    assert result.verdict == "BLOCKED"


def test_default_url_checker_rejects_non_http() -> None:
    ok, detail = default_url_checker("ftp://example.com/file")
    assert ok is False
    assert "http" in detail.lower()


def test_markdown_and_json_scorecards(application_ok: Path) -> None:
    result = check_submission(application_ok)
    markdown = result.to_markdown()
    assert "PASS" in markdown
    payload = result.to_dict()
    assert payload["verdict"] == "PASS"
    json.dumps(payload)

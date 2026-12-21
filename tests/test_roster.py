from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from grok_kit.roster import (
    RosterError,
    estimate_runs_per_week,
    load_manifest,
    normalize_role,
    validate_roster,
    validate_roster_data,
)


def test_sample_roster_passes(roster_ok: Path) -> None:
    report = validate_roster(roster_ok)
    assert report.ok is True
    assert report.bot_count >= 15
    assert set(report.roles_present) >= {"scout", "builder", "red-team-judge", "ops"}
    assert report.errors == []


def test_unsafe_roster_fails(roster_unsafe: Path) -> None:
    report = validate_roster(roster_unsafe)
    assert report.ok is False
    codes = {item.code for item in report.findings}
    assert "role_separation" in codes
    assert "missing_human_approval" in codes
    assert "judge_cannot_send_or_spend" in codes
    assert "high_frequency_schedule" in codes


def test_missing_manifest_raises(tmp_path: Path) -> None:
    with pytest.raises(RosterError, match="not found"):
        load_manifest(tmp_path / "missing.yaml")


def test_invalid_yaml_raises(tmp_path: Path) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text("bots: [\n", encoding="utf-8")
    with pytest.raises(RosterError, match="Invalid YAML"):
        load_manifest(path)


def test_root_must_be_mapping(tmp_path: Path) -> None:
    path = tmp_path / "list.yaml"
    path.write_text("- just a list\n", encoding="utf-8")
    with pytest.raises(RosterError, match="mapping"):
        load_manifest(path)


def test_missing_bots_is_error() -> None:
    report = validate_roster_data({"organization": {"name": "Empty"}})
    assert report.ok is False
    assert report.findings[0].code == "missing_bots"


def test_role_aliases() -> None:
    assert normalize_role("Red Team Judge") == "red-team-judge"
    assert normalize_role("red_team_judge") == "red-team-judge"
    assert normalize_role("operations") == "ops"


def test_send_without_approval_is_error() -> None:
    manifest = _minimal_roster()
    manifest["bots"].append(
        {
            "id": "sender",
            "role": "ops",
            "capabilities": ["external_send"],
            "human_approval": False,
        }
    )
    report = validate_roster_data(manifest)
    assert report.ok is False
    assert any(item.code == "missing_human_approval" for item in report.errors)


def test_send_with_approval_is_ok() -> None:
    manifest = _minimal_roster()
    manifest["bots"].append(
        {
            "id": "sender",
            "role": "ops",
            "capabilities": ["external_send"],
            "human_approval": True,
        }
    )
    report = validate_roster_data(manifest)
    assert report.ok is True


def test_missing_required_role() -> None:
    manifest = _minimal_roster()
    manifest["bots"] = [bot for bot in manifest["bots"] if bot["role"] != "scout"]
    report = validate_roster_data(manifest)
    assert any(item.code == "missing_required_role" for item in report.errors)


def test_duplicate_bot_id() -> None:
    manifest = _minimal_roster()
    manifest["bots"].append(dict(manifest["bots"][0]))
    report = validate_roster_data(manifest)
    assert any(item.code == "duplicate_bot_id" for item in report.errors)


def test_high_frequency_is_warning_not_error() -> None:
    manifest = _minimal_roster()
    manifest["bots"][0]["schedule"] = {"kind": "polling", "runs_per_week": 80}
    report = validate_roster_data(manifest)
    assert report.ok is True
    assert any(item.code == "high_frequency_schedule" for item in report.warnings)


def test_interval_estimates_weekly_runs() -> None:
    runs = estimate_runs_per_week({"interval_minutes": 5})
    assert runs is not None
    assert runs > 2000


def test_custom_cost_policy() -> None:
    manifest = _minimal_roster()
    manifest["cost_policy"] = {"max_runs_per_week": 3}
    manifest["bots"][0]["schedule"] = {"runs_per_week": 5}
    report = validate_roster_data(manifest)
    assert any(item.code == "high_frequency_schedule" for item in report.warnings)


def test_judge_cannot_hold_spend() -> None:
    manifest = _minimal_roster()
    for bot in manifest["bots"]:
        if bot["role"] == "red-team-judge":
            bot["capabilities"] = ["review", "spend"]
            bot["human_approval"] = True
    report = validate_roster_data(manifest)
    assert any(item.code == "judge_cannot_send_or_spend" for item in report.errors)


def test_unbounded_polling_warns() -> None:
    manifest = _minimal_roster()
    manifest["bots"][0]["schedule"] = {"kind": "polling"}
    report = validate_roster_data(manifest)
    assert any(item.code == "unbounded_polling" for item in report.warnings)


def _minimal_roster() -> dict:
    return {
        "organization": {"name": "Minimal Org"},
        "bots": [
            {"id": "s1", "role": "scout", "capabilities": ["research"]},
            {"id": "b1", "role": "builder", "capabilities": ["draft"]},
            {"id": "j1", "role": "red-team-judge", "capabilities": ["review"]},
            {"id": "o1", "role": "ops", "capabilities": ["draft"]},
        ],
    }


def test_minimal_roster_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "org.yaml"
    path.write_text(yaml.safe_dump(_minimal_roster()), encoding="utf-8")
    report = validate_roster(path)
    assert report.ok is True

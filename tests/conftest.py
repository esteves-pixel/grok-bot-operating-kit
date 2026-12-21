from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


@pytest.fixture
def examples_dir() -> Path:
    return EXAMPLES


@pytest.fixture
def roster_ok() -> Path:
    return EXAMPLES / "multi-bot-org.yaml"


@pytest.fixture
def roster_unsafe() -> Path:
    return EXAMPLES / "multi-bot-org-unsafe.yaml"


@pytest.fixture
def application_ok() -> Path:
    return EXAMPLES / "sample-application.json"


@pytest.fixture
def application_fix_first() -> Path:
    return EXAMPLES / "sample-application-fix-first.json"


@pytest.fixture
def application_blocked() -> Path:
    return EXAMPLES / "sample-application-blocked.json"


@pytest.fixture
def ledger_path(tmp_path: Path) -> Path:
    return tmp_path / "approval-ledger.jsonl"

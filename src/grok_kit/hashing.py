"""Canonical hashing helpers for the append-only approval ledger."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Mapping


def canonical_json(value: Any) -> str:
    """Serialize *value* with sorted keys so hashes are stable."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def payload_hash(payload: Any) -> str:
    return sha256_hex(canonical_json(payload))


def entry_hash(entry: Mapping[str, Any]) -> str:
    """Hash a ledger entry, excluding the `entry_hash` field itself."""
    body = {key: value for key, value in entry.items() if key != "entry_hash"}
    return sha256_hex(canonical_json(body))

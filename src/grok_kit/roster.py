"""Validate a multi-bot organization manifest."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping

import yaml

from grok_kit.constants import (
    DEFAULT_MAX_RUNS_PER_WEEK,
    GATED_CAPABILITIES,
    POLL_KINDS,
    REQUIRED_ROLES,
    ROLE_ALIASES,
)


class RosterError(ValueError):
    """Raised when a roster file cannot be parsed."""


@dataclass
class Finding:
    severity: str  # error | warning
    code: str
    message: str
    bot_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
        }
        if self.bot_id:
            payload["bot_id"] = self.bot_id
        return payload


@dataclass
class RosterReport:
    ok: bool
    organization: str
    bot_count: int
    roles_present: list[str]
    findings: list[Finding] = field(default_factory=list)

    @property
    def errors(self) -> list[Finding]:
        return [item for item in self.findings if item.severity == "error"]

    @property
    def warnings(self) -> list[Finding]:
        return [item for item in self.findings if item.severity == "warning"]

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "organization": self.organization,
            "bot_count": self.bot_count,
            "roles_present": self.roles_present,
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
            "findings": [item.to_dict() for item in self.findings],
        }

    def to_markdown(self) -> str:
        status = "PASS" if self.ok else "FAIL"
        lines = [
            f"# Roster validation: {status}",
            "",
            f"- Organization: `{self.organization or 'unknown'}`",
            f"- Bots: {self.bot_count}",
            f"- Roles present: {', '.join(self.roles_present) or 'none'}",
            f"- Errors: {len(self.errors)}",
            f"- Warnings: {len(self.warnings)}",
            "",
        ]
        if not self.findings:
            lines.append("No findings. Role separation, approval gates, and cost policy look sound.")
            return "\n".join(lines) + "\n"

        lines.append("## Findings")
        lines.append("")
        for item in self.findings:
            target = f" (`{item.bot_id}`)" if item.bot_id else ""
            lines.append(f"- **{item.severity.upper()}** `{item.code}`{target}: {item.message}")
        lines.append("")
        return "\n".join(lines)


def load_manifest(path: str | Path) -> dict[str, Any]:
    manifest_path = Path(path)
    if not manifest_path.is_file():
        raise RosterError(f"Manifest not found: {manifest_path}")
    try:
        raw = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise RosterError(f"Invalid YAML in {manifest_path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise RosterError("Manifest root must be a mapping.")
    return raw


def normalize_role(value: Any) -> str | None:
    if value is None:
        return None
    key = str(value).strip().lower().replace("_", "-")
    key = " ".join(key.split())
    if key in ROLE_ALIASES:
        return ROLE_ALIASES[key]
    dashed = key.replace(" ", "-")
    return ROLE_ALIASES.get(dashed)


def normalize_capability(value: Any) -> str:
    return str(value).strip().lower().replace("-", "_").replace(" ", "_")


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


def _gated_set(manifest: Mapping[str, Any]) -> set[str]:
    extra = manifest.get("gated_capabilities") or []
    gated = set(GATED_CAPABILITIES)
    for item in _as_list(extra):
        gated.add(normalize_capability(item))
    return gated


def _max_runs(manifest: Mapping[str, Any]) -> int:
    policy = manifest.get("cost_policy") or {}
    if isinstance(policy, Mapping) and policy.get("max_runs_per_week") is not None:
        try:
            return int(policy["max_runs_per_week"])
        except (TypeError, ValueError) as exc:
            raise RosterError("cost_policy.max_runs_per_week must be an integer.") from exc
    return DEFAULT_MAX_RUNS_PER_WEEK


def estimate_runs_per_week(schedule: Mapping[str, Any] | None) -> float | None:
    """Return estimated weekly runs from an explicit count or an interval."""
    if not schedule:
        return None
    if schedule.get("runs_per_week") is not None:
        try:
            return float(schedule["runs_per_week"])
        except (TypeError, ValueError):
            return None
    interval = schedule.get("interval_minutes")
    if interval is None:
        return None
    try:
        minutes = float(interval)
    except (TypeError, ValueError):
        return None
    if minutes <= 0:
        return None
    return (7 * 24 * 60) / minutes


def _bot_roles(bot: Mapping[str, Any]) -> list[str]:
    roles: list[str] = []
    for raw in _as_list(bot.get("role")) + _as_list(bot.get("roles")):
        normalized = normalize_role(raw)
        if normalized:
            roles.append(normalized)
        elif raw:
            roles.append(str(raw).strip().lower())
    # Preserve order, drop duplicates.
    seen: set[str] = set()
    unique: list[str] = []
    for role in roles:
        if role not in seen:
            seen.add(role)
            unique.append(role)
    return unique


def validate_roster_data(manifest: Mapping[str, Any]) -> RosterReport:
    findings: list[Finding] = []
    organization = ""
    org = manifest.get("organization") or manifest.get("org") or {}
    if isinstance(org, Mapping):
        organization = str(org.get("name") or "")
    elif isinstance(org, str):
        organization = org

    bots = manifest.get("bots")
    if not isinstance(bots, list) or not bots:
        findings.append(
            Finding("error", "missing_bots", "Manifest must include a non-empty `bots` list.")
        )
        return RosterReport(False, organization, 0, [], findings)

    gated = _gated_set(manifest)
    try:
        max_runs = _max_runs(manifest)
    except RosterError as exc:
        findings.append(Finding("error", "invalid_cost_policy", str(exc)))
        max_runs = DEFAULT_MAX_RUNS_PER_WEEK

    required = [
        normalize_role(role) or str(role)
        for role in _as_list(manifest.get("required_roles") or list(REQUIRED_ROLES))
    ]

    seen_ids: set[str] = set()
    roles_present: set[str] = set()
    core_role_holders: dict[str, list[str]] = {role: [] for role in REQUIRED_ROLES}

    for index, bot in enumerate(bots):
        if not isinstance(bot, Mapping):
            findings.append(
                Finding("error", "invalid_bot", f"Bot entry at index {index} must be a mapping.")
            )
            continue

        bot_id = str(bot.get("id") or "").strip()
        if not bot_id:
            findings.append(
                Finding("error", "missing_bot_id", f"Bot entry at index {index} is missing `id`.")
            )
            bot_id = f"index-{index}"
        elif bot_id in seen_ids:
            findings.append(
                Finding("error", "duplicate_bot_id", f"Duplicate bot id `{bot_id}`.", bot_id)
            )
        else:
            seen_ids.add(bot_id)

        roles = _bot_roles(bot)
        if not roles:
            findings.append(
                Finding("error", "missing_role", "Bot is missing a `role`.", bot_id)
            )

        core_roles = [role for role in roles if role in REQUIRED_ROLES]
        if len(core_roles) > 1:
            findings.append(
                Finding(
                    "error",
                    "role_separation",
                    "A single bot cannot hold more than one core role "
                    f"({', '.join(core_roles)}). Split scout, builder, red-team judge, and ops.",
                    bot_id,
                )
            )

        for role in roles:
            roles_present.add(role)
            if role in core_role_holders:
                core_role_holders[role].append(bot_id)

        capabilities = [normalize_capability(item) for item in _as_list(bot.get("capabilities"))]
        gated_caps = [cap for cap in capabilities if cap in gated]
        approved = _truthy(bot.get("human_approval"))

        if gated_caps and not approved:
            findings.append(
                Finding(
                    "error",
                    "missing_human_approval",
                    "External-send or spend capabilities require `human_approval: true` "
                    f"({', '.join(gated_caps)}).",
                    bot_id,
                )
            )

        if "red-team-judge" in roles and gated_caps:
            findings.append(
                Finding(
                    "error",
                    "judge_cannot_send_or_spend",
                    "The red-team judge reviews work and must not hold send or spend capabilities.",
                    bot_id,
                )
            )

        schedule = bot.get("schedule")
        if schedule is not None and not isinstance(schedule, Mapping):
            findings.append(
                Finding("error", "invalid_schedule", "`schedule` must be a mapping.", bot_id)
            )
            schedule = None

        runs = estimate_runs_per_week(schedule if isinstance(schedule, Mapping) else None)
        kind = ""
        if isinstance(schedule, Mapping):
            kind = str(schedule.get("kind") or "").strip().lower()
            if schedule.get("runs_per_week") is not None and runs is None:
                findings.append(
                    Finding(
                        "error",
                        "invalid_runs_per_week",
                        "`schedule.runs_per_week` must be numeric.",
                        bot_id,
                    )
                )

        if runs is not None and runs > max_runs:
            poll_note = " Polling routines are a common source of weekly usage burn." if kind in POLL_KINDS else ""
            findings.append(
                Finding(
                    "warning",
                    "high_frequency_schedule",
                    f"Estimated {runs:.1f} runs/week exceeds the cost guardrail of {max_runs}."
                    f"{poll_note}",
                    bot_id,
                )
            )
        elif kind in POLL_KINDS and runs is None:
            findings.append(
                Finding(
                    "warning",
                    "unbounded_polling",
                    "Polling schedule has no `runs_per_week` or `interval_minutes`; treat as a cost risk.",
                    bot_id,
                )
            )

        if isinstance(schedule, Mapping) and kind in POLL_KINDS:
            interval = schedule.get("interval_minutes")
            try:
                if interval is not None and float(interval) <= 15:
                    findings.append(
                        Finding(
                            "warning",
                            "tight_polling_interval",
                            f"Polling every {interval} minutes is a 24/7 usage risk; prefer event-driven wakes.",
                            bot_id,
                        )
                    )
            except (TypeError, ValueError):
                findings.append(
                    Finding(
                        "error",
                        "invalid_interval",
                        "`schedule.interval_minutes` must be numeric.",
                        bot_id,
                    )
                )

    for role in required:
        if role not in roles_present:
            findings.append(
                Finding(
                    "error",
                    "missing_required_role",
                    f"Roster is missing required role `{role}`.",
                )
            )

    # Role separation across the org: each core role should have a dedicated holder.
    holders = [tuple(core_role_holders[role]) for role in REQUIRED_ROLES]
    if all(holders) and len({holder[0] for holder in holders if len(holder) == 1}) == 1:
        only = holders[0][0]
        if all(holder == (only,) for holder in holders):
            findings.append(
                Finding(
                    "error",
                    "role_separation",
                    "Scout, builder, red-team judge, and ops all resolve to the same bot.",
                    only,
                )
            )

    errors = [item for item in findings if item.severity == "error"]
    return RosterReport(
        ok=not errors,
        organization=organization,
        bot_count=len(bots),
        roles_present=sorted(roles_present),
        findings=findings,
    )


def validate_roster(path: str | Path) -> RosterReport:
    return validate_roster_data(load_manifest(path))


def iter_bot_ids(manifest: Mapping[str, Any]) -> Iterable[str]:
    for bot in manifest.get("bots") or []:
        if isinstance(bot, Mapping) and bot.get("id"):
            yield str(bot["id"])

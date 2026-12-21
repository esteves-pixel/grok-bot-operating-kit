"""Application Adversarial Gate: automated pre-flight checker."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

import yaml

from grok_kit.constants import DEFAULT_FIELD_LIMITS, PLACEHOLDER_PATTERNS

UrlChecker = Callable[[str], tuple[bool, str]]

PACKAGE_DATA = Path(__file__).resolve().parent / "data"
DEFAULT_BLOCKLIST_PATH = PACKAGE_DATA / "default-blocklist.txt"


class GateError(ValueError):
    """Raised when a submission or policy file cannot be loaded."""


@dataclass
class GateFinding:
    severity: str  # blocked | fix_first | info
    code: str
    message: str
    field: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
        }
        if self.field:
            payload["field"] = self.field
        return payload


@dataclass
class GateResult:
    verdict: str  # PASS | FIX-FIRST | BLOCKED
    application_id: str
    title: str
    findings: list[GateFinding] = field(default_factory=list)
    checked_urls: bool = False

    @property
    def ok(self) -> bool:
        return self.verdict == "PASS"

    def to_dict(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict,
            "ok": self.ok,
            "application_id": self.application_id,
            "title": self.title,
            "checked_urls": self.checked_urls,
            "finding_count": len(self.findings),
            "findings": [item.to_dict() for item in self.findings],
        }

    def to_markdown(self) -> str:
        lines = [
            f"# Application Adversarial Gate: {self.verdict}",
            "",
            f"- Application: `{self.application_id or 'unknown'}`",
            f"- Title: {self.title or '(untitled)'}",
            f"- URL checks: {'on' if self.checked_urls else 'off'}",
            f"- Findings: {len(self.findings)}",
            "",
        ]
        if not self.findings:
            lines.append("All pre-flight checks passed. A human still owns the final send decision.")
            return "\n".join(lines) + "\n"

        lines.append("## Findings")
        lines.append("")
        for item in self.findings:
            target = f" (`{item.field}`)" if item.field else ""
            lines.append(f"- **{item.severity.upper()}** `{item.code}`{target}: {item.message}")
        lines.append("")
        if self.verdict == "BLOCKED":
            lines.append("Do not submit. Remove confidential terms or restore required fields first.")
        elif self.verdict == "FIX-FIRST":
            lines.append("Fix the listed issues, then re-run the gate before asking for human approval.")
        lines.append("")
        return "\n".join(lines)


def load_json(path: str | Path) -> dict[str, Any]:
    file_path = Path(path)
    if not file_path.is_file():
        raise GateError(f"File not found: {file_path}")
    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise GateError(f"Invalid JSON in {file_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise GateError("Submission root must be a JSON object.")
    return data


def load_blocklist(path: str | Path | None = None) -> list[str]:
    blocklist_path = Path(path) if path else DEFAULT_BLOCKLIST_PATH
    if not blocklist_path.is_file():
        raise GateError(f"Blocklist not found: {blocklist_path}")
    terms: list[str] = []
    for raw in blocklist_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        terms.append(line)
    return terms


def load_limits(path: str | Path | None = None) -> dict[str, int]:
    limits = dict(DEFAULT_FIELD_LIMITS)
    if path is None:
        return limits
    file_path = Path(path)
    if not file_path.is_file():
        raise GateError(f"Limits file not found: {file_path}")
    text = file_path.read_text(encoding="utf-8")
    try:
        if file_path.suffix.lower() in {".yaml", ".yml"}:
            data = yaml.safe_load(text)
        else:
            data = json.loads(text)
    except (yaml.YAMLError, json.JSONDecodeError) as exc:
        raise GateError(f"Invalid limits file {file_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise GateError("Limits file must be a mapping of field name to max characters.")
    source = data.get("limits") if isinstance(data.get("limits"), dict) else data
    for key, value in source.items():
        try:
            limits[str(key)] = int(value)
        except (TypeError, ValueError) as exc:
            raise GateError(f"Limit for `{key}` must be an integer.") from exc
    return limits


def _field_entries(submission: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """Normalize fields into {name: {value, max_chars?, required?}}."""
    fields: dict[str, dict[str, Any]] = {}
    raw_fields = submission.get("fields") or {}
    if not isinstance(raw_fields, Mapping):
        raise GateError("`fields` must be an object.")

    for name, raw in raw_fields.items():
        if isinstance(raw, Mapping):
            fields[str(name)] = {
                "value": "" if raw.get("value") is None else str(raw.get("value")),
                "max_chars": raw.get("max_chars"),
                "required": bool(raw.get("required", True)),
            }
        else:
            fields[str(name)] = {
                "value": "" if raw is None else str(raw),
                "max_chars": None,
                "required": True,
            }

    title = submission.get("title")
    if title is not None and "title" not in fields:
        fields["title"] = {"value": str(title), "max_chars": None, "required": True}
    return fields


def _collect_urls(submission: Mapping[str, Any], fields: Mapping[str, Mapping[str, Any]]) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    raw_urls = submission.get("urls") or []
    if isinstance(raw_urls, list):
        for index, item in enumerate(raw_urls):
            if isinstance(item, Mapping):
                url = str(item.get("url") or "").strip()
                label = str(item.get("label") or f"urls[{index}]")
            else:
                url = str(item).strip()
                label = f"urls[{index}]"
            if url:
                found.append((label, url))

    url_re = re.compile(r"https?://[^\s)>\]]+", re.IGNORECASE)
    for name, meta in fields.items():
        for match in url_re.findall(meta.get("value") or ""):
            found.append((name, match.rstrip(".,;")))
    # Deduplicate while preserving order.
    seen: set[tuple[str, str]] = set()
    unique: list[tuple[str, str]] = []
    for item in found:
        if item not in seen:
            seen.add(item)
            unique.append(item)
    return unique


def default_url_checker(url: str, timeout: float = 5.0) -> tuple[bool, str]:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False, "URL must be an absolute http(s) address."
    request = Request(url, method="HEAD", headers={"User-Agent": "grok-kit-gate/0.1"})
    try:
        with urlopen(request, timeout=timeout) as response:
            status = getattr(response, "status", None) or response.getcode()
            if 200 <= int(status) < 400:
                return True, f"HTTP {status}"
            return False, f"HTTP {status}"
    except HTTPError as exc:
        if exc.code in {405, 403, 400}:
            # Some hosts reject HEAD; retry with GET.
            get_request = Request(url, method="GET", headers={"User-Agent": "grok-kit-gate/0.1"})
            try:
                with urlopen(get_request, timeout=timeout) as response:
                    status = getattr(response, "status", None) or response.getcode()
                    if 200 <= int(status) < 400:
                        return True, f"HTTP {status}"
                    return False, f"HTTP {status}"
            except (HTTPError, URLError, TimeoutError, ValueError) as get_exc:
                return False, str(get_exc)
        return False, f"HTTP {exc.code}"
    except (URLError, TimeoutError, ValueError) as exc:
        return False, str(exc)


def _compile_placeholders() -> list[re.Pattern[str]]:
    return [re.compile(pattern, re.IGNORECASE) for pattern in PLACEHOLDER_PATTERNS]


def check_submission_data(
    submission: Mapping[str, Any],
    *,
    blocklist: Iterable[str] | None = None,
    limits: Mapping[str, int] | None = None,
    check_urls: bool = False,
    url_checker: UrlChecker | None = None,
) -> GateResult:
    findings: list[GateFinding] = []
    application_id = str(submission.get("application_id") or submission.get("id") or "")
    title = str(submission.get("title") or "")

    if not application_id:
        findings.append(
            GateFinding("blocked", "missing_application_id", "Submission is missing `application_id`.")
        )

    try:
        fields = _field_entries(submission)
    except GateError as exc:
        findings.append(GateFinding("blocked", "invalid_fields", str(exc)))
        return GateResult("BLOCKED", application_id, title, findings, check_urls)

    if not fields:
        findings.append(GateFinding("blocked", "missing_fields", "Submission has no fields to review."))

    effective_limits = dict(DEFAULT_FIELD_LIMITS)
    if limits:
        effective_limits.update({str(key): int(value) for key, value in limits.items()})
    submission_limits = submission.get("limits") or {}
    if isinstance(submission_limits, Mapping):
        for key, value in submission_limits.items():
            try:
                effective_limits[str(key)] = int(value)
            except (TypeError, ValueError):
                findings.append(
                    GateFinding(
                        "fix_first",
                        "invalid_limit",
                        f"Limit for `{key}` must be an integer.",
                        str(key),
                    )
                )

    terms = [term for term in (blocklist if blocklist is not None else load_blocklist()) if term]
    placeholder_res = _compile_placeholders()

    for name, meta in fields.items():
        value = meta.get("value") or ""
        required = bool(meta.get("required", True))
        if required and not value.strip():
            findings.append(
                GateFinding("blocked", "empty_required_field", "Required field is empty.", name)
            )
            continue

        max_chars = meta.get("max_chars")
        if max_chars is None:
            max_chars = effective_limits.get(name)
        if max_chars is not None:
            try:
                limit = int(max_chars)
            except (TypeError, ValueError):
                findings.append(
                    GateFinding("fix_first", "invalid_limit", "`max_chars` must be an integer.", name)
                )
                limit = None
            if limit is not None and len(value) > limit:
                findings.append(
                    GateFinding(
                        "fix_first",
                        "over_character_limit",
                        f"{len(value)} characters exceeds the {limit}-character limit.",
                        name,
                    )
                )

        lowered = value.lower()
        for term in terms:
            if term.lower() in lowered:
                findings.append(
                    GateFinding(
                        "blocked",
                        "forbidden_term",
                        f"Forbidden or confidential term detected: `{term}`.",
                        name,
                    )
                )

        for pattern in placeholder_res:
            match = pattern.search(value)
            if match:
                findings.append(
                    GateFinding(
                        "fix_first",
                        "unverified_placeholder",
                        f"Unverified placeholder `{match.group(0)}` must be resolved before submission.",
                        name,
                    )
                )
                break

    urls = _collect_urls(submission, fields)
    checker = url_checker or default_url_checker
    if check_urls:
        if not urls:
            findings.append(
                GateFinding("info", "no_urls", "No URLs were present to check.")
            )
        for label, url in urls:
            reachable, detail = checker(url)
            if not reachable:
                findings.append(
                    GateFinding(
                        "fix_first",
                        "unreachable_url",
                        f"{url} is not reachable ({detail}).",
                        label,
                    )
                )

    blocked = any(item.severity == "blocked" for item in findings)
    fix_first = any(item.severity == "fix_first" for item in findings)
    if blocked:
        verdict = "BLOCKED"
    elif fix_first:
        verdict = "FIX-FIRST"
    else:
        verdict = "PASS"

    # Info findings do not change PASS.
    visible = [item for item in findings if item.severity != "info" or verdict != "PASS"]
    if verdict == "PASS":
        visible = [item for item in findings if item.severity != "info"]

    return GateResult(verdict, application_id, title, visible, check_urls)


def check_submission(
    path: str | Path,
    *,
    blocklist_path: str | Path | None = None,
    limits_path: str | Path | None = None,
    check_urls: bool = False,
    url_checker: UrlChecker | None = None,
) -> GateResult:
    submission = load_json(path)
    blocklist = load_blocklist(blocklist_path) if blocklist_path else load_blocklist()
    limits = load_limits(limits_path)
    return check_submission_data(
        submission,
        blocklist=blocklist,
        limits=limits,
        check_urls=check_urls,
        url_checker=url_checker,
    )

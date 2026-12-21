"""Shared policy constants for roster validation and the adversarial gate."""

from __future__ import annotations

REQUIRED_ROLES = ("scout", "builder", "red-team-judge", "ops")

ROLE_ALIASES = {
    "scout": "scout",
    "research": "scout",
    "researcher": "scout",
    "builder": "builder",
    "implementer": "builder",
    "engineer": "builder",
    "red-team-judge": "red-team-judge",
    "red_team_judge": "red-team-judge",
    "red-team judge": "red-team-judge",
    "red team judge": "red-team-judge",
    "redteam-judge": "red-team-judge",
    "judge": "red-team-judge",
    "reviewer": "red-team-judge",
    "ops": "ops",
    "operations": "ops",
    "operator": "ops",
}

# Capabilities that can send, publish, or spend outside the local workspace.
GATED_CAPABILITIES = frozenset(
    {
        "external_send",
        "send",
        "email_send",
        "sms",
        "sms_send",
        "post",
        "social_post",
        "publish",
        "publish_social",
        "webhook_outbound",
        "outbound_webhook",
        "spend",
        "pay",
        "payment",
        "purchase",
        "transfer",
        "budget_change",
        "unpause_campaign",
        "create_campaign",
    }
)

POLL_KINDS = frozenset({"poll", "polling", "interval", "heartbeat"})

DEFAULT_MAX_RUNS_PER_WEEK = 50

PLACEHOLDER_PATTERNS = (
    r"\[CONFIRM\]",
    r"\[CONFIRM[^\]]*\]",
    r"\bTBD\b",
    r"\bTODO\b",
    r"\bFIXME\b",
    r"\bXXX\b",
    r"\[INSERT[^\]]*\]",
    r"\?\?\?",
    r"<PLACEHOLDER>",
    r"LOREM IPSUM",
)

DEFAULT_FIELD_LIMITS = {
    "title": 120,
    "applicant_name": 80,
    "summary": 500,
    "problem": 1200,
    "approach": 1500,
    "impact": 800,
    "budget_narrative": 800,
    "timeline": 600,
    "team": 600,
}

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_BLOCKED = 2
EXIT_USAGE = 3

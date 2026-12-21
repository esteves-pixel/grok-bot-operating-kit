"""Human-gated multi-agent operating kit for Grok Bot and Grok Build."""

from grok_kit.gate import GateResult, check_submission
from grok_kit.ledger import ApprovalLedger, LedgerError
from grok_kit.roster import RosterReport, validate_roster

__version__ = "0.1.0"

__all__ = [
    "ApprovalLedger",
    "GateResult",
    "LedgerError",
    "RosterReport",
    "check_submission",
    "validate_roster",
    "__version__",
]

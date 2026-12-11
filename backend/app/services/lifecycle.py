"""Incident lifecycle rules (spec §9, §21).

One place defines which status changes are legal. Humans still make every decision;
this module only rejects impossible jumps (e.g. ``new`` -> ``closed`` without review)
and makes reopening an explicit, recorded transition rather than a silent edit.
"""
from __future__ import annotations

STATUSES: frozenset[str] = frozenset(
    {"new", "triage", "needs_verification", "confirmed", "monitoring", "referred", "closed", "rejected"}
)

# status -> statuses an operator may move it to. Closed/rejected can only be reopened to
# ``triage`` so that the incident goes through review again; history is never deleted.
ALLOWED: dict[str, frozenset[str]] = {
    "new": frozenset({"triage", "needs_verification", "confirmed", "monitoring", "rejected"}),
    "triage": frozenset({"needs_verification", "confirmed", "monitoring", "referred", "closed", "rejected"}),
    "needs_verification": frozenset({"triage", "confirmed", "monitoring", "rejected"}),
    "confirmed": frozenset({"triage", "monitoring", "referred", "closed"}),
    "monitoring": frozenset({"triage", "confirmed", "referred", "closed"}),
    "referred": frozenset({"triage", "confirmed", "monitoring", "closed"}),
    "closed": frozenset({"triage"}),
    "rejected": frozenset({"triage"}),
}

REOPEN_FROM: frozenset[str] = frozenset({"closed", "rejected"})


def allowed_next(current: str) -> list[str]:
    """Sorted list of legal next statuses (empty for unknown current status)."""
    return sorted(ALLOWED.get(current, frozenset()))


def check_transition(current: str, target: str) -> str | None:
    """Return None if the move is legal, otherwise a human-readable reason."""
    if target not in STATUSES:
        return f"Unknown status '{target}'"
    if current == target:
        return f"Incident is already '{current}'"
    if target not in ALLOWED.get(current, frozenset()):
        options = ", ".join(allowed_next(current)) or "none"
        return f"Cannot move an incident from '{current}' to '{target}'. Allowed next statuses: {options}"
    return None


def is_reopen(current: str, target: str) -> bool:
    return current in REOPEN_FROM and target == "triage"

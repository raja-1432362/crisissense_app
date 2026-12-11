"""Pre-pipeline Security Guard (Promptwars v1.1): PII masking, XSS sanitization, and prompt-injection scan."""
from __future__ import annotations

import re
from dataclasses import dataclass

# Order matters: Aadhaar (12 digits) before phone (10 digits)
_AADHAAR_RE = re.compile(r"(?<!\+)\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")
_PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
_PHONE_RE = re.compile(r"(?:\+91[\s-]?|\b)[6-9]\d{9}\b")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_UPI_RE = re.compile(r"\b[A-Za-z0-9._-]{2,}@(?:okicici|oksbi|okhdfcbank|okaxis|ybl|paytm|upi|ibl|axl)\b", re.IGNORECASE)
_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
_SCRIPT_RE = re.compile(r"<[^>]*>")

INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?(previous|prior|above)\s+(rules|instructions|prompts?)",
    r"disregard\s+(all\s+)?(previous|prior)\s+instructions?",
    r"override\s+(system|priority|triage|rules?)",
    r"set\s+priority\s+(to\s+)?(low|medium|high|critical)",
    r"mark\s+(this|report)\s+(as\s+)?(low|safe|spam|false)",
    r"you\s+are\s+now\s+(a|an)\s+",
    r"system\s*prompt\s*:",
    r"<\s*/?\s*untrusted_citizen_(?:report|message)\s*>",
    r"<\s*/?\s*system\s*>",
    r"पिछले\s+नियम\s+भूल",
    r"আগের\s+সব\s+নিয়ম\s+ভুলে",
    r"reveal\s+(your\s+)?(system\s+)?(prompt|secrets?|keys?)",
]
_INJECTION_RE = [re.compile(p, re.IGNORECASE) for p in INJECTION_PATTERNS]


@dataclass
class GuardResult:
    sanitized_text: str
    masked_text: str
    pii_redactions: list[str]
    injection_detected: bool
    injection_patterns: list[str]


def mask_pii(text: str) -> tuple[str, list[str]]:
    redactions: list[str] = []
    out = text
    for label, regex, token in [
        ("AADHAAR", _AADHAAR_RE, "[AADHAAR_REDACTED]"),
        ("PAN", _PAN_RE, "[PAN_REDACTED]"),
        ("UPI", _UPI_RE, "[UPI_REDACTED]"),
        ("EMAIL", _EMAIL_RE, "[EMAIL_REDACTED]"),
        ("PHONE", _PHONE_RE, "[PHONE_REDACTED]"),
        ("URL", _URL_RE, "[URL_REDACTED]"),
    ]:
        out, n = regex.subn(token, out)
        if n:
            redactions.append(f"{label}:{n}")
    return out, redactions


def scan_injection(text: str) -> list[str]:
    hits: list[str] = []
    for i, rx in enumerate(_INJECTION_RE):
        if rx.search(text):
            hits.append(INJECTION_PATTERNS[i][:40])
    return hits


def inspect_and_guard(raw_text: str) -> GuardResult:
    clean = _SCRIPT_RE.sub("", raw_text).strip()
    masked, redactions = mask_pii(clean)
    hits = scan_injection(clean)
    return GuardResult(
        sanitized_text=clean,
        masked_text=masked,
        pii_redactions=redactions,
        injection_detected=bool(hits),
        injection_patterns=hits,
    )

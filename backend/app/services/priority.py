"""Deterministic triage rules (SRS 5.4). Rules live in code, not prompts.

Policy is illustrative and MUST be approved by local emergency-response professionals.
Missing information never lowers urgency: unknown => medium + clarification.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

ORDER = {"low": 0, "medium": 1, "high": 2, "critical": 3}

TRAPPED = r"trapped|stuck|stranded|cannot (get|come) out|atke|atkey|atkiye|আটকে|আটকা|फंस|फँस"
LIFE = (
    r"unconscious|not breathing|no pulse|drown|bleeding (heavily|badly)|heart attack|unresponsive|"
    r"dube (gechhe|geche|jachhe)|dubche|ডুবে|অজ্ঞান|বেহুশ|बेहोश|डूब|saans (nahi|nahin)"
)
RISING = r"rising|water (is )?(entering|coming in)|jol (dhukche|dhukchhe|barche|barchhe)|জল ঢুকছে|জল বাড়ছে|पानी (घुस|बढ़)|flash flood|embankment (broke|breach)|bandh (bhenge|bhengeche)"
INJURY = r"injur|wound|fracture|ambulance|pregnant|labou?r pain|chot|আহত|চোট|घायल|সন্তানসম্ভবা|গর্ভবতী"
DAMAGE = r"damage|roof|road (is )?(blocked|cut)|power cut|no electricity|ghor (bhenge|bhengeche)|ক্ষতি|नुकसान"
INFO = r"^\s*(how|where|what|when|can i)\b|information|jante chai|জানতে চাই|जानकारी"
FIRE = r"\bfire\b|burning|aagun|agun|আগুন|आग"
COLLAPSE = r"collapse|caved in|building (fell|down)|bhenge pore|ভেঙে পড়|ढह"
PEOPLE = r"people|persons?|family|child|children|baby|elderly|jon\b|জন|लोग|bachcha|বাচ্চা|বৃদ্ধ|\d+"


@dataclass
class Assessment:
    level: str = "medium"
    rules: list[str] = field(default_factory=list)
    rationale: str = ""
    needs_clarification: bool = False


def _has(pattern: str, text: str) -> bool:
    return re.search(pattern, text, re.IGNORECASE | re.UNICODE) is not None


def assess(text: str, affected: int | None = None, trapped: int | None = None) -> Assessment:
    t = text.lower()
    rules: list[str] = []
    level = "low"

    def raise_to(new: str, rule: str) -> None:
        nonlocal level
        rules.append(rule)
        if ORDER[new] > ORDER[level]:
            level = new

    if _has(TRAPPED, t) or (trapped or 0) > 0:
        raise_to("critical", "R-TRAPPED")
    if _has(LIFE, t):
        raise_to("critical", "R-LIFE-THREAT")
    if _has(FIRE, t) and _has(PEOPLE, t):
        raise_to("critical", "R-FIRE-PEOPLE")
    if _has(COLLAPSE, t) and _has(PEOPLE, t):
        raise_to("critical", "R-COLLAPSE-PEOPLE")
    if _has(RISING, t):
        raise_to("high", "R-RISING-WATER")
    if (affected or 0) >= 5:
        raise_to("high", "R-MULTI-AFFECTED")
    if _has(INJURY, t):
        raise_to("high", "R-INJURY-MEDICAL")
    if _has(FIRE, t) or _has(COLLAPSE, t):
        raise_to("high", "R-HAZARD")
    if _has(DAMAGE, t):
        raise_to("medium", "R-DAMAGE")

    clarification = False
    if not rules:
        if _has(INFO, t):
            level, rules = "low", ["R-INFO-REQUEST"]
        else:
            # Missing information must trigger clarification, never automatic downgrading.
            level, rules, clarification = "medium", ["R-UNKNOWN-NEEDS-CLARIFICATION"], True
    rationale = f"Rules fired: {', '.join(rules)}. Web corroboration is not used for urgency."
    return Assessment(level, rules, rationale, clarification)


def max_level(a: str, b: str | None) -> str:
    return a if b is None or ORDER[a] >= ORDER[b] else b

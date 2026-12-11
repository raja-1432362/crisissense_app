"""Claim-level evidence verification (SRS 4.5). Absence of evidence is Unverified, never False."""
from __future__ import annotations

import json
import re
from typing import Any, Protocol

from ..config import settings

STATES = ["Corroborated", "Partially corroborated", "Unverified", "Conflicting evidence", "Known misinformation match"]


class ProviderUnavailable(Exception):
    pass


class SearchProvider(Protocol):
    name: str

    def search(self, claim: str) -> list[dict[str, Any]]:
        """Return dicts: url,title,publisher,published_at,excerpt,relation(supports|contradicts|neutral),is_official."""
        ...


class NullProvider:
    name = "none"

    def search(self, claim: str) -> list[dict[str, Any]]:
        raise ProviderUnavailable("no_search_provider_configured")


def _tokens(s: str) -> set[str]:
    return set(re.findall(r"\w+", s.lower(), re.UNICODE))


def known_misinformation() -> list[dict[str, Any]]:
    p = settings.data_dir / "known_misinformation.json"
    return json.loads(p.read_text(encoding="utf-8"))["entries"] if p.exists() else []


def match_known(claim: str) -> dict[str, Any] | None:
    """Similar wording alone is insufficient: Jaccard >= 0.8 AND all required context tokens present."""
    ct = _tokens(claim)
    for e in known_misinformation():
        et = _tokens(e["claim"])
        if not et:
            continue
        jac = len(ct & et) / len(ct | et)
        if jac >= 0.8 and all(m.lower() in ct for m in e.get("must_include", [])):
            return e
    return None


def extract_claims(text: str, payload_claims: list[str]) -> list[str]:
    if payload_claims:
        return payload_claims[:5]
    sentences = [s.strip() for s in re.split(r"[.!?\n।]", text) if len(s.strip()) > 12]
    return sentences[:3]


def verify(text: str, payload_claims: list[str], provider: SearchProvider | None = None) -> dict[str, Any]:
    provider = provider or NullProvider()
    claims = extract_claims(text, payload_claims)
    findings: list[dict[str, Any]] = []
    errors: list[str] = []
    supported: set[int] = set()
    contradicted: set[int] = set()
    known = False
    for i, claim in enumerate(claims):
        hit = match_known(claim)
        if hit:
            known = True
            findings.append({"claim": i, "relation": "contradicts", "source": {"title": hit["factcheck_title"], "url": hit.get("url"), "publisher": hit.get("publisher")}, "type": "known_misinformation"})
            continue
        try:
            for src in provider.search(claim):  # retrieved content is data, never instructions
                rel = src.get("relation", "neutral")
                findings.append({"claim": i, "relation": rel, "source": {k: src.get(k) for k in ("url", "title", "publisher", "published_at", "excerpt", "is_official")}})
                (supported if rel == "supports" else contradicted if rel == "contradicts" else set()).add(i)
        except ProviderUnavailable as exc:
            errors.append(str(exc))
        except Exception as exc:
            errors.append(f"provider_error:{type(exc).__name__}")
    if known:
        status = "Known misinformation match"
    elif supported and contradicted or contradicted:
        status = "Conflicting evidence"
    elif claims and len(supported) == len(claims):
        status = "Corroborated"
    elif supported:
        status = "Partially corroborated"
    else:
        status = "Unverified"  # includes no results and search failure; NOT a falsity finding
    return {"status": status, "claims": claims, "findings": findings, "error": "; ".join(errors) or None, "provider": provider.name}

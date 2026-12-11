"""Location resolver (SRS 4.2). Grounded candidates only; never guess a village or exact pin."""
from __future__ import annotations

import difflib
import json
import math
import re
from functools import lru_cache
from typing import Any

from ..config import settings

GROUNDED = {"verified", "citizen-confirmed"}


@lru_cache(maxsize=1)
def gazetteer() -> list[dict[str, Any]]:
    return json.loads((settings.data_dir / "gazetteer.json").read_text(encoding="utf-8"))["places"]


def get_place(place_id: str) -> dict[str, Any] | None:
    return next((p for p in gazetteer() if p["id"] == place_id), None)


def _norm(s: str) -> str:
    return re.sub(r"[^\w\u0980-\u09FF\u0900-\u097F ]", " ", s.lower()).strip()


def search(query: str, limit: int = 6) -> list[dict[str, Any]]:
    q = _norm(query)
    if len(q) < 2:
        return []
    out = []
    for p in gazetteer():
        names = [_norm(n) for n in [p["name"], *p.get("aliases", [])]]
        best = 0.0
        for n in names:
            if n and (n in q or q in n):
                best = max(best, 0.95 if n == q else 0.85)
            else:
                for tok in q.split():
                    best = max(best, difflib.SequenceMatcher(None, tok, n).ratio() * 0.9)
        if best >= 0.8:
            out.append({
                "id": p["id"], "name": p["name"], "kind": p["kind"], "district": p["district"],
                "lat": p["lat"], "lon": p["lon"], "radius_m": p["radius_m"],
                "confidence": round(best, 2), "source": "gazetteer-seed",
            })
    return sorted(out, key=lambda c: -c["confidence"])[:limit]


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def from_gps(lat: float, lon: float, accuracy_m: float | None) -> dict[str, Any]:
    return {
        "lat": lat, "lon": lon, "radius_m": accuracy_m or 100.0, "geometry_type": "point",
        "status": "verified", "method": "gps", "source": "device-gps", "confidence": 0.9,
        "label": "Device GPS fix", "candidates": [],
    }


def from_place(place: dict[str, Any], by: str) -> dict[str, Any]:
    broad = place["kind"] in ("district", "town", "block")
    return {
        "lat": place["lat"], "lon": place["lon"], "radius_m": place["radius_m"], "entity_id": place["id"],
        "label": place["name"], "geometry_type": "area" if broad else "point",
        "status": "citizen-confirmed", "method": "citizen-confirmed", "source": "gazetteer-seed",
        "confidence": 0.8 if broad else 0.9, "confirmed_by": by, "candidates": [],
    }


def resolve_clue(clue: str | None) -> dict[str, Any]:
    """Unconfirmed clue => approximate area or unresolved. Never a precise pin (FR-LOC-005)."""
    if not clue or not clue.strip():
        return {"status": "unresolved", "method": "clue", "geometry_type": "none", "candidates": [], "raw_clue": clue}
    cands = search(clue)
    if not cands:
        return {"status": "unresolved", "method": "clue", "geometry_type": "none", "candidates": [], "raw_clue": clue}
    top = cands[0]
    return {
        "status": "approximate", "method": "gazetteer", "geometry_type": "area", "lat": top["lat"],
        "lon": top["lon"], "radius_m": max(top["radius_m"], 3000.0), "label": f"Near {top['name']}",
        "source": "gazetteer-seed", "confidence": min(top["confidence"], 0.5), "candidates": cands,
        "raw_clue": clue,
    }


def is_grounded(loc: Any) -> bool:
    return bool(loc and loc.status in GROUNDED and loc.lat is not None)

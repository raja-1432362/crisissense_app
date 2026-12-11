"""Duplicate candidates (SRS 4.4). Suggestions only; never merged automatically."""
from __future__ import annotations

import difflib
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import DuplicateLink, Extraction, Incident, Location, Report
from .location import haversine_m, is_grounded

WINDOW = timedelta(hours=6)
THRESHOLD = 0.55


def _loc(db: Session, report_id: str) -> Location | None:
    return db.execute(select(Location).where(
        Location.report_id == report_id, Location.role == "incident", Location.superseded.is_(False)
    )).scalars().first()


def find_candidates(db: Session, incident: Incident) -> list[DuplicateLink]:
    mine = _loc(db, incident.primary_report_id)
    if not is_grounded(mine):  # FR-DUP-002: no grounded incident location => no suggestions
        return []
    my_report = db.get(Report, incident.primary_report_id)
    assert my_report is not None
    made: list[DuplicateLink] = []
    others = db.execute(select(Incident).where(
        Incident.id != incident.id, Incident.category == incident.category,
        Incident.is_simulated == incident.is_simulated, Incident.created_at >= incident.created_at - WINDOW,
    )).scalars().all()
    for other in others:
        theirs = _loc(db, other.primary_report_id)
        if not is_grounded(theirs):
            continue
        assert mine and theirs and mine.lat is not None and mine.lon is not None
        assert theirs.lat is not None and theirs.lon is not None
        dist = haversine_m(mine.lat, mine.lon, theirs.lat, theirs.lon)
        reach = max((mine.radius_m or 0) + (theirs.radius_m or 0), 1500.0)
        if dist > reach:
            continue
        other_report = db.get(Report, other.primary_report_id)
        assert other_report is not None
        text = difflib.SequenceMatcher(None, my_report.original_text.lower(), other_report.original_text.lower()).ratio()
        score = round(0.35 + 0.35 * (1 - dist / reach) + 0.3 * text, 3)
        if score < THRESHOLD:
            continue
        link = DuplicateLink(
            incident_id=incident.id, other_incident_id=other.id, score=score,
            rationale={"same_category": incident.category, "distance_m": round(dist), "text_similarity": round(text, 2),
                       "note": "Suggestion only. A human must approve any link."},
        )
        db.add(link)
        made.append(link)
    return made


def latest_extraction(db: Session, report_id: str) -> Extraction | None:
    return db.execute(select(Extraction).where(Extraction.report_id == report_id).order_by(Extraction.created_at.desc())).scalars().first()

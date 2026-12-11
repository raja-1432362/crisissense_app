from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Level = Literal["critical", "high", "medium", "low"]
Category = Literal["flood", "cyclone", "fire", "medical", "collapse", "transport", "other", "unknown"]


class GPS(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    accuracy_m: float | None = Field(default=None, ge=0)


class ReportIn(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    text: str = Field(min_length=1, max_length=5000)
    language_hint: str | None = Field(default=None, max_length=12)
    for_other: bool = False
    relationship_to_affected: str | None = Field(default=None, max_length=60)
    consent_notes: str | None = Field(default=None, max_length=500)
    reporter_gps: GPS | None = None
    incident_location_clue: str | None = Field(default=None, max_length=300)
    confirmed_place_id: str | None = Field(default=None, max_length=80)
    source_device: str | None = Field(default=None, max_length=200)
    client_created_at: datetime | None = None


class LocationConfirm(BaseModel):
    role: Literal["reporter", "incident"] = "incident"
    place_id: str | None = None
    clue: str | None = Field(default=None, max_length=300)
    gps: GPS | None = None


class LoginIn(BaseModel):
    username: str
    password: str
    otp: str | None = None
    device_label: str = Field(default="web", max_length=120)


class MfaVerifyIn(BaseModel):
    challenge_token: str
    code: str = Field(min_length=6, max_length=32)
    device_label: str = Field(default="web", max_length=120)


class StepUpIn(BaseModel):
    code: str = Field(min_length=6, max_length=32)


class RefreshIn(BaseModel):
    refresh_token: str | None = None


class FirebaseAuthIn(BaseModel):
    id_token: str = Field(min_length=20)
    mode: Literal["citizen", "staff"] = "citizen"
    device_label: str = Field(default="web-firebase", max_length=120)


class InviteCreateIn(BaseModel):
    email: str = Field(min_length=3, max_length=200)
    username: str = Field(min_length=2, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    role: Literal["operator", "supervisor", "coordinator", "admin", "auditor", "partner"]
    scope_region: str | None = Field(default="*", max_length=80)
    scope_agency: str | None = Field(default=None, max_length=80)


class InviteAcceptIn(BaseModel):
    token: str
    password: str = Field(min_length=12, max_length=128)


class CitizenAuthStartIn(BaseModel):
    contact: str = Field(min_length=3, max_length=200)
    channel: Literal["phone", "email"] = "phone"


class CitizenAuthVerifyIn(BaseModel):
    contact: str = Field(min_length=3, max_length=200)
    code: str = Field(min_length=4, max_length=12)


class AttachReportIn(BaseModel):
    report_id: str
    receipt_token: str


class AdminRoleUpdateIn(BaseModel):
    role: Literal["operator", "supervisor", "coordinator", "admin", "auditor", "partner"]
    scope_region: str | None = Field(default="*", max_length=80)
    scope_agency: str | None = Field(default=None, max_length=80)
    active: bool | None = None


class MfaRecoveryRequestIn(BaseModel):
    user_id: str
    reason: str = Field(min_length=5, max_length=500)


class BreakGlassIn(BaseModel):
    reason: str = Field(min_length=5, max_length=500)
    duration_hours: int = Field(default=1, ge=1, le=4)


class BreakGlassReviewIn(BaseModel):
    notes: str = Field(min_length=5, max_length=1000)


class ConsentIn(BaseModel):
    purpose: Literal["gps", "microphone", "camera", "push", "data_sharing"]
    text_version: str = Field(default="1.1", max_length=20)
    language: str = Field(default="en", max_length=12)
    subject_ref: str | None = Field(default=None, max_length=80)


class ReportUpdateIn(BaseModel):
    kind: Literal["update", "safe", "withdraw"]
    text: str = Field(min_length=1, max_length=2000)


class ClarificationIn(BaseModel):
    template_id: str | None = Field(default=None, max_length=40)
    text: str = Field(min_length=2, max_length=1000)


class ClarificationReplyIn(BaseModel):
    clarification_id: str
    text: str = Field(min_length=1, max_length=2000)


class ApprovalDecisionIn(BaseModel):
    decision: Literal["approve", "reject"]
    reason: str = Field(min_length=5, max_length=1000)


class ReferralIn(BaseModel):
    agency: str = Field(min_length=2, max_length=80)
    method: Literal["phone", "portal", "radio", "email", "in_person"] = "portal"
    outcome: str | None = Field(default="referred", max_length=200)


class HandoverIn(BaseModel):
    shift: str = Field(min_length=2, max_length=40)
    to_account: str | None = Field(default=None, max_length=64)
    summary: str = Field(min_length=5, max_length=2000)


class ReassignIn(BaseModel):
    owner: str = Field(min_length=2, max_length=64)
    reason: str = Field(min_length=5, max_length=500)


class BulkActionIn(BaseModel):
    incident_ids: list[str] = Field(min_length=1, max_length=50)
    kind: Literal["note", "clarification"]
    text: str = Field(min_length=2, max_length=1000)


class ConfigCreateIn(BaseModel):
    kind: Literal["triage_rules", "escalation_thresholds", "message_templates", "source_allowlists", "feature_flags"]
    payload: dict[str, object]


class ConfigApproveIn(BaseModel):
    domain_advisor_signoff: str = Field(min_length=3, max_length=120)


class PushSubscribeIn(BaseModel):
    endpoint: str = Field(min_length=5, max_length=500)
    p256dh: str = Field(default="", max_length=200)
    auth: str = Field(default="", max_length=200)
    subject_ref: str | None = Field(default=None, max_length=100)


class DataRequestIn(BaseModel):
    kind: Literal["export", "correction", "deletion"]
    report_id: str | None = None
    details: str | None = Field(default=None, max_length=1000)


class BannerIn(BaseModel):
    message: str = Field(min_length=3, max_length=400)
    severity: Literal["info", "warning", "critical"] = "info"
    active: bool = True


class DecisionIn(BaseModel):
    kind: Literal["priority", "status", "verification", "note", "follow_up"]
    value: str | None = Field(default=None, max_length=40)
    reason: str = Field(min_length=5, max_length=1000)
    expected_version: int | None = None


class DuplicateDecisionIn(BaseModel):
    link_id: str
    decision: Literal["approve", "reject"]
    reason: str = Field(min_length=5, max_length=1000)


class ResourceIn(BaseModel):
    id: str | None = None
    type: Literal["shelter", "hospital", "boat", "rescue_team", "relief"]
    name: str = Field(min_length=2, max_length=200)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    capacity: int | None = Field(default=None, ge=0)
    availability: Literal["available", "limited", "unavailable", "unknown"] = "unknown"
    source: str = Field(min_length=2, max_length=120)
    maintainer: str | None = None


class ExtractionPayload(BaseModel):
    """Strict contract for AI/rule extraction (SRS 5.2). Unknown stays null."""

    schema_version: str = "1.0"
    language: str = "unknown"
    category: Category = "unknown"
    summary: str = ""
    affected_people_count: int | None = Field(default=None, ge=0, le=100000)
    trapped_people_count: int | None = Field(default=None, ge=0, le=100000)
    injured_people_count: int | None = Field(default=None, ge=0, le=100000)
    vulnerable_people: list[str] = Field(default_factory=list)
    immediate_hazards: list[str] = Field(default_factory=list)
    needs: list[str] = Field(default_factory=list)
    claims: list[str] = Field(default_factory=list)
    priority_level: Level | None = None
    uncertainty: list[str] = Field(default_factory=list)
    follow_up_questions: list[str] = Field(default_factory=list)
    human_review_required: bool = True

"""Database models (SRS section 6.1). Originals are never mutated; derived data is versioned."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def uid() -> str:
    return str(uuid.uuid4())


def now() -> datetime:
    return datetime.now(UTC)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    email: Mapped[str | None] = mapped_column(String(200), unique=True, nullable=True)
    account_type: Mapped[str] = mapped_column(String(20), default="staff")  # citizen|staff|service
    password_hash: Mapped[str] = mapped_column(String(300))
    role: Mapped[str] = mapped_column(String(24))  # citizen|operator|supervisor|coordinator|admin|auditor|partner
    scope_region: Mapped[str | None] = mapped_column(String(80), nullable=True)  # "*" or district/region
    scope_agency: Mapped[str | None] = mapped_column(String(80), nullable=True)  # for partner liaison
    mfa_secret: Mapped[str | None] = mapped_column(String(64), nullable=True)
    mfa_enrolled: Mapped[bool] = mapped_column(Boolean, default=False)
    recovery_codes: Mapped[list[str]] = mapped_column(JSON, default=list)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_sign_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Report(Base):
    __tablename__ = "reports"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    owner_account_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    receipt_ref: Mapped[str | None] = mapped_column(String(16), nullable=True)
    original_text: Mapped[str] = mapped_column(Text)  # immutable original
    language: Mapped[str] = mapped_column(String(12), default="unknown")
    for_other: Mapped[bool] = mapped_column(Boolean, default=False)
    relationship_to_affected: Mapped[str | None] = mapped_column(String(60), nullable=True)
    consent_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_device: Mapped[str | None] = mapped_column(String(200), nullable=True)
    client_created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    legal_hold: Mapped[bool] = mapped_column(Boolean, default=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    processing_state: Mapped[str] = mapped_column(String(20), default="received")
    stages: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    persist_ms: Mapped[float | None] = mapped_column(Float, nullable=True)


class Location(Base):
    """Reporter and incident locations are separate roles; history is preserved (FR-LOC-010)."""

    __tablename__ = "locations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    report_id: Mapped[str] = mapped_column(ForeignKey("reports.id"), index=True)
    role: Mapped[str] = mapped_column(String(12))  # reporter|incident
    raw_clue: Mapped[str | None] = mapped_column(String(400), nullable=True)
    label: Mapped[str | None] = mapped_column(String(200), nullable=True)
    entity_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    radius_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    geometry_type: Mapped[str] = mapped_column(String(8), default="none")  # point|area|none
    status: Mapped[str] = mapped_column(String(20), default="unresolved")
    method: Mapped[str] = mapped_column(String(20), default="clue")
    source: Mapped[str | None] = mapped_column(String(60), nullable=True)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    candidates: Mapped[list[Any]] = mapped_column(JSON, default=list)
    confirmed_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    superseded: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Extraction(Base):
    __tablename__ = "extractions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    report_id: Mapped[str] = mapped_column(ForeignKey("reports.id"), index=True)
    schema_version: Mapped[str] = mapped_column(String(8), default="1.0")
    provider: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Incident(Base):
    __tablename__ = "incidents"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    primary_report_id: Mapped[str] = mapped_column(ForeignKey("reports.id"), index=True)
    category: Mapped[str] = mapped_column(String(20), default="unknown")
    current_priority: Mapped[str] = mapped_column(String(10), default="medium")
    status: Mapped[str] = mapped_column(String(24), default="new")
    region: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    owner: Mapped[str | None] = mapped_column(String(64), nullable=True)
    claimed_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    legal_hold: Mapped[bool] = mapped_column(Boolean, default=False)
    needs_human_verification: Mapped[bool] = mapped_column(Boolean, default=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class PriorityDecision(Base):
    __tablename__ = "priority_decisions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id"), index=True)
    proposed_level: Mapped[str] = mapped_column(String(10))
    final_level: Mapped[str] = mapped_column(String(10))
    rules: Mapped[list[Any]] = mapped_column(JSON, default=list)
    rationale: Mapped[str] = mapped_column(Text, default="")
    actor: Mapped[str] = mapped_column(String(80))
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class DuplicateLink(Base):
    __tablename__ = "duplicate_links"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id"), index=True)
    other_incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id"))
    score: Mapped[float] = mapped_column(Float)
    rationale: Mapped[dict[str, Any]] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(12), default="suggested")  # suggested|approved|rejected
    decided_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class VerificationRun(Base):
    __tablename__ = "verification_runs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    report_id: Mapped[str] = mapped_column(ForeignKey("reports.id"), index=True)
    status: Mapped[str] = mapped_column(String(32), default="Unverified")
    provider: Mapped[str] = mapped_column(String(40), default="none")
    claims: Mapped[list[Any]] = mapped_column(JSON, default=list)
    findings: Mapped[list[Any]] = mapped_column(JSON, default=list)  # claim/source/relation ledger
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    operator_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    operator_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    operator_actor: Mapped[str | None] = mapped_column(String(64), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Resource(Base):
    __tablename__ = "resources"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    type: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(200))
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    capacity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    availability: Mapped[str] = mapped_column(String(20), default="unknown")
    source: Mapped[str] = mapped_column(String(120), default="unspecified")
    maintainer: Mapped[str | None] = mapped_column(String(80), nullable=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MediaAsset(Base):
    __tablename__ = "media_assets"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    report_id: Mapped[str] = mapped_column(ForeignKey("reports.id"), index=True)
    object_key: Mapped[str] = mapped_column(String(300))
    mime: Mapped[str] = mapped_column(String(60))
    size: Mapped[int] = mapped_column(Integer)
    checksum: Mapped[str] = mapped_column(String(64), index=True)
    consent: Mapped[bool] = mapped_column(Boolean, default=False)
    scan_status: Mapped[str] = mapped_column(String(20), default="pending_scan")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class AuditEvent(Base):
    """Append-only, hash-chained (tamper-evident) audit log."""

    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor: Mapped[str] = mapped_column(String(80))
    action: Mapped[str] = mapped_column(String(60))
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str] = mapped_column(String(64))
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    detail: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class SimulationRun(Base):
    __tablename__ = "simulation_runs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class StaffInvitation(Base):
    __tablename__ = "staff_invitations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    email: Mapped[str] = mapped_column(String(200), index=True)
    username: Mapped[str] = mapped_column(String(64))
    role: Mapped[str] = mapped_column(String(24))
    scope_region: Mapped[str | None] = mapped_column(String(80), nullable=True)
    scope_agency: Mapped[str | None] = mapped_column(String(80), nullable=True)
    invited_by: Mapped[str] = mapped_column(String(64))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    refresh_family: Mapped[str] = mapped_column(String(36), index=True)
    refresh_token_hash: Mapped[str] = mapped_column(String(64), index=True)
    device_label: Mapped[str] = mapped_column(String(120), default="web")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    step_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CitizenOtpChallenge(Base):
    __tablename__ = "citizen_otp_challenges"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    contact: Mapped[str] = mapped_column(String(200), index=True)
    channel: Mapped[str] = mapped_column(String(12), default="phone")  # phone|email
    code_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ConsentRecord(Base):
    __tablename__ = "consent_records"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    subject_ref: Mapped[str] = mapped_column(String(80), index=True)
    purpose: Mapped[str] = mapped_column(String(40))  # gps|microphone|camera|push|data_sharing
    text_version: Mapped[str] = mapped_column(String(20), default="1.1")
    language: Mapped[str] = mapped_column(String(12), default="en")
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ClarificationRequest(Base):
    __tablename__ = "clarification_requests"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id"), index=True)
    report_id: Mapped[str] = mapped_column(ForeignKey("reports.id"), index=True)
    template_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    text: Mapped[str] = mapped_column(Text)
    sent_by: Mapped[str] = mapped_column(String(64))
    sent_via: Mapped[str] = mapped_column(String(20), default="inbox")
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    replies: Mapped[list[Any]] = mapped_column(JSON, default=list)


class ReportUpdate(Base):
    __tablename__ = "report_updates"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    report_id: Mapped[str] = mapped_column(ForeignKey("reports.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # update|safe|withdraw
    payload: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    action: Mapped[str] = mapped_column(String(32))  # priority_downgrade|reject_critical|config_activate|mfa_reset
    entity_type: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[str] = mapped_column(String(64), index=True)
    requested_by: Mapped[str] = mapped_column(String(64))
    approved_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    proposed_value: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reason: Mapped[str] = mapped_column(Text)
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending|approved|rejected
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PartnerReferral(Base):
    __tablename__ = "partner_referrals"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id"), index=True)
    agency: Mapped[str] = mapped_column(String(80), index=True)
    method: Mapped[str] = mapped_column(String(40))
    referred_by: Mapped[str] = mapped_column(String(64))
    referred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    outcome: Mapped[str | None] = mapped_column(String(200), nullable=True)
    outcome_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Handover(Base):
    __tablename__ = "handovers"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    shift: Mapped[str] = mapped_column(String(40))
    from_account: Mapped[str] = mapped_column(String(64))
    to_account: Mapped[str | None] = mapped_column(String(64), nullable=True)
    summary: Mapped[str] = mapped_column(Text)
    open_critical_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    acknowledged_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    recipient_ref: Mapped[str] = mapped_column(String(100), index=True)
    channel: Mapped[str] = mapped_column(String(16), default="inbox")  # inbox|push|email|sms
    template_id: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(160))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="delivered")  # queued|sent|delivered|failed
    attempts: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=now)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PushSubscription(Base):
    __tablename__ = "push_subscriptions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    subject_ref: Mapped[str] = mapped_column(String(100), index=True)
    endpoint: Mapped[str] = mapped_column(String(500))
    p256dh: Mapped[str] = mapped_column(String(200), default="")
    auth: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ConfigVersion(Base):
    __tablename__ = "config_versions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    kind: Mapped[str] = mapped_column(String(40), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    author: Mapped[str] = mapped_column(String(64))
    approver: Mapped[str | None] = mapped_column(String(64), nullable=True)
    domain_advisor_signoff: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft|active|rolled_back
    effective_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rolled_back_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class BreakGlassGrant(Base):
    __tablename__ = "break_glass_grants"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    account_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    reason: Mapped[str] = mapped_column(Text)
    approved_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reviewed_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class DataRequest(Base):
    __tablename__ = "data_requests"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    subject_ref: Mapped[str] = mapped_column(String(100), index=True)
    report_id: Mapped[str | None] = mapped_column(ForeignKey("reports.id"), nullable=True)
    kind: Mapped[str] = mapped_column(String(20))  # export|correction|deletion
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="completed")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SystemBanner(Base):
    __tablename__ = "system_banners"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    message: Mapped[str] = mapped_column(String(400))
    severity: Mapped[str] = mapped_column(String(16), default="info")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class QualityRun(Base):
    __tablename__ = "quality_runs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    kind: Mapped[str] = mapped_column(String(24))  # ci|simulator|accessibility|load
    result_ref: Mapped[str] = mapped_column(String(120), default="")
    metrics: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    commit: Mapped[str] = mapped_column(String(40), default="local")
    label: Mapped[str] = mapped_column(String(16), default="synthetic")  # synthetic|measured
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Advisory(Base):
    __tablename__ = "advisories"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    zone: Mapped[str] = mapped_column(String(120))
    severity: Mapped[str] = mapped_column(String(32), default="orange")  # red|orange|yellow
    headline_en: Mapped[str] = mapped_column(String(240))
    instructions_en: Mapped[str] = mapped_column(Text)
    headline_hi: Mapped[str] = mapped_column(String(240), default="")
    headline_bn: Mapped[str] = mapped_column(String(240), default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    published_by: Mapped[str] = mapped_column(String(80), default="Control Room")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


ACTIVE_ASSIGNMENT_STATES = ("approved", "acknowledged", "en_route", "on_site")
_ACTIVE_SQL = "status IN ('approved','acknowledged','en_route','on_site')"


class ResponseTeam(Base):
    """A field response team (spec §14). Unknown values stay NULL; nothing is defaulted to 0."""

    __tablename__ = "response_teams"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    kind: Mapped[str] = mapped_column(String(20), default="rescue")  # rescue|medical|fire|relief|engineering|other
    region: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    base_label: Mapped[str | None] = mapped_column(String(200), nullable=True)
    base_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    base_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    capabilities: Mapped[list[Any]] = mapped_column(JSON, default=list)
    member_count: Mapped[int | None] = mapped_column(Integer, nullable=True)  # NULL = unknown
    supervisor: Mapped[str | None] = mapped_column(String(80), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="available", index=True)
    status_changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    status_changed_by: Mapped[str] = mapped_column(String(80), default="system")
    created_by: Mapped[str] = mapped_column(String(80), default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class TeamAssignment(Base):
    """Links a team to an incident. Nothing is dispatched until a *different* human approves it."""

    __tablename__ = "team_assignments"
    __table_args__ = (
        # DB-level double-booking guard: a team may hold at most one active assignment.
        Index("uq_team_one_active_assignment", "team_id", unique=True,
              sqlite_where=text(_ACTIVE_SQL), postgresql_where=text(_ACTIVE_SQL)),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id"), index=True)
    team_id: Mapped[str] = mapped_column(ForeignKey("response_teams.id"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="proposed", index=True)
    objective: Mapped[str] = mapped_column(Text)
    proposed_by: Mapped[str] = mapped_column(String(80))
    proposal_source: Mapped[str] = mapped_column(String(16), default="operator")  # operator|ai_suggestion (still human-proposed)
    decided_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    # System-generated timestamps (distinct from any manually entered estimate; spec §22).
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    en_route_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    on_site_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_update_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    last_update_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_update_source: Mapped[str | None] = mapped_column(String(24), nullable=True)  # control_room|manual_checkin


class ResourceAllocation(Base):
    """Transaction-safe resource reservation -> approval -> consumption record (spec §13)."""

    __tablename__ = "resource_allocations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    resource_id: Mapped[str] = mapped_column(ForeignKey("resources.id"), index=True)
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id"), index=True)
    requested_qty: Mapped[int] = mapped_column(Integer)
    confirmed_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="reserved", index=True)  # reserved|approved|consumed|cancelled
    requested_by: Mapped[str] = mapped_column(String(80))
    approved_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EvacuationRequest(Base):
    """Evacuation & vulnerable-person transport coordination (spec §16)."""

    __tablename__ = "evacuation_requests"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    incident_id: Mapped[str | None] = mapped_column(ForeignKey("incidents.id"), nullable=True, index=True)
    zone: Mapped[str] = mapped_column(String(120))
    pickup_point: Mapped[str] = mapped_column(String(200))
    destination_shelter: Mapped[str] = mapped_column(String(200))
    people_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    vulnerable_notes: Mapped[str] = mapped_column(String(300), default="")
    transport_needed: Mapped[str] = mapped_column(String(60), default="boat_or_bus")
    status: Mapped[str] = mapped_column(String(24), default="requested", index=True)  # requested|approved|in_transit|completed|cancelled
    requested_by: Mapped[str] = mapped_column(String(80))
    approved_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

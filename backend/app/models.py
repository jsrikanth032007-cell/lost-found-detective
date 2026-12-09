from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ItemReport(Base):
    __tablename__ = "item_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    case_code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    kind: Mapped[str] = mapped_column(String(16), index=True)  # "lost" | "found"
    title: Mapped[str] = mapped_column(String(200))
    raw_description: Mapped[str] = mapped_column(Text)
    public_description: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(64), default="other", index=True)
    brand: Mapped[str] = mapped_column(String(100), default="Unknown")
    colours: Mapped[list] = mapped_column(JSON, default=list)
    distinctive_marks: Mapped[list] = mapped_column(JSON, default=list)
    visible_text: Mapped[str] = mapped_column(Text, default="")
    condition: Mapped[str] = mapped_column(String(64), default="Good")
    private_details: Mapped[list] = mapped_column(JSON, default=list)
    redactions: Mapped[list] = mapped_column(JSON, default=list)
    embedding: Mapped[list] = mapped_column(JSON, default=list)
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    campus_zone: Mapped[str] = mapped_column(String(64), index=True)
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    reporter_name: Mapped[str] = mapped_column(String(120), default="Campus Member")
    reporter_contact: Mapped[str] = mapped_column(String(200), default="")
    finder_secret_question: Mapped[str | None] = mapped_column(String(300), nullable=True)
    finder_secret_answer: Mapped[str | None] = mapped_column(String(300), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="Reported", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    recovered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MatchCandidate(Base):
    __tablename__ = "match_candidates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    lost_item_id: Mapped[int] = mapped_column(ForeignKey("item_reports.id"), index=True)
    found_item_id: Mapped[int] = mapped_column(ForeignKey("item_reports.id"), index=True)
    score: Mapped[float] = mapped_column(Float, index=True)
    confidence: Mapped[str] = mapped_column(String(32))
    signal_breakdown: Mapped[dict] = mapped_column(JSON, default=dict)
    explanations: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(32), default="Pending", index=True)
    staff_override_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    lost_item: Mapped[ItemReport] = relationship("ItemReport", foreign_keys=[lost_item_id])
    found_item: Mapped[ItemReport] = relationship("ItemReport", foreign_keys=[found_item_id])


class VerificationSession(Base):
    __tablename__ = "verification_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("match_candidates.id"), unique=True, index=True)
    questions: Mapped[list] = mapped_column(JSON, default=list)
    attempts_used: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    status: Mapped[str] = mapped_column(String(32), default="Active")  # Active | Passed | Escalated
    last_grading: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    abuse_flags: Mapped[list] = mapped_column(JSON, default=list)
    previous_answers: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class HandoverRecord(Base):
    __tablename__ = "handover_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("match_candidates.id"), unique=True, index=True)
    pickup_code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    qr_svg: Mapped[str] = mapped_column(Text)
    safe_meeting_point: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(32), default="Ready for Pickup")
    owner_contact_unlocked: Mapped[str] = mapped_column(String(200), default="")
    finder_contact_unlocked: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    handed_over_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NotificationLog(Base):
    __tablename__ = "notification_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    match_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    recipient_role: Mapped[str] = mapped_column(String(32))
    channel: Mapped[str] = mapped_column(String(32))
    recipient_mask: Mapped[str] = mapped_column(String(120))
    subject: Mapped[str] = mapped_column(String(250))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AgentTraceEvent(Base):
    __tablename__ = "agent_trace_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    run_id: Mapped[str] = mapped_column(String(64), index=True)
    item_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    match_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    agent_name: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(64))
    message: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    actor: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(100))
    entity_type: Mapped[str] = mapped_column(String(64))
    entity_id: Mapped[int] = mapped_column(Integer)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


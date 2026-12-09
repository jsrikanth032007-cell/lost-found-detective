from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, Field


ItemKind = Literal["lost", "found"]
ConfidenceLevel = Literal["High", "Medium", "Low"]


# ---------- Agent Typed I/O Schemas ----------

class IntakeInput(BaseModel):
    kind: ItemKind
    title: str
    description: str
    campus_zone: str
    event_time: datetime
    image_bytes: bytes | None = None
    image_mime_type: str | None = None
    finder_secret_question: str | None = None
    finder_secret_answer: str | None = None


class VisionAttributes(BaseModel):
    category: str = "other"
    brand: str = "Unknown"
    colours: list[str] = Field(default_factory=list)
    distinctive_marks: list[str] = Field(default_factory=list)
    visible_text: str = ""
    condition: str = "Good"
    private_details: list[str] = Field(default_factory=list)
    contains_face: bool = False


class IntakeOutput(BaseModel):
    attributes: VisionAttributes
    public_description: str
    redacted_visible_text: str
    redactions: list[str] = Field(default_factory=list)
    embedding: list[float] = Field(default_factory=list)
    used_mock_ai: bool = True


class SignalBreakdown(BaseModel):
    text_embedding: float
    image_attributes: float
    location_proximity: float
    time_plausibility: float
    category: float


class SignalExplanations(BaseModel):
    text_embedding: str
    image_attributes: str
    location_proximity: str
    time_plausibility: str
    category: str
    summary: str


class MatchResult(BaseModel):
    lost_item_id: int
    found_item_id: int
    score: float
    confidence: ConfidenceLevel
    signals: SignalBreakdown
    explanations: SignalExplanations


class MatcherOutput(BaseModel):
    source_item_id: int
    top_matches: list[MatchResult] = Field(default_factory=list)
    duplicate_candidates: list[dict[str, Any]] = Field(default_factory=list)


class VerificationQuestion(BaseModel):
    id: str
    prompt: str
    expected_answer: str
    source: Literal["ai_vision", "finder_secret"]


class VerifierQuestionsOutput(BaseModel):
    match_id: int
    questions: list[VerificationQuestion]


class AnswerSubmission(BaseModel):
    question_id: str
    answer: str


class GradedQuestion(BaseModel):
    question_id: str
    prompt: str
    score: float
    passed: bool
    reason: str


class VerifierGradeOutput(BaseModel):
    match_id: int
    passed: bool
    average_score: float
    attempts_used: int
    max_attempts: int
    escalated: bool
    abuse_flags: list[str] = Field(default_factory=list)
    per_question: list[GradedQuestion] = Field(default_factory=list)
    summary: str


class NotificationDispatch(BaseModel):
    recipient_role: Literal["owner", "finder", "staff"]
    channel: Literal["in_app", "email_smtp", "telegram"]
    recipient_mask: str
    subject: str
    body: str


class HandoverOutput(BaseModel):
    match_id: int
    pickup_code: str
    qr_svg: str
    safe_meeting_point: str
    status: str


# ---------- Public REST API Schemas ----------

class ItemPublicOut(BaseModel):
    id: int
    case_code: str
    kind: ItemKind
    title: str
    public_description: str
    category: str
    brand: str
    colours: list[str]
    distinctive_marks: list[str]
    visible_text: str
    condition: str
    redactions: list[str]
    image_url: str | None
    campus_zone: str
    campus_zone_name: str
    event_time: datetime
    status: str
    has_finder_secret: bool = False
    created_at: datetime
    recovered_at: datetime | None = None


class MatchPublicOut(BaseModel):
    id: int
    lost_item: ItemPublicOut
    found_item: ItemPublicOut
    score: float
    confidence: str
    signal_breakdown: SignalBreakdown
    explanations: SignalExplanations
    status: str
    staff_override_note: str | None = None
    verification_status: str | None = None
    attempts_used: int = 0
    max_attempts: int = 3
    pickup_code: str | None = None
    safe_meeting_point: str | None = None
    created_at: datetime


class PublicQuestionOut(BaseModel):
    id: str
    prompt: str
    source: str


class VerificationStartOut(BaseModel):
    match_id: int
    status: str
    attempts_used: int
    max_attempts: int
    questions: list[PublicQuestionOut]
    abuse_flags: list[str] = Field(default_factory=list)


class VerifyAnswersRequest(BaseModel):
    answers: list[AnswerSubmission]
    claimant_note: str | None = None


class VerifyAnswersOut(BaseModel):
    match_id: int
    passed: bool
    average_score: float
    attempts_used: int
    max_attempts: int
    escalated: bool
    abuse_flags: list[str]
    per_question: list[GradedQuestion]
    summary: str
    handover: HandoverOutput | None = None
    unlocked_contacts: dict[str, str] | None = None
    claim_token: str | None = None


class HandoverConfirmOut(BaseModel):
    match_id: int
    pickup_code: str
    status: str
    handed_over_at: datetime
    safe_meeting_point: str


class StaffOverrideRequest(BaseModel):
    match_id: int
    action: Literal["approve_handover", "reject_match", "force_match"]
    note: str = "Reviewed by campus lost & found staff"


class ForceMatchRequest(BaseModel):
    lost_item_id: int
    found_item_id: int
    note: str = "Manual staff pairing"


class StaffStatsOut(BaseModel):
    total_items: int
    lost_count: int
    found_count: int
    matched_count: int
    verified_count: int
    handed_over_count: int
    escalated_count: int
    average_recovery_hours: float | None
    ai_mode: str


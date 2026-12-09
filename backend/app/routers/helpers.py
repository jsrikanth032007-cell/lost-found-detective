from __future__ import annotations

import hashlib
import hmac

from sqlalchemy.orm import Session

from app.campus_graph import CAMPUS_ZONES
from app.config import settings
from app.models import HandoverRecord, ItemReport, MatchCandidate, VerificationSession
from app.schemas import (
    ItemPublicOut,
    MatchPublicOut,
    SignalBreakdown,
    SignalExplanations,
)


def compute_claim_token(match_id: int, pickup_code: str) -> str:
    msg = f"{match_id}:{pickup_code}".encode("utf-8")
    return hmac.new(settings.claim_hmac_secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()[:32]


def item_to_public(item: ItemReport) -> ItemPublicOut:
    zone_obj = CAMPUS_ZONES.get(item.campus_zone)
    return ItemPublicOut(
        id=item.id,
        case_code=item.case_code,
        kind=item.kind,  # type: ignore[arg-type]
        title=item.title,
        public_description=item.public_description,
        category=item.category,
        brand=item.brand,
        colours=item.colours or [],
        distinctive_marks=item.distinctive_marks or [],
        visible_text=item.visible_text or "",
        condition=item.condition,
        redactions=item.redactions or [],
        image_url=item.image_url,
        campus_zone=item.campus_zone,
        campus_zone_name=zone_obj.name if zone_obj else item.campus_zone,
        event_time=item.event_time,
        status=item.status,
        has_finder_secret=bool(item.finder_secret_question),
        created_at=item.created_at,
        recovered_at=item.recovered_at,
    )


def _build_match_public(
    match: MatchCandidate,
    v_session: VerificationSession | None,
    handover: HandoverRecord | None,
    lost_item: ItemReport | None = None,
    found_item: ItemReport | None = None,
) -> MatchPublicOut:
    lost_obj = lost_item or match.lost_item
    found_obj = found_item or match.found_item
    return MatchPublicOut(
        id=match.id,
        lost_item=item_to_public(lost_obj),
        found_item=item_to_public(found_obj),
        score=match.score,
        confidence=match.confidence,
        signal_breakdown=SignalBreakdown(**(match.signal_breakdown or {})),
        explanations=SignalExplanations(**(match.explanations or {})),
        status=match.status,
        staff_override_note=match.staff_override_note,
        verification_status=v_session.status if v_session else None,
        attempts_used=v_session.attempts_used if v_session else 0,
        max_attempts=v_session.max_attempts if v_session else 3,
        pickup_code=(
            f"{handover.pickup_code[:4]}****"
            if handover and match.status == "Verified"
            else (handover.pickup_code if handover else None)
        ),
        safe_meeting_point=handover.safe_meeting_point if handover else None,
        created_at=match.created_at,
    )


def match_to_public(db: Session, match: MatchCandidate) -> MatchPublicOut:
    v_session = db.query(VerificationSession).filter(VerificationSession.match_id == match.id).first()
    handover = db.query(HandoverRecord).filter(HandoverRecord.match_id == match.id).first()
    return _build_match_public(match, v_session, handover)


def matches_to_public(db: Session, matches: list[MatchCandidate]) -> list[MatchPublicOut]:
    """Batch-serialize matches with constant O(1) IN-queries instead of O(N) per-match queries."""
    if not matches:
        return []
    match_ids = [m.id for m in matches]
    item_ids = list({m.lost_item_id for m in matches} | {m.found_item_id for m in matches})
    items_by_id = {
        it.id: it
        for it in db.query(ItemReport).filter(ItemReport.id.in_(item_ids)).all()
    }
    sessions = {
        s.match_id: s
        for s in db.query(VerificationSession).filter(VerificationSession.match_id.in_(match_ids)).all()
    }
    handovers = {
        h.match_id: h
        for h in db.query(HandoverRecord).filter(HandoverRecord.match_id.in_(match_ids)).all()
    }
    return [
        _build_match_public(
            m,
            sessions.get(m.id),
            handovers.get(m.id),
            lost_item=items_by_id.get(m.lost_item_id),
            found_item=items_by_id.get(m.found_item_id),
        )
        for m in matches
    ]


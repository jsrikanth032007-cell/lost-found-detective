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


def match_to_public(db: Session, match: MatchCandidate) -> MatchPublicOut:
    v_session = db.query(VerificationSession).filter(VerificationSession.match_id == match.id).first()
    handover = db.query(HandoverRecord).filter(HandoverRecord.match_id == match.id).first()

    return MatchPublicOut(
        id=match.id,
        lost_item=item_to_public(match.lost_item),
        found_item=item_to_public(match.found_item),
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


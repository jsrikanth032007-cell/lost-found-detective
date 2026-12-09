from __future__ import annotations

import hmac
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.agents.notifier import mask_contact
from app.agents.orchestrator import orchestrator
from app.agents.verifier import verifier_agent
from app.config import settings
from app.database import get_db
from app.models import HandoverRecord, ItemReport, MatchCandidate, VerificationSession
from app.routers.helpers import compute_claim_token, match_to_public, matches_to_public
from app.schemas import (
    HandoverConfirmOut,
    HandoverOutput,
    MatchPublicOut,
    PublicQuestionOut,
    VerificationStartOut,
    VerifyAnswersRequest,
    VerifyAnswersOut,
)


router = APIRouter(prefix="/api/matches", tags=["matches"])


@router.get("", response_model=list[MatchPublicOut])
def list_matches(db: Session = Depends(get_db)):
    matches = (
        db.query(MatchCandidate)
        .options(joinedload(MatchCandidate.lost_item), joinedload(MatchCandidate.found_item))
        .order_by(MatchCandidate.score.desc(), MatchCandidate.created_at.desc())
        .all()
    )
    return matches_to_public(db, matches)


@router.get("/{match_id}", response_model=MatchPublicOut)
def get_match(match_id: int, db: Session = Depends(get_db)):
    match = db.get(MatchCandidate, match_id)
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")
    return match_to_public(db, match)


@router.post("/{match_id}/verify/start", response_model=VerificationStartOut)
def start_verification(match_id: int, db: Session = Depends(get_db)):
    match = db.get(MatchCandidate, match_id)
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")

    lost_item = db.get(ItemReport, match.lost_item_id)
    found_item = db.get(ItemReport, match.found_item_id)
    if not lost_item or not found_item:
        raise HTTPException(status_code=404, detail="Match items missing")

    session = db.query(VerificationSession).filter(VerificationSession.match_id == match_id).first()
    if not session:
        q_out = verifier_agent.generate_questions(match, lost_item, found_item)
        session = VerificationSession(
            match_id=match_id,
            questions=[q.model_dump() for q in q_out.questions],
            attempts_used=0,
            max_attempts=settings.max_verification_attempts,
            status="Active",
        )
        db.add(session)
        db.commit()
        db.refresh(session)

    public_qs = [
        PublicQuestionOut(id=q["id"], prompt=q["prompt"], source=q["source"])
        for q in (session.questions or [])
    ]
    return VerificationStartOut(
        match_id=match.id,
        status=session.status,
        attempts_used=session.attempts_used,
        max_attempts=session.max_attempts,
        questions=public_qs,
        abuse_flags=session.abuse_flags or [],
    )


@router.post("/{match_id}/verify/answer", response_model=VerifyAnswersOut)
async def submit_verification_answers(
    match_id: int,
    body: VerifyAnswersRequest,
    db: Session = Depends(get_db),
):
    match = db.get(MatchCandidate, match_id)
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")

    return await orchestrator.process_verification_attempt(db, match, body.answers)


@router.get("/{match_id}/handover")
def get_handover(
    match_id: int,
    token: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    match = db.get(MatchCandidate, match_id)
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")
    record = db.query(HandoverRecord).filter(HandoverRecord.match_id == match_id).first()
    if not record:
        raise HTTPException(status_code=403, detail="Ownership verification must pass before accessing handover pass")

    lost_item = db.get(ItemReport, match.lost_item_id)
    found_item = db.get(ItemReport, match.found_item_id)

    expected_token = compute_claim_token(match.id, record.pickup_code)
    authorized = bool(token and hmac.compare_digest(token, expected_token))

    if authorized:
        return {
            "handover": HandoverOutput(
                match_id=match.id,
                pickup_code=record.pickup_code,
                qr_svg=record.qr_svg,
                safe_meeting_point=record.safe_meeting_point,
                status=record.status,
            ),
            "unlocked_contacts": {
                "owner_name": lost_item.reporter_name if lost_item else "Owner",
                "owner_contact": record.owner_contact_unlocked,
                "finder_name": found_item.reporter_name if found_item else "Finder",
                "finder_contact": record.finder_contact_unlocked,
            },
            "handed_over_at": record.handed_over_at,
            "authorized": True,
        }

    return {
        "handover": HandoverOutput(
            match_id=match.id,
            pickup_code=f"{record.pickup_code[:4]}****",
            qr_svg=record.qr_svg if record.status == "Handed over" else "",
            safe_meeting_point=record.safe_meeting_point,
            status=record.status,
        ),
        "unlocked_contacts": {
            "owner_name": "Verified Owner (Protected)",
            "owner_contact": mask_contact(record.owner_contact_unlocked),
            "finder_name": "Campus Finder (Protected)",
            "finder_contact": mask_contact(record.finder_contact_unlocked),
        },
        "handed_over_at": record.handed_over_at,
        "authorized": False,
    }


@router.post("/{match_id}/handover/confirm", response_model=HandoverConfirmOut)
async def confirm_handover(match_id: int, db: Session = Depends(get_db)):
    match = db.get(MatchCandidate, match_id)
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")
    if match.status not in {"Verified", "Handed over"}:
        raise HTTPException(status_code=400, detail="Match must be verified before handover confirmation")
    res = await orchestrator.process_handover_completion(db, match)
    return HandoverConfirmOut(**res)

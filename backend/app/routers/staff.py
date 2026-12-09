from __future__ import annotations

import hmac
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.agents.handover import handover_agent
from app.agents.matcher import matcher_agent
from app.agents.notifier import notifier_agent
from app.agents.verifier import verifier_agent
from app.ai_client import ai_client
from app.config import settings
from app.database import get_db
from app.models import (
    AgentTraceEvent,
    AuditLog,
    ItemReport,
    MatchCandidate,
    NotificationLog,
    VerificationSession,
)
from app.routers.helpers import match_to_public
from app.schemas import ForceMatchRequest, StaffOverrideRequest, StaffStatsOut


router = APIRouter(prefix="/api", tags=["staff"])


def verify_staff_access(x_staff_key: Optional[str] = Header(default=None)) -> None:
    if settings.staff_api_key:
        if not x_staff_key or not hmac.compare_digest(x_staff_key, settings.staff_api_key):
            raise HTTPException(status_code=403, detail="Invalid or missing staff API key")


@router.get("/staff/stats", response_model=StaffStatsOut)
def get_staff_stats(db: Session = Depends(get_db)):
    items = db.query(ItemReport).all()
    matches = db.query(MatchCandidate).all()

    recovery_hours: list[float] = []
    for item in items:
        if item.kind == "lost" and item.recovered_at and item.created_at:
            rec = item.recovered_at
            crt = item.created_at
            diff = (rec.replace(tzinfo=None) - crt.replace(tzinfo=None)).total_seconds() / 3600.0
            if diff >= 0:
                recovery_hours.append(diff)

    avg_recovery = round(sum(recovery_hours) / len(recovery_hours), 2) if recovery_hours else None

    return StaffStatsOut(
        total_items=len(items),
        lost_count=sum(1 for i in items if i.kind == "lost"),
        found_count=sum(1 for i in items if i.kind == "found"),
        matched_count=sum(1 for m in matches if m.score >= settings.match_threshold),
        verified_count=sum(1 for m in matches if m.status == "Verified"),
        handed_over_count=sum(1 for m in matches if m.status == "Handed over"),
        escalated_count=sum(1 for m in matches if m.status == "Escalated"),
        average_recovery_hours=avg_recovery,
        ai_mode="Gemini Live" if ai_client.is_live else "Deterministic Mock",
    )


@router.get("/staff/duplicates")
def get_duplicates(db: Session = Depends(get_db)):
    results: list[dict] = []
    seen_pairs: set[tuple[int, int]] = set()
    for kind in ["lost", "found"]:
        pool = db.query(ItemReport).filter(ItemReport.kind == kind).all()
        for item in pool:
            dups = matcher_agent.find_duplicates(item, pool)
            for d in dups:
                pair = tuple(sorted((d["source_id"], d["duplicate_id"])))
                if pair not in seen_pairs:
                    seen_pairs.add(pair)
                    results.append({**d, "kind": kind})
    results.sort(key=lambda x: x["similarity"], reverse=True)
    return results


@router.post("/staff/override", dependencies=[Depends(verify_staff_access)])
def staff_override(body: StaffOverrideRequest, db: Session = Depends(get_db)):
    match = db.get(MatchCandidate, body.match_id)
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")

    lost_item = db.get(ItemReport, match.lost_item_id)
    found_item = db.get(ItemReport, match.found_item_id)
    if not lost_item or not found_item:
        raise HTTPException(status_code=404, detail="Match items missing")

    if body.action == "approve_handover":
        match.staff_override_note = body.note
        handover_out = handover_agent.create_handover(db, match, lost_item, found_item, actor="staff_admin")
        session = db.query(VerificationSession).filter(VerificationSession.match_id == match.id).first()
        if session:
            session.status = "Passed"
        dispatches = notifier_agent.build_dispatches(
            "verification_passed",
            match,
            lost_item,
            found_item,
            extra={
                "pickup_code": handover_out.pickup_code,
                "safe_meeting_point": handover_out.safe_meeting_point,
            },
        )
        notifier_agent.persist_dispatches(db, match.id, dispatches)
        db.add(
            AuditLog(
                actor="staff_admin",
                action="STAFF_OVERRIDE_APPROVED",
                entity_type="match",
                entity_id=match.id,
                details={"note": body.note, "pickup_code": handover_out.pickup_code},
            )
        )
        db.commit()
        return {"status": "approved", "match": match_to_public(db, match), "handover": handover_out}

    if body.action == "reject_match":
        match.status = "Rejected"
        match.staff_override_note = body.note
        if lost_item.status in {"Matched", "Escalated"}:
            lost_item.status = "Reported"
        if found_item.status in {"Matched", "Escalated"}:
            found_item.status = "Reported"
        db.add(
            AuditLog(
                actor="staff_admin",
                action="STAFF_OVERRIDE_REJECTED",
                entity_type="match",
                entity_id=match.id,
                details={"note": body.note},
            )
        )
        db.commit()
        return {"status": "rejected", "match": match_to_public(db, match)}

    raise HTTPException(status_code=400, detail="Unsupported override action")


@router.post("/staff/force-match", dependencies=[Depends(verify_staff_access)])
def staff_force_match(body: ForceMatchRequest, db: Session = Depends(get_db)):
    lost_item = db.get(ItemReport, body.lost_item_id)
    found_item = db.get(ItemReport, body.found_item_id)
    if not lost_item or not found_item or lost_item.kind != "lost" or found_item.kind != "found":
        raise HTTPException(status_code=400, detail="Must provide one valid lost item and one valid found item")

    existing = (
        db.query(MatchCandidate)
        .filter(MatchCandidate.lost_item_id == lost_item.id, MatchCandidate.found_item_id == found_item.id)
        .first()
    )
    if existing:
        existing.status = "Verification Ready"
        existing.staff_override_note = body.note
        match_row = existing
    else:
        mr = matcher_agent.score_pair(lost_item, found_item)
        match_row = MatchCandidate(
            lost_item_id=lost_item.id,
            found_item_id=found_item.id,
            score=max(mr.score, 0.75),
            confidence="High",
            signal_breakdown=mr.signals.model_dump(),
            explanations={**mr.explanations.model_dump(), "summary": f"Staff manual match: {body.note}"},
            status="Verification Ready",
            staff_override_note=body.note,
        )
        db.add(match_row)
        db.flush()

    lost_item.status = "Matched"
    found_item.status = "Matched"

    if not db.query(VerificationSession).filter(VerificationSession.match_id == match_row.id).first():
        q_out = verifier_agent.generate_questions(match_row, lost_item, found_item)
        db.add(
            VerificationSession(
                match_id=match_row.id,
                questions=[q.model_dump() for q in q_out.questions],
                attempts_used=0,
                max_attempts=settings.max_verification_attempts,
                status="Active",
            )
        )

    db.add(
        AuditLog(
            actor="staff_admin",
            action="STAFF_MANUAL_MATCH",
            entity_type="match",
            entity_id=match_row.id,
            details={"lost_id": lost_item.id, "found_id": found_item.id, "note": body.note},
        )
    )
    db.commit()
    return match_to_public(db, match_row)


@router.get("/staff/audit")
def list_audit_logs(limit: int = 40, db: Session = Depends(get_db)):
    logs = db.query(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit).all()
    return [
        {
            "id": l.id,
            "actor": l.actor,
            "action": l.action,
            "entity_type": l.entity_type,
            "entity_id": l.entity_id,
            "details": l.details,
            "created_at": l.created_at,
        }
        for l in logs
    ]


@router.get("/notifications")
def list_notifications(channel: Optional[str] = None, limit: int = 40, db: Session = Depends(get_db)):
    q = db.query(NotificationLog)
    if channel:
        q = q.filter(NotificationLog.channel == channel)
    rows = q.order_by(NotificationLog.created_at.desc(), NotificationLog.id.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "match_id": r.match_id,
            "recipient_role": r.recipient_role,
            "channel": r.channel,
            "recipient_mask": r.recipient_mask,
            "subject": r.subject,
            "body": r.body,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/traces")
def list_agent_traces(limit: int = 50, db: Session = Depends(get_db)):
    rows = db.query(AgentTraceEvent).order_by(AgentTraceEvent.id.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "run_id": r.run_id,
            "item_id": r.item_id,
            "match_id": r.match_id,
            "agent_name": r.agent_name,
            "state": r.state,
            "message": r.message,
            "payload": r.payload,
            "created_at": r.created_at,
        }
        for r in rows
    ]

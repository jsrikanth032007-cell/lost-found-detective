from __future__ import annotations

import asyncio
import uuid
from typing import Any, Callable

from sqlalchemy.orm import Session

from app.agents.handover import handover_agent
from app.agents.intake import intake_agent
from app.agents.matcher import matcher_agent
from app.agents.notifier import notifier_agent
from app.agents.verifier import verifier_agent
from app.config import settings
from app.models import (
    AgentTraceEvent,
    AuditLog,
    ItemReport,
    MatchCandidate,
    VerificationSession,
)
from app.schemas import (
    AnswerSubmission,
    IntakeInput,
    IntakeOutput,
    VerifyAnswersOut,
)
from app.ws_manager import ws_manager


class Orchestrator:
    """Async state machine coordinating all 5 agents with retries and realtime trace streaming."""

    name = "Orchestrator"

    async def _emit(
        self,
        db: Session,
        run_id: str,
        agent_name: str,
        state: str,
        message: str,
        item_id: int | None = None,
        match_id: int | None = None,
        payload: dict[str, Any] | None = None,
    ) -> AgentTraceEvent:
        ev = AgentTraceEvent(
            run_id=run_id,
            item_id=item_id,
            match_id=match_id,
            agent_name=agent_name,
            state=state,
            message=message,
            payload=payload or {},
        )
        db.add(ev)
        db.flush()
        await ws_manager.broadcast(
            {
                "id": ev.id,
                "run_id": run_id,
                "item_id": item_id,
                "match_id": match_id,
                "agent_name": agent_name,
                "state": state,
                "message": message,
                "payload": payload or {},
            }
        )
        return ev

    async def _run_with_retry(self, fn: Callable[[], Any], retries: int = 2) -> Any:
        last_exc: Exception | None = None
        for attempt in range(retries + 1):
            try:
                return fn()
            except Exception as exc:
                last_exc = exc
                if attempt < retries:
                    await asyncio.sleep(0.15 * (attempt + 1))
        raise last_exc  # type: ignore[misc]

    async def _persist_item(
        self,
        db: Session,
        item_payload: IntakeInput,
        intake_out: IntakeOutput,
        case_code: str,
        image_url: str | None,
        reporter_name: str,
        reporter_contact: str,
    ) -> ItemReport:
        """Persist redacted item attributes and record intake audit log."""
        item = ItemReport(
            case_code=case_code,
            kind=item_payload.kind,
            title=item_payload.title,
            raw_description=item_payload.description,
            public_description=intake_out.public_description,
            category=intake_out.attributes.category,
            brand=intake_out.attributes.brand,
            colours=intake_out.attributes.colours,
            distinctive_marks=intake_out.attributes.distinctive_marks,
            visible_text=intake_out.redacted_visible_text,
            condition=intake_out.attributes.condition,
            private_details=intake_out.attributes.private_details,
            redactions=intake_out.redactions,
            embedding=intake_out.embedding,
            image_url=image_url,
            campus_zone=item_payload.campus_zone,
            event_time=item_payload.event_time,
            reporter_name=reporter_name,
            reporter_contact=reporter_contact,
            finder_secret_question=item_payload.finder_secret_question,
            finder_secret_answer=item_payload.finder_secret_answer,
            status="Reported",
        )
        db.add(item)
        db.flush()
        db.add(
            AuditLog(
                actor="intake_agent",
                action="ITEM_REPORTED",
                entity_type="item",
                entity_id=item.id,
                details={
                    "case_code": item.case_code,
                    "kind": item.kind,
                    "category": item.category,
                    "redactions": item.redactions,
                },
            )
        )
        return item

    async def _activate_match_pipeline(
        self,
        db: Session,
        run_id: str,
        source_item: ItemReport,
        match_row: MatchCandidate,
        lost_obj: ItemReport,
        found_obj: ItemReport,
    ) -> None:
        """Prepare verification questions and dispatch notifications for a viable match."""
        if lost_obj.status == "Reported":
            lost_obj.status = "Matched"
        if found_obj.status == "Reported":
            found_obj.status = "Matched"

        q_out = verifier_agent.generate_questions(match_row, lost_obj, found_obj)
        db.add(
            VerificationSession(
                match_id=match_row.id,
                questions=[q.model_dump() for q in q_out.questions],
                attempts_used=0,
                max_attempts=settings.max_verification_attempts,
                status="Active",
            )
        )
        db.flush()

        await self._emit(
            db,
            run_id,
            "Verifier",
            "QUESTIONS_PREPARED",
            f"Prepared {len(q_out.questions)} ownership questions for Match #{match_row.id} "
            f"({int(match_row.score * 100)}% {match_row.confidence} confidence).",
            item_id=source_item.id,
            match_id=match_row.id,
        )

        dispatches = notifier_agent.build_dispatches("match_found", match_row, lost_obj, found_obj)
        notifier_agent.persist_dispatches(db, match_row.id, dispatches)
        await self._emit(
            db,
            run_id,
            "Notifier",
            "NOTIFICATIONS_SENT",
            f"Dispatched {len(dispatches)} privacy-safe alerts (In-App, SMTP Mock, Telegram) for Match #{match_row.id}.",
            item_id=source_item.id,
            match_id=match_row.id,
        )

    async def process_new_report(
        self,
        db: Session,
        item_payload: IntakeInput,
        case_code: str,
        image_url: str | None,
        reporter_name: str,
        reporter_contact: str,
        image_writer: Callable[[bytes | None], str | None] | None = None,
    ) -> tuple[ItemReport, list[MatchCandidate], str]:
        """Run Intake -> Matcher -> Verifier prep -> Notifier state machine for a new report."""
        run_id = f"run-{uuid.uuid4().hex[:8]}"

        await self._emit(
            db,
            run_id,
            "Orchestrator",
            "INTAKE_STARTED",
            f"Starting intake & triage for {item_payload.kind.upper()} report '{item_payload.title}' ({case_code}).",
        )

        intake_out: IntakeOutput = await self._run_with_retry(lambda: intake_agent.run(item_payload))
        final_image_url = image_url
        if intake_out.attributes.contains_face and item_payload.image_bytes and image_writer:
            try:
                redacted_bytes = intake_agent.redact_image_face(item_payload.image_bytes)
                final_image_url = image_writer(redacted_bytes)
            except Exception:
                pass

        item = await self._persist_item(
            db, item_payload, intake_out, case_code, final_image_url, reporter_name, reporter_contact
        )

        mode_label = "Mock Vision" if intake_out.used_mock_ai else "Gemini Vision"
        await self._emit(
            db,
            run_id,
            "Intake",
            "INTAKE_COMPLETED",
            f"[{mode_label}] Extracted {item.category} ({item.brand}, {', '.join(item.colours)}). "
            f"Redactions: {len(item.redactions)}. Generated {len(item.embedding)}-dim embedding.",
            item_id=item.id,
            payload={
                "category": item.category,
                "brand": item.brand,
                "colours": item.colours,
                "redactions": item.redactions,
            },
        )

        await self._emit(
            db,
            run_id,
            "Matcher",
            "MATCHING_STARTED",
            f"Scanning opposite campus pool for matches against {item.case_code}...",
            item_id=item.id,
        )

        opposite_kind = "found" if item.kind == "lost" else "lost"
        opposite_pool = (
            db.query(ItemReport)
            .filter(ItemReport.kind == opposite_kind, ItemReport.status != "Handed over")
            .all()
        )
        same_pool = (
            db.query(ItemReport)
            .filter(ItemReport.kind == item.kind, ItemReport.status != "Handed over")
            .all()
        )

        matcher_out = await self._run_with_retry(
            lambda: matcher_agent.run(item, opposite_pool=opposite_pool, same_pool=same_pool, top_k=3)
        )

        item_map = {item.id: item, **{cand.id: cand for cand in opposite_pool}}
        created_matches: list[MatchCandidate] = []
        for mr in matcher_out.top_matches:
            if mr.score < 0.45:
                continue
            existing = (
                db.query(MatchCandidate)
                .filter(
                    MatchCandidate.lost_item_id == mr.lost_item_id,
                    MatchCandidate.found_item_id == mr.found_item_id,
                )
                .first()
            )
            if existing:
                created_matches.append(existing)
                continue

            is_viable = mr.score >= settings.match_threshold
            match_row = MatchCandidate(
                lost_item_id=mr.lost_item_id,
                found_item_id=mr.found_item_id,
                score=mr.score,
                confidence=mr.confidence,
                signal_breakdown=mr.signals.model_dump(),
                explanations=mr.explanations.model_dump(),
                status="Verification Ready" if is_viable else "Pending",
            )
            db.add(match_row)
            db.flush()
            created_matches.append(match_row)

            if is_viable:
                lost_obj = item_map.get(mr.lost_item_id)
                found_obj = item_map.get(mr.found_item_id)
                if lost_obj and found_obj:
                    await self._activate_match_pipeline(db, run_id, item, match_row, lost_obj, found_obj)

        top_score_pct = int(round(created_matches[0].score * 100)) if created_matches else 0
        await self._emit(
            db,
            run_id,
            "Matcher",
            "MATCHING_COMPLETED",
            f"Evaluated {len(opposite_pool)} candidates; surfaced {len(created_matches)} top match(es) "
            f"(best score: {top_score_pct}%). Duplicates flagged: {len(matcher_out.duplicate_candidates)}.",
            item_id=item.id,
            match_id=created_matches[0].id if created_matches else None,
            payload={
                "top_score": created_matches[0].score if created_matches else 0.0,
                "duplicate_count": len(matcher_out.duplicate_candidates),
            },
        )

        db.commit()
        db.refresh(item)
        return item, created_matches, run_id

    async def process_verification_attempt(
        self,
        db: Session,
        match: MatchCandidate,
        answers: list[AnswerSubmission],
    ) -> VerifyAnswersOut:
        run_id = f"verify-{uuid.uuid4().hex[:8]}"
        lost_item = db.get(ItemReport, match.lost_item_id)
        found_item = db.get(ItemReport, match.found_item_id)
        assert lost_item is not None and found_item is not None

        session = db.query(VerificationSession).filter(VerificationSession.match_id == match.id).first()
        if not session:
            q_out = verifier_agent.generate_questions(match, lost_item, found_item)
            session = VerificationSession(
                match_id=match.id,
                questions=[q.model_dump() for q in q_out.questions],
                attempts_used=0,
                max_attempts=settings.max_verification_attempts,
                status="Active",
            )
            db.add(session)
            db.flush()

        await self._emit(
            db,
            run_id,
            "Verifier",
            "GRADING_ATTEMPT",
            f"Grading ownership claim attempt #{session.attempts_used + 1} for Match #{match.id}...",
            match_id=match.id,
        )

        grade = await self._run_with_retry(
            lambda: verifier_agent.grade_submission(session, match, lost_item, found_item, answers)
        )

        handover_out = None
        unlocked_contacts = None
        claim_token = None

        if grade.passed:
            handover_out = handover_agent.create_handover(db, match, lost_item, found_item)
            from app.routers.helpers import compute_claim_token

            claim_token = compute_claim_token(match.id, handover_out.pickup_code)
            unlocked_contacts = {
                "owner_name": lost_item.reporter_name,
                "owner_contact": lost_item.reporter_contact or "owner@campus.edu",
                "finder_name": found_item.reporter_name,
                "finder_contact": found_item.reporter_contact or "finder@campus.edu",
            }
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
            await self._emit(
                db,
                run_id,
                "Handover",
                "HANDOVER_QR_READY",
                f"Ownership verified! Issued QR pickup pass {handover_out.pickup_code} at {handover_out.safe_meeting_point}.",
                match_id=match.id,
                payload={"pickup_code": handover_out.pickup_code},
            )
            await self._emit(
                db,
                run_id,
                "Notifier",
                "VERIFIED_ALERTS_SENT",
                f"Notified owner & finder via In-App, SMTP Mock, and Telegram with pickup code {handover_out.pickup_code}.",
                match_id=match.id,
            )
        elif grade.escalated:
            match.status = "Escalated"
            lost_item.status = "Escalated"
            found_item.status = "Escalated"
            db.add(
                AuditLog(
                    actor="verifier_agent",
                    action="CLAIM_ESCALATED_TO_STAFF",
                    entity_type="match",
                    entity_id=match.id,
                    details={"attempts_used": grade.attempts_used, "abuse_flags": grade.abuse_flags},
                )
            )
            dispatches = notifier_agent.build_dispatches("verification_escalated", match, lost_item, found_item)
            notifier_agent.persist_dispatches(db, match.id, dispatches)
            await self._emit(
                db,
                run_id,
                "Verifier",
                "ESCALATED_TO_STAFF",
                f"Claim escalated to Campus Security after {grade.attempts_used} attempts. Flags: {grade.abuse_flags}",
                match_id=match.id,
            )
        else:
            await self._emit(
                db,
                run_id,
                "Verifier",
                "ATTEMPT_FAILED",
                grade.summary,
                match_id=match.id,
            )

        db.commit()
        return VerifyAnswersOut(
            match_id=match.id,
            passed=grade.passed,
            average_score=grade.average_score,
            attempts_used=grade.attempts_used,
            max_attempts=grade.max_attempts,
            escalated=grade.escalated,
            abuse_flags=grade.abuse_flags,
            per_question=grade.per_question,
            summary=grade.summary,
            handover=handover_out,
            unlocked_contacts=unlocked_contacts,
            claim_token=claim_token,
        )

    async def process_handover_completion(self, db: Session, match: MatchCandidate) -> dict[str, Any]:
        run_id = f"handover-{uuid.uuid4().hex[:8]}"
        lost_item = db.get(ItemReport, match.lost_item_id)
        found_item = db.get(ItemReport, match.found_item_id)
        assert lost_item is not None and found_item is not None

        record = handover_agent.complete_handover(db, match, lost_item, found_item)
        dispatches = notifier_agent.build_dispatches(
            "handover_completed",
            match,
            lost_item,
            found_item,
            extra={"pickup_code": record.pickup_code},
        )
        notifier_agent.persist_dispatches(db, match.id, dispatches)

        await self._emit(
            db,
            run_id,
            "Handover",
            "HANDED_OVER",
            f"Pickup {record.pickup_code} confirmed at {record.safe_meeting_point}. Status: Handed over.",
            match_id=match.id,
        )
        db.commit()
        return {
            "match_id": match.id,
            "pickup_code": record.pickup_code,
            "status": record.status,
            "handed_over_at": record.handed_over_at,
            "safe_meeting_point": record.safe_meeting_point,
        }


orchestrator = Orchestrator()

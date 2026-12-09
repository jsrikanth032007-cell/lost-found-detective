from __future__ import annotations

import secrets
from datetime import datetime, timezone
import segno

from app.campus_graph import get_safe_meeting_point
from app.models import AuditLog, HandoverRecord, ItemReport, MatchCandidate
from app.schemas import HandoverOutput


class HandoverAgent:
    """Issues QR pickup codes, assigns safe campus meeting points, and writes audit logs."""

    name = "Handover"

    def _generate_qr_svg(self, payload: str) -> str:
        qr = segno.make(payload, error="M")
        return qr.svg_inline(scale=5, dark="#111827", light="#ffffff")

    def create_handover(
        self,
        db,
        match: MatchCandidate,
        lost_item: ItemReport,
        found_item: ItemReport,
        actor: str = "handover_agent",
    ) -> HandoverOutput:
        existing = db.query(HandoverRecord).filter(HandoverRecord.match_id == match.id).first()
        if existing:
            return HandoverOutput(
                match_id=match.id,
                pickup_code=existing.pickup_code,
                qr_svg=existing.qr_svg,
                safe_meeting_point=existing.safe_meeting_point,
                status=existing.status,
            )

        zone_tag = (found_item.campus_zone or "SEC")[:3].upper()
        pickup_code = f"PKP-{secrets.randbelow(9000) + 1000}-{zone_tag}"
        safe_desk = get_safe_meeting_point(lost_item.campus_zone, found_item.campus_zone)
        qr_payload = f"LOST_FOUND_DETECTIVE|MATCH:{match.id}|CODE:{pickup_code}|DESK:{safe_desk}"
        qr_svg = self._generate_qr_svg(qr_payload)

        record = HandoverRecord(
            match_id=match.id,
            pickup_code=pickup_code,
            qr_svg=qr_svg,
            safe_meeting_point=safe_desk,
            status="Ready for Pickup",
            owner_contact_unlocked=lost_item.reporter_contact or "owner@campus.edu",
            finder_contact_unlocked=found_item.reporter_contact or "finder@campus.edu",
        )
        db.add(record)

        match.status = "Verified"
        lost_item.status = "Verified"
        found_item.status = "Verified"

        db.add(
            AuditLog(
                actor=actor,
                action="HANDOVER_QR_ISSUED",
                entity_type="match",
                entity_id=match.id,
                details={
                    "pickup_code": pickup_code,
                    "safe_meeting_point": safe_desk,
                    "lost_case": lost_item.case_code,
                    "found_case": found_item.case_code,
                },
            )
        )
        db.flush()

        return HandoverOutput(
            match_id=match.id,
            pickup_code=pickup_code,
            qr_svg=qr_svg,
            safe_meeting_point=safe_desk,
            status=record.status,
        )

    def complete_handover(
        self,
        db,
        match: MatchCandidate,
        lost_item: ItemReport,
        found_item: ItemReport,
        actor: str = "staff_desk",
    ) -> HandoverRecord:
        record = db.query(HandoverRecord).filter(HandoverRecord.match_id == match.id).first()
        if not record:
            out = self.create_handover(db, match, lost_item, found_item, actor=actor)
            record = db.query(HandoverRecord).filter(HandoverRecord.pickup_code == out.pickup_code).first()

        now = datetime.now(timezone.utc)
        record.status = "Handed over"
        record.handed_over_at = now
        match.status = "Handed over"
        lost_item.status = "Handed over"
        found_item.status = "Handed over"
        lost_item.recovered_at = now
        found_item.recovered_at = now

        db.add(
            AuditLog(
                actor=actor,
                action="ITEM_HANDED_OVER",
                entity_type="match",
                entity_id=match.id,
                details={
                    "pickup_code": record.pickup_code,
                    "safe_meeting_point": record.safe_meeting_point,
                    "lost_case": lost_item.case_code,
                    "found_case": found_item.case_code,
                    "handed_over_at": now.isoformat(),
                },
            )
        )
        db.flush()
        return record


handover_agent = HandoverAgent()

from __future__ import annotations

from app.config import settings
from app.models import ItemReport, MatchCandidate, NotificationLog
from app.schemas import NotificationDispatch


def mask_contact(contact: str) -> str:
    raw = (contact or "").strip()
    if not raw:
        return "campus-member@masked"
    if "@" in raw and not raw.startswith("@"):
        local, domain = raw.split("@", 1)
        return f"{local[:2]}***@{domain}"
    if raw.startswith("@"):
        return f"@{raw[1:3]}***"
    return f"{raw[:2]}***"


class NotifierAgent:
    """Dispatches privacy-safe In-App, SMTP Mock, and Telegram-style alerts."""

    name = "Notifier"

    def build_dispatches(
        self,
        event_kind: str,
        match: MatchCandidate,
        lost_item: ItemReport,
        found_item: ItemReport,
        extra: dict | None = None,
    ) -> list[NotificationDispatch]:
        extra = extra or {}
        score_pct = int(round(match.score * 100))
        owner_mask = mask_contact(lost_item.reporter_contact)
        finder_mask = mask_contact(found_item.reporter_contact)
        dispatches: list[NotificationDispatch] = []

        if event_kind == "match_found":
            owner_subj = f"Detective Match Found ({score_pct}%): {lost_item.title}"
            owner_body = (
                f"Good news! A found report ({found_item.case_code}) matches your lost item "
                f"({lost_item.case_code}) with {score_pct}% confidence. "
                "Open the Case Board to answer quick ownership verification questions. "
                "No personal contact details are shared until verified."
            )
            finder_subj = f"Potential Owner Located ({score_pct}%): {found_item.title}"
            finder_body = (
                f"Our Detective matched your found submission ({found_item.case_code}) "
                f"with a lost report ({lost_item.case_code}). "
                "The claimant is completing ownership verification before pickup details unlock."
            )
        elif event_kind == "verification_passed":
            pickup_code = extra.get("pickup_code", "PKP-READY")
            desk = extra.get("safe_meeting_point", "Campus Security Desk")
            owner_subj = f"Ownership Verified — QR Pass {pickup_code}"
            owner_body = (
                f"Your claim for {found_item.case_code} is verified! "
                f"Use pickup code {pickup_code} at {desk} to collect your item."
            )
            finder_subj = f"Owner Verified for {found_item.case_code}"
            finder_body = (
                f"Ownership has been verified for {found_item.case_code}. "
                f"Safe handover scheduled at {desk} (Ref: {pickup_code}). Thank you for helping campus!"
            )
        elif event_kind == "verification_escalated":
            owner_subj = f"Case Escalated to Staff: {lost_item.case_code}"
            owner_body = (
                "Verification attempts reached the safety limit and this case has been routed to "
                "Campus Lost & Found staff for manual inspection."
            )
            finder_subj = f"Hold Requested on {found_item.case_code}"
            finder_body = (
                f"Item {found_item.case_code} is temporarily held for staff verification review. "
                "Thank you for keeping it safe."
            )
        elif event_kind == "handover_completed":
            pickup_code = extra.get("pickup_code", "")
            owner_subj = f"Case Closed — Item Handed Over ({pickup_code})"
            owner_body = f"Your item ({lost_item.case_code}) has been officially marked Handed Over. Case closed!"
            finder_subj = f"Case Closed — Thank You! ({found_item.case_code})"
            finder_body = f"Item {found_item.case_code} was safely returned to its verified owner. Case closed!"
        else:
            owner_subj = f"Case Update: {lost_item.case_code}"
            owner_body = f"Update on match #{match.id}."
            finder_subj = f"Case Update: {found_item.case_code}"
            finder_body = f"Update on match #{match.id}."

        for role, mask, subj, body in [
            ("owner", owner_mask, owner_subj, owner_body),
            ("finder", finder_mask, finder_subj, finder_body),
        ]:
            dispatches.append(
                NotificationDispatch(
                    recipient_role=role,
                    channel="in_app",
                    recipient_mask=mask,
                    subject=subj,
                    body=body,
                )
            )
            dispatches.append(
                NotificationDispatch(
                    recipient_role=role,
                    channel="email_smtp",
                    recipient_mask=mask,
                    subject=f"[SMTP Mock from {settings.smtp_mock_from}] {subj}",
                    body=body,
                )
            )
            dispatches.append(
                NotificationDispatch(
                    recipient_role=role,
                    channel="telegram",
                    recipient_mask=mask,
                    subject=f"{settings.telegram_mock_bot} Alert",
                    body=f"🔎 {subj}\n{body}",
                )
            )

        if event_kind == "verification_escalated":
            dispatches.append(
                NotificationDispatch(
                    recipient_role="staff",
                    channel="in_app",
                    recipient_mask="campus-security@staff",
                    subject=f"Staff Escalation Required: Match #{match.id}",
                    body=f"Match #{match.id} ({lost_item.case_code} ↔ {found_item.case_code}) flagged for manual review.",
                )
            )

        return dispatches

    def persist_dispatches(self, db, match_id: int, dispatches: list[NotificationDispatch]) -> list[NotificationLog]:
        records: list[NotificationLog] = []
        for d in dispatches:
            rec = NotificationLog(
                match_id=match_id,
                recipient_role=d.recipient_role,
                channel=d.channel,
                recipient_mask=d.recipient_mask,
                subject=d.subject,
                body=d.body,
            )
            db.add(rec)
            records.append(rec)
        db.flush()
        return records


notifier_agent = NotifierAgent()


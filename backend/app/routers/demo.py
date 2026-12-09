from __future__ import annotations

import base64
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.agents.orchestrator import orchestrator
from app.config import IS_VERCEL, settings
from app.database import get_db
from app.routers.helpers import item_to_public, match_to_public
from app.schemas import IntakeInput
from app.seed import create_evidence_svg


router = APIRouter(prefix="/api/demo", tags=["demo"])


@router.post("/run")
async def run_live_demo(db: Session = Depends(get_db)):
    """Trigger a live end-to-end Intake -> Matcher -> Verifier -> Notifier demo flow."""
    now = datetime.now(timezone.utc)
    tag = secrets.token_hex(2).upper()

    lost_svg = create_evidence_svg(
        title="Sony XM5 Earbuds",
        subtitle="Black Case • Holo Cat Sticker",
        accent="#2563eb",
        badge="LOST EVIDENCE",
    )
    if IS_VERCEL:
        lost_img_url = "data:image/svg+xml;base64," + base64.b64encode(lost_svg.encode("utf-8")).decode("ascii")
    else:
        lost_file = Path(settings.upload_dir) / f"demo_lost_{tag}.svg"
        lost_file.write_text(lost_svg, encoding="utf-8")
        lost_img_url = f"/uploads/{lost_file.name}"

    found_svg = create_evidence_svg(
        title="Sony Earbuds Case",
        subtitle="Black • Cat Sticker • Desk 4B",
        accent="#d97706",
        badge="FOUND EVIDENCE",
    )
    if IS_VERCEL:
        found_img_url = "data:image/svg+xml;base64," + base64.b64encode(found_svg.encode("utf-8")).decode("ascii")
    else:
        found_file = Path(settings.upload_dir) / f"demo_found_{tag}.svg"
        found_file.write_text(found_svg, encoding="utf-8")
        found_img_url = f"/uploads/{found_file.name}"

    lost_payload = IntakeInput(
        kind="lost",
        title=f"Black Sony WF-1000XM5 Earbuds ({tag})",
        description=(
            "Lost my matte black Sony WF-1000XM5 earbuds charging case near Main Library 2nd floor study carrels. "
            "Has a holographic astronaut cat sticker on the lid and 'MIRA-22' etched lightly inside. "
            "Contact mira.chen@campus.edu or 555-234-8899."
        ),
        campus_zone="main_library",
        event_time=now - timedelta(hours=2),
    )

    lost_item, _, run_lost = await orchestrator.process_new_report(
        db=db,
        item_payload=lost_payload,
        case_code=f"CASE-DL-{tag}",
        image_url=lost_img_url,
        reporter_name="Mira Chen",
        reporter_contact="mira.chen@campus.edu",
    )

    found_payload = IntakeInput(
        kind="found",
        title=f"Found Black Sony Earbuds Case ({tag})",
        description=(
            "Found a matte black Sony WF-1000XM5 wireless earbuds case on a bench outside Student Union. "
            "There is an astronaut cat sticker on the top lid and faint 'MIRA-22' lettering inside the hinge."
        ),
        campus_zone="student_union",
        event_time=now - timedelta(minutes=20),
        finder_secret_question="What animal is on the holographic sticker on the charging case lid?",
        finder_secret_answer="astronaut cat",
    )

    found_item, matches, run_found = await orchestrator.process_new_report(
        db=db,
        item_payload=found_payload,
        case_code=f"CASE-DF-{tag}",
        image_url=found_img_url,
        reporter_name="Devon Patel",
        reporter_contact="@devon_patel_campus",
    )

    return {
        "message": "Live multi-agent demo completed: Lost & Found items ingested, redacted, matched, and queued for verification.",
        "run_ids": [run_lost, run_found],
        "lost_item": item_to_public(lost_item),
        "found_item": item_to_public(found_item),
        "matches": [match_to_public(db, m) for m in matches],
    }


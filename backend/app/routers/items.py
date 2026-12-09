from __future__ import annotations

import base64
from io import BytesIO
import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from PIL import Image
from sqlalchemy.orm import Session

from app.agents.orchestrator import orchestrator
from app.campus_graph import CAMPUS_ZONES, export_campus_graph
from app.config import IS_VERCEL, settings
from app.database import get_db
from app.models import ItemReport
from app.routers.helpers import item_to_public, match_to_public
from app.schemas import IntakeInput, ItemPublicOut


router = APIRouter(prefix="/api", tags=["items"])


def _parse_event_time(raw: str | None) -> datetime:
    if not raw:
        return datetime.now(timezone.utc)
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return datetime.now(timezone.utc)


@router.get("/campus-graph")
def get_campus_graph():
    return export_campus_graph()


@router.get("/items", response_model=list[ItemPublicOut])
def list_items(
    kind: Optional[str] = None,
    status: Optional[str] = None,
    zone: Optional[str] = None,
    category: Optional[str] = None,
    db: Session = Depends(get_db),
):
    q = db.query(ItemReport)
    if kind:
        q = q.filter(ItemReport.kind == kind)
    if status:
        q = q.filter(ItemReport.status == status)
    if zone:
        q = q.filter(ItemReport.campus_zone == zone)
    if category:
        q = q.filter(ItemReport.category == category)
    items = q.order_by(ItemReport.created_at.desc(), ItemReport.id.desc()).all()
    return [item_to_public(i) for i in items]


@router.get("/items/{item_id}", response_model=ItemPublicOut)
def get_item(item_id: int, db: Session = Depends(get_db)):
    item = db.get(ItemReport, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Item report not found")
    return item_to_public(item)


ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_IMAGE_MIMES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB


@router.post("/items")
async def create_item_report(
    kind: str = Form(...),
    title: str = Form(...),
    description: str = Form(...),
    campus_zone: str = Form(...),
    event_time: Optional[str] = Form(None),
    reporter_name: str = Form("Campus Member"),
    reporter_contact: str = Form("student@campus.edu"),
    finder_secret_question: Optional[str] = Form(None),
    finder_secret_answer: Optional[str] = Form(None),
    photo: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
):
    if kind not in {"lost", "found"}:
        raise HTTPException(status_code=400, detail="kind must be 'lost' or 'found'")
    if campus_zone.strip() not in CAMPUS_ZONES:
        raise HTTPException(status_code=400, detail="Invalid campus_zone")
    if len(title.strip()) < 2 or len(title) > 200:
        raise HTTPException(status_code=400, detail="Title must be between 2 and 200 characters")
    if len(description.strip()) < 5 or len(description) > 2500:
        raise HTTPException(status_code=400, detail="Description must be between 5 and 2500 characters")

    image_bytes: bytes | None = None
    image_mime: str | None = None
    image_url: str | None = None

    if photo and photo.filename:
        ext = Path(photo.filename).suffix.lower()
        content_type = (photo.content_type or "").lower()
        if ext not in ALLOWED_IMAGE_EXTS or (content_type and content_type not in ALLOWED_IMAGE_MIMES):
            raise HTTPException(
                status_code=400,
                detail="Only JPG, PNG, or WEBP image uploads are allowed.",
            )
        image_bytes = await photo.read()
        if len(image_bytes) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Uploaded image exceeds 5 MB limit.")
        try:
            with Image.open(BytesIO(image_bytes)) as img:
                img.verify()
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid or corrupted image file.")

        image_mime = "image/jpeg" if ext in {".jpg", ".jpeg"} else f"image/{ext.lstrip('.')}"
        if IS_VERCEL and len(image_bytes) <= 450_000:
            b64 = base64.b64encode(image_bytes).decode("ascii")
            image_url = f"data:{image_mime};base64,{b64}"
        else:
            filename = f"{kind}_{secrets.token_hex(6)}{ext}"
            dest = Path(settings.upload_dir) / filename
            dest.write_bytes(image_bytes)
            image_url = f"/uploads/{filename}"

    prefix = "L" if kind == "lost" else "F"
    case_code = f"CASE-{prefix}{secrets.randbelow(900) + 100}-{secrets.token_hex(2).upper()}"

    payload = IntakeInput(
        kind=kind,  # type: ignore[arg-type]
        title=title.strip(),
        description=description.strip(),
        campus_zone=campus_zone.strip(),
        event_time=_parse_event_time(event_time),
        image_bytes=image_bytes,
        image_mime_type=image_mime,
        finder_secret_question=finder_secret_question.strip() if finder_secret_question else None,
        finder_secret_answer=finder_secret_answer.strip() if finder_secret_answer else None,
    )

    item, matches, run_id = await orchestrator.process_new_report(
        db=db,
        item_payload=payload,
        case_code=case_code,
        image_url=image_url,
        reporter_name=reporter_name.strip() or "Campus Member",
        reporter_contact=reporter_contact.strip() or "student@campus.edu",
    )

    return {
        "run_id": run_id,
        "item": item_to_public(item),
        "matches": [match_to_public(db, m) for m in matches],
    }

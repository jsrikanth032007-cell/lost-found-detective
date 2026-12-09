from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
from PIL import Image, ImageDraw
import pytest
from sqlalchemy import event

from app.agents.intake import intake_agent
from app.agents.matcher import matcher_agent
from app.agents.orchestrator import orchestrator
from app.models import ItemReport, MatchCandidate
from app.routers.helpers import matches_to_public
from app.schemas import IntakeInput


def test_face_redaction_blurs_portrait_region():
    img = Image.new("RGB", (200, 200), (240, 240, 240))
    draw = ImageDraw.Draw(img)
    # High-contrast pattern inside portrait region (10..90, 16..144)
    draw.rectangle([25, 30, 75, 110], fill=(20, 20, 220))
    draw.line([25, 30, 75, 110], fill=(255, 255, 0), width=5)
    raw_buf = BytesIO()
    img.save(raw_buf, format="PNG")
    raw_bytes = raw_buf.getvalue()

    redacted_bytes = intake_agent.redact_image_face(raw_bytes, output_format="PNG")
    assert redacted_bytes != raw_bytes

    with Image.open(BytesIO(redacted_bytes)) as out_img:
        assert out_img.size == (200, 200)
        # Pixel along sharp edge should be softened/blurred
        assert out_img.getpixel((25, 30)) != (255, 255, 0)


def test_matches_to_public_avoids_n_plus_1_queries(db_session):
    now = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)
    lost_items = []
    found_items = []
    for idx in range(5):
        l_item = ItemReport(
            case_code=f"CASE-NL{idx}",
            kind="lost",
            title=f"Lost Item {idx}",
            raw_description="desc",
            public_description="desc",
            campus_zone="main_library",
            event_time=now,
        )
        f_item = ItemReport(
            case_code=f"CASE-NF{idx}",
            kind="found",
            title=f"Found Item {idx}",
            raw_description="desc",
            public_description="desc",
            campus_zone="main_library",
            event_time=now,
        )
        db_session.add_all([l_item, f_item])
        lost_items.append(l_item)
        found_items.append(f_item)
    db_session.flush()

    matches = []
    for l_item, f_item in zip(lost_items, found_items):
        m = MatchCandidate(
            lost_item_id=l_item.id,
            found_item_id=f_item.id,
            score=0.8,
            confidence="High",
            signal_breakdown={"text_embedding": 0.8, "image_attributes": 0.8, "location_proximity": 1.0, "time_plausibility": 0.9, "category": 1.0},
            explanations={"text_embedding": "x", "image_attributes": "x", "location_proximity": "x", "time_plausibility": "x", "category": "x", "summary": "x"},
            status="Verification Ready",
        )
        db_session.add(m)
        matches.append(m)
    db_session.commit()
    loaded_matches = (
        db_session.query(MatchCandidate)
        .order_by(MatchCandidate.id.asc())
        .all()
    )

    # Count queries during batch serialization (must be O(1) IN-queries, not O(N))
    query_count = 0
    engine = db_session.get_bind()

    def _count_sql(*_args):
        nonlocal query_count
        query_count += 1

    event.listen(engine, "before_cursor_execute", _count_sql)
    try:
        out = matches_to_public(db_session, loaded_matches)
    finally:
        event.remove(engine, "before_cursor_execute", _count_sql)

    assert len(out) == 5
    # Exactly 3 IN-queries (ItemReport, VerificationSession, HandoverRecord) regardless of N
    assert query_count == 3


def test_find_all_duplicates_single_pair_emission():
    now = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)
    items = []
    for idx in range(3):
        in_data = IntakeInput(
            kind="lost",
            title="Black Sony Earbuds Case",
            description="Lost matte black Sony earbuds case with astronaut cat sticker at Main Library.",
            campus_zone="main_library",
            event_time=now,
        )
        out = intake_agent.run(in_data)
        items.append(
            ItemReport(
                id=idx + 1,
                case_code=f"CASE-D{idx}",
                kind="lost",
                title=in_data.title,
                raw_description=in_data.description,
                public_description=out.public_description,
                category=out.attributes.category,
                brand=out.attributes.brand,
                colours=out.attributes.colours,
                distinctive_marks=out.attributes.distinctive_marks,
                embedding=out.embedding,
                campus_zone="main_library",
                event_time=now,
                status="Reported",
            )
        )

    dups = matcher_agent.find_all_duplicates(items)
    # 3 identical items -> exactly 3 unique pairs (1-2, 1-3, 2-3), never 6
    assert len(dups) == 3
    pairs = {(d["source_id"], d["duplicate_id"]) for d in dups}
    assert pairs == {(1, 2), (1, 3), (2, 3)}


@pytest.mark.asyncio
async def test_orchestrator_retries_transient_failure():
    attempts = 0

    def _flaky():
        nonlocal attempts
        attempts += 1
        if attempts < 2:
            raise RuntimeError("transient glitch")
        return "recovered"

    result = await orchestrator._run_with_retry(_flaky, retries=2)
    assert result == "recovered"
    assert attempts == 2

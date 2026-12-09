from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.agents.intake import intake_agent
from app.agents.matcher import (
    compute_time_plausibility,
    matcher_agent,
)
from app.campus_graph import location_proximity_score
from app.models import ItemReport
from app.schemas import IntakeInput


def _make_item(
    item_id: int,
    kind: str,
    title: str,
    description: str,
    campus_zone: str,
    event_time: datetime,
    status: str = "Reported",
) -> ItemReport:
    out = intake_agent.run(
        IntakeInput(
            kind=kind,  # type: ignore[arg-type]
            title=title,
            description=description,
            campus_zone=campus_zone,
            event_time=event_time,
        )
    )
    return ItemReport(
        id=item_id,
        case_code=f"CASE-{item_id}",
        kind=kind,
        title=title,
        raw_description=description,
        public_description=out.public_description,
        category=out.attributes.category,
        brand=out.attributes.brand,
        colours=out.attributes.colours,
        distinctive_marks=out.attributes.distinctive_marks,
        visible_text=out.redacted_visible_text,
        condition=out.attributes.condition,
        private_details=out.attributes.private_details,
        redactions=out.redactions,
        embedding=out.embedding,
        campus_zone=campus_zone,
        event_time=event_time,
        status=status,
    )


def test_time_plausibility_ordering_and_decay():
    now = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
    # Found 2 hours before lost -> impossible (0.0)
    score_before, exp_before = compute_time_plausibility(now, now - timedelta(hours=2))
    assert score_before == 0.0
    assert "Implausible" in exp_before

    # Found 30 mins after lost -> very high
    score_30m, _ = compute_time_plausibility(now, now + timedelta(minutes=30))
    # Found 72 hours after lost -> ~exp(-1) = 0.3679
    score_72h, _ = compute_time_plausibility(now, now + timedelta(hours=72))
    assert score_30m > 0.95
    assert 0.35 <= score_72h <= 0.38
    assert score_30m > score_72h


def test_campus_zone_proximity_monotone():
    same_score, same_hops, _ = location_proximity_score("main_library", "main_library")
    adj_score, adj_hops, _ = location_proximity_score("main_library", "student_union")
    far_score, far_hops, _ = location_proximity_score("dorm_north", "transit_hub")

    assert same_score == 1.0 and same_hops == 0
    assert adj_hops == 1
    assert far_hops is not None and far_hops > adj_hops
    assert same_score > adj_score > far_score


def test_matcher_weights_top3_and_skips_handed_over():
    now = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)
    lost = _make_item(
        1,
        "lost",
        "Brown Bellroy Leather Wallet",
        "Lost brown Bellroy bifold leather wallet with 'J.K.' initials and coffee stain in Engineering Quad.",
        "engineering_quad",
        now,
    )

    found_exact = _make_item(
        2,
        "found",
        "Found Brown Bellroy Bifold Wallet",
        "Found brown Bellroy leather wallet in Engineering Quad with initials 'J.K.' and faint coffee stain.",
        "engineering_quad",
        now + timedelta(hours=1),
    )
    found_adjacent = _make_item(
        3,
        "found",
        "Brown Leather Cardholder Wallet",
        "Found brown leather wallet near Main Library desk.",
        "main_library",
        now + timedelta(hours=3),
    )
    found_unrelated = _make_item(
        4,
        "found",
        "Pink HydroFlask Water Bottle",
        "Found pink HydroFlask bottle with robotics sticker at Rec Center.",
        "gymnasium",
        now + timedelta(hours=4),
    )
    found_closed = _make_item(
        5,
        "found",
        "Brown Bellroy Wallet Already Returned",
        "Exact same Bellroy wallet already handed over.",
        "engineering_quad",
        now + timedelta(hours=1),
        status="Handed over",
    )
    found_implausible_time = _make_item(
        6,
        "found",
        "Brown Bellroy Wallet Found Yesterday",
        "Brown Bellroy wallet found 10 hours before loss.",
        "engineering_quad",
        now - timedelta(hours=10),
    )

    out = matcher_agent.run(
        lost,
        opposite_pool=[found_unrelated, found_adjacent, found_exact, found_closed, found_implausible_time],
        top_k=3,
    )

    assert len(out.top_matches) == 3
    # Closed item must not appear
    assert all(m.found_item_id != 5 for m in out.top_matches)
    # Exact match must rank #1 with high score >= 0.75
    top = out.top_matches[0]
    assert top.found_item_id == 2
    assert top.score >= 0.75
    assert top.confidence == "High"

    # Verify exact weighted formula consistency
    expected_score = round(
        0.35 * top.signals.text_embedding
        + 0.25 * top.signals.image_attributes
        + 0.20 * top.signals.location_proximity
        + 0.10 * top.signals.time_plausibility
        + 0.10 * top.signals.category,
        4,
    )
    assert abs(top.score - expected_score) < 1e-4
    # Scores must be descending
    scores = [m.score for m in out.top_matches]
    assert scores == sorted(scores, reverse=True)


def test_matcher_duplicate_detection():
    now = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)
    lost_a = _make_item(
        10,
        "lost",
        "Black Sony WF-1000XM5 Earbuds",
        "Lost black Sony earbuds case with astronaut cat sticker at Main Library.",
        "main_library",
        now,
    )
    lost_dup = _make_item(
        11,
        "lost",
        "Lost Black Sony WF-1000XM5 Earbuds Case",
        "Black Sony earbuds charging case with astronaut cat sticker lost at Main Library.",
        "main_library",
        now + timedelta(minutes=10),
    )
    out = matcher_agent.run(lost_a, opposite_pool=[], same_pool=[lost_a, lost_dup])
    assert len(out.duplicate_candidates) == 1
    assert out.duplicate_candidates[0]["duplicate_id"] == 11
    assert out.duplicate_candidates[0]["similarity"] >= 0.72


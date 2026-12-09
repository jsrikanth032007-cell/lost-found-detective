from __future__ import annotations

import html
from datetime import datetime, timedelta, timezone
from pathlib import Path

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
from app.schemas import IntakeInput


def create_evidence_svg(title: str, subtitle: str, accent: str, badge: str) -> str:
    safe_title = html.escape(title[:28])
    safe_sub = html.escape(subtitle[:38])
    safe_badge = html.escape(badge[:20])
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="420" height="260" viewBox="0 0 420 260">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#f8f4ea"/>
      <stop offset="100%" stop-color="#ebe2cf"/>
    </linearGradient>
    <pattern id="grid" width="24" height="24" patternUnits="userSpaceOnUse">
      <path d="M 24 0 L 0 0 0 24" fill="none" stroke="#d8ccb4" stroke-width="0.7"/>
    </pattern>
  </defs>
  <rect width="420" height="260" rx="14" fill="url(#bg)"/>
  <rect width="420" height="260" rx="14" fill="url(#grid)" opacity="0.6"/>
  <rect x="18" y="18" width="384" height="224" rx="10" fill="none" stroke="{accent}" stroke-width="2" stroke-dasharray="6 4"/>
  <rect x="30" y="30" width="150" height="26" rx="5" fill="{accent}"/>
  <text x="105" y="47" text-anchor="middle" font-family="monospace" font-size="12" font-weight="bold" fill="#ffffff">{safe_badge}</text>
  <circle cx="362" cy="43" r="10" fill="#dc2626"/>
  <circle cx="362" cy="43" r="4" fill="#fca5a5"/>
  <rect x="32" y="80" width="356" height="106" rx="8" fill="#ffffff" stroke="#d1d5db"/>
  <text x="210" y="124" text-anchor="middle" font-family="Georgia, serif" font-size="22" font-weight="bold" fill="#1f2937">{safe_title}</text>
  <text x="210" y="156" text-anchor="middle" font-family="monospace" font-size="13" fill="#4b5563">{safe_sub}</text>
  <text x="32" y="216" font-family="monospace" font-size="11" fill="#6b7280">EVIDENCE TAG • CAMPUS FORENSIC INTAKE</text>
</svg>"""


def _build_seed_specs(now: datetime) -> list[dict]:
    """20 realistic campus items (10 lost, 10 found) covering IDs, wallets, phones, earbuds, books, keys."""
    return [
        # --- PAIR 1: Student ID Card (Active High Match) ---
        {
            "case_code": "CASE-L101",
            "kind": "lost",
            "title": "Campus Student ID Card in Clear Lanyard",
            "description": "Lost my University Student ID card (ID 90421877) inside a clear vertical sleeve on a navy blue lanyard with a small brass star charm. Dropped near Main Library cafe.",
            "campus_zone": "main_library",
            "event_time": now - timedelta(hours=18),
            "reporter_name": "Elena Rostova",
            "reporter_contact": "elena.r@campus.edu",
            "accent": "#1d4ed8",
            "sub": "ID Card • Navy Lanyard • Star Charm",
        },
        {
            "case_code": "CASE-F201",
            "kind": "found",
            "title": "Found Student ID Card & Navy Lanyard",
            "description": "Found a Campus Student ID card (ID 90421877) in a transparent plastic holder attached to a navy blue lanyard with a brass star charm near Student Union steps.",
            "campus_zone": "student_union",
            "event_time": now - timedelta(hours=15),
            "reporter_name": "Marcus Vance",
            "reporter_contact": "@marcus_v",
            "finder_secret_question": "What metal charm is clipped to the navy lanyard?",
            "finder_secret_answer": "brass star charm",
            "accent": "#d97706",
            "sub": "ID Card • Navy Lanyard • Redacted ID",
        },
        # --- PAIR 2: Leather Wallet (Active High Match) ---
        {
            "case_code": "CASE-L102",
            "kind": "lost",
            "title": "Brown Bellroy Leather Bifold Wallet",
            "description": "Misplaced my brown Bellroy leather bifold wallet in Engineering Quad Room 302. Has a faded coffee stain inside, Visa card 4532-8810-2219-4410, and initials 'J.K.' stamped inside.",
            "campus_zone": "engineering_quad",
            "event_time": now - timedelta(hours=12),
            "reporter_name": "Jordan Kim",
            "reporter_contact": "jkim@campus.edu",
            "accent": "#92400e",
            "sub": "Bellroy Wallet • Brown • Initials J.K.",
        },
        {
            "case_code": "CASE-F202",
            "kind": "found",
            "title": "Found Brown Bellroy Leather Wallet",
            "description": "Turned in a brown Bellroy bifold wallet found under a desk in Engineering Quad. Contains a bank card 4532-8810-2219-4410, initials 'J.K.' embossed inside, and a faint coffee mark.",
            "campus_zone": "engineering_quad",
            "event_time": now - timedelta(hours=10),
            "reporter_name": "Priya Nair",
            "reporter_contact": "pnair@campus.edu",
            "finder_secret_question": "What two letters are stamped inside the leather fold?",
            "finder_secret_answer": "J.K.",
            "accent": "#b45309",
            "sub": "Bellroy Wallet • Redacted Card • Eng Quad",
        },
        # --- PAIR 3: iPhone (Already Handed Over for stats!) ---
        {
            "case_code": "CASE-L103",
            "kind": "lost",
            "title": "Silver Apple iPhone 15 Pro in Olive Case",
            "description": "Left my silver Apple iPhone 15 Pro in a matte olive silicone case with a cracked bottom-left screen protector and mountain sticker on back in Science Hall.",
            "campus_zone": "science_hall",
            "event_time": now - timedelta(hours=30),
            "reporter_name": "Liam O'Connor",
            "reporter_contact": "liam.oc@campus.edu",
            "accent": "#047857",
            "sub": "iPhone 15 Pro • Olive Case • Mountain Sticker",
            "handover_done": True,
        },
        {
            "case_code": "CASE-F203",
            "kind": "found",
            "title": "Found Silver iPhone 15 Pro (Olive Case)",
            "description": "Found a silver Apple iPhone 15 Pro inside an olive green case with a mountain peak sticker on the back and small crack on bottom-left protector at Science Hall.",
            "campus_zone": "science_hall",
            "event_time": now - timedelta(hours=28),
            "reporter_name": "Sofia Alvarez",
            "reporter_contact": "@sofia_a",
            "finder_secret_question": "What sticker is on the back of the olive phone case?",
            "finder_secret_answer": "mountain sticker",
            "accent": "#059669",
            "sub": "iPhone 15 Pro • Verified & Handed Over",
            "handover_done": True,
        },
        # --- PAIR 4: Earbuds (Already Handed Over for stats!) ---
        {
            "case_code": "CASE-L104",
            "kind": "lost",
            "title": "White Apple AirPods Pro 2nd Gen",
            "description": "Lost white Apple AirPods Pro charging case with a yellow Pikachu silicone sleeve and 'SUNNY' written in black marker near Central Cafeteria.",
            "campus_zone": "cafeteria",
            "event_time": now - timedelta(hours=40),
            "reporter_name": "Sunny Park",
            "reporter_contact": "spark@campus.edu",
            "accent": "#ca8a04",
            "sub": "AirPods Pro • Yellow Sleeve • SUNNY",
            "handover_done": True,
        },
        {
            "case_code": "CASE-F204",
            "kind": "found",
            "title": "Found White AirPods Pro in Yellow Case",
            "description": "Found white Apple AirPods Pro inside a yellow Pikachu sleeve with 'SUNNY' marked on the side by the Cafeteria tray return.",
            "campus_zone": "cafeteria",
            "event_time": now - timedelta(hours=38),
            "reporter_name": "Noah Brooks",
            "reporter_contact": "nbrooks@campus.edu",
            "finder_secret_question": "What name is written in black marker on the case?",
            "finder_secret_answer": "SUNNY",
            "accent": "#eab308",
            "sub": "AirPods Pro • Returned to Owner",
            "handover_done": True,
        },
        # --- PAIR 5: Textbook (Active Medium/High Match) ---
        {
            "case_code": "CASE-L105",
            "kind": "lost",
            "title": "MIT Press Introduction to Algorithms Textbook",
            "description": "Forgot my hardcover MIT Press 'Introduction to Algorithms' textbook (white and red cover) with neon green sticky tabs on Chapter 15 and dog-eared page 402 at Main Library.",
            "campus_zone": "main_library",
            "event_time": now - timedelta(hours=9),
            "reporter_name": "Aarav Mehta",
            "reporter_contact": "amehta@campus.edu",
            "accent": "#dc2626",
            "sub": "CLRS Textbook • Sticky Tabs • Ch. 15",
        },
        {
            "case_code": "CASE-F205",
            "kind": "found",
            "title": "Found Algorithms Hardcover Book (MIT Press)",
            "description": "Picked up a white and red MIT Press 'Introduction to Algorithms' textbook left on a table at Main Library 3rd floor. Has neon green sticky tabs in the middle.",
            "campus_zone": "main_library",
            "event_time": now - timedelta(hours=7),
            "reporter_name": "Chloe Bennett",
            "reporter_contact": "@chloe_b",
            "finder_secret_question": "What colour are the sticky tabs marking the chapters?",
            "finder_secret_answer": "neon green",
            "accent": "#ef4444",
            "sub": "Algorithms Book • Main Library • Tabs",
        },
        # --- PAIR 6: Keys (Active Match across adjacent zones) ---
        {
            "case_code": "CASE-L106",
            "kind": "lost",
            "title": "Honda Car Key Fob & Red Carabiner",
            "description": "Lost my black Honda car key fob attached to a red climbing carabiner with two silver brass dorm keys and a blue Tile tracker near Campus Rec Center.",
            "campus_zone": "gymnasium",
            "event_time": now - timedelta(hours=6),
            "reporter_name": "Tyler Jenkins",
            "reporter_contact": "tjenkins@campus.edu",
            "accent": "#be123c",
            "sub": "Honda Key Fob • Red Carabiner • Tile",
        },
        {
            "case_code": "CASE-F206",
            "kind": "found",
            "title": "Found Black Honda Key Fob on Red Carabiner",
            "description": "Found a Honda key fob with two silver keys and a blue Tile tracker clipped to a red carabiner on the path between Rec Center and Student Union.",
            "campus_zone": "student_union",
            "event_time": now - timedelta(hours=4),
            "reporter_name": "Hannah Lin",
            "reporter_contact": "hlin@campus.edu",
            "finder_secret_question": "What brand is the blue Bluetooth tracker on the keyring?",
            "finder_secret_answer": "Tile",
            "accent": "#e11d48",
            "sub": "Honda Keys • Red Carabiner • Student Union",
        },
        # --- PAIR 7: Near-duplicate Lost Report (triggers Duplicate Detector!) ---
        {
            "case_code": "CASE-L107",
            "kind": "lost",
            "title": "Lost Brown Bellroy Bifold Wallet (Eng Quad)",
            "description": "Duplicate submission from mobile: lost brown Bellroy leather bifold wallet in Engineering Quad with initials 'J.K.' and coffee stain.",
            "campus_zone": "engineering_quad",
            "event_time": now - timedelta(hours=11),
            "reporter_name": "Jordan Kim",
            "reporter_contact": "jkim@campus.edu",
            "accent": "#78350f",
            "sub": "Duplicate Report • Bellroy Wallet",
        },
        # --- Remaining 7 standalone realistic items (totalling 20 items) ---
        {
            "case_code": "CASE-L108",
            "kind": "lost",
            "title": "Black Samsung Galaxy S24 Phone",
            "description": "Lost black Samsung Galaxy S24 in a clear MagSafe case with a tiny dent on top corner near North Residence Hall bike racks.",
            "campus_zone": "dorm_north",
            "event_time": now - timedelta(hours=22),
            "reporter_name": "Zane Malik",
            "reporter_contact": "zmalik@campus.edu",
            "accent": "#334155",
            "sub": "Galaxy S24 • Clear Case • North Dorm",
        },
        {
            "case_code": "CASE-L109",
            "kind": "lost",
            "title": "Pearson Organic Chemistry Textbook",
            "description": "Blue Pearson Organic Chemistry 8th Edition paperback with handwritten formula notes on the inside cover, lost at Science Hall.",
            "campus_zone": "science_hall",
            "event_time": now - timedelta(hours=36),
            "reporter_name": "Maya Singh",
            "reporter_contact": "msingh@campus.edu",
            "accent": "#0284c7",
            "sub": "Organic Chem Book • Blue • Science Hall",
        },
        {
            "case_code": "CASE-L110",
            "kind": "lost",
            "title": "Silver Yale Dorm Room Keys & Green Tag",
            "description": "Ring with two silver Yale keys and a green plastic tag reading 'ROOM 414B' dropped near Campus Transit Hub bus bay 3.",
            "campus_zone": "transit_hub",
            "event_time": now - timedelta(hours=5),
            "reporter_name": "Lucas Reed",
            "reporter_contact": "lreed@campus.edu",
            "accent": "#15803d",
            "sub": "Yale Keys • Green Tag • Transit Hub",
        },
        {
            "case_code": "CASE-F207",
            "kind": "found",
            "title": "Found Black Fossil Leather Cardholder Wallet",
            "description": "Found a slim black Fossil leather cardholder wallet containing a metro transit pass at Campus Transit Hub bench.",
            "campus_zone": "transit_hub",
            "event_time": now - timedelta(hours=14),
            "reporter_name": "Olivia Grant",
            "reporter_contact": "@olivia_g",
            "finder_secret_question": "What brand is embossed on the front of the black cardholder?",
            "finder_secret_answer": "Fossil",
            "accent": "#1e293b",
            "sub": "Fossil Cardholder • Black • Transit Hub",
        },
        {
            "case_code": "CASE-F208",
            "kind": "found",
            "title": "Found Navy Bose QuietComfort Earbuds Case",
            "description": "Found a dark navy Bose QuietComfort wireless earbuds case with one scuff on the lid inside South Residence Hall laundry room.",
            "campus_zone": "dorm_south",
            "event_time": now - timedelta(hours=19),
            "reporter_name": "Ethan Cole",
            "reporter_contact": "ecole@campus.edu",
            "finder_secret_question": "Which room in South Residence Hall was it left in?",
            "finder_secret_answer": "laundry room",
            "accent": "#1e3a8a",
            "sub": "Bose Earbuds • Navy • South Dorm",
        },
        {
            "case_code": "CASE-F209",
            "kind": "found",
            "title": "Found Pink HydroFlask Water Bottle (32oz)",
            "description": "Found a bright pink 32oz HydroFlask bottle covered in robotics club and national park stickers at Campus Rec Center court 2.",
            "campus_zone": "gymnasium",
            "event_time": now - timedelta(hours=8),
            "reporter_name": "Grace Wu",
            "reporter_contact": "gwu@campus.edu",
            "finder_secret_question": "Name one club sticker on the pink HydroFlask.",
            "finder_secret_answer": "robotics club",
            "accent": "#db2777",
            "sub": "HydroFlask 32oz • Pink • Stickers",
        },
        {
            "case_code": "CASE-F210",
            "kind": "found",
            "title": "Found Faculty Access Badge (Red Lanyard)",
            "description": "Found a white campus access badge (ID 77103942) on a red university lanyard near Campus Safety HQ walkway.",
            "campus_zone": "security_hq",
            "event_time": now - timedelta(hours=3),
            "reporter_name": "Officer Rivera",
            "reporter_contact": "safety@campus.edu",
            "finder_secret_question": "What colour is the lanyard attached to the badge?",
            "finder_secret_answer": "red",
            "accent": "#b91c1c",
            "sub": "Access Badge • Red Lanyard • Redacted ID",
        },
    ]


def seed_database(db: Session, force: bool = False) -> int:
    if not force and db.query(ItemReport).count() > 0:
        return 0

    if force:
        db.query(AgentTraceEvent).delete()
        db.query(AuditLog).delete()
        db.query(VerificationSession).delete()
        db.query(MatchCandidate).delete()
        db.query(ItemReport).delete()
        db.commit()

    now = datetime.now(timezone.utc)
    specs = _build_seed_specs(now)
    created_items: list[ItemReport] = []
    handover_flags: dict[int, bool] = {}

    for spec in specs:
        svg_content = create_evidence_svg(
            title=spec["title"],
            subtitle=spec["sub"],
            accent=spec["accent"],
            badge=f"{spec['kind'].upper()} • {spec['case_code']}",
        )
        img_name = f"seed_{spec['case_code'].lower()}.svg"
        (Path(settings.upload_dir) / img_name).write_text(svg_content, encoding="utf-8")

        intake_out = intake_agent.run(
            IntakeInput(
                kind=spec["kind"],
                title=spec["title"],
                description=spec["description"],
                campus_zone=spec["campus_zone"],
                event_time=spec["event_time"],
                finder_secret_question=spec.get("finder_secret_question"),
                finder_secret_answer=spec.get("finder_secret_answer"),
            )
        )
        item = ItemReport(
            case_code=spec["case_code"],
            kind=spec["kind"],
            title=spec["title"],
            raw_description=spec["description"],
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
            image_url=f"/uploads/{img_name}",
            campus_zone=spec["campus_zone"],
            event_time=spec["event_time"],
            reporter_name=spec["reporter_name"],
            reporter_contact=spec["reporter_contact"],
            finder_secret_question=spec.get("finder_secret_question"),
            finder_secret_answer=spec.get("finder_secret_answer"),
            status="Reported",
            created_at=spec["event_time"],
        )
        db.add(item)
        db.flush()
        created_items.append(item)
        handover_flags[item.id] = bool(spec.get("handover_done"))

    # Run Matcher over seeded lost items against found pool
    lost_items = [i for i in created_items if i.kind == "lost"]
    found_items = [i for i in created_items if i.kind == "found"]

    for lost in lost_items:
        m_out = matcher_agent.run(lost, opposite_pool=found_items, top_k=2)
        for mr in m_out.top_matches:
            if mr.score < settings.match_threshold:
                continue
            found = next(f for f in found_items if f.id == mr.found_item_id)
            match_row = MatchCandidate(
                lost_item_id=lost.id,
                found_item_id=found.id,
                score=mr.score,
                confidence=mr.confidence,
                signal_breakdown=mr.signals.model_dump(),
                explanations=mr.explanations.model_dump(),
                status="Verification Ready",
            )
            db.add(match_row)
            db.flush()

            if lost.status == "Reported":
                lost.status = "Matched"
            if found.status == "Reported":
                found.status = "Matched"

            q_out = verifier_agent.generate_questions(match_row, lost, found)
            v_session = VerificationSession(
                match_id=match_row.id,
                questions=[q.model_dump() for q in q_out.questions],
                attempts_used=0,
                max_attempts=settings.max_verification_attempts,
                status="Active",
            )
            db.add(v_session)
            db.flush()

            if handover_flags.get(lost.id) and handover_flags.get(found.id):
                v_session.status = "Passed"
                v_session.attempts_used = 1
                handover_agent.create_handover(db, match_row, lost, found, actor="seed_pipeline")
                rec = handover_agent.complete_handover(db, match_row, lost, found, actor="seed_pipeline")
                # Realistic recovery times (~2.5h and ~4.0h)
                rec.handed_over_at = lost.created_at + timedelta(hours=2.5)
                lost.recovered_at = rec.handed_over_at
                found.recovered_at = rec.handed_over_at
            else:
                dispatches = notifier_agent.build_dispatches("match_found", match_row, lost, found)
                notifier_agent.persist_dispatches(db, match_row.id, dispatches)

    db.add(
        AgentTraceEvent(
            run_id="seed-init",
            agent_name="Orchestrator",
            state="SEED_READY",
            message=f"Initialized Campus Case Board with {len(created_items)} realistic items across 10 campus zones.",
            payload={"count": len(created_items)},
        )
    )
    db.commit()
    return len(created_items)


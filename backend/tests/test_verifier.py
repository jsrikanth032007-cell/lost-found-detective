from __future__ import annotations

from datetime import datetime, timezone

from app.agents.intake import intake_agent
from app.agents.verifier import verifier_agent
from app.models import ItemReport, MatchCandidate, VerificationSession
from app.routers.helpers import item_to_public
from app.schemas import AnswerSubmission, IntakeInput


def _build_pair(db_session):
    now = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
    lost_in = IntakeInput(
        kind="lost",
        title="Black Sony XM5 Earbuds",
        description="Lost black Sony WF-1000XM5 earbuds with astronaut cat sticker and 'MIRA-22' inside. Contact mira@campus.edu 555-999-1234.",
        campus_zone="main_library",
        event_time=now,
    )
    found_in = IntakeInput(
        kind="found",
        title="Found Sony Earbuds Case",
        description="Found black Sony earbuds case with astronaut cat sticker and 'MIRA-22' engraving.",
        campus_zone="student_union",
        event_time=now,
        finder_secret_question="What animal sticker is on the lid?",
        finder_secret_answer="astronaut cat",
    )

    l_out = intake_agent.run(lost_in)
    f_out = intake_agent.run(found_in)

    lost = ItemReport(
        case_code="CASE-L900",
        kind="lost",
        title=lost_in.title,
        raw_description=lost_in.description,
        public_description=l_out.public_description,
        category=l_out.attributes.category,
        brand=l_out.attributes.brand,
        colours=l_out.attributes.colours,
        distinctive_marks=l_out.attributes.distinctive_marks,
        visible_text=l_out.redacted_visible_text,
        condition=l_out.attributes.condition,
        private_details=l_out.attributes.private_details,
        redactions=l_out.redactions,
        embedding=l_out.embedding,
        campus_zone="main_library",
        event_time=now,
        reporter_name="Mira Chen",
        reporter_contact="mira@campus.edu",
    )
    found = ItemReport(
        case_code="CASE-F900",
        kind="found",
        title=found_in.title,
        raw_description=found_in.description,
        public_description=f_out.public_description,
        category=f_out.attributes.category,
        brand=f_out.attributes.brand,
        colours=f_out.attributes.colours,
        distinctive_marks=f_out.attributes.distinctive_marks,
        visible_text=f_out.redacted_visible_text,
        condition=f_out.attributes.condition,
        private_details=f_out.attributes.private_details,
        redactions=f_out.redactions,
        embedding=f_out.embedding,
        campus_zone="student_union",
        event_time=now,
        reporter_name="Devon Patel",
        reporter_contact="@devon",
        finder_secret_question=found_in.finder_secret_question,
        finder_secret_answer=found_in.finder_secret_answer,
    )
    db_session.add_all([lost, found])
    db_session.flush()

    match = MatchCandidate(
        lost_item_id=lost.id,
        found_item_id=found.id,
        score=0.88,
        confidence="High",
        signal_breakdown={},
        explanations={},
        status="Verification Ready",
    )
    db_session.add(match)
    db_session.flush()
    return lost, found, match


def test_intake_redaction_and_public_privacy(db_session):
    lost, found, _ = _build_pair(db_session)
    assert "[REDACTED-EMAIL]" in lost.public_description
    assert "[REDACTED-PHONE]" in lost.public_description
    assert "mira@campus.edu" not in lost.public_description

    pub = item_to_public(found).model_dump()
    assert "reporter_contact" not in pub
    assert "finder_secret_answer" not in pub
    assert "private_details" not in pub


def test_verifier_generates_questions_and_passes_valid_answers(db_session):
    lost, found, match = _build_pair(db_session)
    q_out = verifier_agent.generate_questions(match, lost, found)
    assert len(q_out.questions) == 4
    assert any(q.source == "finder_secret" for q in q_out.questions)

    session = VerificationSession(
        match_id=match.id,
        questions=[q.model_dump() for q in q_out.questions],
        attempts_used=0,
        max_attempts=3,
        status="Active",
    )
    db_session.add(session)
    db_session.flush()

    answers = [
        AnswerSubmission(question_id=q.id, answer=q.expected_answer)
        for q in q_out.questions
    ]
    grade = verifier_agent.grade_submission(session, match, lost, found, answers)
    assert grade.passed is True
    assert grade.escalated is False
    assert grade.average_score >= 0.75
    assert session.status == "Passed"


def test_verifier_rate_limit_and_escalation(db_session):
    lost, found, match = _build_pair(db_session)
    q_out = verifier_agent.generate_questions(match, lost, found)
    session = VerificationSession(
        match_id=match.id,
        questions=[q.model_dump() for q in q_out.questions],
        attempts_used=0,
        max_attempts=3,
        status="Active",
    )
    db_session.add(session)
    db_session.flush()

    wrong_answers_list = [
        [AnswerSubmission(question_id=q.id, answer=f"wrong guess {i}") for q in q_out.questions]
        for i in range(1, 5)
    ]

    r1 = verifier_agent.grade_submission(session, match, lost, found, wrong_answers_list[0])
    assert r1.passed is False and r1.escalated is False and r1.attempts_used == 1

    r2 = verifier_agent.grade_submission(session, match, lost, found, wrong_answers_list[1])
    assert r2.passed is False and r2.escalated is False and r2.attempts_used == 2

    r3 = verifier_agent.grade_submission(session, match, lost, found, wrong_answers_list[2])
    assert r3.passed is False and r3.escalated is True and r3.attempts_used == 3
    assert session.status == "Escalated"

    # 4th attempt is blocked immediately
    r4 = verifier_agent.grade_submission(session, match, lost, found, wrong_answers_list[3])
    assert r4.passed is False and r4.escalated is True
    assert "Max verification attempts exceeded" in r4.abuse_flags


def test_verifier_abuse_detection_copy_paste(db_session):
    lost, found, match = _build_pair(db_session)
    q_out = verifier_agent.generate_questions(match, lost, found)
    session = VerificationSession(
        match_id=match.id,
        questions=[q.model_dump() for q in q_out.questions],
        attempts_used=0,
        max_attempts=3,
        status="Active",
    )
    db_session.add(session)
    db_session.flush()

    copy_answers = [
        AnswerSubmission(question_id=q.id, answer=found.public_description)
        for q in q_out.questions
    ]
    res = verifier_agent.grade_submission(session, match, lost, found, copy_answers)
    assert res.passed is False
    assert "Attempted copy-paste of public listing text" in res.abuse_flags


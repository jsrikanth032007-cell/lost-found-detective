from __future__ import annotations

import re
from app.ai_client import ai_client
from app.config import settings
from app.models import ItemReport, MatchCandidate, VerificationSession
from app.schemas import (
    AnswerSubmission,
    GradedQuestion,
    VerificationQuestion,
    VerifierGradeOutput,
    VerifierQuestionsOutput,
)


class VerifierAgent:
    """Generates private ownership questions, grades answers, and enforces abuse protection."""

    name = "Verifier"

    def generate_questions(
        self,
        match: MatchCandidate,
        lost_item: ItemReport,
        found_item: ItemReport,
    ) -> VerifierQuestionsOutput:
        questions = ai_client.generate_verification_questions(
            item_title=found_item.title,
            category=found_item.category,
            found_private_details=found_item.private_details or [],
            lost_private_details=lost_item.private_details or [],
            found_marks=found_item.distinctive_marks or [],
            found_visible_text=found_item.visible_text or "",
            found_brand=found_item.brand or "Unknown",
            found_colours=found_item.colours or [],
            finder_secret_question=found_item.finder_secret_question,
            finder_secret_answer=found_item.finder_secret_answer,
        )
        return VerifierQuestionsOutput(match_id=match.id, questions=questions)

    def detect_abuse(
        self,
        session: VerificationSession,
        found_item: ItemReport,
        submitted_texts: list[str],
    ) -> list[str]:
        flags = list(session.abuse_flags or [])
        normalized = [" ".join(t.lower().split()) for t in submitted_texts if t.strip()]

        # 1. Repeating exact same answers from a prior failed attempt
        if session.previous_answers and normalized in session.previous_answers:
            flag = "Repeated identical answer set across attempts"
            if flag not in flags:
                flags.append(flag)

        # 2. Low-effort / gibberish answers
        if not normalized or all(len(t) < 2 for t in normalized) or any(
            re.fullmatch(r"(.)\1{4,}", t) for t in normalized
        ):
            flag = "Low-effort or gibberish answer pattern"
            if flag not in flags:
                flags.append(flag)

        # 3. Copy-pasting the public listing summary verbatim
        public_blob = " ".join((found_item.public_description or "").lower().split())
        if public_blob and len(public_blob) > 25:
            for ans in normalized:
                if (len(ans) >= 45 and ans in public_blob) or (
                    len(ans) >= int(len(public_blob) * 0.75) and ans in public_blob
                ):
                    flag = "Attempted copy-paste of public listing text"
                    if flag not in flags:
                        flags.append(flag)
                    break

        return flags

    def grade_submission(
        self,
        session: VerificationSession,
        match: MatchCandidate,
        lost_item: ItemReport,
        found_item: ItemReport,
        answers: list[AnswerSubmission],
    ) -> VerifierGradeOutput:
        if session.status == "Escalated" or session.attempts_used >= session.max_attempts:
            return VerifierGradeOutput(
                match_id=match.id,
                passed=False,
                average_score=0.0,
                attempts_used=session.attempts_used,
                max_attempts=session.max_attempts,
                escalated=True,
                abuse_flags=list(session.abuse_flags or []) + ["Max verification attempts exceeded"],
                per_question=[],
                summary="Verification is locked and escalated to campus security staff.",
            )

        q_map = {q["id"]: VerificationQuestion(**q) for q in (session.questions or [])}
        answer_map = {a.question_id: a.answer for a in answers}
        submitted_texts = [answer_map.get(qid, "") for qid in q_map]

        abuse_flags = self.detect_abuse(session, found_item, submitted_texts)

        graded: list[GradedQuestion] = []
        for qid, q in q_map.items():
            user_ans = answer_map.get(qid, "")
            score, q_passed, reason = ai_client.grade_answer(
                question_prompt=q.prompt,
                expected_answer=q.expected_answer,
                user_answer=user_ans,
            )
            graded.append(
                GradedQuestion(
                    question_id=qid,
                    prompt=q.prompt,
                    score=score,
                    passed=q_passed,
                    reason=reason,
                )
            )

        avg_score = round(sum(g.score for g in graded) / max(1, len(graded)), 4)
        passed_count = sum(1 for g in graded if g.passed)
        secret_q = next((g for g in graded if g.question_id == "finder_secret"), None)
        secret_ok = True if secret_q is None else secret_q.passed or avg_score >= 0.65

        overall_passed = (
            avg_score >= 0.55
            and passed_count >= max(2, len(graded) - 1)
            and secret_ok
            and "Attempted copy-paste of public listing text" not in abuse_flags
        )

        attempts_used = session.attempts_used + 1
        prev = list(session.previous_answers or [])
        prev.append([" ".join(t.lower().split()) for t in submitted_texts if t.strip()])
        session.previous_answers = prev
        session.attempts_used = attempts_used
        session.abuse_flags = abuse_flags

        escalated = False
        if overall_passed:
            session.status = "Passed"
            summary = f"Ownership verified ({int(avg_score * 100)}% match across {passed_count}/{len(graded)} questions)."
        else:
            if attempts_used >= session.max_attempts or len(abuse_flags) >= 2:
                session.status = "Escalated"
                escalated = True
                summary = (
                    f"Verification failed after {attempts_used}/{session.max_attempts} attempts. "
                    "Case escalated to Campus Security staff for manual review."
                )
            else:
                remaining = session.max_attempts - attempts_used
                summary = (
                    f"Verification did not pass ({int(avg_score * 100)}%). "
                    f"{remaining} attempt(s) remaining before staff escalation."
                )

        result = VerifierGradeOutput(
            match_id=match.id,
            passed=overall_passed,
            average_score=avg_score,
            attempts_used=attempts_used,
            max_attempts=session.max_attempts,
            escalated=escalated,
            abuse_flags=abuse_flags,
            per_question=graded,
            summary=summary,
        )
        session.last_grading = result.model_dump()
        return result


verifier_agent = VerifierAgent()

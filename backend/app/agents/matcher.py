from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Iterable

from app.ai_client import SYNONYM_MAP, tokenize
from app.campus_graph import location_proximity_score
from app.models import ItemReport
from app.schemas import (
    ConfidenceLevel,
    MatcherOutput,
    MatchResult,
    SignalBreakdown,
    SignalExplanations,
)


RELATED_CATEGORIES: list[set[str]] = [
    {"wallet", "id_card"},
    {"phone", "earbuds"},
    {"book", "bag"},
    {"keys", "bag"},
]


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a <= 1e-12 or norm_b <= 1e-12:
        return 0.0
    return max(0.0, min(1.0, dot / (norm_a * norm_b)))


def _expand_tokens(items: Iterable[str]) -> set[str]:
    tokens: set[str] = set()
    for item in items:
        for tok in tokenize(str(item)):
            tokens.add(tok)
            tokens.update(SYNONYM_MAP.get(tok, []))
    return tokens


def compute_attribute_similarity(item_a: ItemReport, item_b: ItemReport) -> tuple[float, str]:
    brand_a = (item_a.brand or "unknown").strip().lower()
    brand_b = (item_b.brand or "unknown").strip().lower()
    if brand_a == brand_b and brand_a != "unknown":
        brand_score = 1.0
    elif brand_a == "unknown" or brand_b == "unknown":
        brand_score = 0.35
    else:
        brand_score = 0.0

    col_a = _expand_tokens(item_a.colours or [])
    col_b = _expand_tokens(item_b.colours or [])
    col_score = len(col_a & col_b) / len(col_a | col_b) if (col_a and col_b) else 0.25

    marks_a = _expand_tokens(item_a.distinctive_marks or [])
    marks_b = _expand_tokens(item_b.distinctive_marks or [])
    marks_score = len(marks_a & marks_b) / len(marks_a | marks_b) if (marks_a and marks_b) else 0.2

    ocr_a = _expand_tokens([item_a.visible_text or "", item_a.condition or ""])
    ocr_b = _expand_tokens([item_b.visible_text or "", item_b.condition or ""])
    ocr_score = len(ocr_a & ocr_b) / len(ocr_a | ocr_b) if (ocr_a and ocr_b) else 0.25

    total = round(0.25 * brand_score + 0.30 * col_score + 0.30 * marks_score + 0.15 * ocr_score, 4)

    shared_colors = sorted(col_a & col_b)
    shared_marks = sorted(marks_a & marks_b)
    notes: list[str] = []
    if brand_score == 1.0:
        notes.append(f"matching brand ({item_a.brand})")
    if shared_colors:
        notes.append(f"colours ({', '.join(shared_colors[:3])})")
    if shared_marks:
        notes.append(f"shared marks ({', '.join(shared_marks[:3])})")
    explanation = "Visual match on " + ", ".join(notes) + "." if notes else "Limited visual attribute overlap."
    return total, explanation


def compute_time_plausibility(lost_time: datetime, found_time: datetime) -> tuple[float, str]:
    lost_utc = _ensure_utc(lost_time)
    found_utc = _ensure_utc(found_time)
    delta = found_utc - lost_utc

    if delta < -timedelta(minutes=15):
        hours_before = abs(delta.total_seconds()) / 3600.0
        return 0.0, f"Implausible timeline: found {hours_before:.1f}h before reported loss."

    delta_hours = max(0.0, delta.total_seconds() / 3600.0)
    score = round(math.exp(-delta_hours / 72.0), 4)
    if delta_hours < 1.0:
        return score, f"Found ~{int(delta_hours * 60)}m after loss (highly plausible)."
    return score, f"Found {delta_hours:.1f}h after loss (exponential decay applied)."


def compute_category_score(cat_a: str, cat_b: str) -> tuple[float, str]:
    a = (cat_a or "other").lower()
    b = (cat_b or "other").lower()
    if a == b:
        return 1.0, f"Exact category match ({a.replace('_', ' ')})."
    for group in RELATED_CATEGORIES:
        if a in group and b in group:
            return 0.35, f"Related categories ({a.replace('_', ' ')} ↔ {b.replace('_', ' ')})."
    return 0.0, f"Category mismatch ({a.replace('_', ' ')} vs {b.replace('_', ' ')})."


def confidence_label(score: float) -> ConfidenceLevel:
    if score >= 0.75:
        return "High"
    if score >= 0.55:
        return "Medium"
    return "Low"


class MatcherAgent:
    """Scores new reports against the opposite pool using the 5-signal weighted formula."""

    name = "Matcher"

    WEIGHTS = {
        "text_embedding": 0.35,
        "image_attributes": 0.25,
        "location_proximity": 0.20,
        "time_plausibility": 0.10,
        "category": 0.10,
    }

    def score_pair(self, lost_item: ItemReport, found_item: ItemReport) -> MatchResult:
        text_sim = round(cosine_similarity(lost_item.embedding or [], found_item.embedding or []), 4)
        attr_sim, attr_exp = compute_attribute_similarity(lost_item, found_item)
        loc_sim, _hops, loc_exp = location_proximity_score(lost_item.campus_zone, found_item.campus_zone)
        time_sim, time_exp = compute_time_plausibility(lost_item.event_time, found_item.event_time)
        cat_sim, cat_exp = compute_category_score(lost_item.category, found_item.category)

        weighted = round(
            self.WEIGHTS["text_embedding"] * text_sim
            + self.WEIGHTS["image_attributes"] * attr_sim
            + self.WEIGHTS["location_proximity"] * loc_sim
            + self.WEIGHTS["time_plausibility"] * time_sim
            + self.WEIGHTS["category"] * cat_sim,
            4,
        )
        conf = confidence_label(weighted)
        text_exp = f"Semantic description & OCR embedding cosine = {int(text_sim * 100)}%."
        summary = (
            f"{conf} confidence ({int(weighted * 100)}%): "
            f"Text {int(text_sim*100)}%, Visual {int(attr_sim*100)}%, "
            f"Zone {int(loc_sim*100)}%, Time {int(time_sim*100)}%, Category {int(cat_sim*100)}%."
        )

        return MatchResult(
            lost_item_id=lost_item.id,
            found_item_id=found_item.id,
            score=weighted,
            confidence=conf,
            signals=SignalBreakdown(
                text_embedding=text_sim,
                image_attributes=attr_sim,
                location_proximity=loc_sim,
                time_plausibility=time_sim,
                category=cat_sim,
            ),
            explanations=SignalExplanations(
                text_embedding=text_exp,
                image_attributes=attr_exp,
                location_proximity=loc_exp,
                time_plausibility=time_exp,
                category=cat_exp,
                summary=summary,
            ),
        )

    def find_duplicates(self, source_item: ItemReport, same_pool: list[ItemReport]) -> list[dict]:
        """Find top near-duplicate reports in the same pool for a given source item."""
        duplicates: list[dict] = []
        for other in same_pool:
            if other.id == source_item.id or other.status == "Handed over":
                continue
            cat_sim, _ = compute_category_score(source_item.category, other.category)
            if cat_sim == 0.0:
                continue
            emb_sim = cosine_similarity(source_item.embedding or [], other.embedding or [])
            attr_sim, _ = compute_attribute_similarity(source_item, other)
            dup_score = round(0.5 * emb_sim + 0.3 * attr_sim + 0.2 * cat_sim, 4)
            if dup_score >= 0.72:
                duplicates.append(
                    {
                        "source_id": source_item.id,
                        "source_code": source_item.case_code,
                        "duplicate_id": other.id,
                        "duplicate_code": other.case_code,
                        "title": other.title,
                        "similarity": dup_score,
                    }
                )
        duplicates.sort(key=lambda d: d["similarity"], reverse=True)
        return duplicates[:3]

    def find_all_duplicates(self, pool: list[ItemReport]) -> list[dict]:
        """Scan an entire pool in O(N*(N-1)/2) with category pruning to avoid duplicate pair work."""
        active = [item for item in pool if item.status != "Handed over"]
        duplicates: list[dict] = []
        for i in range(len(active)):
            item_a = active[i]
            for j in range(i + 1, len(active)):
                item_b = active[j]
                cat_sim, _ = compute_category_score(item_a.category, item_b.category)
                if cat_sim == 0.0:
                    continue
                emb_sim = cosine_similarity(item_a.embedding or [], item_b.embedding or [])
                if emb_sim < 0.45:
                    continue
                attr_sim, _ = compute_attribute_similarity(item_a, item_b)
                dup_score = round(0.5 * emb_sim + 0.3 * attr_sim + 0.2 * cat_sim, 4)
                if dup_score >= 0.72:
                    duplicates.append(
                        {
                            "source_id": item_a.id,
                            "source_code": item_a.case_code,
                            "duplicate_id": item_b.id,
                            "duplicate_code": item_b.case_code,
                            "title": item_b.title,
                            "similarity": dup_score,
                        }
                    )
        duplicates.sort(key=lambda d: d["similarity"], reverse=True)
        return duplicates

    def run(
        self,
        source_item: ItemReport,
        opposite_pool: list[ItemReport],
        same_pool: list[ItemReport] | None = None,
        top_k: int = 3,
    ) -> MatcherOutput:
        results: list[MatchResult] = []
        for candidate in opposite_pool:
            if candidate.status in {"Handed over"}:
                continue
            if source_item.kind == "lost":
                res = self.score_pair(source_item, candidate)
            else:
                res = self.score_pair(candidate, source_item)
            results.append(res)

        results.sort(key=lambda r: r.score, reverse=True)
        duplicates = self.find_duplicates(source_item, same_pool or [])

        return MatcherOutput(
            source_item_id=source_item.id,
            top_matches=results[:top_k],
            duplicate_candidates=duplicates,
        )


matcher_agent = MatcherAgent()


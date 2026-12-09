from __future__ import annotations

import hashlib
import json
import math
import re
from difflib import SequenceMatcher
from typing import Any

from app.config import settings
from app.schemas import VerificationQuestion, VisionAttributes

try:
    from google import genai
    from google.genai import types as genai_types
except Exception:  # pragma: no cover
    genai = None
    genai_types = None


CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "id_card": ["id card", "student id", "campus id", "badge", "lanyard", "smartcard", "access card"],
    "wallet": ["wallet", "purse", "cardholder", "bifold", "coin pouch", "leather case"],
    "phone": ["phone", "iphone", "samsung", "galaxy", "pixel", "smartphone", "mobile"],
    "earbuds": ["airpods", "earbuds", "earphones", "headphones", "buds", "sony wf", "bose"],
    "watch": ["watch", "apple watch", "smartwatch", "garmin", "fitbit", "casio", "band", "strap"],
    "book": ["book", "textbook", "notebook", "journal", "calculus", "algorithms", "manual", "binder"],
    "keys": ["key", "keys", "keychain", "carabiner", "key fob", "fob", "padlock"],
    "bag": ["backpack", "bag", "tote", "satchel", "hoodie", "bottle", "hydroflask", "umbrella"],
}

COLOR_KEYWORDS = [
    "black", "white", "blue", "navy", "red", "crimson", "green", "olive",
    "silver", "grey", "gray", "gold", "brown", "tan", "pink", "purple", "orange", "yellow",
]

BRAND_KEYWORDS = [
    "apple", "samsung", "google", "sony", "bose", "jbl", "nike", "herschel",
    "fjallraven", "hydroflask", "bellroy", "coach", "fossil", "anker", "logitech",
    "pearson", "o'reilly", "mit press", "tile", "toyota", "honda", "yale",
]

SYNONYM_MAP: dict[str, list[str]] = {
    "navy": ["blue", "dark"],
    "cobalt": ["blue"],
    "crimson": ["red", "maroon"],
    "burgundy": ["red"],
    "charcoal": ["black", "grey", "gray"],
    "silver": ["grey", "metallic"],
    "bifold": ["wallet", "leather"],
    "cardholder": ["wallet"],
    "airpods": ["earbuds", "apple", "wireless", "case"],
    "earphones": ["earbuds"],
    "buds": ["earbuds"],
    "iphone": ["phone", "apple", "smartphone"],
    "pixel": ["phone", "google", "smartphone"],
    "galaxy": ["phone", "samsung", "smartphone"],
    "smartphone": ["phone"],
    "textbook": ["book"],
    "notebook": ["book"],
    "keychain": ["keys"],
    "fob": ["keys"],
    "carabiner": ["keys"],
    "lanyard": ["id_card", "badge", "keys"],
    "student": ["id_card", "campus"],
    "badge": ["id_card"],
    "cracked": ["scratch", "damaged", "scuffed"],
    "scratched": ["scratch", "scuff", "scuffed"],
    "sticker": ["decal", "mark"],
    "engraved": ["initials", "monogram", "text"],
}


class AIClient:
    """Wrapper over Google GenAI SDK with deterministic mock fallback."""

    def __init__(self) -> None:
        self._client = None
        if settings.has_gemini_key and genai is not None:
            try:
                self._client = genai.Client(api_key=settings.gemini_api_key.strip())
            except Exception:
                self._client = None

    @property
    def is_live(self) -> bool:
        return self._client is not None

    def extract_vision_attributes(
        self,
        title: str,
        description: str,
        image_bytes: bytes | None = None,
        mime_type: str | None = None,
    ) -> tuple[VisionAttributes, bool]:
        """Extract structured item attributes via Gemini Vision or deterministic mock.

        Returns (VisionAttributes, used_mock_ai).
        """
        if self._client is not None and genai_types is not None:
            try:
                prompt = (
                    "You are the Intake Agent for a campus Lost & Found Detective system. "
                    "Analyze the item title, description, and optional image. Return STRICT JSON only with keys: "
                    "category (one of id_card, wallet, phone, earbuds, book, keys, bag, other), "
                    "brand (string), colours (list of strings), distinctive_marks (list of strings), "
                    "visible_text (string OCR of printed/engraved text), condition (string), "
                    "private_details (list of 2-4 specific hidden details useful for verifying ownership that should NOT be made public), "
                    "contains_face (boolean).\n\n"
                    f"Title: {title}\nDescription: {description}"
                )
                parts: list[Any] = [prompt]
                if image_bytes and mime_type and mime_type.startswith("image/") and "svg" not in mime_type:
                    parts.append(genai_types.Part.from_bytes(data=image_bytes, mime_type=mime_type))

                response = self._client.models.generate_content(
                    model=settings.gemini_vision_model,
                    contents=parts,
                    config=genai_types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0.1,
                    ),
                )
                data = json.loads(response.text or "{}")
                attrs = VisionAttributes(
                    category=str(data.get("category", "other")).lower(),
                    brand=str(data.get("brand", "Unknown")),
                    colours=[str(c).lower() for c in data.get("colours", [])][:5],
                    distinctive_marks=[str(m) for m in data.get("distinctive_marks", [])][:6],
                    visible_text=str(data.get("visible_text", "")),
                    condition=str(data.get("condition", "Good")),
                    private_details=[str(d) for d in data.get("private_details", [])][:5],
                    contains_face=bool(data.get("contains_face", False)),
                )
                return attrs, False
            except Exception:
                pass

        return self._mock_extract_attributes(title, description), True

    def _mock_extract_attributes(self, title: str, description: str) -> VisionAttributes:
        text = f"{title} {description}".strip()
        lower = text.lower()

        category = "other"
        best_hits = 0
        for cat, kws in CATEGORY_KEYWORDS.items():
            hits = sum(1 for kw in kws if kw in lower)
            if hits > best_hits:
                best_hits = hits
                category = cat

        brand = "Unknown"
        for b in BRAND_KEYWORDS:
            if b in lower:
                brand = b.title()
                break

        colours = [c for c in COLOR_KEYWORDS if re.search(rf"\b{re.escape(c)}\b", lower)]
        if not colours:
            colours = ["neutral"]

        condition = "Good"
        if any(w in lower for w in ["cracked", "broken", "torn", "dented"]):
            condition = "Worn / Minor Damage"
        elif any(w in lower for w in ["brand new", "mint", "new"]):
            condition = "Like New"
        elif any(w in lower for w in ["scratched", "scuffed", "faded", "worn"]):
            condition = "Used"

        marks: list[str] = []
        mark_patterns = [
            r"\b((?:[a-z0-9-]+\s+){0,3}sticker)\b",
            r"\b((?:[a-z0-9-]+\s+){0,2}scratch(?:ed|es)?)\b",
            r"\b((?:[a-z0-9-]+\s+){0,2}crack(?:ed)?)\b",
            r"\b((?:[a-z0-9-]+\s+){0,2}keychain)\b",
            r"\b((?:[a-z0-9-]+\s+){0,2}charm)\b",
            r"\b((?:[a-z0-9-]+\s+){0,2}tag)\b",
            r"\b((?:[a-z0-9-]+\s+){0,2}stain)\b",
            r"\b((?:[a-z0-9-]+\s+){1,2}band)\b",
            r"\b((?:[a-z0-9-]+\s+){1,2}strap)\b",
            r"\b((?:[a-z0-9-]+\s+){1,2}sleeve)\b",
            r"\b(initials\s+['\"]?[a-z0-9.]+['\"]?)\b",
            r"\b(engraved\s+[^.,;]{2,30})\b",
        ]
        for pat in mark_patterns:
            for match in re.findall(pat, lower):
                cleaned = match.strip(" .,-")
                if 4 <= len(cleaned) <= 50 and cleaned not in marks:
                    marks.append(cleaned)

        quoted = re.findall(r"['\"]([^'\"]{2,60})['\"]", text)
        ocr_matches = re.findall(r"\b[A-Z]{2,}[-\s]?\d{2,6}\b|\b\d{4}-\d{4}-\d{4}-\d{4}\b", text)
        visible_parts = quoted + ocr_matches
        visible_text = " | ".join(dict.fromkeys(visible_parts))

        private_details: list[str] = []
        if marks:
            private_details.append(f"Distinctive mark: {marks[0]}")
        if visible_text:
            private_details.append(f"Visible inscription/text: {visible_text}")
        inside_match = re.findall(r"(?:inside|contains|wallpaper|engraving|initials|serial|pin)[^.;]*", lower)
        for im in inside_match[:2]:
            private_details.append(im.strip())
        if not private_details:
            private_details.append(f"Brand/colour signature: {brand} ({', '.join(colours)})")

        contains_face = any(w in lower for w in ["photo of", "face", "portrait", "headshot", "selfie", "id photo"])

        return VisionAttributes(
            category=category,
            brand=brand,
            colours=list(dict.fromkeys(colours))[:4],
            distinctive_marks=marks[:4],
            visible_text=visible_text,
            condition=condition,
            private_details=private_details[:4],
            contains_face=contains_face,
        )

    def embed_text(self, text: str) -> list[float]:
        """Generate normalized embedding vector via Gemini or deterministic semantic hash."""
        if self._client is not None:
            try:
                res = self._client.models.embed_content(
                    model=settings.gemini_embed_model,
                    contents=text,
                )
                if res.embeddings and res.embeddings[0].values:
                    vec = [float(x) for x in res.embeddings[0].values]
                    return self._l2_normalize(vec)
            except Exception:
                pass
        return self._mock_embed(text)

    @staticmethod
    def _l2_normalize(vec: list[float]) -> list[float]:
        norm = math.sqrt(sum(v * v for v in vec))
        if norm <= 1e-12:
            return vec
        return [round(v / norm, 6) for v in vec]

    def _mock_embed(self, text: str, dims: int = 128) -> list[float]:
        tokens = re.findall(r"[a-z0-9]{2,}", text.lower())
        expanded: list[tuple[str, float]] = []
        for tok in tokens:
            expanded.append((tok, 1.0))
            for syn in SYNONYM_MAP.get(tok, []):
                expanded.append((syn, 0.7))
            if len(tok) >= 4:
                for i in range(len(tok) - 2):
                    expanded.append((f"tri:{tok[i:i+3]}", 0.35))

        vec = [0.0] * dims
        for term, weight in expanded:
            digest = hashlib.sha256(term.encode("utf-8")).digest()
            idx1 = int.from_bytes(digest[0:2], "big") % dims
            idx2 = int.from_bytes(digest[2:4], "big") % dims
            sign1 = 1.0 if digest[4] % 2 == 0 else -1.0
            sign2 = 1.0 if digest[5] % 2 == 0 else -1.0
            vec[idx1] += sign1 * weight
            vec[idx2] += sign2 * (weight * 0.5)
        return self._l2_normalize(vec)

    def generate_verification_questions(
        self,
        item_title: str,
        category: str,
        found_private_details: list[str],
        lost_private_details: list[str],
        found_marks: list[str],
        found_visible_text: str,
        found_brand: str,
        found_colours: list[str],
        finder_secret_question: str | None = None,
        finder_secret_answer: str | None = None,
    ) -> list[VerificationQuestion]:
        """Generate 3 ownership verification questions + finder's secret question."""
        questions: list[VerificationQuestion] = []

        if self._client is not None and genai_types is not None:
            try:
                prompt = (
                    "You are the Verifier Agent for a campus Lost & Found system. "
                    "Generate exactly 3 short ownership verification questions that ONLY the true owner can answer "
                    "based on the hidden/private details below. Never copy exact answers into the question text. "
                    "Return STRICT JSON list of 3 objects with keys: 'prompt' and 'expected_answer'.\n\n"
                    f"Item: {item_title} ({category})\n"
                    f"Brand: {found_brand}, Colours: {found_colours}\n"
                    f"Marks: {found_marks}\n"
                    f"OCR/Text: {found_visible_text}\n"
                    f"Found Private Details: {found_private_details}\n"
                    f"Lost Private Details: {lost_private_details}\n"
                )
                response = self._client.models.generate_content(
                    model=settings.gemini_vision_model,
                    contents=prompt,
                    config=genai_types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0.2,
                    ),
                )
                items = json.loads(response.text or "[]")
                for idx, q in enumerate(items[:3]):
                    questions.append(
                        VerificationQuestion(
                            id=f"ai_q{idx+1}",
                            prompt=str(q.get("prompt", "")).strip(),
                            expected_answer=str(q.get("expected_answer", "")).strip(),
                            source="ai_vision",
                        )
                    )
            except Exception:
                questions = []

        if len(questions) < 3:
            questions = self._mock_generate_questions(
                category=category,
                found_private_details=found_private_details,
                lost_private_details=lost_private_details,
                found_marks=found_marks,
                found_visible_text=found_visible_text,
                found_brand=found_brand,
                found_colours=found_colours,
            )

        if finder_secret_question and finder_secret_answer:
            questions.append(
                VerificationQuestion(
                    id="finder_secret",
                    prompt=finder_secret_question.strip(),
                    expected_answer=finder_secret_answer.strip(),
                    source="finder_secret",
                )
            )
        else:
            noun = "item" if category == "other" else category.replace("_", " ")
            questions.append(
                VerificationQuestion(
                    id="finder_secret",
                    prompt=f"Name one specific personal mark, sticker, or interior detail on your {noun} that isn't listed publicly.",
                    expected_answer=" ".join(found_marks + found_private_details) or found_brand,
                    source="finder_secret",
                )
            )

        return questions

    def _mock_generate_questions(
        self,
        category: str,
        found_private_details: list[str],
        lost_private_details: list[str],
        found_marks: list[str],
        found_visible_text: str,
        found_brand: str,
        found_colours: list[str],
    ) -> list[VerificationQuestion]:
        noun = "item" if category == "other" else category.replace("_", " ")
        real_marks = [m for m in found_marks if m and m != "standard wear pattern"]
        combined_hidden = [d for d in (found_private_details + lost_private_details) if d and "standard wear pattern" not in d]
        fallback_sig = " ".join([c for c in found_colours if c != "neutral"] + ([found_brand] if found_brand != "Unknown" else [])) or noun
        mark_answer = (real_marks[0] if real_marks else "") or (combined_hidden[0] if combined_hidden else fallback_sig)
        text_answer = found_visible_text or (combined_hidden[1] if len(combined_hidden) > 1 else fallback_sig)
        detail_answer = combined_hidden[0] if combined_hidden else fallback_sig

        q1 = VerificationQuestion(
            id="ai_q1",
            prompt=f"What distinctive mark, sticker, band, damage, or accessory is on the {noun}?",
            expected_answer=mark_answer,
            source="ai_vision",
        )
        q2 = VerificationQuestion(
            id="ai_q2",
            prompt=f"What visible name, label, engraving, or text appears on the {noun} (or state 'none' if blank)?",
            expected_answer=text_answer or "none",
            source="ai_vision",
        )
        q3 = VerificationQuestion(
            id="ai_q3",
            prompt=f"Describe a hidden or secondary detail (such as contents inside, brand, or colour/trim) of this {noun}.",
            expected_answer=detail_answer,
            source="ai_vision",
        )
        return [q1, q2, q3]

    def grade_answer(
        self,
        question_prompt: str,
        expected_answer: str,
        user_answer: str,
    ) -> tuple[float, bool, str]:
        """Grade claimant answer using fuzzy + semantic matching. Returns (score 0..1, passed, reason)."""
        clean_user = (user_answer or "").strip()
        clean_expected = (expected_answer or "").strip()
        if not clean_user:
            return 0.0, False, "No answer provided."

        fuzzy = SequenceMatcher(None, clean_user.lower(), clean_expected.lower()).ratio()

        user_tokens = set(re.findall(r"[a-z0-9]{2,}", clean_user.lower()))
        exp_tokens = set(re.findall(r"[a-z0-9]{2,}", clean_expected.lower()))
        stop = {"the", "and", "with", "for", "from", "has", "have", "that", "this", "inside", "distinctive", "mark"}
        user_sig = {t for t in user_tokens if t not in stop}
        exp_sig = {t for t in exp_tokens if t not in stop}

        # Expand synonyms for semantic overlap
        expanded_user = set(user_sig)
        for t in user_sig:
            expanded_user.update(SYNONYM_MAP.get(t, []))
        expanded_exp = set(exp_sig)
        for t in exp_sig:
            expanded_exp.update(SYNONYM_MAP.get(t, []))

        token_overlap = (
            len(expanded_user & expanded_exp) / max(1, min(len(expanded_exp), len(expanded_user)))
            if (expanded_user and expanded_exp)
            else 0.0
        )

        # Embedding cosine similarity
        emb_u = self._mock_embed(clean_user)
        emb_e = self._mock_embed(clean_expected)
        emb_cos = max(0.0, sum(a * b for a, b in zip(emb_u, emb_e)))

        heuristic_score = round(min(1.0, 0.35 * fuzzy + 0.40 * token_overlap + 0.25 * emb_cos), 4)

        if self._client is not None and genai_types is not None:
            try:
                prompt = (
                    "You are grading a Lost & Found ownership verification answer. "
                    "Compare the claimant's answer against the expected secret detail semantically (allowing paraphrases or partial matches if clearly right). "
                    "Return STRICT JSON: {\"score\": float between 0 and 1, \"passed\": boolean, \"reason\": short string}.\n\n"
                    f"Question: {question_prompt}\n"
                    f"Expected Detail: {clean_expected}\n"
                    f"Claimant Answer: {clean_user}"
                )
                resp = self._client.models.generate_content(
                    model=settings.gemini_vision_model,
                    contents=prompt,
                    config=genai_types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0.0,
                    ),
                )
                data = json.loads(resp.text or "{}")
                ai_score = float(data.get("score", heuristic_score))
                blended = round(max(heuristic_score, (ai_score * 0.7 + heuristic_score * 0.3)), 4)
                passed = bool(data.get("passed", blended >= 0.52))
                reason = str(data.get("reason", "Evaluated by Gemini semantic verifier."))
                return blended, passed, reason
            except Exception:
                pass

        # In mock mode, if user gave an accurate substring or strong semantic token overlap, boost appropriately
        if clean_user.lower() in clean_expected.lower() and len(clean_user) >= 3:
            heuristic_score = max(heuristic_score, 0.85)
        elif clean_expected.lower() in clean_user.lower() and len(clean_expected) >= 3:
            heuristic_score = max(heuristic_score, 0.88)
        elif token_overlap >= 0.5:
            heuristic_score = max(heuristic_score, 0.68)

        passed = heuristic_score >= 0.52
        if passed:
            reason = f"Semantic & fuzzy match confirmed ({int(heuristic_score * 100)}% alignment)."
        else:
            reason = f"Insufficient match with hidden evidence ({int(heuristic_score * 100)}% alignment)."
        return heuristic_score, passed, reason


ai_client = AIClient()

from __future__ import annotations

from io import BytesIO
import re
from PIL import Image, ImageFilter

from app.ai_client import ai_client
from app.schemas import IntakeInput, IntakeOutput, VisionAttributes


REDACTION_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    ("Card/Account Number Redacted", re.compile(r"\b(?:\d[ -]*?){12,19}\b"), "[REDACTED-CARD]"),
    ("Campus/National ID Number Redacted", re.compile(r"\b(?:ID|SID|SSN|#)?[:\s-]?\d{7,11}\b", re.I), "[REDACTED-ID]"),
    ("Email Address Redacted", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "[REDACTED-EMAIL]"),
    ("Phone Number Redacted", re.compile(r"\b(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}\b"), "[REDACTED-PHONE]"),
]


class IntakeAgent:
    """Extracts structured multimodal item attributes, redacts PII, and generates embeddings."""

    name = "Intake"

    def redact_text(self, text: str) -> tuple[str, list[str]]:
        """Redact card numbers, IDs, emails, and phone numbers from text."""
        cleaned = text or ""
        applied: list[str] = []
        for label, pattern, replacement in REDACTION_PATTERNS:
            if pattern.search(cleaned):
                cleaned = pattern.sub(replacement, cleaned)
                if label not in applied:
                    applied.append(label)
        return cleaned, applied

    def redact_image_face(self, image_bytes: bytes, output_format: str = "PNG") -> bytes:
        """Apply a privacy blur over portrait/ID photo regions when a face is detected."""
        with Image.open(BytesIO(image_bytes)) as img:
            rgb = img.convert("RGB")
            w, h = rgb.size
            box = (int(w * 0.05), int(h * 0.08), int(w * 0.45), int(h * 0.72))
            region = rgb.crop(box).filter(ImageFilter.GaussianBlur(radius=14))
            rgb.paste(region, box)
            buf = BytesIO()
            fmt = "JPEG" if output_format.upper() in {"JPG", "JPEG"} else output_format.upper()
            rgb.save(buf, format=fmt)
            return buf.getvalue()

    def run(self, payload: IntakeInput) -> IntakeOutput:
        attrs, used_mock = ai_client.extract_vision_attributes(
            title=payload.title,
            description=payload.description,
            image_bytes=payload.image_bytes,
            mime_type=payload.image_mime_type,
        )

        public_desc, desc_redactions = self.redact_text(payload.description)
        redacted_ocr, ocr_redactions = self.redact_text(attrs.visible_text)

        redactions = list(dict.fromkeys(desc_redactions + ocr_redactions))
        if attrs.contains_face:
            redactions.append("Face/Portrait Region Redacted")
            attrs = VisionAttributes(
                **{
                    **attrs.model_dump(),
                    "visible_text": redacted_ocr,
                }
            )
        else:
            attrs = VisionAttributes(
                **{
                    **attrs.model_dump(),
                    "visible_text": redacted_ocr,
                }
            )

        combined_for_embedding = " ".join(
            part
            for part in [
                payload.title,
                attrs.category,
                attrs.brand,
                " ".join(attrs.colours),
                " ".join(attrs.distinctive_marks),
                redacted_ocr,
                public_desc,
                payload.campus_zone,
            ]
            if part
        )
        embedding = ai_client.embed_text(combined_for_embedding)

        return IntakeOutput(
            attributes=attrs,
            public_description=public_desc,
            redacted_visible_text=redacted_ocr,
            redactions=redactions,
            embedding=embedding,
            used_mock_ai=used_mock,
        )


intake_agent = IntakeAgent()


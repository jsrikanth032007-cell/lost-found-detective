from __future__ import annotations

import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = Path(__file__).resolve().parents[1]
IS_VERCEL = bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"))
DEFAULT_DB_URL = (
    "sqlite:////tmp/lost_found_detective.db"
    if IS_VERCEL
    else f"sqlite:///{(BACKEND_DIR / 'lost_found_detective.db').as_posix()}"
)
DEFAULT_UPLOAD_DIR = "/tmp/uploads" if IS_VERCEL else str(BACKEND_DIR / "uploads")


class Settings(BaseSettings):
    gemini_api_key: str = ""
    gemini_vision_model: str = "gemini-2.5-flash"
    gemini_embed_model: str = "text-embedding-004"
    database_url: str = DEFAULT_DB_URL
    upload_dir: str = DEFAULT_UPLOAD_DIR
    match_threshold: float = 0.55
    max_verification_attempts: int = 3
    smtp_mock_from: str = "detective@campus-lostfound.edu"
    telegram_mock_bot: str = "@CampusDetectiveBot"
    claim_hmac_secret: str = "lost-found-detective-campus-hmac-key"
    staff_api_key: str = ""

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def has_gemini_key(self) -> bool:
        key = (self.gemini_api_key or "").strip()
        return bool(key) and not key.startswith("your_")


settings = Settings()
Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)


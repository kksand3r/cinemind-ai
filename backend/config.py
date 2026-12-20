"""Configuration for CineClub Studio backend."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

VALID_ROLES = ("viewer", "curator")

@dataclass(frozen=True)
class Settings:
    host: str = "127.0.0.1"
    port: int = 8600
    data_dir: Path = BASE_DIR / "data"
    db_path: Path = BASE_DIR / "data" / "cineclub.db"

    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "openai/gpt-4o-mini"
    openai_model: str = "gpt-4o-mini"
    llm_timeout_s: float = 25.0
    llm_max_retries: int = 1

    action_ttl_seconds: int = 600
    max_seats_per_booking: int = 6

    @property
    def force_degraded(self) -> bool:
        return os.getenv("CINEMIND_FORCE_DEGRADED", "").lower() in ("1", "true", "yes")

    @property
    def force_db_down(self) -> bool:
        return os.getenv("CINEMIND_FORCE_DB_DOWN", "").lower() in ("1", "true", "yes")

    @property
    def effective_db_path(self) -> Path:
        override = os.getenv("CINECLUB_DB_PATH", "").strip()
        return Path(override) if override else self.db_path

    @property
    def openrouter_api_key(self) -> str:
        return os.getenv("OPENROUTER_API_KEY", "").strip()

    @property
    def openai_api_key(self) -> str:
        return os.getenv("OPENAI_API_KEY", "").strip()

settings = Settings()

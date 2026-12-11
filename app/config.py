"""Settings read from environment variables (or a local .env file)."""
import os
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()


class Settings:
    def __init__(self) -> None:
        self.app_name = "ReqPilot"
        self.gemini_api_key = os.getenv("GEMINI_API_KEY", "")
        # Extraction is harder than a short chat, so the fuller model goes first and the lite one is the fallback.
        self.gemini_models = [
            m.strip()
            for m in os.getenv("GEMINI_MODELS", "gemini-3.5-flash,gemini-3.5-flash-lite").split(",")
            if m.strip()
        ]
        self.gemini_timeout_seconds = float(os.getenv("GEMINI_TIMEOUT_SECONDS", "45"))
        self.database_url = os.getenv("DATABASE_URL", "sqlite:///./reqpilot.db")


@lru_cache
def get_settings() -> Settings:
    return Settings()

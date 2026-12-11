"""Settings read from environment variables (or a local .env file)."""
import os
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()


class Settings:
    def __init__(self) -> None:
        self.app_name = "ReqPilot"
        self.gemini_api_key = os.getenv("GEMINI_API_KEY", "")
        self.gemini_models = [
            m.strip()
            for m in os.getenv("GEMINI_MODELS", "gemini-3.5-flash-lite,gemini-3.5-flash").split(",")
            if m.strip()
        ]
        self.database_url = os.getenv("DATABASE_URL", "sqlite:///./reqpilot.db")


@lru_cache
def get_settings() -> Settings:
    return Settings()

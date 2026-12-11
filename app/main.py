"""ReqPilot: turns meeting transcripts into requirements and user stories."""
from fastapi import FastAPI

from app.config import get_settings

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    description="Meeting transcript to verified requirements, user stories and acceptance criteria.",
    version="0.1.0",
)


@app.get("/api/health")
def health() -> dict:
    """Quick check that the server is up. Never returns the key itself."""
    return {
        "status": "ok",
        "app": settings.app_name,
        "gemini_configured": bool(settings.gemini_api_key),
    }

"""ReqPilot: turns meeting transcripts into requirements and user stories."""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import models  # noqa: F401  (registers the tables)
from app.config import get_settings
from app.db import Base, engine
from app.routers_extraction import router as extraction_router
from app.routers_meetings import router as meetings_router

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title=settings.app_name,
    description="Meeting transcript to verified requirements, user stories and acceptance criteria.",
    version="0.4.0",
    lifespan=lifespan,
)

app.include_router(meetings_router)
app.include_router(extraction_router)


@app.get("/api/health")
def health() -> dict:
    """Quick check that the server is up. Never returns the key itself."""
    return {
        "status": "ok",
        "app": settings.app_name,
        "gemini_configured": bool(settings.gemini_api_key),
    }

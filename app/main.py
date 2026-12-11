"""ReqPilot: turns meeting transcripts into requirements and user stories."""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import models  # noqa: F401  (registers the tables)
from app.config import get_settings
from app.db import Base, engine
from app.routers_export import router as export_router
from app.routers_extraction import router as extraction_router
from app.routers_items import router as items_router
from app.routers_meetings import router as meetings_router
from app.routers_samples import router as samples_router

settings = get_settings()
STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title=settings.app_name,
    description="Meeting transcript to verified requirements, user stories and acceptance criteria.",
    version="0.6.0",
    lifespan=lifespan,
)

app.include_router(meetings_router)
app.include_router(extraction_router)
app.include_router(items_router)
app.include_router(samples_router)
app.include_router(export_router)


@app.get("/api/health")
def health() -> dict:
    """Quick check that the server is up. Never returns the key itself."""
    return {
        "status": "ok",
        "app": settings.app_name,
        "gemini_configured": bool(settings.gemini_api_key),
    }


# The web interface. Mounted last so every /api route above takes priority.
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")

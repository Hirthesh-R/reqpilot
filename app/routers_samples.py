"""Serves the sample meeting so the UI can load it with one click."""
from pathlib import Path

from fastapi import APIRouter

router = APIRouter(prefix="/api/samples", tags=["samples"])

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "clinic_booking_meeting.txt"


@router.get("/clinic")
def clinic_sample() -> dict:
    return {
        "title": "Clinic booking kickoff",
        "client": "Meena Clinic",
        "meeting_date": "2026-12-10",
        "transcript": SAMPLE.read_text(encoding="utf-8"),
    }

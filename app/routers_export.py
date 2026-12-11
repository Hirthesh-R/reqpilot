"""Download endpoints: Jira CSV, Word and Markdown for a meeting's latest extraction."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.export import NothingToExportError, docx_bytes, jira_csv, markdown, select_items, slug
from app.models import ExtractionRun, Meeting

router = APIRouter(prefix="/api/meetings", tags=["export"])

Include = Literal["approved", "all"]


def _load(db: Session, meeting_id: int, include: str):
    meeting = db.get(Meeting, meeting_id)
    if meeting is None:
        raise HTTPException(status_code=404, detail=f"Meeting {meeting_id} not found")
    run = db.scalars(select(ExtractionRun).where(ExtractionRun.meeting_id == meeting_id)
                     .order_by(ExtractionRun.id.desc())).first()
    if run is None:
        raise HTTPException(status_code=404, detail="Extract this meeting before exporting it")
    try:
        items = select_items(run.items, include)
    except NothingToExportError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return meeting, items


def _download(content, media_type: str, filename: str) -> Response:
    return Response(content=content, media_type=media_type,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/{meeting_id}/export/jira.csv")
def export_jira(meeting_id: int, include: Include = Query("approved"), db: Session = Depends(get_db)):
    meeting, items = _load(db, meeting_id, include)
    return _download(jira_csv(meeting, items), "text/csv; charset=utf-8", f"{slug(meeting.title)}-jira.csv")


@router.get("/{meeting_id}/export/requirements.md")
def export_markdown(meeting_id: int, include: Include = Query("approved"), db: Session = Depends(get_db)):
    meeting, items = _load(db, meeting_id, include)
    return _download(markdown(meeting, items, include), "text/markdown; charset=utf-8",
                     f"{slug(meeting.title)}-requirements.md")


@router.get("/{meeting_id}/export/requirements.docx")
def export_docx(meeting_id: int, include: Include = Query("approved"), db: Session = Depends(get_db)):
    meeting, items = _load(db, meeting_id, include)
    return _download(docx_bytes(meeting, items, include),
                     "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                     f"{slug(meeting.title)}-requirements.docx")

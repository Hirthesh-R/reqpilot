"""Meetings API: save a transcript, list meetings, read one, delete one."""
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Meeting, TranscriptLine
from app.schemas import LineOut, MeetingCreate, MeetingDetail, MeetingSummary
from app.transcript import TranscriptTooLongError, parse_transcript

router = APIRouter(prefix="/api/meetings", tags=["meetings"])


def _speakers(meeting: Meeting) -> list[str]:
    seen: list[str] = []
    for line in meeting.lines:
        if line.speaker and line.speaker not in seen:
            seen.append(line.speaker)
    return seen


def _summary(meeting: Meeting) -> MeetingSummary:
    return MeetingSummary(
        id=meeting.id,
        title=meeting.title,
        client=meeting.client,
        meeting_date=meeting.meeting_date,
        created_at=meeting.created_at,
        line_count=len(meeting.lines),
        speakers=_speakers(meeting),
    )


def _detail(meeting: Meeting) -> MeetingDetail:
    return MeetingDetail(
        **_summary(meeting).model_dump(),
        lines=[LineOut.model_validate(line) for line in meeting.lines],
    )


def _get_or_404(db: Session, meeting_id: int) -> Meeting:
    meeting = db.get(Meeting, meeting_id)
    if meeting is None:
        raise HTTPException(status_code=404, detail=f"Meeting {meeting_id} not found")
    return meeting


@router.post("", response_model=MeetingDetail, status_code=status.HTTP_201_CREATED)
def create_meeting(body: MeetingCreate, db: Session = Depends(get_db)) -> MeetingDetail:
    try:
        parsed = parse_transcript(body.transcript)
    except TranscriptTooLongError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not parsed:
        raise HTTPException(status_code=400, detail="The transcript has no text lines")

    meeting = Meeting(title=body.title.strip(), client=body.client, meeting_date=body.meeting_date)
    meeting.lines = [TranscriptLine(line_no=p.line_no, speaker=p.speaker, text=p.text) for p in parsed]
    db.add(meeting)
    db.commit()
    db.refresh(meeting)
    return _detail(meeting)


@router.get("", response_model=list[MeetingSummary])
def list_meetings(db: Session = Depends(get_db)) -> list[MeetingSummary]:
    meetings = db.scalars(select(Meeting).order_by(Meeting.created_at.desc(), Meeting.id.desc())).all()
    return [_summary(m) for m in meetings]


@router.get("/{meeting_id}", response_model=MeetingDetail)
def get_meeting(meeting_id: int, db: Session = Depends(get_db)) -> MeetingDetail:
    return _detail(_get_or_404(db, meeting_id))


@router.delete("/{meeting_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_meeting(meeting_id: int, db: Session = Depends(get_db)) -> Response:
    db.delete(_get_or_404(db, meeting_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

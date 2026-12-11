"""Request and response shapes for the API."""
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class MeetingCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    client: str | None = Field(default=None, max_length=200)
    meeting_date: date | None = None
    transcript: str = Field(min_length=20, max_length=50_000)


class LineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    line_no: int
    speaker: str | None
    text: str


class MeetingSummary(BaseModel):
    id: int
    title: str
    client: str | None
    meeting_date: date | None
    created_at: datetime
    line_count: int
    speakers: list[str]


class MeetingDetail(MeetingSummary):
    lines: list[LineOut]

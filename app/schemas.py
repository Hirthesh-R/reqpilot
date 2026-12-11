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


class EvidenceOut(BaseModel):
    line: int
    quote: str
    status: str
    matched_line: int | None


class ItemOut(BaseModel):
    id: int
    kind: str
    ref: str
    verification: str
    review_status: str
    content: dict
    evidence: list[EvidenceOut]


class ExtractionSummary(BaseModel):
    requirements: int
    user_stories: int
    open_questions: int
    out_of_scope: int
    verified: int
    partial: int
    unverified: int


class ExtractionOut(BaseModel):
    meeting_id: int
    extraction_id: int
    model: str
    created_at: datetime
    summary: ExtractionSummary
    items: list[ItemOut]

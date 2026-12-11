"""Tables: meetings, their numbered transcript lines, and AI extractions with their items."""
from datetime import date, datetime

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class Meeting(Base):
    __tablename__ = "meetings"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    client: Mapped[str | None] = mapped_column(String(200))
    meeting_date: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    lines: Mapped[list["TranscriptLine"]] = relationship(
        back_populates="meeting",
        cascade="all, delete-orphan",
        order_by="TranscriptLine.line_no",
    )
    extractions: Mapped[list["ExtractionRun"]] = relationship(
        back_populates="meeting",
        cascade="all, delete-orphan",
    )


class TranscriptLine(Base):
    __tablename__ = "transcript_lines"

    id: Mapped[int] = mapped_column(primary_key=True)
    meeting_id: Mapped[int] = mapped_column(ForeignKey("meetings.id", ondelete="CASCADE"), index=True)
    line_no: Mapped[int] = mapped_column(Integer)
    speaker: Mapped[str | None] = mapped_column(String(100))
    text: Mapped[str] = mapped_column(Text)

    meeting: Mapped[Meeting] = relationship(back_populates="lines")


class ExtractionRun(Base):
    """One AI pass over a meeting. Running extraction again replaces the previous run."""

    __tablename__ = "extractions"

    id: Mapped[int] = mapped_column(primary_key=True)
    meeting_id: Mapped[int] = mapped_column(ForeignKey("meetings.id", ondelete="CASCADE"), index=True)
    model: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    meeting: Mapped[Meeting] = relationship(back_populates="extractions")
    items: Mapped[list["ExtractedItem"]] = relationship(
        back_populates="extraction",
        cascade="all, delete-orphan",
        order_by="ExtractedItem.id",
    )


class ExtractedItem(Base):
    """A requirement, user story, open question or out-of-scope note, with its checked evidence."""

    __tablename__ = "extracted_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    extraction_id: Mapped[int] = mapped_column(ForeignKey("extractions.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20))           # REQUIREMENT, USER_STORY, OPEN_QUESTION, OUT_OF_SCOPE
    ref: Mapped[str] = mapped_column(String(20))
    content: Mapped[dict] = mapped_column(JSON)
    evidence: Mapped[list] = mapped_column(JSON)
    verification: Mapped[str] = mapped_column(String(20))   # VERIFIED, PARTIAL, UNVERIFIED
    review_status: Mapped[str] = mapped_column(String(20), default="PENDING")

    extraction: Mapped[ExtractionRun] = relationship(back_populates="items")

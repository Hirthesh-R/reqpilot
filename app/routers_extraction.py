"""Runs the AI over a saved meeting, verifies every quote, and stores the result."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.contract import AiUnavailableError, Extraction, RequirementExtractor, TranscriptLineIn
from app.ai.gemini import GeminiExtractor
from app.config import get_settings
from app.db import get_db
from app.models import ExtractedItem, ExtractionRun, Meeting
from app.schemas import EvidenceOut, ExtractionOut, ExtractionSummary, ItemOut
from app.verify import check_evidence, item_status

router = APIRouter(prefix="/api/meetings", tags=["extraction"])


def get_extractor() -> RequirementExtractor:
    return GeminiExtractor(get_settings())


def _checked(evidence, transcript: dict[int, str]) -> tuple[list[dict], str]:
    checks = [check_evidence(e.line, e.quote, transcript) for e in evidence]
    return [vars(c) for c in checks], item_status(checks)


def _build_items(result: Extraction, transcript: dict[int, str]) -> list[ExtractedItem]:
    items: list[ExtractedItem] = []

    def add(kind: str, ref: str, content: dict, evidence) -> None:
        checked, status = _checked(evidence, transcript)
        items.append(ExtractedItem(kind=kind, ref=ref, content=content, evidence=checked,
                                   verification=status, review_status="PENDING"))

    for r in result.requirements:
        add("REQUIREMENT", r.ref, {"type": r.type, "text": r.text, "priority": r.priority}, r.evidence)
    for s in result.user_stories:
        add("USER_STORY", s.ref, {
            "role": s.role, "goal": s.goal, "benefit": s.benefit,
            "story": f"As a {s.role}, I want {s.goal}, so that {s.benefit}.",
            "acceptance_criteria": [c.model_dump() for c in s.acceptance_criteria],
            "requirement_refs": s.requirement_refs,
        }, s.evidence)
    for i, q in enumerate(result.open_questions, start=1):
        add("OPEN_QUESTION", f"Q{i}", {"text": q.text}, q.evidence)
    for i, o in enumerate(result.out_of_scope, start=1):
        add("OUT_OF_SCOPE", f"X{i}", {"text": o.text}, o.evidence)
    return items


def _to_out(meeting_id: int, run: ExtractionRun) -> ExtractionOut:
    def count(kind: str) -> int:
        return sum(1 for i in run.items if i.kind == kind)

    def status(value: str) -> int:
        return sum(1 for i in run.items if i.verification == value)

    return ExtractionOut(
        meeting_id=meeting_id,
        extraction_id=run.id,
        model=run.model,
        created_at=run.created_at,
        summary=ExtractionSummary(
            requirements=count("REQUIREMENT"), user_stories=count("USER_STORY"),
            open_questions=count("OPEN_QUESTION"), out_of_scope=count("OUT_OF_SCOPE"),
            verified=status("VERIFIED"), partial=status("PARTIAL"), unverified=status("UNVERIFIED"),
        ),
        items=[
            ItemOut(id=i.id, kind=i.kind, ref=i.ref, verification=i.verification, review_status=i.review_status,
                    content=i.content, evidence=[EvidenceOut(**e) for e in i.evidence])
            for i in run.items
        ],
    )


def _meeting_or_404(db: Session, meeting_id: int) -> Meeting:
    meeting = db.get(Meeting, meeting_id)
    if meeting is None:
        raise HTTPException(status_code=404, detail=f"Meeting {meeting_id} not found")
    return meeting


@router.post("/{meeting_id}/extract", response_model=ExtractionOut)
def extract(meeting_id: int, db: Session = Depends(get_db),
            extractor: RequirementExtractor = Depends(get_extractor)) -> ExtractionOut:
    meeting = _meeting_or_404(db, meeting_id)
    lines = [TranscriptLineIn(line_no=l.line_no, speaker=l.speaker, text=l.text) for l in meeting.lines]

    try:
        result, model = extractor.extract(lines)
    except AiUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    transcript = {l.line_no: l.text for l in meeting.lines}
    for old in list(meeting.extractions):
        db.delete(old)
    run = ExtractionRun(meeting_id=meeting.id, model=model)
    run.items = _build_items(result, transcript)
    db.add(run)
    db.commit()
    db.refresh(run)
    return _to_out(meeting.id, run)


@router.get("/{meeting_id}/extraction", response_model=ExtractionOut)
def latest_extraction(meeting_id: int, db: Session = Depends(get_db)) -> ExtractionOut:
    _meeting_or_404(db, meeting_id)
    run = db.scalars(select(ExtractionRun).where(ExtractionRun.meeting_id == meeting_id)
                     .order_by(ExtractionRun.id.desc())).first()
    if run is None:
        raise HTTPException(status_code=404, detail="This meeting has not been extracted yet")
    return _to_out(meeting_id, run)

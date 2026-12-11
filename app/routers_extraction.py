"""Runs the AI over a saved meeting, verifies every quote, and stores the result."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.contract import AiUnavailableError, Extraction, RequirementExtractor, TranscriptLineIn
from app.ai.gemini import GeminiExtractor
from app.config import get_settings
from app.db import get_db
from app.models import ExtractedItem, ExtractionRun, Meeting
from app.coverage import possibly_missed
from app.quality import issues_for
from app.schemas import EvidenceOut, ExtractionOut, ExtractionSummary, IssueOut, ItemOut, MissedOut
from app.verify import check_evidence, item_status

router = APIRouter(prefix="/api/meetings", tags=["extraction"])


def get_extractor() -> RequirementExtractor:
    return GeminiExtractor(get_settings())


def story_sentence(role: str, goal: str, benefit: str) -> str:
    """Builds 'As a <role>, I want to <goal>, so that <benefit>.' with correct grammar."""
    role = role.strip().rstrip(".")
    goal = goal.strip().rstrip(".")
    benefit = benefit.strip().rstrip(".")
    for prefix in ("as a ", "as an "):
        if role.lower().startswith(prefix):
            role = role[len(prefix):]
    if goal.lower().startswith("i want "):
        goal = goal[7:]
    if not goal.lower().startswith("to "):
        goal = "to " + goal
    if benefit.lower().startswith("so that "):
        benefit = benefit[8:]
    article = "an" if role[:1].lower() in "aeiou" else "a"
    return f"As {article} {role}, I want {goal}, so that {benefit}."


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
            "story": story_sentence(s.role, s.goal, s.benefit),
            "acceptance_criteria": [c.model_dump() for c in s.acceptance_criteria],
            "requirement_refs": s.requirement_refs,
        }, s.evidence)
    for i, q in enumerate(result.open_questions, start=1):
        add("OPEN_QUESTION", f"Q{i}", {"text": q.text}, q.evidence)
    for i, o in enumerate(result.out_of_scope, start=1):
        add("OUT_OF_SCOPE", f"X{i}", {"text": o.text}, o.evidence)
    return items


def item_out(item: ExtractedItem) -> ItemOut:
    """One item for the API, with its quality issues worked out from its current wording."""
    return ItemOut(
        id=item.id, kind=item.kind, ref=item.ref, verification=item.verification,
        review_status=item.review_status, content=item.content,
        evidence=[EvidenceOut(**e) for e in item.evidence],
        issues=[IssueOut(**x) for x in issues_for(item.kind, item.content)],
    )


def _to_out(meeting: Meeting, run: ExtractionRun) -> ExtractionOut:
    def count(kind: str) -> int:
        return sum(1 for i in run.items if i.kind == kind)

    def status(value: str) -> int:
        return sum(1 for i in run.items if i.verification == value)

    items = [item_out(i) for i in run.items]

    cited: dict[int, list[str]] = {}
    for item in run.items:
        for e in item.evidence:
            if e.get("matched_line") is not None:
                cited.setdefault(e["matched_line"], []).append(e["quote"])
    item_texts = [i.content.get("text") or i.content.get("story") or "" for i in run.items]
    missed = possibly_missed([(l.line_no, l.speaker, l.text) for l in meeting.lines], cited, item_texts)

    return ExtractionOut(
        meeting_id=meeting.id,
        extraction_id=run.id,
        model=run.model,
        created_at=run.created_at,
        summary=ExtractionSummary(
            requirements=count("REQUIREMENT"), user_stories=count("USER_STORY"),
            open_questions=count("OPEN_QUESTION"), out_of_scope=count("OUT_OF_SCOPE"),
            verified=status("VERIFIED"), partial=status("PARTIAL"), unverified=status("UNVERIFIED"),
            quality_warnings=sum(1 for i in items for x in i.issues if x.severity == "WARNING"),
            possibly_missed=len(missed),
            approved=sum(1 for i in run.items if i.review_status == "APPROVED"),
            rejected=sum(1 for i in run.items if i.review_status == "REJECTED"),
            pending=sum(1 for i in run.items if i.review_status == "PENDING"),
        ),
        items=items,
        possibly_missed=[MissedOut(**vars(m)) for m in missed],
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
    return _to_out(meeting, run)


@router.get("/{meeting_id}/extraction", response_model=ExtractionOut)
def latest_extraction(meeting_id: int, db: Session = Depends(get_db)) -> ExtractionOut:
    meeting = _meeting_or_404(db, meeting_id)
    run = db.scalars(select(ExtractionRun).where(ExtractionRun.meeting_id == meeting_id)
                     .order_by(ExtractionRun.id.desc())).first()
    if run is None:
        raise HTTPException(status_code=404, detail="This meeting has not been extracted yet")
    return _to_out(meeting, run)

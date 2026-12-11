"""What the AI must return. Gemini is forced to answer in exactly this shape (JSON schema)."""
from typing import Literal, Protocol

from pydantic import BaseModel, Field


class Evidence(BaseModel):
    line: int = Field(description="Transcript line number (the n in L<n>)")
    quote: str = Field(description="Exact words copied from that line, 5 to 20 words")


class Requirement(BaseModel):
    ref: str = Field(description="R1, R2, ...")
    type: Literal["FUNCTIONAL", "NON_FUNCTIONAL", "CONSTRAINT"]
    text: str = Field(description="One clear requirement in plain English")
    priority: Literal["MUST", "SHOULD", "COULD"]
    evidence: list[Evidence]


class AcceptanceCriterion(BaseModel):
    given: str
    when: str
    then: str


class UserStory(BaseModel):
    ref: str = Field(description="US1, US2, ...")
    role: str
    goal: str
    benefit: str
    acceptance_criteria: list[AcceptanceCriterion]
    requirement_refs: list[str]
    evidence: list[Evidence]


class Note(BaseModel):
    text: str
    evidence: list[Evidence]


class Extraction(BaseModel):
    requirements: list[Requirement]
    user_stories: list[UserStory]
    open_questions: list[Note]
    out_of_scope: list[Note]


class AiUnavailableError(RuntimeError):
    """No model could answer (no key, timeouts, errors). The API turns this into HTTP 503."""


class TranscriptLineIn(BaseModel):
    line_no: int
    speaker: str | None
    text: str


class RequirementExtractor(Protocol):
    def extract(self, lines: list[TranscriptLineIn]) -> tuple[Extraction, str]:
        """Returns the extraction and the name of the model that produced it."""
        ...

"""Checks every quote the AI gives against the real transcript.

Evidence status:
    VERIFIED   - the quote is on the line the AI cited
    RELOCATED  - the quote exists, but on a different line (the line number is corrected)
    NOT_FOUND  - the quote is not in the transcript, or is too short to prove anything
Item status:
    VERIFIED   - every quote checks out
    PARTIAL    - some quotes check out
    UNVERIFIED - none do (likely invented by the AI; the analyst must review it)
"""
import re
from dataclasses import dataclass

MIN_QUOTE_WORDS = 3

_NON_WORD = re.compile(r"[^a-z0-9 ]+")
_SPACES = re.compile(r"\s+")


def normalise(text: str) -> str:
    text = text.lower().replace("’", "'").replace("‘", "'").replace("'", "")
    text = _NON_WORD.sub(" ", text)
    return _SPACES.sub(" ", text).strip()


@dataclass
class EvidenceCheck:
    line: int
    quote: str
    status: str
    matched_line: int | None


def check_evidence(line: int, quote: str, transcript: dict[int, str]) -> EvidenceCheck:
    needle = normalise(quote)
    if len(needle.split()) < MIN_QUOTE_WORDS:
        return EvidenceCheck(line, quote, "NOT_FOUND", None)

    cited = transcript.get(line)
    if cited is not None and needle in normalise(cited):
        return EvidenceCheck(line, quote, "VERIFIED", line)

    for line_no in sorted(transcript):
        if needle in normalise(transcript[line_no]):
            return EvidenceCheck(line, quote, "RELOCATED", line_no)

    return EvidenceCheck(line, quote, "NOT_FOUND", None)


def item_status(checks: list[EvidenceCheck]) -> str:
    good = sum(1 for c in checks if c.status in ("VERIFIED", "RELOCATED"))
    if checks and good == len(checks):
        return "VERIFIED"
    if good:
        return "PARTIAL"
    return "UNVERIFIED"

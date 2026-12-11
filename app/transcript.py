"""Splits a raw transcript into numbered lines with speakers.

Every later step (AI extraction, evidence checks, traceability) refers to these line numbers,
so the numbering must be stable: blank lines are skipped and each kept line gets the next number.

Handles common transcript styles:
    Priya (Client): We need online booking.
    [00:03:15] Arun: What about cancellations?
    10:42 Priya - Patients forget appointments.
A line with no speaker label continues the previous speaker.
"""
import re
from dataclasses import dataclass

MAX_LINES = 2000
MAX_LINE_LENGTH = 2000

_TIMESTAMP = re.compile(r"^\s*[\[(]?\d{1,2}:\d{2}(?::\d{2})?[\])]?\s*")
_SPEAKER = re.compile(r"^(?P<speaker>[A-Za-z][A-Za-z .'()&/-]{0,60}?)\s*(?::|\s-\s)\s*(?P<text>\S.*)$")


@dataclass(frozen=True)
class ParsedLine:
    line_no: int
    speaker: str | None
    text: str


class TranscriptTooLongError(ValueError):
    pass


def parse_transcript(raw: str) -> list[ParsedLine]:
    lines: list[ParsedLine] = []
    current_speaker: str | None = None

    for raw_line in raw.replace("\r\n", "\n").split("\n"):
        line = _TIMESTAMP.sub("", raw_line).strip()
        if not line:
            continue

        match = _SPEAKER.match(line)
        if match and len(match.group("speaker").split()) <= 5:
            current_speaker = match.group("speaker").strip()
            text = match.group("text").strip()
        else:
            text = line

        lines.append(ParsedLine(len(lines) + 1, current_speaker, text[:MAX_LINE_LENGTH]))
        if len(lines) > MAX_LINES:
            raise TranscriptTooLongError(f"Transcripts are limited to {MAX_LINES} lines")

    return lines


def speakers_in(lines: list[ParsedLine]) -> list[str]:
    """Distinct speakers in order of first appearance."""
    seen: list[str] = []
    for line in lines:
        if line.speaker and line.speaker not in seen:
            seen.append(line.speaker)
    return seen

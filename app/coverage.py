"""Finds sentences in the transcript that sound like requirements but that no extracted item cites.

The AI can miss things. This check works sentence by sentence, so a line that is only partly
quoted still has its other sentences checked. A sentence counts as covered when an item quotes it
or an item's own wording says the same thing. Questions, and the analyst asking what the client
wants ("what you want"), are skipped: they ask, they do not state.
"""
import re
from dataclasses import dataclass

from app.verify import normalise

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
_ASKING = re.compile(r"\b(you|your)\s+(want|need|needs|would like|require)\b", re.I)
SIGNALS = re.compile(
    r"\b(must|need|needs|needed|should|want|wants|have to|has to|required|require|requires|only|"
    r"cannot|can't|not sure|budget|deadline|before|limited|priority|focus|"
    r"\d+\s*(?:minutes?|mins?|hours?|days?|seconds?|weeks?))\b",
    re.I,
)


@dataclass(frozen=True)
class MissedSentence:
    line_no: int
    speaker: str | None
    sentence: str
    signals: list[str]


def _covered(sentence: str, quotes: list[str]) -> bool:
    s = normalise(sentence)
    s_words = set(s.split())
    for quote in quotes:
        q = normalise(quote)
        if not q:
            continue
        if q in s or s in q:
            return True
        if s_words and len(s_words & set(q.split())) / len(s_words) >= 0.6:
            return True
    return False


def possibly_missed(lines: list[tuple[int, str | None, str]], cited: dict[int, list[str]],
                    item_texts: list[str] | None = None) -> list[MissedSentence]:
    """lines: (line_no, speaker, text). cited: line_no -> quotes the extracted items use on that line.
    item_texts: the wording of every extracted item, so a reworded requirement still counts."""
    missed: list[MissedSentence] = []
    for line_no, speaker, text in lines:
        quotes = cited.get(line_no, []) + (item_texts or [])
        for sentence in _SENTENCE_END.split(text.strip()):
            sentence = sentence.strip()
            if not sentence or sentence.endswith("?") or _ASKING.search(sentence):
                continue
            signals = sorted({m.group(1).lower() for m in SIGNALS.finditer(sentence)})
            if signals and not _covered(sentence, quotes):
                missed.append(MissedSentence(line_no, speaker, sentence, signals))
    return missed

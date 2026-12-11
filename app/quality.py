"""Rule-based quality checks a senior BA would apply to every requirement and user story.

These run on the AI's output after it is verified. They do not change anything: they add
issues the analyst should fix before the requirements go to developers.
"""
import re
from dataclasses import asdict, dataclass

# Words that cannot be tested as written. Each needs a measurable target instead.
VAGUE_TERMS = [
    "fast", "quick", "quickly", "easy", "easily", "user-friendly", "user friendly", "simple", "intuitive",
    "efficient", "flexible", "robust", "seamless", "modern", "appropriate", "adequate", "optimal",
    "as soon as possible", "asap", "etc", "and/or", "minimal", "reliable", "scalable", "secure",
]
_VAGUE = re.compile(r"\b(" + "|".join(re.escape(t) for t in sorted(VAGUE_TERMS, key=len, reverse=True)) + r")\b", re.I)
_MODALS = re.compile(r"\b(must|should|shall|will|can|could|need to|needs to)\b", re.I)


@dataclass(frozen=True)
class Issue:
    code: str
    severity: str  # WARNING (fix before sign-off) or INFO (worth a look)
    message: str


def vague_terms(text: str) -> list[str]:
    found: list[str] = []
    for match in _VAGUE.finditer(text):
        term = match.group(1).lower()
        if term not in found:
            found.append(term)
    return found


def check_requirement(text: str) -> list[Issue]:
    issues: list[Issue] = []
    vague = vague_terms(text)
    if vague:
        issues.append(Issue(
            "VAGUE_TERM", "WARNING",
            f"Not testable as written ({', '.join(vague)}). Replace with a measurable target, "
            f"for example 'a booking takes under 3 taps' or 'pages load in under 2 seconds'.",
        ))
    if len(_MODALS.findall(text)) >= 2:
        issues.append(Issue(
            "NOT_ATOMIC", "INFO",
            "May hold more than one requirement. Consider splitting it so each can be tested and tracked alone.",
        ))
    if len(text.split()) < 4:
        issues.append(Issue("TOO_SHORT", "INFO", "Very short. Add who does what so it is unambiguous."))
    return issues


def check_story(benefit: str, criteria: list[dict]) -> list[Issue]:
    issues: list[Issue] = []
    if not benefit.strip():
        issues.append(Issue("NO_BENEFIT", "WARNING", "Missing the 'so that' benefit, so its value is unclear."))
    if not criteria:
        issues.append(Issue("NO_ACCEPTANCE_CRITERIA", "WARNING", "No acceptance criteria, so nobody can say when it is done."))
    elif len(criteria) < 2:
        issues.append(Issue("FEW_ACCEPTANCE_CRITERIA", "INFO",
                            "Only one acceptance criterion. Add a negative or edge case (what happens when it fails)."))
    for i, c in enumerate(criteria, start=1):
        vague = vague_terms(c.get("then", ""))
        if vague:
            issues.append(Issue("VAGUE_CRITERION", "WARNING",
                                f"Acceptance criterion {i} has an untestable result ({', '.join(vague)})."))
    return issues


def issues_for(kind: str, content: dict) -> list[dict]:
    if kind == "REQUIREMENT":
        found = check_requirement(content.get("text", ""))
    elif kind == "USER_STORY":
        found = check_story(content.get("benefit", ""), content.get("acceptance_criteria", []))
    else:
        found = []
    return [asdict(i) for i in found]

import pytest

from app.ai.contract import AiUnavailableError, Extraction
from app.main import app
from app.routers_extraction import get_extractor

TRANSCRIPT = (
    "Arun (BA): What do you need from the new system?\n"
    "Meena (Owner): Patients must be able to book online from their phone.\n"
    "Meena (Owner): The system should be fast and easy to use.\n"
    "Meena (Owner): Maybe online payment later, but not for the first version.\n"
    "Meena (Owner): I am not sure yet whether follow-ups should be shorter.\n"
)

AI_ANSWER = {
    "requirements": [
        {"ref": "R1", "type": "FUNCTIONAL", "text": "Patients can book appointments online from a phone.",
         "priority": "MUST", "evidence": [{"line": 2, "quote": "must be able to book online from their phone"}]},
        {"ref": "R2", "type": "NON_FUNCTIONAL", "text": "The system is fast and easy to use.",
         "priority": "SHOULD", "evidence": [{"line": 2, "quote": "should be fast and easy to use"}]},
        {"ref": "R3", "type": "FUNCTIONAL", "text": "Patients pay with UPI when booking.",
         "priority": "MUST", "evidence": [{"line": 4, "quote": "patients pay with UPI at booking"}]},
    ],
    "user_stories": [
        {"ref": "US1", "role": "patient", "goal": "to book online from my phone", "benefit": "I don't have to call",
         "acceptance_criteria": [{"given": "free slots exist", "when": "I pick a slot", "then": "it is booked for me"}],
         "requirement_refs": ["R1"], "evidence": [{"line": 2, "quote": "book online from their phone"}]},
    ],
    "open_questions": [{"text": "Should follow-up appointments be shorter?",
                        "evidence": [{"line": 5, "quote": "not sure yet whether follow-ups should be shorter"}]}],
    "out_of_scope": [{"text": "Online payment", "evidence": [{"line": 4, "quote": "maybe online payment later"}]}],
}


class FakeExtractor:
    def __init__(self, answer=None, fail=False):
        self.answer, self.fail, self.calls = answer, fail, 0

    def extract(self, lines):
        self.calls += 1
        if self.fail:
            raise AiUnavailableError("All Gemini models failed: test")
        return Extraction.model_validate(self.answer), "fake-model"


@pytest.fixture
def meeting_id(client):
    return client.post("/api/meetings", json={"title": "Clinic", "transcript": TRANSCRIPT}).json()["id"]


def use(extractor):
    app.dependency_overrides[get_extractor] = lambda: extractor


def items_by_ref(body):
    return {i["ref"]: i for i in body["items"]}


def test_extraction_saves_items_and_verifies_each_quote(client, meeting_id):
    use(FakeExtractor(AI_ANSWER))

    response = client.post(f"/api/meetings/{meeting_id}/extract")

    assert response.status_code == 200
    body = response.json()
    assert body["model"] == "fake-model"
    assert body["summary"]["requirements"] == 3
    items = items_by_ref(body)
    assert items["R1"]["verification"] == "VERIFIED"
    assert items["US1"]["content"]["story"] == "As a patient, I want to book online from my phone, so that I don't have to call."
    assert items["Q1"]["kind"] == "OPEN_QUESTION" and items["X1"]["kind"] == "OUT_OF_SCOPE"
    assert all(i["review_status"] == "PENDING" for i in body["items"])


def test_wrong_line_number_is_corrected(client, meeting_id):
    use(FakeExtractor(AI_ANSWER))

    evidence = items_by_ref(client.post(f"/api/meetings/{meeting_id}/extract").json())["R2"]["evidence"][0]

    assert (evidence["status"], evidence["line"], evidence["matched_line"]) == ("RELOCATED", 2, 3)


def test_invented_requirement_is_flagged_unverified(client, meeting_id):
    use(FakeExtractor(AI_ANSWER))

    body = client.post(f"/api/meetings/{meeting_id}/extract").json()

    assert items_by_ref(body)["R3"]["verification"] == "UNVERIFIED"
    assert body["summary"]["unverified"] == 1


def test_running_again_replaces_the_previous_extraction(client, meeting_id):
    use(FakeExtractor(AI_ANSWER))
    first = client.post(f"/api/meetings/{meeting_id}/extract").json()
    second = client.post(f"/api/meetings/{meeting_id}/extract").json()

    latest = client.get(f"/api/meetings/{meeting_id}/extraction").json()

    assert latest["extraction_id"] == second["extraction_id"] != first["extraction_id"]
    assert len(latest["items"]) == len(second["items"])


def test_ai_unavailable_returns_503(client, meeting_id):
    use(FakeExtractor(fail=True))

    response = client.post(f"/api/meetings/{meeting_id}/extract")

    assert response.status_code == 503
    assert "All Gemini models failed" in response.json()["detail"]


def test_unknown_meeting_is_404_and_ai_is_not_called(client):
    fake = FakeExtractor(AI_ANSWER)
    use(fake)

    assert client.post("/api/meetings/999/extract").status_code == 404
    assert fake.calls == 0


def test_no_extraction_yet_is_404(client, meeting_id):
    assert client.get(f"/api/meetings/{meeting_id}/extraction").status_code == 404


def test_story_sentence_grammar_is_fixed():
    from app.routers_extraction import story_sentence

    assert story_sentence("receptionist", "book appointments for callers", "nobody is double booked.") == \
        "As a receptionist, I want to book appointments for callers, so that nobody is double booked."
    assert story_sentence("As an admin", "I want to see reports", "so that I can plan") == \
        "As an admin, I want to see reports, so that I can plan."


def test_response_includes_quality_issues_and_possibly_missed_lines(client, meeting_id):
    use(FakeExtractor(AI_ANSWER))

    body = client.post(f"/api/meetings/{meeting_id}/extract").json()

    items = items_by_ref(body)
    assert [i["code"] for i in items["R2"]["issues"]] == ["VAGUE_TERM"]
    assert items["R1"]["issues"] == []
    assert body["summary"]["quality_warnings"] >= 1
    # line 1 is the analyst's question; nothing else is left uncited in this short transcript
    assert all(m["line_no"] != 1 for m in body["possibly_missed"])
    assert body["summary"]["possibly_missed"] == len(body["possibly_missed"])

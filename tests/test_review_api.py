from app.main import app
from app.routers_extraction import get_extractor
from tests.test_extraction_api import AI_ANSWER, TRANSCRIPT, FakeExtractor


def setup_extraction(client):
    app.dependency_overrides[get_extractor] = lambda: FakeExtractor(AI_ANSWER)
    meeting_id = client.post("/api/meetings", json={"title": "Clinic", "transcript": TRANSCRIPT}).json()["id"]
    body = client.post(f"/api/meetings/{meeting_id}/extract").json()
    return meeting_id, {i["ref"]: i for i in body["items"]}


def test_approve_and_reject_update_the_summary(client):
    meeting_id, items = setup_extraction(client)

    assert client.patch(f"/api/items/{items['R1']['id']}", json={"review_status": "APPROVED"}).json()["review_status"] == "APPROVED"
    client.patch(f"/api/items/{items['R3']['id']}", json={"review_status": "REJECTED"})

    summary = client.get(f"/api/meetings/{meeting_id}/extraction").json()["summary"]
    assert (summary["approved"], summary["rejected"]) == (1, 1)
    assert summary["pending"] == len(items) - 2


def test_editing_a_vague_requirement_clears_its_warning(client):
    _, items = setup_extraction(client)
    assert items["R2"]["issues"][0]["code"] == "VAGUE_TERM"

    updated = client.patch(f"/api/items/{items['R2']['id']}",
                           json={"text": "A booking takes no more than 3 taps and each page loads in under 2 seconds."}).json()

    assert updated["issues"] == []
    assert updated["content"]["edited"] is True


def test_editing_a_story_changes_the_story_sentence(client):
    _, items = setup_extraction(client)

    updated = client.patch(f"/api/items/{items['US1']['id']}",
                           json={"text": "As a patient, I want to book from my phone, so that I avoid waiting on calls."}).json()

    assert updated["content"]["story"].endswith("avoid waiting on calls.")


def test_bad_status_and_unknown_item_are_rejected(client):
    _, items = setup_extraction(client)

    assert client.patch(f"/api/items/{items['R1']['id']}", json={"review_status": "MAYBE"}).status_code == 422
    assert client.patch("/api/items/9999", json={"review_status": "APPROVED"}).status_code == 404


def test_sample_endpoint_and_web_page_are_served(client):
    sample = client.get("/api/samples/clinic").json()
    assert "Dr. Meena" in sample["transcript"]

    page = client.get("/")
    assert page.status_code == 200
    assert "text/html" in page.headers["content-type"]

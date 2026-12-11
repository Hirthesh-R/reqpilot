import csv
import io
import zipfile
from xml.etree import ElementTree

from app.main import app
from app.routers_extraction import get_extractor
from tests.test_extraction_api import AI_ANSWER, TRANSCRIPT, FakeExtractor


def setup(client, approve=("R1", "US1")):
    app.dependency_overrides[get_extractor] = lambda: FakeExtractor(AI_ANSWER)
    meeting_id = client.post("/api/meetings", json={
        "title": "Clinic Booking Kickoff", "client": "Meena Clinic", "meeting_date": "2026-12-10",
        "transcript": TRANSCRIPT}).json()["id"]
    items = {i["ref"]: i for i in client.post(f"/api/meetings/{meeting_id}/extract").json()["items"]}
    for ref in approve:
        client.patch(f"/api/items/{items[ref]['id']}", json={"review_status": "APPROVED"})
    return meeting_id, items


def test_jira_csv_has_an_epic_with_tasks_and_stories_under_it(client):
    meeting_id, _ = setup(client)

    response = client.get(f"/api/meetings/{meeting_id}/export/jira.csv")

    assert response.status_code == 200
    assert 'filename="clinic-booking-kickoff-jira.csv"' in response.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(response.text)))
    assert [r["Issue Type"] for r in rows] == ["Epic", "Task", "Story"]
    assert rows[1]["Parent Id"] == rows[2]["Parent Id"] == "1"
    assert rows[1]["Priority"] == "High"          # MUST
    assert rows[2]["Priority"] == "High"          # story covers R1, which is MUST
    assert "Acceptance criteria:\n- Given free slots exist" in rows[2]["Description"]
    assert 'L2: "must be able to book online' in rows[1]["Description"]


def test_only_approved_items_by_default_and_all_except_rejected_on_request(client):
    meeting_id, items = setup(client)
    client.patch(f"/api/items/{items['R3']['id']}", json={"review_status": "REJECTED"})

    approved = list(csv.DictReader(io.StringIO(client.get(f"/api/meetings/{meeting_id}/export/jira.csv").text)))
    everything = list(csv.DictReader(io.StringIO(
        client.get(f"/api/meetings/{meeting_id}/export/jira.csv?include=all").text)))

    assert len(approved) == 3
    assert {r["Summary"].split(":")[0] for r in everything[1:]} == {"R1", "R2", "US1"}  # R3 rejected


def test_unverified_items_are_marked_when_exporting_all(client):
    meeting_id, _ = setup(client, approve=())

    md = client.get(f"/api/meetings/{meeting_id}/export/requirements.md?include=all").text

    assert "Patients pay with UPI when booking. [unverified: check the source]" in md


def test_nothing_approved_is_a_clear_400(client):
    meeting_id, _ = setup(client, approve=())

    response = client.get(f"/api/meetings/{meeting_id}/export/requirements.md")

    assert response.status_code == 400
    assert "No approved items" in response.json()["detail"]


def test_markdown_has_sections_and_a_traceability_matrix(client):
    meeting_id, _ = setup(client, approve=("R1", "R2", "US1", "Q1", "X1"))

    md = client.get(f"/api/meetings/{meeting_id}/export/requirements.md").text

    assert md.startswith("# Requirements: Clinic Booking Kickoff")
    for heading in ["## Functional requirements", "## Non-functional requirements", "## User stories",
                    "## Open questions", "## Out of scope", "## Traceability matrix"]:
        assert heading in md
    assert "| R1 | Patients can book appointments online from a phone. | US1 | L2 |" in md


def test_word_document_is_a_valid_docx(client):
    meeting_id, _ = setup(client, approve=("R1", "R2", "US1"))

    response = client.get(f"/api/meetings/{meeting_id}/export/requirements.docx")

    assert response.headers["content-type"].startswith("application/vnd.openxmlformats-officedocument")
    with zipfile.ZipFile(io.BytesIO(response.content)) as z:
        assert {"[Content_Types].xml", "word/document.xml", "word/styles.xml"} <= set(z.namelist())
        root = ElementTree.fromstring(z.read("word/document.xml"))  # well-formed XML
    text = "".join(t.text or "" for t in root.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"))
    assert "Patients can book appointments online from a phone." in text
    assert "Traceability matrix" in text


def test_export_before_extraction_is_404(client):
    meeting_id = client.post("/api/meetings", json={"title": "Empty", "transcript": TRANSCRIPT}).json()["id"]

    assert client.get(f"/api/meetings/{meeting_id}/export/jira.csv").status_code == 404


def test_summary_line_uses_singular_and_plural_correctly(client):
    meeting_id, _ = setup(client, approve=("R1", "US1", "Q1"))

    md = client.get(f"/api/meetings/{meeting_id}/export/requirements.md").text

    assert "1 requirement, 1 user story, 1 open question, 0 out of scope." in md

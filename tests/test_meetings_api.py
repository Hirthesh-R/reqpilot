TRANSCRIPT = (
    "Arun (BA): What problems do you face today?\n"
    "\n"
    "Meena (Owner): Patients call and we double book slots.\n"
    "Meena (Owner): We need online booking with SMS reminders.\n"
)


def create(client, **overrides):
    body = {"title": "Clinic kickoff", "client": "Meena Clinic", "meeting_date": "2026-12-10", "transcript": TRANSCRIPT}
    body.update(overrides)
    return client.post("/api/meetings", json=body)


def test_create_meeting_numbers_lines_and_lists_speakers(client):
    response = create(client)

    assert response.status_code == 201
    body = response.json()
    assert body["line_count"] == 3
    assert body["speakers"] == ["Arun (BA)", "Meena (Owner)"]
    assert body["lines"][2] == {"line_no": 3, "speaker": "Meena (Owner)", "text": "We need online booking with SMS reminders."}


def test_get_meeting_returns_the_same_lines(client):
    meeting_id = create(client).json()["id"]

    body = client.get(f"/api/meetings/{meeting_id}").json()

    assert [l["line_no"] for l in body["lines"]] == [1, 2, 3]
    assert body["title"] == "Clinic kickoff"


def test_list_shows_newest_first_without_lines(client):
    create(client, title="First")
    create(client, title="Second")

    body = client.get("/api/meetings").json()

    assert [m["title"] for m in body] == ["Second", "First"]
    assert "lines" not in body[0]


def test_unknown_meeting_is_404(client):
    assert client.get("/api/meetings/999").status_code == 404


def test_validation_rejects_empty_title_and_tiny_transcript(client):
    assert create(client, title="").status_code == 422
    assert create(client, transcript="too short").status_code == 422


def test_delete_removes_meeting_and_its_lines(client):
    meeting_id = create(client).json()["id"]

    assert client.delete(f"/api/meetings/{meeting_id}").status_code == 204
    assert client.get(f"/api/meetings/{meeting_id}").status_code == 404

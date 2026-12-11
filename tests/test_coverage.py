from app.coverage import possibly_missed

LINES = [
    (22, "Meena", "Usually 15 minutes. New patients need 30 minutes. I'm not sure yet whether follow-ups should be shorter."),
    (24, "Arun (BA)", "When would you like the first version?"),
    (25, "Meena", "Before Pongal if possible. The budget is limited, so focus on booking and reminders first."),
    (26, "Arun (BA)", "Great. I'll send you the requirements and user stories to review by Friday."),
]


def test_uncited_sentences_with_requirement_signals_are_reported():
    cited = {22: ["not sure yet whether follow-ups should be shorter"]}

    missed = possibly_missed(LINES, cited)

    assert [(m.line_no, m.sentence) for m in missed] == [
        (22, "Usually 15 minutes."),
        (22, "New patients need 30 minutes."),
        (25, "Before Pongal if possible."),
        (25, "The budget is limited, so focus on booking and reminders first."),
    ]
    assert "budget" in missed[3].signals


def test_cited_sentences_are_not_reported():
    cited = {25: ["Before Pongal if possible", "The budget is limited, so focus on booking and reminders first"]}

    assert all(m.line_no != 25 for m in possibly_missed(LINES, cited))


def test_questions_and_plain_chat_are_ignored():
    missed = possibly_missed(LINES[1:2] + LINES[3:], {})

    assert missed == []


def test_analyst_asking_what_the_client_wants_is_ignored():
    lines = [(1, "Arun (BA)", "Today I'd like to understand what you want from the new system.")]

    assert possibly_missed(lines, {}) == []


def test_a_sentence_reworded_in_an_item_counts_as_covered():
    lines = [(20, "Meena", "Medical details must stay private. Reception can see contact details but not the doctor's notes.")]
    cited = {20: ["Reception can see contact details but not the doctor's notes"]}
    item_texts = ["Medical details must remain private so reception staff can view contact details but not doctor notes."]

    assert possibly_missed(lines, cited) != []
    assert possibly_missed(lines, cited, item_texts) == []

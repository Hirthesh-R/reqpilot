from app.quality import check_requirement, check_story, issues_for, vague_terms


def codes(issues):
    return [i.code for i in issues]


def test_vague_words_are_flagged_with_a_fix():
    issues = check_requirement("The system should be fast and easy to use.")

    assert codes(issues) == ["VAGUE_TERM"]
    assert "fast, easy" in issues[0].message
    assert "measurable" in issues[0].message


def test_two_requirements_in_one_sentence_are_flagged():
    text = "Doctors must be able to block dates, and the system must warn about existing bookings."

    assert "NOT_ATOMIC" in codes(check_requirement(text))


def test_a_clear_single_requirement_has_no_issues():
    assert check_requirement("Patients must be able to book appointments online using their phone.") == []


def test_vague_terms_match_whole_words_only():
    assert vague_terms("Breakfast is served at the front desk") == []
    assert vague_terms("Make it user-friendly and FAST") == ["user-friendly", "fast"]


def test_story_without_criteria_or_benefit_gets_warnings():
    assert set(codes(check_story("", []))) == {"NO_BENEFIT", "NO_ACCEPTANCE_CRITERIA"}


def test_story_with_one_criterion_suggests_an_edge_case():
    issues = check_story("I don't have to call", [{"given": "a", "when": "b", "then": "the slot is booked"}])

    assert codes(issues) == ["FEW_ACCEPTANCE_CRITERIA"]


def test_vague_acceptance_criterion_is_flagged():
    criteria = [{"given": "a", "when": "b", "then": "it loads quickly"}, {"given": "c", "when": "d", "then": "saved"}]

    assert "VAGUE_CRITERION" in codes(check_story("benefit", criteria))


def test_questions_and_out_of_scope_notes_are_not_checked():
    assert issues_for("OPEN_QUESTION", {"text": "fast?"}) == []

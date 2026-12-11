from app.verify import check_evidence, item_status, normalise

TRANSCRIPT = {
    5: "Three doctors. Around 80 appointments a day, sometimes 120 during the monsoon.",
    6: "Patients must be able to book online from their phone, and they should see only the free slots.",
    13: "The system should be fast and easy to use. My patients are not technical.",
}


def test_quote_on_the_cited_line_is_verified():
    check = check_evidence(6, "must be able to book online from their phone", TRANSCRIPT)
    assert (check.status, check.matched_line) == ("VERIFIED", 6)


def test_quote_on_a_different_line_is_relocated_and_corrected():
    check = check_evidence(5, "should be fast and easy to use", TRANSCRIPT)
    assert (check.status, check.matched_line) == ("RELOCATED", 13)


def test_invented_quote_is_not_found():
    check = check_evidence(6, "patients can pay online with UPI", TRANSCRIPT)
    assert (check.status, check.matched_line) == ("NOT_FOUND", None)


def test_line_that_does_not_exist_falls_back_to_searching_everything():
    check = check_evidence(99, "around 80 appointments a day", TRANSCRIPT)
    assert (check.status, check.matched_line) == ("RELOCATED", 5)


def test_case_punctuation_and_curly_quotes_do_not_matter():
    assert normalise("Patients’ phone, PLEASE!") == normalise("patients phone please")
    assert check_evidence(13, "MY PATIENTS ARE NOT TECHNICAL", TRANSCRIPT).status == "VERIFIED"


def test_very_short_quotes_prove_nothing():
    assert check_evidence(13, "fast", TRANSCRIPT).status == "NOT_FOUND"


def test_item_status_rolls_up_its_evidence():
    ok = check_evidence(6, "book online from their phone", TRANSCRIPT)
    bad = check_evidence(6, "pay online with UPI today", TRANSCRIPT)

    assert item_status([ok, ok]) == "VERIFIED"
    assert item_status([ok, bad]) == "PARTIAL"
    assert item_status([bad]) == "UNVERIFIED"
    assert item_status([]) == "UNVERIFIED"

from pathlib import Path

import pytest

from app.transcript import MAX_LINES, TranscriptTooLongError, parse_transcript, speakers_in

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "clinic_booking_meeting.txt"


def test_reads_speaker_labels_and_numbers_lines():
    lines = parse_transcript("Priya (Client): We need online booking.\nArun: What about cancellations?")

    assert [(l.line_no, l.speaker, l.text) for l in lines] == [
        (1, "Priya (Client)", "We need online booking."),
        (2, "Arun", "What about cancellations?"),
    ]


def test_strips_timestamps():
    lines = parse_transcript("[00:03:15] Arun: Hello there\n10:42 Priya - Hi Arun")

    assert lines[0].speaker == "Arun" and lines[0].text == "Hello there"
    assert lines[1].speaker == "Priya" and lines[1].text == "Hi Arun"


def test_blank_lines_are_skipped_and_numbering_stays_continuous():
    lines = parse_transcript("A: one\n\n\nB: two\n   \nA: three")

    assert [l.line_no for l in lines] == [1, 2, 3]


def test_line_without_label_continues_previous_speaker():
    lines = parse_transcript("Meena: We need reminders.\nThe evening before is best.")

    assert lines[1].speaker == "Meena"
    assert lines[1].text == "The evening before is best."


def test_a_sentence_with_a_colon_is_not_mistaken_for_a_speaker():
    lines = parse_transcript("Meena: Hello\nWe have three needs for the first version of the booking system: booking, reminders, reports")

    assert lines[1].speaker == "Meena"
    assert lines[1].text.startswith("We have three needs")


def test_rejects_huge_transcripts():
    with pytest.raises(TranscriptTooLongError):
        parse_transcript("\n".join(f"A: line {i}" for i in range(MAX_LINES + 5)))


def test_sample_meeting_parses_with_three_speakers():
    lines = parse_transcript(SAMPLE.read_text(encoding="utf-8"))

    assert len(lines) == 26
    assert speakers_in(lines) == ["Arun (BA)", "Dr. Meena (Clinic Owner)", "Kavya (Receptionist)"]

"""Tests for SRT caption generation (en / hi / ur / roman-urdu)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest

from clipseeker.captions import (TranscriptError, format_timestamp,
                                load_transcript, normalise_language,
                                parse_transcript, segments_to_srt,
                                split_segment, transcript_to_srt, wrap_text)
from clipseeker.captions import Segment

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def test_format_timestamp_zero():
    assert format_timestamp(0) == "00:00:00,000"


def test_format_timestamp_typical():
    assert format_timestamp(61.5) == "00:01:01,500"
    assert format_timestamp(3723.456) == "01:02:03,456"


def test_format_timestamp_negative_rejected():
    with pytest.raises(ValueError):
        format_timestamp(-1)


def test_load_english_fixture():
    lang, segments = load_transcript(EXAMPLES / "transcript-sample.json")
    assert lang == "en"
    assert len(segments) == 4
    assert segments[0].text.startswith("The secret")


def test_load_roman_urdu_fixture():
    lang, segments = load_transcript(EXAMPLES / "transcript-roman-urdu.json")
    assert lang == "roman-urdu"
    assert "AI tools ka" in segments[0].text


def test_load_hindi_fixture():
    lang, segments = load_transcript(EXAMPLES / "transcript-hindi.json")
    assert lang == "hi"
    assert "AI" in segments[0].text


def test_normalise_language_aliases():
    assert normalise_language("Hindi") == "hi"
    assert normalise_language("Roman Urdu") == "roman-urdu"
    assert normalise_language("ENGLISH") == "en"
    assert normalise_language(None) == "en"


def test_normalise_language_unknown_rejected():
    with pytest.raises(TranscriptError, match="unsupported"):
        normalise_language("klingon")


def test_srt_output_shape():
    lang, srt = transcript_to_srt(
        {"language": "en",
         "segments": [{"start": 0.5, "end": 3.2, "text": "Hello and welcome back."}]})
    assert lang == "en"
    assert srt.startswith("1\n00:00:00,500 --> 00:00:03,200\nHello and welcome back.\n")


def test_srt_cue_numbers_sequential():
    _, srt = transcript_to_srt(
        {"language": "en", "segments": [
            {"start": 0.0, "end": 2.0, "text": "One."},
            {"start": 2.0, "end": 4.0, "text": "Two."},
            {"start": 4.0, "end": 6.0, "text": "Three."}]})
    assert srt.split("\n\n")[0].startswith("1\n")
    assert srt.split("\n\n")[1].startswith("2\n")
    assert srt.split("\n\n")[2].startswith("3\n")


def test_long_segment_splits_into_subcues():
    long_text = " ".join(["word"] * 40)  # ~200 chars, over the 84-char budget
    cues = split_segment(Segment(0.0, 10.0, long_text), max_chars=42, max_lines=2)
    assert len(cues) >= 3
    assert cues[0].start == 0.0
    assert cues[-1].end == 10.0
    # No sub-cue text exceeds the budget.
    assert all(len(c.text) <= 84 for c in cues)
    # Words are preserved in order.
    assert " ".join(c.text for c in cues) == long_text


def test_short_segment_not_split():
    cues = split_segment(Segment(0.0, 5.0, "Short line."))
    assert len(cues) == 1


def test_wrap_text_respects_max_chars():
    lines = wrap_text("one two three four five six seven", max_chars=10, max_lines=2)
    assert all(len(line) <= 10 for line in lines)
    assert len(lines) <= 2


def test_overlapping_segments_rejected():
    with pytest.raises(TranscriptError, match="overlap"):
        parse_transcript({"language": "en", "segments": [
            {"start": 0.0, "end": 5.0, "text": "One."},
            {"start": 4.0, "end": 6.0, "text": "Two."}]})


def test_empty_segments_rejected():
    with pytest.raises(TranscriptError, match="non-empty"):
        parse_transcript({"language": "en", "segments": []})


def test_missing_text_rejected():
    with pytest.raises(TranscriptError, match="missing required field"):
        parse_transcript({"language": "en", "segments": [{"start": 0.0, "end": 1.0}]})


def test_end_before_start_rejected():
    with pytest.raises(TranscriptError, match="invalid times"):
        parse_transcript({"language": "en", "segments": [
            {"start": 5.0, "end": 5.0, "text": "Zero."}]})


def test_missing_transcript_file():
    with pytest.raises(TranscriptError, match="not found"):
        load_transcript("/nonexistent/transcript.json")


def test_roman_urdu_text_passes_through_unchanged():
    _, srt = transcript_to_srt(
        {"language": "roman-urdu", "segments": [
            {"start": 0.0, "end": 3.0, "text": "Assalamualaikum, kya haal hai?"}]})
    assert "Assalamualaikum, kya haal hai?" in srt

"""Tests for frames JSON loading and validation."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest

from clipseeker.frames import FramesError, load_frames, load_frames_json_text

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def shot(**overrides):
    base = {"id": "s1", "start": 0.0, "end": 30.0, "speech_density": 0.8,
            "energy": 0.6, "faces": 1, "keywords": ["ai"], "text": "hello world"}
    base.update(overrides)
    return base


def test_load_sample_fixture():
    frames = load_frames(EXAMPLES / "frames-sample.json")
    assert frames.source == "fleetzone-podcast-ep12.mp4"
    assert frames.source_width == 1920
    assert frames.source_height == 1080
    assert len(frames.shots) == 8


def test_shots_sorted_by_start():
    frames = load_frames_json_text(json.dumps(
        {"shots": [shot(id="b", start=30.0, end=60.0), shot(id="a", start=0.0, end=30.0)]}))
    assert [s.id for s in frames.shots] == ["a", "b"]


def test_duration_property():
    frames = load_frames_json_text(json.dumps({"shots": [shot(start=10.0, end=40.0)]}))
    assert frames.shots[0].duration == 40.0 - 10.0


def test_duration_instead_of_end():
    frames = load_frames_json_text(json.dumps(
        {"shots": [{"id": "s1", "start": 5.0, "duration": 25.0}]}))
    assert frames.shots[0].end == 30.0


def test_defaults_for_optional_fields():
    frames = load_frames_json_text(json.dumps({"shots": [{"start": 0, "end": 10}]}))
    s = frames.shots[0]
    assert s.id == "shot-001"
    assert s.speech_density == 0.5
    assert s.energy == 0.5
    assert s.faces == 0
    assert s.keywords == []
    assert s.text == ""


def test_bare_list_is_accepted():
    frames = load_frames_json_text(json.dumps([shot()]))
    assert len(frames.shots) == 1


def test_missing_file():
    with pytest.raises(FramesError, match="not found"):
        load_frames("/nonexistent/frames.json")


def test_invalid_json():
    with pytest.raises(FramesError, match="not valid JSON"):
        load_frames_json_text("{not json")


def test_missing_shots_key():
    with pytest.raises(FramesError, match="missing required key 'shots'"):
        load_frames_json_text(json.dumps({"source": "x.mp4"}))


def test_empty_shots_list():
    with pytest.raises(FramesError, match="non-empty"):
        load_frames_json_text(json.dumps({"shots": []}))


def test_shot_missing_start():
    with pytest.raises(FramesError, match="missing required field 'start'"):
        load_frames_json_text(json.dumps({"shots": [{"end": 10}]}))


def test_shot_missing_end_and_duration():
    with pytest.raises(FramesError, match="needs 'end' or 'duration'"):
        load_frames_json_text(json.dumps({"shots": [{"start": 0}]}))


def test_end_before_start_rejected():
    with pytest.raises(FramesError, match="end.*<= start"):
        load_frames_json_text(json.dumps({"shots": [shot(start=30.0, end=10.0)]}))


def test_negative_start_rejected():
    with pytest.raises(FramesError, match="negative start"):
        load_frames_json_text(json.dumps({"shots": [shot(start=-1.0, end=10.0)]}))


def test_non_numeric_start_rejected():
    with pytest.raises(FramesError, match="must be a number"):
        load_frames_json_text(json.dumps({"shots": [shot(start="soon")]}))


def test_out_of_range_density_clamped():
    frames = load_frames_json_text(json.dumps(
        {"shots": [shot(speech_density=2.5, energy=-1.0)]}))
    assert frames.shots[0].speech_density == 1.0
    assert frames.shots[0].energy == 0.0


def test_face_x_out_of_range_rejected():
    with pytest.raises(FramesError, match="face_x"):
        load_frames_json_text(json.dumps({"shots": [shot(face_x=1.5)]}))


def test_keywords_string_coerced_to_list():
    frames = load_frames_json_text(json.dumps({"shots": [shot(keywords="ai")]}))
    assert frames.shots[0].keywords == ["ai"]


def test_keywords_non_string_rejected():
    with pytest.raises(FramesError, match="keywords"):
        load_frames_json_text(json.dumps({"shots": [shot(keywords=[1, 2])]}))


def test_negative_faces_rejected():
    with pytest.raises(FramesError, match="faces"):
        load_frames_json_text(json.dumps({"shots": [shot(faces=-1)]}))


def test_bool_faces_coerced():
    frames = load_frames_json_text(json.dumps({"shots": [shot(faces=True)]}))
    assert frames.shots[0].faces == 1


def test_to_dict_round_trip():
    frames = load_frames_json_text(json.dumps({"shots": [shot()]}))
    d = frames.shots[0].to_dict()
    assert d["duration"] == 30.0
    assert d["id"] == "s1"

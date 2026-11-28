"""Tests for clip suggestion and 9:16 crop guidance."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest

from clipseeker.frames import load_frames
from clipseeker.presets import crop_guidance, get_preset
from clipseeker.suggest import suggest_clips

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


@pytest.fixture()
def frames():
    return load_frames(EXAMPLES / "frames-sample.json")


def test_suggest_returns_top_n(frames):
    clips = suggest_clips(frames, top=3)
    assert len(clips) == 3


def test_suggest_clips_within_preset_band(frames):
    preset = get_preset("fleetzone-shorts")
    for clip in suggest_clips(frames, preset=preset, top=5):
        assert preset.min_duration <= clip.duration <= preset.max_duration


def test_suggest_clips_do_not_overlap(frames):
    clips = suggest_clips(frames, top=5)
    spans = sorted((c.start, c.end) for c in clips)
    for (s1, e1), (s2, e2) in zip(spans, spans[1:]):
        assert e1 <= s2


def test_suggest_sorted_hook_first_with_fleetzone(frames):
    clips = suggest_clips(frames, preset="fleetzone-shorts", top=5)
    hooks = [c.hook for c in clips]
    # Hook-led clips come before non-hook clips.
    assert hooks == sorted(hooks, reverse=True)


def test_suggest_top_one_is_best(frames):
    best = suggest_clips(frames, top=1)[0]
    all_clips = suggest_clips(frames, top=5)
    assert best.start == all_clips[0].start


def test_suggest_with_topics_prefers_matching(frames):
    clips = suggest_clips(frames, top=5, topics=["gaming"])
    ids = [shot for c in clips for shot in c.shot_ids]
    assert "shot-005" in ids


def test_suggest_invalid_top_rejected(frames):
    with pytest.raises(ValueError, match="top must be >= 1"):
        suggest_clips(frames, top=0)


def test_suggest_invalid_band_rejected(frames):
    with pytest.raises(ValueError, match="invalid duration band"):
        suggest_clips(frames, min_duration=60.0, max_duration=30.0)


def test_suggest_unknown_preset_rejected(frames):
    with pytest.raises(ValueError, match="unknown preset"):
        suggest_clips(frames, preset="nope")


def test_suggest_merges_adjacent_shots(frames):
    clips = suggest_clips(frames, top=5)
    merged = [c for c in clips if len(c.shot_ids) > 1]
    assert merged, "expected at least one clip built from merged shots"


def test_suggest_title_hint_mentions_fleetzone(frames):
    clip = suggest_clips(frames, preset="fleetzone-shorts", top=1)[0]
    assert "FleetZone" in clip.title_hint or "Shorts" in clip.title_hint


def test_suggest_to_dict_round_trip(frames):
    clip = suggest_clips(frames, top=1)[0]
    d = clip.to_dict()
    assert d["duration"] == round(clip.end - clip.start, 3)
    assert d["shot_ids"]
    assert "crop_9_16" in d


def test_crop_guidance_1920x1080():
    preset = get_preset("fleetzone-shorts")
    crop = crop_guidance(preset, 1920, 1080)
    assert crop["crop"] == {"x": 656, "y": 0, "w": 608, "h": 1080}
    assert crop["ffmpeg_crop_filter"] == "crop=608:1080:656:0"


def test_crop_guidance_centres_on_face():
    preset = get_preset("fleetzone-shorts")
    crop = crop_guidance(preset, 1920, 1080, face_x=0.1)
    # Face near the left edge: crop clamps to x=0.
    assert crop["crop"]["x"] == 0
    crop_right = crop_guidance(preset, 1920, 1080, face_x=0.95)
    assert crop_right["crop"]["x"] == 1920 - 608


def test_crop_guidance_no_dimensions_returns_fractions():
    preset = get_preset("fleetzone-shorts")
    crop = crop_guidance(preset, None, None)
    assert crop["crop"]["w_frac"] == 0.5625
    assert crop["units"].startswith("fractions")


def test_crop_guidance_safe_title_area():
    preset = get_preset("fleetzone-shorts")
    crop = crop_guidance(preset, 1920, 1080)
    assert crop["safe_title_top_px"] == 108
    assert crop["safe_title_bottom_px"] == 918

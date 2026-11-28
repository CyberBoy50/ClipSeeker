"""Tests for presets and the EDL / ffmpeg layer."""

import json
import subprocess
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest

from clipseeker.edl import (build_edl, cut_clip, ffmpeg_available,
                            ffmpeg_command, write_edl)
from clipseeker.frames import load_frames
from clipseeker.presets import get_preset, list_presets, preset_to_dict
from clipseeker.suggest import suggest_clips

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


# --- presets ---

def test_all_expected_presets_exist():
    names = {p.name for p in list_presets()}
    assert {"fleetzone-shorts", "fleetzone-hook-first", "podcast-vertical",
            "gaming-highlight", "interview-vertical", "tiktok-60",
            "reels-30"} <= names


def test_fleetzone_shorts_targets_54s():
    preset = get_preset("fleetzone-shorts")
    assert preset.target_duration == 54.0
    assert preset.min_duration == 30.0
    assert preset.max_duration == 60.0
    assert preset.width == 1080 and preset.height == 1920
    assert preset.aspect == "9:16"
    assert preset.caption_lang == "en"


def test_get_preset_case_and_underscore_insensitive():
    assert get_preset("FleetZone_Shorts").name == "fleetzone-shorts"


def test_get_preset_unknown_rejected():
    with pytest.raises(ValueError, match="unknown preset"):
        get_preset("no-such-preset")


def test_preset_to_dict_round_trip():
    d = preset_to_dict(get_preset("reels-30"))
    assert d["max_duration"] == 30.0
    assert d["name"] == "reels-30"


def test_gaming_preset_is_energy_led():
    weights = get_preset("gaming-highlight").weights
    assert weights["energy"] > weights["speech"]


def test_podcast_preset_is_speech_led():
    weights = get_preset("podcast-vertical").weights
    assert weights["speech"] > weights["energy"]


# --- ffmpeg command building ---

@pytest.fixture()
def clips():
    frames = load_frames(EXAMPLES / "frames-sample.json")
    return suggest_clips(frames, top=2)


def test_ffmpeg_command_shape(clips):
    cmd = ffmpeg_command("in.mp4", clips[0], "out.mp4",
                         crop_filter="crop=608:1080:656:0")
    assert cmd[0] == "ffmpeg"
    assert cmd[cmd.index("-i") + 1] == "in.mp4"
    assert "-vf" in cmd and "crop=608:1080:656:0" in cmd
    assert cmd[-1] == "out.mp4"
    assert "-ss" in cmd and "-to" in cmd


def test_ffmpeg_command_copy_mode_has_no_filter(clips):
    cmd = ffmpeg_command("in.mp4", clips[0], "out.mp4", re_encode=False)
    assert "-vf" not in cmd
    assert "-c" in cmd and "copy" in cmd


def test_ffmpeg_available_returns_bool():
    assert isinstance(ffmpeg_available(), bool)


def test_cut_clip_without_ffmpeg_raises():
    frames = load_frames(EXAMPLES / "frames-sample.json")
    clip = suggest_clips(frames, top=1)[0]
    with mock.patch("clipseeker.edl.ffmpeg_available", return_value=False):
        with pytest.raises(RuntimeError, match="ffmpeg is not installed"):
            cut_clip("in.mp4", clip, "out.mp4")


def test_cut_clip_failure_reports_ffmpeg_error():
    frames = load_frames(EXAMPLES / "frames-sample.json")
    clip = suggest_clips(frames, top=1)[0]
    fake = subprocess.CompletedProcess(args=[], returncode=1,
                                       stdout="", stderr="boom: bad input\n")
    with mock.patch("clipseeker.edl.ffmpeg_available", return_value=True), \
         mock.patch("clipseeker.edl.subprocess.run", return_value=fake):
        with pytest.raises(RuntimeError, match="ffmpeg failed"):
            cut_clip("in.mp4", clip, "out.mp4")


# --- EDL ---

def test_build_edl_shape(clips):
    edl = build_edl("source.mp4", clips, "fleetzone-shorts", video="source.mp4")
    assert edl["tool"] == "ClipSeeker"
    assert edl["preset"] == "fleetzone-shorts"
    assert edl["clip_count"] == len(clips)
    assert len(edl["clips"]) == len(clips)
    entry = edl["clips"][0]
    assert entry["output_file"].startswith("clip-01_")
    assert "ffmpeg" in entry["ffmpeg_command"]
    assert "EDL only" in edl["note"]


def test_write_edl_round_trip(tmp_path, clips):
    edl = build_edl("source.mp4", clips, "fleetzone-shorts")
    path = write_edl(edl, tmp_path / "edl.json")
    loaded = json.loads(path.read_text(encoding="utf-8"))
    assert loaded["clip_count"] == len(clips)

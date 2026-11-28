"""End-to-end CLI tests (subprocess-free: calls main() directly)."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest

from clipseeker.cli import main

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
FRAMES = str(EXAMPLES / "frames-sample.json")
TRANSCRIPT = str(EXAMPLES / "transcript-sample.json")


def run_cli(argv, capsys):
    code = main(argv)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_cli_score_stdout(capsys):
    code, out, _ = run_cli(["score", "--frames-json", FRAMES], capsys)
    assert code == 0
    data = json.loads(out)
    assert data["shot_count"] == 8
    assert data["shots"][0]["score"] >= data["shots"][-1]["score"]


def test_cli_score_to_file(tmp_path, capsys):
    out_file = tmp_path / "scores.json"
    code, _, _ = run_cli(["score", "--frames-json", FRAMES,
                          "--output", str(out_file)], capsys)
    assert code == 0
    assert json.loads(out_file.read_text())["shot_count"] == 8


def test_cli_suggest_json(capsys):
    code, out, _ = run_cli(["suggest", "--frames-json", FRAMES, "--top", "2"], capsys)
    assert code == 0
    data = json.loads(out)
    assert data["clip_count"] == 2
    assert data["aspect"] == "9:16"


def test_cli_suggest_bad_file_returns_2(capsys):
    code, _, err = run_cli(["suggest", "--frames-json", "/nope.json"], capsys)
    assert code == 2
    assert "error" in err


def test_cli_captions_stdout(capsys):
    code, out, _ = run_cli(["captions", "--transcript", TRANSCRIPT], capsys)
    assert code == 0
    assert "00:00:20,000 --> 00:00:24,500" in out
    assert "The secret nobody tells you about AI tools" in out


def test_cli_captions_to_file(tmp_path, capsys):
    srt = tmp_path / "caps.srt"
    code, _, _ = run_cli(["captions", "--transcript", TRANSCRIPT,
                          "--output", str(srt)], capsys)
    assert code == 0
    assert srt.read_text().startswith("1\n")


def test_cli_captions_bad_lang_returns_2(capsys):
    code, _, err = run_cli(["captions", "--transcript", TRANSCRIPT,
                            "--lang", "klingon"], capsys)
    assert code == 2
    assert "unsupported" in err


def test_cli_presets_list(capsys):
    code, out, _ = run_cli(["presets"], capsys)
    assert code == 0
    assert "fleetzone-shorts" in out
    assert "reels-30" in out


def test_cli_presets_show_one(capsys):
    code, out, _ = run_cli(["presets", "fleetzone-shorts"], capsys)
    assert code == 0
    assert json.loads(out)["target_duration"] == 54.0


def test_cli_presets_unknown_returns_2(capsys):
    code, _, err = run_cli(["presets", "nope"], capsys)
    assert code == 2


def test_cli_cut_dry_run_writes_edl(tmp_path, capsys):
    out_dir = tmp_path / "out"
    code, out, _ = run_cli(["cut", "--frames-json", FRAMES,
                            "--dry-run", "--out-dir", str(out_dir)], capsys)
    assert code == 0
    edl = json.loads((out_dir / "edl.json").read_text())
    assert edl["clip_count"] >= 1
    assert "EDL only" in edl["note"]


def test_cli_cut_without_ffmpeg_writes_edl(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr("clipseeker.cli.ffmpeg_available", lambda: False)
    out_dir = tmp_path / "out"
    code, out, _ = run_cli(["cut", "--frames-json", FRAMES,
                            "--video", "in.mp4", "--out-dir", str(out_dir)], capsys)
    assert code == 0
    assert (out_dir / "edl.json").exists()
    assert "ffmpeg not found" in out


def test_cli_cut_missing_video_with_ffmpeg_returns_2(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr("clipseeker.cli.ffmpeg_available", lambda: True)
    code, _, err = run_cli(["cut", "--frames-json", FRAMES,
                            "--video", str(tmp_path / "missing.mp4"),
                            "--out-dir", str(tmp_path)], capsys)
    assert code == 2
    assert "not found" in err


def test_cli_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0

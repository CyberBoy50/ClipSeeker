"""ClipSeeker command-line interface.

Subcommands:
    score     score every shot in a frames JSON file
    suggest   top N vertical Shorts candidates (9:16, 15–60 s)
    captions  SRT captions from a transcript JSON (en / hi / ur / roman-urdu)
    presets   list or show FleetZone Shorts presets
    cut       cut clips with ffmpeg, or write an EDL JSON when ffmpeg is absent
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .captions import (SUPPORTED_LANGUAGES, TranscriptError, load_transcript,
                       normalise_language, segments_to_srt)
from .edl import build_edl, cut_clip, ffmpeg_available, write_edl
from .frames import FramesError, load_frames
from .presets import get_preset, list_presets, preset_to_dict
from .scoring import score_shots
from .suggest import suggest_clips


def _write_json(data: dict | list, path: str | None) -> str:
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    if path:
        Path(path).write_text(text, encoding="utf-8")
        return f"wrote {path}"
    print(text, end="")
    return ""


def _parse_topics(raw: list[str] | None) -> list[str]:
    topics: list[str] = []
    for item in raw or []:
        topics.extend(t.strip() for t in item.split(",") if t.strip())
    return topics


def cmd_score(args: argparse.Namespace) -> int:
    try:
        frames = load_frames(args.frames_json)
        preset = get_preset(args.preset)
    except (FramesError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    topics = _parse_topics(args.keywords)
    scored = score_shots(frames.shots, topics=topics,
                         weights=preset.weights or None,
                         ideal_min=preset.min_duration,
                         ideal_max=preset.max_duration)
    result = {
        "tool": "ClipSeeker",
        "preset": preset.name,
        "source": frames.source,
        "shot_count": len(scored),
        "shots": [s.to_dict() for s in scored],
    }
    note = _write_json(result, args.output)
    if note:
        print(note)
    else:
        print(f"scored {len(scored)} shots (preset: {preset.name})", file=sys.stderr)
    return 0


def cmd_suggest(args: argparse.Namespace) -> int:
    try:
        frames = load_frames(args.frames_json)
        preset = get_preset(args.preset)
        clips = suggest_clips(frames, preset=preset, top=args.top,
                              topics=_parse_topics(args.keywords),
                              min_duration=args.min_duration,
                              max_duration=args.max_duration)
    except (FramesError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    result = {
        "tool": "ClipSeeker",
        "preset": preset.name,
        "source": frames.source,
        "aspect": "9:16",
        "clip_count": len(clips),
        "clips": [c.to_dict() for c in clips],
    }
    note = _write_json(result, args.output)
    if note:
        print(note)
    if not clips:
        print("no clips fit the duration band — try a shorter min-duration "
              "or check the frames file", file=sys.stderr)
        return 1
    return 0


def cmd_captions(args: argparse.Namespace) -> int:
    try:
        language, segments = load_transcript(args.transcript)
        if args.lang:
            language = normalise_language(args.lang)
        preset = get_preset(args.preset) if args.preset else None
        max_chars = args.max_chars or (preset.caption_max_chars_per_line if preset else 42)
        max_lines = args.max_lines or (preset.caption_max_lines if preset else 2)
        srt = segments_to_srt(segments, max_chars=max_chars, max_lines=max_lines)
    except (TranscriptError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.output:
        Path(args.output).write_text(srt, encoding="utf-8")
        print(f"wrote {args.output} ({language}, {len(segments)} segments)")
    else:
        print(srt, end="")
    return 0


def cmd_presets(args: argparse.Namespace) -> int:
    if args.name:
        try:
            preset = get_preset(args.name)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        print(json.dumps(preset_to_dict(preset), indent=2, ensure_ascii=False))
        return 0
    if args.json:
        print(json.dumps([preset_to_dict(p) for p in list_presets()],
                         indent=2, ensure_ascii=False))
        return 0
    print("ClipSeeker presets (use `clipseeker presets <name>` for detail):\n")
    for preset in list_presets():
        print(f"  {preset.name:<22} {preset.min_duration:.0f}–{preset.max_duration:.0f}s "
              f"target {preset.target_duration:.0f}s  {preset.description}")
    return 0


def cmd_cut(args: argparse.Namespace) -> int:
    try:
        frames = load_frames(args.frames_json)
        preset = get_preset(args.preset)
        clips = suggest_clips(frames, preset=preset, top=args.top,
                              topics=_parse_topics(args.keywords))
    except (FramesError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not clips:
        print("error: no clips fit the duration band", file=sys.stderr)
        return 1
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if not ffmpeg_available() or args.dry_run:
        reason = ("ffmpeg not found on PATH" if not ffmpeg_available()
                  else "dry run requested")
        edl = build_edl(frames.source, clips, preset.name, video=args.video)
        edl_path = out_dir / "edl.json"
        write_edl(edl, edl_path)
        print(f"{reason} — wrote edit-decision-list with {len(clips)} clips "
              f"to {edl_path} (no video was cut)")
        return 0

    if not args.video:
        print("error: --video is required when cutting with ffmpeg", file=sys.stderr)
        return 2
    video = Path(args.video)
    if not video.exists():
        print(f"error: video file not found: {video}", file=sys.stderr)
        return 2
    cut_files: list[str] = []
    for i, clip in enumerate(clips, start=1):
        out_path = out_dir / f"clip-{i:02d}_{clip.start:.1f}-{clip.end:.1f}s.mp4"
        crop = clip.crop or {}
        crop_filter = crop.get("ffmpeg_crop_filter") if isinstance(crop, dict) else None
        try:
            cut_clip(str(video), clip, str(out_path), crop_filter=crop_filter)
        except RuntimeError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        cut_files.append(str(out_path))
        print(f"cut {out_path} ({clip.duration:.1f}s, score {clip.score:.2f})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="clipseeker",
        description="Local-first video clipper: score shots, suggest vertical "
                    "Shorts, generate SRT captions, cut with ffmpeg or emit an EDL.",
    )
    parser.add_argument("--version", action="version", version=f"ClipSeeker {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("score", help="score every shot in a frames JSON file")
    p.add_argument("--frames-json", required=True, help="frames/shot-list JSON file")
    p.add_argument("--preset", default="fleetzone-shorts")
    p.add_argument("--keywords", action="append",
                   help="topic keyword(s), comma-separated; repeatable")
    p.add_argument("--output", help="write JSON scores to this file (default: stdout)")
    p.set_defaults(func=cmd_score)

    p = sub.add_parser("suggest", help="top N vertical Shorts candidates")
    p.add_argument("--frames-json", required=True)
    p.add_argument("--preset", default="fleetzone-shorts")
    p.add_argument("--top", type=int, default=5)
    p.add_argument("--keywords", action="append")
    p.add_argument("--min-duration", type=float, default=None)
    p.add_argument("--max-duration", type=float, default=None)
    p.add_argument("--output", help="write JSON candidates to this file")
    p.set_defaults(func=cmd_suggest)

    p = sub.add_parser("captions", help="SRT captions from a transcript JSON")
    p.add_argument("--transcript", required=True, help="transcript JSON file")
    p.add_argument("--lang", default=None,
                   help=f"override language: {', '.join(SUPPORTED_LANGUAGES)}")
    p.add_argument("--preset", default=None, help="preset for caption style")
    p.add_argument("--max-chars", type=int, default=None)
    p.add_argument("--max-lines", type=int, default=None)
    p.add_argument("--output", help="write .srt to this file (default: stdout)")
    p.set_defaults(func=cmd_captions)

    p = sub.add_parser("presets", help="list or show Shorts presets")
    p.add_argument("name", nargs="?", help="preset name to show in detail")
    p.add_argument("--json", action="store_true", help="list all presets as JSON")
    p.set_defaults(func=cmd_presets)

    p = sub.add_parser("cut", help="cut clips with ffmpeg, or write an EDL JSON")
    p.add_argument("--frames-json", required=True)
    p.add_argument("--video", default=None, help="source video file (needed for ffmpeg cuts)")
    p.add_argument("--preset", default="fleetzone-shorts")
    p.add_argument("--top", type=int, default=5)
    p.add_argument("--keywords", action="append")
    p.add_argument("--out-dir", default="clipseeker-out")
    p.add_argument("--dry-run", action="store_true",
                   help="write the EDL JSON without cutting, even if ffmpeg exists")
    p.set_defaults(func=cmd_cut)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

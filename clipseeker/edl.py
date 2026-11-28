"""Edit-decision-list (EDL) output and ffmpeg cutting.

When ffmpeg is installed, :func:`cut_clips` really cuts the clips.
When it is not, the CLI writes an EDL JSON file instead — a list of
clips with start/end times, crop guidance and the exact ffmpeg command
that would produce each clip — so the edit is never lost and can be
run later on any machine that has ffmpeg.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .suggest import ClipCandidate


def ffmpeg_available() -> bool:
    """True when an ``ffmpeg`` binary is on PATH."""
    return shutil.which("ffmpeg") is not None


def ffmpeg_command(video: str, clip: ClipCandidate, out_path: str,
                   crop_filter: str | None = None,
                   re_encode: bool = True) -> list[str]:
    """Build the ffmpeg command that cuts one clip.

    ``-ss`` before ``-i`` seeks fast; with ``re_encode`` the clip is
    re-encoded to H.264/AAC (needed for the 9:16 crop), otherwise the
    stream is copied losslessly (no crop possible in copy mode).
    """
    cmd = ["ffmpeg", "-y", "-ss", f"{clip.start:.3f}", "-to", f"{clip.end:.3f}",
           "-i", video]
    if re_encode:
        if crop_filter:
            cmd += ["-vf", crop_filter]
        cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart"]
    else:
        cmd += ["-c", "copy"]
    cmd.append(out_path)
    return cmd


def build_edl(source: str | None, clips: list[ClipCandidate],
              preset_name: str, video: str | None = None) -> dict:
    """Build the EDL document for a set of clips."""
    entries = []
    for i, clip in enumerate(clips, start=1):
        crop = clip.crop or {}
        crop_filter = crop.get("ffmpeg_crop_filter") if isinstance(crop, dict) else None
        out_name = f"clip-{i:02d}_{clip.start:.1f}-{clip.end:.1f}s.mp4"
        entry = {
            **clip.to_dict(),
            "output_file": out_name,
            "ffmpeg_command": " ".join(
                ffmpeg_command(video or (source or "input.mp4"), clip, out_name,
                               crop_filter=crop_filter)),
        }
        entries.append(entry)
    return {
        "tool": "ClipSeeker",
        "version": "1.0.0",
        "preset": preset_name,
        "source": source,
        "video": video,
        "clip_count": len(entries),
        "note": ("EDL only — no video was cut because ffmpeg was not "
                 "available. Run the ffmpeg_command for each clip, or "
                 "re-run `clipseeker cut` on a machine with ffmpeg."),
        "clips": entries,
    }


def write_edl(edl: dict, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(edl, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8")
    return path


def cut_clip(video: str, clip: ClipCandidate, out_path: str,
             crop_filter: str | None = None,
             timeout: float = 600.0) -> subprocess.CompletedProcess:
    """Cut one clip with ffmpeg. Raises RuntimeError if ffmpeg is missing."""
    if not ffmpeg_available():
        raise RuntimeError("ffmpeg is not installed; write an EDL instead "
                           "(`clipseeker cut` does this automatically)")
    cmd = ffmpeg_command(video, clip, out_path, crop_filter=crop_filter)
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if result.returncode != 0:
        raise RuntimeError(
            f"ffmpeg failed for clip {clip.start}-{clip.end}s: "
            f"{result.stderr.strip().splitlines()[-1] if result.stderr.strip() else 'unknown error'}"
        )
    return result

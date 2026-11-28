"""Loading and validation of frames / shot-list JSON files.

Frames JSON format (same pattern as ShotSeeker's ``--frames-json``)::

    {
      "source": "podcast-ep12.mp4",          // optional
      "source_width": 1920,                  // optional, for crop guidance
      "source_height": 1080,                 // optional
      "duration": 3600.0,                    // optional, total seconds
      "shots": [
        {
          "id": "shot-001",
          "start": 12.0,
          "end": 28.5,
          "speech_density": 0.9,   // 0..1, fraction of the shot with speech
          "energy": 0.7,           // 0..1, motion / audio energy
          "faces": 1,              // face count, or 0/1
          "face_x": 0.52,          // optional, 0..1 horizontal face centre
          "keywords": ["ai", "tools"],
          "text": "optional transcript snippet for this shot"
        }
      ]
    }

Only ``start`` and ``end`` are required per shot. Everything else is
optional and defaults to neutral values. ``duration`` may be given
instead of ``end`` (``end = start + duration``).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


class FramesError(ValueError):
    """Raised when a frames JSON file is malformed or unusable."""


@dataclass
class Shot:
    """One shot (continuous camera take / segment) of a source video."""

    id: str
    start: float
    end: float
    speech_density: float = 0.5
    energy: float = 0.5
    faces: int = 0
    face_x: float | None = None
    keywords: list[str] = field(default_factory=list)
    text: str = ""

    @property
    def duration(self) -> float:
        return self.end - self.start

    def to_dict(self) -> dict:
        out: dict = {
            "id": self.id,
            "start": round(self.start, 3),
            "end": round(self.end, 3),
            "duration": round(self.duration, 3),
            "speech_density": self.speech_density,
            "energy": self.energy,
            "faces": self.faces,
            "keywords": list(self.keywords),
            "text": self.text,
        }
        if self.face_x is not None:
            out["face_x"] = self.face_x
        return out


@dataclass
class FramesFile:
    source: str | None
    source_width: int | None
    source_height: int | None
    total_duration: float | None
    shots: list[Shot]


def _clamp01(value: object, name: str, default: float) -> float:
    if value is None:
        return default
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise FramesError(f"shot field {name!r} must be a number, got {value!r}") from exc
    if number != number or number in (float("inf"), float("-inf")):
        raise FramesError(f"shot field {name!r} must be finite, got {value!r}")
    return min(1.0, max(0.0, number))


def _parse_shot(raw: object, index: int) -> Shot:
    if not isinstance(raw, dict):
        raise FramesError(f"shot #{index} must be an object, got {type(raw).__name__}")
    if "start" not in raw:
        raise FramesError(f"shot #{index} is missing required field 'start'")
    try:
        start = float(raw["start"])
    except (TypeError, ValueError) as exc:
        raise FramesError(f"shot #{index} field 'start' must be a number") from exc
    if "end" in raw and raw["end"] is not None:
        try:
            end = float(raw["end"])
        except (TypeError, ValueError) as exc:
            raise FramesError(f"shot #{index} field 'end' must be a number") from exc
    elif "duration" in raw and raw["duration"] is not None:
        try:
            end = start + float(raw["duration"])
        except (TypeError, ValueError) as exc:
            raise FramesError(f"shot #{index} field 'duration' must be a number") from exc
    else:
        raise FramesError(f"shot #{index} needs 'end' or 'duration'")
    if end <= start:
        raise FramesError(f"shot #{index} has end ({end}) <= start ({start})")
    if start < 0:
        raise FramesError(f"shot #{index} has negative start ({start})")

    faces_raw = raw.get("faces", 0)
    if isinstance(faces_raw, bool):
        faces = 1 if faces_raw else 0
    else:
        try:
            faces = int(faces_raw)
        except (TypeError, ValueError) as exc:
            raise FramesError(f"shot #{index} field 'faces' must be an integer") from exc
        if faces < 0:
            raise FramesError(f"shot #{index} field 'faces' must be >= 0")

    face_x = raw.get("face_x")
    if face_x is not None:
        try:
            face_x = float(face_x)
        except (TypeError, ValueError) as exc:
            raise FramesError(f"shot #{index} field 'face_x' must be a number") from exc
        if not 0.0 <= face_x <= 1.0:
            raise FramesError(f"shot #{index} field 'face_x' must be within 0..1")

    keywords = raw.get("keywords") or []
    if isinstance(keywords, str):
        keywords = [keywords]
    if not isinstance(keywords, list) or not all(isinstance(k, str) for k in keywords):
        raise FramesError(f"shot #{index} field 'keywords' must be a list of strings")

    text = raw.get("text") or ""
    if not isinstance(text, str):
        raise FramesError(f"shot #{index} field 'text' must be a string")

    return Shot(
        id=str(raw.get("id") or f"shot-{index + 1:03d}"),
        start=start,
        end=end,
        speech_density=_clamp01(raw.get("speech_density"), "speech_density", 0.5),
        energy=_clamp01(raw.get("energy"), "energy", 0.5),
        faces=faces,
        face_x=face_x,
        keywords=[k.strip() for k in keywords if k.strip()],
        text=text.strip(),
    )


def load_frames(path: str | Path) -> FramesFile:
    """Load and validate a frames JSON file."""
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise FramesError(f"frames file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise FramesError(f"frames file is not valid JSON: {exc}") from exc
    if isinstance(data, list):
        data = {"shots": data}
    if not isinstance(data, dict):
        raise FramesError("frames file must be a JSON object (or a list of shots)")
    raw_shots = data.get("shots")
    if raw_shots is None:
        raise FramesError("frames file is missing required key 'shots'")
    if not isinstance(raw_shots, list) or not raw_shots:
        raise FramesError("'shots' must be a non-empty list")
    shots = [_parse_shot(raw, i) for i, raw in enumerate(raw_shots)]
    shots.sort(key=lambda s: s.start)

    width = data.get("source_width")
    height = data.get("source_height")
    for name, value in (("source_width", width), ("source_height", height)):
        if value is not None:
            try:
                ivalue = int(value)
            except (TypeError, ValueError) as exc:
                raise FramesError(f"{name!r} must be an integer") from exc
            if ivalue <= 0:
                raise FramesError(f"{name!r} must be positive")
            if name == "source_width":
                width = ivalue
            else:
                height = ivalue
    total = data.get("duration")
    if total is not None:
        try:
            total = float(total)
        except (TypeError, ValueError) as exc:
            raise FramesError("'duration' must be a number") from exc
        if total <= 0:
            raise FramesError("'duration' must be positive")
    source = data.get("source")
    if source is not None and not isinstance(source, str):
        raise FramesError("'source' must be a string")
    return FramesFile(
        source=source,
        source_width=width,
        source_height=height,
        total_duration=total,
        shots=shots,
    )


def load_frames_json_text(text: str) -> FramesFile:
    """Parse frames JSON from a string (used by tests and the CLI)."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise FramesError(f"not valid JSON: {exc}") from exc
    if isinstance(data, list):
        data = {"shots": data}
    if not isinstance(data, dict) or "shots" not in data:
        raise FramesError("frames data is missing required key 'shots'")
    if not isinstance(data["shots"], list) or not data["shots"]:
        raise FramesError("'shots' must be a non-empty list")
    shots = [_parse_shot(raw, i) for i, raw in enumerate(data["shots"])]
    shots.sort(key=lambda s: s.start)
    return FramesFile(
        source=data.get("source"),
        source_width=data.get("source_width"),
        source_height=data.get("source_height"),
        total_duration=data.get("duration"),
        shots=shots,
    )

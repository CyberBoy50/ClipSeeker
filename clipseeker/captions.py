"""SRT caption generation from a supplied transcript JSON.

Transcript JSON format::

    {
      "language": "en",          // "en" | "hi" | "ur" | "roman-urdu"
      "segments": [
        {"start": 0.5, "end": 3.2, "text": "Hello and welcome back."},
        ...
      ]
    }

The user supplies the transcript text — ClipSeeker does not transcribe
audio (no Whisper/model bundled). Hindi may be given in Devanagari and
Urdu may be given transliterated in Roman letters; both are treated as
plain text and passed through unchanged, only wrapped and timed.

Rules: cues are split so no line exceeds ``max_chars`` and no cue has
more than ``max_lines`` lines; a cue never starts before the previous
cue ends; times are formatted ``HH:MM:SS,mmm``.
"""

from __future__ import annotations

import json
import textwrap
from dataclasses import dataclass
from pathlib import Path


class TranscriptError(ValueError):
    """Raised when a transcript JSON file is malformed."""


SUPPORTED_LANGUAGES = ("en", "hi", "ur", "roman-urdu")
LANGUAGE_ALIASES = {
    "english": "en",
    "hindi": "hi",
    "urdu": "ur",
    "roman urdu": "roman-urdu",
    "roman-urdu": "roman-urdu",
    "romanurdu": "roman-urdu",
}


def normalise_language(lang: str | None) -> str:
    if not lang:
        return "en"
    key = lang.strip().lower()
    key = LANGUAGE_ALIASES.get(key, key)
    if key not in SUPPORTED_LANGUAGES:
        raise TranscriptError(
            f"unsupported caption language {lang!r}; "
            f"supported: {', '.join(SUPPORTED_LANGUAGES)}"
        )
    return key


@dataclass
class Segment:
    start: float
    end: float
    text: str

    def to_dict(self) -> dict:
        return {"start": round(self.start, 3), "end": round(self.end, 3),
                "text": self.text}


def format_timestamp(seconds: float) -> str:
    """Format seconds as SRT timestamp ``HH:MM:SS,mmm``."""
    if seconds < 0:
        raise ValueError("timestamp must be >= 0")
    total_ms = int(round(seconds * 1000))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def wrap_text(text: str, max_chars: int, max_lines: int) -> list[str]:
    """Word-wrap text to at most ``max_lines`` lines of ``max_chars``.

    Words longer than ``max_chars`` are hard-broken. If the text still
    needs more lines than allowed, the extra words are dropped from the
    *display* lines — callers that need the full text should split the
    segment first (see :func:`split_segment`).
    """
    if max_chars < 1 or max_lines < 1:
        raise ValueError("max_chars and max_lines must be >= 1")
    lines = textwrap.wrap(text, width=max_chars, break_long_words=True,
                          break_on_hyphens=False) or [""]
    return lines[:max_lines]


def split_segment(segment: Segment, max_chars: int = 42,
                  max_lines: int = 2) -> list[Segment]:
    """Split one segment into timed sub-cues that fit the line budget.

    Words are distributed across sub-cues in proportion to the segment's
    duration; each sub-cue keeps the words it shows, in order.
    """
    capacity = max_chars * max_lines
    words = segment.text.split()
    if not words or len(segment.text) <= capacity:
        return [segment]
    duration = max(0.001, segment.end - segment.start)
    chunks: list[list[str]] = []
    current: list[str] = []
    current_len = 0
    for word in words:
        add = len(word) + (1 if current else 0)
        if current and current_len + add > capacity:
            chunks.append(current)
            current, current_len = [], 0
            add = len(word)
        current.append(word)
        current_len += add
    if current:
        chunks.append(current)
    out: list[Segment] = []
    for i, chunk in enumerate(chunks):
        frac_start = i / len(chunks)
        frac_end = (i + 1) / len(chunks)
        out.append(Segment(
            start=segment.start + duration * frac_start,
            end=segment.start + duration * frac_end,
            text=" ".join(chunk),
        ))
    return out


def load_transcript(path: str | Path) -> tuple[str, list[Segment]]:
    """Load a transcript JSON file. Returns ``(language, segments)``."""
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise TranscriptError(f"transcript file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise TranscriptError(f"transcript file is not valid JSON: {exc}") from exc
    return parse_transcript(data)


def parse_transcript(data: dict) -> tuple[str, list[Segment]]:
    if not isinstance(data, dict):
        raise TranscriptError("transcript must be a JSON object")
    language = normalise_language(data.get("language", "en"))
    raw = data.get("segments")
    if raw is None:
        raise TranscriptError("transcript is missing required key 'segments'")
    if not isinstance(raw, list) or not raw:
        raise TranscriptError("'segments' must be a non-empty list")
    segments: list[Segment] = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            raise TranscriptError(f"segment #{i} must be an object")
        for field in ("start", "end", "text"):
            if field not in item:
                raise TranscriptError(f"segment #{i} is missing required field {field!r}")
        try:
            start, end = float(item["start"]), float(item["end"])
        except (TypeError, ValueError) as exc:
            raise TranscriptError(f"segment #{i} start/end must be numbers") from exc
        if start < 0 or end <= start:
            raise TranscriptError(f"segment #{i} has invalid times ({start} -> {end})")
        text = str(item["text"]).strip()
        if not text:
            raise TranscriptError(f"segment #{i} has empty text")
        segments.append(Segment(start=start, end=end, text=text))
    segments.sort(key=lambda s: s.start)
    for prev, cur in zip(segments, segments[1:]):
        if cur.start < prev.end:
            raise TranscriptError(
                f"segments overlap: {prev.start}-{prev.end} and {cur.start}-{cur.end}"
            )
    return language, segments


def segments_to_srt(segments: list[Segment], max_chars: int = 42,
                    max_lines: int = 2) -> str:
    """Render segments as SRT text."""
    cues: list[Segment] = []
    for segment in segments:
        cues.extend(split_segment(segment, max_chars, max_lines))
    blocks: list[str] = []
    for i, cue in enumerate(cues, start=1):
        lines = wrap_text(cue.text, max_chars, max_lines)
        blocks.append(
            f"{i}\n{format_timestamp(cue.start)} --> {format_timestamp(cue.end)}\n"
            + "\n".join(lines)
        )
    return "\n\n".join(blocks) + "\n"


def transcript_to_srt(data: dict, max_chars: int = 42,
                      max_lines: int = 2) -> tuple[str, str]:
    """Parse transcript data and render SRT. Returns ``(language, srt)``."""
    language, segments = parse_transcript(data)
    return language, segments_to_srt(segments, max_chars, max_lines)

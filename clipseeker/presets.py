"""FleetZone Shorts presets and the generic preset registry.

A preset bundles the choices a Shorts workflow needs in one name:
target clip length, scoring weights, caption style, hook handling and
the 9:16 safe-crop rules. Nothing here downloads or renders anything —
presets are plain data the other commands consume.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Preset:
    name: str
    description: str
    # Clip geometry
    aspect: str = "9:16"
    width: int = 1080
    height: int = 1920
    min_duration: float = 15.0
    max_duration: float = 60.0
    target_duration: float = 54.0
    # Scoring
    weights: dict = field(default_factory=dict)
    hook_first: bool = True
    # Captions
    caption_lang: str = "en"
    caption_max_chars_per_line: int = 42
    caption_max_lines: int = 2
    caption_position: str = "bottom-centre"
    caption_style: str = "bold-white-with-black-outline"
    # Safe-crop guidance for a 9:16 window inside a landscape source
    safe_margin_top: float = 0.10   # fraction of height kept clear (top)
    safe_margin_bottom: float = 0.15  # fraction kept clear (bottom, captions live here)
    # Suggested title pattern for the clip
    title_template: str = "{hook} | {topic} #Shorts"


PRESETS: dict[str, Preset] = {
    "fleetzone-shorts": Preset(
        name="fleetzone-shorts",
        description=(
            "FleetZone house Short: 54 s target, 1080x1920, hook-first, "
            "Hindi voiceover with English captions."
        ),
        min_duration=30.0,
        max_duration=60.0,
        target_duration=54.0,
        weights={"speech": 0.40, "energy": 0.25, "faces": 0.10,
                 "keywords": 0.15, "duration_fit": 0.10},
        hook_first=True,
        caption_lang="en",
        caption_max_chars_per_line=42,
        caption_max_lines=2,
        title_template="{hook} | FleetZone #Shorts",
    ),
    "fleetzone-hook-first": Preset(
        name="fleetzone-hook-first",
        description=(
            "FleetZone hook-first cut: the strongest opening line leads, "
            "even if a later shot scores higher overall."
        ),
        min_duration=15.0,
        max_duration=60.0,
        target_duration=45.0,
        weights={"speech": 0.35, "energy": 0.30, "faces": 0.10,
                 "keywords": 0.15, "duration_fit": 0.10},
        hook_first=True,
        caption_lang="en",
        caption_max_chars_per_line=36,
        caption_max_lines=2,
        title_template="{hook} #Shorts",
    ),
    "podcast-vertical": Preset(
        name="podcast-vertical",
        description="Interview / podcast talk-head: speech-led, 30–60 s, calm pacing.",
        min_duration=30.0,
        max_duration=60.0,
        target_duration=50.0,
        weights={"speech": 0.50, "energy": 0.10, "faces": 0.20,
                 "keywords": 0.10, "duration_fit": 0.10},
        hook_first=True,
        caption_lang="en",
        caption_max_chars_per_line=42,
        caption_max_lines=2,
    ),
    "gaming-highlight": Preset(
        name="gaming-highlight",
        description="Gaming highlight: energy-led, short and punchy, 15–45 s.",
        min_duration=15.0,
        max_duration=45.0,
        target_duration=30.0,
        weights={"speech": 0.15, "energy": 0.50, "faces": 0.05,
                 "keywords": 0.15, "duration_fit": 0.15},
        hook_first=False,
        caption_lang="en",
        caption_max_chars_per_line=36,
        caption_max_lines=2,
        title_template="{hook} | Gaming #Shorts",
    ),
    "interview-vertical": Preset(
        name="interview-vertical",
        description="Interview vertical: faces + speech, 30–60 s.",
        min_duration=30.0,
        max_duration=60.0,
        target_duration=55.0,
        weights={"speech": 0.40, "energy": 0.15, "faces": 0.25,
                 "keywords": 0.10, "duration_fit": 0.10},
        hook_first=True,
        caption_lang="en",
        caption_max_chars_per_line=42,
        caption_max_lines=2,
    ),
    "tiktok-60": Preset(
        name="tiktok-60",
        description="Generic 60 s TikTok-style vertical clip.",
        min_duration=15.0,
        max_duration=60.0,
        target_duration=58.0,
        weights={},
        hook_first=True,
        caption_lang="en",
        caption_max_chars_per_line=42,
        caption_max_lines=2,
    ),
    "reels-30": Preset(
        name="reels-30",
        description="Instagram Reels: tight 15–30 s cut.",
        min_duration=15.0,
        max_duration=30.0,
        target_duration=28.0,
        weights={"speech": 0.30, "energy": 0.35, "faces": 0.10,
                 "keywords": 0.15, "duration_fit": 0.10},
        hook_first=True,
        caption_lang="en",
        caption_max_chars_per_line=36,
        caption_max_lines=2,
    ),
}


def list_presets() -> list[Preset]:
    """All presets, in registry order."""
    return list(PRESETS.values())


def get_preset(name: str) -> Preset:
    """Look up a preset by name (case-insensitive, dashes/underscores equal)."""
    key = name.strip().lower().replace("_", "-")
    if key not in PRESETS:
        known = ", ".join(sorted(PRESETS))
        raise ValueError(f"unknown preset {name!r}; known presets: {known}")
    return PRESETS[key]


def preset_to_dict(preset: Preset) -> dict:
    return {
        "name": preset.name,
        "description": preset.description,
        "aspect": preset.aspect,
        "width": preset.width,
        "height": preset.height,
        "min_duration": preset.min_duration,
        "max_duration": preset.max_duration,
        "target_duration": preset.target_duration,
        "weights": dict(preset.weights),
        "hook_first": preset.hook_first,
        "caption_lang": preset.caption_lang,
        "caption_max_chars_per_line": preset.caption_max_chars_per_line,
        "caption_max_lines": preset.caption_max_lines,
        "caption_position": preset.caption_position,
        "caption_style": preset.caption_style,
        "safe_margin_top": preset.safe_margin_top,
        "safe_margin_bottom": preset.safe_margin_bottom,
        "title_template": preset.title_template,
    }


def crop_guidance(preset: Preset, source_width: int | None,
                  source_height: int | None,
                  face_x: float | None = None) -> dict:
    """9:16 safe-crop guidance for a vertical clip from a source frame.

    Returns the crop rectangle (x, y, w, h) in source pixels plus the
    safe-title area. With no source dimensions the guidance is given
    as fractions of the frame instead. The crop is centred on the face
    when ``face_x`` is supplied, otherwise on the frame centre, and is
    clamped so it never leaves the frame.
    """
    if source_width is None or source_height is None:
        centre = face_x if face_x is not None else 0.5
        # Without real dimensions, report the standard 9:16 window as
        # fractions of a 16:9 source.
        crop_w_frac = 0.5625
        x_frac = min(max(centre - crop_w_frac / 2, 0.0), 1.0 - crop_w_frac)
        return {
            "aspect": "9:16",
            "crop": {"x_frac": round(x_frac, 4), "y_frac": 0.0,
                     "w_frac": crop_w_frac, "h_frac": 1.0},
            "units": "fractions of source frame (no source dimensions given)",
            "safe_title_top_frac": preset.safe_margin_top,
            "safe_title_bottom_frac": 1.0 - preset.safe_margin_bottom,
            "note": "Centre the speaker in this window; keep captions inside "
                    "the bottom safe area.",
        }
    crop_h = source_height
    crop_w = int(round(source_height * 9 / 16))
    crop_w = min(crop_w, source_width)
    centre_x = (face_x if face_x is not None else 0.5) * source_width
    x = int(round(centre_x - crop_w / 2))
    x = max(0, min(x, source_width - crop_w))
    return {
        "aspect": "9:16",
        "crop": {"x": x, "y": 0, "w": crop_w, "h": crop_h},
        "units": "source pixels",
        "ffmpeg_crop_filter": f"crop={crop_w}:{crop_h}:{x}:0",
        "safe_title_top_px": int(source_height * preset.safe_margin_top),
        "safe_title_bottom_px": int(source_height * (1 - preset.safe_margin_bottom)),
        "note": "Centre the speaker in this window; keep captions inside "
                "the bottom safe area.",
    }

"""ClipSeeker — local-first video clipper CLI with Shorts presets.

Scores shots from a frames/shot-list JSON for clip-worthiness, suggests
vertical Shorts candidates, generates SRT captions (English, Hindi and
Roman Urdu), and either cuts clips with ffmpeg (when installed) or emits
an edit-decision-list (EDL) JSON instead.

No video decoding, no GPU, no network, no model: scoring is feature-based
on the shot/transcript data the user supplies. See README.md for the
honest-limits section.
"""

__version__ = "1.0.0"
__all__ = ["__version__"]

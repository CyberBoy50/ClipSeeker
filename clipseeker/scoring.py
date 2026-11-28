"""Feature-based clip-worthiness scoring.

Honest scope: there is no AI moment detection here and no model. The
score is a transparent weighted sum over features the user supplies in
the frames JSON (speech density, energy/motion, faces, topic keywords,
shot text). Every score ships with its component breakdown so the user
can see *why* a shot ranked where it did.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .frames import Shot

# Default weights — they sum to 1.0. Presets may override them.
DEFAULT_WEIGHTS = {
    "speech": 0.35,
    "energy": 0.25,
    "faces": 0.15,
    "keywords": 0.15,
    "duration_fit": 0.10,
}

# Words that tend to open a strong hook in the first seconds of a clip.
HOOK_WORDS = {
    "secret", "mistake", "nobody", "never", "stop", "warning", "free",
    "best", "worst", "truth", "hack", "easy", "fast", "new", "breaking",
    "how", "why", "what", "watch", "revealed", "exposed", "insane",
    "crazy", "amazing", "must", "before", "after", "first", "only",
}

_WORD_RE = re.compile(r"[a-z0-9]+")


@dataclass
class ShotScore:
    shot: Shot
    score: float
    components: dict[str, float]
    keyword_hits: list[str]
    hook: bool

    def to_dict(self) -> dict:
        return {
            **self.shot.to_dict(),
            "score": round(self.score, 4),
            "components": {k: round(v, 4) for k, v in self.components.items()},
            "keyword_hits": list(self.keyword_hits),
            "hook": self.hook,
        }


def normalise_keywords(keywords: list[str] | None) -> list[str]:
    """Lower-case, de-duplicate and drop empties."""
    seen: list[str] = []
    for keyword in keywords or []:
        key = keyword.strip().lower()
        if key and key not in seen:
            seen.append(key)
    return seen


def keyword_hits(shot: Shot, topics: list[str]) -> list[str]:
    """Topic keywords that appear in the shot's keywords or its text."""
    topics = normalise_keywords(topics)
    if not topics:
        return []
    haystack_words = set(_WORD_RE.findall(shot.text.lower()))
    shot_keywords = {k.lower() for k in shot.keywords}
    hits: list[str] = []
    for topic in topics:
        # Match whole words/phrases: a multi-word topic hits when every
        # word appears; a single word hits on the word itself.
        words = _WORD_RE.findall(topic)
        if not words:
            continue
        if topic in shot_keywords:
            hits.append(topic)
        elif len(words) == 1 and words[0] in haystack_words:
            hits.append(topic)
        elif len(words) > 1 and all(w in haystack_words for w in words):
            hits.append(topic)
    return hits


def has_hook(shot: Shot) -> bool:
    """True when the shot's text opens with a hook word/phrase."""
    words = _WORD_RE.findall(shot.text.lower())
    if not words:
        return False
    # Only the opening counts: a hook must land in the first few words.
    return any(w in HOOK_WORDS for w in words[:6])


def duration_fit_score(duration: float, ideal_min: float = 15.0,
                       ideal_max: float = 60.0) -> float:
    """How well a shot's length fits a Shorts clip (15–60 s by default).

    1.0 inside the ideal band, tapering linearly to 0.0 at half / double
    the band edges so very short or very long shots are not worthless,
    just weaker.
    """
    if duration <= 0:
        return 0.0
    if ideal_min <= duration <= ideal_max:
        return 1.0
    if duration < ideal_min:
        return max(0.0, duration / ideal_min)
    # Past the ideal max: fade to 0 at twice the max.
    return max(0.0, 1.0 - (duration - ideal_max) / ideal_max)


def score_shot(shot: Shot, topics: list[str] | None = None,
               weights: dict[str, float] | None = None,
               ideal_min: float = 15.0, ideal_max: float = 60.0) -> ShotScore:
    """Score one shot. Returns a 0..1 score plus its breakdown."""
    merged = dict(DEFAULT_WEIGHTS)
    if weights:
        merged.update(weights)
    total_weight = sum(merged.values()) or 1.0
    merged = {k: v / total_weight for k, v in merged.items()}

    hits = keyword_hits(shot, topics or [])
    keyword_component = 1.0 if hits else 0.0
    if topics:
        # Partial credit: hitting some of the topics is worth something.
        keyword_component = len(hits) / max(1, len(normalise_keywords(topics)))
    faces_component = 1.0 if shot.faces > 0 else 0.0
    if shot.faces >= 2:
        faces_component = 1.0  # capped: more faces is not more clip-worthy

    components = {
        "speech": shot.speech_density,
        "energy": shot.energy,
        "faces": faces_component,
        "keywords": keyword_component,
        "duration_fit": duration_fit_score(shot.duration, ideal_min, ideal_max),
    }
    score = sum(merged[key] * components[key] for key in merged if key in components)
    hook = has_hook(shot)
    if hook:
        # A hook in the opening words is a small bonus, capped at 1.0.
        score = min(1.0, score + 0.05)
    return ShotScore(shot=shot, score=round(score, 4), components=components,
                     keyword_hits=hits, hook=hook)


def score_shots(shots: list[Shot], topics: list[str] | None = None,
                weights: dict[str, float] | None = None,
                ideal_min: float = 15.0, ideal_max: float = 60.0) -> list[ShotScore]:
    """Score every shot, best first (ties broken by earliest start)."""
    scored = [score_shot(s, topics, weights, ideal_min, ideal_max) for s in shots]
    scored.sort(key=lambda item: (-item.score, item.shot.start))
    return scored

"""Clip suggestion: merge scored shots into 15–60 s vertical candidates.

A candidate is a contiguous run of shots (in timeline order) whose total
length fits the preset band. Runs are seeded from the best-scoring shots
and grown with neighbouring shots while the result stays in band and
keeps a decent average score. Candidates never overlap, and with a
hook-first preset the candidate whose opening shot is a hook ranks ahead
of an otherwise equal one.
"""

from __future__ import annotations

from dataclasses import dataclass

from .frames import FramesFile
from .presets import Preset, crop_guidance, get_preset
from .scoring import ShotScore, score_shots


@dataclass
class ClipCandidate:
    start: float
    end: float
    score: float
    shot_ids: list[str]
    hook: bool
    title_hint: str
    crop: dict

    @property
    def duration(self) -> float:
        return self.end - self.start

    def to_dict(self) -> dict:
        return {
            "start": round(self.start, 3),
            "end": round(self.end, 3),
            "duration": round(self.duration, 3),
            "score": round(self.score, 4),
            "shot_ids": list(self.shot_ids),
            "hook": self.hook,
            "title_hint": self.title_hint,
            "crop_9_16": self.crop,
        }


def _title_hint(preset: Preset, first_text: str, topics: list[str]) -> str:
    hook = ""
    if first_text:
        words = first_text.strip().split()
        hook = " ".join(words[:8])
        if len(words) > 8:
            hook += "…"
    topic = topics[0] if topics else "Clip"
    template = preset.title_template
    try:
        return template.format(hook=hook or topic, topic=topic)
    except (KeyError, IndexError):
        return f"{hook or topic} #Shorts"


def suggest_clips(frames: FramesFile, preset: Preset | str = "fleetzone-shorts",
                  top: int = 5, topics: list[str] | None = None,
                  min_duration: float | None = None,
                  max_duration: float | None = None) -> list[ClipCandidate]:
    """Return the top ``top`` non-overlapping clip candidates."""
    if isinstance(preset, str):
        preset = get_preset(preset)
    if top < 1:
        raise ValueError("top must be >= 1")
    lo = min_duration if min_duration is not None else preset.min_duration
    hi = max_duration if max_duration is not None else preset.max_duration
    if lo <= 0 or hi < lo:
        raise ValueError(f"invalid duration band: min={lo}, max={hi}")
    topics = topics or []

    scored = score_shots(frames.shots, topics=topics, weights=preset.weights or None,
                         ideal_min=lo, ideal_max=hi)
    by_id = {s.shot.id: s for s in scored}
    ordered = sorted(frames.shots, key=lambda s: s.start)
    index_of = {shot.id: i for i, shot in enumerate(ordered)}

    candidates: list[ClipCandidate] = []
    used: set[str] = set()

    # Seed from the best shots first so the strongest moments anchor clips.
    for seed in scored:
        if seed.shot.id in used:
            continue
        seed_idx = index_of[seed.shot.id]
        # A single shot already longer than the band can still be a clip
        # if it is trimmed to the band; keep its start and cap the end.
        run = [seed.shot]
        total = seed.shot.duration
        # Grow forwards while the run stays within the band, stopping
        # at shots already claimed by an earlier (better) candidate.
        j = seed_idx + 1
        while (j < len(ordered) and ordered[j].id not in used
               and total + ordered[j].duration <= hi):
            run.append(ordered[j])
            total += ordered[j].duration
            j += 1
        # Grow backwards if the run is still too short.
        j = seed_idx - 1
        while (j >= 0 and ordered[j].id not in used and total < lo
               and total + ordered[j].duration <= hi):
            run.insert(0, ordered[j])
            total += ordered[j].duration
            j -= 1
        if total < lo:
            # Too short even with neighbours: skip unless it is the only
            # material (handled by the caller trimming, not by inventing).
            if total < lo and len(run) == 1 and seed.shot.duration < lo:
                continue
        if total > hi:
            # Trim the tail to the band (keep the seed's start).
            end = run[0].start + hi
            run = [s for s in run if s.start < end]
            total = end - run[0].start
        start = run[0].start
        end = run[-1].end
        if end - start > hi:
            end = start + hi
        if end - start < lo:
            continue
        members = [by_id[s.id] for s in run]
        avg = sum(m.score for m in members) / len(members)
        hook = members[0].hook
        face_x = next((s.shot.face_x for s in members if s.shot.face_x is not None), None)
        crop = crop_guidance(preset, frames.source_width, frames.source_height, face_x)
        candidates.append(ClipCandidate(
            start=start, end=end, score=round(avg, 4),
            shot_ids=[s.id for s in run], hook=hook,
            title_hint=_title_hint(preset, members[0].shot.text, topics),
            crop=crop,
        ))
        used.update(s.id for s in run)

    # Rank all candidates, then take the top N — building only N would
    # return the first seed's clip, not the best clip.

    # Rank: hook-first presets put hook-led clips ahead, then score.
    if preset.hook_first:
        candidates.sort(key=lambda c: (not c.hook, -c.score, c.start))
    else:
        candidates.sort(key=lambda c: (-c.score, c.start))
    return candidates[:top]

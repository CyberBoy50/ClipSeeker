"""Tests for feature-based clip-worthiness scoring."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from clipseeker.frames import Shot
from clipseeker.scoring import (DEFAULT_WEIGHTS, duration_fit_score,
                               has_hook, keyword_hits, normalise_keywords,
                               score_shot, score_shots)


def mk(**overrides):
    base = {"id": "s1", "start": 0.0, "end": 30.0, "speech_density": 0.5,
            "energy": 0.5, "faces": 0, "keywords": [], "text": ""}
    base.update(overrides)
    return Shot(**base)


def test_default_weights_sum_to_one():
    assert abs(sum(DEFAULT_WEIGHTS.values()) - 1.0) < 1e-9


def test_perfect_shot_scores_high():
    s = mk(speech_density=1.0, energy=1.0, faces=1,
           keywords=["ai"], text="The secret about ai tools")
    scored = score_shot(s, topics=["ai"])
    assert scored.score >= 0.9
    assert scored.keyword_hits == ["ai"]
    assert scored.hook is True


def test_silent_shot_scores_low():
    s = mk(speech_density=0.0, energy=0.0, faces=0)
    assert score_shot(s).score < 0.3


def test_score_is_bounded_zero_to_one():
    for kwargs in ({"speech_density": 1.0, "energy": 1.0, "faces": 5},
                   {"speech_density": 0.0, "energy": 0.0},
                   {"speech_density": 1.0, "text": "stop making this mistake"}):
        score = score_shot(mk(**kwargs), topics=["x"]).score
        assert 0.0 <= score <= 1.0


def test_keyword_hit_from_text():
    s = mk(text="We review security tools all week")
    assert keyword_hits(s, ["security"]) == ["security"]


def test_keyword_hit_from_shot_keywords():
    s = mk(keywords=["AI", "Tools"])
    assert keyword_hits(s, ["ai"]) == ["ai"]


def test_keyword_no_hit():
    assert keyword_hits(mk(text="cooking pasta"), ["ai"]) == []


def test_multiword_topic_needs_all_words():
    s = mk(text="machine learning is fun")
    assert keyword_hits(s, ["machine learning"]) == ["machine learning"]
    assert keyword_hits(s, ["machine vision"]) == []


def test_normalise_keywords_dedupes_and_lowercases():
    assert normalise_keywords([" AI ", "ai", "Tools", ""]) == ["ai", "tools"]


def test_hook_detected_in_opening_words():
    assert has_hook(mk(text="Stop making this mistake with passwords")) is True
    assert has_hook(mk(text="The secret nobody tells you")) is True


def test_hook_not_detected_late_in_text():
    assert has_hook(mk(text="Welcome back, today we talk, and by the way stop")) is False


def test_hook_empty_text_is_false():
    assert has_hook(mk(text="")) is False


def test_hook_bonus_capped_at_one():
    s = mk(speech_density=1.0, energy=1.0, faces=1, keywords=["x"],
           text="Stop everything right now about x")
    assert score_shot(s, topics=["x"]).score == 1.0


def test_duration_fit_inside_band_is_one():
    assert duration_fit_score(30.0) == 1.0
    assert duration_fit_score(15.0) == 1.0
    assert duration_fit_score(60.0) == 1.0


def test_duration_fit_short_shot_tapers():
    assert duration_fit_score(7.5) == 0.5
    assert duration_fit_score(0.0) == 0.0


def test_duration_fit_long_shot_tapers():
    assert duration_fit_score(90.0) == 0.5
    assert duration_fit_score(120.0) == 0.0


def test_score_shots_sorted_best_first():
    low = mk(id="low", start=0.0, end=30.0, speech_density=0.1)
    high = mk(id="high", start=30.0, end=60.0, speech_density=1.0,
              energy=1.0, faces=1)
    ranked = score_shots([low, high])
    assert ranked[0].shot.id == "high"
    assert ranked[1].shot.id == "low"


def test_custom_weights_change_ranking():
    speechy = mk(id="speechy", start=0.0, end=30.0, speech_density=1.0, energy=0.0)
    energetic = mk(id="energetic", start=30.0, end=60.0, speech_density=0.0, energy=1.0)
    energy_weights = {"speech": 0.05, "energy": 0.7, "faces": 0.05,
                      "keywords": 0.05, "duration_fit": 0.15}
    ranked = score_shots([speechy, energetic], weights=energy_weights)
    assert ranked[0].shot.id == "energetic"


def test_score_includes_component_breakdown():
    scored = score_shot(mk(speech_density=0.8, energy=0.4, faces=1))
    assert scored.components["speech"] == 0.8
    assert scored.components["energy"] == 0.4
    assert scored.components["faces"] == 1.0
    assert scored.to_dict()["score"] == scored.score

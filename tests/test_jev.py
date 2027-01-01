"""Duplicate detection, with the Jev client faked."""
from types import SimpleNamespace

import pytest

import config
from services import jev


@pytest.fixture
def fake_jev(monkeypatch):
    """Set .answer to (choice, confidence) or an exception; .calls counts requests."""
    state = SimpleNamespace(answer=("none", 0.9), calls=0)

    def system_one(**kwargs):
        state.calls += 1
        if isinstance(state.answer, Exception):
            raise state.answer
        choice, confidence = state.answer
        return SimpleNamespace(
            choices={"story": SimpleNamespace(choice=choice, confidence=confidence)}
        )

    monkeypatch.setattr(jev, "_client", SimpleNamespace(system_one=system_one))
    monkeypatch.setattr(config, "DUPLICATE_MIN_CONFIDENCE", 0.7)
    return state


@pytest.mark.parametrize("answer, match", [
    (("s1", 0.95), "Fed lowers rates"),
    (("s1", 0.7), "Fed lowers rates"),
    (("s1", 0.6), None),  # not sure enough: treat as new
    (("none", 0.99), None),
])
def test_find_duplicate(fake_jev, answer, match):
    fake_jev.answer = answer
    result = jev.find_duplicate("Fed cuts", ["Oil jumps", "Fed lowers rates"])
    assert result == {"match": match, "confidence": answer[1]}


def test_find_duplicate_skips_call_with_nothing_to_compare(fake_jev):
    assert jev.find_duplicate("Fed cuts", [])["match"] is None
    assert fake_jev.calls == 0


def test_find_duplicate_returns_none_on_api_failure(fake_jev):
    fake_jev.answer = RuntimeError("down")
    assert jev.find_duplicate("Fed cuts", ["Oil jumps"]) is None


def test_dedupe_headlines_drops_repeats_and_stops_at_limit(fake_jev):
    articles = [{"title": t} for t in "abcd"]
    fake_jev.answer = ("s0", 0.9)
    assert jev.dedupe_headlines(articles, 8) == articles[:1]
    fake_jev.answer = ("none", 0.9)
    assert jev.dedupe_headlines(articles, 2) == articles[:2]


def test_dedupe_headlines_keeps_everything_on_api_failure(fake_jev):
    fake_jev.answer = RuntimeError("down")
    articles = [{"title": t} for t in "abc"]
    assert jev.dedupe_headlines(articles, 8) == articles

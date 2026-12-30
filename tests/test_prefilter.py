import pytest

import config
from services import prefilter


@pytest.fixture(autouse=True)
def fixed_lists(monkeypatch):
    """Use known keyword/block lists (independent of any local .env overrides)."""
    monkeypatch.setattr(config, "PREFILTER_ENABLED", True)
    monkeypatch.setattr(config, "PREFILTER_KEYWORDS", ["war", "rate cut", "bitcoin", "ihsg"])
    monkeypatch.setattr(config, "PREFILTER_BLOCK", ["prediksi", "price prediction"])
    monkeypatch.setattr(prefilter, "_pattern", None)
    monkeypatch.setattr(prefilter, "_block_pattern", None)


def article(title, description=""):
    return {"title": title, "description": description}


def test_keyword_match_passes():
    assert prefilter.is_relevant(article("Fed signals a rate cut in March"))


def test_keyword_in_snippet_passes():
    assert prefilter.is_relevant(article("Markets wrap", "Bitcoin jumps 5% overnight"))


def test_no_keyword_is_dropped():
    assert not prefilter.is_relevant(article("Company opens new office"))


def test_word_boundary_war_does_not_match_warehouse():
    assert not prefilter.is_relevant(article("Retailer expands warehouse network"))


def test_matching_is_case_insensitive():
    assert prefilter.is_relevant(article("IHSG closes higher"))


def test_blocklist_wins_over_keyword():
    assert not prefilter.is_relevant(article("Prediksi IHSG hari ini"))
    assert not prefilter.is_relevant(article("Bitcoin price prediction for 2027"))


def test_disabled_gate_lets_everything_through(monkeypatch):
    monkeypatch.setattr(config, "PREFILTER_ENABLED", False)
    assert prefilter.is_relevant(article("Company opens new office"))

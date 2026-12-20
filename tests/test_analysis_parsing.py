"""The LLM response parsers must survive fences, preambles and garbage."""
from types import SimpleNamespace

import pytest

from services import analysis

BLANK = {"sentiment": "", "tickers": []}


@pytest.fixture
def fake_claude(monkeypatch):
    """Replace the client; set .reply (text or exception), read .sent."""
    state = SimpleNamespace(reply="", sent=None)

    def create(**kwargs):
        state.sent = kwargs
        if isinstance(state.reply, Exception):
            raise state.reply
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=state.reply)])

    monkeypatch.setattr(
        analysis, "_client", SimpleNamespace(messages=SimpleNamespace(create=create))
    )
    return state


# ---- _parse (sentiment + tickers) ----

def test_parse_plain_json_fills_defaults():
    assert analysis._parse('{"sentiment": "bullish"}') == {"sentiment": "bullish", "tickers": []}


def test_parse_strips_code_fence():
    out = analysis._parse('```json\n{"sentiment": "bearish", "tickers": ["AAPL"]}\n```')
    assert out == {"sentiment": "bearish", "tickers": ["AAPL"]}


def test_parse_finds_json_after_preamble():
    assert analysis._parse('Here you go:\n{"sentiment": "neutral"}')["sentiment"] == "neutral"


def test_parse_garbage_gives_blank_tags():
    assert analysis._parse("not json at all") == BLANK


# ---- analyze_article ----

def test_analyze_article(fake_claude):
    fake_claude.reply = '{"sentiment": "bullish", "tickers": ["SPY"]}'
    out = analysis.analyze_article({"title": "Fed cuts rates", "source": "Reuters"})
    assert out == {"sentiment": "bullish", "tickers": ["SPY"]}
    prompt = fake_claude.sent["messages"][0]["content"]
    assert "Headline: Fed cuts rates" in prompt
    assert "(no snippet)" in prompt


def test_analyze_article_api_failure_gives_blank_tags(fake_claude):
    fake_claude.reply = RuntimeError("overloaded")
    assert analysis.analyze_article({"title": "x"}) == BLANK


# ---- duplicate detection ----

def test_dupe_flags_parsed():
    text = '[{"index": 0, "duplicate": false}, {"index": 1, "duplicate": true}]'
    assert analysis._parse_dupe_flags(text, 2) == [False, True]


def test_dupe_flags_ignore_bad_index():
    assert analysis._parse_dupe_flags('[{"index": 7, "duplicate": true}]', 1) == [False]


def test_dupe_flags_fail_closed_on_garbage():
    # Unparseable -> keep everything (never wrongly drop a story).
    assert analysis._parse_dupe_flags("???", 3) == [False, False, False]


def test_flag_duplicates_compares_with_posted_titles(fake_claude):
    fake_claude.reply = '[{"index": 0, "duplicate": true}]'
    assert analysis.flag_duplicates([{"title": "Fed cuts"}], ["Fed lowers rates"]) == [True]
    assert "- Fed lowers rates" in fake_claude.sent["messages"][0]["content"]


def test_flag_duplicates_skips_call_with_nothing_to_compare(fake_claude):
    assert analysis.flag_duplicates([{"title": "Fed cuts"}], []) == [False]
    assert fake_claude.sent is None


def test_flag_duplicates_returns_none_on_api_failure(fake_claude):
    fake_claude.reply = RuntimeError("overloaded")
    assert analysis.flag_duplicates([{"title": "a"}, {"title": "b"}]) is None

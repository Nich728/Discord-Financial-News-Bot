"""The LLM response parsers must survive fences, preambles and garbage."""
from services import analysis


# ---- _parse (Stage 2 single-article JSON) ----

def test_parse_plain_json():
    out = analysis._parse('{"summary": "S", "impact": "high", "tickers": ["AAPL"]}')
    assert out["summary"] == "S"
    assert out["impact"] == "high"
    assert out["tickers"] == ["AAPL"]
    assert out["sentiment"] == "neutral"  # default filled in


def test_parse_strips_code_fence():
    out = analysis._parse('```json\n{"summary": "S", "impact": "medium"}\n```')
    assert out["impact"] == "medium"


def test_parse_finds_json_after_preamble():
    out = analysis._parse('Here is the analysis:\n{"summary": "S", "impact": "low"}')
    assert out["summary"] == "S"


def test_parse_garbage_falls_back_to_summary_text():
    out = analysis._parse("not json at all")
    assert out["summary"] == "not json at all"
    assert out["impact"] == "low"


# ---- _parse_classifications (Stage 1 batch) ----

def test_classifications_parsed_by_index():
    text = (
        '[{"index": 0, "impact": "low", "duplicate": false},'
        ' {"index": 1, "impact": "high", "duplicate": true}]'
    )
    out = analysis._parse_classifications(text, 2)
    assert out == [
        {"impact": "low", "duplicate": False},
        {"impact": "high", "duplicate": True},
    ]


def test_classifications_fail_open_on_garbage():
    # Unparseable -> every item "high" (re-judged by Stage 2), never a duplicate.
    out = analysis._parse_classifications("sorry, I can't", 3)
    assert out == [{"impact": "high", "duplicate": False}] * 3


def test_classifications_missing_items_keep_defaults():
    out = analysis._parse_classifications('[{"index": 1, "impact": "low"}]', 3)
    assert out[0] == {"impact": "high", "duplicate": False}
    assert out[1] == {"impact": "low", "duplicate": False}


def test_classifications_ignore_bad_index_and_impact():
    text = '[{"index": 7, "impact": "low"}, {"index": 0, "impact": "huge"}]'
    out = analysis._parse_classifications(text, 1)
    assert out == [{"impact": "high", "duplicate": False}]


def test_classifications_inside_fence():
    text = '```json\n[{"index": 0, "impact": "medium", "duplicate": false}]\n```'
    assert analysis._parse_classifications(text, 1)[0]["impact"] == "medium"


# ---- _parse_dupe_flags (/tickernews dedup) ----

def test_dupe_flags_parsed():
    text = '[{"index": 0, "duplicate": false}, {"index": 1, "duplicate": true}]'
    assert analysis._parse_dupe_flags(text, 2) == [False, True]


def test_dupe_flags_fail_closed_on_garbage():
    # Unparseable -> keep everything (never wrongly drop a story).
    assert analysis._parse_dupe_flags("???", 3) == [False, False, False]

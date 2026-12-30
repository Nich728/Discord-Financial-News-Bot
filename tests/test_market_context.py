import pandas as pd

from services import market_context


def test_format_index_line_shows_percent_changes():
    closes = pd.Series([100.0, 101.0, 102.0, 103.0, 104.0, 110.0])
    line = market_context._format_line("S&P 500", "index", closes)
    # 1d: 104 -> 110 = +5.77%; 5d: 100 -> 110 = +10.00%
    assert line == "- S&P 500: 110.00 (1d +5.77%, 5d +10.00%)"


def test_format_yield_line_shows_point_changes():
    closes = pd.Series([4.00, 4.10, 4.25])
    line = market_context._format_line("US 10Y Treasury yield", "yield", closes)
    assert line == "- US 10Y Treasury yield: 4.25% (1d +0.15 pts, 5d +0.25 pts)"


def test_format_single_close_has_zero_change():
    line = market_context._format_line("Gold (USD/oz)", "commodity", pd.Series([2000.0]))
    assert line == "- Gold (USD/oz): 2,000.00 (1d +0.00%, 5d +0.00%)"


def test_build_context_without_snapshot_says_unavailable(temp_db, monkeypatch):
    monkeypatch.setattr(market_context, "get_snapshot", lambda: "")
    temp_db.add_posted_story("BI holds rate at 5.75%", "id")
    text = market_context.build_context()
    assert "Market snapshot: unavailable" in text
    assert "- BI holds rate at 5.75%" in text

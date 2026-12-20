from services import publisher

ARTICLE = {"title": "Fed cuts rates", "url": "https://example.com/fed", "source": "Reuters"}
TAGS = {"sentiment": "bullish", "tickers": ["SPY"]}
JEV = {"impact": "high", "confidence": 0.87, "market": "us", "market_confidence": 0.93}


def fields(embed):
    return {f.name: f.value for f in embed.fields}


def test_news_embed():
    embed = publisher.build_news_embed(ARTICLE, TAGS, JEV)
    assert embed.description == "# [Fed cuts rates](https://example.com/fed)"
    assert fields(embed) == {"Sentiment": "Bullish", "Impact": "High (0.87)", "Tickers": "SPY"}
    assert embed.footer.text == "Reuters • Channel: us (0.93) • Not financial advice"


def test_unknown_parts_are_left_out():
    embed = publisher.build_news_embed(ARTICLE, {"sentiment": "", "tickers": []}, None)
    assert fields(embed) == {}
    assert embed.footer.text == "Reuters • Not financial advice"


def test_headline_escapes_markdown_and_url():
    out = publisher._headline("[BREAKING] S&P *up*\n5%", "https://e.com/a_(b) c")
    assert out == r"# [\[BREAKING\] S&P \*up\* 5%](https://e.com/a_%28b%29%20c)"

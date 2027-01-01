from services import publisher

ARTICLE = {"title": "Fed cuts rates", "url": "https://example.com/fed", "source": "Reuters"}
JEV = {"impact": "high", "confidence": 0.87, "market": "us", "market_confidence": 0.93}


def test_news_embed_is_just_the_headline():
    embed = publisher.build_news_embed(ARTICLE, JEV)
    assert embed.description == "# [Fed cuts rates](https://example.com/fed)"
    assert not embed.fields
    assert embed.footer.text == "Reuters • Impact: high (0.87) • Channel: us (0.93)"


def test_news_embed_without_jev():
    assert publisher.build_news_embed(ARTICLE).footer.text == "Reuters"


def test_headline_escapes_markdown_and_url():
    out = publisher._headline("[BREAKING] S&P *up*\n5%", "https://e.com/a_(b) c")
    assert out == r"# [\[BREAKING\] S&P \*up\* 5%](https://e.com/a_%28b%29%20c)"

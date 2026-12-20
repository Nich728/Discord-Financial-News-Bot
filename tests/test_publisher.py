from services import publisher

ARTICLE = {"title": "Fed cuts rates", "url": "https://example.com/fed", "source": "Reuters"}
ANALYSIS = {
    "summary": "The Fed cut rates by 25bp.",
    "sentiment": "bullish",
    "impact": "high",
    "tickers": ["SPY"],
    "market_impact": "Lower yields support equities.",
}
JEV = {"impact": "high", "confidence": 0.87, "market": "us", "market_confidence": 0.93}


def fields(embed):
    return {f.name: f.value for f in embed.fields}


def test_plain_embed_without_jev():
    embed = publisher.build_news_embed(ARTICLE, ANALYSIS)
    f = fields(embed)
    assert f["Impact"] == "High"
    assert f["How it impacts the market"] == "Lower yields support equities."
    assert embed.footer.text == "Reuters • Not financial advice"


def test_jev_embed_shows_both_verdicts_and_routing():
    embed = publisher.build_news_embed(ARTICLE, ANALYSIS, jev=JEV, trigger="both", routed_by="jev")
    f = fields(embed)
    assert f["Impact (Haiku)"] == "High"
    assert f["Impact (Jev)"] == "High (0.87) ✅"
    assert "Posted by: both" in embed.footer.text
    assert "Channel: us (jev 0.93)" in embed.footer.text


def test_jev_disagreement_and_feed_fallback():
    jev = {**JEV, "impact": "low"}
    embed = publisher.build_news_embed(ARTICLE, ANALYSIS, jev=jev, trigger="haiku", routed_by="feed")
    assert fields(embed)["Impact (Jev)"] == "Low (0.87) ⚠️"
    assert "Channel: feed fallback" in embed.footer.text


def test_old_rationale_key_still_rendered():
    analysis = {**ANALYSIS, "market_impact": "", "rationale": "Old-style text."}
    embed = publisher.build_news_embed(ARTICLE, analysis)
    assert fields(embed)["How it impacts the market"] == "Old-style text."

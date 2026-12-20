import config
from services import news


def art(title):
    return {"title": title, "url": f"https://example.com/{abs(hash(title))}"}


def test_dedupe_keeps_first_of_near_duplicates():
    articles = [
        art("Apple shares rise after record iPhone sales"),
        art("Apple shares rise on record iPhone sales"),
        art("Oil prices fall as OPEC boosts output"),
    ]
    kept = news._dedupe_similar(articles)
    assert [a["title"] for a in kept] == [
        "Apple shares rise after record iPhone sales",
        "Oil prices fall as OPEC boosts output",
    ]


def test_dedupe_keeps_distinct_headlines():
    articles = [
        art("Bank Indonesia holds rates steady"),
        art("Bitcoin ETF sees record inflows"),
    ]
    assert len(news._dedupe_similar(articles)) == 2


def test_dedupe_empty_list():
    assert news._dedupe_similar([]) == []


def test_is_trusted_matches_source_or_url(monkeypatch):
    monkeypatch.setattr(config, "TRUSTED_SOURCES", ["bloomberg technoz", "bloombergtechnoz"])
    assert news._is_trusted("Bloomberg Technoz", "https://x.com/a")
    assert news._is_trusted("", "https://www.bloombergtechnoz.com/detail-news/1")
    assert not news._is_trusted("Kompas", "https://kompas.com/a")

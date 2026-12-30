import time


def test_seen_articles(temp_db):
    assert not temp_db.is_seen("https://a")
    temp_db.mark_seen("https://a")
    temp_db.mark_seen("https://a")  # idempotent
    assert temp_db.is_seen("https://a")


def test_recent_posted_stories_newest_first_and_by_market(temp_db):
    temp_db.add_posted_story("first", "us")
    time.sleep(0.01)
    temp_db.add_posted_story("second", "crypto")
    assert temp_db.recent_posted_stories(None) == ["second", "first"]
    assert temp_db.recent_posted_stories("us") == ["first"]


def test_recent_posted_stories_respects_limit(temp_db):
    for i in range(5):
        temp_db.add_posted_story(f"story {i}", "us")
    assert len(temp_db.recent_posted_stories(None, 48, 3)) == 3


def test_watchlist_add_list_remove(temp_db):
    temp_db.add_watch("aapl", "us")
    temp_db.add_watch("BBCA", "id")
    temp_db.add_watch("AAPL", "us")  # duplicate ignored (symbol upper-cased)
    assert temp_db.list_watch() == [
        {"symbol": "BBCA", "market": "id"},
        {"symbol": "AAPL", "market": "us"},
    ]
    temp_db.remove_watch("aapl", "us")
    assert temp_db.list_watch() == [{"symbol": "BBCA", "market": "id"}]

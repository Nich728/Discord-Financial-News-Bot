"""poll_market end to end, with feeds, Jev and Discord faked."""
import asyncio

import pytest

import config
import scheduler


class FakeChannel:
    def __init__(self):
        self.sent = []

    async def send(self, embed):
        self.sent.append(embed)


class FakeBot:
    def __init__(self):
        self.channels = {1: FakeChannel(), 2: FakeChannel()}

    def get_channel(self, channel_id):
        return self.channels.get(channel_id)


def art(name, **extra):
    return {"title": name, "url": f"https://e.com/{name}", "source": "S", "market": "us", **extra}


def rating(impact, market="us"):
    return {"impact": impact, "confidence": 0.9, "market": market, "market_confidence": 0.9}


NEW = {"match": None, "confidence": 0.9}


@pytest.fixture
def poll(temp_db, tmp_path, monkeypatch):
    """Call poll(articles, ratings, find) -> FakeBot.

    ratings: {title: rating or None}; find replaces jev.find_duplicate.
    """
    monkeypatch.chdir(tmp_path)  # duplicates.log goes here
    monkeypatch.setattr(config, "CHANNELS", {"us": 1, "crypto": 2})
    monkeypatch.setattr(config, "MIN_IMPACT", "high")
    monkeypatch.setattr(config, "TRUSTED_MIN_IMPACT", "medium")
    monkeypatch.setattr(config, "MAX_ARTICLES_PER_POLL", 3)
    monkeypatch.setattr(config, "AUDIT_GATE", False)
    monkeypatch.setattr(scheduler.prefilter, "is_relevant", lambda a: True)

    def run(articles, ratings, find=lambda title, recent: NEW):
        monkeypatch.setattr(scheduler.news, "fetch_all", lambda m: articles)
        monkeypatch.setattr(scheduler.jev, "classify", lambda a: ratings[a["title"]])
        monkeypatch.setattr(scheduler.jev, "find_duplicate", find)
        bot = FakeBot()
        asyncio.run(scheduler.poll_market(bot, "us"))
        return bot

    run.db = temp_db
    return run


def test_only_articles_meeting_the_bar_post_to_jevs_channel(poll):
    articles = [art("a"), art("b"), art("c", trusted=True), art("d")]
    bot = poll(articles, {
        "a": rating("high"), "b": rating("medium"),
        "c": rating("medium"), "d": rating("high", "crypto"),
    })
    assert len(bot.channels[1].sent) == 2  # a, and trusted c at the lower bar
    assert len(bot.channels[2].sent) == 1  # d
    assert all(poll.db.is_seen(a["url"]) for a in articles)


def test_jev_failure_is_retried(poll):
    bot = poll([art("a")], {"a": None})
    assert bot.channels[1].sent == []
    assert not poll.db.is_seen(art("a")["url"])


def test_duplicate_check_failure_is_retried(poll):
    bot = poll([art("a")], {"a": rating("high")}, find=lambda title, recent: None)
    assert bot.channels[1].sent == []
    assert not poll.db.is_seen(art("a")["url"])


def test_story_posted_earlier_in_the_same_poll_counts(poll):
    def find(title, recent):
        return {"match": "a", "confidence": 0.95} if "a" in recent else NEW

    bot = poll([art("a"), art("b")], {"a": rating("high"), "b": rating("high")}, find)
    assert len(bot.channels[1].sent) == 1
    assert poll.db.is_seen(art("b")["url"])
    with open("duplicates.log", encoding="utf-8") as f:
        assert '"b" (S) matches "a" (0.95)' in f.read()


def test_articles_over_the_post_limit_carry_over(poll):
    articles = [art(n) for n in "abcde"]
    ratings = {n: rating("high") for n in "abcde"}
    assert len(poll(articles, ratings).channels[1].sent) == 3
    assert not poll.db.is_seen(art("d")["url"])
    assert len(poll(articles, ratings).channels[1].sent) == 2


def test_no_duplicate_check_when_nothing_passes(poll):
    def find(title, recent):
        raise AssertionError("should not be called")

    assert poll([art("a")], {"a": rating("low")}, find).channels[1].sent == []

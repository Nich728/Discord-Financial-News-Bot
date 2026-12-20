"""Scheduled auto-push: poll news per market, analyze, and post to channels."""
import asyncio
import random
from datetime import datetime, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler

import config
from services import analysis, jev, news, prefilter, publisher
from storage import db

IMPACT_RANK = {"low": 1, "medium": 2, "high": 3}

DUPLICATES_LOG = "duplicates.log"
AUDIT_LOG = "gate_audit.log"


def _log_to_file(filename: str, line: str, url: str = ""):
    """Append a timestamped line to a local log file (best-effort)."""
    try:
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(filename, "a", encoding="utf-8") as f:
            f.write(f"{stamp} {line}\n")
            if url:
                f.write(f"    {url}\n")
    except Exception as e:  # noqa: BLE001 - logging must never break a poll
        print(f"[scheduler] could not write {filename}: {e}")


async def poll_market(bot, market: str):
    channel_id = config.CHANNELS.get(market)
    if not channel_id:
        return
    channel = bot.get_channel(channel_id)
    if channel is None:
        print(f"[scheduler] channel for '{market}' not found (id={channel_id})")
        return

    try:
        articles = await asyncio.to_thread(news.fetch_all, market)
    except Exception as e:  # noqa: BLE001
        print(f"[scheduler] fetch failed for {market}: {e}")
        return

    min_rank = IMPACT_RANK.get(config.MIN_IMPACT, 3)
    trusted_rank = IMPACT_RANK.get(config.TRUSTED_MIN_IMPACT, 2)

    # Free keyword gate -> collect unseen candidates + track what got dropped.
    # Trusted sources bypass the gate entirely (Jev still judges impact).
    dropped = []
    candidates = []
    for article in articles:
        if len(candidates) >= config.MAX_SCAN_PER_POLL:
            break
        if db.is_seen(article["url"]):
            continue
        if not article.get("trusted") and not prefilter.is_relevant(article):
            db.mark_seen(article["url"])
            dropped.append(article)
            continue
        candidates.append(article)

    # Jev alone judges impact. Articles are marked seen only once dealt with, so
    # a failed call or a full poll leaves them to be picked up next time.
    hits = []  # (article, jev_result) at or above the impact bar
    for article in candidates:
        jev_result = await asyncio.to_thread(jev.classify, article)
        if jev_result is None:
            continue  # call failed — retry next poll
        # Trusted sources post at a lower impact bar than everyone else.
        bar = trusted_rank if article.get("trusted") else min_rank
        if IMPACT_RANK.get(jev_result["impact"], 1) >= bar:
            hits.append((article, jev_result))
        else:
            db.mark_seen(article["url"])

    posted = 0
    duplicates = 0
    flags = []
    if hits:
        # ONE batched Haiku call flags articles covering a story we already
        # posted (in any channel, since articles route by topic) or another hit.
        recent = await asyncio.to_thread(db.recent_posted_stories, None)
        flags = await asyncio.to_thread(
            analysis.flag_duplicates, [a for a, _ in hits], recent
        )
        if flags is None:
            print(
                f"[scheduler] {market}: duplicate check failed — retrying "
                f"{len(hits)} article(s) next poll"
            )
            flags = []

    for (article, jev_result), is_duplicate in zip(hits, flags):
        if is_duplicate:
            duplicates += 1
            db.mark_seen(article["url"])
            _log_to_file(
                DUPLICATES_LOG,
                f"[{market}] \"{article['title']}\" "
                f"({article.get('source', '?')})",
                article.get("url", ""),
            )
            continue
        if posted >= config.MAX_ARTICLES_PER_POLL:
            continue  # stays unseen, so it gets its turn next poll

        tags = await asyncio.to_thread(analysis.analyze_article, article)

        # Route to the channel matching the article's actual topic, not the
        # feed it came from (so e.g. a crypto story from an Indonesian feed
        # lands in the crypto channel).
        target_market = jev_result["market"]
        target_channel = bot.get_channel(config.CHANNELS.get(target_market, 0)) or channel
        db.mark_seen(article["url"])
        try:
            await target_channel.send(
                embed=publisher.build_news_embed(article, tags, jev_result)
            )
            posted += 1
            if target_market != market:
                print(f"[scheduler] {market} -> {target_market}: {article['title'][:60]}")
            # Remember what we posted so other outlets' copies of the same
            # story get flagged as duplicates in future polls.
            db.add_posted_story(article["title"], target_market)
        except Exception as e:  # noqa: BLE001
            print(f"[scheduler] send failed for {market}: {e}")

    # Optional QA: check whether the keyword gate dropped anything important.
    if config.AUDIT_GATE and dropped:
        await _audit_dropped(market, dropped, min_rank)

    print(
        f"[scheduler] {market}: fetched {len(articles)}, "
        f"gate-dropped {len(dropped)}, rated {len(candidates)}, "
        f"passed {len(hits)}, duplicates {duplicates}, posted {posted}"
    )


async def _audit_dropped(market: str, dropped: list, min_rank: int):
    """Classify a sample of gate-dropped articles; warn on any important misses.

    Writes flagged misses to gate_audit.log so you can review and add the
    missing keyword(s) to PREFILTER_KEYWORDS.
    """
    sample = (
        dropped
        if len(dropped) <= config.AUDIT_MAX
        else random.sample(dropped, config.AUDIT_MAX)
    )
    for article in sample:
        jev_result = await asyncio.to_thread(jev.classify, article)
        if jev_result is None:
            continue  # audit is best-effort
        impact = jev_result["impact"]
        if IMPACT_RANK.get(impact, 1) >= min_rank:
            line = (
                f"[{market}] gate DROPPED a '{impact}' article -> "
                f"{article['title']}"
            )
            print(f"[audit] {line}")
            _log_to_file(AUDIT_LOG, line, article.get("url", ""))


async def poll_all(bot):
    for market in config.MARKETS:
        await poll_market(bot, market)


def setup_scheduler(bot):
    scheduler = AsyncIOScheduler()
    # Recurring poll.
    scheduler.add_job(
        poll_all,
        "interval",
        minutes=config.POLL_INTERVAL_MINUTES,
        args=[bot],
        id="poll_all",
        max_instances=1,
        coalesce=True,
    )
    # One initial poll shortly after startup so you see it working right away.
    scheduler.add_job(
        poll_all,
        "date",
        run_date=datetime.now() + timedelta(seconds=20),
        args=[bot],
        id="poll_all_initial",
    )
    scheduler.start()
    print(f"[scheduler] started — polling every {config.POLL_INTERVAL_MINUTES} min")
    return scheduler

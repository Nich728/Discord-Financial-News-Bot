"""Claude-powered news analysis: sentiment/ticker tagging + duplicate detection.

Impact and channel are decided by Jev (services/jev.py), not here. Uses Haiku by
default (cheap, fast). Asks for JSON and parses it defensively so a stray code
fence or preamble doesn't break the pipeline.
Synchronous — call via asyncio.to_thread from the async bot.
"""
import json
import re

from anthropic import Anthropic

import config

# max_retries handles transient 429/5xx (incl. 529 "overloaded") automatically
# with exponential backoff before an exception ever reaches us.
_client = Anthropic(api_key=config.ANTHROPIC_API_KEY, timeout=60.0, max_retries=5)

SYSTEM = (
    "You are a financial news analyst. Tag a news item with its likely market "
    "sentiment and the tickers it affects. You are informational only and never "
    "give financial advice."
)

_PROMPT = """Headline: {title}
Source: {source}
Snippet: {description}
Market: {market}

Respond with ONLY a JSON object (no prose, no code fences) with these keys:
- "sentiment": one of "bullish", "bearish", "neutral"
- "tickers": array of affected ticker symbols (may be empty)"""

# Blank sentiment = unknown; the embed then leaves the field out.
_DEFAULT = {
    "sentiment": "",
    "tickers": [],
}


def _parse(text: str) -> dict:
    text = text.strip()
    # Strip ```json ... ``` fences if present.
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    try:
        return {**_DEFAULT, **json.loads(text)}
    except Exception:  # noqa: BLE001
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            try:
                return {**_DEFAULT, **json.loads(match.group(0))}
            except Exception:  # noqa: BLE001
                pass
    return dict(_DEFAULT)


def analyze_article(article: dict) -> dict:
    """Sentiment + affected tickers for a single article.

    These are extras on the post, so a failed call returns blank tags rather
    than blocking the article.
    """
    prompt = _PROMPT.format(
        title=article.get("title", ""),
        source=article.get("source", ""),
        description=article.get("description", "") or "(no snippet)",
        market=article.get("market", ""),
    )
    try:
        resp = _client.messages.create(
            model=config.ANALYSIS_MODEL,
            max_tokens=200,
            system=SYSTEM,
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(b.text for b in resp.content if b.type == "text")
        return _parse(text)
    except Exception as e:  # noqa: BLE001
        print(f"[analysis] tagging failed: {e}")
        return dict(_DEFAULT)


# ---- Semantic de-duplication ----

_DEDUPE_SYSTEM = (
    "You identify duplicate news headlines — different articles covering the "
    "same underlying event or story. Different outlets, wording, or angles on "
    "the same event all count as duplicates."
)


def _parse_dupe_flags(text: str, n: int):
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    flags = [False] * n  # fail-closed: default keep (never wrongly drop)
    raw = text
    if not raw.startswith("["):
        match = re.search(r"\[.*\]", text, re.DOTALL)
        if match:
            raw = match.group(0)
    try:
        data = json.loads(raw)
    except Exception:  # noqa: BLE001
        return flags
    for obj in data if isinstance(data, list) else []:
        try:
            i = int(obj.get("index"))
        except Exception:  # noqa: BLE001
            continue
        if 0 <= i < n:
            flags[i] = bool(obj.get("duplicate", False))
    return flags


def flag_duplicates(articles: list, recent_titles: list = None):
    """Flag articles covering a story we already posted, or one earlier in the list.

    One batched call; returns a list of bools aligned with `articles`, or None if
    the call failed, so the caller can retry next poll rather than guess.
    """
    if not articles:
        return []
    if len(articles) == 1 and not recent_titles:
        return [False]  # nothing to compare against
    lines = []
    for i, a in enumerate(articles):
        desc = (a.get("description", "") or "")[:200]
        lines.append(f"{i}. [{a.get('market', '')}] {a.get('title', '')} — {desc}")

    recent_section = ""
    if recent_titles:
        recent_section = (
            "Stories we ALREADY POSTED recently:\n"
            + "\n".join(f"- {t}" for t in recent_titles)
            + "\n\n"
        )

    prompt = (
        recent_section
        + "New headlines:\n"
        + "\n".join(lines)
        + "\n\nSet \"duplicate\": true on any new headline that covers the same "
        "underlying event/story as (a) one of the already-posted stories, or "
        "(b) a LOWER-numbered new headline. Different angles on the same event "
        "still count as duplicates.\n\n"
        "Respond with ONLY a JSON array, one object per new headline, reusing the "
        'same indices: [{"index": 0, "duplicate": false}, ...]'
    )
    try:
        resp = _client.messages.create(
            model=config.ANALYSIS_MODEL,
            max_tokens=50 + 20 * len(articles),
            system=_DEDUPE_SYSTEM,
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(b.text for b in resp.content if b.type == "text")
        return _parse_dupe_flags(text, len(articles))
    except Exception as e:  # noqa: BLE001
        print(f"[analysis] duplicate check failed: {e}")
        return None


def dedupe_headlines(articles: list) -> list:
    """Remove semantic duplicates from a headline list, keeping the first
    (newest) of each cluster. On API failure, returns the input unchanged.
    """
    if len(articles) < 2:
        return articles
    lines = [f"{i}. {a.get('title', '')}" for i, a in enumerate(articles)]
    prompt = (
        "Here are news headlines, newest first:\n\n"
        + "\n".join(lines)
        + '\n\nFor each headline set "duplicate": true if it covers the SAME '
        "underlying story/event as any LOWER-numbered headline above it "
        "(different wording or angle still counts as the same story). "
        "Otherwise false.\n\n"
        "Respond with ONLY a JSON array: "
        '[{"index": 0, "duplicate": false}, ...]'
    )
    try:
        resp = _client.messages.create(
            model=config.ANALYSIS_MODEL,
            max_tokens=20 + 15 * len(articles),
            system=_DEDUPE_SYSTEM,
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(b.text for b in resp.content if b.type == "text")
        flags = _parse_dupe_flags(text, len(articles))
    except Exception as e:  # noqa: BLE001
        print(f"[analysis] dedupe failed: {e}")
        return articles  # fail-open: keep everything rather than lose stories
    return [a for a, is_dup in zip(articles, flags) if not is_dup]

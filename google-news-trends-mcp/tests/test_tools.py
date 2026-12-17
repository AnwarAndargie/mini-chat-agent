"""Unit tests for the article pipeline and trend helpers; no network access."""

import asyncio

import pytest

import tools


class FakeArticle:
    def __init__(self, url: str, text: str = "body") -> None:
        self.url = url
        self.text = text
        self.parsed = False
        self.nlp_done = False

    def parse(self) -> None:
        self.parsed = True

    def nlp(self) -> None:
        self.nlp_done = True


@pytest.mark.parametrize(
    ("volume", "expected"),
    [
        ("2000+", 2000),
        ("200K+", 200_000),
        ("1.5M+", 1_500_000),
        ("1,000+", 1000),
        (500, 500),
        ("", 0),
        (None, 0),
        ("lots", 0),
    ],
)
def test_volume_to_int(volume, expected):
    assert tools.volume_to_int(volume) == expected


async def test_articles_download_concurrently_and_keep_feed_order(monkeypatch):
    in_flight = 0
    peak = 0

    async def fake_download(url):
        nonlocal in_flight, peak
        in_flight += 1
        peak = max(peak, in_flight)
        # Later articles finish first, so order must come from the feed, not completion.
        await asyncio.sleep(0.01 * (5 - int(url[-1])))
        in_flight -= 1
        return FakeArticle(url)

    monkeypatch.setattr(tools, "download_article", fake_download)
    progress = []

    async def report(done, total):
        progress.append((done, total))

    feed = [{"url": f"https://example.com/{i}"} for i in range(5)]
    articles = await tools.process_gnews_articles(feed, nlp=True, report_progress=report, max_concurrency=3)

    assert [a.url for a in articles] == [item["url"] for item in feed]
    assert all(a.parsed and a.nlp_done for a in articles)
    assert peak == 3
    assert progress[-1] == (5, 5)
    assert [done for done, _ in progress] == [1, 2, 3, 4, 5]


async def test_failed_slow_and_empty_articles_are_skipped(monkeypatch):
    async def fake_download(url):
        if url.endswith("boom"):
            raise RuntimeError("site error")
        if url.endswith("slow"):
            await asyncio.sleep(1)
        if url.endswith("empty"):
            return FakeArticle(url, text="")
        return FakeArticle(url)

    monkeypatch.setattr(tools, "download_article", fake_download)
    feed = [{"url": f"https://example.com/{name}"} for name in ("ok", "boom", "slow", "empty")]

    articles = await tools.process_gnews_articles(feed, nlp=False, timeout=0.05)

    assert [a.url for a in articles] == ["https://example.com/ok"]
    assert articles[0].parsed and not articles[0].nlp_done


async def test_each_request_gets_its_own_news_window(monkeypatch):
    seen = []

    class FakeGNews:
        def __init__(self, language, period, max_results):
            self.period, self.max_results = period, max_results

        def get_news(self, keyword):
            seen.append((keyword, self.period, self.max_results))
            return []

    monkeypatch.setattr(tools, "GNews", FakeGNews)

    await asyncio.gather(
        tools.fetch_news_by_keyword("ai", period=1, max_results=3),
        tools.fetch_news_by_keyword("chips", period=30, max_results=8),
    )

    assert sorted(seen) == [("ai", "1d", 3), ("chips", "30d", 8)]


async def test_trending_terms_sorted_by_volume(monkeypatch):
    class Trend:
        def __init__(self, keyword, volume):
            self.keyword, self.volume = keyword, volume

    trends = [Trend("small", "500+"), Trend("big", "200K+"), Trend("mid", "2000+"), Trend("unknown", None)]
    monkeypatch.setattr(tools.tr, "trending_now_by_rss", lambda geo: trends)

    result = await tools.fetch_trending_terms(geo="US", full_data=False)

    assert [t["keyword"] for t in result] == ["big", "mid", "small", "unknown"]

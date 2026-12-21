"""Source registry: outlets PosiNews reads, with public RSS feeds.

Selection follows the v1 research rule (reliable, mainstream outlets across the
spectrum, as in the 2024 PosiNews paper) plus dedicated constructive and science
desks. PosiNews does not import third-party bias ratings: each outlet's lean is
*measured* from its own articles by the lean model (see posinews/pipeline.py),
so the numbers on the site are ours and reproducible.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Source:
    id: str
    name: str
    domain: str
    feeds: tuple[str, ...]
    kind: str = "general"  # general | constructive | science | wire
    country: str = "US"


SOURCES: tuple[Source, ...] = (
    # general news, broad spectrum
    Source("npr", "NPR", "npr.org", ("https://feeds.npr.org/1001/rss.xml",)),
    Source("nyt", "The New York Times", "nytimes.com", ("https://rss.nytimes.com/services/xml/rss/nyt/HomePage.xml",)),
    Source("wapo", "The Washington Post", "washingtonpost.com", ("https://feeds.washingtonpost.com/rss/national",)),
    # CNN dropped 2026-12-21: rss.cnn.com has served the same 2023 items for years
    Source("latimes", "Los Angeles Times", "latimes.com", ("https://www.latimes.com/world-nation/rss2.0.xml",)),
    Source("abc", "ABC News", "abcnews.go.com", ("https://abcnews.go.com/abcnews/topstories",)),
    Source("cbs", "CBS News", "cbsnews.com", ("https://www.cbsnews.com/latest/rss/main",)),
    Source("nbc", "NBC News", "nbcnews.com", ("https://feeds.nbcnews.com/nbcnews/public/news",)),
    Source("guardian", "The Guardian", "theguardian.com", ("https://www.theguardian.com/us-news/rss", "https://www.theguardian.com/world/rss"), country="UK"),
    Source("huffpost", "HuffPost", "huffpost.com", ("https://www.huffpost.com/section/us-news/feed",)),
    Source("vox", "Vox", "vox.com", ("https://www.vox.com/rss/index.xml",)),
    Source("politico", "Politico", "politico.com", ("https://rss.politico.com/politics-news.xml",)),
    Source("axios", "Axios", "axios.com", ("https://api.axios.com/feed/",)),
    Source("bbc", "BBC News", "bbc.co.uk", ("https://feeds.bbci.co.uk/news/rss.xml", "https://feeds.bbci.co.uk/news/world/rss.xml"), country="UK"),
    Source("atlantic", "The Atlantic", "theatlantic.com", ("https://www.theatlantic.com/feed/all/",)),
    Source("dispatch", "The Dispatch", "thedispatch.com", ("https://thedispatch.com/feed/",)),
    Source("thehill", "The Hill", "thehill.com", ("https://thehill.com/news/feed/",)),
    Source("cnbc", "CNBC", "cnbc.com", ("https://www.cnbc.com/id/100003114/device/rss/rss.html",)),
    Source("aljazeera", "Al Jazeera", "aljazeera.com", ("https://www.aljazeera.com/xml/rss/all.xml",), country="QA"),
    Source("newsweek", "Newsweek", "newsweek.com", ("https://www.newsweek.com/rss",)),
    Source("fox", "Fox News", "foxnews.com", ("https://moxie.foxnews.com/google-publisher/latest.xml",)),
    Source("nypost", "New York Post", "nypost.com", ("https://nypost.com/feed/",)),
    Source("washex", "Washington Examiner", "washingtonexaminer.com", ("https://www.washingtonexaminer.com/feed/",)),
    Source("dailycaller", "The Daily Caller", "dailycaller.com", ("https://dailycaller.com/feed/",)),
    Source("federalist", "The Federalist", "thefederalist.com", ("https://thefederalist.com/feed/",)),
    Source("nationalreview", "National Review", "nationalreview.com", ("https://www.nationalreview.com/feed/",)),
    Source("reason", "Reason", "reason.com", ("https://reason.com/feed/",)),
    Source("washtimes", "The Washington Times", "washingtontimes.com", ("https://www.washingtontimes.com/rss/headlines/news/",)),
    Source("breitbart", "Breitbart", "breitbart.com", ("https://feeds.feedburner.com/breitbart",)),
    # constructive / solutions desks
    Source("gnn", "Good News Network", "goodnewsnetwork.org", ("https://www.goodnewsnetwork.org/feed/",), kind="constructive"),
    Source("fixthenews", "Fix The News", "fixthenews.com", ("https://fixthenews.com/feed",), kind="constructive", country="AU"),
    Source("optimist", "The Optimist Daily", "optimistdaily.com", ("https://www.optimistdaily.com/feed/",), kind="constructive"),
    Source("upworthy", "Upworthy", "upworthy.com", ("https://www.upworthy.com/feeds/feed.rss",), kind="constructive"),
    Source("rtbc", "Reasons to be Cheerful", "reasonstobecheerful.world", ("https://reasonstobecheerful.world/feed/",), kind="constructive"),
    Source("yes", "YES! Magazine", "yesmagazine.org", ("https://www.yesmagazine.org/feed",), kind="constructive"),
    # science and technology
    Source("sciencedaily", "ScienceDaily", "sciencedaily.com", ("https://www.sciencedaily.com/rss/top/science.xml",), kind="science"),
    Source("physorg", "Phys.org", "phys.org", ("https://phys.org/rss-feed/",), kind="science"),
    Source("mitnews", "MIT News", "news.mit.edu", ("https://news.mit.edu/rss/feed",), kind="science"),
    Source("arstechnica", "Ars Technica", "arstechnica.com", ("https://feeds.arstechnica.com/arstechnica/index",), kind="science"),
    Source("nasa", "NASA", "nasa.gov", ("https://www.nasa.gov/feed/",), kind="science"),
)

BY_ID = {s.id: s for s in SOURCES}

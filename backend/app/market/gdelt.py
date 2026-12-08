"""News about Brazil from the GDELT Project's raw event files. Free, no key.

GDELT 2.0 publishes, every 15 minutes, a zipped tab-separated file with the
events it coded from the world's news in that slot (about 80 KB, 96 a day). Its
search API is throttled and covers only 3 months; the raw files have no limit and
go back to 2015, so the daily task reads the files of each missing day.

What is kept is one row a day (app/db/models.py GdeltDay), never the files:
- only events located in Brazil (ActionGeo_CountryCode "BR", FIPS);
- only root events (the main event of each article, not every clause);
- one per source URL: the same article is coded into several events, and the
  number of distinct articles is the volume we track;
- the day is GDELT's (UTC), the moment the article was seen.

These are political events (CAMEO codes: protests, statements, coercion...), not
economic news: a spike says Brazil was in the news far more than usual that day.
"""

import csv
import io
import zipfile
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

import httpx

BASE_URL = "https://data.gdeltproject.org/gdeltv2"
HOST = "data.gdeltproject.org"
SLOTS_PER_DAY = 96  # one file per 15 minutes
TOP_URLS = 5  # most covered articles kept per day, to show what happened

# Columns of the GDELT 2.0 event export (0-based).
_IS_ROOT = 25
_ROOT_CODE = 28
_ARTICLES = 33
_TONE = 34
_COUNTRY = 53
_URL = 60
_COLUMNS = 61
COUNTRY = "BR"


def slot_urls(day: date) -> list[str]:
    start = datetime(day.year, day.month, day.day)
    return [
        f"{BASE_URL}/{start + timedelta(minutes=15 * i):%Y%m%d%H%M%S}.export.CSV.zip"
        for i in range(SLOTS_PER_DAY)
    ]


@dataclass
class DayNews:
    """A day's coverage, built file by file."""

    day: date
    files: int = 0
    articles: dict[str, tuple[int, float, str]] = field(
        default_factory=dict
    )  # url -> (n, tone, root)

    def add(self, rows: Iterable[list[str]]) -> None:
        for row in rows:
            if len(row) < _COLUMNS or row[_COUNTRY] != COUNTRY or row[_IS_ROOT] != "1":
                continue
            url = row[_URL].strip()
            try:
                n, tone = int(row[_ARTICLES]), float(row[_TONE])
            except ValueError:
                continue
            if url and (url not in self.articles or n > self.articles[url][0]):
                self.articles[url] = (n, tone, row[_ROOT_CODE])

    def summary(self) -> dict:
        items = self.articles.values()
        tone = sum(t for _, t, _ in items) / len(items) if items else None
        top = sorted(self.articles.items(), key=lambda kv: -kv[1][0])[:TOP_URLS]
        return {
            "day": self.day,
            "articles": len(self.articles),
            "tone": round(tone, 3) if tone is not None else None,
            "top_urls": [url for url, _ in top],
            "files": self.files,
        }


def parse_export(content: bytes) -> Iterator[list[str]]:
    """The rows of one zipped export file."""
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        for name in archive.namelist():
            with archive.open(name) as raw:
                text = io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline="")
                yield from csv.reader(text, delimiter="\t", quoting=csv.QUOTE_NONE)


def fetch_day(http: httpx.Client, day: date) -> DayNews:
    """Every slot of a day. A slot GDELT never published (404, it happens) is skipped."""
    news = DayNews(day)
    for url in slot_urls(day):
        response = http.get(url)
        if response.status_code == 404:
            continue
        response.raise_for_status()
        news.add(parse_export(response.content))
        news.files += 1
    return news


def _only_gdelt(request: httpx.Request) -> None:
    if request.url.scheme != "https" or request.url.host != HOST:
        raise ValueError(f"not a GDELT URL: {request.url}")


def gdelt_client(timeout_seconds: float) -> httpx.Client:
    return httpx.Client(
        timeout=timeout_seconds, follow_redirects=True, event_hooks={"request": [_only_gdelt]}
    )

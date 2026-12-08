"""app/events and the macro-event sources (Copom, GDELT): pure functions."""

import io
import math
import zipfile
from datetime import date, timedelta

import numpy as np
import pytest

from app.events.detect import Kind, copom_events, news_spikes, shocks
from app.events.study import react
from app.market import gdelt
from app.market.copom import parse_meetings
from tests.test_impact_study import sessions


def closes_from(returns: list[float], days: list[date]) -> list[tuple[date, float]]:
    price, out = 100.0, [(days[0], 100.0)]
    for day, r in zip(days[1:], returns, strict=False):
        price *= math.exp(r)
        out.append((day, price))
    return out


def test_parse_meetings_drops_the_number_prefix():
    payload = {
        "conteudo": [
            {
                "nro_reuniao": 281,
                "dataReferencia": "2026-09-16",
                "titulo": "281ª reunião - Copom reduz a taxa Selic para  13,75% a.a.",
            },
            {"nro_reuniao": "x", "dataReferencia": "2026-08-05", "titulo": "broken"},
        ]
    }
    (m,) = parse_meetings(payload)
    assert (m.number, m.day) == (281, date(2026, 9, 16))
    assert m.title == "Copom reduz a taxa Selic para 13,75% a.a."


def test_copom_reacts_from_the_next_day():
    (e,) = copom_events([(281, date(2026, 9, 16), "Copom reduz a Selic")])
    assert e.id == "copom-281" and e.kind is Kind.COPOM
    assert e.effective_on == date(2026, 9, 17)  # the statement comes after the close


def test_shocks_find_the_big_move_and_merge_the_days_around_it():
    rng = np.random.default_rng(3)
    days = sessions(300)
    returns = list(rng.normal(0, 0.01, len(days) - 1))
    returns[200], returns[201] = -0.09, 0.05  # a crash, then a partial rebound
    (e,) = shocks(closes_from(returns, days), Kind.OIL, "Petróleo Brent")
    assert e.day == days[201] and e.effective_on == e.day  # day of the -9%
    assert e.size == pytest.approx(math.exp(-0.09) - 1)
    assert e.title == "Petróleo Brent −8,6% no dia"
    assert e.id == f"oil-{days[201]}"


def test_no_shock_without_a_long_enough_history():
    days = sessions(60)
    returns = [0.001] * 58 + [0.2]
    assert shocks(closes_from(returns, days), Kind.DOLLAR, "Dólar") == []


def test_news_spikes_need_a_baseline_and_keep_the_links():
    start = date(2026, 1, 1)
    rng = np.random.default_rng(1)
    days = [(start + timedelta(days=i), int(rng.normal(50, 5)), ()) for i in range(90)]
    days[70] = (days[70][0], 200, ("https://a.example/1",))
    days[20] = (days[20][0], 300, ())  # before 30 days of baseline: ignored
    (e,) = news_spikes(days)
    assert e.day == start + timedelta(days=70)
    assert e.kind is Kind.NEWS and e.urls == ("https://a.example/1",)
    assert e.title.startswith("Pico de notícias sobre o Brasil: 200 matérias")


def test_react_measures_the_jump_against_the_assets_own_mean():
    rng = np.random.default_rng(9)
    days = sessions(200)
    returns = list(rng.normal(0.001, 0.01, len(days) - 1))
    returns[180] = -0.08  # day 0 is the return dated days[181]
    r = react(closes_from(returns, days), days[181])
    assert r is not None and r.significant and r.z < -2
    assert r.car < -0.06 and r.sessions == 3 and r.flags == ()


def test_react_needs_history_and_flags_an_unfinished_window():
    days = sessions(200)
    closes = closes_from([0.001 * ((-1) ** i) for i in range(len(days) - 1)], days)
    assert react(closes, days[30]) is None  # too little before
    assert react(closes, days[-1] + timedelta(days=5)) is None  # no day 0 yet
    partial = react(closes, days[-1])
    assert partial is not None and "partial_window" in partial.flags and partial.sessions == 2


def export_zip(rows: list[list[str]]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("x.export.CSV", "\n".join("\t".join(r) for r in rows))
    return buffer.getvalue()


def row(country: str, url: str, articles: int, root: str = "1", tone: float = -2.0) -> list[str]:
    cells = [""] * 61
    cells[25], cells[28], cells[33], cells[34] = root, "14", str(articles), str(tone)
    cells[53], cells[60] = country, url
    return cells


def test_gdelt_day_keeps_root_events_in_brazil_once_per_article():
    news = gdelt.DayNews(date(2026, 12, 7))
    news.add(
        gdelt.parse_export(
            export_zip(
                [
                    row("BR", "https://a/1", 4),
                    row("BR", "https://a/1", 9),  # same article, another event: once
                    row("BR", "https://a/2", 2, tone=4.0),
                    row("BR", "https://a/3", 50, root="0"),  # not the article's main event
                    row("US", "https://b/1", 99),
                    ["short", "row"],
                ]
            )
        )
    )
    s = news.summary()
    assert s["articles"] == 2
    assert s["top_urls"] == ["https://a/1", "https://a/2"]
    assert s["tone"] == pytest.approx(1.0)


def test_slot_urls_cover_the_day_every_15_minutes():
    urls = gdelt.slot_urls(date(2026, 12, 7))
    assert len(urls) == 96
    assert urls[0].endswith("/20261207000000.export.CSV.zip")
    assert urls[-1].endswith("/20261207234500.export.CSV.zip")

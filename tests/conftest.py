import gzip
import json
import os
from datetime import date, datetime, time, timedelta

import pytest

from backend.market_data.yahoo import Bar, parse_chart

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "RELIANCE-60d5m.json.gz")


def load_fixture():
    with gzip.open(FIXTURE, "rt", encoding="utf-8") as f:
        return json.load(f)


_ALL = None


def fixture_day(d):
    global _ALL
    if _ALL is None:
        _ALL = parse_chart(load_fixture())
    return [b for b in _ALL if b.t.date() == d]


def bars_until(d, last_start):
    return [b for b in fixture_day(d) if b.t.time() <= last_start]


def shift_day(bars, d):
    return [b._replace(t=datetime.combine(d, b.t.time())) for b in bars]


def mk_day(day, closes, highs=None, lows=None, vol=1000, start=time(9, 15), opens=None):
    """Synthetic bars from 09:15 every 5 minutes. open = previous close unless given."""
    out, t = [], datetime.combine(day, start)
    prev = closes[0]
    for i, c in enumerate(closes):
        o = opens[i] if opens else prev
        h = highs[i] if highs else max(o, c)
        lo = lows[i] if lows else min(o, c)
        out.append(Bar(t, float(o), float(h), float(lo), float(c), vol))
        prev, t = c, t + timedelta(minutes=5)
    return out


@pytest.fixture
def reliance_1215():
    """RELIANCE 2026-10-19 fixture bars moved to 2026-12-15."""
    return shift_day(fixture_day(date(2026, 10, 19)), date(2026, 12, 15))

from datetime import date, datetime, time

import pytest

from conftest import fixture_day, load_fixture, mk_day
from backend.market_data.yahoo import completed, parse_chart, yahoo_url
from backend.risk_management.sizing import size
from backend.strategies.orb import (entry_price, first_signal, is_stale, opening_range, stop_fill,
                                   stop_price, target_price)


def _ts(h, m, s=0):
    return int((datetime(2026, 12, 15, h, m, s) - datetime(1970, 1, 1, 5, 30)).total_seconds())


def test_fixture_opening_bars():
    bars = [b for b in parse_chart(load_fixture()) if b.t.date() == date(2026, 10, 19)]
    assert bars[0].t == datetime(2026, 10, 19, 9, 15) and bars[0].h == pytest.approx(1223.40)
    assert [b for b in bars if b.t.time() == time(9, 45)][0].c == pytest.approx(1227.80)


def test_completed_drops_forming_and_offgrid():
    doc = {"chart": {"result": [{"timestamp": [_ts(9, 15), _ts(9, 20), _ts(9, 25), _ts(9, 27, 13), _ts(9, 30)],
                                 "indicators": {"quote": [{"open": [1, 2, 3, 4, None], "high": [1, 2, 3, 4, 5],
                                                           "low": [1, 2, 3, 4, 5], "close": [1, 2, 3, 4, 5],
                                                           "volume": [10, None, 30, 40, 50]}]}}]}}
    bars = parse_chart(doc)
    assert all(b.t.second == 0 and b.t.minute % 5 == 0 for b in bars)
    assert len(bars) == 3  # off-grid tick and the empty 09:30 bar are dropped
    done = completed(bars, datetime(2026, 12, 15, 9, 29))
    assert [b.t.time() for b in done] == [time(9, 15), time(9, 20)]


def test_symbol_encoding():
    assert yahoo_url("M&M", "1d").endswith("/M%26M.NS?range=1d&interval=5m")
    assert "/BAJAJ-AUTO.NS?" in yahoo_url("BAJAJ-AUTO", "1d")


def test_reliance_levels():
    day = fixture_day(date(2026, 10, 19))
    hi, lo = opening_range(day)
    assert (hi, lo) == (pytest.approx(1223.40), pytest.approx(1207.30))
    sig = first_signal(day, hi)
    assert sig.t.time() == time(9, 45) and sig.c == pytest.approx(1227.80)
    e, s = entry_price(sig.c), stop_price(hi, lo)
    assert (e, s, target_price(e, s)) == (1228.5, 1215.3, 1254.9)
    assert not is_stale(e, sig.c, s)
    assert is_stale(1234.10, sig.c, s) and is_stale(1215.3, sig.c, s)
    assert stop_fill(1210.0) == 1209.3


def test_size_cap_binds():
    assert size(1228.5, 1215.3, cash=100000) == 40
    assert size(1228.5, 1215.3, cash=100000, cap=1e9) == 69
    assert size(1228.5, 1215.3, cash=20000) == 16


def test_missing_range_bar():
    day = [b for b in mk_day(date(2026, 12, 15), [100] * 6) if b.t.time() != time(9, 20)]
    assert opening_range(day) is None

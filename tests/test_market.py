from datetime import date

from backend.instruments.calendar import is_trading_day
from backend.instruments.ticks import round_to_tick
from backend.paper_execution.charges import charges


def test_round_to_tick():
    assert round_to_tick(1227.80 * 1.0005, "up") == 1228.5
    assert round_to_tick((1223.40 + 1207.30) / 2, "down") == 1215.3
    assert round_to_tick(1215.3 * 0.9995, "down") == 1214.6


def test_charges_reliance_win():
    assert charges(40 * 1228.5, 40 * 1254.9)["total"] == 52.79


def test_charges_reliance_loss():
    assert charges(40 * 1228.5, 40 * 1214.6)["total"] == 51.75


def test_calendar():
    assert is_trading_day(date(2026, 12, 15)) == (True, "")
    assert is_trading_day(date(2026, 12, 25)) == (False, "Christmas")
    assert is_trading_day(date(2026, 12, 19))[0] is False
    ok, note = is_trading_day(date(2027, 1, 4))
    assert ok and "2027" in note
    assert is_trading_day(date(2027, 1, 4), {"2027-01-04": "X"}) == (False, "X")

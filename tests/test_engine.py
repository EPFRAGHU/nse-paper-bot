import copy
from datetime import date, datetime, time

import pytest

from conftest import mk_day
from backend.market_data.yahoo import Bar
from backend.paper_execution.engine import run
from backend.portfolio.state import new_state

D = date(2026, 12, 15)


def at(h, m, d=D):
    return datetime.combine(d, time(h, m))


def brk(vol=1000, extra=()):
    # range 100..101, stop 100.5, signal 09:35 close 102
    return mk_day(D, [100, 101, 100, 100.5, 102, *extra], vol=vol)


def summary(orders):
    return [(o["symbol"], o["side"], o["status"], o["reason"]) for o in orders]


# ---------------------------------------------------------------- entries

def test_reliance_entry_at_0952(reliance_1215):
    st = new_state()
    bars = [b for b in reliance_1215 if b.t.time() <= time(9, 45)]
    orders, trades = run(st, {"RELIANCE": bars}, at(9, 52))
    assert [(o["side"], o["qty"], o["price"], o["status"]) for o in orders] == [("BUY", 40, 1228.5, "FILLED")]
    assert trades == []
    assert st["cash"] == pytest.approx(100000 - 40 * 1228.5)
    assert st["positions"][0]["stop"] == 1215.3 and st["positions"][0]["target"] == 1254.9


def test_one_chance_per_symbol():
    st = new_state()
    o1, _ = run(st, {"X": brk(extra=[104])}, at(9, 47))
    assert [(o["status"], o["reason"]) for o in o1] == [("SKIPPED", "stale")]
    o2, _ = run(st, {"X": brk(extra=[104, 101, 102])}, at(9, 57))
    assert o2 == []


def test_caps_and_order():
    bars = {s: brk(vol=v) for s, v in (("A", 1000), ("B", 4000), ("C", 3000), ("D", 2000))}
    st = new_state()
    orders, _ = run(st, bars, at(9, 42))
    assert summary(orders)[:2] == [("B", "BUY", "FILLED", "breakout 09:35"), ("C", "BUY", "FILLED", "breakout 09:35")]
    assert summary(orders)[2:] == [("D", "BUY", "SKIPPED", "position cap"), ("A", "BUY", "SKIPPED", "position cap")]
    assert st["cash"] >= 0


def test_entry_cap_three_per_day():
    st = new_state()
    st.update(day=D.isoformat(), entries_today=3)
    orders, _ = run(st, {"A": brk()}, at(9, 42))
    assert summary(orders) == [("A", "BUY", "SKIPPED", "entry cap")]


def test_daily_loss_limit_blocks():
    st = new_state()
    st.update(day=D.isoformat(), realised_today=-2000.0)
    orders, _ = run(st, {"A": brk()}, at(9, 42))
    assert summary(orders) == [("A", "BUY", "SKIPPED", "daily loss limit")]


def test_stop_file_and_halt_block_entries():
    st = new_state()
    assert run(st, {"A": brk()}, at(9, 42), stop_file=True) == ([], [])
    assert st["done"] == []
    st["halted"] = True
    assert run(st, {"A": brk()}, at(9, 42)) == ([], [])
    assert st["status"] == "halted"


def test_no_entry_after_1440_signal():
    closes = [100, 101, 100] + [100.5] * 63 + [102]  # last bar is 14:45
    bars = mk_day(D, closes)
    assert bars[-1].t.time() == time(14, 45)
    st = new_state()
    assert run(st, {"A": bars}, at(14, 52)) == ([], [])
    assert st["done"] == ["A"]


def test_halt_on_drawdown():
    st = new_state()
    st["cash"] = 89999.0
    run(st, {}, at(10, 7))
    assert st["halted"] is True and st["status"] == "halted"


# ---------------------------------------------------------------- exits

@pytest.fixture
def entered(reliance_1215):
    st = new_state()
    base = [b for b in reliance_1215 if b.t.time() <= time(9, 45)]
    run(st, {"RELIANCE": base}, at(9, 52))
    return st, base


def bar(h, m, o, hi, lo, c, d=D):
    return Bar(datetime.combine(d, time(h, m)), o, hi, lo, c, 1000)


def test_target_hit(entered):
    st, base = entered
    orders, trades = run(st, {"RELIANCE": base + [bar(9, 50, 1228, 1255, 1227, 1250)]}, at(9, 57))
    assert [(o["side"], o["qty"], o["price"], o["type"]) for o in orders] == [("SELL", 40, 1254.9, "LIMIT")]
    assert trades[0]["gross"] == pytest.approx(1056.0)
    assert trades[0]["charges"] == 52.79 and trades[0]["net"] == pytest.approx(1003.21)
    assert st["positions"] == [] and st["realised_today"] == pytest.approx(1003.21)
    assert st["cash"] == pytest.approx(100000 + 1003.21)


def test_stop_hit(entered):
    st, base = entered
    _, trades = run(st, {"RELIANCE": base + [bar(9, 50, 1220, 1222, 1215.0, 1216)]}, at(9, 57))
    t = trades[0]
    assert (t["exit_price"], t["charges"], t["net"], t["exit_reason"]) == (1214.6, 51.75, -607.75, "stop")


def test_gap_below_stop(entered):
    st, base = entered
    _, trades = run(st, {"RELIANCE": base + [bar(9, 50, 1210.0, 1212, 1205, 1211)]}, at(9, 57))
    assert (trades[0]["exit_price"], trades[0]["exit_reason"]) == (1209.3, "stop (gap)")


def test_both_in_one_bar_is_stop(entered):
    st, base = entered
    _, trades = run(st, {"RELIANCE": base + [bar(9, 50, 1220, 1260, 1215, 1250)]}, at(9, 57))
    assert trades[0]["exit_reason"] == "stop"


def flat_day(d=D, px=1240.0):
    return mk_day(d, [px] * 62, start=time(9, 50))  # 09:50 .. 14:55


def test_flat_by_same_day(entered):
    st, base = entered
    later = flat_day()
    assert later[-1].t.time() == time(14, 55)
    orders, trades = run(st, {"RELIANCE": base + later + [bar(15, 0, 1240, 1300, 1100, 1250)]}, at(15, 7))
    assert [(o["type"], o["price"], o["reason"]) for o in orders] == [("SQUARE-OFF", 1240.0, "flat-by 15:00")]
    assert trades[0]["exit_time"] == "2026-12-15T15:00"


def test_flat_by_waits_for_1455_bar(entered):
    st, base = entered
    early = flat_day()[:-2]  # data only to 14:45
    assert run(st, {"RELIANCE": base + early}, at(15, 7)) == ([], [])
    assert len(st["positions"]) == 1


def test_late_run_square_off_next_day(entered):
    st, base = entered
    nxt = date(2026, 12, 16)
    orders, trades = run(st, {"RELIANCE": base + flat_day()[:30]}, at(9, 22, nxt))
    assert [(o["type"], o["reason"]) for o in orders] == [("SQUARE-OFF", "auto square-off (late run)")]
    assert trades[0]["exit_time"] == "2026-12-15T15:00" and trades[0]["date"] == "2026-12-15"
    assert st["realised_today"] == 0.0 and st["day"] == "2026-12-16"


def test_run_is_idempotent(entered):
    st, base = entered
    B = {"RELIANCE": base + flat_day()[:10]}
    run(st, B, at(10, 52))
    snap = copy.deepcopy(st)
    o, t = run(st, B, at(10, 52))
    assert o == [] and t == []
    snap["runs_today"] += 1
    assert st == snap


def test_replay_after_missed_runs(reliance_1215):
    later = flat_day()[:8] + [bar(10, 30, 1240, 1256, 1239, 1250)]
    st1 = new_state()
    base = [b for b in reliance_1215 if b.t.time() <= time(9, 45)]
    run(st1, {"RELIANCE": base}, at(9, 52))
    _, t1 = run(st1, {"RELIANCE": base + later}, at(11, 7))
    st2 = new_state()
    run(st2, {"RELIANCE": base}, at(9, 52))
    t2 = []
    for i in range(1, len(later) + 1):  # one run per new bar, as if no run was missed
        t2 += run(st2, {"RELIANCE": base + later[:i]}, at(11, 7))[1]
    assert t1 == t2 and t1[0]["exit_reason"] == "target" and st1["cash"] == st2["cash"]


# ---------------------------------------------------------------- review fixes

def test_zero_price_bar_is_dropped():
    from backend.market_data.yahoo import parse_chart
    ts = int((datetime(2026, 12, 15, 9, 15) - datetime(1970, 1, 1, 5, 30)).total_seconds())
    doc = {"chart": {"result": [{"timestamp": [ts, ts + 300, ts + 600],
                                 "indicators": {"quote": [{"open": [100, 0.0, 101], "high": [101, 0.0, 100],
                                                           "low": [99, 0.0, 102], "close": [100, 0.0, 101],
                                                           "volume": [1, 1, 1]}]}}]}}
    assert [b.t.time() for b in parse_chart(doc)] == [time(9, 15)]  # zero bar and high<low bar dropped


def test_entry_skipped_when_symbol_data_lags():
    st = new_state()
    orders, _ = run(st, {"A": brk()}, at(10, 22))  # last completed bar 09:35, ended 09:40
    assert summary(orders) == [("A", "BUY", "SKIPPED", "stale data")] and st["positions"] == []


def test_flat_by_without_1455_bar_after_1510(entered):
    st, base = entered
    early = flat_day()[:-2]  # data only to 14:45
    orders, trades = run(st, {"RELIANCE": base + early}, at(15, 22))
    assert [(o["type"], o["price"], o["reason"]) for o in orders] == [("SQUARE-OFF", 1240.0, "flat-by 15:00")]
    assert st["positions"] == []

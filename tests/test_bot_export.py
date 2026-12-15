import json
import shutil
from datetime import date, datetime, time

import pytest

import bot
from conftest import FIXTURE, mk_day
from backend.market_data import yahoo as data
from backend.reporting.export import build, runs_expected
from backend.reporting.records import read_csv

ROOT_UNIVERSE = "RELIANCE\nTCS\n"


@pytest.fixture
def root(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "universe.txt").write_text(ROOT_UNIVERSE)
    (tmp_path / "database").mkdir()
    return tmp_path


@pytest.fixture
def fake_fetch(monkeypatch, reliance_1215):
    def f(sym, rng="1d", timeout=20):
        if sym == "RELIANCE":
            return reliance_1215
        return mk_day(date(2026, 12, 15), [500.0] * 80)
    monkeypatch.setattr(data, "fetch_bars", f)


def test_holiday_run_changes_nothing(root):
    assert bot.main(["--once", "--now", "2026-12-25 10:07", "--root", str(root)]) == 0
    assert sorted(p.relative_to(root).as_posix() for p in root.rglob("*")) == ["config", "config/universe.txt", "database"]


def test_outside_hours_writes_nothing(root):
    assert bot.main(["--once", "--now", "2026-12-15 08:37", "--root", str(root)]) == 0
    assert sorted(p.relative_to(root).as_posix() for p in root.rglob("*")) == ["config", "config/universe.txt", "database"]


def test_full_run_writes_records(root, fake_fetch):
    assert bot.main(["--once", "--now", "2026-12-15 09:52", "--root", str(root)]) == 0
    o = read_csv(root / "database" / "orders.csv")
    assert (o[0]["symbol"], o[0]["qty"], o[0]["price"]) == ("RELIANCE", "40", "1228.5")
    st = json.loads((root / "database" / "state.json").read_text())
    assert st["status"] == "ok" and st["errors"] == []
    assert len(read_csv(root / "database" / "equity.csv")) == 1


def test_partial_fetch_failure(root, monkeypatch, reliance_1215):
    def f(sym, rng="1d", timeout=20):
        if sym == "TCS":
            raise data.DataError("TCS: HTTP 404")
        return reliance_1215
    monkeypatch.setattr(data, "fetch_bars", f)
    bot.main(["--once", "--now", "2026-12-15 09:52", "--root", str(root)])
    st = json.loads((root / "database" / "state.json").read_text())
    assert st["status"] == "ok" and st["errors"] == ["TCS: HTTP 404"] and len(st["positions"]) == 1


def test_total_fetch_failure(root, monkeypatch):
    def f(sym, rng="1d", timeout=20):
        raise data.DataError(f"{sym}: HTTP 429")
    monkeypatch.setattr(data, "fetch_bars", f)
    bot.main(["--once", "--now", "2026-12-15 09:52", "--root", str(root)])
    st = json.loads((root / "database" / "state.json").read_text())
    assert st["status"] == "data error" and st["cash"] == 100000.0 and st["positions"] == []
    assert not (root / "database" / "orders.csv").exists()


def test_summary_after_one_win(root, monkeypatch, reliance_1215):
    win = reliance_1215[:7] + [data.Bar(datetime(2026, 12, 15, 9, 50), 1228, 1255, 1227, 1250, 1)]
    monkeypatch.setattr(data, "fetch_bars", lambda s, rng="1d", timeout=20: reliance_1215[:7] if s == "RELIANCE" else [])
    bot.main(["--once", "--now", "2026-12-15 09:52", "--root", str(root)])
    monkeypatch.setattr(data, "fetch_bars", lambda s, rng="1d", timeout=20: win if s == "RELIANCE" else [])
    bot.main(["--once", "--now", "2026-12-15 10:07", "--root", str(root)])
    out = build(str(root), datetime(2026, 12, 15, 15, 7))
    s = out["summary"]
    assert s["net_since_start"] == pytest.approx(1003.21)
    assert s["charges_total"] == 52.79 and s["stats"]["win_rate"] == 1.0
    assert s["week_net"] == pytest.approx(1003.21) and s["week_target"] == 2000.0
    assert s["daily"] == [{"date": "2026-12-15", "net": 1003.21}]
    assert len(out["orders"]) == 2 and s["runs_today"] == 2


def test_runs_expected():
    assert runs_expected(datetime(2026, 12, 15, 10, 0)) == 4  # 09:07 09:22 09:37 09:52
    assert runs_expected(datetime(2026, 12, 15, 16, 0)) == 27  # 09:07 .. 15:37
    assert runs_expected(datetime(2026, 12, 25, 10, 0)) == 0


def test_week_target_default(root):
    s = build(str(root), datetime(2026, 12, 15, 10, 0))["summary"]
    assert s["week_target"] == 2000.0 and s["positions"] == [] and s["stats"]["trades"] == 0


def test_fetch_budget_used_up_is_data_error(root, monkeypatch, fake_fetch):
    monkeypatch.setattr(bot, "FETCH_BUDGET", -1)
    bot.main(["--once", "--now", "2026-12-15 09:52", "--root", str(root)])
    st = json.loads((root / "database" / "state.json").read_text())
    assert st["status"] == "data error" and len(st["errors"]) == 2 and "budget" in st["errors"][0]


def test_no_bars_today_is_data_error(root, monkeypatch):
    monkeypatch.setattr(data, "fetch_bars", lambda s, rng="1d", timeout=10: [])
    bot.main(["--once", "--now", "2026-12-15 09:52", "--root", str(root)])
    st = json.loads((root / "database" / "state.json").read_text())
    assert st["status"] == "data error" and st["errors"] == ["RELIANCE: no bars for today", "TCS: no bars for today"]

"""NSE paper-trading bot: one run per call (GitHub Actions cron). Paper only: no broker, no orders."""
import argparse
import json
import os
import sys
import time as _clock
from datetime import datetime, time, timedelta

import notify
from nsebot import data
from nsebot.calendar import is_trading_day, load_extra
from nsebot.engine import equity, new_state, run
from nsebot.records import EQUITY_FIELDS, ORDER_FIELDS, TRADE_FIELDS, append_csv

OPEN_RUN, CLOSE_RUN = time(9, 7), time(15, 40)
FETCH_BUDGET = 240  # seconds for all Yahoo fetches in one run


def now_ist():
    return (datetime.utcnow() + data.IST).replace(second=0, microsecond=0)


def load_state(path):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return new_state()


def save_state(path, st):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(st, f, sort_keys=True, indent=1)


def check_data():
    try:
        bars = data.fetch_bars("RELIANCE", "1d")
    except data.DataError as e:
        print(f"Yahoo FAILED: {e}")
        return 1
    last = bars[-1].t.strftime("%Y-%m-%d %H:%M") if bars else "none"
    print(f"Yahoo OK: {len(bars)} bars, last {last} IST")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--check-data", action="store_true")
    ap.add_argument("--now", help="YYYY-MM-DD HH:MM IST (tests)")
    ap.add_argument("--root", default=".")
    a = ap.parse_args(argv)
    if a.check_data:
        return check_data()
    if not a.once:
        ap.error("use --once or --check-data")
    now = datetime.strptime(a.now, "%Y-%m-%d %H:%M") if a.now else now_ist()
    p = lambda name: os.path.join(a.root, name)  # noqa: E731

    ok, note = is_trading_day(now.date(), load_extra(p("holidays.json")))
    if not ok:
        print(f"{now:%Y-%m-%d}: market closed ({note})")
        return 0
    if not OPEN_RUN <= now.time() <= CLOSE_RUN:
        print(f"{now:%H:%M} IST: outside 09:07-15:40, nothing to do")
        return 0

    st = load_state(p("state.json"))
    with open(p("universe.txt"), encoding="utf-8") as f:
        symbols = [s.strip() for s in f if s.strip() and not s.startswith("#")]
    old = {x["symbol"] for x in st["positions"] if x["day"] < now.date().isoformat()}
    bars, errors = {}, ([note] if note else [])
    held = {x["symbol"] for x in st["positions"]}
    deadline = _clock.monotonic() + FETCH_BUDGET  # the job is killed at 10 min: leave time to export and push
    for sym in sorted(held) + sorted(set(symbols) - held):  # held positions first
        if _clock.monotonic() > deadline:
            errors.append(f"{sym}: skipped, fetch time budget used up")
            continue
        try:
            bs = data.completed(data.fetch_bars(sym, "5d" if sym in old else "1d"), now)
        except data.DataError as e:
            errors.append(str(e))
            continue
        bars[sym] = bs
        if now.time() >= time(9, 30) and not any(b.t.date() == now.date() for b in bs):
            errors.append(f"{sym}: no bars for today")
    if not bars:
        st.update(status="data error", errors=errors, last_run=now.isoformat(timespec="minutes"))
        save_state(p("state.json"), st)
        print(f"data error: all {len(errors)} fetches failed; state unchanged")
        return 0

    was_halted = st["halted"]
    orders, trades = run(st, bars, now, stop_file=os.path.exists(p("STOP")))
    st["errors"] = errors
    if now.time() >= time(9, 30) and not any(b.t.date() == now.date() for bs in bars.values() for b in bs):
        st["status"] = "data error"  # Yahoo answered but with nothing for today: say so, never "ok"
    append_csv(p("orders.csv"), orders, ORDER_FIELDS)
    append_csv(p("trades.csv"), trades, TRADE_FIELDS)
    eq = equity(st)
    append_csv(p("equity.csv"), [{"time": now.isoformat(timespec="minutes"), "cash": st["cash"],
                                  "positions_value": round(eq - st["cash"], 2), "equity": eq}], EQUITY_FIELDS)
    save_state(p("state.json"), st)
    for o in orders:
        if o["status"] == "FILLED":
            notify.send(f"[paper] {o['side']} {o['qty']} {o['symbol']} @ {o['price']} ({o['type']}, {o['reason']})")
    if st["halted"] and not was_halted:
        notify.send(f"[paper] HALTED: equity {eq} below 90% of peak {st['peak']}")
    print(f"{now:%Y-%m-%d %H:%M} IST: {len(bars)} symbols, {len(errors)} errors, "
          f"{len(orders)} orders, {len(trades)} trades, equity {eq}, status {st['status']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

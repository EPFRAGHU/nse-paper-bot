"""Paper-trading engine: pure function of (state, completed bars, now IST). No I/O."""
from datetime import date, datetime, time, timedelta

from .market import charges
from .strategy import (entry_price, first_signal, is_stale, opening_range, size, stop_fill, stop_price,
                       target_price)

MAX_ENTRIES, MAX_POSITIONS, DAILY_LOSS, HALT_DD = 3, 2, 2000.0, 0.90
LAST_SIGNAL_BAR, FLAT_BAR, FLAT_BY = time(14, 40), time(14, 55), time(15, 0)


def new_state(capital=100000.0):
    return {"capital": capital, "cash": capital, "peak": capital, "halted": False, "day": None,
            "entries_today": 0, "realised_today": 0.0, "done": [], "positions": [], "runs_today": 0,
            "last_run": None, "status": "new", "errors": [], "last_prices": {}}


def equity(state):
    lp = state["last_prices"]
    return round(state["cash"] + sum(p["qty"] * lp.get(p["symbol"], p["entry"]) for p in state["positions"]), 2)


def _order(t, sym, side, qty, price, typ, status, reason=""):
    return {"time": t, "symbol": sym, "side": side, "qty": qty, "price": price,
            "value": round(qty * price, 2), "type": typ, "status": status, "reason": reason}


def _exits(state, bars, now, today):
    orders, trades = [], []
    for pos in list(state["positions"]):
        sym, stop, target = pos["symbol"], pos["stop"], pos["target"]
        pday = date.fromisoformat(pos["day"])
        day_bars = [b for b in bars.get(sym, []) if b.t.date() == pday and b.t.time() <= FLAT_BAR]
        last = datetime.fromisoformat(pos["last_bar"])
        hit = None
        for b in day_bars:
            if b.t <= last:
                continue
            if b.o < stop:
                hit = (stop_fill(b.o), "SL-M", "stop (gap)", b.t.isoformat(timespec="minutes"))
            elif b.l <= stop:  # also when the same bar reaches the target: assume the stop
                hit = (stop_fill(stop), "SL-M", "stop", b.t.isoformat(timespec="minutes"))
            elif b.h >= target:
                hit = (target, "LIMIT", "target", b.t.isoformat(timespec="minutes"))
            pos["last_bar"] = b.t.isoformat()
            if hit:
                break
        if not hit and (now.date() > pday or now.time() >= FLAT_BY):
            if not day_bars:
                continue  # no price for that day yet: try again next run
            later = any(b.t.date() == pday and b.t.time() >= FLAT_BY for b in bars.get(sym, []))
            if now.date() == pday and day_bars[-1].t.time() < FLAT_BAR and not later and now.time() < time(15, 10):
                continue  # the 14:55 bar is not in yet: next run squares off at its close
            reason = "flat-by 15:00" if now.date() == pday else "auto square-off (late run)"
            hit = (day_bars[-1].c, "SQUARE-OFF", reason, f"{pos['day']}T15:00")
        if not hit:
            continue
        px, typ, reason, xt = hit
        q, e = pos["qty"], pos["entry"]
        ch = charges(q * e, q * px)["total"]
        gross = round(q * (px - e), 2)
        net = round(gross - ch, 2)
        state["cash"] = round(state["cash"] + q * px - ch, 2)
        if pos["day"] == today:
            state["realised_today"] = round(state["realised_today"] + net, 2)
        state["positions"].remove(pos)
        orders.append(_order(xt, sym, "SELL", q, px, typ, "FILLED", reason))
        trades.append({"date": pos["day"], "symbol": sym, "qty": q, "entry_time": pos["entry_time"],
                       "entry_price": e, "exit_time": xt, "exit_price": px, "exit_reason": reason,
                       "gross": gross, "charges": ch, "net": net, "r": round(net / (q * (e - stop)), 2)})
    return orders, trades


def _entries(state, bars, now, today):
    orders, cands = [], []
    held = {p["symbol"] for p in state["positions"]}
    for sym in sorted(bars):
        if sym in state["done"] or sym in held:
            continue
        day_bars = [b for b in bars[sym] if b.t.date() == now.date()]
        rng = opening_range(day_bars)
        sig = first_signal(day_bars, rng[0]) if rng else None
        if not sig:
            continue
        state["done"].append(sym)  # one chance per stock per day
        if sig.t.time() <= LAST_SIGNAL_BAR:
            cands.append((sum(b.c * b.v for b in day_bars), sym, sig, rng, day_bars[-1]))
    cands.sort(key=lambda x: (-x[0], x[1]))
    t = now.isoformat(timespec="minutes")
    for _, sym, sig, (hi, lo), last in cands:
        fill, stop = entry_price(last.c), stop_price(hi, lo)
        at_risk = state["realised_today"] + sum((p["stop"] - p["entry"]) * p["qty"] for p in state["positions"])
        q, reason = 0, None
        if now - (last.t + timedelta(minutes=5)) > timedelta(minutes=10):
            reason = "stale data"  # Yahoo lags for this stock: its last close is not a price we could get now
        elif state["entries_today"] >= MAX_ENTRIES:
            reason = "entry cap"
        elif len(state["positions"]) >= MAX_POSITIONS:
            reason = "position cap"
        elif at_risk <= -DAILY_LOSS:
            reason = "daily loss limit"
        elif is_stale(fill, sig.c, stop):
            reason = "stale"
        else:
            q = size(fill, stop, state["cash"])
            if q == 0:
                reason = "size 0"
        if reason:
            orders.append(_order(t, sym, "BUY", q, fill, "MARKET", "SKIPPED", reason))
            continue
        state["cash"] = round(state["cash"] - q * fill, 2)
        state["entries_today"] += 1
        state["positions"].append({"symbol": sym, "qty": q, "entry": fill, "stop": stop,
                                   "target": target_price(fill, stop), "entry_time": t, "day": today,
                                   "last_bar": last.t.isoformat(), "signal_close": sig.c})
        orders.append(_order(t, sym, "BUY", q, fill, "MARKET", "FILLED", f"breakout {sig.t:%H:%M}"))
    return orders


def run(state, bars, now, stop_file=False):
    """Apply one run's completed bars to state. Returns (orders, trades) made by this run."""
    today = now.date().isoformat()
    if state["day"] != today:
        state.update(day=today, entries_today=0, realised_today=0.0, done=[], runs_today=0, errors=[])
    orders, trades = _exits(state, bars, now, today)
    if now.time() < FLAT_BY and not state["halted"] and not stop_file:
        orders += _entries(state, bars, now, today)
    for sym, bs in bars.items():
        if bs:
            state["last_prices"][sym] = bs[-1].c
    eq = equity(state)
    state["peak"] = max(state["peak"], eq)
    if eq < HALT_DD * state["peak"]:
        state["halted"] = True
    state["runs_today"] += 1
    state["last_run"] = now.isoformat(timespec="minutes")
    state["status"] = "halted" if state["halted"] else "ok"
    return orders, trades

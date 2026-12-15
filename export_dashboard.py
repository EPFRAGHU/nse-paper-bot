"""Write docs/data/*.json for the dashboard and copy dashboard.html to docs/index.html.
Output depends only on the records, so a run that changed nothing commits nothing."""
import json
import os
import shutil
import sys
from collections import OrderedDict
from datetime import date, datetime, time, timedelta

from nsebot.calendar import is_trading_day, load_extra
from nsebot.engine import equity, new_state
from nsebot.records import read_csv

NUM = {"qty", "price", "value", "entry_price", "exit_price", "gross", "charges", "net", "r",
       "cash", "positions_value", "equity"}


def _rows(path):
    return [{k: (float(v) if k in NUM and v not in ("", None) else v) for k, v in r.items()}
            for r in read_csv(path)]


def runs_expected(now, extra=None):
    if not is_trading_day(now.date(), extra)[0]:
        return 0
    end = min(now.time(), time(15, 37))
    t, n = datetime.combine(now.date(), time(9, 7)), 0
    while t.time() <= end:
        n += 1
        t += timedelta(minutes=15)
    return n


def _week(d):
    y, w, _ = date.fromisoformat(d[:10]).isocalendar()
    return f"{y}-W{w:02d}"


def build(root, now):
    p = lambda n: os.path.join(root, n)  # noqa: E731
    st = new_state()
    if os.path.exists(p("state.json")):
        with open(p("state.json"), encoding="utf-8") as f:
            st = json.load(f)
    orders, trades, eqrows = _rows(p("orders.csv")), _rows(p("trades.csv")), _rows(p("equity.csv"))
    lp = st["last_prices"]
    positions = []
    for x in st["positions"]:
        ltp = lp.get(x["symbol"], x["entry"])
        positions.append({**x, "ltp": ltp, "unrealised": round(x["qty"] * (ltp - x["entry"]), 2),
                          "risk": round(x["qty"] * (x["entry"] - x["stop"]), 2)})
    eq = equity(st)

    daily, weekly = OrderedDict(), OrderedDict()
    for t in trades:
        daily[t["date"]] = round(daily.get(t["date"], 0.0) + t["net"], 2)
    week_start_eq, prev = OrderedDict(), st["capital"]  # equity at the close of the week before
    for r in eqrows:
        week_start_eq.setdefault(_week(r["time"]), prev)
        prev = r["equity"]
    for d, net in daily.items():
        wk = _week(d)
        weekly.setdefault(wk, {"week": wk, "net": 0.0, "target": round(0.02 * week_start_eq.get(wk, st["capital"]), 2)})
        weekly[wk]["net"] = round(weekly[wk]["net"] + net, 2)
    this_wk = _week(now.isoformat())
    week_target = round(0.02 * week_start_eq.get(this_wk, st["capital"]), 2)

    peak, mdd = st["capital"], 0.0
    for r in eqrows:
        peak = max(peak, r["equity"])
        mdd = max(mdd, (peak - r["equity"]) / peak * 100)

    wins = [t["net"] for t in trades if t["net"] > 0]
    losses = [t["net"] for t in trades if t["net"] <= 0]
    n = len(trades)
    stats = {"trades": n, "win_rate": round(len(wins) / n, 4) if n else None,
             "avg_r": round(sum(t["r"] for t in trades) / n, 2) if n else None,
             "profit_factor": round(sum(wins) / -sum(losses), 2) if losses and sum(losses) < 0 else None,
             "best_day": max(daily.values()) if daily else None, "worst_day": min(daily.values()) if daily else None}

    last_run = st.get("last_run")
    summary = {
        "as_of": last_run, "status": st["status"], "last_run": last_run, "halted": st["halted"],
        "stop_file": os.path.exists(p("STOP")), "errors": st.get("errors", []),
        "capital": st["capital"], "cash": st["cash"], "equity": eq, "peak": st["peak"],
        "max_drawdown_pct": round(mdd, 2), "realised_today": st["realised_today"],
        "unrealised": round(sum(x["unrealised"] for x in positions), 2),
        "net_since_start": round(sum(t["net"] for t in trades), 2),
        "charges_total": round(sum(t["charges"] for t in trades), 2),
        "week_net": weekly.get(this_wk, {}).get("net", 0.0), "week_target": week_target,
        "positions": positions, "runs_today": st["runs_today"] if st.get("day") == now.date().isoformat() else 0,
        "runs_expected": runs_expected(now, load_extra(p("holidays.json"))),
        "stats": stats, "daily": [{"date": d, "net": v} for d, v in daily.items()],
        "weekly": list(weekly.values()), "day": st.get("day"),
    }
    return {"summary": summary, "orders": orders, "trades": trades, "equity": eqrows}


def main(root="."):
    st_path = os.path.join(root, "state.json")
    last = None
    if os.path.exists(st_path):
        with open(st_path, encoding="utf-8") as f:
            last = json.load(f).get("last_run")
    # data time = the last run, so the export is deterministic between runs
    now = datetime.fromisoformat(last) if last else datetime.utcnow() + timedelta(hours=5, minutes=30)
    out = build(root, now)
    d = os.path.join(root, "docs", "data")
    os.makedirs(d, exist_ok=True)
    for name, obj in out.items():
        with open(os.path.join(d, f"{name}.json"), "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=1)
    shutil.copyfile(os.path.join(root, "dashboard.html"), os.path.join(root, "docs", "index.html"))
    print(f"exported {len(out['orders'])} orders, {len(out['trades'])} trades, {len(out['equity'])} equity rows")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")

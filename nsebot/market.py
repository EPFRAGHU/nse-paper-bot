# Tick size, tick rounding and Zerodha MIS charges.
# Copied from india-budget/size.py of niftytrader36/india-day-trader-skill (commit 7417a8f, MIT;
# see LICENSE.india-day-trader-skill). Trimmed to MIS on NSE.
import math


def tick_size(price):
    """NSE tick size by price band (from Apr 15 2025; NSE reviews it monthly)."""
    if price < 250:
        return 0.01
    if price < 1000:
        return 0.05
    if price < 5000:
        return 0.10
    if price < 10000:
        return 0.50
    if price < 20000:
        return 1.00
    return 5.00


def round_to_tick(price, mode="nearest", tick=None):
    """Round to the stock's tick: 'down', 'up' or 'nearest'. Works in paise so 1215.35 stays exact."""
    t = int(round((tick or tick_size(price)) * 100))
    p = round(price * 100, 4)
    n = p / t
    k = math.floor(n + 1e-9) if mode == "down" else math.ceil(n - 1e-9) if mode == "up" else math.floor(n + 0.5)
    return round(k * t / 100.0, 2)


def charges(buy_value, sell_value):
    """Intraday (MIS) NSE round-trip charges in rupees, Zerodha's list as of 2026-10."""
    turnover = buy_value + sell_value
    brokerage = sum(min(20.0, 0.0003 * v) for v in (buy_value, sell_value) if v > 0)
    stt = 0.00025 * sell_value
    exch = 0.0000297 * turnover
    sebi = 0.000001 * turnover
    stamp = 0.00003 * buy_value
    gst = 0.18 * (brokerage + exch + sebi)
    parts = {"brokerage": brokerage, "stt": stt, "exchange": exch, "sebi": sebi, "stamp": stamp, "gst": gst}
    out = {k: round(v, 2) for k, v in parts.items()}
    out["total"] = round(sum(parts.values()), 2)
    return out

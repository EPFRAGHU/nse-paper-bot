# Zerodha MIS charges. Copied from india-budget/size.py of niftytrader36/india-day-trader-skill
# (commit 7417a8f, MIT; see LICENSE.india-day-trader-skill). Trimmed to MIS on NSE.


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

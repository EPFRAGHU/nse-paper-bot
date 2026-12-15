"""Opening-range breakout: levels and sizing."""
import math
from datetime import time

from .market import charges, round_to_tick

RANGE_BARS = (time(9, 15), time(9, 20), time(9, 25))


def opening_range(bars):
    rng = [b for b in bars if b.t.time() in RANGE_BARS]
    if len({b.t.time() for b in rng}) < 3:
        return None
    return max(b.h for b in rng), min(b.l for b in rng)


def first_signal(bars, or_high):
    for b in bars:
        if b.t.time() >= time(9, 30) and b.c > or_high:
            return b
    return None


def entry_price(ref_close):
    return round_to_tick(ref_close * 1.0005, "up")


def stop_price(or_high, or_low):
    return round_to_tick((or_high + or_low) / 2, "down")


def target_price(entry, stop):
    return round_to_tick(entry + 2 * (entry - stop), "nearest")


def stop_fill(price):
    return round_to_tick(price * 0.9995, "down")


def is_stale(fill, signal_close, stop):
    return fill > signal_close + 0.5 * (signal_close - stop) or fill <= stop


def size(entry, stop, cash, risk=1000.0, cap=50000.0):
    per = entry - stop
    if per <= 0:
        return 0
    q = int(risk // per)
    while q > 0 and q * per + charges(q * entry, q * stop)["total"] > risk:
        q -= 1
    return max(0, min(q, math.floor(cap / entry), math.floor(cash / entry)))

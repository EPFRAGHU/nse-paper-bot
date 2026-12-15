"""Position size: risk per trade including charges, capped by position value and free cash."""
import math

from ..paper_execution.charges import charges


def size(entry, stop, cash, risk=1000.0, cap=50000.0):
    per = entry - stop
    if per <= 0:
        return 0
    q = int(risk // per)
    while q > 0 and q * per + charges(q * entry, q * stop)["total"] > risk:
        q -= 1
    return max(0, min(q, math.floor(cap / entry), math.floor(cash / entry)))

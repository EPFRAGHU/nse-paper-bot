"""Risk limits from the design (docs/superpowers/specs)."""
from datetime import time

MAX_ENTRIES, MAX_POSITIONS, DAILY_LOSS, HALT_DD = 3, 2, 2000.0, 0.90
LAST_SIGNAL_BAR, FLAT_BAR, FLAT_BY = time(14, 40), time(14, 55), time(15, 0)

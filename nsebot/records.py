"""CSV records committed by the workflow."""
import csv
import os

ORDER_FIELDS = ["time", "symbol", "side", "qty", "price", "value", "type", "status", "reason"]
TRADE_FIELDS = ["date", "symbol", "qty", "entry_time", "entry_price", "exit_time", "exit_price",
                "exit_reason", "gross", "charges", "net", "r"]
EQUITY_FIELDS = ["time", "cash", "positions_value", "equity"]


def append_csv(path, rows, fields):
    if not rows:
        return
    new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        if new:
            w.writeheader()
        w.writerows(rows)


def read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))

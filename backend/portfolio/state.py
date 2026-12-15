"""Account state: cash, positions, counters. Persisted as database/state.json."""
import json
import os


def new_state(capital=100000.0):
    return {"capital": capital, "cash": capital, "peak": capital, "halted": False, "day": None,
            "entries_today": 0, "realised_today": 0.0, "done": [], "positions": [], "runs_today": 0,
            "last_run": None, "status": "new", "errors": [], "last_prices": {}}


def equity(state):
    lp = state["last_prices"]
    return round(state["cash"] + sum(p["qty"] * lp.get(p["symbol"], p["entry"]) for p in state["positions"]), 2)


def load_state(path):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return new_state()


def save_state(path, st):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(st, f, sort_keys=True, indent=1)

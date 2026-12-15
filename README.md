# nse-paper-bot

Paper-trades a NIFTY 50 opening-range breakout with a virtual ₹1,00,000, every 15 minutes on GitHub Actions. Paper only: no broker, no real orders.

Dashboard: https://nse-paper-bot-nine.vercel.app — data in `docs/data/`, records in `database/` (`orders.csv`, `trades.csv`, `equity.csv`, `state.json`).

Stop new entries: commit an empty file named `STOP` at the repo root. Un-halt after a 10% drawdown: set `"halted": false` in `database/state.json`.

Design: `docs/superpowers/specs/`. Copied helpers keep their MIT notice in `LICENSE.india-day-trader-skill`. Not investment advice.

## Layout

- `bot.py` — one run (GitHub Actions calls it every 15 minutes).
- `backend/market_data/` — Yahoo 5-minute bars.
- `backend/instruments/` — NSE calendar and tick sizes.
- `backend/strategies/` — opening-range breakout levels and signal.
- `backend/risk_management/` — position sizing and risk limits.
- `backend/paper_execution/` — the fill engine and Zerodha charges.
- `backend/portfolio/` — account state.
- `backend/reporting/` — CSV records, dashboard export, Telegram alerts.
- `backend/scheduler.py` — next-run timing (backup for GitHub's cron).
- `frontend/dashboard/` — the dashboard page (copied to `docs/index.html`, served by Vercel).
- `config/` — `universe.txt` (NIFTY 50), optional `holidays.json` for years after 2026.
- `database/` — state and records the bot commits each run.
- `tests/` — pytest suite.

Planned, empty for now: `backend/kite_mcp`, `backend/indicators`, `backend/signal_engine`, `backend/backtesting`, `frontend/scanners`, `frontend/options`, `frontend/futures`, `frontend/positions`, `frontend/analytics`, `logs/`.

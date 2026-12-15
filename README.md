# nse-paper-bot

Paper-trades a NIFTY 50 opening-range breakout with a virtual ₹1,00,000, every 15 minutes on GitHub Actions. Paper only: no broker, no real orders.

Dashboard: https://nse-paper-bot-nine.vercel.app — data in `docs/data/`, records in `orders.csv`, `trades.csv`, `equity.csv`, `state.json`.

Stop new entries: commit an empty file named `STOP` at the repo root. Un-halt after a 10% drawdown: set `"halted": false` in `state.json`.

Design: `docs/superpowers/specs/`. Copied helpers keep their MIT notice in `LICENSE.india-day-trader-skill`. Not investment advice.

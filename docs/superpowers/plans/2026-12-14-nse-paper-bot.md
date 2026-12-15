# NSE Paper-Trading Bot Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A GitHub Actions bot that paper-trades a NIFTY 50 opening-range breakout with ₹1,00,000 and a Vercel dashboard that shows every order, trade and P&L.

**Architecture:** Pure-Python package `nsebot/` (stdlib only). `bot.py --once` runs every 15 minutes in Actions: calendar check, Yahoo 5-minute bars, a pure `engine.run()` that applies the fill rules to `state.json`, CSV records, then `export_dashboard.py` writes `docs/data/*.json` and the workflow commits. `docs/index.html` (served by Vercel) reads those JSON files from raw.githubusercontent.com.

**Tech Stack:** Python 3.11 stdlib, pytest (dev only), GitHub Actions, Vercel static hosting, vanilla HTML/JS/SVG.

**Spec:** `docs/superpowers/specs/2026-12-14-nse-paper-bot-design.md` (approved 2026-12-14). Read it with this plan.

## Global Constraints

- Paper only. No broker API, no Kite, no keys in the repo. Telegram secrets optional.
- Python 3.11 stdlib only at runtime; `pytest` is the only dev dependency.
- Repo `EPFRAGHU/nse-paper-bot`, public; local clone `D:\My_Projects\nse-paper-bot`; branch `main`.
- All clock logic in IST (UTC+05:30, no DST). Runner clock is UTC.
- Capital ₹1,00,000. Risk ₹1,000/trade incl. charges. Max position ₹50,000 and ≤ free cash. Whole shares.
- ≤ 3 entries/day, ≤ 2 open positions, one chance per symbol per day, signal bar close ≤ 14:45 (bar start ≤ 14:40).
- Daily loss limit ₹2,000 (realised today + open positions valued at their stop). Halt at equity < 90% of peak. `STOP` file blocks entries.
- Entry slippage +0.05% (round up to tick). Stop/gap fills −0.05% (round down to tick). Target fills exact.
- Flat-by: 14:55 bar close. Charges: the pack's `charges()` (Zerodha, MIS) on every round trip.
- Copied india-* pack code keeps its MIT notice (`LICENSE.india-day-trader-skill`, from niftytrader36/india-day-trader-skill commit 7417a8f).
- Dashboard footer text exactly: `Paper trading. Not investment advice.`
- Commits: no attribution lines.

## Review Focus

1. Yahoo's last bar is still forming (or a live tick off the 5-minute grid) → it must never be used as a completed bar. Test: `test_completed_drops_forming_and_offgrid` (Task 2).
2. The same run happens twice on the same bars (GitHub retries, manual dispatch) → no duplicate orders, trades or cash changes. Test: `test_run_is_idempotent` (Task 5).
3. A position is open at 15:00 and no run happens after 15:00 that day → next run (next trading day) closes it at that day's 14:55 close, reason `auto square-off (late run)`. Test: `test_late_run_square_off_next_day` (Task 5).
4. Weekend or NSE holiday (2026-12-25) → bot exits without touching state or records. Test: `test_holiday_run_changes_nothing` (Task 6).
5. One symbol fails to fetch while others work → that symbol is skipped and listed in `state["errors"]`; all symbols fail → status `data error`, positions/cash unchanged, dashboard still exported. Tests: `test_partial_fetch_failure`, `test_total_fetch_failure` (Task 6).

---

### Task 1: Repo scaffold, pack helpers, calendar

**Files:**
- Create: `D:\My_Projects\nse-paper-bot\` (git init, branch `main`)
- Create: `nsebot/__init__.py`, `nsebot/market.py`, `nsebot/calendar.py`, `LICENSE.india-day-trader-skill`, `.gitignore` (`__pycache__/`, `.pytest_cache/`), `universe.txt`, `README.md` (5 lines: what it is, paper only, dashboard URL placeholder, how to stop: create `STOP`)
- Copy: the approved spec and this plan into `docs/superpowers/specs/` and `docs/superpowers/plans/`
- Copy: `tests/fixtures/RELIANCE-60d5m.json.gz` from the pack clone `C:/Users/Dell/AppData/Local/Temp/claude/s/503728112997/scratchpad/repo-src/r/tests/fixtures/shared/` (re-clone the pack at 7417a8f if gone)
- Test: `tests/test_market.py`, `tests/test_calendar.py`

**Interfaces:**
- Produces: `market.tick_size(price: float) -> float`, `market.round_to_tick(price: float, mode: str = "nearest") -> float` (`"down" | "up" | "nearest"`), `market.charges(buy_value: float, sell_value: float) -> dict` (keys brokerage, stt, exchange, sebi, stamp, gst, total) — copied verbatim from the pack's `india-budget/size.py` (lines 304–346), MIS/NSE only.
- Produces: `calendar.is_trading_day(d: date, extra: dict | None = None) -> tuple[bool, str]` — `(False, "<holiday name>" | "weekend")`, `(True, "")`, or `(True, "no NSE holiday list for <year>: weekends only")` when the year is not 2026 and not in `extra`. `calendar.load_extra(path: str = "holidays.json") -> dict` (`{"YYYY-MM-DD": name}`, `{}` if missing). `NSE_HOLIDAYS_2026` copied from the pack's `scan.py` lines 126–147.
- Produces: `universe.txt` — one NSE symbol per line, the 50 symbols in the session's `trader-in/universe.txt` (first `|` field).

- [ ] **Step 1: Write failing tests**

```python
def test_round_to_tick():
    assert round_to_tick(1227.80 * 1.0005, "up") == 1228.5
    assert round_to_tick((1223.40 + 1207.30) / 2, "down") == 1215.3
    assert round_to_tick(1215.3 * 0.9995, "down") == 1214.6

def test_charges_reliance_win():
    assert charges(40 * 1228.5, 40 * 1254.9)["total"] == 52.79

def test_charges_reliance_loss():
    assert charges(40 * 1228.5, 40 * 1214.6)["total"] == 51.75

def test_calendar():
    assert is_trading_day(date(2026, 12, 15)) == (True, "")
    assert is_trading_day(date(2026, 12, 25)) == (False, "Christmas")
    assert is_trading_day(date(2026, 12, 19))[0] is False
    ok, note = is_trading_day(date(2027, 1, 4))
    assert ok and "2027" in note
    assert is_trading_day(date(2027, 1, 4), {"2027-01-04": "X"}) == (False, "X")
```

- [ ] **Step 2: Run `python -m pytest tests -q`** — Expected: FAIL (modules missing).
- [ ] **Step 3: Implement** `nsebot/market.py`, `nsebot/calendar.py` per Interfaces; add MIT notice file and a header comment in both modules naming the source.
- [ ] **Step 4: Run `python -m pytest tests -q`** — Expected: all pass.
- [ ] **Step 5: Commit** `scaffold: pack helpers, NSE calendar, spec and plan`

---

### Task 2: Yahoo data

**Files:**
- Create: `nsebot/data.py`
- Test: `tests/test_data.py`

**Interfaces:**
- Produces: `Bar = namedtuple("Bar", "t o h l c v")` — `t` naive IST `datetime` of bar start, prices float, `v` int.
- Produces: `parse_chart(doc: dict) -> list[Bar]` — Yahoo v8 chart JSON; drops rows with any of o/h/l/c `None`; drops timestamps not on the 5-minute grid (minute % 5 or seconds ≠ 0). Raises `DataError` when `chart.result` is empty.
- Produces: `completed(bars: list[Bar], now_ist: datetime) -> list[Bar]` — keeps bars with `t + 5 min <= now_ist`.
- Produces: `fetch_bars(symbol: str, rng: str = "1d", timeout: int = 20) -> list[Bar]` — GET `https://query1.finance.yahoo.com/v8/finance/chart/<quote(symbol, safe="-")>.NS?range=<rng>&interval=5m`, browser User-Agent; on 429/5xx try `query2`; on 429 wait 5 s and retry once. Raises `DataError(msg)` on failure.
- Produces: `class DataError(Exception)`.

- [ ] **Step 1: Write failing tests**

```python
def test_fixture_opening_bars():
    bars = [b for b in parse_chart(load_fixture()) if b.t.date() == date(2026, 10, 19)]
    assert bars[0].t == datetime(2026, 10, 19, 9, 15) and bars[0].h == pytest.approx(1223.40)
    assert [b for b in bars if b.t.time() == time(9, 45)][0].c == pytest.approx(1227.80)

def test_completed_drops_forming_and_offgrid():
    # doc with bars 09:15, 09:20, 09:25 and an off-grid 09:27:13 tick
    bars = parse_chart(doc_with_offgrid_tick)
    assert all(b.t.second == 0 and b.t.minute % 5 == 0 for b in bars)
    done = completed(bars, datetime(2026, 12, 15, 9, 29))
    assert [b.t.time() for b in done] == [time(9, 15), time(9, 20)]

def test_symbol_encoding():
    assert yahoo_url("M&M", "1d").endswith("/M%26M.NS?range=1d&interval=5m")
```

- [ ] **Step 2: Run tests** — FAIL.
- [ ] **Step 3: Implement** per Interfaces; `yahoo_url(symbol, rng, host="query1") -> str` is a helper; `load_fixture()` lives in `tests/conftest.py` (gzip JSON).
- [ ] **Step 4: Run tests** — PASS.
- [ ] **Step 5: Commit** `data: Yahoo 5-minute bars`

---

### Task 3: Strategy and sizing

**Files:**
- Create: `nsebot/strategy.py`
- Test: `tests/test_strategy.py`

**Interfaces:**
- Consumes: `Bar`, `round_to_tick`, `charges`.
- Produces:
  - `opening_range(bars: list[Bar]) -> tuple[float, float] | None` — `(max high, min low)` of the 09:15/09:20/09:25 bars of that day; `None` if any of the three is missing.
  - `first_signal(bars: list[Bar], or_high: float) -> Bar | None` — first bar with `t.time() >= 09:30` and `c > or_high`. No time cutoff here.
  - `entry_price(ref_close: float) -> float` = `round_to_tick(ref_close * 1.0005, "up")`
  - `stop_price(or_high, or_low) -> float` = `round_to_tick((or_high + or_low) / 2, "down")`
  - `target_price(entry, stop) -> float` = `round_to_tick(entry + 2 * (entry - stop), "nearest")`
  - `stop_fill(price: float) -> float` = `round_to_tick(price * 0.9995, "down")`
  - `is_stale(fill: float, signal_close: float, stop: float) -> bool` — `fill > signal_close + 0.5 * (signal_close - stop) or fill <= stop`
  - `size(entry, stop, cash, risk=1000.0, cap=50000.0) -> int` — largest q with `q*(entry-stop) + charges(q*entry, q*stop)["total"] <= risk`, then `min(q, floor(cap/entry), floor(cash/entry))`, floor at 0.

- [ ] **Step 1: Write failing tests** (RELIANCE 2026-10-19 from the fixture)

```python
def test_reliance_levels():
    day = fixture_day(date(2026, 10, 19))
    hi, lo = opening_range(day)
    assert (hi, lo) == (pytest.approx(1223.40), pytest.approx(1207.30))
    sig = first_signal(day, hi)
    assert sig.t.time() == time(9, 45) and sig.c == pytest.approx(1227.80)
    e, s = entry_price(sig.c), stop_price(hi, lo)
    assert (e, s, target_price(e, s)) == (1228.5, 1215.3, 1254.9)
    assert not is_stale(e, sig.c, s)
    assert is_stale(1234.10, sig.c, s) and is_stale(1215.3, sig.c, s)

def test_size_cap_binds():
    assert size(1228.5, 1215.3, cash=100000) == 40
    assert size(1228.5, 1215.3, cash=100000, cap=1e9) == 69
    assert size(1228.5, 1215.3, cash=20000) == 16

def test_missing_range_bar():
    assert opening_range(day_without_0920_bar) is None
```

- [ ] **Step 2: Run tests** — FAIL. **Step 3: Implement.** **Step 4: Run tests** — PASS.
- [ ] **Step 5: Commit** `strategy: opening range, levels, sizing`

---

### Task 4: Engine — state, entries, limits

**Files:**
- Create: `nsebot/engine.py`
- Test: `tests/test_engine_entries.py`

**Interfaces:**
- Consumes: Task 3 functions, `charges`.
- Produces:
  - `new_state(capital: float = 100000.0) -> dict` with keys: `capital, cash, peak, halted (bool), day (iso str|None), entries_today, realised_today, done (list of symbols), positions (list), runs_today, last_run, status, errors (list), last_prices (dict)`.
  - Position dict: `symbol, qty, entry, stop, target, entry_time (iso), day (iso), last_bar (iso), signal_close`.
  - `run(state: dict, bars: dict[str, list[Bar]], now_ist: datetime, stop_file: bool = False) -> tuple[list[dict], list[dict]]` — mutates `state`, returns `(orders, trades)`. `bars` holds completed bars only. Order dict: `time, symbol, side, qty, price, value, type (MARKET|SL-M|LIMIT|SQUARE-OFF), status (FILLED|SKIPPED), reason`. Trade dict: `date, symbol, qty, entry_time, entry_price, exit_time, exit_price, exit_reason, gross, charges, net, r`.
- Order of work inside `run` (Task 5 fills in step 2):
  1. Day roll: if `state["day"] != now.date()`: reset `entries_today, realised_today, done, runs_today, errors`; set `day`.
  2. Exits for open positions (Task 5).
  3. Entries, only if `now.time() < 15:00`, not `halted`, not `stop_file`: for each symbol not in `done` and not held: `opening_range`, `first_signal`; a signal with `t.time() <= 14:40` is added to candidates and the symbol to `done`; later signals are ignored (symbol to `done`, no order). Sort candidates by traded value `sum(c*v)` desc, ties by symbol. For each candidate check, in this order, and log a SKIPPED MARKET BUY with the reason on the first failure: `entries_today >= 3` → `entry cap`; `len(positions) >= 2` → `position cap`; daily loss `realised_today + sum((stop-entry)*qty) <= -2000` → `daily loss limit`; fill = `entry_price(last completed bar close)`; `is_stale` → `stale`; `size(...) == 0` → `size 0`. Else FILLED MARKET BUY, cash −= qty*fill, append position with `last_bar` = latest completed bar `t`.
  4. Mark-to-market: `last_prices[sym]` = latest close; equity = cash + Σ qty*last price; `peak = max(peak, equity)`; `halted = True` if equity < 0.9*peak. `runs_today += 1`, `last_run = now`, `status = "halted" | "ok"`.
- Produces: `equity(state) -> float`.

- [ ] **Step 1: Write failing tests**

```python
def test_reliance_entry_at_0952():
    st = new_state()
    orders, trades = run(st, {"RELIANCE": bars_until(date(2026,10,19), time(9,45))}, datetime(2026,10,19,9,52))
    assert [(o["side"], o["qty"], o["price"], o["status"]) for o in orders] == [("BUY", 40, 1228.5, "FILLED")]
    assert st["cash"] == pytest.approx(100000 - 40 * 1228.5)
    assert st["positions"][0]["stop"] == 1215.3 and st["positions"][0]["target"] == 1254.9

def test_one_chance_per_symbol():  # synthetic: signal at 09:45, latest close far above -> SKIPPED "stale"
    st = new_state()
    o1, _ = run(st, {"X": ran_away_bars}, now1)
    assert [(o["status"], o["reason"]) for o in o1] == [("SKIPPED", "stale")]
    o2, _ = run(st, {"X": ran_away_bars + pullback_then_new_breakout}, now2)
    assert o2 == []

def test_caps_and_order():   # 4 synthetic symbols signal in one run
    # expect 2 FILLED (highest traded value first), then SKIPPED "position cap"
def test_entry_cap_three_per_day(): ...
def test_daily_loss_limit_blocks(): ...   # realised_today = -2000 -> SKIPPED "daily loss limit"
def test_stop_file_and_halt_block_entries(): ...
def test_no_entry_after_1440_signal(): ...  # signal bar 14:45 -> no order, symbol in done
def test_halt_on_drawdown(): ...            # peak 100000, equity 89999 -> halted True, status "halted"
```

Each `...` test builds synthetic bars with a helper `mk_day(symbol, day, closes, highs=None, lows=None, vol=1000)` in `tests/conftest.py` and asserts the exact order list.

- [ ] **Step 2: Run tests** — FAIL. **Step 3: Implement.** **Step 4: Run tests** — PASS.
- [ ] **Step 5: Commit** `engine: state, entries, risk limits`

---

### Task 5: Engine — exits, square-off, idempotence

**Files:**
- Modify: `nsebot/engine.py` (step 2 of `run`)
- Test: `tests/test_engine_exits.py`

**Interfaces:**
- Consumes: Task 4 `run`, positions.
- Produces: exit logic. For each position, walk bars with `t > last_bar`, `t.date() == position day`, `t.time() <= 14:55`, in order:
  - `o < stop` → exit at `stop_fill(o)`, type SL-M, reason `stop (gap)`;
  - else `l <= stop` → `stop_fill(stop)`, SL-M, `stop` (also when `h >= target` in the same bar);
  - else `h >= target` → `target`, LIMIT, `target`.
  - Update `last_bar` after each bar.
  - Still open and (`now.date() > day` or `now.time() >= 15:00`): exit at the 14:55 bar close of that day (else the last bar's close), type SQUARE-OFF, reason `flat-by 15:00` if same day else `auto square-off (late run)`; trade `exit_time` = that day 15:00.
  - On exit: SELL order FILLED; `ch = charges(qty*entry, qty*exit)["total"]`; `gross = qty*(exit-entry)`; `net = gross - ch`; `r = net / (qty*(entry-stop))` rounded 2; cash += qty*exit − ch; `realised_today += net` only if position day == today.

- [ ] **Step 1: Write failing tests**

```python
def test_target_hit():
    # after the 09:52 RELIANCE entry, a bar with high 1255 -> SELL 40 @ 1254.9 LIMIT
    assert trades[0]["gross"] == pytest.approx(1056.0)
    assert trades[0]["charges"] == 52.79 and trades[0]["net"] == pytest.approx(1003.21)

def test_stop_hit():           # low 1215.0 -> SELL @ 1214.6, charges 51.75, net -607.75
def test_gap_below_stop():     # open 1210.0 -> SELL @ stop_fill(1210.0) == 1209.3, reason "stop (gap)"
def test_both_in_one_bar_is_stop(): ...
def test_flat_by_same_day():   # run at 15:07, 14:55 close 1240.0 -> SQUARE-OFF @ 1240.0, "flat-by 15:00"
def test_late_run_square_off_next_day():
    # position from 2026-12-15, next run 2026-12-16 09:22 with 12-15 bars -> SQUARE-OFF at 12-15 14:55 close,
    # reason "auto square-off (late run)", exit_time "2026-12-15T15:00", realised_today of 12-16 unchanged
def test_run_is_idempotent():
    st = new_state(); run(st, B, now); snap = copy.deepcopy(st)
    o, t = run(st, B, now)
    assert o == [] and t == []
    snap["runs_today"] += 1
    assert {k: v for k, v in st.items() if k != "last_run"} == {k: v for k, v in snap.items() if k != "last_run"}
def test_replay_after_missed_runs():  # one run at 11:07 sees all bars since entry -> same result as many runs
```

- [ ] **Step 2: Run tests** — FAIL. **Step 3: Implement.** **Step 4: Run all tests** — PASS.
- [ ] **Step 5: Commit** `engine: stop, target, flat-by and late square-off`

---

### Task 6: Records and `bot.py`

**Files:**
- Create: `nsebot/records.py`, `bot.py`
- Test: `tests/test_bot.py`

**Interfaces:**
- Produces: `records.ORDER_FIELDS`, `TRADE_FIELDS`, `EQUITY_FIELDS = ["time", "cash", "positions_value", "equity"]`; `append_csv(path: str, rows: list[dict], fields: list[str]) -> None` (writes header on new file); `read_csv(path) -> list[dict]`.
- Produces: `bot.main(argv: list[str] | None = None) -> int`. Flags: `--once` (required for a run), `--now "YYYY-MM-DD HH:MM"` (IST, tests), `--root DIR` (default `.`). Tests monkeypatch `nsebot.data.fetch_bars`. `--check-data`: fetch RELIANCE `range=1d`, print `Yahoo OK: <n> bars, last <time IST>` or the error, exit 0/1, write nothing.
- Run flow: now_ist; `is_trading_day` false → print reason, exit 0, write nothing. Outside 09:07–15:40 IST → exit 0, write nothing. Load `state.json` (or `new_state()`). Symbols = `universe.txt`. For each symbol fetch `range=1d`; for held positions whose `day` < today fetch `range=5d`. Per-symbol `DataError` → append to `state["errors"]`, skip symbol. All failed → `status = "data error"`, save state, write nothing else, exit 0. Else `completed()` filter → `engine.run(..., stop_file=os.path.exists("STOP"))` → append orders/trades/one equity row → save `state.json` (sorted keys, indent 1) → `notify.send()` per filled order and on halt.
- Consumes: `notify.send(text: str) -> None` (Task 7; until then a no-op stub file).

- [ ] **Step 1: Write failing tests** (tmp dir root, monkeypatched fetch)

```python
def test_holiday_run_changes_nothing(tmp_path):
    assert main(["--once", "--now", "2026-12-25 10:07", "--root", str(tmp_path)]) == 0
    assert list(tmp_path.iterdir()) == [tmp_path / "universe.txt"]

def test_full_run_writes_records(tmp_path, fake_fetch):   # RELIANCE fixture bars shifted to 2026-12-15
    main(["--once", "--now", "2026-12-15 09:52", "--root", str(tmp_path)])
    assert read_csv(tmp_path / "orders.csv")[0]["qty"] == "40"
    assert json.loads((tmp_path / "state.json").read_text())["status"] == "ok"

def test_partial_fetch_failure(tmp_path, fake_fetch_one_fails):  # errors lists the symbol, status "ok"
def test_total_fetch_failure(tmp_path, fake_fetch_all_fail):     # status "data error", cash/positions unchanged
def test_outside_hours_writes_nothing(tmp_path): ...             # 2026-12-15 08:37
```

- [ ] **Step 2: Run tests** — FAIL. **Step 3: Implement.** **Step 4: Run all tests** — PASS.
- [ ] **Step 5: Commit** `bot: run loop, records, state`

---

### Task 7: Dashboard export, page, Telegram

**Files:**
- Create: `export_dashboard.py`, `dashboard.html`, `notify.py`, `docs/.nojekyll`
- Test: `tests/test_export.py`

**Interfaces:**
- Produces: `notify.send(text: str) -> None` — POST to `https://api.telegram.org/bot<TOKEN>/sendMessage` when `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` are set; silent no-op otherwise; never raises (prints the error). CLI: `python notify.py "<text>"`.
- Produces: `export_dashboard.build(root: str, now_ist: datetime) -> dict[str, object]` returning `{"summary": ..., "orders": [...], "trades": [...], "equity": [...]}` and `main()` writing them to `docs/data/<name>.json` plus copying `dashboard.html` → `docs/index.html`.
- `summary` keys: `as_of, status, last_run, halted, stop_file, errors, capital, cash, equity, peak, max_drawdown_pct, realised_today, unrealised, net_since_start, charges_total, week_net, week_target (= 0.02 × equity at the first equity row of the current ISO week, else capital), positions (each + ltp, unrealised), runs_today, runs_expected (count of :07/:22/:37/:52 slots from 09:07 to min(now, 15:37) IST on a trading day, else 0), stats {trades, win_rate, avg_r, profit_factor, best_day, worst_day}, daily (list {date, net}), weekly (list {week, net, target})`.
- Page (`dashboard.html`, single file, dark terminal style, no external libraries): fetches `https://raw.githubusercontent.com/EPFRAGHU/nse-paper-bot/main/docs/data/<name>.json?t=<now>` and falls back to `data/<name>.json`; refreshes every 60 s. Sections in the spec's order: top tiles, bot health (warn colour when `runs_today < runs_expected` or status ≠ ok), open positions, today's order book + paged history, trade book with date/symbol filters, SVG equity curve, daily P&L bars, weekly net vs 2% line, stats, footer `Paper trading. Not investment advice.` Rupees in Indian grouping (`toLocaleString("en-IN")`), times IST.

- [ ] **Step 1: Write failing tests**

```python
def test_summary_after_one_win(tmp_path):  # records from test_target_hit written to tmp_path
    s = build(str(tmp_path), datetime(2026, 12, 15, 15, 7))["summary"]
    assert s["net_since_start"] == pytest.approx(1003.21)
    assert s["charges_total"] == 52.79 and s["stats"]["win_rate"] == 1.0

def test_runs_expected():
    assert runs_expected(datetime(2026, 12, 15, 10, 0)) == 4      # 09:07 09:22 09:37 09:52
    assert runs_expected(datetime(2026, 12, 25, 10, 0)) == 0

def test_week_target_default(tmp_path):  # no equity rows -> 2000.0
```

- [ ] **Step 2: Run tests** — FAIL. **Step 3: Implement** export and notify.
- [ ] **Step 4: Run all tests** — PASS. Then `python export_dashboard.py` on the tmp records and open `docs/index.html` in the browser pane; check every section renders with data and with empty files (no JS errors in console).
- [ ] **Step 5: Commit** `dashboard: export, page, telegram`

---

### Task 8: Workflow, GitHub repo, live data check

**Files:**
- Create: `.github/workflows/paper-bot.yml`

**Interfaces:**
- Consumes: `bot.py --once`, `bot.py --check-data`, `export_dashboard.py`, `notify.py`.
- Workflow = delta-paper-bot's `paper-bot.yml` shape with these differences:
  - `cron: "7,22,37,52 3-10 * * 1-5"` (bot itself ignores runs outside 09:07–15:40 IST).
  - `workflow_dispatch` inputs: `check_data` (bool), `test_alert` (bool).
  - Steps: checkout@v5, setup-python@v6 3.11; if `check_data` → `python bot.py --check-data` and stop; else `python bot.py --once`, `python export_dashboard.py`; save step `git add docs state.json orders.csv trades.csv equity.csv` (only existing), commit `paper tick <UTC time>`, pull --rebase + push with one 15 s retry; optional test alert.
  - `permissions: contents: write`, `concurrency: group: paper-bot, cancel-in-progress: false`, `timeout-minutes: 10`.

- [ ] **Step 1: Run the full suite locally** `python -m pytest tests -q` — all pass.
- [ ] **Step 2: Create repo and push** — `gh repo create EPFRAGHU/nse-paper-bot --public --source . --push` (user approved 2026-12-14). Expected: repo URL printed.
- [ ] **Step 3: Trigger data check** — `gh workflow run paper-bot.yml -f check_data=true`, then `gh run watch`. Expected log line `Yahoo OK: <n> bars`. If Yahoo blocks the runner (HTTP 401/403/429 repeatedly): stop and report to the user — no go-live.
- [ ] **Step 4: Dry run** — `gh workflow run paper-bot.yml` (outside market hours): run succeeds and commits nothing.
- [ ] **Step 5: Commit** (workflow file was in Step 2's push; nothing else).

---

### Task 9: Vercel dashboard

- [ ] **Step 1:** Try the Vercel connector: `list_teams` → if 403, call `authorize_team_access` and give the user the link; wait. Then `create_project` / import Git repo `EPFRAGHU/nse-paper-bot`, framework none, output/root directory `docs`, no build command. If the connector cannot import Git repos, give the user the 4-click import steps (New Project → import nse-paper-bot → Root Directory `docs` → Deploy).
- [ ] **Step 2: Verify** — open `https://nse-paper-bot.vercel.app` in the browser pane: page loads, data fetched from raw.githubusercontent.com (network tab), status shows "market closed"/last run, footer present.
- [ ] **Step 3:** Put the dashboard URL in `README.md`, commit `docs: dashboard link`, push.
- [ ] **Step 4: Go-live check (Tue 2026-12-15 after 09:52 IST)** — `gh run list --workflow paper-bot.yml` shows the 09:07–09:52 runs succeeded; `state.json` `runs_today ≥ 3`; dashboard health green.

# trading-cli — IHSG Minervini CLI

Pure CLI, no web. Scans the **~900 IDX/IHSG** universe with Mark Minervini's Trend Template + VCP, prints today's interesting stocks, which backtests win most, and how to enter.

```sh
# install
pip install -e .

# run — prints today picks
trading-cli
# or
python -m trading_cli
```

### What you get on every run

1. **TODAY'S PICKS** — Stage 2 stocks passing Minervini Trend Template (8/8) or 7/8, ranked by VCP contraction + RS vs IHSG
2. **BACKTEST LEADERBOARD** — per-setup win-rate (VCP Breakout / Trend Pullback / EMA21 Bounce) over 2y history with IDX fees 0.15%+0.25% + slippage
3. **HOW TO ENTER** — pivot, buy zone, Minervini stop (max 8% Cardinal Sin), R-multiple targets, position note

### Options

```
trading-cli --top 10 --workers 10 --period 2y --no-cache
trading-cli --ticker BBCA          # single ticker deep dive
trading-cli --scan-only            # skip backtests (fast)
trading-cli --json > out.json      # machine readable
```

### Universe

`trading_cli/universe.py` holds the canonical ~900 IDX tickers (no `.JK` stored, appended for yfinance). Same list as `trading-suite/backend/config/tickers.py`.

### Method

- **Trend Template (8):** Price>SMA150,200; SMA150>200; SMA200 rising 1mo; SMA50>150,200; Price>SMA50; Price ≥30% above 52w low; Price within 25% of 52w high; RS ≥70 vs IHSG (6-mo)
- **VCP:** successive pullbacks tighten (range -5%→-3%→-1.5%) + volume dry-up (<0.7× avg) in base
- **Stage:** Stage 2 = above rising 150/200, Stage 1 = basing, Stage 3/4 = avoid
- **Entry:** Buy pivot high +0.5%, stop = min(swing low, 2×ATR, 8% Cardinal Sin), T1=1R, T2=2R

Data via `yfinance` with SQLite cache (12h history, 1h quote). No API keys needed.

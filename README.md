# trading-cli — IHSG Minervini Scanner

Pure CLI. No web, no API keys. Scans the **~900 IDX/IHSG** universe with **Mark Minervini's Trend Template (SEPA) + VCP**, directly prints:

1. **Today's interesting stocks** — Stage 2 leaders
2. **Which backtests have high win-rate** — VCP Breakout vs Pullback vs EMA bounce
3. **How to enter** — pivot, buy zone, stop, R targets

Built from `trading-suite` core (tickers, indicators, SMA/VCP math) stripped to CLI only.

## Install

```sh
cd ~/Projects/trading-cli

# reuse trading-suite venv (yfinance/pandas already there)
~/Projects/trading-suite/backend/.venv/bin/pip install -e .

# make `trading-cli` available anywhere (already done in this repo)
ln -sf ~/Projects/trading-suite/backend/.venv/bin/trading-cli ~/.local/bin/trading-cli

# verify
trading-cli --help
which trading-cli  # → ~/.local/bin/trading-cli
```

Requires Python 3.11+, `yfinance`, `pandas`, `numpy`.

## Quick start — just run it

```sh
trading-cli
```

No args = full scan (~900 tickers, ~90s warm / ~20s cached, 97.6s on first cold fetch), then:

- `BACKTEST LEADERBOARD` — avg win-rate per setup (2y, IDX fees 0.15% buy +0.25% sell +0.10% slip, 8% stop)
- `TODAY'S INTERESTING` — ranked table (TMPL, Stage, VCP, RS, SETUP, ENTRY, STOP, RISK)
- `HOW TO ENTER` — top 5 with pivot/buy/stop/targets + best backtest

**Example output (2026-08-25, 956 scanned):**

```
TRADING-CLI — IHSG Minervini • 2026-08-25 17:57 WIB • universe ~900 IDX
Done in 97.6s — scanned 956 (IHSG bars 239)

─ BACKTEST LEADERBOARD ─
  vcp_breakout     avg 35.0% best 100.0% (n=10) ★ BEST
  pullback_50      avg 25.0% best 100.0% (n=10)
  ema21_bounce     avg 10.0% best 50.0% (n=10)

─ TODAY'S INTERESTING (10) ─
 # TICKER  PRICE TMPL STAGE            VCP RS SETUP     ENTRY      STOP  RISK
 1 ABDA     3810 8/8 Stage2 Uptrend   100 97 BUY SETUP 4120-4182   3683  3.3%
 2 MDIA      252 8/8 Stage2 Uptrend   100100 BUY SETUP 297-302     232  8.0%
 3 NEST      695 8/8 Stage2 Uptrend   100 97 BUY SETUP 779-790     657  5.5%
 ...

─ HOW TO ENTER (Minervini) ─
1. ABDA — Stage2 TMPL 8/8 VCP100 | best vcp_breakout win 100% (n1 pf None)
   Price 3810 Pivot 4100 Buy 4120-4182 Stop 3683 (-3.34%) T1 3937 T2 4064
   ✓ price>150&200, 150>200, 200 rising 1m, 50>150&200, price>50
```

## Usage

```sh
trading-cli                          # full universe
trading-cli --top 15                 # show 15 picks (default 10)
trading-cli --scan-only              # skip backtests, ~3s cached
trading-cli --ticker BBCA            # single ticker deep dive (Stage/TMPL/VCP + entry)
trading-cli --limit 50 --scan-only   # debug: first 50 tickers only
trading-cli --workers 4              # fewer workers if yfinance 401/429
trading-cli --period 2y              # 2y history (default 1y)
trading-cli --force                  # bypass SQLite cache
trading-cli --json > picks.json      # machine-readable

# also works as
python -m trading_cli --top 10
```

| Flag | Effect |
| --- | --- |
| `--top N` | number of picks (default 10) |
| `--workers N` | yfinance concurrency (default 8, use 4 if 401) |
| `--period 1y/2y/6mo` | history window |
| `--scan-only` | fastest, no backtests |
| `--ticker CODE` | one ticker (e.g. BBCA, no .JK) |
| `--limit N` | first N of universe (debug) |
| `--json` | JSON output (picks + leaderboard) |
| `--force` | ignore cache |

## Universe

`trading_cli/universe.py` — 900+ IDX codes without `.JK` (appended for yfinance). Mirrors `trading-suite/backend/config/tickers.py` (last sync 2026-03-07). Includes `^JKSE` (IHSG) for RS vs market.

## Method

**Trend Template 8 (Minervini SEPA):**

1. Price > SMA150 & SMA200 (combined)
2. SMA150 > SMA200
3. SMA200 rising 20 bars (1 month)
4. SMA50 > SMA150 & SMA200
5. Price > SMA50
6. Price ≥30% above 52-week low
7. Price within 25% of 52-week high (≥0.75× high)
8. RS ≥70 vs IHSG (126-day return percentile)

Score 0-8; `pass ≥7`, Stage 2 = Uptrend (above rising 150/200). Stage 1 basing, Stage 3 topping, Stage 4 decline — filtered out.

**VCP (Volatility Contraction Pattern) 0-100:**

- Last 40 bars range tightening (15d→10d→5d avg `High-Low`/`Close` % shrinking <6% and `r3 < r1*0.7`)
- Volume dry-up: 5d avg <0.70× 20d avg (+30 pts), or <0.90× (+10)
- Near 20d high within 5% (+10). Tight base ≥60 = tradable.

**Stage:** derived from price vs 150/200 + SMA alignment.

**Backtest (3 setups, IDX realistic costs):**

| Setup | Entry | Exit | Stop |
| --- | --- | --- | --- |
| `vcp_breakout` | Close > 20d high + Vol >1.5× + tight base <6% | <10d low | 8% Cardinal Sin / trailing 10% |
| `pullback_50` | Uptrend + pullback within 2% of SMA50 + reclaim | Close <SMA50 or RSI>70 | 8% |
| `ema21_bounce` | Uptrend + close cross up EMA21 | Close <EMA21 | 8% |

Fees `0.15% buy +0.25% sell +0.10% slip`, 60+ bars needed. Win-rate = wins/total, profit factor = gains/losses.

**Entry plan (Minervini):** Pivot = 20d high, buy zone `pivot×1.005–1.02`, stop `max` of `20d low`, `Close-2×ATR(14)`, `Close×0.92` that is < Close (tightest below, max 8%), risk `Close-Stop`, T1 `+1R`, T2 `+2R`, T3 `+3R`. Note trailing after +1R.

## Data & Cache

`yfinance` (`.JK` suffix auto-appended, `^JKSE` untouched). SQLite WAL at `data/cache.db` (12h history TTL, 5-min negative cache for dead tickers, throttled `0.18s` + stale-while-revalidate). First full scan cold ≈90-100s (8 workers), cached ≈2-20s. If `401 Invalid Crumb` appears, lower workers or `--force` after wait.

## Project Structure

```
trading-cli/
├── pyproject.toml          # pip install -e ., entry point trading-cli
├── trading_cli/
│   ├── __main__.py         # python -m trading_cli
│   ├── cli.py              # arg parsing + print leaderboard/table/entry
│   ├── scan.py             # orchestrator: fetch IHSG + universe + TMPL/VCP rank
│   ├── minervini.py        # TMPL 8 + VCP + RS
│   ├── backtest.py         # 3 setups, win-rate
│   ├── entry.py            # pivot/stop/targets
│   ├── data.py             # yfinance + throttle + SQLite cache
│   ├── cache.py            # kv WAL
│   ├── indicators.py       # SMA/EMA/RSI/ATR + to_frame
│   └── universe.py         # 900+ IHSG tickers
└── data/cache.db           # auto-created
```

## Troubleshooting

- `trading-cli: command not found` → `ln -sf ~/Projects/trading-suite/backend/.venv/bin/trading-cli ~/.local/bin/trading-cli` and ensure `~/.local/bin` in `PATH`
- `401 Invalid Crumb` → yfinance rate limit, run `trading-cli --workers 4` or wait 5 min
- `possibly delisted` → dead ticker (e.g. CNTX.JK), ignored; not an error
- Slow first run → normal, populating cache; next run will be ~10× faster

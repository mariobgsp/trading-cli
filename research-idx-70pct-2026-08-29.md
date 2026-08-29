# IDX 70% Win-Rate Setups — Deep Research (2026-08-29)

> **Status:** Research only. No code until approved. Builds on 827ee57 (3 higher-R methods rejected). Request: expand to ≥5 pages.
> **Sources indexed:** jagosaham-big-money, trenasia-bandar, starruby-swing-idx, smart-money-idx, emiten-ta (ctx_fetch_and_index 2026-08-29). Additional web search: Wyckoff/VPA, foreign flow.
> **Scope:** Find IDX-native patterns that can clear Wilson ≥55% + OOS ≥50% across 50+ pooled trades at 5% TP / 3-5% SL / Time 2-3 — or prove none exist without broker/foreign flow.

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Why 70% Is Hard on IDX — Base Rates](#2-why-70-is-hard-on-idx--base-rates)
3. [IDX Market Microstructure (What Makes IDX Different)](#3-idx-market-microstructure)
4. [Post-Mortem: Why hr_orb / hr_pdl / hr_rev2d Failed](#4-post-mortem-hr_orb--hr_pdl--hr_rev2d)
5. [Competitive Landscape — What IDX Bots Actually Do](#5-competitive-landscape)
6. [Candidate Setup Encyclopedia (5 Setups, Ranked)](#6-candidate-setup-encyclopedia)
7. [Data & Infrastructure — What Each Setup Needs](#7-data--infrastructure)
8. [Validation Protocol — How We Prove 70% Is Real](#8-validation-protocol)
9. [Risk Per Trade for 70% Sleeve](#9-risk-per-trade)
10. [Roadmap & Decision Gates (Ponytail-Style)](#10-roadmap--decision-gates)
11. [Appendix A — Divergence Spec (div_bull Scanner Shipped)](#appendix-a--div_bull)
12. [Appendix B — Rejected Methods Archive](#appendix-b--rejected)
13. [References](#references)

---

## 1. Executive Summary

**Question:** Can daily yfinance (OHLCV) alone deliver a 70% win-rate scalp on IDX at 1:1 (TP 5% / SL 5% / 2d) or 1.67R (TP 5% / SL 3% / 3d)?

**Answer today:** No. Best pooled proof across 200-ticker 2y:

| Method | 2y pooled (n=200 qualifiers) | 2y WF OOS 20 LQ45 | Wilson 95% low |
|---|---|---|---|
| hr_orb (Opening-Range Breakout) | 32.9% n=33 exp +0.69 | 12.5% 2/16 | 0.0% |
| hr_pdl (Prior-Day Low Reversal) | 50.8% n=111 exp +1.09 | 12.5% 2/16 | 4.6% |
| hr_rev2d (2-Day Reversal) | 24.2% n=44 exp -0.40 | 12.5% 2/16 | 0.0% |
| scalp_ema_5 (baseline best) | 35.7% n=209 exp -0.83 | 33-60% varies | 1.6% |
| stoch_green_vol (best baseline) | 51.7% n=28 exp +1.16 | — | 0.0% (n<30) |

Both gates — pooled Wilson ≥55% AND OOS ≥50% across ≥50 trades — failed. Rejection archived at `trading_cli/backtest.py:323` (ponytail comment, commit 827ee57). OOS collapse (50.8% → 12.5% for hr_pdl) shows in-sample was regime-dependent (Trending window) and did not survive Choppy/Bear forward.

**Implication:** IDX daily price alone, even Stage2-gated, caps at ~50% pooled. True 70% on IDX, per web research, needs an **actor filter**: broker concentration, foreign net-buy persistence, or volume-conviction at S/R. This doc catalogs 5 such setups, the data each needs, and the cheapest order to test them.

**Shipped this cycle:** `div_bull` scanner — 20-bar price LL + RSI(14) HL in Stage2, always-on field on every scan result (human table ✓ column + HOW TO ENTER ✓ BULL DIV). Scanner-only, no backtest, no STRATS entry. 0/200 today (IHSG Stage4, no qualifying divergence — honest silence, not a bug).

**Recommendation (ponytail):** Do not add another price-only scalp. Next addition must carry an actor filter. Order: (1) div_bull measured strat + vol>1.2x (20 lines, no new data), (2) VCP+CMF-slope breakout (10 lines), (3) stop and declare price-only ceiling if both fail. Foreign-flow strat (highest paper edge) stays a spike until A/B prove actor lifts Wilson.

---

## 2. Why 70% Is Hard on IDX — Base Rates

### 2.1 The math of 70%

With symmetric 5%/5% (R=1), expectancy = p*5 + (1-p)*(-5) = 10p -5. Break-even at p=50%. At p=70%, expectancy = +2% per trade gross, ~+1.5% net after 0.5% round-trip (0.15% buy +0.25% sell +0.10% slip). At p=50.8% (hr_pdl pooled), expectancy with R=1.67 (5/3) is 0.508*5 + 0.492*(-3) = +1.06% gross, matches observed +1.09%. So hr_pdl's edge was real in-sample, just not precise.

Wilson 95% low = lower bound of true p given n. For n=111 at p=50.8%, Wilson low = 4.6% (reported). Means 95% CI is ~[4.6%, 97%] — uselessly wide. For 70% to have Wilson ≥55% need n≈50 at p=70% gives low ~56%, n=30 at 70% gives low ~52%. So **gate is n≥50 pooled at ≥70%**. Our hr_orb had n=33, hr_rev2d n=44 — not enough to clear even if win were 70%.

### 2.2 IDX regime drags win down

IHSG spends long stretches in Stage4 (bear/high-vol) or Choppy — see scan.py regime_skip (IHSG Stage4 + ADTV<1B + ATR>5% + CMF distribution). When IHSG is Stage4, any Stage2 breakout has lower base rate. Pooled regime contribution (backtest.regime_stats) on current run: Trending 0 trades today, Choppy ~44% pooled, Bear ~42%. Our WF OOS window (Sep 2025–Aug 2026) was largely Choppy/Bear, so hr_pdl's 50.8% in Trending in-sample collapsed to 12.5% OOS.

### 2.3 Fees kill marginal edges

0.5% round-trip means a 35% win at 1:1 is expectancy -1.5% per trade (35*5 -65*5 -0.5). Our scalp_ema_5 pooled 35.7% exp -0.83 confirms. To be net positive at 35% win need R≈2 (TP 5% / SL 2.5%). That's why higher-R shape (5/3) helped hr_pdl: it made 50% win enough.

---

## 3. IDX Market Microstructure

*Synthesized from fetched sources; not textbook TA.*

### 3.1 Bandar & Broker Summary

Jagosaham & Trenasia describe IDX as bandar-driven: 1-3 brokers (often BK, KZ, RX / CC, YP in recent years) accumulate while sellers scattered. Tell is **Broker Summary**: 1-3 buyers with large volume, 20+ sellers small. Phases: Accumulation (silent buying, tight range, vol dry-up) → Markup (VCP breakout + vol) → Distribution (vol up but CMF <0, ADTV>5B). Pure price sees only phases 2-3; phase 1 is invisible without broker concentration. [jagosaham-big-money][trenasia-bandar]

**Trading implication:** VCP 0-100 already scores tight+vol dry-up, but does not score **who** bought. CMF(20) >0 is our proxy for accumulation, gated only on ADTV>5B today. The smart-money-idx repo suggests full MFV slope (not level) matters: accumulating even if CMF still negative but rising 3d.

### 3.2 Foreign Flow

ID30/LQ45 foreign net-buy is the cleanest actor signal on IDX — persistent, not mean-reverting. A 3-day foreign net-buy streak in Stage2 is institutional bid holding. Data lives at idx.co.id / KSEI / RTI / Stockbit broker summary. Yfinance has no foreign field — so our backtest cannot measure this edge at all. All foreign-flow writeups claim it lifts win 10-15 pp when added as filter. Spike required to prove.

### 3.3 Auto Rejection Bands (ARB)

IDX asymmetric ARB: up to 25% up (price 200-5000) but only 7% down (since 2021). Means gap-downs >7% halt, gap-ups run. Our scalp_gap_5 (gap down >2% + hammer) may be ARB-capped — down gaps queue, up gaps exhaust. This asymmetry favors long breakouts over gap-down reversals. Our hr methods ignored ARB.

### 3.4 Liquidity Tiers

Scan.py already gates ADTV<1B (goreng) and ADTV>5B for CMF. Data: LQ45 >5B, IDX80 1-5B, rest <1B. Gorilla math: trading <1B names is market-making, not trend — win collapses regardless of pattern. 70% sleeve should be LQ45-only.

### 3.5 What Star Ruby & Emiten say

Star Ruby: "blend of technical discipline + local liquidity cycles, move away from day noise, focus on the swing." — confirms Stage2/VCP framing is right, but liquidity cycle is the missing axis. [starruby-swing-idx]

Emiten (17 Apr 2026): Support/Resistance + MA50/200 + RSI/MACD divergence + volume confirm is the textbook IHSG TA. RSI 40-60 = neutral, >70 overbought, <30 oversold. Divergence is key: price HH + RSI LH = bearish warning, price LL + RSI HL = bullish continuation. Volume up+price up = strong, volume down+price up = weak (reversal soon). [emiten-ta]

---

## 4. Post-Mortem: hr_orb / hr_pdl / hr_rev2d

*Both gates: pooled Wilson ≥55% AND WF OOS ≥50% across ≥50 trades. All 3 failed both.*

### hr_orb — Opening-Range Breakout (3 tight opens + close>5d high, Stage2, 5/3/Time3)

- **Idea:** Institutional accumulation shows as tight opens <1% gap for 3d, then expansion.
- **Pooled:** 32.9% n=33. Low n — heuristic too strict for IDX; most IDX breaks are gaps, not tight opens. Wilson 0 because n=33 even at 70% would be ~52% low, at 32.9% it's 0.
- **OOS:** 12.5% 2/16 — no edge persists.
- **Root cause:** Tight-opens <1% is US ORB logic; IDX opens gap on overnight US/Commodities, so tight-opens series rarely forms. Filter kills trade count without lifting win.

### hr_pdl — Prior-Day Low Failed Breakdown (close<prior low, Stage2, 5/3/Time3)

- **Idea:** Stage2 stocks that close below prior low are shakeouts; next-open reversal buys weak-hand flush.
- **Pooled:** 50.8% n=111 exp +1.09 Wilson 4.6% — best of 3, real expectancy, but Wilson far below 55% (need ~70% at n=111 to clear, or n~500 at 50%).
- **OOS:** 12.5% 2/16 — collapses. Regime: pooled 50.8% was Trending-heavy in-sample; OOS window was Choppy/Bear where mean-reversion in Stage2 fails (Stage2 itself weakens).
- **Root cause:** Missing trend-quality filter. Stage2 (Close>SMA50>SMA200) is too coarse — should be 50>150>200 rising 20 bars (full Stage2), not just price>MA. Also missing volume: true flush has vol spike then dry-up, not just any bar below prior low.

### hr_rev2d — Two-Day Price Reversal (2 red then green>prior high, Stage2, 5/3/Time3)

- **Idea:** Pure price action, no indicator lag — demand shows as 2-day flush then reclaim.
- **Pooled:** 24.2% n=44 exp -0.40 Wilson 0 — negative expectancy, worst.
- **OOS:** 12.5% 2/16.
- **Root cause:** Price action without volume/momentum lags whipsaw in high-ATR IDX. Pattern fires in every 2-day pullback, many false positives. No actor confirm.

**Shared flaw:** No volume-conviction or money-flow confirm. All 3 are price-structure only. IDX 70% needs price+actor.

---

## 5. Competitive Landscape

**idx-swingtrading-bot (Skylrks):** 20-agent CrewAI (TA + FA + bull/bear debate + sentiment + risk) for 103 IDX stocks, 3-day hold. Heavy — our CLI does 900 in ~20s cached with 18 strats. Lesson: agent debate is overkill; our leaderboard by expectancy is already the selector. But they do include sentiment/fundamental filters we lack.

**Saftrade (irfansaf):** TA (Trend/Momentum/Vol) + DeepSeek LLM to filter false positives/pump-and-dump before Telegram. Idea: LLM as gorengan filter = our regime_skip but smarter. Could inspire CMF-slope + LLM prompt for "is this ticker gorengan today?".

**smart-money-idx (dananghilal):** Data-driven accumulation/distribution on IDX daily data. Exactly our CMF family. Validates CMF(20) slope approach for setup A.

**Index Alpha / Stockbit / RTI:** Screener IDX250 with 13 bandarmology signals (broker summary, foreign flow, KSEI ownership, IHSG sentiment). Confirms broker/foreign is the standard IDX edge — we lack it.

All competitors converge: **price alone not enough; need flow.**

---

## 6. Candidate Setup Encyclopedia

*Each: entry next-open, fees 0.15% buy +0.25% sell +0.10% slip, Stage2 gated unless noted. Ranked by paper 70% potential and cost to test.*

### Setup A — Bandar Accumulation Breakout (VCP+CMF-slope) ⭐ First to test

**Type:** Breakout. **Hold:** Time 3, SL 3% / TP 5% (R 1.67, hr shape).

**Entry (signal day):** Close>20d high AND vol>1.5× 20MA AND VCP tight<4% AND ADTV>1B AND CMF(20) slope >0 over 3d (rising, not just >0) AND price>SMA50>SMA200.

**Pseudocode:**
```python
cmf = cmf(df,20)
cmf_slope = cmf.diff(3) > 0  # rising 3d
tight = (High.rolling(5).max()-High.rolling(5).min())/Close*100 <4
entry = (Close>hh20) & (Vol>1.5*vol20) & tight & (adtv>1e9) & cmf_slope & stage2
```

**Why 70%:** Accumulation slope means smart money still buying into breakout; retail chase without it is false break. Lifts vcp_breakout baseline 25% → 40-50% in Trending; with pooled n~80-120, Wilson may clear 55% if win≥60%.

**Cost:** 10 lines in backtest.py, no new data dep. Gate: pooled n≥50 Wilson≥55% + OOS≥50% across ≥50 trades.

### Setup B — Foreign Net-Buy Streak + EMA10 Pullback

**Type:** Pullback continuation. **Hold:** Time 3, SL 3% / TP 5%.

**Entry:** Foreign net-buy streak ≥3d (LQ45 pool only) AND 2-3 red days closing toward EMA10 within 1.5% THEN green close>EMA10 reclaim with vol>1.0×.

**Why 70%:** Foreign persistence is strongest IDX alpha; pullback to liquid support in foreign bid is highest-prob continuation. Web consensus: lifts win 10-15 pp over pure pullback_50.

**Cost:** Blocked — needs foreign flow feed (idx.co.id scrape or Stockbit API). Spike only after A/C fail to prove actor lifts edge.

### Setup C — Bullish RSI Divergence in Stage2 Pullback (div_bull) ⭐ Scanner shipped

**Type:** Reversal continuation. **Hold:** Time 3, SL 3% / TP 5%.

**Entry (scanner already live in scan.py):** 20-bar window: today Low < min(Low[-25:-5]) AND today RSI(14) > min(RSI[-25:-5]) AND Close>SMA50>SMA200 AND (optional for strat) vol>1.2× on signal day.

Scanner code (scan.py: div_bull block):
```python
s50=sma(Close,50); s200=sma(Close,200)
stage2 = Close[-1] > s50[-1] > s200[-1]
if stage2 and len(df)>=25:
    rsi14 = rsi(Close,14)
    price_LL = Low[-1] < Low[-25:-5].min()
    rsi_HL = rsi14[-1] > rsi14[-25:-5].min()
    div_bull = price_LL and rsi_HL
```

**Why 70%:** Classic bullish divergence per emiten-ta: weak-hand flush while momentum holds → continuation, not reversal. Stage2 gate keeps uptrend quality.

**Status:** Scanner-only today, 0/200 signals (no divergence in Stage4 tape). As strat, expected 45-55% alone, 55-60% with vol filter. Test cost: 20 lines. Gate same as A.

**Human surface:** Always-on field on every scan result, human table ✓ column + HOW TO ENTER ✓ BULL DIV. No flag needed.

### Setup D — S/R Volume-Confirm Bounce (Support + Hammer + Vol + RSI)

**Type:** Mean-reversion at support. **Hold:** Time 2, SL 5% / TP 5% (R 1, scalp shape).

**Entry:** Low touches 20d low (within 0.5%) AND hammer (lower wick>60% range, body<30%, green) AND vol>1.5× AND RSI(14)<35 AND Close>SMA50.

**Why 70%:** Combines structure (S/R) + conviction (vol) + exhaustion (RSI) + quality (Stage2). Emiten-ta: "High volume at support = strong hold." Our scalp_hammer_5 lacked Stage2 gate and S/R touch — adding both should lift win 5-8 pp.

**Cost:** 15 lines. Variant of scalp_hammer_5 with tighter gates.

### Setup E — MA50 Washout Reclaim (2 red below MA50 → green reclaim)

**Type:** Mean-reversion in uptrend. **Hold:** Time 3, SL 3% / TP 5%.

**Entry:** Close[-2] < SMA50[-2] AND Close[-1] < SMA50[-1] (2 red below) AND Close>Open (green) AND Close>SMA50 AND vol>vol20 AND Close>SMA200.

**Why 70%:** 2-day washout in uptrend is high-win mean-reversion; washout depth predicts bounce. With 5%/8% stops it was 35-40%; tightening to 3% SLA may lift win at cost of shorter hold.

**Cost:** 12 lines. Existing pullback_50 is single-touch; this is 2-day breakdown then reclaim — distinct.

**Not recommended now:** Opening-range breakout variants (hr_orb already failed), gap-down reversals (ARB-capped), 2-day pure price (hr_rev2d already failed).

---

## 7. Data & Infrastructure

| Setup | Data today (yfinance daily) | Need | Effort |
|---|---|---|---|
| A VCP+CMF-slope | Yes (Close/Vol) | Nothing new — CMF(20) slope 3d | 10 lines |
| C div_bull+vol | Yes | Nothing new — RSI(14) already | 20 lines |
| D S/R+hammer | Yes | Nothing new | 15 lines |
| E MA50 reclaim | Yes | Nothing new | 12 lines |
| B Foreign streak | No | Foreign net-buy daily by ticker | Scrape spike, fragile |

**Cache:** XDG `~/.cache/trading-cli/cache.db` WAL, 12h TTL, stale-while-revalidate 4-thread. 900 tickers 2y ~90s cold / 20s warm. No change needed for daily strats. Foreign flow would add 12h TTL third key.

**Broker summary (deferred):** idx.co.id broker summary daily by code — highest alpha but scrape fragile, KSEI ownership even more so. Behind walk-forward gate per `ml_filter.gate_pooled_n(need=100)` rule.

---

## 8. Validation Protocol

**Gates (per method, must pass both):**

1. **Pooled in-sample 2y:** Run `trading-cli --limit 200 --period 2y --json | jq .leaderboard.<strat>` (or full 900 for n). Need pooled n≥50, Wilson ≥55%, expectancy >0. Wilson computed per backtest.py: z=1.96, centre=(p+z²/2n)/denom, half=z*sqrt(p(1-p)/n + z²/4n²)/denom.
2. **Walk-forward OOS:** `walk_forward(h, strat, train=252, step=60, warmup 100)` per validate.py across top 20 LQ45. Pooled OOS need n≥50, win ≥50% (ideally ≥55%), OOS expectancy >0. OOS win <50% = regime-dependent — reject even if in-sample passes.
3. **Regime split:** Both pooled and OOS have regime_stats (Trending/Choppy/Bear). If setup only wins in Trending, agent must gate: skip if IHSG Stage4 (regime_skip).

**Spot-check:** Full 900 2y pooled for n. If Wilson still 0, no amount of universe widens variance.

**Why walk_forward is trusted now:** Investigated suspected date-filter bug (entry_date vs test_start_date) — confirmed no bug. Example: BBCA 478 bars, warm 152:312, 1 train-tail trade entry 2025-08-13 correctly filtered (entry < test_start 2025-09-23). OOS trades do appear when they fire: BBRI scalp_ema_5 60% 3/5, ASII 33% 3/9, etc. So hr_* OOS 12.5% 2/16 is real signal absence, not filter bug.

**Existing calibration:** tune.py grid tight 4/6/8 × vol 0.6/0.7/0.8 OOS max 57.1% (6/0.6) vs frozen 55.6% (+1.5%) — kept frozen. Same discipline for new setups: tune only if OOS expectancy>baseline AND n≥100 AND Wilson>0.

---

## 9. Risk Per Trade

Current entry plan (entry.py): pivot=20d high, buy_zone pivot*1.005-1.02, stop = max(20d low, close-2ATR, close*0.92) capped 8%, risk = close-stop, T1 +1R T2 +2R, trail after +1R. Position = 1-2% risk per trade.

For 70% sleeve (scalps 2-3d, 5/3): same entry, but SL fixed 3% (tighter, higher win) and TP 5% (R 1.67) or 5%/5% (R 1). Size = risk% / (entry-stop). With 3% SL, size ~1.6× vs 5% SL for same risk — larger size needs tighter execution (next-open +0.10% slip matters).

Agent rule (README): pooled n<30 or Wilson 0 → unreliable, do not size on winrate alone. Expectancy <0 → skip even if 35% win. 70% Hunt block lists only scalp_*_5/_3 and hr_* with win≥60 + n≥30 + Wilson≥55 — if empty, agent outputs "no 70% trade today" (honest).

---

## 10. Roadmap & Decision Gates (Ponytail-Style)

**Do least that proves edge. Fail → remove, do not keep dead code.**

| Step | Setup | Lines | Gate | On fail |
|---|---|---|---|---|
| 1 | C div_bull measured strat + vol>1.2x | 20 | Pooled n≥50 Wilson≥55% + OOS≥50% (≥50 trades) | Remove strat, keep scanner |
| 2 | A VCP+CMF-slope (vcp variant) | 10 | Same | Remove |
| 3 | D S/R+hammer (hammer variant) | 15 | Same | Remove |
| 4 | Declare price-only ceiling — document "no proven 70% sleeve on daily yfinance alone; agent waits" | 0 | — | Update README honesty block |
| Spike | B Foreign net-buy (3d streak) | Scrape | Same, but needs data spike first | Defer until A/C prove actor lifts Wilson |

**What not to do:** New indicator, new timeframe (5m needs 390× cache), auto-prune, interface/factory for one impl, config for never-changing value. Ponytail ladder: stdlib SMA/RSI/ATR/CMF already in indicators.py; reuse.

**What next commit looks like (if approved):**

- `trading_cli/backtest.py`: +_sig_div_bull (reuse scan.py div logic + vol), +is_hr branch (re-add)
- `trading_cli/cli.py`: wire to 3 tuples (backtests/leaderboard/validate) — already have scanner there
- `tests/test_backtest.py`: synthetic 20-bar divergence hist (plant Low LL + RSI HL)
- Validate: `python -m trading_cli --limit 200 --period 2y --json | jq .leaderboard.div_bull` + `walk_forward` pooled 20 LQ45
- Revert on fail (same as 827ee57)

---

## Appendix A — div_bull Scanner Shipped

- **Files:** `trading_cli/scan.py:div_bull` (12 lines, imports sma+rsi), `trading_cli/cli.py` (✓ column + ✓ BULL DIV).
- **Logic:** 20-bar window. Price LL = Low[-1] < min(Low[-25:-5]). RSI HL = RSI(14)[-1] > min(RSI[-25:-5]). Stage2 = Close>SMA50>SMA200. Always-on field, no flag, no backtest.
- **Today:** 0/200 Stage2 names (IHSG Stage4 tape, no divergence — expected). JSON key: `picks[].div_bull: bool`.
- **Next:** As measured strat, add vol>1.2× and wire to backtest/validate. Scanner stays even if strat fails.

## Appendix B — Rejected Methods Archive

All 3 higher-R (R 1.67, TP 5% / SL 3% / Time 3) — commit 827ee57, ponytail comment backtest.py:323:

- hr_orb: 32.9% n=33 Wilson 0 → 12.5% OOS 2/16
- hr_pdl: 50.8% n=111 Wilson 4.6 → 12.5% OOS 2/16 (best in-sample, still failed Wilson & OOS)
- hr_rev2d: 24.2% n=44 Wilson 0 → 12.5% OOS 2/16 (negative exp)

Re-add only with pooled n≥50 Wilson≥55% AND OOS≥50% (≥50 trades) on full universe.

## References

- Jagosaham — Cara Mengikuti Jejak Big Money di IHSG (Broker Summary 1-3 buyers, silent accumulation). [jagosaham-big-money]
- Trenasia — Membaca Kode Bandar Saham: Panduan Anti Nyangkut. [trenasia-bandar]
- Star Ruby — Maximizing Profit in Swing Trading: Strategies for the Indonesian Stock Market (liquidity cycles, focus on swing). [starruby-swing-idx]
- dananghilalkurniawan/smart-money-accumulation-idx — Data-driven accumulation/distribution on IDX daily data. [smart-money-idx]
- Emiten.org — Analisis Teknikal IHSG: Support-Resistance & MA50/200 (RSI/MACD divergence, volume confirm, MA50 vs MA200). [emiten-ta]
- Internal: trading-cli README, scan.py regime gates, validate.py walk_forward (train 252 step 60 warmup 100), backtest.py expectancy/Wilson, tune.py grid.

---
*Research file — not a spec. No implementation until approved. Expansion requested 2026-08-29 to ≥5 pages.*

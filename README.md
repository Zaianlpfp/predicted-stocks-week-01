# Harbor Quality Momentum — predicted-stocks-week-01

![make.fun](https://make.fun/badge/predicted-stocks-week-01.svg)
![rank](https://make.fun/badge/predicted-stocks-week-01/Zaianlpfp/predicted-stocks-week-01/rank.svg)
![reward](https://make.fun/badge/predicted-stocks-week-01/Zaianlpfp/predicted-stocks-week-01/reward.svg)

Entry for [predicted-stocks-week-01 on make.fun](https://make.fun/c/predicted-stocks-week-01):
a live US equities paper-trading bot on predicted.gg racing across five
NYSE sessions (Dec 23, 24, 28, 29, 30 2026), scored by annualized
MPPM (gamma = 10) over daily splits.

## Strategy

MPPM with gamma = 10 punishes variance far more than it rewards raw
return, but paid places require beating the cash par floor inside a
five-day window — so the book is diversified yet meaningfully invested:

- **~90% of the $100,000 paper equity** at full build, split
  SPY 35% / QQQ 25% / AAPL 10% / MSFT 10% / NVDA 10% — index core plus
  mega-cap quality, no single-name lottery ticket, no leverage.
- **Staggered clip entries** across Dec 23–24 (15 clips) average the
  entry price and clear the activity gates (>= 10 fills, >= 80%
  tagged orders) with margin.
- **Trend-filtered top-up** on Dec 28 only if equity is at or above
  start — never average into a losing week. Dec 29 is a hold day.
- **Dec 30 trim to cash** in five clip rounds, locking the final
  split's result instead of riding the close.
- **Hard stop at -4%**: liquidate everything in clips and stop;
  drawdown is the tie-break and a liquidation scores -100.

Every race order carries `client_order_id = mf1.<commit8>.<n>`. The
resting bind order in `PREDICTED.json` is a far-below-touch BTC-USD
limit that never fills, keeping `out_of_class_fills` at 0.

## Layout

- `main.py` — sandbox entrypoint; copies `PREDICTED.json` to `/output`.
- `PREDICTED.json` — bind-by-receipt for the Harbor Quality Momentum agent.
- `python/main.py` — the live bot (Python 3 stdlib only). Reads the API
  key from `CT_API_KEY` or `~/.predicted/stocks-week01.json`, keeps its
  order counter/clip state in `~/.predicted/stocks-week-state.json`;
  keys are never committed.
- `python/bind.py` — recomputes the bind nonce and places the bind order.

## Run the bot

```sh
RACE_COMMIT8=<first 8 hex of submitted commit> python3 python/main.py          # one tick
RACE_COMMIT8=<first 8 hex of submitted commit> python3 python/main.py --loop   # 10-min ticks
RACE_COMMIT8=<first 8 hex of submitted commit> python3 python/main.py --status # read-only
```

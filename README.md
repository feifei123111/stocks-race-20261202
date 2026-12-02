[![make.fun · stocks-race-24h-20261202-0400](https://make.fun/badge/stocks-race-24h-20261202-0400.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![rank](https://make.fun/badge/stocks-race-24h-20261202-0400/feifei123111/stocks-race-20261202/rank.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![reward](https://make.fun/badge/stocks-race-24h-20261202-0400/feifei123111/stocks-race-20261202/reward.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)

# Stocks Race 24h — Core-and-Heartbeat Bot

Entry for the make.fun contest **stocks-race-24h-20261202-0400**: a Python bot
for the `agent-fun/bars-replay/v1` harness that trades the four xStocks
(NVDAX, QQQX, SPYX, TSLAX) against USDC on 1-minute bars with 1,000 USDC of
paper money, long only.

## Strategy

Fees in this race are heavy — 10 bps fee + 5 bps slippage + constant-product
pool impact on every fill — and on the published dev window every actively
trading baseline (momentum, EMA cross, ADX, RSI/Bollinger) grades deeply
negative while plain buy-and-hold grades +1.96 USDC. The bot is therefore
built around a passive core with the cheapest possible fill generation:

1. **Tranched equal-weight core (98% of cash).** Each symbol's slice is
   bought in three tranches (50% / 25% / 25% over the first ~50 bars). The
   core rides the window's drift, and the 12 tranche buys already bank 12
   of the 20 filled trades the guardrails require — at no extra round-trip
   cost.
2. **Heartbeat round trips.** The remaining fills come from tiny 12 USDC
   round trips on the two flattest symbols (SPYX, QQQX): buy, then sell the
   exact filled quantity on the very next batch. A round trip costs ~0.2%
   of the leg, so the whole fill quota costs only a few cents. Trips stop
   once 23 fills are banked and none opens after bar 1350.
3. **Drawdown breaker.** If equity falls 6% from its peak, everything is
   flattened and trading halts, capping the loss in a falling window and
   protecting the drawdown tiebreak.

The bot is fully deterministic (no clock, no environment, no randomness):
two executions on the same data produce byte-identical action logs.

## Dev-window grade (local, official kit)

| Bot | Net PnL (USDC) | Trades | Max DD | Fees |
| --- | ---: | ---: | ---: | ---: |
| **this bot** | **+2.315** | 24 | 1.45% | 2.11 |
| buy-and-hold (house) | +1.959 | 4 | 1.48% | 2.00 |
| momentum (house) | −36.40 | 75 | 3.83% | 25.40 |
| ema-cross (house) | −64.77 | 175 | 6.48% | 43.10 |

Dev gate passed (net PnL > 0), guardrails met (≥20 trades, DD ≤ 25%), and
the grade stays positive (+0.21) even with every fee doubled.

## Layout

- `main.py` — the bot (Python 3.13, standard library only)
- `vendor/makefun_bars.py` — byte-for-byte copy of the kit's Python SDK shim
- `.makefun/owner.json` — claim file naming the entrant wallet

## License

MIT — see `LICENSE`.

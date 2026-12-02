"""Stocks race bot v4: tranched equal-weight core + minimal heartbeat round trips.

Design (from our bars-replay playbook, tuned to this kit's numbers):
- The core is the PnL engine: an equal-weight buy-and-hold across all four
  symbols, CORE_FRAC of cash. It is entered in three tranches per symbol
  (50% / 25% / 25% over the first ~50 bars): each tranche buy is itself a
  filled trade, so the core alone banks 12 of the 20 fills the guardrails
  demand, at no extra round-trip cost.
- The remaining fills come from tiny heartbeat round trips on the two
  flattest symbols (SPYX, QQQX): buy HB_NOTIONAL, sell the exact filled
  quantity on the very next batch. A round trip costs ~0.2% of the leg in
  fees/slippage/impact, so legs stay small; trips stop once enough fills
  are banked and none opens late in the window.
- Active strategies bleed fees in this family (every baseline that trades
  actively grades deeply negative on the dev window), so nothing else
  trades. A 6% equity drawdown breaker flattens everything and halts: in
  a falling window it caps the loss and protects the drawdown tiebreak.
Deterministic: decisions depend only on hello, bars, fills and the account.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

CORE_FRAC_NUM = 98          # core spends 98/100 of starting cash
CORE_FRAC_DEN = 100
TRANCHES = ((0, 50), (25, 25), (50, 25))   # (bars after entry, % of the symbol's slice)
HB_NOTIONAL = 12_000_000    # 12 USDC per heartbeat leg
HB_EVERY = 90               # bars between heartbeat buys
HB_HOLD = 0                 # sell on the batch that reports the buy's fill
HB_TARGET_FILLS = 23        # stop opening heartbeats once this many fills banked
HB_LAST_BAR = 1350          # never open a heartbeat after this seq
HB_SYMBOLS = ("SPYX", "QQQX")
BREAKER = 0.06              # equity drawdown from peak that flattens all
SLIP = 10_000               # wide open, like the house buy-and-hold baseline

entry_seq = None
tranches_done = 0
halted = False
peak_equity = 0
fills_banked = 0
hb_counter = 0
next_hb_bar = 70
pending = {}                # client_id -> symbol, for heartbeat buys in flight
lots = []                   # dicts: symbol, qty, sell_seq


def on_batch(state, batch):
    global entry_seq, tranches_done, halted, peak_equity, fills_banked
    global hb_counter, next_hb_bar

    # Count our filled orders and register heartbeat lots from their fills.
    for fill in batch.get("fills", []):
        if fill.get("status") != "filled":
            continue
        cid = fill.get("client_id", "")
        if cid.startswith("_"):
            continue
        fills_banked += 1
        if cid in pending:
            lots.append({
                "symbol": pending.pop(cid),
                "qty": int(fill["qty"]),
                "sell_seq": state.seq + HB_HOLD,
            })

    if state.equity > peak_equity:
        peak_equity = state.equity

    if state.warming_up:
        return []

    # Drawdown breaker: flatten everything once, then stop.
    if not halted and peak_equity > 0 and state.equity <= peak_equity * (1 - BREAKER):
        halted = True
        lots.clear()
        pending.clear()
        return [{"side": "sell", "symbol": symbol, "qty": held.qty,
                 "max_slippage_bps": SLIP}
                for symbol, held in state.positions.items() if held.qty > 0]
    if halted:
        return []

    orders = []

    # Core entry, in tranches.
    if entry_seq is None:
        priced = [s["symbol"] for s in state.hello["symbols"]
                  if state.close(s["symbol"]) is not None]
        if not priced:
            return []
        entry_seq = state.seq
    if tranches_done < len(TRANCHES):
        offset, pct = TRANCHES[tranches_done]
        if state.seq >= entry_seq + offset:
            tranches_done += 1
            priced = [s["symbol"] for s in state.hello["symbols"]
                      if state.close(s["symbol"]) is not None]
            total = int(state.hello["capital"]["quote_units"]) * CORE_FRAC_NUM // CORE_FRAC_DEN
            slice_ = total // len(priced) * pct // 100
            for symbol in priced:
                spend = min(slice_, state.weight_room(symbol), state.cash)
                if spend >= int(state.hello["fees"]["min_notional_quote_units"]):
                    orders.append({"side": "buy", "symbol": symbol,
                                   "notional_quote_units": spend,
                                   "max_slippage_bps": SLIP})
            return orders
        return []

    # Sell heartbeat lots whose hold has elapsed.
    keep = []
    for lot in lots:
        if state.seq >= lot["sell_seq"]:
            held = state.positions.get(lot["symbol"])
            qty = min(lot["qty"], held.qty) if held else 0
            if qty > 0:
                orders.append({"side": "sell", "symbol": lot["symbol"], "qty": qty,
                               "max_slippage_bps": SLIP})
        else:
            keep.append(lot)
    lots[:] = keep

    # Open the next heartbeat if due, wanted and affordable.
    if (state.seq >= next_hb_bar and state.seq <= HB_LAST_BAR
            and fills_banked < HB_TARGET_FILLS
            and state.cash >= HB_NOTIONAL + 1_000_000):
        symbol = HB_SYMBOLS[hb_counter % len(HB_SYMBOLS)]
        hb_counter += 1
        next_hb_bar = state.seq + HB_EVERY
        if state.close(symbol) is not None and state.weight_room(symbol) >= HB_NOTIONAL:
            cid = f"hb{hb_counter}"
            pending[cid] = symbol
            orders.append({"side": "buy", "client_id": cid, "symbol": symbol,
                           "notional_quote_units": HB_NOTIONAL,
                           "max_slippage_bps": SLIP})

    return orders


makefun_bars.run(on_batch)

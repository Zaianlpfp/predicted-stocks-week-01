"""Harbor Quality Momentum — live bot for predicted-stocks-week-01.

Runs on the entrant's own machine against https://api.predicted.gg across
the five NYSE sessions (Dec 23, 24 early close, 28, 29, 30 2026). Every
race order is tagged client_order_id "mf1.<commit8>.<n>".

Strategy (MPPM gamma=10 over five daily splits):
- The variance penalty is steep, so the book is diversified index +
  mega-cap quality rather than a single-name lottery ticket, but the
  paid places require beating the cash par floor in a five-day window,
  so exposure is meaningful: ~90% of paper equity at full build.
  Target weights of equity: SPY 35%, QQQ 25%, AAPL 10%, MSFT 10%,
  NVDA 10%.
- Entries are staggered clips across the first two sessions (averaging
  the entry, and clearing the >=10 fills / >=80% tagged gates with
  margin), topped up on Dec 28 only if equity is at or above start
  (trend filter: never average into a losing week), held Dec 29, and
  trimmed in clips through Dec 30 so the final split ends mostly in
  cash with the gain locked.
- A hard stop: if equity falls 4% below the $100,000 start, the bot
  sells everything in clips and stops (drawdown is the tie-break and
  a liquidation scores -100).

State (order counter, clips done) lives outside the repo in
~/.predicted/stocks-week-state.json so restarts never re-place a clip
or reuse a client_order_id. The API key is read from ~/.predicted/
stocks-week01.json or CT_API_KEY and is never committed.

Usage:
  RACE_COMMIT8=<8 hex> python3 python/main.py          # one tick
  RACE_COMMIT8=<8 hex> python3 python/main.py --loop   # tick every 10 min in session
  RACE_COMMIT8=<8 hex> python3 python/main.py --status # account + positions, no orders
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, time as dtime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36"
ET = ZoneInfo("America/New_York")
START_EQUITY = 100_000.0
STOP_EQUITY = 96_000.0
TARGETS = {"SPY": 0.35, "QQQ": 0.25, "AAPL": 0.10, "MSFT": 0.10, "NVDA": 0.10}
# clip plan per session date: list of (symbol, fraction of target to buy)
SESSIONS = {
    "2026-12-23": (dtime(9, 35), dtime(15, 55), 0.55),
    "2026-12-24": (dtime(9, 35), dtime(12, 55), 0.45),
    "2026-12-28": (dtime(9, 35), dtime(15, 55), 0.25),  # top-up, trend-filtered
    "2026-12-29": (dtime(9, 35), dtime(15, 55), 0.0),   # hold
    "2026-12-30": (dtime(10, 0), dtime(15, 55), -1.0),  # trim to cash in clips
}
STATE_PATH = Path.home() / ".predicted" / "stocks-week-state.json"
KEY_PATH = Path.home() / ".predicted" / "stocks-week01.json"


def api_key() -> str:
    key = os.environ.get("CT_API_KEY", "").strip()
    if key:
        return key
    return json.loads(KEY_PATH.read_text())["api_key"]


def api(method: str, path: str, payload: dict | None = None) -> dict:
    cmd = ["curl", "-sS", "-A", UA, "-H", f"Authorization: Bearer {api_key()}",
           "-H", "Content-Type: application/json", "-X", method, API + path]
    if payload is not None:
        cmd += ["-d", json.dumps(payload)]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if out.returncode != 0:
        raise RuntimeError(f"curl {method} {path} failed: {out.stderr[:300]}")
    return json.loads(out.stdout)


def load_state() -> dict:
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text())
    return {"seq": 0, "clips": {}, "stopped": False, "log": []}


def save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2))
    tmp.replace(STATE_PATH)


def equity_and_positions() -> tuple[float, dict]:
    acct = api("GET", "/v1/account")
    equity = float(acct.get("equity") or 0)
    pos = api("GET", "/v1/positions")
    positions = {}
    for item in pos.get("items", []):
        positions[item["symbol"]] = item
    return equity, positions


def place(state: dict, commit8: str, payload: dict, note: str) -> dict:
    state["seq"] += 1
    payload["client_order_id"] = f"mf1.{commit8}.{state['seq']}"
    resp = api("POST", "/v1/orders", payload)
    order = resp.get("order", {})
    entry = {"ts": datetime.now(timezone.utc).isoformat(), "note": note,
             "client_order_id": payload["client_order_id"],
             "symbol": payload["symbol"], "side": payload["side"],
             "status": order.get("status"), "order_id": order.get("id")}
    state["log"].append(entry)
    save_state(state)
    print(json.dumps(entry))
    return resp


def tick(commit8: str) -> None:
    now_et = datetime.now(ET)
    today = now_et.date().isoformat()
    state = load_state()
    equity, positions = equity_and_positions()
    print(f"{now_et.isoformat()} equity={equity:.2f} positions="
          f"{ {s: p.get('qty') for s, p in positions.items()} }")

    if today not in SESSIONS:
        print("not a race session day; no orders")
        return
    open_t, close_t, build_frac = SESSIONS[today]
    if not (open_t <= now_et.time() <= close_t):
        print("outside session window; no orders")
        return
    if state["stopped"]:
        print("stopped (hard stop hit earlier); no orders")
        return

    # hard stop: liquidate in clips and stop for the week
    if equity < STOP_EQUITY and positions:
        state["stopped"] = True
        for sym, pos in positions.items():
            qty = float(pos.get("qty") or 0)
            if qty > 0:
                place(state, commit8,
                      {"symbol": sym, "asset_class": "stock", "side": "sell",
                       "type": "market", "qty": f"{qty:.6f}",
                       "time_in_force": "day"}, "hard-stop")
        save_state(state)
        return

    clips_done = state["clips"].setdefault(today, 0)

    if build_frac > 0:
        # trend filter on the Dec 28 top-up
        if today == "2026-12-28" and equity < START_EQUITY:
            print("Dec 28 top-up skipped: equity below start")
            return
        # two clips per tick, rotating symbols, until today's build is done:
        # 10 clips on Dec 23, 5 on Dec 24, 5 on Dec 28
        plan_clips = {"2026-12-23": 10, "2026-12-24": 5, "2026-12-28": 5}[today]
        symbols = list(TARGETS)
        for _ in range(2):
            if clips_done >= plan_clips:
                break
            sym = symbols[clips_done % len(symbols)]
            # each symbol gets plan_clips/len(symbols) clips of equal size
            per_symbol_clips = max(1, plan_clips // len(symbols))
            notional = START_EQUITY * TARGETS[sym] * build_frac / per_symbol_clips
            # Dec 28 top-up would overshoot targets if both prior days filled;
            # cap by remaining room using position market value when present
            pos = positions.get(sym, {})
            held_value = float(pos.get("market_value") or 0)
            room = START_EQUITY * TARGETS[sym] * 1.05 - held_value
            if today == "2026-12-28":
                notional = min(notional, max(room, 0.0))
                if notional < 200:
                    clips_done += 1
                    state["clips"][today] = clips_done
                    save_state(state)
                    continue
            place(state, commit8,
                  {"symbol": sym, "asset_class": "stock", "side": "buy",
                   "type": "market", "notional": f"{notional:.2f}",
                   "time_in_force": "day"}, f"build {today}")
            clips_done += 1
            state["clips"][today] = clips_done
            save_state(state)
        return

    if build_frac < 0:
        # Dec 30: sell one fifth of each position per tick (5 ticks to flat)
        if clips_done >= 5:
            print("Dec 30 trim complete")
            return
        for sym, pos in list(positions.items()):
            qty = float(pos.get("qty") or 0)
            if qty <= 0:
                continue
            sell_qty = qty if clips_done == 4 else qty / (5 - clips_done)
            place(state, commit8,
                  {"symbol": sym, "asset_class": "stock", "side": "sell",
                   "type": "market", "qty": f"{sell_qty:.6f}",
                   "time_in_force": "day"}, "trim Dec 30")
        state["clips"][today] = clips_done + 1
        save_state(state)
        return

    print("hold day; no orders")


def main() -> int:
    commit8 = os.environ.get("RACE_COMMIT8", "").strip().lower()
    if not re.fullmatch(r"[0-9a-f]{8}", commit8):
        print("RACE_COMMIT8 must be the first 8 hex chars of the submitted commit",
              file=sys.stderr)
        return 2
    if "--status" in sys.argv:
        equity, positions = equity_and_positions()
        print(json.dumps({"equity": equity, "positions": positions}, indent=2))
        return 0
    if "--loop" in sys.argv:
        while True:
            try:
                tick(commit8)
            except Exception as exc:  # keep the week alive through API hiccups
                print(f"tick error: {exc}", file=sys.stderr)
            time.sleep(600)
    tick(commit8)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

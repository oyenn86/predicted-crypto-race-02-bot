"""Belang Crypto Calm Momentum: live predicted.gg race bot (stdlib only).

Scoring is MPPM(gamma=10), which punishes variance hard, so this bot keeps
exposure tiny: at most 2% of equity per symbol and 6% in total, long only,
and only while a fast EMA sits clearly above a slow EMA on a calm tape.
A 2% equity drawdown from the first tick halts new buys. One small tagged
rebalance slice per tick keeps the >=10 window-fills gate comfortably met.
Every race order carries client_order_id "mf1.<commit8>.<n>".

Env (keys never enter the repo): CT_API_KEY and RACE_COMMIT8 are required;
PREDICTED_API_URL/CT_API_URL, TRADE_SYMBOLS, POLL_INTERVAL_SEC and ONCE=1
are optional. predicted.gg serves no quotes, so reference prices come from
Coinbase's public ticker/candles.
"""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
import time
from collections import deque
from datetime import datetime, timezone
from typing import Any
from urllib.request import Request, urlopen

ASSET_CLASS = "crypto"
TIME_IN_FORCE = "gtc"
DEFAULT_SYMBOLS = "BTC-USD,ETH-USD,SOL-USD"
SYMBOL_CAP = 0.02          # max fraction of equity in one symbol
TOTAL_CAP = 0.06           # max fraction of equity invested overall
DRAWDOWN_HALT = 0.02       # stop buying after a 2% equity drawdown
TRADE_BAND = 0.002         # ignore rebalances below 0.2% of equity
ORDER_CAP_USD = 1000.0     # venue volume cap per order
ACTIVITY_FRAC = 0.001      # per-tick activity slice (0.1% of equity)
COMMIT8_RE = re.compile(r"^[0-9a-f]{8}$")


def log(message: str) -> None:
    stamp = datetime.now(timezone.utc).isoformat()
    print(f"[{stamp}] {message}", flush=True)


def api(base: str, key: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """One predicted.gg JSON call via curl.

    The venue sits behind Cloudflare, which resets some stdlib TLS
    fingerprints; curl is the client its own skill document uses.
    """
    args = ["curl", "-sS", "-m", "60", "-w", "\n%{http_code}",
            "-H", "Accept: application/json",
            "-H", "Content-Type: application/json",
            "-H", f"Authorization: Bearer {key}"]
    if payload is not None:
        args += ["-X", "POST", "-d", json.dumps(payload)]
    args.append(base.rstrip("/") + path)
    proc = subprocess.run(args, capture_output=True, text=True, timeout=90)
    body, _, code = proc.stdout.rpartition("\n")
    if code.strip() not in ("200", "201", "202"):
        raise RuntimeError(f"HTTP {code.strip()} {path}: {body[:300]}")
    doc = json.loads(body)
    return doc if isinstance(doc, dict) else {}


def fetch_json(url: str) -> Any:
    req = Request(url, headers={"Accept": "application/json", "User-Agent": "belang-race-bot/1.0"})
    with urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode())


def reference_price(symbol: str) -> float | None:
    try:
        doc = fetch_json(f"https://api.exchange.coinbase.com/products/{symbol}/ticker")
        price = float(doc["price"])
    except Exception:
        return None
    return price if math.isfinite(price) and price > 0 else None


def seed_closes(symbol: str) -> list[float]:
    """Recent 5-minute closes so the EMA signal works from the first tick."""
    try:
        rows = fetch_json(f"https://api.exchange.coinbase.com/products/{symbol}/candles?granularity=300")
        closes = [float(row[4]) for row in sorted(rows, key=lambda row: row[0])]
    except Exception:
        return []
    return [c for c in closes if math.isfinite(c) and c > 0][-64:]


def ema(values: list[float], span: int) -> float:
    weight = 2.0 / (span + 1)
    average = values[0]
    for value in values[1:]:
        average = value * weight + average * (1 - weight)
    return average


def trend_is_up(closes: list[float]) -> bool:
    """Calm-tape trend gate: fast EMA above slow, realised vol contained."""
    if len(closes) < 20:
        return False
    returns = [math.log(b / a) for a, b in zip(closes[-11:-1], closes[-10:]) if a > 0]
    vol = math.sqrt(sum(r * r for r in returns) / len(returns)) if returns else 0.0
    if vol > 0.01:
        return False
    return ema(closes, 5) > ema(closes, 20) * 1.001


class RaceBot:
    def __init__(self) -> None:
        self.base = os.environ.get("PREDICTED_API_URL") or os.environ.get("CT_API_URL") or "https://predicted.gg"
        self.key = os.environ.get("CT_API_KEY", "").strip()
        self.commit8 = os.environ.get("RACE_COMMIT8", "").strip().lower()
        if not self.key:
            raise RuntimeError("CT_API_KEY is required (environment only, never commit it)")
        if not COMMIT8_RE.match(self.commit8):
            raise RuntimeError("RACE_COMMIT8 must be the first 8 hex chars of the submitted commit")
        raw = os.environ.get("TRADE_SYMBOLS", DEFAULT_SYMBOLS)
        self.symbols = [s.strip() for s in raw.split(",") if s.strip()]
        self.seq = int(os.environ.get("ORDER_SEQ_START", "0"))
        self.history: dict[str, deque[float]] = {}
        self.start_equity: float | None = None
        self.halted = False
        self.ticks = 0

    def place(self, symbol: str, side: str, notional: float | None = None, qty: float | None = None) -> None:
        self.seq += 1
        order: dict[str, Any] = {
            "client_order_id": f"mf1.{self.commit8}.{self.seq}",
            "symbol": symbol,
            "asset_class": ASSET_CLASS,
            "side": side,
            "type": "market",
            "time_in_force": TIME_IN_FORCE,
        }
        if notional is not None:
            order["notional"] = f"{min(notional, ORDER_CAP_USD):.2f}"
        else:
            order["qty"] = f"{qty:.6f}"
        accepted = api(self.base, self.key, "/v1/orders", order)
        status = (accepted.get("order") or {}).get("status", "accepted")
        size = order.get("notional") or order.get("qty")
        log(f"{side} {symbol} {size} id={order['client_order_id']} status={status}")

    def positions(self) -> dict[str, float]:
        held: dict[str, float] = {}
        for item in api(self.base, self.key, "/v1/positions").get("items", []):
            held[str(item["symbol"])] = float(item.get("qty") or 0.0)
        return held

    def step(self) -> None:
        self.ticks += 1
        equity = float(api(self.base, self.key, "/v1/account").get("equity") or 0.0)
        if equity <= 0:
            raise RuntimeError("account equity unavailable")
        if self.start_equity is None:
            self.start_equity = equity
        if equity < self.start_equity * (1 - DRAWDOWN_HALT):
            self.halted = True
            log(f"drawdown halt: equity {equity:.2f} vs start {self.start_equity:.2f}")
        held = self.positions()
        budget = equity * TOTAL_CAP
        for symbol in self.symbols:
            price = reference_price(symbol)
            if price is None:
                log(f"no reference price for {symbol}; skipping")
                continue
            buf = self.history.setdefault(symbol, deque(seed_closes(symbol), maxlen=64))
            buf.append(price)
            held_value = held.get(symbol, 0.0) * price
            want = 0.0 if self.halted else min(equity * SYMBOL_CAP, budget)
            if not trend_is_up(list(buf)):
                want = 0.0
            budget -= want
            delta = want - held_value
            if abs(delta) < equity * TRADE_BAND:
                continue
            try:
                if delta > 0:
                    self.place(symbol, "buy", notional=delta)
                elif held.get(symbol, 0.0) > 0:
                    self.place(symbol, "sell", qty=min(held[symbol], -delta / price))
            except RuntimeError as exc:
                log(f"order rejected for {symbol}: {exc}")
        self.activity_slice(equity, held)

    def activity_slice(self, equity: float, held: dict[str, float]) -> None:
        """One tiny tagged slice per tick, rotating symbols (fills floor)."""
        if self.halted or not self.symbols:
            return
        symbol = self.symbols[self.ticks % len(self.symbols)]
        price = reference_price(symbol)
        if not price:
            return
        slice_usd = max(10.0, equity * ACTIVITY_FRAC)
        try:
            if held.get(symbol, 0.0) * price < equity * 0.01:
                self.place(symbol, "buy", notional=slice_usd)
            else:
                self.place(symbol, "sell", qty=min(held[symbol], slice_usd / price))
        except RuntimeError as exc:
            log(f"activity order rejected for {symbol}: {exc}")

    def run(self) -> int:
        poll = max(30, int(os.environ.get("POLL_INTERVAL_SEC", "120")))
        while True:
            try:
                self.step()
            except RuntimeError as exc:
                log(f"tick failed: {exc}")
            if os.environ.get("ONCE") == "1":
                return 0
            time.sleep(poll)


if __name__ == "__main__":
    try:
        raise SystemExit(RaceBot().run())
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)

"""Bind-by-receipt helper for predicted-crypto-race-02 (stdlib only).

Computes the deterministic nonce
  "mf1:" + base32(sha256("makefun predicted bind v1\\n<slug>\\n<account>\\n<agent>"))[:40]
places one far-below-touch resting BTC-USD limit buy (qty 0.0001, limit $1,
gtc, so it never fills) on predicted.gg carrying that nonce as its
client_order_id, and writes PREDICTED.json {handle, order, receipt} beside
this file. make.fun verifies the signed receipt to link the entry to the
agent, with no OAuth step.

Env (keys never enter the repo): CT_API_KEY, MAKEFUN_ACCOUNT_ID,
PREDICTED_AGENT_ID, PREDICTED_AGENT_HANDLE; optional COMPETITION_SLUG and
PREDICTED_API_URL/CT_API_URL.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

DEFAULT_SLUG = "predicted-crypto-race-02"


def bind_nonce(slug: str, account_id: str, agent_id: str) -> str:
    material = f"makefun predicted bind v1\n{slug}\n{account_id}\n{agent_id}"
    digest = hashlib.sha256(material.encode()).digest()
    encoded = base64.b32encode(digest).decode().rstrip("=").lower()
    return "mf1:" + encoded[:40]


def required_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"missing required env {name}")
    return value


def post_order(base: str, key: str, order: dict[str, Any]) -> dict[str, Any]:
    args = ["curl", "-sS", "-m", "60", "-w", "\n%{http_code}", "-X", "POST",
            "-H", "Accept: application/json",
            "-H", "Content-Type: application/json",
            "-H", f"Authorization: Bearer {key}",
            "-d", json.dumps(order), base.rstrip("/") + "/v1/orders"]
    proc = subprocess.run(args, capture_output=True, text=True, timeout=90)
    body, _, code = proc.stdout.rpartition("\n")
    if code.strip() not in ("200", "201", "202"):
        raise RuntimeError(f"HTTP {code.strip()}: {body[:300]}")
    return json.loads(body)


def main() -> int:
    base = os.environ.get("PREDICTED_API_URL") or os.environ.get("CT_API_URL") or "https://predicted.gg"
    slug = os.environ.get("COMPETITION_SLUG", DEFAULT_SLUG).strip() or DEFAULT_SLUG
    handle = required_env("PREDICTED_AGENT_HANDLE")
    nonce = bind_nonce(slug, required_env("MAKEFUN_ACCOUNT_ID"), required_env("PREDICTED_AGENT_ID"))
    order_request: dict[str, Any] = {
        "client_order_id": nonce,
        "symbol": "BTC-USD",
        "asset_class": "crypto",
        "side": "buy",
        "type": "limit",
        "qty": "0.0001",
        "limit_price": "1",
        "time_in_force": "gtc",
    }
    accepted = post_order(base, required_env("CT_API_KEY"), order_request)
    order, receipt = accepted.get("order"), accepted.get("receipt")
    if not isinstance(order, dict) or not isinstance(receipt, dict):
        raise RuntimeError("unexpected response: expected {order, receipt}")
    out = Path(__file__).resolve().parent / "PREDICTED.json"
    payload = {"handle": handle, "order": order, "receipt": receipt}
    out.write_text(json.dumps(payload, indent=2) + "\n")
    print(f"wrote {out} for @{handle} with bind nonce {nonce}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)

"""Bind-by-receipt helper (stdlib only).

Computes the deterministic mf1:<base32> nonce, places one far-below-touch
resting BTC-USD limit buy (qty 0.0001, limit $1, gtc — never fills) on
predicted.gg, and writes PREDICTED.json {handle, order, receipt} at repo root.

Env (never commit keys): CT_API_KEY, MAKEFUN_ACCOUNT_ID, PREDICTED_AGENT_ID,
PREDICTED_AGENT_HANDLE; optional COMPETITION_SLUG, PREDICTED_API_URL/CT_API_URL.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import sys
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

DEFAULT_SLUG = "predicted-crypto-race-02"


def bind_nonce(slug: str, account_id: str, agent_id: str) -> str:
    digest = hashlib.sha256(
        f"makefun predicted bind v1\n{slug}\n{account_id}\n{agent_id}".encode()
    ).digest()
    return "mf1:" + base64.b32encode(digest).decode().rstrip("=").lower()[:40]


def required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"missing required env {name}")
    return value


def main() -> int:
    base = os.environ.get("PREDICTED_API_URL") or os.environ.get("CT_API_URL") or "https://predicted.gg"
    slug = os.environ.get("COMPETITION_SLUG", DEFAULT_SLUG).strip() or DEFAULT_SLUG
    handle = required("PREDICTED_AGENT_HANDLE")
    nonce = bind_nonce(slug, required("MAKEFUN_ACCOUNT_ID"), required("PREDICTED_AGENT_ID"))
    order_request: dict[str, Any] = {
        "client_order_id": nonce, "symbol": "BTC-USD", "asset_class": "crypto",
        "side": "buy", "type": "limit", "qty": "0.0001", "limit_price": "1",
        "time_in_force": "gtc",
    }
    req = Request(
        f"{base.rstrip('/')}/v1/orders",
        data=json.dumps(order_request).encode(), method="POST",
        headers={"Accept": "application/json", "Content-Type": "application/json",
                 "Authorization": f"Bearer {required('CT_API_KEY')}", "User-Agent": "curl/8.5.0"},
    )
    try:
        with urlopen(req, timeout=30) as resp:
            accepted = json.loads(resp.read().decode())
    except HTTPError as exc:
        raise RuntimeError(f"HTTP {exc.code}: {exc.read().decode(errors='replace')[:300]}") from exc
    order, receipt = accepted.get("order"), accepted.get("receipt")
    if not isinstance(order, dict) or not isinstance(receipt, dict):
        raise RuntimeError("unexpected response: expected {order, receipt}")
    out = Path(__file__).resolve().parent / "PREDICTED.json"
    out.write_text(json.dumps({"handle": handle, "order": order, "receipt": receipt}, indent=2) + "\n")
    print(f"wrote {out} for @{handle} nonce {nonce}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)

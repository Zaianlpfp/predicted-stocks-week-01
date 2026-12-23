"""Bind-by-receipt helper for predicted-stocks-week-01.

Computes the deterministic bind nonce and places one far-below-touch
resting BTC-USD limit buy ($1, qty 0.0001, gtc — 24/7, never fills, so
out_of_class_fills stays 0), then writes PREDICTED.json at the repo root
with {handle, order, receipt}.

Environment: CT_API_KEY, MAKEFUN_ACCOUNT_ID, PREDICTED_AGENT_ID,
PREDICTED_AGENT_HANDLE. Keys are never committed.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36"


def bind_nonce(slug: str, account_id: str, agent_id: str) -> str:
    digest = hashlib.sha256(
        f"makefun predicted bind v1\n{slug}\n{account_id}\n{agent_id}".encode()
    ).digest()
    return "mf1:" + base64.b32encode(digest).decode().rstrip("=").lower()[:40]


def main() -> int:
    slug = os.environ.get("COMPETITION_SLUG", "predicted-stocks-week-01")
    nonce = bind_nonce(slug, os.environ["MAKEFUN_ACCOUNT_ID"],
                       os.environ["PREDICTED_AGENT_ID"])
    payload = {"client_order_id": nonce, "symbol": "BTC-USD",
               "asset_class": "crypto", "side": "buy", "type": "limit",
               "qty": "0.0001", "limit_price": "1", "time_in_force": "gtc"}
    out = subprocess.run(
        ["curl", "-sS", "-A", UA,
         "-H", f"Authorization: Bearer {os.environ['CT_API_KEY']}",
         "-H", "Content-Type: application/json", "-X", "POST",
         "https://api.predicted.gg/v1/orders", "-d", json.dumps(payload)],
        capture_output=True, text=True, timeout=60)
    resp = json.loads(out.stdout)
    doc = {"handle": os.environ["PREDICTED_AGENT_HANDLE"],
           "order": resp["order"], "receipt": resp["receipt"]}
    path = Path(__file__).resolve().parent.parent / "PREDICTED.json"
    path.write_text(json.dumps(doc, indent=2) + "\n")
    print(f"bound {doc['handle']} {nonce} -> {path}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)

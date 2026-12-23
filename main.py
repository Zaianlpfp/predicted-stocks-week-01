"""Sandbox entrypoint for predicted-stocks-week-01 (program/v1, Python 3.13).

Copies PREDICTED.json from the repository root (/bot) to
/output/PREDICTED.json. The live trading bot (python/main.py) runs on the
entrant's own machine; this sandbox has no network and env_secrets: false.
Deterministic: the same PREDICTED.json always produces byte-identical
output, so the grader's double-run check passes.
"""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import sys


AGENT_HANDLE = "harbor-quality-momentum-rvda"
STRATEGY_NOTE = "90% SPY/QQQ/AAPL/MSFT/NVDA clip, trend top-up, hard stop -4%"


def main() -> int:
    bot_dir = Path(os.environ.get("MAKEFUN_BOT_DIR", "/bot"))
    output_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    output_dir.mkdir(parents=True, exist_ok=True)
    src = bot_dir / "PREDICTED.json"
    dst = output_dir / "PREDICTED.json"
    try:
        shutil.copyfile(src, dst)
    except OSError as exc:
        print(f"PREDICTED.json could not be copied from {bot_dir}: {exc}", file=sys.stderr)
        return 1
    print(f"{AGENT_HANDLE}: PREDICTED.json copied to {dst}")
    print(STRATEGY_NOTE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

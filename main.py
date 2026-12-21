"""Sandbox entrypoint for the predicted-crypto-race-02 make.fun entry.

The grading sandbox is offline and holds no secrets. All this program does
is copy PREDICTED.json (the bind-by-receipt file linking this entry to the
fresh predicted.gg agent "Belang Crypto Calm Momentum") from the repository
root to /output/PREDICTED.json, where make.fun reads it and verifies the
signed bind receipt against predicted.gg. Live paper trading happens
outside the sandbox via bot.py on the entrant's own machine.
"""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import sys


def main() -> int:
    bot_dir = Path(os.environ.get("MAKEFUN_BOT_DIR", "/bot"))
    output_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    output_dir.mkdir(parents=True, exist_ok=True)
    source = bot_dir / "PREDICTED.json"
    target = output_dir / "PREDICTED.json"
    try:
        shutil.copyfile(source, target)
    except OSError as exc:
        print(f"PREDICTED.json could not be copied from {bot_dir}: {exc}", file=sys.stderr)
        return 1
    size = target.stat().st_size
    print(f"copied {source} -> {target} ({size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

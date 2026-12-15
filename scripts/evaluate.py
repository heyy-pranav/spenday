"""CLI script: run complete offline evaluation and generate results/ artifacts."""

from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ai.evaluate import run_all_evaluations


def main() -> int:
    out = run_all_evaluations()
    print(json.dumps({"status": "ok", "hybrid": out["metrics"]["anomaly_detection"]["overall_hybrid"], "feedback": out["feedback_experiment"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

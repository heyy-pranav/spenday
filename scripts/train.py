"""CLI script: train all Spendora AI models and store artifacts in MongoDB model_registry."""

from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ai.repo import AIRepository
from ai.service import train_user_models


def main() -> int:
    repo = AIRepository.from_env()
    res = train_user_models(repo, user_id="global")
    print(json.dumps(res, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

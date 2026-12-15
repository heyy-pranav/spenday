# Project State (`docs/STATE.md`)

- **Current Phase:** COMPLETE — All 20 acceptance checks (`REQ-01`–`REQ-20`) passed (`python scripts/verify.py` exited `0`).
- **Pre-AI Snapshot:** Git commit `53090f6` (`pre-ai snapshot`), tag `before-ai`
- **Baseline:** `docs/baseline.json` (`24` expenses, total `INR 31,240`, hash `93451f54a4923950dfc23fb65f8d9492cd7f95e848cadf73147c9969ae5e32aa` — verified unchanged)
- **Active Local Servers:**
  - Backend + Production SPA: `http://127.0.0.1:3000` (Express + FastAPI `/api/ai` sidecar on `127.0.0.1:8001` + `frontend/dist`)
  - Frontend Dev: `http://localhost:5173`
- **Trained Artifacts:** `anomaly_if` and `categorizer_tfidf_lr` stored in MongoDB `model_registry` (`global` scope)
- **Verification Results:**
  - `python scripts/verify.py` -> 20/20 PASS (exit `0`)
  - `python -m pytest backend/tests/ai -v` -> 15/15 PASS
  - `python scripts/ui_lint.py` -> PASS
  - `cd frontend && npm test` -> 6/7 PASS (1 pre-existing failure in `tests/wallet.test.jsx` from pre-AI commit `53090f6`)

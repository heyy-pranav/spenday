# Devlog 001 — Phase 0 Audit

**Date:** 2026-12-15

## What Was Done
1. Inspected repository structure, `git status`, `backend/server.js`, `frontend/src/`, `e2e/`, and `frontend/tests/`.
2. Committed existing working-tree changes as `pre-ai snapshot` (`53090f6`) and tagged `before-ai`.
3. Discovered actual stack:
   - Backend is **Node.js 22 + Express 5 + MongoDB Atlas** (`expenseTrackerDB`), NOT FastAPI/PostgreSQL.
   - Frontend is **React 18 (JSX) + Vite 5 + vanilla CSS + inline SVG charts**, built into `frontend/dist` and served same-origin by `backend/server.js`.
   - Python `3.13.3` with `scikit-learn 1.6.0`, `pandas 2.2.3`, `numpy 2.4.2`, `scipy 1.14.1`, `statsmodels 0.14.4`, `pydantic 2.10.3`, `joblib 1.4.2` is available locally.
4. Verified live deployment at `https://expense-tracker-backend-hk6r.onrender.com/`:
   - Observed Render free-tier cold start on initial `GET /` (15s timeout), followed by `200 OK` serving Vite React bundle (`<title>Expense Tracker Dashboard</title>`), `/api/auth/me`, `/api/categories`, and `/api/expenses` (24 records).
5. Captured MongoDB baseline into `docs/baseline.json` (`24` expenses, total `31240` INR, SHA-256 `93451f54a4923950dfc23fb65f8d9492cd7f95e848cadf73147c9969ae5e32aa`).
6. Captured 16 before-screenshots across all 8 routes (desktop `1440x900` & mobile `390x844`) into `docs/ui/before/`.
7. Ran existing Vitest suite (`frontend`): 6/7 passing, 1 pre-existing failure in `tests/wallet.test.jsx` (`WalletBifold` card order change in `53090f6`).

## Open Questions for User (Phase 0)
- User scoping: multi-user capable (default, every new table carries `user_id`) vs single-user demo? (Note: `users` collection and session cookies exist, while existing 24 `expenses` have no `userId`.)
- Preferred LLM provider & model (`LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY` — Anthropic, OpenAI, DeepSeek, or Gemini).
- Production DB confirmation: current live app uses MongoDB Atlas (`MONGODB_URI`), NOT PostgreSQL on Render. Confirm keeping MongoDB Atlas (`MONGODB_URI`) or migrating.

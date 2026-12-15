# Architectural & Engineering Decisions (`docs/DECISIONS.md`)

## ADR-001: Express + Python FastAPI Sidecar Architecture (Actual Stack Compatibility)
- **Context:** The existing Spendora codebase (`backend/server.js`) is Node.js 22 + Express 5 + MongoDB Atlas (`expenseTrackerDB`), serving the built React 18 Vite SPA (`frontend/dist`) on a single Render web service. The target specification requests an `ai/` Python ML/FastAPI package mounted under `/api/ai`.
- **Decision:** Keep `backend/server.js` as the primary HTTP entrypoint on `PORT` (preserving every existing route, cookie, WebAuthn/OAuth2 flow, and response shape). Implement the complete `backend/ai/` package in Python 3.13 + FastAPI + scikit-learn/scipy/statsmodels/pandas/numpy. Express spawns the FastAPI/Uvicorn worker on `127.0.0.1:8001` asynchronously after binding `PORT` and proxies `/api/ai/*` requests to it (injecting the verified `X-Spendora-User-Id` and `X-Spendora-Role` headers derived from the authenticated Express session, stripped of any spoofed client headers).
- **Alternatives Considered:** Rewriting the whole backend in FastAPI (rejected: violates "do not rewrite or restart, keep existing routes untouched"), or implementing ML in Node.js (rejected: lacks `scikit-learn`, `scipy.stats.ks_2samp`, `statsmodels`, and `joblib`).
- **Consequences:** Single-service Render hosting remains intact (`Dockerfile` / multi-runtime build installs Node 22 + Python 3.13). Render port health check succeeds immediately on startup even while the Python worker initializes lazily.

## ADR-002: Database & Multi-User Scoping (MongoDB Atlas)
- **Context:** Production runs on MongoDB Atlas (`MONGODB_URI`, confirmed by user). Existing `expenses` rows (24 records) have no `user_id` field, while `users` and `spendora_session` cookies exist.
- **Decision:** Keep MongoDB Atlas (`MONGODB_URI`) as the primary database. Add versioned, checksummed, idempotent Python/Mongo schema migrations in `backend/ai/schema/` creating collections (`transactions_ai`, `injection_runs`, `anomaly_alerts`, `budgets`, `forecasts`, `health_scores`, `goals`, `ai_messages`, `model_registry`, `ai_migrations`, `ai_feedback`, `sessions`) with unique/compound indexes, JSON Schema `$jsonSchema` validators (CHECK-equivalent constraints in MongoDB), and explicit `user_id` on every AI collection.
- **Scoping Rule:** Authenticated users are scoped by `session.user.id`. Unauthenticated guest mode uses `user_id = "guest"`. Existing 24 legacy `expenses` (which lack `user_id`) are readable by `"guest"` / legacy view and excluded from private authenticated users' personal isolation tests unless owned (`user_id` matches). Synthetic rows ALWAYS have `is_synthetic: 1` and `injection_run_id` and are excluded from all real `server.js` queries (`{ is_synthetic: { $ne: 1 } }`).

## ADR-003: Model Artifact Storage on Render Ephemeral Disk
- **Context:** Render free-tier disks are ephemeral and wiped on every redeploy; free tier also enforces strict startup health-check timeouts and 512 MB RAM.
- **Decision:** Store serialized `joblib` model blobs (`bytes` via BSON `Binary`) directly in the MongoDB `model_registry` collection, keyed by `(name, version, train_data_hash)` alongside `metrics_json`, `params_json`, and `trained_at`. Models are loaded lazily on first AI call and cached in process memory. Zero training runs at import time or inside synchronous request paths; retraining runs in a background task (`POST /api/ai/models/retrain`). `scikit-learn==1.6.0` is pinned in `backend/requirements.txt`.

## ADR-004: Permutation-Based Feature Attribution Fallback (No `shap` Native Dependency)
- **Context:** `shap` requires `numba`/`llvmlite` C++ toolchains that frequently fail or bloat RAM (>512 MB) on Python 3.13 + Render free tier.
- **Decision:** Compute exact per-transaction feature contributions for IsolationForest alerts via deterministic local baseline perturbation (evaluating score delta when replacing each scaled feature with the normal-training median, yielding exact directional contribution to anomaly score) alongside human-readable rule explanations. Documented as our Render-safe attribution method.

## ADR-005: LLM Client with Deterministic Template Fallback
- **Context:** User selected deterministic template fallback (`LLM_API_KEY` unset for now), while requiring provider-agnostic support (`LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY` for Gemini, OpenAI, Anthropic, or DeepSeek).
- **Decision:** Implement `ai/llm.py` using `httpx` with strict 15s timeout, max 2 retries, temperature `<= 0.3`, response cache keyed by SHA-256 of the facts payload, JSON schema validation `{title, body, tone}`, number/date grounding verifier, and prompt-injection neutralization. Whenever `LLM_API_KEY` is unset or validation fails, deterministically render `source="template"` from the exact same facts payload.

## ADR-006: Pre-existing `tests/wallet.test.jsx` Failure Preservation
- **Context:** Audit at `pre-ai snapshot` (`53090f6`) found `frontend/tests/wallet.test.jsx` failing 1 of 2 tests (`expected '9012 4432 8810' to match /5524/`) due to pre-existing `WalletBifold.jsx` card stack ordering.
- **Decision:** Per rule "Never weaken, skip or delete a test to make it pass", preserve `wallet.test.jsx` untouched and report it separately in audit/regression notes; ensure all existing non-wallet tests and all new AI & regression tests pass 100%.

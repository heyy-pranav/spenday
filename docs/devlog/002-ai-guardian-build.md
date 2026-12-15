# Devlog 002 — AI Personal Finance Guardian Implementation & Verification

**Date:** 2026-12-15

## What Was Built
1. **Database & Migrations (`backend/ai/schema/`, `backend/ai/repo.py`):**
   - Created checksummed migration `001_ai_collections.json` and `migrator.py` managing `transactions_ai`, `injection_runs`, `anomaly_alerts`, `budgets`, `forecasts`, `health_scores`, `goals`, `ai_messages`, `model_registry`, and `ai_feedback` with `$jsonSchema` validators and indexes.
   - Built `AIRepository` with strictly parameterized queries, whitelisted sort fields, user_id scoping, and transactional synthetic purge.
2. **ML & Synthetic Engine (`backend/ai/synth/`, `features.py`, `categorize.py`, `anomaly.py`, `forecast.py`, `registry.py`):**
   - Implemented deterministic persona generator (`early_career`, `student`, `freelancer`) and attack-style `I1`–`I9` injectors.
   - Implemented strictly causal feature pipeline, TF-IDF + LogisticRegression categorizer with user overrides, normal-only IsolationForest + personal robust z-scores + `R1`–`R8` rules + perturbation explainability + feedback reranker + KS drift check, and data-size aware forecaster (`p10`/`p50`/`p90`).
   - Persisted serialized `joblib` bundles in MongoDB `model_registry` (ephemeral-disk safe).
3. **Deterministic Advisors & Grounded GenAI (`budget.py`, `health.py`, `goals.py`, `advisor.py`, `insights.py`, `llm.py`, `assistant.py`):**
   - Implemented pace-based budget alerts, 5-component health score, goal feasibility, and purchase affordability advisor (with goal delay days).
   - Implemented compute-first JSON facts payload, provider-agnostic LLM client with number/date grounding verifier, prompt-injection sanitization, fixed read-only assistant tools, and deterministic template fallback.
4. **Express + FastAPI Wiring (`backend/server.js`, `backend/ai/api.py`, `Dockerfile`):**
   - Preserved all existing Express routes untouched while filtering `is_synthetic != 1` from real totals/analytics.
   - Proxied `/api/ai/*` to localhost FastAPI worker with server-verified `x-spendora-user-id` / `x-spendora-authenticated` headers and security headers.
5. **Frontend AI Guardian Pages (`frontend/src/`):**
   - Added Dashboard `AiInsightsPanel`, `ExpenseForm` AI Categorize button, `/alerts`, `/budgets`, `/forecast`, `/guardian`, `/assistant`, `/simulation-lab`, and `/models` matching existing `styles.css` tokens.
6. **Verification & Evaluation:**
   - Added `scripts/train.py`, `scripts/evaluate.py`, `scripts/ui_lint.py`, `scripts/verify.py`, and `backend/tests/ai/` (ML/leakage, GenAI/security, API/IDOR).

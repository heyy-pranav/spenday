# Spenday — AI Personal Finance Guardian

Spenday is a full-stack expense tracker extended into an **AI Personal Finance Guardian** with normal-only anomaly detection, transaction categorization, monthly forecasting, pace-based budget alerts, deterministic financial health scoring, goal tracking, a grounded AI assistant, and an attack-style Simulation Lab.

## Existing Core Stack
- **Backend:** Node.js + Express (`backend/server.js`) + MongoDB Atlas (`expenseTrackerDB`)
- **Frontend:** React 18 + Vite (`frontend/src/`) built into `frontend/dist` and served same-origin by Express

## AI features

- **Transaction Categorization (`backend/ai/categorize.py`):** Deterministic merchant rules + normalized description TF-IDF (word + character n-grams) + Logistic Regression. User corrections always override model predictions (`category_source='user'`), and low-confidence transactions prompt `"Uncategorized, please confirm"`.
- **Unusual Spending Detection (`backend/ai/anomaly.py`):** Normal-only `IsolationForest` + `StandardScaler` fused with per-user/per-category robust z-scores, 8 deterministic rules (`R1`–`R8` with severity floors), causal feature engineering (zero future leakage), top-3 feature explanations, user feedback suppression + supervised re-ranking (`>= 30` labels), and KS distribution drift monitoring.
- **Simulation Lab (`/simulation-lab`):** Separate attack-style anomaly injector (`I1`–`I9`: Spike, Duplicate, Burst, New Merchant, Odd Hour, Subscription Creep, Decimal Slip, Slow Burn, Card Testing) with live detection, time-to-detect measurement, CSV export, and transactional purge. Synthetic rows are tagged `is_synthetic=1` and strictly excluded from real totals and model training.
- **Budgets & Expense Forecasting (`backend/ai/budget.py`, `backend/ai/forecast.py`):** Per-category pace overshoot alerts (`80%` warning / `100%` exceeded) and a data-size aware forecasting ladder (`Holt-Winters` / `Ridge` / `robust run-rate`) outputting `p10 / p50 / p90` intervals with rolling-origin backtest comparison against naive baselines.
- **Health Score, Goals & Smart Purchase Advisor (`backend/ai/health.py`, `backend/ai/goals.py`, `backend/ai/advisor.py`):** 0–100 score across 5 weighted components, monthly goal feasibility, and deterministic purchase affordability checks with goal delay in days.
- **Grounded GenAI & Assistant (`backend/ai/insights.py`, `backend/ai/llm.py`, `backend/ai/assistant.py`):** Compute-first JSON facts payload, strict number/date grounding verifier, prompt-injection neutralization, fixed read-only user-scoped assistant tools (no text-to-SQL), and deterministic template fallback when `LLM_API_KEY` is unset.

## Quick Verification
```bash
python scripts/train.py
python scripts/evaluate.py
python -m pytest backend/tests/ai -v
python scripts/verify.py
```

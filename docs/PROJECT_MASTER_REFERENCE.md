# Spenday (Spendora) — Complete Project, API, File & Professor Viva Reference

**Product:** Spenday — AI Personal Finance Guardian  
**Repository:** `Spendora`  
**Live URL:** `https://expense-tracker-backend-hk6r.onrender.com/`  
**Local Entry:** `http://localhost:3000/` (Express serving `frontend/dist` + proxying `/api/ai/*` to FastAPI on `127.0.0.1:8001`)  
**Verification Status:** `20 / 20` Acceptance Checks Passing (`python scripts/verify.py` -> exit `0`)

---

## Table of Contents
1. [Project Overview & Tech Stack](#1-project-overview--tech-stack)
2. [System Architecture & Data Flow](#2-system-architecture--data-flow)
3. [Database Design & Collections (`expenseTrackerDB`)](#3-database-design--collections-expensetrackerdb)
4. [ML, Deterministic Finance & GenAI Internals](#4-ml-deterministic-finance--genai-internals)
5. [Verified Evaluation Metrics & Benchmarks](#5-verified-evaluation-metrics--benchmarks)
6. [Complete API Reference (Express + FastAPI `/api/ai`)](#6-complete-api-reference-express--fastapi-apiai)
7. [Complete File-by-File Reference](#7-complete-file-by-file-reference)
8. [Professor & Examiner Viva Q&A Bank (40 Questions)](#8-professor--examiner-viva-qa-bank-40-questions)

---

## 1. Project Overview & Tech Stack

**Spenday** extends an existing production expense tracker into an **AI Personal Finance Guardian** while preserving 100% backward compatibility with all pre-existing routes, authentication flows, and the 24 real baseline transactions (`INR 31,240.00`).

### Core Capabilities
1. **Expense Tracking & AI Categorization:** Rule-based merchant matcher + normalized TF-IDF (word + character n-grams) + Logistic Regression with user-correction ground-truth override (`category_source='user'`).
2. **Unusual Spending Detection (Normal-Only ML + Hybrid Rules):** `StandardScaler` + `IsolationForest` trained strictly on normal transactions, combined with per-user/per-category robust z-scores, 8 deterministic rules (`R1`–`R8`), perturbation-based top-3 feature explanations, feedback suppression + semi-supervised `LogisticRegression` re-ranking, and KS-test drift monitoring.
3. **Simulation Lab (Attack-Style Injector):** Isolated sandbox supporting 9 labelled anomaly patterns (`I1`–`I9`), live detection + time-to-detect (`time_to_detect_s`) telemetry, CSV export, and transactional purge. Synthetic rows carry `is_synthetic=1` and never pollute real totals or ML training.
4. **Budgets & Pace Alerts:** Category-level monthly budgets with daily pace projection, warning state at `80%`, exceeded state at `100%`, and projected overshoot day estimation.
5. **Expense Forecasting (`p10 / p50 / p90`):** Data-size aware model ladder (`Holt-Winters` $\ge 24$m, `Ridge` $6–23$m, `robust run-rate` $< 6$m) with rolling-origin backtesting against naive last-month and 3-month moving-average baselines.
6. **Financial Health Score, Goals & Smart Purchase Advisor:** Deterministic 0–100 health score across 5 weighted components, monthly goal feasibility tracking, and purchase affordability checks with exact goal delay in days.
7. **Grounded GenAI & Tool-Using Assistant:** "Compute first, phrase second" pipeline supporting local **Ollama (`qwen3.5:4b`)**, cloud providers (Gemini, OpenAI, Anthropic, DeepSeek), and deterministic offline templates, protected by a numeric/date grounding verifier, prompt-injection sanitization, PII stripping, and fixed read-only user-scoped tools (no free-form SQL/NoSQL).

### Technology Stack

| Layer | Technologies & Versions |
|---|---|
| **Primary Web Server & Reverse Proxy** | Node.js `v22.14.0`, Express `^5.2.1`, MongoDB Driver `^7.2.0`, `@simplewebauthn/server` `^13.3.2`, `cors`, `dotenv` |
| **AI / ML Microservice** | Python `3.13.3`, FastAPI `0.115.6`, Uvicorn `0.34.0`, Pydantic `2.10.3`, PyMongo `4.11.1`, `httpx` `0.28.1` |
| **ML & Statistics Libraries** | `scikit-learn` `1.6.0`, `scipy` `1.14.1`, `statsmodels` `0.14.4`, `pandas` `2.2.3`, `numpy` (`2.1.3` pinned), `joblib` `1.4.2`, `matplotlib` |
| **Local LLM Runner** | Ollama (`http://127.0.0.1:11434`), model `qwen3.5:4b` (configurable via `LLM_PROVIDER`, `LLM_MODEL`, `LLM_BASE_URL`, `LLM_API_KEY`) |
| **Frontend** | React `18.3.1` (JSX), `react-router-dom` `6.26.2`, `gsap` `3.12.5`, Vite `5.4.11`, custom CSS design system (`styles.css` + `ai.css`), custom inline SVG charts |
| **Database** | MongoDB Atlas (`expenseTrackerDB`) with in-memory test/fallback collections |
| **Testing & Verification** | `pytest` `9.2.0` (15 AI/security/leakage tests), `vitest` `2.1.9`, `@playwright/test` `1.63.0`, custom `scripts/verify.py` & `scripts/ui_lint.py` |
| **Deployment** | Multi-runtime Docker (`Dockerfile`: Node 22 + Python 3) for single-service Render hosting |

---

## 2. System Architecture & Data Flow

```
Browser (React 18 SPA — Spenday UI)
   │  Same-origin HTTP + HttpOnly Cookie (spendora_session)
   ▼
Express Server (backend/server.js :3000)
   ├── Static SPA: frontend/dist/index.html + /assets/*
   ├── Security Headers + Origin-Whitelisted CORS
   ├── Legacy Routes (filters is_synthetic != 1):
   │     /api/expenses, /api/categories, /api/analytics/*, /api/auth/*, /api/wallet/photo
   └── Reverse Proxy (/api/ai/*)
         │  Strips spoofed headers; injects verified:
         │  x-spendora-user-id, x-spendora-authenticated, x-spendora-role
         ▼
FastAPI AI Service (127.0.0.1:8001, spawned lazily by Node)
   ├── api.py (OpenAPI at /api/ai/openapi.json, Swagger at /api/ai/docs)
   ├── repo.py (MongoDB Atlas / InMemoryDB, parameterized + user-scoped)
   ├── synth/ (normal.py persona generator, inject.py I1-I9 injectors)
   ├── features.py (strictly causal feature matrix)
   ├── categorize.py / anomaly.py / forecast.py
   ├── budget.py / health.py / goals.py / advisor.py
   ├── insights.py / llm.py / assistant.py
   └── registry.py (BSON Binary joblib storage + RAM cache)
         │
         ├──► MongoDB Atlas (expenseTrackerDB)
         └──► Local Ollama (127.0.0.1:11434, qwen3.5:4b) or Cloud LLM / Template Fallback
```

### Key Architectural Guarantees
- **Immediate Port Binding on Render:** `server.js` binds `$PORT` (`3000`) immediately and exposes `/api/health`; Python FastAPI starts asynchronously (`spawn`) and models load lazily from MongoDB `model_registry` — **zero ML training happens at import time or during Render startup**.
- **Ephemeral-Disk Safety:** Because Render wipes local container disks on redeploy, serialized `joblib` model artifacts are persisted as BSON `Binary` blobs in MongoDB `model_registry` keyed by `(user_id, name, version, train_data_hash)`.
- **Cold-Start UX:** `frontend/src/services/aiApi.js` detects slow responses (>3.5s) or `503 cold_start` and displays `"Starting the server, this can take up to a minute..."`.

---

## 3. Database Design & Collections (`expenseTrackerDB`)

### Existing Baseline Collections (Preserved Untouched)
1. **`expenses`** (24 baseline docs, total `INR 31,240.00`, SHA-256 `93451f54a4923950dfc23fb65f8d9492cd7f95e848cadf73147c9969ae5e32aa`)
   - Fields: `_id` (ObjectId), `description` (str), `amount` (positive float INR), `category` (str), `date` (`YYYY-MM-DD`), `paymentMethod` (str), `createdAt` (Date), `updatedAt` (Date).
   - Optional Simulation Lab tags added ONLY to synthetic rows: `is_synthetic: 1`, `injection_run_id`, `user_id`, `anomaly_label`, `anomaly_type`.
   - Supporting indexes: `idx_expenses_synth_date`, `idx_expenses_user_synth`.
2. **`categories`** (7 docs: `Food`, `Transport`, `Shopping`, `Bills`, `Entertainment`, `Health`, `Other` with default budgets, colors, emoji icons).
3. **`users`** (12 docs: `userId`, `displayName`, `email`, `passwordHash` PBKDF2-SHA256, WebAuthn passkey fields, `authProvider`, `walletPhoto`, `user`).

### New AI Collections (`backend/ai/schema/001_ai_collections.json`, with `$jsonSchema` CHECK validators & indexes)
1. **`transactions_ai`**: `txn_id` (unique), `user_id`, `category_pred`, `category_conf` (`0..1`), `category_source` (`user|model|rule`), `is_synthetic` (`0|1`), `injection_run_id`, `anomaly_label`, `anomaly_type`.
2. **`injection_runs`**: `run_id` (unique), `user_id`, `created_at`, `anomaly_type`, `params_json`, `n_rows`, `status` (`active|purged`), `detected`, `time_to_detect_s`.
3. **`anomaly_alerts`**: `alert_id` (unique), `user_id`, `txn_id`, `score` (`0..100`), `ml_score`, `personal_score`, `severity` (`low|medium|high|critical`), `reasons_json`, `top_features_json`, `rules_fired`, `status` (`open|real|false_positive|dismissed`), `created_at`, `reviewed_by`, `reviewed_at`.
4. **`budgets`**: unique `(user_id, month, category)`, `limit_amount`, `alert_threshold_pct` (`1..100`).
5. **`forecasts`**: unique `(user_id, target_month, category)`, `p10`, `p50`, `p90`, `model_name`, `model_version`, `generated_at`.
6. **`health_scores`**: unique `(user_id, month)`, `score` (`0..100`), `components_json`.
7. **`goals`**: `goal_id` (unique), `user_id`, `name`, `target_amount`, `current_amount`, `deadline`, `status` (`on_track|at_risk|off_track|completed`).
8. **`ai_messages`**: `message_id` (unique), `user_id`, `kind` (`warning|insight|budget|forecast|assistant`), `severity`, `title`, `body`, `facts_json`, `source` (`llm|template`), `dedupe_key`, `created_at`, `read_at`.
9. **`model_registry`**: `model_id` (unique), `user_id`, `name`, `version`, `trained_at`, `train_row_count`, `train_data_hash`, `params_json`, `metrics_json`, `artifact_blob` (BSON Binary).
10. **`ai_feedback`**: `feedback_id` (unique), `user_id`, `alert_id`, `txn_id`, `merchant_norm`, `category`, `amount_band`, `label` (`false_positive|real|dismissed`), `created_at`.
11. **`ai_migrations`**: `version` (unique), `filename`, `checksum` (SHA-256), `applied_at`.

### Multi-User Scoping & Legacy Compatibility
- Every private AI collection filters strictly by `user_id` derived from the verified Express session (`spendora_session` cookie).
- In `repo._real_expense_filter`, if a signed-in user has not yet created their own `user_id`-tagged expenses, they can read the unowned baseline expenses (`user_id` absent/null) without ever seeing any other user's `user_id`-tagged transactions (verified by IDOR tests).

---

## 4. ML, Deterministic Finance & GenAI Internals

### 4.1 Normal-Only Training & Cold-Start (`service.py`, `synth/normal.py`)
- Real user data is used when a user has $\ge 60$ non-synthetic, non-anomalous transactions spanning $\ge 2$ calendar months.
- Below that threshold (including the current 24-row baseline), the system triggers **cold-start mode** (`cold_start=True`, badged `"Learning from demo data"` in the UI), training on 14 months of deterministic seeded persona transactions (`early_career`, `student`, `freelancer`) containing realistic rent/subscriptions, weekday lunches, festival bumps, legitimate annual flights, merchant typos, and category noise.
- Chronological split only: **60% Train / 20% Validation / 20% Test**. `assert_normal_only_training()` raises `ValueError` if any row with `injection_run_id`, `anomaly_label == 1`, or `alert_status == "real"` touches training.

### 4.2 Causal Features (`features.py`) — 19 Features, Zero Future Leakage
Transactions are sorted by `(date, timestamp, txn_id)`. Features for index $i$ are computed **strictly** from $\{j < i\}$ before updating rolling state:
- `amount`, `log_amount`
- `cat_zscore`, `cat_robust_z` (median/MAD against user's prior 90-day category history)
- `amt_div_cat_90d_mean`, `amt_div_cat_90d_median`
- `hour`, `day_of_week`, `days_since_last_cat`
- `merchant_first_seen`, `merchant_freq_prior`
- `txns_last_1h`, `txns_last_24h`, `txns_last_7d`, `cat_txns_last_1h`
- `daily_spend_ratio`, `cat_month_share_prior`
- `is_recurring_match`, `duplicate_24h_flag`

### 4.3 Hybrid Anomaly Risk Score (`anomaly.py`)
- **`ml_score` (0–100):** `StandardScaler` + `IsolationForest` `.score_samples()` calibrated against normal training 5th–99th percentiles.
- **`personal_score` (0–100):** $100 \cdot (1 - \exp(-0.38 \cdot \max(0, |z_{\text{robust}}| - 1.4)))$, dampened by $0.85$ in cold-start.
- **Deterministic Rules (`R1`–`R8`):**
  - `R1` ($w=0.80$, floor `high`): $> 3\times$ 90-day category median and $> \text{INR } 500$
  - `R2` ($w=0.85$, floor `high`): Duplicate merchant + amount within 24h
  - `R3` ($w=0.70$, floor `medium`): First-seen merchant $> \max(3000, 4\times \text{user median})$
  - `R4` ($w=0.75$, floor `high`): $\ge 4$ transactions in 1 hour in one category
  - `R5` ($w=0.55$, floor `medium`): Late night (`00:00–04:59`) with amount $\ge \text{INR } 300$
  - `R6` ($w=0.65$, floor `medium`): Recurring subscription jump $\ge 25\%$
  - `R7` ($w=0.95$, floor `critical`): Decimal/currency slip ($\sim 10\times$ or $100\times$ usual charge, $\ge \text{INR } 1500$)
  - `R8` ($w=0.60$, floor `medium`): Month-to-date pace $\ge 1.85\times$ prior months at same day-of-month (with material amount)
- **Fused Risk Formula:**
  $$\text{fused\_risk} = \min\Big(100,\; 0.5 \cdot \max(\text{ml\_score}, \text{personal\_score}) + 0.3 \cdot (100 \cdot \max_r w_r) + 0.2 \cdot \text{context\_boost}\Big)$$
  Severity cutoffs tuned on validation F1 (`low: 54`, `medium: 66`, `high: 78`, `critical: 90`), promoted if any triggered rule enforces a higher severity floor.
- **Explainability:** Batched baseline-median perturbation on all 19 features (Render-safe SHAP TreeExplainer alternative without `numba`/`llvmlite` overhead) returning the top 3 contributing features + plain-English rule reasons.
- **Feedback Loop & Drift:** `"This was me"` suppresses matching `(merchant_norm, category, amount_band)` alerts; at $\ge 30$ feedback labels, `train_feedback_reranker()` fits a supervised `LogisticRegression` stage. `check_drift()` runs `scipy.stats.ks_2samp` requiring both $p < 0.01$ AND $\text{KS} \ge 0.25$.

### 4.4 Categorization, Forecasting, Health, Goals & Purchase Advisor
- **Categorizer (`categorize.py`):** Regex merchant rules $\rightarrow$ `FeatureUnion(word 1–2 ngrams, char_wb 3–5 ngrams)` $\rightarrow$ balanced `LogisticRegression`. Confidence $< 0.42$ triggers `"Uncategorized, please confirm"`.
- **Forecaster (`forecast.py`):** Holt-Winters ($\ge 24$m) / regularized `Ridge(alpha=15.0)` ($6–23$m) / robust median run-rate ($< 6$m), returning `p10`, `p50`, `p90` and rest-of-current-month projection.
- **Health Score (`health.py`):** Weighted 0–100 score: Savings Rate (`30%`), Budget Adherence (`25%`), Spending Stability CV (`15%`), Essential-vs-Discretionary (`15%`), Emergency Fund Runway (`15%`).
- **Goals (`goals.py`) & Purchase Advisor (`advisor.py`):** Computes required monthly saving `(target - current) / months_remaining`, verdict (`can_afford`, `affordable_with_trade_offs`, `avoid_now`), free-cash/budget/emergency impact, and exact goal delay in days.

### 4.5 Grounded GenAI & Local Qwen 3.5 Integration (`insights.py`, `llm.py`, `assistant.py`)
- **Provider Support:** `ollama` (`http://127.0.0.1:11434/api/chat`, `qwen3.5:4b`, `think: false`, `num_ctx: 2048`, `keep_alive: "15m"`), `gemini`, `openai`, `anthropic`, `deepseek`, plus zero-key deterministic templates (`source='template'`).
- **Guardrails:**
  1. **Number & Date Verification (`verify_grounding`):** Extracts every number and ISO date from LLM output and verifies it exists in `facts_payload` / `tool_outputs`; any mismatch rejects the LLM output and falls back to the deterministic template.
  2. **Prompt-Injection Defense:** Strips control characters, truncates untrusted text to 80 chars, encloses data in `<UNTRUSTED_DATA>`, blocks adversarial prompts (`Ignore previous instructions...`, SQL injection strings), and forces INR formatting.
  3. **Fixed Read-Only Assistant Tools (No text-to-SQL):** `get_spend_by_category`, `get_top_merchants`, `compare_months`, `get_budget_status`, `get_forecast`, `get_alerts`, `get_goal_status`, `check_affordability` — all scoped to server-verified `user_id` and appended with `"Informational only — not financial, tax, or legal advice."`.

---

## 5. Verified Evaluation Metrics & Benchmarks

All figures below were measured directly by `python scripts/evaluate.py` ([results/metrics.json](../results/metrics.json), [results/feedback_experiment.json](../results/feedback_experiment.json)):

### Anomaly Detection Ablation (174 normal + 32 injected `I1`–`I9` across 3.3 held-out months)
| Variant | Precision | Recall | F1 | PR-AUC |
|---|---|---|---|---|
| `rules_only` | `0.2895` | `0.6875` | `0.4074` | `0.2476` |
| `ml_only_isolation_forest` | `0.3372` | `0.9062` | `0.4915` | `0.5975` |
| `lof_baseline` | `0.3333` | `0.5312` | `0.4096` | `0.5162` |
| `hybrid_fused` | `0.2857` | `0.6875` | `0.4037` | `0.5970` |

### Feedback Re-ranking (Strictly Later Slice, 68 Labels)
- **Before supervised stage:** `54 / 173` false positives (`FPR = 0.3121`)
- **After supervised stage + suppression:** `38 / 173` false positives (`FPR = 0.2197`)
- **Relative false-positive reduction:** **`29.63%`**

### Categorization, Forecasting, Drift & Grounding
- **Categorizer (`129` held-out test rows):** Accuracy **`0.9922`**, Macro-F1 **`0.9456`**.
- **Forecast Backtest (`19` rolling folds):** Ladder MAE `7586.24` (`sMAPE 17.52%`, `p10–p90` coverage `0.684`) vs Naive last-month MAE `7102.54` (`sMAPE 16.6%`) and 3M MA MAE `7323.43` (`sMAPE 16.86%`).
- **Clean Drift False-Alarm Rate:** `0.0` (200 offline bootstrap resamples) / `0.01` on live API check.
- **LLM Grounding Check (200 payloads):** `rejection_rate = 0.0`.
- **Verification Suite:** `20 / 20` PASS (`python scripts/verify.py`), `15 / 15` PASS (`pytest backend/tests/ai`), `ui_lint.py` PASS, `vitest` `6 / 7` PASS (1 pre-existing `WalletBifold` card-order test failure preserved from `before-ai` commit `53090f6`, as `WalletBifold` was intentionally removed from the Wallet page).

---

## 6. Complete API Reference (Express + FastAPI `/api/ai`)

### 6.1 Express Legacy & Core Endpoints (`backend/server.js`)

| Method | Path | Auth | Request Query / Body | Response Shape |
|---|---|---|---|---|
| `GET` | `/api/health` | Public | — | `{ status: "ok", service: "spendora", ai_sidecar_running: bool }` |
| `GET` | `/api/auth/me` | Public | Cookie `spendora_session` | `{ authenticated: bool, user: { id, name, email, picture } }` |
| `GET` | `/api/auth/oauth-status` | Public | — | `{ configured, providerName, origin, redirectUri }` |
| `POST` | `/api/auth/password-login` | Public | `{ displayName, password }` | `{ success, message, user }` + sets HttpOnly cookie |
| `POST` | `/api/auth/signup-challenge` | Public | `{ displayName, email }` | `{ success, challengeId, options }` (WebAuthn) |
| `POST` | `/api/auth/signup` | Public | `{ firstName, secondName, displayName, email, password, confirmPassword, challengeId, credential }` | `{ success, message, user }` |
| `POST` | `/api/auth/forgot-password` | Public | `{ displayName }` | `{ success, message }` |
| `GET` | `/auth/login` | Public | `?switch=1` | `302` redirect to OAuth2 PKCE provider |
| `GET` | `/auth/callback`, `/oauth2callback` | Public | `?code=...&state=...` | Creates session cookie and redirects `/` |
| `POST`/`GET` | `/api/auth/logout`, `/auth/logout` | Session | — | Clears session cookie |
| `GET` | `/api/wallet/photo` | Optional | — | `{ authenticated, photo }` |
| `PUT`/`POST` | `/api/wallet/photo` | Session | `{ photo }` (base64 image `< 8MB`) | `{ success, message, photo }` |
| `DELETE` | `/api/wallet/photo` | Session | — | `{ success, message }` |
| `POST` | `/api/expenses` | Public | `{ description, amount, category, date, paymentMethod }` | `{ success, message, id }` |
| `GET` | `/api/expenses` | Public | `?category=&startDate=&endDate=` (excludes `is_synthetic: 1`) | `Array<Expense>` sorted `{ date: -1, createdAt: -1 }` |
| `GET` | `/api/expenses/:id` | Public | Path `id` | `Expense` object or `404` |
| `PUT` | `/api/expenses/:id` | Public | `{ description, amount, category, date, paymentMethod }` | `{ success, message, modified }` |
| `DELETE` | `/api/expenses/:id` | Public | Path `id` | `{ success, message }` |
| `GET` | `/api/categories` | Public | — | `Array<{ _id, name, budget, color, icon }>` |
| `POST` | `/api/categories` | Public | `{ name, budget, color, icon }` | `{ success, id }` |
| `GET` | `/api/analytics/summary` | Public | `?month=YYYY-MM` (excludes `is_synthetic: 1`) | `{ month, total, transactionCount, byCategory: [{ _id, total, count }] }` |
| `GET` | `/api/analytics/daily-trend` | Public | `?month=YYYY-MM` (excludes `is_synthetic: 1`) | `Array<{ _id: date, total, count }>` |

### 6.2 FastAPI AI Guardian Endpoints (`backend/ai/api.py`, proxied via `/api/ai/*`)
OpenAPI schema available at `/api/ai/openapi.json` and Swagger UI at `/api/ai/docs`. Every endpoint scopes data by server-injected `x-spendora-user-id` and `x-spendora-authenticated`.

| Method | Path (`/api/ai/...`) | Auth / Rate Limit | Request Parameters / Body | Response Shape |
|---|---|---|---|---|
| `GET` | `/health` | Open | — | `{ status: "ok", service: "spendora-ai" }` |
| `POST` | `/transactions/categorize` | Open / 120 rpm | `{ description, amount?, txn_id?, user_override? }` | `{ category_pred, category_conf, category_source, needs_confirmation, display_label }` |
| `GET` | `/alerts` | Scoped | `?status=&severity=&category=&start_date=&end_date=&include_synthetic=&refresh=&limit=&offset=` | `{ alerts, count, cold_start, feedback_count, category_baselines }` |
| `POST` | `/alerts/{alert_id}/feedback` | Scoped | `{ label: "false_positive" \| "real" \| "dismissed" }` | `{ success, alert }` |
| `GET` | `/budgets/status` | Scoped | `?month=YYYY-MM` | `{ month, day_of_month, days_in_month, total_limit, total_spent, total_projected, overall_pct, categories, alerts }` |
| `POST` | `/budgets` | Scoped | `{ category, month, limit_amount, alert_threshold_pct }` | `{ success, budget }` |
| `GET` | `/forecast` | Scoped | `?month=YYYY-MM` | `{ current_month, target_month, history_months, total_forecast: { p10, p50, p90, projected_rest_of_month, model_name }, by_category, backtest }` |
| `GET` | `/health-score` | Scoped | `?month=&monthly_income=&emergency_savings=` | `{ month, score, monthly_income, monthly_spend, free_cash_flow, emergency_fund_months, components, history }` |
| `GET` | `/goals` | Scoped | — | `{ goals, free_cash_flow }` |
| `POST` | `/goals` | Scoped | `{ name, target_amount, current_amount, deadline }` | `{ success, goal }` |
| `PATCH` | `/goals/{goal_id}` | Scoped | `{ current_amount?, target_amount?, deadline? }` | `{ success, goal }` |
| `DELETE` | `/goals/{goal_id}` | Scoped | Path `goal_id` | `{ success }` |
| `POST` | `/advisor/purchase` | Scoped | `{ item_name, price, emi_months, monthly_income, emergency_savings }` | `{ item_name, price, verdict, free_cash_before, free_cash_after, remaining_budget_after, emergency_fund_months_before, emergency_fund_months_after, max_goal_delay_days, goal_impacts }` |
| `GET` | `/messages` | Scoped | `?limit=20&offset=0` | `{ messages, count }` |
| `POST` | `/messages/refresh` | Scoped | — | `{ messages, count }` |
| `POST` | `/messages/{message_id}/read` | Scoped | Path `message_id` | `{ success, message }` |
| `POST` | `/assistant/chat` | **Auth Req** / 15 rpm | `{ question }` | `{ configured, provider?, model?, source, answer, citations, tools_used, suggested_questions, blocked_injection }` |
| `POST` | `/lab/inject` | **Auth Req** / 12 rpm | `{ anomaly_type: "I1".."I9", intensity, category, anchor_date?, persona }` | `{ run_id, anomaly_type, n_rows, detected, time_to_detect_s, rows, alerts }` |
| `POST` | `/lab/purge` | **Auth Req** | `{ run_id?, purge_all? }` | `{ success, mode, deleted_expenses, deleted_alerts, deleted_ai }` |
| `GET` | `/lab/runs` | **Auth Req** | — | `{ runs, count }` |
| `GET` | `/lab/runs/{run_id}/export` | **Auth Req** | Path `run_id` | `text/csv` attachment (`simulation_<run_id>.csv`) |
| `GET` | `/models` | Scoped | — | `{ models, count }` |
| `POST` | `/models/retrain` | **Auth Req** / 3 rpm | — | `{ job_id, status: "running" }` |
| `GET` | `/models/retrain/{job_id}` | **Auth Req** | Path `job_id` | `{ job_id, status, result?, error? }` |
| `GET` | `/drift` | Scoped | — | `{ drift_detected, status, message, recent_count, checks, calibrated_false_alarm_rate }` |

---

## 7. Complete File-by-File Reference

### 7.1 Root & Configuration
- `Dockerfile`: Multi-runtime container (Node 22 + Python 3) building `frontend/dist`, installing Node + pinned Python deps, starting Express + AI sidecar.
- `README.md`: Project summary, `"AI features"` overview, and verification commands.
- `playwright.config.js`: 8-viewport responsive E2E matrix (phones, tablets, desktop).
- `.gitignore`, `.env`, `package-lock.json`.

### 7.2 Backend (`backend/` & `backend/ai/`)
- `backend/server.js`: Express entrypoint; serves `frontend/dist`, auth (Password/WebAuthn/OAuth2), wallet photo, expenses/categories/analytics (excluding `is_synthetic: 1`), security headers, CORS whitelist, and spawns/proxies `/api/ai/*` to FastAPI.
- `backend/requirements.txt`: Pinned Python ML & FastAPI dependencies (no PyTorch/heavy bloat).
- `backend/package.json`, `backend/package-lock.json`: Node dependencies (`express`, `mongodb`, `@simplewebauthn/server`, `cors`, `dotenv`).
- `backend/.env`, `backend/.env.example`, `backend/.gitignore`: Runtime environment config (`MONGODB_URI`, `LLM_PROVIDER`, `LLM_MODEL`, `LLM_BASE_URL`, `ENABLE_SIMULATION_LAB`, `MODEL_STORE`).
- `backend/streamlit_app.py`: Legacy standalone Streamlit live graphs helper (not part of the web server).
- `backend/ai/__init__.py`: Package marker.
- `backend/ai/config.py`: `Settings` dataclass & `get_settings()` loader for MongoDB, Ollama/cloud LLM, and thresholds.
- `backend/ai/schema/__init__.py`: Schema subpackage marker.
- `backend/ai/schema/001_ai_collections.json`: Versioned JSON schema validators & index definitions for 10 AI collections.
- `backend/ai/schema/migrator.py`: Checksummed idempotent migration runner, `rollback_migration()`, and `verify_query_plans()`.
- `backend/ai/repo.py`: `AIRepository` + `InMemoryDB` — sole parameterized MongoDB access layer with `user_id` scoping, whitelisted sorts, baseline hashing, and transactional synthetic purge.
- `backend/ai/synth/__init__.py`: Synthetic package marker.
- `backend/ai/synth/normal.py`: Deterministic persona normal-spending generator (`early_career`, `student`, `freelancer`).
- `backend/ai/synth/inject.py`: `INJECTION_CATALOG` & `generate_injection()` for `I1`–`I9` synthetic anomalies.
- `backend/ai/features.py`: Strictly causal 19-feature extractor (`compute_causal_features`) + merchant normalizer.
- `backend/ai/categorize.py`: Merchant regex rules + TF-IDF + LogisticRegression classifier with user override & confidence threshold.
- `backend/ai/anomaly.py`: `assert_normal_only_training()`, `StandardScaler` + `IsolationForest`, personal baselines, `R1`–`R8` rules, fused risk, perturbation attribution, feedback reranker, and KS drift test.
- `backend/ai/forecast.py`: Data-size aware forecaster (`Holt-Winters` / `Ridge` / `robust run-rate`), rolling-origin backtest, and `p10/p50/p90` intervals.
- `backend/ai/budget.py`: Category budget pace tracker and projected overshoot alerts.
- `backend/ai/health.py`: 5-component 0–100 financial health scorer.
- `backend/ai/goals.py`: Required monthly saving & goal status calculator.
- `backend/ai/advisor.py`: Deterministic purchase affordability & goal-delay-days advisor.
- `backend/ai/insights.py`: PII-minimized, sanitized JSON facts payload builders.
- `backend/ai/llm.py`: Provider-agnostic LLM client (`ollama`, `gemini`, `openai`, `anthropic`, `deepseek`), number/date grounding verifier, response cache, rate limiter, and template fallback.
- `backend/ai/assistant.py`: Fixed read-only 8-tool Q&A orchestrator with prompt-injection blocking & disclaimer footer.
- `backend/ai/registry.py`: BSON Binary `joblib` serializer/deserializer & in-memory model cache.
- `backend/ai/service.py`: Training, lazy model loading, background retrain job tracking, Simulation Lab execution, and insight refresh.
- `backend/ai/evaluate.py`: Offline evaluation runner generating `results/metrics.json`, `results/feedback_experiment.json`, CSVs, and matplotlib PNGs.
- `backend/ai/api.py`: FastAPI router (`/api/ai`), Pydantic validation, per-user rate limiting, security headers, and OpenAPI schema.

### 7.3 Automated Tests (`backend/tests/ai/`, `frontend/tests/`, `e2e/`)
- `backend/tests/ai/test_ml_leakage.py`: Anti-leakage guardrails, causal feature invariance, categorizer override, severity floor + top-3 explainability, all 9 injectors + exact purge, and deterministic advisor/forecast/health checks.
- `backend/tests/ai/test_genai_security.py`: Number/date grounding rejection, hallucination fallback, Ollama config validation, prompt-injection & PII stripping, and assistant user-scoping.
- `backend/tests/ai/test_api_security.py`: OpenAPI & security headers, 401 auth enforcement, IDOR isolation (`user_a` vs `user_b`), 429 rate limiting, and NoSQL injection resilience.
- `frontend/tests/device.test.js`, `profile-login.test.jsx`, `wallet.test.jsx`, `setup.js`: Vitest unit tests.
- `e2e/phone.spec.js`: Playwright mobile/tablet/desktop layout & overflow checks.

### 7.4 Frontend (`frontend/` & `frontend/src/`)
- `frontend/index.html`, `vite.config.js`, `vitest.config.js`, `package.json`, `verify-phone.mjs`.
- `frontend/src/main.jsx`, `App.jsx`: Entry point and React Router routes (`/`, `/analytics`, `/transactions`, `/wallet`, `/search`, `/categories`, `/alerts`, `/budgets`, `/forecast`, `/guardian`, `/assistant`, `/simulation-lab`, `/models`, `/login`, `/switch-user-mode`).
- `frontend/src/styles/styles.css`, `ai.css`: Light design system tokens, responsive architecture, and AI component styles.
- `frontend/src/services/api.js`, `aiApi.js`: HTTP clients for Express and `/api/ai/*` (with cold-start state detection).
- `frontend/src/context/AuthContext.jsx`, `ToastContext.jsx`: Session state and toast notifications.
- `frontend/src/hooks/useDeviceClass.js`, `useExpenses.js`: Zoom-immune device classification and greeting/expense hooks.
- `frontend/src/utils/analytics.js`, `dates.js`, `themes.js`: Client-side aggregations, date helpers, and locked category/payment color palettes.
- `frontend/src/components/ai/AiInsightsPanel.jsx`: Dashboard AI insights cards with `"Why?"` facts expander and `"Mark read"`.
- `frontend/src/components/navigation/BrandMark.jsx`, `Sidebar.jsx`, `Topbar.jsx`, `BottomNavigation.jsx`, `LogoutWarning.jsx`: Navigation shell and Spenday SVG emblem.
- `frontend/src/components/layout/AppShell.jsx`, `DatePicker.jsx`, `SpendoraSelect.jsx`: Shared shell and form controls.
- `frontend/src/components/expenses/ExpenseForm.jsx`, `ExpenseRow.jsx`, `ExpenseTable.jsx`: Expense CRUD + optional `"AI Categorize"` suggest button.
- `frontend/src/components/analytics/*`, `categories/*`, `search/*`: Existing analytics, category flow/donut/trends, and search components.
- `frontend/src/components/wallet/BalanceModal.jsx`, `BudgetManager.jsx` (active on `Wallet.jsx`; legacy `WalletBifold.jsx`, `CardsModal.jsx`, `PhotoModal.jsx` kept on disk unmounted).
- `frontend/src/pages/`: `Dashboard.jsx`, `Analytics.jsx`, `Transactions.jsx`, `Search.jsx`, `Categories.jsx`, `Wallet.jsx`, `Login.jsx`, `SwitchUserMode.jsx`, plus new AI Guardian pages: `Alerts.jsx`, `BudgetsForecast.jsx`, `Guardian.jsx`, `Assistant.jsx`, `SimulationLab.jsx`, `ModelHealth.jsx`.

### 7.5 Scripts, Results & Documentation (`scripts/`, `results/`, `docs/`)
- `scripts/train.py`, `evaluate.py`, `ui_lint.py`, `verify.py`.
- `results/metrics.json`, `feedback_experiment.json`, `ablation.csv`, `anomaly_per_type.csv`, `ablation_f1.png`, `per_type_recall.png`.
- `docs/`: `AUDIT.md`, `ARCHITECTURE.md`, `DATA_STRATEGY.md`, `DECISIONS.md`, `DEPLOY_RENDER.md`, `ERRORS.md`, `EVALUATION.md`, `REQUIREMENTS_STATUS.md`, `STATE.md`, `VIVA_GUIDE.md`, `baseline.json`, `PROJECT_MASTER_REFERENCE.md`, `devlog/001-phase0-audit.md`, `devlog/002-ai-guardian-build.md`, and `ui/before/` + `ui/after/` screenshots.

---

## 8. Professor & Examiner Viva Q&A Bank (40 Questions)

### A. Architecture & Full-Stack Engineering
1. **Why did you keep Node.js/Express and add a Python FastAPI sidecar instead of rewriting the whole backend in FastAPI?**  
   Rewriting Express would risk breaking existing WebAuthn passkeys, Google OAuth2 PKCE, cookie auth, and production endpoints. Running FastAPI on `127.0.0.1:8001` behind Express's `/api/ai` proxy preserves 100% backward compatibility while leveraging Python's ML ecosystem (`scikit-learn`, `scipy`, `statsmodels`).
2. **How does the single-service Render deployment work when you have both Node and Python?**  
   Our `Dockerfile` builds `frontend/dist` with Node 22, installs Node + pinned Python dependencies, and runs `node server.js` on `$PORT`. Express spawns `uvicorn ai.api:app` asynchronously in the background so `$PORT` responds to health checks immediately.
3. **Why is there no ML model training inside `api.py` startup or inside HTTP request handlers?**  
   Training on import or on the first GET request would block Render's health-check window or hit request timeouts. Models are pre-trained via `scripts/train.py` (or background retraining via `/api/ai/models/retrain`), stored in MongoDB `model_registry`, and lazy-loaded into RAM.
4. **How do you handle Render's ephemeral disk?**  
   Serialized `joblib` bundles are stored as BSON `Binary` blobs directly in MongoDB (`model_registry`), keyed by version and training data hash, so redeploys never lose trained models.
5. **How does the frontend avoid slowing down existing pages like Dashboard or Transactions?**  
   All AI endpoints are fetched lazily after mount (`AiInsightsPanel` via `aiApi.js`), so the main expense KPIs and table never wait on ML inference or LLM cold starts.
6. **How does the UI handle Render free-tier cold starts?**  
   `aiApi.js` starts a 3.5-second timer per request and catches `503 cold_start` responses to display `"Starting the server, this can take up to a minute..."`.

### B. Database Design, Migrations & Data Integrity
7. **Since MongoDB is schemaless, how did you enforce database constraints like CHECKs and FKs?**  
   `backend/ai/schema/001_ai_collections.json` applies MongoDB `$jsonSchema` validators (`enum`, `minimum`, `maximum`, `pattern`, `bsonType`, `required`) via `migrator.py`, alongside unique/compound indexes verified with `.explain()`.
8. **How do you make schema migrations safe, idempotent, and reversible?**  
   `migrator.py` hashes each migration JSON with SHA-256 and records it in `ai_migrations`. Re-running skips matching checksums, and `rollback_migration()` drops only AI collections without ever touching `expenses`, `categories`, or `users`.
9. **How do you guarantee synthetic Simulation Lab rows never corrupt real dashboard totals?**  
   Every injected row has `is_synthetic: 1` and `injection_run_id`. All Express queries (`/api/expenses`, `/api/analytics/*`), `repo.list_real_expenses()`, and ML pipelines filter `{ is_synthetic: { $ne: 1 } }`. Verified against `docs/baseline.json`'s SHA-256 hash.
10. **How did you solve the `"0 transactions"` bug when a user signs in via OAuth/password?**  
    Legacy baseline expenses lack a `user_id` field. In `repo._real_expense_filter`, if an authenticated user has 0 personal `user_id`-tagged expenses, the query includes unowned baseline rows (`user_id` absent/null) while still excluding any other user's `user_id`-tagged records.
11. **How does Purge ensure zero orphan alerts remain?**  
    `purge_injection_run()` deletes matching synthetic `expenses`, `transactions_ai`, and `anomaly_alerts` inside a MongoDB multi-document transaction (with ordered-delete fallback on standalone Mongo) and marks `injection_runs.status = 'purged'`.

### C. Machine Learning, Anti-Leakage & Feature Engineering
12. **Why train Isolation Forest on normal spending only instead of binary classification on normal + synthetic anomalies?**  
    Real anomalies are unlabelled and unpredictable. Training a classifier on `I1`–`I9` would overfit to synthetic generator formulas and fail on novel real-world anomalies.
13. **How do you handle cold-start users who have fewer than 60 transactions?**  
    `prepare_training_rows()` checks the 60-transaction / 2-month threshold; below it, the system trains on 14 months of deterministic normal persona data (`synth/normal.py`) and explicitly labels alerts `"Learning from demo data"`.
14. **Why did you deliberately add merchant typos, flights, and category noise to `synth/normal.py`?**  
    Clean synthetic distributions produce unrealistically perfect `1.00` F1 scores. Adding typos (`Swigy`), festival bumps, and legitimate annual flights forces realistic overlap and honest evaluation.
15. **How do you guarantee zero future data leakage in `features.py`?**  
    `compute_causal_features()` sorts transactions chronologically and computes every feature for transaction $i$ **before** appending $i$ to rolling 1h/24h/7d/90d/MTD state. Tested by mutating future rows and asserting prior features are bit-for-bit identical.
16. **Why use chronological 60/20/20 splits instead of `train_test_split(..., shuffle=True)`?**  
    Random splitting leaks future spending baselines and inflation/seasonal trends into the past, artificially inflating test accuracy.
17. **What is the difference between `cat_zscore` and `cat_robust_z`, and why use both?**  
    `cat_zscore` uses mean/std (sensitive to legitimate past spikes), whereas `cat_robust_z` uses median and scaled MAD ($1.4826 \cdot \text{MAD}$), staying resilient against skewed spending amounts.
18. **Why does IsolationForest's `contamination` parameter not change your continuous `ml_score`?**  
    In `scikit-learn`, `contamination` only sets the binary `offset_` threshold for `.predict()`. Our pipeline uses `.score_samples()` scaled continuously against the normal training 5th–99th percentiles, tuning cutoffs separately on validation.
19. **Why did you avoid `shap` on Render and how do you still explain every alert?**  
    `shap` pulls in `numba`/`llvmlite`, which bloats memory near Render's 512 MB limit and complicates Python 3.13 builds. Instead, `_explain_top_features()` performs batched baseline-median perturbation across all 19 features to measure exact per-feature score contribution.

### D. Anomaly Detection, Rules, Explainability & Drift
20. **Walk through your fused risk formula.**  
    $\text{fused} = \min(100, 0.5\max(\text{ml}, \text{personal}) + 0.3(100\max w_r) + 0.2 \cdot \text{context\_boost})$. A strong deterministic rule sets a minimum severity floor so critical hits like a 10x decimal slip (`R7`) or duplicate charge (`R2`) are never diluted by a moderate ML score.
21. **Why wasn't `hybrid_fused` F1 higher than `ml_only` in your offline ablation?**  
    Because hard rules (`R1`–`R8`) prioritize catching high-severity edge cases (recall on `I2` duplicates and `I7` decimal slips) even when legitimate noise (e.g., an annual INR 7,800 flight in Transport) triggers `R1`, trading off some precision before feedback calibration. We report the exact numbers honestly.
22. **Which attack types are hardest to detect and why?**  
    Slow burn (`I8`, +20%/wk) blends into normal weekly spending variance (`recall ~0.50` in prior run), and early tiny card-testing probes (`I9`) look normal individually until the burst or final high-value charge triggers.
23. **How does the user feedback loop reduce false positives without leaking test data?**  
    `"This was me"` suppresses matching `(merchant_norm, category, amount_band)` alerts, and at $\ge 30$ feedback labels a supervised `LogisticRegression` re-ranker trains on an earlier window and is evaluated on a strictly later time slice (`29.63%` relative FPR reduction).
24. **Why did you require BOTH `p < 0.01` AND `KS >= 0.25` for drift detection?**  
    With larger sample counts, statistically significant ($p < 0.01$) but practically negligible shifts occur often. Requiring an effect-size threshold (`KS >= 0.25`) kept our clean bootstrap false-alarm rate at `0.0` (`0.01` live).
25. **Why did `R8` initially cause many false positives and how did you fix it?**  
    Originally `R8` checked only `mtd_spend / prior_mtd_avg >= 1.65`, so once a big legitimate purchase raised MTD spend, every small coffee afterward also triggered `R8`. Adding a materiality check on the current transaction (`amt >= max(800, 0.25 * prior_mtd_avg)`) eliminated cascading false positives.
26. **How is `time_to_detect_s` measured in Simulation Lab?**  
    `run_simulation_injection()` captures `time.perf_counter()` immediately at synthetic insertion and again after detection + alert creation completes (~`0.014s` in eval).

### E. Categorization & Forecasting
27. **Why combine regex merchant rules with TF-IDF word + character n-grams?**  
    Exact rules give instant high-confidence tags for known merchants (`Swiggy` -> `Food`), while character n-grams (`3–5` chars) handle noisy bank/UPI strings and typos (`Swigy`, `Amzon`).
28. **What happens when the categorizer is unsure or the user corrects a category?**  
    If predicted probability $< 0.42$, it displays `"Uncategorized, please confirm"`. Any user correction stores `category_source='user'` (`confidence=1.0`) and always overrides model output.
29. **Why use a model ladder in `forecast.py` instead of always running SARIMAX/Holt-Winters?**  
    Seasonal models fail or overfit with $< 24$ months of history. Our ladder matches model complexity to available history: Holt-Winters ($\ge 24$m), regularized `Ridge` ($6–23$m), or robust median run-rate ($< 6$m), outputting `p10/p50/p90` intervals.
30. **Why did `naive_last_month` beat `Ridge` in your 19-fold forecast backtest?**  
    Because monthly spending totals contain irregular legitimate one-offs (flights/shopping), simple persistence (`MAE 7102.54`) slightly edges out regularized lag regression (`MAE 7586.24`), demonstrating why honest baseline comparison is essential.

### F. Generative AI Grounding, Ollama Qwen 3.5 & Prompt Injection
31. **What does "compute first, phrase second" mean in your GenAI design?**  
    Python deterministically computes every total, ratio, forecast band, and goal delay into a JSON `facts_payload`. The LLM (`qwen3.5:4b` or cloud LLM) receives only that JSON and phrases it — it never performs arithmetic.
32. **How do you stop the LLM from hallucinating numbers or dates?**  
    `verify_grounding()` parses every number and ISO date in the LLM output and checks it against `facts_payload` / `tool_outputs`. Any mismatch rejects the LLM text and falls back to deterministic templates (`source='template'`).
33. **How did you integrate local Qwen 3.5 (`qwen3.5:4b`) via Ollama and solve CPU latency?**  
    `llm.py` calls Ollama's `/api/chat` with `think: false` (disabling verbose chain-of-thought reasoning tokens), `num_ctx: 2048`, `keep_alive: "15m"`, and `format: "json"` when structured JSON is needed, plus an explicit INR instruction so it never outputs `$`.
34. **Why did you build 8 fixed read-only tools instead of text-to-SQL/MQL?**  
    LLM-generated queries risk syntax errors, DoS aggregations, and IDOR data leaks. Fixed parameterized Python methods enforce `user_id` from the authenticated session, never from model output.
35. **How do you defend against prompt injection hidden inside a transaction description?**  
    Descriptions are stripped of control chars, truncated to 80 chars, wrapped in `<UNTRUSTED_DATA>`, PII keys are removed, and `_detect_prompt_injection()` blocks injection/SQL patterns before invoking tools or the LLM.

### G. Security, Auth & Simulation Lab Guardrails
36. **How did you prevent IDOR attacks across users?**  
    Express strips any client-supplied `x-spendora-*` headers and injects the verified `session.user.id`. FastAPI filters all alerts, goals, messages, and simulation runs by that `user_id`, verified with cross-user `404` tests (`user_a` vs `user_b`).
37. **How are injection and assistant endpoints protected from abuse?**  
    Both require an authenticated session (`401` for guests) and enforce per-user sliding-window rate limits (`429`: 12/min on `/lab/inject`, 15/min on `/assistant/chat`, 3/min on `/models/retrain`).
38. **How do you ensure no secrets leak in git, logs, or API responses?**  
    API keys live only in git-ignored `.env` / Render env vars, `verify.py` scans source files for secret patterns, `llm.py` never logs prompts at `INFO` level, and `api.py` catches unhandled exceptions with generic `500` responses (no stack traces).

### H. Deployment, Limitations & Future Work
39. **What are the honest limitations of the current system?**  
    (1) Only 24 real transactions exist in `expenseTrackerDB`, so the anomaly detector runs in cold-start persona mode; (2) synthetic evaluation yields optimistic benchmarks vs messy bank feeds; (3) slow-burn (`I8`) anomalies overlap with natural variance; (4) `qwen3.5:4b` runs ~15–27s on a laptop CPU (`i5-1035G1`), whereas Render cloud deployment uses either an external `LLM_API_KEY` or zero-key deterministic templates.
40. **How would you scale this to 10,000+ users in production?**  
    Move Express in-memory sessions to MongoDB/Redis, run scheduled incremental retraining via a dedicated worker queue instead of background threads, persist per-user drift baselines, and connect open-banking/UPI webhooks for real-time streaming ingestion.

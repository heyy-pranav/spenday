# System Architecture (`docs/ARCHITECTURE.md`)

## 1. High-Level Pipeline & Service Topology

```
Browser (React 18 + Vite SPA)
   │  Same-origin HTTP / Cookies (spendora_session)
   ▼
Express Server (backend/server.js :3000)
   ├── Static SPA: frontend/dist/index.html + /assets/*
   ├── Existing Routes (untouched contracts, filters is_synthetic != 1):
   │     /api/expenses, /api/categories, /api/analytics/*, /api/auth/*, /api/wallet/photo
   └── Reverse Proxy (/api/ai/*) ──[X-Spendora-User-Id, X-Spendora-Role]──►
                                                                             │
                                                                             ▼
                                                     FastAPI AI Service (127.0.0.1:8001)
                                                        ├── api.py (OpenAPI /api/ai/docs)
                                                        ├── repo.py (MongoDB Atlas + InMemory)
                                                        ├── synth/ (normal.py, inject.py)
                                                        ├── features.py (causal-only)
                                                        ├── categorize.py (rules + TF-IDF + LR)
                                                        ├── anomaly.py (IF + baseline + R1-R8 + drift)
                                                        ├── forecast.py (ladder + backtest p10/p50/p90)
                                                        ├── budget.py / health.py / goals.py / advisor.py
                                                        ├── insights.py / llm.py / assistant.py
                                                        └── registry.py (BSON Binary joblib store)
                                                                             │
                                                                             ▼
                                                              MongoDB Atlas (expenseTrackerDB)
```

## 2. Normal-Only Training & Anti-Leakage Data Flow

1. **Source Filtering:** Real transactions (`is_synthetic != 1`, `anomaly_label == null`, not confirmed `real` anomaly) form the training pool. If a user has `< 60` non-synthetic transactions or `< 2` months of history, the cold-start branch trains on deterministic normal persona data (`synth/normal.py`) flagged `is_synthetic=1` (explicitly marked `cold_start=True` / "Learning from demo data" in the UI).
2. **Causal Feature Engineering (`features.py`):** Transactions are sorted strictly by `(date, timestamp, id)`. Every feature for transaction $t_i$ is computed exclusively from $\{t_j : j < i\}$:
   - `amount`, `log_amount`
   - `cat_zscore`, `cat_robust_z` (against user's own prior category history; cold-start falls back to persona baseline)
   - `amt_div_cat_90d_mean`, `amt_div_cat_90d_median`
   - `hour`, `day_of_week`, `days_since_last_cat`
   - `merchant_first_seen`, `merchant_freq_prior`
   - `txns_last_1h`, `txns_last_24h`, `txns_last_7d`
   - `daily_spend_ratio`, `cat_month_share_prior`
   - `is_recurring_match`, `duplicate_24h_flag`
3. **Time-Based Split:** Chronological 60% Train / 20% Validation / 20% Test. Synthetic anomalies (`I1`–`I9`) are injected ONLY into Validation (for threshold tuning) and Test (for `evaluate.py` reporting).

## 3. Fused Risk Score Formula (`anomaly.py`)

For each transaction $x$:
- **ML Score (`ml_score` $\in [0, 100]$):** `StandardScaler` + `IsolationForest` fitted on normal training rows only. `score_samples(x)` is min-max scaled against the normal validation/training score distribution so normal median maps near `15–25` and extreme outliers map to `80–100`.
- **Personal Baseline Score (`personal_score` $\in [0, 100]$):** Per-user, per-category robust z-score $|z_{\text{robust}}| = |x - \text{med}| / (1.4826 \cdot \text{MAD})$ mapped smoothly to $[0, 100]$ via $100 \cdot (1 - \exp(-0.35 \cdot \max(0, |z| - 1.5)))$. Cold-start uses persona population baselines with a `0.85` confidence dampener.
- **Rule Engine (`R1`–`R8`):** Each deterministic rule carries a stable ID, fixed weight $w_r \in (0, 1]$, minimum severity floor, and plain-language explanation:
  - `R1` ($w=0.80$, floor `high`): Amount $> 3\times$ category 90-day median and $>$ category floor (`INR 500`)
  - `R2` ($w=0.85$, floor `high`): Duplicate charge (same normalized merchant + exact amount within 24h)
  - `R3` ($w=0.70$, floor `medium`): First-seen merchant with large amount ($> 2.5\times$ user median and $> \text{INR } 1500$)
  - `R4` ($w=0.75$, floor `high`): Velocity burst ($\ge 4$ transactions in 1h in the same category)
  - `R5` ($w=0.55$, floor `medium`): Unusual late-night hour (`00:00`–`04:59` local) with non-trivial amount
  - `R6` ($w=0.65$, floor `medium`): Recurring subscription creep ($\ge 25\%$ jump over prior recurring amount)
  - `R7` ($w=0.95$, floor `critical`): Decimal/currency slip (amount within $\pm 3\%$ of $10\times$ or $100\times$ usual merchant/category amount)
  - `R8` ($w=0.60$, floor `medium`): Month-to-date spend velocity $> 1.6\times$ same day-of-month in prior months
- **Context Boost (`context_boost` $\in [0, 100]$):** Combines multiple corroborating signals (e.g., first-seen merchant + odd hour + >2 rules firing).
- **Fused Risk:**
  $$\text{fused\_risk} = \min\Big(100,\; 0.5 \cdot \max(\text{ml\_score}, \text{personal\_score}) + 0.3 \cdot (100 \cdot \max_r w_r) + 0.2 \cdot \text{context\_boost}\Big)$$
- **Severity Mapping:** Validation-tuned cutoffs (`low` $\ge 35$, `medium` $\ge 55$, `high` $\ge 72$, `critical` $\ge 88$), overridden upward if any triggered rule enforces a higher severity floor (`max(cutoff_severity, rule_floor)`).

## 4. GenAI Grounding Flow (`insights.py` -> `llm.py` -> `assistant.py`)

```
MongoDB Facts ─► Deterministic Compute (totals, forecast, health, advisor)
                       │
                       ▼ (JSON facts_payload: numbers, dates, sanitized <=80c merchant names)
                 LLM Client (llm.py) OR Template Engine (source='template')
                       │
                       ▼
                 Number & Date Grounding Check (every number/date must exist in facts_payload)
                       │ (on fail -> fallback to deterministic template)
                       ▼
                 ai_messages (persisted) / Assistant response (+ "informational, not financial advice")
```

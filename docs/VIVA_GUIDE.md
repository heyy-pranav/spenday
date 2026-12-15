# Viva & Examiner Guide (`docs/VIVA_GUIDE.md`)

## Plain-Language Explanations of Core Components

1. **Isolation Forest (Normal-Only Anomaly Detection):**
   Think of Isolation Forest as playing "20 questions" with random splits on your normal spending features (amount ratio, category z-score, burst rate, hour, merchant novelty). Normal everyday lunches sit inside dense clusters and take many random cuts to isolate. An unusual outlier (like a `10x` spike at 2 AM) sits far from the cluster and gets isolated in just a few splits — giving it a short average path length and a high anomaly score. We train it **only on normal spending** so it never memorizes synthetic attack shapes.

2. **TF-IDF + Logistic Regression (Transaction Categorization):**
   First, deterministic merchant rules match obvious brands (`Swiggy` -> `Food`, `Netflix` -> `Entertainment`). For everything else, we strip reference numbers/digits and convert text into **word n-grams + character n-grams** (TF-IDF) so even noisy typos (`Swigy*482`) map cleanly to category probabilities via Logistic Regression. Low-confidence predictions (`< 0.42`) ask the user `"Uncategorized, please confirm"`, and user corrections always win.

3. **Data-Size Aware Forecasting & Prediction Intervals (`p10 / p50 / p90`):**
   Depending on how many months of clean history exist, the forecaster picks the right tool: Holt-Winters seasonal smoothing (`>= 24` months), regularized Ridge regression on lag + rolling mean + festival flags (`6–23` months), or robust median run-rate (`< 6` months). Instead of a single misleading number, it outputs a `p10–p90` uncertainty band and compares itself via rolling-origin backtesting against naive last-month and 3-month moving average baselines.

4. **Grounded GenAI ("Compute First, Phrase Second"):**
   LLMs are great at phrasing English and terrible at arithmetic. So deterministic Python calculates every sum, forecast, health component, and goal delay first into a small JSON `facts_payload`. If an LLM key is set, the LLM only phrases that JSON, and a strict regex/number/date verifier rejects any response containing a number or date not in the facts payload — falling back to deterministic templates (`source='template'`).

---

## 15 Likely Examiner Questions & Crisp Answers

1. **Why train Isolation Forest on normal data only instead of supervised classification with synthetic anomalies?**
   Real anomalies are rare, unlabelled, and constantly changing. Training a supervised classifier on synthetic anomalies leaks our own injector assumptions and overfits to `I1`–`I9`, failing on unseen real anomalies.
2. **How do you prevent future data leakage in feature engineering?**
   `compute_causal_features()` sorts transactions strictly chronologically and updates rolling windows, category medians, and merchant history *after* computing transaction `i`'s features. Our pytest `test_causal_features_no_future_leakage` mutates future rows and asserts prior feature rows remain bit-for-bit identical.
3. **Why did you use a hybrid score (ML + personal baseline + rules) instead of ML alone?**
   ML captures multi-feature correlations (e.g., odd hour + new merchant + high z-score), whereas deterministic rules guarantee high-precision coverage on domain invariants like duplicate charges (`R2`) or 10x decimal slips (`R7`), setting a severity floor so a critical rule hit is never diluted.
4. **Does IsolationForest's `contamination` parameter affect continuous anomaly scores?**
   No! In `scikit-learn`, `contamination` only shifts the internal `offset_` used by `.predict()` (`-1`/`1`), not `.score_samples()`. We use `.score_samples()` scaled continuously and tune severity cutoffs on the validation split.
5. **Why is your precision around ~0.29 on the benchmark instead of 0.99?**
   Because `synth/normal.py` deliberately injects realistic noise (legitimate quarterly flights, festival spikes, merchant typos). A 0.99 score on toy data would indicate synthetic overfitting; we report false positives honestly and show how user feedback cuts them by `29.6%`.
6. **How does the feedback loop avoid overfitting or data leakage?**
   Marking `"This was me"` suppresses matching `(merchant, category, amount_band)` repeats and records labels; after `>= 30` labels, a lightweight `LogisticRegression` calibrator trains on an earlier slice and is evaluated on a strictly later time slice (`results/feedback_experiment.json`).
7. **Why do you need both a p-value (`p < 0.01`) AND an effect size (`KS >= 0.25`) for drift detection?**
   With large sample sizes, tiny irrelevant shifts produce `p < 0.01`. Requiring a meaningful KS statistic (`>= 0.25`) controls false alarms (`0.0` calibrated FAR on clean bootstrap resamples).
8. **How do you protect against prompt injection from transaction descriptions?**
   Merchant names are untrusted input: we strip control characters, truncate to 80 chars, wrap them inside `<UNTRUSTED_DATA>`, instruct the model to treat them as inert data, strip PII, and verify every output number/date against `facts_payload`.
9. **Why didn't you let the AI Assistant write SQL/Mongo queries?**
   Free-form text-to-SQL/NoSQL risks injection and IDOR leaks. Instead, the assistant calls 8 fixed read-only Python functions that always inject `user_id` from the server-verified session.
10. **What happens if no LLM API key is configured?**
    Zero degradation: `phrase_facts()` renders deterministic templates (`source='template'`) from the exact same `facts_payload`, and the Assistant reports `"AI assistant is not configured"` while still returning deterministic tool-cited figures.
11. **How do you handle Render's ephemeral filesystem for trained models?**
    Serialized `joblib` bundles are stored as BSON `Binary` blobs in MongoDB `model_registry` keyed by `(user_id, name, version, train_data_hash)` and lazily loaded into an in-memory cache.
12. **How do you keep Render startup fast within the health-check window?**
    Express binds `$PORT` immediately and exposes `/api/health`; zero ML training happens at import time or request startup, and the Python FastAPI sidecar warms asynchronously.
13. **How do you guarantee Simulation Lab data never corrupts real totals or ML training?**
    Injected rows carry `is_synthetic: 1` and `injection_run_id`. All Express queries (`/api/expenses`, `/api/analytics/*`) and ML pipelines filter `{ is_synthetic: { $ne: 1 } }`, proven by invariant hash checks against `docs/baseline.json`.
14. **Why does Spendora use Express + Python FastAPI instead of rewriting Express into FastAPI?**
    Rewriting Express would risk regressions on existing WebAuthn passkeys, OAuth2 PKCE, wallet photo storage, and existing routes. Proxying `/api/ai/*` from Express to a local FastAPI sidecar preserves 100% backwards compatibility while giving full Python scikit-learn/statsmodels/OpenAPI power.
15. **What is the biggest current limitation of your system?**
    The real database currently holds `24` expenses (`< 60` threshold), so the ML detector operates in cold-start persona mode (`"Learning from demo data"`) until a user accumulates 60+ real transactions over 2+ months.

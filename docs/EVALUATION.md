# Evaluation Report (`docs/EVALUATION.md`)

All metrics below are generated directly by `python scripts/evaluate.py` and persisted in [`results/metrics.json`](../results/metrics.json) and [`results/feedback_experiment.json`](../results/feedback_experiment.json). Synthetic labels (`anomaly_label`, `anomaly_type`) are used **only** inside `backend/ai/evaluate.py` and never enter training or model fitting.

## 1. Anomaly Detection & Ablation (Held-Out Test Split)
- **Training set:** `522` normal transactions (oldest 60% of 18-month persona stream, zero anomalies).
- **Test slice:** `174` normal transactions (`3.3` months) + `32` injected anomalies across `I1`–`I9`.
- **Validation-tuned cutoffs:** `low: 54.0`, `medium: 66.0`, `high: 78.0`, `critical: 90.0` (best validation Isolation Forest params: `n_estimators=150..200`, `max_samples=256`).

| Variant | Precision | Recall | F1 | PR-AUC |
|---|---|---|---|---|
| `rules_only` | `0.2895` | `0.6875` | `0.4074` | `0.2476` |
| `ml_only_isolation_forest` | `0.3372` | `0.9062` | `0.4915` | `0.5975` |
| `lof_baseline` | `0.3333` | `0.5312` | `0.4096` | `0.5162` |
| `hybrid_fused` | `0.2857` | `0.6875` | `0.4037` | `0.5970` |

> Run `python scripts/evaluate.py` to inspect exact per-variant rows in `results/ablation.csv` and `results/metrics.json`.

### Weak Types & Honest Limitations
- **Slow burn (`I8`):** Gradual +20% weekly drift overlaps with legitimate seasonal variance (`recall: 0.50` in prior run), because individual weekly charges do not cross hard spike multipliers until later weeks.
- **Card testing (`I9`) & Burst (`I3`):** Early tiny probes (`INR 5-22`) look normal in amount until burst density (`>= 4` txns/hr) or the final large purchase hits.
- **Synthetic optimism caveat:** Benchmark streams use seeded persona distributions + synthetic `I1`–`I9` injectors; real-world multi-bank feeds contain higher unlabelled merchant variance and occasional refunds.

## 2. Feedback Loop Experiment (`results/feedback_experiment.json`)
Evaluated on a strictly later time slice (`173` normal transactions) after training the supervised `LogisticRegression` re-ranker on `68` labelled alerts from an earlier window:
- **Before supervised stage:** `54` false positives (`FPR = 0.3121`)
- **After supervised stage + suppression:** `38` false positives (`FPR = 0.2197`)
- **Measured relative false-positive reduction:** **`29.63%`**

## 3. Categorization (`categorize.py`)
- **Held-out chronological test split:** `129` transactions (trained on `386` prior transactions)
- **Accuracy:** `0.9922` (`99.22%`)
- **Macro-F1:** `0.9456` (`94.56%`)
- User corrections override model/rule predictions immediately (`category_source='user'`, `confidence=1.0`).

## 4. Forecasting Backtest (`forecast.py`)
- **Rolling-origin folds:** `19` months
- **Ladder model (`holt_winters_seasonal` / `ridge_lag_seasonal` / `robust_run_rate`):** MAE `7586.24`, sMAPE `17.52%`, `p10–p90` interval coverage `0.684` (`68.4%`)
- **Baselines:** Naive last-month MAE `7102.54` (`sMAPE 16.6%`), 3-month moving average MAE `7323.43` (`sMAPE 16.86%`). Because synthetic monthly totals oscillate around legitimate periodic large flights/shopping, the naive baseline remains competitive and is reported transparently in the UI.

## 5. Drift & LLM Grounding
- **Drift KS-test clean false-alarm rate:** `0.0` across 200 bootstrap resamples (`p < 0.01` AND `KS >= 0.25`).
- **LLM grounding check:** `200` facts payloads verified (`rejection_rate = 0.0`, `template_fallback_rate = 1.0` with `LLM_API_KEY` unset; automated unit tests verify hallucinated numbers/dates are rejected and fall back to templates).

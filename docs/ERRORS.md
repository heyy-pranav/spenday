# Error & Issue Log (`docs/ERRORS.md`)

| Date | Area | Issue Observed | Root Cause | Resolution |
|---|---|---|---|---|
| 2026-12-15 | Phase 0 Tests | `frontend/tests/wallet.test.jsx` failed 1 of 2 assertions (`9012 4432 8810` vs `/5524/`) | Pre-existing uncommitted `WalletBifold.jsx` card stack ordering in `53090f6` | Preserved test untouched per policy (never weaken/skip tests); documented separately in `AUDIT.md` |
| 2026-12-15 | ML Evaluation | `No positive class found in y_true` warning in validation tuning | `generate_injection()` did not assign `txn_id`, causing `val_ids` mismatch | Assigned deterministic `sim_{atype}_{seed}_{idx}` `txn_id` in `backend/ai/synth/inject.py` |
| 2026-12-15 | ML Performance | `score_transactions` took ~30s during evaluation | Unbatched per-feature perturbation ran for every normal row too | Batched all 19 perturbed rows into 1 `forest.score_samples()` call and ran attribution only on flagged alerts |
| 2026-12-15 | Anomaly Rules | `R8` & `R3` caused ~57 false positives on normal synthetic month | `R8` fired on tiny daily lunches after a legitimate flight pushed MTD up; `R3` threshold too low for typoed merchants | Added `amt` materiality check to `R8`, raised `R3` threshold, tuned `low` cutoff on validation F1 |
| 2026-12-15 | Forecast Backtest | `p10–p90` interval coverage was `0.526` | In-sample residual std underestimated out-of-sample variance and `Ridge(alpha=2)` overfit 6 features | Simplified Ridge features to `[lag1, roll3, festival]` with `alpha=15` and wider out-of-sample spread (`coverage -> 0.684`) |

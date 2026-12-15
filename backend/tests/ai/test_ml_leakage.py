"""Unit and anti-leakage tests for ML categorization, anomaly detection, baselines, and forecasting."""

from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ai.anomaly import assert_normal_only_training, score_transactions, train_anomaly_detector
from ai.budget import compute_budget_status
from ai.categorize import categorize_transaction, train_and_evaluate_categorizer
from ai.features import compute_causal_features
from ai.forecast import compute_forecasts
from ai.goals import evaluate_goal
from ai.health import compute_health_score
from ai.advisor import advise_purchase
from ai.repo import AIRepository, InMemoryDB
from ai.service import prepare_training_rows, run_simulation_injection, train_user_models
from ai.synth.inject import INJECTION_CATALOG, generate_injection
from ai.synth.normal import generate_normal_transactions


def test_leakage_guard_rejects_injected_and_labelled_rows():
    normal = generate_normal_transactions(persona="early_career", months=4, seed=1)
    inj = generate_injection("I1", anchor_date="2026-12-10", seed=1)
    with pytest.raises(ValueError, match="Leakage violation"):
        assert_normal_only_training(normal + inj, allow_normal_persona=True)

    # Also test prepare_training_rows excludes synthetic rows even if inserted into expenses
    repo = AIRepository(InMemoryDB(), is_memory=True)
    for i in range(65):
        repo.db["expenses"].insert_one(
            {
                "user_id": "u_real",
                "description": f"Swiggy Lunch #{i}",
                "amount": 250.0,
                "category": "Food",
                "date": f"2026-{(i % 4) + 1:02d}-{(i % 25) + 1:02d}",
                "paymentMethod": "UPI",
                "is_synthetic": 0,
            }
        )
    repo.insert_synthetic_run("u_real", "I1", {}, inj)
    train_rows, cold_start, _ = prepare_training_rows(repo, "u_real")
    assert cold_start is False
    assert len(train_rows) == 65
    assert all(int(r.get("is_synthetic") or 0) != 1 for r in train_rows)
    assert all(not r.get("injection_run_id") for r in train_rows)


def test_causal_features_no_future_leakage():
    rows = generate_normal_transactions(persona="early_career", months=4, seed=7)
    df1, _ = compute_causal_features(rows)

    mutated = copy.deepcopy(rows)
    mutated[-1]["amount"] = 999999.0
    mutated[-2]["amount"] = 888888.0
    df2, _ = compute_causal_features(mutated)

    # Earlier rows must have identical features regardless of future mutations
    assert df1.iloc[:-2].equals(df2.iloc[:-2])


def test_categorization_held_out_and_user_override():
    rows = generate_normal_transactions(persona="early_career", months=10, seed=42)
    model, report = train_and_evaluate_categorizer(rows)
    assert report["accuracy"] >= 0.85
    assert report["test_count"] > 20

    # User override always takes ground-truth precedence
    res = categorize_transaction("Ambiguous Store 123", model=model, user_override="Health")
    assert res["category_pred"] == "Health"
    assert res["category_source"] == "user"
    assert res["category_conf"] == 1.0

    # Low-confidence nonsensical description falls back cleanly to confirm state
    unc = categorize_transaction("xqzvptlkqwerty", model=model)
    assert unc["category_source"] in ("model", "rule")
    if unc["needs_confirmation"]:
        assert unc["display_label"] == "Uncategorized, please confirm"


def test_rule_severity_floor_and_explainability():
    normal = generate_normal_transactions(persona="early_career", months=6, seed=10)
    bundle, _ = train_anomaly_detector(normal, cold_start=True, allow_normal_persona=True)
    inj = generate_injection("I7", intensity=1.5, anchor_date="2026-12-10", category="Food", baseline_median=300.0)
    scored = score_transactions(bundle, normal + inj, target_txn_ids={inj[0]["txn_id"]})
    assert len(scored) == 1
    alert = scored[0]
    assert alert["flagged"] is True
    assert alert["severity"] in ("high", "critical")
    assert len(alert["reasons_json"]) >= 1
    assert len(alert["top_features_json"]) == 3


def test_all_nine_injectors_and_exact_purge_preserves_baseline():
    repo = AIRepository(InMemoryDB(), is_memory=True)
    for i in range(10):
        repo.db["expenses"].insert_one(
            {
                "user_id": "u1",
                "description": f"Lunch {i}",
                "amount": 250.0,
                "category": "Food",
                "date": f"2026-11-{(i % 20) + 1:02d}",
                "paymentMethod": "UPI",
                "is_synthetic": 0,
            }
        )
    train_user_models(repo, "u1")
    cnt_before, hash_before = repo.compute_real_expenses_hash("u1")

    for atype in sorted(INJECTION_CATALOG.keys()):
        res = run_simulation_injection(repo, "u1", atype, intensity=1.2, anchor_date="2026-12-10")
        assert res["n_rows"] >= 1
        assert res["time_to_detect_s"] > 0
        # Real totals/hash remain untouched while simulation is active
        cnt_mid, hash_mid = repo.compute_real_expenses_hash("u1")
        assert cnt_mid == cnt_before
        assert hash_mid == hash_before

    purge_res = repo.purge_all_synthetic("u1")
    assert purge_res["deleted_expenses"] > 0
    assert repo.list_synthetic_expenses("u1") == []
    assert repo.list_alerts("u1") == []
    cnt_after, hash_after = repo.compute_real_expenses_hash("u1")
    assert cnt_after == cnt_before
    assert hash_after == hash_before


def test_deterministic_budget_forecast_health_goals_advisor():
    normal = generate_normal_transactions(persona="early_career", months=8, seed=21)
    fc = compute_forecasts(normal, ["Food", "Bills", "Shopping"], current_month="2026-12", as_of_day=15)
    assert fc["total_forecast"]["p10"] <= fc["total_forecast"]["p50"] <= fc["total_forecast"]["p90"]
    assert fc["backtest"]["folds"] >= 1

    budgets = [{"category": "Food", "month": "2026-12", "limit_amount": 3000.0, "alert_threshold_pct": 80.0}]
    b_stat = compute_budget_status(normal, budgets, month="2026-12", as_of_day=15)
    assert b_stat["total_limit"] == 3000.0

    health = compute_health_score(normal, b_stat, monthly_income=75000.0, emergency_savings=150000.0, month="2026-12")
    assert 0 <= health["score"] <= 100
    assert len(health["components"]) == 5

    g = evaluate_goal({"goal_id": "g1", "name": "Trip", "target_amount": 60000, "current_amount": 12000, "deadline": "2027-06-15"}, forecasted_free_cash=25000)
    assert g["required_monthly_saving"] > 0
    assert g["status"] == "on_track"

    adv = advise_purchase("Bike", 200000.0, 1, 75000.0, 45000.0, 5000.0, 150000.0, [{"goal_id": "g1", "name": "Trip", "target_amount": 60000, "current_amount": 12000}])
    assert adv["verdict"] == "avoid_now"
    assert adv["max_goal_delay_days"] > 0

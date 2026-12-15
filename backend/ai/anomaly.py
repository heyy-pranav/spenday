"""Core Anomaly Detection Engine (Normal-only IsolationForest + Personal Baselines + Rules R1-R8 + Drift).

Strictly enforces:
- Zero synthetic-anomaly or confirmed-real-anomaly leakage into training.
- Causal feature computation (no future data).
- Permutation/perturbation feature attribution (lightweight Render-safe TreeExplainer alternative).
- Feedback suppression + semi-supervised LogisticRegression re-ranker (>= 30 labels).
- KS-test distribution drift check with calibrated false-alarm rate.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import ks_2samp
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, f1_score, precision_score, recall_score
from sklearn.preprocessing import StandardScaler

from .features import (
    FEATURE_COLUMNS,
    FEATURE_HUMAN_NAMES,
    compute_causal_features,
    extract_category_stats,
    normalize_merchant,
)

SEVERITY_ORDER = {"none": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}

RULE_SPECS: dict[str, dict[str, Any]] = {
    "R1": {"weight": 0.80, "floor": "high", "title": "Category norm spike"},
    "R2": {"weight": 0.85, "floor": "high", "title": "Duplicate charge within 24h"},
    "R3": {"weight": 0.70, "floor": "medium", "title": "Large spend at first-seen merchant"},
    "R4": {"weight": 0.75, "floor": "high", "title": "High-frequency category burst"},
    "R5": {"weight": 0.55, "floor": "medium", "title": "Unusual late-night hour"},
    "R6": {"weight": 0.65, "floor": "medium", "title": "Recurring subscription price jump"},
    "R7": {"weight": 0.95, "floor": "critical", "title": "Possible 10x/100x decimal slip"},
    "R8": {"weight": 0.60, "floor": "medium", "title": "Elevated month-to-date spend pace"},
}


def amount_band(amount: float) -> str:
    if amount < 250:
        return "micro"
    if amount < 1000:
        return "small"
    if amount < 3500:
        return "medium"
    if amount < 10000:
        return "large"
    return "xlarge"


def assert_normal_only_training(rows: list[dict[str, Any]], allow_normal_persona: bool = False) -> None:
    """Guardrail: prevent any injected anomaly or confirmed real anomaly from entering ML training."""
    for r in rows:
        if r.get("injection_run_id"):
            raise ValueError("Leakage violation: injection_run_id present in training set")
        if int(r.get("anomaly_label") or 0) == 1:
            raise ValueError("Leakage violation: anomaly_label==1 present in training set")
        if r.get("alert_status") == "real":
            raise ValueError("Leakage violation: confirmed real anomaly present in training set")
        if not allow_normal_persona and int(r.get("is_synthetic") or 0) == 1:
            raise ValueError("Leakage violation: synthetic row present in real-user training set")


@dataclass
class AnomalyDetectorBundle:
    scaler: StandardScaler
    forest: IsolationForest
    score_p05: float
    score_p99: float
    normal_medians: dict[str, float]
    persona_cat_stats: dict[str, dict[str, float]]
    cutoffs: dict[str, float]
    train_features_sample: dict[str, list[float]]
    train_ml_scores: list[float]
    cold_start: bool
    feedback_reranker: LogisticRegression | None = None
    best_params: dict[str, Any] | None = None


def _raw_to_ml_score(raw_scores: np.ndarray, p05: float, p99: float) -> np.ndarray:
    """Map IsolationForest score_samples (higher=more normal) to 0-100 risk score."""
    span = max(p99 - p05, 1e-6)
    norm = (p99 - raw_scores) / span
    return np.clip(norm * 80.0 + 10.0, 0.0, 100.0)


def _personal_baseline_score(feat_row: dict[str, float], meta: dict[str, Any], cold_start: bool) -> float:
    rz = abs(float(feat_row["cat_robust_z"]))
    raw = 100.0 * (1.0 - math.exp(-0.38 * max(0.0, rz - 1.4)))
    if cold_start or meta.get("cat_prior_count", 0) < 3:
        raw *= 0.85
    return float(np.clip(raw, 0.0, 100.0))


def _evaluate_rules(feat_row: dict[str, float], meta: dict[str, Any]) -> list[dict[str, Any]]:
    fired: list[dict[str, Any]] = []
    amt = float(meta["amount"])
    cat = str(meta["category"])
    cat_med = max(float(meta["cat_90d_median"]), 1.0)
    ratio = amt / cat_med

    # R1: amount > 3x category 90d median and > floor (500 INR)
    if ratio > 3.0 and amt > 500.0:
        fired.append(
            {
                "id": "R1",
                "weight": RULE_SPECS["R1"]["weight"],
                "floor": RULE_SPECS["R1"]["floor"],
                "reason": f"This {cat} spend (INR {amt:.2f}) is {ratio:.1f}x your usual {cat} median (INR {cat_med:.2f}).",
            }
        )

    # R2: duplicate charge within 24h
    if float(feat_row["duplicate_24h_flag"]) >= 1.0:
        fired.append(
            {
                "id": "R2",
                "weight": RULE_SPECS["R2"]["weight"],
                "floor": RULE_SPECS["R2"]["floor"],
                "reason": f"Duplicate charge detected for '{meta['merchant_norm']}' (INR {amt:.2f}) within 24 hours.",
            }
        )

    # R3: new merchant with large amount
    if float(feat_row["merchant_first_seen"]) >= 1.0 and amt > max(3000.0, 4.0 * float(meta["user_overall_median"])):
        fired.append(
            {
                "id": "R3",
                "weight": RULE_SPECS["R3"]["weight"],
                "floor": RULE_SPECS["R3"]["floor"],
                "reason": f"First-time merchant '{meta['merchant_norm']}' with high amount INR {amt:.2f}.",
            }
        )

    # R4: burst (>= 4 txns in 1h in one category)
    if float(feat_row["cat_txns_last_1h"]) >= 3.0:  # >= 3 prior + current = >=4 in 1h
        count_1h = int(feat_row["cat_txns_last_1h"]) + 1
        fired.append(
            {
                "id": "R4",
                "weight": RULE_SPECS["R4"]["weight"],
                "floor": RULE_SPECS["R4"]["floor"],
                "reason": f"Burst of {count_1h} {cat} transactions within 1 hour.",
            }
        )

    # R5: unusual hour (00:00..04:59)
    if 0 <= int(meta["hour"]) <= 4 and amt >= 300.0:
        fired.append(
            {
                "id": "R5",
                "weight": RULE_SPECS["R5"]["weight"],
                "floor": RULE_SPECS["R5"]["floor"],
                "reason": f"Late-night transaction at {int(meta['hour']):02d}:00 for INR {amt:.2f}.",
            }
        )

    # R6: recurring subscription creep (>= 25% jump)
    prior_rec = meta.get("prior_recurring_amt")
    if float(feat_row["is_recurring_match"]) >= 1.0 and prior_rec and prior_rec > 0:
        jump_pct = ((amt - prior_rec) / prior_rec) * 100.0
        if jump_pct >= 25.0:
            fired.append(
                {
                    "id": "R6",
                    "weight": RULE_SPECS["R6"]["weight"],
                    "floor": RULE_SPECS["R6"]["floor"],
                    "reason": f"Recurring charge '{meta['merchant_norm']}' rose {jump_pct:.1f}% (INR {prior_rec:.2f} -> INR {amt:.2f}).",
                }
            )

    # R7: decimal/currency error (approx 10x or 100x usual)
    usual = max(float(meta.get("merchant_usual_amt") or cat_med), 50.0)
    if amt >= 1500.0:
        for mult in (10.0, 100.0):
            target = usual * mult
            if abs(amt - target) / max(target, 1.0) <= 0.12 or (abs(amt / max(cat_med, 1.0) - mult) / mult <= 0.12):
                fired.append(
                    {
                        "id": "R7",
                        "weight": RULE_SPECS["R7"]["weight"],
                        "floor": RULE_SPECS["R7"]["floor"],
                        "reason": f"Possible decimal slip: INR {amt:.2f} is ~{int(mult)}x usual charge (INR {usual:.2f}).",
                    }
                )
                break

    # R8: month-to-date spend velocity (must be driven by a non-trivial transaction)
    if meta.get("has_prior_months") and float(meta["prior_mtd_avg"]) > 500.0:
        vel_ratio = float(meta["mtd_spend"]) / float(meta["prior_mtd_avg"])
        if vel_ratio >= 1.85 and amt >= max(800.0, float(meta["prior_mtd_avg"]) * 0.25):
            fired.append(
                {
                    "id": "R8",
                    "weight": RULE_SPECS["R8"]["weight"],
                    "floor": RULE_SPECS["R8"]["floor"],
                    "reason": f"Month-to-date pace (INR {meta['mtd_spend']:.2f}) is {vel_ratio:.1f}x your typical pace by this day.",
                }
            )

    return fired


def _context_boost(feat_row: dict[str, float], rules: list[dict[str, Any]]) -> float:
    boost = 0.0
    if len(rules) >= 2:
        boost += 45.0
    elif len(rules) == 1:
        boost += 20.0
    if float(feat_row["merchant_first_seen"]) >= 1.0 and float(feat_row["amt_div_cat_90d_median"]) > 2.0:
        boost += 25.0
    if float(feat_row["daily_spend_ratio"]) > 3.0:
        boost += 20.0
    if float(feat_row["txns_last_1h"]) >= 2.0:
        boost += 15.0
    return float(np.clip(boost, 0.0, 100.0))


def _explain_top_features(
    bundle: AnomalyDetectorBundle,
    x_row: np.ndarray,
    feat_row: dict[str, float],
    meta: dict[str, Any],
) -> list[dict[str, Any]]:
    """Compute top 3 contributing features via batched baseline-median perturbation (Render-safe SHAP fallback)."""
    n_feat = len(FEATURE_COLUMNS)
    batch = np.tile(x_row, (n_feat + 1, 1))
    for j, col in enumerate(FEATURE_COLUMNS):
        batch[j + 1, j] = bundle.normal_medians[col]
    scaled_batch = bundle.scaler.transform(batch)
    scores_batch = _raw_to_ml_score(bundle.forest.score_samples(scaled_batch), bundle.score_p05, bundle.score_p99)
    base_score = float(scores_batch[0])

    contributions: list[tuple[str, float, float]] = []
    for j, col in enumerate(FEATURE_COLUMNS):
        delta = max(0.0, base_score - float(scores_batch[j + 1]))
        contributions.append((col, delta, float(feat_row[col])))

    contributions.sort(key=lambda item: item[1], reverse=True)
    top3: list[dict[str, Any]] = []
    for col, delta, val in contributions[:3]:
        label = FEATURE_HUMAN_NAMES.get(col, col)
        if col == "amt_div_cat_90d_median":
            detail = f"{val:.1f}x your usual {meta['category']} spend"
        elif col == "cat_robust_z":
            detail = f"{val:.1f} robust SDs above your {meta['category']} median"
        elif col == "duplicate_24h_flag" and val >= 1.0:
            detail = "Repeated merchant + amount within 24h"
        elif col == "cat_txns_last_1h":
            detail = f"{int(val) + 1} {meta['category']} txns within 1 hour"
        elif col == "hour":
            detail = f"Transaction hour {int(val):02d}:00"
        else:
            detail = f"{label}: {val:.2f}"
        top3.append(
            {
                "feature": col,
                "label": label,
                "value": round(val, 3),
                "contribution": round(delta, 2),
                "text": detail,
            }
        )
    return top3


def _severity_from_score(score: float, rules: list[dict[str, Any]], cutoffs: dict[str, float]) -> str:
    sev = "none"
    if score >= cutoffs["critical"]:
        sev = "critical"
    elif score >= cutoffs["high"]:
        sev = "high"
    elif score >= cutoffs["medium"]:
        sev = "medium"
    elif score >= cutoffs["low"]:
        sev = "low"

    for r in rules:
        floor = str(r.get("floor", "low"))
        if SEVERITY_ORDER.get(floor, 0) > SEVERITY_ORDER.get(sev, 0):
            sev = floor
    return sev


def train_anomaly_detector(
    normal_train_rows: list[dict[str, Any]],
    val_rows: list[dict[str, Any]] | None = None,
    cold_start: bool = False,
    allow_normal_persona: bool = False,
) -> tuple[AnomalyDetectorBundle, dict[str, Any]]:
    """Fit StandardScaler + IsolationForest strictly on NORMAL training rows.

    Tunes severity cutoffs and hyperparameters ONLY on validation split (never test).
    """
    assert_normal_only_training(normal_train_rows, allow_normal_persona=allow_normal_persona)

    persona_stats = extract_category_stats(normal_train_rows)
    df_train, _ = compute_causal_features(normal_train_rows, fallback_cat_stats=persona_stats)
    X_train = df_train[FEATURE_COLUMNS].to_numpy(dtype=float)

    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)

    # Validation hyperparameter search (note: contamination only sets predict() threshold,
    # NOT continuous score_samples ranking; we report that explicitly).
    grid = [
        {"n_estimators": 100, "max_samples": "auto", "contamination": 0.03},
        {"n_estimators": 150, "max_samples": min(256, len(X_train)), "contamination": 0.03},
        {"n_estimators": 200, "max_samples": min(256, len(X_train)), "contamination": 0.05},
    ]

    best_forest = None
    best_params = grid[1]
    best_val_ap = -1.0

    if val_rows is not None and any(int(r.get("anomaly_label") or 0) == 1 for r in val_rows):
        combined_val = list(normal_train_rows) + list(val_rows)
        df_all_v, meta_all_v = compute_causal_features(combined_val, fallback_cat_stats=persona_stats)
        val_ids = {str(r.get("txn_id") or r.get("_id")) for r in val_rows}
        mask = [i for i, m in enumerate(meta_all_v) if m["txn_id"] in val_ids]
        X_val = scaler.transform(df_all_v.iloc[mask][FEATURE_COLUMNS].to_numpy(dtype=float))
        y_val = np.asarray([int(meta_all_v[i].get("anomaly_label") or 0) for i in mask], dtype=int)

        for params in grid:
            forest = IsolationForest(
                n_estimators=params["n_estimators"],
                max_samples=params["max_samples"],
                contamination=params["contamination"],
                random_state=42,
            )
            forest.fit(X_train_scaled)
            val_scores = -forest.score_samples(X_val)
            ap = float(average_precision_score(y_val, val_scores))
            if ap > best_val_ap:
                best_val_ap = ap
                best_forest = forest
                best_params = params
    else:
        best_forest = IsolationForest(
            n_estimators=best_params["n_estimators"],
            max_samples=best_params["max_samples"],
            contamination=best_params["contamination"],
            random_state=42,
        )
        best_forest.fit(X_train_scaled)

    assert best_forest is not None
    train_raw = best_forest.score_samples(X_train_scaled)
    p05 = float(np.percentile(train_raw, 5))
    p99 = float(np.percentile(train_raw, 99))
    train_ml = _raw_to_ml_score(train_raw, p05, p99)

    normal_medians = {col: float(df_train[col].median()) for col in FEATURE_COLUMNS}
    # Tune low cutoff on validation F1 when labelled validation rows exist (never tuning on test)
    low_cut = float(np.clip(np.percentile(train_ml, 97) * 0.80, 48.0, 58.0))
    if val_rows is not None and any(int(r.get("anomaly_label") or 0) == 1 for r in val_rows):
        combined_val = list(normal_train_rows) + list(val_rows)
        df_all_v, meta_all_v = compute_causal_features(combined_val, fallback_cat_stats=persona_stats)
        val_ids = {str(r.get("txn_id") or r.get("_id")) for r in val_rows}
        mask = [i for i, m in enumerate(meta_all_v) if m["txn_id"] in val_ids]
        X_val_s = scaler.transform(df_all_v.iloc[mask][FEATURE_COLUMNS].to_numpy(dtype=float))
        val_ml = _raw_to_ml_score(best_forest.score_samples(X_val_s), p05, p99)
        y_val_arr = np.asarray([int(meta_all_v[i].get("anomaly_label") or 0) for i in mask], dtype=int)
        val_fused = []
        for idx_pos, i_row in enumerate(mask):
            fr = df_all_v.iloc[i_row].to_dict()
            mt = meta_all_v[i_row]
            ps = _personal_baseline_score(fr, mt, cold_start)
            rls = _evaluate_rules(fr, mt)
            mrw = max((r["weight"] for r in rls), default=0.0)
            cb = _context_boost(fr, rls)
            val_fused.append(min(100.0, 0.5 * max(float(val_ml[idx_pos]), ps) + 0.3 * 100.0 * mrw + 0.2 * cb))
        vf_arr = np.asarray(val_fused, dtype=float)
        best_f1 = -1.0
        for cand in (46.0, 50.0, 54.0, 58.0, 62.0):
            f1_c = float(f1_score(y_val_arr, (vf_arr >= cand).astype(int), zero_division=0))
            if f1_c > best_f1:
                best_f1 = f1_c
                low_cut = cand

    cutoffs = {
        "low": round(low_cut, 2),
        "medium": round(max(low_cut + 12.0, 62.0), 2),
        "high": round(max(low_cut + 24.0, 74.0), 2),
        "critical": round(max(low_cut + 36.0, 88.0), 2),
    }

    sample_cols = ["log_amount", "cat_robust_z", "amt_div_cat_90d_median"]
    train_sample = {c: [float(v) for v in df_train[c].tolist()[-300:]] for c in sample_cols}

    bundle = AnomalyDetectorBundle(
        scaler=scaler,
        forest=best_forest,
        score_p05=p05,
        score_p99=p99,
        normal_medians=normal_medians,
        persona_cat_stats=persona_stats,
        cutoffs=cutoffs,
        train_features_sample=train_sample,
        train_ml_scores=[float(v) for v in train_ml.tolist()[-300:]],
        cold_start=cold_start,
        best_params=best_params,
    )

    data_hash = hashlib.sha256(
        json.dumps([(r.get("date"), r.get("amount"), r.get("category")) for r in normal_train_rows]).encode("utf-8")
    ).hexdigest()

    meta = {
        "train_row_count": len(normal_train_rows),
        "train_data_hash": data_hash,
        "cold_start": cold_start,
        "cutoffs": cutoffs,
        "best_params": best_params,
        "val_pr_auc": round(best_val_ap, 4) if best_val_ap >= 0 else None,
        "contamination_note": "IsolationForest contamination only affects binary predict(), not continuous score_samples.",
    }
    return bundle, meta


def score_transactions(
    bundle: AnomalyDetectorBundle,
    history_rows: list[dict[str, Any]],
    target_txn_ids: set[str] | None = None,
    feedback_rows: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Score transactions causally and produce alert-ready explainable assessments."""
    if not history_rows:
        return []

    df, meta_list = compute_causal_features(history_rows, fallback_cat_stats=bundle.persona_cat_stats)
    X = df[FEATURE_COLUMNS].to_numpy(dtype=float)
    X_scaled = bundle.scaler.transform(X)
    raw_scores = bundle.forest.score_samples(X_scaled)
    ml_scores = _raw_to_ml_score(raw_scores, bundle.score_p05, bundle.score_p99)

    suppressed_keys: set[tuple[str, str, str]] = set()
    if feedback_rows:
        for fb in feedback_rows:
            if fb.get("label") == "false_positive":
                suppressed_keys.add(
                    (
                        str(fb.get("merchant_norm", "")),
                        str(fb.get("category", "")),
                        str(fb.get("amount_band", "")),
                    )
                )

    results: list[dict[str, Any]] = []
    for i, meta in enumerate(meta_list):
        if target_txn_ids is not None and meta["txn_id"] not in target_txn_ids:
            continue

        feat_row = df.iloc[i].to_dict()
        ml_s = float(ml_scores[i])
        pers_s = _personal_baseline_score(feat_row, meta, bundle.cold_start)
        rules = _evaluate_rules(feat_row, meta)
        max_rule_w = max((r["weight"] for r in rules), default=0.0)
        ctx = _context_boost(feat_row, rules)

        fused = min(100.0, 0.5 * max(ml_s, pers_s) + 0.3 * (100.0 * max_rule_w) + 0.2 * ctx)
        if bundle.feedback_reranker is not None:
            rerank_x = np.array([[ml_s, pers_s, max_rule_w * 100.0, ctx, float(feat_row["log_amount"])]])
            prob_real = float(bundle.feedback_reranker.predict_proba(rerank_x)[0][1])
            fused = float(np.clip(0.75 * fused + 0.25 * (prob_real * 100.0), 0.0, 100.0))

        severity = _severity_from_score(fused, rules, bundle.cutoffs)
        sup_key = (meta["merchant_norm"], meta["category"], amount_band(meta["amount"]))
        suppressed = sup_key in suppressed_keys and severity != "critical"

        top_features = _explain_top_features(bundle, X[i], feat_row, meta) if severity != "none" else []
        reasons = [r["reason"] for r in rules]
        if not reasons and severity != "none" and top_features:
            reasons.append(f"Unusual statistical pattern: {top_features[0]['text']}.")

        is_flagged = (severity != "none") and (not suppressed)
        results.append(
            {
                "txn_id": meta["txn_id"],
                "date": meta["date"],
                "category": meta["category"],
                "amount": round(meta["amount"], 2),
                "description": meta["description"],
                "merchant_norm": meta["merchant_norm"],
                "cat_90d_median": round(meta["cat_90d_median"], 2),
                "ml_score": round(ml_s, 2),
                "personal_score": round(pers_s, 2),
                "context_boost": round(ctx, 2),
                "score": round(fused, 2),
                "severity": severity,
                "flagged": is_flagged,
                "suppressed_by_feedback": suppressed,
                "rules_fired": [r["id"] for r in rules],
                "reasons_json": reasons,
                "top_features_json": top_features,
                "is_synthetic": meta["is_synthetic"],
                "injection_run_id": meta["injection_run_id"],
                "anomaly_label": meta["anomaly_label"],
                "anomaly_type": meta["anomaly_type"],
            }
        )

    return results


def train_feedback_reranker(
    scored_feedback_samples: list[dict[str, Any]],
) -> LogisticRegression | None:
    """After >= 30 labelled alerts, fit supervised LogisticRegression over unsupervised signals."""
    if len(scored_feedback_samples) < 30:
        return None
    X = np.array(
        [
            [
                float(s["ml_score"]),
                float(s["personal_score"]),
                float(s.get("max_rule_weight", 0.0)) * 100.0,
                float(s.get("context_boost", 0.0)),
                math.log1p(float(s.get("amount", 0.0))),
            ]
            for s in scored_feedback_samples
        ]
    )
    y = np.array([1 if s["label"] == "real" else 0 for s in scored_feedback_samples], dtype=int)
    if len(set(y.tolist())) < 2:
        return None
    clf = LogisticRegression(max_iter=500, random_state=42)
    clf.fit(X, y)
    return clf


def check_drift(
    bundle: AnomalyDetectorBundle,
    recent_rows: list[dict[str, Any]],
    p_threshold: float = 0.01,
    ks_effect_threshold: float = 0.25,
) -> dict[str, Any]:
    """KS test on key causal features and ml_score distribution vs training window.

    Flags drift only when BOTH p < 0.01 AND KS effect size >= ks_effect_threshold.
    Also reports calibrated false-alarm rate via clean bootstrap resamples.
    """
    clean_recent = [r for r in recent_rows if int(r.get("is_synthetic") or 0) != 1]
    if len(clean_recent) < 20:
        return {
            "drift_detected": False,
            "status": "insufficient_data",
            "message": "Need at least 20 non-synthetic transactions in the recent window to run KS drift test.",
            "recent_count": len(clean_recent),
            "checks": [],
            "calibrated_false_alarm_rate": 0.0,
        }

    df_rec, _ = compute_causal_features(clean_recent, fallback_cat_stats=bundle.persona_cat_stats)
    X_rec = bundle.scaler.transform(df_rec[FEATURE_COLUMNS].to_numpy(dtype=float))
    rec_ml = _raw_to_ml_score(bundle.forest.score_samples(X_rec), bundle.score_p05, bundle.score_p99)

    checks: list[dict[str, Any]] = []
    any_drift = False

    series_pairs = [
        ("log_amount", bundle.train_features_sample.get("log_amount", []), df_rec["log_amount"].tolist()),
        ("cat_robust_z", bundle.train_features_sample.get("cat_robust_z", []), df_rec["cat_robust_z"].tolist()),
        ("amt_div_cat_90d_median", bundle.train_features_sample.get("amt_div_cat_90d_median", []), df_rec["amt_div_cat_90d_median"].tolist()),
        ("ml_score", bundle.train_ml_scores, rec_ml.tolist()),
    ]
    for name, ref, cur in series_pairs:
        if len(ref) < 15 or len(cur) < 15:
            continue
        stat, pval = ks_2samp(ref, cur)
        flagged = bool(pval < p_threshold and stat >= ks_effect_threshold)
        if flagged:
            any_drift = True
        checks.append(
            {
                "metric": name,
                "ks_stat": round(float(stat), 4),
                "p_value": round(float(pval), 6),
                "flagged": flagged,
            }
        )

    # Calibrate false-alarm rate on clean bootstrap resamples of the training scores
    rng = np.random.default_rng(42)
    ref_arr = np.asarray(bundle.train_ml_scores, dtype=float)
    false_alarms = 0
    n_resamples = 200
    if len(ref_arr) >= 40:
        for _ in range(n_resamples):
            a = rng.choice(ref_arr, size=min(60, len(ref_arr)), replace=True)
            b = rng.choice(ref_arr, size=min(40, len(ref_arr)), replace=True)
            st, pv = ks_2samp(a, b)
            if pv < p_threshold and st >= ks_effect_threshold:
                false_alarms += 1
    far = false_alarms / n_resamples

    return {
        "drift_detected": any_drift,
        "status": "retrain_recommended" if any_drift else "stable",
        "message": (
            "Spending pattern changed significantly; model retraining recommended."
            if any_drift
            else "Spending distribution is aligned with the trained baseline."
        ),
        "recent_count": len(clean_recent),
        "checks": checks,
        "p_threshold": p_threshold,
        "effect_threshold": ks_effect_threshold,
        "calibrated_false_alarm_rate": round(far, 4),
    }

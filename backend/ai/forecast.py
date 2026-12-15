"""Data-size aware monthly expense forecaster with rolling-origin backtest and p10/p50/p90 bands."""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import date, datetime
from typing import Any

import numpy as np
from sklearn.linear_model import Ridge

try:
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
except Exception:
    ExponentialSmoothing = None  # pragma: no cover


def _clean_real_series(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        r
        for r in rows
        if not r.get("injection_run_id")
        and int(r.get("anomaly_label") or 0) != 1
        and r.get("alert_status") != "real"
        and (int(r.get("is_synthetic") or 0) != 1 or r.get("anomaly_label") == 0)
    ]


def _next_month_key(month_key: str) -> str:
    y, m = map(int, month_key.split("-"))
    if m == 12:
        return f"{y + 1:04d}-01"
    return f"{y:04d}-{m + 1:02d}"


def _days_in_month(month_key: str) -> int:
    y, m = map(int, month_key.split("-"))
    if m == 12:
        return 31
    return (date(y, m + 1, 1) - date(y, m, 1)).days


def _smape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    denom = np.abs(y_true) + np.abs(y_pred)
    mask = denom > 1e-6
    if not np.any(mask):
        return 0.0
    return float(np.mean(200.0 * np.abs(y_true[mask] - y_pred[mask]) / denom[mask]))


def _predict_ladder(history: list[float], month_keys: list[str], target_month: str) -> tuple[float, float, float, str]:
    """Select forecasting model based on history length and produce (p10, p50, p90, model_name)."""
    n = len(history)
    if n == 0:
        return 0.0, 0.0, 0.0, "empty"
    if n == 1:
        val = float(history[0])
        return round(max(0.0, val * 0.75), 2), round(val, 2), round(val * 1.25, 2), "robust_run_rate"

    arr = np.asarray(history, dtype=float)

    if n >= 24 and ExponentialSmoothing is not None:
        try:
            hw = ExponentialSmoothing(arr, trend=None, seasonal="add", seasonal_periods=12).fit(optimized=True)
            p50 = float(max(0.0, hw.forecast(1)[0]))
            resid_std = float(np.std(arr - hw.fittedvalues)) if len(arr) > 2 else float(np.std(arr) * 0.2)
            spread = max(1.45 * resid_std, float(np.std(arr[-6:])) * 1.1, p50 * 0.16)
            return round(max(0.0, p50 - spread), 2), round(p50, 2), round(p50 + spread, 2), "holt_winters_seasonal"
        except Exception:
            pass

    if n >= 6:
        # Regularized Ridge regression on lag-1, rolling-3 mean, and festival season indicator
        X_rows = []
        y_rows = []
        for i in range(2, n):
            mk = month_keys[i]
            m_num = int(mk.split("-")[1])
            roll3 = float(np.mean(arr[max(0, i - 3):i]))
            fest = 1.0 if m_num in (10, 11) else 0.0
            X_rows.append([arr[i - 1], roll3, fest])
            y_rows.append(arr[i])
        X_arr = np.asarray(X_rows, dtype=float)
        y_arr = np.asarray(y_rows, dtype=float)
        model = Ridge(alpha=15.0)
        model.fit(X_arr, y_arr)

        t_m = int(target_month.split("-")[1])
        t_feat = np.array([[arr[-1], float(np.mean(arr[-3:])), 1.0 if t_m in (10, 11) else 0.0]])
        p50 = float(max(0.0, model.predict(t_feat)[0]))
        med_recent = float(np.median(arr[-min(4, n):]))
        p50 = float(np.clip(p50, med_recent * 0.55, max(med_recent * 1.65, arr.max() * 1.1)))
        resid = y_arr - model.predict(X_arr)
        resid_std = float(np.std(resid)) if len(resid) > 1 else float(np.std(arr) * 0.25)
        spread = max(1.45 * resid_std, float(np.std(arr[-min(6, n):])) * 1.1, p50 * 0.18)
        return round(max(0.0, p50 - spread), 2), round(p50, 2), round(p50 + spread, 2), "ridge_lag_seasonal"

    # < 6 months: robust run-rate (median of recent months)
    med = float(np.median(arr[-min(4, n):]))
    mad = float(np.median(np.abs(arr - med)))
    band = max(1.2816 * 1.4826 * mad, med * 0.18)
    return round(max(0.0, med - band), 2), round(med, 2), round(med + band, 2), "robust_run_rate"


def backtest_series(history: list[float], month_keys: list[str]) -> dict[str, Any]:
    """Rolling-origin backtest comparing our ladder model vs naive last-month and 3m moving average."""
    n = len(history)
    if n < 4:
        return {
            "folds": 0,
            "winner": "robust_run_rate",
            "models": {
                "ladder": {"mae": 0.0, "smape": 0.0, "coverage": 1.0},
                "naive_last_month": {"mae": 0.0, "smape": 0.0},
                "moving_avg_3m": {"mae": 0.0, "smape": 0.0},
            },
        }

    start_fold = 3 if n < 8 else 6
    y_true: list[float] = []
    lad_pred: list[float] = []
    lad_cov: list[int] = []
    naive_pred: list[float] = []
    ma_pred: list[float] = []

    for i in range(start_fold, n):
        p10, p50, p90, _ = _predict_ladder(history[:i], month_keys[:i], month_keys[i])
        actual = float(history[i])
        y_true.append(actual)
        lad_pred.append(p50)
        lad_cov.append(1 if p10 <= actual <= p90 else 0)
        naive_pred.append(float(history[i - 1]))
        ma_pred.append(float(np.mean(history[max(0, i - 3):i])))

    yt = np.asarray(y_true, dtype=float)
    lp = np.asarray(lad_pred, dtype=float)
    np_ = np.asarray(naive_pred, dtype=float)
    mp = np.asarray(ma_pred, dtype=float)

    lad_mae = float(np.mean(np.abs(yt - lp)))
    naive_mae = float(np.mean(np.abs(yt - np_)))
    ma_mae = float(np.mean(np.abs(yt - mp)))

    scores = {"ladder": lad_mae, "naive_last_month": naive_mae, "moving_avg_3m": ma_mae}
    winner = min(scores, key=lambda k: scores[k])

    return {
        "folds": len(y_true),
        "winner": winner,
        "models": {
            "ladder": {
                "mae": round(lad_mae, 2),
                "smape": round(_smape(yt, lp), 2),
                "coverage": round(float(np.mean(lad_cov)), 3),
            },
            "naive_last_month": {
                "mae": round(naive_mae, 2),
                "smape": round(_smape(yt, np_), 2),
            },
            "moving_avg_3m": {
                "mae": round(ma_mae, 2),
                "smape": round(_smape(yt, mp), 2),
            },
        },
    }


def compute_forecasts(
    rows: list[dict[str, Any]],
    categories: list[str],
    current_month: str | None = None,
    as_of_day: int | None = None,
) -> dict[str, Any]:
    """Generate per-category and total forecasts for next month + rest of current month."""
    clean = _clean_real_series(rows)
    now = datetime.now()
    cur_m = current_month or now.strftime("%Y-%m")
    next_m = _next_month_key(cur_m)
    today_day = as_of_day or now.day

    monthly_cat: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    monthly_total: dict[str, float] = defaultdict(float)

    for r in clean:
        d = str(r.get("date") or "")
        if len(d) < 7:
            continue
        mk = d[:7]
        cat = str(r.get("category") or "Other")
        amt = float(r.get("amount") or 0.0)
        monthly_cat[cat][mk] += amt
        monthly_total[mk] += amt

    all_months = sorted({mk for mk in monthly_total.keys() if mk < cur_m})
    if not all_months and monthly_total:
        all_months = sorted(monthly_total.keys())

    days_total = _days_in_month(cur_m)
    day_frac = max(1, min(today_day, days_total)) / days_total
    spent_cur_total = monthly_total.get(cur_m, 0.0)

    total_hist = [monthly_total.get(m, 0.0) for m in all_months]
    t_p10, t_p50, t_p90, t_model = _predict_ladder(total_hist, all_months, next_m)
    total_bt = backtest_series(total_hist, all_months)

    # Rest of current month projection (blend actual pace and expected monthly baseline)
    pace_proj = spent_cur_total / max(day_frac, 0.1) if spent_cur_total > 0 else t_p50
    expected_cur_eom = 0.5 * pace_proj + 0.5 * t_p50 if t_p50 > 0 else pace_proj
    rest_of_month = round(max(0.0, expected_cur_eom - spent_cur_total), 2)

    by_category: list[dict[str, Any]] = []
    for cat in categories:
        hist = [monthly_cat[cat].get(m, 0.0) for m in all_months]
        p10, p50, p90, m_name = _predict_ladder(hist, all_months, next_m)
        cat_spent_cur = monthly_cat[cat].get(cur_m, 0.0)
        cat_rest = round(max(0.0, p50 - cat_spent_cur), 2)
        by_category.append(
            {
                "category": cat,
                "target_month": next_m,
                "p10": p10,
                "p50": p50,
                "p90": p90,
                "spent_current_month": round(cat_spent_cur, 2),
                "projected_rest_of_month": cat_rest,
                "model_name": m_name,
                "model_version": "1.0.0",
            }
        )

    return {
        "current_month": cur_m,
        "target_month": next_m,
        "history_months": len(all_months),
        "total_forecast": {
            "category": "TOTAL",
            "target_month": next_m,
            "p10": t_p10,
            "p50": t_p50,
            "p90": t_p90,
            "spent_current_month": round(spent_cur_total, 2),
            "projected_rest_of_month": rest_of_month,
            "projected_current_eom": round(spent_cur_total + rest_of_month, 2),
            "model_name": t_model,
            "model_version": "1.0.0",
        },
        "by_category": by_category,
        "backtest": total_bt,
    }

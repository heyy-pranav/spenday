"""Strictly causal feature engineering for transaction anomaly detection.

All features for transaction i are computed exclusively from transactions strictly
preceding i in chronological order (zero future leakage).
"""

from __future__ import annotations

import math
import re
from collections import defaultdict, deque
from datetime import datetime, timedelta
from typing import Any

import numpy as np
import pandas as pd

FEATURE_COLUMNS: list[str] = [
    "amount",
    "log_amount",
    "cat_zscore",
    "cat_robust_z",
    "amt_div_cat_90d_mean",
    "amt_div_cat_90d_median",
    "hour",
    "day_of_week",
    "days_since_last_cat",
    "merchant_first_seen",
    "merchant_freq_prior",
    "txns_last_1h",
    "txns_last_24h",
    "txns_last_7d",
    "cat_txns_last_1h",
    "daily_spend_ratio",
    "cat_month_share_prior",
    "is_recurring_match",
    "duplicate_24h_flag",
]

FEATURE_HUMAN_NAMES: dict[str, str] = {
    "amount": "Transaction amount",
    "log_amount": "Log transaction scale",
    "cat_zscore": "Category z-score",
    "cat_robust_z": "Deviation from personal category median",
    "amt_div_cat_90d_mean": "Ratio to 90-day category mean",
    "amt_div_cat_90d_median": "Ratio to 90-day category median",
    "hour": "Hour of day",
    "day_of_week": "Day of week",
    "days_since_last_cat": "Days since previous spend in category",
    "merchant_first_seen": "First-time merchant flag",
    "merchant_freq_prior": "Prior merchant frequency",
    "txns_last_1h": "Transactions in last 1 hour",
    "txns_last_24h": "Transactions in last 24 hours",
    "txns_last_7d": "Transactions in last 7 days",
    "cat_txns_last_1h": "Same-category burst in 1 hour",
    "daily_spend_ratio": "Daily spend vs typical day",
    "cat_month_share_prior": "Category share of month-to-date spend",
    "is_recurring_match": "Matches recurring subscription pattern",
    "duplicate_24h_flag": "Duplicate charge within 24 hours",
}


def normalize_merchant(text: str | None) -> str:
    s = str(text or "").lower().strip()
    s = re.sub(r"\[sim-[a-z0-9]+\]", " ", s)
    s = re.sub(r"#\d+", " ", s)
    s = re.sub(r"\b(upi|ref|txn|order|pay|pos|id)[:\-\s]*[a-z0-9]+\b", " ", s)
    s = re.sub(r"\d+", " ", s)
    s = re.sub(r"[^a-z\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    tokens = s.split()
    return " ".join(tokens[:3]) if tokens else "unknown"


def parse_txn_datetime(row: dict[str, Any]) -> datetime:
    ts = row.get("timestamp") or row.get("createdAt")
    date_str = str(row.get("date") or "")[:10]
    if isinstance(ts, datetime):
        if date_str and ts.strftime("%Y-%m-%d") == date_str:
            return ts.replace(tzinfo=None)
    elif isinstance(ts, str) and len(ts) >= 16:
        try:
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00")).replace(tzinfo=None)
            if not date_str or dt.strftime("%Y-%m-%d") == date_str:
                return dt
        except ValueError:
            pass
    if date_str:
        try:
            return datetime.strptime(date_str, "%Y-%m-%d").replace(hour=13, minute=0, second=0)
        except ValueError:
            pass
    return datetime(2026, 1, 1, 13, 0, 0)


def sort_chronologically(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        rows,
        key=lambda r: (
            str(r.get("date") or "")[:10],
            parse_txn_datetime(r).isoformat(),
            str(r.get("txn_id") or r.get("_id") or ""),
        ),
    )


def compute_causal_features(
    rows: list[dict[str, Any]],
    fallback_cat_stats: dict[str, dict[str, float]] | None = None,
) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    """Compute causal feature matrix X and rule-context metadata strictly from prior history.

    Input order does not leak future rows because we sort chronologically first and
    restore/track each row's txn_id in metadata.
    """
    ordered = sort_chronologically(rows)
    fallback_cat_stats = fallback_cat_stats or {}

    cat_history: dict[str, list[tuple[datetime, float]]] = defaultdict(list)
    all_amounts: list[float] = []
    last_cat_dt: dict[str, datetime] = {}
    merchant_history: dict[str, list[tuple[datetime, float]]] = defaultdict(list)
    recent_1h: deque[tuple[datetime, str]] = deque()
    recent_24h: deque[datetime] = deque()
    recent_7d: deque[datetime] = deque()

    daily_totals: dict[str, float] = defaultdict(float)
    month_totals: dict[str, float] = defaultdict(float)
    month_cat_totals: dict[tuple[str, str], float] = defaultdict(float)
    month_day_totals: dict[str, dict[int, float]] = defaultdict(lambda: defaultdict(float))

    feat_rows: list[dict[str, float]] = []
    meta_rows: list[dict[str, Any]] = []

    for idx, row in enumerate(ordered):
        dt = parse_txn_datetime(row)
        day_key = dt.strftime("%Y-%m-%d")
        month_key = dt.strftime("%Y-%m")
        cat = str(row.get("category") or "Other")
        amt = max(0.0, float(row.get("amount") or 0.0))
        merch = normalize_merchant(row.get("description"))

        # Evict expired sliding windows strictly before dt
        while recent_1h and (dt - recent_1h[0][0]) > timedelta(hours=1):
            recent_1h.popleft()
        while recent_24h and (dt - recent_24h[0]) > timedelta(hours=24):
            recent_24h.popleft()
        while recent_7d and (dt - recent_7d[0]) > timedelta(days=7):
            recent_7d.popleft()

        # Prior 90d category stats
        prior_cat = [a for t, a in cat_history[cat] if (dt - t) <= timedelta(days=90)]
        if len(prior_cat) < 3:
            prior_cat_all = [a for _, a in cat_history[cat]]
            prior_cat = prior_cat_all if prior_cat_all else []

        fb = fallback_cat_stats.get(cat, {})
        if len(prior_cat) >= 3:
            arr = np.asarray(prior_cat, dtype=float)
            cat_mean = float(np.mean(arr))
            cat_std = float(np.std(arr))
            cat_med = float(np.median(arr))
            cat_mad = float(np.median(np.abs(arr - cat_med)))
        elif fb:
            cat_mean = float(fb.get("mean", max(amt, 400.0)))
            cat_std = float(fb.get("std", max(cat_mean * 0.4, 100.0)))
            cat_med = float(fb.get("median", cat_mean))
            cat_mad = float(fb.get("mad", max(cat_med * 0.3, 80.0)))
        else:
            cat_mean = float(np.mean(all_amounts)) if all_amounts else max(amt, 400.0)
            cat_std = max(cat_mean * 0.45, 120.0)
            cat_med = float(np.median(all_amounts)) if all_amounts else cat_mean
            cat_mad = max(cat_med * 0.35, 90.0)

        scale_std = max(cat_std, cat_med * 0.15, 50.0)
        scale_mad = max(1.4826 * cat_mad, cat_med * 0.12, 45.0)
        cat_zscore = (amt - cat_mean) / scale_std
        cat_robust_z = (amt - cat_med) / scale_mad

        amt_div_mean = amt / max(cat_mean, 1.0)
        amt_div_med = amt / max(cat_med, 1.0)

        prev_cat_dt = last_cat_dt.get(cat)
        days_since = (dt - prev_cat_dt).total_seconds() / 86400.0 if prev_cat_dt else 30.0
        days_since = float(np.clip(days_since, 0.0, 90.0))

        m_hist = merchant_history.get(merch, [])
        merch_first_seen = 1.0 if len(m_hist) == 0 else 0.0
        merch_freq_prior = float(len(m_hist))

        txns_1h = float(len(recent_1h))
        txns_24h = float(len(recent_24h))
        txns_7d = float(len(recent_7d))
        cat_txns_1h = float(sum(1 for _, c in recent_1h if c == cat))

        prior_day_spent = daily_totals.get(day_key, 0.0) + amt
        completed_days = [v for d_k, v in daily_totals.items() if d_k < day_key]
        typical_daily = float(np.median(completed_days)) if completed_days else max(cat_med, 600.0)
        daily_spend_ratio = prior_day_spent / max(typical_daily, 100.0)

        m_total_prior = month_totals.get(month_key, 0.0)
        m_cat_prior = month_cat_totals.get((month_key, cat), 0.0)
        cat_month_share_prior = (m_cat_prior + amt) / max(m_total_prior + amt, 1.0)

        # Recurring detection: merchant seen >= 2 times separated by ~20-35 days
        prior_recurring_amt = None
        is_recurring = 0.0
        if len(m_hist) >= 2:
            gaps = [(m_hist[j][0] - m_hist[j - 1][0]).days for j in range(1, len(m_hist))]
            if any(20 <= g <= 38 for g in gaps):
                is_recurring = 1.0
                prior_recurring_amt = float(np.median([a for _, a in m_hist[-3:]]))

        # Duplicate within 24h: same normalized merchant and exact (or ~0.5%) amount
        dup_24h = 0.0
        for p_dt, p_amt in m_hist:
            if (dt - p_dt) <= timedelta(hours=24) and abs(p_amt - amt) <= max(1.0, amt * 0.005):
                dup_24h = 1.0
                break

        # Month-to-date pace up to day-of-month vs prior months at same day
        mtd_prior = sum(
            v for d, v in month_day_totals.get(month_key, {}).items() if d <= dt.day
        ) + amt
        prior_month_mtds = [
            sum(v for d, v in day_map.items() if d <= dt.day)
            for mk, day_map in month_day_totals.items()
            if mk < month_key
        ]
        prior_mtd_avg = float(np.mean(prior_month_mtds)) if prior_month_mtds else 0.0

        user_overall_med = float(np.median(all_amounts)) if all_amounts else max(cat_med, 400.0)
        merch_usual_amt = float(np.median([a for _, a in m_hist])) if m_hist else cat_med

        feat_rows.append(
            {
                "amount": amt,
                "log_amount": math.log1p(amt),
                "cat_zscore": float(np.clip(cat_zscore, -5.0, 25.0)),
                "cat_robust_z": float(np.clip(cat_robust_z, -5.0, 25.0)),
                "amt_div_cat_90d_mean": float(np.clip(amt_div_mean, 0.0, 50.0)),
                "amt_div_cat_90d_median": float(np.clip(amt_div_med, 0.0, 50.0)),
                "hour": float(dt.hour),
                "day_of_week": float(dt.weekday()),
                "days_since_last_cat": days_since,
                "merchant_first_seen": merch_first_seen,
                "merchant_freq_prior": merch_freq_prior,
                "txns_last_1h": txns_1h,
                "txns_last_24h": txns_24h,
                "txns_last_7d": txns_7d,
                "cat_txns_last_1h": cat_txns_1h,
                "daily_spend_ratio": float(np.clip(daily_spend_ratio, 0.0, 30.0)),
                "cat_month_share_prior": float(np.clip(cat_month_share_prior, 0.0, 1.0)),
                "is_recurring_match": is_recurring,
                "duplicate_24h_flag": dup_24h,
            }
        )

        meta_rows.append(
            {
                "txn_id": str(row.get("txn_id") or row.get("_id") or f"row_{idx}"),
                "date": day_key,
                "timestamp": dt.isoformat(),
                "hour": dt.hour,
                "category": cat,
                "amount": amt,
                "description": str(row.get("description") or ""),
                "merchant_norm": merch,
                "cat_90d_median": cat_med,
                "cat_90d_mean": cat_mean,
                "cat_prior_count": len(prior_cat),
                "user_overall_median": user_overall_med,
                "merchant_usual_amt": merch_usual_amt,
                "prior_recurring_amt": prior_recurring_amt,
                "mtd_spend": mtd_prior,
                "prior_mtd_avg": prior_mtd_avg,
                "has_prior_months": len(prior_month_mtds) >= 2,
                "is_synthetic": int(row.get("is_synthetic", 0)),
                "injection_run_id": row.get("injection_run_id"),
                "anomaly_label": row.get("anomaly_label"),
                "anomaly_type": row.get("anomaly_type"),
            }
        )

        # Update causal state AFTER computing features for transaction i
        cat_history[cat].append((dt, amt))
        all_amounts.append(amt)
        last_cat_dt[cat] = dt
        merchant_history[merch].append((dt, amt))
        recent_1h.append((dt, cat))
        recent_24h.append(dt)
        recent_7d.append(dt)
        daily_totals[day_key] += amt
        month_totals[month_key] += amt
        month_cat_totals[(month_key, cat)] += amt
        month_day_totals[month_key][dt.day] += amt

    df = pd.DataFrame(feat_rows, columns=FEATURE_COLUMNS)
    return df, meta_rows


def extract_category_stats(rows: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    """Compute per-category normal distribution summary (for cold-start persona fallback)."""
    by_cat: dict[str, list[float]] = defaultdict(list)
    for r in rows:
        if int(r.get("is_synthetic", 0)) == 1 and r.get("anomaly_label") == 1:
            continue
        by_cat[str(r.get("category") or "Other")].append(float(r.get("amount") or 0.0))
    stats: dict[str, dict[str, float]] = {}
    for cat, vals in by_cat.items():
        arr = np.asarray(vals, dtype=float)
        med = float(np.median(arr))
        mad = float(np.median(np.abs(arr - med)))
        stats[cat] = {
            "mean": float(np.mean(arr)),
            "std": float(np.std(arr)),
            "median": med,
            "mad": mad,
            "count": float(len(arr)),
        }
    return stats

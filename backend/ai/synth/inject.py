"""Attack-style synthetic anomaly injectors I1-I9 (evaluation & Simulation Lab ONLY).

Injected transactions ALWAYS carry is_synthetic=1, anomaly_label=1, anomaly_type=<I1..I9>.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import numpy as np

INJECTION_CATALOG: dict[str, dict[str, str]] = {
    "I1": {"name": "Spike", "desc": "Single transaction 5-15x the category norm"},
    "I2": {"name": "Duplicate charge", "desc": "Same merchant and exact amount twice within minutes"},
    "I3": {"name": "Burst", "desc": "8-20 rapid small transactions in 30-60 minutes in one category"},
    "I4": {"name": "New merchant, large amount", "desc": "Previously unseen merchant with large spend"},
    "I5": {"name": "Odd-hour spending", "desc": "Late-night cluster (01:00-03:30)"},
    "I6": {"name": "Subscription creep", "desc": "Recurring charge jumping 30-100%"},
    "I7": {"name": "Decimal slip", "desc": "Amount entered at 10x or 100x usual magnitude"},
    "I8": {"name": "Slow burn", "desc": "Category spend creeping up ~20% weekly over 6 weeks"},
    "I9": {"name": "Card-testing pattern", "desc": "Several tiny probes followed by one large transaction"},
}


def generate_injection(
    anomaly_type: str,
    intensity: float = 1.0,
    anchor_date: str | None = None,
    category: str = "Food",
    baseline_median: float = 400.0,
    seed: int = 101,
    user_id: str = "guest",
) -> list[dict[str, Any]]:
    """Produce synthetic anomalous transactions for a given injection type I1-I9."""
    atype = anomaly_type.upper().strip()
    if atype not in INJECTION_CATALOG:
        raise ValueError(f"Unsupported anomaly_type: {anomaly_type}")

    rng = np.random.default_rng(seed)
    scale = float(np.clip(intensity, 0.5, 2.5))
    base_dt = datetime.strptime(anchor_date[:10], "%Y-%m-%d") if anchor_date else datetime.now()
    date_str = base_dt.strftime("%Y-%m-%d")
    norm_amt = max(150.0, float(baseline_median))

    rows: list[dict[str, Any]] = []

    if atype == "I1":
        mult = float(rng.uniform(5.5, 13.5)) * scale
        rows.append(
            {
                "description": f"Swiggy Gourmet Feast [SIM-{atype}]",
                "amount": round(norm_amt * mult, 2),
                "category": category,
                "date": date_str,
                "timestamp": base_dt.replace(hour=19, minute=25, second=0).isoformat(),
                "paymentMethod": "Credit Card",
                "anomaly_label": 1,
                "anomaly_type": "I1",
            }
        )
    elif atype == "I2":
        amt = round(max(650.0, norm_amt * 1.4 * scale), 2)
        t0 = base_dt.replace(hour=14, minute=10, second=0)
        for k in range(2):
            ts = t0 + timedelta(minutes=k * 3)
            rows.append(
                {
                    "description": "Amazon Pay Merchant",
                    "amount": amt,
                    "category": "Shopping" if category == "Food" else category,
                    "date": date_str,
                    "timestamp": ts.isoformat(),
                    "paymentMethod": "UPI",
                    "anomaly_label": 1,
                    "anomaly_type": "I2",
                }
            )
    elif atype == "I3":
        n = int(np.clip(round(10 * scale), 8, 20))
        t0 = base_dt.replace(hour=16, minute=0, second=0)
        for k in range(n):
            ts = t0 + timedelta(minutes=int(k * (40 / n)))
            rows.append(
                {
                    "description": f"Micro Mart POS #{k + 1}",
                    "amount": round(float(rng.uniform(120.0, 260.0)), 2),
                    "category": category,
                    "date": date_str,
                    "timestamp": ts.isoformat(),
                    "paymentMethod": "UPI",
                    "anomaly_label": 1,
                    "anomaly_type": "I3",
                }
            )
    elif atype == "I4":
        amt = round(max(4500.0, norm_amt * 7.5 * scale), 2)
        rows.append(
            {
                "description": f"Velox Luxury Imports {int(rng.integers(100, 999))}",
                "amount": amt,
                "category": "Shopping",
                "date": date_str,
                "timestamp": base_dt.replace(hour=18, minute=40, second=0).isoformat(),
                "paymentMethod": "Credit Card",
                "anomaly_label": 1,
                "anomaly_type": "I4",
            }
        )
    elif atype == "I5":
        n = int(np.clip(round(3 * scale), 2, 5))
        t0 = base_dt.replace(hour=2, minute=5, second=0)
        for k in range(n):
            ts = t0 + timedelta(minutes=k * 14)
            rows.append(
                {
                    "description": f"Midnight Lounge Bar #{k + 1}",
                    "amount": round(float(rng.uniform(1400.0, 3200.0)) * scale, 2),
                    "category": "Entertainment",
                    "date": date_str,
                    "timestamp": ts.isoformat(),
                    "paymentMethod": "Credit Card",
                    "anomaly_label": 1,
                    "anomaly_type": "I5",
                }
            )
    elif atype == "I6":
        # Recurring Netflix subscription creeping +55%..+90%
        amt = round(649.0 * (1.0 + 0.65 * scale), 2)
        rows.append(
            {
                "description": "Netflix India",
                "amount": amt,
                "category": "Entertainment",
                "date": date_str,
                "timestamp": base_dt.replace(hour=9, minute=15, second=0).isoformat(),
                "paymentMethod": "Credit Card",
                "anomaly_label": 1,
                "anomaly_type": "I6",
            }
        )
    elif atype == "I7":
        # Decimal slip: 10x or 100x a typical coffee/lunch charge
        mult = 100.0 if scale >= 1.4 else 10.0
        base_charge = 350.0
        rows.append(
            {
                "description": "Swiggy Order Decimal Slip",
                "amount": round(base_charge * mult, 2),
                "category": category,
                "date": date_str,
                "timestamp": base_dt.replace(hour=13, minute=12, second=0).isoformat(),
                "paymentMethod": "UPI",
                "anomaly_label": 1,
                "anomaly_type": "I7",
            }
        )
    elif atype == "I8":
        # Slow burn: 6 weekly bumps of +20% each
        for wk in range(6):
            dt = base_dt - timedelta(days=(5 - wk) * 7)
            amt = round(norm_amt * (1.20 ** (wk + 1)) * (0.9 + 0.1 * scale), 2)
            rows.append(
                {
                    "description": f"Weekly Boutique Order W{wk + 1}",
                    "amount": amt,
                    "category": category,
                    "date": dt.strftime("%Y-%m-%d"),
                    "timestamp": dt.replace(hour=17, minute=30, second=0).isoformat(),
                    "paymentMethod": "Debit Card",
                    "anomaly_label": 1,
                    "anomaly_type": "I8",
                }
            )
    elif atype == "I9":
        t0 = base_dt.replace(hour=11, minute=0, second=0)
        for k in range(4):
            rows.append(
                {
                    "description": f"CardAuth Verify Probe #{k + 1}",
                    "amount": round(float(rng.uniform(5.0, 22.0)), 2),
                    "category": "Other",
                    "date": date_str,
                    "timestamp": (t0 + timedelta(minutes=k * 2)).isoformat(),
                    "paymentMethod": "Credit Card",
                    "anomaly_label": 1,
                    "anomaly_type": "I9",
                }
            )
        rows.append(
            {
                "description": "Global Electro Hub Checkout",
                "amount": round(max(6500.0, norm_amt * 11.0 * scale), 2),
                "category": "Shopping",
                "date": date_str,
                "timestamp": (t0 + timedelta(minutes=10)).isoformat(),
                "paymentMethod": "Credit Card",
                "anomaly_label": 1,
                "anomaly_type": "I9",
            }
        )

    for idx, r in enumerate(rows):
        r["user_id"] = user_id
        r["is_synthetic"] = 1
        r.setdefault("txn_id", f"sim_{atype}_{seed}_{idx}")
    return rows

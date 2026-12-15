"""Deterministic normal-spending persona generator (never contains anomalies).

Produces realistic 12-18 month spending streams with recurring bills, weekly groceries,
weekday lunches, weekend leisure, festival/exam bumps, legitimate large purchases,
merchant typos, and noisy category boundaries so ML models face realistic variance.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import numpy as np

PERSONA_CONFIGS: dict[str, dict[str, Any]] = {
    "early_career": {
        "monthly_income": 75000.0,
        "emergency_fund_months": 3.2,
        "rent": ("House Rent Transfer", 14000.0, 2, "Bills", "Net Banking"),
        "subs": [
            ("Netflix India", 649.0, 5, "Entertainment", "Credit Card"),
            ("Spotify Premium", 119.0, 8, "Entertainment", "UPI"),
            ("JioFiber Broadband", 999.0, 10, "Bills", "UPI"),
            ("Airtel Postpaid", 599.0, 12, "Bills", "UPI"),
        ],
        "food_lunch": (["Swiggy", "Zomato", "Office Cafeteria", "Udupi Sagar", "Chai Point"], 260.0, 95.0),
        "groceries": (["BigBasket", "Blinkit", "DMart", "Zepto Fresh"], 1350.0, 420.0),
        "transport": (["Uber Ride", "Metro Card", "Ola Auto", "Shell Fuel"], 320.0, 140.0),
        "shopping": (["Amazon India", "Myntra", "Flipkart", "Decathlon"], 1650.0, 750.0),
        "health": (["Apollo Pharmacy", "1mg Order", "Cult.fit", "Clinic Visit"], 650.0, 320.0),
        "other": (["Urban Company", "Courier Charge", "Bookstore", "Gift Shop"], 550.0, 250.0),
    },
    "student": {
        "monthly_income": 22000.0,
        "emergency_fund_months": 1.4,
        "rent": ("Hostel & Mess Fee", 5500.0, 3, "Bills", "UPI"),
        "subs": [
            ("Spotify Student", 59.0, 6, "Entertainment", "UPI"),
            ("Jio Recharge", 299.0, 14, "Bills", "UPI"),
        ],
        "food_lunch": (["Campus Canteen", "Zomato", "Swiggy", "Maggi Point"], 140.0, 55.0),
        "groceries": (["Blinkit", "Local Kirana", "DMart"], 520.0, 180.0),
        "transport": (["Metro Token", "BMTC Bus Pass", "Rapido Bike"], 110.0, 45.0),
        "shopping": (["Flipkart", "Amazon", "Stationery Mart"], 680.0, 310.0),
        "health": (["MedPlus Pharmacy", "Campus Clinic"], 280.0, 120.0),
        "other": (["Xerox & Print", "Exam Form Fee", "Library Fine"], 320.0, 150.0),
    },
    "freelancer": {
        "monthly_income": 95000.0,
        "emergency_fund_months": 4.5,
        "rent": ("Studio & Co-Work Rent", 18000.0, 1, "Bills", "Net Banking"),
        "subs": [
            ("Adobe Creative Cloud", 1675.0, 4, "Bills", "Credit Card"),
            ("Netflix India", 649.0, 7, "Entertainment", "Credit Card"),
            ("ACT Fibernet", 1299.0, 11, "Bills", "UPI"),
            ("Spotify Duo", 149.0, 15, "Entertainment", "UPI"),
        ],
        "food_lunch": (["Third Wave Coffee", "Swiggy", "Blue Tokai", "Zomato"], 420.0, 160.0),
        "groceries": (["BigBasket", "Nature's Basket", "Zepto"], 1750.0, 520.0),
        "transport": (["Uber Premier", "HP Petrol Pump", "Airport Cab"], 540.0, 260.0),
        "shopping": (["Amazon India", "Croma", "Uniqlo", "Nykaa"], 2200.0, 950.0),
        "health": (["Apollo Pharmacy", "Pharmeasy", "Dental Checkup"], 880.0, 390.0),
        "other": (["Cloud Hosting", "FedEx Shipping", "Client Coffee"], 850.0, 380.0),
    },
}

TYPO_VARIANTS = {
    "Swiggy": ["Swiggy", "SWIGGY*ORDER", "Swigy App", "Swiggy Instamart"],
    "Zomato": ["Zomato", "ZOMATO PAY", "Zomto Order", "Zomato Dining"],
    "Amazon India": ["Amazon India", "AMZN*PAY", "Amzon Retail", "Amazon Pay"],
    "Uber Ride": ["Uber Ride", "UBER*TRIP", "Uber India", "Uber Auto"],
    "BigBasket": ["BigBasket", "BIGBASKET*GROC", "Big Baskt"],
    "Flipkart": ["Flipkart", "FLIPKART*PAY", "Flipkrt"],
}


def _apply_merchant_noise(rng: np.random.Generator, name: str) -> str:
    if name in TYPO_VARIANTS and rng.random() < 0.25:
        return str(rng.choice(TYPO_VARIANTS[name]))
    if rng.random() < 0.12:
        return f"{name} #{int(rng.integers(100, 999))}"
    return name


def generate_normal_transactions(
    persona: str = "early_career",
    months: int = 14,
    seed: int = 42,
    end_date: str | None = None,
    user_id: str = "demo",
) -> list[dict[str, Any]]:
    """Generate deterministic normal spending history for the requested persona."""
    cfg = PERSONA_CONFIGS.get(persona, PERSONA_CONFIGS["early_career"])
    rng = np.random.default_rng(seed)

    if end_date:
        end_dt = datetime.strptime(end_date[:10], "%Y-%m-%d")
    else:
        end_dt = datetime(2026, 12, 14)

    start_dt = (end_dt.replace(day=1) - timedelta(days=max(1, months - 1) * 30)).replace(day=1)
    rows: list[dict[str, Any]] = []
    idx = 0

    cur = start_dt
    seen_months: set[str] = set()
    while cur <= end_dt:
        month_key = cur.strftime("%Y-%m")
        day = cur.day
        dow = cur.weekday()  # 0=Mon..6=Sun

        # Fixed-day rent + slight electricity/maintenance variance once a month
        rent_name, rent_amt, rent_day, rent_cat, rent_pm = cfg["rent"]
        if day == rent_day:
            rows.append(
                {
                    "txn_id": f"norm_{persona}_{idx}",
                    "user_id": user_id,
                    "description": rent_name,
                    "amount": round(float(rent_amt * rng.uniform(0.99, 1.02)), 2),
                    "category": rent_cat,
                    "date": cur.strftime("%Y-%m-%d"),
                    "timestamp": cur.replace(hour=10, minute=int(rng.integers(5, 50))).isoformat(),
                    "paymentMethod": rent_pm,
                    "is_synthetic": 1,
                    "anomaly_label": 0,
                    "anomaly_type": None,
                }
            )
            idx += 1

        # Subscriptions on fixed days
        for sub_name, sub_amt, sub_day, sub_cat, sub_pm in cfg["subs"]:
            if day == sub_day:
                rows.append(
                    {
                        "txn_id": f"norm_{persona}_{idx}",
                        "user_id": user_id,
                        "description": sub_name,
                        "amount": round(float(sub_amt), 2),
                        "category": sub_cat,
                        "date": cur.strftime("%Y-%m-%d"),
                        "timestamp": cur.replace(hour=9, minute=int(rng.integers(1, 55))).isoformat(),
                        "paymentMethod": sub_pm,
                        "is_synthetic": 1,
                        "anomaly_label": 0,
                        "anomaly_type": None,
                    }
                )
                idx += 1

        # Weekday lunch (Mon-Fri, ~68% chance)
        if dow < 5 and rng.random() < 0.68:
            merchants, mean, std = cfg["food_lunch"]
            amt = float(np.clip(rng.normal(mean, std), mean * 0.45, mean * 2.1))
            rows.append(
                {
                    "txn_id": f"norm_{persona}_{idx}",
                    "user_id": user_id,
                    "description": _apply_merchant_noise(rng, str(rng.choice(merchants))),
                    "amount": round(amt, 2),
                    "category": "Food",
                    "date": cur.strftime("%Y-%m-%d"),
                    "timestamp": cur.replace(hour=int(rng.integers(12, 15)), minute=int(rng.integers(0, 59))).isoformat(),
                    "paymentMethod": str(rng.choice(["UPI", "UPI", "Cash", "Debit Card"])),
                    "is_synthetic": 1,
                    "anomaly_label": 0,
                    "anomaly_type": None,
                }
            )
            idx += 1

        # Weekly groceries (Sat or Sun)
        if dow == 5 and rng.random() < 0.85:
            merchants, mean, std = cfg["groceries"]
            amt = float(np.clip(rng.normal(mean, std), mean * 0.4, mean * 2.0))
            rows.append(
                {
                    "txn_id": f"norm_{persona}_{idx}",
                    "user_id": user_id,
                    "description": _apply_merchant_noise(rng, str(rng.choice(merchants))),
                    "amount": round(amt, 2),
                    "category": "Food",
                    "date": cur.strftime("%Y-%m-%d"),
                    "timestamp": cur.replace(hour=int(rng.integers(10, 19)), minute=int(rng.integers(0, 59))).isoformat(),
                    "paymentMethod": str(rng.choice(["UPI", "Debit Card", "Credit Card"])),
                    "is_synthetic": 1,
                    "anomaly_label": 0,
                    "anomaly_type": None,
                }
            )
            idx += 1

        # Transport (~45% of days)
        if rng.random() < 0.45:
            merchants, mean, std = cfg["transport"]
            amt = float(np.clip(rng.normal(mean, std), 40.0, mean * 2.4))
            rows.append(
                {
                    "txn_id": f"norm_{persona}_{idx}",
                    "user_id": user_id,
                    "description": _apply_merchant_noise(rng, str(rng.choice(merchants))),
                    "amount": round(amt, 2),
                    "category": "Transport",
                    "date": cur.strftime("%Y-%m-%d"),
                    "timestamp": cur.replace(hour=int(rng.integers(8, 21)), minute=int(rng.integers(0, 59))).isoformat(),
                    "paymentMethod": str(rng.choice(["UPI", "Cash", "Credit Card"])),
                    "is_synthetic": 1,
                    "anomaly_label": 0,
                    "anomaly_type": None,
                }
            )
            idx += 1

        # Shopping / Entertainment / Health / Other with festival & exam bumps
        is_festival = cur.month in (10, 11)
        shop_prob = 0.22 if is_festival else 0.12
        if rng.random() < shop_prob:
            merchants, mean, std = cfg["shopping"]
            bump = 1.35 if is_festival else 1.0
            # Occasional category-mixed noise (10% tagged Other)
            cat = "Other" if rng.random() < 0.08 else "Shopping"
            amt = float(np.clip(rng.normal(mean * bump, std), 180.0, mean * 2.6))
            rows.append(
                {
                    "txn_id": f"norm_{persona}_{idx}",
                    "user_id": user_id,
                    "description": _apply_merchant_noise(rng, str(rng.choice(merchants))),
                    "amount": round(amt, 2),
                    "category": cat,
                    "date": cur.strftime("%Y-%m-%d"),
                    "timestamp": cur.replace(hour=int(rng.integers(11, 22)), minute=int(rng.integers(0, 59))).isoformat(),
                    "paymentMethod": str(rng.choice(["Credit Card", "UPI", "Debit Card"])),
                    "is_synthetic": 1,
                    "anomaly_label": 0,
                    "anomaly_type": None,
                }
            )
            idx += 1

        # Weekend Entertainment
        if dow >= 4 and rng.random() < 0.35:
            rows.append(
                {
                    "txn_id": f"norm_{persona}_{idx}",
                    "user_id": user_id,
                    "description": str(rng.choice(["PVR Cinemas", "BookMyShow", "Steam Games", "Bowling Alley"])),
                    "amount": round(float(np.clip(rng.normal(520.0, 210.0), 150.0, 1400.0)), 2),
                    "category": "Entertainment",
                    "date": cur.strftime("%Y-%m-%d"),
                    "timestamp": cur.replace(hour=int(rng.integers(16, 22)), minute=int(rng.integers(0, 59))).isoformat(),
                    "paymentMethod": str(rng.choice(["UPI", "Credit Card"])),
                    "is_synthetic": 1,
                    "anomaly_label": 0,
                    "anomaly_type": None,
                }
            )
            idx += 1

        # Health / Other periodic expenses
        if rng.random() < 0.08:
            merchants, mean, std = cfg["health"]
            rows.append(
                {
                    "txn_id": f"norm_{persona}_{idx}",
                    "user_id": user_id,
                    "description": str(rng.choice(merchants)),
                    "amount": round(float(np.clip(rng.normal(mean, std), 80.0, mean * 2.2)), 2),
                    "category": "Health",
                    "date": cur.strftime("%Y-%m-%d"),
                    "timestamp": cur.replace(hour=int(rng.integers(9, 20)), minute=int(rng.integers(0, 59))).isoformat(),
                    "paymentMethod": str(rng.choice(["UPI", "Cash"])),
                    "is_synthetic": 1,
                    "anomaly_label": 0,
                    "anomaly_type": None,
                }
            )
            idx += 1

        # Occasional legitimate large purchase (quarterly travel/gadget) so detector sees natural big spends
        if month_key not in seen_months:
            seen_months.add(month_key)
            if cur.month in (4, 8, 11) and rng.random() < 0.7:
                rows.append(
                    {
                        "txn_id": f"norm_{persona}_{idx}",
                        "user_id": user_id,
                        "description": str(rng.choice(["IndiGo Flight Booking", "Annual Health Check", "MakeMyTrip Hotel"])),
                        "amount": round(float(rng.uniform(4200.0, 7800.0)), 2),
                        "category": str(rng.choice(["Transport", "Health"])),
                        "date": cur.replace(day=min(20, max(10, day))).strftime("%Y-%m-%d"),
                        "timestamp": cur.replace(hour=15, minute=20).isoformat(),
                        "paymentMethod": "Credit Card",
                        "is_synthetic": 1,
                        "anomaly_label": 0,
                        "anomaly_type": None,
                    }
                )
                idx += 1

            # Occasional minor fee/utility or small refund-like offset (still positive spend in Spendora schema)
            if rng.random() < 0.35:
                merchants, mean, std = cfg["other"]
                rows.append(
                    {
                        "txn_id": f"norm_{persona}_{idx}",
                        "user_id": user_id,
                        "description": str(rng.choice(merchants)),
                        "amount": round(float(np.clip(rng.normal(mean, std), 100.0, mean * 2.0)), 2),
                        "category": "Other",
                        "date": cur.strftime("%Y-%m-%d"),
                        "timestamp": cur.replace(hour=14, minute=10).isoformat(),
                        "paymentMethod": "UPI",
                        "is_synthetic": 1,
                        "anomaly_label": 0,
                        "anomaly_type": None,
                    }
                )
                idx += 1

        cur += timedelta(days=1)

    rows.sort(key=lambda r: (r["date"], r["timestamp"], r["txn_id"]))
    return rows

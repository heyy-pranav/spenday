"""Transaction categorization pipeline: merchant rules + TF-IDF (word+char) + LogisticRegression.

User-corrected categories are treated as ground truth and override the model.
Predictions below confidence threshold are flagged "Uncategorized, please confirm".
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.pipeline import FeatureUnion

from .repo import AIRepository

CONFIDENCE_THRESHOLD = 0.42

MERCHANT_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(swiggy|zomato|ubereats|dominos|kfc|mcdonald|starbucks|chai|cafe|coffee|dinner|lunch|breakfast|biryani|bigbasket|blinkit|zepto|dmart|grocery|canteen|mess)\b"), "Food"),
    (re.compile(r"\b(uber|ola|rapido|metro|bmtc|bus|train|irctc|flight|indigo|airindia|fuel|petrol|diesel|shell|hpcl|cab|auto|parking|toll|travelling|travel)\b"), "Transport"),
    (re.compile(r"\b(amazon|amzn|amzon|flipkart|flipkrt|myntra|ajio|nykaa|croma|decathlon|uniqlo|mall|footwear|watch|shop|boutique|electronics|mart)\b"), "Shopping"),
    (re.compile(r"\b(rent|electricity|electric|water|broadband|jiofiber|airtel|act\s*fiber|postpaid|recharge|gas\s*bill|wifi|phone|utility|internet|hosting)\b"), "Bills"),
    (re.compile(r"\b(netflix|spotify|prime\s*video|hotstar|pvr|inox|bookmyshow|steam|playstation|freefire|cinema|movie|bowling|lounge)\b"), "Entertainment"),
    (re.compile(r"\b(apollo|pharmeasy|1mg|medplus|pharmacy|clinic|hospital|doctor|dental|tablet|cough|cold|health|cult\.?fit|gym)\b"), "Health"),
]


def normalize_description(text: str | None) -> str:
    s = str(text or "").lower().strip()
    s = re.sub(r"\[sim-[a-z0-9]+\]", " ", s)
    s = re.sub(r"\b(upi|utr|ref|rrn|txn|order|paytm|gpay|phonepe)[:/\-\s#]*[a-z0-9]*\b", " ", s)
    s = re.sub(r"\d+", " ", s)
    s = re.sub(r"[^a-z\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def match_merchant_rule(description: str) -> str | None:
    norm = normalize_description(description)
    for pat, cat in MERCHANT_RULES:
        if pat.search(norm):
            return cat
    return None


class CategoryClassifier:
    """Wrapper holding TF-IDF union + calibrated LogisticRegression."""

    def __init__(self) -> None:
        self.vectorizer = FeatureUnion(
            [
                ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=4000)),
                ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2, max_features=4000)),
            ]
        )
        self.clf = LogisticRegression(max_iter=1000, C=2.0, class_weight="balanced", random_state=42)
        self.classes_: list[str] = []

    def fit(self, descriptions: list[str], categories: list[str]) -> "CategoryClassifier":
        cleaned = [normalize_description(d) or "misc" for d in descriptions]
        X = self.vectorizer.fit_transform(cleaned)
        self.clf.fit(X, categories)
        self.classes_ = list(self.clf.classes_)
        return self

    def predict_batch(self, descriptions: list[str]) -> list[tuple[str, float]]:
        if not self.classes_:
            return [("Other", 0.0) for _ in descriptions]
        cleaned = [normalize_description(d) or "misc" for d in descriptions]
        X = self.vectorizer.transform(cleaned)
        probs = self.clf.predict_proba(X)
        out: list[tuple[str, float]] = []
        for p in probs:
            idx = int(np.argmax(p))
            out.append((str(self.classes_[idx]), float(p[idx])))
        return out


def train_and_evaluate_categorizer(rows: list[dict[str, Any]]) -> tuple[CategoryClassifier, dict[str, Any]]:
    """Chronological 60/20/20 split training + held-out test evaluation report."""
    clean_rows = [
        r for r in rows
        if int(r.get("anomaly_label") or 0) == 0 and r.get("description") and r.get("category")
    ]
    clean_rows.sort(key=lambda r: (str(r.get("date") or ""), str(r.get("txn_id") or "")))
    n = len(clean_rows)
    split_train = max(1, int(n * 0.6))
    split_val = max(split_train + 1, int(n * 0.8))

    train_rows = clean_rows[:split_train]
    test_rows = clean_rows[split_val:] if split_val < n else clean_rows[split_train:]

    model = CategoryClassifier().fit(
        [str(r["description"]) for r in train_rows],
        [str(r["category"]) for r in train_rows],
    )

    y_true = [str(r["category"]) for r in test_rows]
    preds = []
    for r in test_rows:
        rule_cat = match_merchant_rule(str(r["description"]))
        if rule_cat:
            preds.append(rule_cat)
        else:
            ml_cat, _ = model.predict_batch([str(r["description"])])[0]
            preds.append(ml_cat)

    labels = sorted(set(y_true) | set(preds))
    acc = float(accuracy_score(y_true, preds)) if y_true else 0.0
    macro_f1 = float(f1_score(y_true, preds, average="macro", zero_division=0)) if y_true else 0.0
    per_cat = classification_report(y_true, preds, labels=labels, output_dict=True, zero_division=0) if y_true else {}
    cm = confusion_matrix(y_true, preds, labels=labels).tolist() if y_true else []

    # Also refit on train+val for production deployment artifact (never tuning on test)
    prod_rows = clean_rows[:split_val] if split_val < n else clean_rows
    prod_model = CategoryClassifier().fit(
        [str(r["description"]) for r in prod_rows],
        [str(r["category"]) for r in prod_rows],
    )
    data_hash = hashlib.sha256(
        json.dumps([(r.get("description"), r.get("category"), r.get("date")) for r in prod_rows]).encode("utf-8")
    ).hexdigest()

    report = {
        "train_count": len(train_rows),
        "test_count": len(test_rows),
        "accuracy": round(acc, 4),
        "macro_f1": round(macro_f1, 4),
        "labels": labels,
        "per_category": per_cat,
        "confusion_matrix": cm,
        "data_hash": data_hash,
        "note": "Combined merchant rules + TF-IDF(word+char) + LogisticRegression on chronological test split.",
    }
    return prod_model, report


def categorize_transaction(
    description: str,
    model: CategoryClassifier | None = None,
    user_override: str | None = None,
    repo: AIRepository | None = None,
    user_id: str | None = None,
    txn_id: str | None = None,
) -> dict[str, Any]:
    """Predict category and confidence; honor user override as ground truth."""
    if user_override and user_override.strip():
        res = {
            "category_pred": user_override.strip(),
            "category_conf": 1.0,
            "category_source": "user",
            "needs_confirmation": False,
            "display_label": user_override.strip(),
        }
    else:
        rule_cat = match_merchant_rule(description)
        if rule_cat:
            res = {
                "category_pred": rule_cat,
                "category_conf": 0.96,
                "category_source": "rule",
                "needs_confirmation": False,
                "display_label": rule_cat,
            }
        elif model is not None:
            cat, conf = model.predict_batch([description])[0]
            uncertain = conf < CONFIDENCE_THRESHOLD
            res = {
                "category_pred": "Other" if uncertain else cat,
                "category_conf": round(conf, 4),
                "category_source": "model",
                "needs_confirmation": uncertain,
                "display_label": "Uncategorized, please confirm" if uncertain else cat,
            }
        else:
            res = {
                "category_pred": "Other",
                "category_conf": 0.25,
                "category_source": "model",
                "needs_confirmation": True,
                "display_label": "Uncategorized, please confirm",
            }

    if repo is not None and user_id and txn_id:
        repo.upsert_transaction_ai(
            user_id,
            {
                "txn_id": txn_id,
                "category_pred": res["category_pred"],
                "category_conf": res["category_conf"],
                "category_source": res["category_source"],
                "is_synthetic": 0,
            },
        )
    return res

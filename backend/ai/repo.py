"""Parameterized repository layer for Spendora AI (MongoDB + InMemory test double).

All database access for the ai/ package lives here. No raw SQL/NoSQL string interpolation,
strict user_id scoping on every AI collection, and whitelisted sort fields.
"""

from __future__ import annotations

import copy
import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from bson import Binary, ObjectId
from pymongo import ASCENDING, DESCENDING, MongoClient

from .config import get_settings
from .schema.migrator import run_migrations

SORT_WHITELIST = {
    "date_desc": [("date", DESCENDING), ("createdAt", DESCENDING)],
    "date_asc": [("date", ASCENDING), ("createdAt", ASCENDING)],
    "amount_desc": [("amount", DESCENDING)],
    "amount_asc": [("amount", ASCENDING)],
    "score_desc": [("score", DESCENDING), ("created_at", DESCENDING)],
    "created_desc": [("created_at", DESCENDING)],
}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def _serialize_doc(doc: dict[str, Any] | None) -> dict[str, Any] | None:
    if doc is None:
        return None
    out: dict[str, Any] = {}
    for k, v in doc.items():
        if isinstance(v, ObjectId):
            out[k] = str(v)
        elif isinstance(v, datetime):
            out[k] = v.isoformat()
        elif isinstance(v, (bytes, bytearray, Binary)):
            out[k] = bytes(v)
        else:
            out[k] = v
    return out


class InMemoryCollection:
    """Minimal Mongo-compatible in-memory collection for isolated unit & security tests."""

    def __init__(self) -> None:
        self._docs: list[dict[str, Any]] = []

    def create_index(self, *args: Any, **kwargs: Any) -> None:
        return None

    def _matches(self, doc: dict[str, Any], flt: dict[str, Any]) -> bool:
        for k, expected in flt.items():
            if k == "$or":
                if not any(self._matches(doc, sub) for sub in expected):
                    return False
                continue
            if k == "$and":
                if not all(self._matches(doc, sub) for sub in expected):
                    return False
                continue
            val = doc.get(k)
            if isinstance(expected, dict):
                for op, target in expected.items():
                    if op == "$ne" and val == target:
                        return False
                    elif op == "$in" and val not in target:
                        return False
                    elif op == "$nin" and val in target:
                        return False
                    elif op == "$gte" and (val is None or val < target):
                        return False
                    elif op == "$lte" and (val is None or val > target):
                        return False
                    elif op == "$exists":
                        exists = k in doc
                        if bool(target) != exists:
                            return False
            else:
                if val != expected:
                    return False
        return True

    def find(self, flt: dict[str, Any] | None = None) -> "_InMemoryCursor":
        flt = flt or {}
        matched = [copy.deepcopy(d) for d in self._docs if self._matches(d, flt)]
        return _InMemoryCursor(matched)

    def find_one(self, flt: dict[str, Any] | None = None, sort: list[tuple[str, int]] | None = None) -> dict[str, Any] | None:
        cur = self.find(flt)
        if sort:
            cur = cur.sort(sort)
        items = list(cur)
        return items[0] if items else None

    def insert_one(self, doc: dict[str, Any]) -> Any:
        item = copy.deepcopy(doc)
        item.setdefault("_id", ObjectId())
        self._docs.append(item)

        class _Res:
            inserted_id = item["_id"]

        return _Res()

    def insert_many(self, docs: list[dict[str, Any]]) -> Any:
        ids = [self.insert_one(d).inserted_id for d in docs]

        class _Res:
            inserted_ids = ids

        return _Res()

    def update_one(self, flt: dict[str, Any], update: dict[str, Any], upsert: bool = False) -> Any:
        for d in self._docs:
            if self._matches(d, flt):
                if "$set" in update:
                    d.update(copy.deepcopy(update["$set"]))
                return type("Res", (), {"matched_count": 1, "modified_count": 1})()
        if upsert:
            base = {k: v for k, v in flt.items() if not k.startswith("$") and not isinstance(v, dict)}
            if "$set" in update:
                base.update(copy.deepcopy(update["$set"]))
            self.insert_one(base)
            return type("Res", (), {"matched_count": 0, "modified_count": 1})()
        return type("Res", (), {"matched_count": 0, "modified_count": 0})()

    def delete_many(self, flt: dict[str, Any]) -> Any:
        before = len(self._docs)
        self._docs = [d for d in self._docs if not self._matches(d, flt)]
        deleted = before - len(self._docs)
        return type("Res", (), {"deleted_count": deleted})()

    def delete_one(self, flt: dict[str, Any]) -> Any:
        for i, d in enumerate(self._docs):
            if self._matches(d, flt):
                self._docs.pop(i)
                return type("Res", (), {"deleted_count": 1})()
        return type("Res", (), {"deleted_count": 0})()

    def count_documents(self, flt: dict[str, Any] | None = None) -> int:
        return len(list(self.find(flt)))


class _InMemoryCursor:
    def __init__(self, items: list[dict[str, Any]]) -> None:
        self._items = items

    def sort(self, spec: list[tuple[str, int]]) -> "_InMemoryCursor":
        for field, direction in reversed(spec):
            reverse = direction < 0
            self._items.sort(key=lambda d: (d.get(field) is None, str(d.get(field, ""))), reverse=reverse)
        return self

    def skip(self, n: int) -> "_InMemoryCursor":
        self._items = self._items[n:]
        return self

    def limit(self, n: int) -> "_InMemoryCursor":
        if n > 0:
            self._items = self._items[:n]
        return self

    def __iter__(self):
        return iter(self._items)


class InMemoryDB:
    def __init__(self) -> None:
        self._cols: dict[str, InMemoryCollection] = {}

    def __getitem__(self, name: str) -> InMemoryCollection:
        if name not in self._cols:
            self._cols[name] = InMemoryCollection()
        return self._cols[name]

    def list_collection_names(self) -> list[str]:
        return list(self._cols.keys())


class AIRepository:
    """Unified parameterized data-access layer for all AI Guardian features."""

    def __init__(self, db: Any, client: MongoClient | None = None, is_memory: bool = False) -> None:
        self.db = db
        self.client = client
        self.is_memory = is_memory

    @classmethod
    def from_env(cls, force_memory: bool = False) -> "AIRepository":
        settings = get_settings()
        if force_memory or not settings.mongodb_uri:
            return cls(InMemoryDB(), client=None, is_memory=True)
        client = MongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=5000)
        db = client[settings.db_name]
        run_migrations(db)
        return cls(db, client=client, is_memory=False)

    # ---------- Transactions (read + synthetic injection + categorization) ----------

    def _real_expense_filter(self, user_id: str, include_legacy_for_guest: bool = True) -> dict[str, Any]:
        base: dict[str, Any] = {"is_synthetic": {"$ne": 1}}
        uid = str(user_id)
        if include_legacy_for_guest:
            has_personal = self.db["expenses"].count_documents({"user_id": uid, "is_synthetic": {"$ne": 1}}) > 0
            if uid == "guest" or not has_personal:
                base["$or"] = [{"user_id": uid}, {"user_id": {"$exists": False}}, {"user_id": None}]
                return base
        base["user_id"] = uid
        return base

    def list_real_expenses(
        self,
        user_id: str,
        category: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        sort_key: str = "date_desc",
        limit: int = 0,
        include_legacy_for_guest: bool = True,
    ) -> list[dict[str, Any]]:
        if sort_key not in SORT_WHITELIST:
            raise ValueError(f"Invalid sort key: {sort_key}")
        flt = self._real_expense_filter(user_id, include_legacy_for_guest=include_legacy_for_guest)
        if category:
            flt["category"] = str(category)
        if start_date or end_date:
            date_flt: dict[str, str] = {}
            if start_date:
                date_flt["$gte"] = str(start_date)
            if end_date:
                date_flt["$lte"] = str(end_date)
            flt["date"] = date_flt

        cur = self.db["expenses"].find(flt).sort(SORT_WHITELIST[sort_key])
        if limit > 0:
            cur = cur.limit(limit)
        rows = []
        for doc in cur:
            s = _serialize_doc(doc)
            if s:
                s["txn_id"] = str(s.get("_id", ""))
                rows.append(s)
        return rows

    def list_synthetic_expenses(self, user_id: str, run_id: str | None = None) -> list[dict[str, Any]]:
        flt: dict[str, Any] = {"user_id": str(user_id), "is_synthetic": 1}
        if run_id:
            flt["injection_run_id"] = str(run_id)
        rows = []
        for doc in self.db["expenses"].find(flt).sort([("date", DESCENDING), ("createdAt", DESCENDING)]):
            s = _serialize_doc(doc)
            if s:
                s["txn_id"] = str(s.get("_id", ""))
                rows.append(s)
        return rows

    def get_expense_by_id(self, user_id: str, txn_id: str) -> dict[str, Any] | None:
        try:
            oid = ObjectId(txn_id)
        except Exception:
            return None
        doc = self.db["expenses"].find_one({"_id": oid})
        if not doc:
            return None
        owner = doc.get("user_id")
        if owner is not None and owner != user_id:
            return None
        if owner is None and user_id != "guest":
            return None
        s = _serialize_doc(doc)
        if s:
            s["txn_id"] = str(s["_id"])
        return s

    def compute_real_expenses_hash(self, user_id: str) -> tuple[int, str]:
        rows = self.list_real_expenses(user_id, sort_key="date_asc")
        rows.sort(key=lambda r: str(r.get("_id", "")))
        norm = []
        for r in rows:
            amt = float(r.get("amount", 0))
            amt_val: int | float = int(amt) if amt.is_integer() else amt
            norm.append(
                {
                    "_id": str(r.get("_id", "")),
                    "description": r.get("description"),
                    "amount": amt_val,
                    "category": r.get("category"),
                    "date": r.get("date"),
                    "paymentMethod": r.get("paymentMethod"),
                }
            )
        digest = hashlib.sha256(
            json.dumps(norm, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        return len(norm), digest

    def upsert_transaction_ai(self, user_id: str, payload: dict[str, Any]) -> None:
        txn_id = str(payload["txn_id"])
        doc = {
            "txn_id": txn_id,
            "user_id": str(user_id),
            "category_pred": payload.get("category_pred"),
            "category_conf": float(payload["category_conf"]) if payload.get("category_conf") is not None else None,
            "category_source": payload.get("category_source"),
            "is_synthetic": int(payload.get("is_synthetic", 0)),
            "injection_run_id": payload.get("injection_run_id"),
            "anomaly_label": payload.get("anomaly_label"),
            "anomaly_type": payload.get("anomaly_type"),
            "updated_at": utcnow(),
        }
        self.db["transactions_ai"].update_one({"txn_id": txn_id}, {"$set": doc}, upsert=True)

    def get_transaction_ai_map(self, user_id: str) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for doc in self.db["transactions_ai"].find({"user_id": str(user_id)}):
            s = _serialize_doc(doc)
            if s:
                out[s["txn_id"]] = s
        return out

    # ---------- Simulation Lab Injection & Purge ----------

    def insert_synthetic_run(
        self,
        user_id: str,
        anomaly_type: str,
        params: dict[str, Any],
        rows: list[dict[str, Any]],
    ) -> tuple[str, list[dict[str, Any]]]:
        run_id = new_id("run")
        now = utcnow()
        inserted_rows: list[dict[str, Any]] = []

        for row in rows:
            exp_doc = {
                "user_id": str(user_id),
                "description": str(row["description"])[:160],
                "amount": float(row["amount"]),
                "category": str(row["category"]),
                "date": str(row["date"]),
                "paymentMethod": str(row.get("paymentMethod", "UPI")),
                "createdAt": row.get("createdAt") or now,
                "is_synthetic": 1,
                "injection_run_id": run_id,
                "anomaly_label": int(row.get("anomaly_label", 1)),
                "anomaly_type": str(row.get("anomaly_type", anomaly_type)),
            }
            res = self.db["expenses"].insert_one(exp_doc)
            txn_id = str(res.inserted_id)
            exp_doc["_id"] = txn_id
            exp_doc["txn_id"] = txn_id
            inserted_rows.append(_serialize_doc(exp_doc) or exp_doc)

            self.upsert_transaction_ai(
                user_id,
                {
                    "txn_id": txn_id,
                    "category_pred": exp_doc["category"],
                    "category_conf": 1.0,
                    "category_source": "rule",
                    "is_synthetic": 1,
                    "injection_run_id": run_id,
                    "anomaly_label": int(row.get("anomaly_label", 1)),
                    "anomaly_type": str(row.get("anomaly_type", anomaly_type)),
                },
            )

        run_doc = {
            "run_id": run_id,
            "user_id": str(user_id),
            "created_at": now,
            "anomaly_type": str(anomaly_type),
            "params_json": params,
            "n_rows": int(len(inserted_rows)),
            "status": "active",
            "detected": False,
            "time_to_detect_s": None,
        }
        self.db["injection_runs"].insert_one(run_doc)
        return run_id, inserted_rows

    def update_injection_run_detection(
        self, user_id: str, run_id: str, detected: bool, time_to_detect_s: float | None
    ) -> None:
        self.db["injection_runs"].update_one(
            {"run_id": str(run_id), "user_id": str(user_id)},
            {"$set": {"detected": bool(detected), "time_to_detect_s": time_to_detect_s}},
        )

    def list_injection_runs(self, user_id: str, limit: int = 50) -> list[dict[str, Any]]:
        cur = self.db["injection_runs"].find({"user_id": str(user_id)}).sort([("created_at", DESCENDING)]).limit(limit)
        return [_serialize_doc(d) for d in cur if d]

    def get_injection_run(self, user_id: str, run_id: str) -> dict[str, Any] | None:
        doc = self.db["injection_runs"].find_one({"run_id": str(run_id), "user_id": str(user_id)})
        return _serialize_doc(doc)

    def purge_injection_run(self, user_id: str, run_id: str) -> dict[str, int]:
        run = self.db["injection_runs"].find_one({"run_id": str(run_id), "user_id": str(user_id)})
        if not run:
            return {"deleted_expenses": 0, "deleted_alerts": 0, "deleted_ai": 0, "found": 0}

        def _do_purge(session: Any = None) -> dict[str, int]:
            kw = {"session": session} if session is not None else {}
            synthetic_docs = list(
                self.db["expenses"].find(
                    {"user_id": str(user_id), "is_synthetic": 1, "injection_run_id": str(run_id)},
                    **kw,
                )
            )
            txn_ids = [str(d["_id"]) for d in synthetic_docs]
            exp_res = self.db["expenses"].delete_many(
                {"user_id": str(user_id), "is_synthetic": 1, "injection_run_id": str(run_id)}, **kw
            )
            ai_res = self.db["transactions_ai"].delete_many(
                {"user_id": str(user_id), "is_synthetic": 1, "injection_run_id": str(run_id)}, **kw
            )
            alert_res = (
                self.db["anomaly_alerts"].delete_many(
                    {"user_id": str(user_id), "txn_id": {"$in": txn_ids}}, **kw
                )
                if txn_ids
                else type("R", (), {"deleted_count": 0})()
            )
            self.db["injection_runs"].update_one(
                {"run_id": str(run_id), "user_id": str(user_id)},
                {"$set": {"status": "purged", "purged_at": utcnow()}},
                **kw,
            )
            return {
                "found": 1,
                "deleted_expenses": int(exp_res.deleted_count),
                "deleted_alerts": int(alert_res.deleted_count),
                "deleted_ai": int(ai_res.deleted_count),
            }

        if self.client is not None:
            try:
                with self.client.start_session() as session:
                    with session.start_transaction():
                        return _do_purge(session=session)
            except Exception:
                # Standalone MongoDB without replica set falls back to ordered atomic deletes
                return _do_purge(session=None)
        return _do_purge(session=None)

    def purge_all_synthetic(self, user_id: str) -> dict[str, int]:
        def _do_purge(session: Any = None) -> dict[str, int]:
            kw = {"session": session} if session is not None else {}
            synthetic_docs = list(
                self.db["expenses"].find({"user_id": str(user_id), "is_synthetic": 1}, **kw)
            )
            txn_ids = [str(d["_id"]) for d in synthetic_docs]
            exp_res = self.db["expenses"].delete_many({"user_id": str(user_id), "is_synthetic": 1}, **kw)
            ai_res = self.db["transactions_ai"].delete_many({"user_id": str(user_id), "is_synthetic": 1}, **kw)
            alert_res = (
                self.db["anomaly_alerts"].delete_many(
                    {"user_id": str(user_id), "txn_id": {"$in": txn_ids}}, **kw
                )
                if txn_ids
                else type("R", (), {"deleted_count": 0})()
            )
            self.db["injection_runs"].update_many(
                {"user_id": str(user_id), "status": "active"},
                {"$set": {"status": "purged", "purged_at": utcnow()}},
                **kw,
            ) if hasattr(self.db["injection_runs"], "update_many") else None
            if not hasattr(self.db["injection_runs"], "update_many"):
                for r in list(self.db["injection_runs"].find({"user_id": str(user_id), "status": "active"})):
                    self.db["injection_runs"].update_one(
                        {"run_id": r["run_id"], "user_id": str(user_id)},
                        {"$set": {"status": "purged", "purged_at": utcnow()}},
                    )
            return {
                "deleted_expenses": int(exp_res.deleted_count),
                "deleted_alerts": int(alert_res.deleted_count),
                "deleted_ai": int(ai_res.deleted_count),
            }

        if self.client is not None:
            try:
                with self.client.start_session() as session:
                    with session.start_transaction():
                        return _do_purge(session=session)
            except Exception:
                return _do_purge(session=None)
        return _do_purge(session=None)

    # ---------- Anomaly Alerts & Feedback ----------

    def save_alert(self, user_id: str, alert: dict[str, Any]) -> dict[str, Any]:
        txn_id = str(alert["txn_id"])
        existing = self.db["anomaly_alerts"].find_one({"user_id": str(user_id), "txn_id": txn_id})
        alert_id = existing["alert_id"] if existing else new_id("alrt")
        now = utcnow()
        doc = {
            "alert_id": alert_id,
            "user_id": str(user_id),
            "txn_id": txn_id,
            "score": float(alert["score"]),
            "ml_score": float(alert.get("ml_score", 0.0)),
            "personal_score": float(alert.get("personal_score", 0.0)),
            "severity": str(alert["severity"]),
            "reasons_json": list(alert.get("reasons_json", [])),
            "top_features_json": list(alert.get("top_features_json", [])),
            "rules_fired": list(alert.get("rules_fired", [])),
            "category": str(alert.get("category", "Other")),
            "amount": float(alert.get("amount", 0.0)),
            "description": str(alert.get("description", ""))[:120],
            "date": str(alert.get("date", "")),
            "is_synthetic": int(alert.get("is_synthetic", 0)),
            "injection_run_id": alert.get("injection_run_id"),
            "status": existing["status"] if existing else str(alert.get("status", "open")),
            "created_at": existing["created_at"] if existing else now,
            "reviewed_by": existing.get("reviewed_by") if existing else None,
            "reviewed_at": existing.get("reviewed_at") if existing else None,
        }
        self.db["anomaly_alerts"].update_one(
            {"alert_id": alert_id, "user_id": str(user_id)},
            {"$set": doc},
            upsert=True,
        )
        return _serialize_doc(doc) or doc

    def list_alerts(
        self,
        user_id: str,
        status: str | None = None,
        severity: str | None = None,
        category: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        include_synthetic: bool = True,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        flt: dict[str, Any] = {"user_id": str(user_id)}
        if not include_synthetic:
            flt["is_synthetic"] = {"$ne": 1}
        if status:
            flt["status"] = str(status)
        if severity:
            flt["severity"] = str(severity)
        if category:
            flt["category"] = str(category)
        if start_date or end_date:
            dflt: dict[str, str] = {}
            if start_date:
                dflt["$gte"] = str(start_date)
            if end_date:
                dflt["$lte"] = str(end_date)
            flt["date"] = dflt

        cur = (
            self.db["anomaly_alerts"]
            .find(flt)
            .sort([("created_at", DESCENDING)])
            .skip(max(0, int(offset)))
            .limit(max(1, min(int(limit), 200)))
        )
        return [_serialize_doc(d) for d in cur if d]

    def get_alert(self, user_id: str, alert_id: str) -> dict[str, Any] | None:
        doc = self.db["anomaly_alerts"].find_one({"alert_id": str(alert_id), "user_id": str(user_id)})
        return _serialize_doc(doc)

    def record_alert_feedback(
        self,
        user_id: str,
        alert_id: str,
        label: str,
        merchant_norm: str,
        category: str,
        amount_band: str,
    ) -> dict[str, Any] | None:
        alert = self.db["anomaly_alerts"].find_one({"alert_id": str(alert_id), "user_id": str(user_id)})
        if not alert:
            return None
        now = utcnow()
        self.db["anomaly_alerts"].update_one(
            {"alert_id": str(alert_id), "user_id": str(user_id)},
            {"$set": {"status": label, "reviewed_by": str(user_id), "reviewed_at": now}},
        )
        fb = {
            "feedback_id": new_id("fb"),
            "user_id": str(user_id),
            "alert_id": str(alert_id),
            "txn_id": str(alert["txn_id"]),
            "merchant_norm": merchant_norm,
            "category": category,
            "amount_band": amount_band,
            "label": label,
            "created_at": now,
        }
        self.db["ai_feedback"].insert_one(fb)
        updated = self.db["anomaly_alerts"].find_one({"alert_id": str(alert_id), "user_id": str(user_id)})
        return _serialize_doc(updated)

    def list_feedback(self, user_id: str) -> list[dict[str, Any]]:
        cur = self.db["ai_feedback"].find({"user_id": str(user_id)}).sort([("created_at", DESCENDING)])
        return [_serialize_doc(d) for d in cur if d]

    # ---------- Budgets, Forecasts, Health Scores, Goals, Messages ----------

    def list_default_categories(self) -> list[dict[str, Any]]:
        cats = [_serialize_doc(d) for d in self.db["categories"].find({}) if d]
        if cats:
            return cats
        return [
            {"name": "Food", "budget": 10000, "color": "#16A34A", "icon": "🍔"},
            {"name": "Transport", "budget": 5000, "color": "#EA580C", "icon": "🚗"},
            {"name": "Shopping", "budget": 8000, "color": "#7C3AED", "icon": "🛍️"},
            {"name": "Bills", "budget": 7000, "color": "#2563EB", "icon": "💡"},
            {"name": "Entertainment", "budget": 4000, "color": "#D97706", "icon": "🎬"},
            {"name": "Health", "budget": 6000, "color": "#DC2626", "icon": "🏥"},
            {"name": "Other", "budget": 3000, "color": "#64748B", "icon": "📦"},
        ]

    def get_budgets(self, user_id: str, month: str) -> list[dict[str, Any]]:
        rows = [_serialize_doc(d) for d in self.db["budgets"].find({"user_id": str(user_id), "month": str(month)}) if d]
        if rows:
            return rows
        # Seed per-user default budgets from category defaults without modifying categories
        defaults = self.list_default_categories()
        seeded = []
        for cat in defaults:
            doc = {
                "user_id": str(user_id),
                "category": str(cat["name"]),
                "month": str(month),
                "limit_amount": float(cat.get("budget", 5000)),
                "alert_threshold_pct": 80.0,
            }
            self.db["budgets"].update_one(
                {"user_id": str(user_id), "month": str(month), "category": doc["category"]},
                {"$set": doc},
                upsert=True,
            )
            seeded.append(doc)
        return seeded

    def upsert_budget(
        self, user_id: str, category: str, month: str, limit_amount: float, alert_threshold_pct: float = 80.0
    ) -> dict[str, Any]:
        doc = {
            "user_id": str(user_id),
            "category": str(category),
            "month": str(month),
            "limit_amount": float(limit_amount),
            "alert_threshold_pct": float(alert_threshold_pct),
        }
        self.db["budgets"].update_one(
            {"user_id": str(user_id), "month": str(month), "category": str(category)},
            {"$set": doc},
            upsert=True,
        )
        return doc

    def save_forecasts(self, user_id: str, rows: list[dict[str, Any]]) -> None:
        now = utcnow()
        for row in rows:
            doc = {
                "user_id": str(user_id),
                "category": str(row["category"]),
                "target_month": str(row["target_month"]),
                "p10": float(row["p10"]),
                "p50": float(row["p50"]),
                "p90": float(row["p90"]),
                "model_name": str(row["model_name"]),
                "model_version": str(row["model_version"]),
                "generated_at": now,
            }
            self.db["forecasts"].update_one(
                {"user_id": str(user_id), "target_month": doc["target_month"], "category": doc["category"]},
                {"$set": doc},
                upsert=True,
            )

    def save_health_score(self, user_id: str, month: str, score: int, components: list[dict[str, Any]]) -> None:
        doc = {
            "user_id": str(user_id),
            "month": str(month),
            "score": int(score),
            "components_json": components,
            "updated_at": utcnow(),
        }
        self.db["health_scores"].update_one(
            {"user_id": str(user_id), "month": str(month)}, {"$set": doc}, upsert=True
        )

    def list_health_scores(self, user_id: str, limit: int = 12) -> list[dict[str, Any]]:
        cur = self.db["health_scores"].find({"user_id": str(user_id)}).sort([("month", DESCENDING)]).limit(limit)
        return [_serialize_doc(d) for d in cur if d]

    def list_goals(self, user_id: str) -> list[dict[str, Any]]:
        cur = self.db["goals"].find({"user_id": str(user_id)}).sort([("deadline", ASCENDING)])
        return [_serialize_doc(d) for d in cur if d]

    def create_goal(
        self, user_id: str, name: str, target_amount: float, current_amount: float, deadline: str, status: str
    ) -> dict[str, Any]:
        goal_id = new_id("goal")
        doc = {
            "goal_id": goal_id,
            "user_id": str(user_id),
            "name": str(name)[:80],
            "target_amount": float(target_amount),
            "current_amount": float(current_amount),
            "deadline": str(deadline),
            "status": str(status),
            "created_at": utcnow(),
        }
        self.db["goals"].insert_one(doc)
        return _serialize_doc(doc) or doc

    def update_goal(self, user_id: str, goal_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        existing = self.db["goals"].find_one({"goal_id": str(goal_id), "user_id": str(user_id)})
        if not existing:
            return None
        self.db["goals"].update_one(
            {"goal_id": str(goal_id), "user_id": str(user_id)},
            {"$set": patch},
        )
        return _serialize_doc(self.db["goals"].find_one({"goal_id": str(goal_id), "user_id": str(user_id)}))

    def delete_goal(self, user_id: str, goal_id: str) -> bool:
        res = self.db["goals"].delete_one({"goal_id": str(goal_id), "user_id": str(user_id)})
        return res.deleted_count > 0

    def save_message(self, user_id: str, msg: dict[str, Any]) -> dict[str, Any]:
        dedupe_key = msg.get("dedupe_key")
        if dedupe_key:
            existing = self.db["ai_messages"].find_one({"user_id": str(user_id), "dedupe_key": dedupe_key})
            if existing:
                return _serialize_doc(existing) or existing
        doc = {
            "message_id": new_id("msg"),
            "user_id": str(user_id),
            "kind": str(msg["kind"]),
            "severity": str(msg["severity"]),
            "title": str(msg["title"])[:160],
            "body": str(msg["body"])[:800],
            "facts_json": msg.get("facts_json", {}),
            "source": str(msg.get("source", "template")),
            "dedupe_key": dedupe_key,
            "created_at": utcnow(),
            "read_at": None,
        }
        self.db["ai_messages"].insert_one(doc)
        return _serialize_doc(doc) or doc

    def list_messages(self, user_id: str, limit: int = 30, offset: int = 0) -> list[dict[str, Any]]:
        cur = (
            self.db["ai_messages"]
            .find({"user_id": str(user_id)})
            .sort([("created_at", DESCENDING)])
            .skip(max(0, int(offset)))
            .limit(max(1, min(int(limit), 100)))
        )
        return [_serialize_doc(d) for d in cur if d]

    def mark_message_read(self, user_id: str, message_id: str) -> dict[str, Any] | None:
        existing = self.db["ai_messages"].find_one({"message_id": str(message_id), "user_id": str(user_id)})
        if not existing:
            return None
        now = utcnow()
        self.db["ai_messages"].update_one(
            {"message_id": str(message_id), "user_id": str(user_id)},
            {"$set": {"read_at": now}},
        )
        return _serialize_doc(self.db["ai_messages"].find_one({"message_id": str(message_id), "user_id": str(user_id)}))

    # ---------- Model Registry ----------

    def save_model_artifact(
        self,
        user_id: str,
        name: str,
        version: str,
        train_row_count: int,
        train_data_hash: str,
        params_json: dict[str, Any],
        metrics_json: dict[str, Any],
        artifact_bytes: bytes,
    ) -> dict[str, Any]:
        doc = {
            "model_id": new_id("mdl"),
            "user_id": str(user_id),
            "name": str(name),
            "version": str(version),
            "trained_at": utcnow(),
            "train_row_count": int(train_row_count),
            "train_data_hash": str(train_data_hash),
            "params_json": params_json,
            "metrics_json": metrics_json,
            "artifact_blob": artifact_bytes if self.is_memory else Binary(artifact_bytes),
        }
        self.db["model_registry"].insert_one(doc)
        meta = dict(doc)
        meta.pop("artifact_blob", None)
        return _serialize_doc(meta) or meta

    def get_latest_model(self, user_id: str, name: str, include_blob: bool = True) -> dict[str, Any] | None:
        doc = self.db["model_registry"].find_one(
            {"user_id": str(user_id), "name": str(name)},
            sort=[("trained_at", DESCENDING)],
        )
        if not doc and user_id != "global":
            doc = self.db["model_registry"].find_one(
                {"user_id": "global", "name": str(name)},
                sort=[("trained_at", DESCENDING)],
            )
        s = _serialize_doc(doc)
        if s and not include_blob:
            s.pop("artifact_blob", None)
        return s

    def list_models(self, user_id: str) -> list[dict[str, Any]]:
        seen: dict[str, dict[str, Any]] = {}
        for uid in [str(user_id), "global"]:
            for doc in self.db["model_registry"].find({"user_id": uid}).sort([("trained_at", DESCENDING)]):
                s = _serialize_doc(doc)
                if not s:
                    continue
                s.pop("artifact_blob", None)
                key = f"{s['name']}:{s['user_id']}"
                if key not in seen:
                    seen[key] = s
        return list(seen.values())

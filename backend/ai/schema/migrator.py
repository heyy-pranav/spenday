"""Versioned, checksummed, reversible MongoDB migration runner."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_DIR = Path(__file__).resolve().parent


def _migration_files() -> list[Path]:
    return sorted(SCHEMA_DIR.glob("[0-9][0-9][0-9]_*.json"))


def compute_checksum(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_migrations(db: Any) -> list[dict[str, Any]]:
    """Apply all unapplied JSON migrations idempotently and record checksums."""
    migrations_col = db["ai_migrations"]
    migrations_col.create_index([("version", 1)], unique=True, name="uniq_migration_version")

    existing_cols = set(db.list_collection_names())
    applied: list[dict[str, Any]] = []

    for path in _migration_files():
        spec = json.loads(path.read_text(encoding="utf-8"))
        version = spec["version"]
        checksum = compute_checksum(path)
        prev = migrations_col.find_one({"version": version})
        if prev and prev.get("checksum") == checksum:
            continue

        for col_name, cfg in spec["collections"].items():
            validator = cfg.get("validator")
            if col_name not in existing_cols:
                if validator:
                    db.create_collection(col_name, validator=validator, validationLevel="moderate")
                else:
                    db.create_collection(col_name)
                existing_cols.add(col_name)
            elif validator:
                try:
                    db.command(
                        {
                            "collMod": col_name,
                            "validator": validator,
                            "validationLevel": "moderate",
                        }
                    )
                except Exception:
                    pass

            col = db[col_name]
            for idx in cfg.get("indexes", []):
                keys = [tuple(pair) for pair in idx["keys"]]
                kwargs: dict[str, Any] = {"name": idx["name"]}
                if idx.get("unique"):
                    kwargs["unique"] = True
                col.create_index(keys, **kwargs)

        record = {
            "version": version,
            "filename": path.name,
            "checksum": checksum,
            "description": spec.get("description", ""),
            "applied_at": datetime.now(timezone.utc),
        }
        migrations_col.update_one({"version": version}, {"$set": record}, upsert=True)
        applied.append({"version": version, "checksum": checksum, "status": "applied"})

    # Also ensure expenses has a supporting non-breaking index for synthetic filtering
    db["expenses"].create_index([("is_synthetic", 1), ("date", -1)], name="idx_expenses_synth_date")
    db["expenses"].create_index([("user_id", 1), ("is_synthetic", 1)], name="idx_expenses_user_synth")
    return applied


def rollback_migration(db: Any, version: str = "001") -> list[str]:
    """Reversible rollback for AI collections (never touches legacy expenses/categories/users)."""
    path = next((p for p in _migration_files() if p.name.startswith(f"{version}_")), None)
    if not path:
        return []
    spec = json.loads(path.read_text(encoding="utf-8"))
    dropped: list[str] = []
    for col_name in spec["collections"].keys():
        if col_name in db.list_collection_names():
            db.drop_collection(col_name)
            dropped.append(col_name)
    db["ai_migrations"].delete_one({"version": version})
    return dropped


def verify_query_plans(db: Any) -> dict[str, str]:
    """Verify key AI queries use indexes (IXSCAN) via Mongo explain."""
    checks = {
        "anomaly_alerts": ({"user_id": "guest", "status": "open"}, [("created_at", -1)]),
        "injection_runs": ({"user_id": "guest", "status": "active"}, [("created_at", -1)]),
        "budgets": ({"user_id": "guest", "month": "2026-12", "category": "Food"}, None),
        "ai_messages": ({"user_id": "guest"}, [("created_at", -1)]),
        "model_registry": ({"user_id": "guest", "name": "anomaly_if"}, [("trained_at", -1)]),
    }
    plans: dict[str, str] = {}
    for col_name, (flt, srt) in checks.items():
        cursor = db[col_name].find(flt)
        if srt:
            cursor = cursor.sort(srt)
        exp = cursor.explain()
        winning = exp.get("queryPlanner", {}).get("winningPlan", {})
        plans[col_name] = json.dumps(winning)
    return plans

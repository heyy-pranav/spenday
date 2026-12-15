"""Model registry with MongoDB BSON Binary blob persistence and in-memory LRU cache.

Render's disk is ephemeral, so serialized joblib artifacts are persisted in the
model_registry collection and loaded lazily on demand (never trained at import time).
"""

from __future__ import annotations

import io
import threading
from typing import Any

import joblib

from .repo import AIRepository

_CACHE_LOCK = threading.Lock()
_MODEL_CACHE: dict[tuple[str, str, str], Any] = {}


def serialize_artifact(obj: Any) -> bytes:
    buf = io.BytesIO()
    joblib.dump(obj, buf, compress=3)
    return buf.getvalue()


def deserialize_artifact(blob: bytes) -> Any:
    return joblib.load(io.BytesIO(blob))


def save_model(
    repo: AIRepository,
    user_id: str,
    name: str,
    version: str,
    train_row_count: int,
    train_data_hash: str,
    params: dict[str, Any],
    metrics: dict[str, Any],
    artifact_obj: Any,
) -> dict[str, Any]:
    blob = serialize_artifact(artifact_obj)
    meta = repo.save_model_artifact(
        user_id=user_id,
        name=name,
        version=version,
        train_row_count=train_row_count,
        train_data_hash=train_data_hash,
        params_json=params,
        metrics_json=metrics,
        artifact_bytes=blob,
    )
    with _CACHE_LOCK:
        _MODEL_CACHE[(user_id, name, version)] = artifact_obj
    return meta


def load_latest_model(repo: AIRepository, user_id: str, name: str) -> tuple[Any | None, dict[str, Any] | None]:
    record = repo.get_latest_model(user_id=user_id, name=name, include_blob=True)
    if not record:
        return None, None
    key = (record["user_id"], name, record["version"])
    with _CACHE_LOCK:
        cached = _MODEL_CACHE.get(key)
    if cached is not None:
        meta = {k: v for k, v in record.items() if k != "artifact_blob"}
        return cached, meta
    blob = record.get("artifact_blob")
    if not blob:
        return None, None
    obj = deserialize_artifact(bytes(blob))
    with _CACHE_LOCK:
        _MODEL_CACHE[key] = obj
    meta = {k: v for k, v in record.items() if k != "artifact_blob"}
    return obj, meta


def clear_cache() -> None:
    with _CACHE_LOCK:
        _MODEL_CACHE.clear()

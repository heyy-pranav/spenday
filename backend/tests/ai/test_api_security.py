"""API security, IDOR, auth, rate-limit, OpenAPI, and synthetic isolation integration tests."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ai.api import _RATE_BUCKETS, create_ai_app
from ai.repo import AIRepository, InMemoryDB


def _client_with_seed() -> tuple[TestClient, AIRepository]:
    _RATE_BUCKETS.clear()
    repo = AIRepository(InMemoryDB(), is_memory=True)
    for uid in ("user_a", "user_b"):
        repo.db["expenses"].insert_one(
            {
                "user_id": uid,
                "description": f"{uid} groceries",
                "amount": 600.0,
                "category": "Food",
                "date": "2026-12-04",
                "paymentMethod": "UPI",
                "is_synthetic": 0,
            }
        )
    app = create_ai_app(repo_override=repo)
    return TestClient(app), repo


def test_openapi_and_security_headers():
    client, _ = _client_with_seed()
    res = client.get("/api/ai/openapi.json")
    assert res.status_code == 200
    assert res.headers.get("x-content-type-options") == "nosniff"
    assert res.headers.get("x-frame-options") == "DENY"
    spec = res.json()
    assert "/api/ai/alerts" in spec["paths"]
    assert "/api/ai/lab/inject" in spec["paths"]


def test_unauthenticated_blocked_from_lab_and_assistant():
    client, _ = _client_with_seed()
    res1 = client.post("/api/ai/lab/inject", json={"anomaly_type": "I1"})
    assert res1.status_code == 401
    res2 = client.post("/api/ai/assistant/chat", json={"question": "How much did I spend?"})
    assert res2.status_code == 401


def test_idor_isolation_between_user_a_and_user_b():
    client, repo = _client_with_seed()
    hdr_a = {"x-spendora-user-id": "user_a", "x-spendora-authenticated": "true"}
    hdr_b = {"x-spendora-user-id": "user_b", "x-spendora-authenticated": "true"}

    # user_a injects a synthetic anomaly -> gets run_id and alert_id
    inj = client.post("/api/ai/lab/inject", headers=hdr_a, json={"anomaly_type": "I1", "intensity": 1.4})
    assert inj.status_code == 200
    data_a = inj.json()
    run_id = data_a["run_id"]
    alert_id = data_a["alerts"][0]["alert_id"]

    # user_b CANNOT read user_a's alert, feedback, run CSV, or purge user_a's run
    assert client.get("/api/ai/alerts", headers=hdr_b).json()["count"] == 0
    assert client.post(f"/api/ai/alerts/{alert_id}/feedback", headers=hdr_b, json={"label": "false_positive"}).status_code == 404
    assert client.get(f"/api/ai/lab/runs/{run_id}/export", headers=hdr_b).status_code == 404
    assert client.post("/api/ai/lab/purge", headers=hdr_b, json={"run_id": run_id}).status_code == 404

    # user_a CAN purge their own run and real hash stays intact
    cnt_before, hash_before = repo.compute_real_expenses_hash("user_a")
    purge = client.post("/api/ai/lab/purge", headers=hdr_a, json={"run_id": run_id})
    assert purge.status_code == 200
    assert purge.json()["deleted_expenses"] == data_a["n_rows"]
    cnt_after, hash_after = repo.compute_real_expenses_hash("user_a")
    assert (cnt_after, hash_after) == (cnt_before, hash_before)


def test_rate_limit_enforced_on_lab_inject():
    client, _ = _client_with_seed()
    hdr_a = {"x-spendora-user-id": "rate_user", "x-spendora-authenticated": "true"}
    statuses = []
    for _ in range(14):
        r = client.post("/api/ai/lab/inject", headers=hdr_a, json={"anomaly_type": "I1"})
        statuses.append(r.status_code)
    assert 429 in statuses


def test_nosql_injection_input_does_not_leak_data():
    client, _ = _client_with_seed()
    hdr_b = {"x-spendora-user-id": "user_b", "x-spendora-authenticated": "true"}
    # Attempt operator-style query string on category filter
    res = client.get("/api/ai/alerts", headers=hdr_b, params={"category": '{"$ne": ""}'})
    assert res.status_code == 200
    assert res.json()["count"] == 0

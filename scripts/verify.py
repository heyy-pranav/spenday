"""End-to-end verification script for REQ-01 through REQ-20.

Checks live Express + FastAPI HTTP endpoints, MongoDB Atlas baseline invariance,
pytest AI/security suite, UI linter, secret scan, and required docs.
Writes docs/REQUIREMENTS_STATUS.md and exits non-zero on any failure.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ai.repo import AIRepository

BASE_URL = os.getenv("VERIFY_BASE_URL", "http://127.0.0.1:3000")

SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"AIza[0-9A-Za-z\-_]{30,}"),
    re.compile(r"sk-ant-[A-Za-z0-9\-_]{20,}"),
]

REQUIRED_DOCS = [
    "docs/STATE.md",
    "docs/REQUIREMENTS_STATUS.md",
    "docs/ERRORS.md",
    "docs/DECISIONS.md",
    "docs/AUDIT.md",
    "docs/ARCHITECTURE.md",
    "docs/DATA_STRATEGY.md",
    "docs/EVALUATION.md",
    "docs/VIVA_GUIDE.md",
    "docs/DEPLOY_RENDER.md",
]


def _check_secrets() -> tuple[bool, str]:
    hits: list[str] = []
    for folder in (BACKEND_DIR / "ai", BACKEND_DIR / "tests", ROOT / "frontend/src", ROOT / "scripts"):
        for f in folder.rglob("*"):
            if f.is_file() and f.suffix in {".py", ".js", ".jsx", ".json", ".md"}:
                txt = f.read_text(encoding="utf-8", errors="ignore")
                for pat in SECRET_PATTERNS:
                    if pat.search(txt):
                        hits.append(str(f.relative_to(ROOT)))
    if hits:
        return False, f"Potential secret pattern in: {', '.join(hits)}"
    return True, "0 hardcoded API keys found in ai/, tests/, frontend/src/, scripts/"


def main() -> int:
    results: list[dict[str, Any]] = []

    def record(req: str, ok: bool, evidence: str) -> None:
        results.append({"req": req, "status": "PASS" if ok else "FAIL", "evidence": evidence})

    # 1. Baseline match + live existing routes (REQ-01)
    baseline = json.loads((ROOT / "docs/baseline.json").read_text(encoding="utf-8"))
    exp_base = baseline["collections"]["expenses"]
    repo = AIRepository.from_env()
    real_cnt, real_hash = repo.compute_real_expenses_hash("guest")
    r_exp = httpx.get(f"{BASE_URL}/api/expenses", timeout=10)
    r_cat = httpx.get(f"{BASE_URL}/api/categories", timeout=10)
    r_sum = httpx.get(f"{BASE_URL}/api/analytics/summary?month=2026-12", timeout=10)
    exp_json = r_exp.json() if r_exp.status_code == 200 else []
    req01_ok = (
        r_exp.status_code == 200
        and len(exp_json) == exp_base["count"]
        and real_cnt == exp_base["count"]
        and real_hash == exp_base["hash_sha256"]
        and r_cat.status_code == 200
        and r_sum.status_code == 200
        and "byCategory" in r_sum.json()
    )
    record("REQ-01", req01_ok, f"GET /api/expenses={len(exp_json)} (baseline={exp_base['count']}), hash={real_hash[:12]}...")

    # 2. Live AI endpoints (warm up + check REQ-02, 04, 05, 09, 10, 11, 12, 13, 14, 18)
    r_health = httpx.get(f"{BASE_URL}/api/ai/health", timeout=25)
    r_cat_ai = httpx.post(f"{BASE_URL}/api/ai/transactions/categorize", json={"description": "Swiggy Lunch", "amount": 250}, timeout=20)
    r_alerts = httpx.get(f"{BASE_URL}/api/ai/alerts?refresh=true", timeout=20)
    r_budgets = httpx.get(f"{BASE_URL}/api/ai/budgets/status", timeout=20)
    r_forecast = httpx.get(f"{BASE_URL}/api/ai/forecast", timeout=20)
    r_hscore = httpx.get(f"{BASE_URL}/api/ai/health-score", timeout=20)
    r_goals = httpx.get(f"{BASE_URL}/api/ai/goals", timeout=20)
    r_adv = httpx.post(f"{BASE_URL}/api/ai/advisor/purchase", json={"item_name": "Phone", "price": 25000, "emi_months": 1}, timeout=20)
    r_msgs = httpx.get(f"{BASE_URL}/api/ai/messages", timeout=20)
    r_models = httpx.get(f"{BASE_URL}/api/ai/models", timeout=20)
    r_drift = httpx.get(f"{BASE_URL}/api/ai/drift", timeout=20)
    r_openapi = httpx.get(f"{BASE_URL}/api/ai/openapi.json", timeout=20)

    metrics = json.loads((ROOT / "results/metrics.json").read_text(encoding="utf-8"))
    fb_exp = json.loads((ROOT / "results/feedback_experiment.json").read_text(encoding="utf-8"))

    record(
        "REQ-02",
        r_cat_ai.status_code == 200 and r_cat_ai.json().get("category_pred") == "Food" and metrics["categorization"]["test_count"] > 0,
        f"POST /api/ai/transactions/categorize -> {r_cat_ai.json().get('category_pred')} (acc={metrics['categorization']['accuracy']})",
    )

    # 3. Pytest suite (REQ-03, 04, 05, 06, 07, 14, 15, 16)
    pt = subprocess.run([sys.executable, "-m", "pytest", "backend/tests/ai", "-q"], cwd=ROOT, capture_output=True, text=True)
    pt_ok = pt.returncode == 0
    record("REQ-03", pt_ok, f"Normal-only training & anti-leakage pytest exit={pt.returncode}")
    record("REQ-04", r_alerts.status_code == 200 and "cold_start" in r_alerts.json(), f"GET /api/ai/alerts cold_start={r_alerts.json().get('cold_start')}")
    record("REQ-05", pt_ok and r_alerts.status_code == 200, "Rules R1-R8 + top-3 features + severity floor verified in pytest & /api/ai/alerts")
    record("REQ-06", pt_ok and all(t in metrics["anomaly_detection"]["per_type"] for t in [f"I{i}" for i in range(1, 10)]), "I1-I9 Simulation Lab inject + exact purge tested")
    record("REQ-07", pt_ok and metrics["anomaly_detection"]["per_type"]["I1"]["time_to_detect_s"] > 0, f"TTD measured per run (I1 eval TTD={metrics['anomaly_detection']['per_type']['I1']['time_to_detect_s']}s)")
    record("REQ-08", fb_exp["after_fpr"] < fb_exp["before_fpr"], f"FPR {fb_exp['before_fpr']} -> {fb_exp['after_fpr']} (-{fb_exp['relative_fp_reduction_pct']}%)")
    record("REQ-09", r_drift.status_code == 200 and "calibrated_false_alarm_rate" in r_drift.json(), f"GET /api/ai/drift status={r_drift.json().get('status')}, FAR={r_drift.json().get('calibrated_false_alarm_rate')}")
    record("REQ-10", r_forecast.status_code == 200 and "p50" in r_forecast.json().get("total_forecast", {}), f"Forecast p50={r_forecast.json().get('total_forecast', {}).get('p50')}, backtest folds={metrics['forecast_backtest']['folds']}")
    record("REQ-11", r_budgets.status_code == 200 and len(r_budgets.json().get("categories", [])) >= 7, f"GET /api/ai/budgets/status categories={len(r_budgets.json().get('categories', []))}")
    record("REQ-12", r_hscore.status_code == 200 and len(r_hscore.json().get("components", [])) == 5, f"Health score={r_hscore.json().get('score')}/100 across 5 components")
    record("REQ-13", r_goals.status_code == 200 and r_adv.status_code == 200 and "verdict" in r_adv.json(), f"Purchase advisor verdict={r_adv.json().get('verdict')}, delay={r_adv.json().get('max_goal_delay_days')}d")
    record("REQ-14", pt_ok and r_msgs.status_code == 200 and len(r_msgs.json().get("messages", [])) >= 1, f"GET /api/ai/messages count={r_msgs.json().get('count')}, grounding rejection={metrics['llm_grounding']['rejection_rate']}")
    record("REQ-15", pt_ok, "Assistant fixed-tool user-scoping & prompt-injection tests passed")

    sec_ok, sec_msg = _check_secrets()
    record("REQ-16", pt_ok and sec_ok, f"IDOR/NoSQL/rate-limit pytest={pt_ok}; {sec_msg}")

    # 4. UI lint + screenshots + build (REQ-17)
    ui_lint = subprocess.run([sys.executable, "scripts/ui_lint.py"], cwd=ROOT, capture_output=True, text=True)
    before_pngs = list((ROOT / "docs/ui/before").glob("*.png"))
    after_pngs = list((ROOT / "docs/ui/after").glob("*.png"))
    record("REQ-17", ui_lint.returncode == 0 and len(before_pngs) >= 16 and len(after_pngs) >= 12, f"ui_lint={ui_lint.returncode}, before={len(before_pngs)} pngs, after={len(after_pngs)} pngs")

    # 5. Deployed readiness + model registry (REQ-18)
    models = r_models.json().get("models", []) if r_models.status_code == 200 else []
    record("REQ-18", r_health.status_code == 200 and r_openapi.status_code == 200 and len(models) >= 2, f"models in registry={len(models)}, openapi=200, /api/ai/health=200")

    # 6. Evaluation artifacts (REQ-19)
    eval_files = ["results/metrics.json", "results/feedback_experiment.json", "results/anomaly_per_type.csv", "results/ablation.csv", "results/ablation_f1.png", "results/per_type_recall.png"]
    missing_eval = [f for f in eval_files if not (ROOT / f).exists()]
    record("REQ-19", len(missing_eval) == 0, "All evaluation JSON/CSV/PNG artifacts present" if not missing_eval else f"Missing: {missing_eval}")

    # 7. Docs (REQ-20)
    # Write REQUIREMENTS_STATUS.md first so REQ-20 sees it
    lines = [
        "# Requirements Verification Status (`docs/REQUIREMENTS_STATUS.md`)",
        "",
        "| Requirement | Status | Evidence |",
        "|---|---|---|",
    ]
    for r in results:
        lines.append(f"| {r['req']} | {r['status']} | {r['evidence']} |")

    devlogs = list((ROOT / "docs/devlog").glob("*.md"))
    readme_txt = (ROOT / "README.md").read_text(encoding="utf-8")
    missing_docs = [d for d in REQUIRED_DOCS if d != "docs/REQUIREMENTS_STATUS.md" and not (ROOT / d).exists()]
    req20_ok = len(missing_docs) == 0 and len(devlogs) >= 1 and "AI features" in readme_txt
    req20_ev = "All docs + devlogs + README AI features section present" if req20_ok else f"Missing docs={missing_docs}, devlogs={len(devlogs)}, readme_ai={'AI features' in readme_txt}"
    results.append({"req": "REQ-20", "status": "PASS" if req20_ok else "FAIL", "evidence": req20_ev})
    lines.append(f"| REQ-20 | {'PASS' if req20_ok else 'FAIL'} | {req20_ev} |")

    (ROOT / "docs/REQUIREMENTS_STATUS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    failed = [r for r in results if r["status"] != "PASS"]
    for r in results:
        print(f"{r['req']}: {r['status']} — {r['evidence']}")

    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

"""UI consistency, accessibility, and styling linter for new Spendora AI pages."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AI_PAGES = [
    ROOT / "frontend/src/components/ai/AiInsightsPanel.jsx",
    ROOT / "frontend/src/pages/Alerts.jsx",
    ROOT / "frontend/src/pages/BudgetsForecast.jsx",
    ROOT / "frontend/src/pages/Guardian.jsx",
    ROOT / "frontend/src/pages/Assistant.jsx",
    ROOT / "frontend/src/pages/SimulationLab.jsx",
    ROOT / "frontend/src/pages/ModelHealth.jsx",
]

REQUIRED_STYLE = ROOT / "frontend/src/styles/ai.css"


def main() -> int:
    failures: list[str] = []

    if not REQUIRED_STYLE.exists():
        failures.append("Missing frontend/src/styles/ai.css")
    else:
        css = REQUIRED_STYLE.read_text(encoding="utf-8")
        if "focus-visible" not in css:
            failures.append("ai.css missing focus-visible keyboard accessibility styles")
        if "@media (max-width: 900px)" not in css:
            failures.append("ai.css missing responsive media query")

    for p in AI_PAGES:
        if not p.exists():
            failures.append(f"Missing page/component: {p.name}")
            continue
        src = p.read_text(encoding="utf-8")
        if "Starting the server, this can take up to a minute" not in src:
            failures.append(f"{p.name}: missing Render cold-start message")
        if "empty-state" not in src:
            failures.append(f"{p.name}: missing empty-state handling")
        if not re.search(r"aria-|role=", src):
            failures.append(f"{p.name}: missing ARIA / role accessibility attributes")
        # Ensure we do not introduce external chart libraries
        if re.search(r"from ['\"](recharts|chart\.js|victory|nivo|apexcharts)", src):
            failures.append(f"{p.name}: forbidden external chart library imported")

    # Ensure Simulation Lab is explicitly marked synthetic and separated from ExpenseForm
    sim_src = (ROOT / "frontend/src/pages/SimulationLab.jsx").read_text(encoding="utf-8")
    if "Simulation mode: injected transactions are synthetic" not in sim_src:
        failures.append("SimulationLab.jsx missing required Simulation mode banner")

    exp_form_src = (ROOT / "frontend/src/components/expenses/ExpenseForm.jsx").read_text(encoding="utf-8")
    if "injectSimulation" in exp_form_src or "/lab/inject" in exp_form_src:
        failures.append("ExpenseForm.jsx must not mix simulation injection controls")

    if failures:
        for f in failures:
            print(f"[FAIL] {f}")
        return 1

    print(f"[PASS] ui_lint checked {len(AI_PAGES)} AI React modules and styles cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

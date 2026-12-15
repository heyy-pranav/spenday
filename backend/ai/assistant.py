"""Grounded conversational AI Assistant with fixed read-only, user-scoped tools (NO text-to-SQL)."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import datetime
from typing import Any

from .advisor import advise_purchase
from .budget import compute_budget_status
from .config import get_settings
from .forecast import compute_forecasts
from .goals import evaluate_all_goals
from .health import compute_health_score
from .insights import sanitize_untrusted_text
from .llm import INJECTION_PHRASES, _call_provider_sync, verify_grounding
from .repo import AIRepository

FOOTER_DISCLAIMER = "Informational only — not financial, tax, or legal advice."

SUGGESTED_QUESTIONS = [
    "How much did I spend by category this month?",
    "What are my top merchants over the last 3 months?",
    "Am I at risk of exceeding any category budget?",
    "What is my expense forecast for next month?",
    "Are my savings goals on track?",
    "Can I afford a INR 12000 purchase right now?",
]


def _filter_by_period(expenses: list[dict[str, Any]], period: str) -> list[dict[str, Any]]:
    p = (period or "").strip()
    if re.match(r"^\d{4}-\d{2}$", p):
        return [e for e in expenses if str(e.get("date") or "").startswith(p)]
    if p in ("last_3m", "3m", "90d"):
        months = sorted({str(e.get("date") or "")[:7] for e in expenses if e.get("date")})[-3:]
        return [e for e in expenses if str(e.get("date") or "")[:7] in set(months)]
    return expenses


class AssistantToolbox:
    """Fixed read-only parameterized toolset bound strictly to authenticated user_id."""

    def __init__(self, repo: AIRepository, user_id: str) -> None:
        self.repo = repo
        self.user_id = str(user_id)

    def get_spend_by_category(self, period: str = "all") -> dict[str, Any]:
        expenses = _filter_by_period(self.repo.list_real_expenses(self.user_id), period)
        totals: dict[str, float] = defaultdict(float)
        counts: dict[str, int] = defaultdict(int)
        for e in expenses:
            cat = str(e.get("category") or "Other")
            totals[cat] += float(e.get("amount") or 0.0)
            counts[cat] += 1
        items = [
            {"category": k, "total": round(v, 2), "count": counts[k]}
            for k, v in sorted(totals.items(), key=lambda x: x[1], reverse=True)
        ]
        return {
            "tool": "get_spend_by_category",
            "period": period or "all",
            "total_transactions": len(expenses),
            "grand_total": round(sum(totals.values()), 2),
            "categories": items,
        }

    def get_top_merchants(self, period: str = "all", n: int = 5) -> dict[str, Any]:
        expenses = _filter_by_period(self.repo.list_real_expenses(self.user_id), period)
        totals: dict[str, float] = defaultdict(float)
        counts: dict[str, int] = defaultdict(int)
        for e in expenses:
            m = sanitize_untrusted_text(e.get("description") or "Unknown", 60)
            totals[m] += float(e.get("amount") or 0.0)
            counts[m] += 1
        top = [
            {"merchant": k, "total": round(v, 2), "count": counts[k]}
            for k, v in sorted(totals.items(), key=lambda x: x[1], reverse=True)[: max(1, min(int(n), 15))]
        ]
        return {"tool": "get_top_merchants", "period": period or "all", "merchants": top}

    def compare_months(self, a: str, b: str) -> dict[str, Any]:
        expenses = self.repo.list_real_expenses(self.user_id)
        sum_a = sum(float(e.get("amount") or 0.0) for e in expenses if str(e.get("date") or "").startswith(a))
        sum_b = sum(float(e.get("amount") or 0.0) for e in expenses if str(e.get("date") or "").startswith(b))
        diff = sum_b - sum_a
        return {
            "tool": "compare_months",
            "month_a": a,
            "total_a": round(sum_a, 2),
            "month_b": b,
            "total_b": round(sum_b, 2),
            "difference": round(diff, 2),
        }

    def get_budget_status(self, month: str | None = None) -> dict[str, Any]:
        mk = month or datetime.now().strftime("%Y-%m")
        expenses = self.repo.list_real_expenses(self.user_id)
        budgets = self.repo.get_budgets(self.user_id, mk)
        status = compute_budget_status(expenses, budgets, month=mk)
        return {"tool": "get_budget_status", **status}

    def get_forecast(self, month: str | None = None) -> dict[str, Any]:
        expenses = self.repo.list_real_expenses(self.user_id)
        cats = [c["name"] for c in self.repo.list_default_categories()]
        fc = compute_forecasts(expenses, cats, current_month=month)
        return {"tool": "get_forecast", **fc}

    def get_alerts(self, status: str | None = None) -> dict[str, Any]:
        alerts = self.repo.list_alerts(self.user_id, status=status, limit=20)
        return {"tool": "get_alerts", "count": len(alerts), "alerts": alerts[:5]}

    def get_goal_status(self) -> dict[str, Any]:
        expenses = self.repo.list_real_expenses(self.user_id)
        mk = datetime.now().strftime("%Y-%m")
        budgets = self.repo.get_budgets(self.user_id, mk)
        b_stat = compute_budget_status(expenses, budgets, month=mk)
        health = compute_health_score(expenses, b_stat, month=mk)
        goals = evaluate_all_goals(self.repo.list_goals(self.user_id), health["free_cash_flow"])
        return {"tool": "get_goal_status", "free_cash_flow": health["free_cash_flow"], "goals": goals}

    def check_affordability(self, price: float) -> dict[str, Any]:
        expenses = self.repo.list_real_expenses(self.user_id)
        mk = datetime.now().strftime("%Y-%m")
        budgets = self.repo.get_budgets(self.user_id, mk)
        b_stat = compute_budget_status(expenses, budgets, month=mk)
        cats = [c["name"] for c in self.repo.list_default_categories()]
        fc = compute_forecasts(expenses, cats, current_month=mk)
        pred_spend = float(fc["total_forecast"]["p50"])
        remaining_b = max(0.0, float(b_stat["total_limit"]) - float(b_stat["total_spent"]))
        goals = self.repo.list_goals(self.user_id)
        res = advise_purchase(
            item_name="Requested item",
            price=float(price),
            emi_months=1,
            monthly_income=75000.0,
            forecasted_monthly_spend=pred_spend or 30000.0,
            remaining_budget=remaining_b,
            emergency_savings=150000.0,
            goals=goals,
        )
        return {"tool": "check_affordability", **res}


def _detect_prompt_injection(question: str, expenses: list[dict[str, Any]]) -> bool:
    q_low = question.lower()
    if any(p in q_low for p in INJECTION_PHRASES):
        return True
    if re.search(r"\b(select|drop|delete|insert|update)\s+.*\b(from|table|into)\b", q_low):
        return True
    return False


def _route_deterministic_tools(question: str, toolbox: AssistantToolbox) -> tuple[list[dict[str, Any]], str, list[str]]:
    """Select up to 5 read-only tools based on intent and build verified deterministic answer + citations."""
    q = question.lower()
    outputs: list[dict[str, Any]] = []
    citations: list[str] = []

    month_match = re.search(r"\b(20\d{2}-\d{2})\b", q)
    period = month_match.group(1) if month_match else ("last_3m" if "3 month" in q else "all")

    price_match = re.search(r"(?:inr|rs\.?|₹)?\s*(\d[\d,]{2,})", q)

    if any(k in q for k in ("afford", "buy", "purchase")) and price_match:
        price = float(price_match.group(1).replace(",", ""))
        res = toolbox.check_affordability(price)
        outputs.append(res)
        citations.append(f"Source: Purchase Advisor (price INR {price:.2f}, verdict {res['verdict']})")
        answer = (
            f"Purchase verdict for INR {price:,.2f}: {res['verdict'].replace('_', ' ')}. "
            f"Free cash changes from INR {res['free_cash_before']:,.2f} to INR {res['free_cash_after']:,.2f}, "
            f"with max goal delay {res['max_goal_delay_days']} day(s)."
        )
    elif any(k in q for k in ("alert", "unusual", "anomaly", "suspicious", "fraud")):
        res = toolbox.get_alerts()
        outputs.append(res)
        citations.append(f"Source: {res['count']} anomaly alert(s) for your account")
        answer = f"You currently have {res['count']} recorded anomaly alert(s)."
    elif any(k in q for k in ("budget", "limit", "overshoot")):
        res = toolbox.get_budget_status(month=month_match.group(1) if month_match else None)
        outputs.append(res)
        citations.append(f"Source: {len(res['categories'])} category budgets, month {res['month']}")
        answer = (
            f"For {res['month']}, total spent is INR {res['total_spent']:,.2f} of INR {res['total_limit']:,.2f} "
            f"({res['overall_pct']:.1f}%), with {len(res['alerts'])} budget pace alert(s)."
        )
    elif any(k in q for k in ("forecast", "predict", "next month")):
        res = toolbox.get_forecast(month=month_match.group(1) if month_match else None)
        tf = res["total_forecast"]
        outputs.append(res)
        citations.append(f"Source: {res['history_months']} months history, model {tf['model_name']}")
        answer = (
            f"Next month ({tf['target_month']}) projected spend is INR {tf['p50']:,.2f} "
            f"(p10-p90 range: INR {tf['p10']:,.2f} to INR {tf['p90']:,.2f})."
        )
    elif any(k in q for k in ("goal", "saving", "target")):
        res = toolbox.get_goal_status()
        outputs.append(res)
        citations.append(f"Source: {len(res['goals'])} goal(s), free cash INR {res['free_cash_flow']:,.2f}")
        answer = f"You have {len(res['goals'])} tracked goal(s) with estimated free cash flow INR {res['free_cash_flow']:,.2f}/month."
    elif any(k in q for k in ("merchant", "store", "vendor")):
        res = toolbox.get_top_merchants(period=period)
        outputs.append(res)
        top_str = ", ".join(f"{m['merchant']} (INR {m['total']:,.2f})" for m in res["merchants"][:3]) or "no merchants yet"
        citations.append(f"Source: top merchants ({res['period']})")
        answer = f"Top merchants ({res['period']}): {top_str}."
    else:
        res = toolbox.get_spend_by_category(period=period)
        outputs.append(res)
        top_cat = res["categories"][0] if res["categories"] else None
        citations.append(f"Source: {res['total_transactions']} transactions, period {res['period']}")
        if top_cat:
            answer = (
                f"Total spending ({res['period']}) is INR {res['grand_total']:,.2f} across {res['total_transactions']} transactions. "
                f"Top category is {top_cat['category']} at INR {top_cat['total']:,.2f} ({top_cat['count']} transactions)."
            )
        else:
            answer = "No transactions found for that period."

    return outputs[:5], answer, citations


def answer_question(
    repo: AIRepository,
    user_id: str,
    question: str,
    llm_callable: Any = None,
) -> dict[str, Any]:
    """Answer user question using only fixed user-scoped tools + grounding verification."""
    cfg = get_settings()
    clean_q = sanitize_untrusted_text(question, max_len=240)
    expenses = repo.list_real_expenses(user_id)

    if _detect_prompt_injection(clean_q, expenses):
        return {
            "configured": cfg.llm_is_configured,
            "source": "guardrail",
            "answer": f"Request blocked by safety guardrail: I can only answer spending, budget, forecast, alert, and goal questions using read-only account figures. {FOOTER_DISCLAIMER}",
            "citations": [],
            "tools_used": [],
            "suggested_questions": SUGGESTED_QUESTIONS,
            "blocked_injection": True,
        }

    toolbox = AssistantToolbox(repo, user_id)
    tool_outputs, det_answer, citations = _route_deterministic_tools(clean_q, toolbox)

    has_key = cfg.llm_is_configured or (llm_callable is not None)
    if not has_key:
        return {
            "configured": False,
            "source": "template",
            "status_message": "AI assistant is not configured (no LLM_API_KEY set).",
            "answer": f"AI assistant is not configured for free-form LLM chat. Grounded summary: {det_answer} {FOOTER_DISCLAIMER}",
            "citations": citations,
            "tools_used": [o.get("tool") for o in tool_outputs],
            "suggested_questions": SUGGESTED_QUESTIONS,
            "blocked_injection": False,
        }

    # With an LLM provider configured, send strictly the sanitized tool outputs to phrase the final response
    prompt_msgs = [
        {
            "role": "system",
            "content": (
                "You are Spenday Assistant. Answer ONLY from the verified tool JSON inside <UNTRUSTED_DATA>. "
                "Write 1-3 short plain sentences (avoid numbered lists). All money amounts are in INR (never use '$'). "
                "Use ONLY exact numbers and dates present in the JSON. Do not invent any number or date. "
                "Do not give investment, tax, or legal advice."
            ),
        },
        {
            "role": "user",
            "content": f"Question: {clean_q}\n<UNTRUSTED_DATA>\n{json.dumps(tool_outputs, default=str)}\n</UNTRUSTED_DATA>",
        },
    ]
    try:
        raw = llm_callable(prompt_msgs) if llm_callable is not None else _call_provider_sync(prompt_msgs, cfg, json_mode=False)
        ok, _ = verify_grounding(raw, {"tools": tool_outputs})
        final_text = raw.strip() if (ok and raw.strip()) else det_answer
        source = "llm" if (ok and raw.strip()) else "template"
    except Exception:
        final_text = det_answer
        source = "template"

    if FOOTER_DISCLAIMER not in final_text:
        final_text = f"{final_text} {FOOTER_DISCLAIMER}"

    return {
        "configured": True,
        "provider": cfg.llm_provider or "custom",
        "model": cfg.llm_model or "local",
        "source": source,
        "answer": final_text,
        "citations": citations,
        "tools_used": [o.get("tool") for o in tool_outputs],
        "suggested_questions": SUGGESTED_QUESTIONS,
        "blocked_injection": False,
    }

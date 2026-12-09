import json
from typing import Literal, Protocol

from app.core.config import get_settings
from app.schemas.finance import (
    AIChatMessage,
    AIChatResponse,
    AIInsightItem,
    AIInsightsResponse,
    DashboardResponse,
    MLInsightsResponse,
    TaxSummaryResponse,
    WealthSummaryResponse,
)
from app.services.ai.context import build_grounded_context

ProviderMode = Literal["demo", "gemini", "openai"]

STUDENT_QUESTIONS = [
    "How much can I safely spend per day this month?",
    "Where did most of my pocket money go?",
    "Are there any unusual spends or UPI micro-leaks?",
    "How much will I spend next month according to ML?",
]

EARNER_QUESTIONS = [
    "Where is most of my money going this month?",
    "Which tax regime saves me more (Old vs New) and what is my 80C status?",
    "What is my SIP portfolio XIRR and unrealized gain?",
    "What is next month's ML expense forecast and savings outlook?",
]


def _format_inr(amount: float, decimals: int = 0) -> str:
    sign = "-" if amount < 0 else ""
    abs_val = abs(amount)
    formatted = f"{abs_val:.{decimals}f}"
    int_part, *dec_part = formatted.split(".")
    if len(int_part) > 3:
        last3 = int_part[-3:]
        rest = int_part[:-3]
        groups: list[str] = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.insert(0, rest)
        int_part = ",".join(groups) + "," + last3
    suffix = f".{dec_part[0]}" if dec_part else ""
    return f"{sign}₹{int_part}{suffix}"


class BaseAIProvider(Protocol):
    mode: ProviderMode

    def generate_insights(
        self,
        dashboard: DashboardResponse,
        ml_insights: MLInsightsResponse | None = None,
        wealth: WealthSummaryResponse | None = None,
        tax: TaxSummaryResponse | None = None,
    ) -> AIInsightsResponse: ...

    def answer_question(
        self,
        question: str,
        dashboard: DashboardResponse,
        history: list[AIChatMessage],
        ml_insights: MLInsightsResponse | None = None,
        wealth: WealthSummaryResponse | None = None,
        tax: TaxSummaryResponse | None = None,
    ) -> AIChatResponse: ...


class DemoAIProvider:
    """Deterministic, SQL + ML grounded AI engine for Indian students and earners."""

    mode: ProviderMode = "demo"

    def generate_insights(
        self,
        dashboard: DashboardResponse,
        ml_insights: MLInsightsResponse | None = None,
        wealth: WealthSummaryResponse | None = None,
        tax: TaxSummaryResponse | None = None,
    ) -> AIInsightsResponse:
        kpis = dashboard.kpis
        ctx = build_grounded_context(dashboard, ml_insights, wealth=wealth, tax=tax)
        insights: list[AIInsightItem] = []

        # 1. Persona-specific runway or savings health
        if kpis.is_student_mode:
            depletion_txt = (
                f"Projected to deplete around day {kpis.projected_depletion_day} at current burn."
                if kpis.projected_depletion_day
                else "On track to stay positive through month-end."
            )
            insights.append(
                AIInsightItem(
                    id="student-daily-runway",
                    severity="warning" if kpis.projected_depletion_day else "positive",
                    title="Daily Pocket-Money Safe Limit",
                    detail=(
                        f"You can safely spend {_format_inr(kpis.daily_safe_spend)}/day across the "
                        f"remaining {kpis.days_remaining_in_month} days. {depletion_txt}"
                    ),
                    metric=f"{_format_inr(kpis.daily_safe_spend)}/day",
                )
            )
        else:
            insights.append(
                AIInsightItem(
                    id="savings-health",
                    severity="positive" if kpis.savings_rate_pct >= 20.0 else "warning",
                    title="Savings & Liquidity Runway",
                    detail=(
                        f"You retained {kpis.savings_rate_pct:.1f}% ({_format_inr(kpis.monthly_net_cash_flow)} surplus) "
                        f"with {kpis.emergency_runway_months:.1f} months of liquid emergency runway."
                    ),
                    metric=f"{kpis.savings_rate_pct:.1f}% saved",
                )
            )

        # 2. IsolationForest Anomaly insight
        open_anomalies = ctx.get("ml_insights", {}).get("open_anomalies", [])
        if open_anomalies:
            top_a = open_anomalies[0]
            insights.append(
                AIInsightItem(
                    id="ml-anomaly",
                    severity="warning",
                    title="Unusual Spend Flagged (IsolationForest)",
                    detail=str(top_a["reason"]),
                    metric=f"Score {top_a['severity']:.0f}",
                )
            )
        elif ctx["over_budget_categories"]:
            top = ctx["over_budget_categories"][0]
            insights.append(
                AIInsightItem(
                    id="budget-alert",
                    severity="warning",
                    title=f"{top['category']} Exceeded Budget",
                    detail=(
                        f"Spent {_format_inr(top['spent'])} vs {_format_inr(top['limit'])} limit "
                        f"({_format_inr(top['over_by'])} over)."
                    ),
                    metric=f"+{_format_inr(top['over_by'])}",
                )
            )

        # 3. UPI Micro-Spend Leak Audit
        if ml_insights and ml_insights.upi_micro_leaks.tx_count > 0:
            leaks = ml_insights.upi_micro_leaks
            insights.append(
                AIInsightItem(
                    id="upi-micro-leaks",
                    severity="info",
                    title="UPI Micro-Spend Leak Audit",
                    detail=(
                        f"{leaks.tx_count} small UPI/cash transactions totaled "
                        f"{_format_inr(leaks.total_amount)} ({leaks.pct_of_monthly_inflow:.1f}% of inflow)."
                    ),
                    metric=f"{_format_inr(leaks.total_amount)}",
                )
            )

        # 4. ML Next-Month Prediction
        if ml_insights:
            insights.append(
                AIInsightItem(
                    id="ml-forecast",
                    severity="info",
                    title=f"Next Month ML Forecast ({ml_insights.selected_model})",
                    detail=(
                        f"Predicted expenditure is {_format_inr(ml_insights.predicted_next_month_expense)} "
                        f"(Backtest MAE: {_format_inr(ml_insights.mae)}). "
                        f"Behavioral regime: {ml_insights.behavior_clusters.current_persona_cluster}."
                    ),
                    metric=_format_inr(ml_insights.predicted_next_month_expense),
                )
            )

        summary = (
            f"Available liquid balance is {_format_inr(kpis.available_liquid_balance)} with "
            f"{_format_inr(kpis.daily_safe_spend)}/day safe-to-spend and "
            f"{_format_inr(kpis.monthly_expenses)} in monthly spending."
        )
        return AIInsightsResponse(provider_mode="demo", summary=summary, insights=insights[:4])

    def answer_question(
        self,
        question: str,
        dashboard: DashboardResponse,
        history: list[AIChatMessage],
        ml_insights: MLInsightsResponse | None = None,
        wealth: WealthSummaryResponse | None = None,
        tax: TaxSummaryResponse | None = None,
    ) -> AIChatResponse:
        q = question.lower()
        kpis = dashboard.kpis
        ctx = build_grounded_context(dashboard, ml_insights, wealth=wealth, tax=tax)
        suggestions = STUDENT_QUESTIONS if kpis.is_student_mode else EARNER_QUESTIONS

        if tax and any(w in q for w in ("tax", "80c", "regime", "elss", "nps", "deduction")):
            answer = (
                f"For **FY {tax.financial_year}**, the **{tax.recommended_regime.upper()} Regime** is better, "
                f"saving **{_format_inr(tax.estimated_tax_savings)}/yr** "
                f"(New: {_format_inr(tax.new_regime.total_tax)} vs Old: {_format_inr(tax.old_regime.total_tax)}). "
                f"Section 80C claimed: **{_format_inr(tax.total_80c_claimed)}** "
                f"({_format_inr(tax.remaining_80c_headroom)} headroom left)."
            )
        elif wealth and any(w in q for w in ("xirr", "sip", "holding", "portfolio", "invest", "wealth")):
            xirr_txt = f"{wealth.portfolio_xirr_pct:.1f}% XIRR" if wealth.portfolio_xirr_pct is not None else "tracking returns"
            answer = (
                f"Your investment portfolio stands at **{_format_inr(wealth.total_current_value)}** "
                f"against **{_format_inr(wealth.total_invested)}** invested "
                f"(**{_format_inr(wealth.unrealized_gain)}** gain, {xirr_txt}), with active SIPs of "
                f"**{_format_inr(wealth.monthly_sip_commitment)}/mo**."
            )
        elif any(w in q for w in ("day", "daily", "safe", "pocket", "run out", "deplet")):
            dep_str = (
                f"At your current pace, your balance risks depleting around day {kpis.projected_depletion_day}."
                if kpis.projected_depletion_day
                else "You are tracking safely to end the month with a positive balance."
            )
            answer = (
                f"Your safe daily spending limit is **{_format_inr(kpis.daily_safe_spend)}/day** "
                f"for the remaining {kpis.days_remaining_in_month} days. Liquid balance across your bank & UPI "
                f"accounts is **{_format_inr(kpis.available_liquid_balance)}**. {dep_str}"
            )
        elif any(w in q for w in ("unusual", "anomal", "leak", "upi", "suspicious", "spike")):
            open_anoms = ctx.get("ml_insights", {}).get("open_anomalies", [])
            leaks = ml_insights.upi_micro_leaks if ml_insights else None
            parts = []
            if open_anoms:
                parts.append(f"**IsolationForest Anomaly:** {open_anoms[0]['reason']}")
            else:
                parts.append("No high-severity IsolationForest spending anomalies are currently open.")
            if leaks:
                parts.append(
                    f"**UPI Micro-Leaks:** {leaks.tx_count} small orders totaled "
                    f"**{_format_inr(leaks.total_amount)}** ({leaks.pct_of_monthly_inflow:.1f}% of inflow)."
                )
            answer = " ".join(parts)
        elif any(w in q for w in ("predict", "forecast", "next month", "ml", "save")):
            if ml_insights:
                answer = (
                    f"Using **{ml_insights.selected_model}** (Backtest MAE {_format_inr(ml_insights.mae)}, "
                    f"RMSE {_format_inr(ml_insights.rmse)}), next month's predicted expenditure is "
                    f"**{_format_inr(ml_insights.predicted_next_month_expense)}**. Against "
                    f"**{_format_inr(kpis.monthly_income)}** expected inflow, projected surplus is "
                    f"**{_format_inr(kpis.monthly_income - ml_insights.predicted_next_month_expense)}**."
                )
            else:
                answer = f"Your trailing monthly net cash flow is **{_format_inr(kpis.monthly_net_cash_flow)}**."
        elif any(w in q for w in ("budget", "exceed", "limit", "reduce", "recommend")):
            over = ctx["over_budget_categories"]
            recs = ctx.get("ml_insights", {}).get("budget_recommendations", [])
            if over:
                over_txt = ", ".join(
                    f"{c['category']} ({_format_inr(c['spent'])} vs {_format_inr(c['limit'])})"
                    for c in over
                )
                answer = f"**Over budget:** {over_txt}. "
            else:
                answer = "All categories are currently within monthly budget limits. "
            if recs:
                r = recs[0]
                answer += f"Top recommendation: {r['rationale']}"
        elif any(w in q for w in ("sub", "recurring", "bill")):
            subs = ctx["subscriptions"]
            sub_total = sum(s["amount"] for s in subs)
            names = ", ".join(f"{s['merchant']} ({_format_inr(s['amount'])})" for s in subs)
            answer = (
                f"Recurring mobile/OTT/subscription plans total **{_format_inr(sub_total)}/month**: "
                f"{names or 'none detected'}. Total fixed commitments are "
                f"**{_format_inr(ctx['recurring_monthly_total'])}/month**."
            )
        else:
            top = ctx["top_categories"][:3]
            top_str = ", ".join(
                f"**{c['category']}** ({_format_inr(c['amount'])}, {c['share_pct']:.0f}%)"
                for c in top
            )
            answer = (
                f"Monthly expenses totaled **{_format_inr(kpis.monthly_expenses)}** against "
                f"**{_format_inr(kpis.monthly_income)}** inflow ({kpis.savings_rate_pct:.1f}% saved). "
                f"Top spending categories: {top_str}."
            )

        return AIChatResponse(
            provider_mode="demo",
            answer=answer,
            suggested_questions=suggestions,
            grounded_metrics={
                "available_liquid_balance": kpis.available_liquid_balance,
                "monthly_income": kpis.monthly_income,
                "monthly_expenses": kpis.monthly_expenses,
                "daily_safe_spend": kpis.daily_safe_spend,
                "savings_rate_pct": kpis.savings_rate_pct,
            },
        )


class GeminiAIProvider:
    mode: ProviderMode = "gemini"

    def __init__(self, api_key: str, model: str) -> None:
        self.api_key = api_key
        self.model = model
        self._fallback = DemoAIProvider()

    def _call_gemini(self, prompt: str) -> str:
        from google import genai

        client = genai.Client(api_key=self.api_key)
        response = client.models.generate_content(model=self.model, contents=prompt)
        return (response.text or "").strip()

    def generate_insights(
        self,
        dashboard: DashboardResponse,
        ml_insights: MLInsightsResponse | None = None,
        wealth: WealthSummaryResponse | None = None,
        tax: TaxSummaryResponse | None = None,
    ) -> AIInsightsResponse:
        ctx = build_grounded_context(dashboard, ml_insights, wealth=wealth, tax=tax)
        prompt = (
            "You are FinSight AI for Indian personal finance (INR / ₹). "
            "Adapt tone to the user's persona (`student_allowance` vs `salaried_earner`). "
            "Return ONLY valid JSON with keys `summary` (1 concise sentence) and `insights` "
            "(3-4 objects with `id`, `severity` ['positive'|'info'|'warning'], `title`, `detail`, `metric`). "
            "Never invent numbers.\n\n"
            f"METRICS:\n{json.dumps(ctx)}"
        )
        try:
            raw = self._call_gemini(prompt)
            cleaned = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            parsed = json.loads(cleaned)
            items = [AIInsightItem(**item) for item in parsed["insights"][:4]]
            return AIInsightsResponse(
                provider_mode="gemini",
                summary=str(parsed["summary"]),
                insights=items,
            )
        except Exception:
            return self._fallback.generate_insights(dashboard, ml_insights, wealth=wealth, tax=tax)

    def answer_question(
        self,
        question: str,
        dashboard: DashboardResponse,
        history: list[AIChatMessage],
        ml_insights: MLInsightsResponse | None = None,
        wealth: WealthSummaryResponse | None = None,
        tax: TaxSummaryResponse | None = None,
    ) -> AIChatResponse:
        ctx = build_grounded_context(dashboard, ml_insights, wealth=wealth, tax=tax)
        kpis = dashboard.kpis
        suggestions = STUDENT_QUESTIONS if kpis.is_student_mode else EARNER_QUESTIONS
        history_text = "\n".join(f"{m.role.upper()}: {m.content}" for m in history[-4:])
        prompt = (
            "You are FinSight AI, an Indian personal financial assistant (INR / ₹). "
            "Answer strictly using the verified SQL & ML metrics JSON below under 120 words.\n\n"
            f"METRICS:\n{json.dumps(ctx)}\n\nHISTORY:\n{history_text}\n\nQUESTION: {question}"
        )
        try:
            answer = self._call_gemini(prompt)
            if not answer:
                raise ValueError("Empty Gemini response")
            return AIChatResponse(
                provider_mode="gemini",
                answer=answer,
                suggested_questions=suggestions,
                grounded_metrics={
                    "available_liquid_balance": kpis.available_liquid_balance,
                    "monthly_income": kpis.monthly_income,
                    "monthly_expenses": kpis.monthly_expenses,
                    "daily_safe_spend": kpis.daily_safe_spend,
                    "savings_rate_pct": kpis.savings_rate_pct,
                },
            )
        except Exception:
            return self._fallback.answer_question(question, dashboard, history, ml_insights, wealth=wealth, tax=tax)


class OpenAIProvider:
    mode: ProviderMode = "openai"

    def __init__(self, api_key: str, model: str) -> None:
        self.api_key = api_key
        self.model = model
        self._fallback = DemoAIProvider()

    def _call_openai(self, system_prompt: str, user_prompt: str) -> str:
        from openai import OpenAI

        client = OpenAI(api_key=self.api_key)
        completion = client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.2,
        )
        return (completion.choices[0].message.content or "").strip()

    def generate_insights(
        self,
        dashboard: DashboardResponse,
        ml_insights: MLInsightsResponse | None = None,
        wealth: WealthSummaryResponse | None = None,
        tax: TaxSummaryResponse | None = None,
    ) -> AIInsightsResponse:
        ctx = build_grounded_context(dashboard, ml_insights, wealth=wealth, tax=tax)
        system = (
            "You are FinSight AI for Indian personal finance (INR / ₹). Output strictly JSON with keys "
            "`summary` and `insights` (3-4 items with `id`, `severity`, `title`, `detail`, `metric`)."
        )
        try:
            raw = self._call_openai(system, json.dumps(ctx))
            cleaned = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            parsed = json.loads(cleaned)
            items = [AIInsightItem(**item) for item in parsed["insights"][:4]]
            return AIInsightsResponse(
                provider_mode="openai",
                summary=str(parsed["summary"]),
                insights=items,
            )
        except Exception:
            return self._fallback.generate_insights(dashboard, ml_insights, wealth=wealth, tax=tax)

    def answer_question(
        self,
        question: str,
        dashboard: DashboardResponse,
        history: list[AIChatMessage],
        ml_insights: MLInsightsResponse | None = None,
        wealth: WealthSummaryResponse | None = None,
        tax: TaxSummaryResponse | None = None,
    ) -> AIChatResponse:
        ctx = build_grounded_context(dashboard, ml_insights, wealth=wealth, tax=tax)
        kpis = dashboard.kpis
        suggestions = STUDENT_QUESTIONS if kpis.is_student_mode else EARNER_QUESTIONS
        system = (
            "You are FinSight AI, an Indian personal financial assistant (INR / ₹). "
            "Answer strictly using the provided JSON metrics under 120 words."
        )
        history_text = "\n".join(f"{m.role}: {m.content}" for m in history[-4:])
        user_msg = f"Metrics:\n{json.dumps(ctx)}\n\nHistory:\n{history_text}\n\nQuestion: {question}"
        try:
            answer = self._call_openai(system, user_msg)
            if not answer:
                raise ValueError("Empty OpenAI response")
            return AIChatResponse(
                provider_mode="openai",
                answer=answer,
                suggested_questions=suggestions,
                grounded_metrics={
                    "available_liquid_balance": kpis.available_liquid_balance,
                    "monthly_income": kpis.monthly_income,
                    "monthly_expenses": kpis.monthly_expenses,
                    "daily_safe_spend": kpis.daily_safe_spend,
                    "savings_rate_pct": kpis.savings_rate_pct,
                },
            )
        except Exception:
            return self._fallback.answer_question(question, dashboard, history, ml_insights, wealth=wealth, tax=tax)


def resolve_ai_provider() -> BaseAIProvider:
    settings = get_settings()
    choice = settings.ai_provider.lower().strip()

    if choice == "demo":
        return DemoAIProvider()
    if choice == "gemini" and settings.gemini_api_key:
        return GeminiAIProvider(settings.gemini_api_key, settings.gemini_model)
    if choice == "openai" and settings.openai_api_key:
        return OpenAIProvider(settings.openai_api_key, settings.openai_model)

    if choice == "auto":
        if settings.gemini_api_key:
            return GeminiAIProvider(settings.gemini_api_key, settings.gemini_model)
        if settings.openai_api_key:
            return OpenAIProvider(settings.openai_api_key, settings.openai_model)

    return DemoAIProvider()

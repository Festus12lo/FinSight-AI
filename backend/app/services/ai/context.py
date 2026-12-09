from typing import Any
from app.schemas.finance import (
    DashboardResponse,
    MLInsightsResponse,
    TaxSummaryResponse,
    WealthSummaryResponse,
)


def build_grounded_context(
    dashboard: DashboardResponse,
    ml_insights: MLInsightsResponse | None = None,
    wealth: WealthSummaryResponse | None = None,
    tax: TaxSummaryResponse | None = None,
) -> dict[str, Any]:
    """Assemble compact, verified financial + ML metrics for AI grounding."""
    kpis = dashboard.kpis
    top_categories = [
        {
            "category": c.category,
            "amount": c.amount,
            "share_pct": c.share_pct,
            "budget_limit": c.budget_limit,
            "mom_change_pct": c.mom_change_pct,
        }
        for c in dashboard.category_breakdown[:6]
    ]
    recurring_total = round(sum(r.monthly_amount for r in dashboard.recurring_charges), 2)
    subscriptions = [
        {"merchant": r.merchant, "amount": r.monthly_amount, "category": r.category}
        for r in dashboard.recurring_charges
        if r.category in ("Subscriptions", "Mobile & Bills")
    ]
    over_budget = [
        {
            "category": c.category,
            "spent": c.amount,
            "limit": c.budget_limit,
            "over_by": round(c.amount - c.budget_limit, 2),
        }
        for c in dashboard.category_breakdown
        if c.budget_limit is not None and c.amount > c.budget_limit
    ]
    spiking_categories = [
        {"category": c.category, "mom_change_pct": c.mom_change_pct, "amount": c.amount}
        for c in dashboard.category_breakdown
        if c.mom_change_pct is not None and c.mom_change_pct >= 20.0
    ]

    ctx: dict[str, Any] = {
        "persona": "student_allowance" if kpis.is_student_mode else "salaried_earner",
        "kpis": kpis.model_dump(),
        "top_categories": top_categories,
        "over_budget_categories": over_budget,
        "spiking_categories": spiking_categories,
        "recurring_monthly_total": recurring_total,
        "subscriptions": subscriptions,
        "payment_rails": [r.model_dump() for r in dashboard.payment_rails],
        "forecast_horizon": [f.model_dump() for f in dashboard.forecast],
        "accounts": [
            {"name": a.name, "type": a.account_type, "balance": a.balance}
            for a in dashboard.accounts
        ],
    }

    if ml_insights is not None:
        ctx["ml_insights"] = {
            "selected_model": ml_insights.selected_model,
            "predicted_next_month_expense": ml_insights.predicted_next_month_expense,
            "mae": ml_insights.mae,
            "rmse": ml_insights.rmse,
            "projected_depletion_day": ml_insights.projected_depletion_day,
            "upi_micro_leaks": ml_insights.upi_micro_leaks.model_dump(),
            "behavior_cluster": ml_insights.behavior_clusters.current_persona_cluster,
            "open_anomalies": [
                {
                    "merchant": a.merchant,
                    "amount": a.amount,
                    "severity": a.severity_score,
                    "reason": a.reason,
                }
                for a in ml_insights.anomalies
                if a.status == "open"
            ][:3],
            "budget_recommendations": [
                r.model_dump() for r in ml_insights.budget_recommendations[:3]
            ],
        }

    if wealth is not None:
        ctx["wealth"] = {
            "total_invested": wealth.total_invested,
            "total_current_value": wealth.total_current_value,
            "unrealized_gain": wealth.unrealized_gain,
            "portfolio_xirr_pct": wealth.portfolio_xirr_pct,
            "monthly_sip_commitment": wealth.monthly_sip_commitment,
        }

    if tax is not None:
        ctx["tax"] = {
            "financial_year": tax.financial_year,
            "recommended_regime": tax.recommended_regime,
            "new_regime_tax": tax.new_regime.total_tax,
            "old_regime_tax": tax.old_regime.total_tax,
            "estimated_tax_savings": tax.estimated_tax_savings,
            "total_80c_claimed": tax.total_80c_claimed,
            "remaining_80c_headroom": tax.remaining_80c_headroom,
        }

    return ctx

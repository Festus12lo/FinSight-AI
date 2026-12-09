from collections import defaultdict
import numpy as np
from sklearn.cluster import KMeans

from app.models.finance import Transaction
from app.schemas.finance import (
    BehaviorClusterSummary,
    BudgetRecommendationItem,
    CashFlowPoint,
    SipSimulateRequest,
    SipSimulateResponse,
    SipYearPoint,
)

DISCRETIONARY_CATEGORIES = {"Food & Dining", "Shopping", "Travel", "Subscriptions", "Entertainment"}


def generate_budget_recommendations(
    transactions: list[Transaction],
    budget_map: dict[str, float],
    monthly_income: float,
    is_student: bool,
) -> list[BudgetRecommendationItem]:
    """Recommend smart category budgets using trimmed historical averages & discretionary caps."""
    by_cat_month: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for tx in transactions:
        if tx.amount >= 0 or tx.tx_type in ("sip_goal", "transfer"):
            continue
        m_key = f"{tx.tx_date.year:04d}-{tx.tx_date.month:02d}"
        by_cat_month[tx.category][m_key] += abs(tx.amount)

    step = 20.0 if (is_student and monthly_income <= 2000.0) else 250.0
    recs: list[BudgetRecommendationItem] = []

    for cat, month_map in sorted(by_cat_month.items()):
        vals = sorted(month_map.values())
        if not vals:
            continue
        # Trimmed median/mean to ignore single unusual spike months
        med = float(np.median(vals))
        curr_limit = budget_map.get(cat)

        if cat in DISCRETIONARY_CATEGORIES:
            # Suggest gentle 12% optimization below unadjusted mean if spending grew
            mean_val = float(np.mean(vals))
            raw_rec = min(mean_val * 0.88, med * 1.02)
            rec_limit = max(step, round(raw_rec / step) * step)
            savings = max(0.0, round(mean_val - rec_limit, 2))
            rationale = (
                f"Trimming 12% on discretionary {cat} saves ₹{savings:,.0f}/mo without lifestyle strain."
                if savings > 0
                else f"{cat} stays well-contained near your median of ₹{med:,.0f}/mo."
            )
        else:
            rec_limit = max(step, round((med * 1.05) / step) * step)
            savings = max(0.0, round((curr_limit - rec_limit), 2)) if curr_limit and curr_limit > rec_limit else 0.0
            rationale = f"Essential category aligned to 105% of your ₹{med:,.0f} median baseline."

        recs.append(
            BudgetRecommendationItem(
                category=cat,
                current_limit=curr_limit,
                avg_monthly_spend=round(float(np.mean(vals)), 2),
                recommended_limit=round(rec_limit, 2),
                potential_savings=savings,
                rationale=rationale,
            )
        )

    recs.sort(key=lambda r: r.potential_savings, reverse=True)
    return recs


def cluster_monthly_behaviors(cash_flow: list[CashFlowPoint]) -> BehaviorClusterSummary:
    """Segment historical months using KMeans into behavioral spending regimes."""
    valid = [p for p in cash_flow if p.income > 0]
    if len(valid) < 3:
        return BehaviorClusterSummary(
            current_persona_cluster="Balanced Pace",
            cluster_description="Collecting 3+ months of cash flow to segment behavioral patterns.",
            clusters=[{"label": "Balanced Pace", "months": len(valid), "avg_savings_rate": valid[-1].savings_rate if valid else 0.0}],
        )

    X = np.array(
        [[p.savings_rate, p.expenses / max(p.income, 1.0)] for p in valid],
        dtype=float,
    )
    k = min(3, len(valid))
    km = KMeans(n_clusters=k, n_init=10, random_state=42)
    labels = km.fit_predict(X)

    # Order clusters by centroid savings_rate descending -> Frugal Saver, Balanced Pace, Surge / Festive
    centroids = km.cluster_centers_
    ordered_ids = sorted(range(k), key=lambda cid: centroids[cid][0], reverse=True)
    names = ["Frugal Discipline", "Balanced Pace", "Surge / High-Spend"]
    id_to_name = {cid: names[idx] for idx, cid in enumerate(ordered_ids)}

    cluster_buckets: dict[str, list[CashFlowPoint]] = defaultdict(list)
    for pt, cid in zip(valid, labels):
        cluster_buckets[id_to_name[int(cid)]].append(pt)

    current_label = id_to_name[int(labels[-1])]
    descriptions = {
        "Frugal Discipline": "Your recent complete month sits in your highest-retention savings regime.",
        "Balanced Pace": "Spending and savings remain steady within your historical median.",
        "Surge / High-Spend": "Higher discretionary outflows shifted this period into a high-spend cluster.",
    }

    summary_rows = [
        {
            "label": cname,
            "months": len(pts),
            "avg_savings_rate": round(float(np.mean([p.savings_rate for p in pts])), 1),
        }
        for cname, pts in cluster_buckets.items()
    ]

    return BehaviorClusterSummary(
        current_persona_cluster=current_label,
        cluster_description=descriptions.get(current_label, ""),
        clusters=summary_rows,
    )


def simulate_sip_monte_carlo(req: SipSimulateRequest) -> SipSimulateResponse:
    """Vectorized 1,000-path Monte Carlo simulation for Student Micro-Goals & Wealth Step-Up SIPs."""
    rng = np.random.default_rng(42)
    n_sims = 1000
    months = req.years * 12

    mu_annual = req.expected_cagr_pct / 100.0
    sigma_annual = 0.14 if req.expected_cagr_pct >= 10 else 0.06
    dt = 1.0 / 12.0
    drift = (mu_annual - 0.5 * sigma_annual ** 2) * dt
    vol = sigma_annual * np.sqrt(dt)

    paths = np.full(n_sims, float(req.initial_corpus), dtype=float)
    total_invested = float(req.initial_corpus)
    series: list[SipYearPoint] = []

    for m in range(1, months + 1):
        year_idx = (m - 1) // 12
        curr_contrib = req.monthly_contribution * ((1.0 + req.annual_step_up_pct / 100.0) ** year_idx)
        shocks = rng.normal(drift, vol, size=n_sims)
        paths = (paths + curr_contrib) * np.exp(shocks)
        total_invested += curr_contrib

        if m % 12 == 0:
            p10, p50, p90 = np.percentile(paths, [10, 50, 90])
            series.append(
                SipYearPoint(
                    year=m // 12,
                    total_invested=round(total_invested, 0),
                    p10_corpus=round(float(p10), 0),
                    p50_corpus=round(float(p50), 0),
                    p90_corpus=round(float(p90), 0),
                )
            )

    last = series[-1]
    return SipSimulateResponse(
        final_invested=last.total_invested,
        final_p10=last.p10_corpus,
        final_p50=last.p50_corpus,
        final_p90=last.p90_corpus,
        series=series,
    )

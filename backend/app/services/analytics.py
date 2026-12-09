from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.finance import (
    Account,
    BudgetGoal,
    NetWorthSnapshot,
    Prediction,
    RecurringRule,
    Transaction,
    User,
)
from app.schemas.finance import (
    AccountRead,
    CashFlowPoint,
    CategorySpend,
    DashboardKPIs,
    DashboardResponse,
    MLInsightsResponse,
    NetWorthPoint,
    PaymentRailBreakdown,
    RecurringCharge,
    UserRead,
    WeeklyTrendPoint,
)
from app.services.ml.anomalies import compute_upi_micro_leaks, sync_and_detect_anomalies
from app.services.ml.forecaster import (
    build_cash_flow_forecast,
    build_daily_burn_forecast,
    forecast_categories,
)
from app.services.ml.recommender import cluster_monthly_behaviors, generate_budget_recommendations
from app.services.recurring import monthly_equivalent


def _month_key(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def _month_label(month_key: str) -> str:
    year, month = map(int, month_key.split("-"))
    return date(year, month, 1).strftime("%b %Y")


def _shift_month_key(anchor: date, offset_months: int) -> str:
    total = anchor.year * 12 + (anchor.month - 1) + offset_months
    year, month_idx = divmod(total, 12)
    return f"{year:04d}-{month_idx + 1:02d}"


def _pct_change(current: float, previous: float) -> float:
    if abs(previous) < 1e-9:
        return 0.0
    return round(((current - previous) / abs(previous)) * 100.0, 1)


def _is_student_user(user: User, monthly_income: float, accounts: list[Account]) -> bool:
    if user.persona_type.startswith("student"):
        return True
    has_credit_or_tax = any(a.account_type in ("credit_card", "tax_vault") for a in accounts)
    return (not has_credit_or_tax) and max(monthly_income, user.monthly_income_target) <= 15000.0


def _is_consumption_expense(tx: Transaction) -> bool:
    return tx.amount < 0 and tx.tx_type not in ("sip_goal", "transfer")


def _is_real_income(tx: Transaction) -> bool:
    return tx.amount >= 0 and tx.tx_type != "transfer"


def compute_cash_flow_series(
    transactions: list[Transaction],
    months: int = 12,
    anchor: date | None = None,
) -> list[CashFlowPoint]:
    ref_date = anchor or date.today()
    month_keys = [_shift_month_key(ref_date, offset) for offset in range(-(months - 1), 1)]

    income_by_month: dict[str, float] = defaultdict(float)
    expense_by_month: dict[str, float] = defaultdict(float)

    for tx in transactions:
        m_key = _month_key(tx.tx_date)
        if _is_real_income(tx):
            income_by_month[m_key] += tx.amount
        elif _is_consumption_expense(tx):
            expense_by_month[m_key] += abs(tx.amount)

    series: list[CashFlowPoint] = []
    for m_key in month_keys:
        inc = round(income_by_month[m_key], 2)
        exp = round(expense_by_month[m_key], 2)
        net = round(inc - exp, 2)
        savings_rate = round((net / inc) * 100.0, 1) if inc > 0 else 0.0
        series.append(
            CashFlowPoint(
                month=m_key,
                label=_month_label(m_key),
                income=inc,
                expenses=exp,
                net_cash_flow=net,
                savings_rate=savings_rate,
            )
        )
    return series


def compute_weekly_trend(
    transactions: list[Transaction],
    weeks: int = 8,
    anchor: date | None = None,
) -> list[WeeklyTrendPoint]:
    """Aggregate trailing 8 weeks of income and consumption expenses."""
    today = anchor or date.today()
    current_monday = today - timedelta(days=today.weekday())
    buckets: list[tuple[date, date]] = [
        (current_monday - timedelta(weeks=w), current_monday - timedelta(weeks=w) + timedelta(days=6))
        for w in range(weeks - 1, -1, -1)
    ]

    points: list[WeeklyTrendPoint] = []
    for start_d, end_d in buckets:
        inc = sum(
            tx.amount
            for tx in transactions
            if start_d <= tx.tx_date <= end_d and _is_real_income(tx)
        )
        exp = sum(
            abs(tx.amount)
            for tx in transactions
            if start_d <= tx.tx_date <= end_d and _is_consumption_expense(tx)
        )
        points.append(
            WeeklyTrendPoint(
                week_label=start_d.strftime("%d %b"),
                expenses=round(exp, 2),
                income=round(inc, 2),
            )
        )
    return points


def compute_payment_rails(transactions: list[Transaction]) -> list[PaymentRailBreakdown]:
    counts: dict[str, int] = defaultdict(int)
    totals: dict[str, float] = defaultdict(float)

    for tx in transactions:
        if tx.amount >= 0 or tx.tx_type == "transfer":
            continue
        rail = tx.payment_method or "UPI"
        counts[rail] += 1
        totals[rail] += abs(tx.amount)

    grand_total = sum(totals.values()) or 1.0
    items = [
        PaymentRailBreakdown(
            payment_method=rail,
            tx_count=counts[rail],
            total_spend=round(total, 2),
            share_pct=round((total / grand_total) * 100.0, 1),
        )
        for rail, total in sorted(totals.items(), key=lambda x: x[1], reverse=True)
    ]
    return items


def compute_category_breakdown(
    transactions: list[Transaction],
    budget_map: dict[str, float],
    target_month: str | None = None,
    anchor: date | None = None,
    allow_prev_month_fallback: bool = True,
) -> list[CategorySpend]:
    ref_date = anchor or date.today()
    current_month = target_month or _month_key(ref_date)
    prev_month = _shift_month_key(date(int(current_month[:4]), int(current_month[5:7]), 1), -1)

    curr_totals: dict[str, float] = defaultdict(float)
    prev_totals: dict[str, float] = defaultdict(float)

    for tx in transactions:
        if not _is_consumption_expense(tx):
            continue
        m_key = _month_key(tx.tx_date)
        if m_key == current_month:
            curr_totals[tx.category] += abs(tx.amount)
        elif m_key == prev_month:
            prev_totals[tx.category] += abs(tx.amount)

    if allow_prev_month_fallback and not curr_totals and prev_totals:
        current_month = prev_month
        prev_month = _shift_month_key(date(int(current_month[:4]), int(current_month[5:7]), 1), -1)
        curr_totals = prev_totals
        prev_totals = defaultdict(float)
        for tx in transactions:
            if _is_consumption_expense(tx) and _month_key(tx.tx_date) == prev_month:
                prev_totals[tx.category] += abs(tx.amount)

    total_spend = sum(curr_totals.values()) or 1.0
    items: list[CategorySpend] = []
    for category, amount in sorted(curr_totals.items(), key=lambda x: x[1], reverse=True):
        prev_amt = prev_totals.get(category, 0.0)
        mom = _pct_change(amount, prev_amt) if prev_amt > 0 else None
        items.append(
            CategorySpend(
                category=category,
                amount=round(amount, 2),
                share_pct=round((amount / total_spend) * 100.0, 1),
                budget_limit=budget_map.get(category),
                mom_change_pct=mom,
            )
        )
    return items


def detect_recurring_charges(transactions: list[Transaction]) -> list[RecurringCharge]:
    by_merchant: dict[str, list[Transaction]] = defaultdict(list)
    for tx in transactions:
        if tx.amount < 0 and tx.tx_type != "transfer":
            by_merchant[tx.merchant].append(tx)

    recurring: list[RecurringCharge] = []
    for merchant, txs in by_merchant.items():
        distinct_months = {_month_key(tx.tx_date) for tx in txs}
        amounts = [abs(tx.amount) for tx in txs]
        avg_amt = sum(amounts) / len(amounts)
        low_variance = avg_amt > 0 and (max(amounts) - min(amounts)) <= 0.15 * avg_amt
        flagged = any(tx.is_recurring for tx in txs)
        if flagged or (len(distinct_months) >= 3 and low_variance):
            recurring.append(
                RecurringCharge(
                    merchant=merchant,
                    category=txs[0].category,
                    monthly_amount=round(avg_amt, 2),
                    occurrences=len(distinct_months),
                )
            )
    recurring.sort(key=lambda r: r.monthly_amount, reverse=True)
    return recurring


def _select_active_cash_flow_month(
    cash_flow: list[CashFlowPoint],
) -> tuple[CashFlowPoint | None, CashFlowPoint | None]:
    latest_cf = cash_flow[-1] if cash_flow else None
    prev_cf = cash_flow[-2] if len(cash_flow) >= 2 else None
    is_partial = (
        latest_cf is not None
        and prev_cf is not None
        and prev_cf.income > 0
        and (
            latest_cf.income == 0
            or (prev_cf.expenses > 0 and latest_cf.expenses < 0.35 * prev_cf.expenses)
        )
    )
    if is_partial and prev_cf is not None:
        return prev_cf, (cash_flow[-3] if len(cash_flow) >= 3 else None)
    return latest_cf, prev_cf


def build_dashboard_data(
    db: Session,
    user: User,
    months: int = 12,
    forecast_months: int = 4,
    account_id: int | None = None,
) -> DashboardResponse:
    accounts = list(
        db.scalars(select(Account).where(Account.user_id == user.id).order_by(Account.id)).all()
    )
    tx_stmt = select(Transaction).where(Transaction.user_id == user.id)
    if account_id is not None:
        tx_stmt = tx_stmt.where(Transaction.account_id == account_id)
    transactions = list(
        db.scalars(tx_stmt.order_by(Transaction.tx_date.desc(), Transaction.id.desc())).all()
    )

    budgets = {
        b.category: b.monthly_limit
        for b in db.scalars(select(BudgetGoal).where(BudgetGoal.user_id == user.id)).all()
    }
    snapshots = list(
        db.scalars(
            select(NetWorthSnapshot)
            .where(NetWorthSnapshot.user_id == user.id)
            .order_by(NetWorthSnapshot.snapshot_date.asc())
        ).all()
    )

    total_assets = round(sum(a.balance for a in accounts if a.balance >= 0), 2)
    total_liabilities = round(sum(-a.balance for a in accounts if a.balance < 0), 2)
    net_worth = round(total_assets - total_liabilities, 2)
    liquid_balance = round(
        sum(a.balance for a in accounts if a.account_type in ("checking", "savings") and a.balance > 0),
        2,
    )

    nw_series = [
        NetWorthPoint(
            month=_month_key(s.snapshot_date),
            label=_month_label(_month_key(s.snapshot_date)),
            total_assets=round(s.total_assets, 2),
            total_liabilities=round(s.total_liabilities, 2),
            net_worth=round(s.net_worth, 2),
        )
        for s in snapshots[-months:]
    ]
    net_worth_mom_pct = (
        _pct_change(nw_series[-1].net_worth, nw_series[-2].net_worth)
        if len(nw_series) >= 2
        else 0.0
    )

    cash_flow = compute_cash_flow_series(transactions, months=months)
    active_cf, prior_cf = _select_active_cash_flow_month(cash_flow)

    monthly_income = active_cf.income if active_cf else 0.0
    monthly_expenses = active_cf.expenses if active_cf else 0.0
    monthly_net = active_cf.net_cash_flow if active_cf else 0.0
    savings_rate = active_cf.savings_rate if active_cf else 0.0
    cash_flow_mom_pct = _pct_change(monthly_net, prior_cf.net_cash_flow) if prior_cf else 0.0

    forecast, _, _, _ = build_cash_flow_forecast(
        cash_flow=cash_flow,
        current_net_worth=net_worth,
        horizon_months=forecast_months,
    )
    projected_90d = forecast[min(2, len(forecast) - 1)].projected_net_worth if forecast else net_worth

    target_month = active_cf.month if active_cf else None
    category_breakdown = compute_category_breakdown(
        transactions=transactions,
        budget_map=budgets,
        target_month=target_month,
    )
    recurring = detect_recurring_charges(transactions)
    weekly_trend = compute_weekly_trend(transactions, weeks=8)
    payment_rails = compute_payment_rails(transactions)

    is_student = _is_student_user(user, monthly_income, accounts)
    today = date.today()
    days_in_month = monthrange(today.year, today.month)[1]
    days_remaining = max(1, days_in_month - today.day + 1)

    allowance_ref = monthly_income or user.monthly_income_target or 1000.0
    _, _, depletion_day = build_daily_burn_forecast(transactions, allowance_ref, anchor=today)

    # Current month spend so far
    curr_month_spend = sum(
        abs(tx.amount)
        for tx in transactions
        if _is_consumption_expense(tx)
        and tx.tx_date.year == today.year
        and tx.tx_date.month == today.month
    )
    remaining_for_month = max(0.0, allowance_ref - curr_month_spend)
    daily_safe_spend = round(remaining_for_month / days_remaining, 2)

    emergency_runway = round(liquid_balance / max(monthly_expenses, 1.0), 1)
    active_rules = list(
        db.scalars(
            select(RecurringRule).where(
                RecurringRule.user_id == user.id,
                RecurringRule.status == "active",
            )
        ).all()
    )
    horizon_30d = today + timedelta(days=30)
    upcoming_bills_30d = round(
        sum(r.amount for r in active_rules if today <= r.next_due_date <= horizon_30d),
        2,
    )
    emi_monthly = sum(monthly_equivalent(r.amount, r.cadence) for r in active_rules if r.is_emi)
    housing_spend = sum(c.amount for c in category_breakdown if c.category == "Housing")
    utilities_spend = sum(c.amount for c in category_breakdown if c.category == "Utilities")
    fixed_obligations = housing_spend + (emi_monthly if emi_monthly > 0 else utilities_spend)
    foir_pct = round((fixed_obligations / max(monthly_income, 1.0)) * 100.0, 1) if monthly_income > 0 else 0.0
    monthly_sip = round(
        sum(
            abs(tx.amount)
            for tx in transactions
            if tx.tx_type == "sip_goal" and _month_key(tx.tx_date) == (target_month or _month_key(today))
        ),
        2,
    )

    kpis = DashboardKPIs(
        is_student_mode=is_student,
        net_worth=net_worth,
        available_liquid_balance=liquid_balance,
        net_worth_mom_pct=net_worth_mom_pct,
        total_assets=total_assets,
        total_liabilities=total_liabilities,
        monthly_income=monthly_income,
        monthly_expenses=monthly_expenses,
        monthly_net_cash_flow=monthly_net,
        cash_flow_mom_pct=cash_flow_mom_pct,
        savings_rate_pct=savings_rate,
        projected_90d_net_worth=projected_90d,
        daily_safe_spend=daily_safe_spend,
        days_remaining_in_month=days_remaining,
        projected_depletion_day=depletion_day,
        emergency_runway_months=emergency_runway,
        foir_pct=foir_pct,
        monthly_sip_total=monthly_sip,
        upcoming_bills_30d=upcoming_bills_30d,
    )

    return DashboardResponse(
        user=UserRead.model_validate(user),
        kpis=kpis,
        cash_flow=cash_flow,
        weekly_trend=weekly_trend,
        forecast=forecast,
        net_worth_history=nw_series,
        category_breakdown=category_breakdown,
        payment_rails=payment_rails,
        recurring_charges=recurring,
        accounts=[AccountRead.model_validate(a) for a in accounts],
    )


def build_ml_insights_data(
    db: Session,
    user: User,
    account_id: int | None = None,
) -> MLInsightsResponse:
    """Compute multi-model ML predictions, IsolationForest anomalies, KMeans personas, and budget recs."""
    accounts = list(
        db.scalars(select(Account).where(Account.user_id == user.id).order_by(Account.id)).all()
    )
    tx_stmt = select(Transaction).where(Transaction.user_id == user.id)
    if account_id is not None:
        tx_stmt = tx_stmt.where(Transaction.account_id == account_id)
    transactions = list(
        db.scalars(tx_stmt.order_by(Transaction.tx_date.desc(), Transaction.id.desc())).all()
    )
    budgets = {
        b.category: b.monthly_limit
        for b in db.scalars(select(BudgetGoal).where(BudgetGoal.user_id == user.id)).all()
    }

    net_worth = round(sum(a.balance for a in accounts), 2)
    cash_flow = compute_cash_flow_series(transactions, months=12)
    active_cf, _ = _select_active_cash_flow_month(cash_flow)
    monthly_income = active_cf.income if active_cf else user.monthly_income_target
    is_student = _is_student_user(user, monthly_income, accounts)

    forecasts, selected_model, benchmarks, pva = build_cash_flow_forecast(
        cash_flow=cash_flow,
        current_net_worth=net_worth,
        horizon_months=4,
    )
    next_month_pred = forecasts[0].projected_expenses if forecasts else 0.0
    selected_bench = next((b for b in benchmarks if b.is_selected), None)
    mae = selected_bench.mae if selected_bench else 0.0
    rmse = selected_bench.rmse if selected_bench else 0.0

    # Persist latest prediction record cleanly
    if forecasts:
        latest_f = forecasts[0]
        existing_pred = db.scalar(
            select(Prediction).where(
                Prediction.user_id == user.id,
                Prediction.forecast_month == latest_f.month,
                Prediction.model_name == selected_model,
            )
        )
        if existing_pred:
            existing_pred.predicted_amount = latest_f.projected_expenses
            existing_pred.mae = mae
            existing_pred.rmse = rmse
        else:
            db.add(
                Prediction(
                    user_id=user.id,
                    forecast_month=latest_f.month,
                    model_name=selected_model,
                    predicted_amount=latest_f.projected_expenses,
                    actual_amount=None,
                    mae=mae,
                    rmse=rmse,
                )
            )
        db.commit()

    cat_forecasts = forecast_categories(transactions)
    daily_curve, proj_end_bal, depletion_day = build_daily_burn_forecast(
        transactions=transactions,
        monthly_budget_or_allowance=monthly_income or user.monthly_income_target or 1000.0,
    )
    anomalies = sync_and_detect_anomalies(db, user, transactions)
    upi_leaks = compute_upi_micro_leaks(
        transactions=transactions,
        monthly_inflow=monthly_income or user.monthly_income_target or 1000.0,
        is_student=is_student,
        target_month=active_cf.month if active_cf else None,
    )
    behavior_clusters = cluster_monthly_behaviors(cash_flow)
    budget_recs = generate_budget_recommendations(
        transactions=transactions,
        budget_map=budgets,
        monthly_income=monthly_income or user.monthly_income_target or 1000.0,
        is_student=is_student,
    )

    return MLInsightsResponse(
        selected_model=selected_model,
        mae=mae,
        rmse=rmse,
        model_benchmarks=benchmarks,
        predicted_next_month_expense=next_month_pred,
        predicted_vs_actual=pva,
        category_forecasts=cat_forecasts,
        daily_burn_curve=daily_curve,
        projected_month_end_balance=proj_end_bal,
        projected_depletion_day=depletion_day,
        anomalies=anomalies,
        upi_micro_leaks=upi_leaks,
        behavior_clusters=behavior_clusters,
        budget_recommendations=budget_recs,
    )

from collections import defaultdict
from datetime import date
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.finance import Account, InvestmentHolding, SipPlan, Transaction, User
from app.schemas.finance import (
    AssetAllocationItem,
    InvestmentHoldingRead,
    SipPlanRead,
    WealthSummaryResponse,
)


def compute_xirr(cashflows: list[tuple[date, float]]) -> float | None:
    """Compute annualized XIRR (%) via bisection + Newton-Raphson over dated cashflows."""
    if len(cashflows) < 2:
        return None
    amounts = [amt for _, amt in cashflows]
    if not (any(a < 0 for a in amounts) and any(a > 0 for a in amounts)):
        return None

    ordered = sorted(cashflows, key=lambda c: c[0])
    d0 = ordered[0][0]
    days = [(d - d0).days / 365.0 for d, _ in ordered]
    if max(days) < (14.0 / 365.0):
        # Avoid meaningless extreme annualized rates for <2 week windows
        return None

    def npv(rate: float) -> float:
        base = 1.0 + rate
        if base <= 1e-6:
            return float("inf")
        return sum(amt / (base ** t) for (_, amt), t in zip(ordered, days))

    # Bracket root via grid search over [-0.95, 5.0]
    lo, hi = -0.95, 5.0
    f_lo, f_hi = npv(lo), npv(hi)
    if f_lo * f_hi > 0:
        return None

    for _ in range(80):
        mid = 0.5 * (lo + hi)
        f_mid = npv(mid)
        if abs(f_mid) < 1e-6:
            return round(mid * 100.0, 2)
        if f_lo * f_mid <= 0:
            hi, f_hi = mid, f_mid
        else:
            lo, f_lo = mid, f_mid

    return round(0.5 * (lo + hi) * 100.0, 2)


def to_holding_read(h: InvestmentHolding, account_name: str | None = None) -> InvestmentHoldingRead:
    gain = round(h.current_value - h.invested_amount, 2)
    gain_pct = round((gain / h.invested_amount) * 100.0, 2) if h.invested_amount > 0 else 0.0
    return InvestmentHoldingRead(
        id=h.id,
        account_id=h.account_id,
        name=h.name,
        symbol_or_scheme=h.symbol_or_scheme,
        asset_class=h.asset_class,  # type: ignore[arg-type]
        units=round(h.units, 4),
        avg_buy_price=round(h.avg_buy_price, 2),
        current_price=round(h.current_price, 2),
        invested_amount=round(h.invested_amount, 2),
        current_value=round(h.current_value, 2),
        is_80c_eligible=h.is_80c_eligible,
        account_name=account_name,
        gain_amount=gain,
        gain_pct=gain_pct,
    )


def to_sip_read(s: SipPlan, account_name: str | None = None) -> SipPlanRead:
    return SipPlanRead(
        id=s.id,
        account_id=s.account_id,
        holding_id=s.holding_id,
        fund_name=s.fund_name,
        monthly_amount=round(s.monthly_amount, 2),
        sip_day=s.sip_day,
        annual_step_up_pct=round(s.annual_step_up_pct, 1),
        is_80c_eligible=s.is_80c_eligible,
        status=s.status,  # type: ignore[arg-type]
        account_name=account_name,
    )


def build_wealth_summary(db: Session, user: User, anchor: date | None = None) -> WealthSummaryResponse:
    today = anchor or date.today()
    holding_rows = db.execute(
        select(InvestmentHolding, Account.name)
        .join(Account, InvestmentHolding.account_id == Account.id)
        .where(InvestmentHolding.user_id == user.id)
        .order_by(InvestmentHolding.current_value.desc())
    ).all()
    sip_rows = db.execute(
        select(SipPlan, Account.name)
        .join(Account, SipPlan.account_id == Account.id)
        .where(SipPlan.user_id == user.id)
        .order_by(SipPlan.monthly_amount.desc())
    ).all()

    holdings = [to_holding_read(h, acc_name) for h, acc_name in holding_rows]
    sips = [to_sip_read(s, acc_name) for s, acc_name in sip_rows]

    total_invested = round(sum(h.invested_amount for h in holdings), 2)
    total_current = round(sum(h.current_value for h in holdings), 2)
    gain = round(total_current - total_invested, 2)
    gain_pct = round((gain / total_invested) * 100.0, 2) if total_invested > 0 else 0.0
    monthly_sip = round(sum(s.monthly_amount for s in sips if s.status == "active"), 2)

    # Asset allocation
    by_class_inv: dict[str, float] = defaultdict(float)
    by_class_val: dict[str, float] = defaultdict(float)
    for h in holdings:
        by_class_inv[h.asset_class] += h.invested_amount
        by_class_val[h.asset_class] += h.current_value

    denom = total_current or 1.0
    allocation = [
        AssetAllocationItem(
            asset_class=cls,
            invested_amount=round(by_class_inv[cls], 2),
            current_value=round(val, 2),
            share_pct=round((val / denom) * 100.0, 1),
        )
        for cls, val in sorted(by_class_val.items(), key=lambda x: x[1], reverse=True)
    ]

    # XIRR from dated sip_goal transactions in holding accounts + terminal portfolio value
    holding_account_ids = {h.account_id for h in holdings}
    sip_txs = (
        list(
            db.scalars(
                select(Transaction)
                .where(
                    Transaction.user_id == user.id,
                    Transaction.tx_type == "sip_goal",
                    Transaction.account_id.in_(holding_account_ids),
                )
                .order_by(Transaction.tx_date.asc())
            ).all()
        )
        if holding_account_ids
        else []
    )
    xirr_pct: float | None = None
    tx_sum = sum(abs(tx.amount) for tx in sip_txs)
    if sip_txs and total_current > 0 and tx_sum <= total_invested * 1.15:
        cashflows = [(tx.tx_date, -abs(tx.amount)) for tx in sip_txs]
        # If holdings include prior principal beyond the tracked SIP window, anchor prior corpus at first tx date
        prior_principal = max(0.0, total_invested - tx_sum)
        if prior_principal > 0:
            cashflows.insert(0, (sip_txs[0].tx_date, -prior_principal))
        cashflows.append((today, total_current))
        xirr_pct = compute_xirr(cashflows)
    elif total_invested > 0 and total_current > 0:
        xirr_pct = gain_pct

    return WealthSummaryResponse(
        total_invested=total_invested,
        total_current_value=total_current,
        unrealized_gain=gain,
        unrealized_gain_pct=gain_pct,
        portfolio_xirr_pct=xirr_pct,
        monthly_sip_commitment=monthly_sip,
        holdings=holdings,
        sips=sips,
        asset_allocation=allocation,
    )

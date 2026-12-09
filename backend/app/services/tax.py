from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.finance import InvestmentHolding, SipPlan, TaxProfile, Transaction, User
from app.schemas.finance import TaxProfileUpdate, TaxRegimeBreakdown, TaxSummaryResponse

MAX_80C_LIMIT = 150000.0
MAX_80CCD1B_LIMIT = 50000.0
MAX_80D_LIMIT = 75000.0
MAX_24B_LIMIT = 200000.0


def _calc_slab_tax(taxable: float, slabs: list[tuple[float, float]]) -> float:
    tax = 0.0
    prev_cap = 0.0
    for cap, rate in slabs:
        if taxable <= prev_cap:
            break
        band = min(taxable, cap) - prev_cap
        tax += max(0.0, band) * rate
        prev_cap = cap
    return round(tax, 2)


def compute_new_regime(gross_income: float) -> TaxRegimeBreakdown:
    """FY 2026-27 Indian New Tax Regime (default)."""
    std_ded = min(75000.0, gross_income) if gross_income > 0 else 0.0
    taxable = max(0.0, gross_income - std_ded)
    slabs: list[tuple[float, float]] = [
        (400000.0, 0.00),
        (800000.0, 0.05),
        (1200000.0, 0.10),
        (1600000.0, 0.15),
        (2000000.0, 0.20),
        (2400000.0, 0.25),
        (float("inf"), 0.30),
    ]
    base_tax = _calc_slab_tax(taxable, slabs)
    rebate = 0.0
    if taxable <= 1200000.0:
        rebate = base_tax
    else:
        # Marginal relief: tax cannot exceed income above 12L
        excess = taxable - 1200000.0
        if base_tax > excess:
            rebate = round(base_tax - excess, 2)

    tax_after_rebate = max(0.0, base_tax - rebate)
    cess = round(tax_after_rebate * 0.04, 2)
    total = round(tax_after_rebate + cess, 2)
    eff = round((total / gross_income) * 100.0, 2) if gross_income > 0 else 0.0
    return TaxRegimeBreakdown(
        regime="new",
        gross_income=round(gross_income, 2),
        standard_deduction=round(std_ded, 2),
        total_deductions=round(std_ded, 2),
        taxable_income=round(taxable, 2),
        base_tax=round(base_tax, 2),
        rebate_87a=round(rebate, 2),
        cess_4pct=cess,
        total_tax=total,
        effective_rate_pct=eff,
    )


def compute_old_regime(
    gross_income: float,
    total_80c: float,
    nps_80ccd1b: float,
    health_80d: float,
    hra_exemption: float,
    home_loan_24b: float,
) -> TaxRegimeBreakdown:
    """FY 2026-27 Indian Old Tax Regime with Chapter VI-A & HRA deductions."""
    std_ded = min(50000.0, gross_income) if gross_income > 0 else 0.0
    deductions = (
        std_ded
        + min(MAX_80C_LIMIT, max(0.0, total_80c))
        + min(MAX_80CCD1B_LIMIT, max(0.0, nps_80ccd1b))
        + min(MAX_80D_LIMIT, max(0.0, health_80d))
        + max(0.0, hra_exemption)
        + min(MAX_24B_LIMIT, max(0.0, home_loan_24b))
    )
    taxable = max(0.0, gross_income - deductions)
    slabs: list[tuple[float, float]] = [
        (250000.0, 0.00),
        (500000.0, 0.05),
        (1000000.0, 0.20),
        (float("inf"), 0.30),
    ]
    base_tax = _calc_slab_tax(taxable, slabs)
    rebate = min(12500.0, base_tax) if taxable <= 500000.0 else 0.0
    tax_after_rebate = max(0.0, base_tax - rebate)
    cess = round(tax_after_rebate * 0.04, 2)
    total = round(tax_after_rebate + cess, 2)
    eff = round((total / gross_income) * 100.0, 2) if gross_income > 0 else 0.0
    return TaxRegimeBreakdown(
        regime="old",
        gross_income=round(gross_income, 2),
        standard_deduction=round(std_ded, 2),
        total_deductions=round(deductions, 2),
        taxable_income=round(taxable, 2),
        base_tax=round(base_tax, 2),
        rebate_87a=round(rebate, 2),
        cess_4pct=cess,
        total_tax=total,
        effective_rate_pct=eff,
    )


def _auto_80c_from_portfolio(db: Session, user: User) -> float:
    sips_80c = list(
        db.scalars(
            select(SipPlan).where(
                SipPlan.user_id == user.id,
                SipPlan.is_80c_eligible.is_(True),
                SipPlan.status == "active",
            )
        ).all()
    )
    if sips_80c:
        annual_sip_80c = sum(s.monthly_amount * 12.0 for s in sips_80c)
    else:
        holdings_80c = list(
            db.scalars(
                select(InvestmentHolding).where(
                    InvestmentHolding.user_id == user.id,
                    InvestmentHolding.is_80c_eligible.is_(True),
                )
            ).all()
        )
        annual_sip_80c = sum(h.invested_amount for h in holdings_80c)
    return round(min(MAX_80C_LIMIT, annual_sip_80c), 2)


def get_or_create_tax_profile(db: Session, user: User, fy: str = "2026-27") -> TaxProfile:
    profile = db.scalar(
        select(TaxProfile).where(TaxProfile.user_id == user.id, TaxProfile.financial_year == fy)
    )
    if profile:
        return profile

    incomes = list(
        db.scalars(
            select(Transaction).where(Transaction.user_id == user.id, Transaction.amount > 0)
        ).all()
    )
    annual_est = round(user.monthly_income_target * 12.0, 2)
    if incomes:
        total_in = sum(tx.amount for tx in incomes)
        if total_in > annual_est * 0.5:
            annual_est = round(max(annual_est, total_in), 2)

    profile = TaxProfile(
        user_id=user.id,
        financial_year=fy,
        annual_gross_income=annual_est,
        regime_preference="auto",
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


def upsert_tax_profile(db: Session, user: User, payload: TaxProfileUpdate) -> TaxSummaryResponse:
    profile = get_or_create_tax_profile(db, user, fy=payload.financial_year)
    profile.annual_gross_income = payload.annual_gross_income
    profile.regime_preference = payload.regime_preference
    profile.hra_exemption = payload.hra_exemption
    profile.section_80c_manual = payload.section_80c_manual
    profile.section_80ccd1b_nps = payload.section_80ccd1b_nps
    profile.section_80d_health = payload.section_80d_health
    profile.home_loan_interest_24b = payload.home_loan_interest_24b
    profile.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(profile)
    return build_tax_summary(db, user, fy=payload.financial_year)


def build_tax_summary(db: Session, user: User, fy: str = "2026-27") -> TaxSummaryResponse:
    profile = get_or_create_tax_profile(db, user, fy=fy)
    auto_80c = _auto_80c_from_portfolio(db, user)
    total_80c = round(min(MAX_80C_LIMIT, auto_80c + profile.section_80c_manual), 2)
    headroom_80c = round(max(0.0, MAX_80C_LIMIT - total_80c), 2)

    new_res = compute_new_regime(profile.annual_gross_income)
    old_res = compute_old_regime(
        gross_income=profile.annual_gross_income,
        total_80c=total_80c,
        nps_80ccd1b=profile.section_80ccd1b_nps,
        health_80d=profile.section_80d_health,
        hra_exemption=profile.hra_exemption,
        home_loan_24b=profile.home_loan_interest_24b,
    )

    recommended = "new" if new_res.total_tax <= old_res.total_tax else "old"
    savings = round(abs(new_res.total_tax - old_res.total_tax), 2)

    recs: list[str] = []
    if profile.annual_gross_income <= 1275000.0:
        recs.append("Under New Regime (FY 2026-27), Section 87A rebate + ₹75k standard deduction reduces tax to ₹0 up to ₹12.75L gross income.")
    else:
        recs.append(
            f"{'New' if recommended == 'new' else 'Old'} Regime saves ₹{savings:,.0f}/yr at your current deduction profile."
        )
    if headroom_80c > 0 and profile.annual_gross_income > 500000.0:
        recs.append(
            f"Section 80C headroom remaining: ₹{headroom_80c:,.0f} (ELSS/PPF). Useful if opting for Old Regime."
        )
    if profile.section_80ccd1b_nps < MAX_80CCD1B_LIMIT and recommended == "old":
        recs.append(
            f"Adding up to ₹{MAX_80CCD1B_LIMIT - profile.section_80ccd1b_nps:,.0f} in NPS Tier-I (80CCD(1B)) further lowers Old Regime tax."
        )

    return TaxSummaryResponse(
        financial_year=profile.financial_year,
        annual_gross_income=round(profile.annual_gross_income, 2),
        regime_preference=profile.regime_preference,  # type: ignore[arg-type]
        auto_80c_elss_ppf=auto_80c,
        manual_80c=round(profile.section_80c_manual, 2),
        total_80c_claimed=total_80c,
        remaining_80c_headroom=headroom_80c,
        section_80ccd1b_nps=round(profile.section_80ccd1b_nps, 2),
        section_80d_health=round(profile.section_80d_health, 2),
        hra_exemption=round(profile.hra_exemption, 2),
        home_loan_interest_24b=round(profile.home_loan_interest_24b, 2),
        new_regime=new_res,
        old_regime=old_res,
        recommended_regime=recommended,  # type: ignore[arg-type]
        estimated_tax_savings=savings,
        recommendations=recs,
    )

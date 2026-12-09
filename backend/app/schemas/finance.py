from datetime import date, datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, EmailStr, Field


# --- Auth & User Profile (Module 1) ---

PersonaType = Literal["student_500", "student_1000", "salaried", "custom"]


class UserRegister(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=4, max_length=128)
    persona_type: PersonaType = "student_1000"
    monthly_income_target: float = Field(default=1000.0, ge=0)


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1)


class DemoLoginRequest(BaseModel):
    profile: Literal["student_500", "student_1000", "salaried"] = "student_1000"


class UserRead(BaseModel):
    id: int
    name: str
    email: str
    persona_type: str
    monthly_income_target: float
    model_config = ConfigDict(from_attributes=True)


class UserProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    persona_type: PersonaType | None = None
    monthly_income_target: float | None = Field(default=None, ge=0)


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserRead


# --- Accounts & Transactions (Module 2) ---


class AccountBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    account_type: Literal["checking", "savings", "investment", "credit_card", "tax_vault"]
    institution: str = Field(..., min_length=1, max_length=120)
    currency: str = Field(default="INR", min_length=3, max_length=8)
    balance: float


class AccountCreate(AccountBase):
    pass


class AccountUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    account_type: Literal["checking", "savings", "investment", "credit_card", "tax_vault"] | None = None
    institution: str | None = Field(default=None, min_length=1, max_length=120)
    currency: str | None = Field(default=None, min_length=3, max_length=8)
    balance: float | None = None


class AccountRead(AccountBase):
    id: int
    model_config = ConfigDict(from_attributes=True)


class TransactionBase(BaseModel):
    account_id: int
    tx_date: date
    merchant: str = Field(..., min_length=1, max_length=140)
    description: str = Field(default="", max_length=255)
    amount: float
    category: str = Field(..., min_length=1, max_length=64)
    tx_type: Literal["income", "expense", "sip_goal", "transfer"] = "expense"
    payment_method: str = Field(default="UPI", max_length=32)
    is_recurring: bool = False
    split_status: Literal["owed_to_me", "i_owe", "settled"] | None = None
    split_counterparty: str | None = Field(default=None, max_length=80)
    transfer_group_id: str | None = Field(default=None, max_length=64)


class TransactionCreate(TransactionBase):
    pass


class TransactionUpdate(BaseModel):
    account_id: int | None = None
    tx_date: date | None = None
    merchant: str | None = Field(default=None, min_length=1, max_length=140)
    description: str | None = Field(default=None, max_length=255)
    amount: float | None = None
    category: str | None = Field(default=None, min_length=1, max_length=64)
    tx_type: Literal["income", "expense", "sip_goal", "transfer"] | None = None
    payment_method: str | None = Field(default=None, max_length=32)
    is_recurring: bool | None = None
    split_status: Literal["owed_to_me", "i_owe", "settled"] | None = None
    split_counterparty: str | None = Field(default=None, max_length=80)
    transfer_group_id: str | None = Field(default=None, max_length=64)


class TransactionRead(TransactionBase):
    id: int
    reference_id: str | None = None
    source: str
    account_name: str | None = None
    model_config = ConfigDict(from_attributes=True)


class TransferCreate(BaseModel):
    from_account_id: int
    to_account_id: int
    amount: float = Field(..., gt=0)
    tx_date: date
    description: str = Field(default="Account transfer", max_length=255)
    payment_method: str = Field(default="NEFT/IMPS", max_length=32)


class TransferResponse(BaseModel):
    transfer_group_id: str
    outflow_transaction: TransactionRead
    inflow_transaction: TransactionRead


class TransactionPage(BaseModel):
    items: list[TransactionRead]
    total: int
    limit: int
    offset: int


# --- CSV Preview & Import (Module 2) ---


class CategoryPredictRequest(BaseModel):
    merchant: str = Field(..., min_length=1, max_length=140)
    description: str = Field(default="", max_length=255)
    amount: float = -100.0
    payment_method: str = "UPI"


class CategoryPredictResponse(BaseModel):
    category: str
    confidence: float
    method: Literal["ml_tfidf_logreg", "rule_fallback"]
    top_signals: list[str]


class CSVPreviewRow(BaseModel):
    tx_date: date
    merchant: str
    description: str
    amount: float
    payment_method: str
    predicted_category: str
    confidence: float
    prediction_method: str


class CSVPreviewResponse(BaseModel):
    rows: list[CSVPreviewRow]
    skipped_count: int


class CSVImportResponse(BaseModel):
    imported_count: int
    skipped_count: int
    duplicate_count: int = 0
    categories_assigned: dict[str, int]
    sample_transactions: list[TransactionRead]


class StatementPreviewRow(BaseModel):
    tx_date: date
    merchant: str
    description: str
    amount: float
    tx_type: Literal["income", "expense", "sip_goal", "transfer"]
    payment_method: str
    predicted_category: str
    confidence: float
    prediction_method: str
    reference_id: str | None = None
    dedup_hash: str
    is_duplicate: bool = False


class StatementPreviewResponse(BaseModel):
    detected_format: str
    rows: list[StatementPreviewRow]
    skipped_count: int
    duplicate_count: int


class StatementConfirmRow(BaseModel):
    tx_date: date
    merchant: str = Field(..., min_length=1, max_length=140)
    description: str = Field(default="", max_length=255)
    amount: float
    category: str = Field(..., min_length=1, max_length=64)
    tx_type: Literal["income", "expense", "sip_goal", "transfer"] = "expense"
    payment_method: str = Field(default="UPI", max_length=32)
    reference_id: str | None = Field(default=None, max_length=80)
    dedup_hash: str | None = Field(default=None, max_length=64)
    is_recurring: bool = False


class StatementConfirmRequest(BaseModel):
    account_id: int
    skip_duplicates: bool = True
    rows: list[StatementConfirmRow]


# --- Budgets & Savings Goals (Module 6) ---


class BudgetGoalRead(BaseModel):
    id: int
    category: str
    monthly_limit: float
    spent_current_month: float = 0.0
    utilization_pct: float = 0.0
    model_config = ConfigDict(from_attributes=True)


class BudgetGoalUpdate(BaseModel):
    category: str = Field(..., min_length=1, max_length=64)
    monthly_limit: float = Field(..., gt=0)


class BudgetRecommendationItem(BaseModel):
    category: str
    current_limit: float | None
    avg_monthly_spend: float
    recommended_limit: float
    potential_savings: float
    rationale: str


class SavingsGoalBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    target_amount: float = Field(..., gt=0)
    current_amount: float = Field(default=0.0, ge=0)
    monthly_contribution: float = Field(default=0.0, ge=0)
    target_date: date | None = None


class SavingsGoalCreate(SavingsGoalBase):
    pass


class SavingsGoalUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    target_amount: float | None = Field(default=None, gt=0)
    current_amount: float | None = Field(default=None, ge=0)
    monthly_contribution: float | None = Field(default=None, ge=0)
    target_date: date | None = None


class SavingsGoalRead(SavingsGoalBase):
    id: int
    progress_pct: float = 0.0
    months_to_goal: float | None = None
    model_config = ConfigDict(from_attributes=True)


# --- Dashboard Analytics (Module 3) ---


class CashFlowPoint(BaseModel):
    month: str
    label: str
    income: float
    expenses: float
    net_cash_flow: float
    savings_rate: float


class WeeklyTrendPoint(BaseModel):
    week_label: str
    expenses: float
    income: float


class PaymentRailBreakdown(BaseModel):
    payment_method: str
    tx_count: int
    total_spend: float
    share_pct: float


class ForecastPoint(BaseModel):
    month: str
    label: str
    projected_income: float
    projected_expenses: float
    base_net_flow: float
    optimistic_net_flow: float
    conservative_net_flow: float
    projected_net_worth: float
    is_forecast: bool = True


class NetWorthPoint(BaseModel):
    month: str
    label: str
    total_assets: float
    total_liabilities: float
    net_worth: float


class CategorySpend(BaseModel):
    category: str
    amount: float
    share_pct: float
    budget_limit: float | None = None
    mom_change_pct: float | None = None


class RecurringCharge(BaseModel):
    merchant: str
    category: str
    monthly_amount: float
    occurrences: int


class DashboardKPIs(BaseModel):
    is_student_mode: bool
    net_worth: float
    available_liquid_balance: float
    net_worth_mom_pct: float
    total_assets: float
    total_liabilities: float
    monthly_income: float
    monthly_expenses: float
    monthly_net_cash_flow: float
    cash_flow_mom_pct: float
    savings_rate_pct: float
    projected_90d_net_worth: float
    # India & Student-specific telemetry
    daily_safe_spend: float
    days_remaining_in_month: int
    projected_depletion_day: int | None
    emergency_runway_months: float
    foir_pct: float
    monthly_sip_total: float
    upcoming_bills_30d: float = 0.0


class DashboardResponse(BaseModel):
    user: UserRead
    kpis: DashboardKPIs
    cash_flow: list[CashFlowPoint]
    weekly_trend: list[WeeklyTrendPoint]
    forecast: list[ForecastPoint]
    net_worth_history: list[NetWorthPoint]
    category_breakdown: list[CategorySpend]
    payment_rails: list[PaymentRailBreakdown]
    recurring_charges: list[RecurringCharge]
    accounts: list[AccountRead]


# --- ML Prediction Engine, Anomalies & Simulator (Modules 4, 5, 6) ---


class MLModelBenchmark(BaseModel):
    model_name: str
    mae: float
    rmse: float
    r2_score: float
    is_selected: bool
    status: Literal["benchmarked", "insufficient_history"] = "benchmarked"


class CategoryForecastItem(BaseModel):
    category: str
    last_month_actual: float
    predicted_next_month: float
    trend_direction: Literal["rising", "stable", "falling"]


class PredictedVsActualPoint(BaseModel):
    month: str
    label: str
    actual_expense: float | None
    predicted_expense: float


class DailyBurnPoint(BaseModel):
    day: int
    cumulative_spend: float | None
    safe_budget_line: float
    projected_burn: float


class AlertRead(BaseModel):
    id: int
    transaction_id: int | None
    alert_type: str
    severity_score: float
    reason: str
    status: str
    merchant: str | None = None
    amount: float | None = None
    category: str | None = None
    tx_date: date | None = None
    payment_method: str | None = None
    created_at: datetime


class AlertStatusUpdate(BaseModel):
    status: Literal["open", "legitimate", "dismissed"]


class UPIMicroLeakSummary(BaseModel):
    tx_count: int
    total_amount: float
    pct_of_monthly_inflow: float
    top_merchants: list[dict[str, float | int | str]]


class BehaviorClusterSummary(BaseModel):
    current_persona_cluster: str
    cluster_description: str
    clusters: list[dict[str, str | int | float]]


class MLInsightsResponse(BaseModel):
    selected_model: str
    mae: float
    rmse: float
    model_benchmarks: list[MLModelBenchmark]
    predicted_next_month_expense: float
    predicted_vs_actual: list[PredictedVsActualPoint]
    category_forecasts: list[CategoryForecastItem]
    daily_burn_curve: list[DailyBurnPoint]
    projected_month_end_balance: float
    projected_depletion_day: int | None
    anomalies: list[AlertRead]
    upi_micro_leaks: UPIMicroLeakSummary
    behavior_clusters: BehaviorClusterSummary
    budget_recommendations: list[BudgetRecommendationItem]


class SipSimulateRequest(BaseModel):
    initial_corpus: float = Field(default=0.0, ge=0)
    monthly_contribution: float = Field(default=500.0, ge=50)
    annual_step_up_pct: float = Field(default=10.0, ge=0, le=50)
    years: int = Field(default=3, ge=1, le=35)
    expected_cagr_pct: float = Field(default=12.0, ge=1, le=30)


class SipYearPoint(BaseModel):
    year: int
    total_invested: float
    p10_corpus: float
    p50_corpus: float
    p90_corpus: float


class SipSimulateResponse(BaseModel):
    final_invested: float
    final_p10: float
    final_p50: float
    final_p90: float
    series: list[SipYearPoint]


# --- AI Financial Assistant (Module 7) ---


class AIInsightItem(BaseModel):
    id: str
    severity: Literal["info", "positive", "warning"]
    title: str
    detail: str
    metric: str | None = None


class AIInsightsResponse(BaseModel):
    provider_mode: Literal["demo", "gemini", "openai"]
    summary: str
    insights: list[AIInsightItem]


class AIChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class AIChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=1000)
    history: list[AIChatMessage] = Field(default_factory=list)


class AIChatResponse(BaseModel):
    provider_mode: Literal["demo", "gemini", "openai"]
    answer: str
    suggested_questions: list[str]
    grounded_metrics: dict[str, str | float | int]


# --- Recurring Bills, EMIs & Subscriptions (Phase 2) ---


RecurringCadence = Literal["weekly", "monthly", "quarterly", "yearly"]
RecurringStatus = Literal["active", "paused", "cancelled"]


class RecurringRuleBase(BaseModel):
    account_id: int
    merchant: str = Field(..., min_length=1, max_length=140)
    category: str = Field(..., min_length=1, max_length=64)
    amount: float = Field(..., gt=0)
    cadence: RecurringCadence = "monthly"
    next_due_date: date
    autopay_rail: str = Field(default="Auto-Debit", max_length=32)
    is_emi: bool = False
    status: RecurringStatus = "active"


class RecurringRuleCreate(RecurringRuleBase):
    pass


class RecurringRuleUpdate(BaseModel):
    account_id: int | None = None
    merchant: str | None = Field(default=None, min_length=1, max_length=140)
    category: str | None = Field(default=None, min_length=1, max_length=64)
    amount: float | None = Field(default=None, gt=0)
    cadence: RecurringCadence | None = None
    next_due_date: date | None = None
    autopay_rail: str | None = Field(default=None, max_length=32)
    is_emi: bool | None = None
    status: RecurringStatus | None = None


class RecurringRuleRead(RecurringRuleBase):
    id: int
    account_name: str | None = None
    days_until_due: int = 0
    monthly_equivalent: float = 0.0
    last_matched_tx_id: int | None = None
    model_config = ConfigDict(from_attributes=True)


class RecurringSummaryResponse(BaseModel):
    rules: list[RecurringRuleRead]
    upcoming_30d_total: float
    monthly_committed_total: float
    emi_monthly_total: float
    subscription_monthly_total: float


# --- Wealth, SIP Holdings & Indian Tax Planner (Phase 3) ---


AssetClass = Literal["equity_mf", "elss", "direct_equity", "ppf", "fd", "gold", "other"]


class InvestmentHoldingBase(BaseModel):
    account_id: int
    name: str = Field(..., min_length=1, max_length=140)
    symbol_or_scheme: str = Field(default="", max_length=64)
    asset_class: AssetClass = "equity_mf"
    units: float = Field(default=0.0, ge=0)
    avg_buy_price: float = Field(default=0.0, ge=0)
    current_price: float = Field(default=0.0, ge=0)
    invested_amount: float = Field(..., ge=0)
    current_value: float = Field(..., ge=0)
    is_80c_eligible: bool = False


class InvestmentHoldingCreate(InvestmentHoldingBase):
    pass


class InvestmentHoldingUpdate(BaseModel):
    account_id: int | None = None
    name: str | None = Field(default=None, min_length=1, max_length=140)
    symbol_or_scheme: str | None = Field(default=None, max_length=64)
    asset_class: AssetClass | None = None
    units: float | None = Field(default=None, ge=0)
    avg_buy_price: float | None = Field(default=None, ge=0)
    current_price: float | None = Field(default=None, ge=0)
    invested_amount: float | None = Field(default=None, ge=0)
    current_value: float | None = Field(default=None, ge=0)
    is_80c_eligible: bool | None = None


class InvestmentHoldingRead(InvestmentHoldingBase):
    id: int
    account_name: str | None = None
    gain_amount: float = 0.0
    gain_pct: float = 0.0
    model_config = ConfigDict(from_attributes=True)


class SipPlanBase(BaseModel):
    account_id: int
    holding_id: int | None = None
    fund_name: str = Field(..., min_length=1, max_length=140)
    monthly_amount: float = Field(..., gt=0)
    sip_day: int = Field(default=5, ge=1, le=28)
    annual_step_up_pct: float = Field(default=10.0, ge=0, le=50)
    is_80c_eligible: bool = False
    status: Literal["active", "paused"] = "active"


class SipPlanCreate(SipPlanBase):
    pass


class SipPlanUpdate(BaseModel):
    account_id: int | None = None
    holding_id: int | None = None
    fund_name: str | None = Field(default=None, min_length=1, max_length=140)
    monthly_amount: float | None = Field(default=None, gt=0)
    sip_day: int | None = Field(default=None, ge=1, le=28)
    annual_step_up_pct: float | None = Field(default=None, ge=0, le=50)
    is_80c_eligible: bool | None = None
    status: Literal["active", "paused"] | None = None


class SipPlanRead(SipPlanBase):
    id: int
    account_name: str | None = None
    model_config = ConfigDict(from_attributes=True)


class AssetAllocationItem(BaseModel):
    asset_class: str
    invested_amount: float
    current_value: float
    share_pct: float


class WealthSummaryResponse(BaseModel):
    total_invested: float
    total_current_value: float
    unrealized_gain: float
    unrealized_gain_pct: float
    portfolio_xirr_pct: float | None = None
    monthly_sip_commitment: float
    holdings: list[InvestmentHoldingRead]
    sips: list[SipPlanRead]
    asset_allocation: list[AssetAllocationItem]


class TaxProfileUpdate(BaseModel):
    financial_year: str = Field(default="2026-27", max_length=16)
    annual_gross_income: float = Field(..., ge=0)
    regime_preference: Literal["auto", "new", "old"] = "auto"
    hra_exemption: float = Field(default=0.0, ge=0)
    section_80c_manual: float = Field(default=0.0, ge=0)
    section_80ccd1b_nps: float = Field(default=0.0, ge=0)
    section_80d_health: float = Field(default=0.0, ge=0)
    home_loan_interest_24b: float = Field(default=0.0, ge=0)


class TaxRegimeBreakdown(BaseModel):
    regime: Literal["new", "old"]
    gross_income: float
    standard_deduction: float
    total_deductions: float
    taxable_income: float
    base_tax: float
    rebate_87a: float
    cess_4pct: float
    total_tax: float
    effective_rate_pct: float


class TaxSummaryResponse(BaseModel):
    financial_year: str
    annual_gross_income: float
    regime_preference: Literal["auto", "new", "old"]
    auto_80c_elss_ppf: float
    manual_80c: float
    total_80c_claimed: float
    remaining_80c_headroom: float
    section_80ccd1b_nps: float
    section_80d_health: float
    hra_exemption: float
    home_loan_interest_24b: float
    new_regime: TaxRegimeBreakdown
    old_regime: TaxRegimeBreakdown
    recommended_regime: Literal["new", "old"]
    estimated_tax_savings: float
    recommendations: list[str]

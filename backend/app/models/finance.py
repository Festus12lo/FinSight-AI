from datetime import date, datetime, timezone
from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class User(Base):
    """Registered user with personal financial profile and isolated data."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(180), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    persona_type: Mapped[str] = mapped_column(
        String(32), default="student_1000", nullable=False
    )  # student_500 | student_1000 | salaried | custom
    monthly_income_target: Mapped[float] = mapped_column(Float, default=1000.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    accounts: Mapped[list["Account"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    transactions: Mapped[list["Transaction"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class Category(Base):
    """Master category taxonomy (expense, income, savings)."""

    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    category_type: Mapped[str] = mapped_column(String(24), default="expense", nullable=False)


class Account(Base):
    """User-owned financial account (savings, UPI wallet, brokerage, credit card, tax vault)."""

    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    account_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    institution: Mapped[str] = mapped_column(String(120), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="INR", nullable=False)
    balance: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    user: Mapped[User] = relationship(back_populates="accounts")
    transactions: Mapped[list["Transaction"]] = relationship(
        back_populates="account", cascade="all, delete-orphan"
    )


class Transaction(Base):
    """Individual user financial transaction (+inflow, -expense)."""

    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tx_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    merchant: Mapped[str] = mapped_column(String(140), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    tx_type: Mapped[str] = mapped_column(
        String(24), default="expense", nullable=False
    )  # income | expense | sip_goal | transfer
    payment_method: Mapped[str] = mapped_column(
        String(32), default="UPI", nullable=False
    )  # UPI | UPI Lite | Cash | Credit Card | Debit Card | NEFT/IMPS | Auto-Debit
    is_recurring: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    split_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    split_counterparty: Mapped[str | None] = mapped_column(String(80), nullable=True)
    transfer_group_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    reference_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    dedup_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    source: Mapped[str] = mapped_column(String(32), default="manual", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    user: Mapped[User] = relationship(back_populates="transactions")
    account: Mapped[Account] = relationship(back_populates="transactions")


class NetWorthSnapshot(Base):
    """Monthly net-worth snapshot isolated per user."""

    __tablename__ = "net_worth_snapshots"
    __table_args__ = (UniqueConstraint("user_id", "snapshot_date", name="uq_user_snapshot_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    snapshot_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    total_assets: Mapped[float] = mapped_column(Float, nullable=False)
    total_liabilities: Mapped[float] = mapped_column(Float, nullable=False)
    net_worth: Mapped[float] = mapped_column(Float, nullable=False)


class BudgetGoal(Base):
    """Monthly spending target per category isolated per user."""

    __tablename__ = "budget_goals"
    __table_args__ = (UniqueConstraint("user_id", "category", name="uq_user_budget_category"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    monthly_limit: Mapped[float] = mapped_column(Float, nullable=False)
    month: Mapped[str] = mapped_column(String(16), default="default", nullable=False)


class SavingsGoal(Base):
    """Personal savings / micro-goal jar or wealth target isolated per user."""

    __tablename__ = "savings_goals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    target_amount: Mapped[float] = mapped_column(Float, nullable=False)
    current_amount: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    monthly_contribution: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    target_date: Mapped[date | None] = mapped_column(Date, nullable=True)


class Prediction(Base):
    """Persisted ML expense forecast records and backtest accuracy metrics."""

    __tablename__ = "predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    forecast_month: Mapped[str] = mapped_column(String(16), nullable=False)
    model_name: Mapped[str] = mapped_column(String(64), nullable=False)
    predicted_amount: Mapped[float] = mapped_column(Float, nullable=False)
    actual_amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    mae: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    rmse: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class Alert(Base):
    """Persisted unusual spending & anomaly alerts generated by IsolationForest."""

    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    transaction_id: Mapped[int | None] = mapped_column(
        ForeignKey("transactions.id", ondelete="CASCADE"), nullable=True, index=True
    )
    alert_type: Mapped[str] = mapped_column(String(32), default="anomaly", nullable=False)
    severity_score: Mapped[float] = mapped_column(Float, default=50.0, nullable=False)
    reason: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), default="open", nullable=False
    )  # open | legitimate | dismissed
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class RecurringRule(Base):
    """Tracked recurring bill, EMI, SIP, or subscription with cadence and next due date."""

    __tablename__ = "recurring_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    merchant: Mapped[str] = mapped_column(String(140), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    cadence: Mapped[str] = mapped_column(
        String(24), default="monthly", nullable=False
    )  # weekly | monthly | quarterly | yearly
    next_due_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    autopay_rail: Mapped[str] = mapped_column(String(32), default="Auto-Debit", nullable=False)
    is_emi: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), default="active", nullable=False
    )  # active | paused | cancelled
    last_matched_tx_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class InvestmentHolding(Base):
    """Investment holding (Mutual Fund, ELSS, Equity, PPF, FD, Gold) isolated per user."""

    __tablename__ = "investment_holdings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    symbol_or_scheme: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    asset_class: Mapped[str] = mapped_column(
        String(32), default="equity_mf", nullable=False
    )  # equity_mf | elss | direct_equity | ppf | fd | gold | other
    units: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    avg_buy_price: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    current_price: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    invested_amount: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    current_value: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    is_80c_eligible: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class SipPlan(Base):
    """Recurring Systematic Investment Plan (SIP) schedule."""

    __tablename__ = "sip_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    holding_id: Mapped[int | None] = mapped_column(
        ForeignKey("investment_holdings.id", ondelete="SET NULL"), nullable=True
    )
    fund_name: Mapped[str] = mapped_column(String(140), nullable=False)
    monthly_amount: Mapped[float] = mapped_column(Float, nullable=False)
    sip_day: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    annual_step_up_pct: Mapped[float] = mapped_column(Float, default=10.0, nullable=False)
    is_80c_eligible: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)  # active | paused


class TaxProfile(Base):
    """Indian Financial Year tax planning profile isolated per user."""

    __tablename__ = "tax_profiles"
    __table_args__ = (UniqueConstraint("user_id", "financial_year", name="uq_user_tax_fy"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    financial_year: Mapped[str] = mapped_column(String(16), default="2026-27", nullable=False)
    annual_gross_income: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    regime_preference: Mapped[str] = mapped_column(String(16), default="auto", nullable=False)
    hra_exemption: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    section_80c_manual: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    section_80ccd1b_nps: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    section_80d_health: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    home_loan_interest_24b: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

from datetime import datetime, timezone
from uuid import uuid4
from typing import Literal
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.finance import (
    Account,
    Alert,
    BudgetGoal,
    InvestmentHolding,
    RecurringRule,
    SavingsGoal,
    SipPlan,
    Transaction,
    User,
)
from app.schemas.finance import (
    AccountCreate,
    AccountRead,
    AccountUpdate,
    AIChatRequest,
    AIChatResponse,
    AIInsightsResponse,
    AlertRead,
    AlertStatusUpdate,
    BudgetGoalRead,
    BudgetGoalUpdate,
    CategoryPredictRequest,
    CategoryPredictResponse,
    CSVImportResponse,
    CSVPreviewResponse,
    DashboardResponse,
    InvestmentHoldingCreate,
    InvestmentHoldingRead,
    InvestmentHoldingUpdate,
    MLInsightsResponse,
    RecurringRuleCreate,
    RecurringRuleRead,
    RecurringRuleUpdate,
    RecurringSummaryResponse,
    SavingsGoalCreate,
    SavingsGoalRead,
    SavingsGoalUpdate,
    SipPlanCreate,
    SipPlanRead,
    SipPlanUpdate,
    SipSimulateRequest,
    SipSimulateResponse,
    StatementConfirmRequest,
    StatementPreviewResponse,
    TaxProfileUpdate,
    TaxSummaryResponse,
    TransactionCreate,
    TransactionPage,
    TransactionRead,
    TransactionUpdate,
    TransferCreate,
    TransferResponse,
    WealthSummaryResponse,
)
from app.services.ai import resolve_ai_provider
from app.services.analytics import (
    build_dashboard_data,
    build_ml_insights_data,
    compute_category_breakdown,
)
from app.services.importer import (
    StatementParseError,
    confirm_statement_import,
    import_csv_transactions,
    preview_csv_transactions,
    preview_statement_transactions,
)
from app.services.statement_parser import MAX_UPLOAD_BYTES
from app.services.ml.categorizer import predict_category
from app.services.ml.recommender import generate_budget_recommendations, simulate_sip_monte_carlo
from app.services.recurring import (
    build_recurring_summary,
    detect_and_sync_recurring_rules,
    mark_recurring_paid,
    to_recurring_read,
)
from app.services.reports import generate_csv_report, generate_pdf_report
from app.services.seeder import DEMO_USERS, seed_user_portfolio
from app.services.tax import build_tax_summary, upsert_tax_profile
from app.services.wealth import build_wealth_summary, to_holding_read, to_sip_read

router = APIRouter()


def _to_tx_read(tx: Transaction, account_name: str | None = None) -> TransactionRead:
    return TransactionRead(
        id=tx.id,
        account_id=tx.account_id,
        tx_date=tx.tx_date,
        merchant=tx.merchant,
        description=tx.description,
        amount=tx.amount,
        category=tx.category,
        tx_type=tx.tx_type,  # type: ignore[arg-type]
        payment_method=tx.payment_method,
        is_recurring=tx.is_recurring,
        split_status=tx.split_status,  # type: ignore[arg-type]
        split_counterparty=tx.split_counterparty,
        transfer_group_id=tx.transfer_group_id,
        reference_id=tx.reference_id,
        source=tx.source,
        account_name=account_name,
    )


def _to_goal_read(g: SavingsGoal) -> SavingsGoalRead:
    pct = round(min(100.0, (g.current_amount / g.target_amount) * 100.0), 1) if g.target_amount > 0 else 0.0
    remaining = max(0.0, g.target_amount - g.current_amount)
    months_left = round(remaining / g.monthly_contribution, 1) if g.monthly_contribution > 0 else None
    return SavingsGoalRead(
        id=g.id,
        title=g.title,
        target_amount=g.target_amount,
        current_amount=g.current_amount,
        monthly_contribution=g.monthly_contribution,
        target_date=g.target_date,
        progress_pct=pct,
        months_to_goal=months_left,
    )


@router.get("/health")
def health_check(db: Session = Depends(get_db)) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database connectivity failed") from exc
    provider = resolve_ai_provider()
    return {
        "status": "ok",
        "database": "connected",
        "ai_provider": provider.mode,
        "version": "2.0.0",
    }


@router.get("/dashboard", response_model=DashboardResponse)
def get_dashboard(
    months: int = Query(default=12, ge=3, le=24),
    forecast_months: int = Query(default=4, ge=1, le=12),
    account_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DashboardResponse:
    return build_dashboard_data(
        db=db,
        user=current_user,
        months=months,
        forecast_months=forecast_months,
        account_id=account_id,
    )


# --- Accounts ---


@router.get("/accounts", response_model=list[AccountRead])
def list_accounts(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[AccountRead]:
    accounts = db.scalars(
        select(Account).where(Account.user_id == current_user.id).order_by(Account.id)
    ).all()
    return [AccountRead.model_validate(a) for a in accounts]


@router.post("/accounts", response_model=AccountRead, status_code=201)
def create_account(
    payload: AccountCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AccountRead:
    account = Account(**payload.model_dump(), user_id=current_user.id)
    db.add(account)
    db.commit()
    db.refresh(account)
    return AccountRead.model_validate(account)


@router.patch("/accounts/{account_id}", response_model=AccountRead)
def update_account(
    account_id: int,
    payload: AccountUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AccountRead:
    account = db.scalar(
        select(Account).where(Account.id == account_id, Account.user_id == current_user.id)
    )
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(account, field, val)
    db.commit()
    db.refresh(account)
    return AccountRead.model_validate(account)


@router.delete("/accounts/{account_id}", status_code=204)
def delete_account(
    account_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    account = db.scalar(
        select(Account).where(Account.id == account_id, Account.user_id == current_user.id)
    )
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    total_accounts = db.scalar(
        select(func.count(Account.id)).where(Account.user_id == current_user.id)
    ) or 0
    if total_accounts <= 1:
        raise HTTPException(status_code=400, detail="Cannot delete your last remaining account.")
    db.delete(account)
    db.commit()
    return Response(status_code=204)


@router.post("/transfers", response_model=TransferResponse, status_code=201)
def create_transfer(
    payload: TransferCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TransferResponse:
    if payload.from_account_id == payload.to_account_id:
        raise HTTPException(status_code=400, detail="Source and destination accounts must differ.")

    from_acc = db.scalar(
        select(Account).where(Account.id == payload.from_account_id, Account.user_id == current_user.id)
    )
    to_acc = db.scalar(
        select(Account).where(Account.id == payload.to_account_id, Account.user_id == current_user.id)
    )
    if not from_acc or not to_acc:
        raise HTTPException(status_code=404, detail="Account not found")

    group_id = uuid4().hex[:16]
    out_tx = Transaction(
        user_id=current_user.id,
        account_id=from_acc.id,
        tx_date=payload.tx_date,
        merchant=f"Transfer to {to_acc.name}",
        description=payload.description,
        amount=round(-payload.amount, 2),
        category="Transfer",
        tx_type="transfer",
        payment_method=payload.payment_method,
        is_recurring=False,
        transfer_group_id=group_id,
        source="transfer",
    )
    in_tx = Transaction(
        user_id=current_user.id,
        account_id=to_acc.id,
        tx_date=payload.tx_date,
        merchant=f"Transfer from {from_acc.name}",
        description=payload.description,
        amount=round(payload.amount, 2),
        category="Transfer",
        tx_type="transfer",
        payment_method=payload.payment_method,
        is_recurring=False,
        transfer_group_id=group_id,
        source="transfer",
    )
    from_acc.balance = round(from_acc.balance - payload.amount, 2)
    to_acc.balance = round(to_acc.balance + payload.amount, 2)
    db.add_all([out_tx, in_tx])
    db.commit()
    db.refresh(out_tx)
    db.refresh(in_tx)
    return TransferResponse(
        transfer_group_id=group_id,
        outflow_transaction=_to_tx_read(out_tx, from_acc.name),
        inflow_transaction=_to_tx_read(in_tx, to_acc.name),
    )


# --- Transactions (Module 2 CRUD + CSV) ---


@router.get("/transactions", response_model=TransactionPage)
def list_transactions(
    search: str | None = Query(default=None),
    category: str | None = Query(default=None),
    account_id: int | None = Query(default=None),
    payment_method: str | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TransactionPage:
    stmt = (
        select(Transaction, Account.name)
        .join(Account, Transaction.account_id == Account.id)
        .where(Transaction.user_id == current_user.id)
    )
    count_stmt = select(func.count(Transaction.id)).where(Transaction.user_id == current_user.id)

    if account_id is not None:
        stmt = stmt.where(Transaction.account_id == account_id)
        count_stmt = count_stmt.where(Transaction.account_id == account_id)
    if category:
        stmt = stmt.where(Transaction.category == category)
        count_stmt = count_stmt.where(Transaction.category == category)
    if payment_method:
        stmt = stmt.where(Transaction.payment_method == payment_method)
        count_stmt = count_stmt.where(Transaction.payment_method == payment_method)
    if search:
        pattern = f"%{search.strip()}%"
        filter_expr = Transaction.merchant.ilike(pattern) | Transaction.description.ilike(pattern)
        stmt = stmt.where(filter_expr)
        count_stmt = count_stmt.where(filter_expr)

    total = db.scalar(count_stmt) or 0
    rows = db.execute(
        stmt.order_by(Transaction.tx_date.desc(), Transaction.id.desc()).offset(offset).limit(limit)
    ).all()

    items = [_to_tx_read(tx, acc_name) for tx, acc_name in rows]
    return TransactionPage(items=items, total=total, limit=limit, offset=offset)


@router.post("/transactions", response_model=TransactionRead, status_code=201)
def create_transaction(
    payload: TransactionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TransactionRead:
    account = db.scalar(
        select(Account).where(Account.id == payload.account_id, Account.user_id == current_user.id)
    )
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    tx = Transaction(**payload.model_dump(), user_id=current_user.id, source="manual")
    account.balance = round(account.balance + payload.amount, 2)
    db.add(tx)
    db.commit()
    db.refresh(tx)
    return _to_tx_read(tx, account.name)


@router.patch("/transactions/{tx_id}", response_model=TransactionRead)
def update_transaction(
    tx_id: int,
    payload: TransactionUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TransactionRead:
    tx = db.scalar(
        select(Transaction).where(Transaction.id == tx_id, Transaction.user_id == current_user.id)
    )
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")

    old_account = db.get(Account, tx.account_id)
    updates = payload.model_dump(exclude_unset=True)

    if tx.tx_type == "transfer" and any(k in updates for k in ("amount", "account_id", "tx_type")):
        raise HTTPException(
            status_code=400,
            detail="Delete and re-create the transfer to change its amount or accounts.",
        )
    if tx.tx_type != "transfer" and updates.get("tx_type") == "transfer":
        raise HTTPException(
            status_code=400,
            detail="Use POST /transfers to create an inter-account transfer.",
        )

    new_account_id = updates.get("account_id", tx.account_id)
    new_amount = updates.get("amount", tx.amount)

    if new_account_id != tx.account_id:
        new_account = db.scalar(
            select(Account).where(Account.id == new_account_id, Account.user_id == current_user.id)
        )
        if not new_account:
            raise HTTPException(status_code=404, detail="Target account not found")
        if old_account:
            old_account.balance = round(old_account.balance - tx.amount, 2)
        new_account.balance = round(new_account.balance + new_amount, 2)
        active_account = new_account
    else:
        if old_account and "amount" in updates:
            old_account.balance = round(old_account.balance - tx.amount + new_amount, 2)
        active_account = old_account

    for field, val in updates.items():
        setattr(tx, field, val)

    db.commit()
    db.refresh(tx)
    return _to_tx_read(tx, active_account.name if active_account else None)


@router.delete("/transactions/{tx_id}", status_code=204)
def delete_transaction(
    tx_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    tx = db.scalar(
        select(Transaction).where(Transaction.id == tx_id, Transaction.user_id == current_user.id)
    )
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")

    if tx.transfer_group_id:
        legs = list(
            db.scalars(
                select(Transaction).where(
                    Transaction.user_id == current_user.id,
                    Transaction.transfer_group_id == tx.transfer_group_id,
                )
            ).all()
        )
        for leg in legs:
            leg_acc = db.get(Account, leg.account_id)
            if leg_acc:
                leg_acc.balance = round(leg_acc.balance - leg.amount, 2)
            db.delete(leg)
    else:
        account = db.get(Account, tx.account_id)
        if account:
            account.balance = round(account.balance - tx.amount, 2)
        db.delete(tx)

    db.commit()
    return Response(status_code=204)


@router.post("/transactions/import-csv/preview", response_model=CSVPreviewResponse)
async def preview_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CSVPreviewResponse:
    raw_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Statement file exceeds 10 MB limit.")
    try:
        csv_text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        csv_text = raw_bytes.decode("latin-1")
    return preview_csv_transactions(db=db, user=current_user, csv_text=csv_text)


@router.post("/transactions/import-csv", response_model=CSVImportResponse)
async def import_csv(
    account_id: int = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CSVImportResponse:
    account = db.scalar(
        select(Account).where(Account.id == account_id, Account.user_id == current_user.id)
    )
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    raw_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Statement file exceeds 10 MB limit.")
    try:
        csv_text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        csv_text = raw_bytes.decode("latin-1")

    return import_csv_transactions(db=db, user=current_user, account=account, csv_text=csv_text)


@router.post("/transactions/import/preview", response_model=StatementPreviewResponse)
async def preview_statement(
    account_id: int = Form(...),
    file: UploadFile = File(...),
    pdf_password: str | None = Form(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> StatementPreviewResponse:
    account = db.scalar(
        select(Account).where(Account.id == account_id, Account.user_id == current_user.id)
    )
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    raw_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Statement file exceeds 10 MB limit.")

    try:
        return preview_statement_transactions(
            db=db,
            user=current_user,
            account_id=account.id,
            filename=file.filename or "statement.csv",
            raw_bytes=raw_bytes,
            pdf_password=pdf_password,
        )
    except StatementParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/transactions/import/confirm", response_model=CSVImportResponse)
def confirm_statement(
    payload: StatementConfirmRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CSVImportResponse:
    account = db.scalar(
        select(Account).where(Account.id == payload.account_id, Account.user_id == current_user.id)
    )
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    return confirm_statement_import(db=db, user=current_user, account=account, payload=payload)


# --- ML Engine Endpoints (Modules 2, 4, 5, 6) ---


@router.get("/ml/insights", response_model=MLInsightsResponse)
def get_ml_insights(
    account_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MLInsightsResponse:
    return build_ml_insights_data(db=db, user=current_user, account_id=account_id)


@router.post("/ml/predict-category", response_model=CategoryPredictResponse)
def ml_predict_category(
    payload: CategoryPredictRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CategoryPredictResponse:
    history = list(
        db.scalars(select(Transaction).where(Transaction.user_id == current_user.id)).all()
    )
    pred = predict_category(
        merchant=payload.merchant,
        description=payload.description,
        amount=payload.amount,
        payment_method=payload.payment_method,
        user_transactions=history,
    )
    return CategoryPredictResponse(
        category=pred.category,
        confidence=pred.confidence,
        method=pred.method,  # type: ignore[arg-type]
        top_signals=pred.top_signals,
    )


@router.post("/ml/simulate-sip", response_model=SipSimulateResponse)
def ml_simulate_sip(
    payload: SipSimulateRequest,
    _: User = Depends(get_current_user),
) -> SipSimulateResponse:
    return simulate_sip_monte_carlo(payload)


@router.patch("/alerts/{alert_id}", response_model=AlertRead)
def update_alert_status(
    alert_id: int,
    payload: AlertStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AlertRead:
    alert = db.scalar(
        select(Alert).where(Alert.id == alert_id, Alert.user_id == current_user.id)
    )
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    alert.status = payload.status
    db.commit()
    db.refresh(alert)

    tx = db.get(Transaction, alert.transaction_id) if alert.transaction_id else None
    return AlertRead(
        id=alert.id,
        transaction_id=alert.transaction_id,
        alert_type=alert.alert_type,
        severity_score=alert.severity_score,
        reason=alert.reason,
        status=alert.status,
        merchant=tx.merchant if tx else None,
        amount=tx.amount if tx else None,
        category=tx.category if tx else None,
        tx_date=tx.tx_date if tx else None,
        payment_method=tx.payment_method if tx else None,
        created_at=alert.created_at,
    )


# --- Budgets & Savings Goals (Module 6) ---


@router.get("/budgets", response_model=list[BudgetGoalRead])
def list_budgets(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[BudgetGoalRead]:
    goals = list(
        db.scalars(
            select(BudgetGoal)
            .where(BudgetGoal.user_id == current_user.id)
            .order_by(BudgetGoal.category)
        ).all()
    )
    txs = list(
        db.scalars(select(Transaction).where(Transaction.user_id == current_user.id)).all()
    )
    budget_map = {g.category: g.monthly_limit for g in goals}
    breakdown = {
        c.category: c.amount
        for c in compute_category_breakdown(txs, budget_map, allow_prev_month_fallback=False)
    }

    return [
        BudgetGoalRead(
            id=g.id,
            category=g.category,
            monthly_limit=g.monthly_limit,
            spent_current_month=round(breakdown.get(g.category, 0.0), 2),
            utilization_pct=round((breakdown.get(g.category, 0.0) / g.monthly_limit) * 100.0, 1)
            if g.monthly_limit > 0
            else 0.0,
        )
        for g in goals
    ]


@router.put("/budgets", response_model=BudgetGoalRead)
def upsert_budget(
    payload: BudgetGoalUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> BudgetGoalRead:
    goal = db.scalar(
        select(BudgetGoal).where(
            BudgetGoal.user_id == current_user.id, BudgetGoal.category == payload.category
        )
    )
    if goal:
        goal.monthly_limit = payload.monthly_limit
    else:
        goal = BudgetGoal(
            user_id=current_user.id,
            category=payload.category,
            monthly_limit=payload.monthly_limit,
        )
        db.add(goal)
    db.commit()
    db.refresh(goal)
    txs = list(
        db.scalars(select(Transaction).where(Transaction.user_id == current_user.id)).all()
    )
    breakdown = {
        c.category: c.amount
        for c in compute_category_breakdown(
            txs, {goal.category: goal.monthly_limit}, allow_prev_month_fallback=False
        )
    }
    spent = round(breakdown.get(goal.category, 0.0), 2)
    util = round((spent / goal.monthly_limit) * 100.0, 1) if goal.monthly_limit > 0 else 0.0
    return BudgetGoalRead(
        id=goal.id,
        category=goal.category,
        monthly_limit=goal.monthly_limit,
        spent_current_month=spent,
        utilization_pct=util,
    )


@router.post("/budgets/apply-recommendations", response_model=list[BudgetGoalRead])
def apply_budget_recommendations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[BudgetGoalRead]:
    dash = build_dashboard_data(db, current_user)
    existing = list(
        db.scalars(select(BudgetGoal).where(BudgetGoal.user_id == current_user.id)).all()
    )
    budget_map = {b.category: b.monthly_limit for b in existing}
    txs = list(
        db.scalars(select(Transaction).where(Transaction.user_id == current_user.id)).all()
    )
    recs = generate_budget_recommendations(
        transactions=txs,
        budget_map=budget_map,
        monthly_income=dash.kpis.monthly_income or current_user.monthly_income_target,
        is_student=dash.kpis.is_student_mode,
    )

    by_cat = {b.category: b for b in existing}
    for rec in recs:
        if rec.category in by_cat:
            by_cat[rec.category].monthly_limit = rec.recommended_limit
        else:
            db.add(
                BudgetGoal(
                    user_id=current_user.id,
                    category=rec.category,
                    monthly_limit=rec.recommended_limit,
                )
            )
    db.commit()
    return list_budgets(db=db, current_user=current_user)


@router.get("/goals", response_model=list[SavingsGoalRead])
def list_goals(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[SavingsGoalRead]:
    goals = db.scalars(
        select(SavingsGoal).where(SavingsGoal.user_id == current_user.id).order_by(SavingsGoal.id)
    ).all()
    return [_to_goal_read(g) for g in goals]


@router.post("/goals", response_model=SavingsGoalRead, status_code=201)
def create_goal(
    payload: SavingsGoalCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SavingsGoalRead:
    goal = SavingsGoal(**payload.model_dump(), user_id=current_user.id)
    db.add(goal)
    db.commit()
    db.refresh(goal)
    return _to_goal_read(goal)


@router.patch("/goals/{goal_id}", response_model=SavingsGoalRead)
def update_goal(
    goal_id: int,
    payload: SavingsGoalUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SavingsGoalRead:
    goal = db.scalar(
        select(SavingsGoal).where(SavingsGoal.id == goal_id, SavingsGoal.user_id == current_user.id)
    )
    if not goal:
        raise HTTPException(status_code=404, detail="Savings goal not found")
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(goal, field, val)
    db.commit()
    db.refresh(goal)
    return _to_goal_read(goal)


@router.delete("/goals/{goal_id}", status_code=204)
def delete_goal(
    goal_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    goal = db.scalar(
        select(SavingsGoal).where(SavingsGoal.id == goal_id, SavingsGoal.user_id == current_user.id)
    )
    if not goal:
        raise HTTPException(status_code=404, detail="Savings goal not found")
    db.delete(goal)
    db.commit()
    return Response(status_code=204)


# --- Recurring Bills, EMIs & Subscriptions (Phase 2) ---


@router.get("/recurring", response_model=RecurringSummaryResponse)
def list_recurring_rules(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> RecurringSummaryResponse:
    return build_recurring_summary(db=db, user=current_user)


@router.post("/recurring", response_model=RecurringRuleRead, status_code=201)
def create_recurring_rule(
    payload: RecurringRuleCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> RecurringRuleRead:
    account = db.scalar(
        select(Account).where(Account.id == payload.account_id, Account.user_id == current_user.id)
    )
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    rule = RecurringRule(**payload.model_dump(), user_id=current_user.id)
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return to_recurring_read(rule, account.name)


@router.patch("/recurring/{rule_id}", response_model=RecurringRuleRead)
def update_recurring_rule(
    rule_id: int,
    payload: RecurringRuleUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> RecurringRuleRead:
    rule = db.scalar(
        select(RecurringRule).where(RecurringRule.id == rule_id, RecurringRule.user_id == current_user.id)
    )
    if not rule:
        raise HTTPException(status_code=404, detail="Recurring rule not found")

    updates = payload.model_dump(exclude_unset=True)
    if "account_id" in updates:
        target_acc = db.scalar(
            select(Account).where(Account.id == updates["account_id"], Account.user_id == current_user.id)
        )
        if not target_acc:
            raise HTTPException(status_code=404, detail="Account not found")

    for field, val in updates.items():
        setattr(rule, field, val)
    db.commit()
    db.refresh(rule)
    acc = db.get(Account, rule.account_id)
    return to_recurring_read(rule, acc.name if acc else None)


@router.delete("/recurring/{rule_id}", status_code=204)
def delete_recurring_rule(
    rule_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    rule = db.scalar(
        select(RecurringRule).where(RecurringRule.id == rule_id, RecurringRule.user_id == current_user.id)
    )
    if not rule:
        raise HTTPException(status_code=404, detail="Recurring rule not found")
    db.delete(rule)
    db.commit()
    return Response(status_code=204)


@router.post("/recurring/detect", response_model=RecurringSummaryResponse)
def detect_recurring_rules(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> RecurringSummaryResponse:
    detect_and_sync_recurring_rules(db=db, user=current_user)
    return build_recurring_summary(db=db, user=current_user)


@router.post("/recurring/{rule_id}/mark-paid", response_model=RecurringRuleRead)
def mark_recurring_rule_paid(
    rule_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> RecurringRuleRead:
    rule = db.scalar(
        select(RecurringRule).where(RecurringRule.id == rule_id, RecurringRule.user_id == current_user.id)
    )
    if not rule:
        raise HTTPException(status_code=404, detail="Recurring rule not found")
    updated_rule, _ = mark_recurring_paid(db=db, user=current_user, rule=rule)
    acc = db.get(Account, updated_rule.account_id)
    return to_recurring_read(updated_rule, acc.name if acc else None)


# --- Wealth, SIP Holdings & Indian Tax Planner (Phase 3) ---


@router.get("/wealth/summary", response_model=WealthSummaryResponse)
def get_wealth_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> WealthSummaryResponse:
    return build_wealth_summary(db=db, user=current_user)


@router.post("/wealth/holdings", response_model=InvestmentHoldingRead, status_code=201)
def create_holding(
    payload: InvestmentHoldingCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> InvestmentHoldingRead:
    account = db.scalar(
        select(Account).where(Account.id == payload.account_id, Account.user_id == current_user.id)
    )
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    holding = InvestmentHolding(**payload.model_dump(), user_id=current_user.id)
    db.add(holding)
    db.commit()
    db.refresh(holding)
    return to_holding_read(holding, account.name)


@router.patch("/wealth/holdings/{holding_id}", response_model=InvestmentHoldingRead)
def update_holding(
    holding_id: int,
    payload: InvestmentHoldingUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> InvestmentHoldingRead:
    holding = db.scalar(
        select(InvestmentHolding).where(
            InvestmentHolding.id == holding_id, InvestmentHolding.user_id == current_user.id
        )
    )
    if not holding:
        raise HTTPException(status_code=404, detail="Holding not found")
    updates = payload.model_dump(exclude_unset=True)
    if "account_id" in updates:
        acc = db.scalar(
            select(Account).where(Account.id == updates["account_id"], Account.user_id == current_user.id)
        )
        if not acc:
            raise HTTPException(status_code=404, detail="Account not found")
    if updates.get("holding_id") is not None:
        h = db.scalar(
            select(InvestmentHolding).where(
                InvestmentHolding.id == updates["holding_id"],
                InvestmentHolding.user_id == current_user.id,
            )
        )
        if not h:
            raise HTTPException(status_code=404, detail="Linked holding not found")
    for field, val in updates.items():
        setattr(holding, field, val)
    holding.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(holding)
    acc = db.get(Account, holding.account_id)
    return to_holding_read(holding, acc.name if acc else None)


@router.delete("/wealth/holdings/{holding_id}", status_code=204)
def delete_holding(
    holding_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    holding = db.scalar(
        select(InvestmentHolding).where(
            InvestmentHolding.id == holding_id, InvestmentHolding.user_id == current_user.id
        )
    )
    if not holding:
        raise HTTPException(status_code=404, detail="Holding not found")
    db.delete(holding)
    db.commit()
    return Response(status_code=204)


@router.post("/wealth/sips", response_model=SipPlanRead, status_code=201)
def create_sip_plan(
    payload: SipPlanCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SipPlanRead:
    account = db.scalar(
        select(Account).where(Account.id == payload.account_id, Account.user_id == current_user.id)
    )
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    if payload.holding_id is not None:
        h = db.scalar(
            select(InvestmentHolding).where(
                InvestmentHolding.id == payload.holding_id,
                InvestmentHolding.user_id == current_user.id,
            )
        )
        if not h:
            raise HTTPException(status_code=404, detail="Linked holding not found")
    sip = SipPlan(**payload.model_dump(), user_id=current_user.id)
    db.add(sip)
    db.commit()
    db.refresh(sip)
    return to_sip_read(sip, account.name)


@router.patch("/wealth/sips/{sip_id}", response_model=SipPlanRead)
def update_sip_plan(
    sip_id: int,
    payload: SipPlanUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SipPlanRead:
    sip = db.scalar(
        select(SipPlan).where(SipPlan.id == sip_id, SipPlan.user_id == current_user.id)
    )
    if not sip:
        raise HTTPException(status_code=404, detail="SIP plan not found")
    updates = payload.model_dump(exclude_unset=True)
    if "account_id" in updates:
        acc = db.scalar(
            select(Account).where(Account.id == updates["account_id"], Account.user_id == current_user.id)
        )
        if not acc:
            raise HTTPException(status_code=404, detail="Account not found")
    if updates.get("holding_id") is not None:
        h = db.scalar(
            select(InvestmentHolding).where(
                InvestmentHolding.id == updates["holding_id"],
                InvestmentHolding.user_id == current_user.id,
            )
        )
        if not h:
            raise HTTPException(status_code=404, detail="Linked holding not found")
    for field, val in updates.items():
        setattr(sip, field, val)
    db.commit()
    db.refresh(sip)
    acc = db.get(Account, sip.account_id)
    return to_sip_read(sip, acc.name if acc else None)


@router.delete("/wealth/sips/{sip_id}", status_code=204)
def delete_sip_plan(
    sip_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    sip = db.scalar(
        select(SipPlan).where(SipPlan.id == sip_id, SipPlan.user_id == current_user.id)
    )
    if not sip:
        raise HTTPException(status_code=404, detail="SIP plan not found")
    db.delete(sip)
    db.commit()
    return Response(status_code=204)


@router.get("/tax/summary", response_model=TaxSummaryResponse)
def get_tax_summary(
    financial_year: str = Query(default="2026-27"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TaxSummaryResponse:
    return build_tax_summary(db=db, user=current_user, fy=financial_year)


@router.put("/tax/summary", response_model=TaxSummaryResponse)
def save_tax_profile(
    payload: TaxProfileUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TaxSummaryResponse:
    return upsert_tax_profile(db=db, user=current_user, payload=payload)


# --- Financial Reports (Module 8) ---


@router.get("/reports/export")
def export_report(
    format: Literal["pdf", "csv"] = Query(default="pdf"),
    months: int = Query(default=12, ge=3, le=24),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    if format == "csv":
        csv_body = generate_csv_report(db, current_user, months=months)
        return Response(
            content=csv_body,
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="finsight-report.csv"'},
        )

    pdf_bytes = generate_pdf_report(db, current_user, months=months)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="finsight-report.pdf"'},
    )


# --- AI Assistant (Module 7) ---


@router.get("/ai/insights", response_model=AIInsightsResponse)
def get_ai_insights(
    account_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AIInsightsResponse:
    dashboard = build_dashboard_data(db=db, user=current_user, months=12, forecast_months=4, account_id=account_id)
    ml = build_ml_insights_data(db=db, user=current_user, account_id=account_id)
    wealth = build_wealth_summary(db=db, user=current_user)
    tax = build_tax_summary(db=db, user=current_user)
    provider = resolve_ai_provider()
    return provider.generate_insights(dashboard, ml, wealth=wealth, tax=tax)


@router.post("/ai/chat", response_model=AIChatResponse)
def ai_chat(
    payload: AIChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AIChatResponse:
    dashboard = build_dashboard_data(db=db, user=current_user, months=12, forecast_months=4)
    ml = build_ml_insights_data(db=db, user=current_user)
    wealth = build_wealth_summary(db=db, user=current_user)
    tax = build_tax_summary(db=db, user=current_user)
    provider = resolve_ai_provider()
    return provider.answer_question(
        question=payload.question,
        dashboard=dashboard,
        history=payload.history,
        ml_insights=ml,
        wealth=wealth,
        tax=tax,
    )


# --- Demo Reset ---


@router.post("/demo/reset")
def reset_demo_data(
    profile: Literal["student_1000", "student_500", "salaried"] | None = Query(default=None),
    confirm_overwrite: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    demo_emails = {u["email"] for u in DEMO_USERS.values()}
    if current_user.email not in demo_emails and not confirm_overwrite:
        raise HTTPException(
            status_code=400,
            detail="Demo reset is restricted for custom accounts unless confirm_overwrite=true.",
        )
    target_profile = profile or (
        current_user.persona_type
        if current_user.persona_type in ("student_1000", "student_500", "salaried")
        else "student_1000"
    )
    seed_user_portfolio(db, current_user, target_profile, force=True)
    return {"status": "reset", "profile": target_profile, "message": "Demo dataset restored."}

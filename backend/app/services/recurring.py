from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta
from statistics import median
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.finance import Account, RecurringRule, Transaction, User
from app.schemas.finance import RecurringRuleRead, RecurringSummaryResponse

CADENCE_MONTHLY_FACTOR: dict[str, float] = {
    "weekly": 52.0 / 12.0,
    "monthly": 1.0,
    "quarterly": 1.0 / 3.0,
    "yearly": 1.0 / 12.0,
}


def monthly_equivalent(amount: float, cadence: str) -> float:
    return round(amount * CADENCE_MONTHLY_FACTOR.get(cadence, 1.0), 2)


def advance_due_date(anchor: date, cadence: str) -> date:
    if cadence == "weekly":
        return anchor + timedelta(days=7)
    months_step = 1 if cadence == "monthly" else (3 if cadence == "quarterly" else 12)
    total = anchor.year * 12 + (anchor.month - 1) + months_step
    year, month_idx = divmod(total, 12)
    month = month_idx + 1
    day = min(anchor.day, monthrange(year, month)[1])
    return date(year, month, day)


def to_recurring_read(
    rule: RecurringRule,
    account_name: str | None = None,
    today: date | None = None,
) -> RecurringRuleRead:
    ref = today or date.today()
    return RecurringRuleRead(
        id=rule.id,
        account_id=rule.account_id,
        merchant=rule.merchant,
        category=rule.category,
        amount=round(rule.amount, 2),
        cadence=rule.cadence,  # type: ignore[arg-type]
        next_due_date=rule.next_due_date,
        autopay_rail=rule.autopay_rail,
        is_emi=rule.is_emi,
        status=rule.status,  # type: ignore[arg-type]
        account_name=account_name,
        days_until_due=(rule.next_due_date - ref).days,
        monthly_equivalent=monthly_equivalent(rule.amount, rule.cadence),
        last_matched_tx_id=rule.last_matched_tx_id,
    )


def _infer_cadence(txs: list[Transaction]) -> str:
    if len(txs) < 2:
        return "monthly"
    ordered = sorted(txs, key=lambda t: t.tx_date)
    deltas = [
        (ordered[i].tx_date - ordered[i - 1].tx_date).days
        for i in range(1, len(ordered))
        if (ordered[i].tx_date - ordered[i - 1].tx_date).days > 0
    ]
    if not deltas:
        return "monthly"
    med = median(deltas)
    if med <= 10:
        return "weekly"
    if med <= 45:
        return "monthly"
    if med <= 120:
        return "quarterly"
    return "yearly"


def detect_and_sync_recurring_rules(
    db: Session,
    user: User,
    anchor: date | None = None,
) -> list[RecurringRule]:
    """Detect recurring bills/subscriptions/EMIs from transaction history and persist missing rules."""
    today = anchor or date.today()
    txs = list(
        db.scalars(
            select(Transaction)
            .where(Transaction.user_id == user.id)
            .order_by(Transaction.tx_date.desc(), Transaction.id.desc())
        ).all()
    )
    existing_rules = list(
        db.scalars(select(RecurringRule).where(RecurringRule.user_id == user.id)).all()
    )
    existing_keys = {r.merchant.strip().lower() for r in existing_rules}

    by_merchant: dict[str, list[Transaction]] = defaultdict(list)
    for tx in txs:
        if tx.amount < 0 and tx.tx_type not in ("transfer",):
            by_merchant[tx.merchant].append(tx)

    created: list[RecurringRule] = []
    for merchant, items in by_merchant.items():
        if merchant.strip().lower() in existing_keys:
            continue
        distinct_months = {f"{t.tx_date.year:04d}-{t.tx_date.month:02d}" for t in items}
        amounts = [abs(t.amount) for t in items]
        avg_amt = sum(amounts) / len(amounts)
        low_var = avg_amt > 0 and (max(amounts) - min(amounts)) <= 0.15 * avg_amt
        flagged = any(t.is_recurring for t in items)
        if not (flagged or (len(distinct_months) >= 3 and low_var)):
            continue

        latest = max(items, key=lambda t: (t.tx_date, t.id))
        cadence = _infer_cadence(items)
        next_due = advance_due_date(latest.tx_date, cadence)
        while next_due < today:
            next_due = advance_due_date(next_due, cadence)

        is_emi = "emi" in merchant.lower() or "loan" in merchant.lower()
        rule = RecurringRule(
            user_id=user.id,
            account_id=latest.account_id,
            merchant=merchant[:140],
            category=latest.category,
            amount=round(avg_amt, 2),
            cadence=cadence,
            next_due_date=next_due,
            autopay_rail=latest.payment_method,
            is_emi=is_emi,
            status="active",
            last_matched_tx_id=latest.id,
        )
        db.add(rule)
        created.append(rule)
        existing_keys.add(merchant.strip().lower())

    if created:
        db.commit()
        for r in created:
            db.refresh(r)

    return created


def build_recurring_summary(
    db: Session,
    user: User,
    days_window: int = 30,
    anchor: date | None = None,
) -> RecurringSummaryResponse:
    today = anchor or date.today()
    horizon = today + timedelta(days=days_window)
    rows = db.execute(
        select(RecurringRule, Account.name)
        .join(Account, RecurringRule.account_id == Account.id)
        .where(RecurringRule.user_id == user.id)
        .order_by(RecurringRule.next_due_date.asc(), RecurringRule.amount.desc())
    ).all()

    rules_read = [to_recurring_read(rule, acc_name, today=today) for rule, acc_name in rows]
    active = [r for r in rules_read if r.status == "active"]

    upcoming_30d = round(
        sum(r.amount for r in active if today <= r.next_due_date <= horizon),
        2,
    )
    monthly_total = round(sum(r.monthly_equivalent for r in active), 2)
    emi_total = round(sum(r.monthly_equivalent for r in active if r.is_emi), 2)
    sub_total = round(
        sum(
            r.monthly_equivalent
            for r in active
            if r.category in ("Subscriptions", "Mobile & Bills")
        ),
        2,
    )
    return RecurringSummaryResponse(
        rules=rules_read,
        upcoming_30d_total=upcoming_30d,
        monthly_committed_total=monthly_total,
        emi_monthly_total=emi_total,
        subscription_monthly_total=sub_total,
    )


def mark_recurring_paid(
    db: Session,
    user: User,
    rule: RecurringRule,
    paid_date: date | None = None,
) -> tuple[RecurringRule, Transaction]:
    account = db.scalar(
        select(Account).where(Account.id == rule.account_id, Account.user_id == user.id)
    )
    if not account:
        raise ValueError("Linked account not found")

    tx_date = paid_date or date.today()
    tx_type = "sip_goal" if rule.category == "SIP & Savings" else "expense"
    tx = Transaction(
        user_id=user.id,
        account_id=account.id,
        tx_date=tx_date,
        merchant=rule.merchant,
        description=f"Recurring {rule.cadence} payment",
        amount=round(-abs(rule.amount), 2),
        category=rule.category,
        tx_type=tx_type,
        payment_method=rule.autopay_rail,
        is_recurring=True,
        source="recurring",
    )
    account.balance = round(account.balance - abs(rule.amount), 2)
    db.add(tx)
    db.flush()

    rule.last_matched_tx_id = tx.id
    rule.next_due_date = advance_due_date(rule.next_due_date, rule.cadence)
    db.commit()
    db.refresh(rule)
    db.refresh(tx)
    return rule, tx

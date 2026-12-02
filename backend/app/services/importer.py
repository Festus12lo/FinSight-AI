from collections import Counter
import csv
from datetime import date, datetime
import io
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.finance import Account, Transaction, User
from app.schemas.finance import (
    CSVImportResponse,
    CSVPreviewResponse,
    CSVPreviewRow,
    TransactionRead,
)
from app.services.ml.categorizer import predict_category, train_categorizer

DATE_FORMATS = ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%m/%d/%Y", "%Y/%m/%d")


def _parse_date(raw: str) -> date | None:
    cleaned = raw.strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    return None


def _parse_amount(raw: str) -> float | None:
    cleaned = (
        raw.strip()
        .replace("₹", "")
        .replace("Rs.", "")
        .replace("Rs", "")
        .replace("$", "")
        .replace(",", "")
    )
    if cleaned.startswith("(") and cleaned.endswith(")"):
        cleaned = f"-{cleaned[1:-1]}"
    try:
        return round(float(cleaned), 2)
    except ValueError:
        return None


def _infer_payment_rail(merchant: str, description: str, explicit: str | None) -> str:
    if explicit and explicit.strip():
        return explicit.strip()[:32]
    text = f"{merchant} {description}".lower()
    if "upi lite" in text:
        return "UPI Lite"
    if "neft" in text or "imps" in text or "salary" in text or "payroll" in text:
        return "NEFT/IMPS"
    if "credit" in text or "card" in text:
        return "Credit Card"
    if "cash" in text:
        return "Cash"
    if "sip" in text or "auto" in text:
        return "Auto-Debit"
    return "UPI"


def _parse_csv_rows(
    csv_text: str,
    user_history: list[Transaction],
) -> tuple[list[tuple[date, str, str, float, str, str, float, str]], int]:
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    if not reader.fieldnames:
        return [], 0

    header_map = {name.strip().lower(): name for name in reader.fieldnames if name}

    def pick_col(*candidates: str) -> str | None:
        for c in candidates:
            if c in header_map:
                return header_map[c]
        return None

    date_col = pick_col("date", "tx_date", "transaction date", "posted date", "value date")
    merchant_col = pick_col("merchant", "payee", "name", "narration", "description", "particulars")
    desc_col = pick_col("description", "narration", "particulars", "memo", "notes")
    amount_col = pick_col("amount", "amt", "value")
    debit_col = pick_col("debit", "withdrawal", "outflow")
    credit_col = pick_col("credit", "deposit", "inflow")
    category_col = pick_col("category", "type")
    rail_col = pick_col("payment_method", "payment_rail", "mode", "rail")

    pipeline = train_categorizer(user_history)
    parsed_rows: list[tuple[date, str, str, float, str, str, float, str]] = []
    skipped = 0

    for row in reader:
        raw_date = row.get(date_col, "") if date_col else ""
        parsed_date = _parse_date(raw_date)
        if parsed_date is None:
            skipped += 1
            continue

        amount: float | None = None
        if amount_col and row.get(amount_col):
            amount = _parse_amount(row[amount_col])
        elif debit_col or credit_col:
            credit_val = _parse_amount(row.get(credit_col, "") or "0") if credit_col else 0.0
            debit_val = _parse_amount(row.get(debit_col, "") or "0") if debit_col else 0.0
            if credit_val is not None and debit_val is not None:
                amount = round(abs(credit_val) - abs(debit_val), 2)

        if amount is None or abs(amount) < 1e-9:
            skipped += 1
            continue

        merchant = (row.get(merchant_col, "") if merchant_col else "").strip() or "Imported Merchant"
        description = (row.get(desc_col, "") if desc_col else "").strip() or merchant
        rail = _infer_payment_rail(merchant, description, row.get(rail_col) if rail_col else None)
        explicit_cat = (row.get(category_col, "") if category_col else "").strip()

        if explicit_cat:
            pred_cat, conf, method = explicit_cat[:64], 1.0, "csv_column"
        else:
            pred = predict_category(
                merchant=merchant,
                description=description,
                amount=amount,
                payment_method=rail,
                pipeline=pipeline,
            )
            pred_cat, conf, method = pred.category, pred.confidence, pred.method

        parsed_rows.append(
            (parsed_date, merchant[:140], description[:255], amount, rail, pred_cat, conf, method)
        )

    return parsed_rows, skipped


def preview_csv_transactions(db: Session, user: User, csv_text: str) -> CSVPreviewResponse:
    """Parse CSV and attach ML category predictions + confidence without committing."""
    history = list(db.scalars(select(Transaction).where(Transaction.user_id == user.id)).all())
    parsed_rows, skipped = _parse_csv_rows(csv_text, history)
    preview = [
        CSVPreviewRow(
            tx_date=tx_date,
            merchant=merchant,
            description=desc,
            amount=amt,
            payment_method=rail,
            predicted_category=cat,
            confidence=conf,
            prediction_method=method,
        )
        for tx_date, merchant, desc, amt, rail, cat, conf, method in parsed_rows
    ]
    return CSVPreviewResponse(rows=preview, skipped_count=skipped)


def import_csv_transactions(
    db: Session,
    user: User,
    account: Account,
    csv_text: str,
) -> CSVImportResponse:
    """Parse CSV text, classify via TF-IDF + LogReg ML pipeline, and persist for user."""
    history = list(db.scalars(select(Transaction).where(Transaction.user_id == user.id)).all())
    parsed_rows, skipped = _parse_csv_rows(csv_text, history)

    created: list[Transaction] = []
    category_counts: Counter[str] = Counter()
    balance_delta = 0.0

    for tx_date, merchant, desc, amt, rail, cat, _, _ in parsed_rows:
        tx_type = "income" if amt > 0 else ("sip_goal" if cat == "SIP & Savings" else "expense")
        tx = Transaction(
            user_id=user.id,
            account_id=account.id,
            tx_date=tx_date,
            merchant=merchant,
            description=desc,
            amount=amt,
            category=cat,
            tx_type=tx_type,
            payment_method=rail,
            is_recurring=cat in ("Housing", "Subscriptions", "Utilities", "Mobile & Bills", "SIP & Savings"),
            source="csv",
        )
        db.add(tx)
        created.append(tx)
        category_counts[cat] += 1
        balance_delta += amt

    if created:
        account.balance = round(account.balance + balance_delta, 2)
        db.commit()
        for tx in created:
            db.refresh(tx)

    sample = [
        TransactionRead(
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
            source=tx.source,
            account_name=account.name,
        )
        for tx in created[:8]
    ]

    return CSVImportResponse(
        imported_count=len(created),
        skipped_count=skipped,
        categories_assigned=dict(category_counts),
        sample_transactions=sample,
    )

from collections import Counter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.finance import Account, Transaction, User
from app.schemas.finance import (
    CSVImportResponse,
    CSVPreviewResponse,
    CSVPreviewRow,
    StatementConfirmRequest,
    StatementPreviewResponse,
    StatementPreviewRow,
    TransactionRead,
)
from app.services.ml.categorizer import predict_category, train_categorizer
from app.services.statement_parser import (
    ParsedStatementRow,
    StatementParseError,
    compute_dedup_hash,
    parse_csv_statement,
    parse_pdf_statement,
)


def _decode_csv_bytes(raw_bytes: bytes) -> str:
    try:
        return raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw_bytes.decode("latin-1")


def _infer_tx_type(amount: float, category: str) -> str:
    if amount > 0:
        return "income"
    if category == "SIP & Savings":
        return "sip_goal"
    if category == "Transfer":
        return "transfer"
    return "expense"


def _classify_parsed_rows(
    parsed_rows: list[ParsedStatementRow],
    history: list[Transaction],
    account_id: int,
    existing_hashes: set[str],
) -> list[StatementPreviewRow]:
    pipeline = train_categorizer(history)
    seen_in_file: set[str] = set()
    output: list[StatementPreviewRow] = []

    for row in parsed_rows:
        if row.explicit_category:
            pred_cat, conf, method = row.explicit_category, 1.0, "csv_column"
        else:
            pred = predict_category(
                merchant=row.merchant,
                description=row.description,
                amount=row.amount,
                payment_method=row.payment_method,
                pipeline=pipeline,
            )
            pred_cat, conf, method = pred.category, pred.confidence, pred.method

        dedup_hash = compute_dedup_hash(
            account_id=account_id,
            tx_date=row.tx_date,
            amount=row.amount,
            description=row.description,
            reference_id=row.reference_id,
        )
        is_dup = dedup_hash in existing_hashes or dedup_hash in seen_in_file
        seen_in_file.add(dedup_hash)

        output.append(
            StatementPreviewRow(
                tx_date=row.tx_date,
                merchant=row.merchant,
                description=row.description,
                amount=row.amount,
                tx_type=_infer_tx_type(row.amount, pred_cat),  # type: ignore[arg-type]
                payment_method=row.payment_method,
                predicted_category=pred_cat,
                confidence=conf,
                prediction_method=method,
                reference_id=row.reference_id,
                dedup_hash=dedup_hash,
                is_duplicate=is_dup,
            )
        )
    return output


def preview_statement_transactions(
    db: Session,
    user: User,
    account_id: int,
    filename: str,
    raw_bytes: bytes,
    pdf_password: str | None = None,
) -> StatementPreviewResponse:
    """Parse CSV or PDF Indian bank/UPI statement, run ML categorizer, and flag duplicates."""
    is_pdf = filename.lower().endswith(".pdf") or raw_bytes[:4] == b"%PDF"
    if is_pdf:
        detected, parsed_rows, skipped = parse_pdf_statement(raw_bytes, password=pdf_password)
    else:
        csv_text = _decode_csv_bytes(raw_bytes)
        detected, parsed_rows, skipped = parse_csv_statement(csv_text)

    history = list(db.scalars(select(Transaction).where(Transaction.user_id == user.id)).all())
    existing_hashes = {
        h
        for h in db.scalars(
            select(Transaction.dedup_hash).where(
                Transaction.user_id == user.id,
                Transaction.account_id == account_id,
                Transaction.dedup_hash.is_not(None),
            )
        ).all()
        if h
    }

    preview_rows = _classify_parsed_rows(parsed_rows, history, account_id, existing_hashes)
    dup_count = sum(1 for r in preview_rows if r.is_duplicate)
    return StatementPreviewResponse(
        detected_format=detected,
        rows=preview_rows,
        skipped_count=skipped,
        duplicate_count=dup_count,
    )


def _persist_rows(
    db: Session,
    user: User,
    account: Account,
    rows: list[StatementPreviewRow] | list,
    source_tag: str,
    skip_duplicates: bool = True,
) -> tuple[list[Transaction], int]:
    existing_hashes = {
        h
        for h in db.scalars(
            select(Transaction.dedup_hash).where(
                Transaction.user_id == user.id,
                Transaction.account_id == account.id,
                Transaction.dedup_hash.is_not(None),
            )
        ).all()
        if h
    }

    created: list[Transaction] = []
    dup_skipped = 0
    balance_delta = 0.0

    for item in rows:
        dedup_hash = item.dedup_hash or compute_dedup_hash(
            account_id=account.id,
            tx_date=item.tx_date,
            amount=item.amount,
            description=item.description,
            reference_id=item.reference_id,
        )
        if skip_duplicates and dedup_hash in existing_hashes:
            dup_skipped += 1
            continue
        existing_hashes.add(dedup_hash)

        category = getattr(item, "category", None) or getattr(item, "predicted_category")
        tx_type = getattr(item, "tx_type", None) or _infer_tx_type(item.amount, category)
        is_recurring = getattr(item, "is_recurring", False) or (
            category in ("Housing", "Subscriptions", "Utilities", "Mobile & Bills", "SIP & Savings")
        )

        tx = Transaction(
            user_id=user.id,
            account_id=account.id,
            tx_date=item.tx_date,
            merchant=item.merchant[:140],
            description=item.description[:255],
            amount=round(item.amount, 2),
            category=category[:64],
            tx_type=tx_type,
            payment_method=item.payment_method[:32],
            is_recurring=is_recurring,
            reference_id=item.reference_id[:80] if item.reference_id else None,
            dedup_hash=dedup_hash,
            source=source_tag,
        )
        db.add(tx)
        created.append(tx)
        balance_delta += item.amount

    if created:
        account.balance = round(account.balance + balance_delta, 2)
        db.commit()
        for tx in created:
            db.refresh(tx)

    return created, dup_skipped


def confirm_statement_import(
    db: Session,
    user: User,
    account: Account,
    payload: StatementConfirmRequest,
    source_tag: str = "statement",
) -> CSVImportResponse:
    """Persist user-reviewed statement rows with duplicate protection."""
    created, dup_count = _persist_rows(
        db=db,
        user=user,
        account=account,
        rows=payload.rows,
        source_tag=source_tag,
        skip_duplicates=payload.skip_duplicates,
    )
    return _build_import_response(account, created, skipped=0, duplicate_count=dup_count)


def preview_csv_transactions(db: Session, user: User, csv_text: str) -> CSVPreviewResponse:
    """Legacy CSV preview wrapper for backward compatibility."""
    _, parsed_rows, skipped = parse_csv_statement(csv_text)
    history = list(db.scalars(select(Transaction).where(Transaction.user_id == user.id)).all())
    classified = _classify_parsed_rows(parsed_rows, history, account_id=0, existing_hashes=set())
    preview = [
        CSVPreviewRow(
            tx_date=r.tx_date,
            merchant=r.merchant,
            description=r.description,
            amount=r.amount,
            payment_method=r.payment_method,
            predicted_category=r.predicted_category,
            confidence=r.confidence,
            prediction_method=r.prediction_method,
        )
        for r in classified
    ]
    return CSVPreviewResponse(rows=preview, skipped_count=skipped)


def import_csv_transactions(
    db: Session,
    user: User,
    account: Account,
    csv_text: str,
) -> CSVImportResponse:
    """Legacy CSV import wrapper with Phase 1 deduplication."""
    _, parsed_rows, skipped = parse_csv_statement(csv_text)
    history = list(db.scalars(select(Transaction).where(Transaction.user_id == user.id)).all())
    classified = _classify_parsed_rows(parsed_rows, history, account_id=account.id, existing_hashes=set())
    created, dup_count = _persist_rows(
        db=db,
        user=user,
        account=account,
        rows=classified,
        source_tag="csv",
        skip_duplicates=True,
    )
    return _build_import_response(account, created, skipped=skipped, duplicate_count=dup_count)


def _build_import_response(
    account: Account,
    created: list[Transaction],
    skipped: int,
    duplicate_count: int,
) -> CSVImportResponse:
    category_counts = Counter(tx.category for tx in created)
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
            transfer_group_id=tx.transfer_group_id,
            reference_id=tx.reference_id,
            source=tx.source,
            account_name=account.name,
        )
        for tx in created[:8]
    ]
    return CSVImportResponse(
        imported_count=len(created),
        skipped_count=skipped,
        duplicate_count=duplicate_count,
        categories_assigned=dict(category_counts),
        sample_transactions=sample,
    )


__all__ = [
    "StatementParseError",
    "confirm_statement_import",
    "import_csv_transactions",
    "preview_csv_transactions",
    "preview_statement_transactions",
]

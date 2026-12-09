from collections import defaultdict
from datetime import date
import numpy as np
from sklearn.ensemble import IsolationForest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.finance import Alert, Transaction, User
from app.schemas.finance import AlertRead, UPIMicroLeakSummary


def sync_and_detect_anomalies(
    db: Session,
    user: User,
    transactions: list[Transaction],
) -> list[AlertRead]:
    """Run scale-invariant IsolationForest + MAD Z-score to detect unusual spends and persist Alerts."""
    expenses = [tx for tx in transactions if tx.amount < 0 and tx.tx_type not in ("sip_goal", "transfer")]
    existing_alerts = {
        a.transaction_id: a
        for a in db.scalars(select(Alert).where(Alert.user_id == user.id)).all()
        if a.transaction_id is not None
    }

    if len(expenses) >= 8:
        cat_amounts: dict[str, list[float]] = defaultdict(list)
        for tx in expenses:
            cat_amounts[tx.category].append(abs(tx.amount))

        cat_medians = {c: float(np.median(vals)) for c, vals in cat_amounts.items()}
        cat_mads = {
            c: max(float(np.median(np.abs(np.array(vals) - cat_medians[c]))), cat_medians[c] * 0.25, 10.0)
            for c, vals in cat_amounts.items()
        }

        income_ref = max(user.monthly_income_target, 500.0)
        features = []
        z_scores = []
        for tx in expenses:
            amt = abs(tx.amount)
            med = cat_medians[tx.category]
            mad = cat_mads[tx.category]
            z = (amt - med) / mad
            z_scores.append(z)
            features.append(
                [
                    float(np.log1p(amt)),
                    amt / income_ref,
                    z,
                    1.0 if tx.payment_method in ("UPI", "UPI Lite") else 0.0,
                ]
            )

        X = np.array(features, dtype=float)
        iso = IsolationForest(contamination=0.06, random_state=42)
        preds = iso.fit_predict(X)
        scores = -iso.score_samples(X)  # higher means more anomalous

        s_min, s_max = float(np.min(scores)), float(np.max(scores))
        span = max(s_max - s_min, 1e-6)

        for idx, tx in enumerate(expenses):
            z_val = z_scores[idx]
            amt = abs(tx.amount)
            med = cat_medians[tx.category]
            is_outlier = (preds[idx] == -1 and z_val >= 1.8) or z_val >= 3.2
            if not is_outlier:
                continue

            severity = round(min(99.0, max(55.0, ((scores[idx] - s_min) / span) * 45.0 + 52.0)), 1)
            ratio = amt / max(med, 1.0)
            reason = (
                f"₹{amt:,.0f} on {tx.merchant} is {ratio:.1f}x above your typical "
                f"{tx.category} median (₹{med:,.0f})."
            )

            if tx.id not in existing_alerts:
                alert = Alert(
                    user_id=user.id,
                    transaction_id=tx.id,
                    alert_type="anomaly",
                    severity_score=severity,
                    reason=reason,
                    status="open",
                )
                db.add(alert)
                existing_alerts[tx.id] = alert

        db.commit()

    # Return enriched alert list sorted by status (open first) then severity
    tx_map = {tx.id: tx for tx in transactions}
    all_alerts = list(
        db.scalars(
            select(Alert)
            .where(Alert.user_id == user.id)
            .order_by(Alert.severity_score.desc(), Alert.created_at.desc())
        ).all()
    )

    result: list[AlertRead] = []
    for a in all_alerts:
        tx = tx_map.get(a.transaction_id) if a.transaction_id else None
        result.append(
            AlertRead(
                id=a.id,
                transaction_id=a.transaction_id,
                alert_type=a.alert_type,
                severity_score=a.severity_score,
                reason=a.reason,
                status=a.status,
                merchant=tx.merchant if tx else None,
                amount=tx.amount if tx else None,
                category=tx.category if tx else None,
                tx_date=tx.tx_date if tx else None,
                payment_method=tx.payment_method if tx else None,
                created_at=a.created_at,
            )
        )

    result.sort(key=lambda r: (0 if r.status == "open" else 1, -r.severity_score))
    return result


def compute_upi_micro_leaks(
    transactions: list[Transaction],
    monthly_inflow: float,
    is_student: bool,
    target_month: str | None = None,
) -> UPIMicroLeakSummary:
    """Detect small recurring UPI/cash micro-spends that silently erode monthly budgets."""
    threshold = 80.0 if (is_student and monthly_inflow <= 1500.0) else 500.0
    if not target_month:
        today = date.today()
        target_month = f"{today.year:04d}-{today.month:02d}"

    micro_txs = [
        tx
        for tx in transactions
        if tx.amount < 0
        and tx.tx_type not in ("sip_goal", "transfer")
        and tx.payment_method in ("UPI", "UPI Lite", "Cash")
        and abs(tx.amount) <= threshold
        and f"{tx.tx_date.year:04d}-{tx.tx_date.month:02d}" == target_month
    ]

    # Fallback to latest available complete month if current month just started
    if not micro_txs and transactions:
        latest_months = sorted(
            {f"{tx.tx_date.year:04d}-{tx.tx_date.month:02d}" for tx in transactions if tx.amount < 0 and tx.tx_type not in ("sip_goal", "transfer")},
            reverse=True,
        )
        for m in latest_months:
            candidate = [
                tx
                for tx in transactions
                if tx.amount < 0
                and tx.tx_type not in ("sip_goal", "transfer")
                and tx.payment_method in ("UPI", "UPI Lite", "Cash")
                and abs(tx.amount) <= threshold
                and f"{tx.tx_date.year:04d}-{tx.tx_date.month:02d}" == m
            ]
            if candidate:
                micro_txs = candidate
                break

    by_merchant: dict[str, dict[str, float | int]] = defaultdict(lambda: {"count": 0, "total": 0.0})
    total_amt = 0.0
    for tx in micro_txs:
        amt = abs(tx.amount)
        total_amt += amt
        by_merchant[tx.merchant]["count"] = int(by_merchant[tx.merchant]["count"]) + 1
        by_merchant[tx.merchant]["total"] = float(by_merchant[tx.merchant]["total"]) + amt

    top_merchants = [
        {"merchant": m, "count": d["count"], "total": round(float(d["total"]), 2)}
        for m, d in sorted(by_merchant.items(), key=lambda x: x[1]["total"], reverse=True)[:4]
    ]
    pct = round((total_amt / max(monthly_inflow, 1.0)) * 100.0, 1)

    return UPIMicroLeakSummary(
        tx_count=len(micro_txs),
        total_amount=round(total_amt, 2),
        pct_of_monthly_inflow=pct,
        top_merchants=top_merchants,
    )

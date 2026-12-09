from app.schemas.finance import CashFlowPoint, SipSimulateRequest
from app.services.ml.categorizer import predict_category
from app.services.ml.forecaster import build_cash_flow_forecast
from app.services.ml.recommender import cluster_monthly_behaviors, simulate_sip_monte_carlo


def test_ml_categorizer_indian_student_and_earner_merchants():
    p1 = predict_category("Domino's Pizza", "Paid Rs. 250 at Domino's", -250.0, "UPI")
    assert p1.category == "Food & Dining"
    assert 0.0 < p1.confidence <= 1.0

    p2 = predict_category("Campus Xerox & Print", "Lab printouts", -35.0, "UPI")
    assert p2.category == "Campus & Study"

    p3 = predict_category("Nifty 50 Index SIP", "Monthly equity SIP", -10000.0, "Auto-Debit")
    assert p3.category == "SIP & Savings"

    p4 = predict_category("Mom UPI Allowance", "Pocket money", 1000.0, "UPI")
    assert p4.category == "Income"


def test_ml_forecaster_benchmarks_and_clustering():
    cf = [
        CashFlowPoint(
            month=f"2026-{m:02d}",
            label=f"M{m}",
            income=1000.0,
            expenses=720.0 + m * 15.0,
            net_cash_flow=280.0 - m * 15.0,
            savings_rate=round((280.0 - m * 15.0) / 10.0, 1),
        )
        for m in range(1, 10)
    ]
    forecasts, selected, benchmarks, pva = build_cash_flow_forecast(cf, current_net_worth=1500.0, horizon_months=4)
    assert len(forecasts) == 4
    assert selected in {"RandomForestRegressor", "Ridge Regression", "GradientBoostingRegressor"}
    assert len(benchmarks) == 3
    assert all(b.mae >= 0 and b.rmse >= 0 for b in benchmarks)
    assert len(pva) >= 9

    clusters = cluster_monthly_behaviors(cf)
    assert clusters.current_persona_cluster in {"Frugal Discipline", "Balanced Pace", "Surge / High-Spend"}


def test_monte_carlo_sip_simulator_ordering():
    res = simulate_sip_monte_carlo(
        SipSimulateRequest(
            initial_corpus=500.0,
            monthly_contribution=200.0,
            annual_step_up_pct=10.0,
            years=3,
            expected_cagr_pct=12.0,
        )
    )
    assert len(res.series) == 3
    assert res.final_p10 <= res.final_p50 <= res.final_p90
    assert res.final_invested > 500.0


def test_ml_forecaster_short_history_status():
    short_cf = [
        CashFlowPoint(
            month=f"2026-{m:02d}",
            label=f"M{m}",
            income=1000.0,
            expenses=600.0,
            net_cash_flow=400.0,
            savings_rate=40.0,
        )
        for m in range(1, 4)
    ]
    _, _, benchmarks, _ = build_cash_flow_forecast(short_cf, current_net_worth=1000.0, horizon_months=2)
    assert len(benchmarks) == 3
    assert all(b.status == "insufficient_history" and b.r2_score == 0.0 for b in benchmarks)

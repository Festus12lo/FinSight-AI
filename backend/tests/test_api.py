import os
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

os.environ["DATABASE_URL"] = "sqlite:///./test_finsight.db"
os.environ["AI_PROVIDER"] = "demo"

from app.core.database import Base, get_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.seeder import ensure_demo_users  # noqa: E402

TEST_DB_URL = "sqlite:///./test_finsight.db"
engine = create_engine(TEST_DB_URL, connect_args={"check_same_thread": False}, future=True)
TestingSessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


def _setup_client() -> TestClient:
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with TestingSessionLocal() as db:
        ensure_demo_users(db)
    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_auth_isolation_and_demo_personas():
    client = _setup_client()

    # Unauthenticated access is blocked
    assert client.get("/api/v1/dashboard").status_code == 401

    # Demo student ₹500 login
    s500 = client.post("/api/v1/auth/demo-login", json={"profile": "student_500"})
    assert s500.status_code == 200
    s500_token = s500.json()["access_token"]
    s500_dash = client.get("/api/v1/dashboard", headers=_auth_header(s500_token)).json()
    assert s500_dash["kpis"]["is_student_mode"] is True
    assert s500_dash["kpis"]["monthly_income"] <= 1000.0
    assert s500_dash["kpis"]["daily_safe_spend"] >= 0

    # Demo salaried login
    sal = client.post("/api/v1/auth/demo-login", json={"profile": "salaried"})
    assert sal.status_code == 200
    sal_token = sal.json()["access_token"]
    sal_dash = client.get("/api/v1/dashboard", headers=_auth_header(sal_token)).json()
    assert sal_dash["kpis"]["is_student_mode"] is False
    assert sal_dash["kpis"]["net_worth"] > 1000000.0

    # Register fresh user and confirm strict isolation
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Priya Test",
            "email": "priya@example.in",
            "password": "secret123",
            "persona_type": "student_1000",
            "monthly_income_target": 1000.0,
        },
    )
    assert reg.status_code == 201
    priya_token = reg.json()["access_token"]
    priya_txs = client.get("/api/v1/transactions", headers=_auth_header(priya_token)).json()
    assert priya_txs["total"] == 0


def test_transaction_crud_and_ml_csv_import():
    client = _setup_client()
    token = client.post("/api/v1/auth/demo-login", json={"profile": "student_1000"}).json()["access_token"]
    headers = _auth_header(token)

    accounts = client.get("/api/v1/accounts", headers=headers).json()
    bank_id = accounts[0]["id"]
    start_bal = accounts[0]["balance"]

    # Create
    created = client.post(
        "/api/v1/transactions",
        headers=headers,
        json={
            "account_id": bank_id,
            "tx_date": "2026-11-28",
            "merchant": "Campus Tapri Chai",
            "description": "Evening chai UPI",
            "amount": -20.0,
            "category": "Food & Dining",
            "tx_type": "expense",
            "payment_method": "UPI Lite",
            "is_recurring": False,
        },
    )
    assert created.status_code == 201
    tx_id = created.json()["id"]
    assert client.get("/api/v1/accounts", headers=headers).json()[0]["balance"] == round(start_bal - 20.0, 2)

    # Patch
    patched = client.patch(
        f"/api/v1/transactions/{tx_id}",
        headers=headers,
        json={"amount": -35.0, "category": "Food & Dining"},
    )
    assert patched.status_code == 200
    assert client.get("/api/v1/accounts", headers=headers).json()[0]["balance"] == round(start_bal - 35.0, 2)

    # Delete
    deleted = client.delete(f"/api/v1/transactions/{tx_id}", headers=headers)
    assert deleted.status_code == 204
    assert client.get("/api/v1/accounts", headers=headers).json()[0]["balance"] == round(start_bal, 2)

    # CSV preview & import
    csv_text = "date,merchant,description,amount\n2026-11-21,Domino's Pizza,Paid via UPI,-250\n2026-11-22,Metro Card UPI,Commute,-40\n"
    prev = client.post(
        "/api/v1/transactions/import-csv/preview",
        headers=headers,
        files={"file": ("upi.csv", csv_text, "text/csv")},
    )
    assert prev.status_code == 200
    assert len(prev.json()["rows"]) == 2
    assert prev.json()["rows"][0]["predicted_category"] == "Food & Dining"

    imp = client.post(
        "/api/v1/transactions/import-csv",
        headers=headers,
        data={"account_id": str(bank_id)},
        files={"file": ("upi.csv", csv_text, "text/csv")},
    )
    assert imp.status_code == 200
    assert imp.json()["imported_count"] == 2


def test_ml_insights_alerts_goals_ai_and_pdf_csv_reports():
    client = _setup_client()
    token = client.post("/api/v1/auth/demo-login", json={"profile": "student_1000"}).json()["access_token"]
    headers = _auth_header(token)

    ml = client.get("/api/v1/ml/insights", headers=headers)
    assert ml.status_code == 200
    ml_data = ml.json()
    assert len(ml_data["model_benchmarks"]) == 3
    assert ml_data["upi_micro_leaks"]["tx_count"] > 0
    assert len(ml_data["anomalies"]) >= 1

    # Update alert status
    alert_id = ml_data["anomalies"][0]["id"]
    upd_alert = client.patch(f"/api/v1/alerts/{alert_id}", headers=headers, json={"status": "legitimate"})
    assert upd_alert.status_code == 200
    assert upd_alert.json()["status"] == "legitimate"

    # Predict category & simulate SIP/goal
    pred = client.post(
        "/api/v1/ml/predict-category",
        headers=headers,
        json={"merchant": "Campus Xerox", "description": "Notes", "amount": -30.0, "payment_method": "UPI"},
    )
    assert pred.status_code == 200
    assert pred.json()["category"] == "Campus & Study"

    # Goals CRUD & apply budget recommendations
    goal = client.post(
        "/api/v1/goals",
        headers=headers,
        json={"title": "Semester Lab Kit", "target_amount": 1200.0, "current_amount": 300.0, "monthly_contribution": 150.0},
    )
    assert goal.status_code == 201
    assert client.post("/api/v1/budgets/apply-recommendations", headers=headers).status_code == 200

    # AI Copilot
    chat = client.post(
        "/api/v1/ai/chat",
        headers=headers,
        json={"question": "How much can I safely spend per day?"},
    )
    assert chat.status_code == 200
    assert "₹" in chat.json()["answer"]

    # Reports: PDF & CSV
    pdf_res = client.get("/api/v1/reports/export?format=pdf", headers=headers)
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"].startswith("application/pdf")
    assert pdf_res.content[:4] == b"%PDF"

    csv_res = client.get("/api/v1/reports/export?format=csv", headers=headers)
    assert csv_res.status_code == 200
    assert "FinSight AI" in csv_res.text


def test_phase0_fixes_accounts_transfers_and_guards():
    client = _setup_client()

    # Register isolated user with two accounts
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Phase Zero User",
            "email": "p0@example.in",
            "password": "secret123",
            "persona_type": "salaried",
            "monthly_income_target": 50000.0,
        },
    )
    assert reg.status_code == 201
    headers = _auth_header(reg.json()["access_token"])

    # Demo reset guard for non-demo user
    blocked_reset = client.post("/api/v1/demo/reset", headers=headers)
    assert blocked_reset.status_code == 400

    # Create second account and update it
    acc2 = client.post(
        "/api/v1/accounts",
        headers=headers,
        json={
            "name": "UPI Wallet",
            "account_type": "savings",
            "institution": "PhonePe",
            "currency": "INR",
            "balance": 1000.0,
        },
    )
    assert acc2.status_code == 201
    acc2_id = acc2.json()["id"]
    upd_acc = client.patch(
        f"/api/v1/accounts/{acc2_id}",
        headers=headers,
        json={"name": "UPI Pocket Updated"},
    )
    assert upd_acc.status_code == 200
    assert upd_acc.json()["name"] == "UPI Pocket Updated"

    accounts = client.get("/api/v1/accounts", headers=headers).json()
    acc1_id = accounts[0]["id"]

    # Transfer between accounts does not inflate income/expenses
    tr = client.post(
        "/api/v1/transfers",
        headers=headers,
        json={
            "from_account_id": acc1_id,
            "to_account_id": acc2_id,
            "amount": 5000.0,
            "tx_date": "2026-12-05",
            "description": "Topup UPI wallet",
        },
    )
    assert tr.status_code == 201
    dash_after_transfer = client.get("/api/v1/dashboard", headers=headers).json()
    assert dash_after_transfer["kpis"]["monthly_income"] == 0.0
    assert dash_after_transfer["kpis"]["monthly_expenses"] == 0.0
    assert dash_after_transfer["kpis"]["net_worth"] == 51000.0

    # Patch transaction tx_type & split_counterparty persists
    created = client.post(
        "/api/v1/transactions",
        headers=headers,
        json={
            "account_id": acc2_id,
            "tx_date": "2026-12-06",
            "merchant": "Nifty SIP",
            "description": "Initial entry",
            "amount": -1000.0,
            "category": "Food & Dining",
            "tx_type": "expense",
            "payment_method": "UPI",
            "is_recurring": False,
        },
    ).json()
    patched = client.patch(
        f"/api/v1/transactions/{created['id']}",
        headers=headers,
        json={
            "tx_type": "sip_goal",
            "category": "SIP & Savings",
            "split_status": "owed_to_me",
            "split_counterparty": "Ananya",
        },
    )
    assert patched.status_code == 200
    assert patched.json()["tx_type"] == "sip_goal"
    assert patched.json()["split_counterparty"] == "Ananya"

    # Budget upsert returns actual current-month spend (0 here since sip_goal is not consumption)
    b = client.put(
        "/api/v1/budgets",
        headers=headers,
        json={"category": "Food & Dining", "monthly_limit": 2000.0},
    )
    assert b.status_code == 200
    assert b.json()["spent_current_month"] == 0.0

    # Delete second account
    del_acc = client.delete(f"/api/v1/accounts/{acc2_id}", headers=headers)
    assert del_acc.status_code == 204

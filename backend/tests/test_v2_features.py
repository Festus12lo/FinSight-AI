from datetime import date
import io
import os
from fastapi.testclient import TestClient
from fpdf import FPDF
from pypdf import PdfReader, PdfWriter
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

os.environ["DATABASE_URL"] = "sqlite:///./test_finsight.db"
os.environ["AI_PROVIDER"] = "demo"

from app.core.database import Base, get_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.seeder import ensure_demo_users  # noqa: E402
from app.services.tax import compute_new_regime, compute_old_regime  # noqa: E402
from app.services.wealth import compute_xirr  # noqa: E402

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


def _build_sample_bank_pdf(password: str | None = None) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)
    pdf.cell(0, 8, "HDFC Bank Statement - Savings Account", new_x="LMARGIN", new_y="NEXT")
    lines = [
        "05/12/2026 UPI/SWIGGY/987654321012 Dr 420.00 14580.00",
        "06/12/2026 UPI/METRO CARD/112233445566 Dr 150.00 14430.00",
        "07/12/2026 NEFT/SALARY/998877665544 Cr 50000.00 64430.00",
    ]
    for ln in lines:
        pdf.cell(0, 8, ln, new_x="LMARGIN", new_y="NEXT")
    raw = bytes(pdf.output())

    if not password:
        return raw

    reader = PdfReader(io.BytesIO(raw))
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    writer.encrypt(password)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def test_phase1_pdf_statement_parse_password_and_dedup():
    client = _setup_client()
    token = client.post("/api/v1/auth/demo-login", json={"profile": "student_1000"}).json()["access_token"]
    headers = _auth_header(token)
    acc_id = client.get("/api/v1/accounts", headers=headers).json()[0]["id"]

    # Encrypted PDF requires password
    enc_pdf = _build_sample_bank_pdf(password="19991201")
    locked = client.post(
        "/api/v1/transactions/import/preview",
        headers=headers,
        data={"account_id": str(acc_id)},
        files={"file": ("hdfc.pdf", enc_pdf, "application/pdf")},
    )
    assert locked.status_code == 400
    assert "password" in locked.json()["detail"].lower()

    # Unlock with correct password
    unlocked = client.post(
        "/api/v1/transactions/import/preview",
        headers=headers,
        data={"account_id": str(acc_id), "pdf_password": "19991201"},
        files={"file": ("hdfc.pdf", enc_pdf, "application/pdf")},
    )
    assert unlocked.status_code == 200
    prev_data = unlocked.json()
    assert prev_data["detected_format"] == "HDFC Bank (PDF)"
    assert len(prev_data["rows"]) == 3
    assert prev_data["duplicate_count"] == 0
    assert prev_data["rows"][0]["reference_id"] == "987654321012"
    assert prev_data["rows"][2]["amount"] == 50000.0

    # Confirm with category override on row 0
    confirm_rows = [
        {
            "tx_date": r["tx_date"],
            "merchant": r["merchant"],
            "description": r["description"],
            "amount": r["amount"],
            "category": "Groceries" if idx == 0 else r["predicted_category"],
            "tx_type": r["tx_type"],
            "payment_method": r["payment_method"],
            "reference_id": r["reference_id"],
            "dedup_hash": r["dedup_hash"],
        }
        for idx, r in enumerate(prev_data["rows"])
    ]
    imp1 = client.post(
        "/api/v1/transactions/import/confirm",
        headers=headers,
        json={"account_id": acc_id, "skip_duplicates": True, "rows": confirm_rows},
    )
    assert imp1.status_code == 200
    assert imp1.json()["imported_count"] == 3
    assert imp1.json()["categories_assigned"]["Groceries"] == 1

    # Re-preview flags all 3 as duplicates, and re-confirm blocks them
    re_prev = client.post(
        "/api/v1/transactions/import/preview",
        headers=headers,
        data={"account_id": str(acc_id), "pdf_password": "19991201"},
        files={"file": ("hdfc.pdf", enc_pdf, "application/pdf")},
    ).json()
    assert re_prev["duplicate_count"] == 3

    imp2 = client.post(
        "/api/v1/transactions/import/confirm",
        headers=headers,
        json={"account_id": acc_id, "skip_duplicates": True, "rows": confirm_rows},
    )
    assert imp2.status_code == 200
    assert imp2.json()["imported_count"] == 0
    assert imp2.json()["duplicate_count"] == 3


def test_phase2_recurring_bills_emis_and_foir():
    client = _setup_client()
    token = client.post("/api/v1/auth/demo-login", json={"profile": "salaried"}).json()["access_token"]
    headers = _auth_header(token)

    # Salaried demo seeder auto-detects recurring rules
    summary = client.get("/api/v1/recurring", headers=headers)
    assert summary.status_code == 200
    assert len(summary.json()["rules"]) >= 4
    assert summary.json()["monthly_committed_total"] > 0

    acc = client.get("/api/v1/accounts", headers=headers).json()[0]
    start_bal = acc["balance"]

    # Create an EMI rule and confirm FOIR increases
    base_foir = client.get("/api/v1/dashboard", headers=headers).json()["kpis"]["foir_pct"]
    emi = client.post(
        "/api/v1/recurring",
        headers=headers,
        json={
            "account_id": acc["id"],
            "merchant": "HDFC Home Loan EMI",
            "category": "Housing",
            "amount": 25000.0,
            "cadence": "monthly",
            "next_due_date": "2026-12-15",
            "autopay_rail": "Auto-Debit",
            "is_emi": True,
        },
    )
    assert emi.status_code == 201
    emi_id = emi.json()["id"]

    new_foir = client.get("/api/v1/dashboard", headers=headers).json()["kpis"]["foir_pct"]
    assert new_foir > base_foir

    # Mark paid deducts account balance and advances due date to 2027-01-15
    paid = client.post(f"/api/v1/recurring/{emi_id}/mark-paid", headers=headers)
    assert paid.status_code == 200
    assert paid.json()["next_due_date"] == "2027-01-15"
    assert client.get("/api/v1/accounts", headers=headers).json()[0]["balance"] == round(start_bal - 25000.0, 2)

    # Pause & delete
    paused = client.patch(f"/api/v1/recurring/{emi_id}", headers=headers, json={"status": "paused"})
    assert paused.status_code == 200
    assert paused.json()["status"] == "paused"
    assert client.delete(f"/api/v1/recurring/{emi_id}", headers=headers).status_code == 204


def test_phase3_wealth_xirr_and_indian_tax_engine():
    # Unit check XIRR (~12% annualized over 1 year)
    xirr = compute_xirr([(date(2025, 1, 1), -10000.0), (date(2026, 1, 1), 11200.0)])
    assert xirr is not None and 11.5 <= xirr <= 12.5

    # Unit check FY 2026-27 New Regime 87A rebate up to ₹12.75L gross
    new_12l = compute_new_regime(1275000.0)
    assert new_12l.total_tax == 0.0

    old_high = compute_old_regime(
        gross_income=1980000.0,
        total_80c=150000.0,
        nps_80ccd1b=50000.0,
        health_80d=25000.0,
        hra_exemption=216000.0,
        home_loan_24b=0.0,
    )
    new_high = compute_new_regime(1980000.0)
    assert old_high.total_tax > 0 and new_high.total_tax > 0

    # Integration check on Salaried Demo Persona
    client = _setup_client()
    token = client.post("/api/v1/auth/demo-login", json={"profile": "salaried"}).json()["access_token"]
    headers = _auth_header(token)

    wealth = client.get("/api/v1/wealth/summary", headers=headers)
    assert wealth.status_code == 200
    w_data = wealth.json()
    assert w_data["total_current_value"] > 1000000.0
    assert w_data["monthly_sip_commitment"] == 40000.0
    assert w_data["portfolio_xirr_pct"] is not None

    # Create & delete holding + SIP
    acc_id = client.get("/api/v1/accounts", headers=headers).json()[2]["id"]
    holding = client.post(
        "/api/v1/wealth/holdings",
        headers=headers,
        json={
            "account_id": acc_id,
            "name": "Sovereign Gold Bond",
            "asset_class": "gold",
            "invested_amount": 50000.0,
            "current_value": 58000.0,
            "is_80c_eligible": False,
        },
    )
    assert holding.status_code == 201
    h_id = holding.json()["id"]

    sip = client.post(
        "/api/v1/wealth/sips",
        headers=headers,
        json={
            "account_id": acc_id,
            "holding_id": h_id,
            "fund_name": "Gold SGB SIP",
            "monthly_amount": 5000.0,
            "sip_day": 15,
            "annual_step_up_pct": 0.0,
            "is_80c_eligible": False,
        },
    )
    assert sip.status_code == 201
    assert client.delete(f"/api/v1/wealth/sips/{sip.json()['id']}", headers=headers).status_code == 204
    assert client.delete(f"/api/v1/wealth/holdings/{h_id}", headers=headers).status_code == 204

    # Tax summary + update
    tax_res = client.get("/api/v1/tax/summary", headers=headers)
    assert tax_res.status_code == 200
    assert tax_res.json()["auto_80c_elss_ppf"] == 96000.0
    assert tax_res.json()["total_80c_claimed"] == 150000.0

    upd_tax = client.put(
        "/api/v1/tax/summary",
        headers=headers,
        json={
            "financial_year": "2026-27",
            "annual_gross_income": 1200000.0,
            "regime_preference": "auto",
            "hra_exemption": 0.0,
            "section_80c_manual": 0.0,
            "section_80ccd1b_nps": 0.0,
            "section_80d_health": 0.0,
            "home_loan_interest_24b": 0.0,
        },
    )
    assert upd_tax.status_code == 200
    assert upd_tax.json()["recommended_regime"] == "new"
    assert upd_tax.json()["new_regime"]["total_tax"] == 0.0

    # AI Copilot tax question
    chat = client.post(
        "/api/v1/ai/chat",
        headers=headers,
        json={"question": "Which tax regime saves me more?"},
    )
    assert chat.status_code == 200
    assert "Regime" in chat.json()["answer"]


def test_phase4_multiline_pdf_running_balance_and_auth_hardening():
    from app.core.config import Settings
    from app.services.statement_parser import parse_pdf_statement

    # Multi-line wrapped narration without explicit Dr/Cr (inferred from running balance)
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)
    pdf.cell(0, 8, "State Bank of India Statement", new_x="LMARGIN", new_y="NEXT")
    lines = [
        "01-12-2026 Opening Balance 10000.00",
        "02-12-2026 UPI/ZOMATO/ORDER",
        "Ref 556677889900 450.00 9550.00",
        "03-12-2026 IMPS/CLIENT PAYOUT",
        "UTR990011223344 15000.00 24550.00",
    ]
    for ln in lines:
        pdf.cell(0, 8, ln, new_x="LMARGIN", new_y="NEXT")

    detected, rows, _ = parse_pdf_statement(bytes(pdf.output()))
    assert detected == "State Bank of India (PDF)"
    assert len(rows) == 2
    assert rows[0].amount == -450.0
    assert rows[0].reference_id == "556677889900"
    assert rows[1].amount == 15000.0
    assert rows[1].reference_id == "990011223344"

    # Healthcheck + auth config + weak password rejection
    client = _setup_client()
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["database"] == "connected"
    assert health.json()["version"] == "2.0.0"

    cfg = client.get("/api/v1/auth/config")
    assert cfg.status_code == 200
    assert cfg.json()["enable_demo_mode"] is True

    weak = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Short Pass",
            "email": "short@example.in",
            "password": "123",
            "persona_type": "student_1000",
            "monthly_income_target": 1000.0,
        },
    )
    assert weak.status_code == 422

    # Prod JWT check blocks default dev secret
    prod_settings = Settings(environment="production")
    try:
        prod_settings.validate_production_security()
        assert False, "Expected RuntimeError for default prod JWT secret"
    except RuntimeError:
        pass


def test_static_audit_fixes_transfer_sync_idor_and_student_xirr():
    client = _setup_client()

    # User A
    reg_a = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Audit User A",
            "email": "audita@example.in",
            "password": "password123",
            "persona_type": "salaried",
            "monthly_income_target": 50000.0,
        },
    ).json()
    h_a = _auth_header(reg_a["access_token"])
    acc_a1 = client.get("/api/v1/accounts", headers=h_a).json()[0]["id"]

    # Cannot delete last remaining account
    assert client.delete(f"/api/v1/accounts/{acc_a1}", headers=h_a).status_code == 400

    # Add second account & transfer
    acc_a2 = client.post(
        "/api/v1/accounts",
        headers=h_a,
        json={"name": "Savings 2", "account_type": "savings", "institution": "SBI", "balance": 1000.0},
    ).json()["id"]
    tr = client.post(
        "/api/v1/transfers",
        headers=h_a,
        json={"from_account_id": acc_a1, "to_account_id": acc_a2, "amount": 2000.0, "tx_date": "2026-12-08"},
    ).json()
    out_id = tr["outflow_transaction"]["id"]

    # Patching transfer amount/accounts is blocked
    assert client.patch(f"/api/v1/transactions/{out_id}", headers=h_a, json={"amount": -3000.0}).status_code == 400

    # Deleting one leg atomically reverses and deletes both legs
    assert client.delete(f"/api/v1/transactions/{out_id}", headers=h_a).status_code == 204
    accs_after = client.get("/api/v1/accounts", headers=h_a).json()
    assert accs_after[0]["balance"] == 50000.0
    assert accs_after[1]["balance"] == 1000.0
    assert client.get("/api/v1/transactions", headers=h_a).json()["total"] == 0

    # IDOR check: User B cannot link User A's holding to User B's SIP
    holding_a = client.post(
        "/api/v1/wealth/holdings",
        headers=h_a,
        json={"account_id": acc_a1, "name": "A Holding", "asset_class": "equity_mf", "invested_amount": 10000, "current_value": 11000, "is_80c_eligible": False},
    ).json()["id"]

    reg_b = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Audit User B",
            "email": "auditb@example.in",
            "password": "password123",
            "persona_type": "salaried",
            "monthly_income_target": 50000.0,
        },
    ).json()
    h_b = _auth_header(reg_b["access_token"])
    acc_b = client.get("/api/v1/accounts", headers=h_b).json()[0]["id"]
    sip_b = client.post(
        "/api/v1/wealth/sips",
        headers=h_b,
        json={"account_id": acc_b, "fund_name": "B SIP", "monthly_amount": 1000, "sip_day": 5, "annual_step_up_pct": 10, "is_80c_eligible": False},
    ).json()["id"]
    assert client.patch(f"/api/v1/wealth/sips/{sip_b}", headers=h_b, json={"holding_id": holding_a}).status_code == 404

    # Student demo portfolio XIRR is positive (not skewed by 12-month jar transfers)
    s_tok = client.post("/api/v1/auth/demo-login", json={"profile": "student_1000"}).json()["access_token"]
    s_wealth = client.get("/api/v1/wealth/summary", headers=_auth_header(s_tok)).json()
    assert s_wealth["portfolio_xirr_pct"] > 0

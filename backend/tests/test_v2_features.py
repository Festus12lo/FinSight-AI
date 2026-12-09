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

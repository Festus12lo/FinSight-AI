# FinSight AI v2.0 – Personal Financial Intelligence Platform (India Edition · INR)

A full-stack **AI/ML FinTech Web Application** built with **Next.js (TypeScript)**, **Python FastAPI**, **Scikit-learn**, **Alembic**, and **PostgreSQL / SQLite**. Tailored for Indian personal finance (**INR / `₹`**) across both **students on pocket-money allowances** and **salaried earners**.

---

## Core & v2.0 Modules

1. **Authentication & Multi-User Isolation**: JWT + `bcrypt` real registration/login with strict `user_id` isolation, auth rate limiting, production secret validation, and optional 1-click sample demo personas (`ENABLE_DEMO_MODE=true`).
2. **Smart Ledger & Bank/UPI PDF + CSV Importer**: Full transaction CRUD, inter-account transfers, payment-rail tagging (`UPI`, `UPI Lite`, `Cash`, `Credit Card`, `NEFT/IMPS`, `Auto-Debit`), friend split IOU tracking, live **TF-IDF + LogisticRegression** auto-categorization, and 2-step **PDF & CSV statement parsing** (HDFC, SBI, ICICI, Axis, Kotak, PhonePe/GPay, password-protected PDFs, UTR extraction, and SHA-256 deduplication).
3. **Financial Analytics Dashboard**: Liquid balance, surplus, savings rate, weekly/monthly trends, and persona-adaptive metrics (**Daily Safe-to-Spend** vs. **Emergency Runway & EMI-aware FOIR**).
4. **AI Expense Prediction & Anomaly Detection**: Walk-forward benchmarked **RandomForestRegressor**, **Ridge Regression**, and **GradientBoostingRegressor** with calendar-month seasonality, plus **IsolationForest** + MAD Z-score alerts and **UPI Micro-Spend Leak Audit**.
5. **Recurring Bills, EMIs & Subscriptions Manager**: Cadence detection (`weekly`, `monthly`, `quarterly`, `yearly`), 30-day upcoming obligations, 1-click **Mark Paid** (auto-deducts balance and rolls due date), and FOIR debt integration.
6. **SIP Holdings (XIRR) & FY 2026–27 Indian Tax Planner**: Portfolio holdings & SIP mandates with cash-flow **XIRR** calculation, asset allocation breakdown, and side-by-side **New Regime vs. Old Regime** tax calculator with auto-linked Section `80C` (ELSS/PPF), `80CCD(1B)` NPS, `80D`, and HRA.
7. **AI Financial Copilot & Reports**: Grounded conversational assistant (`Demo`, `Google Gemini`, `OpenAI`) and server-generated **PDF** (`fpdf2`) and **CSV** reports.

---

## Production Quickstart (Docker Compose + PostgreSQL)

```powershell
cp .env.example .env
# Set a strong 24+ char JWT_SECRET in .env
docker compose up --build -d
```

- Frontend: `http://localhost:3000`
- Backend API & Healthcheck: `http://localhost:8000/api/v1/health`

## Local Development Quickstart

```powershell
# 1. Start Backend (port 8000)
cd backend
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# 2. Start Frontend (port 3000)
cd frontend
npm.cmd run dev
```

## Verification

```powershell
# Backend ML, API & v2 tests
cd backend
.\.venv\Scripts\python.exe -m pytest -v

# Frontend TypeScript & Production Build
cd frontend
npm.cmd run typecheck
npm.cmd run build
```

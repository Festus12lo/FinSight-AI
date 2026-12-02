# FinSight AI – Personal Financial Intelligence Platform (India Edition · INR)

An 8-module **CSE AI/ML FinTech Web Application** built with **Next.js (TypeScript)**, **Python FastAPI**, **Scikit-learn**, and **SQLite / PostgreSQL**. Tailored for Indian personal finance (**INR / `₹`**) across both **zero-income students on `₹500–₹1,000+/mo` pocket-money allowances** and **salaried earners**.

---

## Core Modules Implemented

1. **Module 1 — User Authentication & Profile Management**: JWT + `bcrypt` registration/login with strict `user_id` isolation and 1-click demo personas (`Student ₹1,000/mo`, `Student ₹500/mo`, `Salaried ₹1.65L/mo`).
2. **Module 2 — Smart Expense Management**: Full transaction CRUD (`POST`, `PATCH`, `DELETE`), payment-rail tagging (`UPI`, `UPI Lite`, `Cash`, `Credit Card`, `NEFT/IMPS`, `Auto-Debit`), friend split IOU tracking, live **TF-IDF + LogisticRegression** auto-categorization, and 2-step ML CSV import preview.
3. **Module 3 — Financial Analytics Dashboard**: Minimalistic Overview with liquid balance, monthly surplus, savings rate, weekly/monthly spending trends, and persona-adaptive metrics (**Daily Safe-to-Spend** for students vs. **Emergency Runway & FOIR** for earners).
4. **Module 4 — AI Expense Prediction Engine**: Walk-forward benchmarked **RandomForestRegressor**, **Ridge Regression**, and **GradientBoostingRegressor** reporting **MAE**, **RMSE**, **R²**, category forecasts, and student daily burn-down curves.
5. **Module 5 — Unusual Spending Detection**: Scale-invariant **IsolationForest** + robust MAD Z-score persisted to `Alerts` with review actions (`Mark Legitimate` / `Dismiss`), plus **UPI Micro-Spend Leak Audit**.
6. **Module 6 — Intelligent Budget Recommendations & Goals**: Statistical budget limit recommendations, editable category limits, **KMeans** behavioral spending clusters, `SavingsGoals` CRUD, and a 1,000-path vectorized Monte Carlo Goal/SIP simulator.
7. **Module 7 — AI Financial Assistant**: Slide-over conversational Copilot grounded in live SQL + ML context (supports **Demo Grounded Mode**, **Google Gemini**, and **OpenAI**).
8. **Module 8 — Financial Reports & Insights**: Server-generated downloadable **PDF** (`fpdf2`) and **CSV** monthly financial intelligence reports.

---

## Quickstart

```powershell
# 1. Start Backend (port 8000)
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# 2. Start Frontend (port 3000)
cd frontend
npm.cmd run dev
```

Open `http://localhost:3000` (redirects to `/login` where you can create an account or use any 1-click Indian demo profile).

## Verification

```powershell
# Backend ML & API tests
cd backend
.\.venv\Scripts\python.exe -m pytest -v

# Frontend TypeScript & Production Build
cd frontend
npm.cmd run typecheck
npm.cmd run build
```

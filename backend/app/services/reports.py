import csv
from datetime import date
import io
from fpdf import FPDF
from fpdf.enums import XPos, YPos
from sqlalchemy.orm import Session

from app.models.finance import User
from app.services.analytics import build_dashboard_data, build_ml_insights_data
from app.services.tax import build_tax_summary
from app.services.wealth import build_wealth_summary


def _rs(val: float) -> str:
    """Format INR using ASCII-safe Rs. prefix for universal PDF Helvetica rendering."""
    sign = "-" if val < 0 else ""
    abs_val = abs(val)
    return f"{sign}Rs. {abs_val:,.2f}"


def _pdf_safe(text: str) -> str:
    """Ensure text only contains Latin-1 compatible characters for default Helvetica PDF font."""
    return (
        text.replace("₹", "Rs. ")
        .replace("—", "-")
        .replace("–", "-")
        .encode("latin-1", "replace")
        .decode("latin-1")
    )


def generate_csv_report(db: Session, user: User, months: int = 12) -> str:
    """Generate a comprehensive CSV summary + category breakdown report."""
    dash = build_dashboard_data(db, user, months=months)
    ml = build_ml_insights_data(db, user)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["FinSight AI — Personal Financial Intelligence Report (INR)"])
    writer.writerow(["Generated Date", date.today().isoformat(), "Profile", user.name])
    writer.writerow([])
    writer.writerow(["KPI Metric", "Value"])
    writer.writerow(["Net Worth", dash.kpis.net_worth])
    writer.writerow(["Liquid Available Balance", dash.kpis.available_liquid_balance])
    writer.writerow(["Monthly Income", dash.kpis.monthly_income])
    writer.writerow(["Monthly Expenses", dash.kpis.monthly_expenses])
    writer.writerow(["Monthly Net Cash Flow", dash.kpis.monthly_net_cash_flow])
    writer.writerow(["Savings Rate (%)", dash.kpis.savings_rate_pct])
    writer.writerow(["Selected ML Forecast Model", ml.selected_model])
    writer.writerow(["Predicted Next Month Expense", ml.predicted_next_month_expense])
    writer.writerow(["Model MAE", ml.mae])
    writer.writerow(["Model RMSE", ml.rmse])
    writer.writerow([])
    writer.writerow(["Category", "Monthly Spend (INR)", "Share (%)", "Budget Limit (INR)"])
    for cat in dash.category_breakdown:
        writer.writerow([cat.category, cat.amount, cat.share_pct, cat.budget_limit or ""])
    writer.writerow([])
    writer.writerow(["Month", "Income (INR)", "Expenses (INR)", "Net Cash Flow (INR)", "Savings Rate (%)"])
    for pt in dash.cash_flow:
        writer.writerow([pt.label, pt.income, pt.expenses, pt.net_cash_flow, pt.savings_rate])

    return buf.getvalue()


def generate_pdf_report(db: Session, user: User, months: int = 12) -> bytes:
    """Generate a formatted PDF financial intelligence report via fpdf2."""
    dash = build_dashboard_data(db, user, months=months)
    ml = build_ml_insights_data(db, user)
    wealth = build_wealth_summary(db, user)
    tax = build_tax_summary(db, user)
    kpis = dash.kpis

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    def line(text: str, h: float = 6) -> None:
        pdf.set_x(pdf.l_margin)
        pdf.cell(pdf.epw, h, _pdf_safe(text), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    # Header
    pdf.set_font("Helvetica", "B", 17)
    line("FinSight AI - Personal Financial Intelligence Report", h=10)
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(90, 90, 100)
    mode_label = "Student Allowance Mode" if kpis.is_student_mode else "Salaried Wealth Mode"
    line(f"Profile: {user.name}  |  Mode: {mode_label}  |  Generated: {date.today().isoformat()}")
    pdf.ln(4)

    # KPI Summary
    pdf.set_text_color(20, 20, 30)
    pdf.set_font("Helvetica", "B", 13)
    line("1. Financial Health Summary (INR)", h=8)
    pdf.set_font("Helvetica", "", 10)
    summary_rows = [
        ("Available Liquid Balance", _rs(kpis.available_liquid_balance)),
        ("Total Net Worth", _rs(kpis.net_worth)),
        ("Monthly Income / Allowance", _rs(kpis.monthly_income)),
        ("Monthly Consumption Expenses", _rs(kpis.monthly_expenses)),
        ("Monthly Net Surplus", _rs(kpis.monthly_net_cash_flow)),
        ("Savings Rate", f"{kpis.savings_rate_pct:.1f}%"),
        ("Daily Safe-to-Spend", _rs(kpis.daily_safe_spend)),
    ]
    for label, val in summary_rows:
        pdf.set_x(pdf.l_margin)
        pdf.cell(90, 7, _pdf_safe(label), border=1)
        pdf.cell(pdf.epw - 90, 7, _pdf_safe(val), border=1, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(5)

    # ML Forecast & Diagnostics
    pdf.set_font("Helvetica", "B", 13)
    line("2. AI/ML Expense Prediction & Anomaly Summary", h=8)
    pdf.set_font("Helvetica", "", 10)
    line(f"Selected Model: {ml.selected_model}  (MAE: {_rs(ml.mae)}, RMSE: {_rs(ml.rmse)})")
    line(f"Predicted Next-Month Expenditure: {_rs(ml.predicted_next_month_expense)}")
    line(f"Behavioral Persona Cluster (KMeans): {ml.behavior_clusters.current_persona_cluster}")
    line(
        f"UPI Micro-Spend Leaks: {ml.upi_micro_leaks.tx_count} small orders totaling "
        f"{_rs(ml.upi_micro_leaks.total_amount)}"
    )
    pdf.ln(4)

    # Category Breakdown
    pdf.set_font("Helvetica", "B", 13)
    line("3. Category Breakdown & Budget Limits", h=8)
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_x(pdf.l_margin)
    pdf.cell(65, 7, "Category", border=1)
    pdf.cell(45, 7, "Spent", border=1)
    pdf.cell(45, 7, "Budget Limit", border=1)
    pdf.cell(pdf.epw - 155, 7, "Share", border=1, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", "", 9)
    for cat in dash.category_breakdown[:10]:
        pdf.set_x(pdf.l_margin)
        pdf.cell(65, 6, _pdf_safe(cat.category[:28]), border=1)
        pdf.cell(45, 6, _rs(cat.amount), border=1)
        pdf.cell(45, 6, _rs(cat.budget_limit) if cat.budget_limit else "Unset", border=1)
        pdf.cell(pdf.epw - 155, 6, f"{cat.share_pct:.1f}%", border=1, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(4)

    # Top Alerts
    open_alerts = [a for a in ml.anomalies if a.status == "open"][:5]
    if open_alerts:
        pdf.set_font("Helvetica", "B", 13)
        line("4. Flagged Unusual Transactions (IsolationForest)", h=8)
        pdf.set_font("Helvetica", "", 9)
        for alert in open_alerts:
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(pdf.epw, 6, _pdf_safe(f"- [Score {alert.severity_score:.0f}] {alert.reason}"))
        pdf.ln(4)

    # Wealth & Tax Intelligence
    if wealth.total_current_value > 0 or tax.annual_gross_income > 0:
        pdf.set_font("Helvetica", "B", 13)
        line("5. Investments, XIRR & Tax Regime Summary", h=8)
        pdf.set_font("Helvetica", "", 10)
        xirr_lbl = f"{wealth.portfolio_xirr_pct:.1f}%" if wealth.portfolio_xirr_pct is not None else "N/A"
        line(
            f"Portfolio Value: {_rs(wealth.total_current_value)} (Invested: {_rs(wealth.total_invested)}, XIRR: {xirr_lbl})"
        )
        line(f"Active Monthly SIPs: {_rs(wealth.monthly_sip_commitment)}")
        line(
            f"FY {tax.financial_year} Recommended Tax Regime: {tax.recommended_regime.upper()} "
            f"(New: {_rs(tax.new_regime.total_tax)} vs Old: {_rs(tax.old_regime.total_tax)}, "
            f"Saves {_rs(tax.estimated_tax_savings)})"
        )

    return bytes(pdf.output())

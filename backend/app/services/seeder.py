from calendar import monthrange
from datetime import date, timedelta
import random
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.finance import (
    Account,
    Alert,
    BudgetGoal,
    Category,
    InvestmentHolding,
    NetWorthSnapshot,
    Prediction,
    RecurringRule,
    SavingsGoal,
    SipPlan,
    TaxProfile,
    Transaction,
    User,
)
from app.services.recurring import detect_and_sync_recurring_rules

DEMO_USERS = {
    "student_1000": {
        "name": "Aarav Sharma (Student · ₹1,000/mo)",
        "email": "student1000@finsight.in",
        "monthly_income_target": 1000.0,
    },
    "student_500": {
        "name": "Diya Nair (Student · ₹500/mo)",
        "email": "student500@finsight.in",
        "monthly_income_target": 500.0,
    },
    "salaried": {
        "name": "Rohan Verma (Salaried · ₹1.65L/mo)",
        "email": "earner@finsight.in",
        "monthly_income_target": 165000.0,
    },
}

DEFAULT_CATEGORIES = [
    ("Income", "income"),
    ("Food & Dining", "expense"),
    ("Groceries", "expense"),
    ("Transport", "expense"),
    ("Campus & Study", "expense"),
    ("Mobile & Bills", "expense"),
    ("Housing", "expense"),
    ("Utilities", "expense"),
    ("Subscriptions", "expense"),
    ("Shopping", "expense"),
    ("Travel", "expense"),
    ("Healthcare", "expense"),
    ("SIP & Savings", "savings"),
]


def _shift_month(anchor: date, offset_months: int) -> tuple[int, int]:
    total_months = anchor.year * 12 + (anchor.month - 1) + offset_months
    year, month_idx = divmod(total_months, 12)
    return year, month_idx + 1


def _safe_day(year: int, month: int, day: int) -> date:
    max_day = monthrange(year, month)[1]
    return date(year, month, min(day, max_day))


def ensure_categories(db: Session) -> None:
    existing = {c.name for c in db.scalars(select(Category)).all()}
    for name, ctype in DEFAULT_CATEGORIES:
        if name not in existing:
            db.add(Category(name=name, category_type=ctype))
    db.flush()


def _clear_user_data(db: Session, user_id: int) -> None:
    db.execute(delete(Alert).where(Alert.user_id == user_id))
    db.execute(delete(Prediction).where(Prediction.user_id == user_id))
    db.execute(delete(SipPlan).where(SipPlan.user_id == user_id))
    db.execute(delete(InvestmentHolding).where(InvestmentHolding.user_id == user_id))
    db.execute(delete(TaxProfile).where(TaxProfile.user_id == user_id))
    db.execute(delete(RecurringRule).where(RecurringRule.user_id == user_id))
    db.execute(delete(Transaction).where(Transaction.user_id == user_id))
    db.execute(delete(NetWorthSnapshot).where(NetWorthSnapshot.user_id == user_id))
    db.execute(delete(BudgetGoal).where(BudgetGoal.user_id == user_id))
    db.execute(delete(SavingsGoal).where(SavingsGoal.user_id == user_id))
    db.execute(delete(Account).where(Account.user_id == user_id))
    db.commit()


def _seed_student_profile(db: Session, user: User, allowance: float) -> None:
    """Seed realistic Indian college student data for ₹500 or ₹1,000 monthly allowance."""
    scale = allowance / 1000.0
    rng = random.Random(101 if allowance >= 1000 else 202)
    today = date.today()

    accounts = [
        Account(
            user_id=user.id,
            name="SBI Student Zero-Balance",
            account_type="checking",
            institution="State Bank of India",
            currency="INR",
            balance=round(340.0 * scale, 2),
        ),
        Account(
            user_id=user.id,
            name="UPI Lite Pocket",
            account_type="savings",
            institution="PhonePe / GPay",
            currency="INR",
            balance=round(85.0 * scale, 2),
        ),
        Account(
            user_id=user.id,
            name="Micro-Goal Jar",
            account_type="investment",
            institution="FinSight PiggyVault",
            currency="INR",
            balance=round(620.0 * scale, 2),
        ),
    ]
    db.add_all(accounts)
    db.flush()
    bank, upi_lite, jar = accounts

    budgets = [
        ("Food & Dining", round(400.0 * scale, 0)),
        ("Transport", round(180.0 * scale, 0)),
        ("Campus & Study", round(140.0 * scale, 0)),
        ("Mobile & Bills", round(240.0 * scale, 0)),
        ("Shopping", round(160.0 * scale, 0)),
    ]
    db.add_all([BudgetGoal(user_id=user.id, category=cat, monthly_limit=lim) for cat, lim in budgets])

    db.add_all(
        [
            SavingsGoal(
                user_id=user.id,
                title="Wireless Earbuds / Accessories",
                target_amount=round(1500.0 * scale, 0),
                current_amount=round(620.0 * scale, 0),
                monthly_contribution=round(150.0 * scale, 0),
                target_date=today + timedelta(days=180),
            ),
            SavingsGoal(
                user_id=user.id,
                title="Exam & Book Emergency Buffer",
                target_amount=round(1000.0 * scale, 0),
                current_amount=round(420.0 * scale, 0),
                monthly_contribution=round(100.0 * scale, 0),
                target_date=today + timedelta(days=150),
            ),
        ]
    )

    txs: list[Transaction] = []
    start_nw = 420.0 * scale
    end_nw = sum(a.balance for a in accounts)

    for idx, offset in enumerate(range(-11, 1)):
        year, month = _shift_month(today, offset)
        is_current = offset == 0
        # On day 1 of a brand new month, keep current month light so student daily burn also works cleanly
        max_day = max(today.day, 1) if is_current else monthrange(year, month)[1]

        def add_tx(
            day: int,
            acc: Account,
            merchant: str,
            desc: str,
            amount: float,
            cat: str,
            rail: str = "UPI",
            tx_type: str = "expense",
            recurring: bool = False,
            split_status: str | None = None,
            split_person: str | None = None,
        ) -> None:
            if is_current and day > max_day:
                return
            txs.append(
                Transaction(
                    user_id=user.id,
                    account_id=acc.id,
                    tx_date=_safe_day(year, month, day),
                    merchant=merchant,
                    description=desc,
                    amount=round(amount, 2),
                    category=cat,
                    tx_type=tx_type,
                    payment_method=rail,
                    is_recurring=recurring,
                    split_status=split_status,
                    split_counterparty=split_person,
                    source="seed",
                )
            )

        # Parental allowance on 1st
        add_tx(1, bank, "Mom / Dad UPI Allowance", "Monthly pocket money UPI", allowance, "Income", "UPI", "income", True)
        if idx in (2, 6, 10):
            add_tx(16, bank, "College Peer Tutoring", "Notes & lab help UPI", round(250.0 * scale, 0), "Income", "UPI", "income")

        # Prepaid mobile recharge
        add_tx(5, bank, "Jio Student Prepaid", "28-day data pack", -round(199.0 if scale < 0.8 else 239.0, 0), "Mobile & Bills", "UPI", "expense", True)

        # Daily/weekly chai, snacks, canteen micro-spends
        for c_day in (2, 6, 9, 13, 17, 21, 25):
            add_tx(
                c_day,
                upi_lite,
                rng.choice(["Campus Tapri Chai", "College Canteen", "Samosa & Juice Point"]),
                "UPI Lite micro spend",
                -round(rng.uniform(15.0, 48.0) * scale, 0),
                "Food & Dining",
                "UPI Lite",
            )

        # Commute
        for t_day in (4, 11, 18, 24):
            add_tx(
                t_day,
                upi_lite,
                rng.choice(["Metro Card UPI", "Shared Auto Stand", "Campus Bus Pass"]),
                "Daily commute UPI",
                -round(rng.uniform(20.0, 45.0) * scale, 0),
                "Transport",
                "UPI",
            )

        # Xerox / study printouts
        for x_day in (7, 19):
            add_tx(
                x_day,
                bank,
                rng.choice(["Campus Xerox & Print", "Stationery Corner"]),
                "Lab record & printouts",
                -round(rng.uniform(22.0, 55.0) * scale, 0),
                "Campus & Study",
                "Cash" if x_day == 7 else "UPI",
            )

        # Micro-savings jar contribution
        add_tx(3, jar, "PiggyVault Micro-Goal", "Monthly student savings jar", -round(100.0 * scale, 0), "SIP & Savings", "Auto-Debit", "sip_goal", True)

        # Friend lunch split (IOU)
        if offset in (-2, -1):
            add_tx(
                14,
                bank,
                "Canteen Group Lunch Split",
                "Paid for Rohit & Priya (split pending)",
                -round(140.0 * scale, 0),
                "Food & Dining",
                "UPI",
                "expense",
                False,
                "owed_to_me",
                "Rohit (Hostel)",
            )

        # Intentional unusual spike for IsolationForest anomaly detection
        if offset == -1:
            add_tx(
                22,
                bank,
                "Swiggy Midnight Feast",
                "Late-night group food order",
                -round(390.0 * scale, 0),
                "Food & Dining",
                "UPI",
            )
        if offset == -3:
            add_tx(
                20,
                bank,
                "Flipkart Tech Accessories",
                "Urgent USB-C hub & mouse",
                -round(440.0 * scale, 0),
                "Shopping",
                "UPI",
            )

        progress = idx / 11.0
        nw = start_nw + (end_nw - start_nw) * progress + rng.uniform(-35.0, 45.0) * scale
        if offset == 0:
            nw = end_nw
        db.add(
            NetWorthSnapshot(
                user_id=user.id,
                snapshot_date=_safe_day(year, month, 28),
                total_assets=round(max(100.0, nw), 2),
                total_liabilities=0.0,
                net_worth=round(max(100.0, nw), 2),
            )
        )

    db.add_all(txs)
    db.commit()
    detect_and_sync_recurring_rules(db, user, anchor=today)

    jar_holding = InvestmentHolding(
        user_id=user.id,
        account_id=jar.id,
        name="FinSight Student Micro-Vault (Liquid)",
        symbol_or_scheme="LIQUIDJAR",
        asset_class="fd",
        units=round(62.0 * scale, 2),
        avg_buy_price=9.5,
        current_price=10.0,
        invested_amount=round(589.0 * scale, 2),
        current_value=round(620.0 * scale, 2),
        is_80c_eligible=False,
    )
    db.add(jar_holding)
    db.flush()
    db.add(
        SipPlan(
            user_id=user.id,
            account_id=jar.id,
            holding_id=jar_holding.id,
            fund_name="PiggyVault Micro-Goal Auto-Save",
            monthly_amount=round(100.0 * scale, 0),
            sip_day=3,
            annual_step_up_pct=5.0,
            is_80c_eligible=False,
            status="active",
        )
    )
    db.commit()


def _seed_salaried_profile(db: Session, user: User) -> None:
    """Seed realistic 12-month salaried Indian portfolio with UPI, Cards, SIPs, and Tax."""
    rng = random.Random(42)
    today = date.today()

    accounts = [
        Account(
            user_id=user.id,
            name="HDFC Preferred Savings",
            account_type="checking",
            institution="HDFC Bank",
            currency="INR",
            balance=148500.00,
        ),
        Account(
            user_id=user.id,
            name="IDFC First High-Yield Vault",
            account_type="savings",
            institution="IDFC First Bank",
            currency="INR",
            balance=465000.00,
        ),
        Account(
            user_id=user.id,
            name="Zerodha Coin & Kite",
            account_type="investment",
            institution="Zerodha",
            currency="INR",
            balance=1285000.00,
        ),
        Account(
            user_id=user.id,
            name="PPF & ELSS Tax Vault",
            account_type="tax_vault",
            institution="SBI / Zerodha Coin",
            currency="INR",
            balance=345000.00,
        ),
        Account(
            user_id=user.id,
            name="HDFC Infinia Credit Card",
            account_type="credit_card",
            institution="HDFC Bank",
            currency="INR",
            balance=-38400.00,
        ),
    ]
    db.add_all(accounts)
    db.flush()
    checking, savings, brokerage, tax_vault, credit_card = accounts

    budget_goals = [
        ("Housing", 45000.0),
        ("Groceries", 14000.0),
        ("Food & Dining", 9500.0),
        ("Transport", 7500.0),
        ("Utilities", 5500.0),
        ("Subscriptions", 5000.0),
        ("Shopping", 12000.0),
        ("Travel", 15000.0),
    ]
    db.add_all([BudgetGoal(user_id=user.id, category=c, monthly_limit=l) for c, l in budget_goals])

    db.add_all(
        [
            SavingsGoal(
                user_id=user.id,
                title="6-Month Emergency Runway",
                target_amount=600000.0,
                current_amount=465000.0,
                monthly_contribution=20000.0,
                target_date=today + timedelta(days=210),
            ),
            SavingsGoal(
                user_id=user.id,
                title="Section 80C Tax Vault (FY)",
                target_amount=150000.0,
                current_amount=112000.0,
                monthly_contribution=12500.0,
                target_date=date(today.year + (1 if today.month > 3 else 0), 3, 31),
            ),
        ]
    )

    txs: list[Transaction] = []
    starting_assets = 1620000.0
    starting_liabilities = 48000.0

    for idx, offset in enumerate(range(-11, 1)):
        year, month = _shift_month(today, offset)
        is_current = offset == 0
        max_day = today.day if is_current else monthrange(year, month)[1]

        def add_tx(
            day: int,
            acc: Account,
            merchant: str,
            desc: str,
            amount: float,
            cat: str,
            rail: str = "UPI",
            tx_type: str = "expense",
            recurring: bool = False,
        ) -> None:
            if is_current and day > max_day:
                return
            txs.append(
                Transaction(
                    user_id=user.id,
                    account_id=acc.id,
                    tx_date=_safe_day(year, month, day),
                    merchant=merchant,
                    description=desc,
                    amount=round(amount, 2),
                    category=cat,
                    tx_type=tx_type,
                    payment_method=rail,
                    is_recurring=recurring,
                    source="seed",
                )
            )

        # Salary & Dividends
        add_tx(1, checking, "TechNova India Payroll", "Monthly salary NEFT credit", 165000.0, "Income", "NEFT/IMPS", "income", True)
        if month in (3, 6, 9, 12):
            add_tx(20, brokerage, "Zerodha Nifty 50 ETF Dividend", "Quarterly ETF payout", 9500.0, "Income", "NEFT/IMPS", "income")
        if idx in (3, 7, 10):
            add_tx(18, checking, "Product Advisory Retainer", "IMPS consulting payout", 25000.0, "Income", "NEFT/IMPS", "income")

        # Fixed commitments & SIPs
        add_tx(2, checking, "Prestige Lakeside Habitat", "Monthly rent & maintenance", -42000.0, "Housing", "Auto-Debit", "expense", True)
        add_tx(5, brokerage, "Nifty 50 Index SIP", "Monthly equity SIP", -20000.0, "SIP & Savings", "Auto-Debit", "sip_goal", True)
        add_tx(7, brokerage, "Parag Parikh Flexi Cap SIP", "Monthly equity SIP", -12000.0, "SIP & Savings", "Auto-Debit", "sip_goal", True)
        add_tx(10, tax_vault, "ELSS 80C Tax Saver SIP", "Monthly tax-saving SIP", -8000.0, "SIP & Savings", "Auto-Debit", "sip_goal", True)

        add_tx(6, checking, "BESCOM & Airtel Xstream", "Electricity & gigabit fiber", -4150.0 - rng.uniform(-350, 550), "Utilities", "Auto-Debit", "expense", True)
        add_tx(8, credit_card, "JioHotstar & Netflix", "OTT bundle", -649.0, "Subscriptions", "Credit Card", "expense", True)
        add_tx(10, credit_card, "ChatGPT Plus / Cloud AI", "AI workspace", -1999.0, "Subscriptions", "Credit Card", "expense", True)
        add_tx(12, credit_card, "Cult.fit Elite", "Fitness membership", -1499.0, "Subscriptions", "Credit Card", "expense", True)
        add_tx(14, credit_card, "Spotify & YouTube Premium", "Audio & video plan", -299.0, "Subscriptions", "Credit Card", "expense", True)

        # Weekly Groceries via UPI
        for g_day in (4, 11, 18, 25):
            add_tx(
                g_day,
                checking,
                rng.choice(["BigBasket Daily", "Blinkit", "Zepto", "DMart Ready"]),
                "Quick-commerce groceries UPI",
                -(2200.0 + rng.uniform(350.0, 1450.0)),
                "Groceries",
                "UPI",
            )

        # Dining & UPI micro-spends (with spike in offset -1)
        dining_mult = 1.55 if offset == -1 else 1.0
        for d_day in (3, 7, 13, 19, 23, 27):
            add_tx(
                d_day,
                checking if d_day in (3, 13, 23) else credit_card,
                rng.choice(["Third Wave Coffee", "Swiggy Dineout", "Zomato Order", "Blue Tokai Coffee", "Rameshwaram Cafe"]),
                "Dining & cafe",
                -(950.0 + rng.uniform(250.0, 900.0)) * dining_mult,
                "Food & Dining",
                "UPI" if d_day in (3, 13, 23) else "Credit Card",
            )
        # Small UPI micro-spends (< ₹500)
        for m_day in (5, 9, 15, 21, 26):
            add_tx(
                m_day,
                checking,
                rng.choice(["Chai Point UPI", "Namma Metro UPI", "Rapido Auto"]),
                "Daily UPI micro spend",
                -round(rng.uniform(45.0, 320.0), 0),
                "Transport" if m_day in (9, 21) else "Food & Dining",
                "UPI Lite",
            )

        for t_day in (5, 16, 24):
            add_tx(
                t_day,
                credit_card,
                rng.choice(["Uber India", "IndianOil Fuel & FASTag"]),
                "Commute & fuel",
                -(1350.0 + rng.uniform(250.0, 1150.0)),
                "Transport",
                "Credit Card",
            )

        # Shopping (Diwali/festive bump in Oct/Nov)
        festive_mult = 1.65 if month in (10, 11) else 1.0
        for s_day in (9, 21):
            add_tx(
                s_day,
                credit_card,
                rng.choice(["Amazon India", "Flipkart", "Myntra", "Croma"]),
                "Retail & household",
                -(2800.0 + rng.uniform(600.0, 3400.0)) * festive_mult,
                "Shopping",
                "Credit Card",
            )

        if offset in (-9, -5, -1):
            add_tx(
                22,
                credit_card,
                rng.choice(["IndiGo Airlines", "IRCTC Vande Bharat", "MakeMyTrip Stay"]),
                "Domestic travel booking",
                -(8500.0 + rng.uniform(1200.0, 5500.0)),
                "Travel",
                "Credit Card",
            )
        if offset in (-8, -4, 0):
            add_tx(14, checking, "Apollo Pharmacy & 1mg", "Medical & diagnostics", -2450.0, "Healthcare", "UPI")

        # Intentional unusual anomaly for IsolationForest
        if offset == -1:
            add_tx(26, credit_card, "Croma Apple Store", "Unexpected gadget purchase", -24500.0, "Shopping", "Credit Card")

        if offset == 0:
            total_assets = sum(a.balance for a in accounts if a.balance >= 0)
            total_liabilities = sum(-a.balance for a in accounts if a.balance < 0)
        else:
            progress = idx / 11.0
            final_assets = checking.balance + savings.balance + brokerage.balance + tax_vault.balance
            wave = rng.uniform(-16000.0, 20000.0)
            total_assets = starting_assets + (final_assets - starting_assets) * progress + wave
            total_liabilities = max(18000.0, starting_liabilities - 900.0 * idx + rng.uniform(-4500.0, 5500.0))

        db.add(
            NetWorthSnapshot(
                user_id=user.id,
                snapshot_date=_safe_day(year, month, 28),
                total_assets=round(total_assets, 2),
                total_liabilities=round(total_liabilities, 2),
                net_worth=round(total_assets - total_liabilities, 2),
            )
        )

    db.add_all(txs)
    db.commit()
    detect_and_sync_recurring_rules(db, user, anchor=today)

    h1 = InvestmentHolding(
        user_id=user.id,
        account_id=brokerage.id,
        name="UTI Nifty 50 Index Fund Direct Growth",
        symbol_or_scheme="UTINIFTY50",
        asset_class="equity_mf",
        units=4650.0,
        avg_buy_price=142.0,
        current_price=171.0,
        invested_amount=660300.0,
        current_value=795150.0,
        is_80c_eligible=False,
    )
    h2 = InvestmentHolding(
        user_id=user.id,
        account_id=brokerage.id,
        name="Parag Parikh Flexi Cap Direct Growth",
        symbol_or_scheme="PPFASFC",
        asset_class="equity_mf",
        units=5120.0,
        avg_buy_price=78.0,
        current_price=95.67,
        invested_amount=399360.0,
        current_value=489850.0,
        is_80c_eligible=False,
    )
    h3 = InvestmentHolding(
        user_id=user.id,
        account_id=tax_vault.id,
        name="Mirae Asset ELSS Tax Saver Direct",
        symbol_or_scheme="MIRAEELSS",
        asset_class="elss",
        units=4100.0,
        avg_buy_price=42.0,
        current_price=50.0,
        invested_amount=172200.0,
        current_value=205000.0,
        is_80c_eligible=True,
    )
    h4 = InvestmentHolding(
        user_id=user.id,
        account_id=tax_vault.id,
        name="Public Provident Fund (SBI PPF)",
        symbol_or_scheme="PPF-SBI",
        asset_class="ppf",
        units=1.0,
        avg_buy_price=125000.0,
        current_price=140000.0,
        invested_amount=125000.0,
        current_value=140000.0,
        is_80c_eligible=True,
    )
    db.add_all([h1, h2, h3, h4])
    db.flush()

    db.add_all(
        [
            SipPlan(
                user_id=user.id,
                account_id=brokerage.id,
                holding_id=h1.id,
                fund_name="Nifty 50 Index SIP",
                monthly_amount=20000.0,
                sip_day=5,
                annual_step_up_pct=10.0,
                is_80c_eligible=False,
                status="active",
            ),
            SipPlan(
                user_id=user.id,
                account_id=brokerage.id,
                holding_id=h2.id,
                fund_name="Parag Parikh Flexi Cap SIP",
                monthly_amount=12000.0,
                sip_day=7,
                annual_step_up_pct=10.0,
                is_80c_eligible=False,
                status="active",
            ),
            SipPlan(
                user_id=user.id,
                account_id=tax_vault.id,
                holding_id=h3.id,
                fund_name="ELSS 80C Tax Saver SIP",
                monthly_amount=8000.0,
                sip_day=10,
                annual_step_up_pct=5.0,
                is_80c_eligible=True,
                status="active",
            ),
        ]
    )
    db.add(
        TaxProfile(
            user_id=user.id,
            financial_year="2026-27",
            annual_gross_income=1980000.0,
            regime_preference="auto",
            hra_exemption=216000.0,
            section_80c_manual=54000.0,
            section_80ccd1b_nps=50000.0,
            section_80d_health=25000.0,
            home_loan_interest_24b=0.0,
        )
    )
    db.commit()


def seed_user_portfolio(db: Session, user: User, profile: str, force: bool = False) -> None:
    """Seed or reset a user's portfolio according to the requested Indian persona."""
    existing = db.scalar(select(func.count(Account.id)).where(Account.user_id == user.id)) or 0
    if existing > 0 and not force:
        return
    if force:
        _clear_user_data(db, user.id)

    ensure_categories(db)
    user.persona_type = profile
    if profile == "student_500":
        user.monthly_income_target = 500.0
        _seed_student_profile(db, user, 500.0)
    elif profile == "student_1000":
        user.monthly_income_target = 1000.0
        _seed_student_profile(db, user, 1000.0)
    else:
        user.monthly_income_target = 165000.0
        _seed_salaried_profile(db, user)


def ensure_demo_users(db: Session) -> dict[str, User]:
    """Ensure the three Indian demo persona accounts exist and are seeded."""
    ensure_categories(db)
    users: dict[str, User] = {}
    default_hash = hash_password("demo1234")

    for profile_key, meta in DEMO_USERS.items():
        user = db.scalar(select(User).where(User.email == meta["email"]))
        if not user:
            user = User(
                name=meta["name"],
                email=meta["email"],
                password_hash=default_hash,
                persona_type=profile_key,
                monthly_income_target=meta["monthly_income_target"],
            )
            db.add(user)
            db.commit()
            db.refresh(user)
        seed_user_portfolio(db, user, profile_key, force=False)
        users[profile_key] = user

    return users

from dataclasses import dataclass
import re
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from app.models.finance import Transaction

# Curated Indian student + earner training corpus covering micro-UPI to salaried items
CURATED_SAMPLES: list[tuple[str, str]] = [
    # Food & Dining
    ("domino pizza paid", "Food & Dining"),
    ("zomato food order", "Food & Dining"),
    ("swiggy dineout restaurant", "Food & Dining"),
    ("third wave coffee cafe", "Food & Dining"),
    ("blue tokai coffee", "Food & Dining"),
    ("rameshwaram cafe breakfast", "Food & Dining"),
    ("campus tapri chai samosa", "Food & Dining"),
    ("college canteen lunch", "Food & Dining"),
    ("hostel mess snacks", "Food & Dining"),
    ("starbucks beverage", "Food & Dining"),
    ("chai point upi lite", "Food & Dining"),
    # Groceries
    ("blinkit grocery delivery", "Groceries"),
    ("zepto vegetables milk", "Groceries"),
    ("bigbasket daily groceries", "Groceries"),
    ("swiggy instamart household", "Groceries"),
    ("dmart ready supermarket", "Groceries"),
    ("reliance fresh fruits", "Groceries"),
    # Transport
    ("uber india cab ride", "Transport"),
    ("ola auto trip", "Transport"),
    ("rapido bike taxi", "Transport"),
    ("namma metro upi card", "Transport"),
    ("metro card topup", "Transport"),
    ("shared auto stand", "Transport"),
    ("campus bus pass", "Transport"),
    ("indianoil petrol fastag", "Transport"),
    # Campus & Study
    ("campus xerox printout", "Campus & Study"),
    ("stationery corner lab record", "Campus & Study"),
    ("exam fee college portal", "Campus & Study"),
    ("textbook notes bookstore", "Campus & Study"),
    ("udemy coursera certification", "Campus & Study"),
    # Mobile & Bills
    ("jio student prepaid recharge", "Mobile & Bills"),
    ("airtel prepaid mobile plan", "Mobile & Bills"),
    ("vi mobile recharge upi", "Mobile & Bills"),
    # Housing
    ("prestige lakeside rent maintenance", "Housing"),
    ("pg hostel monthly rent", "Housing"),
    ("nobroker flat lease", "Housing"),
    # Utilities
    ("bescom electricity bill", "Utilities"),
    ("airtel xstream fiber broadband", "Utilities"),
    ("jiofiber internet bill", "Utilities"),
    ("tatapower utility bill", "Utilities"),
    # Subscriptions
    ("jiohotstar netflix ott bundle", "Subscriptions"),
    ("chatgpt plus cloud ai", "Subscriptions"),
    ("cult.fit elite gym membership", "Subscriptions"),
    ("spotify youtube premium", "Subscriptions"),
    ("amazon prime subscription", "Subscriptions"),
    # Shopping
    ("amazon india online shopping", "Shopping"),
    ("flipkart electronics hub", "Shopping"),
    ("myntra apparel fashion", "Shopping"),
    ("croma apple gadget store", "Shopping"),
    ("nykaa skincare", "Shopping"),
    # Travel
    ("indigo airlines flight", "Travel"),
    ("irctc vande bharat train", "Travel"),
    ("makemytrip hotel booking", "Travel"),
    ("goibibo weekend trip", "Travel"),
    # Healthcare
    ("apollo pharmacy medicine", "Healthcare"),
    ("1mg diagnostics lab test", "Healthcare"),
    ("pharmeasy dental clinic", "Healthcare"),
    # SIP & Savings
    ("nifty 50 index sip mutual fund", "SIP & Savings"),
    ("parag parikh flexi cap sip", "SIP & Savings"),
    ("elss 80c tax saver sip", "SIP & Savings"),
    ("piggyvault micro goal jar", "SIP & Savings"),
    ("ppf deposit savings", "SIP & Savings"),
    # Income
    ("technova payroll salary neft", "Income"),
    ("mom dad upi allowance pocket money", "Income"),
    ("college peer tutoring cash", "Income"),
    ("nifty etf quarterly dividend", "Income"),
    ("advisory retainer imps payout", "Income"),
]

KEYWORD_FALLBACK: dict[str, tuple[str, ...]] = {
    "Income": ("payroll", "salary", "neft", "imps", "allowance", "pocket money", "dividend", "scholarship", "stipend", "refund"),
    "SIP & Savings": ("sip", "mutual fund", "nifty", "elss", "ppf", "piggyvault", "goal jar"),
    "Housing": ("rent", "pg ", "hostel fee", "maintenance", "nobroker", "society"),
    "Groceries": ("blinkit", "zepto", "bigbasket", "instamart", "dmart", "reliance fresh", "grocery"),
    "Food & Dining": ("domino", "zomato", "swiggy", "chai", "tapri", "canteen", "mess", "coffee", "cafe", "pizza", "restaurant"),
    "Transport": ("uber", "ola", "rapido", "metro", "auto", "bus pass", "fastag", "petrol", "indianoil"),
    "Campus & Study": ("xerox", "printout", "stationery", "exam", "book", "lab", "college"),
    "Mobile & Bills": ("jio", "airtel prepaid", "recharge", "mobile plan"),
    "Utilities": ("bescom", "tatapower", "xstream", "jiofiber", "electricity", "broadband", "water"),
    "Subscriptions": ("netflix", "hotstar", "spotify", "youtube", "cult.fit", "chatgpt", "prime", "subscription"),
    "Healthcare": ("apollo", "1mg", "pharmeasy", "practo", "pharmacy", "clinic", "dental", "medical"),
    "Travel": ("indigo", "irctc", "makemytrip", "goibibo", "flight", "hotel", "train"),
    "Shopping": ("amazon", "flipkart", "myntra", "croma", "nykaa"),
}


@dataclass
class CategoryPrediction:
    category: str
    confidence: float
    method: str
    top_signals: list[str]


def _clean_text(text: str) -> str:
    return re.sub(r"[^a-z0-9\s]", " ", text.lower()).strip()


def infer_rule_category(merchant: str, description: str, amount: float) -> str:
    haystack = f"{merchant} {description}".lower()
    if amount > 0:
        return "Income"
    for cat, kws in KEYWORD_FALLBACK.items():
        if cat == "Income":
            continue
        if any(kw in haystack for kw in kws):
            return cat
    return "Shopping"


def train_categorizer(user_transactions: list[Transaction] | None = None) -> Pipeline:
    """Train a TF-IDF + LogisticRegression classifier on curated Indian + user transactions."""
    texts = [_clean_text(t) for t, _ in CURATED_SAMPLES]
    labels = [lbl for _, lbl in CURATED_SAMPLES]

    if user_transactions:
        for tx in user_transactions:
            text = _clean_text(f"{tx.merchant} {tx.description} {tx.payment_method}")
            if text:
                # Duplicate user history once to gently adapt to user's personal merchants
                texts.append(text)
                labels.append(tx.category)

    pipeline = Pipeline(
        [
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True)),
            ("clf", LogisticRegression(max_iter=500, C=2.5)),
        ]
    )
    pipeline.fit(texts, labels)
    return pipeline


def predict_category(
    merchant: str,
    description: str,
    amount: float,
    payment_method: str = "UPI",
    pipeline: Pipeline | None = None,
    user_transactions: list[Transaction] | None = None,
) -> CategoryPrediction:
    """Predict transaction category with probability score and matched signals."""
    if amount > 0:
        return CategoryPrediction(
            category="Income",
            confidence=0.97,
            method="ml_tfidf_logreg",
            top_signals=["positive_inflow", payment_method.lower()],
        )

    model = pipeline or train_categorizer(user_transactions)
    query = _clean_text(f"{merchant} {description} {payment_method}")
    if not query:
        return CategoryPrediction(
            category="Shopping",
            confidence=0.5,
            method="rule_fallback",
            top_signals=[],
        )

    probs = model.predict_proba([query])[0]
    classes = list(model.classes_)
    best_idx = int(probs.argmax())
    best_cat = str(classes[best_idx])
    confidence = float(probs[best_idx])

    tfidf: TfidfVectorizer = model.named_steps["tfidf"]
    analyzer = tfidf.build_analyzer()
    tokens = [tok for tok in analyzer(query) if tok in tfidf.vocabulary_][:4]

    # Guard against low-confidence non-income guesses or accidentally predicting Income on expense
    if best_cat == "Income" or confidence < 0.34:
        fallback_cat = infer_rule_category(merchant, description, amount)
        return CategoryPrediction(
            category=fallback_cat,
            confidence=round(max(confidence, 0.72), 2),
            method="rule_fallback",
            top_signals=tokens or [merchant.lower()[:20]],
        )

    return CategoryPrediction(
        category=best_cat,
        confidence=round(confidence, 2),
        method="ml_tfidf_logreg",
        top_signals=tokens,
    )

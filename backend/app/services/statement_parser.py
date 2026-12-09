from dataclasses import dataclass
import csv
from datetime import date, datetime
import hashlib
import io
import re

import pdfplumber
from pypdf import PdfReader, PdfWriter

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB

DATE_FORMATS = (
    "%Y-%m-%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%d-%m-%y",
    "%d/%m/%y",
    "%d %b %Y",
    "%d-%b-%Y",
    "%d %b %y",
    "%d-%b-%y",
    "%m/%d/%Y",
    "%Y/%m/%d",
)

BANK_SIGNATURES: list[tuple[str, tuple[str, ...]]] = [
    ("HDFC Bank", ("hdfc bank", "hdfcbank", "hdfc.com")),
    ("State Bank of India", ("state bank of india", "sbi", "onlinesbi")),
    ("ICICI Bank", ("icici bank", "icicibank")),
    ("Axis Bank", ("axis bank", "axisbank")),
    ("Kotak Mahindra", ("kotak mahindra", "kotak bank")),
    ("UPI App Export", ("google pay", "gpay", "phonepe", "paytm", "bhim", "utr")),
]

LINE_DATE_RE = re.compile(
    r"^(\d{2}[/-]\d{2}[/-]\d{2,4}|\d{4}[/-]\d{2}[/-]\d{2}|\d{1,2}[\s-][A-Za-z]{3}[\s-]\d{2,4})\s+(.+)$"
)
NOISE_LINE_RE = re.compile(
    r"^(?:page\s+\d+\s+of\s+\d+|opening\s+balance|closing\s+balance|statement\s+(?:period|summary|from)|"
    r"account\s+(?:no|number|holder)|ifsc|branch|generated\s+on|date\s+(?:narration|particulars|description))",
    re.IGNORECASE,
)
UPI_SLASH_RE = re.compile(r"UPI[/-](?:CR|DR)?[/-]?([A-Za-z0-9._\s&-]{2,40})[/-]([0-9]{8,18})?", re.IGNORECASE)
UTR_RE = re.compile(r"(?:UTR|REF(?:\s*NO)?|TXN\s*ID|IMPS|NEFT|UPI)[:/\s#-]*([A-Z0-9]{8,22})", re.IGNORECASE)
AMOUNT_TOKEN_RE = re.compile(
    r"(?:₹|Rs\.?|INR)?\s*\(\s*\d[\d,]*(?:\.\d{1,2})?\s*\)|"
    r"(?:₹|Rs\.?|INR)?\s*[-+]?\d[\d,]*\.\d{1,2}|"
    r"(?:₹|Rs\.?|INR)\s*[-+]?\d[\d,]*"
)


@dataclass
class ParsedStatementRow:
    tx_date: date
    merchant: str
    description: str
    amount: float
    payment_method: str
    explicit_category: str | None
    reference_id: str | None


class StatementParseError(ValueError):
    """Raised when a statement file cannot be decrypted or parsed."""


def parse_date(raw: str) -> date | None:
    cleaned = re.sub(r"\s+", " ", raw.strip())
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    return None


def parse_amount(raw: str) -> float | None:
    cleaned = (
        raw.strip()
        .replace("₹", "")
        .replace("Rs.", "")
        .replace("Rs", "")
        .replace("INR", "")
        .replace("$", "")
        .replace(",", "")
        .strip()
    )
    if not cleaned:
        return None
    is_dr = False
    if cleaned.lower().endswith("dr"):
        is_dr = True
        cleaned = cleaned[:-2].strip()
    elif cleaned.lower().endswith("cr"):
        cleaned = cleaned[:-2].strip()
    if cleaned.startswith("(") and cleaned.endswith(")"):
        cleaned = f"-{cleaned[1:-1]}"
    try:
        val = round(float(cleaned), 2)
        return -abs(val) if is_dr else val
    except ValueError:
        return None


def infer_payment_rail(merchant: str, description: str, explicit: str | None = None) -> str:
    if explicit and explicit.strip():
        return explicit.strip()[:32]
    text = f"{merchant} {description}".lower()
    if "upi lite" in text:
        return "UPI Lite"
    if "upi" in text or "@" in text:
        return "UPI"
    if "neft" in text or "imps" in text or "rtgs" in text or "salary" in text or "payroll" in text:
        return "NEFT/IMPS"
    if "credit" in text or "visa" in text or "mastercard" in text or "rupay" in text:
        return "Credit Card"
    if "atm" in text or "cash" in text:
        return "Cash"
    if "sip" in text or "nach" in text or "ecs" in text or "auto" in text or "mandate" in text:
        return "Auto-Debit"
    return "UPI"


def extract_reference_and_merchant(narration: str) -> tuple[str, str | None]:
    cleaned = re.sub(r"\s+", " ", narration).strip()
    ref_id: str | None = None
    utr_match = UTR_RE.search(cleaned)
    if utr_match:
        ref_id = utr_match.group(1)

    upi_match = UPI_SLASH_RE.search(cleaned)
    if upi_match:
        raw_name = upi_match.group(1).strip(" -_/")
        if not ref_id and upi_match.group(2):
            ref_id = upi_match.group(2)
        if raw_name and not raw_name.isdigit():
            return raw_name.title()[:140], ref_id

    # Fallback: take first meaningful clause before reference tokens
    merchant = re.split(r"[/|•]|(?:\s-\s)", cleaned)[0].strip()
    merchant = re.sub(r"\b(?:UPI|IMPS|NEFT|POS|ATM|ACH)\b", "", merchant, flags=re.IGNORECASE).strip(" :-_")
    return (merchant or cleaned)[:140] or "Imported Merchant", ref_id


def compute_dedup_hash(
    account_id: int,
    tx_date: date,
    amount: float,
    description: str,
    reference_id: str | None = None,
) -> str:
    norm_desc = re.sub(r"[^a-z0-9]", "", description.lower())[:64]
    norm_ref = (reference_id or "").strip().upper()
    payload = f"{account_id}|{tx_date.isoformat()}|{amount:.2f}|{norm_ref or norm_desc}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


def detect_statement_format(text_sample: str, is_pdf: bool) -> str:
    lower = text_sample.lower()
    for label, markers in BANK_SIGNATURES:
        for m in markers:
            if len(m) <= 4:
                if re.search(rf"\b{re.escape(m)}\b", lower):
                    return f"{label} ({'PDF' if is_pdf else 'CSV'})"
            elif m in lower:
                return f"{label} ({'PDF' if is_pdf else 'CSV'})"
    return "Generic PDF" if is_pdf else "Generic CSV"


def _parse_table_rows(rows: list[list[str | None]]) -> tuple[list[ParsedStatementRow], int]:
    if not rows:
        return [], 0

    header_idx = -1
    header_map: dict[str, int] = {}
    for idx, row in enumerate(rows[:10]):
        cells = [re.sub(r"\s+", " ", (c or "").strip().lower()) for c in row]
        if any("date" in c for c in cells) and any(
            k in c for c in cells for k in ("amount", "debit", "withdrawal", "credit", "deposit", "narration", "particulars", "description")
        ):
            header_idx = idx
            header_map = {c: col_i for col_i, c in enumerate(cells) if c}
            break

    if header_idx < 0:
        return [], 0

    def find_col(*candidates: str) -> int | None:
        for cand in candidates:
            for col_name, col_i in header_map.items():
                if col_name == cand or cand in col_name:
                    return col_i
        return None

    date_i = find_col("tx_date", "transaction date", "value date", "posted date", "date")
    narration_i = find_col("narration", "particulars", "description", "details", "remarks", "merchant", "payee")
    merchant_i = find_col("merchant", "payee", "name")
    amt_i = find_col("amount", "amt", "value")
    debit_i = find_col("debit", "withdrawal", "dr", "outflow")
    credit_i = find_col("credit", "deposit", "cr", "inflow")
    cat_i = find_col("category", "type")
    rail_i = find_col("payment_method", "payment_rail", "mode", "rail")

    parsed: list[ParsedStatementRow] = []
    skipped = 0

    for row in rows[header_idx + 1 :]:
        if not row or all(not (c or "").strip() for c in row):
            continue
        raw_date = (row[date_i] or "") if date_i is not None and date_i < len(row) else ""
        tx_date = parse_date(raw_date)
        if tx_date is None:
            skipped += 1
            continue

        amount: float | None = None
        if amt_i is not None and amt_i < len(row) and (row[amt_i] or "").strip():
            amount = parse_amount(row[amt_i] or "")
        elif debit_i is not None or credit_i is not None:
            cr_raw = (row[credit_i] or "") if credit_i is not None and credit_i < len(row) else ""
            dr_raw = (row[debit_i] or "") if debit_i is not None and debit_i < len(row) else ""
            cr_val = parse_amount(cr_raw) if cr_raw.strip() else 0.0
            dr_val = parse_amount(dr_raw) if dr_raw.strip() else 0.0
            if cr_val is not None and dr_val is not None and (abs(cr_val) > 0 or abs(dr_val) > 0):
                amount = round(abs(cr_val) - abs(dr_val), 2)

        if amount is None or abs(amount) < 1e-9:
            skipped += 1
            continue

        raw_desc = (row[narration_i] or "") if narration_i is not None and narration_i < len(row) else ""
        raw_merch = (row[merchant_i] or "") if merchant_i is not None and merchant_i < len(row) else ""
        clean_desc = re.sub(r"\s+", " ", raw_desc).strip()[:255]
        inferred_merch, ref_id = extract_reference_and_merchant(raw_merch or clean_desc)
        merchant = (raw_merch.strip()[:140] if raw_merch.strip() else inferred_merch)
        if not clean_desc:
            clean_desc = merchant

        explicit_rail = (row[rail_i] or "").strip() if rail_i is not None and rail_i < len(row) else None
        rail = infer_payment_rail(merchant, clean_desc, explicit_rail)
        explicit_cat = (row[cat_i] or "").strip()[:64] if cat_i is not None and cat_i < len(row) else None

        parsed.append(
            ParsedStatementRow(
                tx_date=tx_date,
                merchant=merchant,
                description=clean_desc,
                amount=amount,
                payment_method=rail,
                explicit_category=explicit_cat or None,
                reference_id=ref_id,
            )
        )

    return parsed, skipped


def parse_csv_statement(csv_text: str) -> tuple[str, list[ParsedStatementRow], int]:
    rows_iter = list(csv.reader(io.StringIO(csv_text.strip())))
    detected = detect_statement_format(csv_text[:1500], is_pdf=False)
    parsed, skipped = _parse_table_rows(rows_iter)
    return detected, parsed, skipped


def _decrypt_pdf_if_needed(raw_bytes: bytes, password: str | None) -> bytes:
    try:
        reader = PdfReader(io.BytesIO(raw_bytes))
    except Exception as exc:
        raise StatementParseError("Invalid or corrupted PDF file.") from exc

    if not reader.is_encrypted:
        return raw_bytes

    if not password:
        raise StatementParseError("This PDF statement is password-protected. Enter the PDF password to unlock it.")

    try:
        status = reader.decrypt(password)
    except Exception as exc:
        raise StatementParseError("Failed to decrypt PDF statement.") from exc

    if status == 0:
        raise StatementParseError("Incorrect PDF password.")

    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def _stitch_multiline_blocks(full_text: str) -> list[tuple[date, str]]:
    """Merge wrapped continuation lines (long UPI narrations/UTRs) onto their parent dated row."""
    blocks: list[tuple[date, str]] = []
    for raw_line in full_text.splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip()
        if not line or NOISE_LINE_RE.match(line):
            continue
        m = LINE_DATE_RE.match(line)
        if m:
            tx_date = parse_date(m.group(1))
            if tx_date is not None:
                blocks.append((tx_date, m.group(2).strip()))
                continue
        if blocks:
            # Append wrapped narration / UTR / trailing amount line (cap at 360 chars to avoid page footers)
            prev_date, prev_text = blocks[-1]
            if len(prev_text) < 360:
                blocks[-1] = (prev_date, f"{prev_text} {line}".strip())
    return blocks


def _parse_pdf_text_lines(full_text: str) -> tuple[list[ParsedStatementRow], int]:
    parsed: list[ParsedStatementRow] = []
    skipped = 0
    prev_balance: float | None = None

    for tx_date, rest in _stitch_multiline_blocks(full_text):
        lower_rest = rest.lower()
        amt_matches = list(AMOUNT_TOKEN_RE.finditer(rest))
        if re.search(r"\b(?:opening\s+balance|brought\s+forward|b/f)\b", lower_rest):
            if amt_matches:
                ob = parse_amount(amt_matches[-1].group(0))
                if ob is not None:
                    prev_balance = ob
            continue
        if re.search(r"\b(?:closing\s+balance|carried\s+forward|c/f)\b", lower_rest):
            continue
        if not amt_matches:
            skipped += 1
            continue

        # If 2+ trailing numbers exist (tx amount + closing balance), pick second-to-last & track balance
        running_bal: float | None = None
        if len(amt_matches) >= 2:
            chosen_match = amt_matches[-2]
            running_bal = parse_amount(amt_matches[-1].group(0))
        else:
            chosen_match = amt_matches[-1]

        val = parse_amount(chosen_match.group(0))
        if val is None or abs(val) < 1e-9:
            skipped += 1
            continue

        explicit_dr = any(k in lower_rest for k in (" dr", "debit", "withdrawal", "paid to", "sent to"))
        explicit_cr = any(k in lower_rest for k in (" cr", "credit", "deposit", "salary", "received from", "refund"))

        if val > 0 and explicit_dr:
            val = -abs(val)
        elif val > 0 and explicit_cr:
            val = abs(val)
        elif val > 0 and prev_balance is not None and running_bal is not None:
            # Running-balance delta check resolves debit vs credit cleanly
            if abs((prev_balance - val) - running_bal) < 1.0:
                val = -abs(val)
            elif abs((prev_balance + val) - running_bal) < 1.0:
                val = abs(val)
            elif "upi" in lower_rest:
                val = -abs(val)
        elif val > 0 and "upi" in lower_rest:
            val = -abs(val)

        if running_bal is not None:
            prev_balance = running_bal

        narration = rest[: chosen_match.start()].strip(" -|")
        merchant, ref_id = extract_reference_and_merchant(narration)
        if not ref_id:
            # Check full stitched block in case UTR appeared after amount or on wrapped line
            utr_full = UTR_RE.search(rest)
            if utr_full:
                ref_id = utr_full.group(1)
        rail = infer_payment_rail(merchant, narration)
        parsed.append(
            ParsedStatementRow(
                tx_date=tx_date,
                merchant=merchant,
                description=narration[:255] or merchant,
                amount=round(val, 2),
                payment_method=rail,
                explicit_category=None,
                reference_id=ref_id,
            )
        )
    return parsed, skipped


def parse_pdf_statement(raw_bytes: bytes, password: str | None = None) -> tuple[str, list[ParsedStatementRow], int]:
    decrypted = _decrypt_pdf_if_needed(raw_bytes, password)
    table_rows: list[list[str | None]] = []
    text_table_rows: list[list[str | None]] = []
    text_chunks: list[str] = []

    with pdfplumber.open(io.BytesIO(decrypted)) as pdf:
        for page in pdf.pages:
            txt = page.extract_text() or ""
            if txt:
                text_chunks.append(txt)
            extracted = page.extract_tables() or []
            for table in extracted:
                table_rows.extend(table)
            if not extracted:
                for table in page.extract_tables(
                    table_settings={
                        "vertical_strategy": "text",
                        "horizontal_strategy": "text",
                        "snap_tolerance": 4,
                    }
                ) or []:
                    text_table_rows.extend(table)

    full_text = "\n".join(text_chunks)
    detected = detect_statement_format(full_text[:2000], is_pdf=True)

    parsed_from_tables, skipped_tables = _parse_table_rows(table_rows)
    if parsed_from_tables:
        return detected, parsed_from_tables, skipped_tables

    parsed_from_text_tables, skipped_text_tables = _parse_table_rows(text_table_rows)
    if parsed_from_text_tables:
        return detected, parsed_from_text_tables, skipped_text_tables

    parsed_lines, skipped_lines = _parse_pdf_text_lines(full_text)
    return detected, parsed_lines, skipped_lines

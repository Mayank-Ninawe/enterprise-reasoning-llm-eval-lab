import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

_CURRENCY_CODES = {
    "AUD", "CAD", "CHF", "CNY", "EUR", "GBP", "INR", "JPY", "NZD", "USD",
}


def normalize_text(value: str) -> str:
    value = unicodedata.normalize("NFKC", value)
    return re.sub(r"[ \t]+", " ", value).strip()


def parse_date(value: str) -> tuple[date | None, bool]:
    candidate = normalize_text(value)
    for pattern in ("%Y-%m-%d", "%Y/%m/%d", "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(candidate, pattern).date(), False
        except ValueError:
            continue
    for separator in ("/", "-"):
        if separator in candidate:
            parts = candidate.split(separator)
            if (
                len(parts) == 3
                and parts[0].isdigit()
                and parts[1].isdigit()
                and parts[2].isdigit()
                and len(parts[2]) in {2, 4}
                and int(parts[0]) <= 12
                and int(parts[1]) <= 12
            ):
                return None, True
    for pattern in (
        "%d/%m/%Y",
        "%m/%d/%Y",
        "%d/%m/%y",
        "%m/%d/%y",
        "%d-%m-%Y",
        "%m-%d-%Y",
        "%d-%m-%y",
        "%m-%d-%y",
    ):
        try:
            parsed = datetime.strptime(candidate, pattern).date()
        except ValueError:
            continue
        return parsed, False
    return None, False


def normalize_currency(value: str) -> str | None:
    code = normalize_text(value).upper()
    symbol_codes = {"€": "EUR", "£": "GBP", "₹": "INR"}
    if code in symbol_codes:
        return symbol_codes[code]
    return code if code in _CURRENCY_CODES else None


def parse_decimal(value: str) -> Decimal | None:
    candidate = normalize_text(value).replace(",", "").replace(" ", "")
    candidate = candidate.replace("(", "-").replace(")", "")
    if candidate.startswith((".", "-.")):
        candidate = candidate.replace(".", "0.", 1) if candidate.startswith(".") else "-0" + candidate[1:]
    try:
        amount = Decimal(candidate)
    except InvalidOperation:
        return None
    if not amount.is_finite() or amount.adjusted() > 12:
        return None
    return amount.quantize(Decimal("0.01"))

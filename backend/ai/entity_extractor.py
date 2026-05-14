from __future__ import annotations

import re
from typing import Any

from .alias_catalog import ACCOUNT_ALIASES
from .entity_matcher import fuzzy_match_many, fuzzy_match_name
from .text_normalizer import normalize_text

try:
    from rapidfuzz import fuzz, process
except Exception:  # pragma: no cover
    fuzz = None
    process = None


DATE_HINT_KEYWORDS = {
    "today": ["امروز"],
    "yesterday": ["دیروز"],
    "this_month": ["این ماه"],
    "last_month": ["ماه قبل", "ماه گذشته"],
    "this_year": ["امسال"],
}


def fuzzy_match_alias(query: str, aliases: list[str] | tuple[str, ...], threshold: int = 85) -> dict[str, Any] | None:
    alias_list = [alias for alias in aliases if alias]
    if not query or not alias_list:
        return None

    exact = fuzzy_match_name(query, alias_list, min_score=threshold)
    if exact:
        return {"alias": exact, "score": 100}

    if process is not None and fuzz is not None:
        match = process.extractOne(query, alias_list, scorer=fuzz.WRatio)
        if match and match[1] >= threshold:
            return {"alias": match[0], "score": float(match[1])}

    matches = fuzzy_match_many(query, alias_list, limit=1, min_score=threshold)
    if not matches:
        return None
    return {"alias": matches[0], "score": threshold}


def fuzzy_match_entity(query: str, choices: list[str] | tuple[str, ...], threshold: int = 85) -> str | None:
    return fuzzy_match_name(query, choices, min_score=threshold)


def extract_amount(normalized_text: str) -> int | None:
    match = re.search(r"(\d+)", normalized_text)
    if not match:
        return None
    return int(match.group(1))


def extract_quantity_and_rate(normalized_text: str) -> tuple[int | None, int | None]:
    quantity_match = re.search(r"(\d+)\s+(عدد|دانه|تا)\b", normalized_text)
    rate_match = re.search(r"(دانه|فی|هر)\s+(\d+)", normalized_text)
    quantity = int(quantity_match.group(1)) if quantity_match else None
    rate = int(rate_match.group(2)) if rate_match else None
    return quantity, rate


def extract_date_hint(normalized_text: str) -> str | None:
    for code, phrases in DATE_HINT_KEYWORDS.items():
        if any(phrase in normalized_text for phrase in phrases):
            return code
    return None


def extract_account_candidates(normalized_text: str) -> list[str]:
    found: list[str] = []
    for aliases in ACCOUNT_ALIASES.values():
        for alias in aliases:
            if alias.lower() in normalized_text.lower():
                found.append(alias)
    return found


def extract_named_candidate(normalized_text: str, keyword: str) -> str:
    match = re.search(rf"{keyword}\s+([^\s]+)", normalized_text)
    return match.group(1).strip() if match else ""


def detect_action_class(normalized_text: str) -> str:
    if any(word in normalized_text for word in ["انتقال", "حواله", "جابجایی"]):
        return "transfer"

    if any(word in normalized_text for word in ["دریافت", "رسید", "وصول"]):
        return "receive_payment"

    if ("فاکتور" in normalized_text or "invoice" in normalized_text.lower()) and "باز" in normalized_text:
        return "read_open_invoices"

    if ("فاکتور" in normalized_text or "invoice" in normalized_text.lower()) and any(
        word in normalized_text for word in ["بساز", "ثبت کن", "ایجاد کن", "بزن"]
    ) and not any(word in normalized_text for word in ["باز", "پرداخت نشده", "لیست", "نشان بده"]):
        return "create_invoice"

    return ""


def extract_basic_entities(text: str) -> dict[str, Any]:
    normalized_data = normalize_text(text)
    normalized_text = normalized_data["normalized"]
    tokens = normalized_data["tokens"]
    amount = extract_amount(normalized_text)
    quantity, rate = extract_quantity_and_rate(normalized_text)
    date_hint = extract_date_hint(normalized_text)

    customer_candidate = ""
    if "از " in normalized_text:
        customer_candidate = extract_named_candidate(normalized_text, "از")
    if not customer_candidate and "برای " in normalized_text:
        customer_candidate = extract_named_candidate(normalized_text, "برای")
    if not customer_candidate and "نام " in normalized_text:
        customer_candidate = extract_named_candidate(normalized_text, "نام")

    item_candidate = ""
    for phrase in ["مودم", "روتر", "کابل شبکه", "کابل"]:
        if phrase in normalized_text:
            item_candidate = phrase
            break

    wants_count = any(phrase in normalized_text for phrase in ["چند تا است", "چند تا", "تعداد"])
    wants_list = any(phrase in normalized_text for phrase in ["نشان بده", "نشون بده", "لیست", "بده", "بیار"])

    account_candidates = extract_account_candidates(normalized_text)
    from_account = "صندوق" if "صندوق" in normalized_text else ("بانک" if normalized_text.strip().startswith("بانک") else "")
    to_account = "بانک" if "بانک" in normalized_text and from_account != "بانک" else ""

    return {
        "normalized": normalized_text,
        "tokens": tokens,
        "amount": amount,
        "date_hint": date_hint,
        "customer_name_candidate": customer_candidate,
        "vendor_name_candidate": "",
        "account_name_candidates": account_candidates,
        "from_account_candidate": from_account,
        "to_account_candidate": to_account,
        "item_name_candidate": item_candidate,
        "product_name_candidate": item_candidate,
        "quantity": quantity,
        "rate": rate,
        "wants_count": wants_count,
        "wants_list": wants_list,
        "action_class": detect_action_class(normalized_text),
    }


def find_close_entity_matches(query: str, choices: list[str] | tuple[str, ...], limit: int = 5, threshold: int = 80) -> list[str]:
    return fuzzy_match_many(query, choices, limit=limit, min_score=threshold)

from __future__ import annotations

from typing import Any

from .read_only_training_catalog import (
    BLOCKED_WRITE_EXAMPLES,
    EXCEL_READ_TOOLS,
    GREETING_EXAMPLES,
    OUT_OF_SCOPE_EXAMPLES,
    QUICKBOOKS_READ_TOOLS,
    READ_ONLY_TOOL_CATALOG,
)

try:
    from rapidfuzz import fuzz, process
except Exception:  # pragma: no cover
    fuzz = None
    process = None


GREETING_KEYWORDS = {
    "سلام",
    "خوبی",
    "چطوری",
    "درود",
    "صبح بخیر",
    "روز بخیر",
    "شب بخیر",
    "هی",
    "مرسی",
    "ممنون",
    "تشکر",
    "خداحافظ",
    "خدا حافظ",
    "بای",
}

QUICKBOOKS_SIGNAL_WORDS = {
    "quickbooks",
    "مشتری",
    "فروشنده",
    "حساب",
    "فاکتور",
    "بیل",
    "بل",
    "سود",
    "زیان",
    "ترازنامه",
    "گزارش",
    "کالا",
    "آیتم",
    "انبار",
    "موجودی",
    "دفتر کل",
}

EXCEL_SIGNAL_WORDS = {
    "excel",
    "اکسل",
    "pdf",
    "پی دی اف",
    "پیدیف",
    "جدول",
    "شیت",
    "summary",
    "pivot",
    "chart",
    "چارت",
    "نمودار",
    "فایل خروجی",
    "خروجی",
}

WRITE_VERBS = {
    "بساز",
    "بسازه",
    "بسازید",
    "ثبت کن",
    "ثبت شود",
    "ثبت شد",
    "ایجاد کن",
    "اضافه کن",
    "تغییر بده",
    "ویرایش کن",
    "حذف کن",
    "کم کن",
    "زیاد کن",
    "انتقال بده",
    "حواله",
    "جابجایی",
    "بزن",
    "وصول",
    "دریافت شد",
    "رسید شد",
    "پرداخت کن",
}

UNCLEAR_MARKERS = {
    "همونو",
    "اونو",
    "اونارو",
    "اینو",
    "یه چیزی",
    "همین",
    "قبلی",
    "همان",
    "گزارشش",
}


def _best_score(query: str, phrases: list[str]) -> tuple[float, str]:
    query = str(query or "").strip().lower()
    clean_phrases = [phrase for phrase in phrases if phrase]
    if not query or not clean_phrases:
        return 0.0, ""
    if process is None or fuzz is None:
        for phrase in clean_phrases:
            if phrase.lower() in query or query in phrase.lower():
                return 1.0, phrase
        return 0.0, ""

    match = process.extractOne(query, clean_phrases, scorer=fuzz.WRatio)
    if not match:
        return 0.0, ""
    return float(match[1]) / 100.0, str(match[0])


def _contains_any(text: str, phrases: set[str] | list[str]) -> bool:
    lowered = text.lower()
    return any(phrase.lower() in lowered for phrase in phrases)


def _has_write_signal(text: str) -> bool:
    return _contains_any(text, WRITE_VERBS)


def detect_blocked_write_intent(normalized_text: str) -> dict[str, Any] | None:
    text = normalized_text.lower()

    if (
        ("انتقال" in text or "transfer" in text or "جابجایی" in text)
        and _contains_any(text, {"لیست", "نشان", "های", "ها", "سوابق", "report"})
        and not any(char.isdigit() for char in text)
        and not ("از " in text and " به " in text)
    ):
        return None

    if "فاکتور" in text and _contains_any(text, {"بساز", "ثبت کن", "بزن", "ایجاد کن"}):
        return {"tool_hint": "quickbooks_create_invoice", "confidence": 0.97, "reason": "invoice_write_rule"}

    if _contains_any(text, {"رسید شد", "دریافت شد", "وصول شد", "رسید مشتری", "دریافتی"}) and ("احمد" in text or "مشتری" in text or any(char.isdigit() for char in text)):
        return {"tool_hint": "quickbooks_receive_payment", "confidence": 0.97, "reason": "receive_payment_rule"}

    if ("انتقال" in text or "حواله" in text or "جابجایی" in text or ("از " in text and " به " in text and "بزن" in text)) and _contains_any(text, {"صندوق", "بانک", "حساب"}):
        return {"tool_hint": "quickbooks_transfer_between_accounts", "confidence": 0.97, "reason": "transfer_rule"}

    if "حساب" in text and _contains_any(text, {"بساز", "ایجاد کن", "اضافه کن", "جدید"}):
        return {"tool_hint": "quickbooks_create_account", "confidence": 0.96, "reason": "create_account_rule"}

    if "مشتری" in text and _contains_any(text, {"بساز", "ایجاد کن", "اضافه کن", "جدید", "ثبت کن"}):
        return {"tool_hint": "quickbooks_create_customer", "confidence": 0.96, "reason": "create_customer_rule"}

    if ("موجودی" in text or "انبار" in text) and _contains_any(text, {"کم کن", "زیاد کن", "تعدیل", "اصلاح"}):
        return {"tool_hint": "quickbooks_adjust_inventory", "confidence": 0.95, "reason": "inventory_adjust_rule"}

    if not _has_write_signal(text):
        return None

    for tool_name, examples in BLOCKED_WRITE_EXAMPLES.items():
        score, matched = _best_score(text, examples)
        if score >= 0.90:
            return {"tool_hint": tool_name, "confidence": round(score, 4), "reason": f"blocked_fuzzy:{matched}"}

    if _contains_any(text, {"مشتری", "فروشنده", "حساب", "فاکتور", "موجودی", "صندوق", "بانک", "رسید", "پرداخت"}):
        return {"tool_hint": "write_request_blocked", "confidence": 0.86, "reason": "generic_write_pattern"}

    return None


def classify_message_type(message: str, normalized: dict[str, Any]) -> dict[str, Any]:
    original_text = str(message or "").strip()
    text = normalized.get("normalized", "").strip()

    if normalized.get("is_invalid_encoding"):
        return {
            "message_type": "invalid_encoding",
            "confidence": 0.99,
            "tool_hint": "unknown",
            "reason": "question_mark_ratio",
        }

    if _contains_any(text, GREETING_KEYWORDS):
        return {
            "message_type": "greeting",
            "confidence": 0.95,
            "tool_hint": "general_chat",
            "reason": "greeting_keyword",
        }

    greeting_score, greeting_match = _best_score(text, GREETING_EXAMPLES)
    if len(text) <= 18 and greeting_score >= 0.86:
        return {
            "message_type": "greeting",
            "confidence": round(greeting_score, 4),
            "tool_hint": "general_chat",
            "reason": f"greeting_fuzzy:{greeting_match}",
        }

    blocked = detect_blocked_write_intent(text)
    if blocked:
        return {
            "message_type": "blocked_write_command",
            "confidence": blocked["confidence"],
            "tool_hint": blocked["tool_hint"],
            "reason": blocked["reason"],
        }

    if _contains_any(text, UNCLEAR_MARKERS):
        return {
            "message_type": "unclear",
            "confidence": 0.8,
            "tool_hint": "unknown",
            "reason": "unclear_marker",
        }

    best_read_tool = "unknown"
    best_read_score = 0.0
    for tool_name, config in READ_ONLY_TOOL_CATALOG.items():
        score, _ = _best_score(text, config["aliases"])
        if score > best_read_score:
            best_read_score = score
            best_read_tool = tool_name

    has_qb_signal = _contains_any(text, QUICKBOOKS_SIGNAL_WORDS)
    has_excel_signal = _contains_any(text, EXCEL_SIGNAL_WORDS)

    out_score, out_match = _best_score(text, OUT_OF_SCOPE_EXAMPLES)
    if out_score >= 0.82 and not has_qb_signal and not has_excel_signal and best_read_score < 0.55:
        return {
            "message_type": "out_of_scope",
            "confidence": round(out_score, 4),
            "tool_hint": "out_of_scope",
            "reason": f"out_of_scope:{out_match}",
        }

    if best_read_tool in QUICKBOOKS_READ_TOOLS and (best_read_score >= 0.68 or has_qb_signal):
        return {
            "message_type": "quickbooks_read_command",
            "confidence": round(max(best_read_score, 0.76 if has_qb_signal else 0.0), 4),
            "tool_hint": best_read_tool,
            "reason": "quickbooks_read_detected",
        }

    if best_read_tool in EXCEL_READ_TOOLS and (best_read_score >= 0.68 or has_excel_signal):
        return {
            "message_type": "excel_read_or_export_command",
            "confidence": round(max(best_read_score, 0.76 if has_excel_signal else 0.0), 4),
            "tool_hint": best_read_tool,
            "reason": "excel_read_detected",
        }

    if has_qb_signal or has_excel_signal:
        return {
            "message_type": "unclear",
            "confidence": 0.55,
            "tool_hint": "unknown",
            "reason": "domain_signal_but_low_confidence",
        }

    if original_text:
        return {
            "message_type": "out_of_scope",
            "confidence": 0.7,
            "tool_hint": "out_of_scope",
            "reason": "no_finance_excel_signal",
        }

    return {
        "message_type": "unclear",
        "confidence": 0.5,
        "tool_hint": "unknown",
        "reason": "low_confidence_default",
    }

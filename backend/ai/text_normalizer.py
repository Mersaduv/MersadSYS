from __future__ import annotations

import re
import unicodedata
from typing import Any


try:
    from hazm import Normalizer as HazmNormalizer
except ImportError:  # pragma: no cover - optional dependency
    HazmNormalizer = None


PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
CHAR_REPLACEMENTS = str.maketrans(
    {
        "ي": "ی",
        "ى": "ی",
        "ك": "ک",
        "ة": "ه",
        "ۀ": "ه",
        "ؤ": "و",
        "إ": "ا",
        "أ": "ا",
        "ٱ": "ا",
        "\u200c": " ",
    }
)

PHRASE_REPLACEMENTS = {
    "مشتریا": "مشتری ها",
    "مشتریپ": "مشتری",
    "فروشده": "فروشنده",
    "فاکتورا": "فاکتور ها",
    "فاکتورای": "فاکتور های",
    "فاکتورای بازو": "فاکتور های باز",
    "حسابا": "حساب ها",
    "نشون بده": "نشان بده",
    "نشونشون بده": "نشان شان بده",
    "چندتاس": "چند تا است",
    "همونو": "همان را",
    "اونارو": "آن ها را",
    "اکسل": "excel",
    "اکسلو": "excel",
    "اکسلو": "excel",
    "اکشل": "excel",
    "اکشیل": "excel",
    "کویک بوک": "quickbooks",
    "کویکبوک": "quickbooks",
    "کیوک بوک": "quickbooks",
    "کیوکبوک": "quickbooks",
    "بل": "بیل",
    "انوایس": "فاکتور",
    "وندور": "فروشنده",
    "کسٹمر": "مشتری",
    "سودو": "سود",
    "شود و زیان": "سود و زیان",
    "ماخ": "ماه",
    "پی دی اف کو": "pdf کن",
    "پیدیف": "pdf",
    "پی دی اف": "pdf",
    "پی‌دی‌اف": "pdf",
    "pdf کو": "pdf کن",
}

DATE_HINTS = {
    "امروز": "today",
    "دیروز": "yesterday",
    "این ماه": "this_month",
    "ماه قبل": "last_month",
    "ماه گذشته": "last_month",
    "امسال": "this_year",
}


def remove_diacritics(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    return "".join(char for char in normalized if not unicodedata.combining(char))


def normalize_amount_phrases(text: str) -> str:
    normalized = text
    patterns = [
        (r"(\d+)\s*هزار", 1_000),
        (r"(\d+)\s*میلیون", 1_000_000),
    ]
    for pattern, multiplier in patterns:
        def replacer(match: re.Match[str]) -> str:
            return str(int(match.group(1)) * multiplier)
        normalized = re.sub(pattern, replacer, normalized)
    return normalized


def detect_language_hint(text: str) -> str:
    has_persian = bool(re.search(r"[\u0600-\u06FF]", text))
    has_latin = bool(re.search(r"[A-Za-z]", text))
    has_af_hint = any(word in text for word in ["کمپنی", "کسٹمر", "بیل", "افغانی"])
    if has_persian and has_latin:
        return "mixed"
    if has_persian and has_af_hint:
        return "fa_af"
    if has_persian:
        return "fa"
    return "unknown"


def simple_tokenize(text: str) -> list[str]:
    return [token for token in re.split(r"[\s,،;:!?\-_/]+", text) if token]


def question_mark_ratio(text: str) -> float:
    if not text:
        return 0.0
    question_count = text.count("?")
    return question_count / max(len(text), 1)


def normalize_text(text: str) -> dict[str, Any]:
    original = str(text or "")
    working = original.translate(PERSIAN_DIGITS).translate(CHAR_REPLACEMENTS)
    working = remove_diacritics(working)

    if HazmNormalizer is not None:
        try:
            working = HazmNormalizer().normalize(working)
        except Exception:
            pass

    working = normalize_amount_phrases(working)
    for source, target in PHRASE_REPLACEMENTS.items():
        working = re.sub(re.escape(source), target, working, flags=re.IGNORECASE)

    working = re.sub(r"\s+", " ", working).strip()
    tokens = simple_tokenize(working)
    date_hints = [code for label, code in DATE_HINTS.items() if label in working]
    q_ratio = question_mark_ratio(working)

    return {
        "original": original,
        "normalized": working,
        "tokens": tokens,
        "numbers_normalized": working,
        "detected_language_hint": detect_language_hint(working),
        "date_hints": date_hints,
        "question_mark_ratio": q_ratio,
        "is_invalid_encoding": q_ratio > 0.40,
    }

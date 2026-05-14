from __future__ import annotations

from typing import Iterable, Optional

try:
    from rapidfuzz import fuzz, process
except ImportError:  # pragma: no cover - fallback for environments without rapidfuzz
    fuzz = None
    process = None


PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
ARABIC_VARIANTS = str.maketrans({"ك": "ک", "ي": "ی"})


def normalize_name(value: str) -> str:
    return value.translate(PERSIAN_DIGITS).translate(ARABIC_VARIANTS).strip().lower()


def fuzzy_match_name(query: str, choices: Iterable[str], min_score: int = 85) -> Optional[str]:
    choices = [choice for choice in choices if choice]
    if not query or not choices:
        return None

    normalized_query = normalize_name(query)
    normalized_choices = {choice: normalize_name(choice) for choice in choices}

    for original, normalized in normalized_choices.items():
        if normalized == normalized_query:
            return original

    if process is None or fuzz is None:
        return None

    match = process.extractOne(
        normalized_query,
        {original: normalized for original, normalized in normalized_choices.items()},
        scorer=fuzz.WRatio,
    )
    if not match:
        return None

    matched_value, score, _ = match
    if score < min_score:
        return None

    return matched_value


def fuzzy_match_many(query: str, choices: Iterable[str], limit: int = 5, min_score: int = 70) -> list[str]:
    choices = [choice for choice in choices if choice]
    if not query or not choices or process is None or fuzz is None:
        return []

    normalized_query = normalize_name(query)
    normalized_choices = {original: normalize_name(original) for original in choices}
    matches = process.extract(
        normalized_query,
        {original: normalized for original, normalized in normalized_choices.items()},
        scorer=fuzz.WRatio,
        limit=limit,
    )

    return [matched_value for matched_value, score, _ in matches if score >= min_score]


def build_ambiguity_message(entity_label: str, options: Iterable[str]) -> str:
    visible_options = [option for option in options if option][:5]
    if not visible_options:
        return f"نام {entity_label} مشخص نیست. لطفاً نام دقیق‌تری بفرستید."

    options_text = "، ".join(visible_options)
    return f"برای {entity_label} چند گزینه پیدا شد: {options_text}. لطفاً یکی را دقیق‌تر بفرستید."

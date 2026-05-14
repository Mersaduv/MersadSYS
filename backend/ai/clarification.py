from __future__ import annotations

from typing import Any


FIELD_LABELS = {
    "amount": "مبلغ",
    "customer": "نام مشتری",
    "customer_name": "نام مشتری",
    "item_name": "نام کالا",
    "item": "نام کالا",
    "quantity": "تعداد",
    "rate": "قیمت",
    "from_account": "حساب مبدا",
    "to_account": "حساب مقصد",
}


def build_clarification(
    route_result: dict[str, Any] | None,
    missing_fields: list[str] | None = None,
    ambiguous_entities: list[str] | None = None,
) -> dict[str, Any]:
    route_result = route_result or {}
    tool = str(route_result.get("tool", "unknown"))
    args = route_result.get("args", {}) if isinstance(route_result.get("args"), dict) else {}
    missing_fields = missing_fields or []
    ambiguous_entities = ambiguous_entities or []

    message = route_result.get("clarification_question") or ""
    if not message:
        if tool == "quickbooks_create_invoice":
            message = "برای ساخت فاکتور، نام کالا، تعداد و قیمت را هم بفرستید."
        elif tool == "quickbooks_receive_payment":
            customer = args.get("customer")
            if customer and "amount" in missing_fields:
                message = f"مبلغ دریافت‌شده از {customer} چقدر است؟"
            else:
                message = "برای ثبت دریافت پول، نام مشتری و مبلغ را مشخص کنید."
        elif tool == "quickbooks_transfer_between_accounts":
            message = "مبلغ انتقال و حساب مقصد را مشخص کنید."
        elif tool == "quickbooks_create_customer":
            message = "برای ساخت مشتری، نام مشتری را بفرستید."
        elif ambiguous_entities:
            message = "بین نام‌های نزدیک چند گزینه پیدا شد. لطفاً نام دقیق‌تر را بفرستید."
        elif missing_fields:
            labels = [FIELD_LABELS.get(field, field) for field in missing_fields]
            message = f"برای ادامه، این موارد را هم بفرستید: {', '.join(labels)}."
        else:
            message = "لطفاً سؤال را واضح‌تر بپرسید."

    clarification_result = {
        "type": "clarification_required",
        "message": message,
        "missing_fields": missing_fields,
    }
    if ambiguous_entities:
        clarification_result["ambiguous_entities"] = ambiguous_entities

    return {
        "tool": tool,
        "args": args,
        "confidence": route_result.get("confidence", 0.0),
        "source": route_result.get("source", "clarification"),
        "requires_confirmation": False,
        "needs_clarification": True,
        "clarification_question": message,
        "clarification_result": clarification_result,
    }

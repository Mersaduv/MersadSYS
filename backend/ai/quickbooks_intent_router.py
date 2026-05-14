from __future__ import annotations

import re
from typing import Any


PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def normalize_text(text: str) -> str:
    normalized = text.translate(PERSIAN_DIGITS).replace(",", " ").replace("،", " ")
    return " ".join(normalized.strip().lower().split())


def extract_first_number(text: str) -> int | None:
    normalized = normalize_text(text)
    match = re.search(r"\d+", normalized)
    if not match:
        return None
    value = int(match.group(0))
    if "هزار" in text:
        return value * 1000
    return value


def extract_person_after_keyword(text: str, keyword: str) -> str:
    match = re.search(rf"{keyword}\s+([^\s]+)", text)
    return match.group(1).strip() if match else ""


def build_result(
    tool: str,
    args: dict[str, Any],
    confidence: float,
    source: str = "rule",
    requires_confirmation: bool = False,
    needs_clarification: bool = False,
    clarification_question: str = "",
) -> dict[str, Any]:
    return {
        "tool": tool,
        "args": args,
        "confidence": confidence,
        "source": source,
        "requires_confirmation": requires_confirmation,
        "needs_clarification": needs_clarification,
        "clarification_question": clarification_question,
    }


def clarification(message: str, missing_fields: list[str], tool: str = "unknown", args: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "tool": tool,
        "args": args or {},
        "confidence": 0.4,
        "source": "rule",
        "requires_confirmation": False,
        "needs_clarification": True,
        "clarification_question": message,
        "clarification_result": {
            "type": "clarification_required",
            "message": message,
            "missing_fields": missing_fields,
        },
    }


def build_workflow_from_message(user_message: str) -> dict[str, Any] | None:
    steps: list[dict[str, Any]] = []

    if "مشتری" in user_message and "فروشنده" in user_message and "اکسل" in user_message:
        steps.append(
            {
                "tool": "quickbooks_export_customers_vendors_excel",
                "args": {"include_customers": True, "include_vendors": True},
            }
        )
    elif "لیست حساب" in user_message and "اکسل" in user_message:
        steps.append({"tool": "quickbooks_export_selected_data_excel", "args": {"source_tool": "quickbooks_list_accounts"}})
    elif "فروش" in user_message and "بر اساس مشتری" in user_message and "اکسل" in user_message:
        steps.append(
            {
                "tool": "quickbooks_report_sales_by_customer",
                "args": {"date_range": "last_month" if "ماه قبل" in user_message else "this_month", "export_excel": True},
            }
        )

    normalized = normalize_text(user_message)
    if "pdf" in normalized or "پی دی اف" in user_message or "پی‌دی‌اف" in user_message:
        steps.append({"tool": "excel_export_pdf", "args": {"target": "last_exported_file"}})
    elif "خلاصه" in user_message:
        steps.append({"tool": "excel_create_summary_sheet", "args": {"target": "last_exported_file"}})
    elif "زیبا" in user_message or "فرمت" in user_message:
        steps.append(
            {
                "tool": "excel_auto_format_last_export",
                "args": {"target": "last_exported_file", "create_tables": True, "style": "professional"},
            }
        )

    if not steps:
        return None

    return build_result("quickbooks_run_multi_step_workflow", {"steps": steps}, 0.9, source="combined")


def route_quickbooks_intent(user_message: str) -> dict[str, Any]:
    text = normalize_text(user_message)
    if not text:
        return build_result("unknown", {}, 0.0)

    workflow = build_workflow_from_message(user_message)
    if workflow and len(workflow.get("args", {}).get("steps", [])) >= 2:
        return workflow

    if "quickbooks" in text and ("وصل" in user_message or "اتصال" in user_message):
        return build_result("quickbooks_check_connection", {}, 0.95)

    if "مشتری" in user_message and "اکسل" in user_message and "فروشنده" not in user_message:
        return build_result(
            "quickbooks_export_customers_vendors_excel",
            {"include_customers": True, "include_vendors": False},
            0.93,
        )

    if "مشتری" in user_message and "فروشنده" in user_message and "اکسل" in user_message:
        return build_result(
            "quickbooks_export_customers_vendors_excel",
            {"include_customers": True, "include_vendors": True},
            0.94,
        )

    if "لیست" in user_message and "مشتری" in user_message:
        return build_result("quickbooks_list_customers", {}, 0.94)

    if "لیست" in user_message and ("فروشنده" in user_message or "وندور" in user_message):
        return build_result("quickbooks_list_vendors", {}, 0.94)

    if "لیست" in user_message and ("حساب" in user_message or "چارت حساب" in user_message):
        return build_result("quickbooks_list_accounts", {}, 0.95)

    if "لیست" in user_message and ("کالا" in user_message or "آیتم" in user_message):
        return build_result("quickbooks_list_items", {}, 0.94)

    if "موجودی" in user_message and ("کالا" in user_message or "انبار" in user_message):
        return build_result("quickbooks_get_inventory_status", {}, 0.90)

    if "سود و زیان" in user_message:
        return build_result(
            "quickbooks_report_profit_and_loss",
            {"date_range": "this_month" if "ماه" in user_message else "today"},
            0.92,
        )

    if "بیلنس شیت" in user_message or "ترازنامه" in user_message:
        return build_result("quickbooks_report_balance_sheet", {"date_range": "today"}, 0.91)

    if "فاکتورهای باز" in user_message or "فاکتورهای پرداخت نشده" in user_message:
        return build_result("quickbooks_report_open_invoices", {}, 0.90)

    if "بیل" in user_message and "پرداخت نشده" in user_message:
        return build_result("quickbooks_report_unpaid_bills", {}, 0.90)

    if "فروش" in user_message and "بر اساس مشتری" in user_message:
        args: dict[str, Any] = {}
        if "ماه قبل" in user_message:
            args["date_range"] = "last_month"
        return build_result("quickbooks_report_sales_by_customer", args, 0.89)

    if "فروش" in user_message and ("بر اساس کالا" in user_message or "بر اساس آیتم" in user_message):
        args: dict[str, Any] = {}
        if "ماه قبل" in user_message:
            args["date_range"] = "last_month"
        return build_result("quickbooks_report_sales_by_item", args, 0.89)

    if "رسید" in user_message or "دریافت شد" in user_message or "وصول شد" in user_message:
        amount = extract_first_number(user_message)
        customer = extract_person_after_keyword(user_message, "از")
        if not amount:
            return clarification("مبلغ دریافت‌شده چقدر است؟", ["amount"], "quickbooks_receive_payment", {"customer": customer})
        if not customer:
            return clarification("نام مشتری را هم بفرستید تا دریافت پول ثبت شود.", ["customer"], "quickbooks_receive_payment", {"amount": amount})
        return build_result(
            "quickbooks_receive_payment",
            {"customer": customer, "amount": amount, "requires_confirmation": True},
            0.90,
            requires_confirmation=True,
        )

    if "انتقال" in user_message or ("صندوق" in user_message and "بانک" in user_message):
        amount = extract_first_number(user_message)
        from_account = "صندوق" if "صندوق" in user_message else ("بانک" if user_message.strip().startswith("بانک") else "")
        to_account = "بانک" if "بانک" in user_message and from_account != "بانک" else ("صندوق" if "صندوق" in user_message and from_account != "صندوق" else "")
        if not amount:
            return clarification("مبلغ انتقال چقدر است؟", ["amount"], "quickbooks_transfer_between_accounts", {"from_account": from_account, "to_account": to_account})
        return build_result(
            "quickbooks_transfer_between_accounts",
            {"from_account": from_account, "to_account": to_account, "amount": amount, "requires_confirmation": True},
            0.90,
            requires_confirmation=True,
        )

    if "فاکتور" in user_message and "بساز" in user_message:
        customer = extract_person_after_keyword(user_message, "برای")
        quantity = extract_first_number(user_message)
        rate_match = re.search(r"دانه\s+(\d+)", text)
        rate = int(rate_match.group(1)) if rate_match else None
        item_name = "مودم" if "مودم" in user_message else ("روتر" if "روتر" in user_message else "")
        if not customer:
            return clarification("برای ساخت فاکتور، نام مشتری را هم بفرستید.", ["customer"])
        if not item_name or not quantity or rate is None:
            return clarification(
                "برای ساخت فاکتور، نام کالا، تعداد و قیمت را هم بفرستید.",
                ["item_name", "quantity", "rate"],
                "quickbooks_create_invoice",
                {"customer": customer},
            )
        return build_result(
            "quickbooks_create_invoice",
            {"customer": customer, "items": [{"item_name": item_name, "quantity": quantity, "rate": rate}], "requires_confirmation": True},
            0.90,
            requires_confirmation=True,
        )

    if ("مشتری جدید" in user_message or "مشتری" in user_message) and ("بساز" in user_message or "اضافه کن" in user_message):
        name = extract_person_after_keyword(user_message, "نام") or extract_person_after_keyword(user_message, "مشتری")
        if not name:
            return clarification("برای ساخت مشتری، نام مشتری را بفرستید.", ["customer_name"], "quickbooks_create_customer")
        return build_result(
            "quickbooks_create_customer",
            {"customer_name": name, "requires_confirmation": True},
            0.88,
            requires_confirmation=True,
        )

    if "موجودی" in user_message and ("کم کن" in user_message or "زیاد کن" in user_message):
        amount = extract_first_number(user_message)
        item = "روتر" if "روتر" in user_message else ("مودم" if "مودم" in user_message else "")
        if not item:
            return clarification("نام کالا را هم مشخص کنید.", ["item"], "quickbooks_adjust_inventory")
        if amount is None:
            return clarification("مقدار تغییر موجودی چقدر است؟", ["quantity_change"], "quickbooks_adjust_inventory", {"item": item})
        quantity_change = -amount if "کم کن" in user_message else amount
        return build_result(
            "quickbooks_adjust_inventory",
            {"item": item, "quantity_change": quantity_change, "reason": "manual adjustment", "requires_confirmation": True},
            0.89,
            requires_confirmation=True,
        )

    return build_result("unknown", {}, 0.0, source="rule")

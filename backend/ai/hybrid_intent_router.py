from __future__ import annotations

import os
import re
from typing import Any

from agent.report_hint_catalog import build_report_hint_options, find_report_hint_group
from agent.tool_kb import get_tool_by_id, search_quickbooks_read_tools
from ai.confidence import build_confidence_debug, clamp, combine_scores

from .entity_extractor import extract_basic_entities, fuzzy_match_alias
from .message_type_classifier import classify_message_type
from .read_only_training_catalog import (
    EXCEL_READ_TOOLS,
    QUICKBOOKS_READ_TOOLS,
    READ_ONLY_BLOCK_MESSAGE,
    READ_ONLY_TOOL_CATALOG,
)
from .semantic_index import semantic_search_tools
from .text_normalizer import normalize_text


READ_ONLY_ALLOWED_TOOLS = set(READ_ONLY_TOOL_CATALOG.keys()) | {
    "get_today_sales",
    "get_monthly_profit",
    "get_top_debtors",
    "get_inventory_status",
    "export_sales_report_excel",
    "get_integration_status",
}

GENERAL_SALES_TOOLS = {
    "get_today_sales": ["فروش امروز", "امروز فروش", "فروش امروز چقدر بود"],
    "get_monthly_profit": ["سود این ماه", "این ماه چقدر سود", "سود ماه"],
    "get_top_debtors": ["بدهکار", "ده مشتری بدهکار", "مشتری بدهکار"],
    "get_inventory_status": ["موجودی کالا", "موجودی محصولات"],
    "export_sales_report_excel": ["گزارش فروش را اکسل کن", "خروجی اکسل فروش", "فروش را اکسل کن"],
}


def _is_semantic_enabled() -> bool:
    return os.getenv("ENABLE_SEMANTIC_ROUTER", "true").strip().lower() != "false"


def _base_result(tool: str = "unknown", message_type: str = "unclear") -> dict[str, Any]:
    return {
        "message_type": message_type,
        "tool": tool,
        "args": {},
        "confidence": 0.0,
        "source": "hybrid",
        "requires_confirmation": False,
        "needs_clarification": False,
        "clarification_question": None,
    }


def _detect_date_range(normalized: dict[str, Any]) -> str | None:
    hints = normalized.get("date_hints", [])
    for key in ["last_month", "this_month", "yesterday", "today", "this_year"]:
        if key in hints:
            return key
    return None


def _read_only_result(message_type: str, message: str, tool_hint: str = "unknown", confidence: float = 1.0) -> dict[str, Any]:
    result_type = message_type if message_type in {"greeting", "out_of_scope", "blocked_write_command", "invalid_encoding"} else "clarification_required"
    result = {"type": result_type, "message": message}
    if result_type == "clarification_required":
        result["missing_fields"] = []
    return {
        "message_type": message_type,
        "tool": tool_hint,
        "args": {},
        "confidence": clamp(confidence),
        "source": "message_type_classifier",
        "requires_confirmation": False,
        "needs_clarification": result_type == "clarification_required",
        "clarification_question": message if result_type == "clarification_required" else None,
        "result_override": result,
    }


def _build_options_clarification(
    message: str,
    options: list[dict[str, Any]],
    source: str,
    debug: dict[str, Any] | None = None,
    confidence: float = 0.8,
) -> dict[str, Any]:
    clarification_result = {
        "type": "clarification_required",
        "message": message,
        "missing_fields": [],
        "options": options,
    }
    return {
        "message_type": "quickbooks_read_command",
        "tool": "unknown",
        "args": {},
        "confidence": clamp(confidence),
        "source": source,
        "requires_confirmation": False,
        "needs_clarification": True,
        "clarification_question": message,
        "clarification_result": clarification_result,
        "debug": debug or {},
    }


def _guess_args(tool: str, original_text: str, normalized: dict[str, Any], entities: dict[str, Any]) -> dict[str, Any]:
    date_range = _detect_date_range(normalized)

    if tool == "quickbooks_list_customers":
        return {"include_count": bool(entities.get("wants_count")), "include_rows": True}
    if tool == "quickbooks_list_vendors":
        return {"include_count": bool(entities.get("wants_count")), "include_rows": True}
    if tool == "quickbooks_list_accounts":
        return {"include_count": bool(entities.get("wants_count")), "include_rows": True}
    if tool in {"quickbooks_list_items", "quickbooks_list_inventory_items"}:
        return {"include_count": bool(entities.get("wants_count")), "include_rows": True}
    if tool == "quickbooks_export_customers_vendors_excel":
        include_customers = "مشتری" in normalized["normalized"]
        include_vendors = "فروشنده" in normalized["normalized"] or "vendor" in normalized["normalized"].lower()
        return {
            "include_customers": include_customers or not include_vendors,
            "include_vendors": include_vendors or "فروشنده" in original_text,
        }
    if tool in {
        "quickbooks_report_profit_and_loss",
        "quickbooks_report_sales_by_customer",
        "quickbooks_report_sales_by_item",
        "quickbooks_report_sales_by_rep",
        "quickbooks_report_general_ledger",
        "quickbooks_report_transaction_list_by_date",
        "quickbooks_report_trial_balance",
        "quickbooks_report_purchase_by_vendor",
        "quickbooks_report_purchase_by_item",
        "quickbooks_report_audit_trail",
    }:
        return {"date_range": date_range or "this_month"}
    if tool == "quickbooks_get_invoice":
        match = re.search(r"\b(\d+)\b", normalized["normalized"])
        if match:
            return {"ref_number": match.group(1)}
        return {}
    if tool == "quickbooks_report_balance_sheet":
        return {"date_range": date_range or "today"}
    if tool in {"excel_open_file", "excel_auto_format_last_export", "excel_export_pdf", "excel_create_chart", "excel_create_summary_sheet", "excel_create_pivot_summary", "excel_create_table", "excel_protect_sheet", "download_last_export"}:
        base = {"target": "last_exported_file"}
        if tool == "excel_auto_format_last_export":
            base.update({"open_excel": True, "create_tables": True, "style": "professional"})
        return base
    return {}


def _manual_rules(normalized: dict[str, Any]) -> dict[str, Any] | None:
    text = normalized["normalized"]

    if ("فاکتور" in text and re.search(r"\b\d+\b", text) and "لیست" not in text and "همه" not in text) or "invoice detail" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_get_invoice",
            "args": _guess_args("quickbooks_get_invoice", text, normalized, {}),
            "confidence": 0.93,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if "فاکتور" in text and any(term in text for term in ["لیست", "همه", "نشان", "بده", "invoice", "مشتری"]) and "باز" not in text and "شماره" not in text and "جزئیات" not in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_list_invoices",
            "args": {},
            "confidence": 0.93,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if "بیل" in text and any(term in text for term in ["لیست", "نشان", "بده", "بیار"]) and "پرداخت نشده" not in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_list_bills",
            "args": {},
            "confidence": 0.93,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if ("رسید" in text and "فروش" in text) or "sales receipt" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_list_sales_receipts",
            "args": {},
            "confidence": 0.93,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if ("پرداخت" in text and "مشتری" in text) or "receive payments" in text or "payment list" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_list_payments",
            "args": {},
            "confidence": 0.93,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if ("سفارش" in text and "خرید" in text) or "purchase order" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_list_purchase_orders",
            "args": {},
            "confidence": 0.93,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if "تخمین" in text or "estimate" in text or "برآورد" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_list_estimates",
            "args": {},
            "confidence": 0.92,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if "ژورنال" in text or "journal entry" in text or "سند حسابداری" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_list_journal_entries",
            "args": {},
            "confidence": 0.92,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if ("سفارش" in text and "فروش" in text) or "sales order" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_list_sales_orders",
            "args": {},
            "confidence": 0.92,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if "credit memo" in text or "کردیت میمو" in text or "برگشت فروش" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_list_credit_memos",
            "args": {},
            "confidence": 0.92,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if ("رسید" in text and "کالا" in text) or "item receipt" in text or "رسید خرید" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_list_item_receipts",
            "args": {},
            "confidence": 0.92,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if "چک" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_list_checks",
            "args": {},
            "confidence": 0.92,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if "واریز" in text or "deposit" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_list_deposits",
            "args": {},
            "confidence": 0.92,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if ("انتقال" in text and "حساب" in text) or "transfer" in text or "جابجایی پول" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_list_transfers",
            "args": {},
            "confidence": 0.91,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if ("کارت اعتباری" in text and "خرج" in text) or "credit card charge" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_list_credit_card_charges",
            "args": {},
            "confidence": 0.91,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if ("کارت اعتباری" in text and "برگشت" in text) or "credit card credit" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_list_credit_card_credits",
            "args": {},
            "confidence": 0.91,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if "کلاس" in text or "class" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_list_classes",
            "args": {},
            "confidence": 0.9,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if ("شرایط پرداخت" in text) or "terms" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_list_terms",
            "args": {},
            "confidence": 0.9,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if ("روش" in text and "پرداخت" in text) or "payment method" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_list_payment_methods",
            "args": {},
            "confidence": 0.9,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if ("نماینده" in text and "فروش" in text) or "sales rep" in text or "ریپ" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_list_sales_reps",
            "args": {},
            "confidence": 0.9,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if ("نوع" in text and "مشتری" in text) or "customer type" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_list_customer_types",
            "args": {},
            "confidence": 0.9,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if ("نوع" in text and "فروشنده" in text) or "vendor type" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_list_vendor_types",
            "args": {},
            "confidence": 0.9,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if ("سطح" in text and "قیمت" in text) or "price level" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_list_price_levels",
            "args": {},
            "confidence": 0.9,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if "مانده" in text and "مشتری" in text and "خلاصه" not in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_get_customer_balance",
            "args": {},
            "confidence": 0.92,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if "مانده" in text and "فروشنده" in text and "خلاصه" not in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_get_vendor_balance",
            "args": {},
            "confidence": 0.92,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if "تراز آزمایشی" in text or "trial balance" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_report_trial_balance",
            "args": {"date_range": _detect_date_range(normalized) or "this_month"},
            "confidence": 0.92,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if "خلاصه مانده" in text and "مشتری" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_report_customer_balance_summary",
            "args": {},
            "confidence": 0.92,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if "خلاصه مانده" in text and "فروشنده" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_report_vendor_balance_summary",
            "args": {},
            "confidence": 0.92,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if ("خرید" in text and "بر اساس فروشنده" in text) or "purchase by vendor" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_report_purchase_by_vendor",
            "args": {"date_range": _detect_date_range(normalized) or "this_month"},
            "confidence": 0.92,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if ("خرید" in text and any(term in text for term in ["بر اساس کالا", "بر اساس محصول"])) or "purchase by item" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_report_purchase_by_item",
            "args": {"date_range": _detect_date_range(normalized) or "this_month"},
            "confidence": 0.92,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if "audit trail" in text or "رد تغییرات" in text or "گزارش تغییرات" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_report_audit_trail",
            "args": {"date_range": _detect_date_range(normalized) or "this_month"},
            "confidence": 0.92,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if "تراکنش" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_report_transaction_list_by_date",
            "args": {"date_range": _detect_date_range(normalized) or "this_month"},
            "confidence": 0.92,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if "مشتری" in text and "فروشنده" in text and "excel" in text and "pdf" in text:
        steps = [
            {"tool": "quickbooks_export_customers_vendors_excel", "args": {"include_customers": True, "include_vendors": True}},
            {"tool": "excel_export_pdf", "args": {"target": "last_exported_file"}},
        ]
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_run_multi_step_workflow",
            "args": {"steps": steps},
            "confidence": 0.96,
            "source": "manual_workflow",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
            "debug": {"workflow_steps": steps},
        }

    if any(phrase in text for phrase in ["excel مرتب کن", "excel را زیبا کن", "فایل خروجی را فرمت کن", "جدول را مرتب کن", "جدولش کن"]):
        return {
            "message_type": "excel_read_or_export_command",
            "tool": "excel_auto_format_last_export",
            "args": {"target": "last_exported_file", "open_excel": True, "create_tables": True, "style": "professional"},
            "confidence": 0.95,
            "source": "manual_excel_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if "pdf" in text and "مشتری" not in text and "فروشنده" not in text and "بعد" not in text:
        return {
            "message_type": "excel_read_or_export_command",
            "tool": "excel_export_pdf",
            "args": {"target": "last_exported_file"},
            "confidence": 0.95,
            "source": "manual_excel_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if "مشتری" in text and any(term in text for term in ["چند", "لیست", "نشان", "بده"]):
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_list_customers",
            "args": {"include_count": "چند" in text, "include_rows": True},
            "confidence": 0.93,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if "حساب" in text and any(term in text for term in ["لیست", "بده", "نشان"]):
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_list_accounts",
            "args": {"include_count": "چند" in text, "include_rows": True},
            "confidence": 0.93,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if ("فاکتور های باز" in text) or ("فاکتورهای باز" in text):
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_get_open_invoices",
            "args": {},
            "confidence": 0.92,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    if "سود" in text and "زیان" in text:
        return {
            "message_type": "quickbooks_read_command",
            "tool": "quickbooks_report_profit_and_loss",
            "args": {"date_range": _detect_date_range(normalized) or "this_month"},
            "confidence": 0.92,
            "source": "manual_qb_rule",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
        }

    return None


def _candidate_aliases(message_type: str) -> dict[str, list[str]]:
    if message_type == "quickbooks_read_command":
        selected_tools = QUICKBOOKS_READ_TOOLS
    elif message_type == "excel_read_or_export_command":
        selected_tools = EXCEL_READ_TOOLS
    else:
        selected_tools = set()

    return {tool_name: list(READ_ONLY_TOOL_CATALOG[tool_name]["aliases"]) for tool_name in selected_tools}


def _collect_candidates(message_type: str, normalized_text: str) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for tool_name, aliases in _candidate_aliases(message_type).items():
        best_score = 0.0
        best_alias = ""
        for alias in aliases:
            if alias.lower() in normalized_text.lower():
                best_score = max(best_score, 0.96)
                best_alias = alias
            matched = fuzzy_match_alias(normalized_text, [alias], threshold=60)
            if matched:
                score = float(matched["score"]) / 100.0
                if score > best_score:
                    best_score = score
                    best_alias = matched["alias"]
        if best_score > 0.0:
            results.append({"tool": tool_name, "score": round(clamp(best_score), 4), "alias": best_alias})
    results.sort(key=lambda item: item["score"], reverse=True)
    return results[:5]


def _clarification_for_read_only(message_type: str, normalized: dict[str, Any]) -> dict[str, Any]:
    text = normalized["normalized"]
    if message_type == "quickbooks_read_command" and "گزارش" in text and not any(
        term in text for term in ["سود", "زیان", "ترازنامه", "فروش", "فاکتور", "بیل", "موجودی", "دفتر کل", "بیلنس شیت"]
    ):
        return _read_only_result(
            "clarification_required",
            "منظور شما کدام گزارش QuickBooks است؟ مثلاً سود و زیان، بیلنس شیت، فروش بر اساس مشتری، فروش بر اساس کالا، فاکتورهای باز یا بیل‌های پرداخت نشده.",
            "unknown",
            0.8,
        )

    if message_type == "excel_read_or_export_command" and not any(
        term in text for term in ["excel", "pdf", "نمودار", "چارت", "summary", "pivot", "جدول", "شیت", "دانلود", "فایل"]
    ):
        return _read_only_result(
            "clarification_required",
            "برای عملیات Excel بگویید دقیقاً چه می‌خواهید: باز کردن فایل، فرمت، PDF، نمودار یا شیت خلاصه.",
            "unknown",
            0.78,
        )

    return _read_only_result("clarification_required", "لطفاً سؤال را واضح‌تر بپرسید.", "unknown", 0.7)


def _report_hint_override(normalized: dict[str, Any]) -> dict[str, Any] | None:
    text = normalized["normalized"]

    if "گزارش فروش" in text or "sales report" in text or "فروش این ماه" in text or "فروش ماه قبل" in text:
        if "بر اساس مشتری" in text or "مشتری" in text and "فروش" in text and "بر اساس" in text:
            return None
        if "بر اساس کالا" in text or "بر اساس محصول" in text or "آیتم" in text:
            return None
        if "نماینده فروش" in text or "sales rep" in text or "رسید فروش" in text or "sales receipt" in text:
            return None
        return _build_options_clarification(
            "گزارش فروش را بر اساس کدام بخش می‌خواهید؟",
            build_report_hint_options("sales_report"),
            "report_hint",
            debug={"clarification_reason": "ambiguous_sales_report"},
            confidence=0.82,
        )

    if "گزارش خرید" in text or "purchase report" in text or "خرید این ماه" in text or "خرید ماه قبل" in text:
        if "بر اساس فروشنده" in text or "purchase by vendor" in text:
            return None
        if "بر اساس کالا" in text or "بر اساس محصول" in text or "purchase by item" in text:
            return None
        return _build_options_clarification(
            "گزارش خرید را به چه شکل می‌خواهید؟",
            build_report_hint_options("purchase_report"),
            "report_hint",
            debug={"clarification_reason": "ambiguous_purchase_report"},
            confidence=0.82,
        )

    if "گزارش مانده" in text or text == "مانده ها" or "balance report" in text:
        return _build_options_clarification(
            "کدام گزارش مانده را می‌خواهید؟",
            build_report_hint_options("balance_report"),
            "report_hint",
            debug={"clarification_reason": "ambiguous_balance_report"},
            confidence=0.82,
        )

    if "گزارش انبار" in text or "وضعیت انبار" in text or "inventory report" in text:
        return _build_options_clarification(
            "گزارش انبار را به چه شکل می‌خواهید؟",
            build_report_hint_options("inventory_report"),
            "report_hint",
            debug={"clarification_reason": "ambiguous_inventory_report"},
            confidence=0.82,
        )

    if text in {"گزارش بده", "یک گزارش بده", "گزارش کلی بده"}:
        return _build_options_clarification(
            "کدام گزارش را می‌خواهید؟",
            build_report_hint_options("generic_report"),
            "report_hint",
            debug={"clarification_reason": "generic_report"},
            confidence=0.78,
        )

    return None


def _build_catalog_debug(
    normalized: dict[str, Any],
    entities: dict[str, Any],
    candidates: list[dict[str, Any]],
    selected: dict[str, Any] | None,
    reason: str,
) -> dict[str, Any]:
    selected_tool = selected or {}
    return {
        "normalized_text": normalized["normalized"],
        "entities": entities,
        "catalog_candidates": candidates,
        "selected_catalog_tool": selected_tool.get("tool_id"),
        "selected_catalog_qbxml_endpoint": selected_tool.get("qbxml_endpoint"),
        "selected_catalog_implemented": selected_tool.get("implemented"),
        "selected_dispatcher_tool": selected_tool.get("mapped_dispatcher_tool"),
        "clarification_reason": reason,
        "score_before_clamp": ((selected_tool.get("debug") or {}).get("score_before_clamp")),
        "score_after_clamp": ((selected_tool.get("debug") or {}).get("score_after_clamp")),
        "mapped_dispatcher_tool": selected_tool.get("mapped_dispatcher_tool"),
    }


def _has_explicit_report_subtype(normalized_text: str) -> bool:
    text = str(normalized_text or "")
    return any(
        phrase in text
        for phrase in [
            "بر اساس مشتری",
            "بر اساس کالا",
            "بر اساس محصول",
            "نماینده فروش",
            "رسید فروش",
            "سود و زیان",
            "بیلنس شیت",
            "فاکتورهای باز",
            "فاکتور های باز",
            "بیل های پرداخت نشده",
            "بیل‌های پرداخت نشده",
            "موجودی انبار",
            "ارزش انبار",
            "ارزش گذاری انبار",
        ]
    )


def _catalog_fallback_result(query: str, normalized: dict[str, Any], entities: dict[str, Any]) -> dict[str, Any] | None:
    hint_result = _report_hint_override(normalized)
    if hint_result:
        hint_result.setdefault("debug", {})
        hint_result["debug"].setdefault("normalized_text", normalized["normalized"])
        hint_result["debug"].setdefault("entities", entities)
        hint_result["debug"].setdefault("catalog_candidates", [])
        return hint_result

    candidates = search_quickbooks_read_tools(query, top_k=5)
    if not candidates:
        return None

    best = candidates[0]
    debug_payload = _build_catalog_debug(normalized, entities, candidates, best, "catalog_selection")

    if len(candidates) >= 2:
        second = candidates[1]
        close_scores = abs(float(best.get("score", 0.0)) - float(second.get("score", 0.0))) <= 0.08
        different_dispatchers = best.get("mapped_dispatcher_tool") != second.get("mapped_dispatcher_tool")
        report_like_query = "گزارش" in normalized["normalized"] or "فروش" in normalized["normalized"]
        explicit_subtype = _has_explicit_report_subtype(normalized["normalized"])
        if report_like_query and close_scores and different_dispatchers and not explicit_subtype:
            options = []
            for candidate in candidates[:4]:
                dispatcher_tool = candidate.get("mapped_dispatcher_tool")
                if not dispatcher_tool:
                    continue
                options.append(
                    {
                        "label": (candidate.get("display_name", {}) or {}).get("fa") or candidate.get("tool_id"),
                        "tool_id": candidate.get("tool_id"),
                        "dispatcher_tool": dispatcher_tool,
                    }
                )
            if options:
                return _build_options_clarification(
                    "این گزارش چند تعبیر نزدیک دارد. دقیق‌تر انتخاب کنید.",
                    options,
                    "tool_kb_ambiguity",
                    debug=_build_catalog_debug(normalized, entities, candidates, best, "close_catalog_scores"),
                    confidence=best.get("score", 0.75),
                )

    mapped_tool = best.get("mapped_dispatcher_tool")
    if best["implemented"] and mapped_tool:
        return {
            "message_type": "quickbooks_read_command",
            "tool": mapped_tool,
            "args": _guess_args(mapped_tool, query, normalized, entities),
            "confidence": round(clamp(float(best["score"])), 4),
            "source": "tool_kb",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
            "debug": debug_payload,
        }

    if float(best["score"]) >= 0.72:
        operation = get_tool_by_id(best["tool_id"]) or {}
        return {
            "message_type": "quickbooks_read_command",
            "tool": mapped_tool or best["tool_id"],
            "args": {},
            "confidence": round(clamp(float(best["score"])), 4),
            "source": "tool_kb",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
            "debug": debug_payload,
            "result_override": {
                "type": "known_but_not_implemented",
                "message": "این عملیات در QuickBooks شناسایی شد، اما هنوز در سیستم پیاده‌سازی نشده است.",
                "tool_id": best["tool_id"],
                "qbxml_endpoint": operation.get("qbxml_endpoint"),
                "category": operation.get("category"),
                "implemented": False,
            },
        }

    return None


def route_hybrid_intent(user_message: str) -> dict[str, Any]:
    if not str(user_message or "").strip():
        return _base_result()

    normalized = normalize_text(user_message)
    classifier = classify_message_type(user_message, normalized)
    message_type = classifier["message_type"]

    if message_type == "invalid_encoding":
        return _read_only_result(
            "invalid_encoding",
            "متن پیام خراب یا با encoding نادرست دریافت شد. لطفاً دوباره پیام را به فارسی/دری بفرستید.",
            classifier.get("tool_hint", "unknown"),
            classifier["confidence"],
        )

    if message_type == "greeting":
        return _read_only_result(
            "greeting",
            "سلام. آماده‌ام. بگویید از QuickBooks یا Excel چه گزارش یا خروجی read-only می‌خواهید.",
            "general_chat",
            classifier["confidence"],
        )

    if message_type == "out_of_scope":
        return _read_only_result(
            "out_of_scope",
            "این درخواست خارج از دامنه QuickBooks/Excel این پروژه است. لطفاً یک گزارش یا فایل مرتبط با شرکت بپرسید.",
            "out_of_scope",
            classifier["confidence"],
        )

    if message_type == "blocked_write_command":
        return {
            "message_type": "blocked_write_command",
            "tool": classifier.get("tool_hint", "unknown"),
            "args": {},
            "confidence": clamp(classifier["confidence"]),
            "source": "message_type_classifier",
            "requires_confirmation": False,
            "needs_clarification": False,
            "clarification_question": None,
            "result_override": {"type": "blocked_write_command", "message": READ_ONLY_BLOCK_MESSAGE},
        }

    entities = extract_basic_entities(user_message)

    if message_type == "unclear":
        catalog_result = _catalog_fallback_result(user_message, normalized, entities)
        if catalog_result:
            return catalog_result
        return _clarification_for_read_only("clarification_required", normalized)

    manual = _manual_rules(normalized)
    if manual:
        manual.setdefault("debug", {})
        manual["debug"].setdefault("normalized_text", normalized["normalized"])
        manual["debug"].setdefault("entities", entities)
        manual["debug"].setdefault("catalog_candidates", [])
        return manual

    hint_result = _report_hint_override(normalized)
    if hint_result:
        hint_result.setdefault("debug", {})
        hint_result["debug"].setdefault("normalized_text", normalized["normalized"])
        hint_result["debug"].setdefault("entities", entities)
        return hint_result

    fuzzy_candidates = _collect_candidates(message_type, normalized["normalized"])
    semantic_candidates = []
    if _is_semantic_enabled():
        semantic_candidates = [item for item in semantic_search_tools(normalized["normalized"], top_k=10) if item["tool"] in READ_ONLY_ALLOWED_TOOLS]

    candidate_map: dict[str, dict[str, Any]] = {}
    for candidate in fuzzy_candidates:
        candidate_map[candidate["tool"]] = {
            "tool": candidate["tool"],
            "rule_score": 0.0,
            "fuzzy_score": candidate["score"],
            "semantic_score": 0.0,
            "entity_score": 0.0,
            "source": "fuzzy",
        }
    for candidate in semantic_candidates:
        record = candidate_map.setdefault(
            candidate["tool"],
            {"tool": candidate["tool"], "rule_score": 0.0, "fuzzy_score": 0.0, "semantic_score": 0.0, "entity_score": 0.0, "source": "semantic"},
        )
        record["semantic_score"] = max(record["semantic_score"], float(candidate.get("score", 0.0)))
        record["source"] = "fuzzy+semantic" if record["fuzzy_score"] > 0 else "semantic"

    for tool_name, aliases in GENERAL_SALES_TOOLS.items():
        if message_type not in {"quickbooks_read_command", "excel_read_or_export_command"}:
            continue
        for alias in aliases:
            if alias in normalized["normalized"]:
                candidate_map[tool_name] = {
                    "tool": tool_name,
                    "rule_score": 0.92,
                    "fuzzy_score": 0.0,
                    "semantic_score": 0.0,
                    "entity_score": 0.0,
                    "source": "rule",
                }

    if not candidate_map:
        if message_type == "quickbooks_read_command":
            catalog_result = _catalog_fallback_result(user_message, normalized, entities)
            if catalog_result:
                return catalog_result
        return _clarification_for_read_only(message_type, normalized)

    best_tool = "unknown"
    best_record: dict[str, Any] | None = None
    best_score = -1.0

    for tool_name, record in candidate_map.items():
        entity_score = 0.0
        if tool_name in {"quickbooks_list_customers", "quickbooks_list_accounts", "quickbooks_list_vendors", "quickbooks_list_items", "quickbooks_list_inventory_items"}:
            entity_score = 0.2
        elif tool_name in {"quickbooks_report_profit_and_loss", "quickbooks_report_balance_sheet", "quickbooks_report_sales_by_customer", "quickbooks_report_sales_by_item", "quickbooks_report_sales_by_rep", "quickbooks_report_trial_balance", "quickbooks_report_inventory_stock_status", "quickbooks_report_inventory_valuation"}:
            entity_score = 0.1 if entities.get("date_hint") else 0.0

        record["entity_score"] = entity_score
        record["final_score"] = combine_scores(record["rule_score"], record["fuzzy_score"], record["semantic_score"], entity_score=entity_score)
        if record["final_score"] > best_score:
            best_score = record["final_score"]
            best_tool = tool_name
            best_record = record

    best_record = best_record or {"rule_score": 0.0, "fuzzy_score": 0.0, "semantic_score": 0.0, "entity_score": 0.0, "final_score": 0.0, "source": "none"}
    best_score = clamp(best_score)

    if best_score < 0.55:
        if message_type == "quickbooks_read_command":
            catalog_result = _catalog_fallback_result(user_message, normalized, entities)
            if catalog_result:
                return catalog_result
        return _clarification_for_read_only(message_type, normalized)

    if best_score < 0.80:
        if message_type == "quickbooks_read_command":
            catalog_result = _catalog_fallback_result(user_message, normalized, entities)
            if catalog_result and catalog_result.get("confidence", 0.0) >= best_score:
                return catalog_result
        return _read_only_result(
            "clarification_required",
            "سؤال شما تا حدی شبیه گزارش‌های QuickBooks/Excel است، اما برای اجرا نیاز به توضیح دقیق‌تر دارد.",
            best_tool,
            best_score,
        )

    return {
        "message_type": message_type,
        "tool": best_tool,
        "args": _guess_args(best_tool, user_message, normalized, entities),
        "confidence": round(clamp(best_score), 4),
        "source": best_record.get("source", "hybrid"),
        "requires_confirmation": False,
        "needs_clarification": False,
        "clarification_question": None,
        "debug": {
            "normalized_text": normalized["normalized"],
            "top_candidates": [
                {
                    "tool": tool_name,
                    "rule_score": round(record.get("rule_score", 0.0), 4),
                    "fuzzy_score": round(record.get("fuzzy_score", 0.0), 4),
                    "semantic_score": round(record.get("semantic_score", 0.0), 4),
                    "entity_score": round(record.get("entity_score", 0.0), 4),
                    "final_score": round(clamp(record.get("final_score", 0.0)), 4),
                }
                for tool_name, record in sorted(candidate_map.items(), key=lambda item: item[1].get("final_score", 0.0), reverse=True)[:5]
            ],
            "entities": entities,
            "message_type": message_type,
            "confidence": build_confidence_debug(best_record),
            "semantic_candidates": semantic_candidates[:5],
            "catalog_candidates": [],
            "selected_dispatcher_tool": best_tool,
        },
    }

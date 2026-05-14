from __future__ import annotations

from typing import Any


REPORT_HINT_GROUPS: dict[str, dict[str, Any]] = {
    "sales_report": {
        "triggers": [
            "گزارش فروش",
            "فروش را بده",
            "گزارش فروش بده",
            "sales report",
            "فروش این ماه",
            "فروش ماه قبل",
        ],
        "message": "گزارش فروش را بر اساس کدام بخش می‌خواهید؟",
        "options": [
            {
                "label": "فروش بر اساس مشتری",
                "tool_id": "qb_sales_by_customer_report",
                "dispatcher_tool": "quickbooks_report_sales_by_customer",
            },
            {
                "label": "فروش بر اساس کالا",
                "tool_id": "qb_sales_by_item_report",
                "dispatcher_tool": "quickbooks_report_sales_by_item",
            },
            {
                "label": "فروش بر اساس نماینده فروش",
                "tool_id": "qb_sales_by_rep_report",
                "dispatcher_tool": "quickbooks_report_sales_by_rep",
                "optional": True,
            },
            {
                "label": "رسیدهای فروش",
                "tool_id": "qb_sales_receipts_read",
                "dispatcher_tool": "quickbooks_list_sales_receipts",
                "optional": True,
            },
        ],
    },
    "inventory_report": {
        "triggers": [
            "گزارش انبار",
            "وضعیت انبار",
            "inventory report",
        ],
        "message": "گزارش انبار را به چه شکل می‌خواهید؟",
        "options": [
            {
                "label": "وضعیت موجودی انبار",
                "tool_id": "qb_inventory_stock_status_report",
                "dispatcher_tool": "quickbooks_report_inventory_stock_status",
            },
            {
                "label": "ارزش‌گذاری انبار",
                "tool_id": "qb_inventory_valuation_report",
                "dispatcher_tool": "quickbooks_report_inventory_valuation",
            },
            {
                "label": "لیست آیتم‌های انبار",
                "tool_id": "qb_inventory_items_read",
                "dispatcher_tool": "quickbooks_list_inventory_items",
            },
        ],
    },
    "purchase_report": {
        "triggers": [
            "گزارش خرید",
            "خرید را بده",
            "purchase report",
            "خرید این ماه",
            "خرید ماه قبل",
        ],
        "message": "گزارش خرید را به چه شکل می‌خواهید؟",
        "options": [
            {
                "label": "خرید بر اساس فروشنده",
                "tool_id": "qb_purchase_by_vendor_report",
                "dispatcher_tool": "quickbooks_report_purchase_by_vendor",
            },
            {
                "label": "خرید بر اساس کالا",
                "tool_id": "qb_purchase_by_item_report",
                "dispatcher_tool": "quickbooks_report_purchase_by_item",
            },
        ],
    },
    "balance_report": {
        "triggers": [
            "گزارش مانده",
            "مانده ها",
            "balance report",
            "خلاصه مانده",
        ],
        "message": "کدام گزارش مانده را می‌خواهید؟",
        "options": [
            {
                "label": "خلاصه مانده مشتری‌ها",
                "tool_id": "qb_customer_balance_summary_report",
                "dispatcher_tool": "quickbooks_report_customer_balance_summary",
            },
            {
                "label": "خلاصه مانده فروشنده‌ها",
                "tool_id": "qb_vendor_balance_summary_report",
                "dispatcher_tool": "quickbooks_report_vendor_balance_summary",
            },
            {
                "label": "تراز آزمایشی",
                "tool_id": "qb_trial_balance_report",
                "dispatcher_tool": "quickbooks_report_trial_balance",
            },
        ],
    },
    "generic_report": {
        "triggers": [
            "گزارش بده",
            "یک گزارش بده",
            "گزارش کلی بده",
        ],
        "message": "کدام گزارش را می‌خواهید؟",
        "options": [
            {"label": "سود و زیان", "tool_id": "qb_profit_and_loss_report", "dispatcher_tool": "quickbooks_report_profit_and_loss"},
            {"label": "بیلنس شیت", "tool_id": "qb_balance_sheet_report", "dispatcher_tool": "quickbooks_report_balance_sheet"},
            {"label": "فروش بر اساس مشتری", "tool_id": "qb_sales_by_customer_report", "dispatcher_tool": "quickbooks_report_sales_by_customer"},
            {"label": "فروش بر اساس کالا", "tool_id": "qb_sales_by_item_report", "dispatcher_tool": "quickbooks_report_sales_by_item"},
            {"label": "خرید بر اساس فروشنده", "tool_id": "qb_purchase_by_vendor_report", "dispatcher_tool": "quickbooks_report_purchase_by_vendor"},
            {"label": "خرید بر اساس کالا", "tool_id": "qb_purchase_by_item_report", "dispatcher_tool": "quickbooks_report_purchase_by_item"},
            {"label": "فاکتورهای باز", "tool_id": "qb_open_invoices_report", "dispatcher_tool": "quickbooks_get_open_invoices"},
            {"label": "بیل‌های پرداخت نشده", "tool_id": "qb_unpaid_bills_report", "dispatcher_tool": "quickbooks_get_unpaid_bills"},
            {"label": "وضعیت موجودی انبار", "tool_id": "qb_inventory_stock_status_report", "dispatcher_tool": "quickbooks_report_inventory_stock_status"},
            {"label": "خلاصه مانده مشتری‌ها", "tool_id": "qb_customer_balance_summary_report", "dispatcher_tool": "quickbooks_report_customer_balance_summary"},
            {"label": "خلاصه مانده فروشنده‌ها", "tool_id": "qb_vendor_balance_summary_report", "dispatcher_tool": "quickbooks_report_vendor_balance_summary"},
            {"label": "تراز آزمایشی", "tool_id": "qb_trial_balance_report", "dispatcher_tool": "quickbooks_report_trial_balance"},
        ],
    },
}


def find_report_hint_group(normalized_text: str) -> tuple[str, dict[str, Any]] | None:
    text = str(normalized_text or "").strip().lower()
    if not text:
        return None

    for group_name, config in REPORT_HINT_GROUPS.items():
        for trigger in config.get("triggers", []):
            if trigger.lower() in text:
                return group_name, config
    return None


def build_report_hint_options(group_name: str) -> list[dict[str, Any]]:
    config = REPORT_HINT_GROUPS.get(group_name, {})
    return [dict(option) for option in config.get("options", [])]


def get_allowed_clarification_dispatchers() -> set[str]:
    dispatchers: set[str] = set()
    for config in REPORT_HINT_GROUPS.values():
        for option in config.get("options", []):
            dispatcher_tool = str(option.get("dispatcher_tool", "")).strip()
            if dispatcher_tool:
                dispatchers.add(dispatcher_tool)
    return dispatchers

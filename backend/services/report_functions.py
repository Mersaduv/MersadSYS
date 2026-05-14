from __future__ import annotations

from datetime import date
from typing import Any

from db import EXPORTS_DIR, get_connection
from integrations import get_all_integration_statuses, get_integration_status_by_name
from integrations.excel_automation import EXCEL_TOOL_FUNCTIONS
from integrations.quickbooks_tools import QUICKBOOKS_TOOL_FUNCTIONS


def format_number(value: Any) -> str:
    """عدد را برای نمایش ساده فارسی قالب‌بندی می‌کند."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)

    if number.is_integer():
        formatted = f"{int(number):,}"
    else:
        formatted = f"{number:,.2f}".rstrip("0").rstrip(".")

    return formatted.translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


def sales_table_exists(connection) -> bool:
    result = connection.execute(
        """
        SELECT COUNT(*)
        FROM information_schema.tables
        WHERE table_name = 'sales'
        """
    ).fetchone()
    return bool(result and result[0])


def get_today_sales(args: dict[str, Any]) -> dict[str, Any]:
    target_date = str(args.get("date") or date.today().isoformat())
    connection = get_connection()

    try:
        if not sales_table_exists(connection):
            return {
                "type": "error",
                "message": "هنوز فایل فروش آپلود نشده است.",
            }

        result = connection.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM sales WHERE sale_date = ?",
            [target_date],
        ).fetchone()
        total_sales = result[0] if result else 0
    finally:
        connection.close()

    return {
        "type": "text",
        "message": f"فروش تاریخ {target_date} برابر است با {format_number(total_sales)} افغانی.",
    }


def get_monthly_profit(args: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "text",
        "message": "سود این ماه (تستی) برابر است با ۴۵,۰۰۰ افغانی.",
    }


def get_top_debtors(args: dict[str, Any]) -> dict[str, Any]:
    try:
        limit = int(args.get("limit", 10))
    except (TypeError, ValueError):
        limit = 10

    rows = [
        ["احمد", 20000],
        ["محمود", 15000],
        ["علی", 12000],
    ]

    return {
        "type": "table",
        "columns": ["customer_name", "debt_amount"],
        "rows": rows[:limit],
    }


def get_inventory_status(args: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "table",
        "columns": ["product_name", "quantity"],
        "rows": [
            ["روتر", 12],
            ["کابل شبکه", 50],
            ["مودم", 8],
        ],
    }


def export_sales_report_excel(args: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "text",
        "message": "خروجی اکسل فروش در نسخه تست آماده‌سازی شد.",
    }


def download_last_export(args: dict[str, Any]) -> dict[str, Any]:
    files = [path for path in EXPORTS_DIR.iterdir() if path.is_file() and not path.name.startswith("~$")]
    if not files:
        return {
            "type": "error",
            "message": "هنوز هیچ فایل خروجی آماده‌ای وجود ندارد.",
        }

    latest_file = max(files, key=lambda item: item.stat().st_mtime)
    return {
        "type": "file",
        "message": "آخرین فایل خروجی آماده است.",
        "file_path": str(latest_file),
        "download_url": f"/api/download?path={latest_file.name}",
    }


def get_integration_status(args: dict[str, Any]) -> dict[str, Any]:
    integration_name = str(args.get("integration", "")).strip().lower()

    if integration_name:
        status = get_integration_status_by_name(integration_name)
        state_text = "متصل است" if status.get("available") else "متصل نیست"
        return {
            "type": "text",
            "message": f"{status.get('name', integration_name)}: {state_text}. {status.get('message', '')}",
            "integration": status,
        }

    statuses = get_all_integration_statuses()
    rows = []
    for integration_key, status in statuses.items():
        rows.append(
            [
                integration_key,
                status.get("name", integration_key),
                "متصل است" if status.get("available") else "متصل نیست",
                status.get("message", ""),
            ]
        )

    return {
        "type": "table",
        "columns": ["integration_key", "name", "status", "message"],
        "rows": rows,
    }


TOOL_DISPATCHER = {
    "get_today_sales": get_today_sales,
    "get_monthly_profit": get_monthly_profit,
    "get_top_debtors": get_top_debtors,
    "get_inventory_status": get_inventory_status,
    "export_sales_report_excel": export_sales_report_excel,
    "download_last_export": download_last_export,
    "get_integration_status": get_integration_status,
    **EXCEL_TOOL_FUNCTIONS,
    **QUICKBOOKS_TOOL_FUNCTIONS,
}

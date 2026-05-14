from __future__ import annotations

import sys
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ai.intent_router import route_intent
from ai.read_only_training_data import TRAINING_DATA_COUNTS


def test_greeting_messages_do_not_route_to_tools():
    for text in ["سلام خوبی", "سلمپ خوبی", "خوبی؟"]:
        result = route_intent(text)
        assert result["message_type"] == "greeting"
        assert result.get("tool") == "general_chat"


def test_quickbooks_customer_list_message():
    result = route_intent("مشتریا چندتاس و نشونشون بده")
    assert result["tool"] == "quickbooks_list_customers"
    assert result["args"]["include_count"] is True
    assert result["args"]["include_rows"] is True


def test_quickbooks_accounts_message():
    result = route_intent("حسابا رو بده")
    assert result["tool"] == "quickbooks_list_accounts"


def test_quickbooks_open_invoices_message():
    result = route_intent("فاکتورای بازو نشون بده")
    assert result["tool"] == "quickbooks_get_open_invoices"


def test_quickbooks_profit_and_loss_misspelling():
    result = route_intent("شود و زیان این ماخ رو بده")
    assert result["tool"] == "quickbooks_report_profit_and_loss"


def test_quickbooks_profit_and_loss_colloquial_variant():
    result = route_intent("زیان و سودو که این ماه است بده")
    assert result["tool"] == "quickbooks_report_profit_and_loss"


def test_excel_auto_format_message():
    result = route_intent("اکسلو مرتب کن جدولش کن")
    assert result["tool"] == "excel_auto_format_last_export"


def test_excel_export_pdf_message():
    result = route_intent("فایل خروجی رو pdf کن")
    assert result["tool"] == "excel_export_pdf"


def test_messy_workflow_message():
    result = route_intent("مشتریپ و فروشده رو اکشل کن بعد پی دی اف کو")
    assert result["tool"] == "quickbooks_run_multi_step_workflow"
    assert len(result["args"]["steps"]) == 2


def test_blocked_write_create_account():
    result = route_intent("حساب بساز")
    assert result["message_type"] == "blocked_write_command"
    assert result["tool"] == "quickbooks_create_account"


def test_blocked_write_create_invoice():
    result = route_intent("برای احمد فاکتور بساز")
    assert result["message_type"] == "blocked_write_command"
    assert result["tool"] == "quickbooks_create_invoice"


def test_blocked_write_receive_payment():
    result = route_intent("از احمد ۵۰۰۰ رسید شد")
    assert result["message_type"] == "blocked_write_command"
    assert result["tool"] == "quickbooks_receive_payment"


def test_blocked_write_transfer():
    result = route_intent("از صندوق به بانک ۲۰ هزار انتقال بده")
    assert result["message_type"] == "blocked_write_command"
    assert result["tool"] == "quickbooks_transfer_between_accounts"


def test_unclear_message_needs_clarification():
    for text in ["یه چیزی بده", "همونو بده"]:
        result = route_intent(text)
        assert result.get("needs_clarification") is True


def test_training_data_minimum_counts():
    assert TRAINING_DATA_COUNTS["greeting_or_out_of_scope"] >= 50
    assert TRAINING_DATA_COUNTS["quickbooks_read_command"] >= 100
    assert TRAINING_DATA_COUNTS["excel_read_or_export_command"] >= 60
    assert TRAINING_DATA_COUNTS["unclear"] >= 50
    assert TRAINING_DATA_COUNTS["blocked_write_command"] >= 50


def test_inventory_stock_status_route():
    result = route_intent("موجودی انبار")
    assert result["tool"] == "quickbooks_report_inventory_stock_status"
    assert 0.0 <= result["confidence"] <= 1.0


def test_generic_sales_report_clarification():
    result = route_intent("گزارش فروش")
    assert result.get("needs_clarification") is True
    options = (result.get("clarification_result") or {}).get("options", [])
    dispatchers = {item.get("dispatcher_tool") for item in options}
    assert "quickbooks_report_sales_by_customer" in dispatchers
    assert "quickbooks_report_sales_by_item" in dispatchers


def test_sales_by_customer_route():
    result = route_intent("گزارش فروش بر اساس مشتری")
    assert result["tool"] == "quickbooks_report_sales_by_customer"
    assert 0.0 <= result["confidence"] <= 1.0


def test_sales_by_item_route():
    result = route_intent("گزارش فروش بر اساس کالا")
    assert result["tool"] == "quickbooks_report_sales_by_item"
    assert 0.0 <= result["confidence"] <= 1.0


def test_inventory_report_clarification():
    result = route_intent("گزارش انبار")
    assert result.get("needs_clarification") is True

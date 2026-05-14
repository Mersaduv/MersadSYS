from __future__ import annotations

import sys
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ai.intent_router import route_intent


def test_customers_count_and_list():
    result = route_intent("مشتریا چندتاس و نشونشون بده")
    assert result["tool"] == "quickbooks_list_customers"
    assert result["args"].get("include_count") is True


def test_accounts_list():
    result = route_intent("حسابا رو بده")
    assert result["tool"] == "quickbooks_list_accounts"


def test_transfer_is_blocked_in_read_only():
    result = route_intent("از صندوق بزن به بانک ۲۰ هزار")
    assert result["message_type"] == "blocked_write_command"
    assert result["tool"] == "quickbooks_transfer_between_accounts"


def test_receive_payment_is_blocked_in_read_only():
    result = route_intent("از احمد ۵۰۰۰ رسید شد")
    assert result["message_type"] == "blocked_write_command"
    assert result["tool"] == "quickbooks_receive_payment"


def test_open_invoices():
    result = route_intent("فاکتورای بازو نشون بده")
    assert result["tool"] == "quickbooks_get_open_invoices"


def test_excel_auto_format():
    result = route_intent("اکسلو مرتب کن جدولش کن")
    assert result["tool"] == "excel_auto_format_last_export"


def test_excel_export_pdf():
    result = route_intent("فایل خروجی رو pdf کن")
    assert result["tool"] == "excel_export_pdf"


def test_workflow_export_then_pdf():
    result = route_intent("مشتری و فروشنده رو اکسل کن بعد پی دی اف کن")
    assert result["tool"] == "quickbooks_run_multi_step_workflow"
    assert len(result["args"].get("steps", [])) == 2


def test_unknown_or_clarification():
    result = route_intent("یه چیزی بده")
    assert result.get("needs_clarification") is True


def test_invoice_is_blocked_in_read_only():
    result = route_intent("برای احمد فاکتور بساز")
    assert result["message_type"] == "blocked_write_command"
    assert result["tool"] == "quickbooks_create_invoice"

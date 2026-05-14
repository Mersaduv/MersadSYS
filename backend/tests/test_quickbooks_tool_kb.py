from __future__ import annotations

import sys
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from agent.tool_kb import get_tool_by_id, list_implemented_tools, load_quickbooks_read_catalog, search_quickbooks_read_tools
from ai.intent_router import route_intent


def _top_result(query: str) -> dict:
    results = search_quickbooks_read_tools(query, top_k=5)
    assert results, f"No results for query: {query}"
    return results[0]


def test_catalog_loads():
    catalog = load_quickbooks_read_catalog()
    assert catalog["catalog_name"] == "quickbooks_read_only_catalog"
    assert len(catalog["operations"]) >= 50


def test_inventory_tool_kb_mapping_and_clamp():
    result = route_intent("موجودی انبار")
    assert result["tool"] == "quickbooks_report_inventory_stock_status"
    assert 0.0 <= result["confidence"] <= 1.0
    assert result["tool"] != "unknown"


def test_sales_report_is_ambiguous():
    result = route_intent("گزارش فروش")
    assert result.get("needs_clarification") is True
    options = (result.get("clarification_result") or {}).get("options", [])
    dispatchers = {item.get("dispatcher_tool") for item in options}
    assert "quickbooks_report_sales_by_customer" in dispatchers
    assert "quickbooks_report_sales_by_item" in dispatchers


def test_sales_by_customer_direct_route():
    result = route_intent("گزارش فروش بر اساس مشتری")
    assert result["tool"] == "quickbooks_report_sales_by_customer"
    assert 0.0 <= result["confidence"] <= 1.0


def test_sales_by_item_direct_route():
    result = route_intent("گزارش فروش بر اساس کالا")
    assert result["tool"] == "quickbooks_report_sales_by_item"
    assert 0.0 <= result["confidence"] <= 1.0


def test_inventory_report_is_ambiguous():
    result = route_intent("گزارش انبار")
    assert result.get("needs_clarification") is True
    options = (result.get("clarification_result") or {}).get("options", [])
    dispatchers = {item.get("dispatcher_tool") for item in options}
    assert "quickbooks_report_inventory_stock_status" in dispatchers
    assert "quickbooks_report_inventory_valuation" in dispatchers
    assert "quickbooks_list_inventory_items" in dispatchers


def test_unpaid_bills_route():
    result = route_intent("بیل‌های پرداخت نشده")
    assert result["tool"] == "quickbooks_get_unpaid_bills"


def test_open_invoices_action_class_is_not_create_invoice():
    result = route_intent("فاکتورهای باز")
    assert result["tool"] == "quickbooks_get_open_invoices"
    entities = (result.get("debug") or {}).get("entities", {})
    assert entities.get("action_class") != "create_invoice"


def test_vendors_route_and_confidence():
    result = route_intent("لیست فروشنده‌ها")
    assert result["tool"] == "quickbooks_list_vendors"
    assert 0.0 <= result["confidence"] <= 1.0


def test_balance_sheet_route_and_confidence():
    result = route_intent("بیلنس شیت امروز")
    assert result["tool"] == "quickbooks_report_balance_sheet"
    assert 0.0 <= result["confidence"] <= 1.0


def test_tool_kb_search_scores_are_clamped():
    for query in ["موجودی انبار", "گزارش فروش بر اساس مشتری", "بیلنس شیت امروز", "بیل‌های پرداخت نشده"]:
        for item in search_quickbooks_read_tools(query, top_k=5):
            assert 0.0 <= float(item["score"]) <= 1.0
            debug = item.get("debug", {})
            assert 0.0 <= float(debug.get("score_after_clamp", 0.0)) <= 1.0


def test_mapped_tool_runtime_implemented():
    item = get_tool_by_id("qb_inventory_stock_status_report")
    assert item is not None
    assert item["implemented_runtime"] is True
    assert item["mapped_dispatcher_tool"] == "quickbooks_report_inventory_stock_status"


def test_list_implemented_contains_inventory_report():
    implemented = list_implemented_tools()
    tool_ids = {item["tool_id"] for item in implemented}
    assert "qb_inventory_stock_status_report" in tool_ids


def test_purchase_report_is_ambiguous():
    result = route_intent("گزارش خرید")
    assert result.get("needs_clarification") is True
    options = (result.get("clarification_result") or {}).get("options", [])
    dispatchers = {item.get("dispatcher_tool") for item in options}
    assert "quickbooks_report_purchase_by_vendor" in dispatchers
    assert "quickbooks_report_purchase_by_item" in dispatchers

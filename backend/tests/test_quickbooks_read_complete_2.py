from __future__ import annotations

import sys
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from agent.tool_implementation_map import CATALOG_TO_DISPATCHER_TOOL
from ai.intent_router import route_intent
from integrations import quickbooks_tools


def _mock_report(columns: list[str], rows: list[list[str]]) -> str:
    col_xml = "".join(
        f'<ColDesc colID="{index}"><ColTitle value="{title}" /><ColType>Text</ColType></ColDesc>'
        for index, title in enumerate(columns, start=1)
    )
    row_xml_parts: list[str] = []
    for row in rows:
        cells = "".join(
            f'<ColData colID="{index}" value="{value}" />'
            for index, value in enumerate(row, start=1)
        )
        row_xml_parts.append(f"<DataRow>{cells}</DataRow>")
    row_xml = "".join(row_xml_parts)
    return f"""<?xml version="1.0"?>
<QBXML><QBXMLMsgsRs><GeneralSummaryReportQueryRs statusCode="0"><ReportRet>
{col_xml}
<ReportData>{row_xml}</ReportData>
</ReportRet></GeneralSummaryReportQueryRs></QBXMLMsgsRs></QBXML>"""


def _mock_detail_report(columns: list[str], rows: list[list[str]], report_tag: str = "GeneralDetailReportQueryRs") -> str:
    col_xml = "".join(
        f'<ColDesc colID="{index}"><ColTitle value="{title}" /><ColType>Text</ColType></ColDesc>'
        for index, title in enumerate(columns, start=1)
    )
    row_xml = "".join(
        "<DataRow>" + "".join(f'<ColData colID="{index}" value="{value}" />' for index, value in enumerate(row, start=1)) + "</DataRow>"
        for row in rows
    )
    return f"""<?xml version="1.0"?>
<QBXML><QBXMLMsgsRs><{report_tag} statusCode="0"><ReportRet>
{col_xml}
<ReportData>{row_xml}</ReportData>
</ReportRet></{report_tag}></QBXMLMsgsRs></QBXML>"""


def _mock_qbxml_response(qbxml: str) -> dict:
    if "InvoiceQueryRq" in qbxml:
        return {
            "ok": True,
            "xml": """<?xml version="1.0"?>
<QBXML><QBXMLMsgsRs><InvoiceQueryRs statusCode="0"><InvoiceRet>
<TxnID>INV-1</TxnID><RefNumber>1001</RefNumber><CustomerRef><FullName>Ahmad</FullName></CustomerRef>
<TxnDate>2026-04-10</TxnDate><DueDate>2026-04-25</DueDate><TotalAmount>12000</TotalAmount><BalanceRemaining>3000</BalanceRemaining><IsPaid>false</IsPaid>
<InvoiceLineRet><ItemRef><FullName>مودم</FullName></ItemRef><Desc>مودم</Desc><Quantity>3</Quantity><Rate>4000</Rate><Amount>12000</Amount></InvoiceLineRet>
</InvoiceRet></InvoiceQueryRs></QBXMLMsgsRs></QBXML>""",
        }
    if "SalesOrderQueryRq" in qbxml:
        return {
            "ok": True,
            "xml": """<?xml version="1.0"?>
<QBXML><QBXMLMsgsRs><SalesOrderQueryRs statusCode="0"><SalesOrderRet>
<TxnID>SO-1</TxnID><RefNumber>SO-100</RefNumber><CustomerRef><FullName>Mahmood</FullName></CustomerRef>
<TxnDate>2026-04-11</TxnDate><TotalAmount>15000</TotalAmount><IsFullyInvoiced>false</IsFullyInvoiced>
</SalesOrderRet></SalesOrderQueryRs></QBXMLMsgsRs></QBXML>""",
        }
    if "CreditMemoQueryRq" in qbxml:
        return {
            "ok": True,
            "xml": """<?xml version="1.0"?>
<QBXML><QBXMLMsgsRs><CreditMemoQueryRs statusCode="0"><CreditMemoRet>
<TxnID>CM-1</TxnID><RefNumber>CM-11</RefNumber><CustomerRef><FullName>Ahmad</FullName></CustomerRef>
<TxnDate>2026-04-12</TxnDate><TotalAmount>900</TotalAmount><RemainingCredit>400</RemainingCredit>
</CreditMemoRet></CreditMemoQueryRs></QBXMLMsgsRs></QBXML>""",
        }
    if "ItemReceiptQueryRq" in qbxml:
        return {
            "ok": True,
            "xml": """<?xml version="1.0"?>
<QBXML><QBXMLMsgsRs><ItemReceiptQueryRs statusCode="0"><ItemReceiptRet>
<TxnID>IR-1</TxnID><RefNumber>IR-3</RefNumber><VendorRef><FullName>Vendor A</FullName></VendorRef>
<TxnDate>2026-04-13</TxnDate><TotalAmount>5200</TotalAmount>
</ItemReceiptRet></ItemReceiptQueryRs></QBXMLMsgsRs></QBXML>""",
        }
    if "CheckQueryRq" in qbxml:
        return {
            "ok": True,
            "xml": """<?xml version="1.0"?>
<QBXML><QBXMLMsgsRs><CheckQueryRs statusCode="0"><CheckRet>
<TxnID>CHK-1</TxnID><RefNumber>500</RefNumber><PayeeEntityRef><FullName>Vendor B</FullName></PayeeEntityRef>
<TxnDate>2026-04-14</TxnDate><Amount>2300</Amount><AccountRef><FullName>Bank</FullName></AccountRef>
</CheckRet></CheckQueryRs></QBXMLMsgsRs></QBXML>""",
        }
    if "DepositQueryRq" in qbxml:
        return {
            "ok": True,
            "xml": """<?xml version="1.0"?>
<QBXML><QBXMLMsgsRs><DepositQueryRs statusCode="0"><DepositRet>
<TxnID>DEP-1</TxnID><TxnDate>2026-04-15</TxnDate><DepositToAccountRef><FullName>Main Bank</FullName></DepositToAccountRef><TotalAmount>8000</TotalAmount>
</DepositRet></DepositQueryRs></QBXMLMsgsRs></QBXML>""",
        }
    if "TransferQueryRq" in qbxml:
        return {
            "ok": True,
            "xml": """<?xml version="1.0"?>
<QBXML><QBXMLMsgsRs><TransferQueryRs statusCode="0"><TransferRet>
<TxnID>TR-1</TxnID><TxnDate>2026-04-16</TxnDate><FromAccountRef><FullName>Cash</FullName></FromAccountRef>
<ToAccountRef><FullName>Bank</FullName></ToAccountRef><Amount>20000</Amount><Memo>Move funds</Memo>
</TransferRet></TransferQueryRs></QBXMLMsgsRs></QBXML>""",
        }
    if "CreditCardChargeQueryRq" in qbxml:
        return {
            "ok": True,
            "xml": """<?xml version="1.0"?>
<QBXML><QBXMLMsgsRs><CreditCardChargeQueryRs statusCode="0"><CreditCardChargeRet>
<TxnID>CCC-1</TxnID><RefNumber>CC-11</RefNumber><PayeeEntityRef><FullName>Fuel Station</FullName></PayeeEntityRef>
<TxnDate>2026-04-17</TxnDate><Amount>600</Amount><AccountRef><FullName>Visa</FullName></AccountRef>
</CreditCardChargeRet></CreditCardChargeQueryRs></QBXMLMsgsRs></QBXML>""",
        }
    if "CreditCardCreditQueryRq" in qbxml:
        return {
            "ok": True,
            "xml": """<?xml version="1.0"?>
<QBXML><QBXMLMsgsRs><CreditCardCreditQueryRs statusCode="0"><CreditCardCreditRet>
<TxnID>CCR-1</TxnID><RefNumber>CR-9</RefNumber><PayeeEntityRef><FullName>Fuel Station</FullName></PayeeEntityRef>
<TxnDate>2026-04-18</TxnDate><Amount>150</Amount><AccountRef><FullName>Visa</FullName></AccountRef>
</CreditCardCreditRet></CreditCardCreditQueryRs></QBXMLMsgsRs></QBXML>""",
        }
    if "ClassQueryRq" in qbxml:
        return {"ok": True, "xml": """<?xml version="1.0"?><QBXML><QBXMLMsgsRs><ClassQueryRs statusCode="0"><ClassRet><ListID>CLS-1</ListID><FullName>North</FullName><Name>North</Name><IsActive>true</IsActive></ClassRet></ClassQueryRs></QBXMLMsgsRs></QBXML>"""}
    if "TermsQueryRq" in qbxml:
        return {"ok": True, "xml": """<?xml version="1.0"?><QBXML><QBXMLMsgsRs><TermsQueryRs statusCode="0"><StandardTermsRet><ListID>TERM-1</ListID><Name>Net 30</Name><IsActive>true</IsActive></StandardTermsRet></TermsQueryRs></QBXMLMsgsRs></QBXML>"""}
    if "PaymentMethodQueryRq" in qbxml:
        return {"ok": True, "xml": """<?xml version="1.0"?><QBXML><QBXMLMsgsRs><PaymentMethodQueryRs statusCode="0"><PaymentMethodRet><ListID>PM-1</ListID><Name>Cash</Name><IsActive>true</IsActive></PaymentMethodRet></PaymentMethodQueryRs></QBXMLMsgsRs></QBXML>"""}
    if "SalesRepQueryRq" in qbxml:
        return {"ok": True, "xml": """<?xml version="1.0"?><QBXML><QBXMLMsgsRs><SalesRepQueryRs statusCode="0"><SalesRepRet><ListID>SR-1</ListID><Initial>AR</Initial><IsActive>true</IsActive><SalesRepEntityRef><FullName>Ahmad Rep</FullName></SalesRepEntityRef></SalesRepRet></SalesRepQueryRs></QBXMLMsgsRs></QBXML>"""}
    if "CustomerTypeQueryRq" in qbxml:
        return {"ok": True, "xml": """<?xml version="1.0"?><QBXML><QBXMLMsgsRs><CustomerTypeQueryRs statusCode="0"><CustomerTypeRet><ListID>CT-1</ListID><Name>Retail</Name><FullName>Retail</FullName><IsActive>true</IsActive></CustomerTypeRet></CustomerTypeQueryRs></QBXMLMsgsRs></QBXML>"""}
    if "VendorTypeQueryRq" in qbxml:
        return {"ok": True, "xml": """<?xml version="1.0"?><QBXML><QBXMLMsgsRs><VendorTypeQueryRs statusCode="0"><VendorTypeRet><ListID>VT-1</ListID><Name>Supplier</Name><FullName>Supplier</FullName><IsActive>true</IsActive></VendorTypeRet></VendorTypeQueryRs></QBXMLMsgsRs></QBXML>"""}
    if "PriceLevelQueryRq" in qbxml:
        return {"ok": True, "xml": """<?xml version="1.0"?><QBXML><QBXMLMsgsRs><PriceLevelQueryRs statusCode="0"><PriceLevelRet><ListID>PL-1</ListID><Name>Wholesale</Name><IsActive>true</IsActive><PriceLevelType>FixedPercentage</PriceLevelType></PriceLevelRet></PriceLevelQueryRs></QBXMLMsgsRs></QBXML>"""}
    if "GeneralSummaryReportQueryRq" in qbxml and "TrialBalance" in qbxml:
        return {"ok": True, "xml": _mock_report(["Account", "Amount"], [["Cash", "10000"]])}
    if "GeneralSummaryReportQueryRq" in qbxml and "CustomerBalanceSummary" in qbxml:
        return {"ok": True, "xml": _mock_report(["Customer", "Balance"], [["Ahmad", "5000"]])}
    if "GeneralSummaryReportQueryRq" in qbxml and "VendorBalanceSummary" in qbxml:
        return {"ok": True, "xml": _mock_report(["Vendor", "Balance"], [["Vendor A", "2200"]])}
    if "GeneralSummaryReportQueryRq" in qbxml and "PurchaseByVendorSummary" in qbxml:
        return {"ok": True, "xml": _mock_report(["Vendor", "Amount"], [["Vendor A", "7000"]])}
    if "GeneralSummaryReportQueryRq" in qbxml and "PurchaseByItemSummary" in qbxml:
        return {"ok": True, "xml": _mock_report(["Item", "Amount"], [["Router", "4300"]])}
    if "GeneralDetailReportQueryRq" in qbxml and "AuditTrail" in qbxml:
        return {"ok": True, "xml": _mock_detail_report(["Date", "Txn Type", "Memo"], [["2026-04-19", "Invoice", "Changed"]])}
    return {"ok": False, "error": f"Unhandled mock request: {qbxml}"}


def test_phase_two_routing_examples():
    expected = {
        "لیست فاکتورها": "quickbooks_list_invoices",
        "جزئیات فاکتور 1001": "quickbooks_get_invoice",
        "سفارش‌های فروش": "quickbooks_list_sales_orders",
        "credit memo ها": "quickbooks_list_credit_memos",
        "رسیدهای کالا": "quickbooks_list_item_receipts",
        "چک‌ها": "quickbooks_list_checks",
        "واریزی‌ها": "quickbooks_list_deposits",
        "انتقال‌های حساب": "quickbooks_list_transfers",
        "روش‌های پرداخت": "quickbooks_list_payment_methods",
        "نماینده‌های فروش": "quickbooks_list_sales_reps",
        "تراز آزمایشی": "quickbooks_report_trial_balance",
        "خلاصه مانده مشتری‌ها": "quickbooks_report_customer_balance_summary",
        "خلاصه مانده فروشنده‌ها": "quickbooks_report_vendor_balance_summary",
        "خرید بر اساس فروشنده": "quickbooks_report_purchase_by_vendor",
        "خرید بر اساس کالا": "quickbooks_report_purchase_by_item",
        "audit trail": "quickbooks_report_audit_trail",
    }
    for text, tool in expected.items():
        result = route_intent(text)
        assert result["tool"] == tool
        assert 0.0 <= result["confidence"] <= 1.0


def test_ambiguous_purchase_report_triggers_clarification():
    result = route_intent("گزارش خرید")
    assert result.get("needs_clarification") is True
    options = (result.get("clarification_result") or {}).get("options", [])
    dispatchers = {item.get("dispatcher_tool") for item in options}
    assert "quickbooks_report_purchase_by_vendor" in dispatchers
    assert "quickbooks_report_purchase_by_item" in dispatchers


def test_ambiguous_balance_report_triggers_clarification():
    result = route_intent("گزارش مانده")
    assert result.get("needs_clarification") is True
    options = (result.get("clarification_result") or {}).get("options", [])
    dispatchers = {item.get("dispatcher_tool") for item in options}
    assert "quickbooks_report_customer_balance_summary" in dispatchers
    assert "quickbooks_report_vendor_balance_summary" in dispatchers
    assert "quickbooks_report_trial_balance" in dispatchers


def test_new_catalog_mappings_exist():
    expected = {
        "qb_classes_read": "quickbooks_list_classes",
        "qb_terms_read": "quickbooks_list_terms",
        "qb_payment_methods_read": "quickbooks_list_payment_methods",
        "qb_sales_reps_read": "quickbooks_list_sales_reps",
        "qb_customer_types_read": "quickbooks_list_customer_types",
        "qb_vendor_types_read": "quickbooks_list_vendor_types",
        "qb_price_levels_read": "quickbooks_list_price_levels",
        "qb_credit_memos_read": "quickbooks_list_credit_memos",
        "qb_sales_orders_read": "quickbooks_list_sales_orders",
        "qb_item_receipts_read": "quickbooks_list_item_receipts",
        "qb_checks_read": "quickbooks_list_checks",
        "qb_deposits_read": "quickbooks_list_deposits",
        "qb_credit_card_charges_read": "quickbooks_list_credit_card_charges",
    }
    for tool_id, dispatcher in expected.items():
        assert CATALOG_TO_DISPATCHER_TOOL[tool_id] == dispatcher


def test_quickbooks_phase_two_read_tools(monkeypatch):
    monkeypatch.setattr(quickbooks_tools, "process_qbxml_request", _mock_qbxml_response)

    invoices = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_list_invoices"]({})
    assert invoices["rows"][0][1] == "1001"
    assert invoices["rows"][0][-1] == "false"

    invoice_detail = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_get_invoice"]({"ref_number": "1001"})
    assert invoice_detail["type"] == "table"
    assert invoice_detail["rows"][0][2] == "Ahmad"
    assert invoice_detail["rows"][0][5] == "مودم"

    sales_orders = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_list_sales_orders"]({})
    assert sales_orders["rows"][0][1] == "SO-100"

    credit_memos = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_list_credit_memos"]({})
    assert credit_memos["rows"][0][-1] == "400"

    item_receipts = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_list_item_receipts"]({})
    assert item_receipts["rows"][0][2] == "Vendor A"

    checks = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_list_checks"]({})
    assert checks["rows"][0][2] == "Vendor B"

    deposits = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_list_deposits"]({})
    assert deposits["rows"][0][2] == "Main Bank"

    transfers = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_list_transfers"]({})
    assert transfers["rows"][0][2] == "Cash"
    assert transfers["rows"][0][3] == "Bank"

    charges = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_list_credit_card_charges"]({})
    assert charges["rows"][0][2] == "Fuel Station"

    credits = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_list_credit_card_credits"]({})
    assert credits["rows"][0][2] == "Fuel Station"

    classes = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_list_classes"]({})
    assert classes["rows"][0][1] == "North"

    terms = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_list_terms"]({})
    assert terms["rows"][0][1] == "Net 30"

    payment_methods = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_list_payment_methods"]({})
    assert payment_methods["rows"][0][1] == "Cash"

    sales_reps = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_list_sales_reps"]({})
    assert sales_reps["rows"][0][3] == "Ahmad Rep"

    customer_types = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_list_customer_types"]({})
    assert customer_types["rows"][0][1] == "Retail"

    vendor_types = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_list_vendor_types"]({})
    assert vendor_types["rows"][0][1] == "Supplier"

    price_levels = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_list_price_levels"]({})
    assert price_levels["rows"][0][3] == "FixedPercentage"

    trial_balance = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_report_trial_balance"]({})
    assert trial_balance["rows"][0][0] == "Cash"

    customer_balance_summary = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_report_customer_balance_summary"]({})
    assert customer_balance_summary["rows"][0][0] == "Ahmad"

    vendor_balance_summary = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_report_vendor_balance_summary"]({})
    assert vendor_balance_summary["rows"][0][0] == "Vendor A"

    purchase_by_vendor = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_report_purchase_by_vendor"]({})
    assert purchase_by_vendor["rows"][0][0] == "Vendor A"

    purchase_by_item = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_report_purchase_by_item"]({})
    assert purchase_by_item["rows"][0][0] == "Router"

    audit_trail = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_report_audit_trail"]({})
    assert audit_trail["rows"][0][1] == "Invoice"

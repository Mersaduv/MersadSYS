from __future__ import annotations

import sys
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ai.intent_router import route_intent
from integrations import quickbooks_tools


def _mock_qbxml_response(qbxml: str) -> dict:
    if "BillQueryRq" in qbxml:
        return {
            "ok": True,
            "xml": """<?xml version="1.0"?>
<QBXML><QBXMLMsgsRs><BillQueryRs statusCode="0"><BillRet>
<TxnID>BILL-1</TxnID><RefNumber>1001</RefNumber><VendorRef><FullName>Vendor A</FullName></VendorRef>
<TxnDate>2026-04-01</TxnDate><DueDate>2026-04-15</DueDate><BalanceRemaining>2500</BalanceRemaining><TotalAmount>5000</TotalAmount>
</BillRet></BillQueryRs></QBXMLMsgsRs></QBXML>""",
        }
    if "SalesReceiptQueryRq" in qbxml:
        return {
            "ok": True,
            "xml": """<?xml version="1.0"?>
<QBXML><QBXMLMsgsRs><SalesReceiptQueryRs statusCode="0"><SalesReceiptRet>
<TxnID>SR-1</TxnID><RefNumber>SR-100</RefNumber><CustomerRef><FullName>Ahmad</FullName></CustomerRef>
<TxnDate>2026-04-02</TxnDate><TotalAmount>7200</TotalAmount>
</SalesReceiptRet></SalesReceiptQueryRs></QBXMLMsgsRs></QBXML>""",
        }
    if "ReceivePaymentQueryRq" in qbxml:
        return {
            "ok": True,
            "xml": """<?xml version="1.0"?>
<QBXML><QBXMLMsgsRs><ReceivePaymentQueryRs statusCode="0"><ReceivePaymentRet>
<TxnID>PMT-1</TxnID><CustomerRef><FullName>Ahmad</FullName></CustomerRef>
<TxnDate>2026-04-03</TxnDate><TotalAmount>5000</TotalAmount><PaymentMethodRef><FullName>Cash</FullName></PaymentMethodRef>
</ReceivePaymentRet></ReceivePaymentQueryRs></QBXMLMsgsRs></QBXML>""",
        }
    if "PurchaseOrderQueryRq" in qbxml:
        return {
            "ok": True,
            "xml": """<?xml version="1.0"?>
<QBXML><QBXMLMsgsRs><PurchaseOrderQueryRs statusCode="0"><PurchaseOrderRet>
<TxnID>PO-1</TxnID><RefNumber>PO-99</RefNumber><VendorRef><FullName>Vendor B</FullName></VendorRef>
<TxnDate>2026-04-04</TxnDate><TotalAmount>12000</TotalAmount><IsFullyReceived>false</IsFullyReceived>
</PurchaseOrderRet></PurchaseOrderQueryRs></QBXMLMsgsRs></QBXML>""",
        }
    if "EstimateQueryRq" in qbxml:
        return {
            "ok": True,
            "xml": """<?xml version="1.0"?>
<QBXML><QBXMLMsgsRs><EstimateQueryRs statusCode="0"><EstimateRet>
<TxnID>EST-1</TxnID><RefNumber>EST-22</RefNumber><CustomerRef><FullName>Mahmood</FullName></CustomerRef>
<TxnDate>2026-04-05</TxnDate><TotalAmount>9800</TotalAmount>
</EstimateRet></EstimateQueryRs></QBXMLMsgsRs></QBXML>""",
        }
    if "JournalEntryQueryRq" in qbxml:
        return {
            "ok": True,
            "xml": """<?xml version="1.0"?>
<QBXML><QBXMLMsgsRs><JournalEntryQueryRs statusCode="0"><JournalEntryRet>
<TxnID>JE-1</TxnID><RefNumber>JE-7</RefNumber><TxnDate>2026-04-06</TxnDate><Memo>Monthly adjustment</Memo>
<JournalDebitLine><Amount>1000</Amount></JournalDebitLine>
<JournalDebitLine><Amount>250</Amount></JournalDebitLine>
<JournalCreditLine><Amount>1250</Amount></JournalCreditLine>
</JournalEntryRet></JournalEntryQueryRs></QBXMLMsgsRs></QBXML>""",
        }
    if "ItemInventoryQueryRq" in qbxml:
        return {
            "ok": True,
            "xml": """<?xml version="1.0"?>
<QBXML><QBXMLMsgsRs><ItemInventoryQueryRs statusCode="0"><ItemInventoryRet>
<ListID>INV-1</ListID><FullName>Router Pro</FullName><Name>Router Pro</Name><IsActive>true</IsActive>
<QuantityOnHand>12</QuantityOnHand><AverageCost>4100</AverageCost><SalesPrice>5200</SalesPrice>
</ItemInventoryRet></ItemInventoryQueryRs></QBXMLMsgsRs></QBXML>""",
        }
    if "CustomerQueryRq" in qbxml:
        return {
            "ok": True,
            "xml": """<?xml version="1.0"?>
<QBXML><QBXMLMsgsRs><CustomerQueryRs statusCode="0">
<CustomerRet><FullName>Ahmad</FullName><Balance>5000</Balance></CustomerRet>
<CustomerRet><FullName>Mahmood</FullName><Balance>1200</Balance></CustomerRet>
</CustomerQueryRs></QBXMLMsgsRs></QBXML>""",
        }
    if "VendorQueryRq" in qbxml:
        return {
            "ok": True,
            "xml": """<?xml version="1.0"?>
<QBXML><QBXMLMsgsRs><VendorQueryRs statusCode="0">
<VendorRet><FullName>Vendor A</FullName><Balance>2200</Balance></VendorRet>
<VendorRet><FullName>Vendor B</FullName><Balance>1500</Balance></VendorRet>
</VendorQueryRs></QBXMLMsgsRs></QBXML>""",
        }
    if "GeneralDetailReportQueryRq" in qbxml and "GeneralLedger" in qbxml:
        assert "ThisMonth" in qbxml
        return {
            "ok": True,
            "xml": """<?xml version="1.0"?>
<QBXML><QBXMLMsgsRs><GeneralDetailReportQueryRs statusCode="0"><ReportRet>
<ColDesc colID="1"><ColTitle value="Date" /><ColType>Date</ColType></ColDesc>
<ColDesc colID="2"><ColTitle value="Name" /><ColType>Name</ColType></ColDesc>
<ReportData><DataRow><ColData colID="1" value="2026-04-01" /><ColData colID="2" value="Opening Balance" /></DataRow></ReportData>
</ReportRet></GeneralDetailReportQueryRs></QBXMLMsgsRs></QBXML>""",
        }
    if "GeneralDetailReportQueryRq" in qbxml and "TxnListByDate" in qbxml:
        assert "ThisMonth" in qbxml
        return {
            "ok": True,
            "xml": """<?xml version="1.0"?>
<QBXML><QBXMLMsgsRs><GeneralDetailReportQueryRs statusCode="0"><ReportRet>
<ColDesc colID="1"><ColTitle value="Date" /><ColType>Date</ColType></ColDesc>
<ColDesc colID="2"><ColTitle value="Txn Type" /><ColType>TxnType</ColType></ColDesc>
<ReportData><DataRow><ColData colID="1" value="2026-04-03" /><ColData colID="2" value="Invoice" /></DataRow></ReportData>
</ReportRet></GeneralDetailReportQueryRs></QBXMLMsgsRs></QBXML>""",
        }
    return {"ok": False, "error": f"Unhandled mock request: {qbxml}"}


def test_read_only_routing_examples():
    expected = {
        "لیست بیل‌ها": "quickbooks_list_bills",
        "رسیدهای فروش را نشان بده": "quickbooks_list_sales_receipts",
        "پرداخت‌های مشتری‌ها": "quickbooks_list_payments",
        "سفارش‌های خرید": "quickbooks_list_purchase_orders",
        "تخمین‌ها": "quickbooks_list_estimates",
        "ژورنال‌ها": "quickbooks_list_journal_entries",
        "آیتم‌های انبار": "quickbooks_list_inventory_items",
        "دفتر کل این ماه": "quickbooks_report_general_ledger",
        "تراکنش‌های این ماه": "quickbooks_report_transaction_list_by_date",
        "مانده مشتری‌ها": "quickbooks_get_customer_balance",
        "مانده فروشنده‌ها": "quickbooks_get_vendor_balance",
    }
    for text, tool in expected.items():
        result = route_intent(text)
        assert result["tool"] == tool


def test_quickbooks_new_read_tools(monkeypatch):
    monkeypatch.setattr(quickbooks_tools, "process_qbxml_request", _mock_qbxml_response)

    bills = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_list_bills"]({})
    assert bills["columns"] == ["TxnID", "RefNumber", "VendorName", "TxnDate", "DueDate", "AmountDue", "TotalAmount"]
    assert bills["rows"][0][0] == "BILL-1"
    assert bills["rows"][0][5] == "2500"

    sales_receipts = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_list_sales_receipts"]({})
    assert sales_receipts["rows"][0][2] == "Ahmad"

    payments = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_list_payments"]({})
    assert payments["columns"] == ["TxnID", "CustomerName", "TxnDate", "TotalAmount", "PaymentMethod"]
    assert payments["rows"][0][-1] == "Cash"

    purchase_orders = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_list_purchase_orders"]({})
    assert purchase_orders["rows"][0][1] == "PO-99"

    estimates = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_list_estimates"]({})
    assert estimates["rows"][0][2] == "Mahmood"

    journals = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_list_journal_entries"]({})
    assert journals["rows"][0][4] == "1250"
    assert journals["rows"][0][5] == "1250"

    inventory_items = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_list_inventory_items"]({})
    assert inventory_items["columns"] == ["ListID", "FullName", "Name", "IsActive", "QuantityOnHand", "AverageCost", "SalesPrice"]
    assert inventory_items["rows"][0][4] == "12"

    general_ledger = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_report_general_ledger"]({})
    assert general_ledger["type"] == "table"
    assert general_ledger["rows"][0][1] == "Opening Balance"

    txn_list = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_report_transaction_list_by_date"]({})
    assert txn_list["type"] == "table"
    assert txn_list["rows"][0][1] == "Invoice"

    customer_balance_all = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_get_customer_balance"]({})
    assert len(customer_balance_all["rows"]) == 2

    customer_balance_one = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_get_customer_balance"]({"customer_name": "Ahmad"})
    assert customer_balance_one["rows"] == [["Ahmad", "5000"]]

    vendor_balance_one = quickbooks_tools.QUICKBOOKS_TOOL_FUNCTIONS["quickbooks_get_vendor_balance"]({"vendor_name": "Vendor B"})
    assert vendor_balance_one["rows"] == [["Vendor B", "1500"]]

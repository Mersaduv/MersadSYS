from datetime import datetime
from pathlib import Path
import subprocess
from typing import Any, Dict, List, Tuple
from xml.etree import ElementTree as ET

import pandas as pd

from db import EXPORTS_DIR

from .office_integration import get_pywin32_modules

QUICKBOOKS_ERROR_MESSAGE = (
    "QuickBooks به سیستم متصل نیست یا SDK آن در دسترس نیست. لطفاً QuickBooks Desktop و "
    "company file را باز کنید و اتصال را دوباره بررسی کنید."
)

CUSTOMER_VENDOR_FIELDS = [
    "ListID",
    "FullName",
    "Name",
    "IsActive",
    "CompanyName",
    "Phone",
    "Email",
    "TimeCreated",
    "TimeModified",
]

CUSTOMER_VENDOR_QUERY_XML = """<?xml version="1.0"?>
<?qbxml version="13.0"?>
<QBXML>
  <QBXMLMsgsRq onError="continueOnError">
    <CustomerQueryRq requestID="1">
      <ActiveStatus>All</ActiveStatus>
      <IncludeRetElement>ListID</IncludeRetElement>
      <IncludeRetElement>TimeCreated</IncludeRetElement>
      <IncludeRetElement>TimeModified</IncludeRetElement>
      <IncludeRetElement>Name</IncludeRetElement>
      <IncludeRetElement>FullName</IncludeRetElement>
      <IncludeRetElement>IsActive</IncludeRetElement>
      <IncludeRetElement>CompanyName</IncludeRetElement>
      <IncludeRetElement>Phone</IncludeRetElement>
      <IncludeRetElement>Email</IncludeRetElement>
    </CustomerQueryRq>
    <VendorQueryRq requestID="2">
      <ActiveStatus>All</ActiveStatus>
      <IncludeRetElement>ListID</IncludeRetElement>
      <IncludeRetElement>TimeCreated</IncludeRetElement>
      <IncludeRetElement>TimeModified</IncludeRetElement>
      <IncludeRetElement>Name</IncludeRetElement>
      <IncludeRetElement>FullName</IncludeRetElement>
      <IncludeRetElement>IsActive</IncludeRetElement>
      <IncludeRetElement>CompanyName</IncludeRetElement>
      <IncludeRetElement>Phone</IncludeRetElement>
      <IncludeRetElement>Email</IncludeRetElement>
    </VendorQueryRq>
  </QBXMLMsgsRq>
</QBXML>
"""


def detect_quickbooks() -> Dict[str, Any]:
    """فقط وجود Request Processor را بررسی می‌کند."""
    pythoncom, win32_client = get_pywin32_modules()
    if not pythoncom or not win32_client:
        return {
            "installed": False,
            "available": False,
            "message": "کتابخانه pywin32 برای QuickBooks نصب نشده است.",
        }

    try:
        pythoncom.CoInitialize()
        request_processor = win32_client.Dispatch("QBXMLRP2.RequestProcessor")
        process_running = is_quickbooks_process_running()
        return {
            "installed": True,
            "available": True,
            "company_open": process_running,
            "message": (
                "QuickBooks SDK / Request Processor در دسترس است."
                if process_running
                else "QuickBooks SDK / Request Processor در دسترس است، اما خود QuickBooks Desktop باز نیست."
            ),
        }
    except Exception:
        return {
            "installed": False,
            "available": False,
            "message": "QuickBooks Desktop SDK یا Request Processor پیدا نشد.",
        }
    finally:
        try:
            request_processor = None
        except Exception:
            pass
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass


def build_quickbooks_unavailable_error() -> Dict[str, Any]:
    return {
        "type": "error",
        "message": QUICKBOOKS_ERROR_MESSAGE,
    }


def is_quickbooks_process_running() -> bool:
    """بررسی می‌کند که خود برنامه QuickBooks Desktop باز است یا نه."""
    try:
        result = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        process_output = result.stdout.upper()
        quickbooks_markers = [
            '"QBW.EXE"',
            '"QBW32.EXE"',
            '"QBW"',
            '"QBW32"',
        ]
        return any(marker in process_output for marker in quickbooks_markers)
    except Exception:
        return False


def get_qbxml_constants(win32_client) -> Tuple[int, int]:
    """ثابت‌های لازم QuickBooks را از COM می‌گیرد و در صورت نبود fallback امن می‌دهد."""
    constants = getattr(win32_client, "constants", None)
    qb_file_mode = getattr(constants, "qbFileOpenDoNotCare", 0)
    local_connection = getattr(constants, "localQBD", 1)
    return qb_file_mode, local_connection


def safe_open_connection(request_processor, app_name: str, local_connection: int) -> None:
    """اگر OpenConnection2 جواب نداد، fallback ساده‌تر را امتحان می‌کند."""
    try:
        request_processor.OpenConnection2("", app_name, local_connection)
    except Exception:
        request_processor.OpenConnection("", app_name)


def parse_entity_records(xml_response: str, tag_name: str) -> List[Dict[str, str]]:
    root = ET.fromstring(xml_response)
    rows: List[Dict[str, str]] = []

    for element in root.findall(f".//{tag_name}"):
        row: Dict[str, str] = {}
        for field_name in CUSTOMER_VENDOR_FIELDS:
            field_value = element.findtext(field_name, default="")
            row[field_name] = field_value or ""
        rows.append(row)

    return rows


def export_quickbooks_rows(customers: List[Dict[str, str]], vendors: List[Dict[str, str]]) -> Path:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = EXPORTS_DIR / f"quickbooks_customers_vendors_{timestamp}.xlsx"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    customers_df = pd.DataFrame(customers, columns=CUSTOMER_VENDOR_FIELDS)
    vendors_df = pd.DataFrame(vendors, columns=CUSTOMER_VENDOR_FIELDS)

    with pd.ExcelWriter(output_path, engine="xlsxwriter") as writer:
        customers_df.to_excel(writer, sheet_name="Customers", index=False)
        vendors_df.to_excel(writer, sheet_name="Vendors", index=False)

    return output_path


def quickbooks_export_customers_vendors_excel(args: Dict[str, Any]) -> Dict[str, Any]:
    """مشتری‌ها و فروشنده‌ها را فقط به صورت read-only از QuickBooks می‌خواند."""
    detection = detect_quickbooks()
    if not detection.get("available"):
        return build_quickbooks_unavailable_error()

    pythoncom, win32_client = get_pywin32_modules()
    if not pythoncom or not win32_client:
        return build_quickbooks_unavailable_error()

    request_processor = None
    session_ticket = None

    try:
        pythoncom.CoInitialize()
        request_processor = win32_client.Dispatch("QBXMLRP2.RequestProcessor")
        qb_file_mode, local_connection = get_qbxml_constants(win32_client)
        safe_open_connection(request_processor, "Chat Company", local_connection)
        session_ticket = request_processor.BeginSession("", qb_file_mode)
        response_xml = request_processor.ProcessRequest(session_ticket, CUSTOMER_VENDOR_QUERY_XML)

        customers = parse_entity_records(response_xml, "CustomerRet")
        vendors = parse_entity_records(response_xml, "VendorRet")
        exported_file = export_quickbooks_rows(customers, vendors)

        return {
            "type": "file",
            "message": "لیست مشتری‌ها و فروشنده‌های QuickBooks به اکسل خروجی شد.",
            "file_path": str(exported_file),
            "download_url": f"/api/download?path={exported_file.name}",
            "customers_count": len(customers),
            "vendors_count": len(vendors),
        }
    except ET.ParseError:
        return {
            "type": "error",
            "message": "پاسخ QuickBooks قابل پردازش نبود.",
        }
    except Exception:
        return {
            "type": "error",
            "message": (
                "اتصال QuickBooks برقرار نشد یا QuickBooks اجازه دسترسی نداد. "
                "QuickBooks Desktop را باز کنید، company file را باز نگه دارید و "
                "در صورت نمایش پنجره مجوز، دسترسی را تأیید کنید."
            ),
        }
    finally:
        if request_processor is not None:
            if session_ticket:
                try:
                    request_processor.EndSession(session_ticket)
                except Exception:
                    pass
            try:
                request_processor.CloseConnection()
            except Exception:
                pass

        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass

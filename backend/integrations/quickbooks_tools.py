from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Iterable
from xml.etree import ElementTree as ET

import pandas as pd

from ai.entity_matcher import build_ambiguity_message, fuzzy_match_many, fuzzy_match_name
from db import EXPORTS_DIR
from integrations.office_integration import get_pywin32_modules
from integrations.quickbooks_integration import (
    build_quickbooks_unavailable_error,
    detect_quickbooks,
    get_qbxml_constants,
    quickbooks_export_customers_vendors_excel,
    safe_open_connection,
)
from services.action_planner import build_confirmation_result


DEFAULT_MAX_RETURNED = 200
OPEN_MODE_DONT_CARE = 0


def process_qbxml_request(qbxml: str) -> Dict[str, Any]:
    detection = detect_quickbooks()
    if not detection.get("available"):
        return {"ok": False, "error": build_quickbooks_unavailable_error()["message"]}

    pythoncom, win32_client = get_pywin32_modules()
    if not pythoncom or not win32_client:
        return {"ok": False, "error": build_quickbooks_unavailable_error()["message"]}

    request_processor = None
    session_ticket = None
    try:
        pythoncom.CoInitialize()
        request_processor = win32_client.Dispatch("QBXMLRP2.RequestProcessor")
        qb_file_mode, local_connection = get_qbxml_constants(win32_client)
        safe_open_connection(request_processor, "Chat Company", local_connection)
        session_ticket = request_processor.BeginSession("", qb_file_mode or OPEN_MODE_DONT_CARE)
        return {"ok": True, "xml": request_processor.ProcessRequest(session_ticket, qbxml)}
    except Exception:
        return {
            "ok": False,
            "error": (
                "اتصال QuickBooks برقرار نشد. لطفاً QuickBooks Desktop و company file را باز کنید "
                "و اگر پنجره مجوز نمایش داده شد، دسترسی را تأیید کنید."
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


def build_qbxml_envelope(request_body: str) -> str:
    return f"""<?xml version="1.0"?>
<?qbxml version="13.0"?>
<QBXML>
  <QBXMLMsgsRq onError="stopOnError">
    {request_body}
  </QBXMLMsgsRq>
</QBXML>"""


def date_macro_from_args(args: Dict[str, Any]) -> str | None:
    mapping = {
        "today": "Today",
        "this_month": "ThisMonth",
        "last_month": "LastMonth",
        "this_year": "ThisYear",
        "last_year": "LastYear",
        "yesterday": "Yesterday",
    }
    date_range = str(args.get("date_range", "")).strip().lower()
    return mapping.get(date_range)


def table_result(message: str, columns: list[str], rows: list[list[Any]]) -> Dict[str, Any]:
    return {"type": "table", "message": message, "columns": columns, "rows": rows}


def export_table_to_excel(prefix: str, sheet_name: str, columns: list[str], rows: list[list[Any]], message: str) -> Dict[str, Any]:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = EXPORTS_DIR / f"{prefix}_{timestamp}.xlsx"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    dataframe = pd.DataFrame(rows, columns=columns)
    with pd.ExcelWriter(output_path, engine="xlsxwriter") as writer:
        dataframe.to_excel(writer, sheet_name=sheet_name[:31], index=False)
    return {
        "type": "file",
        "message": message,
        "file_path": str(output_path),
        "download_url": f"/api/download?path={output_path.name}",
    }


def build_query_request(
    request_name: str,
    include_fields: Iterable[str],
    max_returned: int = DEFAULT_MAX_RETURNED,
    extra_inner_xml: str = "",
) -> str:
    include_xml = "\n".join(f"<IncludeRetElement>{field}</IncludeRetElement>" for field in include_fields)
    max_returned_xml = f"<MaxReturned>{max_returned}</MaxReturned>" if max_returned else ""
    return build_qbxml_envelope(
        f"""
<{request_name} requestID="1">
  {max_returned_xml}
  {extra_inner_xml}
  {include_xml}
</{request_name}>
""".strip()
    )


def parse_query_rows(xml_response: str, record_tag: str, fields: list[str]) -> list[list[str]]:
    root = ET.fromstring(xml_response)
    rows: list[list[str]] = []
    for element in root.findall(f".//{record_tag}"):
        row: list[str] = []
        for field in fields:
            if "." in field:
                current = element
                value = ""
                for part in field.split("."):
                    current = current.find(part) if current is not None else None
                if current is not None and current.text:
                    value = current.text
                row.append(value)
            else:
                row.append(element.findtext(field, default="") or "")
        rows.append(row)
    return rows


def run_query_table(
    request_name: str,
    record_tag: str,
    fields: list[str],
    message: str,
    extra_inner_xml: str = "",
) -> Dict[str, Any]:
    response = process_qbxml_request(build_query_request(request_name, fields, extra_inner_xml=extra_inner_xml))
    if not response.get("ok"):
        return {"type": "error", "message": response.get("error", "QuickBooks در دسترس نیست.")}
    try:
        rows = parse_query_rows(response["xml"], record_tag, fields)
    except ET.ParseError:
        return {"type": "error", "message": "پاسخ QuickBooks قابل پردازش نبود."}
    return table_result(message, fields, rows)


def get_xml_text(element: ET.Element | None, path: str, default: str = "") -> str:
    if element is None or not path:
        return default

    current = element
    normalized_path = path.replace(".", "/")
    for part in normalized_path.split("/"):
        current = current.find(part) if current is not None else None
    if current is None or current.text is None:
        return default
    return current.text.strip()


def format_decimal_text(value: Any) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value or "")
    if number.is_integer():
        return str(int(number))
    return f"{number:.2f}".rstrip("0").rstrip(".")


def parse_structured_query_rows(
    xml_response: str,
    record_tag: str,
    columns: list[str],
    extractors: list[str | Any],
) -> list[list[str]]:
    root = ET.fromstring(xml_response)
    rows: list[list[str]] = []
    for element in root.findall(f".//{record_tag}"):
        row: list[str] = []
        for extractor in extractors:
            if callable(extractor):
                value = extractor(element)
            else:
                value = get_xml_text(element, str(extractor))
            row.append("" if value is None else str(value))
        if len(row) == len(columns):
            rows.append(row)
    return rows


def run_structured_query_table(
    request_name: str,
    record_tag: str,
    columns: list[str],
    extractors: list[str | Any],
    message: str,
    include_fields: Iterable[str] | None = None,
    extra_inner_xml: str = "",
) -> Dict[str, Any]:
    requested_fields = list(include_fields or [])
    if not requested_fields:
        deduped: list[str] = []
        for extractor in extractors:
            if not isinstance(extractor, str):
                continue
            top_level = extractor.replace(".", "/").split("/")[0].strip()
            if top_level and top_level not in deduped:
                deduped.append(top_level)
        requested_fields = deduped

    response = process_qbxml_request(
        build_query_request(
            request_name,
            requested_fields,
            extra_inner_xml=extra_inner_xml,
        )
    )
    if not response.get("ok"):
        return {"type": "error", "message": response.get("error", "QuickBooks Ø¯Ø± Ø¯Ø³ØªØ±Ø³ Ù†ÛŒØ³Øª.")}
    try:
        rows = parse_structured_query_rows(response["xml"], record_tag, columns, extractors)
    except ET.ParseError:
        return {"type": "error", "message": "Ù¾Ø§Ø³Ø® QuickBooks Ù‚Ø§Ø¨Ù„ Ù¾Ø±Ø¯Ø§Ø²Ø´ Ù†Ø¨ÙˆØ¯."}
    return table_result(message, columns, rows)


def with_default_date_range(args: Dict[str, Any], default_date_range: str = "this_month") -> Dict[str, Any]:
    normalized_args = dict(args)
    normalized_args["date_range"] = str(normalized_args.get("date_range", "")).strip() or default_date_range
    return normalized_args


def build_report_date_xml(args: Dict[str, Any]) -> str:
    from_date = str(args.get("from_date", "")).strip()
    to_date = str(args.get("to_date", "")).strip()
    if from_date or to_date:
        parts = ["<ReportPeriod>"]
        if from_date:
            parts.append(f"<FromReportDate>{from_date}</FromReportDate>")
        if to_date:
            parts.append(f"<ToReportDate>{to_date}</ToReportDate>")
        parts.append("</ReportPeriod>")
        return "\n".join(parts)
    date_macro = date_macro_from_args(args)
    return f"<ReportDateMacro>{date_macro}</ReportDateMacro>" if date_macro else ""


def maybe_export_table_result(
    result: Dict[str, Any],
    args: Dict[str, Any],
    prefix: str,
    sheet_name: str,
    message: str,
) -> Dict[str, Any]:
    if result.get("type") != "table" or not args.get("export_excel"):
        return result
    return export_table_to_excel(prefix, sheet_name, result.get("columns", []), result.get("rows", []), message)


def get_response_status(xml_response: str) -> tuple[str, str, str]:
    try:
        root = ET.fromstring(xml_response)
    except ET.ParseError:
        return "", "", ""
    response_node = root.find(".//QBXMLMsgsRs/*")
    if response_node is None:
        return "", "", ""
    return (
        str(response_node.attrib.get("statusCode", "")).strip(),
        str(response_node.attrib.get("statusSeverity", "")).strip(),
        str(response_node.attrib.get("statusMessage", "")).strip(),
    )


def parse_company_info(xml_response: str) -> Dict[str, Any]:
    root = ET.fromstring(xml_response)
    company = root.find(".//CompanyRet")
    if company is None:
        return {"type": "error", "message": "اطلاعات شرکت در QuickBooks پیدا نشد."}

    rows = []
    fields = [
        ("CompanyName", "نام شرکت"),
        ("LegalCompanyName", "نام حقوقی"),
        ("Email", "ایمیل"),
        ("CompanyAddress/Addr1", "آدرس ۱"),
        ("CompanyAddress/Addr2", "آدرس ۲"),
        ("CompanyAddress/City", "شهر"),
        ("CompanyAddress/State", "ولایت"),
        ("CompanyAddress/PostalCode", "کد پستی"),
    ]
    for xml_field, label in fields:
        value = ""
        current = company
        for part in xml_field.split("/"):
            current = current.find(part) if current is not None else None
        if current is not None and current.text:
            value = current.text
        rows.append([label, value])

    return table_result("اطلاعات کمپنی فایل QuickBooks دریافت شد.", ["field", "value"], rows)


def build_summary_report_xml(report_type: str, args: Dict[str, Any]) -> str:
    date_filter = build_report_date_xml(args)
    return build_qbxml_envelope(
        f"""
<GeneralSummaryReportQueryRq requestID="1">
  <GeneralSummaryReportType>{report_type}</GeneralSummaryReportType>
  {date_filter}
</GeneralSummaryReportQueryRq>
""".strip()
    )


def build_detail_report_xml(report_type: str, args: Dict[str, Any], include_columns: Iterable[str] | None = None) -> str:
    date_filter = build_report_date_xml(args)
    include_xml = "\n".join(f"<IncludeColumn>{column}</IncludeColumn>" for column in (include_columns or []))
    return build_qbxml_envelope(
        f"""
<GeneralDetailReportQueryRq requestID="1">
  <GeneralDetailReportType>{report_type}</GeneralDetailReportType>
  {date_filter}
  {include_xml}
</GeneralDetailReportQueryRq>
""".strip()
    )


def parse_report_response(xml_response: str) -> Dict[str, Any]:
    root = ET.fromstring(xml_response)
    report = root.find(".//ReportRet")
    if report is None:
        return {"columns": [], "rows": [], "title": "", "subtitle": ""}

    col_descs = report.findall("./ColDesc")
    columns: list[str] = []
    col_map: dict[str, int] = {}
    for index, col_desc in enumerate(col_descs):
        col_id = col_desc.attrib.get("colID", str(index + 1))
        titles = [title.attrib.get("value", "") for title in col_desc.findall("./ColTitle") if title.attrib.get("value", "")]
        col_type = (col_desc.findtext("ColType", default="") or "").strip()
        label = " / ".join(titles).strip() or col_type or f"Column {index + 1}"
        columns.append(label)
        col_map[col_id] = index

    rows: list[list[str]] = []
    report_data = report.find("./ReportData")
    if report_data is not None:
        for child in report_data:
            if child.tag not in {"DataRow", "SubtotalRow", "TotalRow"}:
                continue
            row = [""] * len(columns)
            for col_data in child.findall("./ColData"):
                col_id = col_data.attrib.get("colID", "")
                value = col_data.attrib.get("value", "")
                if col_id in col_map:
                    row[col_map[col_id]] = value
            if any(cell != "" for cell in row):
                rows.append(row)

    return {
        "title": report.findtext("ReportTitle", default="") or "",
        "subtitle": report.findtext("ReportSubtitle", default="") or "",
        "columns": columns,
        "rows": rows,
    }


def run_summary_report(report_type: str, message: str, args: Dict[str, Any], export_prefix: str) -> Dict[str, Any]:
    response = process_qbxml_request(build_summary_report_xml(report_type, args))
    if not response.get("ok"):
        return {"type": "error", "message": response.get("error", "QuickBooks در دسترس نیست.")}
    try:
        report = parse_report_response(response["xml"])
    except ET.ParseError:
        return {"type": "error", "message": "گزارش QuickBooks قابل پردازش نبود."}

    if not report["columns"] and not report["rows"]:
        return {"type": "error", "message": "گزارش در QuickBooks داده‌ای برنگرداند یا برای این کمپنی فایل پشتیبانی نشد."}

    if args.get("export_excel"):
        return export_table_to_excel(export_prefix, export_prefix[:31], report["columns"], report["rows"], f"{message} و فایل اکسل آن آماده شد.")

    return table_result(message, report["columns"], report["rows"])


def run_detail_report(report_type: str, message: str, args: Dict[str, Any], export_prefix: str, include_columns: Iterable[str] | None = None) -> Dict[str, Any]:
    response = process_qbxml_request(build_detail_report_xml(report_type, args, include_columns))
    if not response.get("ok"):
        return {"type": "error", "message": response.get("error", "QuickBooks در دسترس نیست.")}
    try:
        report = parse_report_response(response["xml"])
    except ET.ParseError:
        return {"type": "error", "message": "گزارش QuickBooks قابل پردازش نبود."}

    if not report["columns"] and not report["rows"]:
        return {"type": "error", "message": "گزارش در QuickBooks داده‌ای برنگرداند یا برای این کمپنی فایل پشتیبانی نشد."}

    if args.get("export_excel"):
        return export_table_to_excel(export_prefix, export_prefix[:31], report["columns"], report["rows"], f"{message} و فایل اکسل آن آماده شد.")

    return table_result(message, report["columns"], report["rows"])


def build_not_implemented_result(title: str) -> Dict[str, Any]:
    return {"type": "error", "message": f"ابزار {title} هنوز به‌صورت کامل در این فاز پیاده‌سازی نشده است."}


def load_names_from_result(result: Dict[str, Any], preferred_columns: Iterable[str]) -> list[str]:
    if result.get("type") != "table":
        return []
    columns = result.get("columns", [])
    rows = result.get("rows", [])
    indexes = [columns.index(column) for column in preferred_columns if column in columns]
    names: list[str] = []
    for row in rows:
        for index in indexes:
            value = str(row[index]).strip()
            if value:
                names.append(value)
                break
    return names


def match_known_name(query: str, options: Iterable[str], entity_label: str) -> tuple[str | None, Dict[str, Any] | None]:
    if not query:
        return None, None

    options = list(options)
    exact_match = fuzzy_match_name(query, options, min_score=88)
    if exact_match:
        return exact_match, None

    alternatives = fuzzy_match_many(query, options, limit=5, min_score=72)
    if len(alternatives) > 1:
        return None, {
            "type": "clarification_required",
            "message": build_ambiguity_message(entity_label, alternatives),
            "missing_fields": [entity_label],
        }
    if alternatives:
        return alternatives[0], None

    return None, {
        "type": "clarification_required",
        "message": f"{entity_label} با نام «{query}» در QuickBooks پیدا نشد. لطفاً نام دقیق‌تر بفرستید.",
        "missing_fields": [entity_label],
    }


def quickbooks_check_connection(args: Dict[str, Any]) -> Dict[str, Any]:
    detection = detect_quickbooks()
    status_text = "فعال" if detection.get("available") else "غیرفعال"
    if detection.get("available") and not detection.get("company_open"):
        status_text = "نیمه‌فعال"
    return {
        "type": "text",
        "message": f"وضعیت QuickBooks: {status_text}. {detection.get('message', '')}",
        "integration": detection,
    }


def quickbooks_get_company_info(args: Dict[str, Any]) -> Dict[str, Any]:
    response = process_qbxml_request(build_qbxml_envelope('<CompanyQueryRq requestID="1" />'))
    if not response.get("ok"):
        return {"type": "error", "message": response.get("error", "QuickBooks در دسترس نیست.")}
    try:
        return parse_company_info(response["xml"])
    except ET.ParseError:
        return {"type": "error", "message": "پاسخ اطلاعات شرکت قابل پردازش نبود."}


def quickbooks_get_preferences(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_not_implemented_result("quickbooks_get_preferences")


def quickbooks_get_sdk_status(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_not_implemented_result("quickbooks_get_sdk_status")


def quickbooks_refresh_connection(args: Dict[str, Any]) -> Dict[str, Any]:
    return quickbooks_check_connection(args)


def quickbooks_list_customers(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_query_table(
        "CustomerQueryRq",
        "CustomerRet",
        ["ListID", "FullName", "IsActive", "Phone", "Email", "Balance"],
        "لیست مشتری‌ها دریافت شد.",
    )


def quickbooks_get_customer(args: Dict[str, Any]) -> Dict[str, Any]:
    query = str(args.get("customer", "")).strip()
    result = quickbooks_list_customers({})
    if result.get("type") != "table":
        return result
    columns = result["columns"]
    rows = result["rows"]
    if not query:
        return {"type": "clarification_required", "message": "نام مشتری را بفرستید.", "missing_fields": ["customer"]}
    names = load_names_from_result(result, ["FullName"])
    matched_name, clarification_result = match_known_name(query, names, "مشتری")
    if clarification_result:
        return clarification_result
    filtered_rows = [row for row in rows if row[columns.index("FullName")] == matched_name]
    return table_result(f"اطلاعات مشتری {matched_name} دریافت شد.", columns, filtered_rows)


def quickbooks_search_customer(args: Dict[str, Any]) -> Dict[str, Any]:
    return quickbooks_get_customer(args)


def quickbooks_export_customers_excel(args: Dict[str, Any]) -> Dict[str, Any]:
    result = quickbooks_list_customers(args)
    if result.get("type") != "table":
        return result
    return export_table_to_excel("quickbooks_customers", "Customers", result["columns"], result["rows"], "لیست مشتری‌های QuickBooks به اکسل خروجی شد.")


def quickbooks_get_customer_balance(args: Dict[str, Any]) -> Dict[str, Any]:
    result = run_query_table(
        "CustomerQueryRq",
        "CustomerRet",
        ["FullName", "Balance"],
        "مانده مشتری‌ها دریافت شد.",
    )
    customer = str(args.get("customer", "")).strip()
    if result.get("type") == "table" and customer:
        columns = result["columns"]
        rows = [row for row in result["rows"] if row[columns.index("FullName")] == customer]
        return table_result(f"مانده مشتری {customer} دریافت شد.", columns, rows)
    return result


def quickbooks_get_customer_open_invoices(args: Dict[str, Any]) -> Dict[str, Any]:
    result = quickbooks_report_open_invoices(args)
    customer = str(args.get("customer", "")).strip()
    if result.get("type") == "table" and customer and "Name" in result.get("columns", []):
        index = result["columns"].index("Name")
        rows = [row for row in result["rows"] if row[index] == customer]
        return table_result(f"فاکتورهای باز مشتری {customer} دریافت شد.", result["columns"], rows)
    return result


def quickbooks_get_customer_transactions(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_not_implemented_result("quickbooks_get_customer_transactions")


def quickbooks_list_vendors(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_query_table(
        "VendorQueryRq",
        "VendorRet",
        ["ListID", "FullName", "IsActive", "Phone", "Email", "Balance"],
        "لیست فروشنده‌ها دریافت شد.",
    )


def quickbooks_get_vendor(args: Dict[str, Any]) -> Dict[str, Any]:
    query = str(args.get("vendor", "")).strip()
    result = quickbooks_list_vendors({})
    if result.get("type") != "table":
        return result
    if not query:
        return {"type": "clarification_required", "message": "نام فروشنده را بفرستید.", "missing_fields": ["vendor"]}
    names = load_names_from_result(result, ["FullName"])
    matched_name, clarification_result = match_known_name(query, names, "فروشنده")
    if clarification_result:
        return clarification_result
    columns = result["columns"]
    rows = [row for row in result["rows"] if row[columns.index("FullName")] == matched_name]
    return table_result(f"اطلاعات فروشنده {matched_name} دریافت شد.", columns, rows)


def quickbooks_search_vendor(args: Dict[str, Any]) -> Dict[str, Any]:
    return quickbooks_get_vendor(args)


def quickbooks_export_vendors_excel(args: Dict[str, Any]) -> Dict[str, Any]:
    result = quickbooks_list_vendors(args)
    if result.get("type") != "table":
        return result
    return export_table_to_excel("quickbooks_vendors", "Vendors", result["columns"], result["rows"], "لیست فروشنده‌های QuickBooks به اکسل خروجی شد.")


def quickbooks_get_vendor_balance(args: Dict[str, Any]) -> Dict[str, Any]:
    result = run_query_table(
        "VendorQueryRq",
        "VendorRet",
        ["FullName", "Balance"],
        "مانده فروشنده‌ها دریافت شد.",
    )
    vendor = str(args.get("vendor", "")).strip()
    if result.get("type") == "table" and vendor:
        columns = result["columns"]
        rows = [row for row in result["rows"] if row[columns.index("FullName")] == vendor]
        return table_result(f"مانده فروشنده {vendor} دریافت شد.", columns, rows)
    return result


def quickbooks_get_vendor_open_bills(args: Dict[str, Any]) -> Dict[str, Any]:
    return quickbooks_report_unpaid_bills(args)


def quickbooks_get_vendor_transactions(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_not_implemented_result("quickbooks_get_vendor_transactions")


def quickbooks_list_accounts(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_query_table(
        "AccountQueryRq",
        "AccountRet",
        ["ListID", "FullName", "AccountType", "Balance"],
        "لیست حساب‌ها دریافت شد.",
    )


def quickbooks_get_account(args: Dict[str, Any]) -> Dict[str, Any]:
    query = str(args.get("account", "")).strip()
    result = quickbooks_list_accounts({})
    if result.get("type") != "table":
        return result
    if not query:
        return {"type": "clarification_required", "message": "نام حساب را بفرستید.", "missing_fields": ["account"]}
    names = load_names_from_result(result, ["FullName"])
    matched_name, clarification_result = match_known_name(query, names, "حساب")
    if clarification_result:
        return clarification_result
    columns = result["columns"]
    rows = [row for row in result["rows"] if row[columns.index("FullName")] == matched_name]
    return table_result(f"اطلاعات حساب {matched_name} دریافت شد.", columns, rows)


def quickbooks_search_account(args: Dict[str, Any]) -> Dict[str, Any]:
    return quickbooks_get_account(args)


def quickbooks_get_account_balance(args: Dict[str, Any]) -> Dict[str, Any]:
    return quickbooks_get_account(args)


def quickbooks_export_chart_of_accounts(args: Dict[str, Any]) -> Dict[str, Any]:
    result = quickbooks_list_accounts(args)
    if result.get("type") != "table":
        return result
    return export_table_to_excel("quickbooks_accounts", "Accounts", result["columns"], result["rows"], "چارت حساب‌های QuickBooks به اکسل خروجی شد.")


def quickbooks_list_items(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_query_table(
        "ItemQueryRq",
        "ItemRet",
        ["ListID", "FullName", "Type", "SalesPrice"],
        "لیست کالاها و آیتم‌ها دریافت شد.",
    )


def quickbooks_get_item(args: Dict[str, Any]) -> Dict[str, Any]:
    query = str(args.get("item", "")).strip()
    result = quickbooks_list_items({})
    if result.get("type") != "table":
        return result
    if not query:
        return {"type": "clarification_required", "message": "نام کالا را بفرستید.", "missing_fields": ["item"]}
    names = load_names_from_result(result, ["FullName"])
    matched_name, clarification_result = match_known_name(query, names, "کالا")
    if clarification_result:
        return clarification_result
    columns = result["columns"]
    rows = [row for row in result["rows"] if row[columns.index("FullName")] == matched_name]
    return table_result(f"اطلاعات آیتم {matched_name} دریافت شد.", columns, rows)


def quickbooks_search_item(args: Dict[str, Any]) -> Dict[str, Any]:
    return quickbooks_get_item(args)


def quickbooks_list_inventory_items(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_query_table(
        "ItemInventoryQueryRq",
        "ItemInventoryRet",
        ["ListID", "FullName", "QuantityOnHand", "SalesPrice", "ReorderPoint"],
        "لیست آیتم‌های انبار دریافت شد.",
    )


def quickbooks_get_inventory_status(args: Dict[str, Any]) -> Dict[str, Any]:
    return quickbooks_report_inventory_stock_status(args)


def quickbooks_get_item_quantity(args: Dict[str, Any]) -> Dict[str, Any]:
    result = quickbooks_list_inventory_items({})
    item = str(args.get("item", "")).strip()
    if result.get("type") != "table":
        return result
    if not item:
        return result
    names = load_names_from_result(result, ["FullName"])
    matched_name, clarification_result = match_known_name(item, names, "item")
    if clarification_result:
        return clarification_result
    columns = result["columns"]
    rows = [row for row in result["rows"] if row[columns.index("FullName")] == matched_name]
    return table_result(f"موجودی آیتم {matched_name} دریافت شد.", columns, rows)


def quickbooks_inventory_summary_report(args: Dict[str, Any]) -> Dict[str, Any]:
    return quickbooks_report_inventory_stock_status(args)


def quickbooks_inventory_valuation_report(args: Dict[str, Any]) -> Dict[str, Any]:
    return quickbooks_report_inventory_valuation(args)


def quickbooks_get_low_stock_items(args: Dict[str, Any]) -> Dict[str, Any]:
    result = quickbooks_list_inventory_items({})
    if result.get("type") != "table":
        return result
    threshold = int(args.get("threshold", 5) or 5)
    columns = result["columns"]
    qty_index = columns.index("QuantityOnHand")
    rows = []
    for row in result["rows"]:
        try:
            quantity = float(row[qty_index] or 0)
        except ValueError:
            quantity = 0
        if quantity <= threshold:
            rows.append(row)
    return table_result("آیتم‌های کم‌موجودی دریافت شد.", columns, rows)


def quickbooks_list_invoices(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_not_implemented_result("quickbooks_list_invoices")


def quickbooks_get_invoice(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_not_implemented_result("quickbooks_get_invoice")


def quickbooks_get_open_invoices(args: Dict[str, Any]) -> Dict[str, Any]:
    return quickbooks_report_open_invoices(args)


def quickbooks_list_payments(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_not_implemented_result("quickbooks_list_payments")


def quickbooks_apply_payment_to_invoice(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_not_implemented_result("quickbooks_apply_payment_to_invoice")


def quickbooks_create_credit_memo(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_not_implemented_result("quickbooks_create_credit_memo")


def quickbooks_list_purchase_orders(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_not_implemented_result("quickbooks_list_purchase_orders")


def quickbooks_list_bills(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_not_implemented_result("quickbooks_list_bills")


def quickbooks_get_unpaid_bills(args: Dict[str, Any]) -> Dict[str, Any]:
    return quickbooks_report_unpaid_bills(args)


def quickbooks_create_vendor_credit(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_not_implemented_result("quickbooks_create_vendor_credit")


def quickbooks_create_item_receipt(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_not_implemented_result("quickbooks_create_item_receipt")


def quickbooks_create_check(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_not_implemented_result("quickbooks_create_check")


def quickbooks_create_deposit(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_not_implemented_result("quickbooks_create_deposit")


def quickbooks_list_transfers(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_not_implemented_result("quickbooks_list_transfers")


def quickbooks_create_credit_card_charge(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_not_implemented_result("quickbooks_create_credit_card_charge")


def quickbooks_create_credit_card_credit(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_not_implemented_result("quickbooks_create_credit_card_credit")


def quickbooks_list_journal_entries(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_not_implemented_result("quickbooks_list_journal_entries")


def quickbooks_get_journal_entry(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_not_implemented_result("quickbooks_get_journal_entry")


def quickbooks_report_profit_and_loss(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_summary_report("ProfitAndLossStandard", "گزارش سود و زیان QuickBooks دریافت شد.", args, "quickbooks_profit_and_loss")


def quickbooks_report_balance_sheet(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_summary_report("BalanceSheetStandard", "گزارش بیلنس شیت QuickBooks دریافت شد.", args, "quickbooks_balance_sheet")


def quickbooks_report_trial_balance(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_summary_report("TrialBalance", "گزارش تراز آزمایشی QuickBooks دریافت شد.", args, "quickbooks_trial_balance")


def quickbooks_report_general_ledger(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_detail_report("GeneralLedger", "گزارش دفتر کل QuickBooks دریافت شد.", args, "quickbooks_general_ledger")


def quickbooks_report_open_invoices(args: Dict[str, Any]) -> Dict[str, Any]:
    result = run_detail_report("OpenInvoices", "گزارش فاکتورهای باز QuickBooks دریافت شد.", args, "quickbooks_open_invoices")
    customer = str(args.get("customer", "")).strip()
    if result.get("type") == "table" and customer and "Name" in result.get("columns", []):
        index = result["columns"].index("Name")
        rows = [row for row in result["rows"] if row[index] == customer]
        return table_result(f"گزارش فاکتورهای باز مشتری {customer} دریافت شد.", result["columns"], rows)
    return result


def quickbooks_report_unpaid_bills(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_detail_report("UnpaidBillsDetail", "گزارش بل‌های پرداخت‌نشده QuickBooks دریافت شد.", args, "quickbooks_unpaid_bills")


def quickbooks_report_sales_by_customer(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_summary_report("SalesByCustomerSummary", "گزارش فروش بر اساس مشتری دریافت شد.", args, "quickbooks_sales_by_customer")


def quickbooks_report_sales_by_item(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_summary_report("SalesByItemSummary", "گزارش فروش بر اساس کالا دریافت شد.", args, "quickbooks_sales_by_item")


def quickbooks_report_sales_by_rep(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_summary_report("SalesByRepSummary", "گزارش فروش بر اساس نماینده دریافت شد.", args, "quickbooks_sales_by_rep")


def quickbooks_report_purchase_by_vendor(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_summary_report("PurchaseByVendorSummary", "گزارش خرید بر اساس فروشنده دریافت شد.", args, "quickbooks_purchase_by_vendor")


def quickbooks_report_purchase_by_item(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_summary_report("PurchaseByItemSummary", "گزارش خرید بر اساس کالا دریافت شد.", args, "quickbooks_purchase_by_item")


def quickbooks_report_customer_balance_summary(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_summary_report("CustomerBalanceSummary", "گزارش خلاصه مانده مشتری‌ها دریافت شد.", args, "quickbooks_customer_balance_summary")


def quickbooks_report_vendor_balance_summary(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_summary_report("VendorBalanceSummary", "گزارش خلاصه مانده فروشنده‌ها دریافت شد.", args, "quickbooks_vendor_balance_summary")


def quickbooks_report_inventory_stock_status(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_summary_report("InventoryStockStatusByItem", "گزارش وضعیت موجودی انبار دریافت شد.", args, "quickbooks_inventory_stock_status")


def quickbooks_report_inventory_valuation(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_summary_report("InventoryValuationSummary", "گزارش ارزش موجودی انبار دریافت شد.", args, "quickbooks_inventory_valuation")


def quickbooks_report_transaction_list_by_date(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_detail_report("TxnListByDate", "گزارش تراکنش‌ها بر اساس تاریخ دریافت شد.", args, "quickbooks_txn_list_by_date")


def quickbooks_report_audit_trail(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_detail_report("AuditTrail", "گزارش Audit Trail دریافت شد.", args, "quickbooks_audit_trail")


def export_current_table_result(result: Dict[str, Any], prefix: str, sheet_name: str, message: str) -> Dict[str, Any]:
    if result.get("type") != "table":
        return result
    return export_table_to_excel(prefix, sheet_name, result["columns"], result["rows"], message)


def quickbooks_export_report_excel(args: Dict[str, Any]) -> Dict[str, Any]:
    report_tool = str(args.get("report_tool", "")).strip()
    report_function = QUICKBOOKS_TOOL_FUNCTIONS.get(report_tool)
    if report_tool == "quickbooks_export_report_excel" or report_function is None:
        return {"type": "error", "message": "نام گزارش برای خروجی اکسل معتبر نیست."}
    result = report_function({**args, "export_excel": False})
    return export_current_table_result(result, report_tool, "Report", "گزارش QuickBooks به اکسل خروجی شد.")


def quickbooks_export_selected_data_excel(args: Dict[str, Any]) -> Dict[str, Any]:
    source_tool = str(args.get("source_tool", "")).strip()
    source_function = QUICKBOOKS_TOOL_FUNCTIONS.get(source_tool)
    if source_function is None or source_tool in {"quickbooks_export_selected_data_excel", "quickbooks_export_report_excel"}:
        return {"type": "error", "message": "منبع داده برای خروجی اکسل معتبر نیست."}
    result = source_function(args.get("source_args", {}))
    return export_current_table_result(result, source_tool, "Data", "داده انتخاب‌شده QuickBooks به اکسل خروجی شد.")


def quickbooks_write_dry_run(tool_name: str, args: Dict[str, Any], action_label: str) -> Dict[str, Any]:
    return build_confirmation_result(
        tool=tool_name,
        args=args,
        summary={"operation": action_label, "details": {key: value for key, value in args.items() if value not in (None, "", False)}},
        executor="quickbooks_test_write",
        message="این عملیات اطلاعات QuickBooks را تغییر می‌دهد. آیا تأیید می‌کنید؟",
    )


def validate_customer_write_args(args: Dict[str, Any]) -> Dict[str, Any] | None:
    if not str(args.get("customer_name", "")).strip():
        return {"type": "clarification_required", "message": "برای ساخت مشتری، نام مشتری را بفرستید.", "missing_fields": ["customer_name"]}
    customer_name = str(args.get("customer_name", "")).strip()
    customer_result = quickbooks_list_customers({})
    customer_names = load_names_from_result(customer_result, ["FullName"])
    matched_customer = fuzzy_match_name(customer_name, customer_names, min_score=96)
    if matched_customer:
        return {"type": "error", "message": f"مشتری «{matched_customer}» از قبل در QuickBooks وجود دارد."}
    return None


def validate_receive_payment_args(args: Dict[str, Any]) -> Dict[str, Any] | None:
    if not str(args.get("customer", "")).strip():
        return {"type": "clarification_required", "message": "نام مشتری را هم بفرستید تا دریافت پول ثبت شود.", "missing_fields": ["customer"]}
    if not args.get("amount"):
        return {"type": "clarification_required", "message": "مبلغ دریافت‌شده چقدر است؟", "missing_fields": ["amount"]}
    customer_result = quickbooks_list_customers({})
    customer_names = load_names_from_result(customer_result, ["FullName"])
    matched_customer, clarification_result = match_known_name(str(args.get("customer", "")).strip(), customer_names, "مشتری")
    if clarification_result:
        return clarification_result
    if matched_customer:
        args["customer"] = matched_customer
    return None


def validate_transfer_args(args: Dict[str, Any]) -> Dict[str, Any] | None:
    missing = [field for field in ["from_account", "to_account", "amount"] if not args.get(field)]
    if missing:
        return {"type": "clarification_required", "message": "برای انتقال، حساب مبدا، حساب مقصد و مبلغ لازم است.", "missing_fields": missing}
    account_result = quickbooks_list_accounts({})
    account_names = load_names_from_result(account_result, ["FullName"])
    for field_name in ["from_account", "to_account"]:
        matched_account, clarification_result = match_known_name(str(args.get(field_name, "")).strip(), account_names, "حساب")
        if clarification_result:
            return clarification_result
        if matched_account:
            args[field_name] = matched_account
    return None


def validate_invoice_args(args: Dict[str, Any]) -> Dict[str, Any] | None:
    if not str(args.get("customer", "")).strip():
        return {"type": "clarification_required", "message": "برای ساخت فاکتور، نام مشتری را بفرستید.", "missing_fields": ["customer"]}
    items = args.get("items")
    if not isinstance(items, list) or not items:
        return {"type": "clarification_required", "message": "برای ساخت فاکتور، کالا، تعداد و قیمت را بفرستید.", "missing_fields": ["items"]}
    customer_result = quickbooks_list_customers({})
    customer_names = load_names_from_result(customer_result, ["FullName"])
    matched_customer, clarification_result = match_known_name(str(args.get("customer", "")).strip(), customer_names, "مشتری")
    if clarification_result:
        return clarification_result
    if matched_customer:
        args["customer"] = matched_customer

    item_result = quickbooks_list_items({})
    item_names = load_names_from_result(item_result, ["FullName"])
    for item in items:
        if not isinstance(item, dict):
            continue
        matched_item, clarification_result = match_known_name(str(item.get("item_name", "")).strip(), item_names, "کالا")
        if clarification_result:
            return clarification_result
        if matched_item:
            item["item_name"] = matched_item
    return None


def validate_adjust_inventory_args(args: Dict[str, Any]) -> Dict[str, Any] | None:
    missing = [field for field in ["item", "quantity_change"] if not args.get(field)]
    if missing:
        return {"type": "clarification_required", "message": "برای اصلاح موجودی، نام کالا و مقدار تغییر لازم است.", "missing_fields": missing}
    item_result = quickbooks_list_items({})
    item_names = load_names_from_result(item_result, ["FullName"])
    matched_item, clarification_result = match_known_name(str(args.get("item", "")).strip(), item_names, "کالا")
    if clarification_result:
        return clarification_result
    if matched_item:
        args["item"] = matched_item
    return None


def quickbooks_create_customer(args: Dict[str, Any]) -> Dict[str, Any]:
    validation = validate_customer_write_args(args)
    if validation:
        return validation
    return quickbooks_write_dry_run("quickbooks_create_customer", args, "ساخت مشتری")


def quickbooks_update_customer(args: Dict[str, Any]) -> Dict[str, Any]:
    return quickbooks_write_dry_run("quickbooks_update_customer", args, "ویرایش مشتری")


def quickbooks_deactivate_customer(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_not_implemented_result("quickbooks_deactivate_customer")


def quickbooks_create_vendor(args: Dict[str, Any]) -> Dict[str, Any]:
    return quickbooks_write_dry_run("quickbooks_create_vendor", args, "ساخت فروشنده")


def quickbooks_update_vendor(args: Dict[str, Any]) -> Dict[str, Any]:
    return quickbooks_write_dry_run("quickbooks_update_vendor", args, "ویرایش فروشنده")


def quickbooks_deactivate_vendor(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_not_implemented_result("quickbooks_deactivate_vendor")


def quickbooks_create_account(args: Dict[str, Any]) -> Dict[str, Any]:
    return quickbooks_write_dry_run("quickbooks_create_account", args, "ساخت حساب")


def quickbooks_update_account(args: Dict[str, Any]) -> Dict[str, Any]:
    return quickbooks_write_dry_run("quickbooks_update_account", args, "ویرایش حساب")


def quickbooks_deactivate_account(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_not_implemented_result("quickbooks_deactivate_account")


def quickbooks_create_item(args: Dict[str, Any]) -> Dict[str, Any]:
    return quickbooks_write_dry_run("quickbooks_create_item", args, "ساخت آیتم")


def quickbooks_update_item(args: Dict[str, Any]) -> Dict[str, Any]:
    return quickbooks_write_dry_run("quickbooks_update_item", args, "ویرایش آیتم")


def quickbooks_create_invoice(args: Dict[str, Any]) -> Dict[str, Any]:
    validation = validate_invoice_args(args)
    if validation:
        return validation
    return quickbooks_write_dry_run("quickbooks_create_invoice", args, "ساخت فاکتور")


def quickbooks_update_invoice(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_not_implemented_result("quickbooks_update_invoice")


def quickbooks_void_invoice(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_not_implemented_result("quickbooks_void_invoice")


def quickbooks_create_sales_receipt(args: Dict[str, Any]) -> Dict[str, Any]:
    return quickbooks_write_dry_run("quickbooks_create_sales_receipt", args, "ساخت رسید فروش")


def quickbooks_receive_payment(args: Dict[str, Any]) -> Dict[str, Any]:
    validation = validate_receive_payment_args(args)
    if validation:
        return validation
    return quickbooks_write_dry_run("quickbooks_receive_payment", args, "ثبت دریافت پول")


def quickbooks_create_bill(args: Dict[str, Any]) -> Dict[str, Any]:
    return quickbooks_write_dry_run("quickbooks_create_bill", args, "ثبت بل")


def quickbooks_pay_bill(args: Dict[str, Any]) -> Dict[str, Any]:
    return quickbooks_write_dry_run("quickbooks_pay_bill", args, "پرداخت بل")


def quickbooks_create_purchase_order(args: Dict[str, Any]) -> Dict[str, Any]:
    return quickbooks_write_dry_run("quickbooks_create_purchase_order", args, "ثبت سفارش خرید")


def quickbooks_transfer_between_accounts(args: Dict[str, Any]) -> Dict[str, Any]:
    validation = validate_transfer_args(args)
    if validation:
        return validation
    return quickbooks_write_dry_run("quickbooks_transfer_between_accounts", args, "انتقال بین حساب‌ها")


def quickbooks_create_journal_entry(args: Dict[str, Any]) -> Dict[str, Any]:
    return quickbooks_write_dry_run("quickbooks_create_journal_entry", args, "ثبت ژورنال")


def quickbooks_adjust_inventory(args: Dict[str, Any]) -> Dict[str, Any]:
    validation = validate_adjust_inventory_args(args)
    if validation:
        return validation
    return quickbooks_write_dry_run("quickbooks_adjust_inventory", args, "اصلاح موجودی")


def quickbooks_create_inventory_item(args: Dict[str, Any]) -> Dict[str, Any]:
    return quickbooks_write_dry_run("quickbooks_create_inventory_item", args, "ساخت آیتم انبار")


def quickbooks_record_expense(args: Dict[str, Any]) -> Dict[str, Any]:
    return quickbooks_write_dry_run("quickbooks_record_expense", args, "ثبت هزینه")


def quickbooks_run_multi_step_workflow(args: Dict[str, Any]) -> Dict[str, Any]:
    from integrations.excel_automation import EXCEL_TOOL_FUNCTIONS

    steps = args.get("steps", [])
    if not isinstance(steps, list) or not steps:
        return {"type": "error", "message": "مراحل workflow مشخص نشده است."}

    results = []
    for step in steps:
        tool = str(step.get("tool", "")).strip()
        step_args = step.get("args", {}) if isinstance(step.get("args", {}), dict) else {}
        tool_function = QUICKBOOKS_TOOL_FUNCTIONS.get(tool) or EXCEL_TOOL_FUNCTIONS.get(tool)
        if tool == "quickbooks_run_multi_step_workflow" or tool_function is None:
            results.append({"tool": tool, "status": "failed", "result": {"type": "error", "message": "ابزار workflow معتبر نیست."}})
            return {"type": "workflow", "steps": results, "message": "workflow با خطا متوقف شد."}

        result = tool_function(step_args)
        if result.get("type") == "confirmation_required":
            results.append({"tool": tool, "status": "waiting_confirmation", "result": result})
            return {"type": "workflow", "steps": results, "message": "workflow در انتظار تأیید کاربر متوقف شد."}
        if result.get("type") in {"error", "clarification_required"}:
            results.append({"tool": tool, "status": "failed", "result": result})
            return {"type": "workflow", "steps": results, "message": "workflow با خطا یا نیاز به توضیح بیشتر متوقف شد."}
        results.append({"tool": tool, "status": "success", "result": result})

    return {"type": "workflow", "steps": results, "message": "workflow با موفقیت اجرا شد."}


def _amount_due_text(element: ET.Element) -> str:
    return get_xml_text(element, "AmountDue") or get_xml_text(element, "BalanceRemaining")


def _journal_total_text(element: ET.Element, line_tag: str) -> str:
    total = 0.0
    for line in element.findall(f"./{line_tag}"):
        try:
            total += float(get_xml_text(line, "Amount", "0") or 0)
        except (TypeError, ValueError):
            continue
    return format_decimal_text(total)


def _real_quickbooks_list_bills(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_structured_query_table(
        "BillQueryRq",
        "BillRet",
        ["TxnID", "RefNumber", "VendorName", "TxnDate", "DueDate", "AmountDue", "TotalAmount"],
        [
            "TxnID",
            "RefNumber",
            "VendorRef/FullName",
            "TxnDate",
            "DueDate",
            _amount_due_text,
            "TotalAmount",
        ],
        "Ù„ÛŒØ³Øª Ø¨ÛŒÙ„â€ŒÙ‡Ø§ Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.",
        include_fields=["TxnID", "RefNumber", "VendorRef", "TxnDate", "DueDate", "BalanceRemaining", "AmountDue", "TotalAmount"],
    )


def quickbooks_list_sales_receipts(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_structured_query_table(
        "SalesReceiptQueryRq",
        "SalesReceiptRet",
        ["TxnID", "RefNumber", "CustomerName", "TxnDate", "TotalAmount"],
        ["TxnID", "RefNumber", "CustomerRef/FullName", "TxnDate", "TotalAmount"],
        "Ù„ÛŒØ³Øª Ø±Ø³ÛŒØ¯Ù‡Ø§ÛŒ ÙØ±ÙˆØ´ Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.",
        include_fields=["TxnID", "RefNumber", "CustomerRef", "TxnDate", "TotalAmount"],
    )


def _real_quickbooks_list_payments(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_structured_query_table(
        "ReceivePaymentQueryRq",
        "ReceivePaymentRet",
        ["TxnID", "CustomerName", "TxnDate", "TotalAmount", "PaymentMethod"],
        ["TxnID", "CustomerRef/FullName", "TxnDate", "TotalAmount", "PaymentMethodRef/FullName"],
        "Ù„ÛŒØ³Øª Ø¯Ø±ÛŒØ§ÙØªâ€ŒÙ‡Ø§ÛŒ Ù…Ø´ØªØ±ÛŒ Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.",
        include_fields=["TxnID", "CustomerRef", "TxnDate", "TotalAmount", "PaymentMethodRef"],
    )


def _real_quickbooks_list_purchase_orders(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_structured_query_table(
        "PurchaseOrderQueryRq",
        "PurchaseOrderRet",
        ["TxnID", "RefNumber", "VendorName", "TxnDate", "TotalAmount", "IsFullyReceived"],
        ["TxnID", "RefNumber", "VendorRef/FullName", "TxnDate", "TotalAmount", "IsFullyReceived"],
        "Ù„ÛŒØ³Øª Ø³ÙØ§Ø±Ø´â€ŒÙ‡Ø§ÛŒ Ø®Ø±ÛŒØ¯ Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.",
        include_fields=["TxnID", "RefNumber", "VendorRef", "TxnDate", "TotalAmount", "IsFullyReceived"],
    )


def quickbooks_list_estimates(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_structured_query_table(
        "EstimateQueryRq",
        "EstimateRet",
        ["TxnID", "RefNumber", "CustomerName", "TxnDate", "TotalAmount"],
        ["TxnID", "RefNumber", "CustomerRef/FullName", "TxnDate", "TotalAmount"],
        "Ù„ÛŒØ³Øª ØªØ®Ù…ÛŒÙ†â€ŒÙ‡Ø§ Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.",
        include_fields=["TxnID", "RefNumber", "CustomerRef", "TxnDate", "TotalAmount"],
    )


def _real_quickbooks_list_journal_entries(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_structured_query_table(
        "JournalEntryQueryRq",
        "JournalEntryRet",
        ["TxnID", "RefNumber", "TxnDate", "Memo", "TotalDebit", "TotalCredit"],
        [
            "TxnID",
            "RefNumber",
            "TxnDate",
            "Memo",
            lambda element: _journal_total_text(element, "JournalDebitLine"),
            lambda element: _journal_total_text(element, "JournalCreditLine"),
        ],
        "Ù„ÛŒØ³Øª Ú˜ÙˆØ±Ù†Ø§Ù„â€ŒÙ‡Ø§ Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.",
        include_fields=["TxnID", "RefNumber", "TxnDate", "Memo", "JournalDebitLine", "JournalCreditLine"],
    )


def _real_quickbooks_list_inventory_items(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_structured_query_table(
        "ItemInventoryQueryRq",
        "ItemInventoryRet",
        ["ListID", "FullName", "Name", "IsActive", "QuantityOnHand", "AverageCost", "SalesPrice"],
        ["ListID", "FullName", "Name", "IsActive", "QuantityOnHand", "AverageCost", "SalesPrice"],
        "Ù„ÛŒØ³Øª Ø¢ÛŒØªÙ…â€ŒÙ‡Ø§ÛŒ Ø§Ù†Ø¨Ø§Ø± Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.",
        include_fields=["ListID", "FullName", "Name", "IsActive", "QuantityOnHand", "AverageCost", "SalesPrice"],
    )


def _real_quickbooks_report_general_ledger(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_detail_report(
        "GeneralLedger",
        "Ú¯Ø²Ø§Ø±Ø´ Ø¯ÙØªØ± Ú©Ù„ QuickBooks Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.",
        with_default_date_range(args, "this_month"),
        "quickbooks_general_ledger",
    )


def _real_quickbooks_report_transaction_list_by_date(args: Dict[str, Any]) -> Dict[str, Any]:
    return run_detail_report(
        "TxnListByDate",
        "Ú¯Ø²Ø§Ø±Ø´ ØªØ±Ø§Ú©Ù†Ø´â€ŒÙ‡Ø§ Ø¨Ø± Ø§Ø³Ø§Ø³ ØªØ§Ø±ÛŒØ® Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.",
        with_default_date_range(args, "this_month"),
        "quickbooks_txn_list_by_date",
    )


def _real_quickbooks_get_customer_balance(args: Dict[str, Any]) -> Dict[str, Any]:
    result = run_query_table(
        "CustomerQueryRq",
        "CustomerRet",
        ["FullName", "Balance"],
        "Ù…Ø§Ù†Ø¯Ù‡ Ù…Ø´ØªØ±ÛŒâ€ŒÙ‡Ø§ Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.",
    )
    customer = str(args.get("customer_name") or args.get("customer") or "").strip()
    if result.get("type") != "table" or not customer:
        return result
    names = load_names_from_result(result, ["FullName"])
    matched_name, clarification_result = match_known_name(customer, names, "Ù…Ø´ØªØ±ÛŒ")
    if clarification_result:
        return clarification_result
    columns = result["columns"]
    rows = [row for row in result["rows"] if row[columns.index("FullName")] == matched_name]
    return table_result(f"Ù…Ø§Ù†Ø¯Ù‡ Ù…Ø´ØªØ±ÛŒ {matched_name} Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.", columns, rows)


def _real_quickbooks_get_vendor_balance(args: Dict[str, Any]) -> Dict[str, Any]:
    result = run_query_table(
        "VendorQueryRq",
        "VendorRet",
        ["FullName", "Balance"],
        "Ù…Ø§Ù†Ø¯Ù‡ ÙØ±ÙˆØ´Ù†Ø¯Ù‡â€ŒÙ‡Ø§ Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.",
    )
    vendor = str(args.get("vendor_name") or args.get("vendor") or "").strip()
    if result.get("type") != "table" or not vendor:
        return result
    names = load_names_from_result(result, ["FullName"])
    matched_name, clarification_result = match_known_name(vendor, names, "ÙØ±ÙˆØ´Ù†Ø¯Ù‡")
    if clarification_result:
        return clarification_result
    columns = result["columns"]
    rows = [row for row in result["rows"] if row[columns.index("FullName")] == matched_name]
    return table_result(f"Ù…Ø§Ù†Ø¯Ù‡ ÙØ±ÙˆØ´Ù†Ø¯Ù‡ {matched_name} Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.", columns, rows)


def _invoice_balance_text(element: ET.Element) -> str:
    return get_xml_text(element, "BalanceRemaining") or get_xml_text(element, "AmountDue")


def _invoice_is_paid_text(element: ET.Element) -> str:
    balance_text = _invoice_balance_text(element)
    try:
        return "true" if float(balance_text or 0) <= 0 else "false"
    except (TypeError, ValueError):
        return ""


def _payee_name_text(element: ET.Element) -> str:
    return (
        get_xml_text(element, "PayeeEntityRef/FullName")
        or get_xml_text(element, "EntityRef/FullName")
        or get_xml_text(element, "VendorRef/FullName")
        or get_xml_text(element, "CustomerRef/FullName")
    )


def _remaining_credit_text(element: ET.Element) -> str:
    return get_xml_text(element, "RemainingCredit") or get_xml_text(element, "BalanceRemaining")


def _transfer_error_or_table(response: Dict[str, Any], message: str) -> Dict[str, Any]:
    if not response.get("ok"):
        return {"type": "error", "message": response.get("error", "QuickBooks Ø¯Ø± Ø¯Ø³ØªØ±Ø³ Ù†ÛŒØ³Øª.")}
    status_code, status_severity, status_message = get_response_status(str(response.get("xml", "")))
    if status_code and status_code != "0" and status_severity.lower() == "error":
        return {
            "type": "error",
            "message": f"QuickBooks Ø§ÛŒÙ† query Ø±Ø§ Ù¾Ø´ØªÛŒØ¨Ø§Ù†ÛŒ Ù†Ù…ÛŒâ€ŒÚ©Ù†Ø¯: {status_message or 'TransferQueryRq'}",
        }
    try:
        rows = parse_structured_query_rows(
            response["xml"],
            "TransferRet",
            ["TxnID", "TxnDate", "FromAccount", "ToAccount", "Amount", "Memo"],
            ["TxnID", "TxnDate", "FromAccountRef/FullName", "ToAccountRef/FullName", "Amount", "Memo"],
        )
    except ET.ParseError:
        return {"type": "error", "message": "Ù¾Ø§Ø³Ø® QuickBooks Ù‚Ø§Ø¨Ù„ Ù¾Ø±Ø¯Ø§Ø²Ø´ Ù†Ø¨ÙˆØ¯."}
    return table_result(message, ["TxnID", "TxnDate", "FromAccount", "ToAccount", "Amount", "Memo"], rows)


def _real_quickbooks_list_invoices(args: Dict[str, Any]) -> Dict[str, Any]:
    result = run_structured_query_table(
        "InvoiceQueryRq",
        "InvoiceRet",
        ["TxnID", "RefNumber", "CustomerName", "TxnDate", "DueDate", "TotalAmount", "BalanceRemaining", "IsPaid"],
        [
            "TxnID",
            "RefNumber",
            "CustomerRef/FullName",
            "TxnDate",
            "DueDate",
            "TotalAmount",
            _invoice_balance_text,
            _invoice_is_paid_text,
        ],
        "Ù„ÛŒØ³Øª ÙØ§Ú©ØªÙˆØ±Ù‡Ø§ Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.",
        include_fields=["TxnID", "RefNumber", "CustomerRef", "TxnDate", "DueDate", "TotalAmount", "BalanceRemaining", "AmountDue"],
    )
    return maybe_export_table_result(result, args, "quickbooks_invoices", "Invoices", "Ù„ÛŒØ³Øª ÙØ§Ú©ØªÙˆØ±Ù‡Ø§ÛŒ QuickBooks Ø¨Ù‡ Ø§Ú©Ø³Ù„ Ø®Ø±ÙˆØ¬ÛŒ Ø´Ø¯.")


def _real_quickbooks_get_invoice(args: Dict[str, Any]) -> Dict[str, Any]:
    response = process_qbxml_request(
        build_query_request(
            "InvoiceQueryRq",
            ["TxnID", "RefNumber", "CustomerRef", "TxnDate", "DueDate", "TotalAmount", "BalanceRemaining", "InvoiceLineRet"],
        )
    )
    if not response.get("ok"):
        return {"type": "error", "message": response.get("error", "QuickBooks Ø¯Ø± Ø¯Ø³ØªØ±Ø³ Ù†ÛŒØ³Øª.")}
    try:
        root = ET.fromstring(response["xml"])
    except ET.ParseError:
        return {"type": "error", "message": "Ù¾Ø§Ø³Ø® QuickBooks Ù‚Ø§Ø¨Ù„ Ù¾Ø±Ø¯Ø§Ø²Ø´ Ù†Ø¨ÙˆØ¯."}

    ref_number = str(args.get("ref_number", "")).strip()
    txn_id = str(args.get("txn_id", "")).strip()
    query_text = str(args.get("invoice") or args.get("customer") or "").strip()
    invoice_match: ET.Element | None = None
    for element in root.findall(".//InvoiceRet"):
        if txn_id and get_xml_text(element, "TxnID") == txn_id:
            invoice_match = element
            break
        if ref_number and get_xml_text(element, "RefNumber") == ref_number:
            invoice_match = element
            break
        if query_text and query_text in get_xml_text(element, "CustomerRef/FullName"):
            invoice_match = element
            break
    if invoice_match is None:
        return {"type": "clarification_required", "message": "ÙØ§Ú©ØªÙˆØ± Ù…ÙˆØ±Ø¯Ù†Ø¸Ø± Ù¾ÛŒØ¯Ø§ Ù†Ø´Ø¯. Ø´Ù…Ø§Ø±Ù‡ ÛŒØ§ Ø´Ù†Ø§Ø³Ù‡ Ø¯Ù‚ÛŒÙ‚â€ŒØªØ± Ø¨ÙØ±Ø³ØªÛŒØ¯.", "missing_fields": ["ref_number_or_txn_id"]}

    columns = ["TxnID", "RefNumber", "CustomerName", "TxnDate", "DueDate", "ItemName", "Description", "Quantity", "Rate", "Amount"]
    rows: list[list[str]] = []
    for line in invoice_match.findall("./InvoiceLineRet"):
        rows.append(
            [
                get_xml_text(invoice_match, "TxnID"),
                get_xml_text(invoice_match, "RefNumber"),
                get_xml_text(invoice_match, "CustomerRef/FullName"),
                get_xml_text(invoice_match, "TxnDate"),
                get_xml_text(invoice_match, "DueDate"),
                get_xml_text(line, "ItemRef/FullName"),
                get_xml_text(line, "Desc"),
                get_xml_text(line, "Quantity"),
                get_xml_text(line, "Rate"),
                get_xml_text(line, "Amount"),
            ]
        )
    if not rows:
        rows.append(
            [
                get_xml_text(invoice_match, "TxnID"),
                get_xml_text(invoice_match, "RefNumber"),
                get_xml_text(invoice_match, "CustomerRef/FullName"),
                get_xml_text(invoice_match, "TxnDate"),
                get_xml_text(invoice_match, "DueDate"),
                "",
                "",
                "",
                "",
                get_xml_text(invoice_match, "TotalAmount"),
            ]
        )
    return table_result("Ø¬Ø²Ø¦ÛŒØ§Øª ÙØ§Ú©ØªÙˆØ± Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.", columns, rows)


def _real_quickbooks_list_sales_orders(args: Dict[str, Any]) -> Dict[str, Any]:
    result = run_structured_query_table(
        "SalesOrderQueryRq",
        "SalesOrderRet",
        ["TxnID", "RefNumber", "CustomerName", "TxnDate", "TotalAmount", "IsFullyInvoiced"],
        ["TxnID", "RefNumber", "CustomerRef/FullName", "TxnDate", "TotalAmount", "IsFullyInvoiced"],
        "Ù„ÛŒØ³Øª Ø³ÙØ§Ø±Ø´â€ŒÙ‡Ø§ÛŒ ÙØ±ÙˆØ´ Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.",
        include_fields=["TxnID", "RefNumber", "CustomerRef", "TxnDate", "TotalAmount", "IsFullyInvoiced"],
    )
    return maybe_export_table_result(result, args, "quickbooks_sales_orders", "SalesOrders", "Ù„ÛŒØ³Øª Ø³ÙØ§Ø±Ø´â€ŒÙ‡Ø§ÛŒ ÙØ±ÙˆØ´ Ø¨Ù‡ Ø§Ú©Ø³Ù„ Ø®Ø±ÙˆØ¬ÛŒ Ø´Ø¯.")


def _real_quickbooks_list_credit_memos(args: Dict[str, Any]) -> Dict[str, Any]:
    result = run_structured_query_table(
        "CreditMemoQueryRq",
        "CreditMemoRet",
        ["TxnID", "RefNumber", "CustomerName", "TxnDate", "TotalAmount", "RemainingCredit"],
        ["TxnID", "RefNumber", "CustomerRef/FullName", "TxnDate", "TotalAmount", _remaining_credit_text],
        "Ù„ÛŒØ³Øª Credit Memo Ù‡Ø§ Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.",
        include_fields=["TxnID", "RefNumber", "CustomerRef", "TxnDate", "TotalAmount", "RemainingCredit", "BalanceRemaining"],
    )
    return maybe_export_table_result(result, args, "quickbooks_credit_memos", "CreditMemos", "Ù„ÛŒØ³Øª Credit Memo Ù‡Ø§ Ø¨Ù‡ Ø§Ú©Ø³Ù„ Ø®Ø±ÙˆØ¬ÛŒ Ø´Ø¯.")


def _real_quickbooks_list_item_receipts(args: Dict[str, Any]) -> Dict[str, Any]:
    result = run_structured_query_table(
        "ItemReceiptQueryRq",
        "ItemReceiptRet",
        ["TxnID", "RefNumber", "VendorName", "TxnDate", "TotalAmount"],
        ["TxnID", "RefNumber", "VendorRef/FullName", "TxnDate", "TotalAmount"],
        "Ù„ÛŒØ³Øª Ø±Ø³ÛŒØ¯Ù‡Ø§ÛŒ Ú©Ø§Ù„Ø§ Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.",
        include_fields=["TxnID", "RefNumber", "VendorRef", "TxnDate", "TotalAmount"],
    )
    return maybe_export_table_result(result, args, "quickbooks_item_receipts", "ItemReceipts", "Ù„ÛŒØ³Øª Ø±Ø³ÛŒØ¯Ù‡Ø§ÛŒ Ú©Ø§Ù„Ø§ Ø¨Ù‡ Ø§Ú©Ø³Ù„ Ø®Ø±ÙˆØ¬ÛŒ Ø´Ø¯.")


def _real_quickbooks_list_checks(args: Dict[str, Any]) -> Dict[str, Any]:
    result = run_structured_query_table(
        "CheckQueryRq",
        "CheckRet",
        ["TxnID", "RefNumber", "PayeeName", "TxnDate", "Amount", "AccountName"],
        ["TxnID", "RefNumber", _payee_name_text, "TxnDate", "Amount", "AccountRef/FullName"],
        "Ù„ÛŒØ³Øª Ú†Ú©â€ŒÙ‡Ø§ Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.",
        include_fields=["TxnID", "RefNumber", "PayeeEntityRef", "EntityRef", "TxnDate", "Amount", "AccountRef"],
    )
    return maybe_export_table_result(result, args, "quickbooks_checks", "Checks", "Ù„ÛŒØ³Øª Ú†Ú©â€ŒÙ‡Ø§ Ø¨Ù‡ Ø§Ú©Ø³Ù„ Ø®Ø±ÙˆØ¬ÛŒ Ø´Ø¯.")


def _real_quickbooks_list_deposits(args: Dict[str, Any]) -> Dict[str, Any]:
    result = run_structured_query_table(
        "DepositQueryRq",
        "DepositRet",
        ["TxnID", "TxnDate", "DepositToAccountName", "TotalAmount"],
        ["TxnID", "TxnDate", "DepositToAccountRef/FullName", "TotalAmount"],
        "Ù„ÛŒØ³Øª ÙˆØ§Ø±ÛŒØ²ÛŒâ€ŒÙ‡Ø§ Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.",
        include_fields=["TxnID", "TxnDate", "DepositToAccountRef", "TotalAmount"],
    )
    return maybe_export_table_result(result, args, "quickbooks_deposits", "Deposits", "Ù„ÛŒØ³Øª ÙˆØ§Ø±ÛŒØ²ÛŒâ€ŒÙ‡Ø§ Ø¨Ù‡ Ø§Ú©Ø³Ù„ Ø®Ø±ÙˆØ¬ÛŒ Ø´Ø¯.")


def _real_quickbooks_list_transfers(args: Dict[str, Any]) -> Dict[str, Any]:
    response = process_qbxml_request(
        build_query_request(
            "TransferQueryRq",
            ["TxnID", "TxnDate", "FromAccountRef", "ToAccountRef", "Amount", "Memo"],
        )
    )
    return _transfer_error_or_table(response, "Ù„ÛŒØ³Øª Ø§Ù†ØªÙ‚Ø§Ù„â€ŒÙ‡Ø§ Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.")


def _real_quickbooks_list_credit_card_charges(args: Dict[str, Any]) -> Dict[str, Any]:
    result = run_structured_query_table(
        "CreditCardChargeQueryRq",
        "CreditCardChargeRet",
        ["TxnID", "RefNumber", "PayeeName", "TxnDate", "Amount", "AccountName"],
        ["TxnID", "RefNumber", _payee_name_text, "TxnDate", "Amount", "AccountRef/FullName"],
        "Ù„ÛŒØ³Øª Ø®Ø±Ø¬â€ŒÙ‡Ø§ÛŒ Ú©Ø§Ø±Øª Ø§Ø¹ØªØ¨Ø§Ø±ÛŒ Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.",
        include_fields=["TxnID", "RefNumber", "PayeeEntityRef", "EntityRef", "TxnDate", "Amount", "AccountRef"],
    )
    return maybe_export_table_result(result, args, "quickbooks_credit_card_charges", "CardCharges", "Ù„ÛŒØ³Øª Ø®Ø±Ø¬â€ŒÙ‡Ø§ÛŒ Ú©Ø§Ø±Øª Ø§Ø¹ØªØ¨Ø§Ø±ÛŒ Ø¨Ù‡ Ø§Ú©Ø³Ù„ Ø®Ø±ÙˆØ¬ÛŒ Ø´Ø¯.")


def quickbooks_list_credit_card_credits(args: Dict[str, Any]) -> Dict[str, Any]:
    result = run_structured_query_table(
        "CreditCardCreditQueryRq",
        "CreditCardCreditRet",
        ["TxnID", "RefNumber", "PayeeName", "TxnDate", "Amount", "AccountName"],
        ["TxnID", "RefNumber", _payee_name_text, "TxnDate", "Amount", "AccountRef/FullName"],
        "Ù„ÛŒØ³Øª Ø¨Ø±Ú¯Ø´Øªâ€ŒÙ‡Ø§ÛŒ Ú©Ø§Ø±Øª Ø§Ø¹ØªØ¨Ø§Ø±ÛŒ Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.",
        include_fields=["TxnID", "RefNumber", "PayeeEntityRef", "EntityRef", "TxnDate", "Amount", "AccountRef"],
    )
    return maybe_export_table_result(result, args, "quickbooks_credit_card_credits", "CardCredits", "Ù„ÛŒØ³Øª Ø¨Ø±Ú¯Ø´Øªâ€ŒÙ‡Ø§ÛŒ Ú©Ø§Ø±Øª Ø§Ø¹ØªØ¨Ø§Ø±ÛŒ Ø¨Ù‡ Ø§Ú©Ø³Ù„ Ø®Ø±ÙˆØ¬ÛŒ Ø´Ø¯.")


def _real_quickbooks_list_classes(args: Dict[str, Any]) -> Dict[str, Any]:
    result = run_query_table("ClassQueryRq", "ClassRet", ["ListID", "FullName", "Name", "IsActive"], "Ù„ÛŒØ³Øª Ú©Ù„Ø§Ø³â€ŒÙ‡Ø§ Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.")
    return maybe_export_table_result(result, args, "quickbooks_classes", "Classes", "Ù„ÛŒØ³Øª Ú©Ù„Ø§Ø³â€ŒÙ‡Ø§ Ø¨Ù‡ Ø§Ú©Ø³Ù„ Ø®Ø±ÙˆØ¬ÛŒ Ø´Ø¯.")


def _real_quickbooks_list_terms(args: Dict[str, Any]) -> Dict[str, Any]:
    response = process_qbxml_request(build_qbxml_envelope("<TermsQueryRq requestID=\"1\" />"))
    if not response.get("ok"):
        return {"type": "error", "message": response.get("error", "QuickBooks Ø¯Ø± Ø¯Ø³ØªØ±Ø³ Ù†ÛŒØ³Øª.")}
    try:
        root = ET.fromstring(response["xml"])
    except ET.ParseError:
        return {"type": "error", "message": "Ù¾Ø§Ø³Ø® QuickBooks Ù‚Ø§Ø¨Ù„ Ù¾Ø±Ø¯Ø§Ø²Ø´ Ù†Ø¨ÙˆØ¯."}
    rows: list[list[str]] = []
    for tag_name, type_name in [("StandardTermsRet", "Standard"), ("DateDrivenTermsRet", "DateDriven")]:
        for element in root.findall(f".//{tag_name}"):
            rows.append([get_xml_text(element, "ListID"), get_xml_text(element, "Name"), get_xml_text(element, "IsActive"), type_name])
    result = table_result("Ù„ÛŒØ³Øª Ø´Ø±Ø§ÛŒØ· Ù¾Ø±Ø¯Ø§Ø®Øª Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.", ["ListID", "Name", "IsActive", "Type"], rows)
    return maybe_export_table_result(result, args, "quickbooks_terms", "Terms", "Ù„ÛŒØ³Øª Ø´Ø±Ø§ÛŒØ· Ù¾Ø±Ø¯Ø§Ø®Øª Ø¨Ù‡ Ø§Ú©Ø³Ù„ Ø®Ø±ÙˆØ¬ÛŒ Ø´Ø¯.")


def _real_quickbooks_list_payment_methods(args: Dict[str, Any]) -> Dict[str, Any]:
    result = run_query_table("PaymentMethodQueryRq", "PaymentMethodRet", ["ListID", "Name", "IsActive"], "Ù„ÛŒØ³Øª Ø±ÙˆØ´â€ŒÙ‡Ø§ÛŒ Ù¾Ø±Ø¯Ø§Ø®Øª Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.")
    return maybe_export_table_result(result, args, "quickbooks_payment_methods", "PaymentMethods", "Ù„ÛŒØ³Øª Ø±ÙˆØ´â€ŒÙ‡Ø§ÛŒ Ù¾Ø±Ø¯Ø§Ø®Øª Ø¨Ù‡ Ø§Ú©Ø³Ù„ Ø®Ø±ÙˆØ¬ÛŒ Ø´Ø¯.")


def _real_quickbooks_list_sales_reps(args: Dict[str, Any]) -> Dict[str, Any]:
    result = run_structured_query_table(
        "SalesRepQueryRq",
        "SalesRepRet",
        ["ListID", "Initial", "IsActive", "SalesRepEntityRef"],
        ["ListID", "Initial", "IsActive", "SalesRepEntityRef/FullName"],
        "Ù„ÛŒØ³Øª Ù†Ù…Ø§ÛŒÙ†Ø¯Ù‡â€ŒÙ‡Ø§ÛŒ ÙØ±ÙˆØ´ Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.",
        include_fields=["ListID", "Initial", "IsActive", "SalesRepEntityRef"],
    )
    return maybe_export_table_result(result, args, "quickbooks_sales_reps", "SalesReps", "Ù„ÛŒØ³Øª Ù†Ù…Ø§ÛŒÙ†Ø¯Ù‡â€ŒÙ‡Ø§ÛŒ ÙØ±ÙˆØ´ Ø¨Ù‡ Ø§Ú©Ø³Ù„ Ø®Ø±ÙˆØ¬ÛŒ Ø´Ø¯.")


def _real_quickbooks_list_customer_types(args: Dict[str, Any]) -> Dict[str, Any]:
    result = run_query_table("CustomerTypeQueryRq", "CustomerTypeRet", ["ListID", "Name", "FullName", "IsActive"], "Ù„ÛŒØ³Øª Ù†ÙˆØ¹ Ù…Ø´ØªØ±ÛŒâ€ŒÙ‡Ø§ Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.")
    return maybe_export_table_result(result, args, "quickbooks_customer_types", "CustomerTypes", "Ù„ÛŒØ³Øª Ù†ÙˆØ¹ Ù…Ø´ØªØ±ÛŒâ€ŒÙ‡Ø§ Ø¨Ù‡ Ø§Ú©Ø³Ù„ Ø®Ø±ÙˆØ¬ÛŒ Ø´Ø¯.")


def _real_quickbooks_list_vendor_types(args: Dict[str, Any]) -> Dict[str, Any]:
    result = run_query_table("VendorTypeQueryRq", "VendorTypeRet", ["ListID", "Name", "FullName", "IsActive"], "Ù„ÛŒØ³Øª Ù†ÙˆØ¹ ÙØ±ÙˆØ´Ù†Ø¯Ù‡â€ŒÙ‡Ø§ Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.")
    return maybe_export_table_result(result, args, "quickbooks_vendor_types", "VendorTypes", "Ù„ÛŒØ³Øª Ù†ÙˆØ¹ ÙØ±ÙˆØ´Ù†Ø¯Ù‡â€ŒÙ‡Ø§ Ø¨Ù‡ Ø§Ú©Ø³Ù„ Ø®Ø±ÙˆØ¬ÛŒ Ø´Ø¯.")


def _real_quickbooks_list_price_levels(args: Dict[str, Any]) -> Dict[str, Any]:
    result = run_query_table("PriceLevelQueryRq", "PriceLevelRet", ["ListID", "Name", "IsActive", "PriceLevelType"], "Ù„ÛŒØ³Øª Ø³Ø·Ø­ Ù‚ÛŒÙ…Øªâ€ŒÙ‡Ø§ Ø¯Ø±ÛŒØ§ÙØª Ø´Ø¯.")
    return maybe_export_table_result(result, args, "quickbooks_price_levels", "PriceLevels", "Ù„ÛŒØ³Øª Ø³Ø·Ø­ Ù‚ÛŒÙ…Øªâ€ŒÙ‡Ø§ Ø¨Ù‡ Ø§Ú©Ø³Ù„ Ø®Ø±ÙˆØ¬ÛŒ Ø´Ø¯.")


QUICKBOOKS_TOOL_FUNCTIONS = {
    "quickbooks_check_connection": quickbooks_check_connection,
    "quickbooks_get_company_info": quickbooks_get_company_info,
    "quickbooks_get_preferences": quickbooks_get_preferences,
    "quickbooks_get_sdk_status": quickbooks_get_sdk_status,
    "quickbooks_refresh_connection": quickbooks_refresh_connection,
    "quickbooks_list_customers": quickbooks_list_customers,
    "quickbooks_get_customer": quickbooks_get_customer,
    "quickbooks_search_customer": quickbooks_search_customer,
    "quickbooks_export_customers_excel": quickbooks_export_customers_excel,
    "quickbooks_get_customer_balance": _real_quickbooks_get_customer_balance,
    "quickbooks_get_customer_open_invoices": quickbooks_get_customer_open_invoices,
    "quickbooks_get_customer_transactions": quickbooks_get_customer_transactions,
    "quickbooks_create_customer": quickbooks_create_customer,
    "quickbooks_update_customer": quickbooks_update_customer,
    "quickbooks_deactivate_customer": quickbooks_deactivate_customer,
    "quickbooks_list_vendors": quickbooks_list_vendors,
    "quickbooks_get_vendor": quickbooks_get_vendor,
    "quickbooks_search_vendor": quickbooks_search_vendor,
    "quickbooks_export_vendors_excel": quickbooks_export_vendors_excel,
    "quickbooks_get_vendor_balance": _real_quickbooks_get_vendor_balance,
    "quickbooks_get_vendor_open_bills": quickbooks_get_vendor_open_bills,
    "quickbooks_get_vendor_transactions": quickbooks_get_vendor_transactions,
    "quickbooks_create_vendor": quickbooks_create_vendor,
    "quickbooks_update_vendor": quickbooks_update_vendor,
    "quickbooks_deactivate_vendor": quickbooks_deactivate_vendor,
    "quickbooks_list_accounts": quickbooks_list_accounts,
    "quickbooks_get_account": quickbooks_get_account,
    "quickbooks_search_account": quickbooks_search_account,
    "quickbooks_get_account_balance": quickbooks_get_account_balance,
    "quickbooks_export_chart_of_accounts": quickbooks_export_chart_of_accounts,
    "quickbooks_create_account": quickbooks_create_account,
    "quickbooks_update_account": quickbooks_update_account,
    "quickbooks_deactivate_account": quickbooks_deactivate_account,
    "quickbooks_list_items": quickbooks_list_items,
    "quickbooks_get_item": quickbooks_get_item,
    "quickbooks_search_item": quickbooks_search_item,
    "quickbooks_list_inventory_items": _real_quickbooks_list_inventory_items,
    "quickbooks_get_inventory_status": quickbooks_get_inventory_status,
    "quickbooks_get_item_quantity": quickbooks_get_item_quantity,
    "quickbooks_inventory_summary_report": quickbooks_inventory_summary_report,
    "quickbooks_inventory_valuation_report": quickbooks_inventory_valuation_report,
    "quickbooks_get_low_stock_items": quickbooks_get_low_stock_items,
    "quickbooks_create_item": quickbooks_create_item,
    "quickbooks_update_item": quickbooks_update_item,
    "quickbooks_adjust_inventory": quickbooks_adjust_inventory,
    "quickbooks_list_invoices": _real_quickbooks_list_invoices,
    "quickbooks_get_invoice": _real_quickbooks_get_invoice,
    "quickbooks_get_open_invoices": quickbooks_get_open_invoices,
    "quickbooks_create_invoice": quickbooks_create_invoice,
    "quickbooks_update_invoice": quickbooks_update_invoice,
    "quickbooks_void_invoice": quickbooks_void_invoice,
    "quickbooks_create_sales_receipt": quickbooks_create_sales_receipt,
    "quickbooks_receive_payment": quickbooks_receive_payment,
    "quickbooks_list_sales_receipts": quickbooks_list_sales_receipts,
    "quickbooks_list_payments": _real_quickbooks_list_payments,
    "quickbooks_apply_payment_to_invoice": quickbooks_apply_payment_to_invoice,
    "quickbooks_create_credit_memo": quickbooks_create_credit_memo,
    "quickbooks_list_estimates": quickbooks_list_estimates,
    "quickbooks_list_sales_orders": _real_quickbooks_list_sales_orders,
    "quickbooks_list_credit_memos": _real_quickbooks_list_credit_memos,
    "quickbooks_list_purchase_orders": _real_quickbooks_list_purchase_orders,
    "quickbooks_create_purchase_order": quickbooks_create_purchase_order,
    "quickbooks_list_bills": _real_quickbooks_list_bills,
    "quickbooks_list_item_receipts": _real_quickbooks_list_item_receipts,
    "quickbooks_get_unpaid_bills": quickbooks_get_unpaid_bills,
    "quickbooks_create_bill": quickbooks_create_bill,
    "quickbooks_pay_bill": quickbooks_pay_bill,
    "quickbooks_create_vendor_credit": quickbooks_create_vendor_credit,
    "quickbooks_create_item_receipt": quickbooks_create_item_receipt,
    "quickbooks_list_checks": _real_quickbooks_list_checks,
    "quickbooks_create_check": quickbooks_create_check,
    "quickbooks_list_deposits": _real_quickbooks_list_deposits,
    "quickbooks_create_deposit": quickbooks_create_deposit,
    "quickbooks_transfer_between_accounts": quickbooks_transfer_between_accounts,
    "quickbooks_list_transfers": _real_quickbooks_list_transfers,
    "quickbooks_list_credit_card_charges": _real_quickbooks_list_credit_card_charges,
    "quickbooks_list_credit_card_credits": quickbooks_list_credit_card_credits,
    "quickbooks_create_credit_card_charge": quickbooks_create_credit_card_charge,
    "quickbooks_create_credit_card_credit": quickbooks_create_credit_card_credit,
    "quickbooks_create_journal_entry": quickbooks_create_journal_entry,
    "quickbooks_list_journal_entries": _real_quickbooks_list_journal_entries,
    "quickbooks_get_journal_entry": quickbooks_get_journal_entry,
    "quickbooks_list_classes": _real_quickbooks_list_classes,
    "quickbooks_list_terms": _real_quickbooks_list_terms,
    "quickbooks_list_payment_methods": _real_quickbooks_list_payment_methods,
    "quickbooks_list_sales_reps": _real_quickbooks_list_sales_reps,
    "quickbooks_list_customer_types": _real_quickbooks_list_customer_types,
    "quickbooks_list_vendor_types": _real_quickbooks_list_vendor_types,
    "quickbooks_list_price_levels": _real_quickbooks_list_price_levels,
    "quickbooks_report_profit_and_loss": quickbooks_report_profit_and_loss,
    "quickbooks_report_balance_sheet": quickbooks_report_balance_sheet,
    "quickbooks_report_trial_balance": quickbooks_report_trial_balance,
    "quickbooks_report_general_ledger": _real_quickbooks_report_general_ledger,
    "quickbooks_report_open_invoices": quickbooks_report_open_invoices,
    "quickbooks_report_unpaid_bills": quickbooks_report_unpaid_bills,
    "quickbooks_report_sales_by_customer": quickbooks_report_sales_by_customer,
    "quickbooks_report_sales_by_item": quickbooks_report_sales_by_item,
    "quickbooks_report_sales_by_rep": quickbooks_report_sales_by_rep,
    "quickbooks_report_purchase_by_vendor": quickbooks_report_purchase_by_vendor,
    "quickbooks_report_purchase_by_item": quickbooks_report_purchase_by_item,
    "quickbooks_report_customer_balance_summary": quickbooks_report_customer_balance_summary,
    "quickbooks_report_vendor_balance_summary": quickbooks_report_vendor_balance_summary,
    "quickbooks_report_inventory_stock_status": quickbooks_report_inventory_stock_status,
    "quickbooks_report_inventory_valuation": quickbooks_report_inventory_valuation,
    "quickbooks_report_transaction_list_by_date": _real_quickbooks_report_transaction_list_by_date,
    "quickbooks_report_audit_trail": quickbooks_report_audit_trail,
    "quickbooks_export_customers_vendors_excel": quickbooks_export_customers_vendors_excel,
    "quickbooks_export_report_excel": quickbooks_export_report_excel,
    "quickbooks_export_selected_data_excel": quickbooks_export_selected_data_excel,
    "quickbooks_run_multi_step_workflow": quickbooks_run_multi_step_workflow,
    "quickbooks_create_invoice_dry_run": quickbooks_create_invoice,
    "quickbooks_receive_payment_dry_run": quickbooks_receive_payment,
    "quickbooks_transfer_between_accounts_dry_run": quickbooks_transfer_between_accounts,
    "quickbooks_adjust_inventory_dry_run": quickbooks_adjust_inventory,
    "quickbooks_create_journal_entry_dry_run": quickbooks_create_journal_entry,
}

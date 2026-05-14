from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
from openpyxl import load_workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from db import EXPORTS_DIR, UPLOADS_DIR
from integrations.office_integration import get_pywin32_modules
from services.action_planner import build_confirmation_result


ALLOWED_TARGETS = {"last_exported_file", "last_uploaded_sales_file"}


def latest_file_in(directory: Path, suffixes: tuple[str, ...]) -> Optional[Path]:
    directory.mkdir(parents=True, exist_ok=True)
    files = [
        path
        for path in directory.iterdir()
        if path.is_file()
        and path.suffix.lower() in suffixes
        and not path.name.startswith("~$")
    ]
    if not files:
        return None
    return max(files, key=lambda path: path.stat().st_mtime)


def resolve_excel_target(args: Dict[str, Any]) -> Optional[Path]:
    target = args.get("target", "last_exported_file")
    if target not in ALLOWED_TARGETS:
        return None

    if target == "last_uploaded_sales_file":
        return latest_file_in(UPLOADS_DIR, (".xlsx", ".csv"))

    return latest_file_in(EXPORTS_DIR, (".xlsx", ".xlsm"))


def load_target_workbook(args: Dict[str, Any]):
    file_path = resolve_excel_target(args)
    if not file_path:
        return None, None

    if file_path.suffix.lower() == ".csv":
        dataframe = pd.read_csv(file_path)
        xlsx_path = EXPORTS_DIR / f"{file_path.stem}_converted.xlsx"
        dataframe.to_excel(xlsx_path, index=False)
        file_path = xlsx_path

    workbook = load_workbook(file_path)
    return file_path, workbook


def select_sheet(workbook, sheet_name: str = "auto"):
    if sheet_name and sheet_name != "auto" and sheet_name in workbook.sheetnames:
        return workbook[sheet_name]
    return workbook[workbook.sheetnames[0]]


def save_result(file_path: Path, workbook, message: str) -> Dict[str, Any]:
    output_path = file_path
    try:
        workbook.save(output_path)
    except PermissionError:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = file_path.with_name(f"{file_path.stem}_{timestamp}{file_path.suffix}")
        workbook.save(output_path)
    return {
        "type": "file",
        "message": message,
        "file_path": str(output_path),
        "download_url": f"/api/download?path={output_path.name}",
    }


def no_file_error() -> Dict[str, Any]:
    return {
        "type": "error",
        "message": "فایل مجاز برای عملیات Excel پیدا نشد.",
    }


def autofit_sheet_columns(sheet) -> None:
    for column_cells in sheet.columns:
        max_length = 0
        column_letter = get_column_letter(column_cells[0].column)
        for cell in column_cells:
            value = "" if cell.value is None else str(cell.value)
            max_length = max(max_length, len(value))
        sheet.column_dimensions[column_letter].width = min(max(max_length + 3, 10), 42)


def style_header(sheet) -> None:
    fill = PatternFill("solid", fgColor="1F5F53")
    font = Font(color="FFFFFF", bold=True)
    for cell in sheet[1]:
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(horizontal="center")


def create_table_for_sheet(sheet) -> None:
    if sheet.max_row < 2 or sheet.max_column < 1:
        return

    table_name = f"Table_{sheet.title.replace(' ', '_')[:20]}"
    ref = f"A1:{get_column_letter(sheet.max_column)}{sheet.max_row}"
    existing_names = {table.displayName for table in sheet.tables.values()}
    if table_name in existing_names:
        return

    table = Table(displayName=table_name, ref=ref)
    table.tableStyleInfo = TableStyleInfo(
        name="TableStyleMedium2",
        showFirstColumn=False,
        showLastColumn=False,
        showRowStripes=True,
        showColumnStripes=False,
    )
    sheet.add_table(table)


def excel_auto_format_last_export(args: Dict[str, Any]) -> Dict[str, Any]:
    file_path, workbook = load_target_workbook(args)
    if not file_path:
        return no_file_error()

    for sheet in workbook.worksheets:
        style_header(sheet)
        autofit_sheet_columns(sheet)
        if args.get("create_tables", True):
            create_table_for_sheet(sheet)
        sheet.freeze_panes = "A2"

    result = save_result(file_path, workbook, "فایل Excel قالب‌بندی و آماده شد.")
    if args.get("open_excel"):
        excel_open_file({"target": args.get("target", "last_exported_file")})
    return result


def excel_open_file(args: Dict[str, Any]) -> Dict[str, Any]:
    file_path = resolve_excel_target(args)
    if not file_path:
        return no_file_error()

    try:
        import os

        os.startfile(file_path)
        return {
            "type": "text",
            "message": "فایل Excel باز شد.",
            "file_path": str(file_path),
        }
    except Exception:
        return {
            "type": "error",
            "message": "باز کردن فایل Excel ممکن نشد.",
        }


def excel_create_table(args: Dict[str, Any]) -> Dict[str, Any]:
    file_path, workbook = load_target_workbook(args)
    if not file_path:
        return no_file_error()
    sheet = select_sheet(workbook, args.get("sheet", "auto"))
    create_table_for_sheet(sheet)
    return save_result(file_path, workbook, "جدول Excel ساخته شد.")


def excel_create_summary_sheet(args: Dict[str, Any]) -> Dict[str, Any]:
    file_path, workbook = load_target_workbook(args)
    if not file_path:
        return no_file_error()

    if "Summary" in workbook.sheetnames:
        del workbook["Summary"]
    summary = workbook.create_sheet("Summary")
    summary.append(["Sheet", "Rows", "Columns"])
    for sheet in workbook.worksheets:
        if sheet.title != "Summary":
            summary.append([sheet.title, max(sheet.max_row - 1, 0), sheet.max_column])
    style_header(summary)
    autofit_sheet_columns(summary)
    return save_result(file_path, workbook, "شیت خلاصه ساخته شد.")


def excel_clean_table(args: Dict[str, Any]) -> Dict[str, Any]:
    summary = {
        "action": "پاک‌سازی جدول Excel",
        "target": args.get("target", "last_exported_file"),
        "changes": ["remove_empty_rows", "remove_empty_columns", "trim_text", "fix_dates"],
    }
    return build_confirmation_result(
        tool="excel_clean_table",
        args=args,
        summary=summary,
        executor="excel_mutation",
    )


def excel_add_column(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_confirmation_result(
        tool="excel_add_column",
        args=args,
        summary={
            "action": "افزودن ستون Excel",
            "column_name": args.get("column_name", "ستون جدید"),
            "formula_description": args.get("formula_description", ""),
        },
        executor="excel_mutation",
    )


def excel_delete_column(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_confirmation_result(
        tool="excel_delete_column",
        args=args,
        summary={"action": "حذف ستون Excel", "column_name": args.get("column_name", "")},
        executor="excel_mutation",
    )


def excel_rename_column(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_confirmation_result(
        tool="excel_rename_column",
        args=args,
        summary={
            "action": "تغییر نام ستون Excel",
            "old_name": args.get("old_name", ""),
            "new_name": args.get("new_name", ""),
        },
        executor="excel_mutation",
    )


def excel_apply_formula(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_confirmation_result(
        tool="excel_apply_formula",
        args=args,
        summary={
            "action": "اعمال فرمول Excel",
            "column_name": args.get("column_name", ""),
            "formula_description": args.get("formula_description", ""),
        },
        executor="excel_mutation",
    )


def excel_sort_table(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_confirmation_result(
        tool="excel_sort_table",
        args=args,
        summary={"action": "مرتب‌سازی جدول Excel", "column_name": args.get("column_name", "")},
        executor="excel_mutation",
    )


def excel_filter_table(args: Dict[str, Any]) -> Dict[str, Any]:
    file_path, workbook = load_target_workbook(args)
    if not file_path:
        return no_file_error()
    sheet = select_sheet(workbook, args.get("sheet", "auto"))
    sheet.auto_filter.ref = f"A1:{get_column_letter(sheet.max_column)}{sheet.max_row}"
    return save_result(file_path, workbook, "فیلتر جدول فعال شد.")


def excel_create_dashboard_sheet(args: Dict[str, Any]) -> Dict[str, Any]:
    file_path, workbook = load_target_workbook(args)
    if not file_path:
        return no_file_error()
    if "Dashboard" in workbook.sheetnames:
        del workbook["Dashboard"]
    dashboard = workbook.create_sheet("Dashboard", 0)
    dashboard.append(["شاخص", "مقدار"])
    dashboard.append(["تعداد شیت‌ها", len(workbook.sheetnames) - 1])
    dashboard.append(["آخرین فایل", file_path.name])
    style_header(dashboard)
    autofit_sheet_columns(dashboard)
    return save_result(file_path, workbook, "داشبورد ساده ساخته شد.")


def excel_fix_dates(args: Dict[str, Any]) -> Dict[str, Any]:
    return build_confirmation_result(
        tool="excel_fix_dates",
        args=args,
        summary={"action": "اصلاح تاریخ‌ها در Excel"},
        executor="excel_mutation",
    )


def excel_autofit_columns(args: Dict[str, Any]) -> Dict[str, Any]:
    file_path, workbook = load_target_workbook(args)
    if not file_path:
        return no_file_error()
    for sheet in workbook.worksheets:
        autofit_sheet_columns(sheet)
    return save_result(file_path, workbook, "عرض ستون‌ها تنظیم شد.")


def excel_freeze_header(args: Dict[str, Any]) -> Dict[str, Any]:
    file_path, workbook = load_target_workbook(args)
    if not file_path:
        return no_file_error()
    sheet = select_sheet(workbook, args.get("sheet", "auto"))
    sheet.freeze_panes = "A2"
    return save_result(file_path, workbook, "ردیف عنوان ثابت شد.")


def excel_apply_professional_style(args: Dict[str, Any]) -> Dict[str, Any]:
    return excel_auto_format_last_export({**args, "create_tables": True})


def excel_calculate_column_totals(args: Dict[str, Any]) -> Dict[str, Any]:
    file_path, workbook = load_target_workbook(args)
    if not file_path:
        return no_file_error()
    sheet = select_sheet(workbook, args.get("sheet", "auto"))
    total_row = sheet.max_row + 1
    sheet.cell(row=total_row, column=1).value = "Totals"
    for column in range(2, sheet.max_column + 1):
        column_letter = get_column_letter(column)
        sheet.cell(row=total_row, column=column).value = f"=SUM({column_letter}2:{column_letter}{total_row - 1})"
    return save_result(file_path, workbook, "جمع ستون‌های عددی اضافه شد.")


def excel_create_pivot_summary_like_table(args: Dict[str, Any]) -> Dict[str, Any]:
    return excel_create_summary_sheet(args)


def excel_create_chart(args: Dict[str, Any]) -> Dict[str, Any]:
    file_path, workbook = load_target_workbook(args)
    if not file_path:
        return no_file_error()

    source_sheet = select_sheet(workbook, args.get("sheet", "auto"))
    if source_sheet.max_row < 2 or source_sheet.max_column < 2:
        return {
            "type": "error",
            "message": "برای ساخت نمودار، فایل باید حداقل دو ستون و چند ردیف داده داشته باشد.",
        }

    chart_sheet_name = "Charts"
    if chart_sheet_name in workbook.sheetnames:
        del workbook[chart_sheet_name]
    chart_sheet = workbook.create_sheet(chart_sheet_name)

    data = Reference(
        source_sheet,
        min_col=min(2, source_sheet.max_column),
        max_col=min(2, source_sheet.max_column),
        min_row=1,
        max_row=source_sheet.max_row,
    )
    categories = Reference(
        source_sheet,
        min_col=1,
        max_col=1,
        min_row=2,
        max_row=source_sheet.max_row,
    )

    chart = BarChart()
    chart.title = str(args.get("chart_title") or "Chart")
    chart.y_axis.title = str(args.get("value_title") or "Value")
    chart.x_axis.title = str(args.get("category_title") or source_sheet["A1"].value or "Category")
    chart.add_data(data, titles_from_data=True)
    chart.set_categories(categories)
    chart.height = 10
    chart.width = 18
    chart_sheet.add_chart(chart, "A1")
    chart_sheet["A20"] = f"Source: {source_sheet.title}"

    return save_result(file_path, workbook, "نمودار ساده روی فایل Excel ساخته شد.")


def excel_export_pdf(args: Dict[str, Any]) -> Dict[str, Any]:
    file_path = resolve_excel_target(args)
    if not file_path:
        return no_file_error()

    pythoncom, win32_client = get_pywin32_modules()
    if not pythoncom or not win32_client:
        return {
            "type": "error",
            "message": "برای خروجی PDF، Excel ویندوز و pywin32 باید در دسترس باشد.",
        }

    pdf_path = EXPORTS_DIR / f"{file_path.stem}.pdf"
    excel_app = None
    workbook = None
    try:
        pythoncom.CoInitialize()
        excel_app = win32_client.DispatchEx("Excel.Application")
        excel_app.Visible = False
        workbook = excel_app.Workbooks.Open(str(file_path))
        workbook.ExportAsFixedFormat(0, str(pdf_path))
        return {
            "type": "file",
            "message": "فایل PDF از Excel ساخته شد.",
            "file_path": str(pdf_path),
            "download_url": f"/api/download?path={pdf_path.name}",
        }
    except Exception:
        return {
            "type": "error",
            "message": "خروجی PDF از Excel انجام نشد. مطمئن شوید Microsoft Excel روی ویندوز نصب است.",
        }
    finally:
        if workbook is not None:
            try:
                workbook.Close(False)
            except Exception:
                pass
        if excel_app is not None:
            try:
                excel_app.Quit()
            except Exception:
                pass
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass


def excel_protect_sheet(args: Dict[str, Any]) -> Dict[str, Any]:
    file_path, workbook = load_target_workbook(args)
    if not file_path:
        return no_file_error()
    sheet = select_sheet(workbook, args.get("sheet", "auto"))
    password = str(args.get("password") or "")
    sheet.protection.sheet = True
    if password:
        sheet.protection.set_password(password)
    return save_result(file_path, workbook, "شیت Excel محافظت شد.")


def excel_unprotect_sheet(args: Dict[str, Any]) -> Dict[str, Any]:
    file_path, workbook = load_target_workbook(args)
    if not file_path:
        return no_file_error()
    sheet = select_sheet(workbook, args.get("sheet", "auto"))
    sheet.protection.sheet = False
    return save_result(file_path, workbook, "محافظت شیت Excel برداشته شد.")


def execute_excel_pending_action(action: Dict[str, Any]) -> Dict[str, Any]:
    tool = action["tool"]
    args = action["args"]
    if tool == "excel_clean_table":
        return execute_clean_table(args)
    if tool == "excel_add_column":
        return execute_add_column(args)
    if tool == "excel_delete_column":
        return execute_delete_column(args)
    if tool == "excel_rename_column":
        return execute_rename_column(args)
    if tool in {"excel_apply_formula", "excel_sort_table", "excel_fix_dates"}:
        return {
            "type": "text",
            "message": "این عملیات Excel فعلاً در حالت پیش‌نمایش ثبت شد و اجرای دقیق آن بعداً تکمیل می‌شود.",
        }
    return {"type": "error", "message": "عملیات Excel شناخته نشد."}


def execute_clean_table(args: Dict[str, Any]) -> Dict[str, Any]:
    file_path, workbook = load_target_workbook(args)
    if not file_path:
        return no_file_error()
    sheet = select_sheet(workbook, args.get("sheet", "auto"))

    for row in list(sheet.iter_rows()):
        if all(cell.value in (None, "") for cell in row):
            sheet.delete_rows(row[0].row, 1)

    for col_index in range(sheet.max_column, 0, -1):
        values = [sheet.cell(row=row, column=col_index).value for row in range(1, sheet.max_row + 1)]
        if all(value in (None, "") for value in values):
            sheet.delete_cols(col_index, 1)

    for row in sheet.iter_rows():
        for cell in row:
            if isinstance(cell.value, str):
                cell.value = cell.value.strip()

    autofit_sheet_columns(sheet)
    style_header(sheet)
    return save_result(file_path, workbook, "جدول Excel پاک‌سازی شد.")


def execute_add_column(args: Dict[str, Any]) -> Dict[str, Any]:
    file_path, workbook = load_target_workbook(args)
    if not file_path:
        return no_file_error()
    sheet = select_sheet(workbook, args.get("sheet", "auto"))
    column_name = str(args.get("column_name") or "ستون جدید")
    new_column = sheet.max_column + 1
    sheet.cell(row=1, column=new_column).value = column_name
    style_header(sheet)
    autofit_sheet_columns(sheet)
    return save_result(file_path, workbook, f"ستون {column_name} اضافه شد.")


def find_header_column(sheet, header_name: str) -> Optional[int]:
    for cell in sheet[1]:
        if str(cell.value).strip() == header_name:
            return cell.column
    return None


def execute_delete_column(args: Dict[str, Any]) -> Dict[str, Any]:
    file_path, workbook = load_target_workbook(args)
    if not file_path:
        return no_file_error()
    sheet = select_sheet(workbook, args.get("sheet", "auto"))
    column_name = str(args.get("column_name") or "")
    column_index = find_header_column(sheet, column_name)
    if not column_index:
        return {"type": "error", "message": "ستون موردنظر پیدا نشد."}
    sheet.delete_cols(column_index, 1)
    return save_result(file_path, workbook, f"ستون {column_name} حذف شد.")


def execute_rename_column(args: Dict[str, Any]) -> Dict[str, Any]:
    file_path, workbook = load_target_workbook(args)
    if not file_path:
        return no_file_error()
    sheet = select_sheet(workbook, args.get("sheet", "auto"))
    old_name = str(args.get("old_name") or "")
    new_name = str(args.get("new_name") or "")
    column_index = find_header_column(sheet, old_name)
    if not column_index or not new_name:
        return {"type": "error", "message": "نام ستون برای تغییر کامل نیست."}
    sheet.cell(row=1, column=column_index).value = new_name
    return save_result(file_path, workbook, "نام ستون تغییر کرد.")


EXCEL_TOOL_FUNCTIONS = {
    "excel_open_file": excel_open_file,
    "excel_auto_format_last_export": excel_auto_format_last_export,
    "excel_create_table": excel_create_table,
    "excel_create_summary_sheet": excel_create_summary_sheet,
    "excel_clean_table": excel_clean_table,
    "excel_add_column": excel_add_column,
    "excel_delete_column": excel_delete_column,
    "excel_rename_column": excel_rename_column,
    "excel_apply_formula": excel_apply_formula,
    "excel_sort_table": excel_sort_table,
    "excel_filter_table": excel_filter_table,
    "excel_create_dashboard_sheet": excel_create_dashboard_sheet,
    "excel_fix_dates": excel_fix_dates,
    "excel_autofit_columns": excel_autofit_columns,
    "excel_freeze_header": excel_freeze_header,
    "excel_apply_professional_style": excel_apply_professional_style,
    "excel_calculate_column_totals": excel_calculate_column_totals,
    "excel_create_pivot_summary_like_table": excel_create_pivot_summary_like_table,
    "excel_create_chart": excel_create_chart,
    "excel_create_pivot_summary": excel_create_pivot_summary_like_table,
    "excel_export_pdf": excel_export_pdf,
    "excel_protect_sheet": excel_protect_sheet,
    "excel_unprotect_sheet": excel_unprotect_sheet,
}

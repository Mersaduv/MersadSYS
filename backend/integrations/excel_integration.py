from pathlib import Path
from typing import Dict, List

import pandas as pd

from .office_integration import detect_com_application, get_pywin32_modules


def detect_excel() -> Dict[str, object]:
    return detect_com_application("Excel.Application", "Excel")


def list_open_excel_workbooks() -> Dict[str, object]:
    """Workbookهای باز Excel را برمی‌گرداند."""
    pythoncom, win32_client = get_pywin32_modules()
    if not pythoncom or not win32_client:
        return {
            "type": "error",
            "message": "pywin32 برای دسترسی به Excel نصب نشده است.",
        }

    try:
        pythoncom.CoInitialize()
        excel_app = win32_client.GetActiveObject("Excel.Application")
        workbooks: List[Dict[str, str]] = []

        for workbook in excel_app.Workbooks:
            workbooks.append(
                {
                    "name": str(workbook.Name),
                    "path": str(workbook.FullName),
                }
            )

        return {
            "type": "table",
            "columns": ["name", "path"],
            "rows": [[item["name"], item["path"]] for item in workbooks],
        }
    except Exception:
        return {
            "type": "error",
            "message": "هیچ فایل Excel بازی پیدا نشد یا Excel در دسترس نیست.",
        }
    finally:
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass


def read_active_excel_workbook_info() -> Dict[str, object]:
    """اطلاعات workbook فعال Excel را می‌خواند."""
    pythoncom, win32_client = get_pywin32_modules()
    if not pythoncom or not win32_client:
        return {
            "type": "error",
            "message": "pywin32 برای دسترسی به Excel نصب نشده است.",
        }

    try:
        pythoncom.CoInitialize()
        excel_app = win32_client.GetActiveObject("Excel.Application")
        active_workbook = excel_app.ActiveWorkbook
        if active_workbook is None:
            raise ValueError("No active workbook")

        return {
            "type": "text",
            "message": f"فایل فعال Excel: {active_workbook.Name}",
            "workbook_name": str(active_workbook.Name),
            "workbook_path": str(active_workbook.FullName),
        }
    except Exception:
        return {
            "type": "error",
            "message": "Workbook فعال Excel پیدا نشد.",
        }
    finally:
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass


def export_dataframe_to_excel(df: pd.DataFrame, output_path: Path) -> str:
    """یک DataFrame را به Excel خروجی می‌دهد."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_excel(output_path, index=False)
    return str(output_path)

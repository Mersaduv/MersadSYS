from typing import Any, Dict

from .excel_integration import detect_excel
from .office_integration import detect_access, detect_outlook, detect_powerpoint, detect_word
from .quickbooks_integration import detect_quickbooks
from .registry import get_registry_copy


def build_status_value(installed: bool, available: bool) -> str:
    if installed and available:
        return "connected"
    return "not_connected"


def detect_office_apps() -> Dict[str, Dict[str, Any]]:
    return {
        "excel": detect_excel(),
        "word": detect_word(),
        "powerpoint": detect_powerpoint(),
        "access": detect_access(),
        "outlook": detect_outlook(),
    }


def build_office_summary(office_apps: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    available_count = sum(1 for item in office_apps.values() if item.get("available"))
    installed_count = sum(1 for item in office_apps.values() if item.get("installed"))

    if available_count > 0:
        message = f"{available_count} برنامه آفیس در دسترس است."
    elif installed_count > 0:
        message = "برخی برنامه‌های Office نصب هستند اما در حال حاضر در دسترس نیستند."
    else:
        message = "هیچ برنامه Office از طریق COM شناسایی نشد."

    return {
        "installed": installed_count > 0,
        "available": available_count > 0,
        "message": message,
        "available_count": available_count,
        "installed_count": installed_count,
    }


def get_all_integration_statuses() -> Dict[str, Dict[str, Any]]:
    registry = get_registry_copy()
    office_apps = detect_office_apps()
    quickbooks_status = detect_quickbooks()
    office_summary = build_office_summary(office_apps)

    detection_map = {
        "office": office_summary,
        "quickbooks": quickbooks_status,
        **office_apps,
    }

    merged: Dict[str, Dict[str, Any]] = {}
    for integration_key, metadata in registry.items():
        detection = detection_map.get(
            integration_key,
            {"installed": False, "available": False, "message": "وضعیت نامشخص است."},
        )
        merged[integration_key] = {
            **metadata,
            **detection,
            "status": build_status_value(
                bool(detection.get("installed")),
                bool(detection.get("available")),
            ),
        }

    return merged


def get_integration_status_by_name(integration_name: str) -> Dict[str, Any]:
    all_statuses = get_all_integration_statuses()
    return all_statuses.get(
        integration_name,
        {
            "name": integration_name,
            "status": "not_connected",
            "installed": False,
            "available": False,
            "message": "اتصال درخواستی پیدا نشد.",
        },
    )

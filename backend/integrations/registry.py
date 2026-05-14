from copy import deepcopy


INTEGRATIONS = {
    "office": {
        "name": "General Office Availability",
        "type": "suite",
        "status": "unknown",
        "methods": ["pywin32_com", "xlwings_optional"],
    },
    "quickbooks": {
        "name": "QuickBooks Desktop",
        "type": "accounting",
        "status": "unknown",
        "methods": ["qbxml_sdk_com"],
        "required": [
            "QuickBooks Desktop installed",
            "QuickBooks company file open or accessible",
            "QuickBooks SDK/Request Processor available",
        ],
    },
    "excel": {
        "name": "Microsoft Excel",
        "type": "office",
        "status": "unknown",
        "methods": ["openpyxl", "pandas", "xlwings", "pywin32_com"],
    },
    "word": {
        "name": "Microsoft Word",
        "type": "office",
        "status": "unknown",
        "methods": ["pywin32_com"],
    },
    "powerpoint": {
        "name": "Microsoft PowerPoint",
        "type": "office",
        "status": "unknown",
        "methods": ["pywin32_com"],
    },
    "access": {
        "name": "Microsoft Access",
        "type": "office",
        "status": "unknown",
        "methods": ["pywin32_com", "odbc_optional"],
    },
    "outlook": {
        "name": "Microsoft Outlook",
        "type": "office",
        "status": "unknown",
        "methods": ["pywin32_com"],
    },
}


def get_registry_copy():
    return deepcopy(INTEGRATIONS)

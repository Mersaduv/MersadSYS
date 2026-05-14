from queue import Queue
from threading import Thread
from typing import Any, Dict


def get_pywin32_modules():
    """کتابخانه‌های pywin32 را در صورت نصب برمی‌گرداند."""
    try:
        import pythoncom
        import win32com.client

        return pythoncom, win32com.client
    except ImportError:
        return None, None


def pywin32_missing_result(display_name: str) -> Dict[str, Any]:
    return {
        "installed": False,
        "available": False,
        "message": f"کتابخانه pywin32 برای بررسی {display_name} نصب نشده است.",
    }


def _detect_com_application_worker(
    prog_id: str,
    display_name: str,
    quit_method_name: str,
    result_queue: Queue,
) -> None:
    pythoncom, win32_client = get_pywin32_modules()
    if not pythoncom or not win32_client:
        result_queue.put(pywin32_missing_result(display_name))
        return

    created_instance = None
    already_running = False

    try:
        pythoncom.CoInitialize()
        try:
            win32_client.GetActiveObject(prog_id)
            already_running = True
            result_queue.put(
                {
                    "installed": True,
                    "available": True,
                    "message": f"{display_name} نصب است و در حال اجرا یا قابل دسترسی است.",
                }
            )
        except Exception:
            created_instance = win32_client.DispatchEx(prog_id)
            result_queue.put(
                {
                    "installed": True,
                    "available": True,
                    "message": f"{display_name} نصب است و قابل دسترسی است.",
                }
            )
    except Exception:
        result_queue.put(
            {
                "installed": False,
                "available": False,
                "message": f"{display_name} پیدا نشد یا COM آن در دسترس نیست.",
            }
        )
    finally:
        if created_instance is not None and not already_running:
            try:
                quit_method = getattr(created_instance, quit_method_name, None)
                if callable(quit_method):
                    quit_method()
            except Exception:
                pass

        if pythoncom:
            try:
                pythoncom.CoUninitialize()
            except Exception:
                pass


def detect_com_application(
    prog_id: str,
    display_name: str,
    quit_method_name: str = "Quit",
    timeout_seconds: int = 12,
) -> Dict[str, Any]:
    """از طریق COM بررسی می‌کند که برنامه قابل دسترسی هست یا نه."""
    pythoncom, win32_client = get_pywin32_modules()
    if not pythoncom or not win32_client:
        return pywin32_missing_result(display_name)

    result_queue: Queue = Queue()
    worker = Thread(
        target=_detect_com_application_worker,
        args=(prog_id, display_name, quit_method_name, result_queue),
        daemon=True,
    )
    worker.start()
    worker.join(timeout_seconds)

    if worker.is_alive():
        return {
            "installed": False,
            "available": False,
            "message": f"بررسی {display_name} بیش از حد طول کشید و متوقف شد.",
        }

    try:
        return result_queue.get_nowait()
    except Exception:
        return {
            "installed": False,
            "available": False,
            "message": f"وضعیت {display_name} قابل تشخیص نبود.",
        }


def detect_word() -> Dict[str, Any]:
    return detect_com_application("Word.Application", "Word")


def detect_powerpoint() -> Dict[str, Any]:
    return detect_com_application("PowerPoint.Application", "PowerPoint")


def detect_access() -> Dict[str, Any]:
    return detect_com_application("Access.Application", "Access")


def detect_outlook() -> Dict[str, Any]:
    return detect_com_application("Outlook.Application", "Outlook")

from typing import Any, Dict

from services.audit_log import write_audit_event
from services.pending_actions import create_pending_action, get_pending_action, remove_pending_action


def build_confirmation_result(
    tool: str,
    args: Dict[str, Any],
    summary: Dict[str, Any],
    executor: str,
    message: str = "این عملیات ممکن است داده‌ها را تغییر دهد. آیا تأیید می‌کنید؟",
) -> Dict[str, Any]:
    action = create_pending_action(
        tool=tool,
        args=args,
        summary=summary,
        executor=executor,
        message=message,
    )
    write_audit_event(
        {
            "tool": tool,
            "args": args,
            "dry_run": True,
            "confirmed": False,
            "executed": False,
            "result": "confirmation_required",
        }
    )
    return {
        "type": "confirmation_required",
        "message": message,
        "summary": summary,
        "action_id": action["action_id"],
    }


def confirm_action(action_id: str, confirm: bool) -> Dict[str, Any]:
    action = get_pending_action(action_id)
    if not action:
        return {
            "ok": False,
            "result": {
                "type": "error",
                "message": "عملیات در انتظار پیدا نشد یا زمان آن تمام شده است.",
            },
        }

    if not confirm:
        remove_pending_action(action_id)
        write_audit_event(
            {
                "tool": action["tool"],
                "args": action["args"],
                "dry_run": True,
                "confirmed": False,
                "executed": False,
                "result": "cancelled",
            }
        )
        return {
            "ok": True,
            "result": {
                "type": "text",
                "message": "عملیات لغو شد.",
            },
        }

    remove_pending_action(action_id)

    if action["executor"] == "quickbooks_test_write":
        result = {
            "type": "text",
            "message": "این عملیات هنوز در حالت تست است و در QuickBooks ثبت نشد.",
            "summary": action["summary"],
        }
    elif action["executor"] == "excel_mutation":
        from integrations.excel_automation import execute_excel_pending_action

        result = execute_excel_pending_action(action)
    else:
        result = {
            "type": "error",
            "message": "نوع اجرای عملیات ناشناخته است.",
        }

    write_audit_event(
        {
            "tool": action["tool"],
            "args": action["args"],
            "dry_run": False,
            "confirmed": True,
            "executed": result.get("type") != "error",
            "result": result.get("message", ""),
        }
    )
    return {
        "ok": True,
        "result": result,
    }

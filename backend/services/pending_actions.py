from datetime import datetime, timedelta
from typing import Any, Dict, Optional
from uuid import uuid4


PENDING_ACTIONS: Dict[str, Dict[str, Any]] = {}
DEFAULT_TTL_MINUTES = 30


def create_pending_action(
    tool: str,
    args: Dict[str, Any],
    summary: Dict[str, Any],
    executor: str,
    message: str,
) -> Dict[str, Any]:
    action_id = uuid4().hex
    action = {
        "action_id": action_id,
        "tool": tool,
        "args": args,
        "summary": summary,
        "executor": executor,
        "message": message,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "expires_at": (datetime.now() + timedelta(minutes=DEFAULT_TTL_MINUTES)).isoformat(
            timespec="seconds"
        ),
    }
    PENDING_ACTIONS[action_id] = action
    return action


def get_pending_action(action_id: str) -> Optional[Dict[str, Any]]:
    action = PENDING_ACTIONS.get(action_id)
    if not action:
        return None

    if datetime.fromisoformat(action["expires_at"]) < datetime.now():
        PENDING_ACTIONS.pop(action_id, None)
        return None

    return action


def remove_pending_action(action_id: str) -> Optional[Dict[str, Any]]:
    return PENDING_ACTIONS.pop(action_id, None)

import json
from datetime import datetime
from typing import Any, Dict

from db import LOGS_DIR


AUDIT_LOG_FILE = LOGS_DIR / "audit.log"


def write_audit_event(event: Dict[str, Any]) -> None:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    safe_event = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        **event,
    }

    with AUDIT_LOG_FILE.open("a", encoding="utf-8") as file:
        file.write(json.dumps(safe_event, ensure_ascii=False) + "\n")

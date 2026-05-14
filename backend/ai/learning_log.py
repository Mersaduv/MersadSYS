from __future__ import annotations

import json
from datetime import datetime
from typing import Any
from uuid import uuid4

from db import LOGS_DIR


LEARNING_LOG_FILE = LOGS_DIR / "nlu_learning.jsonl"
FEEDBACK_LOG_FILE = LOGS_DIR / "nlu_feedback.jsonl"


def _append_jsonl(path, payload: dict[str, Any]) -> None:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(payload, ensure_ascii=False) + "\n")


def log_route_decision(payload: dict[str, Any]) -> str:
    message_id = str(payload.get("message_id") or uuid4().hex)
    entry = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "message_id": message_id,
        "original_text": payload.get("original_text", ""),
        "normalized_text": payload.get("normalized_text", ""),
        "message_type": payload.get("message_type", ""),
        "selected_tool": payload.get("selected_tool", "unknown"),
        "confidence": payload.get("confidence", 0.0),
        "source": payload.get("source", ""),
        "entities": payload.get("entities", {}),
        "result_type": payload.get("result_type", ""),
        "needs_clarification": bool(payload.get("needs_clarification", False)),
        "user_confirmed": payload.get("user_confirmed"),
        "user_cancelled": payload.get("user_cancelled"),
        "error": payload.get("error"),
        "debug": payload.get("debug", {}),
    }
    _append_jsonl(LEARNING_LOG_FILE, entry)
    return message_id


def get_recent_route_logs(limit: int = 50) -> list[dict[str, Any]]:
    if not LEARNING_LOG_FILE.exists():
        return []
    lines = LEARNING_LOG_FILE.read_text(encoding="utf-8").splitlines()
    recent = lines[-limit:]
    parsed: list[dict[str, Any]] = []
    for line in reversed(recent):
        try:
            parsed.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return parsed


def store_feedback(message_id: str, correct_tool: str, correct_args: dict[str, Any], note: str = "") -> None:
    payload = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "message_id": message_id,
        "correct_tool": correct_tool,
        "correct_args": correct_args,
        "note": note,
    }
    _append_jsonl(FEEDBACK_LOG_FILE, payload)

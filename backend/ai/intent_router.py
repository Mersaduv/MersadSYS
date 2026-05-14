from __future__ import annotations

from typing import Any

from .hybrid_intent_router import route_hybrid_intent


def route_intent(user_message: str) -> dict[str, Any]:
    return route_hybrid_intent(user_message)

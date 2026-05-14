from __future__ import annotations

from typing import Any


def clamp(value: float, minimum: float = 0.0, maximum: float = 1.0) -> float:
    return max(minimum, min(maximum, value))


def combine_scores(
    rule_score: float,
    fuzzy_score: float,
    semantic_score: float,
    llm_score: float | None = None,
    entity_score: float = 0.0,
    llm_agrees: bool = False,
) -> float:
    final_conf = (
        0.35 * semantic_score
        + 0.30 * fuzzy_score
        + 0.20 * rule_score
        + 0.15 * entity_score
    )
    if llm_score is not None:
        final_conf = max(final_conf, 0.85 * final_conf + 0.15 * llm_score)
    if llm_agrees:
        final_conf += 0.05
    return clamp(final_conf)


def requires_clarification(confidence: float, operation_type: str) -> bool:
    if operation_type == "write":
        return confidence < 0.85
    return confidence < 0.80


def build_confidence_debug(
    rule_score: float | dict[str, Any],
    fuzzy_score: float | None = None,
    semantic_score: float | None = None,
    entity_score: float | None = None,
    final_score: float | None = None,
    source: str | None = None,
) -> dict[str, Any]:
    if isinstance(rule_score, dict):
        payload = rule_score
        payload_source = payload.get("source", "")
        if not payload_source and isinstance(payload.get("sources"), set):
            payload_source = "+".join(sorted(payload["sources"]))
        return {
            "rule_score": round(float(payload.get("rule_score", 0.0)), 4),
            "fuzzy_score": round(float(payload.get("fuzzy_score", 0.0)), 4),
            "semantic_score": round(float(payload.get("semantic_score", 0.0)), 4),
            "entity_score": round(float(payload.get("entity_score", 0.0)), 4),
            "final_score": round(float(payload.get("final_score", 0.0)), 4),
            "source": str(payload_source),
        }

    return {
        "rule_score": round(float(rule_score), 4),
        "fuzzy_score": round(float(fuzzy_score or 0.0), 4),
        "semantic_score": round(float(semantic_score or 0.0), 4),
        "entity_score": round(float(entity_score or 0.0), 4),
        "final_score": round(float(final_score or 0.0), 4),
        "source": source or "",
    }

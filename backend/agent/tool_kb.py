from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from .tool_implementation_map import CATALOG_TO_DISPATCHER_TOOL
from .tool_kb_semantic import semantic_search_catalog

try:
    from rapidfuzz import fuzz
except Exception:  # pragma: no cover
    fuzz = None


CATALOG_DIR = Path(__file__).resolve().parents[1] / "data" / "tool_catalog"
CATALOG_JSON_PATH = CATALOG_DIR / "quickbooks_read_only_catalog.json"
CATALOG_MD_PATH = CATALOG_DIR / "quickbooks_read_only_catalog.md"


def clamp(value: float, minimum: float = 0.0, maximum: float = 1.0) -> float:
    return max(minimum, min(maximum, value))


def _read_json_catalog() -> dict[str, Any]:
    if not CATALOG_JSON_PATH.exists():
        raise FileNotFoundError(f"QuickBooks read-only catalog not found: {CATALOG_JSON_PATH}")
    payload = json.loads(CATALOG_JSON_PATH.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("QuickBooks read-only catalog must be an object.")
    operations = payload.get("operations")
    if not isinstance(operations, list):
        raise ValueError("QuickBooks read-only catalog must contain an operations list.")
    return payload


def _validate_operation(operation: dict[str, Any]) -> dict[str, Any]:
    tool_id = str(operation.get("tool_id", "")).strip()
    if not tool_id:
        raise ValueError("Catalog operation is missing tool_id.")
    operation_type = str(operation.get("operation_type", "")).strip().lower()
    if operation_type != "read":
        raise ValueError(f"Catalog operation {tool_id} is not read-only.")
    return operation


def _merged_operation(operation: dict[str, Any]) -> dict[str, Any]:
    mapped_tool = CATALOG_TO_DISPATCHER_TOOL.get(operation["tool_id"], "")
    merged = dict(operation)
    merged["mapped_dispatcher_tool"] = mapped_tool or None
    merged["implemented_runtime"] = bool(mapped_tool)
    return merged


@lru_cache(maxsize=1)
def load_quickbooks_read_catalog() -> dict[str, Any]:
    payload = _read_json_catalog()
    operations = [_merged_operation(_validate_operation(item)) for item in payload.get("operations", [])]
    return {
        "catalog_name": payload.get("catalog_name", "quickbooks_read_only_catalog"),
        "catalog_version": payload.get("catalog_version", ""),
        "counts": payload.get("counts", {}),
        "scope": payload.get("scope", {}),
        "operations": operations,
    }


def _operation_text(operation: dict[str, Any]) -> str:
    display_name = operation.get("display_name", {}) or {}
    description = operation.get("description", {}) or {}
    aliases = operation.get("aliases", {}) or {}
    parts: list[str] = [
        operation.get("tool_id", ""),
        display_name.get("fa", ""),
        display_name.get("en", ""),
        operation.get("category", ""),
        operation.get("qbxml_endpoint", "") or "",
        operation.get("REST_endpoint", "") or "",
    ]
    fa_description = description.get("fa", [])
    if isinstance(fa_description, list):
        parts.extend(fa_description)
    else:
        parts.append(str(fa_description))
    parts.append(str(description.get("en", "")))
    parts.extend(aliases.get("fa", []) or [])
    parts.extend(aliases.get("en", []) or [])
    return " ".join(str(part).strip() for part in parts if str(part).strip())


def _document_records() -> list[dict[str, Any]]:
    catalog = load_quickbooks_read_catalog()
    return [{"tool_id": operation["tool_id"], "text": _operation_text(operation)} for operation in catalog["operations"]]


def _string_score(query: str, candidate: str) -> float:
    query = str(query or "").strip().lower()
    candidate = str(candidate or "").strip().lower()
    if not query or not candidate:
        return 0.0
    if query in candidate:
        return 1.0
    if fuzz is None:
        query_tokens = set(query.split())
        candidate_tokens = set(candidate.split())
        if not query_tokens or not candidate_tokens:
            return 0.0
        return clamp(len(query_tokens & candidate_tokens) / max(len(query_tokens), 1))
    return clamp(float(fuzz.WRatio(query, candidate)) / 100.0)


def _operation_score(query: str, operation: dict[str, Any]) -> float:
    display_name = operation.get("display_name", {}) or {}
    description = operation.get("description", {}) or {}
    aliases = operation.get("aliases", {}) or {}
    fields: list[str] = [
        display_name.get("fa", ""),
        display_name.get("en", ""),
        operation.get("category", ""),
        operation.get("qbxml_endpoint", "") or "",
        operation.get("REST_endpoint", "") or "",
    ]
    fa_description = description.get("fa", [])
    if isinstance(fa_description, list):
        fields.extend(fa_description)
    else:
        fields.append(str(fa_description))
    fields.append(str(description.get("en", "")))
    fields.extend(aliases.get("fa", []) or [])
    fields.extend(aliases.get("en", []) or [])

    best = 0.0
    for field in fields:
        best = max(best, _string_score(query, field))
    return round(clamp(best), 4)


def _contains_any(text: str, phrases: list[str] | tuple[str, ...] | set[str]) -> bool:
    lowered = str(text or "").lower()
    return any(str(phrase).lower() in lowered for phrase in phrases)


def _heuristic_bonus(query: str, operation: dict[str, Any]) -> float:
    lowered = str(query or "").lower()
    tool_id = str(operation.get("tool_id", "")).strip()
    category = str(operation.get("category", "")).strip().lower()
    bonus = 0.0

    if "گزارش" in lowered:
        if category == "report":
            bonus += 0.08
        elif category == "list query":
            bonus -= 0.06
        elif category == "transaction query":
            bonus -= 0.04

    if "فاکتور" in lowered and "باز" in lowered:
        if tool_id == "qb_open_invoices_report":
            bonus += 0.12
        if tool_id == "qb_invoices_read":
            bonus += 0.03

    if ("سود" in lowered and "زیان" in lowered) or "p&l" in lowered or "profit and loss" in lowered:
        if tool_id == "qb_profit_and_loss_report":
            bonus += 0.12

    if "بیلنس شیت" in lowered and tool_id == "qb_balance_sheet_report":
        bonus += 0.12

    if ("حساب" in lowered or "چارت حساب" in lowered) and tool_id == "qb_accounts_read":
        bonus += 0.12

    if "مشتری" in lowered and tool_id == "qb_customers_read":
        bonus += 0.1

    if "فروشنده" in lowered and tool_id == "qb_vendors_read":
        bonus += 0.1

    if "موجودی" in lowered and "انبار" in lowered:
        if tool_id == "qb_inventory_stock_status_report":
            bonus += 0.11
        if tool_id == "qb_inventory_items_read":
            bonus += 0.08

    if "ارزش" in lowered and "انبار" in lowered and tool_id == "qb_inventory_valuation_report":
        bonus += 0.1

    if "فروش" in lowered and "بر اساس مشتری" in lowered and tool_id == "qb_sales_by_customer_report":
        bonus += 0.12

    if "فروش" in lowered and _contains_any(lowered, {"بر اساس کالا", "بر اساس محصول", "آیتم"}) and tool_id == "qb_sales_by_item_report":
        bonus += 0.12

    if _contains_any(lowered, {"نماینده فروش", "sales rep", "ریپ"}):
        if tool_id in {"qb_sales_by_rep_report", "qb_sales_reps_read"}:
            bonus += 0.12
    elif tool_id in {"qb_sales_by_rep_report", "qb_sales_reps_read"}:
        bonus -= 0.08

    if _contains_any(lowered, {"رسید فروش", "sales receipt"}):
        if tool_id == "qb_sales_receipts_read":
            bonus += 0.12
    elif tool_id == "qb_sales_receipts_read":
        bonus -= 0.08

    if "بیل" in lowered and "پرداخت نشده" in lowered and tool_id == "qb_unpaid_bills_report":
        bonus += 0.12

    return round(bonus, 4)


def _final_score(fuzzy_score: float, semantic_score: float, heuristic_bonus: float) -> tuple[float, float]:
    raw_score = max(fuzzy_score, semantic_score, (0.65 * fuzzy_score) + (0.35 * semantic_score)) + heuristic_bonus
    return round(raw_score, 4), round(clamp(raw_score), 4)


def get_tool_by_id(tool_id: str) -> dict[str, Any] | None:
    tool_id = str(tool_id or "").strip()
    if not tool_id:
        return None
    catalog = load_quickbooks_read_catalog()
    for operation in catalog["operations"]:
        if operation["tool_id"] == tool_id:
            return dict(operation)
    return None


def list_implemented_tools() -> list[dict[str, Any]]:
    catalog = load_quickbooks_read_catalog()
    return [dict(operation) for operation in catalog["operations"] if operation.get("implemented_runtime")]


def list_unimplemented_tools() -> list[dict[str, Any]]:
    catalog = load_quickbooks_read_catalog()
    return [dict(operation) for operation in catalog["operations"] if not operation.get("implemented_runtime")]


def search_quickbooks_read_tools(query: str, top_k: int = 5) -> list[dict[str, Any]]:
    from ai.text_normalizer import normalize_text

    normalized = normalize_text(query)
    normalized_query = normalized.get("normalized", "").strip()
    if not normalized_query:
        return []

    catalog = load_quickbooks_read_catalog()
    operations = catalog["operations"]
    semantic_candidates = {
        item["tool_id"]: item
        for item in semantic_search_catalog(normalized_query, _document_records(), top_k=max(top_k, 10))
    }

    scored: list[dict[str, Any]] = []
    for operation in operations:
        fuzzy_score = _operation_score(normalized_query, operation)
        semantic_score = clamp(float(semantic_candidates.get(operation["tool_id"], {}).get("score", 0.0)))
        heuristic_bonus = _heuristic_bonus(normalized_query, operation)
        raw_score, final_score = _final_score(fuzzy_score, semantic_score, heuristic_bonus)
        if final_score <= 0:
            continue
        scored.append(
            {
                "tool_id": operation["tool_id"],
                "display_name": operation.get("display_name", {}),
                "score": final_score,
                "qbxml_endpoint": operation.get("qbxml_endpoint"),
                "REST_endpoint": operation.get("REST_endpoint"),
                "category": operation.get("category", ""),
                "implemented": bool(operation.get("implemented_runtime")),
                "mapped_dispatcher_tool": operation.get("mapped_dispatcher_tool"),
                "notes": operation.get("description", {}),
                "strictly_read_only": bool(operation.get("strictly_read_only", True)),
                "safety_level": operation.get("safety_level", "safe_read_only"),
                "debug": {
                    "fuzzy_score": fuzzy_score,
                    "semantic_score": semantic_score,
                    "heuristic_bonus": heuristic_bonus,
                    "score_before_clamp": raw_score,
                    "score_after_clamp": final_score,
                    "normalized_query": normalized_query,
                },
            }
        )

    scored.sort(
        key=lambda item: (
            item["score"],
            1 if str(item.get("category", "")).lower() == "report" and "گزارش" in normalized_query else 0,
            1 if item.get("implemented") else 0,
        ),
        reverse=True,
    )
    return scored[:top_k]

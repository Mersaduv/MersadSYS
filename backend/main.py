from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import requests
import uvicorn
from fastapi import Body, FastAPI, File, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

from ai import route_intent
from ai.learning_log import get_recent_route_logs, log_route_decision, store_feedback
from ai.read_only_training_catalog import READ_ONLY_BLOCK_MESSAGE, READ_ONLY_TOOL_CATALOG
from ai.text_normalizer import normalize_text
from agent import get_allowed_clarification_dispatchers
from agent.tool_kb import list_implemented_tools, search_quickbooks_read_tools
from db import EXPORTS_DIR, FRONTEND_DIST_DIR, UPLOADS_DIR, get_connection
from integrations.office_detector import get_all_integration_statuses
from services.action_planner import confirm_action
from services.audit_log import write_audit_event
from services.report_functions import TOOL_DISPATCHER


app = FastAPI(title="Chat Company Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
MODEL_NAME = "qwen2.5:3b-instruct"
REQUEST_TIMEOUT = 60
ALLOWED_EXTENSIONS = {".xlsx", ".csv"}
REQUIRED_SALES_COLUMNS = ["sale_date", "amount", "customer_name", "product_name"]
FALLBACK_COMMAND = {"tool": "unknown", "args": {}}

NLU_DEBUG = os.getenv("NLU_DEBUG", "false").strip().lower() == "true"
ENABLE_LLM_FALLBACK = os.getenv("ENABLE_LLM_FALLBACK", "true").strip().lower() != "false"

READ_ONLY_SAFE_TOOLS = set(READ_ONLY_TOOL_CATALOG.keys()) | {
    "get_today_sales",
    "get_monthly_profit",
    "get_top_debtors",
    "get_inventory_status",
    "export_sales_report_excel",
    "get_integration_status",
    "quickbooks_run_multi_step_workflow",
    "download_last_export",
}
ALLOWED_TOOLS = set(TOOL_DISPATCHER.keys()) | {"unknown"}
ALLOWED_CHAT_TOOLS = READ_ONLY_SAFE_TOOLS | {"unknown"}
EXCEL_TOOLS = {tool for tool in TOOL_DISPATCHER if tool.startswith("excel_")}
ALLOWED_CLARIFICATION_DISPATCHERS = get_allowed_clarification_dispatchers() | {
    item.get("mapped_dispatcher_tool")
    for item in list_implemented_tools()
    if item.get("mapped_dispatcher_tool")
}
BLOCKED_WRITE_TOOLS = {
    "quickbooks_create_customer",
    "quickbooks_update_customer",
    "quickbooks_create_vendor",
    "quickbooks_update_vendor",
    "quickbooks_create_item",
    "quickbooks_update_item",
    "quickbooks_create_account",
    "quickbooks_update_account",
    "quickbooks_create_invoice",
    "quickbooks_create_bill",
    "quickbooks_receive_payment",
    "quickbooks_create_journal_entry",
    "quickbooks_transfer_between_accounts",
    "quickbooks_adjust_inventory",
    "quickbooks_create_sales_receipt",
    "quickbooks_create_purchase_order",
    "quickbooks_create_inventory_item",
    "quickbooks_record_expense",
    "quickbooks_pay_bill",
    "quickbooks_create_deposit",
    "quickbooks_create_check",
    "quickbooks_create_credit_card_charge",
    "quickbooks_create_credit_card_credit",
    "quickbooks_create_vendor_credit",
    "quickbooks_create_item_receipt",
    "excel_clean_table",
    "excel_add_column",
    "excel_delete_column",
    "excel_rename_column",
    "excel_apply_formula",
    "excel_sort_table",
    "excel_filter_table",
    "excel_create_dashboard_sheet",
    "excel_fix_dates",
    "excel_unprotect_sheet",
}

READ_ONLY_TOOL_LIST = "\n".join(sorted(ALLOWED_CHAT_TOOLS - {"unknown"}))
SYSTEM_PROMPT = f"""
تو یک سیستم تشخیص دستور در فاز Read-Only هستی.

قوانین:
- فقط JSON معتبر بده.
- هیچ توضیح اضافه ننویس.
- هیچ داده‌ای را اختراع نکن.
- هیچ عملیات write یا modify یا delete انجام نده.
- اگر پیام سلام، بی‌ربط یا نامفهوم بود، فقط unknown بده.
- اگر کاربر عملیات نوشتنی خواست، در این فاز هم فقط unknown بده.

خروجی فقط این قالب را داشته باشد:
{{
  "tool": "tool_name",
  "args": {{}}
}}

فقط این ابزارها مجاز هستند:
{READ_ONLY_TOOL_LIST}
unknown
""".strip()


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, examples=["فروش امروز چقدر بود؟"])


class ConfirmActionRequest(BaseModel):
    action_id: str
    confirm: bool


class FeedbackRequest(BaseModel):
    message_id: str
    correct_tool: str
    correct_args: dict[str, Any] = Field(default_factory=dict)
    note: str = ""


class ClarificationSelectRequest(BaseModel):
    dispatcher_tool: str
    args: dict[str, Any] = Field(default_factory=dict)


class ToolCommand(BaseModel):
    tool: str
    args: dict[str, Any]


def model_to_dict(model: BaseModel) -> dict[str, Any]:
    if hasattr(model, "model_dump"):
        return model.model_dump()
    return model.dict()


def clean_model_response(raw_text: str) -> str:
    cleaned = raw_text.strip()
    if cleaned.startswith("```json"):
        cleaned = cleaned[7:]
    elif cleaned.startswith("```"):
        cleaned = cleaned[3:]
    if cleaned.endswith("```"):
        cleaned = cleaned[:-3]
    return cleaned.strip()


def parse_tool_command(raw_text: str) -> ToolCommand:
    parsed_json = json.loads(clean_model_response(raw_text))
    return ToolCommand(**parsed_json)


def build_model_error_response(message: str, status_code: int = 422) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "ok": False,
            "error": message,
            "fallback": FALLBACK_COMMAND,
        },
    )


def normalize_generic_args(args: dict[str, Any]) -> dict[str, Any]:
    safe_args: dict[str, Any] = {}
    blocked_keys = {"path", "file_path", "raw_path", "shell", "command", "vba"}
    for key, value in args.items():
        if key in blocked_keys:
            continue
        if isinstance(value, (str, int, float, bool)) or value is None:
            safe_args[key] = value
        elif isinstance(value, list):
            safe_list: list[Any] = []
            for item in value:
                if isinstance(item, (str, int, float, bool)) or item is None:
                    safe_list.append(item)
                elif isinstance(item, dict):
                    safe_list.append(
                        {
                            nested_key: nested_value
                            for nested_key, nested_value in item.items()
                            if nested_key not in blocked_keys
                            and isinstance(nested_value, (str, int, float, bool, list, dict))
                        }
                    )
            safe_args[key] = safe_list
        elif isinstance(value, dict):
            safe_args[key] = {
                nested_key: nested_value
                for nested_key, nested_value in value.items()
                if nested_key not in blocked_keys
                and isinstance(nested_value, (str, int, float, bool, list, dict))
            }
    return safe_args


def normalize_excel_args(args: dict[str, Any]) -> dict[str, Any]:
    safe_args = normalize_generic_args(args)
    target = str(safe_args.get("target", "last_exported_file")).strip()
    if target not in {"last_exported_file", "last_uploaded_sales_file", "specific_app_file_id"}:
        target = "last_exported_file"
    safe_args["target"] = target
    safe_args.pop("path", None)
    safe_args.pop("file_path", None)
    return safe_args


def normalize_workflow_args(args: dict[str, Any]) -> dict[str, Any]:
    steps = args.get("steps", [])
    if not isinstance(steps, list):
        return {"steps": []}

    safe_steps: list[dict[str, Any]] = []
    for step in steps:
        if not isinstance(step, dict):
            continue
        tool_name = str(step.get("tool", "")).strip()
        step_args = step.get("args", {})
        if tool_name not in ALLOWED_CHAT_TOOLS or tool_name == "quickbooks_run_multi_step_workflow":
            continue
        if tool_name in BLOCKED_WRITE_TOOLS:
            continue
        if not isinstance(step_args, dict):
            step_args = {}
        safe_steps.append(
            {
                "tool": tool_name,
                "args": normalize_tool_args(tool_name, step_args),
            }
        )
    return {"steps": safe_steps}


def normalize_tool_args(tool: str, args: dict[str, Any]) -> dict[str, Any]:
    allowed_integrations = {
        "quickbooks": "quickbooks",
        "quickbooks desktop": "quickbooks",
        "excel": "excel",
        "word": "word",
        "powerpoint": "powerpoint",
        "microsoft powerpoint": "powerpoint",
        "access": "access",
        "outlook": "outlook",
        "office": "office",
        "general office": "office",
    }

    if tool == "get_today_sales":
        requested_date = args.get("date")
        if isinstance(requested_date, str) and requested_date.strip():
            return {"date": requested_date.strip()}
        return {}

    if tool == "get_top_debtors":
        limit = args.get("limit", 10)
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            limit = 10
        return {"limit": limit}

    if tool == "get_integration_status":
        integration_name = args.get("integration")
        if isinstance(integration_name, str):
            normalized_name = allowed_integrations.get(integration_name.strip().lower())
            if normalized_name:
                return {"integration": normalized_name}
        return {}

    if tool in {"get_monthly_profit", "get_inventory_status", "export_sales_report_excel", "download_last_export", "unknown"}:
        return {}

    if tool == "quickbooks_export_customers_vendors_excel":
        return {
            "include_customers": bool(args.get("include_customers", True)),
            "include_vendors": bool(args.get("include_vendors", True)),
        }

    if tool == "quickbooks_export_report_excel":
        report_tool = str(args.get("report_tool", "")).strip()
        source_args = args.get("source_args", {})
        return {
            "report_tool": report_tool,
            "source_args": normalize_generic_args(source_args) if isinstance(source_args, dict) else {},
        }

    if tool == "quickbooks_export_selected_data_excel":
        source_tool = str(args.get("source_tool", "")).strip()
        source_args = args.get("source_args", {})
        return {
            "source_tool": source_tool,
            "source_args": normalize_generic_args(source_args) if isinstance(source_args, dict) else {},
        }

    if tool == "quickbooks_run_multi_step_workflow":
        return normalize_workflow_args(args)

    if tool in EXCEL_TOOLS:
        return normalize_excel_args(args)

    if tool.startswith("quickbooks_"):
        return normalize_generic_args(args)

    return normalize_generic_args(args)


def frontend_is_ready() -> bool:
    return (FRONTEND_DIST_DIR / "index.html").exists()


if frontend_is_ready():
    assets_dir = FRONTEND_DIST_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")


def build_read_only_block_payload(tool_name: str) -> dict[str, Any]:
    return {
        "ok": True,
        "model_json": {"tool": tool_name, "args": {}},
        "result": {
            "type": "blocked_write_command",
            "message": READ_ONLY_BLOCK_MESSAGE,
        },
    }


def execute_tool_command(tool_command: ToolCommand, user_message: str = "") -> dict[str, Any]:
    if tool_command.tool == "unknown":
        return {
            "ok": True,
            "model_json": model_to_dict(tool_command),
            "result": {
                "type": "clarification_required",
                "message": "سؤال شما برای سیستم قابل تشخیص نبود. لطفاً واضح‌تر بپرسید.",
                "missing_fields": [],
            },
        }

    if tool_command.tool in BLOCKED_WRITE_TOOLS:
        return build_read_only_block_payload(tool_command.tool)

    if tool_command.tool not in READ_ONLY_SAFE_TOOLS:
        return {
            "ok": False,
            "error": "ابزار انتخاب‌شده در فاز Read-Only مجاز نیست.",
            "fallback": FALLBACK_COMMAND,
        }

    tool_function = TOOL_DISPATCHER.get(tool_command.tool)
    if tool_function is None:
        return {
            "ok": False,
            "error": "ابزار انتخاب‌شده معتبر نیست.",
            "fallback": FALLBACK_COMMAND,
        }

    result = tool_function(tool_command.args)
    write_audit_event(
        {
            "user_command": user_message,
            "detected_tool": tool_command.tool,
            "args": tool_command.args,
            "confidence": None,
            "dry_run": False,
            "confirmed": False,
            "executed": result.get("type") not in {"error", "clarification_required", "blocked_write_command"},
            "result": result.get("message", ""),
        }
    )
    return {
        "ok": True,
        "model_json": model_to_dict(tool_command),
        "result": result,
    }


def build_chat_response(
    payload: dict[str, Any],
    user_message: str,
    route_result: dict[str, Any] | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    normalized = normalize_text(user_message)
    result = payload.get("result", {}) if isinstance(payload.get("result"), dict) else {}
    result_type = result.get("type", "")
    route_debug = (route_result or {}).get("debug", {})

    message_id = log_route_decision(
        {
            "original_text": user_message,
            "normalized_text": normalized.get("normalized", ""),
            "message_type": (route_result or {}).get("message_type", ""),
            "selected_tool": payload.get("model_json", {}).get("tool") or (route_result or {}).get("tool", "unknown"),
            "confidence": (route_result or {}).get("confidence", 0.0),
            "source": (route_result or {}).get("source", ""),
            "entities": route_debug.get("entities", {}),
            "result_type": result_type,
            "needs_clarification": bool((route_result or {}).get("needs_clarification")),
            "error": error,
            "debug": route_debug,
        }
    )
    payload["message_id"] = message_id
    if NLU_DEBUG and route_result:
        payload["router_debug"] = {
            "message_type": route_result.get("message_type"),
            "selected_tool": route_result.get("tool"),
            "confidence": route_result.get("confidence"),
            "source": route_result.get("source"),
            "normalized_text": route_debug.get("normalized_text") or normalized.get("normalized", ""),
            "top_candidates": route_debug.get("top_candidates", []),
            "entities": route_debug.get("entities", {}),
            "catalog_candidates": route_debug.get("catalog_candidates", []),
            "selected_catalog_tool": route_debug.get("selected_catalog_tool"),
            "selected_catalog_qbxml_endpoint": route_debug.get("selected_catalog_qbxml_endpoint"),
            "selected_catalog_implemented": route_debug.get("selected_catalog_implemented"),
            "selected_dispatcher_tool": route_debug.get("selected_dispatcher_tool"),
            "clarification_reason": route_debug.get("clarification_reason"),
            "score_before_clamp": route_debug.get("score_before_clamp"),
            "score_after_clamp": route_debug.get("score_after_clamp"),
            "mapped_dispatcher_tool": route_debug.get("mapped_dispatcher_tool"),
        }
    return payload


def build_llm_fallback_user_message(message: str, route_result: dict[str, Any]) -> str:
    normalized_text = (
        ((route_result.get("debug") or {}).get("normalized_text"))
        or normalize_text(message).get("normalized", "")
    )
    top_candidates = (route_result.get("debug") or {}).get("top_candidates", [])
    return (
        f"original_message: {message}\n"
        f"normalized_message: {normalized_text}\n"
        f"top_candidates: {json.dumps(top_candidates, ensure_ascii=False)}\n"
        "only_valid_json: true"
    )


def call_ollama_fallback(message: str, route_result: dict[str, Any]) -> ToolCommand | JSONResponse:
    payload = {
        "model": MODEL_NAME,
        "stream": False,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_llm_fallback_user_message(message, route_result)},
        ],
        "options": {"temperature": 0.1, "num_predict": 300},
    }

    try:
        response = requests.post(OLLAMA_URL, json=payload, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
    except requests.exceptions.ConnectionError:
        return JSONResponse(
            status_code=503,
            content={
                "ok": False,
                "error": "Could not connect to Ollama. Make sure Ollama is running on http://127.0.0.1:11434",
            },
        )
    except requests.exceptions.Timeout:
        return JSONResponse(status_code=504, content={"ok": False, "error": "Ollama request timed out"})
    except requests.exceptions.RequestException as exc:
        return JSONResponse(
            status_code=500,
            content={"ok": False, "error": "Ollama request failed", "details": str(exc)},
        )

    try:
        ollama_data = response.json()
    except ValueError:
        return JSONResponse(status_code=500, content={"ok": False, "error": "Ollama did not return valid JSON"})

    raw_answer = ollama_data.get("message", {}).get("content", "")
    try:
        tool_command = parse_tool_command(raw_answer)
    except (json.JSONDecodeError, ValidationError, TypeError):
        return build_model_error_response("مدل خروجی معتبر نداد")

    if tool_command.tool not in ALLOWED_CHAT_TOOLS:
        if tool_command.tool in BLOCKED_WRITE_TOOLS:
            return JSONResponse(status_code=200, content=build_read_only_block_payload(tool_command.tool))
        return build_model_error_response("ابزار انتخاب‌شده در فاز Read-Only مجاز نیست.")

    return ToolCommand(
        tool=tool_command.tool,
        args=normalize_tool_args(tool_command.tool, tool_command.args),
    )


def save_uploaded_file(file: UploadFile) -> Path:
    original_name = Path(file.filename or "sales_file")
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_name = f"{timestamp}_{original_name.stem}{original_name.suffix.lower()}"
    destination = UPLOADS_DIR / safe_name
    destination.write_bytes(file.file.read())
    return destination


def read_sales_file(file_path: Path) -> pd.DataFrame:
    if file_path.suffix.lower() == ".csv":
        return pd.read_csv(file_path)
    return pd.read_excel(file_path)


@app.get("/api/status")
def read_status() -> dict[str, str]:
    return {"status": "ok", "message": "Chat Company Backend is running"}


@app.post("/api/chat")
def chat(
    request: ChatRequest = Body(
        ...,
        examples={
            "default": {
                "summary": "نمونه درخواست",
                "value": {"message": "فروش امروز چقدر بود؟"},
            }
        },
    )
):
    route_result = route_intent(request.message)

    if route_result.get("result_override"):
        payload = {
            "ok": True,
            "model_json": {
                "tool": route_result.get("tool", "unknown"),
                "args": route_result.get("args", {}),
            },
            "result": route_result["result_override"],
        }
        return build_chat_response(payload, request.message, route_result=route_result)

    if route_result.get("needs_clarification"):
        clarification_result = route_result.get("clarification_result") or {
            "type": "clarification_required",
            "message": route_result.get("clarification_question") or "لطفاً سؤال را واضح‌تر بپرسید.",
            "missing_fields": [],
        }
        payload = {
            "ok": True,
            "model_json": {
                "tool": route_result.get("tool", "unknown"),
                "args": route_result.get("args", {}),
            },
            "result": clarification_result,
        }
        return build_chat_response(payload, request.message, route_result=route_result)

    routed_tool = route_result.get("tool", "unknown")
    routed_args = normalize_tool_args(routed_tool, route_result.get("args", {}))

    if routed_tool in BLOCKED_WRITE_TOOLS:
        payload = build_read_only_block_payload(routed_tool)
        return build_chat_response(payload, request.message, route_result=route_result)

    if routed_tool in READ_ONLY_SAFE_TOOLS and route_result.get("confidence", 0.0) >= 0.80:
        tool_command = ToolCommand(tool=routed_tool, args=routed_args)
        payload = execute_tool_command(tool_command, request.message)
        return build_chat_response(payload, request.message, route_result=route_result)

    if not ENABLE_LLM_FALLBACK:
        payload = {
            "ok": True,
            "model_json": {"tool": "unknown", "args": {}},
            "result": {
                "type": "clarification_required",
                "message": "سیستم نتوانست سؤال را با اطمینان تشخیص دهد. لطفاً واضح‌تر بپرسید.",
                "missing_fields": [],
            },
        }
        return build_chat_response(payload, request.message, route_result=route_result)

    fallback_result = call_ollama_fallback(request.message, route_result)
    if isinstance(fallback_result, JSONResponse):
        return fallback_result

    try:
        payload = execute_tool_command(fallback_result, request.message)
        return build_chat_response(payload, request.message, route_result=route_result)
    except Exception as exc:
        error_payload = {
            "ok": False,
            "error": "خطا در اجرای ابزار گزارش‌گیری.",
            "details": str(exc),
        }
        build_chat_response(
            {
                "ok": False,
                "model_json": {"tool": "unknown", "args": {}},
                "result": {"type": "error", "message": error_payload["error"]},
            },
            request.message,
            route_result=route_result,
            error=str(exc),
        )
        return JSONResponse(status_code=500, content=error_payload)


@app.post("/api/upload-sales")
async def upload_sales(file: UploadFile = File(...)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        return JSONResponse(
            status_code=400,
            content={"ok": False, "error": "فقط فایل‌های CSV و XLSX قابل قبول هستند."},
        )

    try:
        saved_path = save_uploaded_file(file)
        dataframe = read_sales_file(saved_path)
    except Exception as exc:
        return JSONResponse(
            status_code=400,
            content={
                "ok": False,
                "error": "خواندن فایل آپلودشده ممکن نشد.",
                "details": str(exc),
            },
        )
    finally:
        await file.close()

    dataframe.columns = [str(column).strip() for column in dataframe.columns]
    found_columns = dataframe.columns.tolist()
    if not set(REQUIRED_SALES_COLUMNS).issubset(found_columns):
        return JSONResponse(
            status_code=422,
            content={
                "ok": False,
                "error": "ستون‌های لازم در فایل وجود ندارد.",
                "required_columns": REQUIRED_SALES_COLUMNS,
                "found_columns": found_columns,
            },
        )

    cleaned_dataframe = dataframe[REQUIRED_SALES_COLUMNS].copy()
    cleaned_dataframe["sale_date"] = pd.to_datetime(cleaned_dataframe["sale_date"], errors="coerce")
    if cleaned_dataframe["sale_date"].isna().any():
        return JSONResponse(status_code=422, content={"ok": False, "error": "فرمت ستون sale_date معتبر نیست."})

    cleaned_dataframe["amount"] = pd.to_numeric(cleaned_dataframe["amount"], errors="coerce")
    if cleaned_dataframe["amount"].isna().any():
        return JSONResponse(status_code=422, content={"ok": False, "error": "فرمت ستون amount معتبر نیست."})

    cleaned_dataframe["sale_date"] = cleaned_dataframe["sale_date"].dt.strftime("%Y-%m-%d")
    cleaned_dataframe["customer_name"] = cleaned_dataframe["customer_name"].astype(str)
    cleaned_dataframe["product_name"] = cleaned_dataframe["product_name"].astype(str)

    connection = get_connection()
    try:
        connection.register("uploaded_sales_df", cleaned_dataframe)
        connection.execute("CREATE OR REPLACE TABLE sales AS SELECT * FROM uploaded_sales_df")
        connection.unregister("uploaded_sales_df")
    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content={
                "ok": False,
                "error": "ذخیره‌سازی فایل فروش در دیتابیس انجام نشد.",
                "details": str(exc),
            },
        )
    finally:
        connection.close()

    return {
        "ok": True,
        "message": "فایل فروش موفقانه آپلود و ذخیره شد.",
        "rows": len(cleaned_dataframe.index),
        "columns": cleaned_dataframe.columns.tolist(),
    }


@app.get("/api/integrations/status")
def get_integrations_status():
    return {"ok": True, "integrations": get_all_integration_statuses()}


@app.get("/api/nlu/debug/recent")
def get_recent_nlu_debug():
    return {"ok": True, "items": get_recent_route_logs(50)}


@app.get("/api/tool-kb/quickbooks/read/search")
def search_quickbooks_read_tool_kb(q: str = Query(..., min_length=1)):
    return {
        "ok": True,
        "query": q,
        "results": search_quickbooks_read_tools(q, top_k=10),
    }


@app.post("/api/clarification/select")
def select_clarification_option(request: ClarificationSelectRequest):
    dispatcher_tool = str(request.dispatcher_tool or "").strip()
    if not dispatcher_tool or dispatcher_tool not in ALLOWED_CLARIFICATION_DISPATCHERS:
        return JSONResponse(status_code=400, content={"ok": False, "error": "گزینه انتخاب‌شده معتبر نیست."})

    if dispatcher_tool in BLOCKED_WRITE_TOOLS:
        return JSONResponse(status_code=400, content={"ok": False, "error": READ_ONLY_BLOCK_MESSAGE})

    if dispatcher_tool not in TOOL_DISPATCHER:
        return {
            "ok": True,
            "model_json": {"tool": dispatcher_tool, "args": request.args},
            "result": {
                "type": "known_but_not_implemented",
                "message": "این گزینه شناسایی شد، اما هنوز در سیستم پیاده‌سازی نشده است.",
            },
        }

    if dispatcher_tool not in READ_ONLY_SAFE_TOOLS:
        return JSONResponse(status_code=400, content={"ok": False, "error": "این گزینه در فاز Read-Only مجاز نیست."})

    tool_command = ToolCommand(tool=dispatcher_tool, args=normalize_tool_args(dispatcher_tool, request.args))
    payload = execute_tool_command(tool_command, user_message=f"clarification_select:{dispatcher_tool}")
    route_result = {
        "message_type": "quickbooks_read_command" if dispatcher_tool.startswith("quickbooks_") else "excel_read_or_export_command",
        "tool": dispatcher_tool,
        "args": tool_command.args,
        "confidence": 1.0,
        "source": "clarification_select",
        "needs_clarification": False,
        "debug": {
            "selected_dispatcher_tool": dispatcher_tool,
            "clarification_reason": "user_selected_option",
        },
    }
    return build_chat_response(payload, dispatcher_tool, route_result=route_result)


@app.post("/api/nlu/feedback")
def submit_nlu_feedback(request: FeedbackRequest):
    store_feedback(request.message_id, request.correct_tool, request.correct_args, request.note)
    return {"ok": True, "message": "بازخورد NLU ذخیره شد."}


@app.get("/api/download")
def download_export_file(path: str = Query(..., min_length=1)):
    requested_path = (EXPORTS_DIR / path).resolve()
    exports_root = EXPORTS_DIR.resolve()
    if exports_root not in requested_path.parents and requested_path != exports_root:
        return JSONResponse(status_code=400, content={"ok": False, "error": "مسیر فایل مجاز نیست."})
    if not requested_path.exists() or not requested_path.is_file():
        return JSONResponse(status_code=404, content={"ok": False, "error": "فایل خروجی پیدا نشد."})
    return FileResponse(requested_path, filename=requested_path.name)


@app.post("/api/actions/confirm")
def confirm_pending_action(request: ConfirmActionRequest):
    return confirm_action(request.action_id, request.confirm)


@app.get("/")
def serve_frontend_root():
    if frontend_is_ready():
        return FileResponse(FRONTEND_DIST_DIR / "index.html")
    return {"status": "ok", "message": "Chat Company Backend is running"}


@app.get("/{full_path:path}")
def serve_frontend_app(full_path: str):
    if full_path.startswith("api/"):
        return JSONResponse(status_code=404, content={"ok": False, "error": "آدرس API پیدا نشد."})
    if not frontend_is_ready():
        return JSONResponse(status_code=404, content={"ok": False, "error": "فایل‌های frontend build نشده‌اند."})
    requested_file = FRONTEND_DIST_DIR / full_path
    if requested_file.exists() and requested_file.is_file():
        return FileResponse(requested_file)
    return FileResponse(FRONTEND_DIST_DIR / "index.html")


def run_server() -> None:
    uvicorn.run(app, host="127.0.0.1", port=8000)


if __name__ == "__main__":
    run_server()

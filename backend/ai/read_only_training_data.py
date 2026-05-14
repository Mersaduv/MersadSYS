from __future__ import annotations

from .read_only_training_catalog import (
    BLOCKED_WRITE_EXAMPLES,
    EXCEL_READ_TOOLS,
    GREETING_EXAMPLES,
    OUT_OF_SCOPE_EXAMPLES,
    QUICKBOOKS_READ_TOOLS,
    READ_ONLY_TOOL_CATALOG,
    UNCLEAR_EXAMPLES,
)


def _example(text: str, message_type: str, tool: str, args: dict | None = None) -> dict:
    return {
        "text": text,
        "message_type": message_type,
        "tool": tool,
        "args": args or {},
    }


READ_ONLY_TRAINING_DATA: list[dict] = []

for text in GREETING_EXAMPLES:
    READ_ONLY_TRAINING_DATA.append(_example(text, "greeting", "general_chat", {}))

for text in OUT_OF_SCOPE_EXAMPLES:
    READ_ONLY_TRAINING_DATA.append(_example(text, "out_of_scope", "out_of_scope", {}))

for text in UNCLEAR_EXAMPLES:
    READ_ONLY_TRAINING_DATA.append(_example(text, "unclear", "unknown", {}))

for tool_name, examples in BLOCKED_WRITE_EXAMPLES.items():
    for text in examples:
        READ_ONLY_TRAINING_DATA.append(_example(text, "blocked_write_command", tool_name, {}))

for tool_name, config in READ_ONLY_TOOL_CATALOG.items():
    for text in config["aliases"]:
        READ_ONLY_TRAINING_DATA.append(
            _example(
                text,
                config["message_type"],
                tool_name,
                dict(config.get("args", {})),
            )
        )


def _count(message_type: str) -> int:
    return sum(1 for item in READ_ONLY_TRAINING_DATA if item["message_type"] == message_type)


TRAINING_DATA_COUNTS = {
    "greeting_or_out_of_scope": _count("greeting") + _count("out_of_scope"),
    "quickbooks_read_command": sum(
        1 for item in READ_ONLY_TRAINING_DATA if item["tool"] in QUICKBOOKS_READ_TOOLS
    ),
    "excel_read_or_export_command": sum(
        1 for item in READ_ONLY_TRAINING_DATA if item["tool"] in EXCEL_READ_TOOLS
    ),
    "unclear": _count("unclear"),
    "blocked_write_command": _count("blocked_write_command"),
}


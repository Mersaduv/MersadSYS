from __future__ import annotations

import hashlib
import json
import pickle
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .alias_catalog import INTENT_ALIASES
from db import DATA_DIR

try:
    import numpy as np
except Exception:  # pragma: no cover - optional dependency
    np = None

try:
    from sentence_transformers import SentenceTransformer
except Exception:  # pragma: no cover - optional dependency
    SentenceTransformer = None


BACKEND_DIR = Path(__file__).resolve().parents[1]
CATALOG_PATH = BACKEND_DIR / "quickbooks_tools_catalog.json"
CACHE_DIR = DATA_DIR / "cache"
CACHE_FILE = CACHE_DIR / "tool_embeddings.pkl"


@dataclass
class ToolDocument:
    tool: str
    text: str


def _load_catalog_tools() -> list[dict[str, Any]]:
    if not CATALOG_PATH.exists():
        return []
    try:
        return json.loads(CATALOG_PATH.read_text(encoding="utf-8")).get("tools", [])
    except Exception:
        return []


def _build_documents() -> list[ToolDocument]:
    documents: list[ToolDocument] = []
    catalog_tools = _load_catalog_tools()

    for item in catalog_tools:
        tool = str(item.get("tool", "")).strip()
        if not tool:
            continue
        parts = [
            tool,
            str(item.get("category", "")),
            str(item.get("operation_type", "")),
            " ".join(item.get("persian_examples", []) or []),
            " ".join(item.get("dari_examples", []) or []),
            " ".join(INTENT_ALIASES.get(tool, [])),
        ]
        documents.append(ToolDocument(tool=tool, text=" ".join(part for part in parts if part).strip()))

    return documents


def _catalog_hash(documents: list[ToolDocument]) -> str:
    raw = "\n".join(f"{doc.tool}|{doc.text}" for doc in documents)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _load_cache() -> dict[str, Any] | None:
    if not CACHE_FILE.exists():
        return None
    try:
        with CACHE_FILE.open("rb") as file:
            return pickle.load(file)
    except Exception:
        return None


def _save_cache(payload: dict[str, Any]) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with CACHE_FILE.open("wb") as file:
        pickle.dump(payload, file)


def _get_model():
    if SentenceTransformer is None:
        return None
    model_names = [
        "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        "intfloat/multilingual-e5-small",
    ]
    for model_name in model_names:
        try:
            return SentenceTransformer(model_name)
        except Exception:
            continue
    return None


def build_tool_index() -> dict[str, Any]:
    documents = _build_documents()
    doc_hash = _catalog_hash(documents)
    cached = _load_cache()
    if cached and cached.get("hash") == doc_hash:
        return cached

    payload: dict[str, Any] = {
        "hash": doc_hash,
        "tools": [doc.tool for doc in documents],
        "texts": [doc.text for doc in documents],
        "mode": "fallback",
        "embeddings": None,
    }

    if np is None:
        _save_cache(payload)
        return payload

    model = _get_model()
    if model is None:
        _save_cache(payload)
        return payload

    try:
        embeddings = model.encode(payload["texts"], normalize_embeddings=True)
        payload["mode"] = "semantic"
        payload["embeddings"] = embeddings
        _save_cache(payload)
    except Exception:
        _save_cache(payload)
    return payload


def _fallback_overlap_score(query: str, text: str) -> float:
    query_tokens = {token for token in query.split() if token}
    text_tokens = {token for token in text.split() if token}
    if not query_tokens or not text_tokens:
        return 0.0
    shared = len(query_tokens & text_tokens)
    return shared / max(len(query_tokens), 1)


def semantic_search_tools(query: str, top_k: int = 5) -> list[dict[str, Any]]:
    query = str(query or "").strip()
    if not query:
        return []

    index = build_tool_index()
    tools = index.get("tools", [])
    texts = index.get("texts", [])
    if not tools or not texts:
        return []

    if index.get("mode") == "semantic" and np is not None:
        model = _get_model()
        embeddings = index.get("embeddings")
        if model is not None and embeddings is not None:
            try:
                query_embedding = model.encode([query], normalize_embeddings=True)[0]
                matrix = np.asarray(embeddings)
                scores = matrix @ query_embedding
                order = np.argsort(scores)[::-1][:top_k]
                return [
                    {
                        "tool": tools[int(index_id)],
                        "score": round(float(scores[int(index_id)]), 4),
                        "source": "semantic",
                    }
                    for index_id in order
                ]
            except Exception:
                pass

    scored = []
    for tool, text in zip(tools, texts):
        scored.append({"tool": tool, "score": round(_fallback_overlap_score(query, text), 4), "source": "fallback"})
    scored.sort(key=lambda item: item["score"], reverse=True)
    return scored[:top_k]

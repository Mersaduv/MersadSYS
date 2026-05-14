from __future__ import annotations

import hashlib
import pickle
from pathlib import Path
from typing import Any

from db import DATA_DIR

try:
    import numpy as np
except Exception:  # pragma: no cover
    np = None

try:
    from sentence_transformers import SentenceTransformer
except Exception:  # pragma: no cover
    SentenceTransformer = None


CACHE_DIR = DATA_DIR / "cache"
CACHE_FILE = CACHE_DIR / "quickbooks_read_catalog_embeddings.pkl"
MODEL_CANDIDATES = [
    "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
    "intfloat/multilingual-e5-small",
]


def _get_model():
    if SentenceTransformer is None:
        return None
    for model_name in MODEL_CANDIDATES:
        try:
            return SentenceTransformer(model_name)
        except Exception:
            continue
    return None


def _catalog_hash(documents: list[dict[str, Any]]) -> str:
    raw = "\n".join(f"{item['tool_id']}|{item['text']}" for item in documents)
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


def build_catalog_semantic_index(documents: list[dict[str, Any]]) -> dict[str, Any]:
    payload = {
        "hash": _catalog_hash(documents),
        "tool_ids": [item["tool_id"] for item in documents],
        "texts": [item["text"] for item in documents],
        "mode": "fallback",
        "embeddings": None,
    }
    cached = _load_cache()
    if cached and cached.get("hash") == payload["hash"]:
        return cached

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
    except Exception:
        payload["mode"] = "fallback"
        payload["embeddings"] = None

    _save_cache(payload)
    return payload


def semantic_search_catalog(query: str, documents: list[dict[str, Any]], top_k: int = 5) -> list[dict[str, Any]]:
    query = str(query or "").strip()
    if not query or not documents:
        return []

    index = build_catalog_semantic_index(documents)
    if index.get("mode") != "semantic" or np is None:
        return []

    model = _get_model()
    embeddings = index.get("embeddings")
    if model is None or embeddings is None:
        return []

    try:
        query_embedding = model.encode([query], normalize_embeddings=True)[0]
        matrix = np.asarray(embeddings)
        scores = matrix @ query_embedding
        order = np.argsort(scores)[::-1][:top_k]
        return [
            {
                "tool_id": index["tool_ids"][int(idx)],
                "score": round(float(scores[int(idx)]), 4),
                "source": "semantic",
            }
            for idx in order
        ]
    except Exception:
        return []

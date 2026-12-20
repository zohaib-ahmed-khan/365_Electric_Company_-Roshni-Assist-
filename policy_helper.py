import os
from pathlib import Path
from typing import Any

os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")
os.environ.setdefault("CHROMA_TELEMETRY", "False")
os.environ.setdefault("POSTHOG_DISABLED", "True")

try:
    import posthog  # type: ignore

    posthog.capture = lambda *args, **kwargs: None  # Suppress ChromaDB/posthog signature mismatch warning
except Exception:
    pass

from sentence_transformers import SentenceTransformer

from db_helper import load_env_file
from evaluate_policy_rag import (
    COLLECTION_NAME,
    EMBED_MODEL,
    MIN_SIMILARITY,
    PERSIST_DIR,
    TOP_K,
    retrieve_chunks,
)

PROJECT_ROOT = Path(__file__).resolve().parent
_MODEL_CACHE: dict[str, SentenceTransformer] = {}
_COLLECTION_CACHE: dict[tuple[str, str], Any] = {}


def _resolve_persist_dir(persist_dir: Path | str | None = None) -> Path:
    if persist_dir is None:
        candidate = PERSIST_DIR
    else:
        candidate = Path(persist_dir)
    if not candidate.is_absolute():
        candidate = (PROJECT_ROOT / candidate).resolve()
    return candidate


def _get_embedder(model_name: str = EMBED_MODEL) -> SentenceTransformer:
    if model_name not in _MODEL_CACHE:
        _MODEL_CACHE[model_name] = SentenceTransformer(model_name, device="cpu")
    return _MODEL_CACHE[model_name]


def _get_collection(
    persist_dir: Path | str | None = None,
    collection_name: str = COLLECTION_NAME,
) -> Any:
    load_env_file()
    import chromadb

    resolved_dir = _resolve_persist_dir(persist_dir)
    cache_key = (str(resolved_dir), collection_name)
    if cache_key not in _COLLECTION_CACHE:
        client = chromadb.PersistentClient(path=str(resolved_dir))
        _COLLECTION_CACHE[cache_key] = client.get_or_create_collection(name=collection_name)
    return _COLLECTION_CACHE[cache_key]


def retrieve_policy(
    query: str,
    top_k: int = TOP_K,
    min_similarity: float = MIN_SIMILARITY,
    persist_dir: Path | str | None = None,
    collection_name: str = COLLECTION_NAME,
    embed_model: str = EMBED_MODEL,
) -> list[dict[str, Any]]:
    """
    Retrieve grounded policy excerpts from the Week 2 ChromaDB index using
    evaluate_policy_rag.retrieve_chunks and filter by similarity threshold.
    """
    q = str(query).strip()
    if not q:
        return []

    safe_k = max(1, min(int(top_k), 10))
    model = _get_embedder(embed_model)
    collection = _get_collection(persist_dir=persist_dir, collection_name=collection_name)

    raw_hits = retrieve_chunks(collection, model, q, top_k=safe_k)
    grounded_hits: list[dict[str, Any]] = []

    for idx, hit in enumerate(raw_hits):
        sim = float(hit.get("similarity", 0.0))
        if sim < min_similarity:
            continue
        text = str(hit.get("text", "")).strip()
        grounded_hits.append(
            {
                "chunk_index": idx,
                "source_file": hit.get("source_file", "unknown"),
                "heading": hit.get("heading", "unknown"),
                "similarity": round(sim, 4),
                "content": text,
                "text": text,
            }
        )

    return grounded_hits
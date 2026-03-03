import hashlib
import logging
import os
from typing import Any

import psycopg

from app.config import get_database_url

EMBEDDING_DIMENSION = 1024
_EMBED_MODEL: Any | None = None
logger = logging.getLogger(__name__)


def _database_url() -> str:
    return get_database_url()


def _get_embedder() -> Any:
    global _EMBED_MODEL
    if _EMBED_MODEL is not None:
        return _EMBED_MODEL

    try:
        from sentence_transformers import SentenceTransformer
    except Exception as exc:
        raise RuntimeError("sentence-transformers not installed") from exc

    model_name = os.getenv("EMBEDDING_MODEL", "BAAI/bge-large-en-v1.5")
    device = os.getenv("EMBEDDING_DEVICE", "cpu")
    _EMBED_MODEL = SentenceTransformer(model_name, device=device)
    return _EMBED_MODEL


def _hash_fallback_vector(text: str) -> list[float]:
    values: list[float] = []
    counter = 0
    while len(values) < EMBEDDING_DIMENSION:
        digest = hashlib.sha256(f"{text}:{counter}".encode("utf-8")).digest()
        for idx in range(0, len(digest), 4):
            chunk = digest[idx : idx + 4]
            if len(chunk) < 4:
                continue
            integer = int.from_bytes(chunk, byteorder="big", signed=False)
            values.append((integer / 4294967295.0) * 2.0 - 1.0)
            if len(values) == EMBEDDING_DIMENSION:
                break
        counter += 1

    magnitude = sum(value * value for value in values) ** 0.5
    if magnitude == 0:
        return [0.0] * EMBEDDING_DIMENSION
    return [value / magnitude for value in values]


def encode_query(question: str) -> str:
    try:
        model = _get_embedder()
        vector = model.encode(
            [question],
            batch_size=1,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        if getattr(vector, "shape", None) is None or int(vector.shape[1]) != EMBEDDING_DIMENSION:
            raise RuntimeError("Embedding shape mismatch")
        row = vector[0].tolist()
    except Exception as exc:
        logger.warning("query_embedding_fallback reason=%s", str(exc))
        row = _hash_fallback_vector(question)

    return "[" + ",".join(f"{float(value):.8f}" for value in row) + "]"


def search_similar_chunks(query_vector: str, top_k: int) -> list[dict[str, Any]]:
    with psycopg.connect(_database_url()) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT document, section, page, content,
                       (embedding <-> %s::vector) AS distance
                FROM document_chunks
                ORDER BY embedding <-> %s::vector
                LIMIT %s;
                """,
                (query_vector, query_vector, top_k),
            )
            rows = cur.fetchall()
    logger.info("retrieval_completed top_k=%s returned=%s", top_k, len(rows))

    results: list[dict[str, Any]] = []
    for row in rows:
        distance = float(row[4])
        confidence = max(0.0, min(1.0, 1.0 - (distance / 2.0)))
        results.append(
            {
                "document": str(row[0]),
                "section": str(row[1]),
                "page": int(row[2]),
                "content": str(row[3]),
                "distance": distance,
                "confidence": confidence,
            }
        )
    return results

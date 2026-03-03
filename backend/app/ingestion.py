import asyncio
import hashlib
import logging
import os
import re
from typing import Any

import pdfplumber
import psycopg
from docx import Document

from app.config import get_database_url, get_env_int
from app.schemas import IngestRequest

EMBEDDING_DIMENSION = 1024
_EMBED_MODEL: Any | None = None
logger = logging.getLogger(__name__)


def _database_url() -> str:
    return get_database_url()


def enqueue_ingestion_job(payload: IngestRequest) -> int:
    with psycopg.connect(_database_url()) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO ingest_jobs (document, source_path, force_reingest, status)
                VALUES (%s, %s, %s, 'queued')
                RETURNING id;
                """,
                (payload.document_name, payload.source_path, payload.force_reingest),
            )
            row = cur.fetchone()
            conn.commit()

    if not row:
        raise RuntimeError("Failed to queue ingestion job")

    logger.info("ingestion_job_enqueued document=%s", payload.document_name)
    return int(row[0])


def get_ingestion_job(job_id: int) -> dict[str, Any] | None:
    with psycopg.connect(_database_url()) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, document, source_path, status, total_chunks, processed_chunks, error,
                       created_at, started_at, finished_at
                FROM ingest_jobs
                WHERE id = %s;
                """,
                (job_id,),
            )
            row = cur.fetchone()

    if not row:
        return None

    return {
        "job_id": row[0],
        "document_name": row[1],
        "source_path": row[2],
        "status": row[3],
        "total_chunks": row[4],
        "processed_chunks": row[5],
        "error": row[6],
        "created_at": row[7],
        "started_at": row[8],
        "finished_at": row[9],
    }


def _extract_pages(source_path: str) -> list[tuple[int, str]]:
    file_ext = os.path.splitext(source_path)[1].lower()

    if file_ext in {".txt", ".md"}:
        with open(source_path, "r", encoding="utf-8") as file_handle:
            text = file_handle.read()
        return [(1, text)]

    if file_ext == ".pdf":
        pages: list[tuple[int, str]] = []
        with pdfplumber.open(source_path) as pdf:
            for index, page in enumerate(pdf.pages, start=1):
                text = page.extract_text() or ""
                pages.append((index, text))
        return pages

    if file_ext == ".docx":
        document = Document(source_path)
        paragraphs = [paragraph.text.strip() for paragraph in document.paragraphs if paragraph.text.strip()]
        text = "\n".join(paragraphs)
        return [(1, text)]

    raise ValueError(f"Unsupported file type for ingestion: {file_ext}")


def _clean_text(text: str) -> str:
    text = text.replace("\r", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def _chunk_page_text(page_number: int, text: str) -> list[dict[str, Any]]:
    cleaned = _clean_text(text)
    if not cleaned:
        return []

    lines = [line.strip() for line in cleaned.split("\n") if line.strip()]
    if not lines:
        return []

    heading_pattern = re.compile(r"^(Section\s+\d+|Article\s+\d+)", re.IGNORECASE)
    chunks: list[dict[str, Any]] = []
    current_section = "General"
    current_content: list[str] = []

    for line in lines:
        if heading_pattern.match(line):
            if current_content:
                chunks.append(
                    {
                        "section": current_section,
                        "page": page_number,
                        "content": " ".join(current_content).strip(),
                    }
                )
                current_content = []
            current_section = line
            continue

        current_content.append(line)

    if current_content:
        chunks.append(
            {
                "section": current_section,
                "page": page_number,
                "content": " ".join(current_content).strip(),
            }
        )

    if not chunks:
        return [{"section": "General", "page": page_number, "content": cleaned}]

    return chunks


def _build_chunks(source_path: str) -> list[dict[str, Any]]:
    all_chunks: list[dict[str, Any]] = []
    for page_number, page_text in _extract_pages(source_path):
        all_chunks.extend(_chunk_page_text(page_number=page_number, text=page_text))
    return all_chunks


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


def _encode_embeddings(texts: list[str]) -> list[str]:
    if not texts:
        return []

    batch_size = get_env_int("EMBEDDING_BATCH_SIZE", 16, minimum=1)

    try:
        model = _get_embedder()
        vectors = model.encode(
            texts,
            batch_size=batch_size,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )

        if getattr(vectors, "shape", None) is None or len(vectors.shape) != 2:
            raise RuntimeError("Embedding output is not a 2D matrix")

        if int(vectors.shape[1]) != EMBEDDING_DIMENSION:
            raise RuntimeError(
                f"Embedding dimension mismatch: expected {EMBEDDING_DIMENSION}, got {int(vectors.shape[1])}"
            )

        return ["[" + ",".join(f"{float(value):.8f}" for value in row.tolist()) + "]" for row in vectors]
    except Exception as exc:
        logger.warning("embedding_model_unavailable_using_fallback reason=%s", str(exc))
        return [
            "[" + ",".join(f"{value:.8f}" for value in _hash_fallback_vector(text)) + "]"
            for text in texts
        ]


def _process_job_once() -> bool:
    with psycopg.connect(_database_url()) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                WITH next_job AS (
                    SELECT id
                    FROM ingest_jobs
                    WHERE status = 'queued'
                    ORDER BY created_at ASC
                    FOR UPDATE SKIP LOCKED
                    LIMIT 1
                )
                UPDATE ingest_jobs AS j
                SET status = 'running', started_at = NOW(), error = NULL
                FROM next_job
                WHERE j.id = next_job.id
                RETURNING j.id, j.document, j.source_path, j.force_reingest;
                """
            )
            job_row = cur.fetchone()
            conn.commit()

    if not job_row:
        return False

    job_id = int(job_row[0])
    document_name = str(job_row[1])
    source_path = str(job_row[2])
    force_reingest = bool(job_row[3])
    logger.info("ingestion_job_started job_id=%s document=%s", job_id, document_name)

    try:
        if not os.path.exists(source_path):
            raise FileNotFoundError(f"Source file not found: {source_path}")

        chunks = _build_chunks(source_path)
        embeddings = _encode_embeddings([chunk["content"] for chunk in chunks])

        with psycopg.connect(_database_url()) as conn:
            with conn.cursor() as cur:
                if force_reingest:
                    cur.execute("DELETE FROM document_chunks WHERE document = %s;", (document_name,))

                for chunk, embedding_vector in zip(chunks, embeddings):
                    cur.execute(
                        """
                        INSERT INTO document_chunks (document, section, page, content, embedding)
                        VALUES (%s, %s, %s, %s, %s::vector);
                        """,
                        (
                            document_name,
                            chunk["section"],
                            chunk["page"],
                            chunk["content"],
                            embedding_vector,
                        ),
                    )

                cur.execute(
                    """
                    UPDATE ingest_jobs
                    SET status = 'completed',
                        total_chunks = %s,
                        processed_chunks = %s,
                        finished_at = NOW()
                    WHERE id = %s;
                    """,
                    (len(chunks), len(chunks), job_id),
                )
                conn.commit()
        logger.info("ingestion_job_completed job_id=%s chunks=%s", job_id, len(chunks))
    except Exception as exc:
        logger.exception("ingestion_job_failed job_id=%s error=%s", job_id, str(exc))
        with psycopg.connect(_database_url()) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE ingest_jobs
                    SET status = 'failed',
                        error = %s,
                        finished_at = NOW()
                    WHERE id = %s;
                    """,
                    (str(exc), job_id),
                )
                conn.commit()

    return True


async def ingestion_worker_loop(poll_interval_seconds: float = 2.0) -> None:
    while True:
        found_job = await asyncio.to_thread(_process_job_once)
        if not found_job:
            await asyncio.sleep(poll_interval_seconds)

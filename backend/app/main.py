import os
import logging
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI, HTTPException

from app.config import get_database_url
from app.ingestion import enqueue_ingestion_job, get_ingestion_job, ingestion_worker_loop
from app.llm import generate_answer_with_gemini
from app.logging_config import setup_logging
from app.retrieval import encode_query, search_similar_chunks
from app.schemas import (
    Citation,
    IngestRequest,
    IngestResponse,
    IngestStatusResponse,
    QueryRequest,
    QueryResponse,
)

setup_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info("starting ingestion worker loop")
    worker_task = ingestion_worker_loop()
    import asyncio

    task = asyncio.create_task(worker_task)
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        logger.info("ingestion worker loop stopped")


app = FastAPI(title="RAG Chatbot API", version="0.1.0", lifespan=lifespan)


@app.get("/")
def root() -> dict:
    return {"status": "ok", "service": "rag-fastapi"}


@app.get("/health")
def health() -> dict:
    return {"status": "healthy"}


@app.get("/db-check")
def db_check() -> dict:
    database_url = get_database_url()

    with psycopg.connect(database_url) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT extname FROM pg_extension WHERE extname = 'vector';")
            row = cur.fetchone()

    return {
        "db_connected": True,
        "pgvector_enabled": bool(row),
    }


@app.post("/query", response_model=QueryResponse)
def query(payload: QueryRequest) -> QueryResponse:
    logger.info("query_received top_k=%s min_confidence=%.3f", payload.top_k, payload.min_confidence)
    query_vector = encode_query(payload.question)
    matches = search_similar_chunks(query_vector=query_vector, top_k=payload.top_k)

    if not matches:
        logger.info("query_no_matches")
        return QueryResponse(
            status="no_reference",
            answer="No official reference found.",
            citations=[],
        )

    best_confidence = max(match["confidence"] for match in matches)
    if best_confidence < payload.min_confidence:
        logger.info(
            "query_threshold_blocked best_confidence=%.4f min_confidence=%.4f",
            best_confidence,
            payload.min_confidence,
        )
        return QueryResponse(
            status="no_reference",
            answer="No official reference found.",
            citations=[],
        )

    citations = [
        Citation(
            document=match["document"],
            section=match["section"],
            page=match["page"],
            confidence=round(match["confidence"], 4),
        )
        for match in matches
    ]

    fallback_answer = "\n\n".join(
        [
            f"[{match['document']} - {match['section']}] {match['content']}"
            for match in matches
        ]
    )

    llm_answer = generate_answer_with_gemini(
        question=payload.question,
        context_blocks=matches,
    )

    answer = llm_answer or fallback_answer
    logger.info("query_answered citations=%s llm_used=%s", len(citations), bool(llm_answer))

    return QueryResponse(
        status="answer",
        answer=answer,
        citations=citations,
    )


@app.post("/ingest", response_model=IngestResponse)
def ingest(payload: IngestRequest) -> IngestResponse:
    job_id = enqueue_ingestion_job(payload)
    logger.info("ingest_queued job_id=%s document=%s", job_id, payload.document_name)
    return IngestResponse(
        status="accepted",
        message="Ingestion job queued.",
        document_name=payload.document_name,
        job_id=job_id,
        job_status="queued",
    )


@app.get("/ingest/{job_id}", response_model=IngestStatusResponse)
def ingest_status(job_id: int) -> IngestStatusResponse:
    job = get_ingestion_job(job_id)
    if not job:
        logger.warning("ingest_status_not_found job_id=%s", job_id)
        raise HTTPException(status_code=404, detail="Ingestion job not found")

    return IngestStatusResponse(
        job_id=job["job_id"],
        document_name=job["document_name"],
        source_path=job["source_path"],
        status=job["status"],
        total_chunks=job["total_chunks"],
        processed_chunks=job["processed_chunks"],
        error=job["error"],
        created_at=job["created_at"].isoformat() if job["created_at"] else None,
        started_at=job["started_at"].isoformat() if job["started_at"] else None,
        finished_at=job["finished_at"].isoformat() if job["finished_at"] else None,
    )

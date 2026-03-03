from typing import Literal

from pydantic import BaseModel, Field


class Citation(BaseModel):
    document: str = Field(..., description="Source document name")
    section: str = Field(..., description="Section or heading reference")
    page: int = Field(..., ge=1, description="1-based page number")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Retrieval confidence score")


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=3, description="User question")
    top_k: int = Field(default=5, ge=1, le=20, description="Number of chunks to retrieve")
    min_confidence: float = Field(
        default=0.65,
        ge=0.0,
        le=1.0,
        description="Minimum confidence threshold to allow answer generation",
    )


class QueryResponse(BaseModel):
    status: Literal["answer", "no_reference"]
    answer: str
    citations: list[Citation]


class IngestRequest(BaseModel):
    document_name: str = Field(..., min_length=3)
    source_path: str = Field(..., min_length=3, description="Container-visible file path to document")
    force_reingest: bool = Field(default=False)


class IngestResponse(BaseModel):
    status: Literal["accepted"]
    message: str
    document_name: str
    job_id: int
    job_status: Literal["queued", "running", "completed", "failed"]


class IngestStatusResponse(BaseModel):
    job_id: int
    document_name: str
    source_path: str
    status: Literal["queued", "running", "completed", "failed"]
    total_chunks: int
    processed_chunks: int
    error: str | None = None
    created_at: str | None = None
    started_at: str | None = None
    finished_at: str | None = None

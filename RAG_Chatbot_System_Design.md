# Knowledge-Based RAG Chatbot -- System Design Document

## 1. Overview

This document describes the architecture and design of a
Retrieval-Augmented Generation (RAG) chatbot system built for structured
document-based question answering (e.g., Acts, Circulars, Orders,
Policies).

The system strictly answers using ingested official documents and
provides citations. If no relevant information is found, it returns:

> "No official reference found."

------------------------------------------------------------------------

# 2. High-Level Architecture

## Ingestion Pipeline (Offline / Admin Triggered)

Document Upload\
→ Text Extraction\
→ Cleaning & Structuring\
→ Smart Chunking\
→ Embedding Generation\
→ Store in PostgreSQL (pgvector)

## Query-Time Pipeline (User Interaction)

User Query\
→ Query Embedding\
→ Vector Similarity Search\
→ (Optional) Re-ranking\
→ Context Filtering (Threshold Gate)\
→ LLM Answer Generation\
→ Response with Citations

------------------------------------------------------------------------

# 3. Technology Stack

## Backend

-   FastAPI (Python) -- Project-standard backend framework
-   Single-stack policy: no mixed backend stacks (no Spring Boot / Node.js for core backend)

## Ingestion & Embeddings (Python)

-   PDF Parsing: pdfplumber / PyMuPDF
-   OCR (if required): Tesseract
-   Chunking: Regex + LangChain RecursiveCharacterTextSplitter
-   Embedding Model: BGE-large (SentenceTransformers)
-   Database: PostgreSQL + pgvector
-   DB Driver: psycopg2

## LLM Provider Options

-   GPT-4 / GPT-4o
-   Gemini
-   Claude
-   Local LLM (Llama 3)

## Deployment

-   Docker + Docker Compose
-   Nginx as reverse proxy
-   Linux VPS / On-premise VM

------------------------------------------------------------------------

# 3.1 Backend Standardization Decision

This project will use **FastAPI only** for backend development.

Implementation rule:

-   Do not mix backend stacks across services for core API logic.
-   Spring Boot and Node.js are out of scope for this project.
-   API endpoints, retrieval orchestration, and response generation flow remain in FastAPI.

------------------------------------------------------------------------

# 4. Ingestion Pipeline Design

## 4.1 Text Extraction

Extract digital PDF text using pdfplumber.

Output: - Raw string per page - Preserved line breaks - No semantic
structure

Cleaning Steps: - Remove headers & footers - Fix broken line wraps -
Normalize whitespace

------------------------------------------------------------------------

## 4.2 Smart Chunking (Structure-Aware)

Do NOT use fixed-size random chunking.

Instead: - Detect legal sections using regex (e.g., "Section 12",
"Article 5") - Split document into logical sections - If section too
large (\>1500 tokens), apply semantic splitting - Preserve metadata

Example Chunk Object:

{ "document": "Delhi Police Act 1978", "section": "Section 32",
"page_start": 34, "content": "...text..." }

------------------------------------------------------------------------

## 4.3 Embedding Generation

Use SentenceTransformers:

Model Example: BAAI/bge-large-en

Process: - Convert each chunk into vector - Normalize embedding - Store
in database

------------------------------------------------------------------------

## 4.4 Database Schema (PostgreSQL + pgvector)

Enable extension:

CREATE EXTENSION vector;

Table Schema:

CREATE TABLE document_chunks ( id SERIAL PRIMARY KEY, document TEXT,
section TEXT, page INT, content TEXT, embedding VECTOR(1024) );

Create vector index:

CREATE INDEX ON document_chunks USING ivfflat (embedding
vector_cosine_ops) WITH (lists = 100);

------------------------------------------------------------------------

# 5. Retrieval Pipeline Design

## 5.1 Query Embedding

Convert user question into vector using SAME embedding model.

------------------------------------------------------------------------

## 5.2 Similarity Search

SQL:

SELECT document, section, content FROM document_chunks ORDER BY
embedding \<-\> '\[query_vector\]' LIMIT 5;

------------------------------------------------------------------------

## 5.3 Retrieval Confidence Gate

If similarity score below threshold: Return: "No official reference
found."

Do NOT call LLM.

------------------------------------------------------------------------

## 5.4 Re-ranking (Optional Module)

Use cross-encoder model to re-rank top results before sending to LLM.

------------------------------------------------------------------------

## 5.5 LLM Answer Generation

Prompt Template:

You are an official assistant. Answer strictly using provided context.
Cite document name and section. If not found, say: "No official
reference found."

Context: \[Top retrieved chunks\]

Question: \[User query\]

------------------------------------------------------------------------

# 6. System Principles

1.  LLM never searches database.
2.  Retrieval quality determines answer quality.
3.  No retrieval → No answer.
4.  Metadata is critical for citation accuracy.
5.  Embedding model must remain consistent across ingestion and query.

------------------------------------------------------------------------

# 7. Scalability & Deployment

Docker Compose Setup: - FastAPI Backend Service - Python Ingestion Service -
PostgreSQL + pgvector - Nginx Reverse Proxy

Deployment Options: - VPS - On-premise VM - Internal secure network

------------------------------------------------------------------------

# 8. Future Enhancements

-   Role-based access control
-   Metadata filtering (date, document type)
-   Conversation history
-   Summarization mode
-   Audit logging
-   Monitoring retrieval accuracy

------------------------------------------------------------------------

# 9. Summary

This system is a controlled, citation-enforced RAG architecture designed
for official knowledge retrieval.

It prioritizes: - Deterministic retrieval - Citation accuracy -
Hallucination prevention - Structured document intelligence

End of Document.

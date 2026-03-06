# RAG Chatbot API Documentation

Base URL:
- `http://localhost:8000`

Useful built-in docs:
- Swagger UI: `http://localhost:8000/docs`
- OpenAPI JSON: `http://localhost:8000/openapi.json`

---

## 1) GET `/`

Purpose:
- Basic service root check.

### Response (200)
```json
{
  "status": "ok",
  "service": "rag-fastapi"
}
```

---

## 2) GET `/health`

Purpose:
- App health endpoint.

### Response (200)
```json
{
  "status": "healthy"
}
```

---

## 3) GET `/db-check`

Purpose:
- Confirms DB connectivity and pgvector extension status.

### Response (200)
```json
{
  "db_connected": true,
  "pgvector_enabled": true
}
```

---

## 4) POST `/ingest`

Purpose:
- Queues an async ingestion job for a document.

### Request Body
```json
{
  "document_name": "Sample Policy",
  "source_path": "/app/sample_docs/sample_policy.txt",
  "force_reingest": true
}
```

Fields:
- `document_name` (string, required)
- `source_path` (string, required) — path visible inside container
- `force_reingest` (boolean, optional, default `false`)

Supported file types for ingestion currently:
- `.txt`
- `.md`
- `.pdf`
- `.docx`

### Response (200)
```json
{
  "status": "accepted",
  "message": "Ingestion job queued.",
  "document_name": "Sample Policy",
  "job_id": 21,
  "job_status": "queued"
}
```

---

## 5) POST `/ingest-direct`

Purpose:
- Uploads a file directly (multipart/form-data), saves it under project path, and queues ingestion.

Content-Type:
- `multipart/form-data`

Form fields:
- `file` (required): supported file (`.pdf`, `.docx`, `.txt`, `.md`)
- `document_name` (optional): custom document name; defaults to uploaded filename stem
- `force_reingest` (optional): `true` or `false` (default `false`)

### Postman Setup
- Method: `POST`
- URL: `{{baseUrl}}/ingest-direct`
- Body: `form-data`
  - key `file` type `File` (select `.pdf`, `.docx`, `.txt`, or `.md`)
  - key `document_name` type `Text` (optional)
  - key `force_reingest` type `Text` (`true`/`false`)

### Response (200)
```json
{
  "status": "accepted",
  "message": "Ingestion job queued.",
  "document_name": "Delhi Police Act 1978",
  "job_id": 31,
  "job_status": "queued"
}
```

### Validation Error (400)
```json
{
  "detail": "Supported file types for ingest-direct: .pdf, .docx, .txt, .md"
}
```

---

## 6) GET `/ingest/{job_id}`

Purpose:
- Checks ingestion job status/progress.

### Path Params
- `job_id` (integer)

### Response (200)
```json
{
  "job_id": 21,
  "document_name": "Sample Policy",
  "source_path": "/app/sample_docs/sample_policy.txt",
  "status": "completed",
  "total_chunks": 3,
  "processed_chunks": 3,
  "error": null,
  "created_at": "2026-03-03T17:30:00.000000+00:00",
  "started_at": "2026-03-03T17:30:01.000000+00:00",
  "finished_at": "2026-03-03T17:30:03.000000+00:00"
}
```

### Possible `status` values
- `queued`
- `running`
- `completed`
- `failed`

### Not Found (404)
```json
{
  "detail": "Ingestion job not found"
}
```

---

## 6) POST `/query`

Purpose:
- Retrieves relevant chunks and generates an answer with citations.
- If retrieval confidence is below threshold, returns `No official reference found.`

### Request Body
```json
{
  "question": "What is the citation rule?",
  "top_k": 3,
  "min_confidence": 0.0
}
```

Fields:
- `question` (string, required)
- `top_k` (integer, optional, default `5`, range `1-20`)
- `min_confidence` (float, optional, default `0.65`, range `0-1`)

### Response: Answer Path (200)
```json
{
  "status": "answer",
  "answer": "All responses must include document and section references. (Sample Policy, Section 2 Citation Requirement)",
  "citations": [
    {
      "document": "Sample Policy",
      "section": "Section 2 Citation Requirement",
      "page": 1,
      "confidence": 0.3111
    },
    {
      "document": "Sample Policy",
      "section": "Article 5 No Retrieval No Answer",
    3. `POST {{baseUrl}}/ingest` or `POST {{baseUrl}}/ingest-direct`
      "confidence": 0.3119
    }
  ]
}
```

### Response: No Reference Path (200)
```json
{
  "status": "no_reference",
  "answer": "No official reference found.",
  "citations": []
}
```

---

# Postman Quick Setup

## Environment Variables
Create a Postman environment with:
- `baseUrl = http://localhost:8000`

## Recommended Request Order
1. `GET {{baseUrl}}/health`
2. `GET {{baseUrl}}/db-check`
3. `POST {{baseUrl}}/ingest`
4. `GET {{baseUrl}}/ingest/{{job_id}}` until `completed`
5. `POST {{baseUrl}}/query`

## Postman Body (Ingest)
Use raw JSON:
```json
{
  "document_name": "Sample Policy",
  "source_path": "/app/sample_docs/sample_policy.txt",
  "force_reingest": true
}
```

## Postman Body (Query)
Use raw JSON:
```json
{
  "question": "What is the citation rule?",
  "top_k": 3,
  "min_confidence": 0.0
}
```

---

# Troubleshooting

## `.env` updates not taking effect
Use recreate (not restart):
```powershell
docker compose up -d --force-recreate fastapi
```

## No LLM answer but citations exist
- Query still works via fallback answer.
- Check FastAPI logs:
```powershell
docker compose logs -f fastapi
```

## Ingestion job stuck
- Check service logs
- Verify `source_path` exists inside container
- Recheck with `/ingest/{job_id}`

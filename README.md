# RAG Chatbot (FastAPI + pgvector)

This project uses a single backend stack: **FastAPI (Python)** with **PostgreSQL + pgvector** via Docker Compose.

## Quick Start

1. Make sure Docker Desktop is running.
2. From the project root, run:

```powershell
docker compose up --build -d
```

3. Verify services:

```powershell
docker compose ps
Invoke-RestMethod -Uri http://localhost:8000/health
Invoke-RestMethod -Uri http://localhost:8000/db-check
```

## Command Reference

For all day-to-day commands, see [commands.md](commands.md).

## Validation

Run end-to-end smoke validation:

```powershell
./scripts/smoke_test.ps1
```

## Environment Changes

When you change values in `.env`, recreate (not just restart) the FastAPI container:

```powershell
docker compose up -d --force-recreate fastapi
```

## Production Readiness Checklist

- Rotate API keys before deployment and keep real secrets only in `.env` (never commit).
- Keep `.env.example` as template-only placeholders.
- Set `LOG_LEVEL=INFO` (or `WARNING` in high-volume environments).
- Run smoke validation before release:

```powershell
./scripts/smoke_test.ps1
```

- Verify retrieval gate behavior with a strict threshold (`min_confidence` high).
- Confirm backups for PostgreSQL volume and test restore flow.
- Recreate FastAPI container after any `.env` change:

```powershell
docker compose up -d --force-recreate fastapi
```

## Stop / Reset

```powershell
docker compose down
# or full reset with fresh DB volume
docker compose down -v; docker compose up --build -d
```

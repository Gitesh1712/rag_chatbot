# RAG Chatbot - Simple Commands

## 1) Start Project

```powershell
docker compose up --build -d
```

## 2) Check Running Services

```powershell
docker compose ps
```

## 3) Check API Health

```powershell
Invoke-RestMethod -Uri http://localhost:8000/health
Invoke-RestMethod -Uri http://localhost:8000/db-check
```

## 4) Ingest a Sample Document

```powershell
$payload = '{"document_name":"Sample Policy","source_path":"/app/sample_docs/sample_policy.txt","force_reingest":true}'
Invoke-RestMethod -Uri http://localhost:8000/ingest -Method Post -ContentType application/json -Body $payload
```

## 5) Ask a Query

```powershell
$q = '{"question":"What is the citation rule?","top_k":3,"min_confidence":0.0}'
Invoke-RestMethod -Uri http://localhost:8000/query -Method Post -ContentType application/json -Body $q
```

## 6) Run Full Smoke Test

```powershell
./scripts/smoke_test.ps1
```

## 7) View Logs

```powershell
docker compose logs -f fastapi
```

## 8) After Changing .env

```powershell
docker compose up -d --force-recreate fastapi
```

## 9) Stop Project

```powershell
docker compose down
```

## 10) Full Reset (Clean DB)

```powershell
docker compose down -v; docker compose up --build -d
```

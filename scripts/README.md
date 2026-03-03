# Scripts

## Smoke Test

Run the end-to-end validation for ingestion + retrieval + threshold gate:

```powershell
./scripts/smoke_test.ps1
```

This script validates:
- ingestion job acceptance and completion
- chunk creation for sample documents
- positive query returns answer + citations
- strict-threshold query returns `No official reference found.`

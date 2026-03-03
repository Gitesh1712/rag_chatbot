$ErrorActionPreference = 'Stop'

function Assert-True {
    param(
        [bool]$Condition,
        [string]$Message
    )

    if (-not $Condition) {
        throw "ASSERTION FAILED: $Message"
    }
}

function Invoke-JsonPost {
    param(
        [string]$Uri,
        [string]$Body
    )

    return Invoke-RestMethod -Uri $Uri -Method Post -ContentType 'application/json' -Body $Body
}

function Wait-ForIngestCompletion {
    param(
        [int]$JobId,
        [int]$TimeoutSeconds = 90
    )

    $start = Get-Date
    while (((Get-Date) - $start).TotalSeconds -lt $TimeoutSeconds) {
        $job = Invoke-RestMethod -Uri "http://localhost:8000/ingest/$JobId"
        if ($job.status -eq 'completed') {
            return $job
        }
        if ($job.status -eq 'failed') {
            throw "Ingestion job $JobId failed: $($job.error)"
        }
        Start-Sleep -Seconds 2
    }

    throw "Timed out waiting for ingestion job $JobId"
}

function Wait-ForApiHealthy {
    param(
        [int]$TimeoutSeconds = 60
    )

    $start = Get-Date
    while (((Get-Date) - $start).TotalSeconds -lt $TimeoutSeconds) {
        try {
            $health = Invoke-RestMethod -Uri 'http://localhost:8000/health' -Method Get
            if ($health.status -eq 'healthy') {
                return
            }
        } catch {
            Start-Sleep -Seconds 2
        }
    }

    throw 'Timed out waiting for API health endpoint'
}

Write-Host 'Step 1: Ensure services are running...' -ForegroundColor Cyan
docker compose up -d | Out-Null
Wait-ForApiHealthy

$documents = @(
    @{ Name = 'Sample Policy'; Path = '/app/sample_docs/sample_policy.txt' },
    @{ Name = 'Compliance Manual'; Path = '/app/sample_docs/compliance_manual.txt' },
    @{ Name = 'Operations Circular'; Path = '/app/sample_docs/operations_circular.txt' }
)

Write-Host 'Step 2: Queue ingestion jobs...' -ForegroundColor Cyan
foreach ($doc in $documents) {
    $payload = @{
        document_name = $doc.Name
        source_path = $doc.Path
        force_reingest = $true
    } | ConvertTo-Json -Compress

    $resp = Invoke-JsonPost -Uri 'http://localhost:8000/ingest' -Body $payload
    Assert-True ($resp.status -eq 'accepted') "Ingest request not accepted for $($doc.Name)"
    Assert-True ($resp.job_id -gt 0) "Invalid job id for $($doc.Name)"

    $job = Wait-ForIngestCompletion -JobId $resp.job_id
    Assert-True ($job.total_chunks -gt 0) "No chunks processed for $($doc.Name)"
}

Write-Host 'Step 3: Query positive path...' -ForegroundColor Cyan
$positive = Invoke-JsonPost -Uri 'http://localhost:8000/query' -Body '{"question":"What is the citation requirement?","top_k":3,"min_confidence":0.0}'
Assert-True ($positive.status -eq 'answer') 'Expected answer status for positive query'
Assert-True ($positive.citations.Count -gt 0) 'Expected citations in positive query response'

Write-Host 'Step 4: Query threshold gate...' -ForegroundColor Cyan
$negative = Invoke-JsonPost -Uri 'http://localhost:8000/query' -Body '{"question":"random-noise-xyz","top_k":3,"min_confidence":0.99}'
Assert-True ($negative.status -eq 'no_reference') 'Expected no_reference status for high-threshold query'
Assert-True ($negative.answer -eq 'No official reference found.') 'Expected exact no-reference message'

Write-Host 'Step 5: Verify database rows...' -ForegroundColor Cyan
$rowCountOutput = docker compose exec -T postgres psql -U rag_user -d rag_db -t -A -c "SELECT COUNT(*) FROM document_chunks WHERE document IN ('Sample Policy','Compliance Manual','Operations Circular');"
$rowCount = [int]($rowCountOutput.Trim())
Assert-True ($rowCount -ge 6) 'Expected at least 6 chunks across sample documents'

Write-Host 'Smoke test passed ✅' -ForegroundColor Green

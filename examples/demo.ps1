# Demo script for recording docs/demo.gif
# Prereq: docker compose up --build --scale worker=3

$base = "http://localhost:8000"

$workflow = @{
  name = "etl_pipeline_demo"
  description = "ETL demo for GIF"
  tasks = @(
    @{ name = "extract"; handler = "etl.extract"; params = @{ source = "customers.csv"; count = 3; sleep_seconds = 1 } },
    @{ name = "transform"; handler = "etl.transform"; depends_on = @("extract"); params = @{ factor = 2; sleep_seconds = 1; records = @(@{id=1;value=10},@{id=2;value=20}) } },
    @{ name = "load"; handler = "etl.load"; depends_on = @("transform"); params = @{ destination = "warehouse"; sleep_seconds = 1; records = @(@{id=1;value=20},@{id=2;value=40}) } },
    @{ name = "notify"; handler = "notify.log"; depends_on = @("load"); params = @{ channel = "console"; message = "ETL finished" } }
  )
} | ConvertTo-Json -Depth 10

Write-Host "Registering workflow..."
$wf = Invoke-RestMethod -Method Post -Uri "$base/workflows" -ContentType "application/json" -Body $workflow
Write-Host "Workflow ID: $($wf.id)"

Write-Host "Starting run..."
$run = Invoke-RestMethod -Method Post -Uri "$base/runs" -ContentType "application/json" -Body (@{ workflow_id = $wf.id; params = @{} } | ConvertTo-Json)
Write-Host "Run ID: $($run.id)"

for ($i = 0; $i -lt 20; $i++) {
  Start-Sleep -Seconds 1
  $detail = Invoke-RestMethod -Method Get -Uri "$base/runs/$($run.id)"
  $statuses = ($detail.task_runs | ForEach-Object { "$($_.task_name)=$($_.status)" }) -join " "
  Write-Host "[$i] run=$($detail.status)  $statuses"
  if ($detail.status -in @("succeeded", "failed", "canceled")) { break }
}

Write-Host "Final run detail:"
$detail | ConvertTo-Json -Depth 10

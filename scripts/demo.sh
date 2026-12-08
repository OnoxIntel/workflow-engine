#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

# Demo: register a workflow, start a run, and poll status.
# Prereq: stack running (./scripts/start.sh or ./scripts/start-scaled.sh)

BASE_URL="${BASE_URL:-http://localhost:8000}"

echo "Registering workflow..."
WORKFLOW_ID=$(curl -s -X POST "$BASE_URL/workflows" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "etl_pipeline_demo",
    "description": "ETL demo",
    "tasks": [
      {"name": "extract", "handler": "etl.extract", "params": {"source": "customers.csv", "count": 3, "sleep_seconds": 1}},
      {"name": "transform", "handler": "etl.transform", "depends_on": ["extract"], "params": {"factor": 2, "sleep_seconds": 1, "records": [{"id":1,"value":10},{"id":2,"value":20}]}},
      {"name": "load", "handler": "etl.load", "depends_on": ["transform"], "params": {"destination": "warehouse", "sleep_seconds": 1, "records": [{"id":1,"value":20},{"id":2,"value":40}]}},
      {"name": "notify", "handler": "notify.log", "depends_on": ["load"], "params": {"channel": "console", "message": "ETL finished"}}
    ]
  }' | python -c "import sys,json; print(json.load(sys.stdin)['id'])")

echo "Workflow ID: $WORKFLOW_ID"

echo "Starting run..."
RUN_ID=$(curl -s -X POST "$BASE_URL/runs" \
  -H "Content-Type: application/json" \
  -d "{\"workflow_id\":\"$WORKFLOW_ID\",\"params\":{}}" | python -c "import sys,json; print(json.load(sys.stdin)['id'])")

echo "Run ID: $RUN_ID"

for i in $(seq 1 20); do
  sleep 1
  STATUS=$(curl -s "$BASE_URL/runs/$RUN_ID" | python -c "import sys,json; d=json.load(sys.stdin); ts=' '.join([t['task_name']+'='+t['status'] for t in d['task_runs']]); print(d['status']+'|'+ts)")
  echo "[$i] $STATUS"
  case "$STATUS" in
    succeeded*|failed*|canceled*) break ;;
  esac
done

echo "Final run detail:"
curl -s "$BASE_URL/runs/$RUN_ID"

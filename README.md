# Fluxckore Workflow Engine

A lightweight workflow orchestration engine that executes DAG-based task pipelines with retries, parallel workers, and run-level observability.

It lets you register a workflow (JSON/YAML), launch runs, fan out tasks across multiple workers, and inspect task state/latency through a control API.

## What it does

- **DAG workflows**: tasks + dependencies, with cycle detection and topological scheduling.
- **Parallel execution**: ready tasks run concurrently when dependencies are satisfied.
- **Retries & timeouts**: per-task retry policy (exponential backoff) and execution timeout.
- **Resumable runs**: resume a failed run without re-executing tasks that already succeeded.
- **Distributed workers**: API + workers are separate processes; workers scale horizontally.
- **Observability**: structured JSON logs (`run_id`, `task_id`) and metrics endpoints.

## Architecture

```mermaid
flowchart LR
    U[Client / UI] -->|REST| API[FastAPI Control Plane]
    API -->|workflow + run state| PG[(PostgreSQL)]
    API -->|enqueue ready tasks| R[(Redis Queue)]
    R -->|BLPOP task| W1[Worker 1]
    R -->|BLPOP task| W2[Worker 2]
    R -->|BLPOP task| WN[Worker N]
    W1 -->|claim + update status| PG
    W2 -->|claim + update status| PG
    WN -->|claim + update status| PG
    W1 -->|schedule next tasks| R
    W2 -->|schedule next tasks| R
    WN -->|schedule next tasks| R
    API -->|/metrics| M[Metrics JSON / Prometheus]
```

## Quick start

### 1) Run everything with Docker

```bash
docker compose up --build
```

Services:
- API: `http://localhost:8000`
- Frontend: `http://localhost:3000`
- PostgreSQL: `localhost:5432`
- Redis: `localhost:6379`

Health check:

```bash
curl http://localhost:8000/health
```

### 2) Scale workers (distributed execution)

```bash
docker compose up --build --scale worker=3
```

This starts 3 worker containers consuming from the same Redis queue. The database-backed atomic claim prevents double execution.

## Demo: register and run a workflow

### Register the ETL example

```bash
curl -X POST http://localhost:8000/workflows \
  -H "Content-Type: application/json" \
  -d @examples/etl_pipeline.yaml
```

> If your shell does not send YAML as JSON automatically, use the JSON form below.

JSON example:

```bash
curl -X POST http://localhost:8000/workflows \
  -H "Content-Type: application/json" \
  -d '{
    "name": "etl_pipeline",
    "description": "Simple ETL demo",
    "tasks": [
      {"name": "extract", "handler": "etl.extract", "params": {"source": "customers.csv", "count": 3}},
      {"name": "transform", "handler": "etl.transform", "depends_on": ["extract"], "params": {"factor": 2, "records": [{"id":1,"value":10}]}},
      {"name": "load", "handler": "etl.load", "depends_on": ["transform"], "params": {"destination": "warehouse", "records": [{"id":1,"value":20}]}},
      {"name": "notify", "handler": "notify.log", "depends_on": ["load"], "params": {"message": "ETL finished"}}
    ]
  }'
```

### Launch a run

```bash
curl -X POST http://localhost:8000/runs \
  -H "Content-Type: application/json" \
  -d '{"workflow_id":"<WORKFLOW_ID>","params":{}}'
```

### Inspect run status and task timeline

```bash
curl http://localhost:8000/runs/<RUN_ID>
```

### Retry a failed run (resume without re-running succeeded tasks)

```bash
curl -X POST http://localhost:8000/runs/<RUN_ID>/resume
```

### Metrics

```bash
curl http://localhost:8000/metrics
curl http://localhost:8000/metrics/prometheus
```

## Demo (GIF)

![Workflow run demo](docs/demo.gif)

To record a real end-to-end demo (recommended for portfolio), capture this flow with ScreenToGif/ffmpeg:
1. `docker compose up --build --scale worker=3`
2. Register `examples/etl_pipeline.yaml`
3. Launch a run
4. Open `http://localhost:3000` and show the task timeline
5. (Optional) trigger a failing task and click **Retry failed tasks** / call `POST /runs/{id}/resume`

## API

| Method | Endpoint | Description |
|---|---|---|
| POST | `/workflows` | Register a workflow definition |
| GET | `/workflows` | List workflows |
| GET | `/workflows/{id}` | Get workflow |
| POST | `/runs` | Start a run |
| GET | `/runs` | List runs |
| GET | `/runs/{id}` | Run detail + task timeline |
| POST | `/runs/{id}/pause` | Pause a run |
| POST | `/runs/{id}/resume` | Resume failed/paused run (keeps succeeded tasks) |
| POST | `/runs/{id}/cancel` | Cancel a run |
| GET | `/metrics` | JSON metrics |
| GET | `/metrics/prometheus` | Prometheus text metrics |
| GET | `/health` | Health check |

## Workflow definition format

```yaml
name: etl_pipeline
description: Simple ETL demo
tasks:
  - name: extract
    handler: etl.extract
    retries: 2
    timeout_seconds: 30
    backoff_seconds: 1
    backoff_factor: 2
    params:
      source: customers.csv

  - name: transform
    handler: etl.transform
    depends_on: [extract]
    params:
      factor: 2

edges: [] # optional; depends_on is supported
```

## Design decisions

- **DAG validation before execution**: workflows are parsed and validated (duplicate names, missing deps, self-deps, cycles) before being stored.
- **PostgreSQL as source of truth**: workflows, runs, task state, and attempt history live in Postgres for durability and queryability.
- **Redis as ready queue**: workers consume ready tasks via `BLPOP`; delayed retries are stored in a Redis ZSET and moved when due.
- **No double execution with multiple workers**: workers claim tasks with an atomic DB transition (`pending -> running` where status is still pending). Only one worker wins the claim. Queue messages are at-least-once; claiming is idempotent.
- **Resume semantics**: resuming a failed/paused run resets only non-succeeded tasks to `pending` and keeps `succeeded` tasks intact.
- **Retries**: failures record an attempt, then either requeue with exponential backoff or mark the task terminally failed and skip downstream tasks.
- **Crash recovery**: stale running tasks (expired lease) can be re-queued by the worker maintenance loop.

## Project structure

```text
.
├── README.md
├── docker-compose.yml
├── examples/
│   ├── etl_pipeline.yaml
│   ├── retry_demo.yaml
│   └── llm_eval_pipeline.yaml
├── engine/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── mypy.ini
│   ├── alembic.ini
│   ├── alembic/
│   ├── app/
│   │   ├── main.py
│   │   ├── worker.py
│   │   ├── api/
│   │   ├── core/        # dag, scheduler, retry, orchestrator
│   │   ├── models/
│   │   └── schemas/
│   ├── handlers/
│   └── tests/
├── frontend/
└── .github/workflows/ci.yml
```

## Local development

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r engine/requirements.txt

# Run API (requires Postgres + Redis)
cd engine
alembic upgrade head
uvicorn engine.app.main:app --reload

# Run worker (separate terminal)
python -m engine.app.worker
```

## Tests & quality

```bash
ruff check engine
mypy --config-file engine/mypy.ini --explicit-package-bases engine/app engine/handlers
pytest -q engine/tests
```

The test suite covers DAG validation (cycles/unknown deps/duplicates), topological readiness, retry policy, resume behavior (succeeded tasks are not re-run), and atomic task claiming.

## Notes

- The frontend is a minimal React + TypeScript panel for run inspection.
- Built-in demo handlers live in `engine/handlers/` (`etl.*`, `notify.log`, `llm_eval.score`, `demo.flaky`).
- For a real production deployment, add auth, stronger lease heartbeats, observability exporters, and a managed migration pipeline.

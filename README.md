<div align="center">
  <img width="900" src="assets/banner.svg" alt="Workflow Engine">
</div>

<p align="center">
  A workflow engine that runs DAG-based task pipelines with retries, parallel workers, and run-level observability.
  <br>
  <sub>Evolved from Fluxckore.</sub>
</p>

<p align="center">
  <a href="https://github.com/OnoxIntel/workflow-engine/actions/workflows/ci.yml"><img src="https://github.com/OnoxIntel/workflow-engine/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat&logo=python&logoColor=white" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/Docker-Compose-2496ED?style=flat&logo=docker&logoColor=white" alt="Docker Compose">
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> | <a href="#api">API</a> | <a href="#design-decisions">Design decisions</a> | <a href="#local-development">Local development</a>
</p>

<p align="center">
  <img width="900" src="docs/demo.gif" alt="Workflow run demo">
</p>

## Features

- Register workflows as JSON/YAML (tasks, dependencies, edges)
- Validate DAGs before execution (cycles, missing deps, duplicates, self-deps)
- Run ready tasks in parallel across multiple workers
- Retry failed tasks with configurable backoff and per-task timeout
- Resume failed or paused runs without re-running succeeded tasks
- Inspect run state, task timeline, and metrics through a REST API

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

Run the full stack (API, workers, PostgreSQL, Redis, frontend):

```bash
docker compose up --build
```

Services:

- API: `http://localhost:8000`
- Frontend: `http://localhost:3000`
- PostgreSQL: `localhost:5432`
- Redis: `localhost:6379`

Scale workers:

```bash
docker compose up --build --scale worker=3
```

The database-backed atomic claim prevents the same task from being executed twice when multiple workers are running.

## Usage

Register a workflow:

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

Start a run:

```bash
curl -X POST http://localhost:8000/runs \
  -H "Content-Type: application/json" \
  -d '{"workflow_id":"<WORKFLOW_ID>","params":{}}'
```

Inspect the run:

```bash
curl http://localhost:8000/runs/<RUN_ID>
```

Resume a failed or paused run (succeeded tasks are kept):

```bash
curl -X POST http://localhost:8000/runs/<RUN_ID>/resume
```

<details>
<summary>Demo script (PowerShell)</summary>

`examples/demo.ps1` registers a workflow, starts a run, and polls status until it finishes:

```powershell
powershell -ExecutionPolicy Bypass -File .\examples\demo.ps1
```

</details>

## API

| Method | Endpoint | Description |
|---|---|---|
| POST | `/workflows` | Register a workflow definition |
| GET | `/workflows` | List workflows |
| GET | `/workflows/{id}` | Get a workflow |
| POST | `/runs` | Start a run |
| GET | `/runs` | List runs |
| GET | `/runs/{id}` | Run detail and task timeline |
| POST | `/runs/{id}/pause` | Pause a run |
| POST | `/runs/{id}/resume` | Resume a failed or paused run |
| POST | `/runs/{id}/cancel` | Cancel a run |
| GET | `/metrics` | Metrics (JSON) |
| GET | `/metrics/prometheus` | Metrics (Prometheus text) |
| GET | `/health` | Health check |

## Workflow definition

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

Example workflows are in [`examples/`](examples/) (`etl_pipeline.yaml`, `retry_demo.yaml`, `llm_eval_pipeline.yaml`).

## Design decisions

- **DAG validation before execution.** Workflows are parsed and validated before being stored (duplicate names, missing deps, self-deps, cycles).
- **PostgreSQL for state.** Workflows, runs, task state, and attempt history live in Postgres.
- **Redis for ready tasks.** Workers consume ready tasks via `BLPOP`; delayed retries are stored in a Redis ZSET and moved when due.
- **Atomic claim for worker safety.** Queue delivery is at-least-once, but a task is executed only when a worker wins the DB transition `pending -> running`. This avoids double execution with `--scale worker=3`.
- **Resume keeps succeeded tasks.** Resuming a failed or paused run resets only non-succeeded tasks to `pending`.
- **Retry and failure handling.** Failures record an attempt, then requeue with backoff or mark the task failed and skip downstream tasks.
- **Crash recovery.** Stale running tasks (expired lease) can be re-queued by the worker maintenance loop.

## Project structure

```text
.
├── docker-compose.yml
├── examples/
├── engine/
│   ├── Dockerfile
│   ├── alembic/
│   ├── app/
│   │   ├── api/          # FastAPI routes
│   │   ├── core/         # DAG, scheduler, retry, orchestrator
│   │   ├── models/       # SQLAlchemy models
│   │   ├── schemas/      # Pydantic schemas
│   │   ├── main.py
│   │   └── worker.py
│   ├── handlers/         # built-in demo handlers
│   └── tests/
├── frontend/             # React + TypeScript run panel
└── .github/workflows/ci.yml
```

## Scripts

| Script | Linux/macOS | Windows | Purpose |
|---|---|---|---|
| Install Docker | `sudo ./scripts/install-docker.sh` | `scripts\install-docker.bat` (Admin) | Install Docker/Compose |
| Setup + run | `./scripts/setup-and-run.sh` | `scripts\setup-and-run.bat` | Check Docker, then start the system |
| Start stack | `./scripts/start.sh` | `scripts\start.bat` | Build and start all services |
| Start scaled | `./scripts/start-scaled.sh` | `scripts\start-scaled.bat` | Start with 3 workers |
| Stop stack | `./scripts/stop.sh` | `scripts\stop.bat` | Stop services |
| Run demo | `./scripts/demo.sh` | `scripts\demo.bat` | Register and run the demo workflow |
| Run checks | `./scripts/test.sh` | `scripts\test.bat` | Ruff, mypy, pytest |

## Local development

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r engine/requirements.txt
```

Run the API (requires PostgreSQL and Redis):

```bash
cd engine
alembic upgrade head
uvicorn engine.app.main:app --reload
```

Run a worker in a separate terminal:

```bash
python -m engine.app.worker
```

## Tests

```bash
ruff check engine
mypy --config-file engine/mypy.ini --explicit-package-bases engine/app engine/handlers
python -m pytest -q engine/tests
```

The test suite covers DAG validation (cycles, unknown deps, duplicates), topological readiness, retry policy, resume behavior (succeeded tasks are not re-run), and atomic task claiming.

<div align="center">
  <sub><a href="https://github.com/OnoxIntel/workflow-engine">Repository</a> | <a href="https://github.com/OnoxIntel/workflow-engine/actions/workflows/ci.yml">CI</a></sub>
</div>

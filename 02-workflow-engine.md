# Proyecto 2 — Workflow Engine (evolución de Fluxckore)

> **Por qué este proyecto:** evoluciona tu proyecto real existente (Fluxckore) a un sistema serio de orquestación de tareas — demuestra ownership de código propio y madurez de ingeniería.
> **Nivel:** Early-career, complejidad media-alta (construible en sesiones cortas con IA)
> **Meta:** Cubrir las skills de "distributed systems, containers, IaC, load balancers, observability" con evidencia verificable.

---

## 1. Skills cubiertas (mapeo vacante → proyecto)

| Skill de la vacante | Dónde se aplica aquí |
|---|---|
| Python | Engine principal |
| Distributed systems | Orquestador + workers desacoplados, colas, idempotencia |
| Containerization | Docker: orquestador + workers como contenedores separados |
| Databases | PostgreSQL (estado de workflows) + Redis (cola) |
| Load balancers | Nginx/ALB frente a la API de control |
| IaC + AWS | Docker Compose (local) + AWS CDK o ECS para producción |
| CI/CD | GitHub Actions: tests + build + push a registry |
| Git | Commits limpios, tags de versión, changelog |
| System design | README con diagrama de arquitectura y decisiones |
| API | API REST de control (crear/pausar/inspeccionar workflows) |
| Monitoring | Métricas de latencia por task (¡alineado con PainHunter!) |
| React/TypeScript | (Opcional) panel web mínimo — si no, el Proyecto 1 ya lo cubre |

---

## 2. Descripción del producto

Motor ligero de ejecución de workflows: **defines un DAG de tareas y el motor lo ejecuta con reintentos, paralelismo y métricas**.

Caso de uso demostrable: `pipeline de ETL → validar → transformar → notificar`, o `pipeline de evaluación LLM` (que conecta con el Proyecto 1).

### Conceptos clave
- **Workflow:** definición JSON/YAML de nodos y dependencias (DAG)
- **Task:** unidad de trabajo con handler registrado en Python
- **Run:** ejecución concreta de un workflow, con estado por nodo
- **Retry policy:** reintentos con backoff exponencial y límite
- **Idempotency:** re-ejecutar una task no duplica efectos

---

## 3. Requisitos funcionales

### F1 — Definición de workflows
- Registrar workflows desde JSON/YAML: `{name, tasks[], edges[]}`
- Validación de DAG (detectar ciclos, referencias rotas)
- Variables/parámetros de entrada y pasados entre nodos

### F2 — Motor de ejecución
- Ejecutar nodos **en paralelo** respetando dependencias (topological order + cola de listos)
- Estados por task: `pending → running → succeeded | failed | skipped`
- Reintentos con backoff configurable por task
- **Timeout** por task
- Reanudar un run fallido desde donde falló (no re-ejecutar lo succeeded)

### F3 — API de control
- `POST /workflows` — registrar
- `POST /runs` — lanzar
- `GET /runs/{id}` — estado + timeline de tasks
- `POST /runs/{id}/pause|resume|cancel`
- `GET /metrics` — latencias, éxitos, fallos

### F4 — Persistencia
- PostgreSQL: workflows, runs, task attempts
- Redis: cola de tareas listos para workers
- Migraciones con Alembic

### F5 — Observabilidad (¡aquí entra PainHunter!)
- Métricas por task: duración, reintentos, tasa de fallo
- Endpoint `/metrics` en formato Prometheus (o JSON para el panel)
- Logs estructurados (JSON) con `run_id` y `task_id` en cada línea

### F6 — Panel web mínimo (React + TypeScript, opcional pero recomendado)
- Lista de runs con estado (badge de color)
- Detalle: timeline visual de tasks (librería tipo Gantt o tabla)
- Botón "retry failed tasks"

---

## 4. Requisitos no funcionales

- **Docker:** `docker compose up` levanta API + worker(s) + Postgres + Redis + frontend
- **Escala de workers:** `docker compose up --scale worker=3` debe funcionar (múltiples workers, un solo orquestador) → evidencia de distributed systems
- **Tests:** pytest con tests de la lógica DAG (ciclos, paralelismo, retries, idempotencia) — mínimo 15 tests
- **Lint/type:** mypy strict + ruff
- **CI:** GitHub Actions — lint → mypy → tests → build imágenes → (opcional) push a GHCR
- **Documentación:** README en inglés con diagrama Mermaid, decisiones de diseño y GIF demo

---

## 5. Infraestructura (opcional pero diferenciador)

Nivel mínimo:
```
docker-compose.yml   # local completo
infra/               # AWS CDK o ECS task definitions
```

Nivel ideal (elige según tiempo):
- **Opción A:** ECS Fargate (orquestador) + ECS workers + ALB + RDS + ElastiCache (Redis)
- **Opción B:** solo Docker Compoce + documentar en el README "cómo se desplegaría en AWS" con diagrama

> Si vas corto de tiempo: Opción B es aceptable — el Proyecto 1 ya cubre CDK en profundidad.

---

## 6. Estructura del repo

```
fluxckore-engine/
├── README.md                # inglés, diagrama Mermaid, GIF demo
├── engine/
│   ├── app/
│   │   ├── main.py          # FastAPI control plane
│   │   ├── api/             # routers
│   │   ├── core/            # dag.py, scheduler.py, retry.py
│   │   ├── models/          # SQLAlchemy
│   │   ├── schemas/         # Pydantic
│   │   └── worker.py        # worker loop (separado del API)
│   ├── handlers/            # tasks de ejemplo (etl_demo, notify, llm_eval)
│   ├── tests/
│   │   ├── test_dag.py
│   │   ├── test_scheduler.py
│   │   └── test_retry.py
│   ├── mypy.ini
│   └── requirements.txt
├── frontend/                # React + TS (panel de runs)
├── examples/                # 2-3 workflows de ejemplo en YAML
├── docker-compose.yml
├── infra/                   # (opcional) CDK
└── .github/workflows/ci.yml
```

---

## 7. Hitos (para avanzar en sesiones cortas)

| # | Hito | Entregable | Estimado* |
|---|------|-----------|-----------|
| 1 | DAG core | parser + validación + topological sort + tests | 1 sesión |
| 2 | Motor | scheduler con cola, estados, retries, timeouts | 1-2 sesiones |
| 3 | API + DB | FastAPI CRUD + Alembic + Postgres | 1 sesión |
| 4 | Workers Docker | worker separado + `--scale worker=3` funcionando | 1 sesión |
| 5 | Métricas + logs | endpoint /metrics + logs estructurados | media sesión |
| 6 | Tests + CI | pytest completo + GitHub Actions verde | 1 sesión |
| 7 | Frontend | panel de runs (puede ser mínimo) | 1 sesión |
| 8 | README final | diagrama, GIF demo, ADRs, setup | media sesión |

*Construyendo conmigo en OpenCode; sin IA, multiplica ×4-5.

---

## 8. Criterios de aceptación (definition of done)

- [ ] `docker compose up` levanta todo desde cero
- [ ] `docker compose up --scale worker=3` ejecuta un workflow con 3 workers
- [ ] Un workflow con nodo fallido reintenta según policy y termina
- [ ] Reanudar un run fallido NO re-ejecuta nodos succeeded
- [ ] Se detecta un DAG con ciclo y se rechaza con error claro
- [ ] CI verde (lint + mypy + tests)
- [ ] README en inglés con diagrama + GIF de un run
- [ ] Puedes explicar: ¿cómo evitas ejecución doble con múltiples workers? (idempotencia/locks)

---

## 9. Preparación para entrevista (documenta mientras construyes)

1. ¿Cómo planificas la ejecución paralela respetando dependencias?
2. ¿Qué pasa si un worker muere a mitad de task? (reentrega, idempotencia)
3. ¿Por qué Postgres para estado y Redis para la cola?
4. ¿Cómo decides el backoff y el máximo de reintentos?
5. ¿Cómo detectas un cuello de botella? → conecta con PainHunter y bottleneck profiling

---

## 10. Skills del CV que refuerza

Python · Go (si añades algún handler en Go) · Docker · PostgreSQL · Redis · CI/CD · MyPy strict · Microservices · Webhooks · **Sistemas distribuidos** · **Observabilidad/latencia** (evolución de PainHunter) · API REST · Open source (puedes publicarlo como repo propio madurado de Fluxckore)

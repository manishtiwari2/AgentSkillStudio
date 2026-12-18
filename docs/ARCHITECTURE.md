# Architecture and Data Model

AgentSkill Studio is a modular monolith to keep local operation low-friction while separating domain responsibilities.

## Packages

- `app.api` / `app.main`: versioned HTTP boundary and request validation.
- `app.core`: configuration, database session, safe YAML/path/secret helpers, errors.
- `app.models`: normalized SQLAlchemy model layer.
- `app.schemas`: Pydantic API contracts.
- `app.services.registry`: skill CRUD/import/version handling.
- `app.services.recommender`: no-LLM metadata ranking and selection reasons.
- `app.providers`: provider interface and HTTP adapters.
- `app.sandbox`: ephemeral code execution with Docker/local backends.
- `app.evaluation`: metric aggregation, denominators, comparison deltas.
- `app.services.benchmark`: paired experiment orchestration and report persistence.
- `app.services.jobs`: bounded in-process async dispatch, status durability via SQL rows, and cooperative cancellation flags (not a distributed queue).
- `app.services.optimizer`: candidate generation, review, publication/rollback.
- `app.workers`: Celery configuration and starter worker task for future distributed execution.

## Persistence model

`Category` → `Skill` → immutable `SkillVersion`. A version contains portable Markdown, parsed frontmatter, checksum, status, and optional parent. Platform-only details and benchmark scores are separate.

`BenchmarkTask` → `BenchmarkExperiment` → `BenchmarkRun`. An experiment stores provider/model/repetition/split/budget config; each run stores condition, status, metrics, usage, cost, output, error, and environment. `BenchmarkReport` stores the summarized reproducible comparison. `AgentExecution` and `ExecutionLog` store manual playground activity. `OptimizationCandidate` links a source version to a proposed body and review decision.

Provider credentials are sourced from the environment. Output and error persistence uses best-effort credential redaction.

## Evaluation fairness

The paired loop shares provider/model, task prompt, test fixture, timeout, and sandbox mode. Only the selected skill text differs. Runs are serial in current MVP to avoid concurrency resource interference. For stochastic providers, use multiple repetitions and held-out tasks. The baseline and assisted outputs are persisted, including failure/timeouts. Costs are estimates only where a reliable rate table exists; otherwise zero means "not estimated," not free.

## Deployment profiles

- **Local:** SQLite, process-local benchmark dispatcher, mock provider, and a Docker or local execution backend. The mock workflow runs offline. Use local execution only for trusted code.
- **Compose:** PostgreSQL, Redis, API, and Vite. Benchmark jobs use the same process-local dispatcher; Celery is available as a starting point for future durable workers. Compose avoids mounting the host Docker socket.
- **Hosted future:** authentication, API gateway quotas, stronger sandboxing, queue-backed task orchestration, backups, managed secret store, database migration-only schema changes.

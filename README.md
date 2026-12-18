# AgentSkill Studio

**Developer Agent Skills & Evaluation Platform** · MIT license

> Reusable, portable agent skills are useful only when we can show that they help. AgentSkill Studio combines an open `SKILL.md` registry with a reproducible benchmark engine that compares an agent on the same task **with and without** a skill, using executable tests as the primary outcome.

AgentSkill Studio is a local-first modular monolith. It can run offline using its deterministic mock provider. Mock results are labeled **demonstration**; they are not results from a real model. Real provider adapters are opt-in and require your own API key.

## Problem and differentiator

Coding agents often repeat the same reasoning mistakes, omit edge cases, and skip verification. Skills can standardize workflows, but a longer instruction is not automatically a better instruction. AgentSkill Studio stores portable instructions and evaluates their effect under controlled conditions:

- **Baseline:** task with no additional skill.
- **Skill-assisted:** same task, provider, model, tool permissions, sandbox timeout, tests, and environment record, with one selected skill version.
- **Primary measures:** executable test success and task success. Also records token usage, latency, estimated cost, retries, test output, failures, timeouts, provider/model, skill version, and environment details.
- **Repeated trials:** supports up to ten repetitions per API/CLI experiment. Failed, timed-out, and incomplete runs are retained and count in reported denominators.
- **No fabricated scorecards:** dashboard statistics are computed from persisted `benchmark_runs`. Before runs exist, it shows an empty state rather than sample metrics.

## Feature set

- **Portable skill registry:** 10 validated `SKILL.md` packages, versioned and categorized, with examples, failure scenarios, acceptance criteria, and optional supporting files.
- **Progressive disclosure:** parse frontmatter first, full Markdown instructions on selection, supporting references on demand.
- **Recommendations:** fast keyword + metadata ranking with transparent match reasons; no LLM call required.
- **Execution:** provider interface with Mock, OpenAI, Anthropic, Gemini, and Ollama adapters; captures output, token usage, latency, and cost field.
- **Evaluation:** baseline vs skill-assisted paired experiments, test harness, run storage, and metric comparison.
- **Sandbox:** Docker runner uses non-root, no network, read-only workspace mount, CPU/memory/PID limits, dropped capabilities, timeout, output cap, and cleanup. A local fallback is available for trusted local development only.
- **Optimization:** heuristic review candidates, benchmarkable/versioned proposals, explicit human approval before publish, and rollback.
- **Developer UX:** CLI + web dashboard for registry, editor, playground, benchmarks, comparisons, logs, provider settings, and optimization queue.
- **API:** FastAPI + generated OpenAPI docs at `/docs`.

## Architecture

```mermaid
flowchart LR
  U[Developer task] --> R[Skill recommendation]
  R --> L[Progressive skill loading]
  L --> A[Provider adapter]
  A --> S[Restricted sandbox]
  S --> T[Executable tests]
  T --> E[Evaluation metrics]
  E --> DB[(PostgreSQL / SQLite)]
  DB --> D[React dashboard]
  DB --> O[Optimization candidates]
  O --> H[Human approval]
  H --> V[New immutable skill version]
```

```mermaid
sequenceDiagram
  participant D as Developer
  participant API as FastAPI
  participant P as Provider adapter
  participant S as Sandbox
  participant DB as Database
  D->>API: POST benchmark (task, skill version, repeats)
  loop each repetition
    API->>P: task prompt (baseline)
    P-->>API: generated output + usage
    API->>S: run exact fixture tests
    S-->>API: exit code, output, duration
    API->>DB: persist baseline, including failures
    API->>P: same task + selected skill
    P-->>API: generated output + usage
    API->>S: run same fixture tests + budget
    S-->>API: exit code, output, duration
    API->>DB: persist assisted run, including failures
  end
  API->>DB: persist paired report + environment config
  API-->>D: absolute and relative differences
```

```mermaid
flowchart TD
  A[Input task] --> B{Skill chosen?}
  B -- no --> C[Baseline prompt]
  B -- yes --> D[Validate and load skill]
  D --> E[Advisory skill prompt section]
  C --> F[Provider invocation]
  E --> F
  F --> G[Capture output / usage]
  G --> H[Sandbox tests]
  H --> I[Persist status, metrics, logs]
```

### Technology

- UI: React 18, TypeScript, Vite, custom dark responsive styles, Lucide icons
- API: Python 3.10+, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic
- Storage: PostgreSQL 16 in Compose; SQLite for local no-setup development
- Jobs: Celery + Redis module included; API stays usable in local inline mode
- CLI: Typer
- Tests: pytest; Vitest configured; Playwright-ready structure
- Runtime: Docker Compose

## Quick start (local, no Docker required)

Requirements: Python 3.10+, Node 20+.

```bash
# Terminal 1 — API
cd backend
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
export SANDBOX_BACKEND=local    # PowerShell: $env:SANDBOX_BACKEND = 'local'
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# Terminal 2 — dashboard
cd frontend
npm ci
npm run dev -- --host 0.0.0.0
```

Open `http://localhost:5173`; API docs are `http://localhost:8000/docs`. On first startup the API creates the SQLite schema and seeds the bundled ten skills and benchmark tasks. For this local path, generated benchmark fixture code is executed by the **local fallback**, not isolated: only use trusted tasks and code.

### Docker Compose

```bash
cp .env.example .env
# Edit POSTGRES_PASSWORD before any non-local deployment.
docker compose up --build
```

Dashboard: `http://localhost:5173`; API: `http://localhost:8000`. Compose brings up Postgres, Redis, API, and Vite dashboard. The Docker sandbox additionally requires access to a Docker daemon and Docker CLI in the API runtime; Compose deliberately does **not** mount the host Docker socket. To enable sandboxed task runs in a trusted single-user installation, run the API directly on a host with Docker or configure a dedicated remote sandbox service. Never expose the Docker socket to the generated-code container.

For schema migration workflows: `cd backend && alembic upgrade head`. The app currently also uses SQLAlchemy `create_all` at startup for simple local bootstrapping; production schema changes should use Alembic and avoid mixing migration ownership.

## Environment configuration

Copy `.env.example`. Settings are loaded from environment; provider credentials are never stored in SQL.

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./agentskill_studio.db` | Use `postgresql+psycopg://...` for Postgres. |
| `OPENAI_API_KEY` | unset | Enable OpenAI adapter. |
| `ANTHROPIC_API_KEY` | unset | Enable Anthropic adapter. |
| `GEMINI_API_KEY` | unset | Enable Gemini adapter. |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Local Ollama endpoint. |
| `SANDBOX_BACKEND` | `auto` | `auto`, `docker`, or `local`; local is not a security boundary. |
| `SANDBOX_TIMEOUT_SECONDS` | `60` | Wall-clock cap for sandbox command. |
| `SANDBOX_MEMORY_MB` | `512` | Docker memory limit. |
| `SANDBOX_CPUS` | `1.0` | Docker CPU quota. |
| `RATE_LIMIT_PER_MINUTE` | `120` | In-process single-instance request cap. |

Provider costs are recorded as `0.0` when an adapter cannot reliably estimate cost from provider usage. This does not mean a real provider call is free. Check provider billing independently.

## CLI

Install editable from repository root:

```bash
pip install -e ./cli
agentskill-studio --help
agentskill-studio list
agentskill-studio search "python debugging"
agentskill-studio install debugging --dir .agent/skills
agentskill-studio create my-deploy-skill
agentskill-studio validate skills/debugging/SKILL.md
agentskill-studio run "Fix the off-by-one in pagination" --skill debugging --provider mock
agentskill-studio benchmark fix-off-by-one-pagination --skill debugging --repeats 3 --provider mock
agentskill-studio compare 1
agentskill-studio optimize debugging
agentskill-studio export debugging --output ./exports
```

Set `AGENTSKILL_STUDIO_API=http://localhost:8000/api/v1` to target a non-default API. CLI commands that need the registry require the API to be running; `init`, `create`, and local `validate` are file-oriented.

## Skill authoring tutorial

1. `agentskill-studio create my-skill` creates a folder with `SKILL.md`.
2. Keep portable frontmatter in the file: `name`, `description`, `version` (semver), category, triggers, language/framework hints, license.
3. Write task-focused instructions with workflow, examples, edge cases, and measurable validation criteria. Avoid generic filler.
4. Add fixtures/references in sibling files only when necessary; progressively disclose those details.
5. Run `agentskill-studio validate skills/my-skill/SKILL.md` and commit skill-specific tests/fixtures.
6. Import/publish via registry API; run both development and held-out benchmark tasks.
7. Open a contribution PR with the actual experiment report and limitations. A benchmark win on one task is not sufficient evidence to publish an optimization.

## API

Versioned base path: `/api/v1` (OpenAPI generated at `/docs`). Common endpoints:

| Method | Route | Purpose |
|---|---|---|
| GET/POST | `/skills` | List/search and create skills |
| GET | `/skills/{slug}` | Skill metadata, version history, portable body |
| POST | `/skills/validate` | Validate frontmatter and untrusted-content warnings |
| POST | `/skills/recommend` | Rank skills with reasons |
| GET | `/benchmark/tasks` | Available benchmark tasks |
| POST | `/benchmarks` | Queue paired experiment; returns HTTP 202 with experiment ID |
| GET | `/benchmarks`, `/benchmarks/{id}` | List/status/detail experiments |
| POST | `/benchmarks/{id}/cancel` | Request cooperative cancellation between conditions |
| GET | `/benchmarks/compare?experiment_id=N` | Stored comparison report |
| POST/GET | `/executions` | Execute task and list execution history |
| GET | `/executions/{id}` | Output and execution logs |
| GET | `/dashboard/stats` | Metrics calculated from stored runs only |
| GET | `/providers` | Provider configuration status (no credentials) |
| POST | `/skills/{slug}/optimize` | Create human-reviewed candidate |
| GET | `/optimization/candidates` | Candidate history |
| POST | `/optimization/candidates/{id}/decision` | approve/reject/publish/rollback |

Errors use `{ "error": { "code", "message", "details" } }`. Pagination uses `limit` + `offset`. Current release is single-user and does not implement authentication/authorization.

## Benchmark methodology

The `benchmarks` route queues work in a bounded, process-local thread pool and returns HTTP 202 immediately. Poll `GET /api/v1/benchmarks/{id}` for status, then fetch the report. `POST /api/v1/benchmarks/{id}/cancel` sets a cooperative cancellation flag checked between runs. An in-flight provider or sandbox call is not force-killed and must finish or time out first. Queued/running jobs interrupted by a server restart are marked failed; they are not automatically resumed. For multi-worker/durable deployments, wire this service to Celery/Redis before relying on queue semantics.

The worker executes both conditions serially for each repetition:

1. Builds baseline and skill-assisted prompts using the same task. Selected skill is explicitly delimited as advisory guidance and cannot override platform safety policy.
2. Calls the same provider/model for both.
3. Runs the same test files, command, sandbox backend and timeout.
4. Persists every run including errors/timeouts, usage, cost estimate, output, test logs, and environment configuration.
5. Aggregates per-condition means/success rates; returns absolute differences and percent changes where baseline denominator is nonzero, plus paired per-repetition deltas and deterministic percentile-bootstrap 95% intervals when at least two pairs exist. These intervals are descriptive (not significance tests) and unreliable with small samples.

Use repeated trials and held-out tasks for meaningful evaluation. Providers and models can be nondeterministic; a single run is only a smoke test. Test pass rate is based on pytest output when tests are present; test design is maintained by benchmark authors. LLM-as-judge is not used as primary evidence.

**Actual benchmark results:** No benchmark outcome is prefilled in the repository. Run the demo workflow below to generate a real persisted *mock-provider demonstration* result. The UI labels it as such. Real-provider outcomes must be generated with your own credentials and recorded under their actual provider/model.

## Reproducible demo workflow

With API running:

```bash
# Discover a relevant skill (keyword-ranked; no model call)
curl -s http://localhost:8000/api/v1/skills/recommend \
  -H 'Content-Type: application/json' \
  -d '{"task":"debug python pagination off by one", "top_k":3}'

# Run a paired benchmark (one baseline + one assisted run)
curl -s http://localhost:8000/api/v1/skills/debugging | python -m json.tool
agentskill-studio benchmark fix-off-by-one-pagination --skill debugging --repeats 1 --provider mock

# Inspect persisted dashboard metrics and experiment report
curl -s http://localhost:8000/api/v1/dashboard/stats | python -m json.tool
curl -s 'http://localhost:8000/api/v1/benchmarks/compare?experiment_id=1' | python -m json.tool
```

The built-in mock is deterministic, offline, and deliberately gives a weak baseline/correct skill-assisted implementation for selected fixture tasks. That supports reproducible plumbing tests but is **not a claim that a real LLM improved**.

## Tests and CI

```bash
cd backend
pip install -r requirements.txt
python -m pytest tests -q
cd ../frontend
npm ci
npm test
npm run build
```

CI validates all skill files, runs backend tests, builds frontend, and performs dependency vulnerability scanning. Paid credentials are not needed. Coverage is focused on core business logic; no 80% coverage claim is made until a coverage report is generated.

## Security limitations

- **Not multi-tenant ready:** no login, authz, CSRF/session model, tenant isolation, or shared-DB access controls. Keep bound to trusted local/dev network until implemented.
- **Sandbox caveat:** Docker adds meaningful defense-in-depth, but containers share the host kernel and are not a perfect hostile-code boundary. For public multi-tenant deployments use stronger isolation (gVisor/Kata/microVMs), hard quotas, and dedicated worker hosts. Local fallback runs as the current OS user and is unsafe for untrusted generated code.
- **Compose does not mount Docker socket.** Do not give generated code or untrusted API processes host Docker control.
- **Skill content is untrusted:** safe YAML parsing, path checks, size limits, advisory prompt delimitation, and prompt-injection heuristics are implemented; heuristics do not prove safety.
- **Rate limiting is process-local**, not a distributed quota. Add a reverse proxy/API gateway before multi-worker or public deployment.
- Provider keys are only read from environment; never put them in tasks, source files, images, or database. Log output passes a best-effort secret redactor.
- Dependency/image scanning in CI is useful but does not guarantee vulnerability-free software.
- Only trusted registry maintainers should import/publish skills in a shared environment. Human review is required for optimization publishing.

Read [SECURITY.md](SECURITY.md) before exposing any service. See [CONTRIBUTING.md](CONTRIBUTING.md) and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Repository layout

```text
AgentSkillStudio/
├── backend/app/{api,core,models,schemas,services,providers,sandbox,evaluation,workers}/
├── backend/migrations/       # Alembic schema history
├── backend/tests/            # API, metrics, parser/security, sandbox tests
├── cli/agentskill_studio/     # Typer CLI
├── frontend/src/              # React + TypeScript dashboard
├── skills/                    # 10 portable SKILL.md packages
├── benchmarks/                # Dataset/evaluator extension point
├── docker/                    # Backend image
├── docs/                      # Architecture and benchmark methodology
└── .github/workflows/         # CI checks
```

## Roadmap

- Harden task execution and integrate the Docker sandbox with a dedicated isolated worker service.
- Add robust provider pricing catalogs and tool-calling protocols per provider.
- Expand the public benchmark corpus with reviewed dev/held-out fixtures for the remaining skill domains.
- Implement authn/authz, audit history, and multi-tenant quotas before any hosted public deployment.
- Add optional semantic recommendation and statistical confidence intervals.
- Add Playwright E2E and richer test coverage reports.

## License

MIT — see [LICENSE](LICENSE).

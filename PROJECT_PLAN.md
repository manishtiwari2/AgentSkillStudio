# AgentSkill Studio — Project Plan

**Version:** 1.0 · **Date:** 2026-12-18 · **License:** MIT

## 1. Vision

AgentSkill Studio is an open-source ecosystem of reusable, tested, and optimized **Agent Skills**
that measurably improve AI coding agents. Its primary differentiator is an automated
evaluation engine that proves — with executable tests, not vibes — whether a skill
genuinely improves agent performance.

## 2. Architecture (modular monolith)

```
Developer Task
  → Skill Recommendation (keyword/metadata ranking, optional semantic)
  → Skill Loading (progressive disclosure: frontmatter → full body → references)
  → Agent Execution (provider-agnostic adapters: OpenAI, Anthropic, Gemini, Ollama, Mock)
  → Isolated Sandbox (Docker; local fallback executor when Docker is unavailable)
  → Automated Testing (pytest fixtures per benchmark task)
  → Performance Evaluation (success rate, pass rate, tokens, cost, latency, retries…)
  → Results Storage (PostgreSQL/SQLAlchemy; SQLite for local dev)
  → Dashboard (React) + Optimization Engine (human-approved version candidates)
```

### Key design decisions (ADRs)

| # | Decision | Rationale |
|---|----------|-----------|
| ADR-001 | Modular monolith, not microservices | Single-user local-first tool; simpler ops, still cleanly separated modules. |
| ADR-002 | SQLite fallback when `DATABASE_URL` is unset | Lets anyone run the full stack (incl. benchmarks) without provisioning Postgres. Postgres remains the production default in Docker Compose. |
| ADR-003 | Local fallback sandbox when Docker is unavailable | Keeps benchmarks verifiable on machines without Docker. Clearly labeled; Docker remains the recommended isolation. |
| ADR-004 | Mock provider is deterministic and labeled | Offline demos/tests without paid keys. Mock benchmark results are stored with `provider=mock` and labeled "demonstration" in the UI. |
| ADR-005 | Executable tests are the primary evaluation signal | LLM-as-judge is supplementary only (not implemented as a primary metric) to avoid bias. |
| ADR-006 | Bounded in-process benchmark executor for local MVP | Returns HTTP 202 and persists job status; cooperative cancellation is process-local. Celery/Redis is provisioned but is not yet wired to this execution path; multi-worker deployments require that durable queue integration. |
| ADR-007 | API keys only via environment variables | Never persisted to the database (security requirement). |

## 3. Database schema

- `categories` — skill categories.
- `skills` — portable skill identity (slug, name, description, category, author, license).
- `skill_versions` — immutable versions: semver, SKILL.md body, frontmatter JSON, checksum, status (`draft|published|deprecated`), parent version.
- `benchmark_tasks` — tasks with prompt, fixture files, test files, language, difficulty, split (`dev|heldout`).
- `benchmark_experiments` — one experiment = task × skill version × condition config.
- `benchmark_runs` — one run: condition (`baseline|skill_assisted`), provider, model, status, tokens, cost, latency, retries, metrics JSON, output, error.
- `agent_executions` — playground/manual executions with logs.
- `execution_logs` — timestamped log lines for executions/runs.
- `optimization_candidates` — proposed skill version changes, status (`proposed|approved|rejected|published`), benchmark delta.
- `benchmark_reports` — aggregated, reproducible report snapshots (JSON).

## 4. Phases & acceptance criteria

### Phase 1 — Foundation ✅
- [x] Repo skeleton, Docker Compose, FastAPI backend, React frontend scaffold
- [x] Skill spec (SKILL.md + YAML frontmatter) + validator
- [x] SQLAlchemy models + Alembic migrations + SQLite fallback

### Phase 2 — Core MVP ✅
- [x] 10 production-quality skills with examples, fixtures, failure scenarios, acceptance criteria
- [x] Skill registry API (CRUD, search, validate, import/export)
- [x] Recommendation engine (keyword/metadata ranking + explanation)
- [x] CLI (`agentskill-studio`): init, list, search, install, uninstall, create, validate, run, benchmark, compare, optimize, export
- [x] Mock provider + OpenAI/Anthropic/Gemini/Ollama adapters

### Phase 3 — Primary differentiator 🟡 Implemented; Docker not verified
- [x] Sandbox execution code (Docker + local fallback)
- [x] Benchmark datasets with executable tests (six starter tasks)
- [x] Baseline vs skill-assisted orchestration, repeated runs, metric capture
- [x] Results storage + reproducibility records
- [ ] Docker image/runtime execution verified in this environment (Docker unavailable)
- [x] Local async dispatch, cooperative cancellation, status polling; [ ] durable Celery orchestration, force cancellation, and provider retries

### Phase 4 — Developer experience 🟡 Core UI implemented
- [x] Dashboard: overview, registry, details modal, editor, playground, benchmark lab, comparison, optimization history, logs, provider settings
- [x] Search, loading/empty/error states, persisted metrics, mock labeling
- [ ] Full Playwright E2E coverage, advanced filters and execution log detail drill-down

### Phase 5 — Advanced features 🟡 Candidate workflow
- [x] Heuristic optimization candidate → human decision → version publish/rollback
- [ ] Candidate generation from benchmark evidence and held-out regression gating
- [ ] Statistical confidence intervals and semantic recommendation

### Phase 6 — Production readiness 🟡 Local-first baseline
- [x] Input validation, path traversal checks, safe YAML, secret redaction, in-process rate limiting
- [x] Unit/API/schema/sandbox/metric tests, GitHub Actions, documentation
- [ ] 80% coverage report, real provider and Docker security integration tests, Compose verification
- [ ] Authentication/authorization, distributed quotas, stronger public multi-tenant isolation

## 5. Definition of Done — remaining work clearly tracked

- [x] Backend/frontend local app starts and was smoke checked
- [x] ≥10 validated portable skills available
- [x] Discover/install/execute skills via registry, CLI, and UI
- [x] Mock provider and provider adapter implementations present (real credentials not tested)
- [ ] Docker sandbox execution actually verified (Docker unavailable in environment)
- [x] Baseline vs skill-assisted benchmark runs end-to-end and persists actual mock-demo records
- [x] Dashboard displays stored run metrics and labels mock demonstrations
- [x] Optimization candidate lifecycle API exists with human approval
- [x] CLI commands listed in the request implemented
- [x] Backend/frontend automated tests pass locally; CI configured
- [ ] Durable async cancellation/retry orchestration, public auth, coverage target and Compose verification

## 6. Known limitations

- Docker sandbox requires a Docker daemon and prebuilt `agentskill-studio-sandbox:latest`; local fallback is **not** a security boundary (documented in SECURITY.md).
- Real LLM providers need user-supplied API keys; adapters are implemented but only mock is exercised here.
- Benchmark endpoint uses a bounded process-local queue; Celery/Redis durable orchestration is not yet wired. Cancellation is cooperative and process-local.
- Semantic recommendation is not implemented; keyword/metadata ranking is active.
- Single-user, no auth by default; do not expose publicly.
- Optimization suggestions are heuristic; benchmark/held-out gating remains a human process.
- The executable benchmark corpus is a starter dataset, not proof of general skill effectiveness.

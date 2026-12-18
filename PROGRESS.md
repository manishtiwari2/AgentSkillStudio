# AgentSkill Studio — Progress Tracker

Last updated: 2026-12-18

## Delivery status

| Phase | Status | Verification / caveat |
|---|---|---|
| 1. Foundation | ✅ Implemented | FastAPI, SQLAlchemy, Alembic revision, React/Vite, safe SKILL.md parser. SQLite boot and migration verified. |
| 2. Core MVP | ✅ Implemented | Ten validated skills, registry/recommendation APIs, CLI, deterministic mock plus OpenAI/Anthropic/Gemini/Ollama adapters. Real provider calls not tested (no API keys). |
| 3. Benchmark engine | 🟡 Async local implementation | Paired baseline/assisted runs execute and persist. HTTP returns 202; in-process bounded thread pool provides polling and cooperative cancellation. Docker runner smoke and timeout checks passed. Queue is not durable/distributed Celery. |
| 4. Dashboard | 🟡 Core pages implemented | Responsive registry, editor, playground, benchmark, comparison, optimization, logs, provider settings, overview. Vitest/build pass. No Playwright E2E suite. |
| 5. Optimization | 🟡 Candidate lifecycle implemented, simple heuristics | Candidate/review/publish/rollback API. Suggestions are heuristic; does not synthesize an optimized skill or enforce held-out benchmark gating. Human decision required. |
| 6. Production readiness | 🟡 Local-first baseline | Tests/docs/CI added. No auth, multi-tenant isolation, distributed quotas, real provider calls, or 80% coverage report. |

## Verification log

- `python scripts/validate_skills.py` → **10/10 SKILL.md packages valid**.
- `cd backend && python -m pytest tests -q` → **25 passed** (includes paired-statistics/reproducibility checks; FastAPI/TestClient and deprecated startup-hook warnings only).
- `cd cli && python -m pytest tests -q` → **3 passed**.
- `cd frontend && npm test` → **1 passed**; `npm run build` → **passed** with Vite 6.4.6 and Vitest 4.1.12. `npm audit` reported zero vulnerabilities.
- `cd backend && alembic upgrade head` → **passed on SQLite**.
- API smoke checks: `/health`, `/api/v1/skills`, `/api/v1/dashboard/stats`, dashboard HTML → HTTP 200.
- Async mock benchmark experiment **#4**, two paired repetitions: HTTP 202 returned; polling reached completed; four runs persisted; report fetched. Experiment **#5** was then launched through the CLI and completed successfully through status polling. Both are engineered deterministic mock demonstrations, not evidence of real-model skill efficacy. They used `local-fallback`, which is not an isolation boundary.
- Paired benchmark analytics now match runs by repeat ID and report per-run deltas plus deterministic bootstrap 95% intervals (suppressed for n<2); validated with repeatability and single-sample tests. A smoke experiment **#6** verified report persistence and API output at n=2. Intervals are explicitly caveated as descriptive, not hypothesis tests, and may be deceptively narrow with tiny samples.
- `agentskill-studio --help` → CLI installed and command group verified.
- Docker sandbox image built successfully; a non-root container ran a test fixture and the timeout cleanup check passed. `docker compose config --quiet` passed.
- All six bundled benchmark tasks ran with the deterministic mock provider in Docker. Every skill-assisted condition passed its fixture tests; baseline failures were retained in the reports. The CI workflow also checks full Compose startup and the dashboard API proxy.
- Full Compose startup passed using alternate local ports because port 8000 was occupied. PostgreSQL and Redis started, API health and dashboard returned HTTP 200, and the dashboard proxy returned all ten seeded skills.

## Remaining gaps / limitations

- Benchmark jobs run in a bounded two-thread in-process pool. Jobs are not durable across workers/restarts; startup marks interrupted jobs failed. Cancellation is cooperative between run conditions and cannot interrupt an active provider call or sandbox command before it returns/times out. Celery/Redis is not wired into this path.
- Playground execution is still synchronous. Benchmark provider failures are recorded but not retried.
- Docker sandbox expects `agentskill-studio-sandbox:latest`; build with `docker build -f docker/Dockerfile.sandbox -t agentskill-studio-sandbox:latest .`. Compose deliberately does not mount the Docker socket; use a dedicated isolated sandbox worker for deployment.
- Registry supports create/read/update/import/soft-deprecate/version creation; no role-based publication permissions or full delete cascade.
- Benchmark corpus has six starter tasks, not all skill areas; SQL/Docker checks are mostly static. Add richer held-out fixtures before drawing general conclusions.
- Provider pricing is not embedded; `0.0` means unpriced/not estimated, not free. Static/security evaluators, semantic recommendation, LLM-as-judge, and confidence intervals are not implemented.
- Coverage target ≥80%, Playwright E2E, real provider tests, and comprehensive Docker security integration tests remain unverified.

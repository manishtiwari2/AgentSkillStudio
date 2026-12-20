# AgentSkill Studio

**Develop, test, and evaluate reusable skills for AI coding agents.**

[![CI](https://github.com/manishtiwari2/AgentSkillStudio/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/manishtiwari2/AgentSkillStudio/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)

AgentSkill Studio is an open-source registry, developer toolkit, and evaluation platform for portable `SKILL.md` packages. Run the same coding task with and without a selected skill, inspect executable test results, then use the evidence to improve and version your skills.

The platform runs locally with a web dashboard, REST API, and CLI. A deterministic mock provider lets you explore the complete workflow without API keys.

[Quick start](#quick-start) · [Run a benchmark](#run-your-first-benchmark) · [CLI](#command-line-interface) · [Contributing](#contributing)

![AgentSkill Studio dashboard showing recorded mock benchmark results, skill categories, and recent experiments](docs/images/dashboard.png)

*Dashboard captured from a local demonstration with two paired mock-provider repetitions. Results are calculated from the executed tests.*

## Features

| Feature | What you can do |
| --- | --- |
| Skill registry | Browse, author, validate, import, and version ten bundled portable agent skills. |
| Skill recommendations | Find relevant skills through keyword and metadata matching, with transparent match reasons. |
| Agent playground | Run a task, apply recommended skills, and inspect output and execution details. |
| Benchmark lab | Compare baseline and skill-assisted conditions using the same task, model, fixtures, and execution budget. |
| Evaluation reports | Inspect success rates, test pass rates, token usage, latency, and estimated costs, including failed and timed-out runs. |
| Skill optimization | Create heuristic improvement candidates and review, publish, or roll back versions. |
| Developer interfaces | Use the React dashboard, Python CLI, or FastAPI REST API. |

## Quick start

### Option 1 · Docker Compose

Requirements are Docker and Docker Compose with a running Docker daemon. Clone the repository and start the stack.

```bash
git clone https://github.com/manishtiwari2/AgentSkillStudio.git
cd AgentSkillStudio
docker compose up -d --build
```

| Service | URL |
| --- | --- |
| Dashboard | [http://localhost:5173](http://localhost:5173) |
| API | [http://localhost:8000](http://localhost:8000/health) |
| Interactive API documentation | [http://localhost:8000/docs](http://localhost:8000/docs) |

Compose starts the dashboard, API, PostgreSQL, and Redis. The first startup seeds the registry and six benchmark tasks automatically.

> [!IMPORTANT]
> This release is intended for single-user local development. The Compose demo uses the local execution fallback for trusted fixtures. Keep the services bound to localhost and review the [security policy](SECURITY.md) before executing imported or generated code.

Stop the stack with `docker compose down`. To configure provider keys or a custom database password, copy [`.env.example`](.env.example) to `.env` and edit the values before starting the stack.

### Option 2 · Local development

Requirements are Python 3.10+ and Node.js 20+. Run the API and dashboard in separate terminals from the cloned repository.

**Terminal 1 — API and CLI**

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt -e ./cli

cd backend
SANDBOX_BACKEND=local python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

<details>
<summary>Windows PowerShell instructions</summary>

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt -e ./cli

Set-Location backend
$env:SANDBOX_BACKEND = 'local'
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

</details>

**Terminal 2 — dashboard**

```bash
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

Open [http://localhost:5173](http://localhost:5173). The local API uses SQLite by default. Local execution runs fixture code as the current OS user, so use trusted tasks and code only.

For host-side Docker sandbox execution, build the sandbox image from the repository root, then start the local API with `SANDBOX_BACKEND=docker`.

```bash
docker build -f docker/Dockerfile.sandbox -t agentskill-studio-sandbox:latest .
```

Compose deliberately avoids mounting the host Docker socket. A dedicated isolated worker is needed for container-based sandboxing in a hosted deployment.

## Run your first benchmark

1. Open the dashboard and select **Benchmark Lab**.
2. Choose **Fix off-by-one pagination** and run the paired benchmark with the deterministic mock provider.
3. Inspect the difference between baseline and skill-assisted test results.
4. Open **Compare Runs** to revisit the persisted experiment report.

You can reproduce the same workflow from the CLI. With the API running, install the editable CLI from the repository root in your activated Python environment.

```bash
python -m pip install -e ./cli
agentskill-studio list
agentskill-studio search "python debugging"
agentskill-studio benchmark fix-off-by-one-pagination --skill debugging --repeats 2 --provider mock
```

On Windows, invoke `.\.venv\Scripts\agentskill-studio.exe` from the repository root if the virtual environment is inactive.

The mock provider uses deterministic, hand-authored responses. Its results demonstrate the evaluation pipeline. Claims about real-model skill efficacy require repeated real-provider trials and reviewed held-out tasks.

## Benchmark methodology

Each repetition runs two conditions under the same task, provider, model, fixture tests, and sandbox budget.

- **Baseline** uses the task prompt by itself.
- **Skill-assisted** adds the selected immutable skill version as advisory instructions.

The benchmark runner queues an experiment in a bounded in-process thread pool. It records every run, including failures and timeouts, and reports absolute and relative differences. Paired per-repetition deltas and descriptive bootstrap 95% intervals are available with at least two complete pairs.

The bundled corpus contains six starter tasks across Python debugging, unit tests, password validation, REST APIs, SQL, and Docker. Some SQL and Docker checks use static assertions. Read the [benchmark protocol](docs/BENCHMARKS.md) for metric definitions, dataset splits, and methodological limitations.

## Command-line interface

```bash
agentskill-studio --help
agentskill-studio create my-skill
agentskill-studio validate skills/my-skill/SKILL.md
agentskill-studio install debugging --dir .agent/skills
agentskill-studio run "Fix an off-by-one error" --skill debugging --provider mock
agentskill-studio compare 1
agentskill-studio optimize debugging
agentskill-studio export debugging --output ./exports
```

The `compare` command takes the experiment ID printed by the benchmark command. Set `AGENTSKILL_STUDIO_API` to target an API at a different URL. Its default is `http://localhost:8000/api/v1`.

The [contributor guide](CONTRIBUTING.md) describes how to author and submit portable skills, and the bundled [skills directory](skills/) contains examples.

## Architecture

```mermaid
flowchart LR
    UI["React dashboard"] --> API["FastAPI"]
    CLI["Python CLI"] --> API
    API --> REG["Versioned skill registry"]
    API --> JOB["Benchmark runner"]
    JOB --> P["Provider adapters"]
    P --> S["Fixture test runner"]
    S --> M["Evaluation metrics"]
    REG --> DB[("SQLite / PostgreSQL")]
    M --> DB
    DB --> API
```

**Stack:** Python, FastAPI, Pydantic, SQLAlchemy, Alembic, React, TypeScript, Vite, Typer, PostgreSQL/SQLite, Docker, pytest, and Vitest. Redis and Celery components provide a starting point for future distributed job processing.

See the [architecture and data model](docs/ARCHITECTURE.md) for package boundaries, persistence, and deployment profiles.

## Provider configuration

The offline mock provider works without configuration. The API also includes adapters for OpenAI, Anthropic, Gemini, and Ollama.

| Environment variable | Purpose |
| --- | --- |
| `OPENAI_API_KEY` | OpenAI adapter credentials |
| `ANTHROPIC_API_KEY` | Anthropic adapter credentials |
| `GEMINI_API_KEY` | Gemini adapter credentials |
| `OLLAMA_BASE_URL` | Local Ollama endpoint |
| `DATABASE_URL` | SQLite or PostgreSQL connection URL |
| `SANDBOX_BACKEND` | Execution mode (`auto`, `docker`, `local`) |
| `SANDBOX_TIMEOUT_SECONDS` | Per-command execution limit |
| `AGENTSKILL_STUDIO_SANDBOX_IMAGE` | Optional custom sandbox image |
| `AGENTSKILL_STUDIO_API` | CLI API URL override |

For local runs, export credentials in the API terminal. For Compose, use a root `.env` file. The browser dashboard uses the mock provider for its built-in execution and benchmark workflows. Select real providers through the CLI or API with your own credentials.

### Optional cost estimates

Set `PROVIDER_PRICING_JSON` in the API and worker environments (or the Compose
`.env`). Supply **USD per million tokens** from your own rate sheet. Illustrative
values only, not live prices:

```sh
export PROVIDER_PRICING_JSON='{"openai":{"example-model":{"input":2,"output":4}},"ollama":{"local-example":{"input":0,"output":0}}}'
```

Keys are `openai`, `anthropic`, `gemini` or `ollama`, then the exact model ID
returned by the provider (requested/default ID if omitted). Both rates must be
finite nonnegative numbers. The estimate is `(input tokens × input rate + output
tokens × output rate) / 1000000`. This is not an invoice: it excludes special
pricing such as caching, tool charges and retries. Benchmark details include the
resolved model and rates in `metrics.rates_per_million` alongside token counts.

Missing or invalid rates or incomplete reported usage give `null`, not zero.
Rough token counts still appear but are never priced. Cost averages and paired
comparisons require complete estimates. Free rates and the demonstration mock
can return zero. Upgrade existing databases with `alembic upgrade head` from
`backend` before starting the API. Historical report snapshots retain their old
zero placeholders; rerun to generate new reports.

Run `python -m pytest tests/test_provider_contracts.py -q` from `backend` for
credential-free HTTP contract checks. Failed executions return HTTP 502 with
`error.code=provider_error` and an execution ID after retries; asynchronous
benchmarks retain failed runs.

## Development and tests

Run the following from the repository root in a Python environment with the requirements and CLI installed.

```bash
python scripts/validate_skills.py
python -m pytest cli/tests -q
cd backend
python -m pytest tests -q
cd ../frontend
npm ci
npm test
npm run build
```

The [GitHub Actions workflow](.github/workflows/ci.yml) runs backend, CLI, and frontend tests, skill validation, Python and npm dependency audits, a Docker sandbox smoke test, and full Compose startup checks.

Use `alembic upgrade head` from the backend directory for schema migrations.

## Repository structure

```text
AgentSkillStudio/
├── backend/           # API, domain services, migrations and tests
├── cli/               # Installable command-line client and tests
├── frontend/          # React dashboard and UI tests
├── skills/            # Portable SKILL.md packages and examples
├── docker/            # Backend and sandbox Dockerfiles
├── scripts/           # Skill validation
└── docs/              # Architecture, methodology, and screenshots
```

## Project status

AgentSkill Studio is a local-first, single-user early-stage project. The mock workflow, automated tests, migrations, Docker sandbox, and Compose startup have been verified.

Current areas for development include reliable distributed benchmark jobs, additional held-out benchmark fixtures, live provider integration tests, authentication, stronger execution isolation, and end-to-end browser test coverage.

Before deploying beyond local development, read the [security policy](SECURITY.md). The API currently has no authentication or tenant isolation.

## Contributing

Contributions to skills, benchmark fixtures, bug fixes, documentation, and tests are welcome.

- Read [CONTRIBUTING.md](CONTRIBUTING.md) for contribution and validation guidelines.
- Browse [open issues](https://github.com/manishtiwari2/AgentSkillStudio/issues) or open an issue to discuss a substantive change.
- For vulnerabilities, follow the private reporting guidance in [SECURITY.md](SECURITY.md).

## License

Released under the [MIT License](LICENSE).

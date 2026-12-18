# Contributing to AgentSkill Studio

Thanks for helping improve portable agent skills and the evidence around them.

## Development setup

1. Fork and clone the repository.
2. Install backend dependencies (`cd backend && pip install -r requirements.txt`).
3. Start API with `uvicorn app.main:app --reload`.
4. Install/run frontend (`cd frontend && npm ci && npm run dev`).
5. Run backend tests (`cd backend && python -m pytest tests -q`) and frontend build before PR.

## Contributing a skill

A skill is a portable package with `SKILL.md` plus optional examples/references/fixtures. Keep platform benchmark metadata outside the skill file.

Required:
- Valid YAML frontmatter: `name`, `description`, semver `version`.
- Clear triggers and scoped instructions.
- Realistic example, failure cases, and measurable acceptance criteria.
- No credentials, unsafe commands, or instruction to bypass system/security policy.
- An associated test fixture or executable acceptance task where possible.
- Validate locally with `agentskill-studio validate path/to/SKILL.md`.

Avoid broad prompt padding. Skills should be helpful to agents without AgentSkill Studio too.

## Benchmark changes

- Keep dev and held-out cases separate. Do not tune solely against held-out fixtures.
- Tests should verify observable behavior and include at least one plausible failure case.
- Record task/provider/model/skill version/environment; don't drop errors or timeouts.
- Never commit invented benchmark results. Mock-provider outcomes must be labeled demonstration.
- Run repeated trials for variable real providers and report sample size.

## Pull requests

Include intent, scope, tests/commands and outcomes, security impact, and benchmark report if relevant. CI checks skill schema, backend tests, frontend build, and dependencies. Reviewers may request changes; publishing/optimization always requires human review.

## Code style

Use modular domain services, typed API boundaries, clear errors, safe filesystem/YAML handling, no hardcoded secrets, and tests next to behavior. Keep the single-user local-first architecture until a real requirement justifies more complexity.

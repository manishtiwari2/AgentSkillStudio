# Fixture: CI/CD Pipeline Generation

Task: Run pytest and frontend build on pull requests; deploy only after protected main branch checks.

Failure case: Fork PR secret exposure, cache poisoning, unpinned action, deploy on failed checks.

Acceptance: Workflow YAML parses; PR checks run without secrets; permissions minimal; deployment is gated and auditable.

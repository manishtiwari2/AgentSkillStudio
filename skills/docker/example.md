# Fixture: Docker Containerization

Task: Build a Python image with pinned requirements, dedicated user, and exec-form CMD.

Failure case: Root process, floating latest tag, copied .env, oversized build context, missing signal handling.

Acceptance: Image builds; runtime UID nonzero; no secrets in layers; healthcheck passes; image size and limits documented.

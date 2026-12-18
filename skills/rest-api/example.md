# Fixture: REST API Development

Task: POST /todos validates a non-empty title, returns 201 with Location, and GET returns a stable list shape.

Failure case: Missing body, malformed JSON, duplicate resource, unauthorized access, pagination boundaries.

Acceptance: OpenAPI schema is valid; integration tests cover 2xx/4xx; no secrets in errors; pagination is deterministic.

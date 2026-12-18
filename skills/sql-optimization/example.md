# Fixture: SQL Query Optimization

Task: Use EXPLAIN ANALYZE; filter completed orders before aggregation; order explicitly and limit.

Failure case: NULL semantics, duplicate rows from joins, missing index, stale statistics, pagination without stable sort.

Acceptance: Results match baseline; plan evidence recorded; no N+1; index justification accounts for write overhead.

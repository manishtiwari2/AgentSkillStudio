# Fixture: Code Review and Refactoring

Task: Flag an unchecked SQL interpolation as high severity with an exploit scenario and parameterized fix.

Failure case: Behavior-changing refactor without tests; speculative style-only finding; hidden performance regression.

Acceptance: Each finding has severity, evidence, impact, actionable remediation; tests pass; no behavior changes unless requested.

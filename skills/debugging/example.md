# Fixture: Intelligent Bug Detection and Debugging

Task: When a pagination bug returns an extra item, derive the expected index range from the public page-number convention before changing code.

Failure case: Off-by-one page boundaries, empty input, invalid page number, and regression test.

Acceptance: Bug is reproduced; root cause is documented; regression test fails before and passes after; no unrelated behavior changes.

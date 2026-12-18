# Benchmark protocol

## Purpose

Measure whether one immutable Agent Skill version helps a coding agent on tasks where executable checks provide an objective signal. Avoid treating stylistic preference or an LLM judge as ground truth.

## Conditions

Each repetition runs baseline then skill-assisted with the same provider, model, task, environment record, test files, tool availability, timeout, and resource budget. Only the instruction context differs. Provider capabilities are not claimed to be identical; results remain tagged with provider and model.

## Outcomes

- Task success: process completed successfully and all configured tests pass.
- Test pass rate: parsed test counts; if summary unavailable, fallback is 1/1 for a clean exit, 0/1 on failure.
- Latency: provider latency plus sandbox wall time.
- Input/output token counts: provider-reported when available, text estimate otherwise.
- Cost: provider-reported estimate; current adapters may report 0 because pricing is not embedded. Zero must be interpreted as unknown/unpriced.
- Retries: benchmark runs record the observed retry count. The current benchmark runner attempts each provider call once.
- Static/security findings: can be added as evaluator metrics; not fabricated when no evaluator runs.

All statuses are retained. Aggregate success rate denominator includes failures and timeouts. Percent difference is null when baseline is zero; absolute difference remains. Reports also pair runs by explicit repetition index and compute per-pair assisted-minus-baseline deltas plus a deterministic 95% percentile-bootstrap interval for the mean delta. The interval is omitted for fewer than two pairs; even above that, small-sample intervals are descriptive and unstable, not a significance test. Seed and resample count are recorded in the report methodology.

## Dataset splits and reliability

Each `BenchmarkTask` is tagged `dev` or `heldout`; use dev for authoring and held-out for validation. Repeat real-model trials, evaluate on held-out fixtures, and report the sample size. The report includes paired run count and descriptive bootstrap intervals for two or more complete pairs. Formal significance tests remain outside the current implementation.

## Limitations

The bundled mock provider returns deterministic hand-authored responses for selected tasks and is intended only to verify plumbing and demonstrate dashboard behavior. It cannot establish general skill efficacy. Benchmark tests can be incomplete or brittle, and local fallback execution has no security isolation.

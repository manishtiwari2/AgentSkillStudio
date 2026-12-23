"""Benchmark aggregation and reproducible paired comparison math.

Failures and timeouts remain in the denominator. Paired bootstrap intervals are
reported as descriptive uncertainty, not as a significance test; intervals are
suppressed for n < 2 and remain unreliable with tiny samples.
"""
from __future__ import annotations
import random
import statistics

_METRICS=("success_rate","test_pass_rate","mean_latency_ms","mean_input_tokens","mean_output_tokens","mean_cost_usd","mean_retries")
_PAIRED_VALUES={
    "task_success":lambda r:1.0 if r.get("success") else 0.0,
    "test_pass_rate":lambda r:float(r.get("test_pass_rate",0)),
    "latency_ms":lambda r:float(r.get("latency_ms",0)),
    "input_tokens":lambda r:float(r.get("input_tokens",0)),
    "output_tokens":lambda r:float(r.get("output_tokens",0)),
    "estimated_cost_usd":lambda r:r.get("estimated_cost_usd"),
}

def mean_cost(costs: list[float | None]) -> float | None:
    """Never silently count an unpriced run as free or exclude it."""
    if not costs or None in costs:
        return None
    return statistics.mean(costs)


def summarize_runs(runs: list[dict]) -> dict:
    """Include failed/timeouts in denominator; no silent exclusion."""
    n=len(runs)
    if not n: return {"runs":0,"success_rate":0.0,"test_pass_rate":0.0,"mean_latency_ms":0,"mean_input_tokens":0,"mean_output_tokens":0,"mean_cost_usd":None,"mean_retries":0,"statuses":{}}
    statuses={}
    for r in runs: statuses[r.get("status","unknown")]=statuses.get(r.get("status","unknown"),0)+1
    return {"runs":n,"success_rate":sum(bool(r.get("success")) for r in runs)/n,"test_pass_rate":sum(float(r.get("test_pass_rate",0)) for r in runs)/n,"mean_latency_ms":int(statistics.mean(r.get("latency_ms",0) for r in runs)),"mean_input_tokens":int(statistics.mean(r.get("input_tokens",0) for r in runs)),"mean_output_tokens":int(statistics.mean(r.get("output_tokens",0) for r in runs)),"mean_cost_usd":mean_cost([r.get("estimated_cost_usd") for r in runs]),"mean_retries":statistics.mean(r.get("retries",0) for r in runs),"statuses":statuses}

def _pair_by_repeat(baseline:list[dict],assisted:list[dict])->list[tuple[dict,dict]]:
    """Pair by explicit repeat index where available; fall back to stable order."""
    def key(run,index):
        repeat=(run.get("metrics") or {}).get("repeat")
        return repeat if repeat is not None else index
    b={key(r,i):r for i,r in enumerate(baseline)}
    a={key(r,i):r for i,r in enumerate(assisted)}
    return [(b[k],a[k]) for k in sorted(b.keys() & a.keys(),key=str)]

def _bootstrap_interval(deltas:list[float],seed:int=1729,samples:int=5000)->list[float]|None:
    """Deterministic percentile bootstrap CI for the mean paired delta."""
    if len(deltas)<2: return None
    rng=random.Random(seed)
    n=len(deltas)
    means=sorted(sum(deltas[rng.randrange(n)] for _ in range(n))/n for _ in range(samples))
    low=means[int(.025*(samples-1))]
    high=means[int(.975*(samples-1))]
    return [low,high]

def paired_analysis(baseline:list[dict],assisted:list[dict])->dict:
    pairs=_pair_by_repeat(baseline,assisted)
    metrics={}
    for name,value in _PAIRED_VALUES.items():
        if any(value(b) is None or value(a) is None for b,a in pairs):
            metrics[name]={"mean_assisted_minus_baseline":None,"paired_deltas":[],"ci95":None}
            continue
        deltas=[value(a)-value(b) for b,a in pairs]
        metrics[name]={"mean_assisted_minus_baseline":statistics.mean(deltas) if deltas else None,"paired_deltas":deltas,"ci95":_bootstrap_interval(deltas)}
    return {"n":len(pairs),"confidence_level":0.95,"method":"paired percentile bootstrap of mean differences; deterministic seed=1729; 5000 resamples","metrics":metrics,"caveat":"Descriptive uncertainty only, not a significance test. With small samples intervals are unstable; collect more independent repetitions and validate on held-out tasks."}

def compare_conditions(baseline: list[dict], assisted: list[dict]) -> dict:
    b=summarize_runs(baseline); a=summarize_runs(assisted); result={"baseline":b,"skill_assisted":a,"differences":{}}
    for metric in _METRICS:
        bv=b[metric]; av=a[metric]; delta=av-bv if av is not None and bv is not None else None
        result["differences"][metric]={"absolute":delta,"percentage":(delta/abs(bv)*100 if bv and delta is not None else None)}
    result["paired_run_count"]=min(b["runs"],a["runs"])
    result["paired_analysis"]=paired_analysis(baseline,assisted)
    return result

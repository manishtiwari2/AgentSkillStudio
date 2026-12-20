"""Controlled baseline-vs-skill benchmark orchestration.

Same provider, model, task, test fixture, sandbox budget and environment are
used for both conditions. Failed and timed-out runs are retained and included
in denominators. No fabricated data is inserted; mock output is marked mock.
"""
from __future__ import annotations
import asyncio
import re, datetime as dt
from threading import Event
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import BenchmarkTask,BenchmarkExperiment,BenchmarkRun,SkillVersion,BenchmarkReport,EvaluationMetric
from app.providers import get_provider
from app.providers.base import ProviderRequest, ProviderError
from app.services.skill_spec import build_prompt
from app.sandbox.runner import run_files
from app.evaluation.metrics import compare_conditions
from app.core.security import redact_secrets

_CODE=re.compile(r"```(?:[\w+-]+)?\s*\n(.*?)```",re.S)
def _extract(text):
    m=_CODE.search(text); return m.group(1) if m else text

def run_benchmark(db:Session,task_slug:str,skill_version_id:int|None=None,repeats:int=1,provider_name="mock",model="",name="",experiment_id:int|None=None,cancel_event:Event|None=None):
    task=db.scalar(select(BenchmarkTask).where(BenchmarkTask.slug==task_slug))
    if not task: raise ValueError(f"Unknown benchmark task: {task_slug}")
    sv=db.get(SkillVersion,skill_version_id) if skill_version_id else None
    if skill_version_id and not sv: raise ValueError("Unknown skill version")
    experiment=db.get(BenchmarkExperiment,experiment_id) if experiment_id else None
    if experiment_id and not experiment: raise ValueError(f"Unknown benchmark experiment id: {experiment_id}")
    if experiment is None:
        experiment=BenchmarkExperiment(name=name or f"{task.slug} · {provider_name}",task_id=task.id,skill_version_id=sv.id if sv else None,config={"provider":provider_name,"model":model,"repeats":repeats,"task_split":task.split,"sandbox_timeout_seconds":60,"environment":"AgentSkill Studio benchmark runner"},status="running"); db.add(experiment); db.commit(); db.refresh(experiment)
    else:
        experiment.status="running"; db.commit()
    provider=get_provider(provider_name)
    all_runs=[]
    cancelled=False
    for i in range(repeats):
        for condition in ("baseline","skill_assisted"):
            if cancel_event and cancel_event.is_set():
                cancelled=True
                break
            row=BenchmarkRun(experiment_id=experiment.id,condition=condition,provider=provider_name,model=model or provider.default_model(),status="running",environment={"task_slug":task.slug,"task_split":task.split,"repeat":i+1,"sandbox":"auto"}); db.add(row); db.commit(); db.refresh(row)
            row.metrics = {"condition": condition, "repeat": i + 1}
            try:
                body=[]
                if condition=="skill_assisted" and sv: body=[sv.body]
                prompt=build_prompt(body,task.prompt)
                request = ProviderRequest(prompt=prompt, model=model, task_slug=task.slug,
                                          skill_assisted=condition=="skill_assisted")
                try:
                    response = asyncio.run(provider.generate(request))
                except ProviderError:
                    raise
                except Exception:
                    raise ProviderError("Provider request failed") from None
                row.metrics = {**row.metrics, "rates_per_million": response.rates_per_million}
                row.model=response.model
                row.input_tokens=response.input_tokens; row.output_tokens=response.output_tokens
                row.estimated_cost_usd=response.estimated_cost_usd
                output=_extract(response.text)
                files=dict(task.fixture_files or {})
                output_name={"rest-api-todos":"app.py","dockerize-python-app":"Dockerfile","sql-top-customers":"query.sql"}.get(task.slug,"solution.py" if task.language=="python" else "solution.txt")
                files[output_name]=output
                files.update(task.test_files or {})
                testcmd=["python","-m","pytest","-q","--disable-warnings","--no-header"]
                result=run_files(files,testcmd)
                # Test pass rate from pytest summary; preserve failures/timeouts.
                if result.timed_out: status="timeout"; passrate=0.0
                else:
                    report=result.stdout+result.stderr
                    passed_match=re.search(r"(\d+) passed",report)
                    failed_match=re.search(r"(\d+) failed",report)
                    errors_match=re.search(r"(\d+) error",report)
                    passed=int(passed_match.group(1)) if passed_match else (1 if result.returncode==0 else 0)
                    failed=(int(failed_match.group(1)) if failed_match else 0)+(int(errors_match.group(1)) if errors_match else 0)
                    if not passed_match and not failed_match and result.returncode!=0: failed=1
                    passrate=passed/max(1,passed+failed); status="completed" if result.returncode==0 else "failed"
                row.status=status; row.success=(status=="completed"); row.test_pass_rate=passrate
                row.latency_ms=response.latency_ms+result.elapsed_ms; row.output_text=redact_secrets(response.text[:200000]); row.metrics={**row.metrics,"return_code":result.returncode,"sandbox_backend":result.backend,"test_stdout":result.stdout[-8000:],"test_stderr":result.stderr[-8000:],"test_command":testcmd}
                if result.timed_out: row.error="Sandbox timeout"
                elif result.returncode: row.error=redact_secrets((result.stderr or result.stdout)[-4000:])
            except Exception as exc:
                row.status="failed"; row.success=False; row.error=redact_secrets(str(exc)[:4000]); row.metrics={**row.metrics, "exception_type":type(exc).__name__}
            row.retries=row.retries or 0; row.finished_at=dt.datetime.now(dt.timezone.utc)
            db.add_all([EvaluationMetric(run_id=row.id,name=metric,value=float(value),details={"unit":unit}) for metric,value,unit in [("task_success",1.0 if row.success else 0.0,"ratio"),("test_pass_rate",row.test_pass_rate,"ratio"),("latency_ms",row.latency_ms,"milliseconds"),("input_tokens",row.input_tokens,"tokens"),("output_tokens",row.output_tokens,"tokens"),("estimated_cost_usd",row.estimated_cost_usd,"USD"),("retries",row.retries,"count")] if value is not None])
            db.commit(); all_runs.append(row)
    b=[_run_dict(r) for r in all_runs if r.condition=="baseline"]; a=[_run_dict(r) for r in all_runs if r.condition=="skill_assisted"]
    summary=compare_conditions(b,a); summary.update({"demonstration":provider_name=="mock","provider":provider_name,"model":model or provider.default_model(),"task_slug":task.slug,"skill_version_id":sv.id if sv else None,"skill_version":sv.version if sv else None,"task_split":task.split,"experiment_id":experiment.id,"methodology":"Executable tests; same task/provider/model/timeout for both conditions. Failures retained."})
    db.add(BenchmarkReport(experiment_id=experiment.id,summary=summary)); experiment.status="cancelled" if cancelled else "completed"; experiment.finished_at=dt.datetime.now(dt.timezone.utc); db.commit()
    return {"experiment_id":experiment.id,"summary":summary,"runs":[_run_dict(r) for r in all_runs]}

def _run_dict(r):
    return {"id":r.id,"condition":r.condition,"provider":r.provider,"model":r.model,"status":r.status,"success":r.success,"test_pass_rate":r.test_pass_rate,"input_tokens":r.input_tokens,"output_tokens":r.output_tokens,"estimated_cost_usd":r.estimated_cost_usd,"latency_ms":r.latency_ms,"retries":r.retries,"metrics":r.metrics,"error":r.error,"output_text":r.output_text}

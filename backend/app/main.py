"""AgentSkill Studio FastAPI application and versioned REST API."""
from __future__ import annotations
import asyncio, datetime as dt, os
from pathlib import Path
from fastapi import FastAPI, Depends, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import select, func
from app.core.config import get_settings
from app.core.database import get_db, init_db, SessionLocal
from app.core.errors import register_exception_handlers, not_found, ApiError, validation_error
from app.core.security import redact_secrets
from app.models import Skill,SkillVersion,BenchmarkTask,BenchmarkExperiment,BenchmarkRun,AgentExecution,ExecutionLog,OptimizationCandidate
from app.schemas import SkillCreate,SkillUpdate,SkillImport,RecommendRequest,ExecutionCreate,BenchmarkCreate,OptimizeRequest,CandidateDecision,SkillVersionCreate
from app.services.registry import seed_skills,list_skills,get_skill,create_skill,add_version,as_dict
from app.services.skill_spec import parse_skill,build_prompt
from app.services.recommender import recommend
from app.services.datasets import seed_tasks
from app.services.benchmark import run_benchmark
from app.services.jobs import submit_benchmark,cancel_benchmark,mark_interrupted_jobs
from app.providers import PROVIDERS,get_provider
from app.providers.base import ProviderRequest, ProviderError
from app.evaluation.metrics import summarize_runs, mean_cost
from app.sandbox.runner import run_files
from app.services.optimizer import propose_candidate

settings=get_settings()
app=FastAPI(title="AgentSkill Studio API",version=settings.app_version,description="Developer Agent Skills & Evaluation Platform")
origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(CORSMiddleware,allow_origins=origins,allow_origin_regex=r"https://[0-9]+-[a-zA-Z0-9-]+\.e2b\.app",allow_credentials=False,allow_methods=["GET","POST","PUT","PATCH","DELETE","OPTIONS"],allow_headers=["*"])
register_exception_handlers(app)

_rate_buckets: dict[str,list[float]]={}
@app.middleware("http")
async def request_guard(request:Request,call_next):
    # Process-local single-user rate limiting; put a shared gateway in front of
    # multi-worker deployments. Avoid trusting forwarded IP headers by default.
    import time
    from fastapi.responses import JSONResponse
    body=request.headers.get("content-length")
    if body is not None and (not body.isascii() or not body.isdecimal()):
        return JSONResponse(status_code=400,content={"error":{"code":"invalid_content_length","message":"Invalid Content-Length header","details":{}}})
    if body and int(body)>settings.max_request_body_bytes:
        return JSONResponse(status_code=413,content={"error":{"code":"payload_too_large","message":"Request body exceeds configured limit","details":{}}})
    key=request.client.host if request.client else "unknown"; now=time.monotonic()
    recent=[t for t in _rate_buckets.get(key,[]) if now-t<60]
    if len(recent)>=settings.rate_limit_per_minute:
        return JSONResponse(status_code=429,headers={"Retry-After":"60"},content={"error":{"code":"rate_limited","message":"Request rate limit exceeded","details":{}}})
    recent.append(now); _rate_buckets[key]=recent
    return await call_next(request)

@app.on_event("startup")
def startup():
    init_db()
    db=SessionLocal()
    try:
        root=Path(__file__).resolve().parents[2]/"skills"
        if not root.exists(): root=Path(settings.skills_dir).resolve()
        seed_skills(db,root); seed_tasks(db); mark_interrupted_jobs(db)
    finally: db.close()

@app.get("/health")
def health(): return {"status":"ok","service":"agentskill-studio-api","version":settings.app_version}

@app.get(settings.api_prefix+"/skills")
def skills(q:str="",category:str="",limit:int=Query(50,ge=1,le=200),offset:int=Query(0,ge=0),db:Session=Depends(get_db)):
    rows=list_skills(db,q,category,limit,offset); return {"items":[as_dict(s) for s in rows],"limit":limit,"offset":offset}

@app.post(settings.api_prefix+"/skills",status_code=201)
def create_skill_route(payload:SkillCreate,db:Session=Depends(get_db)): return as_dict(create_skill(db,payload.model_dump()))

@app.post(settings.api_prefix+"/skills/import",status_code=201)
def import_skill(payload:SkillImport,db:Session=Depends(get_db)):
    parsed=parse_skill(payload.body)
    if not parsed.valid: raise validation_error("Invalid SKILL.md",{"errors":parsed.errors,"warnings":parsed.warnings})
    fm=parsed.frontmatter; name=str(fm["name"]); slug=__import__('app.services.skill_spec',fromlist=['slugify']).slugify(name)
    display_name=next((line.lstrip('# ').strip() for line in parsed.body.splitlines() if line.startswith('# ')),name.replace('-',' ').title())
    created=create_skill(db,{"slug":slug,"name":display_name,"description":str(fm.get("description","")), "category":payload.category or str(fm.get("category","general")),"author":str(fm.get("author","")),"license":str(fm.get("license","MIT")),"version":str(fm["version"]),"body":payload.body,"status":payload.status})
    return as_dict(created)

@app.put(settings.api_prefix+"/skills/{slug}")
def update_skill(slug:str,payload:SkillUpdate,db:Session=Depends(get_db)):
    s=get_skill(db,slug); data=payload.model_dump(exclude_unset=True)
    category=data.pop("category",None)
    if category:
        from app.services.registry import ensure_category
        s.category=ensure_category(db,category)
    for key,value in data.items():
        if value is not None: setattr(s,key,value)
    db.commit(); db.refresh(s); return as_dict(s)

@app.delete(settings.api_prefix+"/skills/{slug}")
def deprecate_skill(slug:str,db:Session=Depends(get_db)):
    # Soft deletion preserves benchmark provenance and immutable version history.
    s=get_skill(db,slug)
    for version in s.versions: version.status="deprecated"
    db.commit(); return {"slug":slug,"status":"deprecated"}

@app.get(settings.api_prefix+"/skills/{slug}")
def skill_detail(slug:str,db:Session=Depends(get_db)):
    s=get_skill(db,slug); d=as_dict(s); d["body"]=s.latest_version.body if s.latest_version else ""; d["frontmatter"]=s.latest_version.frontmatter if s.latest_version else {}; return d

@app.post(settings.api_prefix+"/skills/{slug}/versions",status_code=201)
def skill_new_version(slug:str,payload:SkillVersionCreate,db:Session=Depends(get_db)):
    s=get_skill(db,slug); v=add_version(db,s,payload.version,payload.body,payload.status); return {"id":v.id,"version":v.version,"status":v.status,"checksum":v.checksum}

@app.post(settings.api_prefix+"/skills/validate")
def validate_skill(payload:dict):
    body=payload.get("body","")
    if not isinstance(body,str): raise validation_error("body must be a string")
    p=parse_skill(body); return {"valid":p.valid,"errors":p.errors,"warnings":p.warnings,"frontmatter":p.frontmatter}

@app.post(settings.api_prefix+"/skills/recommend")
def recommend_skills(payload:RecommendRequest,db:Session=Depends(get_db)):
    rows=list_skills(db,limit=500); recs=recommend(payload.task,rows,payload.top_k)
    return {"task":payload.task,"recommendations":[r.__dict__ for r in recs]}

@app.get(settings.api_prefix+"/benchmark/tasks")
def benchmark_tasks(db:Session=Depends(get_db)):
    rows=db.scalars(select(BenchmarkTask).order_by(BenchmarkTask.slug)).all()
    return {"items":[{"id":t.id,"slug":t.slug,"title":t.title,"language":t.language,"difficulty":t.difficulty,"split":t.split,"tags":t.tags} for t in rows]}

@app.post(settings.api_prefix+"/benchmarks",status_code=202)
def create_benchmark(payload:BenchmarkCreate,db:Session=Depends(get_db)):
    task=db.scalar(select(BenchmarkTask).where(BenchmarkTask.slug==payload.task_slug))
    if not task: raise validation_error(f"Unknown benchmark task: {payload.task_slug}")
    sv=db.get(SkillVersion,payload.skill_version_id) if payload.skill_version_id else None
    if payload.skill_version_id and not sv: raise validation_error("Unknown skill version")
    try: provider=get_provider(payload.provider)
    except ValueError as exc: raise validation_error(str(exc)) from exc
    exp=BenchmarkExperiment(name=payload.name or f"{task.slug} · {payload.provider}",task_id=task.id,skill_version_id=sv.id if sv else None,config={"provider":payload.provider,"model":payload.model or provider.default_model(),"repeats":payload.repeats,"task_split":task.split,"sandbox_timeout_seconds":settings.sandbox_timeout_seconds,"environment":"AgentSkill Studio benchmark runner","demonstration":payload.provider=="mock"},status="queued")
    db.add(exp); db.commit(); db.refresh(exp)
    submit_benchmark(exp.id,task.slug,sv.id if sv else None,payload.repeats,payload.provider,payload.model,payload.name)
    return {"experiment_id":exp.id,"name":exp.name,"status":"queued","status_url":f"{settings.api_prefix}/benchmarks/{exp.id}","cancellation_url":f"{settings.api_prefix}/benchmarks/{exp.id}/cancel","demonstration":payload.provider=="mock"}

@app.get(settings.api_prefix+"/benchmarks")
def list_benchmarks(limit:int=Query(50,ge=1,le=200),db:Session=Depends(get_db)):
    exps=db.scalars(select(BenchmarkExperiment).order_by(BenchmarkExperiment.created_at.desc()).limit(limit)).all()
    return {"items":[{"id":e.id,"name":e.name,"task_slug":e.task.slug if e.task else "","status":e.status,"created_at":e.created_at.isoformat(),"provider":e.config.get("provider","mock")} for e in exps]}

@app.get(settings.api_prefix+"/benchmarks/{experiment_id:int}")
def benchmark_detail(experiment_id:int,db:Session=Depends(get_db)):
    e=db.get(BenchmarkExperiment,experiment_id)
    if not e: raise not_found("Benchmark experiment")
    runs=db.scalars(select(BenchmarkRun).where(BenchmarkRun.experiment_id==e.id).order_by(BenchmarkRun.id)).all()
    return {"id":e.id,"name":e.name,"task_slug":e.task.slug,"status":e.status,"config":e.config,"runs":[{"id":r.id,"provider":r.provider,"model":r.model,"condition":r.condition,"status":r.status,"success":r.success,"test_pass_rate":r.test_pass_rate,"input_tokens":r.input_tokens,"output_tokens":r.output_tokens,"latency_ms":r.latency_ms,"cost_usd":r.estimated_cost_usd,"error":r.error,"metrics":r.metrics} for r in runs]}

@app.post(settings.api_prefix+"/benchmarks/{experiment_id:int}/cancel",status_code=202)
def cancel_experiment(experiment_id:int,db:Session=Depends(get_db)):
    exp=db.get(BenchmarkExperiment,experiment_id)
    if not exp: raise not_found("Benchmark experiment")
    if exp.status not in {"queued","running"}: raise ApiError(409,"invalid_state",f"Cannot cancel experiment in {exp.status!r} state")
    accepted=cancel_benchmark(experiment_id)
    if not accepted and exp.status=="queued":
        exp.status="cancelled"; exp.finished_at=dt.datetime.now(dt.timezone.utc); db.commit()
    return {"experiment_id":experiment_id,"status":"cancellation_requested" if accepted else "cancelled","cooperative":True,"note":"An active provider or sandbox call is allowed to finish before cancellation takes effect."}

@app.get(settings.api_prefix+"/benchmarks/compare")
def benchmark_compare(experiment_id:int,db:Session=Depends(get_db)):
    from app.models import BenchmarkReport
    report=db.scalar(select(BenchmarkReport).where(BenchmarkReport.experiment_id==experiment_id))
    if not report: raise not_found("Benchmark report")
    return report.summary

@app.post(settings.api_prefix+"/executions",status_code=202)
async def execute(payload:ExecutionCreate,db:Session=Depends(get_db)):
    bodies=[]; version_ids=[]
    for sid in payload.skill_ids:
        skill=db.get(Skill,sid)
        if not skill: raise validation_error(f"Unknown skill id {sid}")
        sv=skill.latest_version
        if sv: bodies.append(sv.body); version_ids.append(sv.id)
    try: p=get_provider(payload.provider)
    except ValueError as exc: raise validation_error(str(exc)) from exc
    prompt=build_prompt(bodies,payload.task)
    row=AgentExecution(task=payload.task,skill_version_ids=version_ids,provider=payload.provider,model=payload.model or p.default_model(),status="running"); db.add(row); db.commit(); db.refresh(row)
    started=dt.datetime.now(dt.timezone.utc)
    last_error=None; resp=None
    for attempt in range(payload.max_retries+1):
        try:
            resp=await p.generate(ProviderRequest(prompt=prompt,model=payload.model))
            row.retries=attempt; break
        except Exception as exc:
            last_error=exc; row.retries=attempt
    if resp is not None:
        row.model=resp.model
        row.status="completed"; row.output_text=redact_secrets(resp.text[:settings.max_output_chars]); row.input_tokens=resp.input_tokens; row.output_tokens=resp.output_tokens; row.estimated_cost_usd=resp.estimated_cost_usd; row.latency_ms=resp.latency_ms
    else:
        row.status="failed"
        row.error=str(last_error) if isinstance(last_error, ProviderError) else "Provider request failed"
    row.finished_at=dt.datetime.now(dt.timezone.utc); db.add(ExecutionLog(execution_id=row.id,level="info" if row.status=="completed" else "error",message=row.error or f"Execution {row.status}")); db.commit()
    if resp is None:
        raise ApiError(502, "provider_error", row.error, {"execution_id": row.id})
    return {"id":row.id,"status":row.status,"provider":row.provider,"model":row.model,"output":row.output_text,"error":row.error,"input_tokens":row.input_tokens,"output_tokens":row.output_tokens,"cost_usd":row.estimated_cost_usd,"latency_ms":row.latency_ms,"demonstration":row.provider=="mock"}

@app.get(settings.api_prefix+"/executions")
def executions(db:Session=Depends(get_db)):
    rows=db.scalars(select(AgentExecution).order_by(AgentExecution.created_at.desc()).limit(100)).all()
    return {"items":[{"id":x.id,"task":x.task[:120],"status":x.status,"provider":x.provider,"created_at":x.created_at.isoformat()} for x in rows]}

@app.get(settings.api_prefix+"/executions/{eid}")
def execution_detail(eid:int,db:Session=Depends(get_db)):
    x=db.get(AgentExecution,eid)
    if not x: raise not_found("Execution")
    logs=db.scalars(select(ExecutionLog).where(ExecutionLog.execution_id==eid).order_by(ExecutionLog.created_at)).all()
    return {"id":x.id,"task":x.task,"status":x.status,"provider":x.provider,"model":x.model,"output":x.output_text,"error":x.error,"logs":[{"level":l.level,"message":l.message,"created_at":l.created_at.isoformat()} for l in logs]}

@app.post(settings.api_prefix+"/skills/{slug}/optimize",status_code=201)
def optimize(slug:str,payload:OptimizeRequest,db:Session=Depends(get_db)):
    skill=get_skill(db,slug); sv=db.get(SkillVersion,payload.skill_version_id)
    if not sv or sv.skill_id!=skill.id: raise validation_error("Skill version does not belong to requested skill")
    return propose_candidate(db,sv,payload.created_by)

@app.get(settings.api_prefix+"/optimization/candidates")
def candidates(db:Session=Depends(get_db)):
    rows=db.scalars(select(OptimizationCandidate).order_by(OptimizationCandidate.created_at.desc())).all()
    return {"items":[{"id":c.id,"skill_version_id":c.skill_version_id,"proposed_version":c.proposed_version,"rationale":c.rationale,"status":c.status,"benchmark_delta":c.benchmark_delta,"created_at":c.created_at.isoformat()} for c in rows]}

@app.post(settings.api_prefix+"/optimization/candidates/{cid}/decision")
def candidate_decision(cid:int,payload:CandidateDecision,db:Session=Depends(get_db)):
    from app.services.optimizer import decide_candidate
    c=db.get(OptimizationCandidate,cid)
    if not c: raise not_found("Optimization candidate")
    return decide_candidate(db,c,payload.decision)

@app.get(settings.api_prefix+"/providers")
async def providers():
    result=[]
    for name,cls in PROVIDERS.items():
        inst=cls()
        availability=inst.is_available()
        available,detail=await availability if hasattr(availability,"__await__") else availability
        result.append({"name":name,"available":bool(available),"detail":detail,"default_model":inst.default_model()})
    return {"items":result}

@app.get(settings.api_prefix+"/dashboard/stats")
def dashboard_stats(db:Session=Depends(get_db)):
    total=db.scalar(select(func.count(Skill.id))) or 0
    runs=db.scalars(select(BenchmarkRun)).all()
    if not runs: return {"total_skills":total,"benchmark_runs":0,"success_rate":None,"avg_test_pass_rate":None,"avg_tokens":None,"avg_latency_ms":None,"avg_cost_usd":None,"demonstration":False,"message":"No benchmark results yet. Run a benchmark to populate metrics."}
    summaries={}
    for cond in ("baseline","skill_assisted"):
        selected=[r for r in runs if r.condition==cond]
        summaries[cond]=summarize_runs([{"status":r.status,"success":r.success,"test_pass_rate":r.test_pass_rate,"input_tokens":r.input_tokens,"output_tokens":r.output_tokens,"latency_ms":r.latency_ms,"estimated_cost_usd":r.estimated_cost_usd,"retries":r.retries} for r in selected])
    return {"total_skills":total,"benchmark_runs":len(runs),"success_rate":sum(r.success for r in runs)/len(runs),"avg_test_pass_rate":sum(r.test_pass_rate for r in runs)/len(runs),"avg_tokens":sum(r.input_tokens+r.output_tokens for r in runs)//len(runs),"avg_latency_ms":sum(r.latency_ms for r in runs)//len(runs),"avg_cost_usd":mean_cost([r.estimated_cost_usd for r in runs]),"conditions":summaries,"demonstration":any(r.provider=="mock" for r in runs),"message":"Metrics calculated from persisted benchmark runs."}

"""Conservative optimization candidate generation; human approval is mandatory."""
from __future__ import annotations
import datetime as dt, re
from sqlalchemy import select
from app.models import OptimizationCandidate,SkillVersion,BenchmarkRun,BenchmarkExperiment

def propose_candidate(db,sv:SkillVersion,created_by="optimizer"):
    body=sv.body
    # Suggestions are evidence-based heuristics, not automatic replacement.
    suggestions=[]
    if len(body)>9000: suggestions.append("Review for redundant prose; candidate is unusually long and may consume excess context tokens.")
    if body.count("## Workflow")>1: suggestions.append("Consolidate duplicate workflow sections.")
    if "## Validation criteria" not in body: suggestions.append("Add explicit, measurable validation criteria.")
    if not suggestions: suggestions.append("Benchmark runs do not currently identify a reliable weakness. Review held-out task results and edit manually; no speculative rewrite generated.")
    rationale=" ".join(suggestions)
    # Candidate body is a proposal with an appended, clearly isolated review note.
    proposed=body.rstrip()+"\n\n## Optimization review note\n\n"+"\n".join(f"- {x}" for x in suggestions)+"\n"
    major,minor,patch=(int(x) for x in sv.version.split(".")[0:3])
    version=f"{major}.{minor}.{patch+1}"
    c=OptimizationCandidate(skill_version_id=sv.id,proposed_version=version,proposed_body=proposed,rationale=rationale,status="proposed",created_by=created_by,benchmark_delta={"evidence":"Candidate is not automatically published. Run the same development and held-out benchmarks before approval."})
    db.add(c); db.commit(); db.refresh(c)
    return {"id":c.id,"proposed_version":c.proposed_version,"status":c.status,"rationale":c.rationale,"human_approval_required":True}

def decide_candidate(db,c:OptimizationCandidate,decision:str):
    if decision not in {"approve","reject","publish","rollback"}: raise ValueError("decision must be approve, reject, publish, or rollback")
    now=dt.datetime.now(dt.timezone.utc)
    if decision=="reject": c.status="rejected"
    elif decision=="approve": c.status="approved"
    elif decision=="publish":
        if c.status!="approved": raise ValueError("Candidate must be approved before publishing")
        parent=db.get(SkillVersion,c.skill_version_id)
        if not parent: raise ValueError("Source skill version missing")
        v=SkillVersion(skill_id=parent.skill_id,version=c.proposed_version,body=c.proposed_body,frontmatter={**parent.frontmatter,"version":c.proposed_version},checksum=SkillVersion.compute_checksum(c.proposed_body),status="published",parent_version_id=parent.id)
        parent.status="deprecated"; db.add(v); db.flush(); c.status="published"
    else:
        if c.status!="published": raise ValueError("Only published candidates can be rolled back")
        parent=db.get(SkillVersion,c.skill_version_id)
        if parent: parent.status="published"
        c.status="rolled_back"
    c.decided_at=now; db.commit()
    return {"id":c.id,"status":c.status,"decision":decision}

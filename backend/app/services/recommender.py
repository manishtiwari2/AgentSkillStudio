"""Metadata/keyword skill ranking, no LLM calls required."""
from __future__ import annotations
import re
from dataclasses import dataclass

@dataclass
class Recommendation:
    skill_id: int
    slug: str
    name: str
    score: float
    reasons: list[str]
    version: str

def _words(s: str) -> set[str]:
    return set(re.findall(r"[a-z0-9+#.]+", s.lower()))

def recommend(task: str, skills: list, top_k: int=5) -> list[Recommendation]:
    query=_words(task)
    out=[]
    for skill in skills:
        version=skill.latest_version
        if not version: continue
        meta=version.frontmatter or {}
        terms=_words(" ".join([skill.name,skill.slug,skill.description,meta.get("category", "")," ".join(meta.get("triggers",[]))," ".join(meta.get("languages",[]))," ".join(meta.get("frameworks",[]))]))
        overlap=query & terms
        score=len(overlap)/max(1,len(query))
        reasons=[]
        if overlap: reasons.append("Task terms match: "+", ".join(sorted(overlap)[:8]))
        for key,label in (("languages","language"),("frameworks","framework"),("triggers","trigger")):
            vals=meta.get(key,[]); vals=vals if isinstance(vals,list) else [vals]
            matched=[v for v in vals if _words(str(v)) & query]
            if matched: score+=.12; reasons.append(f"Matched {label}: {', '.join(matched)}")
        if skill.category and _words(skill.category.name)&query: score+=.08; reasons.append(f"Relevant category: {skill.category.name}")
        if score>0: out.append(Recommendation(skill.id,skill.slug,skill.name,round(min(score,1),4),reasons or ["Relevant metadata match"],version.version))
    return sorted(out,key=lambda x:(-x.score,x.slug))[:top_k]

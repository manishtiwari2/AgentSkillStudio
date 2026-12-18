"""Database-backed skill registry with filesystem import and version history."""
from __future__ import annotations
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from app.models import Category, Skill, SkillVersion
from app.services.skill_spec import parse_skill, slugify
from app.core.errors import not_found, conflict, validation_error

def ensure_category(db:Session,name:str)->Category:
    slug=slugify(name)
    obj=db.scalar(select(Category).where(Category.slug==slug))
    if not obj: obj=Category(name=name.title(),slug=slug,description=f"{name.title()} skills"); db.add(obj); db.flush()
    return obj

def seed_skills(db:Session,root:Path)->int:
    count=0
    for f in sorted(root.glob("*/SKILL.md")):
        text=f.read_text(encoding="utf-8"); parsed=parse_skill(text)
        if not parsed.valid: continue
        fm=parsed.frontmatter; slug=f.parent.name
        heading=next((line.lstrip('# ').strip() for line in parsed.body.splitlines() if line.startswith('# ')),None)
        display_name=heading or str(fm.get("name",slug)).replace("-"," ").title()
        skill=db.scalar(select(Skill).where(Skill.slug==slug))
        if not skill:
            cat=ensure_category(db,str(fm.get("category","general")))
            skill=Skill(slug=slug,name=display_name,description=str(fm.get("description","")),category=cat,author=str(fm.get("author","")),license=str(fm.get("license","MIT"))); db.add(skill); db.flush()
        elif skill.name==str(fm.get("name",slug)).replace("-"," ").title():
            skill.name=display_name
        version=str(fm.get("version","1.0.0"))
        exists=db.scalar(select(SkillVersion).where(SkillVersion.skill_id==skill.id,SkillVersion.version==version))
        if not exists:
            db.add(SkillVersion(skill_id=skill.id,version=version,body=text,frontmatter=fm,checksum=SkillVersion.compute_checksum(text),status="published")); count+=1
    db.commit(); return count

def list_skills(db:Session,q:str="",category:str="",limit:int=100,offset:int=0):
    stmt=select(Skill).options(selectinload(Skill.versions),selectinload(Skill.category)).order_by(Skill.slug)
    if q:
        like=f"%{q.lower()}%"; stmt=stmt.where((Skill.name.ilike(like))|(Skill.slug.ilike(like))|(Skill.description.ilike(like)))
    if category: stmt=stmt.join(Category).where(Category.slug==category)
    return db.scalars(stmt.offset(offset).limit(limit)).all()

def create_skill(db:Session,payload:dict)->Skill:
    if db.scalar(select(Skill.id).where(Skill.slug==payload["slug"])): raise conflict("Skill slug already exists")
    parsed=parse_skill(payload["body"])
    if not parsed.valid: raise validation_error("Invalid SKILL.md",{"errors":parsed.errors,"warnings":parsed.warnings})
    cat=ensure_category(db,payload.get("category") or parsed.frontmatter.get("category","general"))
    s=Skill(slug=payload["slug"],name=payload["name"],description=payload.get("description",parsed.frontmatter.get("description","")),category=cat,author=payload.get("author",""),license=payload.get("license","MIT")); db.add(s); db.flush()
    v=SkillVersion(skill_id=s.id,version=payload.get("version",parsed.frontmatter["version"]),body=payload["body"],frontmatter=parsed.frontmatter,checksum=SkillVersion.compute_checksum(payload["body"]),status=payload.get("status","draft")); db.add(v); db.commit(); db.refresh(s); return s

def get_skill(db:Session,slug:str)->Skill:
    s=db.scalar(select(Skill).options(selectinload(Skill.versions),selectinload(Skill.category)).where(Skill.slug==slug))
    if not s: raise not_found("Skill")
    return s

def add_version(db:Session,skill:Skill,version:str,body:str,status="draft"):
    parsed=parse_skill(body)
    if not parsed.valid: raise validation_error("Invalid SKILL.md",{"errors":parsed.errors})
    if db.scalar(select(SkillVersion.id).where(SkillVersion.skill_id==skill.id,SkillVersion.version==version)): raise conflict("Version already exists")
    v=SkillVersion(skill_id=skill.id,version=version,body=body,frontmatter=parsed.frontmatter,checksum=SkillVersion.compute_checksum(body),status=status,parent_version_id=skill.latest_version.id if skill.latest_version else None); db.add(v); db.commit(); db.refresh(v); return v

def as_dict(s:Skill):
    v=s.latest_version
    return {"id":s.id,"slug":s.slug,"name":s.name,"description":s.description,"category":s.category.slug if s.category else "general","author":s.author,"license":s.license,"latest_version":v.version if v else None,"status":v.status if v else "draft","version_count":len(s.versions),"versions":[{"id":x.id,"version":x.version,"status":x.status,"checksum":x.checksum,"created_at":x.created_at.isoformat()} for x in sorted(s.versions,key=lambda z:z.created_at,reverse=True)]}

"""AgentSkill Studio command line interface. Uses the local REST API by default;
local file commands (validate/export/install) work offline where possible.
"""
from __future__ import annotations
import json, os, re, shutil, time
from pathlib import Path
import httpx, typer
from rich import print
from rich.table import Table
from rich.console import Console

app=typer.Typer(no_args_is_help=True,help="Discover, install, execute, and evaluate portable Agent Skills.")
console=Console(); API=os.getenv("AGENTSKILL_STUDIO_API","http://localhost:8000/api/v1")

def request(method,path,**kwargs):
    try:
        r=httpx.request(method,API+path,timeout=180,**kwargs)
        if r.status_code>=400: raise typer.BadParameter(f"API {r.status_code}: {r.text[:1000]}")
        return r.json() if r.content else {}
    except httpx.ConnectError as exc: raise typer.BadParameter(f"Cannot connect to AgentSkill Studio API at {API}. Start the backend or set AGENTSKILL_STUDIO_API.") from exc

def emit(data,fmt):
    if fmt=="json": print(json.dumps(data,indent=2)); return
    if isinstance(data,list) and data and isinstance(data[0],dict):
        t=Table()
        for k in data[0]: t.add_column(k.replace("_"," ").title())
        for row in data: t.add_row(*(str(row.get(k,"")) for k in data[0]))
        console.print(t)
    else: print(data)

@app.command()
def init(path:Path=typer.Argument(Path("."),help="Project directory")):
    """Initialize AgentSkill Studio config and a portable skills folder."""
    path.mkdir(parents=True,exist_ok=True); (path/"skills").mkdir(exist_ok=True)
    env=path/".agentskill-studio.json"
    if not env.exists(): env.write_text(json.dumps({"api":"http://localhost:8000/api/v1","skills_dir":"./skills"},indent=2)+"\n")
    print(f"[green]Initialized[/green] AgentSkill Studio project at {path.resolve()}\nConfig: {env}")

@app.command("list")
def list_skills(category:str=typer.Option("","--category"),fmt:str=typer.Option("table","--format")):
    """List registry skills."""
    data=request("GET","/skills",params={"category":category} if category else {}).get("items",[]); emit(data,fmt)

@app.command()
def search(query:str=typer.Argument(...),fmt:str=typer.Option("table","--format")):
    """Search skills by name, description, and category."""
    emit(request("GET","/skills",params={"q":query}).get("items",[]),fmt)

@app.command()
def install(slug:str=typer.Argument(...),directory:Path=typer.Option(Path(".agent/skills"),"--dir")):
    """Install an exported portable skill package into a local agent skills directory."""
    data=request("GET",f"/skills/{slug}"); dest=directory/slug; dest.mkdir(parents=True,exist_ok=True); (dest/"SKILL.md").write_text(data["body"])
    print(f"[green]Installed[/green] {slug} → {dest}")

@app.command()
def uninstall(slug:str=typer.Argument(...),directory:Path=typer.Option(Path(".agent/skills"),"--dir")):
    """Remove a locally installed skill (only beneath the selected directory)."""
    root=directory.resolve(); dest=(root/slug).resolve()
    if root not in dest.parents: raise typer.BadParameter("Unsafe skill path")
    if not dest.exists(): raise typer.BadParameter(f"No installed skill at {dest}")
    shutil.rmtree(dest); print(f"[yellow]Removed[/yellow] {dest}")

@app.command()
def create(name:str=typer.Argument(...),directory:Path=typer.Option(Path("skills"),"--dir")):
    """Create a portable SKILL.md starter."""
    slug=re.sub(r"[^a-z0-9]+","-",name.lower()).strip("-"); dest=directory/slug; dest.mkdir(parents=True,exist_ok=False)
    body=f'''---\nname: {slug}\ndescription: Describe when this skill should activate.\nversion: 0.1.0\ncategory: general\ntriggers: []\nlanguages: []\nframeworks: []\nlicense: MIT\n---\n\n# {name}\n\n## When to use\n\n## Prerequisites\n\n## Workflow\n1. Inspect the relevant code and tests.\n2. Make the smallest correct change.\n3. Run tests and report evidence.\n\n## Example\n\n## Failure scenarios to test\n\n## Validation criteria\n- Define measurable acceptance criteria.\n'''
    (dest/"SKILL.md").write_text(body); print(f"[green]Created[/green] {dest/'SKILL.md'}")

@app.command()
def validate(path:Path=typer.Argument(...,exists=True,readable=True)):
    """Validate SKILL.md frontmatter, semver, and body."""
    content=path.read_text() if path.is_file() else (path/"SKILL.md").read_text()
    # Try local parser if package is on path, then API fallback.
    try:
        import sys; sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"backend")); from app.services.skill_spec import parse_skill
        result=parse_skill(content); data={"valid":result.valid,"errors":result.errors,"warnings":result.warnings}
    except ImportError:
        data=request("POST","/skills/validate",json={"body":content})
    print(json.dumps(data,indent=2));
    if not data["valid"]: raise typer.Exit(code=1)

@app.command()
def run(task:str=typer.Argument(...),skills:list[str]=typer.Option([],"--skill"),provider:str=typer.Option("mock","--provider")):
    """Run an agent task with optional skill slugs."""
    all_skills=request("GET","/skills").get("items",[]); ids=[]
    for slug in skills:
        found=next((s for s in all_skills if s["slug"]==slug),None)
        if not found: raise typer.BadParameter(f"Unknown skill: {slug}")
        ids.append(found["id"])
    out=request("POST","/executions",json={"task":task,"skill_ids":ids,"provider":provider}); print(out.get("output") or out)

@app.command()
def benchmark(task_slug:str=typer.Argument(...),skill_slug:str=typer.Option("debugging","--skill"),repeats:int=typer.Option(1,"--repeats",min=1,max=10),provider:str=typer.Option("mock","--provider")):
    """Run paired baseline and skill-assisted benchmark repetitions."""
    skill=request("GET",f"/skills/{skill_slug}"); vid=next((x["id"] for x in skill.get("versions",[]) if x["version"]==skill["latest_version"]),None)
    accepted=request("POST","/benchmarks",json={"task_slug":task_slug,"skill_version_id":vid,"repeats":repeats,"provider":provider})
    console.print(f"Benchmark #{accepted['experiment_id']} queued ({provider}{' · demonstration' if accepted.get('demonstration') else ''}).")
    for _ in range(360):
        state=request("GET",f"/benchmarks/{accepted['experiment_id']}")
        if state["status"] in {"completed","failed","cancelled"}: break
        time.sleep(.5)
    if state["status"]!="completed": raise typer.BadParameter(f"Benchmark ended with status {state['status']}: {state.get('config',{}).get('error','')}")
    report=request("GET","/benchmarks/compare",params={"experiment_id":accepted["experiment_id"]})
    print(json.dumps(report,indent=2))

@app.command()
def compare(experiment_id:int=typer.Argument(...)):
    """Show reproducible comparison for a stored experiment."""
    print(json.dumps(request("GET","/benchmarks/compare",params={"experiment_id":experiment_id}),indent=2))

@app.command()
def optimize(skill_slug:str=typer.Argument(...)):
    """Create a human-reviewed optimization candidate; never auto-publish."""
    skill=request("GET",f"/skills/{skill_slug}"); vid=next((x["id"] for x in skill.get("versions",[]) if x["version"]==skill["latest_version"]),None)
    print(request("POST",f"/skills/{skill_slug}/optimize",json={"skill_version_id":vid}))

@app.command()
def export(slug:str=typer.Argument(...),output:Path=typer.Option(Path("."),"--output")):
    """Export a portable SKILL.md package."""
    data=request("GET",f"/skills/{slug}"); dest=output/slug; dest.mkdir(parents=True,exist_ok=True); (dest/"SKILL.md").write_text(data["body"]); print(f"[green]Exported[/green] {dest}")

if __name__=="__main__": app()

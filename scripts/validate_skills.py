#!/usr/bin/env python3
"""Validate every portable skill package without calling a provider."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from app.services.skill_spec import parse_skill
root=Path(__file__).resolve().parents[1]/'skills'
files=sorted(root.glob('*/SKILL.md'))
if len(files)<10: raise SystemExit(f'Expected at least 10 skills; found {len(files)}')
failed=False
slugs=set()
for path in files:
    slug=path.parent.name
    if slug in slugs: print('duplicate directory',slug); failed=True
    slugs.add(slug)
    result=parse_skill(path.read_text(encoding='utf-8'))
    if result.valid: print(f'OK {slug} v{result.frontmatter.get("version")}')
    else: print(f'FAIL {slug}: {result.errors}'); failed=True
if failed: raise SystemExit(1)
print(f'Validated {len(files)} portable skills.')

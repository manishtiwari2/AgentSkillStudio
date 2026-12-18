from pathlib import Path
from app.services.skill_spec import parse_skill
SKILLS=Path(__file__).resolve().parents[2]/'skills'
def test_at_least_ten_valid_portable_skills():
 files=list(SKILLS.glob('*/SKILL.md')); assert len(files)>=10
 invalid=[(str(p),parse_skill(p.read_text()).errors) for p in files if not parse_skill(p.read_text()).valid]
 assert not invalid,invalid

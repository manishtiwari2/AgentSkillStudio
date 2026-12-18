from typer.testing import CliRunner
from agentskill_studio.cli import app

runner=CliRunner()
def test_help_lists_commands():
 result=runner.invoke(app,['--help'])
 assert result.exit_code==0 and 'benchmark' in result.output and 'validate' in result.output

def test_init_creates_config_and_skills_dir(tmp_path):
 result=runner.invoke(app,['init',str(tmp_path)])
 assert result.exit_code==0 and (tmp_path/'.agentskill-studio.json').exists() and (tmp_path/'skills').is_dir()

def test_create_makes_valid_skill_folder(tmp_path):
 result=runner.invoke(app,['create','tiny-check','--dir',str(tmp_path)])
 assert result.exit_code==0 and (tmp_path/'tiny-check'/'SKILL.md').exists()

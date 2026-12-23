"""Upgrade a populated legacy schema, not only a fresh metadata.create_all()."""
import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session

from app.models import AgentExecution, BenchmarkExperiment, BenchmarkRun, BenchmarkTask, EvaluationMetric


def test_upgrade_legacy_costs(tmp_path):
    url = f"sqlite:///{tmp_path / 'cost.db'}"
    engine = create_engine(url)

    def migrate(*args):
        subprocess.run([sys.executable, '-m', 'alembic', *args], check=True,
                       cwd=Path(__file__).resolve().parents[1], env={**os.environ, 'DATABASE_URL': url})

    migrate('upgrade', 'head')
    migrate('downgrade', '0001_initial')
    tables = ('agent_executions', 'benchmark_runs')
    for table in tables:
        columns = {c['name']: c for c in inspect(engine).get_columns(table)}
        assert not columns['estimated_cost_usd']['nullable']
    with Session(engine) as db:
        task = BenchmarkTask(slug='test', title='Test', prompt='test')
        exp = BenchmarkExperiment(name='example', task=task)
        for provider, cost in [('mock', 0.0), ('ollama', 0.0), ('openai', 0.5)]:
            run = BenchmarkRun(experiment=exp, condition='baseline', provider=provider, estimated_cost_usd=cost)
            db.add_all([run, AgentExecution(task='test', provider=provider, estimated_cost_usd=cost)])
            db.flush()
            db.add(EvaluationMetric(run_id=run.id, name='estimated_cost_usd', value=cost))
            db.add(EvaluationMetric(run_id=run.id, name='task_success', value=1))
        db.commit()
    migrate('upgrade', 'head')
    with Session(engine) as db:
        for model in (AgentExecution, BenchmarkRun):
            costs = {r.provider: r.estimated_cost_usd for r in db.query(model)}
            assert costs == {'mock': 0.0, 'ollama': None, 'openai': 0.5}
        assert db.query(EvaluationMetric).filter_by(name='estimated_cost_usd').count() == 2
        assert db.query(EvaluationMetric).filter_by(name='task_success').count() == 3
        assert db.execute(text('PRAGMA foreign_key_check')).all() == []

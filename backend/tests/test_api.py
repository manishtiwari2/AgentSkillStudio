from fastapi.testclient import TestClient
from app.main import app
import pytest, time

@pytest.fixture(scope='module')
def client():
 with TestClient(app) as c: yield c

def test_health(client):
 data=client.get('/health').json(); assert data['status']=='ok' and data['service']=='agentskill-studio-api'

def test_list_skills_has_ten(client):
 r=client.get('/api/v1/skills'); assert r.status_code==200 and len(r.json()['items'])>=10

def test_skill_validate_invalid(client):
 r=client.post('/api/v1/skills/validate',json={'body':'# missing frontmatter'}); assert r.status_code==200 and not r.json()['valid']

def test_recommend_debugging(client):
 r=client.post('/api/v1/skills/recommend',json={'task':'debug a python pagination bug'}); assert r.status_code==200 and r.json()['recommendations']

def test_execution_mock(client):
 r=client.post('/api/v1/executions',json={'task':'write a helper','provider':'mock'}); assert r.status_code==202 and r.json()['status']=='completed' and r.json()['demonstration']

def test_benchmark_end_to_end(client):
 sk=client.get('/api/v1/skills/debugging').json(); vid=sk['versions'][0]['id']
 r=client.post('/api/v1/benchmarks',json={'task_slug':'fix-off-by-one-pagination','skill_version_id':vid,'provider':'mock'}); assert r.status_code==202
 accepted=r.json(); assert accepted['status']=='queued' and accepted['demonstration'] is True
 for _ in range(100):
  detail=client.get(accepted['status_url']).json()
  if detail['status'] in {'completed','failed','cancelled'}: break
  time.sleep(.05)
 assert detail['status']=='completed'
 assert len(detail['runs'])==2
 report=client.get('/api/v1/benchmarks/compare',params={'experiment_id':accepted['experiment_id']}); assert report.status_code==200 and report.json()['paired_run_count']==1 and report.json()['demonstration'] is True
 assert client.post(f"/api/v1/benchmarks/{accepted['experiment_id']}/cancel").status_code==409
 data={'experiment_id':accepted['experiment_id']}
 from app.core.database import SessionLocal
 from app.models import EvaluationMetric,BenchmarkRun
 db=SessionLocal()
 try:
  run=db.query(BenchmarkRun).filter_by(experiment_id=data['experiment_id']).first()
  assert db.query(EvaluationMetric).filter_by(run_id=run.id).count()>=7
 finally: db.close()

def test_skill_import_update_and_soft_delete(client):
 body='''---
name: api-fixture
description: imported test skill
version: 1.0.0
category: testing
---
# Imported API Fixture

## Workflow
Do a test.
'''
 created=client.post('/api/v1/skills/import',json={'body':body}); assert created.status_code==201 and created.json()['name']=='Imported API Fixture'
 updated=client.put('/api/v1/skills/api-fixture',json={'description':'updated description'}); assert updated.status_code==200 and updated.json()['description']=='updated description'
 unchanged=client.put('/api/v1/skills/api-fixture',json={'category':''}); assert unchanged.status_code==200 and unchanged.json()['category']=='testing'
 deleted=client.delete('/api/v1/skills/api-fixture'); assert deleted.status_code==200 and deleted.json()['status']=='deprecated'

def test_provider_settings_never_expose_key(client):
 d=client.get('/api/v1/providers').json(); assert 'items' in d and all('key' not in p for p in d['items'])

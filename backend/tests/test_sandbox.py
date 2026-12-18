from app.sandbox.runner import run_files,SandboxError

def test_local_sandbox_runs_tests():
 r=run_files({'main.py':'print(4+5)\n'},['python','main.py'],timeout=5); assert r.returncode==0 and '9' in r.stdout

def test_sandbox_rejects_traversal():
 try: run_files({'../escape.py':'print(1)'},['python','../escape.py'])
 except SandboxError: pass
 else: assert False,'traversal should be rejected'

def test_timeout_recorded():
 r=run_files({'main.py':'import time; time.sleep(2)'},['python','main.py'],timeout=1); assert r.timed_out

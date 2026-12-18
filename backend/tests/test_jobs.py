from threading import Event
import time
from app.services import jobs

def test_benchmark_cancellation_signal_is_cooperative(monkeypatch):
    entered=Event(); finished=Event(); observed=[]
    def fake_run(db,task_slug,skill_version_id,repeats,provider,model,name,experiment_id,cancel_event):
        entered.set()
        for _ in range(100):
            if cancel_event.is_set():
                observed.append(True); break
            time.sleep(.005)
        finished.set()
    monkeypatch.setattr(jobs,"run_benchmark",fake_run)
    jobs.submit_benchmark(999999,"task",None,1,"mock","","test")
    assert entered.wait(3)
    assert jobs.cancel_benchmark(999999) is True
    assert finished.wait(3)
    assert observed==[True]
    # Worker finally block releases its process-local cancellation entry.
    for _ in range(50):
        with jobs._lock:
            if 999999 not in jobs._events: break
        time.sleep(.01)
    with jobs._lock: assert 999999 not in jobs._events

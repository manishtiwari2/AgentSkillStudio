"""Sandbox execution. Docker mode is preferred; local mode is explicitly NOT
an isolation boundary and is only for trusted local demos/tests.
"""
from __future__ import annotations
import os, shutil, subprocess, sys, tempfile, time, uuid
from pathlib import Path
from app.core.config import get_settings

class SandboxError(RuntimeError): pass

class SandboxResult:
    def __init__(self,returncode:int,stdout:str,stderr:str,elapsed_ms:int,backend:str,timed_out:bool=False):
        self.returncode=returncode; self.stdout=stdout; self.stderr=stderr; self.elapsed_ms=elapsed_ms; self.backend=backend; self.timed_out=timed_out

def run_files(files:dict[str,str], command:list[str], timeout:int|None=None) -> SandboxResult:
    settings=get_settings(); timeout=timeout or settings.sandbox_timeout_seconds
    if not files or any(not isinstance(k,str) or not isinstance(v,str) for k,v in files.items()): raise SandboxError("files must map relative paths to text")
    for name in files:
        p=Path(name)
        if p.is_absolute() or ".." in p.parts: raise SandboxError(f"unsafe path: {name}")
    docker_ok=shutil.which("docker") is not None
    backend=settings.sandbox_backend
    if backend=="docker" and not docker_ok: raise SandboxError("Docker requested but binary unavailable")
    use_docker=(backend=="docker" or (backend=="auto" and docker_ok))
    with tempfile.TemporaryDirectory(prefix="agentskill-studio-") as tmp:
        root=Path(tmp)
        # The container runs as UID 65534 and needs read/execute access to the
        # ephemeral root; it still receives a read-only bind mount.
        root.chmod(0o755)
        for name,content in files.items():
            target=root/name; target.parent.mkdir(parents=True,exist_ok=True); target.write_text(content,encoding="utf-8")
        started=time.perf_counter()
        if use_docker:
            # Mount only the temporary workspace read-only; disable network and
            # drop capabilities. The container receives no host secrets/socket.
            image=os.getenv("AGENTSKILL_STUDIO_SANDBOX_IMAGE","agentskill-studio-sandbox:latest")
            container_name=f"agentskill-studio-sandbox-{uuid.uuid4().hex}"
            cmd=["docker","run","--rm","--name",container_name,"--network=none","--read-only","--cap-drop=ALL","--security-opt=no-new-privileges","--pids-limit=64",f"--memory={settings.sandbox_memory_mb}m",f"--cpus={settings.sandbox_cpus}","--user","65534:65534","--tmpfs","/tmp:rw,noexec,nosuid,size=64m","-v",f"{root}:/workspace:ro","-w","/workspace",image,*command]
        else:
            # Warning: local execution has access to the host user and is not safe for untrusted code.
            cmd=[sys.executable, *command[1:]] if command[0]=="python" else command
        env={"PATH":os.environ.get("PATH","/usr/bin:/bin"),"PYTHONDONTWRITEBYTECODE":"1","HOME":tmp}
        if os.name=="nt":
            for name in ("SYSTEMROOT","WINDIR","TEMP","TMP"):
                if name in os.environ: env[name]=os.environ[name]
        try:
            proc=subprocess.run(cmd,cwd=None if use_docker else root,capture_output=True,text=True,timeout=timeout,env=env,check=False)
            out=proc.stdout[:settings.sandbox_max_output_bytes]; err=proc.stderr[:settings.sandbox_max_output_bytes]
            return SandboxResult(proc.returncode,out,err,int((time.perf_counter()-started)*1000),"docker" if use_docker else "local-fallback")
        except subprocess.TimeoutExpired as exc:
            if use_docker:
                subprocess.run(["docker","rm","-f",container_name],capture_output=True,timeout=15,env=env,check=False)
            out=(exc.stdout or "")[:settings.sandbox_max_output_bytes]; err=(exc.stderr or "")[:settings.sandbox_max_output_bytes]
            return SandboxResult(-1,str(out),str(err),int((time.perf_counter()-started)*1000),"docker" if use_docker else "local-fallback",True)

#!/usr/bin/env python3
"""Own the local demo app, IAP forwards, and live VM as one safe lifecycle."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import uuid

try:
    import fcntl
except ImportError:  # Keep this opt-in macOS controller import-safe elsewhere.
    fcntl = None


PROJECT = "project-81161ad2-4ad2-43bd-8b1"
ZONE = "asia-southeast1-c"
INSTANCE = "footage-ollama"
PORTS = (8765, 11435, 18771)
MODEL = "qwen3-vl:2b-instruct"
OLLAMA_URL = "http://127.0.0.1:11435"
LIVE_URL = "http://127.0.0.1:18771"
APP_URL = "http://127.0.0.1:8765"
REMOTE_RUNTIME = "~/footage-live/runtime"


class DemoError(RuntimeError):
    pass


def command_identity(pid: int):
    """Return stable PID/start-time/argv identity, or None if PID is absent."""
    try:
        started=subprocess.run(["ps","-p",str(pid),"-o","lstart="],capture_output=True,text=True,check=True).stdout.strip()
        command=subprocess.run(["ps","-p",str(pid),"-o","command="],capture_output=True,text=True,check=True).stdout.strip()
        pgid=int(subprocess.run(["ps","-p",str(pid),"-o","pgid="],capture_output=True,text=True,check=True).stdout.strip())
    except (OSError,subprocess.CalledProcessError,ValueError):
        return None
    if not started or not command:
        return None
    return {"pid":pid,"started":started,"command":command,
            "command_sha256":hashlib.sha256(command.encode()).hexdigest(),"pgid":pgid}


def identity_matches(record):
    if not record:
        return False
    current=command_identity(int(record["pid"]))
    return bool(current and current["started"]==record.get("started") and
                current["command_sha256"]==record.get("command_sha256") and
                current["pgid"]==int(record.get("pgid",-1)))


def port_owners(port: int):
    try:
        result=subprocess.run(["lsof","-nP","-iTCP:%d"%port,"-sTCP:LISTEN","-t"],
                              capture_output=True,text=True,check=False)
    except OSError as exc:
        raise DemoError("lsof is required to check local port ownership.") from exc
    return {int(line) for line in result.stdout.splitlines() if line.strip().isdigit()}


def listener_available(port: int, owned_group: int | None = None):
    owners=port_owners(port)
    if not owners:
        return True
    if owned_group is not None:
        members={}
        try:
            rows=subprocess.run(["ps","-axo","pid=,pgid="],capture_output=True,text=True,check=True).stdout.splitlines()
            members={int(p.strip()):int(g.strip()) for p,g in (line.split() for line in rows)}
        except (OSError,ValueError,subprocess.CalledProcessError):
            members={}
        if owners.issubset({pid for pid,group in members.items() if group==owned_group}):
            return True
    return False


def http_json(url, *, method="GET", token=None, timeout=4):
    headers={"Accept":"application/json"}
    body=None
    if token:
        headers["Authorization"]=f"Bearer {token}"
    req=Request(url,method=method,headers=headers,data=body)
    try:
        with urlopen(req,timeout=timeout) as response:
            return json.load(response)
    except HTTPError as exc:
        detail=""
        try:
            payload=json.loads(exc.read())
            detail=str(payload.get("detail",payload))
        except Exception:
            detail=""
        raise DemoError(f"HTTP {exc.code} from {url}: {detail or 'request rejected'}") from exc
    except (URLError,TimeoutError,socket.timeout,OSError) as exc:
        raise DemoError(f"Cannot reach {url}: {exc}") from exc


class DemoController:
    def __init__(self, repo: Path, *, state_dir: Path | None=None):
        self.repo=Path(repo).resolve()
        self.state_dir=Path(state_dir or self.repo/"data"/"demo-control")
        self.state_path=self.state_dir/"state.json"
        self.lock_path=self.state_dir/"lock"
        self.logs=self.state_dir/"logs"
        self.py=self.repo/".venv"/"bin"/"python"

    def locked(self):
        return _StateLock(self)

    def load(self):
        if not self.state_path.exists():
            return None
        try:
            return json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError,ValueError) as exc:
            raise DemoError(f"Demo state is unreadable; preserving it at {self.state_path}.") from exc

    def save(self,state):
        self.state_dir.mkdir(parents=True,exist_ok=True)
        fd,temp_name=tempfile.mkstemp(prefix="state-",suffix=".tmp",dir=self.state_dir)
        try:
            os.fchmod(fd,0o600)
            with os.fdopen(fd,"w",encoding="utf-8") as stream:
                json.dump(state,stream,ensure_ascii=False,indent=2)
                stream.write("\n"); stream.flush(); os.fsync(stream.fileno())
            os.replace(temp_name,self.state_path)
            os.chmod(self.state_path,0o600)
        finally:
            try: os.unlink(temp_name)
            except FileNotFoundError: pass

    @staticmethod
    def terminate_command_group(process):
        """Stop and reap a command's owned process group after timeout/interrupt."""
        try: os.killpg(process.pid,signal.SIGTERM)
        except ProcessLookupError: pass
        try:
            process.communicate(timeout=2)
        except subprocess.TimeoutExpired:
            try: os.killpg(process.pid,signal.SIGKILL)
            except ProcessLookupError: pass
            process.communicate()

    def run(self,args,*,timeout=30,input_text=None,env=None):
        process=None
        try:
            process=subprocess.Popen(args,cwd=self.repo,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                stdin=subprocess.PIPE if input_text is not None else subprocess.DEVNULL,
                text=True,env=env,start_new_session=True,close_fds=True)
            stdout,stderr=process.communicate(input=input_text,timeout=timeout)
            return subprocess.CompletedProcess(args,process.returncode,stdout,stderr)
        except subprocess.TimeoutExpired as exc:
            if process is not None:
                self.terminate_command_group(process)
            raise DemoError(f"Command timed out after {timeout}s: {args[0]}") from exc
        except OSError as exc:
            raise DemoError(f"Command failed: {args[0]} ({exc})") from exc
        except BaseException:
            if process is not None:
                try: self.terminate_command_group(process)
                except BaseException: pass
            raise

    def checked(self,args,*,timeout=30,input_text=None,env=None):
        result=self.run(args,timeout=timeout,input_text=input_text,env=env)
        if result.returncode:
            summary=result.stderr.strip().splitlines()[-1:] or result.stdout.strip().splitlines()[-1:]
            raise DemoError(summary[0] if summary else f"Command failed: {args[0]}")
        return result.stdout

    def describe_vm(self):
        text=self.checked(["gcloud","compute","instances","describe",INSTANCE,
            f"--project={PROJECT}",f"--zone={ZONE}","--format=json"],timeout=30)
        try: data=json.loads(text)
        except ValueError as exc: raise DemoError("gcloud returned invalid instance metadata.") from exc
        return {"status":data.get("status"),"id":str(data.get("id")),"self_link":data.get("selfLink")}

    def fast_preflight(self):
        if not self.py.is_file(): raise DemoError(f"Missing project venv: {self.py}")
        for name in ("gcloud","lsof","ps"):
            if shutil.which(name) is None: raise DemoError(f"Required command not found: {name}")
        for script in ("scripts/check-local.py","scripts/check-live.py"):
            if not (self.repo/script).is_file(): raise DemoError(f"Missing prerequisite checker: {script}")
        owners={port:port_owners(port) for port in PORTS}
        busy={port:pids for port,pids in owners.items() if pids}
        if busy:
            summary=", ".join(f"{port} (PID {','.join(map(str,sorted(pids)))})" for port,pids in busy.items())
            raise DemoError(f"Local ports are already in use: {summary}. No process or VM was changed.")

    def new_state(self,vm):
        run_id=uuid.uuid4().hex
        return {"version":1,"runtime_id":run_id,"demo_token":secrets.token_urlsafe(32),
            "created_at":time.time(),"phase":"starting","project":PROJECT,"zone":ZONE,
            "instance":INSTANCE,"instance_marker":vm,"vm_status_before":vm["status"],
            "remote_live_root":os.environ.get("DEMO_REMOTE_LIVE_ROOT","~/footage-live/runtime"),
            "vm_started_by_attempt":False,"backend_started_by_attempt":False,
            "processes":{},"stop_requested":False,"ready_to_stop":False}

    def start(self,*,no_browser=False,ssh_timeout=180):
        with self.locked():
            existing=self.load()
            if existing and self.healthy_run(existing):
                print("Demo is already running and healthy; reusing the existing run.")
                if not no_browser: self.open_browser()
                return 0
            if existing:
                if self.recover_missing_app(existing):
                    if not no_browser: self.open_browser()
                    return 0
                raise DemoError("A prior demo run has partial or stale state. Run `./scripts/demo.sh status`; its state was preserved and no resources were changed.")
            self.fast_preflight()
            vm=self.describe_vm()
            if vm["status"] not in ("RUNNING","TERMINATED","STOPPED"):
                raise DemoError(f"VM state {vm['status']!r} is not safe for startup.")
            state=self.new_state(vm); self.save(state)
            try:
                print("Khởi động VM và chờ SSH sẵn sàng…",flush=True)
                self.ensure_vm(state,timeout=ssh_timeout)
                print("Mở SSH tunnel tới Ollama và live backend…",flush=True)
                self.start_tunnel(state)
                self.wait_url(OLLAMA_URL+"/api/tags",timeout=30)
                env=self.local_env(state)
                print("Kiểm tra môi trường local…",flush=True)
                check_local=self.run([str(self.py),"scripts/check-local.py"],timeout=90,env=env)
                if check_local.returncode:
                    raise DemoError((check_local.stderr+check_local.stdout).strip().splitlines()[-1])
                print("Kiểm tra live backend trên VM…",flush=True)
                self.start_backend(state)
                check_live=self.run([str(self.py),"scripts/check-live.py"],timeout=45,env=env)
                if check_live.returncode:
                    raise DemoError((check_live.stderr+check_live.stdout).strip().splitlines()[-1])
                print("Khởi động ứng dụng local…",flush=True)
                self.start_app(state,env)
                self.wait_app(state,timeout=30)
                self.finish_start(state)
                if not no_browser:
                    try: self.open_browser()
                    except Exception as exc: print(f"WARNING: demo is ready, but browser could not open automatically: {exc}")
                print("Demo đã sẵn sàng: http://127.0.0.1:8765/#kho-video",flush=True)
                return 0
            except BaseException as exc:
                print(f"Khởi động thất bại: {exc or type(exc).__name__}. Bắt đầu thu hồi tài nguyên của lượt này…",flush=True)
                self.rollback(state)
                raise

    def recover_missing_app(self,state):
        """Recreate only the local app when this run's VM and tunnel are still healthy."""
        if state.get("stop_requested") or state.get("ready_to_stop"):
            return False
        processes=state.get("processes",{})
        if identity_matches(processes.get("app")):
            return False
        tunnel=processes.get("tunnel")
        if not identity_matches(tunnel):
            return False
        vm=self.describe_vm()
        marker=state.get("instance_marker",{})
        if vm["status"]!="RUNNING" or vm["id"]!=marker.get("id"):
            return False
        if not listener_available(11435,tunnel.get("pgid")) or not listener_available(18771,tunnel.get("pgid")):
            return False
        if not listener_available(8765):
            raise DemoError("Port 8765 is used by an app outside this launcher. Stop that app after its current work finishes, then run `./scripts/demo.sh start` again; launcher state and VPS services were preserved.")
        qwen=http_json(OLLAMA_URL+"/api/tags")
        if MODEL not in {item.get("name") for item in qwen.get("models",[])}:
            return False
        backend=http_json(LIVE_URL+"/api/live/config")
        if backend.get("protocol_version")!=2:
            return False
        print("Khôi phục ứng dụng local cho phiên demo hiện có…",flush=True)
        self.start_app(state,self.local_env(state))
        self.wait_app(state,timeout=30)
        self.finish_start(state)
        print("Đã khôi phục app; tunnel và VM được giữ nguyên.",flush=True)
        return True

    def healthy_run(self,state):
        try:
            vm=self.describe_vm()
            if vm["status"]!="RUNNING" or vm["id"]!=state.get("instance_marker",{}).get("id"):
                return False
            for name in ("tunnel","app"):
                if not identity_matches(state.get("processes",{}).get(name)):
                    return False
            if not listener_available(11435,state["processes"]["tunnel"]["pgid"]): return False
            if not listener_available(18771,state["processes"]["tunnel"]["pgid"]): return False
            if not listener_available(8765,state["processes"]["app"]["pgid"]): return False
            qwen=http_json(OLLAMA_URL+"/api/tags")
            if MODEL not in {item.get("name") for item in qwen.get("models",[])}: return False
            backend=http_json(LIVE_URL+"/api/live/config")
            if backend.get("protocol_version")!=2: return False
            demo=http_json(APP_URL+"/api/demo/status",token=state["demo_token"])
            return demo.get("runtime_id")==state.get("runtime_id") and not demo.get("shutdown_requested")
        except Exception:
            return False

    def ensure_vm(self,state,*,timeout):
        vm=self.describe_vm()
        if vm["id"]!=state["instance_marker"]["id"]:
            raise DemoError("GCP instance identity changed during startup.")
        if vm["status"] in ("TERMINATED","STOPPED"):
            # Persist ownership before issuing an async mutation so a timeout or
            # interrupted gcloud client still leaves enough state to roll back.
            state["vm_started_by_attempt"]=True; state["phase"]="vm_starting"; self.save(state)
            self.checked(["gcloud","compute","instances","start",INSTANCE,
                f"--project={PROJECT}",f"--zone={ZONE}","--quiet","--async"],timeout=30)
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            current=self.describe_vm()
            if current["id"]!=state["instance_marker"]["id"]:
                raise DemoError("GCP instance identity changed while waiting for boot.")
            if current["status"]=="RUNNING": break
            time.sleep(3)
        else: raise DemoError("Timed out waiting for VM RUNNING.")
        state["phase"]="vm_running"; self.save(state)
        deadline=time.monotonic()+timeout
        last_error=None
        reported_retry=False
        while time.monotonic()<deadline:
            try:
                probe_timeout=min(60,max(1,deadline-time.monotonic()))
                result=self.run(["gcloud","compute","ssh",INSTANCE,f"--project={PROJECT}",
                    f"--zone={ZONE}","--tunnel-through-iap","--command=true"],timeout=probe_timeout)
                if result.returncode==0: return
                last_error=result.stderr.strip().splitlines()[-1:] or ["SSH not ready"]
            except DemoError as exc:
                last_error=[str(exc)]
            if not reported_retry:
                print(f"SSH chưa sẵn sàng ({last_error[0]}); tiếp tục thử trong thời hạn khởi động…",flush=True)
                reported_retry=True
            time.sleep(5)
        raise DemoError(f"SSH boot readiness timed out: {last_error[0]}")

    def spawn(self,name,args,env=None):
        self.logs.mkdir(parents=True,exist_ok=True)
        log=(self.logs/f"{name}.log").open("ab",buffering=0)
        try:
            process=subprocess.Popen(args,cwd=self.repo,env=env or os.environ.copy(),
                stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                start_new_session=True,close_fds=True)
        finally:
            log.close()
        record=None; previous=None; stable=0
        for _ in range(40):
            record=command_identity(process.pid)
            if record and record==previous: stable+=1
            elif record: stable=1
            if stable>=3: break
            previous=record
            if process.poll() is not None: break
            time.sleep(.1)
        if stable<3: raise DemoError(f"Could not verify stable {name} process identity.")
        return record

    def start_tunnel(self,state):
        args=["gcloud","compute","ssh",INSTANCE,f"--project={PROJECT}",f"--zone={ZONE}",
            "--tunnel-through-iap","--","-N","-o","ExitOnForwardFailure=yes",
            "-o","ServerAliveInterval=30","-o","ServerAliveCountMax=3",
            "-L","127.0.0.1:11435:127.0.0.1:11434",
            "-L","127.0.0.1:18771:127.0.0.1:8771"]
        record=self.spawn("tunnel",args)
        state["processes"]["tunnel"]=record; state["phase"]="tunnel_starting"; self.save(state)
        deadline=time.monotonic()+30
        while time.monotonic()<deadline:
            if not identity_matches(record): raise DemoError("SSH tunnel exited before both forwards opened.")
            if all(port_owners(port) and listener_available(port,record["pgid"]) for port in (11435,18771)):
                state["phase"]="tunnel_ready"; self.save(state); return
            time.sleep(.2)
        raise DemoError("Timed out waiting for SSH tunnel forwards on 11435 and 18771.")

    def wait_url(self,url,*,timeout):
        deadline=time.monotonic()+timeout; last=None
        while time.monotonic()<deadline:
            try: return http_json(url,timeout=3)
            except DemoError as exc: last=exc; time.sleep(.5)
        raise DemoError(f"Readiness timeout for {url}: {last}")

    def remote_call(self,operation,state,*,timeout=45):
        payload={"operation":operation,"runtime_id":state["runtime_id"],
            "backend_token":os.environ.get("LIVE_BACKEND_TOKEN"),
            "runtime_root":state.get("remote_live_root","~/footage-live/runtime")}
        script=REMOTE_HELPER
        command="python3 -c "+shlex.quote("exec("+repr(script)+")")
        args=["gcloud","compute","ssh",INSTANCE,f"--project={PROJECT}",f"--zone={ZONE}",
              "--tunnel-through-iap",f"--command={command}"]
        output=self.checked(args,timeout=timeout,input_text=json.dumps(payload))
        try: return json.loads(output.splitlines()[-1])
        except (ValueError,IndexError) as exc: raise DemoError("VPS helper returned invalid status JSON.") from exc

    def start_backend(self,state):
        state["backend_start_requested"]=True
        state["phase"]="backend_start_requested"
        self.save(state)
        # The remote helper can spend up to 45s probing health and another
        # 5s proving cleanup. Leave room for SSH/IAP overhead before gcloud's
        # outer timeout can sever that cleanup path.
        remote=self.remote_call("start",state,timeout=100)
        if remote.get("protocol_version")!=2 or not remote.get("available"):
            raise DemoError("VPS live backend did not become healthy protocol v2.")
        state["remote_backend"]={"pid":remote.get("pid"),"start_ticks":remote.get("start_ticks"),
            "command_sha256":remote.get("command_sha256"),"started_by_attempt":bool(remote.get("started_by_demo")),
            "reused":bool(remote.get("reused"))}
        state["backend_started_by_attempt"]=bool(remote.get("started_by_demo"))
        state["phase"]="backend_ready"; self.save(state)
        self.wait_url(LIVE_URL+"/api/live/config",timeout=45)

    def local_env(self,state):
        env=os.environ.copy()
        footage_root=Path(os.environ.get("FOOTAGE_DEMO_FOOTAGE_ROOT",str(self.repo/"data"/"local")))
        live_root=Path(os.environ.get("FOOTAGE_DEMO_LIVE_ROOT",str(self.repo/"data"/"live-demo")))
        env.update({"LIVE_ROLE":"local","FOOTAGE_OLLAMA_URL":OLLAMA_URL,
            "LIVE_BACKEND_URL":LIVE_URL,"FOOTAGE_ROOT":str(footage_root),
            "LIVE_ROOT":str(live_root),
            "FOOTAGE_DEMO_ID":state["runtime_id"],"FOOTAGE_DEMO_TOKEN":state["demo_token"]})
        return env

    def start_app(self,state,env):
        args=[str(self.py),"-m","uvicorn","footage_search.app:app","--host","127.0.0.1","--port","8765"]
        record=self.spawn("app",args,env)
        state["processes"]["app"]=record; state["phase"]="app_starting"; self.save(state)

    def wait_app(self,state,*,timeout):
        deadline=time.monotonic()+timeout; last=None
        while time.monotonic()<deadline:
            record=state["processes"].get("app")
            if not identity_matches(record): raise DemoError("Local app exited before readiness.")
            try:
                data=http_json(APP_URL+"/api/demo/status",token=state["demo_token"],timeout=2)
                if data.get("runtime_id")==state["runtime_id"]: return
            except DemoError as exc: last=exc
            time.sleep(.25)
        raise DemoError(f"Local app readiness timed out: {last}")

    def finish_start(self,state):
        state["phase"]="running"; state["started_at"]=time.time(); self.save(state)

    def open_browser(self):
        chrome=Path("/Applications/Google Chrome.app")
        args=["open","-a","Google Chrome",APP_URL+"/#kho-video"] if chrome.exists() else ["open",APP_URL+"/#kho-video"]
        result=subprocess.run(args,capture_output=True,text=True,check=False)
        if result.returncode:
            raise DemoError(result.stderr.strip() or "open command failed")
        return None

    def rollback(self,state):
        state["phase"]="rollback"; self.save(state)
        print("Rollback: dừng app local nếu đã chạy…",flush=True)
        self.stop_process(state,"app")
        remote_clean=not state.get("backend_start_requested")
        if state.get("backend_start_requested"):
            print("Rollback: xác nhận/dừng backend VPS do lượt này khởi chạy…",flush=True)
            try:
                response=self.remote_call("rollback",state,timeout=45)
                remote_clean=response.get("stopped") is True
            except Exception:
                remote_clean=False
        print("Rollback: đóng SSH tunnel nếu đã mở…",flush=True)
        self.stop_process(state,"tunnel")
        if state.get("vm_started_by_attempt"):
            print("Rollback: tắt VM do lượt này khởi chạy và chờ xác nhận…",flush=True)
            try: self.stop_vm(state,timeout=360)
            except Exception: pass
        remaining=any(identity_matches(item) for item in state.get("processes",{}).values())
        vm_clean=bool(state.get("vm_started_by_attempt") and self.vm_terminated(state))
        vm_obligation_clean=not state.get("vm_started_by_attempt") or vm_clean
        if not remaining and vm_obligation_clean and (remote_clean or vm_clean):
            self.state_path.unlink(missing_ok=True)
        else:
            state["phase"]="partial_cleanup"
            state["remote_cleanup_confirmed"]=remote_clean or vm_clean
            self.save(state)

    def stop_process(self,state,name):
        record=state.get("processes",{}).get(name)
        if not record: return
        if not identity_matches(record):
            # PID disappeared or was reused; never signal a replacement process.
            return
        try: os.killpg(int(record["pgid"]),signal.SIGTERM)
        except ProcessLookupError: return
        deadline=time.monotonic()+10
        while time.monotonic()<deadline and identity_matches(record): time.sleep(.1)
        if identity_matches(record):
            raise DemoError(f"Owned {name} process did not stop after SIGTERM; state retained.")

    def vm_terminated(self,state):
        try:
            vm=self.describe_vm()
            return vm["id"]==state["instance_marker"]["id"] and vm["status"] in ("TERMINATED","STOPPED")
        except Exception: return False

    def stop_vm(self,state,*,timeout):
        vm=self.describe_vm()
        if vm["id"]!=state["instance_marker"]["id"]:
            raise DemoError("GCP instance marker changed; refusing to stop a different VM.")
        if vm["status"] in ("TERMINATED","STOPPED"): return
        if vm["status"]!="STOPPING":
            state["vm_stop_requested"]=True; state["phase"]="vm_stopping"; self.save(state)
            self.checked(["gcloud","compute","instances","stop",INSTANCE,
                f"--project={PROJECT}",f"--zone={ZONE}","--quiet","--async"],timeout=30)
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            current=self.describe_vm()
            if current["id"]!=state["instance_marker"]["id"]:
                raise DemoError("GCP instance marker changed while stopping.")
            if current["status"] in ("TERMINATED","STOPPED"): return
            time.sleep(3)
        raise DemoError("Timed out waiting for VM termination; state retained.")

    def stop(self,*,timeout=180,poll_interval=2):
        with self.locked():
            state=self.load()
            if not state:
                print("No managed demo run; nothing stopped.")
                return 0
            if not state.get("ready_to_stop"):
                state["stop_requested"]=True; self.save(state)
                print("Đang yêu cầu dừng và chờ upload/live capture hoàn tất…",flush=True)
                if state.get("processes",{}).get("app"):
                    self.ensure_app_owned_or_live(state)
                else:
                    # A startup that failed before the app was spawned has no
                    # browser work to drain; retry cleanup of only recorded
                    # resources is safe.
                    state["ready_to_stop"]=True
                    state["phase"]="ready_to_stop"
                    self.save(state)
                if state.get("ready_to_stop"):
                    payload={"ready_to_stop":True,"active_live_sessions":[],"pending_uploads":[],"pending_live_spool_bytes":{}}
                else:
                    prepared=http_json(APP_URL+"/api/demo/prepare-stop",method="POST",token=state["demo_token"],timeout=5)
                    self._check_runtime(prepared,state)
                    deadline=time.monotonic()+timeout
                    payload=prepared
                    while not payload.get("ready_to_stop") and time.monotonic()<deadline:
                        print(self.drain_summary(payload),flush=True)
                        time.sleep(poll_interval)
                        payload=http_json(APP_URL+"/api/demo/status",token=state["demo_token"],timeout=5)
                        self._check_runtime(payload,state)
                    if not payload.get("ready_to_stop"):
                        state["phase"]="stop_waiting"; self.save(state)
                        raise DemoError("Stop deadline reached with live capture/upload work still pending. No processes, tunnel, or VM were stopped; retry `stop` after the browser finishes.")
                    state["ready_to_stop"]=True; state["stop_payload"]=payload; state["phase"]="ready_to_stop"; self.save(state)
            self.ensure_no_unowned_listeners(state)
            print("Dừng ứng dụng local…",flush=True)
            self.stop_process(state,"app")
            state["phase"]="app_stopped"; self.save(state)
            print("Đóng SSH tunnel…",flush=True)
            self.stop_process(state,"tunnel")
            state["phase"]="tunnel_stopped"; self.save(state)
            print("Tắt VM và xác nhận trạng thái…",flush=True)
            self.stop_vm(state,timeout=360)
            state["phase"]="vm_stopped"; self.save(state)
            self.state_path.unlink(missing_ok=True)
            print("Đã dừng demo và xác nhận VM đã tắt. Video và database được giữ nguyên.",flush=True)
            return 0

    def ensure_app_owned_or_live(self,state):
        record=state.get("processes",{}).get("app")
        if identity_matches(record): return
        try:
            status=http_json(APP_URL+"/api/demo/status",token=state["demo_token"],timeout=3)
            if status.get("runtime_id")==state.get("runtime_id"): return
        except DemoError: pass
        raise DemoError("The recorded local app is unavailable; refusing stop because drain status cannot be confirmed. State is preserved.")

    @staticmethod
    def _check_runtime(payload,state):
        if payload.get("runtime_id")!=state.get("runtime_id"):
            raise DemoError("Demo API runtime ID does not match saved run state; refusing to stop processes or VM.")

    def ensure_no_unowned_listeners(self,state):
        records=state.get("processes",{})
        for port,name in ((8765,"app"),(11435,"tunnel"),(18771,"tunnel")):
            group=(records.get(name) or {}).get("pgid")
            if not listener_available(port,group):
                raise DemoError(f"Port {port} is now owned by an unrelated process; leaving VM and services intact.")

    @staticmethod
    def drain_summary(payload):
        active=payload.get("active_live_sessions",[])
        uploads=payload.get("pending_uploads",[])
        spool=payload.get("pending_live_spool_bytes",{})
        return f"Waiting for safe drain: live={len(active)}, uploads={len(uploads)}, unacked_spool_bytes={sum(spool.values())}."

    def status(self):
        with self.locked():
            return self._status_locked()

    def _status_locked(self):
        state=self.load()
        if not state:
            print("No managed demo run.")
            return 0
        vm=self.describe_vm()
        print(f"Run {state['runtime_id']} · phase={state.get('phase')} · VM={vm['status']} · started_by_this_attempt={state.get('vm_started_by_attempt')}")
        for name,record in state.get("processes",{}).items():
            print(f"{name}: {'owned/running' if identity_matches(record) else 'not-running-or-identity-changed'} pid={record.get('pid')}")
        for port in PORTS:
            print(f"port {port}: listeners={sorted(port_owners(port))}")
        try:
            response=http_json(APP_URL+"/api/demo/status",token=state["demo_token"],timeout=3)
            print("drain:",json.dumps({k:response.get(k) for k in ("ready_to_stop","active_live_sessions","pending_uploads","pending_live_spool_bytes")},ensure_ascii=False))
        except DemoError as exc:
            print(f"app API: {exc}")
        return 0


class _StateLock:
    def __init__(self,controller): self.controller=controller; self.stream=None
    def __enter__(self):
        if fcntl is None:
            raise DemoError("The VM-managed demo launcher requires macOS; use the local app commands on this platform.")
        self.controller.state_dir.mkdir(parents=True,exist_ok=True)
        self.stream=self.controller.lock_path.open("a+")
        os.chmod(self.controller.lock_path,0o600)
        fcntl.flock(self.stream.fileno(),fcntl.LOCK_EX)
        return self
    def __exit__(self,*exc):
        fcntl.flock(self.stream.fileno(),fcntl.LOCK_UN)
        self.stream.close()


def identity_remote(record):
    return bool(record and record.get("pid") and record.get("start_ticks") and record.get("command_sha256"))


REMOTE_HELPER = r'''import fcntl,hashlib,json,os,pathlib,socket,subprocess,sys,time,urllib.request
req=json.loads(sys.stdin.readline() or "{}")
runtime=req.get("runtime_id")
runtime_root=pathlib.Path(os.path.expanduser(req.get("runtime_root") or "~/footage-live/runtime"))
root=runtime_root/"demo-control"
root.mkdir(parents=True,exist_ok=True)
lock=(root/"lock").open("a+");fcntl.flock(lock.fileno(),fcntl.LOCK_EX)
statefile=root/"backend.json"
def port_pids(port):
 inodes=set();needle=f":{port:04X}"
 for table in ("/proc/net/tcp","/proc/net/tcp6"):
  try:lines=pathlib.Path(table).read_text().splitlines()[1:]
  except OSError:continue
  for line in lines:
   cols=line.split()
   if len(cols)>9 and cols[1].endswith(needle) and cols[3]=="0A":inodes.add(cols[9])
 found=set()
 for entry in pathlib.Path("/proc").iterdir():
  if not entry.name.isdigit():continue
  try:fds=list((entry/"fd").iterdir())
  except OSError:continue
  for fd in fds:
   try:link=os.readlink(fd)
   except OSError:continue
   if link.startswith("socket:[") and link[8:-1] in inodes:found.add(int(entry.name))
 return found
def proc(pid):
 try:
  stat=pathlib.Path(f"/proc/{pid}/stat").read_text().split()
  cmd=pathlib.Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0",b" ").decode().strip()
  return {"pid":int(pid),"start_ticks":stat[21],"command_sha256":hashlib.sha256(cmd.encode()).hexdigest(),"command":cmd}
 except Exception:return None
def owned(rec):
 cur=proc(rec.get("pid")) if rec else None
 return bool(cur and cur["start_ticks"]==rec.get("start_ticks") and cur["command_sha256"]==rec.get("command_sha256"))
def health():
 try:
  headers={"Accept":"application/json"}
  if req.get("backend_token"):headers["Authorization"]="Bearer "+req["backend_token"]
  request=urllib.request.Request("http://127.0.0.1:8771/api/live/config",headers=headers)
  with urllib.request.urlopen(request,timeout=3) as r:data=json.load(r)
  if data.get("protocol_version")!=2 or data.get("role")!="cloud":return None
  expected=str(runtime_root.resolve())
  for pid in port_pids(8771):
   cmd=pathlib.Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0",b" ").decode()
   env=pathlib.Path(f"/proc/{pid}/environ").read_bytes().split(b"\0")
   values={x.split(b"=",1)[0].decode(errors="ignore"):x.split(b"=",1)[1].decode(errors="ignore") for x in env if b"=" in x}
   if "uvicorn" in cmd and "footage_search.app:app" in cmd and "8771" in cmd and values.get("LIVE_ROLE")=="cloud" and str(pathlib.Path(values.get("LIVE_ROOT","")).resolve())==expected:return data
  return None
 except Exception:return None
old={}
try:old=json.loads(statefile.read_text())
except Exception:pass
op=req.get("operation")
if op=="start":
 ok=health()
 if ok:out={"available":True,"protocol_version":2,"reused":True,"started_by_demo":False}
 else:
  s=socket.socket()
  try:s.bind(("127.0.0.1",8771));free=True
  except OSError:free=False
  finally:s.close()
  if not free:raise SystemExit("port 8771 is occupied by an unhealthy or unowned process; refusing to replace it")
  app=pathlib.Path.home()/"footage-live"/"app"
  venv=pathlib.Path.home()/"footage-live"/"venv"/"bin"/"python"
  log=root/"backend.log"
  env=os.environ.copy();env.update({"LIVE_ROLE":"cloud","LIVE_ROOT":str(runtime_root),"FOOTAGE_ROOT":str(pathlib.Path.home()/"footage-live"/"upload-placeholder"),"FOOTAGE_OLLAMA_URL":"http://127.0.0.1:11434"})
  token=req.get("backend_token")
  if token:env["LIVE_BACKEND_TOKEN"]=token
  with log.open("ab",buffering=0) as stream:
   p=subprocess.Popen([str(venv),"-m","uvicorn","footage_search.app:app","--host","127.0.0.1","--port","8771"],cwd=app,env=env,stdin=subprocess.DEVNULL,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True,close_fds=True)
  time.sleep(.1);rec=proc(p.pid)
  if not rec:
   try:p.terminate();p.wait(timeout=5)
   except Exception:
    try:p.kill()
    except Exception:pass
   raise SystemExit("could not establish remote backend process identity; spawned process was terminated")
  rec.update({"runtime_id":runtime,"started_by_demo":True})
  statefile.write_text(json.dumps(rec));statefile.chmod(0o600)
  end=time.monotonic()+45;ok=None
  while time.monotonic()<end:
   ok=health()
   if ok:break
   if not owned(rec):break
   time.sleep(.25)
  if not ok:
   # A failed readiness probe must not strand a process created by this
   # attempt. Re-check PID start ticks and command hash before signalling it.
   if owned(rec):
    try:os.killpg(os.getpgid(int(rec["pid"])),15)
    except ProcessLookupError:pass
   for _ in range(50):
    if not owned(rec):break
    time.sleep(.1)
   exited=not owned(rec)
   if exited:
    try:
     persisted=json.loads(statefile.read_text())
     if persisted.get("runtime_id")==runtime and persisted.get("command_sha256")==rec.get("command_sha256"):
      statefile.unlink()
    except Exception:pass
   else:raise SystemExit("live backend failed readiness and its owned process did not exit; ownership state retained")
   raise SystemExit("live backend failed protocol-v2 health readiness; owned startup process rolled back; inspect ~/footage-live/runtime/demo-control/backend.log")
  out={"available":True,"protocol_version":2,"reused":False,"started_by_demo":True,"pid":rec["pid"],"start_ticks":rec["start_ticks"],"command_sha256":rec["command_sha256"]}
elif op=="rollback":
 if not old:
  out={"stopped":True,"reason":"no backend recorded for this attempt"}
 elif old.get("runtime_id")!=runtime or not old.get("started_by_demo"):
  out={"stopped":True,"reason":"backend was not started by this attempt"}
 elif not pathlib.Path(f"/proc/{old.get('pid')}").exists():
  try:
   statefile.unlink()
  except FileNotFoundError:pass
  out={"stopped":True,"reason":"owned backend process is already absent"}
 elif owned(old):
  try:os.killpg(os.getpgid(int(old["pid"])),15)
  except ProcessLookupError:pass
  for _ in range(100):
   if not pathlib.Path(f"/proc/{old['pid']}").exists():break
   time.sleep(.1)
  if not pathlib.Path(f"/proc/{old['pid']}").exists():
   try:
    persisted=json.loads(statefile.read_text())
    if persisted.get("runtime_id")==runtime and persisted.get("command_sha256")==old.get("command_sha256"):
     statefile.unlink()
   except FileNotFoundError:pass
   out={"stopped":True}
  else:out={"stopped":False,"reason":"owned backend did not exit after SIGTERM"}
 else:
  out={"stopped":False,"reason":"backend ownership cannot be verified; state retained"}
else:raise SystemExit("unsupported remote operation")
print(json.dumps(out))
'''


def main(argv=None):
    parser=argparse.ArgumentParser(description="Start or stop the Mac footage-search demo as one managed run.")
    sub=parser.add_subparsers(dest="action",required=True)
    start=sub.add_parser("start"); start.add_argument("--no-browser",action="store_true")
    start.add_argument("--ssh-timeout",type=int,default=180)
    stop=sub.add_parser("stop"); stop.add_argument("--timeout",type=int,default=180)
    stop.add_argument("--poll-interval",type=float,default=2)
    sub.add_parser("status")
    args=parser.parse_args(argv)
    if sys.platform != "darwin":
        print("The VM-managed demo launcher is macOS-only; run the local app directly on this platform.",file=sys.stderr)
        return 1
    repo=Path(__file__).resolve().parents[1]
    state_dir=Path(os.environ.get("FOOTAGE_DEMO_STATE_DIR",str(repo/"data"/"demo-control")))
    controller=DemoController(repo,state_dir=state_dir)
    try:
        if args.action=="start": return controller.start(no_browser=args.no_browser,ssh_timeout=args.ssh_timeout)
        if args.action=="stop": return controller.stop(timeout=args.timeout,poll_interval=args.poll_interval)
        return controller.status()
    except DemoError as exc:
        print(f"ERROR: {exc}",file=sys.stderr)
        return 1


if __name__=="__main__":
    raise SystemExit(main())

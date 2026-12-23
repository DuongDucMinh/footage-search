"""Offline safety tests for the one-command Mac demo lifecycle."""
from __future__ import annotations

import json
import io
import itertools
import os
from pathlib import Path
import socket
import subprocess
import sys
import signal
import time
from urllib.error import URLError

import pytest

if sys.platform == "win32":
    pytest.skip("The managed VM controller is macOS-only.", allow_module_level=True)

from scripts import demo


def test_launcher_opens_intro_without_starting_capture(tmp_path, monkeypatch):
    controller = demo.DemoController(tmp_path, state_dir=tmp_path / "control")
    calls = []

    def record(args, **kwargs):
        calls.append(args)
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(demo.subprocess, "run", record)
    controller.open_browser()
    assert len(calls) == 1
    assert calls[0][-1] == demo.APP_URL + "/"


def test_launcher_refuses_non_macos_before_touching_state_or_gcp(monkeypatch,capsys):
    monkeypatch.setattr(demo.sys,"platform","linux")
    assert demo.main(["status"])==1
    assert "macOS-only" in capsys.readouterr().err


def fake_state(controller):
    state={"version":1,"runtime_id":"test-run","demo_token":"test-token",
        "phase":"running","project":demo.PROJECT,"zone":demo.ZONE,
        "instance":demo.INSTANCE,"instance_marker":{"id":"123","status":"RUNNING"},
        "vm_started_by_attempt":False,"backend_started_by_attempt":False,
        "processes":{"app":{"pid":111,"started":"start-app","command":"app",
                             "command_sha256":"app-hash","pgid":111},
                     "tunnel":{"pid":222,"started":"start-tunnel","command":"tunnel",
                                "command_sha256":"tunnel-hash","pgid":222}},
        "stop_requested":False,"ready_to_stop":False}
    controller.save(state)
    return state


def test_state_file_is_private_and_round_trips(tmp_path):
    controller=demo.DemoController(tmp_path,state_dir=tmp_path/"control")
    state=fake_state(controller)
    assert controller.load()==state
    assert os.stat(controller.state_path).st_mode & 0o777 == 0o600


def test_repeated_healthy_start_is_idempotent(tmp_path,monkeypatch):
    controller=demo.DemoController(tmp_path,state_dir=tmp_path/"control")
    fake_state(controller)
    monkeypatch.setattr(controller,"healthy_run",lambda state:True)
    monkeypatch.setattr(controller,"fast_preflight",lambda:pytest.fail("healthy repeat must not preflight/start"))
    monkeypatch.setattr(controller,"open_browser",lambda:None)
    assert controller.start(no_browser=True)==0


def test_start_recovers_missing_managed_app_without_restarting_tunnel_or_vm(tmp_path,monkeypatch):
    controller=demo.DemoController(tmp_path,state_dir=tmp_path/"control")
    state=fake_state(controller)
    monkeypatch.setattr(controller,"healthy_run",lambda _state:False)
    monkeypatch.setattr(demo,"identity_matches",lambda record: record.get("pid")==222)
    monkeypatch.setattr(controller,"describe_vm",lambda:{"id":"123","status":"RUNNING"})
    monkeypatch.setattr(demo,"listener_available",lambda *_args:True)
    monkeypatch.setattr(demo,"http_json",lambda url,**_kwargs:
        {"models":[{"name":demo.MODEL}]} if url.endswith("/api/tags") else {"protocol_version":2})
    started=[]
    def start_app(saved,env):
        started.append((saved,env))
        saved["processes"]["app"]={"pid":333}
    monkeypatch.setattr(controller,"start_app",start_app)
    monkeypatch.setattr(controller,"wait_app",lambda *_args,**_kwargs:None)
    monkeypatch.setattr(controller,"finish_start",lambda saved:saved.update(phase="running"))
    assert controller.start(no_browser=True)==0
    assert len(started)==1
    assert started[0][1]["FOOTAGE_OLLAMA_URL"]==demo.OLLAMA_URL
    assert started[0][1]["FOOTAGE_DEMO_ID"]=="test-run"
    assert state["processes"]["tunnel"]["pid"]==222


def test_start_recovery_refuses_manual_app_on_8765_and_preserves_state(tmp_path,monkeypatch):
    controller=demo.DemoController(tmp_path,state_dir=tmp_path/"control")
    state=fake_state(controller)
    monkeypatch.setattr(controller,"healthy_run",lambda _state:False)
    monkeypatch.setattr(demo,"identity_matches",lambda record: record.get("pid")==222)
    monkeypatch.setattr(controller,"describe_vm",lambda:{"id":"123","status":"RUNNING"})
    monkeypatch.setattr(demo,"listener_available",lambda port,*_args:port!=8765)
    monkeypatch.setattr(controller,"start_app",lambda *_args:pytest.fail("must not replace an unowned app"))
    with pytest.raises(demo.DemoError,match="used by an app outside this launcher"):
        controller.start(no_browser=True)
    assert controller.load()==state


def test_port_conflict_fails_before_gcp_vm_inspection(tmp_path,monkeypatch):
    controller=demo.DemoController(tmp_path)
    controller.py.parent.mkdir(parents=True,exist_ok=True)
    controller.py.touch()
    for script in ("scripts/check-local.py","scripts/check-live.py"):
        (tmp_path/script).parent.mkdir(parents=True,exist_ok=True)
        (tmp_path/script).touch()
    monkeypatch.setattr(demo.shutil,"which",lambda _name:"/usr/bin/fake")
    monkeypatch.setattr(demo,"port_owners",lambda port:{9000} if port==8765 else set())
    monkeypatch.setattr(controller,"describe_vm",lambda:pytest.fail("must fail before touching GCP"))
    with pytest.raises(demo.DemoError,match="ports are already in use"):
        controller.start(no_browser=True)


def test_stop_deadline_preserves_state_and_never_stops_processes_or_vm(tmp_path,monkeypatch):
    controller=demo.DemoController(tmp_path,state_dir=tmp_path/"control")
    state=fake_state(controller)
    monkeypatch.setattr(controller,"ensure_app_owned_or_live",lambda _state:None)
    monkeypatch.setattr(demo,"http_json",lambda *a,**k:{"runtime_id":"test-run","ready_to_stop":False,
        "active_live_sessions":["live-1"],"pending_uploads":[],"pending_live_spool_bytes":{}})
    monkeypatch.setattr(controller,"stop_process",lambda *_:pytest.fail("must wait before signal"))
    monkeypatch.setattr(controller,"stop_vm",lambda *_a,**_k:pytest.fail("must wait before stopping VM"))
    with pytest.raises(demo.DemoError,match="No processes, tunnel, or VM were stopped"):
        controller.stop(timeout=0,poll_interval=0)
    persisted=controller.load()
    assert persisted and persisted["stop_requested"] is True
    assert persisted["phase"]=="stop_waiting"


def test_stop_drains_before_signalling_and_stopping_vm(tmp_path,monkeypatch):
    controller=demo.DemoController(tmp_path,state_dir=tmp_path/"control")
    state=fake_state(controller)
    monkeypatch.setattr(controller,"ensure_app_owned_or_live",lambda _state:None)
    responses=iter([
        {"runtime_id":"test-run","ready_to_stop":False,"active_live_sessions":["live-1"],"pending_uploads":[],"pending_live_spool_bytes":{}},
        {"runtime_id":"test-run","ready_to_stop":True,"active_live_sessions":[],"pending_uploads":[],"pending_live_spool_bytes":{}},
    ])
    monkeypatch.setattr(demo,"http_json",lambda *a,**k:next(responses))
    events=[]
    monkeypatch.setattr(controller,"ensure_no_unowned_listeners",lambda _state:None)
    monkeypatch.setattr(controller,"stop_process",lambda _state,name:events.append(("process",name,_state["ready_to_stop"])))
    monkeypatch.setattr(controller,"stop_vm",lambda _state,timeout:events.append(("vm",timeout,_state["ready_to_stop"])))
    assert controller.stop(timeout=2,poll_interval=0)==0
    assert events==[("process","app",True),("process","tunnel",True),("vm",360,True)]
    assert not controller.state_path.exists()


def test_never_signals_pid_if_identity_has_changed(tmp_path,monkeypatch):
    controller=demo.DemoController(tmp_path)
    signals=[]
    monkeypatch.setattr(demo,"identity_matches",lambda _record:False)
    monkeypatch.setattr(demo.os,"killpg",lambda *args:signals.append(args))
    controller.stop_process({"processes":{"app":{"pid":123,"pgid":123}}},"app")
    assert signals==[]


def test_remote_helper_receives_optional_secret_on_stdin_not_command_args(tmp_path,monkeypatch):
    controller=demo.DemoController(tmp_path)
    monkeypatch.setenv("LIVE_BACKEND_TOKEN","secret-value-for-test")
    captured={}
    def fake_checked(args,**kwargs):
        captured["args"]=args;captured["input"]=kwargs["input_text"]
        return json.dumps({"available":True,"protocol_version":2,"reused":True})
    monkeypatch.setattr(controller,"checked",fake_checked)
    controller.remote_call("start",{"runtime_id":"test-run"})
    assert "secret-value-for-test" not in " ".join(captured["args"])
    assert json.loads(captured["input"])["backend_token"]=="secret-value-for-test"


def test_startup_rollback_stops_only_vm_started_by_attempt(tmp_path,monkeypatch):
    controller=demo.DemoController(tmp_path,state_dir=tmp_path/"control")
    stopped=[]
    monkeypatch.setattr(controller,"stop_process",lambda _state,name:stopped.append(name))
    monkeypatch.setattr(controller,"stop_vm",lambda *_a,**_k:stopped.append("vm"))
    monkeypatch.setattr(controller,"vm_terminated",lambda _state:True)
    state=fake_state(controller)
    controller.rollback(state)
    assert stopped==["app","tunnel"]


def test_remote_helper_cleans_its_process_when_health_never_becomes_ready(tmp_path,monkeypatch):
    class FakeProcess:
        pid=654321
    class FakeSocket:
        def bind(self,_address): pass
        def close(self): pass
    original_read_text=Path.read_text
    original_read_bytes=Path.read_bytes
    alive={"pid":True}
    def read_text(path,*args,**kwargs):
        if str(path)=="/proc/654321/stat":
            if not alive["pid"]: raise FileNotFoundError(path)
            return " ".join(["1"]*21+["fake-start"])
        return original_read_text(path,*args,**kwargs)
    def read_bytes(path,*args,**kwargs):
        if str(path)=="/proc/654321/cmdline":
            return b"/home/demo/venv/bin/python\0-m\0uvicorn\0footage_search.app:app\0--port\08771\0"
        return original_read_bytes(path,*args,**kwargs)
    killed=[]
    monkeypatch.setattr(Path,"home",classmethod(lambda _cls:tmp_path))
    monkeypatch.setattr(Path,"read_text",read_text)
    monkeypatch.setattr(Path,"read_bytes",read_bytes)
    monkeypatch.setattr(subprocess,"Popen",lambda *_a,**_k:FakeProcess())
    monkeypatch.setattr(socket,"socket",FakeSocket)
    monkeypatch.setattr("urllib.request.urlopen",lambda *_a,**_k:(_ for _ in ()).throw(URLError("offline")))
    monkeypatch.setattr(os,"getpgid",lambda pid:pid)
    def killpg(pid,sig):
        killed.append((pid,sig)); alive["pid"]=False
    monkeypatch.setattr(os,"killpg",killpg)
    monkeypatch.setattr(time,"sleep",lambda _seconds:None)
    ticks=itertools.count()
    monkeypatch.setattr(time,"monotonic",lambda:next(ticks))
    monkeypatch.setattr(sys,"stdin",io.StringIO(json.dumps({"operation":"start","runtime_id":"startup-run",
        "runtime_root":str(tmp_path/"footage-live"/"runtime"),"backend_token":None})+"\n"))
    with pytest.raises(SystemExit,match="owned startup process rolled back"):
        exec(demo.REMOTE_HELPER,{"__name__":"__main__"})
    statefile=tmp_path/"footage-live"/"runtime"/"demo-control"/"backend.json"
    assert killed==[(654321,15)]
    assert not statefile.exists()


def test_lost_remote_start_response_is_journaled_and_rollback_is_attempted(tmp_path,monkeypatch):
    controller=demo.DemoController(tmp_path,state_dir=tmp_path/"control")
    state=fake_state(controller)
    state["vm_started_by_attempt"]=False
    controller.save(state)
    calls=[]
    def remote_call(operation,_state,**_kwargs):
        calls.append(operation)
        if operation=="start":
            # The SSH transport fails after the remote helper may have started its process.
            raise demo.DemoError("SSH response lost")
        return {"stopped":True}
    monkeypatch.setattr(controller,"remote_call",remote_call)
    monkeypatch.setattr(controller,"stop_process",lambda *_args,**_kwargs:None)
    monkeypatch.setattr(demo,"identity_matches",lambda _record:False)
    with pytest.raises(demo.DemoError,match="SSH response lost"):
        controller.start_backend(state)
    journal=controller.load()
    assert journal["backend_start_requested"] is True
    controller.rollback(journal)
    assert calls==["start","rollback"]
    assert not controller.state_path.exists()


def test_rollback_retains_state_if_attempt_created_vm_but_stop_failed(tmp_path,monkeypatch):
    controller=demo.DemoController(tmp_path,state_dir=tmp_path/"control")
    state=fake_state(controller)
    state["vm_started_by_attempt"]=True
    state["backend_start_requested"]=True
    controller.save(state)
    monkeypatch.setattr(controller,"stop_process",lambda *_args,**_kwargs:None)
    monkeypatch.setattr(controller,"remote_call",lambda *_args,**_kwargs:{"stopped":True})
    monkeypatch.setattr(controller,"stop_vm",lambda *_args,**_kwargs:(_ for _ in ()).throw(demo.DemoError("stop failed")))
    monkeypatch.setattr(controller,"vm_terminated",lambda _state:False)
    monkeypatch.setattr(demo,"identity_matches",lambda _record:False)
    controller.rollback(state)
    retained=controller.load()
    assert retained and retained["phase"]=="partial_cleanup"
    assert retained["vm_started_by_attempt"] is True


def test_ensure_vm_retries_transient_ssh_probe_timeout(tmp_path,monkeypatch,capsys):
    controller=demo.DemoController(tmp_path,state_dir=tmp_path/"control")
    state=fake_state(controller)
    state["phase"]="starting"
    monkeypatch.setattr(controller,"describe_vm",lambda:{"id":"123","status":"RUNNING"})
    results=iter([
        demo.DemoError("Command timed out after 35s: gcloud"),
        subprocess.CompletedProcess(["gcloud"],0,"","")])
    calls=[]
    def run(args,**kwargs):
        calls.append((args,kwargs))
        result=next(results)
        if isinstance(result,Exception): raise result
        return result
    monkeypatch.setattr(controller,"run",run)
    monkeypatch.setattr(time,"monotonic",lambda:0)
    monkeypatch.setattr(time,"sleep",lambda _seconds:None)
    controller.ensure_vm(state,timeout=180)
    assert len(calls)==2
    assert all(call[0][0:3]==["gcloud","compute","ssh"] for call in calls)
    assert "tiếp tục thử" in capsys.readouterr().out
    assert controller.load()["phase"]=="vm_running"


def test_command_timeout_kills_and_reaps_only_its_owned_process_group(tmp_path,monkeypatch):
    controller=demo.DemoController(tmp_path,state_dir=tmp_path/"control")
    class FakeProcess:
        pid=4242
        returncode=None
        def __init__(self): self.communicate_calls=0; self.reaped=False
        def communicate(self,*_args,**_kwargs):
            self.communicate_calls+=1
            if self.communicate_calls<=2:
                raise subprocess.TimeoutExpired(["fake-command"],1)
            self.reaped=True
            self.returncode=-signal.SIGKILL
            return "",""
    process=FakeProcess()
    popen_kwargs={}
    def popen(_args,**kwargs):
        popen_kwargs.update(kwargs)
        return process
    monkeypatch.setattr(subprocess,"Popen",popen)
    signalled=[]
    monkeypatch.setattr(demo.os,"killpg",lambda pgid,sig:signalled.append((pgid,sig)))
    with pytest.raises(demo.DemoError,match="Command timed out"):
        controller.run(["fake-command"],timeout=1)
    assert popen_kwargs["start_new_session"] is True
    assert signalled==[(4242,signal.SIGTERM),(4242,signal.SIGKILL)]
    assert process.reaped is True


def test_keyboard_interrupt_reaps_owned_process_before_propagating(tmp_path,monkeypatch):
    controller=demo.DemoController(tmp_path,state_dir=tmp_path/"control")
    class FakeProcess:
        pid=5252
        returncode=None
        def __init__(self): self.communicate_calls=0; self.reaped=False
        def communicate(self,*_args,**_kwargs):
            self.communicate_calls+=1
            if self.communicate_calls==1:
                raise KeyboardInterrupt()
            self.reaped=True
            self.returncode=-signal.SIGTERM
            return "",""
    process=FakeProcess()
    popen_kwargs={}
    def popen(_args,**kwargs):
        popen_kwargs.update(kwargs)
        return process
    monkeypatch.setattr(subprocess,"Popen",popen)
    signalled=[]
    monkeypatch.setattr(demo.os,"killpg",lambda pgid,sig:signalled.append((pgid,sig)))
    with pytest.raises(KeyboardInterrupt):
        controller.run(["fake-command"],timeout=30)
    assert popen_kwargs["start_new_session"] is True
    assert signalled==[(5252,signal.SIGTERM)]
    assert process.reaped is True


def test_remote_rollback_skips_inaccessible_pid_and_retains_ownership_record(tmp_path,monkeypatch):
    root=tmp_path/"runtime"/"demo-control"
    root.mkdir(parents=True)
    statefile=root/"backend.json"
    statefile.write_text(json.dumps({"runtime_id":"test-run","started_by_demo":True,
        "pid":654321,"start_ticks":"123","command_sha256":"owned-hash"}))
    original_read_text=Path.read_text
    original_exists=Path.exists
    killed=[]
    def read_text(path,*args,**kwargs):
        if str(path)=="/proc/654321/stat":
            raise PermissionError(path)
        return original_read_text(path,*args,**kwargs)
    def exists(path):
        if str(path)=="/proc/654321":
            return True
        return original_exists(path)
    monkeypatch.setattr(Path,"read_text",read_text)
    monkeypatch.setattr(Path,"exists",exists)
    monkeypatch.setattr(os,"killpg",lambda *args:killed.append(args))
    monkeypatch.setattr(sys,"stdin",io.StringIO(json.dumps({"operation":"rollback",
        "runtime_id":"test-run","runtime_root":str(tmp_path/"runtime")})+"\n"))
    result=[]
    monkeypatch.setattr("builtins.print",lambda value:result.append(json.loads(value)))
    exec(demo.REMOTE_HELPER,{"__name__":"__main__"})
    assert result==[{"stopped":False,"reason":"backend ownership cannot be verified; state retained"}]
    assert killed==[]
    assert statefile.exists()

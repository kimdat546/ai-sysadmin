"""Only a fake executable is invoked. JSON is intentionally an assumed schema."""
from contextlib import closing
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time

import pytest

from app import sandbox_executor as ex, sandbox_sbx as sx, sandbox_sbx_json as wire
from app.sandbox_ledger import Denied, Ledger, JOB, make_plan
from app.sandbox_driver import FakeDriver, Spec

SHA = "a" * 40
INTENT = "b" * 32
SID = "sbx_demo_123"

# Separate interpreter; no Python mock of subprocess. Writes only synthetic
# records in its isolated cwd. Exact fixture response shape is not live data.
FAKE = r'''
from pathlib import Path
import json, os, sys,time,subprocess
args=sys.argv[1:]
home=Path.cwd()
case=(home/"case").read_text()
log=home/"calls"
with log.open("a") as f: f.write(json.dumps({"args":args,"env":dict(os.environ)})+"\n")
assert args[0]=="--no-input"
verb=args[1] if args[1]=="version" else args[2]
if case=="hang-"+verb:
    child=subprocess.Popen([sys.executable,"-c","import time; time.sleep(60)"])
    (home/"child-pid.tmp").write_text(str(child.pid))
    (home/"child-pid.tmp").replace(home/"child-pid")
    time.sleep(60)
if case=="big-"+verb:
    print("x"*40000)
    print("y"*40000,file=sys.stderr)
    sys.exit(0)
if verb=="version":
    print("sbx v0.57.1" if case=="bad-version" else "sbx v0.57.0")
    sys.exit(0)
assert args[1]=="--cloud"
sid="sbx_demo_123"
state=home/"state.json"
if verb=="create":
    def arg(s): return args[args.index(s)+1]
    assert args[-1]=="shell"
    assert arg("--on-timeout")=="stop"
    assert arg("--platform")=="linux/amd64"
    assert "--no-progress" in args
    assert not any(a in ("--env","--env-file","-e","--mount") for a in args)
    n=arg("--name")
    hosts=[args[i+1] for i,x in enumerate(args) if x=="--allow-network"]
    data=dict(id=sid,name=n,state="running",type=arg("--type"),platform=arg("--platform"),
              image_ref=arg("--image-ref"),network_default="deny",allowed_network=hosts)
    if case=="partial-name": data["name"]=n+"-other"
    if case=="wrong-size": data["type"]="large"
    if case=="wrong-image": data["image_ref"]="mutable"
    if case=="network-open": data["network_default"]="allow"
    if case=="network-extra": data["allowed_network"]+=["outside.example"]
    state.write_text(json.dumps(data))
    (home/"ttl").write_text(str(int(arg("--ttl")[:-1])*60))
    if case=="lost": sys.exit(1)
    print("sbx_wrong" if case=="wrong-id" else sid)
    sys.exit(0)
if not state.exists(): sys.exit(1)
data=json.loads(state.read_text())
if verb=="inspect":
    if case=="bad-json": print("{{"); sys.exit(0)
    if case=="duplicate-json": print('{"id":"sbx_other","id":"'+sid+'"}'); sys.exit(0)
    if case=="missing-json": del data["name"]
    if case=="wrong-id-readback" and data["state"]=="stopped":
        data["id"]="sbx_other"
    print(json.dumps(data))
elif verb=="ttl":
    assert args[3]==sid
    ttl=int((home/"ttl").read_text())
    print(json.dumps({"id":sid,"ttl_seconds":ttl+60 if case=="wrong-ttl" else ttl,
                      "remaining_seconds":10 if case=="low-ttl" else ttl-1,"on_timeout":"restart" if case=="wrong-action" else "stop"}))
elif verb=="stop":
    assert args[3]==sid
    if case=="stop-error": sys.exit(1)
    data["state"]="stopped"
    state.write_text(json.dumps(data))
    print(json.dumps({"id":sid,"accepted":True}))
elif verb=="exec":
    assert args[3]=="--workdir" and args[5]==sid and data["state"]=="running"
    if case=="exec125": sys.exit(125)
    if case=="exec127": sys.exit(127)
    if case=="combined-work-output": print("x"*34000)
    if args[-2:]==["rev-parse","HEAD"]: print(("b" if case=="commit-mismatch" else "a")*40)
    if args[-4:]==["python","-m","pytest","-W"]: raise AssertionError
    if args[-5:]==["python","-m","pytest","-W","error"] and case=="job-fail": sys.exit(1)
else: raise AssertionError(verb)
'''

@pytest.fixture
def setup(tmp_path):
    home=(tmp_path/"private").resolve()
    home.mkdir(mode=0o700)
    binary=(tmp_path/"fixture-sbx").resolve()
    binary.write_text("#!"+sys.executable+"\n"+FAKE)
    binary.chmod(0o700)
    (home/"case").write_text("success")
    def factory(case="success", secs=2):
        (home/"case").write_text(case)
        return sx.SbxDriver(binary, home, control_seconds=secs, command_seconds=secs)
    def calls():
        f=home/"calls"
        return [json.loads(s) for s in f.read_text().splitlines()] if f.exists() else []
    return home,binary,factory,calls


def assert_reaped_or_zombie(pid):
    # ps works on macOS and Linux; a brief zombie is not a running child.
    deadline=time.monotonic()+1
    while True:
        status=subprocess.run(["/bin/ps","-p",str(pid),"-o","stat="],capture_output=True,text=True,timeout=2)
        if not status.stdout.strip() or status.stdout.strip().startswith("Z"):
            return
        assert time.monotonic()<deadline, "fixture child still running"
        time.sleep(.02)


def plan(ledger, *, mode="real", cap=150000):
    p=make_plan(JOB,SHA,4000,30,cap,int(time.time())+600,mode=mode)
    h=ledger.save(p)
    ledger.approve(h)
    return h


def verb(c):
    a=c["args"]
    return a[1] if a[1]=="version" else a[2]


def test_complete_real_driver_using_fixture_executable(tmp_path,setup,monkeypatch):
    home, _, factory, calls = setup
    monkeypatch.setenv("FAKE_HOST_SECRET", "synthetic-never-forwarded")
    with closing(Ledger(tmp_path,mode="real",total=300000)) as ledger:
        h=plan(ledger)
        result=ex.execute(ledger,factory(),h)
        assert result["mode"]=="real" and result["stop_confirmed"] and result["exit_code"]==0
        row=ledger.run(h)
        c=calls()
        assert verb(c[0])=="version" and verb(c[1])=="create"
        assert c[1]["args"]==["--no-input","--cloud","create","--name","sys019-"+row["intent"],
             "--type","medium","--ttl","30m","--on-timeout","stop","--platform","linux/amd64",
             "--image-ref",sx.IMAGE_REF,"--no-progress",
             "--allow-network","github.com:443","--allow-network","pypi.org:443",
             "--allow-network","files.pythonhosted.org:443","shell"]
        assert c[2]["args"][3]=="sys019-"+row["intent"]
        for v in c[3:]:
            assert v["args"][5 if verb(v)=="exec" else 3]==SID
        for v in c:
            assert v["env"] == {"HOME":str(home),"LANG":"C","LC_ALL":"C","PATH":"/usr/bin:/bin"}
        commands=[v["args"][6:] for v in c if verb(v)=="exec"]
        assert commands == [["git","init",sx.WORKDIR],["git","-c","credential.helper=","fetch","--depth=1","--no-tags",
                      "https://github.com/kimdat546/ai-sysadmin.git", SHA],
                    ["git","checkout","--detach","FETCH_HEAD"],["git","rev-parse","HEAD"],
                    ["python","-m","pip","--isolated","install","--disable-pip-version-check",
                      "--require-hashes","--only-binary=:all:","--no-deps",
                      "--index-url","https://pypi.org/simple","-r","requirements-linux-py313.lock"],
                    ["python","-m","pytest","-W","error"]]
        assert [verb(v) for v in c[-2:]]==["stop","inspect"]
        assert "synthetic-never-forwarded" not in str(result)+str(tuple(row))


@pytest.mark.parametrize("case,confirmed",[
    ("lost",True),("partial-name",False),("wrong-id",False),("bad-json",False),
    ("missing-json",False),("duplicate-json",False),("wrong-size",True),
    ("wrong-ttl",True),("low-ttl",True),("wrong-action",True),("wrong-image",True),("network-open",True),
    ("network-extra",True),("bad-version",False),
])
def test_creation_failure_never_exec(tmp_path,setup,case,confirmed):
    _,_,factory,calls=setup
    with closing(Ledger(tmp_path,mode="real",total=300000)) as ledger:
        h=plan(ledger)
        r=ex.execute(ledger,factory(case),h)
        assert r["exit_code"]!=0 and r["stop_confirmed"] is confirmed
        verbs=[verb(c) for c in calls()]
        assert "exec" not in verbs
        assert ("stop" in verbs) is confirmed
        assert verbs.count("create")==(0 if case=="bad-version" else 1)
        assert r["held_microusd"]==(0 if confirmed else 150000)


@pytest.mark.parametrize("case,code", [
    ("exec125",6),("exec127",6),("commit-mismatch",6),("job-fail",1),
    ("stop-error",7),("wrong-id-readback",7),("big-exec",5),("combined-work-output",5),
])
def test_exec_and_stop_errors(tmp_path,setup,case,code):
    _,_,factory,calls=setup
    with closing(Ledger(tmp_path,mode="real",total=300000)) as ledger:
        r=ex.execute(ledger,factory(case),plan(ledger))
        assert r["exit_code"]==code
        assert r["stop_confirmed"] is (code!=7)
        assert any(verb(x)=="stop" for x in calls())
        if case=="commit-mismatch":
            assert not any("pip" in c["args"] for c in calls())


@pytest.mark.parametrize("verb_name",["version","create","inspect","ttl","exec","stop"])
def test_hung_subprocess_cleanup_real_fake_process(tmp_path,setup,verb_name):
    home,_,factory,calls=setup
    d=factory("hang-"+verb_name,secs=3)
    raw=d._raw
    def bounded_fake(args,*,seconds,output=None):
        # Limit only the intentional hang, not unrelated startup/control calls.
        actual_verb = args[0] if args[0]=="version" else args[1]
        return raw(args,seconds=1.0 if actual_verb==verb_name else seconds,output=output)
    d._raw=bounded_fake
    with closing(Ledger(tmp_path,mode="real",total=300000)) as ledger:
        t=time.monotonic()
        r=ex.execute(ledger,d,plan(ledger))
        assert time.monotonic()-t<20
        assert r["exit_code"]!=0
        assert r["stop_confirmed"] is (verb_name in ("ttl","exec"))
        # A child of the fake process must be dead (or unreaped zombie), not live.
        pid=int((home/"child-pid").read_text())
        assert_reaped_or_zombie(pid)


def test_interrupt_kills_fake_process_group(setup,monkeypatch):
    home,_,factory,_=setup
    d=factory("hang-version")
    def interrupt(*_):
        raise KeyboardInterrupt
    old=signal.signal(signal.SIGALRM,interrupt)
    try:
        signal.setitimer(signal.ITIMER_REAL,1.0)
        with pytest.raises(KeyboardInterrupt):
            d._version()
    finally:
        signal.setitimer(signal.ITIMER_REAL,0)
        signal.signal(signal.SIGALRM,old)
    pid=int((home/"child-pid").read_text())
    assert_reaped_or_zombie(pid)


def test_combined_stdout_stderr_cap(setup):
    _,_,factory,_=setup
    with pytest.raises(sx.SbxOutputLimit):
        factory("big-version")._version()


@pytest.mark.parametrize("raw", [
    b'{}', b'{"id":"sbx_demo_123","accepted":1}', b'{"id":"sbx_other","accepted":true}',
    b'{"id":"sbx_demo_123","accepted":true,"unknown":"x"}',
    b'{"id":"sbx_demo_123","accepted":false}', b'{"id":"sbx_demo_123","accepted":true,"accepted":true}',
])
def test_stop_strict(raw):
    with pytest.raises(wire.Uncertain):
        wire.stop(raw,expected=SID)


@pytest.mark.parametrize("raw",[
    b'{"id":"sbx_demo_123","ttl_seconds":true,"remaining_seconds":1,"on_timeout":"stop"}',
    b'{"id":"sbx_demo_123","ttl_seconds":60,"remaining_seconds":61,"on_timeout":"stop"}',
    b'{"id":"sbx_demo_123","ttl_seconds":60,"remaining_seconds":10,"on_timeout":"retain"}',
    b'{"id":"sbx_other","ttl_seconds":60,"remaining_seconds":10,"on_timeout":"stop"}',
])
def test_ttl_strict(raw):
    with pytest.raises(wire.Uncertain):
        wire.ttl(raw,expected=SID)


def test_mode_separation_and_cli_lock(tmp_path,setup,capsys):
    _,_,factory,calls=setup
    with closing(Ledger(tmp_path,total=150000)) as fixture, closing(Ledger(tmp_path,mode="real",total=300000)) as real:
        h=plan(fixture,mode="fixture")
        rh=plan(real)
        assert h!=rh and fixture.read(h)["driver"]=="fixture-only"
        p=real.read(rh)
        assert p["driver"]=="sbx-real-locked" and p["image_ref"]==sx.IMAGE_REF
        assert real.path != fixture.path
        with pytest.raises(Denied,match="mode_mismatch"):
            ex.execute(fixture,factory(),h)
        with closing(FakeDriver(tmp_path/"fake.sqlite")) as fake:
            with pytest.raises(Denied,match="mode_mismatch"):
                ex.execute(real,fake,rh)
        for extra in ([],["--fixture","success"]):
            assert ex.main(["--dir",str(tmp_path),"--mode","real","run","--digest",rh]+extra)==2
            assert "sbx_driver_locked" in capsys.readouterr().out
        assert not calls() and real.run(rh) is None
        assert real.db.execute("SELECT approval FROM plans WHERE hash=?",(rh,)).fetchone()[0]=="approved"


def test_owner_attestation_only_unknown_exact_digest(tmp_path,setup,capsys):
    _,_,factory,calls=setup
    with closing(Ledger(tmp_path,mode="real",total=300000)) as ledger:
        h=plan(ledger)
        with pytest.raises(Denied):
            ledger.attest_stopped(h,1,confirm=True)
        assert ex.execute(ledger,factory("stop-error"),h)["held_microusd"]==150000
        before=len(calls())
        args=["--dir",str(tmp_path),"--mode","real","attest-stopped","--digest",h,"--seconds","7200"]
        assert ex.main(args)==2
        assert ledger.run(h)["hold"]==150000
        assert ex.main(args+["--confirm-owner-stopped"])==8
        out=json.loads(capsys.readouterr().out.splitlines()[-1])
        assert out["settlement_source"]=="owner-manual" and not out["stop_confirmed"]
        assert out["owner_attested_stopped"] is True and out["actual_estimate_microusd"]==560000
        row=ledger.db.execute("SELECT * FROM owner_attestations").fetchone()
        assert row["source"]=="owner-manual" and row["hash"]==h and row["seconds"]==7200
        assert ledger.run(h)["hold"]==0
        assert ex.main(args+["--confirm-owner-stopped"])==2
        assert ledger.db.execute("SELECT COUNT(*) FROM owner_attestations").fetchone()[0]==1
        with pytest.raises(Denied,match="total_budget"):
            ex.execute(ledger,factory(),plan(ledger))
        assert len(calls())==before


def test_ctrl_c_during_pipe_drains_process_group(setup):
    home,_,factory,_=setup
    d=factory("hang-version")
    def interrupt_when_child_exists():
        end = time.monotonic()+4
        while not (home/"child-pid").exists() and time.monotonic()<end:
            time.sleep(.01)
        os.kill(os.getpid(),signal.SIGINT)
    t=threading.Thread(target=interrupt_when_child_exists)
    d.control_seconds=5
    t.start()
    try:
        with pytest.raises(KeyboardInterrupt):
            d._version()
    finally:
        t.join()
    pid=int((home/"child-pid").read_text())
    assert_reaped_or_zombie(pid)


def test_command_deadline_clamped_to_remaining_ttl(setup,monkeypatch):
    _,_,factory,_=setup
    d=factory()
    observed=[]
    def raw(args,*,seconds,output=None):
        observed.append(seconds)
        return 0,b""
    monkeypatch.setattr(d,"_version",lambda:None)
    monkeypatch.setattr(d,"_raw",raw)
    d._call(["exec"],work=True,ttl_remaining=sx.TTL_GUARD_SECONDS+1)
    assert observed==[1]
    with pytest.raises(TimeoutError):
        d._call(["exec"],work=True,ttl_remaining=sx.TTL_GUARD_SECONDS)

"""Only a fake executable is invoked. Stopped fields follow observed schema; running assumptions remain fixtures."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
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
from datetime import datetime,timedelta,timezone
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
    version="v0.57.1" if case=="bad-version" else "v0.57.0"
    display=f"sbx version {version} {'a'*40} (build 123.45)"
    if case=="short-version-hash": display=display.replace("a"*40,"a"*39)
    if case=="version-extra": display+=" other"
    if case=="version-prefix": display="warning "+display
    if case=="version-short": display=version
    print(display)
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
    assert hosts==["github.com:443","pypi.org:443","files.pythonhosted.org:443"]
    sizes={"micro":(1,2048),"small":(2,4096),"medium":(4,8192),"large":(8,16384),"xl":(16,32768)}
    cpus,memory=sizes[arg("--type")]
    # Observed stopped fields; running values and nonempty expiry remain assumptions.
    data=dict(id=sid,name=n,state="running",agent="shell",image="fixture-image-label",
              cpus=cpus,memory_mib=memory,on_timeout="stop",auto_resume=True,
              age="1s",created_at=datetime.now(timezone.utc).isoformat(),ttl_paused=False)
    if case=="partial-name": data["name"]=n+"-other"
    if case=="wrong-size": data["cpus"]=8
    if case=="wrong-memory": data["memory_mib"]=memory+1
    if case=="wrong-action": data["on_timeout"]="restart"
    if case=="wrong-agent": data["agent"]="other"
    if case=="paused-inspect": data["ttl_paused"]=True
    state.write_text(json.dumps(data))
    duration=int(arg("--ttl")[:-1])*60
    if case=="wrong-ttl": duration+=300
    if case=="low-ttl": duration=10
    if case=="expired-ttl": duration=-10
    (home/"ttl").write_text((datetime.now(timezone.utc)+timedelta(seconds=duration)).isoformat())
    if case=="lost": sys.exit(1)
    # Create output is deliberately opaque and may even mention another ID.
    print("created sandbox; diagnostic sbx_wrong")
    sys.exit(0)
if not state.exists(): sys.exit(1)
data=json.loads(state.read_text())
if verb=="inspect":
    if case=="not-found": sys.exit(1)
    if case=="bad-json": print("{{"); sys.exit(0)
    if case=="duplicate-json": print('{"id":"sbx_other","id":"'+sid+'"}'); sys.exit(0)
    if case=="missing-json": del data["name"]
    if case=="wrong-id-readback" and data["state"]=="stopped":
        data["id"]="sbx_other"
    print(json.dumps(data))
elif verb=="ttl":
    assert args[3]==sid
    paused=case=="paused-ttl" or data["state"]=="stopped"
    expires=(home/"ttl").read_text()
    if case=="empty-ttl" or paused: expires=""
    if case=="bad-ttl": expires="not a date"
    print(json.dumps({"id":sid,"stopped":data["state"]=="stopped",
                      "ttl_paused":paused,"expires_at":expires,"max_remaining_seconds":1000000}))
elif verb=="stop":
    assert args[3]==sid
    if case=="stop-error": sys.exit(1)
    if case=="stop-not-stopped": print("accepted");sys.exit(0)
    data["state"]="stopped"
    data["ttl_paused"]=True
    state.write_text(json.dumps(data))
    print("stop request submitted")
elif verb=="exec":
    assert args[3]=="--workdir" and args[5]==sid and data["state"]=="running"
    if case=="exec125": sys.exit(125)
    if case=="exec127": sys.exit(127)
    if case=="combined-work-output" and args[6:8]!=["python","-c"]: print("x"*34000)
    if args[6:8]==["python","-c"]:
        print("3.12/x86_64" if case=="wrong-python" else "3.13/aarch64" if case=="wrong-arch" else "3.13/x86_64")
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
    # A shebang cannot hold spaces, and the checkout may live under such a path.
    python=binary.with_name("fixture-python")
    python.symlink_to(Path(sys.executable).resolve())
    binary.write_text(f"#!{python}\n"+FAKE)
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
            env=dict(v["env"])
            if sys.platform=="darwin":
                # macOS can inject this key itself; driver env never includes it.
                env.pop("__CF_USER_TEXT_ENCODING",None)
            assert env == {"HOME":str(home),"LANG":"C","LC_ALL":"C","PATH":"/usr/bin:/bin"}
        commands=[v["args"][6:] for v in c if verb(v)=="exec"]
        assert commands == [["python","-c",sx.GUEST_CHECK],["git","init",sx.WORKDIR],["git","-c","credential.helper=","fetch","--depth=1","--no-tags",
                      "https://github.com/kimdat546/ai-sysadmin.git", SHA],
                    ["git","checkout","--detach","FETCH_HEAD"],["git","rev-parse","HEAD"],
                    ["python","-m","pip","--isolated","install","--disable-pip-version-check",
                      "--require-hashes","--only-binary=:all:","--no-deps",
                      "--index-url","https://pypi.org/simple","-r","requirements-linux-py313.lock"],
                    ["python","-m","pytest","-W","error"]]
        assert [verb(v) for v in c[-2:]]==["stop","inspect"]
        assert "synthetic-never-forwarded" not in str(result)+str(tuple(row))


@pytest.mark.parametrize("case,confirmed",[
    ("lost",True),("partial-name",False),("bad-json",False),("not-found",False),
    ("missing-json",False),("duplicate-json",False),("wrong-size",True),("wrong-memory",True),
    ("wrong-ttl",True),("low-ttl",True),("expired-ttl",True),("wrong-action",True),
    ("wrong-agent",True),("paused-inspect",True),("paused-ttl",True),("empty-ttl",True),("bad-ttl",True),
    ("bad-version",False),("short-version-hash",False),("version-extra",False),
    ("version-prefix",False),("version-short",False),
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
        assert verbs.count("create")==(0 if "version" in case else 1)
        assert r["held_microusd"]==(0 if confirmed else 150000)


@pytest.mark.parametrize("case,code", [
    ("exec125",6),("exec127",6),("commit-mismatch",6),("job-fail",1),("wrong-python",6),("wrong-arch",6),
    ("stop-error",7),("stop-not-stopped",7),("wrong-id-readback",7),("big-exec",5),("combined-work-output",5),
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
        if case in ("wrong-python","wrong-arch"):
            assert not any("git" in c["args"] for c in calls())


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


def interrupt_after_ready(home, signum, invoke):
    """Send a signal only after fake child published its PID, never on a timer guess."""
    ready = threading.Event()
    quit_wait = threading.Event()
    def send():
        deadline=time.monotonic()+10
        while not quit_wait.is_set() and time.monotonic()<deadline:
            if (home/"child-pid").exists():
                ready.set()
                os.kill(os.getpid(),signum)
                return
            quit_wait.wait(.01)
    t=threading.Thread(target=send)
    t.start()
    try:
        with pytest.raises(KeyboardInterrupt):
            invoke()
        assert ready.is_set(), "no ready handshake"
    finally:
        quit_wait.set()
        t.join()
    assert_reaped_or_zombie(int((home/"child-pid").read_text()))


def test_interrupt_kills_fake_process_group(setup,monkeypatch):
    home,_,factory,_=setup
    d=factory("hang-version",secs=5)
    def interrupt(*_):
        raise KeyboardInterrupt
    old=signal.signal(signal.SIGALRM,interrupt)
    try:
        interrupt_after_ready(home,signal.SIGALRM,d._version)
    finally:
        signal.signal(signal.SIGALRM,old)


def test_combined_stdout_stderr_cap(setup):
    _,_,factory,_=setup
    with pytest.raises(sx.SbxOutputLimit):
        factory("big-version")._version()


OBSERVED = dict(id=SID,name="sys019-"+INTENT,agent="shell",state="stopped",image="fixture label",
                cpus=8,memory_mib=16384,on_timeout="stop",auto_resume=True,age="4d",
                created_at="2026-12-20T01:02:03.123456Z",ttl_paused=True)


def test_stopped_observed_fields_and_extra_values():
    inspect=wire.inspect(json.dumps(OBSERVED|{"future_field":{"value":1}}).encode(),expected=SID)
    assert (inspect.cpus,inspect.memory_mib,inspect.state,inspect.ttl_paused)==(8,16384,"stopped",True)
    observed_ttl=dict(id=SID,stopped=True,ttl_paused=True,expires_at="",max_remaining_seconds=0)
    lifetime=wire.ttl(json.dumps(observed_ttl).encode(),expected=SID)
    assert lifetime.expires_at is None and lifetime.stopped
    with pytest.raises(wire.Uncertain):
        wire.remaining_seconds(lifetime,1800)


@pytest.mark.parametrize("change", [dict(cpus=True),dict(memory_mib="16384"),dict(on_timeout="retain"),
    dict(id="sbx_other"),dict(name="sys019-"+INTENT+"-extra"),dict(ttl_paused=1),dict(state="missing"),
])
def test_inspect_strict_observed_fields(change):
    with pytest.raises(wire.Uncertain):
        wire.inspect(json.dumps(OBSERVED|change).encode(),expected="sys019-"+INTENT if "name" in change else SID)


@pytest.mark.parametrize("raw", [
    b'{"id":"sbx_demo_123","stopped":1,"ttl_paused":false,"expires_at":"2026-12-24T01:02:03Z"}',
    b'{"id":"sbx_demo_123","stopped":false,"ttl_paused":false,"expires_at":""}',
    b'{"id":"sbx_demo_123","stopped":false,"ttl_paused":false,"expires_at":"2026-12-24T01:02:03+07:00"}',
    b'{"id":"sbx_demo_123","stopped":false,"ttl_paused":false,"expires_at":"not date"}',
    b'{"id":"sbx_other","stopped":true,"ttl_paused":true,"expires_at":""}',
    b'{"id":"sbx_demo_123","stopped":false,"stopped":true,"ttl_paused":true,"expires_at":""}',
])
def test_ttl_strict(raw):
    with pytest.raises(wire.Uncertain):
        wire.ttl(raw,expected=SID)


def test_ttl_bounds_using_expires_at_not_extension_limit():
    now=datetime(2026,12,24,12,tzinfo=timezone.utc)
    def ttl(delta):
        return wire.ttl(json.dumps(dict(id=SID,stopped=False,ttl_paused=False,
                    expires_at=(now+timedelta(seconds=delta)).isoformat(),max_remaining_seconds=99999999)).encode(),expected=SID)
    assert wire.remaining_seconds(ttl(1860),1800,now=now)==1860
    for seconds in (0,-1,1860.001):
        with pytest.raises(wire.Uncertain):
            wire.remaining_seconds(ttl(seconds),1800,now=now)


def test_mode_separation_and_cli_lock(tmp_path,setup,capsys):
    _,_,factory,calls=setup
    with closing(Ledger(tmp_path,total=150000)) as fixture, closing(Ledger(tmp_path,mode="real",total=300000)) as real:
        h=plan(fixture,mode="fixture")
        rh=plan(real)
        assert h!=rh and fixture.read(h)["driver"]=="fixture-only"
        p=real.read(rh)
        assert p["driver"]=="sbx-real-locked" and p["image_ref"]==sx.IMAGE_REF
        assert p["network_policy"]=="account-allow-all"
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
    d=factory("hang-version",secs=5)
    # Background shells start children with SIGINT ignored; restore Ctrl-C semantics.
    old=signal.signal(signal.SIGINT,signal.default_int_handler)
    try:
        interrupt_after_ready(home,signal.SIGINT,d._version)
    finally:
        signal.signal(signal.SIGINT,old)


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


def test_pytest_deadline_not_capped_to_other_command_limit(setup,monkeypatch):
    _,_,factory,_=setup
    d=factory()
    d.command_seconds=120
    observed=[]
    monkeypatch.setattr(d,"_version",lambda:None)
    monkeypatch.setattr(time,"monotonic",lambda:1000.0)
    def raw(args,*,seconds,output=None):
        observed.append(seconds)
        return 0,b""
    monkeypatch.setattr(d,"_raw",raw)
    d._call(["exec"],work=True,ttl_remaining=800,deadline=1800,final=False)
    d._call(["exec"],work=True,ttl_remaining=800,deadline=1800,final=True)
    d._call(["exec"],work=True,ttl_remaining=800,deadline=1300,final=True)
    assert observed==[120,785,300]


def test_explicit_owner_home_mode(setup):
    home,binary,_,_=setup
    home.chmod(0o755)
    d=sx.SbxDriver(binary,home)
    assert d.env=={"HOME":str(home),"PATH":"/usr/bin:/bin","LANG":"C","LC_ALL":"C"}
    for mode in (0o775,0o757):
        home.chmod(mode)
        with pytest.raises(sx.DriverFailure,match="owner_home_required"):
            sx.SbxDriver(binary,home)
    home.chmod(0o700)

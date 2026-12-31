"""Dead-end round R19 of the 0.2.90 gate (images, services, bridges, LLM, limits, devices, displays, storage, team):
a start refused for its --gpu (no driver here, no CDI specification), for --swap without a memory limit, or for a
host's devices with --podman-url offers the ways on as fixes of its plan - chosen on a terminal, by --fix-only ID, by
the app's and the web's question - never only "give --memory too, or --swap none" to retype. Through the real entry
point (./sandbox-ai with live_fakes' Podman)."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

import live_fakes as F  # noqa: E402

CLAUDE = "localhost/claude-sandbox:latest"


@pytest.fixture
def host(tmp_path):
    made = F.Host(tmp_path / "h")
    made.add_image(CLAUDE)
    return made


def plan(host, *args, env=None):
    """The fix plan of `sandbox-ai claude ARGS --fix-plan`: {id: fix}, and what it said."""
    done = host.run("claude", *args, "--fix-plan", env=env)
    assert done.returncode == 0, done.stderr[-1500:]
    return {item["id"]: item for item in json.loads(done.stdout)["fixes"]}, done.stderr


def going_on(done):
    return next(line for line in done.stderr.splitlines() if "going on as: " in line).split("going on as: ")[1]


# --- --gpu without a driver or a CDI specification ------------------------------------------------------------------

@pytest.mark.skipif(Path("/dev/dri").is_dir(), reason="this machine has a graphics driver (/dev/dri)")
def test_gpu_without_a_driver_offers_the_start_without_it(host):
    """--gpu dri where /dev/dri is not there: was "is a graphics driver loaded?" and nothing else - now the start
    without --gpu is a way of the plan (a choice: never by --fix alone)."""
    fixes, _ = plan(host, "--gpu", "dri")
    without = fixes["option:without---gpu"]
    assert without["verdict"] == "offered" and without["options"]["remove"] == ["--gpu"], without
    assert without["choice"] and "no /dev/dri" in without["missing"]
    done = host.run("claude", "--gpu", "dri", "--fix-only", "option:without---gpu")
    assert "--gpu dri" not in going_on(done), done.stderr[-2000:]
    assert host.stopped_at() is not None, done.stderr[-2000:]


def test_without_a_terminal_the_gpu_refusal_names_the_start_without_it(host):
    done = host.run("claude", "--gpu", "dri" if not Path("/dev/dri").is_dir() else "nvidia", "--backend", "podman")
    if Path("/dev/dri").is_dir() and Path("/etc/cdi/nvidia.yaml").exists():
        pytest.skip("this machine has both a graphics driver and NVIDIA's CDI specification")
    assert done.returncode != 0 and host.stopped_at() is None
    assert "sandbox-ai claude\n" in done.stderr or "sandbox-ai claude --backend podman\n" in done.stderr, done.stderr


def test_nvidia_without_cdi_offers_the_specification_or_the_start_without_gpu(host, tmp_path):
    """--gpu nvidia with Podman and no CDI specification: the generate line (root's) and the start without --gpu are
    the two answers of one question."""
    if Path("/etc/cdi/nvidia.yaml").exists() or Path("/var/run/cdi/nvidia.yaml").exists():
        pytest.skip("this machine has NVIDIA's CDI specification")
    fixes, _ = plan(host, "--gpu", "nvidia")
    without = fixes["option:without---gpu"]
    tool = next(item for item in fixes.values() if item["kind"] == "tool")
    assert without["verdict"] == "offered" and tool["choice"] == without["choice"], fixes


# --- --swap without a memory limit ----------------------------------------------------------------------------------

def test_swap_without_a_memory_limit_offers_the_default_memory_or_no_swap_limit(host):
    """--memory none --swap 2g with Podman: was "give --memory too, or --swap none" to retype - now both ways."""
    fixes, _ = plan(host, "--memory", "none", "--swap", "2g")
    memory, swap = fixes["option:without---memory"], fixes["option:without---swap"]
    assert memory["verdict"] == swap["verdict"] == "offered" and memory["choice"] == swap["choice"], fixes
    assert "default memory limit" in memory["title"]
    done = host.run("claude", "--memory", "none", "--swap", "2g", "--fix-only", "option:without---memory")
    assert "--memory none" not in going_on(done) and "--swap 2g" in going_on(done), done.stderr[-2000:]
    assert host.stopped_at() is not None, done.stderr[-2000:]


# --- a host's devices with --podman-url -----------------------------------------------------------------------------

def test_a_hosts_device_with_a_remote_podman_offers_the_start_without_it(host):
    fixes, _ = plan(host, "--podman-url", "unix:///example/podman.sock", "--gpu", "dri")
    without = fixes["option:without---gpu"]
    assert without["verdict"] == "offered" and "--podman-url" in without["missing"], without


# --- LLM: llm add of a name that is kept, a load or unload that takes a model from running sandboxes ----------------

ROOT = Path(__file__).resolve().parents[1]


def on_terminal(argv, answers, env, timeout=60):
    """`sandbox-ai ARGV` on a pseudo terminal, ANSWERS typed one per question ("? [" seen): (status, what it said)."""
    import os
    import pty
    import select
    import subprocess
    import time
    main, side = pty.openpty()
    done = subprocess.Popen([str(ROOT / "sandbox-ai"), *argv], stdin=side, stdout=side, stderr=side, env=env,
                            close_fds=True)
    os.close(side)
    said, left, end = b"", list(answers), time.monotonic() + timeout
    while time.monotonic() < end:
        ready, _, _ = select.select([main], [], [], 0.2)
        if ready:
            try:
                chunk = os.read(main, 4096)
            except OSError:
                break
            if not chunk:
                break
            said += chunk
            if left and said.count(b"? [") > len(answers) - len(left):
                os.write(main, left.pop(0).encode() + b"\n")
        elif done.poll() is not None:
            break
    status = done.wait(timeout=10)
    os.close(main)
    return status, said.decode(errors="replace")


@pytest.fixture
def llm_env(tmp_path):
    import os
    env = {key: value for key, value in os.environ.items() if not key.startswith(("SANDBOX_AI", "XDG_"))}
    env.update(XDG_CONFIG_HOME=str(tmp_path / "cfg"), XDG_DATA_HOME=str(tmp_path / "data"),
               XDG_STATE_HOME=str(tmp_path / "state"), XDG_CACHE_HOME=str(tmp_path / "cache"),
               SANDBOX_AI_SECRETS="file", NO_COLOR="1", HOME=str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
    return env


def kept_url(env, name):
    store = json.loads((Path(env["XDG_CONFIG_HOME"]) / "sandbox-ai/llm.json").read_text())
    return store["endpoints"][name]["url"]


def test_llm_add_of_a_kept_name_asks_and_replaces_on_a_terminal(llm_env):
    """Was "there is an LLM endpoint x already; remove it first or add --replace" - now asked (No first), replaced."""
    import subprocess
    first = subprocess.run([str(ROOT / "sandbox-ai"), "llm", "add", "x", "--kind", "ollama", "--url",
                            "http://127.0.0.1:11434"], env=llm_env, capture_output=True, text=True,
                           stdin=subprocess.DEVNULL)
    assert first.returncode == 0, first.stderr
    status, said = on_terminal(["llm", "add", "x", "--kind", "ollama", "--url", "http://127.0.0.1:11435"], ["n"],
                               llm_env)
    assert status == 1 and "replace it" in said and "add --replace" in said, said
    assert kept_url(llm_env, "x").startswith("http://127.0.0.1:11434")
    status, said = on_terminal(["llm", "add", "x", "--kind", "ollama", "--url", "http://127.0.0.1:11435"],
                               ["y", "n"], llm_env)  # (replace it: yes; check it now: no)
    assert status == 0, said
    assert kept_url(llm_env, "x").startswith("http://127.0.0.1:11435")
    # without a terminal: the refusal as before (scripts, the app and the web pass --replace after their question)
    again = subprocess.run([str(ROOT / "sandbox-ai"), "llm", "add", "x", "--kind", "ollama", "--url",
                            "http://127.0.0.1:11436"], env=llm_env, capture_output=True, text=True,
                           stdin=subprocess.DEVNULL)
    assert again.returncode == 1 and "add --replace" in again.stderr


def test_llm_unload_of_a_model_in_use_is_asked_on_a_terminal(tmp_path, monkeypatch):
    """Was "--force does it all the same" to type - now asked (No first) and done as --force."""
    import importlib.util
    sys.path.insert(0, str(ROOT / "tests/devtools"))
    import model_mock
    spec = importlib.util.spec_from_file_location("sandbox_llm_r19", ROOT / "sandbox/llm.py")
    llm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(llm)
    for key, folder in (("XDG_CONFIG_HOME", "cfg"), ("XDG_DATA_HOME", "data"), ("XDG_STATE_HOME", "state")):
        monkeypatch.setenv(key, str(tmp_path / folder))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setattr(llm, "running_runs", lambda: {"r1": {"run": "r1", "name": "alpha", "llm": "studio:gemma-3-12b",
                                                              "pid": 1}})
    fixes = llm.fixes_module()
    answers = []
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: answers.pop(0) if answers else "n")
    monkeypatch.setattr(llm, "fixes_module", lambda: fixes)
    server, port = model_mock.start(models=("gemma-3-12b",), lmstudio=True, loaded={"gemma-3-12b": 8192})
    try:
        out = []
        assert llm.main(["add", "studio", "--kind", "lmstudio", "--url", f"http://127.0.0.1:{port}"],
                        out=out.append) == 0
        answers[:] = ["n"]
        assert llm.main(["unload", "studio", "gemma-3-12b"], out=out.append) == 1
        assert not answers  # (asked once)
        answers[:] = ["y"]
        out.clear()
        assert llm.main(["unload", "studio", "gemma-3-12b"], out=out.append) == 0, out
        assert any("unloaded gemma-3-12b" in line and "alpha" in line for line in out), out
    finally:
        server.shutdown()


# --- macOS: `limits --swap` of a sandbox without a memory limit -----------------------------------------------------

def test_macos_swap_without_a_memory_limit_asks_for_one_on_a_terminal(tmp_path, monkeypatch, capsys):
    """Was "--swap 1g needs a memory limit ..., and the sandbox has none: give --memory too" - the command to type
    again. Now the memory limit is asked for (the size is the human's), checked, and both set."""
    import importlib.util
    import types
    spec = importlib.util.spec_from_file_location("sandbox_devices_r19", ROOT / "sandbox/devices.py")
    d = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(d)
    directory = tmp_path / "run"
    directory.mkdir()
    record = {"run": "mine", "backend": "podman", "container": "agent-x-agent", "directory": str(directory)}
    done = []

    def podman(command, **kwargs):
        if "inspect" in command:
            return types.SimpleNamespace(returncode=0, stdout=json.dumps([{"HostConfig": {"Memory": 0}}]), stderr="")
        done.append(command)
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")
    monkeypatch.setattr(d, "set_limits", lambda found, memory=None, cpus=None, pids=None, out=print, swap=None,
                        room=None, **k: d.machine_set_limits(found, memory, cpus, pids, out=out, runner=podman,
                                                             swap=swap, room=room))
    given = types.SimpleNamespace(memory=None, cpus=None, pids=None, swap="1g")
    answers = iter(["lots", "4g"])  # (a size it refuses is asked again)
    lines = []
    assert d.limits_set(record, given, out=lines.append, read=lambda prompt: next(answers), terminal=True) == 0
    gib = 1 << 30
    assert done and done[0][done[0].index("--memory") + 1] == str(4 * gib)
    assert done[0][done[0].index("--memory-swap") + 1] == str(5 * gib)
    assert "--memory expects a size" in capsys.readouterr().err
    # nothing typed: nothing changed, the refusal stands
    done.clear()
    with pytest.raises(ValueError, match="give --memory too"):
        d.limits_set(record, given, out=lines.append, read=lambda prompt: "", terminal=True)
    assert not done
    # without a terminal: the refusal as before
    with pytest.raises(ValueError, match="give --memory too"):
        d.limits_set(record, given, out=lines.append, terminal=False)


# --- storage: `checkpoint create` on a disk that is nearly full -------------------------------------------------------

def test_checkpoint_create_on_a_full_disk_offers_to_make_room_and_takes_it_again(tmp_path, monkeypatch, capsys):
    """Was "only N free on the disk of the checkpoints ...; make room ..." and the end. On a terminal gc's room is
    offered (gc shows what it removes and asks there), then the checkpoint is taken again."""
    import os
    sys.path.insert(0, str(ROOT / "tests"))
    from test_checkpoints import C, roots, workspace
    ws = workspace(tmp_path)
    C.record_run("web", {"run": "claude-1", "start": "web", "name": "web", "agent": "claude", "project": str(ws),
                         "roots": roots(ws), "checkpoint": None})
    real, full = C.disk_space, [True]
    monkeypatch.setattr(C, "disk_space", lambda path: (0, 1 << 40) if full[0] else real(path))
    ran = []
    fixes = C.module("fixes")
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: "y")
    monkeypatch.setattr(fixes, "run_one", lambda command, terminal=False: (ran.append(command), full.__setitem__(
        0, False), (0, []))[-1])
    assert C.main(["create", "web"]) == 0, capsys.readouterr().err
    assert ran == [C.ROOM_COMMAND]
    said = capsys.readouterr()
    assert "free on the disk of the checkpoints" in said.err and "sandbox-ai checkpoint: " in said.out
    # without a terminal: the refusal, nothing run (another project: its first checkpoint, which copies every file)
    other = workspace(tmp_path / "b")
    C.record_run("api", {"run": "claude-2", "start": "api", "name": "api", "agent": "claude", "project": str(other),
                         "roots": roots(other), "checkpoint": None})
    full[0], ran[:] = True, []
    monkeypatch.setattr(fixes, "on_terminal", lambda: False)
    monkeypatch.setattr(sys, "stdin", open(os.devnull))
    assert C.main(["create", "api"]) == 1 and not ran
    assert "free on the disk of the checkpoints" in capsys.readouterr().err


# --- team: a start of a team name another team of other members has --------------------------------------------------

class Tty:
    def isatty(self):
        return True

    def write(self, text):
        return len(text)

    def flush(self):
        pass


def test_a_team_name_of_other_members_offers_a_free_name_or_its_delete(tmp_path, monkeypatch):
    """Was "team app exists with claude, codex (lead claude), not codex, claude - ...: start under another team name,
    or delete it first: sandbox-ai team delete app --yes" - now one question on a terminal: a free name, or the delete
    (never without that answer), or cancel (the default)."""
    sys.path.insert(0, str(ROOT / "tests"))
    import test_team_existing as TE
    team = TE.team
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setattr(team, "login_missing", lambda data, agents=None: [])
    TE.made(tmp_path)
    TE.seen(monkeypatch, {"claude": "stopped", "codex": "stopped"})
    monkeypatch.setattr(sys, "stdin", Tty())
    monkeypatch.setattr(sys, "stderr", Tty())
    answers = []
    monkeypatch.setattr("builtins.input", lambda prompt="": answers.pop(0))
    started = []

    def run(argv, **kwargs):
        started.append(argv)
        import subprocess
        return subprocess.CompletedProcess(argv, 0, "", "")
    monkeypatch.setattr(team, "talk_offered", lambda session, what="": None)
    # cancel (the default): the refusal stands, nothing started
    answers[:] = [""]
    with pytest.raises(team.Exists, match="start under another team name"):
        team.start("app", ["codex", "claude"], tmp_path, [], lambda line: None, run, check=lambda *a, **k: None)
    assert not started
    # a free name: the team starts as app-2, the other one stays
    answers[:] = ["n"]
    lines = []
    assert team.start("app", ["codex", "claude"], tmp_path, [], lines.append, run,
                      check=lambda argv, **kw: __import__("subprocess").CompletedProcess(argv, 0, "", "")) == 0
    assert "sandbox-ai team: starting it as team app-2" in lines
    assert team.load("app-2")["members"] == ["codex", "claude"] and team.load("app")["members"] == ["claude", "codex"]
    assert team.free_name("app") == "app-3"
    assert team.free_name("a" * 20) == "a" * 18 + "-2"


# --- remote parity: a host's start named HOST:NAME in limits, usage, devices, checkpoint, service ---------------------

def test_host_name_of_a_start_runs_the_command_on_that_host(tmp_path):
    """Was "no start named box:web; nothing runs (see sandbox-ai list)" - the HOST:NAME bridge and session take; now
    the command runs on the host (hosts run HOST ...) with NAME, as the app and the web do for a host's sandboxes."""
    import subprocess
    sys.path.insert(0, str(ROOT / "tests"))
    from test_kits_host import SSH, machine
    laptop, laptop_bin, env = machine(tmp_path / "laptop")
    remote, _, remote_env = machine(tmp_path / "box")
    registry = tmp_path / "registry"
    registry.mkdir()
    (registry / "box.json").write_text(json.dumps(remote_env))
    (laptop_bin / "ssh").write_text(SSH.replace("PYTHON", sys.executable, 1))
    (laptop_bin / "ssh").chmod(0o755)
    env["FAKE_HOSTS"] = str(registry)
    (laptop / ".config/sandbox-ai").mkdir(parents=True)
    (laptop / ".config/sandbox-ai/hosts.json").write_text(json.dumps(
        {"version": 1, "hosts": {"box": {"ssh": "me@box.example", "port": 22}}}))

    def sai(*args):
        done = subprocess.run([str(ROOT / "sandbox-ai"), *args], env=env, capture_output=True, text=True, timeout=120,
                              stdin=subprocess.DEVNULL)
        return done.returncode, done.stdout + done.stderr

    for argv in (["usage", "box:web"], ["limits", "box:web", "--show"], ["devices", "list", "box:web"]):
        status, said = sai(*argv)
        assert status == 1 and "no start named web" in said and "box:web" not in said, (argv, said)
    status, said = sai("checkpoint", "list", "box:web")
    assert "no start named web has checkpoints" in said and "box:web" not in said, said
    # a name that is no host of yours stays this machine's (and its refusal), a device's usb:V:P is never a host
    status, said = sai("usage", "nas:web")
    assert status == 1 and "no start named nas:web" in said, said
    assert sai("usage", "--help")[0] == 0


# --- images: a name of yours taken, a derive from an image you do not have yet ------------------------------------------

@pytest.fixture
def images_world(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "tests"))
    import test_services as TS
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    (tmp_path / "state" / "sandbox-ai").mkdir(parents=True)
    (tmp_path / "state" / "sandbox-ai" / "exposed.json").write_text("[]")
    monkeypatch.setattr(TS.im, "user_bus", lambda uid=None: True)
    fixes = TS.sv.fixes_module()
    answers = []
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: answers.pop(0))
    return TS, answers


def test_images_pull_of_a_name_you_have_asks_and_replaces(images_world):
    """Was "you have an image redis already (...); --replace pins it anew" - now asked (No first) and replaced."""
    TS, answers = images_world
    TS.add_redis()
    answers[:] = ["n"]
    with pytest.raises(ValueError, match="--replace pins it anew"):
        TS.add_redis()
    answers[:] = ["y"]
    newer = {**TS.REDIS, "Id": "sha256:" + "e" * 64, "Digest": TS.OTHER,
             "RepoDigests": [f"docker.io/library/redis@{TS.OTHER}"]}
    podman = TS.Podman({"docker.io/library/redis:7-alpine": newer}, TS.FILES)
    _, entry = TS.sv.pull("redis:7-alpine", podman=["podman"], run=podman, out=lambda _: None)
    assert entry["digest"] == TS.OTHER and not answers


def test_derive_from_an_image_you_do_not_have_pulls_it_after_the_question(images_world, monkeypatch):
    """Was "no image alpine of yours; add it with: sandbox-ai images pull REFERENCE --as alpine ..." - now the
    reference is asked for (as typed) and pulled as that name, and the derive goes on."""
    TS, _ = images_world
    pulled = []
    monkeypatch.setattr(TS.sv, "pull", lambda ref, name=None, replace=False, podman=None, run=None, out=print: (
        pulled.append((ref, name)), (name, {"os": {"ID": "alpine"}, "image": "x"}))[-1])
    assert TS.sv.record_or_pulled("alpine", read=lambda prompt: " docker.io/library/alpine:3.21-RC ")["os"] == \
        {"ID": "alpine"}
    assert pulled == [("docker.io/library/alpine:3.21-RC", "alpine")]
    with pytest.raises(ValueError, match="no image other of yours"):
        TS.sv.record_or_pulled("other", read=lambda prompt: "")
    monkeypatch.setattr(TS.sv.fixes_module(), "on_terminal", lambda: False)
    with pytest.raises(ValueError, match="add it with: sandbox-ai images pull"):
        TS.sv.record_or_pulled("third", read=lambda prompt: "never asked")


def test_images_remove_of_a_variants_base_puts_the_variants_back_after_the_question(images_world, monkeypatch):
    """Was "pyimg is the base of the variant(s) py; give them another base or remove them first (...)" - now asked
    (No first): each variant back on its agent's own base (images extend VARIANT --no-base), then forgotten."""
    TS, answers = images_world
    TS.add_bookworm()
    TS.im.new_variant("py", "claude", base="pyimg")
    answers[:] = ["n"]
    with pytest.raises(ValueError, match="base of the variant"):
        TS.sv.remove("pyimg", podman=["podman"], run=TS.Podman())
    ran = []

    def run_one(command, terminal=False):
        ran.append(command)
        TS.im.extend(command[3], base="")
        return 0, []
    monkeypatch.setattr(TS.sv.fixes_module(), "run_one", run_one)
    answers[:] = ["y"]
    TS.sv.remove("pyimg", keep_image=True, podman=["podman"], run=TS.Podman())
    assert ran == [["sandbox-ai", "images", "extend", "py", "--no-base"]]
    assert "pyimg" not in TS.sv.read_registry() and TS.im.base_summary("py") is None


# --- the web interface: Add of an LLM server whose name is listed there ----------------------------------------------

WEB_LLM_DRIVER = r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "local"; state.page = "llm"; state.hosts = [{ name: "local", kind: "local" }];', context);
  answer = (method, path) => {
    if (method === "GET" && path.endsWith("/llm")) return [{ name: "lm", kind: "lmstudio", url: "http://127.0.0.1:1234" }];
    if (method === "GET") return [];
    return { output: "ok" };
  };
  await vm.runInContext("pages.llm(__main)", context); await settle();
  const byId = (id) => body.all().find(n => n.id === id);
  for (const id of ["llm-name", "llm-url", "llm-model", "llm-key-secret", "llm-key-value", "llm-headers", "llm-ca", "llm-vpn", "llm-memory"]) byId(id).value = "";
  byId("llm-name").value = "lm"; byId("llm-url").value = "http://127.0.0.1:1235";
  const add = main.all().find(n => n.tagName === "button" && n.textContent === "Add");
  add.fire("click"); await settle();
  result.posted = calls.filter(c => c.method === "POST").length;
  const yes = body.all().find(n => n.tagName === "button" && n.textContent === "Yes, replace it");
  result.asked = Boolean(yes);
  if (yes) { yes.fire("click"); await settle(); }
  result.bodies = calls.filter(c => c.method === "POST").map(c => JSON.parse(c.body));
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not __import__("shutil").which("node"), reason="needs node")
def test_web_add_of_a_listed_llm_name_asks_to_replace_it(tmp_path):
    """Was the refusal "there is an LLM endpoint lm already; remove it first or add --replace" in the form - now the
    page's own replace question (llm-replace), then the server is saved with replace."""
    import subprocess
    from test_web import FAKE_DOM
    driver = tmp_path / "llm.js"
    driver.write_text(FAKE_DOM + WEB_LLM_DRIVER)
    run = subprocess.run(["node", str(driver), str(ROOT / "sandbox/web/app.js")], capture_output=True, text=True,
                         timeout=60)
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout)
    assert result["posted"] == 0 and result["asked"], result
    assert [b for b in result["bodies"] if b.get("name") == "lm"] == [
        {**result["bodies"][-1], "replace": True, "confirm": True}], result


"""A service for a start while it runs (sandbox-ai service add|remove, service_live.py): the container a start with
--service gives (its podman create compared with services.create_command for a start with the same option, never
restated), the refusals of a start (Bubblewrap, Tor, an image not recorded) and of a running sandbox (a name or port
in use), the supervisor's op "component", and what it leaves: run.json, the sandbox's hosts file (changed in place),
the history, keep's list, the agent's intro, the run's end."""
import json
import os
from types import SimpleNamespace

import pytest

import test_browser_runtime as T
from test_browser_runtime import ALL_LIMITS, L, NS, bl, live  # noqa: F401 - the running session's fixture
from launcher_source import launcher_source  # noqa: E402

sl = T.load("service_live_test", "service_live.py")
sl._live = bl  # (one copy of the shared code: the fixture's stand-ins hold for it)
SV = bl.services()
DIGEST = "sha256:" + "d" * 64
REDIS = {"kind": "pulled", "image": f"docker.io/library/redis@{DIGEST}", "digest": DIGEST, "id": "sha256:" + "e" * 64,
         "user": "999:1000", "ports": [6379], "os": {"ID": "alpine"}, "reviewed": False, "added": "2026-11-27"}


@pytest.fixture
def svc(live, tmp_path, monkeypatch):
    config = tmp_path / "cfg" / "sandbox-ai"
    config.mkdir(parents=True, exist_ok=True)
    (config / "user-images.json").write_text(json.dumps({"version": 1, "images": {"redis": REDIS}}))
    monkeypatch.setattr(SV.hostinit_module(), "wants_init", lambda *a, **k: True)
    (live.session / "hosts").write_text("127.0.0.1 localhost agent-session-web\n::1 localhost agent-session-web\n")
    return live


def add(live, spec="db:image=redis,port=6379", **kwargs):
    return sl.add("web", spec, out=live.said.append, run=live.podman, sleep=lambda s: live.ports.add(6379), **kwargs)


def test_the_container_is_the_one_a_start_with_the_option_creates(svc):
    run = svc.make()
    inode = (svc.session / "hosts").stat().st_ino
    result = add(svc)
    assert result["ok"] and result["name"] == "db" and result["ports"] == [6379]
    created = svc.podman.created()
    assert len(created) == 1
    a = L.parse_args(["claude", "--backend", "podman", "--service", "db:image=redis,port=6379"])
    a.run_id, a.control_dir = "session-web", run
    L.check_services(a)
    SV.prepare(a, NS, svc.podman)
    expected, _ = SV.create_command(a, "agent-session-web", a.services[0], svc.session, NS, limits=ALL_LIMITS)
    assert created[0] == expected[1:]
    order = [call[0] for call in svc.podman.calls if call[0] in ("create", "init", "inspect", "start")]
    assert order == ["create", "init", "inspect", "start"]
    hosts = (svc.session / "hosts").read_text()
    assert hosts.splitlines()[0].split()[-1] == "db" and (svc.session / "hosts").stat().st_ino == inode, \
        "the name on the loopback, the file changed in place (the containers mount it)"


def test_what_it_leaves(svc):
    run = svc.make()
    intro = bl.module("intro")
    intro.write_state(run, {"version": 1, "agent": "claude", "folders": []})
    result = add(svc)
    record = T.run_json(svc)
    entry = record["services"][-1]
    assert entry["name"] == "db" and entry["live"] is True and entry["container"] == "agent-session-web-service-db"
    assert record["components_added"][-1] == {"component": "service", "name": "db",
                                              "option": ["--service", "db:image=redis,port=6379"],
                                              "time": record["components_added"][-1]["time"]}
    assert svc.starts.history("web")[-1]["component"] == "service"
    assert result["agent_told"] and "- db: localhost:6379" in (svc.session / intro.FILE).read_text()
    keep = bl.module("keep")
    keep.module("starts").module("sessions").PROC = svc.sessions.PROC
    keep.module("starts").module("net").USER_RUNTIME = keep.module("net").USER_RUNTIME = svc.net.USER_RUNTIME
    entry_, found = keep.target("web")
    items = [item for item in keep.build(entry_, found)["items"] if item["kind"] == "service"]
    assert items and items[0]["option"] == ["--service", "db:image=redis,port=6379"] and items[0]["ticked"]
    a = SimpleNamespace(control_dir=run, services=[])
    assert {"name": "db"} in SV.live_members(a), "its output is kept at the run's end"


def test_refusals(svc, monkeypatch):
    svc.make(record={"services": [{"name": "cache", "ports": [6379], "container": "x-service-cache"}]})
    with pytest.raises(bl.Refused, match="port 6379 is a port of the service cache"):
        add(svc)
    with pytest.raises(bl.Refused, match="runs a service named cache already"):
        add(svc, "cache:image=redis")
    with pytest.raises(bl.Refused, match="no image postgres of yours"):
        add(svc, "pg:image=postgres")
    assert not svc.podman.created()


def test_a_port_in_use_in_the_sandbox_is_refused_by_the_supervisor(svc):
    svc.make()
    svc.ports.add(6379)
    with pytest.raises(bl.Refused, match="port 6379 of the sandbox is in use already"):
        add(svc)
    assert not svc.podman.created()


def test_behind_tor_and_with_bubblewrap(svc, monkeypatch):
    svc.make(record={"backend": "bwrap"})
    with pytest.raises(bl.Refused, match="Bubblewrap") as caught:
        add(svc)
    assert caught.value.code == "restart"
    assert caught.value.restart == ["resume", "web", "--restart", "--backend", "podman", "--service",
                                    "db:image=redis,port=6379"]


def test_tor_refuses_it_as_a_start_does(svc, monkeypatch):
    svc.make()
    monkeypatch.setattr(L, "tor_run", lambda a: True)
    with pytest.raises(bl.Refused, match="refused behind Tor"):
        add(svc)


def test_keep_and_remove(svc):
    run = svc.make(options=("--backend", "podman", "--service", "db:image=redis,port=1"))
    add(svc, keep=True)
    assert svc.sessions.load("web")["options"] == ["--backend", "podman", "--service", "db:image=redis,port=6379"]
    result = sl.remove("web", "db", out=svc.said.append, run=svc.podman)
    assert result["removed"]
    assert ["rm", "--force", "--time", "5", "agent-session-web-service-db"] in svc.podman.calls
    record = T.run_json(svc)
    assert record["services"] == [] and record["components_added"] == []
    assert "db" not in (svc.session / "hosts").read_text()
    with pytest.raises(bl.Refused, match="runs no service named db"):
        sl.remove("web", "db", run=svc.podman)


def test_a_service_of_the_start_itself_is_not_removed_live(svc):
    svc.make(record={"services": [{"name": "cache", "ports": [6379], "container": "agent-session-web-service-cache"}]})
    with pytest.raises(bl.Refused, match="ends with the start"):
        sl.remove("web", "cache", run=svc.podman)


def test_the_command_line(svc, capsys):
    svc.make(record={"components_live": ["browser"]})
    assert sl.main(["add", "web", "db:image=redis,port=6379", "--json"]) == 1
    answer = json.loads(capsys.readouterr().out)
    assert answer["code"] == "restart" and answer["restart"] == ["resume", "web", "--restart", "--service",
                                                                 "db:image=redis,port=6379"]


def test_the_name_alone_takes_the_starts_own_service(svc):
    """The Board added --service db:... after the run began: `service add START db` starts that one."""
    svc.make(options=("--backend", "podman", "--service", "db:image=redis,port=6379"))
    result = add(svc, "db")
    assert result["ok"] and result["ports"] == [6379]
    assert T.run_json(svc)["components_added"][-1]["option"] == ["--service", "db:image=redis,port=6379"]


def test_the_agent_reads_the_hosts_file_service_add_changes():
    """The plan that makes the name reach the agent: the agent's /etc/hosts is the run's session/hosts bound into its
    container (as the browser's and each service's), Firejail inside keeps that bind (no --private-etc, no profile),
    and service add writes that file in place under net allow's lock - never a new file in its place."""
    import inspect
    launcher = launcher_source()
    assert '(session / "hosts", "/etc/hosts", "ro")' in launcher
    assert '(session / "hosts", "/etc/hosts", "ro")' in (T.ROOT / "sandbox/browser.py").read_text()
    source = inspect.getsource(T.rt.firejail_command)
    assert '"--noprofile"' in source and "private-etc" not in source
    add_source = inspect.getsource(sl.add)
    assert "hosts_lock(record)" in add_source and "hosts_names(session / \"hosts\", name)" in add_source
    assert "os.replace" not in inspect.getsource(sl.hosts_names) and "r+" in inspect.getsource(sl.hosts_names)


def test_review24_a_supervisor_that_fails_while_the_service_comes_up_leaves_no_container(svc, monkeypatch):
    """Review 24h: the service started, then its supervisor's "ready" failed (no answer, an error): the container
    must not run on without its record (run.json, the hosts file) - it is removed, as when it does not come up."""
    run = svc.make()
    net = bl.mcp().net_module()
    real = net.ask

    def ask(directory, request, *args, **kwargs):
        if request.get("action") == "ready":
            raise ValueError("the supervisor did not answer")
        return real(directory, request, *args, **kwargs)
    monkeypatch.setattr(net, "ask", ask)
    hosts = (svc.session / "hosts").read_text()
    with pytest.raises(bl.Refused, match="did not answer"):
        add(svc)
    assert ["start", "agent-session-web-service-db"] in svc.podman.calls
    assert ["rm", "--force", "--time", "5", "agent-session-web-service-db"] in svc.podman.calls
    assert not T.run_json(svc).get("services") and (svc.session / "hosts").read_text() == hosts
    assert run.is_dir()


@pytest.mark.parametrize("name", ["localhost", "agent-session-web"])
def test_review24_a_service_named_as_the_sandbox_itself_takes_nothing_of_its_hosts_file_with_it(svc, name):
    """Review 24h: a service is put on the loopback lines of the sandbox's /etc/hosts by its name, and taken off them
    by `service remove`; one named "localhost" (or the pod's own name, the sandbox's host name) took that name off
    with it - localhost no longer resolved in the sandbox. It is refused: the name is the sandbox's own."""
    svc.make()
    hosts = (svc.session / "hosts").read_text()
    with pytest.raises(bl.Refused, match="the sandbox's own"):
        add(svc, f"{name}:image=redis,port=6379")
    assert (svc.session / "hosts").read_text() == hosts and not svc.podman.created()

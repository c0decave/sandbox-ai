"""Final review 0.2.91, slice net (network, isolation, services): the findings, each pinned by its failing scenario.

1. `service add` of a service to a running start that has ready services of its own (--service pg:postgres): the
   check of the start's own services met their own running ports as taken - a fixed-port kind of the start (mongodb,
   rabbitmq) refused every live add ("runs once per start ... port 27017 is the service mongo's"), a postgres of the
   start was moved to 5433 in the services.env written for the agent (it runs on 5432).
2. A second live add rewrote /sandbox/session/services.env from the start's own services and the new one: the
   variables of a service added live before were gone (and their names taken by the new one); a removed one's
   stayed.
"""
import json

import pytest

import test_browser_runtime as T
from test_browser_runtime import bl, live  # noqa: F401 - the running session's fixture

sl = T.load("service_live_final_net", "service_live.py")
sl._live = bl
SV = bl.services()


def image(kind, index, user="999:999"):
    return {"kind": "built", "image": f"localhost/sandbox-ai-image-{kind}:latest", "id": "sha256:" + f"{index:x}" * 64,
            "builtin": kind, "reviewed": False, "user": user, "added": "2026-12-30"}


@pytest.fixture
def svc(live, tmp_path, monkeypatch):  # noqa: F811
    config = tmp_path / "cfg" / "sandbox-ai"
    config.mkdir(parents=True, exist_ok=True)
    (config / "user-images.json").write_text(json.dumps({"version": 1, "images": {
        "postgres": image("postgres", 1), "redis": image("redis", 2, "999:1000"), "mongodb": image("mongodb", 3),
        "valkey": image("valkey", 4, "999:1000")}}))
    monkeypatch.setattr(SV.hostinit_module(), "wants_init", lambda *a, **k: True)
    (live.session / "hosts").write_text("127.0.0.1 localhost agent-session-web\n::1 localhost agent-session-web\n")
    return live


def own(name, kind, ports):
    return {"name": name, "kind": kind, "ports": ports, "container": f"agent-session-web-service-{name}"}


def add(live, spec, port):
    return sl.add("web", spec, out=live.said.append, run=live.podman, sleep=lambda s: live.ports.add(port))


def env(live):
    return (live.session / "services.env").read_text()


def test_a_live_add_beside_a_fixed_port_service_of_the_start_is_not_refused(svc):
    svc.make(options=("--backend", "podman", "--service", "mongo:mongodb"),
             record={"services": [own("mongo", "mongodb", [27017])]})
    result = add(svc, "cache:redis", 6379)
    assert result["ok"] and result["ports"] == [6379]


def test_the_starts_own_postgres_keeps_its_port_in_the_agents_variables(svc):
    svc.make(options=("--backend", "podman", "--service", "pg:postgres"),
             record={"services": [own("pg", "postgres", [5432])]})
    add(svc, "cache:redis", 6379)
    text = env(svc)
    assert "PGPORT=5432" in text and "@localhost:5432/dev" in text, text
    assert "5433" not in text, text


def test_a_second_live_add_keeps_the_first_ones_variables_and_a_remove_takes_its_own(svc):
    svc.make()
    add(svc, "cache:redis", 6379)
    assert "REDIS_URL=redis://localhost:6379/0" in env(svc)
    add(svc, "kv:valkey", 6380)
    text = env(svc)
    assert "REDIS_URL=redis://localhost:6379/0" in text, text
    assert "KV_REDIS_URL=redis://localhost:6380/0" in text and "VALKEY_URL=redis://localhost:6380/0" in text, text
    assert T.run_json(svc)["services"][-1]["variables"] == ["VALKEY_URL", "KV_REDIS_URL"]
    sl.remove("web", "cache", out=svc.said.append, run=svc.podman)
    text = env(svc)
    assert "# cache" not in text and "redis://localhost:6379/0" not in text, text
    assert "KV_REDIS_URL=redis://localhost:6380/0" in text, text


# --- 3. outdated --update --background on a terminal asks first, as --update does ---------------------------------

def load_outdated():
    import importlib.util
    spec = importlib.util.spec_from_file_location("outdated_final_net", T.ROOT / "sandbox" / "outdated.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("answer, started", [("n", False), ("y", True)])
def test_update_in_the_background_on_a_terminal_asks_first(tmp_path, monkeypatch, answer, started):
    import builtins
    import sys
    o = load_outdated()
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    listed = {"items": [{"kind": "image", "name": "claude", "what": "its base is newer", "auto": None,
                         "command": "sandbox-ai build claude"}], "count": 1, "read": 1700000000, "running": None,
              "read_problems": [], "modes": {"mcp": "notify", "toolchain": "notify"}, "set": {}, "window": "",
              "security_mode": "standard"}
    monkeypatch.setattr(o, "collect", lambda **k: json.loads(json.dumps(listed)))
    monkeypatch.setattr(o, "remember_listing", lambda found: None)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True, raising=False)
    asked = []
    monkeypatch.setattr(builtins, "input", lambda question="": asked.append(question) or answer)
    spawned = []

    def background(argv, **kwargs):
        spawned.append(argv)
        raise SystemExit(0)  # (what follows it - the run in the background - is not this test's)
    monkeypatch.setattr(o, "background", background)
    try:
        o.main(["--update", "--background"], out=lambda line: None)
    except SystemExit:
        pass
    assert asked and "Take them now" in asked[-1], asked
    assert bool(spawned) == started, spawned

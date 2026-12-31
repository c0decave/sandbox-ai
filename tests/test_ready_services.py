"""Ready services (service_ready.py): --service postgres, redis, mariadb ... with one word - sandbox-ai's own
Containerfiles of databases, caches, a broker and object storage, each pinned by digest, whose service.json says how
the service starts and how the agent connects (DATABASE_URL, PGHOST ..., REDIS_URL ...), a password made for the run
(the same in every process of it, kept with a kept start), a second one of a kind on the next ports with prefixed
variables (db2:postgres: DB2_DATABASE_URL), and `sandbox-ai service list` (alias catalog) through main()."""
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sv = load("services_ready_tests", "sandbox/services.py")
im = load("images_for_ready_tests", "sandbox/images.py")
s = load("launcher_for_ready_tests", "sandbox/agent_sandbox.py")
sv._images = im
sv._launcher = s
im._services = sv
rd = sv.ready_module()
KINDS = ("clickhouse", "mariadb", "minio", "mongodb", "mysql", "opensearch", "postgres", "rabbitmq", "redis", "valkey")


@pytest.fixture(autouse=True)
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    (tmp_path / "state" / "sandbox-ai").mkdir(parents=True)
    (tmp_path / "state" / "sandbox-ai" / "exposed.json").write_text("[]")
    return tmp_path


def built(*kinds):
    """Your images of sandbox-ai's own Containerfiles KINDS, as images build-image --builtin records them."""
    for index, kind in enumerate(kinds):
        sv.record_entry(kind, {"kind": "built", "image": f"localhost/sandbox-ai-image-{kind}:latest",
                               "id": "sha256:" + f"{index:x}" * 64, "builtin": kind, "reviewed": False,
                               "user": "0:0"}, False)


def start(*options, run="claude-1234abcd"):
    a = s.parse_args(["claude", *options])
    a.vpn_profile = None
    a.run_id = run
    a.keep_home = False
    return a


def checked(*options, run="claude-1234abcd"):
    a = start(*options, run=run)
    sv.check(a, s)
    return a


# --- the templates ------------------------------------------------------------------------------------------------

def test_every_ready_kind_is_pinned_by_digest_and_says_how_the_agent_connects():
    assert tuple(rd.kinds()) == KINDS
    for kind, info in rd.kinds().items():
        text = (sv.BUILTIN_IMAGES / kind / "Containerfile").read_text()
        for _, ref in sv.external_images(text):
            assert sv.parse_reference(ref)["digest"], f"{kind}: {ref} pinned by its digest"
        assert info["version"] and info["about"] and info["connect"]["variables"], kind
        assert info["version"] in text.splitlines()[0] or kind == "minio", f"{kind}: its first line names its release"
        spec = sv.parse_spec(f"{kind}:{info['spec']}")
        assert spec["ports"] and spec["user"] and spec["data"], kind  # a port, a numeric user, its data in memory
        assert spec["read_only"], f"{kind}: a read-only root"
        assert not spec["caps"], f"{kind}: no capability"
        assert kind in sv.OWN_INIT or "tini" in text, f"{kind}: its own PID 1"


def test_a_template_with_a_wrong_connect_is_refused(tmp_path, monkeypatch):
    folder = tmp_path / "images" / "bad"
    folder.mkdir(parents=True)
    (folder / "Containerfile").write_text("# bad\nFROM docker.io/library/x:1.0\n")
    monkeypatch.setattr(sv, "BUILTIN_IMAGES", tmp_path / "images")
    for connect, match in (({"variables": {"URL": "x://{nope}"}}, "nope"),
                           ({"variables": {"URL": "{pw}"}}, "takes {pw}"),
                           ({"variables": {"URL": "{port2}"}}, "second of its ports"),
                           ({"variables": {"lower": "x"}}, "NAME"), ({"other": 1, "variables": {"A": "b"}}, "connect"),
                           ({"listen": {"cmd": 5}, "variables": {"A": "b"}}, "listen")):
        (folder / "service.json").write_text(json.dumps({"spec": "port=1", "connect": connect}))
        with pytest.raises(ValueError, match=re.escape(match)):
            sv.template_info("bad")


# --- a start's ready services ---------------------------------------------------------------------------------------

def test_service_postgres_alone_is_offered_its_build():
    with pytest.raises(ValueError) as refused:
        checked("--service", "postgres")
    assert "one of sandbox-ai's own Containerfiles" in str(refused.value)
    assert refused.value.fixes[0]["commands"] == [["sandbox-ai", "images", "build-image", "postgres", "--builtin",
                                                   "postgres"]]


def test_postgres_with_one_word_gets_its_defaults_and_the_agent_its_variables(tmp_path):
    built("postgres")
    a = checked("--service", "postgres")
    service = a.services[0]
    assert service["ports"] == [5432] and service["user"] == "999:999"
    assert {"name": "PGPORT", "value": "5432"} in service["env"]
    assert service["data"] == ["/var/lib/postgresql/data", "/var/run/postgresql"]
    env = rd.agent_environment(a)
    word = env["PGPASSWORD"]
    assert re.fullmatch(r"[A-Za-z0-9]{24}", word)
    assert env == {"DATABASE_URL": "postgresql://dev:" f"{word}@localhost:5432/dev", "PGHOST": "localhost",
                   "PGPORT": "5432", "PGUSER": "dev", "PGPASSWORD": word, "PGDATABASE": "dev"}
    # The service gets the same password - by name, never on its command line.
    argv, passed = sv.create_command(a, "pod", service, tmp_path, s, set())
    assert "--env" in argv and "POSTGRES_PASSWORD" in argv and word not in " ".join(argv)
    assert passed["POSTGRES_PASSWORD"] == word
    # The same in every process of the run (another copy of the modules), another in another run.
    other = load("services_ready_tests_2", "sandbox/services.py")
    other._images, other._launcher = im, s
    again = start("--service", "postgres")
    other.check(again, s)
    assert other.ready_module().agent_environment(again)["PGPASSWORD"] == word
    assert rd.agent_environment(checked("--service", "postgres", run="claude-99"))["PGPASSWORD"] != word
    assert any("DATABASE_URL" in note and "made for this run" in note for note in rd.notes(a))
    plan = sv.plan(a, s)[0]
    assert plan["kind"] == "postgres" and plan["variables"][0] == "DATABASE_URL" and word not in json.dumps(plan)
    record = sv.record_entries(a, "pod")[0]
    assert record["kind"] == "postgres" and "PGPASSWORD" in record["variables"] and word not in json.dumps(record)


def test_the_launcher_gives_the_agent_the_variables_and_never_replaces_yours(monkeypatch):
    built("postgres")
    monkeypatch.setenv("PGUSER", "mine")
    a = checked("--service", "postgres", "--env", "PGUSER")
    env = s.agent_environment(a)
    assert env["DATABASE_URL"].startswith("postgresql://dev:") and env["PGUSER"] == "mine"
    assert env["SANDBOX_AI_SERVICES"] == "postgres=localhost:5432"


def test_a_second_of_a_kind_gets_the_next_port_and_prefixed_variables():
    built("postgres", "redis", "valkey")
    a = checked("--service", "postgres", "--service", "db2:postgres", "--service", "redis", "--service", "valkey")
    ports = {service["name"]: service["ports"] for service in a.services}
    assert ports == {"postgres": [5432], "db2": [5433], "redis": [6379], "valkey": [6380]}
    assert {"name": "PGPORT", "value": "5433"} in a.services[1]["env"]
    assert a.services[3]["cmd"] == ["valkey-server", "--port", "6380"]
    env = rd.agent_environment(a)
    assert env["DATABASE_URL"].endswith("@localhost:5432/dev") and env["DB2_DATABASE_URL"].endswith(
        "@localhost:5433/dev")
    assert env["DB2_PGPORT"] == "5433" and env["PGPASSWORD"] != env["DB2_PGPASSWORD"]
    assert env["REDIS_URL"] == "redis://localhost:6379/0" and env["VALKEY_REDIS_URL"] == "redis://localhost:6380/0"
    assert env["VALKEY_URL"] == "redis://localhost:6380/0"


def test_a_kind_with_fixed_ports_runs_once_per_start():
    built("mongodb")
    with pytest.raises(ValueError, match="mongodb runs once per start"):
        checked("--service", "mongodb", "--service", "m2:mongodb")
    # a port of your own: the check's own words
    with pytest.raises(ValueError, match="the service mongodb's too"):
        checked("--service", "mongodb", "--service", "m2:mongodb,port=27017")


def test_a_default_is_replaced_key_by_key_and_a_variable_by_its_name():
    built("postgres")
    a = checked("--service", "postgres:env=POSTGRES_DB=app,memory=1g")
    service = a.services[0]
    names = {item["name"]: item.get("value") for item in service["env"]}
    assert names["POSTGRES_DB"] == "app" and names["POSTGRES_USER"] == "dev" and "PGDATA" in names
    assert service["memory"] == "1g"
    assert rd.agent_environment(a)["DATABASE_URL"].endswith("/app")
    own = checked("--service", "postgres:port=6000")
    assert own.services[0]["ports"] == [6000] and {"name": "PGPORT", "value": "6000"} in own.services[0]["env"]


def test_your_password_as_a_secret_or_a_variable_replaces_the_made_one(tmp_path):
    built("postgres", "mariadb")
    a = checked("--service", "postgres:secret=POSTGRES_PASSWORD=PG", "--service", "mariadb:env=MARIADB_PASSWORD=p@ss")
    pg, maria = a.services
    assert rd.made_environment(a, pg) == {}  # (the secret's value: passed as before, by prepare)
    assert "PGPASSWORD" not in rd.agent_environment(a)  # not read yet: never a made one instead
    pg["secrets"][0]["value"] = "a:b/c"
    env = rd.agent_environment(a)
    assert env["PGPASSWORD"] == "a:b/c" and env["DATABASE_URL"] == "postgresql://dev:" "a%3Ab%2Fc@localhost:5432/dev"
    # mariadb: its root password (not given) takes yours too
    assert rd.made_environment(a, maria) == {"MARIADB_ROOT_PASSWORD": "p@ss"}
    assert env["MYSQL_PWD"] == "p@ss" and env["MYSQL_HOST"] == "127.0.0.1"
    assert sv.create_command(a, "pod", maria, tmp_path, s, set())[0][-1] == "--port=3306"


def test_a_kept_start_keeps_its_password(monkeypatch):
    built("postgres")
    monkeypatch.setattr(sv, "volume_key", lambda a: "brisk-otter")
    first = rd.agent_environment(checked("--service", "postgres:keep=yes", run="claude-1"))["PGPASSWORD"]
    second = rd.agent_environment(checked("--service", "postgres:keep=yes", run="claude-2"))["PGPASSWORD"]
    assert first == second
    notes = rd.notes(checked("--service", "postgres:keep=yes"))
    assert any("made for the session" in note and "Podman volumes sandbox-ai-svc-brisk-otter_postgres-0, "
               "sandbox-ai-svc-brisk-otter_postgres-1" in note for note in notes), notes
    key = sv.config_dir() / rd.KEY_FILE
    assert key.stat().st_mode & 0o777 == 0o600 and len(key.read_bytes()) == 32


def test_the_presets_postgres_and_redis_start_as_before():
    built("postgres", "redis")
    a = checked("--service", "db:image=postgres,port=5432,user=999:999,env=POSTGRES_USER=dev,env=POSTGRES_PASSWORD=dev,"
                "env=POSTGRES_DB=dev,env=PGDATA=/var/lib/postgresql/data/pgdata,data=/var/lib/postgresql/data,"
                "data=/var/run/postgresql", "--service", "cache:image=redis,port=6379,user=999:1000,data=/data")
    db, cache = a.services
    assert db["ports"] == [5432] and cache["cmd"] == ["redis-server", "--port", "6379"]
    env = rd.agent_environment(a)
    assert env["DATABASE_URL"] == "postgresql://dev:dev@localhost:5432/dev" and env["REDIS_URL"].endswith(":6379/0")


def test_the_env_file_names_every_ready_service_of_the_run(tmp_path):
    built("postgres", "redis")
    a = checked("--service", "postgres", "--service", "cache:redis")
    path = rd.write_env_file(a, tmp_path)
    text = path.read_text()
    assert path.name == "services.env" and "# postgres" in text and "REDIS_URL=redis://localhost:6379/0" in text
    assert re.search(r"^DATABASE_URL=postgresql://dev:" r"[A-Za-z0-9]{24}@localhost:5432/dev$", text, re.M)
    assert rd.write_env_file(checked(), tmp_path / "none") is None


# --- sandbox-ai service list ----------------------------------------------------------------------------------------

def cli(*argv, colour=False, monkeypatch=None):
    live = load("service_live_ready_tests", "sandbox/service_live.py")
    lines = []
    if monkeypatch:
        monkeypatch.setenv("FORCE_COLOR" if colour else "NO_COLOR", "1")
        monkeypatch.delenv("NO_COLOR" if colour else "FORCE_COLOR", raising=False)
        monkeypatch.setenv("COLUMNS", "160")
    code = live.main(list(argv), out=lines.append)
    return code, "\n".join(lines), live


@pytest.mark.parametrize("colour", [False, True])
def test_service_list_is_a_table_of_the_ready_services(monkeypatch, colour):
    built("postgres")
    code, text, _ = cli("list", colour=colour, monkeypatch=monkeypatch)
    plain = re.sub(r"\x1b\[[0-9;]*m", "", text)
    assert code == 0 and plain.splitlines()[0].split() == ["NAME", "VERSION", "PORTS", "BUILT", "WHAT", "VARIABLES"]
    rows = {line.split()[0]: line for line in plain.splitlines()[1:] if line.startswith("  ") and line.split()
            and line.split()[0] in KINDS}
    assert set(rows) == set(KINDS)
    assert "17.11" in rows["postgres"] and " yes " in rows["postgres"] and " no " in rows["redis"]
    assert "DATABASE_URL" in rows["postgres"]
    assert ("\x1b[" in text) == colour
    code, catalog, _ = cli("catalog", monkeypatch=monkeypatch)
    assert code == 0 and catalog == plain


def test_service_list_json_is_json_alone(monkeypatch, capsys):
    built("redis")
    code, text, _ = cli("list", "--json", monkeypatch=monkeypatch)
    data = json.loads(text)
    assert code == 0 and data["ok"] and [row["name"] for row in data["services"]] == list(KINDS)
    redis = next(row for row in data["services"] if row["name"] == "redis")
    assert redis["built"] == ["redis"] and redis["ports"] == [6379] and redis["variables"] == ["REDIS_URL"]
    assert capsys.readouterr().err == ""


def test_service_list_of_a_start(monkeypatch, tmp_path):
    live = load("service_live_ready_tests_2", "sandbox/service_live.py")
    running = {"services": [{"name": "db", "kind": "postgres", "ports": [5432], "variables": ["DATABASE_URL"]},
                            {"name": "web", "ports": [8080], "live": True}]}
    monkeypatch.setattr(live, "start_entry", lambda start: ({"name": "brisk"}, running))
    monkeypatch.setenv("NO_COLOR", "1")
    lines = []
    assert live.main(["list", "brisk"], out=lines.append) == 0
    text = "\n".join(lines)
    assert text.splitlines()[0].split() == ["NAME", "KIND", "PORTS", "VARIABLES"]
    assert re.search(r"db\s+postgres\s+localhost:5432\s+DATABASE_URL", text)
    assert re.search(r"web \(added\)\s+-\s+localhost:8080\s+-", text)
    options = ["--service", "db2:postgres", "--service=x:image=y"]
    (tmp_path / "session.json").write_text(json.dumps({"options": options}))
    monkeypatch.setattr(live, "start_entry", lambda start: ({"name": "calm", "directory": str(tmp_path)}, None))
    lines.clear()
    assert live.main(["list", "calm", "--json"], out=lines.append) == 0
    rows = json.loads("\n".join(lines))["services"]
    assert rows[0] == {"name": "db2", "kind": "postgres", "ports": [5432], "variables": list(
        rd.kinds()["postgres"]["connect"]["variables"]), "state": "stopped", "live": False}
    assert rows[1]["name"] == "x" and rows[1]["kind"] == ""
    monkeypatch.setattr(live, "start_entry", lambda start: ({"name": "empty"}, {"services": []}))
    lines.clear()
    assert live.main(["list", "empty"], out=lines.append) == 0 and "(empty has no services)" in "\n".join(lines)

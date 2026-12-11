"""What a kept start's HOME holds and what is cleaned up by itself (user, 2026-12-09): the classification (precious
or made again by the tools), gc --report, gc --caches (--models) in depth, plain gc and a start's end dropping the
download caches, packing that leaves them out, gc --keep-per-project. Temporary trees only; end to end through
./sandbox-ai on a fake host (tests/live_fakes.py) and the functions themselves."""
import contextlib
import importlib.util
import json
import os
from pathlib import Path
import time

import pytest

from live_fakes import Host, ROOT

SPEC = importlib.util.spec_from_file_location("sandbox_state_classes_test", ROOT / "sandbox/state_classes.py")
sc = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(sc)
SPEC = importlib.util.spec_from_file_location("sandbox_statedirs_cleanup_test", ROOT / "sandbox/statedirs.py")
sd = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(sd)
SPEC = importlib.util.spec_from_file_location("sandbox_homepack_cleanup_test", ROOT / "sandbox/homepack.py")
hp = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(hp)
SPEC = importlib.util.spec_from_file_location("sandbox_starts_cleanup_test", ROOT / "sandbox/starts.py")
st = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(st)


@pytest.fixture
def host(tmp_path):
    h = Host(tmp_path)
    h.env.pop("SANDBOX_AI_RUN", None)  # (this suite may run inside a sandbox-ai run)
    return h


def write(path, size=0, text=None, age_days=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text) if text is not None else path.write_bytes(os.urandom(size) if size else b"")
    if age_days is not None:
        when = time.time() - age_days * 86400
        os.utime(path, (when, when))
    return path


def realistic_home(home):
    """A HOME as months of agent work leave it: the big caches, a model, a toolchain, build output, what matters."""
    write(home / ".cache/uv/archive-v0/wheel.whl", 200_000)
    write(home / ".cache/pip/http/blob", 100_000)
    write(home / ".cache/pre-commit/repo1100/hook", 300_000)
    write(home / ".npm/_cacache/content-v2/x", 80_000)
    write(home / ".cargo/registry/cache/crate.crate", 60_000)
    write(home / ".cargo/bin/mytool", 5_000)  # an installed tool: not a cache
    write(home / ".cargo/config.toml", text="[net]\n")
    write(home / "go/pkg/mod/example.com/m@v1/m.go", 4_000)
    write(home / "go/src/mine/main.go", text="package main\n")  # the agent's sources in GOPATH
    write(home / ".cache/huggingface/hub/model.bin", 150_000)
    write(home / ".local/share/uv/python/cpython-3.12/bin/python", 120_000)
    write(home / ".claude/projects/p/conversation.jsonl", 50_000)
    write(home / ".claude/projects/p/memory/MEMORY.md", text="remember\n")
    write(home / ".claude/.credentials.json", text="{}")
    write(home / ".config/gh/hosts.yml", text="token\n")
    write(home / "work/app/node_modules/x/index.js", 70_000)
    write(home / "work/app/src/main.py", text="print(1)\n")
    write(home / "notes.md", text="mine\n")
    (home / "go/pkg/mod/example.com/m@v1").chmod(0o555)  # read-only, as Go's module cache
    return home


# -- the classification ---------------------------------------------------------------------------------------------

def test_regenerable_names_the_caches_and_never_what_matters():
    for path in (".cache/uv", ".cache/uv/archive-v0/x", ".cache/pre-commit/repo1/hook", ".npm/_cacache",
                 ".cargo/registry/index/x", "go/pkg/mod/a/b", ".gradle/caches/modules-2", ".cache/pip/x"):
        assert sc.regenerable(path), path
    assert sc.regenerable("a/b/node_modules/x", ["build"]) and not sc.regenerable("a/b/node_modules/x", ["cache"])
    assert "models" in sc.regenerable(".cache/huggingface/hub/m", ["models"])
    for path in (".claude", ".claude/projects/p/c.jsonl", ".claude/projects/p/memory/MEMORY.md", ".claude.json",
                 ".codex/sessions/2026/a.jsonl", ".config/gh/hosts.yml", ".ssh/id_ed25519", ".gitconfig", ".bashrc",
                 ".cargo/bin/tool", ".cargo/config.toml", "go/src/mine/main.go", "notes.md", "work/app/src/main.py",
                 ".cache", ".cargo", ".npm", ".local/share", "go", "go/pkg"):
        assert sc.regenerable(path) is None, path


def test_a_path_inside_something_precious_is_never_regenerable_whatever_its_name():
    assert sc.precious(".claude/projects/p/node_modules/x")
    assert sc.regenerable(".claude/projects/p/node_modules/x") is None
    assert sc.regenerable(".config/gh/.cache/uv") is None
    assert sc.regenerable(".codex/__pycache__") is None
    assert sc.classify(".claude/projects/p/node_modules/x")["class"] == "precious"


def test_odd_paths_are_judged_by_nothing():
    for path in ("", "/", "/etc/passwd", "..", "../x", ".cache/../.claude", ".", "a\0b", None, 5, "./.cache/./uv/.."):
        assert sc.regenerable(path) is None and sc.precious(path) is None, repr(path)
        assert sc.classify(path)["class"] == "work"
    assert sc.regenerable(".cache//uv/x")  # a doubled slash is the same folder


def test_classify_gives_one_class_per_path():
    assert sc.classify(".cache/uv/x")["class"] == "caches"
    assert sc.classify(".cache/huggingface/x")["class"] == "models"
    assert sc.classify(".rustup/toolchains")["class"] == "toolchains"
    assert sc.classify("p/node_modules")["class"] == "build"
    assert sc.classify(".claude/projects")["class"] == "precious"
    assert sc.classify("p/src/main.py")["class"] == "work"
    assert sc.classify(".cache/some-tool/x")["class"] == "work"  # unnamed: left alone


def test_the_lists_stay_disjoint_from_precious_and_agree_with_statedirs():
    for path in sc.cache_paths(sc.TIERS):
        assert sc.precious(path) is None, path
        assert not any(sc.inside(path, root) for root, _ in sc.PRECIOUS), path
    assert sd.CACHES == sc.cache_paths(("cache",)) and sd.MODELS == sc.cache_paths(("models",))
    assert set(sd.REMOVABLE_TOOLCHAINS) == set(sc.cache_paths(("toolchain",)))
    assert ".cache/pip" in sd.CACHES and ".cache/uv" in sd.CACHES and ".cache/pre-commit" in sd.CACHES
    assert ".cache/huggingface" not in sd.CACHES  # a model: only on request
    for path in sd.CACHES + sd.MODELS:
        assert path in sd.HOME_PATHS, path  # the HOME detail names (and measures) each of them


def test_breakdown_adds_up_and_puts_every_byte_in_one_class(tmp_path):
    home = realistic_home(tmp_path / "home")
    found = sc.breakdown(home)
    assert found["bytes"] == sum(found["classes"].values()) and not found["partial"]
    classes = found["classes"]
    assert classes["caches"] >= 740_000 and classes["models"] >= 150_000 and classes["toolchains"] >= 120_000
    assert classes["build"] >= 70_000 and classes["precious"] >= 50_000
    # the tool in .cargo/bin, the sources and notes - and the folders' own blocks, which differ by file system (4 KiB
    # each on ext4: 77824 on GitHub's runners)
    assert 0 < classes["work"] < 200_000
    paths = {item["path"]: item for item in found["items"]}
    assert paths[".cache/pre-commit"]["class"] == "caches" and paths[".claude"]["class"] == "precious"
    assert paths["work/app/node_modules"]["class"] == "build" and paths["work"]["class"] == "work"
    assert found["items"] == sorted(found["items"], key=lambda item: -item["bytes"])
    assert sc.breakdown(tmp_path / "missing")["bytes"] == 0


def test_breakdown_never_follows_a_link(tmp_path):
    outside = write(tmp_path / "outside/huge", 500_000)
    home = tmp_path / "home"
    write(home / "a", 1000)
    (home / ".cache").mkdir()
    (home / ".cache/uv").symlink_to(outside.parent)
    found = sc.breakdown(home)
    assert found["bytes"] < 100_000 and outside.exists()


# -- clearing the caches --------------------------------------------------------------------------------------------

def test_clear_caches_empties_every_named_cache_even_read_only_ones_and_nothing_else(tmp_path):
    home = realistic_home(tmp_path / "home")
    planned = sd.clear_caches([home], dry_run=True)
    assert {item["path"] for item in planned} == {".cache/uv", ".cache/pip", ".cache/pre-commit", ".npm/_cacache",
                                                  ".cargo/registry", "go/pkg/mod"}
    assert (home / ".cache/uv/archive-v0/wheel.whl").exists()
    done = sd.clear_caches([home])
    assert {item["path"] for item in done} == {item["path"] for item in planned}
    for item in done:
        assert not (home / item["path"]).exists(), item  # (go/pkg/mod was read-only)
    assert sum(item["bytes"] for item in done) >= 740_000
    for kept in (".cache/huggingface/hub/model.bin", ".local/share/uv/python/cpython-3.12/bin/python",
                 ".claude/projects/p/conversation.jsonl", ".claude/projects/p/memory/MEMORY.md",
                 ".claude/.credentials.json", ".config/gh/hosts.yml", ".cargo/bin/mytool", ".cargo/config.toml",
                 "go/src/mine/main.go", "work/app/node_modules/x/index.js", "work/app/src/main.py", "notes.md"):
        assert (home / kept).exists(), kept
    assert [item["path"] for item in sd.clear_caches([home], models=True)] == [".cache/huggingface"]


# -- packing leaves the caches out --------------------------------------------------------------------------------

def test_a_packed_home_leaves_the_caches_out_and_unpacks_to_the_rest(tmp_path, monkeypatch):
    monkeypatch.setattr(hp, "zstd", lambda: None)
    directory = tmp_path / "start"
    realistic_home(directory / "home")
    with_caches = hp.pack(directory, skip=None)
    assert not (directory / "home").exists()
    full = (directory / with_caches["archive"]).stat().st_size
    hp.unpack(directory)
    record = hp.pack(directory, skip=sc.skip_in_pack())
    assert record["archive_bytes"] < full * 0.6 and ".cache/uv" in record["left_out"]
    assert ".cache/pre-commit" in record["left_out"] and ".claude" not in " ".join(record["left_out"])
    hp.unpack(directory)
    home = directory / "home"
    assert not (home / ".cache/uv").exists() and not (home / "go/pkg/mod").exists()
    for kept in (".claude/projects/p/conversation.jsonl", ".cache/huggingface/hub/model.bin", ".cargo/bin/mytool",
                 "work/app/src/main.py", ".cargo/config.toml"):
        assert (home / kept).exists(), kept


# -- the commands ----------------------------------------------------------------------------------------------------

def kept_session(host, name, last_used_days=40, workspace=None, pod="agent-claude-0123abcd"):
    """A kept start whose run ended (stopped); its HOME as an agent fills it."""
    directory = host.home / ".local/state/sandbox-ai/sessions" / name
    (directory / "tmux").mkdir(parents=True, mode=0o700)
    when = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - last_used_days * 86400))
    data = {"agent": "claude", "options": [], "agent_args": [], "backend": "podman", "podman_url": None,
            "workspace": workspace or str(host.workspace), "cwd": str(host.workspace), "created": when,
            "cwd_project": None, "ready": True, "name": name, "project": host.workspace.name, "keep": True,
            "mode": "tmux", "pod": pod, "pid": 2 ** 22 + 17, "pid_start": 1,
            "started": when}
    (directory / "session.json").write_text(json.dumps(data))
    (directory / "exit.json").write_text(json.dumps({"status": 0, "ended": when}))
    return realistic_home(directory / "home")


LIVE = {"FAKE_PODMAN_POD_LIVE": "1"}


def running_session(host, name, last_used_days=40, workspace=None):
    """A kept start whose pod still runs (orphaned: its supervisor is gone, its run did not end)."""
    home = kept_session(host, name, last_used_days, workspace, pod="agent-claude-live0001")
    (home.parent / "exit.json").unlink()
    host.store.mkdir(parents=True, exist_ok=True)
    (host.store / "fake-pods.json").write_text(json.dumps({"agent-claude-live0001": {}}))
    return home


def cached(home):
    return [path for path in (".cache/uv", ".cache/pre-commit", ".npm/_cacache") if (home / path).exists()]


def test_plain_gc_empties_the_caches_of_stopped_kept_starts_and_lists_them_in_its_dry_run(host):
    home = kept_session(host, "old-one")
    dry = host.run("gc", "--dry-run", "--json", "--no-compact")
    assert dry.returncode == 0, dry.stderr
    assert {item["path"] for item in json.loads(dry.stdout)["caches"]} >= {".cache/uv", ".cache/pre-commit"}
    assert len(cached(home)) == 3
    done = host.run("gc", "--no-compact")
    assert done.returncode == 0, done.stderr
    assert "removed the download caches in the kept HOMEs" in done.stdout
    assert cached(home) == [] and (home / ".claude/projects/p/conversation.jsonl").exists()
    assert (home / ".cache/huggingface/hub/model.bin").exists()  # a model stays without --models


def test_prune_caches_false_keeps_them_for_plain_gc_but_gc_caches_still_empties(host):
    assert host.run("defaults", "set", "prune_caches", "false").returncode == 0
    home = kept_session(host, "old-one")
    assert host.run("gc", "--no-compact").returncode == 0
    assert len(cached(home)) == 3
    assert host.run("gc", "--caches", "--no-compact").returncode == 0
    assert cached(home) == []


def test_prune_caches_is_a_boolean_default(host):
    bad = host.run("defaults", "set", "prune_caches", "sometimes")
    assert bad.returncode != 0
    assert host.run("defaults", "set", "prune_caches", "true").returncode == 0
    assert host.run("defaults", "unset", "prune_caches").returncode == 0


def test_gc_caches_models_is_shown_and_asked_then_empties_the_models(host):
    home = kept_session(host, "old-one")
    refused = host.run("gc", "--caches", "--models", "--only")  # no terminal, no --yes: shown, nothing removed
    assert refused.returncode == 1 and ".cache/huggingface" in refused.stdout and "--yes" in refused.stderr
    assert (home / ".cache/huggingface/hub/model.bin").exists() and len(cached(home)) == 3
    assert host.run("gc", "--models").returncode == 1  # --models goes with --caches
    done = host.run("gc", "--only", "--caches", "--models", "--yes")
    assert done.returncode == 0, done.stderr
    assert not (home / ".cache/huggingface").exists() and cached(home) == []
    assert (home / ".claude/projects/p/conversation.jsonl").exists()


def test_a_running_start_keeps_its_caches(host):
    stopped = kept_session(host, "old-one")
    running = running_session(host, "busy-one")
    assert host.run("gc", "--only", "--caches", "--yes", env=LIVE).returncode == 0
    assert cached(stopped) == [] and len(cached(running)) == 3
    assert host.run("gc", "--no-compact", env=LIVE).returncode == 0  # plain gc as well
    assert len(cached(running)) == 3


def test_the_report_names_what_is_precious_and_what_the_tools_make_again(host):
    kept_session(host, "alpha", 40)
    kept_session(host, "beta", 5)
    result = host.run("gc", "--report", "--json")
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert {item["name"] for item in data["starts"]} == {"alpha", "beta"}
    first = data["starts"][0]
    assert first["classes"]["caches"] >= 740_000 and first["classes"]["precious"] >= 50_000
    assert first["regenerable"] == sum(first["classes"].get(name, 0) for name in ("caches", "models", "toolchains",
                                                                                   "build"))
    assert first["bytes"] >= first["home_bytes"] > 0
    assert len(data["projects"]) == 1 and data["projects"][0]["starts"] == 2
    assert data["totals"]["classes"]["caches"] >= 2 * 740_000
    assert any("--caches" in item["command"] for item in data["recommend"])
    assert set(data["titles"]) >= {"precious", "caches", "work"}
    text = host.run("gc", "--report", "--no-color")
    assert text.returncode == 0 and "PRECIOUS" in text.stdout and "REGENERABLE" in text.stdout
    assert "alpha" in text.stdout and "What could be freed" in text.stdout
    for other in ("--dry-run", "--caches", "--yes", "--usage", "--older-than=5"):
        assert host.run("gc", "--report", other).returncode == 1, other


def test_keep_per_project_lists_asks_and_removes_the_older_beyond_the_newest(host):
    for name, days in (("p1", 2), ("p2", 20), ("p3", 40), ("p4", 60), ("p5", 90)):
        kept_session(host, name, days)
    other = kept_session(host, "elsewhere", 100, workspace="/srv/another")
    base = host.home / ".local/state/sandbox-ai/sessions"
    dry = host.run("gc", "--only", "--keep-per-project", "2", "--dry-run", "--json")
    assert dry.returncode == 0, dry.stderr
    planned = json.loads(dry.stdout)["pruned"]
    assert [item["name"] for item in planned] == ["p3", "p4", "p5"]
    assert planned[0]["rank"] == 3 and planned[0]["of"] == 5 and planned[0]["bytes"] > 100_000
    assert all((base / name).exists() for name in ("p1", "p2", "p3", "p4", "p5", "elsewhere"))
    refused = host.run("gc", "--only", "--keep-per-project", "2")  # no terminal: shown, nothing removed
    assert refused.returncode == 1 and "p3" in refused.stdout and "p5" in refused.stdout and "--yes" in refused.stderr
    assert (base / "p5").exists()
    done = host.run("gc", "--only", "--keep-per-project", "2", "--yes")
    assert done.returncode == 0, done.stderr
    assert [name for name in ("p1", "p2", "p3", "p4", "p5") if (base / name).exists()] == ["p1", "p2"]
    assert (base / "elsewhere").exists() and other.exists()  # alone in its project: its newest
    # a younger limit: --min-age keeps what was used lately whatever the count
    for name, days in (("q1", 1), ("q2", 3), ("q3", 5)):
        kept_session(host, name, days, workspace="/srv/young")
    dry = host.run("gc", "--only", "--keep-per-project", "1", "--dry-run", "--json")
    assert "q" not in "".join(item["name"][:1] for item in json.loads(dry.stdout)["pruned"] if item["name"] != "p2")
    young = host.run("gc", "--only", "--keep-per-project", "1", "--min-age", "2", "--dry-run", "--json")
    assert {item["name"] for item in json.loads(young.stdout)["pruned"]} >= {"q2", "q3"}


def test_keep_per_project_never_touches_a_running_start_nor_one_on_your_own_folder(host):
    kept_session(host, "new", 1)
    running = running_session(host, "oldrun", 70)
    own = kept_session(host, "mine", 80)
    data = json.loads((own.parent / "session.json").read_text())
    data["own_home"] = str(host.workspace / "own-home")
    data["keep"] = False
    (own.parent / "session.json").write_text(json.dumps(data))
    kept_session(host, "stopped-old", 75)
    dry = host.run("gc", "--only", "--keep-per-project", "1", "--dry-run", "--json", env=LIVE)
    assert dry.returncode == 0, dry.stderr
    names = {item["name"] for item in json.loads(dry.stdout)["pruned"]}
    assert names == {"stopped-old"}  # "mine" is on your folder, "oldrun" runs, "new" is the newest
    assert running.exists()


def test_keep_per_project_argument_errors(host):
    assert host.run("gc", "--keep-per-project", "0").returncode == 1
    assert host.run("gc", "--keep-per-project", "2", "--older-than", "9").returncode == 1
    assert host.run("gc", "--min-age", "9").returncode == 1
    assert host.run("gc", "--keep-per-project", "2", "--report").returncode == 1
    assert host.run("gc", "--keep-per-project", "2", "--home", "x").returncode == 1


def test_a_starts_end_drops_its_caches_but_never_an_own_home_a_later_run_or_with_prune_caches_false(host, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(host.home / ".local/state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(host.home / ".config"))
    home = kept_session(host, "ended-one", 1)
    directory = home.parent
    assert st.prune_at_end("ended-one", "run-1") != [] and cached(home) == []
    assert (home / ".claude/projects/p/conversation.jsonl").exists() and (home / ".cache/huggingface").exists()
    # a later run of the start began: its HOME is in use
    later = kept_session(host, "later-one", 1)
    data = json.loads((later.parent / "session.json").read_text())
    data["run"] = "run-2"
    (later.parent / "session.json").write_text(json.dumps(data))
    assert st.prune_at_end("later-one", "run-1") == [] and len(cached(later)) == 3
    # a folder of yours as HOME
    own = kept_session(host, "own-one", 1)
    data = json.loads((own.parent / "session.json").read_text())
    data["own_home"] = str(own)
    (own.parent / "session.json").write_text(json.dumps(data))
    assert st.prune_at_end("own-one", "run-1") == [] and len(cached(own)) == 3
    # off
    off = kept_session(host, "off-one", 1)
    (host.home / ".config/sandbox-ai").mkdir(parents=True, exist_ok=True)
    (host.home / ".config/sandbox-ai/defaults.json").write_text(json.dumps({"version": 1, "prune_caches": False}))
    assert st.prune_at_end("off-one", "run-1") == [] and len(cached(off)) == 3
    # a broken defaults file counts as off: nothing is removed on a guess
    (host.home / ".config/sandbox-ai/defaults.json").write_text("{not json")
    assert st.prune_at_end("off-one", "run-1") == [] and len(cached(off)) == 3
    assert directory.exists()


def test_the_exit_event_of_a_run_drops_the_caches_of_its_kept_start(host, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(host.home / ".local/state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(host.home / ".config"))
    home = kept_session(host, "ended-two", 1)
    control = host.home / "control"
    control.mkdir()
    (control / "run.json").write_text(json.dumps({"name": "ended-two", "start": "ended-two", "run": "run-9",
                                                    "agent": "claude"}))
    assert st.run_event(str(control), "exit", 0)
    assert cached(home) == [] and (home / ".claude/projects/p/conversation.jsonl").exists()
    # a start that keeps no HOME has nothing to drop, and the event still ends well
    plain = host.home / "control2"
    plain.mkdir()
    (plain / "run.json").write_text(json.dumps({"name": "x-run", "run": "run-10", "agent": "claude"}))
    assert st.run_event(str(plain), "exit", 0)


def test_gc_pack_leaves_the_caches_out_of_the_archive(host):
    home = kept_session(host, "packme", 40)
    done = host.run("gc", "--pack", "--home", "packme", "--yes")
    assert done.returncode == 0, done.stderr
    directory = home.parent
    record = json.loads((directory / "home.pack.json").read_text())
    assert ".cache/uv" in record["left_out"] and ".cache/pre-commit" in record["left_out"]
    assert host.run("gc", "--unpack", "packme").returncode == 0
    assert not (home / ".cache/uv").exists() and (home / ".claude/projects/p/conversation.jsonl").exists()
    assert (home / ".cache/huggingface/hub/model.bin").exists()


def test_the_help_names_the_new_options(host):
    text = host.run("gc", "--help").stdout
    for word in ("--report", "--keep-per-project", "--min-age", "--models"):
        assert word in text, word


# -- review 2 of 0.2.73 (state hygiene): what a hostile or odd HOME must not break, and what must survive ---------------

def deep_tree(top, levels=1300):
    """A folder TOP with one folder inside the other LEVELS deep (one-letter names: the path stays below PATH_MAX), made
    from inside so no path is long - what an agent (or a runaway tool) can leave in its HOME. Python's own recursion
    (shutil.rmtree, a recursive walk) fails on it."""
    top = Path(top)
    top.mkdir(parents=True, exist_ok=True)
    here = os.getcwd()
    try:
        os.chdir(top)
        for _ in range(levels):
            os.mkdir("a")
            os.chdir("a")
        Path("leaf").write_bytes(b"x" * 5000)
    finally:
        os.chdir(here)
    return top


def test_breakdown_survives_a_tree_deeper_than_the_recursion_limit(tmp_path):
    home = tmp_path / "home"
    write(home / "notes.md", text="mine\n")
    deep_tree(home / "scratch")
    found = sc.breakdown(home)  # (it raised RecursionError)
    assert found["bytes"] >= 5000 and found["bytes"] == sum(found["classes"].values())
    assert any(item["path"] == "scratch" for item in found["items"])
    sd.force_rmtree(home / "scratch")
    assert not (home / "scratch").exists()


def test_a_cache_tree_deeper_than_the_recursion_limit_is_removed_and_the_rest_stays(tmp_path):
    home = tmp_path / "home"
    write(home / ".claude/projects/p/conversation.jsonl", 100)
    deep_tree(home / ".cache/pip/http")
    write(home / ".cache/uv/wheel", 1000)
    done = sd.clear_caches([home])  # (it raised RecursionError and every later start waited for the same crash)
    assert {item["path"] for item in done} == {".cache/pip", ".cache/uv"}
    assert not (home / ".cache/pip").exists() and (home / ".claude/projects/p/conversation.jsonl").exists()


def test_packing_and_deleting_remove_a_very_deep_tree_too(host):
    home = kept_session(host, "deepone", 1)
    deep_tree(home / "scratch")
    directory = home.parent
    hp.remove_tree(home / "scratch")
    assert not (home / "scratch").exists()
    deep_tree(home / "again")
    done = host.run("delete", "deepone", "--yes")
    assert done.returncode == 0, done.stderr
    assert not directory.exists()


def test_gc_report_survives_a_very_deep_tree_in_a_home(host):
    home = kept_session(host, "deepreport", 3)
    deep_tree(home / "scratch")
    result = host.run("gc", "--report", "--json")
    assert result.returncode == 0, result.stderr[-600:]
    assert json.loads(result.stdout)["starts"][0]["home_bytes"] > 0
    sd.force_rmtree(home / "scratch")


def test_a_hard_link_is_counted_once_by_the_breakdown(tmp_path):
    home = tmp_path / "home"
    blob = write(home / ".cache/pnpm/store/blob", 200_000)
    (home / "app/node_modules/x").mkdir(parents=True)
    os.link(blob, home / "app/node_modules/x/blob")  # pnpm: the project's files are links into the store
    found = sc.breakdown(home)
    assert found["bytes"] < 260_000, found["bytes"]  # (twice 200 KB before)
    assert found["bytes"] == sum(found["classes"].values())


def test_the_hugging_face_login_survives_gc_models(tmp_path):
    home = tmp_path / "home"
    write(home / ".cache/huggingface/hub/models--x/blob", 100_000)
    write(home / ".cache/huggingface/token", text="hf_secret")
    write(home / ".cache/huggingface/stored_tokens", text="[tokens]")
    assert sc.precious(".cache/huggingface/token") and sc.regenerable(".cache/huggingface/token") is None
    done = sd.clear_caches([home], models=True)
    assert [item["path"] for item in done] == [".cache/huggingface"]
    assert not (home / ".cache/huggingface/hub").exists()
    assert (home / ".cache/huggingface/token").read_text() == "hf_secret"
    assert (home / ".cache/huggingface/stored_tokens").exists()


def test_a_link_inside_a_cache_or_above_it_is_never_followed_by_clear_caches(tmp_path):
    outside = tmp_path / "outside"
    write(outside / "keep/precious.txt", text="mine\n")
    home = tmp_path / "home"
    write(home / ".cache/pip/http/blob", 1000)
    (home / ".cache/pip/evil").symlink_to(outside)           # a link inside a cache: unlinked, not followed
    (home / ".cache/uv").symlink_to(outside)                   # the cache itself a link: left alone
    (home / "go").symlink_to(outside)                          # a folder above one (go/pkg/mod): left alone
    (outside / "pkg/mod").mkdir(parents=True)
    write(outside / "pkg/mod/m.go", 1000)
    before = {path.relative_to(outside) for path in outside.rglob("*")}
    done = sd.clear_caches([home], models=True)
    assert {item["path"] for item in done} == {".cache/pip"}
    assert {path.relative_to(outside) for path in outside.rglob("*")} == before
    assert (outside / "keep/precious.txt").exists() and not (home / ".cache/pip").exists()
    # build output and toolchains below a link are not reached either
    link = tmp_path / "home2"
    write(link / "real/node_modules/x/index.js", 1000)
    (link / "app").symlink_to(link / "real")
    write(link / ".rustup/toolchains/t", 1000)
    scan = sd.Scan()
    items = sd.home_removable(scan, link, ["build", "toolchains"])
    assert sd.remove_home_items(link, items)
    (link / "elsewhere").mkdir()
    write(outside / "node_modules/y", 1000)
    (link / "elsewhere/node_modules").symlink_to(outside / "node_modules")
    assert sd.remove_home_items(link, [{"kind": "build", "what": "node_modules", "path": "elsewhere/node_modules",
                                        "bytes": 1}]) == []
    assert (outside / "node_modules/y").exists()


def test_prune_at_end_looks_at_its_start_again_once_it_holds_the_lock(host, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(host.home / ".local/state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(host.home / ".config"))
    home = kept_session(host, "resumed-meanwhile", 1)
    sessions = st.module("sessions")
    real = sessions.session_lock

    @contextlib.contextmanager
    def lock_after_a_resume(name, create=False):
        # (the resume of the start began and ended its own locked step between prune_at_end's read and its lock)
        path = sessions.session_dir(name) / "session.json"
        data = json.loads(path.read_text())
        data["run"] = "run-2"
        path.write_text(json.dumps(data))
        with real(name, create):
            yield
    monkeypatch.setattr(sessions, "session_lock", lock_after_a_resume)
    assert st.prune_at_end("resumed-meanwhile", "run-1") == [] and len(cached(home)) == 3


def test_a_start_whose_pod_cannot_be_told_keeps_its_caches(host, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(host.home / ".local/state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(host.home / ".config"))
    home = kept_session(host, "pod-unknown", 40)
    sessions = st.module("sessions")
    monkeypatch.setattr(sessions, "lost", lambda name, data: None)  # Podman does not answer: "stopped" is a guess
    found = [entry for entry in st.entries(True, prune=False) if entry["name"] == "pod-unknown"]
    assert found and st.clear_caches(found) == [] and len(cached(home)) == 3
    assert st.clear_home_kinds(found, ["build"]) == [] and (home / "work/app/node_modules").exists()
    monkeypatch.setattr(sessions, "lost", lambda name, data: False)
    assert st.clear_caches(found) != [] and cached(home) == []


def test_the_report_does_not_hold_a_starts_lock_while_it_measures(host, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(host.home / ".local/state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(host.home / ".config"))
    kept_session(host, "measured", 3)
    sessions, classes = st.module("sessions"), st.module("statedirs").classes()
    real, held = classes.breakdown, []

    def measuring(home, *args, **kwargs):
        try:  # a resume, a stop or a delete begins now: it must not be refused for the length of a measurement
            with sessions.session_lock("measured"):
                held.append(False)
        except sessions.Locked:
            held.append(True)
        return real(home, *args, **kwargs)
    monkeypatch.setattr(classes, "breakdown", measuring)
    assert st.report()["starts"][0]["home_bytes"] > 0
    assert held == [False]


def test_keep_per_project_removes_only_what_was_confirmed(host, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(host.home / ".local/state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(host.home / ".config"))
    for name, days in (("p1", 2), ("p2", 20), ("p3", 40), ("p4", 60), ("p5", 90)):
        kept_session(host, name, days)
    base = host.home / ".local/state/sandbox-ai/sessions"
    shown = [item["id"] for item in st.prune_projects(st.entries(True, prune=False), 2, 14, dry_run=True)]
    assert shown == ["p3", "p4", "p5"]
    kept_session(host, "fresh", 1)  # a start ended while the question was open: p2 is now beyond the newest 2
    gone = st.gc(only=True, keep_per_project=2, only_ids=set(shown))
    assert [item["id"] for item in gone["pruned"]] == ["p3", "p4", "p5"]
    assert (base / "p2").exists() and (base / "fresh").exists() and not (base / "p3").exists()


def test_no_gc_dry_run_changes_a_start(host):
    for name, days in (("p1", 2), ("p2", 20), ("p3", 40), ("p4", 60)):
        kept_session(host, name, days)
    running_session(host, "runs", 80)
    base = host.home / ".local/state/sandbox-ai/sessions"

    def files():
        return {str(path.relative_to(base)): (path.stat().st_size, path.stat().st_mtime_ns)
                for path in base.rglob("*") if path.is_file() and path.name != ".lock"}
    before = files()
    for arguments in (("--dry-run",), ("--dry-run", "--keep-per-project", "1"),
                      ("--only", "--caches", "--models", "--dry-run"),
                      ("--only", "--keep-per-project", "1", "--caches", "--build-output", "--toolchains",
                       "--transcripts", "1", "--dry-run")):
        assert host.run("gc", *arguments, env=LIVE).returncode == 0, arguments
        assert files() == before, arguments
    assert host.run("gc", "--report", env=LIVE).returncode == 0 and files() == before


def test_the_breakdown_keeps_at_most_so_many_paths_and_still_adds_up(tmp_path, monkeypatch):
    home = tmp_path / "home"
    for index in range(40):
        write(home / f"w/p{index}/node_modules/x/i.js", 1000)
    monkeypatch.setattr(sc, "ITEM_KEYS", 5)
    found = sc.breakdown(home)
    assert found["bytes"] == sum(found["classes"].values()) and found["classes"]["build"] >= 40_000
    assert sum(item["bytes"] for item in found["items"] if item["class"] == "build") >= 40_000


def test_rmtree_deep_makes_read_only_folders_writable_and_never_follows_a_link(tmp_path):
    outside = tmp_path / "outside"
    write(outside / "keep.txt", text="mine\n")
    top = tmp_path / "go/pkg/mod"
    write(top / "a@v1/b/f.go", 100).chmod(0o444)
    (top / "link").symlink_to(outside)
    for folder in (top / "a@v1/b", top / "a@v1", top):
        folder.chmod(0o555)
    hp.rmtree_deep(top)
    assert not top.exists() and (outside / "keep.txt").exists()
    (tmp_path / "go/pkg").chmod(0o700)


AGENT_STATE = {  # where each agent keeps its conversations, memory, settings and login in its HOME
    "claude": [".claude/projects/p/s.jsonl", ".claude/projects/p/memory/MEMORY.md", ".claude/settings.json",
               ".claude/.credentials.json", ".claude.json", ".claude/projects/p/node_modules/x"],
    "codex": [".codex/sessions/2026/01/01/rollout-x.jsonl", ".codex/archived_sessions/rollout-y.jsonl",
              ".codex/auth.json", ".codex/config.toml", ".codex/memories/m.md"],
    "opencode and opencode2": [".local/share/opencode/opencode.db", ".local/share/opencode/auth.json",
                               ".local/share/opencode/storage/session/x/y.json", ".config/opencode/opencode.jsonc",
                               ".local/state/opencode/kv.json"],
    "goose": [".local/share/goose/sessions/sessions.db", ".config/goose/config.yaml", ".config/goose/secrets.yaml",
              ".local/state/goose/logs/x"],
    "hermes": [".hermes/sessions/s.json", ".hermes/memories/MEMORY.md", ".hermes/config.yaml", ".hermes/auth.json",
               ".hermes/state.db"],
    "letta": [".letta/lc-local-backend/agents.db", ".letta/settings.json", ".letta/AGENTS.md"],
    "nanobot": [".nanobot/sessions/s.jsonl", ".nanobot/workspace/memory/MEMORY.md", ".nanobot/config.json"],
    "openhands": [".openhands/conversations/c/events.jsonl", ".openhands/settings.json", ".openhands/file_store/x.db"],
    "pi": [".pi/agent/sessions/p/s.jsonl", ".pi/agent/settings.json", ".pi/agent/auth.json"],
    "qwen": [".qwen/projects/p/chats/c.jsonl", ".qwen/settings.json", ".qwen/tmp/h/logs.json",
             ".qwen/oauth_creds.json"],
    "dsh": [".dsh/sessions/s.jsonl", ".dsh/.credentials.yaml", ".dsh/AGENTS.md", ".dsh/profiles/p.yaml"],
    "the shell and the tools": [".bashrc", ".bash_history", ".gitconfig", ".ssh/id_ed25519", ".config/gh/hosts.yml",
                                ".cargo/config.toml", ".cargo/credentials.toml", ".npmrc", ".cache/huggingface/token"],
}


@pytest.mark.parametrize("agent", sorted(AGENT_STATE))
def test_every_agents_conversations_memory_settings_and_login_are_precious(agent):
    for path in AGENT_STATE[agent]:
        assert sc.precious(path), path
        assert sc.classify(path)["class"] == "precious", path
        assert sc.regenerable(path) is None, path  # (every tier, build output by name included)


def test_a_start_ended_by_stop_keeps_its_caches_for_gc_because_the_stop_holds_the_lock(host, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(host.home / ".local/state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(host.home / ".config"))
    home = kept_session(host, "stopped-by-stop", 1)
    sessions = st.module("sessions")
    with sessions.session_lock("stopped-by-stop"):  # sandbox-ai stop: holds it while its supervisor ends
        assert st.prune_at_end("stopped-by-stop", "run-1") == [] and len(cached(home)) == 3
    assert host.run("gc", "--no-compact").returncode == 0 and cached(home) == []  # plain gc does it then


def test_the_test_tools_browsers_are_never_dropped_by_an_automatic_cleanup():
    """Review 2 of 0.2.73: Playwright, Puppeteer, Cypress, Electron and Selenium stop with an error instead of fetching
    their browsers again (and a sandbox needs their hosts allowed): a toolchain, taken only on request."""
    for path in (".cache/ms-playwright/chromium-1/chrome", ".cache/puppeteer/chrome", ".cache/Cypress/13",
                 ".cache/electron/x", ".cache/selenium/chrome"):
        assert sc.regenerable(path, sc.DEFAULT_TIERS) is None, path
        assert "toolchain" in (sc.regenerable(path) or ""), path
def test_a_session_being_copied_keeps_its_caches_until_the_copy_ends(host, monkeypatch):
    """Review 5 of 0.2.73: gc --pack and the compaction leave a session whose transfer lock is held alone; what empties
    its caches (plain gc, gc --caches, a start's end) must too - a copy with --include-caches reads them."""
    monkeypatch.setenv("XDG_STATE_HOME", str(host.home / ".local/state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(host.home / ".config"))
    home = kept_session(host, "copied-one", 40)
    ending = kept_session(host, "ending-one", 1)
    guard = st.module("sessions").session_state().module("transfer_guard")
    with guard.transfer_lock(home.parent, "copy to ct1"), guard.transfer_lock(ending.parent, "move to ct1"):
        assert host.run("gc", "--no-compact").returncode == 0
        assert host.run("gc", "--only", "--caches", "--yes").returncode == 0
        assert len(cached(home)) == 3
        assert st.prune_at_end("ending-one", "run-1") == [] and len(cached(ending)) == 3
    assert host.run("gc", "--only", "--caches", "--yes").returncode == 0
    assert cached(home) == [] and cached(ending) == []
    after = kept_session(host, "after-one", 1)
    assert st.prune_at_end("after-one", "run-1") != [] and cached(after) == []


def test_a_session_being_copied_keeps_its_transcripts_uncompacted_until_the_copy_ends(host):
    """Release notes 0.2.73 (d1d6ffeb1): "`gc --pack`, the compaction of transcripts, a cache clean-up and a delete
    leave a session being copied alone" - a copy reads the transcripts as they are; the compaction packed old ones
    to .gz under it."""
    home = kept_session(host, "copied-three", 40)
    old, newest = home / ".claude/projects/zz/old.jsonl", home / ".claude/projects/zz/new.jsonl"
    old.parent.mkdir(parents=True)
    text = "".join(json.dumps({"type": "user", "message": {"role": "user", "content": f"message {i} " + "word " * 40}})
                   + "\n" for i in range(300))
    for path, age in ((old, 60), (newest, 1)):
        path.write_text(text)
        os.utime(path, (time.time() - age * 86400,) * 2)
    guard = st.module("sessions").session_state().module("transfer_guard")
    command = ("gc", "--only", "--compact-transcripts", "30", "--home", "copied-three", "--yes")
    with guard.transfer_lock(home.parent, "copy to ct1"):
        assert host.run(*command).returncode == 0
        assert old.exists() and not old.with_name("old.jsonl.gz").exists(), "left alone while it is copied"
    done = host.run(*command)
    assert done.returncode == 0, done.stderr
    assert not old.exists() and old.with_name("old.jsonl.gz").exists(), "compacted when no copy runs"


def test_a_session_being_copied_keeps_its_build_output_and_toolchains_too(host):
    home = kept_session(host, "copied-two", 40)
    guard = st.module("sessions").session_state().module("transfer_guard")
    with guard.transfer_lock(home.parent, "copy to ct1"):
        done = host.run("gc", "--only", "--build-output", "--toolchains", "--yes")
        assert done.returncode == 0, done.stderr
        assert (home / "work/app/node_modules/x/index.js").exists() and (home / ".local/share/uv").exists()
    again = host.run("gc", "--only", "--build-output", "--toolchains", "--yes")
    assert again.returncode == 0, again.stderr
    assert not (home / "work/app/node_modules").exists() and not (home / ".local/share/uv").exists()

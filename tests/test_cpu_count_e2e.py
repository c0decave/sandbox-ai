"""End to end (user 2026-12-31: the CPU limit as a CPU count for the agent's tools): the real ./sandbox-ai starts a
run (Podman faked; a remote engine, whose limits are enforced there, so the test does not depend on this machine's
systemd user session). Its agent's environment (the session's config.json, what the supervisor gives the agent
under Podman and Bubblewrap alike) says the count - --cpus 1.5: 2 -, a MAKEFLAGS of yours (--env) wins, and the
shells' file is there, read by every new shell's env.sh. Then `limits --cpus` while it runs: the shells' file
follows and the output says that running processes keep their count."""
import json

from live_fakes import Host
import test_limits_leaf_092 as leaf

ENGINE = ["--podman-url", "unix:///run/podman/podman.sock"]


def started(tmp_path, *options, env=None):
    host = Host(tmp_path / "host")
    host.add_image("localhost/claude-sandbox:latest")
    kept = tmp_path / "kept"
    done = host.run("claude", "--no-tmux", *ENGINE, *options,
                    env={"FAKE_PODMAN_RUN": "0:0", "FAKE_PODMAN_KEEP": str(kept), **(env or {})})
    assert done.returncode == 0, done.stderr
    session = kept / "session"
    return json.loads((session / "config.json").read_text())["env"], session


def test_a_start_with_cpus_1_5_tells_its_tools_2(tmp_path):
    env, session = started(tmp_path, "--cpus", "1.5")
    for name in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_MAX_THREADS", "GOMAXPROCS",
                 "CARGO_BUILD_JOBS", "CMAKE_BUILD_PARALLEL_LEVEL", "UV_CONCURRENT_BUILDS", "PYTHON_CPU_COUNT"):
        assert env[name] == "2", name
    assert env["MAKEFLAGS"] == "-j2" and env["SANDBOX_AI_CPUS"] == "1.5"
    assert env["JAVA_TOOL_OPTIONS"] == "-XX:ActiveProcessorCount=2"
    assert "'1.5'" in (session / "cpus.sh").read_text()
    assert ". /sandbox/session/cpus.sh" in (session / "toolchains" / "env.sh").read_text()


def test_your_makeflags_wins(tmp_path):
    env, session = started(tmp_path, "--cpus", "4", "--env", "MAKEFLAGS", env={"MAKEFLAGS": "-k"})
    assert env["MAKEFLAGS"] == "-k" and env["OMP_NUM_THREADS"] == "4"
    assert json.loads((session / "cpus-own.json").read_text()) == {"own": ["MAKEFLAGS"]}
    assert "MAKEFLAGS" not in (session / "cpus.sh").read_text()


def test_cpus_none_tells_nothing(tmp_path):
    env, session = started(tmp_path, "--cpus", "none")
    assert not {"OMP_NUM_THREADS", "MAKEFLAGS", "SANDBOX_AI_CPUS", "JAVA_TOOL_OPTIONS"} & set(env)
    assert not (session / "cpus.sh").exists()


def test_limits_cpus_while_it_runs_reaches_new_shells(tmp_path, monkeypatch):
    d = leaf.d
    monkeypatch.setattr(d.shutil, "which", lambda name: "/usr/bin/" + name)
    root, session = tmp_path / "cg", tmp_path / "session"
    session.mkdir()
    d.module("cpu_count").write_start(session, "2", {"MAKEFLAGS": ""})
    lines = []
    record = {"run": "web", "session_dir": str(session)}
    assert d.set_limits(record, cpus="3", out=lines.append, finder=leaf.tree(root), runner=leaf.systemd(root),
                        cgroup_root=root) == "systemd"
    text = (session / "cpus.sh").read_text()
    assert "'3'" in text and "MAKEFLAGS" not in text  # (yours at the start: left alone)
    assert lines[-1] == "new shells: 3 CPUs; running processes keep their count"
    d.set_limits(record, cpus="none", out=lines.append, finder=leaf.tree(root), runner=leaf.systemd(root),
                 cgroup_root=root)
    assert lines[-1] == "new shells: no CPU count; running processes keep their count"
    assert "unset OMP_NUM_THREADS" in (session / "cpus.sh").read_text()
    # memory alone: the shells' file stays as it is, nothing said of CPUs
    before = (session / "cpus.sh").read_text()
    d.set_limits(record, memory="16g", out=lines.append, finder=leaf.tree(root), runner=leaf.systemd(root),
                 cgroup_root=root)
    assert (session / "cpus.sh").read_text() == before and "new shells" not in lines[-1]
    # an old run's record without a session directory: nothing written, nothing said
    said = []
    d.share_cpus({"run": "old"}, "2", said.append)
    d.share_cpus({"run": "old", "session_dir": str(tmp_path / "gone")}, "2", said.append)
    assert said == []

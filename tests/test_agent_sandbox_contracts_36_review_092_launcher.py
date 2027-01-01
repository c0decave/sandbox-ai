"""Happy/sad/edge contracts of the launcher functions of review 0.2.92 launcher r1, r2 and r3: one --mount (one --copy)
per destination, the later one winning (later_mounts_win, later_copies_win); r3: the sandbox's own OOM count
(record_oom_kills, sandbox_oom_kills, oom_at_end), Ctrl+C (interrupted_by, remove_lookup), the engine's CPUs
(podman_info_cpus)."""
import signal
import subprocess
import types

from test_agent_sandbox_contracts import rt, s, scenario  # noqa: F401


def test_later_mounts_win(scenario):
    if scenario == "happy":  # the command line's (after the preset's) wins, at its own place
        assert s.later_mounts_win(["/a:/mnt/x:ro", "/b:/mnt/y:ro", "/c:/mnt/x:rw"]) == ["/b:/mnt/y:ro", "/c:/mnt/x:rw"]
    elif scenario == "sad":  # what does not parse stays as it is, for parse_mount's refusal
        assert s.later_mounts_win(["nothing", "nothing", "/a:mnt:ro"]) == ["nothing", "nothing", "/a:mnt:ro"]
    else:  # none, and a remote source with colons of its own: DEST is the second last field
        assert s.later_mounts_win([]) == [] and s.later_mounts_win(None) == []
        assert s.later_mounts_win(["sshfs://u@nas:22/d:/mnt/x:ro", "/a:/mnt/x:rw"]) == ["/a:/mnt/x:rw"]


def test_later_copies_win(scenario):  # (review 0.2.92 launcher r2, G4)
    if scenario == "happy":  # the later one of one file of the HOME wins, at its own place; ./.npmrc is .npmrc
        assert s.later_copies_win(["/a:.npmrc", "/b:.pypirc", "/c:./.npmrc"]) == ["/b:.pypirc", "/c:./.npmrc"]
    elif scenario == "sad":  # what has no colon stays as it is, for validate's refusal
        assert s.later_copies_win(["nothing", "nothing", "/a:.x"]) == ["nothing", "nothing", "/a:.x"]
    else:  # none, and a source with colons of its own: DEST is after the last one
        assert s.later_copies_win([]) == [] and s.later_copies_win(None) == []
        assert s.later_copies_win(["/x:y/f:.f", "/g:.f"]) == ["/g:.f"]


def test_record_oom_kills(scenario, tmp_path):  # (review 0.2.92 launcher r3, H1)
    control, cgroup = tmp_path / "control", tmp_path / "cg"
    control.mkdir()
    cgroup.mkdir()
    if scenario == "happy":  # kills counted: written for the launcher
        (cgroup / "memory.events").write_text("oom 2\noom_kill 3\n")
        assert rt.record_oom_kills(cgroup, control) == 3 and (control / rt.OOM_FILE).read_text() == "3\n"
    elif scenario == "sad":  # a link planted at the file is never followed; no cgroup: 0
        (cgroup / "memory.events").write_text("oom_kill 1\n")
        (control / rt.OOM_FILE).symlink_to(tmp_path / "elsewhere")
        assert rt.record_oom_kills(cgroup, control) == 1 and not (tmp_path / "elsewhere").exists()
        assert rt.record_oom_kills(tmp_path / "none", control) == 0
    else:  # none counted, or a value that is no number: nothing written
        (cgroup / "memory.events").write_text("oom_kill 0\n")
        assert rt.record_oom_kills(cgroup, control) == 0
        (cgroup / "memory.events").write_text("oom_kill x\n")
        assert rt.record_oom_kills(cgroup, control) == 0 and not (control / rt.OOM_FILE).exists()


def test_sandbox_oom_kills(scenario, tmp_path):
    control = tmp_path / "control"
    control.mkdir()
    if scenario == "happy":
        (control / rt.OOM_FILE).write_text("2\n")
        assert s.sandbox_oom_kills(control) == 2
    elif scenario == "sad":  # a link, a folder, no number: 0
        (tmp_path / "elsewhere").write_text("5")
        (control / rt.OOM_FILE).symlink_to(tmp_path / "elsewhere")
        assert s.sandbox_oom_kills(control) == 0
        (control / rt.OOM_FILE).unlink()
        (control / rt.OOM_FILE).mkdir()
        assert s.sandbox_oom_kills(control) == 0
    else:  # no control directory, no file
        assert s.sandbox_oom_kills(None) == 0 and s.sandbox_oom_kills(control) == 0


def test_oom_at_end(scenario, tmp_path):
    control = tmp_path / "control"
    control.mkdir()
    a = types.SimpleNamespace(control_dir=str(control), memory="64m")
    if scenario == "happy":  # no watch (macOS): the sandbox's count, said with the limit
        (control / rt.OOM_FILE).write_text("2\n")
        count, line = s.oom_at_end(a, None)
        assert count == 2 and "2 processes" in line and "--memory 64m" in line
    elif scenario == "sad":  # the watch said them already: not again
        (control / rt.OOM_FILE).write_text("2\n")
        assert s.oom_at_end(a, types.SimpleNamespace(oom_counted=2)) == (2, None)
    else:  # none counted anywhere; --memory none: no limit named
        assert s.oom_at_end(a, None) == (0, None)
        (control / rt.OOM_FILE).write_text("1\n")
        count, line = s.oom_at_end(types.SimpleNamespace(control_dir=str(control), memory="none"), None)
        assert count == 1 and "--memory" not in line.split(":")[0]


def test_interrupted_by(scenario):
    if scenario == "happy":
        assert s.interrupted_by(KeyboardInterrupt()) == signal.SIGINT
    elif scenario == "sad":
        assert s.interrupted_by(ValueError("refused")) is None and s.interrupted_by(SystemExit(1)) is None
    else:
        assert s.interrupted_by(None) is None


def test_remove_lookup(scenario, monkeypatch):
    calls = []

    def answer(*results):
        results = list(results)

        def run(command, **kwargs):
            calls.append(command)
            result = results.pop(0) if results else results_last[0]
            if isinstance(result, BaseException):
                raise result
            return types.SimpleNamespace(returncode=result[0], stdout=result[1], stderr=result[2])
        results_last = [results[-1]]
        monkeypatch.setattr(s.subprocess, "run", run)
    a = types.SimpleNamespace(podman_url=None)
    if scenario == "happy":  # removed at once
        answer((0, "sandbox-ai-lookup-1-ab\n", ""))
        assert s.remove_lookup(a, "sandbox-ai-lookup-1-ab", pause=0) is True
        assert calls == [["podman", "rm", "--force", "sandbox-ai-lookup-1-ab"]]
    elif scenario == "sad":  # Podman fails otherwise, or cannot be run: False, never raised
        answer((125, "", "Error: the store is locked"))
        assert s.remove_lookup(a, "n", pause=0) is False and len(calls) == 1
        answer(OSError("no podman"))
        assert s.remove_lookup(a, "n", pause=0) is False
    else:  # a remote engine makes it a moment later: asked again until it is there
        answer((0, "", ""), (1, "", "Error: no such container n"), (0, "n\n", ""))
        assert s.remove_lookup(a, "n", tries=3, pause=0) is True and len(calls) == 3


def test_podman_info_cpus(scenario, monkeypatch):
    def answer(status, out):
        monkeypatch.setattr(s.subprocess, "run", lambda command, **kwargs: types.SimpleNamespace(
            returncode=status, stdout=out, stderr=""))
    if scenario == "happy":
        answer(0, "4\n")
        assert s.podman_info_cpus(["podman"]) == 4
    elif scenario == "sad":  # Podman failed, or cannot be run
        answer(125, "")
        assert s.podman_info_cpus(["podman"]) is None

        def gone(*args, **kwargs):
            raise subprocess.TimeoutExpired("podman", 30)
        monkeypatch.setattr(s.subprocess, "run", gone)
        assert s.podman_info_cpus(["podman"]) is None
    else:  # no number, zero
        answer(0, "<no value>\n")
        assert s.podman_info_cpus(["podman"]) is None
        answer(0, "0\n")
        assert s.podman_info_cpus(["podman"]) is None

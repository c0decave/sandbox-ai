"""User report 2027-01-01: `sandbox-ai gc --images=old` on a full disk - every `podman image rm` failed with "no space
left on device" (Podman writes its image list anew for every removal, and there was no room even for that), gc said
so once per image (17 lines of the same error) and freed nothing: the way to make room was a dead end. Now the first
such failure stops the removals, gc frees first what needs no Podman (leftovers of Podman builds and pulls that ended,
old build archives, the download caches of stopped starts), tries the images once more, and says the full disk once."""
import importlib.util
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sandbox"))


def load(name):
    spec = importlib.util.spec_from_file_location(f"diskfull_{name}", ROOT / "sandbox" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sd = load("statedirs")
FULL = ("Error: write /home/alice/.local/share/containers/storage/overlay-images/.tmp-images.json2137572620: "
        "no space left on device")


def test_the_first_full_disk_stops_the_removals_the_rest_not_tried():
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        return subprocess.CompletedProcess(command, 125, "", FULL)
    removed, stayed = sd.remove_image_refs(["localhost/a:latest", "localhost/b:base", "c" * 12], run)
    assert removed == [] and len(calls) == 1  # (not once per image: every one fails the same way)
    assert list(stayed) == ["localhost/a:latest", "localhost/b:base", "c" * 12]
    assert all(sd.disk_full(why) for why in stayed.values())
    removed, stayed = sd.remove_images(["a" * 12, "b" * 12], run)
    assert removed == [] and len(calls) == 2 and all(sd.disk_full(why) for why in stayed.values())


def test_an_image_in_use_is_no_full_disk():
    assert not sd.disk_full("image is in use by a container") and sd.disk_full(FULL)
    assert sd.disk_full("Error: disk quota exceeded") and not sd.disk_full(None)


def old(path, hours=12):
    moment = time.time() - hours * 3600
    os.utime(path, (moment, moment))


def test_the_leftovers_of_podman_builds_and_pulls_that_ended(tmp_path):
    tmp = tmp_path / "var-tmp"
    (tmp / "buildah123456/layer").mkdir(parents=True)
    (tmp / "buildah123456/layer/blob").write_bytes(b"x" * 50000)
    (tmp / "container_images_storage987").write_bytes(b"y" * 20000)
    (tmp / "buildah777").mkdir()  # written a moment ago: a build may still run
    (tmp / "somebody-elses").mkdir()
    (tmp / "buildah555").symlink_to(tmp / "somebody-elses")
    for path in (tmp / "buildah123456", tmp / "container_images_storage987", tmp / "somebody-elses"):
        old(path)
    found = sd.podman_leftovers(roots=[tmp], busy=lambda: False)
    assert sorted(Path(item["path"]).name for item in found) == ["buildah123456", "container_images_storage987"]
    assert all(item["bytes"] > 0 for item in found)
    assert sd.podman_leftovers(roots=[tmp], busy=lambda: True) == []  # a build or pull runs now: none is a leftover
    gone = sd.remove_podman_leftovers(found)
    assert gone["bytes"] >= 70000 and len(gone["removed"]) == 2 and not gone["errors"]
    assert not (tmp / "buildah123456").exists() and (tmp / "buildah777").exists()
    assert (tmp / "somebody-elses").exists()


def test_podman_busy_sees_a_build_or_a_pull(tmp_path):
    proc = tmp_path / "proc"
    for pid, argv in (("10", ["bash"]), ("11", ["podman", "ps"]), ("12", ["/usr/bin/podman", "build", "-t", "x"])):
        (proc / pid).mkdir(parents=True)
        (proc / pid / "cmdline").write_bytes(b"\0".join(arg.encode() for arg in argv) + b"\0")
    assert sd.podman_busy(proc)
    (proc / "12/cmdline").write_bytes(b"podman\0image\0rm\0x\0")
    assert not sd.podman_busy(proc)
    (proc / "12/cmdline").write_bytes(b"buildah\0bud\0.\0")
    assert sd.podman_busy(proc)


def test_gc_makes_room_first_then_removes_the_images(monkeypatch):
    gc_module = load("starts")
    statedirs = load("statedirs")
    tries = []

    def remove_image_refs(refs):
        tries.append(list(refs))
        if len(tries) == 1:
            return [], {ref: FULL for ref in refs}
        return list(refs), {}
    made = []

    def make_room(result, dry_run):
        made.append(dry_run)
        return {"freed": 123456789, "items": [{"what": "podman leftovers", "bytes": 123456789}]}
    monkeypatch.setattr(statedirs, "remove_image_refs", remove_image_refs)
    monkeypatch.setattr(gc_module, "module", lambda name: statedirs if name == "statedirs" else None)
    monkeypatch.setattr(gc_module, "image_plan", lambda level: [{"id": "a" * 12, "names": ["localhost/a:latest"]},
                                                                 {"id": "b" * 12, "names": ["localhost/b:base"]}])
    monkeypatch.setattr(gc_module, "make_room_for_podman", make_room)
    result = {"images": [], "images_kept": {}}
    gc_module.collect_images(result, "old", False)
    assert tries == [["localhost/a:latest", "localhost/b:base"]] * 2 and made == [False]
    assert result["images"] == ["localhost/a:latest", "localhost/b:base"] and result["images_kept"] == {}
    assert result["disk_full"]["freed"] == 123456789 and result["disk_full"]["still_full"] is False


def test_gc_still_full_says_it_once():
    commands = load("starts")
    lines = []
    result = {"dry_run": False, "images": [], "image_plan": [],
              "images_kept": {f"localhost/x{n}:latest": FULL for n in range(17)},
              "disk_full": {"freed": 0, "items": [], "still_full": True, "where": "/home/alice/.local/share/containers",
                            "free": 0}}
    commands.show_disk_full(result, lines.append)
    text = "\n".join(lines)
    assert text.count("no space left") <= 1 and "17" in text and "full" in text.splitlines()[0]


def test_podman_room_makes_room_once_then_stops_trying():
    made = []
    room = sd.PodmanRoom(leftovers=lambda: [{"path": "/var/tmp/buildah1", "bytes": 5}],
                         remove=lambda found: made.append(found) or {"removed": ["/var/tmp/buildah1"], "bytes": 5})
    answers = iter([FULL, None])
    assert room.attempt(lambda: next(answers)) is None and room.freed == 5 and not room.full  # room made: done
    calls = []
    assert sd.disk_full(room.attempt(lambda: calls.append(1) or FULL)) and room.full and len(made) == 1
    assert room.attempt(lambda: calls.append(1) or None) == sd.NOT_TRIED and calls == [1]  # not tried any more


def test_uninstall_purge_on_a_full_disk_says_it_once(monkeypatch):
    u = load("uninstall")
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        return subprocess.CompletedProcess(command, 125, "", FULL)
    monkeypatch.setattr(sd, "podman_leftovers", lambda: [])
    monkeypatch.setattr(u, "module", lambda name: sd if name == "statedirs" else None)
    found = {"containers": [{"id": "c1", "name": "a"}, {"id": "c2", "name": "b"}], "pods": [{"name": "p"}],
             "images": [{"refs": [f"localhost/x{n}:latest" for n in range(17)]}], "volumes": [{"name": "v"}],
             "networks": []}
    stayed = u.remove_podman(found, run)
    assert len(calls) == 1 and len(stayed) == 21 and all(sd.disk_full(why) for why in stayed.values())


def test_gc_images_on_a_full_disk_end_to_end(tmp_path):
    """Through the real entry point: a Podman whose every `image rm` says "no space left on device" - gc tries once
    (not once per image), says the full disk once, first, and fails (the app and the web page then say the error,
    not "applied"); with --json the words on stderr."""
    import json
    bin_dir, calls = tmp_path / "bin", tmp_path / "calls"
    bin_dir.mkdir()
    rows = [{"Id": f"{n:x}" * 64, "Size": 1000, "Labels": {"sandbox-ai.agent": "claude"}} for n in range(1, 6)]
    rows = [{**row, "Id": row["Id"][:64]} for row in rows]
    (bin_dir / "podman").write_text(
        "#!/bin/sh\n"
        f"echo \"$*\" >> {calls}\n"
        "case \"$1 $2\" in\n"
        f"  'images --filter') echo '{json.dumps(rows)}' ;;\n"
        f"  'image rm') echo '{FULL}' >&2; exit 125 ;;\n"
        "  *) exit 0 ;;\n"
        "esac\n")
    (bin_dir / "podman").chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_dir}:/usr/bin:/bin", "XDG_STATE_HOME": str(tmp_path / "state"),
           "XDG_DATA_HOME": str(tmp_path / "data"), "XDG_CACHE_HOME": str(tmp_path / "cache"),
           "XDG_CONFIG_HOME": str(tmp_path / "config"), "XDG_RUNTIME_DIR": str(tmp_path / "runtime"),
           "TMPDIR": str(tmp_path / "tmp")}
    (tmp_path / "runtime").mkdir()
    (tmp_path / "tmp").mkdir()
    text = subprocess.run([str(ROOT / "sandbox-ai"), "gc", "--only", "--images"], capture_output=True,
                          text=True, env=env, timeout=120)
    assert text.returncode == 1, text.stdout + text.stderr
    assert text.stdout.splitlines()[0].startswith("error: the disk is full") and "5 image(s)" in text.stdout
    assert text.stdout.count("no space left") == 0 and "left alone" not in text.stdout
    assert [line for line in calls.read_text().splitlines() if line.startswith("image rm")].__len__() == 1
    as_json = subprocess.run([str(ROOT / "sandbox-ai"), "gc", "--only", "--images", "--json"],
                             capture_output=True, text=True, env=env, timeout=120)
    assert as_json.returncode == 1 and "the disk is full" in as_json.stderr
    assert json.loads(as_json.stdout)["disk_full"]["still_full"] is True


def test_plain_gc_and_the_storage_check_take_podman_leftovers(tmp_path):
    """The leftovers of Podman builds and pulls (often gigabytes in /var/tmp) are plain gc's, listed by --dry-run and
    counted by the storage check - not only made room with on a full disk."""
    import json
    tmp = tmp_path / "tmp"
    (tmp / "buildah4242/layer").mkdir(parents=True)
    (tmp / "buildah4242/layer/blob").write_bytes(b"z" * 300000)
    old(tmp / "buildah4242")
    (tmp_path / "runtime").mkdir()
    env = {**os.environ, "PATH": "/usr/bin:/bin", "XDG_STATE_HOME": str(tmp_path / "state"),
           "XDG_DATA_HOME": str(tmp_path / "data"), "XDG_CACHE_HOME": str(tmp_path / "cache"),
           "XDG_CONFIG_HOME": str(tmp_path / "config"), "XDG_RUNTIME_DIR": str(tmp_path / "runtime"),
           "TMPDIR": str(tmp)}

    def cli(*args):
        return subprocess.run([str(ROOT / "sandbox-ai"), *args], capture_output=True, text=True, env=env, timeout=120)
    usage = json.loads(cli("gc", "--usage", "--json").stdout)
    assert usage["would_free"]["podman_leftovers"]["count"] == 1
    dry = cli("gc", "--dry-run")
    assert "would remove 1 leftover(s) of Podman builds and pulls" in dry.stdout and (tmp / "buildah4242").exists()
    done = cli("gc")
    assert done.returncode == 0 and "removed 1 leftover(s) of Podman builds" in done.stdout, done.stdout + done.stderr
    assert not (tmp / "buildah4242").exists()


def fake_podman(tmp_path, pods=(), volumes=()):
    """A podman that lists the leftover PODS (ended) and service VOLUMES and answers every removal "no space left"."""
    import json
    bin_dir, calls = tmp_path / "bin", tmp_path / "calls"
    bin_dir.mkdir(exist_ok=True)
    pod_rows = [{"Name": name, "Status": "Exited", "InfraId": "", "Containers": [], "Labels": {}} for name in pods]
    (tmp_path / "volumes.json").write_text(json.dumps([{"Name": name, "Labels": label} for name, label in volumes]))
    (bin_dir / "podman").write_text(
        "#!/bin/sh\n"
        f"echo \"$*\" >> {calls}\n"
        "case \"$1 $2\" in\n"
        f"  'pod ps') echo '{json.dumps(pod_rows)}' ;;\n"
        f"  'volume ls') cat {tmp_path / 'volumes.json'} ;;\n"
        f"  'pod rm'|'volume rm'|'image rm'|'container rm'|'rm '*) echo '{FULL}' >&2; exit 125 ;;\n"
        "  'images '*|'ps '*) echo '[]' ;;\n"
        "  *) exit 0 ;;\n"
        "esac\n")
    (bin_dir / "podman").chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_dir}:/usr/bin:/bin", "XDG_STATE_HOME": str(tmp_path / "state"),
           "XDG_DATA_HOME": str(tmp_path / "data"), "XDG_CACHE_HOME": str(tmp_path / "cache"),
           "XDG_CONFIG_HOME": str(tmp_path / "config"), "XDG_RUNTIME_DIR": str(tmp_path / "runtime"),
           "TMPDIR": str(tmp_path / "tmp")}
    (tmp_path / "runtime").mkdir(exist_ok=True)
    (tmp_path / "tmp").mkdir(exist_ok=True)
    return env, calls


def test_plain_gc_on_a_full_disk_says_it_once_and_fails(tmp_path):
    """Plain gc (no --images) on a full disk: its leftover pods and data volumes - every `pod rm`/`volume rm` says "no
    space left" - were tried one by one, nothing said, exit 0 ("applied" in the app). Now: tried until the first full
    answer (room made once), the rest not tried, the full disk said once, first, exit 1."""
    import json
    pods = [f"agent-claude-{n:08x}" for n in range(1, 7)]
    env, calls = fake_podman(tmp_path, pods=pods)
    done = subprocess.run([str(ROOT / "sandbox-ai"), "gc"], capture_output=True, text=True, env=env, timeout=120)
    assert done.returncode == 1, done.stdout + done.stderr
    assert done.stdout.splitlines()[0].startswith("error: the disk is full"), done.stdout
    assert "6 pod(s)" in done.stdout.splitlines()[0] and done.stdout.count("the disk is full") == 1
    assert "nothing to remove" not in done.stdout
    removals = [line for line in calls.read_text().splitlines() if line.startswith("pod rm")]
    assert len(removals) <= 2, removals  # (once, and once more after room was made - never once per pod)
    as_json = subprocess.run([str(ROOT / "sandbox-ai"), "gc", "--json"], capture_output=True, text=True, env=env,
                             timeout=120)
    assert as_json.returncode == 1 and "the disk is full" in as_json.stderr
    assert json.loads(as_json.stdout)["disk_full"]["still_full"] is True


def test_service_volumes_on_a_full_disk_tried_once_said_once(monkeypatch, capsys):
    """sandbox-ai delete (and gc's expiry) removing a start's data volumes: one "error: ... no space left" per volume
    before; now the first full answer ends the removals and the full disk is said once."""
    import json
    services = load("services")
    calls = []
    rows = [{"Name": f"sandbox-ai-svc-k-{n}", "Labels": {services.VOLUME_LABEL: "k"}} for n in range(5)]

    def run(command, *args, **kwargs):
        calls.append(command)
        if "ls" in command:
            return subprocess.CompletedProcess(command, 0, json.dumps(rows), "")
        return subprocess.CompletedProcess(command, 125, "", FULL)
    monkeypatch.setattr(services, "run_podman", lambda command, run_, timeout=60: run(command))
    failed = []
    removed = services.forget_volumes("k", podman=["podman"], failed=failed)
    assert removed == [] and len(failed) == 5 and len([c for c in calls if "rm" in c]) == 1
    stayed = {}
    room = sd.PodmanRoom(leftovers=lambda: [], remove=lambda found: {"removed": [], "bytes": 0})
    rows[:] = [{"Name": f"sandbox-ai-svc-gone-{n}", "Labels": {services.VOLUME_LABEL: "gone",
                                                              services.STATE_LABEL: "s"}} for n in range(4)]
    calls.clear()
    assert services.leftover_volumes({"other"}, podman=["podman"], state="s", room=room, stayed=stayed) == []
    assert len([c for c in calls if "rm" in c]) == 1 and len(stayed) == 4 and room.full
    sessions = load("sessions")
    monkeypatch.setattr(sessions, "services_module", lambda: services)
    monkeypatch.setattr(sessions.shutil, "which", lambda name: "/usr/bin/podman")
    monkeypatch.setattr(services, "state_id", lambda root: "s")
    monkeypatch.setattr(sessions, "root", lambda: Path("/home/alice/.local/state/sandbox-ai/sessions"))
    monkeypatch.setattr(services, "images_module", lambda: type("I", (), {"podman": staticmethod(lambda: ["podman"])}))
    rows[:] = [{"Name": f"sandbox-ai-svc-k-{n}", "Labels": {services.VOLUME_LABEL: "k"}} for n in range(5)]
    left = sessions.forget_service_volumes("k")
    err = capsys.readouterr().err
    assert len(left) == 5 and err.count("the disk is full") == 1 and "no space left" not in err.split("full", 1)[1]


def test_the_storage_check_works_on_a_full_disk(tmp_path, monkeypatch):
    """`gc --check` (the app's Storage check, the way out every full-disk message names) wrote its growth history and
    its last check before it answered: on a full disk it failed with the words that name it as the fix - a dead end.
    Its bookkeeping now fails quietly: the plan of what can be freed is shown."""
    import errno
    for name in ("STATE", "DATA", "CACHE", "CONFIG", "RUNTIME"):
        (tmp_path / name).mkdir()
        monkeypatch.setenv(f"XDG_{name}_HOME" if name != "RUNTIME" else "XDG_RUNTIME_DIR", str(tmp_path / name))
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    starts = load("starts")
    storage = starts.module("storage")
    real_write_text = Path.write_text

    def full(self, *args, **kwargs):
        if str(self).startswith(str(tmp_path)):
            real_write_text(self, "")
            raise OSError(errno.ENOSPC, "No space left on device", str(self))
        return real_write_text(self, *args, **kwargs)
    monkeypatch.setattr(Path, "write_text", full)
    (tmp_path / "STATE/sandbox-ai").mkdir(parents=True, exist_ok=True)
    (tmp_path / "STATE/sandbox-ai" / storage.STATE).write_bytes(b'{"unsaid": [{"what": "an earlier rule"}]}')
    checked = starts.storage_check(dry_run=False)
    assert "plan" in checked and "total" in checked
    leftovers = [path for path in tmp_path.rglob(".*.tmp")]
    assert leftovers == []  # (no half-written temporary file left to fill the disk further)


def test_log_compaction_on_a_full_disk_still_drops_what_frees(tmp_path, monkeypatch):
    """gc's log compaction stopped at the first compression the disk could not take: the per-folder caps (old parts
    dropped: room made) of every later folder were skipped - the freeing steps that need no room."""
    import errno
    for name in ("a", "b", "c"):
        (tmp_path / name).mkdir()
        log = tmp_path / name / f"connections-20261201-101010-run{name}.jsonl"
        log.write_text("x" * 1000)
        old(log, 48)

    def compress(path, level=None):
        raise OSError(errno.ENOSPC, "No space left on device", str(path))
    monkeypatch.setattr(sd, "compress", compress)
    capped = []
    result = sd.compact(tmp_path, caps=lambda folder: capped.append(Path(folder).name) or [])
    assert capped == ["a", "b", "c"], result
    assert len(result["errors"]) == 1  # (the full disk once: the later compressions not tried)


def test_images_remove_on_a_full_disk_removes_the_image_first(monkeypatch):
    """`sandbox-ai images remove MYIMAGE` wrote its registry before it removed the image: on a full disk that write
    failed and nothing was freed. Now the image goes, then the registry is written again (now there is room)."""
    import contextlib
    import errno
    services = load("services")
    registry = {"mine": {"image": "localhost/mine:latest"}}
    writes, calls = [], []

    def write_registry(found):
        writes.append(dict(found))
        if len(writes) == 1:
            raise OSError(errno.ENOSPC, "No space left on device", "/home/alice/.config/sandbox-ai/images.json")
        registry.clear()
        registry.update(found)
    monkeypatch.setattr(services, "read_registry", lambda: dict(registry))
    monkeypatch.setattr(services, "write_registry", write_registry)
    monkeypatch.setattr(services, "registry_lock", contextlib.nullcontext)
    monkeypatch.setattr(services, "users_of", lambda name: [])

    class Images:
        @staticmethod
        def podman():
            return ["podman"]

        @staticmethod
        def remember(*args, **kwargs):
            raise OSError(errno.ENOSPC, "No space left on device", "/home/alice/.local/state/x")
    monkeypatch.setattr(services, "images_module", lambda: Images)
    monkeypatch.setattr(services, "run_podman", lambda command, run, timeout=60: calls.append(command) or
                        subprocess.CompletedProcess(command, 0, "", ""))
    assert services.remove("mine") == []
    assert calls == [["podman", "image", "rm", "localhost/mine:latest"]] and registry == {}


def test_stop_all_on_a_full_disk_says_it_once(monkeypatch, capsys):
    """`stop --all` with every pod refused on a full disk: the whole "the disk is full ... What fixes it" block once
    per start. Now once, and a short line for each other start."""
    starts = load("starts")
    block = ("x: the disk is full - Podman cannot write its state, so its pod agent-x cannot be stopped (" + FULL +
             ")\nWhat fixes it (copy these lines), then run it again:\n  sandbox-ai gc")
    fake = type("Keep", (), {"at_stop": staticmethod(lambda name, decision=None, out=None, **k: None)})
    monkeypatch.setattr(starts, "keep_module", lambda: fake)
    monkeypatch.setattr(starts, "entries", lambda *a, **k: [{"name": n, "kind": "session", "state": "orphaned"}
                                                             for n in ("a", "b", "c", "d")])

    def act(command, name, out, **k):
        raise ValueError(block)
    monkeypatch.setattr(starts, "act", act)
    assert starts.stop_all(lambda line: None, yes=True, inside=False, keep=False) == 1
    err = capsys.readouterr().err
    assert err.count("What fixes it") == 1 and err.count("not stopped - the disk is full") == 3, err


def test_a_kill_switch_for_an_orphan_on_a_full_disk_names_the_disk_not_a_podman_line(monkeypatch):
    """`net cut` of an orphaned run whose pod Podman could not stop on a full disk said "end it now: podman pod rm
    --force POD" - a line that fails the same way. Now the full disk, with the fix the app and the web run."""
    import pytest
    net = load("net")
    liveness = load("liveness")
    fake = type("Live", (), {"pod_of": staticmethod(lambda record: "agent-x"), "disk_full": staticmethod(
        liveness.disk_full), "stop_refused": staticmethod(liveness.stop_refused),
        "stop_pod": staticmethod(lambda pod, url, wait: (False, FULL))})
    monkeypatch.setattr(net, "liveness", lambda: fake)
    with pytest.raises(ValueError) as refused:
        net.cut_orphan({"run": "claude-1", "orphan": {"name": "q1"}}, "all")
    text = str(refused.value)
    assert "the disk is full" in text and "podman pod rm" not in text and "sandbox-ai gc" in text


def test_ssh_that_failed_on_a_full_disk_is_no_key_or_reachability_problem():
    """ssh ending with 255 because it could not write its connection socket (a full XDG_RUNTIME_DIR): the words said
    "is the key in authorized_keys, is it reachable?" - the wrong cause, the wrong fix."""
    hosts = load("hosts")
    problem, text = hosts.ssh_failure("ct1", 255, "", "unix_listener: cannot bind to path "
                                      "/run/user/1000/sandbox-ai/ssh/ct1.sock: No space left on device\n")
    assert problem is None and "the disk ssh writes to is full" in text and hosts.SSH_HINT not in text
    assert hosts.SSH_HINT in hosts.ssh_failure("ct1", 255, "", "ssh: connect to host x port 22: No route\n")[1]


def test_what_was_released_is_never_said_kept_when_its_file_did_not_fit(monkeypatch):
    """A stop said "N items released for this run kept with the session" when their file could not be written."""
    keep = load("keep")
    lines = []
    monkeypatch.setattr(keep, "released_lock", lambda key: __import__("contextlib").nullcontext())
    monkeypatch.setattr(keep, "not_applied", lambda record: set())
    monkeypatch.setattr(keep, "carried_over", lambda entry, record, data: [{"id": "a", "source": "net"}])
    monkeypatch.setattr(keep, "write_released", lambda key, items, run=None: False)
    assert keep.remember_for_resume({"id": "q1", "directory": "/x", "name": "q1"}, {"run": "r"}, {},
                                    out=lines.append) == []
    assert lines and "could not be kept" in lines[0] and "kept with the session:" not in lines[0]


def test_gcs_expiry_notice_leaves_no_temporary_file_on_a_full_disk(tmp_path, monkeypatch):
    import json
    starts = load("starts")

    def full(obj, stream):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(starts.json, "dump", full)
    assert starts.write_notice(tmp_path / "expiry.json", {"said": "x"}) is False
    monkeypatch.undo()
    assert list(tmp_path.iterdir()) == [] and json.loads("{}") == {}


def test_launchlogs_states_never_renamed_half_written(tmp_path, monkeypatch):
    """launcher.states.json written on a full disk: a short os.write was renamed into place (damaged), a failed one
    left a .new file per polling process."""
    launchlog = load("launchlog")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    real = os.write

    def short(fd, data):
        if len(data) > 4:
            return real(fd, data[:4])
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(launchlog.os, "write", short)
    try:
        launchlog.changed(("x", 1), "a" * 50, "test", None)
    except OSError:
        pass
    monkeypatch.undo()
    leftovers = [path for path in tmp_path.rglob("*.new")]
    assert leftovers == [], leftovers
    states = [path for path in tmp_path.rglob("launcher.states.json")]
    for path in states:
        import json
        json.loads(path.read_text() or "{}")  # (never a half-written one in place)


def test_mcp_servers_nobody_uses_on_a_full_disk_said_once(monkeypatch):
    """gc and a run's end stop the MCP servers nobody uses: on a full disk each stop failed the same way, each said
    with "sandbox-ai mcp stop NAME" to type. The first says it, the rest are not tried, one line for them."""
    mcp = load("mcp")
    lines, tried = [], []
    monkeypatch.setattr(mcp, "unused_instances", lambda ending, reached, runs: [
        {"instance": f"web-{n}", "why": "nobody"} for n in range(4)])
    monkeypatch.setattr(mcp, "server_lock", lambda instance: __import__("contextlib").nullcontext())
    monkeypatch.setattr(mcp, "unused_reason", lambda *a: "nobody")
    monkeypatch.setattr(mcp, "live_registry", lambda: {})

    def stop_locked(instance, timeout, quiet=False):
        tried.append(instance)
        raise ValueError(f"{instance}: the disk is full - Podman cannot write its state ({FULL})")
    monkeypatch.setattr(mcp, "stop_locked", stop_locked)
    done = mcp.stop_unused(out=lines.append)
    assert tried == ["web-0"] and len(done) == 4 and not any(item["stopped"] for item in done)
    assert len(lines) == 2 and "3 more" in lines[1] and "mcp stop" not in "".join(lines)


def test_a_session_command_ending_on_a_full_disk_says_which_file_system_and_the_fix(tmp_path):
    """`sandbox-ai session ...` (sessions.py as __main__) that raised ENOSPC: not "[Errno 28] No space left on
    device: PATH" but what could not be written, that a file system sandbox-ai writes is full, and gc --check."""
    sessions = str(ROOT / "sandbox" / "sessions.py")
    script = tmp_path / "run.py"
    script.write_text(
        "import errno, sys\n"
        "def full(argv):\n"
        "    raise OSError(errno.ENOSPC, 'No space left on device', '/home/alice/.local/state/sandbox-ai/x.json')\n"
        f"code = open({sessions!r}).read().replace('sys.exit(cli(sys.argv[1:]))', 'sys.exit(full(sys.argv[1:]))')\n"
        f"exec(compile(code, {sessions!r}, 'exec'), {{'__name__': '__main__', '__file__': {sessions!r}, 'full': full}})\n")
    done = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, timeout=60,
                          env={**os.environ, "HOME": str(tmp_path), "XDG_STATE_HOME": str(tmp_path / "state")})
    assert done.returncode == 1, done
    assert "Errno 28" not in done.stderr and "a file system sandbox-ai writes is full" in done.stderr, done.stderr
    assert "gc --check" in done.stderr and done.stderr.count("\n") == 1, done.stderr

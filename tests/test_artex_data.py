"""ARTEX's data (its findings, a Podman volume of the session) is never lost and never leaks into another engagement -
review of ARTEX, round 1 (0.2.84): a delete whose listing of ARTEX's volumes fails keeps them (it stopped with an
empty list and removed every labelled volume, ARTEX's too, also with --artex-data keep and at gc's expiry); a volume
without a record is never taken over by a new session (new_key avoids its key; the start checks its labels: state,
key and the session that made it); a removal that fails is said and recorded as kept; another installation's volumes
(their state label) are never listed, removed or deleted by key; the service name artex is ARTEX's; the kept volumes
show their size; artex-kept.json is written under its lock and a failed write is said; a copy, move or duplicate
says that ARTEX's data stays here; the app and the web page ask whenever a session has ARTEX's volume.

Podman is replaced by recorded answers (FakeVolumes)."""
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


m = load("sandbox_sessions_artex_data_test", "sandbox/sessions.py")
sv = load("sandbox_services_artex_data_test", "sandbox/services.py")
sv._images = SimpleNamespace(podman=lambda podman_url=None: ["podman"], RESERVED=())


class FakeVolumes:
    """Podman's volumes: rows {"Name", "Labels", "Mountpoint"}; LS_FAILS: `volume ls` times out ("timeout"; "once":
    only the first time) or exits 125 ("error"); RM_FAILS: names whose `volume rm` is refused. CALLS: every argv."""

    def __init__(self, *rows, ls_fails=None, rm_fails=()):
        self.rows, self.ls_fails, self.rm_fails, self.calls = [dict(row) for row in rows], ls_fails, set(rm_fails), []

    def names(self):
        return [row["Name"] for row in self.rows]

    def __call__(self, argv, run=None, timeout=None, **kwargs):
        self.calls.append(list(argv))
        words = argv[argv.index("volume"):] if "volume" in argv else argv[1:]
        if words[:2] == ["volume", "ls"]:
            if self.ls_fails == "once":  # (a timeout, then an answer: the delete's next listing works)
                self.ls_fails = None
                raise subprocess.TimeoutExpired(argv, timeout)
            if self.ls_fails == "timeout":
                raise subprocess.TimeoutExpired(argv, timeout)
            if self.ls_fails == "error":
                return subprocess.CompletedProcess(argv, 125, "", "Error: database is locked")
            rows = self.rows
            for index, word in enumerate(words):
                if word == "--filter" and words[index + 1].startswith("label="):
                    key, _, value = words[index + 1][len("label="):].partition("=")
                    rows = [row for row in rows if key in (row.get("Labels") or {})
                            and (not value or row["Labels"][key] == value)]
            if "--quiet" in words:
                return subprocess.CompletedProcess(argv, 0, "".join(row["Name"] + "\n" for row in rows), "")
            return subprocess.CompletedProcess(argv, 0, json.dumps(
                [{"Name": row["Name"], "Labels": row.get("Labels")} for row in rows]), "")
        if words[:2] == ["volume", "rm"]:
            if words[-1] in self.rm_fails:
                return subprocess.CompletedProcess(argv, 2, "", f"Error: volume {words[-1]} is being used")
            self.rows = [row for row in self.rows if row["Name"] != words[-1]]
            return subprocess.CompletedProcess(argv, 0, "", "")
        if words[:2] == ["volume", "exists"]:
            return subprocess.CompletedProcess(argv, 0 if words[-1] in self.names() else 1, "", "")
        if words[:2] == ["volume", "inspect"]:
            wanted = [word for word in words[2:] if not word.startswith("-") and word != "json"]
            rows = [row for row in self.rows if row["Name"] in wanted]
            if not rows:
                return subprocess.CompletedProcess(argv, 125, "", "Error: no such volume")
            return subprocess.CompletedProcess(argv, 0, json.dumps(rows), "")
        if words[:2] == ["volume", "create"]:
            labels = dict(words[i + 1].split("=", 1) for i, word in enumerate(words) if word == "--label")
            self.rows.append({"Name": words[-1], "Labels": labels})
            return subprocess.CompletedProcess(argv, 0, words[-1] + "\n", "")
        return subprocess.CompletedProcess(argv, 0, "", "")


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(m, "PROC", tmp_path / "proc")
    (tmp_path / "proc").mkdir()
    monkeypatch.setattr(m.sys.stdin, "isatty", lambda: False)
    monkeypatch.setattr(m, "_artex_keys", None, raising=False)

    def missing(*args, **kwargs):  # (no pod of a session runs: only the volumes are Podman's here)
        raise FileNotFoundError("podman")
    monkeypatch.setattr(m.liveness(), "RUNNER", missing)
    m.liveness()._cache.clear()


@pytest.fixture
def podman(monkeypatch):
    """Podman's volumes as FakeVolumes says, for the sessions module (its services module) and services itself."""
    fake = FakeVolumes()
    real_which = shutil.which
    monkeypatch.setattr(shutil, "which", lambda name, *a, **k: "/usr/bin/podman" if name == "podman"
                        else real_which(name, *a, **k))
    monkeypatch.setattr(sv, "run_podman", fake)
    monkeypatch.setattr(m, "services_module", lambda: sv)
    return fake


def state():
    return sv.state_id(m.root())


def labels(key, owner=None, of_state=None):
    return {sv.VOLUME_LABEL: key, sv.STATE_LABEL: of_state or state(), **({sv.OWNER_LABEL: owner} if owner else {})}


def stopped_session(key, **fields):
    directory = m.session_dir(key)
    for path in (directory, directory / "home", directory / "tmux"):
        path.mkdir(parents=True, exist_ok=True)
    data = {"agent": "codex", "options": ["--artex"], "agent_args": [], "backend": "podman", "workspace": "/srv/w",
            "cwd": "/", "created": "2026-12-18T10:00:00Z", "pod": f"agent-session-{key}", "ready": True, **fields}
    m.save(key, data)
    return data


ARTEX = "sandbox-ai-svc-lab_artex-0"
DB = "sandbox-ai-svc-lab_db-0"


# -- 1 (blocker): a delete whose listing of ARTEX's data fails keeps it --

@pytest.mark.parametrize("fails", ["timeout", "error", "once"])
@pytest.mark.parametrize("given", ["keep", None])
def test_a_delete_whose_artex_listing_fails_stops_and_keeps_everything(podman, fails, given, capsys):
    """The finding: artex_volumes_of returned [] when Podman did not answer (a timeout, a locked store), so the keep
    list was empty and forget_volumes removed every volume of the key - ARTEX's findings too, with --artex-data keep
    and at gc's expiry. Now the delete stops, says Podman did not answer, and nothing goes."""
    stopped_session("lab")
    podman.rows = [{"Name": ARTEX, "Labels": labels("lab")}, {"Name": DB, "Labels": labels("lab")}]
    podman.ls_fails = fails
    with pytest.raises(ValueError, match=r"^Podman did not answer.*not deleted"):
        m.delete("lab", yes=True, artex_data=given)
    assert podman.names() == [ARTEX, DB] and m.session_dir("lab").is_dir()
    assert not [argv for argv in podman.calls if "rm" in argv]


def test_forget_volumes_never_removes_artex_s_data_unless_named(podman):
    """Whatever a listing says (a keep list that came back empty): ARTEX's volume goes only when the delete names it."""
    podman.rows = [{"Name": ARTEX, "Labels": labels("lab")}, {"Name": DB, "Labels": labels("lab")}]
    assert sv.forget_volumes("lab", ["podman"], keep=(), state=state()) == [DB]
    assert podman.names() == [ARTEX]
    assert sv.forget_volumes("lab", ["podman"], delete=(ARTEX,), state=state()) == [ARTEX]
    assert podman.names() == []


def test_forget_volumes_by_name_when_the_listing_fails(podman):
    podman.rows = [{"Name": ARTEX, "Labels": labels("lab")}]
    podman.ls_fails = "timeout"
    assert sv.forget_volumes("lab", ["podman"], delete=(ARTEX,), state=state()) == [ARTEX]


def test_gc_s_expiry_with_a_failed_listing_keeps_artex_s_data(podman):
    """gc's expiry deletes with --artex-data keep: a listing that fails skips that start (said), never its findings."""
    stopped_session("lab")
    podman.rows = [{"Name": ARTEX, "Labels": labels("lab")}]
    podman.ls_fails = "error"
    with pytest.raises(ValueError, match="Podman did not answer"):
        m.delete("lab", yes=True, artex_data="keep")
    podman.ls_fails = None
    assert m.delete("lab", yes=True, artex_data="keep") == 0
    assert podman.names() == [ARTEX] and m.artex_kept()[ARTEX]["key"] == "lab"


# -- 2: a new session never opens an earlier engagement's ARTEX database --

def test_a_failed_removal_is_said_and_recorded_as_kept(podman, capsys):
    stopped_session("lab")
    podman.rows = [{"Name": ARTEX, "Labels": labels("lab")}, {"Name": DB, "Labels": labels("lab")}]
    podman.rm_fails = {ARTEX}
    assert m.delete("lab", yes=True, artex_data="delete") == 0
    said = capsys.readouterr().err
    assert f"error: the data volume {ARTEX} was not removed" in said and "is being used" in said
    assert m.artex_kept()[ARTEX]["key"] == "lab", "recorded: no new session gets its key"
    assert m.new_key("lab") != "lab"


def test_new_key_avoids_a_key_whose_artex_volume_has_no_record(podman):
    """Its removal failed silently before, its record was not written (a full disk), the session folder was removed
    by hand, another XDG_STATE_HOME made it: no record - the volume's name alone says the key is taken."""
    podman.rows = [{"Name": ARTEX, "Labels": labels("lab", of_state="f" * 16)}, {"Name": "sandbox-ai-svc-x_artex-0"}]
    assert m.artex_kept() == {}
    assert m.new_key("lab") not in ("lab",) and m.new_key("lab").startswith("lab-")
    assert m.new_key("x") != "x" and m.new_key("other") == "other"


def start_args(key, owner):
    stopped_session(key, volume_id=owner)
    return SimpleNamespace(keep_home=True, start_key=key, tmux_socket_dir=None, mcp_socket_dir=None, podman_url=None)


class L:
    """The launcher's few names artex_volume uses."""

    @staticmethod
    def podman_command(a, *words):
        return ["podman", *words]

    @staticmethod
    def load_sessions_module():
        return m


def run_with(fake):
    return lambda argv, **kwargs: fake(argv)


@pytest.mark.parametrize("found, why", [
    (("lab", None, None), "an earlier session of that name left it"),
    (("lab", "1" * 16, None), "an earlier session of that name left it"),
    (("lab", "0" * 16, "f" * 16), "another sandbox-ai state"),
    (None, "another sandbox-ai state"),
    (("other", "0" * 16, None), "made for the session key other")])
def test_a_start_never_takes_over_an_artex_volume_that_is_not_its_session_s(podman, found, why):
    a = start_args("lab", "0" * 16)
    podman.rows = [{"Name": ARTEX, "Labels": labels(*found) if found else {}}]
    with pytest.raises(ValueError, match="not this session's") as raised:
        sv.artex_volume(a, ARTEX, L, run_with(podman))
    assert why in str(raised.value) and "sandbox-ai artex data list" in str(raised.value)
    assert "podman volume export" in str(raised.value)
    assert not (m.session_dir("lab") / sv.ARTEX_MARK).exists()


def test_a_start_makes_its_artex_volume_with_its_owner_and_uses_it_again(podman):
    a = start_args("lab", "0" * 16)
    sv.artex_volume(a, ARTEX, L, run_with(podman))
    assert podman.rows == [{"Name": ARTEX, "Labels": labels("lab", owner="0" * 16)}]
    assert (m.session_dir("lab") / sv.ARTEX_MARK).read_text().strip() == ARTEX
    sv.artex_volume(a, ARTEX, L, run_with(podman))  # (its resume: the same volume)
    assert len([argv for argv in podman.calls if "create" in argv]) == 1


def test_a_session_made_before_the_owner_label_keeps_its_own_volume(podman):
    a = start_args("lab", None)
    podman.rows = [{"Name": ARTEX, "Labels": labels("lab")}]
    sv.artex_volume(a, ARTEX, L, run_with(podman))


def test_a_start_refuses_an_artex_volume_podman_does_not_describe(podman):
    a = start_args("lab", "0" * 16)
    podman.rows = [{"Name": ARTEX, "Labels": labels("lab", owner="0" * 16)}]
    broken = lambda argv, **kwargs: subprocess.CompletedProcess(argv, 125, "", "Error: locked") \
        if "inspect" in argv else podman(argv)  # noqa: E731
    with pytest.raises(ValueError, match="Podman did not answer"):
        sv.artex_volume(a, ARTEX, L, broken)


def test_new_sessions_have_a_volume_id_of_their_own():
    assert m.volume_id() != m.volume_id() and len(m.volume_id()) == 16


def test_a_first_start_that_failed_takes_only_its_own_artex_volume(podman):
    stopped_session("lab", ready=False, volume_id="0" * 16)
    podman.rows = [{"Name": ARTEX, "Labels": labels("lab", owner="0" * 16)}, {"Name": DB, "Labels": labels("lab")}]
    assert m.discard_unready("lab") is True and podman.names() == []
    stopped_session("lab", ready=False, volume_id="0" * 16)
    podman.rows = [{"Name": ARTEX, "Labels": labels("lab", owner="1" * 16)}]  # (an earlier session's)
    assert m.discard_unready("lab") is True and podman.names() == [ARTEX]


# -- 14: another installation's volumes (their state label) are not this one's --

def test_a_delete_by_key_never_touches_another_state_s_volumes(podman):
    stopped_session("lab")
    other = labels("lab", of_state="f" * 16)
    podman.rows = [{"Name": ARTEX, "Labels": other}, {"Name": DB, "Labels": other},
                   {"Name": "sandbox-ai-svc-lab_cache-0", "Labels": {sv.VOLUME_LABEL: "lab"}}]
    assert m.delete("lab", yes=True, artex_data="delete") == 0
    assert podman.names() == [ARTEX, DB], "another state's stay; one without a state label (before 0.2.84) goes"


def artex_l():
    return SimpleNamespace(load_sessions_module=lambda: m, load_services_module=lambda: sv)


def artex_module():
    module = load("sandbox_artex_data_test", "sandbox/artex.py")
    return module


def test_artex_data_lists_only_this_state_s_volumes_with_their_sizes(podman, tmp_path):
    stopped_session("lab", volume_id="0" * 16)
    stopped_session("new", volume_id="2" * 16)
    point = tmp_path / "volume"
    (point / "db").mkdir(parents=True)
    (point / "db" / "findings").write_bytes(b"x" * 3000)
    podman.rows = [{"Name": ARTEX, "Labels": labels("lab", owner="0" * 16), "Mountpoint": str(point)},
                   {"Name": "sandbox-ai-svc-new_artex-0", "Labels": labels("new", owner="1" * 16)},
                   {"Name": "sandbox-ai-svc-theirs_artex-0", "Labels": labels("theirs", of_state="f" * 16)}]
    found = {entry["volume"]: entry for entry in artex_module().data_volumes(artex_l(), sizes=True)}
    assert set(found) == {ARTEX, "sandbox-ai-svc-new_artex-0"}, "never another installation's"
    assert found[ARTEX]["state"] == "in use" and found[ARTEX]["bytes"] == 3000
    # The session new did not make it (an earlier one of that key left it): not "in use" - it can be removed.
    assert found["sandbox-ai-svc-new_artex-0"]["state"] == "left" and found["sandbox-ai-svc-new_artex-0"]["bytes"] is None
    lines = []
    artex = artex_module()
    assert artex.data_command(SimpleNamespace(action="list", json=False), lines.append, artex_l()) == 0
    assert any(ARTEX in line and "2.9 KiB" in line for line in lines), lines


def test_artex_data_delete_refuses_another_state_s_volume(podman):
    podman.rows = [{"Name": "sandbox-ai-svc-theirs_artex-0", "Labels": labels("theirs", of_state="f" * 16)}]
    with pytest.raises(ValueError, match="no volume of ARTEX's data here"):
        artex_module().data_command(SimpleNamespace(action="delete", volume=["sandbox-ai-svc-theirs_artex-0"],
                                                    yes=True), print, artex_l())
    assert podman.names() == ["sandbox-ai-svc-theirs_artex-0"]


def test_artex_data_delete_on_a_full_disk_says_it_once_and_tries_no_more(podman, monkeypatch, capsys):
    full = ("Error: write /home/alice/.local/share/containers/storage/volumes/.tmp-volumes.json: "
            "no space left on device")
    names = [f"sandbox-ai-svc-gone{n}_artex-0" for n in range(3)]
    podman.rows = [{"Name": name, "Labels": labels(f"gone{n}", owner=str(n) * 16)} for n, name in enumerate(names)]
    tried = []
    monkeypatch.setattr(sv, "remove_volume", lambda name, **k: (tried.append(name), (False, full))[1])
    lines = []
    assert artex_module().data_command(SimpleNamespace(action="delete", volume=names, yes=True), lines.append,
                                       artex_l()) == 1
    said = capsys.readouterr().err
    assert tried == names[:1], "each later one fails the same way: not tried"
    assert said.count("the disk is full") == 1 and "and the 2 after it not removed" in said, said
    assert "gc --check" in said and not lines


def test_artex_data_list_says_when_podman_does_not_answer(podman):
    podman.ls_fails = "timeout"
    with pytest.raises(ValueError, match="Podman did not answer"):
        artex_module().data_command(SimpleNamespace(action="list", json=False), print, artex_l())


# -- 15: the service name artex is ARTEX's --

def test_a_service_named_artex_is_refused():
    with pytest.raises(ValueError, match="that name is ARTEX's"):
        sv.parse_spec("artex:image=redis,data=/data,keep=yes")
    assert sv.parse_spec("artex2:image=redis")["name"] == "artex2"


# -- 20: artex-kept.json under its lock, a failed write said --

def test_the_kept_record_is_written_under_its_lock(podman, monkeypatch):
    held = []
    write = m.write_artex_kept

    def checked(found):
        lock = m.artex_kept_path().with_name(m.artex_kept_path().name + ".lock")
        fd = os.open(lock, os.O_RDWR)
        try:
            with pytest.raises(BlockingIOError):
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            held.append(True)
        finally:
            os.close(fd)
        write(found)
    monkeypatch.setattr(m, "write_artex_kept", checked)
    assert m.keep_artex_record("lab", "lab", [ARTEX]) is True and held == [True]
    m.forget_artex_record([ARTEX])
    assert held == [True, True] and m.artex_kept() == {}


def test_a_kept_record_that_cannot_be_written_is_said(podman, capsys):
    stopped_session("lab")
    podman.rows = [{"Name": ARTEX, "Labels": labels("lab")}]
    m.artex_kept_path().mkdir(parents=True)  # (not a file: every write fails, as on a full disk)
    assert m.delete("lab", yes=True, artex_data="keep") == 0
    said = capsys.readouterr().err
    assert "error: the record of ARTEX's data kept of lab" in said and podman.names() == [ARTEX]
    assert m.new_key("lab") != "lab", "its volume's name still keeps the key from a new session"


# -- 7: a copy, move or duplicate says that ARTEX's data stays here --

def test_a_copy_or_duplicate_says_artex_s_data_stays_here(podman):
    stopped_session("lab")
    podman.rows = [{"Name": ARTEX, "Labels": labels("lab")}]
    copied, = m.artex_left_behind("lab", "lab2", "lab-host", move=True)
    assert "is not copied" in copied and f"podman volume export {ARTEX}" in copied and "podman volume import" in copied
    assert "lab-host" in copied and "until you delete the session here" in copied
    # (review round 4 of 0.2.84, S2: an import adds to what the new volume holds - emptied first; or ARTEX's backup)
    assert "--entrypoint find localhost/sandbox-ai-artex:latest /v -mindepth 1 -delete" in copied and \
        copied.index("--entrypoint find") < copied.index("podman volume import")
    assert "Backup and migration" in copied
    duplicated, = m.artex_left_behind("lab", "lab2")
    assert "lab2 has ARTEX's data of its own" in duplicated
    podman.rows = []
    assert m.artex_left_behind("lab", "lab2") == []


# -- 20: the app and the web page ask whenever the session has ARTEX's volume --

def test_the_listing_marks_a_session_that_has_artex_s_volume():
    """The app and the web page ask about ARTEX's data when the listing says "artex": also for a session whose saved
    options do not run ARTEX (any more) but whose start made or used its volume."""
    stopped_session("lab", options=[])
    starts = m.starts()
    assert starts.entries(True)[0]["artex"] is False
    (m.session_dir("lab") / "artex-volume").write_text(ARTEX + "\n")
    assert starts.entries(True)[0]["artex"] is True

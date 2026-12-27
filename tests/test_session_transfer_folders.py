"""Where a session's folders go on the other host is planned before anything is sent (transfer_folders.py). The user's
report (2026-12-25, "das hat bisher noch nie geklappt"): a move ended with

    sandbox-ai session: /mnt/ext/home/alice/src/desk cannot be made here: /mnt, the nearest folder that exists, is
    not writable by you (permission denied): say where it lies here (--map /mnt/ext/home/alice/src/desk=FOLDER)

- a dead end: the same command once more with an option to type. Now the host is asked where each folder can lie
(`session import - --place`), a place is proposed (the same path below that user's HOME), asked once on a terminal
(Enter takes it, another folder can be typed), taken and said in one line without one, and the transfer goes on."""
import io
import json
import os
from pathlib import Path
import subprocess

import pytest

from live_fakes import Host as LiveHost
from test_session_state import Host, isolated, m, make_session, put, st  # noqa: F401
from test_session_state_transfer import StreamHost

PLACE_HELP = ("usage: sandbox-ai session import [--progress {none,text,json}] [--expect-bytes N] "
              "[--expect-workspace-bytes N] [--place]")


@pytest.fixture
def tf(st):
    return st.module("transfer_folders")


def unwritable(monkeypatch, module, *folders):
    """The folders FOLDERS take no new entry (os.access says no to writing), as /mnt for an ordinary user."""
    real = os.access
    blocked = {str(folder) for folder in folders}
    monkeypatch.setattr(module.os, "access", lambda path, mode, **kw: False if str(path) in blocked and mode & os.W_OK
                        else real(path, mode, **kw))


# --- the host's side: where a folder can lie here ----------------------------------------------------------------------

def test_the_users_folder_gets_the_same_path_below_this_users_home(tmp_path, tf, monkeypatch):
    """/mnt/ext/home/alice/src/desk of a machine whose HOME is /mnt/ext/home/alice: here ~/src/desk."""
    mnt, home = tmp_path / "mnt", tmp_path / "home" / "dash"
    mnt.mkdir()
    home.mkdir(parents=True)
    unwritable(monkeypatch, tf.guard(), mnt)
    path = f"{mnt}/ext/home/alice/src/desk"
    answer = tf.place({"homes": [f"{mnt}/ext/home/alice"], "folders": [{"path": path}]}, home=str(home))
    [seen] = answer["folders"]
    assert seen["path"] == path and seen["exists"] is False
    assert f"{mnt}, the nearest folder that exists, is not writable by you" in seen["problem"]
    assert seen["free"] == f"{home}/src/desk" and answer["home"] == str(home)
    assert not (home / "src").exists(), "nothing is made by looking"


def test_a_folder_outside_the_other_home_keeps_the_tail_that_says_what_it_is(tmp_path, tf):
    home = tmp_path / "home" / "dash"
    home.mkdir(parents=True)
    place = lambda path: tf.place({"homes": ["/home/other"], "folders": [{"path": path}]},  # noqa: E731
                                  home=str(home))["folders"][0]["free"]
    assert place("/proc/x/ext/home/alice/src/desk") == f"{home}/src/desk", "what follows home/NAME"
    assert place("/proc/x/Users/alice/src/desk") == f"{home}/src/desk"
    assert place("/proc/x/srv/data/projects/desk") == f"{home}/projects/desk", "else its last two folders"
    assert place("/x-single") == f"{home}/x-single"


def test_a_folder_that_has_files_here_is_never_the_free_place(tmp_path, tf):
    home = tmp_path / "home" / "dash"
    put(home / "src" / "desk", "mine.txt", "x")
    (home / "src" / "desk-2").mkdir()
    [seen] = tf.place({"homes": ["/proc/x/home/alice"], "folders": [{"path": "/proc/x/home/alice/src/desk"}]},
                      home=str(home))["folders"]
    assert seen["candidates"][0] == {"path": f"{home}/src/desk", "exists": True, "kind": "folder",
                                     "empty": False, "problem": None}
    assert seen["free"] == f"{home}/src/desk-2", "an empty folder is free; one with files never"
    assert (home / "src" / "desk" / "mine.txt").read_text() == "x"


def test_what_the_other_machine_says_is_data_and_is_checked(tmp_path, tf):
    for request in ([], {"folders": "x"}, {"folders": [{"path": "relative"}]}, {"folders": [{"path": "/a\nb"}]},
                    {"folders": [{"path": "/a"}] * 300}, {"folders": [{"path": "/a", "there": "x"}]},
                    {"folders": [], "homes": [3]}, {"folders": [], "make": ["relative"]}):
        with pytest.raises(ValueError):
            tf.place(request, home=str(tmp_path))


def test_the_folders_that_were_agreed_are_made_and_one_that_cannot_be_is_said(tmp_path, tf, monkeypatch):
    blocked = tmp_path / "blocked"
    blocked.mkdir()
    put(tmp_path, "afile", "x")
    answer = tf.place({"folders": [], "make": [f"{tmp_path}/new/deep", f"{tmp_path}/afile/x"]}, home=str(tmp_path))
    assert answer["made"] == [f"{tmp_path}/new/deep"] and (tmp_path / "new" / "deep").is_dir()
    assert list(answer["not_made"]) == [f"{tmp_path}/afile/x"]


# --- this machine's side: what is done with each folder -----------------------------------------------------------------

def seen(path, there=None, exists=False, empty=True, problem=None, kind=None, candidates=(), free=None):
    return {"path": path, "there": there or path, "exists": exists, "kind": kind or ("folder" if exists else "missing"),
            "empty": empty, "problem": problem, "candidates": list(candidates), "free": free}


def test_what_is_decided_for_a_workspace(tf):
    here = {"path": "/w", "role": "workspace", "kind": "folder", "empty": False}
    # its folder is there and no files go: used as it is, nothing to ask
    assert tf.decide(here, seen("/w", exists=True, empty=False), files=False)["action"] == "same"
    # its files go into a folder that is not there and can be made: nothing to ask
    assert tf.decide(here, seen("/w"), files=True)["action"] == "same"
    # the user's case: it cannot be made there - its place below that HOME, sure
    made = tf.decide(here, seen("/w", problem="/w cannot be made here: / ...", free="/home/d/w"), files=True)
    assert (made["action"], made["there"], made["sure"], made["files"]) == ("map", "/home/d/w", True, True)
    # it is nowhere there and no files were to go: they go along, into its place
    sent = tf.decide(here, seen("/w", problem="p", free="/home/d/w"), files=False)
    assert (sent["action"], sent["there"], sent["sure"], sent["files"]) == ("send", "/home/d/w", True, True)
    # it lies below that HOME already and no files go: the folder that is there
    there = {"path": "/home/d/w", "exists": True, "kind": "folder", "empty": False, "problem": None}
    used = tf.decide(here, seen("/w", problem="p", candidates=[there], free="/home/d/w-2"), files=False)
    assert (used["action"], used["there"], used["sure"], used["files"]) == ("map", "/home/d/w", True, False)
    # its files go and the folder below that HOME has files: never mixed - a free one, and that is asked
    mixed = tf.decide(here, seen("/w", problem="p", candidates=[there], free="/home/d/w-2"), files=True)
    assert (mixed["action"], mixed["there"], mixed["sure"]) == ("map", "/home/d/w-2", False)
    # the same path there has files and its files go: a free one, asked
    busy = tf.decide(here, seen("/w", exists=True, empty=False, free="/home/d/w"), files=True)
    assert (busy["action"], busy["there"], busy["sure"]) == ("map", "/home/d/w", False)
    # an empty workspace that is nowhere there: made there, nothing sent
    empty = tf.decide({**here, "empty": True}, seen("/w", problem="p", free="/home/d/w"), files=False)
    assert (empty["action"], empty["files"]) == ("make", False)


def test_what_is_decided_for_a_folder_or_file_it_mounts(tf):
    folder = {"path": "/data", "role": "folder", "kind": "folder", "empty": False}
    assert tf.decide(folder, seen("/data", exists=True, empty=False), files=False)["action"] == "same"
    there = {"path": "/home/d/data", "exists": True, "kind": "folder", "empty": False, "problem": None}
    assert tf.decide(folder, seen("/data", candidates=[there], free="/home/d/data-2"), files=False)["there"] == \
        "/home/d/data"
    made = tf.decide(folder, seen("/data", problem="p", free="/home/d/data"), files=False)
    assert (made["action"], made["there"], made["sure"]) == ("make", "/home/d/data", True), "made empty: said"
    lone = tf.decide({**folder, "kind": "file"}, seen("/data", problem="p", free="/home/d/data"), files=False)
    assert (lone["action"], lone["sure"]) == ("none", False), "a file is not sent: its place is the human's to say"


# --- the transfer: asked of the host first, taken, said, and it goes on ---------------------------------------------------

class PlaceHost(StreamHost):
    """A host that knows `session import - --place`: HOME is its user's home; FOLDERS {path: what is there}."""

    def __init__(self, tf, home, look=None, **kwargs):
        kwargs.setdefault("probe", (0, PLACE_HELP, ""))
        super().__init__(**kwargs)
        self.tf, self.home, self.look, self.requests = tf, home, look, []

    def run(self, host, args, timeout=120, input=None):
        if args[:4] == ["session", "import", "-", "--place"]:
            self.calls.append(list(args))
            self.requests.append(json.loads(input))
            return 0, json.dumps(self.tf.place(self.requests[-1], home=self.home, look=self.look)), ""
        return super().run(host, args, timeout)


def elsewhere(tf, known=()):
    """The look of another machine: only the folders KNOWN (and what is below its HOME, as it is) are there; nothing
    can be made outside its HOME."""
    real = tf.look

    def look(path, home=None):
        if home and (path == home or path.startswith(home + "/")):
            return real(path)
        if path in known:
            return {"path": path, "exists": True, "kind": "folder", "empty": False, "problem": None}
        return {"path": path, "exists": False, "kind": "missing", "empty": True,
                "problem": f"{path} cannot be made here: /mnt, the nearest folder that exists, is not writable by you "
                           "(permission denied)"}
    return look


def test_the_users_move_goes_on_with_the_place_proposed_and_says_it_in_one_line(tmp_path, st, tf, monkeypatch):
    """No terminal (the app, a script): the one place that can be is taken, said, and the move goes on - its
    workspace's files go along, because the folder is nowhere on that host."""
    _, workspace = make_session(tmp_path)
    put(workspace, "src/app.py", "x = 1\n")
    home = tmp_path / "home-there"
    home.mkdir()
    monkeypatch.setattr(tf, "homes", lambda: [str(tmp_path / "src")])
    stopped, lines = [], []
    monkeypatch.setattr(m, "stop", lambda key: stopped.append(key))
    host = PlaceHost(tf, str(home), look=elsewhere(tf))
    assert st.transfer(m, "work", "ct1", move=True, run=host.run, run_stream=host.run_stream, out=lines.append) == 0
    text = "\n".join(lines)
    assert f"{workspace} goes to {home}/proj on ct1" in text, text
    assert "--map" not in text, "no option to type again"
    check, imported = [call for call in host.calls if call[:3] == ["session", "import", "-"] and "--place" not in call]
    assert f"--map={workspace}={home}/proj" in check and f"--map={workspace}={home}/proj" in imported
    assert "work/workspace/src/app.py" in host.archives[1], "its files go along: the folder is nowhere there"
    assert host.calls.index(check) > host.calls.index(["session", "import", "-", "--place", "--json"]), \
        "planned before anything is checked or sent"
    assert host.requests[0]["folders"][0]["path"] == str(workspace)


def test_on_a_terminal_it_is_asked_once_and_enter_takes_the_proposal(tmp_path, st, tf, monkeypatch):
    _, workspace = make_session(tmp_path)
    put(workspace, "a.txt", "x")
    home = tmp_path / "home-there"
    home.mkdir()
    monkeypatch.setattr(tf, "homes", lambda: [str(tmp_path / "src")])
    asked, lines = [], []
    host = PlaceHost(tf, str(home), look=elsewhere(tf))
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append,
                       place_ask=lambda question: asked.append(question) or "") == 0
    assert len(asked) == 1, "one question"
    assert str(workspace) in asked[0] and f"{home}/proj" in asked[0] and "Enter" in asked[0]
    assert any(f"--map={workspace}={home}/proj" in " ".join(call) for call in host.calls)


def test_another_folder_typed_at_the_question_is_looked_at_there_and_taken(tmp_path, st, tf, monkeypatch):
    _, workspace = make_session(tmp_path)
    put(workspace, "a.txt", "x")
    home = tmp_path / "home-there"
    home.mkdir()
    monkeypatch.setattr(tf, "homes", lambda: [str(tmp_path / "src")])
    answers, asked = [f"{home}/elsewhere/p", ""], []

    def ask(question):
        asked.append(question)
        return answers.pop(0)
    host = PlaceHost(tf, str(home), look=elsewhere(tf))
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lambda line: None,
                       place_ask=ask) == 0
    assert f"{home}/elsewhere/p" in asked[1], "shown again with what was typed, then Enter"
    assert any(f"--map={workspace}={home}/elsewhere/p" in " ".join(call) for call in host.calls)


def test_no_at_the_question_sends_nothing_and_pauses_nothing(tmp_path, st, tf, monkeypatch):
    _, workspace = make_session(tmp_path)
    home = tmp_path / "home-there"
    home.mkdir()
    calls = []
    monkeypatch.setattr(m, "status", lambda key, data: "running")
    monkeypatch.setattr(m, "pause", lambda key: calls.append("pause"))
    host, lines = PlaceHost(tf, str(home), look=elsewhere(tf)), []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append,
                       place_ask=lambda question: "n") == 1
    assert calls == [] and host.sizes == [], "nothing was sent, not even the check"
    assert "nothing was copied" in " ".join(lines)


def test_a_place_that_is_not_sure_is_not_taken_without_a_terminal_and_the_one_option_is_named(tmp_path, st, tf,
                                                                                              monkeypatch):
    """Its files go along and the folder of that path below the other HOME has files: never mixed, never silently
    another folder - without a terminal the one option is named, with the place that is free."""
    _, workspace = make_session(tmp_path)
    put(workspace, "a.txt", "x")
    home = tmp_path / "home-there"
    put(home / "proj", "theirs.txt", "keep")
    monkeypatch.setattr(tf, "homes", lambda: [str(tmp_path / "src")])
    host, lines = PlaceHost(tf, str(home), look=elsewhere(tf)), []
    assert st.transfer(m, "work", "ct1", with_workspace=True, run=host.run, run_stream=host.run_stream,
                       out=lines.append) == 1
    text = "\n".join(lines)
    assert f"--map {workspace}={home}/proj-2" in text and "has files" in text, text
    assert host.sizes == [] and (home / "proj" / "theirs.txt").read_text() == "keep"


def test_a_map_of_yours_is_looked_at_as_given_and_nothing_else_is_proposed(tmp_path, st, tf, monkeypatch):
    _, workspace = make_session(tmp_path)
    home = tmp_path / "home-there"
    (home / "mine").mkdir(parents=True)
    host, lines = PlaceHost(tf, str(home), look=elsewhere(tf)), []
    assert st.transfer(m, "work", "ct1", maps=[f"{workspace}={home}/mine"], run=host.run,
                       run_stream=host.run_stream, out=lines.append) == 0
    assert host.requests[0]["folders"][0]["there"] == f"{home}/mine"
    assert "goes to" not in "\n".join(lines)


def test_a_host_that_does_not_know_the_question_is_asked_as_before(tmp_path, st):
    make_session(tmp_path)
    host = StreamHost()
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lambda line: None) == 0
    assert not any("--place" in call for call in host.calls)


def test_only_the_plan_is_printed_for_the_app_and_the_web(tmp_path, st, tf, monkeypatch):
    _, workspace = make_session(tmp_path)
    put(workspace, "a.txt", "x")
    home = tmp_path / "home-there"
    home.mkdir()
    monkeypatch.setattr(tf, "homes", lambda: [str(tmp_path / "src")])
    host, lines = PlaceHost(tf, str(home), look=elsewhere(tf)), []
    assert st.transfer(m, "work", "ct1", plan_folders=True, run=host.run, run_stream=host.run_stream,
                       out=lines.append) == 0
    plan = json.loads("\n".join(lines))
    [item] = plan["folders"]
    assert (item["path"], item["there"], item["action"], item["sure"], item["files"]) == (
        str(workspace), f"{home}/proj", "send", True, True)
    assert plan["host"] == "ct1" and plan["home"] == str(home) and item["why"]
    assert host.sizes == [], "nothing was checked or sent"


# --- through the real entry point: two users of this machine as two hosts ---------------------------------------------------

@pytest.fixture
def two(tmp_path):
    here, there = LiveHost(tmp_path / "here"), LiveHost(tmp_path / "there")
    project = here.home / "src" / "desk"
    (project / "src dir").mkdir(parents=True)
    (project / "src dir" / "ä.txt").write_text("hello")
    started = here.run("claude", "--name", "s1", "--workspace", str(project), env={"FAKE_PODMAN_RUN": "0:0"})
    assert started.returncode == 0, started.stderr
    here.route_ssh("user@192.0.2.9", there)
    assert here.run("hosts", "add", "ct1", "user@192.0.2.9").returncode == 0
    return here, there, project


def listed(host):
    done = host.run("list", "--all", "--json")
    assert done.returncode == 0, done.stderr
    return {entry["name"]: entry for entry in json.loads(done.stdout)}


def test_a_move_with_its_files_whose_folder_cannot_be_used_there_goes_below_that_users_home(two):
    """Both users are on this machine: the folder of the session is there for the other one too, with its files - its
    files cannot go into it. Before: "has files already: put it elsewhere (--map ...)" and the end."""
    here, there, project = two
    done = here.run("session", "move", "s1", "ct1", "--with-workspace", "--map", f"{project}={project}",
                    timeout=600)
    assert done.returncode != 0 and "has files" in done.stdout + done.stderr, "a map of yours is never changed"
    done = here.run("session", "move", "s1", "ct1", "--with-workspace", "--plan-folders", timeout=600)
    plan = json.loads(done.stdout)
    target = there.home / "src" / "desk"
    assert [(item["path"], item["there"], item["sure"]) for item in plan["folders"]] == [
        (str(project), str(target), False)], "its files go, the folder of that path has files: asked, not sure"
    assert not target.exists() and "s1" not in listed(there), "a plan makes nothing"


def test_a_move_whose_folder_is_there_goes_on_as_before_and_names_no_place(two):
    here, there, project = two
    done = here.run("session", "move", "s1", "ct1", timeout=600)
    text = done.stdout + done.stderr
    assert "was imported on ct1 as s1" in text or "runs on ct1" in text, text
    assert "goes to" not in text and listed(there)["s1"]["workspace"] == str(project)


def test_a_host_s_session_relayed_to_this_machine_is_planned_too(two):
    here, there, project = two
    done = here.run("session", "copy", "s1", "ct1", timeout=600)
    assert "s1" in listed(there), done.stdout + done.stderr
    plan = here.run("session", "copy", "ct1:s1", "local", "--as", "back", "--with-workspace", "--plan-folders",
                    timeout=600)
    assert plan.returncode == 0, plan.stderr
    [item] = json.loads(plan.stdout)["folders"]
    assert item["path"] == str(project) and item["sure"] is False and item["there"] != str(project)


def test_the_import_answers_where_folders_can_lie_here(two):
    here, there, project = two
    request = {"homes": [str(here.home)], "folders": [{"path": str(project)}, {"path": "/proc/none/x"}]}
    done = subprocess.run(there.command("session", "import", "-", "--place", "--json"), input=json.dumps(request),
                          cwd=there.workspace, env=there.env, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr
    answer = json.loads(done.stdout)
    assert answer["home"] == str(there.home)
    assert answer["folders"][0]["exists"] and answer["folders"][0]["free"] == str(there.home / "src" / "desk")
    assert answer["folders"][1]["free"] == str(there.home / "none" / "x")


# --- what of its workspace does not go along is said ------------------------------------------------------------------------

def test_a_link_and_an_unreadable_file_of_the_workspace_are_named_by_a_copy(tmp_path, st, monkeypatch):
    """Live 2026-12-25: a move with its workspace's files left a link and a file it could not read behind and said
    nothing of them (the export says them; the copy did not)."""
    _, workspace = make_session(tmp_path)
    put(workspace, "src/app.py", "x = 1\n")
    os.symlink("src/app.py", workspace / "inside.py")  # (goes along as a link: test_session_transfer_links.py)
    os.symlink("/etc/hostname", workspace / "link.py")
    host, lines = StreamHost(), []
    assert st.transfer(m, "work", "ct1", with_workspace=True, run=host.run, run_stream=host.run_stream,
                       out=lines.append) == 0
    text = "\n".join(lines)
    assert "not taken along" in text and "workspace/link.py: a link to /etc/hostname" in text, text
    assert "inside.py" not in text


def test_a_relay_names_what_the_source_left_out_of_the_workspace(tmp_path, st, monkeypatch):
    from test_session_state_transfer import _relay_rig
    _, workspace = make_session(tmp_path)
    put(workspace, "src/app.py", "x = 1\n")
    os.symlink("/etc/hostname", workspace / "link.py")
    argv, run, ran, got = _relay_rig(tmp_path, st, monkeypatch)
    said = []
    assert st.relay(m, "far", "work", "near", with_workspace=True, argv=argv, run=run, out=said.append) == 0
    text = "\n".join(said)
    assert "not taken along" in text and "workspace/link.py: a link" in text, text

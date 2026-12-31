"""The images in use kept current by themselves (image_refresh.py; user 2026-12-26: "wann wird ein neues claude image
generell genommen? im idealfall immer wenn ein neues vorhanden ist").

The update timer's run rebuilds the images in use (update --all's selection, never `build all`) that a rebuild is
advised for - at the reviewed release, at most once a day each, never while the same image is being built; a build
that fails leaves the image and is said once; the image a build replaced goes once no container uses it (gc --images'
own); images_refresh off: nothing. A start of an outdated image goes on and begins its build in the background. The
starts on an older image are marked in `list` (older_image), never restarted unasked. Podman is stood in for (a fake
machine and runner); test_image_refresh_e2e.py runs the real ./sandbox-ai.
"""
import importlib.util
import json
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_image_refresh_test", ROOT / "sandbox" / "image_refresh.py")
ir = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ir)
DAY = 86400


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def row(agent, status="rebuild", ident="aaaaaaaaaaaa", target=None, **more):
    target = target or agent
    image = f"localhost/{agent}-sandbox:latest" if target == agent else f"localhost/{agent}-sandbox-{target}:latest"
    return {"agent": agent, "target": target, "variant": target != agent, "image": image, "present": True,
            "id": ident, "status": status, "wanted_build_hash": "b" * 64, "extension_hash": None, **more}


def used(agent, *names, running=(), target=None, kind="agent"):
    image = f"localhost/{agent}-sandbox:latest" if kind == "agent" else f"localhost/{agent}-sandbox-{target}:latest"
    return {"kind": kind, "target": target or agent, "image": image, "used_by": list(names), "running": list(running),
            **({"variant": target, "agent": agent} if kind == "variant" else {})}


class Machine:
    """What image_refresh asks of a machine (update_all.Machine's names): the starts' images, the rows of
    images.images, `sandbox-ai build ARGS` and Podman's image commands, each recorded."""

    def __init__(self, rows, uses, build_status=0, dangling=(), in_use=()):
        self.rows, self.uses, self.build_status = rows, uses, build_status
        self.builds, self.podman_calls, self.removed = [], [], []
        self.ids = {r["image"]: r["id"] for r in rows}
        self.dangling, self.in_use = list(dangling), set(in_use)
        self.during_build = None
        self.tags = {}  # {name: id} of the names `podman tag` gave (:previous)
        self.containers = []  # [image id] of the containers there (podman ps --all), running or not

    def podman(self):
        return True

    def image_rows(self):
        return [dict(r) for r in self.rows]

    def used(self):
        return [dict(u) for u in self.uses]

    def present(self, image):
        return image in self.ids

    def artex_stale(self):
        return False

    def variant_name(self, name, agent):
        return name

    def build(self, args):
        self.builds.append(list(args))
        if self.during_build:
            self.during_build(args)
        if self.build_status == 0:
            image = f"localhost/{args[-1]}-sandbox:latest" if args[0] != "--variant" else None
            for r in self.rows:
                if r["image"] == image or (args[0] == "--variant" and r["target"] == args[1]):
                    old = self.ids[r["image"]]
                    if old not in self.tags.values():  # (a name of its own left: not without a name)
                        self.dangling.append(old)
                    self.ids[r["image"]] = "c" * 12
                    r["status"], r["id"] = "current", "c" * 12
        return self.build_status

    def run(self, command, **_more):
        self.podman_calls.append(list(command))
        if command[:3] == ["podman", "image", "inspect"]:
            ident = self.ids.get(command[-1])
            if ident is None:
                return subprocess.CompletedProcess(command, 125, "", "no such image")
            return subprocess.CompletedProcess(command, 0, json.dumps([{"Id": ident + "0" * 52, "Labels": {}}]), "")
        if command[:2] == ["podman", "images"]:
            rows = [{"Id": ident + "0" * 52, "Labels": {"sandbox-ai.agent-version": "1"}, "Size": 1}
                    for ident in self.dangling]
            return subprocess.CompletedProcess(command, 0, json.dumps(rows), "")
        if command[:2] == ["podman", "tag"]:
            moved = self.tags.get(command[3])
            self.tags[command[3]] = command[2][:12]
            if moved and moved not in self.tags.values() and moved not in self.ids.values():
                self.dangling.append(moved)
            return subprocess.CompletedProcess(command, 0, "", "")
        if command[:2] == ["podman", "untag"]:
            if self.tags.get(command[3]) != command[2][:12]:
                return subprocess.CompletedProcess(command, 125, "", "image not known")
            del self.tags[command[3]]
            if command[2][:12] not in self.tags.values() and command[2][:12] not in self.ids.values():
                self.dangling.append(command[2][:12])
            return subprocess.CompletedProcess(command, 0, "", "")
        if command[:2] == ["podman", "ps"]:
            rows = [{"Id": "9" * 64, "ImageID": ident + "0" * 52} for ident in [*self.containers, *self.in_use]]
            return subprocess.CompletedProcess(command, 0, json.dumps(rows), "")
        if command[:3] == ["podman", "image", "rm"]:
            if command[3][:12] in self.in_use:
                return subprocess.CompletedProcess(command, 2, "", "image is in use by a container")
            self.removed.append(command[3])
            self.dangling = [i for i in self.dangling if i != command[3][:12]]
            return subprocess.CompletedProcess(command, 0, "", "")
        return subprocess.CompletedProcess(command, 1, "", "")


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.delenv("SANDBOX_AI_UPDATE_NOW", raising=False)
    monkeypatch.setattr(ir.os, "geteuid", lambda: 1000)  # (an ordinary user: root's own store is no start's)
    monkeypatch.delenv("SANDBOX_AI_NO_AUTO_BUILD", raising=False)  # (conftest.py's: these tests build, in a fake)
    (tmp_path / "config" / "sandbox-ai").mkdir(parents=True)
    return tmp_path


def run(machine, at, said=None, told=None, **more):
    said = [] if said is None else said
    told = [] if told is None else told
    return ir.refresh(out=said.append, machine=machine, clock=lambda: at, tell=lambda *a: told.append(a), **more)


# -- what is rebuilt --

def test_only_the_images_in_use_that_a_rebuild_is_advised_for_are_built(home):
    rows = [row("claude"), row("codex", "current", "bbbbbbbbbbbb"), row("qwen", "rebuild", "dddddddddddd")]
    machine = Machine(rows, [used("claude", "work"), used("codex", "other")])
    done = run(machine, 1000.0)
    assert machine.builds == [["claude"]], "qwen is outdated, but no start names it; codex is current"
    assert done["built"] == ["localhost/claude-sandbox:latest"]
    assert "--newest" not in machine.builds[0], "the agents stay at the reviewed release"


def test_an_outdated_extension_or_base_counts_and_a_variant_is_built_as_such(home):
    rows = [row("claude", "outdated"), row("codex", "base-changed", "bbbbbbbbbbbb"),
            row("claude", "rebuild", "eeeeeeeeeeee", target="media")]
    machine = Machine(rows, [used("claude", "a"), used("codex", "b"), used("claude", "c", kind="variant",
                                                                           target="media")])
    run(machine, 1000.0)
    assert machine.builds == [["claude"], ["codex"], ["--variant", "media"]]


def test_the_parts_without_a_mark_are_not_rebuilt_daily(home):
    rows = [row("claude", "current")]
    uses = [used("claude", "a"), {"kind": "team", "target": "team", "image": "localhost/team-sandbox:latest",
                                  "used_by": ["a"], "running": []},
            {"kind": "browser", "target": "browser", "image": "localhost/sandbox-ai-browser:latest",
             "used_by": ["a"], "running": []}]
    machine = Machine(rows, uses)
    machine.ids.update({"localhost/team-sandbox:latest": "t" * 12, "localhost/sandbox-ai-browser:latest": "w" * 12})
    run(machine, 1000.0)
    assert machine.builds == [], "team and the browser carry no mark of what they were built from: update --all's"


def test_at_most_once_a_day_per_image(home):
    machine = Machine([row("claude")], [used("claude", "a")], build_status=1)
    run(machine, 1000.0)
    run(machine, 1000.0 + ir.LOOK_EVERY + 1)
    assert machine.builds == [["claude"]], "a build that failed is not tried again at every tick"
    run(machine, 1000.0 + DAY + 1)
    assert machine.builds == [["claude"], ["claude"]], "the next day it is"


def test_a_new_reason_is_tried_at_once(home):
    machine = Machine([row("claude")], [used("claude", "a")], build_status=1)
    run(machine, 1000.0)
    machine.rows[0]["wanted_build_hash"] = "9" * 64  # (another version of sandbox-ai: other Containerfiles)
    with ir.changing() as state:
        state["version"] = "0.0.1"
    run(machine, 1100.0)
    assert len(machine.builds) == 2


def test_the_images_in_use_are_looked_at_hourly_not_at_every_tick(home):
    machine = Machine([row("claude", "current")], [used("claude", "a")])
    run(machine, 1000.0)
    machine.rows[0]["status"] = "rebuild"
    run(machine, 1000.0 + 900)
    assert machine.builds == [], "the next tick (15 minutes) does not ask Podman about every image again"
    run(machine, 1000.0 + ir.LOOK_EVERY + 1)
    assert machine.builds == [["claude"]]


def test_never_while_the_same_image_is_being_built(home):
    machine = Machine([row("claude")], [used("claude", "a")])
    said = []
    with ir.Lock("localhost/claude-sandbox:latest") as held:
        assert held.got
        done = run(machine, 1000.0, said)
    assert machine.builds == [] and done["busy"] == ["localhost/claude-sandbox:latest"]
    assert any("being built already" in line for line in said), said


def test_off_builds_nothing(home):
    (home / "config" / "sandbox-ai" / "defaults.json").write_text(json.dumps({"images_refresh": "off"}))
    machine = Machine([row("claude")], [used("claude", "a")])
    run(machine, 1000.0)
    assert machine.builds == []
    assert ir.setting() == "off" and ir.wanted_now(1000.0) is False


def test_a_failed_build_leaves_the_image_and_is_said_once(home):
    machine = Machine([row("claude")], [used("claude", "a")], build_status=1)
    said, told = [], []
    run(machine, 1000.0, said, told)
    assert machine.ids["localhost/claude-sandbox:latest"] == "aaaaaaaaaaaa" and machine.removed == []
    assert len(told) == 1 and "claude" in told[0][0], told
    assert any("failed" in line and "stays as it was" in line for line in said), said
    run(machine, 1000.0 + DAY + 1, said, told)
    assert len(machine.builds) == 2 and len(told) == 1, "told once for the same reason"
    assert "its background build failed" in ir.failure_text("localhost/claude-sandbox:latest")
    machine.build_status = 0
    run(machine, 1000.0 + 2 * DAY + 2, said, told)
    assert ir.failure_text("localhost/claude-sandbox:latest") == "", "a build that went through: no failure shown"



def test_outdated_and_doctor_say_the_failed_background_build(home, monkeypatch):
    """A failed background build is said where the image is: `outdated` (its item: what, and build_failed for the
    app and the web) and doctor's image check."""
    machine = Machine([row("claude")], [used("claude", "a")], build_status=1)
    run(machine, 1000.0)
    outdated = load("sandbox_outdated_for_refresh_test", "outdated.py")
    monkeypatch.setattr(outdated.load_module("images"), "images", lambda run=None: [row("claude")])
    (item,) = outdated.image_items()
    assert "its background build failed" in item["what"] and item["build_failed"], item
    doctor = load("sandbox_doctor_for_refresh_test", "doctor.py")
    monkeypatch.setattr(doctor.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(doctor, "podman_answers", lambda url=None: True)
    monkeypatch.setattr(doctor, "run", lambda argv: (0, "2.1.0|" + "c" * 64))
    monkeypatch.setattr(doctor, "images_module", lambda: type("I", (), {"build_hash": staticmethod(lambda a: "d" * 64)}))
    status, _, detail, fix = doctor.check_image("claude")
    assert status == "warn" and "its background build failed" in detail and fix == "sandbox-ai build claude", detail


# -- the disk --

def test_the_replaced_image_goes_once_no_container_uses_it(home):
    machine = Machine([row("claude")], [used("claude", "a", running=["a"])], in_use={"aaaaaaaaaaaa"})
    run(machine, 1000.0)
    assert machine.builds == [["claude"]] and machine.removed == [], "a running session still uses it"
    assert ir.load_state()["previous"] == {"localhost/claude-sandbox:latest": {"id": "aaaaaaaaaaaa",
                                                                               "new": "c" * 12}}
    machine.in_use.clear()  # (the session was restarted - onto the new image)
    machine.containers = ["c" * 12]
    run(machine, 1000.0 + 900)
    assert machine.removed == ["aaaaaaaaaaaa"], machine.podman_calls
    assert "replaced" not in ir.load_state()
    assert not any(call[:3] == ["podman", "image", "rm"] and "--force" in call for call in machine.podman_calls)


def test_an_image_that_still_has_a_name_is_never_removed(home):
    machine = Machine([row("claude")], [used("claude", "a")])
    with ir.changing() as state:
        state["replaced"] = ["zzzzzzzzzzzz"]  # (named again since: not among the images without a name)
    run(machine, 1000.0)
    assert "zzzzzzzzzzzz" not in [r[:12] for r in machine.removed]


def test_the_image_a_rebuild_replaced_stays_as_previous_until_the_new_one_has_started(home):
    """User report 2026-12-28: a background rebuild retagged codex-sandbox:latest and removed the image the user ran
    on. The image replaced keeps a name (IMAGE:previous: podman tag it back to put it back) until a container of the
    new one is there; only then it goes, once no container uses it."""
    machine = Machine([row("claude")], [used("claude", "a")])
    said = []
    run(machine, 1000.0, said)
    assert ["podman", "tag", "aaaaaaaaaaaa", "localhost/claude-sandbox:previous"] in machine.podman_calls
    assert machine.tags == {"localhost/claude-sandbox:previous": "aaaaaaaaaaaa"} and machine.removed == []
    assert any("localhost/claude-sandbox:previous" in line for line in said), said
    run(machine, 1000.0 + 900)
    assert machine.removed == [] and machine.tags, "the new one has not started yet: the old one stays named"
    machine.containers = ["c" * 12]  # (a start on the new image)
    run(machine, 1000.0 + 1800)
    assert machine.tags == {} and machine.removed == ["aaaaaaaaaaaa"], machine.podman_calls
    assert "previous" not in ir.load_state()


def test_a_failed_rebuild_leaves_no_previous_name(home):
    machine = Machine([row("claude")], [used("claude", "a")], build_status=1)
    run(machine, 1000.0)
    assert machine.tags == {} and machine.removed == [] and "previous" not in ir.load_state()


def test_a_second_rebuild_moves_previous_and_the_one_before_goes_once_unused(home):
    machine = Machine([row("claude")], [used("claude", "a")])
    run(machine, 1000.0)
    machine.rows[0].update(status="rebuild", wanted_build_hash="9" * 64)  # (outdated again, for a new reason)
    machine.ids["localhost/claude-sandbox:latest"] = machine.rows[0]["id"] = "dddddddddddd"
    run(machine, 1000.0 + 2 * DAY)
    assert machine.tags == {"localhost/claude-sandbox:previous": "dddddddddddd"}
    assert "aaaaaaaaaaaa" in machine.removed


def test_a_refresh_never_removes_an_image_a_container_uses(home):
    """Not even the attempt: an image a container (running, or a pod's) uses is left out before `podman image rm`."""
    machine = Machine([row("claude", "current")], [used("claude", "a")], dangling=["eeeeeeeeeeee"])
    machine.containers = ["eeeeeeeeeeee"]
    with ir.changing() as state:
        state["replaced"] = ["eeeeeeeeeeee"]
    run(machine, 1000.0)
    assert not [call for call in machine.podman_calls if call[:3] == ["podman", "image", "rm"]]
    assert ir.load_state()["replaced"] == ["eeeeeeeeeeee"], "removed later, once no container uses it"


def test_no_auto_build_builds_and_refreshes_nothing(home, monkeypatch):
    """SANDBOX_AI_NO_AUTO_BUILD=1 (a test copy of sandbox-ai, the tests): the timer's run, the run a command begins and
    a start build nothing and remove nothing."""
    monkeypatch.setenv("SANDBOX_AI_NO_AUTO_BUILD", "1")
    machine = Machine([row("claude")], [used("claude", "a")], dangling=["eeeeeeeeeeee"])
    with ir.changing() as state:
        state["replaced"] = ["eeeeeeeeeeee"]
    run(machine, 1000.0)
    run(machine, 1000.0, image="localhost/claude-sandbox:latest", force=True)
    assert machine.builds == [] and machine.removed == []
    assert ir.wanted_now(1000.0) is False
    assert ir.start_note("localhost/claude-sandbox:latest", row("claude"), 1000.0,
                         popen=lambda *a, **k: 1 / 0) is None


@pytest.mark.parametrize("argv", [["--offline"], ["-o"], ["--image", "localhost/codex-sandbox:latest"],
                                  ["--image=localhost/codex-sandbox:latest"], ["-i", "x"], ["--profile", "offline"],
                                  ["--profile=offline"]])
def test_a_command_that_opts_out_begins_no_refresh_of_the_images(home, monkeypatch, argv):
    """updates.cli_hint (no timer: the day's run begun by a command on a terminal): a start with --offline or an
    explicit --image begins no refresh of the images - and a run it begins for another reason gets
    SANDBOX_AI_NO_AUTO_BUILD=1."""
    import io
    monkeypatch.setenv("HOME", str(home / "home"))
    updates = load("sandbox_updates_for_refresh_test", "updates.py")
    updates.save_settings({"update_mode": "off", "packages_sync": "off"})
    assert ir.wanted_now() is True, "the images' run is due (never ran)"
    started = []
    updates.cli_hint("codex", argv, io.StringIO(), lambda: 1000.0, True, lambda **more: started.append(more))
    assert started == [], argv
    updates.save_settings({"update_mode": "notify", "packages_sync": "off"})
    updates.cli_hint("codex", argv, io.StringIO(), lambda: 1000.0, True, lambda **more: started.append(more))
    assert started == [{"images": False}], "the day's check goes on, the images left alone"
    updates.save_state({})
    started.clear()
    updates.cli_hint("codex", [], io.StringIO(), lambda: 1000.0, True, lambda **more: started.append(more))
    assert started == [{}], "a plain start: the run as before"


def test_the_run_begun_for_an_opted_out_command_carries_no_auto_build(home, monkeypatch):
    updates = load("sandbox_updates_for_refresh_spawn_test", "updates.py")
    monkeypatch.delenv("SANDBOX_AI_NO_TIMER", raising=False)
    monkeypatch.delenv("SANDBOX_AI_NO_AUTO_BUILD", raising=False)
    begun = []
    monkeypatch.setattr(updates.subprocess, "Popen", lambda argv, **more: begun.append((argv, more.get("env"))))
    updates.spawn_check(images=False)
    updates.spawn_check()
    assert begun[0][1]["SANDBOX_AI_NO_AUTO_BUILD"] == "1" and begun[0][0][-2:] == ["update", "--scheduled"]
    assert begun[1][1] is None or "SANDBOX_AI_NO_AUTO_BUILD" not in begun[1][1]


# -- a start of an outdated image --

def test_a_start_of_an_outdated_image_begins_its_build_in_the_background(home):
    began = []
    note = ir.start_note("localhost/claude-sandbox:latest", row("claude"), at=1000.0,
                         popen=lambda argv, **more: began.append(argv))
    assert note == "a newer image of claude is being built; the next restart takes it"
    assert began and began[0][-3:] == ["update", "--refresh-image", "localhost/claude-sandbox:latest"]
    assert ir.start_note("localhost/claude-sandbox:latest", row("claude", "current"), at=1000.0,
                         popen=lambda argv, **more: began.append(argv)) is None
    assert len(began) == 1


def test_a_start_says_nothing_with_off_or_after_a_failure_today(home):
    began = []
    (home / "config" / "sandbox-ai" / "defaults.json").write_text(json.dumps({"images_refresh": "off"}))
    assert ir.start_note("localhost/claude-sandbox:latest", row("claude"), 1000.0,
                         popen=lambda argv, **more: began.append(argv)) is None
    (home / "config" / "sandbox-ai" / "defaults.json").write_text("{}")
    machine = Machine([row("claude")], [used("claude", "a")], build_status=1)
    run(machine, 1000.0)
    assert ir.start_note("localhost/claude-sandbox:latest", row("claude"), 1100.0,
                         popen=lambda argv, **more: began.append(argv)) is None
    assert began == []


def test_a_start_while_it_is_being_built_begins_no_second_build(home):
    began = []
    with ir.Lock("localhost/claude-sandbox:latest"):
        note = ir.start_note("localhost/claude-sandbox:latest", row("claude"), 1000.0,
                             popen=lambda argv, **more: began.append(argv))
    assert note and began == []


def test_the_background_build_of_one_image_needs_no_start_that_names_it(home):
    machine = Machine([row("claude"), row("codex", "rebuild", "bbbbbbbbbbbb")], [])
    run(machine, 1000.0, image="localhost/codex-sandbox:latest", force=True)
    assert machine.builds == [["codex"]]


# -- the starts on an older image --

def test_list_marks_the_starts_whose_container_runs_an_older_image(monkeypatch):
    ps = [{"PodName": "agent-r1", "Image": "localhost/claude-sandbox:latest", "ImageID": "aaaaaaaaaaaa"},
          {"PodName": "agent-r2", "Image": "localhost/codex-sandbox:latest", "ImageID": "bbbbbbbbbbbb"}]
    images = [{"Id": "c" * 64, "Names": ["localhost/claude-sandbox:latest"]},
              {"Id": "b" * 64, "Names": ["localhost/codex-sandbox:latest"]}]
    asked = []

    def runner(command, **_more):
        asked.append(command[1])
        return subprocess.CompletedProcess(command, 0, json.dumps(ps if command[1] == "ps" else images), "")
    monkeypatch.setattr("shutil.which", lambda name: "/bin/podman")
    ir._marks.clear()
    found = [{"name": "a", "kind": "session", "state": "running", "pod": "agent-r1", "backend": "podman"},
             {"name": "b", "kind": "session", "state": "running", "pod": "agent-r2", "backend": "podman"},
             {"name": "c", "kind": "session", "state": "stopped", "pod": None}]
    marked = ir.marked(found, run=runner)
    assert [entry.get("older_image") for entry in marked] == [True, None, None]
    assert ir.marked(found[2:], run=runner) == found[2:] and asked == ["ps", "images"], "nothing runs: Podman unasked"


def test_root_rebuilds_nothing_of_its_own_store(home, monkeypatch):
    """(a timer of root's - a system installation's - never builds into root's store, which no start uses)"""
    monkeypatch.setattr(ir.os, "geteuid", lambda: 0)
    machine = Machine([row("claude")], [used("claude", "a")])
    run(machine, 1000.0)
    assert machine.builds == []
    assert ir.start_note("localhost/claude-sandbox:latest", row("claude"), 1000.0, popen=lambda *a, **k: 1 / 0) is None

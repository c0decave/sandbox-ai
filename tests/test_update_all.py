"""sandbox-ai update --all: one command for what took four (the user, 2026-12-25: `update`, `outdated --refresh
--update`, `build ...`, `resume NAME --restart`; `outdated --update` only named the images).

The plan: which images count as in use (built here AND named by a start that runs or is kept - never `build all`),
the order (sandbox-ai first: the new version does the rest; then the catalogs, the images, the hosts, the restart
asked once), --yes, --dry-run, --json, --newest, --no-restart, --hosts, a step that fails (said, the others run, exit
status 1). The machine is stood in for (update_all.Machine); the last tests run the real ./sandbox-ai with only Podman
faked.
"""
import importlib.util
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from live_fakes import Host  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_update_all_test", ROOT / "sandbox" / "update_all.py")
ua = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ua)


def start(name, agent, *options, state="stopped", **more):
    return {"name": name, "agent": agent, "options": list(options), "state": state, **more}


def targets(records, **more):
    return [(entry["kind"], entry["target"]) for entry in ua.used_targets(records, **more)]


# -- which images are in use --

def test_a_start_uses_its_agents_image_and_nothing_else():
    assert targets([start("a", "claude"), start("b", "claude"), start("c", "codex")]) == \
        [("agent", "claude"), ("agent", "codex")]
    used = ua.used_targets([start("a", "claude", state="running"), start("b", "claude")])
    assert used[0]["used_by"] == ["a", "b"] and used[0]["running"] == ["a"]


def test_the_parts_beside_the_agent_count_each_by_its_option():
    records = [start("web", "claude", "--browser", "--artex", "--cairn", "--ssh-key", "deploy"),
               start("onion", "codex", "--browser=torbrowser", "--vpn", "exit")]
    assert targets(records, vpn_target=lambda profile: "tor") == [
        ("agent", "claude"), ("agent", "codex"), ("cairn", "cairn"), ("artex", "artex"), ("browser", "browser"),
        ("torbrowser", "torbrowser"), ("ssh", "ssh"), ("tor", "tor")]
    assert ("vpn", "vpn") in targets([start("v", "claude", "--vpn=work")], vpn_target=lambda profile: "vpn")
    # a profile that cannot be read any more: either image may be its
    def gone(profile):
        raise ValueError("no profile")
    assert {("vpn", "vpn"), ("tor", "tor")} <= set(targets([start("v", "claude", "--vpn", "x")], vpn_target=gone))


def test_a_browser_chosen_while_it_ran_counts_too():
    assert ("browser", "browser") in targets([start("a", "claude", browser_chosen={"kind": "firefox"})])
    assert ("torbrowser", "torbrowser") in targets([start("a", "claude", browser_chosen={"kind": "torbrowser"})])


def test_with_makes_it_the_team_image_with_the_same_layers():
    def team_image(members):
        extra = sorted(set(members) - {"claude", "codex", "opencode"})
        return "localhost/team-sandbox:latest" if not extra else f"localhost/team-{'-'.join(extra)}-sandbox:latest"
    used = ua.used_targets([start("t", "claude", "--with", "codex,goose", "--with=hermes"),
                            start("u", "codex", "--with", "claude")], team_image=team_image)
    assert [(e["kind"], e["target"]) for e in used] == [("team", "team")], "the agents' own images are not used"
    assert used[0]["with"] == [["goose", "hermes"]] and used[0]["used_by"] == ["t", "u"]


def test_a_variant_a_helper_a_preset_and_a_short_option():
    records = [start("v", "claude", "--image-variant", "android"), start("h", "codex", "--helper", "opencode"),
               start("p", "claude", "--preset", "pentest"), start("s", "qwen", "-ax")]
    found = targets(records, preset_options=lambda name: ["--artex", "--browser"],
                    canonical=lambda word: "--artex" if word == "-ax" else word)
    assert found == [("agent", "claude"), ("agent", "codex"), ("agent", "opencode"), ("agent", "qwen"),
                     ("variant", "android@claude"), ("artex", "artex"), ("browser", "browser")]


def test_an_image_of_your_own_is_not_one_sandbox_ai_builds():
    assert targets([start("own", "claude", "--image", "registry.example/mine:1")]) == []
    assert targets([start("a", "claude", "--image=localhost/claude-sandbox-android:latest")]) == \
        [("variant", "android@claude")]
    assert targets([start("a", "claude", "--image", "claude-sandbox")]) == [("agent", "claude")]


def test_what_follows_the_agents_own_arguments_names_nothing():
    assert targets([start("a", "claude", "--", "--browser", "--artex")]) == [("agent", "claude")]


def rows(**status):
    return [{"target": name.partition("@")[0], "agent": name.partition("@")[2] or name, "present": state != "absent",
             "status": state} for name, state in status.items()]


def plan_of(records, images, present=("browser", "torbrowser", "team", "cairn", "artex", "ssh", "vpn", "tor"), **more):
    there = {ua.PARTS.get(name, f"localhost/{name}-sandbox:latest") for name in present}
    return ua.image_plan(ua.used_targets(records, vpn_target=lambda profile: "vpn"), rows(**images),
                         lambda image: image in there, **more)


def test_only_what_is_built_here_and_in_use_and_needs_it_is_built():
    records = [start("a", "claude"), start("b", "codex"), start("c", "hermes"), start("d", "goose")]
    build, left = plan_of(records, {"claude": "rebuild", "codex": "current", "hermes": "absent", "goose": "outdated",
                                    "qwen": "rebuild"})
    assert [(e["label"], e["args"]) for e in build] == [("claude", ["claude"]), ("goose", ["goose"])]
    assert {e["label"]: e["why"] for e in left} == {"codex": "current", "hermes": "not built here"}
    assert "qwen" not in str(build) + str(left), "an image no start uses is never built: this is not `build all`"


def test_the_browser_is_always_built_anew_without_the_cache():
    build, _ = plan_of([start("a", "claude", "--browser"), start("b", "claude", "--browser", "torbrowser")],
                       {"claude": "current"})
    assert [e["args"] for e in build] == [["browser", "--no-cache"], ["torbrowser", "--no-cache"]]
    build, left = plan_of([start("a", "claude", "--browser")], {"claude": "current"}, present=())
    assert build == [] and [e["why"] for e in left if e["label"] == "browser"] == ["not built here"]


def test_newest_goes_to_claude_codex_opencode_and_team_only():
    records = [start("a", "claude"), start("b", "hermes"), start("t", "codex", "--with", "claude")]
    build, left = plan_of(records, {"claude": "current", "hermes": "current"}, newest=True)
    assert [e["args"] for e in build] == [["--newest", "claude"], ["--newest", "team"]]
    assert [e["label"] for e in left] == ["hermes"]
    build, _ = plan_of(records, {"claude": "rebuild", "hermes": "rebuild"})
    assert [e["args"] for e in build] == [["claude"], ["hermes"], ["team"]], "the reviewed release by default"


def test_artex_only_when_its_patches_changed_and_a_variant_by_its_name():
    records = [start("a", "claude", "--artex"), start("v", "claude", "--image-variant", "tor")]
    build, left = plan_of(records, {"tor@claude": "base-changed"}, artex_stale=lambda: False,
                          variant_name=lambda name, agent: name)
    assert [e["args"] for e in build] == [["--variant", "tor"]] and [e["label"] for e in left] == ["claude", "artex"]
    build, _ = plan_of(records, {"tor@claude": "current"}, artex_stale=lambda: True)
    assert [e["args"] for e in build] == [["artex"]]


def test_a_running_start_on_an_image_built_again_since_is_old():
    containers = [{"PodName": "pod-a", "Image": "localhost/claude-sandbox:latest", "ImageID": "aaa111"},
                  {"PodName": "pod-a", "Image": "localhost/sandbox-ai-browser:latest", "ImageID": "bbb222"},
                  {"PodName": "pod-a", "Image": "infra", "ImageID": "x", "IsInfra": True},
                  {"PodName": "pod-b", "Image": "localhost/codex-sandbox:latest", "ImageID": "ccc333"}]
    images = [{"Id": "aaa111ffff", "Names": ["localhost/claude-sandbox:latest"]},
              {"Id": "new222", "Names": ["localhost/sandbox-ai-browser:latest"]},
              {"Id": "ccc333", "Names": ["localhost/codex-sandbox:latest"]}]
    entries = [{"name": "a", "kind": "session", "state": "running", "pod": "pod-a", "directory": "/s/a"},
               {"name": "b", "kind": "session", "state": "running", "pod": "pod-b", "directory": "/s/b"},
               {"name": "c", "kind": "session", "state": "stopped", "pod": None, "directory": "/s/c"}]
    assert ua.old_sessions(entries, containers, images) == [
        {"name": "a", "kind": "session", "images": ["localhost/sandbox-ai-browser:latest"], "restartable": True}]
    run = [{"name": "r", "kind": "run", "state": "running", "pod": "pod-a", "directory": None}]
    assert ua.old_sessions(run, containers, images)[0]["restartable"] is False


# -- the run --

class Fake:
    """A machine: what it has, and what was asked of it (calls)."""

    def __init__(self, **have):
        self.calls, self.answers, self.questions = [], [], []
        self.have = {"own": {"can": True, "installed": "0.2.86", "available": "0.2.87", "newer": True,
                              "error": None, "way": "sandbox-ai update", "kind": "user"},
                     "items": [], "problems": [], "records": [], "rows": {}, "present": (), "old": [],
                     "old_after": None, "hosts": ["mac"], "fail": (), "tty": True, "host_out": {}, **have}

    def tty(self):
        return self.have["tty"]

    def ask(self, question):
        self.questions.append(question)
        return self.answers.pop(0) if self.answers else False

    def version(self):
        return self.have["own"]["installed"]

    def self_state(self):
        return dict(self.have["own"])

    def self_update(self, say):
        self.calls.append(("self",))
        if "self" in self.have["fail"]:
            raise ValueError("the signature is BAD")
        return ("0.2.86", "0.2.87") if self.have["own"]["newer"] else None

    def hand_over(self, argv, old):
        self.calls.append(("hand-over", tuple(argv), old))
        if "hand-over" in self.have["fail"]:
            raise OSError("no such file")

    def refresh(self):
        self.calls.append(("refresh",))
        return list(self.have["problems"])

    def outdated_items(self):
        return [dict(item) for item in self.have["items"]]

    def take(self, items, say):
        self.calls.append(("take", tuple(item["name"] for item in items)))
        failed = [item["name"] for item in items if item["name"] in self.have["fail"]]
        return {"mcp": {"updated": [i["name"] for i in items if i["kind"] == "mcp" and i["name"] not in failed]},
                "toolchains": {"updated": [f"{i['name']}@2" for i in items if i["kind"] == "toolchain"]},
                "errors": [f"{name}: pulling failed" for name in failed]}

    def restart_mcp(self, name, say):
        self.calls.append(("mcp restart", name))
        return {"restarted": [name], "not_restarted": []}

    def used(self):
        return ua.used_targets(self.have["records"])

    def podman(self):
        return self.have.get("podman", True)

    def image_rows(self):
        return rows(**self.have["rows"])

    def present(self, image):
        return image in {ua.PARTS.get(name) for name in self.have["present"]}

    def artex_stale(self):
        return True

    def variant_name(self, name, agent):
        return name

    def build(self, args):
        self.calls.append(("build", *args))
        return 1 if args[-1] in self.have["fail"] or args[0] in self.have["fail"] else 0

    def old_sessions(self):
        built = any(call[0] == "build" for call in self.calls)
        return list(self.have["old_after"] if built and self.have["old_after"] is not None else self.have["old"])

    def restart(self, name):
        self.calls.append(("restart", name))
        return (1, "its new start failed: no room") if name in self.have["fail"] else (0, "")

    def hosts(self):
        return list(self.have["hosts"])

    def host_update(self, name):
        self.calls.append(("host update", name))
        if f"host:{name}" in self.have["fail"]:
            return {"error": "ssh: no route", "after": None, "changed": False}
        return {"error": None, "before": "0.2.86", "after": "0.2.87", "changed": True}

    def host_run(self, name, args, timeout=None):
        self.calls.append(("host run", name, *args))
        return self.have["host_out"].get((name, args[0] if args[0] != "update" else
                                          "dry" if "--dry-run" in args else "all"), (1, "", "unknown option --all"))


OLD_A = {"name": "a", "kind": "session", "images": ["localhost/claude-sandbox:latest"], "restartable": True}
RADARE = {"kind": "mcp", "name": "radare2", "what": "image 111 -> 222"}
JDK = {"kind": "toolchain", "name": "jdk", "what": "17.0.20 -> 17.0.21"}


def go(fake, *argv, environ=None):
    out, err = [], []
    status = ua.main(["--all", *argv], out=out.append, err=err.append, machine=fake, environ=environ or {})
    return status, "\n".join(out), "\n".join(err)


def test_the_plan_is_shown_and_asked_once_and_no_changes_nothing():
    fake = Fake(items=[RADARE], records=[start("a", "claude", state="running")], rows={"claude": "rebuild"})
    status, out, err = go(fake)
    assert status == 0 and fake.questions == ["Do all of this now?"], "one question for the whole run"
    assert "0.2.86 -> 0.2.87" in out and "MCP server radare2" in out and "claude: " in out and "nothing changed" in out
    assert [call[0] for call in fake.calls] == ["refresh"], "a no: only what was read"


def test_dry_run_only_shows_the_plan_and_asks_nothing():
    fake = Fake(items=[RADARE], records=[start("a", "claude")], rows={"claude": "rebuild"}, tty=False)
    status, out, _ = go(fake, "--dry-run")
    assert status == 0 and fake.questions == [] and [call[0] for call in fake.calls] == ["refresh"]
    assert "1. sandbox-ai" in out and "2. catalogs" in out and "3. images" in out and "4. restart" in out


def test_without_a_terminal_it_asks_for_yes_and_changes_nothing():
    fake = Fake(tty=False)
    status, _, err = go(fake)
    assert status == 1 and "--yes" in err and fake.calls == []


def test_sandbox_ai_first_and_the_new_version_does_the_rest():
    fake = Fake(items=[RADARE], records=[start("a", "claude")], rows={"claude": "rebuild"})
    status, out, _ = go(fake, "--yes", "--newest")
    assert status == 0 and fake.questions == []
    assert fake.calls == [("refresh",), ("self",), ("hand-over", ("--all", "--yes", "--newest"), "0.2.86")], \
        "nothing is built by the old version: the new one gets the same command"


def test_the_new_version_goes_on_without_asking_again_in_the_order_of_the_steps():
    fake = Fake(own={"can": True, "installed": "0.2.87", "available": "0.2.87", "newer": False, "error": None,
                      "way": "sandbox-ai update", "kind": "user"},
                items=[RADARE, JDK], records=[start("a", "claude", "--browser", state="running"), start("b", "codex")],
                rows={"claude": "rebuild", "codex": "current"}, present=("browser",), old_after=[OLD_A])
    fake.answers = [True]
    status, out, _ = go(fake, environ={ua.AFTER: "0.2.86"})
    assert status == 0, out
    assert fake.calls == [("refresh",), ("take", ("radare2", "jdk")), ("build", "claude"),
                          ("build", "browser", "--no-cache"), ("restart", "a")]
    assert len(fake.questions) == 1 and fake.questions[0].startswith("Restart it now"), "the plan was agreed to before"
    steps = [line for line in out.splitlines() if "step " in line]
    assert [line.split(":")[1].strip() for line in steps][:2] == ["step 1 of 4", "step 2 of 4"]
    assert "updated: sandbox-ai (0.2.86 -> 0.2.87 installed); radare2; jdk; image claude; image browser; " \
           "restart of a" in out


def up_to_date(**have):
    return Fake(own={"can": True, "installed": "0.2.87", "available": "0.2.87", "newer": False, "error": None,
                      "way": "sandbox-ai update", "kind": "user"}, **have)


def test_the_restart_is_asked_once_and_yes_and_no_restart_do_not_ask():
    have = {"records": [start("a", "claude", state="running")], "rows": {"claude": "rebuild"}, "old_after": [OLD_A]}
    fake = up_to_date(**have)
    fake.answers = [True, False]
    status, out, _ = go(fake)
    assert status == 0 and len(fake.questions) == 2 and ("restart", "a") not in fake.calls
    assert "left: restart of a (not restarted (your answer))" in out, "up to date is not 'left'"
    fake = up_to_date(**have)
    assert go(fake, "--yes")[0] == 0 and fake.questions == [] and ("restart", "a") in fake.calls
    fake = up_to_date(**have)
    status, out, _ = go(fake, "--yes", "--no-restart")
    assert status == 0 and ("restart", "a") not in fake.calls and "sandbox-ai resume a --restart" in out


def test_a_run_in_its_own_terminal_is_named_and_left():
    fake = up_to_date(old=[{**OLD_A, "name": "fg", "kind": "run", "restartable": False}])
    status, out, _ = go(fake, "--yes")
    assert status == 0 and "restart of fg (it runs in a terminal of its own" in out
    assert not [call for call in fake.calls if call[0] == "restart"]


def test_a_step_that_fails_is_said_first_and_the_others_still_run():
    fake = up_to_date(items=[RADARE, JDK], records=[start("a", "claude"), start("b", "codex")],
                      rows={"claude": "rebuild", "codex": "rebuild"}, fail=("radare2", "claude"))
    status, out, err = go(fake, "--yes")
    assert status == 1
    assert ("build", "codex") in fake.calls, "the build after the one that failed"
    assert "error: radare2 failed: radare2: pulling failed" in err and "error: image claude failed" in err
    assert "updated: jdk; image codex" in out


def test_sandbox_ai_itself_failing_leaves_the_rest_to_this_version():
    fake = Fake(records=[start("a", "claude")], rows={"claude": "rebuild"}, fail=("self",))
    status, out, err = go(fake, "--yes")
    assert status == 1 and ("build", "claude") in fake.calls and "the signature is BAD" in err
    assert not [call for call in fake.calls if call[0] == "hand-over"]


def test_a_new_version_that_cannot_be_started_stops_before_anything_is_built():
    fake = Fake(records=[start("a", "claude")], rows={"claude": "rebuild"}, fail=("hand-over",))
    status, _, err = go(fake, "--yes")
    assert status == 1 and "run sandbox-ai update --all again" in err
    assert not [call for call in fake.calls if call[0] == "build"]


def test_a_copy_that_does_not_replace_itself_is_said_and_the_rest_runs():
    fake = Fake(own={"can": False, "installed": "0.2.87", "available": None, "newer": False, "error": None,
                      "way": "git pull, then ./install.sh --from .", "kind": "checkout"},
                records=[start("a", "claude")], rows={"claude": "rebuild"})
    status, out, _ = go(fake, "--yes")
    assert status == 0 and "not updated here: git pull" in out and ("build", "claude") in fake.calls


def test_json_is_one_document_and_needs_yes_or_dry_run():
    fake = up_to_date(items=[RADARE], records=[start("a", "claude", state="running")], rows={"claude": "rebuild"},
                      old_after=[OLD_A])
    status, _, err = go(fake, "--json")
    assert status == 1 and "--yes" in err and "--dry-run" in err
    status, out, err = go(fake, "--dry-run", "--json")
    plan = json.loads(out)["plan"]
    assert status == 0 and plan["images"]["build"][0]["args"] == ["claude"] and plan["self"]["do"] is False
    assert plan["catalogs"]["items"][0]["name"] == "radare2" and plan["restart"]["running"] == ["a"]
    status, out, err = go(fake, "--yes", "--no-restart", "--json")
    done = json.loads(out)
    assert status == 0 and done["ok"] is True and done["updated"] == ["radare2", "image claude"]
    assert done["restart"]["pending"] == [{**OLD_A, "host": None}], "the app asks about these itself"
    assert "step 3 of 4: images: building claude" in err, "the progress beside the document"


HOST_PLAN = {"plan": {"self": {"what": "0.2.87 is up to date"}, "catalogs": {"items": [], "problems": [],
                                                                               "instances": []},
                      "images": {"build": [{"label": "codex", "why": "its base image was rebuilt",
                                            "used_by": ["m1"]}], "left": [], "note": None},
                      "restart": {"mode": "ask", "running": ["m1"], "old": []}, "hosts": []}}
HOST_DONE = {"results": [{"step": "images", "name": "codex", "status": "updated", "detail": "its base"},
                         {"step": "catalogs", "name": "binwalk", "status": "failed", "detail": "pulling failed"}],
             "restart": {"pending": [{"name": "m1", "kind": "session", "images": ["x"], "restartable": True}]}}


def test_hosts_get_their_own_update_then_their_own_update_all_and_one_restart_question():
    fake = up_to_date(records=[start("a", "claude", state="running")], rows={"claude": "rebuild"}, old_after=[OLD_A],
                      host_out={("mac", "dry"): (0, json.dumps(HOST_PLAN), ""),
                                ("mac", "all"): (1, json.dumps(HOST_DONE), ""), ("mac", "resume"): (0, "", "")})
    fake.answers = [True, True]
    status, out, err = go(fake, "--hosts", "mac", "--newest")
    assert status == 1, "the host's failed step fails the run"
    assert "4. hosts       mac: its own update, then:" in out and "codex: its base image was rebuilt" in out
    assert "5. restart     asked after the builds: a, mac: m1" in out, "the hosts' starts are in the one question"
    assert fake.calls[-5:] == [
        ("build", "--newest", "claude"), ("host update", "mac"),
        ("host run", "mac", "update", "--all", "--yes", "--no-restart", "--json", "--newest"),
        ("restart", "a"), ("host run", "mac", "resume", "m1", "--restart")]
    assert len(fake.questions) == 2 and "Restart them now" in fake.questions[1]
    assert "error: host mac: binwalk failed: pulling failed" in err
    assert "host mac: sandbox-ai" in out and "host mac: image codex" in out and "restart of mac: m1" in out


def test_hosts_all_and_a_host_that_is_not_in_the_list():
    fake = up_to_date(hosts=["mac", "nas"])
    status, out, _ = go(fake, "--dry-run", "--hosts")
    assert status == 0 and "mac: its sandbox-ai is updated first" in out and "nas: " in out
    status, _, err = go(fake, "--dry-run", "--hosts", "mac,nope")
    assert status == 1 and "no host nope" in err


def test_a_host_that_cannot_be_reached_is_an_error_of_its_own():
    fake = up_to_date(fail=("host:mac",))
    status, _, err = go(fake, "--yes", "--hosts", "mac")
    assert status == 1 and "host mac: sandbox-ai failed: ssh: no route" in err


def test_a_host_whose_copy_does_not_replace_itself_is_left_and_its_images_are_still_built():
    fake = up_to_date(host_out={("mac", "all"): (0, json.dumps({**HOST_DONE, "results": HOST_DONE["results"][:1],
                                                               "restart": {"pending": []}}), "")})
    fake.host_update = lambda name: {"error": "mac: sandbox-ai there is a checkout (/src): update it with git there "
                                              "(git pull)", "after": None, "changed": False}
    status, out, err = go(fake, "--yes", "--hosts", "mac")
    assert status == 0, err
    assert "left: host mac: sandbox-ai (sandbox-ai there is a checkout (/src)" in out and "host mac: image codex" in out


def test_no_podman_no_images_and_a_catalog_that_was_not_read_is_a_failure():
    fake = up_to_date(podman=False, problems=["MCP catalog: bad signature"], items=[JDK])
    status, out, err = go(fake, "--yes")
    assert status == 1 and "no Podman here" in out and "not read: MCP catalog: bad signature" in err
    assert ("take", ("jdk",)) in fake.calls


def test_yes_and_dry_run_contradict_each_other():
    status, _, err = go(Fake(), "--yes", "--dry-run")
    assert status == 1 and "one of them" in err


# -- the real command --

def session(host, name, agent, options):
    folder = Path(host.env["XDG_STATE_HOME"]) / "sandbox-ai" / "sessions" / name
    folder.mkdir(parents=True)
    (folder / "session.json").write_text(json.dumps({
        "agent": agent, "options": options, "workspace": str(host.home), "created": "2026-12-01T10:00:00",
        "detach": True, "keep": True}))


def test_the_real_command_plans_only_the_images_in_use(tmp_path):
    host = Host(tmp_path / "h")
    host.add_image("localhost/claude-sandbox:latest", "localhost/codex-sandbox:latest",
                   "localhost/sandbox-ai-browser:latest", "localhost/sandbox-ai-cairn:latest")
    session(host, "web", "claude", ["--browser", "--keep-home"])
    done = host.run("update", "--all", "--dry-run", "--json", timeout=180)
    assert done.returncode == 0, done.stdout + done.stderr
    plan = json.loads(done.stdout)["plan"]
    assert plan["self"]["do"] is False and "git" in plan["self"]["what"], "a checkout is git's to update"
    assert [entry["args"] for entry in plan["images"]["build"]] == [["browser", "--no-cache"]], plan["images"]
    named = json.dumps(plan["images"])
    assert "codex" not in named and "cairn" not in named, "built here, used by no start: left alone"
    shown = host.run("update", "--all", "--dry-run", timeout=180)
    assert shown.returncode == 0 and "3. images      browser: always the newest browser (used by web)" in shown.stdout
    assert not host.builds(), "a dry run builds nothing"


def test_the_real_command_builds_what_it_planned_and_says_how_it_ended(tmp_path):
    host = Host(tmp_path / "h")
    host.add_image("localhost/claude-sandbox:latest", "localhost/sandbox-ai-browser:latest")
    session(host, "web", "claude", ["--browser", "--keep-home"])
    (tmp_path / "registry.json").write_text(json.dumps(["docker.io/library/debian:bookworm-slim"]))
    host.env["FAKE_PODMAN_REGISTRY"] = str(tmp_path / "registry.json")
    done = host.run("update", "--all", "--yes", "--json", timeout=300)
    result = json.loads(done.stdout)
    assert done.returncode == 0 and result["updated"] == ["image browser"], done.stdout + done.stderr
    builds = host.builds()
    assert len(builds) == 1 and "--no-cache" in builds[0] and "localhost/sandbox-ai-browser:latest" in builds[0]
    host.env["FAKE_PODMAN_BUILD_FAIL"] = "1"
    failed = host.run("update", "--all", "--yes", timeout=300)
    assert failed.returncode == 1 and "error: image browser failed" in failed.stderr, failed.stdout + failed.stderr


def test_the_help_and_the_completion_know_it(tmp_path):
    host = Host(tmp_path / "h")
    page = host.run("update", "--help", timeout=60).stdout
    for option in ("--all", "--dry-run", "--newest", "--no-restart", "--hosts"):
        assert option in page, option
    offered = host.run("__complete", "--", "update", "--", timeout=60).stdout
    assert "--all" in offered and "--no-restart" in offered, offered


# -- this machine's own answers (update_all.Machine) --

def test_the_hand_over_starts_the_installations_new_version_with_the_same_words(tmp_path, monkeypatch):
    machine = ua.Machine()
    updates = ua.load_module("updates")
    data = tmp_path / "data"
    monkeypatch.setattr(updates, "installation", lambda here=None: {"kind": "user", "tree": str(data / "versions/1"),
                                                                    "data": str(data), "prefix": None,
                                                                    "package": None})
    started = []
    monkeypatch.setattr(ua.os, "execve", lambda path, argv, env: started.append((path, argv, env[ua.AFTER])))
    machine.hand_over(["--all", "--yes", "--hosts", "mac"], "0.2.86")
    path, argv, after = started[0]
    assert argv[1:] == ["-I", str(data / "current" / "sandbox" / "main.py"), "update", "--all", "--yes", "--hosts",
                        "mac"], "current/, never the version that was replaced"
    assert path == sys.executable and after == "0.2.86"


def test_a_copy_that_cannot_replace_itself_is_not_asked_of_the_release_source(monkeypatch):
    updates = ua.load_module("updates")
    monkeypatch.setattr(updates, "check", lambda *a, **k: pytest.fail("no network for a checkout"))
    state = ua.Machine().self_state()
    assert state["can"] is False and "git" in state["way"] and state["newer"] is False


def test_the_self_update_is_the_signed_one_also_while_something_runs(monkeypatch):
    updates = ua.load_module("updates")
    asked = []
    monkeypatch.setattr(updates, "install_now", lambda **kw: asked.append(kw) or ("0.2.86", "0.2.87"))
    monkeypatch.setattr(updates, "sync_packages_along", lambda *a, **k: asked.append("packages"))
    assert ua.Machine().self_update(print) == ("0.2.86", "0.2.87")
    assert asked[0]["while_running"] is True and set(asked[0]) == {"while_running", "out"}, \
        "updates.install_now: downloaded, SHA256SUMS and the signature checked, never --allow-unsigned"
    assert "packages" in asked, "the package guard's copy goes along, as with sandbox-ai update"


def test_the_new_version_really_goes_on_after_the_hand_over(tmp_path):
    """The real exec: this process becomes `sandbox-ai update --all ...` of the installation, told the version
    before - it does not update itself again and does not ask again."""
    host = Host(tmp_path / "h")
    code = ("import importlib.util, sys\n"
            f"spec = importlib.util.spec_from_file_location('u', {str(ROOT / 'sandbox' / 'update_all.py')!r})\n"
            "u = importlib.util.module_from_spec(spec); spec.loader.exec_module(u)\n"
            "u.Machine().hand_over(['--all', '--json'], '0.0.1')\n")
    import subprocess
    done = subprocess.run([sys.executable, "-c", code], env=host.env, capture_output=True, text=True, timeout=180,
                          stdin=subprocess.DEVNULL)
    assert done.returncode == 0, done.stdout + done.stderr
    result = json.loads(done.stdout)
    assert result["plan"]["self"] == {"do": False, "done": True, "installed": result["plan"]["version"],
                                      "from": "0.0.1", "what": f"0.0.1 -> {result['plan']['version']} installed"}
    assert result["results"][0]["status"] == "updated" and result["ok"] is True


def test_the_restart_is_resume_restart_without_a_terminal(monkeypatch):
    ran = []

    def run(argv, **kw):
        ran.append((argv, kw))
        return type("Done", (), {"returncode": 3, "stdout": "", "stderr": "a: its new start failed\n"})()
    machine = ua.Machine(run=run)
    assert machine.restart("a") == (3, "a: its new start failed")
    argv, kw = ran[0]
    assert argv[-3:] == ["resume", "a", "--restart"] and kw["stdin"] == ua.subprocess.DEVNULL, \
        "no terminal: nothing is attached"

"""sandbox-ai outdated: the images it names are taken by --update too (the user, 2026-12-25, on 0.2.86: "Neue Updates
-> und dennoch kann ich nicht erfolgreich sagen jetzt aktualisieren").

What was wrong: `outdated` listed twelve images "built from another Containerfile ... - sandbox-ai build claude", and
`outdated --update` (the app's Update all…, the web's) took MCP servers and toolchains only: an image was "only
named", so with images alone nothing could be updated and the list never became empty. The sentence was English
only (no code for the app and the web to word it in their language). And every image counted as built from another
Containerfile once ANOTHER agent got rows in the telemetry guard all of them copy in (0.2.83: ZCode's).

Now: --update builds each named image again (`sandbox-ai build`, one after the other, update --all's own build),
says each result, names the starts that still run the image from before, and reads the list again; each item
carries a code and parameters; of a file with a row per agent only that agent's rows count for its image.
"""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from live_fakes import Host  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


o = load("sandbox_outdated_images_test", "outdated.py")
images = o.load_module("images")


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    for variable, folder in (("XDG_STATE_HOME", "state"), ("XDG_CONFIG_HOME", "cfg"), ("XDG_DATA_HOME", "data"),
                             ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(variable, str(tmp_path / folder))


class Machine:
    """update_all.Machine, as far as a build goes."""

    def __init__(self, failing=(), old=()):
        self.failing, self.old, self.built = set(failing), list(old), []

    def build(self, args):
        self.built.append(list(args))
        return 1 if args[-1] in self.failing else 0

    def old_sessions(self):
        return self.old


def image(name, code="image-rebuild", build=None):
    return o.item("image", name, o.IMAGE_WHY["rebuild"], f"sandbox-ai build {name}", f"image:{name}:rebuild:abc",
                  status="rebuild", code=code, build=build or [name])


# --- taking it -------------------------------------------------------------------------------------------------------

def test_update_builds_each_named_image_one_after_the_other_and_says_each_result():
    machine, said = Machine(), []
    items = [image("claude"), image("codex"), image("tor", build=["--variant", "tor"])]
    done = o.apply(items, yes=True, out=said.append, machine=machine)
    assert machine.built == [["claude"], ["codex"], ["--variant", "tor"]]
    assert [(row["name"], row["status"]) for row in done["images"]] == \
        [("claude", "updated"), ("codex", "updated"), ("tor", "updated")] and done["errors"] == []
    assert any("image 1 of 3: building claude (sandbox-ai build claude)" in line for line in said), said
    assert any("image 3 of 3: tor built" in line for line in said), "progress: a build takes minutes"
    assert o.taken_names(done) == ["image claude", "image codex", "image tor"]


def test_a_build_that_fails_is_an_error_and_the_others_are_still_built():
    machine = Machine(failing={"codex"})
    done = o.apply([image("claude"), image("codex"), image("qwen")], yes=True, out=lambda text: None, machine=machine)
    assert machine.built == [["claude"], ["codex"], ["qwen"]]
    assert [row["status"] for row in done["images"]] == ["updated", "failed", "updated"]
    assert done["errors"] == ["image codex: sandbox-ai build codex ended with 1 (said above)"]


def test_the_starts_that_still_run_the_image_from_before_are_named_and_keep_it():
    machine, said = Machine(old=[{"name": "web", "kind": "session", "images": ["localhost/claude-sandbox"],
                                  "restartable": True}]), []
    done = o.apply([image("claude")], yes=True, out=said.append, machine=machine)
    assert done["running"] == [{"name": "web", "kind": "session", "restartable": True}]
    assert any("still on the image from before until restarted: web" in line for line in said), said


def test_without_yes_it_is_asked_once_for_all_images_and_no_leaves_them():
    machine, asked = Machine(), []
    done = o.apply([image("claude"), image("codex")], yes=False, ask=lambda text: asked.append(text) or False,
                   out=lambda text: None, machine=machine)
    assert len(asked) == 1 and "claude, codex" in asked[0] and machine.built == []
    assert [row["status"] for row in done["images"]] == ["left", "left"] and done["errors"] == []
    done = o.apply([image("claude")], yes=False, ask=lambda text: True, out=lambda text: None, machine=machine)
    assert machine.built == [["claude"]] and done["images"][0]["status"] == "updated"


def test_an_item_of_an_older_sandbox_ai_is_built_by_its_command():
    old = {key: value for key, value in image("tor").items() if key != "build"}
    old["command"] = "sandbox-ai build --variant tor"
    assert o.build_args(old) == ["--variant", "tor"] and o.build_args(image("claude")) == ["claude"]


# --- what an item says: a code and parameters, never only an English sentence ---------------------------------------

def test_every_image_item_carries_its_code_its_build_and_the_count_is_the_lines(monkeypatch):
    labels = {"claude": {images.BUILD_HASH_LABEL: "0" * 64}, "codex": {images.BUILD_HASH_LABEL: "1" * 64}}

    def podman(argv, **kwargs):
        name = argv[-1]
        agent = name.split("/")[-1].split("-sandbox")[0]
        if "inspect" in argv and agent in labels and name.endswith("-sandbox:latest"):
            return subprocess.CompletedProcess(argv, 0, json.dumps([{"Id": "f" * 64, "Labels": labels[agent]}]), "")
        return subprocess.CompletedProcess(argv, 1, "", "no such image")
    monkeypatch.setattr(o, "podman_there", lambda: True)
    found = o.collect(run=podman)
    assert [(i["name"], i["code"], i["params"], i["build"]) for i in found["items"]] == \
        [("claude", "image-rebuild", {}, ["claude"]), ("codex", "image-rebuild", {}, ["codex"])]
    assert all(i["code"] in o.WHAT_CODES for i in found["items"])
    lines = o.text_lines(found)
    assert found["count"] == len(found["items"]) == 2 and lines[0].startswith("2 outdated; ")
    assert sum(1 for line in lines if line.startswith("  image")) == found["count"], "the count is the lines"
    assert set(o.IMAGE_CODE.values()) <= set(o.WHAT_CODES)


# --- why an image counts as built from other files -----------------------------------------------------------------

GUARD = '''"""The guard of {doc}."""
import os
NAMES = {{"claude": "Claude Code", "codex": "Codex"{names}}}
KINDS = {{"claude": "exec", "codex": "node"{kinds}}}
BUN = ({bun})
PINS = {{
    # Claude Code: its switches
    "claude": {{"DISABLE_TELEMETRY": "{claude}"}},{pins}
}}
OTHER = {{"DO_NOT_TRACK": "1"}}


def run(agent):
    """Runs {doc}."""
    return NAMES[agent], PINS.get(agent){code}
'''


def guard(doc="two agents", names="", kinds="", bun="", pins="", claude="1", code=""):
    return GUARD.format(doc=doc, names=names, kinds=kinds, bun=bun, pins=pins, claude=claude, code=code).encode()


def test_another_agents_rows_in_a_shared_table_are_not_what_an_image_is_built_from():
    before = guard()
    added = guard(doc="three agents: ZCode too", names=',\n         "zcode": "ZCode"', kinds=', "zcode": "node"',
                  bun='"zcode",', pins='\n    # ZCode 4.0.0: its OpenTelemetry export\n    "zcode": {"Z": "false"},')
    assert images.agent_view(added, "claude") == images.agent_view(before, "claude"), "nothing of claude's changed"
    assert images.agent_view(added, "codex") == images.agent_view(before, "codex")
    assert images.agent_view(added, "zcode") != images.agent_view(before, "zcode"), "its own rows count"
    assert images.agent_view(guard(claude="0"), "claude") != images.agent_view(before, "claude"), "its own row"
    assert images.agent_view(guard(claude="0"), "codex") == images.agent_view(before, "codex")
    assert images.agent_view(guard(code=", os.getpid()"), "claude") != images.agent_view(before, "claude"), "code"
    other = before.replace(b'"DO_NOT_TRACK": "1"', b'"DO_NOT_TRACK": "0"')
    assert images.agent_view(other, "claude") != images.agent_view(before, "claude"), "a table of no agent counts"
    assert images.agent_view(b"def broken(:\n", "claude") == b"def broken(:\n", "not readable: the whole file counts"


def test_the_build_hash_of_an_image_follows_its_own_rows_of_the_telemetry_guard(tmp_path):
    for name in ("Containerfile.claude", "telemetry_guard.py", "agent_cli_contract.py"):
        (tmp_path / name).write_bytes((ROOT / "sandbox" / name).read_bytes())
    own = images.build_hash("claude", tmp_path)
    assert own == images.build_hash("claude"), "the same from a copy"
    text = (tmp_path / "telemetry_guard.py").read_text()
    assert '"zcode": "ZCode"' in text and '"claude": "Claude Code"' in text
    (tmp_path / "telemetry_guard.py").write_text(text.replace('"zcode": "ZCode"', '"zcode": "ZCode 5"'))
    assert images.build_hash("claude", tmp_path) == own, "another agent's row: this image is as it was built"
    (tmp_path / "telemetry_guard.py").write_text(text.replace('"claude": "Claude Code"', '"claude": "Claude"'))
    assert images.build_hash("claude", tmp_path) != own, "its own row: a rebuild"
    (tmp_path / "telemetry_guard.py").write_text(text)
    (tmp_path / "agent_cli_contract.py").write_text("# changed\n")
    assert images.build_hash("claude", tmp_path) != own, "a file it copies in whole counts whole"
    (tmp_path / "Containerfile.claude").write_text("FROM scratch\n")
    assert images.build_hash("claude", tmp_path) != own


def test_zcodes_rows_of_0_2_83_left_the_other_agents_images_as_they_were():
    """The release that marked every image of the user's machine: 0.2.83's telemetry_guard.py against 0.2.81's."""
    def at(tag):
        done = subprocess.run(["git", "-C", str(ROOT), "show", f"{tag}:sandbox/telemetry_guard.py"],
                              capture_output=True, timeout=60)
        if done.returncode != 0:
            pytest.skip(f"no {tag} in this checkout")
        return done.stdout
    old, new = at("v0.2.81"), at("v0.2.83")
    assert old != new
    for agent in ("claude", "codex", "opencode", "opencode2", "dsh", "qwen", "goose", "openhands", "nanobot", "letta",
                  "pi"):
        assert images.agent_view(old, agent) == images.agent_view(new, agent), agent
    assert images.agent_view(old, "zcode") != images.agent_view(new, "zcode")


# --- end to end through ./sandbox-ai --------------------------------------------------------------------------------

def test_e2e_update_rebuilds_the_stale_image_and_the_list_is_empty_afterwards(tmp_path):
    host = Host(tmp_path / "h")
    host.add_image("localhost/claude-sandbox:latest", labels={"sandbox-ai.build-hash": "0" * 64})
    listed = host.run("outdated", "--json", timeout=120)
    assert listed.returncode == 0, listed.stderr
    found = json.loads(listed.stdout)
    assert [(i["kind"], i["name"], i["code"], i["build"]) for i in found["items"]] == \
        [("image", "claude", "image-rebuild", ["claude"])] and found["count"] == 1
    text = host.run("outdated", timeout=120)
    assert "1 outdated; " in text.stdout and "Take them: sandbox-ai outdated --update --yes" in text.stdout, \
        text.stdout + text.stderr  # (no terminal: the one flag is named; on a terminal it asks)
    refused = host.run("outdated", "--update", timeout=120)
    assert refused.returncode != 0 and "give --yes" in refused.stderr and not host.builds(), refused.stderr
    left = host.run("outdated", "--update", "--yes", "--no-images", "--json", timeout=120)
    assert left.returncode == 0 and not host.builds(), "--no-images: none is built"
    taken = host.run("outdated", "--update", "--yes", "--json", timeout=600)
    assert taken.returncode == 0, taken.stdout + taken.stderr
    result = json.loads(taken.stdout)
    assert [(row["name"], row["status"]) for row in result["done"]["images"]] == [("claude", "updated")]
    assert result["items"] == [] and result["count"] == 0, "the list was read again: nothing is left"
    assert [i["name"] for i in result["before"]] == ["claude"]
    assert "image 1 of 1: building claude (sandbox-ai build claude)" in taken.stderr, "progress on standard error"
    assert any("localhost/claude-sandbox:latest" in " ".join(call) for call in host.builds())
    again = host.run("outdated", timeout=120)
    assert "Nothing outdated" in again.stdout and "Take them" not in again.stdout
    assert json.loads(host.run("outdated", "--json", timeout=120).stdout)["items"] == []


def test_e2e_a_build_that_fails_is_said_and_the_image_stays_listed(tmp_path):
    host = Host(tmp_path / "h")
    host.add_image("localhost/claude-sandbox:latest", labels={"sandbox-ai.build-hash": "0" * 64})
    host.env["FAKE_PODMAN_BUILD_FAIL"] = "1"
    taken = host.run("outdated", "--update", "--yes", "--json", timeout=600)
    assert taken.returncode == 1, taken.stdout + taken.stderr
    result = json.loads(taken.stdout)
    assert [(row["name"], row["status"]) for row in result["done"]["images"]] == [("claude", "failed")]
    assert [i["name"] for i in result["items"]] == ["claude"], "still to do"
    assert "sandbox-ai outdated: image claude: sandbox-ai build claude ended with" in taken.stderr
    text = host.run("outdated", "--update", "--yes", timeout=600)
    assert text.returncode == 1 and "Updated: nothing" in text.stdout and "1 outdated; " in text.stdout


def test_the_bare_words_update_check_and_refresh_are_its_options(monkeypatch):
    """`sandbox-ai outdated update` (the word without dashes, user 2026-12-26) is `--update`, as `check` and `refresh`
    are `--check` and `--refresh` - not argparse's "unrecognized arguments"."""
    outdated = load("sandbox_ai_outdated_words", "outdated.py")
    assert outdated.parser().parse_args(outdated.words_as_options(["update", "--yes"])).update is True
    assert outdated.parser().parse_args(outdated.words_as_options(["check"])).check is True
    assert outdated.parser().parse_args(outdated.words_as_options(["refresh", "--json"])).refresh is True
    seen = []
    monkeypatch.setattr(outdated, "parser", lambda real=outdated.parser: seen.append(1) or real())
    with pytest.raises(SystemExit):
        outdated.main(["update", "--help"], out=lambda line: None)
    assert seen

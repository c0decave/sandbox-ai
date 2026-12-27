"""Your own image recipes (~/.config/sandbox-ai/images/recipes/NAME.json): what `sandbox-ai images recipe NAME --from AGENT`
makes besides sandbox-ai's own (media, dev, ...). A preset names a variant with --image-variant; a start that lacks it
offers its recipe (the plan's fix: images recipe NAME --from AGENT, then the build) - for yours as for sandbox-ai's,
so that "Fix all" makes and builds it (user, 2026-11-30: the private presets run out of the box, or sandbox-ai fixes
them on asking). A recipe of yours is a small JSON file: what it adds (apt, npm, pip), the files it copies in (absolute
sources), recipes it includes, a Containerfile fragment."""
import importlib.util
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

import live_fakes as F  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("images_user_recipes", ROOT / "sandbox/images.py")
im = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(im)


@pytest.fixture(autouse=True)
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    (tmp_path / "state" / "sandbox-ai").mkdir(parents=True)
    (tmp_path / "state" / "sandbox-ai" / "exposed.json").write_text("[]")
    return tmp_path


def write(config, name, document):
    folder = config / "config" / "sandbox-ai" / "images" / "recipes"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.json").write_text(document if isinstance(document, str) else json.dumps(document))


def tool(config):
    path = config / "tools" / "site-index"
    path.parent.mkdir(exist_ok=True)
    path.write_text("#!/bin/sh\necho crawled\n")
    return path


def test_a_recipe_of_yours_is_listed_with_sandbox_ais_own_and_makes_its_variant(config):
    path = tool(config)
    write(config, "crawl-lab", {"description": "crawl tools", "apt": ["httrack", "sqlite3"], "pip": ["tldextract"],
                                "files": [{"source": str(path), "target": "/usr/local/bin/site-index", "mode": "0755"}],
                                "fragment": "RUN echo crawl-lab"})
    assert "crawl-lab" in im.all_recipes() and "media" in im.all_recipes()
    assert im.all_recipes()["crawl-lab"]["description"] == "crawl tools"
    lines = []
    assert im.main(["recipe", "crawl-lab", "--from", "opencode"], out=lines.append) == 0
    assert "sandbox-ai build crawl-lab" in lines[-1] and "--image-variant crawl-lab" in lines[-1]
    folder = im.config_root() / "variants" / "opencode" / "crawl-lab"
    document = json.loads((folder / "image.json").read_text())
    assert document["apt"] == ["httrack", "sqlite3"] and document["pip"] == ["tldextract"]
    assert (folder / "files" / "site-index").read_text() == path.read_text()
    assert document["files"] == [{"source": "site-index", "target": "/usr/local/bin/site-index", "mode": "0755"}]
    assert "RUN echo crawl-lab" in (folder / im.FRAGMENT).read_text()
    assert im.errors(im.check(*im.load("crawl-lab@opencode"))) == []


def test_a_recipe_of_yours_may_include_the_others(config):
    write(config, "dev-more", {"description": "dev and sound", "includes": ["dev"], "apt": ["pulseaudio"]})
    parts = im.recipe_parts("dev-more")
    assert "podman" in parts["apt"] and parts["apt"][-1] == "pulseaudio"
    write(config, "loop-a", {"description": "a", "includes": ["loop-b"]})
    write(config, "loop-b", {"description": "b", "includes": ["loop-a"]})
    with pytest.raises(ValueError, match="includes itself"):
        im.recipe_parts("loop-a")


@pytest.mark.parametrize("document,reason", [
    ('{"description": "x", "colour": "red"}', "unknown key 'colour'"),
    ('{"apt": ["curl"]}', "needs a description"),
    ('{"description": "x", "apt": ["Not A Package!"]}', "apt package 'Not A Package!'"),
    ('{"description": "x", "files": [{"source": "relative/file", "target": "/opt/x"}]}', "absolute"),
    ('{"description": "x", "includes": ["nowhere"]}', "includes the recipe nowhere"),
    ('[1, 2]', "JSON object"),
    ('not json', "not JSON"),
])
def test_a_recipe_that_is_wrong_is_refused_with_its_reason_and_the_others_stay(config, document, reason):
    write(config, "bad-one", document)
    write(config, "good-one", {"description": "fine", "apt": ["curl"]})
    assert "bad-one" not in im.all_recipes() and "good-one" in im.all_recipes()
    problems = im.user_recipe_problems()
    assert reason in problems["bad-one"], problems
    with pytest.raises(ValueError, match=reason.replace("(", r"\(")) as caught:
        im.recipe("bad-one", "claude")
    assert "bad-one.json" in str(caught.value)


def test_a_file_a_recipe_copies_in_never_lies_where_a_sandbox_can_write(config):
    """What goes into an image is not what an agent wrote: a source inside a workspace (a folder sandboxes could write)
    is refused, as `images extend --add-file` refuses it."""
    path = tool(config)
    (config / "state" / "sandbox-ai" / "exposed.json").write_text(json.dumps([str(path.parent)]))
    write(config, "crawl-lab", {"description": "crawl tools", "files": [{"source": str(path), "target": "/opt/site-index"}]})
    with pytest.raises(ValueError, match="which a sandbox can write"):
        im.recipe("crawl-lab", "opencode")
    assert not (im.config_root() / "variants" / "opencode" / "crawl-lab").exists()


def test_a_recipe_of_yours_never_takes_the_name_of_one_of_sandbox_ais_own(config):
    write(config, "media", {"description": "mine", "apt": ["curl"]})
    assert "ffmpeg" in im.all_recipes()["media"]["apt"]
    assert "one of sandbox-ai's own" in im.user_recipe_problems()["media"]


def test_the_help_lists_your_recipes_and_a_missing_variant_names_its_recipe(config, capsys):
    write(config, "crawl-lab", {"description": "crawl tools", "apt": ["httrack"]})
    with pytest.raises(SystemExit):
        im.main(["recipe", "--help"], out=print)
    assert "crawl-lab: crawl tools" in capsys.readouterr().out
    with pytest.raises(ValueError, match="images recipe crawl-lab --from opencode"):
        im.variant_image("opencode", "crawl-lab")


def test_a_missing_variant_with_a_recipe_of_yours_is_a_fix_of_the_plan_and_fix_does_it(tmp_path):
    """The start's plan offers the recipe's make and the variant's build; --fix does both (the Fix all of the app)."""
    made = F.Host(tmp_path / "h")
    folder = made.home / ".config/sandbox-ai/images/recipes"
    folder.mkdir(parents=True)
    (folder / "crawl-lab.json").write_text(json.dumps({"description": "crawl tools", "apt": ["httrack"]}))
    done = made.run("claude", "--image-variant", "crawl-lab", "--no-tmux", "--fix-plan")
    assert done.returncode == 0, done.stderr[-2000:]
    plan = json.loads(done.stdout[done.stdout.index("{"):])
    variant = next(item for item in plan["fixes"] if item["id"] == "variant:crawl-lab")
    assert variant["verdict"] == "offered" and variant["commands"][0] == [
        "sandbox-ai", "images", "recipe", "crawl-lab", "--from", "claude"], variant
    done = made.run("claude", "--image-variant", "crawl-lab", "--no-tmux", "--fix")
    assert (made.home / ".config/sandbox-ai/images/variants/claude/crawl-lab/image.json").is_file(), done.stderr[-2000:]
    assert "localhost/claude-sandbox-crawl-lab:latest" in made.images(), made.images().keys()


def test_the_recipe_help_names_your_recipes_folder_below_home_as_tilde(tmp_path, monkeypatch):
    """`sandbox-ai images recipe --help` printed the folder in full: below a long HOME a line of more than 100 columns
    argparse cannot wrap (one word). Below HOME it is said as ~/...; elsewhere as it is."""
    home = tmp_path / ("a-rather-long-home-folder-name-" * 3)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    monkeypatch.setenv("COLUMNS", "200")
    import subprocess
    out = subprocess.run([sys.executable, str(ROOT / "sandbox/main.py"), "images", "recipe", "--help"],
                         capture_output=True, text=True, timeout=60, env={**__import__("os").environ}).stdout
    assert "~/.config/sandbox-ai/images/recipes/NAME.json" in out, out
    assert str(home) not in out and max(len(line) for line in out.splitlines()) <= 100


class Offers:
    """fixes.next_offered stood in for: what was offered, and the answers (a list of exit statuses, None = declined)."""

    def __init__(self, answers):
        self.answers, self.offered = list(answers), []

    def next_offered(self, what, command, **_):
        self.offered.append((what, list(command)))
        return self.answers.pop(0) if self.answers else None


@pytest.mark.parametrize("words", [["recipe", "gcc", "--from", "claude"], ["new", "mine", "--from", "claude"]])
def test_a_new_variant_is_built_and_started_right_here_when_said_yes(monkeypatch, words):
    """`images recipe gcc --from claude` (and `images new`) named `sandbox-ai build gcc` and the start to copy (user
    2026-12-26: "warum gibt es nicht einen befehl der das direkt macht??"): on a terminal the build is asked once and
    run here, then the start with the variant; declined, nothing runs and the lines stay for later."""
    variant = words[1]
    offers = Offers([0, 0])
    monkeypatch.setattr(im, "fixes_module", lambda: offers)
    assert im.main(words, out=lambda line: None) == 0
    assert offers.offered == [("build it", ["sandbox-ai", "build", variant]),
                              ("start claude with it", ["sandbox-ai", "claude", "--image-variant", variant])]
    offers = Offers([None])
    monkeypatch.setattr(im, "fixes_module", lambda: offers)
    assert im.main([*words[:2], "--from", "codex"], out=lambda line: None) == 0
    assert [what for what, _ in offers.offered] == ["build it"], "no start without its build"
    offers = Offers([3])
    monkeypatch.setattr(im, "fixes_module", lambda: offers)
    assert im.main([*words[:2], "--from", "opencode"], out=lambda line: None) == 3, "a failed build is the exit status"
    assert [what for what, _ in offers.offered] == ["build it"]

"""A preset value of kind "choice" (0.2.84): one of a few named options the preset offers, each standing for an option of
the start (or none). The pentest presets offer `--preset-value mode=all` (--pentest-all: every restriction of the
connection proxy lifted) beside the default "fine-grained" (their decisions per kind, as before - the human, 2026-12-19:
"the pentest presets keep the fine-grained set as default")."""
import importlib.util
import json
from pathlib import Path

import pytest
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_ai_presets_choice_test", ROOT / "sandbox/presets.py")
p = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(p)
PENTEST = ("pentest-lab", "artex-pentest", "cairn-pentest-board")
MODE = {"label": "What the connection proxy filters", "kind": "choice", "default": "fine-grained",
        "choices": {"fine-grained": {"label": "Fine-grained", "value": ""},
                    "all": {"label": "Everything allowed", "value": "--pentest-all"}}}


@pytest.fixture(autouse=True)
def own_config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))


def minimal(**fields):
    return {"format": "sandbox-ai preset", "version": 1, "id": "mine", "title": "Mine", "description": "d", **fields}


def test_a_choice_stands_for_its_option_and_the_default_for_none():
    preset = minimal(options=["{mode}", "--allow-tcp", "192.0.2.10:80"], values={"mode": MODE})
    assert p.problems(preset, "mine.json") == []
    assert p.expand(preset, {}) == ["--allow-tcp", "192.0.2.10:80"]
    assert p.expand(preset, {"mode": "fine-grained"}) == ["--allow-tcp", "192.0.2.10:80"]
    assert p.expand(preset, {"mode": "all"}) == ["--pentest-all", "--allow-tcp", "192.0.2.10:80"]
    # (after a flag that takes a value, an empty choice drops only itself)
    after = minimal(options=["--memory", "2g", "{mode}"], values={"mode": MODE})
    assert p.expand(after, {}) == ["--memory", "2g"] and p.expand(after, {"mode": "all"})[-1] == "--pentest-all"
    with pytest.raises(ValueError, match="mode is one of: fine-grained, all"):
        p.expand(preset, {"mode": "everything"})


@pytest.mark.parametrize("spec, why", [
    ({**MODE, "default": None}, "default"),
    ({**MODE, "default": "nope"}, "default"),
    ({**MODE, "choices": {"one": {"label": "One", "value": ""}}}, "choices"),
    ({**MODE, "choices": {**MODE["choices"], "bad": {"label": "B", "value": "--copy-auth"}}}, "not allowed"),
    ({**MODE, "choices": {**MODE["choices"], "two": {"label": "T", "value": "--memory 2g"}}}, "choices"),
    ({**MODE, "choices": {**MODE["choices"], "Bad Id": {"label": "B", "value": ""}}}, "choices"),
    ({**MODE, "choices": {**MODE["choices"], "nolabel": {"value": ""}}}, "choices"),
    ({"label": "x", "kind": "text", "choices": MODE["choices"]}, "choices"),
])
def test_a_choice_is_checked(spec, why):
    found = p.problems(minimal(options=["{mode}"], values={"mode": spec}), "mine.json")
    assert found and why in " ".join(found), found


def test_a_choice_stands_alone_in_its_option():
    found = p.problems(minimal(options=["--name-of={mode}"], values={"mode": MODE}), "mine.json")
    assert found and "a token of its own" in " ".join(found)


def test_describe_lists_the_choices():
    lines = []
    p.describe({**minimal(options=["{mode}"], values={"mode": MODE}), "_origin": "built-in"}, out=lines.append)
    text = " ".join(" ".join(lines).split())  # (its fields aligned, the values wrapped)
    assert "value mode What the connection proxy filters [choice: fine-grained (default) | all]" in text, text


@pytest.mark.parametrize("ident", PENTEST)
def test_the_pentest_presets_offer_mode_all_and_keep_fine_grained_as_their_default(ident):
    preset = p.catalog()[ident]
    spec = preset["values"]["mode"]
    assert spec["kind"] == "choice" and spec["default"] == "fine-grained"
    assert {name: choice["value"] for name, choice in spec["choices"].items()} == {"fine-grained": "", "all": "--pentest-all"}
    given = {"target": "192.0.2.10"}
    fine = p.expand(preset, given, extras=False)
    assert "--pentest-all" not in fine and "destructive-sql@192.0.2.10=block" in fine  # (the default: as before)
    everything = p.expand(preset, {**given, "mode": "all"}, extras=False)
    # (all: the profile's scope is the preset's target - not every host: a model provider's host the human allowed for
    # ARTEX's console is no target, its certificate never taken untrusted - ARTEX review r2, 2026-12-19)
    assert everything[:3] == ["--pentest-all", "--pentest-scope", "192.0.2.10"] and everything[3:] == fine
    if "domain" in preset["values"]:
        with_domain = p.expand(preset, {**given, "domain": "app.example.org", "mode": "all"}, extras=False)
        assert with_domain[:5] == ["--pentest-all", "--pentest-scope", "192.0.2.10", "--pentest-scope", "app.example.org"]


CHOICE_OPTIONS = {**MODE, "choices": {**MODE["choices"], "all": {
    "label": "Everything allowed", "value": "--pentest-all",
    "options": ["--pentest-scope", "{target}", "--pentest-scope", "{domain}"]}}}
TARGETS = {"target": {"label": "Target", "kind": "host"}, "domain": {"label": "Domain", "kind": "host", "optional": True}}


def test_a_choice_brings_the_options_of_its_flag_with_its_values():
    preset = minimal(options=["{mode}", "--allow-tcp", "{target}:80"], values={"mode": CHOICE_OPTIONS, **TARGETS})
    assert p.problems(preset, "mine.json") == []
    assert p.expand(preset, {"target": "192.0.2.10"}) == ["--allow-tcp", "192.0.2.10:80"]
    assert p.expand(preset, {"target": "192.0.2.10", "mode": "all"}) == [
        "--pentest-all", "--pentest-scope", "192.0.2.10", "--allow-tcp", "192.0.2.10:80"]  # (an empty value: its pair goes)


@pytest.mark.parametrize("options, why", [
    (["--copy-auth"], "--pentest-scope"),                      # only the settings of the profile its flag names
    (["--pentest-scope", "{nothing}"], "not declared"),
    (["--pentest-scope", "{mode}"], "a choice"),
    ("--pentest-scope", "choices"),
    ([], "choices"),
])
def test_the_options_of_a_choice_are_checked(options, why):
    spec = {**MODE, "choices": {**MODE["choices"], "all": {**MODE["choices"]["all"], "options": options}}}
    found = p.problems(minimal(options=["{mode}"], values={"mode": spec, **TARGETS}), "mine.json")
    assert found and why in " ".join(found), found
    empty = {**MODE, "choices": {**MODE["choices"], "fine-grained": {**MODE["choices"]["fine-grained"],
                                                                      "options": ["--pentest-scope", "{target}"]}}}
    found = p.problems(minimal(options=["{mode}"], values={"mode": empty, **TARGETS}), "mine.json")
    assert found and "choices" in " ".join(found), found  # (a choice of none brings nothing)

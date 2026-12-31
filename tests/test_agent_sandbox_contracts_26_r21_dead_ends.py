"""Happy/sad/edge contracts of the launcher functions dead-end round R21 (0.2.90) added: conflict_ways,
llm_option_ways."""
from test_agent_sandbox_contracts import (  # noqa: F401
    isolated_host, one_claude_account, s, scenario,
)


def started(*options):
    a = s.parse_args(["claude", *options])
    a.typed_tokens = ["claude", *options]
    return a


def test_conflict_ways(scenario):
    if scenario == "happy":  # two logins: the start without either, one question
        found = s.conflict_ways(started("--copy-auth", "--no-auth"), "Choose one of ...", ["--copy-auth", "--no-auth"],
                                lacking="more than one login")
        assert isinstance(found, s.FIXES.Missing) and str(found) == "Choose one of ..."
        assert [item["id"] for item in found.fixes] == ["option:without---copy-auth", "option:without---no-auth"]
        assert {item["verdict"] for item in found.fixes} == {"offered"}
        assert len({item["choice"] for item in found.fixes}) == 1
        assert {item["missing"] for item in found.fixes} == {"more than one login"}
    elif scenario == "sad":  # an option of the project file (not typed): the way is yours to take there - manual
        found = s.conflict_ways(s.parse_args(["claude", "--no-auth"]), "x", ["--no-auth"])
        assert found.fixes[0]["verdict"] == "manual"
    else:  # one option named twice: one way, with the refusal's first words as what is missing
        found = s.conflict_ways(started("--import-codex-auth", "/x"), "--import-codex-auth is supported only for "
                                "OpenCode", ["--import-codex-auth", "--import-codex-auth"])
        assert [item["id"] for item in found.fixes] == ["option:without---import-codex-auth"]
        assert found.fixes[0]["options"]["remove"] == ["--import-codex-auth"]


def test_llm_option_ways(scenario, monkeypatch):
    class Store:
        def __init__(self, names=(), broken=False):
            self.names, self.broken = names, broken

        def load_store(self):
            if self.broken:
                raise ValueError("The LLM endpoints file is not valid JSON")
            return {"version": 1, "endpoints": {name: {} for name in self.names}}
    if scenario == "happy":  # each server added here is a way, then the start without the option
        monkeypatch.setattr(s, "load_llm_module", lambda: Store(("lab", "box")))
        found = s.llm_option_ways(started("--llm-param", "temperature=0.5"), "add --llm", "--llm-param")
        assert [item["id"] for item in found.fixes] == ["option:llm-box", "option:llm-lab",
                                                        "option:without---llm-param"]
        assert found.fixes[0]["options"] == {"add": ["--llm", "box"], "remove": ["--llm"]}
        assert len({item["choice"] for item in found.fixes}) == 1
    elif scenario == "sad":  # the servers' file cannot be read: the start without the option stays
        monkeypatch.setattr(s, "load_llm_module", lambda: Store(broken=True))
        found = s.llm_option_ways(started("--use-case", "coding"), "add --llm", "--use-case")
        assert [item["id"] for item in found.fixes] == ["option:without---use-case"]
    else:  # no server at all: only the start without it
        monkeypatch.setattr(s, "load_llm_module", lambda: Store())
        found = s.llm_option_ways(started("--llm-for", "codex=provider"), "add --llm", "--llm-for")
        assert [item["id"] for item in found.fixes] == ["option:without---llm-for"]
        assert found.fixes[0]["missing"] == "--llm-for without --llm"


def test_defaults_unset_fix(scenario):
    if scenario == "happy":  # offered: the key taken out of your defaults, by sandbox-ai's own command
        item = s.defaults_unset_fix("instructions", "your default instructions x names no prompt or file")
        assert item["id"] == "defaults:instructions" and item["verdict"] == "offered" and item["needed"]
        assert item["commands"] == [["sandbox-ai", "defaults", "unset", "instructions"]] and not item["terminal"]
    elif scenario == "sad":  # nothing that widens: no security note, no network
        item = s.defaults_unset_fix("pentest_profile", "x")
        assert not item["security"] and not item["network"] and not item["unsigned"]
    else:  # as the mode paranoid judges it: still offered (it changes no rule of the run)
        (item,) = s.FIXES.judge([s.defaults_unset_fix("pentest_profile", "x")], "paranoid")
        assert item["verdict"] == "offered"

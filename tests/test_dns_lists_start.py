"""What a start does with the DNS blocklists: where it reads your choices and the lists from (never trusting a place
the agent could write without saying so), --dns-lists and --no-dns-lists as options, in a project file and in your
defaults, the dry-run plan, and the proxy's configuration."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("agent_sandbox_dns_lists_start", "agent_sandbox.py")


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    catalog = tmp_path / "catalog.json"
    catalog.write_text(json.dumps({"format": 1, "lists": [
        {"id": "fake-ads", "name": "Fake ads", "category": "ads-tracking", "source": "S", "url": "https://example.test/a",
         "format": "domains", "license": "MIT"},
        {"id": "fake-sec", "name": "Fake security", "category": "security", "source": "S", "url": "https://example.test/b",
         "format": "domains", "license": "MIT"}]}))
    monkeypatch.setenv("SANDBOX_AI_DNS_LISTS_CATALOG", str(catalog))
    lists = s.load_dns_lists_module()
    for ident in ("fake-ads", "fake-sec"):
        lists.install(lists.data_dir(), ident, b"tracker.test\n",
                      {"sha256": "0" * 64, "fetched": lists.stamp(), "entries": 1, "bytes": 13})
    lists.enable(["fake-ads"])
    return lists


def test_the_option_takes_ids_separated_by_commas_and_repeats_and_has_a_short_form(home):
    a = s.parse_args(["claude", "--dns-lists", "fake-ads,fake-sec", "-dl", "fake-ads"])
    assert a.dns_lists == ["fake-ads", "fake-sec"] and a.no_dns_lists is False
    assert s.parse_args(["claude"]).dns_lists is None  # (none given: the ticked ones)
    assert s.parse_args(["claude", "-nz"]).no_dns_lists is True
    with pytest.raises(SystemExit):
        s.parse_args(["claude", "--dns-lists"])
    assert s.canonical_options(["-dl", "a,b", "-nz"]) == ["--dns-lists", "a", "--dns-lists", "b", "--no-dns-lists"]


def test_a_start_enforces_the_ticked_lists_by_default_and_the_option_instead(home):
    plan = s.dns_lists_plan(s.parse_args(["claude"]))
    assert plan["ids"] == ["fake-ads"] and [item["id"] for item in plan["settings"]["lists"]] == ["fake-ads"]
    plan = s.dns_lists_plan(s.parse_args(["claude", "--dns-lists", "fake-sec"]))
    assert plan["ids"] == ["fake-sec"]
    assert s.dns_lists_plan(s.parse_args(["claude", "--no-dns-lists"]))["settings"] is None


def test_the_project_file_and_a_preset_take_the_option_among_their_options(home, tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    document = {"version": 1, "agent": "claude", "options": ["--dns-lists", "fake-sec"]}
    checked = s.checked_project_document(s.parse_args(["claude"]), project / ".sandbox-ai.json",
                                         json.dumps(document).encode())
    assert checked["options"] == ["--dns-lists", "fake-sec"]
    a = s.parse_args(["claude", *checked["options"]])
    assert s.dns_lists_plan(a)["ids"] == ["fake-sec"]


def test_your_defaults_key_is_false_or_a_list_of_ids_and_the_option_wins(home, tmp_path):
    defaults = tmp_path / "config" / "sandbox-ai" / "defaults.json"
    defaults.parent.mkdir(parents=True, exist_ok=True)
    for value, ok in ((False, True), (["fake-sec"], True), ("yes", False), (["Bad Id"], False), (True, False)):
        defaults.write_text(json.dumps({"version": 1, "dns_lists": value}))
        if ok:
            assert s.load_user_defaults(s.parse_args(["claude"]))["dns_lists"] == value
        else:
            with pytest.raises(ValueError, match="dns_lists"):
                s.load_user_defaults(s.parse_args(["claude"]))
    a = s.parse_args(["claude"])
    a.dns_lists_default = False
    assert s.dns_lists_plan(a)["settings"] is None
    b = s.parse_args(["claude", "--dns-lists", "fake-ads"])
    b.dns_lists_default = False
    assert s.dns_lists_plan(b)["ids"] == ["fake-ads"]


def test_the_proxys_configuration_and_the_supervisors_carry_the_settings_only_where_lists_hold(home):
    a = s.parse_args(["claude"])
    config = s.proxy_config(a, {}, "connections.jsonl")
    assert config["dns_lists"]["lists"][0]["file"] == "fake-ads.list" and config["dns_lists"]["asker"] == "agent"
    assert "dns_lists" not in s.proxy_config(s.parse_args(["claude", "--no-dns-lists"]), {}, "connections.jsonl")


def test_exceptions_are_yours_and_not_read_where_the_agent_could_have_planted_a_link(home, tmp_path, monkeypatch):
    project = tmp_path / "proj"
    project.mkdir()
    home.allow(["ads.tracker.test"], project)
    a = s.parse_args(["claude", "--workspace", str(project)])
    assert s.dns_lists_plan(a)["settings"]["allow"] == ["ads.tracker.test"]
    # the choices lie inside the workspace: said, and still read (as the package allow-list is)
    inside = project / "cfg"
    (inside / "sandbox-ai").mkdir(parents=True)
    (inside / "sandbox-ai" / "dns-lists.json").write_bytes((tmp_path / "config" / "sandbox-ai" / "dns-lists.json")
                                                           .read_bytes())
    monkeypatch.setenv("XDG_CONFIG_HOME", str(inside))
    said = []
    monkeypatch.setattr(s, "warner", lambda warn=None: said.append)
    b = s.parse_args(["claude", "--workspace", str(project)])
    plan = s.dns_lists_plan(b)
    assert any("the agent could change what it enforces" in line for line in said)
    assert plan["settings"]["allow"] == ["ads.tracker.test"] and plan["ids"] == ["fake-ads"]


def test_the_agent_never_sees_the_lists_folder_and_a_start_mounts_the_copies(home, tmp_path, monkeypatch):
    rt = s.RUNTIME
    folder = tmp_path / "mounted"
    folder.mkdir()
    monkeypatch.setattr(rt, "DNS_LISTS_DIR", folder)
    monkeypatch.setattr(rt.subprocess, "run", lambda *args, **kwargs: type("R", (), {"stdout": ""})())
    command = rt.firejail_command(["true"])
    assert f"--blacklist={folder}" in command
    a = s.parse_args(["claude"])
    assert s.dns_lists_mount(a) == home.data_dir()


# --- review 2026-12-02 r4-3: a start that would enforce no list says so, or is refused -----------------------------

def test_an_unknown_list_id_or_both_options_together_refuse_the_start(home):
    """review 2026-12-02 r4-3: `--dns-lists hagezi-pr0` (a typo) used to note and start with no list at all."""
    a = s.parse_args(["claude", "--dns-lists", "hagezi-pr0"])
    with pytest.raises(ValueError, match="hagezi-pr0") as raised:
        s.check_dns_lists(a)
    assert "fake-ads" in str(raised.value) and "fake-sec" in str(raised.value)  # (the known ids, said)
    both = s.parse_args(["claude", "--dns-lists", "fake-ads", "--no-dns-lists"])
    with pytest.raises(ValueError, match="--dns-lists.*--no-dns-lists|--no-dns-lists.*--dns-lists"):
        s.check_dns_lists(both)
    s.check_dns_lists(s.parse_args(["claude", "--dns-lists", "fake-ads"]))  # (fine)
    s.check_dns_lists(s.parse_args(["claude", "--no-dns-lists"]))
    s.check_dns_lists(s.parse_args(["claude"]))


def test_a_damaged_choices_file_or_a_failed_plan_refuses_in_the_strict_modes_and_warns_loudly_elsewhere(
        home, tmp_path, monkeypatch):
    """review 2026-12-02 r4-3: a dns-lists.json that existed but did not parse became 'nothing ticked', and any
    error in the plan ended in a normal start - also in high and paranoid."""
    (tmp_path / "config" / "sandbox-ai" / "dns-lists.json").write_text("{not json")
    said = []
    monkeypatch.setattr(s, "warner", lambda warn=None: said.append)
    lax = s.parse_args(["claude", "--mode", "medium"])
    s.check_dns_lists(lax)  # (warned, started)
    assert lax._dns_lists_plan["settings"] is None and lax._dns_lists_plan["error"]
    assert any("NOT enforced" in line and "dns-lists.json" in line for line in said)
    for mode in ("high", "paranoid"):
        strict = s.parse_args(["claude", "--mode", mode])
        with pytest.raises(ValueError, match="dns-lists.json"):
            s.check_dns_lists(strict)
    # --no-dns-lists is the human's explicit choice: the file is not even read
    s.check_dns_lists(s.parse_args(["claude", "--mode", "high", "--no-dns-lists"]))
    # any other failure of the plan is the same
    (tmp_path / "config" / "sandbox-ai" / "dns-lists.json").write_text(json.dumps({"enabled": ["fake-ads"]}))

    def boom(*args, **kwargs):
        raise OSError("boom")
    monkeypatch.setattr(s.load_dns_lists_module(), "proxy_settings", boom)
    with pytest.raises(ValueError, match="boom"):
        s.check_dns_lists(s.parse_args(["claude", "--mode", "high"]))


def test_a_list_file_that_is_empty_is_said_at_the_start(home):
    """review 2026-12-02 r4-3: runtime.DnsBlocklists drops a list that opens empty without a word."""
    home.list_path("fake-ads").write_bytes(b"")
    a = s.parse_args(["claude"])
    plan = s.dns_lists_plan(a)
    assert plan["empty"] == ["fake-ads"]
    assert any("fake-ads" in line and "empty" in line for line in s.dns_lists_notes(a))


def test_allow_host_exceptions_are_exact_and_only_dns_lists_allow_matches_the_names_below(home, tmp_path):
    """review 2026-12-02 r4-4: --allow-host tracker.test (and --allow-domain, which adds that name) exempted every name
    below it from the lists as well."""
    project = tmp_path / "proj"
    project.mkdir()
    home.allow(["ads.tracker.test"], project)
    a = s.parse_args(["claude", "--workspace", str(project), "--allow-host", "tracker.test"])
    settings = s.dns_lists_plan(a)["settings"]
    assert settings["allow"] == ["ads.tracker.test"] and settings["allow_exact"] == ["tracker.test"]
    guard = s.RUNTIME.DnsBlocklists(settings, home.data_dir())
    assert guard.excepted("tracker.test") and not guard.excepted("sub.tracker.test")
    assert guard.excepted("ads.tracker.test") and guard.excepted("x.ads.tracker.test")

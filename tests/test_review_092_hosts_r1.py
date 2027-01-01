"""Review 0.2.92, area hosts, round 1 (docs/reviews/092/hosts-r1.md): what was found and fixed."""
import importlib.util
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hosts import h, remote, setup, updates  # noqa: E402,F401 - the stand-in ssh and remote HOME

ROOT = Path(__file__).resolve().parents[1]
OLDER = ("install.sh: sandbox-ai 0.1.20 is older than the installed 0.1.30; nothing installed. --allow-downgrade "
         "installs it anyway")


def load(name):
    spec = importlib.util.spec_from_file_location(f"{name}_for_review_092_hosts_r1", ROOT / "sandbox" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def refusing_older(monkeypatch):
    """The host's own update refuses an older release without --allow-downgrade, as install.sh does."""
    real, seen = h.run, []

    def run(name, args, **kw):
        if args[:1] == ["update"] and "--version" in args:
            seen.append(list(args))
            if "--allow-downgrade" not in args:
                return 1, "", OLDER
        return real(name, args, **kw)
    monkeypatch.setattr(h, "run", run)
    return seen


def test_hosts_update_of_an_older_release_names_an_option_it_takes(remote, monkeypatch):
    """F1: `hosts update ct1 --version OLDER` said "--allow-downgrade installs it anyway" - an option hosts update did
    not take (argparse: unrecognized arguments). It takes it now and hands it to the host's own update."""
    setup(remote)
    seen = refusing_older(monkeypatch)
    lines = []
    assert h.cli(["update", "ct1", "--version", "0.1.20"], lines.append) == 1
    said = "\n".join(lines)
    assert "sandbox-ai hosts update ct1 --version 0.1.20 --allow-downgrade" in said, said
    assert h.cli(["update", "ct1", "--version", "0.1.20", "--allow-downgrade"], lines.append) == 0
    assert seen[-1] == ["update", "--version", "0.1.20", "--allow-downgrade", "--user"], seen
    assert "ct1: 0.1.30 -> 0.1.20" in lines, lines


def test_an_older_release_is_offered_on_a_terminal_and_never_taken_unasked(remote, monkeypatch):
    """F1: on a terminal the downgrade is asked once (No first: it goes back), and done right there."""
    setup(remote)
    seen = refusing_older(monkeypatch)
    fixes = h.FIXES()
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    asked = []
    monkeypatch.setattr(fixes, "choice_asked", lambda question, *a, **k: asked.append(question) or True)
    lines = []
    assert h.cli(["update", "ct1", "--version", "0.1.20"], lines.append) == 0
    assert asked and "0.1.20" in asked[0] and "older" in asked[0], asked
    assert seen[-1][-2:] == ["--allow-downgrade", "--user"] and "ct1: 0.1.30 -> 0.1.20" in lines, (seen, lines)
    # declined: nothing more is run
    setup(remote)
    del seen[:]
    monkeypatch.setattr(fixes, "choice_asked", lambda question, *a, **k: False)
    assert h.cli(["update", "ct1", "--version", "0.1.20"], lines.append) == 1
    assert seen == [["update", "--version", "0.1.20", "--user"]], seen


def test_allow_downgrade_is_refused_where_it_means_nothing(remote):
    setup(remote)
    with pytest.raises(ValueError, match="--allow-downgrade"):
        h.cli(["update", "ct1", "--from-here", "--allow-downgrade"], print)
    with pytest.raises(ValueError, match="--allow-downgrade"):
        h.cli(["update", "ct1", "--mode", "auto", "--allow-downgrade"], print)
    checkout = {"kind": "checkout", "version": "0.1.30", "path": "/srv/x", "prefix": None}
    with pytest.raises(ValueError, match="--allow-downgrade"):
        h.update_args(checkout, None, allow_downgrade=True)


def test_hosts_update_all_json_with_no_hosts_is_json(remote):
    """F3: `hosts update --all --json` (and --mode) with an empty list printed a sentence on standard output."""
    h.save({})
    for words in (["update", "--all", "--json"], ["update", "--all", "--mode", "auto", "--json"]):
        lines = []
        assert h.cli(words, lines.append) == 0
        assert json.loads(lines[-1]) == [], lines


def test_the_update_mode_kept_for_a_host_never_puts_back_an_older_status(remote, monkeypatch):
    """F4: update_mode read and wrote hosts-status.json outside status_lock: the status another process kept meanwhile
    (the app's poll, hosts update of the host) was lost. It holds the lock around its read-modify-write now."""
    setup(remote)
    h.statuses(["ct1"], refresh=True)
    held = []
    real_save = h.save_statuses

    def save(data):
        held.append(getattr(h._status_lock_depth, "value", 0))
        return real_save(data)
    monkeypatch.setattr(h, "save_statuses", save)
    assert h.update_mode("ct1", "notify")["mode"] == "notify"
    assert held and all(depth > 0 for depth in held), held


def test_outdated_of_a_host_names_its_commands_as_typed_here():
    """F2: `outdated --hosts nas` listed under "on nas:" the commands of nas's own list as nas types them -
    "sandbox-ai mcp update fetch", "change: sandbox-ai defaults set ..." -: typed here they act on this machine."""
    outdated = load("outdated")
    result = {"items": [{"kind": "mcp", "category": "mcp", "name": "fetch", "command": "sandbox-ai mcp update fetch",
                         "what": "1.0 -> 1.1"}], "count": 1, "read": None, "modes": {"mcp": "notify",
                                                                                    "toolchain": "notify"},
              "window": "03:00-05:00", "security_mode": "medium"}
    lines = outdated.host_lines([{"name": "nas", "result": result, "error": None}], False)
    text = "\n".join(lines)
    assert "sandbox-ai hosts run nas -- mcp update fetch" in text, text
    assert "sandbox-ai hosts run nas -- defaults set" in text, text
    assert " sandbox-ai mcp update" not in text.replace("hosts run nas -- mcp update", "")


def test_update_all_names_each_hosts_own_failure(monkeypatch):
    """F5: update --all --hosts a,b: a host whose own update --all could not be asked (hosts run raised) was given the
    error output of the host before it (locals() of the loop)."""
    update_all = load("update_all")

    class Machine:
        def host_update(self, name):
            return {"after": None, "error": None}

        def host_run(self, name, args, timeout=None):
            if name == "a":
                return 1, "", "a's own words"
            raise ValueError("b is gone from the list")
    run = update_all.Run(type("A", (), {"newest": False, "host_names": ["a", "b"]})(), Machine(), lambda text: None)
    run.step_hosts({"hosts": [{"name": "a"}, {"name": "b"}]})
    failed = {r["name"]: r["detail"] for r in run.results if r["status"] == "failed"}
    assert "a's own words" in failed["a"] and "b is gone" in failed["b"] and "a's own" not in failed["b"], failed


def test_the_installation_an_update_names_is_the_new_version_s_folder(remote):
    """F6: "nas: 0.2.91 -> 0.2.90 / installation: the user's own (.../versions/0.2.91)" - the folder of the version
    before. The folder named is the one of the version there now."""
    setup(remote)
    result = h.update("ct1")
    assert result["after"] == "0.1.66" and result["installation"]["path"].endswith("/versions/0.1.66"), result
    assert any(line.startswith("  installation: ") and line.endswith("/versions/0.1.66)")
               for line in h.update_lines(result)), h.update_lines(result)

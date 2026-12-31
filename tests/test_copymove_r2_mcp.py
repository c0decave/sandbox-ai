"""Copy/move review round 2 (2026-12-29), C5: `mcp copy` of a remote (OAuth) MCP server refused with the commands to
type ("on the other host: sandbox-ai hosts run HOST -- mcp add NAME --url URL, then log in for it from here: sandbox-ai
mcp login NAME --host HOST"). Now its definition goes along (kind "remote": its URL, transport, OAuth client and scope
- never a token) and its login there is offered right here (the browser opens here), else the one line that does it;
an older source's refusal still carries its URL, a target too old for it gets its update offered."""
import argparse
import contextlib
import io
import json

import pytest

from test_mcp_copy import copy_args, fake_hosts, m, mc, mcp_key, two, write_config  # noqa: F401

REMOTE = {"remote": {"url": "https://mcp.example.org/v1/mcp", "transport": "sse", "login": "oauth",
                     "client_id": "client-1", "scope": "read write"},
          "endpoint": "https://mcp.example.org/v1/mcp", "network": "none", "description": "a hosted server"}


def import_there(two, host, args, input):
    """`sandbox-ai mcp import - ...` run on HOST in this process (its own XDG folders): (status, out, err)."""
    a = argparse.Namespace(file="-", json="--json" in args, dry_run="--dry-run" in args, replace="--replace" in args,
                           yes="--yes" in args, as_name=next((w[5:] for w in args if w.startswith("--as=")), None),
                           path=[], drop_path=[], unsigned=False, secrets_later=False, pull_image=False, no_vpn=False,
                           current_pin=False, catalog=[])
    out, err = io.StringIO(), io.StringIO()
    with two.on(host), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            status = mc.import_main(a, stdin=io.StringIO(input))
        except ValueError as exc:
            print(f"sandbox-ai mcp: {exc}", file=err)
            status = 1
    return status, out.getvalue(), err.getvalue()


def test_a_remote_server_is_copied_with_its_definition_and_its_login_offered(two, monkeypatch):
    with two.on("laptop"):
        write_config({"hosted": REMOTE})
        exported = mc.export("hosted")
    assert exported["kind"] == "remote" and exported["definition"]["remote"]["client_id"] == "client-1"
    assert "token" not in json.dumps(exported)

    def answers(name, args, input):
        if args[:2] == ["mcp", "export"]:
            return 0, json.dumps(exported), ""
        if args[:2] == ["mcp", "import"]:
            return import_there(two, "host1", args, input)
        raise AssertionError(args)
    offered = []
    with two.on("laptop"):
        fake_hosts(monkeypatch, answers)
        monkeypatch.setattr(mc.hosts_module().FIXES(), "next_offered",
                            lambda what, command, *a, **k: offered.append((what, command)) or None)
        lines = []
        assert mc.copy_main(copy_args(names=["hosted"], json=False), out=lines.append) == 0
    with two.on("host1"):
        assert m.read_config()[1]["hosted"]["remote"] == REMOTE["remote"]
    text = "\n".join(lines)
    assert "copied: its URL: remote https://mcp.example.org/v1/mcp (HTTP+SSE), OAuth login" in text, text
    assert offered == [("log in to hosted for host1", ["sandbox-ai", "mcp", "login", "hosted", "--host", "host1"])]
    assert "log in to hosted for host1 once (your browser opens here): sandbox-ai mcp login hosted --host host1" in \
        text, "nobody to ask: the line that does it"


def test_a_remote_server_without_login_is_copied_and_nothing_is_offered(two, monkeypatch):
    with two.on("laptop"):
        write_config({"open": {**REMOTE, "remote": {"url": REMOTE["remote"]["url"], "login": "none"}}})
        exported = json.dumps(mc.export("open"))

    def answers(name, args, input):
        return (0, exported, "") if args[:2] == ["mcp", "export"] else import_there(two, "host1", args, input)
    with two.on("laptop"):
        fake_hosts(monkeypatch, answers)
        result = mc.copy(copy_args(names=["open"]))
    assert result["written"] and not result.get("logins")


def test_an_older_sources_refusal_still_brings_the_server(two):
    said = ("sandbox-ai mcp: MCP server hosted is a remote server (hosted at https://mcp.example.org/v1/mcp): there is "
            "nothing to copy but its URL - on the other host: sandbox-ai hosts run HOST -- mcp add hosted --url "
            "https://mcp.example.org/v1/mcp --sse, then log in for it from here: sandbox-ai mcp login hosted --host "
            "HOST\n")
    document = mc.old_remote_document(said)
    assert document["kind"] == "remote" and document["name"] == "hosted"
    assert document["definition"]["remote"] == {"url": "https://mcp.example.org/v1/mcp", "transport": "sse",
                                                "login": "oauth"}
    preset = mc.old_remote_document(
        "MCP server elevenlabs is a remote server (hosted at https://api.elevenlabs.io/v1/mcp): there is nothing to "
        "copy but its URL - on the other host: sandbox-ai hosts run HOST -- mcp add elevenlabs, then log in for it "
        "from here: sandbox-ai mcp login elevenlabs --host HOST")
    assert preset["definition"]["remote"]["preset"] == "elevenlabs"
    assert mc.old_remote_document("sandbox-ai mcp: MCP server x is not one of yours") is None


def test_a_target_too_old_for_a_remote_server_gets_its_update_offered(two, monkeypatch):
    with two.on("laptop"):
        write_config({"hosted": REMOTE})
        exported = json.dumps(mc.export("hosted"))
    updated = []

    def answers(name, args, input):
        if args[:2] == ["mcp", "export"]:
            return 0, exported, ""
        if not updated:  # (0.2.90 and before: no such kind)
            return 1, "", "sandbox-ai mcp: the export says no kind of server it knows (catalog, image, command)\n"
        return import_there(two, "host1", args, input)
    with two.on("laptop"):
        fake_hosts(monkeypatch, answers)
        monkeypatch.setattr(mc.hosts_module(), "update_offered", lambda host, message, again=None, **k: updated.append(
            (host, message)) or True)
        assert mc.copy(copy_args(names=["hosted"]))["written"]
    assert updated == [("host1", "host1: its sandbox-ai is too old to take the remote MCP server hosted")]
    with two.on("laptop"):
        updated.clear()
        monkeypatch.setattr(mc.hosts_module(), "update_offered", lambda *a, **k: False)
        with pytest.raises(ValueError, match="no kind of server it knows"):
            mc.copy(copy_args(names=["hosted"]))


def test_a_board_bundle_carries_a_remote_server_and_says_its_login(tmp_path, monkeypatch):
    """A Board bundle that names a remote server of mcp.json withheld it (export refused it): it carries it now, and
    its import plan says where it is and that its login is made there."""
    import test_board_bundle as tb
    for key, folder in (("HOME", "home"), ("XDG_CONFIG_HOME", "home/.config"), ("XDG_DATA_HOME", "home/.local/share"),
                        ("XDG_STATE_HOME", "home/.local/state"), ("XDG_CACHE_HOME", "home/.cache")):
        monkeypatch.setenv(key, str(tmp_path / folder))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    (tmp_path / "home").mkdir()
    server = mc.remote_document("hosted", REMOTE)
    parts = tb.bundle_of([])["parts"]
    parts["mcp"] = [server]
    plan = tb.planned(tb.bundle_of(["--mcp", "hosted"], parts=parts))
    assert not plan["problems"], plan["problems"]
    said = "\n".join(plan["notes"])
    assert "MCP server hosted: a remote server at https://mcp.example.org/v1/mcp, its login made here once it is " \
           "there (sandbox-ai mcp login hosted)" in said, said

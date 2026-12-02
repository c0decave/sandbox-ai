"""A server reached at its endpoint (an endpoint entry: x64dbg in your VM; Burp's host mode) runs no container: it has
no network of its own. Its network text says the relay reaches exactly that address and port, and the network
targets, --allow-*, --allow-given, `mcp allow` and --mcp-service are refused for it with that reason - in the CLI
(the app and the web interface show what it says; the web page offers no Release a target… for it)."""
import json

import pytest

import test_mcp as tm
from test_mcp import isolated, mcp_key, trusted_mcp_key  # noqa: F401  (fixtures)
import test_x64dbg as tx
from test_x64dbg import plugin, secrets  # noqa: F401  (fixtures)
import test_burp as tb

m = tm.m


@pytest.fixture
def x64dbg(tmp_path, plugin, secrets, monkeypatch):  # noqa: F811
    secrets["X64DBG_TOKEN"] = tx.TOKEN
    monkeypatch.setattr(tx.E, "podman_run", tx.fake_podman(tx.image_root(tmp_path)))
    return m.add("x64dbg", catalogs=tm.catalog(tmp_path, [tx.entry()]), pull=False, out=[].append,
                 endpoint={"url": plugin.url})


def test_an_endpoint_server_has_no_network_of_its_own_and_nothing_to_release(x64dbg, plugin):  # noqa: F811
    assert x64dbg["network"] == "none" and "allow_hosts" not in x64dbg
    assert m.network_label(x64dbg) == f"none of its own (the relay reaches exactly 127.0.0.1:{plugin.port}, that " \
                                      "address and port)"
    listed = [e for e in m.server_list() if e["name"] == "x64dbg"][0]
    assert listed["endpoint"] is True and listed["network"].startswith("none of its own")
    for changes in ({"network": "targets"}, {"allow_tcp": ["10.0.0.1:22"]}, {"allow_hosts": ["a.example.org:443"]},
                    {"network": "full"}):
        with pytest.raises(ValueError, match="reached at its endpoint .* no network of its own"):
            m.set_definition("x64dbg", changes)
    with pytest.raises(ValueError, match="reached at its endpoint .* sandbox-ai mcp allow does not apply"):
        m.allow_running("x64dbg", {"allow_tcp": ["10.0.0.1:22"]}, runs={})
    assert m.switch_fixes({"x64dbg": x64dbg}, ["x64dbg"]) == [], "no switch to targets: it has no network"
    assert m.nothing_released_notes({"x64dbg": x64dbg}, ["x64dbg"]) == []


def test_mcp_add_of_an_endpoint_entry_refuses_a_network_and_targets(tmp_path, plugin, secrets, monkeypatch):  # noqa: F811
    secrets["X64DBG_TOKEN"] = tx.TOKEN
    monkeypatch.setattr(tx.E, "podman_run", tx.fake_podman(tx.image_root(tmp_path)))
    sources = tm.catalog(tmp_path, [tx.entry()])
    with pytest.raises(ValueError, match="reached at its endpoint"):
        m.add("x64dbg", catalogs=sources, pull=False, out=[].append, endpoint={"url": plugin.url}, network="targets")
    with pytest.raises(ValueError, match="--allow-host"):
        m.add("x64dbg", catalogs=sources, pull=False, out=[].append, endpoint={"url": plugin.url},
              network="targets", allow_hosts=["a.example.org:443"])
    with pytest.raises(ValueError, match="reached at its endpoint .* --allow-tcp"):
        m.add("x64dbg", catalogs=sources, pull=False, out=[].append, endpoint={"url": plugin.url},
              allow_tcp=["10.0.0.1:22"])


def test_burp_host_mode_is_an_endpoint_and_container_mode_a_targets_server(tmp_path):
    sources = tm.catalog(tmp_path, [tb.BURP])
    host = m.add("burp", catalogs=sources, pull=False, out=[].append)
    assert host["network"] == "none" and host["endpoint"]
    assert m.network_label(host).startswith("none of its own (the relay reaches exactly 127.0.0.1:9876")
    with pytest.raises(ValueError, match="reached at its endpoint"):
        m.add("burp", local="burp2", catalogs=sources, pull=False, out=[].append, network="targets")
    with pytest.raises(ValueError, match="no --vpn, --allow-private or --allow-tcp|--allow-host"):
        m.add("burp", local="burp3", catalogs=sources, pull=False, out=[].append, allow_hosts=["a.example.org:443"])
    with pytest.raises(ValueError, match="sandbox-ai mcp allow does not apply"):
        m.allow_running("burp", {"allow_hosts": ["app.example.org:443"]}, runs={})


def test_an_endpoint_server_takes_no_link(x64dbg):
    problems = m.link_problems(type("A", (), {"mcp_service": ["x64dbg:V=svc:1"], "backend": "podman", "vpn": None,
                                              "run_id": "r1"})(), ["x64dbg"], {"x64dbg": x64dbg})
    assert problems and "exactly that address and port" in problems[0]

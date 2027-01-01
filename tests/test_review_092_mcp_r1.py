"""Review 0.2.92, area mcp, round 1: the findings fixed (docs/reviews/092/mcp-r1.md)."""
import pytest

import test_mcp as tm
from test_mcp import isolated  # noqa: F401  (fixture)

m = tm.m


@pytest.fixture
def secrets_here(tmp_path, monkeypatch):
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("SANDBOX_AI_SECRETS_PLAIN", "1")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir(exist_ok=True)


# F1: `mcp set` of a server reached at its endpoint wrote container limits, folders, variables into its definition
# ("limits now 2g, 2 CPUs") that nothing holds: no container of it runs.

@pytest.mark.parametrize("changes, flag", [({"memory": "2g"}, "--memory"), ({"cpus": "2"}, "--cpus"),
                                           ({"pids": 64}, "--pids"), ({"tmp": "1g"}, "--tmp"),
                                           ({"mounts": ["/data=/home/alice/data"]}, "--mount"),
                                           ({"env": ["FOO=1"]}, "--env"), ({"recommended": True}, "--recommended")])
def test_set_of_a_remote_server_refuses_what_only_a_container_has(secrets_here, changes, flag):
    m.add_remote("hosted", "https://mcp.example.org/mcp", out=[].append)
    before = m.definitions()["hosted"]
    with pytest.raises(ValueError, match=f"reached at its endpoint .*{flag}.* only --tool-timeout"):
        m.set_server("hosted", changes, out=[].append)
    assert m.definitions()["hosted"] == before


def test_set_of_a_remote_server_still_takes_its_tool_timeout_and_a_reset(secrets_here):
    m.add_remote("hosted", "https://mcp.example.org/mcp", out=[].append)
    m.set_server("hosted", {"tool_timeout": 30}, out=[].append)
    assert m.definitions()["hosted"]["tool_timeout"] == 30
    m.set_server("hosted", {"memory": None}, out=[].append)  # ("default": nothing to take back, never refused)
    assert "memory" not in m.definitions()["hosted"]


# F2: `mcp pull` of a server without an image told to remove and add it again (a remote server of your URL cannot be
# added from a catalog): it has nothing to pull.

def test_pull_of_a_remote_server_says_it_has_no_image(secrets_here):
    m.add_remote("hosted", "https://mcp.example.org/mcp", out=[].append)
    said = []
    assert m.pull_again("hosted", out=said.append) == 0
    assert said and "has no image to pull" in said[0] and "add it again" not in said[0]


# F3: the resource metadata's resource was taken as a prefix of the server's URL without a path boundary: a resource
# https://h.example.org/v1 passed for https://h.example.org/v1mcp (RFC 9728: the resource is the URL, or above it).

def oauth_fetch(resource):
    import json
    docs = {"https://h.example.org/.well-known/oauth-protected-resource/v1mcp":
            {"resource": resource, "authorization_servers": ["https://as.example.org"]},
            "https://h.example.org/.well-known/oauth-protected-resource/v1/mcp":
            {"resource": resource, "authorization_servers": ["https://as.example.org"]},
            "https://as.example.org/.well-known/oauth-authorization-server":
            {"issuer": "https://as.example.org", "authorization_endpoint": "https://as.example.org/a",
             "token_endpoint": "https://as.example.org/t", "code_challenge_methods_supported": ["S256"]}}

    def fetch(url, method="GET", body=None, headers=None):
        if url in ("https://h.example.org/v1mcp", "https://h.example.org/v1/mcp"):
            return 401, {"www-authenticate": "Bearer"}, b""
        found = docs.get(url)
        return (200, {}, json.dumps(found).encode()) if found else (404, {}, b"")
    return fetch


def test_the_resource_of_a_login_is_the_url_or_a_path_above_it():
    O = m.remote_module().oauth_module()
    with pytest.raises(ValueError, match="refused"):
        O.discover("https://h.example.org/v1mcp", oauth_fetch("https://h.example.org/v1"))
    for resource in ("https://h.example.org/v1", "https://h.example.org/v1/", "https://h.example.org/v1/mcp",
                     "https://h.example.org"):
        assert O.discover("https://h.example.org/v1/mcp", oauth_fetch(resource))["resource"] == resource

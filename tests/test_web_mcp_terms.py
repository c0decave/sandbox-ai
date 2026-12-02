"""The web interface and an MCP server with license terms (CodeQL): the question of the build carries the terms and
whether they are accepted; the build runs only with {"accept_terms": true} (or terms accepted before: once per user on
that host) - else `mcp add` refuses and the page shows its words. End to end against the real ./sandbox-ai with Podman
faked (test_mcp_terms.py's host)."""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_web as tw  # noqa: E402
from test_mcp_build import BuildHost, git_catalog, server_files  # noqa: E402
from test_mcp_terms import CODEQL, TERMS  # noqa: E402
import test_mcp_build as TB  # noqa: E402

w = tw.w


def test_the_web_builds_a_server_with_terms_only_with_the_acceptance(tmp_path):
    host = BuildHost(tmp_path / "h")
    files = {**server_files(), **server_files("codeql", ("terms", "create_database"))}
    commit = git_catalog(host.catalogs / "sandbox-ai-mcp", [TB.JADX, CODEQL], files)
    catalog = str(host.catalogs / "sandbox-ai-mcp" / "catalog.json")

    def runner(name, args, timeout=120, input=None):
        run = subprocess.run(host.command(*args), capture_output=True, text=True, env=host.env, timeout=timeout,
                             cwd=host.workspace, stdin=subprocess.DEVNULL)
        return run.returncode, run.stdout, run.stderr
    api = w.Api(runner)
    body = {"entry": "codeql", "catalogs": [catalog], "unsigned": True, "confirm": True, "build": True,
            "mounts": [{"target": "/work", "host": str(host.apps)}]}
    with pytest.raises(w.Refused) as asked:
        api.dispatch("POST", "/api/hosts/local/mcp", body)
    assert asked.value.code == "mcp-build-asked" and asked.value.params["commit"] == commit
    params = asked.value.params
    assert params["terms_name"] == TERMS["name"] and params["terms_url"] == TERMS["url"]
    assert params["terms_accepted"] == "no" and params["terms_kept_in"].endswith("sandbox-ai/mcp-terms.json")
    assert TERMS["summary"] in str(asked.value) and "accept_terms" in str(asked.value)
    sure = {**body, "commit": commit, "source_sha256": asked.value.params["archive_sha256"], "confirm_build": True}
    with pytest.raises(w.Refused) as refused:  # (a yes to the build is no yes to the terms)
        api.dispatch("POST", "/api/hosts/local/mcp", sure)
    assert "--accept-terms" in str(refused.value)  # (the refusal of `mcp add`, its tail)
    assert host.build_calls() == []
    done = api.dispatch("POST", "/api/hosts/local/mcp", {**sure, "accept_terms": True})
    assert "built here, not signed" in done["output"] and "codeql" in host.definitions()
    # kept for the user: the next question says so, and the build needs no word of it
    with pytest.raises(w.Refused) as again:
        api.dispatch("POST", "/api/hosts/local/mcp", {**body, "as": "codeql2"})
    assert again.value.params["terms_accepted"] == "yes" and "accept_terms" not in str(again.value)

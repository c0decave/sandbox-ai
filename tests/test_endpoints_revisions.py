"""endpoints.probe and endpoints.call (the endpoint check, Burp's host mode, the live check) with the MCP revisions of
docs/design/mcp-protocol-2026.md: a 2025-06-18..2025-11-25 endpoint is opened with initialize; an endpoint of 2026-07-28
only (stateless: no initialize, server/discover and _meta on each request) is read with the modern requests - it used
to be reported as "no answer to initialize" although it was up and fine."""
import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sandbox"))
import endpoints as E  # noqa: E402

_spec = importlib.util.spec_from_file_location("mcp_http_revisions_for_endpoints", ROOT / "tests" / "test_mcp_http_revisions.py")
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)


def test_a_modern_only_endpoint_is_probed_with_server_discover():
    endpoint = R.Endpoint()
    try:
        found = E.probe(endpoint.url, timeout=5)
        assert found["ok"], found
        assert found["tools"] == ["bad_mark", "execute_sql", "plain"] or found["tools"] == ["execute_sql", "plain"]
        assert found["protocol"] == "2026-07-28"
        assert found["server"].startswith("modern-sql")
        methods = [body["method"] for _, body in endpoint.seen]
        assert methods[0] == "initialize" and "server/discover" in methods and "tools/list" in methods
    finally:
        endpoint.close()


def test_a_modern_only_endpoint_is_called_with_modern_requests():
    endpoint = R.Endpoint()
    try:
        found = E.call(endpoint.url, "execute_sql", {"region": "eu1", "query": "x"}, timeout=5)
        assert found["content"][0]["text"] == "ran in eu1", found
    finally:
        endpoint.close()


def test_a_dead_endpoint_still_says_why():
    found = E.probe(f"http://127.0.0.1:{R.free_port()}/mcp", timeout=2)
    assert not found["ok"] and "does not answer" in found["error"]


def test_a_handshake_endpoint_is_opened_with_initialize_only():
    endpoint = R.Endpoint("early")
    try:
        E.probe(endpoint.url, timeout=5)  # (this endpoint's tools/list never answers: it is the handshake that is read)
        methods = [body.get("method") for _, body in endpoint.seen]
        assert "server/discover" not in methods and methods[0] == "initialize"
    finally:
        endpoint.close()

"""Review round 1: the web interface's session files search."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from test_web import w  # noqa: E402


def test_a_search_with_a_null_pattern_is_every_name_not_a_server_error():
    """{"pattern": null} reached None.strip() - an AttributeError, a 500; null says nothing: every name, as the pattern
    left out does."""
    asked = []

    def runner(host, args, timeout=120, input=None):
        asked.append(args)
        return 0, json.dumps({"name": "web", "files": [], "search": {"pattern": "", "unreadable": [], "limits": []}}), ""
    api = w.Api(runner)
    found = api.dispatch("POST", "/api/hosts/local/starts/web/session-files-search", {"pattern": None, "text": "x"})
    assert found["search"]["pattern"] == ""
    assert "--search=" in asked[0]

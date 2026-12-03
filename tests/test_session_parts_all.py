"""sandbox-ai session parts --all --json: every running start's parts in one process (one SSH command for a host)."""
import json

import pytest

from test_keep import given_everything, keep, rewrite, run  # noqa: F401  (fixtures)
from test_net import fake_resolver, net, no_login_runtime, sandbox  # noqa: F401
from test_session_parts import parts  # noqa: F401  (fixture)


def args(**given):
    return type("A", (), {"name": None, "all": False, "json": True, **given})()


def test_all_reads_every_running_start_the_same_as_each_alone(parts, run):  # noqa: F811
    rewrite(run, start_options=["--gui"])
    one = parts.read("codex-1234abcd")
    out = []
    assert parts.run(args(all=True), out=out.append) == 0
    data = json.loads("".join(out))
    assert [item["start"] for item in data["starts"]] == [one["start"]]
    assert data["starts"][0]["parts"] == one["parts"] and data["starts"][0]["options"] == one["options"]


def test_all_goes_with_json_and_without_a_name(parts):  # noqa: F811
    for given in ({"all": True, "name": "x"}, {"all": True, "json": False}, {"all": False, "name": None}):
        with pytest.raises(ValueError):
            parts.run(args(**given), out=print)


def test_a_start_that_cannot_be_read_is_an_error_row_not_the_end_of_the_list(parts, run, monkeypatch):  # noqa: F811
    def broken(name, resolved=None):
        raise ValueError("no parts: test")
    monkeypatch.setattr(parts, "read", broken)
    found = parts.read_all()
    assert len(found) == 1 and found[0]["error"].endswith("test") and "parts" not in found[0]

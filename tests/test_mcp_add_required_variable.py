"""User 2026-12-09: a start's preparation stopped at `sandbox-ai mcp add agentql`: "agentql needs --env AGENTQL_API_KEY"
- a preset's server whose catalog entry names a required secret could not be added out of the box, although the
variable is only read when the server starts (your environment, else the secret of that name). `mcp add` without
--env for it declares it by its own name and says where it comes from; a start without it still says so then."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_mcp_variables import GOWITNESS, TELEGRAM, m  # noqa: E402,F401


def test_a_required_variable_not_given_is_declared_by_its_own_name():
    assert m.entry_variables(TELEGRAM, [], declare_required=True) == {"env": ["TELEGRAM_BOT_TOKEN"]}
    found = m.entry_variables(TELEGRAM, ["TELEGRAM_ALLOWED_CHATS=1"], declare_required=True)
    assert found["env"] == ["TELEGRAM_BOT_TOKEN"] and found["env_values"] == {"TELEGRAM_ALLOWED_CHATS": "1"}
    assert m.entry_variables(GOWITNESS, [], declare_required=True) == {"env": []}, "an optional one stays out"


def test_a_given_one_wins_and_the_strict_form_still_refuses():
    assert m.entry_variables(TELEGRAM, ["TELEGRAM_BOT_TOKEN@MY_BOT"], declare_required=True)["env_secrets"] == {
        "TELEGRAM_BOT_TOKEN": "MY_BOT"}
    import pytest
    with pytest.raises(ValueError, match="needs --env TELEGRAM_BOT_TOKEN"):
        m.entry_variables(TELEGRAM, [])

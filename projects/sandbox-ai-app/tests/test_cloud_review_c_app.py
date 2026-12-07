"""Review C of the cloud providers in the app (0.2.72): what a host's hostile answer does to the checks, the Model
choice and the notices."""
import json
import math

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import wizard_llm as WL  # noqa: E402


def server(provider="mistral"):
    return {"name": "mi", "kind": "openai-compatible", "provider": provider, "answered": True, "model": "a",
            "models": ["a", "mistral-embed", "plain"],
            "model_info": {"a": {"name": "a", "capabilities": ["text", "tools"]},
                           "mistral-embed": {"name": "mistral-embed", "chat": False, "capabilities": ["embedding"]},
                           "plain": {"name": "plain", "capabilities": ["text"]}}}


def test_a_model_that_takes_no_chat_is_shown_but_not_offered_to_an_agent():
    """An embedding or moderation model is no choice for an agent: it is listed with its reason, never selectable."""
    rows = {value: (label, hint) for label, value, hint in WL.model_choices([server()], "opencode")}
    assert rows["mi:a"][1] == ""
    assert rows["mi:mistral-embed"][1] and "chat" in rows["mi:mistral-embed"][1].lower()
    assert rows["mi:plain"][1] == "" and "no tool calling" in rows["mi:plain"][0]


def test_a_local_servers_chat_flag_is_not_special():
    """Only a listing that says False counts; one that leaves it out (a local server) offers every model."""
    local = server(None)
    local["model_info"]["mistral-embed"] = {"name": "mistral-embed"}
    rows = {value: hint for _, value, hint in WL.model_choices([local], "opencode")}
    assert rows["mi:mistral-embed"] == ""


@pytest.mark.parametrize("bad", [math.nan, math.inf, -1, 1e9, "3", True, None, [1]])
def test_a_price_that_is_none_is_dropped(bad):
    out = json.dumps([{"name": "m", "price_in": bad, "price_out": 1.5}], allow_nan=True)
    model = WL.models_and_status(out)[0][0]
    assert "price_in" not in model and model.get("price_out") == 1.5
    assert WL.price_text(model) == "? / 1.5"

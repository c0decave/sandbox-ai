"""Split out of test_agent_sandbox_contracts.py: test_agent_sandbox_contracts_16_api_translation_llm."""
import argparse  # noqa: F401
import errno  # noqa: F401
import io  # noqa: F401
import json  # noqa: F401
import os  # noqa: F401
import pytest  # noqa: F401
import shlex  # noqa: F401
import stat  # noqa: F401
from types import SimpleNamespace  # noqa: F401
from test_agent_sandbox_contracts import (  # noqa: F401
    ROOT, isolated_host, one_claude_account, rt, s, scenario,
)


# --- the API translation of the LLM relay (Claude Code and Codex on a server with Chat Completions only) ---------------

def test_llm_translation(scenario):
    if scenario == "happy":  # the start's choice, per API
        assert rt.llm_translation({"translate": {"messages": True, "responses": False}}, "messages")
        assert not rt.llm_translation({"translate": {"messages": True, "responses": False}}, "responses")
    elif scenario == "sad":  # no choice, a wrong shape, the other APIs: never
        assert not rt.llm_translation({}, "messages") and not rt.llm_translation({"translate": True}, "messages")
        assert not rt.llm_translation({"translate": {"chat": True}}, "chat") and not rt.llm_translation(None, "messages")
    else:  # only True itself counts
        assert not rt.llm_translation({"translate": {"messages": "yes"}}, "messages")


def test_llm_xlate_path(scenario):
    if scenario == "happy":
        assert rt.llm_xlate_path("/v1/messages") == "/v1/chat/completions"
        assert rt.llm_xlate_path("/gw/v1/responses") == "/gw/v1/chat/completions"
    elif scenario == "sad":  # a path with no counterpart; nothing
        assert rt.llm_xlate_path("/v1/messages/count_tokens") is None and rt.llm_xlate_path("/v1/models") is None
        assert rt.llm_xlate_path(None) is None
    else:  # the query goes (Claude Code's ?beta=true), a trailing slash too
        assert rt.llm_xlate_path("/v1/messages/?beta=true") == "/v1/chat/completions"
        # a server whose base has no /v1 (--no-v1): Claude Code's /v1/messages is its /chat/completions
        assert rt.llm_xlate_path("/v1beta/openai/v1/messages", {"no_v1": True}) == "/v1beta/openai/chat/completions"
        assert rt.llm_xlate_path("/v1beta/openai/responses", {"no_v1": True}) == "/v1beta/openai/chat/completions"
        assert rt.llm_xlate_path("/v1/messages", {"no_v1": False}) == "/v1/chat/completions"


def test_llm_xlate_head(scenario):
    head = b"POST /v1/messages HTTP/1.1\r\nHost: x\r\n\r\n"
    if scenario == "happy":
        assert rt.llm_xlate_head(head, "/v1/chat/completions") == b"POST /v1/chat/completions HTTP/1.1\r\nHost: x\r\n\r\n"
    elif scenario == "sad":  # a request line that is no three words: as it came
        assert rt.llm_xlate_head(b"GARBAGE\r\n\r\n", "/x") == b"GARBAGE\r\n\r\n"
    else:  # non-ASCII in the new target does not break the head
        assert rt.llm_xlate_head(head, "/ü").startswith(b"POST /\xfc HTTP/1.1")


def test_llm_xlate_credentials(scenario):
    if scenario == "happy":  # Anthropic's headers go, a key in x-api-key becomes a Bearer token
        head = b"POST / HTTP/1.1\r\nanthropic-version: 1\r\nx-api-key: k\r\n\r\n"
        assert rt.llm_xlate_credentials(head) == b"POST / HTTP/1.1\r\nAuthorization: Bearer k\r\n\r\n"
    elif scenario == "sad":  # nothing to change
        head = b"POST / HTTP/1.1\r\nHost: x\r\n\r\n"
        assert rt.llm_xlate_credentials(head) == head
    else:  # an Authorization header already there is not doubled
        head = b"POST / HTTP/1.1\r\nAuthorization: Bearer a\r\nx-api-key: k\r\n\r\n"
        assert rt.llm_xlate_credentials(head) == b"POST / HTTP/1.1\r\nAuthorization: Bearer a\r\n\r\n"


def test_llm_xlate_reply(scenario):
    if scenario == "happy":
        reply = rt.llm_xlate_reply(429, b"{}", [("Retry-After", "3")])
        assert reply.startswith(b"HTTP/1.1 429 Too Many Requests\r\n") and b"Retry-After: 3\r\n" in reply
        assert reply.endswith(b"Content-Length: 2\r\n\r\n{}")
    elif scenario == "sad":  # a header with a line break in it never goes out
        assert b"evil" not in rt.llm_xlate_reply(200, b"x", [("A", "b\r\nevil: 1")])
    else:  # a status http.client does not know
        assert rt.llm_xlate_reply(599, b"").startswith(b"HTTP/1.1 599 Error\r\n")


def test_llm_xlate_json(scenario):
    if scenario == "happy":
        assert rt.llm_xlate_json({"a": [1, "ü"]}) == '{"a":[1,"ü"]}'
    elif scenario == "sad":  # what JSON cannot hold is an error (callers give only JSON)
        with pytest.raises(TypeError):
            rt.llm_xlate_json({"a": object()})
    else:
        assert rt.llm_xlate_json({}) == "{}" and rt.llm_xlate_json("日本") == '"日本"'


def test_json_bytes(scenario):
    """JSON text as the bytes that go on the wire (review 0.2.80 a): a lone surrogate is its escape, never an error."""
    if scenario == "happy":
        assert rt.json_bytes('{"a":"ü 😀"}') == '{"a":"ü 😀"}'.encode("utf-8")
    elif scenario == "sad":  # a lone surrogate (JSON's "\ud83d", parsed): the escape it came as - valid JSON, the same text
        text = json.dumps({"a": "cut \ud83d"}, ensure_ascii=False)
        with pytest.raises(UnicodeEncodeError):
            text.encode("utf-8")
        made = rt.json_bytes(text)
        assert made == b'{"a": "cut \\ud83d"}' and json.loads(made) == {"a": "cut \ud83d"}
    else:  # nothing; a key with one; a pair written as two escapes is one character
        assert rt.json_bytes("") == b""
        assert json.loads(rt.json_bytes(json.dumps({"\udc00": 1}, ensure_ascii=False))) == {"\udc00": 1}
        assert rt.json_bytes(json.dumps(json.loads('"\\ud83d\\ude00"'), ensure_ascii=False)) == '"😀"'.encode("utf-8")


def test_llm_xlate_list(scenario):
    if scenario == "happy":
        calls = [{"id": "c1", "type": "function"}]
        assert rt.llm_xlate_list(calls) is calls
    elif scenario == "sad":  # a server's malformed field (an object, a string, null): no items
        assert rt.llm_xlate_list({"id": "c1"}) == [] and rt.llm_xlate_list("c1") == [] and rt.llm_xlate_list(None) == []
    else:  # an empty list stays one; a tuple is not a JSON list
        assert rt.llm_xlate_list([]) == [] and rt.llm_xlate_list(("a",)) == []


def test_llm_xlate_text(scenario):
    if scenario == "happy":
        assert rt.llm_xlate_text([{"type": "text", "text": "a"}, {"type": "text", "text": "b"}], "|") == "a|b"
    elif scenario == "sad":  # anything else has no text
        assert rt.llm_xlate_text(None) == "" and rt.llm_xlate_text([{"type": "image"}, 3]) == ""
    else:
        assert rt.llm_xlate_text("plain") == "plain" and rt.llm_xlate_text(["a", {"text": "b"}]) == "a\nb"


def test_llm_xlate_count(scenario):
    if scenario == "happy":
        assert rt.llm_xlate_count({"messages": [{"role": "user", "content": "x" * 350}]}) > 90
    elif scenario == "sad":  # nothing: zero
        assert rt.llm_xlate_count({}) == 0 and rt.llm_xlate_count(None) == 0
    else:  # a document JSON cannot hold: zero
        loop = {}
        loop["me"] = loop
        assert rt.llm_xlate_count(loop) == 0


def test_llm_xlate_request(scenario):
    entry = {"kind": "openai-compatible", "sent": {"chat": ["temperature", "max_tokens"]}}
    if scenario == "happy":  # Messages and Responses both become Chat Completions
        made, _ = rt.llm_xlate_request("messages", {"model": "m", "max_tokens": 5, "system": "s",
                                                    "messages": [{"role": "user", "content": "hi"}]}, entry)
        assert made["messages"] == [{"role": "system", "content": "s"}, {"role": "user", "content": "hi"}]
        assert made["max_tokens"] == 5
        made, _ = rt.llm_xlate_request("responses", {"model": "m", "instructions": "s", "input": "hi"}, entry)
        assert [m["role"] for m in made["messages"]] == ["system", "user"]
    elif scenario == "sad":  # a PDF has no place in Chat Completions: refused in words
        pdf = {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": "A"}}
        with pytest.raises(rt.LlmXlateRefused, match="document"):
            rt.llm_xlate_request("messages", {"model": "m", "messages": [{"role": "user", "content": [pdf]}]}, entry)
    else:  # nothing at all: an empty conversation, no crash
        made, info = rt.llm_xlate_request("messages", {}, entry)
        assert made["messages"] == [] and info == {}


def test_llm_xlate_error(scenario):
    if scenario == "happy":
        body = b'{"error": {"message": "nope", "type": "server_error"}}'
        assert json.loads(rt.llm_xlate_error("messages", 429, body)) == {
            "type": "error", "error": {"type": "rate_limit_error", "message": "nope"}}
        assert json.loads(rt.llm_xlate_error("responses", 500, body))["error"]["type"] == "server_error"
    elif scenario == "sad":  # an HTML page, or nothing
        assert json.loads(rt.llm_xlate_error("messages", 502, b"<html>x</html>"))["error"]["message"] == "<html>x</html>"
        assert "HTTP 500" in json.loads(rt.llm_xlate_error("messages", 500, b""))["error"]["message"]
    else:  # a context overflow is said the way Claude Code compacts on
        body = b'{"error": {"message": "maximum context length is 100 tokens, you sent 300 tokens"}}'
        assert json.loads(rt.llm_xlate_error("messages", 400, body))["error"]["message"].startswith(
            "prompt is too long: 300 tokens > 100 maximum")


def test_llm_xlate_refusal(scenario):
    if scenario == "happy":  # Messages' error shape
        reply = rt.llm_xlate_refusal("messages", "images", "no images here")
        assert reply.startswith(b"HTTP/1.1 400 Bad Request") and b'"type":"error"' in reply.replace(b" ", b"")
    elif scenario == "sad":  # the Responses API's: the feature as the code
        assert b'"code": "images"' in rt.llm_xlate_refusal("responses", "images", "no images here")
    else:
        assert b"no images" in rt.llm_xlate_refusal("messages", "", "no images here")


def test_llm_xlate_count_tokens(scenario):
    if scenario == "happy":
        counted = json.loads(rt.llm_xlate_count_tokens({"messages": [{"role": "user", "content": "x" * 70}]}))
        assert counted["input_tokens"] >= 20
    elif scenario == "sad":  # not a request: zero
        assert json.loads(rt.llm_xlate_count_tokens(None)) == {"input_tokens": 0}
    else:
        assert json.loads(rt.llm_xlate_count_tokens({"model": "only"})) == {"input_tokens": 0}


def test_llm_xlate_models(scenario):
    if scenario == "happy":
        found = json.loads(rt.llm_xlate_models("messages", b'{"data": [{"id": "a"}]}'))
        assert found["data"][0]["type"] == "model" and found["first_id"] == "a" and found["has_more"] is False
    elif scenario == "sad":  # not a listing: as it came
        assert rt.llm_xlate_models("messages", b"nope") == b"nope" and rt.llm_xlate_models("messages", b"[]") == b"[]"
    else:  # the other APIs' lists are the server's own
        assert rt.llm_xlate_models("responses", b'{"data": []}') == b'{"data": []}'


def test_llm_xlate_usage(scenario):
    if scenario == "happy":  # cached tokens are counted apart (the Messages API's way)
        assert rt.llm_xlate_usage({"prompt_tokens": 100, "completion_tokens": 7,
                                   "prompt_tokens_details": {"cached_tokens": 30}}) == {
            "input": 70, "output": 7, "cached": 30, "written": 0, "reasoning": 0, "cost": None}
    elif scenario == "sad":  # nothing said: the estimates
        assert rt.llm_xlate_usage(None, 12, 3)["input"] == 12 and rt.llm_xlate_usage("x", 12, 3)["output"] == 3
    else:  # numbers that are none; the cost a provider reports
        assert rt.llm_xlate_usage({"prompt_tokens": True, "completion_tokens": -1, "cost": 0.25}, 5, 1) == {
            "input": 5, "output": 1, "cached": 0, "written": 0, "reasoning": 0, "cost": 0.25}


def test_llm_xlate_answer(scenario):
    request = {"model": "m", "stream": True, "input": "x"}
    entry = {"kind": "openai-compatible"}
    if scenario == "happy":  # the translator of the API: Messages events from a chat stream
        made, info = rt.llm_xlate_request("messages", {"model": "m", "stream": True}, entry)
        answer = rt.llm_xlate_answer("messages", entry, {"model": "m", "stream": True}, made, info)
        data = answer.feed(b'data: {"choices":[{"delta":{"content":"a"}}]}\n\n'
                           b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n') + answer.flush()
        assert data.startswith(b"event: message_start") and data.endswith(b'data: {"type":"message_stop"}\n\n')
    elif scenario == "sad":  # a server that answers nothing: an error event, never silence
        made, info = rt.llm_xlate_request("responses", request, entry)
        answer = rt.llm_xlate_answer("responses", entry, request, made, info)
        assert b"response.failed" in answer.feed(b"data: [DONE]\n\n") + answer.flush()
    else:  # the Responses API's: response.created first, response.completed last
        made, info = rt.llm_xlate_request("responses", request, entry)
        answer = rt.llm_xlate_answer("responses", entry, request, made, info)
        data = answer.feed(b'data: {"choices":[{"delta":{"content":"a"},"finish_reason":"stop"}]}\n\n') + answer.flush()
        assert data.startswith(b"event: response.created") and b"event: response.completed" in data


# --- what you kept 'always' that a start does not read (kept_always.py) -------------------------------------------------

def kept_project(tmp_path, monkeypatch, options):
    """A trusted project file of codex with OPTIONS in tmp_path/work; the XDG folders in tmp_path."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    work = tmp_path / "work"
    work.mkdir()
    path = work / ".sandbox-ai.json"
    path.write_text(json.dumps({"version": 1, "agent": "codex", "options": options}))
    s.trust_config(path)
    return work


def test_load_kept_module(scenario):
    module = s.load_kept_module()
    if scenario == "happy":
        assert module.items_of(["--allow-host", "a.example.org"])[0]["id"] == "host:a.example.org"
    elif scenario == "sad":  # a fresh module each time
        assert s.load_kept_module() is not module
    else:  # nothing that is no allowance: a mount, a mode, an unknown flag
        assert module.items_of(["--mount", "/a:/b:ro", "--mode", "high", "--bogus"]) == []


KEPT_FILE = ["--allow-host", "kept.example.org", "--allow-tcp", "192.0.2.7:8443"]


def test_kept_unapplied(scenario, tmp_path, monkeypatch):
    work = kept_project(tmp_path, monkeypatch, KEPT_FILE)
    if scenario == "happy":  # --no-config: everything the file kept is lacking
        a = s.parse_args(["codex", "--workspace", str(work), "--no-config"])
        found = s.kept_unapplied(a, ["--no-config"], None)
        assert [item["id"] for item in found["items"]] == ["host:kept.example.org", "address:192.0.2.7:8443"]
        assert "--no-config" in found["why"]
    elif scenario == "sad":  # the file is read as it is: nothing is lacking
        a = s.parse_args(["codex", "--workspace", str(work)])
        assert s.kept_unapplied(a, [], None) is None
    else:  # what the start was given itself is not lacking; an untrusted file is not read
        a = s.parse_args(["codex", "--workspace", str(work), "--no-config", "--allow-host", "kept.example.org"])
        found = s.kept_unapplied(a, ["--no-config", "--allow-host", "kept.example.org"], None)
        assert [item["id"] for item in found["items"]] == ["address:192.0.2.7:8443"]
        (work / ".sandbox-ai.json").write_text(json.dumps({"version": 1, "agent": "codex", "options": ["--dns"]}))
        assert s.kept_unapplied(a, ["--no-config"], None) is None
        (work / ".sandbox-ai.json").write_text(json.dumps({"version": 1, "agent": "codex", "options": KEPT_FILE}))
        s.trust_config(work / ".sandbox-ai.json")
        helper = s.parse_args(["codex", "--workspace", str(work), "--no-config", "--helper-of", "lead"])
        assert s.kept_unapplied(helper, ["--no-config"], None) is None  # (a helper's sandbox is no start of the project)


def test_kept_notes(scenario, tmp_path, monkeypatch):
    work = kept_project(tmp_path, monkeypatch, ["--allow-host", "kept.example.org"])
    a = s.parse_args(["codex", "--workspace", str(work), "--no-config"])
    a.kept_lacking, a.kept_taken = s.kept_unapplied(a, ["--no-config"], None), False
    if scenario == "happy":  # the question, the options that add it, both answers
        notes = s.kept_notes(a)
        assert notes[0].startswith("note: 1 allowance you kept 'always'") and "not part of this start" in notes[0]
        assert "--take-kept (it adds --allow-host kept.example.org)" in notes[1] and "--no-take-kept" in notes[2]
    elif scenario == "sad":  # nothing lacking: nothing said
        a.kept_lacking = None
        assert s.kept_notes(a) == []
    else:  # taken in: one line saying so
        a.kept_taken = True
        notes = s.kept_notes(a)
        assert len(notes) == 1 and "taken in for this start" in notes[0] and "kept.example.org" in notes[0]


def test_kept_in_record_said(scenario):
    if scenario == "happy":
        text = json.dumps({"version": 1, "agent": "codex", "options": ["--allow-host", "a.example.org", "--dns"]})
        said = s.kept_in_record_said({"text": text})
        assert "host a.example.org" in said and "DNS dns" in said and said.endswith(". ")
    elif scenario == "sad":  # no record text, or one that is no JSON: nothing said, never a crash
        assert s.kept_in_record_said({"text": None}) == "" and s.kept_in_record_said({"text": "{"}) == ""
    else:  # a file without allowances
        assert s.kept_in_record_said({"text": json.dumps({"version": 1, "agent": "codex", "options": ["--mode"]})}) == ""
# --- the prompt library at a start (sandbox/prompts.py; tests/test_prompts_start.py has the whole of it) -----------------

def prompt_library(monkeypatch, tmp_path, *saved):
    """A library of this test alone (its own configuration folder) with the prompts SAVED ({"name", "kind", "text" ...})."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv(s.INTRO_VARIABLE, raising=False)
    prompts = s.load_prompts_module()
    for entry in saved:
        prompts.save(entry)
    return prompts


def prompt_start(agent, *options):
    """The start AGENT with OPTIONS as main() sets it up (the prompt library applied)."""
    a = s.parse_args([agent, "--backend", "podman", "--no-intro", *options])
    s.apply_prompt_library(a)
    return a


RULES = {"name": "Rules", "kind": "instructions", "text": "Be brief."}
REPLACING = {"name": "Swap", "kind": "instructions", "text": "You are terse.", "replace": True}
GREETING = {"name": "Greeting", "kind": "task", "text": "Say hello."}


def test_load_prompts_module(scenario):
    prompts = s.load_prompts_module()
    if scenario == "happy":
        assert prompts.KINDS == ("instructions", "task") and prompts.SESSION_PATH == "/sandbox/session/instructions.md"
    elif scenario == "sad":  # the store never loads the launcher at import (the CLI's preview does, when asked)
        assert "agent_sandbox" not in (ROOT / "sandbox/prompts.py").read_text().split('"""', 2)[2].split("def _launcher")[0]
    else:
        assert s.load_prompts_module() is prompts  # (loaded once)


def test_instructions_given(scenario, monkeypatch, tmp_path):
    prompt_library(monkeypatch, tmp_path, RULES)
    if scenario == "happy":
        assert s.instructions_given(s.parse_args(["claude", "--instructions", "rules"]))["text"] == "Be brief."
    elif scenario == "sad":  # a name that is none, and a file in a private location
        with pytest.raises(ValueError, match="no prompt 'nothing'"):
            s.instructions_given(s.parse_args(["claude", "--instructions", "nothing"]))
        key = tmp_path / ".ssh" / "n.md"
        key.parent.mkdir()
        key.write_text("secret")
        with pytest.raises(ValueError, match="not for an agent to be told"):
            s.instructions_given(s.parse_args(["claude", "--instructions", str(key)]))
    else:  # none given: none; else your default's
        assert s.instructions_given(s.parse_args(["claude"])) is None
        assert s.instructions_given(s.parse_args(["claude"]), {"instructions": "Rules"})["name"] == "Rules"


def test_instructions_on(scenario, monkeypatch, tmp_path):
    prompt_library(monkeypatch, tmp_path, RULES)
    if scenario == "happy":
        assert s.instructions_on(prompt_start("claude", "--instructions", "Rules")) is True
    elif scenario == "sad":  # a probe, a helper and a start of an MCP server's sandbox are told nothing
        for extra in (["--probe"], ["--helper-of", "x"], ["--mcp-socket-dir", str(tmp_path)]):
            assert s.instructions_on(prompt_start("claude", "--instructions", "Rules", *extra)) is False
    else:
        assert s.instructions_on(prompt_start("claude")) is False


def test_instructions_replace(scenario, monkeypatch, tmp_path):
    prompt_library(monkeypatch, tmp_path, RULES, REPLACING)
    if scenario == "happy":
        assert s.instructions_replace(prompt_start("claude", "--instructions", "Swap")) is True
    elif scenario == "sad":  # an agent without a way: appended
        assert s.instructions_replace(prompt_start("goose", "--instructions", "Swap")) is False
    else:  # instructions that do not ask to replace
        assert s.instructions_replace(prompt_start("claude", "--instructions", "Rules")) is False


def test_instructions_appended(scenario, monkeypatch, tmp_path):
    prompt_library(monkeypatch, tmp_path, RULES, REPLACING)
    if scenario == "happy":
        assert s.instructions_appended(prompt_start("claude", "--instructions", "Rules")) == "Be brief."
    elif scenario == "sad":  # replacing: not beside the note
        assert s.instructions_appended(prompt_start("claude", "--instructions", "Swap")) is None
    else:  # replacing asked of an agent that cannot: appended after all
        assert s.instructions_appended(prompt_start("hermes", "--instructions", "Swap")) == "You are terse."


def test_instructions_replacement(scenario, monkeypatch, tmp_path):
    prompt_library(monkeypatch, tmp_path, RULES, REPLACING)
    if scenario == "happy":
        assert s.instructions_replacement(prompt_start("codex", "--instructions", "Swap")) == "You are terse."
    elif scenario == "sad":
        assert s.instructions_replacement(prompt_start("codex", "--instructions", "Rules")) is None
    else:
        assert s.instructions_replacement(prompt_start("opencode2", "--instructions", "Swap")) is None


def test_instructions_arguments(scenario, monkeypatch, tmp_path):
    prompt_library(monkeypatch, tmp_path, RULES, REPLACING)
    if scenario == "happy":
        assert s.instructions_arguments(prompt_start("claude", "--instructions", "Swap")) == ["--system-prompt", "You are terse."]
        assert s.instructions_arguments(prompt_start("pi", "--instructions", "Swap")) == [
            "--system-prompt", "/sandbox/session/instructions.md"]
    elif scenario == "sad":
        assert s.instructions_arguments(prompt_start("claude", "--instructions", "Rules")) == []
    else:  # replaced through a configuration or the environment, not an argument
        for agent in ("opencode", "qwen", "dsh"):
            assert s.instructions_arguments(prompt_start(agent, "--instructions", "Swap")) == []


def test_instructions_plan(scenario, monkeypatch, tmp_path):
    prompt_library(monkeypatch, tmp_path, RULES, REPLACING)
    if scenario == "happy":
        plan = s.instructions_plan(prompt_start("claude", "--instructions", "Rules"))
        assert plan["mode"] == "appended" and plan["bytes"] == 9 and plan["applied"] is True
    elif scenario == "sad":
        assert s.instructions_plan(prompt_start("claude")) is None
    else:  # a replace that the agent cannot do is said as what it is
        plan = s.instructions_plan(prompt_start("goose", "--instructions", "Swap"))
        assert plan["mode"] == "appended" and plan["replace_asked"] is True and "goose cannot" in plan["where"]


def test_instructions_notes(scenario, monkeypatch, tmp_path):
    prompt_library(monkeypatch, tmp_path, RULES, REPLACING)
    if scenario == "happy":
        (level, text), = s.instructions_notes(prompt_start("claude", "--instructions", "Rules"))
        assert level == "note" and "Rules" in text
    elif scenario == "sad":
        assert s.instructions_notes(prompt_start("claude")) == []
    else:
        (level, text), = s.instructions_notes(prompt_start("nanobot", "--instructions", "Swap"))
        assert level == "warning" and "appended" in text


def test_check_instructions(scenario, monkeypatch, tmp_path):
    prompt_library(monkeypatch, tmp_path, RULES, {"name": "Braces", "kind": "instructions", "text": "Use {{x}}."})
    if scenario == "happy":
        s.check_instructions(prompt_start("claude", "--instructions", "Braces"))  # (only DeepSeek Harness reads them)
    elif scenario == "sad":
        with pytest.raises(ValueError, match="DeepSeek Harness reads"):
            prompt_start("dsh", "--instructions", "Braces")
    else:
        s.check_instructions(prompt_start("dsh", "--instructions", "Rules"))
        s.check_instructions(prompt_start("dsh"))


def test_apply_prompt_library(scenario, monkeypatch, tmp_path):
    prompt_library(monkeypatch, tmp_path, RULES, GREETING)
    if scenario == "happy":
        a = prompt_start("claude", "--instructions", "Rules", "--prompt", "Greeting")
        assert a.instructions_doc["name"] == "Rules" and a.agent_args == ["Say hello."]
    elif scenario == "sad":
        with pytest.raises(ValueError, match="no prompt"):
            prompt_start("claude", "--instructions", "Missing")
    else:
        a = prompt_start("claude")
        assert a.instructions_doc is None and a.prompt_task is None and a.agent_args == []


def test_first_task(scenario, monkeypatch, tmp_path, capsys):
    prompt_library(monkeypatch, tmp_path, GREETING)
    if scenario == "happy":
        a = s.parse_args(["opencode", "--prompt", "Greeting"])
        s.first_task(a)
        assert a.agent_args == ["--prompt", "Say hello."] and a.prompt_task == {"text": "Say hello.", "name": "Greeting"}
    elif scenario == "sad":
        with pytest.raises(ValueError, match="empty prompt"):
            s.first_task(s.parse_args(["claude", "--prompt", " "]))
    else:  # the agent's own arguments win; a resume gives no first prompt; text stays text
        a = s.parse_args(["claude", "--prompt", "Greeting", "--", "-p", "x"])
        s.first_task(a)
        assert a.agent_args == ["-p", "x"] and "are its own" in capsys.readouterr().err
        b = s.parse_args(["claude", "--prompt", "Greeting", "--no-first-prompt"])
        s.first_task(b)
        assert b.agent_args == [] and b.prompt_task is None
        c = s.parse_args(["claude", "--prompt", "do it"])
        s.first_task(c)
        assert c.agent_args == ["do it"] and c.prompt_task["name"] is None


def test_check_user_homes(scenario):
    """A path option with ~NAME for a user this host does not know is refused naming the option and the value."""
    if scenario == "happy":  # your own home, a user that exists, a plain path, no path at all
        s.check_user_homes(s.parse_args(["claude", "--workspace", "~/x", "--state-dir", "~root/y", "--log-dir", "/var/z"]))
    elif scenario == "sad":
        with pytest.raises(ValueError, match=r"--state-dir ~nosuchuser9/x: there is no such user as 'nosuchuser9'"):
            s.check_user_homes(s.parse_args(["claude", "--state-dir", "~nosuchuser9/x"]))
        with pytest.raises(ValueError, match=r"--mount ~nosuchuser9/d: "):
            s.check_user_homes(s.parse_args(["claude", "--mount", "~nosuchuser9/d:/mnt/d:ro"]))
    else:  # a value that merely starts with a tilde further in, an empty entry, the part of --copy before its colon
        s.check_user_homes(s.parse_args(["claude", "--copy", "/a/~b:.x"]))
        with pytest.raises(ValueError, match="--copy ~nosuchuser9/c"):
            s.check_user_homes(s.parse_args(["claude", "--copy", "~nosuchuser9/c:.x"]))


def test_move_aside_files(scenario, tmp_path):
    """A kept HOME's folder the agent replaced by a file is moved aside (never removed), and said."""
    home = tmp_path / "home"
    home.mkdir()
    if scenario == "happy":
        (home / ".claude").write_text("x")
        (home / ".config").mkdir()
        lines = s.move_aside_files(home)
        assert len(lines) == 1 and ".claude.moved-1" in lines[0]
        assert (home / ".claude.moved-1").read_text() == "x" and not (home / ".claude").exists() and (home / ".config").is_dir()
    elif scenario == "sad":  # folders, links (check_home_path refuses those) and nothing at all stay as they are
        (home / ".claude").mkdir()
        (home / ".codex").symlink_to(tmp_path)
        assert s.move_aside_files(home) == [] and (home / ".claude").is_dir() and (home / ".codex").is_symlink()
    else:  # the new name is taken: the next number
        (home / ".claude").write_text("new")
        (home / ".claude.moved-1").write_text("old")
        assert len(s.move_aside_files(home)) == 1
        assert (home / ".claude.moved-1").read_text() == "old" and (home / ".claude.moved-2").read_text() == "new"


def test_explain_os_error(scenario):
    """EEXIST/ENOTDIR on a path: what is in the way and the way out; anything else is not its."""
    if scenario == "happy":
        text = s.explain_os_error(FileExistsError(errno.EEXIST, "File exists", "/h/.claude"))
        assert "/h/.claude" in text and "mv /h/.claude /h/.claude.old" in text and "Errno" not in text
    elif scenario == "sad":
        assert s.explain_os_error(PermissionError(errno.EACCES, "denied", "/h")) is None
        assert s.explain_os_error(ValueError("x")) is None
    else:  # no path named; a path with a space (quoted); a control character (escaped)
        assert s.explain_os_error(FileExistsError(errno.EEXIST, "File exists")) is None
        assert "'/h/a b'" in s.explain_os_error(NotADirectoryError(errno.ENOTDIR, "Not a directory", "/h/a b"))
        assert "\\x1b" in s.explain_os_error(FileExistsError(errno.EEXIST, "File exists", "/h/\x1b"))


def test_not_dumpable(scenario):
    """PR_SET_DUMPABLE 0 through the libc given (a fake: the test process itself stays dumpable)."""
    rt = s.RUNTIME
    calls = []
    if scenario == "happy":
        assert rt.not_dumpable(SimpleNamespace(prctl=lambda *a: calls.append(a) or 0)) is True and calls == [(4, 0, 0, 0, 0)]
    elif scenario == "sad":
        assert rt.not_dumpable(SimpleNamespace(prctl=lambda *a: -1)) is False
    else:  # a libc without prctl
        assert rt.not_dumpable(SimpleNamespace()) is False


def test_exclusive_tty(scenario, tmp_path):
    """TIOCEXCL on a pty slave: a second open of it fails (EBUSY) for a process without CAP_SYS_ADMIN."""
    rt = s.RUNTIME
    if scenario == "happy":
        master, slave = os.openpty()
        calls = []
        assert rt.exclusive_tty(slave, lambda fd, op: calls.append((fd, op))) is True and calls == [(slave, rt.termios.TIOCEXCL)]
        assert rt.exclusive_tty(slave) is True
        os.close(master)
        os.close(slave)
    elif scenario == "sad":  # a file is no terminal
        with open(tmp_path / "f", "w") as plain:
            assert rt.exclusive_tty(plain.fileno()) is False
    else:  # a closed descriptor
        assert rt.exclusive_tty(987654) is False


def test_shells_exclusive(scenario):
    rt = s.RUNTIME
    if scenario == "happy":
        assert rt.shells_exclusive({rt.EXCLUSIVE_SHELL_ENV: "1"}) is True
    elif scenario == "sad":
        assert rt.shells_exclusive({}) is False and rt.shells_exclusive({rt.EXCLUSIVE_SHELL_ENV: "0"}) is False
    else:  # only a plain 1 counts
        assert rt.shells_exclusive({rt.EXCLUSIVE_SHELL_ENV: "true"}) is False and rt.shells_exclusive({rt.EXCLUSIVE_SHELL_ENV: " 1"}) is False


def test_exclusive_shell(scenario):
    """The window's command line: bash behind the exclusive entry."""
    rt = s.RUNTIME
    line = shlex.split(rt.exclusive_shell())
    if scenario == "happy":
        assert line[-4:] == ["/sandbox/runtime.py", rt.EXCLUSIVE_TTY, "--", "bash"] and line[0] == "/usr/bin/python3"
    elif scenario == "sad":  # the interpreter of the sandbox's own processes: isolated, without site
        assert line[1:3] == ["-I", "-S"]
    else:  # one string a tmux window takes as its command
        assert isinstance(rt.exclusive_shell(), str) and "\n" not in rt.exclusive_shell()


def test_exclusive_window(scenario):
    rt = s.RUNTIME
    ran = []
    if scenario == "happy":
        assert rt.exclusive_window(["--", "bash", "-l"], execute=lambda program, argv: ran.append((program, argv)),
                                   ioctl=lambda fd, op: None, out=io.StringIO()) == 0 and ran == [("bash", ["bash", "-l"])]
    elif scenario == "sad":  # no command; a command that is not there
        out = io.StringIO()
        assert rt.exclusive_window(["--"], out=out) == 2 and "no command" in out.getvalue()
        assert rt.exclusive_window(["/nonexistent/program"], out=io.StringIO()) == 127
    else:  # a terminal that cannot be made exclusive still runs the command, and says so (here: standard input is a pty)
        master, slave = os.openpty()
        saved = os.dup(0)
        os.dup2(slave, 0)
        try:
            out = io.StringIO()
            assert rt.exclusive_window(["bash"], execute=lambda *a: None, ioctl=lambda fd, op: (_ for _ in ()).throw(OSError(25, "x")),
                                       out=out) == 0
            assert "could not be made exclusive" in out.getvalue()
        finally:
            os.dup2(saved, 0)
            os.close(saved)
            os.close(master)
            os.close(slave)


def test_read_agent_exit(scenario, tmp_path):
    rt = s.RUNTIME
    path = tmp_path / "agent-exit"
    if scenario == "happy":
        path.write_text("3 1797000000")
        assert rt.read_agent_exit(str(path)) == (3, 1797000000)
    elif scenario == "sad":
        for text in ("", "x y", "3", "3 4 5"):
            path.write_text(text)
            assert rt.read_agent_exit(str(path)) is None
    else:  # a named pipe is not waited for, a link not followed
        os.mkfifo(tmp_path / "fifo")
        assert rt.read_agent_exit(str(tmp_path / "fifo")) is None
        path.write_text("3 1")
        os.symlink(path, tmp_path / "link")
        assert rt.read_agent_exit(str(tmp_path / "link")) is None


def test_replace_file(scenario, tmp_path):
    rt = s.RUNTIME
    target = tmp_path / "ended"
    if scenario == "happy":
        assert rt.replace_file(str(target), "x") is True and target.read_text() == "x" and oct(target.stat().st_mode & 0o777) == "0o600"
    elif scenario == "sad":  # a folder in its place, a folder that is not there
        target.mkdir()
        assert rt.replace_file(str(target), "x") is False and rt.replace_file(str(tmp_path / "no/such/ended"), "x") is False
    else:  # a named pipe in its place is replaced, never opened
        os.mkfifo(target)
        assert rt.replace_file(str(target), "y") is True and target.read_text() == "y" and stat.S_ISREG(target.lstat().st_mode)


def test_write_agent_exit(scenario, tmp_path):
    rt = s.RUNTIME
    path = tmp_path / "agent-exit"
    if scenario == "happy":
        assert rt.write_agent_exit("3", "1797000000", str(path)) == 0 and path.read_text() == "3 1797000000"
    elif scenario == "sad":  # not numbers: nothing written
        assert rt.write_agent_exit("3;", "1", str(path)) == 2 and not path.exists()
    else:  # over a named pipe
        os.mkfifo(path)
        assert rt.write_agent_exit("0", "5", str(path)) == 0 and path.read_text() == "0 5"


def test_record_end(scenario, tmp_path):
    rt = s.RUNTIME
    exit_file, ended, out = tmp_path / "agent-exit", tmp_path / "ended", io.StringIO()
    if scenario == "happy":
        exit_file.write_text("3 1000100")
        assert rt.record_end("1000000", str(exit_file), str(ended), out) == 0
        assert out.getvalue() == "3 100\n" and json.loads(ended.read_text()) == {"status": 3, "seconds": 100}
    elif scenario == "sad":  # no exit file: no status, and the record says so
        assert rt.record_end("1000000", str(exit_file), str(ended), out) == 0
        assert out.getvalue() == "null null\n" and json.loads(ended.read_text()) == {"status": None, "seconds": None}
    else:  # an exit before the begin, a begin that is no number
        exit_file.write_text("3 10")
        rt.record_end("1000000", str(exit_file), str(ended), out)
        rt.record_end("soon", str(exit_file), str(ended), out)
        assert out.getvalue() == "null null\nnull null\n"


def test_readonly_project_notes(scenario, tmp_path):
    mcp = s.load_mcp_module()
    """A read-only project (-W) and a server that mounts it :rw is said, never capped (tests/test_review_082_core_mounts.py)."""
    project = tmp_path / "project"
    project.mkdir()
    definition = {"image": "x", "mounts": [{"target": "/work", "host": str(project), "mode": "rw"}]}
    ro = SimpleNamespace(workspace_ro=True, workspaces=[str(project)])
    if scenario == "happy":
        (note,) = mcp.readonly_project_notes(ro, "r2.abc", definition)
        assert "read-only (-W)" in note and "MCP server r2 " in note and definition["mounts"][0]["mode"] == "rw"
    elif scenario == "sad":  # a writable project, or a server that only reads it
        assert mcp.readonly_project_notes(SimpleNamespace(workspace_ro=False, workspaces=[str(project)]), "r2", definition) == []
        assert mcp.readonly_project_notes(ro, "r2", {"mounts": [{**definition["mounts"][0], "mode": "ro"}]}) == []
    else:  # a folder that is not the project, markers, no mounts
        other = tmp_path / "other"
        other.mkdir()
        assert mcp.readonly_project_notes(ro, "r2", {"mounts": [{"target": "/work", "host": str(other), "mode": "rw"}]}) == []
        assert mcp.readonly_project_notes(ro, "r2", {"mounts": [{"target": "/work", "host": "@exchange", "mode": "rw"}]}) == []
        assert mcp.readonly_project_notes(ro, "r2", {}) == []


def test_load_zcode_module(scenario):
    module = s.load_zcode_module()
    if scenario == "happy":
        assert module is s.load_zcode_module() and module.VERSION == "4.0.0"
        assert module.parse(["catalog,account"]) == ["catalog", "account"]
    elif scenario == "sad":
        with pytest.raises(ValueError, match="not a ZCode feature"):
            module.parse(["telemetry"])
        with pytest.raises(ValueError, match="in ZCode's arguments"):
            module.check(argparse.Namespace(agent="zcode", agent_args=["login"], allow_host=[], no_inspect=[]))
    else:  # each feature once, case and blanks ignored; a feature lifts its own subcommands only
        assert module.parse([" CATALOG ", "catalog", ",,"]) == ["catalog"]
        assert module.refused_arg(["login"], ["packages"]) and module.refused_arg(["login"], ["account"]) is None


def test_zcode_environment_and_provider(scenario):
    if scenario == "happy":
        env = s.own_environment(s.parse_args(["zcode", "--no-config"]))
        assert env["ZCODE_MODEL_TELEMETRY_ENABLED"] == "false" and env["ZCODE_PERSONAL_PROVIDER_CONFIG_FILE"].startswith("/root/")
        assert s.agent_module("zcode") is s.load_zcode_module() and s.PROVIDERS["zcode"] == ["api.z.ai"]
    elif scenario == "sad":  # the catalog feature gives the refresh back: no fixed provider files; telemetry stays off
        env = s.own_environment(s.parse_args(["zcode", "--no-config", "--zcode-enable", "catalog"]))
        assert "ZCODE_BUILTIN_PROVIDER_CONFIG_FILE" not in env and env["ZCODE_MODEL_TELEMETRY_ENABLED"] == "false"
        a = s.parse_args(["zcode", "--no-config", "--zcode-enable", "catalog"])
        s.load_zcode_module().network_options(a)
        assert "zcode.z.ai" in a.allow_host and "api.zcode.z.ai" not in a.allow_host
    else:  # -D is its yolo mode; no --model or --effort argument of its own
        a = s.parse_args(["zcode", "--no-config", "-D"])
        assert s.DANGER_ARGS["zcode"] == ["--mode", "yolo"] and s.model_effort_args(a) == []


def test_zcode_home(scenario, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    if scenario == "happy":  # the Z.ai key: a provider file with the placeholder, never the key; the servers: its runtime config
        a = s.parse_args(["zcode", "--no-config", "--api-key", "api.z.ai=ZAI_KEY", "--mcp", "demo"])
        s.zcode_home(a, home)
        document = json.loads((home / ".zcode/v2/provider_config.json").read_text())
        rule = document["config"]["providerConfigRules"]["providerRules"][0]
        assert rule["config"]["access"]["apiKey"] == "sandbox-ai-api-key-placeholder-ZAI_KEY"
        assert rule["config"]["api"]["baseUrl"] == "https://api.z.ai/api/coding/paas/v4"
        runtime = json.loads((home / ".zcode/cli/config.json").read_text())
        assert runtime["features"]["mcp"] is True and "sandbox_ai_demo" in runtime["mcp"]["servers"]
    elif scenario == "sad":  # a file of the user's own is kept apart, once; a helper has no MCP servers of its lead's
        path = home / ".zcode/v2/provider_config.json"
        path.parent.mkdir(parents=True)
        path.write_text('{"mine": true}')
        a = s.parse_args(["zcode", "--no-config", "--api-key", "api.z.ai=ZAI_KEY", "--mcp", "demo"])
        a.helper_of = "claude"
        s.zcode_home(a, home)
        assert (home / ".zcode/v2/provider_config.json.before-sandbox-ai").read_text() == '{"mine": true}'
        assert not (home / ".zcode/cli/config.json").exists()
        s.zcode_home(a, home)
        assert (home / ".zcode/v2/provider_config.json.before-sandbox-ai").read_text() == '{"mine": true}'
    else:  # no key, no servers: nothing is written
        s.zcode_home(s.parse_args(["zcode", "--no-config"]), home)
        assert not (home / ".zcode").exists()


def test_zcode_as_a_companion_and_note_skill(scenario, tmp_path):
    staging = tmp_path / "kits"
    staging.mkdir()
    if scenario == "happy":
        a = s.parse_args(["claude", "--with", "zcode", "--no-config"])
        assert s.variable_companions(a) == ["zcode"] and s.managed_companions(a) == []
    elif scenario == "sad":  # the note skill sits beside the kits' skills where ZCode lists them
        mounts = s.vibe_note_skill(staging, [], "NOTE", "zcode")
        assert mounts == [(staging / "skills", "/root/.agents/skills")]
        assert (staging / "skills/sandbox-ai-run/SKILL.md").read_text().endswith("\n\nNOTE\n")
    else:
        a = s.parse_args(["zcode", "--no-config", "--zcode-enable", "account"])
        assert s.load_zcode_module().features(a) == ["account"]


# --- the model of a start from its key, and what a harness without a login is told (tests/test_harness_model_sources.py) ---

def key_start(agent, *options):
    return s.parse_args([agent, "--no-config", *options])


def test_claude_api_keys(scenario, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    placeholder = s.API_KEY_PLACEHOLDER.format(name="ANTHROPIC_API_KEY")
    if scenario == "happy":
        assert s.claude_api_keys(key_start("claude", "--api-key", "api.anthropic.com=ANTHROPIC_API_KEY")) == [placeholder]
    elif scenario == "sad":
        assert s.claude_api_keys(key_start("claude")) == []
        assert s.claude_api_keys(key_start("claude", "--api-key", "api.openai.com=OPENAI_API_KEY")) == []
    else:  # a key too short to have a suffix, and an --llm run (its variables replace this one)
        monkeypatch.setenv("ANTHROPIC_API_KEY", "short")
        assert s.claude_api_keys(key_start("claude", "--env", "ANTHROPIC_API_KEY")) == []
        assert s.claude_api_keys(key_start("claude", "--llm", "gw", "--api-key", "api.anthropic.com=ANTHROPIC_API_KEY")) == []


def test_key_hosts(scenario):
    if scenario == "happy":
        assert s.key_hosts("goose")["api.anthropic.com"] == "ANTHROPIC_API_KEY"
        assert s.key_hosts("letta") == {"api.anthropic.com": "ANTHROPIC_API_KEY", "api.openai.com": "OPENAI_API_KEY"}
    elif scenario == "sad":
        assert all(s.key_hosts(agent) == {} for agent in ("claude", "codex", "omp", "pi", "vibe", "zcode", "hermes"))
    else:
        assert s.key_hosts("nanobot")["api.deepseek.com"] == "DEEPSEEK_API_KEY" and "api.deepseek.com" not in s.key_hosts("goose")


def test_key_host(scenario):
    if scenario == "happy":
        assert s.key_host(key_start("goose", "--api-key", "api.openai.com=OPENAI_API_KEY")) == "api.openai.com"
    elif scenario == "sad":
        assert s.key_host(key_start("goose")) is None
        assert s.key_host(key_start("goose", "--api-key", "api.openai.com=MY_KEY")) is None  # (another variable)
        assert s.key_host(key_start("omp", "--api-key", "api.openai.com=OPENAI_API_KEY")) is None
    else:
        both = ["--api-key", "api.openai.com=OPENAI_API_KEY", "--api-key", "api.anthropic.com=ANTHROPIC_API_KEY"]
        assert s.key_host(key_start("goose", *both)) is None  # two providers: no choice of ours
        assert s.key_host(key_start("goose", "--llm", "gw", *both[:2])) is None


def test_key_model(scenario):
    if scenario == "happy":
        assert s.key_model(key_start("goose", "--api-key", "api.anthropic.com=ANTHROPIC_API_KEY")) == "claude-opus-5-5"
    elif scenario == "sad":
        assert s.key_model(key_start("goose", "--api-key", "api.anthropic.com=ANTHROPIC_API_KEY", "--model", "m")) is None
        assert s.key_model(key_start("goose")) is None
    else:  # a provider the agent's table lists no model of
        assert s.key_model(key_start("qwen", "--api-key", "api.openai.com=OPENAI_API_KEY")) is None


def test_keyed_view(scenario):
    if scenario == "happy":
        a = key_start("letta", "--api-key", "api.anthropic.com=ANTHROPIC_API_KEY")
        assert s.keyed_view(a).model == "anthropic/claude-opus-5-5" and a.model is None
    elif scenario == "sad":
        a = key_start("letta")
        assert s.keyed_view(a) is a
    else:
        a = key_start("letta", "--api-key", "api.anthropic.com=ANTHROPIC_API_KEY", "--model", "anthropic/x")
        assert s.keyed_view(a) is a and a.model == "anthropic/x"


def test_key_model_note(scenario, capsys):
    if scenario == "happy":
        s.key_model_note(key_start("goose", "--api-key", "api.anthropic.com=ANTHROPIC_API_KEY"))
        assert "Goose starts with claude-opus-5-5" in capsys.readouterr().err
    elif scenario == "sad":
        s.key_model_note(key_start("goose"))
        assert capsys.readouterr().err == ""
    else:  # a dry run says nothing of it: its plan names the model
        s.key_model_note(key_start("goose", "--api-key", "api.anthropic.com=ANTHROPIC_API_KEY", "--dry-run"))
        assert capsys.readouterr().err == ""


def test_no_model_note(scenario, capsys, tmp_path):
    if scenario == "happy":
        s.no_model_note(key_start("omp"))
        assert "oh-my-pi has no login of its own" in capsys.readouterr().err
    elif scenario == "sad":
        s.no_model_note(key_start("claude"))
        s.no_model_note(key_start("omp", "--api-key", "api.anthropic.com=ANTHROPIC_API_KEY"))
        assert capsys.readouterr().err == ""
    else:  # a key of no provider of the agent's own, a kept HOME, a dry run
        s.no_model_note(key_start("vibe", "--api-key", "api.anthropic.com=ANTHROPIC_API_KEY"))
        assert "api.anthropic.com is for no provider" in capsys.readouterr().err.replace("the key of ", "")
        s.no_model_note(key_start("omp", "--state-dir", str(tmp_path / "kept")))
        s.no_model_note(key_start("omp", "--dry-run"))
        s.no_model_note(key_start("opencode2"))  # (OpenCode Zen's free models)
        assert capsys.readouterr().err == ""

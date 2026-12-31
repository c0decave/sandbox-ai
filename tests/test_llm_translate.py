"""API translation in the LLM relay (user decision 2026-12-12: every agent works with every LLM server): Claude Code's
Anthropic Messages API and Codex's OpenAI Responses API on a server that has Chat Completions only.

Unit tests of the mappings both ways (requests, answers, streams with tool calls split across chunks, errors, the
token count), and end to end through the real proxy (ProxyServer) with a fake server that has /v1/chat/completions
and nothing else - the requests are those the two agents send (Claude Code: system blocks with cache_control,
tool_use/tool_result blocks, tools with input_schema, thinking; Codex: instructions, input items, function_call and
function_call_output items, freeform tools, namespace tools)."""
import json
import shutil
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import llm_chat_only as chat  # noqa: E402 - the chat-only server and the real proxy in front of it

rt, llm = chat.rt, chat.llm
needs_openssl = pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")


def entry(**changes):
    found = {"name": "gw", "kind": "openai-compatible", "sent": {api: list(keys) for api, keys in
                                                                llm.SENT["openai-compatible"].items()},
             "translate": {"messages": True, "responses": True}}
    found.update(changes)
    return found


BASH = {"name": "Bash", "description": "Run a command.", "input_schema": {
    "type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}}


def claude_request(**changes):
    """A request of Claude Code: system blocks, a tool call and its result with a system-reminder beside it."""
    document = {
        "model": "m", "max_tokens": 32000, "stream": True, "temperature": 1,
        "system": [{"type": "text", "text": "You are Claude Code.", "cache_control": {"type": "ephemeral"}},
                   {"type": "text", "text": "Be brief."}],
        "tools": [BASH], "tool_choice": {"type": "auto"}, "metadata": {"user_id": "u"},
        "messages": [
            {"role": "user", "content": [{"type": "text", "text": "list the files"}]},
            {"role": "assistant", "content": [
                {"type": "text", "text": "Running ls."},
                {"type": "tool_use", "id": "toolu_01", "name": "Bash", "input": {"command": "ls"}}]},
            {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": "toolu_01", "content": "a.txt\nb.txt"},
                {"type": "text", "text": "<system-reminder>x</system-reminder>"}]}]}
    document.update(changes)
    return document


# --- the request: Messages -> Chat Completions -------------------------------------------------------------------------

def test_messages_request_system_messages_tools_and_results():
    made, info = rt.llm_xlate_request("messages", claude_request(), entry())
    assert made["model"] == "m" and made["stream"] is True and made["stream_options"] == {"include_usage": True}
    assert made["messages"][0] == {"role": "system", "content": "You are Claude Code.\n\nBe brief."}
    assert made["messages"][1] == {"role": "user", "content": "list the files"}
    assistant = made["messages"][2]
    assert assistant["role"] == "assistant" and assistant["content"] == "Running ls."
    assert assistant["tool_calls"] == [{"id": "toolu_01", "type": "function",
                                        "function": {"name": "Bash", "arguments": '{"command":"ls"}'}}]
    # the tool result is a tool message, the text beside it a user message after it
    assert made["messages"][3] == {"role": "tool", "tool_call_id": "toolu_01", "content": "a.txt\nb.txt"}
    assert made["messages"][4] == {"role": "user", "content": "<system-reminder>x</system-reminder>"}
    assert made["tools"] == [{"type": "function", "function": {
        "name": "Bash", "description": "Run a command.", "parameters": BASH["input_schema"]}}]
    assert made["tool_choice"] == "auto" and made["temperature"] == 1 and made["max_tokens"] == 32000
    assert "metadata" in info["ignored"]
    assert "cache_control" not in json.dumps(made)


@pytest.mark.parametrize("choice,expected,extra", [
    ({"type": "auto"}, "auto", {}),
    ({"type": "any"}, "required", {}),
    ({"type": "none"}, "none", {}),
    ({"type": "tool", "name": "Bash"}, {"type": "function", "function": {"name": "Bash"}}, {}),
    ({"type": "auto", "disable_parallel_tool_use": True}, "auto", {"parallel_tool_calls": False}),
])
def test_messages_tool_choice(choice, expected, extra):
    made, _ = rt.llm_xlate_request("messages", claude_request(tool_choice=choice), entry())
    assert made["tool_choice"] == expected
    assert {key: made[key] for key in extra} == extra


def test_messages_without_tools_has_no_tool_fields():
    document = claude_request(tools=[], tool_choice={"type": "auto"})
    document["messages"] = [{"role": "user", "content": "hi"}]
    made, _ = rt.llm_xlate_request("messages", document, entry())
    assert "tools" not in made and "tool_choice" not in made


def test_messages_images_and_images_in_results():
    png = {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "iVBORw0K"}}
    url = {"type": "image", "source": {"type": "url", "url": "https://example.org/a.png"}}
    document = claude_request(messages=[
        {"role": "user", "content": [{"type": "text", "text": "what is this?"}, png, url]},
        {"role": "assistant", "content": [{"type": "tool_use", "id": "t", "name": "Bash", "input": {}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": [
            {"type": "text", "text": "see"}, png]}]}])
    made, _ = rt.llm_xlate_request("messages", document, entry())
    assert made["messages"][1]["content"] == [
        {"type": "text", "text": "what is this?"},
        {"type": "image_url", "image_url": {"url": "data:image/png;base64,iVBORw0K"}},
        {"type": "image_url", "image_url": {"url": "https://example.org/a.png"}}]
    # an image of a tool result cannot sit in a tool message: a user message after it carries it
    assert made["messages"][3] == {"role": "tool", "tool_call_id": "t", "content": "see"}
    assert made["messages"][4]["content"][1] == {"type": "image_url",
                                                 "image_url": {"url": "data:image/png;base64,iVBORw0K"}}


def test_messages_an_image_for_a_model_that_reads_none_is_an_error_in_the_turn_it_comes_in():
    png = {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "AA"}}
    here = claude_request(messages=[{"role": "user", "content": [png]}])
    with pytest.raises(rt.LlmXlateRefused) as caught:
        rt.llm_xlate_request("messages", here, entry(lacks={"m": ["images"]}))
    assert caught.value.feature == "images" and "does not read images" in caught.value.text
    # an earlier turn's image (the conversation went on): a note in its place, never dropped silently
    later = claude_request(messages=[{"role": "user", "content": [png]},
                                     {"role": "assistant", "content": [{"type": "text", "text": "a cat"}]},
                                     {"role": "user", "content": "and now?"}])
    made, info = rt.llm_xlate_request("messages", later, entry(lacks={"m": ["images"]}))
    assert made["messages"][1]["content"] == "[an image was here: this model does not read images]"
    assert info["images_dropped"] == 1


def test_messages_documents_and_server_tools_are_refused_in_words():
    pdf = {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": "AA"}}
    with pytest.raises(rt.LlmXlateRefused) as caught:
        rt.llm_xlate_request("messages", claude_request(messages=[{"role": "user", "content": [pdf]}]), entry())
    assert caught.value.feature == "documents"
    text = {"type": "document", "source": {"type": "text", "media_type": "text/plain", "data": "plain"}}
    made, _ = rt.llm_xlate_request("messages", claude_request(messages=[{"role": "user", "content": [text]}]), entry())
    assert made["messages"][1]["content"] == "plain"
    # a server tool is left out (said in the record); forcing it is an error
    web = {"type": "web_search_20250305", "name": "web_search"}
    made, info = rt.llm_xlate_request("messages", claude_request(tools=[BASH, web]), entry())
    assert len(made["tools"]) == 1 and info["left_out"] == ["web_search"]
    with pytest.raises(rt.LlmXlateRefused):
        rt.llm_xlate_request("messages", claude_request(tools=[BASH, web],
                                                         tool_choice={"type": "tool", "name": "web_search"}), entry())


def test_messages_thinking_goes_to_a_model_that_reasons_and_is_said_to_be_ignored_for_the_rest():
    document = claude_request(thinking={"type": "enabled", "budget_tokens": 1024})
    made, info = rt.llm_xlate_request("messages", document, entry(reasons=["m"]))
    assert made["reasoning_effort"] == "low" and "thinking" not in info.get("ignored", [])
    made, info = rt.llm_xlate_request("messages", claude_request(thinking={"type": "enabled", "budget_tokens": 20000}),
                                      entry(reasons=["m"]))
    assert made["reasoning_effort"] == "high"
    made, info = rt.llm_xlate_request("messages", document, entry())
    assert "reasoning_effort" not in made and "thinking" in info["ignored"]
    made, _ = rt.llm_xlate_request("messages", document, entry(reasons=["m"], provider="openrouter"))
    assert made["reasoning"] == {"effort": "low"} and made["usage"] == {"include": True}


def test_messages_earlier_thinking_blocks_are_left_out_and_counted():
    document = claude_request(messages=[
        {"role": "user", "content": "q"},
        {"role": "assistant", "content": [{"type": "thinking", "thinking": "hm", "signature": "s"},
                                          {"type": "text", "text": "a"}]},
        {"role": "user", "content": "q2"}])
    made, info = rt.llm_xlate_request("messages", document, entry())
    assert made["messages"][2] == {"role": "assistant", "content": "a"} and info["thinking_dropped"] == 1


def test_messages_sampling_follows_what_the_servers_kind_takes_on_chat_completions():
    document = claude_request(top_p=0.9, top_k=40, stop_sequences=["END"])
    made, _ = rt.llm_xlate_request("messages", document, entry())
    assert made["top_p"] == 0.9 and "top_k" not in made and made["stop"] == ["END"]
    llama = entry(kind="llamacpp", sent={"chat": list(llm.SENT["llamacpp"]["chat"])})
    made, _ = rt.llm_xlate_request("messages", {**document, "extra_params": {"min_p": 0.05}}, llama)
    assert made["top_k"] == 40 and made["min_p"] == 0.05
    openai = entry(host="api.openai.com")
    assert "max_completion_tokens" in rt.llm_xlate_request("messages", document, openai)[0]


def test_messages_mistral_gets_its_own_ids_and_no_user_message_after_a_tool_message():
    made, _ = rt.llm_xlate_request("messages", claude_request(), entry(provider="mistral"))
    assert "stream_options" not in made
    call = made["messages"][2]["tool_calls"][0]["id"]
    assert len(call) == 9 and made["messages"][3]["tool_call_id"] == call
    assert [m["role"] for m in made["messages"]] == ["system", "user", "assistant", "tool"]
    assert made["messages"][3]["content"].endswith("<system-reminder>x</system-reminder>")


# --- the request: Responses -> Chat Completions ------------------------------------------------------------------------

def shell(name="exec_command"):
    return {"type": "function", "name": name, "description": "Runs a command.", "strict": False,
            "parameters": {"type": "object", "properties": {"cmd": {"type": "string"}}, "required": ["cmd"]}}


def codex_request(**changes):
    document = {
        "model": "m", "instructions": "You are Codex.", "stream": True, "store": False, "parallel_tool_calls": True,
        "tool_choice": "auto", "include": ["reasoning.encrypted_content"], "prompt_cache_key": "k",
        "reasoning": {"effort": "medium", "summary": "auto"}, "text": {"verbosity": "medium"},
        "tools": [shell()],
        "input": [
            {"type": "message", "role": "developer", "content": [{"type": "input_text", "text": "<permissions>"}]},
            {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "list the files"}]},
            {"type": "reasoning", "summary": [], "encrypted_content": "xx"},
            {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "Running ls."}]},
            {"type": "function_call", "call_id": "call_1", "name": "exec_command", "arguments": '{"cmd":"ls"}'},
            {"type": "function_call_output", "call_id": "call_1", "output": "a.txt\nb.txt"}]}
    document.update(changes)
    return document


def test_responses_request_instructions_input_items_and_tools():
    made, info = rt.llm_xlate_request("responses", codex_request(), entry())
    assert [m["role"] for m in made["messages"]] == ["system", "system", "user", "assistant", "tool"]
    assert made["messages"][0] == {"role": "system", "content": "You are Codex."}
    assert made["messages"][1] == {"role": "system", "content": "<permissions>"}
    assistant = made["messages"][3]
    assert assistant["content"] == "Running ls." and assistant["tool_calls"] == [
        {"id": "call_1", "type": "function", "function": {"name": "exec_command", "arguments": '{"cmd":"ls"}'}}]
    assert made["messages"][4] == {"role": "tool", "tool_call_id": "call_1", "content": "a.txt\nb.txt"}
    assert made["tools"][0]["function"]["name"] == "exec_command" and "strict" not in made["tools"][0]["function"]
    assert made["tool_choice"] == "auto" and made["stream_options"] == {"include_usage": True}
    assert info["reasoning_dropped"] == 1 and "reasoning" in info["ignored"]
    for dropped in ("store", "include", "prompt_cache_key", "text", "input", "instructions"):
        assert dropped not in made


def test_responses_freeform_tools_become_functions_with_one_string_and_back():
    patch = {"type": "custom", "name": "apply_patch", "description": "Edit files.",
             "format": {"type": "grammar", "syntax": "lark", "definition": "start: /.+/"}}
    items = codex_request()["input"] + [
        {"type": "custom_tool_call", "call_id": "call_2", "name": "apply_patch", "input": "*** Begin Patch"},
        {"type": "custom_tool_call_output", "call_id": "call_2", "output": "done"}]
    made, info = rt.llm_xlate_request("responses", codex_request(tools=[shell(), patch], input=items), entry())
    function = made["tools"][1]["function"]
    assert function["name"] == "apply_patch" and function["parameters"]["required"] == ["input"]
    assert "start: /.+/" in function["description"] and info["custom"] == ["apply_patch"]
    call = made["messages"][-2]
    assert call["tool_calls"][0]["function"] == {"name": "apply_patch", "arguments": '{"input":"*** Begin Patch"}'}
    assert made["messages"][-1] == {"role": "tool", "tool_call_id": "call_2", "content": "done"}


def test_responses_server_tools_and_unknown_items_are_left_out_in_the_record():
    web = {"type": "web_search"}
    items = codex_request()["input"] + [{"type": "web_search_call", "id": "w", "status": "completed"}]
    made, info = rt.llm_xlate_request("responses", codex_request(tools=[shell(), web], input=items), entry())
    assert len(made["tools"]) == 1 and info["left_out"] == ["web_search"] and info["items_left_out"] == ["web_search_call"]


def test_responses_input_as_a_string_images_and_tool_output_lists():
    made, _ = rt.llm_xlate_request("responses", {"model": "m", "input": "hello"}, entry())
    assert made["messages"] == [{"role": "user", "content": "hello"}]
    items = [{"type": "message", "role": "user", "content": [
        {"type": "input_text", "text": "see"}, {"type": "input_image", "image_url": "data:image/png;base64,AA"}]},
        {"type": "function_call", "call_id": "c", "name": "x", "arguments": "{}"},
        {"type": "function_call_output", "call_id": "c", "output": [{"type": "input_text", "text": "one"},
                                                                    {"type": "input_text", "text": "two"}]}]
    made, _ = rt.llm_xlate_request("responses", {"model": "m", "input": items}, entry())
    assert made["messages"][0]["content"][1] == {"type": "image_url", "image_url": {"url": "data:image/png;base64,AA"}}
    assert made["messages"][2] == {"role": "tool", "tool_call_id": "c", "content": "one\ntwo"}
    with pytest.raises(rt.LlmXlateRefused):
        rt.llm_xlate_request("responses", {"model": "m", "input": items[:1]}, entry(lacks={"m": ["images"]}))


def test_responses_previous_response_id_continues_the_conversation_kept():
    memory = rt.LlmXlateMemory()
    first = codex_request(input=[{"type": "message", "role": "user", "content": "hi"}])
    chat_request, info = rt.llm_xlate_request("responses", first, entry(), memory)
    answer = rt.llm_xlate_answer("responses", entry(), first, chat_request, info, memory)
    out = answer.feed(chat.sse(chat.chunk({"content": "hello"}), chat.chunk({}, "stop")))
    out += answer.flush()
    done = [data for _, data in chat.events(out) if data["type"] == "response.completed"][0]
    ident = done["response"]["id"]
    second = {"model": "m", "previous_response_id": ident, "instructions": "You are Codex.",
              "input": [{"type": "message", "role": "user", "content": "and then?"}]}
    made, _ = rt.llm_xlate_request("responses", second, entry(), memory)
    assert [m["role"] for m in made["messages"]] == ["system", "user", "assistant", "user"]
    assert made["messages"][2]["content"] == "hello"
    with pytest.raises(rt.LlmXlateRefused, match="resp_nope"):
        rt.llm_xlate_request("responses", {**second, "previous_response_id": "resp_nope"}, entry(), memory)


# --- the answer: Chat Completions -> Messages --------------------------------------------------------------------------

def run_stream(api, payload, document=None, step=0, **options):
    """The events a translator makes of the chat stream PAYLOAD, fed whole or in pieces of STEP bytes."""
    document = document or ({"model": "m", "stream": True} if api == "messages" else {"model": "m", "stream": True,
                                                                                       "input": "x"})
    made, info = rt.llm_xlate_request(api, document, entry(**options))
    answer = rt.llm_xlate_answer(api, entry(**options), document, made, info)
    out = b""
    if step:
        for i in range(0, len(payload), step):
            out += answer.feed(payload[i:i + step])
    else:
        out = answer.feed(payload)
    return chat.events(out + answer.flush()), answer


def kinds(found):
    return [name for name, _ in found]


def test_stream_text_ends_with_message_delta_and_stop():
    payload = chat.sse(chat.chunk({"role": "assistant", "content": ""}), chat.chunk({"content": "Hel"}),
                       chat.chunk({"content": "lo"}), chat.chunk({}, "stop"),
                       chat.chunk(usage={"prompt_tokens": 12, "completion_tokens": 2}))
    found, _ = run_stream("messages", payload)
    assert kinds(found) == ["message_start", "ping", "content_block_start", "content_block_delta",
                            "content_block_delta", "content_block_stop", "message_delta", "message_stop"]
    assert found[0][1]["message"]["model"] == "m" and found[0][1]["message"]["role"] == "assistant"
    assert [d["delta"]["text"] for n, d in found if n == "content_block_delta"] == ["Hel", "lo"]
    delta = found[-2][1]
    assert delta["delta"] == {"stop_reason": "end_turn", "stop_sequence": None}
    assert delta["usage"] == {"input_tokens": 12, "output_tokens": 2, "cache_creation_input_tokens": 0,
                              "cache_read_input_tokens": 0}


def test_stream_tool_calls_split_across_chunks_and_parallel_calls():
    payload = chat.sse(
        chat.chunk({"role": "assistant", "content": "Let me look."}),
        chat.chunk({"tool_calls": [{"index": 0, "id": "call_a", "type": "function",
                                    "function": {"name": "Bash", "arguments": ""}}]}),
        chat.chunk({"tool_calls": [{"index": 0, "function": {"arguments": '{"comm'}}]}),
        chat.chunk({"tool_calls": [{"index": 0, "function": {"arguments": 'and":"ls -la ü"}'}}]}),
        chat.chunk({"tool_calls": [{"index": 1, "id": "call_b", "type": "function",
                                    "function": {"name": "Read", "arguments": '{"path":"x"}'}}]}),
        chat.chunk({}, "tool_calls"), chat.chunk(usage={"prompt_tokens": 50, "completion_tokens": 9}))
    for step in (0, 1, 7, 64):
        found, answer = run_stream("messages", payload, step=step)
        starts = [d["content_block"] for n, d in found if n == "content_block_start"]
        assert [b["type"] for b in starts] == ["text", "tool_use", "tool_use"], step
        assert [(b["id"], b["name"]) for b in starts[1:]] == [("call_a", "Bash"), ("call_b", "Read")]
        # each block closed before the next starts, indexes in order
        flow = [(n, d.get("index")) for n, d in found if n.startswith("content_block")]
        assert flow == [("content_block_start", 0), ("content_block_delta", 0), ("content_block_stop", 0),
                        ("content_block_start", 1), ("content_block_delta", 1), ("content_block_delta", 1),
                        ("content_block_stop", 1), ("content_block_start", 2), ("content_block_delta", 2),
                        ("content_block_stop", 2)], step
        arguments = {}
        for n, d in found:
            if n == "content_block_delta" and d["delta"]["type"] == "input_json_delta":
                arguments[d["index"]] = arguments.get(d["index"], "") + d["delta"]["partial_json"]
        assert json.loads(arguments[1]) == {"command": "ls -la ü"} and json.loads(arguments[2]) == {"path": "x"}
        assert found[-2][1]["delta"]["stop_reason"] == "tool_use" and not answer.problems


def test_stream_a_server_that_numbers_every_call_zero_and_gives_each_its_own_id():
    payload = chat.sse(
        chat.chunk({"tool_calls": [{"index": 0, "id": "c1", "function": {"name": "A", "arguments": "{}"}}]}),
        chat.chunk({"tool_calls": [{"index": 0, "id": "c2", "function": {"name": "B", "arguments": "{}"}}]}),
        chat.chunk({}, "tool_calls"))
    found, answer = run_stream("messages", payload)
    assert [d["content_block"]["name"] for n, d in found if n == "content_block_start"] == ["A", "B"]
    assert not answer.problems


def test_stream_a_call_without_an_id_gets_one_and_arguments_may_be_an_object():
    payload = chat.sse(chat.chunk({"tool_calls": [{"index": 0, "function": {"name": "A", "arguments": {"x": 1}}}]}),
                       chat.chunk({}, "stop"))
    found, _ = run_stream("messages", payload)
    start = [d for n, d in found if n == "content_block_start"][0]["content_block"]
    assert start["id"].startswith("toolu_") and start["name"] == "A"
    assert [d["delta"]["partial_json"] for n, d in found if n == "content_block_delta"] == ['{"x":1}']
    assert found[-2][1]["delta"]["stop_reason"] == "tool_use"  # (a call with the server's "stop": it is one)


def test_stream_reasoning_becomes_a_thinking_block_before_the_text():
    payload = chat.sse(chat.chunk({"reasoning_content": "hmm "}), chat.chunk({"reasoning": "ok"}),
                       chat.chunk({"content": "42"}), chat.chunk({}, "stop"))
    found, _ = run_stream("messages", payload)
    starts = [d["content_block"]["type"] for n, d in found if n == "content_block_start"]
    assert starts == ["thinking", "text"]
    deltas = [d["delta"] for n, d in found if n == "content_block_delta"]
    assert deltas == [{"type": "thinking_delta", "thinking": "hmm "}, {"type": "thinking_delta", "thinking": "ok"},
                      {"type": "text_delta", "text": "42"}]


def test_stream_finish_reasons_usage_cache_and_estimates():
    for finish, reason in (("length", "max_tokens"), ("content_filter", "refusal"), ("stop", "end_turn")):
        found, _ = run_stream("messages", chat.sse(chat.chunk({"content": "x"}), chat.chunk({}, finish)))
        assert found[-2][1]["delta"]["stop_reason"] == reason
    cached = chat.sse(chat.chunk({"content": "x"}), chat.chunk({}, "stop"),
                      chat.chunk(usage={"prompt_tokens": 100, "completion_tokens": 5,
                                        "prompt_tokens_details": {"cached_tokens": 60}, "cost": 0.5}))
    found, _ = run_stream("messages", cached)
    assert found[-2][1]["usage"] == {"input_tokens": 40, "output_tokens": 5, "cache_creation_input_tokens": 0,
                                     "cache_read_input_tokens": 60, "cost": 0.5}
    # a server that says nothing of the usage: an estimate, never zero for a prompt that was there
    found, _ = run_stream("messages", chat.sse(chat.chunk({"content": "x" * 70}), chat.chunk({}, "stop")),
                          {"model": "m", "stream": True, "messages": [{"role": "user", "content": "y" * 700}]})
    assert found[-2][1]["usage"]["input_tokens"] > 0 and found[-2][1]["usage"]["output_tokens"] > 0


def test_stream_empty_content_and_unicode_split_inside_a_character():
    found, _ = run_stream("messages", chat.sse(chat.chunk({"content": ""}), chat.chunk({}, "stop")))
    assert kinds(found) == ["message_start", "ping", "message_delta", "message_stop"]
    payload = chat.sse(chat.chunk({"content": "日本語 ü 😀"}), chat.chunk({}, "stop"))
    for step in (1, 2, 3, 5):
        found, _ = run_stream("messages", payload, step=step)
        assert [d["delta"]["text"] for n, d in found if n == "content_block_delta"] == ["日本語 ü 😀"]


def test_stream_comments_are_pings_crlf_lines_work_and_a_stream_without_a_final_blank_line():
    payload = b": OPENROUTER PROCESSING\r\n\r\n" + chat.sse(chat.chunk({"content": "a"}), chat.chunk({}, "stop"),
                                                            sep=b"\r\n\r\n")
    found, _ = run_stream("messages", payload)
    assert kinds(found)[0] == "ping" and kinds(found)[-1] == "message_stop"
    no_done = b"data: " + json.dumps(chat.chunk({"content": "a"})).encode() + b"\n\ndata: " + \
        json.dumps(chat.chunk({}, "stop")).encode()
    found, _ = run_stream("messages", no_done)
    assert kinds(found)[-1] == "message_stop"


def test_stream_that_ends_without_a_finish_reason_or_with_an_error_is_an_error_event():
    found, _ = run_stream("messages", b"data: " + json.dumps(chat.chunk({"content": "a"})).encode() + b"\n\n")
    assert kinds(found)[-1] == "error" and found[-1][1]["error"]["type"] == "api_error"
    assert "ended before it said why" in found[-1][1]["error"]["message"]
    found, _ = run_stream("messages", chat.sse(chat.chunk({"content": "a"}), {"error": {"message": "boom", "code": 500}}))
    assert kinds(found)[-1] == "error" and found[-1][1]["error"]["message"] == "boom"
    found, _ = run_stream("messages", b"data: [DONE]\n\n")
    assert kinds(found)[-1] == "error"


def test_whole_answer_text_and_tool_calls_and_empty_content():
    answer = {"id": "chatcmpl-9", "model": "m", "choices": [{"index": 0, "finish_reason": "tool_calls", "message": {
        "role": "assistant", "content": None, "reasoning_content": "think",
        "tool_calls": [{"id": "call_1", "type": "function", "function": {"name": "Bash",
                                                                          "arguments": '{"command":"ls"}'}},
                       {"id": "call_2", "type": "function", "function": {"name": "Read", "arguments": "{oops"}}]}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 3, "prompt_tokens_details": {"cached_tokens": 4}}}
    made, info = rt.llm_xlate_request("messages", claude_request(stream=False), entry())
    translated = rt.llm_xlate_answer("messages", entry(), claude_request(stream=False), made, info)
    message = json.loads(translated.whole(json.dumps(answer).encode()))
    assert message["type"] == "message" and message["role"] == "assistant" and message["model"] == "m"
    assert message["content"][0] == {"type": "thinking", "thinking": "think", "signature": ""}
    assert message["content"][1] == {"type": "tool_use", "id": "call_1", "name": "Bash", "input": {"command": "ls"}}
    assert message["content"][2]["input"] == {"_invalid_arguments": "{oops"}  # (never a silent {})
    assert message["stop_reason"] == "tool_use"
    assert message["usage"] == {"input_tokens": 6, "output_tokens": 3, "cache_creation_input_tokens": 0,
                                "cache_read_input_tokens": 4}
    empty = {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": ""}}]}
    translated = rt.llm_xlate_answer("messages", entry(), claude_request(stream=False), made, info)
    assert json.loads(translated.whole(json.dumps(empty).encode()))["content"] == []


def test_whole_answer_for_a_stream_that_was_asked_for_is_the_events_of_the_message():
    answer = {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "hi"}}]}
    made, info = rt.llm_xlate_request("messages", claude_request(), entry())
    translated = rt.llm_xlate_answer("messages", entry(), claude_request(), made, info)
    found = chat.events(translated.whole(json.dumps(answer).encode()))
    assert kinds(found) == ["message_start", "content_block_start", "content_block_delta", "content_block_stop",
                            "message_delta", "message_stop"]


def test_a_body_that_is_one_document_is_kept_until_it_ends_whatever_its_pieces():
    answer = json.dumps({"choices": [{"index": 0, "finish_reason": "stop", "message": {"content": "ok"}}]}).encode()
    made, info = rt.llm_xlate_request("messages", claude_request(stream=False), entry())
    translated = rt.llm_xlate_answer("messages", entry(), claude_request(stream=False), made, info)
    out = b"".join(translated.feed(answer[i:i + 5]) for i in range(0, len(answer), 5))
    assert out == b"" and json.loads(translated.flush())["content"] == [{"type": "text", "text": "ok"}]


# --- the answer: Chat Completions -> Responses -------------------------------------------------------------------------

def test_responses_stream_text_events_in_order_with_usage():
    payload = chat.sse(chat.chunk({"role": "assistant", "content": "Hel"}), chat.chunk({"content": "lo"}),
                       chat.chunk({}, "stop"),
                       chat.chunk(usage={"prompt_tokens": 20, "completion_tokens": 4,
                                         "prompt_tokens_details": {"cached_tokens": 8}}))
    found, _ = run_stream("responses", payload)
    assert kinds(found) == ["response.created", "response.in_progress", "response.output_item.added",
                            "response.content_part.added", "response.output_text.delta", "response.output_text.delta",
                            "response.output_text.done", "response.content_part.done", "response.output_item.done",
                            "response.completed"]
    assert [d["sequence_number"] for _, d in found] == list(range(len(found)))
    assert [d["delta"] for n, d in found if n == "response.output_text.delta"] == ["Hel", "lo"]
    done = found[-1][1]["response"]
    assert done["status"] == "completed" and done["output"][0]["content"][0]["text"] == "Hello"
    assert done["usage"] == {"input_tokens": 20, "input_tokens_details": {"cached_tokens": 8}, "output_tokens": 4,
                             "output_tokens_details": {"reasoning_tokens": 0}, "total_tokens": 24}
    assert found[0][1]["response"]["id"] == done["id"] and done["id"].startswith("resp_")


def test_responses_stream_function_calls_arguments_split_and_freeform_calls():
    payload = chat.sse(
        chat.chunk({"tool_calls": [{"index": 0, "id": "call_a", "function": {"name": "exec_command",
                                                                              "arguments": ""}}]}),
        chat.chunk({"tool_calls": [{"index": 0, "function": {"arguments": '{"cmd":'}}]}),
        chat.chunk({"tool_calls": [{"index": 0, "function": {"arguments": '"ls"}'}}]}),
        chat.chunk({"tool_calls": [{"index": 1, "id": "call_b", "function": {
            "name": "apply_patch", "arguments": '{"input":"*** Begin Patch\\n*** End Patch"}'}}]}),
        chat.chunk({}, "tool_calls"))
    document = {"model": "m", "stream": True, "tools": [shell(), {"type": "custom", "name": "apply_patch"}],
                "input": "x"}
    for step in (0, 3):
        found, _ = run_stream("responses", payload, document, step=step)
        added = [d["item"] for n, d in found if n == "response.output_item.added"]
        assert [(i["type"], i["name"]) for i in added] == [("function_call", "exec_command"),
                                                           ("custom_tool_call", "apply_patch")]
        assert "".join(d["delta"] for n, d in found if n == "response.function_call_arguments.delta") == '{"cmd":"ls"}'
        done = [d["item"] for n, d in found if n == "response.output_item.done"]
        assert done[0] == {"id": done[0]["id"], "type": "function_call", "status": "completed", "call_id": "call_a",
                           "name": "exec_command", "arguments": '{"cmd":"ls"}'}
        assert done[1]["type"] == "custom_tool_call" and done[1]["input"] == "*** Begin Patch\n*** End Patch"
        assert done[1]["call_id"] == "call_b"
        assert [d["output_index"] for n, d in found if n == "response.output_item.added"] == [0, 1]
        assert found[-1][1]["response"]["output"] == done


def test_responses_stream_reasoning_item_and_length_makes_it_incomplete():
    payload = chat.sse(chat.chunk({"reasoning_content": "thinking"}), chat.chunk({"content": "x"}),
                       chat.chunk({}, "length"))
    found, _ = run_stream("responses", payload)
    added = [d["item"]["type"] for n, d in found if n == "response.output_item.added"]
    assert added == ["reasoning", "message"] and kinds(found)[-1] == "response.incomplete"
    assert found[-1][1]["response"]["incomplete_details"] == {"reason": "max_output_tokens"}


def test_responses_stream_errors_are_response_failed_with_the_codes_codex_knows():
    found, _ = run_stream("responses", chat.sse(chat.chunk({"content": "a"}), {"error": {
        "message": "This model's maximum context length is 8192 tokens", "code": "context_length_exceeded"}}))
    assert kinds(found)[-1] == "response.failed"
    assert found[-1][1]["response"]["error"]["code"] == "context_length_exceeded"
    found, _ = run_stream("responses", b"data: " + json.dumps(chat.chunk({"content": "a"})).encode() + b"\n\n")
    assert kinds(found)[-1] == "response.failed"


def test_responses_whole_answer_is_one_response_with_output_items():
    answer = {"id": "x", "model": "m", "choices": [{"index": 0, "finish_reason": "tool_calls", "message": {
        "role": "assistant", "content": "ok", "tool_calls": [{"id": "call_1", "type": "function", "function": {
            "name": "exec_command", "arguments": '{"cmd":"ls"}'}}]}}], "usage": {"prompt_tokens": 3,
                                                                                  "completion_tokens": 2}}
    document = codex_request(stream=False)
    made, info = rt.llm_xlate_request("responses", document, entry())
    translated = rt.llm_xlate_answer("responses", entry(), document, made, info)
    response = json.loads(translated.whole(json.dumps(answer).encode()))
    assert response["object"] == "response" and response["status"] == "completed"
    assert [item["type"] for item in response["output"]] == ["message", "function_call"]
    assert response["output"][1]["arguments"] == '{"cmd":"ls"}' and response["usage"]["total_tokens"] == 5


# --- errors, the token count, the model list ------------------------------------------------------------------------

@pytest.mark.parametrize("status,kind", [(400, "invalid_request_error"), (401, "authentication_error"),
                                         (403, "permission_error"), (404, "not_found_error"),
                                         (413, "request_too_large"), (429, "rate_limit_error"),
                                         (500, "api_error"), (503, "api_error"), (529, "overloaded_error")])
def test_error_shapes(status, kind):
    body = json.dumps({"error": {"message": "nope", "type": "server_error", "code": "x"}}).encode()
    messages = json.loads(rt.llm_xlate_error("messages", status, body))
    assert messages == {"type": "error", "error": {"type": kind, "message": "nope"}}
    openai = json.loads(rt.llm_xlate_error("responses", status, body))
    assert openai["error"]["message"] == "nope" and openai["error"]["code"] == "x"


def test_error_context_overflow_is_said_the_way_each_agent_compacts_on():
    body = json.dumps({"error": {"message": "This model's maximum context length is 8192 tokens. However, you "
                                            "requested 9000 tokens", "code": "context_length_exceeded",
                                 "type": "invalid_request_error"}}).encode()
    messages = json.loads(rt.llm_xlate_error("messages", 400, body))
    assert messages["error"]["message"].startswith("prompt is too long: 9000 tokens > 8192 maximum")
    assert json.loads(rt.llm_xlate_error("responses", 400, body))["error"]["code"] == "context_length_exceeded"
    plain = json.loads(rt.llm_xlate_error("messages", 400, b'{"error":{"message":"context length exceeded"}}'))
    assert plain["error"]["message"].startswith("prompt is too long")


def test_error_bodies_that_are_not_openai_shaped():
    assert json.loads(rt.llm_xlate_error("messages", 502, b"<html>Bad gateway</html>"))["error"] == {
        "type": "api_error", "message": "<html>Bad gateway</html>"}
    assert json.loads(rt.llm_xlate_error("messages", 422, b'{"detail":"bad field"}'))["error"]["message"] == "bad field"
    assert json.loads(rt.llm_xlate_error("messages", 500, b""))["error"]["message"] == \
        "the model server answered HTTP 500"
    assert json.loads(rt.llm_xlate_error("messages", 400, b'{"error":"plain text"}'))["error"]["message"] == "plain text"


def test_count_tokens_is_an_estimate_and_the_model_list_anthropics():
    counted = json.loads(rt.llm_xlate_count_tokens(claude_request()))
    assert counted["input_tokens"] > 20
    assert json.loads(rt.llm_xlate_count_tokens({}))["input_tokens"] == 0
    listing = rt.llm_xlate_models("messages", json.dumps({"object": "list", "data": [
        {"id": "a", "created": 1700000000}, {"id": "b"}, {"nope": 1}]}).encode())
    found = json.loads(listing)
    assert [m["id"] for m in found["data"]] == ["a", "b"] and found["has_more"] is False
    assert found["data"][0] == {"type": "model", "id": "a", "display_name": "a", "created_at": "2023-11-14T22:13:20Z"}
    assert rt.llm_xlate_models("responses", b"{}") == b"{}" and rt.llm_xlate_models("messages", b"x") == b"x"


def test_path_and_head_rewriting():
    assert rt.llm_xlate_path("/gw/v1/messages?beta=true") == "/gw/v1/chat/completions"
    assert rt.llm_xlate_path("/v1/responses") == "/v1/chat/completions"
    assert rt.llm_xlate_path("/v1/messages/count_tokens") is None and rt.llm_xlate_path("/v1/models") is None
    head = b"POST /v1/messages?beta=true HTTP/1.1\r\nHost: x\r\nanthropic-version: 2023-06-01\r\n" \
           b"anthropic-beta: a\r\nx-api-key: sk\r\nContent-Length: 3\r\n\r\n"
    moved = rt.llm_xlate_credentials(rt.llm_xlate_head(head, "/v1/chat/completions"))
    assert moved == b"POST /v1/chat/completions HTTP/1.1\r\nHost: x\r\nContent-Length: 3\r\nAuthorization: Bearer sk\r\n\r\n"


# --- end to end: the real proxy in front of a server with Chat Completions only ------------------------------------------

def answer_with(*chunks, status=200, split=0):
    def answer(document):
        return status, chat.sse(*chunks) if status == 200 else b"", True
    return answer


def stream_answer(*chunks):
    def answer(document):
        return 200, chat.sse(*chunks), True
    return answer


@needs_openssl
def test_e2e_claude_code_streams_a_tool_call_through_a_chat_only_server(tmp_path):
    server = chat.Server(stream_answer(
        chat.chunk({"role": "assistant", "content": "Running."}),
        chat.chunk({"tool_calls": [{"index": 0, "id": "call_1", "function": {"name": "Bash", "arguments": ""}}]}),
        chat.chunk({"tool_calls": [{"index": 0, "function": {"arguments": '{"command":"ls"}'}}]}),
        chat.chunk({}, "tool_calls"), chat.chunk(usage={"prompt_tokens": 30, "completion_tokens": 8})))
    relay = chat.Relay(tmp_path, server.port)
    try:
        head, body = chat.dechunk(relay.post("/v1/messages?beta=true", claude_request(), headers=[
            ("anthropic-version", "2023-06-01"), ("anthropic-beta", "x"),
            ("Authorization", f"Bearer {llm.PLACEHOLDER}"), ("User-Agent", "claude-cli/2.1.325 (external, cli)")]))
        assert b" 200 " in head.split(b"\r\n", 1)[0] and b"text/event-stream" in head.lower()
        found = chat.events(body)
        assert kinds(found)[0] == "message_start" and kinds(found)[-1] == "message_stop"
        assert [d["content_block"]["name"] for n, d in found
                if n == "content_block_start" and d["content_block"]["type"] == "tool_use"] == ["Bash"]
        assert found[-2][1]["delta"]["stop_reason"] == "tool_use" and found[-2][1]["usage"]["output_tokens"] == 8
        # what the server got: a Chat Completions request at /v1/chat/completions, the key swapped in, no Anthropic
        # headers
        assert chat.ChatOnly.paths == ["/v1/chat/completions"]
        sent = chat.ChatOnly.bodies[0]
        assert sent["messages"][0]["role"] == "system" and sent["tools"][0]["function"]["name"] == "Bash"
        assert not any(name.startswith("anthropic-") for name in chat.ChatOnly.headers[0])
        record = relay.records(1)[0]
        assert record["status"] == 200 and record["llm_translate"]["api"] == "messages"
    finally:
        relay.close()
        server.close()


@needs_openssl
def test_e2e_claude_code_without_streaming_chunked_json_and_the_count_tokens(tmp_path):
    reply = {"id": "chatcmpl-1", "model": "m", "choices": [{"index": 0, "finish_reason": "stop", "message": {
        "role": "assistant", "content": "Done."}}], "usage": {"prompt_tokens": 5, "completion_tokens": 2}}
    server = chat.Server(lambda document: (200, json.dumps(reply).encode(), False))
    relay = chat.Relay(tmp_path, server.port)
    try:
        for chunked in (False, True):
            chat.ChatOnly.chunked_json = chunked
            head, body = chat.dechunk(relay.post("/v1/messages", claude_request(stream=False)))
            assert b" 200 " in head.split(b"\r\n", 1)[0] and b"application/json" in head.lower()
            message = json.loads(body)
            assert message["content"] == [{"type": "text", "text": "Done."}] and message["stop_reason"] == "end_turn"
            if not chunked:
                assert int([l for l in head.split(b"\r\n") if l.lower().startswith(b"content-length")][0]
                           .split(b":")[1]) == len(body)
        served = len(chat.ChatOnly.bodies)
        head, body = chat.dechunk(relay.post("/v1/messages/count_tokens", claude_request()))
        assert b" 200 " in head.split(b"\r\n", 1)[0] and json.loads(body)["input_tokens"] > 20
        assert len(chat.ChatOnly.bodies) == served  # (answered by the relay: nothing went to the server)
    finally:
        relay.close()
        server.close()


@needs_openssl
def test_e2e_server_errors_come_back_in_the_agents_shape_with_their_status(tmp_path):
    error = json.dumps({"error": {"message": "This model's maximum context length is 4096 tokens. However, you "
                                            "requested 5000 tokens", "code": "context_length_exceeded"}}).encode()
    server = chat.Server(lambda document: (400, error, False))
    relay = chat.Relay(tmp_path, server.port)
    try:
        head, body = chat.dechunk(relay.post("/v1/messages", claude_request()))
        assert b" 400 " in head.split(b"\r\n", 1)[0]
        assert json.loads(body)["error"]["message"].startswith("prompt is too long: 5000 tokens > 4096 maximum")
        head, body = chat.dechunk(relay.post("/v1/responses", codex_request()))
        assert b" 400 " in head.split(b"\r\n", 1)[0] and json.loads(body)["error"]["code"] == "context_length_exceeded"
        records = relay.records(2)
        assert records[0]["llm_translate"]["error"] == 400
    finally:
        relay.close()
        server.close()


@needs_openssl
def test_e2e_a_request_the_server_has_no_place_for_is_a_400_in_the_agents_shape(tmp_path):
    server = chat.Server(stream_answer(chat.chunk({"content": "x"}), chat.chunk({}, "stop")))
    relay = chat.Relay(tmp_path, server.port, lacks={"m": ["images"]})
    try:
        png = {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "AA"}}
        head, body = chat.dechunk(relay.post("/v1/messages", claude_request(messages=[
            {"role": "user", "content": [{"type": "text", "text": "see"}, png]}])))
        assert b" 400 " in head.split(b"\r\n", 1)[0]
        message = json.loads(body)
        assert message["type"] == "error" and "does not read images" in message["error"]["message"]
        head, body = chat.dechunk(relay.post("/v1/responses", {"model": "m", "stream": True, "input": [
            {"type": "message", "role": "user", "content": [{"type": "input_image", "image_url": "data:image/png;base64,AA"}]}]}))
        assert b" 400 " in head.split(b"\r\n", 1)[0] and json.loads(body)["error"]["code"] == "images"
        assert chat.ChatOnly.bodies == []  # (nothing went to the server)
    finally:
        relay.close()
        server.close()


@needs_openssl
def test_e2e_codex_streams_function_calls_and_the_conversation_goes_on(tmp_path):
    server = chat.Server(stream_answer(
        chat.chunk({"role": "assistant", "content": "ok"}),
        chat.chunk({"tool_calls": [{"index": 0, "id": "call_9", "function": {
            "name": "exec_command", "arguments": '{"cmd":"pwd"}'}}]}),
        chat.chunk({}, "tool_calls"), chat.chunk(usage={"prompt_tokens": 40, "completion_tokens": 6})))
    chat.ChatOnly.split = 11  # (events cut in pieces of 11 bytes: lines arrive in parts)
    relay = chat.Relay(tmp_path, server.port, agent="codex")
    try:
        head, body = chat.dechunk(relay.post("/v1/responses", codex_request(), headers=[
            ("Authorization", f"Bearer {llm.PLACEHOLDER}")]))
        assert b" 200 " in head.split(b"\r\n", 1)[0]
        found = chat.events(body)
        assert kinds(found)[0] == "response.created" and kinds(found)[-1] == "response.completed"
        done = found[-1][1]["response"]
        assert [i["type"] for i in done["output"]] == ["message", "function_call"]
        assert done["output"][1]["call_id"] == "call_9" and done["usage"]["output_tokens"] == 6
        assert chat.ChatOnly.paths == ["/v1/chat/completions"]
        assert chat.ChatOnly.bodies[0]["tools"][0]["function"]["name"] == "exec_command"
        # the conversation continues from the response's id (a client that sends the new items only)
        chat.ChatOnly.split = 0
        second = {"model": "m", "stream": True, "previous_response_id": done["id"], "instructions": "You are Codex.",
                  "input": [{"type": "function_call_output", "call_id": "call_9", "output": "/work"}]}
        head, body = chat.dechunk(relay.post("/v1/responses", second))
        assert b" 200 " in head.split(b"\r\n", 1)[0]
        roles = [m["role"] for m in chat.ChatOnly.bodies[1]["messages"]]
        # (the first request's conversation - its developer message lifted into the system prompt - and the answer)
        assert roles == ["system", "user", "assistant", "tool", "assistant", "tool"], roles
        assert chat.ChatOnly.bodies[1]["messages"][4]["tool_calls"][0]["id"] == "call_9"
    finally:
        relay.close()
        server.close()


@needs_openssl
def test_e2e_the_native_api_is_used_where_translate_is_off(tmp_path):
    server = chat.Server(stream_answer(chat.chunk({"content": "x"}), chat.chunk({}, "stop")))
    relay = chat.Relay(tmp_path, server.port, translate={"messages": False, "responses": False})
    try:
        head, body = chat.dechunk(relay.post("/v1/messages", claude_request()))
        assert b" 404 " in head.split(b"\r\n", 1)[0]  # (passes as it came: this server has no /v1/messages)
        assert chat.ChatOnly.paths == ["/v1/messages"]
    finally:
        relay.close()
        server.close()


# --- which agent gets what: the policy, the entry, the check, the start --------------------------------------------------

def add(name, *options, kind="openai-compatible", url="http://127.0.0.1:9"):
    assert llm.main(["add", name, "--kind", kind, "--url", url, "--model", "m", *options], out=lambda line: None) == 0
    return llm.endpoint(name)


def start(agent="claude", llm_name="gw", **more):
    import argparse
    return argparse.Namespace(llm=llm_name, agent=agent, llm_param=[], llm_addresses=["127.0.0.1"], **more)


@pytest.mark.parametrize("kind,policy,expected", [
    ("openai-compatible", "auto", {"messages": True, "responses": True}),
    ("ollama", "auto", {"messages": False, "responses": False}),
    ("lmstudio", "auto", {"messages": False, "responses": False}),
    ("llamacpp", "auto", {"messages": False, "responses": False}),
    ("vllm", "auto", {"messages": False, "responses": False}),
    ("vllm", "always", {"messages": True, "responses": True}),
    ("openai-compatible", "never", {"messages": False, "responses": False}),
])
def test_the_policy_by_kind(kind, policy, expected):
    found = add("gw", *(["--translate", policy] if policy != "auto" else []), kind=kind)
    assert llm.translation(found) == expected
    assert llm.translation(found, "never") == {"messages": False, "responses": False}


def test_a_server_marked_anthropic_and_openai_itself_have_their_apis():
    assert llm.translation(add("lite", "--anthropic")) == {"messages": False, "responses": True}
    openai = add("oa", url="https://api.openai.com")
    assert llm.translation(openai) == {"messages": True, "responses": False}


def test_the_record_keeps_the_policy_and_llm_set_changes_it():
    add("gw", "--translate", "always", kind="ollama")
    assert llm.endpoint("gw")["translate"] == "always"
    assert llm.main(["set", "gw", "--translate", "never"], out=lambda line: None) == 0
    assert llm.endpoint("gw")["translate"] == "never" and llm.public_view(llm.endpoint("gw"))["translate"] == "never"
    assert llm.main(["set", "gw", "--translate", "auto"], out=lambda line: None) == 0
    assert llm.endpoint("gw")["translate"] == "auto"
    with pytest.raises(ValueError, match="translate is one of"):
        llm.check_record("x", {"kind": "ollama", "url": "http://127.0.0.1:1", "translate": "maybe"})
    # --replace keeps it unless a new one is given
    add("gw", "--translate", "never", "--replace", kind="ollama")
    add("gw", "--replace", kind="ollama")
    assert llm.endpoint("gw")["translate"] == "never"


def test_the_proxy_entry_says_where_to_translate_and_what_the_listing_lacks():
    add("gw")
    a = start("claude")
    a._llm_server_models = ("gw", (["m", "text-only"], {}, "server"))
    a._llm_server_vision = ("gw", {"m"})
    a._llm_server_caps = ("gw", {"m": ["vision", "reasoning", "tools"], "text-only": ["tools"]})
    entry = llm.proxy_entry(a)[0]
    assert entry["translate"] == {"messages": True, "responses": True}
    assert entry["lacks"] == {"text-only": ["images"]} and entry["reasons"] == ["m"]
    # (a server with its own APIs: nothing to translate, nothing said)
    add("lm", kind="lmstudio")
    entry = llm.proxy_entry(start("claude", "lm"))[0]
    assert "translate" not in entry and "lacks" not in entry
    entry = llm.proxy_entry(start("claude", "lm", llm_translate="always"))[0]  # --llm-translate always
    assert entry["translate"] == {"messages": True, "responses": True}


def test_a_start_says_the_translation_and_what_the_model_cannot_do():
    found = add("gw")
    a = start("claude")
    a._llm_server_models = ("gw", (["m", "plain"], {}, "server"))
    a._llm_server_caps = ("gw", {"m": ["tools", "vision", "reasoning"], "plain": []})
    lines = llm.translation_lines(a, found, "plain")
    assert "gw has no Anthropic Messages API of its own: the connection proxy translates" in lines[0]
    assert "plain at this server has no tool calls (the agent would only chat); no images; no reasoning" in lines[1]
    assert "still runs" in lines[1]
    assert llm.translation_lines(start("opencode"), found, "m") == []
    assert llm.translation_lines(start("claude", llm_translate="never"), found, "m") == []
    assert llm.missing_features(found, "m", [{"name": "m", "capabilities": ["tools"]}]) == []
    assert llm.missing_features(found, "nothing", []) == []


def chat_only_http_server(also=()):
    """A server with /v1/chat/completions (and the paths ALSO names): a POST of an empty object is a 400 there, a 404
    anywhere else."""
    import http.server
    import threading

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, status, document):
            body = json.dumps(document).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self.reply(200, {"data": [{"id": "m"}]} if self.path.endswith("/models") else {})

        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if self.path.endswith("/chat/completions") or self.path.endswith(tuple(also)):
                self.reply(400, {"error": {"message": "bad request"}})
            else:
                self.reply(404, {"error": "not found"})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def test_llm_check_passes_a_server_with_chat_completions_only_and_says_how():
    server = chat_only_http_server()
    url = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        add("gw", url=url)
        for agent in ("claude", "codex"):
            lines = []
            assert llm.check(llm.endpoint("gw"), agent, out=lines.append) is True
            assert any("translates between it and Chat Completions" in line for line in lines), lines
        lines = []
        assert llm.check(llm.endpoint("gw"), None, out=lines.append) is True
        assert any("is not at /v1/messages" in line for line in lines)
        add("gw", "--translate", "never", "--replace", url=url)
        lines = []
        assert llm.check(llm.endpoint("gw"), "claude", out=lines.append) is False
        assert any("API translation is off" in line for line in lines)
    finally:
        server.shutdown()


def test_the_plan_and_describe_say_via_translation():
    found = add("gw")
    lines = " ".join(" ".join(llm.describe(found)).split())  # (its fields aligned, the values wrapped)
    assert "claude via API translation to Chat Completions" in lines and "codex via API translation" in lines
    assert llm.public_view(found)["translation"] == {"messages": True, "responses": True}
    plan = llm.plan(start("claude"))
    assert plan["translation"] == {"api": "anthropic-messages", "to": "openai-chat", "policy": "auto"}
    assert llm.plan(start("opencode"))["translation"] is None
    assert "via API translation" not in "\n".join(llm.describe(add("lm", kind="lmstudio")))


@needs_openssl
def test_e2e_what_a_start_writes_is_enough_and_without_it_the_request_passes_as_it_came(tmp_path):
    server = chat.Server(stream_answer(chat.chunk({"content": "hi"}), chat.chunk({}, "stop")))
    relay = chat.Relay(tmp_path, server.port)
    try:
        assert relay.config["llm"][0]["translate"] == {"messages": True, "responses": True}
        head, _ = chat.dechunk(relay.post("/v1/messages", claude_request()))
        assert b" 200 " in head.split(b"\r\n", 1)[0]
    finally:
        relay.close()
        server.close()
    server = chat.Server(stream_answer(chat.chunk({"content": "hi"}), chat.chunk({}, "stop")))
    relay = chat.Relay(tmp_path / "again", server.port, translate={})
    try:
        relay.config["llm"][0].pop("translate", None)
        head, _ = chat.dechunk(relay.post("/v1/messages", claude_request()))
        assert b" 404 " in head.split(b"\r\n", 1)[0]  # (no translation told: as it came; this server has no Messages API)
    finally:
        relay.close()
        server.close()


# --- the agent's own rewriters work on the translated answer ------------------------------------------------------------

@needs_openssl
def test_e2e_codex_namespace_tools_and_approval_parameters_survive_the_translation(tmp_path):
    """Codex 0.166 offers each MCP server as a namespace tool and exec_command with approval parameters: the relay
    flattens them for the server (llm_flat_tools, llm_plain_tools) and gives the model's calls Codex's names back - on
    the translated Responses events as on a native server's."""
    server = chat.Server(stream_answer(
        chat.chunk({"tool_calls": [{"index": 0, "id": "call_1", "function": {
            "name": "mcp__files__read_file", "arguments": '{"path":"a.txt"}'}}]}),
        chat.chunk({"tool_calls": [{"index": 1, "id": "call_2", "function": {
            "name": "exec_command", "arguments": '{"cmd":"ls","justification":"look"}'}}]}),
        chat.chunk({}, "tool_calls")))
    relay = chat.Relay(tmp_path, server.port, agent="codex")
    try:
        exec_command = {"type": "function", "name": "exec_command", "parameters": {
            "type": "object", "properties": {"cmd": {"type": "string"}, "sandbox_permissions": {"type": "string"},
                                              "justification": {"type": "string"}}, "required": ["cmd"]}}
        namespace = {"type": "namespace", "name": "mcp__files", "tools": [
            {"type": "function", "name": "read_file", "description": "Read.", "parameters": {
                "type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}]}
        head, body = chat.dechunk(relay.post("/v1/responses", codex_request(tools=[exec_command, namespace])))
        offered = chat.ChatOnly.bodies[0]["tools"]
        assert [t["function"]["name"] for t in offered] == ["exec_command", "mcp__files__read_file"]
        assert "sandbox_permissions" not in offered[0]["function"]["parameters"]["properties"]
        done = [d["item"] for n, d in chat.events(body) if n == "response.output_item.done"]
        assert (done[0]["name"], done[0].get("namespace")) == ("read_file", "mcp__files")
        assert json.loads(done[1]["arguments"]) == {"cmd": "ls"}  # (the justification the model filled: gone)
    finally:
        relay.close()
        server.close()


@needs_openssl
def test_e2e_claude_codes_tools_that_were_left_out_come_back_under_the_name_it_knows(tmp_path):
    """--llm-tools: Claude Code's own tools the relay leaves out of its requests; a model's call of one is renamed (LlmUsageAnswer) -
    on the translated Messages events too."""
    server = chat.Server(stream_answer(
        chat.chunk({"tool_calls": [{"index": 0, "id": "call_1", "function": {"name": "WebFetch",
                                                                              "arguments": '{"url":"x"}'}}]}),
        chat.chunk({}, "tool_calls")))
    relay = chat.Relay(tmp_path, server.port, tools={"keep": ["Bash"]})
    try:
        web = {"name": "WebFetch", "description": "Fetch.", "input_schema": {"type": "object", "properties": {}}}
        head, body = chat.dechunk(relay.post("/v1/messages", claude_request(tools=[BASH, web]),
                                             headers=[("User-Agent", "claude-cli/2.1.325 (external, cli)")]))
        assert [t["function"]["name"] for t in chat.ChatOnly.bodies[0]["tools"]] == ["Bash"]
        started = [d["content_block"]["name"] for n, d in chat.events(body) if n == "content_block_start"
                   and d["content_block"]["type"] == "tool_use"]
        assert started == ["WebFetch" + rt.LLM_HIDDEN_MARK]
    finally:
        relay.close()
        server.close()


@needs_openssl
def test_e2e_the_loop_guard_ends_a_turn_of_a_translated_agent(tmp_path):
    """The guard works on the agent's request and answer as the agent speaks them: the same call six times, and the model
    calls it again - the relay answers in the model's place, in the Messages API's events."""
    server = chat.Server(stream_answer(
        chat.chunk({"tool_calls": [{"index": 0, "id": "call_x", "function": {"name": "Bash",
                                                                              "arguments": '{"command":"ls"}'}}]}),
        chat.chunk({}, "tool_calls")))
    relay = chat.Relay(tmp_path, server.port)
    try:
        messages = [{"role": "user", "content": "go"}]
        for i in range(6):
            messages += [{"role": "assistant", "content": [{"type": "tool_use", "id": f"t{i}", "name": "Bash",
                                                            "input": {"command": "ls"}}]},
                         {"role": "user", "content": [{"type": "tool_result", "tool_use_id": f"t{i}",
                                                       "content": "a.txt"}]}]
        head, body = chat.dechunk(relay.post("/v1/messages", claude_request(messages=messages)))
        found = chat.events(body)
        text = "".join(d["delta"].get("text", "") for n, d in found if n == "content_block_delta")
        assert rt.LLM_NOTE in text and "6 times" in text and not any(
            d.get("content_block", {}).get("type") == "tool_use" for n, d in found if n == "content_block_start")
        sent = json.dumps(chat.ChatOnly.bodies[0])
        assert rt.LLM_NOTE in sent  # the note went to the model, in a tool message
    finally:
        relay.close()
        server.close()


@needs_openssl
def test_e2e_the_traffic_log_holds_the_agents_request_and_the_one_that_went_out(tmp_path):
    server = chat.Server(stream_answer(chat.chunk({"content": "Hello"}), chat.chunk({}, "stop"),
                                       chat.chunk(usage={"prompt_tokens": 9, "completion_tokens": 1})))
    relay = chat.Relay(tmp_path, server.port, traffic=True)
    try:
        chat.dechunk(relay.post("/v1/messages", claude_request()))
        records = relay.traffic_records(1)
        record = records[0]
        assert record["api"] == "messages" and record["request"]["system"][0]["text"] == "You are Claude Code."
        assert record["response"]["text"] == "Hello" and record["response"]["finish_reason"] == "end_turn"
        upstream = record["upstream"]
        assert upstream["api"] == "chat" and upstream["request"]["messages"][0] == {
            "role": "system", "content": "You are Claude Code.\n\nBe brief."}
        assert upstream["response"]["text"] == "Hello" and upstream["response"]["finish_reason"] == "stop"
        assert upstream["response"]["usage"]["prompt_tokens"] == 9 and "metadata" in upstream["ignored"]
    finally:
        relay.close()
        server.close()


def test_messages_two_user_messages_in_a_row_become_one():
    """An earlier answer of only thinking is left out: the server's template wants user and assistant in turns."""
    document = claude_request(messages=[
        {"role": "user", "content": "first"},
        {"role": "assistant", "content": [{"type": "thinking", "thinking": "hm", "signature": "s"}]},
        {"role": "user", "content": "second"}])
    made, _ = rt.llm_xlate_request("messages", document, entry())
    assert made["messages"][1:] == [{"role": "user", "content": "first\n\nsecond"}]


@needs_openssl
def test_e2e_claude_codes_model_list_is_anthropics_and_other_clients_get_the_servers(tmp_path):
    server = chat.Server(stream_answer(chat.chunk({"content": "x"}), chat.chunk({}, "stop")))
    relay = chat.Relay(tmp_path, server.port)
    try:
        head, body = chat.dechunk(relay.request("GET", "/v1/models?limit=1000", headers=[
            ("anthropic-version", "2023-06-01"), ("Authorization", f"Bearer {llm.PLACEHOLDER}")]))
        assert b" 200 " in head.split(b"\r\n", 1)[0]
        found = json.loads(body)
        assert found["data"] == [{"type": "model", "id": "m", "display_name": "m", "created_at": "2023-11-14T22:13:20Z"}]
        assert found["has_more"] is False
        head, body = chat.dechunk(relay.request("GET", "/v1/models"))  # (OpenCode, Codex: the server's own list)
        assert json.loads(body)["object"] == "list"
    finally:
        relay.close()
        server.close()


@pytest.mark.parametrize("api", ["messages", "responses"])
def test_any_cut_of_the_stream_gives_the_same_events(api):
    """The bytes come in pieces wherever the network cuts them: a line, a character, an event - the events are the same."""
    payload = chat.sse(
        chat.chunk({"role": "assistant", "reasoning_content": "think ü"}), chat.chunk({"content": "日本語 "}),
        chat.chunk({"content": "text"}),
        chat.chunk({"tool_calls": [{"index": 0, "id": "call_a", "function": {"name": "Bash", "arguments": '{"a'}}]}),
        chat.chunk({"tool_calls": [{"index": 0, "function": {"arguments": '":"😀"}'}}]}),
        chat.chunk({"tool_calls": [{"index": 1, "id": "call_b", "function": {"name": "Read", "arguments": "{}"}}]}),
        chat.chunk({}, "tool_calls"), chat.chunk(usage={"prompt_tokens": 11, "completion_tokens": 7}))

    def normal(found):  # (the ids and the times differ between two runs)
        text = json.dumps(found, sort_keys=True)
        import re
        return re.sub(r'"(?:id|item_id|call_id)": "(?:resp|msg|rs|fc|toolu|chatcmpl)[_-][0-9a-f]+"|"created_at": \d+', "X", text)
    whole, _ = run_stream(api, payload)
    for step in (1, 2, 3, 5, 13, 100):
        pieces, _ = run_stream(api, payload, step=step)
        assert normal(pieces) == normal(whole), step


def test_a_tool_result_block_of_a_kind_the_relay_has_no_place_for_is_listed_not_dropped_silently():
    document = claude_request(messages=[
        {"role": "assistant", "content": [{"type": "tool_use", "id": "t", "name": "Bash", "input": {}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": [
            {"type": "text", "text": "a"}, {"type": "tool_reference", "tool_name": "X"}]}]}])
    made, info = rt.llm_xlate_request("messages", document, entry())
    assert made["messages"][-1]["content"] == "a" and info["blocks_left_out"] == ["tool_reference"]


def test_llm_check_remembers_the_apis_a_server_has_and_auto_uses_them():
    """A gateway that has /v1/responses itself (a LiteLLM, say): Codex goes native there once a check has seen it; the
    APIs it lacks are translated."""
    server = chat_only_http_server(also=("/responses",))
    url = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        add("gw", url=url)
        assert llm.translation(llm.endpoint("gw")) == {"messages": True, "responses": True}  # (before any check)
        lines = []
        assert llm.check(llm.endpoint("gw"), None, out=lines.append) is True
        assert any("remembered which of these APIs the server has" in line for line in lines)
        found = llm.endpoint("gw")
        assert found["native"] == ["responses"]
        assert llm.translation(found) == {"messages": True, "responses": False}
        assert "APIs its last check found OpenAI Responses" in " ".join(" ".join(llm.describe(found)).split())
        assert llm.public_view(found)["native"] == ["responses"]
        proxy = llm.proxy_entry(start("codex"))[0]
        assert proxy["translate"] == {"messages": True, "responses": False}
        # the same check again says nothing new; --translate always wins over what was found
        lines = []
        llm.check(llm.endpoint("gw"), None, out=lines.append)
        assert not any("remembered" in line for line in lines)
        add("gw", "--translate", "always", "--replace", url=url)
        assert llm.endpoint("gw")["native"] == ["responses"]  # (same server: kept)
        assert llm.translation(llm.endpoint("gw")) == {"messages": True, "responses": True}
        # a probe of one API only changes what it probed
        assert llm.check(llm.endpoint("gw"), "claude", out=lambda line: None) is True
        assert llm.endpoint("gw")["native"] == ["responses"]
    finally:
        server.shutdown()
    with pytest.raises(ValueError, match="native lists"):
        llm.check_record("x", {"kind": "ollama", "url": "http://127.0.0.1:1", "native": ["chat"]})


@pytest.mark.parametrize("api", ["messages", "responses"])
def test_odd_streams_are_said_in_problems_and_never_corrupt_the_events(api):
    """Arguments of a call that another block or item followed, a piece of a call closed long ago: no event is made of
    them, the answer stays well formed, and the odd thing is listed (the traffic log's upstream.problems)."""
    payload = chat.sse(
        chat.chunk({"tool_calls": [{"index": 0, "id": "c0", "function": {"name": "A", "arguments": '{"x"'}}]}),
        chat.chunk({"content": "between"}),
        chat.chunk({"tool_calls": [{"index": 0, "function": {"arguments": ":1}"}}]}),
        chat.chunk({"tool_calls": [{"index": 1, "id": "c1", "function": {"name": "B", "arguments": "{}"}}]}),
        chat.chunk({"tool_calls": [{"index": 0, "id": "c0", "function": {"arguments": "late"}}]}),
        chat.chunk({}, "tool_calls"))
    found, answer = run_stream(api, payload)
    assert len(answer.problems) == 2 and "another" in answer.problems[0] and "closed already" in answer.problems[1]
    last = "message_stop" if api == "messages" else "response.completed"
    assert kinds(found)[-1] == last
    if api == "messages":
        flow = [(n, d["index"]) for n, d in found if n.startswith("content_block")]
        assert [i for n, i in flow if n == "content_block_start"] == [0, 1, 2]  # (call A, the text, call B)
        assert [i for n, i in flow if n == "content_block_stop"] == [0, 1, 2]
    else:
        added = [d["item"]["type"] for n, d in found if n == "response.output_item.added"]
        assert added == ["function_call", "message", "function_call"]


# --- review 0.2.78 (a): hostile requests and answers ----------------------------------------------------------------------

@pytest.mark.parametrize("api,document", [
    ("messages", {"model": "m", "messages": [{"role": "user", "content": [{"type": "text", "text": {"a": 1}}]}]}),
    ("messages", {"model": "m", "messages": [{"role": "assistant", "content": [
        {"type": "tool_use", "id": {"a": 1}, "name": ["x"], "input": 5}]}]}),
    ("responses", {"model": "m", "input": "x", "tools": 5}),
    ("responses", {"model": "m", "input": [5, None, {"type": "function_call", "call_id": {}, "name": 3}], "tools": [3]})])
def test_a_request_of_a_shape_the_api_does_not_have_is_a_400_never_a_dropped_connection(api, document):
    """The agent's request is read as the API defines it; one that is not (a field of the wrong type) must come back as the
    refusal (LlmXlateRefused: the relay answers 400 in the agent's own error shape), not as an exception that ends the
    connection (which the agent would retry again and again)."""
    try:
        rt.llm_xlate_request(api, document, entry(), rt.LlmXlateMemory())
    except rt.LlmXlateRefused as refused:
        assert refused.text.startswith("sandbox-ai:")
    # (a request the relay can make something of is fine too: only another exception is the bug)


@pytest.mark.parametrize("api", ["messages", "responses"])
@pytest.mark.parametrize("calls", [5, 1.5, True, "x", [5, "x", None, [], {"id": "a"}], {"index": 0}])
@pytest.mark.parametrize("stream", [True, False])
def test_a_server_whose_tool_calls_are_no_list_of_calls_ends_the_answer_in_the_agents_shape(api, calls, stream):
    """A model server (or whatever answers in its place) is not trusted to be well formed: tool_calls of any type are no
    calls, and the answer is still a complete one of the agent's API."""
    document = {"model": "m", "stream": stream, **({"input": "x"} if api == "responses" else {})}
    made, info = rt.llm_xlate_request(api, document, entry())
    answer = rt.llm_xlate_answer(api, entry(), document, made, info, rt.LlmXlateMemory())
    if stream:
        payload = chat.sse(chat.chunk({"content": "hi", "tool_calls": calls}), chat.chunk({}, "stop"))
    else:
        payload = json.dumps({"id": "x", "model": "m", "choices": [{"message": {"content": "hi", "tool_calls": calls},
                                                                    "finish_reason": "stop"}]}).encode()
    out = answer.feed(payload) + answer.flush()
    if stream:
        assert kinds(chat.events(out))[-1] in ("message_stop", "response.completed")
    else:
        assert json.loads(out)


@pytest.mark.parametrize("api", ["messages", "responses"])
def test_two_calls_that_carry_one_id_at_two_indexes_are_two_calls(api):
    """A server that repeats an id on every piece of every call (or gives all calls one id) still makes two calls of two
    indexes: the second is no 'piece of a call closed already'."""
    payload = chat.sse(
        chat.chunk({"tool_calls": [{"index": 0, "id": "x", "function": {"name": "A", "arguments": "{}"}}]}),
        chat.chunk({"tool_calls": [{"index": 1, "id": "x", "function": {"name": "B", "arguments": "{}"}}]}),
        chat.chunk({}, "tool_calls"))
    found, answer = run_stream(api, payload)
    names = [d["content_block"]["name"] if api == "messages" else d["item"]["name"] for n, d in found
             if n in ("content_block_start", "response.output_item.added") and
             (d.get("content_block", {}).get("type") == "tool_use" or d.get("item", {}).get("type") == "function_call")]
    assert names == ["A", "B"] and not answer.problems


@pytest.mark.parametrize("api", ["messages", "responses"])
def test_an_answer_that_never_ends_is_cut_at_the_limit_not_kept_in_memory(api, monkeypatch):
    """A server that streams without end (a looping model that ignores max_tokens, or a hostile one) fills no more than
    LLM_XLATE_TOTAL bytes of the relay's memory: the answer ends as the failure it is."""
    monkeypatch.setattr(rt, "LLM_XLATE_TOTAL", 200_000)
    document = {"model": "m", "stream": True, **({"input": "x"} if api == "responses" else {})}
    made, info = rt.llm_xlate_request(api, document, entry())
    answer = rt.llm_xlate_answer(api, entry(), document, made, info, rt.LlmXlateMemory())
    line = b"data: " + json.dumps(chat.chunk({"content": "y" * 10_000})).encode() + b"\n\n"
    out = b""
    for _ in range(100):
        out += answer.feed(line)
    out += answer.flush()
    found = chat.events(out)
    assert kinds(found)[-1] in ("error", "response.failed")
    assert sum(len(part) for part in answer.text) < 400_000
    assert "larger than" in json.dumps(found[-1][1])


def test_the_conversations_kept_for_previous_response_id_are_bounded_in_bytes_too(monkeypatch):
    """The last LLM_XLATE_MEMORY conversations of 30 MiB each would be a gigabyte: what is kept is bounded by its size."""
    monkeypatch.setattr(rt, "LLM_XLATE_MEMORY_BYTES", 100_000)
    memory = rt.LlmXlateMemory()
    for number in range(10):
        memory.put(f"r{number}", [{"role": "user", "content": "z" * 30_000}])
    kept = [number for number in range(10) if memory.get(f"r{number}") is not None]
    assert kept and kept[-1] == 9 and len(kept) <= 3
    memory.put("big", [{"role": "user", "content": "z" * 500_000}])
    assert memory.get("big") is None  # (larger than the whole budget: never kept - the agent is told to send all of it)
    assert memory.get("r9") is not None


def spend_meter(tmp_path, relay, budgets):
    import os
    spend_module = sys.modules.get("sandbox_spend_xlate")
    if spend_module is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("sandbox_spend_xlate", ROOT / "sandbox" / "spend.py")
        spend_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(spend_module)
        spend_module._modules["runtime"] = rt
        sys.modules["sandbox_spend_xlate"] = spend_module
    path = tmp_path / "spend-20261117-100000-run-1.jsonl"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    relay.server.spend = rt.SpendMeter({"run": "run-1", "name": "box", "project": "/p", "project_key": "p-1", "agent": "claude",
                                        "prices": spend_module.builtin_prices(), "budgets": budgets}, fd,
                                       tmp_path / rt.SPEND_CONTROL)
    return path


@pytest.mark.parametrize("api,path", [("messages", "/v1/messages?beta=true"), ("responses", "/v1/responses")])
def test_e2e_what_a_translated_answer_used_is_counted_and_a_used_up_budget_refuses_in_the_agents_shape(
        tmp_path, monkeypatch, api, path):
    """Spend, budgets and the traffic of a translated request are those of the agent's own API: the usage of the Chat
    Completions answer reaches the meter through the Messages (or Responses) events the relay made of it, and a budget
    that is used up refuses the next request before it goes to the server - in the error shape of the agent's API."""
    monkeypatch.setattr(rt, "spend_billing", lambda *args, **kwargs: "api")  # (a server billed per token)
    server = chat.Server(stream_answer(chat.chunk({"content": "hello"}), chat.chunk({}, "stop"),
                                       chat.chunk(usage={"prompt_tokens": 1_000_000, "completion_tokens": 100_000})))
    relay = chat.Relay(tmp_path, server.port)
    meter_path = spend_meter(tmp_path, relay, [{"id": "run", "scope": "run", "usd": 0.001, "used": 0,
                                                "label": "budget of this run"}])
    document = claude_request() if api == "messages" else codex_request()
    try:
        head, body = chat.dechunk(relay.post(path, document, headers=[("Authorization", f"Bearer {llm.PLACEHOLDER}")]))
        assert b" 200 " in head.split(b"\r\n", 1)[0]
        rows = []
        deadline = time.time() + 5
        while time.time() < deadline and not any(row.get("in") for row in rows):
            rows = [json.loads(line) for line in meter_path.read_text().splitlines() if line.strip()] \
                if meter_path.exists() else []
            time.sleep(0.05)
        counted = [row for row in rows if row.get("in")]
        assert counted and counted[0]["in"] + counted[0].get("cache_read", 0) >= 1_000_000 - 1 and counted[0]["out"] == 100_000
        before = len(chat.ChatOnly.bodies)
        raw = relay.post(path, document, headers=[("Authorization", f"Bearer {llm.PLACEHOLDER}")])
        assert b" 429 " in raw.split(b"\r\n", 1)[0] or b" 402 " in raw.split(b"\r\n", 1)[0] or b" 400 " in raw.split(b"\r\n", 1)[0]
        assert len(chat.ChatOnly.bodies) == before  # (never went to the server)
        assert b"budget" in raw.lower()
    finally:
        relay.close()
        server.close()


@pytest.mark.parametrize("api,path,field", [("messages", "/v1/messages?beta=true", "max_tokens"),
                                            ("responses", "/v1/responses", "max_tokens")])
def test_e2e_the_endpoints_parameters_apply_to_a_translated_request_too(tmp_path, api, path, field):
    """The start's forced values and the ceiling of max_tokens are set in the agent's own request before it is translated:
    what the Chat Completions server gets carries them (no way around the human's parameters through the translation)."""
    server = chat.Server(stream_answer(chat.chunk({"content": "x"}), chat.chunk({}, "stop")))
    relay = chat.Relay(tmp_path, server.port, override={"temperature": 0.25, "top_p": 0.5},
                       params={"*": {"max_tokens": 777}})
    document = claude_request(temperature=1.0, max_tokens=32000) if api == "messages" else \
        codex_request(temperature=1.0, max_output_tokens=32000)
    try:
        head, _ = chat.dechunk(relay.post(path, document, headers=[("Authorization", f"Bearer {llm.PLACEHOLDER}")]))
        assert b" 200 " in head.split(b"\r\n", 1)[0]
        sent = chat.ChatOnly.bodies[-1]
        assert sent["temperature"] == 0.25 and sent["top_p"] == 0.5
        assert sent["max_tokens"] == 777
    finally:
        relay.close()
        server.close()

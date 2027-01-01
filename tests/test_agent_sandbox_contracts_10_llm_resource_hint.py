"""Split out of test_agent_sandbox_contracts.py: test_agent_sandbox_contracts_10_llm_resource_hint."""
import argparse  # noqa: F401
import errno  # noqa: F401
import gzip  # noqa: F401
import json  # noqa: F401
import os  # noqa: F401
import pytest  # noqa: F401
import re  # noqa: F401
import socket  # noqa: F401
import subprocess  # noqa: F401
import sys  # noqa: F401
import threading  # noqa: F401
import time  # noqa: F401
import types  # noqa: F401
from pathlib import Path  # noqa: F401
from types import SimpleNamespace  # noqa: F401
from unittest.mock import Mock  # noqa: F401
from test_agent_sandbox_contracts import (  # noqa: F401
    isolated_host, one_claude_account, rt, s, scenario, tomllib,
)
from test_agent_sandbox_contracts_09_macos_support_stages import (  # noqa: F401
    LLM_PARAMS_ENTRY, llm_chat,
)


def test_llm_resource_hint(scenario):
    def resource(name="read_mcp_resource", description="Read a specific resource from an MCP server."):
        return {"type": "function", "name": name, "description": description}
    names = {"multi_agent_v1__spawn_agent": ["multi_agent_v1", "spawn_agent"],
             "mcp__files__read_file": ["mcp__files", "read_file"], "mcp__exec__run_tests": ["mcp__exec", "run_tests"]}
    if scenario == "happy":  # the resource tools say that a server's tools are functions, with one as the example
        document = {"tools": [{"type": "function", "name": "exec_command", "description": "Runs a command."},
                              resource("list_mcp_resources", "Lists resources."), resource()]}
        assert rt.llm_resource_hint(document, None, names) == ["list_mcp_resources", "read_mcp_resource"]
        assert document["tools"][0]["description"] == "Runs a command."
        told = document["tools"][2]["description"]
        assert told.startswith("Read a specific resource from an MCP server. (Only for resources")
        assert ": tool T of the MCP server files is the function mcp__files__T, of exec mcp__exec__T - for example " \
               "mcp__files__read_file. Call" in told  # Codex's MCP namespaces, not its own multi_agent_v1
        # the chat API's tools; the example is a tool of one of the start's servers, as OpenCode names them
        chat = {"tools": [{"type": "function", "function": {"name": "read_mcp_resource", "description": "Reads."}},
                          {"type": "function", "function": {"name": "bash", "description": "Runs."}},
                          {"type": "function", "function": {"name": "code_search_find", "description": "Finds."}}]}
        assert rt.llm_resource_hint(chat, ["files", "code-search"]) == ["read_mcp_resource"]
        assert "of the MCP server code-search is the function code_search_T - for example code_search_find. Call" \
            in chat["tools"][0]["function"]["description"]
        assert chat["tools"][1]["function"]["description"] == "Runs."
    elif scenario == "sad":  # no resource tool; no tools; nothing to point at: the sentence without an example
        document = {"tools": [{"type": "function", "name": "exec_command", "description": "Runs a command."}]}
        assert rt.llm_resource_hint(document, ["files"], names) == []
        assert document["tools"][0]["description"] == "Runs a command."
        assert rt.llm_resource_hint({}, ["files"], names) == [] and rt.llm_resource_hint(None) == []
        assert rt.llm_resource_hint({"tools": "x"}, "files", "names") == []
        alone = {"tools": [resource()]}
        for servers, found in ((None, {"multi_agent_v1__spawn_agent": ["multi_agent_v1", "spawn_agent"]}),
                               (["files"], None), ("x", "x")):
            alone["tools"] = [resource()]
            assert rt.llm_resource_hint(alone, servers, found) == ["read_mcp_resource"]
            assert "for example" not in alone["tools"][0]["description"]
    else:  # a tool without a description, one that is no tool, odd entries of the names; a server's own resource tools
        document = {"tools": [resource(description=""), {"type": "function", "name": "read_mcp_resource"}, None,
                              {"name": "mcp__files__read_resource", "description": "Reads a resource of files."},
                              {"name": "mcp__files__stat", "description": "x"}, resource()]}
        assert rt.llm_resource_hint(document, [None, 3, ""], {"a": None, "b": []}) == [
            "mcp__files__read_resource", "read_mcp_resource"]
        assert document["tools"][0]["description"] == "" and document["tools"][4]["description"] == "x"
        assert document["tools"][5]["description"].endswith("- for example mcp__files__stat. Call that function "
                                                            "directly.)")


def test_llm_plain_arguments(scenario):
    if scenario == "happy":
        assert rt.llm_plain_arguments('{"cmd": "ls", "justification": "List files"}') == '{"cmd":"ls"}'
        assert rt.llm_plain_arguments('{"cmd":"ls","sandbox_permissions":"require_escalated","prefix_rule":["ls"],'
                                      '"justification":"x"}') == '{"cmd":"ls"}'
    elif scenario == "sad":  # none of them: the call stays as the model made it
        assert rt.llm_plain_arguments('{"cmd": "ls"}') is None and rt.llm_plain_arguments(None) is None
        assert rt.llm_plain_arguments({"justification": "x"}) is None  # (not the text of a call)
    else:  # the word in a value, text that is no JSON, no object
        assert rt.llm_plain_arguments('{"cmd": "grep justification a.md"}') is None
        assert rt.llm_plain_arguments('{"cmd": "ls", "justification": ') is None
        assert rt.llm_plain_arguments('["justification"]') is None


def test_llm_call_back(scenario):
    names = {"mcp__files__read_file": ["mcp__files", "read_file"]}
    if scenario == "happy":
        item = {"type": "function_call", "name": "mcp__files__read_file", "arguments": "{}", "call_id": "c1"}
        assert rt.llm_call_back(item, names) is True
        assert item == {"type": "function_call", "name": "read_file", "namespace": "mcp__files", "arguments": "{}",
                        "call_id": "c1"}
    elif scenario == "sad":  # another tool, another kind of item, no item
        item = {"type": "function_call", "name": "exec_command"}
        assert rt.llm_call_back(item, names) is False and item == {"type": "function_call", "name": "exec_command"}
        assert rt.llm_call_back({"type": "message", "name": "mcp__files__read_file"}, names) is False
        assert rt.llm_call_back(None, names) is False and rt.llm_call_back("x", names) is False
    else:  # odd names and no table
        assert rt.llm_call_back({"type": "function_call", "name": ["mcp__files__read_file"]}, names) is False
        assert rt.llm_call_back({"type": "function_call", "name": "mcp__files__read_file"}, None) is False


def test_llm_tool_pieces(scenario):
    names = {"mcp__files__read_file": ["mcp__files", "read_file"]}
    line = b'data: {"type":"response.output_item.done","item":{"type":"function_call","name":"mcp__files__read_file"}}\n'
    renamed = b'data: {"type":"response.output_item.done","item":{"type":"function_call","name":"read_file",' \
              b'"namespace":"mcp__files"}}\n'
    if scenario == "happy":  # chunked: newly framed, the last chunk as it came
        pieces = [(b"%x\r\n" % len(line), b""), (line, line), (b"\r\n", b""), (b"0\r\n\r\n", b"")]
        assert list(rt.llm_tool_pieces(iter(pieces), rt.LlmToolAnswer(names), True)) == [
            (b"%x\r\n" % len(renamed) + renamed + b"\r\n", renamed), (b"0\r\n\r\n", b"")]
    elif scenario == "sad":  # nothing to rename: the same bytes, whole chunks
        other = b"data: {\"type\":\"response.output_text.delta\",\"delta\":\"hi\"}\n"
        pieces = [(b"%x\r\n" % len(other), b""), (other, other), (b"\r\n", b""), (b"0\r\n\r\n", b"")]
        assert list(rt.llm_tool_pieces(iter(pieces), rt.LlmToolAnswer(names), True)) == [
            (b"%x\r\n" % len(other) + other + b"\r\n", other), (b"0\r\n\r\n", b"")]
        assert list(rt.llm_tool_pieces(iter([]), rt.LlmToolAnswer(names), False)) == []
    else:  # to the connection's end, a line split over two pieces and no line break at the end
        pieces = [(line[:40], line[:40]), (line[40:-1], line[40:-1])]
        assert list(rt.llm_tool_pieces(iter(pieces), rt.LlmToolAnswer(names), False)) == [(renamed[:-1], renamed[:-1])]


def test_llm_structured_request(scenario):
    if scenario == "happy":  # a json_schema or json_object response format: structured output asked for
        assert rt.llm_structured_request({"response_format": {"type": "json_schema", "json_schema": {}}}) is True
        assert rt.llm_structured_request({"response_format": {"type": "json_object"}}) is True
    elif scenario == "sad":  # no request, no format, plain text
        for document in (None, [], {}, {"response_format": {"type": "text"}}):
            assert rt.llm_structured_request(document) is False
    else:  # a format that is no object
        assert rt.llm_structured_request({"response_format": "json_schema"}) is False


def test_llm_messages_usage(scenario):
    if scenario == "happy":  # LM Studio's way (input_tokens the whole prompt): the cached tokens go out of it
        usage = {"input_tokens": 49217, "output_tokens": 565, "cache_read_input_tokens": 49191}
        assert rt.llm_messages_usage(usage) is True
        assert usage == {"input_tokens": 26, "output_tokens": 565, "cache_read_input_tokens": 49191}
    elif scenario == "sad":  # nothing cached, no cache counter, no usage: as it came
        for usage in ({"input_tokens": 100, "cache_read_input_tokens": 0}, {"input_tokens": 100}, {}, None, "x"):
            before = json.loads(json.dumps(usage))
            assert rt.llm_messages_usage(usage) is False and usage == before
    else:  # Anthropic's way already (fewer input tokens than cached ones); a written cache; odd counters
        usage = {"input_tokens": 26, "cache_read_input_tokens": 49191}
        assert rt.llm_messages_usage(usage) is False and usage["input_tokens"] == 26
        usage = {"input_tokens": 1000, "cache_read_input_tokens": 600, "cache_creation_input_tokens": 300}
        assert rt.llm_messages_usage(usage) is True and usage["input_tokens"] == 100
        assert rt.llm_messages_usage({"input_tokens": 100, "cache_read_input_tokens": "60"}) is False
        assert rt.llm_messages_usage({"input_tokens": True, "cache_read_input_tokens": 1}) is False


def test_llm_fold_text(scenario):
    if scenario == "happy":  # a string result gets the text after a blank line
        holder = {"content": "line 1"}
        rt.llm_fold_text(holder, "content", "note")
        assert holder == {"content": "line 1\n\nnote"}
    elif scenario == "sad":  # nothing there yet, or no text: the text alone
        for value in (None, "", 7):
            holder = {"content": value}
            rt.llm_fold_text(holder, "content", "note")
            assert holder == {"content": "note"}
        holder = {}
        rt.llm_fold_text(holder, "output", "note")
        assert holder == {"output": "note"}
    else:  # a list of parts: one text part more
        holder = {"content": [{"type": "text", "text": "line 1"}]}
        rt.llm_fold_text(holder, "content", "note")
        assert holder["content"] == [{"type": "text", "text": "line 1"}, {"type": "text", "text": "note"}]


def test_llm_harness_text(scenario):
    reminder = "<system-reminder>\nNote: x.py was modified.\n</system-reminder>"
    if scenario == "happy":  # Claude Code's reminder; DSH's note; text parts that are all notes, joined
        assert rt.llm_harness_text(reminder) == reminder
        assert rt.llm_harness_text("Repeated tool call detected: stop.") == "Repeated tool call detected: stop."
        assert rt.llm_harness_text([{"type": "text", "text": reminder}, {"type": "text", "text": reminder}]) == \
            reminder + "\n\n" + reminder
        # a system message's text is the harness's whatever it says (Claude Code's "changed on disk" note)
        assert rt.llm_harness_text([{"type": "text", "text": "Note: a.py changed on disk"}], system=True) == \
            "Note: a.py changed on disk"
    elif scenario == "sad":  # the human's text; an image; nothing: None
        assert rt.llm_harness_text("Now fix the parser too.") is None
        assert rt.llm_harness_text([{"type": "text", "text": reminder}, {"type": "image", "source": {}}]) is None
        assert rt.llm_harness_text(None) is None and rt.llm_harness_text(7) is None
    else:  # a note and a text of the human's in one message: None (the human's text stays); empty: None
        assert rt.llm_harness_text([{"type": "text", "text": reminder}, {"type": "text", "text": "and the tests"}]) is None
        assert rt.llm_harness_text([]) is None and rt.llm_harness_text([{"type": "text"}]) is None
        assert rt.llm_harness_text("") is None


def test_llm_fold_notes(scenario):
    def step(k, note=None):
        result = {"type": "tool_result", "tool_use_id": f"t{k}", "content": f"line {k}"}
        return [{"role": "assistant", "content": [{"type": "tool_use", "id": f"t{k}", "name": "Bash", "input": {}}]},
                {"role": "user", "content": [result] + ([{"type": "text", "text": note}] if note else [])}]
    if scenario == "happy":  # Claude Code's reminder beside a result and in a message of its own; a chat user message
        seen, changed = "<system-reminder>seen</system-reminder>", "<system-reminder>changed</system-reminder>"
        document = {"messages": [{"role": "user", "content": "task"}] + step(0, seen) + step(1) +
                    [{"role": "user", "content": [{"type": "text", "text": changed}]}]}
        assert rt.llm_fold_notes(document, "messages") == 2
        assert [m["role"] for m in document["messages"]] == ["user", "assistant", "user", "assistant", "user"]
        assert document["messages"][2]["content"] == [{"type": "tool_result", "tool_use_id": "t0",
                                                       "content": "line 0\n\n" + seen}]
        assert document["messages"][-1]["content"][0]["content"] == "line 1\n\n" + changed
        chat = {"messages": [{"role": "user", "content": "task"},
                             {"role": "assistant", "content": "", "tool_calls": [{"id": "c"}]},
                             {"role": "tool", "tool_call_id": "c", "content": "out"},
                             {"role": "user", "content": "Repeated tool call detected."}]}
        assert rt.llm_fold_notes(chat, "chat") == 1 and chat["messages"][-1] == {
            "role": "tool", "tool_call_id": "c", "content": "out\n\nRepeated tool call detected."}
    elif scenario == "sad":  # the human's messages (after an answer, after a result); other APIs; odd documents
        document = {"messages": [{"role": "user", "content": "task"}] + step(0, "and the tests too") +
                    [{"role": "user", "content": "stop"}, {"role": "assistant", "content": "done"},
                     {"role": "user", "content": "<system-reminder>after an answer</system-reminder>"}]}
        before = json.loads(json.dumps(document))
        assert rt.llm_fold_notes(document, "messages") == 0 and document == before
        assert rt.llm_fold_notes({"input": [{"type": "function_call_output"}, {"role": "user"}]}, "responses") == 0
        assert rt.llm_fold_notes(None, "chat") == 0 and rt.llm_fold_notes({"messages": "x"}, "messages") == 0
    else:  # an image after a result stays; items that are no objects stay and end the step
        image = {"role": "user", "content": [{"type": "image", "source": {}}]}
        document = {"messages": step(0) + [image]}
        assert rt.llm_fold_notes(document, "messages") == 0 and document["messages"][-1] is image
        chat = {"messages": [{"role": "tool", "content": "out"}, None,
                             {"role": "user", "content": "<system-reminder>x</system-reminder>"}]}
        assert rt.llm_fold_notes(chat, "chat") == 0 and len(chat["messages"]) == 3


def test_llm_beat(scenario):
    if scenario == "happy":  # a comment line of server-sent events: every reader skips it
        assert rt.llm_beat("chat") == rt.llm_beat("responses") == b": keep-alive\n\n"
    elif scenario == "sad":  # an API the relay does not know: the comment
        assert rt.llm_beat(None) == rt.llm_beat("completions") == b": keep-alive\n\n"
    else:  # Anthropic Messages: the API's own ping event
        beat = rt.llm_beat("messages")
        assert beat == b'event: ping\ndata: {"type": "ping"}\n\n' and json.loads(beat.split(b"data: ")[1]) == {"type": "ping"}


def test_llm_kept_alive(scenario):
    class Quiet:  # a Stream whose server has sent nothing more (its socket: one end of a pair nobody writes to)
        def __init__(self, buffer=b""):
            self.sock, self.other = socket.socketpair()
            self.buffer = buffer
    beat = rt.llm_beat("chat")
    chunk = b"%x\r\n" % len(beat) + beat + b"\r\n"
    event = b'data: {"choices": []}\n\n'
    framed = b"%x\r\n" % len(event) + event + b"\r\n"
    if scenario == "happy":  # a beat for every 0.05 s of silence; once the server sends, its chunks; the last ends it
        quiet = Quiet()
        pieces = rt.llm_kept_alive(iter([(framed, event), (b"0\r\n\r\n", b"")]), quiet, 0.05, beat)
        assert next(pieces) == (chunk, None) and next(pieces) == (chunk, None)
        quiet.other.send(b"x")  # the server has something to read
        assert list(pieces) == [(framed, event), (b"0\r\n\r\n", b"")]
        # what a scrubber keeps back goes out before the beat, once
        kept = [b"}\n\n"]
        pieces = rt.llm_kept_alive(iter([]), Quiet(), 0.05, beat, lambda: kept.pop() if kept else b"")
        assert [next(pieces) for _ in range(3)] == [(b"3\r\n}\n\n\r\n", b""), (chunk, None), (chunk, None)]
    elif scenario == "sad":  # the server's next bytes wait in the buffer already: no beat, no waiting
        started = time.monotonic()
        got = list(rt.llm_kept_alive(iter([(framed, event), (b"0\r\n\r\n", b"")]), Quiet(b"0\r\n\r\n"), 5, beat))
        assert got == [(framed, event), (b"0\r\n\r\n", b"")] and time.monotonic() - started < 1
        assert list(rt.llm_kept_alive(iter([]), Quiet(b"x"), 5, beat)) == []
    else:  # a payload that ends inside an event: no beat however silent the server; a closed socket: no beat either
        half, quiet = (b"5\r\ndata:\r\n", b"data:"), Quiet()
        quiet.other.send(b"x")
        pieces = rt.llm_kept_alive(iter([half, (b"0\r\n\r\n", b"")]), quiet, 0.05, beat)
        assert next(pieces) == half
        quiet.sock.recv(1)  # silent from here on
        assert list(pieces) == [(b"0\r\n\r\n", b"")]
        closed = Quiet()
        closed.sock.close()
        assert list(rt.llm_kept_alive(iter([(framed, event)]), closed, 0.05, beat)) == [(framed, event)]


def test_llm_stop_answer(scenario):
    def read(api, data):
        answer = rt.LlmAnswer(api)
        answer.feed(data)
        return answer.result()
    if scenario == "happy":  # streamed: the API's own events, ended
        result = read("messages", rt.llm_stop_answer("messages", "m", "ended", True))
        assert result["text"] == "ended" and result["finish_reason"] == "end_turn" and result["streamed"]
    elif scenario == "sad":  # no model name known: still a complete answer
        result = read("chat", rt.llm_stop_answer("chat", "", "ended", False))
        assert result["text"] == "ended" and result["finish_reason"] == "stop" and not result.get("tool_calls")
    else:  # the Responses API, streamed: ends with response.completed
        made = rt.llm_stop_answer("responses", "m", "ended", True)
        assert made.rstrip().splitlines()[-2] == b"event: response.completed"
        assert read("responses", made)["text"] == "ended"


def test_llm_held_answer(scenario):
    call = json.dumps({"choices": [{"message": {"tool_calls": [{"id": "c", "function": {
        "name": "bash", "arguments": "{}"}}]}, "finish_reason": "tool_calls"}]}).encode()
    if scenario == "happy":  # a tool call after the note: the relay's text in its place
        made = rt.llm_held_answer("chat", call, None, False, "m", "ended")
        assert json.loads(made)["choices"][0]["message"]["content"] == "ended"
    elif scenario == "sad":  # unreadable, or a text answer: passes as it came
        assert rt.llm_held_answer("chat", b"\x00not json", None, False, "m", "ended") is None
        text = rt.llm_stop_answer("chat", "m", "a summary", False)
        assert rt.llm_held_answer("chat", text, None, False, "m", "ended") is None
    else:  # gzip as the server sent it
        made = rt.llm_held_answer("chat", gzip.compress(call), "gzip", True, "m", "ended")
        assert made.endswith(b"data: [DONE]\n\n")


def test_llm_request(scenario):
    if scenario == "happy":
        document = llm_chat(3)
        done = rt.llm_request(LLM_PARAMS_ENTRY, "chat", document)
        assert done["loop"]["action"] == "note" and done["params"]["temperature"] == 0.5
    elif scenario == "sad":  # the guard off, nothing to set: unchanged
        document = llm_chat(6)
        done = rt.llm_request({"loop": {"enabled": False}}, "chat", document)
        assert done == {"params": {}, "loop": None} and "tool_choice" not in document
    else:
        assert rt.llm_request(LLM_PARAMS_ENTRY, "chat", {"messages": None})["loop"] is None


def test_llm_body(scenario):
    head = b"POST /v1/chat/completions HTTP/1.1\r\nContent-Length: 13\r\n\r\n"
    body = b'{"model":"m"}'
    if scenario == "happy":
        new, parts, done = rt.llm_body(head, [(body, body)], [("Content-Type", "application/json")],
                                       LLM_PARAMS_ENTRY, "chat")
        sent = b"".join(raw for raw, _ in parts)
        assert json.loads(sent)["temperature"] == 0.5 and b"Content-Length: %d" % len(sent) in new
    elif scenario == "sad":
        new, parts, done = rt.llm_body(head, [(b"{x", b"{x")], [("Content-Type", "application/json")],
                                       LLM_PARAMS_ENTRY, "chat")
        assert new == head and b"".join(raw for raw, _ in parts) == b"{x" and done["skipped"]
    else:  # nothing to change: the bytes as they came
        new, parts, done = rt.llm_body(head, [(body, body)], [("Content-Type", "application/json")],
                                       {"loop": {}}, "chat")
        assert new == head and b"".join(raw for raw, _ in parts) == body


# --- the LLM traffic log (runtime: the record; launcher: the options) -------------------------------------------------

def test_llm_usage_merge(scenario):
    if scenario == "happy":
        usage = rt.llm_usage_merge({"input_tokens": 5}, {"input_tokens": 9, "output_tokens": 2,
                                                         "output_tokens_details": {"reasoning_tokens": 1}})
        assert usage == {"input_tokens": 9, "output_tokens": 2, "reasoning_tokens": 1}
    elif scenario == "sad":
        assert rt.llm_usage_merge({}, None) == {} and rt.llm_usage_merge({}, {"input_tokens": -1, "x": True}) == {}
    else:  # streams repeat counters: the largest wins
        assert rt.llm_usage_merge({"output_tokens": 50}, {"output_tokens": 3}) == {"output_tokens": 50}


def test_llm_snapshot(scenario):
    if scenario == "happy":
        document = {"model": "m", "temperature": 0.1, "extra_params": {"k": 1}, "messages": [1], "tools": [1, 2]}
        snapshot = rt.llm_snapshot(document)
        document["extra_params"]["k"] = 2  # changed in place later: the snapshot keeps the agent's value
        assert snapshot == {"fields": {"model": "m", "temperature": 0.1, "extra_params": {"k": 1}}, "tools": 2}
    elif scenario == "sad":
        assert rt.llm_snapshot({"tools": "none"}) == {"fields": {}, "tools": None}
    else:
        assert rt.llm_snapshot({"seed": {1, 2}})["fields"]["seed"] in ("{1, 2}", "{2, 1}")  # no JSON: as text


def test_llm_changes(scenario):
    if scenario == "happy":
        before = rt.llm_snapshot({"temperature": 0.1, "tools": [1]})
        changes = rt.llm_changes(before, {"temperature": 0.7, "top_k": 20, "tool_choice": "none", "tools": [1]},
                                 {"notes": [{"text": "stop", "appended": True, "message": 4},
                                            {"text": "again", "holder": ({}, "content"), "message": 2}]})
        assert {"field": "temperature", "from": 0.1, "to": 0.7, "why": "parameter"} in changes
        assert {"field": "top_k", "to": 20, "why": "parameter"} in changes
        assert {"field": "tool_choice", "to": "none", "why": "loop guard"} in changes
        assert {"field": "messages", "why": "loop guard", "note": "stop", "where": "a new message", "message": 4} \
            in changes
        assert {"field": "messages", "why": "loop guard", "note": "again", "where": "the result of a tool call",
                "message": 2} in changes
    elif scenario == "sad":
        assert rt.llm_changes(None, {"a": 1}, {}) == [] and rt.llm_changes(rt.llm_snapshot({}), None, {}) == []
    else:  # nothing changed, and tools taken away
        assert rt.llm_changes(rt.llm_snapshot({"a": 1}), {"a": 1}, {"params": {}}) == []
        assert rt.llm_changes(rt.llm_snapshot({"tools": [1, 2]}), {}, {})[0]["from"] == "2 tools"


def test_llm_items(scenario):
    if scenario == "happy":
        assert rt.llm_items({"system": "s", "messages": [1, 2]}, "messages") == ("s", [1, 2])
        assert rt.llm_items({"instructions": "i", "input": "hi"}, "responses") == ("i", ["hi"])
    elif scenario == "sad":
        assert rt.llm_items(None, "chat") == (None, []) and rt.llm_items({"messages": "x"}, "chat") == (None, [])
    else:
        assert rt.llm_items({"prompt": "p"}, "completions") == (None, ["p"])
        assert rt.llm_items({"prompt": ["a", "b"]}, "completions") == (None, ["a", "b"])


def test_llm_digest(scenario):
    if scenario == "happy":
        assert rt.llm_digest({"a": 1, "b": 2}) == rt.llm_digest({"b": 2, "a": 1}) and len(rt.llm_digest("x")) == 12
    elif scenario == "sad":
        assert rt.llm_digest({"a": 1}) != rt.llm_digest({"a": 2})
    else:
        assert rt.llm_digest({1, 2}) and rt.llm_digest("") != rt.llm_digest(None)


def test_llm_notes(scenario):
    note = {"text": "n", "appended": True}
    if scenario == "happy":
        assert rt.llm_notes([note, {"text": "m", "holder": ({}, "content")}])[0] is note
    elif scenario == "sad":
        assert rt.llm_notes(None) == [] and rt.llm_notes("x") == [] and rt.llm_notes([None, 3]) == []
    else:  # one alone
        assert rt.llm_notes(note) == [note]


def test_llm_digests(scenario):
    messages = [{"role": "user", "content": "hi"}, {"role": "tool", "tool_call_id": "c", "content": "out"}]
    if scenario == "happy":
        assert rt.llm_digests({"messages": messages}, "chat") == [rt.llm_digest("")] + [rt.llm_digest(m) for m in
                                                                                         messages]
    elif scenario == "sad":
        assert rt.llm_digests({}, "chat") == [rt.llm_digest("")]
    else:  # the loop guard's note taken out for the digest, put back afterwards; an appended message left out
        noted = [dict(m) for m in messages]
        noted[1]["content"] = "out\n\n[note]"
        digests = rt.llm_digests({"messages": noted}, "chat", {"text": "[note]", "holder": (noted[1], "content")})
        assert digests[2] == rt.llm_digest(messages[1]) and noted[1]["content"] == "out\n\n[note]"
        added = rt.llm_digests({"messages": messages + [{"role": "user", "content": "n"}]}, "chat",
                               {"text": "n", "appended": True})
        assert len(added) == 3
        # Two notes in one result (a repetition's and the watchdog's): both taken out, both put back.
        noted[1]["content"] = "out\n\n[note]\n\n[more]"
        digests = rt.llm_digests({"messages": noted}, "chat", [{"text": "[note]", "holder": (noted[1], "content")},
                                                               {"text": "[more]", "holder": (noted[1], "content")}])
        assert digests[2] == rt.llm_digest(messages[1]) and noted[1]["content"] == "out\n\n[note]\n\n[more]"


def test_llm_note_message(scenario):
    block = {"type": "tool_result", "content": "x"}
    document = {"messages": [{"role": "user", "content": "a"}, {"role": "user", "content": [block]}]}
    if scenario == "happy":
        assert rt.llm_note_message(document, "messages", (block, "content")) == 1
        assert rt.llm_note_message(document, "messages", (document["messages"][0], "content")) == 0
    elif scenario == "sad":
        assert rt.llm_note_message(document, "messages", None) is None
    else:
        assert rt.llm_note_message(document, "messages", ({"other": 1}, "content")) is None


def test_llm_cut_strings(scenario):
    if scenario == "happy":
        cut = rt.llm_cut_strings({"a": ["x" * 10, 5], "b": "y"}, 4)
        assert cut["a"][0].startswith("xxxx…[sandbox-ai: 6 characters cut]") and cut["a"][1] == 5 and cut["b"] == "y"
    elif scenario == "sad":
        assert rt.llm_cut_strings(None, 4) is None and rt.llm_cut_strings(3.5, 1) == 3.5
    else:
        deep = current = []
        for _ in range(80):
            current.append([])
            current = current[0]
        assert "nested too deep" in json.dumps(rt.llm_cut_strings(deep, 4))


def test_llm_traffic_line(scenario):
    if scenario == "happy":
        line, cut = rt.llm_traffic_line({"version": 1, "n": 1}, 1000)
        assert (json.loads(line), cut) == ({"version": 1, "n": 1}, False)
    elif scenario == "sad":
        line, cut = rt.llm_traffic_line({"version": 1, "request": {"messages": ["m" * 3000] * 40}}, 2000)
        assert cut and len(line) <= 2000 and json.loads(line)["truncated"]
    else:  # the answer cut: said, also when the record fits
        line, cut = rt.llm_traffic_line({"version": 1, "truncated": ["answer"]}, 1000)
        assert cut and json.loads(line)["truncated"] == ["answer"]


def test_llm_request_document(scenario):
    if scenario == "happy":
        packed = gzip.compress(b'{"model": "m"}')
        assert rt.llm_request_document(packed, len(packed), "gzip") == ({"model": "m"}, None)
    elif scenario == "sad":
        assert rt.llm_request_document(b"{", 1, None) == (None, "not valid JSON")
        assert rt.llm_request_document(b"xx", 2, "zstd") == (None, "compressed (zstd)")
    else:
        assert rt.llm_request_document(b"{}", 99, None)[0] is None  # only its start was kept


def test_start_traffic_log(scenario, tmp_path):
    if scenario == "happy":
        fd = rt.start_traffic_log({"traffic": "llm-traffic-20261113-100000-r.jsonl"}, tmp_path)
        os.write(fd, b"{}\n")
        os.close(fd)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not (tmp_path / "llm-traffic-20261113-100000-r.jsonl").exists():
            time.sleep(0.02)
        assert (tmp_path / "llm-traffic-20261113-100000-r.jsonl").exists()
    elif scenario == "sad":
        assert rt.start_traffic_log({"traffic": "../../etc/x.jsonl"}, tmp_path) is None
        assert rt.start_traffic_log(None, tmp_path) is None
    else:  # no log directory: no log
        assert rt.start_traffic_log({"traffic": "llm-traffic-1-r.jsonl"}, tmp_path / "missing") is None


def test_check_traffic_limit(scenario):
    if scenario == "happy":
        assert s.check_traffic_limit(4, "x") == 4 and s.check_traffic_limit(64, "x") == 64
    elif scenario == "sad":
        with pytest.raises(ValueError, match="x: a number of MiB from 1 to 64"):
            s.check_traffic_limit(0, "x")
        with pytest.raises(ValueError):
            s.check_traffic_limit("4", "x")
    else:
        with pytest.raises(ValueError):
            s.check_traffic_limit(True, "x")


def test_llm_traffic_mode(scenario):
    if scenario == "happy":
        assert s.llm_traffic_mode(s.parse_args(["opencode"])) == "llm"
        assert s.llm_traffic_mode(s.parse_args(["opencode", "--llm-traffic", "all"])) == "all"
    elif scenario == "sad":  # no proxy: nothing sees the requests
        assert s.llm_traffic_mode(s.parse_args(["opencode", "--offline", "--llm-traffic", "all"])) == "off"
    else:  # the defaults file's, under the option
        a = s.parse_args(["opencode", "--llm-traffic", "off"])
        a.llm_traffic_default = "all"
        assert s.llm_traffic_mode(a) == "off"
        a.llm_traffic = None
        assert s.llm_traffic_mode(a) == "all"


def test_llm_traffic_config(scenario):
    if scenario == "happy":
        a = s.parse_args(["opencode", "--llm", "box", "--llm-traffic-limit", "2"])
        a.run_id = "r1"
        assert s.llm_traffic_config(a) == {"mode": "llm", "record_limit": 2 << 20, "run": "r1", "session": None}
    elif scenario == "sad":
        assert s.llm_traffic_config(s.parse_args(["opencode"])) is None  # llm without --llm: nothing
        assert s.llm_traffic_config(s.parse_args(["opencode", "--llm", "box", "--llm-traffic", "off"])) is None
    else:
        a = s.parse_args(["claude", "--llm-traffic", "all"])
        a.llm_traffic_limit_default = 3
        assert s.llm_traffic_config(a)["record_limit"] == 3 << 20


def test_llm_traffic_plan(scenario):
    if scenario == "happy":
        plan = s.llm_traffic_plan(s.parse_args(["claude", "--llm-traffic", "all"]))
        assert plan == {"mode": "all", "origin": "--llm-traffic", "recorded": True, "record_limit_mib": 4,
                        "file": "llm-traffic-TIME-RUN.jsonl"}
    elif scenario == "sad":
        assert s.llm_traffic_plan(s.parse_args(["claude", "--no-proxy"]))["recorded"] is False
    else:
        a = s.parse_args(["claude"])
        a.llm_traffic_default = "all"
        assert s.llm_traffic_plan(a)["origin"].endswith("defaults.json")


def test_rotate_traffic_logs(scenario, tmp_path):
    old = time.time() - 7200
    for name in ("llm-traffic-20261101-100000-a.jsonl", "llm-traffic-20261102-100000-b.jsonl"):
        (tmp_path / name).write_bytes(b"x" * 100)
        os.utime(tmp_path / name, (old, old))
    if scenario == "happy":
        assert s.rotate_traffic_logs(tmp_path, limit=150) == ["llm-traffic-20261101-100000-a.jsonl"]
    elif scenario == "sad":
        assert s.rotate_traffic_logs(tmp_path / "missing") == []
    else:  # one written within the hour stays
        os.utime(tmp_path / "llm-traffic-20261101-100000-a.jsonl", None)
        assert s.rotate_traffic_logs(tmp_path, limit=10) == ["llm-traffic-20261102-100000-b.jsonl"]


def test_daily_compaction(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("SANDBOX_AI_AUTO_COMPACT", "1")
    (tmp_path / "state" / "sandbox-ai").mkdir(parents=True)
    spawned = []
    monkeypatch.setattr(s.subprocess, "Popen", lambda command, **kwargs: spawned.append(command))
    a = SimpleNamespace(dry_run=False, probe=False, log_dir=tmp_path / "logs")
    if scenario == "happy":  # once a day, in the background: the start never waits for it
        assert s.daily_compaction(a) is True and spawned[0][-1] == "--auto"
        assert s.daily_compaction(a) is False and len(spawned) == 1  # the stamp: not again today
    elif scenario == "sad":  # a dry run, a probe, no logs, or switched off: none
        for changed in ({"dry_run": True}, {"probe": True}, {"log_dir": None}):
            assert s.daily_compaction(SimpleNamespace(**{**vars(a), **changed})) is False
        monkeypatch.setenv("SANDBOX_AI_AUTO_COMPACT", "0")
        assert s.daily_compaction(a) is False and spawned == []
    else:  # it cannot be started: the start goes on
        monkeypatch.setattr(s.subprocess, "Popen", lambda *args, **kwargs: (_ for _ in ()).throw(OSError("no")))
        assert s.daily_compaction(a) is False


def test_llm_traffic_notes(scenario):
    if scenario == "happy":
        a = s.parse_args(["claude", "--llm-traffic", "all", "--log-dir", "/tmp/logs"])
        a.run_id = "claude-1"
        assert "cloud provider" in s.llm_traffic_notes(a)[0] and "llm-traffic-*-claude-1.jsonl" in \
            s.llm_traffic_notes(a)[0]
    elif scenario == "sad":
        assert s.llm_traffic_notes(s.parse_args(["claude"])) == []
    else:  # only the --llm server's requests: nothing to say
        assert s.llm_traffic_notes(s.parse_args(["opencode", "--llm", "box"])) == []


def test_repeated_block(scenario):
    if scenario == "happy":
        assert rt.repeated_block("x" + "a loop of words, again. " * 300, 10) == len("a loop of words, again. ")
    elif scenario == "sad":
        assert rt.repeated_block("short", 10) is None and rt.repeated_block("-" * 9000, 10) is None
    else:
        assert rt.repeated_block("a loop of words, again. " * 300, 0) is None


def test_whole_chunks(scenario):
    if scenario == "happy":
        pieces = [(b"5\r\n", b""), (b"hel", b"hel"), (b"lo", b"lo"), (b"\r\n", b""), (b"0\r\n\r\n", b"")]
        assert list(rt.whole_chunks(iter(pieces))) == [(b"3\r\nhel\r\n", b"hel"), (b"2\r\nlo\r\n", b"lo"),
                                                       (b"0\r\n\r\n", b"")]
    elif scenario == "sad":
        assert list(rt.whole_chunks(iter([]))) == []
    else:  # a size line that only starts like the last chunk's
        assert list(rt.whole_chunks(iter([(b"0a\r\n", b"")]))) == []


# --- Hermes (sandbox/hermes.py): its module, its managed configuration -----------------------------------------------


def test_load_hermes_module(scenario):
    module = s.load_hermes_module()
    if scenario == "happy":
        assert module is s.load_hermes_module() and module.parse(["kanban,web-search"]) == ["kanban", "web-search"]
    elif scenario == "sad":
        with pytest.raises(ValueError, match="not a Hermes feature"):
            module.parse(["docker"])
    else:  # gateway:all is every platform, each feature once
        assert module.parse(["gateway:all", "gateway:telegram", ""]) == [
            "gateway:telegram", "gateway:discord", "gateway:slack"]


def test_hermes_managed(scenario):
    if scenario == "happy":
        assert s.hermes_managed(s.parse_args(["hermes"]))
    elif scenario == "sad":
        assert not s.hermes_managed(s.parse_args(["claude"]))
        assert not s.hermes_managed(s.parse_args(["hermes", "--probe"]))
    else:  # a binary of your own runs no Hermes: nothing managed
        assert not s.hermes_managed(s.parse_args(["hermes", "--binary", "/bin/true"]))


def test_load_telemetry_guard(scenario):
    """telemetry_guard.py, loaded by path: the guard of the agents' commands and the opt-outs it pins."""
    guard = s.load_telemetry_guard()
    if scenario == "happy":
        assert guard.AGENTS == ("claude", "codex", "opencode", "qwen", "goose", "dsh", "opencode2", "pi", "omp",
                                "letta", "openhands", "nanobot", "vibe", "zcode")
        assert s.TELEMETRY_TOOLS == guard.TOOLS and guard.pinned("claude")["CLAUDE_CODE_ENABLE_TELEMETRY"] == "0"
    elif scenario == "sad":
        assert guard.refused("qwen", ["--telemetry"], {})[0] == "--telemetry"
        assert guard.refused("goose", [], {"GOOSE_TELEMETRY_ENABLED": "true"})[0] == "GOOSE_TELEMETRY_ENABLED=true"
        assert guard.refused("vibe", [], {"VIBE_ENABLE_TELEMETRY": "true"})[0] == "VIBE_ENABLE_TELEMETRY=true"
        assert guard.refused("vibe", [], {"SENTRY_DSN": "x"})[0] == "SENTRY_DSN=x" and guard.refused("vibe", [], {}) is None
    else:  # a module of its own each time, the launcher's own copy untouched
        assert guard is not s.TELEMETRY_GUARD and guard.MESSAGE == s.TELEMETRY_GUARD.MESSAGE
        assert guard.refused("claude", [], {"CLAUDE_CODE_ENTRYPOINT": "cli"}) is None


def test_telemetry_guarded(scenario):
    """The agents whose own command the sandbox has: guarded, their managed configuration pinned."""
    if scenario == "happy":
        assert s.telemetry_guarded(s.parse_args(["opencode"])) == ["opencode"]
        assert s.telemetry_guarded(s.parse_args(["qwen", "--binary", "/bin/bash"])) == ["qwen"]  # its shell
    elif scenario == "sad":
        assert s.telemetry_guarded(s.parse_args(["hermes"])) == []  # its own guard (hermes_guard.py)
        assert s.telemetry_guarded(s.parse_args(["claude", "--probe"])) == []
    else:  # the team image has all three, whichever lead the start; bwrap only the start's own (the host's)
        assert s.telemetry_guarded(s.parse_args(["opencode", "--with", "codex"])) == ["opencode", "codex", "claude"]
        assert s.telemetry_guarded(s.parse_args(["claude", "--backend", "bwrap"])) == ["claude"]


def test_telemetry_guard_files(scenario):
    if scenario == "happy":
        files = s.telemetry_guard_files(s.parse_args(["codex"]), {})
        assert set(files) == {"telemetry-guard/telemetry_guard.py", "telemetry-guard/telemetry-guard.mjs",
                              "codex/managed_config.toml"}
        assert tomllib.loads(files["codex/managed_config.toml"])["analytics"] == {"enabled": False}
    elif scenario == "sad":
        assert s.telemetry_guard_files(s.parse_args(["hermes"]), {}) == {}
        assert s.telemetry_guard_files(s.parse_args(["goose", "--probe"]), {}) == {}
    else:  # Claude Code's hooks keep their place in its managed settings; bwrap: no guard files (the host's agent)
        hooks = {"claude-code/managed-settings.json": json.dumps({"allowManagedHooksOnly": True, "env": {"X": "1"}})}
        files = s.telemetry_guard_files(s.parse_args(["claude", "--backend", "bwrap"]), hooks)
        settings = json.loads(files["claude-code/managed-settings.json"])
        assert set(files) == {"claude-code/managed-settings.json"} and settings["allowManagedHooksOnly"] is True
        assert settings["env"]["X"] == "1" and settings["env"]["DISABLE_TELEMETRY"] == "1"


def test_telemetry_guard_mounts(scenario, monkeypatch):
    if scenario == "happy":
        mounts = s.telemetry_guard_mounts(s.parse_args(["opencode"]), "/S")
        assert mounts == [(Path("/S/telemetry-guard/telemetry_guard.py"), "/usr/local/lib/sandbox-ai/telemetry_guard.py"),
                          (Path("/S/telemetry-guard/telemetry-guard.mjs"),
                           "/usr/local/lib/sandbox-ai/telemetry-guard.mjs"),
                          (Path("/S/opencode"), "/etc/opencode")]
    elif scenario == "sad":
        assert s.telemetry_guard_mounts(s.parse_args(["hermes"]), "/S") == []
    else:  # a managed directory the hooks mount already is not mounted twice
        monkeypatch.setattr(s, "hook_mount", lambda a, session: (Path(session) / "codex", "/etc/codex"))
        targets = [target for _, target in s.telemetry_guard_mounts(s.parse_args(["codex"]), "/S")]
        assert "/etc/codex" not in targets and len(targets) == 2


def test_hermes_guarded(scenario, tmp_path, capsys):
    """Hermes' telemetry guard: in every sandbox of its image where `hermes` can be typed, mounted read-only."""
    if scenario == "happy":
        a = s.parse_args(["hermes"])
        assert s.hermes_guarded(a)
        hermes = s.load_hermes_module()
        mounts = hermes.guard_mounts(tmp_path)
        assert [target for _, target in mounts] == [
            f"{hermes.SITE_PACKAGES}/sandbox_ai_hermes_guard.py", f"{hermes.SITE_PACKAGES}/sandbox-ai-telemetry-off.pth"]
    elif scenario == "sad":
        assert not s.hermes_guarded(s.parse_args(["claude"]))
        assert not s.hermes_guarded(s.parse_args(["hermes", "--probe"]))
    else:  # a shell in Hermes' image: no managed Hermes start, but `hermes` can be typed there - guarded
        a = s.parse_args(["hermes", "--binary", "/bin/bash"])
        assert s.hermes_guarded(a) and not s.hermes_managed(a)


def test_hermes_files(scenario):
    if scenario == "happy":
        files = s.hermes_files(s.parse_args(["hermes", "--mcp", "demo", "--hermes-enable", "kanban"]))
        config = json.loads(files["hermes/config.yaml"])
        assert config["terminal"] == {"backend": "local"} and config["kanban"] == {"dispatch_in_gateway": True}
        assert config["mcp_servers"]["demo"]["args"] == s.mcp_bridge_args("demo")
        assert files["hermes/.env"] == "TERMINAL_ENV=local\n"
    elif scenario == "sad":  # an old --telemetry on: ignored - no update checks, never telemetry or another terminal
        config = json.loads(s.hermes_files(s.parse_args(["hermes", "--telemetry", "on"]))["hermes/config.yaml"])
        assert config["updates"] == {"check": False} and config["terminal"] == {"backend": "local"}
        assert config["telemetry"] == {"shared_metrics": {"enabled": False}}
    else:  # a helper's long tasks get the long timeout
        a = s.parse_args(["hermes", "--mcp", "helper-claude-x"])
        config = json.loads(s.hermes_files(a)["hermes/config.yaml"])
        assert config["mcp_servers"]["helper-claude-x"]["timeout"] == s.LONG_TOOL_TIMEOUT


# --- DeepSeek Harness and Qwen Code (sandbox/dsh.py, sandbox/qwen.py): modules, read-only configuration, the gate --


def test_load_dsh_module(scenario):
    module = s.load_dsh_module()
    if scenario == "happy":
        assert module is s.load_dsh_module() and module.VERSION == "0.3.0-rc.1"
        assert module.command_args([]) == ["chat"], "the chat in the terminal (dsh.command builds its command line)"
        assert module.command_args(["web"]) == ["web", "--patch", module.PATCH, "--no-open", "--host", "127.0.0.1",
                                                "--port", "3080"]
    elif scenario == "sad":
        with pytest.raises(ValueError, match="not in a sandbox"):
            module.check(argparse.Namespace(agent="dsh", agent_args=["desktop"], allow_host=[], no_inspect=[]))
    else:  # the launcher's own flags take no patch; --profile NAME gets it after the name
        assert module.command_args(["--version"]) == ["--version"]
        assert module.command_args(["--profile", "sdk"]) == ["--profile", "sdk", "--patch", module.PATCH]


def test_load_qwen_module(scenario):
    module = s.load_qwen_module()
    if scenario == "happy":
        assert module is s.load_qwen_module() and module.parse(["updates,extensions"]) == ["updates", "extensions"]
    elif scenario == "sad":
        with pytest.raises(ValueError, match="not a Qwen Code feature"):
            module.parse(["sandbox"])
    else:  # each feature once, case and blanks ignored
        assert module.parse([" UPDATES ", "updates", ",,"]) == ["updates"]


def test_load_goose_module(scenario):
    module = s.load_goose_module()
    if scenario == "happy":
        assert module is s.load_goose_module() and module.VERSION == "1.62.0"
        assert module.parse(["scheduler,model-catalog"]) == ["scheduler", "model-catalog"]
    elif scenario == "sad":
        with pytest.raises(ValueError, match="not a Goose feature"):
            module.parse(["telemetry"])
        with pytest.raises(ValueError, match="needs --goose-enable updates"):
            module.check(argparse.Namespace(agent="goose", agent_args=["update"], allow_host=[], no_inspect=[]))
    else:  # gateway:all is every gateway; each feature once, case and blanks ignored
        assert module.parse(["gateway:all", " SCHEDULER ", "scheduler", ",,"]) == ["gateway:telegram", "scheduler"]


def test_load_openhands_module(scenario):
    module = s.load_openhands_module()
    if scenario == "happy":
        assert module is s.load_openhands_module() and module.VERSION == "1.54.0"
        assert module.SERVER_VERSION == "1.69.0" and module.parse(["automations"]) == ["automations"]
    elif scenario == "sad":
        with pytest.raises(ValueError, match="not an OpenHands feature"):
            module.parse(["telemetry"])
        with pytest.raises(ValueError, match="--public in OpenHands' arguments"):
            module.check(argparse.Namespace(agent="openhands", agent_args=["--public"], allow_host=[], no_inspect=[]))
    else:  # each feature once, case and blanks ignored; a task's text is never read as an option
        assert module.parse([" AUTOMATIONS ", "automations", ",,"]) == ["automations"]
        assert module.refused_arg(["task", "--text=--public"]) is None


def test_load_nanobot_module(scenario):
    module = s.load_nanobot_module()
    if scenario == "happy":
        assert module is s.load_nanobot_module() and module.VERSION == "0.5.0"
        assert module.parse(["scheduler,web-search"]) == ["scheduler", "web-search"]
    elif scenario == "sad":
        with pytest.raises(ValueError, match="not a nanobot feature"):
            module.parse(["telemetry"])
        with pytest.raises(ValueError, match="needs --nanobot-enable updates"):
            module.check(argparse.Namespace(agent="nanobot", agent_args=["update"], allow_host=[], no_inspect=[]))
    else:  # gateway:all is every chat channel; each feature once, case and blanks ignored
        assert module.parse(["gateway:all", " SCHEDULER ", "scheduler", ",,"]) == ["gateway:telegram", "scheduler"]


def test_load_letta_module(scenario):
    module = s.load_letta_module()
    if scenario == "happy":
        assert module is s.load_letta_module() and module.VERSION == "0.34.93"
        assert module.parse(["cloud,updates"]) == ["cloud", "updates"]
    elif scenario == "sad":
        with pytest.raises(ValueError, match="not a Letta Code feature"):
            module.parse(["telemetry"])
        with pytest.raises(ValueError, match="needs --letta-enable updates"):
            module.check(argparse.Namespace(agent="letta", agent_args=["update"], allow_host=[], no_inspect=[]))
    else:  # each feature once, case and blanks ignored; channels are no feature (refused as arguments)
        assert module.parse([" CLOUD ", "cloud", ",,"]) == ["cloud"]
        assert module.refused_arg(["server", "--channels", "telegram"], list(module.FEATURES))


def test_load_opencode2_module(scenario):
    module = s.load_opencode2_module()
    if scenario == "happy":
        assert module is s.load_opencode2_module() and module.VERSION == "2.5.1"
        assert module.parse(["plugins,updates"]) == ["plugins", "updates"]
    elif scenario == "sad":
        with pytest.raises(ValueError, match="not an OpenCode 2 feature"):
            module.parse(["telemetry"])
        with pytest.raises(ValueError, match="needs --opencode2-enable plugins"):
            module.check(argparse.Namespace(agent="opencode2", agent_args=["plugin", "add", "x"], allow_host=[],
                                            no_inspect=[]))
    else:  # each feature once, case and blanks ignored; remote pairing is no feature (refused as an argument)
        assert module.parse([" PLUGINS ", "plugins", ",,"]) == ["plugins"]
        assert module.refused_arg(["pair", "--remote"], list(module.FEATURES))


def test_opencode2_content(scenario):
    if scenario == "happy":  # the update switches always; -D, --model and the --mcp servers when given
        assert s.opencode2_content(s.parse_args(["opencode2"])) == {"update": "disable", "autoupdate": False}
        layer = s.opencode2_content(s.parse_args(["opencode2", "-D", "--model", "anthropic/x", "--mcp", "demo"]))
        assert layer["model"] == "anthropic/x" and layer["permissions"][0]["effect"] == "allow"
        assert layer["mcp"]["servers"]["demo"]["codemode"] is False
    elif scenario == "sad":  # --telemetry on changes nothing of it; the updates feature is the only way to the check
        assert s.opencode2_content(s.parse_args(["opencode2", "--telemetry", "on"])) == {"update": "disable",
                                                                                      "autoupdate": False}
        assert s.opencode2_content(s.parse_args(["opencode2", "--opencode2-enable", "updates"])) == {"update": "notify"}
    else:  # a helper's long tasks get the long timeout (milliseconds)
        layer = s.opencode2_content(s.parse_args(["opencode2", "--mcp", "helper-claude-x"]))
        assert layer["mcp"]["servers"]["helper-claude-x"]["timeout"]["execution"] == s.LONG_TOOL_TIMEOUT * 1000


def test_load_pi_module(scenario):
    module = s.load_pi_module()
    if scenario == "happy":
        assert module is s.load_pi_module() and module.VERSION == "1.8.0"
        assert module.parse(["packages,share"]) == ["packages", "share"]
    elif scenario == "sad":
        with pytest.raises(ValueError, match="not a Pi feature"):
            module.parse(["telemetry"])
        with pytest.raises(ValueError, match="needs --pi-enable packages"):
            module.check(argparse.Namespace(agent="pi", agent_args=["install", "npm:@x/y"], allow_host=[],
                                            no_inspect=[]))
    else:  # each feature once, case and blanks ignored; Pi updating itself is refused whatever is enabled
        assert module.parse([" SHARE ", "share", ",,"]) == ["share"]
        assert module.refused_arg(["update"], list(module.FEATURES))


def test_load_vibe_module(scenario):
    module = s.load_vibe_module()
    if scenario == "happy":
        assert module is s.load_vibe_module() and module.VERSION == "3.2.1"
        assert module.parse(["updates,account"]) == ["updates", "account"]
    elif scenario == "sad":
        with pytest.raises(ValueError, match="not a Mistral Vibe feature"):
            module.parse(["telemetry"])
        with pytest.raises(ValueError, match="in Mistral Vibe's arguments"):
            module.check(argparse.Namespace(agent="vibe", agent_args=["update"], allow_host=[], no_inspect=[]))
    else:  # each feature once, case and blanks ignored; Vibe updating itself is refused whatever is enabled
        assert module.parse([" ACCOUNT ", "account", ",,"]) == ["account"]
        assert module.refused_arg(["update"], list(module.FEATURES)) and module.refused_arg(["--setup"])


def test_vibe_environment(scenario):
    if scenario == "happy":
        a = s.parse_args(["vibe", "--no-config"])
        env = s.vibe_environment(a)
        assert env["VIBE_ENABLE_TELEMETRY"] == "false" and env["VIBE_ENABLE_UPDATE_CHECKS"] == "false"
        assert "VIBE_MCP_SERVERS" not in env and "VIBE_PROVIDERS" not in env
    elif scenario == "sad":  # a helper's Vibe has no MCP servers of its lead's; a feature sets only its own variable
        a = s.parse_args(["vibe", "--no-config", "--vibe-enable", "updates"])
        a.mcp, a.helper_of = ["demo"], "claude"
        env = s.vibe_environment(a)
        assert "VIBE_MCP_SERVERS" not in env and env["VIBE_ENABLE_UPDATE_CHECKS"] == "true"
        assert env["VIBE_ENABLE_TELEMETRY"] == "false" and env["VIBE_ENABLE_AUTO_UPDATE"] == "false"
    else:  # --show-thinking is its show_thinking_nodes, either way; the MCP servers as stdio bridges
        a = s.parse_args(["vibe", "--no-config", "--show-thinking", "off"])
        a.mcp = ["demo"]
        env = s.vibe_environment(a)
        assert env["VIBE_SHOW_THINKING_NODES"] == "false"
        assert json.loads(env["VIBE_MCP_SERVERS"])[0]["name"] == "sandbox_ai_demo"


def _vibe_instructions(*arguments, replace=True):
    a = s.parse_args(["vibe", "--no-config", *arguments])
    a.instructions_doc = {"name": "Rules", "text": "Answer in German.", "replace": replace, "source": "test"}
    return a


def test_vibe_replaced(scenario):
    """The instructions replace Vibe's system prompt: its own start, with a prompt that asks to (an agent profile)."""
    if scenario == "happy":
        assert s.vibe_replaced(_vibe_instructions()) is True
    elif scenario == "sad":  # appended (no replace asked), none given, a helper's, a shell's (--binary), a probe
        assert s.vibe_replaced(_vibe_instructions(replace=False)) is False
        assert s.vibe_replaced(s.parse_args(["vibe", "--no-config"])) is False
        helper = _vibe_instructions()
        helper.helper_of = "claude"
        assert s.vibe_replaced(helper) is False
        assert s.vibe_replaced(_vibe_instructions("--probe")) is False
    else:  # another agent --with: the lead's instructions are not its own
        view = s.companion_view(s.parse_args(["claude", "--with", "vibe", "--no-config"]), "vibe")
        view.instructions_doc = {"name": "Rules", "text": "x", "replace": True, "source": "test"}
        assert s.vibe_replaced(view) is False


def test_vibe_instructions_mounts(scenario, tmp_path):
    """The profile and its prompt file, staged for the read-only mounts at ~/.vibe/agents and ~/.vibe/prompts."""
    if scenario == "happy":
        mounts = s.vibe_instructions_mounts(_vibe_instructions(), tmp_path)
        assert [target for _, target in mounts] == ["/root/.vibe/agents", "/root/.vibe/prompts"]
        assert (mounts[1][0] / "sandbox-ai-system.md").read_text() == "Answer in German.\n"
        assert 'system_prompt_id = "sandbox-ai-system"' in (mounts[0][0] / "sandbox-ai.toml").read_text()
    elif scenario == "sad":  # nothing replaced: nothing staged
        staging = tmp_path / "staging"
        staging.mkdir()
        assert s.vibe_instructions_mounts(_vibe_instructions(replace=False), staging) == []
        assert list(staging.iterdir()) == []
    else:  # staged twice (a restart): the files are written again, whole
        s.vibe_instructions_mounts(_vibe_instructions(), tmp_path)
        mounts = s.vibe_instructions_mounts(_vibe_instructions(), tmp_path)
        assert len(mounts) == 2 and len(list((tmp_path / "vibe-prompts").iterdir())) == 1


def test_variable_companions(scenario):
    if scenario == "happy":
        a = s.parse_args(["claude", "--with", "vibe", "--no-config"])
        assert s.variable_companions(a) == ["vibe"] and s.managed_companions(a) == []
    elif scenario == "sad":  # nothing --with, nothing: and not in a probe, where no agent runs
        assert s.variable_companions(s.parse_args(["claude", "--no-config"])) == []
        a = s.parse_args(["claude", "--with", "vibe", "--no-config"])
        a.probe = True
        assert s.variable_companions(a) == []
    else:  # the agents with a managed directory are not among them
        a = s.parse_args(["claude", "--with", "pi", "--no-config"])
        assert s.variable_companions(a) == [] and s.managed_companions(a) == ["pi"]


def test_vibe_note_skill(scenario, tmp_path):
    staging = tmp_path / "kits"
    staging.mkdir()
    if scenario == "happy":
        mounts = s.vibe_note_skill(staging, [], "NOTE")
        assert mounts == [(staging / "skills", "/root/.agents/skills")]
        text = (staging / "skills/sandbox-ai-run/SKILL.md").read_text()
        assert text.startswith("---\nname: sandbox-ai-run\n") and text.endswith("\n\nNOTE\n")
    elif scenario == "sad":
        (staging / "skills").mkdir()
        (staging / "skills/sandbox-ai-run").write_text("a file where the skill goes")
        s.vibe_note_skill(staging, [], "NOTE")
        assert (staging / "skills/sandbox-ai-run/SKILL.md").is_file()
    else:
        mounts = [(staging / "skills", "/root/.agents/skills")]
        assert s.vibe_note_skill(staging, mounts, "NOTE") == mounts  # the kits' mount already there: not twice


def test_load_omp_module(scenario):
    module = s.load_omp_module()
    if scenario == "happy":
        assert module is s.load_omp_module() and module.VERSION == "19.4.7"
        assert module.parse(["packages,collab"]) == ["packages", "collab"]
    elif scenario == "sad":
        with pytest.raises(ValueError, match="not an oh-my-pi feature"):
            module.parse(["telemetry"])
        with pytest.raises(ValueError, match="needs --omp-enable packages"):
            module.check(argparse.Namespace(agent="omp", agent_args=["plugin", "install", "x"], allow_host=[],
                                            no_inspect=[]))
    else:  # each feature once, case and blanks ignored; omp updating itself is refused whatever is enabled
        assert module.parse([" COLLAB ", "collab", ",,"]) == ["collab"]
        assert module.refused_arg(["update"], list(module.FEATURES))


def test_agent_module(scenario):
    if scenario == "happy":
        assert s.agent_module("dsh") is s.load_dsh_module() and s.agent_module("qwen") is s.load_qwen_module()
        assert s.agent_module("goose") is s.load_goose_module()
        assert s.agent_module("openhands") is s.load_openhands_module()
        assert s.agent_module("nanobot") is s.load_nanobot_module()
        assert s.agent_module("letta") is s.load_letta_module()
        assert s.agent_module("opencode2") is s.load_opencode2_module()
        assert s.agent_module("pi") is s.load_pi_module()
        assert s.agent_module("omp") is s.load_omp_module()
    elif scenario == "sad":
        assert s.agent_module("claude") is None and s.agent_module("nope") is None
        assert s.agent_module("opencode") is None, "OpenCode 1 has no module of its own"
    else:  # Hermes keeps its own loader (hermes.py has more to it)
        assert s.agent_module("hermes") is None


def test_agent_managed(scenario):
    if scenario == "happy":
        assert s.agent_managed(s.parse_args(["qwen"])) and s.agent_managed(s.parse_args(["dsh"]))
        assert s.agent_managed(s.parse_args(["goose"])) and s.agent_managed(s.parse_args(["openhands"])) and s.agent_managed(s.parse_args(["nanobot"])) and s.agent_managed(s.parse_args(["letta"]))
        assert s.agent_managed(s.parse_args(["opencode2"]))
        assert s.agent_managed(s.parse_args(["pi"])) and s.agent_managed(s.parse_args(["omp"]))
    elif scenario == "sad":
        assert not s.agent_managed(s.parse_args(["claude"]))
        assert not s.agent_managed(s.parse_args(["opencode"])), "OpenCode 1 has no managed directory"
        assert not s.agent_managed(s.parse_args(["qwen", "--probe"]))
    else:  # a binary of your own runs neither: nothing managed
        assert not s.agent_managed(s.parse_args(["dsh", "--binary", "/bin/true"]))


def test_agent_files(scenario):
    if scenario == "happy":
        files = s.agent_files(s.parse_args(["qwen", "--qwen-enable", "updates", "--effort", "low"]))
        settings = json.loads(files["qwen/settings.json"])
        assert settings["general"] == {"enableAutoUpdate": True}
        assert settings["model"] == {"reasoningEffort": "low", "maxSessionTurns": 120}
        assert settings["privacy"] == {"usageStatisticsEnabled": False} and settings["$version"] == 4
        rows = json.loads(s.agent_files(s.parse_args(["dsh", "--mcp", "demo"]))["dsh/sandbox-ai.patch.yml"])
        assert rows[0]["insert"][0]["config"]["args"] == s.mcp_bridge_args("demo")
        config = json.loads(s.agent_files(s.parse_args(["goose", "--mcp", "demo"]))["goose/config.yaml"])
        assert config["extensions"]["demo"]["args"] == s.mcp_bridge_args("demo")
        assert config["GOOSE_MODE"] == "smart_approve" and config["GOOSE_TELEMETRY_ENABLED"] is False
        files = s.agent_files(s.parse_args(["letta", "--mcp", "demo", "--model", "anthropic/claude-sonnet-4-5"]))
        start = json.loads(files["letta/sandbox-ai-start.json"])
        assert start["servers"] == [{"name": "demo", "command": "python3", "args": s.mcp_bridge_args("demo")}]
        assert start["model"] == "anthropic/claude-sonnet-4-5" and files["letta/sandbox-ai-start.py"].startswith("#!")
        files = s.agent_files(s.parse_args(["opencode2", "--mcp", "demo", "-D"]))
        layer = json.loads(files["opencode2/sandbox-ai-layer.json"])
        assert layer["mcp"]["servers"]["demo"]["command"] == ["python3", *s.mcp_bridge_args("demo")]
        assert layer["permissions"] == [{"action": "*", "resource": "*", "effect": "allow"}] and list(files) == [
            "opencode2/sandbox-ai-layer.json"], "the --llm file only with --llm"
        files = s.agent_files(s.parse_args(["pi", "--mcp", "demo"]))
        extension = json.loads(files["pi/sandbox-ai.json"])
        assert [server["name"] for server in extension["servers"]] == ["demo"]
        assert extension["servers"][0]["config"]["args"] == s.mcp_bridge_args("demo")
        assert files["pi/sandbox-ai.js"] == s.load_pi_module().EXTENSION_SCRIPT
        files = s.agent_files(s.parse_args(["omp", "--mcp", "demo"]))
        servers = json.loads(files["omp/plugin/mcp.json"])["mcpServers"]
        assert list(servers) == ["demo"] and servers["demo"]["args"] == s.mcp_bridge_args("demo")
        assert files["omp/sandbox-ai.js"] == s.load_omp_module().EXTENSION_SCRIPT
        assert json.loads(files["omp/sandbox-ai.yml"])["dev"]["autoqa"] is False
    elif scenario == "sad":  # an old --telemetry on: ignored - no update check, never its telemetry
        settings = json.loads(s.agent_files(s.parse_args(["qwen", "--telemetry", "on"]))["qwen/settings.json"])
        assert settings["general"] == {"enableAutoUpdate": False} and settings["telemetry"]["enabled"] is False
        rows = json.loads(s.agent_files(s.parse_args(["dsh", "--telemetry", "on"]))["dsh/sandbox-ai.patch.yml"])
        assert rows == s.load_dsh_module().TELEMETRY_PINNED
        config = json.loads(s.agent_files(s.parse_args(["goose", "--telemetry", "on"]))["goose/config.yaml"])
        assert config["GOOSE_TELEMETRY_ENABLED"] is False
        start = json.loads(s.agent_files(s.parse_args(["letta", "--telemetry", "on"]))["letta/sandbox-ai-start.json"])
        assert start == {"servers": [], "model": None, "cloud": False, "note": None, "hooks": None,
                         "project_hooks": False}
        assert json.loads(s.agent_files(s.parse_args(["pi", "--telemetry", "on"]))["pi/sandbox-ai.json"]) == \
            {"servers": []}
        assert json.loads(s.agent_files(s.parse_args(["omp", "--telemetry", "on"]))["omp/sandbox-ai.yml"])[
            "telemetry"] == {"otlpExportEnabled": False}
    else:  # a helper's long tasks get the long timeout (milliseconds in DSH)
        rows = json.loads(s.agent_files(s.parse_args(["dsh", "--mcp", "helper-claude-x"]))["dsh/sandbox-ai.patch.yml"])
        assert rows[0]["insert"][0]["config"]["toolCallTimeoutMs"] == s.LONG_TOOL_TIMEOUT * 1000
        config = json.loads(s.agent_files(s.parse_args(["goose", "--mcp", "helper-claude-x"]))["goose/config.yaml"])
        assert config["extensions"]["helper-claude-x"]["timeout"] == s.LONG_TOOL_TIMEOUT
        extension = json.loads(s.agent_files(s.parse_args(["pi", "--mcp", "helper-claude-x"]))["pi/sandbox-ai.json"])
        assert extension["servers"][0]["config"]["timeout"] == s.LONG_TOOL_TIMEOUT


def test_openhands_canvas_note(scenario, monkeypatch, capsys):
    """The start's one note of its own about an agent: OpenHands' Agent Canvas on the sandbox's loopback with nothing
    that shows it. No agent's start says it is "not live-tested" (they all were: the user, 2026-11-22)."""
    monkeypatch.setattr(sys, "platform", "linux")
    if scenario == "happy":
        s.openhands_canvas_note(s.parse_args(["openhands"]))
        err = capsys.readouterr().err
        assert "Agent Canvas" in err and err.count("\n") == 1 and "live-tested" not in err
    elif scenario == "sad":  # every other agent, as the agent or a helper: nothing to say
        for argv in (["qwen"], ["goose"], ["letta"], ["opencode2"], ["pi"], ["dsh"], ["hermes"], ["nanobot"],
                     ["claude", "--helper", "dsh", "--helper", "goose"]):
            s.openhands_canvas_note(s.parse_args(argv))
            assert capsys.readouterr().err == "", argv
    else:  # with the sandbox's browser the canvas is shown: nothing to say either
        s.openhands_canvas_note(s.parse_args(["openhands", "--browser"]))
        assert capsys.readouterr().err == ""


def test_own_network(scenario):
    if scenario == "happy":
        assert s.own_network("10.1.2.0/24") and s.own_network("192.168.1.5") and s.own_network("fd00::/8")
    elif scenario == "sad":
        assert not s.own_network("0.0.0.0/0") and not s.own_network("8.8.8.8") and not s.own_network("::/0")
    else:  # not an address at all, or a network only partly private
        assert not s.own_network("example.org") and not s.own_network("10.0.0.0/7")


def test_pinned_telemetry_environment(scenario):
    """The opt-out variables of an agent whose telemetry is never switchable, for every start of its image (--binary
    too; tests/test_feature_review2.py has the start)."""
    if scenario == "happy":
        assert s.pinned_telemetry_environment("goose")["GOOSE_TELEMETRY_OFF"] == "1"
        assert s.pinned_telemetry_environment("qwen")["QWEN_USAGE_STATISTICS_ENABLED"] == "false"
    elif scenario == "sad":  # another agent's telemetry is switchable (--telemetry): nothing pinned here
        assert s.pinned_telemetry_environment("claude") == {} and s.pinned_telemetry_environment(None) == {}
    else:  # a copy: the module's own stays as it is
        found = s.pinned_telemetry_environment("dsh")
        found["DSH_TELEMETRY_DISABLED"] = ""
        assert s.pinned_telemetry_environment("dsh")["DSH_TELEMETRY_DISABLED"] == "1"
        assert set(s.pinned_telemetry_environment("hermes")) >= {"OTEL_SDK_DISABLED", "DO_NOT_TRACK"}


def test_check_telemetry_unproxied(scenario):
    def start(agent, **more):
        return argparse.Namespace(**{"agent": agent, "no_proxy": True, "offline": False, "allow": [],
                                     "allow_tcp": [], **more})
    if scenario == "happy":
        s.check_telemetry_unproxied(start("goose", allow=["192.168.0.0/16"], allow_tcp=["10.0.0.2:11434"]))
        s.check_telemetry_unproxied(start("goose", no_proxy=False, allow=["0.0.0.0/0"]))  # the proxy refuses them
    elif scenario == "sad":
        with pytest.raises(ValueError, match=r"^Hermes's telemetry is always off: --allow 0\.0\.0\.0/0 .*drop --no-proxy"):
            s.check_telemetry_unproxied(start("hermes", allow=["0.0.0.0/0"]))
        with pytest.raises(ValueError, match=r"--allow-tcp \[2001:db8::1\]:443"):
            s.check_telemetry_unproxied(start("qwen", allow_tcp=["[2001:db8::1]:443"]))
    else:  # another agent's telemetry is switchable; an offline start opens nothing
        s.check_telemetry_unproxied(start("codex", allow=["0.0.0.0/0"]))
        s.check_telemetry_unproxied(start("dsh", offline=True, allow=["0.0.0.0/0"]))


# -- 0.1.95, performance round 1 --

def test_anchored_sub(scenario):
    pattern = re.compile(r"\bkey=\w+")
    text = "a key=1 b xkey=2 key=3"
    if scenario == "happy":
        starts = [m.start() for m in re.finditer("key", text)]
        assert rt.anchored_sub(pattern, "[k]", text, starts) == pattern.sub("[k]", text) == "a [k] b xkey=2 [k]"
    elif scenario == "sad":
        assert rt.anchored_sub(pattern, "[k]", text, []) == text  # no start: nothing replaced
        assert rt.anchored_sub(pattern, "[k]", text, [0, 1, 50]) == text  # starts where nothing begins
    else:  # repeats and starts inside a match already replaced are passed over
        assert rt.anchored_sub(pattern, "[k]", text, [2, 2, 3, 4, 17, 17]) == "a [k] b xkey=2 [k]"


def test_found_at(scenario):
    if scenario == "happy":
        assert list(rt.found_at("ab-ab", "ab", "-")) == [0, 2, 3]
    elif scenario == "sad":
        assert list(rt.found_at("xyz", "ab")) == []
    else:  # overlapping and shared places
        assert list(rt.found_at("aaa", "aa", "a")) == [0, 0, 1, 1, 2]


def test_names_starts(scenario):
    if scenario == "happy":
        assert list(rt.names_starts("x token=1 &secret=2")) == [2, 11]
    elif scenario == "sad":
        assert list(rt.names_starts("no equals here")) == [] and list(rt.names_starts("= =")) == []
    else:  # re.I's letters beyond ASCII belong to the run; a digit ends it
        assert list(rt.names_starts("\u017fecret=1 9ab=2")) == [0, 10]


def test_lowered_starts(scenario):
    starts = rt.lowered_starts("bearer", "token")
    if scenario == "happy":
        assert list(starts("A Bearer x TOKEN")) == [2, 11]
    elif scenario == "sad":
        assert list(starts("nothing")) == []
    else:  # a letter str.lower() folds otherwise than re.I: search everything
        assert starts("ba\u017fic") is None and starts("\u0130 token") is None


def test_window_starts(scenario):
    starts = rt.window_starts("://", 3, 1)
    if scenario == "happy":
        assert list(starts("xx abc://")) == [3, 4, 5]
    elif scenario == "sad":
        assert list(starts("no scheme")) == []
    else:  # at the text's start, and two windows that overlap: each place once
        assert list(starts("a://b://")) == [0, 2, 3, 4]


def test_compact_json(scenario):
    def plain(value):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)
    if scenario == "happy":
        value = {"a": [1, {"b": "\u00e9"}], "c": None}
        assert rt.compact_json(value) == plain(value)
    elif scenario == "sad":
        value = {1: "a", "b": object}
        assert rt.compact_json(value) == plain(value)  # non-string keys: one dumps(); other objects as str()
        looped = []
        looped.append(looped)
        with pytest.raises((ValueError, RecursionError)):
            rt.compact_json(looped)
    else:
        value = [[[[[[{"deep": []}]]]]]]
        assert rt.compact_json(value, 2) == plain(value) and rt.compact_json({}) == "{}"


def test_in_background(scenario):
    if scenario == "happy":
        assert s.in_background(lambda x, y: x + y, 2, 3)() == 5
    elif scenario == "sad":
        def fails():
            raise ValueError("no")
        with pytest.raises(ValueError, match="no"):
            s.in_background(fails)()
    else:  # it runs meanwhile, before its result is asked for
        ran = threading.Event()
        result = s.in_background(ran.set)
        assert ran.wait(5) and result() is None


def test_in_threads(scenario):
    if scenario == "happy":
        assert s.in_threads({"a": lambda: 1, "b": lambda: 2}) == {"a": 1, "b": 2}
    elif scenario == "sad":
        found = s.in_threads({"a": lambda: 1 / 0})
        assert isinstance(found["a"], ZeroDivisionError)
    else:
        assert s.in_threads({}) == {}


def test_looked_up_together(scenario):
    asked = []

    def resolve(names):
        asked.append(list(names))
        if "gone.example.org" in names:
            raise ValueError("Podman DNS returned no addresses for gone.example.org")
        return {name: ["203.0.113.9"] for name in names}
    if scenario == "happy":  # two groups: asked once, each group answered from it
        lookup = s.looked_up_together(resolve, ["a.example.org"], ["b.example.org", "a.example.org"])
        assert lookup(["b.example.org"]) == {"b.example.org": ["203.0.113.9"]} and lookup(["a.example.org"])
        assert asked == [["a.example.org", "b.example.org"]]
    elif scenario == "sad":  # the one lookup fails: each group goes to RESOLVE itself, as before
        assert s.looked_up_together(resolve, ["a.example.org"], ["gone.example.org"]) is resolve
        assert asked == [["a.example.org", "gone.example.org"]]
    else:  # one group, or none: nothing asked ahead - unless AHEAD (while the MCP servers come up)
        assert s.looked_up_together(resolve, ["a.example.org"], []) is resolve
        assert s.looked_up_together(resolve) is resolve and asked == []
        assert s.looked_up_together(resolve, ["a.example.org"], [], ahead=True)(["a.example.org"])
        assert asked == [["a.example.org"]]


def test_looked_up_ahead(scenario):
    def resolve(names):
        return {name: ["203.0.113.9"] for name in names}
    if scenario == "happy":
        lookup = s.in_background(lambda: s.looked_up_together(resolve, ["a.example.org"], ahead=True))
        assert s.looked_up_ahead(lookup, resolve)(["a.example.org"]) == {"a.example.org": ["203.0.113.9"]}
    elif scenario == "sad":  # the look-ahead itself broke: the names are asked as before
        def broken():
            raise KeyError("result")
        assert s.looked_up_ahead(s.in_background(broken), resolve) is resolve
    else:
        assert s.looked_up_ahead(None, resolve) is resolve


def test_start_image_checks(scenario, tmp_path, monkeypatch):
    monkeypatch.delenv("SANDBOX_AI_MCP_NO_IMAGE_CHECK", raising=False)
    monkeypatch.setattr(s.shutil, "which", lambda name, *rest, **options: "/usr/bin/" + name)
    asked = []

    def run(command, **kwargs):
        asked.append(command[-1])
        return subprocess.CompletedProcess(command, 0 if "codex" in command[-1] else 1)
    monkeypatch.setattr(s.subprocess, "run", run)
    if scenario == "happy":  # several images: asked meanwhile, the problems in their order
        problems = s.start_image_checks(s.parse_args(["qwen", "--workspace", str(tmp_path), "--helper", "codex"]))
        assert [p.split(" (")[0] for p in problems()] == ["The image of qwen"]
        assert sorted(i for i in asked if "{{" not in i) == ["localhost/codex-sandbox:latest", "localhost/qwen-sandbox:latest"]
    elif scenario == "sad":  # one image: asked at once, where it is asked for
        check = s.start_image_checks(s.parse_args(["claude", "--workspace", str(tmp_path)]))
        assert asked == ["localhost/claude-sandbox:latest"] and len(check()) == 1
    else:  # Bubblewrap: nothing to ask
        assert s.start_image_checks(s.parse_args(["claude", "--backend", "bwrap", "--workspace", str(tmp_path)]))() \
            == [] and asked == []


def test_start_mcp_servers(scenario):
    order = []

    class Fake:
        def begin_running(self, name, a, vpn=None):
            order.append(("begin", name, vpn))
            if name == "bad-begin":
                raise ValueError("begin")
            return lambda: order.append(("ready", name))
    progress = Mock()
    if scenario == "happy":
        s.start_mcp_servers(Fake(), None, ["a", "b"], {"b": "home"}, progress)
        assert order == [("begin", "a", None), ("begin", "b", "home"), ("ready", "a"), ("ready", "b")]
        assert "behind the VPN home" in progress.step.call_args_list[1].args[0]
    elif scenario == "sad":
        with pytest.raises(ValueError, match="begin"):
            s.start_mcp_servers(Fake(), None, ["a", "bad-begin", "c"], {}, progress)
        assert order == [("begin", "a", None), ("begin", "bad-begin", None), ("ready", "a")]
    else:  # one server: no step for waiting
        s.start_mcp_servers(Fake(), None, ["a"], {}, progress)
        assert len(progress.step.call_args_list) == 1 and order[-1] == ("ready", "a")


def test_build_missing_image(scenario, tmp_path, monkeypatch):
    """A start whose own image (sandbox-ai build ...) is missing builds it first (a build as root went into root's
    Podman store, the user's start did not see it and only said so); pulled images, dry runs, a remote Podman and
    SANDBOX_AI_NO_AUTO_BUILD=1 build nothing, and a failed build leaves the problem as it was."""
    monkeypatch.delenv("SANDBOX_AI_MCP_NO_IMAGE_CHECK", raising=False)
    monkeypatch.delenv("SANDBOX_AI_NO_AUTO_BUILD", raising=False)
    monkeypatch.setattr(s.shutil, "which", lambda name, *rest, **options: "/usr/bin/" + name)
    if scenario != "happy":  # one pass over every case is enough; edge: an image that is pulled is never built
        a = s.parse_args(["claude", "--workspace", str(tmp_path), "--image", "example.org/mine:1"])
        assert s.build_missing_image(a, "claude", a.image) is False
        return
    built, ran = set(), []

    def run(command, **kwargs):
        ran.append(command)
        if command[2:3] == ["exists"]:
            return subprocess.CompletedProcess(command, 0 if command[-1] in built else 1)
        if "build" in command and command[0] != "podman":
            built.add(f"localhost/{command[-1]}-sandbox:latest")
            return subprocess.CompletedProcess(command, 0)
        return subprocess.CompletedProcess(command, 1, "", "")
    monkeypatch.setattr(s.subprocess, "run", run)
    assert s.start_image_problems(s.parse_args(["qwen", "--workspace", str(tmp_path)])) == []
    assert any(c[-2:] == ["build", "qwen"] and c[1] == "-I" for c in ran)
    # A dry run (the app's check before a start) builds nothing and refuses nothing the start builds itself.
    ran.clear()
    built.clear()
    assert s.start_image_problems(s.parse_args(["qwen", "--workspace", str(tmp_path), "--dry-run"])) == []
    assert not any("build" in c for c in ran)
    # Not built: a remote Podman, the switch, a pulled image.
    for argv in (["codex", "--workspace", str(tmp_path), "--podman-url", "unix:///run/x.sock"],
                 ["claude", "--workspace", str(tmp_path), "--image", "example.org/mine:1"]):
        ran.clear()
        built.clear()
        assert len(s.start_image_problems(s.parse_args(argv))) == 1
        assert not any("build" in c for c in ran)
    monkeypatch.setenv("SANDBOX_AI_NO_AUTO_BUILD", "1")
    ran.clear()
    assert len(s.start_image_problems(s.parse_args(["goose", "--workspace", str(tmp_path)]))) == 1
    assert not any("build" in c for c in ran)
    # A failed build: the problem stays, said with the build that failed just now.
    monkeypatch.delenv("SANDBOX_AI_NO_AUTO_BUILD")
    monkeypatch.setattr(s.subprocess, "run", lambda command, **kwargs: subprocess.CompletedProcess(command, 1, "", ""))
    assert s.start_image_problems(s.parse_args(["hermes", "--workspace", str(tmp_path)]))[0].endswith(
        ": sandbox-ai build hermes\n  (its build failed just now - what it said is above: fix that first)")


def test_podman_store_note(scenario, monkeypatch, tmp_path):
    a = s.parse_args(["qwen", "--workspace", str(tmp_path)])
    if scenario == "happy":
        monkeypatch.setattr(s.subprocess, "run", lambda command, **kwargs: subprocess.CompletedProcess(
            command, 0, "/home/me/.local/share/containers/storage\n", ""))
        assert s.podman_store_note(a).startswith(" (Podman's image store: /home/me/.local/share/containers/storage, "
                                                 "user ")
    elif scenario == "sad":
        monkeypatch.setattr(s.subprocess, "run", lambda command, **kwargs: subprocess.CompletedProcess(
            command, 125, "", "Error"))
        assert s.podman_store_note(a) == ""
    else:
        def fail(command, **kwargs):
            raise OSError("no podman")
        monkeypatch.setattr(s.subprocess, "run", fail)
        assert s.podman_store_note(a) == ""


# --- telemetry is always off (0.1.95): the retired on, Codex's overrides ------------------------------------------

def test_note_telemetry_retired(scenario, monkeypatch, capsys):
    monkeypatch.setattr(s, "_telemetry_retired_noted", False)
    if scenario == "happy":
        s.note_telemetry_retired()
        assert capsys.readouterr().err == s.TELEMETRY_RETIRED_NOTE + "\n"
    elif scenario == "sad":  # said once per process
        s.note_telemetry_retired()
        s.note_telemetry_retired()
        assert capsys.readouterr().err.count("'on' is ignored") == 1
    else:  # through the option and the defaults file alike
        assert s.parse_args(["claude", "--telemetry", "on"]).telemetry is None
        assert s.parse_args(["claude", "--telemetry", "strict"]).telemetry == "strict"
        assert "'on' is ignored" in capsys.readouterr().err


def test_codex_telemetry_args(scenario):
    if scenario == "happy":
        args = s.codex_telemetry_args("off")
        assert args[:2] == ["-c", "check_for_update_on_startup=false"] and "analytics.enabled=false" in args
    elif scenario == "sad":  # the retired on is off
        assert s.codex_telemetry_args("on") == s.codex_telemetry_args("off")
    else:
        assert s.codex_telemetry_args("strict")[-2:] == ["-c", "features.plugins=false"]


def test_check_codex_telemetry_args(scenario):
    if scenario == "happy":
        s.check_codex_telemetry_args(s.parse_args(["codex", "--", "-c", "model=o4", "exec", "x"]))
        s.check_codex_telemetry_args(s.parse_args(["claude", "--", "-c", "analytics.enabled=true"]))  # not Codex
    elif scenario == "sad":
        with pytest.raises(ValueError, match="Codex's telemetry is always off"):
            s.check_codex_telemetry_args(s.parse_args(["codex", "--", "-c", "analytics.enabled=true"]))
        with pytest.raises(ValueError, match="Codex's telemetry is always off"):
            s.check_codex_telemetry_args(s.parse_args(["codex", "--", "--config=otel.exporter=otlp-http"]))
    else:  # after "--" it is the prompt's, not an option
        s.check_codex_telemetry_args(s.parse_args(["codex", "--", "exec", "--", "-c", "analytics.enabled=true"]))


def test_codex_config_replaced(scenario):
    if scenario == "happy":
        assert s.codex_config_replaced("[analytics]\nenabled = true\n", "analytics", "enabled", "false") == \
            "[analytics]\nenabled = false\n"
    elif scenario == "sad":
        with pytest.raises(ValueError):
            s.codex_config_replaced("analytics = { enabled = true }\n", "analytics", "enabled", "false")
    else:  # a dotted key at the top, and a top-level key before the first table
        assert s.codex_config_replaced("analytics.enabled = true\n", "analytics", "enabled", "false") == \
            "analytics.enabled = false\n"
        assert s.codex_config_replaced("check_for_update_on_startup = true\n[x]\ncheck_for_update_on_startup = 1\n",
                                       None, "check_for_update_on_startup", "false").startswith(
            "check_for_update_on_startup = false\n[x]\ncheck_for_update_on_startup = 1")


def test_will_build(scenario, tmp_path, monkeypatch):
    monkeypatch.delenv("SANDBOX_AI_NO_AUTO_BUILD", raising=False)
    if scenario == "happy":
        a = s.parse_args(["dsh", "--workspace", str(tmp_path), "--dry-run"])
        assert s.will_build(a, "dsh", a.image)
    elif scenario == "sad":
        a = s.parse_args(["dsh", "--workspace", str(tmp_path)])
        assert not s.will_build(a, "dsh", a.image)  # not a dry run: the start builds it (build_missing_image)
    else:
        a = s.parse_args(["claude", "--workspace", str(tmp_path), "--dry-run", "--image", "example.org/x:1"])
        assert not s.will_build(a, "claude", a.image)  # pulled, never built


def launcher_log_text(tmp_path):
    path = tmp_path / "state" / "sandbox-ai" / "launcher.log"
    return path.read_text() if path.exists() else ""


def test_load_launch_log(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    shared = s.load_launch_log()
    if scenario == "happy":  # one copy per process, the one every module logs through
        assert shared is sys.modules["sandbox_ai_launchlog"] is s.LOG
    elif scenario == "sad":  # the proxy's redaction is handed over: a bearer token never reaches the log
        shared.info("start", "Authorization: Bearer abcdefgh12345678")
        assert "abcdefgh12345678" not in launcher_log_text(tmp_path)
    else:  # loaded again: the same copy
        assert s.load_launch_log() is shared


def test_logged_run(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("SANDBOX_AI_DEBUG", "1")
    if scenario == "happy":
        assert s.logged_run("image", "a check", [sys.executable, "-c", "pass"], check=False).returncode == 0
        assert "image: a check:" in launcher_log_text(tmp_path)
    elif scenario == "sad":
        with pytest.raises(subprocess.CalledProcessError):
            s.logged_run("pod", "create the pod", [sys.executable, "-c", "raise SystemExit(4)"], check=True)
        assert "create the pod" in launcher_log_text(tmp_path) and "exit status 4" in launcher_log_text(tmp_path)
    else:  # the launcher's subprocess.run as replaced at the time of the call (tests replace it)
        monkeypatch.setattr(s.subprocess, "run", lambda argv, **kw: SimpleNamespace(returncode=0, stderr=None))
        assert s.logged_run("image", "faked", ["podman", "image", "exists", "x"]).returncode == 0


def test_start_summary(scenario, tmp_path):
    if scenario == "happy":
        a = s.parse_args(["claude", "--workspace", str(tmp_path)])
        a.run_id, a.start_name = "claude-1234abcd", "brave-otter"
        text = s.start_summary(a)
        assert "agent claude" in text and "image localhost/claude-sandbox:latest" in text and "run claude-1234abcd" in text
    elif scenario == "sad":  # a name with control characters is printable
        a = s.parse_args(["codex", "--workspace", str(tmp_path)])
        a.run_id, a.start_name = "codex-1", "x\x1b[31m"
        assert "\x1b" not in s.start_summary(a)
    else:  # bwrap: no image named; MCP servers and the VPN when there are some
        a = s.parse_args(["opencode", "--backend", "bwrap", "--workspace", str(tmp_path)])
        a.run_id, a.start_name, a.mcp, a.vpn = "opencode-1", "n", ["fetch", "fetch"], "home"
        text = s.start_summary(a)
        assert "image" not in text and "fetch, fetch" not in text and "MCP servers fetch" in text \
            and "VPN home" in text


def test_current_run_name(scenario, tmp_path):
    """The start's name as run.json says it now (`sandbox-ai rename` while it ran), else the name it started with."""
    a = SimpleNamespace(control_dir=str(tmp_path), start_name="brave-otter")
    if scenario == "happy":  # renamed while it ran
        (tmp_path / "run.json").write_text(json.dumps({"run": "claude-1", "name": "calm-heron"}))
        assert s.current_run_name(a) == "calm-heron"
    elif scenario == "sad":  # no run.json, a damaged one, one nested deeper than json reads: the name it started with
        assert s.current_run_name(a) == "brave-otter"
        (tmp_path / "run.json").write_text("{not json")
        assert s.current_run_name(a) == "brave-otter"
        (tmp_path / "run.json").write_text("[" * 200_000)
        assert s.current_run_name(a) == "brave-otter"
    else:  # a name that is no string or empty, a document that is no object, no control folder at all
        for document in ({"name": 7}, {"name": ""}, ["name"]):
            (tmp_path / "run.json").write_text(json.dumps(document))
            assert s.current_run_name(a) == "brave-otter"
        assert s.current_run_name(SimpleNamespace(control_dir=None, start_name="x")) == "x"


def test_browser_requests(scenario, monkeypatch):
    """The browser socket is served for your browser (host_browser) or DSH's web UI in the session browser."""
    if scenario == "happy":
        assert s.browser_requests(s.parse_args(["codex"]))
    elif scenario == "sad":  # nothing to serve: behind Tor no URL goes to your browser, and no DSH web UI
        a = s.parse_args(["codex", "--vpn", "anon"])
        a.vpn_profile = {"name": "anon", "type": "tor"}
        assert not s.browser_requests(a)
    else:  # Tor and no host browser, but DSH's web UI for the session browser
        a = s.parse_args(["dsh", "--vpn", "anon"])
        a.vpn_profile = {"name": "anon", "type": "tor"}
        monkeypatch.setattr(s, "dsh_session_browser", lambda a: True)
        assert s.browser_requests(a)


def test_dsh_session_browser(scenario, monkeypatch):
    """DSH's web UI goes to the session browser only for a DSH web start with a browser the human sees."""
    a = s.parse_args(["dsh", "--browser"])
    a.browser_container = "agent-x-service-browser"
    monkeypatch.setattr(s, "load_browser_module", lambda: types.SimpleNamespace(
        human_sees=lambda a: True, is_tor_browser=lambda a: getattr(a, "browser", None) == "torbrowser"))
    if scenario == "happy":
        assert s.dsh_session_browser(a)
    elif scenario == "sad":  # another agent, or no browser
        b = s.parse_args(["codex", "--browser"])
        b.browser_container = "agent-x-service-browser"
        assert not s.dsh_session_browser(b)
        c = s.parse_args(["dsh"])
        assert not s.dsh_session_browser(c)
    else:  # a headless task has no web UI
        d = s.parse_args(["dsh", "--browser", "--", "headless", "do it"])
        d.browser_container = "agent-x-service-browser"
        assert not s.dsh_session_browser(d)
        e = s.parse_args(["dsh", "--browser", "torbrowser"])  # (Tor Browser reaches nothing of the pod's loopback)
        e.browser_container = "agent-x-service-browser"
        assert not s.dsh_session_browser(e)


def test_session_browser_opener(scenario, monkeypatch):
    if scenario == "happy":
        monkeypatch.setattr(s, "dsh_session_browser", lambda a: False)
        assert s.session_browser_opener(s.parse_args(["dsh"])) is None
    else:
        assert callable(getattr(s, "session_browser_opener"))


def test_dsh_web_port(scenario, monkeypatch):
    """DSH's web UI never takes a port the host forwards into the sandbox or a service's."""
    monkeypatch.setattr(s, "load_dsh_module",
                        lambda: types.SimpleNamespace(web_port=lambda taken: next(p for p in range(3080, 3100)
                                                                                  if p not in taken)))
    if scenario == "happy":
        assert s.dsh_web_port(s.parse_args(["dsh"])) == 3080
    elif scenario == "sad":  # the host's 3080 forwarded: the UI moves
        assert s.dsh_web_port(s.parse_args(["dsh", "--allow-host-port", "3080"])) == 3081
    else:  # a service's port too
        a = s.parse_args(["dsh", "--allow-host-port", "3080"])
        a.services = [{"ports": [3081]}]
        assert s.dsh_web_port(a) == 3082


def test_dsh_web_ui_port(scenario, monkeypatch):
    """The port DSH's web UI listens on in this run (run.json: net allow never relays the host's port there), else
    None: only when the web UI runs - the web profile, or the chat with the session browser."""
    monkeypatch.setattr(s, "dsh_session_browser", lambda a: False)
    if scenario == "happy":
        assert s.dsh_web_ui_port(s.parse_args(["dsh", "--", "web"])) == 3080
        assert s.dsh_web_ui_port(s.parse_args(["dsh", "--allow-host-port", "3080", "--", "web"])) == 3081
        monkeypatch.setattr(s, "dsh_session_browser", lambda a: True)
        assert s.dsh_web_ui_port(s.parse_args(["dsh"])) == 3080  # the chat, its web UI beside it
    elif scenario == "sad":  # no web UI: the chat in the terminal alone, another profile, another agent
        assert s.dsh_web_ui_port(s.parse_args(["dsh"])) is None
        assert s.dsh_web_ui_port(s.parse_args(["dsh", "--", "headless", "x"])) is None
        assert s.dsh_web_ui_port(s.parse_args(["claude"])) is None
    else:  # a probe or a binary of yours: not sandbox-ai's DSH
        a = s.parse_args(["dsh", "--", "web"])
        a.probe = True
        assert s.dsh_web_ui_port(a) is None


def test_start_vpn_images(scenario, monkeypatch):
    """The images of the VPN profiles a start runs: its own and its MCP servers' - {} without, and a profile that
    cannot be read leaves out what it cannot say (the start refuses it where it is used)."""
    vpn = types.SimpleNamespace(image=lambda profile: f"localhost/sandbox-ai-{profile['type']}:latest",
                                load_profile=lambda name: {"name": name, "type": "tor"})
    monkeypatch.setattr(s, "load_vpn_module", lambda: vpn)
    if scenario == "happy":
        a = s.parse_args(["claude", "--vpn", "anon"])
        assert s.start_vpn_images(a) == {"anon": "localhost/sandbox-ai-tor:latest"}
    elif scenario == "sad":
        def broken(name):
            raise ValueError("damaged")
        vpn.load_profile = broken
        assert s.start_vpn_images(s.parse_args(["claude", "--vpn", "anon"])) == {}
    else:
        assert s.start_vpn_images(s.parse_args(["claude"])) == {}


def test_joined_text(scenario):
    if scenario == "happy":
        assert s.joined_text("guard\n", "note") == "guard\n\nnote"
    elif scenario == "sad":
        assert s.joined_text(None, "") is None
    else:
        assert s.joined_text(None, "note\n") == "note\n"


def test_network_note(scenario, monkeypatch):
    monkeypatch.setattr(s, "load_vpn_module", lambda: types.SimpleNamespace(agent_note=lambda a: "through Tor"))
    a = s.parse_args(["codex", "--vpn", "anon"])
    a.vpn_profile = {"name": "anon", "type": "tor"}
    if scenario == "happy":
        assert s.network_note(a) == "through Tor"
    elif scenario == "sad":  # no VPN, no note
        assert s.network_note(s.parse_args(["codex"])) is None
    else:  # a probe runs no agent
        a.probe = True
        assert s.network_note(a) is None


def test_note_files(scenario, monkeypatch):
    monkeypatch.setattr(s, "load_vpn_module",
                        lambda: types.SimpleNamespace(agent_note=lambda a: "through Tor", NOTE_FILE="network.md"))
    if scenario == "happy":  # Claude Code also gets it as its managed instructions
        a = s.parse_args(["claude", "--vpn", "anon"])
        a.vpn_profile = {"name": "anon", "type": "tor"}
        assert s.note_files(a) == {"network.md": "through Tor", "claude-code/CLAUDE.md": "through Tor"}
    elif scenario == "sad":
        assert s.note_files(s.parse_args(["codex"])) == {}
    else:
        a = s.parse_args(["codex", "--vpn", "anon"])
        a.vpn_profile = {"name": "anon", "type": "tor"}
        assert s.note_files(a) == {"network.md": "through Tor"}


# --- a sandbox that outlives its launcher (2026-11-16: claude-e7d6edae ran on without its supervisor) ----------------


class OutlivedPodman:
    """subprocess.run for `podman pod ps --format json` (POD running while RUNNING), `pod kill` (ends it when KILLS)."""

    def __init__(self, pod, running=True, kills=False):
        self.pod, self.running, self.kills, self.calls = pod, running, kills, []

    def __call__(self, cmd, **kwargs):
        args = cmd[1:]
        self.calls.append(args)
        if args[:2] == ["pod", "ps"]:
            listed = [{"Name": self.pod, "Status": "Running", "InfraId": "i", "Labels": {},
                       "Containers": [{"Id": "i", "Status": "running"}, {"Id": "c", "Status": "running"}]}] \
                if self.running else []
            return SimpleNamespace(returncode=0, stdout=json.dumps(listed), stderr="")
        if args[:2] == ["pod", "kill"]:
            self.running = self.running and not self.kills
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        raise AssertionError(args)


def fake_control_socket(directory, answers):
    """A supervisor's control socket in DIRECTORY that answers each request with ANSWERS(request); the requests."""
    seen = []
    server = socket.socket(socket.AF_UNIX)
    s.RUNTIME.bind_long(server, Path(directory) / "control.sock")  # (a long --basetemp: too long a name for bind)
    server.listen(4)

    def serve():
        while True:
            try:
                connection, _ = server.accept()
            except OSError:
                return
            with connection:
                data = b""
                while not data.endswith(b"\n"):
                    chunk = connection.recv(65536)
                    if not chunk:
                        break
                    data += chunk
                seen.append(json.loads(data))
                connection.sendall(json.dumps(answers(seen[-1])).encode() + b"\n")
    threading.Thread(target=serve, daemon=True).start()
    return seen, server


def test_sandbox_outlived(scenario, tmp_path, monkeypatch):
    """Podman could not remove the pod at the end of a run: a pod that runs on gets its network cut through its
    control socket (happy), else is killed - and one that runs on even so keeps its run directory, its record and a
    loud error (sad); a pod that is gone after all leaves nothing to do (edge)."""
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "rt"))
    (tmp_path / "rt").mkdir()
    (tmp_path / "app").mkdir()
    a = s.parse_args(["claude", "--workspace", str(tmp_path / "app")])
    s.validate(a)
    a.run_id, a.start_name = "claude-0e7d6eda", "sandbox-ai-coding"
    pod = "agent-claude-0e7d6eda"
    a.control_dir = s.register_run(a, a.run_id, tmp_path / "session")
    podman = OutlivedPodman(pod, running=scenario != "edge")
    monkeypatch.setattr(subprocess, "run", podman)
    told = []
    monkeypatch.setattr(s, "load_approvals_module", lambda: SimpleNamespace(
        desktop_notification=lambda title, text, alarm=False: told.append((title, text, alarm))))
    if scenario == "happy":
        (a.control_dir / "cut.ready").write_text("")
        seen, server = fake_control_socket(a.control_dir, lambda request: {
            "ok": True, "cut": request["mode"], "cuts": {request["by"]: request["mode"]}})
        try:
            found = s.sandbox_outlived(a, pod, "Error: no space left on device")
        finally:
            server.close()
        assert seen[0]["op"] == "cut" and seen[0]["mode"] == "all" and seen[0]["by"] == s.OUTLIVED_BY
        assert found["cut"] == "all" and not any(call[:2] == ["pod", "kill"] for call in podman.calls)
        end = json.loads((a.control_dir / "supervisor-ended.json").read_text())
        assert end["cut"] == "all" and "no space left on device" in end["why"] and end["run"] == a.run_id
        assert json.loads((a.control_dir / "cut.json").read_text())["mode"] == "all"  # net list shows it cut
        assert told and told[0][2] is True and "its network is cut (kill switch all)" in told[0][1]
    elif scenario == "sad":
        found = s.sandbox_outlived(a, pod, "Error: no space left on device")
        assert ["pod", "kill", pod] in podman.calls and found["cut"] is None and found["cut_error"]
        assert a.sandbox_outlived is found and (a.control_dir / "supervisor-ended.json").exists()
        # (a full disk: the way out is room, not a pod rm that fails the same way - disk-full audit 2027-01-01)
        assert "the disk is full: free space first (sandbox-ai gc --check" in told[0][1]
        assert "podman pod rm --force" not in told[0][1]
        podman.kills = True  # Podman can kill it: it ends, nothing is kept for it
        del a.sandbox_outlived
        assert s.sandbox_outlived(a, pod, "Error: no space left on device") is None
        assert not getattr(a, "sandbox_outlived", None)
    else:
        assert s.sandbox_outlived(a, pod, "Error: odd") is None
        assert podman.calls == [["pod", "ps", "--format", "json"]] and not told
        assert not (a.control_dir / "supervisor-ended.json").exists()


def test_unless_outlived(scenario):
    a, done = SimpleNamespace(), []
    if scenario == "happy":
        s.unless_outlived(a, done.append, 1)
        assert done == [1]
    elif scenario == "sad":  # the sandbox runs on: what is bound into it stays
        a.sandbox_outlived = {"why": "Podman could not remove its pod"}
        assert s.unless_outlived(a, done.append, 1) is None and done == []
    else:
        a.sandbox_outlived = None
        assert s.unless_outlived(a, lambda x: x * 2, 21) == 42


def test_stop_unused_servers(scenario, monkeypatch):
    """The MCP servers a run alone used end with it (mcp.stop_unused; tests/test_mcp_unused_servers.py)."""
    asked = []
    fake = SimpleNamespace(stop_unused=lambda ending=None, reached=(), **k: asked.append((ending, reached)) or
                           [{"instance": "fetch", "why": "x", "stopped": True},
                            {"instance": "kept", "why": "x", "stopped": False}])
    monkeypatch.setattr(s, "load_mcp_module", lambda: fake)
    a = SimpleNamespace(mcp=["fetch", "kept", "fetch"], run_id="claude-1", probe=False, mcp_socket_dir=None,
                        mcp_instances={})
    if scenario == "happy":  # what it reached, and the names that were ended
        assert s.stop_unused_servers(a) == ["fetch"] and asked == [("claude-1", ["fetch", "kept"])]
    elif scenario == "sad":  # a probe, a server's own sandbox, no server: nothing asked
        for change in ({"probe": True}, {"mcp_socket_dir": "x"}, {"mcp": []}):
            assert s.stop_unused_servers(SimpleNamespace(**{**vars(a), **change})) == []
        assert asked == []
    else:  # never an error of the run's end
        monkeypatch.setattr(s, "load_mcp_module", lambda: (_ for _ in ()).throw(OSError("no")))
        assert s.stop_unused_servers(a) == []


def test_keep_ended_answers(scenario, tmp_path, monkeypatch):
    kept = []
    fake = SimpleNamespace(keep_ended=kept.append)
    monkeypatch.setattr(s, "load_approvals_module", lambda: fake)
    directory = tmp_path / "run"
    if scenario == "happy":  # a run with an approvals folder: what it asked and what was answered is written down
        (directory / "approvals").mkdir(parents=True)
        s.keep_ended_answers(SimpleNamespace(control_dir=directory))
        assert kept == [directory]
    elif scenario == "sad":  # a failing write never stops the run's end
        (directory / "approvals").mkdir(parents=True)
        monkeypatch.setattr(s, "load_approvals_module", lambda: (_ for _ in ()).throw(OSError("disk full")))
        assert s.keep_ended_answers(SimpleNamespace(control_dir=directory)) is None
    else:  # no control directory, or one without questions: nothing is read
        s.keep_ended_answers(SimpleNamespace(control_dir=None))
        s.keep_ended_answers(SimpleNamespace())
        directory.mkdir()
        s.keep_ended_answers(SimpleNamespace(control_dir=directory))
        assert kept == []


def test_remove_tree(scenario, tmp_path):
    top = tmp_path / "agent-sandbox-x"
    (top / "kits" / "ro").mkdir(parents=True)
    (top / "kits" / "ro" / "f").write_text("x")
    if scenario == "happy":
        s.remove_tree(top)
        assert not top.exists()
    elif scenario == "sad":  # read-only folders (a kit's, the agent's own): removed as TemporaryDirectory does
        (top / "kits" / "ro").chmod(0o500)
        (top / "kits").chmod(0o500)
        s.remove_tree(top)
        assert not top.exists()
    else:  # gone already, or a link: never an error of the run's end, never a mode changed outside
        mode = tmp_path.stat().st_mode
        s.remove_tree(tmp_path / "never")
        (tmp_path / "link").symlink_to(top)
        s.remove_tree(tmp_path / "link")
        assert top.is_dir() and tmp_path.stat().st_mode == mode


def lock_holder(path):
    """Another process holding PATH's lock as a launcher does; stopped by the caller."""
    code = ("import fcntl, os, sys, time\nfd = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT, 0o600)\n"
            "fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)\nprint('held', flush=True)\ntime.sleep(600)\n")
    child = subprocess.Popen([sys.executable, "-I", "-c", code, str(path)], stdout=subprocess.PIPE, text=True)
    assert child.stdout.readline().strip() == "held"
    return child


def test_launcher_gone(scenario, tmp_path):
    if scenario == "happy":  # the launcher holds its lock: not gone
        child = lock_holder(tmp_path / s.RUNTIME.SUPERVISOR_LOCK)
        try:
            assert s.RUNTIME.launcher_gone(tmp_path) is None
        finally:
            child.kill()
            child.wait()
        assert "has ended" in s.RUNTIME.launcher_gone(tmp_path)  # the kernel let go of it
    elif scenario == "sad":  # the run's directory went (the cleanup of 0.1.93)
        assert "run directory on the host was removed" in s.RUNTIME.launcher_gone(tmp_path / "gone")
    else:  # a lock file that is a link: never followed, nothing known
        (tmp_path / "elsewhere").write_text("")
        (tmp_path / s.RUNTIME.SUPERVISOR_LOCK).symlink_to(tmp_path / "elsewhere")
        assert s.RUNTIME.launcher_gone(tmp_path) is None


def test_watch_launcher(scenario, tmp_path):
    class Network:
        def __init__(self, refuse=False):
            self.cuts, self.refuse = [], refuse

        def set_cut(self, mode, by="self", clear=False):
            if self.refuse:
                raise ValueError("this sandbox has no kill switch")
            self.cuts.append((mode, by))
            return {"cut": mode, "cuts": {by: mode}}
    ended, stop = [], threading.Event()
    if scenario == "happy":
        network = Network()
        why = s.RUNTIME.watch_launcher(network, stop, end=ended.append, directory=tmp_path, interval=0.01,
                                       gone=lambda directory: "its launcher has ended")
        assert why == "its launcher has ended" and network.cuts == [("all", "supervisor-gone")] and not ended
        assert json.loads((tmp_path / "supervisor-ended.json").read_text())["cut"] == "all"
    elif scenario == "sad":  # no kill switch: the run ends, never uncut
        why = s.RUNTIME.watch_launcher(Network(refuse=True), stop, end=ended.append, directory=tmp_path,
                                       interval=0.01, gone=lambda directory: "gone")
        assert why == "gone" and ended and "the run ends" in ended[0]
        assert json.loads((tmp_path / "supervisor-ended.json").read_text())["cut_error"]
    else:  # stopped (the run ended first): nothing is cut
        stop.set()
        network = Network()
        assert s.RUNTIME.watch_launcher(network, stop, directory=tmp_path, interval=0.01,
                                        gone=lambda directory: "gone") is None and network.cuts == []


def test_hold_supervisor_lock(scenario, tmp_path, monkeypatch):
    if scenario == "happy":
        fd = s.hold_supervisor_lock(tmp_path)
        try:
            assert s.RUNTIME.launcher_gone(tmp_path) is None
            assert os.get_inheritable(fd) is False  # no child of the launcher holds it
        finally:
            os.close(fd)
        assert s.RUNTIME.launcher_gone(tmp_path) is not None
    elif scenario == "sad":  # a file system that refuses locks: said, no watch
        def refuse(fd, operation):
            raise OSError(errno.ENOLCK, "No locks available")
        monkeypatch.setattr(s.fcntl, "flock", refuse)
        assert s.hold_supervisor_lock(tmp_path) is None
    else:  # held already (another launcher of that directory): no second holder
        child = lock_holder(tmp_path / s.RUNTIME.SUPERVISOR_LOCK)
        try:
            assert s.hold_supervisor_lock(tmp_path) is None
        finally:
            child.kill()
            child.wait()


def test_release_supervisor_lock(scenario, tmp_path):
    """The run's lock is let go of and its descriptor closed (review 3: a launcher that goes on held one per run)."""
    a = s.parse_args(["claude"])
    if scenario == "happy":
        a.supervisor_lock = s.hold_supervisor_lock(tmp_path)
        fd = a.supervisor_lock
        s.release_supervisor_lock(a)
        assert a.supervisor_lock is None and s.RUNTIME.launcher_gone(tmp_path) is not None
        with pytest.raises(OSError):
            os.fstat(fd)
    elif scenario == "sad":  # none was taken (a file system without locks): nothing to do
        a.supervisor_lock = None
        s.release_supervisor_lock(a)
        assert a.supervisor_lock is None
    else:  # closed already (released twice): no error, nothing else closed
        a.supervisor_lock = s.hold_supervisor_lock(tmp_path)
        s.release_supervisor_lock(a)
        s.release_supervisor_lock(a)
        assert a.supervisor_lock is None


def test_launcher_watched(scenario, monkeypatch):
    a = s.parse_args(["claude"])
    a.supervisor_lock = 7
    monkeypatch.setattr(s.sys, "platform", "linux")
    if scenario == "happy":
        assert s.launcher_watched(a) is True
    elif scenario == "sad":  # no lock taken, or a remote engine / macOS: no watch
        a.supervisor_lock = None
        assert s.launcher_watched(a) is False
        b = s.parse_args(["claude", "--podman-url", "unix:///x.sock"])
        b.supervisor_lock = 7
        assert s.launcher_watched(b) is False
        monkeypatch.setattr(s.sys, "platform", "darwin")
        a.supervisor_lock = 7
        assert s.launcher_watched(a) is False
    else:  # Bubblewrap ends with its launcher; a probe runs no agent
        assert s.launcher_watched(s.parse_args(["claude", "--backend", "bwrap"])) is False
        a.probe = True
        assert s.launcher_watched(a) is False


def test_log_write_failed(scenario, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(s.RUNTIME, "LOG_WRITE_FAILED", {})
    monkeypatch.setattr(s.RUNTIME, "CONTROL_DIR", tmp_path)
    monkeypatch.setattr(s.RUNTIME, "LOG_DIR", tmp_path)
    if scenario == "happy":  # a full file system: said once, named (its type, free bytes and inodes), a safeguard
        s.RUNTIME.log_write_failed("dns.jsonl", OSError(errno.ENOSPC, "No space left on device"))
        s.RUNTIME.log_write_failed("dns.jsonl", OSError(errno.ENOSPC, "No space left on device"))
        err = capsys.readouterr().err
        assert err.count("cannot be written") == 1 and f"the file system of {tmp_path}" in err and "inodes" in err
        assert "free space on the host" not in err  # (the host's disk is not assumed: a tmpfs, a quota, inodes)
        assert "inodes" in json.loads((tmp_path / "safeguard-events.jsonl").read_text())["why"]
    elif scenario == "sad":  # another error: said without the file system
        s.RUNTIME.log_write_failed("files.jsonl", OSError(errno.EIO, "Input/output error"))
        err = capsys.readouterr().err
        assert "Input/output error" in err and "the file system of" not in err
    else:  # nowhere to say it (no control directory, a closed stderr): never raises
        monkeypatch.setattr(s.RUNTIME, "CONTROL_DIR", tmp_path / "gone")
        monkeypatch.setattr(sys, "stderr", None)
        s.RUNTIME.log_write_failed("files.jsonl", OSError())
        assert "files.jsonl" in s.RUNTIME.LOG_WRITE_FAILED


def test_mount_of(scenario, tmp_path):
    info = tmp_path / "mountinfo"
    info.write_text("22 1 0:21 / / rw - ext4 /dev/sda1 rw\n"
                    "30 22 0:40 / /run/user/1000 rw,nosuid - tmpfs tmpfs rw,size=1638400k\n"
                    "31 22 0:41 / /with\\040space rw - btrfs /dev/sdb rw\n")
    if scenario == "happy":  # the longest mount point that holds the path
        assert s.RUNTIME.mount_of("/run/user/1000/containers", info) == ("/run/user/1000", "tmpfs")
        assert s.RUNTIME.mount_of("/home/u", info) == ("/", "ext4")
    elif scenario == "sad":  # nothing to read: not known
        assert s.RUNTIME.mount_of("/x", tmp_path / "none") == (None, None)
    else:  # an escaped mount point (\040: a space); a line of another shape is passed over
        info.write_text(info.read_text() + "garbage\n")
        assert s.RUNTIME.mount_of("/with space/a", info) == ("/with space", "btrfs")


def test_filesystem_text(scenario, tmp_path, monkeypatch):
    if scenario == "happy":  # where, what type, free bytes and inodes
        monkeypatch.setattr(s.RUNTIME, "mount_of", lambda path: ("/run/user/1000", "tmpfs"))
        text = s.RUNTIME.filesystem_text(tmp_path)
        assert text.startswith(f"the file system of {tmp_path} (tmpfs at /run/user/1000): ") and "inodes free" in text
        assert "a tmpfs holds it in memory" in text
    elif scenario == "sad":  # cannot be read
        assert s.RUNTIME.filesystem_text(tmp_path / "missing") == ""
    else:  # inodes used up: said so
        real = os.statvfs

        def no_inodes(path):
            got = real(path)
            return os.statvfs_result((got.f_bsize, got.f_frsize, got.f_blocks, got.f_bfree, got.f_bavail, 1000, 0, 0,
                                      got.f_flag, got.f_namemax))
        monkeypatch.setattr(s.RUNTIME.os, "statvfs", no_inodes)
        assert "no inodes left" in s.RUNTIME.filesystem_text(tmp_path)


def test_tls_failure_text(scenario):
    if scenario == "happy":  # the verification's own reason
        assert s.tls_failure_text("tls-upstream-failed", "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: "
                                  "unable to get local issuer certificate (_ssl.c:1006)") == \
            "the server certificate is not trusted: unable to get local issuer certificate"
        assert s.tls_failure_text("tls-refused", None) == "the program rejected the session CA"
    elif scenario == "sad":  # no certificate was looked at: not called untrusted
        text = s.tls_failure_text("tls-upstream-failed", "[Errno 104] Connection reset by peer")
        assert "not trusted" not in text and "Connection reset by peer" in text
    else:  # an older record without its error
        assert s.tls_failure_text("tls-upstream-failed", None) == "the server certificate is not trusted"

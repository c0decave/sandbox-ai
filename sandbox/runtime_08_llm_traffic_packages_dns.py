# Part 8 of 15 of sandbox/runtime.py: not a module. runtime.py runs it in its own namespace (run_part),
# after the part before it and before the part after it, so that the names are the ones of runtime.py.
# --- the LLM traffic log: what an agent and its model exchange --------------------------------------------------------
#
# llm-traffic-TIME-RUN.jsonl beside the connection log, one record per model request: the request as it went upstream
# (after the relay's changes, which the record lists), the answer put together from its stream, status, times and
# sizes. "llm" (the default): the requests to the --llm endpoint; "all": also every other model API request the proxy
# opens (the agent's cloud provider, after TLS inspection); "off": none. The proxy, which runs as its own user and
# cannot write the log directory, hands each record over a pipe to the supervisor (LlmTrafficFile), which writes the
# file (0600) and rotates it. Nothing of a request's headers is kept; credentials are redacted like the connection
# log's; a record over its limit is shortened (long strings cut, then the oldest messages) and says "truncated".

LLM_TRAFFIC_MODES = ("off", "llm", "all")
LLM_TRAFFIC_RECORD = 4 << 20            # bytes of one record by default (--llm-traffic-limit)
LLM_TRAFFIC_RECORD_RANGE = (64 << 10, 64 << 20)
LLM_TRAFFIC_PART = 64 << 20             # the file is rotated at this size
LLM_TRAFFIC_PARTS = 4                   # rotated parts kept per run (NAME.1 the newest of them); older ones go
LLM_TRAFFIC_QUEUE = 8                   # records waiting for the proxy's writer thread; more are counted as lost
LLM_TRAFFIC_QUEUE_BYTES = 96 << 20      # and the request bodies they hold together (one alone is always taken)
LLM_TRAFFIC_ENV = "SANDBOX_AI_TRAFFIC_FD"  # the pipe's end the proxy writes to
LLM_TRAFFIC_CALLS = 256                 # tool calls of one answer kept
LLM_CONVERSATION_KEYS = ("messages", "input", "prompt", "system", "instructions", "tools")


def llm_usage_merge(usage, value):
    """Add the token counters of a usage object VALUE to USAGE (the largest value of each wins: streams repeat them;
    the details' cached and reasoning tokens flattened); USAGE."""
    if not isinstance(value, dict):
        return usage
    for key in USAGE_KEYS:
        number = value.get(key)
        if isinstance(number, int) and not isinstance(number, bool) and number >= 0:
            usage[key] = max(usage.get(key, 0), number)
    for detail in ("input_tokens_details", "output_tokens_details", "prompt_tokens_details",
                   "completion_tokens_details"):
        if isinstance(value.get(detail), dict):
            llm_usage_merge(usage, value[detail])
    return usage


class LlmAnswer:
    """A model API's answer put together from its body as it comes - server-sent events or one JSON document (gzip or
    deflate undone; NDJSON too): text, reasoning, tool calls with their arguments, finish reason, usage, model, id.
    API: "chat", "completions", "responses" or "messages". Each text is kept up to LIMIT characters (then
    "truncated"); a body that is no answer is kept as its text (an error page)."""

    def __init__(self, api, limit=LLM_TRAFFIC_RECORD, encoding=None):
        encoding = (encoding or "identity").strip().lower()
        self.api, self.limit = api, limit
        self.inflate = zlib.decompressobj(47) if encoding in ("gzip", "x-gzip", "deflate") else None
        self.unreadable = None if encoding in ("identity", "gzip", "x-gzip", "deflate") else f"compressed ({encoding})"
        self.pending, self.body, self.sse, self.events, self.received = b"", b"", None, 0, 0
        self.start = b""  # the first bytes, as they are: what a body that holds no event was (an error page)
        self.parts, self.sizes = {"text": [], "reasoning": []}, {"text": 0, "reasoning": 0}
        self.calls, self.finish_reason, self.usage = {}, None, {}
        self.model, self.ident, self.error, self.truncated = None, None, None, False

    # -- reading --

    def feed(self, payload):
        """Read PAYLOAD (the next bytes of the body as they came over the wire)."""
        if self.unreadable or not payload:
            return
        if self.inflate is not None:
            try:
                payload = self.inflate.decompress(payload, 4 * self.limit + 65536)
            except zlib.error:
                self.unreadable = "damaged compression"
                return
        self.received += len(payload)
        if len(self.start) < 65536:
            self.start += payload[:65536 - len(self.start)]
        if self.sse is None:
            start = (self.pending + payload).lstrip()
            if not start:
                self.pending += payload
                return
            self.sse = not start.startswith((b"{", b"["))
            payload, self.pending = self.pending + payload, b""
        if not self.sse:
            if len(self.body) < self.limit:
                self.body += payload[:self.limit - len(self.body)]
            if self.received > self.limit:
                self.truncated = True
            return
        self.pending += payload
        if b"\n" not in payload and len(self.pending) > self.limit:  # one line larger than a record: skipped
            self.pending, self.truncated = b"", True
            return
        *lines, self.pending = self.pending.split(b"\n")
        for line in lines:
            self.line(line)

    def line(self, line):
        line = line.strip()
        if line.startswith(b"data:"):
            line = line[5:].strip()
        if not line.startswith(b"{"):
            return
        try:
            event = json.loads(line)
        except (ValueError, RecursionError):
            return
        if isinstance(event, dict):
            self.events += 1
            self.checked_event(event)

    def checked_event(self, event):
        """EVENT read (event); one of another shape (a server's bug: a number where a list belongs) is skipped, as
        an event that is no JSON is - the record never ends the answer it reads beside the agent."""
        try:
            self.event(event)
        except (TypeError, ValueError, AttributeError, KeyError, IndexError):
            pass

    def add(self, kind, text):
        if not isinstance(text, str) or not text:
            return
        room = self.limit - self.sizes[kind]
        if room <= 0:
            self.truncated = True
            return
        if len(text) > room:
            text, self.truncated = text[:room], True
        self.parts[kind].append(text)
        self.sizes[kind] += len(text)

    def call(self, key, ident=None, name=None, arguments=None, replace=False):
        """The tool call KEY (its place in the answer): its id and name set where given, ARGUMENTS appended (or put in
        place of what came before with REPLACE)."""
        slot = self.calls.get(key)
        if slot is None:
            if len(self.calls) >= LLM_TRAFFIC_CALLS:
                self.truncated = True
                return
            slot = self.calls[key] = {"id": None, "name": None, "arguments": ""}
        if isinstance(ident, str) and ident:
            slot["id"] = ident[:200]
        if isinstance(name, str) and name:
            slot["name"] = name[:200]
        if arguments is not None and not isinstance(arguments, str):
            arguments = json.dumps(arguments, ensure_ascii=False)
        if isinstance(arguments, str):
            if replace:
                slot["arguments"] = ""
            room = self.limit - len(slot["arguments"])
            if len(arguments) > room:
                arguments, self.truncated = arguments[:max(0, room)], True
            slot["arguments"] += arguments

    def meta(self, value):
        if not isinstance(value, dict):
            return
        if isinstance(value.get("model"), str) and not self.model:
            self.model = value["model"][:200]
        if isinstance(value.get("id"), str) and not self.ident:
            self.ident = value["id"][:200]
        if isinstance(value.get("usage"), dict):
            llm_usage_merge(self.usage, value["usage"])
        if value.get("error") and self.error is None:
            error = value["error"]
            self.error = error if isinstance(error, dict) else {"message": str(error)[:4000]}

    def event(self, event):
        """One event of a stream, or the whole answer of one that was not streamed."""
        self.meta(event)
        if self.api in ("chat", "completions") or "choices" in event:
            self.chat(event)
        elif self.api == "messages":
            self.messages(event)
        else:
            self.responses(event)

    @staticmethod
    def content(value):
        """The text of a content field: a string, or a list of parts with text."""
        if isinstance(value, str):
            return value
        if isinstance(value, list):
            return "".join(part["text"] if isinstance(part, dict) and isinstance(part.get("text"), str)
                           else part if isinstance(part, str) else "" for part in value)
        return ""

    def chat(self, event):
        for position, choice in enumerate(event.get("choices") or []):
            if not isinstance(choice, dict):
                continue
            index = choice.get("index", position)
            delta = choice.get("delta") if isinstance(choice.get("delta"), dict) else \
                choice.get("message") if isinstance(choice.get("message"), dict) else {}
            self.add("text", self.content(delta.get("content")))
            if isinstance(choice.get("text"), str):  # the completions API
                self.add("text", choice["text"])
            for key in ("reasoning_content", "reasoning", "thinking"):
                if isinstance(delta.get(key), str):
                    self.add("reasoning", delta[key])
            if isinstance(delta.get("refusal"), str):
                self.add("text", delta["refusal"])
            for number, call in enumerate(delta.get("tool_calls") or []):
                if not isinstance(call, dict):
                    continue
                function = call.get("function") if isinstance(call.get("function"), dict) else {}
                self.call((index, call.get("index", number)), call.get("id"), function.get("name"),
                          function.get("arguments"))
            if isinstance(delta.get("function_call"), dict):  # the older single function call
                self.call((index, "function"), None, delta["function_call"].get("name"),
                          delta["function_call"].get("arguments"))
            if choice.get("finish_reason"):
                self.finish_reason = str(choice["finish_reason"])[:100]

    def messages(self, event):
        kind = event.get("type")
        if kind == "message_start" and isinstance(event.get("message"), dict):
            self.meta(event["message"])
        elif kind == "message" or (kind is None and isinstance(event.get("content"), list)):  # not streamed
            for index, block in enumerate(event.get("content") or []):
                self.block(index, block)
            if event.get("stop_reason"):
                self.finish_reason = str(event["stop_reason"])[:100]
        elif kind == "content_block_start":
            self.block(event.get("index", 0), event.get("content_block"))
        elif kind == "content_block_delta" and isinstance(event.get("delta"), dict):
            delta = event["delta"]
            if isinstance(delta.get("text"), str):
                self.add("text", delta["text"])
            elif isinstance(delta.get("thinking"), str):
                self.add("reasoning", delta["thinking"])
            elif isinstance(delta.get("partial_json"), str):
                self.call(event.get("index", 0), arguments=delta["partial_json"])
        elif kind == "message_delta":
            delta = event.get("delta") if isinstance(event.get("delta"), dict) else {}
            if delta.get("stop_reason"):
                self.finish_reason = str(delta["stop_reason"])[:100]

    def block(self, index, block):
        if not isinstance(block, dict):
            return
        kind = block.get("type")
        if kind == "text":
            self.add("text", block.get("text"))
        elif kind == "thinking":
            self.add("reasoning", block.get("thinking"))
        elif kind == "redacted_thinking":
            self.add("reasoning", "[redacted thinking]")
        elif kind in ("tool_use", "server_tool_use"):
            given = block.get("input")
            self.call(index, block.get("id"), block.get("name"), given if isinstance(given, dict) and given else "")

    def responses(self, event):
        kind = str(event.get("type") or "")
        if kind in ("response.created", "response.in_progress") and isinstance(event.get("response"), dict):
            self.meta(event["response"])
        elif kind in ("response.output_text.delta", "response.refusal.delta"):
            self.add("text", event.get("delta"))
        elif kind in ("response.reasoning_summary_text.delta", "response.reasoning_text.delta"):
            self.add("reasoning", event.get("delta"))
        elif kind == "response.output_item.added" and isinstance(event.get("item"), dict):
            item = event["item"]
            if item.get("type") in ("function_call", "custom_tool_call"):
                self.call(item.get("id") or event.get("output_index"), item.get("call_id"), item.get("name"),
                          item.get("arguments", item.get("input")) or "")
        elif kind in ("response.function_call_arguments.delta", "response.custom_tool_call_input.delta"):
            self.call(event.get("item_id") or event.get("output_index"), arguments=event.get("delta"))
        elif kind in ("response.function_call_arguments.done", "response.custom_tool_call_input.done"):
            self.call(event.get("item_id") or event.get("output_index"),
                      arguments=event.get("arguments", event.get("input")), replace=True)
        elif kind in ("response.completed", "response.incomplete", "response.failed", "response.done") and \
                isinstance(event.get("response"), dict):
            self.whole_response(event["response"])
        elif kind == "error":
            self.error = {key: event.get(key) for key in ("code", "message", "param") if event.get(key)} or \
                {"message": "error"}
        elif event.get("object") == "response" or isinstance(event.get("output"), list):  # not streamed
            self.whole_response(event)

    def whole_response(self, response):
        """A Responses API answer as a whole (the stream's last event carries it): what it holds wins over the
        deltas read before (the same again, put together by the server)."""
        self.meta(response)
        details = response.get("incomplete_details") if isinstance(response.get("incomplete_details"), dict) else {}
        if response.get("status") or details.get("reason"):
            self.finish_reason = str(details.get("reason") or response.get("status"))[:100]
        output = response.get("output")
        if not isinstance(output, list) or not output:
            return
        self.parts, self.sizes, self.calls = {"text": [], "reasoning": []}, {"text": 0, "reasoning": 0}, {}
        for index, item in enumerate(output):
            if not isinstance(item, dict):
                continue
            kind = item.get("type")
            if kind == "message":
                for part in item.get("content") or []:
                    if isinstance(part, dict):
                        self.add("text", part.get("refusal") if part.get("type") == "refusal" else part.get("text"))
            elif kind == "reasoning":
                for part in [*(item.get("summary") or []), *(item.get("content") or [])]:
                    if isinstance(part, dict):
                        self.add("reasoning", part.get("text"))
            elif kind in ("function_call", "custom_tool_call"):
                self.call(item.get("id") or index, item.get("call_id"), item.get("name"),
                          item.get("arguments", item.get("input")) or "", replace=True)
            elif isinstance(kind, str) and kind.endswith("_call"):  # the server's own tools (web search ...)
                self.call(item.get("id") or index, item.get("id"), kind,
                          item.get("action") if isinstance(item.get("action"), dict) else "", replace=True)

    # -- the result --

    def result(self):
        """{"text", "reasoning", "tool_calls" [{"id", "name", "arguments"}], "finish_reason", "usage", "model", "id",
        "streamed", "events", "error", "unreadable", "truncated"}: the keys with something to say ("streamed"
        always)."""
        if self.pending.strip():
            self.line(self.pending)
            self.pending = b""
        if self.sse is False and self.body:
            try:
                whole = json.loads(self.body)
            except (ValueError, RecursionError):
                for line in self.body.split(b"\n"):  # NDJSON (one event per line), or no JSON at all
                    self.line(line)
            else:
                if isinstance(whole, dict):
                    self.events += 1
                    self.checked_event(whole)
            self.body = b""
        if not self.events and self.start.strip():
            self.error = self.error or {"body": self.start.decode("utf-8", "replace")}
        found = {"text": "".join(self.parts["text"]), "reasoning": "".join(self.parts["reasoning"]),
                 "tool_calls": [dict(call) for call in self.calls.values() if call["name"] or call["arguments"]],
                 "finish_reason": self.finish_reason, "usage": dict(self.usage), "model": self.model,
                 "id": self.ident, "events": self.events, "error": self.error, "unreadable": self.unreadable,
                 "truncated": self.truncated}
        return {"streamed": bool(self.sse),
                **{key: value for key, value in found.items() if value not in (None, "", [], {}, False, 0)}}


def llm_snapshot(document):
    """What the relay may change in a request DOCUMENT, before it does: every field but the conversation's (a copy:
    llm_apply_params changes "extra_params" in place), and how many tools it had (None: no list of tools)."""
    small = {key: value for key, value in document.items() if key not in LLM_CONVERSATION_KEYS}
    try:
        small = json.loads(json.dumps(small, default=str))
    except (ValueError, RecursionError):
        small = {}
    return {"fields": small, "tools": len(document["tools"]) if isinstance(document.get("tools"), list) else None}


def llm_changes(before, document, done):
    """[change] the relay made to a request: each field it set or changed ({"field", "from", "to", "why"}; no "from"
    when the agent had not set it; WHY "parameter" - the endpoint's or the start's -, "boost" after a cut answer,
    "loop guard"), the tools it took away, each of the loop guard's notes ({"field": "messages", "note", "where",
    "message"}; they keep their places, so a request lists those of the steps before it again), an agent's
    namespace tools offered as plain functions and its approval parameters not offered (llm_flat_tools,
    llm_plain_tools; WHY "local server").
    BEFORE: llm_snapshot of the document as the agent sent it; DONE: what llm_request returned."""
    if not isinstance(before, dict) or not isinstance(document, dict):
        return []
    fields, changes, missing = before.get("fields") or {}, [], object()
    boosted = set((done or {}).get("boost") or ())
    for key in sorted(set(fields) | {k for k in document if k not in LLM_CONVERSATION_KEYS}, key=str):
        old, new = fields.get(key, missing), document.get(key, missing)
        if key == "extra_params" and isinstance(new, dict) and (old is missing or isinstance(old, dict)):
            inner = {} if old is missing else old
            for name in sorted(set(inner) | set(new), key=str):
                if inner.get(name, missing) != new.get(name, missing):
                    change = {"field": f"extra_params.{name}", "why": "boost" if name in boosted else "parameter"}
                    if name in inner:
                        change["from"] = inner[name]
                    if name in new:
                        change["to"] = new[name]
                    changes.append(change)
            continue
        if old == new:
            continue
        change = {"field": key, "why": "loop guard" if key == "tool_choice" else "boost" if key in boosted
                  else "parameter"}
        if old is not missing:
            change["from"] = old
        if new is not missing:
            change["to"] = new
        changes.append(change)
    if before.get("tools") is not None and not isinstance(document.get("tools"), list):
        changes.append({"field": "tools", "from": f"{before['tools']} tools", "why": "loop guard",
                        "note": "taken away for this answer"})
    tools = (done or {}).get("tools")
    if isinstance(tools, dict) and tools.get("namespaces"):
        changes.append({"field": "tools", "from": f"{tools['namespaces']} namespace tools", "why": "local server",
                        "note": f"offered as {len(tools.get('names') or {})} plain functions NAMESPACE"
                                f"{LLM_NAMESPACE_JOIN}TOOL (the model's calls are named back in the answer)"})
    if isinstance(tools, dict) and tools.get("plain"):
        changes.append({"field": "tools", "from": ", ".join(LLM_APPROVAL_PARAMETERS), "why": "local server",
                        "note": "not offered as parameters of " + ", ".join(str(name) for name in tools["plain"][:8])
                                + " (Codex refuses a call that fills them; taken out of the model's calls too)"})
    if isinstance(tools, dict) and tools.get("resources"):
        changes.append({"field": "tools", "why": "local server",
                        "note": "the description of " + ", ".join(str(name) for name in tools["resources"][:8])
                                + " says that an MCP server's tools are functions of their own (not resources)"})
    if isinstance(tools, dict) and tools.get("schemas"):
        changes.append({"field": "tools", "why": "local server",
                        "note": "the parameters of " + ", ".join(str(name) for name in tools["schemas"][:8])
                                + " got an empty \"required\"/\"properties\" (the same schema; a chat template "
                                  "that reads them fails without)"})
    if isinstance(tools, dict) and tools.get("notice"):
        changes.append({"field": "messages", "why": "local server",
                        "note": "the agent's notice of the MCP servers names the functions of "
                                + ", ".join(str(name) for name in tools["notice"][:8])
                                + " (call them directly, not inside execute)"})
    if (done or {}).get("folded"):
        changes.append({"field": "messages", "why": "local server",
                        "note": f"{done['folded']} text(s) of the agent between two tool steps put into the tool "
                                "result before them (the chat template keeps the earlier reasoning: the prompt cache "
                                "holds)"})
    for note in llm_notes((done or {}).get("notes")):
        if note.get("text"):
            changes.append({"field": "messages", "why": "loop guard", "note": note["text"],
                            "where": "a new message" if note.get("appended") else "the result of a tool call",
                            **({"message": note["message"]} if isinstance(note.get("message"), int) else {})})
    return changes


def llm_notes(notes):
    """[note] of what llm_request returned as its "notes" (each {"text", "holder"} or {"text", "appended"}): a list
    of them, one alone, or none."""
    return [note for note in (notes if isinstance(notes, list) else [notes]) if isinstance(note, dict)]


def llm_items(document, api):
    """(system, [items]) of a request DOCUMENT: Anthropic's "system" or the Responses API's "instructions", and the
    messages (chat, messages), input items (responses; a string as one) or prompts (completions)."""
    if not isinstance(document, dict):
        return None, []
    if api == "responses":
        items = document.get("input")
        return document.get("instructions"), [items] if isinstance(items, str) else \
            items if isinstance(items, list) else []
    if api == "completions":
        prompt = document.get("prompt")
        return None, prompt if isinstance(prompt, list) else [prompt] if prompt is not None else []
    messages = document.get("messages")
    return document.get("system"), messages if isinstance(messages, list) else []


def llm_digest(value):
    """A short digest of VALUE (key order and spacing do not count)."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)
                          .encode("utf-8", "replace")).hexdigest()[:12]


def llm_digests(document, api, notes=None):
    """[digest]: the system part's, then each message's, as the agent sent them (the loop guard's NOTES - llm_notes -
    taken out again, a message it added left out): a later request of the same conversation begins with the same
    ones, so that what is new in it can be told (sandbox-ai llm traffic)."""
    system, items = llm_items(document, api)
    notes, restore = llm_notes(notes), []
    if any(note.get("appended") for note in notes) and items:
        items = items[:-1]
    for note in reversed(notes):  # the last one added first: two notes may share a result
        if not note.get("holder"):
            continue
        container, key = note["holder"]
        value, text = container.get(key), str(note.get("text"))
        if isinstance(value, str) and value.endswith("\n\n" + text):
            restore.append((container, key, value))
            container[key] = value[:-len(text) - 2]
        elif isinstance(value, list) and value and (value[-1] == text or (
                isinstance(value[-1], dict) and value[-1].get("text") == text)):
            restore.append((container, key, value))
            container[key] = value[:-1]
    try:
        return [llm_digest(system if system is not None else "")] + [llm_digest(item) for item in items]
    finally:
        for container, key, value in reversed(restore):
            container[key] = value


def llm_note_message(document, api, holder):
    """The index of the message (input item) of DOCUMENT that holds HOLDER (where the loop guard's note went), or
    None."""
    if not holder:
        return None
    container = holder[0]
    for index, item in enumerate(llm_items(document, api)[1]):
        if item is container or (isinstance(item, dict) and isinstance(item.get("content"), list) and
                                 any(part is container for part in item["content"])):
            return index
    return None


def llm_cut_strings(value, cap, depth=0):
    """VALUE with every string longer than CAP cut (how much, said at its end)."""
    if isinstance(value, str):
        return value if len(value) <= cap else value[:cap] + f"…[sandbox-ai: {len(value) - cap} characters cut]"
    if depth > 64:
        return "[sandbox-ai: nested too deep]"
    if isinstance(value, dict):
        return {key: llm_cut_strings(item, cap, depth + 1) for key, item in value.items()}
    if isinstance(value, list):
        return [llm_cut_strings(item, cap, depth + 1) for item in value]
    return value


def compact_json(value, depth=4):
    """json.dumps(VALUE, ensure_ascii=False, separators=(",", ":"), default=str), its objects and arrays down to DEPTH
    levels put together from one dumps() per member: the same text, without one call that holds the GIL for all of
    it (a record of the LLM traffic log, 3 MB, took 35 ms in one; the proxy's connections waited meanwhile)."""
    if depth and isinstance(value, dict) and all(isinstance(key, str) for key in value):
        return "{" + ",".join(json.dumps(key, ensure_ascii=False) + ":" + compact_json(item, depth - 1)
                              for key, item in value.items()) + "}"
    if depth and isinstance(value, (list, tuple)):
        return "[" + ",".join(compact_json(item, depth - 1) for item in value) + "]"
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)


def llm_traffic_line(record, limit):
    """(line, truncated): RECORD as one JSON line (bytes, no newline) of at most LIMIT bytes. Too long: its long
    strings cut (64 KiB, then shorter), then the oldest messages of the request left out (the first kept: an
    instruction), at last the request itself; "truncated" then says how (a list, also when the answer was cut)."""
    def dump(value):
        return compact_json(value).encode("utf-8", "replace")
    how = list(record.get("truncated")) if isinstance(record.get("truncated"), list) else \
        ["answer"] if record.get("truncated") else []
    try:
        line = dump(record)
    except (ValueError, RecursionError):
        line, record = None, {**record, "request": {"omitted": "not serialisable"}}
        how.append("request")
    if line is not None and len(line) <= limit:
        return (line, False) if not how else (dump({**record, "truncated": how}), True)
    shrunk = record
    for cap in (65536, 16384, 4096, 1024, 256):
        try:
            shrunk = {**record, **{key: llm_cut_strings(record[key], cap)
                                   for key in ("request", "response", "changes", "upstream") if key in record}}
            line = dump({**shrunk, "truncated": how + ["long strings"]})
        except (ValueError, RecursionError):
            continue
        if len(line) <= limit:
            return line, True
    request = shrunk.get("request") if isinstance(shrunk.get("request"), dict) else {}
    for key in ("messages", "input"):
        items = request.get(key)
        if not isinstance(items, list) or len(items) < 3:
            continue
        drop = 1
        while True:
            kept = {**request, key: [items[0], {"sandbox_ai_omitted": f"{drop} older items"}, *items[1 + drop:]]}
            line = dump({**shrunk, "request": kept, "truncated": how + ["long strings", "older messages"]})
            if len(line) <= limit:
                return line, True
            if drop >= len(items) - 1:
                break
            drop = min(len(items) - 1, drop * 2)
    kept = {key: value for key, value in shrunk.items() if key not in ("request", "response", "upstream")}
    kept["request"] = {"omitted": "too large for one record"}
    answer = shrunk.get("response") if isinstance(shrunk.get("response"), dict) else {}
    kept["response"] = llm_cut_strings(answer, max(256, limit // 8))
    line = dump({**kept, "truncated": how + ["request"]})
    if len(line) > limit:
        line = dump({**{key: kept[key] for key in ("version", "n", "time", "run", "source", "endpoint", "host", "api",
                                                  "model", "status", "ms") if key in kept},
                     "truncated": how + ["everything"]})
    return line, True


def llm_request_document(data, total, encoding):
    """(document, None) of a request body captured - DATA, of TOTAL bytes in all, ENCODING its Content-Encoding -, or
    (None, why it cannot be read)."""
    encoding = (encoding or "identity").strip().lower()
    if total > len(data):
        return None, f"larger than {max(1, len(data) >> 20)} MiB"
    if encoding in ("gzip", "x-gzip", "deflate"):
        try:
            data = zlib.decompressobj(47).decompress(data, LLM_BODY_LIMIT + 1)
        except zlib.error:
            return None, "damaged compression"
        if len(data) > LLM_BODY_LIMIT:
            return None, f"larger than {LLM_BODY_LIMIT >> 20} MiB unpacked"
    elif encoding != "identity":
        return None, f"compressed ({encoding})"
    try:
        document = json.loads(data)
    except (ValueError, RecursionError):
        return None, "not valid JSON"
    return (document, None) if isinstance(document, dict) else (None, "not a JSON object")


# The LLM traffic log as deltas: a model request repeats its whole conversation, so the log grew with the square of a
# conversation's length (a record of each request, up to --llm-traffic-limit). A record that continues one of the last
# LLM_TRAFFIC_BASES records written leaves out what that one holds - the messages (input items) it begins with, and
# its other large fields that are the same (system, tools) - and says so in "delta": {"of": that record's n, "key":
# "messages" or "input", "kept": how many of its items come first, "same": [fields], "digests": how many of its
# digests, "order": the request's keys}. Items after those first ones that the base holds elsewhere (a harness that
# drops its oldest messages at a small context, clears old tool results one by one, or changes its first message with
# every request: the same items, moved - a common beginning alone left out almost nothing, measured x1.0-2.1) are left
# out too: "items": what follows the first "kept", each entry a number of items written in the record or [where,
# how many] of the base's. `sandbox-ai llm traffic` (llm_traffic.Expander) puts it together again. A
# whole record at least every LLM_TRAFFIC_CHAIN requests of a conversation and for each after LLM_TRAFFIC_RESET bytes
# written (every part of the log, LLM_TRAFFIC_PART, holds whole ones early on); "llm_traffic_deltas": false in the
# proxy's configuration (defaults llm_traffic_deltas) writes every record whole, as before.
LLM_TRAFFIC_BASES = 16
LLM_TRAFFIC_CHAIN = 64
LLM_TRAFFIC_RESET = LLM_TRAFFIC_PART // 4
LLM_DELTA_MIN = 2048     # bytes a delta must leave out (else the record is written whole)
LLM_DELTA_FIELD = 256    # a field of the request this long or longer is left out when it is the same
LLM_DELTA_ITEM = 64      # an item this long or longer that the base holds elsewhere is left out


def llm_delta_digest(value):
    """(digest, length) of VALUE as the log writes it (compact_json)."""
    text = compact_json(value).encode("utf-8", "surrogatepass")
    return hashlib.blake2b(text, digest_size=16).digest(), len(text)


class TrafficDeltas:
    """The proxy's memory of the LLM traffic log's last records, for writing a record as a delta (see above): of each
    of the last LLM_TRAFFIC_BASES records written, its API, the digests of its items and of its other fields, its
    digests and how long its chain of deltas is. encode() then written(); forget() a record that was not written."""

    def __init__(self, bases=LLM_TRAFFIC_BASES, chain=LLM_TRAFFIC_CHAIN, reset=LLM_TRAFFIC_RESET):
        self.limit, self.chain, self.reset = bases, chain, reset
        self.bases, self.since = collections.OrderedDict(), 0

    def encode(self, record):
        """(the record to write - RECORD itself, or a new dict without what its base holds, with "delta" -, what to
        remember of RECORD for written())."""
        request = record.get("request")
        key = next((k for k in ("messages", "input") if isinstance(request, dict) and isinstance(request.get(k), list)),
                   None)
        if key is None:
            return record, None
        try:
            items = [llm_delta_digest(item) for item in request[key]]
            fields = {name: llm_delta_digest(value) for name, value in request.items() if name != key}
        except (ValueError, RecursionError, TypeError):
            return record, None
        digests = record.get("digests") if isinstance(record.get("digests"), list) else []
        memory = {"api": record.get("api"), "key": key, "items": [d for d, _ in items],
                  "fields": {name: d for name, (d, _) in fields.items()}, "digests": digests, "depth": 0}
        if self.since >= self.reset:  # every conversation whole again from here on
            self.bases.clear()
            self.since = 0
        best, kept, same, saved = None, 0, [], 0
        for number, base in reversed(self.bases.items()):  # the newest first: of two as good, the newer
            if base is None or base["api"] != memory["api"] or base["key"] != key or base["depth"] + 1 >= self.chain:
                continue
            common = 0
            for mine, theirs in zip(memory["items"], base["items"]):
                if mine != theirs:
                    break
                common += 1
            equal = [name for name, (digest, size) in fields.items()
                     if size >= LLM_DELTA_FIELD and base["fields"].get(name) == digest]
            leaves = sum(size for _, size in items[:common]) + sum(fields[name][1] for name in equal)
            if common < len(items):  # its items after those: the ones the base holds anywhere
                index = self.index(base)
                leaves += sum(size for digest, size in items[common:] if size >= LLM_DELTA_ITEM and digest in index)
            if leaves > saved:
                best, kept, same, saved = number, common, equal, leaves
        if best is None or saved < LLM_DELTA_MIN:
            return record, memory
        base = self.bases[best]
        common = 0
        for mine, theirs in zip(digests, base["digests"]):
            if mine != theirs:
                break
            common += 1
        memory["depth"] = base["depth"] + 1
        delta = {"of": best, "key": key, "kept": kept, "same": same, "digests": common, "order": list(request)}
        index, layout, new = self.index(base), [], []
        for position in range(kept, len(items)):
            digest, size = items[position]
            at = index.get(digest) if size >= LLM_DELTA_ITEM else None
            if at is None:
                new.append(request[key][position])
                if layout and isinstance(layout[-1], int):
                    layout[-1] += 1
                else:
                    layout.append(1)
            elif layout and isinstance(layout[-1], list) and sum(layout[-1]) == at:
                layout[-1][1] += 1
            else:
                layout.append([at, 1])
        if any(isinstance(entry, list) for entry in layout):
            delta["items"] = layout
        written = {name: new if name == key else request[name] for name in request if name not in same}
        out = {}
        for name, value in record.items():  # in its place: "delta" before the digests and the request
            if name in ("digests", "request"):
                out.setdefault("delta", delta)
                out[name] = digests[common:] if name == "digests" else written
            else:
                out[name] = value
        return out, memory

    @staticmethod
    def index(base):
        """{digest: where} of the items of BASE (a record remembered; of equal items the first), made once."""
        if "index" not in base:
            found = {}
            for position, digest in enumerate(base["items"]):
                found.setdefault(digest, position)
            base["index"] = found
        return base["index"]

    def written(self, number, memory, size):
        """The record NUMBER was written (SIZE bytes); MEMORY (encode()): what a later record may leave out of it -
        None: nothing (a record cut to its limit, or of no conversation)."""
        self.since += size
        self.bases[number] = memory
        while len(self.bases) > self.limit:
            self.bases.popitem(last=False)

    def forget(self, number):
        """The record NUMBER was not written: no later record leaves out what it holds."""
        if number in self.bases:
            self.bases[number] = None


# A key whose string value is a secret's (SECRET_TEXT's first pattern, as a key of a JSON object).
LLM_SECRET_KEY = LazyRegex(r"[A-Za-z0-9_-]*(?:token|secret|passw|api_?key|apikey|authorization|credential|session"
                            r"|cookie|code_verifier|private|signature)[A-Za-z0-9_-]*", re.I)
LLM_REDACT_DEPTH = 200


def llm_redacted(value, depth=0, always=False):
    """VALUE (a part of an LLM traffic record) with each string redacted on its own, as the connection log redacts a
    body (redact_text), and a string under a key named like a secret's ("api_key": ..., "session_id": ...) as
    "[redacted]". The record's line was redacted as text before: "--password-store=basic\\"" (a file the agent read,
    in every later request of its conversation) lost the backslash of its escaped quote, the line was no JSON and
    every reader skipped it - 320 of 410 requests of a measured Claude Code run; and the record's own "session" (the
    start's name) was redacted as a secret's key. Deeper than LLM_REDACT_DEPTH: one string, redacted. With the setting
    redact_activity off (the default) VALUE stays as it is - "session_id", "signature" and "max_tokens" included - unless
    ALWAYS (a question's text: redacted_json); what is always masked is taken out of the line by value (LlmTraffic.line)."""
    if not (always or ACTIVITY_REDACTION["on"]):
        return value
    if isinstance(value, str):
        return redact_text(value)
    if depth > LLM_REDACT_DEPTH and isinstance(value, (dict, list)):
        return redact_text(compact_json(value))
    if isinstance(value, list):
        return [llm_redacted(item, depth + 1, always) for item in value]
    if isinstance(value, dict):
        return {key: "[redacted]" if isinstance(item, str) and isinstance(key, str) and LLM_SECRET_KEY.fullmatch(key)
                else llm_redacted(item, depth + 1, always) for key, item in value.items()}
    return value


def redacted_json(value, ensure_ascii=True):
    """VALUE (a tool call's arguments, a request's JSON body) as JSON text with its strings redacted one by one
    (llm_redacted) - never the text as a whole: there a line break is "\\n", which hid `password=` at a line's start
    from the patterns (no word boundary before the name), and a value before an escaped quote took its backslash. What
    JSON has no type for is written as its repr(). Always redacted (a question's text); a record uses record_json."""
    return json.dumps(llm_redacted(json_plain(value), always=True), ensure_ascii=ensure_ascii, default=repr)


def json_plain(item, depth=0):
    """ITEM with what JSON has no type for as its repr() (first: a string like any other for the redaction)."""
    if isinstance(item, dict) and depth < LLM_REDACT_DEPTH:
        return {key if isinstance(key, (str, int, float, bool)) or key is None else repr(key):
                json_plain(entry, depth + 1) for key, entry in item.items()}
    if isinstance(item, (list, tuple)) and depth < LLM_REDACT_DEPTH:
        return [json_plain(entry, depth + 1) for entry in item]
    return item if isinstance(item, (str, int, float, bool)) or item is None else repr(item)


def record_json(value, ensure_ascii=True):
    """VALUE as JSON text for a record: redacted_json with the setting on, as it is with it off."""
    return json.dumps(llm_redacted(json_plain(value)), ensure_ascii=ensure_ascii, default=repr)


def llm_request_cut(line):
    """True when the LLM traffic log's LINE (llm_traffic_line) holds less of its request than was sent: "truncated"
    names more than the answer (long strings, older messages, the request) - such a record is no base for a delta."""
    at = line.rfind(b',"truncated":[')
    if at < 0:
        return False
    try:
        how = json.loads(line[at + 13:-1])
    except (ValueError, RecursionError):
        return True
    return not isinstance(how, list) or any(entry != "answer" for entry in how)


class LlmTraffic:
    """The proxy's side of the LLM traffic log: what is recorded (CONFIG: {"mode", "record_limit", "run", "session"}),
    each exchange made into its record in a thread of its own (never in the connection's: a record of megabytes is
    redacted there) and written to FD, the pipe to the supervisor's LlmTrafficFile. SECRETS() gives the proxy's own
    credentials, which never appear. At most LLM_TRAFFIC_QUEUE records wait; more are counted, and the next record
    written says how many were lost ("lost_before")."""

    def __init__(self, config, fd, secrets=lambda: ()):
        self.mode = config.get("mode") if config.get("mode") in LLM_TRAFFIC_MODES else "llm"
        low, high = LLM_TRAFFIC_RECORD_RANGE
        limit = config.get("record_limit")
        self.limit = min(high, max(low, limit)) if isinstance(limit, int) and not isinstance(limit, bool) \
            else LLM_TRAFFIC_RECORD
        self.run, self.session, self.fd, self.secrets = config.get("run"), config.get("session"), fd, secrets
        # a request that continues an earlier one written as what is new in it (TrafficDeltas; "deltas": false: whole)
        self.deltas = TrafficDeltas() if config.get("deltas", True) is not False else None
        self.lock = threading.Condition()
        self.queue, self.number, self.lost, self.closed, self.queued = collections.deque(), 0, 0, False, 0
        self.thread = threading.Thread(target=self.serve, daemon=True, name="llm-traffic")
        self.thread.start()

    def wants(self, llm, method, path):
        """"llm", "provider" or None: whether a request of METHOD to PATH is recorded (LLM: it goes to the --llm
        endpoint)."""
        if self.mode == "off" or str(method).upper() != "POST":
            return None
        if llm:
            return "llm"
        return "provider" if self.mode == "all" and is_model_request(path) and llm_api(path) else None

    def submit(self, item):
        """Hand ITEM (an exchange: see record) to the writer thread; False when it had to be dropped."""
        size = item.get("size") if isinstance(item.get("size"), int) else 0
        with self.lock:
            if self.closed or len(self.queue) >= LLM_TRAFFIC_QUEUE or (
                    self.queue and self.queued + size > LLM_TRAFFIC_QUEUE_BYTES):
                self.lost += 1
                return False
            self.number += 1
            item["n"] = self.number
            self.queued += size
            self.queue.append(item)
            self.lock.notify()
            return True

    def close(self, timeout=5):
        """Write what waits, then stop the thread (at most TIMEOUT seconds)."""
        with self.lock:
            self.closed = True
            self.lock.notify()
        self.thread.join(timeout)

    def serve(self):
        while True:
            with self.lock:
                while not self.queue and not self.closed:
                    self.lock.wait()
                if not self.queue:
                    return
                item, lost, self.lost = self.queue.popleft(), self.lost, 0
                self.queued -= item.get("size") if isinstance(item.get("size"), int) else 0
            try:
                view = memoryview(self.line(item, lost))
                while view:
                    view = view[os.write(self.fd, view):]
            except Exception as exc:  # noqa: BLE001 - a record that fails never stops the next one
                if self.deltas is not None:  # (not written: no later record leaves out what it holds)
                    self.deltas.forget(item.get("n"))
                with self.lock:
                    self.lost += lost + 1
                with contextlib.suppress(Exception):
                    print(f"agent-sandbox: the LLM traffic log lost a record ({type(exc).__name__})",
                          file=sys.stderr, flush=True)

    def record(self, item, lost=0):
        """The record of the exchange ITEM: {"time", "source", "endpoint", "host", "url", "api", "document" (the
        request as sent, a dict) or "raw" ((data, total, encoding) of its body), "before" (llm_snapshot), "done" (what
        the relay did), "answer" (an LlmAnswer), "status", "ms", "first_byte_ms", "bytes_out", "bytes_in", "loop",
        "error", "n"}."""
        api = item.get("api")
        document, unread = item.get("document"), None
        if document is None and item.get("raw") is not None:
            document, unread = llm_request_document(*item["raw"])
        done = item.get("done") or {}
        notes = llm_notes(done.get("notes"))
        if notes and document is not None:
            notes = [{**note, "message": llm_note_message(document, api, note.get("holder"))} for note in notes]
            done = {**done, "notes": notes}
        answer = item["answer"].result() if item.get("answer") is not None else {}
        model = (document or {}).get("model")
        record = {"version": 1, "n": item.get("n"), "time": item.get("time"), "run": self.run,
                  **({"session": self.session} if self.session else {}), "source": item.get("source"),
                  "endpoint": item.get("endpoint"), "host": item.get("host"),
                  "url": item.get("url"), "api": api,
                  "model": model[:200] if isinstance(model, str) else answer.get("model"),
                  "stream": bool(document.get("stream")) if document is not None else answer.get("streamed"),
                  "status": item.get("status"), "ms": item.get("ms"), "first_byte_ms": item.get("first_byte_ms"),
                  "bytes_out": item.get("bytes_out"), "bytes_in": item.get("bytes_in")}
        if document is not None:
            record["digests"] = llm_digests(document, api, notes)
            record["request"] = document
        else:
            record["request"] = {"unread": unread or "no body"}
        changes = llm_changes(item["before"], document, done) if item.get("before") is not None else []
        if changes:
            record["changes"] = changes
        if done.get("skipped"):
            record["relay_skipped"] = done["skipped"]
        record["response"] = {key: value for key, value in answer.items() if key != "truncated"}
        translated = item.get("translated")
        if isinstance(translated, dict):
            # the relay translated this exchange: what went to the server and what it answered, in its own API
            record["upstream"] = {"api": translated.get("to"), "request": translated.get("request"),
                                  **{key: value for key, value in (translated.get("info") or {}).items() if value}}
            if item.get("xlate") is not None:
                record["upstream"]["response"] = {key: value for key, value in item["xlate"].upstream.result().items()
                                                  if key != "truncated"}
                if item["xlate"].problems:
                    record["upstream"]["problems"] = list(item["xlate"].problems)[:16]
        for key in ("loop", "error"):
            if item.get(key):
                record[key] = item[key]
        if answer.get("truncated"):
            record["truncated"] = ["answer"]
        if lost:
            record["lost_before"] = lost
        return record

    def line(self, item, lost=0):
        """ITEM's record as the line written: shortened to the limit, redacted (the connection log's patterns, the
        proxy's own credentials by value)."""
        record = self.record(item, lost)
        written, memory = self.deltas.encode(record) if self.deltas is not None else (record, None)
        # each string redacted on its own (llm_redacted: never the line as text), only what is written of a delta
        written = {key: llm_redacted(value) if key not in ("run", "session", "digests", "delta") else value
                   for key, value in written.items()}
        line, cut = llm_traffic_line(written, self.limit)
        text = line.decode("utf-8", "replace")
        for value in self.secrets() or ():
            text = text.replace(value, "[redacted]")
        data = (text + "\n").encode("utf-8", "replace")
        if self.deltas is not None:
            self.deltas.written(record.get("n"), None if cut and llm_request_cut(line) else memory, len(data))
        return data


class LlmTrafficFile:
    """The supervisor's side of the LLM traffic log: the lines the proxy writes to the pipe READ_FD, appended to PATH
    (0600, never through a link), which is rotated at PART bytes (PATH.1.gz the newest older part, compressed in a
    thread of its own while the run goes on - PATH.1 until then -, at most PARTS of them; older ones are deleted). A
    line longer than LINE_LIMIT is dropped (counted in lost). serve() runs until the proxy closes its end (and the last
    part rotated is compressed)."""

    def __init__(self, read_fd, path, part=LLM_TRAFFIC_PART, parts=LLM_TRAFFIC_PARTS, line_limit=None):
        self.read_fd, self.path, self.part, self.parts = read_fd, Path(path), part, parts
        self.line_limit = line_limit or (LLM_TRAFFIC_RECORD_RANGE[1] + (1 << 20))
        self.fd, self.size, self.lost, self.packing = None, 0, 0, None

    def settle(self):
        """The part rotated before compressed (its thread done): never moved while it is."""
        if self.packing is not None:
            self.packing.join()
            self.packing = None

    @staticmethod
    def pack(part):
        """The rotated part PART compressed into PART.gz (0600, durable), then removed; left as it is when that fails
        (a full disk: sandbox-ai gc compresses it once the run ended)."""
        try:
            fd = os.open(part, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        except OSError:
            return
        try:
            compress_into(fd, part.with_name(part.name + ".gz"))
        except OSError:
            return
        finally:
            os.close(fd)
        with contextlib.suppress(OSError):
            os.unlink(part)

    def open(self):
        if self.fd is None:
            self.fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW |
                              getattr(os, "O_CLOEXEC", 0), 0o600)
            self.size = os.fstat(self.fd).st_size

    def rotate(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
        self.settle()
        for number in range(self.parts, 0, -1):
            for suffix in (".gz", ""):  # (one left uncompressed: a full disk)
                older = self.path.with_name(f"{self.path.name}.{number}{suffix}")
                if number == self.parts:
                    with contextlib.suppress(FileNotFoundError):
                        older.unlink()
                else:
                    with contextlib.suppress(FileNotFoundError):
                        os.replace(older, self.path.with_name(f"{self.path.name}.{number + 1}{suffix}"))
        with contextlib.suppress(FileNotFoundError):
            if self.parts:
                part = self.path.with_name(f"{self.path.name}.1")
                os.replace(self.path, part)
                self.packing = threading.Thread(target=self.pack, args=(part,), daemon=True, name="llm-traffic-pack")
                self.packing.start()
            else:
                self.path.unlink()

    def write(self, line):
        """Append LINE (one record with its newline); False when it could not be written (counted in lost)."""
        try:
            self.open()
            if self.size and self.size + len(line) > self.part:
                self.rotate()
                self.open()
            view = memoryview(line)
            while view:
                view = view[os.write(self.fd, view):]
            self.size += len(line)
            return True
        except OSError:
            self.lost += 1
            return False

    def serve(self):
        # PENDING grows in place and is searched only where it is new (what was there holds no line end), the lines
        # taken from it cut off once per read: a record of 16 MB comes in 64 KB reads of the pipe, and each read
        # copied and searched all of it again (4.7 s for one such record).
        pending, skipping = bytearray(), False
        try:
            while True:
                try:
                    data = os.read(self.read_fd, 1 << 20)
                except InterruptedError:
                    continue
                except OSError:
                    break
                if not data:
                    break
                start, searched = 0, len(pending)
                pending += data
                while True:
                    end = pending.find(b"\n", max(start, searched))
                    if end < 0:
                        break
                    line, start = bytes(pending[start:end + 1]), end + 1
                    if skipping:
                        skipping = False
                        continue
                    if len(line) > self.line_limit:
                        self.lost += 1
                        continue
                    self.write(line)
                del pending[:start]
                if len(pending) > self.line_limit:
                    pending, skipping = bytearray(), True
                    self.lost += 1
        finally:
            with contextlib.suppress(OSError):
                os.close(self.read_fd)
            if self.fd is not None:
                with contextlib.suppress(OSError):
                    os.close(self.fd)
                self.fd = None
            self.settle()


API_KEY_HEADERS = LLM_KEY_HEADERS + ("private-token",)  # GitLab's own


def basic_with_key(value, entries):
    """VALUE of an Authorization header ("Basic B64"), with each entry's key in place of its placeholder inside the
    password of the decoded user:password (PyPI's __token__:TOKEN, git over HTTPS's USER:TOKEN), re-encoded;
    (VALUE, []) when it holds none. The user part is never changed (a key there would go into the server's logs)."""
    scheme, _, encoded = value.strip().partition(b" ")
    if scheme.lower() != b"basic":
        return value, []
    try:
        decoded = base64.b64decode(encoded.strip(), validate=True)
    except (ValueError, binascii.Error):
        return value, []
    user, sep, password = decoded.partition(b":")
    if not sep:
        return value, []
    added = []
    for entry in entries:
        placeholder = entry["placeholder"].encode()
        if placeholder in password:
            password = password.replace(placeholder, entry["key"].encode())
            added.append(entry["name"])
    return (b" Basic " + base64.b64encode(user + b":" + password), added) if added else (value, [])


ADDED_API_KEYS = "api-keys-added.json"  # in PROXY_RUN: --api-key given during the run (sandbox-ai net allow)
API_KEYS_LIMIT = 64
_added_api_keys = {"stamp": None, "entries": []}


def checked_api_keys(entries):
    """The well-formed ones of ENTRIES ([{host, port, name, placeholder, key}], as `sandbox-ai net allow --api-key`
    sends them): host in lower case, a key usable in a header, the placeholder of sandbox-ai's form."""
    found = []
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict):
            continue
        host, name, placeholder, key = (entry.get(k) for k in ("host", "name", "placeholder", "key"))
        if not all(isinstance(v, str) and v and len(v) <= 4096 for v in (host, name, placeholder, key)) or \
                not isinstance(entry.get("port"), int) or isinstance(entry.get("port"), bool) or \
                any(ord(c) < 33 or ord(c) == 127 for c in key) or \
                placeholder != f"sandbox-ai-api-key-placeholder-{name}":
            continue
        found.append({"host": host.lower(), "port": entry["port"], "name": name, "placeholder": placeholder,
                      "key": key})
    return found[:API_KEYS_LIMIT]


def give_api_keys(entries, path=None, owner=None):
    """Control op "api-keys": ENTRIES (every key given during the run, the whole list) for the proxy, in PATH (its
    run directory, which only it and the supervisor reach), 0600 and owned by the proxy's user (OWNER, by default
    the directory's owner): the proxy runs as that user and reads it again when it changes. Returns the names."""
    path = Path(path) if path else PROXY_RUN / ADDED_API_KEYS
    if not path.parent.is_dir():
        raise ValueError("this sandbox runs without the connection proxy: it takes no API key")
    if not isinstance(entries, list) or len(entries) > API_KEYS_LIMIT:
        raise ValueError(f"api-keys: a list of at most {API_KEYS_LIMIT} keys")
    checked = checked_api_keys(entries)
    if len(checked) != len(entries):
        raise ValueError("api-keys: every key has a host, port, name, its placeholder and a value usable in a header")
    if owner is None:  # the run directory's owner: the proxy's user, to whom the supervisor gave it at the start
        info = path.parent.stat()
        owner = (info.st_uid, info.st_gid)
    write_new(path, json.dumps({"version": 1, "api_keys": checked}), 0o600, owner=owner)
    return [entry["name"] for entry in checked]


def added_api_keys(path=None):
    """The --api-key entries given while the run goes on (give_api_keys wrote them into the proxy's run directory):
    [{host, port, name, placeholder, key}], read again whenever the file changes; [] without one. An entry that is
    not well-formed is left out. Looked at for every request the proxy passes on and every record it writes: the path
    as text and os.stat (pathlib took more than half of each look)."""
    path = os.fspath(path) if path else f"{PROXY_RUN}/{ADDED_API_KEYS}"
    try:
        info = os.stat(path)
    except OSError:
        _added_api_keys.update(stamp=None, entries=[])
        return []
    stamp = (info.st_ino, info.st_mtime_ns, info.st_size)
    if stamp == _added_api_keys["stamp"]:
        return _added_api_keys["entries"]
    try:
        document = json.loads(Path(path).read_text()[:1 << 20])
    except (OSError, ValueError, RecursionError):
        document = {}
    entries = checked_api_keys(document.get("api_keys") if isinstance(document, dict) else None)
    _added_api_keys.update(stamp=stamp, entries=entries)
    return entries


ADDED_GIT_LOGINS = "git-logins-added.json"  # in PROXY_RUN: Git logins given during the run (sandbox-ai git-logins give)
GIT_LOGINS_LIMIT = 64
GIT_LOGIN_TOKEN = LazyRegex(r"[A-Za-z0-9_.~+/=-]{8,512}")  # = agent_sandbox.GIT_TOKEN
GIT_LOGIN_USER = LazyRegex(r"[A-Za-z0-9_.-]{1,64}")  # = agent_sandbox.GIT_TOKEN_USER
GIT_LOGIN_HOST = LazyRegex(r"(?=.{1,253}$)[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?|\[::1\]")
_added_git_logins = {"stamp": None, "entries": []}


def checked_git_logins(entries):
    """The well-formed ones of ENTRIES ([{host, port, user, loopback, token}], as `sandbox-ai git-logins give` sends
    them - the form of proxy.json's "git_tokens"): the host in lower case, a user and a token of the launcher's
    forms (nothing that could break out of a Basic login's header)."""
    found = []
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict):
            continue
        host, user, token, port = (entry.get(k) for k in ("host", "user", "token", "port"))
        if not (isinstance(host, str) and GIT_LOGIN_HOST.fullmatch(host.lower())
                and isinstance(user, str) and GIT_LOGIN_USER.fullmatch(user)
                and isinstance(token, str) and GIT_LOGIN_TOKEN.fullmatch(token)
                and isinstance(port, int) and not isinstance(port, bool) and 1 <= port <= 65535
                and isinstance(entry.get("loopback", False), bool)):
            continue
        found.append({"host": host.lower(), "port": port, "user": user, "loopback": bool(entry.get("loopback")),
                      "token": token})
    return found[:GIT_LOGINS_LIMIT]


def give_git_logins(entries, path=None, owner=None):
    """Control op "git-logins": ENTRIES (every Git login given during the run, the whole list) for the proxy, in PATH
    (its run directory, which only it and the supervisor reach - never the agent), 0600 and owned by the proxy's
    user: the proxy reads it again when it changes and adds each login on the wire, as it does with the logins of a
    start (sandbox-ai git-logins, --token-proxy) - before those, so a login given for a server wins over the one the
    run was started with. No token enters the sandbox. Returns [{host, port, user}]."""
    path = Path(path) if path else PROXY_RUN / ADDED_GIT_LOGINS
    if not path.parent.is_dir():
        raise ValueError("this sandbox runs without the connection proxy: it takes no Git login for its proxy")
    if not isinstance(entries, list) or len(entries) > GIT_LOGINS_LIMIT:
        raise ValueError(f"git-logins: a list of at most {GIT_LOGINS_LIMIT} logins")
    checked = checked_git_logins(entries)
    if len(checked) != len(entries):
        raise ValueError("git-logins: every login has a host, port, user and a token usable in a login")
    if owner is None:  # the run directory's owner: the proxy's user, to whom the supervisor gave it at the start
        info = path.parent.stat()
        owner = (info.st_uid, info.st_gid)
    write_new(path, json.dumps({"version": 1, "git_logins": checked}), 0o600, owner=owner)
    return [{"host": entry["host"], "port": entry["port"], "user": entry["user"]} for entry in checked]


def added_git_logins(path=None):
    """The Git logins given while the run goes on (give_git_logins wrote them into the proxy's run directory):
    [{host, port, user, loopback, token}], read again whenever the file changes; [] without one. Looked at for
    every request the proxy passes on (as added_api_keys: the path as text and os.stat)."""
    path = os.fspath(path) if path else f"{PROXY_RUN}/{ADDED_GIT_LOGINS}"
    try:
        info = os.stat(path)
    except OSError:
        _added_git_logins.update(stamp=None, entries=[])
        return []
    stamp = (info.st_ino, info.st_mtime_ns, info.st_size)
    if stamp == _added_git_logins["stamp"]:
        return _added_git_logins["entries"]
    try:
        document = json.loads(Path(path).read_text()[:1 << 20])
    except (OSError, ValueError, RecursionError):
        document = {}
    entries = checked_git_logins(document.get("git_logins") if isinstance(document, dict) else None)
    _added_git_logins.update(stamp=stamp, entries=entries)
    return entries


def basic_logins_added(head, headers):
    """[bytes]: the base64 of each Basic login on the wire in HEAD that the agent did not send (the placeholder's
    password replaced by a key, a Git token's login added): a server that echoes its Authorization header gives
    that form back, from which the agent would read the credential, so the answer is masked for it too."""
    own = {value.strip() for name, value in headers if name.lower() == "authorization"}
    found = []
    for line in head.split(b"\r\n\r\n", 1)[0].split(b"\r\n")[1:]:
        name, sep, value = line.partition(b":")
        value = value.strip()
        if sep and name.strip().lower() == b"authorization" and value[:6].lower() == b"basic " \
                and value.decode("latin-1") not in own:
            found.append(value[6:].strip())
    return [form for form in found if len(form) >= 4]


def api_key_head(entries, scheme, origin, port, head):
    """--api-key and --publish: (HEAD, [names]) with each key in place of its placeholder, in a credential header of
    an HTTPS request to the key's verified host and port only - also as the password of a Basic login in its
    Authorization header (git over HTTPS with the placeholder as its password; PyPI's __token__:TOKEN); other
    headers, the body and every other request keep the placeholder."""
    added = []
    if scheme != "https" or not head.endswith(b"\r\n\r\n"):
        return head, added
    mine = [entry for entry in entries or [] if entry["port"] == port and origin.lower() == entry["host"]]
    if not mine:
        return head, added
    lines = head[:-4].split(b"\r\n")
    for index, line in enumerate(lines[1:], 1):
        name, sep, value = line.partition(b":")
        if not sep or name.strip().lower().decode("latin-1") not in API_KEY_HEADERS:
            continue
        if name.strip().lower() == b"authorization":  # (MINE: the keys of this very host and port only)
            value, inside = basic_with_key(value, mine)
            added += inside
        for entry in mine:
            placeholder = entry["placeholder"].encode()
            if placeholder in value:
                value = value.replace(placeholder, entry["key"].encode())
                added.append(entry["name"])
        lines[index] = name + b":" + value
    return b"\r\n".join(lines) + b"\r\n\r\n", added


class Scrubber:
    """Masks SECRETS (bytes) in a stream of pieces, with stars of the same length, so that lengths and chunk sizes
    stay right: keeps back the last bytes that could begin one until the next piece or the end."""

    def __init__(self, secrets):
        self.secrets = sorted({s for s in secrets if s}, key=len, reverse=True)
        self.keep = max((len(s) for s in self.secrets), default=1) - 1
        self.pending, self.masked = b"", 0

    def mask(self, data):
        for secret in self.secrets:
            if secret in data:
                self.masked += data.count(secret)
                data = data.replace(secret, b"*" * len(secret))
        return data

    def feed(self, data):
        data = self.mask(self.pending + data)
        if self.keep and len(data) > self.keep:
            data, self.pending = data[:-self.keep], data[-self.keep:]
        elif self.keep:
            data, self.pending = b"", data
        return data

    def flush(self):
        data, self.pending = self.mask(self.pending), b""
        return data


def scrubbed_pieces(pieces, scrubber, chunked):
    """The raw pieces of an answer's body with SCRUBBER applied to the payload. Chunked: newly framed (what is kept
    back must not cross a chunk's end); otherwise the bytes keep their places, so a length stays right."""
    for raw, payload in pieces:
        if chunked:
            if payload:
                data = scrubber.feed(payload)
                if data:
                    yield b"%x\r\n" % len(data) + data + b"\r\n", payload
            elif re.match(rb"0+(?:;[^\r\n]*)?\r\n", raw):  # the last chunk and its trailer: what was kept back first
                rest = scrubber.flush()
                if rest:
                    yield b"%x\r\n" % len(rest) + rest + b"\r\n", b""
                yield scrubber.mask(raw), b""
            continue
        data = scrubber.feed(raw)
        if data:
            yield data, payload
    if not chunked:
        rest = scrubber.flush()
        if rest:
            yield rest, b""


def whole_chunks(pieces):
    """The raw pieces of a chunked body as whole chunks (size line, data, end in one piece): what is sent after one
    of them can end the body."""
    for raw, payload in pieces:
        if payload:
            yield b"%x\r\n" % len(payload) + payload + b"\r\n", payload
        elif re.match(rb"0+(?:;[^\r\n]*)?\r\n", raw):
            yield raw, b""


def identity_head(head):
    """HEAD asking for an uncompressed answer: one the proxy added a credential to is scrubbed of it on the way
    back, which needs its bytes as they are."""
    head = re.sub(rb"(?im)^accept-encoding:[^\r\n]*\r\n", b"", head)
    return head[:-2] + b"Accept-Encoding: identity\r\n\r\n"


PROXY_CONTEXTS = 256    # TLS contexts the proxy keeps (one per host name it opens)
PROXY_VERIFIED = 4096   # (address, port, name) answers of serves_name it keeps
# How long such an answer is kept: the proof is a probe of the proxy's own (an unopened connection cannot be read), and
# an address that stopped being the host's passed on the old one for ten minutes (security check 2026-12-13, P4).
PROXY_VERIFIED_SECONDS = 60
# How long a connection that names a host nobody released waits for the name to appear (ProxyServer.stranger): a lookup
# below a wildcard is answered a moment before the host has pinned its name.
NAMED_GRACE = 0.6


# How a connection of the proxy to its destination failed - the host's own network, not a rule of the sandbox (the
# destination was allowed: the proxy connects only then). The record of such a failure says it ("failure", "errno"),
# so a reader tells it from a refusal (activity, sandbox-ai logs, the app's Connections page: "did not answer").
UPSTREAM_FAILURES = {errno.ECONNREFUSED: "refused", errno.ETIMEDOUT: "timed out", errno.ECONNRESET: "reset",
                     errno.ECONNABORTED: "reset", errno.EPIPE: "reset", errno.EHOSTUNREACH: "unreachable",
                     errno.ENETUNREACH: "unreachable", errno.EHOSTDOWN: "unreachable", errno.ENETDOWN: "unreachable",
                     errno.EADDRNOTAVAIL: "unreachable"}


def upstream_failure(exc):
    """{"failure": refused|timed out|reset|unreachable|certificate|tls|other, "errno": its name (ECONNREFUSED ...)} of
    the exception EXC a connection to the destination ended with."""
    import ssl
    if isinstance(exc, ssl.SSLCertVerificationError):
        return {"failure": "certificate"}
    if isinstance(exc, ssl.SSLError):
        return {"failure": "tls"}
    code = getattr(exc, "errno", None)
    if isinstance(exc, (socket.timeout, TimeoutError)) and code is None:
        return {"failure": "timed out", "errno": "ETIMEDOUT"}
    if isinstance(code, int) and code in UPSTREAM_FAILURES:
        return {"failure": UPSTREAM_FAILURES[code], "errno": errno.errorcode.get(code, str(code))}
    if isinstance(exc, socket.gaierror):
        return {"failure": "unreachable", "errno": "EAI"}
    return {"failure": "other", **({"errno": errno.errorcode.get(code, str(code))} if isinstance(code, int) else {})}


# (CI 13: Podman's network gives the sandbox this computer's own address, so a dial of it stays inside the sandbox)
OWN_ADDRESS_REASON = ("{address} is the sandbox's own address (Podman's network gives the sandbox this computer's): "
                      "the connection stayed inside the sandbox, where nothing listens on that port - start the run "
                      "with --allow-tcp {address}:PORT (it then gets a network of its own) or with --subnet")


def sandbox_own_address(address):
    """True where ADDRESS (not loopback, not unspecified) is an address of the sandbox's own network: a connection to
    it never leaves the sandbox (OWN_ADDRESS_REASON). Bound to for a moment (port 0) - what the kernel calls local."""
    try:
        ip = ipaddress.ip_address(str(address))
    except ValueError:
        return False
    if ip.is_loopback or ip.is_unspecified or ip.is_multicast:
        return False
    try:
        with socket.socket(socket.AF_INET6 if ip.version == 6 else socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind((str(ip), 0))
    except OSError:
        return False
    return True


def handshake_abandoned(exc):
    """True when EXC, from the program's side of a TLS handshake with the proxy, is the connection closed or reset
    without a TLS alert: the program went away (it ended, or timed out), it did not refuse the session CA - that
    comes as an alert (unknown CA, bad certificate) from the program."""
    import ssl
    if isinstance(exc, (ConnectionResetError, BrokenPipeError, ConnectionAbortedError, ssl.SSLEOFError,
                        ssl.SSLZeroReturnError)):
        return True
    text = str(exc).upper()
    if isinstance(exc, ssl.SSLError) and "ALERT" in text:
        return False
    return isinstance(exc, OSError) and ("EOF" in text or "CONNECTION RESET" in text or "CLOSED" in text)


# --- the package guard: what npm, pip, cargo and go download through the proxy --------------------------------------
#
# For a request to a package registry the proxy tells the package and the version (package_request) and holds a
# download against three checks, all of them local:
#   malicious  the version is in the host's offline copy of OSV's malicious-package advisories (MAL-...; packages.py
#              syncs it, the launcher mounts it at PACKAGES_DIR): refused with the advisory. The human may allow that
#              one download once (a question; never for the run, never always, never by --ask allow).
#   min_age    the version is younger than min_age_days (14: the project's own rule for pinned releases): asked.
#   new_names  the registry does not know the name (404), or its first release is younger than new_name_days (30):
#              recorded as a possibly hallucinated or slopsquatted name; asked in the strict modes.
# Release dates come from the registry's own metadata answers to the agent's requests, which the proxy reads as they
# pass (package_times) and keeps for the run (bounded). Nothing is ever looked up: no request leaves that the agent
# did not make, no package name goes anywhere it was not going.
PACKAGES_DIR = Path("/sandbox/packages")  # the host's offline copy (ECOSYSTEM.list), read-only, hidden from the agent
PACKAGE_ECOSYSTEMS = ("npm", "pypi", "crates", "go")
PACKAGE_REGISTRIES = {"registry.npmjs.org": "npm", "registry.yarnpkg.com": "npm", "pypi.org": "pypi",
                      "files.pythonhosted.org": "pypi", "index.crates.io": "crates", "static.crates.io": "crates",
                      "crates.io": "crates", "proxy.golang.org": "go"}
PACKAGE_RULESET = "package-guard"  # the "ruleset" of its questions and records; its "rule" is the check
# A ruleset's "packages" section (and proxy.json's "packages"), each value in rising strictness. malicious: "deny" -
# refused unless the human allows that one download once; "block" - refused, never asked. min_age and new_names:
# "report" records, "ask" asks, "deny" refuses. min_age_days: 0 turns the age check off.
PACKAGE_MALICIOUS = ("deny", "block")
PACKAGE_DECISIONS = ("report", "ask", "deny")
PACKAGE_DEFAULTS = {"malicious": "deny", "min_age": "ask", "min_age_days": 14, "new_names": "report"}
PACKAGE_KEYS = frozenset(PACKAGE_DEFAULTS)
# The attack patterns' categories and their sub-rules (the detectors are further down: the URL guard's section).
ATTACK_CATEGORIES = ("xss", "sqli", "path-traversal", "command-injection", "destructive-http", "destructive-sql")
ATTACK_BASES = ("report", "ask", "block", "allow")
ATTACK_OFF = "off"            # what a category does without a setting: nothing is looked for
ATTACK_LAX = ("allow", "report", "ask")  # the bases that loosen (what an administrator's forbid_decide holds back)
ATTACK_LABELS = {
    "xss": ("script-tag", "event-handler", "svg-onload", "javascript-url", "html-injection", "js-call", "polyglot"),
    "sqli": ("tautology", "comment-terminator", "union-select", "time-based", "error-based", "schema-probe",
             "boolean-blind", "order-by-probe"),
    "path-traversal": ("dot-dot", "sensitive-file", "wrapper", "null-byte"),
    "command-injection": ("separator-command", "command-substitution", "reverse-shell", "shell-evasion",
                          "destructive-commands"),
    "destructive-http": ("delete", "put", "patch", "webdav", "post-paths"),
    "destructive-sql": ("drop", "truncate", "delete", "alter", "user", "grant", "update", "update-with-where", "insert",
                        "admin", "file", "shutdown")}
# The sub-rules a value of a category may hold back (`allow+except=destructive-sql`): the detector's category, and a label
# of it, each names (None: any label).
ATTACK_EXCEPTIONS = {"sqli": {"destructive-sql": ("destructive-sql", None)},
                     "command-injection": {"destructive-commands": ("command-injection", "destructive-commands")}}
# One decision per KIND of question instead of one per item (--decide CATEGORY=VALUE, defaults.json "decide"): ask is
# what the guards do (the human is asked), allow passes the item without a question, deny refuses it without one -
# each still recorded, with the setting named. A known malicious package version is in no category: its own question
# (or refusal) as always. The rulesets' and the mode's own decisions stay: a "deny" of theirs is never allowed here.
DECIDE_CATEGORIES = ("young-packages", "new-packages", "pushes", "proxy-requests", "embedded-urls", "relays", "exfil",
                     "untrusted-certs", "revocation", "address-names", "parse-safety", "canaries",
                     *ATTACK_CATEGORIES, "test-actions")
DECIDE_VALUES = ("ask", "allow", "deny")  # of the first three kinds; the URL guard's kinds take GUARD_VALUES
# The URL guard's kinds (proxy requests, URLs inside a request, relay services, exfiltration and tunnel services): each
# has its own values, a default, and the values that LOOSEN it (what an administrator's forbid_decide holds back). All
# of them take a host (KIND@HOST: the host the request goes to; for relays and exfil, the service's own name).
GUARD_VALUES = {"proxy-requests": ("deny", "ask", "allow-inner", "allow"),
                "embedded-urls": ("report", "ask", "block", "allow"),
                "relays": ("deny", "ask", "allow"),
                "exfil": ("deny", "ask", "allow", "allow-oob"),
                # a server whose certificate the system does not trust: deny mirrors the failure (the program sees
                # "certificate verify failed"; -k works), ask puts the question, allow gives the program a certificate
                # of the session CA (no -k needed). The host is the server's name.
                "untrusted-certs": ("deny", "ask", "allow"),
                # whether the proxy asks the CA if a verified certificate was withdrawn (OCSP, CRL): soft passes where
                # nobody answers (recorded), hard refuses it (the failure is mirrored like an untrusted certificate's),
                # off asks nobody. A revoked certificate is mirrored under soft and hard. The host is the server's name.
                "revocation": ("soft", "hard", "off"),
                # a new name (a TLS server name, a Host header) on an address the human opened itself (--allow-tcp, an
                # approved connection; name_gate): ask puts the question "name", allow passes any name, recorded
                # (the pentest profiles "everything": a Host header injection is the test). The host is the address.
                "address-names": ("ask", "allow"),
                # what the proxy cannot read the one way the server will (ambiguous framing, a second Host, a fragment,
                # a bare CR, a hop-by-hop Connection header, a target or head over the limits, an h2c upgrade): on
                # refuses it and says why, off passes it on as it came, byte for byte, and relays the rest of the
                # connection unread - the secret guard, the canaries and the push check can no longer be sure to see
                # it (the pentest profiles "everything": the malformed request is the test). The host is the server's.
                "parse-safety": ("on", "off"),
                # a canary token (or a body the proxy cannot search for one: br, zstd) on its way out: block refuses it,
                # report lets it pass and reports it (the pentest presets: an exploit's own traffic is the test); without
                # a setting ("default") the run's canary decision holds (rulesets, the mode: on_send). A decision of a
                # ruleset, the mode or the policy's rules stays stricter than report. The host is the server's.
                "canaries": ("block", "report"),
                **{category: ATTACK_BASES for category in ATTACK_CATEGORIES}}
GUARD_DEFAULTS = {"proxy-requests": "deny", "embedded-urls": "default", "relays": "deny", "exfil": "deny",
                  "untrusted-certs": "deny", "revocation": "soft", "address-names": "ask",
                  "parse-safety": "on", "canaries": "default",
                  **{category: ATTACK_OFF for category in ATTACK_CATEGORIES}}
GUARD_LAX = {"proxy-requests": ("ask", "allow-inner", "allow"), "embedded-urls": ("allow", "report"),
             "relays": ("ask", "allow"), "exfil": ("ask", "allow", "allow-oob"), "untrusted-certs": ("ask", "allow"),
             "revocation": ("off",), "address-names": ("allow",), "parse-safety": ("off",),
             "canaries": ("report",),
             **{category: ATTACK_LAX for category in ATTACK_CATEGORIES}}
# The test actions (docs/design/test-actions.md): what a security test does that the URL guard would stop. ID -> the
# decision it loosens. The ones without detection are known to the CLI, the app and the docs, and loosen nothing.
TEST_ACTION_KIND = {"ssrf": "embedded-urls", "proxy-requests": "proxy-requests", "relays": "relays",
                    "oob-callback": "exfil", "exfil": "exfil", **{category: category for category in ATTACK_CATEGORIES}}
# What the pentest presets and the app's Pentest preset set for the scope's hosts, beside the URL guard's two (the user's
# example: SQL injection allowed, destructive SQL held back): the payloads a test sends pass, the dangerous operations do
# not - DELETE, PUT and PATCH are asked about, destructive SQL is blocked (docs/design/test-actions.md).
PENTEST_VALUES = {"sqli": "allow+except=destructive-sql", "xss": "allow", "path-traversal": "allow",
                  "command-injection": "allow+except=destructive-commands", "destructive-http": "ask",
                  "destructive-sql": "block"}
TEST_ACTION_FUTURE = ()  # the actions without detection (none now: every one is detected)
# What "all" covers: not exfil (named on purpose), and not the two destructive ones: they are the dangerous operations,
# named on purpose too (naming one in the list allows it). The four injection categories are looked for and recorded
# (report: that is what "scanning is on when test-actions is given" means).
TEST_ACTION_ALL = ("ssrf", "proxy-requests", "relays", "oob-callback", "xss", "sqli", "path-traversal",
                   "command-injection")
TEST_ACTION_VALUE = {"ssrf": "allow", "proxy-requests": "allow-inner", "relays": "allow", "oob-callback": "allow-oob",
                     "exfil": "allow", "xss": "report", "sqli": "report", "path-traversal": "report",
                     "command-injection": "report", "destructive-http": "allow", "destructive-sql": "allow"}
DECIDE_LIMIT = 1 << 17  # bytes of DECIDE_FILE the proxy reads: write_decisions refuses a larger state (never cut silently)
DECIDE_FILE = "decide.json"  # in the proxy's run directory: the supervisor writes the run's live decisions, the proxy reads
DECIDE_OF_CHECK = {"min-age": "young-packages", "new-name": "new-packages"}  # the package guard's checks
DECIDE_BY = "decide-kind"    # the "by" of an answer given for every open question of a kind (RunDecisions)


DECIDE_SCOPED = "pushes"  # the kind of a push or a publishing write (pushes@HOST); the others in DECIDE_HOSTED too
DECIDE_HOSTED = ("pushes", *GUARD_VALUES, "test-actions")  # the kinds a decision can be limited to a host (KIND@HOST)
# (an underscore is no hostname character, but a container's or a compose service's name has one: a lab target is named so)
DECIDE_HOST_LABEL = LazyRegex(r"[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?")


def decide_host(text):
    """TEXT as the host a decision is limited to - a DNS name in lower case (github.com; a name below it is covered
    too), an IPv4 address or an IPv6 address in its short form (that one only) - without a scheme, a port, a path, a
    wildcard, brackets or a dot at the end; else ValueError says what it takes."""
    if isinstance(text, str) and 0 < len(text) <= 253 and text.isascii():
        with contextlib.suppress(ValueError):
            if str(ipaddress.IPv4Address(text)) == text:
                return text
        if ":" in text:  # (a target reached by an IPv6 address is judged by the address the proxy verified: its short form)
            with contextlib.suppress(ValueError):
                if str(ipaddress.IPv6Address(text)) == text:
                    return text
        labels = text.split(".")
        # (the last label is no number: 0.0.1 would otherwise cover 10.0.0.1 and its like as "a name below it")
        if all(DECIDE_HOST_LABEL.fullmatch(label) for label in labels) and not labels[-1].isdigit():
            return text
    raise ValueError(f"a host is a DNS name in lower case, such as github.com (no scheme, port, path or wildcard; "
                     f"names below it are covered too), not {printable_text(text, 80)}")


def decide_split(key):
    """(CATEGORY, HOST) of the decision KEY: pushes@github.com is ("pushes", "github.com"), young-packages is
    ("young-packages", None). ValueError where KEY is none (an unknown kind, a host on a kind that takes none, a bad
    host)."""
    category, at, host = key.partition("@") if isinstance(key, str) else ("", "", "")
    if category not in DECIDE_CATEGORIES:
        raise ValueError(f"{printable_text(key, 100)} is no decision: a kind is one of {', '.join(DECIDE_CATEGORIES)}")
    if not at:
        return category, None
    if category not in DECIDE_HOSTED:
        raise ValueError(f"{category} takes no host: only {', '.join(f'{kind}@HOST' for kind in DECIDE_HOSTED)} do")
    found = decide_host(host)
    if category == "pushes" and ("_" in found or ":" in found):
        # (a push goes to a Git server by its DNS name or IPv4 address: an underscore or an IPv6 address is no host
        # there - lab targets with one are for the URL guard's and the test actions' kinds)
        raise ValueError(f"pushes@HOST: a Git server's DNS name or IPv4 address, not {printable_text(found, 80)}")
    return category, found


def decide_known(key):
    """Whether KEY is a decision: a kind, or KIND@HOST for a kind that takes a host."""
    try:
        decide_split(key)
    except ValueError:
        return False
    return True


def test_actions_spec(value):
    """The test actions VALUE ("all", "none", or ids separated by commas: ssrf,proxy-requests) names, as a tuple of ids:
    "all" is TEST_ACTION_ALL, "none" is (). ValueError says what it takes. The ids of the actions without detection
    (TEST_ACTION_FUTURE) are taken (the CLI and the app know them) and loosen nothing."""
    if value == "all":
        return TEST_ACTION_ALL
    if value == "none":
        return ()
    known = (*TEST_ACTION_KIND, *TEST_ACTION_FUTURE)
    ids = value.split(",") if isinstance(value, str) else []
    if not ids or any(item not in known for item in ids):
        raise ValueError(f"test-actions takes all, none, or test actions separated by commas ({', '.join(known)}); "
                         f"not {printable_text(value, 80)}")
    return tuple(dict.fromkeys(ids))


def decide_value_ok(category, value):
    """VALUE is one the decision CATEGORY takes."""
    if not isinstance(value, str):
        return False
    if category == "test-actions":
        try:
            test_actions_spec(value)
        except ValueError:
            return False
        return True
    if category in ATTACK_CATEGORIES:
        try:
            attack_value(category, value)
        except ValueError:
            return False
        return True
    return value in GUARD_VALUES.get(category, DECIDE_VALUES)


def decide_values(category):
    """The values the decision CATEGORY takes, as words for a message."""
    if category == "test-actions":
        return ("all", "none", "ID,ID...")
    return GUARD_VALUES.get(category, DECIDE_VALUES)


def decide_lax(category, value):
    """VALUE of CATEGORY loosens what the run does by default (it allows, reports or asks where the default refuses): what
    the administrator's forbid_decide holds back, and what a policy that approves once does not give for the run."""
    if category == "test-actions":
        return bool(test_actions_spec(value)) if decide_value_ok(category, value) else False
    if category in ATTACK_CATEGORIES:  # (allow, report and ask let pass what a block held; +allow= lets labels pass)
        if not decide_value_ok(category, value):
            return False
        base, _, allows = attack_value(category, value)
        return base in ATTACK_LAX or bool(allows)
    return value in GUARD_LAX.get(category, ("allow",))


def decide_forbidden(forbid, key, value):
    """The kind of KEY (a decision) that the administrator's FORBID (policy forbid_decide: kinds, and test-actions) holds
    back for VALUE, or None: the kind's own, or - for test-actions - the one of the actions VALUE names."""
    try:
        category = decide_split(key)[0]
    except ValueError:
        return None
    if not decide_lax(category, value):
        return None
    if category != "test-actions":
        return category if category in forbid else None
    if "test-actions" in forbid:
        return "test-actions"
    named = sorted({TEST_ACTION_KIND[item] for item in test_actions_spec(value) if item in TEST_ACTION_KIND})
    return next((kind for kind in named if kind in forbid), None)


def test_action_value(spec, category):
    """The value the test actions SPEC (test_actions_spec) give the URL guard's CATEGORY, or None where they cover none of
    it: ssrf loosens embedded-urls to allow, proxy-requests to allow-inner, relays to allow, oob-callback exfil to
    allow-oob (the callback services only) and exfil to allow (all of them)."""
    if category == "exfil":
        return "allow" if "exfil" in spec else "allow-oob" if "oob-callback" in spec else None
    item = next((action for action, kind in TEST_ACTION_KIND.items() if kind == category and action in spec), None)
    return TEST_ACTION_VALUE[item] if item else None


def decide_covers(pattern, host):
    """The decision for the host PATTERN covers HOST: that name, or a name below it (github.com covers
    api.github.com, not evilgithub.com); an address only itself."""
    host = str(host or "").lower().rstrip(".")
    if not host:
        return False
    if host == pattern:
        return True
    with contextlib.suppress(ValueError):
        ipaddress.IPv4Address(pattern)
        return False
    return host.endswith("." + pattern)


def decide_scope(decided, category, host=None, claimed=False, profile=None):
    """(KEY, VALUE) of the decision DECIDED ({KEY: VALUE}) holds for CATEGORY and, for a push or a publishing write,
    its HOST: the decision of the longest host name that covers HOST wins over the plain one (pushes@github.com over
    pushes), which is the default for every other host; ask where nothing decides. CLAIMED: the agent's Host header
    names another site than the server the proxy verified (a front end that routes by it may take the write for that
    one): no host's allow covers it - its deny does - and the kind's own setting decides what is left. PROFILE: the
    run's pentest profile where it applies to HOST (profile_active; it concerns the URL guard's kinds only)."""
    if category in GUARD_VALUES:
        return guard_scope(decided, category, host, profile)
    if category == DECIDE_SCOPED and host:
        best = decide_best(decided, category, host)
        if best is not None and not (claimed and decided[f"{category}@{best}"] != "deny"):
            return f"{category}@{best}", decided[f"{category}@{best}"]
    return category, decided.get(category, "ask")


def decide_best(decided, category, host):
    """The longest host name of the decisions DECIDED for CATEGORY (KIND@HOST) that covers HOST, or None."""
    best = None
    for key in decided:
        kind, at, name = key.partition("@")
        if at and kind == category and decide_covers(name, host) and (best is None or len(name) > len(best)):
            best = name
    return best


def guard_scope(decided, category, host=None, profile=None):
    """(KEY, VALUE) of the URL guard's CATEGORY for HOST under DECIDED: the more specific wins - a host over the run, and
    within each the kind's own over test-actions (CATEGORY@HOST, test-actions@HOST, CATEGORY, test-actions), then the
    run's pentest PROFILE (profile_active: the one that applies to HOST now; its KEY is "profile:NAME"), else the
    kind's default (GUARD_DEFAULTS). The KEY is the setting that decided (what a refusal names). A PROFILE with "all"
    (--pentest-all) wins over the run's own decisions: what holds then is a deliberate exclusion, not a decision - except
    proxy-requests, which decides which hosts a target that is a proxy takes the run on to (scope, never lifted by "all"):
    there the run's own decision wins, and the profile's allow counts as allow-inner (ALL_PROXY_REQUESTS)."""
    if profile is not None and profile.get("all") and category in profile["decide"] and category != "proxy-requests":
        return PROFILE_KEY + profile["name"], profile["decide"][category]
    for hosted in (True, False):
        for kind in (category, "test-actions"):
            if hosted:
                name = decide_best(decided, kind, host) if host else None
                key = f"{kind}@{name}" if name is not None else None
            else:
                key = kind if kind in decided else None
            if key is None:
                continue
            if kind == category:
                return key, decided[key]
            value = test_action_value(test_actions_spec(decided[key]), category)
            if value is not None or decided[key] == "none":
                return key, value or GUARD_DEFAULTS[category]
    if profile is not None and category in profile["decide"]:
        value = profile["decide"][category]
        if profile.get("all") and category == "proxy-requests" and value == "allow":
            value = ALL_PROXY_REQUESTS
        return PROFILE_KEY + profile["name"], value
    return category, GUARD_DEFAULTS[category]


# ---- Pentest profiles (docs/design/test-actions.md): a named set of decisions, a scope, a rate limit, a window ----
# A profile sets the URL guard's kinds and the attack patterns for the hosts of its SCOPE (names, wildcards, addresses,
# CIDR networks and address ranges; empty: every host) while its WINDOW is open (date and time with a timezone; outside it
# the profile's allowances are off by themselves, recorded and shown), and limits the requests to each target host to RATE
# a second (a request over it is delayed, never dropped silently). It sits UNDER the run's own decisions: a decision the
# human made for a kind or a host (--decide, approvals kinds) is more specific and wins (guard_scope). Applying one to a
# run replaces the run's decisions for the kinds it sets (profile_plan); everything stays adjustable while the run goes.
PROFILE_FORMAT = "sandbox-ai pentest profile"
PROFILE_VERSION = 1
PROFILE_KEY = "profile:"          # the beginning of the "decided" setting a profile's decision names in a record
PROFILE_KEYS = frozenset({"format", "version", "name", "description", "decide", "scope", "rate", "window", "all"})
# "all" (--pentest-all, the profiles "everything"): every restriction of the connection proxy itself is lifted for the
# profile's scope - what it judges a request by (rules for its content, the secret guard, its questions, what it cannot
# read) passes, recorded "pentest_all" -, never which targets the run reaches (the allow-list, the questions for a new
# destination, the telemetry hosts, SSH): that is scope, not a filter (the human, 2026-12-19). Everything still goes through
# the proxy and its log.
PENTEST_ALL = "pentest-all"
PENTEST_ALL_REASON = "allowed without a question: pentest-all"
RAW_FIRST = 32  # bytes of each direction a raw relay's record shows (hex): what went through, for the report
# A profile with "all" lets a target that is a proxy forward only to a host the run may reach anyway (the inner host is a
# target too: ARTEX review r2, 2026-12-19); the human's own --decide proxy-requests@HOST=allow still opens more.
ALL_PROXY_REQUESTS = "allow-inner"
ALL_KEEPS_RULESETS = ("policy", "telemetry")  # the administrator's rules and the agents' telemetry: never lifted by "all"
PROFILE_KINDS = tuple(kind for kind in GUARD_VALUES if kind != "revocation")  # the kinds a profile sets: the URL guard's and the attack patterns (never a push, never how a certificate is checked)
PROFILE_NAME = LazyRegex(r"[A-Za-z0-9][A-Za-z0-9 ._:()+-]{0,59}")
PROFILE_TIME = LazyRegex(r"(\d{4})-(\d\d)-(\d\d)[T ](\d\d):(\d\d)(?::(\d\d))?\s*(Z|[+-]\d\d(?::?\d\d)?)", re.I)
PROFILE_SCOPE_MAX = 256           # patterns in a scope
PROFILE_RATE_MAX = 1000           # requests a second per host, at most (a limit above is no limit)
PROFILE_RATE_WAIT = 30.0          # seconds a request is delayed at most: a longer queue is refused (429), said, not dropped
PROFILE_RATE_HOSTS = 1024         # target hosts whose last request the rate limit remembers
PROFILE_TEXT_MAX = 300            # characters of a description


def profile_slug(name):
    """The file-name form of the profile NAME: lower case, letters and digits, a dash between words ("Recon (passive)"
    is recon-passive), at most 60 characters. ValueError where it has none."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60].strip("-") if isinstance(name, str) else ""
    if not slug:
        raise ValueError("a profile's name has letters or digits")
    return slug


def scope_patterns(value):
    """The scope VALUE (a list, or text with commas) as a list of normal patterns without doubles, at most
    PROFILE_SCOPE_MAX: a DNS name (covers it and the names below it), *.name (the names below it only), an IPv4 or IPv6
    address, a CIDR network (192.0.2.0/24, 2001:db8::/32) or an address range (192.0.2.5-192.0.2.9). Empty: no pattern (every
    host). ValueError says what each takes."""
    if value is None or value == "":
        return []
    items = [item for item in value.split(",") if item.strip()] if isinstance(value, str) else value
    if not isinstance(items, (list, tuple)) or len(items) > PROFILE_SCOPE_MAX:
        raise ValueError(f"a scope is a list of at most {PROFILE_SCOPE_MAX} patterns (names, *.names, addresses, CIDR "
                         "networks, address ranges)")
    found = []
    for item in items:
        text = item.strip().lower() if isinstance(item, str) else ""
        try:
            if not text or not text.isascii() or len(text) > 253 or text.endswith("."):
                raise ValueError
            if "/" in text:
                pattern = str(ipaddress.ip_network(text, strict=True))
            elif "-" in text and all(scope_address(part) for part in text.split("-", 1)):
                low, high = (ipaddress.ip_address(part) for part in text.split("-", 1))
                if low.version != high.version or low > high:
                    raise ValueError
                pattern = f"{low}-{high}"
            elif text.startswith("*."):
                if scope_address(text[2:]):
                    raise ValueError
                pattern = "*." + decide_host(text[2:])
            else:
                pattern = str(ipaddress.ip_address(text)) if scope_address(text) else decide_host(text)
        except ValueError:
            raise ValueError(f"a scope pattern is a DNS name (example.org: it and the names below it), *.example.org (the "
                             f"names below it), an IP address, a network (192.0.2.0/24, 2001:db8::/32) or a range "
                             f"(192.0.2.5-192.0.2.9); not {printable_text(str(item), 80)}") from None
        if pattern not in found:
            found.append(pattern)
    return found


def scope_address(text):
    """TEXT is an IPv4 or IPv6 address."""
    try:
        ipaddress.ip_address(text)
    except ValueError:
        return False
    return True


def scope_covers(patterns, host):
    """The scope PATTERNS (scope_patterns' normal form) cover HOST (a name or an address, as the proxy verified it): a
    name covers itself and the names below it, *.name the names below it, an address itself, a network or range its
    addresses (an IPv4-mapped IPv6 address as the IPv4 one). No patterns: every host."""
    if not patterns:
        return True
    host = str(host or "").lower().rstrip(".").strip("[]")
    if not host:
        return False
    try:
        address = ipaddress.ip_address(host)
        address = (address.ipv4_mapped or address) if address.version == 6 else address
    except ValueError:
        address = None
    for pattern in patterns:
        if "/" in pattern:
            network = ipaddress.ip_network(pattern)
            if address is not None and address.version == network.version and address in network:
                return True
        elif "-" in pattern and scope_address(pattern.split("-", 1)[0]):
            low, high = (ipaddress.ip_address(part) for part in pattern.split("-", 1))
            if address is not None and address.version == low.version and low <= address <= high:
                return True
        elif pattern.startswith("*."):
            if address is None and host.endswith(pattern[1:]):
                return True
        elif scope_address(pattern):
            if address is not None and address == ipaddress.ip_address(pattern):
                return True
        elif address is None and decide_covers(pattern, host):
            return True
    return False


def profile_instant(text):
    """The moment TEXT names, in seconds since the epoch: YYYY-MM-DD, T or a space, HH:MM[:SS] and a timezone (Z, +01:00,
    +0100) - a time without a zone means nothing across machines, so it is refused. ValueError says what it takes."""
    found = PROFILE_TIME.fullmatch(text.strip()) if isinstance(text, str) else None
    if found is not None:
        import calendar
        year, month, day, hour, minute, second = (int(part or 0) for part in found.groups()[:6])
        zone = found.group(7).upper()
        offset = 0 if zone == "Z" else (-1 if zone[0] == "-" else 1) * (
            int(zone[1:3]) * 3600 + int(zone[-2:] if len(zone) > 3 else 0) * 60)
        if 1 <= month <= 12 and 1 <= day <= calendar.monthrange(year, month)[1] and hour < 24 and minute < 60 \
                and second < 60 and abs(offset) <= 14 * 3600:
            return float(calendar.timegm((year, month, day, hour, minute, second)) - offset)
    raise ValueError("a time is a date and a time with its timezone: 2026-12-12T09:00:00+01:00 (or Z for UTC); "
                     f"not {printable_text(str(text), 60)}")


def profile_window(value):
    """The engagement window VALUE ({"from": TIME, "until": TIME}, either may be left out; None or {}: no window) in its
    normal form (the times as YYYY-MM-DDTHH:MM:SS+HH:MM in the zone they were given in). ValueError where a time has no
    zone, the window ends before it begins, or it is anything else."""
    if value is None or value == {}:
        return None
    if not isinstance(value, dict) or set(value) - {"from", "until"}:
        raise ValueError('a window is {"from": TIME, "until": TIME} (date and time with a timezone; either may be left out)')
    window = {}
    for key in ("from", "until"):
        if value.get(key) is None:
            continue
        profile_instant(value[key])
        found = PROFILE_TIME.fullmatch(value[key].strip())
        zone = found.group(7).upper()
        zone = "+00:00" if zone == "Z" else zone[:3] + ":" + (zone[-2:] if len(zone) > 3 else "00")
        window[key] = "%s-%s-%sT%s:%s:%s%s" % (found.group(1), found.group(2), found.group(3), found.group(4),
                                               found.group(5), found.group(6) or "00", zone)
    if not window:
        return None
    if len(window) == 2 and profile_instant(window["from"]) >= profile_instant(window["until"]):
        raise ValueError("a window ends after it begins (until is later than from)")
    return window


def profile_window_state(window, now=None):
    """"before" (the window has not opened), "active" or "after" (it closed) for the WINDOW (profile_window's) at NOW (seconds
    since the epoch; default: now). No window: always active."""
    now = time.time() if now is None else now
    if window and window.get("from") and now < profile_instant(window["from"]):
        return "before"
    if window and window.get("until") and now >= profile_instant(window["until"]):
        return "after"
    return "active"


def profile_check(document):
    """DOCUMENT (a parsed JSON file, an import, the run's state) as a pentest profile in its normal form - {"format",
    "version", "name", "description"?, "decide", "scope", "rate", "window"} - or ValueError that says what is wrong. Strict:
    an unknown key, another version, a kind a profile may not set (pushes, test-actions, KIND@HOST) or a value the kind does
    not take is refused. A profile is data: nothing in it is ever run."""
    if not isinstance(document, dict):
        raise ValueError("a pentest profile is a JSON object")
    unknown = sorted(str(key) for key in set(document) - PROFILE_KEYS)
    if unknown:
        raise ValueError(f"a pentest profile has no {printable_text(', '.join(unknown), 80)} (it has: "
                         f"{', '.join(sorted(PROFILE_KEYS))})")
    if document.get("format") != PROFILE_FORMAT:
        raise ValueError(f'"format" is "{PROFILE_FORMAT}"')
    if type(document.get("version")) is not int or document["version"] != PROFILE_VERSION:
        raise ValueError(f'"version" is {PROFILE_VERSION}: this sandbox-ai reads no other (update it, or export the profile '
                         "again)")
    name = document.get("name")
    if not isinstance(name, str) or not PROFILE_NAME.fullmatch(name):
        raise ValueError('"name" is 1 to 60 letters, digits, spaces and . _ : ( ) + - (it begins with a letter or a digit)')
    description = document.get("description", "")
    if not isinstance(description, str) or len(description) > PROFILE_TEXT_MAX or \
            any(ord(char) < 32 or ord(char) == 127 for char in description):
        raise ValueError(f'"description" is text of at most {PROFILE_TEXT_MAX} characters, on one line')
    decide = document.get("decide")
    if not isinstance(decide, dict):
        raise ValueError('"decide" is {KIND: VALUE} with KIND one of ' + ", ".join(PROFILE_KINDS))
    for kind, value in decide.items():
        if kind not in PROFILE_KINDS or not decide_value_ok(kind, value):
            raise ValueError(f'"decide": {printable_text(str(kind), 60)}={printable_text(str(value), 80)} is none: a profile '
                             f"sets {', '.join(PROFILE_KINDS)} (no push, no test-actions, no host) to a value the kind takes")
    scope = document.get("scope", [])
    if not isinstance(scope, list):
        raise ValueError('"scope" is a list of patterns (names, *.names, addresses, CIDR networks, address ranges)')
    rate = document.get("rate")
    if rate is not None and (type(rate) not in (int, float) or not 0 < rate <= PROFILE_RATE_MAX):
        raise ValueError(f'"rate" is requests a second per target host, above 0 and at most {PROFILE_RATE_MAX}, or null')
    if type(document.get("all", False)) is not bool:
        raise ValueError('"all" is true (every restriction of the connection proxy lifted: --pentest-all) or false')
    return {"format": PROFILE_FORMAT, "version": PROFILE_VERSION, "name": name,
            **({"description": description} if description else {}), "decide": dict(decide),
            "scope": scope_patterns(scope), "rate": rate, "window": profile_window(document.get("window")),
            **({"all": True} if document.get("all") else {})}


def profile_everything(profile, *hosts):
    """The name of the run's PROFILE where it lifts every restriction of the proxy ("all") for one of HOSTS now - its scope
    covers it and its window is open -, else None."""
    if not profile or not profile.get("all"):
        return None
    return profile["name"] if any(profile_active(profile, host)[0] for host in hosts if host) else None


def profile_active(profile, host, now=None):
    """(PROFILE, "") where the run's PROFILE applies to HOST now - HOST is in its scope and its window is open -, else
    (None, WHY): "" (no profile), "outside-scope", "before" or "after" (the window has not opened yet, or closed: its
    allowances are off by themselves)."""
    if profile is None:
        return None, ""
    if not scope_covers(profile["scope"], host):
        return None, "outside-scope"
    state = profile_window_state(profile["window"], now)
    return (profile, "") if state == "active" else (None, state)


def profile_view(decided, profile):
    """DECIDED ({KEY: VALUE}, the run's decisions) with what the PROFILE sets added as decisions for its scope - KIND for
    the run where the scope is empty, KIND@PATTERN for each pattern -, except for a kind the run decides itself (a decision of
    the run's own wins over the profile: guard_scope). What the app's window and `approvals kinds` show."""
    view = dict(decided)
    if profile is None:
        return view
    for kind, value in profile["decide"].items():
        spec = decided.get("test-actions")
        if kind in decided or spec == "none" or (spec and test_action_value(test_actions_spec(spec), kind) is not None):
            continue
        for key in ([kind] if not profile["scope"] else [f"{kind}@{pattern}" for pattern in profile["scope"]]):
            view.setdefault(key, value)
    return view


def profile_plan(decide, old, new, forbid=(), max_scope="always", adjust=False):
    """What applying the profile NEW (None: take the profile off) to a run with the decisions DECIDE and the profile OLD
    does: {"decide": the run's decisions after, "profile": NEW with what was held back left out (or None), "held": {KIND:
    why}, "diff": [{"what", "before", "after"}]}. Applying REPLACES the run's own decisions for the kinds NEW sets (and a
    test-actions set that would cover them): they are in the diff as "dropped" - ADJUST (a change of scope, rate or window
    only) leaves them. What the administrator's policy holds back (FORBID: forbid_decide) or an approval scope below "run"
    (MAX_SCOPE) cannot loosen is HELD: left out, said by its reason (the kind the policy names, or "max_approval_scope"); a
    stricter value is never held."""
    held, applied = {}, {}
    if new is not None and new.get("all"):  # (the administrator's forbid_decide "pentest-all", an approval scope below run)
        if PENTEST_ALL in forbid or SCOPES.index("run") > SCOPES.index(max_scope):
            held["all"] = PENTEST_ALL if PENTEST_ALL in forbid else "max_approval_scope"
            new = {key: value for key, value in new.items() if key != "all"}
    for kind, value in (new["decide"] if new is not None else {}).items():
        reason = decide_forbidden(forbid, kind, value)
        if reason:
            held[kind] = reason
        elif decide_lax(kind, value) and SCOPES.index("run") > SCOPES.index(max_scope):
            held[kind] = "max_approval_scope"
        else:
            applied[kind] = value
    result = dict(decide)
    dropped = {}
    if not adjust:
        for key, value in decide.items():
            kind = key.partition("@")[0]
            if kind in applied or (kind == "test-actions" and applied and (value == "none" or any(
                    test_action_value(test_actions_spec(value), item) is not None for item in applied))):
                dropped[key] = result.pop(key)
    profile = {**new, "decide": applied} if new is not None else None
    diff = []
    if (old or {}).get("name") != (new or {}).get("name"):
        diff.append({"what": "profile", "before": (old or {}).get("name", "none"), "after": (new or {}).get("name", "none")})
    if bool((old or {}).get("all")) != bool((profile or {}).get("all")):
        diff.append({"what": "all", "before": "yes" if (old or {}).get("all") else "no",
                     "after": "yes" if (profile or {}).get("all") else "no"})
    for kind in PROFILE_KINDS:
        before, after = guard_scope(decide, kind, None, old)[1], guard_scope(result, kind, None, profile)[1]
        if before != after:
            diff.append({"what": kind, "before": before, "after": after})
    if dropped:
        diff.append({"what": "dropped", "before": ", ".join(f"{key}={dropped[key]}" for key in sorted(dropped)),
                     "after": ""})

    def words(item, key):
        if item is None:
            return "none"
        value = item[key]
        if key == "scope":
            return ", ".join(value) or "every host"
        if key == "rate":
            return "none" if value is None else f"{value:g} per second"
        return " until ".join(f"{label} {value[label]}" for label in ("from", "until") if label in value) if value else "none"
    for key in ("scope", "rate", "window"):
        if words(old, key) != words(new, key):
            diff.append({"what": key, "before": words(old, key), "after": words(new, key)})
    return {"decide": result, "profile": profile, "held": held, "diff": diff}


class ProfileRate:
    """The rate limit of a pentest profile: at most RATE requests a second to each target host. reserve(host, rate) gives
    the seconds the next request to the host waits so that its requests are 1/RATE apart - the first is not delayed - or
    None where it would wait longer than PROFILE_RATE_WAIT (the caller refuses it, saying so: never dropped silently).
    The last PROFILE_RATE_HOSTS hosts are remembered."""

    def __init__(self, clock=time.monotonic):
        self.clock, self.free, self.lock = clock, collections.OrderedDict(), threading.Lock()

    def reserve(self, host, rate):
        with self.lock:
            now = self.clock()
            slot = max(now, self.free.get(host, 0.0))
            if slot - now > PROFILE_RATE_WAIT:
                return None
            self.free[host] = slot + 1.0 / rate
            self.free.move_to_end(host)
            while len(self.free) > PROFILE_RATE_HOSTS:
                self.free.popitem(last=False)
            return slot - now


def question_host(details):
    """The host a question about a push or a publishing write is about (its DETAILS: the write's host, else the
    push's repository; the URL guard's host; for a new name on an opened address its address), lower case; "" where it
    names none."""
    privacy = details.get("privacy") if isinstance(details.get("privacy"), dict) else {}
    push = details.get("push") if isinstance(details.get("push"), dict) else {}
    guard = details.get("guard") if isinstance(details.get("guard"), dict) else {}  # the URL guard's: the host decided
    try:
        named = urllib.parse.urlsplit(str(push.get("repository") or details.get("url") or "")).hostname
    except ValueError:
        named = None
    address = details.get("address") if details.get("category") == "address-names" else None
    for found in (guard.get("host"), privacy.get("host"), named, address):
        if isinstance(found, str) and found:
            return found.lower().rstrip(".")
    return ""


def decide_settings(value):
    """VALUE ({KEY: ask|allow|deny}, KEY a kind or pushes@HOST) as it is kept: a copy; ValueError says what it takes."""
    if not isinstance(value, dict) or any(not decide_known(key) for key in value) or \
            any(not decide_value_ok(decide_split(key)[0], item) for key, item in value.items()):
        raise ValueError(f"decide takes {{CATEGORY: VALUE}} with CATEGORY one of {', '.join(DECIDE_CATEGORIES)} "
                         f"({', '.join(DECIDE_HOSTED)} also KIND@HOST: a DNS name in lower case) and VALUE one of "
                         f"{', '.join(DECIDE_VALUES)} (the URL guard's kinds: "
                         + "; ".join(f"{kind}: {', '.join(values)}" for kind, values in GUARD_VALUES.items())
                         + "; test-actions: all, none or ids)")
    return dict(value)


def decide_text(category, setting):
    """How a record and a refusal name a setting: --decide young-packages=deny."""
    return f"--decide {category}={setting}"


def decide_answer(pairs):
    """The approval record of an item the settings PAIRS ([(category, setting)], all one value) decided without a
    question (the log's "approval", a push's)."""
    category, setting = pairs[0]
    named = ", ".join(decide_text(c, v) for c, v in pairs)
    allowed = setting.startswith("allow") or setting in ("report", "all")
    return {"decision": "allow" if allowed else "deny", "scope": "run", "decide": category,
            "reason": ("allowed without a question: " if allowed else "refused without a question: ") + named}


def read_decisions(run_dir):
    """The run's live decisions in RUN_DIR's DECIDE_FILE ({CATEGORY: VALUE}), or None where there is none or it cannot
    be read (the start's own then hold)."""
    try:
        document = json.loads((Path(run_dir) / DECIDE_FILE).read_bytes()[:DECIDE_LIMIT])
        return decide_settings(document.get("decide"))
    except (OSError, ValueError, AttributeError, RecursionError):
        return None


def read_state(run_dir):
    """(decisions, profile) of RUN_DIR's DECIDE_FILE from ONE read of it (read_decisions, read_profile: each None where
    it cannot be read): the proxy never pairs new decisions with the profile of an older write (review E, 0.2.77)."""
    try:
        document = json.loads((Path(run_dir) / DECIDE_FILE).read_bytes()[:DECIDE_LIMIT])
    except (OSError, ValueError, RecursionError):
        return None, None
    if not isinstance(document, dict):
        return None, None
    try:
        decide = decide_settings(document.get("decide"))
    except (ValueError, AttributeError, RecursionError):
        return None, None
    try:
        profile = profile_check(document.get("profile")) if document.get("profile") is not None else None
    except (ValueError, AttributeError, RecursionError):
        profile = None
    return decide, profile


def read_profile(run_dir):
    """The run's pentest profile in RUN_DIR's DECIDE_FILE (checked: profile_check), or None where there is none or it cannot
    be read."""
    try:
        document = json.loads((Path(run_dir) / DECIDE_FILE).read_bytes()[:DECIDE_LIMIT])
        return profile_check(document.get("profile")) if document.get("profile") is not None else None
    except (OSError, ValueError, AttributeError, RecursionError):
        return None


def write_decisions(run_dir, decide, profile=None):
    """Write the run's live decisions DECIDE (checked) and its pentest PROFILE (checked; None: the run has none) where the
    proxy reads them anew (DECIDE_FILE)."""
    decide = decide_settings(decide)
    document = {"decide": decide, "time": time.time(), **({"profile": profile_check(profile)} if profile is not None else {})}
    text = json.dumps(document)
    if len(text.encode()) > DECIDE_LIMIT:  # (the proxy would read a cut file as none: the start's decisions, silently)
        raise ValueError(f"the run's decisions and pentest profile take {len(text.encode()) >> 10} KiB, more than the "
                         f"{DECIDE_LIMIT >> 10} KiB the proxy reads: fewer decisions per host or a shorter scope")
    write_new(Path(run_dir) / DECIDE_FILE, text, 0o644)
    return decide


PACKAGE_AGE_RANGE = (0, 3650)
PACKAGE_NEW_NAME_DAYS = 30
PACKAGE_NAMES = 2048               # packages whose release dates the proxy keeps (the least recently used go first)
PACKAGE_VERSIONS = 200000          # and their versions, all together
# Bytes of one metadata answer read for dates, as sent (a larger one: release age unknown) and unpacked. An answer
# is kept while it passes and parsed afterwards: PACKAGE_READING of them are kept at once (the others pass unread),
# and one is parsed at a time - the proxy shares the sandbox's memory, and every process in it can ask for package
# documents in a loop.
PACKAGE_METADATA_LIMIT = 16 << 20
PACKAGE_UNPACKED_LIMIT = 48 << 20
PACKAGE_READING = 6
PACKAGE_NAME = LazyRegex(r"[!-~]{1,214}")
PACKAGE_VERSION = LazyRegex(r"[!-+\--~]{1,128}")  # (no comma: the lists separate versions by it)
PACKAGE_SPEC = LazyRegex(r"(npm|pypi|crates|go):([!-~]{1,214}?)(?:@([!-+\--~]{1,128}))?")
PACKAGE_TIME = LazyRegex(r"(\d{4})-(\d\d)-(\d\d)[T ](\d\d):(\d\d)(?::(\d\d))?(?:[.,]\d+)?\s*(Z|[+-]\d\d:?\d\d)?", re.I)
PACKAGE_FILES = (".whl", ".tar.gz", ".zip", ".tar.bz2", ".tgz", ".egg", ".tar.xz")
PACKAGE_ADVISORY = LazyRegex(r"[A-Za-z0-9][A-Za-z0-9._-]{2,63}")


def package_name(ecosystem, name):
    """NAME as ECOSYSTEM's registry tells packages apart, or None when it is no package name: npm and crates.io in
    lower case (crates.io reads - and _ alike), PyPI as PEP 503 normalises (runs of -, _ and . are one -), a Go module
    path as it is (the proxy's !x is X). The offline lists, the allow-lists and the proxy all go by this form."""
    if not isinstance(name, str) or ecosystem not in PACKAGE_ECOSYSTEMS:
        return None
    name = name.strip()
    if ecosystem == "npm":
        name = name.lower()
    elif ecosystem == "pypi":
        name = re.sub(r"[-_.]+", "-", name.lower())
    elif ecosystem == "crates":
        name = name.lower().replace("_", "-")
    else:
        name = re.sub(r"!([a-z])", lambda match: match[1].upper(), name)
    if not PACKAGE_NAME.fullmatch(name) or name.startswith(("-", ".", "/")) or "," in name or "@" in name[1:] or \
            (name.startswith("@") and (ecosystem != "npm" or name.count("/") != 1)):
        return None  # (an @ only starts an npm scope: NAME@VERSION is never a name)
    return name


def package_version(ecosystem, version):
    """VERSION as the lists and the proxy compare it, or None: a Go version without its v and +incompatible, PyPI's
    in lower case; the others as they are."""
    if not isinstance(version, str):
        return None
    version = version.strip()
    if ecosystem == "go":
        version = version[1:] if version[:1] in ("v", "V") else version
        version = version.split("+", 1)[0]
    elif ecosystem == "pypi":
        version = version.lower()
    return version if PACKAGE_VERSION.fullmatch(version) else None


def package_spec(text):
    """(ecosystem, name, version or None) of an allow-list entry ECOSYSTEM:NAME[@VERSION] (npm:left-pad,
    npm:@scope/name@1.2.3, pypi:requests@2.32.0, crates:serde, go:github.com/x/y@v1.2.3); ValueError says the form."""
    match = PACKAGE_SPEC.fullmatch(text.strip()) if isinstance(text, str) else None
    name = package_name(match[1], match[2]) if match else None
    version = package_version(match[1], match[3]) if match and match[3] else None
    if not name or (match[3] and not version):
        raise ValueError(f"{printable_text(str(text), 120)!r}: a package is ECOSYSTEM:NAME or ECOSYSTEM:NAME@VERSION, "
                         f"the ecosystem one of {', '.join(PACKAGE_ECOSYSTEMS)} (npm:left-pad, pypi:requests@2.32.0)")
    return match[1], name, version


def package_file_version(name, filename):
    """The version in a PyPI file's name (a wheel NAME-VERSION-..., a source package NAME-VERSION.tar.gz) of the
    package NAME (normalised), or None when the file is not that package's."""
    stem = next((filename[:-len(end)] for end in PACKAGE_FILES if filename.lower().endswith(end)), None)
    if stem is None:
        return None
    fields = stem.split("-")
    for count in range(1, len(fields)):  # the name itself may hold a - (a source package's)
        if package_name("pypi", "-".join(fields[:count])) == name:
            return package_version("pypi", fields[count])
    return None


def package_request(ecosystem, path):
    """What a GET of PATH (normal_path: decoded, no query) asks ECOSYSTEM's registry for: {"ecosystem", "kind":
    "metadata" | "download", "name", "version" (None where the path names none), "form"}, or None for anything else
    (a search, a login, a file that is no package). A download is what brings code into the sandbox; a metadata
    answer is read for release dates and for whether the name exists."""
    parts = [part for part in path.split("/") if part]

    def found(kind, name, version=None, form=None):
        name = package_name(ecosystem, name)
        if not name:
            return None
        return {"ecosystem": ecosystem, "kind": kind, "name": name,
                "version": package_version(ecosystem, version) if version else None, "form": form}
    if ecosystem == "npm":
        if not parts or parts[0].startswith("-"):
            return None
        count = 2 if parts[0].startswith("@") else 1
        if len(parts) < count:
            return None
        name, rest = "/".join(parts[:count]), parts[count:]
        if not rest:
            return found("metadata", name, form="packument")
        if len(rest) == 2 and rest[0] == "-" and rest[1].lower().endswith(".tgz"):
            base, stem = parts[count - 1].lower() + "-", rest[1][:-4]
            return found("download", name, stem[len(base):] if stem.lower().startswith(base) else None, "tarball")
        return None
    if ecosystem == "pypi":
        if len(parts) == 2 and parts[0] == "simple":
            return found("metadata", parts[1], form="simple")
        if len(parts) in (3, 4) and parts[0] == "pypi" and parts[-1] == "json":
            return found("metadata", parts[1], parts[2] if len(parts) == 4 else None, "json")
        if len(parts) >= 2 and parts[0] == "packages" and parts[-1].lower().endswith(PACKAGE_FILES):
            fields = next(parts[-1][:-len(end)] for end in PACKAGE_FILES if parts[-1].lower().endswith(end)).split("-")
            if len(fields) < 2:
                return None
            if parts[-1].lower().endswith(".whl") or len(fields) == 2:
                return found("download", fields[0], fields[1], "file")
            # a source package whose name holds a -: the version is its last field
            return found("download", "-".join(fields[:-1]), fields[-1], "file")
        return None
    if ecosystem == "crates":
        if len(parts) == 3 and parts[0] == "crates" and parts[2].lower().endswith(".crate"):
            base, stem = parts[1].lower() + "-", parts[2][:-6]
            return found("download", parts[1], stem[len(base):] if stem.lower().startswith(base) else None, "crate")
        if len(parts) == 6 and parts[:3] == ["api", "v1", "crates"] and parts[5] == "download":
            return found("download", parts[3], parts[4], "crate")
        if len(parts) == 4 and parts[:3] == ["api", "v1", "crates"]:
            return found("metadata", parts[3], form="api")
        if 2 <= len(parts) <= 3 and parts[0] not in ("api", "crates"):
            name = parts[-1].lower()
            layout = ["1"] if len(name) == 1 else ["2"] if len(name) == 2 else ["3", name[0]] if len(name) == 3 \
                else [name[:2], name[2:4]]
            if [part.lower() for part in parts[:-1]] == layout:
                return found("metadata", name, form="index")
        return None
    if ecosystem == "go":
        if len(parts) >= 2 and parts[-1] == "@latest":
            return found("metadata", "/".join(parts[:-1]), form="latest")
        if len(parts) >= 3 and parts[-2] == "@v":
            module, last = "/".join(parts[:-2]), parts[-1]
            if last == "list":
                return found("metadata", module, form="list")
            if last.endswith(".info"):
                return found("metadata", module, last[:-5], "info")
            if last.endswith(".zip"):
                return found("download", module, last[:-4], "zip")
        return None
    return None


def package_time(value):
    """The seconds since the epoch of a registry's time stamp (ISO 8601: 2026-11-05T10:00:00.000Z, with or without
    an offset), or None."""
    match = PACKAGE_TIME.match(value.strip()) if isinstance(value, str) else None
    if not match:
        return None
    year, month, day, hour, minute = (int(match[index]) for index in range(1, 6))
    second = int(match[6] or 0)
    if not (1970 <= year <= 9999 and 1 <= month <= 12 and 1 <= day <= 31 and hour < 24 and minute < 60 and second < 62):
        return None
    year -= month <= 2  # days from the civil date (the proleptic Gregorian calendar)
    era = year // 400
    of_era = year - era * 400
    of_year = (153 * (month + (-3 if month > 2 else 9)) + 2) // 5 + day - 1
    days = era * 146097 + of_era * 365 + of_era // 4 - of_era // 100 + of_year - 719468
    offset = 0
    zone = (match[7] or "Z").replace(":", "")
    if zone.upper() != "Z":
        offset = (int(zone[1:3]) * 3600 + int(zone[3:5]) * 60) * (-1 if zone[0] == "-" else 1)
    return days * 86400 + hour * 3600 + minute * 60 + second - offset


def package_times(found, status, data, content_type=""):
    """What a registry's answer (STATUS, the body DATA as sent: decoded already) to the metadata request FOUND
    (package_request) tells of the package: {"versions": {version: release time or None}, "created": the first
    release's time or None, "missing": the registry does not know the name}; None when it tells nothing (an HTML
    index, an answer that is not what the registry sends, a status that is neither). Never raises."""
    ecosystem, form, name = found["ecosystem"], found.get("form"), found["name"]
    if status in (404, 410):
        # A Go client asks for every prefix of an import path (github.com/x, github.com/x/y ...): its 404s are
        # no sign of a made-up name. A version's own file missing says nothing of the name either.
        named = ecosystem != "go" and not (form == "json" and found.get("version"))
        return {"versions": {}, "created": None, "missing": True} if named else None
    if status != 200:
        return None
    versions, created = {}, None

    def take(version, stamp):
        version = package_version(ecosystem, version) if isinstance(version, str) else None
        if version is None or len(versions) >= 50000:
            return
        when = package_time(stamp)
        if when is None:
            versions.setdefault(version, None)
        elif versions.get(version) is None or when < versions[version]:
            versions[version] = when  # (a version's first file is its release)
    try:
        if ecosystem == "go" and form == "list":
            for line in data[:1 << 20].decode("utf-8", "replace").split():
                take(line, None)
        elif ecosystem == "crates" and form == "index":
            for line in data.splitlines():
                entry = json.loads(line) if line.strip() else None
                if isinstance(entry, dict):
                    take(entry.get("vers"), entry.get("pubtime"))
        else:
            if ecosystem == "pypi" and form == "simple" and "json" not in str(content_type).lower():
                return None  # the HTML index: it says no dates
            document = json.loads(data)
            if not isinstance(document, dict):
                return None
            if ecosystem == "npm":
                times = document.get("time")
                if not isinstance(times, dict):
                    # the abbreviated document (no "time"): the versions exist, their dates are not said
                    for version in list(document.get("versions") or {})[:50000] \
                            if isinstance(document.get("versions"), dict) else ():
                        take(version, None)
                else:
                    created = package_time(times.get("created"))
                    for version, stamp in times.items():
                        if version not in ("created", "modified"):
                            take(version, stamp)
            elif ecosystem == "pypi" and form == "simple":
                for entry in document.get("files") or []:
                    if isinstance(entry, dict) and isinstance(entry.get("filename"), str):
                        take(package_file_version(name, entry["filename"]), entry.get("upload-time"))
                for version in document.get("versions") or []:
                    take(version, None)
            elif ecosystem == "pypi":
                releases = document.get("releases") if isinstance(document.get("releases"), dict) else {}
                for version, files in releases.items():
                    for entry in files if isinstance(files, list) else ():
                        if isinstance(entry, dict):
                            take(version, entry.get("upload_time_iso_8601") or entry.get("upload_time"))
                info = document.get("info") if isinstance(document.get("info"), dict) else {}
                for entry in document.get("urls") or [] if not releases else []:
                    if isinstance(entry, dict):
                        take(info.get("version"), entry.get("upload_time_iso_8601") or entry.get("upload_time"))
                if not releases:
                    return {"versions": versions, "created": None, "missing": False, "partial": True}
            elif ecosystem == "crates":
                crate = document.get("crate") if isinstance(document.get("crate"), dict) else {}
                created = package_time(crate.get("created_at"))
                for entry in document.get("versions") or []:
                    if isinstance(entry, dict):
                        take(entry.get("num"), entry.get("created_at"))
            elif ecosystem == "go":
                take(document.get("Version"), document.get("Time"))
                return {"versions": versions, "created": None, "missing": False, "partial": True}
    except (ValueError, TypeError, AttributeError, RecursionError, UnicodeError):
        return None
    known = [when for when in versions.values() if when is not None]
    # The first release is the package's: PyPI lists every file with its date; crates.io's index says dates only for
    # newer releases (a package is not young because its old releases have none).
    if created is None and known and (ecosystem == "pypi" or len(known) == len(versions)):
        created = min(known)
    return {"versions": versions, "created": created, "missing": False}


def package_settings(value):
    """VALUE (a ruleset's "packages" section) checked and as it is kept: only the keys it sets; ValueError says what
    it takes."""
    days = value.get("min_age_days", 0) if isinstance(value, dict) else None
    if not isinstance(value, dict) or not value or set(value) - PACKAGE_KEYS or \
            value.get("malicious", "deny") not in PACKAGE_MALICIOUS or \
            value.get("min_age", "ask") not in PACKAGE_DECISIONS or \
            value.get("new_names", "report") not in PACKAGE_DECISIONS or isinstance(days, bool) or \
            not isinstance(days, int) or not PACKAGE_AGE_RANGE[0] <= days <= PACKAGE_AGE_RANGE[1]:
        raise ValueError(f'"packages" takes "malicious" ({", ".join(PACKAGE_MALICIOUS)}), "min_age" and "new_names" '
                         f'({", ".join(PACKAGE_DECISIONS)}) and "min_age_days" ({PACKAGE_AGE_RANGE[0]} to '
                         f'{PACKAGE_AGE_RANGE[1]}; 0: no age check)')
    return dict(value)


def package_decisions(sections, base=None):
    """The package guard's settings of a run: BASE (default PACKAGE_DEFAULTS) with every one of SECTIONS ([(who,
    "packages" section)], the rulesets' and the mode's) weighed in - the strictest decision and the longest minimum
    age win, so that no ruleset widens another; "by": who decided each key that is not the default's."""
    result, by = dict(base or PACKAGE_DEFAULTS), {}
    orders = {"malicious": PACKAGE_MALICIOUS, "min_age": PACKAGE_DECISIONS, "new_names": PACKAGE_DECISIONS}
    for who, section in sections:
        if not isinstance(section, dict):
            continue
        for key, value in section.items():
            if key == "min_age_days":
                stricter = isinstance(value, int) and not isinstance(value, bool) and value > result[key]
            else:
                order = orders.get(key, ())
                stricter = value in order and order.index(value) > order.index(result[key])
            if stricter:
                result[key], by[key] = value, str(who)
    return {**result, "by": by}


class PackageList:
    """One ecosystem's malicious packages, as the host's offline copy holds them (packages.py writes it): lines
    NAME<TAB>ADVISORY<TAB>VERSIONS sorted by their bytes, VERSIONS "*" (every version) or versions separated by
    commas. Looked up in place (mapped, a binary search): no load time, no memory of the proxy's own."""

    def __init__(self, data=b""):
        self.data = data

    @classmethod
    def open(cls, path):
        """The list in the file PATH; an empty one when it is not there or cannot be mapped."""
        import mmap
        try:
            with open(path, "rb") as stream:
                return cls(mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ))
        except (OSError, ValueError):  # (missing, unreadable, empty: nothing to map)
            return cls()

    def __len__(self):
        return len(self.data)

    def find(self, name):
        """[(advisory, versions)] of the package NAME (normalised): VERSIONS None for every version, else a set."""
        if not PACKAGE_NAME.fullmatch(name):  # (a name with a tab or a line break would match part of a line)
            return []
        data, key, found = self.data, name.encode("ascii") + b"\t", []
        low, high = 0, len(data)
        while low < high:
            middle = (low + high) // 2
            start = data.rfind(b"\n", 0, middle) + 1
            end = data.find(b"\n", start)
            end = len(data) if end < 0 else end
            if data[start:end] < key:
                low = end + 1
            else:
                high = start
        while low < len(data) and len(found) < 64:
            end = data.find(b"\n", low)
            end = len(data) if end < 0 else end
            line = data[low:end]
            if not line.startswith(key):
                break
            advisory, _, versions = line[len(key):].decode("utf-8", "replace").partition("\t")
            found.append((advisory, None if versions.strip() in ("*", "") else set(versions.strip().split(","))))
            low = end + 1
        return found


def open_package_lists(directory=None):
    """{ecosystem: PackageList} of the offline copy in DIRECTORY (PACKAGES_DIR: the launcher's mount). The proxy
    opens them before it gives up its privileges; an ecosystem without a file has an empty list."""
    directory = Path(directory) if directory is not None else PACKAGES_DIR
    return {ecosystem: PackageList.open(directory / f"{ecosystem}.list") for ecosystem in PACKAGE_ECOSYSTEMS}


class PackageGuard:
    """The package guard of one run's proxy: CONFIG is proxy.json's "packages" (package_decisions and "allow": the
    run's and the project's allow-list entries, "registries": more hosts by ecosystem), LISTS the malicious packages
    (open_package_lists)."""

    def __init__(self, config, lists=None, clock=time.time):
        config = config if isinstance(config, dict) else {}
        # The launcher's settings, each taken only as what it can be (anything else: the default).
        given = {key: config[key] for key in PACKAGE_KEYS if key in config}
        self.settings = dict(PACKAGE_DEFAULTS)
        for key, value in given.items():
            with contextlib.suppress(ValueError):
                self.settings.update(package_settings({key: value}))
        self.by = config.get("by") if isinstance(config.get("by"), dict) else {}
        # The run's decisions per kind (--decide: young-packages, new-packages), changed live by set_decided.
        self.decided = {}
        with contextlib.suppress(ValueError):
            self.decided = {key: value for key, value in decide_settings(config.get("decide") or {}).items()
                            if key in DECIDE_OF_CHECK.values()}
        days = config.get("new_name_days")
        self.new_name_days = days if isinstance(days, int) and not isinstance(days, bool) and 0 < days <= 3650 \
            else PACKAGE_NEW_NAME_DAYS
        self.registries = {**PACKAGE_REGISTRIES, **{str(host).lower(): ecosystem for host, ecosystem in
                                                    (config.get("registries") or {}).items()
                                                    if ecosystem in PACKAGE_ECOSYSTEMS}}
        self.full_metadata = config.get("npm_full_metadata", True) is not False
        self.allowed = set()
        for entry in config.get("allow") or []:
            with contextlib.suppress(ValueError):
                self.allowed.add(package_spec(entry))
        self.lists = lists if lists is not None else open_package_lists(config.get("lists"))
        self.clock, self.lock = clock, threading.Lock()
        # (reading: metadata answers kept while they pass; parsing: one of them read at a time)
        self.reading, self.parsing = threading.BoundedSemaphore(PACKAGE_READING), threading.Lock()
        self.known, self.versions, self.passed = collections.OrderedDict(), 0, collections.OrderedDict()
        # "audit": [{"name", ...settings}] - the audit rulesets' sections, which decide nothing and are recorded.
        self.audits = [{"name": str(source.get("name") or "rules"),
                        "settings": {**PACKAGE_DEFAULTS, **{key: source[key] for key in PACKAGE_KEYS if key in source}}}
                       for source in config.get("audit") or [] if isinstance(source, dict)]
        memory_part("package dates kept", lambda: self.versions)
        memory_shedder("package dates", self.forget)

    def ecosystem(self, names):
        """The ecosystem of the registry among NAMES (the server's verified name, the Host header's), or None."""
        for name in names:
            ecosystem = self.registries.get(name)
            if ecosystem:
                return ecosystem
        return None

    def malicious(self, ecosystem, name, version):
        """The advisory that lists VERSION of NAME as malicious (a version that is not known: any of the name's)."""
        for advisory, versions in self.lists.get(ecosystem, PackageList()).find(name):
            if versions is None or version is None or version in versions:
                return advisory if PACKAGE_ADVISORY.fullmatch(advisory) else "MAL-?"
        return None

    def read(self, found, status, pieces, size, headers):
        """The registry answered the metadata request FOUND with STATUS and a body of SIZE bytes (PIECES, as sent: kept
        only up to PACKAGE_METADATA_LIMIT): unpack it and keep what it says (learn), one answer at a time. What is
        worth telling of it: learn's news, or {"unread": why} for a body the guard could not read."""
        data = b""
        if status == 200:
            if size > PACKAGE_METADATA_LIMIT:
                return {"unread": "larger than the guard reads"}
            with self.parsing:
                data = self.body(b"".join(pieces), headers)
                del pieces[:]
                if data is None:
                    return {"unread": "an encoding the guard does not read"}
                return self.learn(found, status, data, header(headers, "content-type") or "")
        return self.learn(found, status, data, header(headers, "content-type") or "")

    def learn(self, found, status, data, content_type=""):
        """Keep what the registry's answer to the metadata request FOUND says (package_times); returns what is new
        to tell: {"missing": True} the first time a name is not there, {"new_name_days": N} the first time a
        package turns out younger than new_name_days, else {}."""
        told = package_times(found, status, data, content_type)
        if told is None:
            return {}
        key, now = (found["ecosystem"], found["name"]), self.clock()
        with self.lock:
            entry = self.known.pop(key, None) or {"versions": {}, "created": None, "missing": False, "told": set()}
            self.versions -= len(entry["versions"])
            if told["missing"]:
                entry["missing"] = not entry["versions"]
            else:
                entry["missing"] = False
                for version, when in told["versions"].items():
                    if when is not None or version not in entry["versions"]:
                        entry["versions"][version] = when
                if told["created"] is not None:
                    entry["created"] = told["created"] if entry["created"] is None else \
                        min(entry["created"], told["created"])
            self.known[key] = entry
            self.versions += len(entry["versions"])
            while len(self.known) > PACKAGE_NAMES or (self.versions > PACKAGE_VERSIONS and len(self.known) > 1):
                _, dropped = self.known.popitem(last=False)
                self.versions -= len(dropped["versions"])
            news = {}
            if entry["missing"] and "missing" not in entry["told"]:
                entry["told"].add("missing")
                news["missing"] = True
            days = self.days(entry["created"], now)
            if days is not None and days < self.new_name_days and "new" not in entry["told"]:
                entry["told"].add("new")
                news["new_name_days"] = days
        return news

    @staticmethod
    def days(when, now):
        """Whole days from WHEN to NOW (0 for a time ahead of this clock), or None."""
        return None if when is None else max(0, int((now - when) // 86400))

    def seen(self, ecosystem, name):
        """The proxy read a metadata answer for NAME in this run already."""
        with self.lock:
            return (ecosystem, name) in self.known

    def set_decided(self, decided):
        """The run's decisions per kind are now DECIDED ({CATEGORY: VALUE}): what passed under the old ones is judged
        again (a version that passed by "allow" is asked about once the human takes it back)."""
        decided = {key: value for key, value in decided.items() if key in DECIDE_OF_CHECK.values()}
        if decided != self.decided:
            self.decided = decided
            with self.lock:
                self.passed.clear()

    def decide(self, package, settings, decided=None):
        """(decision, check, reason, via) of SETTINGS for the facts in PACKAGE (verdict): "allow", or the strictest of
        what the checks that apply decide. DECIDED ({CATEGORY: VALUE}, the run's --decide): a finding that would be
        asked about passes ("allow") or is refused ("deny") without a question, a finding that is only recorded is
        refused by "deny"; a "deny" of the settings stays. VIA: [(category, value)] of the findings that outcome rests
        on when a decision of that kind made it ([] when the settings alone did)."""
        ecosystem, name, version = package["ecosystem"], package["name"], package.get("version")
        label = f"{ecosystem} {name}" + (f" {version}" if version else "")
        advisory = package.get("malicious")
        if advisory:
            return settings["malicious"], "malicious", (f"package guard: {label} is a known malicious package "
                                                        f"({advisory}, https://osv.dev/vulnerability/{advisory})"), []
        if package.get("allowed"):
            return "allow", None, None, []
        findings, age, limit = [], package.get("age_days"), settings["min_age_days"]
        if limit and age is not None and age < limit:
            findings.append((settings["min_age"], "min-age",
                             f"package guard: {label} was released {age} day{'' if age == 1 else 's'} ago (younger "
                             f"than {limit} days)"))
        if "new_name_days" in package:
            days = package["new_name_days"]
            findings.append((settings["new_names"], "new-name",
                             f"package guard: the package {ecosystem} {name} is only {days} "
                             f"day{'' if days == 1 else 's'} old (first released less than {self.new_name_days} days "
                             "ago): possibly a hallucinated or slopsquatted name"))
        if not findings:
            return "allow", None, None, []
        order = ("allow", *PACKAGE_DECISIONS)
        weighed = []  # (decision, check, reason, setting that decided it or None)
        for decision, check, reason in findings:
            category = DECIDE_OF_CHECK[check]
            setting = (decided or {}).get(category, "ask")
            if setting == "deny" and decision != "deny":
                decision, setting = "deny", (category, "deny")
            elif setting == "allow" and decision == "ask":
                decision, setting = "allow", (category, "allow")
            else:
                setting = None
            weighed.append((decision, check, reason, setting))
        # the strictest wins; where a decision of a kind and the settings are equally strict, the settings' is named
        decision, check, reason, setting = max(weighed, key=lambda item: (order.index(item[0]), item[3] is None))
        if decision == "allow":
            return "allow", check, reason, [item[3] for item in weighed if item[3]]
        texts = [reason] + [text.removeprefix("package guard: ") for item in weighed
                            for text in [item[2]] if item[1] != check and item[0] != "allow"]
        return decision, check, "; ".join(texts), [setting] if setting else []

    def verdict(self, found):
        """{"decision": "allow" | "report" | "ask" | "deny" | "block", "check", "reason", "package", "audit"} for
        the download FOUND. PACKAGE is what the record and the question show: {"ecosystem", "name", "version",
        "age_days" (None: the proxy saw no date for it), "malicious" (the advisory), "new_name_days", "allowed"}.
        AUDIT: what each audit ruleset's settings would decide beyond that ([{"would", "rule", "ruleset",
        "reason"}])."""
        ecosystem, name, version = found["ecosystem"], found["name"], found.get("version")
        key = (ecosystem, name, version)
        with self.lock:
            if key in self.passed:
                self.passed.move_to_end(key)
                return self.passed[key]
            entry = self.known.get((ecosystem, name))
            released = entry["versions"].get(version) if entry and version else None
            created = entry["created"] if entry else None
            if entry:
                self.known.move_to_end((ecosystem, name))
        now = self.clock()
        age, name_age = self.days(released, now), self.days(created, now)
        package = {"ecosystem": ecosystem, "name": name, "version": version, "age_days": age}
        advisory = self.malicious(ecosystem, name, version)
        if advisory:
            package["malicious"] = advisory
        if name_age is not None and name_age < self.new_name_days:
            package["new_name_days"] = name_age
        if (ecosystem, name, None) in self.allowed or (version and key in self.allowed):
            package["allowed"] = True
        decision, check, reason, via = self.decide(package, self.settings, self.decided)
        verdict = {"decision": decision, "check": check, "reason": reason, "package": package, "audit": []}
        if via:
            verdict["decided"] = [{"category": category, "setting": setting} for category, setting in via]
        order = ("allow", *PACKAGE_DECISIONS, "block")
        for source in self.audits:
            would, rule, why, _ = self.decide(package, source["settings"])
            if would != "allow" and order.index(would) > order.index(decision):
                verdict["audit"].append({"would": would, "rule": f"(packages {rule})", "ruleset": source["name"],
                                         "reason": why})
        if decision == "allow" and not verdict["audit"] and not via and (age is not None or package.get("allowed")):
            # Old enough stays old enough, and the lists do not change during a run: not judged again.
            with self.lock:
                self.passed[key] = verdict
                while len(self.passed) > 4096:
                    self.passed.popitem(last=False)
        return verdict

    def forget(self):
        """Drop the release dates kept (the memory guard's, under pressure): downloads are then judged by the
        malicious lists alone until their metadata passes again."""
        with self.lock:
            self.known.clear()
            self.passed.clear()
            self.versions = 0

    def metadata_head(self, head, found, headers):
        """HEAD of the metadata request FOUND as it goes to the registry, so that the answer says release dates
        and the proxy can read it: npm's abbreviated document has none, so the full one is asked for (the same
        request, another Accept: nothing is looked up); an answer the proxy read no dates from yet is not asked for
        conditionally (a 304 says nothing); the encoding is one the standard library decodes."""
        if found["ecosystem"] == "npm" and self.full_metadata and \
                "vnd.npm.install-v1" in (header(headers, "accept") or "").lower():
            head = re.sub(rb"(?im)^accept[ \t]*:[^\r\n]*\r\n", b"", head)
            head = head[:-2] + b"Accept: application/json\r\n\r\n"
        if not self.seen(found["ecosystem"], found["name"]):
            head = re.sub(rb"(?im)^(?:if-none-match|if-modified-since)[ \t]*:[^\r\n]*\r\n", b"", head)
        offered = [token.split(";")[0].strip() for token in (header(headers, "accept-encoding") or "").lower().split(",")]
        if any(token not in ("gzip", "identity", "deflate", "") for token in offered):
            # br, zstd: asked for gzip instead where the client takes it, else for no encoding (every client does)
            head = re.sub(rb"(?im)^accept-encoding[ \t]*:[^\r\n]*\r\n", b"", head)
            head = head[:-2] + (b"Accept-Encoding: gzip\r\n\r\n" if "gzip" in offered
                                else b"Accept-Encoding: identity\r\n\r\n")
        return head

    @staticmethod
    def body(data, headers):
        """The metadata answer DATA decoded (gzip, deflate), or None when its encoding is one the standard library
        does not read or it unpacks to more than PACKAGE_UNPACKED_LIMIT."""
        encoding = (header(headers, "content-encoding") or "identity").strip().lower()
        if encoding in ("identity", ""):
            return data
        if encoding in ("gzip", "x-gzip", "deflate"):
            with contextlib.suppress(zlib.error):
                unpacker = zlib.decompressobj(47)
                unpacked = unpacker.decompress(data, PACKAGE_UNPACKED_LIMIT)
                return None if unpacker.unconsumed_tail else unpacked
        return None


# --- DNS blocklists: names (and addresses) the human ticked lists of -------------------------------------------------
#
# `sandbox-ai dns-lists` (dns_lists.py) keeps the lists the human ticked as sorted files on the host (NAME a line; the
# lists of addresses: ADDRESS a line), which a start mounts read-only at DNS_LISTS_DIR - for the proxy and the DNS stub
# alone, hidden from the agent. Both search them in place (mapped, a binary search: no load time, no memory of their
# own, a million names are no cost). A name on a ticked list - or below a name on it - is refused: the stub answers no
# address, the proxy refuses the connection (the TLS server name, the Host of plain HTTP), the reason "on the DNS
# blocklist NAME (CATEGORY)". Only the human's own exceptions pass (the "allow" of proxy.json: `dns-lists allow` and
# the hosts the start names with --allow-host): no allow rule, no question, no certificate. Every refusal is a record
# with "dns_list" (the list, its category, the name, who asked, how many times): the connection log's, or the
# supervisor's egress-denied.jsonl - the safeguard "dns-list" (safeguards.py) shows them.
DNS_LISTS_DIR = Path("/sandbox/dns-lists")
DNS_LISTS_MAX = 64
DNS_LIST_FILE = LazyRegex(r"[a-z0-9][a-z0-9-]{0,63}\.list")
DNS_HIT_KEYS = 4096        # the (name, list, asker, way) counts a run keeps


def dns_parents(name):
    """NAME and the names above it that keep a dot: a.b.example.com, b.example.com, example.com."""
    parts = name.split(".")[-24:]
    return [".".join(parts[index:]) for index in range(max(1, len(parts) - 1))]


def dns_hit_due(count):
    """The hits told one by one: the 1st, 10th, 100th ... (the connection log has every refusal; the safeguard's
    records stay few for a name asked in a loop)."""
    return count > 0 and count == 10 ** (len(str(count)) - 1)


class DnsList:
    """One DNS blocklist as the host's copy holds it: lines NAME (or ADDRESS) sorted by their bytes. Searched in
    place (mapped, a binary search): no load time, no memory of the proxy's own."""

    def __init__(self, data=b""):
        self.data = data

    @classmethod
    def open(cls, path):
        """The list in the file PATH; an empty one when it is not there or cannot be mapped."""
        import mmap
        try:
            with open(path, "rb") as stream:
                return cls(mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ))
        except (OSError, ValueError):  # (missing, unreadable, empty: nothing to map)
            return cls()

    def __len__(self):
        return len(self.data)

    def has(self, key):
        """KEY (bytes: a name or an address, without a line break) is a line of the list."""
        data = self.data
        if not key or b"\n" in key or not len(data):
            return False
        low, high = 0, len(data)
        while low < high:
            middle = (low + high) // 2
            start = data.rfind(b"\n", 0, middle) + 1
            end = data.find(b"\n", start)
            end = len(data) if end < 0 else end
            if data[start:end] < key:
                low = end + 1
            else:
                high = start
        end = data.find(b"\n", low)
        return data[low:len(data) if end < 0 else end] == key

    def matches(self, name):
        """The entry that holds NAME - the name itself or a name above it - or None."""
        for candidate in dns_parents(name):
            with contextlib.suppress(UnicodeEncodeError):
                if self.has(candidate.encode("ascii")):
                    return candidate
        return None


class DnsBlocklists:
    """The DNS blocklists of one run: CONFIG is proxy.json's (and config.json's) "dns_lists" - {"lists": [{"id",
    "name", "category", "kind", "file"}], "allow": [names that pass anyway], "asker": "agent" | "MCP server NAME" |
    "service NAME"} - the files in DIRECTORY (DNS_LISTS_DIR). Opened before the proxy gives up its privileges."""

    def __init__(self, config, directory=None):
        config = config if isinstance(config, dict) else {}
        directory = Path(directory) if directory is not None else Path(config.get("directory") or DNS_LISTS_DIR)
        self.names, self.addresses = [], []
        for entry in (config.get("lists") if isinstance(config.get("lists"), list) else [])[:DNS_LISTS_MAX]:
            if not isinstance(entry, dict) or not DNS_LIST_FILE.fullmatch(str(entry.get("file", ""))):
                continue
            meta = {"list": str(entry.get("id", ""))[:64], "list_name": str(entry.get("name", ""))[:80],
                    "category": str(entry.get("category", ""))[:40]}
            opened = DnsList.open(directory / entry["file"])
            if len(opened):
                (self.addresses if entry.get("kind") == "ip" else self.names).append((meta, opened))
        self.allowed = {str(name).lower().rstrip(".") for name in config.get("allow") or [] if isinstance(name, str)}
        # The names a start's --allow-host gave: that very name only, not the names below it (review 2026-12-02 r4-4)
        self.exact = {str(name).lower().rstrip(".") for name in config.get("allow_exact") or [] if isinstance(name, str)}
        asker = config.get("asker")
        self.asker = printable_text(asker, 80) if isinstance(asker, str) and asker else "agent"
        self.counts, self.lock = {}, threading.Lock()

    def __bool__(self):
        return bool(self.names or self.addresses)

    def excepted(self, name):
        """NAME is one the human lets pass (`dns-lists allow`: or below one) or one a start named exactly."""
        return any(candidate in self.allowed for candidate in dns_parents(name)) or name in self.allowed or \
            name in self.exact

    def find(self, name):
        """{"list", "list_name", "category", "matched"} of the first ticked list that holds the host NAME (looked at as
        a name: no address, no port), or None - and None for a name that is an exception."""
        name = str(name or "").lower().rstrip(".")
        if not self.names or not name or len(name) > 253 or self.excepted(name) or maybe_address(name):
            return None
        for meta, opened in self.names:
            matched = opened.matches(name)
            if matched:
                return {**meta, "matched": matched}
        return None

    def find_address(self, address):
        """The same for an ADDRESS (text) on a list of addresses."""
        if not self.addresses or not address:
            return None
        with contextlib.suppress(ValueError):
            text = str(ipaddress.ip_address(str(address).strip("[]")))
            for meta, opened in self.addresses:
                if opened.has(text.encode("ascii")):
                    return {**meta, "matched": text}
        return None

    @staticmethod
    def reason(found):
        return f"on the DNS blocklist {found['list_name'] or found['list']} ({found['category']})"

    def hit(self, found, host, way):
        """Count one refusal of HOST by the list FOUND (WAY: sni, host, address, dns) and return the record's
        "dns_list" entry: its "hits" the number so far, which only a power of ten tells (dns_hit_due)."""
        key = (host, found["list"], way)
        with self.lock:
            if key not in self.counts and len(self.counts) >= DNS_HIT_KEYS:
                key = ("(other names)", found["list"], way)
            count = self.counts[key] = self.counts.get(key, 0) + 1
        return {"list": found["list"], "list_name": found["list_name"], "category": found["category"],
                "host": printable_text(host, 253), "matched": found["matched"], "asker": self.asker, "via": way,
                "hits": count}

    def refusal(self, found, host, way):
        """{"reason", "dns_list", "ruleset"}: what a refused connection's record carries."""
        entry = self.hit(found, host, way)
        return {"reason": self.reason(found), "dns_list": entry, "ruleset": DNS_LIST_RULESET}


DNS_LIST_RULESET = "dns-blocklist"  # the "ruleset" of a connection the lists refused


# Connections the proxy serves at once (security review SAI-12). Each is a thread of the proxy, which shares the run's
# process limit with the supervisor and the agent, and up to four descriptors; it may wait a second for its first
# bytes, 30 s for its server, or for the human's answer. Every process of the sandbox can open them in a loop: one
# more than this is reset at once - before a thread, a lookup or a question is made for it - and said in the
# connection log at most every PROXY_REFUSED_SECONDS (with how many). Far above what an agent, a package manager and
# a browser hold together.
PROXY_CONNECTIONS = 512
PROXY_REFUSED_SECONDS = 10
# Of those, PROXY_RESERVED only for the run's named destinations (ProxyServer.reserved_for: an allowed name's address
# on 443 - the model provider's among them -, --allow-tcp, a host port, an address released for a name): a scan of an
# allowed range can never take the model's connection's place (review r2, finding 5). And one destination address
# holds PROXY_PER_ADDRESS at most (a named one excepted): a scan of one host leaves the rest to the others.
PROXY_RESERVED = 32
PROXY_PER_ADDRESS = 256


RACY_NS = 2_000_000_000  # a file read less than this after it was written may be written again with the same time


def written_anew(path, seen):
    """The stamp to keep for PATH when it is to be read (again) now, None when it is as it was at the read SEEN (the
    stamp kept then, None: never read). The supervisor writes such a file anew and renames it into place; its mtime
    alone does not tell two writes apart that come within one tick of a coarse clock (Linux before 6.13: 4 ms at
    HZ 250) - a reader that kept the first had the older content until the next change (an allow-list without the
    destination just allowed for the run: refused, every later try too). So the inode and size count too, and a file
    read less than RACY_NS after it was written is read again (as Git treats a racily clean index entry)."""
    info = path.stat()
    key = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
    if seen is not None and tuple(seen[:4]) == key and seen[4] - info.st_mtime_ns >= RACY_NS:
        return None
    return (*key, time.time_ns())


PROXY_POOL_IDLE = 30.0  # seconds an idle upstream connection is kept for the next connection of the agent
PROXY_POOL_KEYS = 8  # servers (address, port, name) with an idle connection kept, at most
PROXY_POOL_PER_KEY = 2  # idle connections of one server
PROXY_SESSIONS = 128  # servers whose TLS session is kept for resumption
ACCEPT_STOP_WAIT = 5.0  # seconds ProxyServer.close waits for the accept loops of the listeners it shuts down


def pool_alive(sock):
    """True if the idle TLS connection SOCK is still open and quiet: a read finds nothing (TLS 1.3 session tickets are
    taken by it without a byte of data), not a close, not data nobody asked for. SOCK is left blocking."""
    import ssl
    try:
        sock.setblocking(False)
        try:
            sock.recv(1)
        except (ssl.SSLWantReadError, ssl.SSLWantWriteError, BlockingIOError):
            return True
        return False  # closed (b""), or the server spoke unasked
    except (OSError, ValueError):
        return False
    finally:
        with contextlib.suppress(OSError, ValueError):
            sock.setblocking(True)

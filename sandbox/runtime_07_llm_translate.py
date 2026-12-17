# Part 7 of 15 of sandbox/runtime.py: not a module. runtime.py runs it in its own namespace (run_part),
# after the part before it and before the part after it, so that the names are the ones of runtime.py.
# --- API translation: Claude Code and Codex on a server that has Chat Completions only ----------------------------------
#
# Claude Code speaks the Anthropic Messages API and Codex the OpenAI Responses API; many servers (Mistral, a plain
# OpenAI-compatible gateway, a vLLM without /v1/messages ...) have neither, only POST /v1/chat/completions. For such a
# server the relay translates, both ways, so that every agent works with every --llm server: the agent's request
# (after the loop guard and the parameters changed it as they do for the agent's own API) becomes a Chat Completions
# request at the server's /v1/chat/completions, and the server's answer - streamed or not, or an error - becomes the
# agent's API's own: Messages events (message_start, content_block_start/delta/stop, message_delta, message_stop, ping)
# or Responses events (response.created, response.output_item.added/done, response.output_text.delta,
# response.function_call_arguments.delta, response.completed). The proxy entry's "translate" ({"messages": bool,
# "responses": bool}) says for which API a start translates (llm.translation: the server has the native one, or the
# user chose --translate always/never); "lacks" ({model: [features]}) what the server's listing says a model cannot
# do, "reasons" the models that reason. What the server cannot do is said in the agent's own error shape
# (LlmXlateRefused), never dropped silently: an image for a model that reads none, a document, a server's own tool
# (web search) the model was told it has. What is left out on purpose (an earlier turn's thinking blocks, cache
# controls, metadata, the tools of a type a Chat Completions server has no counterpart for) is in the record
# (entry["llm_translate"]) and in the traffic log.
LLM_XLATE_POLICIES = ("auto", "always", "never")
LLM_XLATE_ERROR_TYPES = {400: "invalid_request_error", 401: "authentication_error", 402: "billing_error",
                         403: "permission_error", 404: "not_found_error", 408: "timeout_error",
                         413: "request_too_large", 422: "invalid_request_error", 429: "rate_limit_error",
                         529: "overloaded_error"}
LLM_XLATE_FINISH = {"stop": "end_turn", "length": "max_tokens", "tool_calls": "tool_use", "function_call": "tool_use",
                    "content_filter": "refusal", "eos": "end_turn", "end_turn": "end_turn"}
LLM_XLATE_CONTEXT = LazyRegex(r"context[ _]length|context window|maximum context|too many tokens|"
                              r"exceeds? the (?:model'?s )?(?:max(?:imum)? )?(?:context|token)|prompt is too long|"
                              r"input is too long|reduce the length", re.I)
LLM_XLATE_COUNTS = LazyRegex(r"(\d[\d,]{2,})\D{1,40}?(\d[\d,]{2,})")
LLM_XLATE_LIMIT = 16 << 20       # a line or document longer than this passes untranslated (no answer is)
LLM_XLATE_IDS = 4096             # tool calls of one answer followed at most
LLM_XLATE_MEMORY = 32            # conversations the Responses translation keeps for previous_response_id
LLM_XLATE_MEMORY_BYTES = 256 << 20   # ... and at most this many bytes of them (the oldest go first; one larger is not kept)
LLM_XLATE_TOTAL = 256 << 20      # bytes of one answer's stream the relay translates: a server that never ends is a failure
LLM_XLATE_EFFORT = ((2048, "low"), (8192, "medium"))   # a thinking budget up to it: that effort (else "high")
LLM_XLATE_CUSTOM = "input"       # the one string parameter a Codex freeform (custom) tool becomes a function with


class LlmXlateRefused(Exception):
    """A request the relay cannot make a Chat Completions request of: the feature (images, documents, a server tool)
    the model server has nothing for. The text is what the agent reads."""

    def __init__(self, feature, text):
        super().__init__(text)
        self.feature, self.text = feature, text


def llm_translation(entry, api):
    """Whether requests of API ("messages" or "responses") to the --llm endpoint ENTRY are translated to Chat
    Completions: the start's choice (llm.translation) in proxy.json's "translate"."""
    translate = entry.get("translate") if isinstance(entry, dict) else None
    return isinstance(translate, dict) and translate.get(api) is True and api in ("messages", "responses")


def llm_xlate_path(path, entry=None):
    """PATH (a request target) of the agent's API as the server's Chat Completions path: ".../messages" and
    ".../responses" become ".../chat/completions", the query (Claude Code's ?beta=true) dropped; None for any other
    path (count_tokens ...). ENTRY (the --llm entry) with "no_v1" (the server's base has no /v1: --no-v1): Claude Code's
    ".../v1/messages" is the server's ".../chat/completions"."""
    stripped = (path or "").partition("?")[0].rstrip("/")
    for tail in ("/messages", "/responses"):
        if stripped.endswith(tail):
            base = stripped[:-len(tail)]
            if tail == "/messages" and isinstance(entry, dict) and entry.get("no_v1") and base.endswith("/v1"):
                base = base[:-3]
            return base + "/chat/completions"
    return None


def llm_xlate_head(head, path):
    """HEAD (a request's head, ending in a blank line) with the target of its request line replaced by PATH."""
    first, _, rest = head.partition(b"\r\n")
    parts = first.split(b" ")
    if len(parts) != 3:
        return head
    parts[1] = path.encode("latin-1", "replace")
    return b" ".join(parts) + b"\r\n" + rest


def llm_xlate_credentials(head):
    """HEAD (a request head) as a Chat Completions server reads it: the Anthropic headers (anthropic-version,
    anthropic-beta ...) gone, and a key in x-api-key (a Claude Code with ANTHROPIC_API_KEY) a Bearer token."""
    lines, key, bearer = head[:-4].split(b"\r\n"), None, False
    kept = [lines[0]]
    for line in lines[1:]:
        name, _, value = line.partition(b":")
        name = name.strip().lower()
        if name.startswith(b"anthropic-"):
            continue
        if name == b"x-api-key":
            key = value.strip()
            continue
        bearer = bearer or name == b"authorization"
        kept.append(line)
    if key and not bearer:
        kept.append(b"Authorization: Bearer " + key)
    return b"\r\n".join(kept) + b"\r\n\r\n"


def llm_xlate_reply(status, body, headers=(), content_type="application/json"):
    """The HTTP answer the relay gives in the server's place (a request it could not translate, a token count, an
    error in the agent's own shape): STATUS, BODY (bytes), HEADERS ([(name, value)]) beside the type and length."""
    import http.client
    reason = http.client.responses.get(status, "Error" if status >= 400 else "OK")
    extra = b"".join(f"{name}: {value}\r\n".encode("latin-1", "replace") for name, value in headers
                     if "\r" not in f"{name}{value}" and "\n" not in f"{name}{value}")
    return (f"HTTP/1.1 {status} {reason}\r\nContent-Type: {content_type}\r\n".encode("latin-1", "replace") + extra +
            b"Content-Length: %d\r\n\r\n" % len(body) + body)


def llm_xlate_json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def llm_xlate_list(value):
    """VALUE as a list (a server's field that should be one: tool_calls) - anything else is none."""
    return value if isinstance(value, list) else []


def llm_xlate_text(value, joiner="\n"):
    """The text of a content VALUE (a string, or blocks/parts with a "text"): its text pieces joined."""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return joiner.join(part if isinstance(part, str) else part["text"] for part in value
                           if isinstance(part, str) or (isinstance(part, dict) and isinstance(part.get("text"), str)))
    return ""


def llm_xlate_count(document):
    """An estimate of the tokens of a request DOCUMENT (the text it holds: about 3.5 characters a token): what the
    Messages API's count_tokens answers, and the input of an answer whose server reported none."""
    try:
        size = len(json.dumps(document, ensure_ascii=False, default=str)) if document else 0
    except (TypeError, ValueError, RecursionError):
        size = 0
    return int(size / 3.5) + 1 if size else 0


class LlmXlateMemory:
    """The conversations of the Responses translation, by response id: a request that names a previous_response_id
    (a client that sends the new items only) gets that conversation's messages in front of its own. The last
    LLM_XLATE_MEMORY are kept, in memory; an id it does not know is an error the client reads (HTTP 404)."""

    def __init__(self):
        self.items, self.lock, self.size = collections.OrderedDict(), threading.Lock(), 0

    def get(self, ident):
        with self.lock:
            found = self.items.get(ident)
        return json.loads(found) if found is not None else None

    def put(self, ident, messages):
        """Keep MESSAGES (as JSON text: a third of the memory of the objects) under IDENT; the oldest go beyond
        LLM_XLATE_MEMORY conversations or LLM_XLATE_MEMORY_BYTES, and one larger than that alone is not kept (the client is
        told to send the whole conversation)."""
        text = json.dumps(messages, ensure_ascii=False, separators=(",", ":"))
        with self.lock:
            self.size -= len(self.items.pop(ident, ""))
            if len(text) > LLM_XLATE_MEMORY_BYTES:
                return
            self.items[ident] = text
            self.size += len(text)
            while len(self.items) > LLM_XLATE_MEMORY or self.size > LLM_XLATE_MEMORY_BYTES:
                self.size -= len(self.items.popitem(last=False)[1])


class LlmXlate:
    """The request side of the translation: static helpers of llm_xlate_request."""

    @staticmethod
    def sampling(document, chat, entry):
        """The agent's sampling fields (temperature, top_p, top_k ..., max tokens) in CHAT, those the server's kind
        takes on Chat Completions (entry "sent"); llama.cpp's own ones, which a foreign API carries in "extra_params",
        are top-level fields again."""
        allowed = set((entry.get("sent") or {}).get("chat") or ("temperature", "top_p", "max_tokens", "seed",
                                                                 "presence_penalty", "frequency_penalty"))
        for key in ("temperature", "top_p", "top_k", "seed", "presence_penalty", "frequency_penalty"):
            value = document.get(key)
            if key in allowed and isinstance(value, (int, float)) and not isinstance(value, bool):
                chat[key] = value
        nested = document.get("extra_params")
        for key, value in (nested.items() if isinstance(nested, dict) else ()):
            if key in allowed and key not in chat:
                chat[key] = value
        limit = document.get("max_tokens", document.get("max_output_tokens"))
        if isinstance(limit, int) and not isinstance(limit, bool) and limit > 0:
            field = "max_completion_tokens" if entry.get("host") == "api.openai.com" else "max_tokens"
            chat[field] = limit

    @staticmethod
    def reasoning(chat, entry, model, effort=None, budget=None):
        """The agent's wish for thinking (Messages: thinking.budget_tokens; Responses: reasoning.effort) as the field
        the server takes, for a model its listing says reasons; the wish ignored (False) for any other."""
        if effort is None and isinstance(budget, int) and not isinstance(budget, bool) and budget > 0:
            effort = next((word for limit, word in LLM_XLATE_EFFORT if budget <= limit), "high")
        if effort not in ("minimal", "low", "medium", "high"):
            return effort is None
        if model not in (entry.get("reasons") or ()):
            return False
        if entry.get("provider") == "openrouter":
            chat["reasoning"] = {"effort": effort}
        else:
            chat["reasoning_effort"] = effort
        return True

    @staticmethod
    def stream(document, chat, entry):
        """The stream flag, and the usage of a streamed answer asked for (stream_options.include_usage: the answer
        says its tokens only then; OpenRouter says its cost with usage.include; Mistral's streams carry the usage
        and its API refuses an option it does not know)."""
        if document.get("stream") is True:
            chat["stream"] = True
            if entry.get("provider") != "mistral":
                chat["stream_options"] = {"include_usage": True}
        if entry.get("provider") == "openrouter":
            chat["usage"] = {"include": True}

    @staticmethod
    def image(url, media_type=None, data=None):
        """A chat image part: URL, or a data URL of the base64 DATA."""
        if data is not None:
            url = f"data:{media_type or 'image/png'};base64,{data}"
        return {"type": "image_url", "image_url": {"url": url}}

    @staticmethod
    def user_content(parts):
        """A chat user message's content: one string when it is all text, else the parts."""
        if all(part["type"] == "text" for part in parts):
            return "\n\n".join(part["text"] for part in parts)
        return parts

    @staticmethod
    def model_lacks(entry, model, feature):
        return feature in ((entry.get("lacks") or {}).get(model) or ())

    @staticmethod
    def schema(parameters):
        """A tool's JSON schema as a chat function's parameters: an object schema even when the agent gave none."""
        if not isinstance(parameters, dict) or not parameters:
            return {"type": "object", "properties": {}}
        return parameters

    @staticmethod
    def tool_choice(chat, choice, parallel=None):
        if not chat.get("tools"):
            return
        if choice in ("auto", "none", "required"):
            chat["tool_choice"] = choice
        elif isinstance(choice, dict):
            kind, name = choice.get("type"), choice.get("name") or (choice.get("function") or {}).get("name")
            if kind == "any":
                chat["tool_choice"] = "required"
            elif kind == "none":
                chat["tool_choice"] = "none"
            elif kind == "auto":
                chat["tool_choice"] = "auto"
            elif isinstance(name, str) and name:
                chat["tool_choice"] = {"type": "function", "function": {"name": name}}
        if parallel is False:
            chat["parallel_tool_calls"] = False

    @classmethod
    def messages(cls, document, entry, info):
        """The Messages API request DOCUMENT as a Chat Completions request; INFO collects what was left out."""
        model = document.get("model") if isinstance(document.get("model"), str) else ""
        chat = {"model": model, "messages": []}
        system = document.get("system")
        text = llm_xlate_text(system, "\n\n") if system else ""
        if text.strip():
            chat["messages"].append({"role": "system", "content": text})
        items = document.get("messages")
        items = items if isinstance(items, list) else []
        last_answer = max((i for i, m in enumerate(items) if isinstance(m, dict) and m.get("role") == "assistant"),
                          default=-1)
        sees = not cls.model_lacks(entry, model, "images")
        mistral = entry.get("provider") == "mistral"
        for number, message in enumerate(items):
            if not isinstance(message, dict):
                continue
            role, content = message.get("role"), message.get("content")
            blocks = [{"type": "text", "text": content}] if isinstance(content, str) else \
                [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []
            fresh = number > last_answer  # the turn the agent is in: an image it cannot be read is an error there
            if role == "assistant":
                texts, calls = [], []
                for block in blocks:
                    kind = block.get("type")
                    if kind == "text":
                        if block.get("text"):
                            texts.append(block["text"])
                    elif kind == "tool_use":
                        calls.append({"id": str(block.get("id") or ""), "type": "function", "function": {
                            "name": str(block.get("name") or ""),
                            "arguments": llm_xlate_json(block.get("input") if isinstance(block.get("input"), dict)
                                                        else {})}})
                    elif kind in ("thinking", "redacted_thinking"):
                        info["thinking_dropped"] = info.get("thinking_dropped", 0) + 1
                    else:
                        raise LlmXlateRefused(str(kind), f"sandbox-ai: an earlier answer holds a {kind} block, which "
                                              "a Chat Completions server has no place for")
                entry_message = {"role": "assistant", "content": "\n".join(texts)}
                if calls:
                    entry_message["tool_calls"] = calls
                if entry_message["content"] or calls:
                    chat["messages"].append(entry_message)
                continue
            parts, tools, seen = [], [], []
            for block in blocks:
                kind = block.get("type")
                if kind == "text":
                    if block.get("text"):
                        parts.append({"type": "text", "text": block["text"]})
                elif kind == "image":
                    image = cls.message_image(block, sees, fresh, model, info)
                    if image is not None:
                        parts.append(image)
                    else:
                        parts.append({"type": "text", "text": "[an image was here: this model does not read images]"})
                elif kind == "tool_result":
                    pieces, here = [], []
                    inner = block.get("content")
                    for part in [{"type": "text", "text": inner}] if isinstance(inner, str) else \
                            [p for p in inner if isinstance(p, dict)] if isinstance(inner, list) else []:
                        if part.get("type") == "text" and isinstance(part.get("text"), str):
                            pieces.append(part["text"])
                        elif part.get("type") == "image":
                            image = cls.message_image(part, sees, fresh, model, info)
                            if image is not None:
                                here.append(image)
                            else:
                                pieces.append("[an image was here: this model does not read images]")
                        else:
                            info.setdefault("blocks_left_out", []).append(str(part.get("type")))
                    tools.append({"role": "tool", "tool_call_id": str(block.get("tool_use_id") or ""),
                                  "content": "\n".join(pieces)})
                    seen += here
                elif kind == "document":
                    source = block.get("source") if isinstance(block.get("source"), dict) else {}
                    if source.get("type") == "text" and isinstance(source.get("data"), str):
                        parts.append({"type": "text", "text": source["data"]})
                    else:
                        raise LlmXlateRefused("documents", "sandbox-ai: the request holds a document (a PDF or a "
                                              "file block), which a Chat Completions server does not read; "
                                              "send its text instead")
                else:
                    raise LlmXlateRefused(str(kind), f"sandbox-ai: the request holds a {kind} block, which a Chat "
                                          "Completions server has no place for")
            chat["messages"].extend(tools)
            if seen:
                chat["messages"].append({"role": "user", "content": [
                    {"type": "text", "text": "Images from the tool results above:"}, *seen]})
            if parts:
                if mistral and tools and all(part["type"] == "text" for part in parts):
                    # (Mistral takes no user message right after a tool message: the text goes into the result)
                    tools[-1]["content"] = (tools[-1]["content"] + "\n\n" if tools[-1]["content"] else "") + \
                        "\n\n".join(part["text"] for part in parts)
                else:
                    chat["messages"].append({"role": "user", "content": cls.user_content(parts)})
        merged = []
        for message in chat["messages"]:
            if merged and message["role"] == "user" == merged[-1]["role"] and isinstance(message["content"], str) \
                    and isinstance(merged[-1]["content"], str):
                merged[-1]["content"] += "\n\n" + message["content"]  # (an earlier answer of only thinking was left out)
            else:
                merged.append(message)
        chat["messages"] = merged
        tools = []
        for tool in document.get("tools") if isinstance(document.get("tools"), list) else []:
            if not isinstance(tool, dict):
                continue
            if tool.get("type") not in (None, "custom") or not isinstance(tool.get("name"), str):
                info.setdefault("left_out", []).append(str(tool.get("name") or tool.get("type")))
                if isinstance(document.get("tool_choice"), dict) and document["tool_choice"].get("name") == tool.get("name"):
                    raise LlmXlateRefused("server tools", f"sandbox-ai: the request forces the tool "
                                          f"{tool.get('name')} ({tool.get('type')}), which only Anthropic's own API "
                                          "runs; a Chat Completions server has no such tool")
                continue
            function = {"name": tool["name"], "parameters": cls.schema(tool.get("input_schema"))}
            if isinstance(tool.get("description"), str) and tool["description"]:
                function["description"] = tool["description"]
            tools.append({"type": "function", "function": function})
        if tools:
            chat["tools"] = tools
            choice = document.get("tool_choice")
            cls.tool_choice(chat, choice, False if isinstance(choice, dict) and choice.get("disable_parallel_tool_use")
                            else None)
        cls.sampling(document, chat, entry)
        stops = document.get("stop_sequences")
        if isinstance(stops, list) and stops:
            chat["stop"] = [stop for stop in stops if isinstance(stop, str)]
        thinking = document.get("thinking")
        if isinstance(thinking, dict) and thinking.get("type") in ("enabled", "adaptive") and \
                not cls.reasoning(chat, entry, model, budget=thinking.get("budget_tokens") or 1 << 30):
            info.setdefault("ignored", []).append("thinking")
        form = (document.get("output_config") or {}).get("format") if isinstance(document.get("output_config"), dict) \
            else None
        if isinstance(form, dict) and form.get("type") == "json_schema" and isinstance(form.get("schema"), dict):
            chat["response_format"] = {"type": "json_schema", "json_schema": {
                "name": "answer", "schema": form["schema"], "strict": True}}
        cls.stream(document, chat, entry)
        for key in ("metadata", "service_tier", "context_management", "mcp_servers", "container"):
            if key in document:
                info.setdefault("ignored", []).append(key)
        return chat

    @staticmethod
    def message_image(block, sees, fresh, model, info):
        """The chat image part of a Messages image BLOCK, or None for a model that reads none (an error when the image
        is in the turn the agent is in: the agent hears of it at once; an earlier turn's image is a note in text)."""
        source = block.get("source") if isinstance(block.get("source"), dict) else {}
        if not sees:
            if fresh:
                raise LlmXlateRefused("images", f"sandbox-ai: the model {model or 'of this server'} does not read "
                                      "images (the server's listing says so); the request holds one")
            info["images_dropped"] = info.get("images_dropped", 0) + 1
            return None
        if source.get("type") == "base64" and isinstance(source.get("data"), str):
            return LlmXlate.image(None, source.get("media_type"), source["data"])
        if source.get("type") == "url" and isinstance(source.get("url"), str):
            return LlmXlate.image(source["url"])
        raise LlmXlateRefused("images", "sandbox-ai: the request holds an image this relay cannot pass on")

    @classmethod
    def responses(cls, document, entry, info, memory=None):
        """The Responses API request DOCUMENT as a Chat Completions request; the names of its freeform tools are
        INFO["custom"]."""
        model = document.get("model") if isinstance(document.get("model"), str) else ""
        chat = {"model": model, "messages": []}
        before = document.get("previous_response_id")
        if isinstance(before, str) and before:
            kept = memory.get(before) if memory is not None else None
            if kept is None:
                raise LlmXlateRefused("previous_response_id", f"sandbox-ai: the response {before} is not known to "
                                      "this relay (it keeps the last conversations of this run only): send the "
                                      "whole conversation as input")
            chat["messages"] = kept
        instructions = document.get("instructions")
        if isinstance(instructions, str) and instructions.strip():
            first = chat["messages"][0] if chat["messages"] else None
            if isinstance(first, dict) and first.get("role") == "system":
                first["content"] = instructions  # (the conversation kept holds its system prompt already)
            else:
                chat["messages"].insert(0, {"role": "system", "content": instructions})
        items = document.get("input")
        items = [{"type": "message", "role": "user", "content": items}] if isinstance(items, str) else \
            items if isinstance(items, list) else []
        sees = not cls.model_lacks(entry, model, "images")
        custom = {t["name"] for t in document.get("tools") or [] if isinstance(t, dict) and t.get("type") == "custom"
                  and isinstance(t.get("name"), str)}
        info["custom"] = sorted(custom)
        mistral = entry.get("provider") == "mistral"
        last = max((i for i, m in enumerate(items) if isinstance(m, dict) and (m.get("role") == "assistant" or str(
            m.get("type")).endswith("_call"))), default=-1)

        def assistant():
            """The assistant message the next call or text joins: the last message when it is the model's."""
            tail = chat["messages"][-1] if chat["messages"] else None
            if tail is None or tail.get("role") != "assistant":
                tail = {"role": "assistant", "content": ""}
                chat["messages"].append(tail)
            return tail

        def parts_of(content, fresh):
            pieces = []
            for part in [{"type": "input_text", "text": content}] if isinstance(content, str) else \
                    [p for p in content if isinstance(p, dict)] if isinstance(content, list) else []:
                kind = part.get("type")
                if kind in ("input_text", "output_text", "text") and isinstance(part.get("text"), str):
                    if part["text"]:
                        pieces.append({"type": "text", "text": part["text"]})
                elif kind == "input_image" and isinstance(part.get("image_url"), (str, dict)):
                    url = part["image_url"] if isinstance(part["image_url"], str) else part["image_url"].get("url")
                    if not sees:
                        if fresh:
                            raise LlmXlateRefused("images", f"sandbox-ai: the model {model or 'of this server'} does "
                                                  "not read images (the server's listing says so); the request "
                                                  "holds one")
                        info["images_dropped"] = info.get("images_dropped", 0) + 1
                        pieces.append({"type": "text", "text": "[an image was here: this model does not read images]"})
                    elif isinstance(url, str):
                        pieces.append(cls.image(url))
                elif kind == "refusal" and isinstance(part.get("refusal"), str):
                    pieces.append({"type": "text", "text": part["refusal"]})
                elif kind in ("input_file", "file"):
                    raise LlmXlateRefused("documents", "sandbox-ai: the request holds a file, which a Chat "
                                          "Completions server does not read; send its text instead")
            return pieces

        for number, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            kind = item.get("type") or ("message" if "role" in item else None)
            fresh = number > last
            if kind == "message":
                role = item.get("role")
                pieces = parts_of(item.get("content"), fresh)
                if role == "assistant":
                    if pieces:
                        message = assistant()
                        message["content"] = (message["content"] + "\n" if message["content"] else "") + \
                            "\n".join(part["text"] for part in pieces if part["type"] == "text")
                else:
                    if pieces:
                        chat["messages"].append({"role": "system" if role in ("developer", "system") else "user",
                                                 "content": cls.user_content(pieces) if role == "user" else
                                                 "\n\n".join(p["text"] for p in pieces if p["type"] == "text")})
            elif kind in ("function_call", "custom_tool_call"):
                arguments = item.get("arguments") if kind == "function_call" else \
                    llm_xlate_json({LLM_XLATE_CUSTOM: item.get("input") if isinstance(item.get("input"), str) else ""})
                message = assistant()
                message.setdefault("tool_calls", []).append({
                    "id": str(item.get("call_id") or item.get("id") or ""), "type": "function", "function": {
                        "name": str(item.get("name") or ""), "arguments": arguments if isinstance(arguments, str)
                        else llm_xlate_json(arguments or {})}})
            elif kind in ("function_call_output", "custom_tool_call_output"):
                output = item.get("output")
                images = []
                if isinstance(output, list):
                    texts = []
                    for part in output:
                        if isinstance(part, dict) and part.get("type") == "input_image":
                            images += parts_of([part], fresh)
                        elif isinstance(part, dict) and isinstance(part.get("text"), str):
                            texts.append(part["text"])
                    output = "\n".join(texts)
                elif isinstance(output, dict):
                    output = output.get("content") if isinstance(output.get("content"), str) else llm_xlate_json(output)
                chat["messages"].append({"role": "tool", "tool_call_id": str(item.get("call_id") or ""),
                                         "content": output if isinstance(output, str) else ""})
                if images:
                    chat["messages"].append({"role": "user", "content": [
                        {"type": "text", "text": "Images from the tool results above:"}, *images]})
            elif kind == "reasoning":
                info["reasoning_dropped"] = info.get("reasoning_dropped", 0) + 1
            else:
                info.setdefault("items_left_out", []).append(str(kind))
        if mistral:  # (no user message right after a tool message at Mistral: its text goes into the result)
            merged = []
            for message in chat["messages"]:
                if merged and message.get("role") == "user" and merged[-1].get("role") == "tool" and \
                        isinstance(message.get("content"), str):
                    merged[-1]["content"] = (merged[-1]["content"] + "\n\n" if merged[-1]["content"] else "") + \
                        message["content"]
                else:
                    merged.append(message)
            chat["messages"] = merged
        tools = []
        for tool in document.get("tools") if isinstance(document.get("tools"), list) else []:
            if not isinstance(tool, dict):
                continue
            kind, name = tool.get("type"), tool.get("name")
            if kind == "function" and isinstance(name, str):
                function = {"name": name, "parameters": cls.schema(tool.get("parameters"))}
                if isinstance(tool.get("description"), str) and tool["description"]:
                    function["description"] = tool["description"]
                tools.append({"type": "function", "function": function})
            elif kind == "custom" and isinstance(name, str):
                text = tool.get("description") if isinstance(tool.get("description"), str) else ""
                form = tool.get("format") if isinstance(tool.get("format"), dict) else {}
                if isinstance(form.get("definition"), str) and form["definition"]:
                    text += ("\n\n" if text else "") + f"The input follows this {form.get('syntax') or 'grammar'}:\n" + \
                        form["definition"]
                tools.append({"type": "function", "function": {
                    "name": name, "description": text, "parameters": {
                        "type": "object", "properties": {LLM_XLATE_CUSTOM: {
                            "type": "string", "description": "The tool's whole input, as plain text."}},
                        "required": [LLM_XLATE_CUSTOM]}}})
            else:
                info.setdefault("left_out", []).append(str(name or kind))
        if tools:
            chat["tools"] = tools
            cls.tool_choice(chat, document.get("tool_choice"), document.get("parallel_tool_calls"))
        cls.sampling(document, chat, entry)
        reasoning = document.get("reasoning")
        if isinstance(reasoning, dict) and reasoning.get("effort") and \
                not cls.reasoning(chat, entry, model, effort=reasoning["effort"]):
            info.setdefault("ignored", []).append("reasoning")
        text = document.get("text")
        form = text.get("format") if isinstance(text, dict) else None
        if isinstance(form, dict) and form.get("type") == "json_schema" and isinstance(form.get("schema"), dict):
            chat["response_format"] = {"type": "json_schema", "json_schema": {
                "name": form.get("name") or "answer", "schema": form["schema"], "strict": bool(form.get("strict"))}}
        elif isinstance(form, dict) and form.get("type") == "json_object":
            chat["response_format"] = {"type": "json_object"}
        cls.stream(document, chat, entry)
        return chat


def llm_xlate_request(api, document, entry, memory=None):
    """(CHAT, INFO) of the agent's request DOCUMENT of API ("messages" or "responses") to the --llm endpoint ENTRY:
    the Chat Completions request that goes to the server and what was left out on purpose (INFO: "thinking_dropped",
    "images_dropped", "left_out" (tools), "ignored" (fields), "items_left_out", "custom" (a Responses request's
    freeform tools)). MEMORY (LlmXlateMemory): the conversations of previous_response_id. Raises LlmXlateRefused for
    a request with something the server has no place for."""
    info = {}
    try:
        if api == "messages":
            chat = LlmXlate.messages(document, entry, info)
        else:
            chat = LlmXlate.responses(document, entry, info, memory)
    except (TypeError, KeyError, AttributeError, IndexError, ValueError, RecursionError) as exc:
        # (a field of a type the API does not have: the agent hears it as a 400 in its API's shape, and does not retry a
        # dropped connection)
        raise LlmXlateRefused("shape", f"sandbox-ai: the request is not in the shape of the {api} API "
                              f"({type(exc).__name__}: {printable_text(str(exc), 120)}); the relay could not make a Chat "
                              "Completions request of it") from None
    renamed = llm_provider_fields(chat, entry, "chat")  # (a provider's own field names; Mistral's tool call ids)
    if renamed:
        info["renamed"] = renamed
    return chat, info


def llm_xlate_error(api, status, data):
    """The body of an error answer of the model server (STATUS, DATA: its body) in the agent's API's own shape -
    Messages {"type": "error", "error": {"type", "message"}}, Responses/OpenAI {"error": {"message", "type",
    "param", "code"}} - as bytes. The server's words are kept; an overflow of the context window is said the way
    each agent knows it ("prompt is too long: N tokens > M maximum", the code context_length_exceeded), so that it
    compacts."""
    try:
        document = json.loads(data)
    except (ValueError, RecursionError, TypeError):
        document = None
    error = document.get("error") if isinstance(document, dict) else None
    if isinstance(error, str):
        error = {"message": error}
    if not isinstance(error, dict):
        error = {"message": document.get("message") if isinstance(document, dict) and
                 isinstance(document.get("message"), str) else
                 document.get("detail") if isinstance(document, dict) and isinstance(document.get("detail"), str) else
                 (data[:1000].decode("utf-8", "replace").strip() if isinstance(data, (bytes, bytearray)) else "")
                 or f"the model server answered HTTP {status}"}
    message = error.get("message") if isinstance(error.get("message"), str) else None
    if not message:
        message = llm_xlate_json(error)[:1000]
    code = error.get("code") if isinstance(error.get("code"), str) else None
    overflow = code == "context_length_exceeded" or bool(LLM_XLATE_CONTEXT.search(message))
    kind = LLM_XLATE_ERROR_TYPES.get(status) or ("invalid_request_error" if 400 <= status < 500 else "api_error")
    if api == "messages":
        if overflow and "prompt is too long" not in message.lower():
            counts = LLM_XLATE_COUNTS.search(message[:2000])  # (its first words: a run of digits is read again from each)
            sizes = [int(n.replace(",", "")) for n in counts.groups()] if counts else []
            message = (f"prompt is too long: {max(sizes)} tokens > {min(sizes)} maximum" if len(sizes) == 2 else
                       "prompt is too long") + f" ({message})"
            kind = "invalid_request_error"
        return json_bytes(json.dumps({"type": "error", "error": {"type": kind, "message": message}},
                                     ensure_ascii=False))
    return json_bytes(json.dumps({"error": {"message": message, "type": error.get("type")
                                            if isinstance(error.get("type"), str) else kind, "param": error.get("param"),
                                            "code": "context_length_exceeded" if overflow else code}},
                                 ensure_ascii=False))


def llm_xlate_refusal(api, feature, text):
    """The HTTP answer to a request the relay could not translate (LlmXlateRefused: FEATURE, TEXT): 400, in the
    agent's API's error shape."""
    if api == "messages":
        body = {"type": "error", "error": {"type": "invalid_request_error", "message": text}}
    else:
        body = {"error": {"message": text, "type": "invalid_request_error", "param": None, "code": feature}}
    return llm_xlate_reply(400, json_bytes(json.dumps(body, ensure_ascii=False)))


def llm_xlate_count_tokens(document):
    """The answer to the Messages API's count_tokens for the request DOCUMENT: {"input_tokens": N}, N an estimate
    (llm_xlate_count) - a Chat Completions server counts nothing without answering."""
    kept = {key: document[key] for key in ("system", "messages", "tools") if key in document} \
        if isinstance(document, dict) else {}
    return json.dumps({"input_tokens": llm_xlate_count(kept)}).encode()


def llm_xlate_models(api, data):
    """The model listing of a Chat Completions server (DATA, OpenAI's {"data": [{"id": ...}]}) as the agent's API lists
    them: Anthropic's {"data": [{"type": "model", "id", "display_name", "created_at"}], "has_more": false, ...} for
    Messages; as it came for any other API and for a body that is no listing."""
    if api != "messages":
        return data
    try:
        document = json.loads(data)
    except (ValueError, RecursionError, TypeError):
        return data
    rows = document.get("data") if isinstance(document, dict) else None
    if not isinstance(rows, list):
        return data
    found = []
    for row in rows:
        ident = row.get("id") if isinstance(row, dict) else None
        if isinstance(ident, str) and ident:
            created = row.get("created")
            stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(created)) if isinstance(created, (int, float)) \
                and not isinstance(created, bool) and 0 <= created < 4e9 else "1970-01-01T00:00:00Z"
            found.append({"type": "model", "id": ident, "display_name": ident, "created_at": stamp})
    return json.dumps({"data": found, "has_more": False, "first_id": found[0]["id"] if found else None,
                       "last_id": found[-1]["id"] if found else None}).encode()


def llm_xlate_usage(usage, estimate=0, output=0):
    """USAGE (a Chat Completions answer's "usage") as the counters both agent APIs read: {"input", "output", "cached",
    "written", "reasoning", "cost"} - the input without the tokens the server's cache gave or took (the Messages
    API counts them apart), an estimate (ESTIMATE, OUTPUT: tokens) for what the server did not say."""
    usage = usage if isinstance(usage, dict) else {}

    def number(value):
        return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None
    prompt = number(usage.get("prompt_tokens", usage.get("input_tokens")))
    done = number(usage.get("completion_tokens", usage.get("output_tokens")))
    details = usage.get("prompt_tokens_details") if isinstance(usage.get("prompt_tokens_details"), dict) else {}
    cached = number(details.get("cached_tokens")) or number(usage.get("cache_read_input_tokens")) or 0
    written = number(details.get("cache_write_tokens")) or number(usage.get("cache_creation_input_tokens")) or 0
    prompt = (estimate() if callable(estimate) else estimate) if prompt is None else prompt  # (counted only when needed)
    out = usage.get("completion_tokens_details") if isinstance(usage.get("completion_tokens_details"), dict) else {}
    cost = usage.get("cost")
    return {"input": max(prompt - cached - written, 0), "output": output if done is None else done,
            "cached": cached, "written": written, "reasoning": number(out.get("reasoning_tokens")) or 0,
            "cost": cost if isinstance(cost, (int, float)) and not isinstance(cost, bool) and cost >= 0 else None}


class LlmXlateAnswer:
    """The answer side of the translation, shared: a Chat Completions answer on its way to the agent, as bytes
    (feed/flush for a stream, whole for one JSON document; the interface of LlmToolAnswer, which llm_tool_pieces
    applies). The stream's lines are read whole (a line's beginning is kept back until its end comes), each chunk
    given to chunk(); done() ends the answer. "changed": the chunks translated; "problems": what was odd (a tool call
    piece for a call already closed ...), for the record. "upstream": an LlmAnswer of the server's own bytes (the
    traffic log's upstream view)."""
    LIMIT = LLM_XLATE_LIMIT

    def __init__(self, model="", stream=False, entry=None, estimate=0, info=None):
        self.model, self.stream, self.entry = model or "", bool(stream), entry or {}
        self.estimate, self.info = estimate, info or {}
        self.pending, self.changed, self.problems = b"", 0, []
        self.ident = None            # the server's answer id
        self.started = self.ended = False
        self.sequence = 0
        self.finish, self.usage, self.last = None, None, None
        self.text = []               # the answer's text (the usage's estimate, the conversation's memory)
        self.upstream = LlmAnswer("chat", LLM_TRAFFIC_RECORD)
        self.seen_data = False
        self.total = 0               # the bytes of the stream so far (LLM_XLATE_TOTAL)
        self.mode, self.body = None, b""   # None: undecided; "sse": a stream; "json": one document
        self.slots, self.current = {}, None   # the answer's tool calls, and the one that is streaming

    # -- what a subclass makes --

    def begin(self, chunk):
        raise NotImplementedError

    def chunk(self, chunk, delta, choice):
        raise NotImplementedError

    def end(self, failed=None):
        raise NotImplementedError

    def failure(self, error):
        raise NotImplementedError

    def document(self, document):
        raise NotImplementedError

    # -- the stream --

    def event(self, name, data):
        """One server-sent event, as bytes."""
        return (f"event: {name}\n" if name else "").encode() + b"data: " + \
            json_bytes(llm_xlate_json(data)) + b"\n\n"

    def line(self, line):
        """The bytes for one line of the server's stream."""
        line = line.strip(b"\r")
        if not line.startswith(b"data:"):
            return self.comment(line)
        body = line[5:].strip()
        if body == b"[DONE]":
            return self.close()
        try:
            chunk = json.loads(body)
        except (ValueError, RecursionError):
            return b""
        if not isinstance(chunk, dict):
            return b""
        self.changed += 1
        self.seen_data = True
        return self.take(chunk)

    def pick(self, call):
        """(slot, arguments) of one streamed tool call piece: the call it belongs to - the same as the last piece's
        unless it names another id or another index (a server that numbers each call 0 gives each its own id) - or
        None for a piece of a call that was closed already (said in "problems")."""
        function = call.get("function") if isinstance(call.get("function"), dict) else {}
        ident, name, args = call.get("id"), function.get("name"), function.get("arguments")
        index = call.get("index") if isinstance(call.get("index"), int) and not isinstance(call.get("index"), bool) \
            else None
        slot = self.current
        fresh = slot is None or (isinstance(ident, str) and ident and slot["id"] and ident != slot["id"]) or \
            (index is not None and slot["index"] is not None and index != slot["index"])
        if fresh and slot is not None:
            # a piece of an earlier call (its id, or - without one - its index): that call is closed already
            if any((ident and other["id"] == ident and (index is None or other["index"] in (None, index)))
                   or (not ident and index is not None and other["index"] == index)
                   for other in self.slots.values()):  # (one id at another index is another call)
                self.problems.append("a piece of a tool call that was closed already")
                return None
        if fresh:
            if len(self.slots) >= LLM_XLATE_IDS:
                self.problems.append("more tool calls than the relay follows")
                return None
            slot = {"id": ident if isinstance(ident, str) and ident else None, "name": "", "started": False,
                    "args": "", "index": index, "item": None}
            self.slots[len(self.slots)] = slot
            self.current = slot
        if isinstance(ident, str) and ident and not slot["id"]:
            slot["id"] = ident
        if isinstance(name, str) and name and not slot["started"]:
            slot["name"] += name
        if isinstance(args, dict):
            args = llm_xlate_json(args)
        if isinstance(args, str) and args:
            slot["args"] += args
        return slot, args if isinstance(args, str) else ""

    def comment(self, line):
        return b""

    def take(self, chunk):
        out = b""
        if self.ended:
            return out
        if isinstance(chunk.get("error"), (dict, str)) and not chunk.get("choices"):
            return self.fail(chunk["error"])
        if isinstance(chunk.get("id"), str) and not self.ident:
            self.ident = chunk["id"][:200]
        if isinstance(chunk.get("model"), str) and chunk["model"] and not self.model:
            self.model = chunk["model"][:200]
        if isinstance(chunk.get("usage"), dict):
            self.usage = chunk["usage"]
        if not self.started:
            self.started = True
            out += self.begin(chunk)
        choices = chunk.get("choices")
        choice = choices[0] if isinstance(choices, list) and choices and isinstance(choices[0], dict) else None
        if choice is not None:
            delta = choice.get("delta") if isinstance(choice.get("delta"), dict) else \
                choice.get("message") if isinstance(choice.get("message"), dict) else {}
            out += self.chunk(chunk, delta, choice)
            if choice.get("finish_reason"):
                self.finish = str(choice["finish_reason"])
        return out

    def close(self):
        """The stream's end ([DONE], or the body's end): the answer is complete when the server said why it stopped."""
        if self.ended:
            return b""
        out = b""
        if not self.started:
            self.started = True
            out += self.begin({})
        if self.finish is None and not self.seen_data:
            return out + self.fail({"message": "the model server's answer holds no data"})
        if self.finish is None:
            return out + self.fail({"message": "the model server's answer ended before it said why it stopped"})
        self.ended = True
        return out + self.end()

    def fail(self, error):
        self.ended = True
        out = b""
        if not self.started:
            self.started = True
            out += self.begin({})
        error = error if isinstance(error, dict) else {"message": str(error)}
        return out + self.failure(error)

    def feed(self, payload):
        """PAYLOAD (identity bytes of the server's body) translated: a stream's whole lines (a line's beginning is kept
        back until its end comes); a body that is one JSON document (a server that was not asked to stream, or sent no
        stream) is kept until it ends (flush)."""
        if self.mode is None:
            payload = self.pending + payload
            if not payload.strip():
                self.pending = payload
                return b""
            self.pending = b""
            self.mode = "json" if payload.lstrip()[:1] in (b"{", b"[") else "sse"
        if self.mode == "json":
            self.body += payload
            if len(self.body) > self.LIMIT:
                self.mode, self.body = "sse", b""
                self.ended = True
                return self.fail({"message": "the model server's answer is larger than the relay reads"})
            return b""
        self.upstream.feed(payload)  # (the traffic log's view of the server's own bytes: kept to its record limit)
        if self.ended:
            return b""  # (the answer ended: failed or cut; the rest of the server's bytes is read for the record only)
        self.total += len(payload)
        if self.total > LLM_XLATE_TOTAL:
            self.pending, self.ended = b"", True
            return self.fail({"message": f"the model server's answer is larger than the relay translates "
                                         f"({LLM_XLATE_TOTAL >> 20} MiB)"})
        *lines, self.pending = (self.pending + payload).split(b"\n")
        data = b"".join(self.line(line) for line in lines)
        if len(self.pending) > self.LIMIT:
            self.pending, self.ended = b"", True
            data += self.fail({"message": "a line of the model server's stream is longer than the relay reads"})
        return data

    def flush(self):
        """The rest at the body's end: the line kept back, and the answer's end (a document: all of it)."""
        if self.mode == "json":
            body, self.body, self.mode = self.body, b"", "done"
            return self.whole(body)
        data = self.line(self.pending) if self.pending.strip() else b""
        self.pending = b""
        return data + self.close()

    def whole(self, data):
        """DATA, a complete answer body: one JSON document translated (a stream's lines when the server streamed
        without being told)."""
        self.upstream.feed(data)
        try:
            document = json.loads(data)
        except (ValueError, RecursionError):
            *lines, rest = data.split(b"\n")
            self.pending = b""
            return b"".join(self.line(line) for line in lines) + self.line(rest) + self.close()
        if not isinstance(document, dict):
            return data
        self.changed += 1
        if isinstance(document.get("error"), (dict, str)) and not document.get("choices"):
            return llm_xlate_error(self.api, 500, data)
        return self.document(document)


class LlmXlateMessages(LlmXlateAnswer):
    """A Chat Completions answer as a Messages API answer: the stream's chunks as Anthropic's events (a text block, a
    thinking block for the reasoning the server streams, a tool_use block per tool call with the arguments as
    input_json_delta), the finish as stop_reason, the usage in message_delta; a whole document as one message."""
    api = "messages"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.open = None       # (kind, key) of the open block
        self.blocks = 0        # content blocks started
        self.out_chars = 0

    def comment(self, line):
        # (a server's keep-alive comment - OpenRouter's ": OPENROUTER PROCESSING" - is a ping to the agent)
        return self.event("ping", {"type": "ping"}) if line.startswith(b":") else b""

    def message(self, usage=None, content=None, stop=None):
        return {"id": "msg_" + (self.ident or secrets.token_hex(12)).replace("chatcmpl-", "")[:60],
                "type": "message", "role": "assistant", "model": self.model, "content": content or [],
                "stop_reason": stop, "stop_sequence": None,
                "usage": usage or {"input_tokens": 0, "output_tokens": 0, "cache_creation_input_tokens": 0,
                                   "cache_read_input_tokens": 0}}

    def begin(self, chunk):
        return self.event("message_start", {"type": "message_start", "message": self.message()}) + \
            self.event("ping", {"type": "ping"})

    def start_block(self, kind, key=None, block=None):
        out = self.stop_block() if self.open else b""
        self.open = (kind, key)
        out += self.event("content_block_start", {"type": "content_block_start", "index": self.blocks,
                                                  "content_block": block})
        self.blocks += 1
        return out

    def stop_block(self):
        if not self.open:
            return b""
        self.open = None
        return self.event("content_block_stop", {"type": "content_block_stop", "index": self.blocks - 1})

    def delta(self, kind, value):
        key = {"text": "text_delta", "thinking": "thinking_delta", "json": "input_json_delta"}[kind]
        field = {"text": "text", "thinking": "thinking", "json": "partial_json"}[kind]
        return self.event("content_block_delta", {"type": "content_block_delta", "index": self.blocks - 1,
                                                  "delta": {"type": key, field: value}})

    def chunk(self, chunk, delta, choice):
        out = b""
        for key in ("reasoning_content", "reasoning"):
            value = delta.get(key)
            if isinstance(value, str) and value:
                if not self.open or self.open[0] != "thinking":
                    out += self.start_block("thinking", block={"type": "thinking", "thinking": "", "signature": ""})
                out += self.delta("thinking", value)
                break
        text = LlmAnswer.content(delta.get("content"))
        if not text and isinstance(delta.get("refusal"), str):
            text = delta["refusal"]
        if text:
            if not self.open or self.open[0] != "text":
                out += self.start_block("text", block={"type": "text", "text": ""})
            self.out_chars += len(text)
            self.text.append(text)
            out += self.delta("text", text)
        for number, call in enumerate(llm_xlate_list(delta.get("tool_calls"))):
            if isinstance(call, dict):
                out += self.call(call, number)
        return out

    def call(self, call, number):
        found = self.pick(call)
        if found is None:
            return b""
        slot, args = found
        out = b""
        if not slot["started"] and slot["name"]:
            slot["id"] = slot["id"] or "toolu_" + secrets.token_hex(12)
            out += self.start_block("tool", id(slot), {"type": "tool_use", "id": slot["id"], "name": slot["name"],
                                                      "input": {}})
            slot["started"] = True
            if slot["args"]:
                out += self.delta("json", slot["args"])
        elif slot["started"] and args:
            if self.open == ("tool", id(slot)):
                out += self.delta("json", args)
            else:
                self.problems.append("arguments of a tool call that another block followed")
        return out

    def usage_block(self):
        counted = llm_xlate_usage(self.usage, self.estimate, int(self.out_chars / 3.5) + 1 if self.out_chars else 0)
        block = {"input_tokens": counted["input"], "output_tokens": counted["output"],
                 "cache_creation_input_tokens": counted["written"], "cache_read_input_tokens": counted["cached"]}
        if counted["cost"] is not None:
            block["cost"] = counted["cost"]
        return block

    def stop_reason(self, calls):
        found = LLM_XLATE_FINISH.get(self.finish or "", "end_turn")
        return "tool_use" if calls and found == "end_turn" else found

    def end(self, failed=None):
        out = self.stop_block()
        out += self.event("message_delta", {"type": "message_delta", "delta": {
            "stop_reason": self.stop_reason(any(slot["started"] for slot in self.slots.values())),
            "stop_sequence": None}, "usage": self.usage_block()})
        return out + self.event("message_stop", {"type": "message_stop"})

    def failure(self, error):
        body = json.loads(llm_xlate_error("messages", 500, json.dumps({"error": error}).encode()))
        out = self.stop_block() if self.open else b""
        return out + self.event("error", body)

    def document(self, document):
        """One complete Chat Completions answer as a Messages API message (or, for a request that asked for a
        stream, the events of one)."""
        if isinstance(document.get("id"), str):
            self.ident = document["id"][:200]
        if isinstance(document.get("model"), str) and document["model"]:
            self.model = document["model"][:200]
        choices = document.get("choices")
        choice = choices[0] if isinstance(choices, list) and choices and isinstance(choices[0], dict) else {}
        message = choice.get("message") if isinstance(choice.get("message"), dict) else {}
        content, calls = [], [call for call in llm_xlate_list(message.get("tool_calls")) if isinstance(call, dict)]
        for key in ("reasoning_content", "reasoning"):
            if isinstance(message.get(key), str) and message[key]:
                content.append({"type": "thinking", "thinking": message[key], "signature": ""})
                break
        text = LlmAnswer.content(message.get("content")) or (message.get("refusal") if isinstance(
            message.get("refusal"), str) else "")
        if text:
            content.append({"type": "text", "text": text})
            self.out_chars += len(text)
        for call in calls:
            function = call.get("function") if isinstance(call.get("function"), dict) else {}
            arguments = function.get("arguments")
            try:
                value = json.loads(arguments) if isinstance(arguments, str) and arguments.strip() else \
                    arguments if isinstance(arguments, dict) else {}
            except (ValueError, RecursionError):
                value = {"_invalid_arguments": arguments}
            content.append({"type": "tool_use", "id": call.get("id") or "toolu_" + secrets.token_hex(12),
                            "name": function.get("name") or "", "input": value if isinstance(value, dict)
                            else {"_invalid_arguments": arguments}})
        self.usage = document.get("usage")
        self.finish = str(choice.get("finish_reason") or "stop")
        stop = self.stop_reason(bool(calls))
        found = self.message(self.usage_block(), content, stop)
        if not self.stream:
            return json_bytes(json.dumps(found, ensure_ascii=False))
        # the agent asked for a stream and the server sent one document: the same message as events
        out = self.event("message_start", {"type": "message_start", "message": {**found, "content": [],
                                                                                "stop_reason": None}})
        for index, block in enumerate(content):
            start = {"type": block["type"], **({"text": ""} if block["type"] == "text" else
                                               {"thinking": "", "signature": ""} if block["type"] == "thinking"
                                               else {"id": block["id"], "name": block["name"], "input": {}})}
            out += self.event("content_block_start", {"type": "content_block_start", "index": index,
                                                      "content_block": start})
            delta = {"type": "text_delta", "text": block["text"]} if block["type"] == "text" else \
                {"type": "thinking_delta", "thinking": block["thinking"]} if block["type"] == "thinking" else \
                {"type": "input_json_delta", "partial_json": llm_xlate_json(block["input"])}
            out += self.event("content_block_delta", {"type": "content_block_delta", "index": index, "delta": delta})
            out += self.event("content_block_stop", {"type": "content_block_stop", "index": index})
        out += self.event("message_delta", {"type": "message_delta", "delta": {"stop_reason": stop,
                                                                              "stop_sequence": None},
                                            "usage": found["usage"]})
        return out + self.event("message_stop", {"type": "message_stop"})



class LlmXlateResponses(LlmXlateAnswer):
    """A Chat Completions answer as a Responses API answer: response.created, an output item per reasoning, message
    and tool call (response.output_item.added/done, response.output_text.delta, response.function_call_arguments
    .delta/.done), response.completed with the usage; a call of a freeform tool (INFO "custom") as a custom_tool_call.
    MEMORY (LlmXlateMemory) and MESSAGES: the conversation kept under the response's id for previous_response_id."""
    api = "responses"

    def __init__(self, *args, memory=None, messages=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.memory, self.messages = memory, messages
        self.rid = "resp_" + secrets.token_hex(16)
        self.created = int(time.time())
        self.items = []        # the finished output items
        self.open = None       # the open item: {"kind", "id", "index", ...}
        self.custom = set(self.info.get("custom") or ())
        self.calls = []        # the tool calls of the answer (for the memory)

    def emit(self, name, data):
        data = {"type": name, "sequence_number": self.sequence, **data}
        self.sequence += 1
        return self.event(name, data)

    def response(self, status, output, usage=None, **more):
        found = {"id": self.rid, "object": "response", "created_at": self.created, "status": status,
                 "model": self.model, "output": output, "parallel_tool_calls": True, "usage": usage, **more}
        return found

    def usage_block(self):
        counted = llm_xlate_usage(self.usage, self.estimate, int(sum(map(len, self.text)) / 3.5) + 1
                                  if self.text else 0)
        total_in = counted["input"] + counted["cached"] + counted["written"]
        block = {"input_tokens": total_in, "input_tokens_details": {"cached_tokens": counted["cached"]},
                 "output_tokens": counted["output"], "output_tokens_details": {"reasoning_tokens": counted["reasoning"]},
                 "total_tokens": total_in + counted["output"]}
        if counted["cost"] is not None:
            block["cost"] = counted["cost"]
        return block

    def begin(self, chunk):
        return self.emit("response.created", {"response": self.response("in_progress", [])}) + \
            self.emit("response.in_progress", {"response": self.response("in_progress", [])})

    def close_item(self):
        """The open item finished: its done events."""
        item = self.open
        if not item:
            return b""
        self.open = None
        out = b""
        where = {"item_id": item["id"], "output_index": item["index"]}
        if item["kind"] == "message":
            text = "".join(item["text"])
            part = {"type": "output_text", "text": text, "annotations": []}
            done = {"id": item["id"], "type": "message", "role": "assistant", "status": "completed", "content": [part]}
            out += self.emit("response.output_text.done", {**where, "content_index": 0, "text": text})
            out += self.emit("response.content_part.done", {**where, "content_index": 0, "part": part})
        elif item["kind"] == "reasoning":
            text = "".join(item["text"])
            done = {"id": item["id"], "type": "reasoning", "summary": [],
                    "content": [{"type": "reasoning_text", "text": text}]}
            out += self.emit("response.reasoning_text.done", {**where, "content_index": 0, "text": text})
        else:
            args = item["args"]
            if item["custom"]:
                try:
                    given = json.loads(args) if args.strip() else {}
                except (ValueError, RecursionError):
                    given = {}
                text = given.get(LLM_XLATE_CUSTOM) if isinstance(given, dict) and \
                    isinstance(given.get(LLM_XLATE_CUSTOM), str) else args
                done = {"id": item["id"], "type": "custom_tool_call", "status": "completed",
                        "call_id": item["call_id"], "name": item["name"], "input": text}
                out += self.emit("response.custom_tool_call_input.delta", {**where, "delta": text})
                out += self.emit("response.custom_tool_call_input.done", {**where, "input": text})
            else:
                done = {"id": item["id"], "type": "function_call", "status": "completed", "call_id": item["call_id"],
                        "name": item["name"], "arguments": args}
                out += self.emit("response.function_call_arguments.done", {**where, "name": item["name"],
                                                                           "arguments": args})
        self.items.append(done)
        return out + self.emit("response.output_item.done", {"output_index": item["index"], "item": done})

    def open_item(self, kind, **fields):
        out = self.close_item()
        index = len(self.items)
        item = {"kind": kind, "index": index, "text": [], "args": "", "custom": False, **fields}
        item["id"] = {"message": "msg_", "reasoning": "rs_", "call": "fc_"}[kind] + secrets.token_hex(12)
        self.open = item
        return out, item

    def chunk(self, chunk, delta, choice):
        out = b""
        for key in ("reasoning_content", "reasoning"):
            value = delta.get(key)
            if isinstance(value, str) and value:
                if not self.open or self.open["kind"] != "reasoning":
                    more, item = self.open_item("reasoning")
                    out += more + self.emit("response.output_item.added", {"output_index": item["index"], "item": {
                        "id": item["id"], "type": "reasoning", "summary": []}})
                out += self.emit("response.reasoning_text.delta", {
                    "item_id": self.open["id"], "output_index": self.open["index"], "content_index": 0, "delta": value})
                self.open["text"].append(value)
                break
        text = LlmAnswer.content(delta.get("content"))
        if not text and isinstance(delta.get("refusal"), str):
            text = delta["refusal"]
        if text:
            if not self.open or self.open["kind"] != "message":
                more, item = self.open_item("message")
                out += more + self.emit("response.output_item.added", {"output_index": item["index"], "item": {
                    "id": item["id"], "type": "message", "role": "assistant", "status": "in_progress", "content": []}})
                out += self.emit("response.content_part.added", {
                    "item_id": item["id"], "output_index": item["index"], "content_index": 0,
                    "part": {"type": "output_text", "text": "", "annotations": []}})
            out += self.emit("response.output_text.delta", {"item_id": self.open["id"],
                                                            "output_index": self.open["index"], "content_index": 0,
                                                            "delta": text})
            self.open["text"].append(text)
            self.text.append(text)
        for number, call in enumerate(llm_xlate_list(delta.get("tool_calls"))):
            if isinstance(call, dict):
                out += self.call(call)
        return out

    def call(self, call):
        found = self.pick(call)
        if found is None:
            return b""
        slot, args = found
        out = b""
        if not slot["started"] and slot["name"]:
            slot["id"] = slot["id"] or "call_" + secrets.token_hex(12)
            custom = slot["name"] in self.custom
            more, item = self.open_item("call", call_id=slot["id"], name=slot["name"])
            item["custom"], slot["started"], slot["item"], item["args"] = custom, True, item, slot["args"]
            added = {"id": item["id"], "type": "custom_tool_call" if custom else "function_call",
                     "status": "in_progress", "call_id": slot["id"], "name": slot["name"],
                     **({"input": ""} if custom else {"arguments": ""})}
            out += more + self.emit("response.output_item.added", {"output_index": item["index"], "item": added})
            if slot["args"] and not custom:
                out += self.emit("response.function_call_arguments.delta", {
                    "item_id": item["id"], "output_index": item["index"], "delta": slot["args"]})
        elif slot["started"] and args:
            if self.open is slot["item"]:
                self.open["args"] = slot["args"]
                if not self.open["custom"]:
                    out += self.emit("response.function_call_arguments.delta", {
                        "item_id": self.open["id"], "output_index": self.open["index"], "delta": args})
            else:
                self.problems.append("arguments of a tool call that another item followed")
        return out

    def end(self, failed=None):
        out = self.close_item()
        status, more = "completed", {}
        if self.finish == "length":
            status, more = "incomplete", {"incomplete_details": {"reason": "max_output_tokens"}}
        elif self.finish == "content_filter":
            status, more = "incomplete", {"incomplete_details": {"reason": "content_filter"}}
        answer = self.response(status, self.items, self.usage_block(), **more)
        self.remember()
        return out + self.emit("response.incomplete" if status == "incomplete" else "response.completed",
                               {"response": answer})

    def remember(self):
        """The conversation under this response's id (previous_response_id)."""
        if self.memory is None or self.messages is None:
            return
        message = {"role": "assistant", "content": "".join(self.text)}
        calls = [{"id": item["call_id"], "type": "function", "function": {
            "name": item["name"], "arguments": llm_xlate_json({LLM_XLATE_CUSTOM: item["input"]})
            if item["type"] == "custom_tool_call" else item["arguments"]}}
            for item in self.items if item["type"] in ("function_call", "custom_tool_call")]
        if calls:
            message["tool_calls"] = calls
        self.memory.put(self.rid, [*self.messages, message])

    def failure(self, error):
        body = json.loads(llm_xlate_error("responses", 500, json.dumps({"error": error}).encode()))["error"]
        out = self.close_item() if self.open else b""
        failed = self.response("failed", self.items, None, error={"code": body.get("code") or "server_error",
                                                                  "message": body.get("message")})
        return out + self.emit("response.failed", {"response": failed})

    def document(self, document):
        """One complete Chat Completions answer as a Responses API response (or the events of one)."""
        if isinstance(document.get("id"), str):
            self.ident = document["id"][:200]
        if isinstance(document.get("model"), str) and document["model"]:
            self.model = document["model"][:200]
        choices = document.get("choices")
        choice = choices[0] if isinstance(choices, list) and choices and isinstance(choices[0], dict) else {}
        message = choice.get("message") if isinstance(choice.get("message"), dict) else {}
        # (the stream's own machinery: the answer as one chunk, so that one code makes both)
        calls = []
        for number, call in enumerate(message.get("tool_calls") if isinstance(message.get("tool_calls"), list) else []):
            if isinstance(call, dict):
                calls.append({**call, "index": number})
        chunk = {"id": self.ident, "model": self.model, "usage": document.get("usage"), "choices": [{
            "index": 0, "delta": {**{key: message[key] for key in ("content", "reasoning_content", "reasoning",
                                                                   "refusal") if key in message},
                                  **({"tool_calls": calls} if calls else {})},
            "finish_reason": str(choice.get("finish_reason") or "stop")}]}
        events = self.take(chunk) + self.close()
        if self.stream:
            return events
        found = self.response("completed", self.items, self.usage_block())
        if self.finish == "length":
            found["status"], found["incomplete_details"] = "incomplete", {"reason": "max_output_tokens"}
        return json_bytes(json.dumps(found, ensure_ascii=False))



class LlmModelsAnswer:
    """The model list a Chat Completions server answers Claude Code's GET /v1/models with, as Anthropic lists models
    (llm_xlate_models): the body is kept until it ends, then made whole (the interface of LlmToolAnswer)."""

    def __init__(self):
        self.body, self.changed = b"", 0

    def feed(self, payload):
        self.body += payload[:LLM_XLATE_LIMIT - len(self.body)] if len(self.body) < LLM_XLATE_LIMIT else b""
        return b""

    def flush(self):
        body, self.body = self.body, b""
        return self.whole(body)

    def whole(self, data):
        made = llm_xlate_models("messages", data)
        self.changed += made != data
        return made


class LlmChainAnswer:
    """Two answer rewriters one after the other (the interface of LlmToolAnswer): FIRST's output goes through THEN -
    the translation's Messages or Responses events through the rewriter the agent's own API has (the names of Codex's
    namespaced tools, the calls of a hidden tool). "changed" and the rest of FIRST are the chain's."""

    def __init__(self, first, then):
        self.first, self.then = first, then

    def __getattr__(self, name):
        return getattr(self.first, name)

    def feed(self, payload):
        return self.then.feed(self.first.feed(payload))

    def flush(self):
        return self.then.feed(self.first.flush()) + self.then.flush()

    def whole(self, data):
        return self.then.whole(self.first.whole(data))


def llm_xlate_answer(api, entry, document, chat, info, memory=None):
    """The translator of the server's answer to CHAT (the Chat Completions request made of the agent's DOCUMENT of API,
    llm_xlate_request's) into the agent's API's answer: an LlmXlateMessages or LlmXlateResponses."""
    model = document.get("model") if isinstance(document.get("model"), str) else ""
    stream = document.get("stream") is True
    estimate = functools.partial(llm_xlate_count, {key: chat.get(key) for key in ("messages", "tools")})
    if api == "messages":
        return LlmXlateMessages(model, stream, entry, estimate, info)
    return LlmXlateResponses(model, stream, entry, estimate, info, memory=memory, messages=chat.get("messages"))


# Structured output of a thinking model on LM Studio: with "response_format" json_schema (or json_object) on
# /v1/chat/completions LM Studio answered Ornith-1.5-35B/122B and Qwen3.6-35B (Qwen3.5-family MLX models) with an
# EMPTY content and the schema's JSON as the reasoning ("reasoning_content"), also with thinking switched off - the
# local-model research's round 5 (runs/j8_api__api__orn35__b1, probes/jsonprobe_orn35): three of six small jobs got
# nothing. The relay gives the agent the JSON as the answer: reasoning that is the JSON (it starts with { or [)
# becomes the content of an answer that has none.
LLM_STRUCTURED_KINDS = ("lmstudio",)
LLM_REASONING_KEYS = ("reasoning_content", "reasoning")


def llm_structured_request(document):
    """Whether DOCUMENT (a chat request) asks for structured output: response_format json_schema or json_object."""
    if not isinstance(document, dict):
        return False
    form = document.get("response_format")
    return isinstance(form, dict) and form.get("type") in ("json_schema", "json_object")


class LlmStructuredAnswer:
    """A chat answer to a request for structured output (llm_structured_request) on its way to the agent: the JSON a
    thinking model gave as its reasoning becomes the content. One JSON document: the message's reasoning goes into an
    empty content when it parses as JSON. A stream: the reasoning deltas become content deltas once the reasoning is
    seen to start with { or [ (else it is thinking and stays as it came) - and only while no content came. "changed":
    the documents or events rewritten. The same feed/flush/whole as LlmToolAnswer (llm_tool_pieces applies it)."""
    LIMIT = 16 << 20

    def __init__(self):
        self.pending, self.changed = b"", 0
        self.mode = None   # None: undecided, "json": reasoning is the answer, "keep": as it came

    def delta(self, delta):
        """Whether DELTA (one streamed choice's delta) changed."""
        if not isinstance(delta, dict) or self.mode == "keep":
            return False
        if isinstance(delta.get("content"), str) and delta["content"]:
            self.mode = "keep"   # the model answers in content itself
            return False
        key = next((k for k in LLM_REASONING_KEYS if isinstance(delta.get(k), str)), None)
        if key is None:
            return False
        text = delta[key]
        if self.mode is None:
            if not text.strip():
                return False
            self.mode = "json" if text.lstrip()[:1] in ("{", "[") else "keep"
        if self.mode != "json":
            return False
        delta["content"] = delta.pop(key)
        return True

    def line(self, line):
        if not line.startswith(b"data:") or self.mode == "keep" or not any(
                key.encode() in line for key in LLM_REASONING_KEYS + ("content",)):
            return line
        end = b"\r" if line.endswith(b"\r") else b""
        try:
            event = json.loads(line[5:])
            changed = False
            for choice in event.get("choices") or []:
                if isinstance(choice, dict):
                    changed = self.delta(choice.get("delta")) or changed
            if changed:
                self.changed += 1
                return b"data: " + json_bytes(json.dumps(event, separators=(",", ":"), ensure_ascii=False)) + end
        except (ValueError, RecursionError, TypeError, AttributeError):
            pass
        return line

    def feed(self, payload):
        *lines, self.pending = (self.pending + payload).split(b"\n")
        data = b"".join(self.line(line) + b"\n" for line in lines)
        if len(self.pending) > self.LIMIT:
            data, self.pending = data + self.pending, b""
        return data

    def flush(self):
        data, self.pending = self.line(self.pending) if self.pending else b"", b""
        return data

    def whole(self, data):
        """DATA, a whole answer: its message's reasoning as the content when that is empty and the reasoning JSON."""
        try:
            document = json.loads(data)
        except (ValueError, RecursionError):
            return self.feed(data) + self.flush()
        changed = False
        try:
            for choice in document.get("choices") or []:
                message = choice.get("message") if isinstance(choice, dict) else None
                if not isinstance(message, dict) or (isinstance(message.get("content"), str) and message["content"]):
                    continue
                key = next((k for k in LLM_REASONING_KEYS if isinstance(message.get(k), str)), None)
                if key is None:
                    continue
                try:
                    json.loads(message[key])
                except (ValueError, RecursionError):
                    continue
                message["content"] = message.pop(key)
                changed = True
        except (TypeError, AttributeError):
            return data
        if not changed:
            return data
        self.changed += 1
        return json_bytes(json.dumps(document, separators=(",", ":"), ensure_ascii=False))


# A streamed answer kept alive while a local model server reads a long prompt. LM Studio sends the headers of a
# streamed answer at once and then nothing until the first token - minutes for a fresh 50-100k prompt on a large
# model. Most agents wait for that with the settings sandbox-ai gives them (llm.agent_wait); Claude Code has no
# setting: it gives the request up after 300 s without a byte and sends it again, and the server starts the prompt
# from its beginning each time (the local-model research, round 1: evidence/waits.txt, the real CLIs through this
# proxy against a server silent for 420 s; with a line every 20 s it waits and finishes). So the proxy sends what a
# server may send while it works: a line every reader of server-sent events skips (llm_beat), whenever the answer
# stands between two events and the server has sent nothing for the endpoint's "keepalive" seconds (llm.KEEPALIVE;
# llm_kept_alive). The agent that went away meanwhile is noticed at the next beat, not at the first token - until
# then the server went on reading a prompt nobody waited for, and the agent's second try waited behind it.
# (DeepSeek Harness gives up after 300 s whatever the stream carries: no line and no empty chunk resets its limit.)
def llm_beat(api):
    """The keep-alive of a streamed answer of API, as bytes of the stream: Anthropic's own "ping" event on the
    Messages API (its clients skip it), a comment line of server-sent events elsewhere (every reader skips those)."""
    return b'event: ping\ndata: {"type": "ping"}\n\n' if api == "messages" else b": keep-alive\n\n"


def llm_kept_alive(pieces, stream, seconds, beat, flush=None):
    """The whole chunks PIECES (whole_chunks, scrubbed_pieces, llm_tool_pieces: (raw, payload)) of a chunked
    server-sent-events body read from STREAM (the Stream PIECES read from), with BEAT as a chunk of its own -
    (chunk, None): no payload of the server's - whenever the server has sent nothing for SECONDS and the body stands
    between two events (nothing sent yet, or the last payload ended one: a beat never lands inside an event). FLUSH
    (a Scrubber's): what it keeps back of the answer goes out first - (chunk, b"") -, so that the agent has the whole
    event before the beat; nothing of a secret is lost by it, as no secret reaches over the end of an event (the
    caller gives no FLUSH for a secret with a line break in it). Ends with the body's last chunk: nothing follows."""
    chunk = b"%x\r\n" % len(beat) + beat + b"\r\n"
    pieces, between = iter(pieces), True
    while True:
        with contextlib.suppress(OSError, ValueError):  # a socket that is gone: the read below says so
            pending = getattr(stream.sock, "pending", None)  # a TLS socket: what is decrypted already
            # (the buffer may still hold the end of the chunk just passed on - its CRLF: nothing of a next one)
            while between and not stream.buffer.strip(b"\r\n") and not (callable(pending) and pending()) and \
                    not wait_ready([stream.sock], (), seconds)[0]:
                rest = flush() if flush is not None else b""
                if rest:
                    yield b"%x\r\n" % len(rest) + rest + b"\r\n", b""
                yield chunk, None
        try:
            raw, payload = next(pieces)
        except StopIteration:
            return
        yield raw, payload
        if payload:
            between = payload.endswith(b"\n\n")
        elif re.match(rb"0+(?:;[^\r\n]*)?\r\n", raw):
            return  # the last chunk: the body is over


# OpenCode's session title (llm.TITLE_LIMIT's comment): its title request, answered by the relay with the start's name.
# Known by OpenCode's own prompt: 1.19.5's system prompt (agent/prompt/title.txt) and its user line "Generate a title
# for this conversation:" (session/prompt.ts ensureTitle); 2.2.5's system prompt (core/src/plugin/agent.ts
# PROMPT_TITLE) and its frames "Here is the first message of the conversation: <message>..." / "Here is the
# conversation so far: <conversation>..." ending "Reply with only the title." (core/src/session/title.ts). Never a
# request with tools; a title agent with a prompt of your own is not OpenCode's and goes to the model.
LLM_TITLE_PROMPTS = ("You are a title generator. You output ONLY a thread title.",
                     "You name conversations so the user can find them later in a list of past sessions.")
LLM_TITLE_ASKS = (LazyRegex(r"\AGenerate a title for this conversation:\s*\Z"),
                  LazyRegex(r"\AHere is (?:the first message of the conversation:\s*<message>|the conversation so "
                             r"far:\s*<conversation>)[\s\S]*Reply with only the title\.\s*\Z"))


def llm_title_request(document):
    """Whether DOCUMENT (a chat completions request) is OpenCode's request for a session title: no tools, a system
    message that begins with one of OpenCode's title prompts (LLM_TITLE_PROMPTS) and a user message of that version's
    own frame (LLM_TITLE_ASKS). Anything else - a request that only quotes the prompt, a title prompt of your own -
    is not."""
    if not isinstance(document, dict) or document.get("tools") or not isinstance(document.get("messages"), list):
        return False
    messages = [m for m in document["messages"] if isinstance(m, dict)]
    system = next((llm_text(m.get("content")) for m in messages if m.get("role") == "system"), "")
    for number, prompt in enumerate(LLM_TITLE_PROMPTS):
        if system.startswith(prompt):
            return any(LLM_TITLE_ASKS[number].match(llm_text(m.get("content"))) for m in messages
                       if m.get("role") == "user")
    return False


# Claude Code's tools a local model is offered (llm.CLAUDE_CORE_TOOLS' comment): the others are left out of its
# requests (llm_hide_tools); a call the model makes of one all the same reaches Claude Code under the tool's name with
# LLM_HIDDEN_MARK (LlmUsageAnswer), a name Claude Code does not know - it answers "No such tool available" -, and in
# every later request that call gets its name back and its result sandbox-ai's own words (llm_hidden_results). Only
# Claude Code's own requests (its User-Agent, the Messages API): another harness's tools are never touched.
LLM_HIDDEN_MARK = "__sandbox_ai_hidden"
LLM_CLAUDE_AGENT = LazyRegex(r"claude-cli/")


def llm_hidden_text(name):
    """The result of a call of the tool NAME that was left out of the model's tools."""
    return (f"[sandbox-ai] {name} is not offered to this model: sandbox-ai leaves Claude Code's tools that local models "
            "do not use out of its requests (--llm-tools core). Do it with the tools you were given (Bash, Read, Edit, "
            f"Write, the MCP tools ...). To offer {name}, start with --llm-tools all or --llm-tools core,{name}.")


def llm_hide_tools(document, keep):
    """Leave every tool of a Messages API request DOCUMENT out that is neither among KEEP (names) nor an MCP tool
    (mcp__SERVER__TOOL) nor the one its tool_choice names; a tool without a name (a server tool) stays. Returns the
    names left out, sorted ([] for an odd document)."""
    tools = document.get("tools") if isinstance(document, dict) else None
    if not isinstance(tools, list) or not isinstance(keep, (list, tuple, set)):
        return []
    choice = document.get("tool_choice")
    wanted = {*keep, *([choice["name"]] if isinstance(choice, dict) and isinstance(choice.get("name"), str) else [])}
    kept, hidden = [], []
    for tool in tools:
        name = tool.get("name") if isinstance(tool, dict) else None
        if isinstance(name, str) and name not in wanted and not name.startswith("mcp__"):
            hidden.append(name)
        else:
            kept.append(tool)
    if hidden:
        document["tools"] = kept
    return sorted(set(hidden))


def llm_hidden_results(document):
    """In a Messages API request DOCUMENT, in place: every call the agent made of a tool by its hidden name (NAME +
    LLM_HIDDEN_MARK) named NAME again, and its result (Claude Code's error for a tool it does not know) replaced by
    llm_hidden_text - the same every time, so that the server's prompt cache holds. Returns the names, in order."""
    messages = document.get("messages") if isinstance(document, dict) else None
    if not isinstance(messages, list):
        return []
    calls, found = {}, []
    for message in messages:
        content = message.get("content") if isinstance(message, dict) else None
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict):
                continue
            name = block.get("name")
            if block.get("type") == "tool_use" and isinstance(name, str) and name.endswith(LLM_HIDDEN_MARK) and \
                    len(name) > len(LLM_HIDDEN_MARK):
                block["name"] = name[:-len(LLM_HIDDEN_MARK)]
                calls[block.get("id")] = block["name"]
                found.append(block["name"])
            elif block.get("type") == "tool_result" and block.get("tool_use_id") in calls:
                block["content"] = llm_hidden_text(calls[block["tool_use_id"]])
                block["is_error"] = True
    return found


# Sampling raised for the one request after an answer was cut for repeating itself (where the request sets less).
LLM_BOOST = {"presence_penalty": 0.5, "frequency_penalty": 0.3, "repeat_penalty": 1.15, "repetition_penalty": 1.15,
             "dry_multiplier": 0.8}


def llm_request(entry, api, document, turns=None, now=None, harness=None, resources=None):
    """The loop guard and the parameters on one request DOCUMENT to the --llm endpoint ENTRY (changed in place), and
    an agent's tools as a local server takes them (llm_flat_tools, llm_plain_tools; HARNESS "claude", Claude Code's
    request: its tools the entry does not keep left out, llm_hide_tools; RESOURCES, the MCP relay's record of which
    servers publish resources: Codex's resource tools left out, llm_resource_tools_out). Returns {"params": {set}, "loop": {what was
    found and done} or None, "notes": [the guard's notes], "tools": {what was changed of the tools}, "stop": the text
    that ends the turn when the model calls a tool again}, the last three only when there are any; never raises for an
    odd document."""
    loop = entry.get("loop") or {}
    done = {"params": {}, "loop": None}
    extra = {}
    keep = (entry.get("tools") or {}).get("keep") if isinstance(entry.get("tools"), dict) else None
    if api == "messages" and harness == "claude" and isinstance(keep, list):
        hidden, restored = llm_hide_tools(document, keep), llm_hidden_results(document)
        if hidden or restored:
            done["tools"] = {**({"hidden": hidden} if hidden else {}), **({"restored": restored} if restored else {})}
    if api == "responses":
        tools = llm_flat_tools(document)  # before the loop guard: its notes name the tools as the model sees them
        plain = llm_plain_tools(document)
        out = llm_resource_tools_out(document, resources)
        if tools or plain or out:
            done["tools"] = {**tools, **({"plain": plain} if plain else {}), **({"resources_out": out} if out else {})}
    if api in ("chat", "responses", "messages"):
        completed = llm_schema_keys(document)
        if completed:
            done["tools"] = {**(done.get("tools") or {}), "schemas": completed}
        told = llm_resource_hint(document, entry.get("mcp"), (done.get("tools") or {}).get("names"))
        if told:
            done["tools"] = {**(done.get("tools") or {}), "resources": told}
        named = llm_mcp_notice(document) if api in ("chat", "messages") else []
        if named:
            done["tools"] = {**(done.get("tools") or {}), "notice": named}
    if turns is not None and loop.get("enabled", True) and turns.take_cut(entry.get("name")):
        extra = {key: value for key, value in LLM_BOOST.items()
                 if key in set((entry.get("sent") or {}).get(api) or ())}
        for key, value in list(extra.items()):
            current = document.get(key)
            if isinstance(current, (int, float)) and not isinstance(current, bool) and current >= value:
                extra.pop(key)
    if loop.get("enabled", True) and api in ("chat", "responses", "messages"):
        spans = llm_turns(document, api)
        histories = [llm_tool_history(document, api, span) for span in spans] or [[]]
        history = histories[-1]
        level, name, count, kind = llm_loop_check(history, loop)
        streak = llm_failure_places(history, loop)[1]
        watchdog, keys = None, []
        if turns is not None and (loop.get("watchdog_requests") or loop.get("watchdog_minutes") or turns.notes):
            keys = LlmTurns.keys(document, api)
        if turns is not None and (loop.get("watchdog_requests") or loop.get("watchdog_minutes")):
            requests, seconds = turns.count(keys[-1], now)
            if loop.get("watchdog_requests") and requests > loop["watchdog_requests"]:
                watchdog = f"{requests} model requests in this turn (watchdog_requests {loop['watchdog_requests']})"
            elif loop.get("watchdog_minutes") and seconds > loop["watchdog_minutes"] * 60:
                watchdog = f"{int(seconds // 60)} minutes in this turn (watchdog_minutes {loop['watchdog_minutes']})"
        if watchdog:
            level, kind = "block", "watchdog"
            latest = max((index for index, call in enumerate(history) if call[4]), default=None)
            turns.note(keys[-1], (latest, (
                f"{LLM_NOTE} This turn has gone on for {watchdog}. Stop calling tools now: summarize the confirmed "
                "facts, what you tried, the current blocker and one different next step, then wait for the user.")))
        # The notes, each at its fixed place (llm_note_places; the watchdog's where it was first put): the agent
        # sends the conversation without them every time, and every request gets the same ones back, the earlier
        # turns' too - a later request's prompt extends this one's, and the server's prompt cache holds.
        notes = []
        for number, turn in enumerate(histories):
            taken = set()
            for times, called, stop, holder in llm_note_places(turn, loop):
                notes.append({"text": llm_note_text(called, times, stop), "holder": holder})
                llm_add_note(holder, notes[-1]["text"])
                taken.add(id(holder[0]))
            for times, called, holder in llm_failure_places(turn, loop)[0]:
                if id(holder[0]) not in taken:  # a result with a repeat's note gets no second one
                    hint = llm_failure_hint(document, called, entry.get("mcp"), (done.get("tools") or {}).get("names"))
                    notes.append({"text": llm_failure_note_text(called, times, hint), "holder": holder})
                    llm_add_note(holder, notes[-1]["text"])
            index, text = (turns.note(keys[number]) if number < len(keys) else None) or (None, None)
            if text and index is not None and index < len(turn) and turn[index][4]:
                notes.append({"text": text, "holder": turn[index][4]})
                llm_add_note(turn[index][4], text)
            elif text and number == len(histories) - 1 and watchdog:
                # no tool result in this turn to carry it: a message of its own at the end
                items = document.get("input" if api == "responses" else "messages")
                if isinstance(items, list):
                    items.append({"type": "message", "role": "user", "content": [{"type": "input_text", "text": text}]}
                                 if api == "responses" else {"role": "user", "content": text})
                    notes.append({"text": text, "appended": True})
        if notes:
            done["notes"] = notes  # for the LLM traffic log (llm_changes), and: the body changed (llm_body)
        if level:
            if level == "block":
                # The request goes as it is (with the notes): the answer is held, and one that calls a tool again is
                # answered in the model's place with this text (llm_held_answer).
                done["stop"] = (
                    f"{LLM_NOTE} This turn has gone on for {watchdog}, " if watchdog else
                    f"{LLM_NOTE} The model called {name} with the same arguments {count} times and got the same "
                    "result each time, ") + \
                    "and after being told to stop it called a tool again: sandbox-ai ended this turn here. Say " \
                    "what you need, or what to try differently."
            done["loop"] = {"action": "paused tools" if level == "block" else "note", "kind": kind,
                            "tool": name, "count": count, **({"watchdog": watchdog} if watchdog else {})}
        elif loop.get("failures") and streak[1] >= loop["failures"]:
            done["loop"] = {"action": "note", "kind": "failures", "tool": streak[0], "count": streak[1]}
    lifted = llm_lift_system(document, api)  # the conversation's start: the same in every request of it
    if lifted:
        done["lifted"] = lifted
    folded = llm_fold_notes(document, api)  # after the guard: it counts the turns as the agent sent them
    if folded:
        done["folded"] = folded
    done["params"] = llm_apply_params(document, entry, api, extra)
    renamed = llm_provider_fields(document, entry, api)
    if renamed:
        done["renamed"] = renamed
    if extra:
        done["boost"] = sorted(extra)
    return done


def llm_body(head, parts, headers, entry, api, turns=None, keep=False, resources=None):
    """(HEAD, PARTS, record) of a request to the --llm endpoint: its JSON body read (at most LLM_BODY_LIMIT, plain
    only) and rewritten by llm_request, its framing made a Content-Length; a body it cannot read passes as it came
    (the record says why). KEEP (the LLM traffic log): the record also holds the "document" as sent and "before",
    llm_snapshot of it as the agent sent it. RESOURCES: llm_request's (the MCP relay's record)."""
    encoding = (header(headers, "content-encoding") or "identity").strip().lower()
    content_type = (header(headers, "content-type") or "").split(";")[0].strip().lower()

    def skipped(why, head, parts):
        # With a list of models a body that is not read could name any other: refused, never passed unread.
        refusal = llm_unread_refusal(entry, why)
        return head, parts, ({"refused": refusal, "params": {}, "loop": None} if refusal else {"skipped": why})
    if encoding != "identity" or not (content_type == "application/json" or content_type.endswith("+json")):
        if isinstance(entry.get("models"), list):
            return llm_limited_body(head, parts, headers, entry)  # (JSON sent as another type: read all the same)
        return skipped(f"not plain JSON ({encoding}, {content_type or 'no type'})", head, parts)
    raw, data, total = [], [], 0
    parts = iter(parts)
    for piece, payload in parts:
        raw.append((piece, payload))
        data.append(payload)
        total += len(payload)
        if total > LLM_BODY_LIMIT:
            return skipped(f"larger than {LLM_BODY_LIMIT >> 20} MiB", head, itertools.chain(raw, parts))
    try:
        document = json.loads(b"".join(data))
    except (ValueError, RecursionError):
        return skipped("not valid JSON", head, iter(raw))
    if not isinstance(document, dict):
        return skipped("not a JSON object", head, iter(raw))
    model = document.get("model")[:200] if isinstance(document.get("model"), str) else None
    refusal = llm_model_refusal(entry, document)
    if refusal:
        return head, iter(raw), {"refused": refusal, "params": {}, "loop": None, "model": model}
    if api == "chat" and entry.get("title") and llm_title_request(document):
        # OpenCode's title request: the relay answers it with the start's name, nothing goes to the server.
        return head, iter(raw), {"title": str(entry["title"]), "stream": bool(document.get("stream")), "params": {},
                                 "loop": None, **({"model": model} if model else {})}
    before = llm_snapshot(document) if keep else None
    harness = "claude" if LLM_CLAUDE_AGENT.match(header(headers, "user-agent") or "") else None
    done = llm_request(entry, api, document, turns, harness=harness, resources=resources)
    if model:
        done["model"] = model
    if api == "chat" and entry.get("kind") in LLM_STRUCTURED_KINDS and llm_structured_request(document):
        done["structured"] = True   # the answer's JSON may come as reasoning (LlmStructuredAnswer)
    if keep:
        done = {**done, "document": document, "before": before, "size": total}
    translating = api in ("messages", "responses") and llm_translation(entry, api)
    if translating:
        # The server has no such API: the request goes as a Chat Completions request (llm_xlate_request), what the
        # agent gets back is translated (the answer's rewriter: done["xlate"]).
        try:
            chat, info = llm_xlate_request(api, document, entry, getattr(turns, "memory", None))
        except LlmXlateRefused as refused:
            return head, iter(raw), {**done, "xlate_refused": {"api": api, "feature": refused.feature,
                                                                "text": refused.text}}
        path = llm_xlate_path(head.split(b"\r\n", 1)[0].split(b" ")[1].decode("latin-1"), entry) \
            if head.count(b" ", 0, head.find(b"\r\n")) == 2 else None
        if path is None:
            return head, iter(raw), {**done, "xlate_refused": {"api": api, "feature": "path", "text":
                                                                "sandbox-ai: the request path has no Chat Completions "
                                                                "counterpart"}}
        done["translate"] = {"api": api, "to": "chat", "request": chat, "info": info}
        done["xlate"] = llm_xlate_answer(api, entry, document, chat, info, getattr(turns, "memory", None))
        body = json_bytes(json.dumps(chat, ensure_ascii=False, separators=(",", ":")))
        done["digest"] = hashlib.sha256(body).hexdigest()
        head = llm_xlate_credentials(llm_xlate_head(head, path))
        lines = [line for line in head[:-4].split(b"\r\n")
                 if line.split(b":", 1)[0].strip().lower() not in (b"content-length", b"transfer-encoding")]
        head = b"\r\n".join(lines + [b"Content-Length: %d" % len(body)]) + b"\r\n\r\n"
        return head, iter([(body, body)]), done
    if not done["params"] and not done["loop"] and not done.get("boost") and not done.get("notes") and \
            not done.get("tools") and not done.get("folded") and not done.get("lifted") and not done.get("renamed"):
        done["digest"] = hashlib.sha256(b"".join(data)).hexdigest()  # the body as it goes (LlmRejected)
        return head, iter(raw), done
    body = json_bytes(json.dumps(document, ensure_ascii=False, separators=(",", ":")))
    done["digest"] = hashlib.sha256(body).hexdigest()
    lines = [line for line in head[:-4].split(b"\r\n")
             if line.split(b":", 1)[0].strip().lower() not in (b"content-length", b"transfer-encoding")]
    head = b"\r\n".join(lines + [b"Content-Length: %d" % len(body)]) + b"\r\n\r\n"
    return head, iter([(body, body)]), done


class LlmStreamGuard:
    """The loop guard on a streamed answer (server-sent events): the text of each channel (the answer, the reasoning,
    a tool call's arguments) is watched for one block of LLM_TEXT_PERIOD characters repeated REPEATS times in a row
    over at least LLM_TEXT_SPAN; then the answer is ended cleanly in the API's own events (a note in place of the
    rest, finish_reason stop / end_turn / completed), so that the agent's turn goes on."""

    def __init__(self, api, repeats):
        self.api, self.repeats = api, repeats
        self.pending, self.texts, self.checked = b"", {}, {}
        self.meta, self.index, self.open, self.tripped = {}, 0, set(), None
        self.between = True  # the bytes fed so far end an event (or none came yet)

    def feed(self, payload):
        """Look at PAYLOAD (identity bytes of the stream); the reason once the answer repeats itself, else None.
        The reason is given only where the bytes fed so far end an event (a blank line): the relay sends the ending
        right after PAYLOAD, and inside an event the agent would read the server's last event and the ending as one
        (a server that writes the data line and its blank line apart - LM Studio in the local-model research's round
        4: OpenCode's "JSON parsing failed" ended the session). Until then the answer goes on as it came."""
        self.pending += payload
        if len(self.pending) > (1 << 20):
            self.pending = self.pending[-(1 << 20):]
        *lines, self.pending = self.pending.split(b"\n")
        if lines:
            self.between = not self.pending and not lines[-1].strip()
        elif payload:
            self.between = False
        self.read(lines)
        return self.tripped if self.tripped and self.between else None

    def read(self, lines):
        """Watch the events of LINES (whole lines of the stream): sets .tripped once a channel repeats itself; after
        that only the stream's own bookkeeping (its ids, the open blocks the ending closes) goes on."""
        for line in lines:
            line = line.strip()
            if not line.startswith(b"data:"):
                continue
            line = line[5:].strip()
            if not line.startswith(b"{"):
                continue
            try:
                event = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if not isinstance(event, dict):
                continue
            try:
                found = self.deltas(event)
            except (TypeError, ValueError, AttributeError, KeyError, IndexError):
                continue  # an event of another shape (a server's bug): skipped - the guard never cuts the answer for it
            for channel, text in found:
                if not self.tripped and self.add(channel, text):
                    break

    def deltas(self, event):
        """[(channel, text)] of one event; the stream's ids kept for the ending."""
        found = []
        if self.api in ("chat", "completions"):
            for key in ("id", "model", "created"):
                if key in event and key not in self.meta:
                    self.meta[key] = event[key]
            for choice in event.get("choices") or []:
                if not isinstance(choice, dict):
                    continue
                delta = choice.get("delta") if isinstance(choice.get("delta"), dict) else {}
                for key in ("content", "reasoning_content", "reasoning"):
                    if isinstance(delta.get(key), str):
                        found.append((f"{choice.get('index', 0)}:{key}", delta[key]))
                if isinstance(choice.get("text"), str):
                    found.append((f"{choice.get('index', 0)}:text", choice["text"]))
                for call in delta.get("tool_calls") or []:
                    function = call.get("function") if isinstance(call, dict) else None
                    if isinstance(function, dict) and isinstance(function.get("arguments"), str):
                        found.append((f"{choice.get('index', 0)}:tool{call.get('index', 0)}", function["arguments"]))
        elif self.api == "messages":
            kind = event.get("type")
            if kind == "message_start" and isinstance(event.get("message"), dict):
                self.meta.update({k: event["message"].get(k) for k in ("id", "model")})
            elif kind == "content_block_start":
                index = event.get("index", self.index)
                if type(index) is int:  # (the ending numbers its own block after them)
                    self.index = index
                    self.open.add(index)
            elif kind == "content_block_stop":
                self.open.discard(event.get("index"))
            elif kind == "content_block_delta" and isinstance(event.get("delta"), dict):
                delta = event["delta"]
                for key in ("text", "thinking", "partial_json"):
                    if isinstance(delta.get(key), str):
                        found.append((f"{event.get('index', 0)}:{key}", delta[key]))
        elif self.api == "responses":
            kind = str(event.get("type") or "")
            if kind == "response.created" and isinstance(event.get("response"), dict):
                self.meta.update({k: event["response"].get(k) for k in ("id", "model")})
            if kind.endswith(".delta") and isinstance(event.get("delta"), str):
                found.append((f"{event.get('item_id', '')}:{kind}", event["delta"]))
        return found

    def add(self, channel, text):
        buffer = self.texts.get(channel, "") + text
        if len(buffer) > LLM_TEXT_WINDOW:
            buffer = buffer[-LLM_TEXT_WINDOW:]
            self.checked[channel] = 0
        self.texts[channel] = buffer
        if len(buffer) - self.checked.get(channel, 0) < LLM_TEXT_STEP and len(buffer) < LLM_TEXT_WINDOW:
            return False
        self.checked[channel] = len(buffer)
        period = repeated_block(buffer, self.repeats)
        if period:
            what = channel.partition(":")[2] or "answer"
            self.tripped = f"the answer repeated one block of {period} characters at least {self.repeats} times in " \
                           f"a row ({what})"
            return True
        return False

    def ending(self, note):
        """The events that end the stream cleanly after what was sent, with NOTE as the last text."""
        def event(name, data):
            return (f"event: {name}\n" if name else "").encode() + b"data: " + \
                json.dumps(data, separators=(",", ":")).encode() + b"\n\n"
        if self.api in ("chat", "completions"):
            meta = {"id": self.meta.get("id") or "sandbox-ai-loop-guard",
                    "object": "chat.completion.chunk" if self.api == "chat" else "text_completion",
                    "created": self.meta.get("created") or int(time.time()), "model": self.meta.get("model") or ""}
            choice = {"index": 0, "delta": {"content": note}, "finish_reason": "stop"} if self.api == "chat" else \
                {"index": 0, "text": note, "finish_reason": "stop"}
            return event(None, {**meta, "choices": [choice]}) + b"data: [DONE]\n\n"
        if self.api == "messages":
            data = b""
            for index in sorted(self.open):
                data += event("content_block_stop", {"type": "content_block_stop", "index": index})
            index = max([self.index, *self.open]) + 1
            data += event("content_block_start", {"type": "content_block_start", "index": index,
                                                  "content_block": {"type": "text", "text": ""}})
            data += event("content_block_delta", {"type": "content_block_delta", "index": index,
                                                  "delta": {"type": "text_delta", "text": note}})
            data += event("content_block_stop", {"type": "content_block_stop", "index": index})
            data += event("message_delta", {"type": "message_delta",
                                            "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                                            "usage": {"output_tokens": 0}})
            return data + event("message_stop", {"type": "message_stop"})
        ident = self.meta.get("id") or "resp_sandbox_ai_loop_guard"
        item = {"type": "message", "id": "msg_sandbox_ai_loop_guard", "role": "assistant", "status": "completed",
                "content": [{"type": "output_text", "text": note, "annotations": []}]}
        return event("response.output_item.done", {"type": "response.output_item.done", "output_index": 0,
                                                   "item": item}) + \
            event("response.completed", {"type": "response.completed",
                                         "response": {"id": ident, "object": "response", "status": "completed",
                                                      "model": self.meta.get("model") or "", "output": [item],
                                                      "usage": {"input_tokens": 0, "output_tokens": 0,
                                                                "total_tokens": 0}}})


def repeated_block(text, repeats, span=LLM_TEXT_SPAN, periods=LLM_TEXT_PERIOD):
    """The length of a block at TEXT's end repeated at least REPEATS times in a row and over at least SPAN characters
    (its own smallest period not shorter than periods[0]: a run of "=" or "0, " is no loop), or None. The candidate
    lengths are where the last 32 characters occur before (each occurrence gives one), nearest first."""
    size, tail = len(text), text[-32:]
    if len(tail) < 32 or not repeats:
        return None
    high = size - periods[0]
    for _ in range(64):
        start = text.rfind(tail, 0, high) if high >= 32 else -1
        if start < 0:
            return None
        period = size - 32 - start
        if period > periods[1]:
            return None
        high = start + 31
        length = max(repeats * period, span)
        if length > size:
            return None
        if text[size - length + period:] == text[size - length:size - period]:
            if any(text[size - length + q:] == text[size - length:size - q] for q in range(1, periods[0])):
                return None
            return period
    return None


# --- an answer the agent gave up -------------------------------------------------------------------------------------
#
# A local model's answer can run for half an hour (OpenCode asks for max_tokens 32000: ~31 minutes at 17 tokens/s),
# and a server of parallel 1 serves nobody else meanwhile. When the agent gives up (its own timeout, the human's
# cancel, the run's end), the server must stop: LM Studio does once its client's connection closes ("Client
# disconnected. Stopping generation..." in its log; a prompt it is reading is finished first). The relay closed the
# server's connection only when it next wrote to the agent - never while it waited for the server's first byte, read
# an answer whole (the loop guard's hold, a rewritten answer) or sat in a silent stream: in the local-model research's
# round 3 an abandoned Devstral answer kept LM Studio busy for 15 minutes, until the model was unloaded. So while the
# server works on a request of the --llm endpoint the relay watches the agent's side (LlmClientWatch) and closes the
# server's connection the moment the agent's closes.

def llm_client_gone(sock):
    """Whether the agent's side of SOCK is gone: closed (its FIN: POLLRDHUP on Linux; elsewhere a read that would
    return nothing) or broken (POLLHUP, POLLERR) - not while it is open, nor when it sent more (a next request)."""
    try:
        fd = sock.fileno()
    except (OSError, ValueError):
        return True
    if fd < 0:
        return True
    hangup = getattr(select, "POLLRDHUP", 0)
    poller = select.poll()
    poller.register(fd, hangup or select.POLLIN)
    try:
        events = poller.poll(0)
    except (OSError, ValueError):
        return True
    for _, flags in events:
        if flags & (select.POLLHUP | select.POLLERR | select.POLLNVAL | hangup):
            return True
        if flags & select.POLLIN and not hangup:
            try:  # (a TLS socket takes no flags: its own close comes as POLLHUP)
                return socket.socket.recv(sock, 1, socket.MSG_PEEK | socket.MSG_DONTWAIT) == b""
            except (BlockingIOError, InterruptedError):
                return False
            except (OSError, ValueError):
                return True
    return False


class LlmClientWatch:
    """While the --llm server works on a request: the agent's connection CLIENT watched (llm_client_gone, every EVERY
    seconds at the latest - a close wakes it at once on Linux), and the server's connection UPSTREAM shut the moment
    the agent's is gone, so that the server stops generating; the relay's read of the answer then ends. "fired" once
    it did, seconds() how long after the start. stop() ends the watch (the answer is complete) without touching
    anything; it never blocks.

    stop() wakes the watch's thread (a pipe polled beside CLIENT): a thread still in poll() holds CLIENT's socket open
    in the kernel, so the relay's close of the agent's connection went out only when the poll's time was over - every
    answer that ends with its connection (Connection: close, HTTP/1.0, an answer without a length) took up to EVERY
    seconds longer than the server took (509 ms instead of 3 ms for a short one), and each watch's thread lived as
    long. Without a pipe to be had (out of descriptors) the watch runs as before."""

    def __init__(self, client, upstream, every=0.5):
        self.client, self.upstream, self.every = client, upstream, every
        self.lock, self.stopped, self.fired, self.started, self.at = threading.Lock(), False, False, \
            time.monotonic(), None
        self.wake = None  # (read end, write end): stop() writes, the thread reads and closes both
        with contextlib.suppress(OSError):
            self.wake = os.pipe()
        try:
            threading.Thread(target=self.run, name="llm-client-watch", daemon=True).start()
        except BaseException:
            self.close_wake()
            raise

    def close_wake(self):
        with self.lock:
            wake, self.wake = self.wake, None
        for fd in wake or ():
            with contextlib.suppress(OSError):
                os.close(fd)

    def run(self):
        try:
            self.watch()
        finally:
            self.close_wake()

    def watch(self):
        hangup = getattr(select, "POLLRDHUP", 0)
        wake = self.wake[0] if self.wake else None
        while not self.stopped:
            try:
                fd = self.client.fileno()
                poller = select.poll()
                poller.register(fd, hangup or select.POLLIN)
                if wake is not None:
                    poller.register(wake, select.POLLIN)
                poller.poll(int(self.every * 1000))
            except (OSError, ValueError):
                pass
            if self.stopped:
                return
            if llm_client_gone(self.client):
                self.fire()
                return
            if not hangup:
                time.sleep(self.every)  # (data waiting without a close would wake the poll at once)

    def fire(self):
        with self.lock:
            if self.stopped:
                return
            self.fired, self.at = True, time.monotonic()
        with contextlib.suppress(OSError, ValueError):
            socket.socket.shutdown(self.upstream, socket.SHUT_RDWR)  # (a TLS socket's own shutdown would talk TLS)

    def seconds(self):
        return round((self.at or time.monotonic()) - self.started, 1)

    def stop(self):
        with self.lock:
            self.stopped = True
            if self.wake is not None:
                with contextlib.suppress(OSError):  # (one byte into an empty pipe: it never waits)
                    os.write(self.wake[1], b"x")


# --- the same rejected request again and again (the loop guard's "rejected" layer) --------------------------------------
#
# Strata answers a prompt over its context with HTTP 400, and OpenCode answered that with 551 identical requests in
# 150 s, compaction and retry in turn (the Strata test, 2026-11-17): the loop guard, which reads tool calls, never saw
# them. The relay remembers a request the --llm server rejected - by its endpoint, path and body as they went to the
# server - and from the LAYER-th rejection on answers the very same request itself (llm_rejected_reply) for
# LLM_REJECTED_WINDOW seconds after the last one: the server is spared, the agent gets a plain error and stops. A
# different request always goes to the server; one that succeeds is forgotten; a timeout (408) and a rate limit (429)
# are not rejections of the request.
LLM_REJECTED_WINDOW = 600
LLM_REJECTED_STATUSES = range(400, 500)
LLM_REJECTED_RETRIED = (408, 429)


class LlmRejected:
    """The requests the --llm server rejected: {key: {"count", "status", "detail", "at"}}, at most LIMIT (the oldest
    go first)."""
    LIMIT = 64
    DETAIL = 300

    def __init__(self):
        self.lock, self.entries = threading.Lock(), {}

    @staticmethod
    def detail(data):
        """The server's reason in the body DATA of its rejection (error.message, error, message, else its text)."""
        try:
            document = json.loads(data)
            error = document.get("error") if isinstance(document, dict) else None
            text = error.get("message") if isinstance(error, dict) else error if isinstance(error, str) else \
                document.get("message") if isinstance(document, dict) else None
        except (ValueError, RecursionError, TypeError):
            text = None
        if not isinstance(text, str):
            text = bytes(data or b"").decode("utf-8", "replace")
        return printable_text(" ".join(text.split()), LlmRejected.DETAIL)

    def failed(self, key, status, detail, now=None):
        now = time.monotonic() if now is None else now
        with self.lock:
            entry = self.entries.pop(key, None)
            if entry is None or now - entry["at"] > LLM_REJECTED_WINDOW:
                entry = {"count": 0}
            self.entries[key] = {"count": entry["count"] + 1, "status": status,
                                 "detail": printable_text(str(detail or ""), self.DETAIL), "at": now}
            while len(self.entries) > self.LIMIT:
                self.entries.pop(next(iter(self.entries)))

    def passed(self, key):
        with self.lock:
            self.entries.pop(key, None)

    def refusal(self, key, tries, window=LLM_REJECTED_WINDOW, now=None):
        """{"count", "status", "detail"} when KEY was rejected TRIES times or more, the last within WINDOW seconds;
        else None."""
        now = time.monotonic() if now is None else now
        with self.lock:
            entry = self.entries.get(key)
            if entry is None or not tries or entry["count"] < tries or now - entry["at"] > window:
                return None
            return {"count": entry["count"], "status": entry["status"], "detail": entry["detail"]}


# A cloud provider whose key's credits are used up: OpenRouter answers HTTP 402, Melious HTTP 429 with an error of type
# billing_error (a plain 429 there is a rate limit, which the agents rightly retry). The agents show a generic "rate
# limit" or "payment" error for these and retry the 429; the relay answers them itself, with the provider named: the
# human sees what to do, the agent does not retry. (cloud_providers.PROVIDERS' "credits"; a test keeps both the same.)
LLM_CREDITS = {"openrouter": {"label": "OpenRouter", "status": 402, "type": None,
                              "where": "openrouter.ai/settings/credits"},
               "melious": {"label": "Melious", "status": 429, "type": "billing_error",
                           "where": "your Melious account (melious.ai)"}}
LLM_CREDIT_LIMIT = 64 << 10  # bytes of the provider's error read (a larger body is passed on as it came)


def llm_credit_rule(llm_target, status):
    """(provider id, rule) when an answer of the --llm endpoint LLM_TARGET with STATUS may say that the key's credits are
    used up (LLM_CREDITS), else None."""
    provider = spend_host(llm_target.get("host")) if isinstance(llm_target, dict) else None
    rule = LLM_CREDITS.get(provider)
    return (provider, rule) if rule is not None and rule["status"] == status else None


def llm_credits_reply(provider, rule, data, api):
    """(the HTTP answer, its text) the relay gives the agent when the provider's answer DATA (its body) says the key's
    credits are used up (LLM_CREDITS), else None: status 402 (an answer the agents do not retry) in the API's own
    error shape, with the provider named and what to do - and the provider's own words after it."""
    try:
        document = json.loads(data)
    except (ValueError, RecursionError):
        document = None
    error = document.get("error") if isinstance(document, dict) else None
    if rule["type"]:
        kinds = [error.get(key) for key in ("type", "code")] if isinstance(error, dict) else []
        kinds.append(document.get("type") if isinstance(document, dict) else None)
        if rule["type"] not in kinds:
            return None
    detail = error.get("message") if isinstance(error, dict) else None
    detail = "".join(c if c.isprintable() else " " for c in detail)[:300] if isinstance(detail, str) else ""
    # (a bare status - OpenRouter's 402 - also says "this request needs more credits than the key has: fewer max_tokens"
    # while the key has some: the headline does not claim more than the status says)
    low = "" if rule["type"] else " or too low for this request"
    text = (f"sandbox-ai: the credits at {rule['label']} are used up{low} (HTTP {rule['status']} from the provider): add "
            f"credits or raise the key's limit ({rule['where']}){' or ask for fewer tokens' if low else ''}, then go on - "
            "the request was not repeated."
            + (f" {rule['label']} says: {detail}" if detail else ""))
    if api == "messages":
        body = {"type": "error", "error": {"type": "invalid_request_error", "message": text}}
    else:
        body = {"error": {"message": text, "type": "insufficient_quota", "code": "credits_used_up", "param": None}}
    body = json.dumps(body).encode()
    return (b"HTTP/1.1 402 Payment Required\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n"
            % len(body) + body), text


def llm_rejected_reply(count, status):
    """(the HTTP answer, its text) the relay gives a request the server rejected COUNT times with STATUS: that status
    and an error in the shape OpenAI's and Anthropic's clients read (error.message). Its words say what happened and
    match none of the harnesses' patterns for a context overflow (OpenCode compacts again) or a passing fault (they
    retry); the server's own reason is in the connection log, not here, for that reason."""
    text = (f"{LLM_NOTE} The model server rejected this exact request {count} times (HTTP {status}), and it came "
            "once more unchanged: sandbox-ai has not sent it again. Change something before the next step - "
            "start a new session, shorten the conversation, or pick another model. The server's reason is in "
            "sandbox-ai's logs of this run (sandbox-ai logs).")
    body = json.dumps({"type": "error", "error": {"type": "invalid_request_error", "code": "sandbox_ai_rejected_repeat",
                                                  "message": text}}).encode()
    import http.client
    reason = http.client.responses.get(status, "Client Error")
    return (b"HTTP/1.1 %d " % status + reason.encode("ascii", "replace") +
            b"\r\nContent-Type: application/json\r\nConnection: close\r\nContent-Length: %d\r\n\r\n" % len(body)
            + body), text

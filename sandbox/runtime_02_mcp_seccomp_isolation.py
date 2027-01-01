# Part 2 of 15 of sandbox/runtime.py: not a module. runtime.py runs it in its own namespace (run_part),
# after the part before it and before the part after it, so that the names are the ones of runtime.py.
class McpConnection:
    """One agent connection through the relay. The agent's lines are checked and passed on re-encoded, so that
    the server parses exactly what was checked; the server's lines go back with tools/list filtered, the
    results of tool calls recorded and the handshake's answer without a capability the server has nothing for.

    The capabilities: every server made with the MCP SDK's FastMCP advertises "resources" and "prompts", whether
    it publishes any or not (sandbox-ai's catalog servers publish none). Agents act on the capability - OpenCode,
    Claude Code and Pi offer the model tools for MCP resources (list_mcp_resources, read_mcp_resource ...), Hermes
    four more tools per server (mcp__NAME__read_resource ...) - and local models take those for the way to the
    server's tools: ten minutes of "resource" reads and searches without one call of the tool asked for (the
    local-model research's round 1, runs/smoke__hermes__laguna__r1; evidence/capabilities.txt). So the relay asks a
    server that advertises them what it lists (LISTS), once, when the server has answered initialize: it tells the
    server that the client is ready (notifications/initialized: a server answers no request before; the agent's
    own is then left out), sends its questions under ids of its own, and answers the agent's initialize when the
    lists are there - without the capabilities whose lists are empty. A capability that may change (listChanged,
    subscribe), a list that is not empty, has more pages or came as an error: the capability stays. No answers
    within MCP_PROBE_SECONDS: the server's answer as it came."""
    GATED = ("tools/call", "tools/list")
    # Requests that reach nothing beyond the server's own description: its handshake and its log level (and its lists,
    # */list). Every other request is an act of the server for the client - a resource read or subscribed to, a prompt
    # fetched, a completion, whatever a later protocol adds - and is judged by the server's rules under its method's
    # name, as a tool call is under its tool's (acts, act). Until 0.1.116 only tools/call was: a ruleset that allowed
    # two tools of a server still let every resource of it be read (security review SAI-23).
    PASSED = ("initialize", "ping", "logging/setLevel", "server/discover")
    # The bookkeeping of tasks (2025-11-25 experimental, 2026-07-28's extension): acts like any other request (judged
    # by the rules: another session's task is not this agent's to read, security review SAI-23) - except for a task a
    # call of this run made, which was judged with the call (McpGateway.tasks). A task's result is recorded and
    # taints as its tool's.
    TASKS = ("tasks/get", "tasks/result", "tasks/cancel", "tasks/update")
    # What a server lists for a capability: {capability: ((method, the list's key in the answer), ...)}
    LISTS = {"resources": (("resources/list", "resources"), ("resources/templates/list", "resourceTemplates")),
             "prompts": (("prompts/list", "prompts"),)}
    ASKED = "sandbox-ai: capabilities"  # in pending: one of the relay's own questions (no method of the protocol)

    def __init__(self, gateway, connection, process, ended=None, name=None):
        self.gateway, self.connection, self.process = gateway, connection, process
        self.ended = ended  # () -> why the server's process ended (StderrTail.why), said with the open requests' error
        self.name = name or getattr(gateway, "server", None)  # the server's name, for what its human runs (mcp show)
        self.write_lock, self.lock, self.forward_lock = threading.Lock(), threading.Lock(), threading.Lock()
        self.pending = {}  # JSON of a request's id: {"method", "tool", "started"}
        self.client = gateway.client(connection)
        # HELD: the server's answer to initialize while the relay's questions are open ({"message", "line", "open":
        # ids, "families", "kept", "timer"}); ANNOUNCED: the relay sent notifications/initialized in the agent's place.
        self.held, self.announced = None, False
        # SERVER_PENDING: the server's requests passed to the agent ({JSON of its id: {"method", "started"}}), whose
        # answers are recorded; LISTENS: the agent's subscriptions/listen streams that asked for toolsListChanged
        # ({JSON of its id: the id}); JUDGING: what the server asked of the agent's side that is being judged now.
        self.server_pending, self.listens, self.judging = {}, {}, 0
        # UNREAD: the keys of the requests that were open when a server line the relay could not read was dropped
        # (dropped_unread): their end, if no answer comes, names that reason instead of "ended before it answered".
        self.unread = set()
        # CANCELLED: {JSON of an id: its entry} of requests the agent cancelled (notifications/cancelled), the latest
        # MCP_PENDING_LIMIT of them. A server may answer one all the same (the spec says it should not, and an untrusted
        # one does what it likes): the answer is read as the request's - taint, pin, judging of what it asks - and the
        # agent, whose client ignores an id it does not wait for, or does not, never got text past the rules.
        self.cancelled = {}
        self.oversize = False  # the line the server is sending is longer than MCP_LINE_LIMIT and its start was dropped
        self.watching = False  # a thread answers the tool calls open longer than the gateway's call_timeout (overdue)
        # SAID_ANY: the agent sent a line on this connection; GONE: what a request that comes after the server ended
        # is answered (server_ended) - a server that ends before the agent said anything is said to its first request
        # instead of a connection closed without a word (CI #262: a slow machine's initialize came late). Once the
        # agent said something, the end is its connection's end at once, as before (CI #263).
        self.said_any, self.gone = False, None

    list_changed = False  # the handshake's answer said the tool list may change (tools.listChanged)

    def send(self, data):
        with self.write_lock:
            self.connection.sendall(data)

    def tools_changed(self):
        """Tell the agent its tool list changed (a late "allow" put tools back): if the handshake said it may, and on
        each subscriptions/listen stream that asked for it (2026-07-28: tagged with the stream's id)."""
        with self.lock:
            listens = list(self.listens.values())
        if self.list_changed:
            with contextlib.suppress(OSError):
                self.send(b'{"jsonrpc": "2.0", "method": "notifications/tools/list_changed"}\n')
        for ident in listens:
            with contextlib.suppress(OSError):
                self.send((json.dumps({"jsonrpc": "2.0", "method": "notifications/tools/list_changed",
                                       "params": {"_meta": {MCP_SUBSCRIPTION_META: ident}}}) + "\n").encode())

    def reply(self, ident, error=None, result=None):
        message = {"jsonrpc": "2.0", "id": ident,
                   **({"error": {"code": error[0], "message": error[1]}} if error else {"result": result})}
        with contextlib.suppress(OSError):
            self.send((json.dumps(message) + "\n").encode())

    def refuse(self, ident, code, reason, **details):
        """Answer a message here instead of passing it on, and record why (and who sent it)."""
        self.gateway.emit("sandbox-ai-mcp-call", {"event": "refused", "reason": reason, **details, **self.client})
        self.reply(ident, error=(code, f"sandbox-ai: {reason}"))

    def forward(self, message):
        with self.forward_lock:  # the agent's lines and the relay's own questions (asked from the server's side)
            try:
                self.process.stdin.write((json.dumps(message) + "\n").encode())
                self.process.stdin.flush()
            except (BrokenPipeError, ConnectionResetError):
                # The server ended (a crash at its start): the pump answers what waits with why it ended - the
                # connection was ended here first, and the agent got no reason (GitHub CI 0.2.58, a race only a slow
                # runner showed). A server still running whose input broke is an error of this write, as before.
                poll = getattr(self.process, "poll", None)
                if not callable(poll) or poll() is None:
                    raise

    def client_line(self, line):
        """Check one line from the agent: pass it on, or answer it here."""
        if not line.strip():
            return
        with self.lock:
            self.said_any = True
        try:
            message, duplicated = Ruleset.parse_json(line.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            # Not forwarded: a server reading JSON across lines could find a message here the relay never saw.
            return self.refuse(None, -32700, "not one JSON message on this line")
        if isinstance(message, list):
            methods = sorted({str(m.get("method"))[:100] for m in message if isinstance(m, dict) and "method" in m})
            return self.refuse(None, -32600, "JSON-RPC batches are not passed on (MCP has none since 2025-06-18)",
                               methods=methods[:20], messages=len(message))
        if not isinstance(message, dict):
            return self.refuse(None, -32600, "not a JSON-RPC object")
        ident = message.get("id", MISSING)
        # Strings and integers a server keeps as they are only: an id it may rewrite (1.0 as 1, an integer beyond
        # 2^53 in JavaScript) would not match its reply, which then passes without the gateway seeing it.
        if ident is not MISSING and ident is not None and (isinstance(ident, bool) or not isinstance(ident, (str, int))
                                                           or isinstance(ident, int) and abs(ident) > (1 << 53) - 1):
            return self.refuse(None, -32600, "an id is a string or an integer (at most 2^53 - 1)")
        shown = None if ident is MISSING else ident
        if duplicated:
            return self.refuse(shown, -32600, "a key given twice (servers read such messages differently)")
        method = message.get("method")
        if isinstance(method, str) and method not in self.GATED and method.strip().casefold() in self.GATED:
            return self.refuse(shown, -32601, f"no method {method[:100]!r} (method names are exact)")
        if method is None and ident is not MISSING:  # an answer of the agent's: to a request of the server's?
            self.answered(ident, message, len(line))
            return self.forward(message)
        if method == "server/discover" and ident is not MISSING and self.gateway.era == "legacy":
            # The server showed it is of the handshake era (its answer to an earlier probe, or it ended on one): the
            # relay answers as such a server does - the client falls back to initialize - and the server is not
            # sent a request that some servers exit on.
            self.gateway.emit("sandbox-ai-mcp-call", {"event": "discover", "id": ident, "era": "legacy",
                                                      "answered": "relay", **self.client})
            return self.reply(ident, error=(-32601, "Method not found"))
        cut = self.gateway.cut_refusal(method) if ident is not MISSING else None
        if cut:  # the run's kill switch holds and this server would reach the network beyond it
            return self.refuse(shown, -32000, cut, method=str(method)[:100])
        if method == "notifications/initialized" and ident is MISSING:
            with self.lock:
                announced, self.announced = self.announced, False
            if announced:
                return  # the relay told the server already, to ask it for its lists (handshake)
        if method == "notifications/cancelled" and isinstance(message.get("params"), dict):
            with self.lock, contextlib.suppress(TypeError, ValueError):
                gone = json.dumps(message["params"].get("requestId"))
                request = self.pending.pop(gone, None)
                self.listens.pop(gone, None)
                if request is not None and request["method"] != self.ASKED:
                    self.cancelled.pop(gone, None)
                    self.cancelled[gone] = request
                    while len(self.cancelled) > MCP_PENDING_LIMIT:
                        self.cancelled.pop(next(iter(self.cancelled)))
        if isinstance(method, str) and ident is not MISSING:
            key = json.dumps(ident)
            params = message.get("params") if isinstance(message.get("params"), dict) else {}
            entry = {"method": method, "started": time.monotonic(), "modern": mcp_modern(message)}
            if method == "server/discover" and isinstance(params.get("_meta"), dict):
                entry["meta"] = params["_meta"]  # the relay's own questions to a modern server carry it
            if method in self.TASKS and isinstance(params.get("taskId"), str):
                entry["task"] = params["taskId"][:200]
            if method in McpToolPins.METHODS and isinstance(params.get("cursor"), str) and params["cursor"]:
                entry["more"] = True  # a page after the first of a list (vet_list notes the whole list at its end)
            notifications = params.get("notifications") if method == "subscriptions/listen" else None
            with self.lock:
                gone = self.gone
            if gone is not None:
                self.reply(ident, error=(-32000, gone))
                return self.close_connection()
            with self.lock:
                if key in self.pending:
                    return self.refuse(shown, -32600, "the id of a request still open")
                if len(self.pending) >= MCP_PENDING_LIMIT:
                    return self.refuse(shown, -32000, f"more than {MCP_PENDING_LIMIT} requests open")
                self.cancelled.pop(key, None)  # (an answer under this id is the new request's now)
                self.pending[key] = entry
                if isinstance(notifications, dict) and notifications.get("toolsListChanged") is True:
                    self.listens[key] = ident
            if key in self.listens:
                self.gateway.connections.add(self)
        if method == "tools/call":
            if ident is not MISSING and self.gateway.call_timeout is not None:
                self.watch()
            return self.call(message, ident)
        if method in self.TASKS and ident is not MISSING and self.gateway.task_tool(
                (message.get("params") or {}).get("taskId") if isinstance(message.get("params"), dict) else None):
            return self.forward(message)  # a task a call of this run made: judged with that call
        if isinstance(method, str) and self.acts(method):
            if ident is MISSING:
                # A request sent as a notification gets no answer - and is not run (as a tool call without an id).
                return self.refuse(None, -32600, "a request without an id is not passed on", method=method[:100])
            return self.act(message, ident, method)
        self.forward(message)

    @classmethod
    def acts(cls, method):
        """METHOD (a request's, other than tools/call) makes the server act for the client: judged by its rules."""
        return method not in cls.GATED and method not in cls.PASSED and not method.endswith("/list") \
            and not method.startswith("notifications/")

    # What a request's params carry for the protocol, not for the act: its _meta (2026-07-28: the version, the
    # client's capabilities) and an MRTR retry's answers and state. Not judged as the act's arguments.
    PROTOCOL_PARAMS = ("_meta", "inputResponses", "requestState")

    def retrying(self, tool, arguments, params):
        """Whether PARAMS (of a call of TOOL with ARGUMENTS) are the one retry of an allowed call whose answer asked
        for input (MRTR: inputResponses, the server's requestState)."""
        if "inputResponses" not in params and "requestState" not in params:
            return False
        return self.gateway.take_retry(self.gateway.retry_key(tool, arguments, params.get("requestState")))

    def act(self, message, ident, method):
        """A request other than a tool call (resources/read, prompts/get, completion/complete ...): judged by the
        server's rules as the tool METHOD with its params as arguments, recorded, and its result counted as that
        tool's (an untrusted one taints the run)."""
        key, params = json.dumps(ident), message.get("params", {})

        def refused(code, reason):
            with self.lock:
                self.pending.pop(key, None)
                self.listens.pop(key, None)  # (a subscriptions/listen refused opened no stream)
            self.refuse(ident, code, reason, method=method[:100])
        if not isinstance(params, dict):
            return refused(-32602, "params must be an object")
        if self.gateway.rules.mcp_active and not TOOL_NAME.fullmatch(method):
            return refused(-32601, "method names have 1 to 128 of A-Z a-z 0-9 _ - . : /")
        arguments = {name: value for name, value in params.items() if name not in self.PROTOCOL_PARAMS}
        with self.lock:
            if key in self.pending:
                self.pending[key].update(tool=method[:200], digest=self.gateway.call_digest(arguments))
        allowed, reason = self.gateway.decide(method, arguments, ident, self.client,
                                              retry=self.retrying(method, arguments, params))
        if allowed:
            return self.forward(message)
        with self.lock:
            self.pending.pop(key, None)
            self.listens.pop(key, None)
        self.reply(ident, error=(-32000, f"sandbox-ai: {reason}"))

    def call(self, message, ident):
        params = message.get("params")
        key = None if ident is MISSING else json.dumps(ident)
        shown = None if ident is MISSING else ident

        def refused(code, reason):
            with self.lock:
                self.pending.pop(key, None)
            self.refuse(shown, code, reason)
        if not isinstance(params, dict) or not isinstance(params.get("name"), str):
            return refused(-32602, "tools/call needs params.name")
        tool, arguments = params["name"], params.get("arguments", {})
        if not isinstance(arguments, dict):
            return refused(-32602, "params.arguments must be an object")
        if self.gateway.rules.mcp_active and not TOOL_NAME.fullmatch(tool):
            return refused(-32602, "tool names have 1 to 128 of A-Z a-z 0-9 _ - . : /")
        if key is not None:
            with self.lock:
                if key in self.pending:
                    self.pending[key].update(tool=tool[:200], digest=self.gateway.call_digest(arguments),
                                             **({"arguments": self.gateway.recorded(self.gateway.arguments(arguments))}
                                                if self.gateway.ssh is not None else {}))
        allowed, reason = self.gateway.decide(tool, arguments, shown, self.client,
                                              retry=self.retrying(tool, arguments, params))
        if allowed:
            with self.lock:
                late = key is not None and key not in self.pending and (self.cancelled.get(key) or {}).get("timed_out")
            if late:  # answered already (overdue) while it was asked: never run after the agent was told it ended
                return None
            return self.forward(message)
        with self.lock:
            self.pending.pop(key, None)
        if key is not None:  # a call without id (a notification) gets no answer, and is not run either
            self.reply(ident, result=self.error_result(f"sandbox-ai: {reason}", mcp_modern(message)))

    def watch(self):
        """Start the thread that answers overdue tool calls, unless it runs (it ends when none is open)."""
        with self.lock:
            if self.watching:
                return
            self.watching = True
        try:
            threading.Thread(target=self.overdue, daemon=True).start()
        except RuntimeError:  # (the sandbox's process limit: no limit then, as before)
            with self.lock:
                self.watching = False

    def overdue(self):
        """Each tool call open longer than the gateway's call_timeout (a server that never answers: a FIFO it reads,
        security review R8-02 - Claude Code runs one call at a time, so one such call held the agent's every tool) is
        answered with an error, and the server is told to stop it (notifications/cancelled). The limit is a few
        seconds below the agent's own (mcp_relay_config): the agent hears why. A late answer of the server is read as a
        cancelled call's (pump); a call still being asked then is never passed on (call)."""
        limit = self.gateway.call_timeout
        while True:
            with self.lock:
                now = time.monotonic()
                calls = [(key, request) for key, request in self.pending.items() if request["method"] == "tools/call"]
                due = [(key, request) for key, request in calls if now - request["started"] >= limit]
                for key, request in due:
                    self.pending.pop(key, None)
                    self.cancelled[key] = {**request, "timed_out": True}
                    while len(self.cancelled) > MCP_PENDING_LIMIT:
                        self.cancelled.pop(next(iter(self.cancelled)))
                later = [request["started"] + limit for key, request in calls if now - request["started"] < limit]
                if not due and not later:
                    self.watching = False
                    return
            for key, request in due:
                with contextlib.suppress(OSError, ValueError):
                    self.cut_call(json.loads(key), request, limit)
            if later:
                time.sleep(max(0.05, min(later) - time.monotonic()))

    def cut_call(self, ident, request, limit):
        tool = str(request.get("tool") or "?")
        name = str(self.name or "NAME").partition(".")[0]
        said = (f"sandbox-ai: MCP server {name} gave no answer to {tool} within {limit:g} s: the call was cancelled "
                f"(a server whose calls run longer: the human runs sandbox-ai mcp set {name} --tool-timeout SECONDS)")
        self.gateway.emit("sandbox-ai-mcp-call", {"event": "result", "id": ident, "tool": tool[:200], "bytes": 0,
                                                  "is_error": True, "timed_out": True, **self.client,
                                                  "ms": int((time.monotonic() - request["started"]) * 1000)})
        with contextlib.suppress(OSError, ValueError):
            self.forward({"jsonrpc": "2.0", "method": "notifications/cancelled",
                          "params": {"requestId": ident, "reason": f"no answer within {limit:g} s"}})
        self.reply(ident, result=self.error_result(said, request.get("modern", False)))

    @staticmethod
    def error_result(text, modern=False):
        """A tool call's result that failed with TEXT (2026-07-28 and later: with its resultType)."""
        return {**({"resultType": "complete"} if modern else {}), "content": [{"type": "text", "text": text}],
                "isError": True}

    def pump(self):
        """The server's lines back to the agent until it ends; then server_ended."""
        with contextlib.suppress(OSError, ValueError):
            for line in iter(lambda: self.process.stdout.readline(MCP_LINE_LIMIT + 1), b""):
                self.send(self.server_line(line))
        self.server_ended()

    def server_ended(self):
        """The server's output ended (it exited, crashed, or its socket closed): each request still open is answered
        with an error, and the agent's connection is closed, so the agent sees the server gone (and may start it
        again) instead of waiting for answers that cannot come. (The relay went on reading the agent's lines: a call
        in flight when the server crashed waited until the agent's own timeout, and only the agent's next message
        ended the connection.)"""
        said = "sandbox-ai: the MCP server ended before it answered"
        with self.lock:
            open_requests, self.pending = self.pending, {}
            held, self.held = self.held, None
            self.listens = {}
            first = not self.said_any and not open_requests  # (it ended before the agent said anything)
            self.gone = f"{said}; {mcp_show_hint(self.name)}"
        if any(request["method"] == "server/discover" for request in open_requests.values()):
            with self.gateway.lock:  # it ended on the era probe (some servers exit on any request before initialize)
                self.gateway.era = self.gateway.era or "legacy"
        if held is not None:  # its answer to initialize was there (the relay's questions were open): the agent's
            held["timer"].cancel()
            with contextlib.suppress(OSError):
                self.send(held["line"])
        waiting = any(request["method"] != self.ASKED for request in open_requests.values())
        why = ""
        if self.ended is not None and (waiting or first):
            # Why it ended (Podman's own line, its exit status): an agent and its human see the reason instead of a
            # server that "ends before the handshake" (the user, 2026-11-23); its supervisor.log has all of it.
            with contextlib.suppress(Exception):
                why = self.ended() or ""
        elif waiting and isinstance(self.process, McpSocket):
            # A running server's socket (the run's relay): its bridge on the host answers what it cannot serve with
            # the reason - an end without one is its bridge's own (it was stopped, it crashed) - or the human gave the
            # start another instance of it (McpRelay.switch: sandbox-ai mcp change).
            why = getattr(self.process, "ended_why", None) or \
                "its bridge on the host closed the connection without an answer: it was stopped or it ended"
        if first:
            with self.lock:
                self.gone = said + (f" ({why})" if why else "") + f"; {mcp_show_hint(self.name)}"
            # Its first request is answered with that (client_line); the connection ends then, or after a while.
            closing = threading.Timer(MCP_GONE_GRACE, self.close_connection)
            closing.daemon = True
            with contextlib.suppress(RuntimeError):
                closing.start()
                return
        if waiting:
            said += (f" ({why})" if why else "") + f"; {mcp_show_hint(self.name)}"
            if self.ended is not None and not re.match(r"exit status [1-9]|ended by signal", why):
                # (a non-zero exit is recorded by the container's watch with its fix: mcp.ContainerWatch.ended)
                mcp_failure_record(f"MCP server {self.name or '?'} ended before it answered",
                                   why or "no reason was given", "read the server's log: sandbox-ai mcp show "
                                   f"{str(self.name or 'NAME').partition('.')[0]}")
        for key, request in open_requests.items():
            if request["method"] == self.ASKED:
                continue  # the relay's own question: no answer the agent waits for
            with contextlib.suppress(ValueError, OSError):
                ident = json.loads(key)
                unread = key in self.unread  # open when an answer that could not be read was dropped
                if request["method"] == "tools/call" or request.get("tool"):
                    self.gateway.emit("sandbox-ai-mcp-call", {
                        "event": "result", "id": ident, "tool": request.get("tool"), "bytes": 0, "is_error": True,
                        "server_ended": True, **({"unread": True} if unread else {}),
                        "ms": int((time.monotonic() - request["started"]) * 1000)})
                self.reply(ident, error=(-32000, self.unread_text() if unread else said))
        with contextlib.suppress(OSError):
            self.connection.shutdown(socket.SHUT_RDWR)

    def close_connection(self):
        with contextlib.suppress(OSError):
            self.connection.shutdown(socket.SHUT_RDWR)

    def observe_pending(self):
        """A line the relay cannot tell to one request may be any pending call's result: each pending call counts as
        answered by its tool before the agent reads it (an untrusted one taints: fail closed)."""
        with self.lock:
            calls = [request["tool"] for request in self.pending.values() if request.get("tool")]
        for tool in calls:
            self.gateway.observe(tool)

    def dropped(self, line, why, **more):
        """A server LINE not passed on: it could carry a request the relay cannot judge."""
        self.gateway.emit("sandbox-ai-mcp-call", {"event": "dropped", "bytes": len(line), "why": why, **more})
        return b""

    def unread_text(self):
        return ("sandbox-ai: the server's answer could not be read (too deep or too long) and was not passed on; "
                + mcp_show_hint(self.name))

    def dropped_batch(self, items, line):
        """A JSON-RPC batch (an array) of the server's, dropped whatever it holds (review 2026-12-02 r2-2; until then only
        one with a request in it was): MCP has none since 2025-06-18, and what the relay vets (a tool list against its pin,
        the contents and notifications for taint, a request of the server's against the rules) it vets message by message
        - a client that still reads batches would have taken the answers and the text past all of it. A request of the
        agent's that an answer in the batch belonged to is answered with an error at once (a question of the relay's own
        ends as an error answer), so it does not wait for ever. The drop is recorded before anyone is answered (as
        refuse and dropped_unread do): whoever has the answer finds its record."""
        self.observe_pending()
        answered = []
        out = b""
        for item in items[:1000]:
            if not isinstance(item, dict) or "method" in item or "id" not in item:
                continue
            with self.lock:
                key = json.dumps(item["id"])
                request = self.pending.pop(key, None) or self.cancelled.pop(key, None)
                self.listens.pop(key, None)
                self.unread.discard(key)
            if request is not None:
                answered.append((item, request))
        ids = [item["id"] for item, _ in answered]
        self.dropped(line, "a JSON-RPC batch (MCP has none since 2025-06-18)", **({"answered": ids[:100]} if ids else {}))
        for item, request in answered:
            if request["method"] == self.ASKED:
                out += self.listed(request, {"jsonrpc": "2.0", "id": item["id"], "error": {"code": -32600,
                                                                                          "message": "a batch"}})
            else:
                if request["method"] == "tools/call" or request.get("tool"):
                    self.gateway.emit("sandbox-ai-mcp-call", {
                        "event": "result", "id": item["id"], "tool": request.get("tool"), "bytes": 0,
                        "is_error": True, "unread": True, "ms": int((time.monotonic() - request["started"]) * 1000)})
                self.reply(item["id"], error=(-32600, "sandbox-ai: the server answered in a JSON-RPC batch (MCP has "
                                                      "none since 2025-06-18); it was not passed on"))
        return out

    def dropped_unread(self, line):
        """A server LINE that looks like JSON but cannot be read, dropped (the human's decision, 2026-11-25). The run
        was tainted for the pending calls already (observe_pending). The agent is told at once when exactly one of
        its requests is open (it was that one's answer); with several, none is answered (their own answers may still
        come) and each that the server's end leaves open is said to have ended so (server_ended)."""
        with self.lock:
            open_now = {key: request for key, request in self.pending.items() if request["method"] != self.ASKED}
            only = next(iter(open_now)) if len(open_now) == 1 else None
            if only is not None:
                request = self.pending.pop(only)
            else:
                self.unread.update(open_now)
        ids = []
        for key in list(open_now)[:100]:
            with contextlib.suppress(ValueError):
                ids.append(json.loads(key))
        self.dropped(line, "not one JSON message the relay can read", pending=ids,
                     **({"answered": ids[0]} if only is not None else {}))
        if only is not None:
            ident = json.loads(only)
            if request["method"] == "tools/call" or request.get("tool"):
                self.gateway.emit("sandbox-ai-mcp-call", {
                    "event": "result", "id": ident, "tool": request.get("tool"), "bytes": len(line),
                    "is_error": True, "unread": True, "ms": int((time.monotonic() - request["started"]) * 1000)})
            self.reply(ident, error=(-32000, self.unread_text()))
        return b""

    def server_line(self, line):
        """One line of the server's: passed on, held while what it asks of the agent's side is judged (b""), or
        changed (a filtered list, the handshake's capabilities, a refusal in place of what was refused)."""
        message, readable = None, False
        # A line longer than MCP_LINE_LIMIT is read in pieces (the first has no newline, the rest follow up to the one
        # that ends it). The pieces after a dropped one are dropped too: they were passed on as lines of their own, and
        # the agent's parser joined them - a request of the server's in them unjudged.
        continuing, self.oversize = self.oversize, False
        if continuing and self.gateway.requests != "relay":
            self.oversize = not line.endswith(b"\n")
            self.observe_pending()
            return b""
        if len(line) <= MCP_LINE_LIMIT:
            with contextlib.suppress(ValueError, RecursionError):
                message, readable = json.loads(line), True
        if not readable:
            # Not readable (too long, too deep, not JSON): it may be any pending call's result (fail closed, above).
            self.observe_pending()
            if line.lstrip()[:1] in (b"{", b"[") and self.gateway.requests != "relay":
                self.oversize = not line.endswith(b"\n")  # (the rest of a line read in pieces follows)
                # It looks like JSON the agent's parser might read otherwise (a nesting Python refuses, say): a request
                # of the server's in it would reach the agent unjudged. Plain text (a server's log line) passes. Only
                # the run's relay drops it - the one judging point, which holds the run's taint; the server's own end
                # passes it on to it as it came.
                return self.dropped_unread(line)
            return line
        if isinstance(message, list):
            if self.gateway.requests != "relay":
                return self.dropped_batch(message, line)
            self.observe_pending()
            return line
        if not isinstance(message, dict):
            self.observe_pending()
            return line
        if "method" in message:
            try:
                _, duplicated = Ruleset.parse_json(line.decode("utf-8"))
            except ValueError:  # UnicodeDecodeError too: JSON the agent reads as UTF-8 only
                duplicated = True
            if duplicated and self.gateway.requests != "relay":
                return self.dropped(line, "a key given twice (parsers read such messages differently)")
            if "id" in message:
                return self.server_request(message, line)
            return self.server_notification(message, line)
        if "id" not in message:
            return line
        with self.lock:
            key = json.dumps(message["id"])
            request = self.pending.pop(key, None) or self.cancelled.pop(key, None)
            self.listens.pop(key, None)
            self.unread.discard(key)
        if request is None:
            self.observe_pending()  # a reply that matches no call may be any pending call's: fail closed, as above
            return line
        if request["method"] == "tools/list":
            return self.filtered(message, line, request)
        if request["method"] in McpToolPins.METHODS:  # prompts/list, resources/list, resources/templates/list
            return self.vetted(message, line, request)
        if request["method"] == "initialize":
            return self.handshake(*self.vet_instructions(message, line))
        if request["method"] == "server/discover":
            return self.discovered(*self.vet_instructions(message, line), request)
        if request["method"] == self.ASKED:
            return self.listed(request, message)
        if request["method"] in self.TASKS:
            return self.task_answer(message, line, request)
        if request["method"] == "tools/call" or request.get("tool"):  # a tool call, or another act (act)
            return self.call_answer(message, line, request)
        return line

    def record_result(self, message, line, request, **more):
        result = message.get("result") if isinstance(message.get("result"), dict) else {}
        kind = result.get("resultType")
        failed = "error" in message or result.get("isError") is True
        # (the run's own secret values masked too, as in the call's arguments: an error text that repeats a key it
        # was given reached the call log - review 2026-12-02 r2-5)
        why = self.gateway.recorded(mcp_error_text(message)) if failed else None
        self.gateway.emit("sandbox-ai-mcp-call", {
            "event": "result", "id": message["id"], "tool": request.get("tool"), "bytes": len(line),
            "is_error": failed, **({"why": why} if why else {}),
            **({"result_type": str(kind)[:40]} if kind not in (None, "complete") else {}), **more,
            "ms": int((time.monotonic() - request["started"]) * 1000)})

    def call_answer(self, message, line, request):
        """The answer to a tool call or another act: recorded and counted as the tool's (taint); a task's handle is
        remembered; input requests (MRTR), URL elicitations (-32042) and uploads are judged before the agent sees
        them."""
        result = message.get("result") if isinstance(message.get("result"), dict) else None
        error = message.get("error") if isinstance(message.get("error"), dict) else None
        kind = result.get("resultType") if result is not None else None
        task = None
        if result is not None and (kind == "task" or isinstance(result.get("task"), dict)) and \
                not self.task_text(result):
            # 2026-07-28's tasks extension (resultType "task", taskId) or 2025-11-25's ({"task": {"taskId"}}): a
            # handle, no content yet; the result comes later (tasks/result, tasks/get) and taints as this tool's.
            task = result.get("taskId") if kind == "task" else result["task"].get("taskId")
            self.gateway.note_task(task, request.get("tool"))
        else:
            self.gateway.observe(request.get("tool"))  # before the agent reads the result
            if request["method"] in self.gateway.CONTENT_METHODS:  # a resource's or a prompt's contents: the server's text
                self.gateway.observe_content(request["method"])
        self.record_result(message, line, request, **({"task": str(task)[:200]} if isinstance(task, str) else {}))
        if self.gateway.ssh is not None and request["method"] == "tools/call" and message.get("result") is not None:
            self.gateway.ssh_answer(request.get("tool"), message, request)
        if kind == "input_required":
            requests = result.get("inputRequests")
            items = [(entry.get("method") if isinstance(entry, dict) else None,
                      entry.get("params") if isinstance(entry, dict) else None)
                     for entry in (requests.values() if isinstance(requests, dict) else [])]
            state = result.get("requestState")
            return self.judge(message, line, request, items, "input_required",
                              then=lambda: self.allow_retry(request, state))
        if kind == "upload_required":
            uploads = result.get("uploads") if isinstance(result.get("uploads"), list) else []
            return self.judge(message, line, request, [("files/upload", {"uploads": uploads[:50]})],
                              "upload_required", then=lambda: self.allow_retry(request, result.get("requestState")))
        if error is not None and error.get("code") == -32042:  # 2025-11-25: URLElicitationRequiredError
            data = error.get("data") if isinstance(error.get("data"), dict) else {}
            elicitations = data.get("elicitations") if isinstance(data.get("elicitations"), list) else []
            return self.judge(message, line, request, [("elicitation/create", item) for item in elicitations],
                              "url_elicitation", as_error=True)
        return line

    # What a task's answer holds besides the bookkeeping (id, status, times): text the model may read. A "handle" that
    # carries any is a result - the call's, whatever the server calls it - and taints at once.
    TASK_TEXT = ("content", "structuredContent", "isError", "result", "error", "statusMessage", "inputRequests")

    @classmethod
    def task_text(cls, result):
        """Whether RESULT (a task's handle or status) carries text the model may read."""
        inner = result.get("task") if isinstance(result.get("task"), dict) else {}
        return any(key in result or key in inner for key in cls.TASK_TEXT)

    def allow_retry(self, request, state):
        if request.get("tool") and request.get("digest"):
            self.gateway.allow_retry((request["tool"], request["digest"], state if isinstance(state, str) else ""))

    def task_answer(self, message, line, request):
        """The answer to tasks/get or tasks/result: a task's result is recorded and taints as its tool's; input it
        asks for (2026-07-28's extension: status input_required, inputRequests) is judged."""
        result = message.get("result") if isinstance(message.get("result"), dict) else None
        task = request.get("task")
        if result is None or request["method"] not in ("tasks/get", "tasks/result"):
            return line
        requests = result.get("inputRequests")
        if isinstance(requests, dict) and requests:
            if any(key in result for key in self.TASK_TEXT if key != "inputRequests"):
                self.gateway.observe_task(task)  # (text beside the input requests: tainted before it is judged)
            items = [(entry.get("method") if isinstance(entry, dict) else None,
                      entry.get("params") if isinstance(entry, dict) else None) for entry in requests.values()]
            return self.judge(message, line, {**request, "tool": self.gateway.task_tool(task)}, items, "task",
                              as_error=True)
        if request["method"] == "tasks/result" or self.task_text(result) or result.get("status") in ("completed",
                                                                                                      "failed"):
            self.gateway.observe_task(task)
            self.record_result(message, line, {**request, "tool": self.gateway.task_tool(task)},
                               **({"task": task} if task else {}))
        return line

    def server_notification(self, message, line):
        """A notification of the server's: passes; a task's status that carries its result (2026-07-28's
        notifications/tasks) taints as its tool's; one that asks for input is judged (refused: not passed on)."""
        method, params = message.get("method"), message.get("params")
        if method in self.gateway.CONTENT_NOTIFICATIONS and self.notification_text(method, params):
            self.gateway.observe_content(method)  # (before the agent reads it)
        if isinstance(method, str) and method.startswith("notifications/tasks") and isinstance(params, dict):
            requests = params.get("inputRequests")
            if isinstance(requests, dict) and requests:
                items = [(entry.get("method") if isinstance(entry, dict) else None,
                          entry.get("params") if isinstance(entry, dict) else None) for entry in requests.values()]
                return self.judge(message, line, {"method": method, "tool": self.gateway.task_tool(
                    params.get("taskId"))}, items, "task", drop=True)
            if self.task_text(params) or params.get("status") in ("completed", "failed"):
                self.gateway.observe_task(params.get("taskId"))
        return line

    @staticmethod
    def notification_text(method, params):
        """Whether the notification METHOD with PARAMS carries text a server wrote for the agent: a log message's data,
        a progress notice's message, anything of a resource's update beyond its uri (its contents, title, text)."""
        if not isinstance(params, dict):
            return False
        if method == "notifications/message":
            return params.get("data") not in (None, "") or isinstance(params.get("logger"), str)
        if method == "notifications/progress":
            return isinstance(params.get("message"), str) and bool(params["message"])
        return any(key not in ("uri", "_meta") for key in params)

    def server_request(self, message, line):
        """A request of the server's to the agent (every revision before 2026-07-28): bookkeeping passes; anything
        else is judged in a thread of its own (the server's other lines go on meanwhile): allowed, it goes to the
        agent and its answer is recorded; refused, the relay answers the server."""
        method, ident = message.get("method"), message.get("id")
        if not isinstance(method, str) or method in MCP_SERVER_PASSED:
            return line
        if not self.judging_slot():
            self.answer_server(ident, method, f"more than {MCP_JUDGING_LIMIT} requests of the server's wait for "
                                              "an answer of the human's")
            return b""

        def run():
            try:
                allowed, reason = self.gateway.decide_request(method, message.get("params"), ident, "request",
                                                              self.client)
                if allowed:
                    with self.lock:
                        if len(self.server_pending) < MCP_PENDING_LIMIT:
                            self.server_pending[json.dumps(ident)] = {"method": method, "started": time.monotonic()}
                    with contextlib.suppress(OSError):
                        self.send(line)
                else:
                    self.answer_server(ident, method, reason)
            finally:
                with self.lock:
                    self.judging -= 1
        threading.Thread(target=run, name="mcp-server-request", daemon=True).start()
        return b""

    def judging_slot(self):
        with self.lock:
            if self.judging >= MCP_JUDGING_LIMIT:
                return False
            self.judging += 1
            return True

    def answer_server(self, ident, method, reason):
        """The relay's answer to a refused request of the server's: an elicitation declined, anything else an
        error that says why."""
        answer = {"jsonrpc": "2.0", "id": ident}
        if method == "elicitation/create":
            answer["result"] = {"action": "decline"}
        else:
            answer["error"] = {"code": -32000, "message": f"sandbox-ai: {reason}"[:2000]}
        with contextlib.suppress(OSError, ValueError):
            self.forward(answer)

    def answered(self, ident, message, size):
        """The agent's answer MESSAGE to a request of the server's: recorded (its size, an elicitation's action;
        never what it holds)."""
        with self.lock, contextlib.suppress(TypeError, ValueError):
            asked = self.server_pending.pop(json.dumps(ident), None)
        if not asked:
            return
        result = message.get("result") if isinstance(message.get("result"), dict) else {}
        action = result.get("action") if asked["method"] == "elicitation/create" else None
        self.gateway.emit("sandbox-ai-mcp-call", {
            "event": "server-answer", "id": ident, "method": asked["method"], "bytes": size,
            "is_error": "error" in message, **({"action": action[:20]} if isinstance(action, str) else {}),
            "ms": int((time.monotonic() - asked["started"]) * 1000)})

    def judge(self, message, line, request, items, via, then=None, as_error=False, drop=False):
        """What the server's answer MESSAGE (its LINE, to REQUEST) asks of the agent's side - ITEMS [(method,
        params)] - judged in a thread of its own: all allowed, the LINE goes on (and THEN runs); one refused, the
        agent gets the request's error instead (a tool call's: an isError result, unless AS_ERROR) - or nothing
        (DROP: a notification)."""
        if not self.judging_slot():
            self.refused_answer(message, request, f"more than {MCP_JUDGING_LIMIT} answers of the server's wait for "
                                                  "an answer of the human's", as_error, drop)
            return b""

        def run():
            try:
                reason = None
                if len(items) > MCP_INPUT_LIMIT:
                    reason = f"the server asks for {len(items)} inputs in one answer (more than {MCP_INPUT_LIMIT})"
                for method, params in [] if reason else items:
                    allowed, why = self.gateway.decide_request(method, params, message.get("id"), via, self.client,
                                                               tool=request.get("tool"))
                    if not allowed:
                        reason = why
                        break
                if reason is None:
                    if then is not None:
                        then()
                    with contextlib.suppress(OSError):
                        self.send(line)
                else:
                    self.refused_answer(message, request, reason, as_error, drop)
            finally:
                with self.lock:
                    self.judging -= 1
        threading.Thread(target=run, name="mcp-server-input", daemon=True).start()
        return b""

    def refused_answer(self, message, request, reason, as_error=False, drop=False):
        if drop or "id" not in message:
            return
        text = f"sandbox-ai: {reason}"[:4000]
        if request["method"] == "tools/call" and not as_error:
            self.reply(message["id"], result=self.error_result(text, request.get("modern")))
        else:
            self.reply(message["id"], error=(-32000, text))

    def vet_instructions(self, message, line):
        """(MESSAGE, LINE) of the server's answer to initialize or server/discover with its "instructions" - text a harness
        may put into the model's context, like a tool's description - checked as the lists are (McpGateway.vet_list, kind
        "instructions": one entry; pinned for the project, a change or hidden text is asked about) and left out of the
        answer when the human did not allow them. Review 2026-12-02 r2-10: they passed as they came, though the tool
        definitions of the same server are pinned for exactly the case that it changes what it tells the model later."""
        result = message.get("result") if isinstance(message, dict) else None
        if not isinstance(result, dict):
            return message, line
        text = result.get("instructions")
        if not isinstance(text, str) or not text:
            self.gateway.vet_list("instructions", [])  # (none: the first sight of none; a text that comes later is new)
            return message, line
        _, out = self.gateway.vet_list("instructions", [{"name": "instructions", "description": text}])
        if not out:
            return message, line
        kept = {key: value for key, value in result.items() if key != "instructions"}
        message = {**message, "result": kept}
        return message, (json.dumps(message) + "\n").encode()

    def discovered(self, message, line, request):
        """The server's answer to server/discover (2026-07-28): what it shows of the server's era is remembered (a
        result or a modern error: modern; any other error: legacy - the client falls back to initialize); a result's
        capabilities are checked as the handshake's are."""
        result = message.get("result")
        error = message.get("error")
        era = "modern" if isinstance(result, dict) or isinstance(error, dict) and error.get("code") in \
            MCP_MODERN_ERRORS else "legacy" if isinstance(error, dict) else None
        if era:
            with self.gateway.lock:
                self.gateway.era = era
        if isinstance(result, dict) and isinstance(request.get("meta"), dict):
            return self.handshake(message, line, meta=request["meta"])
        return line

    def handshake(self, message, line, meta=None):
        """The server's answer to initialize (MESSAGE, its LINE) - or to server/discover (META: the _meta of the
        agent's request, which the relay's own questions carry; no notifications/initialized: 2026-07-28 has no
        session): passed on as it came, or - when it advertises resources or prompts that cannot change - held
        (nothing goes to the agent yet) while the relay asks the server for its lists; listed() or, after
        MCP_PROBE_SECONDS, unanswered() sends it on."""
        result = message.get("result")
        capabilities = result.get("capabilities") if isinstance(result, dict) else None
        tools = capabilities.get("tools") if isinstance(capabilities, dict) else None
        if meta is None:  # a modern client hears of changes on its listen streams only (tools_changed)
            self.list_changed = isinstance(tools, dict) and tools.get("listChanged") is True
        self.gateway.connections.add(self)
        families = [family for family in self.LISTS if isinstance(capabilities, dict)
                    and isinstance(capabilities.get(family), dict)
                    and not capabilities[family].get("listChanged") and not capabilities[family].get("subscribe")]
        if isinstance(capabilities, dict) and "resources" not in families:
            # no resources capability: none published; one that may change: it may publish some
            self.gateway.note_resources(isinstance(capabilities.get("resources"), dict))
        if not families:
            return line
        token = secrets.token_hex(8)  # ids of the relay's own: the agent cannot have used or guess them
        asked = [(f"sandbox-ai-{token}-{number}", family, method, key) for number, (family, method, key) in enumerate(
            (family, method, key) for family in families for method, key in self.LISTS[family])]
        held = {"message": message, "line": line, "open": {ident for ident, *_ in asked}, "families": families,
                "kept": set()}
        held["timer"] = threading.Timer(MCP_PROBE_SECONDS, self.unanswered, args=(held,))
        held["timer"].daemon = True
        with self.lock:
            self.held = held
            for ident, family, _, key in asked:
                self.pending[json.dumps(ident)] = {"method": self.ASKED, "family": family, "key": key,
                                                   "started": time.monotonic()}
        try:
            if meta is None:
                # A server answers no request before the client said it is ready; the agent says so only once it has
                # this very answer. The relay says it in its place (client_line leaves the agent's own out - only
                # when this one was written: a server never hears it twice, and never not at all).
                self.forward({"jsonrpc": "2.0", "method": "notifications/initialized"})
                with self.lock:
                    self.announced = True
            for ident, _, method, _ in asked:
                self.forward({"jsonrpc": "2.0", "id": ident, "method": method,
                              **({"params": {"_meta": meta}} if meta is not None else {})})
            held["timer"].start()
        except (OSError, ValueError, RuntimeError):  # the server's input is gone, no thread for the timer
            with self.lock:
                self.held = None
            return line
        return b""

    def listed(self, request, message):
        """The server's answer MESSAGE to one of the relay's questions (REQUEST: its pending entry): never the
        agent's. With the last one the held answer to initialize goes on, without the capabilities that list
        nothing; an answer after the wait is dropped."""
        result = message.get("result")
        items = result.get(request["key"]) if isinstance(result, dict) else None
        nothing = isinstance(items, list) and not items and not result.get("nextCursor")
        if nothing:  # (the relay's own question: a list seen empty is the first sight of it, McpGateway.note_empty)
            self.gateway.note_empty(request["key"])
        with self.lock:
            held = self.held
            if held is None or message["id"] not in held["open"]:
                return b""
            held["open"].discard(message["id"])
            if not nothing:
                held["kept"].add(request["family"])  # something listed, more pages, an error: the relay does not know
            if held["open"]:
                return b""
            self.held = None
        held["timer"].cancel()
        hidden = [family for family in held["families"] if family not in held["kept"]]
        if "resources" in held["families"]:
            self.gateway.note_resources("resources" in held["kept"])
        if not hidden:
            return held["line"]
        answer = held["message"]
        capabilities = {key: value for key, value in answer["result"]["capabilities"].items() if key not in hidden}
        self.gateway.emit("sandbox-ai-mcp-call", {"event": "capabilities", "hidden": hidden,
                                                  "why": "the server advertises them and lists nothing"})
        return (json.dumps({**answer, "result": {**answer["result"], "capabilities": capabilities}}) + "\n").encode()

    def unanswered(self, held):
        """The wait for the server's lists is over (the timer of HELD): its answer to initialize goes to the agent
        as it came."""
        with self.lock:
            if self.held is not held:
                return
            self.held = None
        self.gateway.emit("sandbox-ai-mcp-call", {"event": "capabilities", "unanswered": True,
                                                  "why": f"no lists from the server within {MCP_PROBE_SECONDS} s"})
        with contextlib.suppress(OSError):
            self.send(held["line"])

    def filtered(self, message, line, request=None):
        """A tools/list answer without the tools every call of which is denied, and - in the run's relay - checked
        against the definitions pinned for the project (McpGateway.vet_tools: a changed or new tool is asked about).
        REQUEST: the list request's entry (a page after the first has a cursor)."""
        result = message.get("result")
        tools = result.get("tools") if isinstance(result, dict) else None
        if not isinstance(tools, list):
            return line
        tools, vetted = self.gateway.vet_tools(tools, more=bool((request or {}).get("more")),
                                               partial=bool(isinstance(result.get("nextCursor"), str)
                                                            and result["nextCursor"]))
        if vetted:
            result = {**result, "tools": tools}
            message = {**message, "result": result}
            line = (json.dumps(message) + "\n").encode()
        hidden = [tool["name"] for tool in tools if isinstance(tool, dict) and isinstance(tool.get("name"), str)
                  and self.gateway.rules.hidden(self.gateway.server, tool["name"])]
        if not hidden:
            return line
        self.gateway.emit("sandbox-ai-mcp-call", {"event": "list", "hidden": [name[:200] for name in hidden[:100]]})
        kept = [tool for tool in tools if not (isinstance(tool, dict) and tool.get("name") in hidden)]
        return (json.dumps({**message, "result": {**result, "tools": kept}}) + "\n").encode()


    def vetted(self, message, line, request):
        """The answer to prompts/list, resources/list or resources/templates/list: checked against the definitions
        pinned for the project (McpGateway.vet_list, as a tools/list is); what is not approved leaves the list."""
        kind = McpToolPins.METHODS[request["method"]]
        result = message.get("result")
        items = result.get(McpToolPins.LISTS[kind][0]) if isinstance(result, dict) else None
        if not isinstance(items, list):
            return line
        kept, vetted = self.gateway.vet_list(kind, items, more=bool(request.get("more")),
                                             partial=bool(isinstance(result.get("nextCursor"), str)
                                                          and result["nextCursor"]))
        if not vetted:
            return line
        return (json.dumps({**message, "result": {**result, McpToolPins.LISTS[kind][0]: kept}}) + "\n").encode()


MCP_RUN_DIR = Path("/run/sandbox-mcp")              # agent side: the supervisor's per-run relays
MCP_UPSTREAM_DIR = Path("/sandbox/mcp-upstream")    # supervisor side: the servers' sockets, hidden from the agent


def connect_socket_file(sock, name, dir_fd=None, timeout=MCP_CONNECT_SECONDS):
    """Connect SOCK to the Unix socket NAME (in the directory DIR_FD if given) without following a link: the
    socket's directory is the MCP server sandbox's to write, and a link it put there would resolve in the
    supervisor's own file system (its control socket, say). The socket file is opened (O_PATH, O_NOFOLLOW), checked
    to be a socket, and connected through its descriptor, waiting at most TIMEOUT seconds (a server that takes no
    more connections, its backlog full, is a refusal: socket.timeout); SOCK blocks again afterwards."""
    fd = os.open(name, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=dir_fd)
    try:
        if not stat.S_ISSOCK(os.fstat(fd).st_mode):
            raise OSError(errno.ENOTSOCK, f"{name} is no socket (a link or file the server put there?)")
        sock.settimeout(timeout)
        sock.connect(f"/proc/self/fd/{fd}")
        sock.settimeout(None)
    finally:
        os.close(fd)


class McpSocket:
    """A running MCP server's socket in the place of a server process (mcp_serve's SPAWN): stdin and stdout
    are its two directions; closing stdin ends the requests, so the server's end finishes its answers. PATH is
    reached without following a link (connect_socket_file); DIR_FD: PATH is a name in that directory (a server
    attached during the run, its directory handed over as a descriptor).

    RENEW (McpRelay.renewal, set by the relay that made it: () -> (socket, generation)): the relay connects to the
    server when the agent's connection is accepted, before the agent's first line. A switch (`sandbox-ai mcp change`)
    that finds this connection before it carried anything of the agent's does not end it: it is made again for the
    new instance (by the side that reads or writes it next), and the agent's first request reaches that one. Ending
    it dropped that request without a word: nothing was open yet for the relay to answer, and the agent's bridge,
    whose first connection had no initialize yet, ended for good (GitHub CI of 0.2.84, 3.11)."""

    class Input:
        def __init__(self, owner):
            self.owner = owner

        def write(self, data):
            return self.owner.carrying().write(data)

        def flush(self):
            self.owner.writer.flush()

        def close(self):
            owner = self.owner
            with owner.lock:
                owner.carried = True  # (the agent's end passed on: a switch ends this connection from now on)
                owner.lock.notify_all()
                writer, sock = owner.writer, owner.sock
            with contextlib.suppress(OSError):
                writer.close()
                sock.shutdown(socket.SHUT_WR)

    class Output:
        def __init__(self, owner):
            self.owner = owner

        def readline(self, size=-1):
            while True:
                reader = self.owner.reader
                try:
                    line = reader.readline(size)
                except (OSError, ValueError):  # (closed by the side that made it again meanwhile)
                    if not self.owner.renewed(reader):
                        raise
                    continue
                if line or not self.owner.renewed(reader):
                    return line

    def __init__(self, path, dir_fd=None):
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            connect_socket_file(sock, str(path), dir_fd)
        except OSError:
            sock.close()
            raise
        self.lock = threading.Condition(threading.Lock())
        # GENERATION: the relay's switches before the instance this connection reaches; CARRIED: a byte of the agent's
        # (or its end) went to it, so a switch ends it (the requests open on it are answered with ENDED_WHY); STALE: the
        # WHY of a switch that found it carrying nothing, while it waits to be made again.
        self.renew, self.generation, self.carried, self.stale, self.ended_why = None, 0, False, None, None
        # UNREACHABLE: made again after a switch, the new instance could not be reached; SWITCHES: the switches seen;
        # RENEWING: one side makes it again (the other waits for that: never two connections to the new instance).
        self.unreachable, self.switches, self.renewing, self.closed = False, 0, False, False
        self.sock, self.reader, self.writer = sock, sock.makefile("rb", buffering=MCP_READ_BUFFER), sock.makefile("wb")
        self.stdin, self.stdout = self.Input(self), self.Output(self)

    def switched(self, why, generation):
        """McpRelay.switch to its GENERATION: a connection that carried something ends (WHY: what its open requests are
        answered with); one that carried nothing is made again for the new instance when it is next read or written."""
        with self.lock:
            if self.generation >= generation:
                return  # (made for that instance already)
            self.switches += 1
            self.lock.notify_all()
            if self.carried or self.renew is None:
                self.ended_why = why
            else:
                self.stale = why
            with contextlib.suppress(OSError):
                self.sock.shutdown(socket.SHUT_RDWR)

    def carrying(self):
        """The writer for the agent's next bytes - the new instance's when a switch found this connection unused. One a
        switch ended (or whose new instance cannot be reached) ends the write with why (ConnectionAbortedError), not
        with a broken pipe: the reading side answers the requests open on it with the same (McpConnection.server_ended)."""
        while True:
            with self.lock:
                if self.closed:  # (never made again: ends the write instead of asking renewed() for ever)
                    raise ConnectionAbortedError(errno.ECONNABORTED, self.ended_why or "the connection to the MCP "
                                                 "server was closed")
                if self.stale is None or self.carried:
                    self.carried = True
                    self.lock.notify_all()
                    if self.ended_why is not None:
                        raise ConnectionAbortedError(errno.ECONNABORTED, self.ended_why)
                    return self.writer
                reader = self.reader
            self.renewed(reader, reading=False)

    def renewed(self, reader, reading=True):
        """A read on READER ended (READING; else the agent's side is about to write): True when this connection
        reaches another instance now (made again here, or by the other side meanwhile), False when it ends. Its new
        instance unreachable, the reading side ends only once the agent's first bytes went (or its end): the request
        they carry is open then, and answered with why (McpConnection.server_ended) instead of finding the connection
        closed."""
        while True:
            with self.lock:
                if self.reader is not reader:
                    return True
                if self.closed:
                    return False
                if self.stale is None or self.carried:
                    if not reading or not self.unreachable or self.carried:
                        return False
                    self.lock.wait_for(lambda: self.carried or self.stale is not None or self.reader is not reader
                                       or self.closed)
                    continue
                if self.renewing:  # (the other side makes it again: its connection is this side's too)
                    self.lock.wait_for(lambda: not self.renewing or self.reader is not reader or self.closed)
                    continue
                why, switches, self.renewing = self.stale, self.switches, True
            try:
                sock, generation = self.renew()
            except OSError as exc:
                with self.lock:
                    self.renewing = False
                    self.lock.notify_all()
                    if self.switches == switches and self.reader is reader and self.stale is not None:
                        self.stale, self.unreachable = None, True
                        self.ended_why = f"{why} (its new instance cannot be reached: {exc.strerror or exc})"
                continue
            except BaseException:
                with self.lock:
                    self.renewing = False
                    self.lock.notify_all()
                raise
            old = None
            with self.lock:
                self.renewing = False
                self.lock.notify_all()
                # Only while no switch came since it was asked for: made across a second one, it reaches the instance
                # that one replaced (its limits and folders, or one stopped meanwhile) - made again for the newest.
                if (self.switches == switches and not self.closed and self.reader is reader
                        and self.stale is not None and not self.carried and generation > self.generation):
                    old = (self.sock, self.reader, self.writer)
                    self.sock, self.reader, self.writer = sock, sock.makefile("rb", buffering=MCP_READ_BUFFER), sock.makefile("wb")
                    self.generation, self.stale, self.unreachable, self.ended_why = generation, None, False, None
            if old is None:  # switched again while it was made (or ended meanwhile): anew, for the newest instance
                sock.close()
                continue
            with contextlib.suppress(OSError):
                old[0].shutdown(socket.SHUT_RDWR)
            for part in (old[1], old[2], old[0]):
                with contextlib.suppress(OSError, ValueError):
                    part.close()
            return True

    def wait(self):
        return 0

    def close(self):
        """Its descriptors closed now, not when the cycle collector finds them (its two directions refer to it): the
        reader and writer made of the socket hold the socket's descriptor each until they are closed. Shut down
        first, so that a read still waiting on it ends (closing a reader another thread reads from waits for that)."""
        with self.lock:
            self.closed = True
            self.lock.notify_all()
            parts = (self.reader, self.writer, self.sock)
        with contextlib.suppress(OSError):
            parts[2].shutdown(socket.SHUT_RDWR)
        for part in parts:
            with contextlib.suppress(OSError, ValueError):
                part.close()


def start_hook_server(config, broker=None, taint=None, secret_values=(), path=None, log=None, stop=None):
    """The supervisor's answer to the agent's hooks (see HookServer) on PATH (HOOK_SOCKET) until STOP is set, with
    CONFIG's rules {"agent", "rules": [rulesets]}; LOG: tools.jsonl in the log directory. Returns once the socket
    is open to the agent."""
    path = Path(path or HOOK_SOCKET)
    path.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
    log = log or (LOG_DIR / "tools.jsonl" if LOG_DIR.is_dir() else None)
    server = HookServer(Ruleset(config.get("rules", [])), broker, taint, log, secret_values)
    thread = threading.Thread(target=server.serve, args=(path, stop), daemon=True)
    thread.start()
    server.ready.wait(5)
    return thread


class McpRelay:
    """One MCP relay of the supervisor, as it is closed again (`sandbox-ai mcp detach --live`): its listening
    socket and the connections it serves (cut with it), its gateway, and for a server attached during the run the
    descriptor of the server's socket directory (DIR_FD), through which alone it reaches the server."""

    def __init__(self, gateway, dir_fd=None, upstream=None):
        self.gateway, self.dir_fd = gateway, dir_fd
        # UPSTREAM: a start's relay reaches its server's socket by this path (mounted at the start) until `sandbox-ai
        # mcp change` hands it the socket directory of another instance (switch); UPSTREAMS: the server connections
        # made, which a switch ends.
        self.upstream, self.upstreams = upstream, weakref.WeakSet()
        self.listener, self.connections, self.closed = None, set(), False
        self.generation = 0  # counts the switches (connect: a connection made across one is made again)
        self.lock = threading.Lock()
        self.ready = threading.Event()

    def listening(self, listener):
        """mcp_serve's listener; False when the relay was closed meanwhile (then it is closed here)."""
        with self.lock:
            if not self.closed:
                self.listener = listener
        self.ready.set()
        if self.listener is not listener:
            listener.close()
            return False
        return True

    def add(self, connection):
        with self.lock:
            if self.closed:
                return False
            self.connections.add(connection)
            return True

    def discard(self, connection):
        with self.lock:
            self.connections.discard(connection)

    def connect(self):
        """The server's socket (McpSocket) through the directory descriptor; never once the relay is closed (its
        descriptor's number may name another file then). The lock is held only to take a copy of the descriptor
        (dup): the connection, which waits for the server (MCP_CONNECT_SECONDS at most), is made without it, so that
        a server that takes no connections never holds up close() or add() (nor the control socket with them)."""
        for _ in range(5):
            with self.lock:
                if self.closed or (self.dir_fd is None and self.upstream is None):
                    raise OSError(errno.ECONNREFUSED, "the MCP server was detached from this sandbox")
                fd = os.dup(self.dir_fd) if self.dir_fd is not None else None
                generation, upstream = self.generation, self.upstream
            try:
                made = McpSocket("server.sock", fd) if fd is not None else McpSocket(upstream)
            finally:
                if fd is not None:
                    os.close(fd)
            with self.lock:
                if self.generation == generation:
                    made.renew, made.generation = self.renewal, generation
                    self.upstreams.add(made)
                    return made
            # A switch came while it was made (it waits for the server): it is the old instance's, which a switch's
            # snapshot did not hold; made again for the new one.
            made.close()
        raise OSError(errno.ECONNREFUSED, "the MCP server was switched again and again while it was connected to")

    def renewal(self):
        """(socket, generation): a new connection to the instance the relay reaches now, for a connection a switch
        found carrying nothing yet (McpSocket.renewed); made without the lock, as connect's."""
        with self.lock:
            if self.closed or (self.dir_fd is None and self.upstream is None):
                raise OSError(errno.ECONNREFUSED, "the MCP server was detached from this sandbox")
            fd = os.dup(self.dir_fd) if self.dir_fd is not None else None
            generation, upstream = self.generation, self.upstream
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            connect_socket_file(sock, "server.sock" if fd is not None else str(upstream), fd)
        except OSError:
            sock.close()
            raise
        finally:
            if fd is not None:
                os.close(fd)
        return sock, generation

    def switch(self, dir_fd, why):
        """`sandbox-ai mcp change`: from now on every connection reaches the server in the socket directory DIR_FD
        (taken over: another instance of the same server, with the start's new limits or folders). The listener stays
        (the agent's bridge connects where it did); each server connection made before ends, so that the requests open
        on it are answered with WHY (McpConnection.server_ended) and the agent's next connection reaches the new one.
        False (DIR_FD closed) when the relay is closed."""
        with self.lock:
            if self.closed:
                os.close(dir_fd)
                return False
            old, self.dir_fd, self.upstream = self.dir_fd, dir_fd, None
            self.generation += 1
            generation, made = self.generation, list(self.upstreams)
        if old is not None:
            with contextlib.suppress(OSError):
                os.close(old)
        with self.gateway.lock:  # (the era the old instance showed is not the new one's: a legacy image updated to 2026-07-28)
            self.gateway.era = None
        for upstream in made:
            upstream.switched(why, generation)
        return True

    def close(self):
        """Stop accepting, cut the connections (the agent's end sees the server go), give the descriptor back."""
        with self.lock:
            if self.closed:
                return False
            self.closed = True
            listener, connections, fd, self.dir_fd = self.listener, list(self.connections), self.dir_fd, None
        if fd is not None:
            with contextlib.suppress(OSError):
                os.close(fd)
        for connection in connections:
            with contextlib.suppress(OSError):
                connection.shutdown(socket.SHUT_RDWR)
        if listener is not None:
            with contextlib.suppress(OSError):
                listener.shutdown(socket.SHUT_RDWR)  # wakes the accept() of mcp_serve
            with contextlib.suppress(OSError):
                listener.close()
        return True


class McpRelays:
    """The supervisor's MCP relays of this run by server name: the start's (their servers' sockets mounted at
    UPSTREAM_DIR, hidden from the agent) and those `sandbox-ai mcp attach --live` opens during the run (the server's
    socket directory handed over the control socket as a descriptor: no mount, nothing the agent can reach). The
    agent's bridge reaches RUN_DIR/NAME/server.sock. Here the run is known: the rules for tainted runs hold,
    questions go to the run's BROKER, results of untrusted tools taint the run, calls are logged to LOG
    (mcp-calls.jsonl). LIVE: RUN_DIR was made before the agent started, so the agent sees it read-only (Firejail's
    --read-only holds for what is made in it later): only then are relays opened during the run. CUT(): the run's
    kill switch as it holds (RuntimeNetwork.cut_view), for the servers whose configuration says "network" (see
    McpGateway.cut_refusal)."""

    def __init__(self, broker=None, taint=None, run_dir=None, upstream_dir=None, log=None, live=False, cut=None,
                 secret_values=(), resources_mirror=None):
        self.broker, self.taint, self.live, self.cut = broker, taint, live, cut
        # RESOURCES_MIRROR: where the proxy reads which servers publish MCP resources (record_resources).
        self.resources_mirror, self.published = Path(resources_mirror) if resources_mirror else None, {}
        # The run's secret values: [redacted] in every gateway's records and questions (McpGateway VALUES).
        self.values = sorted({v for v in secret_values if isinstance(v, str) and len(v) >= 6}, key=len, reverse=True)
        LIVE_SECRETS.hold(self)  # (and every value `secrets give --env` gives while it runs)
        self.run_dir, self.upstream_dir = Path(run_dir or MCP_RUN_DIR), Path(upstream_dir or MCP_UPSTREAM_DIR)
        self.log = log or (LOG_DIR / "mcp-calls.jsonl" if LOG_DIR.is_dir() else None)
        self.out, self.relays, self.threads = None, {}, []
        self.lock = threading.Lock()

    def stream(self):
        if self.out is None:  # (opened for each record: rotated during the run, ROTATED_LOGS)
            self.out = RecordFile(self.log) if self.log else open(os.devnull, "w")  # noqa: SIM115
        return self.out

    def names(self):
        with self.lock:
            return sorted(self.relays)

    def open(self, name, config, dir_fd=None, wait=5):
        """The relay of NAME with the gateway CONFIG: to UPSTREAM_DIR/NAME/server.sock, or (DIR_FD) to server.sock
        in the directory that descriptor holds (taken over: closed with the relay)."""
        directory = self.run_dir / name
        directory.mkdir(mode=0o755, parents=True, exist_ok=True)
        gate = McpGateway(config, self.stream(), asker=self.broker.ask if self.broker is not None else None,
                          taint=self.taint, plain=True, values=self.values)
        if config.get("network") is True and self.cut is not None:
            # A server that reaches the network from a container of its own (the launcher says so): the run's kill
            # switch holds for it here, in the relay every request of the agent passes.
            gate.cut = self.cut
        gate.on_resources = lambda server, value, name=name: self.record_resources(name, value)
        upstream = self.upstream_dir / name / "server.sock"
        relay = McpRelay(gate, dir_fd, None if dir_fd is not None else upstream)
        spawn = relay.connect
        thread = threading.Thread(target=mcp_serve, daemon=True, args=(str(directory / "server.sock"), None),
                                  kwargs={"gateway": gate, "spawn": spawn, "relay": relay, "name": name})
        with self.lock:
            self.relays[name] = relay
        thread.start()
        self.threads.append(thread)
        relay.ready.wait(wait)  # attach() checks that it listens (relay.listener), a start's relay goes on as before
        return relay

    def record_resources(self, name, value):
        """The server NAME publishes MCP resources (VALUE True) or none (False): written to the proxy's mirror
        ({"servers": {NAME: value}}, readable by the proxy user), where the proxy leaves Codex's resource tools out of
        a local model's requests when no server of the request publishes any (runtime.llm_resource_tools_out)."""
        with self.lock:
            self.published[str(name)] = value if isinstance(value, bool) else None
            text = json.dumps({"servers": self.published})
        self.write_mirror(text)

    def forget_resources(self, name):
        """NAME's relay is closed: its record goes from the mirror."""
        with self.lock:
            if self.published.pop(str(name), "gone") == "gone":
                return
            text = json.dumps({"servers": self.published})
        self.write_mirror(text)

    def write_mirror(self, text):
        if self.resources_mirror is None:
            return
        with contextlib.suppress(OSError):
            write_new(self.resources_mirror, text, 0o644)

    def attach(self, name, config, dir_fd):
        """`sandbox-ai mcp attach --live`: open the relay of NAME to the server's socket directory DIR_FD (taken
        over); False (and DIR_FD closed) when this run relays NAME already."""
        if not self.live:
            os.close(dir_fd)
            raise ValueError("this sandbox made no place for MCP servers attached while it runs (started by an older "
                             "version): restart it with the server (sandbox-ai mcp attach NAME START --restart)")
        with self.lock:
            known = name in self.relays
        if known:
            os.close(dir_fd)
            return False
        try:
            relay = self.open(name, config, dir_fd)
            if relay.listener is None:  # not listening within the wait: never reported opened
                raise OSError(errno.ETIMEDOUT, f"the relay of {name} did not open its socket in the sandbox")
        except BaseException:
            with self.lock:
                failed = self.relays.pop(name, None)
            if failed is not None:
                failed.close()
            else:
                with contextlib.suppress(OSError):
                    os.close(dir_fd)
            raise
        relay.gateway.emit("sandbox-ai-mcp-call", {"event": "attached", "live": True})
        return True

    def switch(self, name, dir_fd):
        """`sandbox-ai mcp change NAME START`: the relay of NAME (a start's or one attached live) reaches the server's
        socket directory DIR_FD (taken over) from now on: another instance of it, with this start's new limits or
        folders. The calls open on the old one end with MCP_SWITCHED. False when this run relays no NAME."""
        if not self.live:
            os.close(dir_fd)
            raise ValueError("this sandbox made no place for MCP servers changed while it runs (started by an older "
                             "version): restart it with the change")
        with self.lock:
            relay = self.relays.get(name)
        if relay is None:
            os.close(dir_fd)
            return False
        if not relay.switch(dir_fd, MCP_SWITCHED):
            return False
        relay.gateway.emit("sandbox-ai-mcp-call", {"event": "switched", "live": True})
        return True

    def detach(self, name):
        """`sandbox-ai mcp detach --live`: close the relay of NAME (a start's too) and take its socket away; False
        when this run relays no NAME."""
        with self.lock:
            relay = self.relays.pop(name, None)
        if relay is None:
            return False
        relay.close()
        self.forget_resources(name)
        directory = self.run_dir / name
        with contextlib.suppress(OSError):
            (directory / "server.sock").unlink()
        with contextlib.suppress(OSError):
            directory.rmdir()
        relay.gateway.emit("sandbox-ai-mcp-call", {"event": "detached", "live": True})
        return True


def start_mcp_relays(relays, broker=None, taint=None, who=None, run_dir=None, upstream_dir=None, log=None,
                     registry=None):
    """The supervisor's MCP relays of this run, one per server (RELAYS: {name: gateway configuration}): the
    agent's bridge reaches RUN_DIR/NAME/server.sock, the relay the server's socket in UPSTREAM_DIR (hidden from
    the agent, so it cannot go around). Here the run is known: the rules for tainted runs hold, questions go
    to the run's BROKER, results of untrusted tools taint the run, calls are logged to LOG (mcp-calls.jsonl).
    REGISTRY: the run's McpRelays, which keeps them (so that they can be closed during the run)."""
    if not relays:
        return []
    registry = registry or McpRelays(broker, taint, run_dir, upstream_dir, log)
    threads = []
    for name, config in relays.items():
        registry.open(name, config)
        threads.append(registry.threads[-1])
    return threads


def mcp_answer_refused(connection, reason, wait=MCP_REFUSE_SECONDS):
    """A connection that gets no server (REASON: why, said as sandbox-ai's) answered instead of closed without a word:
    the first request read within WAIT seconds gets an error with the reason - an agent then says why to its human,
    rather than "connection closed" - and the connection is closed. Bounded: at most 64 lines or 1 MiB are read."""
    with connection:
        with contextlib.suppress(OSError, ValueError):
            connection.settimeout(wait)
            stream = connection.makefile("rb")
            read = 0
            for _ in range(64):
                line = stream.readline(1 << 20)
                read += len(line)
                if not line or read > 1 << 20:
                    return
                with contextlib.suppress(ValueError, RecursionError, UnicodeDecodeError):
                    message = json.loads(line)
                    ident = message.get("id") if isinstance(message, dict) and "method" in message else None
                    if isinstance(ident, (str, int)) and not isinstance(ident, bool):
                        connection.sendall((json.dumps({"jsonrpc": "2.0", "id": ident, "error": {
                            "code": -32000, "message": f"sandbox-ai: {reason}"}}) + "\n").encode())
                        return


class ServerFolderCheck:
    """The output of an MCP server's process (an image server's container, a rootfs server's bwrap) that looks at the
    host folders it was given (MOUNTS: [{"path", "dev", "ino"}], mounts_changed) once more when its first line arrives -
    when it is certainly up, and the engine has resolved the paths itself - and ends it there if one is not the folder
    that was checked: the server is stopped at once and its line never reaches the agent, which is told why (LATE gets the
    reason, which the end of the connection says: McpConnection's ended). The check before the start is only as good as
    the path the engine then resolved by itself; a folder the agent could write (an exchange folder, review 0.2.80 F)
    swapped for a link in between would have been the server's /work. Fail closed."""

    def __init__(self, process, mounts, late):
        self.stream, self.process, self.mounts, self.late, self.checked = process.stdout, process, mounts, late, False

    def readline(self, limit=-1):
        line = self.stream.readline(limit)
        if line and not self.checked:
            self.checked = True
            why = mounts_changed(self.mounts)
            if why:
                text = f"the MCP server was stopped: {why}"
                self.late.append(text)
                print(f"agent-sandbox: {text}", file=sys.stderr, flush=True)
                with contextlib.suppress(Exception):
                    mcp_failure_record("MCP server: a folder changed while it started", why,
                                       "start the server again (sandbox-ai mcp stop NAME; the next start starts it) after "
                                       "checking that folder")
                stop_process(self.process, grace=0)
                return b""
        return line

    def __getattr__(self, name):
        return getattr(self.stream, name)


def mcp_serve(socket_path, command, cwd="/work", out=None, gateway=None, spawn=None, relay=None, name=None):
    """Server sandbox: one instance of the stdio MCP server per connection, behind the gateway (GATEWAY: its
    configuration, see McpGateway). Every tool call is written as a line `sandbox-ai-mcp-call {json}` to OUT
    (stderr: on the host, mcp.py writes these to the server's mcp-calls.jsonl). RELAY (McpRelay, the supervisor's
    relays): it keeps the listener and the connections, and closing it ends this loop (returns 0). NAME: the server's
    name (default: the gateway's, else SANDBOX_AI_MCP_NAME), in what a connection it cannot serve is told."""
    out = out or sys.stderr
    gate = gateway if isinstance(gateway, McpGateway) else McpGateway(gateway, out)
    if not isinstance(gateway, McpGateway) and not (isinstance(gateway, dict) and gateway.get("server_requests")):
        # The server's own end (its configuration from mcp.py): every agent reaches it through its run's relay,
        # which judges what the server asks of the agent's side (McpGateway.requests).
        gate.requests = "relay"
    name = name or gate.server or os.environ.get("SANDBOX_AI_MCP_NAME") or None
    server = listen_unix(socket_path)
    if relay is not None and not relay.listening(server):
        return 0
    slots = threading.BoundedSemaphore(MCP_INSTANCE_LIMIT)
    refusing = threading.BoundedSemaphore(MCP_REFUSING)
    mounts = json.loads(os.environ.get("SANDBOX_AI_MCP_MOUNTS") or "[]")  # an image server's host folders

    def refuse(connection, why, fix):
        """CONNECTION gets no server: said in the log, recorded (mcp_failure_record) and answered with WHY."""
        print(f"agent-sandbox: MCP server connection refused: {why}", file=sys.stderr, flush=True)
        mcp_failure_record(f"MCP server {name or '?'}: a connection was refused", why, fix)
        if not refusing.acquire(blocking=False):
            connection.close()
            return

        def answer():
            try:
                mcp_answer_refused(connection, f"the MCP server was not started for this connection ({why}); "
                                               f"{mcp_show_hint(name)}")
            finally:
                refusing.release()
        try:
            threading.Thread(target=answer, daemon=True).start()
        except RuntimeError:
            refusing.release()
            connection.close()
    while True:
        try:
            connection, _ = server.accept()
        except OSError as exc:
            if relay is not None and relay.closed:
                return 0
            if accept_transient(exc):
                continue
            raise
        changed = mounts_changed(mounts)
        if changed:
            refuse(connection, changed, f"start the server again (sandbox-ai mcp stop {name or 'NAME'}; the next start "
                                        "starts it) after checking that folder")
            continue
        if not slots.acquire(blocking=False):
            # Each instance may be a container of its own: an agent opening connections in a loop must not
            # fill the host.
            refuse(connection, f"more than {MCP_INSTANCE_LIMIT} connections to this MCP server at once",
                   "close connections the agent does not use, or wait for the open ones to end")
            continue
        if relay is not None and not relay.add(connection):  # closed meanwhile
            connection.close()
            slots.release()
            return 0

        def run(connection=connection):
            with connection:
                try:
                    if spawn is not None:  # a running server's socket (the supervisor's per-run relay)
                        process = spawn()
                    else:
                        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=cwd,
                                                   stderr=subprocess.PIPE, bufsize=MCP_READ_BUFFER)
                except OSError as exc:
                    print(f"agent-sandbox: MCP server failed: {exc}", file=sys.stderr)
                    if relay is not None:  # never kept until the detach (the answer below is bounded on its own)
                        relay.discard(connection)
                    try:
                        # Answered with the reason, not closed without a word: a server whose bridge on the host is
                        # gone (stopped, crashed, its socket folder removed) or whose process could not be started.
                        why = exc.strerror or str(exc)
                        said = (f"the MCP server is not running: its socket cannot be reached ({why}); the human "
                                "starts it again" if spawn is not None else
                                f"the MCP server could not be started ({why})")
                        mcp_answer_refused(connection, f"{printable_text(said, 300)}; {mcp_show_hint(name)}")
                    finally:
                        slots.release()
                    return
                # Looked at again when the server first answers (see ServerFolderCheck): the check above is only as good
                # as the path the engine then resolves by itself.
                late = []
                if mounts and isinstance(process, subprocess.Popen):
                    process.stdout = ServerFolderCheck(process, mounts, late)
                pump, ended = None, None
                try:
                    # Inside the try: a thread that cannot start (the sandbox's process limit) ends this connection
                    # with its server instance and gives its slot back, instead of keeping both for good.
                    if isinstance(process, subprocess.Popen):
                        tail = StderrTail(hide=gate.hidden)
                        reader = threading.Thread(target=relay_server_stderr,
                                                  args=(process.stderr, None, tail, gate.hidden), daemon=True)
                        reader.start()
                        ended = (lambda process=process, reader=reader, tail=tail, late=late:
                                 late[0] if late else tail.why(process, reader))
                    session = McpConnection(gate, connection, process, ended=ended, name=name)
                    pump = threading.Thread(target=session.pump, daemon=True)
                    pump.start()
                    stream = connection.makefile("rb", buffering=MCP_READ_BUFFER)
                    while True:
                        line = stream.readline(MCP_LINE_LIMIT + 1)
                        if not line:
                            break
                        if len(line) > MCP_LINE_LIMIT:
                            print(f"agent-sandbox: MCP message over {MCP_LINE_LIMIT >> 20} MiB; connection closed",
                                  file=sys.stderr)
                            break
                        session.client_line(line)
                except (OSError, ValueError, RuntimeError) as exc:
                    # The connection ends (the agent sees its server go): a record of why, in the MCP log (the
                    # server's supervisor.log and mcp-calls.jsonl, the run's mcp-calls.jsonl), never the terminal.
                    with contextlib.suppress(Exception):
                        gate.emit("sandbox-ai-mcp-call", {"event": "connection-ended",
                                                          "why": printable_text(record_text(
                                                              f"{type(exc).__name__}: {exc}"), 300)})
                finally:
                    try:
                        if isinstance(process, subprocess.Popen) and process.poll() is not None and ended is not None:
                            # It ended by itself, before the agent's side closed (a crash between calls says nothing
                            # to anyone else): why, in the MCP log - its exit status and its last line of error output.
                            with contextlib.suppress(Exception):
                                why = ended()
                                print(f"agent-sandbox: MCP server process ended by itself: {why}", file=sys.stderr,
                                      flush=True)
                                gate.emit("sandbox-ai-mcp-call", {"event": "server-exited", "why": why})
                        with contextlib.suppress(OSError):
                            process.stdin.close()
                        if isinstance(process, subprocess.Popen):
                            # A server that ignores the end of its input is stopped: it must not keep its slot.
                            stop_process(process, grace=MCP_EOF_GRACE)
                        else:
                            process.wait()
                        if pump is not None and pump.ident is not None:
                            pump.join(30)  # the server's last answers reach the agent before the connection closes
                        getattr(process, "close", lambda: None)()
                    finally:
                        slots.release()
                        if relay is not None:
                            relay.discard(connection)
        try:
            threading.Thread(target=run, daemon=True).start()
        except RuntimeError:  # no thread to be had (the sandbox's process limit): this connection only
            if relay is not None:
                relay.discard(connection)
            connection.close()
            slots.release()
            time.sleep(0.1)


def mcp_bridge_module():
    """The module of MCP_BRIDGE_FILE beside this file (loaded once): the bridge's one implementation, which the agent's
    sandbox starts on its own (sibling_module)."""
    return sibling_module("sandbox_ai_mcp_bridge", MCP_BRIDGE_FILE)


def mcp_bridge_connect(socket_path):
    return mcp_bridge_module().mcp_bridge_connect(socket_path)


def mcp_bridge_replay(socket_path, initialize, initialized, number, answered=None):
    return mcp_bridge_module().mcp_bridge_replay(socket_path, initialize, initialized, number, answered)


def mcp_bridge(socket_path):
    """Agent sandbox: connect the agent's stdio to an MCP server socket (mcp_bridge.py)."""
    return mcp_bridge_module().mcp_bridge(socket_path)


# --- the sandbox's own system call filters (seccomp) --------------------------------------------------------------
#
# Firejail's --seccomp is a list of the calls its release knows to refuse: what a newer kernel adds is allowed by
# itself (io_uring and clone3 were), new namespaces are allowed, no socket family is refused, and the container
# around it has no filter at all (the launcher starts it with seccomp=unconfined: the supervisor and Firejail mount,
# make namespaces and load the firewall). So the sandbox has filters of its own, made here from the calls' names:
#
#   "container": the supervisor installs it on itself before anything else runs; it holds for the firewall's tools,
#       the connection proxy, the display, Firejail and all they start, for good.
#       - what nothing in a sandbox needs, and a flaw in which would be the host's: io_uring, kernel modules, kexec,
#         bpf, perf, the keyring, userfaultfd, files by handle, swap, reboot, process accounting, I/O ports;
#       - a socket only of the families a sandbox uses (unix, inet, inet6, netlink, packet).
#   "sandbox": the guard installs it before the agent runs, the connection proxy on itself once it has its own user.
#       - every call Firejail 0.9.72's default list refuses (FIREJAIL_REFUSED), whatever the image's Firejail does;
#       - io_uring, kcmp, and the calls about other processes, quotas and mounts that are newer than that list;
#       - no new namespace: unshare, setns, a clone with a namespace flag. clone3, whose flags no filter can read, is
#         answered "no such call" (ENOSYS): the C libraries then use clone. Not so with --nested-containers;
#       - a socket only of the families unix, inet and inet6, and netlink for routes, socket lists and device events
#         (AF_VSOCK, which no firewall rule sees, AF_ALG, TIPC, RDS, CAN, Bluetooth, raw packets: no such family);
#       - a call number the table does not know (a newer kernel's) is answered "no such call", as a kernel without
#         it answers.
#
# For the architectures the images exist for, x86-64 and arm64, each with its 32-bit sibling (a 64-bit process can
# make the 32-bit calls: int 0x80). There socketcall, which carries the family behind a pointer, is answered "no such
# call" where families are filtered. The x32 calls of x86-64 are answered so in both filters.
# A filter narrows only and cannot be taken off; several add up (Firejail's stays, with its own --restrict-namespaces
# and --protocol where it has them: firejail_narrowing).
SECCOMP_ARCH = {"x86_64": 0xC000003E, "i386": 0x40000003, "aarch64": 0xC00000B7, "arm": 0x40000028}
# os.uname().machine -> the architectures of the calls its processes can make
SECCOMP_MACHINES = {"x86_64": ("x86_64", "i386"), "aarch64": ("aarch64", "arm"), "arm64": ("aarch64", "arm")}
# The numbers of the calls the filters name (libseccomp's tables; tests/test_security_review_seccomp.py compares
# where that library is installed). A name an architecture does not have is not in its table.
SYSCALL_NUMBERS = {
    "x86_64": {
        "socket": 41, "socketpair": 53, "clone": 56, "ptrace": 101, "syslog": 103, "uselib": 134, "personality":
        135, "ustat": 136, "sysfs": 139, "vhangup": 153, "modify_ldt": 154, "pivot_root": 155, "_sysctl": 156,
        "adjtimex": 159, "chroot": 161, "acct": 163, "settimeofday": 164, "mount": 165, "umount2": 166, "swapon":
        167, "swapoff": 168, "reboot": 169, "sethostname": 170, "setdomainname": 171, "iopl": 172, "ioperm": 173,
        "create_module": 174, "init_module": 175, "delete_module": 176, "get_kernel_syms": 177, "query_module": 178,
        "quotactl": 179, "nfsservctl": 180, "getpmsg": 181, "putpmsg": 182, "afs_syscall": 183, "tuxcall": 184,
        "security": 185, "io_setup": 206, "io_destroy": 207, "io_getevents": 208, "io_submit": 209, "io_cancel":
        210, "lookup_dcookie": 212, "remap_file_pages": 216, "clock_settime": 227, "vserver": 236, "mbind": 237,
        "set_mempolicy": 238, "kexec_load": 246, "add_key": 248, "request_key": 249, "keyctl": 250, "ioprio_set":
        251, "migrate_pages": 256, "unshare": 272, "vmsplice": 278, "move_pages": 279, "perf_event_open": 298,
        "fanotify_init": 300, "name_to_handle_at": 303, "open_by_handle_at": 304, "clock_adjtime": 305, "setns":
        308, "process_vm_readv": 310, "process_vm_writev": 311, "kcmp": 312, "finit_module": 313, "kexec_file_load": 320, "bpf":
        321, "userfaultfd": 323, "io_uring_setup": 425, "io_uring_enter": 426, "io_uring_register": 427,
        "open_tree": 428, "move_mount": 429, "fsopen": 430, "fsconfig": 431, "fsmount": 432, "fspick": 433,
        "clone3": 435, "pidfd_getfd": 438, "process_madvise": 440, "mount_setattr": 442, "quotactl_fd": 443},
    "i386": {
        "mount": 21, "umount": 22, "stime": 25, "ptrace": 26, "acct": 51, "umount2": 52, "chroot": 61, "ustat": 62,
        "sethostname": 74, "settimeofday": 79, "uselib": 86, "swapon": 87, "reboot": 88, "ioperm": 101,
        "socketcall": 102, "syslog": 103, "iopl": 110, "vhangup": 111, "vm86old": 113, "swapoff": 115, "clone": 120,
        "setdomainname": 121, "modify_ldt": 123, "adjtimex": 124, "create_module": 127, "init_module": 128,
        "delete_module": 129, "get_kernel_syms": 130, "quotactl": 131, "sysfs": 135, "personality": 136,
        "afs_syscall": 137, "_sysctl": 149, "vm86": 166, "query_module": 167, "nfsservctl": 169, "getpmsg": 188,
        "putpmsg": 189, "pivot_root": 217, "io_setup": 245, "io_destroy": 246, "io_getevents": 247, "io_submit":
        248, "io_cancel": 249, "lookup_dcookie": 253, "remap_file_pages": 257, "clock_settime": 264, "vserver": 273,
        "mbind": 274, "set_mempolicy": 276, "kexec_load": 283, "add_key": 286, "request_key": 287, "keyctl": 288,
        "ioprio_set": 289, "migrate_pages": 294, "unshare": 310, "vmsplice": 316, "move_pages": 317,
        "perf_event_open": 336, "fanotify_init": 338, "name_to_handle_at": 341, "open_by_handle_at": 342,
        "clock_adjtime": 343, "setns": 346, "process_vm_readv": 347, "process_vm_writev": 348, "kcmp": 349, "finit_module": 350,
        "bpf": 357, "socket": 359, "socketpair": 360, "userfaultfd": 374, "clock_settime64": 404, "clock_adjtime64":
        405, "io_uring_setup": 425, "io_uring_enter": 426, "io_uring_register": 427, "open_tree": 428, "move_mount":
        429, "fsopen": 430, "fsconfig": 431, "fsmount": 432, "fspick": 433, "clone3": 435, "pidfd_getfd": 438,
        "process_madvise": 440, "mount_setattr": 442, "quotactl_fd": 443},
    "aarch64": {
        "io_setup": 0, "io_destroy": 1, "io_submit": 2, "io_cancel": 3, "io_getevents": 4, "lookup_dcookie": 18,
        "ioprio_set": 30, "umount2": 39, "mount": 40, "pivot_root": 41, "nfsservctl": 42, "chroot": 51, "vhangup":
        58, "quotactl": 60, "vmsplice": 75, "acct": 89, "personality": 92, "unshare": 97, "kexec_load": 104,
        "init_module": 105, "delete_module": 106, "clock_settime": 112, "syslog": 116, "ptrace": 117, "reboot": 142,
        "sethostname": 161, "setdomainname": 162, "settimeofday": 170, "adjtimex": 171, "socket": 198, "socketpair":
        199, "add_key": 217, "request_key": 218, "keyctl": 219, "clone": 220, "swapon": 224, "swapoff": 225,
        "remap_file_pages": 234, "mbind": 235, "set_mempolicy": 237, "migrate_pages": 238, "move_pages": 239,
        "perf_event_open": 241, "fanotify_init": 262, "name_to_handle_at": 264, "open_by_handle_at": 265,
        "clock_adjtime": 266, "setns": 268, "process_vm_readv": 270, "process_vm_writev": 271, "kcmp": 272, "finit_module": 273,
        "bpf": 280, "userfaultfd": 282, "kexec_file_load": 294, "io_uring_setup": 425, "io_uring_enter": 426,
        "io_uring_register": 427, "open_tree": 428, "move_mount": 429, "fsopen": 430, "fsconfig": 431, "fsmount":
        432, "fspick": 433, "clone3": 435, "pidfd_getfd": 438, "process_madvise": 440, "mount_setattr": 442,
        "quotactl_fd": 443},
    "arm": {
        "mount": 21, "ptrace": 26, "acct": 51, "umount2": 52, "chroot": 61, "ustat": 62, "sethostname": 74,
        "settimeofday": 79, "uselib": 86, "swapon": 87, "reboot": 88, "syslog": 103, "vhangup": 111, "swapoff": 115,
        "clone": 120, "setdomainname": 121, "adjtimex": 124, "init_module": 128, "delete_module": 129, "quotactl":
        131, "sysfs": 135, "personality": 136, "_sysctl": 149, "nfsservctl": 169, "pivot_root": 218, "io_setup":
        243, "io_destroy": 244, "io_getevents": 245, "io_submit": 246, "io_cancel": 247, "lookup_dcookie": 249,
        "remap_file_pages": 253, "clock_settime": 262, "socket": 281, "socketpair": 288, "add_key": 309,
        "request_key": 310, "keyctl": 311, "vserver": 313, "ioprio_set": 314, "mbind": 319, "set_mempolicy": 321,
        "unshare": 337, "vmsplice": 343, "move_pages": 344, "kexec_load": 347, "perf_event_open": 364,
        "fanotify_init": 367, "name_to_handle_at": 370, "open_by_handle_at": 371, "clock_adjtime": 372, "setns":
        375, "process_vm_readv": 376, "process_vm_writev": 377, "kcmp": 378, "finit_module": 379, "bpf": 386, "userfaultfd": 388,
        "migrate_pages": 400, "kexec_file_load": 401, "clock_settime64": 404, "clock_adjtime64": 405,
        "io_uring_setup": 425, "io_uring_enter": 426, "io_uring_register": 427, "open_tree": 428, "move_mount": 429,
        "fsopen": 430, "fsconfig": 431, "fsmount": 432, "fspick": 433, "clone3": 435, "pidfd_getfd": 438,
        "process_madvise": 440, "mount_setattr": 442, "quotactl_fd": 443},
}
SYSCALL_COMMON = {"open_tree_attr": 467}  # the same number on every architecture (as every call since Linux 5.1)
# The last call the table's kernel has (Linux 6.17: file_setattr). A number above it is a newer kernel's call that
# nobody looked at: "no such call". The kernel's own gaps below it are answered the same way.
SYSCALL_TOP = 469
SYSCALL_UNUSED = {"x86_64": ((337, 423),), "aarch64": ((244, 259), (295, 423))}  # (335, 336: uretprobe, uprobe)
SYSCALL_PRIVATE = {"arm": (0x0F0001, 0x0F0006)}  # ARM's own calls (cacheflush, set_tls): every process needs them
X32_CALLS = 0x40000000
# Firejail 0.9.72's default list (its --seccomp, decoded from the filter it installs), with the 32-bit names of the
# same calls (umount, stime, the time64 clocks, vm86).
FIREJAIL_REFUSED = (
    "adjtimex", "clock_adjtime", "clock_adjtime64", "clock_settime", "clock_settime64", "settimeofday", "stime",
    "modify_ldt", "vm86", "vm86old", "lookup_dcookie", "perf_event_open", "pidfd_getfd", "process_vm_readv",
    "process_vm_writev", "delete_module", "finit_module", "init_module", "chroot", "fsconfig", "fsmount", "fsopen",
    "fspick", "mount", "move_mount", "open_tree", "pivot_root", "umount", "umount2", "_sysctl", "afs_syscall",
    "create_module", "get_kernel_syms", "getpmsg", "putpmsg", "query_module", "security", "sysfs", "tuxcall", "uselib",
    "ustat", "vserver", "ioperm", "iopl", "kexec_load", "kexec_file_load", "reboot", "swapon", "swapoff",
    "open_by_handle_at", "name_to_handle_at", "ioprio_set", "syslog", "fanotify_init", "add_key", "request_key",
    "mbind", "migrate_pages", "move_pages", "keyctl", "io_setup", "io_destroy", "io_getevents", "io_submit",
    "io_cancel", "remap_file_pages", "set_mempolicy", "vmsplice", "userfaultfd", "acct", "bpf", "nfsservctl",
    "setdomainname", "sethostname", "vhangup", "ptrace", "personality")
# What that list does not know (the kernel had none of them, or Firejail forgot them): kcmp tells whether two processes
# of one user share a file, an fd or a memory space - the probe next to ptrace and process_vm_readv (pentest PENT-05).
# Looked at and left allowed: pidfd_open, pidfd_send_signal (a signal needs the same rights as kill), process_mrelease
# (only a process that is dying), prlimit64, sched_*: they read none of another process's files or memory (get_robust_list
# tells one address of it, the least of them, and nothing here calls it).
SECCOMP_NEWER = ("io_uring_setup", "io_uring_enter", "io_uring_register", "process_madvise", "quotactl", "quotactl_fd",
                 "mount_setattr", "open_tree_attr", "kcmp")
# --nested-containers: what a container engine needs in namespaces of its own (NESTED_SECCOMP, for Firejail's list).
SECCOMP_NESTED = ("mount", "umount", "umount2", "pivot_root", "chroot", "sethostname", "setdomainname", "fsopen",
                  "fsconfig", "fsmount", "fspick", "move_mount", "open_tree", "mount_setattr", "open_tree_attr")
SECCOMP_CONTAINER = ("io_uring_setup", "io_uring_enter", "io_uring_register", "init_module", "finit_module",
                     "delete_module", "kexec_load", "kexec_file_load", "bpf", "perf_event_open", "userfaultfd",
                     "open_by_handle_at", "add_key", "request_key", "keyctl", "swapon", "swapoff", "reboot", "acct",
                     "iopl", "ioperm", "lookup_dcookie")
SOCKET_FAMILIES = {"unix": 1, "inet": 2, "inet6": 10, "netlink": 16, "packet": 17}
NETLINK_PROTOCOLS = {"route": 0, "sock_diag": 4, "kobject_uevent": 15}
CLONE_NAMESPACES = 0x7E020000   # CLONE_NEWNS, NEWCGROUP, NEWUTS, NEWIPC, NEWUSER, NEWPID, NEWNET
CLONE_NEWTIME = 0x80            # (for clone that bit is part of the exit signal)
SECCOMP_ALLOW, SECCOMP_ERRNO = 0x7FFF0000, 0x00050000
BPF_LOAD, BPF_JUMP, BPF_EQUAL, BPF_ABOVE, BPF_FROM, BPF_BITS, BPF_RETURN = 0x20, 0x05, 0x15, 0x25, 0x35, 0x45, 0x06
SYSCALL_FILTERS = ("on", "off")  # the launcher's SANDBOX_AI_SYSCALL_FILTER (never off in the modes high and paranoid)


def seccomp_policy(profile, nested=False, raw=False):
    """What the filter PROFILE ("container", "sandbox": see above; NESTED: the sandbox of --nested-containers; RAW: a
    start in the mode open, whose agent keeps NET_RAW - packet sockets too)
    refuses, by names: {"profile", "nested", "refuse": {call: errno name}, "namespaces": refused?, "families",
    "netlink": the protocols (None: every one), "unknown": numbers the table does not know refused?}."""
    if profile == "container":
        return {"profile": profile, "nested": False, "refuse": {name: "EPERM" for name in SECCOMP_CONTAINER},
                "namespaces": False, "families": ["unix", "inet", "inet6", "netlink", "packet"], "netlink": None,
                "unknown": False}
    if profile != "sandbox":
        raise ValueError(f"no system call filter of the name {profile!r}")
    refuse = {name: "EPERM" for name in (*FIREJAIL_REFUSED, *SECCOMP_NEWER)
              if not (nested and name in SECCOMP_NESTED)}
    if not nested:
        refuse.update({"setns": "EPERM", "clone3": "ENOSYS"})
    return {"profile": profile, "nested": bool(nested), "refuse": refuse, "namespaces": not nested,
            "families": ["unix", "inet", "inet6", "netlink"] + (["packet"] if nested or raw else []),
            "netlink": None if nested else sorted(NETLINK_PROTOCOLS, key=NETLINK_PROTOCOLS.get), "unknown": True}


# The MCP servers' containers (Podman: --security-opt=seccomp=FILE, written by mcp.seccomp_profile_file): Podman's own
# filter lets a container's process make a user namespace, and in it every capability - mount, netfilter netlink,
# packet sockets: the kernel's attack surface most container escapes use, from any server (security review
# 2026-12-21, G-04; the catalog's images count on it being closed: Chromium runs with --no-sandbox there). This filter
# refuses that (clone and unshare with CLONE_NEWUSER, setns; clone3, whose flags no filter can read, as ENOSYS: the C
# library then uses clone) and the calls of the "container" and "sandbox" lists - but for what Podman's own filter
# gives every container and servers use (MCP_SECCOMP_KEPT: debuggers such as frida and radare2, NUMA, Linux AIO).
# SANDBOX_AI_SYSCALL_FILTER=off (the human's switch for sandbox-ai's filters) leaves Podman's own.
MCP_SECCOMP_KEPT = ("ptrace", "process_vm_readv", "process_vm_writev", "pidfd_getfd", "personality", "mbind",
                    "migrate_pages", "move_pages", "set_mempolicy", "io_setup", "io_destroy", "io_getevents",
                    "io_submit", "io_cancel", "vmsplice", "remap_file_pages", "ioprio_set")
CLONE_NEWUSER = 0x10000000
# Linux's numbers, never the host's errno: on a Mac the profile is written by its Python (ENOSYS 78 there - for Linux
# EREMCHG, which neither the C library nor qemu falls back from) and read by podman machine's Linux.
LINUX_EPERM, LINUX_ENOSYS = 1, 38
MCP_SECCOMP_ARCHES = (("SCMP_ARCH_X86_64", ("SCMP_ARCH_X86", "SCMP_ARCH_X32")), ("SCMP_ARCH_AARCH64", ("SCMP_ARCH_ARM",)))


def mcp_seccomp_profile():
    """The MCP servers' containers' filter (above) as an OCI seccomp profile (Podman's JSON form): every call allowed
    but the refused ones (EPERM), a user namespace (EPERM) and clone3 (ENOSYS)."""
    refused = sorted({*FIREJAIL_REFUSED, *SECCOMP_NEWER, *SECCOMP_CONTAINER, "setns"} - set(MCP_SECCOMP_KEPT))
    newuser = [{"index": 0, "value": CLONE_NEWUSER, "valueTwo": CLONE_NEWUSER, "op": "SCMP_CMP_MASKED_EQ"}]
    return {"defaultAction": "SCMP_ACT_ALLOW",
            "archMap": [{"architecture": arch, "subArchitectures": list(sub)} for arch, sub in MCP_SECCOMP_ARCHES],
            "syscalls": [{"names": refused, "action": "SCMP_ACT_ERRNO", "errnoRet": LINUX_EPERM},
                         {"names": ["clone", "unshare"], "action": "SCMP_ACT_ERRNO", "errnoRet": LINUX_EPERM,
                          "args": newuser},
                         {"names": ["clone3"], "action": "SCMP_ACT_ERRNO", "errnoRet": LINUX_ENOSYS}]}


def bpf_assemble(lines):
    """The classic BPF program (bytes: struct sock_filter[]) of LINES: ("label", NAME), ("load", OFFSET in struct
    seccomp_data), ("jump", LABEL), ("if", TEST, VALUE, LABEL if so, LABEL if not; None: the next line),
    ("return", VALUE). Jumps go forwards only; a conditional one at most 255 lines (the format's limit)."""
    at, count = {}, 0
    for line in lines:
        if line[0] == "label":
            if line[1] in at:
                raise ValueError(f"the label {line[1]} twice")
            at[line[1]] = count
        else:
            count += 1
    if not 0 < count <= 4096:
        raise ValueError(f"a filter of {count} instructions (the kernel takes 1 to 4096)")
    program, index = bytearray(), 0

    def distance(label, most):
        if label is None:
            return 0
        found = at[label] - index - 1
        if not 0 <= found <= most:
            raise ValueError(f"a jump of {found} instructions to {label}")
        return found
    for line in lines:
        kind = line[0]
        if kind == "label":
            continue
        if kind == "load":
            program += struct.pack("=HBBI", BPF_LOAD, 0, 0, line[1])
        elif kind == "jump":
            program += struct.pack("=HBBI", BPF_JUMP, 0, 0, distance(line[1], 0xFFFFFFFF))
        elif kind == "if":
            program += struct.pack("=HBBI", line[1], distance(line[3], 255), distance(line[4], 255), line[2])
        elif kind == "return":
            program += struct.pack("=HBBI", BPF_RETURN, 0, 0, line[1])
        else:
            raise ValueError(f"no instruction {kind!r}")
        index += 1
    return bytes(program)


def seccomp_lines(policy, arch):
    """The lines (bpf_assemble) that judge one call of the architecture ARCH by POLICY, the call's number loaded
    first. Each rule ends by itself (a return on every way through it), so no jump leaves it."""
    numbers = {**SYSCALL_NUMBERS[arch], **SYSCALL_COMMON}
    no_call, allow = SECCOMP_ERRNO | errno.ENOSYS, ("return", SECCOMP_ALLOW)
    names = itertools.count()

    def label(what):
        return f"{arch}.{what}.{next(names)}"
    lines = [("label", arch), ("load", 0)]
    if arch == "x86_64":  # the x32 calls: the same numbers with this bit, which no name below would match
        after = label("x32")
        lines += [("if", BPF_FROM, X32_CALLS, None, after), ("return", no_call), ("label", after)]
    if policy["unknown"]:
        for low, high in SYSCALL_UNUSED.get(arch, ()):
            after = label("unused")
            lines += [("if", BPF_FROM, low, None, after), ("if", BPF_ABOVE, high, after, None), ("return", no_call),
                      ("label", after)]
        after, refused = label("known"), label("above")
        lines.append(("if", BPF_ABOVE, SYSCALL_TOP, None, after))
        if arch in SYSCALL_PRIVATE:
            low, high = SYSCALL_PRIVATE[arch]
            lines += [("if", BPF_FROM, low, None, refused), ("if", BPF_ABOVE, high, refused, None), allow]
        lines += [("label", refused), ("return", no_call), ("label", after)]
    refuse = dict(policy["refuse"])
    if "socketcall" in numbers:
        refuse["socketcall"] = "ENOSYS"  # (the family lies behind a pointer there: no filter reads it)
    for name, error in sorted(refuse.items(), key=lambda item: (numbers.get(item[0], -1), item[0])):
        if name in numbers:
            after = label(name)
            lines += [("if", BPF_EQUAL, numbers[name], None, after),
                      ("return", SECCOMP_ERRNO | getattr(errno, error)), ("label", after)]
    if policy["namespaces"]:
        for name, bits in (("clone", CLONE_NAMESPACES), ("unshare", CLONE_NAMESPACES | CLONE_NEWTIME)):
            after, plain = label(name), label(name)
            lines += [("if", BPF_EQUAL, numbers[name], None, after), ("load", 16),
                      ("if", BPF_BITS, bits, None, plain), ("return", SECCOMP_ERRNO | errno.EPERM),
                      ("label", plain), allow, ("label", after)]
    for name in ("socket", "socketpair"):
        after, known, netlink = label(name), label(name), label(name)
        lines += [("if", BPF_EQUAL, numbers[name], None, after), ("load", 16)]
        for family in policy["families"]:
            lines.append(("if", BPF_EQUAL, SOCKET_FAMILIES[family],
                          netlink if family == "netlink" and policy["netlink"] is not None else known, None))
        lines.append(("return", SECCOMP_ERRNO | errno.EAFNOSUPPORT))
        if policy["netlink"] is not None and "netlink" in policy["families"]:
            lines += [("label", netlink), ("load", 32)]
            lines += [("if", BPF_EQUAL, NETLINK_PROTOCOLS[protocol], known, None) for protocol in policy["netlink"]]
            lines.append(("return", SECCOMP_ERRNO | errno.EPROTONOSUPPORT))
        lines += [("label", known), allow, ("label", after)]
    return lines + [allow]


def seccomp_program(policy, machine=None):
    """The filter of POLICY for MACHINE (os.uname().machine; this one): the program's bytes. ValueError for a machine
    without a table of its calls (the filters are made for x86-64 and arm64)."""
    machine = machine or os.uname().machine
    if machine not in SECCOMP_MACHINES:
        raise ValueError(f"no table of the system calls of {machine} (the filters are made for x86-64 and arm64)")
    lines = [("load", 4)]
    for arch in SECCOMP_MACHINES[machine]:
        lines += [("if", BPF_EQUAL, SECCOMP_ARCH[arch], None, f"not.{arch}"), ("jump", arch),
                  ("label", f"not.{arch}")]
    lines.append(("return", SECCOMP_ERRNO | errno.ENOSYS))  # (this kernel runs no other architecture's calls)
    for arch in SECCOMP_MACHINES[machine]:
        lines += seccomp_lines(policy, arch)
    return bpf_assemble(lines)


def seccomp_account(policy, machine=None):
    """POLICY as the run's manifest says it (isolation.json), with its program for MACHINE: how long it is and its
    SHA-256, by which two runs can be seen to have the same filter."""
    machine = machine or os.uname().machine
    program = seccomp_program(policy, machine)
    native = {**SYSCALL_NUMBERS[SECCOMP_MACHINES[machine][0]], **SYSCALL_COMMON}
    refused = dict(policy["refuse"])
    return {"profile": policy["profile"], "nested": policy["nested"], "machine": machine,
            "architectures": list(SECCOMP_MACHINES[machine]), "instructions": len(program) // 8,
            "sha256": hashlib.sha256(program).hexdigest(),
            "refused": {error: sorted(name for name, value in refused.items() if value == error and name in native)
                        for error in sorted(set(refused.values()))},
            "new_namespaces": "refused" if policy["namespaces"] else "allowed",
            "socket_families": list(policy["families"]),
            "netlink_protocols": policy["netlink"] if policy["netlink"] is not None else "all",
            "unknown_calls": f"ENOSYS above {SYSCALL_TOP} and in the kernel's gaps" if policy["unknown"]
            else "allowed"}


def seccomp_install(program, libc=None):
    """Install the filter PROGRAM (seccomp_program) on this process, for good and for everything it starts. The
    kernel takes it from a process that can gain no privilege any more (no_new_privs) or that has CAP_SYS_ADMIN (the
    supervisor); other threads of this process would stay without it: call it before any is started."""
    libc = libc or ctypes.CDLL(None, use_errno=True)

    class Program(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ushort), ("filter", ctypes.c_void_p)]
    held = ctypes.create_string_buffer(program, len(program))
    wanted = Program(len(program) // 8, ctypes.addressof(held))
    if libc.prctl(22, ctypes.c_ulong(2), ctypes.byref(wanted), ctypes.c_ulong(0), ctypes.c_ulong(0)) != 0:
        error = ctypes.get_errno()  # PR_SET_SECCOMP, SECCOMP_MODE_FILTER
        raise OSError(error, f"the kernel did not take the filter ({os.strerror(error)})")


def seccomp_probe(policy, machine=None, libc=None, fork=os.fork):
    """Ask the kernel, in a child of this process (it ends at once), whether what POLICY refuses is refused with the
    filter's own answer: io_uring, a socket of a family outside it (AF_VSOCK), a new user namespace. [what is not];
    empty when the filter holds. Nothing is made by it: each call fails, in the filter or - without one - in the
    child alone."""
    machine = machine or os.uname().machine
    numbers = SYSCALL_NUMBERS[SECCOMP_MACHINES[machine][0]]
    checks = [("io_uring", lambda c: c.syscall(ctypes.c_long(numbers["io_uring_setup"]), ctypes.c_long(0),
                                               ctypes.c_long(0)), errno.EPERM)]
    checks.append(("a socket of the family 40 (AF_VSOCK)", lambda c: c.socket(40, 1, 0), errno.EAFNOSUPPORT))
    if policy["namespaces"]:
        checks.append(("a new user namespace (unshare)", lambda c: c.unshare(0x10000000), errno.EPERM))
    read_end, write_end = os.pipe()
    pid = fork()
    if pid == 0:
        status = 1
        try:
            os.close(read_end)
            child = libc or ctypes.CDLL(None, use_errno=True)
            found = []
            for index, (_, call, expected) in enumerate(checks):
                ctypes.set_errno(0)
                if call(child) != -1 or ctypes.get_errno() != expected:
                    found.append(index)
            os.write(write_end, bytes(found) or b"\xff")
            status = 0
        finally:
            os._exit(status)
    os.close(write_end)
    try:
        answer = os.read(read_end, 16)
    finally:
        os.close(read_end)
        os.waitpid(pid, 0)
    if not answer:
        return ["the check itself did not run"]
    return [] if answer == b"\xff" else [checks[index][0] for index in answer if index < len(checks)]


def isolation_settings(cfg=None):
    """The run's "isolation" (the launcher's isolation_config) from the session's configuration CFG (read here when
    None; {} when there is none), with what holds without a key: sandbox-ai's own filters on, no strict mode. In a
    strict mode they are never off."""
    if cfg is None:
        try:
            cfg = json.loads(SESSION_CONFIG.read_text())
        except (OSError, ValueError, RecursionError):  # (the supervisor and the guard read it again, and end on it)
            cfg = {}
    found = cfg.get("isolation") if isinstance(cfg, dict) and isinstance(cfg.get("isolation"), dict) else {}
    strict = found.get("strict") is True
    return {**found, "strict": strict,
            "syscall_filter": "on" if strict or found.get("syscall_filter") != "off" else "off"}


def own_filter(profile, settings, nested=False, install=None, probe=None, machine=None, say=None):
    """Install the filter PROFILE of this run (SETTINGS: isolation_settings) on this process and ask the kernel
    whether it holds. Its account (seccomp_account) for the manifest; None when the run has none: switched off by
    the human (SANDBOX_AI_SYSCALL_FILTER=off, never in a strict mode), or - "container" only, and never in a strict
    mode - not taken by this kernel, which is said (SAY) and the run goes on with Firejail's filter and the
    sandbox's; or, outside the strict modes, on a machine there is no table of calls for (said too: Firejail's
    filter alone). RuntimeError when it must hold and does not: nothing starts then."""
    say = say or (lambda text: print(f"agent-sandbox: {text}", file=sys.stderr))
    if not SANDBOX_PROCESS or settings["syscall_filter"] == "off":
        return None
    if (machine or os.uname().machine) not in SECCOMP_MACHINES and not settings["strict"]:
        if profile == "sandbox":  # (once per run: the agent's)
            say(f"note: sandbox-ai has no table of the system calls of {machine or os.uname().machine} (its own "
                "filters are made for x86-64 and arm64): the agent runs with Firejail's filter alone")
        return None
    policy = seccomp_policy(profile, nested=nested, raw=settings.get("raw_sockets") is True)
    try:
        (install or seccomp_install)(seccomp_program(policy, machine))
        missing = (probe or seccomp_probe)(policy, machine)
        if missing:
            raise RuntimeError("installed, but not refused: " + ", ".join(missing))
    except (OSError, ValueError, RuntimeError) as exc:
        text = f"sandbox-ai's own system call filter ({profile}) does not hold: {exc}"
        if profile == "container" and not settings["strict"]:
            say(f"note: {text}; the run goes on with Firejail's filter and the one the agent gets")
            return None
        raise RuntimeError(text + ("" if settings["strict"] else
                                   "; SANDBOX_AI_SYSCALL_FILTER=off starts without it (Firejail's filter alone)")) \
            from None
    return seccomp_account(policy, machine)


# Where Firejail keeps its helper programs (its LIBDIR/firejail, bind-mounted at /run/firejail/lib in its sandbox):
# Arch, Fedora and openSUSE, Debian and Ubuntu (multiarch), a build from source.
FIREJAIL_LIB_DIRS = ("/usr/lib/firejail", "/usr/lib64/firejail", "/usr/lib/x86_64-linux-gnu/firejail",
                     "/usr/lib/aarch64-linux-gnu/firejail", "/usr/lib/arm-linux-gnueabihf/firejail",
                     "/usr/lib/riscv64-linux-gnu/firejail", "/usr/local/lib/firejail")


def firejail_helpers_unusable(dirs=FIREJAIL_LIB_DIRS):
    """Why Firejail cannot run its helper fseccomp here, or None. Firejail builds --protocol's and
    --restrict-namespaces' filters with it and refuses a helper whose owner and group are both other than root as
    this user namespace sees them (sbox.c: "... is not owned by root, refusing to execute"). With bwrap the host's
    /usr belongs to the host's root, whom the sandbox's user namespace does not map (it shows as nobody): every
    start with those options ended there. Plain --seccomp loads Firejail's prebuilt filter and needs no helper."""
    for directory in dirs:
        try:
            found = os.stat(os.path.join(directory, "fseccomp"))
        except OSError:
            continue
        if found.st_uid != 0 and found.st_gid != 0:
            return (f"{directory}/fseccomp belongs to uid {found.st_uid}, gid {found.st_gid} in this user namespace "
                    "(the host's root, not mapped here), and Firejail runs only root's helpers")
        return None
    return None


def firejail_narrowing(help_text, nested=False, settings=None, helpers=None):
    """Firejail's own options for what the sandbox's filter refuses too - a second filter, of another maker: no new
    namespaces (--restrict-namespaces, Firejail 0.9.72) and sockets of the sandbox's families only (--protocol).
    None with --nested-containers (its engines need both), none the installed Firejail does not have (HELP_TEXT),
    none when the human switched the filters off, and none when Firejail cannot run the helper that builds them
    (HELPERS: firejail_helpers_unusable's reason; bwrap) - sandbox-ai's own filter refuses both all the same."""
    if nested or (settings or {}).get("syscall_filter") == "off" or helpers:
        return []
    families = "unix,inet,inet6,netlink" + (",packet" if (settings or {}).get("raw_sockets") is True else "")
    return [option for option, marker in (("--restrict-namespaces", "--restrict-namespaces"),
                                          (f"--protocol={families}", "--protocol="))
            if marker in help_text]


# --- what else a run's isolation is made of: Firejail's own folder, the mounts' flags, the disk, the manifest -----

# True in the sandbox's own processes only (this file run as a program: the supervisor, the guard, the proxy). A
# program that loads the file - the launcher, a test - never gets a filter on itself, nor is its /proc judged.
SANDBOX_PROCESS = False
RUN_ISOLATION = None  # the supervisor's: this run's isolation_settings, for firejail_command
FIREJAIL_CONFIG = Path("/root/.config/firejail")
ISOLATION_FILE = "isolation.json"  # the run's manifest, in its control directory and its log directory
MOUNT_FLAGS = ("nosuid", "nodev")  # on every folder of the host a sandbox is given
DISK_SECONDS = 2.0                 # between two looks at the disks; a tenth of it once one is near its reserve
DISK_REPEAT = 600.0                # seconds before the same disk is reported again


def seal_firejail_config(home=Path("/root")):
    """HOME/.config/firejail as a folder of the sandbox's root alone (0700), made here before Firejail starts and
    blacklisted in it (firejail_command): Firejail reads its user's profiles there, a kept HOME is written by the
    agent, and Firejail 0.9.72 hides the folder only if it exists (upstream makes it itself since 0.9.80). sandbox-ai
    starts Firejail with --noprofile, so nothing is read there today: this holds whatever a Firejail reads. No link
    is followed: a file or link under the name is removed (a run left it), a .config that is no folder is left alone
    and said. None when it is sealed, else the reason."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
    held = []
    try:
        held.append(os.open(home, flags))
        for name, mode in ((".config", 0o755), ("firejail", 0o700)):
            try:
                found = os.lstat(name, dir_fd=held[-1])
            except FileNotFoundError:
                found = None
            if found is not None and not stat.S_ISDIR(found.st_mode):
                if name == ".config":
                    return f"{home}/.config is no folder (a link or a file): the folder it leads to is not sealed"
                os.unlink(name, dir_fd=held[-1])
                found = None
            if found is None:
                os.mkdir(name, mode, dir_fd=held[-1])
            held.append(os.open(name, flags, dir_fd=held[-1]))
        os.fchown(held[-1], os.geteuid(), os.getegid())
        os.fchmod(held[-1], 0o700)
    except OSError as exc:
        if exc.errno == errno.EROFS:  # a HOME nothing writes: the agent puts nothing there either
            return None
        return f"{home}/.config/firejail: {exc.strerror or exc}"
    finally:
        for fd in held:
            os.close(fd)
    return None


def sealed_firejail_folder(path=None):
    """True when FIREJAIL_CONFIG is a folder itself (no link: Firejail would hide what a link leads to). A path this
    process may not look at is none it can show either: Path.is_dir() raises PermissionError there (a caller that is
    not root, /root 0700) - the supervisor, root, never gets it."""
    try:
        return stat.S_ISDIR(os.lstat(path or FIREJAIL_CONFIG).st_mode)
    except OSError:
        return False


def firejail_version(run=subprocess.run):
    """The installed Firejail's version ("0.9.72"), or None."""
    try:
        text = run(["firejail", "--version"], text=True, capture_output=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    found = re.search(r"firejail version ([0-9][0-9.]*)", text or "")
    return found[1].rstrip(".") if found else None


def mount_table(text):
    """[{"point", "type", "options"}] of a /proc/PID/mountinfo TEXT, in its order: the mount point as the sandbox
    names it, the file system's type and the mount's own options - never its source or the path inside the source,
    which are the host's (they name your folders and user)."""
    found = []
    for line in text.splitlines():
        fields = line.split(" ")
        if len(fields) < 7 or "-" not in fields[6:]:
            continue
        kind = fields[fields.index("-", 6) + 1] if fields.index("-", 6) + 1 < len(fields) else ""
        found.append({"point": re.sub(r"\\([0-7]{3})", lambda match: chr(int(match[1], 8)), fields[4]),
                      "type": kind, "options": sorted(fields[5].split(","))})
    return found


def mounts_lacking(expected, text):
    """[(mount point, [flags it lacks])] of EXPECTED ({mount point: [flags]}: the launcher's account of the host
    folders it gave, isolation_config) against a mountinfo TEXT - what is mounted there last counts. A point that is
    no mount here (Firejail hides some) is not judged."""
    last = {entry["point"]: entry["options"] for entry in mount_table(text)}
    lacking = []
    for point, flags in sorted((expected or {}).items()):
        if point in last:
            missing = [flag for flag in flags if flag not in last[point]]
            if missing:
                lacking.append((point, missing))
    return lacking


def check_mounts(settings, text=None, say=None):
    """The guard, inside Firejail: every host folder the launcher gave has the flags it asked for (nosuid, nodev)
    after all of Podman's and Firejail's mounts. Said when not; in a strict mode nothing starts (RuntimeError)."""
    if text is None:
        try:
            text = Path("/proc/self/mountinfo").read_text()
        except OSError:
            text = ""
    lacking = mounts_lacking(settings.get("mounts"), text)
    if not lacking:
        return []
    what = "; ".join(f"{point} lacks {', '.join(flags)}" for point, flags in lacking)
    if settings["strict"]:
        raise RuntimeError(f"a host folder is mounted without a flag the security mode needs: {what}")
    (say or (lambda text: print(f"agent-sandbox: {text}", file=sys.stderr)))(
        f"note: a host folder is mounted without a flag sandbox-ai asked for: {what} (no_new_privs and the empty "
        "capability set still keep a setuid file there from giving anything)")
    return lacking


def process_account(pid="self", proc=Path("/proc")):
    """What the kernel says of the process PID, for the manifest: its capability sets, no_new_privs, seccomp mode
    and filters, its LSM label (None without an LSM that labels processes) and its user."""
    account = {}
    with contextlib.suppress(OSError):
        for line in (proc / str(pid) / "status").read_text().splitlines():
            key, _, value = line.partition(":")
            if key in ("CapEff", "CapPrm", "CapBnd", "CapInh", "CapAmb", "NoNewPrivs", "Seccomp", "Seccomp_filters",
                       "Uid", "Gid"):
                account[key] = " ".join(value.split())
    try:
        account["label"] = (proc / str(pid) / "attr" / "current").read_text().strip("\x00\n ") or None
    except OSError:
        account["label"] = None
    return account


def unconfined_label(label):
    """True if the LSM label LABEL confines nothing: none, AppArmor's "unconfined", SELinux's unconfined types."""
    text = (label or "").strip()
    return not text or text.split(" (")[0] == "unconfined" or ":unconfined_t:" in text or ":spc_t:" in text


def lsm_problem(wanted, label):
    """Why the process label LABEL is not what the administrator's policy asks for (WANTED: {"apparmor": PROFILE}
    or {"selinux": TYPE}; None: nothing asked), or None."""
    if not wanted:
        return None
    kind, name = next(iter(wanted.items()))
    if unconfined_label(label):
        return (f"the administrator's policy asks for the {kind} confinement {name}, and the sandbox runs "
                f"{'without a label' if not label else 'as ' + label}")
    held = label.split(" (")[0] == name if kind == "apparmor" else f":{name}:" in f":{label}:"
    return None if held else f"the administrator's policy asks for the {kind} confinement {name}, and the sandbox " \
                             f"runs as {label}"


def kernel_account(proc=Path("/proc"), security=Path("/sys/kernel/security")):
    """The settings of this kernel a sandbox's isolation leans on, each None where it cannot be read."""
    def read(path):
        try:
            return path.read_text().strip()
        except OSError:
            return None
    uname = os.uname()
    return {"release": uname.release, "machine": uname.machine,
            "io_uring_disabled": read(proc / "sys/kernel/io_uring_disabled"),
            "unprivileged_userns_clone": read(proc / "sys/kernel/unprivileged_userns_clone"),
            "max_user_namespaces": read(proc / "sys/user/max_user_namespaces"),
            "lsm": read(security / "lsm")}


def disk_state(paths, statvfs=os.statvfs, stat_of=os.stat):
    """[{"paths", "free", "files_free"}], one entry per file system behind PATHS (those that exist): the bytes an
    ordinary user can still write there and the files that can still be made (None where the file system counts
    none, as btrfs). A file system that says nothing of its size (some FUSE and network ones answer zeros) is left
    out: there is nothing to hold it to."""
    found = {}
    for path in paths:
        try:
            device, info = stat_of(path).st_dev, statvfs(path)
        except OSError:
            continue
        if not getattr(info, "f_blocks", 1):
            continue
        entry = found.setdefault(device, {"paths": [], "free": info.f_bavail * info.f_frsize,
                                          "files_free": info.f_favail if info.f_files else None})
        entry["paths"].append(str(path))
    return list(found.values())


def disk_low(state, reserve, files):
    """[(paths, text)] of the file systems in STATE (disk_state) with less than RESERVE bytes or FILES files left."""
    low = []
    for entry in state:
        short = []
        if reserve and entry["free"] < reserve:
            short.append(f"{entry['free'] >> 20} MiB free (the reserve is {reserve >> 20} MiB)")
        if files and entry["files_free"] is not None and entry["files_free"] < files:
            short.append(f"{entry['files_free']} files can still be made (the reserve is {files})")
        if short:
            low.append((entry["paths"], " and ".join(short)))
    return low


def watch_disk(disk, child, stop, state=disk_state, event=None, say=None, clock=time.monotonic):
    """The supervisor's watch of the disks behind the folders a run writes and behind its own records (DISK: the
    launcher's {"paths", "reserve", "files", "act"}): a sandbox has no quota of its own there (that is the host's to
    set: a project quota, a file system of its own), and a disk the agent filled takes the run's log, its approvals
    and every other program's files with it. Below the reserve it is reported as a safeguard; with "act": "stop"
    (the strict modes) the run is ended first, while the reserve is still there. Returns when STOP is set."""
    event = event or safeguard_event
    say = say or (lambda text: print(f"agent-sandbox: {text}", file=sys.stderr))
    reserve, files = int(disk.get("reserve") or 0), int(disk.get("files") or 0)
    told, pause = {}, DISK_SECONDS
    while not stop.wait(pause):
        found = state(disk.get("paths") or [])
        near = disk_low(found, reserve * 4, files * 4)
        pause = DISK_SECONDS / 10 if near else DISK_SECONDS
        for paths, text in disk_low(found, reserve, files):
            key = tuple(paths)
            if disk.get("act") == "stop":
                why = (f"{text}: the run is ended while the reserve is there (security mode: a disk the agent fills "
                       "takes the run's records and your other programs' files with it); free space, or give the "
                       "run a file system of its own")
                say(f"the disk behind {', '.join(paths)} is nearly full: {why}")
                event("guard", f"the disk behind {', '.join(paths)}", why)
                with contextlib.suppress(OSError):
                    child.terminate()
                return "stopped"
            if key not in told or clock() - told[key] >= DISK_REPEAT:
                told[key] = clock()
                event("guard", f"the disk behind {', '.join(paths)}",
                      f"{text}: nothing limits what a sandbox writes there but the disk itself; free space (a "
                      "full disk ends the run's records too)")
    return "ended"


def isolation_manifest(cfg, settings, container, firejail, proxy_pid=None, proc=Path("/proc")):
    """The run's manifest (ISOLATION_FILE): what its isolation is made of, as the supervisor finds it before the
    agent starts - for a human, a review or a test to hold against what was meant. Nothing of the host's but its
    kernel's settings: mounts by their place in the sandbox, no source paths, no environment, no rule's content."""
    def text_of(path):
        try:
            return path.read_text()
        except OSError:
            return ""
    nested = isinstance(cfg.get("nested"), dict)
    filters = {"container": container,
               "sandbox": None if settings["syscall_filter"] == "off" else
               {**seccomp_account(seccomp_policy("sandbox", nested=nested, raw=settings.get("raw_sockets") is True)),
                "installed_by": "the guard, inside Firejail: the agent does not start without it"}
               if os.uname().machine in SECCOMP_MACHINES else None,
               "firejail": [option for option in firejail
                            if option.startswith(("--seccomp", "--restrict-namespaces", "--protocol", "--caps",
                                                  "--nonewprivs"))]}
    try:
        firewall = hashlib.sha256((SESSION_CONFIG.parent / "firewall.nft").read_bytes()).hexdigest()
    except OSError:
        firewall = None
    try:
        devices = sorted(os.listdir("/dev"))
    except OSError:
        devices = None
    return {"version": 1, "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "mode": (cfg.get("mode") or {}).get("name") if isinstance(cfg.get("mode"), dict) else None,
            "strict": settings["strict"], "nested_containers": nested,
            "kernel": kernel_account(proc),
            "supervisor": {**process_account("self", proc),
                           "namespaces": {name: os.readlink(proc / "self" / "ns" / name)
                                          for name in ("user", "mnt", "pid", "net", "ipc", "uts", "cgroup")
                                          if os.path.lexists(proc / "self" / "ns" / name)},
                           "uid_map": parse_id_map(text_of(proc / "self" / "uid_map")),
                           "gid_map": parse_id_map(text_of(proc / "self" / "gid_map"))},
            "proxy": process_account(proxy_pid, proc) if proxy_pid else None,
            "agent": "no capability in any set, no_new_privs, seccomp and mount and PID namespaces of its own: "
                     "checked by the guard inside Firejail (verify_inner), which starts nothing otherwise",
            "firejail": {"version": firejail_version(), "config_sealed": settings.get("sealed"),
                         "options": [option for option in firejail if option.startswith("--")],
                         "narrowing_left_out": firejail_helpers_unusable()},
            "filters": filters,
            "lsm": {"wanted": settings.get("lsm"), "label": process_account("self", proc).get("label")},
            "mounts": mount_table(text_of(proc / "self" / "mountinfo")),
            "host_folders": settings.get("mounts") or {},
            "devices": devices, "firewall_sha256": firewall, "disk": settings.get("disk"),
            "limits": {name: text_of(Path("/sys/fs/cgroup") / name).strip() or None
                       for name in ("memory.max", "pids.max", "cpu.max")}}


def write_manifest(manifest, directories=None):
    """MANIFEST as ISOLATION_FILE in the run's control directory and its log directory (those that exist; neither is
    in the agent's reach). The paths written."""
    written = []
    for directory in directories if directories is not None else (CONTROL_DIR, LOG_DIR):
        if not Path(directory).is_dir():
            continue
        path = Path(directory) / ISOLATION_FILE
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0),
                         0o600)
            with open(fd, "w") as stream:
                json.dump(manifest, stream, indent=1, sort_keys=True)
                stream.write("\n")
        except OSError:
            continue
        written.append(path)
    return written


def proxy_confined(settings, account=None):
    """The connection proxy, after it took its own user: no capability in any set (the bounding set too), no
    privilege to gain, and sandbox-ai's filter for a sandbox's processes on itself (it reads what the agent and
    the servers send). RuntimeError otherwise: the proxy, and with it the run, does not start."""
    account = account or process_account()
    # (the bounding set is dropped with CAP_SETPCAP, which a backend may not give: without a privilege to gain it
    # gives nothing; a strict mode wants it empty all the same)
    held = [f"{name}={account[name]}"
            for name in ("CapEff", "CapPrm", "CapInh", "CapAmb", *(["CapBnd"] if settings["strict"] else []))
            if int(account.get(name, "0") or "0", 16)]
    if held or account.get("NoNewPrivs") != "1":
        raise RuntimeError("the connection proxy kept capabilities or can gain privileges: "
                           + ", ".join(held or [f"NoNewPrivs={account.get('NoNewPrivs')}"]))
    return own_filter("sandbox", settings)


def isolation_ready(cfg, settings, container, firejail, proxy=None):
    """The supervisor, before Firejail starts: the run's manifest is written (isolation_manifest), and what its
    isolation needs beyond the filters is there - the confinement the administrator's policy asks for (lsm), a
    connection proxy without capabilities, and in a strict mode Firejail's sealed folder. Why not, or None; the run
    does not start with a reason."""
    if not SANDBOX_PROCESS:
        return None
    manifest = isolation_manifest(cfg, settings, container, firejail, proxy.pid if proxy else None)
    write_manifest(manifest)
    problem = lsm_problem(settings.get("lsm"), manifest["lsm"]["label"])
    if problem:
        return f"{problem}; the run does not start"
    held = [f"{name}={value}" for name, value in (manifest["proxy"] or {}).items()
            if name in ("CapEff", "CapPrm", "CapInh", "CapAmb") and int(value or "0", 16)]
    if held:
        return f"the connection proxy runs with capabilities ({', '.join(held)}); the run does not start"
    if isinstance(settings.get("sealed"), str):
        if settings["strict"]:
            return (f"Firejail's own folder in the agent's HOME is not sealed ({settings['sealed']}), which the "
                    "security mode needs; remove what is there, or start with a fresh HOME (--no-keep)")
        print(f"agent-sandbox: note: Firejail's own folder in the agent's HOME is not sealed ({settings['sealed']}); "
              "sandbox-ai starts Firejail with --noprofile, so nothing is read from it", file=sys.stderr)
    return None


def namespace_state():
    state = {name: os.readlink(f"/proc/self/ns/{name}") for name in ["mnt", "pid"]}
    for line in Path("/proc/self/status").read_text().splitlines():
        key, _, value = line.partition(":")
        if key in ("CapEff", "CapPrm", "CapBnd", "CapInh", "CapAmb", "NoNewPrivs", "Seccomp"):
            state[key] = value.strip()
    return state


def verify_inner(before, current):
    if any(before[key] == current[key] for key in ("mnt", "pid")):
        raise RuntimeError("Firejail did not create both mount and PID namespaces; refusing unconfined agent")
    if any(int(current[key], 16) for key in ("CapEff", "CapPrm", "CapBnd", "CapInh", "CapAmb")):
        masks = ", ".join(f"{key}={value}" for key, value in current.items() if key.startswith("Cap"))
        raise RuntimeError(f"Firejail left Linux capabilities enabled: {masks}")
    if current["NoNewPrivs"] != "1" or current["Seccomp"] != "2":
        raise RuntimeError("Firejail did not enable no-new-privileges and seccomp")


def child_stopped(pid):
    """PID is stopped by a signal (SIGSTOP: state T in /proc/PID/stat). False where there is no /proc (macOS: there
    only the Podman backend runs, whose pause freezes the pod, never the `podman run` client)."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(errors="replace")
    except OSError:
        return False
    return stat[stat.rfind(")") + 2:][:1] == "T"


def wait_child(child, heard=None):
    """CHILD's exit status; SIGTERM, SIGINT and SIGHUP meanwhile are passed on to it (HEARD(sig) first: the launcher's
    last words, endcause.last_words)."""
    previous = {}
    def forward(sig, _frame):
        if heard is not None:
            with contextlib.suppress(Exception):
                heard(sig)
        if child.poll() is None:
            stopped = child_stopped(child.pid)
            child.send_signal(sig)
            # A frozen child (a canary's or sandbox-ai pause of a bwrap sandbox: SIGSTOP) would hold the signal until
            # thawed, and this wait with it: Ctrl-C or sandbox-ai net stop would hang. Thawed, it ends. Only a stopped
            # one, never on macOS: the child there is Podman's remote client, which passes a signal on by its number -
            # macOS's SIGCONT (19) is Linux's SIGSTOP, and every stop waited 30 s and killed the supervisor before its
            # end ran (class review R2C-1, live 2026-12-21). Nothing there is frozen by signals (Podman pauses the pod).
            if stopped and sys.platform != "darwin":
                with contextlib.suppress(ProcessLookupError):
                    child.send_signal(signal.SIGCONT)
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        previous[sig] = signal.signal(sig, forward)
    try:
        return child.wait()
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


def start_vnc(cfg, proven=False):
    """x11vnc on the display of CFG (start_gui's, runtime_03), on its private Unix socket only: started once it accepts
    connections and proven to listen nowhere else. Alone (PROVEN False: the display's name is proven first, as before
    its first start) it is the browser's runtime's way when x11vnc ended and its X server runs on - the browser keeps
    its pages (check 5, 2027-01-01: all of the display was started again, and the browser with it, unsaid)."""
    if cfg.get("private") and not proven:
        prove_display(cfg["display"])
    # No TCP listener; only the private Unix socket. -rfbport 0 ends only x11vnc's IPv4 listener: its
    # IPv6 one stays on [::]:5900 without a password (in a pod, the agent's and the services' to reach) unless
    # -rfbportv6 -1 and -noipv6 end it too. Started only once it accepts connections, and proven to listen
    # nowhere else (inet_listeners); otherwise the run stops with what was found.
    errors = tempfile.TemporaryFile()
    process = subprocess.Popen(DROP_ALL + ["x11vnc", "-display", cfg["display"], "-unixsock",
                                           str(VNC_DIR / "vnc.sock"), "-rfbport", "0",
                                           "-rfbportv6", "-1", "-noipv6", "-forever",
                                           "-shared", "-nopw", "-quiet",
                                           *([] if cfg.get("selection") else ["-nosel"]),
                                           *(["-xrandr"] if cfg.get("resizable") else []),
                                           *(["-noshm"] if cfg.get("private") or cfg.get("no_shm") else [])],
                               stdout=subprocess.DEVNULL, stderr=errors)
    try:
        wait_for_unix_listener(VNC_DIR / "vnc.sock", process, errors, "x11vnc")
        if not proven:  # (start_gui checks both of its own)
            listening = inet_listeners(process.pid) if isinstance(getattr(process, "pid", None), int) else []
            if listening:
                raise RuntimeError(f"x11vnc listens on the network ({', '.join(listening)}): the display would be "
                                   "open to every process of the sandbox's network")
    except BaseException:
        stop_process(process)
        raise
    return process

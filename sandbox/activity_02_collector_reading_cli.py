# Part 2 of 2 of sandbox/activity.py: not a module. activity.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of activity.py.


class LogFile:
    """One JSONL log of the log directory, followed from where it ended when the run started (several
    runs may share processes.jsonl or files.jsonl) or, with FROM_START, from its beginning. A log rotated during the
    run (renamed away, or emptied in place: runtime.rotate_logs) is read again from its start; the offsets of each
    part after the first are given as "PART.OFFSET" (the timeline's keys stay apart)."""

    def __init__(self, directory, name, from_start=False):
        self.directory, self.name, self.follow, self.part = Path(directory), name, Follow(), 0
        if not from_start:
            try:
                info = os.stat(self.directory / name, follow_symlinks=False)
                if stat.S_ISREG(info.st_mode):
                    self.follow = Follow(info.st_ino, info.st_size)
            except OSError:
                pass

    def records(self, budget, final=False):
        found = []
        while budget[0] > 0:
            before = (self.follow.inode, self.follow.offset)
            try:
                lines = new_lines(self.directory, self.name, self.follow, budget[0], final)
            except OSError:
                break
            restarted = before[0] is not None and (self.follow.inode != before[0] or self.follow.offset < before[1]
                                                   or (lines and lines[0][0] < before[1]))
            if restarted:
                self.part += 1
            budget[0] -= max(1, self.follow.offset - before[1]) if self.follow.inode == before[0] else 1
            for offset, line in lines:
                record = json_object(line)
                if record is not None:
                    found.append((offset if not self.part else f"{self.part}.{offset}", record))
            if (self.follow.inode, self.follow.offset) == before:
                break
        return found


FILE_ACTIONS = {"write": "modified", "create": "created", "delete": "deleted", "move-from": "moved away",
                "move-to": "moved here"}
# The agents' own bookkeeping (transcripts, caches, settings): not what they did to your files.
OWN_FILES = ("/root/.claude/", "/root/.claude.json", "/root/.codex/", "/root/.local/share/opencode/",
             "/root/.local/state/", "/root/.cache/", "/root/.npm/", "/root/.config/opencode/", "/root/.bun/",
             "/root/.local/share/claude/", "/root/.hermes/", "/root/.dsh/", "/root/.qwen/",
             "/root/.config/goose/", "/root/.local/share/goose/", "/root/.openhands/", "/root/.nanobot/", "/root/.letta/", "/root/.pi/", "/root/.omp/", "/root/.vibe/", "/root/.zcode/",
             "/tmp/claude-", "/tmp/.X", "/tmp/tmux-")


class FileChanges:
    """files.jsonl (inotify, with --log-dir): changes, not reads; many in one folder become one event."""

    source = "files"

    def __init__(self, directory, from_start=False):
        self.log = LogFile(directory, "files.jsonl", from_start)

    def poll(self, budget, now, final=False):
        events, groups = [], {}
        for offset, record in self.log.records(budget, final):
            if isinstance(record.get("error"), str):
                events.append(raw("file", f"file log: {one_line(record['error'], 200)}", when(record.get("time")),
                                  {"error": record["error"]}, key=f"files:{offset}", source=self.source))
                continue
            action, path = record.get("action"), record.get("path")
            if action not in FILE_ACTIONS or not isinstance(path, str) or path.startswith(OWN_FILES):
                continue
            folder = path.rsplit("/", 1)[0] or "/"
            groups.setdefault((FILE_ACTIONS[action], folder), []).append((offset, path, record.get("time")))
        for (action, folder), items in groups.items():
            created = {path for (a, _), entries in groups.items() if a == "created" for _, path, _ in entries}
            if action == "modified":
                items = [item for item in items if item[1] not in created]  # created and written: "created"
            if not items:
                continue
            if len(items) > GROUP_FILES:
                names = sorted({path.rsplit("/", 1)[-1] for _, path, _ in items})
                events.append(raw("file", f"{action} {len(names)} files in {one_line(folder, 200)}",
                                  when(items[0][2]), {"action": action, "folder": folder, "count": len(names),
                                                      "names": names[:20]},
                                  key=f"files:{items[0][0]}", source=self.source))
                continue
            seen = set()
            for offset, path, at in items:
                if path in seen:
                    continue
                seen.add(path)
                events.append(raw("file", f"{action} {one_line(path, 200)}", when(at), {"action": action, "path": path},
                                  key=f"files:{offset}", source=self.source))
        return events


class EgressDenied:
    """egress-denied.jsonl: destinations the firewall dropped and name lookups that were refused."""

    source = "egress"

    def __init__(self, directory, from_start=False):
        self.log = LogFile(directory, "egress-denied.jsonl", from_start)

    def poll(self, budget, now, final=False):
        events = []
        for offset, record in self.log.records(budget, final):
            if isinstance(record.get("host"), str):
                summary = f"denied: lookup of {one_line(record['host'], 200)}"
            elif record.get("address") is not None:
                summary = f"denied: {record.get('protocol', '?')} to {record.get('address')}:{record.get('port', '-')}"
            else:
                continue
            who, said = attribution({"process": record["process"]} if "process" in record else {})
            details = {"verdict": "denied", "by": "firewall",
                       **{k: record[k] for k in ("host", "address", "protocol", "port", "reason") if k in record},
                       **who}
            events.append(raw("network", summary + said, when(record.get("time")), details,
                              key=f"egress:{offset}", source=self.source))
        return events


class UsageLimits:
    """limits-events.jsonl (limits.Reporter): the limits an account or key has left - a window at its threshold (80 %),
    reached, reset, a request refused with a 429 and which limit it was - as events of kind "limits"."""

    source = "limits"
    FILE = "limits-events.jsonl"

    def __init__(self, directory, from_start=False):
        self.log = LogFile(directory, self.FILE, from_start)

    def poll(self, budget, now, final=False):
        events = []
        for offset, record in self.log.records(budget, final):
            if not isinstance(record.get("text"), str) or record.get("type") not in ("warn", "reached", "reset", "limited"):
                continue
            details = {k: record[k] for k in ("type", "provider", "alias", "kind", "window", "bucket", "used_pct",
                                              "resets_at", "reached", "retry_after") if k in record}
            events.append(raw("limits", one_line(record["text"], 300), when(record.get("time")), details,
                              key=f"limits:{offset}", source=self.source))
        return events


REFUSED_EVENTS = ("denied", "tls-refused", "tls-upstream-failed", "error", "ssh-refused", "ssh-circumvention")
# A connection the sandbox allowed that the HOST could not make (its destination refused it, did not answer, reset
# it, was unreachable; the record's "failure", or a "connect: ..." error of a record before it had one): verdict
# "failed", never "denied" - the user (2026-11-25) hunted a sandbox rule for an address the host could not reach.
NETWORK_FAILURES = ("refused", "timed out", "reset", "unreachable", "other")


def upstream_failed(record):
    """The failure of the connection RECORD to its destination from the host (refused, timed out, reset, unreachable,
    other), or None when it is none (a refusal of the sandbox, a TLS certificate the proxy did not trust)."""
    event, failure = record.get("event"), record.get("failure")
    if event not in ("error", "tls-upstream-failed"):
        return None
    if failure in NETWORK_FAILURES:
        return failure
    error = record.get("error")
    if event == "error" and failure is None and isinstance(error, str) and error.startswith("connect: "):
        lowered = error.lower()
        return next((word for word, needle in (("refused", "refused"), ("timed out", "timed out"),
                                               ("reset", "reset"), ("unreachable", "unreachable"),
                                               ("unreachable", "no route")) if needle in lowered), "other")
    return None


def named_target(target, record):
    """TARGET (an address:port) with the run's pinned names of that address the record carries: "18.190.81.45:443
    (upload.pypi.org)"."""
    names = [str(name)[:120] for name in record.get("names") or [] if isinstance(name, str)][:5] \
        if isinstance(record.get("names"), list) else []
    return f"{target} ({', '.join(names)})" if names and not any(name in target for name in names) else target


def failure_text(record, failure):
    """What a failed connection says: that the host could not make it, how, and that the sandbox did not refuse it."""
    why = record.get("errno") or one_line(str(record.get("error") or ""), 120)
    return f"did not answer from the host (connection {failure}{': ' + why if why else ''}) - not refused by the " \
           "sandbox"


def attribution(record):
    """(details, text) of the rule and process a connection record names, when the proxy recorded them."""
    details, parts = {}, []
    rule = record.get("rule") if record.get("rule") is not None else record.get("rule_id")
    if isinstance(rule, dict):
        rule = rule.get("id") or rule.get("name") or rule.get("rule")
    if isinstance(rule, (str, int)) and not isinstance(rule, bool) and str(rule):
        details["rule"] = rule
        parts.append(f"rule {one_line(rule, 60)}")
    process = record.get("process")
    if isinstance(process, dict) and isinstance(process.get("unknown"), str):
        # Not found: why, as the supervisor said it (the page shows it where the program would be).
        details["process"] = {"unknown": one_line(process["unknown"], 300)}
        name = None
    elif isinstance(process, dict):
        details["process"] = {k: process[k] for k in ("pid", "ns_pid", "name", "comm", "argv", "exe", "command",
                                                      "cmdline", "ppid", "parents") if k in process}
        name = process.get("name") or process.get("comm") or process.get("exe") or process.get("command")
    else:
        name = process if isinstance(process, str) else record.get("program") or record.get("command")
        if isinstance(name, str):
            details["process"] = name
        if isinstance(record.get("pid"), int):
            details["pid"] = record["pid"]
    if isinstance(name, str) and name:
        parts.append(one_line(name.split()[0].rsplit("/", 1)[-1], 60))
    return details, (f" ({', '.join(parts)})" if parts else "")


class Connections:
    """The run's connections-*.jsonl (the proxy): every refusal and push, the first request to each host;
    repeats are counted and shown at most once a minute and when the run ends."""

    source = "proxy"

    def __init__(self, directory, name, from_start=True):
        self.log = LogFile(directory, name, from_start) if name else None
        self.repeats = {}  # (verdict, target): {"count", "since", "methods"}
        self.probes = 0  # the agent's pre-checks of a text (sandbox-ai-privacy-check) read so far

    def target(self, record):
        host = record.get("host")
        if not isinstance(host, str) or not host:
            url = record.get("url")
            match = re.match(r"[a-z][a-z0-9+.-]*://([^/?#]+)", url) if isinstance(url, str) else None
            host = match.group(1) if match else record.get("destination")
        return str(host or "?")

    def poll(self, budget, now, final=False):
        if self.log is None:
            return []
        events = []
        for offset, record in self.log.records(budget, final):
            event = record.get("event")
            if not isinstance(event, str):
                continue
            at = when(record.get("time"))
            if event in ("taint", "untaint"):  # the run's taint: untrusted content entered it, or the human took it back
                state = record.get("taint") if event == "taint" else record.get("was")
                source = state.get("source") if isinstance(state, dict) and isinstance(state.get("source"), dict) else {}
                summary = f"TAINTED: untrusted content from {one_line(str(source.get('what', '?')), 200)} entered the run" \
                    if event == "taint" else f"taint taken back by {one_line(str(record.get('by', 'the human')), 80)}"
                events.append(raw("network", summary, at, {"verdict": "tainted" if event == "taint" else "allowed",
                                                            "event": event, "taint": state},
                                  key=f"proxy:{offset}", source=self.source))
                continue
            target = self.target(record)
            extra, attributed = attribution(record)
            privacy = record.get("privacy")
            if isinstance(privacy, dict) and event in ("http", "denied"):
                # the publish check: a text published through an API with findings, refused, or not checked
                verdict = "denied" if event == "denied" else "allowed"
                found = [f for f in privacy.get("findings") or [] if isinstance(f, dict)]
                rules = ", ".join(dict.fromkeys(str(f.get("id")) for f in found))
                what = f"{one_line(str(privacy.get('kind') or 'text'), 40)} to {one_line(str(privacy.get('host')), 200)}"
                said = ("REFUSED (writes paused)" if privacy.get("decision") == "paused" else
                        "REFUSED by the privacy check" if verdict == "denied" else "published unchecked" if
                        privacy.get("unchecked") else "published with privacy warnings")
                events.append(raw("network", f"{said}: {what}" + (f" ({one_line(rules, 120)})" if rules else "")
                                  + attributed, at,
                                  {"verdict": verdict, "event": "publish", "url": record.get("url"),
                                   "method": record.get("method"), "privacy": privacy, **extra},
                                  key=f"proxy:{offset}", source=self.source))
                continue
            patterns = record.get("attack_patterns")
            if isinstance(patterns, dict) and event in ("http", "denied"):
                # the attack patterns (a security test's payloads, destructive operations): a request that carried one,
                # refused, asked about or recorded - each its own event, never counted with the target's other requests
                verdict = "denied" if event == "denied" else "allowed"
                found = [f for f in patterns.get("found") or [] if isinstance(f, dict)]
                names = ", ".join(dict.fromkeys(f"{f.get('category')} {f.get('label')}" for f in found))
                said = "REFUSED" if verdict == "denied" else "asked about, allowed" if patterns.get("action") == "ask" \
                    else "recorded"
                what = f"{record.get('method')} {record.get('url')}" if record.get("method") and record.get("url") \
                    else target
                events.append(raw("network", f"security test pattern {said}: {one_line(str(what), 200)} "
                                             f"({one_line(names, 160)})" + attributed, at,
                                  {"verdict": verdict, "event": "attack-patterns", "target": target,
                                   "url": record.get("url"), "method": record.get("method"),
                                   "attack_patterns": patterns, **extra}, key=f"proxy:{offset}", source=self.source))
                continue
            if event in ("privacy-pause", "privacy-resume"):
                # the throttle: refused writes paused the run's checked writes, or the pause ended
                summary = (f"PAUSED by the privacy check: the run's checked writes and pushes until "
                           f"{one_line(str(record.get('until', '?')), 40)} ({record.get('refused', '?')} refused within "
                           f"{int(record.get('window') or 300) // 60} minutes, the last: "
                           f"{one_line(str(record.get('kind') or 'write'), 40)} to "
                           f"{one_line(str(record.get('host') or '?'), 120)})" if event == "privacy-pause" else
                           f"writes checked again: the pause ended ({one_line(str(record.get('by', '?')), 80)})")
                events.append(raw("network", summary, at, {"verdict": "denied" if event == "privacy-pause" else
                                                           "allowed", "event": event, "target": "privacy rules",
                                                           **{k: record[k] for k in ("until", "refused", "by")
                                                              if k in record}},
                                  key=f"proxy:{offset}", source=self.source))
                continue
            if event == "privacy-precheck":
                # the agent's own pre-check of a text: an oracle for the rules, so every call is counted and said
                self.probes += 1
                key = ("asked", "privacy-precheck", "privacy rules")
                entry = self.repeats.get(key)
                if entry is not None and not record.get("refused"):
                    entry["count"] += 1
                    continue
                self.repeats.setdefault(key, {"count": 0, "since": now, "methods": {}, "event": event})
                summary = (f"the agent asked the privacy pre-check (call {record.get('calls', self.probes)} of the "
                           f"run, {record.get('bytes', 0)} bytes, {record.get('found', 0)} finding(s))")
                if record.get("refused"):
                    summary += f" - refused: {one_line(str(record['refused']), 160)}"
                events.append(raw("network", summary + attributed, at,
                                  {"verdict": "denied" if record.get("refused") else "allowed", "event": event,
                                   "target": "privacy rules", **{k: record[k] for k in ("calls", "bytes", "found",
                                                                                       "refused") if k in record},
                                   **extra}, key=f"proxy:{offset}", source=self.source))
                continue
            push = record.get("push")
            if isinstance(push, dict):
                verdict = "allowed" if push.get("ok") else "denied"
                refs = ", ".join(str(r) for r in (push.get("refs") or [])[:5] if isinstance(r, str))
                said = "checked" if verdict == "allowed" else "REFUSED (writes paused)" if push.get("paused") else \
                    "REFUSED"
                events.append(raw("network", f"push {said}: "
                                             f"{one_line(refs or record.get('url') or target, 200)}{attributed}", at,
                                  {"verdict": verdict, "event": "push", "url": record.get("url"), "refs": refs,
                                   "findings": push.get("findings") if isinstance(push.get("findings"), list) else None,
                                   **extra}, key=f"proxy:{offset}", source=self.source))
                continue
            failure = upstream_failed(record)
            verdict = "failed" if failure else \
                "denied" if event in REFUSED_EVENTS and not record.get("abandoned") else "allowed"
            target = named_target(target, record)
            key = (verdict, event if verdict != "allowed" else "", target)
            entry = self.repeats.get(key)
            if entry is not None:
                entry["count"] += 1
                if isinstance(record.get("method"), str):
                    entry["methods"][record["method"][:10]] = entry["methods"].get(record["method"][:10], 0) + 1
                continue
            self.repeats[key] = {"count": 0, "since": now, "methods": {}, "event": event}
            why = record.get("reason") or record.get("error")
            if event == "tls-upstream-failed" and isinstance(record.get("why"), str):
                # the server's certificate is not trusted: why, and what the program was shown (nothing is reset)
                why = (f"the server's certificate is not trusted: {record['why']}" +
                       ("; the program was shown a certificate nothing trusts (curl -k goes on, inspected)"
                        if record.get("mirrored") else ""))
            what = f"{record.get('method')} {record.get('url')}" if record.get("method") and record.get("url") else \
                target if event in ("denied", "http") else f"{event} {target}"
            if verdict == "failed" and not (record.get("method") and record.get("url")):
                what = f"connection to {target}"
            summary = f"{verdict}: {one_line(what, 200)}"
            if verdict == "failed":
                summary += f" - {failure_text(record, failure)}"
            elif verdict == "denied" and why:
                summary += f" ({one_line(why, 200 if event == 'tls-upstream-failed' else 120)})"
            elif record.get("status"):
                summary += f" → {record.get('status')}"
            if isinstance(record.get("upstream_certificate"), dict) and event == "http":  # (an untrusted server, inspected)
                found = record["upstream_certificate"]
                summary += (" [untrusted certificate: " + one_line(str(found.get("why") or "?"), 60) +
                            ("; allowed" if found.get("allowed") else "; the program did not check it") + "]")
            credits = record.get("llm_credits") if isinstance(record.get("llm_credits"), dict) else None
            if credits and isinstance(credits.get("provider"), str):  # the proxy told the agent: credits used up (402)
                summary += f" (credits used up at {one_line(credits['provider'], 40)})"
            details = {"verdict": verdict, "event": event, "target": target,
                       **{k: record[k] for k in ("destination", "method", "url", "status", "reason", "error",
                                                 "protocol", "bytes_in", "bytes_out", "approval", "failure", "errno",
                                                 "names", "stage", "llm_credits", "why", "mirrored", "certificate",
                                                 "hint", "upstream_certificate") if k in record},
                       **extra}
            events.append(raw("network", summary + attributed, at, details, key=f"proxy:{offset}", source=self.source))
        for key, entry in list(self.repeats.items()):
            if entry["count"] and (final or now - entry["since"] >= REPEAT_WINDOW):
                events.append(self.repeated(key, entry, now))
                entry.update(count=0, since=now, methods={})
        if len(self.repeats) > REPEAT_TARGETS:
            # The destinations a run can name are endless (an agent trying address after address): one entry each,
            # kept for the whole run and looked at in every poll, made the launcher's memory and its polls grow
            # without end. Those quiet the longest are forgotten - what was counted for them is said first -; one
            # that comes back is shown as a new destination.
            quietest = sorted(self.repeats, key=lambda k: self.repeats[k]["since"])
            for key in quietest[:len(self.repeats) - REPEAT_TARGETS]:
                entry = self.repeats.pop(key)
                if entry["count"]:
                    events.append(self.repeated(key, entry, now))
        return events

    def repeated(self, key, entry, now):
        """The event of what was counted for KEY (ENTRY of repeats) since it was last said."""
        verdict, _, target = key
        if entry.get("event") == "privacy-precheck":
            return raw("network", f"the agent asked the privacy pre-check {entry['count']} more time(s) ({self.probes} "
                                  "in this run)", stamp(now), {"verdict": "allowed", "event": entry["event"],
                                                               "target": target, "count": entry["count"],
                                                               "calls": self.probes, "repeats": True},
                       source=self.source)
        methods = ", ".join(f"{m} {n}" for m, n in sorted(entry["methods"].items()))
        return raw("network", f"{verdict}: {entry['count']} more {'request' if methods else 'connection'}"
                              f"(s) to {one_line(target, 200)}" + (f" ({methods})" if methods else "")
                   + (" - did not answer from the host, not refused by the sandbox" if verdict == "failed" else ""),
                   stamp(now), {"verdict": verdict, "event": entry["event"], "target": target,
                                "count": entry["count"], "methods": entry["methods"], "repeats": True},
                   source=self.source)


class Approvals:
    """The questions of this run's sandbox (CONTROL_DIR/approvals: ID.json, answered: ID.done)."""

    source = "approvals"

    def __init__(self, control_dir):
        self.directory = Path(control_dir) / "approvals" if control_dir else None
        self.done = set()

    def poll(self, budget, now, final=False):
        if self.directory is None:
            return []
        found = regular_files(self.directory, [], lambda r: r.endswith((".json", ".done", ".callback")),
                              lambda r: False, limit=2000)
        events = []
        for name in sorted(found):
            if name.endswith(".callback"):  # a login's callback relayed into the sandbox (oauth_relay.py), or not
                events += self.callback(name)
                continue
            ident = name[:-5]
            if not name.endswith(".json") or ident in self.done or not re.fullmatch(r"[0-9-]{1,40}", ident):
                continue
            answered = f"{ident}.done" in found
            if not answered and not final:
                continue
            # A tool call's question carries its arguments in full (64 KiB, escaped once more): QUESTION_FILE_LIMIT.
            question = json_object(read_small(self.directory, name, QUESTION_FILE_LIMIT) or b"")
            if question is None:
                continue
            result = json_object(read_small(self.directory, f"{ident}.done", 1 << 16) or b"") if answered else None
            result = result or {}
            self.done.add(ident)
            try:
                text = module("approvals").describe(question)
            except Exception:  # noqa: BLE001 - an approvals module without describe(): the kind is enough
                text = str(question.get("kind", "question"))
            answer = result.get("decision") if isinstance(result.get("decision"), str) else \
                "unanswered" if not answered else "?"
            scope = result.get("scope") if isinstance(result.get("scope"), str) else None
            # --ask allow answered it, not a human (approvals.AUTO_REASON, AUTO_REFUSED).
            auto = str(result.get("reason") or "").startswith(("allowed automatically", "refused automatically"))
            events.append(raw("approval", f"{answer}{' (' + scope + ')' if scope else ''}"
                              f"{' automatically (--ask allow)' if auto else ''}: {text}",
                              when(result.get("time") or question.get("time")),
                              {"question": text, "kind": question.get("kind"), "answer": answer, "scope": scope,
                               "reason": result.get("reason"), "asked": question.get("time"), "automatic": auto,
                               **{k: question[k] for k in ("destination", "host", "name", "url", "refs") if k in question}},
                              key=f"approval:{ident}", source=self.source))
        return events


    def callback(self, name):
        """The event of approvals/ID.callback (oauth_relay.py: what became of a browser question's login callback),
        once it is there."""
        key = f"callback:{name[:-len('.callback')]}"
        if key in self.done or not re.fullmatch(r"[0-9-]{1,40}\.callback", name):
            return []
        record = json_object(read_small(self.directory, name, 1 << 16) or b"")
        if record is None:
            return []
        self.done.add(key)
        port = record.get("port") if isinstance(record.get("port"), int) else "?"
        target = f"http://127.0.0.1:{port}{one_line(str(record.get('path') or '/'), 200)}"
        outcome = one_line(str(record.get("outcome") or "?"), 40)
        summary = f"login callback relayed into the sandbox: {one_line(str(record.get('method') or 'GET'), 10)} " \
                  f"{target}" + (f" -> {record['status']}" if isinstance(record.get("status"), int) else "") \
            if outcome == "relayed" else f"login callback not relayed ({outcome}): {target}" + \
            (f" ({one_line(str(record['why']), 200)})" if record.get("why") else "")
        return [raw("network", summary, when(record.get("time")),
                    {"verdict": "allowed" if outcome == "relayed" else "denied", "event": "oauth-callback",
                     "target": target, "question": one_line(str(record.get("question") or ""), 40),
                     "outcome": outcome, **({"status": record["status"]} if isinstance(record.get("status"), int)
                                            else {})},
                    key=key, source=self.source)]


# -- the collector --

class Collector:
    """Follows the agents' transcripts in HOME and the run's logs in LOG_DIR while a sandbox runs, and
    appends the timeline to LOG_DIR/activity.jsonl (or hands it to SINK)."""

    def __init__(self, log_dir=None, home=None, run=None, agent=None, session=None, control_dir=None,
                 connection_log=None, secrets=(), sink=None, from_start=False, interval=INTERVAL, clock=time.time,
                 learn=None, patterns=True):
        self.path = Path(log_dir) / ACTIVITY_FILE if log_dir else None
        self.run, self.agent, self.session, self.sink, self.clock = run, agent, session, sink, clock
        # (the secrets given as variables while it runs: in the run's directory, secret_env_live.RECORD_FILE)
        live = Path(control_dir) / LIVE_SECRETS_FILE if control_dir else None
        self.redact, self.interval, self.numbers = Redactor(secrets, live, learn, patterns), interval, counter()
        self.sources = transcript_sources(home, from_start) if home else []
        if log_dir:
            self.sources += [FileChanges(log_dir, from_start), EgressDenied(log_dir, from_start),
                             Connections(log_dir, connection_log), UsageLimits(log_dir, from_start)]
        if control_dir:
            self.sources.append(Approvals(control_dir))
        self.stopping, self.lock, self.thread, self.full, self.started = threading.Event(), threading.Lock(), None, False, None
        self.errors = 0

    def snapshot(self):
        for source in self.sources:
            if hasattr(source, "snapshot"):
                source.snapshot()

    def start(self, details=None):
        """Note where the transcripts end now, write the session's start and poll in a thread."""
        self.started = self.clock()
        self.snapshot()
        if details is not None:
            self.emit([raw("session", details.pop("summary", f"{self.agent} started"), stamp(self.started),
                           {"event": "start", **details}, key="start")])
        self.thread = threading.Thread(target=self.collect, name="sandbox-ai-activity", daemon=True)
        self.thread.start()
        return self

    def collect(self):
        """The polling thread: until finish()."""
        while not self.stopping.wait(self.interval):
            try:
                self.poll()
            except Exception:  # noqa: BLE001 - the timeline must never take the sandbox down
                self.errors += 1
                if self.errors > 20:
                    return

    def poll(self, final=False, budget=POLL_BUDGET):
        with self.lock:
            events, left = [], [budget]
            now = self.clock()
            for source in self.sources:
                try:
                    events += source.poll(left, now, final)
                except Exception:  # noqa: BLE001 - one damaged source does not stop the others
                    continue
            self.emit(events)
            return len(events), left[0] <= 0

    def emit(self, events):
        if not events:
            return
        self.redact.refresh()  # (after the events were read: see Redactor)
        records = [finalize(event, self.run, self.session, self.agent, self.redact, self.numbers) for event in events]
        records.sort(key=lambda r: r["time"])
        if self.sink is not None:
            self.sink(records)
        elif self.path is not None and not self.full:
            try:
                self.full = not append(self.path, records)
            except OSError:
                self.errors += 1

    def finish(self, status=None, details=None):
        """Stop polling, read what is left (bounded by FINAL_SECONDS) and write the session's end."""
        self.stopping.set()
        if self.thread is not None:
            self.thread.join(10)
        deadline = time.monotonic() + FINAL_SECONDS
        while True:
            _, more = self.poll(final=True)
            if not more or time.monotonic() > deadline:
                break
        ended = self.clock()
        info = {"event": "stop", **({"status": status} if isinstance(status, int) else {}), **(details or {})}
        if self.started is not None:
            info["duration_s"] = round(ended - self.started, 1)
        text = f"{self.agent or 'sandbox'} ended" + (f" (exit status {status})" if isinstance(status, int) else "")
        if self.started is not None:
            text += f" after {duration_text(ended - self.started)}"
        self.emit([raw("session", text, stamp(ended), info, key="stop")])


def duration_text(seconds):
    seconds = int(max(0, seconds))
    if seconds < 120:
        return f"{seconds} s"
    if seconds < 7200:
        return f"{seconds // 60} min"
    return f"{seconds // 3600} h {seconds % 3600 // 60} min"


def transcript_sources(home, from_start=False):
    return [claude_source(home, from_start), codex_source(home, from_start), opencode_source(home, from_start)]


# -- hooks of the launcher and of sessions --

def session_name(a):
    """The id of the start a launch belongs to (sessions start the launcher with --start-id ID, a kept task has
    a.start_key; versions before 0.1.30 only with --pod-name agent-session-NAME), or None."""
    if getattr(a, "start_id", None) and getattr(a, "tmux_socket_dir", None):
        return a.start_id
    if getattr(a, "start_key", None):
        return a.start_key  # a kept task: its start's id
    pod = getattr(a, "pod_name", None) or ""
    if getattr(a, "tmux_socket_dir", None) and pod.startswith("agent-session-"):
        return pod[len("agent-session-"):]
    return getattr(a, "session", None)


def keep_observer_secrets(directory, values):
    """OBSERVER_SECRETS_FILE in the run's DIRECTORY (0600, written whole): the VALUES an observing agent never sees in
    clear (observer_redactor). Nothing without a directory or a value; a failure is no failure of the start."""
    values = sorted({v for v in values if isinstance(v, str) and len(v) >= 6})
    if not directory or not values:
        return False
    target = Path(directory) / OBSERVER_SECRETS_FILE
    temporary = target.with_name(f".{OBSERVER_SECRETS_FILE}.{os.getpid()}.{os.urandom(4).hex()}")
    try:
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump({"version": 1, "values": values}, stream)
        os.replace(temporary, target)
        return True
    except OSError:
        with contextlib.suppress(OSError):
            temporary.unlink()
        return False


def observer_redactor(directory):
    """The Redactor for what an agent is told of the run in DIRECTORY (a bridge's watch tools): its patterns always, and
    the run's secret values - those of its start (OBSERVER_SECRETS_FILE) and those given while it runs
    (LIVE_SECRETS_FILE) - whatever its redact_activity says. Without a directory: the patterns alone."""
    values = []
    if directory:
        with contextlib.suppress(OSError, ValueError, RecursionError):
            path = Path(directory) / OBSERVER_SECRETS_FILE
            if not path.is_symlink():
                with open(path, encoding="utf-8") as stream:
                    document = json.loads(stream.read(1 << 22))
                found = document.get("values") if isinstance(document, dict) else None
                values = [v for v in found or () if isinstance(v, str)]
    redactor = Redactor(values, live=Path(directory) / LIVE_SECRETS_FILE if directory else None, patterns=True)
    redactor.refresh()
    return redactor


def start(a, home, connection_log=None, env=None, secret_names=(), workspaces=None, learn=None, redact=True,
          masked=()):
    """The collector of a launch (agent_sandbox.launch), started; None without a log directory. ENV: the
    agent's environment (the values of secret variables are redacted wherever they appear); WORKSPACES:
    [{"host", "sandbox"}] (the app maps paths with it). Never fails the launch: a problem is reported and
    the sandbox runs without a timeline. REDACT: the setting redact_activity (False: nothing is masked - no pattern, no
    key name, no value of the secrets or of MASKED, the canary tokens; Redactor)."""
    try:
        if not getattr(a, "log_dir", None):
            return None
        log_dir = Path(a.log_dir).expanduser()
        names = set(secret_names)
        values = [value for name, value in (env or {}).items()
                  if isinstance(value, str) and (name in names or SECRET_NAME.search(name))]
        values += [value for value in masked if isinstance(value, str)]
        workspaces = list(workspaces or [])
        keep_observer_secrets(getattr(a, "control_dir", None), values)
        collector = Collector(log_dir, home, a.run_id, a.agent, session=session_name(a),
                              control_dir=getattr(a, "control_dir", None), connection_log=connection_log,
                              secrets=values, learn=learn, patterns=redact)
        place = workspaces[0]["host"] if workspaces else "?"
        collector.start({"summary": f"{a.agent} started in {place} ({a.backend})", "agent": a.agent,
                         "backend": a.backend, "workspaces": workspaces, "log_dir": str(log_dir),
                         "home": str(home) if getattr(a, "state_dir", None) else None,
                         "pid": os.getpid(), "proxy": bool(connection_log)})
        return collector
    except Exception as exc:  # noqa: BLE001 - see above
        print(f"agent-sandbox: activity: not recorded: {one_line(exc, 300)}", file=sys.stderr)
        return None


def finish(collector, status=None):
    """The end of a launch: the last read and the session's end (never raises)."""
    if collector is None:
        return
    try:
        collector.finish(status)
    except Exception as exc:  # noqa: BLE001 - the agent's exit status matters more
        print(f"agent-sandbox: activity: the last read failed: {exc!r}"[:300], file=sys.stderr)


SESSION_EVENTS = {"pause": "paused", "resume": "resumed", "attach": "terminal attached", "detach": "terminal detached",
                  "stop": "stop requested", "shell": "shell opened by the human", "shell-end": "shell closed",
                  "mode": "security mode changed by the human",
                  "component-add": "given by the human while it runs", "component-remove": "taken out by the human",
                  "component-change": "changed by the human while it runs"}


def session_summary(name, event, command=None, status=None, note=None):
    """The timeline's line of EVENT of the session NAME: a shell's COMMAND and exit STATUS said, a change of the
    security mode with its NOTE (medium -> high (while it runs))."""
    text = f"session {name} {SESSION_EVENTS.get(event, event)}"
    if event in ("mode", "component-add", "component-remove", "component-change") and note:
        return f"{text}: {note}"
    if event == "shell" and command:
        text = f"session {name}: the human ran in its sandbox: {shlex.join(command)}"
    elif event == "shell-end" and status is not None:
        text += f" (exit status {status})"
    return text


def session_event(name, event, runs_dir=None, command=None, status=None, note=None):
    """Note EVENT (pause, resume, attach, detach, stop, shell, shell-end, mode) of the running session NAME in its
    activity log (found through the run registry RUNS_DIR); True if written. A shell's COMMAND (sandbox-ai shell
    NAME -- COMMAND; none: an interactive shell) and its exit STATUS go into the details, a change of the security
    mode (sandbox-ai mode) with its NOTE. Never raises."""
    try:
        try:
            sessions = module("sessions")
            run = sessions.current_run(name, sessions.load(name))
        except (OSError, ValueError):
            run = f"session-{name}"
        runs_dir = Path(runs_dir) if runs_dir else module("agent_sandbox").runs_dir()
        record = json.loads((runs_dir / run / "run.json").read_text())
        log_dir = record.get("log_dir") if isinstance(record, dict) else None
        if not isinstance(log_dir, str) or not log_dir:
            return False
        details = {"event": event}
        if event == "shell":
            details.update({"command": shlex.join(command) if command else "", "by": "human"})
        if event == "shell-end" and status is not None:
            details["exit_code"] = status
        if event == "mode" and note:
            details.update({"change": str(note)[:200], "by": "human"})
        event_record = finalize(raw("session", session_summary(name, event, command, status, note),
                                    stamp(time.time()), details, source="sandbox-ai"),
                                run, name, record.get("agent"), Redactor(patterns=record.get("redact_activity") is True))
        return append(Path(log_dir) / ACTIVITY_FILE, [event_record])
    except Exception:  # noqa: BLE001 - a session command must not fail over its timeline
        return False


def component_event(record, event, note):
    """Note EVENT (component-add, component-remove: `sandbox-ai browser start|stop`) of the running sandbox RECORD
    (run.json with "directory") in its activity log, NOTE saying what (browser: Chromium, control human). True if
    written; never raises."""
    try:
        log_dir = record.get("log_dir")
        if not isinstance(log_dir, str) or not log_dir:
            return False
        name = record.get("name") or record.get("run")
        details = {"event": event, "component": str(note)[:200], "by": "human"}
        event_record = finalize(raw("session", session_summary(name, event, note=note), stamp(time.time()), details,
                                    source="sandbox-ai"), record.get("run"), name, record.get("agent"),
                               Redactor(patterns=record.get("redact_activity") is True))
        return append(Path(log_dir) / ACTIVITY_FILE, [event_record])
    except Exception:  # noqa: BLE001 - the command matters more than its timeline
        return False


# -- reading the timeline --

def read_records(path, keep=None, tail=0, position=None, line_keep=None):
    """The records of activity.jsonl PATH that KEEP(record) wants (all without KEEP); with TAIL, only the
    last TAIL of them. Damaged lines are skipped. POSITION (a Follow) is set to the end of the last complete line
    read, so that --follow goes on exactly there: a record appended meanwhile is neither lost nor shown twice.
    LINE_KEEP(line): a look at the raw bytes of a line before it is parsed (a log of a busy folder holds hundreds of
    thousands of records, and JSON is the cost) - a line it refuses is skipped unparsed, so it must refuse only lines
    KEEP would refuse as well. Not with TAIL."""
    found = deque(maxlen=tail) if tail else []
    try:
        fd = os.open(path, FILE_FLAGS)
    except OSError:
        return []
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return []
        os.set_blocking(fd, True)
        if tail:  # the last TAIL: read from the end, only as far back as needed (the file holds every run)
            tails = module("jsonltail")
            end = tails.complete_end(fd, os.fstat(fd).st_size)
            if position is not None:
                position.inode, position.offset = os.fstat(fd).st_ino, end
            return tails.newest(fd, end, activity_record, keep, tail)
        if position is not None:
            position.inode, position.offset = os.fstat(fd).st_ino, 0
        with os.fdopen(os.dup(fd), "rb") as stream:
            for line in stream:
                if not line.endswith(b"\n"):
                    break  # still being written: --follow reads it once it is complete
                if position is not None:
                    position.offset += len(line)
                if line_keep is not None and not line_keep(line):
                    continue
                record = json_object(line)
                if record is not None and isinstance(record.get("kind"), str) and (keep is None or keep(record)):
                    found.append(record)
    finally:
        os.close(fd)
    return list(found)


def activity_record(line):
    """One line of activity.jsonl as its record, or None (damaged, or not an event)."""
    record = json_object(line)
    return record if record is not None and isinstance(record.get("kind"), str) else None


def matcher(run=None, session=None, kinds=None, since=None, text=None):
    """KEEP(record) for the filters given."""
    kinds = set(kinds or ())
    text = text.lower() if text else None

    def keep(record):
        if run and record.get("run") != run:
            return False
        if session and record.get("session") != session:
            return False
        if kinds and record.get("kind") not in kinds:
            return False
        if since is not None:
            seconds = epoch(record.get("time"))
            if seconds is None or seconds < since:
                return False
        if text and text not in json.dumps(record, ensure_ascii=False).lower():
            return False
        return True
    return keep


def each_record(path):
    """The records of activity.jsonl PATH one at a time, from its start (none held: the file holds every run)."""
    try:
        fd = os.open(path, FILE_FLAGS)
    except OSError:
        return
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return
        os.set_blocking(fd, True)
        with os.fdopen(os.dup(fd), "rb") as stream:
            for line in stream:
                if not line.endswith(b"\n"):
                    break
                record = activity_record(line)
                if record is not None:
                    yield record
    finally:
        os.close(fd)


def older_parts(directory, name=ACTIVITY_FILE):
    """The older parts of the timeline NAME in DIRECTORY, oldest first: renamed away at its limit (append: NAME.TIME),
    compressed by gc (NAME.TIME.gz); a part there both ways once (the raw one: gc removes it once compressed)."""
    pattern = re.compile(re.escape(name) + r"\.(\d{8}-\d{6})(\.gz)?")
    found = {}
    try:
        with os.scandir(directory) as listing:
            for entry in listing:
                match = pattern.fullmatch(entry.name)
                with contextlib.suppress(OSError):
                    if match and entry.is_file(follow_symlinks=False) and (match.group(1) not in found
                                                                          or not match.group(2)):
                        found[match.group(1)] = Path(entry.path)
    except OSError:
        return []
    return [found[stamp] for stamp in sorted(found)]


def started_of(part):
    """About when the older part PART begins: the time of its first record, else of its name (its end)."""
    for record in part_records(part):
        if isinstance(record.get("time"), str):
            return record["time"]
        break
    return Path(part).name.split(".")[2] if Path(part).name.count(".") >= 2 else "?"


def part_stream(path):
    """An older part PATH (compressed or not) as a stream of its bytes (never through a link); OSError when it cannot
    be opened."""
    if str(path).endswith(".gz"):
        return module("jsonltail").open_compressed(path)
    fd = os.open(path, FILE_FLAGS)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError(f"{path} is not a regular file")
        os.set_blocking(fd, True)
        return os.fdopen(fd, "rb")
    except BaseException:
        os.close(fd)
        raise


def part_records(path, needle=None):
    """The records of an older part PATH of the timeline, from its start (a damaged or cut part: up to there). NEEDLE
    (bytes: run_needle): only the lines that hold it are parsed, looked for a MiB at a time - a run's records out of a
    part of 256 MiB in one pass (the part was read twice before, once to see whether it names the run, and every line
    of it parsed)."""
    try:
        stream = part_stream(path)
    except OSError:
        return
    with stream:
        try:
            if needle is None:
                for line in stream:
                    if not line.endswith(b"\n"):
                        break
                    record = activity_record(line)
                    if record is not None:
                        yield record
                return
            rest = b""
            while True:
                data = stream.read(1 << 20)
                if not data:
                    return
                end = data.rfind(b"\n")
                if end < 0:
                    rest = rest + data if len(rest) < READ_LIMIT else b""  # (a line longer than any record: dropped)
                    continue
                block, rest = rest + data[:end + 1], data[end + 1:]
                if needle not in block:
                    continue
                for line in block.split(b"\n"):
                    if needle in line:
                        record = activity_record(line)
                        if record is not None:
                            yield record
        except (OSError, EOFError, ValueError):
            return


# Which runs each older part of the timeline names, remembered beside them (PARTS_INDEX, {"parts": {TIME of the
# part's name: [run]}}): a run's records were looked for in every part - 30 days of a busy project are 1.9 GB in
# seven parts, 11 s for a run of three weeks ago (measured). A part never changes once it is renamed away, so what it
# names is found once (part_names, 0.9 s for a part of 256 MiB) and the next look reads only the parts that hold the
# run. Never the source of anything: a missing, damaged or unwritable file is made again or done without.
PARTS_INDEX = ".activity-parts.json"
TAIL_BACK = 32 << 20  # a current timeline smaller than this just rotated: a tail it does not fill reads the part before
RUN_NAMED = re.compile(rb'"run": "([A-Za-z0-9._-]{1,128})"')
PART_RUNS = 4096  # runs remembered of one part at most (more: the part is read for every run)


def part_names(path):
    """The runs the older part PATH names (a set), or None when it cannot be read whole or names more than PART_RUNS."""
    found, rest = set(), b""
    try:
        with part_stream(path) as stream:
            while True:
                data = stream.read(1 << 20)
                if not data:
                    break
                found.update(RUN_NAMED.findall(rest + data))
                rest = data[-200:]
                if len(found) > PART_RUNS:
                    return None
    except (OSError, EOFError, ValueError):
        return None
    return {name.decode("ascii") for name in found}


def parts_with(directory, parts, run):
    """Those of PARTS (older parts of the timeline in DIRECTORY) that name RUN, by PARTS_INDEX - which is completed
    for the parts it does not know yet and written back (best effort: a folder that cannot be written is read as
    before, every time). A part whose names cannot be told stays in."""
    def key(part):
        match = re.fullmatch(re.escape(ACTIVITY_FILE) + r"\.(\d{8}-\d{6})(?:\.gz)?", Path(part).name)
        return match.group(1) if match else None
    index = Path(directory) / PARTS_INDEX
    known = {}
    try:
        fd = os.open(index, FILE_FLAGS)
        with os.fdopen(fd, "rb") as stream:
            loaded = json.loads(stream.read(16 << 20))
        if isinstance(loaded, dict) and isinstance(loaded.get("parts"), dict):
            known = {stamp: runs for stamp, runs in loaded["parts"].items()
                     if isinstance(stamp, str) and isinstance(runs, list) and all(isinstance(r, str) for r in runs)}
    except (OSError, ValueError, RecursionError):
        known = {}
    chosen, new = [], False
    for part in parts:
        stamp = key(part)
        if stamp is not None and stamp not in known:
            names = part_names(part)
            if names is not None:
                known[stamp], new = sorted(names), True
        if stamp is None or stamp not in known or run in known[stamp]:
            chosen.append(part)
    if new:
        present = {key(part) for part in older_parts(directory)}
        temporary = index.with_name(f"{index.name}.{os.getpid()}-{os.urandom(4).hex()}.tmp")
        with contextlib.suppress(OSError):
            before = os.stat(directory)
            fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
            try:
                with os.fdopen(fd, "w") as stream:
                    json.dump({"version": 1, "parts": {stamp: runs for stamp, runs in sorted(known.items())
                                                       if stamp in present}}, stream)
                # (as old as the newest part: reading a timeline never makes its folder look written - the folders
                # nothing was written into for long are what gc --logs-older-than removes)
                when = max((part_written(part) for part in parts), default=0)
                os.utime(temporary, (when, when))
                os.replace(temporary, index)
                os.utime(directory, ns=(before.st_atime_ns, before.st_mtime_ns))
            except BaseException:
                with contextlib.suppress(OSError):
                    os.unlink(temporary)
                raise
    return chosen


def part_written(path):
    """When the older part PATH was last written (its newest record: the compression keeps the time), 0 if unknown."""
    try:
        return os.stat(path, follow_symlinks=False).st_mtime
    except OSError:
        return 0


def older_records(parts, keep=None, needle=None, tail=0):
    """The records KEEP wants of the timeline's older PARTS (oldest first), in time order: all of them, one part held
    at a time (a generator); with TAIL only the last TAIL, read from the newest part back as far as needed (a
    list)."""
    def of(part):
        return (record for record in part_records(part, needle) if keep is None or keep(record))
    if not tail:
        return (record for part in parts for record in sorted(of(part), key=lambda r: str(r.get("time"))))
    found = []
    for part in reversed(parts):
        if len(found) >= tail:
            break
        newest = sorted(deque(of(part), maxlen=tail - len(found)), key=lambda r: str(r.get("time")))
        found = newest + found
    return found


def part_holds(path, needle, chunk=1 << 20):
    """Whether the older part PATH (compressed or not) holds the bytes NEEDLE: read as a stream, never all at once."""
    try:
        stream = part_stream(path)
    except OSError:
        return False
    with stream:
        tail = b""
        try:
            while True:
                data = stream.read(chunk)
                if not data:
                    return False
                if needle in tail + data:
                    return True
                tail = (tail + data)[-len(needle):]
        except (OSError, EOFError, ValueError):
            return False


def run_needle(run):
    """How a record of RUN names it in the timeline's lines."""
    return b'"run": ' + json.dumps(run).encode()


def runs_in(path):
    """[{run, session, agent, first, last, events, kinds, status}] of the runs in activity.jsonl PATH and its older
    parts (rotated at its limit)."""
    runs = {}
    path = Path(path)
    records = (record for source in [*(part_records(part) for part in older_parts(path.parent, path.name)),
                                     each_record(path)] for record in source)
    for record in records:
        run = record.get("run") or "-"
        entry = runs.setdefault(run, {"run": run, "session": record.get("session"), "agent": record.get("agent"),
                                      "first": record.get("time"), "last": record.get("time"), "events": 0,
                                      "kinds": {}, "status": None, "running": None})
        entry["events"] += 1
        entry["kinds"][record["kind"]] = entry["kinds"].get(record["kind"], 0) + 1
        if isinstance(record.get("time"), str):
            entry["first"] = min(filter(None, [entry["first"], record["time"]]))
            entry["last"] = max(filter(None, [entry["last"], record["time"]]))
        details = record.get("details") if isinstance(record.get("details"), dict) else {}
        if record["kind"] == "session" and details.get("event") == "start":
            entry["running"], entry["agent"] = True, record.get("agent") or entry["agent"]
            entry["workspaces"] = details.get("workspaces")
        if record["kind"] == "session" and details.get("event") == "stop":
            entry["running"], entry["status"] = False, details.get("status")
    return sorted(runs.values(), key=lambda r: r.get("first") or "")


def logs_root():
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "logs"


def running_record(run):
    """run.json of the running sandbox RUN, or None."""
    try:
        return module("net").running().get(run)
    except Exception:  # noqa: BLE001 - no registry: not running
        return None


def canary_log_dir(run):
    """The log directory the canary record of RUN names (the record `sandbox-ai canaries list` keeps for a run that
    has ended too: a run that logged outside the default folders, --log-dir), when it holds a timeline; else None."""
    try:
        canaries = module("canary")
        record = canaries.read_json(canaries.run_state(run))
    except Exception:  # noqa: BLE001 - no record (an older sandbox-ai, a name that is no run): the other places
        return None
    directory = record.get("log_dir") if isinstance(record, dict) else None
    if not isinstance(directory, str) or not os.path.isabs(directory):
        return None
    path = Path(directory)
    try:
        if path.is_symlink() or not path.is_dir():
            return None
        return path if (path / ACTIVITY_FILE).is_file() or older_parts(path) else None
    except OSError:
        return None


def find_run(run):
    """The log directory whose activity.jsonl holds RUN: the running sandbox's, else the one its canary record names
    (an ended run that logged outside the default folders), else one of the default log directories (searched: their
    current timelines first, then their older parts, the newest first); None if none does."""
    record = running_record(run)
    if record and isinstance(record.get("log_dir"), str):
        return Path(record["log_dir"])
    kept = canary_log_dir(run)
    if kept is not None:
        return kept
    needle = json.dumps(run).encode()
    try:
        directories = sorted((p for p in logs_root().iterdir() if p.is_dir() and not p.is_symlink()),
                             key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return None
    found = in_current(directories, needle)
    if found is not None:
        return found
    for directory in directories:  # a run whose records were rotated out of the current timeline
        if any(part_holds(part, run_needle(run)) for part in reversed(parts_with(directory, older_parts(directory),
                                                                                  run))):
            return directory
    return None


def in_current(directories, needle):
    """The first of DIRECTORIES whose current activity.jsonl names the run NEEDLE (its JSON), or None."""
    for directory in directories:
        try:
            fd = os.open(directory / ACTIVITY_FILE, FILE_FLAGS)
        except OSError:
            continue
        try:
            if os.fstat(fd).st_size and stat.S_ISREG(os.fstat(fd).st_mode):
                with mmap.mmap(fd, 0, prot=mmap.PROT_READ) as data:
                    if data.find(b'"run": ' + needle) >= 0:
                        return directory
        except (OSError, ValueError):
            continue
        finally:
            os.close(fd)
    return None


def session_key(name):
    """The id of the session called NAME (its name, or its id: renamed sessions keep their id); NAME itself
    when there is no such session."""
    try:
        return module("sessions").resolve(name)
    except (OSError, ValueError):
        return name


def session_log_dir(name):
    """The log directory of the session NAME: the running sandbox's, else the one its options choose."""
    sessions = module("sessions")
    name = session_key(name)
    try:
        run = sessions.current_run(name, sessions.load(name))
    except (OSError, ValueError):
        run = f"session-{name}"
    record = running_record(run)
    if record and isinstance(record.get("log_dir"), str):
        return Path(record["log_dir"])
    data = sessions.load(name)
    a, _ = sessions.effective(data)
    if a is None:
        raise ValueError(f"cannot read the options of session {name}")
    if a.log_dir:
        return (Path(data["cwd"]) / Path(a.log_dir).expanduser()).resolve()
    workspace = (Path(data["cwd"]) / a.workspaces[0]).resolve()
    return default_log_dir(workspace)


def default_log_dir(project):
    """launcher().default_log_dir, without loading the launcher for it (a test keeps both the same): the log
    directory the wizard uses for PROJECT, per project, also for equal directory names."""
    project = Path(project)
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    digest = hashlib.sha256(os.fsencode(str(project))).hexdigest()[:12]
    return state / "sandbox-ai" / "logs" / f"{project.name or 'root'}-{digest}"


def printable(text):
    """launcher().printable, without loading the launcher for it (a test keeps both the same)."""
    return "".join(c if c in "\n\t" or c.isprintable() else f"\\x{ord(c):02x}" if ord(c) < 256
                   else f"\\u{ord(c):04x}" for c in str(text))


# -- the human-readable timeline --

KIND_STYLES = {"prompt": "accent", "reply": "bold", "tool": None, "command": "warn", "file": "ok", "network": "muted",
               "approval": "warn", "mcp": "accent", "session": "muted", "tokens": "dim"}


def safe(value):
    return printable(value).replace("\n", "\\n").replace("\t", " ")


def record_style(record):
    details = record.get("details") if isinstance(record.get("details"), dict) else {}
    if details.get("verdict") == "failed":  # (the host could not reach it: not the sandbox's refusal)
        return "warn"
    if details.get("verdict") == "denied" or details.get("status") in ("error", "denied") or \
            details.get("answer") in ("deny", "denied"):
        return "bad"
    return KIND_STYLES.get(record.get("kind"))


def local_time(record):
    seconds = epoch(record.get("time"))
    return (time.strftime("%Y-%m-%d", time.localtime(seconds)), time.strftime("%H:%M:%S", time.localtime(seconds))) \
        if seconds is not None else ("?", "??:??:??")


SANDBOX_SOURCES = {"files", "egress", "proxy", "approvals", "sandbox-ai"}


def agent_label(record):
    """Who an event is about: the agent (and its subagent) for what its transcript says, "sandbox" for what
    sandbox-ai observed (files, network, approvals, the session)."""
    if record.get("source") in SANDBOX_SOURCES:
        return "sandbox"
    label = str(record.get("agent") or "-")
    if record.get("subagent"):
        label += "/" + str(record["subagent"]).split(":")[0]
    return safe(label)[:16]


class TextOutput:
    """The timeline for a terminal: a date line when the day changes, then time, kind, agent and summary
    (the summary wraps under itself); with VERBOSE the details below each event."""

    def __init__(self, out=print, verbose=False, colour=None):
        self.t = module("textout")
        self.out, self.verbose = out, verbose
        self.colour = self.t.colour_enabled() if colour is None else colour
        self.day = None

    def show(self, record):
        t, day_time = self.t, local_time(record)
        if day_time[0] != self.day:
            self.day = day_time[0]
            t.section(day_time[0], self.out, self.colour)
        kind = str(record.get("kind"))[:8]
        style = record_style(record)
        lead = f"  {day_time[1]}  {t.style(kind.ljust(8), style, self.colour) if style else kind.ljust(8)}  " \
               f"{agent_label(record).ljust(14)}  "
        room = max(20, t.width() - t.visible_len(lead))
        summary = safe(record.get("summary") or "")
        if record.get("update"):
            summary += t.style("  (update)", "muted", self.colour)
        lines = t.wrap(summary, room)
        self.out(lead + lines[0])
        for more in lines[1:]:
            self.out(" " * t.visible_len(lead) + more)
        if self.verbose:
            details = record.get("details") if isinstance(record.get("details"), dict) else {}
            items = [(key, value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))
                     for key, value in details.items() if value not in (None, "", [], {})]
            items += [(name, record[name]) for name in ("source", "conversation", "id") if record.get(name)]
            indent = " " * t.visible_len(lead)
            width = max((len(safe(key)) for key, _ in items), default=0)
            room = max(20, t.width() - len(indent) - width - 2)
            for key, value in items:
                lines = t.wrap(safe(cut(value, 600)), room)
                self.out(indent + t.style(safe(key).ljust(width), "muted", self.colour) + "  " + lines[0])
                for more in lines[1:]:
                    self.out(indent + " " * (width + 2) + more)


# -- the command --

def follow_file(path, keep, show, interval=0.5, stop=None, start_at_end=True, position=None):
    """Show (SHOW(record)) every new record of PATH that KEEP wants until STOP is set or Ctrl-C; from POSITION
    (where read_records stopped) when given, else from the end (START_AT_END) or the start."""
    follow = position or Follow()
    if start_at_end and position is None:
        try:
            info = os.stat(path, follow_symlinks=False)
            follow = Follow(info.st_ino, info.st_size)
        except OSError:
            pass
    stop = stop or threading.Event()
    while not stop.is_set():
        try:
            lines = new_lines(Path(path).parent, Path(path).name, follow, READ_LIMIT)
        except OSError:
            lines = []
        for _, line in lines:
            record = json_object(line)
            if record is not None and isinstance(record.get("kind"), str) and keep(record):
                show(record)
        if not lines:
            stop.wait(interval)


def kinds_value(values):
    kinds = []
    for value in values or []:
        for part in value.split(","):
            part = part.strip().lower()
            if part:
                if part not in KINDS:
                    raise ValueError(f"--kind: no kind {part!r}; kinds: {', '.join(KINDS)}")
                kinds.append(part)
    return kinds


def parser():
    p = argparse.ArgumentParser(prog="sandbox-ai activity", description="What the agents did in a sandbox: prompts, "
                                "replies, tool calls, commands, file changes, network, approvals, tokens.",
                                epilog=f"Kinds: {', '.join(KINDS)}. TIME: 10m, 2h, 3d, 14:30, 2026-11-04 or an ISO "
                                "time.")
    p.add_argument("run", nargs="?", help="A run (see sandbox-ai net list, or --runs); default: every run")
    where = p.add_mutually_exclusive_group()
    where.add_argument("-s", "--session", metavar="NAME", help="The activity of a named session")
    where.add_argument("-p", "--project", type=Path, metavar="PATH", help="Every run of a project (its default "
                       "log directory)")
    where.add_argument("-l", "--log-dir", type=Path, metavar="DIR", help="Every run that logged into DIR")
    where.add_argument("--home", type=Path, metavar="DIR", help="Read the agents' transcripts in a sandbox HOME "
                       "(a session's home/ or a --state-dir) directly")
    p.add_argument("-f", "--follow", action="store_true", help="Go on showing new events (Ctrl-C ends)")
    p.add_argument("--since", metavar="TIME", help="Only events from TIME on")
    p.add_argument("-k", "--kind", action="append", metavar="KIND[,KIND]", help="Only these kinds; repeatable")
    p.add_argument("-g", "--grep", metavar="TEXT", help="Only events that contain TEXT")
    p.add_argument("-n", "--tail", type=int, default=0, metavar="N", help="Only the last N events (before --follow)")
    p.add_argument("-v", "--verbose", action="store_true", help="Each event's details too")
    p.add_argument("-j", "--json", action="store_true", help="JSON lines, one record per event")
    p.add_argument("--runs", action="store_true", help="List the runs of the log directory instead")
    return p


def run_id(name):
    """The run NAME stands for: a run id as it is, the name of a running sandbox (sandbox-ai list), or the last
    run of a kept start of that name; NAME itself when it is none of them."""
    try:
        net = module("net")
        runs = net.running()
        if name not in runs:
            return net.choose(runs, name).get("run") or name
    except ValueError:
        try:
            sessions = module("sessions")
            key = sessions.resolve(name)
            return sessions.current_run(key, sessions.load(key))
        except (OSError, ValueError):
            pass
    return name


def locate(a):
    """(log directory, run filter, session filter) for the arguments A."""
    if a.run:
        a.run = run_id(a.run)  # a name works as well as a run id
    if a.log_dir:
        return a.log_dir.expanduser(), a.run, None
    if a.session:
        return session_log_dir(a.session), a.run, session_key(a.session)
    if a.project:
        return default_log_dir(a.project.expanduser().resolve()), a.run, None
    if a.run:
        directory = find_run(a.run)
        if directory is None:
            raise ValueError(f"no activity of a run {a.run!r} found (a run with --log-dir elsewhere: add --log-dir)")
        return directory, a.run, None
    return default_log_dir(Path(os.getcwd()).resolve()), None, None


def print_runs(runs, out=print, as_json=False):
    if as_json:
        out(json.dumps(runs, indent=2, ensure_ascii=False))
        return
    t = module("textout")
    rows = []
    for entry in runs:
        state = "running" if entry.get("running") else "ended" if entry.get("running") is False else "?"
        if isinstance(entry.get("status"), int):
            state += f" ({entry['status']})"
        kinds = ", ".join(f"{n} {k}" for k, n in sorted(entry["kinds"].items(), key=lambda kv: -kv[1])[:5])
        rows.append([safe(entry["run"]), safe(entry.get("agent") or "-"), safe(entry.get("session") or "-"),
                     safe(entry.get("first") or "-")[:19].replace("T", " "),
                     t.style(state, "ok" if entry.get("running") else "muted"), str(entry["events"]), safe(kinds)])
    t.table(["RUN", "AGENT", "SESSION", "STARTED (UTC)", "STATE", "EVENTS", "MOST"], rows, out, indent=0,
            empty="no activity recorded here")


def home_timeline(a, keep, show):
    """--home: the transcripts of a sandbox HOME, read directly (from their start)."""
    home = a.home.expanduser()
    if not home.is_dir() or home.is_symlink():
        raise ValueError(f"no directory {home}")
    shown = []

    def sink(records):
        for record in records:
            if keep(record):
                shown.append(record)
    collector = Collector(home=home, sink=sink, from_start=True)
    while collector.poll(final=not a.follow)[1]:
        pass
    collector.poll(final=not a.follow)
    shown.sort(key=lambda r: r["time"])
    for record in shown[-a.tail:] if a.tail else shown:
        show(record)
    if a.follow:
        collector.sink = lambda records: [show(r) for r in records if keep(r)]
        while True:
            time.sleep(INTERVAL)
            collector.poll()


def cli(argv, out=None):
    a = parser().parse_args(argv)
    out = out or (lambda text: print(text, flush=True))
    kinds = kinds_value(a.kind)
    since = since_value(a.since) if a.since else None
    if a.tail < 0:
        raise ValueError("--tail must not be negative")
    printer = TextOutput(out, a.verbose)

    def show(record):
        if a.json:
            out(json.dumps(record, ensure_ascii=False))
        else:
            printer.show(record)
    if a.home:
        keep = matcher(a.run, None, kinds, since, a.grep)
        home_timeline(a, keep, show)
        return 0
    directory, run, session = locate(a)
    path = Path(directory) / ACTIVITY_FILE
    if a.runs:
        print_runs(runs_in(path), out, a.json)
        return 0
    # The older parts (the timeline rotated at its limit: 256 MiB, four days of a busy project) are read for a run -
    # its records wherever they are -, for --since (those written since then) and for a tail the current file does
    # not fill while it is still small (TAIL_BACK: just after a rotation it is nearly empty): then the newest older
    # part too, never further back - a tail with a filter that matches little must not read a month (nor, with a
    # current file of its usual size, another 256 MiB: 8 s for a --grep that finds nothing). Without any of them the
    # current file is shown, and that there are older parts is said. Before, only a run's were read: --since 7d
    # silently showed four days.
    parts = older_parts(directory)
    if since is not None:
        parts = [part for part in parts if part_written(part) >= since]
    if run:
        parts = parts_with(directory, parts, run)
    try:
        small = os.stat(path, follow_symlinks=False).st_size < TAIL_BACK
    except OSError:
        small = True
    wanted = parts if run or since is not None else parts[-1:] if a.tail and small else []
    if not path.exists() and not wanted and not a.follow:
        print(f"sandbox-ai activity: nothing recorded in {safe(directory)} yet (the timeline is written while a "
              "sandbox with a log directory runs)", file=sys.stderr)
        return 1
    if parts and not wanted and not a.tail:
        print(f"sandbox-ai activity: the current timeline is shown; {len(parts)} older parts of it "
              f"(since {safe(started_of(parts[0]))}) are read with --since TIME, --tail N or for a run",
              file=sys.stderr)
    keep = matcher(run, session, kinds, since, a.grep)
    needle = run_needle(run) if run else None
    position = Follow()
    records = read_records(path, keep, a.tail, position)
    records.sort(key=lambda r: str(r.get("time")))
    shown_any = False
    if a.tail:
        if len(records) < a.tail and wanted:
            records = older_records(wanted, keep, needle, a.tail - len(records)) + records
    else:
        for record in older_records(wanted, keep, needle):
            show(record)
            shown_any = True
    for record in records:
        show(record)
    if not records and not shown_any and not a.json and not a.follow:
        out(module("textout").style("no events" + (" match" if kinds or since or a.grep else ""), "muted"))
    if a.follow:
        # From where the listing stopped; without a file yet, from its start once it appears.
        follow_file(path, keep, show, start_at_end=False, position=position if position.inode is not None else None)
    return 0


def main(argv=None):
    try:
        return cli(sys.argv[1:] if argv is None else argv)
    except KeyboardInterrupt:
        return 0
    except BrokenPipeError:
        try:
            sys.stdout = open(os.devnull, "w")
        except OSError:
            pass
        return 0
    except (OSError, ValueError) as exc:
        print(f"sandbox-ai activity: {exc}", file=sys.stderr)
        return 1

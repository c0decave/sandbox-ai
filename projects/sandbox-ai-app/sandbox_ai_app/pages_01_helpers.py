"""A part of pages.py (see PAGES_PARTS: the parts run in its namespace, in order, as if their text stood in it). The helpers of the approvals page: how a question is described, the buttons, scopes and keys, the questions window."""
from __future__ import annotations


ANSWER_WAIT = 90  # seconds an answer may take (sandbox-ai approvals: up to 60)
REMOTE_ANSWER_WAIT = 130  # an answer on another host: SSH on top (and "always" waits for the certificate check)
REMOTE_POLL = 5000  # ms between two looks at the other hosts' open questions (one look per host at a time)
REMOTE_BACKOFF = 30  # s at most between two looks at a host that does not answer (REMOTE_POLL, doubled each time)
REMOTE_GRACE = 60  # seconds the questions of a host that stopped answering stay listed after its last answer
WAKE_SECONDS = 120  # seconds a host is asked for questions after the app started something (it may not be listed yet)
LOCAL = "local"  # the host of this machine's own questions
BLOCKED_REFRESH = 10  # seconds between two reads of what was refused without a question, while it is shown
UNDO_MS = 8000  # how long "Undo" is offered after an answer given on the page
# The tabs of the one table: the questions waiting for an answer, those answered (allowed, refused - with what the
# sandboxes refused without a question), those nobody answered in time (still answerable), all of them.
STATE_TABS = (("open", N_("tab|Open")), ("allowed", N_("tab|Allowed")), ("refused", N_("tab|Refused")),
              ("timeout", N_("tab|Timed out")), ("all", N_("tab|All")))
SNAPSHOT_WAIT = 30  # seconds a scan of the questions may take before the next one is tried
POLL_WAIT = 0.2  # seconds a scan on the GUI thread waits for one running in a thread


class BlockedRow(dict):
    """What a sandbox refused without a question of its own (sandbox-ai approvals blocked: a rule, the network
    options, the mode, the policy, the kill switch), as a row of the Approvals table's Refused tab. Its "id" is its
    own key (no question's); "blocked" is the entry itself, which the Blocked section acts on."""

    def __init__(self, item, ident):
        super().__init__(id=ident, kind=item.get("question_kind") or "blocked", time=item.get("time") or "",
                         question=printable(item.get("what") or ""), state="refused", blocked=item,
                         question_id=item.get("question"))


def ended(question):
    """QUESTION is an answer of a run that ended (backend.SandboxAI.ended_questions, or another host's "ended": true):
    it is listed to be read, greyed out, and nothing of it can be changed - its sandbox is gone."""
    return isinstance(question, dict) and question.get("ended") is True


def ENDED_WHY():  # noqa: N802 - a text, translated when said
    return tr("The sandbox of this answer has ended: it is listed to be read, and nothing can be changed any more. "
              "What was allowed always is under Inspection › Remembered.")


def listed_order(entry):
    """What the Approvals table lists ENTRY (host, run, record, question) by before it sorts the answered tabs by their
    answers: this machine's first, then the other hosts by name; then when it was asked and its id as numbers
    (backend.asked_order); then the run's name and the id as text, so that no two rows are ever equal and the order
    never depends on the order the runs and hosts were read in."""
    host, run, _, question = entry
    return (host != LOCAL, str(host), backend.asked_order(question), str(run), str(question.get("id")))


def entry_state(question):
    """open, timeout, allowed or refused (backend.question_state); a refusal without a question is refused."""
    return "refused" if isinstance(question, BlockedRow) else backend.question_state(question)


def state_text(question):
    """What the State column says of QUESTION when it does not count down: answered how (an automatic answer and a
    release's close never as the human's; the name where the name was allowed), timed out, refused why."""
    state = entry_state(question)
    if isinstance(question, BlockedRow):
        from .approvals_sections import kind_label
        return tr("refused: {why}", why=kind_label(question["blocked"].get("kind")))
    result = question.get("result") if isinstance(question.get("result"), dict) else {}
    over = ", " + tr("sandbox ended") if ended(question) else ""
    if state == "timeout":
        return (tr("timed out - still answerable") if backend.answerable(question) else tr("timed out")) + over
    if state == "allowed" and released_meanwhile(result):
        # Closed by a release while it waited (net allow, a name or a domain released elsewhere): nobody answered it
        # - never said as a human's "for this run".
        return tr("allowed by a release meanwhile (not answered)") + over
    automatic = automatic_text(result) if state in ("allowed", "refused") else None
    if automatic:
        return automatic + over  # (--ask allow, a release at the start: the host answered, not the human)
    if state in ("allowed", "refused"):
        scope = scope_text(result)
        text = (tr("allowed") if state == "allowed" else tr("refused")) + (f" ({scope})" if scope else "")
        return text + (", " + tr("asked again") if question.get("asked_again") or result.get("forgotten") else "") + over
    return ""


# The reasons the host gives an answer it gave by itself (sandbox-ai's approvals.AUTO_REASON, AUTO_REFUSED,
# RELEASED_REASON, RELEASED_REFUSED): matched, said in the app's language - never as the human's answer.
AUTOMATIC = ((re.compile(r"allowed automatically \(--ask allow\)"), N_("allowed automatically (--ask allow)")),
             (re.compile(r"refused automatically: --ask allow could not allow it( \(.*\))?"),
              N_("refused automatically (--ask allow)")),
             (re.compile(r"allowed automatically \(released at the start: (?P<what>.{1,260})\)"),
              N_("allowed automatically (released at the start: {what})")),
             (re.compile(r"refused automatically: released at the start \((?P<what>.{1,260})\), not resolved or not "
                         r"allowed"), N_("refused automatically (released at the start: {what})")))


def automatic_text(result):
    """How the State column says RESULT (a question's) when the host gave it by itself (--ask allow, a release at the
    start), else None."""
    reason = str(result.get("reason") or "") if isinstance(result, dict) else ""
    for pattern, words in AUTOMATIC:
        match = pattern.fullmatch(reason)
        if match:
            return tr(words, **({"what": printable(match["what"])} if "what" in match.groupdict() else {}))
    return None


SCOPE_WORDS = {"once": N_("once"), "run": N_("for this run"), "always": N_("always")}
NAME_SCOPE_WORDS = {"once": N_("the name {name}, once"), "run": N_("the name {name}, for this run"),
                    "always": N_("the name {name}, always")}


def workspace_key(workspace):
    """WORKSPACE as sandbox-ai keys a project (approved.json: the resolved path); itself when it cannot be resolved."""
    try:
        return str(Path(workspace).expanduser().resolve())
    except (OSError, RuntimeError, ValueError):
        return str(workspace)


def scope_text(result):
    """RESULT's scope in the app's language - with the name where the name was allowed (its "name": Allow the name),
    not only its address; "" for none."""
    scope = result.get("scope") if isinstance(result, dict) else None
    if isinstance(result, dict) and result.get("kept") == "always":
        scope = "always"  # (the project keeps it - Allow always, Block always -; the run holds it for the run: r3 L2)
    name = result.get("name") if isinstance(result, dict) else None
    if scope in NAME_SCOPE_WORDS and isinstance(name, str) and backend.HOST_NAME.fullmatch(name):
        return tr(NAME_SCOPE_WORDS[scope], name=printable(name))
    return tr(SCOPE_WORDS[scope]) if scope in SCOPE_WORDS else ""


# The reasons sandbox-ai records an answer with (its runtime and approvals modules), said in the app's language in
# the History; one it does not know stays as it is (bridges.reason_text does the same).
REASONS = ((r"answered", N_("answered")),
           (r"answered, being applied", N_("answered, being applied")),
           (r"released meanwhile: its address", N_("released meanwhile: its address")),
           (r"released meanwhile: (?P<name>[^ ]{1,253}) \((?P<what>.{1,260})\)",
            N_("released meanwhile: {name} ({what})")),
           (r"released meanwhile: (?P<name>[^ ]{1,253})", N_("released meanwhile: {name}")),
           (r"no answer within (?P<seconds>[0-9]{1,6}) s", N_("no answer within {seconds} s")),
           (r"no answer", N_("no answer")),
           (r"too many questions", N_("too many questions")),
           (r"blocked always for this project", N_("blocked always for this project")),
           (r"unreadable answer", N_("unreadable answer")),
           (r"the answer could not be handled", N_("the answer could not be handled")),
           (r"allowed with its connection question", N_("allowed with its connection question")),
           (r"an address of a name you allowed \(the name follows its addresses\)",
            N_("an address of a name you allowed (the name follows its addresses)")))
_REASONS = tuple((re.compile(pattern), words) for pattern, words in REASONS)


def reason_text(reason):
    """An answer's REASON (sandbox-ai's English) in the app's language where it is one sandbox-ai writes; an automatic
    answer's as the State column says it; else as it is (escaped)."""
    text = str(reason or "")
    automatic = automatic_text({"reason": text})
    if automatic:
        return automatic
    for pattern, words in _REASONS:
        match = pattern.fullmatch(text)
        if match:
            return tr(words, **{key: printable(value) for key, value in match.groupdict().items()})
    return printable(text)


def released_meanwhile(result):
    """RESULT (a question's) is the close of a release while it waited (the supervisor's covered and released_late:
    "released": true in its .done, a reason "released meanwhile"), not a human's answer."""
    return isinstance(result, dict) and result.get("decision") == "allow" and (
        result.get("released") is True or str(result.get("reason") or "").startswith("released meanwhile"))


def kind_name(kind):
    return {"connect": tr("connection"), "name": tr("new name on an open address"), "dns": tr("name lookup"),
            "push": tr("push"),
            "browser": tr("open a URL"), "mcp": tr("MCP tool call"), "http": tr("HTTP request"),
            "tool": tr("agent tool"), "device": tr("device"), "canary": tr("canary"),
            "bridge": tr("session bridge"), "mcp-egress": tr("MCP server connection"),
            "mcp-tools": tr("changed MCP definitions"), "ssh-sign": tr("SSH sign-in"),
            "ssh-legacy-crypto": tr("SSH with legacy cryptography"), "ssh-pin-host": tr("SSH host key"),
            "mode": tr("security mode")}.get(kind, printable(kind))


def shown(value, limit=300):
    """A value the agent chose (a text, or the arguments of a tool call), escaped and shortened."""
    if not isinstance(value, str):
        try:
            value = json.dumps(value, ensure_ascii=False, sort_keys=True)
        except (TypeError, ValueError):
            value = str(value)
    value = printable(value)
    return value if len(value) <= limit else value[:limit - 1] + "…"


def package_of(question):
    """The package of a question the package guard asks (a request's, with "package": {"ecosystem", "name",
    "version", "age_days", "malicious", "new_name_days", "allow"}), or None."""
    if isinstance(question, (backend.RemoteQuestion, BlockedRow)) or question.get("kind") != "http":
        return None
    package = question.get("package")
    return package if isinstance(package, dict) and package.get("name") else None


# What the package guard's and the secret guard's questions name for "every run of the project" (their "allow"): only
# these commands of sandbox-ai's own, with the package's spec or the values' WHAT@HOST (as the web UI's GUARD_ALLOW).
GUARD_ALLOW = (re.compile(r"sandbox-ai (packages) allow ((?:npm|pypi|crates|go):[A-Za-z0-9@][A-Za-z0-9@/._+~-]{0,213}"
                          r"(?:@[A-Za-z0-9][A-Za-z0-9.+_!-]{0,63})?)"),
               re.compile(r"sandbox-ai (secret-guard) allow ((?:[a-z0-9][a-z0-9_.-]{0,63}@[A-Za-z0-9*][A-Za-z0-9.*-]"
                          r"{0,252} ?){1,8})"))


def guard_allow_argv(text):
    """The words after sandbox-ai of a guard question's "allow" TEXT ("sandbox-ai packages allow pypi:requests",
    "sandbox-ai secret-guard allow github-token@example.org ..."), or None: nothing else a question names is run."""
    for pattern in GUARD_ALLOW:
        found = pattern.fullmatch(text.strip()) if isinstance(text, str) else None
        if found:
            return [found[1], "allow", *found[2].split()]
    return None


def malicious_package(question):
    """QUESTION is about a download the package guard holds as a known malicious version (its advisory)."""
    package = package_of(question)
    return bool(package and package.get("malicious"))


def package_rich(package, url):
    """What a package question asks, as rich_notice.Rich: the package and its version monospaced, then its advisory
    (a known malicious version), its age and whether its name is brand new. Everything the agent's request chose is
    escaped (shown)."""
    from . import rich_notice as R
    number = lambda value: isinstance(value, int) and not isinstance(value, bool)  # noqa: E731
    name = shown(package.get("name", "?"), 214) + (f" {shown(package['version'], 128)}" if package.get("version")
                                                   else "")
    parts = list(R.fmt(tr("download the {ecosystem} package {package}"),
                       ecosystem=shown(package.get("ecosystem", "?"), 10), package=R.code(name)).lines[0])
    facts = []
    if package.get("malicious"):
        # (where the verdict comes from: an advisory of osv.dev, or Datadog's dataset)
        facts.append(tr("KNOWN MALICIOUS (listed in Datadog's malicious-software-packages-dataset)")
                     if package.get("source") == "datadog" else
                     tr("KNOWN MALICIOUS (advisory {advisory})", advisory=shown(package["malicious"], 64)))
    if package.get("malicious_checked") is False:
        facts.append(tr("NOT looked up in the known malicious packages ({why})",
                        why=tr("the list here is damaged") if package.get("unchecked") == "damaged"
                        else tr("this run has no list of them")))
    age = package.get("age_days")
    facts.append(tr("release age unknown") if not number(age) else tr("released 1 day ago") if age == 1
                 else tr("released {days} days ago", days=age))
    if number(package.get("new_name_days")):
        facts.append(tr("first release {days} days ago: possibly a hallucinated or slopsquatted name",
                        days=package["new_name_days"]))
    parts.append(("text", ": " + ", ".join(facts) + " ("))
    parts += [*R.fmt("{url}", url=R.address(shown(url, 500))).lines[0], ("text", ")")]
    return R.Rich([parts])


SECRET_PLACES = {"url": N_("in the URL"), "header": N_("in a header"), "body": N_("in the body")}  # (whole phrases)


def secret_of(question):
    """What the secret guard found in a request it asks about (a request's, with "secret": {"host", "found": [{"id",
    "kind", "label", "where", "encoding"}], "allow"}), or None. Never a value: only what kind of one."""
    if isinstance(question, (backend.RemoteQuestion, BlockedRow)) or question.get("kind") != "http":
        return None
    secret = question.get("secret")
    found = secret.get("found") if isinstance(secret, dict) else None
    return secret if isinstance(found, list) and found and all(isinstance(item, dict) for item in found) else None


def secret_words(texts):
    """TEXTS as one list in a sentence: "a, b and c"."""
    texts = list(dict.fromkeys(texts))
    return texts[0] if len(texts) == 1 else tr("{list} and {last}", list=", ".join(texts[:-1]), last=texts[-1])


def secret_phrases(secret):
    """(what was found, where in the request, how it was encoded) of a secret guard question, each as words. A value
    the start handed out is named by its label (its variable and option), a token by its shape ("what looks like:
    GitHub token"); everything is escaped (shown)."""
    said, places, encodings = [], [], []
    for finding in secret["found"][:8]:
        label = shown(finding.get("label") or finding.get("id") or "?", 120)
        said.append(label if finding.get("kind") == "value" else tr("what looks like a credential ({shape})",
                                                                  shape=label))
        places.append(tr(SECRET_PLACES.get(finding.get("where"), SECRET_PLACES["body"])))
        encodings += [shown(part, 20) for part in str(finding.get("encoding") or "").split("+")
                      if part and part != "plain"]
    return secret_words(said), secret_words(places), secret_words(encodings) if encodings else ""


def secret_rich(secret, method, url):
    """What a secret guard question asks, as rich_notice.Rich: what kind of secret, the host monospaced, then the
    request and where in it the secret is. Everything the request chose is escaped (shown)."""
    from . import rich_notice as R
    what, places, encodings = secret_phrases(secret)
    parts = list(R.fmt(tr("send {what} to {host}"), what=what,
                       host=R.address(shown(secret.get("host", "?"), 253))).lines[0])
    parts.append(("text", " ("))
    parts += R.fmt("{method} {url}", method=R.code(shown(method, 20)), url=R.address(shown(url, 500))).lines[0]
    parts.append(("text", ", " + places + (f", {encodings}" if encodings else "") + ")"))
    return R.Rich([parts])


def kind_tag(question):
    """" [telemetry (Sentry)]" - what the host of QUESTION is, in the app's language (backend.host_kind_label); "" for a
    host nobody knows. A label: nothing decides on it."""
    label = backend.host_kind_label(question, kind_word)
    return f" [{label}]" if label else ""


def with_kind(question, host):
    """The address HOST of QUESTION as a part, followed by what it is (kind_tag), as one value of a text."""
    from . import rich_notice as R
    return R.Rich([[R.address(host), ("text", kind_tag(question))]])


def describe(question):
    """What a question asks, in the app's language; everything the agent chose is escaped. A question of another
    host is said as that host's sandbox-ai says it (escaped there and here). Plain text: describe_rich's."""
    return str(describe_rich(question))


def describe_rich(question):
    """describe() as rich_notice.Rich, for a notification: the address it asks for in the accent colour, the tool, the
    arguments and the device monospaced, the rest recognised."""
    from . import rich_notice as R
    if isinstance(question, backend.RemoteQuestion) and said_here(question):
        # Another host's question, or an ended run's: said from its fields in this app's language, as a live one
        # here is - not in its host's English (the German page showed both).
        question = {key: value for key, value in question.items() if key != "question"}
        if question.get("kind") == "connect" and question.get("claimed"):
            question["host"] = question["claimed"]
    if isinstance(question, (backend.RemoteQuestion, BlockedRow)):
        # (a host's question that carries no text is named by its kind in words, never by the kind's identifier -
        # "mcp-egress", "ssh-pin-host": audit r4 P14)
        text = printable(question.get("question") or "") or (
            kind_name(question.get("kind")) if isinstance(question.get("kind"), str) and question.get("kind") else "?")
        said = backend.host_kind_label(question)  # (another host's: its English tag, said in this language)
        if said:  # (a label, not a message: the tag as the question's text carries it)
            tag = question["host_kind"].get("label") or said
            text = text.replace(f" [{printable(tag)}]", kind_tag(question), 1)
        return R.recognise(text)
    kind = question.get("kind")
    if kind == "connect":
        # (the host computer itself - macOS: the Mac's own services through podman machine -: said first, r4 M4)
        parts = list(R.fmt(tr("connect to THIS COMPUTER (its own services) at {destination}")
                           if question.get("this_host") is True else tr("connect to {destination}"),
                           destination=R.address(question.get("destination", "?"))).lines[0])
        protocol = question.get("protocol")
        if protocol and protocol != "tcp":
            parts.append(("text", f" ({printable(protocol)[:10]})"))
        if question.get("host"):
            parts += [("text", " "), *R.fmt(tr("(named {host} by the agent, not verified)"),
                                             host=R.address(question["host"])).lines[0]]
        offer = backend.name_offer(question)
        if offer:  # its NAME can be allowed (it would be proven): every address that proves to be it - said early,
            # before a table's cell is cut (CELL_LIMIT)
            parts += [("text", " "), *R.fmt(tr("(Allow the name: every address that proves to be {host})"),
                                             host=R.address(offer[0])).lines[0]]
        parts += again_parts(question)
        hint = backend.dns_hint_of(question)
        if hint:  # the names the run's own DNS answered for this address: what the agent may mean, no proof
            names = ", ".join(hint["names"])
            if hint["more"]:
                names = tr("{names} and {count} more", names=names, count=hint["more"])
            parts += [("text", " "), *R.fmt(tr("(from this run's DNS: {names}; a hint, not a proof)"),
                                             names=names).lines[0]]
        released = question.get("https_only")
        if isinstance(released, str) and released:  # another port of a released name: why it asks
            parts += [("text", " "), *R.fmt(tr("({name} is released for HTTPS (port 443) only: this port asks)"),
                                             name=R.address(released)).lines[0]]
        return R.Rich([parts])
    if kind == "name":  # an address you opened serves many sites: the agent's choice of one is asked about
        return R.fmt(tr("use the name {name} at {destination} (the address is open because you opened it; the name is "
                        "the agent's choice, not verified: the address may serve other sites too)"),
                     name=R.address(question.get("name", "?")),  # (the agent's claim: no label beside it)
                     destination=R.address(question.get("destination", "?")))
    if kind == "dns":  # what an answer opens is said: HTTPS of its addresses, never another port
        return R.fmt(tr("look up the name {name} (allowing opens HTTPS (port 443) of its addresses; another port "
                        "asks again)"), name=with_kind(question, question.get("name", "?")))
    if kind == "push":
        refs = question.get("refs") if isinstance(question.get("refs"), list) else []
        new = (question.get("push") or {}).get("new") if isinstance(question.get("push"), dict) else None
        found = R.fmt(tr("push {refs} to {url} despite privacy warnings"),
                      refs=R.code(", ".join(printable(r) for r in refs[:10])), url=R.address(question.get("url", "?")))
        if isinstance(new, list) and new and all(isinstance(rule, str) for rule in new):
            # some warnings are allowed always for this repository, these are not: the answer must see which
            found = R.Rich([[*found.lines[0], ("text", " " + tr("(new warnings, not covered by what is allowed always "
                                                                "for this repository: {rules})",
                                                                rules=shown(", ".join(new[:20]), 400)))]])
        return found
    if kind == "browser":
        return R.fmt(tr("open {url} in your browser"), url=R.address(question.get("url", "?")))
    if kind == "bridge":  # sandbox-ai bridge: a call across it (a write: its diff in full below)
        text = tr("bridge {bridge}: {source} wants to {tool} on {target}: {arguments}",
                  bridge=shown(question.get("bridge", "?"), 8), source=shown(question.get("from", "?"), 80),
                  tool=shown(question.get("tool", "?"), 40), target=shown(question.get("to", "?"), 80),
                  arguments=shown(question.get("arguments", "")))
        return text + (" " + tr("(this answer covers this one write only)") if question.get("write") else "")
    # Rules of the project ask for these: which call it is must be seen before it is allowed.
    rule = tr("rule {rule} of {ruleset}", rule=shown(question.get("rule", "?"), 80),
              ruleset=shown(question.get("ruleset", "?"), 120))
    if kind == "mcp" and question.get("server_request"):
        # What an MCP server asks of the agent's side (a form, a web page, the model, the agent's folders, an upload):
        # the relay's reason says what in plain words; its parameters in full below the list.
        return R.fmt(tr("let the agent answer {tool} of the MCP server {server}: {reason} ({rule})"),
                     tool=R.code(shown(question.get("tool", "?"), 128)),
                     server=R.code(shown(question.get("server", "?"), 40)),
                     reason=shown(question.get("reason", ""), 600), rule=rule)
    if kind == "mcp":
        # Its arguments in full are below the list (ArgumentsBox): the line says it shortened them, before them (a
        # table's cell is cut after 300 characters).
        values = {"tool": R.code(shown(question.get("tool", "?"), 128)),
                  "server": R.code(shown(question.get("server", "?"), 40)),
                  "arguments": R.code(shown(question.get("arguments", ""))), "rule": rule}
        if backend.arguments_whole(question):
            return R.fmt(tr("call the MCP tool {tool} of {server} with {arguments} ({rule})"), **values)
        return R.fmt(tr("call the MCP tool {tool} of {server} (arguments shortened here: in full below) with "
                        "{arguments} ({rule})"), **values)
    if kind == "tool":  # as an MCP call's: its arguments in full below the list where the line shortens them
        values = {"agent": shown(question.get("agent", "?"), 20), "tool": R.code(shown(question.get("tool", "?"), 128)),
                  "arguments": R.code(shown(question.get("arguments", ""))), "rule": rule}
        if backend.arguments_whole(question):
            return R.fmt(tr("let {agent} use its tool {tool} with {arguments} ({rule})"), **values)
        return R.fmt(tr("let {agent} use its tool {tool} (arguments shortened here: in full below) with {arguments} "
                        "({rule})"), **values)
    if kind == "http" and package_of(question):  # the package guard's: the package, its age, the advisory
        return package_rich(package_of(question), question.get("url", "?"))
    if kind == "http" and secret_of(question):  # the secret guard's: what kind of secret, to which host
        return secret_rich(secret_of(question), question.get("method", "?"), question.get("url", "?"))
    if kind == "http":
        return R.fmt("{method} {url} ({rule})", method=R.code(shown(question.get("method", "?"), 20)),
                     url=with_kind(question, shown(question.get("url", "?"), 500)), rule=rule)
    if kind == "device":
        nodes = question.get("nodes") if isinstance(question.get("nodes"), list) else []
        device = ", ".join(shown(n, 200) for n in nodes[:10]) or shown(question.get("value", "?"))
        return R.fmt(tr("attach the device {device} ({rule})"), device=R.code(device), rule=rule)
    if kind == "canary":
        return R.fmt(tr("canary {name}: {summary}"), name=R.code(shown(question.get("canary", "?"), 40)),
                     summary=shown(question.get("summary", ""), 500))
    if kind == "mcp-egress":
        # An MCP server of a session wants a destination its session may not reach (LIVE-1: the row said only
        # "mcp-egress"): the server, where it goes (the name and port, and the address the name is at), its session.
        values = {"server": R.code(shown(question.get("server", "?"), 64)),
                  "destination": R.address(shown(question.get("destination", "?"), 300)),
                  "session": shown(question.get("session") or "", 80)}
        parts = list(R.fmt(tr("MCP server {server} of the session {session} wants to connect to {destination}")
                           if question.get("session") else
                           tr("MCP server {server} (started on its own) wants to connect to {destination}"),
                           **values).lines[0])
        if question.get("name") and question.get("at_address"):
            parts += [("text", " "), *R.fmt(tr("(at the address {address})"),
                                             address=R.address(shown(question["at_address"], 80))).lines[0]]
        return R.Rich([parts])
    if kind == "mcp-tools":  # a server's definitions changed: before and after are in the details
        tools = question.get("tools") if isinstance(question.get("tools"), list) else []
        changes = ", ".join(f"{shown(t.get('tool'), 80)} ({shown(t.get('change'), 10)})" for t in tools[:6]
                            if isinstance(t, dict)) + (" …" if len(tools) > 6 else "")
        return R.fmt(tr("use the changed definitions of the MCP server {server}: {changes} (before and after in the "
                        "details; Allow always pins them for the project)"),
                     server=R.code(shown(question.get("server", "?"), 40)), changes=changes)
    if kind == "ssh-sign":
        hosts = question.get("hosts") if isinstance(question.get("hosts"), list) else []
        return R.fmt(tr("sign in with the SSH key {ssh_key} to {host} as {user} (host key {hostkey}; this answer covers "
                        "this one signature)"), ssh_key=R.code(shown(question.get("key", "?"), 40)),
                     host=R.address(shown(", ".join(str(h) for h in hosts) or question.get("hostkey") or "?", 300)),
                     user=shown(question.get("user", "?"), 64), hostkey=shown(question.get("hostkey", "?"), 80))
    if kind == "ssh-legacy-crypto":
        return R.fmt(tr("let the SSH proxy of the key {ssh_key} talk to {host} with legacy cryptography ({problem}); this "
                        "answer covers this host for the rest of the run"),
                     ssh_key=R.code(shown(question.get("key", "?"), 40)),
                     host=R.address(f"{shown(question.get('host', '?'), 253)}:{shown(question.get('port', '?'), 6)}"),
                     problem=shown(question.get("problem", ""), 200))
    if kind == "ssh-pin-host":
        return R.fmt(tr("trust the host key of {host} for the SSH proxy of the key {ssh_key}: {fingerprint} (compare it "
                        "with the one you know for that host; this answer covers this run)"),
                     host=R.address(f"{shown(question.get('host', '?'), 253)}:{shown(question.get('port', '?'), 6)}"),
                     ssh_key=R.code(shown(question.get("key", "?"), 40)),
                     fingerprint=f"{shown(question.get('keytype', ''), 40)} {shown(question.get('fingerprint', '?'), 80)}"
                     .strip())
    if kind == "mode":  # (no question: the run's security mode was changed)
        return R.fmt(tr("security mode {was} → {mode}"), was=shown(question.get("was", "?"), 20),
                     mode=shown(question.get("mode", "?"), 20))
    return unknown_kind(question)


def unknown_kind(question):
    """The line of a question whose kind this app has no words for (a newer sandbox-ai's): the sentence its
    sandbox-ai said where it carries one, else the kind with what the question names - never the kind's identifier
    alone (LIVE-1)."""
    from . import rich_notice as R
    if isinstance(question.get("question"), str) and question["question"].strip():
        return R.recognise(printable(question["question"]))
    subject = [shown(question[key], 300) for key in ("server", "tool", "name", "destination", "url", "host", "key",
                                                      "value") if isinstance(question.get(key), (str, int))
               and not isinstance(question.get(key), bool) and str(question[key])]
    name = kind_name(question.get("kind") or "?")
    return R.Rich([[("text", f"{name}: {', '.join(subject)}" if subject else name)]])


def said_here(question):
    """Another host's (or an ended run's) QUESTION carries what this app says it with (approvals list --json: a
    connection's destination, a lookup's name, a name and the address it is used at)."""
    kind = question.get("kind")
    if kind == "connect":
        return isinstance(question.get("destination"), str)
    if kind == "dns":
        return isinstance(question.get("name"), str)
    if kind == "name":
        return isinstance(question.get("name"), str) and isinstance(question.get("destination"), str)
    return False


def again_parts(question):
    """The parts of describe_rich that say why a connection QUESTION about a name comes again (backend.again_of) and
    what ends it: the same address again or another one, each counted; a name opens HTTPS (port 443) only, so on
    another port the address has to be allowed; a released name whose address did not prove to be it says so."""
    from . import rich_notice as R
    again = backend.again_of(question)
    if not again:
        return []
    name = R.address(again["name"])
    every = backend.every_address_offer(question) and not again["address_only"]
    if again["released"]:
        parts = [("text", " "), *R.fmt(tr("({name} again, at an address that did not prove to be it: the name is "
                                          "released; use Allow the name at every address to end these questions)")
                                       if every else tr("({name} again, at an address that did not prove to be it: "
                                                        "the name is released)"), name=name).lines[0]]
        count = tr("(the {nth} question for this name)", nth=ordinal(again["count"])) if again["count"] >= 2 else ""
        return parts + ([("text", " " + count)] if count else [])
    if every:  # (the one answer that ends them: the name at every address)
        parts = [("text", " "), *R.fmt(tr("({name} again, at another address: use Allow the name at every address to "
                                          "end these questions)"), name=name).lines[0]]
        count = tr("(the {nth} address for this name)", nth=ordinal(again["addresses"])) \
            if again["addresses"] >= 2 and not again["legacy"] else ""
        return parts + ([("text", " " + count)] if count else [])
    here = again["here"] >= 2 and not again["legacy"]
    texts = {(True, False): N_("({name} again at this address: use Allow the name to end these questions)"),
             (False, False): N_("({name} again, at another address: use Allow the name to end these questions)"),
             (True, True): N_("({name} again at this address: a name opens HTTPS (port 443) only, so this address has "
                              "to be allowed itself)"),
             (False, True): N_("({name} again, at another address: a name opens HTTPS (port 443) only, so this "
                               "address has to be allowed itself)")}
    parts = [("text", " "), *R.fmt(tr(texts[here, again["address_only"]]), name=name).lines[0]]
    if again["legacy"]:  # (an older sandbox-ai's: its questions for the name counted, whatever the address)
        count = tr("(the {nth} question for this name)", nth=ordinal(again["count"])) if again["count"] >= 2 else ""
    elif here:
        count = tr("(the {nth} question for it at this address)", nth=ordinal(again["here"]))
    else:
        count = tr("(the {nth} address for this name)", nth=ordinal(again["addresses"])) \
            if again["addresses"] >= 2 else ""
    return parts + ([("text", " " + count)] if count else [])


def why_asked(question):
    """Why QUESTION is asked, in plain words (what the app knows of it: the network settings, a ruleset's rule, a
    privacy warning, the agent's wish to open a page)."""
    if isinstance(question, backend.RemoteQuestion):
        return ""
    kind = question.get("kind")
    if kind in ("connect", "dns"):
        return tr("Asked because the sandbox's network settings do not allow it.")
    if kind == "name":
        return tr("Asked because this name is new on an address you opened: one address can serve many sites, and the "
                  "agent chose this one. Allow always remembers the name (not the address) for the project.")
    if malicious_package(question) and package_of(question).get("source") == "datadog":
        return tr("Asked by the package guard: this version is listed as malicious in Datadog's "
                  "malicious-software-packages-dataset. Deny it unless you know why you need it; an allow covers "
                  "this one download only.")
    if malicious_package(question):
        return tr("Asked by the package guard: this version is on the list of known malicious packages (advisory "
                  "{advisory}, https://osv.dev/vulnerability/{advisory}). Deny it unless you know why you need it; "
                  "an allow covers this one download only.", advisory=shown(package_of(question)["malicious"], 64))
    if package_of(question):
        command = package_of(question).get("allow")
        return tr("Asked by the package guard: a version this young, or a package this new, may be malware nobody "
                  "has reported yet, or a made-up name somebody registered.") + \
            (" " + tr("To allow the package in every run of the project: {command}", command=shown(command, 300))
             if command else "")
    if secret_of(question):
        command = secret_of(question).get("allow")
        return tr("Asked by the secret guard: this request carries a secret to a host it was not given for. The "
                  "value is never shown, only what kind it is. Deny it unless you know that it belongs there (a test "
                  "fixture, a token of that host).") + \
            (" " + tr("To allow that kind of value for that host in every run of the project: {command}",
                      command=shown(command, 600)) if command else "")
    if kind in ("http", "mcp", "tool", "device"):
        return tr("Asked because rule {rule} of the ruleset {ruleset} asks before it. The network settings do not "
                  "change that.", rule=shown(question.get("rule", "?"), 80), ruleset=shown(question.get("ruleset", "?"),
                                                                                            120))
    if kind == "push":
        return tr("Asked because the privacy check found warnings in what is pushed.") + " " + tr(
            "Allow always remembers this repository and these warnings for the project: a later push to it with other "
            "warnings asks again.")
    if kind == "browser":
        return tr("The agent asks to open this page in your browser.")
    if kind == "mcp-egress":
        return tr("Asked because an MCP server reaches what its session may reach, and this is not among it. An "
                  "answer opens it for this server only, not for the agent.")
    if kind == "canary":
        return tr("A decoy file was touched: nothing legitimate uses it. The sandbox waits for you.")
    if kind == "bridge":
        return tr("Asked because the session bridge asks before calls across it (its --ask), and before every write, "
                  "with the diff below.")
    return ""


def needs_details(question, arguments):
    """QUESTION cannot be answered safely from its line alone: its call's arguments are shortened there (ARGUMENTS,
    its ArgumentsBox, opened them by itself: a long post, a write's diff across a bridge), or a decoy file was
    touched (why_asked says what that means). Its Details open by themselves."""
    if getattr(arguments, "needed", False):
        return True
    return not isinstance(question, backend.RemoteQuestion) and question.get("kind") == "canary"


def openable_url(text):
    """QUrl of TEXT if it is an http or https URL with a host (what "Open here" opens), else None."""
    url = QUrl(str(text or ""), QUrl.ParsingMode.StrictMode)
    if url.isValid() and url.scheme().lower() in ("http", "https") and url.host():
        return url
    return None


# One button per scope of an allow (user 2026-11-19: "'immer erlauben', 'immer auch für Folgesessions' ebenfalls als
# eigene Buttons"): (action of the buttons and keys, scope sandbox-ai is sent, label).
ALLOW_SCOPES = (("allow", "once", N_("Allow once")), ("allow-for-run", "run", N_("Allow for this run")),
                ("allow-always", "always", N_("Allow always")))
SCOPE_OF = {action: scope for action, scope, _ in ALLOW_SCOPES}
# What sandbox-ai says of an allowed lookup whose name points only at non-public addresses (approvals.PRIVATE_SAID): the
# page asks whether to open them all the same (ApprovalsPage.private_offered, --private).
PRIVATE_SAID = "resolves only to non-public addresses"
ONCE_ONLY = ("canary", "browser")  # a canary's alarm (Continue) and a page to open: answered this once, nothing kept


class SteadyButton(QPushButton):
    """A button as wide as the longest of its texts (TEXTS: callables, translated when asked): Allow once says "Open
    here and allow" for another host's page - its new text never makes it wider and moves the buttons after it (user
    2026-11-28: the Approvals window jumped when a question came). Measured with each text in turn once it has its
    style (shown), and again when its font or style changes."""

    def __init__(self, text, texts=()):
        super().__init__(text)
        self.texts, self.fitting = tuple(texts), False

    def fit(self):
        if self.fitting or not self.texts:
            return
        self.fitting = True
        try:
            now, widest = self.text(), 0
            for said in (now, *(text() for text in self.texts)):
                self.setText(said)
                widest = max(widest, QPushButton.sizeHint(self).width())
            self.setText(now)
        finally:
            self.fitting = False
        if self.minimumWidth() != widest:
            self.setMinimumWidth(widest)

    def showEvent(self, event):  # noqa: N802
        self.fit()
        super().showEvent(event)

    def changeEvent(self, event):  # noqa: N802
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange) and self.isVisible():
            self.fit()


# A click whose mouse press came less than FRESH_CLICK seconds after the question its button answers appeared or
# changed (or before it) answers nothing: it was aimed at what was there before (user 2026-11-28: the window jumped
# when a question came - a click a moment later must never land on another answer). A key or a click made by the
# program has no press: never held back (the keys of the list only answer in a list the human chose: arm_keys).
FRESH_CLICK = 0.6
PRESS_LIFE = 5.0  # seconds a press counts (a press released elsewhere clicked nothing)


class PressClock(QObject):
    """When the mouse was last pressed on one of OWNER's answer buttons (OWNER.answers_pressed_at)."""

    def __init__(self, owner, buttons):
        super().__init__(owner)
        self.owner = owner
        for button in buttons:
            button.installEventFilter(self)

    def eventFilter(self, watched, event):  # noqa: N802
        if event.type() == QEvent.Type.MouseButtonPress:
            self.owner.answers_pressed_at = time.monotonic()
        return False


def answers_for(owner, key):
    """OWNER's answer buttons answer KEY now (the question highlighted, or the keys of those selected): when it
    changes, the time is noted - a click pressed just after it answers nothing (fresh_click)."""
    if key != getattr(owner, "answers_key", None):
        owner.answers_key = key
        owner.answers_changed_at = time.monotonic()


def fresh_click(owner, note=None):
    """True (and said at the pointer, and in NOTE: a label) when the click being handled was pressed less than
    FRESH_CLICK seconds after OWNER's buttons came to answer another question, or before: nothing is answered."""
    pressed, owner.answers_pressed_at = getattr(owner, "answers_pressed_at", None), None
    changed = getattr(owner, "answers_changed_at", None)
    if pressed is None or changed is None or time.monotonic() - pressed > PRESS_LIFE or \
            pressed - changed >= FRESH_CLICK:
        return False
    said_changed(note, "a click pressed as its question appeared or changed: nothing answered")
    return True


def said_changed(note, logged):
    """Say at the pointer (and in NOTE, a label) that the question changed before the click: nothing answered."""
    said = tr("The question changed just before the click: nothing was answered. Click again to answer it.")
    if note is not None:
        note.setText(said)
    QToolTip.showText(QCursor.pos(), said)
    applog.log("INFO", "approvals", logged)


def guard_menu(owner, view, note=None):
    """VIEW's right-click menu answers the question (or those selected) it was opened for only: one that went or
    changed while the menu was open - answered elsewhere, timed out, another selected by itself - is not answered by
    it (widgets.context_menu's subject: OWNER's answers_key, answers_for), said as for a fresh click (review 24h 6)."""
    view.menu_subject = lambda: getattr(owner, "answers_key", None)
    view.menu_subject_changed = lambda: said_changed(note, "a menu's entry chosen after its question changed: "
                                                           "nothing answered")
    return view


def allow_buttons(owner, keys):
    """The three Allow buttons of OWNER (the Approvals page, the Questions window), each answering with its scope at
    once: Allow once, Allow for this run (every same request until this sandbox stops), Allow always (remembered for
    the project: its next starts and resumed sessions too). KEYS: the keys each tooltip names. Allow once is as wide
    as "Open here and allow" too (its text for another host's page)."""
    tips = {"once": tr("Allowed this time only: the next same request is asked again ({keys})", keys=keys["once"]),
            "run": tr("Every same request is allowed without a question until this sandbox stops; a resumed session "
                      "asks once whether to release its destinations again ({keys})", keys=keys["run"]),
            "always": tr("Allowed now and remembered for the project: also at its later starts and resumed "
                         "sessions, without a question (Forget… under Inspection › Remembered lifts it; {keys})",
                         keys=keys["always"])}
    made = []
    for action, scope, label in ALLOW_SCOPES:
        button = SteadyButton(tr(label), (lambda: tr("Open here and allow"),) if scope == "once" else ())
        button.setAccessibleName(tr(label))
        button.setToolTip(safe_tooltip(tips[scope]))  # (the app's own words: escaped all the same)
        button.setProperty("base_tip", tips[scope])  # (scope_tips adds what a question's answer opens)
        button.clicked.connect(lambda _=False, a=action: owner.act(a))
        made.append(button)
    owner.allow_button, owner.allow_run_button, owner.allow_always_button = made
    return made


def HTTPS_ONLY_NOTE():  # noqa: N802 - a text, translated when said
    """What allowing a name opens (a lookup question's buttons and the note after its answer)."""
    return tr("A name opens HTTPS (port 443) of its addresses; another port asks again.")


def ADDRESS_ONLY_NOTE(name, port=443):  # noqa: N802 - a text, translated when said
    """What Allow once and Allow for this run of a connection that names a host open: its address, not the name -
    and on another port than HTTPS (443), where a name opens nothing, Allow the name is not promised."""
    if port != 443:
        return tr("This address only: a name opens HTTPS (port 443) only, so {name} at this port is asked about at "
                  "each address.", name=printable(name))
    return tr("This address only: {name} at another address is asked about again (Allow the name opens HTTPS (port "
              "443) of every address that proves to be it).", name=printable(name))


# What another host's question says "Allow always" remembers (sandbox-ai's approvals.always, in its words: "always" of
# approvals list --json) - the name, and how it is proven; anything else is the address.
ALWAYS_SAID = ((re.compile(r"Allow always: (?P<name>\S{1,253}) if its certificate proves it on this connection, "
                           r"else .{1,60} \(address only\)"), "on connection"),
               (re.compile(r"Allow always: (?P<name>\S{1,253}) \(verified by its certificate\)"), "certificate"),
               (re.compile(r"Allow always: (?P<name>\S{1,253}) \(verified: sandbox-ai pinned it to this address\)"),
                "pinned"))


def always_name(question):
    """(NAME, how) when "Allow always" of the connection QUESTION remembers its name (the supervisor's verdict,
    ApprovalBroker.remembers: "on connection" - its certificate on the approved connection decides -, "certificate",
    "pinned"), else None: the address is remembered. Another host's from what it says ("always")."""
    if not isinstance(question, dict) or question.get("kind") != "connect":
        return None
    if isinstance(question, backend.RemoteQuestion) and not isinstance(question.get("remembers"), dict):
        # (an older host: its list has only the sentence)
        said = question.get("always") if isinstance(question.get("always"), str) else ""
        for pattern, how in ALWAYS_SAID:
            match = pattern.fullmatch(said)
            if match and backend.HOST_NAME.fullmatch(match["name"]):
                return match["name"], how
        return None
    remembers = question.get("remembers") if isinstance(question.get("remembers"), dict) else {}
    name, how = remembers.get("host"), remembers.get("verified")
    if isinstance(name, str) and backend.HOST_NAME.fullmatch(name) and how in ("on connection", "certificate",
                                                                                 "pinned"):
        return name, how
    return None


def ALWAYS_NOTE(question, claimed):  # noqa: N802 - a text, translated when said
    """What Allow always of the connection QUESTION that names CLAIMED keeps (approvals.answer): the name, remembered
    for the project and released for this run where its certificate proves it (release_remembered), else the
    address."""
    found = always_name(question)
    port = question.get("port") if isinstance(question.get("port"), int) else 443
    if found is None and port != 443:
        return ADDRESS_ONLY_NOTE(claimed, port)  # (a name opens nothing on this port)
    if found is None:
        return tr("Allow always remembers this address only: {name} at another address is asked about again.",
                  name=printable(claimed))
    name, how = printable(found[0]), found[1]
    if how == "certificate":
        return tr("Allow always remembers {name} for the project and releases it for this run: every address that "
                  "proves to be it (HTTPS, port 443).", name=name)
    if how == "pinned":
        return tr("Allow always remembers {name} for the project (sandbox-ai pinned it to this address).", name=name)
    return tr("Allow always remembers {name} for the project and releases it for this run (every address that proves "
              "to be it, HTTPS port 443) if its certificate proves it on this connection; else this address only.",
              name=name)


def scope_tips(owner, entry):
    """OWNER's Allow buttons' tooltips for the question ENTRY: a lookup's say what a name opens (HTTPS only); a
    connection's that names a host what each opens: Allow once and for this run this address only, Allow always the
    name where its certificate proves it (ALWAYS_NOTE), else the address."""
    question = entry[1] if entry is not None and hasattr(entry[1], "get") and \
        not isinstance(entry[1], BlockedRow) else None
    dns = question is not None and question.get("kind") == "dns"
    claimed = backend.claimed_name(question) if question is not None else None
    port = question.get("port") if question is not None else None
    for button in (owner.allow_button, owner.allow_run_button, owner.allow_always_button):
        base = button.property("base_tip")
        if not base:
            continue
        if dns:
            note = HTTPS_ONLY_NOTE()
        elif claimed and button is owner.allow_always_button:
            note = ALWAYS_NOTE(question, claimed)
        elif claimed:
            note = ADDRESS_ONLY_NOTE(claimed, port if isinstance(port, int) else 443)
        else:
            note = ""
        tip = safe_tooltip(f"{base} {note}" if note else base)
        button._tooltip = tip  # (set_enabled shows it while the button is on, its why while off)
        if button.isEnabled() and widgets.fix_of(button) is None:  # (one that offers a fix says why: set_enabled)
            button.setToolTip(tip)


# Allow the NAME of a connection question, not only its address (approvals allow ID --name): every address that
# proves to be it passes without a question - once (this connection), for the run (pinned like --allow-host), always.
NAME_SCOPES = (("once", N_("Allow the name once")), ("run", N_("Allow the name for this run")),
               ("always", N_("Allow the name always")), ("every", N_("Allow the name at every address")))
# The name at every address for the run (approvals allow ID --every-address): offered where the name keeps asking at
# new addresses (a CDN's), which nothing contacts to prove it - the one answer that ends those questions.
EVERY = "every"
# A workbench's (--service bench) question for a package mirror: every mirror of Debian, PyPI, npm and crates.io for
# the run in one answer (approvals allow ID --mirrors) - an entry of the same menu, shown where it is offered.
MIRRORS = "mirrors"
MIRRORS_LABEL = N_("Allow the package mirrors for this run")


def EVERY_TIP(name):  # noqa: N802 - a text, translated when said
    return tr("{name} at any address until this sandbox stops: the agent picks the address (not checked before the "
              "connection); each connection must show the name's certificate", name=printable(name))
NAME_PROOF_WORDS = {"certificate": N_("its certificate, checked on this connection"),
                    "resolver": N_("this host's resolver, asked when you answer")}


def release_prefill(entry):
    """What the Allow… dialog is filled in with for ENTRY: {"hosts": [NAME]} for a connection to port 443 that names
    a host, else {"tcp": [ADDRESS:PORT]}; a Blocked row's connection its address; {} for anything else (the domain
    field stays empty: a domain is the menu's own entry)."""
    question = entry[1] if entry is not None else None
    if isinstance(question, BlockedRow):
        target = (question.get("blocked") or {}).get("target") if isinstance(question.get("blocked"), dict) else None
        tcp = target.get("tcp") if isinstance(target, dict) else None
        return {"tcp": [str(tcp)]} if isinstance(tcp, str) and tcp else {}
    if not isinstance(question, dict) or question.get("kind") != "connect":
        return {}
    name = backend.claimed_name(question)
    port = question.get("port")
    if name and port == 443:
        return {"hosts": [name]}
    destination = question.get("destination")
    return {"tcp": [str(destination)]} if isinstance(destination, str) and destination else {}


def name_button(owner):
    """The Allow the name button of OWNER (the Approvals page, the Questions window): a menu of its scopes, each one
    click (OWNER.act_name(scope))."""
    button = QPushButton(tr("Allow the name"))
    button.setAccessibleName(tr("Allow the name"))
    menu = QMenu(button)
    menu.setToolTipsVisible(True)
    owner.name_actions = {}
    for scope, label in NAME_SCOPES:
        action = menu.addAction(tr(label))
        action.triggered.connect(lambda _=False, chosen=scope: owner.act_name(chosen))
        owner.name_actions[scope] = action
    action = menu.addAction(tr(MIRRORS_LABEL))
    action.triggered.connect(lambda _=False: owner.act_name(MIRRORS))
    owner.name_actions[MIRRORS] = action
    button.setMenu(menu)
    owner.allow_name_button = button
    return button


def name_refused(page, entry, scope):
    """Why ENTRY's NAME cannot be allowed with SCOPE, or None (the caps of the same scope for its address). A name the
    connection only claims (no offer: it cannot be proven for this connection now) for the run or always, never
    once; an answered question's name for the run or always too (released as net allow does)."""
    if entry is None:
        return tr("Select a question first.")
    question = entry[1]
    if isinstance(question, BlockedRow):
        return tr("Offered on a question only.")
    if ended(question):
        return ENDED_WHY()
    if scope == MIRRORS:
        if backend.mirrors_offer(question) is None:
            return tr("Offered on a workbench's question for a package mirror.")
        if not backend.answerable(question):
            return tr("Answered already: nothing waits for it.")
        return page.answer_rules(entry)["allow"] or page.scope_refused(entry, "run")
    if backend.claimed_name(question) is None:
        return NO_NAME_WHY()
    if not backend.answerable(question):
        if scope == "once":
            return tr("Answered already: nothing waits for it. Release the name for this run or always.")
        return page.release_refused(entry, scope)
    if backend.name_offer(question) is None and scope == "once":
        return tr("Only the agent names it for this connection: released for this run or always, never once.")
    if scope == EVERY:
        if not backend.every_address_offer(question):
            return tr("Offered where the name keeps asking at new addresses.")
        scope = "run"
    return page.answer_rules(entry)["allow"] or page.scope_refused(entry, scope)


def NO_NAME_WHY():  # noqa: N802 - a text, translated when said
    return tr("The connection names no host name: only its address can be released (Allow, or Add a release…).")


def CLAIM_ONLY_TIP(name):  # noqa: N802 - a text, translated when said
    """What releasing a name only the agent claims does and does not do."""
    return tr("Only the agent names {name} for this connection. Releasing it opens HTTPS (port 443) of the addresses "
              "this computer's resolver gives it; this and every later connection passes only where it proves the "
              "name (its certificate or this computer's resolver).", name=printable(name))


def update_name_button(page, owner, entry):
    """OWNER's Allow the name button and its scopes for ENTRY: each enabled where it may be given, its tooltip the
    name and how it is proven (else why not)."""
    question = entry[1] if entry is not None and not isinstance(entry[1], BlockedRow) else None
    offer = backend.name_offer(question) if question is not None else None
    claimed = backend.claimed_name(question) if question is not None else None
    reasons = {scope: name_refused(page, entry, scope) for scope in owner.name_actions}
    for scope, action in owner.name_actions.items():
        action.setEnabled(reasons[scope] is None)
        action.setToolTip(safe_tooltip(reasons[scope] or (tr(
            "Every address that proves to be the name passes until this sandbox stops; a resumed session asks once "
            "whether to release it again") if scope == "run" else EVERY_TIP(offer[0]) if scope == EVERY and offer
            else "")))
        if scope == EVERY:  # (shown only where it is offered: a menu entry greyed out on every other question is noise)
            action.setVisible(reasons[scope] is None or bool(question) and backend.every_address_offer(question))
        if scope == MIRRORS:
            mirrors = backend.mirrors_offer(question)
            action.setVisible(mirrors is not None)
            if mirrors is not None and reasons[scope] is None:
                action.setToolTip(safe_tooltip(tr("every package mirror until this sandbox stops: {sets}",
                                                  sets=printable(str(mirrors.get("sets") or "")))))
    first = next(iter(reasons.values()))
    possible = any(why is None for why in reasons.values())
    tip = tr("{name} at every address that proves to be it ({proof})", name=printable(offer[0]),
             proof=tr(NAME_PROOF_WORDS[offer[1]])) if offer else CLAIM_ONLY_TIP(claimed) if claimed else None
    set_enabled(owner.allow_name_button, possible, tip if possible else first)
    if possible:
        owner.allow_name_button.setToolTip(safe_tooltip(tip))


# One answer for a whole kind (approvals allow|deny ID --all-of-kind; user 2026-11-30): a young package version, a
# brand-new package or a push with warnings - the open questions of its kind now and the rest of the run, without a
# question, each one recorded. (action, decision, label).
KIND_ACTIONS = (("kind-allow", "allow", N_("Allow all of this kind in this run")),
                ("kind-deny", "deny", N_("Deny all of this kind in this run")))
KIND_OF_ACTION = {action: decision for action, decision, _ in KIND_ACTIONS}
# The third answer of a push's or a publishing write's kind: allow it for its host without asking (pushes@HOST for the
# run, and --decide pushes@HOST=allow into the project file: sandbox-ai approvals allow ID --all-of-kind --host --keep).
KIND_HOST_ACTION = "kind-host-allow"


def KIND_TIP():  # noqa: N802 - a text, translated when said
    return tr("Every question of this kind, now and for the rest of this run, without a question; each one is recorded. "
              "Ask again about everything new takes it back.")


def kind_refused(page, entry, decision):
    """Why ENTRY's whole kind cannot be answered with DECISION (allow, deny), or None: a question of a kind (a young
    package version, a new package, a push with warnings) that still waits - never a known malicious package, never
    one answered already; another host's as that host listed it; an allow not under a policy that approves once."""
    if entry is None:
        return tr("Select a question first.")
    question = entry[1]
    if isinstance(question, BlockedRow):
        return tr("Offered on a question only.")
    if ended(question):
        return ENDED_WHY()
    if not isinstance(question, backend.RemoteQuestion) and malicious_package(question):
        return tr("A known malicious package is always its own question.")
    if question.get("category") not in backend.KIND_CATEGORIES:
        return tr("Only a young package version, a new package or a push with warnings is answered by kind.")
    if not backend.answerable(question):
        return tr("Answered already: answer a question of its kind that is still open.")
    if page.key_of(entry) in page.answers:
        return tr("The answer is on its way.")
    if isinstance(question, backend.RemoteQuestion):
        choice = next((c for c in question.get("kind_choices") or [] if c["decision"] == decision), None)
        if choice is None:
            return tr("That host's sandbox-ai offers no answer for a whole kind: update it.")
        if not choice["enabled"]:
            return host_choice_why(choice)
    if decision == "allow":
        if page.max_scope == "once":
            return tr("The administrator's policy approves at most once: an allow for the whole run is not given.")
        return page.answer_rules(entry)["allow"]
    return page.answer_rules(entry)["deny"]


def host_choice_why(choice):
    """Why another host does not offer CHOICE (one of its question's "kind_choices"), in the app's language where its
    sandbox-ai's English sentence is known (its KIND_ONCE, KEEP_ONCE: the administrator's policy) - the German page
    said it in English (weekly review R2-C, B15); any other reason as it came."""
    why = str(choice.get("why") or "")
    if why.startswith("the administrator's policy approves at most once"):
        return tr("The administrator's policy approves at most once: an allow for the whole run is not given.")
    if why.startswith("the administrator's policy approves at most for the run"):
        return tr("The administrator's policy approves at most for the run: a decision for a host cannot be kept for "
                  "the project.")
    return printable_text(why) or tr("Not offered by that host.")


def kind_host_label(host=None):
    """The text of the host answer: with the HOST, or generally (a menu with no question chosen)."""
    return tr("Allow pushes to {host} without asking (this project)", host=printable(host)) if host else \
        tr("Allow pushes to this host without asking (this project)")


def kind_host_refused(page, entry):
    """Why ENTRY (a push or a publishing write with warnings that still waits) cannot be allowed for its host without
    asking, or None: as its kind (kind_refused), and a host a decision can name, and a policy that lets it be kept."""
    why = kind_refused(page, entry, "allow")
    if why:
        return why
    question = entry[1]
    host = page.sai.kind_host(question)
    if question.get("category") != "pushes" or not host:
        return tr("Only a push or a publishing write to a named host can be allowed for its host.")
    if isinstance(question, backend.RemoteQuestion):
        choice = next((c for c in question.get("kind_choices") or [] if c.get("host")), None)
        if choice is None:
            return tr("That host's sandbox-ai offers no answer for a host: update it.")
        if not choice["enabled"]:
            return host_choice_why(choice)
        return None
    if page.max_scope != "always":
        return tr("The administrator's policy approves at most for the run: a decision for a host cannot be kept for "
                  "the project.")
    return None


def kind_host_tip(host):
    return tr("Every push and publishing write to {host} and its sub-names, now and in every later start of this "
              "project, without a question; written into the project file as --decide pushes@{host}=allow. "
              "Blocking findings, logins and the network rules hold as before.", host=printable(host))


KIND_HOST_TEXT = N_("Allow pushes to this host without asking (this project)")


def kind_button(owner):
    """The All of this kind button of OWNER (the Approvals page): a menu of its two answers, each one click
    (OWNER.act(action))."""
    button = QPushButton(tr("All of this kind"))
    button.setAccessibleName(tr("All of this kind"))
    menu = QMenu(button)
    menu.setToolTipsVisible(True)
    owner.kind_actions = {}
    for action_name, _, label in KIND_ACTIONS:
        action = menu.addAction(tr(label))
        action.triggered.connect(lambda _=False, chosen=action_name: owner.act(chosen))
        owner.kind_actions[action_name] = action
    # (the host answer is in the menu only while the question chosen has a host: update_kind_button)
    owner.kind_host_action = QAction(tr(KIND_HOST_TEXT), menu)
    owner.kind_host_action.triggered.connect(lambda _=False: owner.act(KIND_HOST_ACTION))
    button.setMenu(menu)
    owner.kind_button = button
    return button


def update_kind_button(page, owner, entry):
    """OWNER's All of this kind button and its two answers for ENTRY (None: none or several rows chosen): each enabled
    where it may be given, else its tooltip says why."""
    reasons = {name: kind_refused(page, entry, decision) for name, decision, _ in KIND_ACTIONS}
    for name, action in owner.kind_actions.items():
        action.setEnabled(reasons[name] is None)
        action.setToolTip(safe_tooltip(reasons[name] or KIND_TIP()))
    # The host answer: in the menu while the question chosen is a push or a write to a host a decision can name.
    host = page.sai.kind_host(entry[1]) if entry is not None and not isinstance(entry[1], BlockedRow) and \
        entry[1].get("category") == "pushes" else None
    menu, action = owner.kind_button.menu(), owner.kind_host_action
    if host and action not in menu.actions():
        menu.addAction(action)
    elif not host and action in menu.actions():
        menu.removeAction(action)
    if host:
        why = kind_host_refused(page, entry)
        action.setText(kind_host_label(host))
        action.setEnabled(why is None)
        action.setToolTip(safe_tooltip(why or kind_host_tip(host)))
        reasons[KIND_HOST_ACTION] = why
    possible = any(why is None for why in reasons.values())
    set_enabled(owner.kind_button, possible, KIND_TIP() if possible else next(iter(reasons.values())))
    if possible:
        owner.kind_button.setToolTip(safe_tooltip(KIND_TIP()))


def ordinal(number):
    """NUMBER as an ordinal in the language shown: 4th (English), 4. (German, Polish, Finnish)."""
    from .i18n import language
    if language() != "en":
        return f"{number}."
    end = "th" if 10 <= number % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{end}"


# Release more (user 2026-11-28: "rechte maustaste auf die anfrage: alle ips zu namen freigeben, alle ips zu domain /
# subdomain freigeben, freigabe hinzufuegen"): a question's right-click menu releases every address of its NAME (the
# Allow the name button's scopes: one entry, not two), its DOMAIN and every name below it (one entry per level,
# approvals.domain_levels), or anything else through the Sessions page's Allow… dialog, prefilled.
RELEASE_SCOPES = (("once", N_("Once (this connection)")), ("run", N_("For this run")), ("always", N_("Always")))


def question_of(page, entry):
    """The question behind ENTRY: itself, or a Blocked row's question while the page lists it; else None."""
    if entry is None:
        return None
    if isinstance(entry[1], BlockedRow):
        ident = entry[1].get("question_id")
        return next((one for one in page.questions.values() if one[2] == entry[2] and one[0] == entry[0]
                     and not isinstance(one[1], BlockedRow) and one[1].get("id") == ident), None) if ident else None
    return entry


def release_group(owner, page, entry):
    """The group Release more of the right-click menu for ENTRY (a question, an answered one, a Blocked row): All
    addresses of NAME ▸ once, for this run, always (OWNER.act_name: what the Allow the name button does), The domain
    DOMAIN and every name below it ▸ for this run, always (each level the name has), Add a release… (OWNER.add_release:
    the Allow… dialog for its run, prefilled). Without a name (a bare address): the first two disabled, saying why."""
    question = question_of(page, entry)
    name = backend.claimed_name(question[1]) if question is not None else None
    entries = []
    if name is None:
        why = NO_NAME_WHY() if question is not None or entry is None or not isinstance(entry[1], BlockedRow) else \
            tr("Released from its question: this refusal names none that is still listed.")
        why = tr("Select a question first.") if entry is None else why
        entries += [(tr("All addresses of the name"), False, why, None),
                    (tr("The domain and every name below it"), False, why, None)]
    else:
        offer = backend.name_offer(question[1])
        tip = tr("{name} at every address that proves to be it ({proof})", name=printable(name),
                 proof=tr(NAME_PROOF_WORDS[offer[1]])) if offer else CLAIM_ONLY_TIP(name)
        entries.append(widgets.MenuGroup(tr("All addresses of {name}", name=printable(name)), [
            (tr(label), why is None, why, (lambda chosen=scope: owner.act_name(chosen, question)), tip)
            for scope, label in RELEASE_SCOPES for why in [name_refused(page, question, scope)]]))
        levels = page.sai.domain_levels(question[1])
        if not levels:
            entries.append((tr("The domain and every name below it"), False, tr(
                "No domain to release: {name} lies at or below a public suffix, where anyone can have a name.",
                name=printable(name)), None))
        for domain, shared in levels:
            tip = tr("Every name below {domain}, as its connection proves it (HTTPS, port 443); asked first.",
                     domain=printable(domain))
            if shared:
                tip += " " + tr("{domain} lies below {suffix}, a shared service where anyone can rent a name.",
                                domain=printable(domain), suffix=printable(shared))
            entries.append(widgets.MenuGroup(
                tr("The domain {domain} and every name below it", domain=printable(domain)), [
                    (tr(label), why is None, why,
                     (lambda chosen=scope, d=domain, risky=shared: page.release_domain(question, d, chosen, risky,
                                                                                       parent=owner)), tip)
                    for scope, label in RELEASE_SCOPES[1:] for why in [page.release_refused(question, scope)]]))
    address = question[1].get("address") if question is not None and question[1].get("kind") == "connect" else None
    if isinstance(address, str) and address and question[1].get("this_host") is not True:
        # Every port of the address (a port scan: the question covers the ports that wait now, not its next ones)
        entries.append(widgets.MenuGroup(tr("Every port of {address}", address=printable(address)), [
            (tr(label), why is None, why,
             (lambda chosen=scope: page.release_address(question, address, chosen, parent=owner)),
             tr("As --allow-net {address}: no port of it is asked about any more.", address=printable(address)))
            for scope, label in RELEASE_SCOPES[1:] for why in [page.release_refused(question, scope)]]))
    why = page.add_release_refused(entry)
    entries.append((tr("Add a release…"), why is None, why, lambda: page.add_release(entry, parent=owner), tr(
        "The Allow… dialog for this question's run, filled in with what it asks for: another port, a network, a port "
        "on this computer, DNS")))
    return widgets.MenuGroup(tr("Release more"), entries)


# The kinds sandbox-ai approves at most for the run (approvals.widest_answer): a push, a request, a tool call, a device.
RUN_AT_MOST = ("push", "http", "mcp", "tool", "device")
# Keys of the Approvals page and of its Questions window: (key, modifiers) -> action. None of them is a menu
# mnemonic in English or German (Alt+letters: &Datei, &Ansicht) or a key of the window's menus (Ctrl+Shift+B: Only
# icons); they are taken while the focus is in the open questions, before any shortcut of the window.
SHORTCUTS = {(Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier): "allow",
             (Qt.Key.Key_Enter, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.KeypadModifier): "allow",
             # Allow for this run and Allow always: Ctrl+Shift+Return, Ctrl+Shift+A.
             (Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier): "always",
             (Qt.Key.Key_Enter, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier
              | Qt.KeyboardModifier.KeypadModifier): "always",
             (Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier): "always-later",
             (Qt.Key.Key_D, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier): "deny",
             (Qt.Key.Key_K, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier): "block",
             # In the list of questions only (PLAIN_KEYS): Enter allows for this run, Delete denies.
             (Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier): "allow-run",
             (Qt.Key.Key_Enter, Qt.KeyboardModifier.KeypadModifier): "allow-run",
             (Qt.Key.Key_Delete, Qt.KeyboardModifier.NoModifier): "deny-key"}
PLAIN_KEYS = ("allow-run", "deny-key")  # taken only where the focus is in a list of questions
MODIFIERS = (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.AltModifier
             | Qt.KeyboardModifier.MetaModifier | Qt.KeyboardModifier.KeypadModifier)


# The kinds whose main (emphasised) answer is Allow for this run (user 2026-11-27,
# docs/reviews/released-holds-2026-11-27.md proposal 2): a page's tenth connection is not asked again. Everything else
# keeps Allow once the main one: a request, a tool call, a push or a device is allowed once where the human is unsure.
MAIN_RUN_KINDS = ("connect", "dns")


def main_scope(page, entry):
    """The scope of the main (primary, emphasised in its place) Allow button for the question ENTRY: "run" for a
    connection or a lookup that may be allowed for the run, else "once" - and "name" (Allow the name for this run) for
    a connection that offers its name from its run's second question for that name on (backend.name_first: one answer
    for every address that proves to be it; this address alone stays a button beside it)."""
    if entry is None or isinstance(entry[1], BlockedRow) or not hasattr(entry[1], "get") or \
            entry[1].get("kind") not in MAIN_RUN_KINDS:
        return "once"
    if backend.answerable(entry[1]) and backend.name_first(entry[1]) and name_refused(page, entry, "run") is None:
        return "name"
    if page.answer_rules(entry)["allow"] or page.scope_refused(entry, "run"):
        return "once"
    return "run"


def arrange_answers(owner, page, entry, before=None, main=None):
    """OWNER's Allow buttons for ENTRY: the main one (MAIN, default main_scope) primary - its emphasis changes with the
    kind, never its place: the order stays once, run, always (user 2026-11-28: the buttons changed places under the
    mouse when a question of another kind came); the tooltips of a lookup say what a name opens (scope_tips). BEFORE:
    the widget the Tab key comes from (the list). Never a default button: Enter answers nothing by itself
    (QuestionsWindow) - in the list it does what OWNER.main_scope, the button emphasised here, says."""
    scope_tips(owner, entry)
    buttons = {"once": owner.allow_button, "run": owner.allow_run_button, "always": owner.allow_always_button}
    if getattr(owner, "allow_name_button", None) is not None:
        buttons["name"] = owner.allow_name_button
    main = main_scope(page, entry) if main is None else main
    owner.main_scope = main
    for scope, button in buttons.items():
        role = "primary" if scope == main else None
        if button.property("role") != role:
            button.setProperty("role", role)
            button.style().unpolish(button)
            button.style().polish(button)
    if getattr(owner, "answers_chained", False):
        return
    owner.answers_chained = True
    chain = [before, *buttons.values(), owner.deny_button]
    chain = [widget for widget in chain if widget is not None]
    for first, second in zip(chain, chain[1:]):
        QWidget.setTabOrder(first, second)


def question_list_of(widget):
    """The list of questions WIDGET is (or is a part of: its viewport), else None."""
    from PySide6.QtWidgets import QAbstractItemView
    while widget is not None:
        if isinstance(widget, QAbstractItemView):
            return widget if widget.accessibleName() in (tr("Open questions"), tr("Questions")) else None
        widget = widget.parentWidget()
    return None


def arm_keys(watched, event):
    """A list of questions takes Enter and Delete (PLAIN_KEYS) only once the human chose it: a click into it, Tab,
    the questions' key or the app giving it the focus on purpose - never the focus a window gets when it opens or is
    activated (the Questions window opens by itself over a dialog: a stray Enter there allowed once). Called for
    every event the answer keys' filters see."""
    kind = event.type()
    if kind not in (QEvent.Type.FocusIn, QEvent.Type.MouseButtonPress):
        return
    found = question_list_of(watched)
    if found is None:
        return
    if kind == QEvent.Type.MouseButtonPress:
        found.setProperty("keysArmed", True)
    elif event.reason() in (Qt.FocusReason.ActiveWindowFocusReason, Qt.FocusReason.PopupFocusReason):
        found.setProperty("keysArmed", False)
    else:
        found.setProperty("keysArmed", True)


def plain_keys_armed(watched):
    """Enter and Delete may answer in WATCHED's list of questions (arm_keys)."""
    found = question_list_of(watched)
    return found is not None and bool(found.property("keysArmed"))


def in_question_list(widget):
    """WIDGET is a list of questions (the page's, the Questions window's) or a part of one (its viewport)."""
    from PySide6.QtWidgets import QAbstractItemView
    while widget is not None:
        if isinstance(widget, QAbstractItemView):
            return widget.accessibleName() in (tr("Open questions"), tr("Questions"))
        widget = widget.parentWidget()
    return False


def shortcut_of(event):
    """The action of the Approvals page a key EVENT stands for, or None."""
    try:
        modifiers = event.modifiers() & MODIFIERS
        return next((action for (key, wanted), action in SHORTCUTS.items()
                     if event.key() == key and modifiers == wanted), None)
    except (AttributeError, TypeError):
        return None


def local_widest(policy, record, question, remembers=False):
    """The widest answer an allow of a question of this machine keeps, as sandbox-ai's approvals.widest_answer says
    it: the administrator's POLICY, the run's security mode (its run.json RECORD) and the kind's own cap. None: no
    allow at all - a name stays pinned for the run once allowed, so where only "once" is allowed sandbox-ai refuses
    to allow it (approvals.DNS_ONCE). REMEMBERS: the question is a push whose "Allow always" remembers its repository
    and warnings for the project (approvals.push_question): no cap of the kind then."""
    caps = [policy if policy in backend.SCOPES else "always"]
    mode = record.get("mode") if isinstance(record, dict) and isinstance(record.get("mode"), dict) else {}
    if mode.get("approval_scope") in backend.SCOPES:
        caps.append(mode["approval_scope"])
    if isinstance(question, dict) and question.get("kind") in RUN_AT_MOST and not remembers:
        caps.append("run")
    if isinstance(question, dict) and malicious_package(question):
        caps.append("once")  # a known malicious package version: this one download (approvals.widest_answer)
    if isinstance(question, dict) and question.get("this_host") is True:
        caps.append("run")  # the host computer itself: never kept for the project (approvals.widest_answer)
    if isinstance(question, dict) and question.get("kind") == "name" and question.get("once_connection") is True:
        caps.append("once")  # a name on a connection allowed once: that connection alone (approvals.widest_answer)
    widest = min(caps, key=backend.SCOPES.index)
    if isinstance(question, dict) and question.get("kind") == "dns" and widest == "once":
        return None
    return widest


def remote_browser(entry):
    """True for a question of another host to open a page: the page is opened here, where the human is."""
    return entry is not None and entry[2] != LOCAL and entry[1].get("kind") == "browser"



def remembered_text(entry, kind):
    """What the list of remembered answers shows for ENTRY: as it is, except a push's warning allowed always
    (push:RULE@REPOSITORY, kind "push-warning"), which is said in words - "pushes to REPOSITORY with the warning
    RULE"; the entry itself (what Forget takes) stays the row's key."""
    found = re.fullmatch(r"push:([^@\s]+)@(\S+)", entry) if kind == "push-warning" and isinstance(entry, str) else None
    egress = re.fullmatch(r"egress:([^:\s]+):(\S+)", entry) if kind == "mcp-egress" and isinstance(entry, str) else None
    if egress is not None:  # (egress:SERVER:NAME-or-ADDRESS:PORT: what Allow always keeps for a server's destination)
        return tr("MCP server {server} to {destination}", server=printable(egress[1]), destination=printable(egress[2]))
    if found is None:
        return printable(entry)
    return tr("pushes to {repository} with the warning {rule}", repository=printable(found[2]), rule=printable(found[1]))


def remembered_kind(kind):
    """The kind of a remembered answer (backend.remembered_rows) in words."""
    return {"host": tr("allowed: host name"), "tcp": tr("allowed: address and port"),
            "mcp-request": tr("allowed: an MCP server's request"),
            "mcp-egress": tr("allowed: an MCP server's destination"),
            "privacy-warning": tr("allowed: a privacy warning to one host"),
            "push-warning": tr("allowed: a push to one repository with this warning"),
            "domain": tr("allowed: a domain and every name below it (project file)"),
            "blocked-host": tr("blocked: host name"), "blocked-tcp": tr("blocked: address and port")
            }.get(kind, printable(kind))


def asker(name, record):
    """Which sandbox asks: its run NAME, workspace (~ for HOME) and session, from its run.json RECORD."""
    record = record if isinstance(record, dict) else {}
    session = record.get("session")
    # Made once per run (every open question's row and label asks again at each poll, every second: HOME was looked up
    # for each); what it is made of is the key - HOME and the language too, so a change of either shows at once.
    return _asker(str(name), str(record.get("workspace") or ""), str(session) if session else "",
                  os.environ.get("HOME"), i18n_language())


@functools.lru_cache(maxsize=1024)
def _asker(name, workspace, session, _home_variable, _language):
    home = str(Path.home())
    if workspace == home or workspace.startswith(home + os.sep):
        workspace = "~" + workspace[len(home):]
    details = [printable(workspace)] if workspace else []
    if session:
        details.append(tr("session {name}", name=printable(session)))
    return f"{printable(name)} ({', '.join(details)})" if details else printable(name)

def context_text(context):
    """(explanation, log lines) of a question (SandboxAI.question_context): the explanation in plain words,
    the run's log entries apart - quoted, as they are in the log (escaped), never as text of the app."""
    lines = []
    if context.get("kind") == "dns":
        lines.append(tr("The agent wants to look up {name}. Nothing is looked up before you answer: the name itself "
                        "can carry data out. Allowing resolves it and opens only its public addresses.",
                        name=printable(context.get("name", ""))))
    elif context.get("kind") == "connect":
        lines.append(tr("Address {address}, port {port}, protocol {protocol}.", address=printable(context.get("address")),
                        port=printable(context.get("port")), protocol=printable(context.get("protocol") or "tcp")))
        if context.get("host"):
            lines.append(tr("The agent calls it {host}: not verified, the address is what is opened.",
                            host=printable(context["host"])))
    recent = context.get("recent") or []
    if not recent and context.get("log"):
        lines.append(tr("No earlier connections of this run to it in its log."))
    log = ["> " + "  ".join(printable(row[i]) for i in (0, 1, 4) if row[i]) for row in recent]
    return "\n".join(lines), log


class ArgumentsBox(QWidget):
    """A tool call's arguments in full, as the call will send them (backend.question_details): a button that opens and
    closes them, the text read-only, monospace and scrollable. It opens by itself where the question's line shows them
    shortened: what is allowed is seen whole before Allow."""

    def __init__(self, height=220):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.toggle = widgets.disclosure(QToolButton())  # (an arrow and text: never a button stuck pressed)
        self.toggle.setAccessibleName(tr("The call's arguments in full"))
        self.toggle.toggled.connect(self.opened)
        self.note = plain_label(role="secondary")
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setFont(MONO)
        self.text.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.text.setMaximumHeight(height)
        self.text.setAccessibleName(tr("The call's arguments in full"))
        layout.addWidget(self.toggle, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.note)
        layout.addWidget(self.text)
        self.shown_text = None
        self.needed = False  # the question's line shows them shortened (opened by itself: needs_details)
        self.what = "arguments"  # "arguments" (a tool call's JSON), "diff" (a bridge's write), "content" (a bridge's)
        self.opened(False)
        self.hide()

    def show_for(self, question):
        """The details of QUESTION (None: nothing chosen)."""
        text, whole = backend.question_details(question) if question is not None else ("", True)
        if not text:
            self.shown_text = None
            self.needed = False
            self.hide()
            return
        self.needed = not whole  # (shortened in the question's line: what is allowed must be seen whole)
        # A session bridge's question carries what the call moves (a write: its diff), as it is: neither JSON nor
        # redacted - the human sees the token a hostile agent would write or send.
        bridge = question.get("kind") == "bridge"
        self.what = ("diff" if question.get("write") else "content") if bridge else "arguments"
        if text != self.shown_text:  # another question (the same one again keeps what you opened or closed)
            self.shown_text = text
            self.text.setPlainText(text)
            self.toggle.setChecked(not whole)
        self.opened(self.toggle.isChecked())
        note = {"arguments": tr("As the call will send them (pretty-printed JSON; credentials redacted)."),
                "diff": tr("The write's diff in full, as it will be written (nothing redacted)."),
                "content": tr("What the call moves across the bridge, in full (nothing redacted).")}[self.what]
        self.note.setText(note + ("" if whole else " " + tr("The question's line shows them shortened.")))
        self.show()

    def opened(self, on):
        if self.what == "diff":
            self.toggle.setText(tr("Hide the diff") if on else tr("Show the diff in full"))
        elif self.what == "content":
            self.toggle.setText(tr("Hide it") if on else tr("Show it in full"))
        else:
            self.toggle.setText(tr("Hide the arguments") if on else tr("Show the arguments in full"))
        self.note.setVisible(on)
        self.text.setVisible(on)


def answers_of(owner):
    """OWNER's answer buttons (those it has of: Allow once, for this run, always, the name, Deny for this run, once,
    Block always, Ask again)."""
    names = ("allow_button", "allow_run_button", "allow_always_button", "allow_name_button", "kind_button",
             "deny_button", "deny_once_button", "block_button", "ask_again_button")
    return [getattr(owner, name) for name in names if getattr(owner, name, None) is not None]


class SteadyColumn(QVBoxLayout):
    """The column of a box with steady parts (steady_list, steady_room: as high as their share, never asking for more):
    the height it asks for at a width is never less than the least it needs there. Qt counts a part that ignores its
    size hint as nothing in the height it would like and with its least height in the least one - a narrow window, the
    answers wrapped into three rows, and the box liked 341 px where it needs 536: the tabs around it gave it what it
    liked, and the line under the list stood on the list, the third row of the answers under the fourth."""

    asking = False

    def heightForWidth(self, width):  # noqa: N802 - Qt's name
        liked = super().heightForWidth(width)
        if self.asking:  # (Qt's minimumHeightForWidth asks for heightForWidth itself: this one, again)
            return liked
        self.asking = True
        try:
            return max(liked, super().minimumHeightForWidth(width))
        finally:
            self.asking = False


def steady_room(widget):
    """WIDGET in a room of its own below the answers: it scrolls when what it shows is higher than the room, and
    what it shows never asks the page for more - the room's height is its share of the page (steady_list)."""
    room = QScrollArea()
    room.setObjectName("steadyRoom")
    room.setFrameShape(QFrame.Shape.NoFrame)
    room.setWidgetResizable(True)
    room.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    room.setWidget(widget)
    for part in (room, room.viewport(), widget):
        part.setAutoFillBackground(False)
    room.viewport().setStyleSheet("background: transparent")
    policy = room.sizePolicy()
    policy.setVerticalPolicy(QSizePolicy.Policy.Ignored)
    room.setSizePolicy(policy)
    room.setMinimumHeight(room.fontMetrics().height() * 5)  # (the note, Details, a line of them at the least)
    return room


def steady_list(view):
    """VIEW (the list of questions) as high as its share of the page, whatever is shown below it (steady_room)."""
    policy = view.sizePolicy()
    policy.setVerticalPolicy(QSizePolicy.Policy.Ignored)
    view.setSizePolicy(policy)
    view.setMinimumHeight(max(view.minimumSizeHint().height(), view.fontMetrics().height() * 8))


class QuestionsWindow(QDialog):
    """The open questions while another dialog is open. A modal dialog (the wizard, Settings, the gallery) blocks the
    main window, and with it the Approvals page, while a question is refused without an answer after a while. This
    window is application-modal itself, so it is above that dialog and gets the input; it answers through the
    Approvals page (the same path, the same checks, the same buttons and keys: Ctrl+Return, Ctrl+Shift+Return,
    Ctrl+Shift+A, Ctrl+Shift+D, Ctrl+Shift+K)."""

    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.setWindowTitle(tr("Questions from the running sandboxes"))
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        widgets.emergency_shortcut(self)  # (it blocks the window's Ctrl+Shift+X)
        layout = QVBoxLayout(self)
        layout.addWidget(plain_label(tr("A sandbox asks while a dialog is open. Answer here, or close this window "
                                        "and answer on the Approvals page.")))
        self.table = table([tr("Sandbox"), tr("Question")], stretch=1)
        from .tables import keep
        keep(self.table, "dialog-questions")
        self.table.itemSelectionChanged.connect(self.update_buttons)
        layout.addWidget(self.table, 1)
        self.arguments = ArgumentsBox(height=160)  # a tool call's arguments in full, seen here before Allow too
        layout.addWidget(self.arguments)
        row = QHBoxLayout()
        self.table.setAccessibleName(tr("Open questions"))
        # Allow once, Allow for this run, Allow always; Enter in the list does what the first of them says.
        allow_buttons(self, {"once": tr("Ctrl+Enter"), "run": tr("Ctrl+Shift+Enter"), "always": tr("Ctrl+Shift+A")})
        self.deny_button = QPushButton(tr("Deny for this run"))
        self.deny_button.setAccessibleName(tr("Deny for this run"))
        self.deny_button.setToolTip(tr("Refused; not asked again in this run (Ctrl+Shift+D)"))
        self.deny_button.clicked.connect(lambda: self.answer("deny"))
        self.block_button = QPushButton(tr("Block always"))
        self.block_button.setAccessibleName(tr("Block always"))
        self.block_button.setProperty("role", "danger")
        self.block_button.setToolTip(tr("Refused now and at every later start of this project, without a question "
                                        "(Ctrl+Shift+K)"))
        self.block_button.clicked.connect(lambda: self.answer("block"))
        name_button(self)
        close = QPushButton(tr("Close"))
        close.clicked.connect(self.reject)
        # No answer is this dialog's default: an Enter the list does not take (it opened by itself, over a dialog the
        # human was typing in) closes it at most - QDialog makes its first auto-default button the default.
        for button in (self.allow_button, self.allow_run_button, self.allow_always_button, self.deny_button,
                       self.block_button, self.allow_name_button):
            button.setAutoDefault(False)
            button.setDefault(False)
        close.setDefault(True)
        # (a row that wraps when the window is narrow: seven buttons, longer in German)
        row.addWidget(flow(self.allow_button, self.allow_run_button, self.allow_always_button, self.allow_name_button,
                           self.deny_button, self.block_button), 1)
        row.addWidget(close, 0, Qt.AlignmentFlag.AlignBottom)
        layout.addLayout(row)
        order = (self.table, self.allow_button, self.allow_run_button, self.allow_always_button,
                 self.allow_name_button, self.deny_button, self.block_button, close)
        for first, second in zip(order, order[1:]):
            QWidget.setTabOrder(first, second)
        # (Release more stands where the Allow the name button's entry stood: its first entry is that button's)
        widgets.list_menu(self.table, lambda: [self.allow_button, self.allow_run_button, self.allow_always_button,
                                               release_group(self, self.page, self.current()), self.deny_button,
                                               None, self.block_button])
        PressClock(self, answers_of(self))
        guard_menu(self, self.table)
        # Its place and size as the human left them, while the app runs and at the next start (the window's State):
        # hidden when no question is left and shown at the next one, it comes back there - never placed anew.
        if not self.restore_place():
            self.resize(720, 300)

    def restore_place(self):
        kept = self.page.questions_place()
        return kept is not None and self.restoreGeometry(kept)

    def showEvent(self, event):  # noqa: N802
        self.restore_place()
        super().showEvent(event)

    def hideEvent(self, event):  # noqa: N802
        self.page.keep_questions_place(self.saveGeometry())
        super().hideEvent(event)

    def show_questions(self):
        page = self.page
        keys = page.open_keys()
        fill(self.table, [[page.labels.get(key, printable(key[1])), describe(page.questions[key][1])] for key in keys],
             keys=keys)
        if not selected_rows(self.table) and len(keys) == 1:
            self.table.selectRow(0)
        self.update_buttons()

    def current(self):
        rows = selected_rows(self.table)
        return self.page.questions.get(row_key(self.table, rows[0])) if rows else None

    def update_buttons(self):
        entry = self.current()
        rules = self.page.answer_rules(entry)
        self.arguments.show_for(entry[1] if entry else None)
        self.allow_button.setText(tr("Open here and allow") if remote_browser(entry) else tr("Allow once"))
        for button, scope in ((self.allow_button, "once"), (self.allow_run_button, "run"),
                              (self.allow_always_button, "always")):
            why = rules["allow"] or (self.page.scope_refused(entry, scope) if entry is not None else None)
            set_enabled(button, why is None, why)
        set_enabled(self.deny_button, rules["deny"] is None, rules["deny"])
        set_enabled(self.block_button, rules["block"] is None, rules["block"])
        update_name_button(self.page, self, entry)
        arrange_answers(self, self.page, entry, self.table)
        answers_for(self, self.page.key_of(entry) if entry is not None else None)

    def act_name(self, scope, entry=None):
        """Allow the name (its menu, the right-click menu's All addresses of NAME): the question highlighted (ENTRY),
        its NAME allowed with SCOPE."""
        entry = entry or self.current()
        if entry is not None and not fresh_click(self) and name_refused(self.page, entry, scope) is None:
            self.page.release_name(entry, scope, parent=self)

    def shortcut(self, action):
        # Enter in the list does what the main (emphasised) button says (Allow for this run on a connection or a
        # lookup, else Allow once or Open here and allow): Enter once allowed for the whole run here while the
        # button beside it said "once" - with the confirmation's default Allow, Enter twice allowed for the run.
        if action == "allow-run" and getattr(self, "main_scope", "once") == "name":
            self.act_name("run")  # (the main answer: Allow the name for this run - its button opens a menu)
            return
        main = self.allow_run_button if getattr(self, "main_scope", "once") == "run" else self.allow_button
        button = {"allow": self.allow_button, "allow-run": main, "always": self.allow_run_button,
                  "always-later": self.allow_always_button, "deny": self.deny_button, "deny-key": self.deny_button,
                  "block": self.block_button}[action]
        if button.isEnabled():
            button.click()

    def act(self, action):
        """An Allow button: the question highlighted allowed with its scope (once, for the run, always)."""
        entry = self.current()
        if entry is None or fresh_click(self):
            return
        scope = SCOPE_OF[action]
        self.page.answer("allow", scope, entry=entry, parent=self,
                         open_here=scope == "once" and remote_browser(entry))

    def answer(self, decision):
        entry = self.current()
        if entry is None or fresh_click(self):
            return
        if decision == "block":
            self.page.answer("deny", "always", entry=entry, parent=self)
            return
        self.page.answer(decision, "once" if decision == "allow" else "run", entry=entry, parent=self,
                         open_here=decision == "allow" and remote_browser(entry))

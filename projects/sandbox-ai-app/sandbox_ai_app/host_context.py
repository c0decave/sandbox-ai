"""What is known about a question of a sandbox on ANOTHER host, for the Approvals page's details: the same as for a
question of this machine (SandboxAI.question_context), read from that host - its fields as that host listed them, and
what its run did with that address or name before, from the run's connection log there (`sandbox-ai activity RUN
--kind=network --json`, over SSH). Nothing is resolved or fetched here either."""
from . import backend

TAIL = 2000  # the run's last connection records read for it


def address_of(destination):
    """The address of DESTINATION ("192.0.2.7:8443", "[2001:db8::1]:443") without its port."""
    return str(destination or "").rpartition(":")[0].strip("[]")


def question_context(sai, host, question, recent=5):
    """{"kind", ...} as SandboxAI.question_context gives it, for QUESTION (a backend.RemoteQuestion) of HOST. Call it
    in a thread. A host that does not answer: the question's own fields, no "recent" and no "log" (not read is not
    "none")."""
    kind = question.get("kind")
    context = {"kind": kind}
    if kind == "dns":
        if not question.get("name"):
            return {}  # (an older host's sentence that names it in no way read here: its line says it as it came)
        context["name"] = str(question["name"])
        wanted = {context["name"]}
    elif kind == "connect":
        destination = str(question.get("destination") or "")
        context.update(address=address_of(destination), port=question.get("port"), protocol=question.get("protocol"),
                       host=question.get("claimed"))
        wanted = {destination} | ({str(question["claimed"])} if question.get("claimed") else set())
    else:
        return context
    wanted.discard("")
    try:
        records = sai.host_connections(host, [str(question.get("run") or "")], tail=TAIL)
    except ValueError:
        return context
    matching = [r for r in records if wanted & {str(r.get("destination", "")), str(r.get("host", "")),
                                                backend.url_host(r.get("url"))}]
    context["recent"] = [backend.summary(r) for r in matching[-recent:]]
    context["log"] = host
    return context


def answered(questions):
    """[(run, {}, question)] of the answered ones of QUESTIONS (a host's, every state): what the history table lists."""
    return [(q.get("run", ""), {}, q) for q in questions if isinstance(q.get("result"), dict)]

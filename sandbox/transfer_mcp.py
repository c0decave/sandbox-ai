#!/usr/bin/env python3
"""A session's own MCP servers - the ones its trusted project file defines ("mcp_servers") and its start names with
--mcp - and the project's own ruleset go along with a copy, move, export or duplicate of the session (user 2026-12-28:
"session move" refused with "the project defines its own MCP servers (fetch, search) ... register the servers there"
and "the project's own ruleset ... holds only on this machine" - "DAS ist doch KEIN Grund ... wieder eine
Sackgasse").

The copy starts elsewhere with --no-config (exactly this configuration; the other machine's project file is not read),
so each such server is registered there as a server of that user's (`mcp import`, checked there as `mcp add` checks
one):

  - under its own name when that machine has none of that name, or one defined the same (then nothing is written);
  - under NAME-PROJECT (NAME-PROJECT-2 ...) when it has another server of that name - never replaced: the copy's
    --mcp and --mcp-* options name it so;
  - its folders where the session's --map puts them (a folder not mapped: the same path there; a folder default -
    the exchange folder, the start's workspace - as it is);
  - an image server's image pulled there by its digest;
  - the secrets it needs offered as a start's own (sent from where they are kept, or typed there) - never copied
    unasked.

Who does it: a copy or move from this machine registers them on the host itself, over SSH, before the check there
(carry: config-only and with its state; a check alone plans them and leaves them out of its dry run). An archive - a
session export, a relayed copy, a duplicate - carries their export documents and the project's ruleset in its start
plan ("along", archive version ARCHIVE_VERSION: an older sandbox-ai refuses it and its update is offered), and the
import registers them where it keeps the session (arrive). Standard library only."""
import json
import os
import re

ARCHIVE_VERSION = 4   # the manifest's version of an archive whose start plan carries servers or a ruleset ("along")
SECONDS = 120
IMPORT_SECONDS = 900  # an image server's image is pulled there
NAMED = ("--mcp-limits", "--mcp-mount", "--mcp-env", "--mcp-service")  # NAME:... - a server's options of one start
RENAMES = 20


def mcp(s):
    """mcp.py, with the launcher of S."""
    loaded = s.session_state().module("mcp")
    if getattr(loaded, "_launcher_source", "absent") is None and getattr(loaded, "_launcher", None) is None:
        loaded._launcher_source = s.launcher
    return loaded


def mcp_copy(s):
    return mcp(s).copy_module()


def printable(s, text):
    return s.launcher().printable(str(text))


# --- what goes along -------------------------------------------------------------------------------------------------

def of_session(s, key):
    """{"documents": {name: export document}, "rules": the project's ruleset or None, "project": its label,
    "problems": [what cannot go along]} of session KEY: the servers its start names (--mcp) that the other machine
    may lack, each as `mcp export` writes one - the ones its trusted project file defines (export_definition) and the
    ones of your mcp.json (export; marked "along": "own": registered there only where it has none of that name - a
    server of its own of that name is the one its starts there run)."""
    data = s.load(key)
    a, document = s.effective(data)
    document = document if isinstance(document, dict) else {}
    found = {"documents": {}, "rules": None, "project": label(data, document), "problems": []}
    if isinstance(document.get("rules"), dict) and document["rules"]:
        found["rules"] = document["rules"]
    servers = document.get("mcp_servers") if isinstance(document.get("mcp_servers"), dict) else {}
    mc = mcp_copy(s)
    try:
        mine = mc.m.read_config()[1]
    except (OSError, ValueError):
        mine = {}
    for name in dict.fromkeys(getattr(a, "mcp", None) or []):
        try:
            if name in servers:
                found["documents"][name] = mc.export_definition(name, servers[name])
            elif name in mine and not str(name).startswith("team-"):
                found["documents"][name] = {**mc.export(name), "along": "own"}
        except ValueError as exc:
            if name in servers:
                found["problems"].append(f"the project's MCP server {printable(s, name)} cannot go along: "
                                         f"{printable(s, exc)}")
    return found


def label(data, document):
    """The project's word for a server's own name there (NAME-PROJECT): the project file's "name", else its folder's."""
    text = document.get("name") if isinstance(document, dict) and isinstance(document.get("name"), str) else None
    text = text or os.path.basename(os.path.normpath(str(data.get("workspace") or data.get("cwd") or "")))
    return re.sub(r"[^A-Za-z0-9_-]+", "-", text).strip("-_")[:24] or "project"


def notes(along):
    """What `session plan --json` says goes along (its "along"): one line each."""
    lines = []
    project = [name for name, doc in along["documents"].items() if doc.get("along") != "own"]
    own = [name for name, doc in along["documents"].items() if doc.get("along") == "own"]
    if project:
        lines.append("the project's MCP servers " + ", ".join(project) + ": registered there (under another name "
                     "when that host has another server of the name)")
    if own:
        lines.append("your MCP servers " + ", ".join(own) + ": registered there when that host has none of the name")
    if along["rules"]:
        lines.append("the project's ruleset: kept there, given as --rules")
    return lines


def candidates(name, project):
    """NAME, then NAME-PROJECT, NAME-PROJECT-2 ... (at most 32 characters each, as a server's name may have)."""
    yield name
    project = project[:12]  # (the project's word always fits: a name of 32 characters gives room for it)
    base = f"{name[:31 - len(project)].rstrip('-_')}-{project}"
    yield base
    for number in range(2, RENAMES):
        suffix = f"-{number}"
        yield base[:32 - len(suffix)].rstrip("-_") + suffix


def renamed(options, renames, dropped=()):
    """OPTIONS with --mcp NAME and the --mcp-* options of NAME (NAME:...) naming RENAMES[NAME]; those of DROPPED left
    out (a check that leaves the servers out of its dry run)."""
    result, index = [], 0
    options = [str(value) for value in options]
    while index < len(options):
        token = options[index]
        flag, equals, value = token.partition("=")
        if flag != "--mcp" and flag not in NAMED:
            result.append(token)
            index += 1
            continue
        if not equals:
            value = options[index + 1] if index + 1 < len(options) else ""
            index += 1
        index += 1
        server, colon, rest = (value, "", "") if flag == "--mcp" else value.partition(":")
        if server in dropped:
            continue
        result += [flag, renames.get(server, server) + colon + rest]
    return result


def path_choices(s, document, mapped):
    """{folder of the source: folder there} of every folder DOCUMENT's server names (`mcp import --path`): where
    MAPPED(path) puts it (the same path when no --map moves it); a folder default (the exchange folder, a folder of
    its own) is left to the import, which gives it its default there; the start's workspace stays the workspace."""
    mc = mcp_copy(s)
    chosen = {}
    for path in mc.described(document["kind"], document["definition"])[1]:
        value = path["path"]
        if value == mc.m.WORKSPACE_HOST or value.startswith("~"):
            chosen[value] = value
        elif not mc.default_folder(value) and os.path.isabs(value):
            chosen[value] = mapped(value)
    return chosen


# --- the machine they go to: a host (over SSH), or this one (the import of an archive) --------------------------------

class Remote:
    """HOST's servers through RUN (hosts.run's form): `mcp import -` and `mcp export NAME --json` there."""

    def __init__(self, s, host, run, again="copy it again"):
        self.s, self.host, self.run, self.again = s, host, run, again
        self.there = printable(s, host)

    def plan(self, document, name, paths, dry_run=True):
        mc = mcp_copy(self.s)
        args = ["mcp", "import", "-", "--json", f"--as={name}", *[f"--path={old}={new}" for old, new in paths.items()],
                "--pull-image", *(["--dry-run"] if dry_run else [])]
        for again in (True, False):
            status, out, err = self.run(self.host, args, input=json.dumps(document),
                                        timeout=SECONDS if dry_run else IMPORT_SECONDS)
            hosts = self.s.hosts()
            if not (again and status != 0 and hosts.too_old_there(self.host, status, out, err) and
                    hosts.update_offered(self.host, f"{self.there}: its sandbox-ai is too old to take the project's "
                                         "MCP servers (sandbox-ai mcp import)", again=self.again)):
                break
        try:
            plan = mc.received_plan(json.loads(out))
        except (TypeError, ValueError, RecursionError):
            plan = None
        if plan is None:
            said = " ".join(((err or out or "").strip().splitlines() or [f"exit status {status}"])[-2:])
            raise ValueError(f"{self.there}: sandbox-ai mcp import: {printable(self.s, said)[:600]}")
        return plan, status

    def definition_of(self, name):
        status, out, _ = self.run(self.host, ["mcp", "export", name, "--json"], timeout=SECONDS)
        try:
            return json.loads(out).get("definition") if status == 0 else None
        except (TypeError, ValueError, RecursionError, AttributeError):
            return None


class Local:
    """This machine's servers (mcp.json), for the import of an archive."""

    def __init__(self, s, out=print):
        self.s, self.out, self.there = s, out, "this machine"

    def plan(self, document, name, paths, dry_run=True):
        mc = mcp_copy(self.s)
        document = mc.read_document(json.dumps(document))  # (another machine's data: its shape checked)
        plan = mc.plan_import(document, as_name=name, paths=paths, pull_image=True, here=self.there)
        if dry_run or plan["problems"]:
            return plan, 1 if plan["problems"] else 0
        plan["definition"] = mc.apply_import(plan, self.out)
        plan["written"] = True
        return plan, 0

    def definition_of(self, name):
        m = mcp(self.s)
        try:
            document = m.read_config()[1]
            return m.validated({name: document[name]}, m.config_file())[name] if name in document else None
        except (OSError, ValueError):
            return None


def same(s, one, other):
    received = mcp_copy(s).received
    return isinstance(one, dict) and isinstance(other, dict) and \
        json.dumps(received(one), sort_keys=True) == json.dumps(received(other), sort_keys=True)


def settle(s, target, documents, mapped, project, secrets=None, register=True, image=None, made=None):
    """Each server of DOCUMENTS ({name: export document}) on TARGET (Remote, Local): its name there chosen (its
    own, one defined the same, else NAME-PROJECT ...), its plan checked there, the secrets it lacks brought
    (SECRETS([names], server) -> True when they are kept there now), then imported (REGISTER; else only planned);
    an image that could not be pulled there is sent (IMAGE(document) -> True: it is there now) and imported again.
    {"renames": {name: name there}, "registered": [...], "same": [...]}. ValueError: what stops one, with its fix.
    MADE: a list that gets (name, definition) of each one written, as it is written (withdraw takes them back)."""
    result = {"renames": {}, "registered": [], "same": [], "theirs": [], "left": []}
    for name, document in documents.items():
        paths = path_choices(s, document, mapped)
        chosen = plan = None
        identical = theirs = False
        for candidate in candidates(name, project):
            plan, _ = target.plan(document, candidate, paths)
            if not any(p.get("kind") == "name" for p in plan["problems"]):
                chosen = candidate
                break
            if plan.get("definition") is not None and same(s, target.definition_of(candidate), plan["definition"]):
                chosen, identical = candidate, True
                break
            if document.get("along") == "own" and plan.get("exists"):
                # (a server of yours: one of that name there is that user's own - only where there is one: a name that
                # would share another server's login there is renamed, review 0.2.92 mcp r2)
                chosen, theirs = candidate, True
                break
        if chosen is None:
            raise ValueError(f"the project's MCP server {name}: {target.there} has servers of every name tried "
                             f"({name}, {name}-{project} ...): sandbox-ai mcp list there")
        problems = [p for p in plan["problems"] if p.get("kind") != "name"] if not theirs else []
        missing = list((plan.get("secrets") or {}).get("missing") or [])
        if not theirs and missing and any(p.get("kind") == "secret" for p in problems) and secrets and secrets(missing, chosen):
            plan, _ = target.plan(document, chosen, paths)
            problems = [p for p in plan["problems"] if p.get("kind") != "name"]
        if problems and document.get("along") == "own":
            # (a server of yours that cannot be registered as it is - a catalog that pins another image there ...:
            # left to the start's own plan there, which offers what adds it, as before)
            result["left"].append(f"{name}: {problems[0]['text']}")
            continue
        if problems:
            raise ValueError("\n".join(f"the project's MCP server {name} on {target.there}: {p['text']}"
                                       + (f" ({p['fix']})" if p.get("fix") else "") for p in problems))
        result["renames"][name] = chosen
        shown = chosen if chosen == name else f"{chosen} ({name})"
        if theirs:
            result["theirs"].append(name)
            continue
        if identical:
            result["same"].append(shown)
        elif register:
            try:
                done, status = target.plan(document, chosen, paths, dry_run=False)
                refused = None if status == 0 and not done["problems"] else ValueError(status)
            except ValueError as exc:  # (an import that ended without its plan: a pull that failed there)
                done, status, refused = None, 1, exc
            if refused is not None and document.get("kind") == "image" and image and image(document):
                done, status = target.plan(document, chosen, paths, dry_run=False)
            elif done is None:
                raise refused
            if status != 0 or done["problems"]:
                raise ValueError("\n".join([f"the project's MCP server {name} was not registered on {target.there}"
                                            + (f" (exit status {status})" if status else "") + ":"]
                                           + [f"  {p['text']}" for p in done["problems"]]
                                           + [f"  {line}" for line in (done.get("said") or [])[-4:]]))
            result["registered"].append(shown)
            if made is not None and isinstance(done.get("definition"), dict):
                made.append((chosen, done["definition"]))
    return result


def withdraw(s, made):
    """The servers an import wrote into this machine's mcp.json (MADE: settle's) taken out again - the import kept no
    session that uses them (copy/move review round 3, R3-8). Only a definition that is still the one written: one
    changed or written again since (another import, the human) stays. Never raises."""
    import contextlib
    import tempfile
    m = mcp(s)
    with contextlib.suppress(Exception):  # noqa: BLE001 - the import's own failure is what is said
        with m.config_lock():
            path, document = m.read_config()
            gone = [name for name, definition in made
                    if json.dumps(document.get(name), sort_keys=True) == json.dumps(definition, sort_keys=True)]
            if not gone:
                return
            for name in gone:
                document.pop(name, None)
            fd, temporary = tempfile.mkstemp(prefix=".mcp-", dir=path.parent)
            try:
                with os.fdopen(fd, "w") as stream:
                    json.dump(document, stream, indent=2)
                os.replace(temporary, path)
            except BaseException:
                with contextlib.suppress(OSError):
                    os.unlink(temporary)
                raise


# --- a copy or move from this machine: registered on the host itself --------------------------------------------------

class Along:
    """What carry() did: OPTIONS(options) is a start's options as that host runs them."""

    def __init__(self, renames=None, dropped=()):
        self.renames, self.dropped = dict(renames or {}), tuple(dropped)

    def options(self, options):
        return renamed(options, self.renames, self.dropped) if self.renames or self.dropped else list(options)


def carry(s, key, host, maps, run, out, command, move=False, fix=False, check=False, source=None, documents=None,
          project=None, quiet=False):
    """The project's MCP servers of session KEY (or DOCUMENTS of PROJECT, a relay's) registered on HOST before its
    check there - or, a CHECK alone, planned there and left out of its dry run (said). Along, or None when one cannot
    go (said by OUT, with what brings it; a move stops nothing). SOURCE: the host that keeps the secrets (a relay)."""
    if documents is None:
        along = of_session(s, key)
        documents, project = along["documents"], along["project"]
    if not documents:
        return Along()
    there = printable(s, host)
    mapping = s.parse_maps([value for value in maps if "=" in str(value)])

    def secrets(names, server):
        keeps = set()
        try:
            if source:
                keeps = set(s.session_state().module("secret_store").remote_names(
                    type("Hosts", (), {"run": staticmethod(run)}), source) or [])
            else:
                keeps = mcp_copy(s).secret_names() or set()
        except Exception:  # noqa: BLE001 - not known: offered as one nobody keeps
            keeps = set()
        return s.secrets_there(out, command, host, [(name, f"MCP server {server}", name in keeps) for name in names],
                               move, fix, source)

    def image(document):
        """The image of a server of this machine that the host could not pull: sent from here (podman save there
        into `mcp image-load` there, checked by its pinned digest)."""
        ref = (document.get("image") or {}).get("ref") if isinstance(document.get("image"), dict) else None
        mc = mcp_copy(s)
        if source or not isinstance(ref, str) or not mc.PINNED_REF.fullmatch(ref) or not mc.m.image_present(ref):
            return False
        try:
            mc.copy_image(s.hosts().LOCAL, host, document, out=lambda line: out(f"sandbox-ai session {command}: "
                                                                                 f"{str(line).split(': ', 1)[-1]}"),
                          sender=["podman", "save", "--format", "oci-archive", ref])
            return True
        except ValueError as exc:
            out(f"sandbox-ai session {command}: the image {ref} could not be sent to {there}: {printable(s, exc)}")
            return False

    try:
        done = settle(s, Remote(s, host, run, f"{command} it again"), documents, lambda path: s.mapped(path, mapping),
                      project, secrets, register=not check, image=image)
    except ValueError as exc:
        for line in str(exc).splitlines():
            out(f"sandbox-ai session {command}: {line}" if not line.startswith(" ") else line)
        out(f"sandbox-ai session {command}: nothing was started on {there}" + ("; nothing was stopped here" if move
                                                                               else ""))
        return None
    if check and quiet:
        return Along(dropped=list(documents))
    if check:
        out(f"sandbox-ai session {command}: its MCP servers go along: {', '.join(documents)} (registered on "
            f"{there} by the {command}; its check there leaves them out)")
        return Along(dropped=list(documents))
    for line in done["left"]:
        out(f"sandbox-ai session {command}: warning: not registered on {there}: MCP server {line} (its start there "
            "offers what adds it)")
    if done["registered"]:
        out(f"sandbox-ai session {command}: its MCP servers were registered on {there}: "
            + ", ".join(done["registered"]))
    if done["same"]:
        out(f"sandbox-ai session {command}: {there} has its MCP servers already, defined the same: "
            + ", ".join(done["same"]))
    return Along(done["renames"])


# --- an archive: carried in its start plan, registered by the import ----------------------------------------------------

def packed(s, key, plan):
    """The start PLAN of an archive (session_state.start_plan, made without a host to send to: an export, a relayed
    copy, a duplicate) with what goes along ("along": the export documents of its project's servers, its ruleset)."""
    along = of_session(s, key)
    files = rule_files(s, plan, along["problems"])
    if along["documents"] or along["rules"] or files:
        plan["along"] = {"mcp": along["documents"], "rules": along["rules"], "project": along["project"],
                         "rulesets": files}
    plan["problems"] = [*plan.get("problems", []), *along["problems"]]
    return plan


def rule_files(s, plan, problems):
    """{path: ruleset} of each --rules FILE of this machine the start PLAN names (a Board start's: the app's copy of
    the project's ruleset): a relayed copy or an import elsewhere had only its path, which no other machine has. One
    that cannot be read is a problem (PROBLEMS); builtin: rulesets are every machine's own."""
    l, found = s.launcher(), {}
    for _, value in s.option_pairs(plan.get("options") or [], "--rules"):
        if value.startswith("builtin:") or value in found:
            continue
        path = os.path.join(plan.get("cwd") or "/", os.path.expanduser(value))
        try:
            l.read_ruleset(path, value)
            with open(path, encoding="utf-8") as stream:
                found[value] = json.loads(stream.read(l.CONFIG_LIMIT + 1))
        except (OSError, ValueError, RecursionError) as exc:
            problems.append(f"its ruleset {printable(s, value)} cannot go along: {printable(s, exc)}")
    return found


def carried(start):
    """The archive's "along" of its start plan START, its shape checked (another machine's data): ({name: document},
    ruleset or None, project label)."""
    along = start.get("along") if isinstance(start, dict) else None
    if not isinstance(along, dict):
        return {}, None, "project"
    servers = along.get("mcp") if isinstance(along.get("mcp"), dict) else {}
    documents = {name: doc for name, doc in list(servers.items())[:64]
                 if isinstance(name, str) and isinstance(doc, dict) and doc.get("name") == name}
    rules = along.get("rules") if isinstance(along.get("rules"), dict) else None
    project = along.get("project") if isinstance(along.get("project"), str) and \
        re.fullmatch(r"[A-Za-z0-9_-]{1,24}", along["project"]) else "project"
    return documents, rules, project


def carried_files(start):
    """{path of the machine it came from: ruleset} of the --rules files the archive's start carries."""
    along = start.get("along") if isinstance(start, dict) else None
    files = along.get("rulesets") if isinstance(along, dict) and isinstance(along.get("rulesets"), dict) else {}
    return {path: rules for path, rules in list(files.items())[:32]
            if isinstance(path, str) and isinstance(rules, dict)}


def asked(s, start, maps, before=()):
    """BEFORE (session_state.asked_options: what of this machine the archive chose) without the --rules files it
    carries (kept here by the import), with the folders of this machine its servers would mount that no --map placed."""
    documents, _, _ = carried(start)
    files = carried_files(start)
    found = [line for line in before if not any(str(line).startswith(f"{os.path.normpath(path)}:") for path in files)]
    mapping = s.parse_maps(maps) if maps and isinstance(maps[0], str) else list(maps or [])
    for name, document in documents.items():
        try:
            for old, new in path_choices(s, document, lambda path: s.mapped(path, mapping)).items():
                if old == new and os.path.isabs(old):
                    found.append(f"{old}: a folder the project's MCP server {printable(s, name)} mounts - as the "
                                 f"archive names it (--map {old}=FOLDER to choose another)")
        except (ValueError, KeyError, TypeError):
            continue
    return found


def arrive(s, start, maps, options, check, out=print, made=None):
    """OPTIONS of the archive's start with its servers registered here (Local, settle) and its ruleset kept here
    (rules receive: received-rules/SHA256.json) - given as --rules; a CHECK registers nothing and leaves the servers
    out of its dry run. (options, lines said). ValueError: one that cannot be registered here, with its fix. MADE:
    gets what was written (settle), for the import to take back when it keeps no session (withdraw)."""
    documents, rules, project = carried(start)
    lines, mapping = [], list(maps or [])

    def keep(ruleset):
        import io
        kept = []
        s.session_state().module("rules_cmd").receive(io.StringIO(json.dumps(ruleset)), kept.append, True)
        return json.loads(kept[-1])["path"]
    files = {}
    for path, ruleset in carried_files(start).items():
        files[path] = files[s.mapped(path, mapping)] = keep(ruleset)
    if files:
        options, index = list(options), 0
        while index < len(options) - 1:
            if options[index] == "--rules" and options[index + 1] in files:
                options[index + 1] = files[options[index + 1]]
            index += 1
        options = [f"--rules={files[value[8:]]}" if value.startswith("--rules=") and value[8:] in files else value
                   for value in options]
        lines.append(f"its rulesets ({len(carried_files(start))}) are kept here and given as --rules")
    if rules is not None:
        options = [*options, "--rules", keep(rules)]
        lines.append("the project's ruleset is kept here and given as --rules")
    if not documents:
        return options, lines
    terminal = s.launcher().FIXES.on_terminal()

    def secrets(names, server):
        return terminal and all(s.launcher().FIXES.secret_offered(name, f"the MCP server {server}") for name in names)
    done = settle(s, Local(s, lambda line: lines.append(str(line))), documents,
                  lambda path: s.mapped(path, mapping), project, secrets, register=not check, made=made)
    if check:
        lines.append("its MCP servers go along: " + ", ".join(documents) + " (registered here by the "
                     "import; the check leaves them out)")
        return renamed(options, {}, list(documents)), lines
    if done["registered"]:
        lines.append("its MCP servers were registered here: " + ", ".join(done["registered"]))
    if done["same"]:
        lines.append("this machine has its MCP servers already, defined the same: " + ", ".join(done["same"]))
    lines += [f"not registered here: MCP server {line} (its start offers what adds it)" for line in done["left"]]
    return renamed(options, done["renames"]), lines


OLD_SOURCE = ("defines its own MCP servers", "holds only on this machine")  # (0.2.89 and before: not carried)


def relay_ready(s, source, target, name, run, out, command, move=False, fix=False, hooks=None):
    """Before a relay of session NAME from the host SOURCE to TARGET: its project's MCP servers, as SOURCE's plan
    names them (`session plan NAME --json`: "mcp"), planned at TARGET - the secrets they lack brought (from SOURCE,
    else typed), what stops one said. A SOURCE whose sandbox-ai does not carry them yet (its plan names them as
    problems) is updated first (asked; --fix). False: said, nothing was sent."""
    def plan():
        try:
            status, said, _ = run(source, ["session", "plan", name, "--json"], timeout=SECONDS)
            found = json.loads(said) if status == 0 else None
        except (TypeError, ValueError, RecursionError, OSError):
            found = None
        return found if isinstance(found, dict) else {}
    found = plan()
    old = [str(p) for p in found.get("problems") or [] if any(word in str(p) for word in OLD_SOURCE)]
    if old and "mcp" not in found:
        here = printable(s, source)
        try:
            s.session_state().module("transfer_parts").update_there(
                s, source, f"sandbox-ai session {command}: the sandbox-ai on {here} is older and does not take the "
                "project's MCP servers and ruleset along: nothing was sent", command, fix, hooks)
        except ValueError as exc:
            for line in str(exc).splitlines():
                out(line)
            return False
        found = plan()
    documents = {key: doc for key, doc in (found.get("mcp") or {}).items() if isinstance(doc, dict)} \
        if isinstance(found.get("mcp"), dict) else {}
    project = found.get("project") if isinstance(found.get("project"), str) else "project"
    return not documents or carry(s, None, target, [], run, out, command, move, fix, check=True, source=source,
                                  documents=documents, project=project, quiet=True) is not None


def too_old(said):
    """The other end's refusal of an archive that carries servers or a ruleset (an import that does not know them)."""
    return "made by a newer sandbox-ai" in said and f"archive version {ARCHIVE_VERSION}" in said


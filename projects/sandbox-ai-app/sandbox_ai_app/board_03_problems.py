"""A part of board.py (see BOARD_PARTS: the parts run in its namespace, in order, as if their text stood in it). Placeholders, filling and dropping them, and every check of the board (problems, logins, bridges, teams, policy, sensitive paths)."""
from __future__ import annotations


# -- placeholders: what a preset leaves to be filled in --

PLACEHOLDER = re.compile(r"<(vpn|llm|mcp|folder|gpu|text):([a-z0-9][a-z0-9-]{0,31})>")
PLACEHOLDER_KINDS = {
    "vpn": N_("a VPN profile (sandbox-ai vpn list)"),
    "llm": N_("an LLM server (sandbox-ai llm list)"),
    "mcp": N_("an MCP server (sandbox-ai mcp list)"),
    "folder": N_("a folder"),
    "gpu": N_("a GPU: nvidia, dri or rocm"),
    "text": N_("a value"),
}


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)


def _replace(value, function):
    """VALUE with FUNCTION applied to every string in it (lists and objects walked; keys stay)."""
    if isinstance(value, str):
        return function(value)
    if isinstance(value, list):
        return [_replace(item, function) for item in value]
    if isinstance(value, dict):
        return {key: _replace(item, function) for key, item in value.items()}
    return value


IMAGE_MARKER = re.compile(r"(?:^|[:,])image=(<(?:text|image):[a-z0-9][a-z0-9-]{0,31}>)")


def image_markers(texts):
    """The placeholders (<kind:name>) that stand as a service's image (image=<text:postgres> in a --service value) in
    TEXTS (strings, lists and objects walked): what is filled in there is the name of one of your images."""
    return {match for text in _strings(list(texts) if not isinstance(texts, (str, dict)) else texts)
            for match in IMAGE_MARKER.findall(text)}


def board_image_markers(board):
    """image_markers of BOARD's service parts (a part whose --service value holds a placeholder keeps it as given)."""
    return image_markers([str(node.props.get("raw") or "") for node in board.of_kind("service")])


def placeholder_label(board, marker):
    """The preset's label for MARKER, else its name (<text:question>: question)."""
    label = (board.labels.get(marker) or [""])[0]
    return label or PLACEHOLDER.fullmatch(marker)[2].replace("-", " ")


def placeholder_text(board, marker, node_id=None):
    """What is still to be filled in for MARKER, in words: the preset's own label for it ("What to find out ..."),
    the part it is in and where to get it - not only the bare <kind:name> and "a value"."""
    match = PLACEHOLDER.fullmatch(marker)
    kind, name = match[1], match[2]
    label, hint = placeholder_label(board, marker), (list(board.labels.get(marker) or []) + ["", ""])[1]
    node = board.node(node_id) if node_id is not None else None
    what = tr(PLACEHOLDER_KINDS[kind])
    # (one whole text per place: a part's title is a name; "the start's options" slotted in could not be inflected)
    if node is None:
        text = tr("Fill in \u201c{label}\u201d in the start's options: {what}.", label=label, what=what)
    elif node.kind == "agent" and marker in str(node.props.get("arguments", "")):
        text = tr("Fill in \u201c{label}\u201d in the agent's task (Agent arguments): {what}.", label=label, what=what)
    else:
        text = tr("Fill in \u201c{label}\u201d in the part {where}: {what}.", label=label, where=node.title(), what=what)
    if hint:
        text += " " + hint
    return printable(text) + f" ({marker})"


def placeholders(board):
    """[(placeholder, node id or None)] of the parts that take part (and Board.extra): each once."""
    found = {}
    for node in board.included():
        for text in _strings(node.props):
            for match in PLACEHOLDER.finditer(text):
                found.setdefault(match[0], node.id)
    for text in board.extra:
        for match in PLACEHOLDER.finditer(str(text)):
            found.setdefault(match[0], None)
    return list(found.items())


def fill(board, values, sai=None):
    """Put VALUES ({placeholder: value}) in place of the placeholders (empty values leave them). SAI: a service read
    while it held a placeholder (refused then: "raw") is read again once none is left in it (its image a value of a
    preset, database-services)."""
    values = {k: str(v).strip() for k, v in (values or {}).items() if PLACEHOLDER.fullmatch(k) and str(v).strip()}
    if not values:
        return board
    pattern = re.compile("|".join(map(re.escape, values)))

    def put(text):
        return pattern.sub(lambda m: values[m[0]], text)
    for node in board.nodes:
        arguments = node.props.get("arguments") if node.kind == "agent" else None
        if isinstance(arguments, str) and pattern.search(arguments):
            # The agent's arguments are one shell-quoted string: filled token by token and quoted again, so a value
            # with a quote or a space stays inside its argument (a task "don't stop" is not split, nor an option).
            try:
                filled = shlex.join(put(token) for token in shlex.split(arguments))
            except ValueError:
                filled = None  # not shell-quoted: filled as text below, as before
            if filled is not None:
                # The rest of the props only: the filled arguments are not scanned again (a value holding another
                # placeholder's marker would get that value in raw).
                rest = _replace({k: v for k, v in node.props.items() if k != "arguments"}, put)
                node.props = {**rest, "arguments": filled}
                continue
        node.props = _replace(node.props, put)
        if node.kind == "service" and sai is not None and isinstance(node.props.get("raw"), str) and \
                not PLACEHOLDER.search(node.props["raw"]):
            node.props = service_props(sai, node.props["raw"])
    board.extra = [put(str(t)) for t in board.extra]
    adopt_agents(board)  # (--helper {helper}: an agent only now)
    return board


def adopt_agents(board):
    """The --with and --helper values kept in BOARD.extra that name an agent of this version (a preset's value, filled in
    after its options were read: --helper <text:helper> became --helper codex) put onto the part of that agent - as
    from_argv has it for a value it knows at once; what is no agent stays in Other options."""
    kept, index = [], 0
    while index < len(board.extra):
        token = str(board.extra[index])
        name, equals, attached = token.partition("=")
        kind = next((k for k, option in AGENT_PART_OPTIONS.items() if option == name), None)
        if kind is not None and (equals or index + 1 < len(board.extra)):
            value = attached if equals else str(board.extra[index + 1])
            width = 1 if equals else 2
            names = [n.strip() for n in value.split(",")] if kind == "companion" else [value]
            known = [n for n in names if n in AGENTS]
            others = [n for n in names if n and n not in AGENTS]
            for agent in dict.fromkeys(known):
                if not any(n.props.get("agent") == agent for n in board.of_kind(kind)):
                    board.add(kind, agent=agent)
            if others:
                kept += [name, ",".join(others)]
            index += width
            continue
        kept.append(board.extra[index])
        index += 1
    board.extra = kept
    return board


def drop(board, markers):
    """Leave out what holds one of MARKERS (optional placeholders not filled in): an MCP server, mount,
    workspace or service, an option value (of a list: that entry; a part left with no option goes too), a token of
    Board.extra with the option before it (the other tokens of the part Other options stay)."""
    markers = set(markers)
    if not markers:
        return board

    def holds(value):
        return any(m in text for text in _strings(value) for m in markers)
    for node in list(board.nodes):
        if node.kind == "other":
            continue  # (its tokens: below, each with its own option - never the whole list for one of them)
        # (a service: its --service value as given - one of its keys holds the placeholder: its image, or the device
        # the preset gives it, android-development's emulator and adb server - goes whole, as the launcher leaves the
        # option out; before, the part stayed with its name alone and started an image of that name)
        defining = {"mcp": "name", "mount": "source", "workspace": "path", "service": "raw"}.get(node.kind)
        if defining and holds(node.props.get(defining, "")):
            board.remove(node.id)  # (a service's: an MCP part's link to it with it - Board.remove)
            continue
        dropped = False
        if node.kind == "agent" and isinstance(node.props.get("arguments"), str) and holds(node.props["arguments"]):
            # (the agent's arguments are one shell-quoted text: only the argument that holds a placeholder goes, with the
            # option before it that takes it - the others stay)
            try:
                words = shlex.split(node.props["arguments"])
            except ValueError:
                words = None
            if words is not None:
                kept, index = [], 0
                while index < len(words):
                    if holds(words[index]):
                        index += 1
                    elif words[index].startswith("-") and index + 1 < len(words) and holds(words[index + 1]):
                        index += 2
                    else:
                        kept.append(words[index])
                        index += 1
                node.props["arguments"] = shlex.join(kept)
        for key, value in list(node.props.items()):
            if isinstance(value, list) and key.startswith("--"):
                kept = [v for v in value if not holds(v)]
                dropped = dropped or len(kept) < len(value)
                if kept:
                    node.props[key] = kept
                else:
                    node.props.pop(key)
            elif holds(value):
                node.props.pop(key)
                dropped = True
        if dropped and not KINDS[node.kind].required and node.kind not in CONNECTED_ONLY and \
                not any(k.startswith("--") for k in node.props):
            board.remove(node.id)  # a part that set nothing else says nothing
    extra, index = [], 0
    while index < len(board.extra):
        token = str(board.extra[index])
        following = str(board.extra[index + 1]) if index + 1 < len(board.extra) else ""
        if holds(token):
            index += 1
        elif token.startswith("-") and holds(following):
            index += 2
        else:
            extra.append(board.extra[index])
            index += 1
    emptied = bool(board.extra) and not extra
    board.extra = extra
    other = board.first("other")
    if emptied and other is not None and not any(k.startswith("--") for k in other.props):
        board.remove(other.id)  # (the part whose last option went says nothing)
    return board


# -- what the board means --

def _domain(value):
    """The domain --allow-domain VALUE names, as sandbox-ai reads it (its domain_of, without the checks the start
    makes): lower case, without one leading "*." or "." and one trailing "."."""
    name = str(value).strip().lower()
    name = name[2:] if name.startswith("*.") else name[1:] if name.startswith(".") else name
    return name[:-1] if name.endswith(".") else name


def _hosts_of(values_):
    """The --allow-host names, and what each --allow-domain DOMAIN stands for: DOMAIN and *.DOMAIN."""
    hosts = [str(h) for h in values_.get("--allow-host", [])]
    hosts += [str(h).lower() for h in values_.get("--allow-shared-wildcard", [])]
    for value in values_.get("--allow-domain", []):
        hosts += [_domain(value), "*." + _domain(value)]
    return list(dict.fromkeys(hosts))


def _host_matches(host, pattern):
    host, pattern = host.lower(), pattern.lower()
    if pattern.startswith("*."):
        return host == pattern[2:] or host.endswith(pattern[1:])
    return host == pattern


def workspace_overlaps(board):
    """[Problem] of the included workspaces that are one folder or one inside another, in the launcher's words
    (validate: "Workspaces must not overlap"): the same folder added twice, or a folder and one below it. By their
    paths as written (normalized, ~ kept as it is: the board may be another host's, whose HOME is not this one's; links
    are the launcher's dry run's): nothing is read from the disk."""
    found, seen = [], []
    # Each folder seen before by its path text (first place) and each folder above one of them (first place of the one
    # below it): a look at a new folder is a few lookups, not a comparison with every folder before it (a board of 120
    # workspaces: 125 ms of every step of the board, from the pathlib comparisons of n * n pairs).
    place, above = {}, {}
    for node in board.included():
        path = str(node.props.get("path", "")).strip() if node.kind == "workspace" else ""
        if not path or remote_source.is_remote(path) or PLACEHOLDER.search(path) or \
                not os.path.isabs(os.path.expanduser(path)):
            continue
        here = PurePosixPath(posixpath.normpath(path))
        text, parents = str(here), [str(parent) for parent in here.parents]
        hits = [place[name] for name in (text, *parents) if name in place]
        if text in above:
            hits.append(above[text])
        if hits:  # (the first of the folders before that matches, as the comparison one by one found it)
            other = seen[min(hits)]
            found.append(Problem("error", tr("Workspaces must not overlap: {first} and {second}",
                                             first=printable(str(other)), second=printable(str(here))), node.id))
        place.setdefault(text, len(seen))
        for name in parents:
            above.setdefault(name, len(seen))
        seen.append(here)
    return found


MOUNT_BASES = ("/work", "/mnt", "/opt")  # where a mount may go (agent_sandbox.safe_dest)


def mount_dest_problem(dest):
    """What the launcher refuses of the mount destination DEST (its safe_dest: an absolute path written plainly, at or
    below /work, /mnt or /opt - not /mntx, not /opt/../etc), in words, or None."""
    dest = str(dest or "")
    path = PurePosixPath(dest)
    if not dest.strip():
        return tr("A mount goes under /work, /mnt or /opt.")
    if not path.is_absolute() or ".." in path.parts or str(path) != dest:
        return tr("The mount destination {dest} is not a plain absolute path (no .., no // and no / at the end).",
                  dest=printable(dest) or "''")
    if not any(path == PurePosixPath(base) or PurePosixPath(base) in path.parents for base in MOUNT_BASES):
        return tr("A mount goes under /work, /mnt or /opt.")
    return None


def problems(sai, board, policy=None, user_images=None, session_logins=None, templates=(), vpn_types=None):
    """What the launcher or the administrator's POLICY would refuse ("error"), and what has no effect or
    contradicts itself ("warning"). The launcher's dry run has the last word; this is what can be said at
    once, node by node. USER_IMAGES: the names of your images (sandbox-ai images list), when known; TEMPLATES: the
    images of sandbox-ai's own Containerfiles there (images templates), built when a start needs one.
    SESSION_LOGINS: the logins of the board's host's sessions (sandbox-ai login --status --sessions), when known."""
    from . import thinking
    found = []
    agent_node = board.first("agent")
    agent, values_, _ = values(board)
    proxy, network, git = board.first("proxy"), board.first("network"), board.first("git")

    def add(level, text, node=None):
        found.append(Problem(level, text, node.id if node is not None else None))
    for marker, node_id in placeholders(board):
        found.append(Problem("error", placeholder_text(board, marker, node_id), node_id))
    known = tuple(getattr(sai, "agents", AGENTS))
    if agent not in known:
        add("error", tr("Unknown agent {agent}: this sandbox-ai has {list}.", agent=printable(agent) or "?",
                        list=", ".join(known)), agent_node)
    if agent_node is not None:
        try:
            shlex.split(str(agent_node.props.get("arguments") or ""))
        except ValueError:  # (values() leaves them out of the start: it would go without them)
            add("error", tr("The agent's arguments cannot be read: a quotation mark is not closed."), agent_node)
    if agent_node is not None and agent in known and agent_node.props.get("thinking") in thinking.VALUES \
            and not thinking.available(agent):
        # (a command line or project file said it: kept, not dropped; the launcher refuses the start with it)
        add("warning", tr("--show-thinking {value} is set, but {agent} has no such switch and the launcher refuses a "
                          "start with it: {reason}. Set Show thinking back to the agent's default.",
                          value=agent_node.props["thinking"], agent=agent, reason=thinking.reason(agent)), agent_node)
    if agent_node is not None and agent in known and not values_.get("--llm"):
        # The model and its effort, by the table of cloud models (models.py): an effort a listed model does not take
        # is the launcher's own warning, in its words; a model the table does not list is passed on as it is.
        from . import models as M
        model = str(agent_node.props.get("model") or "").strip()
        refused = M.effort_problem(agent, model, agent_node.props.get("effort"), sai)
        if refused:
            add("warning", refused, agent_node)
        unknown = M.unknown_note(agent, model, sai)
        if unknown:
            add("warning", unknown, agent_node)
    if not board.of_kind("workspace"):
        add("warning", tr("No workspace: the folder the sandbox is started in becomes /work."))
    for node in board.nodes:
        if not board.connected(node):
            add("warning", tr("{name} is not connected to the agent, so it is not used.", name=node.title()), node)
    for node in board.of_kind("workspace"):
        path = str(node.props.get("path", "")).strip()
        if not path:
            add("error", tr("A workspace needs a folder."), node)
        elif "," in path or "\n" in path:
            add("error", tr("A workspace path cannot contain commas or new lines."), node)
        elif remote_source.is_remote(path):
            # a folder of another machine (sshfs://...): its source checked as sandbox-ai checks it
            try:
                remote_source.parse(path)
            except ValueError as exc:
                add("error", tr("The workspace {path}: {problem}", path=printable(path), problem=str(exc)), node)
        elif not os.path.isabs(os.path.expanduser(path)) and not PLACEHOLDER.search(path):
            # (relative to what? the launcher refuses one in a project file; a start resolved it twice)
            add("error", tr("The workspace {path} is a relative path: give the folder in full (/… or ~/…).",
                            path=printable(path)), node)
    found += workspace_overlaps(board)
    workspaces = [n for n in board.included() if n.kind == "workspace"]
    if len({bool(n.props.get("readonly")) for n in workspaces}) > 1:
        add("warning", tr("Read-only applies to every workspace (--workspace-ro), not to one."), workspaces[0])
    for node in board.of_kind("mount"):
        if remote_source.is_remote(str(node.props.get("source", ""))):
            try:
                remote_source.parse(str(node.props["source"]))
            except ValueError as exc:
                add("error", tr("The mount {path}: {problem}", path=printable(node.props["source"]),
                                problem=str(exc)), node)
        if not str(node.props.get("source", "")).strip():
            # (values() leaves a mount without a source out: shown on the board, it would be missing from the start)
            add("error", tr("A mount needs a folder or file."), node)
        if node.props.get("mode") not in ("ro", "rw"):
            add("error", tr("A mount is read-only (ro) or writable (rw)."), node)
        dest_problem = mount_dest_problem(node.props.get("dest", ""))
        if dest_problem:
            add("error", dest_problem, node)
        elif any(c in str(node.props.get("source", "")) + str(node.props.get("dest", "")) for c in ",\n\r\0"):
            add("error", tr("Mount paths cannot contain commas or control characters."), node)
    from .decide_field import loosens, read as read_decision
    allows = ["=".join(one) for one in map(read_decision, values_.get("--decide") or []) if one and loosens(*one)]
    if allows and security_mode(board) in ("high", "paranoid"):
        # (the launcher says the same at the start: you chose both, so both hold - never refused)
        add("warning", tr("{options} in the security mode {mode}: this run passes without a question what that mode "
                          "would have you answer one by one. What it refuses stays refused; every pass is recorded.",
                          options=" ".join(f"--decide {item}" for item in allows), mode=security_mode(board)),
            board.first("approvals"))
    offline = values_.get("--offline") or "offline" in values_.get("--profile", [])
    widening = [o for o in ("--allow", "--allow-host", "--allow-domain", "--allow-shared-wildcard", "--allow-tcp",
                            "--allow-host-port",
                            "--frontier", "--dns",
                            "--nameserver", "--egress-all-allow", "--network", *PRESET_OPTIONS) if values_.get(o)]
    if offline and (widening or set(values_.get("--profile", [])) - {"offline"}):
        add("error", tr("Offline contradicts the network permissions: {options}.",
                        options=", ".join(widening) or "--profile"), network)
    tokens = [o for o in ("--git-token-env", "--git-token-file", "--git-token-secret") if values_.get(o)]
    if offline and (tokens or values_.get("--git-credentials")):
        add("error", tr("Git tokens need network access to their server; offline has none."), git)
    proxy_on = not values_.get("--no-proxy") and not offline
    if values_.get("--allow-http") and not proxy_on:
        add("error", tr("Requests per host (--allow-http) need the connection proxy."), proxy)
    if values_.get("--token-proxy"):
        if not proxy_on:
            add("error", tr("The token proxy needs the connection proxy."), git)
        if values_.get("--git-credentials"):
            add("error", tr("The token proxy takes --git-token-env, --git-token-file or --git-token-secret, not "
                            "--git-credentials."), git)
        # Plain http only to a Git server on this machine's loopback (http://localhost:3000, a local Gitea): the
        # launcher's own rule (token_proxy_target), asked of it; an older sandbox-ai without it has the last word.
        for option in tokens:
            for value in values_.get(option, []):
                if str(value).lower().startswith("http://"):
                    found += _checked(lambda value=str(value), kind=option.rsplit("-", 1)[1]:
                                      sai.launcher.token_proxy_target(value, kind), git)
    if values_.get("--no-inspect") and not proxy_on:
        add("warning", tr("--no-inspect has no effect without the connection proxy."), proxy)
    if values_.get("--upstream-ca") and not proxy_on:
        add("error", tr("--upstream-ca needs the connection proxy (it verifies the server's certificate)."), proxy)
    for value in values_.get("--upstream-ca", []):
        host, _, path = str(value).partition("=")
        if not host.strip() or not path.strip():
            add("error", tr("A CA for a host is 'HOST=FILE', e.g. 'grid.example.org=/home/me/ca.pem': {value}",
                            value=printable(value)), proxy)
    for rule in values_.get("--allow-http", []):
        match = HTTP_RULE.fullmatch(str(rule).strip())
        if not match:
            add("error", tr("A request rule is 'HOST METHODS PATH', e.g. 'api.github.com GET,HEAD /repos/*': {rule}",
                            rule=printable(rule)), proxy)
            continue
        host = (match[1] or "") + match[2]
        if any(_host_matches(host.lstrip("*."), p) or _host_matches(p.lstrip("*."), host)
               for p in values_.get("--no-inspect", [])):
            add("error", tr("Requests to {host} are not seen under --no-inspect, so rules for it cannot hold.",
                            host=printable(host)), proxy)
    engine = values_.get("--backend", "podman")
    if values_.get("--allow-host-port") and (engine != "podman" or values_.get("--network")):
        add("error", tr("Host ports need the Podman backend with its default network."), network)
    browser_node = board.first("browser")
    if values_.get("--browser") == "torbrowser":
        if not values_.get("--vpn"):
            add("error", tr("Tor Browser runs only with a Tor profile as the VPN: it starts no tor of its own and "
                            "reaches the internet only through the Tor container's SocksPort."), browser_node)
        elif vpn_types and vpn_types.get(values_["--vpn"]) not in (None, "tor"):
            add("error", tr("Tor Browser runs only with a Tor profile as the VPN; {profile} is a {kind} profile.",
                            profile=printable(values_["--vpn"]), kind=printable(vpn_types[values_["--vpn"]])),
                browser_node)
    elif values_.get("--browser-tor-security"):
        add("error", tr("The security level is Tor Browser's: choose Tor Browser as the browser, or leave it empty."),
            browser_node)
    vpn = board.first("vpn")
    if values_.get("--vpn"):
        if engine != "podman":
            add("error", tr("A VPN needs the Podman backend."), vpn)
        if offline:
            add("error", tr("A VPN needs network; offline has none."), vpn)
        if values_.get("--nameserver"):
            add("error", tr("With a VPN the lookups go to its resolvers: no --nameserver."), vpn)
    elif values_.get("--vpn-check", "stop") != "stop":
        add("warning", tr("The check mode has no effect without a VPN profile."), vpn)
    if values_.get("--local-config") and agent != "opencode":
        add("error", tr("--local-config is for OpenCode only."), agent_node)
    if values_.get("--hermes-enable") and agent != "hermes":
        add("error", tr("--hermes-enable is for Hermes only."), agent_node)
    if values_.get("--qwen-enable") and agent != "qwen":
        add("error", tr("--qwen-enable is for Qwen Code only."), agent_node)
    if values_.get("--goose-enable") and agent != "goose":
        add("error", tr("--goose-enable is for Goose only."), agent_node)
    if values_.get("--openhands-enable") and agent != "openhands":
        add("error", tr("--openhands-enable is for OpenHands only."), agent_node)
    if values_.get("--nanobot-enable") and agent != "nanobot":
        add("error", tr("--nanobot-enable is for nanobot only."), agent_node)
    if values_.get("--letta-enable") and agent != "letta":
        add("error", tr("--letta-enable is for Letta Code only."), agent_node)
    if values_.get("--opencode2-enable") and agent != "opencode2":
        add("error", tr("--opencode2-enable is for OpenCode 2 only."), agent_node)
    if values_.get("--pi-enable") and agent != "pi":
        add("error", tr("--pi-enable is for Pi only."), agent_node)
    if values_.get("--omp-enable") and agent != "omp":
        add("error", tr("--omp-enable is for oh-my-pi only."), agent_node)
    if values_.get("--vibe-enable") and agent != "vibe":
        add("error", tr("--vibe-enable is for Mistral Vibe only."), agent_node)
    if values_.get("--zcode-enable") and agent != "zcode":
        add("error", tr("--zcode-enable is for ZCode only."), agent_node)
    extra_words = [str(t).partition("=")[0] for t in board.extra]
    if "--no-dns-lists" in extra_words and "--dns-lists" in extra_words:  # (no part owns them: Other options)
        add("warning", tr("--dns-lists and --no-dns-lists together: --no-dns-lists wins, no DNS blocklist is "
                          "enforced in this run."), board.first("other"))
    if values_.get("--tmux") and values_.get("--no-tmux"):
        add("error", tr("tmux cannot be both required and switched off."), board.first("session"))
    if values_.get("--copy-auth") and values_.get("--no-auth"):
        add("error", tr("Copy the login or copy none: not both."), board.first("home"))
    for value in values_.get("--nameserver", []):
        try:
            ipaddress.ip_address(str(value))
        except ValueError:
            add("error", tr("A resolver is one IP address: {value}", value=printable(value)), network)
    for value in values_.get("--allow", []):
        try:
            ipaddress.ip_network(str(value), strict=False)
        except ValueError:
            add("error", tr("Not an address or network: {value}", value=printable(value)), network)
    for value in values_.get("--allow-host-port", []):
        if not str(value).isdecimal() or not 1 <= int(value) <= 65535:  # (isdecimal: "²" is a digit, int() refuses it)
            add("error", tr("Not a port: {value}", value=printable(value)), network)
    approvals = board.first("approvals")
    rules = approvals.props.get("rules") if approvals is not None else None
    if rules is not None:
        if rules.get("http") if isinstance(rules, dict) else False:
            if not proxy_on:
                add("error", tr("The project's HTTP rules need the connection proxy."), approvals)
        found += _checked(lambda: sai.launcher.RUNTIME.Ruleset.validated(rules, "rules"), approvals)
    for node in board.of_kind("mcp"):
        definition = node.props.get("definition")
        prefix, colon, bare = str(node.props.get("name") or "").partition(":")
        if colon and not node.props.get("project") and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}", bare):
            # (the launcher takes a server's name, never its catalog: hub:radare2 was refused as unknown - and its
            # start's preparation added radare2, found "hub:radare2" still missing, and added it again)
            add("error", tr("The MCP server {given}: --mcp takes the name of a server (\u201c{name}\u201d); its "
                            "catalog ({prefix}) is chosen when it is added - give the name alone.",
                            given=printable(node.props["name"]), name=printable(bare), prefix=printable(prefix)),
                node)
        if node.props.get("project") and isinstance(definition, dict) and node.props.get("name"):
            found += _checked(lambda: sai.module("mcp").validated({node.props["name"]: definition},
                                                                   tr("MCP server")), node)
        found += mcp_limit_problems(sai, node)
        found += mcp_env_problems(sai, node)
    found += ssh_key_problems(board)
    found += llm_param_problems(sai, board)
    found += service_problems(sai, board, user_images, templates)
    found += bridge_problems(board)
    found += team_problems(board)
    found += session_login_problems(board, agent, values_, session_logins)
    found += model_source_problems(sai, board, agent, values_)
    found += policy_problems(board, values_, policy or {})
    return found


# -- the login of the start: "Login from" of the part HOME and login --

# The choices of "Login from", each with the options it sets (the others of LOGIN_OPTIONS are taken away): the central
# login and this computer's are both the launcher's automatic choice (the central one when one is stored).
LOGIN_CHOICES = (("central", N_("Central login (sandbox-ai login)")), ("host", N_("This computer's login")),
                 ("session", N_("From a session…")), ("token", N_("Claude setup token")), ("file", N_("Login file…")),
                 ("none", N_("No login")))
LOGIN_OPTIONS = ("--no-auth", "--auth-file", "--auth-from-session", "--auth-setup-token", "--import-codex-auth")
ROTATING_WARNING = N_("Subscription logins rotate their refresh tokens: this start and the session {name} refreshing "
                      "one login outside the central store can log each other out. Safer: import it as the central "
                      "login (Import as central login instead).")


def login_choice(props, central=None):
    """Which "Login from" PROPS (the HOME and login part's) stand for: none, file, session, else central (CENTRAL: a
    central login is stored, or not known) or host."""
    if props.get("--no-auth"):
        return "none"
    if props.get("--auth-file") or props.get("login_from") == "file":
        return "file"
    if "--auth-from-session" in props or props.get("login_from") == "session":
        return "session"
    if props.get("--auth-setup-token"):  # (Claude Code's setup token: sandbox-ai login claude --setup-token)
        return "token"
    return "host" if central is False else "central"


def set_login_choice(props, choice, value=None):
    """PROPS made to say CHOICE (login_choice's words): its option set (VALUE: the session's name or the file), the
    other login options taken away."""
    for option in LOGIN_OPTIONS:
        props.pop(option, None)
    props.pop("login_from", None)
    if choice == "none":
        props["--no-auth"] = True
    elif choice == "file":
        if value:
            props["--auth-file"] = str(value)
        else:
            props["login_from"] = "file"
    elif choice == "session":
        if value:
            props["--auth-from-session"] = str(value)
        else:
            props["login_from"] = "session"
    elif choice == "token":
        props["--auth-setup-token"] = True


SSH_KEY_NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,26}")


def ssh_key_problems(board):
    """The SSH key parts (--ssh-key NAME): each names one key (sandbox-ai ssh-keys list), once. Whether the key exists and is
    usable, the launcher's own start check says (a dry run: an unknown key, a key of mode agent whose targets are not pinned, the image not built yet)."""
    found, seen = [], set()
    for node in board.of_kind("ssh"):
        name = str(node.props.get("name") or "").strip()
        if not name:
            found.append(Problem("error", tr("An SSH key part needs the name of a key (sandbox-ai ssh-keys list)."), node.id))
        elif not SSH_KEY_NAME.fullmatch(name):
            found.append(Problem("error", tr("{name} is no name of an SSH key: lower case letters, digits, - and _ (sandbox-ai "
                                             "ssh-keys list).", name=printable(name)), node.id))
        elif name in seen:
            found.append(Problem("warning", tr("The SSH key {name} is on the board twice: once is enough.",
                                               name=printable(name)), node.id))
        seen.add(name)
    return found


def model_source_problems(sai, board, agent, values_):
    """What the launcher refuses about the model source and the login of AGENT, said on the board before the start
    (in its words; its dry run has the last word): --model with --llm (the model is the server's: --llm NAME:MODEL),
    a login from a session for an agent sandbox-ai takes none from, a copied login for one with no login of its own."""
    found = []
    node = board.first("agent")
    home = board.first("home")
    if values_.get("--llm") and (values_.get("--model") or node is not None and node.props.get("model")):
        found.append(Problem("error", tr("--model and --llm: name the model in --llm NAME:MODEL instead"),
                             node.id if node is not None else None))
    where = home.id if home is not None else None
    takes = sai.login_agents() if sai is not None else ()
    if values_.get("--auth-from-session") and sai is not None and agent not in takes:
        found.append(Problem("error", tr("--auth-from-session: {agent} has no login sandbox-ai takes from a session "
                                         "(only {takes})", agent=printable(agent), takes=", ".join(takes)), where))
    if values_.get("--auth-setup-token") and agent != "claude":
        found.append(Problem("error", tr("--auth-setup-token: the setup token is Claude Code's (claude setup-token), "
                                         "not {agent}'s: choose another login", agent=printable(agent)), where))
    if values_.get("--copy-auth") and sai is not None and agent in sai.no_login_agents():
        found.append(Problem("error", tr("--copy-auth: {agent} has no login of its own to copy (nothing of the host's "
                                         "{agent} is copied in); give it a key with --api-key HOST=NAME, or a model "
                                         "server with --llm", agent=printable(agent)), where))
    return found


def session_login_problems(board, agent, values_, sessions):
    """The checks of "Login from: a session" (--auth-from-session NAME): the rotating refresh tokens (always), and with
    SESSIONS (sandbox-ai login --status --sessions of the board's host) a session that is no longer there (ended
    without its HOME), one of another agent, one without a usable login."""
    found = []
    home = board.first("home")
    node = home.id if home is not None else None
    if home is not None and home.props.get("login_from") == "session" and not values_.get("--auth-from-session"):
        found.append(Problem("error", tr("Login from a session: choose the session."), node))
    if home is not None and home.props.get("login_from") == "file" and not values_.get("--auth-file"):
        found.append(Problem("error", tr("Login from a login file: choose the file."), node))
    name = values_.get("--auth-from-session")
    if not name:
        return found
    found.append(Problem("warning", tr(ROTATING_WARNING, name=printable(name)), node))
    if not isinstance(sessions, dict):
        return found
    rows = [row for row in sessions.get("sessions") or [] if isinstance(row, dict)]
    row = next((r for r in rows if r.get("name") == name), None) or next((r for r in rows if r.get("id") == name), None)
    if row is None:
        found.append(Problem("error", tr("The session {name} is neither running nor kept with its HOME: it has no "
                                         "login to give.", name=printable(name)), node))
    elif row.get("agent") != agent:
        found.append(Problem("error", tr("The session {name} runs {other}: its login is no {agent} login.",
                                         name=printable(name), other=printable(str(row.get("agent"))),
                                         agent=printable(agent)), node))
    elif not row.get("login"):
        found.append(Problem("error", tr("The session {name} has no usable login: {why}", name=printable(name),
                                         why=printable(str(row.get("problem") or tr("no login")))), node))
    return found


# -- the Bridge part: a session bridge made once the board's start runs --

BRIDGE_DIRECTIONS = (("out", N_("this agent reaches the other session")),
                     ("in", N_("the other session reaches this agent")))


def bridge_nodes(board):
    """The Bridge parts connected to the agent (an unconnected one is not made)."""
    return [node for node in board.included() if node.kind == "bridge"]


def bridge_caps(props, strict=True):
    """The --allow list of a Bridge part's PROPS (paths relative to the other workspace). STRICT: ValueError for what
    the launcher would refuse; else what can be shown."""
    try:
        return BR.capabilities(bool(props.get("message")), bool(props.get("ask")), _texts(props.get("read")),
                               _texts(props.get("write")), bool(props.get("watch")))
    except ValueError:
        if strict:
            raise
        return [name for name in ("message", "ask", "watch") if props.get(name)]


def _texts(value):
    return [str(v) for v in value if isinstance(v, (str, int, float))] if isinstance(value, list) else []


def bridge_values(props, name, host=None):
    """{a, b, allow, ...} (bridges.add_values) of a Bridge part's PROPS for the start NAME of the board: A reaches B -
    the board's start reaches the other session ("out", the default) or the other one reaches it ("in"). HOST: where
    the board starts (None or "local": this machine) - its start is HOST:NAME then, and the other session is named as
    the board's host sees it (bridges.on_host: a bare name is a session of HOST, local:NAME this machine's).
    ValueError: what is missing or wrong."""
    peer = BR.on_host(str(props.get("peer") or "").strip(), host)
    start = name if host in (None, "local") else f"{host}:{name}"
    a, b = (start, peer) if props.get("direction", "out") == "out" else (peer, start)
    limits = props.get("limits") if isinstance(props.get("limits"), dict) else {}
    return BR.add_values(a, b, bridge_caps(props), both=bool(props.get("both")), until=props.get("until") or "",
                         ask=props.get("ask_mode") or "first", watch=bool(props.get("watch")),
                         actions=_texts(props.get("actions")) if "actions" in props else BR.DEFAULT_ACTIONS,
                         limits={key: str(value) for key, value in limits.items() if key in dict(
                             (k, None) for k, *_ in BR.LIMITS)})


def bridge_problems(board):
    """[Problem] of the Bridge parts: no other session chosen (none is made), what the launcher would refuse, and an
    agent that reads its MCP servers only when it starts (it would not see the bridge)."""
    found = []
    agent = (board.first("agent").props.get("agent", "claude") if board.first("agent") else "claude")
    for node in bridge_nodes(board):
        if not str(node.props.get("peer") or "").strip():
            found.append(Problem("warning", tr("Bridge: choose the running session it joins; without one no bridge "
                                               "is made."), node.id))
            continue
        try:
            bridge_values(node.props, "board-start")
        except ValueError as exc:
            found.append(Problem("error", tr("Bridge to {peer}: {problem}", peer=printable(node.props["peer"]),
                                             problem=printable_text(str(exc).replace("\n", "; "))), node.id))
        props = node.props
        # This agent gets a tool of the bridge: it reaches the other session, or it is reached with an inbox (a
        # message, question or hint) or both ways; only watched (or read), it needs none.
        sees = props.get("direction", "out") == "out" or BR.peer_sees_tools(
            props.get("message"), props.get("ask"), props.get("watch") and "hint" in _texts(props.get("actions")),
            props.get("both"))
        if BR.mcp_at_start(agent) and sees:
            found.append(Problem("warning", tr("Bridge: {agent} reads its MCP servers only when it starts, so it does "
                                               "not see a bridge made after its start (Claude Code does).",
                                               agent=printable(agent)), node.id))
    return found


# -- the Team part: the board's sandbox once per agent (sandbox-ai team), started with team start --

TEAM_NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,19}")  # sandbox-ai's team.TEAM_NAME
# A member's own launcher options on the Team part: (its props key, the launcher option team start gives it)
TEAM_MEMBER_OPTIONS = (("models", "--model"), ("llms", "--llm"), ("modes", "--mode"))


def team_label(name, host):
    """A team's (or member's) NAME as this machine names it: NAME here, HOST:NAME of another host (as bridges and
    the Sessions page name a start of a host)."""
    return name if host in (None, "local") else f"{printable(host)}:{name}"


def team_node(board):
    """The board's Team part while it is connected to the agent, else None."""
    node = board.first("team")
    return node if node is not None and board.connected(node) else None


def team_members(props):
    """The agents of a Team part's PROPS, the lead first (its "lead" and "members"; team agents only, each once)."""
    members = [a for a in props.get("members") or [] if a in backend.TEAM_AGENTS] \
        if isinstance(props.get("members"), list) else []
    lead = props.get("lead")
    return list(dict.fromkeys(([lead] if lead in backend.TEAM_AGENTS else []) + members))


def _member_map(props, key, members):
    value = props.get(key)
    return {agent: str(text).strip() for agent, text in value.items() if agent in members and str(text or "").strip()} \
        if isinstance(value, dict) else {}


def team_options(sai, board, local=True, rules_there=None):
    """The launcher options of every member of a team made from BOARD: the board's own (launcher_argv) without what
    team start chooses itself (the workspace, the project's name) and without the agent's --model (the board's agent
    is one member: its model is that member's, team_values); --no-config, as a board start has it."""
    copy = rules_argv(board, local, rules_there)
    argv, kept, index = document_argv(board) + to_argv(sai, board, workspaces=False) + copy, [], 0
    while index < len(argv):
        token = argv[index]
        if token in ("--project-name", "--model") and index + 1 < len(argv):
            index += 2
            continue
        if not token.startswith(("--project-name=", "--model=")):
            kept.append(token)
        index += 1
    return kept + ["--no-config"]


def team_values(sai, board, local=True, rules_there=None):
    """{name, agents, workspace, options, roles, member_options, shared_openvpn} of the board's Team part - the
    arguments of backend.team_start_args - or None without one. The board's agent, when it is a member, takes the
    Agent part's model unless the Team part gives it another."""
    node = team_node(board)
    if node is None:
        return None
    props, members = node.props, team_members(node.props)
    workspaces = [str(n.props.get("path") or "").strip() for n in board.included() if n.kind == "workspace"]
    own = {}
    for key, option in TEAM_MEMBER_OPTIONS:
        for agent, value in _member_map(props, key, members).items():
            own.setdefault(agent, {})[option] = value
    agent = board.first("agent")
    model = str(agent.props.get("model") or "").strip() if agent is not None else ""
    chosen = agent.props.get("agent", "claude") if agent is not None else None
    if model and chosen in members and "--model" not in own.get(chosen, {}):
        own.setdefault(chosen, {})["--model"] = model
    return {"name": str(props.get("name") or "").strip(), "agents": members,
            "workspace": next((w for w in workspaces if w), ""),
            "options": team_options(sai, board, local, rules_there),
            "roles": _member_map(props, "roles", members), "member_options": own,
            "shared_openvpn": bool(props.get("shared_openvpn"))}


def team_problems(board):
    """[Problem] of the Team part (what the app needs to ask team start at all): its name, two or more members, one
    project folder, no Bridge part beside it, the agent's arguments (a member starts with its team prompt). The rest -
    the options a team chooses itself, VPN profiles in several members, a member's model or mode - is team start's
    own check (team start --dry-run on the board's host), shown as its verdict."""
    node = team_node(board)
    if node is None:
        return []
    found, props = [], node.props
    if not TEAM_NAME.fullmatch(str(props.get("name") or "")):
        found.append(Problem("error", tr("Team: give it a name of 1-20 of a-z, 0-9, '_' and '-', starting with a "
                                         "letter or digit."), node.id))
    if len(team_members(props)) < 2:
        found.append(Problem("error", tr("Team: choose a lead and at least one more member."), node.id))
    workspaces = [n for n in board.included() if n.kind == "workspace"]
    if len(workspaces) > 1:
        found.append(Problem("error", tr("Team: its members share one project folder; connect only one."), node.id))
    if any(str(n.props.get("peer") or "").strip() for n in bridge_nodes(board)):
        found.append(Problem("error", tr("Team: a board with a team makes no bridges (its members are the sessions "
                                         "NAME-AGENT); remove the Bridge part or the Team part."), node.id))
    agent = board.first("agent")
    if agent is not None and str(agent.props.get("arguments") or "").strip():
        found.append(Problem("warning", tr("Team: the agent's arguments are not passed on; each member starts with "
                                           "its team prompt (and its role)."), node.id))
    # The Agent part's effort and thinking go to every member (team start has no option of a member's own for them):
    # a member whose agent does not take them refuses its start (agent_sandbox.check_model_effort, check_show_thinking).
    from . import thinking
    from .guide import AGENT_EFFORTS
    effort = str(agent.props.get("effort") or "").strip() if agent is not None else ""
    refusing = [a for a in team_members(props) if effort and effort not in AGENT_EFFORTS.get(a, ())]
    if refusing:
        found.append(Problem("error", tr("Team: --effort {level} goes to every member, and {agents} take no such "
                                         "level (their start is refused). Set the Agent part's effort back to the "
                                         "agent's default, or choose members that take it.", level=printable(effort),
                                         agents=", ".join(refusing)), node.id))
    shown = agent.props.get("thinking") if agent is not None else None
    silent = [a for a in team_members(props) if shown in thinking.VALUES and not thinking.available(a)]
    if silent:
        found.append(Problem("error", tr("Team: --show-thinking {value} goes to every member, and {agents} have no "
                                         "switch for it (their start is refused). Set Show thinking back to the "
                                         "agent's default.", value=shown, agents=", ".join(silent)), node.id))
    return found

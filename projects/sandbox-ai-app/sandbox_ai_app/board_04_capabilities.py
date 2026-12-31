"""A part of board.py (see BOARD_PARTS: the parts run in its namespace, in order, as if their text stood in it). The launcher's refusals, capabilities and badges, the layout file, bundles and ways to fix."""
from __future__ import annotations


def mcp_limit_problems(sai, node):
    """[Problem] of an MCP node's own limits (props "limits"): each checked by sandbox-ai's own rules (mcp.py's
    checked_limits, the rules of `mcp set` and --mcp-limits); a sandbox-ai without --mcp-limits runs the server with
    its own limits (said)."""
    limits = node.props.get("limits")
    if not isinstance(limits, dict) or not any(str(v).strip() for v in limits.values()):
        return []
    if sai is not None and not launcher_knows(sai, "--mcp-limits"):
        return [Problem("warning", tr("This sandbox-ai has no --mcp-limits: the server runs with its own limits."),
                        node.id)]
    found = []
    for key in LIMIT_KEYS:
        if str(limits.get(key, "")).strip():
            found += _checked(lambda key=key: sai.module("mcp").checked_limits({key: limits[key]}, tr("MCP server")),
                              node) if sai is not None else []
    given = {key: limits[key] for key in ("memory", "tmp") if str(limits.get(key, "")).strip()}
    if not found and "tmp" in given and sai is not None:  # /tmp at most the memory (the server's own where not given)
        defaults = mcp_defaults(sai, (sai.mcp_definitions() if hasattr(sai, "mcp_definitions") else {}).get(
            node.props.get("name"))) if "memory" not in given else None
        memory = given.get("memory") or (defaults or {}).get("memory")
        if memory:
            found += _checked(lambda: sai.module("mcp").check_tmp_fits({"tmp": str(given["tmp"]).lower(),
                                                                       "memory": str(memory).lower()},
                                                                      tr("MCP server")), node)
    return found


MCP_PROBLEMS = re.compile(r"\b\d+ problems with (?:the MCP servers of )?this start\b")
# An image the start needs that is not built on its host (the launcher asks Podman before anything is made).
IMAGE_PROBLEM = re.compile(r"The image of (\S+(?: browser)?) \(\S+\) is not built on this host\b")
MCP_PROBLEM_NAME = re.compile(r"(?:Unknown MCP server: |MCP server |--mcp-(?:limits|mount|env) )([A-Za-z0-9_-]{1,32})")


def missing_workspaces(board):
    """[(node id, folder)] of the board's workspaces (the parts in use, with a folder) that are not there on this
    machine: made at Start or Apply after a yes, or at once with Create now (a start used to end in "[Errno 2] No such
    file or directory" for a project folder not made yet)."""
    found = []
    used = {id(n) for n in board.included()}  # (once: asked for each workspace, every one of the parts was walked again)
    for node in board.of_kind("workspace"):
        path = str(node.props.get("path") or "").strip()
        if not path or id(node) not in used:
            continue
        folder = os.path.expanduser(path)
        if not os.path.isabs(folder):  # (an error of its own: never made below the app's own folder)
            continue
        try:
            there = os.path.isdir(folder)
        except (OSError, ValueError):
            there = False
        if not there and not os.path.lexists(folder):
            found.append((node.id, folder))
    return found


def missing_problems(missing):
    """[Problem] of the folders MISSING (missing_workspaces): a warning on each part - it will be created."""
    return [Problem("warning", tr("The folder {path} does not exist: it will be created (Create now, or at Start or "
                                  "Apply).", path=printable(folder)), node_id) for node_id, folder in missing]


def tool_budget_problems(board, plan):
    """[Problem] of the launcher's dry run PLAN when the board's model would see more MCP tools than its class copes
    with ("mcp_tools": sandbox-ai's mcp_budget count, round 5 of the local-model research): one warning on the LLM part
    with the servers to leave out - never an error, the start goes on; [] otherwise (an older sandbox-ai has none)."""
    from . import model_profile as MP
    text = MP.tool_budget_finding((plan or {}).get("mcp_tools") if isinstance(plan, dict) else None)
    if not text:
        return []
    llm = board.first("llm")
    return [Problem("warning", printable_text(text)[:800], llm.id if llm is not None else None)]


def launcher_problems(board, message):
    """[Problem] of what the launcher's dry run refused about the board's MCP servers, each problem on its own (the
    launcher says all of them at once before anything is made: mcp.start_problems), on the MCP part it is about; []
    when MESSAGE is about something else."""
    lines = [line.strip() for line in str(message or "").splitlines() if line.strip()]
    header = next((index for index, line in enumerate(lines) if MCP_PROBLEMS.search(line)), None)
    if header is not None:
        items = [line[2:].strip() for line in lines[header + 1:] if line.startswith("- ")]
    else:
        last = re.sub(r"^(?:agent-sandbox|sandbox-ai): ", "", lines[-1]) if lines else ""
        items = [last] if MCP_PROBLEM_NAME.match(last) or IMAGE_PROBLEM.match(last) else []
    nodes = {n.props.get("name"): n.id for n in board.of_kind("mcp") if n.props.get("name")}
    agent = board.first("agent")
    found = []
    for item in items[:20]:
        named = MCP_PROBLEM_NAME.match(item)
        node = nodes.get(named.group(1)) if named else agent.id if IMAGE_PROBLEM.match(item) and agent else None
        found.append(Problem("error", printable(item)[:800], node))
    return found


# (The launcher names the image store it looked in - Podman's GraphRoot and the user - since a build by root or another
# user went where the start does not look; never offered for another machine's Podman, "(Podman at URL)": a build here
# would not reach it. A variant several agents have is NAME@AGENT.)
BUILD_OFFER = re.compile(r"is not built on this host(?: \(Podman's image store: [^()\n]{1,600}\))? \(nothing is pulled "
                         r"at a start\): sandbox-ai (build(?: --variant [A-Za-z0-9][A-Za-z0-9_.-]{0,63}"
                         r"(?:@[a-z]{2,16})?| [a-z][a-z0-9-]{0,31}))[ \t]*$", re.M)


# A secret a start names that is not kept yet, as the launcher says it (--api-key, --secret-env, --service, --publish:
# "no secret NAME; keep one with: sandbox-ai secrets set NAME"): only the very same name twice, so that nothing else of
# a message is ever read as a name.
SECRET_OFFER = re.compile(r"no secret ([A-Za-z_][A-Za-z0-9_]{0,63}); keep one with: sandbox-ai secrets set \1(?![A-Za-z0-9_])")


def secret_offers(message):
    """[NAME, ...] of the secrets the launcher's refusal MESSAGE says are not kept yet, each once: the Board offers to
    keep each (a password field, then `sandbox-ai secrets set NAME` with the value on its standard input)."""
    found = []
    for name in SECRET_OFFER.findall(str(message or "")):
        if name not in found:
            found.append(name)
    return found


def build_offers(message):
    """[[build, ...]] of the image builds the launcher's refusal MESSAGE names (`sandbox-ai build AGENT`, `build
    --variant NAME`, `build browser`...), each once: Build now runs them."""
    found = []
    for words in BUILD_OFFER.findall(str(message or "")):
        args = words.split()
        if args not in found:
            found.append(args)
    return found


def mcp_env_problems(sai, node):
    """[Problem] of an MCP node's own variables (props "variables": --mcp-env): each checked by sandbox-ai's own rules
    (mcp.parse_start_env: one line, nothing of a secret's shape or name as a plain value, a secret's name); a
    sandbox-ai without --mcp-env runs the server with its own variables (said)."""
    specs = [spec for spec in node.props.get("variables") or [] if isinstance(spec, str) and spec.strip()]
    if not specs or not node.props.get("name"):
        return []
    if sai is not None and not launcher_knows(sai, "--mcp-env"):
        return [Problem("warning", tr("This sandbox-ai has no --mcp-env: the server runs with its own variables."),
                        node.id)]
    found = []
    for spec in specs:
        found += _checked(lambda spec=spec: sai.module("mcp").parse_start_env(f"{node.props['name']}:{spec}"),
                          node) if sai is not None else []
    return found


def llm_param_problems(sai, board):
    """[Problem] of the LLM node's own parameters (props "params"): each checked against this sandbox-ai's catalogue
    (llm.params_catalogue: the names, types and ranges; whether the server's kind takes one is the launcher's check);
    a sandbox-ai without --llm-param starts with the server's own parameters (said)."""
    node = board.first("llm")
    params = node.props.get("params") if node is not None else None
    if not isinstance(params, dict) or not any(str(v).strip() for v in params.values()):
        return []
    if sai is not None and not launcher_knows(sai, "--llm-param"):
        return [Problem("warning", tr("This sandbox-ai has no --llm-param: the server's own parameters hold."),
                        node.id)]
    catalogue = LP.local_catalogue(sai) if sai is not None else None
    spec = LP.loop_spec(sai) if sai is not None else None
    return [Problem("error", tr("Model parameter {name}: {why}", name=printable(key), why=why), node.id)
            for key, why in LP.board_problems(params, catalogue, spec)]


def _checked(function, node):
    """[Problem] of what sandbox-ai's own check FUNCTION refuses (nothing when this sandbox-ai cannot check)."""
    try:
        function()
    except ValueError as exc:
        return [Problem("error", printable_text(str(exc)), node.id if node is not None else None)]
    except Exception as _exc:  # noqa: BLE001 - an older sandbox-ai without the check: the launcher has the last word
        applog.swallowed("board", "_checked: an older sandbox-ai without the check: the launcher has the last w…", _exc)
    return []


def policy_problems(board, values_, policy):
    """What the administrator's policy refuses, as the launcher would (forbid, backends, allow_within,
    allow_hosts, mcp_network)."""
    found = []
    if not policy:
        return found
    for entry in policy.get("forbid", []):
        option, equals, wanted = str(entry).partition("=")
        value = values_.get(option)
        used = (wanted in [str(v) for v in value] if isinstance(value, list) else str(value) == wanted) if equals \
            else bool(value)
        if option == "--egress-all-allow" and "egress-all" in values_.get("--profile", []):
            used = True
        if used:
            node = board.first(OWNER.get(option, "agent"))
            found.append(Problem("error", tr("The administrator's policy forbids {option}.", option=entry),
                                 node.id if node else None))
    backend_ = values_.get("--backend", "podman")
    if "backends" in policy and backend_ not in policy["backends"]:
        found.append(Problem("error", tr("The administrator's policy allows only these backends: {list}.",
                                         list=", ".join(policy["backends"])),
                             (board.first("engine") or board.first("agent")).id))
    network = board.first("network")
    offline = values_.get("--offline") or "offline" in values_.get("--profile", [])
    required = policy.get("require_vpn")
    if required and not offline:
        node = board.first("vpn") or network
        if not values_.get("--vpn"):
            found.append(Problem("error", tr("The administrator's policy requires a VPN."), node.id if node else None))
        elif isinstance(required, list) and values_.get("--vpn") not in required:
            found.append(Problem("error", tr("The administrator's policy allows only these VPN profiles: {list}.",
                                             list=", ".join(map(str, required))), node.id if node else None))
        elif values_.get("--vpn-check", "stop") != "stop":
            found.append(Problem("error", tr("The administrator's policy requires a VPN: failed checks stop the start."),
                                 node.id if node else None))
    if policy.get("allow_within") is not None:
        ranges = []
        for value in policy["allow_within"]:
            try:
                ranges.append(ipaddress.ip_network(value, strict=False))
            except ValueError:
                pass
        if values_.get("--egress-all-allow") or "egress-all" in values_.get("--profile", []):
            found.append(Problem("error", tr("The administrator's policy has a network ceiling: no egress-all."),
                                 network.id if network else None))
        for option in ("--allow", "--allow-tcp", "--nameserver"):
            for value in values_.get(option, []):
                address = str(value).rsplit(":", 1)[0].strip("[]") if option == "--allow-tcp" else str(value)
                try:
                    net = ipaddress.ip_network(address, strict=False)
                except ValueError:
                    continue
                if not any(net.version == r.version and net.subnet_of(r) for r in ranges):
                    found.append(Problem("error", tr("{value} lies outside the administrator's network ceiling.",
                                                     value=printable(value)), network.id if network else None))
    if "allow_hosts" in policy or policy.get("allow_within") is not None:
        allowed = policy.get("allow_hosts", [])
        for host in _hosts_of(values_):
            if not any(_host_matches(host, p) for p in allowed):
                found.append(Problem("error", tr("The administrator's policy does not list {host} in allow_hosts.",
                                                 host=printable(host)), network.id if network else None))
    return found


def policy_difference(here, there):
    """The sorted keys in which two policies differ (None counts as {}; "version" is no difference), as the launcher
    would apply them: a list is compared as a set (its order does not matter), a key one has and the other lacks
    differs."""
    def norm(value):
        return sorted(map(str, value)) if isinstance(value, list) else value
    here, there = here or {}, there or {}
    return sorted(key for key in (set(here) | set(there)) - {"version"} if norm(here.get(key)) != norm(there.get(key)))


def policy_value_text(policy, key, limit=120):
    """The value of KEY in POLICY as a short text for a tooltip ("not set" without it)."""
    if key not in (policy or {}):
        return tr("not set")
    text = json.dumps(policy[key], sort_keys=True, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit - 1] + "…"


SECRET_NAME = re.compile(r"(?i)(secret|token|passw|pwd|key|credential|cookie|session|auth|private|^aws_|^gh_|"
                         r"^github_|^gitlab_|^openai|^anthropic|^azure|^gcp|^google)")
SENSITIVE_PARTS = {".ssh", ".gnupg", ".aws", ".azure", ".kube", ".docker", ".netrc", ".git-credentials", ".password-store",
                   ".config", ".local", ".mozilla", ".pki", "id_rsa", "id_ed25519", ".vault-token", ".npmrc", ".pypirc"}
CAPABILITIES = ("read", "write", "reach", "secrets", "code")


LAUNCHER_WARNING = re.compile(r"^(?:agent-sandbox|sandbox-ai(?: [a-z-]+)?): warning: (.+)$")


def launcher_warnings(text):
    """[warning] of the launcher's own in TEXT (what a sandbox-ai command said on standard error or output): each
    line "agent-sandbox: warning: ..." (or "sandbox-ai mcp: warning: ..."), without its prefix, each once. A host
    path you chose with a risk (HOME, sandbox-ai's own folders, the launcher's tree, a kernel tree...) is given, and
    such a line says what it means."""
    found = []
    for line in str(text or "").splitlines():
        match = LAUNCHER_WARNING.match(line.strip())
        if match and match.group(1) not in found:
            found.append(match.group(1))
    return found


def path_warnings(warnings):
    """The launcher's WARNINGS (launcher_warnings: English, as the launcher says them), one line each - each names its
    own risk, no preamble before them (user 2026-12-21: short, the problem at a glance); "" without any."""
    if not warnings:
        return ""
    return "\n".join(f"• {printable_text(text)}" for text in warnings)


SYSTEM_TOPS = ("etc", "var", "usr", "boot", "root", "proc", "sys", "dev")  # /NAME: the system's, not a project's


def sensitive(path, launcher=None, host=None, home=None):
    """Why the agent should not see host PATH ("bad"), or a note ("warn"), or None for an ordinary folder.
    The launcher's own private_locations() (its settings, keys and program directories) count when given. A folder
    of another machine (sshfs://...) is a note of its own: the start's host mounts it, the files are that machine's.
    HOST (not this machine): PATH is that host's - judged by its text alone (remote_sensitive), never by this
    machine's disk, links, modes or HOME (class review R1-8)."""
    from . import remote_source
    if remote_source.is_remote(str(path)):
        return "warn", tr("a folder of another machine, mounted with sshfs: its files are that machine's, its traffic "
                          "does not pass the sandbox's proxy")
    if host not in (None, "local"):
        return remote_sensitive(str(path), host, home)
    try:
        # (os.path only: the pathlib objects of every step cost more than the disk look itself - one realpath, one
        # stat; nothing is remembered between calls, so a link or a mode that changed is seen at once)
        given = os.path.expanduser(str(path))
        resolved = os.path.realpath(given if os.path.isabs(given) else os.path.join(os.getcwd(), given))
        try:
            mode = os.stat(resolved).st_mode
        except OSError as _exc:  # (a loop of links is no path; a folder that is not there is judged by its name)
            if _exc.errno == errno.ELOOP:
                raise RuntimeError("Symlink loop") from _exc
            mode = 0
    except (OSError, RuntimeError, ValueError):
        return "warn", tr("a path that cannot be resolved")
    home_text = os.path.expanduser("~")
    if home_text.startswith("~"):
        raise RuntimeError("Could not determine home directory.")  # (as Path.home() says it)
    home = os.path.realpath(home_text)
    if resolved == "/":
        return "bad", tr("the whole file system")
    under_home = home != "/" and resolved.startswith(home + "/")  # (HOME among the folders above it)
    if resolved == home or (home + "/").startswith(resolved.rstrip("/") + "/"):
        return "bad", tr("your HOME: keys, shell start files, every other project")
    private = []
    if launcher is not None and hasattr(launcher, "private_locations"):
        try:
            fixed, program_dirs = launcher.private_locations()
            private = list(fixed) + list(program_dirs)
        except Exception as _exc:  # noqa: BLE001 - the parts below still say enough
            applog.swallowed("board", "sensitive: the parts below still say enough", _exc)
            private = []
    here = Path(resolved) if private else None
    for location in private:
        location = Path(location)
        if here == location or location in here.parents:
            return "bad", tr("settings, keys or programs of the host ({path})", path=printable(location))
        if here in location.parents:
            return "bad", tr("contains {path} (settings, keys or programs of the host)", path=printable(location))
    parts = resolved.split("/")[1:]
    hit = next((part for part in parts if part in SENSITIVE_PARTS), None)
    if hit:
        return "bad", tr("holds {name}: keys or settings", name=printable(hit))
    # A system directory, as whole path components (not /rootfs), and never inside your HOME: root's projects live
    # under /root, a HOME may be under /var (/var/home/USER).
    if parts and parts[0] in SYSTEM_TOPS and not (home == "/" or under_home):
        return "warn", tr("a system folder")
    world = stat.S_ISDIR(mode) and mode & 0o002
    if world or resolved in ("/tmp", "/var/tmp", "/dev/shm"):
        return "warn", tr("a folder every user can write")
    return None


def remote_sensitive(path, host, home=None):
    """sensitive() of PATH on HOST, from its text: ~ is that host's HOME; HOME (that host's, when known) and what holds
    it, the whole file system, a key or settings folder by name, a system folder, a temporary folder every user
    writes. Nothing of this machine is looked at."""
    shown = printable(host)
    if path == "~" or path.startswith("~/"):
        resolved, home_there = "~" + posixpath.normpath(path[1:] or "/").rstrip("/"), "~"
    else:
        resolved = posixpath.normpath(path) if path.startswith("/") else path
        home_there = posixpath.normpath(home) if isinstance(home, str) and home.startswith("/") else None
    if resolved == "/":
        return "bad", tr("the whole file system")
    if home_there and home_there != "/" and (resolved == home_there or (home_there + "/").startswith(
            resolved.rstrip("/") + "/")):
        return "bad", tr("the HOME on {host}: keys, shell start files, every other project", host=shown)
    parts = [part for part in resolved.split("/") if part and part != "~"]
    hit = next((part for part in parts if part in SENSITIVE_PARTS), None)
    if hit:
        return "bad", tr("holds {name}: keys or settings", name=printable(hit))
    under_home = bool(home_there) and resolved.startswith(home_there + "/")
    if resolved.startswith("/") and parts and parts[0] in SYSTEM_TOPS and not under_home:
        return "warn", tr("a system folder")
    if resolved in ("/tmp", "/var/tmp", "/dev/shm"):
        return "warn", tr("a folder every user can write")
    return None


def _network_level(value):
    """("bad"|"warn", why) of an address or network the agent may reach."""
    try:
        net = ipaddress.ip_network(str(value).strip("[]"), strict=False)
    except ValueError:
        return "warn", tr("not an address")
    if net.is_loopback:
        return "bad", tr("this host's loopback")
    # (100.64.0.0/10, the shared address space of carrier-grade NAT and Tailscale: neither private nor global in Python -
    # a VPN's address was "a public address", its whole /10 "a large part of the internet")
    shared = net.version == 4 and net.subnet_of(ipaddress.ip_network("100.64.0.0/10"))
    if net.is_private or net.is_link_local or net.is_reserved or shared:
        return "bad", tr("an internal network (LAN, VPN, containers)")
    if net.prefixlen < (16 if net.version == 4 else 32):
        return "bad", tr("a large part of the internet")
    return "warn", tr("a public address")


@dataclass
class Capability:
    area: str  # read, write, reach, secrets, code
    level: str  # bad, warn, ok, info
    text: str
    node: int | None = None
    cost: int = 0


def capabilities(board, launcher=None, definitions=None, bases=None, host=None, home=None):
    """What the agent of BOARD can READ and WRITE on the host, REACH on the network, which SECRETS it holds and
    which CODE from outside it runs - each with a level and the points it costs the score. DEFINITIONS:
    {name: MCP server definition} for servers defined outside the board (mcp.json). BASES: {variant: your image it is
    built on} of the image variants (when known). HOST (another machine the board starts on) and its HOME (when
    known): its folders are judged as that host's (sensitive)."""
    agent, values_, _ = values(board)
    found = []

    def add(area, level, text, node=None, cost=0):
        found.append(Capability(area, level, text, node.id if node is not None else None, cost))

    verdicts = {}  # {path: sensitive()} of this look: a writable folder is judged once for READ and WRITE (each
    # judgement resolves the path on disk, every step of the board: a few lstat calls per folder)

    def verdict_of(path):
        key = str(path)
        if key not in verdicts:
            verdicts[key] = sensitive(path, launcher, host, home)
        return verdicts[key]

    def folder(area, path, writable, node, how):
        """One entry per area; a writable folder costs its points once, in the WRITE area."""
        verdict = verdict_of(path)
        mode = tr("writable") if writable else tr("read-only")
        label = tr("{how}: {path} ({mode})", how=how, path=printable(path), mode=mode)
        counted = area == "write" or not writable
        if verdict and verdict[0] == "bad":
            add(area, "bad", f"{label} - {verdict[1]}", node, (30 if writable else 20) if counted else 0)
        elif verdict:
            add(area, "warn", f"{label} - {verdict[1]}", node, (8 if writable else 4) if counted else 0)
        else:
            extra = writable and how != tr("Workspace")
            add(area, "warn" if extra else "info", label, node, 5 if extra and counted else 0)
    readonly = bool(values_.get("--workspace-ro"))
    for node in board.included():
        if node.kind == "workspace" and str(node.props.get("path", "")).strip():
            for area in ("read", "write") if not readonly else ("read",):
                folder(area, node.props["path"], not readonly, node, tr("Workspace"))
        elif node.kind == "mount" and node.props.get("source"):
            writable = node.props.get("mode") == "rw"
            for area in ("read", "write") if writable else ("read",):
                folder(area, node.props["source"], writable, node, tr("Mount"))
    home = board.first("home")
    if values_.get("--state-dir"):
        folder("write", values_["--state-dir"], True, home, tr("HOME kept in"))
    for value in values_.get("--copy", []):
        source = str(value).rsplit(":", 1)[0]
        level = "bad" if verdict_of(source) else "warn"
        add("secrets", level, tr("File copied into HOME: {path}", path=printable(source)), home, 8)
    kits = board.first("kits")
    for value in values_.get("--kit-dir", []):
        add("code", "warn", tr("Kit copied into HOME from {path} (its files run inside)", path=printable(value)), kits, 5)
    # where it can go
    network = board.first("network")
    profiles = values_.get("--profile", [])
    offline = values_.get("--offline") or "offline" in profiles
    if offline:
        add("reach", "ok", tr("Offline: no network at all"), network)
    else:
        if values_.get("--egress-all-allow") or "egress-all" in profiles:
            add("reach", "bad", tr("Egress-all: every outbound destination"), network, 40)
        if not values_.get("--no-provider-defaults"):
            add("reach", "info", tr("The agent's own provider"), network)
        if values_.get("--frontier") or "frontier" in profiles or "development" in profiles:
            add("reach", "warn", tr("The OpenAI and Anthropic APIs (any account: a way out for data)"), network, 3)
        presets = [o[len("--allow-"):] for o in PRESET_OPTIONS if values_.get(o)]
        presets += ["pypi", "github"] if "development" in profiles else []
        for name in dict.fromkeys(presets):
            add("reach", "info", tr("Preset {name} (HTTPS)", name=name), network, 1)
        for host in values_.get("--allow-host", []):
            if "*" in str(host):
                add("reach", "bad", tr("Every host matching {host}", host=printable(host)), network, 15)
            else:
                add("reach", "info", tr("{host} (HTTPS)", host=printable(host)), network, 1)
        for value in values_.get("--allow-domain", []):
            add("reach", "bad", tr("{domain} and every host below it", domain=printable(_domain(value))), network, 15)
        for value in values_.get("--allow-shared-wildcard", []):
            add("reach", "bad", tr("Every host matching {host}, below a shared service: any server anyone rents "
                                   "there", host=printable(value)), network, 25)
        for port in values_.get("--allow-host-port", []):
            ssh = str(port) == "22"
            add("reach", "bad" if ssh else "warn",
                tr("Port {port} on this host's loopback{ssh}", port=printable(port),
                   ssh=tr(" (SSH into the host)") if ssh else ""), network, 15 if ssh else 8)
        for value in values_.get("--allow-tcp", []):
            address = str(value).rsplit(":", 1)[0]
            level, why = _network_level(address)
            add("reach", level, tr("TCP {target}: {why}", target=printable(value), why=why), network,
                10 if level == "bad" else 4)
        for value in values_.get("--allow", []):
            level, why = _network_level(value)
            add("reach", level, tr("Every port and protocol to {value}: {why}", value=printable(value), why=why),
                network, 15 if level == "bad" else 6)
        if values_.get("--dns") or values_.get("--nameserver"):
            add("reach", "warn", tr("Real DNS lookups (a way out for small amounts of data)"), network, 3)
        if values_.get("--network") or values_.get("--ip") or values_.get("--ip6"):
            add("reach", "warn", tr("A Podman network of its own: {name}", name=printable(values_.get("--network", ""))),
                network, 5)
    proxy = board.first("proxy")
    proxy_on = not values_.get("--no-proxy") and not offline
    if values_.get("--no-proxy") and not offline:
        add("reach", "bad", tr("No connection proxy: no connection log, pushes checked only by the hooks"), proxy, 25)
    elif proxy_on:
        add("reach", "ok", tr("Connection proxy: TLS inspected, every request logged"), proxy)
    for host in values_.get("--no-inspect", []):
        add("reach", "warn", tr("TLS not inspected for {host}", host=printable(host)), proxy, 5)
    for value in values_.get("--upstream-ca", []):
        add("reach", "ok", tr("{host}: its certificate is checked against a CA of yours",
                              host=printable(str(value).partition("=")[0])), proxy)
    if values_.get("--allow-http"):
        add("reach", "ok", tr("Requests narrowed per host ({count} rules)", count=len(values_["--allow-http"])), proxy)
    if values_.get("--privacy-check") == "off":
        add("reach", "bad", tr("Privacy check off: pushes and SSH are not checked"), proxy, 15)
    if values_.get("--llm"):
        add("reach", "info", tr("LLM server {name}: its address and port only", name=printable(values_["--llm"])),
            board.first("llm"), 1)
    approvals = board.first("approvals")
    rulesets = len(values_.get("--rules", [])) + (1 if approvals is not None and
                                                    isinstance(approvals.props.get("rules"), dict) else 0)
    if rulesets:
        add("reach", "ok", tr("Rulesets allow, ask or deny each request and tool call ({count})", count=rulesets),
            approvals)
    if values_.get("--ask") == "off" and not offline:
        add("reach", "info", tr("Nothing is asked: what the options do not allow is refused"), board.first("approvals"))
    if values_.get("--ask") == "allow" and proxy_on:
        # Every question answered yes at once (sandbox-ai 0.1.80): any destination is reached, logged all the same.
        add("reach", "bad", tr("Nothing is asked: every question is allowed at once, so any destination can be "
                               "reached (each one logged)"), board.first("approvals"), 30)
    # secrets
    agent_node, git = board.first("agent"), board.first("git")
    for value in values_.get("--secret-env", []):
        add("secrets", "warn", tr("Secret {name} as a variable", name=printable(value)), agent_node, 8)
    for name in values_.get("--env", []):
        if SECRET_NAME.search(str(name)):
            add("secrets", "bad", tr("Host variable {name} (looks like a secret)", name=printable(name)), agent_node, 10)
        else:
            add("secrets", "info", tr("Host variable {name}", name=printable(name)), agent_node, 1)
    if values_.get("--copy-auth"):
        add("secrets", "warn", tr("The agent's login is copied in"), home, 5)
    if values_.get("--auth-file"):
        add("secrets", "warn", tr("Login file {path}", path=printable(values_["--auth-file"])), home, 8)
    if values_.get("--auth-from-session"):
        add("secrets", "warn", tr("The login of the session {name} is copied into the sandbox",
                                  name=printable(values_["--auth-from-session"])), home, 5)
    if values_.get("--import-codex-auth"):
        add("secrets", "warn", tr("Codex login imported from {path}", path=printable(values_["--import-codex-auth"])),
            home, 5)
    tokens = [v for o in ("--git-token-env", "--git-token-file", "--git-token-secret") for v in values_.get(o, [])]
    if tokens and not values_.get("--token-proxy"):
        for value in tokens:
            add("secrets", "warn", tr("Git token visible to the agent: {server} (the token proxy keeps it out)",
                                      server=printable(str(value).partition("=")[0])), git, 15)
    elif tokens:
        add("secrets", "ok", tr("Git tokens only in the proxy: the agent never sees them"), git)
    elif values_.get("--token-proxy"):
        add("secrets", "info", tr("Token proxy ready: tokens you add stay out of the sandbox"), git)
    if values_.get("--git-credentials"):
        add("secrets", "bad", tr("Every login in {path} is visible to the agent",
                                 path=printable(values_["--git-credentials"])), git, 15)
    # code from outside, display, devices
    engine = board.first("engine")
    image = values_.get("--image")
    if image and not re.fullmatch(rf"localhost/{re.escape(agent)}-sandbox(:[A-Za-z0-9._-]+)?", str(image)):
        add("code", "bad", tr("Image {image}: everything in the sandbox comes from it", image=printable(image)),
            engine, 15)
    if values_.get("--image-variant"):
        base = (bases or {}).get(values_["--image-variant"])
        if base:
            # The sandbox's own supervisor (firewall, proxy, approvals) runs from that image's programs.
            add("code", "bad", tr("Image variant {name} is built on your image {base}, UNCHECKED: the sandbox's own "
                                  "firewall, proxy and approvals run from that image's programs",
                                  name=printable(values_["--image-variant"]), base=printable(base)), engine, 20)
        else:
            add("code", "warn", tr("Image variant {name}: built from your extension of the image",
                                   name=printable(values_["--image-variant"])), engine, 5)
    if values_.get("--binary"):
        verdict = verdict_of(values_["--binary"])
        add("code", "bad", tr("Agent program {path}{why}", path=printable(values_["--binary"]),
                              why=f" - {verdict[1]}" if verdict else ""), engine, 15)
    for value in values_.get("--runtime", []):
        add("code", "warn", tr("Runtime folder {path} (read-only, runs inside)", path=printable(value)), engine, 8)
    if values_.get("--nested-containers"):
        # Its network stays the sandbox's (the containers' connections pass the firewall and the proxy); what weakens
        # is the kernel within reach: user namespaces of its own, mounts and more system calls.
        add("code", "warn", tr("Nested containers: the agent is root of a user namespace of its own and runs "
                               "containers (more of your host's kernel within reach)"), engine, 10)
    if values_.get("--podman-url"):
        add("code", "warn", tr("Another Podman service: {url}", url=printable(values_["--podman-url"])), engine, 10)
    display = board.first("display")
    if values_.get("--gui-vnc"):
        add("write", "warn", tr("VNC socket in {path}: whoever reaches it sees and controls the display",
                                path=printable(values_["--gui-vnc"])), display, 5)
    if values_.get("--gui-wayland"):
        add("read", "bad", tr("The host's Wayland socket weakens the isolation"), display, 15)
    browser = board.first("browser")
    if browser is not None and values_.get("--browser") == "torbrowser":
        # Its own way past the connection proxy, said where the risks are listed (as --no-proxy is).
        add("reach", "warn", tr("Tor Browser goes straight to Tor's SocksPort, past the connection proxy: what passes "
                               "it is not inspected, and the allow-list, the DNS blocklists, the secret guard and the privacy "
                               "check of uploads do not apply to it"), browser, 5)
    if browser is not None and values_.get("--browser"):
        control = values_.get("--browser-control") or "human"
        if control in ("agent", "both"):
            add("code", "warn", tr("The agent drives the browser (its control port 127.0.0.1:9222 in the pod)") +
                ("; " + tr("whatever you sign in to there, the agent can use") if control == "both" else ""),
                browser, 8 if control == "both" else 5)
            if values_.get("--browser") == "torbrowser":  # (a note, no gate: the user's rule)
                add("reach", "warn", tr("The agent drives Tor Browser: it is not inspected by the connection proxy "
                                        "at all - the allow-list, the DNS blocklists, the secret guard, canaries, the "
                                        "privacy check and approvals do not apply - it can change its settings, and "
                                        "sites can tell it is driven"), browser, 8)
        profile = str(values_.get("--browser-profile") or "fresh")
        if profile not in ("fresh", "session"):
            add("write", "warn", tr("The browser keeps its profile (logins, cookies) in {path}", path=printable(profile)),
                browser, 3)
    cairn = board.first("cairn")
    if cairn is not None and values_.get("--cairn"):
        # Cairn hands out tasks on its own, and its workers run without their own questions (Cairn's flags).
        add("code", "warn", tr("Cairn starts the session's agents as its workers on its own, without their approval "
                               "prompts (the sandbox stays in force); every task spends your models' usage"), cairn, 5)
    artex = board.first("artex")
    if artex is not None and values_.get("--artex"):
        # ARTEX's own agents run shell commands, scanners and a browser without asking (its design).
        add("code", "warn", tr("ARTEX's own agents run shell commands, scanners and a browser without asking; its "
                               "targets are only what the allow-list opens"), artex, 5)
    devices = board.first("devices")
    for value in values_.get("--device", []):
        add("read", "bad", tr("Host device {path}", path=printable(value)), devices, 15)
    if values_.get("--gpu"):
        add("read", "warn", tr("GPU devices ({kind})", kind=printable(values_["--gpu"])), devices, 10)
    toolchains = board.first("toolchains")
    for value in values_.get("--toolchain", []):
        # Signed code the agent runs in the sandbox, read-only; its registries are opened unless the part says not to.
        add("code", "info", tr("Toolchain {name}: mounted read-only, its registries stay closed", name=printable(value))
            if values_.get("--toolchain-offline") else
            tr("Toolchain {name}: mounted read-only, its package registries are opened", name=printable(value)),
            toolchains, 2)
    if values_.get("--dangerously-skip-permissions"):
        add("code", "info", tr("The agent runs without its own approval prompts (the sandbox stays in force)"),
            agent_node, 3)
    for value in values_.get("--hermes-enable", []):
        # Hermes' features each open their own hosts (hermes.py): a messaging platform reaches the agent from outside.
        level = "warn" if str(value).startswith("gateway:") else "info"
        add("reach", level, tr("Hermes: {features} turned on (their hosts open)", features=printable(value)),
            agent_node, 5 if level == "warn" else 2)
    for value in values_.get("--qwen-enable", []):
        # Qwen Code's features each open their own hosts (qwen.py); its telemetry is never one of them.
        add("reach", "info", tr("Qwen Code: {features} turned on (their hosts open)", features=printable(value)),
            agent_node, 2)
    for value in values_.get("--goose-enable", []):
        # Goose's features each open their own hosts (goose.py); its gateway reaches the agent from outside, its
        # scheduler runs recipes on its own. Its telemetry is never one of them.
        level = "warn" if str(value).startswith(("gateway:", "scheduler")) else "info"
        add("reach", level, tr("Goose: {features} turned on (their hosts open)", features=printable(value)),
            agent_node, 5 if level == "warn" else 2)
    for value in values_.get("--openhands-enable", []):
        # OpenHands' features each open their own hosts (openhands.py); its automation backend runs automations on its
        # own. Its telemetry is never one of them.
        level = "warn" if "automations" in str(value) else "info"
        add("reach", level, tr("OpenHands: {features} turned on (their hosts open)", features=printable(value)),
            agent_node, 5 if level == "warn" else 2)
    for value in values_.get("--nanobot-enable", []):
        # nanobot's features each open their own hosts (nanobot.py); its Telegram channel reaches the agent from
        # outside, its scheduler runs turns on its own. Its telemetry is never one of them.
        level = "warn" if str(value).startswith(("gateway:", "scheduler")) else "info"
        add("reach", level, tr("nanobot: {features} turned on (their hosts open)", features=printable(value)),
            agent_node, 5 if level == "warn" else 2)
    for value in values_.get("--letta-enable", []):
        # Letta Code's features each open their own hosts (letta.py); cloud puts its memory in Letta Cloud. Its
        # telemetry is never one of them.
        level = "warn" if "cloud" in str(value).split(",") else "info"
        add("reach", level, tr("Letta Code: {features} turned on (their hosts open)", features=printable(value)),
            agent_node, 5 if level == "warn" else 2)
    for value in values_.get("--opencode2-enable", []):
        # OpenCode 2's features each open their own hosts (opencode2.py); plugins install code from npm at run time.
        # Its telemetry is never one of them.
        level = "warn" if "plugins" in str(value).split(",") else "info"
        add("reach", level, tr("OpenCode 2: {features} turned on (their hosts open)", features=printable(value)),
            agent_node, 5 if level == "warn" else 2)
    for value in values_.get("--pi-enable", []):
        # Pi's features each open their own hosts (pi.py); packages installs code from npm and GitHub that runs in
        # the sandbox, share uploads the session. Its telemetry is never one of them.
        level = "warn" if {"packages", "share"} & set(str(value).split(",")) else "info"
        add("reach", level, tr("Pi: {features} turned on (their hosts open)", features=printable(value)),
            agent_node, 5 if level == "warn" else 2)
    for value in values_.get("--omp-enable", []):
        # oh-my-pi's features each open their own hosts (omp.py); packages installs code from npm and GitHub that
        # runs in the sandbox, collab shares the session. Its telemetry is never one of them.
        level = "warn" if {"packages", "collab"} & set(str(value).split(",")) else "info"
        add("reach", level, tr("oh-my-pi: {features} turned on (their hosts open)", features=printable(value)),
            agent_node, 5 if level == "warn" else 2)
    for value in values_.get("--vibe-enable", []):
        # Mistral Vibe's features each open their own hosts (vibe.py); account lets the Mistral account's lookups and
        # sign-in through, connectors Mistral's web search. Its telemetry is never one of them.
        level = "warn" if {"account", "connectors"} & set(str(value).split(",")) else "info"
        add("reach", level, tr("Mistral Vibe: {features} turned on (their hosts open)", features=printable(value)),
            agent_node, 5 if level == "warn" else 2)
    for value in values_.get("--zcode-enable", []):
        # ZCode's features each open their own hosts (zcode.py); account lets the Z.ai account's sign-in and lookups
        # through, packages installs plugins from GitHub and npm that run in the sandbox. Its telemetry is never one
        # of them.
        level = "warn" if {"account", "packages"} & set(str(value).split(",")) else "info"
        add("reach", level, tr("ZCode: {features} turned on (their hosts open)", features=printable(value)),
            agent_node, 5 if level == "warn" else 2)
    # Services: containers of images nobody reviewed, beside the agent (on its network, behind its firewall)
    for node in board.included():
        if node.kind != "service" or not node.props.get("name"):
            continue
        add("code", "warn", tr("Service {name}: the image {image} is UNCHECKED (nobody reviewed it); it runs beside the "
                               "agent, behind the sandbox's firewall and proxy",
                               name=printable(node.props["name"]), image=printable(node.props.get("image") or "?")),
            node, 5)
        if node.props.get("read_only") is False:
            add("code", "warn", tr("Service {name}: a writable root file system", name=printable(node.props["name"])),
                node, 2)
        for entry in node.props.get("secrets") or []:
            add("secrets", "warn", tr("Secret {secret} given to the service {name}", secret=printable(
                entry.get("secret") or entry.get("name")), name=printable(node.props["name"])), node, 2)
    # Session bridges: another running session reaches this one or is reached (its data can flow either way)
    for node in bridge_nodes(board):
        peer = printable(node.props.get("peer") or "?")
        caps = printable(",".join(bridge_caps(node.props, strict=False)) or "-")
        text = tr("Bridge: it may reach the session {peer} ({caps})", peer=peer, caps=caps) \
            if node.props.get("direction", "out") == "out" else \
            tr("Bridge: the session {peer} may reach it ({caps})", peer=peer, caps=caps)
        add("reach", "warn", text + ("; " + tr("both ways") if node.props.get("both") else ""), node, 5)
    # A team: the board's sandbox once per member, all on one project folder
    team = team_node(board)
    if team is not None and len(team_members(team.props)) > 1:
        add("reach", "info", tr("Team {name}: {count} sandboxes of these settings ({members}) on one project folder; "
                                "nothing keeps two of them from changing the same file", name=printable(
                                    team.props.get("name") or "?"), count=len(team_members(team.props)),
                                members=", ".join(team_members(team.props))), team, 0)
    # MCP servers: their folders and network count for the agent that uses them
    for node in board.included():
        if node.kind != "mcp":
            continue
        name = node.props.get("name", "")
        definition = node.props.get("definition") or (definitions or {}).get(name)
        if not isinstance(definition, dict):
            continue
        how = tr("MCP server {name}", name=printable(name))
        reaches, hosts, vpn = server_network(definition)
        if reaches:
            hosts = ", ".join(hosts) or tr("every destination")
            if vpn:
                add("reach", "warn", tr("{how} reaches the network through the VPN {vpn}: {hosts}", how=how,
                                        vpn=printable(vpn), hosts=printable(hosts)), node, 5)
            else:
                add("reach", "warn", tr("{how} reaches the network: {hosts}", how=how, hosts=printable(hosts)), node, 5)
        for mount in definition.get("mounts", []):
            if isinstance(mount, dict) and mount.get("host") == WORKSPACE_FOLDER:
                # the start's workspace (bound at each start): the board's own workspace, said as such
                add("read", "info", tr("{how}: the start's workspace at {target} ({mode})", how=how,
                                       target=printable(str(mount.get("target"))),
                                       mode=tr("writable") if mount.get("mode") == "rw" else tr("read-only")), node, 0)
            elif isinstance(mount, dict) and mount.get("host"):
                writable = mount.get("mode") == "rw"
                for area in ("read", "write") if writable else ("read",):
                    folder(area, mount["host"], writable, node, how)
        if definition.get("command") and not definition.get("image"):
            add("code", "warn", tr("{how} runs {command} in a sandbox of its own", how=how,
                                   command=printable(" ".join(map(str, definition["command"])))), node, 5)
    return found


def badges(board, policy=None, launcher=None, definitions=None, bases=None, host=None, home=None):
    """(score 0..100, [Badge]) from capabilities() (what weakens the sandbox and what keeps it tight) and the
    administrator's policy. BASES, HOST, HOME: see capabilities()."""
    found = [Badge(c.level, c.text, c.node, c.cost) for c in capabilities(board, launcher, definitions, bases, host,
                                                                              home)]
    _, values_, _ = values(board)
    for problem in policy_problems(board, values_, policy or {}):
        found.append(Badge("bad", problem.text, problem.node, 0))
    score = max(0, min(100, 100 - sum(b.cost for b in found)))
    return score, found


def panels(board, launcher=None, definitions=None, bases=None, host=None, home=None):
    """{area: [Capability]} for the panels beside the graph: READ, WRITE, REACH, SECRETS, CODE."""
    found = {area: [] for area in CAPABILITIES}
    for item in capabilities(board, launcher, definitions, bases, host, home):
        found[item.area].append(item)
    return found


def server_network(definition):
    """(reaches the network, [what it reaches], VPN profile or None) of an MCP server's DEFINITION: an image's
    network and hosts, or the launcher options of a server with a command (no network unless they allow it)."""
    if "image" in definition:
        return (backend.mcp_network(definition.get("network", "none")) != "none",
                [str(h) for h in definition.get("hosts", [])],
                definition.get("vpn"))
    options, reached, vpn, everything = [str(o) for o in definition.get("options", [])], [], None, False
    for index, option in enumerate(options):
        value = options[index + 1] if index + 1 < len(options) else ""
        if option in PRESET_OPTIONS:
            reached.append(option[len("--allow-"):])
        elif option in ("--allow-host", "--allow-shared-wildcard", "--allow", "--allow-net", "--allow-tcp"):
            reached.append(value)
        elif option == "--allow-domain":
            reached.append(f"{_domain(value)}, *.{_domain(value)}")
        elif option == "--allow-host-port":
            reached.append(f"localhost:{value}")
        elif option == "--egress-all-allow" or (option == "--profile" and value == "egress-all"):
            everything = True
        elif option == "--profile" and value in ("development", "frontier"):
            reached.append(value)
        elif option == "--vpn":
            vpn = value
    if everything:
        reached = []
    return everything or bool(reached), reached, vpn


def mcp_summary(definition):
    """[(label, value)] of an MCP server's definition, for its node: what runs, its network and folders."""
    if not isinstance(definition, dict):
        return [(tr("Definition"), tr("not defined: add it on the MCP servers page"))]
    runs = definition.get("image") or " ".join(map(str, definition.get("command", []))) or "?"
    workspace = tr("the start's workspace")
    mounts = [f"{workspace if m.get('host') == WORKSPACE_FOLDER else m.get('host', '?')} → "
              f"{m.get('target', '?')} ({m.get('mode', 'ro')})" for m in definition.get("mounts", []) if isinstance(m, dict)]
    network = backend.mcp_network_word(backend.mcp_network_of(definition))  # (offline, egress-all, session, allowlist, lan)
    if "image" not in definition:
        reaches, hosts, _ = server_network(definition)
        network = (", ".join(hosts) or tr("every destination")) if reaches else "offline"
    rows = [(tr("Runs"), printable(runs)), (tr("Network"), printable(network))]
    if backend.is_burp(definition):
        # Burp Suite: host mode (your Burp, reached from this host) or container mode (your jar), Community or Pro
        rows.insert(0, (tr("Burp"), backend.burp_text(definition)))
        if "endpoint" in definition:
            rows[1] = (tr("Runs"), tr("your Burp on this host, reached at {endpoint}",
                                      endpoint=printable(str(definition["endpoint"]))))
    elif backend.is_remote_server(definition):
        # hosted on the internet: the relay on that host reaches it, with your OAuth login (sandbox-ai mcp login)
        rows[0] = (tr("Runs"), backend.remote_text(definition))
        rows[1] = (tr("Network"), tr("none of its own: the relay reaches {url}",
                                     url=printable(str(definition["remote"]["url"]))))
    elif backend.is_endpoint_server(definition):
        # x64dbg in your Windows VM (an endpoint entry): reached by the relay at its address there
        rows.insert(0, (tr("MCP server"), backend.endpoint_text(definition)))
        rows[1] = (tr("Runs"), tr("on a machine of yours, reached at {endpoint}",
                                  endpoint=printable(str(definition["endpoint"]))))
    if server_network(definition)[2]:
        rows.append((tr("VPN"), printable(server_network(definition)[2])))
    if definition.get("hosts"):
        rows.append((tr("Hosts"), printable(", ".join(map(str, definition["hosts"])))))
    rows.append((tr("Folders"), printable("; ".join(mounts)) if mounts else tr("none")))
    return rows


def mcp_defaults(sai, definition):
    """{memory, cpus, pids} server DEFINITION runs with unless a board asks for others (sandbox-ai's own
    mcp.default_limits), or None (not defined here, a helper, or a sandbox-ai that cannot say)."""
    if not isinstance(definition, dict) or sai is None:
        return None
    try:
        return sai.module("mcp").default_limits(definition)
    except Exception as _exc:  # noqa: BLE001 - an older sandbox-ai without limits per server
        applog.swallowed("board", "mcp_defaults: an older sandbox-ai without limits per server", _exc)
        return None


def with_backend(board, name):
    """BOARD started with the default backend NAME of the settings (podman is the launcher's own default)."""
    if name and name != "podman":
        engine = board.first("engine") or board.add("engine")
        engine.props.setdefault("--backend", name)
    return board


# -- templates: the presets of sandbox_ai_app/presets.py --

def template(sai, name, directory=None, agent=None, values=None):
    """The board of preset NAME for the project DIRECTORY (see presets.build)."""
    from . import presets
    return presets.build(sai, presets.find(name), directory, agent=agent, values=values)


# -- the layout file next to the project file --

def layout_path(directory):
    return os.path.join(str(directory), LAYOUT_NAME)


def read_layout(directory):
    """The positions saved for the project in DIRECTORY ({} without, or when the file is not a small regular
    JSON file: the folder is the agent's to write, so it is read as untrusted data)."""
    path = layout_path(directory)
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0))
    except OSError:
        return {}
    try:
        import stat as stat_
        if not stat_.S_ISREG(os.fstat(fd).st_mode):
            return {}
        data = os.read(fd, LAYOUT_LIMIT + 1)
    finally:
        os.close(fd)
    if len(data) > LAYOUT_LIMIT:
        return {}
    try:
        layout = json.loads(data.decode("utf-8"))
    except (ValueError, UnicodeDecodeError, RecursionError):
        return {}
    return layout if isinstance(layout, dict) else {}


def write_layout(directory, board):
    """Save the positions next to the project file (never through a link: a new file renamed over it)."""
    import secrets as secrets_
    path = layout_path(directory)
    temporary = f"{path}.{os.getpid()}-{secrets_.token_hex(4)}.tmp"
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0), 0o644)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(board.positions(), stream, indent=1)
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    return path


# -- a board as one self-sufficient file (sandbox-ai board export|import) --

BUNDLE_APP_KINDS = ("bridge", "team")  # parts of the app alone (no launcher option): carried by the board's state


def bundle_document(sai, board, name):
    """The board file `sandbox-ai board export --board -` reads ("sandbox-ai-board", version 1): the board's start as
    the launcher takes it (the project file's own keys as options, every workspace), the project's own MCP servers and
    ruleset, and the board itself (its parts, places, labels, bridges and team: Board.state())."""
    agent, _, agent_args = values(board, sai)
    options = [*document_argv(board), *to_argv(sai, board)]
    project = {}
    rules = project_rules(board)
    if rules is not None:
        project["rules"] = json.loads(json.dumps(rules))
    servers = {n.props["name"]: n.props["definition"] for n in board.included() if n.kind == "mcp"
               and n.props.get("project") and n.props.get("name") and isinstance(n.props.get("definition"), dict)}
    if servers:
        project["mcp_servers"] = json.loads(json.dumps(servers))
    if isinstance(board.document_extra.get("description"), str) and board.document_extra["description"]:
        project["description"] = board.document_extra["description"]
    return {"schema": "sandbox-ai-board", "version": 1, "name": str(name or "board")[:80], "agent": agent,
            "options": options, "agent_args": agent_args, "project": project, "state": board.state()}


def imported_board(sai, document):
    """The board of an imported board file (`sandbox-ai board import` wrote it): made from its start as the launcher
    takes it (from_argv: it means exactly that command line), with the places, labels, bridges and team of the board
    it came from (its state, data: read through Board.checked's rules, a part that does not fit left out). (board,
    the main workspace or None)."""
    options = [str(v) for v in document.get("options", []) if isinstance(v, str)]
    arguments = [str(v) for v in document.get("agent_args", []) if isinstance(v, str)]
    board = from_argv(sai, str(document.get("agent") or "claude"), options, arguments)
    state = document.get("state")
    old = None
    if isinstance(state, dict):
        try:
            old = Board.from_state(state)
        except (KeyError, TypeError, ValueError, AttributeError):
            old = None
    if old is not None:
        # The state is the bundle's - another machine's file, which anyone may have made or edited: a part of it is
        # used only when it is a part of this app at a place a board has (finite numbers), and a Bridge or Team part
        # only when a board can show and use its settings (Board.part_problem). Taken as they came, a place that was
        # a text or a setting named as one of Board.add's own arguments raised while the board was shown: the import
        # written, the Board left with half a scene.
        def number(value):
            return type(value) in (int, float) and value == value and abs(value) < 1e6
        sound = [node for node in old.nodes if node.kind in KINDS and isinstance(node.props, dict)
                 and number(node.x) and number(node.y)]
        board.place({"version": 1, "nodes": {node.key(): [node.x, node.y] for node in sound}})
        board.labels = {k: list(v) for k, v in old.labels.items()}
        agent, before = board.first("agent"), old.first("agent")
        for node in sound:
            if node.kind not in BUNDLE_APP_KINDS or (KINDS[node.kind].single and board.first(node.kind) is not None) \
                    or Board.part_problem(node.kind, node.props, sai) is not None:
                continue
            added = board.add(node.kind, connect=False)
            added.props = json.loads(json.dumps(node.props))  # (never as Board.add's own arguments)
            added.x, added.y = float(node.x), float(node.y)
            try:
                connected = before is not None and (before.id, node.id) in old.edges
            except TypeError:  # (an id that is no number: it names no connection)
                connected = False
            if connected and agent is not None:
                board.connect(agent.id, added.id)
    workspace = board.first("workspace")
    return board, (str(workspace.props.get("path")) if workspace is not None and workspace.props.get("path") else None)


def refusal_ways(fixes):
    """The ways out of a launcher's refusal a Board offers (FIXES: backend.Refusal's): its ways to start - a change of
    the start's options the page applies (offered, with "options") - and the ways that are yours to take beside them
    (manual answers of the same question: the hosts named one by one), in the launcher's order."""
    # (not the launcher's "start without --no-config" for a server of the project file: a board start reads that
    # file itself where the board's MCP parts are the project's own - adopt_project_servers, Apply)
    offered = [way for way in fixes if way.get("verdict") == "offered" and way.get("options")
               and way.get("kind") != "project"]
    choices = {way.get("choice") for way in offered if way.get("choice")}
    return [way for way in fixes if way in offered or (way.get("verdict") == "manual" and way.get("choice")
                                                        and way.get("choice") in choices)]


def way_options(way):
    """The launcher options a way out WAY is about: those it adds, takes out, or (a way that is yours to take) the
    options its words name."""
    options = way.get("options") or {}
    named = [*options.get("flags", []), *options.get("remove", []),
             *[word for word in options.get("add", []) if str(word).startswith("--")]]
    if not named:
        named = re.findall(r"--[a-z][a-z0-9-]+", str(way.get("why") or way.get("text") or ""))
    return list(dict.fromkeys(named))


def parts_of_options(board, options):
    """The titles of the parts of BOARD's kinds that hold OPTIONS, with those options: ["Network (--dns)", ...] - what
    a refusal is about, named as the Board shows it."""
    found = {}
    for option in options:
        for kind in KINDS.values():
            if option in kind.options:
                found.setdefault(kind.key, []).append(option)
                break
    return [tr("{part} ({options})", part=tr(KINDS[name].title),
               options=", ".join(sorted(set(names), key=KINDS[name].options.index)))
            for name, names in found.items()]

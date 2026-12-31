"""A part of board.py (see BOARD_PARTS: the parts run in its namespace, in order, as if their text stood in it). The board model: kinds, nodes and the Board, reading a start's arguments and a project file, MCP and service values."""
from __future__ import annotations


AGENTS = ("claude", "codex", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot", "letta", "pi", "omp", "vibe", "zcode")
# The agents a model server gives only the start's model (sandbox-ai's llm.ONE_MODEL; a test keeps both the same):
# --llm-models offers no other in them.
ONE_MODEL_AGENTS = ("openhands", "nanobot", "letta", "pi", "omp", "vibe", "zcode")
LAYOUT_NAME = ".sandbox-ai.board.json"  # node positions only; the options live in .sandbox-ai.json
LAYOUT_LIMIT = 256 << 10
# Requests per host, as the launcher checks them (agent_sandbox.HTTP_RULE).
HTTP_RULE = re.compile(r"(\*\.)?([a-z0-9-]{1,63}(?:\.[a-z0-9-]{1,63})+) +(\*|[A-Z]{3,10}(?:,[A-Z]{3,10})*) +"
                       r"(/[!-~]{0,500})")
PRESET_OPTIONS = ("--allow-pypi", "--allow-github", "--allow-gitlab", "--allow-kernel-org", "--allow-duckduckgo",
                  "--allow-npm")

WORKSPACE_FOLDER = "@workspace"  # an MCP server's folder bound to the start's workspace (mcp.WORKSPACE_HOST)


@dataclass(frozen=True)
class Kind:
    key: str
    title: str  # translated when shown (N_)
    options: tuple = ()  # the launcher options the node owns
    single: bool = True  # at most one per board
    required: bool = False  # always on the board
    column: int = 2  # where auto-layout puts it
    help: str = ""


KINDS = {kind.key: kind for kind in (
    # Project folder (--workspace) and extra folder (--mount): both give the sandbox a folder of this machine; a
    # project folder is where the agent works (git, the push check, /work), an extra folder is data at a path you
    # choose.
    Kind("workspace", N_("Project folder"), single=False, column=0,
         help=N_("Your project: the agent works in it (the first at /work, more at /workspaces/NAME); git and the "
                 "push check see it")),
    Kind("mount", N_("Extra folder"), single=False, column=0,
         help=N_("Another folder or file of this machine at a path you choose (e.g. /mnt/data), read-only or "
                 "writable: data, models, caches - not where the agent works")),
    Kind("home", N_("HOME and login"), ("--state-dir", "--copy", "--copy-auth", "--no-auth", "--auth-file",
                                        "--auth-from-session", "--auth-setup-token", "--login", "--import-codex-auth"),
         column=0,
         help=N_("The agent's HOME in the sandbox - the start's own, or a folder of yours that stays - and where "
                 "its login comes from (the stored one, a file, another session, none)")),
    Kind("kits", N_("Kits, memory, plugins"), ("--kit", "--kit-dir", "--skip-kit", "--no-default-kit", "--no-memory",
                                               "--no-plugins"), column=0,
         help=N_("Kits give the agent skills, commands, subagents and hooks (read-only in its HOME); project memory "
                 "keeps its notes for this project between runs; plugins come from sandbox-ai's plugin store")),
    Kind("agent", N_("Agent"), ("--dangerously-skip-permissions", "--local-config", "--env", "--secret-env",
                                "--api-key", "--hermes-enable", "--qwen-enable",
                                "--goose-enable", "--openhands-enable", "--nanobot-enable", "--letta-enable",
                                "--opencode2-enable",
                                "--pi-enable", "--omp-enable", "--vibe-enable", "--zcode-enable",
                                # The agent's intro (/sandbox/session/INTRO.md: what its sandbox has): on unless the
                                # part says no (--no-intro), or yes over a default of no (--intro).
                                "--no-intro", "--intro",
                                # the prompt library (sandbox-ai prompts): the instructions it is told for every turn, and
                                # its first prompt - chosen beside the use case (prompt_rows)
                                "--instructions", "--prompt"),
         required=True, column=1, help=N_("Which coding agent runs in the sandbox, its model and effort, and "
                                          "whether it asks before it runs a tool")),
    Kind("approvals", N_("Approvals and rules"), ("--ask", "--decide", "--rules", "--hide"), column=1,
         help=N_("What happens when the agent wants more than its options allow: you are asked, or it is refused. "
                 "Rulesets decide each request and MCP tool call; hidden files (.env ...) stay invisible to the "
                 "agent")),
    Kind("proxy", N_("Connection proxy"), ("--no-inspect", "--upstream-ca", "--allow-http", "--privacy-check", "--privacy-rules",
                                            "--privacy-writes", "--address-by-name"),
         required=True, column=2,
         help=N_("Every connection of the agent passes the connection proxy: it opens and logs TLS, checks pushes "
                 "for private data and applies the rules per host")),
    Kind("git", N_("Git"), ("--git-identity", "--git-token-env", "--git-token-file", "--git-token-secret",
                            "--token-proxy", "--git-credentials"), column=1,
         help=N_("The name and email of the agent's commits, and the tokens it pushes with - the token proxy adds "
                 "them on the wire, so the agent never sees them")),
    Kind("mcp", N_("MCP server"), single=False, column=2,
         help=N_("An MCP server gives the agent more tools (a search, a database, a browser ...). It runs in a "
                 "sandbox of its own with its own network and folders; the agent reaches only its tools")),
    # An SSH key the agent never sees (sandbox-ai ssh-keys, --ssh-key NAME): one part per key, connected to the agent. Its MCP
    # server is a container of its own that holds the key and reaches only the key's targets; the agent gets tools.
    Kind("ssh", N_("SSH key"), single=False, column=2,
         help=N_("An SSH key the agent never sees (sandbox-ai ssh-keys): its tools run commands and move files on the key's "
                 "servers only, from a container that holds the key. What only reads runs at once, the rest is asked; "
                 "every call is logged")),
    Kind("service", N_("Service (container)"), single=False, column=2,
         help=N_("A container of one of your images (a database, a cache, a search engine, a test target) beside the "
                 "agent, in the sandbox's pod: reached at localhost:PORT, behind the same firewall and proxy. Its image "
                 "is unchecked: nobody reviewed it")),
    Kind("llm", N_("LLM server"), ("--llm", "--use-case", "--llm-models", "--llm-tools", "--llm-translate",
                                   "--no-llm-profile"), column=2,
         help=N_("A model on your own server (sandbox-ai llm): only its address is opened, its key stays with "
                 "the proxy")),
    Kind("network", N_("Network"), ("--profile", *PRESET_OPTIONS, "--frontier", "--no-provider-defaults",
                                    "--allow-host", "--allow-domain", "--allow-shared-wildcard", "--allow",
                                    "--allow-tcp", "--allow-udp", "--allow-host-port",
                                    "--dns",
                                    "--nameserver", "--offline", "--egress-all-allow", "--network", "--ip", "--ip6",
                                    "--subnet", "--subnet6"),
         required=True, column=3, help=N_("Which hosts, addresses and ports the agent may reach - everything else is "
                                          "blocked - and which name servers it asks")),
    Kind("vpn", N_("VPN"), ("--vpn", "--vpn-check", "--vpn-bypass-host-ports", "--vpn-bypass-tcp"), column=2,
         help=N_("A VPN profile in front (sandbox-ai vpn): everything leaves through the tunnel, a kill switch "
                 "blocks the rest, addresses and DNS are checked before the start")),
    Kind("devices", N_("Devices and GPU"), ("--device", "--gpu"), column=0,
         help=N_("Devices of this computer the agent may open: a serial port, a USB device, a camera, a GPU. Each "
                 "one weakens the isolation")),
    # Build toolchains (--toolchain): from the signed catalog into the host's store (sandbox-ai toolchain add), and
    # from there read-only into the sandbox at /opt/toolchains/NAME. One part with the list of them, as Devices.
    Kind("toolchains", N_("Toolchains"), ("--toolchain", "--toolchain-offline"), column=0,
         help=N_("A toolchain brings a compiler or SDK from the signed catalog (Go, Rust, a JDK, Node ...): read-only "
                 "at /opt/toolchains/NAME, its commands on the agent's PATH. The start opens its package registry "
                 "(crates.io for Rust); the modes high and paranoid keep it closed")),
    Kind("limits", N_("Limits"), ("--memory", "--swap", "--cpus", "--pids", "--tmp-size"), column=0,
         help=N_("The most the sandbox may use: memory, swap, CPUs, processes and the size of /tmp")),
    Kind("display", N_("Display"), ("--gui", "--gui-screen", "--gui-vnc", "--gui-wayland"), column=0,
         help=N_("A virtual screen inside the sandbox, so that GUI programs and browsers can run there; a VNC "
                 "socket lets you watch it")),
    # The sandbox's own browser (--browser): a container beside the agent, on its network; the app's Browser button
    # shows it. For you (human), for the agent (agent: Chromium's DevTools, Firefox's and Tor Browser's WebDriver BiDi
    # in the pod) or both.
    Kind("browser", N_("Browser"), ("--browser", "--browser-control", "--browser-profile", "--browser-tor-security"),
         column=2,
         help=N_("A browser in its own container beside the agent (Podman), on the agent's network: firewall, proxy, "
                 "approvals, kill switch, VPN or Tor. For you, for the agent or both; Tor Browser only behind a Tor "
                 "profile, not inspected")),
    # Cairn (--cairn): its board in a container beside the agent, opened in the sandbox's browser; the session's agents
    # are its workers (cairn.py, cairn_relay.py).
    Kind("cairn", N_("Cairn"), ("--cairn", "--cairn-workers", "--cairn-origin", "--cairn-goal", "--cairn-hint",
                                "--cairn-board"), column=2,
         help=N_("Cairn, a board of facts, intents and hints that several agents work on together: in its own "
                 "container beside the agent (Podman), opened in the sandbox's browser. The session's agents are its "
                 "workers, each with its own login and model")),
    # ARTEX (--artex): an AI pentest platform in its own container beside the agent, built from its reviewed source;
    # its console forwarded to this computer's loopback (artex.py).
    Kind("artex", N_("ARTEX"), ("--artex", "--artex-data", "--artex-port"), column=2,
         help=N_("ARTEX, an AI penetration-testing platform, in its own container beside the agent (Podman), on the "
                 "agent's network: its targets only what the allow-list opens; its console on this computer's "
                 "127.0.0.1 (sandbox-ai artex console)")),
    Kind("session", N_("Session and tmux"), ("--tmux", "--no-tmux"), column=0,
         help=N_("Whether the agent runs in tmux inside the sandbox: with tmux you can detach from it and attach "
                 "again while it works")),
    Kind("logs", N_("Logs"), ("--log-dir", "--log-debug"), column=1,
         help=N_("Where the logs go (hidden from the agent), and how much of what is refused they keep")),
    # A session bridge (sandbox-ai bridge) to another running session of this machine: no launcher option - the app
    # makes it once the board's start runs, after the human confirmed its warnings. Kept with the board's draft, never
    # written into the project file (whoever can write a workspace must not be able to bridge sessions).
    Kind("bridge", N_("Bridge"), single=False, column=2,
         help=N_("Another running session of this machine the agent reaches, or that reaches it, through a session "
                 "bridge (sandbox-ai bridge): message, ask, files, watch. Made once the board's start runs, after "
                 "you confirm its warnings; not written into the project file")),
    # A team (sandbox-ai team): the board's sandbox once per agent, on its project folder, with a task board between
    # them. No launcher option of its own: with it the board's start is `team start` (team_request), on the board's
    # host, as the Teams page and the command line start one. Kept with the board's draft, never written into the
    # project file (it names no option of a sandbox).
    Kind("team", N_("Team"), column=2,
         help=N_("Several agents, a sandbox each with this board's settings, on its project folder: the lead talks "
                 "to you and hands the others tasks on the team's task board (sandbox-ai team). With it the board's "
                 "Start starts the team; its task board is shown here")),
    # Another agent of the start, one part per agent, connected to the agent: a companion in the same sandbox (--with)
    # or a helper in a sandbox of its own, an MCP server of the agent (--helper). While the board's project runs,
    # adding or removing one offers to do it on the running start too (sandbox-ai agents add|remove; board_view).
    Kind("companion", N_("Companion agent"), single=False, column=1,
         help=N_("Another agent in the same sandbox (--with): the same rules, network and workspace. While the "
                 "project runs it can join at once")),
    Kind("helper", N_("Helper agent"), single=False, column=2,
         help=N_("Another agent in a sandbox of its own on the same /work (--helper): the agent hands it tasks with "
                 "its tool ask. While the project runs it can be added at once")),
    Kind("engine", N_("Engine"), ("--backend", "--image", "--image-variant", "--nested-containers", "--podman-url",
                                  "--binary", "--runtime"),
         column=0,
         help=N_("What isolates the agent - Podman (a container of sandbox-ai's image) or Bubblewrap (this "
                 "computer's own programs) -, which image, and another executable for the agent")),
    # Other options: the launcher options no other part represents (the security mode, canaries, a session's name,
    # checkpoints, a preset of sandbox-ai, tokens of another version ...), exactly as the command line has them
    # (props "tokens": Board.extra). No option is its own: it holds what is left, so a command line and the board are
    # always the same start; the Expert view has a field for each of them.
    Kind("other", N_("Other options"), column=0,
         help=N_("The options of the start no other part shows (the security mode, canaries, a name, checkpoints, "
                 "sandbox-ai's own presets ...), exactly as on the command line; the Expert view has a field for "
                 "each")),
)}
# Which edges may exist: (from kind, to kind). Workspaces, mounts and MCP servers count only when connected.
EDGES = {("workspace", "agent"), ("mount", "agent"), ("home", "agent"), ("kits", "agent"), ("agent", "proxy"),
         ("proxy", "network"), ("agent", "mcp"), ("approvals", "proxy"), ("git", "proxy"), ("devices", "agent"),
         ("toolchains", "agent"),
         ("limits", "agent"), ("display", "agent"), ("session", "agent"), ("logs", "proxy"), ("engine", "agent"),
         ("vpn", "network"), ("agent", "llm"), ("agent", "service"), ("service", "proxy"), ("browser", "proxy"),
         ("agent", "bridge"), ("agent", "cairn"), ("cairn", "proxy"), ("agent", "artex"), ("artex", "proxy"),
         ("agent", "team"), ("other", "agent"), ("agent", "companion"), ("agent", "helper"), ("agent", "ssh")}
CONNECTED_ONLY = {"workspace", "mount", "mcp", "service", "bridge", "team", "companion", "helper", "ssh"}
OWNER = {option: kind.key for kind in KINDS.values() for option in kind.options}
# Options shown as a property of their own: proxy "enabled" (--no-proxy), workspace "readonly" (--workspace-ro),
# the workspace, mount and MCP nodes themselves.
OWNER.update({"--no-proxy": "proxy", "--workspace-ro": "workspace", "--workspace": "workspace", "--mount": "mount",
              "--mcp": "mcp", "--mcp-limits": "mcp", "--mcp-env": "mcp", "--mcp-service": "mcp", "--service": "service",
              "--llm-param": "llm", "--with": "companion", "--helper": "helper", "--ssh-key": "ssh"})
# The parts that stand for one more agent each: their kind and the launcher option that names their agent.
AGENT_PART_OPTIONS = {"companion": "--with", "helper": "--helper"}
# A part's own settings (no launcher options) that are texts wherever a part has them: its name, path or choice.
TEXT_PROPS = frozenset(("name", "path", "source", "dest", "mode", "agent", "model", "effort", "thinking", "arguments",
                        "peer", "direction", "lead", "image", "raw", "entry"))
# What a part's settings hold of the command line besides its own options (--...): a start put onto a board
# (with_start) replaces these and the options, and keeps everything else a part holds (a project's own MCP
# definition, its ruleset, what a preset noted).
LINE_PROPS = {"agent": ("agent", "model", "arguments", "effort", "thinking"), "workspace": ("path", "readonly"),
              "mount": ("source", "dest", "mode"), "mcp": ("name", "limits", "folder", "variables", "service_link"),
              "proxy": ("enabled",),
              "llm": ("params",), "other": ("tokens",), "companion": ("agent",), "helper": ("agent",),
              "ssh": ("name",)}
LINE_KINDS = ("workspace", "mount", "mcp", "service", "companion", "helper", "ssh")  # the parts a command line names one by one (CONNECTED_ONLY)
LIMIT_KEYS = ("memory", "cpus", "pids", "tmp")  # an MCP node's own limits (props "limits"), --mcp-limits NAME:KEY=VALUE,...


@dataclass
class Node:
    id: int
    kind: str
    props: dict = field(default_factory=dict)
    x: float = 0.0
    y: float = 0.0

    def title(self):
        """What the node shows: its kind and what tells it apart (a path, a server name)."""
        name = tr(KINDS[self.kind].title)
        detail = {"workspace": self.props.get("path"), "mount": self.props.get("source"),
                  "mcp": self.props.get("name"), "service": self.props.get("name"), "agent": self.props.get("agent"),
                  "llm": self.props.get("--llm"), "bridge": self.props.get("peer"),
                  "team": self.props.get("name"), "companion": self.props.get("agent"),
                  "helper": self.props.get("agent"), "ssh": self.props.get("name")}.get(self.kind)
        return f"{name}: {printable(detail)}" if detail else name

    def key(self):
        """A stable name for the layout file (positions survive a reload of the options)."""
        detail = {"workspace": "path", "mount": "source", "mcp": "name", "service": "name",
                  "bridge": "peer", "companion": "agent", "helper": "agent", "ssh": "name"}.get(self.kind)
        return f"{self.kind}:{self.props.get(detail, '')}" if detail else self.kind


def snap(value, grid):
    return float(round(value / grid) * grid) if grid and grid > 1 else float(value)


def prop_set(value):
    """Whether a part's property VALUE sets something (an option given), not left empty or off."""
    return value not in (None, "", [], {}, False)


def ports(kind):
    """(has an input, has an output) of a node kind: where edges may arrive and leave."""
    return any(b == kind for _, b in EDGES), any(a == kind for a, _ in EDGES)


@dataclass
class Problem:
    level: str  # "error" (the launcher or the policy refuses it) or "warning"
    text: str
    node: int | None = None


@dataclass
class Badge:
    level: str  # "bad", "warn", "ok" or "info"
    text: str
    node: int | None = None
    cost: int = 0  # points off the score of 100


BOARD_SERIALS = itertools.count(1)


class Board:
    """The nodes and edges of one sandbox, plus what no node owns (EXTRA, kept as launcher tokens) and the
    keys of a project file the board does not edit (DOCUMENT_EXTRA: description, mcp_servers)."""

    def __init__(self):
        self.nodes, self.edges, self.document_extra = [], set(), {}
        self.labels = {}  # {placeholder: [what it is, where to get it]} of the preset the board came from
        self._ids = itertools.count(1)
        # A number no other board of this process has had (id() is handed to the next board once one is gone): what
        # a start being prepared is about (BoardPage.prerequisite_context).
        self.serial = next(BOARD_SERIALS)
        # Which board it is across its edits (BoardPage.restore makes a board anew for each step of Undo, keeping
        # this): a start prepared for it goes on after a part was moved (BoardPage.identity_of).
        self.lineage = self.serial

    # -- what no other part owns: the tokens of the part Other options --

    @property
    def extra(self):
        """The launcher tokens no other part owns: those of the part Other options (its list itself), none without
        the part."""
        node = self.first("other")
        if node is None:
            return []
        if not isinstance(node.props.get("tokens"), list):
            node.props["tokens"] = []
        return node.props["tokens"]

    @extra.setter
    def extra(self, tokens):
        """TOKENS on the part Other options, which is put on the board for them when it is not there (beside the
        parts that are: place_free); without tokens a part that is there stays, empty."""
        tokens = list(tokens)
        node = self.first("other")
        if node is None:
            if not tokens:
                return
            node = self.add("other")
            self.place_free(node)
        node.props["tokens"] = tokens

    # -- nodes and edges --

    def add(self, kind, connect=True, **props):
        if kind not in KINDS:
            raise ValueError(f"unknown node kind {kind!r}")
        if KINDS[kind].single and self.first(kind) is not None:
            raise ValueError(f"a board has one {kind} node")
        node = Node(next(self._ids), kind, dict(props))
        self.nodes.append(node)
        if connect:
            for other in self.nodes:
                if (kind, other.kind) in EDGES:
                    self.edges.add((node.id, other.id))
                elif (other.kind, kind) in EDGES:
                    self.edges.add((other.id, node.id))
        return node

    def remove(self, node_id):
        node = self.node(node_id)
        if node is None:
            return None
        if KINDS[node.kind].required:
            raise ValueError(f"the {node.kind} node cannot be removed")
        self.nodes.remove(node)
        self.edges = {(a, b) for a, b in self.edges if node_id not in (a, b)}
        if node.kind == "service" and not any(n.kind == "service" and n.props.get("name") == node.props.get("name")
                                              for n in self.nodes):
            self.drop_links_to(node.props.get("name"))
        return node

    def drop_links_to(self, service):
        """An MCP part's link to the service SERVICE that went (--mcp-service, on the part or kept in extra for a
        server added later - a preset's) goes with it: never left to be refused."""
        for other in self.nodes:
            target = link_target(other.props.get("service_link")) if other.kind == "mcp" else None
            if target and target[0] == service:
                other.props.pop("service_link")
        kept, index = [], 0
        while index < len(self.extra):
            token = str(self.extra[index])
            value = str(self.extra[index + 1]) if token == "--mcp-service" and index + 1 < len(self.extra) else \
                token[len("--mcp-service="):] if token.startswith("--mcp-service=") else None
            target = link_target(parse_mcp_service(value)[1]) if value is not None else None
            step = 2 if token == "--mcp-service" else 1
            if target and target[0] == service:
                index += step
                continue
            kept += self.extra[index:index + step]
            index += step
        self.extra = kept

    def node(self, node_id):
        return next((n for n in self.nodes if n.id == node_id), None)

    def first(self, kind):
        return next((n for n in self.nodes if n.kind == kind), None)

    def of_kind(self, kind):
        return [n for n in self.nodes if n.kind == kind]

    def can_connect(self, source, target):
        a, b = self.node(source), self.node(target)
        return a is not None and b is not None and (a.kind, b.kind) in EDGES

    def connect(self, source, target):
        if not self.can_connect(source, target):
            raise ValueError("these two cannot be connected")
        self.edges.add((source, target))

    def disconnect(self, source, target):
        self.edges.discard((source, target))

    def connected(self, node, agent=...):
        """True if NODE takes part: always, except a workspace, mount or MCP server without its edge. AGENT: the
        board's agent part (or None) when the caller has it already - asked for each of a board's parts, it was one
        more walk through all of them each."""
        if node.kind not in CONNECTED_ONLY:
            return True
        if agent is ...:
            agent = self.first("agent")
        return agent is not None and ((node.id, agent.id) in self.edges or (agent.id, node.id) in self.edges)

    def included(self):
        agent = self.first("agent")
        return [n for n in self.nodes if self.connected(n, agent)]

    # -- snapshots (undo and redo keep whole states: simple, and never out of step with the model) --

    def state(self):
        return {"nodes": [{"id": n.id, "kind": n.kind, "props": json.loads(json.dumps(n.props)), "x": n.x, "y": n.y}
                          for n in self.nodes],
                "edges": sorted(map(list, self.edges)), "extra": list(self.extra),
                "document_extra": json.loads(json.dumps(self.document_extra)),
                **({"labels": json.loads(json.dumps(self.labels))} if self.labels else {})}

    @classmethod
    def from_state(cls, state):
        board = cls()
        board.nodes = [Node(n["id"], n["kind"], json.loads(json.dumps(n["props"])), n["x"], n["y"])
                       for n in state["nodes"]]
        board.edges = {tuple(e) for e in state["edges"]}
        board._ids = itertools.count(max([n.id for n in board.nodes] or [0]) + 1)
        # (a state from before the part Other options has its tokens here only: the part is made for them)
        board.extra, board.document_extra = list(state["extra"]), json.loads(json.dumps(state["document_extra"]))
        labels = state.get("labels") if isinstance(state.get("labels"), dict) else {}
        board.labels = {key: [str(v)[:300] for v in value[:2]] for key, value in labels.items()
                        if isinstance(key, str) and PLACEHOLDER.fullmatch(key) and isinstance(value, list)
                        and all(isinstance(v, str) for v in value[:2])}
        return board

    @classmethod
    def checked(cls, state, sai=None, policy=None):
        """The board of STATE when the app can show and use it, else ValueError: for a state that did not come from
        this app's own Undo (a draft in the app's state file, which anyone with the user's rights may have edited, or
        one of another version). Known kinds, settings as objects, places as finite numbers, edges between its parts,
        and what the board computes from it (titles, command line, problems, badges) computed without an error."""
        try:
            board = cls.from_state(state)
            ids = [n.id for n in board.nodes]
            sound = all(type(i) is int for i in ids) and len(set(ids)) == len(ids) and \
                all(n.kind in KINDS and isinstance(n.props, dict) and
                    all(type(v) in (int, float) and abs(v) < 1e9 for v in (n.x, n.y)) for n in board.nodes) and \
                all(len(e) == 2 and e[0] in ids and e[1] in ids for e in board.edges) and \
                all(isinstance(t, str) for t in board.extra) and isinstance(board.document_extra, dict)
            if not sound:
                raise ValueError("not a board of this app")
            for node in board.nodes:
                node.title()
            command_line(sai, board)
            problems(sai, board, policy)
            badges(board, policy)
        except ValueError:
            raise
        except Exception as exc:  # noqa: BLE001 - whatever a foreign state makes fail: not shown
            raise ValueError(f"not a board of this app: {exc!r}") from None
        return board

    @classmethod
    def part_problem(cls, kind, props, sai=None, policy=None):
        """Why a part of KIND with the settings PROPS that came from outside the app cannot be shown and used, or None.
        The clipboard holds what any program put there: a part is pasted only when its settings have the shapes this
        app gives them (a launcher option's flag a yes or no, its list a list of texts, its value a text or number;
        a part's own name, path or choice a text) and a board with it computes what a board shows (its title, the
        command line, the problems, the badges) without an error."""
        try:
            if kind not in KINDS or not isinstance(props, dict) or not all(isinstance(key, str) for key in props):
                return "not a part of this app"
            if kind == "other" and not (isinstance(props.get("tokens", []), list)
                                        and all(isinstance(token, str) for token in props.get("tokens", []))):
                return "tokens: not what this app keeps there"
            options = _options(sai) if sai is not None else {}
            for key, value in props.items():
                option = options.get(key)
                if option is not None and option.kind == "flag":
                    sound = isinstance(value, bool)
                elif option is not None and option.kind in ("list", "multi"):
                    sound = isinstance(value, list) and all(isinstance(v, str) for v in value)
                elif option is not None or key in TEXT_PROPS:
                    sound = isinstance(value, str) or (option is not None and type(value) in (int, float))
                else:
                    sound = True
                if not sound:
                    return f"{key}: not what this app keeps there"
            board = from_argv(sai, "claude", []) if sai is not None else cls()
            node = board.first(kind) if KINDS[kind].single and board.first(kind) is not None else board.add(kind)
            node.props = json.loads(json.dumps(props))
            cls.checked(board.state(), sai, policy)
        except Exception as exc:  # noqa: BLE001 - whatever a foreign part makes fail: not pasted
            return f"{type(exc).__name__}: {exc}"
        return None

    # -- layout --

    # The columns of layout(), by role: what configures the agent, the agent and what configures the proxy,
    # the proxy and what the agent talks to, the network. In each column, top to bottom, in this order.
    FLOW = (("workspace", "mount", "home", "kits", "engine", "devices", "toolchains", "limits", "display", "session",
             "other"),
            ("agent", "approvals", "git", "logs"),
            ("mcp", "ssh", "llm", "service", "cairn", "artex", "browser", "bridge", "team", "proxy", "vpn"),
            ("network",))

    def layout(self, grid=0):
        """Left to right as the connections flow: the agent's files and settings, the agent, the proxy with the
        MCP and LLM servers above it and the VPN below, the network; each column centred on what it connects
        to, so the edges stay short and do not cross (on a GRID, if given)."""
        columns = [[n for kind in kinds for n in self.nodes if n.kind == kind] for kinds in self.FLOW]
        middle, rows = columns[2], {}
        for index, node in enumerate(middle):
            rows[node.id] = index
        proxy = next((rows[n.id] for n in middle if n.kind == "proxy"), 0)
        agent_row = proxy / 2  # level with the middle of the MCP and LLM servers above the proxy, and the proxy
        settings = 0
        for node in columns[1]:
            if node.kind == "agent":
                rows[node.id] = agent_row
            else:  # below the agent, feeding the proxy
                rows[node.id] = max(agent_row, proxy - 0.5) + 1 + settings
                settings += 1
        for index, node in enumerate(columns[0]):
            rows[node.id] = agent_row - (len(columns[0]) - 1) / 2 + index
        vpn = any(n.kind == "vpn" for n in middle)
        for node in columns[3]:
            rows[node.id] = proxy + (0.5 if vpn else 0)
        lowest = min(rows.values(), default=0)
        for column, nodes in enumerate(columns):
            for node in nodes:
                node.x = snap(40.0 + column * 260.0, grid)
                node.y = snap(40.0 + (rows[node.id] - lowest) * 110.0, grid)

    def place_free(self, node, grid=0):
        """NODE (a part put on a board that is laid out already) at a free place of its column: below the parts that
        are there, on no other part."""
        column = next((index for index, kinds in enumerate(self.FLOW) if node.kind in kinds), 0)
        others = [n for n in self.nodes if n is not node]
        x = snap(40.0 + column * 260.0, grid)
        y = max([n.y + 110.0 for n in others if abs(n.x - x) < 130.0], default=40.0)
        while any(abs(n.x - x) < 220.0 and abs(n.y - y) < 90.0 for n in others):
            y += 110.0
        node.x, node.y = x, snap(y, grid)

    def positions(self):
        return {"version": 1, "nodes": {node.key(): [round(node.x, 1), round(node.y, 1)] for node in self.nodes}}

    def place(self, layout):
        """Positions from a layout file (data, not instructions: numbers only, bounded); True if any."""
        nodes = layout.get("nodes") if isinstance(layout, dict) and layout.get("version") == 1 else None
        if not isinstance(nodes, dict):
            return False
        placed = False
        for node in self.nodes:
            value = nodes.get(node.key())
            if isinstance(value, list) and len(value) == 2 and all(isinstance(v, (int, float)) and
                                                                    -1e6 < v < 1e6 for v in value):
                node.x, node.y = float(value[0]), float(value[1])
                placed = True
        return placed


# -- options --

_OPTIONS = weakref.WeakKeyDictionary()  # {sai: {long option: Option}} (a backend that went takes its entry along)


def _options(sai):
    """The launcher's options by long name (cached per installation: the parser is built once)."""
    try:
        cached = _OPTIONS.get(sai)
    except TypeError:  # (a stand-in of the tests that takes no weak reference: not kept)
        return {o.long: o for o in sai.options()}
    if cached is None:
        cached = _OPTIONS[sai] = {o.long: o for o in sai.options()}
    return cached


def _split_agent_args(agent_args):
    """(model, the other arguments as one line) of agent arguments."""
    args, model, rest = list(agent_args or []), "", []
    index = 0
    while index < len(args):
        if args[index] == "--model" and index + 1 < len(args) and not model:
            model, index = args[index + 1], index + 2
            continue
        if args[index].startswith("--model=") and not model:
            model = args[index].partition("=")[2]
        else:
            rest.append(args[index])
        index += 1
    return model, shlex.join(rest)


# Flags that undo each other (one setting, two switches): the launcher takes the LAST one given.
OPPOSED_FLAGS = (("--intro", "--no-intro"), ("--tmux", "--no-tmux"))


def last_of_opposed(tokens):
    """TOKENS with, of two flags that undo each other (OPPOSED_FLAGS), only the last one given - as the launcher reads
    them; both kept, the part would show the first of them and the start would do the other."""
    tokens = list(tokens)
    for pair in OPPOSED_FLAGS:
        places = [i for i, token in enumerate(tokens) if token in pair]
        if len({tokens[i] for i in places}) > 1:
            tokens = [token for i, token in enumerate(tokens) if i not in places or i == places[-1]]
    return tokens


def split_mount(value):
    """(source, dest, mode) of a --mount VALUE as the launcher reads it: SOURCE:DEST:MODE, the last two fields (a remote
    source keeps its own colons, sshfs://USER@HOST:PORT/PATH); a remote one whose DEST is no path or whose mode is
    neither ro nor rw is no mount the launcher takes - shown whole as the source, nothing cut into the wrong fields."""
    if remote_source.is_remote(value):
        source, dest, mode = (value.rsplit(":", 2) + ["", ""])[:3] if value.count(":") >= 3 else (value, "", "")
        return (source, dest, mode) if dest.startswith("/") and mode in ("ro", "rw") else (value, "", "ro")
    return (value.rsplit(":", 2) + ["", ""])[:3] if value.count(":") >= 2 else (value, "", "ro")


def from_argv(sai, agent, argv, agent_args=(), workspaces=()):
    """The board of a launcher command line (short forms included): every option goes to the node that owns
    it; what no node owns stays in Board.extra. The launcher's own options of one start (backend.INTERNAL_OPTIONS: a
    session's recorded --workspaces-as-given, a resume's --start-id ...) never: each start sets its own, a project file
    may not hold them, and a host's --help does not list them (user report 2026-12-21)."""
    argv = backend.without_internal(argv)
    options = _options(sai)
    canonical = backend.canonical_of(sai)
    values, unknown = backend.values_from_argv(list(options.values()), last_of_opposed(canonical(list(argv))),
                                               canonical)
    board = Board()
    model, arguments = _split_agent_args(agent_args)
    model = str(values.pop("--model", "") or "") or model  # the launcher's option, else the agent's own
    effort = str(values.pop("--effort", "") or "")
    thinking = str(values.pop("--show-thinking", "") or "")
    board.add("agent", agent=str(agent), model=model, arguments=arguments,
              **({"effort": effort} if effort else {}),
              **({"thinking": thinking} if thinking else {}))  # an unknown agent is a problem
    paths = [w.strip() for value in list(workspaces) + list(values.pop("--workspace", []) or [])
             for w in str(value).split(",") if w.strip()]
    readonly = bool(values.pop("--workspace-ro", False))
    for path in dict.fromkeys(paths):
        board.add("workspace", path=path, readonly=readonly)
    if readonly and not paths:
        board.extra += ["--workspace-ro"]  # (no folder part to say it on: kept, not dropped)
    for value in values.pop("--mount", []) or []:
        source, dest, mode = split_mount(str(value))
        board.add("mount", source=source, dest=dest, mode=mode)
    for name in values.pop("--mcp", []) or []:
        board.add("mcp", name=name)
    for name in dict.fromkeys(str(value).strip() for value in values.pop("--ssh-key", []) or [] if str(value).strip()):
        board.add("ssh", name=name)
    for value in values.pop("--mcp-limits", []) or []:
        name, limits = parse_mcp_limits(value)
        node = next((n for n in board.of_kind("mcp") if n.props.get("name") == name), None) if limits else None
        if node is None:
            board.extra += ["--mcp-limits", str(value)]  # (for a server the board does not use: kept as it was)
        else:
            node.props["limits"] = {**node.props.get("limits", {}), **limits}
    for value in values.pop("--mcp-mount", []) or []:
        name, folder = parse_mcp_folder(value)
        node = next((n for n in board.of_kind("mcp") if n.props.get("name") == name), None) if folder else None
        if node is None:
            board.extra += ["--mcp-mount", str(value)]  # (another folder, or a server the board does not use: kept)
        else:
            node.props["folder"] = folder
    for value in values.pop("--mcp-env", []) or []:
        name, spec = parse_mcp_env(value)
        node = next((n for n in board.of_kind("mcp") if n.props.get("name") == name), None) if spec else None
        if node is None:
            board.extra += ["--mcp-env", str(value)]  # (for a server the board does not use: kept as it was)
        else:
            node.props["variables"] = with_variable(node.props.get("variables"), spec)
    for value in values.pop("--mcp-service", []) or []:
        name, spec = parse_mcp_service(value)
        node = next((n for n in board.of_kind("mcp") if n.props.get("name") == name), None) if spec else None
        if node is None:
            board.extra += ["--mcp-service", str(value)]  # (for a server the board does not use: kept as it was)
        else:
            node.props["service_link"] = spec  # (one link per server: the later one, as the launcher refuses two)
    for spec in values.pop("--service", []) or []:
        board.add("service", **service_props(sai, spec))
    for kind, option in AGENT_PART_OPTIONS.items():  # one part per agent named (--with a,b: two); others kept
        named = []
        for value in values.pop(option, []) or []:
            names = [name.strip() for name in str(value).split(",")] if kind == "companion" else [str(value)]
            others = [name for name in names if name and name not in AGENTS]
            named += [name for name in names if name in AGENTS]
            if others:
                board.extra += [option, ",".join(others)]  # (no agent of this version: kept, not dropped)
        for name in dict.fromkeys(named):
            board.add(kind, agent=name)
    # The LLM node's own parameters for this board's starts (--llm-param KEY=VALUE): props "params" {key: text}.
    llm_params, other_params = LP.parse_start(values.pop("--llm-param", []) or [])
    proxy_on = not values.pop("--no-proxy", False)
    grouped = {}
    for option, value in values.items():
        kind = OWNER.get(option)
        if kind is None or option not in options:
            if option in options:  # (a choice given as the launcher's default stays: a defaults file may say another)
                board.extra += options[option].tokens(value) or (
                    options[option].pair(str(value).strip()) if options[option].kind == "choice" and str(value).strip()
                    else [])
            continue
        # only what differs from the default (a value of MODE_CHOICES stays: a mode's default is no launcher default)
        if options[option].tokens(value) or (option in MODE_CHOICES and str(value).strip()):
            grouped.setdefault(kind, {})[option] = value
    for kind in KINDS.values():
        if kind.key in ("agent", "workspace", "mount", "mcp", "service"):
            continue
        props = grouped.get(kind.key)
        if props or kind.required:
            board.add(kind.key, **(props or {}))
    board.first("proxy").props["enabled"] = proxy_on
    board.first("agent").props.update(grouped.get("agent", {}))
    llm = board.first("llm")
    if llm is not None and llm_params:
        llm.props["params"] = llm_params
    for value in other_params + ([f"{k}={v}" for k, v in llm_params.items()] if llm is None else []):
        board.extra += ["--llm-param", value]  # (without an LLM server node: kept as it was)
    board.extra += unknown
    board.layout()
    return board


# Options of the agent part only one agent takes (the launcher refuses them for the others).
AGENT_ONLY = {"--hermes-enable": "hermes", "--qwen-enable": "qwen", "--goose-enable": "goose",
              "--local-config": "opencode"}


# The nanobot task's lead (sandbox-ai's presets.prompt_args): nanobot works in its own workspace.
NANOBOT_LEAD = ("(sandbox-ai: the project is /work; work there - your tools' relative paths start in your own "
                "workspace.)\n\n")


def task_args(agent, text):
    """AGENT's arguments that give it TEXT as its first task, exactly as sandbox-ai's presets.prompt_args forms them (a
    start with --preset), for every agent: never a bare text where the agent's CLI reads a positional argument as a
    path (OpenCode 2's is its project folder: user report 2026-12-21, ENAMETOOLONG chdir '/work' -> the task)."""
    if agent == "hermes":
        return ["chat", "--query=" + text]
    if agent == "qwen":
        return ["--prompt-interactive=" + text]
    if agent == "goose":
        return ["run", "--interactive", "--text=" + text]
    if agent == "openhands":
        return ["task", "--text=" + text]
    if agent == "nanobot":
        return ["agent", "--message=" + NANOBOT_LEAD + text]
    if agent == "letta":
        return ["-p", "--", text]
    if agent == "zcode":
        return ["--prompt=" + text]
    if agent in ("pi", "omp", "vibe"):
        return ["--", " " + text if text.startswith("@") else text]
    if agent == "dsh":
        return ["headless", " " + text if text.startswith("-") else text]
    if agent in ("opencode", "opencode2"):
        return ["--prompt", unflagged(text)]
    return [unflagged(text)]


def task_of(agent, args):
    """The first task ARGS (AGENT's arguments, a list) hold in AGENT's form (task_args), else None: only arguments
    that are exactly such a task count, anything else is the human's own."""
    args = list(args)
    forms = {"qwen": ([], "--prompt-interactive="), "goose": (["run", "--interactive"], "--text="),
             "hermes": (["chat"], "--query="), "openhands": (["task"], "--text="),
             "nanobot": (["agent"], "--message=" + NANOBOT_LEAD), "zcode": ([], "--prompt=")}
    if agent in forms:
        lead, option = forms[agent]
        if len(args) == len(lead) + 1 and args[:len(lead)] == lead and args[-1].startswith(option):
            return args[-1][len(option):] or None
        return None
    if agent in ("opencode", "opencode2"):
        return flagged(args[1]) if len(args) == 2 and args[0] == "--prompt" and args[1] else None
    if agent == "letta":
        return args[2] if len(args) == 3 and args[:2] == ["-p", "--"] and args[2] else None
    if agent in ("pi", "omp", "vibe"):
        if len(args) != 2 or args[0] != "--" or not args[1]:
            return None
        return args[1][1:] if args[1].startswith(" @") else args[1]
    if agent == "dsh":
        return (args[1][1:] if args[1].startswith(" -") else args[1]) or None \
            if len(args) == 2 and args[0] == "headless" else None
    return flagged(args[0]) if len(args) == 1 and args[0] and not args[0].startswith("-") else None


def unflagged(text):
    """TEXT as an argument no agent's CLI reads as its options: one that starts with "-" gets a space first (presets.
    prompt_args: "-v is wrong ..." was Claude Code's option -v, OpenCode's --prompt without a value)."""
    return " " + text if text.startswith("-") else text


def flagged(word):
    """The task an argument of unflagged holds."""
    return word[1:] if word.startswith(" -") else word


def switch_agent(props, agent):
    """The agent part's PROPS changed in place to AGENT: what only the agent before took goes (its own options, an
    effort AGENT does not know, a model alias only the one before has, such as Claude's opus); the rest stays (a
    model typed in, e.g. a server's, and what every agent takes). A first task (a preset's) takes AGENT's form:
    OpenCode's --prompt TEXT is Qwen Code's run-and-end option, a bare text an unknown command of Hermes or Goose."""
    from .guide import AGENT_EFFORTS, AGENT_MODELS
    before = props.get("agent", "claude")
    props["agent"] = agent
    try:
        task = task_of(before, shlex.split(str(props.get("arguments") or ""))) if before != agent else None
    except ValueError:
        task = None
    if task is not None:
        props["arguments"] = shlex.join(task_args(agent, task))
    for option, owner in AGENT_ONLY.items():
        if owner != agent:
            props.pop(option, None)
    if props.get("effort") and props["effort"] not in AGENT_EFFORTS.get(agent, ()):
        props.pop("effort")
    from . import thinking
    thinking.keep(props, agent)  # (Qwen Code has no switch for showing thinking)
    model = str(props.get("model") or "")
    if model and model in AGENT_MODELS.get(before, ()) and model not in AGENT_MODELS.get(agent, ()):
        props["model"] = ""
    from .models import keep_effort
    keep_effort(props, agent)  # (an effort the model kept does not take in AGENT goes too)
    return props


def set_model(props, model, sai=None):
    """The agent part's PROPS changed in place to MODEL (the Board's Model choice): an effort the new model does not
    take goes with it (the table of cloud models: models.efforts). The level removed, or None."""
    from .models import keep_effort
    props["model"] = str(model or "").strip()
    return keep_effort(props, props.get("agent", "claude"), sai)


def from_project(sai, document, directory):
    """The board of a project file (.sandbox-ai.json in DIRECTORY): its main workspace is DIRECTORY."""
    board = from_argv(sai, document.get("agent", ""), document.get("options", []), document.get("agent_args", []),
                      [str(directory)] + [str(w) for w in document.get("workspaces", [])])
    # The file's other keys (mode, canaries, keep, log_debug, name, budget, description) are no part of the board: kept for
    # the file Apply writes, named above the board and in Apply's question (project_trust), never carried silently.
    # A key the launcher does not know is dropped (it would refuse the file).
    known = set(getattr(sai.launcher, "CONFIG_KEYS", ())) if sai is not None else set()
    board.document_extra = {k: v for k, v in document.items()
                            if k not in ("version", "agent", "options", "workspaces", "agent_args", "mcp_servers",
                                         "rules") and k in known}
    if isinstance(document.get("rules"), dict):  # the project's ruleset belongs to the approvals node
        (board.first("approvals") or board.add("approvals")).props["rules"] = json.loads(json.dumps(document["rules"]))
    # The project's own MCP servers are nodes: inspectable and scored (their folders and network), connected
    # to the agent only when --mcp uses them.
    servers = document.get("mcp_servers")
    agent = board.first("agent")
    for name, definition in sorted(servers.items()) if isinstance(servers, dict) else []:
        node = next((n for n in board.of_kind("mcp") if n.props.get("name") == name), None)
        if node is None:
            node = board.add("mcp", name=name)
            board.disconnect(agent.id, node.id)
        node.props.update(definition=definition, project=True)
    board.layout()
    return board


def parse_mcp_limits(value):
    """(server name, {memory, cpus, pids} as text) of one --mcp-limits NAME:KEY=VALUE[,KEY=VALUE...]; (name, {}) for
    one that is not of that form (the launcher's check says what is wrong with it)."""
    name, colon, rest = str(value).partition(":")
    limits = {}
    for part in rest.split(",") if colon else []:
        key, equals, number = part.strip().partition("=")
        if not equals or key not in LIMIT_KEYS or not number.strip():
            return name, {}
        limits[key] = number.strip()
    return name, limits


MCP_FOLDER_WORDS = ("exchange", "empty", "workspace")


def parse_mcp_folder(value):
    """(server name, "exchange" | "empty" | "workspace[:ro|rw]") of one --mcp-mount NAME:/work=WHAT - how the server's
    /work is chosen for this board's starts (sandbox-ai's mcp_exchange.py); (name, "") for a folder of yours or anything
    that is not of that form (kept as it was among the part Other options: the launcher's check says what is wrong
    with it)."""
    name, colon, rest = str(value).partition(":")
    target, equals, what = rest.partition("=")
    if not colon or not equals or target != "/work" or not what:
        return name, ""
    word, _, mode = what.rpartition(":")
    word, mode = (word, mode) if mode in ("ro", "rw") else (what, "")
    if word in ("exchange", "empty"):
        return (name, word) if not mode else (name, "")
    if word == "workspace":  # (a folder of yours stays among the part Other options: the launcher's own --mcp-mount)
        return name, word + (f":{mode}" if mode else "")
    return name, ""


def mcp_folder_value(name, folder):
    """--mcp-mount's value of server NAME with its /work FOLDER (props "folder"), or None."""
    folder = str(folder or "").strip()
    return f"{name}:/work={folder}" if folder else None


MCP_ENV_SPEC = re.compile(r"([A-Za-z_][A-Za-z0-9_]{0,63})(?:=[^\x00-\x1f\x7f]{0,1024}|@[A-Za-z_][A-Za-z0-9_]{0,63})")


def parse_mcp_env(value):
    """(server name, "VAR=VALUE" or "VAR@SECRET") of one --mcp-env NAME:VAR=VALUE|NAME:VAR@SECRET; (name, "") for one
    that is not of that form (the launcher's check says what is wrong with it)."""
    name, colon, spec = str(value).partition(":")
    return name, spec if colon and MCP_ENV_SPEC.fullmatch(spec) else ""


MCP_SERVICE_VALUE = re.compile(r"(.+):([A-Za-z_][A-Za-z0-9_]{0,63}=[^=:]+:[0-9]{1,5})")


def parse_mcp_service(value):
    """(server name, "VAR=SERVICE:PORT") of one --mcp-service NAME:VAR=SERVICE:PORT - NAME may be a preset's marker
    (<text:frida>); (value, "") for one not of that form (the launcher's check says what is wrong with it)."""
    match = MCP_SERVICE_VALUE.fullmatch(str(value))
    return (match[1], match[2]) if match else (str(value), "")


def adopt_links(board):
    """The --mcp-service, --mcp-env and --mcp-limits values kept in BOARD.extra for a server that had no part yet (a
    preset's servers come after its options) put onto the MCP part of that server, as from_argv puts them for a server
    it has."""
    kept, index = [], 0
    while index < len(board.extra):
        token = str(board.extra[index])
        name, equals, attached = token.partition("=")
        if name in ("--mcp-service", "--mcp-env", "--mcp-limits", "--mcp-mount") and \
                (equals or index + 1 < len(board.extra)):
            value = attached if equals else str(board.extra[index + 1])
            width = 1 if equals else 2
            if name == "--mcp-service":
                server, spec = parse_mcp_service(value)
            elif name == "--mcp-env":
                server, spec = parse_mcp_env(value)
            elif name == "--mcp-mount":
                server, spec = parse_mcp_folder(value)
            else:
                server, spec = parse_mcp_limits(value)
            node = next((n for n in board.of_kind("mcp") if n.props.get("name") == server), None) if spec else None
            if node is None:
                kept += board.extra[index:index + width]
            elif name == "--mcp-mount":
                node.props["folder"] = spec
            elif name == "--mcp-service":
                node.props["service_link"] = spec
            elif name == "--mcp-env":
                node.props["variables"] = with_variable(node.props.get("variables"), spec)
            else:
                node.props["limits"] = {**node.props.get("limits", {}), **spec}
            index += width
            continue
        kept.append(board.extra[index])
        index += 1
    board.extra = kept
    return board


def link_target(spec):
    """(SERVICE, PORT) of an MCP node's "service_link" (VAR=SERVICE:PORT), or None."""
    service, _, port = str(spec or "").partition("=")[2].rpartition(":")
    return (service, port) if service and port else None


def variable_of(spec):
    """VAR of "VAR=VALUE" or "VAR@SECRET"."""
    return re.split(r"[=@]", str(spec), maxsplit=1)[0]


def with_variable(specs, spec):
    """The MCP node's own variables SPECS (props "variables": ["VAR=VALUE", "VAR@SECRET"]) with SPEC in place of what
    they said of its variable."""
    kept = [s for s in specs or [] if isinstance(s, str) and variable_of(s) != variable_of(spec)]
    return [*kept, spec]


def mcp_env_values(name, specs):
    """--mcp-env's values of server NAME with its own variables SPECS (["VAR=VALUE", "VAR@SECRET"])."""
    return [f"{name}:{spec}" for spec in specs or [] if isinstance(spec, str) and MCP_ENV_SPEC.fullmatch(spec)]


def mcp_limits_value(name, limits):
    """--mcp-limits' value of server NAME with LIMITS ({memory, cpus, pids}; those not set left out), or None."""
    given = [f"{key}={limits[key]}" for key in LIMIT_KEYS if str(limits.get(key, "")).strip()]
    return f"{name}:{','.join(given)}" if given else None

# -- services (--service NAME[:KEY=VALUE,...]): sandbox-ai's services.py reads them; the board keeps the same keys --

SERVICE_DEFAULTS = {"memory": "512m", "cpus": "1", "pids": 256, "ready_timeout": 60}
SERVICE_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,23}")


def default_service(name):
    """A service's properties with every default (as sandbox-ai's services.default_service)."""
    return {"name": name, "image": name, "ports": [], "ready": None, "ready_timeout": SERVICE_DEFAULTS["ready_timeout"],
            "env": [], "secrets": [], "data": [], "keep": False, "user": None, "read_only": True,
            "memory": SERVICE_DEFAULTS["memory"], "cpus": SERVICE_DEFAULTS["cpus"], "pids": SERVICE_DEFAULTS["pids"],
            "devices": [], "caps": [], "files": None, "filter": None, "cmd": None, "entrypoint": None}


def services_module(sai):
    """sandbox-ai's services.py (its parser and checks), or None for a sandbox-ai without services."""
    try:
        module = sai.module("services") if sai is not None else None
    except Exception as _exc:  # noqa: BLE001 - an older or unreadable installation: the board keeps the text as it is
        applog.swallowed("board", "services_module: an older or unreadable installation: the board keeps the te…", _exc)
        return None
    return module if module is not None and hasattr(module, "parse_spec") and hasattr(module, "spec_text") else None


def service_props(sai, spec):
    """The node properties of the --service value SPEC: what sandbox-ai's parser reads, or (when it refuses it, or
    cannot be asked) the name and the text as given ("raw"), so that nothing of it is lost and it is shown as a
    problem."""
    module = services_module(sai)
    name = str(spec).partition(":")[0]
    if module is not None:
        try:
            return dict(module.parse_spec(str(spec)))
        except ValueError as exc:
            return {"name": name, "raw": str(spec), "error": printable_text(str(exc))}
    return {"name": name, "raw": str(spec)}


def service_spec(props):
    """The --service value of a service node: its image always (without image= the launcher takes the name as the
    image, which surprised a user who never named one), then only what differs from the defaults, in a fixed order
    (the same text as sandbox-ai's services.spec_text), or the text as it was given when it could not be read."""
    if props.get("raw"):
        return str(props["raw"])
    name = str(props.get("name", ""))
    items = [f"image={props.get('image') or name}"]
    ports = [int(p) for p in props.get("ports") or [] if str(p).isdecimal()]  # (isdecimal: int() takes what it says; "²" is a digit)
    items += [f"port={port}" for port in ports]
    ready = props.get("ready")
    if ready not in (None, "") and not (ports and str(ready) == str(ports[0])):
        items.append(f"ready={ready}")
    if str(props.get("ready_timeout", SERVICE_DEFAULTS["ready_timeout"])) != str(SERVICE_DEFAULTS["ready_timeout"]):
        items.append(f"ready-timeout={props['ready_timeout']}")
    for entry in props.get("env") or []:
        items.append(f"env={entry['name']}" + ("" if entry.get("from_host") else f"={entry.get('value', '')}"))
    for entry in props.get("secrets") or []:
        secret = entry.get("secret") or entry["name"]
        items.append(f"secret={entry['name']}" + ("" if secret == entry["name"] else f"={secret}"))
    items += [f"data={path}" for path in props.get("data") or []]
    if props.get("keep"):
        items.append("keep=yes")
    if props.get("user"):
        items.append(f"user={props['user']}")
    if props.get("read_only") is False:
        items.append("read-only=no")
    for key in ("memory", "cpus", "pids"):
        if key in props and str(props[key]) != str(SERVICE_DEFAULTS[key]):
            items.append(f"{key}={props[key]}")
    # device=: a device of the host for the service alone (the emulator's /dev/kvm, an adb server's USB device)
    items += [f"device={device}" for device in props.get("devices") or []]
    # cap=: capabilities for the service alone (NET_RAW for the pcap service), files=: its folder of the run,
    # filter=: the pcap service's BPF filter, entrypoint=/cmd=: its command (words, no shell)
    caps = [str(cap) for cap in props.get("caps") or [] if str(cap).strip()]
    if caps:
        items.append("cap=" + "+".join(caps))
    for key in ("files", "filter"):
        if str(props.get(key) or "").strip():
            items.append(f"{key}={props[key]}")
    for key in ("entrypoint", "cmd"):
        words = props.get(key)
        if words:
            items.append(f"{key}={shlex.join(str(word) for word in words)}")
    return name + (":" + ",".join(items) if items else "")


def template_props(sai, name, image, template):
    """The properties of the service NAME of the image IMAGE with what sandbox-ai's own Containerfile brings for its
    service (TEMPLATE: a row of `images templates` - its "spec": the ports, the device, the limits), or None when it
    brings nothing or this sandbox-ai cannot read it."""
    spec = str((template or {}).get("spec") or "")
    module = services_module(sai)
    if not spec or module is None or not SERVICE_NAME.fullmatch(str(name or "")):
        return None
    try:
        return dict(module.parse_spec(f"{name}:image={image},{spec}"))
    except ValueError:
        return None


def your_images_text(user_images):
    """USER_IMAGES (their names) as a short list, or "none yet"."""
    names = sorted(str(name) for name in user_images or ())
    return ", ".join(printable(name) for name in names[:12]) + (", …" if len(names) > 12 else "") if names \
        else tr("none yet")


def image_problem(name, image, user_images):
    """What is said of the service NAME whose image IMAGE is none of USER_IMAGES (their names): which service, which
    image, the images there are, and where to add one; an image that is its name (--service NAME without image=:
    its name is its image) said so."""
    if image == name:
        return tr("The service {name} has no image of yours: without an image chosen its name is its image, and you "
                  "have no image {image} (your images: {mine}). Choose one of yours in its properties, or add one "
                  "(Images page, Your images).", name=printable(name), image=printable(image or "?"),
                  mine=your_images_text(user_images))
    return tr("The service {name}: {image} is none of your images (your images: {mine}). Choose one of yours in its "
              "properties, or add it (Images page, Your images).", name=printable(name), image=printable(image or "?"),
              mine=your_images_text(user_images))


def service_images(sai, specs):
    """The images of the --service values SPECS, in their order (a value its parser refuses left out)."""
    module, found = services_module(sai), []
    for spec in specs or []:
        try:
            props = dict(module.parse_spec(str(spec))) if module is not None else None
        except ValueError:
            continue
        if props is None:
            name, _, rest = str(spec).partition(":")
            props = {"image": next((item.partition("=")[2] for item in rest.split(",") if item.startswith("image=")),
                                   name)}
        if props.get("image"):
            found.append(str(props["image"]))
    return found


def service_image_problems(sai, specs, user_images, templates=()):
    """[text] of the --service values SPECS whose image is none of USER_IMAGES (their names; None: not known, nothing
    said) nor of sandbox-ai's own TEMPLATES (built when the start needs one): the Board page's check before a start
    (a value sandbox-ai's parser refuses is the launcher's to say)."""
    if user_images is None:
        return []
    module = services_module(sai)
    found = []
    for spec in specs or []:
        try:
            props = dict(module.parse_spec(str(spec))) if module is not None else None
        except ValueError:
            continue
        if props is None:
            name, _, rest = str(spec).partition(":")
            image = next((item.partition("=")[2] for item in rest.split(",") if item.startswith("image=")), name)
            props = {"name": name, "image": image}
        if props.get("image") not in user_images and props.get("image") not in (templates or ()):
            found.append(image_problem(props.get("name", "?"), props.get("image"), user_images))
    return found


def service_problems(sai, board, user_images=None, templates=()):
    """[Problem] of the service nodes: one that cannot be read, what sandbox-ai's parser refuses, an image that is
    none of yours (USER_IMAGES: their names, when known) nor sandbox-ai's own (TEMPLATES: built when a start needs
    one), two with one name or port, and the backends that have no pod for them. The launcher's dry run has the last
    word (it also refuses them behind Tor)."""
    found, names, ports = [], {}, {}
    nodes = [n for n in board.included() if n.kind == "service"]
    if not nodes:
        return found
    module = services_module(sai)
    _, values_, _ = values(board)

    def add(text, node, level="error"):
        found.append(Problem(level, text, node.id))
    for node in nodes:
        props = node.props
        if props.get("raw") and image_markers([str(props["raw"])]):
            continue  # its image is a preset's value still: "Fill in …" says it (placeholders), read again once filled
        if props.get("raw"):
            add(tr("The service {name} cannot be read: {error}", name=printable(props.get("name") or "?"),
                   error=props.get("error") or tr("this sandbox-ai has no services (sandbox-ai update)")), node)
            continue
        if not SERVICE_NAME.fullmatch(str(props.get("name", ""))):
            add(tr("A service's name is lower-case letters, digits and '-' (up to 24)."), node)
            continue
        if module is not None:
            try:
                module.parse_spec(service_spec(props))
            except ValueError as exc:
                add(printable_text(str(exc)), node)
                continue
        if not str(props.get("image") or "").strip():
            add(tr("Choose the image of the service {name}: one of your images (Images page, Your images).",
                   name=printable(props["name"])), node)
        elif user_images is not None and props.get("image") not in user_images and \
                props.get("image") not in (templates or ()):
            add(image_problem(props["name"], props.get("image"), user_images), node)
        if props["name"] in names:
            add(tr("Two services are named {name}.", name=printable(props["name"])), node)
        names[props["name"]] = node
        for port in props.get("ports") or []:
            if port in ports:
                add(tr("Port {port} is taken by the service {name} already.", port=port, name=printable(ports[port])),
                    node)
            ports.setdefault(port, props["name"])
    engine = board.first("engine") or nodes[0]
    if values_.get("--backend", "podman") != "podman":
        add(tr("Services need the Podman backend: they are containers in the sandbox's pod."), engine)
    if values_.get("--podman-url"):
        add(tr("Services run on this machine's Podman, where your images are pinned: not with --podman-url."), engine)
    return found

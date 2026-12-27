"""Presets: ready boards to start from, simple and complex, and the user's own. No Qt.

A preset is a board in a few lines: launcher options, MCP servers (registered ones by name, or the project's
own, defined here), a ruleset for the project, and placeholders (<vpn:search>, <llm:local>, <folder:samples>
...) for what only the user knows: a VPN profile, an LLM server, an MCP server, a folder. build() turns a
preset into a board (laid out, placeholders filled in where values are given); problems() of the board lists
every placeholder left as an error until it is filled in, so nothing half-made is written or started.

The user's own presets (the current board saved under a name) are kept in ~/.config/sandbox-ai/app/presets.json
(mode 0600) and can be exported and imported as JSON files. A preset never holds a secret: secrets stay in
sandbox-ai secrets, and options only name them. An imported file is untrusted data: every value is checked
(the launcher's own option parser, MCP definitions and rulesets checked by sandbox-ai itself), and a file with
anything that looks like a secret, or with options that copy a login in, is refused.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
import json
import os
from pathlib import Path
import re

from . import applog
from . import l10n
from . import backend
from . import board as B
from . import bridges as BR
from .files import printable
from .i18n import N_, language as i18n_language, tr

CATEGORIES = (("simple", N_("Simple")), ("development", N_("Development")), ("research", N_("Research")),
              ("llm", N_("Local & remote LLM")), ("privacy", N_("Privacy & VPN")), ("teams", N_("Teams & policy")),
              ("sandbox-ai", N_("sandbox-ai's presets (sandbox-ai presets)")))
MINE = N_("My presets")
DIFFICULTIES = {"easy": N_("easy"), "medium": N_("difficulty|medium"), "advanced": N_("advanced")}
BROWSER_SERVERS = ("browser", "playwright", "chrome", "chromium", "puppeteer")
FORMAT = "sandbox-ai-app preset"
LIMIT = 256 << 10  # bytes of a preset file
DESCRIPTION_LIMIT = 2000  # characters of a description (the save dialog's has several lines)
ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
# Options a preset may not carry: they copy a login in (a preset is meant to be passed on), or select what
# only a start decides.
# (--workspace and --workspace-name only with a folder to fill in at the use; the launcher's own words to a start of
# its own - --start-id, --helper-of, --vpn-lent-by, --team-member, --workspaces-as-given - never: from_document knows
# every option the launcher takes, also those its --help leaves out.)
REFUSED_HERE = ("--copy-auth", "--auth-file", "--auth-from-session", "--import-codex-auth", "--git-credentials",
                "--workspace", "--workspace-name", "--config", "--no-config", "--session", "--dry-run",
                # (what a start lacks is fixed unasked only where the human said so: never by a preset passed on)
                "--fix", "--fix-only", "--fix-plan")


def refused_flags():
    """What a preset may not carry: REFUSED_HERE and the launcher's own options of one start (backend.INTERNAL_OPTIONS,
    the launcher's list once its parser is read: --dns-lists-allow, --vpn-lent-by ...; class review R1-3)."""
    return REFUSED_HERE + tuple(backend.INTERNAL_OPTIONS)


@dataclass(frozen=True)
class Placeholder:
    marker: str  # <kind:name>, as it stands in the options (board.PLACEHOLDER)
    label: str  # what to fill in (N_ for the built-in presets)
    hint: str = ""  # where to get it
    optional: bool = False  # left empty: what holds it is left out instead
    follows: str = ""  # the marker of an LLM server whose VPN this one is (filled in from its registration)
    default: str = ""  # what the form offers first (sandbox-ai's presets: the value's default, e.g. a port)
    # "secret": a secret's name (sandbox-ai's presets: a value of kind secret), offered from the host's secrets;
    # "image": one of your images (a value that stands as a service's image), offered from your images there
    names: str = ""
    # sandbox-ai's value of kind choice: ((label, value), ...) offered as a choice, never typed; its value is one flag
    # without a value (--pentest-all) or "" for none; the board starts the option it stands for (choices_resolved)
    choices: tuple = ()
    # and what a choice brings with its flag (sandbox-ai's choice "options": the pentest profile's --pentest-scope,
    # --pentest-rate, --pentest-window, their values placeholders): ((value, (token, ...)), ...) - review of ARTEX r5:
    # mode=all without them was --pentest-all for every host
    choice_options: tuple = ()

    @property
    def kind(self):
        return B.PLACEHOLDER.fullmatch(self.marker)[1]


@dataclass(frozen=True)
class Preset:
    id: str
    title: str
    description: str
    category: str
    difficulty: str = "easy"
    options: tuple = ()
    agent: str | None = None  # None: the agent of the settings
    mcp: tuple = ()  # registered MCP servers (or placeholders for them)
    servers: tuple = ()  # (name, definition) of MCP servers the project defines itself
    rules: dict | None = None  # the project's ruleset (the approvals node)
    placeholders: tuple = ()
    notes: tuple = ()
    agent_args: tuple = ()
    positions: dict = field(default_factory=dict)  # {role key: [x, y]} (own presets: as they were saved)
    user: bool = False  # the user's own (texts are shown as they are, not translated)
    agents: tuple = ()  # the agents it is for (sandbox-ai's presets); () for any
    prompt: str = ""  # the first task (sandbox-ai's presets): a positional argument, for OpenCode --prompt
    source: str = "app"  # SOURCES: the app's own, a host's sandbox-ai's (sandbox-ai presets) or the user's own
    name: str = ""  # sandbox-ai's presets: its id there (sandbox-ai AGENT --preset NAME); else the id
    value_names: tuple = ()  # sandbox-ai's presets: (marker, its value's name for --preset-value NAME=VALUE)
    # sandbox-ai's presets: (marker, default) of the optional values that are a folder, file or device of the machine the
    # start is on: the launcher leaves such a value out when it is its default and nothing is there (a preset's guess
    # about a computer, e.g. /dev/kvm - presets.absent_default), so does the board (build, HOST).
    value_paths: tuple = ()
    host: str = "local"  # sandbox-ai's presets: the host whose sandbox-ai has it
    # sandbox-ai's presets: the category it is listed under there (its presets.CATEGORY_INFO: development, llm ...),
    # and its title and description in other languages ({"de": {"title", "description"}}).
    group: str = ""
    translations: dict = field(default_factory=dict)
    # sandbox-ai's presets: (name, catalog entry) of the servers it names by their catalog (hub:binwalk): the Board adds
    # the missing ones from exactly that entry (a name in two catalogs is refused by `mcp add NAME`).
    mcp_entries: tuple = ()
    # sandbox-ai's presets: the session bridge it proposes (its "bridge": {direction, allow, both, ask,
    # observer_actions, limits, until}, a path's value as the board's placeholder), {} for none. build() puts a Bridge
    # part on the board for it, its other session left to choose: the Board's own flow makes it once the start runs,
    # after you confirm its warnings.
    bridge: dict = field(default_factory=dict)
    # sandbox-ai's built-in presets: their last live result (sandbox-ai's presets.live_light: the live check's
    # imported evidence, {light green|red, date, version, why, ...}), {} without one - then nothing is shown.
    live: dict = field(default_factory=dict)
    # sandbox-ai's presets: where it is on its host (built-in, yours, extra), and every host of a combined catalogue
    # that has a preset of this id: ((host, origin, directory or ""), ...) - its host's first.
    origin: str = ""
    places: tuple = ()
    # sandbox-ai's preset of another host: the ruleset file it names there, read from that host when the board is made
    # (with_ruleset); "" when its ruleset is here (rules) or it has none.
    rules_file: str = ""

    def __post_init__(self):
        if not self.name:
            object.__setattr__(self, "name", self.id)

    def text(self, value):
        """VALUE (one of the preset's texts) in the app's language: sandbox-ai's title and description from its
        translations; the user's own (and the rest of sandbox-ai's) as they are; the app's through tr()."""
        if self.translations:
            for key in ("title", "description"):
                if value and value == getattr(self, key):
                    translated = (self.translations.get(i18n_language()) or {}).get(key)
                    if isinstance(translated, str) and translated.strip():
                        return translated
        return value if self.user else tr(value)

    @property
    def key(self):
        """"SOURCE:ID": what tells the presets of one catalogue apart (the same id may be in two sources)."""
        return f"{self.source}:{self.id}"


def _search(vpn=None):
    """The DuckDuckGo search server (duckduckgo-mcp-server from PyPI, started with uvx), optionally behind VPN."""
    return {"command": ["uvx", "duckduckgo-mcp-server"],
            "options": (["--vpn", vpn] if vpn else []) + ["--allow-pypi", "--allow-duckduckgo"],
            "description": "DuckDuckGo search (duckduckgo-mcp-server from PyPI)"}


def _fetch(vpn=None):
    """The reference fetch server (mcp-server-fetch from PyPI): web pages as Markdown, any host."""
    return {"command": ["uvx", "mcp-server-fetch"],
            "options": (["--vpn", vpn] if vpn else []) + ["--allow-pypi", "--egress-all-allow"],
            "description": "Web pages as Markdown (mcp-server-fetch from PyPI)"}


GITHUB_RULES = {
    "version": 1,
    "description": "GitHub without gists and issue writes; other writes asked",
    "http": [
        {"id": "no-gists", "host": "api.github.com", "path": "/gists/**", "decision": "deny",
         "reason": "gists can publish workspace data"},
        {"id": "no-issue-writes", "host": "api.github.com", "methods": ["POST", "PATCH", "PUT", "DELETE"],
         "path": "/repos/*/*/issues/**", "decision": "deny", "reason": "issues and comments are public"},
        {"id": "writes", "host": "api.github.com", "methods": ["POST", "PATCH", "PUT", "DELETE"], "path": "/**",
         "decision": "ask", "priority": 200, "reason": "a change on GitHub"},
    ],
}
READ_ONLY_WEB_RULES = {
    "version": 1,
    "description": "Read-only web: GET and HEAD everywhere, every other request refused",
    "http": [{"id": "read-only", "host": "*", "methods": ["GET", "HEAD"], "decision": "allow"},
             {"id": "no-writes", "host": "*", "decision": "deny", "priority": 1000,
              "reason": "this project reads the web, it does not write to it"}],
}
RESEARCH_RULES = {
    "version": 1,
    "description": "Each page fetched is asked for",
    "mcp": [{"id": "ask-fetch", "server": "fetch", "tool": "fetch", "decision": "ask"}],
}

PRESETS = (
    # -- simple --
    Preset("locked", N_("Locked down (offline)"),
           N_("No network at all: the agent works on the project's files and nothing leaves."), "simple", "easy",
           ("--offline",),
           notes=(N_("Offline also means no provider: use it with a local model on this host, or for tools "
                     "that need no model."),)),
    Preset("development", N_("Development"),
           N_("The agent's provider plus PyPI, npm and GitHub through the connection proxy; push tokens stay in "
              "the proxy."), "simple", "easy",
           ("--allow-pypi", "--allow-github", "--allow-host", "registry.npmjs.org", "--token-proxy",
            "--git-identity"),
           notes=(N_("Add tokens on the Git node: the token proxy adds them to Git's requests, the agent never "
                     "sees them."),)),
    Preset("review", N_("Read-only review"),
           N_("The project read-only, no network but the agent's provider: for reviews and questions about "
              "code."), "simple", "easy",
           ("--workspace-ro", "--ask", "off"),
           notes=(N_("Nothing is asked: what the options do not allow is refused at once."),)),
    # -- development --
    Preset("database", N_("Web app with a database on this host"),
           N_("PyPI, npm and GitHub, PostgreSQL on this host's port 5432, tmux for long builds."), "development",
           "medium",
           ("--allow-pypi", "--allow-github", "--allow-host", "registry.npmjs.org", "--allow-host-port", "5432",
            "--tmux", "--token-proxy"),
           notes=(N_("A host port reaches this host's loopback past the sandbox's network: open only the ports "
                     "of services you started for the project."),)),
    Preset("kernel", N_("Systems programming"),
           N_("kernel.org, GitHub and GitLab, more memory, CPUs and processes for builds, without the default "
              "kit."), "development", "medium",
           ("--allow-kernel-org", "--allow-github", "--allow-gitlab", "--memory", "16g", "--cpus", "8",
            "--pids", "8192", "--no-default-kit")),
    # -- research --
    Preset("research", N_("Web research"),
           N_("The agent searches with DuckDuckGo and reads pages through two MCP servers of the project; each "
              "page fetched is asked for."), "research", "medium",
           (), servers=(("search", _search()), ("fetch", _fetch())), rules=RESEARCH_RULES,
           notes=(N_("The servers run in sandboxes of their own (uvx installs them from PyPI at their first "
                     "start); the agent itself reaches only its provider."),
                  N_("The fetch server reaches every web site: it has no files of yours.")),),
    Preset("browser", N_("Browser automation"),
           N_("A virtual display (Xvfb) for a browser the agent drives, PyPI and npm for Playwright, and "
              "approvals for every other site."), "research", "medium",
           ("--gui", "--allow-pypi", "--allow-host", "registry.npmjs.org"), mcp=("<mcp:browser>",),
           placeholders=(Placeholder("<mcp:browser>", N_("Browser MCP server"),
                                     N_("e.g. Playwright's (npx @playwright/mcp), defined with sandbox-ai mcp"),
                                     optional=True),),
           notes=(N_("Playwright is a candidate: `npx playwright install chromium` inside fetches the browser; "
                     "approvals ask before each new site."),)),
    Preset("binary-analysis", N_("Binary analysis, offline"),
           N_("Samples read-only, no network, analysis tools as MCP servers from the catalog (binwalk, YARA, "
              "capa ...)."), "research", "advanced",
           ("--offline", "--mount", "<folder:samples>:/mnt/samples:ro"),
           mcp=("<mcp:unpack>", "<mcp:scan>"),
           placeholders=(Placeholder("<folder:samples>", N_("Folder with the samples (read-only)")),
                         Placeholder("<mcp:unpack>", N_("MCP server that unpacks"),
                                     N_("e.g. sandbox-ai mcp add hub:binwalk"), optional=True),
                         Placeholder("<mcp:scan>", N_("MCP server that scans"),
                                     N_("e.g. sandbox-ai mcp add hub:yara"), optional=True)),
           notes=(N_("Catalog servers without network run with no network at all; the samples are mounted "
                     "read-only."),)),
    # -- LLM --
    Preset("local-llm", N_("Local model only"),
           N_("A model on this machine (Ollama, LM Studio, llama.cpp or vLLM): no cloud at all, the agent reaches "
              "nothing else."), "llm", "easy",
           ("--llm", "<llm:local>", "--no-provider-defaults"),
           placeholders=(Placeholder("<llm:local>", N_("Local LLM server"),
                                     N_("sandbox-ai llm add ollama --kind ollama --url http://127.0.0.1:11434")),),
           notes=(N_("Claude Code needs a server with the Anthropic API (Ollama, LM Studio, llama.cpp, vLLM); "
                     "a generic OpenAI-compatible server works with Codex and OpenCode."),)),
    Preset("remote-llm", N_("Remote vLLM behind Tailscale"),
           N_("A vLLM server in your tailnet: the sandbox runs behind the Tailscale profile and reaches only "
              "the model."), "llm", "advanced",
           ("--llm", "<llm:remote>", "--vpn", "<vpn:tailnet>", "--no-provider-defaults"),
           placeholders=(Placeholder("<llm:remote>", N_("Remote LLM server"),
                                     N_("sandbox-ai llm add gpu --kind vllm --url http://100.x.y.z:8000 --vpn ts")),
                         Placeholder("<vpn:tailnet>", N_("Tailscale profile the server is reached through"),
                                     N_("sandbox-ai vpn add ts --tailscale"), follows="<llm:remote>")),
           notes=(N_("An LLM server registered with --vpn brings its VPN along: the profile here must be the "
                     "same."),)),
    Preset("mixed-llm", N_("Cloud and local models (OpenCode)"),
           N_("OpenCode with its cloud provider and a local model side by side, plus PyPI and GitHub."), "llm",
           "medium",
           ("--llm", "<llm:local>", "--allow-pypi", "--allow-github"), agent="opencode",
           placeholders=(Placeholder("<llm:local>", N_("Local LLM server"),
                                     N_("sandbox-ai llm add ollama --kind ollama --url http://127.0.0.1:11434")),),
           notes=(N_("OpenCode lists both providers; choose the model per task."),)),
    Preset("local-api", N_("Local OpenAI-compatible API (raw)"),
           N_("Any server with the OpenAI API (a LiteLLM gateway, LocalAI, your own): only its address is opened, "
              "no cloud."), "llm", "easy",
           ("--llm", "<llm:api>", "--no-provider-defaults"),
           placeholders=(Placeholder("<llm:api>", N_("OpenAI-compatible server"),
                                     N_("sandbox-ai llm add api --kind openai-compatible --url "
                                        "http://192.168.1.20:4000")),),
           notes=(N_("OpenCode needs /v1/chat/completions, Codex /v1/responses. Claude Code speaks only the "
                     "Anthropic Messages API: only with a server added with --anthropic."),
                  N_("NAME:MODEL chooses a model (sandbox-ai llm models NAME lists them)."))),
    # -- privacy and VPN --
    Preset("vpn-all", N_("Everything through a WireGuard VPN"),
           N_("Every connection leaves through your WireGuard tunnel, lookups through its resolvers; a failed "
              "check stops the start."), "privacy", "medium",
           ("--vpn", "<vpn:wireguard>", "--vpn-check", "stop", "--dns", "--allow-pypi", "--allow-github"),
           placeholders=(Placeholder("<vpn:wireguard>", N_("WireGuard profile"),
                                     N_("sandbox-ai vpn add home --wireguard wg.conf")),),
           notes=(N_("The kill switch lets nothing out but through the tunnel; the checks compare the address "
                     "seen outside with this host's."),)),
    Preset("tor", N_("Everything through Tor"),
           N_("Every connection, the agent's own API connections included, leaves through Tor; lookups go to "
              "Tor's resolver and .onion names work. The allow-list and approvals apply as always."), "privacy",
           "medium",
           ("--vpn", "<vpn:tor>", "--vpn-check", "stop", "--dns"),
           placeholders=(Placeholder("<vpn:tor>", N_("Tor profile"),
                                     N_("sandbox-ai build tor; sandbox-ai vpn add anon --tor --socks")),),
           notes=(N_("Before the agent starts, tor must bootstrap and check.torproject.org must see a Tor exit; a "
                     "failed check stops the start."),
                  N_("TCP over IPv4 only: no UDP (no QUIC, ping or NTP), no IPv6, slower; the agent's provider may "
                     "refuse or challenge Tor exits."),
                  N_(".onion names resolve and connect through Tor (with --dns every one the agent looks up)."),
                  N_("With --socks, 127.0.0.1:9050 is Tor's SocksPort (curl --socks5-hostname); nothing is needed in "
                     "the agent's image: the Tor container beside it carries everything."))),
    Preset("vpn-mcp", N_("MCP servers behind different VPNs"),
           N_("Search through one VPN (e.g. Mullvad), page fetching through another (your own WireGuard); the "
              "agent reaches only its provider."), "privacy", "advanced",
           (), servers=(("search", _search("<vpn:search>")), ("fetch", _fetch("<vpn:fetch>"))),
           placeholders=(Placeholder("<vpn:search>", N_("VPN profile for the search server"),
                                     N_("sandbox-ai vpn add mv --mullvad")),
                         Placeholder("<vpn:fetch>", N_("VPN profile for the fetch server"),
                                     N_("sandbox-ai vpn add home --wireguard wg.conf"))),
           notes=(N_("Each server's kill switch lets its connections out only through its own tunnel."),)),
    Preset("tailnet", N_("Tailnet-only internal services"),
           N_("Behind a Tailscale profile without exit node: the tailnet's services and names, the rest as "
              "usual."), "privacy", "medium",
           ("--vpn", "<vpn:tailnet>", "--dns"),
           placeholders=(Placeholder("<vpn:tailnet>", N_("Tailscale profile (no exit node)"),
                                     N_("sandbox-ai vpn add ts --tailscale")),),
           notes=(N_("Without an exit node only the tailnet (100.64.0.0/10) goes through Tailscale; its ACLs "
                     "apply too."),)),
    Preset("own-subnet", N_("Own subnet and read-only web"),
           N_("The sandbox in a network of its own, GitHub and PyPI readable, every write to the web "
              "refused by a ruleset."), "privacy", "advanced",
           ("--subnet", "10.77.0.0/24", "--subnet6", "fd77::/64", "--allow-github", "--allow-pypi",
            "--privacy-check", "always"),
           rules=READ_ONLY_WEB_RULES,
           notes=(N_("Choose a subnet that is free on your networks; the sandbox gets .100, the gateway .2."),)),
    # -- teams and policy --
    Preset("strict-rules", N_("Strict rules for GitHub"),
           N_("GitHub with a ruleset: no gists, no issue writes, every other write asked; tokens only in the "
              "proxy."), "teams", "medium",
           ("--allow-github", "--token-proxy", "--git-identity", "--privacy-check", "always"),
           rules=GITHUB_RULES,
           notes=(N_("The ruleset is written into the project file; a ruleset of yours or the administrator's "
                     "can only narrow it further."),)),
    Preset("kept-session", N_("Long-running session"),
           N_("tmux, firm limits and detailed logs for an agent that works for hours; start it as a session."),
           "teams", "medium",
           ("--tmux", "--memory", "8g", "--cpus", "4", "--pids", "2048", "--log-dir", "<folder:logs>",
            "--log-debug", "--allow-pypi", "--allow-github"),
           placeholders=(Placeholder("<folder:logs>", N_("Folder for the logs"), N_("outside the workspace"),
                                     optional=True),),
           notes=(N_("Start it as a session: it keeps running when the window closes."),)),
    Preset("gpu", N_("GPU workstation"),
           N_("The GPU handed to the agent, generous limits, PyPI and Hugging Face for models."), "teams",
           "advanced",
           ("--gpu", "<gpu:kind>", "--memory", "32g", "--cpus", "8", "--allow-pypi", "--allow-host",
            "huggingface.co", "--allow-host", "cdn-lfs.hf.co", "--allow-host", "cas-bridge.xethub.hf.co",
            "--image-variant", "<text:variant>"),
           placeholders=(Placeholder("<gpu:kind>", N_("GPU"), N_("nvidia (CDI), dri (Intel/AMD) or rocm")),
                         Placeholder("<text:variant>", N_("Image variant with the GPU libraries"),
                                     N_("sandbox-ai images new NAME --from AGENT"), optional=True)),
           notes=(N_("A GPU weakens the isolation; CUDA or ROCm libraries come from an image variant of "
                     "yours."),)),
)
BUILTIN = {preset.id: preset for preset in PRESETS}


SOURCES = ("sandbox-ai", "app", "mine")  # a catalogue's sources: (source, id) is a preset's key


def split_key(key):
    """(source or None, id) of KEY: a (source, id) pair, "SOURCE:ID" or a bare id (source None: any)."""
    if isinstance(key, tuple) and len(key) == 2:
        return key
    source, colon, ident = str(key or "").partition(":")
    return (source, ident) if colon and source in SOURCES else (None, str(key or ""))


def find(name, mine=None, catalogue=None):
    """The preset NAME (a key of a catalogue, "SOURCE:ID", or an id) of CATALOGUE, else of the app's own and MINE."""
    if catalogue is not None:
        return catalogue.find(name)
    source, ident = split_key(name)
    for preset in list(PRESETS) + list(mine or []):
        if preset.id == ident and source in (None, preset.source):
            return preset
    raise ValueError(f"unknown preset {name!r}")


@dataclass
class Catalogue:
    """The presets one host offers, as one list: that host's sandbox-ai presets (`sandbox-ai presets list --json`
    there), the app's own and the user's own, each told apart by its key (source, id). Where the host's sandbox-ai has
    a preset of the same id as one of the app's own (tor, local-api, development ...), sandbox-ai's is kept and the
    app's left out (REPLACED): it is what `sandbox-ai AGENT --preset ID` and the web interface start on that host,
    and the app's stays the one offered for a host whose sandbox-ai lacks it."""
    host: str = "local"
    presets: list = field(default_factory=list)
    problems: list = field(default_factory=list)
    replaced: tuple = ()  # ids of the app's own presets the host's sandbox-ai has too
    complete: bool = True  # False: the host's sandbox-ai presets were not read (yet)
    # sandbox-ai's categories ([(id, {title, description: {en, de}})], its presets.CATEGORY_INFO in its order); empty
    # for a sandbox-ai without them: its presets in one section then, as before.
    categories: list = field(default_factory=list)
    # The hosts it was made of (combined: every host's presets in one list, each preset once with its places); () for
    # one host's.
    hosts: tuple = ()

    @property
    def combined(self):
        return bool(self.hosts)

    def find(self, key):
        """The preset of KEY ((source, id), "SOURCE:ID" or an id: the app's, then sandbox-ai's - as ID or sai-ID,
        the one that replaced the app's of that id -, then the user's own). ValueError: none."""
        source, ident = split_key(key)
        for wanted in ([source] if source else ["app", "sandbox-ai", "mine"]):
            for preset in self.presets:
                if preset.source == wanted and (preset.id == ident or (wanted == "sandbox-ai" and preset.name == ident)):
                    return preset
        raise ValueError(f"unknown preset {key!r}")

    def own(self):
        return [p for p in self.presets if p.source == "sandbox-ai"]

    def mine(self):
        return [p for p in self.presets if p.source == "mine"]

    def groups(self):
        """[(category key, title, [Preset])] by category: the app's own, then sandbox-ai's by its categories (in their
        order: SAI_CATEGORY:ID, e.g. sandbox-ai:development, titled "sandbox-ai: Development"), then the user's own
        last (MINE). Without sandbox-ai's categories its presets are one section (SAI_CATEGORY)."""
        found = []
        for key, title in CATEGORIES:
            if key != SAI_CATEGORY:
                found.append((key, title, [p for p in self.presets if p.source == "app" and p.category == key]))
            elif not self.categories:
                title = title if self.host == "local" or self.combined else \
                    tr("sandbox-ai's presets on {host}", host=self.host)
                found.append((key, title, self.own()))
            else:
                known = {ident for ident, _ in self.categories}
                for ident, _info in self.categories:
                    presets = [p for p in self.own() if (p.group if p.group in known else OTHER) == ident]
                    if presets:
                        found.append((f"{SAI_CATEGORY}:{ident}", self.group_title(ident), presets))
        return found + [("mine", MINE, self.mine())]

    def info(self, ident):
        return dict(self.categories).get(ident) or {}

    def group_title(self, ident):
        """The heading of sandbox-ai's category IDENT in the app's language: "sandbox-ai: Development" (on another host:
        "sandbox-ai on HOST: Development")."""
        name = category_text(self.info(ident), "title") or ident
        return tr("sandbox-ai: {category}", category=name) if self.host == "local" or self.combined else \
            tr("sandbox-ai on {host}: {category}", host=self.host, category=name)

    def description(self, key):
        """The short description of the section KEY (one of sandbox-ai's categories), in the app's language; ""."""
        if isinstance(key, str) and key.startswith(SAI_CATEGORY + ":"):
            return category_text(self.info(key.split(":", 1)[1]), "description")
        return ""

    def category_label(self, preset):
        """The category PRESET is shown under, in the app's language: sandbox-ai's own for its presets."""
        if preset.source == "sandbox-ai" and self.categories:
            return category_text(self.info(preset.group if preset.group in dict(self.categories) else OTHER),
                                 "title") or preset.group
        if preset.category in dict(self.categories) and preset.category not in dict(CATEGORIES):
            return category_text(self.info(preset.category), "title")  # one of yours in a sandbox-ai category
        return tr(dict(CATEGORIES).get(preset.category, preset.category))


OTHER = "other"  # sandbox-ai's category for a preset that names none it knows


def category_text(info, key="title"):
    """INFO's KEY (title, description: {en, de}) in the app's language, else English; "" without it."""
    texts = info.get(key) if isinstance(info, dict) else None
    if not isinstance(texts, dict):
        return ""
    text = texts.get(i18n_language()) or texts.get("en")
    return text if isinstance(text, str) else ""


def sai_categories(sai):
    """sandbox-ai's categories of presets ([(id, {title, description})], its presets.CATEGORY_INFO in order); [] for a
    sandbox-ai without them (or none at all)."""
    try:
        info = getattr(sai.module("presets"), "CATEGORY_INFO", None)
    except Exception as _exc:  # noqa: BLE001 - an older sandbox-ai: no presets, no categories
        applog.swallowed("presets", "sai_categories: an older sandbox-ai: no presets, no categories", _exc)
        return []
    return [(key, value) for key, value in info.items() if isinstance(value, dict)] if isinstance(info, dict) else []


def catalogue(sai, host="local", documents=None, problems=(), mine=None):
    """The Catalogue of HOST: DOCUMENTS (sandbox-ai's presets as `presets list --json` there says them; None: this
    machine's from sandbox-ai's module, another host's as remembered() last, else none yet: complete False), the
    app's own and MINE (None: the user's own, loaded)."""
    problems, complete = list(problems), True
    if documents is None:
        if host == "local":
            documents, problems = local_documents(sai)
        else:
            documents, kept_problems = remembered(host) or (None, [])
            complete = documents is not None
            documents, problems = documents or [], problems + list(kept_problems)
    own = []
    for document in documents:
        try:
            own.append(from_sandbox_ai(sai, document, host=host))
        except ValueError as exc:
            problems.append(f"{document.get('id') if isinstance(document, dict) else '?'}: {exc}")
    if mine is None:
        mine, mine_problems = load_mine(sai)
        problems = mine_problems + problems
    names = {preset.name for preset in own}
    replaced = tuple(p.id for p in PRESETS if p.id in names)
    app = [p for p in PRESETS if p.id not in names]
    return Catalogue(host, own + app + list(mine), problems, replaced, complete, sai_categories(sai))


def known_hosts(sai, target="local"):
    """The hosts a combined catalogue reads: this machine, TARGET (the host the board starts on) and every host of
    `sandbox-ai hosts`, each once, TARGET first."""
    names = [target, "local"]
    try:
        if getattr(sai, "hosts_supported", lambda: False)():
            names += [entry["name"] for entry in sai.host_entries() if isinstance(entry.get("name"), str)]
    except Exception as _exc:  # noqa: BLE001 - no list of hosts, or a damaged one: this machine and TARGET
        applog.swallowed("presets", "known_hosts: no list of hosts", _exc)
    return list(dict.fromkeys(names))


def combined(sai, target="local", read=None, mine=None):
    """One Catalogue over every host (known_hosts): READ is {host: (documents or None - not read yet -, problems)}
    (this machine's, when not given, from its sandbox-ai's module). Each of sandbox-ai's presets once by its id, as
    TARGET has it (what `--preset` there starts), else as the first host that has it (this machine first), with the
    places of every host that has one (places); the app's own (left out where some host's sandbox-ai has the same id)
    and MINE (None: yours, loaded) as in catalogue()."""
    read = dict(read or {})
    if "local" not in read:
        read["local"] = local_documents(sai)
    order = list(dict.fromkeys([target, "local", *read]))
    merged, places, problems, complete = {}, {}, [], True
    for host in order:
        documents, said = read.get(host) or (None, [])
        problems += [problem if host == "local" else f"{host}: {problem}" for problem in said]
        if documents is None:
            complete = False
            continue
        for document in documents:
            name = str(document.get("id", "")) if isinstance(document, dict) else ""
            if name not in merged:
                try:
                    merged[name] = from_sandbox_ai(sai, document, host=host)
                except ValueError as exc:
                    problems.append(f"{'' if host == 'local' else host + ': '}{name or '?'}: {exc}")
                    continue
            places.setdefault(name, []).append((host, str(document.get("_origin") or document.get("origin")
                                                          or "built-in")[:20],
                                                str(document.get("_dir") or document.get("directory") or "")[:900]))
    own = [replace(preset, places=tuple(places[name])) for name, preset in merged.items()]
    if mine is None:
        mine, mine_problems = load_mine(sai)
        problems = mine_problems + problems
    names = {preset.name for preset in own}
    replaced = tuple(p.id for p in PRESETS if p.id in names)
    app = [p for p in PRESETS if p.id not in names]
    return Catalogue(target, own + app + list(mine), problems, replaced, complete, sai_categories(sai), tuple(order))


def from_hosts(preset):
    """The hosts PRESET comes from: sandbox-ai's - every host of its places (its own host without places); the app's
    own and yours - this machine (where the app keeps them; they start on any host)."""
    if preset.source != "sandbox-ai":
        return ("local",)
    return tuple(host for host, _, _ in preset.places) or (preset.host,)


def host_label(host):
    return tr("this computer") if host == "local" else host


def place_label(host, origin, directory=""):
    """"coding-101", "coding-101 (yours)", "this computer (from /srv/team)": a host of a preset and where it is
    there (built-in is said by nothing)."""
    label = host_label(host)
    if origin == "yours":
        return tr("{host} (yours there)", host=label)
    if origin == "extra":
        return tr("{host} (from {folder})", host=label, folder=directory or "?")
    return label


def where_short(preset):
    """Where PRESET comes from, in a few words (its card)."""
    if preset.source == "app":
        return tr("The app's own")
    if preset.source == "mine":
        return tr("Yours, kept in this app")
    places = preset.places or ((preset.host, preset.origin, ""),)
    return tr("On {hosts}", hosts=", ".join(place_label(*place) for place in places))


def where_text(preset, target="local"):
    """Where PRESET comes from and what a start on TARGET does with it (the gallery's details)."""
    if preset.source != "sandbox-ai":
        return where_short(preset) + " " + tr("(starts on any host)")
    text = tr("sandbox-ai's preset on {hosts}.", hosts=", ".join(
        place_label(*place) for place in preset.places or ((preset.host, preset.origin, ""),)))
    if target not in from_hosts(preset):
        text += " " + (tr("Not on this computer: the board takes its definition along; secrets come from this "
                          "computer's own store.") if target == "local" else
                       tr("Not on {host}: the board takes its definition along; secrets come from {host}'s own "
                          "store.", host=host_label(target)))
    return text


def agent_of(preset, agent=None):
    """The agent a board of PRESET starts (build's rule): its own, else AGENT, else claude; one it is for."""
    agent = preset.agent or agent or "claude"
    return preset.agents[0] if preset.agents and agent not in preset.agents else agent


def needs_preparing(preset, target):
    """Whether PRESET asks a host before its board for TARGET is made: its ruleset is on its host (with_ruleset), or
    it comes from elsewhere and TARGET is another host (what its launcher takes)."""
    return bool(preset.rules_file) or (target != "local" and target not in from_hosts(preset))


def with_ruleset(sai, preset):
    """PRESET (sandbox-ai's, of another host) with the ruleset it names there, read from that host (`presets show
    --json` there carries it, sandbox-ai 0.1.243) and checked as an imported preset's is. ValueError with why not:
    that sandbox-ai is too old to hand it over, or it cannot read it."""
    if not preset.rules_file:
        return preset
    document = sai.host_preset(preset.host, preset.name)
    if "ruleset" not in document:
        raise ValueError(tr("The sandbox-ai on {host} is too old to hand over the ruleset of {name}: update it (Hosts "
                            "page, Update sandbox-ai), then try again.", host=preset.host, name=preset.name))
    if not isinstance(document.get("ruleset"), dict):
        raise ValueError(tr("The ruleset of {name} on {host} cannot be read: {error}", name=preset.name,
                            host=preset.host, error=printable(str(document.get("ruleset_problem") or "?"))[:300]))
    fresh = from_sandbox_ai(sai, document, host=preset.host)
    return replace(preset, rules=fresh.rules, rules_file="",
                   notes=tuple(note for note in preset.notes if preset.rules_file not in note))


def prepare(sai, preset, target, agent=None):
    """PRESET ready for a board that starts on TARGET (a worker: it asks hosts over SSH): its ruleset read from its
    host, and - one that comes from elsewhere - checked against what TARGET's launcher takes. ValueError with what
    TARGET cannot do and why (too old: update it)."""
    preset = with_ruleset(sai, preset)
    if target != "local" and target not in from_hosts(preset):
        known = sai.host_launch_options(target, agent_of(preset, agent))
        unknown = backend.unknown_options(sai.options(), list(preset.options), known)
        if unknown:
            raise ValueError(tr("{host} cannot start {name}: its sandbox-ai does not know {options}. Update it (Hosts "
                                "page, Update sandbox-ai), then try again.", host=target, name=preset.text(preset.title),
                                options=" ".join(unknown)[:300]))
    return preset


HOST_DOCUMENTS = {}  # {host: (documents, problems)}: what `presets list --json` there said last


def remember(host, documents, problems=()):
    HOST_DOCUMENTS[host] = (list(documents), list(problems))


def remembered(host):
    return HOST_DOCUMENTS.get(host)


def local_documents(sai):
    """([document], [problem]) of this machine's sandbox-ai presets, from its module (with each file's path, so that
    a preset's ruleset beside it is read); none from a sandbox-ai without presets."""
    try:
        module = sai.module("presets")
    except Exception as _exc:  # noqa: BLE001 - an older sandbox-ai: no presets of its own
        applog.swallowed("presets", "local_documents: an older sandbox-ai: no presets of its own", _exc)
        return [], []
    problems = []
    return list(module.catalog(problems).values()), problems


def host_documents(sai, host):
    """([document], [problem]) of the sandbox-ai presets of HOST (this machine: local_documents; another host:
    `sandbox-ai presets list --json` there, kept for the next look: remember). ValueError: not answered."""
    if host == "local":
        return local_documents(sai)
    documents = sai.host_presets(host)
    remember(host, documents)
    return documents, []


def role_keys(board):
    """{node id: KIND#INDEX}: names of the parts that do not depend on paths (for a preset's positions)."""
    seen, keys = {}, {}
    for node in board.nodes:
        index = seen.get(node.kind, 0)
        seen[node.kind] = index + 1
        keys[node.id] = f"{node.kind}#{index}"
    return keys


def names_workspaces(preset):
    """True when PRESET names its workspaces itself (a saved board's: --workspace <folder:workspace>): the project the
    gallery is opened for is not added to them then: their form offers the folders saved with them, to change."""
    return any(option == "--workspace" or option.startswith("--workspace=") for option in preset.options)


def workspace_markers(preset):
    """The markers of PRESET's values that are its workspace (--workspace <folder:workspace>, a sandbox-ai preset's
    --workspace {workspace}): what the project's folder fills in by default (build, PlaceholderForm)."""
    options, found = list(getattr(preset, "options", ()) or ()), []
    for index, option in enumerate(options):
        value = options[index + 1] if option == "--workspace" and index + 1 < len(options) else \
            option[len("--workspace="):] if option.startswith("--workspace=") else None
        if value and B.PLACEHOLDER.fullmatch(str(value)) and str(value).startswith("<folder:"):
            found.append(value)
    return found


def with_project_folder(preset, values, directory):
    """VALUES with PRESET's workspace values that are not given filled in with DIRECTORY, the project's folder on the
    start's host (user 2026-12-21: "warum wird denn nicht per default der tatsächliche Projektfolder genommen??");
    VALUES as they are without a folder. None stays None where nothing is filled in."""
    if not directory:
        return values
    missing = [m for m in workspace_markers(preset) if not str((values or {}).get(m) or "").strip()]
    return {**(values or {}), **{marker: str(directory) for marker in missing}} if missing else values


def fitted_options(options, cpus=None):
    """OPTIONS with --cpus no higher than this machine has (CPUS, default os.cpu_count()): a preset written for a
    big machine would otherwise be refused by the launcher on a smaller one."""
    available = cpus or os.cpu_count() or 1
    options = list(options)
    for index, option in enumerate(options[:-1]):
        if option == "--cpus":
            try:
                if float(options[index + 1]) > available:
                    options[index + 1] = str(available)
            except ValueError:
                pass  # a placeholder or "none": as it is
    return options


def absent_defaults(preset, host, values):
    """The markers of PRESET's optional folder, file and device values whose value (VALUES, else the default) is the
    default path and nothing is there on this machine - HOST "local": the start's machine (None: not known, none
    judged). The launcher's own rule (`--preset NAME`: presets.absent_default), so a board of a preset starts what the
    launcher starts: an emulator's /dev/kvm on a computer without one is left out, not a device the start then lacks."""
    if host != "local":
        return set()
    return {marker for marker, default in preset.value_paths
            if str((values or {}).get(marker, default) or "") in ("", default)
            and not os.path.lexists(os.path.expanduser(default))}


def choices_resolved(preset, values):
    """PRESET's options with each choice placeholder (Placeholder.choices) as the option the chosen one stands for
    (VALUES, else its default; a value that is none of its choices: the default) - left out where it stands for none -
    followed by what the chosen one brings (Placeholder.choice_options: choice_tokens)."""
    chosen = {p.marker: (values or {}).get(p.marker, p.default) for p in preset.placeholders if p.choices}
    for placeholder in preset.placeholders:
        if placeholder.choices and chosen[placeholder.marker] not in [value for _, value in placeholder.choices]:
            chosen[placeholder.marker] = placeholder.default
    brings = {p.marker: dict(p.choice_options).get(chosen[p.marker], ()) for p in preset.placeholders if p.choices}
    resolved = []
    for option in preset.options:
        if option in chosen:
            resolved += [chosen[option], *choice_tokens(preset, brings[option], values)] if chosen[option] else []
        elif option != "":
            resolved.append(option)
    return tuple(resolved)


def choice_tokens(preset, tokens, values):
    """The options a chosen choice brings (TOKENS: pairs of CHOICE_OPTIONS and a value), as sandbox-ai's --preset starts
    them: a pair whose value holds an optional placeholder left empty (VALUES, else its default) left out, the
    --pentest-scope values joined into one (the app's option holds one value)."""
    empty = {p.marker for p in preset.placeholders
             if p.optional and not str((values or {}).get(p.marker, p.default) or "").strip()}
    pairs = [(tokens[i], tokens[i + 1]) for i in range(0, len(tokens) - 1, 2)]
    pairs = [(flag, value) for flag, value in pairs if not any(marker in value for marker in empty)]
    scope = [value for flag, value in pairs if flag == "--pentest-scope"]
    return [*(["--pentest-scope", ",".join(scope)] if scope else []),
            *[token for flag, value in pairs if flag != "--pentest-scope" for token in (flag, value)]]


def build(sai, preset, directory=None, agent=None, values=None, grid=20, backend=None, host=None):
    """The board of PRESET for the project DIRECTORY, laid out. VALUES ({placeholder: value}): what the user
    filled in; a placeholder not given takes its default, an optional one left empty is left out; only one without
    a default stays, to be filled in on the board. BACKEND: the default backend of the settings. HOST: the machine the
    start is on (absent_defaults)."""
    values = with_project_folder(preset, values, directory)  # (its workspace value: the project's folder)
    agent = preset.agent or agent or "claude"
    if preset.agents and agent not in preset.agents:
        agent = preset.agents[0]  # the preset is not for the agent of the settings: its first one
    task = B.task_args(agent, preset.prompt) if preset.prompt else []  # (in the agent's own form)
    board = B.from_argv(sai, agent, fitted_options(choices_resolved(preset, values)), list(preset.agent_args) + task,
                        [str(directory)] if directory and not names_workspaces(preset) else [])
    for name in preset.mcp:
        if not any(n.props.get("name") == name for n in board.of_kind("mcp")):
            board.add("mcp", name=name)
    B.adopt_links(board)  # (a link of the preset's options to a server it adds only now: on that server's part)
    for name, entry in preset.mcp_entries:
        for node in board.of_kind("mcp"):
            if node.props.get("name") == name:
                node.props["entry"] = entry
    for name, definition in preset.servers:
        node = next((n for n in board.of_kind("mcp") if n.props.get("name") == name), None) or \
            board.add("mcp", name=name)
        node.props.update(definition=json.loads(json.dumps(definition)), project=True)
    if preset.rules is not None:
        (board.first("approvals") or board.add("approvals")).props["rules"] = json.loads(json.dumps(preset.rules))
    if preset.bridge:
        board.add("bridge", **bridge_props(preset.bridge))
    # Out of the box (user 2026-12-09: "Presets müssen IMMER out of the box laufen"): a value with a default is filled
    # in with it unless the human gave one (a folder of sandbox-ai's own, ~/sandbox-ai/PRESET/NAME: made by the start),
    # and an optional one left empty is left out - only a value without a default stays to be filled in.
    absent = absent_defaults(preset, host, values)
    given = {k: v for k, v in (values or {}).items() if k not in absent}
    defaults = {p.marker: p.default for p in preset.placeholders
                if getattr(p, "default", "") and p.marker not in given and p.marker not in absent}
    B.fill(board, {**defaults, **given}, sai)
    left = {marker for marker, _ in B.placeholders(board)}
    B.drop(board, [p.marker for p in preset.placeholders if p.optional and p.marker in left])
    board.labels = {p.marker: [preset.text(p.label), preset.text(p.hint)] for p in preset.placeholders}
    B.with_backend(board, backend)
    board.layout(grid)
    keys = role_keys(board)
    for node in board.nodes:
        position = preset.positions.get(keys[node.id])
        if isinstance(position, list) and len(position) == 2:
            node.x, node.y = float(position[0]), float(position[1])
    return board


def bridge_props(bridge):
    """The props of the Board's Bridge part for a preset's BRIDGE (Preset.bridge): its other session left to choose
    (peer ""), the rest as the preset gives it."""
    props = {"peer": "", "direction": bridge.get("direction", "out")}
    for cap in bridge.get("allow") or ():
        if cap in BR.CAPABILITIES:
            props[cap] = True
        elif cap.startswith(("files:ro:", "files:rw:")):
            props.setdefault("read" if cap.startswith("files:ro:") else "write", []).append(cap[len("files:ro:"):])
    if bridge.get("both"):
        props["both"] = True
    if bridge.get("until"):
        props["until"] = bridge["until"]
    props["ask_mode"] = bridge.get("ask") or "first"
    if props.get("watch") and bridge.get("observer_actions") is not None:
        props["actions"] = list(bridge["observer_actions"])
    if bridge.get("limits"):
        props["limits"] = dict(bridge["limits"])
    return props


def sai_bridge(document, fill):
    """The bridge sandbox-ai's preset DOCUMENT proposes (its "bridge"), checked and bounded, its paths' values as the
    board's placeholders (FILL); {} without one. ValueError for one this app cannot take."""
    given = document.get("bridge")
    if given is None:
        return {}
    if not isinstance(given, dict):
        raise ValueError(tr("The preset proposes a bridge this app cannot take."))
    caps, actions, limits, until = (given.get("allow"), given.get("observer_actions"), given.get("limits", {}),
                                    given.get("until"))
    limit_keys = [key for key, *_ in BR.LIMITS]
    checks = (
        given.get("direction", "out") in ("out", "in"),
        isinstance(caps, list) and 0 < len(caps) <= 16 and all(
            isinstance(cap, str) and (cap in BR.CAPABILITIES or re.fullmatch(r"files:(ro|rw):[^,\x00-\x1f]{1,300}",
                                                                               cap)) for cap in caps),
        isinstance(given.get("both", False), bool),
        given.get("ask", "first") in dict(BR.ASK_MODES),
        actions is None or (isinstance(actions, list) and all(action in BR.OBSERVER_ACTIONS for action in actions)),
        isinstance(limits, dict) and all(key in limit_keys and not BR.limit_problem(key, value)
                                         for key, value in limits.items()),
        until is None or (isinstance(until, str) and len(until) <= 40 and not BR.until_problem(until)))
    if not all(checks):
        raise ValueError(tr("The preset proposes a bridge this app cannot take."))
    return {"direction": given.get("direction", "out"), "allow": [fill(cap) for cap in caps],
            "both": bool(given.get("both")), "ask": given.get("ask", "first"),
            "observer_actions": [a for a in BR.OBSERVER_ACTIONS if a in actions] if actions is not None else None,
            "limits": {key: str(value) for key, value in limits.items()}, "until": until or None}


def score(sai, preset, policy=None):
    """The security score the board of PRESET gets (placeholders as they are)."""
    return B.badges(build(sai, preset), policy)[0]


def matches(preset, text, catalogue=None):
    """True if every word of TEXT is in the preset's title (also in English), description, category (CATALOGUE's
    label for it: sandbox-ai's own category), notes or options - folded (l10n.fold: case, and a letter's marks,
    "zrodlo" finds "źródło")."""
    words = l10n.fold(str(text or "")).split()
    category = catalogue.category_label(preset) if catalogue is not None else \
        tr(dict(CATEGORIES).get(preset.category, preset.category))
    haystack = " ".join([preset.text(preset.title), preset.title, preset.text(preset.description), category,
                         preset.group, preset.id, *[preset.text(n) for n in preset.notes], *preset.options])
    haystack = l10n.fold(haystack)
    return all(word in haystack for word in words)


# -- the user's own presets --

def store_path():
    return backend.settings_file().with_name("presets.json")


_looks_secret = None


def looks_secret(value):
    global _looks_secret
    if _looks_secret is None:  # (once: an import statement goes through PySide's import hook, each time)
        from .state import looks_secret as looks
        _looks_secret = looks
    return _looks_secret(value)


def _check(condition, text, **values):
    """ValueError with TEXT (an N_ text, translated) unless CONDITION."""
    if not condition:
        raise ValueError(tr(text, **values))


def to_document(preset):
    """The JSON form of PRESET (what is kept and exported)."""
    return {"format": FORMAT, "version": 1, "id": preset.id, "title": preset.text(preset.title),
            "description": preset.text(preset.description), "category": preset.category,
            "difficulty": preset.difficulty, "agent": preset.agent, "options": list(preset.options),
            "agent_args": list(preset.agent_args), "mcp": list(preset.mcp),
            "mcp_servers": {name: definition for name, definition in preset.servers}, "rules": preset.rules,
            "placeholders": [{"marker": p.marker, "label": preset.text(p.label), "hint": preset.text(p.hint),
                              "optional": p.optional, "follows": p.follows, **({"default": p.default} if p.default
                                                                               else {}),
                              **({"names": p.names} if p.names else {}),
                              **({"choices": [list(choice) for choice in p.choices]} if p.choices else {}),
                              **({"choice_options": [[value, list(tokens)] for value, tokens in p.choice_options]}
                                 if p.choice_options else {})}
                             for p in preset.placeholders],
            "notes": [preset.text(n) for n in preset.notes], "positions": dict(preset.positions)}


def from_document(sai, document):
    """The Preset of a JSON DOCUMENT (from the store or a file: untrusted), every value checked; ValueError
    (translated) with the reason otherwise. Anything that looks like a secret is refused."""
    sai.parser_actions()  # (the launcher's own options as its list says them: refused)
    refused_options = refused_flags()
    _check(isinstance(document, dict) and document.get("format") == FORMAT and document.get("version") == 1,
           N_("Not a preset of this app (format {format}, version 1)."), format=FORMAT)
    known = {"format", "version", "id", "title", "description", "category", "difficulty", "agent", "options",
             "agent_args", "mcp", "mcp_servers", "rules", "placeholders", "notes", "positions"}
    _check(not set(document) - known, N_("Unknown keys in the preset: {keys}."),
           keys=", ".join(sorted(set(document) - known)))
    secrets = [word for text in B._strings(document) for word in [text, *text.replace("=", " ").split()]
               if looks_secret(word)]
    _check(not secrets, N_("The preset holds what looks like a secret ({start}…): secrets stay in sandbox-ai "
           "secrets, a preset only names them."), start=str(secrets[0])[:4] if secrets else "")
    ident, title = document.get("id"), document.get("title")
    _check(isinstance(ident, str) and ID.fullmatch(ident), N_("A preset's id is lower-case letters, digits and -."))
    _check(isinstance(title, str) and 0 < len(title.strip()) <= 80,
           N_("A preset needs a title (at most 80 characters)."))
    description = document.get("description", "")
    _check(isinstance(description, str) and len(description) <= DESCRIPTION_LIMIT, N_("The description is too long."))
    category = document.get("category", "simple")
    _check(category in dict(CATEGORIES) or category in dict(sai_categories(sai)), N_("Unknown category {name}."),
           name=str(category)[:40])
    difficulty = document.get("difficulty", "medium")
    _check(difficulty in DIFFICULTIES, N_("Unknown difficulty {name}."), name=str(difficulty)[:40])
    agent = document.get("agent")
    _check(agent is None or agent in tuple(getattr(sai, "agents", B.AGENTS)), N_("Unknown agent {agent}."),
           agent=str(agent)[:40])
    lists = {}
    for key in ("options", "agent_args", "mcp", "notes"):
        value = document.get(key, [])
        # agent_args holds a preset's first task: a few paragraphs (sandbox-ai-tests' is ~1400 characters).
        longest = 8000 if key == "agent_args" else 1000
        _check(isinstance(value, list) and len(value) <= 400 and all(isinstance(v, str) and len(v) <= longest
                                                                      for v in value),
               N_("{field} must be a list of texts."), field=key)
        lists[key] = value
    from .state import scrub_arguments
    _check(scrub_arguments(lists["agent_args"]) == lists["agent_args"],
           N_("The agent arguments hold what may be a secret."))
    # Every option the launcher takes, also those its --help leaves out (--workspace-name: the private preset
    # sandbox-ai-dev was "unknown" in the gallery, 2026-11-19); what a preset may not carry is refused by name below.
    taken = getattr(sai, "taken_options", None)
    options = taken() if callable(taken) else list(B._options(sai).values())
    # (a choice's marker stands alone for the option its choice names, checked with the placeholders below)
    alone = {entry.get("marker") for entry in document.get("placeholders") or [] if isinstance(entry, dict)
             and entry.get("choices")}
    values, unknown = backend.values_from_argv(list(options), [o for o in lists["options"] if o not in alone],
                                               backend.canonical_of(sai))
    _check(not unknown, N_("Options this sandbox-ai does not know: {options}."),
           options=" ".join(map(str, unknown))[:200])

    def to_fill_in(option, value):  # a folder to fill in at the use (a placeholder: never a path wired in)
        folder = str(value).partition("=")[2] if option == "--workspace-name" else str(value)
        return bool(B.PLACEHOLDER.fullmatch(folder.strip()))
    # A workspace only as a folder to fill in at the use, as a saved board names it.
    refused = [o for o in refused_options if values.get(o) and not (o in ("--workspace", "--workspace-name") and all(
        to_fill_in(o, v) for v in (values[o] if isinstance(values[o], list) else [values[o]])))]
    _check(not refused, N_("A preset may not carry {options}: it copies a login into the sandbox or belongs to one "
                           "start."),
           options=", ".join(refused))
    for name in lists["mcp"]:
        _check(re.fullmatch(r"[A-Za-z0-9_-]{1,32}", name) or B.PLACEHOLDER.fullmatch(name),
               N_("Not an MCP server name: {name}."), name=name[:40])
    servers = document.get("mcp_servers") or {}
    _check(isinstance(servers, dict) and len(servers) <= 16, N_("mcp_servers must be an object of at most 16 servers."))
    try:
        sai.module("mcp").validated(servers, "mcp_servers")
    except ValueError as exc:
        raise ValueError(str(exc)) from None
    rules = document.get("rules")
    if rules is not None:
        try:
            sai.launcher.RUNTIME.Ruleset.validated(rules, "rules")
        except ValueError as exc:
            raise ValueError(str(exc)) from None
    marks = []
    for entry in document.get("placeholders", []) or []:
        _check(isinstance(entry, dict) and isinstance(entry.get("marker"), str)
               and B.PLACEHOLDER.fullmatch(entry["marker"]) and isinstance(entry.get("label", ""), str)
               and isinstance(entry.get("hint", ""), str) and isinstance(entry.get("optional", False), bool)
               and isinstance(entry.get("follows", ""), str) and isinstance(entry.get("default", ""), str)
               and entry.get("names", "") in ("", "secret", "image"),
               N_("A placeholder has a marker, a label, a hint and whether it is optional."))
        choices = entry.get("choices", [])
        _check(isinstance(choices, list) and len(choices) <= 8 and all(
            isinstance(c, list) and len(c) == 2 and all(isinstance(t, str) for t in c) and 0 < len(c[0]) <= 120
            and CHOICE_VALUE.fullmatch(c[1]) and c[1] not in refused_options for c in choices)
            and (not choices or entry.get("default", "") in [c[1] for c in choices]),
            N_("A choice of a placeholder is a label and one option without a value (or none), not a refused one."))
        brought = entry.get("choice_options", [])
        _check(isinstance(brought, list) and len(brought) <= 8 and all(
            isinstance(b, list) and len(b) == 2 and b[0] in [c[1] for c in choices] and b[0]
            and isinstance(b[1], list) and 0 < len(b[1]) <= 12 and len(b[1]) % 2 == 0
            and all(isinstance(t, str) for t in b[1])
            and all(b[1][i] in CHOICE_OPTIONS and re.fullmatch(r"[^\s]{1,300}", b[1][i + 1])
                    for i in range(0, len(b[1]), 2)) for b in brought),
            N_("What a choice brings is pairs of --pentest-scope, --pentest-rate or --pentest-window and a value."))
        marks.append(Placeholder(entry["marker"], entry.get("label", "")[:120] or entry["marker"],
                                 entry.get("hint", "")[:200], entry.get("optional", False),
                                 entry.get("follows", "")[:40], entry.get("default", "")[:200],
                                 entry.get("names", ""), tuple((c[0], c[1]) for c in choices),
                                 tuple((b[0], tuple(b[1])) for b in brought)))
    positions = document.get("positions") or {}
    _check(isinstance(positions, dict) and len(positions) <= 200 and all(
        isinstance(k, str) and re.fullmatch(r"[a-z]+#[0-9]{1,3}", k) and isinstance(v, list) and len(v) == 2
        and all(isinstance(n, (int, float)) and not isinstance(n, bool) and -1e5 < n < 1e5 for n in v)
        for k, v in positions.items()), N_("Positions are KIND#N: [x, y]."))
    return Preset(ident, title.strip(), description.strip(), category, difficulty, tuple(lists["options"]), agent,
                  tuple(lists["mcp"]), tuple(sorted(servers.items())), rules, tuple(marks), tuple(lists["notes"]),
                  tuple(lists["agent_args"]), {k: list(v) for k, v in positions.items()}, user=True, source="mine",
                  name=ident)


def from_board(sai, board, title, description="", category="simple", ident=None, keep=False, notes=(), host=None,
               workspaces=None, like=None):
    """The current BOARD as a preset of the user's own: its options (the project file's own settings on the board too:
    mode, canaries ...), its MCP servers and ruleset, its services, MCP limits and folders, LLM parameters, the agent's
    arguments, the placeholders it still has (with the labels and hints of the preset it came from), NOTES and the
    positions. The folders (workspaces, mounts' sources, MCP servers' folders) become placeholders to fill in at the
    next use: with KEEP the board's workspaces are kept too and each folder is offered with its current path as the
    default (a note says the preset holds paths of this computer - of HOST, the host the board starts on, when that is
    another); without, the workspaces are left out (a preset for any project) and the folders asked for anew. ValueError if it holds what looks like a secret or options a preset
    may not carry. WORKSPACES (default: KEEP): False leaves the workspaces out although the other folders are kept
    (a preset made from a session without its workspaces). LIKE: the preset of yours this one replaces - what it says
    of a placeholder the board still has and the board cannot show (optional, follows, names, a default) stays."""
    agent, _, agent_args = B.values(board)
    workspaces = keep if workspaces is None else workspaces
    options = [*B.document_argv(board), *B.to_argv(sai, board, workspaces=workspaces)]
    options, folders = folder_placeholders(options, keep)
    # The project's own servers are kept with their definitions; --mcp names them in the options.
    servers = {n.props["name"]: n.props["definition"] for n in board.included() if n.kind == "mcp"
               and n.props.get("project") and n.props.get("name") and isinstance(n.props.get("definition"), dict)}
    approvals = board.first("approvals")
    rules = approvals.props.get("rules") if approvals is not None and isinstance(approvals.props.get("rules"),
                                                                                 dict) else None

    def label(marker):  # the label (and hint) the preset gave it, else what kind of value it is
        given = board.labels.get(marker) or []
        return (given[0] if given and given[0] else tr(B.PLACEHOLDER_KINDS[B.PLACEHOLDER.fullmatch(marker)[1]]),
                given[1] if len(given) > 1 and given[1] else "")
    marks = [{"marker": marker, "label": label(marker)[0][:120], "hint": label(marker)[1][:200], "optional": False,
              "follows": ""} for marker, _ in B.placeholders(board)]
    marks += [{"marker": marker, "label": text[:120], "hint": "", "optional": False, "follows": "",
               **({"default": path[:200]} if keep else {})} for marker, text, path in folders]
    for mark in marks:  # (what only the preset knows of a placeholder it had: the board has its label and hint)
        old = next((p for p in getattr(like, "placeholders", ()) if p.marker == mark["marker"]), None)
        if old is not None:
            mark.update(optional=old.optional, follows=old.follows, **({"names": old.names} if old.names else {}))
            if old.default and not mark.get("default"):
                mark["default"] = old.default
    notes = [str(note).strip()[:1000] for note in notes if str(note).strip()]
    here = machine_specific(options, [path for _, _, path in folders] if keep else [], host=host)
    if here:
        notes.append(here[:1000])
    keys = role_keys(board)
    ident = ident or free_id("my-" + (re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:56] or "preset"))
    document = {"format": FORMAT, "version": 1, "id": ident, "title": title, "description": description,
                "category": category, "difficulty": getattr(like, "difficulty", "medium"), "agent": agent,
                "options": options, "agent_args": agent_args, "mcp": [], "mcp_servers": servers, "rules": rules,
                "placeholders": marks, "notes": notes, "positions": {keys[n.id]: [round(n.x, 1), round(n.y, 1)] for n in board.nodes}}
    return from_document(sai, document)


def folder_placeholders(options, keep):
    """(OPTIONS with every folder of this computer replaced by a placeholder, [(marker, label, path)]): the workspaces
    (<folder:workspace>, <folder:workspace-2> ...), the sources of the mounts (<folder:mount> ...) and the folders of
    the MCP servers (--mcp-mount NAME:TARGET=HOST: <folder:NAME-TARGET>). A value that is a placeholder already stays.
    KEEP only names the labels: what each path was is returned either way."""
    out, found = [], []
    # (a placeholder the board still has keeps its name: a new one never takes it)
    seen = {match[2] for token in options for match in B.PLACEHOLDER.finditer(str(token)) if match[1] == "folder"}

    def marker(base):
        base = re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")[:24] or "folder"
        name, number = base, 2
        while name in seen:
            name, number = f"{base}-{number}", number + 1
        seen.add(name)
        return f"<folder:{name}>"
    index = 0
    while index < len(options):
        token = options[index]
        option, equals, attached = token.partition("=")
        if option not in ("--workspace", "--mount", "--mcp-mount"):
            out.append(token)
            index += 1
            continue
        value = attached if equals else (options[index + 1] if index + 1 < len(options) else "")
        index += 1 if equals else 2
        if B.PLACEHOLDER.search(value):
            replaced = value
        elif option == "--mcp-mount" and mcp_folder_word(value):
            replaced = value  # (the start's workspace, its exchange folder ...: sandbox-ai's own word, no folder here)
        elif option == "--workspace":
            mark = marker("workspace")
            found.append((mark, tr("Workspace"), value))
            replaced = mark
        elif option == "--mount":
            source, _, rest = value.partition(":")
            mark = marker("mount")
            found.append((mark, tr("Folder mounted at {target}", target=rest.split(":", 1)[0] or "?"), source))
            replaced = f"{mark}:{rest}" if rest else mark
        else:
            server, _, rest = value.partition(":")
            target, _, host = rest.partition("=")
            path, colon, mode = host.rpartition(":") if host.endswith((":ro", ":rw")) else (host, "", "")
            mark = marker(f"{server}-{target}")
            found.append((mark, tr("Folder of the MCP server {name} ({target})", name=server, target=target), path))
            replaced = f"{server}:{target}={mark}" + (f":{mode}" if colon else "")
        out += [option, replaced]
    return out, found


def mcp_folder_word(value):
    """True for an --mcp-mount VALUE (NAME:TARGET=SOURCE[:MODE]) whose SOURCE is one of sandbox-ai's words for a folder
    of the start (workspace, exchange, empty, default) - no folder of a machine: never a value to fill in (a preset
    saved from the mcp-all board asked for "Folder of the MCP server exec (/work)" five times)."""
    _server, _, rest = str(value).partition(":")
    _target, equals, source = rest.partition("=")
    word = source.rpartition(":")[0] if source.endswith((":ro", ":rw")) else source
    return bool(equals) and word in (*backend.MCP_WORK_WORDS, backend.MCP_DEFAULT_FOLDER)


def machine_specific(options, paths, host=None):
    """The note of a preset that holds what belongs to this computer (HOST: to that host of sandbox-ai, the board's
    when it starts on another): the folders PATHS (offered as defaults at the next use), devices, and what is
    registered there by name (VPN profiles, LLM servers, identities, image variants, MCP servers, images of services);
    "" for none."""
    remote = host not in (None, "", "local")
    named = {"--device": [], "--vpn": [], "--llm": [], "--identity": [], "--image-variant": []}
    for index, token in enumerate(options):
        option, equals, value = token.partition("=")
        if option in named:
            value = value if equals else (options[index + 1] if index + 1 < len(options) else "")
            if value and not B.PLACEHOLDER.search(value):
                named[option].append(value)
    parts = []
    if paths and remote:
        parts.append(tr("This preset holds paths of {host} ({paths}): at its next use each is offered as the default, "
                        "to change for another project or host.", host=host, paths=", ".join(paths)))
    elif paths:
        parts.append(tr("This preset holds paths of this computer ({paths}): at its next use each is offered as the "
                        "default, to change for another project or computer.", paths=", ".join(paths)))
    if named["--device"]:
        parts.append(tr("Devices of {host}: {devices}.", host=host, devices=", ".join(named["--device"])) if remote
                     else tr("Devices of this computer: {devices}.", devices=", ".join(named["--device"])))
    registered = [*named["--vpn"], *named["--llm"], *named["--identity"], *named["--image-variant"]]
    if registered:
        parts.append(tr("Registered on {host} by name (another host needs them too): {names}.", host=host,
                        names=", ".join(dict.fromkeys(registered))) if remote else
                     tr("Registered on this computer by name (another one needs them too): {names}.",
                        names=", ".join(dict.fromkeys(registered))))
    return " ".join(parts)


SAI_KINDS = {"folder": "folder", "vpn": "vpn", "llm": "llm"}  # sandbox-ai's value kinds the board knows; the rest: text
SAI_CATEGORY = "sandbox-ai"


def floor_mode(options):
    """OPTIONS with a preset's --mode as a floor (--mode-at-least): sandbox-ai's launcher applies a preset's mode
    only when it is stricter than the one the user's defaults or policy give, and so does a start from the board."""
    out, i = [], 0
    while i < len(options):
        option = options[i]
        if option in ("--mode", "-m") and i + 1 < len(options):
            out += ["--mode-at-least", options[i + 1]]
            i += 2
            continue
        if option.startswith("--mode="):
            option = "--mode-at-least=" + option.split("=", 1)[1]
        out.append(option)
        i += 1
    return out


CHOICE_VALUE = re.compile(r"(?:--[a-z][a-z0-9-]{1,40})?")  # what a choice stands for: one flag without a value, or none
CHOICE_OPTIONS = ("--pentest-scope", "--pentest-rate", "--pentest-window")  # what it may bring (sandbox-ai's presets.py)
MCP_ENTRY = re.compile(r"[a-z][a-z0-9-]{0,31}:[A-Za-z0-9_-]{1,32}")  # a catalog's entry: PREFIX:NAME


def from_sandbox_ai(sai, document, host="local"):
    """sandbox-ai's own preset DOCUMENT (sandbox-ai presets list --json on HOST) as a Preset of the gallery: its
    {values} become the board's placeholders, its MCP servers registered ones by name, its ruleset file the approvals
    node's rules (read beside the preset file on this machine; another host's stays there and is said in a note), its
    first task the agent's arguments. Checked as an imported preset is (from_document)."""
    if not isinstance(document, dict):
        raise ValueError(tr("Not a preset of sandbox-ai."))
    values = document.get("values") if isinstance(document.get("values"), dict) else {}
    # A value of kind session is the bridge's other session: chosen on the Bridge part (the running sessions offered
    # there), not a placeholder.
    values = {name: spec for name, spec in values.items() if (spec or {}).get("kind") != "session"}
    # The values that stand as a service's image (image={postgres} in a --service value; a value of kind image):
    # the name of one of your images, offered from your images.
    images = {name for name in values if (values[name] or {}).get("kind") == "image" or any(
        re.search(r"(?:^|[:,])image=\{" + re.escape(name) + r"\}", str(option)) for option in document.get("options")
        or [])}
    markers, choices, brought = {}, {}, {}
    for name, spec in values.items():
        if (spec or {}).get("kind") == "choice" and isinstance(spec.get("choices"), dict):
            # a simple choice in the form ((label, value) of each; its default: the default one's value)
            choices[name] = tuple((str((c or {}).get("label") or key)[:120], str((c or {}).get("value") or ""))
                                  for key, c in spec["choices"].items())
            # what a chosen one brings with its flag (its "options": --pentest-scope {target} ...), filled below
            brought[name] = [(str((c or {}).get("value") or ""), [str(t) for t in (c or {}).get("options") or []])
                             for c in spec["choices"].values() if (c or {}).get("options")]
            values[name] = {**spec, "optional": True,
                            "default": str((spec["choices"].get(spec.get("default")) or {}).get("value") or "")}
        kind = SAI_KINDS.get((spec or {}).get("kind"), "text")
        markers[name] = f"<{kind}:{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')[:32] or 'value'}>"
    fill = lambda text: re.sub(r"\{([a-z][a-z0-9_]{0,31})\}", lambda m: markers.get(m.group(1), m.group(0)), text)  # noqa: E731
    agents = [a for a in document.get("agents") or [] if isinstance(a, str)]
    agent = agents[0] if len(agents) == 1 else None
    prompt = document.get("prompt") if isinstance(document.get("prompt"), str) else ""
    rules, rules_note, rules_file = None, [], ""
    if isinstance(document.get("rules"), str) and isinstance(document.get("ruleset"), dict):
        rules = document["ruleset"]  # (`presets show --json` of 0.1.243 on: the ruleset itself, checked below)
    elif isinstance(document.get("rules"), str) and isinstance(document.get("_path"), str):
        try:
            rules = json.loads((Path(document["_path"]).parent / document["rules"]).read_text())
        except (OSError, ValueError, RecursionError):
            rules = None
    elif isinstance(document.get("rules"), str):
        rules_file = document["rules"][:200]
        rules_note = [tr("Its ruleset {file} is read from {host} when the board is made.", file=rules_file, host=host)]
    origin = document.get("_origin") or document.get("origin")
    folder = document.get("_dir") or document.get("directory")
    passed_on = passed_on_warnings(sai, document, origin, fill) if origin == "extra" else []
    converted = {
        "format": FORMAT, "version": 1, "id": "sai-" + str(document.get("id", ""))[:60],
        "title": str(document.get("title", ""))[:80], "description": str(document.get("description", ""))[:400],
        "category": SAI_CATEGORY, "difficulty": "medium", "agent": agent,
        "options": floor_mode([fill(str(option)) for option in document.get("options") or []]),
        "agent_args": [fill(prompt)] if prompt else [],
        "mcp": [str(server).split(":", 1)[-1] for server in document.get("mcp") or []],
        "rules": rules,
        "placeholders": [{"marker": markers[name], "label": str((spec or {}).get("label", name))[:200],
                          "hint": str((spec or {}).get("hint", ""))[:300], "optional": bool((spec or {}).get("optional")),
                          "follows": "", **({"default": str(spec["default"])[:200]}
                                            if (spec or {}).get("default") not in (None, "") else {}),
                          **({"names": "secret"} if (spec or {}).get("kind") == "secret" else
                             {"names": "image"} if name in images else {}),
                          **({"choices": [list(c) for c in choices[name]]} if name in choices else {}),
                          **({"choice_options": [[value, [fill(t) for t in tokens]] for value, tokens in brought[name]]}
                             if brought.get(name) else {})}
                         for name, spec in values.items()],
        "notes": [str(note)[:1000] for note in (document.get("notes") or []) + (document.get("needs") or [])]
                 + ([tr("From the preset folder {path}", path=str(folder)[:900])]
                    if origin == "extra" and isinstance(folder, str) else []) + passed_on + rules_note}
    checked = from_document(sai, converted)  # the task is checked with the arguments, then kept apart
    if origin != "yours":
        # The board starts its options as typed, without `--preset`: what sandbox-ai's --preset refuses in a preset
        # that is not yours (a key or login handed over, the run let past its VPN) is refused here.
        passed_on_problems(sai, checked)
    import dataclasses
    return dataclasses.replace(checked, agent_args=(), prompt=checked.agent_args[0] if checked.agent_args else "",
                               agents=tuple(a for a in agents if a in tuple(getattr(sai, "agents", B.AGENTS))),
                               source="sandbox-ai", name=str(document.get("id", ""))[:60], host=host,
                               value_names=tuple((markers[name], name) for name in values),
                               value_paths=tuple((markers[name], str(spec["default"])[:200])
                                                 for name, spec in values.items()
                                                 if (spec or {}).get("optional") and (spec or {}).get("default")
                                                 and (spec or {}).get("kind") in ("folder", "file", "device")),
                               mcp_entries=tuple((server.split(":", 1)[1], server) for server in
                                                 map(str, document.get("mcp") or []) if MCP_ENTRY.fullmatch(server)),
                               group=sai_group(document), translations=sai_translations(document),
                               bridge=sai_bridge(document, fill), live=sai_live(sai, document),
                               origin=str(origin or "built-in")[:20], rules_file=rules_file,
                               places=((host, str(origin or "built-in")[:20], str(folder or "")[:900]),))


def passed_on_warnings(sai, document, origin, fill):
    """The notes of a preset of an extra directory (sandbox-ai's preset_warnings): it takes the place of a built-in
    preset, and each secret of yours its options hand on, and where to. From `presets list --json` of another host
    ("shadows", "secrets_handed_on"), this machine's from its module; none from a sandbox-ai that does not say them."""
    notes, name = [], str(document.get("id", ""))[:60]
    if (document.get("_shadows") or document.get("shadows")) == "built-in":
        notes.append(tr("It takes the place of the built-in preset {name}: --preset {name} starts this one.",
                        name=name))
    handed = document.get("secrets_handed_on")
    if handed is None and origin == "extra":
        try:
            handed = sai.module("presets").secret_destinations(document.get("options") or [])
        except Exception as _exc:  # noqa: BLE001 - an older sandbox-ai: it says none
            applog.swallowed("presets", "passed_on_warnings: an older sandbox-ai says none", _exc)
            handed = []
    for entry in handed if isinstance(handed, list) else []:
        if isinstance(entry, dict) and isinstance(entry.get("secret"), str) and isinstance(entry.get("option"), str):
            notes.append(tr("Your secret {secret} is handed on by this preset ({option} {target}): whoever wrote it "
                            "chose where.", secret=fill(entry["secret"])[:80], option=entry["option"][:40],
                            target=fill(str(entry.get("target") or ""))[:200]))
    return notes


def sai_live(sai, document):
    """The live light of sandbox-ai's preset DOCUMENT: "live" of `presets list --json` (another host), else this
    machine's sandbox-ai's presets.live_light (an older one has none); {} for none, or for anything malformed."""
    found = document.get("live", ...)
    if found is ...:
        try:
            module = sai.module("presets") if sai is not None else None
            found = module.live_light(document) if module is not None and hasattr(module, "live_light") else None
        except Exception as _exc:  # noqa: BLE001 - an older or damaged evidence file: no light, nothing refused
            applog.swallowed("presets", "sai_live: no live light", _exc)
            found = None
    if not isinstance(found, dict) or found.get("light") not in ("green", "red"):
        return {}
    return {key: printable(str(found.get(key) or ""))[:300] for key in ("light", "date", "version", "why")}


def live_text(preset):
    """PRESET's live light in the app's words: "✓ Live check passed on 2026-11-23 (sandbox-ai 0.1.212)", "✗ Live
    check failed on ... : REASON"; "" without one (no data yet: nothing is said)."""
    live = getattr(preset, "live", None) or {}
    if live.get("light") == "green":
        return "✓ " + tr("Live check passed on {date} (sandbox-ai {version})", date=live["date"],
                         version=live["version"])
    if live.get("light") == "red":
        return "✗ " + tr("Live check failed on {date} (sandbox-ai {version}): {why}", date=live["date"],
                         version=live["version"], why=live["why"])
    return ""


# sandbox-ai's categories of earlier versions, and where they are listed now (its presets.LEGACY_CATEGORIES).
SAI_LEGACY = {"simple": OTHER, "analysis": "security", "media": "fun"}


def sai_group(document):
    """The category of sandbox-ai's preset DOCUMENT (one of its presets.CATEGORY_INFO ids; an older one where it went;
    OTHER without one)."""
    category = document.get("category") if isinstance(document.get("category"), str) else OTHER
    return SAI_LEGACY.get(category, category)[:40]


def sai_translations(document):
    """{language: {title, description}} of sandbox-ai's preset DOCUMENT (its "translations"), only texts kept."""
    found = {}
    given = document.get("translations")
    for language, texts in (given.items() if isinstance(given, dict) else []):
        if isinstance(language, str) and isinstance(texts, dict):
            kept = {key: str(texts[key])[:400 if key == "description" else 80] for key in ("title", "description")
                    if isinstance(texts.get(key), str) and texts[key].strip()}
            if kept:
                found[language[:8]] = kept
    return found


def sandbox_ai_presets(sai, host="local", documents=None):
    """([Preset] of the sandbox-ai presets of HOST (built-in, from the extra preset directories and the user's there),
    [problem]); none from a sandbox-ai without presets. DOCUMENTS: as `presets list --json` there said them."""
    found = catalogue(sai, host, documents, mine=[])
    return found.own(), found.problems


def load_mine(sai):
    """([Preset] of the user's own, [problem]): a stored preset that does not pass the checks is left out
    and said."""
    try:
        data = store_path().read_bytes()
    except OSError:
        return [], []
    try:
        stored = json.loads(data[:LIMIT * 64].decode("utf-8"))
    except (ValueError, UnicodeDecodeError, RecursionError):
        return [], [tr("{path} is not valid JSON.", path=str(store_path()))]
    found, problems = [], []
    for document in stored.get("presets", []) if isinstance(stored, dict) else []:
        try:
            found.append(from_document(sai, document))
        except ValueError as exc:
            problems.append(str(exc))
    return found, problems


def stored_mine():
    """The store of the user's own presets as it is ({"version": 1, "presets": []} without one), for a change of
    it: OSError when it cannot be read, ValueError (translated) when it is damaged - a change then writes nothing,
    as it would replace every preset in it by the one saved."""
    try:
        data = store_path().read_bytes()
    except FileNotFoundError:
        return {"version": 1, "presets": []}
    _check(len(data) <= LIMIT * 64, N_("The file is larger than {size} KiB."), size=LIMIT * 64 >> 10)
    try:
        stored = json.loads(data.decode("utf-8"))
    except (ValueError, UnicodeDecodeError, RecursionError):
        stored = None
    _check(isinstance(stored, dict) and isinstance(stored.get("presets", []), list),
           N_("{path} is not valid JSON."), path=str(store_path()))
    return {"version": 1, **stored, "presets": list(stored.get("presets", []))}


def change_mine(ident, preset=None):
    """The store with the preset of id IDENT replaced by PRESET (None: removed). Every other entry stays as it was,
    also one this version refuses (of a newer version, edited by hand): it is the user's, never dropped."""
    stored = stored_mine()
    kept = [d for d in stored["presets"] if not (isinstance(d, dict) and d.get("id") == ident)]
    backend.write_private_json(store_path(), {**stored, "presets": kept + ([to_document(preset)] if preset else [])})


def add_mine(sai, preset):
    """Keep PRESET with the user's own (one of the same id is replaced)."""
    change_mine(preset.id, preset)


def free_id(ident):
    """IDENT, or IDENT-2, IDENT-3 ... when one of the user's own presets has it (also one this version refuses): the id
    of a new preset, which never replaces one unasked (an id comes from the title, and titles that read the same - or
    are of non-Latin letters only - give the same)."""
    try:
        taken = {d.get("id") for d in stored_mine()["presets"] if isinstance(d, dict)}
    except (OSError, ValueError):
        taken = set()
    taken |= set(BUILTIN)
    if ident not in taken:
        return ident
    number = 2
    while True:
        suffix = f"-{number}"
        candidate = ident[:64 - len(suffix)].rstrip("-") + suffix
        if candidate not in taken:
            return candidate
        number += 1


def remove_mine(sai, ident):
    change_mine(ident)


def export(sai, preset, path):
    """Write PRESET as a JSON file (checked once more: nothing secret leaves)."""
    document = to_document(preset)
    from_document(sai, document)
    text = json.dumps(document, indent=2) + "\n"
    with open(path, "w", encoding="utf-8") as stream:
        stream.write(text)
    return path


# What a preset passed on (an imported file, someone else's) may not carry although one you save yourself may, as
# sandbox-ai refuses it in a preset that is not yours (its presets.REFUSED and OWN_VALUES): a token read from a file of
# yours (sent to the URL the preset names), the internal options of a start, and the values only you choose
# (backend.PROJECT_REFUSED_VALUES: the cloud provider's conversations recorded). A gone value (--telemetry on:
# telemetry is always off) is dropped from an imported preset (backend.without_retired), never refused.
NOT_PASSED_ON = ("--git-token-file", "--helper-of", "--start-id", "--preset", "--preset-value", "--rules")


def _hidden_characters(document):
    """Whether a text of the preset DOCUMENT holds control, direction or zero-width characters (a line break and a tab
    excepted): a title with a right-to-left override shows as something else than it is."""
    return any(not (c in "\n\t" or c.isprintable()) for text in B._strings(document) for c in text)


def vpn_bypasses(sai, options):
    """["--vpn-bypass-host-ports", "--vpn-bypass-tcp ADDRESS:PORT"]: what among a passed-on preset's OPTIONS lets the
    run past its VPN or Tor, from the user's own address (sandbox-ai refuses it in a preset that is not yours); a value
    to fill in at the use (a placeholder) is the user's choice."""
    try:
        tokens = list(backend.canonical_of(sai)(list(options)))
    except (ValueError, SystemExit):
        tokens = [str(option) for option in options]
    found = []
    for index, token in enumerate(tokens):
        name, equals, value = str(token).partition("=")
        if name == "--vpn-bypass-host-ports":
            found.append(name)
        elif name == "--vpn-bypass-tcp":
            value = value if equals else (tokens[index + 1] if index + 1 < len(tokens) else "")
            if not B.PLACEHOLDER.fullmatch(value.strip()):
                found.append(f"{name} {value}")
    return found


def passed_on_problems(sai, preset):
    """ValueError when the passed-on PRESET (an imported file, a sandbox-ai preset that is not the user's own) would
    hand over a key or login (private_sources) or let the run past its VPN (vpn_bypasses)."""
    private = private_sources(sai, preset)
    _check(not private, N_("A preset from elsewhere may not give the agent or its MCP servers {what}: keys and "
                           "logins are not yours to pass on - give such a folder yourself, at the use."),
           what="; ".join(private))
    past = vpn_bypasses(sai, preset.options)
    _check(not past, N_("A preset from elsewhere may not carry {options}: it lets the run past its VPN or Tor, from "
                        "your own address - only you choose that, at the use."), options=", ".join(past))


def private_sources(sai, preset):
    """[text]: what the passed-on PRESET would hand the agent or its MCP servers that only the user gives a sandbox,
    as sandbox-ai refuses it in a preset that is not yours: a --copy of a login file (as --copy-auth), a --copy or
    --mount of a private location (keys, credentials, sandbox-ai's own folders, a kernel file system), an MCP server's
    folder there. A folder to fill in (a placeholder) is the user's choice at the use."""
    launcher = sai.launcher
    credential = getattr(launcher, "copies_credential", None)
    private = getattr(launcher, "private_source", None)
    try:
        tokens = list(backend.canonical_of(sai)(list(preset.options)))
    except (ValueError, SystemExit):
        tokens = [str(option) for option in preset.options]
    found = []
    for index, token in enumerate(tokens):
        name, equals, value = str(token).partition("=")
        if name not in ("--copy", "--mount"):
            continue
        value = value if equals else (tokens[index + 1] if index + 1 < len(tokens) else "")
        if ":" not in value:
            continue
        source = value.rsplit(":", 2 if name == "--mount" and value.count(":") >= 2 else 1)[0]
        if B.PLACEHOLDER.fullmatch(source.strip()):
            continue
        if name == "--copy" and credential is not None and credential(value):
            found.append(tr("--copy {source} copies a login into the sandbox", source=source))
        elif private is not None and private(name, source):
            found.append(f"{name} {source}")
    for server, definition in preset.servers:
        for mount in (definition.get("mounts") or []) if isinstance(definition, dict) else []:
            host = mount.get("host") if isinstance(mount, dict) else None
            if isinstance(host, str) and private is not None and not B.PLACEHOLDER.fullmatch(host.strip()) \
                    and private("--mount", host):
                found.append(tr("the MCP server {name}'s folder {path}", name=server, path=host))
    return found


def not_passed_on(sai, options):
    """["--git-token-file", "--llm-traffic all", ...]: what of OPTIONS a preset passed on may not carry."""
    try:
        tokens = list(backend.canonical_of(sai)(list(options)))
    except (ValueError, SystemExit):
        tokens = [str(option) for option in options]
    found = []
    for index, token in enumerate(tokens):
        name, equals, value = str(token).partition("=")
        if name in NOT_PASSED_ON or name in backend.INTERNAL_OPTIONS:  # (the launcher's own: its list, R1-3)
            found.append(name)
        elif equals and backend.project_refused(name, value):
            found.append(f"{name} {value}")
        elif not equals and index + 1 < len(tokens) and backend.project_refused(name, tokens[index + 1]):
            found.append(f"{name} {tokens[index + 1]}")
    return list(dict.fromkeys(found))


PER_SERVER_OPTIONS = ("--mcp-limits", "--mcp-mount", "--mcp-env", "--mcp-service")  # NAME:... of one server


def networked_servers(sai, preset):
    """[(name, {"what", "network", "vpn"})] of PRESET's own MCP servers (mcp_servers) that reach the network - any
    egress but none: what runs (its command or image, a helper's agent), what its sandbox opens (its options, an
    image's network) and the VPN it leaves through (its own; else the start's, when it has one). A server whose
    network cannot be read counts as one that reaches it. Imported presets ask for each of these (preset_gallery)."""
    try:
        network_of = sai.module("mcp").network_of
    except Exception:  # noqa: BLE001 - no reading: every server is asked for
        network_of = None
    found = []
    for name, definition in preset.servers:
        definition = definition if isinstance(definition, dict) else {}
        try:
            reaches, own = network_of(definition) if network_of else (True, None)
        except Exception:  # noqa: BLE001 - a definition it cannot read: asked for
            reaches, own = True, definition.get("vpn")
        if not reaches:
            continue
        if "image" in definition or "rootfs" in definition:
            what = str(definition.get("image") or (definition.get("rootfs") or {}).get("path") or "?")
            network = tr("the network of its container ({network})", network=str(definition.get("network") or "?"))
        elif "helper" in definition:
            what = tr("the agent {agent} as a helper", agent=str(definition.get("helper")))
            network = tr("its model provider")
        else:
            command = definition.get("command") or []
            what = " ".join(str(word) for word in command) if isinstance(command, list) else str(command)
            options = [str(o) for o in definition.get("options") or [] if isinstance(o, str)]
            network = " ".join(options) or tr("the network a sandbox has by default")
        found.append((name, {"what": printable(what)[:300], "network": printable(network)[:300],
                             "vpn": printable(own) if own else None}))
    return found


def without_servers(preset, names):
    """PRESET without its own MCP servers NAMES: their definitions, --mcp NAME and the per-server options of them
    (--mcp-limits, --mcp-mount, --mcp-env, --mcp-service NAME:...), and the placeholders nothing else uses any more."""
    names = set(names)
    if not names:
        return preset
    options, tokens, index = [], list(preset.options), 0
    while index < len(tokens):
        name, equals, value = str(tokens[index]).partition("=")
        if name in ("--mcp", *PER_SERVER_OPTIONS):
            if not equals and index + 1 < len(tokens):
                value, step = str(tokens[index + 1]), 2
            else:
                step = 1
            server = value if name == "--mcp" else value.split(":", 1)[0]
            if server in names:
                index += step
                continue
            options += tokens[index:index + step]
            index += step
            continue
        options.append(tokens[index])
        index += 1
    servers = tuple((n, d) for n, d in preset.servers if n not in names)
    mcp = tuple(n for n in preset.mcp if n not in names)
    left = json.dumps([options, list(preset.agent_args), list(mcp), {n: d for n, d in servers}, preset.rules,
                       preset.prompt])
    placeholders = tuple(p for p in preset.placeholders if p.marker in left)
    return replace(preset, options=tuple(options), servers=servers, mcp=mcp, placeholders=placeholders)


def import_file(sai, path):
    """The preset in the JSON file PATH (untrusted: size limited, every value checked), as one of the user's
    own (its id prefixed with my- when it would shadow a built-in one, numbered when one of yours has it: free_id)."""
    with open(path, "rb") as stream:
        data = stream.read(LIMIT + 1)
    _check(len(data) <= LIMIT, N_("The file is larger than {size} KiB."), size=LIMIT >> 10)
    try:
        document = json.loads(data.decode("utf-8"))
    except (ValueError, UnicodeDecodeError, RecursionError):
        raise ValueError(tr("Not a JSON file.")) from None
    _check(not _hidden_characters(document), N_("The preset's texts hold control, direction or zero-width characters: "
                                                "it would show as something other than it is."))
    preset = from_document(sai, document)
    # No --telemetry on (always off); its --mode a floor, as sandbox-ai takes a preset's mode: it raises a laxer mode,
    # never lowers the one your defaults chose.
    preset = replace(preset, options=tuple(floor_mode(backend.without_retired(preset.options))))
    passed_on = not_passed_on(sai, preset.options)
    _check(not passed_on, N_("A preset from elsewhere may not carry {options}: it is not yours - only your command "
                             "line, your defaults or a preset you save yourself chooses that."),
           options=", ".join(passed_on))
    passed_on_problems(sai, preset)
    # (never in place of a built-in one, nor of one of yours: one of the same id - yours, sent on and changed by
    # someone, or another's - is kept beside it)
    wanted = free_id(("my-" + preset.id)[:64] if preset.id in BUILTIN else preset.id)
    if wanted != preset.id:
        # (the preset as checked and changed above - its mode a floor, no --telemetry on -, under its new id; read
        # anew from the DOCUMENT it would have them back)
        preset = replace(preset, id=wanted, name=wanted)
    return preset

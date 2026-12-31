"""Human labels of the launcher's options, in English and German (German as in sandbox-ai's README_DE).
The option itself (--workspace, -w) is shown next to its label, and in its tooltip, only while the setting
show_flags is on (off by default: the field's name alone); sandbox-ai's own help text (English) is the tooltip. An
option sandbox-ai adds later gets a name made of its option name ("--allow-host": "Allow host") until it is listed
here."""
from __future__ import annotations

import re

from . import i18n

_FLAGS = [False]  # the setting show_flags: the command-line options (--…) shown beside the fields' names

OPTION_LABELS = {
    "--workspace": ("Workspaces", "Arbeitsordner"),
    "--workspace-ro": ("Mount all workspaces read-only", "Alle Arbeitsordner schreibgeschützt einbinden"),
    "--hide": ("Files hidden from the agent (globs)", "Vor dem Agenten verborgene Dateien (Muster)"),
    "--mount": ("Extra mounts", "Zusätzliche Mounts"),
    "--copy": ("Copy files into the sandbox HOME", "Dateien ins Sandbox-HOME kopieren"),
    "--state-dir": ("Persistent sandbox HOME", "Dauerhaftes Sandbox-HOME"),
    "--ask": ("Ask before unknown connections", "Bei unbekannten Verbindungen nachfragen"),
    "--ask-timeout": ("Seconds a request waits for its answer", "Sekunden, die eine Anfrage auf ihre Antwort wartet"),
    "--profile": ("Network profiles", "Netzwerkprofile"),
    "--allow-host": ("Allowed host names (HTTPS)", "Erlaubte Hostnamen (HTTPS)"),
    "--allow-domain": ("Allowed domains and every name below them (HTTPS)",
                       "Erlaubte Domains mit jedem Namen darunter (HTTPS)"),
    "--allow-shared-wildcard": ("Wildcards below a shared service (HTTPS, asked first)",
                                "Wildcards unter einem geteilten Dienst (HTTPS, vorher gefragt)"),
    "--allow-pypi": ("Allow PyPI", "PyPI erlauben"),
    "--allow-github": ("Allow GitHub", "GitHub erlauben"),
    "--allow-gitlab": ("Allow GitLab", "GitLab erlauben"),
    "--allow-kernel-org": ("Allow kernel.org", "kernel.org erlauben"),
    "--allow-duckduckgo": ("Allow DuckDuckGo", "DuckDuckGo erlauben"),
    "--allow-tcp": ("Allowed TCP ports (IP:PORT)", "Erlaubte TCP-Ports (IP:PORT)"),
    "--allow-udp": ("Allowed UDP targets (IP:PORT)", "Erlaubte UDP-Ziele (IP:PORT)"),
    "--allow": ("Allowed addresses and networks", "Erlaubte Adressen und Netze"),
    "--allow-host-port": ("Ports on the host's loopback", "Ports am Loopback des Hosts"),
    "--frontier": ("Allow the OpenAI and Anthropic APIs", "APIs von OpenAI und Anthropic erlauben"),
    "--no-provider-defaults": ("Leave out the agent's default hosts", "Standard-Hosts des Agenten weglassen"),
    "--dns": ("Real DNS (1.1.1.1, 8.8.8.8)", "Echtes DNS (1.1.1.1, 8.8.8.8)"),
    "--nameserver": ("Your own name servers", "Eigene Nameserver"),
    "--egress-all-allow": ("Allow every outbound destination", "Jedes ausgehende Ziel erlauben"),
    "--offline": ("No network at all", "Gar kein Netz"),
    "--network": ("Podman network", "Podman-Netz"),
    "--subnet": ("Sandbox subnet (IPv4)", "Subnetz der Sandbox (IPv4)"),
    "--rules": ("Ruleset file", "Regelwerk-Datei"),
    "--llm": ("LLM server", "LLM-Server"),
    "--llm-via": ("Port of a tunnel to the LLM server", "Port eines Tunnels zum LLM-Server"),
    "--llm-models": ("Models offered in the agent (all, or MODEL,MODEL)",
                     "Im Agenten angebotene Modelle (all oder MODELL,MODELL)"),
    "--llm-param": ("A model parameter for this start (KEY=VALUE)", "Ein Modell-Parameter für diesen Start (KEY=WERT)"),
    "--llm-tools": ("Claude Code's tools for the local model (core, all, or core,TOOL)",
                    "Tools von Claude Code für das lokale Modell (core, all oder core,TOOL)"),
    "--llm-translate": ("API translation for this start (auto, always, never)",
                        "API-Übersetzung für diesen Start (auto, always, never)"),
    "--use-case": ("Use case (picks the model measured best for it, with its settings)",
                   "Einsatzzweck (wählt das dafür am besten gemessene Modell, mit seinen Einstellungen)"),
    "--instructions": ("Instructions for the agent (a prompt of your library)",
                       "Anweisungen für den Agenten (ein Prompt Ihrer Bibliothek)"),
    "--prompt": ("First prompt (a task of your library, or text)", "Erster Prompt (eine Aufgabe Ihrer Bibliothek oder Text)"),
    "--llm-for": ("Where an added agent's model runs (AGENT=MODEL of the LLM server, or AGENT=provider)",
                  'Wo das Modell eines hinzugefügten Agenten läuft (AGENT=MODELL des LLM-Servers oder AGENT=provider)'),
    "--no-llm-profile": ("Do not apply the model profile (the measured settings of the model in this agent)",
                         "Modellprofil nicht anwenden (die gemessenen Einstellungen des Modells in diesem Agenten)"),
    "--llm-traffic": ("Record the LLM traffic (llm: the LLM server, all: also the provider, off)",
                      "LLM-Verkehr aufzeichnen (llm: der LLM-Server, all: auch der Anbieter, off: aus)"),
    "--llm-traffic-limit": ("At most this many MiB per recorded request", "Höchstens so viele MiB pro aufgezeichneter Anfrage"),
    "--log-debug": ("Debug details in the logs", "Debug-Details in den Protokollen"),
    "--budget": ("The most this run's model requests may cost (USD)",
                 "Was die Modellanfragen dieses Laufs höchstens kosten dürfen (USD)"),
    "--subnet6": ("Sandbox subnet (IPv6)", "Subnetz der Sandbox (IPv6)"),
    "--ip": ("Fixed IPv4 address", "Feste IPv4-Adresse"),
    "--ip6": ("Fixed IPv6 address", "Feste IPv6-Adresse"),
    "--no-proxy": ("No connection proxy", "Kein Verbindungs-Proxy"),
    "--no-inspect": ("Pass TLS through unopened", "TLS ungeöffnet durchreichen"),
    "--upstream-ca": ("Trust a CA for a host (HOST=FILE)", "CA für einen Host vertrauen (HOST=DATEI)"),
    "--privacy-check": ("Privacy check after the run", "Datenschutzprüfung nach dem Lauf"),
    "--privacy-rules": ("Your own privacy rules", "Eigene Datenschutzregeln"),
    "--privacy-writes": ("Privacy warnings asked on", "Datenschutz-Warnungen erfragt bei"),
    "--address-by-name": ("Addresses of released names", "Adressen freigegebener Namen"),
    "--log-dir": ("Log folder", "Protokollordner"),
    "--git-identity": ("Commit as the host's Git user", "Als Git-Benutzer des Hosts committen"),
    "--git-token-env": ("Git token from a host variable", "Git-Token aus einer Host-Variable"),
    "--git-token-file": ("Git token from a file", "Git-Token aus einer Datei"),
    "--git-token-secret": ("Git token from a secret", "Git-Token aus einem Geheimnis"),
    "--git-credentials": ("Git logins from a credential file", "Git-Logins aus einer Zugangsdaten-Datei"),
    "--dangerously-skip-permissions": ("Agent without approval prompts", "Agent ohne Rückfragen"),
    "--mcp": ("MCP servers", "MCP-Server"),
    "--mcp-limits": ("Limits of an MCP server for this start", "Grenzen eines MCP-Servers für diesen Start"),
    "--mcp-mount": ("A folder of an MCP server for this start (a memory per project)",
                    "Ein Ordner eines MCP-Servers für diesen Start (ein Gedächtnis je Projekt)"),
    "--mcp-env": ("A variable of an MCP server for this start (a value or a secret)",
                  "Eine Variable eines MCP-Servers für diesen Start (ein Wert oder ein Geheimnis)"),
    "--mcp-service": ("An MCP server's link to one port of a service of this start",
                      "Verbindung eines MCP-Servers mit einem Port eines Service dieses Starts"),
    "--service": ("Services beside the agent (containers)", "Services neben dem Agenten (Container)"),
    "--claude-connectors": ("Claude Code's claude.ai connectors on (they bypass the MCP rules)",
                            "claude.ai-Connectoren von Claude Code an (sie umgehen die MCP-Regeln)"),
    "--kit": ("Additional kits", "Zusätzliche Kits"),
    "--kit-dir": ("Kit folders", "Kit-Ordner"),
    "--skip-kit": ("Leave out a kit every start gets", "Ohne ein Kit, das jeder Start bekommt"),
    "--no-default-kit": ("Without the default kit", "Ohne das Standard-Kit"),
    "--no-memory": ("No project memory", "Kein Projekt-Gedächtnis"),
    "--no-plugins": ("No plugins", "Keine Plugins"),
    "--local-config": ("OpenCode: local configuration only", "OpenCode: rein lokale Konfiguration"),
    "--env": ("Host variables for the agent", "Host-Variablen für den Agenten"),
    "--secret-env": ("Secrets as variables", "Geheimnisse als Variablen"),
    "--copy-auth": ("Require a copy of the login", "Kopie der Anmeldedaten verlangen"),
    "--no-auth": ("Do not copy host logins", "Keine Anmeldedaten des Hosts kopieren"),
    "--auth-file": ("Login file to copy", "Anmeldedatei kopieren"),
    "--auth-from-session": ("Login from a session", "Login aus einer Sitzung"),
    "--auth-setup-token": ("Claude setup token", "Claude-Setup-Token"),
    "--login": ("Named login", "Benannte Anmeldung"),
    "--import-codex-auth": ("OpenCode: import a Codex login", "OpenCode: Codex-Anmeldung importieren"),
    "--gui": ("Virtual display (Xvfb)", "Virtuelle Anzeige (Xvfb)"),
    "--gui-vnc": ("VNC socket folder", "VNC-Socket-Ordner"),
    "--gui-screen": ("Virtual screen size", "Größe des virtuellen Bildschirms"),
    "--gui-wayland": ("Share the host's Wayland socket", "Wayland-Socket des Hosts freigeben"),
    "--browser": ("Browser beside the agent", "Browser neben dem Agenten"),
    "--browser-control": ("Who drives the browser", "Wer den Browser steuert"),
    "--browser-profile": ("Browser profile", "Browser-Profil"),
    "--browser-tor-security": ("Tor Browser's security level", "Sicherheitsstufe des Tor Browsers"),
    "--cairn": ("Cairn's board beside the agent", "Cairn-Board neben dem Agenten"),
    "--cairn-workers": ("Cairn's workers", "Cairns Worker"),
    "--cairn-origin": ("Cairn: what is given (target and scope)", "Cairn: was gegeben ist (Ziel und Rahmen)"),
    "--cairn-goal": ("Cairn: the goal", "Cairn: das Ziel"),
    "--cairn-hint": ("Cairn: a first hint", "Cairn: ein erster Hinweis"),
    "--cairn-board": ("Cairn's database", "Cairns Datenbank"),
    "--artex": ("ARTEX beside the agent", "ARTEX neben dem Agenten"),
    "--artex-data": ("ARTEX's data", "ARTEX' Daten"),
    "--artex-port": ("ARTEX's console port on this computer", "Port der ARTEX-Konsole auf diesem Rechner"),
    "--tmux": ("tmux in the sandbox", "tmux in der Sandbox"),
    "--device": ("Host devices", "Geräte des Hosts"),
    "--gpu": ("GPU", "GPU"),
    "--toolchain": ("Build toolchains", "Bauwerkzeuge (Toolchains)"),
    "--toolchain-offline": ("Keep the package registries closed", "Paket-Registrys geschlossen halten"),
    "--no-intro": ("Do not tell the agent what its sandbox has", "Dem Agenten nicht sagen, was seine Sandbox hat"),
    "--redact-activity": ("Redact the activity records of this start", "Die Aktivitätseinträge dieses Starts schwärzen"),
    "--no-redact-activity": ("Keep the activity records as the agent sent them",
                             "Die Aktivitätseinträge behalten, wie der Agent sie sandte"),
    "--intro": ("Tell the agent what its sandbox has", "Dem Agenten sagen, was seine Sandbox hat"),
    "--memory": ("Memory limit", "Speicherlimit"),
    "--swap": ("Swap", "Swap"),
    "--cpus": ("CPU limit", "CPU-Limit"),
    "--pids": ("Process limit", "Prozesslimit"),
    "--tmp-size": ("Size of /tmp", "Größe von /tmp"),
    "--backend": ("Sandbox backend", "Sandbox-Backend"),
    "--image": ("Podman image", "Podman-Image"),
    "--image-variant": ("Image variant (sandbox-ai images)", "Image-Variante (sandbox-ai images)"),
    "--nested-containers": ("Containers inside the sandbox (podman)", "Container in der Sandbox (podman)"),
    "--podman-url": ("Podman service URL", "URL des Podman-Dienstes"),
    "--binary": ("Agent program", "Agent-Programm"),
    "--runtime": ("Runtime folders (bwrap)", "Laufzeitordner (bwrap)"),
    "--config": ("Project configuration file", "Projektkonfiguration"),
    "--no-config": ("Ignore .sandbox-ai.json", ".sandbox-ai.json ignorieren"),
    "--probe": ("Only check the isolation (no agent)", "Nur die Isolation prüfen (ohne Agent)"),
    # added since 0.1.66
    "--mode": ("Security mode", "Sicherheitsmodus"),
    "--mode-at-least": ("Minimum security mode", "Mindest-Sicherheitsmodus"),
    "--preset": ("Preset", "Vorlage"),
    "--preset-value": ("Values the preset asks for", "Werte, nach denen die Vorlage fragt"),
    "--allow-npm": ("Allow npm", "npm erlauben"),
    "--identity": ("Identity (sandbox-ai identities)", "Identität (sandbox-ai identities)"),
    "--git-logins": ("Git logins in the connection proxy", "Git-Logins im Verbindungs-Proxy"),
    "--token-proxy": ("Keep the Git tokens out of the sandbox", "Git-Tokens aus der Sandbox heraushalten"),
    "--allow-http": ("Allowed HTTP requests (host, method, path)", "Erlaubte HTTP-Anfragen (Host, Methode, Pfad)"),
    "--canaries": ("Canary categories", "Canary-Kategorien"),
    "--no-canaries": ("No canary files", "Keine Canary-Dateien"),
    "--allow-package": ("Packages the package guard passes (ECOSYSTEM:NAME[@VERSION])",
                        "Pakete, die der Paketwächter durchlässt (ÖKOSYSTEM:NAME[@VERSION])"),
    "--package-registry": ("Mirrors and registries of your own for the package guard (HOST[/PREFIX]=ECOSYSTEM)",
                           "Spiegel und eigene Registrys für den Paketwächter (HOST[/PRÄFIX]=ÖKOSYSTEM)"),
    "--no-package-guard": ("Without the package guard", "Ohne den Paketwächter"),
    "--decide": ("Decisions per kind of question", "Entscheidungen je Art von Frage"),
    "--pentest-profile": ("Pentest profile", "Pentest-Profil"),
    "--pentest-all": ("Pentest: no request filtering (everything allowed)",
                      "Pentest: keine Anfragefilterung (alles erlaubt)"),
    "--pentest-scope": ("Hosts the pentest profile applies to", "Hosts, für die das Pentest-Profil gilt"),
    "--pentest-rate": ("Requests a second to each target host", "Anfragen pro Sekunde an jeden Ziel-Host"),
    "--pentest-window": ("Engagement window of the pentest profile", "Einsatzzeitraum des Pentest-Profils"),
    "--dns-lists": ("DNS blocklists of this start (instead of the ticked ones)",
                    "DNS-Sperrlisten dieses Starts (statt der angehakten)"),
    "--no-dns-lists": ("Without DNS blocklists", "Ohne DNS-Sperrlisten"),
    "--allow-send": ("What the secret guard lets pass (WHAT@HOST)",
                     "Was der Geheimniswächter durchlässt (WAS@HOST)"),
    "--telemetry": ("Telemetry of the agents", "Telemetrie der Agenten"),
    "--vpn": ("VPN profile", "VPN-Profil"),
    "--vpn-check": ("When a VPN check fails", "Wenn eine VPN-Prüfung fehlschlägt"),
    "--vpn-bypass-host-ports": ("Host ports past Tor (what listens there goes out from your address)",
                                "Host-Ports am Tor vorbei (was dort lauscht, geht von Ihrer Adresse aus)"),
    "--vpn-bypass-tcp": ("Addresses of your network past Tor (ADDRESS:PORT, e.g. an LLM server)",
                         "Adressen im eigenen Netz am Tor vorbei (ADRESSE:PORT, z. B. ein LLM-Server)"),
    "--model": ("Model", "Modell"),
    "--effort": ("Effort", "Denkaufwand"),
    "--show-thinking": ("Show thinking", "Denkprozess anzeigen"),
    "--api-key": ("API keys kept out of the sandbox", "API-Schlüssel außerhalb der Sandbox"),
    "--publish": ("Publish with your logins", "Mit Ihren Anmeldungen veröffentlichen"),
    "--audio": ("Sound", "Ton"),
    "--no-tmux": ("Without tmux", "Ohne tmux"),
    "--helper": ("Other agents as helpers", "Andere Agenten als Helfer"),
    "--ssh-key": ("SSH keys the agent never sees", "SSH-Schlüssel, die der Agent nie sieht"),
    "--name": ("Name of the start", "Name des Starts"),
    "--name-style": ("How starts without a name are named", "Wie Starts ohne Namen heißen"),
    "--project-name": ("Project part of the name", "Projektteil des Namens"),
    "--keep": ("Keep the HOME to resume it", "HOME zum Fortsetzen behalten"),
    "--no-keep": ("Discard the HOME at the end", "HOME am Ende verwerfen"),
    "--no-checkpoint": ("No checkpoint of the workspaces at the start", "Kein Sicherungspunkt der Arbeitsordner beim Start"),
    "--checkpoint-every": ("A checkpoint every so many minutes", "Ein Sicherungspunkt alle so vielen Minuten"),
    "--checkpoint-mounts": ("Checkpoints hold the rw mounts too", "Sicherungspunkte enthalten auch die rw-Mounts"),
    "--with": ("Other agents in the same sandbox", "Andere Agenten in derselben Sandbox"),
    "--no-companion-tabs": ("No terminal of their own for the other agents", "Kein eigenes Terminal für die anderen Agenten"),
    "--hermes-enable": ("Hermes: features turned on again", "Hermes: wieder eingeschaltete Funktionen"),
    "--qwen-enable": ("Qwen Code: features turned on again", "Qwen Code: wieder eingeschaltete Funktionen"),
    "--goose-enable": ("Goose: features turned on again", "Goose: wieder eingeschaltete Funktionen"),
    "--openhands-enable": ("OpenHands: features turned on again", "OpenHands: wieder eingeschaltete Funktionen"),
    "--nanobot-enable": ("nanobot: features turned on again", "nanobot: wieder eingeschaltete Funktionen"),
    "--letta-enable": ("Letta Code: features turned on again", "Letta Code: wieder eingeschaltete Funktionen"),
    "--opencode2-enable": ("OpenCode 2: features turned on again", "OpenCode 2: wieder eingeschaltete Funktionen"),
    "--pi-enable": ("Pi: features turned on again", "Pi: wieder eingeschaltete Funktionen"),
    "--omp-enable": ("oh-my-pi: features turned on again", "oh-my-pi: wieder eingeschaltete Funktionen"),
    "--vibe-enable": ("Mistral Vibe: features turned on again", "Mistral Vibe: wieder eingeschaltete Funktionen"),
    "--zcode-enable": ("ZCode: features turned on again", "ZCode: wieder eingeschaltete Funktionen"),
}
# Options that only widen or weaken the sandbox: shown with a warning colour when set.
DANGEROUS = {"--dangerously-skip-permissions", "--egress-all-allow", "--no-proxy", "--gui-wayland", "--device",
             "--nested-containers",
             "--no-inspect", "--no-canaries", "--no-package-guard", "--no-dns-lists", "--copy-auth",
             "--git-credentials"}
# Shown as one three-way choice instead of two check boxes.
TMUX = ("--tmux", "--no-tmux")


def flags_shown():
    """True while the setting show_flags is on: the options (--…) are shown beside the fields' names."""
    return _FLAGS[0]


def set_flags_shown(on):
    _FLAGS[0] = bool(on)


def readable(option):
    """A name made of OPTION itself, for an option not listed here yet: "--allow-host" gives "Allow host"."""
    words = str(option).lstrip("-").replace("-", " ").replace("_", " ").strip()
    return words[:1].upper() + words[1:] if words else str(option)


def label(option):
    """The human label of OPTION (a long option name) in the current language."""
    pair = OPTION_LABELS.get(option)
    if not pair:
        return readable(option)
    return i18n.say(pair)


def tip(flag, help_text):
    """The tooltip of an option's field: sandbox-ai's help, with the option FLAG first while they are shown."""
    if flags_shown() and flag:
        return f"{flag}\n{help_text}" if help_text else flag
    return help_text or ""


_FLAG_NOTE = re.compile(r"\s*\((?:--[A-Za-z0-9][A-Za-z0-9-]*)(?:,\s*-[A-Za-z0-9])?\)"  # "Kits (--kit)"
                        r"|(?:;\s*[^;():]*:|:)\s*--[A-Za-z0-9][A-Za-z0-9-]*(?=\))")  # "(no cloud: --no-provider-…)"


def shown(text):
    """TEXT (a field's name) as shown: an option in parentheses at its end ("Kits (--kit)") only while they are
    shown."""
    return text if flags_shown() else _FLAG_NOTE.sub("", text)

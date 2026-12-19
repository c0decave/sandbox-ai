"""The texts of the (?) buttons: for every page, area and component of the app, what it is, what it is for, what
happens when you use it, the command-line option behind it and the section of the Help area that says more.
No Qt (help_view.py shows them).

A (?) is identified by a stable id ("page.board", "kind.mount", "board.palette", "settings.window" ...). The texts
are kept here in both languages (say() picks the app's language or the one asked for). The page texts are the
guided tour's (guide.py) and the board's part texts are the parts' own help (board.KINDS), with their German from
i18n.py, so a text is written once. PLACES says where the window puts a (?) on each page: next to a control
("after"), in the corner of an area ("corner") or in the title row of the group around it ("group").

Tests check that every id has both languages and a Help section that exists, and that every page has (?)s.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import i18n
from .tours import Text


@dataclass(frozen=True)
class Tip:
    id: str
    title: Text
    what: Text            # what it is and what it is for
    does: Text | None     # what happens when you use it
    cli: str = ""         # the command-line option or command behind it (the same in both languages)
    section: str = ""     # the Help area's section with more (help_content.BY_ID)


def say(text, language=None):
    """TEXT in LANGUAGE (default: the app's; an added language's translation, else English: i18n.say)."""
    return i18n.say(text, language)


def both(key):
    """A text of i18n.py (an N_ key) in both languages."""
    entry = i18n.TEXTS.get(key) or {}
    return Text(key, entry.get("de") or key)


def _tip(ident, title, what, does=None, cli="", section=""):
    return Tip(ident, Text(*title), Text(*what), Text(*does) if does else None, cli, section)


# -- pages: the guided tour's texts (guide.TOUR) --

PAGE_SECTIONS = {"launch": "page-launch", "board": "page-board", "sandboxes": "page-sandboxes",
                 "approvals": "page-approvals", "terminals": "page-terminals", "connections": "page-connections",
                 "activity": "page-activity", "traffic": "page-traffic", "statistics": "page-statistics",
                 "monitor": "page-monitor",
                 "files": "page-files",
                 "kits": "page-kits", "mcp": "page-mcp", "llm": "page-llm", "images": "page-images",
                 "credentials": "page-credentials", "team": "page-team", "prompts": "page-prompts", "system": "page-system",
                 "hosts": "page-hosts", "help": "page-help"}
PAGE_CLI = {"launch": "sandbox-ai AGENT [options]", "board": ".sandbox-ai.json",
            "sandboxes": "sandbox-ai list",
            "approvals": "--ask", "terminals": "tmux", "connections": "sandbox-ai logs, --log-dir",
            "activity": "sandbox-ai activity", "traffic": "sandbox-ai llm traffic, --llm-traffic",
            "statistics": "sandbox-ai activity", "monitor": "sandbox-ai top, sandbox-ai stats usage", "files": "", "kits": "sandbox-ai kits, --kit",
            "mcp": "sandbox-ai mcp, --mcp", "llm": "sandbox-ai llm, --llm NAME", "images": "sandbox-ai build",
            "credentials": "sandbox-ai secrets", "team": "sandbox-ai team", "prompts": "sandbox-ai prompts",
            "system": "sandbox-ai doctor", "hosts": "sandbox-ai hosts", "help": ""}


def _page_tips():
    from . import guide
    found = {}
    for step in guide.TOUR:
        found[f"page.{step.page}"] = Tip(f"page.{step.page}", both(step.title), both(step.text), both(step.try_),
                                         PAGE_CLI.get(step.page, ""), PAGE_SECTIONS[step.page])
    return found


# -- the parts of the board: their own help (board.KINDS) and what adding one does --

KIND_SECTIONS = {"workspace": "workspaces-mounts", "mount": "workspaces-mounts", "home": "secrets", "kits": "kits",
                 "agent": "sandbox", "approvals": "approvals", "proxy": "proxy", "git": "secrets", "mcp": "mcp",
                 "llm": "llm", "service": "services", "network": "network", "vpn": "vpn-tor", "devices": "devices", "toolchains": "toolchains", "limits": "limits",
                 "display": "display", "browser": "browser", "cairn": "cairn", "artex": "artex", "session": "sessions",
                 "logs": "logs",
                 "engine": "sandbox", "bridge": "bridges", "team": "page-team", "other": "page-launch",
                 "companion": "page-board", "helper": "page-board", "ssh": "mcp"}
KIND_DOES = {
    "workspace": ("Connected to the agent, its folder is mounted: the first at /work (the project file is written "
                  "there), further ones at /workspaces/NAME. Not connected, it does not count.",
                  "Mit dem Agenten verbunden, wird sein Ordner eingebunden: der erste unter /work (dort wird die "
                  "Projektdatei geschrieben), weitere unter /workspaces/NAME. Nicht verbunden, zählt er nicht."),
    "mount": ("Connected to the agent, the host folder or file appears at the path you give, read-only unless "
              "you choose writable.",
              "Mit dem Agenten verbunden, erscheint der Ordner oder die Datei des Hosts unter dem angegebenen Pfad, "
              "nur lesbar, außer Sie wählen beschreibbar."),
    "home": ("Decides whether the sandbox HOME is kept between runs and how the agent's login gets in.",
             "Bestimmt, ob das HOME der Sandbox zwischen Läufen bleibt und wie die Anmeldung des Agenten hineinkommt."),
    "kits": ("The kits you tick are copied into HOME at the start; memory and plugins can be switched off.",
             "Die angehakten Kits werden beim Start ins HOME kopiert; Gedächtnis und Plugins lassen sich abschalten."),
    "agent": ("Always on the board: which agent runs, its model and arguments. Everything else connects to it. Tell "
              "the agent what its sandbox has (ticked): the start writes /sandbox/session/INTRO.md - every folder, "
              "toolchain, MCP server, service and device with where it is and how to use it, no secret, no host path "
              "- and tells the agent to read it; unticked: --no-intro.",
              "Immer auf dem Board: welcher Agent läuft, sein Modell und seine Argumente. Alles andere verbindet sich "
              "mit ihm. Dem Agenten sagen, was seine Sandbox hat (angehakt): Der Start schreibt "
              "/sandbox/session/INTRO.md - jeden Ordner, jede Toolchain, jeden MCP-Server, Service und jedes Gerät "
              "mit Ort und Benutzung, kein Geheimnis, kein Host-Pfad - und weist den Agenten an, sie zu lesen; nicht "
              "angehakt: --no-intro."),
    "approvals": ("Sets when a running sandbox asks you (Approvals page) and which rulesets allow, ask or deny.",
                  "Legt fest, wann eine laufende Sandbox Sie fragt (Seite Freigaben) und welche Regelwerke "
                  "erlauben, fragen oder ablehnen."),
    "proxy": ("Always on the board: every connection passes it. Off (--no-proxy) only where the policy allows; "
              "request rules per host narrow what a host may receive.",
              "Immer auf dem Board: Jede Verbindung läuft hindurch. Aus (--no-proxy) nur, wo die Richtlinie es "
              "erlaubt; Anfrageregeln pro Host begrenzen, was ein Host bekommen darf."),
    "git": ("Sets the name and email of the agent's commits and the tokens it pushes with; with the token proxy the "
            "agent never sees a token.",
            "Legt Name und E-Mail der Commits des Agenten fest und die Tokens, mit denen er pusht; mit dem Token-Proxy "
            "sieht der Agent nie ein Token."),
    "mcp": ("Connected to the agent, the server is started in its own sandbox and the agent reaches it through a "
            "relay that applies your rules.",
            "Mit dem Agenten verbunden, startet der Server in einer eigenen Sandbox, und der Agent erreicht ihn "
            "über ein Relay, das Ihre Regeln anwendet."),
    "service": ("Connected to the agent, a container of one of your images starts in the sandbox's pod before the "
                "agent: the agent reaches it at localhost:PORT, and it is behind the same firewall and proxy. Its "
                "image is unchecked; it is removed with the run.",
                "Mit dem Agenten verbunden, startet ein Container eines Ihrer Images vor dem Agenten im Pod der "
                "Sandbox: Der Agent erreicht ihn unter localhost:PORT, und er liegt hinter derselben Firewall und "
                "demselben Proxy. Sein Image ist ungeprüft; er wird mit dem Lauf entfernt."),
    "llm": ("Opens only the address and port of a server registered with sandbox-ai llm; its key stays with the "
            "proxy.",
            "Öffnet nur Adresse und Port eines mit sandbox-ai llm eingetragenen Servers; sein Schlüssel bleibt "
            "beim Proxy."),
    "network": ("Always on the board. Nothing else is reachable but the agent's provider and what another part opens "
                "(Opened by other parts lists that, with its source). A host allowed here is reached, but a ruleset "
                "that asks about its requests still asks.",
                "Immer auf dem Board. Sonst ist nichts erreichbar außer dem Anbieter des Agenten und dem, was ein "
                "anderes Teil öffnet (Von anderen Teilen geöffnet listet das, mit seiner Quelle). Ein hier erlaubter "
                "Host wird erreicht, aber ein Regelwerk, das nach seinen Anfragen fragt, fragt weiterhin."),
    "vpn": ("Every connection leaves through the profile's tunnel; a kill switch blocks the rest, and the start "
            "checks addresses and DNS first. The VPN decides the way out, not what is allowed: hosts are opened in "
            "Network, and rulesets still ask about or deny requests.",
            "Jede Verbindung geht durch den Tunnel des Profils; ein Kill-Switch sperrt den Rest, und der Start "
            "prüft vorher Adressen und DNS. Das VPN bestimmt den Weg hinaus, nicht was erlaubt ist: Hosts werden "
            "unter Netzwerk geöffnet, und Regelwerke fragen oder lehnen Anfragen weiterhin ab."),
    "devices": ("The devices you list are handed to the agent. Each one weakens the isolation: list only what "
                "the task needs.",
                "Die aufgeführten Geräte werden dem Agenten gegeben. Jedes schwächt die Isolation: Nennen Sie nur, "
                "was die Aufgabe braucht."),
    "toolchains": ("Choose the toolchains from the list; one the host's store lacks is added before the start "
                   "(sandbox-ai toolchain add NAME), nothing is installed in the image. The row Registries says for "
                   "each what it needs of the network and what the start does: opens it, keeps it closed (Keep the "
                   "package registries closed), or the mode high or paranoid refuses it.",
                   "Wählen Sie die Toolchains aus der Liste; fehlt eine im Lager des Hosts, wird sie vor dem Start "
                   "hinzugefügt (sandbox-ai toolchain add NAME), nichts wird im Image installiert. Die Zeile Registrys "
                   "sagt für jede, was sie vom Netzwerk braucht und was der Start tut: Er öffnet es, hält es "
                   "geschlossen (Paket-Registrys geschlossen halten), oder der Modus high oder paranoid lehnt es ab."),
    "limits": ("Caps memory, CPUs and processes; a running sandbox of the project can get new limits at once.",
               "Begrenzt Speicher, CPUs und Prozesse; eine laufende Sandbox des Projekts kann sofort neue Grenzen "
               "bekommen."),
    "display": ("Starts a virtual display (or VNC, or your Wayland) so GUI programs and browsers can run.",
                "Startet eine virtuelle Anzeige (oder VNC, oder Ihr Wayland), damit GUI-Programme und Browser "
                "laufen können."),
    "browser": ("A browser in its own container beside the agent, on the agent's network; Browser on the Sessions "
                "page shows it as a tab of Terminals beside the session's terminal. Its image is built once: "
                "sandbox-ai build browser.",
                "Ein Browser in einem eigenen Container neben dem Agenten, im Netz des Agenten; Browser auf der Seite "
                "Sitzungen zeigt ihn als Tab unter Terminals neben dem Terminal der Sitzung. Sein Image wird einmal "
                "gebaut: sandbox-ai build browser."),
    "cairn": ("Cairn's board in its own container beside the agent, opened in the sandbox's browser. The session's "
              "agents, of any harness, are its workers (each marked by how well it does that work), reached through a "
              "relay that takes only Cairn's own command lines. Its image is built once: sandbox-ai build cairn.",
              "Das Cairn-Board in einem eigenen Container neben dem Agenten, geöffnet im Browser der Sandbox. Die "
              "Agenten der Sitzung, jedes Harness, sind seine Worker (jeder danach markiert, wie gut er diese Arbeit "
              "macht), erreicht über ein Relay, das nur Cairns eigene Befehlszeilen annimmt. Sein Image wird einmal "
              "gebaut: sandbox-ai build cairn."),
    "artex": ("ARTEX, an AI penetration-testing platform, in its own container beside the agent, on the agent's "
              "network: its targets only what the allow-list opens; its console on this computer's 127.0.0.1 "
              "(sandbox-ai artex console: address and password). Its image is built once from the reviewed source: "
              "sandbox-ai build artex.",
              "ARTEX, eine KI-Plattform für Penetrationstests, in einem eigenen Container neben dem Agenten, im Netz "
              "des Agenten: seine Ziele nur, was die Freigabeliste öffnet; seine Konsole auf 127.0.0.1 dieses "
              "Rechners (sandbox-ai artex console: Adresse und Passwort). Sein Image wird einmal aus dem geprüften "
              "Quelltext gebaut: sandbox-ai build artex."),
    "session": ("tmux inside the sandbox or not; a session itself is started with Start and “as session” ticked.",
                "tmux in der Sandbox oder nicht; eine Sitzung selbst starten Sie mit Start und angehaktem „als "
                "Sitzung“."),
    "logs": ("Where the connection and file logs go (outside the sandbox) and how much they keep.",
             "Wohin die Verbindungs- und Dateiprotokolle gehen (außerhalb der Sandbox) und wie viel sie behalten."),
    "bridge": ("Connected to the agent and given another session, a session bridge is made once the board's start "
               "runs (here, not on another host): the launcher checks it and says its warnings, you confirm, then the "
               "two sessions see each other as MCP servers bridge-PEER. It is not written into the project file.",
               "Mit dem Agenten verbunden und mit einer anderen Sitzung versehen, wird eine Sitzungsbrücke angelegt, "
               "sobald der Start des Boards läuft (hier, nicht auf einem anderen Host): Der Launcher prüft sie und "
               "nennt seine Warnungen, Sie bestätigen, dann sehen die beiden Sitzungen einander als MCP-Server "
               "bridge-PEER. Sie wird nicht in die Projektdatei geschrieben."),
    "team": ("Connected to the agent, the board's Start starts a team (sandbox-ai team start on the board's host): a "
             "sandbox of this board's settings per member on its project folder, the lead first. Each member may have "
             "a role (added to its first prompt) and its own model, LLM server and mode. team start checks the team "
             "there first; the part shows the team's task board, and Open on the Teams page leads to it. It is not "
             "written into the project file.",
             "Mit dem Agenten verbunden, startet Start des Boards ein Team (sandbox-ai team start auf dem Host des "
             "Boards): pro Mitglied eine Sandbox mit den Einstellungen dieses Boards auf seinem Projektordner, die "
             "Leitung zuerst. Jedes Mitglied kann eine Rolle haben (seinem ersten Prompt angefügt) und ein eigenes "
             "Modell, einen eigenen LLM-Server und Modus. team start prüft das Team dort zuerst; das Teil zeigt das "
             "Aufgaben-Board des Teams, und Auf der Seite Teams öffnen führt dorthin. Es wird nicht in die Projektdatei geschrieben."),
    "companion": ("Connected to the agent, the start gets this agent beside it in the same sandbox (--with AGENT; "
                  "the team image with it). While the board's project runs, adding the part offers to add the agent "
                  "to the running sandbox now, and removing it offers to take it out (asked first).",
                  "Mit dem Agenten verbunden, bekommt der Start diesen Agenten neben sich in derselben Sandbox (--with "
                  "AGENT; das Team-Image mit ihm). Läuft das Projekt des Boards, bietet das Hinzufügen an, den "
                  "Agenten jetzt in die laufende Sandbox aufzunehmen, das Entfernen, ihn herauszunehmen (vorher "
                  "gefragt)."),
    "helper": ("Connected to the agent, the start gets this agent as its helper (--helper AGENT): a sandbox of its "
               "own on the same /work, an MCP server the agent hands tasks with ask. While the board's project runs, "
               "adding or removing the part offers the same on the running start (asked first).",
               "Mit dem Agenten verbunden, bekommt der Start diesen Agenten als Helfer (--helper AGENT): eine eigene "
               "Sandbox auf demselben /work, ein MCP-Server, dem der Agent mit ask Aufgaben gibt. Läuft das Projekt "
               "des Boards, bietet das Hinzufügen oder Entfernen des Teils dasselbe für den laufenden Start an "
               "(vorher gefragt)."),
    "ssh": ("Connected to the agent, the start gets this key's MCP server (--ssh-key NAME): a container of its own that "
            "reaches only the key's servers and holds the key in memory, with the tools ssh_exec, ssh_upload, "
            "ssh_download, ssh_list and ssh_targets. What only reads runs at once, the rest is asked; keys, credentials "
            "and secrets are never transferred; every call is logged, and three refusals within ten minutes pause the "
            "tools. Its image is built once: sandbox-ai build ssh.",
            "Mit dem Agenten verbunden, bekommt der Start den MCP-Server dieses Schlüssels (--ssh-key NAME): einen "
            "eigenen Container, der nur die Server des Schlüssels erreicht und den Schlüssel im Speicher hält, mit den "
            "Werkzeugen ssh_exec, ssh_upload, ssh_download, ssh_list und ssh_targets. Was nur liest, läuft sofort, der "
            "Rest wird erfragt; Schlüssel, Zugangsdaten und Geheimnisse werden nie übertragen; jeder Aufruf wird "
            "protokolliert, und drei Ablehnungen innerhalb von zehn Minuten halten die Werkzeuge an. Sein Image wird "
            "einmal gebaut: sandbox-ai build ssh."),
    "engine": ("Podman or Bubblewrap, the image or variant, and the agent's executable.",
               "Podman oder Bubblewrap, das Image oder die Variante und die ausführbare Datei des Agenten."),
    "other": ("Holds the options of the start that no other part shows, exactly as the command line has them: the "
              "security mode, canaries, a name, checkpoints, a preset of sandbox-ai, an option of another version. "
              "The board puts the part there when a command line, a preset or a project file brings such an option; "
              "its field takes them as a shell does, and an option another part owns moves to that part. The Expert "
              "view has a field for each of them. Removed, its options are gone from the start.",
              "Enthält die Optionen des Starts, die kein anderes Teil zeigt, genau wie die Befehlszeile sie hat: den "
              "Sicherheitsmodus, Canaries, einen Namen, Sicherungspunkte, eine Vorlage von sandbox-ai, eine Option einer anderen Version. Das Board legt das Teil an, wenn eine Befehlszeile, eine Vorlage oder eine Projektdatei eine solche Option mitbringt; sein Feld nimmt sie, wie eine Shell es tut, und eine "
              "Option, die einem anderen Teil gehört, wandert zu diesem Teil. Die Ansicht Experte "
              "hat für jede ein eigenes Feld. Wird es entfernt, sind seine Optionen aus dem Start verschwunden."),
}


def _kind_tips():
    from . import board as B
    found = {}
    for key, kind in B.KINDS.items():
        options = ", ".join(kind.options[:6]) + (", …" if len(kind.options) > 6 else "")
        cli = {"workspace": "--workspace, --workspace-ro", "mount": "--mount SRC:DEST[:ro|rw]", "mcp": "--mcp NAME", "service": "--service NAME[:KEY=VALUE,...]",
               "bridge": "sandbox-ai bridge add A B --allow CAPS",
               "team": "sandbox-ai team start NAME --agents A,B --role A=TEXT --member-model A=MODEL",
               "companion": "--with AGENT; sandbox-ai agents add START AGENT",
               "helper": "--helper AGENT; sandbox-ai agents add START AGENT --helper",
               "ssh": "--ssh-key NAME; sandbox-ai ssh-keys add|list|log",
               "proxy": "--no-proxy, --allow-http, --no-inspect"}.get(key, options)
        found[f"kind.{key}"] = Tip(f"kind.{key}", both(kind.title), both(kind.help), Text(*KIND_DOES[key]), cli,
                                   KIND_SECTIONS[key])
    return found


# -- areas and controls --

AREA_TIPS = (
    # Start
    _tip("launch.agent", ("Agent", "Agent"),
         ("The coding agent the sandbox runs - Claude Code, Codex, OpenCode, Goose ... -, each in its own image.",
          "Der Coding-Agent, den die Sandbox ausführt - Claude Code, Codex, OpenCode, Goose ... -, jeder in seinem "
          "eigenen Image."),
         ("The form below shows the options of this agent; the command line follows.",
          "Das Formular darunter zeigt die Optionen dieses Agenten; die Befehlszeile folgt."),
         "sandbox-ai claude | codex | opencode | hermes | qwen | dsh | goose", "page-launch"),
    _tip("launch.host", ("Host", "Host"),
         ("Where it starts: this machine, or a host of sandbox-ai hosts (over SSH). The Model choice, the presets "
          "and the choosers of the form (VPN profiles, kits, identities, MCP servers, image variants) follow it.",
          "Wo es startet: dieser Rechner oder ein Host von sandbox-ai hosts (über SSH). Die Modellwahl, die "
          "Vorlagen und die Auswahllisten des Formulars (VPN-Profile, Kits, Identitäten, MCP-Server, "
          "Image-Varianten) folgen ihm."),
         ("On another host paths are that host's, chosen from its folders (listed over SSH) or typed in; what its "
          "sandbox-ai does not know is greyed out, and a start that needs it is refused with its names.",
          "Auf einem anderen Host sind Pfade die dieses Hosts, aus seinen Ordnern gewählt (über SSH aufgelistet) "
          "oder eingetippt; was sein sandbox-ai nicht kennt, ist ausgegraut, und ein Start, der es braucht, wird "
          "mit den Namen abgelehnt."),
         "sandbox-ai hosts run HOST -- AGENT", "hosts"),
    _tip("launch.model", ("Model", "Modell"),
         ("The agent's own provider (cloud), or an LLM server registered on the chosen host, as NAME or NAME:MODEL.",
          "Der eigene Anbieter des Agenten (Cloud) oder ein auf dem gewählten Host registrierter LLM-Server, als NAME "
          "oder NAME:MODELL."),
         ("A server sets --llm and empties --model; the box \"only this server\" adds --no-provider-defaults. A "
          "server the agent cannot use is shown greyed out.",
          "Ein Server setzt --llm und leert --model; das Kästchen „nur dieser Server“ fügt --no-provider-defaults "
          "hinzu. Ein "
          "Server, den der Agent nicht nutzen kann, wird ausgegraut gezeigt."),
         "--llm NAME[:MODEL]", "llm"),
    _tip("launch.profile", ("Profile", "Profil"),
         ("Your saved option sets for the Board page (Save as profile…): host, agent, options and arguments, "
          "loaded with Load.",
          "Ihre gespeicherten Optionssätze der Seite Board (Als Profil speichern…): Host, Agent, Optionen und "
          "Argumente, geladen mit Laden."),
         ("Load fills the whole form with the profile; nothing starts until you press a start button.",
          "Laden füllt das ganze Formular mit dem Profil; nichts startet, bevor Sie eine Start-Schaltfläche drücken."),
         "", "page-launch"),
    _tip("launch.form", ("Every option", "Alle Optionen"),
         ("All launcher options of the agent in groups: network, proxy and privacy, Git, logins, kits, display, "
          "hardware. What the administrator's policy forbids is greyed out.",
          "Alle Optionen des Launchers in Gruppen: Netzwerk, Proxy und Datenschutz, Git, Logins, Kits, Anzeige, "
          "Hardware. Was die Richtlinie des Administrators verbietet, ist ausgegraut."),
         ("Each change updates the command line below at once; fields that widen the sandbox are marked.",
          "Jede Änderung aktualisiert sofort die Befehlszeile darunter; Felder, die die Sandbox erweitern, sind "
          "markiert."),
         "sandbox-ai AGENT --help", "page-launch"),
    _tip("launch.preview", ("The command line", "Die Befehlszeile"),
         ("Exactly what the app runs for a start, as you would type it in a terminal - and a field: edit an option "
          "or paste a whole line, and once it can be read the fields above and the Board show it.",
          "Genau das, was die App für einen Start ausführt, so wie Sie es in einem Terminal tippen würden - und ein "
          "Feld: Bearbeiten Sie eine Option oder fügen Sie eine ganze Zeile ein; sobald sie lesbar ist, zeigen die "
          "Felder darüber und das Board sie."),
         ("A line that cannot be read changes nothing and says why below it. Copy command copies it to start the "
          "same sandbox from a shell, a script or another machine.",
          "Eine Zeile, die sich nicht lesen lässt, ändert nichts und sagt darunter, warum. Befehl kopieren kopiert "
          "sie, um dieselbe Sandbox aus einer Shell, einem Skript oder auf einem anderen Rechner zu starten."),
         "sandbox-ai AGENT [options] [-- ARGS]", "page-launch"),
    _tip("launch.dry", ("Dry run", "Probelauf"),
         ("The launcher checks options, policy, images and network and shows its plan.",
          "Der Launcher prüft Optionen, Richtlinie, Images und Netzwerk und zeigt seinen Plan."),
         ("Nothing is started and nothing is changed; a refusal says which option is wrong.",
          "Nichts wird gestartet und nichts geändert; eine Ablehnung nennt die falsche Option."),
         "--dry-run", "page-launch"),
    _tip("launch.session", ("Session", "Sitzung"),
         ("A named sandbox that keeps running when you close the terminal or the app.",
          "Eine benannte Sandbox, die weiterläuft, wenn Sie das Terminal oder die App schließen."),
         ("Start with “as session” ticked starts it detached; attach, pause, resume and stop it on Sessions.",
          "Start mit angehaktem „als Sitzung“ startet sie im Hintergrund; Verbinden, Pausieren, Fortsetzen und "
          "Stoppen auf der Seite Sitzungen."),
         "--session NAME", "sessions"),
    # Board
    _tip("board.palette", ("Parts", "Teile"),
         ("Everything you can add to the sandbox: folders, network, MCP and LLM servers, VPN, devices, limits and "
          "more. Parts that may exist once and are on the board already are greyed out.",
          "Alles, was Sie der Sandbox hinzufügen können: Ordner, Netzwerk, MCP- und LLM-Server, VPN, Geräte, Grenzen "
          "und mehr. Teile, die es nur einmal geben darf und die schon auf dem Board sind, sind ausgegraut."),
         ("Drag a part onto the board to place it where you drop it, or double-click it (or press Enter) to add it. "
          "The guide then asks what it needs. The (?) of a row explains that part.",
          "Ziehen Sie ein Teil auf das Board, um es dort abzulegen, oder doppelklicken Sie es (oder drücken Sie "
          "Enter), um es hinzuzufügen. Der Guide fragt dann, was es braucht. Das (?) einer Zeile erklärt dieses Teil."),
         "", "page-board"),
    _tip("board.canvas", ("The board", "Das Board"),
         ("One sandbox as parts and connections. An arrow means flow: folders give the agent its files, its "
          "connections pass the proxy to the network.",
          "Eine Sandbox als Teile und Verbindungen. Ein Pfeil bedeutet Fluss: Ordner geben dem Agenten seine "
          "Dateien, seine Verbindungen laufen über den Proxy ins Netzwerk."),
         ("Drag a part to move it, from its right port onto another to connect them; Delete removes the selection; a "
          "right click opens the part's menu. Drop a folder to add it, a .sandbox-ai.json to open its project, a "
          "preset file to import it. Keyboard: the arrow keys choose a part, Enter opens its properties, Alt+arrow "
          "moves it, Ctrl+A chooses all. Every change is one step of Undo.",
          "Ziehen Sie ein Teil, um es zu verschieben, von seinem rechten Anschluss auf einen anderen, um sie "
          "zu verbinden; Entf entfernt die Auswahl; ein Rechtsklick öffnet das Menü des Teils. Legen Sie einen "
          "Ordner ab, um ihn hinzuzufügen, eine .sandbox-ai.json, um ihr Projekt zu öffnen, eine Vorlagen-Datei, "
          "um sie zu importieren. Tastatur: Die Pfeiltasten wählen ein Teil, Enter öffnet seine Eigenschaften, "
          "Alt+Pfeil verschiebt es, Strg+A wählt alle. Jede Änderung ist ein Schritt von Rückgängig."),
         ".sandbox-ai.json", "page-board"),
    _tip("board.inspector", ("Inspector", "Inspektor"),
         ("The settings of the selected part, built from the launcher's own options with their help texts.",
          "Die Einstellungen des gewählten Teils, aufgebaut aus den Optionen des Launchers mit ihren Hilfetexten."),
         ("A change applies to the board at once and is one step of Undo; Wizard (bottom left) asks the questions "
          "again. Seldom needed options are folded under More options (a finding about one opens it). Drag the "
          "panel's title to another edge or out of the window to float it; its arrow folds it to a strip; View › "
          "Panels shows or closes it.",
          "Eine Änderung gilt sofort auf dem Board und ist ein Schritt von Rückgängig; Wizard (links unten) stellt "
          "die Fragen erneut. Selten nötige Optionen sind unter Weitere Optionen eingeklappt (ein Befund zu einer "
          "öffnet sie). Ziehen Sie den Titel des Bereichs an einen anderen Rand oder aus dem Fenster, damit er "
          "schwebt; sein Pfeil klappt ihn zu einem Streifen ein; Ansicht › Bereiche zeigt oder schließt ihn."),
         "", "page-board"),
    _tip("board.findings", ("Findings and score", "Befunde und Punktzahl"),
         ("What the launcher or the policy would refuse (✘), what makes little sense (!), and what weakens the "
          "sandbox, with a security score of 100.",
          "Was der Launcher oder die Richtlinie ablehnen würde (✘), was wenig Sinn ergibt (!) und was die Sandbox "
          "schwächt, mit einer Sicherheitspunktzahl von 100."),
         ("Shown when you ask for it: the score's button above the board, or View › Panels. Double-click a finding to "
          "select its part. Apply and Start refuse while there is an error.",
          "Wird gezeigt, wenn Sie danach fragen: die Schaltfläche des Sicherheitswerts über dem Board oder Ansicht › "
          "Bereiche. Doppelklicken Sie einen Befund, um sein Teil zu wählen. Übernehmen und Starten verweigern, "
          "solange es einen Fehler gibt."),
         "", "page-board"),
    _tip("board.command", ("Command line and verdict", "Befehlszeile und Urteil"),
         ("The board as the launcher's command line, and below it the launcher's own verdict from a dry run in "
          "the background after each change.",
          "Das Board als Befehlszeile des Launchers und darunter das Urteil des Launchers aus einem Probelauf im "
          "Hintergrund nach jeder Änderung."),
         None, "sandbox-ai AGENT --dry-run", "page-board"),
    _tip("board.apply", ("Apply", "Übernehmen"),
         ("Writes the board as .sandbox-ai.json into the first workspace and trusts exactly that content; the "
          "layout goes into .sandbox-ai.board.json.",
          "Schreibt das Board als .sandbox-ai.json in den ersten Arbeitsordner und vertraut genau diesem Inhalt; das "
          "Layout geht in .sandbox-ai.board.json."),
         ("You see the file and what changes before anything is written; later starts of the project use it.",
          "Sie sehen die Datei und was sich ändert, bevor etwas geschrieben wird; spätere Starts des Projekts "
          "nutzen sie."),
         "sandbox-ai wizard trust", "page-board"),
    _tip("board.dry", ("Dry run", "Probelauf"),
         ("Asks the launcher about exactly this board and shows its plan.",
          "Fragt den Launcher nach genau diesem Board und zeigt seinen Plan."),
         ("Nothing starts; a refusal names the option it does not accept.",
          "Nichts startet; eine Ablehnung nennt die Option, die er nicht annimmt."),
         "--dry-run", "page-board"),
    _tip("board.presets", ("Presets and wizard", "Vorlagen und Assistent"),
         ("New project… sets up a new project: on this machine step by step (the wizard), or in a folder of a host "
          "of sandbox-ai hosts. New from preset… opens the gallery: ready boards, sandbox-ai's presets and your own.",
          "Neues Projekt… richtet ein neues Projekt ein: auf diesem Rechner Schritt für Schritt (der Assistent) oder "
          "in einem Ordner eines Hosts von sandbox-ai hosts. Neu aus Vorlage… öffnet die Galerie: fertige Boards, die "
          "Vorlagen von sandbox-ai und Ihre eigenen Vorlagen."),
         ("In the gallery, Save the board as a preset… keeps the board shown now as your own preset.",
          "In der Galerie speichert Board als Vorlage speichern… das gezeigte Board als Ihre eigene Vorlage."),
         "sandbox-ai presets list", "app-presets-gallery"),
    _tip("board.folder", ("Change folder", "Ordner ändern"),
         ("Change folder… puts this very board on another project folder: every part and setting stays; its main "
          "workspace, its project file's place and its changes move there.",
          "Ordner ändern… setzt genau dieses Board auf einen anderen Projektordner: Jedes Teil und jede Einstellung "
          "bleibt; sein Hauptarbeitsordner, der Ort seiner Projektdatei und seine Änderungen ziehen dorthin um."),
         ("Nothing is written there before Apply; Undo takes it back. A folder with a .sandbox-ai.json of its own: "
          "you are asked whether to load that file instead.",
          "Dort wird vor Übernehmen nichts geschrieben; Rückgängig nimmt es zurück. Hat der Ordner eine eigene "
          ".sandbox-ai.json, werden Sie gefragt, ob stattdessen diese Datei geladen wird."),
         "--workspace", "page-board"),
    _tip("board.tools", ("Undo, arrange, zoom", "Rückgängig, Anordnen, Zoom"),
         ("Undo and Redo go through every change of this project's board; Arrange lays the parts out in columns; "
          "+, − and Fit zoom.",
          "Rückgängig und Wiederholen gehen durch jede Änderung am Board dieses Projekts; Anordnen legt die Teile"
          " in Spalten; +, − und Einpassen zoomen."),
         ("Ctrl and the mouse wheel zoom too. Drag with the right or the middle mouse button to move the view; a "
          "right click opens a menu (add a part there, select all, fit, zoom 100 %, or the part's own actions).",
          "Strg und das Mausrad zoomen ebenfalls. Ziehen Sie mit der rechten oder der mittleren Maustaste, um die "
          "Ansicht zu verschieben; ein Rechtsklick öffnet ein Menü (ein Teil dort hinzufügen, alles auswählen, "
          "einpassen, Zoom 100 % oder die Aktionen des Teils)."),
         "", "page-board"),
    # Sandboxes & sessions
    _tip("sandboxes.table", ("Sandboxes, sessions, MCP servers", "Sandboxen, Sitzungen, MCP-Server"),
         ("Everything that runs or is kept, on this computer and every host, as a tree: host, its starts, and under "
          "each start its MCP servers, helpers and pod. Bold: the current project; asking: an open question; "
          "greyed: a host that did not answer.",
          "Alles, was läuft oder aufbewahrt wird, auf diesem Rechner und jedem Host, als Baum: Host, seine Starts "
          "und unter jedem Start seine MCP-Server, Helfer und sein Pod. Fett: das aktuelle Projekt; fragt: eine "
          "offene Frage; ausgegraut: ein Host, der nicht antwortete."),
         ("Select a start for its details and the buttons that act on it. Ctrl+click or Shift+click selects "
          "several: Stop, Pause, Resume and Delete then act on each (one question names them). The hosts are read "
          "every 10 seconds while the page is shown.",
          "Wählen Sie einen Start für seine Details und die Schaltflächen, die auf ihn wirken. Strg+Klick oder "
          "Umschalt+Klick wählt mehrere: Stoppen, Pausieren, Fortsetzen und Löschen wirken dann auf jeden (eine "
          "Rückfrage nennt sie). Die Hosts werden alle 10 Sekunden gelesen, solange die Seite zu sehen ist."),
         "sandbox-ai list", "sessions"),
    _tip("sandboxes.only_project", ("Only the current project", "Nur das aktuelle Projekt"),
         ("Limits the list to the sandboxes and sessions of the project open now.",
          "Beschränkt die Liste auf die Sandboxen und Sitzungen des gerade offenen Projekts."),
         None, "", "page-sandboxes"),
    _tip("sandboxes.ended", ("Ended", "Beendete"),
         ("Also lists the starts that ended: stopped MCP servers and whatever else sandbox-ai keeps, on this "
          "computer and every host.",
          "Listet auch die beendeten Starts: gestoppte MCP-Server und was sandbox-ai sonst noch aufbewahrt, auf "
          "diesem Rechner und jedem Host."),
         ("History… shows what happened to the selected start; Clean up… removes leftovers and kept starts "
          "unused for longer than keep_days (none set: 90 days), after showing what it would remove.",
          "Verlauf… zeigt, was mit dem gewählten Start geschah; Aufräumen… entfernt Reste und aufbewahrte Starts, "
          "die länger als keep_days ungenutzt sind (keines gesetzt: 90 Tage), nachdem es gezeigt hat, was es "
          "entfernen würde."),
         "sandbox-ai list --all, sandbox-ai gc", "page-sandboxes"),
    _tip("sandboxes.hosts", ("Host", "Host"),
         ("Whose starts are listed: all of them, this machine's or one host's of sandbox-ai hosts. Shown once "
          "there are hosts; Show starts on the Hosts page sets it.",
          "Wessen Starts aufgelistet sind: alle, die dieses Rechners oder die eines Hosts von sandbox-ai hosts. "
          "Zu sehen, sobald es Hosts gibt; Starts zeigen auf der Seite Hosts stellt es ein."),
         ("Each host is read on its own: one that hangs holds up no other, and its rows stay greyed with when it "
          "answered last. Clean up… acts on the host chosen here. The pages with a host chooser of their own "
          "(Credentials, Activity, Statistics, LLM traffic and the others) show the host chosen here when they are "
          "shown next; one chosen on such a page holds until it is changed here again.",
          "Jeder Host wird für sich gelesen: Einer, der hängt, hält keinen anderen auf, und seine Zeilen bleiben "
          "ausgegraut mit der Zeit seiner letzten Antwort. Aufräumen… wirkt auf den hier gewählten Host. Die Seiten "
          "mit einer eigenen Host-Auswahl (Zugangsdaten, Aktivität, Statistik, LLM-Verkehr und die anderen) zeigen "
          "den hier gewählten Host, wenn sie das nächste Mal zu sehen sind; ein auf einer solchen Seite gewählter "
          "bleibt, bis er hier wieder geändert wird."),
         "sandbox-ai hosts run HOST -- list --json", "page-hosts"),
    _tip("sandboxes.storage", ("Optimize, Storage", "Optimieren, Speicher"),
         ("Optimize… lists what could be freed on this machine or the host chosen above, each with how much, its "
          "command and whether it is safe while starts run; tick and Apply selected…. Storage… (a session's icon) is "
          "the same for one start, with its HOME by kind and its growth.",
          "Optimieren… listet, was auf diesem Rechner oder dem oben gewählten Host frei werden könnte, jeweils mit "
          "Menge, Befehl und ob es sicher ist, während Starts laufen; ankreuzen und Ausgewählte übernehmen…. "
          "Speicher… (ein Symbol einer Sitzung) ist dasselbe für einen Start, mit seinem HOME nach Art und seinem "
          "Wachstum."),
         ("Nothing is removed before Apply selected… asks; each item runs its own command (gc --only …), that and "
          "nothing else. The Size column shows each start's size at the last check, its growth on hover.",
          "Nichts wird entfernt, bevor Ausgewählte übernehmen… fragt; jeder Eintrag führt seinen eigenen Befehl aus "
          "(gc --only …), das und nichts sonst. Die Spalte Größe zeigt die Größe jedes Starts bei der letzten "
          "Prüfung, sein Wachstum beim Zeigen."),
         "sandbox-ai gc --check [--home NAME]", "storage-check"),
    _tip("sandboxes.manage", ("Rename, History, Disk usage, Clean up",
                              "Umbenennen, Verlauf, Speicherbelegung, Aufräumen"),
         ("Rename… gives the selected start another name: its run id stays, and so do its row and its tab. "
          "History… shows its starts, ends, pauses and renames. Disk usage… shows how much space what sandbox-ai "
          "keeps takes, and what a clean-up would free. Clean up… removes leftovers and kept starts unused "
          "for longer than keep_days (none set: 90 days, announced 14 days ahead; keep_days 0: never), MCP root "
          "file systems no server uses, and compresses the logs of ended runs and of MCP servers.",
          "Umbenennen… gibt dem gewählten Start einen anderen Namen: Seine Lauf-ID bleibt, und mit ihr seine Zeile "
          "und sein Tab. Verlauf… zeigt seine Starts, Enden, Pausen und Umbenennungen. Speicherbelegung… zeigt, wie "
          "viel Platz das belegt, was sandbox-ai aufbewahrt, und was ein Aufräumen freigäbe. Aufräumen… entfernt "
          "Reste und aufbewahrte Starts, die länger als keep_days ungenutzt sind (keines gesetzt: 90 Tage, 14 Tage "
          "vorher angekündigt; keep_days 0: nie), MCP-Wurzeldateisysteme, die kein Server nutzt, und komprimiert "
          "die Protokolle beendeter Läufe und der MCP-Server."),
         ("Clean up shows what it would remove and asks; it removes exactly that, or nothing when the list "
          "changed meanwhile. From Disk usage…, Clean up with the caches… also empties the download caches in the "
          "kept HOMEs, and HOMEs in depth… shows what in each kept HOME is big, by kind. They wait while a command "
          "runs.",
          "Aufräumen zeigt, was es entfernen würde, und fragt; es entfernt genau das, oder nichts, wenn sich die "
          "Liste inzwischen geändert hat. Aus Speicherbelegung… leert Aufräumen mit den Caches… auch die "
          "Download-Caches in den aufbewahrten HOMEs, und HOMEs im Detail… zeigt, was in jedem aufbewahrten HOME "
          "groß ist, nach Art. Sie warten, solange ein Befehl läuft."),
         "sandbox-ai rename OLD NEW, sandbox-ai list --history NAME, sandbox-ai gc --usage, sandbox-ai gc --usage "
         "--detail, sandbox-ai gc --dry-run",
         "page-sandboxes"),
    _tip("sandboxes.stop", ("Stop", "Stoppen"),
         ("Ends the selected sandbox after asking (several selected: each of them, after one question); its "
          "launcher cleans up. A session can be paused instead. Stop all… ends every start that runs here and on "
          "the hosts (or the host chosen above), after showing the list.",
          "Stoppt die gewählte Sandbox nach Rückfrage (mehrere gewählt: jede davon, nach einer Rückfrage); ihr "
          "Launcher räumt auf. Eine Sitzung lässt sich stattdessen pausieren. Alle stoppen… stoppt jeden Start, "
          "der hier und auf den Hosts (oder dem oben gewählten Host) läuft, nachdem es die Liste gezeigt hat."),
         None, "sandbox-ai stop NAME, sandbox-ai stop --all", "sessions"),
    _tip("sandboxes.live", ("While it runs", "Während sie läuft"),
         ("Changes for a running sandbox: allow or revoke a host, hand over a device, change the limits, show "
          "its log, add or remove a workspace (a folder, a single file, with a name of its own), add or remove "
          "an MCP server or a helper agent without a restart, and Reload rules (its proxy reads your rulesets and "
          "its project's anew).",
          "Änderungen für eine laufende Sandbox: einen Host erlauben oder entziehen, ein Gerät geben, die Grenzen "
          "ändern, ihr Protokoll zeigen, einen Arbeitsordner (einen Ordner, eine einzelne Datei, mit eigenem Namen) "
          "hinzufügen oder entfernen, einen MCP-Server oder einen Helfer-Agenten ohne Neustart hinzufügen oder "
          "entfernen und Regeln neu laden (ihr Proxy liest Ihre Regelwerke und die ihres Projekts neu)."),
         ("Allowed hosts, devices and limits last until the sandbox ends; a session keeps an added folder for its "
          "restart unless it is read-only. An MCP server added here is kept for the start's later starts too "
          "(Remove MCP server… takes it from them); where the agent needs a restart to see it, the app offers one "
          "(the agent continues its conversation). Each widening asks first; the project file stays as it is.",
          "Erlaubte Hosts, Geräte und Grenzen gelten, bis die Sandbox endet; eine Sitzung behält einen "
          "hinzugefügten Ordner für ihren Neustart, außer er ist nur lesbar. Ein hier hinzugefügter MCP-Server "
          "bleibt auch für die späteren Starts des Starts (MCP-Server entfernen… nimmt ihn ihnen); braucht der "
          "Agent einen Neustart, um ihn zu sehen, bietet die App einen an (der Agent setzt sein Gespräch fort). "
          "Jede Erweiterung fragt zuerst; die Projektdatei bleibt, wie sie ist."),
         "sandbox-ai net allow | devices | limits | workspace add | mcp attach --live | mcp detach --live | "
         "rules reload",
         "page-sandboxes"),
    _tip("sandboxes.bridges", ("Bridges", "Brücken"),
         ("The session bridges between running sessions of this machine: who reaches whom with what, their state "
          "and calls. Both sessions' State says \"bridged with PEER\".",
          "Die Sitzungsbrücken zwischen laufenden Sitzungen dieses Rechners: wer wen womit erreicht, ihr Zustand und "
          "ihre Aufrufe. Der Zustand beider Sitzungen sagt „verbunden mit PEER“."),
         ("New bridge… asks what one session may do to the other (message, ask, files, watch), lets the launcher "
          "check it and say its warnings - the egress direction above all - and makes it once you confirm. Show, "
          "Revoke… and Resume… act on the bridge selected.",
          "Neue Brücke… fragt, was eine Sitzung mit der anderen tun darf (message, ask, Dateien, watch), lässt den "
          "Launcher sie prüfen und seine Warnungen nennen - vor allem die Richtung, in der Daten hinausgehen - und "
          "legt sie an, sobald Sie bestätigen. Zeigen, Zurücknehmen… und Fortsetzen… wirken auf die gewählte "
          "Brücke."),
         "sandbox-ai bridge add | list | show | revoke | resume", "bridges"),
    # Approvals
    _tip("approvals.open", ("Open questions", "Offene Fragen"),
         ("What running sandboxes ask, on this computer and on every host: a destination not allowed yet, a push "
          "with warnings, an MCP tool call, a page to open.",
          "Was laufende Sandboxen fragen, auf diesem Rechner und auf jedem Host: ein noch nicht erlaubtes Ziel, ein "
          "Push mit Warnungen, ein MCP-Werkzeugaufruf, eine zu öffnende Seite."),
         ("The sandbox waits for your answer; unanswered in time, the request fails and the question stays open. Each "
          "question is answered on its own: a slow host never holds up the others.",
          "Die Sandbox wartet auf Ihre Antwort; ohne rechtzeitige Antwort scheitert die Anfrage, und die Frage bleibt "
          "offen. Jede Frage wird für sich beantwortet: Ein langsamer Host hält die anderen nie auf."),
         "--ask, sandbox-ai approvals list", "approvals"),
    _tip("approvals.hosts", ("Questions from:", "Rückfragen von:"),
         ("Whose questions are listed: every host's, this machine's or one host's. Show questions on the Hosts "
          "page sets it.",
          "Wessen Fragen aufgelistet sind: die aller Hosts, die dieses Rechners oder die eines Hosts. Fragen "
          "zeigen auf der Seite Hosts stellt es ein."),
         None, "sandbox-ai hosts run HOST -- approvals list", "page-approvals"),
    _tip("approvals.scope", ("For how long", "Für wie lange"),
         ("One button per scope, each one click: Allow once (this time only), Allow for this run (every same "
          "request until this sandbox stops; a resumed session asks once whether to release its destinations again) "
          "or Allow always (remembered for the project: its later starts and resumed sessions too). The security mode, "
          "the administrator and the kind of question decide which are offered; one that is off says why.",
          "Eine Schaltfläche je Geltung, jede mit einem Klick: Einmal erlauben (nur dieses Mal), Für diesen Lauf "
          "erlauben (jede gleiche Anfrage, bis diese Sandbox stoppt; eine fortgesetzte Sitzung fragt einmal, ob ihre "
          "Ziele wieder freigegeben werden) oder Immer erlauben (für das Projekt gemerkt: auch bei seinen späteren Starts und "
          "fortgesetzten Sitzungen). Sicherheitsmodus, Administrator und Art der Frage bestimmen, welche angeboten "
          "werden; eine abgeschaltete sagt, warum."),
         ("Keys: Ctrl+Enter allows once, Ctrl+Shift+Enter for this run, Ctrl+Shift+A always; Enter in the list "
          "answers with the main (highlighted) button (for this run on a connection or lookup, else once), only in a list you "
          "chose yourself - never in a window that just opened. Deny for this run (Ctrl+Shift+D) refuses it until the "
          "run ends, Deny once only this time, Block always (Ctrl+Shift+K) at every later start of the project. "
          "Each acts at once; Undo takes it back for a few seconds.",
          "Tasten: Strg+Eingabe erlaubt einmal, Strg+Umschalt+Eingabe für diesen Lauf, Strg+Umschalt+A immer; "
          "Eingabe in der Liste antwortet mit der hervorgehobenen Hauptschaltfläche (für diesen Lauf bei einer Verbindung oder "
          "Namensauflösung, sonst einmal), nur in einer selbst gewählten Liste - nie in einem gerade geöffneten "
          "Fenster. Für diesen Lauf ablehnen "
          "(Strg+Umschalt+D) weist es bis zum Ende des Laufs ab, Einmal ablehnen nur dieses Mal, Immer sperren "
          "(Strg+Umschalt+K) bei jedem späteren Start des Projekts. Jedes wirkt sofort; Rückgängig nimmt es einige "
          "Sekunden lang zurück."),
         "sandbox-ai approvals allow | deny ID --scope once|run|always", "approvals"),
    _tip("approvals.always", ("Allowed or blocked always", "Immer erlaubt oder blockiert"),
         ("Your standing answers per project, of this machine or of a host chosen beside Refresh.",
          "Ihre dauerhaften Antworten pro Projekt, die dieses Rechners oder eines Hosts, den Sie neben "
          "Neu laden wählen."),
         ("Forget… one, there too, and the sandbox asks again the next time.",
          "Nach Vergessen… (auch dort) fragt die Sandbox beim nächsten Mal wieder."),
         "sandbox-ai approvals remembered, sandbox-ai approvals forget", "approvals"),
    # Terminals
    _tip("terminals.tabs", ("Terminal tabs", "Terminal-Tabs"),
         ("The sandboxes started in the app, builds and logins, each in a tab: the agent in tmux window 0, a shell "
          "in window 1.",
          "Die in der App gestarteten Sandboxen, Builds und Anmeldungen, jede in einem Tab: der Agent in tmux-Fenster 0, "
          "eine Shell in Fenster 1."),
         ("Ctrl-b d detaches from a session, which keeps running; closing a tab of a one-off run ends it.",
          "Strg-b d trennt sich von einer Sitzung, die weiterläuft; das Schließen des Tabs eines einmaligen Laufs "
          "beendet ihn."),
         "--tmux", "page-terminals"),
    # Connections
    _tip("connections.directory", ("Log folder", "Protokollordner"),
         ("Which logs are read: the project's log folder, one of an earlier run, or one you choose.",
          "Welche Protokolle gelesen werden: der Protokollordner des Projekts, einer eines früheren Laufs oder einer Ihrer "
          "Wahl."),
         None, "sandbox-ai logs, --log-dir", "logs"),
    _tip("connections.filter", ("Filter", "Filter"),
         ("Shows only requests whose host, path or method contains the text; “only refused and errors” shows what was "
          "not let through or failed.",
          "Zeigt nur Anfragen, deren Host, Pfad oder Methode den Text enthält; „nur Abgelehntes und Fehler“ zeigt, "
          "was nicht durchgelassen wurde oder scheiterte."),
         None, "", "page-connections"),
    _tip("connections.table", ("Connections", "Verbindungen"),
         ("Every connection the proxy saw: allowed, asked or refused, with method, status, target and size. Search "
          "and the filters above narrow it.",
          "Jede Verbindung, die der Proxy sah: erlaubt, gefragt oder abgewiesen, mit Methode, Status, Ziel und "
          "Größe. Suche und Filter darüber engen sie ein."),
         ("Select a row to see the request and its answer below as they went over the wire; right-click: Copy as "
          "curl command, Python or Ruby script.",
          "Wählen Sie eine Zeile, um Anfrage und Antwort unten zu sehen, wie sie über die Leitung gingen; "
          "Rechtsklick: als curl-Befehl, Python- oder Ruby-Skript kopieren."),
         "", "proxy"),
    _tip("connections.detail", ("One request", "Eine Anfrage"),
         ("The request as it went over the wire - request line, headers in their order, the body as sent; the "
          "credentials the proxy put in are stars. Parsed: sandbox-ai's own record, the rule that decided and the "
          "option that would allow a refused one.",
          "Die Anfrage, wie sie über die Leitung ging - Anfragezeile, Header in ihrer Reihenfolge, der Inhalt wie "
          "gesendet; die Zugangsdaten, die der Proxy einsetzte, sind Sternchen. Geparst: der eigene Eintrag von "
          "sandbox-ai, die Regel, die entschied, und die Option, die eine abgelehnte erlauben würde."),
         None, "--allow-host, --allow-http", "network"),
    # Activity
    _tip("activity.source", ("Which run", "Welcher Lauf"),
         ("The run whose activity is shown: prompts, replies, tool calls, commands, files, connections, questions "
          "and the taint, in order.",
          "Der Lauf, dessen Aktivität gezeigt wird: Prompts, Antworten, Werkzeugaufrufe, Befehle, Dateien, "
          "Verbindungen, Fragen und der Taint, der Reihe nach."),
         None, "sandbox-ai activity", "logs"),
    _tip("activity.kinds", ("Kinds", "Arten"),
         ("Chooses which kinds of events are listed.", "Wählt, welche Arten von Ereignissen gezeigt werden."),
         None, "", "page-activity"),
    _tip("activity.table", ("Events", "Ereignisse"),
         ("The run's events in order; with follow on, new ones appear as they happen.",
          "Die Ereignisse des Laufs der Reihe nach; mit Mitverfolgen erscheinen neue, sobald sie geschehen."),
         ("Select one to see everything about it below.", "Wählen Sie eines, um unten alles darüber zu sehen."),
         "", "page-activity"),
    _tip("activity.detail", ("One event", "Ein Ereignis"),
         ("Everything recorded about the selected event; from here to its connection or file.",
          "Alles, was zum gewählten Ereignis aufgezeichnet ist; von hier zu seiner Verbindung oder Datei."),
         None, "", "page-activity"),
    # LLM traffic
    _tip("traffic.source", ("Which run", "Welcher Lauf"),
         ("The run or session whose model requests are shown: every run with an LLM traffic log, the running "
          "first.",
          "Der Lauf oder die Sitzung, deren Modellanfragen gezeigt werden: jeder Lauf mit einem LLM-Verkehrsprotokoll, "
          "die laufenden zuerst."),
         None, "sandbox-ai llm traffic --runs", "page-traffic"),
    _tip("traffic.search", ("Search the run", "Den Lauf durchsuchen"),
         ("Lists only the requests whose messages, tools or answer contain the text (the whole run is searched).",
          "Zeigt nur die Anfragen, deren Nachrichten, Werkzeuge oder Antwort den Text enthalten (der ganze Lauf wird "
          "durchsucht)."),
         None, "sandbox-ai llm traffic --grep TEXT", "page-traffic"),
    _tip("traffic.table", ("Requests", "Anfragen"),
         ("Each request to the model: time, model, tokens, time taken, status, how many messages were new, what "
          "the loop guard did.",
          "Jede Anfrage an das Modell: Zeit, Modell, Tokens, Dauer, Status, wie viele Nachrichten neu waren, was der "
          "Schleifenschutz tat."),
         ("Select one to read it as a chat.", "Wählen Sie eine, um sie als Chat zu lesen."), "", "page-traffic"),
    _tip("traffic.new", ("New in this request", "Neu in dieser Anfrage"),
         ("Only the messages this request added to the conversation; off: everything that went to the model.",
          "Nur die Nachrichten, die diese Anfrage dem Gespräch hinzufügte; aus: alles, was an das Modell ging."),
         None, "sandbox-ai llm traffic --full", "page-traffic"),
    _tip("traffic.detail", ("One request", "Eine Anfrage"),
         ("The chat (tool calls and results fold open with a click), the parameters with the relay's changes "
          "marked, and the raw record.",
          "Der Chat (Werkzeugaufrufe und Ergebnisse klappen mit einem Klick auf), die Parameter mit den markierten "
          "Änderungen des Relays und der rohe Eintrag."),
         None, "sandbox-ai llm traffic --request N", "page-traffic"),
    # Statistics
    _tip("statistics.directory", ("Which project", "Welches Projekt"),
         ("The log folder whose runs are counted: tokens, requests and tool calls per run and per agent.",
          "Der Protokollordner, dessen Läufe gezählt werden: Tokens, Anfragen und Werkzeugaufrufe pro Lauf und pro "
          "Agent."),
         None, "--log-dir", "logs"),
    # System monitor
    _tip("monitor.tree", ("What runs, by project", "Was läuft, nach Projekt"),
         ("Every running sandbox under its project - an MCP server or a helper under the start it serves - with "
          "its CPUs (and their share of its limit), memory of its limit, disk IO, network, processes, its trend "
          "of the last 15 minutes and its warnings.",
          "Jede laufende Sandbox unter ihrem Projekt - ein MCP-Server oder Helfer unter dem Start, dem er dient - "
          "mit ihren CPUs (und deren Anteil an ihrer Grenze), Speicher ihrer Grenze, Platten-IO, Netzwerk, "
          "Prozessen, ihrem Verlauf der letzten 15 Minuten und ihren Warnungen."),
         ("Sort by what you look for; select a run or a project for its history.",
          "Sortieren Sie nach dem, was Sie suchen; wählen Sie einen Lauf oder ein Projekt für dessen Verlauf."),
         "sandbox-ai top", "page-monitor"),
    _tip("monitor.history", ("History", "Verlauf"),
         ("CPUs and memory of the run or project selected (nothing selected: the host's CPU and free memory) over "
          "the window chosen: from every sample for an hour, minutes for a week, hours for 30 days.",
          "CPUs und Speicher des gewählten Laufs oder Projekts (nichts gewählt: CPU und freier Speicher des Hosts) "
          "über den gewählten Zeitraum: aus jeder Messung für eine Stunde, Minuten für eine Woche, Stunden für "
          "30 Tage."),
         None, "sandbox-ai stats usage --since 24h", "page-monitor"),
    _tip("monitor.gauges", ("Limits used now", "Auslastung der Limits jetzt"),
         ("How much of its limits the chosen run uses now - CPUs of --cpus, memory of --memory, processes of --pids - "
          "(nothing chosen: the host's CPU busy, memory used and swap), in the warnings' colours: amber from 90 %, "
          "red above 92 % of the memory limit (the sandbox is slowed down there) or with the CPU limit holding it "
          "back half the time.",
          "Wie viel der gewählte Lauf jetzt von seinen Grenzen nutzt - CPUs von --cpus, Speicher von --memory, "
          "Prozesse von --pids - (nichts gewählt: CPU belegt, Speicher belegt und Auslagerung des Hosts), in den "
          "Farben der Warnungen: gelb ab 90 %, rot über 92 % der Speichergrenze (dort wird die Sandbox verlangsamt) "
          "oder wenn die CPU-Grenze sie die Hälfte der Zeit bremst."),
         None, "sandbox-ai top --json", "page-monitor"),
    _tip("monitor.charts", ("Charts", "Diagramme"),
         ("CPU, memory (with the 92 % slow-down and the limit), disk IO, network and processes of the run or "
          "project chosen (nothing chosen: the host), over 15 minutes to 30 days; All runs stacks every run's CPUs "
          "and memory. A line breaks where samples are missing.",
          "CPU, Speicher (mit der Verlangsamung ab 92 % und der Grenze), Platten-IO, Netzwerk und Prozesse des "
          "gewählten Laufs oder Projekts (nichts gewählt: des Hosts), über 15 Minuten bis 30 Tage; Alle Läufe "
          "stapelt CPUs und Speicher aller Läufe. Eine Linie bricht ab, wo Messungen fehlen."),
         ("Point at a chart for the exact values at that time; choose the window under History.",
          "Zeigen Sie auf ein Diagramm für die genauen Werte zu dieser Zeit; den Zeitraum wählen Sie unter Verlauf."),
         "sandbox-ai stats usage --since 1h --json --series", "page-monitor"),
    _tip("monitor.warnings", ("Warnings and what helps", "Warnungen und was hilft"),
         ("Memory near the limit, an out-of-memory kill, the CPU limit holding a run back, a run waiting for its "
          "disk, an idle run holding memory, processes near the limit, the host low on memory or swapping - each "
          "with what helps.",
          "Speicher nahe der Grenze, ein Abbruch wegen Speichermangels, die CPU-Grenze bremst einen Lauf, ein Lauf "
          "wartet auf seine Platte, ein untätiger Lauf belegt Speicher, Prozesse nahe der Grenze, der Host hat "
          "wenig freien Speicher oder lagert aus - jeweils mit dem, was hilft."),
         ("Do what it suggests… raises the limit (sandbox-ai limits) or stops the run, after asking.",
          "Vorschlag ausführen… hebt die Grenze an (sandbox-ai limits) oder stoppt den Lauf, nach einer Rückfrage."),
         "sandbox-ai limits RUN --memory 12g", "page-monitor"),
    _tip("monitor.usage", ("Usage limits", "Nutzungslimits"),
         ('How much of its allowance each plan login (Claude, Codex on a ChatGPT login) and API key (OpenAI, Anthropic, OpenRouter, Melious and other LLM servers) has left - a bar per window: 5 hours, weekly, daily, monthly - with when it resets and how old the reading is. The bar shows what is left and is green, orange at 30 % left or less and red at 5 % or less; Settings > Usage limits can show the share used instead. Per-minute buckets are only a line below: they refill as they are used.',
          'Wie viel seines Kontingents jeder Plan-Login (Claude, Codex mit ChatGPT-Anmeldung) und jeder API-Schlüssel (OpenAI, Anthropic, OpenRouter, Melious und andere LLM-Server) noch übrig hat - ein Balken je Zeitfenster: 5 Stunden, wöchentlich, täglich, monatlich - mit dem Zeitpunkt des Zurücksetzens und dem Alter der Messung. Der Balken zeigt, was übrig ist, und ist grün, orange bei 30 % übrig oder weniger und rot bei 5 % oder weniger; unter Einstellungen > Nutzungslimits lässt sich stattdessen der verbrauchte Anteil zeigen. Pro-Minute-Eimer stehen nur als Zeile darunter: Sie füllen sich beim Verbrauch wieder auf.'),
         ("The readings come from the connection proxy (the answers' headers: passive, on by default) and from the polls you allowed in Settings > Usage limits; an account shows nothing until it was used once. Poll now asks the providers you allowed right away (sandbox-ai llm limits --poll); it stays disabled, with the reason in its tooltip, while nothing is allowed. The same bars are in the header (the most used window), in `sandbox-ai llm limits` and on the Monitor page of the web interface.",
          'Die Messwerte kommen vom Verbindungs-Proxy (aus den Headern der Antworten: passiv, standardmäßig an) und aus den Abfragen, die Sie unter Einstellungen > Nutzungslimits erlaubt haben; ein Konto zeigt nichts, bis es einmal benutzt wurde. Jetzt abfragen fragt die erlaubten Anbieter sofort ab (sandbox-ai llm limits --poll); es bleibt gesperrt, mit dem Grund im Tooltip, solange nichts erlaubt ist. Dieselben Balken stehen in der Kopfzeile (das am stärksten genutzte Fenster), in `sandbox-ai llm limits` und auf der Seite Monitor der Weboberfläche.'),
         "sandbox-ai llm limits", "page-monitor"),
    # Files
    _tip("files.roots", ("Whose files", "Wessen Dateien"),
         ("The HOME and workspaces of a sandbox, a project folder, this machine, or one of sandbox-ai's hosts.",
          "HOME und Arbeitsordner einer Sandbox, ein Projektordner, dieser Rechner oder einer der Hosts von "
          "sandbox-ai."),
         ("Choose one to browse it without opening a shell in the sandbox; a host is connected over SSH and shown "
          "from its HOME. The right pane has the same choice: copy between this machine and a host, or between two "
          "hosts.",
          "Wählen Sie eines, um es zu durchsuchen, ohne eine Shell in der Sandbox zu öffnen; ein Host wird über SSH "
          "verbunden und ab seinem HOME gezeigt. Der rechte Bereich hat dieselbe Wahl: Kopieren zwischen diesem "
          "Rechner und einem Host oder zwischen zwei Hosts."),
         "", "page-files"),
    _tip("files.table", ("Files", "Dateien"),
         ("The left pane: the files of the chosen sandbox folder; the right pane: this machine - or, in either, a "
          "host chosen above it. Links are shown with where they point but never followed.",
          "Der linke Bereich: die Dateien des gewählten Sandbox-Ordners; der rechte Bereich: dieser Rechner - oder, "
          "in beiden, ein darüber gewählter Host. Links werden mit ihrem Ziel gezeigt, aber nie verfolgt."),
         ("Copy (F5) or Move (F6) what is selected in one pane into the other pane's folder: no mount is needed. Tab "
          "switches panes. Drag items into the other pane or onto a folder (Shift: move); a double click opens a file "
          "in the editor (text or hex); a right click shows Copy, Cut, Paste, Rename…, Properties… and more.",
          "Kopieren (F5) oder Verschieben (F6) bringt das in einem Bereich Gewählte in den Ordner des anderen "
          "Bereichs: Es braucht keine Einbindung. Tab wechselt den Bereich. Ziehen Sie Einträge in den anderen "
          "Bereich oder auf einen Ordner (Umschalt: verschieben); ein Doppelklick öffnet eine Datei im Editor (Text "
          "oder Hex); ein Rechtsklick zeigt Kopieren, Ausschneiden, Einfügen, Umbenennen…, Eigenschaften… und mehr."),
         "", "page-files"),
    _tip("files.replace", ("Replace existing files", "Vorhandene Dateien ersetzen"),
         ("Allows a copy to overwrite a file of the same name; off, nothing is ever replaced.",
          "Erlaubt einer Kopie, eine gleichnamige Datei zu überschreiben; aus, wird nie etwas ersetzt."),
         None, "", "page-files"),
    # Kits & plugins
    _tip("kits.table", ("Kits", "Kits"),
         ("Skills, agents, commands, prompts, memory templates, hooks and plugins, bundled in kits: yours and "
          "sandbox-ai's built-in ones.",
          "Skills, Agenten, Befehle, Prompts, Gedächtnis-Vorlagen, Hooks und Plugins, gebündelt in Kits: Ihre und die "
          "eingebauten von sandbox-ai."),
         ("Select one to see what it brings; a project uses it with --kit.",
          "Wählen Sie eines, um zu sehen, was es mitbringt; ein Projekt nutzt es mit --kit."),
         "sandbox-ai kits list", "kits"),
    _tip("kits.use", ("Use in the current project", "Im aktuellen Projekt nutzen"),
         ("Adds the kit to the kits part of the project's board and applies it.",
          "Fügt das Kit dem Kits-Teil des Boards des Projekts hinzu und übernimmt es."),
         ("You see the new .sandbox-ai.json before it is written and trusted.",
          "Sie sehen die neue .sandbox-ai.json, bevor sie geschrieben und ihr vertraut wird."),
         "--kit NAME", "kits"),
    _tip("kits.hooks", ("Approve hooks", "Hooks freigeben"),
         ("A hook runs code at the agent's events. None runs before you approved its exact text.",
          "Ein Hook führt Code bei Ereignissen des Agenten aus. Keiner läuft, bevor Sie seinen genauen Text "
          "freigegeben haben."),
         ("A changed hook needs approval again.", "Ein geänderter Hook braucht erneut eine Freigabe."),
         "sandbox-ai kits trust-hooks", "kits"),
    _tip("kits.add", ("Add to the kit", "Zum Kit hinzufügen"),
         ("A skill (a SKILL.md the agent reads when its description fits the task), a plugin, a marketplace or a hook "
          "into a kit of yours. A plugin added here is only declared: Install the kits' plugins downloads it.",
          "Ein Skill (eine SKILL.md, die der Agent liest, wenn ihre Beschreibung zur Aufgabe passt), ein Plugin, ein "
          "Marktplatz oder ein Hook in eines Ihrer Kits. Ein hier hinzugefügtes Plugin ist nur angegeben: Plugins der "
          "Kits installieren lädt es."),
         None, "sandbox-ai kits add-skill, new-skill, add-plugin", "kits"),
    # MCP servers
    _tip("mcp.servers", ("Your MCP servers", "Ihre MCP-Server"),
         ("The servers you defined, each in a sandbox or container of its own with only the network and folders "
          "its definition names.",
          "Die Server, die Sie definiert haben, jeder in einer eigenen Sandbox oder einem eigenen Container, nur "
          "mit dem Netzwerk und den Ordnern, die seine Definition nennt."),
         ("A start names a server with --mcp, or connect an MCP part to the agent on the board.",
          "Ein Start nennt einen Server mit --mcp, oder verbinden Sie ein MCP-Teil auf dem Board mit dem Agenten."),
         "sandbox-ai mcp list, --mcp NAME", "mcp"),
    _tip("mcp.catalog", ("Catalogs", "Kataloge"),
         ("Audited servers, pinned by digest, ready to add.", "Geprüfte Server, per Digest festgelegt, bereit zum "
          "Hinzufügen."),
         ("Adding one defines it under a name; nothing runs until a start names it.",
          "Hinzufügen definiert ihn unter einem Namen; nichts läuft, bis ein Start ihn nennt."),
         "sandbox-ai mcp catalog | add", "mcp"),
    # LLM servers
    _tip("llm.host", ("Whose servers", "Wessen Server"),
         ("This machine or a host of sandbox-ai hosts: the list, Add…, Check, Models and Remove… act there (on a host "
          "over SSH).",
          "Dieser Rechner oder ein Host von sandbox-ai hosts: Liste, Hinzufügen…, Prüfen, Modelle und Entfernen… "
          "wirken dort (auf einem Host über SSH)."),
         None, "sandbox-ai hosts run HOST -- llm list", "page-llm"),
    _tip("llm.servers", ("Your LLM servers", "Ihre LLM-Server"),
         ("The LLM servers registered by name (Ollama, LM Studio, llama.cpp, vLLM or another OpenAI-compatible "
          "server), local or reached over a VPN, with kind, URL, model, key and the agents they suit.",
          "Die unter einem Namen eingetragenen LLM-Server (Ollama, LM Studio, llama.cpp, vLLM oder ein anderer "
          "OpenAI-kompatibler Server), lokal oder über ein VPN erreicht, mit Art, URL, Modell, Schlüssel und den "
          "Agenten, zu denen sie passen."),
         ("A start uses one with --llm NAME[:MODEL]: only its address and port are opened, and the agent sees a "
          "placeholder instead of the key.",
          "Ein Start nutzt einen mit --llm NAME[:MODELL]: Nur seine Adresse und sein Port werden geöffnet, und der "
          "Agent sieht einen Platzhalter statt des Schlüssels."),
         "sandbox-ai llm list, --llm NAME", "llm"),
    _tip("llm.add", ("Add a server", "Einen Server hinzufügen"),
         ("Registers a server under a name: its kind, URL, an optional default model, VPN profile and key.",
          "Trägt einen Server unter einem Namen ein: seine Art, URL und optional ein Standardmodell, ein "
          "VPN-Profil und einen Schlüssel."),
         ("A key typed here is kept as a secret of sandbox-ai, never on a command line; on a host, name a secret "
          "kept there already.",
          "Ein hier eingegebener Schlüssel wird als Geheimnis von sandbox-ai aufbewahrt, nie auf einer "
          "Befehlszeile; auf einem Host nennen Sie ein dort schon aufbewahrtes Geheimnis."),
         "sandbox-ai llm add NAME --kind KIND --url URL", "page-llm"),
    _tip("llm.check", ("Check and models", "Prüfen und Modelle"),
         ("Check tests reachability, TLS, the key, the model and the API the chosen agent needs; Models lists "
          "what the server offers now.",
          "Prüfen testet Erreichbarkeit, TLS, den Schlüssel, das Modell und die API, die der gewählte Agent "
          "braucht; Modelle listet, was der Server gerade anbietet."),
         ("Nothing is changed; Remove… forgets a server after asking (its secret stays).",
          "Nichts wird geändert; Entfernen… vergisst einen Server nach Rückfrage (sein Geheimnis bleibt)."),
         "sandbox-ai llm check NAME --agent AGENT, sandbox-ai llm models NAME", "llm"),
    # Images
    _tip("images.images", ("Images and variants", "Images und Varianten"),
         ("Each agent's image and your variants: built or not, when, how big, and whether the extension changed "
          "since.",
          "Das Image jedes Agenten und Ihre Varianten: gebaut oder nicht, wann, wie groß und ob sich die "
          "Erweiterung seitdem geändert hat."),
         None, "sandbox-ai images", "page-images"),
    _tip("images.build", ("Build", "Bauen"),
         ("Builds the base image, then the extension layer, in a terminal.",
          "Baut das Basis-Image, dann die Erweiterungsschicht, in einem Terminal."),
         ("Needed once per agent and again after an update or a change of the extension.",
          "Nötig einmal pro Agent und wieder nach einem Update oder einer Änderung der Erweiterung."),
         "sandbox-ai build AGENT", "page-images"),
    _tip("images.variant", ("New variant", "Neue Variante"),
         ("A copy of an agent's image with an extension of its own (more packages, a media recipe).",
          "Eine Kopie des Images eines Agenten mit eigener Erweiterung (mehr Pakete, ein Media-Rezept)."),
         None, "--image-variant NAME", "page-images"),
    _tip("images.editor", ("Extension", "Erweiterung"),
         ("Debian packages, npm packages, Python tools, files and a Containerfile fragment, checked as you type; "
          "the final Containerfile is shown too.",
          "Debian-Pakete, npm-Pakete, Python-Werkzeuge, Dateien und ein Containerfile-Fragment, beim Tippen "
          "geprüft; das fertige Containerfile wird auch gezeigt."),
         ("Saving changes the extension; the image changes only when you build again.",
          "Speichern ändert die Erweiterung; das Image ändert sich erst, wenn Sie neu bauen."),
         "", "page-images"),
    # Credentials
    _tip("credentials.overview", ("Everything configured", "Alles Eingerichtete"),
         ("Agent logins, secrets, Git and publish logins, identities and VPN profiles in one list, each with its "
          "state; what needs attention is marked.",
          "Anmeldungen der Agenten, Geheimnisse, Git- und Veröffentlichungs-Logins, Identitäten und VPN-Profile in einer "
          "Liste, jedes mit seinem Zustand; was Aufmerksamkeit braucht, ist markiert."),
         ("A click on a row opens its tab, where it can be changed. No value of a secret is ever shown.",
          "Ein Klick auf eine Zeile öffnet ihren Tab, wo es sich ändern lässt. Kein Wert eines Geheimnisses wird "
          "je gezeigt."),
         "sandbox-ai secrets | git-logins | publish-logins | identities | vpn", "secrets"),
    _tip("credentials.logins", ("Agent logins", "Logins der Agenten"),
         ("Each agent's login, kept on this computer outside every sandbox.",
          "Die Anmeldung jedes Agenten, auf diesem Rechner außerhalb jeder Sandbox aufbewahrt."),
         ("A sandbox gets a copy when it starts; log in once here.",
          "Eine Sandbox bekommt beim Start eine Kopie; melden Sie sich hier einmal an."),
         "sandbox-ai login AGENT", "secrets"),
    _tip("credentials.secrets", ("Secrets", "Geheimnisse"),
         ("API keys and tokens by name, in your keyring or in private files.",
          "API-Schlüssel und Tokens unter einem Namen, in Ihrem Schlüsselbund oder in privaten Dateien."),
         ("A start only names them (--secret-env NAME); with the token proxy they never enter the sandbox.",
          "Ein Start nennt sie nur (--secret-env NAME); mit dem Token-Proxy kommen sie nie in die Sandbox."),
         "sandbox-ai secrets", "secrets"),
    _tip("credentials.vpn", ("VPN profiles", "VPN-Profile"),
         ("WireGuard, OpenVPN, Mullvad, Tailscale or Tor in front of a sandbox; keys stay with sandbox-ai secrets.",
          "WireGuard, OpenVPN, Mullvad, Tailscale oder Tor vor einer Sandbox; Schlüssel bleiben bei sandbox-ai "
          "secrets."),
         ("A start uses one with --vpn NAME, or connect a VPN part on the board.",
          "Ein Start nutzt eines mit --vpn NAME, oder verbinden Sie ein VPN-Teil auf dem Board."),
         "sandbox-ai vpn add | list, --vpn NAME", "vpn-tor"),
    # Teams
    _tip("team.host", ("Whose teams", "Wessen Teams"),
         ("This machine or a host of sandbox-ai hosts: the list, Start a team…, Post a task…, Stop… and Delete… act "
          "there (on a host over SSH).",
          "Dieser Rechner oder ein Host von sandbox-ai hosts: Liste, Team starten…, Aufgabe stellen…, Stoppen… und "
          "Löschen… wirken dort (auf einem Host über SSH)."),
         None, "sandbox-ai hosts run HOST -- team list", "page-team"),
    _tip("team.teams", ("The teams", "Die Teams"),
         ("Each team with its members and its shared workspace; every member is a session of its own "
          "(NAME-AGENT).",
          "Jedes Team mit seinen Mitgliedern und seinem gemeinsamen Arbeitsordner; jedes Mitglied ist eine eigene "
          "Sitzung (NAME-AGENT)."),
         None, "sandbox-ai team list", "teams"),
    _tip("team.board", ("The task board", "Das Aufgaben-Board"),
         ("The tasks between the members: who posted each, for whom, its state and what it asks. The task board is "
          "an MCP server of the team, in a sandbox without network.",
          "Die Aufgaben zwischen den Mitgliedern: wer sie gestellt hat, für wen, ihr Stand und was sie verlangt. "
          "Das Aufgaben-Board ist ein MCP-Server des Teams, in einer Sandbox ohne Netzwerk."),
         ("Post a task… puts one there from you.", "Aufgabe stellen… legt eine von Ihnen dort ab."),
         "sandbox-ai team show NAME, team post NAME AGENT TASK", "teams"),
    _tip("team.start", ("Start a team", "Ein Team starten"),
         ("Two or more agents on one workspace; the first leads. The members start in a terminal, one after the other.",
          "Zwei oder mehr Agenten auf einem Arbeitsordner; der erste leitet. Die Mitglieder starten in einem "
          "Terminal, einer nach dem anderen."),
         ("Talk to the lead afterwards: it hands the others their tasks.",
          "Sprechen Sie danach mit der Leitung: Sie verteilt die Aufgaben an die anderen."),
         "sandbox-ai team start NAME --agents claude,codex -w DIR", "page-team"),
    # Prompts
    _tip("prompts.list", ("The prompt library", "Die Prompt-Bibliothek"),
         ("The built-in templates (read-only) and your own prompts: instructions the agent is told for every turn, and "
          "tasks it starts with. Select one to see and edit it; the right-click menu has every button's command.",
          "Die eingebauten Vorlagen (schreibgeschützt) und Ihre eigenen Prompts: Anweisungen, die der Agent in jedem "
          "Zug bekommt, und Aufgaben, mit denen er startet. Wählen Sie einen, um ihn zu sehen und zu bearbeiten; das "
          "Kontextmenü hat den Befehl jeder Schaltfläche."),
         ("Duplicate a template to adapt it.", "Duplizieren Sie eine Vorlage, um sie anzupassen."),
         "sandbox-ai prompts list", "page-prompts"),
    _tip("prompts.save", ("Keep a prompt", "Einen Prompt speichern"),
         ("Name, kind, text: kept as a file of your user. Instructions are appended to the agent's built-in prompt beside "
          "sandbox-ai's own note, or replace it where the prompt says so and the agent has a way; the preview says what "
          "each agent gets.",
          "Name, Art, Text: als Datei Ihres Benutzers gespeichert. Anweisungen werden dem eingebauten Prompt des Agenten "
          "neben dem eigenen Hinweis von sandbox-ai angehängt oder ersetzen ihn, wo der Prompt es sagt und der Agent "
          "einen Weg hat; die Vorschau sagt, was jeder Agent bekommt."),
         ("Start with --instructions NAME or --prompt NAME.", "Starten Sie mit --instructions NAME oder --prompt NAME."),
         "sandbox-ai prompts save NAME --kind instructions --text TEXT", "page-prompts"),
    # System
    _tip("system.checks", ("Host check", "Host-Prüfung"),
         ("What sandbox-ai needs on this computer, checked by sandbox-ai doctor: Podman or Bubblewrap, images, "
          "network, keyring.",
          "Was sandbox-ai auf diesem Rechner braucht, geprüft von sandbox-ai doctor: Podman oder Bubblewrap, "
          "Images, Netzwerk, Schlüsselbund."),
         ("Each failed check comes with what fixes it.", "Jede fehlgeschlagene Prüfung kommt mit dem, was sie "
          "behebt."),
         "sandbox-ai doctor", "sandbox"),
    _tip("system.settings", ("Settings of the app", "Einstellungen der App"),
         ("Theme, language, the system tray and the terminal; All settings… has the rest.",
          "Farbschema, Sprache, Infobereich und Terminal; Alle Einstellungen… hat den Rest."),
         ("The theme applies at once, a new language at the next start.",
          "Das Farbschema gilt sofort, eine neue Sprache beim nächsten Start."),
         "", "app-settings"),
    _tip("system.update", ("Check for updates", "Auf Updates prüfen"),
         ("Looks for a newer sandbox-ai and app.", "Sucht nach einem neueren sandbox-ai und einer neueren App."),
         ("The old version stays until the new one works.", "Die alte Version bleibt, bis die neue funktioniert."),
         "sandbox-ai update", "releases-update"),
    _tip("system.policy", ("Administrator policy", "Richtlinie des Administrators"),
         ("/etc/sandbox-ai/policy.json: what the administrator forbids or requires for every start.",
          "/etc/sandbox-ai/policy.json: was der Administrator für jeden Start verbietet oder verlangt."),
         ("The app greys forbidden options out everywhere.", "Die App graut verbotene Optionen überall aus."),
         "", "policy"),
    # Hosts
    _tip("hosts.table", ("Hosts", "Hosts"),
         ("Other machines whose sandbox-ai this app manages over SSH, such as LXC containers: for each, whether it "
          "answered (or when it was last seen), its sandbox-ai version, the starts running and the questions "
          "waiting there.",
          "Andere Rechner, deren sandbox-ai diese App über SSH verwaltet, etwa LXC-Container: für jeden, ob er "
          "antwortete (oder wann er zuletzt gesehen wurde), seine sandbox-ai-Version, die dort laufenden Starts "
          "und die wartenden Fragen."),
         ("Add…, Edit… (whether its update uses sudo), Remove… and Test act on the list; Update sandbox-ai and Update "
          "all run each host's own signed update.",
          "Hinzufügen…, Bearbeiten… (ob sein Update sudo nutzt), Entfernen… und Testen wirken auf die Liste; "
          "sandbox-ai aktualisieren und Alle aktualisieren führen das eigene signierte Update jedes Hosts aus."),
         "sandbox-ai hosts list | add | set | remove | test | update", "hosts"),
    _tip("hosts.show", ("Its starts and questions", "Seine Starts und Fragen"),
         ("Show starts opens Sessions with only this host's starts, Show questions the Approvals page "
          "with only its questions.",
          "Starts zeigen öffnet Sitzungen nur mit den Starts dieses Hosts, Fragen zeigen öffnet die "
          "Seite Freigaben nur mit seinen Fragen."),
         ("Attach, pause, stop, allow and deny happen there, as for this computer.",
          "Verbinden, Pausieren, Stoppen, Erlauben und Ablehnen geschehen dort, wie für diesen Rechner."),
         "sandbox-ai hosts run HOST -- list", "page-hosts"),
    _tip("hosts.tabs", ("On the host", "Auf dem Host"),
         ("The chosen host's doctor, its updates, and its defaults for every start there: security mode, "
          "canaries, how long kept starts stay, the agents' telemetry.",
          "Der doctor des gewählten Hosts, seine Updates und seine Standards für jeden Start dort: "
          "Sicherheitsmodus, Canaries, wie lange aufbewahrte Starts bleiben, die Telemetrie der Agenten."),
         ("Save defaults… writes them there; a step down in security is asked first.",
          "Vorgaben speichern… schreibt sie dort; ein Schritt zu weniger Sicherheit wird vorher erfragt."),
         "sandbox-ai defaults set | unset", "page-hosts"),
    # Help
    _tip("help.search", ("Search the help", "Hilfe durchsuchen"),
         ("Finds sections whose title or text contains every word you type, in any language of the help.",
          "Findet Abschnitte, deren Titel oder Text jedes eingegebene Wort enthält, in jeder Sprache der Hilfe."),
         None, "", "page-help"),
    _tip("help.language", ("Language of the help", "Sprache der Hilfe"),
         ("Shows the help in the app's language, or in another one.",
          "Zeigt die Hilfe in der Sprache der App oder in einer anderen."),
         None, "", "page-help"),
    _tip("help.tours", ("Tours", "Touren"),
         ("Guided walks through whole tasks across pages, and a tour of each page.",
          "Geführte Wege durch ganze Aufgaben über mehrere Seiten und eine Tour jeder Seite."),
         ("A tour outlines each control it talks about and ticks a step off when you have done it.",
          "Eine Tour umrandet jedes Bedienelement, von dem sie spricht, und hakt einen Schritt ab, wenn Sie ihn "
          "erledigt haben."),
         "", "app-tours"),
    # Settings dialog: one per tab
    _tip("settings.appearance", ("Appearance", "Darstellung"),
         ("Theme, fonts and language, the guide for new board parts, the guided tour and the intro (which of the four "
          "plays).",
          "Farbschema, Schriften und Sprache, der Guide für neue Teile des Boards, die geführte Tour und das Intro "
          "(welches der vier spielt)."),
         ("Each field is saved when it changes; a new language applies at the next start. A font marked not installed "
          "is not downloaded: install it (the list says how) and start the app again.",
          "Jedes Feld wird gespeichert, wenn es sich ändert; eine neue Sprache gilt beim nächsten Start. Eine als nicht "
          "installiert markierte Schrift wird nicht heruntergeladen: Installieren Sie sie (die Liste sagt, wie) und "
          "starten Sie die App neu."),
         "", "app-settings"),
    _tip("settings.window", ("Window", "Fenster"),
         ("The system tray, start at login, where commands run, Chromium's sandbox for terminal tabs, "
          "notifications, tabs for new sessions, debug logging.",
          "Infobereich, Start bei der Anmeldung, wo Befehle laufen, Chromiums Sandbox für Terminal-Tabs, "
          "Benachrichtigungen, Tabs für neue Sitzungen, Debug-Protokoll."),
         None, "", "app-settings"),
    _tip("settings.polling", ("Polling", "Abfragen"),
         ("How often the app looks for new questions, running sandboxes and new connections.",
          "Wie oft die App nach neuen Fragen, laufenden Sandboxen und neuen Verbindungen sieht."),
         ("Keep the question interval short: an unanswered request fails after its timeout.",
          "Halten Sie das Frage-Intervall kurz: Eine Anfrage ohne Antwort scheitert nach ihrer Frist."),
         "", "approvals"),
    _tip("settings.sandbox-ai", ("sandbox-ai", "sandbox-ai"),
         ("Which sandbox-ai the app uses: the sandbox-ai command, $SANDBOX_AI_HOME or a checkout you choose.",
          "Welches sandbox-ai die App nutzt: den Befehl sandbox-ai, $SANDBOX_AI_HOME oder einen gewählten "
          "Checkout."),
         ("Applies at the next start; a folder a sandbox can write is refused.",
          "Gilt beim nächsten Start; ein Ordner, den eine Sandbox schreiben kann, wird abgelehnt."),
         "SANDBOX_AI_HOME", "releases-update"),
    _tip("settings.updates", ("Updates", "Updates"),
         ("How this sandbox-ai updates itself (sandbox-ai update mode): off, notify (the default: a check once a day, "
          "a newer signed release announced), download (also downloaded and checked) or auto (also installed in its "
          "window while nothing runs).",
          "Wie sich dieses sandbox-ai selbst aktualisiert (sandbox-ai update mode): off, notify (die Voreinstellung: "
          "einmal am Tag eine Prüfung, ein neueres signiertes Release wird gemeldet), download (auch geladen und "
          "geprüft) oder auto (auch installiert, in seinem Zeitfenster, solange nichts läuft)."),
         ("Check now, Install now… and Roll back… are asked first and name what runs; afterwards Restart the app "
          "starts the new version - the app never restarts by itself. Below: what runs here and has an update (MCP "
          "servers, toolchains, images; sandbox-ai outdated) with its own modes for MCP servers and toolchains.",
          "Jetzt prüfen, Jetzt installieren… und Zurückrollen… fragen erst und nennen, was läuft; danach startet "
          "App neu starten die neue Version - die App startet nie von selbst neu. Darunter: was hier läuft und ein "
          "Update hat (MCP-Server, Toolchains, Images; sandbox-ai outdated) mit eigenen Modi für MCP-Server und "
          "Toolchains."),
         "sandbox-ai update mode", "releases-update"),
    _tip("settings.new-projects", ("New projects", "Neue Projekte"),
         ("The agent, backend and preset a new board starts with, and the board's grid.",
          "Agent, Backend und Vorlage, mit denen ein neues Board beginnt, und das Raster des Boards."),
         None, "", "page-board"),
    _tip("settings.notifications", ("Notifications", "Benachrichtigungen"),
         ("Questions and alarms to your phone while you are away: ntfy, Telegram, WhatsApp or a webhook, per host. "
          "Each channel has its events, when it sends (away or always), how much a message says, quiet hours and a "
          "rate limit.",
          "Fragen und Alarme aufs Telefon, wenn Sie nicht da sind: ntfy, Telegram, WhatsApp oder ein Webhook, je "
          "Host. Jeder Kanal hat seine Ereignisse, wann er sendet (away oder always), wie viel eine Nachricht sagt, "
          "Ruhezeiten und eine Höchstrate."),
         ("Sent by the host, never from inside a sandbox; tokens only as the names of that host's secrets. WhatsApp "
          "needs an approved message template to start a conversation.",
          "Gesendet vom Host, nie aus einer Sandbox heraus; Tokens nur als Namen von Geheimnissen dieses Hosts. "
          "WhatsApp braucht eine genehmigte Nachrichtenvorlage, um ein Gespräch zu beginnen."),
         "sandbox-ai notify add|list|remove|test|link", "phone-notifications"),
    _tip("settings.privacy", ("Privacy", "Datenschutz"),
         ("sandbox-ai's own defaults for every start: the agents' telemetry and the privacy check of pushes.",
          "Die eigenen Standards von sandbox-ai für jeden Start: Telemetrie der Agenten und die "
          "Datenschutzprüfung von Pushes."),
         ("They apply to starts from the app and from the command line.",
          "Sie gelten für Starts aus der App und von der Befehlszeile."),
         "--telemetry, --privacy-check", "privacy-check"),
    _tip("settings.storage", ("Storage", "Speicher"),
         ("The storage check of this machine: how often the app runs it, when it says what could be freed, and its "
          "automatic rules - each off unless set.",
          "Die Speicher-Prüfung dieses Rechners: wie oft die App sie ausführt, wann sie sagt, was frei werden "
          "könnte, und ihre automatischen Regeln - jede aus, solange nicht gesetzt."),
         ("sandbox-ai's own defaults: the command line's gc --check and gc read them too. A rule never touches a "
          "start that runs (compacting transcripts excepted: safe while it runs); each action is logged and said in "
          "the next notice.",
          "Die eigenen Standards von sandbox-ai: gc --check und gc auf der Befehlszeile lesen sie auch. Eine Regel "
          "berührt nie einen laufenden Start (außer dem Komprimieren der Transkripte: sicher, während er läuft); jede "
          "Aktion wird protokolliert und im nächsten Hinweis gesagt."),
         "sandbox-ai gc --check, sandbox-ai defaults set storage_...", "storage-check"),
    _tip("settings.usage-limits", ("Usage limits", "Nutzungslimits"),
         ('What the accounts and keys the agents use have left, and when you are told: read out of the answers, asked of providers you allow.',
          'Was die Konten und Schlüssel der Agenten übrig haben und wann Sie benachrichtigt werden: aus den Antworten gelesen, bei Anbietern erfragt, die Sie erlauben.'),
         ('Nothing is asked of a provider unless you switch it on below; keys and logins never enter a sandbox.',
          'Bei einem Anbieter wird nichts erfragt, solange Sie es unten nicht einschalten; Schlüssel und Anmeldungen gelangen nie in eine Sandbox.'),
         "sandbox-ai llm limits, sandbox-ai defaults set usage_limits", "proxy"),
    _tip("settings.policy", ("Administrator policy", "Richtlinie des Administrators"),
         ("The policy file as it is, whether it stops every start, and what it forbids. Read-only.",
          "Die Richtliniendatei, wie sie ist, ob sie jeden Start stoppt und was sie verbietet. Nur lesbar."),
         None, "/etc/sandbox-ai/policy.json", "policy"),
    # The preset gallery
    _tip("gallery.cards", ("Presets", "Vorlagen"),
         ("Ready boards by category - the app's own, sandbox-ai's and yours (My presets) - each with a picture of "
          "its parts, its security score and what is left to fill in.",
          "Fertige Boards nach Kategorie - die der App, die von sandbox-ai und Ihre (Meine Vorlagen) - jede mit "
          "einem Bild ihrer Teile, ihrer Sicherheitspunktzahl und dem, was noch auszufüllen ist."),
         ("One list over all hosts: each card says where the preset comes from; Host narrows it to one. Any preset "
          "starts on the board's host: one from another host is taken along with its ruleset (secrets come from "
          "the board's host). Select one to see it on the left; Create (or Enter, or a double-click) makes it the "
          "board.",
          "Eine Liste über alle Hosts: Jede Karte sagt, woher die Vorlage kommt; Host zeigt nur einen. Jede Vorlage "
          "startet auf dem Host des Boards: Eine von einem anderen Host wird mit ihrem Regelwerk mitgenommen "
          "(Geheimnisse kommen vom Host des Boards). Wählen Sie eine, um sie links zu sehen; Anlegen (oder Enter, "
          "oder ein Doppelklick) macht sie zum Board."),
         "sandbox-ai presets list --all-hosts, sandbox-ai presets categories", "app-presets-gallery"),
    _tip("gallery.mine", ("Your own presets", "Ihre eigenen Vorlagen"),
         ("Save as preset… (on the Board, its context menu, the File menu, or here) keeps the board under a name "
          "with a description, a category and notes. By default its folders and the values filled in are kept: "
          "each folder (workspaces, mounts, an MCP server's folder) is offered with its path of now at the next use, "
          "and a note names what belongs to this computer. Secrets never: a board with one is not saved. Import… "
          "adds one from a JSON file, Export… writes the selected one, Rename… changes its name and texts, Delete "
          "removes one of yours.",
          "Als Vorlage speichern… (auf dem Board, in seinem Kontextmenü, im Menü Datei oder hier) behält das Board "
          "unter einem Namen mit Beschreibung, Kategorie und Hinweisen. Standardmäßig bleiben seine Ordner und die "
          "ausgefüllten Werte: Jeder Ordner (Arbeitsordner, Einbindungen, der Ordner eines MCP-Servers) wird bei der "
          "nächsten Verwendung mit seinem jetzigen Pfad angeboten, und ein Hinweis nennt, was zu diesem Rechner "
          "gehört. Geheimnisse nie: Ein Board mit einem wird nicht gespeichert. Importieren… fügt eine aus einer "
          "JSON-Datei hinzu, Exportieren… schreibt die gewählte, Umbenennen… ändert Name und Texte, Löschen entfernt "
          "eine Ihrer eigenen."),
         ("To change one: create a board from it, change the board, then Save as preset…: it offers to replace the "
          "preset the board came from (after asking).",
          "Zum Ändern: Legen Sie daraus ein Board an, ändern Sie das Board, dann Als Vorlage speichern…: Es bietet "
          "an, die Vorlage zu ersetzen, aus der das Board stammt (nach Rückfrage)."),
         "~/.config/sandbox-ai/app/presets.json", "app-presets-gallery"),
)


def _build():
    found = {}
    found.update(_page_tips())
    found.update(_kind_tips())
    for item in AREA_TIPS:
        assert item.id not in found, item.id
        found[item.id] = item
    return found


TIPS = _build()

# Where the window puts the (?)s of each page: (the page's attribute, tip id, how). "after": a button next to the
# control in its row; "corner": in the top right corner of the area; "group": in the title row of the group box
# around it. The board's palette, inspector and nodes, the settings' tabs, the gallery and the Help page place
# their own.
PLACES = {
    "launch": (("host_choice", "launch.host", "after"), ("agent", "launch.agent", "after"),
               ("model_choice", "launch.model", "after"), ("profile", "launch.profile", "after"),
               ("form", "launch.form", "corner"), ("preview", "launch.preview", "corner"),
               ("dry_button", "launch.dry", "after"), ("session", "launch.session", "after")),
    "board": (("view", "board.canvas", "corner"), ("findings", "board.findings", "corner"),
              ("preview", "board.command", "corner"), ("dry_button", "board.dry", "after"),
              ("apply_button", "board.apply", "after"), ("gallery_button", "board.presets", "after"),
              ("change_folder_button", "board.folder", "after"),
              ("arrange_button", "board.tools", "after")),
    "sandboxes": (("table", "sandboxes.table", "corner"), ("only_project", "sandboxes.only_project", "after"),
                  ("show_ended", "sandboxes.ended", "after"), ("host_filter", "sandboxes.hosts", "after"),
                  ("clean_button", "sandboxes.manage", "after"), ("optimize_button", "sandboxes.storage", "after"),
                  ("stop_button", "sandboxes.stop", "after"), ("run_label", "sandboxes.live", "after"),
                  ("bridges_box", "sandboxes.bridges", "group")),
    "approvals": (("open", "approvals.open", "group"), ("host_filter", "approvals.hosts", "after"),
                  ("allow_run_button", "approvals.scope", "after"),
                  ("always", "approvals.always", "group")),
    "terminals": (("tabs", "terminals.tabs", "corner"),),
    "connections": (("directory", "connections.directory", "after"), ("filter", "connections.filter", "after"),
                    ("table", "connections.table", "corner"), ("detail", "connections.detail", "corner")),
    "activity": (("source", "activity.source", "after"), ("kinds_button", "activity.kinds", "after"),
                 ("table", "activity.table", "corner"), ("detail", "activity.detail", "corner")),
    "traffic": (("source", "traffic.source", "after"), ("search", "traffic.search", "after"),
                ("table", "traffic.table", "corner"), ("new_only", "traffic.new", "after"),
                ("tabs", "traffic.detail", "corner")),
    "statistics": (("directory", "statistics.directory", "after"),),
    "monitor": (("tree", "monitor.tree", "corner"), ("chart", "monitor.history", "corner"),
                ("gauges_row", "monitor.gauges", "corner"), ("chart_tabs", "monitor.charts", "corner"),
                ("usage", "monitor.usage", "corner"), ("warnings", "monitor.warnings", "corner")),
    "files": (("roots", "files.roots", "after"), ("table", "files.table", "corner"),
              ("replace", "files.replace", "after")),
    "kits": (("table", "kits.table", "group"), ("use_button", "kits.use", "after"),
             ("trust_button", "kits.hooks", "after"), ("add_menu_button", "kits.add", "after")),
    "mcp": (("servers", "mcp.servers", "group"), ("catalog", "mcp.catalog", "group")),
    "llm": (("host_box", "llm.host", "after"), ("servers", "llm.servers", "corner"),
            ("add_button", "llm.add", "after"), ("check_button", "llm.check", "after")),
    "images": (("images", "images.images", "group"), ("build_button", "images.build", "after"),
               ("new_button", "images.variant", "after"), ("editor_tabs", "images.editor", "corner")),
    "credentials": (("overview", "credentials.overview", "group"), ("logins", "credentials.logins", "group"),
                    ("secrets", "credentials.secrets", "group"), ("vpn", "credentials.vpn", "group")),
    "team": (("hosts", "team.host", "after"), ("table", "team.teams", "corner"),
             ("board", "team.board", "corner"), ("start_button", "team.start", "after")),
    "prompts": (("list", "prompts.list", "corner"), ("save_button", "prompts.save", "after")),
    "system": (("checks", "system.checks", "group"), ("theme", "system.settings", "group"),
               ("update_button", "system.update", "after"), ("policy_text", "system.policy", "group")),
    "hosts": (("table", "hosts.table", "corner"), ("starts_button", "hosts.show", "after"),
              ("tabs", "hosts.tabs", "corner")),
    "help": (),  # the Help page places its own
}
SETTINGS_TABS = ("settings.appearance", "settings.window", "settings.notifications", "settings.polling",
                 "settings.sandbox-ai", "settings.updates",
                 "settings.new-projects", "settings.privacy", "settings.storage", "settings.usage-limits",
                 "settings.policy")


def tip(ident):
    """The Tip of IDENT (KeyError for an unknown one: every (?) is checked by the tests)."""
    return TIPS[ident]


# -- short explanations on hover: they stay when the (?)s are switched off --
# Column titles and form labels with a short explanation, by their English words (the tr() key of the label): a
# table header or a form label showing these words, in either language, gets the explanation as its tooltip
# (help_view.explain_tree). Only words that mean the same in every table and form of the app are listed.

def _terms(*pairs):
    return {key: Text(en, de) for key, en, de in pairs}


TERMS = _terms(
    # Approvals
    ("Question", "What the sandbox asks to do.", "Was die Sandbox tun möchte."),
    ("Asked", "When the sandbox asked.", "Wann die Sandbox gefragt hat."),
    ("Time left / answer", "Open: how long the request still waits for your answer. Else what was answered, or "
     "why it was refused.", "Offen: wie lange die Anfrage noch auf Ihre Antwort wartet. Sonst, was geantwortet "
     "wurde oder warum es abgelehnt wurde."),
    ("Answer", "What was answered: allowed or blocked.", "Was geantwortet wurde: erlaubt oder blockiert."),
    ("Scope", "How long an answer holds: once, for this run, or always for the project.",
     "Wie lange eine Antwort gilt: einmal, für diesen Lauf oder immer für das Projekt."),
    ("Allowed", "What is allowed or blocked for good in this project: a host, an address, a tool.",
     "Was in diesem Projekt dauerhaft erlaubt oder blockiert ist: ein Host, eine Adresse, ein Werkzeug."),
    # Sandboxes, connections, files
    ("Backend", "What isolates the sandbox: Podman (a container) or Bubblewrap (namespaces, no service).",
     "Was die Sandbox abschottet: Podman (ein Container) oder Bubblewrap (Namespaces, ohne Dienst)."),
    ("Proxy", "Whether the connection proxy checks this start's network traffic.",
     "Ob der Verbindungs-Proxy den Netzverkehr dieses Starts prüft."),
    ("Method", "The HTTP method of the request (GET, POST …), or CONNECT for a tunnel.",
     "Die HTTP-Methode der Anfrage (GET, POST …) oder CONNECT für einen Tunnel."),
    ("Methods", "The HTTP methods allowed for this host and path.",
     "Die HTTP-Methoden, die für diesen Host und Pfad erlaubt sind."),
    ("Target", "Where the connection went: host and port, or the URL.",
     "Wohin die Verbindung ging: Host und Port oder die URL."),
    ("Bytes", "How much data went through.", "Wie viele Daten übertragen wurden."),
    ("Points to (not followed)", "Where a link points; the app shows it but never follows it.",
     "Wohin ein Link zeigt; die App zeigt es, folgt ihm aber nie."),
    ("Owner", "The user and group the file belongs to.", "Benutzer und Gruppe, denen die Datei gehört."),
    ("Workspace", "The project folder, mounted at /work.", "Der Projektordner, eingebunden unter /work."),
    # Kits
    ("Brings", "What the kit brings into the sandbox HOME: skills, agents, commands, hooks, plugins.",
     "Was das Kit ins Sandbox-HOME mitbringt: Skills, Agenten, Befehle, Hooks, Plugins."),
    ("This project", "Whether the current project uses this kit (--kit in its .sandbox-ai.json).",
     "Ob das aktuelle Projekt dieses Kit nutzt (--kit in seiner .sandbox-ai.json)."),
    ("Marketplace", "A plugin marketplace the agent knows: where its plugins come from.",
     "Ein Plugin-Marktplatz, den der Agent kennt: woher seine Plugins kommen."),
    ("This kit", "Whether the plugin is in the chosen kit.", "Ob das Plugin im gewählten Kit ist."),
    ("Marketplace source", "Where the marketplace comes from: a GitHub repository (owner/repo), a Git URL or a "
     "folder.", "Woher der Marktplatz kommt: ein GitHub-Repository (owner/repo), eine Git-URL oder ein Ordner."),
    # MCP servers
    ("Serves", "The starts of agents that this server is connected to.",
     "Die Agent-Starts, mit denen dieser Server verbunden ist."),
    ("Runs", "What the server runs: its image or its command.", "Was der Server ausführt: sein Image oder seinen Befehl."),
    ("Catalog", "The catalog the server comes from (mcp: sandbox-ai-mcp, hub: axross-mcp-hub).",
     "Der Katalog, aus dem der Server stammt (mcp: sandbox-ai-mcp, hub: axross-mcp-hub)."),
    ("Entry", "The catalog's name for the server; adding it defines it under a name of yours.",
     "Der Name des Servers im Katalog; Hinzufügen definiert ihn unter einem Namen Ihrer Wahl."),
    ("Network", "The network the server gets: none, or only the hosts it needs.",
     "Das Netz, das der Server bekommt: keines oder nur die Hosts, die er braucht."),
    ("Published", "When the catalog published this entry.", "Wann der Katalog diesen Eintrag veröffentlicht hat."),
    ("Signature", "Whether the entry's signature was checked against the catalog's key.",
     "Ob die Signatur des Eintrags gegen den Schlüssel des Katalogs geprüft wurde."),
    ("Name for --mcp", "The name a start uses for this server: --mcp NAME.",
     "Der Name, mit dem ein Start diesen Server nutzt: --mcp NAME."),
    ("Folders", "Folders of the host the server may read or write; nothing else of your files.",
     "Ordner des Hosts, die der Server lesen oder schreiben darf; sonst nichts von Ihren Dateien."),
    ("Variables", "Environment variables set for the server.", "Umgebungsvariablen, die für den Server gesetzt werden."),
    ("Variables from your environment", "Variables copied by name from your own environment.",
     "Variablen, die per Name aus Ihrer eigenen Umgebung übernommen werden."),
    ("Processes", "The most processes it may run at once.", "Wie viele Prozesse es höchstens gleichzeitig ausführen darf."),
    ("VPN", "The VPN profile it is reached through, if any.", "Das VPN-Profil, über das es erreicht wird, falls eines."),
    # LLM servers
    ("Agents", "The agents it is for.", "Die Agenten, für die es gedacht ist."),
    ("Default model", "The model a start uses when it names only the server (--llm NAME).",
     "Das Modell, das ein Start nutzt, wenn er nur den Server nennt (--llm NAME)."),
    ("Secret for the API key (optional)", "The name of a secret that holds the key; the key never enters a sandbox.",
     "Der Name eines Geheimnisses mit dem Schlüssel; der Schlüssel kommt nie in eine Sandbox."),
    ("Headers from secrets", "Further HTTP headers whose values come from secrets, such as an organization ID.",
     "Weitere HTTP-Header, deren Werte aus Geheimnissen kommen, etwa eine Organisations-ID."),
    ("CA certificate", "The certificate authority of a server with a TLS certificate of its own.",
     "Die Zertifizierungsstelle eines Servers mit eigenem TLS-Zertifikat."),
    ("Loaded", "Whether the server holds the model in memory now.", "Ob der Server das Modell gerade im Speicher hält."),
    ("Params", "The model's size in parameters (7B: seven billion).",
     "Die Größe des Modells in Parametern (7B: sieben Milliarden)."),
    ("Quant", "How coarsely the weights are stored: Q4 is smaller and faster, Q8 closer to the original.",
     "Wie grob die Gewichte gespeichert sind: Q4 ist kleiner und schneller, Q8 näher am Original."),
    ("Context", "How many tokens the model reads at once.", "Wie viele Tokens das Modell auf einmal liest."),
    # VPN profiles
    ("Provider", "The VPN service of the profile, if it uses one (Mullvad, Tailscale …).",
     "Der VPN-Dienst des Profils, falls es einen nutzt (Mullvad, Tailscale …)."),
    ("Resolvers", "The DNS servers the sandbox asks behind the VPN.",
     "Die DNS-Server, die die Sandbox hinter dem VPN fragt."),
    ("Check URLs", "Services that echo the address traffic leaves from: the start checks that it is the VPN's.",
     "Dienste, die die Adresse nennen, von der der Verkehr ausgeht: Der Start prüft, dass es die des VPN ist."),
    # Identities and credentials
    ("Commits as", "The name and e-mail address in the agent's commits.",
     "Der Name und die E-Mail-Adresse in den Commits des Agenten."),
    ("Git servers", "The Git servers this identity logs in to, through the connection proxy.",
     "Die Git-Server, bei denen sich diese Identität über den Verbindungs-Proxy anmeldet."),
    ("Publishes to", "The registries and forges it may publish to (--publish).",
     "Die Registries und Forges, in die sie veröffentlichen darf (--publish)."),
    ("Git server", "The Git host the login is for, such as github.com.",
     "Der Git-Host, für den die Anmeldung gilt, etwa github.com."),
    ("Secret", "The name of the secret (sandbox-ai secrets) that holds the key or token.",
     "Der Name des Geheimnisses (sandbox-ai secrets), das den Schlüssel oder Token enthält."),
    ("Kept in", "Where the secret is stored: your keyring or a private file.",
     "Wo das Geheimnis liegt: in Ihrem Schlüsselbund oder in einer privaten Datei."),
    ("Used by", "The starts, servers and logins that name this secret.",
     "Die Starts, Server und Anmeldungen, die dieses Geheimnis nennen."),
    ("Where / used by", "Where it is kept, and which starts or servers use it.",
     "Wo es aufbewahrt wird und welche Starts oder Server es nutzen."),
    # Hosts
    ("SSH", "The SSH address the app reaches the host at.", "Die SSH-Adresse, unter der die App den Host erreicht."),
    ("Reachable", "Whether the host answered the last time, or when it was last seen.",
     "Ob der Host zuletzt geantwortet hat, oder wann er zuletzt gesehen wurde."),
    ("Running", "How many starts run there now.", "Wie viele Starts dort gerade laufen."),
    ("Questions", "How many questions of its sandboxes wait for an answer.",
     "Wie viele Fragen seiner Sandboxen auf eine Antwort warten."),
    # Images
    ("Built", "Whether the image exists in Podman.", "Ob das Image in Podman vorhanden ist."),
    ("Extension", "Whether your extension (packages and files on top of the base image) changed since the build.",
     "Ob sich Ihre Erweiterung (Pakete und Dateien über dem Basis-Image) seit dem Bau geändert hat."),
    ("Agent version", "The version of the agent inside the image.", "Die Version des Agenten im Image."),
    ("Path in the image", "Where the file lands in the image.", "Wohin die Datei im Image kommt."),
    # Teams
    ("Members", "The agents of the team; the first one leads.", "Die Agenten des Teams; der erste leitet."),
    ("Role", "Lead or member: the lead hands the others tasks.",
     "Leitung oder Mitglied: Die Leitung gibt den anderen Aufgaben."),
    # Privacy check and canaries
    ("Severity", "How serious the finding is.", "Wie ernst der Fund ist."),
    ("Rule", "The privacy rule that matched.", "Die Datenschutzregel, die angeschlagen hat."),
    ("Canary", "The canary (a decoy file with a token) that was touched.",
     "Der Canary (eine Köderdatei mit Token), der angefasst wurde."),
    # Settings
    ("Preset folders", "Folders with presets of your own; the gallery shows them too.",
     "Ordner mit eigenen Vorlagen; die Galerie zeigt sie auch."),
    ("Trusted projects", "Projects whose .sandbox-ai.json you trusted; a changed file is asked about again.",
     "Projekte, deren .sandbox-ai.json Sie vertraut haben; nach einer Änderung wird wieder gefragt."),
)

# The settings of the Settings dialog, by their key (backend.SETTINGS).
SETTING_TIPS = _terms(
    ('usage_limits_passive', "On: the proxy reads what an account or key has left from the answers' headers and keeps the latest. Off: nothing is read.",
     'An: Der Proxy liest aus den Headern der Antworten, was ein Konto oder Schlüssel übrig hat, und behält das Neueste. Aus: nichts wird gelesen.'),
    ('usage_limits_used', 'On: the bars and lines say the share used. Off (the default): what is left. The colour follows what is left: orange at 30 %, red at 5 %.',
     'An: Balken und Zeilen zeigen den verbrauchten Anteil. Aus (Standard): was übrig ist. Die Farbe folgt dem Rest: orange ab 30 %, rot ab 5 %.'),
    ('usage_limits_warn', 'The share of a 5 hour, weekly or monthly window at which you are told (default 80 %). Reaching it and the reset are told too.',
     'Der Anteil eines 5-Stunden-, Wochen- oder Monatsfensters, bei dem Sie benachrichtigt werden (Standard 80 %). Erreichen und Zurücksetzen werden auch gemeldet.'),
    ('usage_limits_interval', 'Minutes between two active polls of a provider you allowed (default 10); a refusal or error waits longer, at most 30 minutes.',
     'Minuten zwischen zwei aktiven Abfragen eines erlaubten Anbieters (Standard 10); nach einer Ablehnung oder einem Fehler wird länger gewartet, höchstens 30 Minuten.'),
    ('usage_limits_poll', 'Ask this LLM server for its limits while a sandbox that uses it runs: from this machine, with its key, one request for all runs.',
     'Die Limits dieses LLM-Servers erfragen, solange eine Sandbox läuft, die ihn nutzt: von diesem Rechner, mit seinem Schlüssel, eine Anfrage für alle Läufe.'),
    ('usage_limits_subscription_claude', "Ask Anthropic for the plan's usage with sandbox-ai's own Claude login. The endpoint is undocumented and may change or limit you.",
     'Bei Anthropic die Nutzung des Plans mit der eigenen Claude-Anmeldung von sandbox-ai erfragen. Der Endpunkt ist nicht dokumentiert und kann sich ändern oder Sie begrenzen.'),
    ('usage_limits_subscription_codex', "Ask ChatGPT for the plan's usage with sandbox-ai's own Codex login. The endpoint is undocumented and may change or limit you.",
     'Bei ChatGPT die Nutzung des Plans mit der eigenen Codex-Anmeldung von sandbox-ai erfragen. Der Endpunkt ist nicht dokumentiert und kann sich ändern oder Sie begrenzen.'),
    ('usage_limits_admin_anthropic', "Ask for the month's spend of the organization with the secret ANTHROPIC_ADMIN_KEY, from this machine only.",
     'Die Monatsausgaben der Organisation mit dem Geheimnis ANTHROPIC_ADMIN_KEY erfragen, nur von diesem Rechner aus.'),
    ('usage_limits_admin_openai', "Ask for the month's spend of the organization with the secret OPENAI_ADMIN_KEY, from this machine only.",
     'Die Monatsausgaben der Organisation mit dem Geheimnis OPENAI_ADMIN_KEY erfragen, nur von diesem Rechner aus.'),
    ("theme", "The app's colours and shapes.", "Farben und Formen der App."),
    ("reading_font", "A font made for reading, for all text and the Help; terminals and code keep theirs.",
     "Eine zum Lesen gemachte Schrift für alle Texte und die Hilfe; Terminals und Code behalten ihre."),
    ("ui_font", "The font of the app's texts; empty: the theme's. Only fonts installed here are used, nothing is "
     "downloaded.", "Die Schrift der Texte der App; leer: die des Farbschemas. Nur hier installierte Schriften werden "
     "verwendet, nichts wird heruntergeladen."),
    ("mono_font", "The font of terminals, code and logs; empty: the theme's.",
     "Die Schrift von Terminals, Code und Protokollen; leer: die des Farbschemas."),
    ("language", "The language of the app; it applies at the next start.",
     "Die Sprache der App; sie gilt ab dem nächsten Start."),
    ("guide_nodes", "A new part of the board asks what matters for it, one question at a time.",
     "Ein neues Teil des Boards fragt nacheinander, worauf es ankommt."),
    ("guide_tour", "At the first start the app offers a tour of its pages.",
     "Beim ersten Start bietet die App eine Tour durch ihre Seiten an."),
    ("help_buttons", "Off hides every (?); these short explanations on hover, the Help page, the tours and F1 stay.",
     "Aus blendet jedes (?) aus; diese kurzen Erklärungen beim Zeigen, die Hilfe, die Touren und F1 bleiben."),
    ("explanations", "On: the pages show their info texts and hints. Off (the default): hidden; warnings, errors and "
     "status lines stay, the (?)s and tooltips explain.",
     "An: die Seiten zeigen ihre Infotexte und Hinweise. Aus (die Voreinstellung): ausgeblendet; Warnungen, Fehler und "
     "Statuszeilen bleiben, (?) und Tooltips erklären."),
    ("button_texts", "On: the icon buttons of Sessions show their texts too. Off (default): icons "
     "alone, the text on hover and in the right-click menu.",
     "An: die Symbol-Schaltflächen von Sitzungen zeigen auch ihre Texte. Aus (Standard): nur Symbole, "
     "der Text beim Zeigen und im Kontextmenü."),
    ("project_tab_pages", "The pages that show the project tabs (by default Board, Statistics and Kits); the others "
     "have no such row. Applied at once.",
     "Die Seiten, die die Projekt-Tabs zeigen (vorgegeben Board, Statistik und Kits); die anderen haben keine "
     "solche Zeile. Sofort wirksam."),
    ("storage_check", "How often the app checks what sandbox-ai keeps here: weekly (the default), daily or off; "
     "also at its start when due.",
     "Wie oft die App prüft, was sandbox-ai hier aufbewahrt: wöchentlich (Standard), täglich oder aus; auch bei "
     "ihrem Start, wenn fällig."),
    ("storage_threshold_gb", "Above this many GB that could be freed, the check shows a notice that opens "
     "Optimize….", "Über so vielen GB, die frei werden könnten, zeigt die Prüfung einen Hinweis, der Optimieren… "
     "öffnet."),
    ("storage_growth_gb", "A start that grew more than this many GB since the last check is named in its notice.",
     "Ein Start, der seit der letzten Prüfung um mehr als so viele GB gewachsen ist, wird im Hinweis genannt."),
    ("prune_caches", "On (default): a start's download caches (pip, uv, npm, Cargo ...) are dropped when it ends "
     "and by Clean up; the tools refetch them. Off: only gc --caches.",
     "An (Standard): Die Download-Caches eines Starts (pip, uv, npm, Cargo ...) werden bei seinem Ende und vom "
     "Aufräumen gelöscht; neu geladen. Aus: nur gc --caches."),
    ("storage_caches_days", "Off (0) or days: the download caches of stopped kept starts unused that long are "
     "emptied by the check and gc.", "Aus (0) oder Tage: Die Download-Caches gestoppter aufbewahrter Starts, so "
     "lange ungenutzt, leeren die Prüfung und gc."),
    ("storage_compact_days", "Off (0) or days: transcripts older than that are compacted in place (read as "
     "before; never the newest).", "Aus (0) oder Tage: Ältere Transkripte werden an Ort und Stelle komprimiert "
     "(gelesen wie zuvor; nie das neueste)."),
    ("storage_pack_days", "Off (0) or days: stopped kept starts unused that long are packed (unpacked again "
     "when resumed).", "Aus (0) oder Tage: Gestoppte aufbewahrte Starts, so lange ungenutzt, werden gepackt (beim "
     "Fortsetzen wieder entpackt)."),
    ("storage_logs_days", "Off (0) or days: log folders nothing was written into for that long are removed.",
     "Aus (0) oder Tage: Protokollordner, in die so lange nichts geschrieben wurde, werden entfernt."),
    ("privacy_rules", "Your own rules for the privacy check (scrub_guard's files). A start whose rules do not read "
     "stops.", "Ihre eigenen Regeln für die Datenschutzprüfung (Dateien von scrub_guard). Ein Start, dessen Regeln "
     "sich nicht lesen lassen, bricht ab."),
    ("privacy_writes", "Which writes ask you about a privacy warning: every write to a public host, or only "
     "publishing ones. Blocking findings are always refused.", "Wann eine Datenschutz-Warnung Sie fragt: bei jedem "
     "Schreibzugriff an einen öffentlichen Host oder nur beim Veröffentlichen. Blockierende Funde: immer abgelehnt."),
    ("address_by_name", "Follow: a name you allowed opens every address it points to, on its ports (a private one "
     "only for a name you gave yourself). Proven: an address nobody released passes for a released name once the name "
     "is proven there; never a private address. Ask: each such address is a question.", "Folgen: Ein Name, den Sie "
     "freigaben, öffnet jede Adresse, auf die er zeigt, auf seinen Ports (eine private nur für einen Namen, den Sie "
     "selbst angaben). Bewiesen: Eine Adresse, die niemand freigab, geht für einen freigegebenen Namen durch, sobald "
     "der Name bewiesen ist; nie eine private. Fragen: jede solche Adresse wird gefragt."),
    ("mcp_egress_default", "Where egress-all MCP servers may go: what their session's agent may reach (the rest asked) or the whole public internet. A server's own choice comes first.",
     'Wohin MCP-Server mit egress-all dürfen: wohin der Agent ihrer Sitzung darf (der Rest gefragt) oder ins ganze öffentliche Internet. Die eigene Wahl eines Servers geht vor.'),
    ("mcp_tls_check", "On: an MCP server's TLS connections must name a host its session allows (SNI, or Host); other names "
     "are refused and asked about. Nothing is decrypted.", "An: TLS-Verbindungen eines MCP-Servers müssen einen Host "
     "nennen, den seine Sitzung erlaubt (SNI oder Host), sonst abgelehnt und gefragt. Nichts wird entschlüsselt."),
    ("redact_activity", 'On: the records are redacted. Off (default): exactly as sent and received, nothing masked - the logs then hold every credential in clear text.',
     'An: Einträge werden geschwärzt. Aus (Standard): genau wie gesendet und empfangen, nichts maskiert - die Protokolle enthalten dann alle Zugangsdaten im Klartext.'),
    ("response_body_limit", "KiB of an answer's body the connection log keeps for each request (default 512); a longer body is cut and says so.",
     "KiB vom Inhalt einer Antwort, die das Verbindungsprotokoll je Anfrage behält (Standard 512); ein längerer Inhalt wird abgeschnitten und sagt das."),
    ("response_media", "On: images, video and audio answers are stored in the connection log. Off (default): only their type, size and SHA-256.",
     "An: Bild-, Video- und Audio-Antworten werden im Verbindungsprotokoll gespeichert. Aus (Standard): nur Typ, Größe und SHA-256."),
    ("tls_debug", "On: the connection log adds the TLS proxy's debug record to each request, and the Connections page a TLS proxy pane. Off (default): none.",
     "An: das Verbindungsprotokoll fügt jeder Anfrage den Debug-Eintrag des TLS-Proxys hinzu, die Seite Verbindungen ein TLS-Proxy-Fenster. Aus (Standard): keins."),
    ("hide_secrets", "On: the session file views leave logins and keys out and say how many. Off (the default): "
     "listed, marked, opened only after asking.",
     "An: die Sitzungsdatei-Ansichten lassen Anmeldungen und Schlüssel weg und sagen, wie viele. Aus (Standard): gezeigt, "
     "markiert, erst nach Rückfrage geöffnet."),
    ("intro", "A short animation when the app starts; Esc skips it.",
     "Eine kurze Animation beim Start der App; Esc überspringt sie."),
    ("intro_animation", "A different intro at each start (the four take turns, never the same twice in a row), or "
     "always the one chosen.", "Bei jedem Start ein anderes Intro (die vier wechseln sich ab, nie zweimal dasselbe "
     "hintereinander) oder immer das gewählte."),
    ("show_flags", "On: each option's field also shows its command-line option (--workspace, --allow-host…) and has "
     "it in its tooltip. Off: the field's name alone.",
     "An: das Feld jeder Option zeigt auch ihre Befehlszeilen-Option (--workspace, --allow-host…) und hat sie im "
     "Tooltip. Aus: nur der Name des Felds."),
    ("tray", "Closing the window keeps the app in the system tray, so questions are still answered.",
     "Das Schließen des Fensters lässt die App im Infobereich, damit Fragen weiter beantwortet werden."),
    ("autostart", "The app starts in the tray when you log in.", "Die App startet bei Ihrer Anmeldung im Infobereich."),
    ("terminal", "Where builds, logins and other commands run: in a tab of the app or in a terminal window.",
     "Wo Builds, Anmeldungen und andere Befehle laufen: in einem Tab der App oder in einem Terminalfenster."),
    ("web_without_sandbox", "Terminal tabs work without free user namespaces then, but without Chromium's "
     "protection.", "Terminal-Tabs funktionieren dann ohne freie User-Namespaces, aber ohne den Schutz von Chromium."),
    ("login_links", "An agent's sign-in link opens in the app's login browser (it pastes the code into the "
     "terminal) or in your usual browser.",
     "Der Anmelde-Link eines Agenten öffnet sich im Login-Browser der App (er fügt den Code ins Terminal ein) oder "
     "in Ihrem gewohnten Browser."),
    ("device_signin", "A sign-in with a one-time code (Codex) opens its page in your usual browser and shows the code in a "
     "small window - or in the app's login browser.",
     "Eine Anmeldung mit Einmal-Code (Codex) öffnet ihre Seite in Ihrem gewohnten Browser und zeigt den Code in "
     "einem kleinen Fenster - oder im Login-Browser der App."),
    ("copy_on_select", "On: text selected in a terminal tab is on the clipboard at once (on Linux it is always the "
     "primary selection).",
     "An: in einem Terminal-Tab markierter Text liegt sofort in der Zwischenablage (unter Linux immer in der primären "
     "Auswahl)."),
    ("paste_warn", "Asks before pasting several lines where each line break acts as Enter. Control characters are "
     "always asked about.",
     "Fragt vor dem Einfügen mehrerer Zeilen, wo jeder Zeilenumbruch als Enter wirkt. Nach Steuerzeichen wird immer "
     "gefragt."),
    ("terminal_osc52", "Whether a program in a terminal tab (tmux's copy mode) may put text on the clipboard. Reading "
     "it is never allowed.",
     "Ob ein Programm in einem Terminal-Tab (der Copy-Modus von tmux) Text in die Zwischenablage legen darf. Lesen ist "
     "nie erlaubt."),
    ("short_notices", "\"Done\" shows briefly in the window and goes by itself. Off: only the status bar and the log.",
     "„Erledigt“ erscheint kurz im Fenster und verschwindet von selbst. Aus: nur Statusleiste und Protokoll."),
    ("notifications", "Popups at all: off by default - questions wait on the Approvals page and every notification "
     "goes to the log.", "Ob überhaupt Popups erscheinen: standardmäßig aus - Fragen warten auf der Seite Freigaben, "
     "und jede Benachrichtigung landet im Protokoll."),
    ("notify", "A desktop notification for each new question of a sandbox.",
     "Eine Desktop-Benachrichtigung für jede neue Frage einer Sandbox."),
    ("auto_tabs", "Each session or sandbox that starts gets one tab; its MCP servers, helpers and a team's other "
     "members get none (Open terminal reaches them).",
     "Jede startende Sitzung oder Sandbox bekommt einen Tab; ihre MCP-Server, Helfer und die anderen Mitglieder "
     "eines Teams keinen (Terminal öffnen erreicht sie)."),
    ("reopen_terminals", "Tabs open at the app's end come back while their session runs. On: every other running "
     "session gets a tab too.",
     "Beim Beenden offene Tabs kommen wieder, solange ihre Sitzung läuft. An: Auch jede andere laufende Sitzung "
     "bekommt einen Tab."),
    ("notify_seconds", "How long a notification stays on the screen.", "Wie lange eine Benachrichtigung zu sehen ist."),
    ("notify_safeguards", "A notification when a safeguard refuses or ends something; the Safeguards tab lists all.",
     "Eine Benachrichtigung, wenn eine Schutzmaßnahme etwas ablehnt oder beendet; der Tab Schutzmaßnahmen listet "
     "alle."),
    ("notify_style", "In the app's colours at a corner of the screen, or as the desktop's own notification.",
     "In den Farben der App an einer Ecke des Bildschirms oder als eigene Benachrichtigung des Desktops."),
    ("debug", "Logs every step with its time and result, to find a problem.",
     "Protokolliert jeden Schritt mit Zeit und Ergebnis, um einen Fehler zu finden."),
    ("approvals_interval", "How often the app looks for new questions; a request waits only a while for its answer.",
     "Wie oft die App nach neuen Fragen sieht; eine Anfrage wartet nur eine Weile auf ihre Antwort."),
    ("ask_timeout", "How long a request waits for your answer (--ask-timeout wins). Then it fails; its question "
     "stays open (Timed out).", "Wie lange eine Anfrage auf Ihre Antwort wartet (--ask-timeout geht vor). Dann "
     "scheitert sie; ihre Rückfrage bleibt offen (Zeit abgelaufen)."),
    ("fix_questions", "When a start lacks something sandbox-ai can provide: one question for everything it would "
     "do, or one per fix. Unsigned fixes are always named.", "Wenn einem Start etwas fehlt, das sandbox-ai "
     "bereitstellen kann: eine Frage für alles, was es täte, oder eine je Korrektur. Unsigniertes wird immer "
     "genannt."),
    ("keep_at_stop", "When a sandbox ends: ask what of its run goes into the project file, save it unasked, or "
     "neither. Never logins or secrets.", "Wenn eine Sandbox endet: fragen, was aus ihrem Lauf in die Projektdatei "
     "kommt, ungefragt speichern oder keines von beiden. Nie Anmeldungen oder Geheimnisse."),
    ("sandboxes_interval", "How often the list of running sandboxes is read again.",
     "Wie oft die Liste der laufenden Sandboxen neu gelesen wird."),
    ("connections_interval", "How often the connection log is read again.",
     "Wie oft das Verbindungsprotokoll neu gelesen wird."),
    ("sandbox_ai_home", "A sandbox-ai checkout to use instead of the sandbox-ai command; it applies at the next "
     "start.", "Ein sandbox-ai-Checkout statt des Befehls sandbox-ai; er gilt ab dem nächsten Start."),
    ("default_agent", "The agent a new board starts with.", "Der Agent, mit dem ein neues Board beginnt."),
    ("default_backend", "What isolates a new project: Podman (containers) or Bubblewrap.",
     "Was ein neues Projekt abschottet: Podman (Container) oder Bubblewrap."),
    ("default_template", "The preset a new board starts from.", "Die Vorlage, mit der ein neues Board beginnt."),
    ("board_confirm_remove", "On: the [x] of a part asks first. Off: it removes the part at once (Undo brings it "
     "back).", "An: das [x] eines Teils fragt zuerst. Aus: es entfernt das Teil sofort (Rückgängig holt es zurück)."),
    ("policy_source", "Whose policy judges a start on another host: that host's own (read there) or this "
     "machine's. A note on the Board says where they differ.",
     "Wessen Richtlinie einen Start auf einem anderen Host beurteilt: die des Hosts (dort gelesen) oder die dieses "
     "Rechners. Ein Hinweis im Board nennt Unterschiede."),
    ("agent_intro", "On: every start writes /sandbox/session/INTRO.md (what its sandbox has and how to use it) "
     "and tells the agent to read it. Off: none does.",
     "An: Jeder Start schreibt /sandbox/session/INTRO.md (was seine Sandbox hat und wie man es benutzt) und "
     "lässt den Agenten sie lesen. Aus: keiner."),
    ("board_grid", "Moved parts snap to a grid of this many pixels; 0 switches it off.",
     "Verschobene Teile rasten in einem Raster dieser Pixelzahl ein; 0 schaltet es ab."),
    ("desktop_notifications", "What the sandboxes show on the desktop themselves while this app does not run: "
     "everything, only a canary's alarm, or nothing.", "Was die Sandboxen selbst auf dem Desktop zeigen, solange diese "
     "App nicht läuft: alles, nur den Alarm eines Canary oder nichts."),
    ("telemetry", "The agents' telemetry is always off: no usage statistics, error reports or update checks; "
     "strict also holds back their other calls.", "Die Telemetrie der Agenten ist immer aus: keine "
     "Nutzungsstatistiken, Fehlerberichte oder Update-Abfragen; strict hält auch ihre anderen Aufrufe zurück."),
    ("loop_guard", "What sandbox-ai does against a local model that repeats itself (--llm starts only): each layer on "
     "or off, or a count; empty: sandbox-ai's own default.", "Was sandbox-ai gegen ein lokales Modell tut, das sich "
     "wiederholt (nur mit --llm): jede Schicht an, aus oder eine Anzahl; leer: Standard von sandbox-ai."),
    ('untrusted_certs_hosts', 'Hosts whose untrusted certificate is allowed: their programs are shown a certificate of the session CA and work without -k.',
     'Hosts, deren nicht vertrauenswürdiges Zertifikat erlaubt ist: Ihre Programme sehen ein Zertifikat der Sitzungs-CA und funktionieren ohne -k.'),
    ('upstream_ca', "The CA file (PEM) that signed a host's certificate, as HOST=FILE per line: the host is verified against it for real.",
     'Die CA-Datei (PEM), die das Zertifikat eines Hosts signiert hat, als HOST=DATEI je Zeile: Der Host wird wirklich dagegen geprüft.'),
)


def term(label, language=None):
    """The short explanation (a Text) of a column title or form LABEL shown in the app's language (or LANGUAGE),
    or None. LABEL may end in a colon; & (a shortcut's mark) is ignored."""
    words = " ".join(str(label).replace("&&", "\0").replace("&", "").replace("\0", "&").split()).rstrip(":").strip()
    if not words:
        return None
    language = language or i18n.language()
    found = _TERMS_SHOWN.get(language)
    if found is None:
        found = _TERMS_SHOWN[language] = {
            i18n.text_in(language, key): text for key, text in TERMS.items()}
    return found.get(words) or TERMS.get(words)


_TERMS_SHOWN = {}  # language: {a term as shown in it: its Text}

# Tests, Fehlersuche und Grenzen

[English](../troubleshooting.md) · [Übersicht der Anleitung](README.md) · [README](../../../README_DE.md)

Wie Sie eine Installation testen, was Sie tun, wenn etwas fehlschlägt, und was noch nicht geht.

**Auf dieser Seite**

- [Tests](#tests)
- [Fehlersuche](#fehlersuche)
- [Grenzen und offene Arbeiten](#grenzen-und-offene-arbeiten)

**Auf einen Blick**

- **Etwas schlägt fehl:** zuerst `sandbox-ai doctor` ausführen; es nennt, was fehlt, und den Befehl, der es behebt ([Fehlersuche](#fehlersuche)).
- **Ein neueres Release auf einem Git-Checkout:** Die Updates-Prüfung des Doctors trägt `sandbox-ai update` als Behebung (es fragt, dann pull und Installation).
- **Der Doctor behebt auch:** Im Terminal fragt `sandbox-ai doctor` einmal, erledigt, wofür er einen Befehl gefunden hat, und prüft erneut; `--fix` ungefragt; `--json` trägt eine Behebung für jeden Hinweis, der einen Befehl nennt. Ein Befehl ohne Podman nennt die Paketzeile; ein unbekannter Befehl den ähnlichsten.
- **Eine Installation testen:** die Testsuiten und die Live-Prüfungen, von Unit-Tests bis zu echten Sandboxen ([Tests](#tests)).
- **Was noch nicht geht:** bekannte Grenzen, auch unter macOS ([Grenzen und offene Arbeiten](#grenzen-und-offene-arbeiten)).

## Tests

```bash
# Unit-, Contract-, Matrix- und End-to-End-Tests (startet keine Sandbox)
python3 -m pytest tests/test_agent_profiles.py tests/test_agent_sandbox.py \
  tests/test_agent_sandbox_{contracts,matrix,edges}.py tests/test_sessions.py tests/test_starts.py \
  tests/test_home_review.py tests/test_feature_matrix.py tests/test_wizard.py tests/test_modes.py \
  tests/test_mcp.py -q

# Live-Tests: echte Podman-/Bubblewrap-Sandboxes
python3 -m pytest tests/test_agent_sandbox_live.py --agent-live -q
# Jede Live-Prüfung, die die Entwicklungs-Sandbox nicht ausführen kann, in einem Befehl, mit einem geschwärzten
# Bericht in live-check/ (Ihr eigenes sandbox-ai bleibt unberührt; nie root): docs/LIVE_CHECK.md (englisch)
scripts/live_check.sh [--list] [--only NAME] [--build] [--host NAME] [--llm NAME]
# Jede Live-Suite, die kein Login braucht, mit Bericht (auf dem Host, nicht in einer Sandbox):
scripts/live_check.py [--backend podman|bwrap] [--vpn-profile NAME] [--build] [--quick]
# Hermes, Qwen Code, DSH, Goose, OpenHands, nanobot, Letta Code, OpenCode 2, Pi, oh-my-pi, Mistral Vibe, ZCode, Cairn und der Browser der Sandbox
# mit Ihrem Podman: ihre Images gebaut, jeder gegen ein geskriptetes Modell auf diesem Rechner (kein Anbieter, kein Schlüssel), ein MCP-Werkzeug, die Hosts seiner
# Schalter, keine Telemetrie; gibt einen Bericht aus
scripts/live_check_agents.sh [--no-build] [hermes|qwen|dsh|goose|openhands|nanobot|letta|opencode2|pi|cairn|browser ...]
# … plus echte Modellaufrufe, Internet-Downloads, ein lokaler LLM-Server
python3 -m pytest tests/test_agent_sandbox_live.py --agent-live --agent-provider-tests \
  --agent-network-tests --local-llm ollama:192.168.1.20:11434 -q
```

Jede Starterfunktion hat happy-, sad- und edge-Contracts; ein Manifest-Test
lehnt neue Funktionen ohne sie ab. Matrizen kombinieren Agenten, Backends,
Auth-Modi und Workspace-Zustände; der End-to-End-Test des Wizards steuert das
echte Skript `sandbox-ai wizard` gegen einen lokalen Ollama-kompatiblen
HTTP-Server und prüft den daraus folgenden Starter-Plan; der MCP-Test schickt
echtes JSON-RPC mit zwei gleichzeitigen Clients durch Socket-Server und Bridge
zum Demo-Server. Live-Tests decken
Isolation, Auth-Kopien und Mounts, die Firewall in jedem Modus, mehrere
Workspaces, Logs, GUI/VNC, Wayland (falls vorhanden), tmux, MCP-Server in
eigener Sandbox, den gesamten
Sitzungs-Lebenszyklus (Pause friert wirklich ein, Resume läuft weiter, Stop
behält den Zustand), Image-Werkzeuge und optional praktische Modellläufe,
Playwright und ein lokales LLM ab. Optionen: `--agent-backend podman|bwrap`,
`--agent-image`, `--agent-podman-url`, `--codex-model`, `--claude-model`,
`--free-model`, `--opencode-model`. Praktische Modellläufe schreiben ihre
Berichte nach `evidence/` (nicht versioniert, damit Berichte immer zum Code
passen, der sie erzeugt hat).

`tests/devtools/` enthält Helfer für diese Tests, jeder optional
(`tests/test_devtools.py`): `wm_check.py` startet ein Programm auf Xvfb unter
spectrwm und schlägt fehl, wenn eines seiner Fenster am Fenstermanager vorbei
geht (die herausgelösten Panels der App:
`projects/sandbox-ai-app/tests/test_wm_live.py`); `fake_internet.py` ist ein
HTTP- und HTTPS-Echo und ein DNS-Server mit festen Namen für Tests des
ausgehenden Verkehrs ohne Internet; `model_mock.py` ein OpenAI- und
Ollama-kompatibler Modellserver mit festen Antworten, Streams und Verbindungen,
die im Leerlauf geschlossen werden; `distro_matrix.sh` führt den Installer (oder
ein AppImage) auf Debian, Ubuntu, Fedora und Arch in Containern aus; `gitea.sh`
startet ein Wegwerf-Gitea auf Loopback. Mit `--nested-containers` startet der
Agent die Container-Helfer in seiner Sandbox
([Container in der Sandbox](security.md#container-in-der-sandbox)).

`tests/test_hosts_ssh.py` testet `sandbox-ai hosts` durchgehend: der echte
OpenSSH-Client gegen einen SSH-Server auf 127.0.0.1 (der von asyncssh, also
ohne sshd: `pip install asyncssh`; ohne ihn übersprungen). Geprüft werden
Anmeldung per Schlüssel mit BatchMode, Argumente mit Anführungszeichen,
`$(...)` und Globs durch eine echte entfernte Shell, Exit-Status, stderr,
Standardeingabe und große Ausgaben, ein Terminal für attach (`ssh -tt`), der
einmal gelernte Host-Schlüssel und ein geänderter, der abgelehnt wird, ein
unbekannter Schlüssel oder Benutzer, sofort abgelehnt, niemand am Port, ein
eigener Befehl des Hosts und die Befehlszeile `sandbox-ai hosts`.

`tests/test_live_e2e.py` (ebenfalls `--agent-live`) prüft die Funktionen ab
0.1.20 auf einem echten Host: den Proxy hinter der echten NAT-Umleitung mit
echtem TLS, abgewiesene und angenommene Pushes zu einem Git-Server auf dem
Host, abgewiesenes SSH, Netzwerkänderungen und Rückfragen (Verbindung,
Namensauflösung, Browser-Anfrage) während eine Sandbox läuft, Geräte,
MCP-Katalog-Container, Ressourcenlimits in der cgroup des Containers,
Geheimnisse als Variablen und das Prozess-Log. Der GitHub-Actions-Workflow
`e2e` führt sie samt Image-Bau auf Ubuntu 24.04 mit rootless Podman und mit
Bubblewrap aus; Fehlschläge erscheinen als Annotationen des Jobs.

## Fehlersuche

Zuerst `sandbox-ai doctor` ausführen: Es prüft alle Voraussetzungen und nennt
zu jedem Problem den Befehl, der es behebt.

Ein Start oder Resume, der fehlschlug, nennt den Grund in der ersten Zeile (rot und fett im Terminal; in der App die
erste Zeile des Meldungsfensters in der Fehlerfarbe des Themes): `Session failed to start: URSACHE`, bei der Firewall
z. B. `the firewall could not be set up: nft refused its rules (netlink: Error: Could not process rule: Message too
long); call 4 of 50: the addresses of start_https6 (256 elements), 8265 bytes; nft's batch was larger than this
container's netlink socket sends (net.core.wmem_max 212992) - a bug of sandbox-ai: please report this message` -
welcher Aufruf der Firewall abgelehnt wurde, was er enthielt und wie groß er war. Darunter nur die Warnungen, die
für diesen Start zählen, je eine einmal (höchstens fünf, dann `+N more warnings in the log`), und der Pfad des Logs; die Hinweise und der Fortschritt des Starts stehen in diesem Log. Der Hinweis,
die NAT-Module zu laden (`sudo modprobe -a nft_chain_nat nft_redir` oder mit `--no-proxy` starten), kommt nur, wenn
nft selbst sagt, dass NAT-Unterstützung fehlt. Das *Warum…*-Fenster der App (`sandbox-ai why NAME --json`, auch auf
dem Host des Starts) ist genauso gebaut: die Ursache zuerst in der Fehlerfarbe des Themes (fett), die Warnungen darunter
in der Warnfarbe, der Rest schlicht; ein Host mit älterem sandbox-ai zeigt seinen Text unverändert.

Eine Sandbox, die unerwartet endete: `sandbox-ai why NAME` sagt, wann sie
endete, wodurch (das eigene Ende ihres Agenten, ein Signal, der OOM-Killer des
Kernels, der Speicherwächter von sandbox-ai, ein Stopp - oder "unknown" mit dem,
was zu sehen war), die letzten Zeilen ihres Supervisors und was zu tun ist.
`sandbox-ai why` allein nennt jeden Start, der in der letzten Stunde endete, und
sagt es, wenn mehrere innerhalb weniger Sekunden endeten - eine Ursache außerhalb
von ihnen -, mit dem, was dieser Host jetzt zeigt (seine Startzeit, Ihre
Benutzersitzung und Linger, Speicherdruck, ob Podman und DNS antworten).
`sandbox-ai list --json` enthält es als `ended_by` und `ended_evidence`.

Alle meine Sandboxen endeten auf einmal: `sandbox-ai why` (oder `sandbox-ai why
--hosts`, das auch jeden Host von `sandbox-ai hosts` fragt). Was jeder Start
sagen kann:

- sein Netzwerkhelfer (pasta, slirp4netns) endete zuerst: die Sandbox läuft
  ohne Netzwerk weiter - sofort in ihrem supervisor.log gesagt, und als Ursache;
- sein Pod war weg (`podman pod rm`, `podman system reset` oder `migrate`);
- der Supervisor bekam SIGTERM oder SIGHUP: seine letzten Worte (im Ordner des
  Starts in `~/.local/state`, den ein Abmelden behält) nennen seinen Elternprozess
  und ob das System (ein Herunterfahren) oder Ihre Benutzersitzung (ein Abmelden
  ohne Linger: `loginctl enable-linger`) gerade endete;
- ein Ruhezustand während des Laufs und ein geändertes Podman (ein Update);
- der Anbieter: die letzten Antworten seiner Modell-API im Lauf (401: neu
  anmelden; 429: ein Raten- oder Nutzungslimit; abgelehnte oder abgelaufene
  Verbindungen);
- ein Supervisor, der ohne ein Wort endete: der Rechner startete nach dem Start
  des Laufs neu, sonst was es belegt - sein `crash.log` (ein fatales Signal oder
  ein eigener Fehler, mit Datei und Zeile), der OOM-Killer des Kernels,
  systemd-oomd, earlyoom oder nohang, das Stoppen der systemd-Unit, in der er
  lief (und welche Unit das war: seine eigene, die eines Terminals oder der App,
  eine Login-Sitzung), ein Abmelden, ein Coredump, ein Kill, den sandbox-ai
  selbst schickte (`kills.jsonl` in `~/.local/state/sandbox-ai`: `stop`, die
  Terminals der App und der Weboberfläche); auf einem Mac sein Absturzbericht
  und die Speicher-Kills von macOS. Was nichts fand, wird als ausgeschlossen
  genannt, dazu, wann er zuletzt lebte (sein Herzschlag alle 15 s: sein
  Speicher, Speicher und Speicherdruck des Hosts). Ein Systemjournal, das Sie
  nicht lesen dürfen, wird gesagt, und Sie in die Gruppe `systemd-journal`
  aufzunehmen angeboten (einmal gefragt; App und Weboberfläche öffnen ein
  Terminal, in dem sudo fragt).

Starts auf verschiedenen Hosts, die innerhalb einer Minute endeten, deuten auf
etwas zwischen ihnen - das Netzwerk oder den Anbieter. Die App schickt eine
Benachrichtigung für mehrere Enden (Warum… öffnet den Text); ihre Seite Sitzungen
(Rechtsklick › Einsehen › Warum…), das Operator-Fenster und die letzte Zeile
eines Terminal-Tabs nennen die Ursache (das Rechtsklick-Menü des Tabs hat auch
Warum…); die Zeile der Weboberfläche auch (Warum…).

Ein Programm in der Sandbox, das mit „Operation not permitted“ bei `io_uring`,
`unshare` oder `bwrap`, mit „Address family not supported“ bei einem Socket oder
mit „Function not implemented“ bei einem Aufruf eines neuen Kernels scheitert, ist
auf den eigenen Systemaufruf-Filter der Sandbox gestoßen
([Die Isolation der Sandbox](security.md#die-isolation-der-sandbox)): Namespaces brauchen
`--nested-containers`; für den Rest startet `SANDBOX_AI_SYSCALL_FILTER=off` einmal
ohne den Filter (nicht in den Modi `high` und `paranoid`). Ein Start, der mit
„sandbox-ai's own system call filter ... does not hold“ endet, nennt, was der
Kernel nicht abgewiesen hat; dieselbe Variable startet ohne ihn.

Was ein Start gefragt wurde, was er entschied und warum er abgelehnt wurde
oder endete, steht in `~/.local/state/sandbox-ai/launcher.log` (die eigene
Ausgabe jeder Sitzung auch in ihrem `supervisor.log`), ebenso jeder andere
Befehl, der etwas ändert (`stop`, `net cut`, `mcp attach`, ...), mit seinem
Ausgang, und die Hinweise einer Aktion, die geklappt hat (ein gewähltes Risiko
und was es bedeutet, wo nachsehen, was behalten wurde), die ein Befehl nur im
Debug-Modus sagt; mit `SANDBOX_AI_DEBUG=1` (oder `--debug` vor oder nach dem
Befehl) sehen Sie diese Hinweise, und jeder Podman-, SSH- und Build-Befehl
kommt mit Dauer und Exit-Status hinzu (auch auf der Standardfehlerausgabe). Das Log
wird bei 2 MiB rotiert (drei ältere Dateien bleiben), ein Zustand, der sich
nicht ändert, wird einmal gesagt, und nichts Geheimes wird geschrieben: Tokens,
Schlüssel, Passwörter in URLs und jeder Wert aus `sandbox-ai secrets` werden
herausgenommen.

Die Desktop-App schreibt `~/.local/state/sandbox-ai/app.log` (bei 5 MiB
rotiert): was jeder Start gefragt wurde, worauf er wartet oder warum er
abgelehnt wurde, jeder `sandbox-ai`-Befehl, den sie ausführt, mit Dauer und
Exit-Status, jede Meldung und Frage mit ihrer Antwort, Geheimnisse maskiert.
Ihr **Protokollfenster** unten auf jeder Seite (Hilfe > *Protokoll anzeigen*
für die Datei selbst; Strg+Umschalt+L in einem eigenen Fenster) zeigt die
Einträge ab einer Stufe und aus einem Bereich (das Board, Befehle, Terminals,
Freigaben, eine Seite). **Für einen Fehlerbericht kopieren** dort legt die
Versionen, das System und die letzten 400 Zeilen von `app.log` und
`launcher.log` in die Zwischenablage, jedes Geheimnis maskiert und Ihr
Home-Ordner als `~` geschrieben - das gehört in einen Fehlerbericht.
`sandbox-ai-app --debug` (oder `SANDBOX_AI_APP_DEBUG=1`) fügt jeden Schritt
hinzu.

- **Die App hängt, oder Sie wollen ihren Zustand:** `kill -USR1 PID` (die PID steht in der Startzeile von
  `app.log`) schreibt den Stack jedes Threads in `app.log`; die App läuft weiter. Ein Absturz schreibt sie von
  selbst; ein Beenden von außen oder durch den OOM-Killer wird beim nächsten Start gemeldet.

| Symptom | Prüfen |
|---|---|
| Claude „not logged in“ / „Login expired · Please run /login“ | `sandbox-ai login --status` zeigt, welches Login die Sandboxen bekommen. `sandbox-ai login claude` gibt ihnen ein eigenes, unabhängig vom Host (empfohlen, wenn Claude auch auf dem Host läuft: Erneuern beide dasselbe Login, ist einer abgemeldet). Der Refresh braucht `console.anthropic.com`/`platform.claude.com`, standardmäßig erlaubt. |
| Login-Code oder OAuth-Token abgelehnt, obwohl richtig kopiert | In tmux übernimmt die Oberfläche des Agenten die Maus; eine normale Auswahl kopiert nichts oder nur ein umbrochenes Stück: beim Markieren Shift gedrückt halten (in manchen macOS-Terminals Option/Alt) und den Code als eine Zeile einfügen. `sandbox-ai login claude` meldet ohne tmux an. |
| `Project configuration … is not trusted` | Datei prüfen, dann `./sandbox-ai wizard trust DATEI`, oder mit `--no-config` starten; ein aufbewahrter Start: `sandbox-ai resume NAME --last-config` (die Datei, wie sein letzter Start sie las). |
| LLM-Server nicht erreichbar oder abgewiesen | `sandbox-ai llm check NAME --agent AGENT` (Adresse, TLS, Schlüssel, Modell, API); ohne `sandbox-ai llm`: Server ans LAN gebunden, LAN-IP des Hosts verwendet, `--allow-tcp IP:PORT` passt. |
| `Unknown MCP server` / Server startet nicht | `./sandbox-ai mcp list` (die Meldung nennt die definierten Server und, bei eigenen Servern eines Projekts, ob der Start keine Projektdatei liest: `--no-config`); ein aufbewahrter Start ohne ihn: `sandbox-ai resume NAME --drop-option mcp=SERVER`; `~/.local/state/sandbox-ai/mcp/NAME/supervisor.log` lesen. |
| `-T`, `--tmux needs an interactive terminal` | `--tmux` weglassen (im Terminal ist tmux ohnehin Standard) oder für Hintergrundläufe `--session` verwenden. |
| `The trusted project configuration … is missing` | Datei wiederherstellen, mit `--no-config` starten oder `./sandbox-ai wizard forget DATEI`. |
| `… is a symlink; refusing` | Projektdateien und Sandbox-Anmeldedaten müssen reguläre Dateien sein; den Link ersetzen. |
| `inotify watch limit reached` | `fs.inotify.max_user_watches` erhöhen oder weniger Verzeichnisse beobachten. |
| Ein Build scheitert mit `sd-bus call: Permission denied` | Keine systemd-Benutzersitzung (ein LXC-Container, eine Anmeldung ohne systemd): Seit 0.1.30 nimmt `sandbox-ai build` dann von selbst `--cgroup-manager=cgroupfs`. Für Limits und den systemd-cgroup-Manager: `sudo loginctl enable-linger $USER` und neu anmelden (ein Container braucht systemd als Init); `sandbox-ai doctor` zeigt die Sitzung. |
| Ein Start sagt "The start is refused: ... does not resolve" oder "No DNS in Podman's network" | Die Namen, ohne die er nicht arbeiten kann, lösten sich dort nicht auf, wo das Netz der Sandbox sie auflöst. "This host resolves them, Podman's network does not": pasta leitet DNS an die Resolver aus `/etc/resolv.conf` weiter; ein Stub auf 127.0.0.53 (systemd-resolved) oder ein VPN, das den Resolver übernommen hat, ist die übliche Ursache - die Upstream-Resolver (`resolvectl status`) in `~/.config/containers/containers.conf` eintragen (`[containers]` `dns_servers`). "No answer from the resolver" für einen Namen, während die anderen aufgelöst wurden: ein kurzer Ausfall, erneut versuchen. `sandbox-ai doctor` (*DNS*) prüft diesen Host und das Netz von Podman. Der gescheiterte Start einer Sitzung nennt seine Ursache zuerst, in einem Block; ein Traceback steht nur in `launcher.log`. |
| Ein Build scheitert mit `Temporary failure resolving 'deb.debian.org'` oder `lookup proxy.golang.org: i/o timeout` | Das Build-Netz von Podman erreicht auf diesem Rechner keinen Resolver (oft ein lokaler wie 127.0.0.53 von systemd-resolved oder dnsmasq). Seit 0.1.90 prüft `sandbox-ai build` die Namensauflösung zuerst in einem Container und baut mit dem Netz des Hosts (`--network=host`), wenn nur dort Namen aufgelöst werden; löst nichts auf, hört es auf und sagt es. Ein Resolver Ihrer Wahl: `sandbox-ai build all --dns IP`. |
| `pasta failed with exit code 1: Failed to open() /dev/net/tun` (Status 127) | pasta braucht `/dev/net/tun`; ein LXC- oder Proxmox-Container hat es nur, wenn sein Host es durchreicht: `lxc.cgroup2.devices.allow: c 10:200 rwm` und `lxc.mount.entry: /dev/net/tun dev/net/tun none bind,create=file` in `/etc/pve/lxc/ID.conf`, dann den Container neu starten. Auf einem Host: `sudo modprobe tun`. `sandbox-ai doctor` prüft es zusammen mit pasta. |
| Codex meldet UID-Mapping-Fehler | Ein anderer expliziter Codex-Sandbox-Modus aktiviert dessen eigene Sandbox wieder. |
| In einem Proxmox- oder LXC-Container, gleich was | [PROXMOX_LXC_DE.md](../../../PROXMOX_LXC_DE.md): was der Host und eine Container-Vorlage brauchen, und die Probleme einer ersten Einrichtung. |
| `Podman failed (exit status 125)`, `newuidmap: write to uid_map failed: Operation not permitted` (ein unprivilegierter LXC- oder Proxmox-Container) | Die delegierten IDs in `/etc/subuid` liegen außerhalb der IDs des Containers (meist nur 0-65535; `cat /proc/self/uid_map`). Auf dem Host: `root:100000:1065536` in `/etc/subuid` und `/etc/subgid`, `lxc.idmap: u 0 100000 1065536` und `lxc.idmap: g 0 100000 1065536` in `/etc/pve/lxc/ID.conf`, `features: nesting=1,keyctl=1,fuse=1`; Container neu starten, dann `podman system migrate`. Vorher geladene oder gebaute Images tragen noch die alten IDs: Ein Build scheitert dann mit `Permission denied` (apt auf `/var/cache/apt/archives/partial`), bis `podman system reset` (es entfernt Images und Container dieses Benutzers) und ein neues `sandbox-ai build` folgen. Scheitert schon das Zurücksetzen mit `unlinkat ... permission denied` (Dateien von IDs, die nicht mehr Ihre sind), entfernt root den Speicher: `sudo rm -rf ~/.local/share/containers/storage`, dann `podman system migrate`. Für den Proxy lädt der Host auch `nft_chain_nat` und `nft_redir`. `sandbox-ai doctor` prüft die Bereiche. Ein kleinerer Bereich, der in die IDs des Containers passt (z. B. `user:10000:50000`), ist kein Ausweg: Podman startet, aber jeder Image-Build scheitert in apt (`setgroups 65534 failed - Invalid argument`), das die ID 65534 braucht; nur mehr IDs für den Container helfen. |
| `newuidmap`/`newgidmap` schlägt fehl | Helfer, delegierte Bereiche, Hostpolicy prüfen. |
| Ein Start, den Sie noch benutzen, steht als `stopped` oder `orphaned` da, oder `workspace add`/`net allow` melden `no running sandbox`, während `podman ps` seinen Container `agent-RUN-agent` als laufend zeigt | Sein Supervisor (der Starter auf dem Host) endete unerwartet (beendet, Speicher voll), während Podman die Sandbox weiterlaufen ließ; ihr Steuer-Socket ging mit ihm, daher erreichen Rückfragen, `net allow` und `workspace add` sie nicht mehr, und das lässt sich nicht wiederherstellen. Seit 0.1.78 zeigt `sandbox-ai list` sie als `orphaned` (mit ihrem Lauf) und behält ihr Laufverzeichnis. Seit 0.1.98 ist ihr Netz dann gekappt, und `sandbox-ai list` und `sandbox-ai doctor` sagen, wann und warum ihr Supervisor endete; `net cut` erreicht sie weiterhin (sonst wird ihr Pod gestoppt), `net show`, `approvals list` und `usage` lesen sie, und was ihren Zugang erweitern würde, wird mit diesem Rat abgelehnt. Sichern Sie Ihre Arbeit darin (das Terminal einer Sitzung: `sandbox-ai attach NAME`), dann `sandbox-ai stop NAME` (stoppt ihren Pod, hält das Ende fest) und `sandbox-ai resume NAME` (HOME und Unterhaltung gehen weiter; `resume` allein erledigt beides). Mit einer Version vor 0.1.78: `podman pod stop -t 30 agent-RUN && podman pod rm agent-RUN`, dann `sandbox-ai resume NAME` (RUN: der Containername ohne `agent-` und `-agent`; `sandbox-ai list --json` zeigt den Namen der Sitzung). |
| `podman ps -a` zeigt viele `…-infra`-Container `Exited (0) 292 years ago` | Pods von Sandboxen, deren Starter beendet wurde oder die bei einem Neustart liefen. `sandbox-ai gc --dry-run` nennt sie, `sandbox-ai gc` entfernt sie (nur sandbox-ais eigene `agent-…`-Pods, in denen nichts mehr läuft). |
| Image fehlt | Ein Start baut die eigenen Images von sandbox-ai selbst (nicht bei einem Probelauf oder mit `--podman-url`); sonst `./sandbox-ai build AGENT` (oder `build all`) oder `--image`. |
| `The image of AGENT ... is not built on this host (Podman's image store: PFAD, user NAME)`, obwohl Sie es gebaut haben | Rootless Podman hat einen Image-Speicher je Benutzer: Ein als root oder von einem anderen Benutzer gebautes Image wird nicht gesehen. `sandbox-ai build AGENT` als der Benutzer ausführen, der die Sandboxen startet (unter sudo laufen `build`, `outdated`, `update --all` und die `mcp`-, `images`- und `toolchain`-Befehle, die ziehen oder bauen, von selbst als dieser Benutzer). |
| Eine Sitzung zeigt lange `running (starting)` oder `running (no terminal: see its log)` | Ihr Start läuft noch (ein Start über Tor oder mit mehreren MCP-Servern kann Minuten dauern; `attach` wartet darauf) oder scheiterte ohne ihr Terminal: `sandbox-ai list --json` hat das Ende ihres `supervisor.log` (`terminal_log`); `sandbox-ai stop NAME`, dann `sandbox-ai resume NAME`. |
| Start in der App gedrückt, und scheinbar passiert nichts | Das Feld des Boards über seinem Urteil sagt, was der Start vorbereitet und wie weit (ein Klick öffnet seinen Terminal-Tab); das Protokollfenster (und `app.log`) sagt, was der Start gefragt wurde, worauf er wartet und warum er abgelehnt wurde. Für einen Bericht: *Für einen Fehlerbericht kopieren* im Protokollfenster. |
| Kopierziel existiert | Wiederholte Kopieroptionen bei wiederverwendetem `--state-dir` weglassen. |

## Grenzen und offene Arbeiten

1. **P1 – Zustandstrennung:** `/`, HOME, das temporäre Verzeichnis,
   `XDG_RUNTIME_DIR` und das Verzeichnis des Starters werden als Workspace nur
   mit einer Warnung gegeben, die das Risiko nennt (Sie entscheiden); ein
   `--state-dir` sperrt der Lauf, der es nutzt, ein zweiter Lauf darauf wird
   abgelehnt.
2. **P1 – macOS:** Die Sandboxen laufen in einer rootless `podman machine`. Die
   Host-Seite ist im Code portiert; gegen eine echte `podman machine` prüfen sie
   die macOS-Schritte der Live-Prüfung (`macos-doctor`, `macos-devices`,
   `macos-app`, `macos-update`: `scripts/live_check.sh` auf einem Mac,
   docs/LIVE_CHECK.md), deren Ergebnisse hier noch nicht festgehalten sind, und
   der CI-Job `macos` prüft die Prozessabfragen, den Schlüsselbund und install.sh
   auf einem echten Mac. Ein interaktiver Start
   ist wie unter Linux eine tmux-Sitzung, von der Sie sich abkoppeln können;
   das Verbinden, `sandbox-ai net allow|revoke` und `limits`
   erreichen die Sandbox über `podman exec` (Unix-Sockets gelangen nicht durch
   die freigegebenen Ordner der VM; `workspace add|remove`, `usage` und `devices`
   während eines Laufs gehen vorerst nur unter Linux); `--allow-host-port` und `--llm` erreichen
   den Loopback des Macs selbst über die Host-Adresse der podman machine
   (`SANDBOX_AI_MACHINE_HOST`, wenn Ihre von 192.168.127.254 abweicht);
   `xdg-open` in der Sandbox fragt Sie wie unter Linux und öffnet mit `open`;
   Benachrichtigungen kommen von `osascript`; `sandbox-ai secrets` legt Werte im
   Anmelde-Schlüsselbund (Keychain) ab. Claude Code hält seine Anmeldung auf dem
   Mac im Schlüsselbund, den eine Sandbox nicht nutzen kann: melden Sie sich
   einmal mit `sandbox-ai login claude` an. `--backend bwrap`, `--device`,
   `--gpu dri|rocm` und `--gui-wayland` werden abgelehnt; MCP-Server aus
   Katalog-Images und `sandbox-ai mcp attach --live` gehen unter macOS noch
   nicht; eine Toolchain gibt es nur bei einem Start (`toolchain attach` behält sie für
   `sandbox-ai resume NAME --restart`).
   ARTEX (`--artex`) auf einem Mac: Sein Daten-Volume liegt in der VM der podman
   machine, daher löscht `podman machine rm` oder `podman machine reset` seine
   Funde (vorher sichern: `podman volume export VOLUME --output artex-data.tar`
   oder ARTEX' eigenes Backup); es braucht 4 GB Speicher der VM zusätzlich zum
   `--memory` des Agenten (der Start warnt, wenn die Maschine weniger hat), sein
   Build (`sandbox-ai build artex`) etwa 5 GB.
3. **P2 – Host-Abdeckung:** Der Workflow `e2e` führt die Live-Tests unter
   Ubuntu 24.04 mit beiden Backends aus; andere Distributionen und Kernel sowie
   Hardware (Geräte, GPUs, Wayland) sind nur durch Unit- und Contract-Tests
   abgedeckt.
4. **P2 – Betriebsgrenzen:** Ressourcenlimits brauchen eine
   systemd-Benutzersitzung; ohne sie starten Sandboxen unbegrenzt.
   Die Logs sind je Log-Ordner begrenzt, werden während eines Laufs rotiert
   und 30 Tage behalten (`log_days`); ein `--log-dir` außerhalb des
   Zustandsverzeichnisses hat nur die Grenzen während des Laufs.
5. **P2 – Claude-Lebenszyklus:** Der laufende Abgleich des Logins ist gegen
   einen nachgebildeten OAuth-Endpunkt und einen Client getestet, der wie
   Claude Code 2.1.317 erneuert (`tests/test_login_keepalive.py`); noch keine
   Daten über eine lange Sitzung gegen den echten Dienst und zur
   Kontozugehörigkeit zurückgeschriebener Tokens.
6. **P2 – Isolation über die Filter hinaus:** Der Agent und die Befehle, die er
   ausführt, sind ein Benutzer mit einem HOME; Sandboxen sind nicht durch AppArmor
   oder SELinux eingeschränkt, solange der Administrator kein Profil nennt (keines
   wird mitgeliefert); der Supervisor behält seine Capabilities für den Lauf (er
   ändert die Firewall); nur eine Beobachtung begrenzt, was ein Lauf auf die Platte
   schreibt; das Firejail der Images ist das der Distribution (0.9.72 in Debian
   12), nicht das neueste von Upstream; die Mount-Tabelle einer Sandbox nennt die
   Host-Pfade ihrer Ordner. Einen echten Start mit den Filtern von 0.1.121 prüft
   `tests/test_agent_sandbox_live.py -k isolation` (`--agent-live`), nicht die
   gewöhnliche Suite. Einzelheiten: `docs/reviews/security-review-fixes-B.md`.
7. **P3 – Reproduzierbare Builds:** Builds nehmen bewusst die neuesten
   Versionen; `--pin`, `--uv` und `--node` fixieren Agent, uv und Basis-Image,
   apt-Pakete sind nicht fixiert.

Bestandene Funktionstests sind kein Kernel-Escape-Audit und keine Garantie für
jede Host-Konfiguration. Firejail läuft mit `--noprofile` und den eigenen
Optionen des Starters; persönliche Firejail-Profile werden nicht geladen.

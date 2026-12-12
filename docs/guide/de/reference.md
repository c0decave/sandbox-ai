# Optionsübersicht

[English](../reference.md) · [Übersicht der Anleitung](README.md) · [README](../../../README_DE.md)

Jede Option des Starters, nach Thema gruppiert.

**Auf dieser Seite**

- [Optionsübersicht](#optionsübersicht)
  - [Die wichtigsten Optionen](#die-wichtigsten-optionen)
  - [Backend und Image](#backend-und-image)
  - [Workspaces und Mounts](#workspaces-und-mounts)
  - [Anmeldung, Zustand und Umgebung](#anmeldung-zustand-und-umgebung)
  - [Kits, Projekt-Memory und Plugins](#kits-projekt-memory-und-plugins)
  - [Netzwerk](#netzwerk)
  - [Git](#git)
  - [Agentenverhalten, MCP und LLM-Server](#agentenverhalten-mcp-und-llm-server)
  - [Sitzungen, tmux und GUI](#sitzungen-tmux-und-gui)
  - [Andere Agenten, Cairn und ARTEX](#andere-agenten-cairn-und-artex)
  - [Hardware](#hardware)
  - [Konfiguration, Logs und Prüfungen](#konfiguration-logs-und-prüfungen)
  - [Hilfsbefehle](#hilfsbefehle)

## Optionsübersicht

Die zwölf Agentenbefehle (`sandbox-ai claude`, `sandbox-ai codex`, `sandbox-ai opencode` und die anderen) haben
alle folgenden Optionen gemeinsam; `./sandbox-ai claude --help` zeigt sie ebenfalls. Argumente
nach `--` gehen unverändert an den Agenten. Mit *mehrfach* markierte Optionen
dürfen wiederholt werden.

Jede Option hat eine Kurzform. Einbuchstabige lassen sich bündeln und nehmen
ihren Wert direkt: `sandbox-ai claude -Dn -w~/src/app` ist
`--dangerously-skip-permissions --dry-run --workspace ~/src/app`.
Zweibuchstabige wie `-gl` (`--allow-gitlab`) sind eigene Optionen, keine zwei
gebündelten Buchstaben. Auch Projektdateien und MCP-Definitionen dürfen
Kurzformen enthalten. Die anderen Befehle haben ebenfalls Kurzformen (`-V`
Version, `-j` JSON, `-y` Ja, `-b` Backend; siehe deren `--help`).

### Die wichtigsten Optionen

| Option | Zweck |
|---|---|
| `-w`, `--workspace DIR` | Projekt unter `/work` (Standard: aktuelles Verzeichnis); auch ein Ordner eines anderen Rechners (`sshfs://`, `nfs://`, `smb://`) |
| `-mo`, `--mode MODE` | [Sicherheitsmodus](security.md#sicherheitsmodi): `lax`, `low`, `medium`, `high` oder `paranoid` (Vorgabe: der der Projektdatei, sonst Ihrer Standards, sonst `medium`; nie unter dem `min_mode` des Administrators); Optionen dürfen ihn nur enger machen, in `high` und `paranoid` wird eine, die ihn weitet, abgelehnt |
| `-ml`, `--mode-at-least MODE` | Eine Untergrenze: der Modus MODE nur, wenn er strenger ist als der aus den Vorgaben des Projekts oder Ihren (das `--mode` eines Presets, die sandbox-ai-Presets der App) |
| `-ps`, `--preset NAME`, `-pv`, `--preset-value SCHLÜSSEL=WERT` | Von einem [Preset](start.md#presets) aus starten (`sandbox-ai presets list`): seine Optionen, MCP-Server, sein Regelwerk und seine erste Aufgabe, die Befehlszeile hat Vorrang; ein Wert, nach dem es fragt (mehrfach) |
| `-N`, `--name NAME`, `-nkp`, `--no-keep` | Den Start benennen (Vorgabe: ein Codename wie `brisk-otter-lantern`); sein HOME am Ende verwerfen statt aufbewahren |
| `-s`, `--session NAME` | Eine aufbewahrte, benannte Sitzung (die ältere Form von `--name`); Verwaltung mit `sandbox-ai list\|attach\|pause\|resume\|stop\|delete` |
| `-D`, `--dangerously-skip-permissions` | Agent ohne Rückfragen; die Sandbox bleibt in Kraft |
| `-g`, `--allow-github`, `-y`, `--allow-pypi`, `-A`, `--allow-host HOST` | HTTPS-Ziele öffnen (TCP/443): ein Host-Set (GitHub, PyPI) oder einzelne Hostnamen |
| `-P`, `--allow-host-port PORT` | Podman: Dienst am Loopback des Hosts erreichen, etwa einen lokalen Git-Server |
| `-ge`, `--git-token-env URL=NAME`, `-gf`, `--git-token-file URL=DATEI`, `-I`, `--git-identity` | Aus der Sandbox per HTTP(S) pushen, auch nach github.com |
| `-p`, `--profile development` | Anbieter, PyPI, GitHub und die APIs von OpenAI und Anthropic (die anderen Profile: `frontier`, `dns`, `egress-all`, `offline`) |
| `-S`, `--state-dir DIR` | Ein eigenes Sandbox-HOME, zwischen Läufen behalten |
| `-o`, `--offline`, `-E`, `--egress-all-allow` | Gar kein Netz / jedes ausgehende Ziel |
| `-gu`, `--gui`, `-gv`, `--gui-vnc DIR` | Virtuelles Display für GUI-Programme und Browser |
| `-l`, `--log-dir DIR` | Blockierte Verbindungen und Dateizugriffe dort protokollieren (ohne: das Verbindungslog in `~/.local/state/sandbox-ai/logs/PROJEKT-HASH`, Dateizugriffe nicht) |
| `-n`, `--dry-run`, `-pb`, `--probe` | Plan zeigen / Isolation ohne Agent prüfen |
| `-fx`, `--fix`, `-fo`, `--fix-only ID`, `-fp`, `--fix-plan` | Was dem Start fehlt: zuerst ohne Rückfrage erledigen / nur die genannten Korrekturen / den Plan als JSON ausgeben ([angeboten, nicht nur abgelehnt](start.md#was-einem-start-fehlt-angeboten-nicht-nur-abgelehnt)) |

### Backend und Image

| Option | Bedeutung |
|---|---|
| `-b`, `--backend podman\|bwrap` | Sandbox-Backend (Standard: `podman`) |
| `-i`, `--image IMAGE` | Fertiges Podman-Image (Standard: `localhost/<agent>-sandbox:latest`); wird nie implizit gezogen |
| `-iv`, `--image-variant NAME` | Ihre Image-Variante NAME dieses Agenten (`sandbox-ai images new NAME --from AGENT`): `localhost/<agent>-sandbox-NAME:latest`; eine Variante, die nur ein anderer Agent hat, wird auch für diesen angelegt und beim Start gebaut; nur Podman, nicht mit `--image` |
| `-sv`, `--service NAME[:SCHLÜSSEL=WERT,...]` | Eines Ihrer Images (`sandbox-ai images pull\|build-image`) als Service neben dem Agenten, im Pod der Sandbox hinter ihrer Firewall und ihrem Proxy, erreichbar unter `localhost:PORT` (und unter seinem Namen: `NAME:PORT`); ungeprüft; wiederholbar; `device=` gibt ihm ein Gerät des Rechners, das der Agent nicht bekommt; von sandbox-ai selbst: `android-emulator` (der Android-Emulator mit `/dev/kvm` nur für sich), `adb` (ein adb-Server für ein USB-Gerät) ([eigene Images](install.md#eigene-images-services-neben-dem-agenten-basis-von-varianten)) |
| `-ct`, `--nested-containers` | Der Agent startet selbst Container (Podman, Buildah, `unshare -rn`) als root eines eigenen User-Namespace; ihre Verbindungen gehen durch Firewall und Proxy der Sandbox; schwächt die Isolation ([Container in der Sandbox](security.md#container-in-der-sandbox)) |
| `-pu`, `--podman-url URL` | URL des Podman-Dienstes, z. B. `unix:///example/podman.sock` |
| `-B`, `--binary PFAD` | Agent-Programm (Host-Pfad bei bwrap, Image-Pfad bei Podman) |
| `-rt`, `--runtime DIR` | bwrap: Laufzeitverzeichnis schreibgeschützt am selben Pfad einblenden; mehrfach |
| `-tc`, `--toolchain NAME[@VERSION]` | Eine Toolchain aus dem Lager (`sandbox-ai toolchain add NAME`) nur lesbar unter `/opt/toolchains/NAME` einhängen, ihre Befehle im PATH des Agenten, ihre Registrys geöffnet (nicht in den Modi `high` und `paranoid`); mehrfach. `NAME` ist die neueste im Lager, `NAME@VERSION` diese Version oder die neueste, die so beginnt (`jdk@17`, `python@3.12`); je Sandbox eine Version einer Toolchain. Siehe [Toolchains](environment.md#toolchains-bauwerkzeuge-zum-einhängen) |
| `-to`, `--toolchain-offline` | Die Toolchains einhängen, ihre Paket-Registrys (crates.io, Maven Central ...) aber geschlossen halten: Ein Build nimmt nur die Pakete, die das Projekt schon hat |

Siehe [Agent starten](start.md#agent-starten) und [Voraussetzungen](install.md#voraussetzungen).

### Workspaces und Mounts

| Option | Bedeutung |
|---|---|
| `-w`, `--workspace DIR[,DIR...]` | Erstes Verzeichnis unter `/work`, weitere unter `/workspaces/<name>`; ein Ordner eines anderen Rechners: `sshfs://[USER@]HOST[:PORT]/PFAD`, `nfs://SERVER/EXPORT[/PFAD]`, `smb://[USER@]SERVER/FREIGABE[/PFAD][?secret=NAME]`, für den Lauf auf diesem Host eingehängt; mehrfach |
| `-W`, `--workspace-ro` | Alle Workspaces schreibgeschützt einbinden |
| `-hf`, `--hide GLOB` | Eine leere schreibgeschützte Datei über jede Workspace-Datei, die GLOB trifft (`.env`, `*.pem`); wiederholbar |
| `-m`, `--mount SRC:DEST:ro\|rw` | Zusätzlicher Mount; `DEST` unter `/work`, `/mnt` oder `/opt`; `SRC` darf ein Ordner eines anderen Rechners sein (`sshfs://`, `nfs://`, `smb://`); mehrfach |
| `-ncp`, `--no-checkpoint` | Kein Sicherungspunkt der Workspaces, wenn dieser Start beginnt |
| `-ce`, `--checkpoint-every MINUTES` | Während des Laufs alle MINUTES einen Sicherungspunkt, wenn sich etwas geändert hat |
| `-cm`, `--checkpoint-mounts` | Die Sicherungspunkte enthalten auch die rw-`--mount`-Ordner |

Siehe [Workspaces und Mounts](workspace.md#workspaces-und-mounts).

### Anmeldung, Zustand und Umgebung

| Option | Bedeutung |
|---|---|
| `-ca`, `--copy-auth` | Kopie der Anmeldedateien dieses Agenten verlangen (Login-Speicher, sonst Host); ohne die Option: kopiert, wenn vorhanden und das Sandbox-HOME noch kein Login hat |
| `-na`, `--no-auth` | Keine Anmeldedaten des Hosts kopieren |
| `-af`, `--auth-file DATEI` | Diese JSON-Datei an den Standard-Anmeldepfad des Agenten kopieren |
| `-as`, `--auth-from-session NAME` | Das Login der Sitzung NAME (derselbe Agent, laufend oder mit aufbewahrtem HOME) in diese Sandbox kopieren; warnt vor rotierenden Refresh-Tokens; eine Erneuerung geht nur in das aufbewahrte HOME von NAME zurück, wenn NAME nicht läuft ([Logins der Sitzungen](workspace.md#logins-der-sitzungen-aus-einer-sitzung-in-den-login-speicher-oder-einen-neuen-start)) |
| `-ic`, `--import-codex-auth DATEI` | Nur OpenCode: eine Codex-ChatGPT-`auth.json` als private OAuth-Kopie importieren |
| `-cp`, `--copy SRC:ZIEL_RELATIV_ZU_HOME` | Einzelne Konfigurations- oder Anmeldedatei ins Sandbox-HOME kopieren; mehrfach |
| `-S`, `--state-dir DIR` | Privates, dauerhaftes Sandbox-HOME (Modus 0700), Ihr eigenes; ohne die Option bewahrt der Start sein HOME im eigenen Verzeichnis auf (`--no-keep`: nach dem Ende gelöscht) |
| `-e`, `--env NAME` | Eine Host-Variable nur an den Agenten geben; Werte werden nie ausgegeben; mehrfach |
| `-se`, `--secret-env NAME[=GEHEIMNIS]` | Der Agent bekommt NAME mit dem Wert eines gespeicherten Geheimnisses (Standard: das Geheimnis NAME); mehrfach ([Geheimnisse](security.md#geheimnisse)) |
| `-id`, `--identity NAME` | Als [Identität](network.md#identitäten-sandbox-ai-identities---identity) arbeiten: ihr Commit-Name und ihre Adresse, ihre Git- und Publish-Logins statt der von default |
| `-pl`, `--publish ART[,ART]` | Mit Ihren [Publish-Logins](network.md#veröffentlichen-in-registries-und-forges-sandbox-ai-publish-logins---publish) veröffentlichen (npm, pypi, testpypi, crates, gitlab, github): öffnet ihre Hosts, Platzhalter für die Werkzeuge, Tokens fügt der Proxy ein, jede Veröffentlichung wird erfragt; mehrfach |
| `-mm`, `--model MODELL` | Das Modell des Agenten: Alias von Claude Code (`fable`, `opus`, `sonnet`, `haiku`) oder voller Name, Modell von Codex, `anbieter/modell` von OpenCode; die bekannten jedes Agenten: `sandbox-ai models` (jedes andere wird so weitergegeben); mit `--llm` ist das Modell `--llm NAME:MODELL` |
| `-ef`, `--effort STUFE` | Wie gründlich der Agent denkt: Claude Code `low`, `medium`, `high`, `xhigh`, `max` (`--effort`); Codex `none`, `minimal` … `xhigh`, `max`, `ultra` (`model_reasoning_effort`); Hermes `none` … `max`; Qwen Code `none`, `low` … `max`; Goose `off`, `low` … `max`; OpenHands `none`, `low` … `xhigh`; nanobot `none`, `low` … `max`; Pi `off`, `minimal` … `max` (sein `--thinking`); ein aufgeführtes Modell nimmt nur seine eigenen Stufen (`sandbox-ai models`); OpenCode, OpenCode 2, DSH und Letta Code stellen es pro Modell in ihrer eigenen Konfiguration ein (`--effort` wird für sie abgelehnt) |
| `-sk`, `--show-thinking on\|off` | Den Denkprozess des Modells im Terminal des Agenten zeigen, über den eigenen Schalter des Agenten: Claude Code `showThinkingSummaries` (`--settings`, Vorgabe aus), Codex `hide_agent_reasoning` und `show_raw_agent_reasoning` (Vorgabe: Zusammenfassungen sichtbar), OpenCode `thinking_mode` in `~/.local/state/opencode/kv.json` (Vorgabe verborgen), Hermes `display.show_reasoning` (Vorgabe sichtbar), DSH der Chat von sandbox-ai (`/thinking` darin; Vorgabe sichtbar), Goose `GOOSE_CLI_SHOW_THINKING` (Vorgabe verborgen), OpenCode 2 `session.thinking` und `mini.thinking` in `~/.config/opencode/cli.json` (Vorgabe verborgen), Pi `hideThinkingBlock` in `~/.pi/agent/settings.json` (Vorgabe sichtbar), nanobot `channels.showReasoning` (Vorgabe sichtbar); Vorgabe: die des Agenten. Abgelehnt für Qwen Code (Strg+O klappt den Denkprozess auf), OpenHands (ein Klick auf Thinking klappt ihn auf) und Letta Code (Strg+T klappt ihn auf), die keine solche Einstellung haben |
| `-ky`, `--api-key HOST=NAME[=GEHEIMNIS]` | Der Agent bekommt NAME mit einem Platzhalter; der Proxy setzt das gespeicherte Geheimnis erst auf der Leitung ein, nur in einen Anmelde-Header von HTTPS an HOST; öffnet HOST; mehrfach ([Geheimnisse](security.md#geheimnisse)) |

Siehe [Anmeldung und Zustand](workspace.md#anmeldung-und-zustand).

### Kits, Projekt-Memory und Plugins

| Option | Bedeutung |
|---|---|
| `-k`, `--kit NAME` | Zusätzlich das Kit `~/.local/share/sandbox-ai/kits/NAME/AGENT`, sonst das eingebaute Kit NAME von sandbox-ai (`egm` und `hallmark-hook`, nur Claude; die [Skills von Dritten](workspace.md#skills-von-dritten-eingebaute-kits-für-jeden-agenten) `hallmark`, `superpowers`, `playwright-skill`, `hyperframes`, `security-audit`, `design-system`, `ffuf`, `tdd`, `bughunter`); wiederholbar |
| `-K`, `--kit-dir DIR` | Zusätzlich das Kit in `DIR/AGENT`; wiederholbar |
| `-ks`, `--skip-kit NAME` | Ohne eines der Kits, die jeder Start bekommt: `superpowers`, `security-audit` oder `hallmark`; wiederholbar |
| `-nk`, `--no-default-kit` | Ohne das Standard-Kit `~/.local/share/sandbox-ai/home/AGENT`, den eingebauten Skill `sandbox-ai` und die Kits, die jeder Start bekommt (`superpowers`, `security-audit`, `hallmark`) |
| `-nm`, `--no-memory` | Kein Projekt-Memory (Memory-Datei und Claudes Auto-Memory werden weder geladen noch behalten) |
| `-np`, `--no-plugins` | Keine Plugins aus dem Plugin-Store (Claude) bzw. den Kits (OpenCode); ein wiederverwendetes Claude-HOME verliert die Plugin-Einstellungen früherer Läufe |

Siehe [Kits, Projekt-Memory und Plugins](workspace.md#kits-projekt-memory-und-plugins).

### Netzwerk

| Option | Bedeutung |
|---|---|
| `-p`, `--profile NAME` | `development`, `frontier`, `dns`, `egress-all` oder `offline`; mehrfach |
| `-f`, `--frontier` | Zusätzlich API- und Anmelde-Hosts von OpenAI und Anthropic (TCP/443) |
| `-nd`, `--no-provider-defaults` | Standard-Hosts des Agenten weglassen |
| `-y`, `--allow-pypi`, `-g`, `--allow-github`, `-gl`, `--allow-gitlab`, `-ak`, `--allow-kernel-org`, `-dd`, `--allow-duckduckgo`, `-an`, `--allow-npm` | Host-Sets: je eine feste Menge von Namen (TCP/443); eine Vorlage (`--preset`) ist das Muster eines Starts |
| `-A`, `--allow-host HOST` | Hostnamen pinnen und TCP/443 erlauben; einer oder mehrere, durch Kommas oder Leerzeichen getrennt; mehrfach |
| `-ad`, `--allow-domain DOMAIN` | DOMAIN und jeder Name darunter: `--allow-host DOMAIN --allow-host '*.DOMAIN'` in einem, dieselben Prüfungen (kein öffentliches Suffix, kein Hosting-Dienst); einer oder mehrere, durch Kommas oder Leerzeichen getrennt; mehrfach |
| `-sw`, `--allow-shared-wildcard '*.DOMAIN'` | Eine Host-Wildcard unter einem geteilten Dienst, bei dem jeder einen Namen mieten kann (`*.blob.core.windows.net`), Ihre Bestätigung dieses Risikos; abgelehnt in high und paranoid und wo die Policy es verbietet, `*.com` und `*.co.uk` immer; einer oder mehrere, durch Kommas oder Leerzeichen getrennt; mehrfach |
| `-ys`, `--yes` | Die Risikofrage des Starts (eine Wildcard unter einem geteilten Dienst, mit `--allow-host` angegeben) mit Ja beantworten, für Skripte |
| `-a`, `--allow-net IP_ODER_CIDR`, `--allow IP_ODER_CIDR` | Jeder Port und jedes Protokoll einer Adresse oder eines Netzes (`--allow`: sein älterer Name); einer oder mehrere, durch Kommas oder Leerzeichen getrennt; mehrfach |
| `-t`, `--allow-tcp IP:PORT` | Genau ein TCP-Port auf einer Adresse (IPv6: `[ADDR]:PORT`); einer oder mehrere, durch Kommas oder Leerzeichen getrennt; mehrfach |
| `-P`, `--allow-host-port PORT` | Podman: `127.0.0.1:PORT` in der Sandbox erreicht denselben Port am Host-Loopback; einer oder mehrere, durch Kommas oder Leerzeichen getrennt; mehrfach |
| `-R`, `--dns` | Echtes DNS über `1.1.1.1` und `8.8.8.8` (UDP/TCP 53 nur zu diesen) |
| `-ns`, `--nameserver IP` | Stattdessen diesen Resolver nutzen; impliziert `--dns`; einer oder mehrere, durch Kommas oder Leerzeichen getrennt; mehrfach |
| `-E`, `--egress-all-allow` | Jedes ausgehende Ziel erlauben; impliziert `--dns`; eingehend bleibt zu |
| `-o`, `--offline` | Kein Netz nach außen, auch nicht zum Anbieter |
| `-sn`, `--subnet CIDR` | Das eigene IPv4-Netz der Sandbox (pasta, slirp4netns): ein privates `/8` bis `/25`; die Sandbox `.100`, Gateway `.2`, DNS-Weiterleitung `.3` (Vorgabe: Ihre Standards, die Richtlinie, sonst die Adresse des Hosts mit Podman, `10.0.2.0/24` mit bwrap) |
| `-s6`, `--subnet6 CIDR` | Podman: das eigene IPv6-`/64` der Sandbox in `fc00::/7`; die Sandbox `::100`, Gateway `::2` |
| `-nw`, `--network NAME`, `-ip`, `--ip IP`, `-i6`, `--ip6 IP` | Podman: vorhandenes privates Netz und feste Adressen |
| `-vp`, `--vpn PROFIL` | Podman: das VPN-Profil vorschalten, mit Kill Switch und Prüfungen (siehe [VPN](network.md#vpn)) |
| `-vc`, `--vpn-check stop\|warn` | Was eine fehlgeschlagene VPN-Prüfung bewirkt (Standard: `stop`) |
| `-vb`, `--vpn-bypass-host-ports` | Mit einem Tor-Profil: die Loopback-Ports des Hosts, die der Start nennt (`--allow-host-port`, ein `--llm`- oder Git-Server auf diesem Host), an Tor vorbei; ohne die Option abgelehnt ([nichts an Tor vorbei](network.md#nichts-an-tor-vorbei)) |
| `-vt`, `--vpn-bypass-tcp ADRESSE:PORT` | Mit einem Tor-Profil: genau diese IPv4-Adresse und diesen TCP-Port Ihres lokalen Netzes an Tor vorbei (ein Modellserver auf einem anderen Rechner), durch den Verbindungs-Proxy; einer oder mehrere, durch Kommas oder Leerzeichen getrennt; mehrfach |
| `-X`, `--no-proxy` | Kein Verbindungs-Proxy: kein Verbindungslog, Pushes prüfen nur die Hooks |
| `-x`, `--no-inspect HOST` | TLS zu HOST (oder `*.DOMAIN`) ungeöffnet durchreichen; einer oder mehrere, durch Kommas oder Leerzeichen getrennt; mehrfach |
| `-ah`, `--allow-http 'HOST METHODEN PFAD'` | Nur passende Anfragen erreichen HOST (oder `*.DOMAIN`); mehrfach |
| `-ru`, `--rules DATEI` | Ein [Regelwerk](approvals.md#regelwerke): erlauben, erfragen oder verbieten je HTTP-Anfrage und je Aufruf eines MCP-Werkzeugs; außerhalb aller Workspaces; mehrfach |
| `-Q`, `--ask on\|off\|allow` | Nachfragen bei allem, was die Optionen nicht erlauben; ohne Antwort in der Zeit (`--ask-timeout`): dieser Versuch scheitert, die Frage bleibt offen und ihre Antwort zählt für den nächsten Versuch (Standard: `on`); `off`: ohne Frage abweisen; `allow`: nichts fragen, jede Frage sofort erlauben, jede verzeichnet ([Rückfragen](approvals.md#rückfragen-und-browser-anfragen)) |
| `-at`, `--ask-timeout SEKUNDEN` | Wie lange eine Anfrage auf die Antwort zu ihrer Frage wartet, 5-3600 (Standard: `ask_timeout` Ihrer Vorgaben, sonst 60); danach scheitert dieser Versuch und die Frage bleibt offen ([Rückfragen](approvals.md#rückfragen-und-browser-anfragen)) |
| `-cn`, `--canaries KATEGORIEN` | [Köderdateien](security.md#köderdateien-canaries): `credentials` und `home` (Standard), `workspace`, durch Kommas getrennt, oder `all` |
| `-nn`, `--no-canaries` | Ohne Köderdateien starten (falsche Zugangsdaten, die Alarm schlagen, wenn der Agent eine öffnet oder sendet) |
| `-dl`, `--dns-lists ID[,ID]` | Diese [DNS-Sperrlisten](network.md#dns-sperrlisten) erzwingt der Lauf statt der angehakten (`sandbox-ai dns-lists catalog`); ein Name darauf bekommt keine Adresse und keine Verbindung; mehrfach |
| `-nz`, `--no-dns-lists` | Ohne DNS-Sperrlisten in diesem Lauf, was Sie auch angehakt haben |
| `-ap`, `--allow-package ÖKOSYSTEM:NAME[@VERSION]` | Der [Paketwächter](network.md#paketwächter) lässt dieses Paket in diesem Lauf durch, ohne nach seinem Alter oder einem neuen Namen zu fragen; nie eine bekannt bösartige Version; mehrfach |
| `-ng`, `--no-package-guard` | Ohne den [Paketwächter](network.md#paketwächter); in den Modi `high` und `paranoid` abgewiesen |
| `-dk`, `--decide KATEGORIE=WERT` | Eine Entscheidung für jede Frage einer Art in diesem Lauf ([Paketwächter](network.md#paketwächter)): KATEGORIE `young-packages`, `new-packages` oder `pushes` (`pushes@HOST`, etwa `pushes@github.com`: nur die Pushes und veröffentlichenden Schreibzugriffe zu diesem Host und den Namen darunter, vor `pushes` für sie), WERT `ask` (die Vorgabe), `allow` oder `deny`; jede verzeichnet; nie ein bekannt bösartiges Paket; mehrfach. Die Arten des URL-Wächters ([Proxy-Anfragen, URLs in Anfragen, Relays, Exfiltrationsdienste](network.md#proxy-anfragen-urls-in-anfragen-relays-und-exfiltrationsdienste)) nehmen `ART` oder `ART@HOST` mit eigenen Werten: `proxy-requests` `deny` (Vorgabe), `ask`, `allow-inner` (nur wo der innere Host ohnehin erreichbar ist), `allow`; `embedded-urls` `report`, `ask`, `block`, `allow` (Vorgabe je nach Modus: gemeldet, wo der Host erreichbar ist, gefragt, wo nicht, dort in `high` und `paranoid` gesperrt); `relays` `deny` (Vorgabe), `ask`, `allow`; `exfil` `deny` (Vorgabe), `ask`, `allow`, `allow-oob` (nur die Callback-Dienste); die [Sicherheitstest-Muster](network.md#sicherheitstest-muster-sql-injection-erlaubt-zerstörerisches-sql-nicht) `xss`, `sqli`, `path-traversal`, `command-injection`, `destructive-http`, `destructive-sql` (im Inhalt einer Anfrage nur gesucht, wo eine Entscheidung sie nennt; Vorgabe `off`) nehmen `allow` (nicht gesucht), `report`, `ask`, `block`, danach optional `+except=UNTERREGEL[:ask]` (`sqli`: `destructive-sql`; `command-injection`: `destructive-commands` - die Kategorie geht durch, die Unterregel nicht) und `+allow=LABEL,...` (Labels, die durchgehen, obwohl die Basis fragt oder blockiert), etwa `--decide 'sqli@app.example.org=allow+except=destructive-sql'`; `test-actions` `all` (URLs in Anfragen, Proxy-Anfragen als `allow-inner`, Relays, Callback-Dienste und `xss`, `sqli`, `path-traversal`, `command-injection` als `report` - nicht `exfil`, `destructive-http`, `destructive-sql`), `none` oder eine Liste `ssrf,proxy-requests,relays,oob-callback,exfil,xss,sqli,...` (die Entscheidung der Art ist genauer und gilt vor der Menge). In einer laufenden Sandbox: `sandbox-ai approvals kinds LAUF ART[@HOST]=WERT [--keep]` (`default`: wieder die Vorgabe der Art) |
| `-pf`, `--pentest-profile NAME` | Ein [Pentest-Profil](network.md#pentest-profile) für den Lauf: ein benannter Satz von Entscheidungen je Kategorie, ein Geltungsbereich, eine Ratenbegrenzung je Zielhost und ein Einsatzzeitfenster (eingebaut: `recon-passive`, `web-app-standard`, `web-app-aggressive`, `lab-everything`, `pentest-everything`; Ihre: `approvals profiles list`). Unter Ihrem eigenen `--decide`; auch in einer Projektdatei, einer Vorlage und dem `pentest_profile` Ihrer Voreinstellungen. `-pz`, `--pentest-scope MUSTER` (Namen, `*.Namen`, Adressen, Netze, Bereiche; `none`: jeder Host), `-pq`, `--pentest-rate N` (Anfragen pro Sekunde je Zielhost; `none`), `-pj`, `--pentest-window VON,BIS` (Datum, Uhrzeit, Zeitzone; `none`) ersetzen die des Profils. In einer laufenden Sandbox: `sandbox-ai approvals profile LAUF [NAME] [--scope ...] [--rate ...] [--window ...] [--off] [--dry-run] [--keep]` |
| `-sd`, `--allow-send WAS@HOST` | Der [Geheimniswächter](network.md#geheimniswächter) lässt diese Art von Wert (eine Token-Form wie `github-token`, einen dem Lauf mitgegebenen Wert wie `env:NAME`, oder `*`) in diesem Lauf zu diesem Host (ein Name, `*.DOMAIN` oder `*`); mehrfach; `high` und `paranoid` weisen ein `*` ab |
| `-tm`, `--telemetry STUFE` | [Telemetrie der Agenten](observe.md#telemetrie-der-agenten): immer aus - `off` (Standard), `strict` (auch kein anderer Aufruf, der nicht dem Modell gilt: Plugin-Downloads, Modelllisten, Language-Server; die Vorgabe von `paranoid`); das frühere `on` wird mit einem Hinweis übergangen |

Siehe [Netzwerkregeln](network.md#netzwerkregeln) und [Verbindungs-Proxy](network.md#verbindungs-proxy).

### Git

| Option | Bedeutung |
|---|---|
| `-ge`, `--git-token-env URL=NAME` | Token aus der Host-Variable `NAME` für Git unter `URL` (`http(s)://[USER@]HOST[:PORT]`); Loopback-URLs implizieren `--allow-host-port`, `github.com` `--allow-github` (und setzt `GH_TOKEN`), andere `--allow-host`; mehrfach |
| `-gf`, `--git-token-file URL=DATEI` | Wie `--git-token-env`, Token aus einer privaten Datei (Modus `0600`, außerhalb der Workspaces); mehrfach |
| `-gk`, `--git-token-secret URL=GEHEIMNIS` | Wie `--git-token-env`, das Token ist das Geheimnis GEHEIMNIS aus `sandbox-ai secrets`: nur das Token (eines mit `USER:TOKEN` wird abgelehnt; den Benutzer in die URL schreiben, `https://USER@HOST`); mehrfach |
| `-tp`, `--token-proxy` | Git-Tokens bleiben beim Verbindungs-Proxy, der sie in Git-Anfragen an ihren HTTPS-Server einsetzt; der Agent liest sie nie |
| `-gn`, `--git-logins on\|off` | Ihre [Git-Logins](network.md#git-logins-im-proxy-sandbox-ai-git-logins) im Verbindungs-Proxy (`on`, der Standard), oder ein Start ohne sie |
| `-gc`, `--git-credentials DATEI` | Alle Logins aus `DATEI` (Format von Gits Credential-Store, z. B. `~/.git-credentials`; privat, außerhalb der Workspaces), jeweils mit den Netzwerkregeln von `--git-token-env` |
| `-I`, `--git-identity` | Als globaler `user.name` und `user.email` des Hosts committen |
| `-pc`, `--privacy-check public\|always\|off` | Nach dem Lauf zeigen, was der nächste Push veröffentlichen würde und privat bleiben sollte: bei Workspaces mit öffentlichem Remote (Standard), bei jedem Git-Workspace oder nie; außer bei `off` warnt der `pre-commit`-Hook des Agenten, `pre-push` zu einem öffentlichen Remote verweigert und der Proxy prüft, was der Agent über eine API veröffentlicht |
| `-pr`, `--privacy-rules VERZ` | Eigene Regeln: `VERZ/global.rules.toml` und `VERZ/PROJEKT.rules.toml` (oder `.json`); außerhalb der Workspaces, nie für den Agenten sichtbar; Standard `~/.config/sandbox-ai/privacy`, falls vorhanden |
| `-pw`, `--privacy-writes every\|publish` | Bei welchen Schreibzugriffen eine Datenschutz-Warnung Sie fragt: bei jedem, den der Proxy prüft (`every`, Standard; Ihr Standard `privacy_writes`), oder nur an Veröffentlichungs-Endpunkten (`publish`); blockierende Funde werden in beiden Fällen verweigert; high und paranoid halten `every` ([Was der Agent über eine API veröffentlicht](observe.md#was-der-agent-über-eine-api-veröffentlicht)) |

Siehe [Netzwerkregeln](network.md#netzwerkregeln) (Pushen nach GitHub und auf einen eigenen Git-Server) und
[Datenschutzprüfung vor dem Veröffentlichen](observe.md#datenschutzprüfung-vor-dem-veröffentlichen).

### Agentenverhalten, MCP und LLM-Server

| Option | Bedeutung |
|---|---|
| `-D`, `--dangerously-skip-permissions` | Agent ohne Rückfragen starten |
| `-in`, `--intro` | Dem Agenten sagen, was seine Sandbox hat (der Standard): `/sandbox/session/INTRO.md` listet jeden Ordner, jede Toolchain, jeden MCP-Server, Dienst und jedes Gerät mit Ort und Benutzung, und eine Zeile dort, wo der Agent seine Anweisungen liest, nennt die Datei; siehe [Was der Agent erfährt](workspace.md#was-der-agent-erfaehrt-intromd) |
| `-ni`, `--no-intro` | Ohne Intro starten: keine `INTRO.md`, keine Zeile in den Anweisungen des Agenten (Ihr Standard: `sandbox-ai defaults set agent_intro false`) |
| `-lm`, `--llm NAME[:MODELL[,MODELL...]]` | Den LLM-Server NAME aus `sandbox-ai llm` nutzen (mehrere Modelle: das erste ist das des Agenten, nur diese werden angeboten): öffnet genau seine Adresse und seinen Port, konfiguriert den Agenten, der Schlüssel kommt vom Proxy (der Agent sieht einen Platzhalter); keine Cloud-Anmeldung kopiert; ein mit `--vpn PROFIL` angelegter Server schließt `--vpn PROFIL` ein |
| `-lo`, `--llm-models all\|MODELL[,MODELL...]` | Die Modelle des Servers von `--llm`, die der Agent neben seinem eigenen anbietet (OpenCode `/models`, Qwen Code `/model`, Hermes, Goose und Claude Code `/model`, DSH in seiner Web-Oberfläche, Codex ein Profil je Modell): `all` (Standard) alle, die der Server beim Start auflistet, oder diese; Anfragen für andere lehnt der Proxy ab (auf jedem Pfad des Servers, auch seinen eigenen APIs) |
| `-lv`, `--llm-via PORT` | Der Server von `--llm` liegt auf `127.0.0.1:PORT` dieses Hosts statt unter seiner eigenen Adresse: das Ende eines Tunnels, den die Maschine gemacht hat, die diesen Start gestartet hat (`hosts run HOST --llm-tunnel yes`, die App; siehe [LLM-Server](llm.md#ein-llm-server-fuer-alle-hosts)); `--allow-host-port PORT` kommt dazu, Firewall und Proxy sehen ihn; nur Server mit einfachem http; die Richtlinie kann es verbieten |
| `-L`, `--local-config DATEI` | OpenCode: rein lokale Konfiguration, Cloud-Zugriff abgeschaltet |
| `-M`, `--mcp NAME` | Lokalen MCP-Server in eigener Sandbox anbinden; wird bei Bedarf gestartet; mehrfach |
| `-lp`, `--llm-param SCHLÜSSEL=WERT` | Ein Sampling-Parameter des Modells von `--llm` für diesen Start (`sandbox-ai llm params`: `temperature=0.7`, `top_k=40`, `max_tokens=8192`, `num_ctx=32768` ...; `loop_guard=on\|off\|N`), vom Verbindungs-Proxy nur in die Anfragen an diesen Server gesetzt; mehrfach |
| `-lw`, `--llm-tools all\|core\|TOOL[,TOOL...]` | Die eigenen Tools von Claude Code, die der Verbindungs-Proxy in seinen Anfragen an den Server von `--llm` lässt: `core` (die Vorgabe) Bash, Read, Edit, Write, Glob, Grep, TodoWrite (der Rest ist, was lokale Modelle nie benutzt haben, ~10.000 Tokens pro Anfrage), `all` jedes Tool, `core,TOOL` fügt welche hinzu, `TOOL,TOOL` nennt sie genau; jedes MCP-Tool bleibt; vor dem `tools` eines Modellprofils; ein Aufruf eines weggelassenen Tools bekommt einen klaren Fehler |
| `-nl`, `--no-llm-profile` | Das Modell × Harness-Profil des Modells von `--llm` in diesem Agenten nicht anwenden (`sandbox-ai llm profiles`; sonst unter Ihren eigenen Werten angewendet und beim Start genannt) |
| `-uc`, `--use-case NAME` | Der Einsatzzweck dieses Starts (`sandbox-ai llm recommend` listet sie): mit `--llm SERVER` wählt er das Modell des Servers, das für ihn in diesem Agenten am besten war (was geladen ist, was passt), und seine Einstellungen für dieses Modell kommen über das Modellprofil, unter Ihre; ein Modell, das `--llm` nennt, bleibt |
| `-sy`, `--ssh-key NAME` | Ein SSH-Schlüssel, den der Agent nie sieht ([`sandbox-ai ssh-keys add`](mcp.md#ssh-schlüssel-die-der-agent-nie-sieht-sandbox-ai-ssh-keys)): sein MCP-Server, ein eigener Container, der nur die Ziele des Schlüssels erreicht und den Schlüssel im Speicher hält, gibt dem Agenten die Werkzeuge `ssh_exec`, `ssh_upload`, `ssh_download`, `ssh_list`, `ssh_targets` und `ssh_pin_host`; was nur liest, läuft sofort, der Rest wird erfragt, jeder Aufruf wird protokolliert, ein abgelehnter ist ein Beweis; im Modus `paranoid` abgelehnt; sein Image einmal bauen: `sandbox-ai build ssh`; wiederholbar |
| `-mx`, `--mcp-limits NAME:memory=GRÖSSE,cpus=N,pids=N,tmp=GRÖSSE` | Andere Limits für den `--mcp`-Server NAME in diesem Start (jeder Schlüssel optional; die des Servers sind der Default): eine eigene Instanz mit ihnen, geteilt mit den Starts, die dieselben verlangen; mehrfach |
| `-ms`, `--mcp-service NAME:VAR=SERVICE:PORT` | Verbindet den `--mcp`-Image-Server NAME mit dem Port PORT des `--service` SERVICE dieses Starts und sonst nichts davon: `VAR=127.0.0.1:PORT` in seinem Container (z. B. `frida:FRIDA_ADB_SERVER=android-emulator:5039`); eine Verbindung je Server, in einer Instanz nur dieses Laufs, daneben nur seine freigegebenen Ziele (in `high` nur die Verbindung); nicht in `paranoid`, nicht hinter einem VPN; ein VAR, das Sie setzen, gewinnt |
| `-mv`, `--mcp-env NAME:VAR=WERT\|NAME:VAR@GEHEIMNIS` | Eine Variable des `--mcp`-Image-Servers NAME für diesen Start: `VAR=WERT` ein Wert, der kein Geheimnis ist (z. B. `whatweb:ALLOW_PRIVATE_TARGETS=1`; nichts von der Form oder dem Namen eines Geheimnisses), `VAR@GEHEIMNIS` das Geheimnis GEHEIMNIS von `sandbox-ai secrets`; anstelle dessen, was seine Definition zu VAR sagt; eine eigene Instanz, geteilt mit den Starts, die dasselbe angeben; mehrfach |
| `-mt`, `--mcp-mount NAME:ZIEL=HOST[:ro\|rw]` | Ein anderer Host-Ordner für den `--mcp`-Image-Server NAME in diesem Start, an einem ZIEL, das seine Definition schon einbindet (z. B. `engram:/data=~/brains/app:rw`, ein Gedächtnis je Projekt): nie ein neues Ziel, nie ein schreibgeschütztes beschreibbar; ein beschreibbarer Ordner, den es nicht gibt, wird angelegt, keiner in einem Arbeitsordner; eine eigene Instanz, geteilt mit den Starts, die dieselben Ordner angeben; mehrfach |

Siehe [Agenten ohne Rückfragen](security.md#agenten-ohne-rückfragen),
[LLM-Server](llm.md#llm-server-lokal-und-entfernt) und [Lokale MCP-Server](mcp.md#lokale-mcp-server).

### Sitzungen, tmux und GUI

| Option | Bedeutung |
|---|---|
| `-N`, `--name NAME` | Name dieses Starts (Vorgabe: ein Codename wie `brisk-otter-lantern`); `sandbox-ai list` zeigt ihn, die übrigen Befehle nehmen ihn; abgelehnt, solange ein anderer Start unter ihm läuft oder aufbewahrt ist |
| `-nv`, `--name-style STIL` | Wie ein Start ohne `--name` heißt: `codename` (die Vorgabe) oder `project`, `AGENT-PROJEKT-xxxx` (Vorgabe: `"name_style"` in Ihrer `defaults.json`) |
| `-pn`, `--project-name NAME` | Der PROJEKT-Teil der Namen von `--name-style project` (Vorgabe: der Ordnername des Haupt-Workspace; Schlüssel `"name"` der Projektdatei) |
| `-kp`, `--keep`, `-nkp`, `--no-keep` | HOME, Optionen und Logs beim Ende aufbewahren, damit `sandbox-ai resume NAME` den Start zurückholt (Standard); `--no-keep` verwirft das HOME (passt zu Skripten; Schlüssel `"keep"` der Projektdatei) |
| `-s`, `--session NAME` | Eine aufbewahrte, benannte Sitzung (die ältere Form von `--name`): eine gestoppte dieses Namens kommt zurück |
| `-T`, `--tmux`, `-nt`, `--no-tmux` | tmux in der Sandbox (Fenster `agent` und `shell`) ist im Terminal Standard; `--tmux` besteht darauf, `--no-tmux` schaltet es ab |
| `-gu`, `--gui` | Virtuelles X-Display `:99` (Xvfb) |
| `-gs`, `--gui-screen BxHxTIEFE` | Größe des virtuellen Bildschirms (Standard: `1920x1080x24`) |
| `-gv`, `--gui-vnc DIR` | Impliziert `--gui`; VNC über den Unix-Socket `DIR/vnc.sock` |
| `-gw`, `--gui-wayland` | Wayland-Socket des Hosts freigeben (schwächt die Isolation) |
| `-bw`, `--browser [chromium\|firefox\|torbrowser]` | Podman: ein Browser in einem eigenen Container neben dem Agenten, in seinem Netz (Firewall, Proxy, Rückfragen, Notaus, VPN oder Tor); seine Anzeige nur auf einem Unix-Socket für den Knopf Browser der App; standardmäßig Chromium; Image: `sandbox-ai build browser` ([der eigene Browser der Sandbox](environment.md#der-eigene-browser-der-sandbox---browser)); `torbrowser`: der Tor Browser, nur mit einem Tor-Profil, am Verbindungs-Proxy vorbei ([Tor Browser](environment.md#tor-browser---browser-torbrowser)) |
| `-bc`, `--browser-control human\|agent\|both` | Wer `--browser` steuert: Sie (Standard), der Agent (auf `127.0.0.1:9222` im Pod: Chromiums DevTools; Firefox und Tor Browser: WebDriver BiDi und der MCP-Server `sandbox-browser`) oder beide |
| `-bp`, `--browser-profile fresh\|session\|VERZ` | Das Profil des Browsers: bei jedem Start neu (Standard), mit der Sitzung behalten oder ein Ordner von Ihnen |
| `-bt`, `--browser-tor-security standard\|safer\|safest` | Die Sicherheitsstufe des Tor Browsers (Standard `safer`) |
| `-au`, `--audio virtual` | PulseAudio mit einer Null-Senke in der Sandbox (aufnehmen, was abgespielt wird); nichts erreicht Ihre Soundkarte oder Mikrofone; braucht PulseAudio im Image (`sandbox-ai images recipe media`) |

Siehe [Jeder Start](sessions.md#jeder-start-namen-lösen-aufbewahren-fortsetzen), [tmux](sessions.md#tmux-modus)
und [GUI](environment.md#gui-programme-und-browser).

### Andere Agenten, Cairn und ARTEX

| Option | Bedeutung |
|---|---|
| `-wa`, `--with AGENT[,AGENT...]` | Weitere Agenten in derselben Sandbox, die dieser aus der Shell in ihrem One-Shot-Modus aufruft; jeder bringt sein Login, die Hosts seines Anbieters, seine verwaltete Konfiguration und seine Regeln mit; jeder auch in einem eigenen Terminal (`sandbox-ai attach NAME --agent AGENT`; ein Tab in der App); braucht das Team-Image mit ihm (`sandbox-ai build team --with AGENT`, vom Start gebaut, wenn es fehlt) ([andere Agenten in derselben Sandbox](mcp.md#andere-agenten-in-derselben-sandbox)) |
| `-wt`, `--no-companion-tabs` | Die Agenten `--with` bekommen kein eigenes Terminal: nur der Agent ruft sie auf, in ihrem One-Shot-Modus (wie vor 0.2.53) |
| `-hl`, `--helper AGENT` | Ein anderer Agent als Helfer dieses Agenten: ein MCP-Server in einer eigenen Sandbox auf dem Haupt-Workspace dieses Laufs, beauftragt mit seinem Werkzeug `ask` ([ein anderer Agent als Helfer](mcp.md#ein-anderer-agent-als-helfer)) |
| `-he`, `--hermes-enable`, `-qe`, `--qwen-enable`, `-gx`, `--goose-enable`, `-ox`, `--openhands-enable`, `-nb`, `--nanobot-enable`, `-lx`, `--letta-enable`, `-oe`, `--opencode2-enable`, `-px`, `--pi-enable` `FEATURE[,FEATURE...]` | Nur dieser Agent (auch einer, der mit `--with` daneben startet): einen Teil wieder einschalten, den eine Sandbox abschaltet, jeder nur mit seinen eigenen Hosts (die Features: der Abschnitt des Agenten, etwa [Hermes Agent](start.md#hermes-agent), [Pi](start.md#pi)); Telemetrie ist nie eines |
| `-cr`, `--cairn` | Podman: [Cairns Brett](start.md#cairn-ein-brett-für-mehrere-agenten-experimentell) in einem eigenen Container neben dem Agenten, in dessen Netz (`http://127.0.0.1:8000` im Pod); die Agenten der Sitzung sind seine Worker; Image: `sandbox-ai build cairn` |
| `-cw`, `--cairn-workers AGENT[=MODELL],...` | Welche Agenten der Sitzung für `--cairn` arbeiten (Vorgabe: jeder, den sie hat, der am besten unterstützte zuerst), jeder auf Wunsch mit eigenem Modell (`sandbox-ai cairn workers`) |
| `-co`, `--cairn-origin TEXT`, `-cg`, `--cairn-goal TEXT`, `-ch`, `--cairn-hint TEXT` | Cairns Projekt: was gegeben ist (Ziel, Umfang), was als erledigt gilt, der erste Hinweis; mit einem Ziel wird das Projekt beim Start angelegt |
| `-cb`, `--cairn-board fresh\|session` | Cairns Datenbank: neu bei jedem Start (Vorgabe) oder mit der Sitzung behalten |
| `-ax`, `--artex` | Podman: [ARTEX](start.md#artex-eine-ki-pentest-plattform-neben-dem-agenten) in einem eigenen Container neben dem Agenten, seine Ziele nur, was die Freigabeliste öffnet, seine Konsole an `127.0.0.1` dieses Rechners weitergeleitet (`sandbox-ai artex console`); Image: `sandbox-ai build artex` |
| `-xd`, `--artex-data fresh\|session` | Die Daten von ARTEX: neu bei jedem Start (Vorgabe) oder mit der Sitzung behalten |
| `-xp`, `--artex-port PORT` | Der Port von `127.0.0.1` dieses Rechners, an den seine Konsole weitergeleitet wird (Vorgabe: 8787 oder der nächste freie) |

### Hardware

| Option | Bedeutung |
|---|---|
| `-d`, `--device PFAD\|usb:VID:PID[:SERIENNUMMER]` | Ein Gerät des Hosts an den Agenten geben: zeichenorientiertes Gerät unter `/dev`, `/dev/bus/usb`, `/dev/dri`, `/dev/snd` als Ganzes, oder ein USB-Gerät über seine IDs (nach dem Neuanstecken wieder eingehängt); mehrfach (schwächt die Isolation) |
| `-G`, `--gpu nvidia\|dri\|rocm` | Die GPU-Geräte (NVIDIA mit Podman über CDI) |
| `-me`, `--memory GRÖSSE`, `-cu`, `--cpus N`, `-pi`, `--pids N` | Ressourcenlimits (Standard `8g`, die Hälfte der CPUs, `4096`; `none` für keines; [Limits](security.md#ressourcenlimits)) |
| `-ts`, `--tmp-size GRÖSSE` | Größe von `/tmp` und von `/var/tmp`, je (Podman; Standard und höchstens: die Hälfte des Speicherlimits; mit `--memory none` ein Viertel des Speichers des Hosts) |

Siehe [Hardware](environment.md#hardware-geräte-und-gpus); ein Dienst auf dem Host, erreicht
über `--allow-host-port`, ist sicherer.

### Konfiguration, Logs und Prüfungen

| Option | Bedeutung |
|---|---|
| `-c`, `--config DATEI` | Projektkonfiguration (Standard: vertrauenswürdige `.sandbox-ai.json` im Haupt-Workspace) |
| `-nc`, `--no-config` | `.sandbox-ai.json` ignorieren |
| `-l`, `--log-dir DIR` | `egress-denied.jsonl`, `files.jsonl`, `connections-*.jsonl` und `activity.jsonl` dorthin schreiben (für den Agenten unsichtbar); Verbindungslog und Aktivität sonst in `~/.local/state/sandbox-ai/logs/PROJEKT-HASH` |
| `-ld`, `--log-debug` | Mehr über Abgewiesenes festhalten: Bodies, das TLS-ClientHello, alle Vorfahren und Sockets des Prozesses; Zugangsdaten nur mit `redact_activity` geschwärzt |
| `-ra`, `--redact-activity` | Die Einträge dieses Starts schwärzen (Verbindungs-Log, LLM-Verkehr, MCP-Aufrufe, Prozesse, Aktivität): Token-Formen, Werte unter Schlüsselnamen wie `api_key` oder `session_id`, Anmelde-Header. Ihr Standard `redact_activity`; ohne ihn aus. Mit ihm werden auch die Schlüssel des Proxys, die Geheimnisse des Starts und die Canary-Token maskiert; aus, bleiben sie, wie gesendet; [siehe](observe.md#schwärzung-der-einträge) |
| `-nr`, `--no-redact-activity` | In den Einträgen dieses Starts behalten, was der Agent gesendet und empfangen hat (der Standard; gegen einen Standard `redact_activity true`) |
| `-lt`, `--llm-traffic llm\|all\|off` | Was das LLM-Verkehrsprotokoll aufzeichnet: `llm` (Vorgabe) die Anfragen an den Server von `--llm`, `all` auch die an den Cloud-Anbieter des Agenten (das ganze Gespräch), `off` nichts; `llm_traffic` in der Defaults-Datei; `all` nicht aus einer Projektdatei |
| `-ll`, `--llm-traffic-limit MIB` | Höchstens so viel hält der Eintrag einer Anfrage, 1 bis 64 MiB (Vorgabe 4); ein größerer wird gekürzt und als gekürzt markiert |
| `-bu`, `--budget USD` | Was die Modellanfragen dieses Laufs höchstens kosten dürfen (vom Proxy bepreist); bei 80 % werden Sie benachrichtigt, bei 100 % wird seine nächste Anfrage an einen Anbieter abgelehnt, bis `sandbox-ai spend raise`; `"budget"` in den Vorgaben oder der Projektdatei ([Kostengrenzen](approvals.md#kostengrenzen-sandbox-ai-spend---budget)) |
| `-n`, `--dry-run` | Plan ausgeben; kein DNS, kein Lesen von Anmeldedaten, keine Kopien, Pods oder Prozesse |
| `-fx`, `--fix` | Was diesem Start fehlt und sandbox-ai bereitstellen kann (sein Image, ein MCP-Server, eine Toolchain, eine Identität, ein Kit), wird zuerst erledigt, ohne Rückfrage, dann startet er; nie, was der Sicherheitsmodus ablehnt, nie ein Befehl, der root braucht; von einer Sitzung nicht behalten, in einer Projektkonfiguration nicht erlaubt |
| `-fo`, `--fix-only ID` | Wie `--fix`, aber genau diese Korrekturen (ihre IDs, wie `--fix-plan` sie nennt: `image:...`, `mcp:jadx`); wiederholbar oder mit Kommas getrennt; was dem Start sonst fehlt, wird abgelehnt |
| `-fp`, `--fix-plan` | Als JSON ausgeben, was diesem Start fehlt und was es jeweils behebt (Befehle, Dauer, unsigniert oder sicherheitsrelevant, was der Sicherheitsmodus nicht zulässt); nichts wird angelegt oder gestartet |
| `-pb`, `--probe` | Beide Sandbox-Schichten und die Firewall prüfen, dann ohne Agent beenden |
| `-h`, `--help` | Vollständige Hilfe |
| `-V`, `--version` | Version (jeder Befehl hat sie) |

Siehe [Projektkonfiguration](sessions.md#projektkonfiguration-und-wizard) und
[Logs](observe.md#egress--und-dateizugriffs-logs).

### Hilfsbefehle

| Befehl | Argumente |
|---|---|
| `sandbox-ai BEFEHL …` | ein Befehl für alles Folgende, dazu `doctor`, `logs [VERZ\|--project P] [--json]`, `update [--check]`, `version` |
| `sandbox-ai activity [LAUF]` | `[-s NAME\|-p PFAD\|-l VERZ\|--home VERZ] [-f] [--since ZEIT] [-k ART[,ART]] [-g TEXT] [-n N] [-v] [-j] [--runs]`: die Zeitleiste der Agenten (siehe [Aktivität der Agenten](observe.md#aktivität-der-agenten)) |
| `sandbox-ai privacy-check [PFAD ...]` | `[--rules-dir VERZ] [--project NAME] [--all] [--json]`: was der nächste Push jedes Repositorys veröffentlichen würde und privat bleiben sollte; `--text DATEI\|-`: ein Text, geprüft wie ein Issue oder Kommentar des Agenten; Exit 1 bei blockierenden Funden, 2 wenn nicht prüfbar |
| `sandbox-ai net list\|show\|allow\|revoke [LAUF] [--allow-host H] [--allow-domain D] [--allow-shared-wildcard '*.D'] [--yes] [--allow-tcp IP:PORT] [--allow-net NETZ] [--allow-SET] [--dns] [--nameserver IP] [--allow-host-port PORT] [--git-token-env\|--git-token-file\|--git-token-secret URL=REF] [--api-key HOST=NAME[=GEHEIMNIS]]`, `allow ... --keep` | Ändern, was eine laufende Sandbox erreichen darf; `--keep` schreibt es auch in die `.sandbox-ai.json` des Projekts (siehe [Netzwerkregeln](network.md#netzwerk-einer-laufenden-sandbox-ändern)) |
| `sandbox-ai net stop LAUF [--wait SEKUNDEN]` | Die ältere Form von `sandbox-ai stop NAME` für einen Lauf: SIGTERM an ihren geprüften Launcher, der aufräumt |
| `sandbox-ai net untaint [LAUF]` | Den Taint des Laufs zurücknehmen: Die Regeln für Läufe mit Taint gelten nicht mehr, bis wieder nicht vertrauenswürdiger Inhalt hineinkommt (siehe [Regelwerke](approvals.md#regelwerke)) |
| `sandbox-ai net resume-writes [LAUF]` | Die Pause der Schreibzugriffe und Pushes des Laufs aufheben: Nach 3 von der Datenschutzprüfung verweigerten Schreibzugriffen oder Pushes innerhalb von 5 Minuten wird jeder, den sie abdeckt, für 15 Minuten verweigert; danach werden sie sofort wieder geprüft |
| `sandbox-ai net cut [LAUF] remote\|local\|api\|all\|off [--only] [--json]`, `net cut --all-runs MODUS` | Der Kill-Switch: das Netz einer laufenden Sandbox (mit ihren MCP-Servern, Helfern und ihrem Team) sofort kappen, nur wegnehmend; `off` hebt es auf (siehe [Kill-Switch](network.md#der-kill-switch-das-netz-einer-laufenden-sandbox-kappen)) |
| `sandbox-ai devices list\|add\|remove [LAUF] PFAD\|usb:VID:PID[:SERIAL]`, `devices scan [--json]`, `sandbox-ai limits [LAUF] [--memory GRÖSSE] [--cpus N] [--pids N]`, `limits [LAUF] --show [--json]` | Einer laufenden Sandbox Geräte geben und wieder nehmen; die Geräte dieses Rechners auflisten, die eine Sandbox bekommen könnte; ihre Limits ändern oder die zeigen, mit denen sie gerade läuft |
| `sandbox-ai usage [LAUF\|--all] [--json] [--follow] [--interval S] [--top N]` | Was eine laufende Sandbox gerade verbraucht: die CPUs (und wie oft `--cpus` sie gebremst hat), Speicher (und ihre Dateien in `/tmp` und HOME), Prozesse und Threads gegen `--pids`, ihre größten Prozesse |
| `sandbox-ai top [--host HOST] [--project DIR] [--sort cpu\|mem\|io\|net\|pids] [--json] [--watch [S]] [--no-measure]` | Was die laufenden Sandboxen gerade verbrauchen (der letzte Blick der Aufzeichner): CPUs, Speicher der Grenze, Platten-IO, Netzwerk, Prozesse, Warnungen und Vorschläge, die Summen des Hosts |
| `sandbox-ai stats usage [--since 7d] [--by project\|run\|agent] [--project DIR] [--host HOST] [--json] [--series]` | Was die Läufe über einen Zeitraum verbrauchten: Durchschnitte, Spitzen und Summen pro Projekt, Lauf oder Agent, die größten Verbraucher, untätige Läufe mit Speicher, die Warnungen, die Summen des Hosts, die Kosten des Aufzeichnens |
| `sandbox-ai toolchain catalog [--json] [--catalog DATEI_ODER_URL]`, `add NAME[@VERSION] [--unsigned] [--catalog DATEI_ODER_URL] [--accept-android-sdk-license]`, `list [--run [LAUF]] [--json]`, `show NAME[@VERSION] [--json]`, `remove NAME[@VERSION]`, `attach [LAUF] NAME[@VERSION] [--offline]`, `detach [LAUF] NAME [--force]` | Toolchains aus dem signierten Katalog: ins Lager und von dort nur lesbar in eine Sandbox, beim Start (`--toolchain`) oder im Lauf (siehe [Toolchains](environment.md#toolchains-bauwerkzeuge-zum-einhängen)) |
| `sandbox-ai cairn workers [AGENT...] [--json]` | Wie jedes Harness als Worker von Cairn abschneidet: seine Ampel (verifiziert, teilweise funktionsfähig, funktioniert nicht, noch keine Daten), eine Zeile je Harness; für die genannten AGENTs die Befehlszeile einer Aufgabe, der Beleg, seine Grenzen (siehe [Cairn](start.md#cairn-ein-brett-für-mehrere-agenten-experimentell)) |
| `sandbox-ai browser start NAME [chromium\|firefox\|torbrowser] [--control human\|agent\|both] [--profile fresh\|session\|VERZ] [--tor-security standard\|safer\|safest] [--size BREITExHÖHE] [--keep] [--yes] [--dry-run] [--json]`, `browser stop NAME [--json]`, `browser size NAME BREITExHÖHE [--json]`, `browser status NAME [--json]` | Der eigene Browser der Sandbox für einen laufenden Start, jetzt: derselbe Container, den ein Start mit `--browser` bekommt (siehe [Der eigene Browser der Sandbox](environment.md#der-eigene-browser-der-sandbox---browser)) |
| `sandbox-ai tor status NAME [--circuits] [--json]`, `tor new-identity NAME [--json]`, `tor log NAME [--lines N] [--since ENDE] [--json]` | Ob das Tor eines laufenden Starts funktioniert, von Tor selbst (sein Control-Socket über `podman exec`; bei keinem Dienst im Internet wird etwas erfragt): Bootstrap-Phase, Schaltkreise mit Relay und Land jedes Sprungs, Streams, Version, Tors Warnungen; Tors `SIGNAL NEWNYM`; Tors eigene Log-Zeilen ([Funktioniert Tor gerade?](network.md#tor-status)) |
| `sandbox-ai service add NAME SPEC [--keep] [--json]`, `service remove NAME SERVICE [--json]` | Ein Service (`--service SPEC`) neben einem laufenden Start, jetzt: derselbe Container, den ein Start bekommt (siehe [Eigene Images](install.md#eigene-images-services-neben-dem-agenten-basis-von-varianten)) |
| `sandbox-ai workspace list [LAUF] [--json]`, `add [LAUF] VERZ\|DATEI [--ro] [--name NAME]`, `remove [LAUF] VERZ\|DATEI\|NAME [--force]` | Ein Host-Verzeichnis (oder eine einzelne Datei) in eine laufende Sandbox unter `/workspaces/<name>` (oder `/workspaces/NAME`) einhängen (die Prüfungen von `--workspace`; ein Verzeichnis bleibt für den nächsten Start einer Sitzung, unter seinem Namen) und wieder wegnehmen |
| `sandbox-ai approvals list [--state open\|timeout\|allowed\|refused\|all] [--no-ended]\|history [LAUF]`, `allow ID [--scope once\|run\|always] [--no-open]`, `deny ID [--scope run\|once\|always]`, `remembered`, `forget PROJEKT EINTRAG` | Die Fragen laufender Sandboxen beantworten - offene, solche mit abgelaufener Zeit (noch beantwortbar) oder schon beantwortete (für den Lauf geändert); was je Projekt immer erlaubt wurde, und einen Eintrag davon vergessen |
| `sandbox-ai approvals relay ID --url URL [--host HOST]`, `callback ID` | Der Callback eines Logins an das Loopback der Sandbox, einmal weitergeleitet: hier den Einmal-Fänger starten (die App, die Weboberfläche) und seine eine Anfrage (JSON auf stdin) in die Sandbox der Frage ID bringen (die des Fängers, über SSH) ([Logins](workspace.md#logins-in-einer-sandbox-device-codes-und-der-eine-weitergeleitete-callback)) |
| `sandbox-ai approvals blocked [LAUF] [-n\|--limit N] [--json]`, `decided [LAUF] [--json]`, `ask-again ID` | Was eine laufende Sandbox abgelehnt hat (warum, durch welchen Prozess, was zu tun ist); was sie für den Lauf entschieden hat; eine Entscheidung vergessen, damit der nächste Versuch wieder gefragt wird ([Rückfragen](approvals.md#rückfragen-und-browser-anfragen)) |
| `sandbox-ai approvals kinds [LAUF] [KATEGORIE=WERT...] [--keep] [--json]` | Die Entscheidungen je Art von Rückfrage einer laufenden Sandbox (die von `--decide`: Pakete, Pushes, die Arten des URL-Wächters, die Sicherheitstest-Muster, `test-actions`) und sie für den Rest des Laufs ändern; `--keep` schreibt sie auch in die Projektdatei ([URL-Wächter](network.md#proxy-anfragen-urls-in-anfragen-relays-und-exfiltrationsdienste)) |
| `sandbox-ai mode [RUN]`, `mode [RUN] MODUS [--dry-run] [--yes]`, `mode [RUN] MODUS --restart [--drop-option OPTION[=WERT]]` (jeweils `--json`) | Der Sicherheitsmodus einer laufenden Sandbox und wohin er sich ändern lässt; im Lauf ändern (was sofort gilt, was einen Neustart braucht); in den Optionen des Starts behalten und neu starten |
| `sandbox-ai rules check [DATEI ...]`, `rules show [--agent A] [--project VERZ] [-- OPTIONEN]`, `rules show NAME`, `rules reload NAME`, `rules receive < REGELWERK` (jeweils `--json`) | Regelwerke prüfen; die Regelwerke eines Starts mit Herkunft; was ein laufender Start hält; seine HTTP-Regeln neu lesen (die der Richtlinie und des Modus bleiben); ein von einem anderen Rechner gesendetes Regelwerk für `--rules` aufbewahren |
| `sandbox-ai policy show [--json]` | Die Richtlinie des Administrators, die der Starter dieses Hosts auf einen Start anwendet, wie er sie liest (`--json`: `{version, path, policy, error}`, Exit-Status 1 mit gesetztem `error`, wo der Starter die Datei ablehnt); nur lesen; die App fragt sie bei einem anderen Host, bevor sie ein Board für ihn beurteilt (siehe [Sicherheit](security.md)) |
| `sandbox-ai canaries list [LAUF] [--tokens] [--json]`, `canaries log [LAUF] [--json]`, `canaries resume LAUF` | Die [Köderdateien](security.md#köderdateien-canaries) der Läufe und was mit ihnen geschah; jedes Ereignis mit Prozess, Tool-Aufruf und Modellanfragen; eine von einem Canary pausierte Sandbox fortsetzen |
| `sandbox-ai dns-lists catalog [--json]`, `dns-lists enable ID... \| --recommended`, `dns-lists disable ID... \| --all`, `dns-lists sync [ID...] [--json]`, `dns-lists status [--json]`, `dns-lists check DOMAIN... [--in-list ID] [--json]`, `dns-lists allow\|forget DOMAIN... [--project VERZEICHNIS \| --everywhere]`, `dns-lists list [--project VERZEICHNIS \| --all] [--json]`, `dns-lists mute\|unmute ID...`, `dns-lists hits [LAUF] [--json]` | Die [DNS-Sperrlisten](network.md#dns-sperrlisten): der Katalog mit dem Angehakten, die angehakten Listen auf diesem Rechner laden, ein Nachsehen hier, Ihre Ausnahmen, die Meldungen einer Liste stummschalten, die Namen, nach denen ein Lauf gefragt hat und die eine Liste abgelehnt hat |
| `sandbox-ai packages [status] [--json]`, `packages update [--source URL] [--if-missing\|--if-due] [--json]`, `packages sync [--source URL\|--from VERZEICHNIS] [--sha256 HEX] [--osv] [--json]`, `packages check SPEC... [--json]`, `packages allow\|forget SPEC... [--project VERZEICHNIS]`, `packages list [--project VERZEICHNIS\|--all] [--json]`, `packages build --from VERZEICHNIS --out VERZEICHNIS [--sign SCHLÜSSEL]` | Die Offline-Kopie der bekannt bösartigen Pakete des [Paketwächters](network.md#paketwächter) (ihr Alter, der signierte Abgleich, mit `--osv` hier aus OSVs Abzügen gebaut), ein Nachsehen auf diesem Rechner, die Erlaubnisliste des Projekts; `build`: die Betreuer erstellen die Kopie zum Veröffentlichen |
| `sandbox-ai supply-chain check [VERZEICHNIS] [--json] [--online] [--fail-on block\|warn\|never]` | Liest die Abhängigkeitsdateien von VERZEICHNIS (Vorgabe: dieser Ordner; führt sie nie aus): npm, PyPI, `Cargo.lock`, Go und GitHub-Actions-Workflows; Funde nach Schwere (`block`, `warn`, `note`) mit Datei, Zeile, Grund und Abhilfe; offline, außer mit `--online` (dann gehen Paketnamen und Versionen an osv.dev und die Registries, vorher gesagt); Exit-Status 1 bei einem Fund ab `--fail-on` (Vorgabe `block`), 2 bei einem Aufruffehler ([Lieferketten-Prüfung](network.md#lieferketten-prüfung)) |
| `sandbox-ai secret-guard [status] [--project VERZEICHNIS] [--json]`, `secret-guard allow\|forget SPEC... [--project VERZEICHNIS]`, `secret-guard list [--project VERZEICHNIS\|--all] [--json]` | Der [Geheimniswächter](network.md#geheimniswächter): wonach der Proxy in ausgehenden Anfragen sucht (die Werte, die ein Start mitgibt, die Token-Formen), und die Erlaubnisliste des Projekts (`WAS@HOST`) |
| `sandbox-ai ssh-keys add NAME --secret GEHEIMNIS --for ZIEL[,ZIEL...] [--mode mcp\|agent] [--known-host "HOST SCHLÜSSELART SCHLÜSSEL"]... [--commands ask-all\|read-free\|allowlist DATEI\|free] [--transfers off\|no-secrets\|free] [--max-transfer GRÖSSE] [--confirm] [--replace]`, `list [--json]`, `show NAME [--json]`, `remove NAME`, `log [LAUF] [--refused] [--json] [--limit N]`, `attach LAUF NAME` | [SSH-Schlüssel, die der Agent nie sieht](mcp.md#ssh-schlüssel-die-der-agent-nie-sieht-sandbox-ai-ssh-keys): einen Schlüssel speichern (ein Geheimnis; seine Ziele und Regeln), sie auflisten oder zeigen (nie einen Schlüssel), einen vergessen, jede Nutzung und was abgelehnt wurde, einer laufenden Sandbox den Schlüssel jetzt geben; ein Start nimmt `--ssh-key NAME` |
| `sandbox-ai safeguards [LAUF\|--all] [--follow] [--json] [--kind ART]`, `safeguards kinds` | Was die [Schutzmaßnahmen](approvals.md#warnungen-der-schutzmaßnahmen) abgelehnt oder beendet haben, warum, und der Befehl, der es erlauben würde |
| `sandbox-ai scan PFAD... [--json]` | Der [Prüfer für verborgenen Text](approvals.md#verborgener-text-in-dem-was-agenten-lesen) für Dateien oder Ordner: Exit-Code 0 ohne Funde, 1 mit Funden, 2 für einen nicht lesbaren Pfad |
| `sandbox-ai report [NAME ...\|--session NAME\|--all\|--project PFAD\|--log-dir VERZ] [-f md\|html\|pdf] [-o DATEI] [--since ZEIT] [--until ZEIT] [--no-parts] [--json]` | Ein [Bericht](observe.md#berichte) über Läufe, laufend oder gestoppt: Statistik, jedes Ziel und warum es erlaubt oder abgelehnt wurde, und der Sicherheitsbericht |
| `sandbox-ai secrets list\|set NAME [--from-env VAR] [--plain]\|delete NAME\|backend\|status [--json]` | Geheimnisse im System-Schlüsselbund, sonst in privaten Dateien |
| `sandbox-ai secrets password set [--locked] [--for DAUER] [--idle DAUER]\|change\|remove`, `secrets unlock [--for DAUER] [--idle DAUER]`, `secrets lock` (jedes Passwort: eingegeben, `--password-stdin` oder `--password-fd N`); `secrets set NAME [--plain] [--json]` (Exit-Status 3: kein Hauptpasswort und nichts gewählt); `secrets move NAME --to files\|keyring` | Das Hauptpasswort, das die privaten Dateien verschlüsselt; einmal pro Sitzung entsperrt |
| `sandbox-ai secrets give LAUF NAME --api-key HOST [--as VARIABLE] [--keep]`, `secrets revoke LAUF NAME`, `secrets list --run LAUF [--json]` | Eine laufende Sandbox bekommt jetzt ein Geheimnis als API-Schlüssel (der Proxy setzt es für HOST ein); zurücknehmen; was ein Lauf bekommen hat (die ältere Form: `net allow LAUF --api-key`) |
| `sandbox-ai secrets rename ALT NEU`, `secrets send NAME HOST [--as NAME] [--replace] [--yes]` | Ein anderer Name für ein Geheimnis, in allem, was sandbox-ai speichert und es nennt (was noch den alten nennt, wird gesagt); ein Geheimnis dieses Rechners auch auf einem anderen Host von `sandbox-ai hosts` speichern (mit Rückfrage; der Wert über SSH auf der Standardeingabe) |
| `sandbox-ai git-logins add URL --secret NAME [--user USER]`, `list [--json]`, `edit URL [--url NEU] [--user USER] [--secret NAME]`, `remove URL`, `check [URL]` | Die Logins Ihrer Git-Server, vom Verbindungs-Proxy eingesetzt; einer an Ort und Stelle geändert (siehe [Git-Logins](network.md#git-logins-im-proxy-sandbox-ai-git-logins)) |
| `sandbox-ai git-logins give LAUF URL --secret NAME\|--env VAR\|--file PFAD [--user USER] [--keep] [--in-sandbox]`, `git-logins revoke LAUF URL`, `git-logins list --run LAUF [--json]` | Eine laufende Sandbox bekommt jetzt einen Git-Login, bis sie endet: Ihr Verbindungs-Proxy meldet sich an, kein Token in der Sandbox (`--in-sandbox`: für einen Lauf, dessen Proxy das nicht kann, wo der Agent es lesen kann); zurücknehmen; was ein Lauf bekommen hat (die ältere Form: `net allow LAUF --git-token-*`, `--git-token-in-sandbox`) |
| `sandbox-ai publish-logins add KIND --secret NAME [--url URL]`, `list [--json]`, `edit KIND [--secret NAME] [--url URL\|default]`, `remove KIND`, `check [KIND]`, `kinds`, `give LAUF KIND` (sagt, warum eine laufende Sandbox keinen bekommen kann, und was zu tun ist) | Logins für `--publish` (siehe [Veröffentlichen](network.md#veröffentlichen-in-registries-und-forges-sandbox-ai-publish-logins---publish)) |
| `sandbox-ai notify add NAME --ntfy [URL/]TOPIC\|--telegram\|--whatsapp\|--webhook URL\|--webhook-secret S …`, `list [--json]`, `remove NAME`, `test NAME`, `link [URL\|--none]`, `events` | Fragen und Alarme aufs Telefon (siehe [Benachrichtigungen aufs Telefon](approvals.md#benachrichtigungen-aufs-telefon-sandbox-ai-notify)) |
| `sandbox-ai identities add\|set NAME [--name NAME] [--email ADRESSE]`, `login NAME URL --secret SECRET`, `publish NAME KIND --secret SECRET`, `list\|show\|check\|remove …` | Identitäten für `--identity` (siehe [Identitäten](network.md#identitäten-sandbox-ai-identities---identity)) |
| `sandbox-ai presets list\|categories\|show NAME\|check NAME [--value KEY=WERT]... [--json]`, `presets list --host HOST\|--all-hosts`, `presets dirs [list\|add VERZ\|remove VERZ] [--json]` | Presets für `--preset`; die eines anderen Hosts oder eine Liste über alle Hosts; die Ordner, aus denen Ihre eigenen Presets gelesen werden (siehe [Presets](start.md#presets)) |
| `sandbox-ai demo-device start\|serve\|status\|stop` | Das nachgebildete serielle Gerät zum Üben (siehe [Presets](start.md#presets)) |
| `sandbox-ai team start NAME --agents A,B[,...] [-w VERZ] [--vpn PROFIL] [--member-vpn AGENT=PROFIL] [-- Optionen]`, `list\|show\|post\|stop\|delete …` | Ein Team von Agenten (siehe [Ein Team von Agenten](mcp.md#ein-team-von-agenten)) |
| `sandbox-ai hosts add NAME USER@HOST [--port PORT] [--identity DATEI]`, `list\|remove\|test NAME`, `run NAME [--llm-tunnel yes\|no\|ask] -- ARGS...` | Andere Rechner, über SSH verwaltet (siehe [Andere Hosts](hosts.md#andere-hosts)) |
| `sandbox-ai hosts install NAME [--user\|--system [--prefix VERZ]] [--sudo\|--no-sudo] [--from-here\|--download [--version X.Y.Z]] [--dry-run]`, `hosts update NAME...\|--all [--version X.Y.Z\|--from-here] [--sudo\|--no-sudo] [--jobs N] [--installation user\|system\|all]`, `hosts uninstall NAME [--installation user\|system] [--purge [--secrets] [--mcp-data]] [--stop-running] [--sudo\|--no-sudo] [--remove-from-list] [--dry-run] [--yes]` | sandbox-ai auf einen Host bringen, die Hosts aktualisieren, es dort entfernen (siehe [Die Hosts aktualisieren](hosts.md#die-hosts-aktualisieren), [Auf einem Host deinstallieren](hosts.md#auf-einem-host-deinstallieren)) |
| `sandbox-ai web user add\|reset NAME [--stdin]`, `web user list\|remove NAME`, `web vendor`, `web serve [--listen ADRESSE:PORT] [--hostname NAME]... [--cert DATEI --key DATEI]`, `web cert [--renew]`, `sandbox-ai defaults [show [--json]]`, `defaults set SCHLÜSSEL WERT`, `defaults unset SCHLÜSSEL` | Die Weboberfläche und Ihre Vorgaben (siehe [Weboberfläche](interfaces.md#weboberfläche)) |
| `sandbox-ai completion bash\|zsh\|fish\|install` | Skripte für die Tab-Vervollständigung, oder sie einrichten |
| `sandbox-ai vpn add NAME --wireguard DATEI\|--openvpn DATEI\|--mullvad\|--tailscale\|--tor [...]`, `vpn set NAME [--provider NAME] [--auth-secret GEHEIMNIS] [--account-secret GEHEIMNIS] [--auth-key-secret GEHEIMNIS] [--exit-node HOST] [--login-server URL] [--hostname NAME] [--exit-country CC] [--bootstrap-*]` (ein Profil an Ort und Stelle geändert; `none` leert einen Wert), `vpn list\|show NAME\|remove NAME\|check NAME [--json]`, `vpn rotate NAME` (Mullvad: ein neuer Schlüssel) | VPN-Profile für `--vpn` (siehe [VPN](network.md#vpn)) |
| `sandbox-ai images [--json]`, `sandbox-ai images packages AGENT\|VARIANTE [--json]` | Agent-Images und Varianten, ob sie zu ihrer Erweiterung passen, und ihre Pakete (offline aus dem Image gelesen) |
| `sandbox-ai images extend\|check\|recipe\|new\|remove\|history …` | Erweiterungen, fertige Rezepte (`media`, `gcc`, `dev`, `hyperframes`, `playwright`, `django`, `android`, `android-dev`) und Varianten (siehe [Erweiterungen und Varianten](install.md#erweiterungen-und-varianten)) |
| `sandbox-ai images pull REFERENZ [--as NAME] [--replace]`, `images build-image NAME --file CONTAINERFILE [--context DIR] [--build-network] [--trust-agent-written]` (oder `--builtin VORLAGE [--accept-android-sdk-license]`: eine von sandbox-ai selbst - `showcase-web`, `android-emulator`, `adb`), `images list [--json]`, `images templates [--json]`, `images remove IMAGE`, `images new NAME --from AGENT --base IMAGE`, `images os NAME`, `images search NAME [SUCHE] [--refresh] [--limit N]`, `images derive NAME --from IMAGE --add-os PAKET` | Eigene Images aus Registries und Containerfiles, per Digest gepinnt und als ungeprüft markiert: Services (`--service`) und Basis von Varianten (siehe [Eigene Images](install.md#eigene-images-services-neben-dem-agenten-basis-von-varianten)) |
| `sandbox-ai build` | `[--podman-url URL] [--pin VERSION] [--uv VERSION] [--node IMAGE] [--extension-only] AGENT\|all\|VARIANTE\|NAME@AGENT [podman-build-Optionen]`; neueste Versionen, sofern nicht fixiert; danach die Erweiterungsschichten. `sandbox-ai build [--podman-url URL] team [--with AGENT,...]\|cairn\|artex\|vpn\|tor\|browser` baut das Team-Image (mit den anderen Agenten als Schichten), das von Cairn, das von ARTEX, den VPN- oder Tor-Container oder den Browser der Sandbox; `all` jedes Image samt Ihren Varianten, ein Fehlschlag hält die anderen nicht auf |
| `sandbox-ai list [--stopped] [--mcp] [--all] [--flat] [--no-color] [--json]`, `list --history NAME` | Was läuft (`--stopped`: auch die aufbewahrten Starts, `--mcp`: die MCP-Server, `--all`: alles; `--flat` je eine Zeile); der Verlauf eines Namens |
| `sandbox-ai attach\|pause\|resume\|stop NAME` | Verbinden (lösen mit `Ctrl-b d` oder durch Schließen des Terminals), einfrieren, auftauen bzw. einen gestoppten aufbewahrten Start zurückholen, stoppen; `stop --all [--yes]` jeden Start von Ihnen auf diesem Host |
| `sandbox-ai shell NAME [-n] [-- BEFEHL ...]` | Eine eigene Shell in einem laufenden Start, oder ein BEFEHL (sein Exit-Status wird weitergegeben), unter den Regeln des Agenten; `-n`/`--no-tty` ohne Terminal |
| `sandbox-ai resume NAME [--restart] [OPTIONEN] [--drop-option OPTION[=WERT]]` | Einen aufbewahrten Start mit anderen Starter-Optionen zurückholen (ein Einzelwert ersetzt, eine Liste ergänzt; geprüft wie ein neuer Start; behalten) |
| `sandbox-ai resume NAME --review-home [--json]` | Was sich in den Startdateien des aufbewahrten HOME seit dem letzten Start geändert hat; startet nichts |
| `sandbox-ai resume NAME --restore-home [--path PFAD] [--yes] [--json]` | Den aufgezeichneten Text dieser Dateien zurücklegen (je Datei gefragt oder `--yes`); startet nichts |
| `sandbox-ai rename ALT [NEU]`, `sandbox-ai delete NAME [--yes]` | Ein anderer Name, ohne NEU (oder mit `--codename`) ein frischer Codename (die Run-ID bleibt); einen gestoppten Start samt HOME entfernen |
| `sandbox-ai gc [--older-than TAGE] [--logs-older-than TAGE] [--caches] [--images[=unnamed\|old\|prune]] [--no-compact] [--dry-run] [--json]` | Reste entfernen und die Logs beendeter Läufe komprimieren, aufbewahrte Starts, die TAGE Tage unbenutzt sind (ohne keep_days: 90, vorher angekündigt), und Log-Ordner, die TAGE Tage nicht geschrieben wurden |
| `sandbox-ai gc --usage [--no-color] [--json]` | Was sandbox-ai hier aufbewahrt, Teil für Teil, und was gc freigäbe |
| `sandbox-ai gc --usage --detail [NAME] [--json]` | Was in den aufbewahrten HOMEs groß ist, nach Art; NAME: ein HOME im Detail |
| `sandbox-ai gc --build-output \| --toolchains \| --transcripts TAGE [--home NAME] [--yes]` | Das aus den gestoppten aufbewahrten HOMEs entfernen, zuerst aufgelistet und gefragt |
| `sandbox-ai gc --pack [--older-than TAGE] [--home NAME] [--yes]`, `gc --unpack NAME` | Gestoppte aufbewahrte HOMEs in je ein Archiv packen, beim Fortsetzen wieder entpackt |
| `sandbox-ai gc --compact-transcripts TAGE [--home NAME] [--yes]` | Alte Transkripte der Agenten an Ort und Stelle komprimieren, gelesen wie zuvor |
| `sandbox-ai gc --check [--home NAME] [--dry-run] [--json]` | Die Speicher-Prüfung: ein Plan dessen, was frei werden könnte, das Wachstum jedes Starts |
| `sandbox-ai gc --only ...` | Nur das, was die Optionen nennen (was der Plan der Prüfung ausführt) |
| `sandbox-ai session list\|attach\|pause\|resume\|stop\|delete` | Die ältere Form der Befehle oben |
| `sandbox-ai session options NAME [--drop-option OPTION[=WERT]]... [--dry-run] [--json]` | Die Optionen, mit denen eine behaltene Sitzung startet; `--drop-option` nimmt eine für ihre späteren Starts heraus, ohne sie zu starten (`resume --drop-option` startet sie) |
| `sandbox-ai mcp list` | Definierte MCP-Server, ihr Status und ihre Limits, und die laufenden Instanzen von Starts mit eigenen Limits |
| `sandbox-ai mcp catalog [-c DATEI\|URL]... [--json]`, `sandbox-ai mcp add NAME [-a ALS] [-m ZIEL=HOST[:ro\|rw]] [-e VAR] [-n none\|full] [-M GRÖSSE] [-C N] [-p N] [-t GRÖSSE] [-v VPN] [-b podman\|bwrap\|both] [-c DATEI\|URL]... [-N] [--unsigned] [--build [--yes --commit SHA --source-sha256 HEX] \| --build-plan] [--accept-terms] [--burp-mode host\|container] [--burp-url URL] [--burp-jar PFAD] [--burp-edition community\|professional] [--endpoint URL [--endpoint-token SECRET]]` | Server der MCP-Kataloge; einen als Container-Server hinzufügen (einen ohne signiertes Image: hier aus seinem Quelltext gebaut, unsigniert) (siehe [Lokale MCP-Server](mcp.md#server-aus-einem-mcp-katalog)) |
| `sandbox-ai mcp burp extension\|check [--as NAME] [--json]` | Burp Suite (siehe [Burp Suite als MCP-Server](mcp.md#burp-suite-als-mcp-server)): das Erweiterungs-Jar für Ihr Burp (Pfad und SHA-256); antwortet die Erweiterung in Ihrem Burp, Community oder Professional |
| `sandbox-ai mcp set NAME [-M GRÖSSE] [-C N] [-p N] [-t GRÖSSE] [--recommended] [-n none\|full] [-m ZIEL=HOST[:ro\|rw]]... [--no-mounts] [-e VAR]... [--no-env] [-v VPN \| --no-vpn] [-T SEKUNDEN\|default] [--stop] [--json]` | Einen eigenen Server ändern: seine Limits für jeden Start (`default`: zurück zum Default), Netz, Ordner, Variablen, VPN, wie lange ein Agent auf einen seiner Aufrufe wartet (`--tool-timeout`, 10-3600 s), geprüft wie bei `add` |
| `sandbox-ai mcp check [NAME...\|--all] [--vpn PROFIL] [--backend podman\|bwrap] [--timeout SEKUNDEN] [--json]` | Jeden Server wie ein Start starten, MCP initialize und tools/list, wieder stoppen: ok, oder Grund und Abhilfe (Exit-Status 1, wenn einer fehlschlug) |
| `sandbox-ai mcp selftest [NAME...] [--backend podman\|bwrap] [--timeout SEKUNDEN] [--json]` | Der echte Test auf diesem Rechner: jeder Server wie ein Start gestartet (nft, nsenter, Image per Digest, Regeln, Ordner), MCP initialize, tools/list und die Smoke-Aufrufe des Katalogs, danach gestoppt; ein laufender wird nur nach seinen Tools gefragt; höchstens 90 s je Server, nichts wird gefragt: ok, oder Grund und Abhilfe (Exit-Status 0 nur wenn alle bestanden; `--json`: `[{"name","ok","seconds","tools","reason","fix"}]`) |
| `sandbox-ai mcp update [NAME...] [--check] [--yes] [--no-pull] [--unsigned] [--mode MODUS] [-c KATALOG]... [--stop\|--restart] [--json]` | Das neuere Image nehmen, das der Katalog eines Servers pinnt (jeder Katalog neu gelesen, seine Signatur wie bei `add` geprüft, vorher gefragt); Ordner, Variablen, Limits und Netz bleiben |
| `sandbox-ai mcp restart NAME [--older] [--json]` | Die laufenden Instanzen eines Servers an Ort und Stelle neu starten (nach `mcp update`): die Starts erreichen das neue Image mit ihrer nächsten Verbindung |
| `sandbox-ai mcp start NAME [--backend podman\|bwrap] [--vpn PROFIL] [--for START [--restart]]`, `sandbox-ai mcp stop NAME` | MCP-Server-Sandbox starten oder stoppen (`--for`: für diesen Start, mit ihm verbunden; `stop NAME`: alle seine Instanzen, `NAME.HASH`: eine) |
| `sandbox-ai mcp attach NAME START [--restart \| --live] [--json]`, `--helper AGENT START --live` | Einen MCP-Server (oder einen Helfer) mit einem behaltenen Agenten-Start verbinden (ein laufender: damit neu gestartet, oder `--live`: sofort, ohne Neustart) |
| `sandbox-ai mcp detach NAME START [--live] [--json]`, `--helper AGENT START [--live]` | Ihn aus den Optionen des Starts nehmen (`--live`: und sein Relay in der laufenden Sandbox sofort schließen) |
| `sandbox-ai mcp copy NAME... --from HOST --to HOST [--as NEU] [--path ALT=NEU]... [--drop-path ALT]... [--replace [--yes]] [--secrets-later] [--pull-image \| --copy-image] [--no-vpn] [--current-pin] [--unsigned] [--attach RUN] [--dry-run] [--json]`, `mcp export NAME [--json \| --image]`, `mcp import DATEI\|- [dieselben Optionen]` | Eigene Server auf einen anderen Host kopieren: ein Katalog-Server dort aus seinem Katalog hinzugefügt, nie roh; Geheimnisse nur mit Namen; Ordner, Namen, Images und VPNs geklärt, nie still mitgenommen (siehe [MCP-Server von einem anderen Host kopieren](mcp.md#mcp-server-von-einem-anderen-host-kopieren)) |
| `sandbox-ai wizard [new]` | Interaktive Projekteinrichtung; bietet an, eine vorhandene Konfiguration zu bearbeiten |
| `sandbox-ai wizard edit [VERZ\|DATEI]` | Vorhandene Konfiguration eines Projekts ändern (Menü, Änderungen vor dem Schreiben) |
| `sandbox-ai login AGENT [Launcher-Optionen] [-- Login-Argumente]`, `--status`, `AGENT --logout`, `--status --sessions`, `AGENT --from-session NAME`, `give LAUF [AGENT] [--from-session NAME] [--yes] [--restart]` | Login-Speicher für Sandboxen; Logins der Sitzungen; ein Login für eine laufende Sandbox |
| `sandbox-ai plugins [claude\|codex\|opencode2\|all [--update] [--marketplaces-only] [--kit NAME] [Launcher-Optionen] [-- claude-plugin-Argumente]] [--status]` | Plugin-Store für Claude-, Codex- und OpenCode-2-Sandboxen |
| `sandbox-ai plugins claude\|codex\|opencode2 trust-hooks PLUGIN [--yes\|--revoke]` | Die Hooks eines Plugins freigeben (ein OpenCode-2-Plugin als Ganzes) |
| `sandbox-ai plugins marketplaces [MARKTPLATZ] [--agent claude\|codex\|opencode] [--json]` | Jeder Plugin-Marktplatz (der von sandbox-ai, der Kits, des Stores, von Claude, von Codex; die npm-Plugins von OpenCode) mit dem Zustand jedes Plugins; nur lesend |
| `sandbox-ai kits [list [--json] [--agent A]]`, `show NAME [--json]` | Alle Kits und was sie pro Agent mitbringen; ein Kit (siehe [Kits verwalten](workspace.md#kits-verwalten-sandbox-ai-kits)) |
| `sandbox-ai kits new NAME [--agent A]...`, `delete NAME --yes` | Ein eigenes Kit anlegen oder löschen |
| `sandbox-ai kits add-skill NAME PFAD [--agent A]... [--as SKILL]`, `new-skill NAME SKILL [--agent A]... [--description TEXT]`, `remove-skill NAME SKILL [--agent A]...` | Skill-Ordner ins Kit kopieren (Schnappschuss, kein Symlink wird verfolgt), einen aus einer Vorlage schreiben, einen entfernen |
| `sandbox-ai kits add-plugin NAME PLUGIN [--agent claude\|opencode] [--source QUELLE]`, `remove-plugin NAME PLUGIN [--agent A]`, `add-marketplace NAME MARKETPLACE QUELLE` | Plugins und Marketplaces in der `marketplaces.json` eines Kits deklarieren (QUELLE: `OWNER/REPO`, `https://...`, `sandbox-ai`; NAME: ein eigenes Kit oder `default`) |
| `sandbox-ai kits enable-plugin NAME PLUGIN [--agent A]`, `disable-plugin NAME PLUGIN [--agent A]` | Ein Plugin eines Kits ein- oder ausschalten (aus: deklariert und installiert, nicht aktiviert; auch über das eines früheren Kits) |
| `sandbox-ai kits remove-marketplace NAME MARKTPLATZ [--with-plugins]`, `import-marketplace NAME MARKTPLATZ [--from claude\|codex] [--with-plugins]` | Einen Marktplatz aus einem Kit nehmen; einen, den Claude oder Codex auf diesem Rechner schon kennt, mit seiner dortigen Quelle deklarieren |
| `sandbox-ai kits add-hook NAME DATEI [--agent A]... [--event E] [--matcher M] [--timeout S] [--as DATEI]`, `remove-hook NAME DATEI [--agent A]...` | Einen Hook ins Kit aufnehmen (ein Skript, eine `hooks.json`, ein OpenCode-Plugin) oder entfernen ([Hooks in Kits](workspace.md#hooks-in-kits)) |
| `sandbox-ai kits trust-hooks KIT [--agent A]... [--yes\|--revoke]` | Die Hooks eines Kits prüfen (jeder Hook und jede Datei wird gezeigt) und genau diesen Inhalt freigeben, oder die Freigabe zurücknehmen |
| `sandbox-ai kits attach START (KIT\|--skill DIR\|--command FILE\|--agent-file FILE) [--agent A] [--keep] [--restart] [--json]`, `kits detach START NAME [--kind KIND] [--this-run \| --whole-kit] [--restart] [--json]` | Einer laufenden Sandbox jetzt ein Kit, einen Skill, einen Befehl oder einen Subagenten geben, nur lesbar (oder herausnehmen); `--keep` auch für ihre späteren Starts ([Während eine Sandbox läuft](workspace.md#während-eine-sandbox-läuft-sandbox-ai-kits-attach-plugins-attach)) |
| `sandbox-ai kits restart-agent START [--json]` | Den Agenten einer laufenden Sandbox in ihr neu starten (das Gespräch geht weiter; Sandbox, Netzwerk und MCP-Server bleiben) |
| `sandbox-ai plugins attach START NAME@MARKETPLACE [--keep] [--restart] [--json]`, `plugins detach START NAME@MARKETPLACE [--restart] [--json]` | Ein Plugin des Plugin-Speichers für eine laufende Sandbox: bei Bedarf installiert, geprüft, jetzt aktiviert (Claude Code); für den nächsten Start behalten (Codex, OpenCode 2) |
| `sandbox-ai wizard trust DATEI [--yes\|--show [--json]\|--digest SHA256]`, `wizard trust --list [--json]`, `sandbox-ai wizard forget DATEI` | Projektkonfiguration vertrauen (vorher prüfen; `--digest`: nur den geprüften Inhalt), die vertrauten auflisten oder eine von der Vertrauensliste entfernen |
| `sandbox-ai llm add NAME --kind ART --url URL [...] [--replace [--no-ca]]` (oder `--provider openrouter\|mistral\|melious`), `providers [--json]`, `list`, `show NAME`, `remove NAME`, `models NAME`, `check NAME [--agent AGENT]`, `status [NAME] [--watch SEKUNDEN]`, `detect [--address IP]... [--json]` | LLM-Server, lokal oder entfernt, für `--llm`; `detect` sucht Server auf dem Loopback dieses Hosts und an den genannten Adressen (lesend: die Modelllisten) (siehe [LLM-Server](llm.md#llm-server-lokal-und-entfernt)) |
| `sandbox-ai llm set NAME [--model MODELL] [--param SCHLÜSSEL=WERT]... [--force-param SCHLÜSSEL=WERT]... [--unset SCHLÜSSEL]... [--reset] [--loop-guard on\|off\|SCHICHT=WERT]... [--evict never\|allow] [--memory GB]`, `llm params [NAME] [--kind ART] [--json]` | Die Sampling-Parameter eines Modells und der Schleifenschutz, vom Verbindungs-Proxy in die Anfragen an diesen Server gesetzt; welche Parameter jede Art von Server nimmt; der Speicher des Servers, für das, was hineinpasst |
| `sandbox-ai llm tunnel NAME HOST [--check] [--yes] [--run LAUF] [--json]`, `llm tunnels [--close ID\|--close-all] [--json]` | Ein mit `llm share` geteilter Server, den HOST nicht erreicht, diese Maschine aber: das sagen (`--check`) oder einen SSH-Tunnel dorthin öffnen (nach einer Rückfrage oder mit `--yes`), bis der Lauf endet; die Tunnel, die jetzt offen sind ([LLM-Server](llm.md#ein-llm-server-fuer-alle-hosts)) |
| `sandbox-ai logs VERZ --connections [--as-sent\|--upstream\|--response\|--proxy]`, `sandbox-ai llm traffic [LAUF] [--as-sent\|--upstream]` | Eine Anfrage, wie der Agent sie gesendet hat (ohne Felder von sandbox-ai, ohne die Zusätze des Proxys), oder wie sie weitergeleitet wurde, mit den benannten Änderungen des Proxys; `--response`: die Antwort des Servers, der Body lesbar; `--proxy`: der Debug-Eintrag des TLS-Proxys (`tls_debug`); ohne eins davon: wie aufgezeichnet ([Beobachten](observe.md#eine-anfrage-wie-der-agent-sie-gesendet-hat), [die Antwort](observe.md#die-antwort-des-servers-und-der-tls-proxy)) |
| `sandbox-ai llm recommend [--use-case NAME] [--server NAME] [--agent AGENT] [--host HOST] [--json]` | Das beste gemessene Modell und Harness pro Einsatzzweck der Forschung zu lokalen Modellen, aus den Modellen, die Ihre Server jetzt haben (geladen, was passt), sonst das nächstliegende, mit Begründung, Beleg und Einstellungen ([LLM-Server](llm.md#llm-server-lokal-und-entfernt)) |
| `sandbox-ai llm loaded NAME [--json]`, `llm load NAME MODELL [--context TOKENS] [--ttl SEKUNDEN] [--force]`, `llm unload NAME MODELL\|INSTANZ [--force]` | Was der Server jetzt geladen hat (und welche laufenden Sandboxen es nutzen); ein Modell ausdrücklich laden, damit es bleibt; es entladen (abgelehnt, solange eine laufende Sandbox es nutzt, außer mit `--force`) |
| `sandbox-ai wizard models --kind ollama\|lmstudio\|llamacpp\|vllm --host HOST [--port PORT] [--sort name\|size\|loaded]`, `sandbox-ai wizard models --llm NAME` | Modelle eines lokalen LLM-Servers auflisten, oder eines angelegten |
| `sandbox-ai wizard models --kind ART --url URL [--ca DATEI\|--ca-of NAME] [--api-key-secret NAME] [--insecure-http] [--status]` | Die Modelle eines noch nicht angelegten Servers (Verbindung testen in App und Web); ein Schlüssel geht über reines http nur an lokale Adressen, sonst nur mit `--insecure-http`, wie bei `llm add` |

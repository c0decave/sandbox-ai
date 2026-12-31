# Arbeitsordner, Logins und Kits

[English](../workspace.md) · [Übersicht der Anleitung](README.md) · [README](../../../README_DE.md)

Was der Agent sieht (Mounts), wie er sich anmeldet, und die Kits, das Gedächtnis und die Plugins, die er bekommt.

**Auf dieser Seite**

- [Workspaces und Mounts](#workspaces-und-mounts)
  - [Was der Agent erfährt: INTRO.md](#was-der-agent-erfährt-intromd)
  - [Sicherungspunkte: rückgängig machen, was ein Agent getan hat](#sicherungspunkte-rückgängig-machen-was-ein-agent-getan-hat)
  - [Dateien vor dem Agenten verbergen](#dateien-vor-dem-agenten-verbergen)
- [Anmeldung und Zustand](#anmeldung-und-zustand)
  - [Login-Speicher für Sandboxen](#login-speicher-für-sandboxen)
  - [Logins der Sitzungen: aus einer Sitzung in den Login-Speicher oder einen neuen Start](#logins-der-sitzungen-aus-einer-sitzung-in-den-login-speicher-oder-einen-neuen-start)
  - [Logins in einer Sandbox: Device-Codes und der eine weitergeleitete Callback](#logins-in-einer-sandbox-device-codes-und-der-eine-weitergeleitete-callback)
- [Kits, Projekt-Memory und Plugins](#kits-projekt-memory-und-plugins)
  - [Skills von Dritten: eingebaute Kits für jeden Agenten](#skills-von-dritten-eingebaute-kits-für-jeden-agenten)
  - [Kits verwalten: `sandbox-ai kits`](#kits-verwalten-sandbox-ai-kits)
  - [Die Plugin-Marktplätze: `sandbox-ai plugins marketplaces`](#die-plugin-marktplätze-sandbox-ai-plugins-marketplaces)
  - [Während eine Sandbox läuft: `sandbox-ai kits attach`, `plugins attach`](#während-eine-sandbox-läuft-sandbox-ai-kits-attach-plugins-attach)
  - [Aus Ihren Agenten: `sandbox-ai kits host-list`](#aus-ihren-agenten-sandbox-ai-kits-host-list)
  - [Hooks in Kits](#hooks-in-kits)

**Auf einen Blick**

- **Was der Agent sieht:** `--workspace PATH` erscheint als `/work`, schreibbar, außer mit `--workspace-ro`; weitere Ordner mit `--mount`. Jeden Pfad bestimmen Sie; ein riskanter wird benannt, nie abgelehnt ([Workspaces und Mounts](#workspaces-und-mounts)).
- **Rückgängig:** Sicherungspunkte des Workspaces nehmen zurück, was ein Agent getan hat ([Sicherungspunkte](#sicherungspunkte-rückgängig-machen-was-ein-agent-getan-hat)); `--hide GLOB` hält Dateien wie `.env` von ihm fern ([Dateien verbergen](#dateien-vor-dem-agenten-verbergen)).
- **Logins:** `sandbox-ai login claude` legt einen Login für Sandboxen an; Sitzungen und der eigene Login einer Sandbox folgen unten ([Anmeldung und Zustand](#anmeldung-und-zustand)).
- **Kits** bringen Skills, Hooks, Plugins und Projekt-Gedächtnis zu jedem Agenten; `sandbox-ai kits` verwaltet sie ([Kits](#kits-projekt-memory-und-plugins)).

## Workspaces und Mounts

`--workspace PATH` erscheint als `/work`, das Arbeitsverzeichnis des Agenten, schreibbar, außer mit `--workspace-ro`.

- Ohne `--workspace` ist das Verzeichnis, in dem Sie starten, `/work`. Enthält es eine `.sandbox-ai.json`, ist es in jedem Fall `/work`, und `--workspace` fügt weitere Workspaces hinzu (siehe [Projektkonfiguration](sessions.md#projektkonfiguration-und-wizard)). Jeder Start nennt, welcher Ordner `/work` ist.
- Relative Pfade gelten ab dem Aufrufverzeichnis; fehlende Verzeichnisse werden angelegt (ein vorhandenes gibt eine Warnung).
- `root:root` innen ist erwartet: Namespace-UID 0 wird auf Ihren Benutzer abgebildet. Kein `chmod 777` nötig.

**Sie entscheiden, was eine Sandbox bekommt.** Jeder Host-Pfad, den Sie wählen, wird gegeben, auch wo er riskant ist: `--workspace`, `--mount`, `--state-dir`, `--copy`, `--log-dir`, `--gui-vnc`, ein im Lauf hinzugefügter Workspace, der Ordner eines MCP-Servers (`mcp add --mount`, `--mcp-mount`), die Projektdatei, der Sie vertraut haben, ein eigenes Preset, die Ordnerauswahl von App und Webseite. Es hat geklappt, also sagt sandbox-ai nur das Ergebnis; was der Agent dort tun kann und dass schreibgeschützt (`--ro`, ein `--mount` mit `:ro`) sicherer ist, ist ein Hinweis: immer in `launcher.log`, auf der Standardfehlerausgabe nur im Debug-Modus (`sandbox-ai --debug ...`, `SANDBOX_AI_DEBUG=1`; die Einstellung Debug-Modus der App, der Debug-Modus der Webseite). Das gilt für jeden Hinweis einer Aktion, die geklappt hat (wo nachsehen, was behalten wurde); Fehler, Ablehnungen, Probleme und Fragen werden immer gezeigt.

| Pfad | Was der Agent tun kann |
|---|---|
| Ihr HOME oder `/` | Ihre Shell-Startdateien, Zugangsdaten und den Vertrauensspeicher von sandbox-ai ändern: alles, was Sie hier können (schreibgeschützt: er liest immer noch alles) |
| die eigenen Ordner von sandbox-ai (`~/.config/sandbox-ai`, `~/.local/share/sandbox-ai`, `~/.local/state/sandbox-ai`, `~/.cache/sandbox-ai`) | sandbox-ai selbst ändern: Freigaben, Netzregeln und Richtlinie, den Vertrauensspeicher, die Aufzeichnungen des eigenen Laufs (schreibgeschützt: sie lesen, auch Anfrage-Logs mit Bodys, Freigaben, Logins) |
| der eigene Launcher von sandbox-ai (ein Checkout, ein venv, das Paket, aus dem er läuft), schreibbar | den Code ändern, der auf Ihrem Host als Sie läuft |
| das temporäre Verzeichnis, `XDG_RUNTIME_DIR`, ein Ordner Ihrer Sockets oder ein Baum mit einem aktiven Socket, ein Socket selbst (`/var/run/docker.sock`) | sich mit dem verbinden, was dort lauscht, und als Sie handeln, auch durch einen schreibgeschützten Mount |
| `/proc`, `/sys`, `/dev` oder ein Kernel-Dateisystem (das `proc` eines Chroots) | die Prozesse, Geräte oder Steuerdateien des Hosts bekommen. Kann Podman oder Bubblewrap ihn nicht binden, scheitert der Start mit der Meldung der Engine und sandbox-ai nennt den Baum: die einzige verbliebene Ablehnung, weil es nicht geht (ein Geräteknoten selbst: `--device`) |
| eine Datei, die der Launcher in einem Workspace, rw-Mount oder `--state-dir` liest oder schreibt (Vertrauensspeicher, Ihre Regeln, `--privacy-rules`, ein Kit, der Login-Speicher, eine Token-Datei) | ändern, was der Launcher liest; ein Link, den er dort ablegt, könnte den Launcher auf eine andere Datei von Ihnen wirken lassen |
| `~/.config`, `~/.ssh`, `~/.gnupg`, ein Verzeichnis in Ihrem `PATH`, andere private Orte | wie bisher |

**Was abgelehnt bleibt**, ist, was Sie nicht gewählt haben: ein Link, den eine Sandbox gelegt haben kann.

- sandbox-ai hält jeden Baum fest, den eine Sandbox beschreiben konnte (`~/.local/state/sandbox-ai/exposed.json`). Ein Workspace, Mount, `--state-dir`, `--log-dir` oder eine vom Launcher gelesene Datei, deren Pfad über einen Symlink in einem solchen Baum führt, wird abgelehnt (ein Agent kann ihn gelegt haben, um ein anderes Verzeichnis mounten oder eine andere Datei lesen zu lassen): Geben Sie den echten Pfad an.
- Gemerkte Freigaben in einem Baum, den der Agent beschreiben kann, werden für diesen Start nicht gelesen. Ein an Sie weitergegebenes Preset (Verzeichnis eines Teams, eine importierte Datei) darf weiterhin keinen privaten Ort mounten oder kopieren, den es selbst nennt.
- Ihre eigenen Links anderswo (`~/src -> /data/src`) sind in Ordnung.
- Ein Workspace darf ein Verzeichnis in Ihrem `PATH` nur enthalten, wenn es das eigene `.venv/bin`, `venv/bin`, `node_modules/.bin` oder `$VIRTUAL_ENV/bin` des Projekts ist. Das ist Bequemlichkeit, kein Schutz (der Agent kann dort ein `git` ablegen, das Ihre Shell als Nächstes ausführt): sandbox-ai warnt nach dem Lauf, wenn dort Programme hinzukamen oder geändert wurden.
- `.git/hooks` und `.git/config` eines Workspace führen Code aus, wenn Sie git auf dem Host nutzen: Prüfen Sie sie nach einem Lauf.

**Mehrere Workspaces.** `--workspace` wiederholen oder Einträge mit Kommas trennen.

- Der **erste Eintrag ist `/work`** (außer das Startverzeichnis ist ein Projekt). Jeder weitere erscheint als `/workspaces/<Verzeichnisname>` (`-2`, `-3` … bei gleichen Namen), damit im Haupt-Repository auf dem Host keine Mountpunkte entstehen.
- Doppelte oder verschachtelte Workspaces werden abgelehnt; `--workspace-ro` gilt für alle.
- Claude Code ändert Dateien außerhalb seines Arbeitsverzeichnisses erst nach Freigabe: `-- --add-dir /workspaces/<name>` übergeben oder `--dangerously-skip-permissions` nutzen.

```bash
./sandbox-ai claude --workspace "$HOME/src/app,$HOME/src/shared-lib" --workspace "$HOME/notes"
#   /work = app, /workspaces/shared-lib, /workspaces/notes
```

**Ein Workspace, der im Lauf hinzukommt.** `sandbox-ai workspace add [RUN] DIR [--ro] [--name NAME]` mountet DIR ohne Neustart unter `/workspaces/<name>`; `workspace list` zeigt die Workspaces des Laufs; `workspace remove [RUN] DIR|NAME` nimmt einen hinzugefügten weg (ein Sitzungs-Browser, der den Ordner eingehängt hat, wird ohne ihn neu gemacht, seine Tabs sind zu - eine Zeile sagt es).

- **Prüfungen:** DIR bekommt die Prüfungen von `--workspace` bei einem Start. Mit Warnung gegeben: HOME, das temporäre oder Lauf-Verzeichnis, die eigenen Ordner von sandbox-ai, ein privater Ort, eine vom Launcher gelesene Datei darin, ein Verzeichnis, das eines Ihrer PATH-Verzeichnisse enthält (ein `.venv/bin`; nichts prüft sie nach dem Lauf, ein Start tut es). Abgelehnt: ein Link, den eine Sandbox gelegt haben kann, eine Überlappung mit Workspaces, Mounts und HOME des Laufs, die Richtlinie des Administrators.
- **Schreibgeschützt** mit `--ro` und immer, wenn `--workspace-ro` oder der Sicherheitsmodus weitere Workspaces schreibgeschützt hält.
- **Wie:** In der Sandbox läuft dafür nichts. Ein Helfer Ihres Benutzers prüft, dass das geöffnete Verzeichnis das geprüfte ist (Gerät und Inode, ein dazwischen getauschter Symlink mountet also nichts), tritt in den User-Namespace der Sandbox ein und mountet einen Klon in jedem ihrer Mount-Namespaces (auch den des Agenten unter Firejail; Linux 5.2+, schreibgeschützt 5.12+), nie in einen Namespace, den der Agent selbst anlegte.
- **`remove`** friert die Sandbox kurz ein (wo ihre cgroup ihre eigene ist), lehnt ab, solange ein Prozess dort darin arbeitet oder eine Datei dort offen oder gemappt hat, lehnt ab, solange der Agent in einem eigenen User- und Mount-Namespace (`unshare`) eine Kopie hält, die die Mount-Tabellen zeigen, und hängt strikt aus: Auch der Kernel lehnt ab, solange ein Prozess in den Namespaces der Sandbox den Baum hält. `--force` hängt ihn trotzdem ab (im Terminal fragt die Ablehnung einmal danach, Nein zuerst); was noch offen ist, bleibt nutzbar (auch zum Schreiben), bis es geschlossen wird. Eine Kopie, die der Agent abgehängt hat und nur über einen offenen Deskriptor hält, steht in keiner Tabelle: Nur ein Neustart nimmt einen Workspace sicher weg.
- **In einer Sitzung:** Der Workspace wird in ihren Optionen gehalten, `sandbox-ai resume NAME --restart` startet also damit an derselben Stelle. Einer mit `--ro` hinzugefügter wird nicht gehalten (er käme schreibbar zurück), außer der Lauf hält alle weiteren Workspaces schreibgeschützt.
- Das Datei-Log (`--log-dir`) beobachtet ihn ab dann; seit 0.1.78 nimmt die Push-Prüfung seine Commits mit den Regeln des Laufs und denen seines Projekts (ein Hinweis im Debug-Modus; wo sie es nicht kann, sagt der Befehl es, und Pushes zu einem öffentlichen Remote bleiben abgelehnt); die Datenschutzprüfung nach dem Lauf sieht ihn ebenfalls an.
- Läufe ab 0.1.75 und älter: mit `resume NAME --restart --workspace DIR` neu starten.

**RUN** ist der Name, den `sandbox-ai list` (`ps`) zeigt, auch nach einem `rename`, oder die Lauf-ID; das gilt für jeden Befehl, der eine laufende Sandbox ändert (`workspace`, `net`, `limits`, `devices`, `approvals history`, `canaries resume`).

- Ein Name, der nicht läuft, sagt, was er ist und was zu tun ist: `claude-axross-de39 is stopped: start it with the folder: sandbox-ai resume claude-axross-de39 --workspace DIR` (bei `net allow`, `limits` und `devices`: erst starten, dann ändern); `no start named X; running: ...` listet die laufenden mit den Namen, die `list` zeigt (eine Lauf-ID in Klammern nur, wo zwei einen Namen teilen).
- Bei einem **gestoppten** behaltenen Start merkt `workspace add NAME DIR [--name AS]` DIR für den nächsten Start (wie `resume NAME --workspace DIR`; jetzt wird nichts gemountet, das nächste `sandbox-ai resume NAME` mountet es mit den Prüfungen eines Starts). `workspace remove NAME DIR|AS` nimmt es wieder heraus. Eine Datei oder `--ro` wartet auf einen laufenden Start.

**`--name NAME`** legt ihn unter `/workspaces/NAME` statt unter dem Namen seines Verzeichnisses ab (1-64 Buchstaben, Ziffern, `_`, `.`, `-`, beginnend mit Buchstabe oder Ziffer; abgelehnt, wenn ein Workspace des Laufs den Namen trägt oder ein von der Sitzung gehaltener Workspace ihn bei einem Neustart zurückbekommt). Eine Sitzung behält den Namen (`--workspace DIR --workspace-name NAME=DIR` in ihren Optionen).

**Eine einzelne reguläre Datei als DIR:**

- Sie bekommt dieselben Prüfungen (die Datei und die Ordner, in denen sie liegt: ein privater Ort mit Warnung, auch die eigenen Ordner von sandbox-ai). Ein Socket, FIFO oder Gerät wird nie genommen.
- Sie wird auf eine leere Datei gemountet, die der Helfer unter `/workspaces/NAME` anlegt (der Kernel mountet eine Datei nur auf eine Datei).
- Sie gilt für den Lauf: Ein Start nimmt keine Datei als Workspace, sie wird also nicht für die Sitzung gehalten, und Datei-Log, Push-Prüfung und Datenschutzprüfung nach dem Lauf sehen nur Verzeichnisse an.
- Ein Editor, der speichert, indem er eine neue Datei schreibt und über die alte umbenennt, ändert den Namen auf dem Host, nicht die gemountete Datei: Die Sandbox behält die Datei, die sie bekam (erneut hinzufügen).
- `workspace list --json` gibt je Workspace `kind` (`dir` oder `file`) und bei einem hinzugefügten an, ob er `named` war.

```bash
sandbox-ai workspace add claude-1a2b3c4d ~/src/shared-lib --ro
#   added /home/me/src/shared-lib to claude-1a2b3c4d at /workspaces/shared-lib (ro)
sandbox-ai workspace add claude-1a2b3c4d ~/data/2026 --name data
sandbox-ai workspace add claude-1a2b3c4d ~/notes/todo.md --ro
#   added the file /home/me/notes/todo.md to claude-1a2b3c4d at /workspaces/todo.md (ro)
sandbox-ai workspace remove claude-1a2b3c4d shared-lib
```

**Zusätzliche Mounts:** `--mount SOURCE:DESTINATION:ro|rw`, wiederholbar.

- Quellen müssen existieren; Ziele müssen unter `/work`, `/mnt` oder `/opt` liegen. Kommas werden abgelehnt.
- Eine Gerätedatei lässt sich nicht über einen Mount nutzen (die Engines mounten mit `nodev`): Geben Sie sie mit `--device` ([Hardware](environment.md#hardware-geräte-und-gpus)).
- Eine Socket-Datei wird mit Warnung gemountet (wer sich verbindet, bekommt, was dahinter läuft), ebenso ein Verzeichnis mit aktiven Sockets: Mounten Sie nur, was der Agent braucht.

**Ordner einer anderen Maschine (sshfs).** Ein Workspace, ein Mount oder ein im Lauf hinzugefügter Ordner darf ein Ordner einer anderen Maschine sein:

- `--workspace sshfs://[USER@]HOST[:PORT]/PATH`
- `--mount sshfs://[USER@]HOST[:PORT]/PATH:DEST:ro|rw`
- `sandbox-ai workspace add [RUN] sshfs://... [--ro] [--name NAME]`

PATH ist auf jener Maschine absolut; `/~/DIR` ist ein Ordner in ihrem HOME; ohne PATH wird ihr HOME gemountet. HOST ist ein SSH-Ziel wie bei `ssh` (Ihre `~/.ssh/config` mit Aliasen, `User`, `Port`, `IdentityFile`, `ProxyJump` und die Schlüssel Ihres ssh-agent). Ein HOST ohne `USER@` und `:PORT`, der einen Host von `sandbox-ai hosts` nennt, wird erreicht, wie dieser Host erreicht wird (sein Benutzer, Port, `--identity` und die known_hosts von sandbox-ai).

- sandbox-ai führt `sshfs` auf diesem Host als Sie aus (nie in der Sandbox), mountet den Ordner in seinem eigenen Zustandsordner (`~/.local/state/sandbox-ai/remote/RUN/N/NAME`, nur Ihrer) und gibt der Sandbox diesen Ordner genau wie einen lokalen Workspace oder Mount: Jede Prüfung und Warnung, schreibgeschützt (`:ro`, `--ro`, `--workspace-ro`, der Sicherheitsmodus) und die Push-Prüfung eines Workspace gelten.
- Der Agent bekommt nie `/dev/fuse`, einen SSH-Schlüssel, den SSH-Agent oder die Verbindung, nur die Dateien. Ihr Verkehr geht von diesem Host über SSH, nicht durch den Proxy der Sandbox.
- **Schreibbar ändert und löscht der Agent Dateien auf jener Maschine** (der Start sagt es); schreibgeschützt ist sicherer.
- Der Host-Schlüssel wird immer geprüft (nie `StrictHostKeyChecking=no`; ein Host von `sandbox-ai hosts` lernt seinen ersten Schlüssel wie `sandbox-ai hosts`).
- **Passwörter:** In einem Terminal darf ssh nach Passwort oder Passphrase fragen. Der Start einer Sitzung im Terminal öffnet die Verbindung zuerst dort (ihr Supervisor läuft im Hintergrund, fragt nie und nutzt diese Verbindung zwei Minuten weiter). Ein Start der App, der Weboberfläche oder eines Skripts nutzt nur Schlüssel und sagt, was bei gescheitertem Login zu tun ist.
- **Aushängen:** wenn der Lauf endet (nach seinem Pod; auch was `workspace add` mountete, und durch `workspace remove`). Ein behaltener Start behält die Quelle und mountet sie bei `sandbox-ai resume` wieder. Läuft die Sandbox eines getöteten Launchers weiter, bleibt der Ordner gemountet, bis der Lauf beendet ist (`sandbox-ai stop`); `sandbox-ai gc` hängt aus, was beendete Läufe hinterließen. Unterhalb dieses Ordners wird nie rekursiv gelöscht.
- Ohne `sshfs` sagen der Start und `sandbox-ai doctor`, wie man es installiert (Debian/Ubuntu `apt install sshfs`, Fedora `dnf install fuse-sshfs`, Arch `pacman -S sshfs`).
- **macOS:** Das sshfs des Macs (macFUSE oder FUSE-T) mountet in Ihr HOME, das podman machine mit seiner VM teilt; ob die Dateifreigabe der VM einen FUSE-Mount durchreicht, hängt von diesem Anbieter ab (noch keine Daten: kein Live-Check-Schritt deckt es ab).
- **App:** **Andere Maschine…** in Workspace hinzufügen, **sshfs…** neben dem Projektordner und dem Zusatzordner des Boards. Das Ordnerfeld der Weboberfläche nimmt ebenfalls `sshfs://...`.

```bash
sandbox-ai claude --workspace sshfs://dev@build1/srv/project
sandbox-ai claude --mount sshfs://build1/~/datasets:/mnt/data:ro
sandbox-ai workspace add claude-1a2b3c4d sshfs://dev@build1:2222/srv/shared --ro
sandbox-ai workspace remove claude-1a2b3c4d sshfs://dev@build1:2222/srv/shared
```

**NFS und SMB.** `nfs://SERVER[:PORT]/EXPORT[/PATH]` und `smb://[[DOMAIN;]USER@]SERVER[:PORT]/SHARE[/PATH][?secret=NAME]` funktionieren an denselben Stellen (`--workspace`, `--mount ...:DEST:ro|rw`, `workspace add`; eine Quelle mit `;` oder `?` in der Shell quoten).

| Protokoll | Wie gemountet wird |
|---|---|
| NFS | Ohne root durch `fuse-nfs`, wenn installiert (oder `?mount=fuse`); sonst, oder mit `?mount=sudo`, durch den Kernel-Client über `sudo mount -t nfs` (`nosuid,nodev`, `ro` für schreibgeschützt, `port=`, `?vers=3\|4\|4.1\|4.2`). Soft: Ein fehlender Server lässt einen Aufruf nach 15 s x 3 scheitern, statt Launcher, Supervisor und App aufzuhalten (`soft,timeo=150,retrans=3`; `?hard=1` für einen Hard-Mount, NFS' eigenen Standard). |
| SMB | Durch den Kernel-Client über `sudo mount -t cifs` mit uid und gid Ihres Benutzers. Das Passwort kommt aus dem sandbox-ai-Geheimnis, das `?secret=NAME` nennt (`sandbox-ai secrets set NAME`), für den Mount in eine nur Ihnen lesbare Datei im Remote-Ordner von sandbox-ai geschrieben und gleich danach entfernt: nie auf einer Kommandozeile, nie in der Sandbox. Ohne Geheimnis: als Gast gemountet. |

- sudo fragt im Terminal eines Vordergrund-Starts nach Ihrem Passwort (`--no-tmux`). Der Supervisor einer Sitzung und die App nutzen `sudo -n`, das nie fragt: Dort braucht es eine sudoers-Regel, die Ihren Benutzer `mount` und `umount` ohne Passwort ausführen lässt (oder `fuse-nfs` für NFS), sonst sagt es der Start.
- Ausgehängt wird genauso (`sudo umount`). `sandbox-ai doctor` nennt, was hier NFS und SMB mountet. Unter macOS wird bisher nur sshfs unterstützt.

```bash
sandbox-ai claude --no-tmux --mount 'nfs://nas/export/datasets?vers=4.2:/mnt/data:ro'
printf '%s' 'the password' | sandbox-ai secrets set NAS_PW
sandbox-ai claude --no-tmux --workspace 'smb://CORP;alice@nas/projects/web?secret=NAS_PW'
```

**Vertrauensdialoge.** Claude und Codex fragen beim ersten Start in einem Verzeichnis, ob Sie ihm vertrauen. Sie haben die Workspaces selbst gewählt, daher markiert sandbox-ai `/work` und jedes `/workspaces/NAME` im HOME der Sandbox als vertrauenswürdig (`hasTrustDialogAccepted` in `~/.claude.json`, `trust_level = "trusted"` in `~/.codex/config.toml`); eine dort schon gespeicherte Entscheidung bleibt.

<a id="was-der-agent-erfaehrt-intromd"></a>
### Was der Agent erfährt: INTRO.md

Ein Agent kann nicht nutzen, wovon er nicht weiß. Jeder Start schreibt daher `/sandbox/session/INTRO.md` (in der Sandbox schreibgeschützt): jeden Ordner, jedes Toolchain, jeden MCP-Server, Dienst und jedes Gerät des Laufs, mit Ort in der Sandbox und Nutzung. Bei einem Toolchain: seine Befehle und ob seine Registries offen oder geschlossen sind (und warum: der Sicherheitsmodus, `--toolchain-offline`, offline). Sie nennt nur Sandbox-Pfade: keinen Host-Pfad, kein Geheimnis, keine Variable.

Der Agent liest beim Start eine Zeile, die die Datei nennt, dort, wo sein Harness Anweisungen liest, nie in einer Datei Ihres Repositorys:

| Agent | Wo die Zeile steht |
|---|---|
| Claude Code | verwaltete `/etc/claude-code/CLAUDE.md` |
| Codex | `-c developer_instructions` (nach Ihren eigenen `developer_instructions` der `config.toml` angefügt) |
| OpenCode, OpenCode 2 | `instructions` |
| Qwen Code | `--append-system-prompt` |
| DSH | System-Prompt |
| Goose | Top-Of-Mind-Datei |
| Hermes | ein in jeder Sitzung geladener Skill |
| OpenHands | Suffix der System-Nachricht |
| Pi | ein Abschnitt seines System-Prompts |
| oh-my-pi | ein Abschnitt seines System-Prompts |
| Mistral Vibe | ein Skill (`sandbox-ai-run`) neben denen der Kits |
| ZCode | ein Skill (`sandbox-ai-run`) neben denen der Kits |
| nanobot | ein immer geladener Skill |
| Letta Code | ein Mod von sandbox-ai |

Mit VPN oder Tor kommt zuerst der [Netzwerk-Hinweis](network.md#tor-nutzen), die Zeile danach.

Die Datei wird neu geschrieben, wenn im Lauf etwas hinzukommt oder wegfällt: `sandbox-ai toolchain attach|detach`, `mcp attach|detach --live`, `devices add|remove`, `workspace add|remove` (jeder sagt es).

```bash
sandbox-ai claude --toolchain go --mount ~/data:/mnt/data:ro --dry-run   # "intro": the file's text, where the agent reads the line
sandbox-ai claude --no-intro                 # this start without it
sandbox-ai defaults set agent_intro false    # no start tells its agent; --intro turns it on for one
SANDBOX_AI_INTRO=0 sandbox-ai claude         # the same for one environment (a script, a CI job)
```

- `--intro` und `--no-intro` gewinnen gegen `SANDBOX_AI_INTRO` (`0` oder `1`), das gegen `agent_intro` Ihrer Standardwerte gewinnt.
- Auf dem Board hat der Teil Agent das Kontrollkästchen *Dem Agenten sagen, was seine Sandbox hat* (an); Einstellungen > Neue Projekte schaltet den Standard für jeden Start aus.

<a id="sicherungspunkte-rueckgaengig-machen-was-ein-agent-getan-hat"></a>
### Sicherungspunkte: rückgängig machen, was ein Agent getan hat

Wenn ein Start beginnt, legt sandbox-ai einen Sicherungspunkt (Checkpoint) seiner beschreibbaren Workspaces an, auf dem Host, bevor der Agent schreiben kann: Er entsteht, während der Start alles andere vorbereitet (Image-Prüfung, MCP-Server, Proxy, Kits), und ist fertig, bevor der Agent läuft, kein Schreibzugriff des Agenten kann also hineingeraten. `sandbox-ai checkpoint restore NAME` setzt alles auf den Stand zurück, mit dem der letzte Start von NAME begann: jede Datei, jeden Ordner, jeden symbolischen Link, die Rechte und das eigene `.git` des Projekts (ein `git reset --hard`, `git clean -fdx` oder `rm -rf` des Agenten wird wie jede andere Änderung rückgängig gemacht).

```bash
sandbox-ai checkpoint restore web --dry-run    # what would change: M changed, A added, D deleted
sandbox-ai checkpoint restore web              # the same, asked, then put back
sandbox-ai checkpoint web --label "before the refactoring"   # one more, now (also while it runs)
sandbox-ai checkpoint list web                 # the checkpoints of web, newest first
sandbox-ai checkpoint diff ID                  # what changed since one (or `diff ID ID2`)
sandbox-ai checkpoint restore ID --path src/app.py    # only that file (or folder)
sandbox-ai checkpoint show ID [--files]        # when, why, its folders and sizes
sandbox-ai checkpoint delete ID [--yes]
```

- Ein Restore zeigt, was er ändert, und fragt (`--yes`, wo nichts fragen kann; `--dry-run` zeigt nur). Vor dem Schreiben legt er einen Sicherungspunkt des jetzigen Stands an, ein Restore lässt sich also mit der genannten ID rückgängig machen.
- `--path P` stellt nur P wieder her (relativ zu `/work`, oder `/work/...`, `/workspaces/NAME/...`, oder der Host-Pfad; wiederholbar).
- Ein Start, der läuft, während Sie wiederherstellen, bekommt einen Hinweis: Pausieren Sie ihn zuerst (`sandbox-ai pause NAME`).

| Startoption | Wirkung |
|---|---|
| `--no-checkpoint` | keiner bei diesem Start |
| `--checkpoint-every MINUTES` | einer alle so viele Minuten im Lauf (nur wenn sich etwas geändert hat) |
| `--checkpoint-mounts` | schließt die rw-`--mount`-Ordner ein |

| Standardwert (`sandbox-ai defaults set KEY VALUE`) | Bedeutung |
|---|---|
| `checkpoint_start` | true |
| `checkpoint_every` | 0: keine |
| `checkpoint_mounts` | false |
| `checkpoint_exclude` | Namen oder relative Pfade, die nie gesichert und von einem Restore nie berührt werden; Standard `node_modules`, `.venv`, `target`, `__pycache__` und andere Build-Caches |
| `checkpoint_days`, `checkpoint_count`, `checkpoint_gb` | Grenzen je Projekt: 30 Tage, 50 Sicherungspunkte (periodische gehen zuerst), 10 GiB Inhalt |

- Grenzen gelten nach jedem neuen Sicherungspunkt und durch `sandbox-ai gc`; der neueste Sicherungspunkt eines Projekts bleibt immer. `sandbox-ai gc --usage` zeigt die Größe der Speicher.
- Ein Sicherungspunkt füllt nie die Platte: Er hält an, bevor weniger als ein Hundertstel der Platte (1 bis 4 GiB) frei ist, sagt es und entfernt sofort, was er schrieb (der Start geht ohne ihn weiter; ein Ordner, dessen erster Sicherungspunkt nicht passt, wird genannt, bevor etwas kopiert wird). Ein mittendrin beendeter hinterlässt nichts.

**Wie sie gehalten werden**

- Ein Speicher je Projekt (sein Haupt-Workspace) in `~/.local/state/sandbox-ai/checkpoints/`: der eigene Zustand von sandbox-ai, den keine Sandbox bekommt, ein Agent kann einen Sicherungspunkt also weder lesen, ändern noch löschen.
- Der Inhalt jeder Datei wird einmal gehalten (per SHA-256), egal wie viele Sicherungspunkte und Ordner ihn halten; eine seit dem letzten Sicherungspunkt unveränderte Datei (gleiche Größe, mtime, ctime, Inode) wird nicht erneut gelesen.
- Große Dateien werden geklont, wo das Dateisystem es kann (Reflinks auf btrfs und XFS, clonefile auf APFS), sonst kopiert; nie ein Hardlink in einen Workspace.
- Symbolische Links werden als Links gehalten und nie verfolgt (auch nicht auf dem Weg zu einer Datei). Ein Restore schreibt nur innerhalb des Ordners, den er wiederherstellt: Jeder Ordner auf dem Weg wird ohne Verfolgen eines Links geöffnet (ein Link, den der Agent dorthin legte, wo ein Ordner war, wird durch den Ordner ersetzt), jede Datei wird neben ihren Platz geschrieben und darauf umbenannt, ihr Inhalt vorher gegen ihren Digest geprüft.
- **Nicht gehalten:** Besitzer, erweiterte Attribute, Hardlinks zwischen Dateien (als getrennte Dateien wiederhergestellt), Sockets, FIFOs und Geräte (als übersprungen genannt), Ordner eines anderen Dateisystems in einem Workspace (als übersprungen genannt), entfernte Ordner (sshfs, NFS, SMB).
- **Gemessen** auf ext4 mit 1 GB in 100.000 Dateien: erster Sicherungspunkt 7 s (jede Datei einmal kopiert), die nächsten 1,4 s, volles Restore 5 s. Ein Start wartet nur auf den Rest, wenn er bereit ist, seinen Agenten auszuführen.
- Entfernte Hosts: `sandbox-ai hosts run HOST checkpoint ...`; App und Weboberfläche bieten Sicherungspunkte… für die Starts jedes Hosts.

### Dateien vor dem Agenten verbergen

`--hide GLOB` hält Dateien der Workspaces aus dem Blick des Agenten, etwa eine `.env`, die ein Agent sonst läse und an sein Modell sendete. Beim Start wird jeder Workspace nach dem durchsucht, was die Globs treffen, und über jeden Treffer wird eine leere schreibgeschützte Datei (oder ein leerer schreibgeschützter Ordner) gemountet, nach dem Workspace selbst (Podman und Bubblewrap gleich). Der Agent liest eine leere Datei und kann sie nicht schreiben; die Datei auf dem Host bleibt unberührt.

```bash
sandbox-ai claude --hide .env --hide '.env.*' --hide '*.pem' --hide 'config/secrets/**'
sandbox-ai claude --hide .env --dry-run    # "hidden": what would be hidden now
```

- Ein Glob ohne `/` trifft einen Namen überall (`.env`, `*.pem`, `id_*`); einer mit `/` einen Pfad ab der Spitze des Workspace (`**` über Ordner). `node_modules` und `.git` werden nicht durchsucht.
- Die `"options"` der Projektdatei und das Board nehmen es ebenfalls. Wizard und Board schlagen `.env`, `.env.*`, `*.pem`, `*.key`, `id_rsa`, `id_ed25519`, `id_ecdsa`, `credentials*.json`, `.npmrc`, `.pypirc`, `.netrc`, `.git-credentials` vor.
- **Grenzen, beim Start genannt:** Eine nach dem Start angelegte Datei wird nicht verborgen; ein Symlink wird nie verfolgt, ein passender Link wird also genannt, nicht verborgen; eine verborgene Datei, die Git verfolgt, steckt weiter in den Objekten des Repositorys (`git show HEAD:.env`), was ebenfalls genannt wird; die Tests des Agenten sehen die leere Datei.
- **Der Agent verschiebt den Ordner einer verborgenen Datei** (in `node_modules`, unter anderem Namen): Jede verborgene Datei wird nach Gerät und Inode im Host-Zustand von sandbox-ai gemerkt (nie in einem Workspace); der nächste Start (auch `resume --restart`) sucht jede, die nicht mehr an ihrem Platz liegt, in allen Ordnern und verbirgt sie, wo sie jetzt liegt, solange ihr erster Pfad noch zu einem `--hide` passt (ohne das `--hide` wird sie freigegeben). Er nennt, was er neu verborgen hat. Ist das unmöglich (Komma oder Zeilenumbruch im neuen Pfad, die Grenzen der Suche erreicht, bevor sie gefunden wurde), wird der Start abgelehnt, mit dem Ausweg: zurückbenennen oder das `--hide` weglassen.
- **Ein im Lauf hinzugefügtes Verzeichnis** (`sandbox-ai workspace add`) bekommt dasselbe: Die Globs des Laufs werden dort durchsucht und Leerdateien über die Treffer gelegt, bevor die Sandbox den Ordner sieht (der Helfer von add mountet ihn zuerst in einem eigenen Mount-Namespace); `workspace remove` nimmt sie mit weg. Eine einzelne hinzugefügte Datei, die ein Glob trifft, wird mit Warnung hinzugefügt (Sie haben sie gewählt).
- Die Canary-`.env` des Laufs (`--canaries workspace`) wird nach der Suche angelegt und nie verborgen. `builtin:secret-files` (siehe [Regelwerke](approvals.md#regelwerke)) fragt stattdessen, bevor der Agent solche Dateien liest.

## Anmeldung und Zustand

Ohne Auth-Option werden die vorhandenen Zugangsdaten-Dateien des Agenten privat (Modus `0600`) in das HOME der Sandbox kopiert, wann immer sie noch keinen Login hat (das HOME eines neuen Starts immer; ein behaltener Start, `--state-dir` oder zurückkehrende Sitzung behält sein eigenes). Fehlende Dateien stoppen den Start nicht.

- Quelle ist der [Login-Speicher](#login-speicher-für-sandboxen), wenn er einen Login für den Agenten hält, sonst die Host-Dateien unten.
- Jede Kopie wird auf stderr mit Quelle und Ziel gemeldet, nie Inhalt; `--dry-run` listet geplante Kopien unter `auth_copies`.

| Agent | Host-Quelle | Ziel in der Sandbox |
|---|---|---|
| Codex | `~/.codex/auth.json` (`CODEX_HOME`) | `/root/.codex/auth.json` |
| Claude | `~/.claude/.credentials.json` (`CLAUDE_CONFIG_DIR`) | `/root/.claude/.credentials.json` |
| Claude-Metadaten | `~/.claude.json` (nur der Konto-Teil) | `/root/.claude.json` |
| OpenCode | `~/.local/share/opencode/auth.json` (`XDG_DATA_HOME`) | `/root/.local/share/opencode/auth.json` |
| Hermes | `~/.hermes/auth.json` (`HERMES_HOME`) | `/root/.hermes/auth.json` |
| DSH | `~/.dsh/.credentials.yaml` (`DSH_HOME`) | `/root/.dsh/.credentials.yaml` |
| Qwen Code | `~/.qwen/oauth_creds.json` (`QWEN_HOME`) | `/root/.qwen/oauth_creds.json` |
| Pi | `~/.pi/agent/auth.json` (`PI_CODING_AGENT_DIR`) | `/root/.pi/agent/auth.json` |

OpenCode 2, Goose, OpenHands, nanobot und Letta Code haben keinen Login, den sandbox-ai übernimmt: Nichts vom Host wird für sie kopiert (`--copy-auth` wird abgelehnt); geben Sie ihnen einen Schlüssel (`--api-key`) oder einen Modell-Server (`--llm`).

| Option | Wirkung |
|---|---|
| `-ca`, `--copy-auth` | Die Kopie verlangen; eine fehlende Primärdatei ist ein Fehler. Ein Login, der schon in einem wiederverwendeten Sandbox-HOME liegt, bleibt. |
| `-na`, `--no-auth` | Nichts kopieren. |
| `-af`, `--auth-file FILE` | Diese Datei an das Auth-Ziel des Agenten kopieren. |
| `-as`, `--auth-from-session NAME` | Den Login der Sitzung NAME (gleicher Agent) in die Sandbox kopieren; siehe [Logins der Sitzungen](#logins-der-sitzungen-aus-einer-sitzung-in-den-login-speicher-oder-einen-neuen-start). |
| `-st`, `--auth-setup-token` | Claude Code: mit dem Setup-Token anmelden, das `sandbox-ai login claude --setup-token` aufbewahrt; siehe [Claude-Setup-Token](#claude-setup-token-claude-setup-token). |
| `-ic`, `--import-codex-auth FILE` | Nur OpenCode: Codex-ChatGPT-OAuth in einen OpenCode-Login umwandeln. |
| `-cp`, `--copy SRC:DEST` | Eine beliebige Datei nach `DEST` relativ zum Sandbox-HOME kopieren. |
| `-S`, `--state-dir DIR` | Persistentes Sandbox-HOME (Ihnen gehörend, Modus `0700`, außerhalb des Workspace); ein Lauf zur Zeit (gesperrt). |

- OS-Keyrings werden nicht exportiert: Ein Agent, der seinen Login nur in einem Keyring hält, braucht zuerst einen dateibasierten Login.
- Von Claudes `.credentials.json` wandert nur der Login `claudeAiOauth`, nicht die OAuth-Token Ihrer MCP-Server.
- Host-Dateien werden nur gelesen, wenn sie außerhalb jedes Workspace, rw-Mounts und `--state-dir` liegen (`CODEX_HOME`, `CLAUDE_CONFIG_DIR`, `XDG_DATA_HOME` eingeschlossen).

**Claude-Login.** Der Launcher gibt auch aus, wie lange das kopierte Access-Token gültig ist. Ein abgelaufenes Access-Token ist kein Grund, sich neu anzumelden: Claude erneuert es bei der ersten Anfrage mit dem Refresh-Token. Sein Token-Endpunkt (`platform.claude.com`, bei älteren Versionen `console.anthropic.com`) ist einer der Provider-Hosts von Claude, in jedem Sicherheitsmodus offen, eine stundenlang ruhende Sandbox erneuert also ebenfalls.

**Das rotierende Refresh-Token im Gleichschritt halten.** Anthropic rotiert OAuth-Refresh-Token: Die Seite, die zuletzt erneuert, hält das einzige gültige Paar, das jeden anderen Halter erreichen muss, bevor er mit dem verbrauchten Token erneuert. Mit automatischem Kopieren oder `--copy-auth` hält der Launcher die `.credentials.json` der Sandbox und ihre Quelle (Host oder Login-Speicher) **während die Sandbox läuft** im Gleichschritt: Er sieht beide Dateien alle zwei Sekunden an (nur `lstat`) und vergleicht sie bei einer Änderung unter einer Sperre, die jeder sandbox-ai-Prozess auf dem Host teilt (`~/.local/state/sandbox-ai/claude-login.lock`):

| Lage | Ergebnis |
|---|---|
| Die Sandbox hat erneuert; die Quelle hält noch den Login, den beide zuletzt teilten | Das neue Paar geht sofort an die Quelle (eine danach gestartete Sandbox bekommt es, nicht das verbrauchte), aber nur, wenn es zum selben Konto wie der Login der Quelle gehört (unten). |
| Die Quelle hält einen anderen Login (Erneuerung einer anderen Sandbox, Claude auf dem Host, ein neues `sandbox-ai login claude`); die Sandbox hat seitdem nicht erneuert | Er geht in die Sandbox. Vor dem Erneuern liest Claude seine Credentials-Datei neu und nimmt ein neueres Paar daraus, statt sein verbrauchtes Refresh-Token zu senden. |
| Beide änderten sich | Die Quelle gewinnt. Dieses Compare-and-Swap heißt: Ein veraltetes Paar ersetzt nie ein neueres. |

**Nur dasselbe Konto.** Die Credentials-Datei nennt kein Konto, daher fragt der Launcher Anthropic, auf dem Host und nicht aus der Sandbox, wie Claude Code selbst (`GET https://api.anthropic.com/api/oauth/profile` mit dem Access-Token, TLS geprüft, kein Redirect, fünf Sekunden Timeout), zu welchem Konto und welcher Organisation das neue Access-Token der Sandbox gehört.

- Das Konto der Quelle kommt aus ihrer eigenen `~/.claude.json` (`oauthAccount`, nur gelesen; beim Login-Speicher die des Speichers) oder, wenn die keines nennt, aus derselben Frage mit dem Access-Token der Quelle, solange es gültig ist, höchstens einmal je Lauf.
- Nur wenn beide bekannt und gleich sind, wird das Paar zurückgeschrieben. Ein `/login` mit einem anderen Konto in der Sandbox oder vom Agenten untergeschobene Token bleiben in der Sandbox, und die Quelle behält ihren eigenen Login: "the sandbox holds a Claude login of another account (or one that could not be checked): not written back to the host; the host keeps its own login".
- Kann Anthropic nicht gefragt werden (Netz, Ratenlimit), wird auch nichts zurückgeschrieben; es wird bei der nächsten Änderung erneut gefragt (höchstens einmal pro Minute) und noch einmal am Ende des Laufs. Token erscheinen nie in diesen Hinweisen.

**Einzelheiten des Zurückschreibens**

- Was geschah, wird nach dem Lauf gemeldet (das Terminal des Agenten ist währenddessen belegt); derselbe Vergleich läuft am Ende noch einmal. Vor dem Start ersetzt der Login der Quelle den in einem wiederverwendeten Zustandsverzeichnis.
- Nur ein Paar, das neuer ist als das der Quelle, geht zurück, und nur wenn die Quelle beim Start des Laufs einen Login hatte. Nur der Login zählt, nicht die ganze Datei: Claude auf dem Host schreibt die Datei aus anderen Gründen neu (MCP-OAuth-Token), und das Zurückschreiben dann zu verweigern ließe den Host mit einem Refresh-Token zurück, das die Sandbox schon verbraucht hat ("Login expired" beim nächsten Start).
- Wurde ein Lauf mit persistentem HOME (`--state-dir`, Sitzungen) vor dem Zurückschreiben getötet, bemerkt es der nächste Start an einem privaten Protokoll von Token-Digests (`~/.local/state/sandbox-ai/login-sync.json`, keine Token) und schreibt zuerst das neuere Paar zurück. Ein Lauf, der den Login nicht teilte (`--no-auth`, anderes Konto), löscht dieses Protokoll.
- Nur typisierte Token-Felder (`accessToken`, `refreshToken`, `expiresAt`, `refreshTokenExpiresAt`) gehen zurück, atomar mit Modus `0600`, und nur aus einer regulären Datei begrenzter Größe, die kein Symlink ist, mit einem Ablauf höchstens 31 Tage voraus. In einem wiederverwendeten Sandbox-HOME untergeschobene Symlinks werden abgelehnt. Solange der Agent läuft, wird die Sandbox-Datei über Verzeichnis-Deskriptoren ohne Verfolgen eines Links gelesen und ersetzt (der Agent kann sein HOME jederzeit ändern).
- Token werden nie ausgegeben oder protokolliert; Sperre und `login-sync.json` halten keine. Ein gescheitertes Zurückschreiben wird gemeldet, ändert aber nie den Exit-Status des Agenten.
- `--no-auth` oder `--auth-file` lassen die Host-Datei unberührt. Host-Dateien anderer Agenten werden nie geschrieben.
- **Restrisiken:** Zwei Halter eines Logins, die innerhalb derselben zwei Sekunden erneuern, streiten weiter um sein Refresh-Token; ein kompromittierter Agent, der den Login selbst erneuert, könnte das neue Access-Token des richtigen Kontos mit einem Refresh-Token eines anderen Kontos koppeln (Anthropic bietet keine Möglichkeit, ein Refresh-Token zu prüfen, ohne es zu verbrauchen), und die Quelle wechselte bei ihrer nächsten Erneuerung zu diesem Konto; eine Erneuerung, zu der Anthropic nicht befragt werden kann, wird nicht zurückgeschrieben, und die Quelle hält dann ein verbrauchtes Refresh-Token.

**Vor dem Start** prüft der Launcher den Login, den die Sandbox bekommt. Fehlt er, sagt er es (`sandbox-ai login AGENT`); ist Claudes Refresh-Token abgelaufen, fragt er in einem Terminal, ob jetzt in einer Sandbox angemeldet werden soll, und hält diesen Login im Login-Speicher für alle späteren Sandboxen. Die Desktop-App fragt vor einem Start auf jedem Host: *Jetzt anmelden* führt dort `sandbox-ai login AGENT` in einem Terminal aus, und der Start geht weiter, wenn es mit einem Login endet; *Ohne Login starten* startet wie es ist.

**Codex ohne Login meldet sich zuerst an.** Ein interaktiver Codex-Start, dessen Sandbox keinen Login hat (keinen im Login-Speicher oder auf dem Host, keinen in seinem behaltenen HOME) und für den nichts anderes konfiguriert ist (kein `--no-auth`, `--auth-file`, `--copy-auth`, `--auth-from-session`, `--llm`, `--api-key`, kein `OPENAI_API_KEY` in seiner Umgebung, nicht `--offline`), führt in seinem Terminal zuerst Codex' Device-Anmeldung aus: die Seite (`https://auth.openai.com/codex/device`) und einen Einmalcode. Strg-C lässt sie aus (Codex zeigt dann sein eigenes Anmeldemenü). Dieser Login bleibt im HOME des Starts; `sandbox-ai login codex` auf dem Host hält einen für jede Codex-Sandbox.

### Login-Speicher für Sandboxen

Host und Sandboxen, die einen Login teilen, teilen auch sein rotierendes Refresh-Token: Wer zuerst mit demselben Token erneuert, meldet den anderen ab. Bei Claude gibt der Launcher jede Erneuerung weiter, solange Sandboxen laufen (oben); Logins von Codex und OpenCode werden erst am Ende eines Laufs zurückgeschrieben - ein erneuerter Codex-Login nur, wenn sein id_token (und ein Access-Token, das ein JWT ist) die Signatur von OpenAI trägt (auf dem Host gegen die veröffentlichten Schlüssel von OpenAI geprüft, einige Stunden gemerkt; nie aus der Sandbox) und das gespeicherte Konto und den gespeicherten Nutzer nennt, und ein geändertes Refresh-Token mit einem neueren signierten Token kommt. Ein Refresh-Token, das nicht das gespeicherte ist, löst der Host einmal ein, am Token-Endpunkt, den Codex selbst nutzt (TLS geprüft, Zeit und Größe begrenzt): Der Login wird nur übernommen, wenn das id_token der Antwort stimmt (Signatur, Aussteller, Zielgruppe, Ablauf) und das gespeicherte Konto und den gespeicherten Nutzer nennt, und die frischen Tokens der Antwort - nicht die des Agenten - kommen in den Speicher und in die eigene `~/.codex/auth.json` der Sandbox (oder das behaltene HOME der Sitzung), damit ihr Login weiter funktioniert; das Refresh-Token eines anderen Kontos, eine Ablehnung oder ein nicht erreichbarer Aussteller lässt den gespeicherten Login, eine Zeile sagt es, und der Lauf scheitert nicht. `sandbox-ai login AGENT` gibt den Sandboxen einen eigenen Login:

```bash
sandbox-ai login claude            # runs `claude auth login` inside a sandbox; open the link it shows
sandbox-ai login codex             # `codex login --device-auth` (no localhost callback needed)
sandbox-ai login opencode          # `opencode auth login`, with the frontier hosts allowed
sandbox-ai login claude -- auth login --console   # other login arguments after --
sandbox-ai login                   # every login of every agent in one table (= login --status)
sandbox-ai login --status claude   # only Claude's
sandbox-ai login --status --host nas      # those of a host of sandbox-ai hosts
sandbox-ai login --status --all-hosts     # this computer's and every host's, asked at once (a HOST column)
sandbox-ai login claude --logout   # forget it; sandboxes use the host's login again
sandbox-ai login claude --name work       # a second account beside it, kept as the login "work"
sandbox-ai claude --login work            # a start with that login (-lg; "login": "work" in .sandbox-ai.json)
sandbox-ai login give web claude --name work   # give it to the session web (its later starts keep it)
sandbox-ai login --status --json   # the same for programs (the desktop app reads it before a start)
```

**Jeder Login auf einen Blick.** `sandbox-ai login` (oder `login --status [AGENT]`) listet, je eine Zeile: den zentralen Login, den eigenen dieses Rechners, das Claude-Setup-Token, Secrets und Variablen Ihrer Umgebung, die einen Schlüssel oder ein Token eines Agenten halten, und den Login im HOME jeder laufenden oder behaltenen Sitzung. Spalten: wo er liegt, das Konto laut Datei, die Art, wie lange er hält (`5.0 h, renew 27 d`), sein Fingerabdruck (nie ein Token) und seine Verwendung:

- `in use: new starts` - was ein neuer Start ohne Login-Optionen bekommt (der zentrale Login, sonst der dieses Rechners); der einer Sitzung: `in use: this session`.
- `shadowed` - vorhanden, aber etwas anderes gewinnt: der Login dieses Rechners neben einem zentralen; die Login-Datei einer Claude-Sitzung neben einem Token oder Schlüssel, den sie bekam (Claude Codes Reihenfolge: ein eingeschalteter Cloud-Anbieter - `CLAUDE_CODE_USE_BEDROCK`, `_VERTEX`, `_FOUNDRY` -, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_API_KEY`, ein `apiKeyHelper`, `CLAUDE_CODE_OAUTH_TOKEN`, dann `~/.claude/.credentials.json`).
- `on request` - nur von einem Start genutzt, der ihn nennt (`--auth-setup-token`, `--secret-env CLAUDE_CODE_OAUTH_TOKEN=NAME`, `--api-key ...=NAME`, `--env NAME`), und dann gewinnt er gegen die Login-Datei.
- Auch ein Token oder Schlüssel im HOME einer Sitzung gewinnt über ihre Login-Datei (`CLAUDE_CODE_OAUTH_TOKEN`, `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN` oder ein eingeschaltetes `CLAUDE_CODE_USE_*` eines Cloud-Anbieters in `~/.claude/settings.json` "env", `~/.claude.json` oder einer rc-Datei - `=0` ist aus -, ein `apiKeyHelper` in `~/.claude/settings.json`), ebenso einer in `/work/.claude/settings.json` oder `settings.local.json` ihres Projekts (alle außer `CLAUDE_CODE_OAUTH_TOKEN`, den Claude Code von dort nicht nimmt; `~/.claude/settings.local.json` liest es nicht): die Zeile sagt welcher und wo, in der Reihenfolge von Claude Code (Cloud-Anbieter, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_API_KEY`, `apiKeyHelper`, `CLAUDE_CODE_OAUTH_TOKEN`), ein echtes Token zusätzlich als `a real token, readable by the agent`. `sandbox-ai login give RUN --unshadow` nimmt nur diesen Schlüssel heraus (gefragt) - der Rest der Datei, ihre Rechte und der Rest einer Zeile einer rc-Datei bleiben - und startet den Agenten neu; `login give` bietet dasselbe an.
- Auch einer, der einer laufenden Claude-Sitzung mit `sandbox-ai secrets give RUN SECRET --env --as CLAUDE_CODE_OAUTH_TOKEN` (oder `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`) gegeben wurde, gewinnt - ihre neuen Shells und ein darin neu gestartetes Claude Code haben ihn: die Zeile sagt `CLAUDE_CODE_OAUTH_TOKEN of secrets give --env`; `login give RUN claude` (oder `--unshadow`) nimmt ihn zurück und leert ihn in den Managed Settings der Sitzung.
- Ein Token, das die Projektdatei bei jedem Start gibt (`--secret-env CLAUDE_CODE_OAUTH_TOKEN=NAME`, gehalten von `secrets give ... --keep`), gewinnt ebenfalls: `login give` nimmt es dem laufenden Claude Code und nennt die Datei, aus der es heraus muss. Ein Start mit `--llm` nutzt diesen Modell-Server, nie einen Login: `login give` bietet seinen Start ohne `--llm` an (`resume RUN --restart --drop-option llm`).
- Ein Login, der einer laufenden Sitzung gegeben wurde (`login give RUN`), ist ab dann ihrer: was sie erneuert, geht zurück in den gegebenen Login (den zentralen oder den benannten), nie über den eigenen Login dieses Rechners oder den früheren des Starts; der Login einer anderen Sitzung (`--from-session`) wird nur in ihr erneuert.
- Claudes `/status` mit einem Token (`CLAUDE_CODE_OAUTH_TOKEN`, ein Setup-Token) zeigt `Managed settings (remote): fetch failed (403)` und `Organization policy: Couldn't refresh (403)`: ein solches Token ist nur für Inferenz (Scope `user:inference`), Anthropic verweigert ihm diese beiden Abfragen. Nicht der Verbindungs-Proxy.
- Benannte Logins: `sandbox-ai login AGENT --name NAME` hält ein weiteres Konto des Agenten neben dem unbenannten (`default`), in einem eigenen Speicher; `--logout --name NAME` vergisst nur dieses. Ein Start nutzt es mit `--login NAME` (oder `"login": "NAME"` in der Projektdatei bzw. `sandbox-ai defaults set login NAME`; je Agent `{"claude": "work"}`); was er erneuert, geht in genau diesen Login zurück. Ein Start, dessen benannter Login fehlt, bekommt keinen (er wird angeboten), nie ein anderes Konto. Sobald einer gehalten wird, hat die Tabelle eine Spalte LOGIN. Ein Agent `--with` nimmt das für seinen Agenten benannte Login (`{"claude": "work"}` in der Projektdatei oder den Defaults; ein einfacher Name gilt dem Haupt-Agenten, wie `--login`), ein Team-Mitglied das seines Starts. `login give RUN AGENT` ohne `--name` gibt das unbenannte Login und behält `--login default` für die späteren Starts, wenn Projektdatei oder Defaults ein anderes benennen. Auch ein Setup-Token lässt sich unter einem Namen halten (`login claude --setup-token --name NAME`, genutzt mit `--auth-setup-token --login NAME`). Eine mit einem benannten Login gehaltene Sitzung behält nach `--logout --name NAME` die Kopie in ihrem HOME (der Logout nennt sie).
- Auf einem Mac liegt Claude Codes eigener Login im Schlüsselbund: die Zeile sagt `in the Keychain` - Sandboxen können ihn nicht nutzen, `sandbox-ai login claude` gibt ihnen einen. Auf einem für die Tabelle zu schmalen Terminal steht jeder Login auf eigenen Zeilen. `session options NAME` warnt, wenn etwas in der Sitzung über ihren Login gewinnt.
- `--all-hosts` fragt jeden Host zugleich; einer, der nicht antwortet, ist eine rote Zeile mit dem Grund, einem älteren sandbox-ai dort wird im Terminal sein Update angeboten (App: Zugangsdaten › Agenten-Logins › Jede Anmeldung, *Jeder Rechner*; Web: Anmeldungen › *Jede Anmeldung auf jedem Rechner*).

**Eine Device-Anmeldung öffnet sich in Ihrem Browser.** Codex' Login ist eine Device-Anmeldung (ebenso Hermes' Nous-Portal-Login und Qwen-OAuth): Der Agent gibt eine Seite und einen Einmalcode aus und wartet, bis der Code dort eingegeben wurde.

- Im Terminal sagt `sandbox-ai login codex` beides noch einmal in eigenen Zeilen (der Code allein in seiner Zeile) und öffnet bei vorhandenem Desktop die Seite nach einem Tastendruck (`open it in your browser now? [Y/n]`, Enter ist ja) über `$BROWSER` (ein Programm, nie eine Shell-Zeile), `xdg-open` oder macOS' `open`.
- `SANDBOX_AI_LOGIN_BROWSER=open` öffnet ohne Frage, `=no` nie. Über SSH (kein Display) öffnet sich dort nichts: Öffnen Sie den Link auf dem Rechner, an dem Sie sitzen.
- Nur eine Device-Seite der eigenen Provider-Hosts des Agenten zählt; ein Link, den etwas anderes ausgab, wird nie geöffnet.
- **App:** Die Seite öffnet sich von selbst im System-Browser, und ein kleines Fenster zeigt den Code groß, mit *Code kopieren*, der Adresse und *Erneut öffnen*; es schließt sich, wenn die Anmeldung im Terminal gut endet. Der Code kommt aus dem Terminal (auch eines anderen Hosts), der Browser ist der dieses Rechners. Einstellungen › *Eine Device-Anmeldung öffnet ihre Seite in* wählt stattdessen den eigenen Login-Browser der App. Ein Lauf hinter Tor oder einem VPN öffnet seine Seite nie auf diesem Rechner.
- Der Tab eines Starts nimmt eine Device-Anmeldung für den eigenen Start nur, wenn der Launcher auf dem Host vor dem Lauf der Sandbox sagte, dass sein Agent keinen Login hat, und nur am Anfang seiner Ausgabe: Was eine Sandbox später ausgibt, wählt der Agent, und ein Code neben der echten Seite des Providers wäre die Anmeldung eines anderen (Device-Codes sind ein häufiges Phishing-Ziel).

**Wie der Speicher entsteht**

- Der Login läuft in einer Sandbox mit frischem HOME, ohne kopierte Zugangsdaten, ohne Projektkonfiguration und mit erlaubten Provider-Hosts des Agenten; Launcher-Optionen wie `--backend bwrap` oder `--podman-url URL` werden durchgereicht.
- Danach wird nur der Login aus diesem HOME genommen (bei Claude der Block `claudeAiOauth` und der Konto-Teil von `.claude.json`), ohne Symlinks zu folgen, und in `~/.local/share/sandbox-ai/auth/AGENT/` gehalten (Verzeichnisse `0700`, Dateien `0600`).
- Von da an bekommt jede Sandbox dieses Agenten ihren Login von dort, und Token, die eine Sandbox erneuert, gehen dorthin zurück; der eigene Login des Hosts wird weder genutzt noch geändert.
- Bei Codex und OpenCode gehen nur die erneuerten Token des gespeicherten Kontos zurück (Codex: `access_token`, `refresh_token`, `id_token` mit derselben `account_id`; OpenCode: OAuth-Token schon gespeicherter Provider), nie ein API-Schlüssel, ein anderes Konto oder ein neuer Provider. Ein Speicher ohne die Struktur des Agenten wird ignoriert.
- Ein persistentes HOME (`--state-dir`, Sitzung), das noch den Login hält, den es aus dem Speicher bekam, übernimmt neuere Token, die eine andere Sandbox zurückschrieb.
- Ein Workspace, der den Speicher enthält, wird mit Warnung gegeben (der Agent kann den Login ändern, den jede spätere Sandbox bekommt). Restrisiko: Sandboxen eines Agenten teilen den gespeicherten Login, ein Agent könnte ihn also für spätere Sandboxen ersetzen.
- Zwei gleichzeitig laufende Codex- oder OpenCode-Sandboxen streiten weiter um ein Refresh-Token; Claude-Sandboxen nur, wenn sie innerhalb derselben zwei Sekunden erneuern.
- `sandbox-ai login --status` zeigt, wie lange ein Claude-Login noch erneuert werden kann, wenn Claude die Angabe des Providers gespeichert hat (`refreshTokenExpiresAt`).

### Logins der Sitzungen: aus einer Sitzung in den Login-Speicher oder einen neuen Start

Eine angemeldete Sitzung (im Terminal eingetippt oder vom Host bekommen) hält diesen Login in ihrem HOME. sandbox-ai zeigt, welchen Login jede Sitzung nutzt, nimmt einen als zentralen Login oder gibt einem neuen Start den Login einer Sitzung:

```bash
sandbox-ai login --status --sessions           # per running or kept session: where its login came from, the account
sandbox-ai login --status --sessions --json    #   as the file says, kind, expiry, last refresh, a fingerprint
sandbox-ai login claude --from-session web     # web's login as the central Claude login: its account shown, then asked
sandbox-ai login codex --from-session web --yes --replace   # without asking; replacing a login of another account
sandbox-ai login claude --from-session web --host box        # a session on a host of sandbox-ai hosts, its store there
sandbox-ai claude --auth-from-session web      # a new start with web's login (copied in)
```

**`--status --sessions`** listet jede laufende oder behaltene Sitzung eines Agenten, den der Login-Speicher nimmt (Claude Code, Codex, OpenCode, Hermes, Qwen Code, Pi):

- woher ihr Login kam (der zentrale Login, der eigene dieses Rechners, eine Login-Datei, `from session X`, keiner);
- das Konto, wie die Datei es sagt (Claude: E-Mail und Organisation von `oauthAccount` in `.claude.json` und die Abo-Art; Codex: die `account_id` und die E-Mail der Claims des `id_token`, dekodiert, nicht verifiziert);
- Abo oder API-Schlüssel, wann das Access-Token abläuft, wann der Login zuletzt erneuert wurde.
- Nie ein Token: Ein Login wird durch seinen Fingerabdruck benannt (die ersten 8 Hex-Zeichen des SHA-256 seiner Token), so sind Sitzungen, die einen teilen, erkennbar (eine, die den zentralen Login teilt, sagt es).

**`login AGENT --from-session NAME`** zeigt dieses Konto zuerst und fragt (`--yes` fragt nicht, `--dry-run` zeigt nur).

- Ein zentraler Login eines anderen Kontos oder eines, dessen Konto sich nicht bestimmen lässt (ein API-Schlüssel), wird nur mit `--replace` ersetzt.
- `--expect FINGERPRINT` importiert nur den Login, der gezeigt wurde (App und Weboberfläche übergeben es nach ihrer Bestätigung).
- Claude nimmt den Block `claudeAiOauth` und den Konto-Teil von `.claude.json` (jeden Wert seines Typs), wie `sandbox-ai login` es tut.
- Eine Sitzung, die noch läuft, behält ihre Kopie: Erneuert sie dort, kann die zentrale Kopie aufhören zu funktionieren (ein Hinweis sagt es). Eine gestoppte Codex-, OpenCode-, Qwen-Code- oder Pi-Sitzung nimmt beim nächsten Start die neueren Token des zentralen Logins.

**`sandbox-ai login give RUN [AGENT] [--from-session NAME]`** gibt einer schon laufenden Sandbox einen Login (RUN: Startname oder Lauf-ID): den zentralen Login ihres Agenten oder mit `--from-session NAME` den, den eine andere Sitzung in ihrem HOME hat.

- Er wird in das HOME von RUN gelegt, wie ein Start ihn dort ablegt: dieselbe geprüfte Form, dieselben Dateien, Modus `0600`, neben die Datei geschrieben und über Verzeichnis-Deskriptoren darauf umbenannt, nie über einen Link, den der Agent gelegt haben könnte. Claudes Credentials-Datei behält, was sie sonst hält (die OAuth-Token seiner MCP-Server); seine `~/.claude.json` bleibt Claude überlassen.
- Der Login wird zuerst gezeigt (sein Konto, wie die Datei es sagt, sein Fingerabdruck, was er ersetzt; ein Login eines ANDEREN Kontos wird so genannt), dann gefragt (`--yes` fragt nicht, `--dry-run` zeigt nur, `--expect FINGERPRINT` gibt nur den gezeigten Login).
- Claude Code liest seine Login-Datei vor der nächsten Anfrage neu. Codex, OpenCode, Hermes, Qwen Code und Pi lesen ihre beim Start, der Agent wird also in der Sandbox neu gestartet: gefragt oder mit `--restart` (`sandbox-ai kits restart-agent RUN`; die Unterhaltung geht weiter); ohne nennt der Hinweis diesen Befehl.
- `--host HOST` tut es auf einem Host von `sandbox-ai hosts`, mit den Logins jenes Hosts.
- Kein Token wird gezeigt, protokolliert oder als Argument übergeben. Beide teilen dann den Login (der Hinweis zum rotierenden Token oben gilt); der zentrale Speicher nimmt nie ein anderes Konto aus einer Sandbox.
- Ein gestoppter Start (HOME behalten) nimmt den Login bei seinem nächsten Start: jetzt in sein behaltenes HOME gelegt (ein Setup-Token in seine gespeicherten Optionen).
- `--setup-token` (Claude) gibt stattdessen das zentrale Setup-Token; siehe [Claude-Setup-Token](#claude-setup-token-claude-setup-token).

```bash
sandbox-ai login give web                       # the central login of web's agent, shown, then asked
sandbox-ai login give api codex --from-session web --yes --restart   # web's login; codex started again inside api
sandbox-ai login give web --host box --dry-run  # on a host of sandbox-ai hosts: only shown
```

**`--auth-from-session NAME`** kopiert den Login von NAME in die neue Sandbox (ein fortgesetzter Start behält den Login in seinem HOME).

- Abo-Logins rotieren ihre Refresh-Token: Zwei Sandboxen, die einen Login außerhalb des Login-Speichers erneuern, können sich gegenseitig abmelden, der Start warnt also einmal und nennt den sichereren Weg (als zentralen Login importieren).
- Am Ende des Laufs gehen die erneuerten Token nur in das behaltene HOME von NAME zurück, wenn NAME dann nicht läuft (gestoppt, HOME behalten, unter seiner Sitzungssperre), der Login von NAME noch der hineinkopierte ist und der erneuerte Login zum selben Konto gehört (Codex: gleiche `account_id`; OpenCode und Pi: gleiche Provider und Konten; Qwen Code: gleiche Ressource; Claude: Anthropic nennt für beide dasselbe Konto). Das HOME einer laufenden oder pausierten Sitzung wird nie geschrieben.
- Eine Projektdatei darf `--auth-from-session` nicht setzen (eine Sitzung gehört diesem Rechner, nicht dem Projekt).

### Claude-Setup-Token (`claude setup-token`)

`claude setup-token` erzeugt ein langlebiges OAuth-Token (etwa ein Jahr, nur für Anfragen an das Modell: keine Remote Control, keine claude.ai-Konnektoren). Claude Code liest es aus `CLAUDE_CODE_OAUTH_TOKEN`. sandbox-ai bewahrt eins als eigenen Claude-Login auf und gibt es über den Verbindungsproxy: die Sandbox hat es nie.

```bash
sandbox-ai login claude --setup-token                  # asked on the terminal (not shown); or on standard input
sandbox-ai login claude --setup-token --make           # none at hand: claude setup-token runs in a sandbox, its token kept
sandbox-ai login claude --setup-token --from-secret MY_TOKEN   # taken from a secret of sandbox-ai secrets
sandbox-ai login claude --setup-token --host box       # kept on a host of sandbox-ai hosts
sandbox-ai login claude --setup-token --logout         # forgotten
sandbox-ai claude --auth-setup-token                   # a new start that uses it
sandbox-ai login give web claude --setup-token         # a session uses it: running at once, stopped at its next start
sandbox-ai login give web                              # back to the central login file (Claude Code started again)
sandbox-ai login --status --sessions                   # which token or login file each session uses (fingerprints)
```

Ein stattdessen gegebener API-Schlüssel der Claude Console (`sk-ant-api...`) ist kein Setup-Token: auf einem Terminal bietet sandbox-ai an, ihn als Secret `ANTHROPIC_KEY` aufzubewahren (das nächste freie `ANTHROPIC_KEY_N`, wo der Name vergeben ist), App und Web-Oberfläche mit einem Knopf; ein Start nutzt ihn dann mit `--api-key api.anthropic.com=ANTHROPIC_API_KEY=ANTHROPIC_KEY`.

Kein Token zur Hand: `--make` (oder nur Enter bei der Frage) führt `claude setup-token` in einer Sandbox auf diesem Terminal aus: mit dem angezeigten Link anmelden, das ausgegebene Token wird aufbewahrt und nie wieder gezeigt. **Claude setup token… › Jetzt eines erzeugen…** in der App und **Jetzt eines erzeugen…** im Web führen es in einem Terminal-Tab aus, auch auf einem Host.

**Was Claude Code tut** (geprüft mit Claude Code 2.1.358 und seiner Dokumentation):

- `CLAUDE_CODE_OAUTH_TOKEN` hat Vorrang vor der Login-Datei `~/.claude/.credentials.json`; nur `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_API_KEY`, ein `apiKeyHelper` und die Cloud-Anbieter kommen davor.
- Ein nur mit `sandbox-ai secrets set` aufbewahrtes Token ändert also keine Sitzung: sie behält ihren Login, bis sie das Token bekommt (`login give`). Eine Sitzung mit `--secret-env CLAUDE_CODE_OAUTH_TOKEN=NAME` behält dieses: `--status --sessions` zeigt es per Fingerabdruck und sagt, wenn es ein anderes als das zentrale Setup-Token ist.
- Claude Code schickt es als `Authorization: Bearer` (mit dem Beta-Header `oauth-2025-04-20`) an `api.anthropic.com`. Die Sandbox bekommt einen Platzhalter; der Proxy setzt dort das Token ein, wie bei `--api-key`.
- Die Variable liest es im Lauf aus seinen Einstellungen: sandbox-ai setzt sie in die verwalteten Einstellungen der Sitzung (`/etc/claude-code`, für den Agenten nur lesbar), die Vorrang vor seiner Umgebung haben. Ein laufendes Claude Code nimmt ein Token bei seiner nächsten Anfrage, ohne Neustart.
- Zurück zu einer Login-Datei wird die Variable leer gesetzt und Claude Code neu gestartet (gefragt, oder `--restart`; das Gespräch geht weiter).

**Aufbewahrt und gegeben:**

- Aufbewahrt in `~/.local/share/sandbox-ai/auth/claude-setup-token/` (Ordner `0700`, Datei `0600`), getrennt von `sandbox-ai login claude` (dessen `--logout` lässt das Token). Nie gezeigt, protokolliert oder auf eine Befehlszeile gelegt; benannt nach seinem Fingerabdruck (die ersten 8 Hex-Zeichen seines SHA-256).
- Ein API-Schlüssel (`sk-ant-api...`) wird mit seinem eigenen Weg abgelehnt (`--api-key api.anthropic.com=ANTHROPIC_API_KEY=NAME`).
- Ein Start mit `--auth-setup-token`, solange keiner hinterlegt ist, fragt einmal danach (Terminal; `--fix-only login:claude-setup-token`; das Terminal der App und des Webs) und geht weiter; `--from-secret NAME` eines Geheimnisses, das nicht hinterlegt ist, fragt zuerst nach diesem Geheimnis.
- `--auth-setup-token` braucht den Verbindungsproxy (kein `--no-proxy`, kein `--no-inspect api.anthropic.com`) und geht ohne `--llm`, ohne `ANTHROPIC_API_KEY` oder `ANTHROPIC_AUTH_TOKEN` (Claude Code nähme die zuerst) und ohne eigenes `CLAUDE_CODE_OAUTH_TOKEN`.
- `login give LAUF claude --setup-token` speichert `--auth-setup-token` in den Optionen der Sitzung und nimmt die Optionen heraus, die ihr ein anderes Token oder einen API-Schlüssel gaben; ein zurückgegebener Login nimmt `--auth-setup-token` heraus.
- Eine Sitzung, deren Proxy das Token im Lauf nicht nehmen kann (kein Proxy, ein sandbox-ai älter als 0.1.92), wird mit ihm neu gestartet, einmal gefragt (`sandbox-ai resume NAME --restart --auth-setup-token`).
- `resume NAME --secret-env VAR=SECRET` und `--api-key HOST=VAR=SECRET` kommen zu den gespeicherten Optionen wie jede andere Option einer Wiedergeburt.
- App: **Anmeldung…** im Rechtsklick auf den Terminal-Tab eines Claude-Starts und auf seine Zeile unter Sitzungen (was er jetzt verwendet, dann die zentrale Anmeldung, das Setup-Token oder die einer anderen Sitzung; gezeigt, gefragt, der Agent neu gestartet, wo nötig). Zugangsdaten › Anmeldungen der Agenten › **Claude-Setup-Token…** bewahrt es auf oder ersetzt es; für einen neuen Start Board › HOME und Anmeldung › Anmeldung aus › **Claude-Setup-Token** (`--auth-setup-token`; noch keins hinterlegt: es wird zuerst abgefragt). Web: **Anmeldung…** in der Zeile eines Starts, die Karte **Claude-Setup-Token** unter Anmeldungen. Ebenso für einen Host von `sandbox-ai hosts`.

**Wie die Login-Datei einer Sitzung gelesen wird:** Sie wurde von ihrem Agenten geschrieben, also ohne einem Link zu folgen (das HOME, jeder Ordner auf dem Weg und die Datei), nur reguläre Dateien, höchstens 1 MiB (`.claude.json` 64 MiB), mit denselben Strukturprüfungen wie `sandbox-ai login` geprüft; jeder gezeigte Wert ist eine maskierte Zeile. Nicht genommen: DSH, Goose, OpenHands, nanobot, Letta Code und OpenCode 2 (sie haben keinen Login, den sandbox-ai hält).

### Logins in einer Sandbox: Device-Codes und der eine weitergeleitete Callback

Ein Login, der *in* einer Sandbox gestartet wird (in ihrem Terminal getippt oder vom Agenten ausgeführt), kann keinen Browser-Callback an den eigenen Loopback der Sandbox nutzen: Der Browser des Menschen läuft außerhalb des Pods, und sein `127.0.0.1:1455` ist nicht der des Pods. Daher:

- `codex login` (ohne `--device-auth`, `--with-api-key` oder `--with-access-token`) führt in einer Sandbox Codex' Device-Code-Login aus und sagt das in einer Zeile auf stderr. `SANDBOX_AI_LOGIN_CALLBACK=1 codex login` behält den Browser-Login (sein Callback wird wie unten weitergeleitet).
- `gh auth login` und Qwen-OAuth sind schon Device-Logins; OpenCodes `auth login` und Hermes wählen, wo vorhanden, die Device- oder "headless"-Methode eines Providers.

**Der eine weitergeleitete Callback.** Eine Login-Seite, die der Agent mit `xdg-open` öffnet (eine Browser-Frage, siehe Freigaben), deren URL den Browser zurück an `http://127.0.0.1|localhost|[::1]:PORT/PATH` schickt (ein Parameter `redirect_uri`, `redirect_url` oder `callback`): Die Frage sagt es, und wenn Sie erlauben, startet sandbox-ai einen Einmal-Fänger auf der Maschine, auf der der Browser öffnet (CLI und App hier; *Hier öffnen* der App für die Sandbox eines anderen Hosts auf der Maschine der App; die Weboberfläche für einen Browser auf ihrer eigenen Maschine; für einen Browser auf einer anderen Maschine fragt die Weboberfläche nach der Adresse, auf der der Browser gelandet ist, und gibt diese eine Anfrage an die Sandbox, genauso geprüft).

- Er lauscht nur auf `127.0.0.1:PORT` und nimmt genau eine Anfrage an `PATH` innerhalb von 10 Minuten: eine Top-Level-Navigation mit dem richtigen `Host` und, wenn die Login-URL eines hat, dem eigenen `state` des Logins. Andere Pfade, Skript-Anfragen, ein anderer State und eine zweite Anfrage werden abgelehnt, und er wartet weiter auf die des Logins (nichts anderes kann ihn aufbrauchen).
- Er reicht die Anfrage nur an diese Sandbox weiter, über den Control-Socket des Laufs (anderer Host: `sandbox-ai approvals callback ID` über dessen SSH-Verbindung), der sie an `127.0.0.1:PORT` der Sandbox sendet und den eigenen Redirects des Agenten dort folgt. Er zeigt die Seite des Agenten (inert: kein Skript läuft; die Cookies des Browsers gehen nie hinein) und schließt dann.
- Die Host-Seite prüft erneut: eine erlaubte Browser-Frage einer laufenden Sandbox, derselbe Port und Pfad, einmal (`approvals/ID.callback`, gezeigt in `sandbox-ai activity` und im Report). Kein Tunnel, kein anderer Port. Ist der Port auf Ihrer Maschine belegt (oder lässt sich die Anfrage nicht weiterleiten), sagt die Antwort, stattdessen den Device-Code-Login zu nutzen.
- **In der Sandbox** geht der Callback an den Socket, der auf diesem Port lauschte, als Sie den Login erlaubten, und an keinen anderen. Die Antwort auf Ihr "Erlauben" nennt den Prozess ("in the sandbox codex (pid 12) takes it"); der Supervisor hält diesen Socket (`approvals/ID.listener`); ein Prozess, der den Port danach übernimmt oder auf der anderen Loopback-Adresse des Ports daneben lauscht, bekommt nichts ("more than one process listens on the callback's port" / "another socket listens ... than when you allowed the login": Login neu starten).
- Jedes Programm der Sandbox läuft als Benutzer des Agenten, ein Programm, das *vor* dem Agenten lauscht und selbst nach dem Login fragt, ist also nicht zu unterscheiden: Sehen Sie sich den Prozess an, den die Antwort nennt, und bevorzugen Sie den Device-Code-Login, wenn Sie Code ausführen, dem Sie nicht trauen.

## Kits, Projekt-Memory und Plugins

Jede Sandbox kann Skills, Agenten, Befehle und Prompts des Agenten mitbringen, das Gedächtnis des Agenten je Projekt halten und Plugins aktivieren, ohne das eigene `~/.claude`, `~/.codex` oder `~/.config/opencode` des Hosts preiszugeben.

**Kits.** Ein Kit ist ein Verzeichnis mit je einem Unterverzeichnis je Agent:

```text
~/.local/share/sandbox-ai/
  home/claude/                  default kit: part of every Claude sandbox
    skills/sandbox-example/SKILL.md
    agents/  commands/  CLAUDE.md  marketplaces.json
  home/codex/                   skills/  prompts/  AGENTS.md
  home/opencode/                skills/  agents/  commands/  AGENTS.md  marketplaces.json
  kits/review/claude/           --kit review
  kits/review/codex/
```

| Im Kit | Claude | Codex | OpenCode |
|---|---|---|---|
| `skills/NAME/SKILL.md` | `~/.claude/skills` | `~/.agents/skills` | `~/.config/opencode/skills` |
| `agents/NAME.md` | `~/.claude/agents` | — | `~/.config/opencode/agents` |
| `commands/NAME.md` | `~/.claude/commands` | — | `~/.config/opencode/commands` |
| `prompts/NAME.md` | — | `~/.codex/prompts` | — |
| Memory-Vorlage | `CLAUDE.md` | `AGENTS.md` | `AGENTS.md` |
| `marketplaces.json` | Marktplätze und Plugins | — (noch nicht) | npm-Plugins |
| `hooks/` ([nach Freigabe](#hooks-in-kits)) | `hooks.json` und die Skripte, die sie ausführt | `hooks.json` und die Skripte, die sie ausführt | Plugin-Module (`*.js`, `*.mjs`, `*.ts`) |

OpenCode 2 nimmt Skills, Agenten und Befehle eines Kits wie OpenCode; die anderen acht Agenten nehmen seine `skills/` (der Abschnitt jedes Agenten oben nennt seinen Ordner) und eine Memory-Vorlage.

- Der erste Start eines Agenten legt sein Standard-Kit aus den Vorlagen von sandbox-ai an: ein Beispiel-Skill (`sandbox-example`, der dem Agenten die Sandbox erklärt), eine Memory-Vorlage und für Claude der offizielle Anthropic-Marktplatz und das Demo-Plugin von sandbox-ai. Ändern oder löschen Sie sie; ein vorhandenes Standard-Kit wird nie wieder geändert, ein gelöschtes Beispiel bleibt gelöscht.
- **Eingebauter Skill `sandbox-ai`** in jeder Sandbox (ausgeliefert in `sandbox/builtin/AGENT`, mit sandbox-ai aktualisiert): wie man in der Sandbox arbeitet, was geteilt wird, wie Netz, Sicherheitsmodus (auch einer, der im Lauf geändert wird), Proxy, Datenschutzprüfung, Canaries, Hardware, Displays, Toolchains, MCP-Server, andere Agenten (auch im Lauf hinzugefügte), Bridges und Sitzungen sich verhalten und welche Startoption oder welchen `sandbox-ai`-Befehl der Mensch wofür braucht (die Tabelle an seinem Ende; jede Befehlszeile darin wird von den eigenen Parsern von sandbox-ai geparst). Jeder Agent neben dem Haupt-Agenten (`--with AGENT`, oder `agents add`, wo sein Ordner eingebunden ist) bekommt seine eigene Kopie als `sandbox-ai-AGENT` dort, wo er Skills liest; ein Resume bindet den aktuellen neu ein, und ein Start auf einem älteren Host (`hosts run`) sagt, dass er den Skill dieses Hosts bekommt, und bietet dessen Update an. Ein Skill namens `sandbox-ai` in einem Ihrer Kits ersetzt ihn.
- Die Kopien der fünfzehn Agenten und ihre Beispiel-Skills werden aus einer Quelle geschrieben, `scripts/skill_source/` (gemeinsamer Text einmal, die Fakten jedes Agenten in `agents.json`, sein eigener Abschnitt in `agents/AGENT.md`), durch `scripts/gen_skills.py` (`--check` listet eine abweichende Kopie). Die erzeugten Dateien sind eingecheckt, höchstens 560 Zeilen und 54 KiB je Datei (ein Agent liest sie bei jedem Start: kurz und präzise).

```bash
sandbox-ai claude                             # default kit only
sandbox-ai claude --kit review --kit python   # plus two named kits
sandbox-ai codex --kit-dir ~/my-kits          # plus ~/my-kits/codex
sandbox-ai claude --no-default-kit --kit review
```

**Zusammenführen und Sicherheit**

- Die Einträge aller Kits werden zusammengeführt. Derselbe Skill-, Agent-, Befehls- oder Prompt-Name aus zwei Kits oder zwei Memory-Vorlagen stoppen den Start mit einer Meldung, die beide Kits nennt; nichts wird stillschweigend ersetzt.
- sandbox-ai kopiert die Einträge in einen privaten Snapshot und mountet ihn **schreibgeschützt**: Der Agent kann sie nutzen, nicht ändern.
- Ein Kit-Eintrag darf ein Symlink sein (praktisch für einen Skill in einem Git-Checkout); unterhalb eines Eintrags wird kein Link verfolgt (die Kopie enthält die eigenen Dateien des Eintrags).
- Weder ein Kit noch ein Link-Ziel darf in einem Workspace, einem rw-Mount oder dem `--state-dir` liegen, und keines davon darf in einem Kit oder Speicher liegen.
- Ein Kit-Eintrag, eine Memory-Vorlage, `marketplaces.json` oder `--kit-dir` wird Link für Link verfolgt, und der Start hält an einem Link, der in einem Ordner liegt, den eine Sandbox beschreiben kann oder konnte (ein Workspace dieses oder eines früheren Laufs, einer jetzt laufenden Sandbox oder einer behaltenen Sitzung): Ein Agent, der in Ihrem Checkout arbeitet, könnte den Ordner des Skills durch einen Link auf `~/.ssh` ersetzt haben. Die Meldung nennt den Link; prüfen Sie ihn, lassen Sie dann das Kit auf den echten Ordner zeigen oder kopieren Sie den Skill ins Kit (`sandbox-ai kits add-skill`). Ein Link auf einen echten Ordner in einem solchen Checkout funktioniert weiter, mit dem Hinweis, dass alles, was ein Agent dort schreibt, jede Sandbox mit dem Kit erreicht.
- Schleifen, mehr als 5000 Dateien oder 64 MiB stoppen den Start. Namen, die nur für einen anderen Agenten funktionieren (z. B. `prompts/` in einem Claude-Kit), werden gemeldet und ignoriert. Verzeichnisnamen, die `--kit` akzeptiert: Buchstaben, Ziffern, `_`, `.`, `-`.

**Projekt-Memory.** Die Memory-Datei des Agenten (`~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md`, `~/.config/opencode/AGENTS.md`) und Claudes Auto-Memory (`~/.claude/projects/-work/memory/`) werden je Projekt (der erste Workspace) in `~/.local/state/sandbox-ai/memory/NAME-HASH/AGENT/` gehalten.

- Der erste Lauf eines Projekts startet aus der Memory-Vorlage des Kits; ab dann gehört die Datei dem Projekt.
- Der Agent arbeitet auf einer Kopie. Nach dem Lauf werden die Dateien, die er änderte oder löschte, in das Memory des Projekts übernommen, nie in ein Kit oder das eigene Memory des Hosts. Symlinks, Spezialdateien und mehr als 1000 Dateien oder 16 MiB werden nicht übernommen.
- Zwei Sandboxen eines Projekts behalten beide ihre Änderungen: Nur Dateien, die ein Lauf änderte, werden geschrieben, und eine gelöschte Datei wird nur entfernt, wenn niemand sie inzwischen änderte.
- All das liest und schreibt das HOME, ohne einem vom Agenten untergeschobenen Symlink zu folgen, auch einem beim Kopieren getauschten.
- Stirbt der Launcher vor dem Speichern, behält ein persistentes HOME (ein behaltener Start, `--state-dir`, Sitzung) die Änderungen für seinen nächsten Start; ein am Ende verworfenes HOME (`--no-keep`) verliert sie.
- `--no-memory` startet ohne Projekt-Memory; `sandbox-ai doctor` zeigt das Memory des Projekts im aktuellen Verzeichnis.

**Claude-Plugins.** Marktplätze und Plugins werden in der `claude/marketplaces.json` eines Kits deklariert, im Format von Claudes `extraKnownMarketplaces` plus einer Plugin-Liste:

```json
{
  "marketplaces": {
    "claude-plugins-official": {"source": {"source": "github", "repo": "anthropics/claude-plugins-official"}},
    "sandbox-ai": {"source": {"source": "directory", "path": "/sandbox/marketplace"}}
  },
  "plugins": ["sandcastle@sandbox-ai"]
}
```

- Quellen: `github` (`repo`), `git` und `url` (nur `https://`) und der eigene Marktplatz von sandbox-ai (`/sandbox/marketplace`).
- `sandbox-ai plugins claude` installiert alles, was das Standard-Kit und alle Kits deklarieren, in den Plugin-Speicher `~/.local/share/sandbox-ai/plugins/claude`: Es führt `claude plugin marketplace add` und `claude plugin install` in einer Sandbox ohne Login, ohne Projekt und mit Netzzugang nur zum Host des Marktplatzes aus (Host-Gruppe GitHub oder der Host einer `git`-/`url`-Quelle).
- Jede Claude-Sandbox bekommt dann `cache` und `marketplaces` des Speichers schreibgeschützt und aktiviert genau die Plugins, die ihre Kits nennen; ein für ein anderes Kit installiertes Plugin bleibt aus.
- Marktplätze aktualisieren sich in einer Sandbox nicht selbst; `sandbox-ai plugins claude --update` tut es.

```bash
sandbox-ai plugins claude             # install what the kits declare
sandbox-ai plugins claude --update    # also update marketplaces and plugins
sandbox-ai plugins claude --kit egm   # also what the built-in kit egm declares
sandbox-ai plugins --status           # declared vs. installed, per kit
sandbox-ai plugins claude -- list     # any `claude plugin ...` command on the store
```

- Das Demo-Plugin `sandcastle@sandbox-ai` fügt `/sandcastle` hinzu: einen Roboter, der in seiner Sandbox Sandburgen baut. Eine Claude-Sandbox, die vor `sandbox-ai plugins claude` gestartet wurde, sagt, welche deklarierten Plugins fehlen.

**`egm@sandbox-ai`:** Googles [Elephant-Goldfish Model](https://github.com/google/elephant-goldfish-model) (Apache-2.0), aus dem Marktplatz von sandbox-ai: Skills und Reviewer-Subagenten, um eine Design-Spezifikation zu entwerfen und von Subagenten ohne den Kontext der Unterhaltung prüfen zu lassen (`/egm:egm-brainstorm`, `/egm:egm-draft`, `/egm:egm-review`).

- Aus, solange kein Kit es nennt. Das **eingebaute Kit `egm`** (in `sandbox/builtin/kits/egm/claude`; ein eigenes Kit `egm` ersetzt es) tut es, die Wahl braucht also keine eigene Datei:

```bash
sandbox-ai plugins claude --kit egm   # install it: fetches the pinned commit from GitHub
sandbox-ai claude --kit egm              # enable it (or name kit egm in sandbox-ai wizard edit, part k)
```

- Auf einen Upstream-Commit gepinnt; die Installation holt ihn von GitHub (das einfache `sandbox-ai plugins claude` lässt eingebaute Kits aus, erreicht GitHub dafür also nie). Es nutzt Modell und Login der Sandbox, keinen zusätzlichen Dienst oder Schlüssel.
- Für jede Claude-Sandbox `"egm@sandbox-ai"` in `plugins` der `claude/marketplaces.json` des Standard-Kits eintragen.
- Nur Claude: Kits geben Codex jetzt Plugins (unten), aber der gepinnte Commit von egm (2026-11-03) wurde für Codex nicht geprüft; sein OpenCode-Adapter ist experimentell, an ein OpenCode-Release gebunden und in eine eigene Konfiguration statt als npm-Plugin installiert.

**`superpowers@sandbox-ai`:** [obra/superpowers](https://github.com/obra/superpowers) 7.0.1 (MIT) als Claude-Plugin, gepinnt auf den Commit seines Tags, mit seinem SessionStart-Hook (er gibt den Skill `using-superpowers` als Kontext aus, sonst nichts; er läuft erst, wenn Sie ihn mit `sandbox-ai plugins claude trust-hooks` freigeben).

- Kein Kit aktiviert es: Nennen Sie es in einem eigenen Kit (`sandbox-ai kits add-plugin mine superpowers@sandbox-ai`). Das eingebaute Kit `superpowers` bringt dieselben Skills ohne Plugin oder Hook, für jeden Agenten (unten).
- Weitere gewünschte Werkzeuge (MCP-Server, Kits, Dienste) und wo jedes steht: [INTEGRATIONS.md](../../../INTEGRATIONS_DE.md).

### Skills von Dritten: eingebaute Kits für jeden Agenten

sandbox-ai liefert geprüfte Kopien von Skills Dritter als **eingebaute Kits**, dieselben Dateien für jeden Agenten.

- Jedes Kit enthält die Dateien eines Upstream-Commits, unverändert und mindestens 14 Tage alt (`kit.json` listet jede Datei mit SHA-256 und Git-Blob-ID; `NOTICE` und die Upstream-`LICENSE` daneben).
- Ein Start kopiert seine Skills schreibgeschützt in den Skills-Ordner des Agenten (`~/.claude/skills`, `~/.agents/skills`, ...): Zur Laufzeit wird nichts installiert oder geholt.
- **`superpowers`, `security-audit` und `hallmark` sind Teil jedes Starts jedes Agenten** (ihr `kit.json` sagt `"default": "on"`). Eines lassen Sie mit `--skip-kit NAME` aus, alle mit `--no-default-kit`; ein Skill Ihres eigenen Kits mit demselben Namen ersetzt ihre (der Start sagt es). `--kit superpowers-plugin` ersetzt die Kopie von superpowers.
- Die anderen sind **aus**, bis ein Start sie nennt: Die Beschreibung jedes Skills steuert jede Sitzung, und manche sind Werkzeuge für Sicherheitstests oder bringen Dienste.

| Kit | Skills | Upstream (Lizenz) |
|---|---|---|
| `hallmark` | hallmark: Webseiten und UIs, die gestaltet aussehen, nicht generiert (sloplint) | Nutlope/hallmark (MIT) |
| `hallmark-hook` | Hallmarks Lint-Hook beim Bearbeiten, nur Claude; läuft nach Freigabe | (sandbox-ais Anbindung von Hallmarks Hook) |
| `superpowers` | brainstorming, writing-plans, executing-plans, test-driven-development, systematic-debugging, requesting/receiving-code-review, using-git-worktrees, subagent-driven-development und mehr (14) | obra/superpowers 7.0.1 (MIT) |
| `playwright-skill` | playwright-skill: Browser-Automatisierung mit Playwright-Skripten | lackeyjb/playwright-skill (MIT) |
| `hyperframes` | hyperframes, hyperframes-cli, hyperframes-registry, media-use, figma, slideshow, remotion-to-hyperframes: Video aus HTML | heygen-com/hyperframes 0.8.214 (Apache-2.0) |
| `security-audit` | security-audit: Anleitung und vollständige Quellcode-Audits | cloudflare/security-audit-skill (MIT) |
| `design-system` | design-system: ein Design-System prüfen, dokumentieren, erweitern | anthropics/knowledge-work-plugins (Apache-2.0) |
| `ffuf` | ffuf-web-fuzzing: der Web-Fuzzer ffuf in autorisierten Tests | jthack/ffuf_claude_skill (MIT laut README) |
| `tdd` | tdd: testgetriebene Entwicklung (überschneidet sich mit test-driven-development von superpowers) | mattpocock/skills (MIT) |
| `bughunter` | 83 Skills und 15 Befehle für Bug-Bounty und externe Red-Team-Arbeit: Recon, ein Skill je Schwachstellenklasse, OSINT, Validierung, Berichte (standardmäßig aus; nur autorisierte Ziele) | elementalsouls/Claude-BugHunter 2.1.0 (MIT-Code, CC BY 4.0-Inhalt) |
| `cloudflare` | 24 Skills zum Bauen auf Cloudflare: Workers, Wrangler und die `cf`-CLI, Durable Objects, Agents SDK, Speicher- und Datenprodukte, Cloudflare One, Turnstile, E-Mail, Web-Performance (standardmäßig aus; meist Wegweiser zur aktuellen Dokumentation) | cloudflare/skills 1.0.4 (Apache-2.0) |
| `trailofbits` | 75 Skills von Trail of Bits: statische Analyse (Semgrep, CodeQL, SARIF), das Fuzzing-Handbuch, Smart-Contract-Audits, Constant-Time- und Krypto-Review, YARA, Abhängigkeits- und CI-Audits, Trailmark-Codegraphen (standardmäßig aus; die Werkzeuge, die sie bedienen, sind nicht installiert; CC BY-SA 4.0, Weitergabe unter gleichen Bedingungen) | trailofbits/skills (CC BY-SA 4.0) |
| `specterops` | 60 Skills: Windows/macOS/Linux-Tradecraft, Cobalt-Strike-/Mythic-/Outflank-C2-Entwicklung, BOF- und Electron-Payload-Arbeit, offensive Infrastruktur, OSINT, Berichtserstellung/Timelines, Reverse Engineering (Binary Ninja/Ghidra MCP), SCCM, CWE/OWASP/OpenSSF/Go/C++-Code-Review (standardmäßig aus; nur autorisierte Tests) | SpecterOps/skills (Apache-2.0) |
| `osint` | osint-autopilot (ein Lauf der ganzen externen OSINT-Pipeline für eine Domain, mit Befundtabelle und Arbeitsmappe als Ergebnis) und sechs Leitfäden: Cloud, E-Mail, Identity-Provider, Organisation, Risikowert, Monitoring (standardmäßig aus; nur autorisierte Ziele) | elementalsouls/Claude-OSINT (MIT-Code, CC BY 4.0-Inhalt) |
| `elevenlabs` | 13 Skills für die Sprach-APIs von ElevenLabs: Text zu Sprache, Sprache zu Text, Sprach-Agenten, Speech Engine, Realtime-Modelle, Soundeffekte, Musik, Voice Changer, Voice Isolator, Synchronisation, ein Umzug von OpenAI-Sprache, Onboarding, API-Schlüssel (standardmäßig aus; braucht Ihren API-Schlüssel) | elevenlabs/skills (MIT) |

```bash
sandbox-ai claude --kit hallmark                    # or any other agent; several --kit at once
sandbox-ai codex --kit tdd                          # and superpowers' TDD skill: different names, each switchable
sandbox-ai claude --skip-kit hallmark               # every start's kits but hallmark
sandbox-ai kits show hyperframes                    # what it brings per agent
```

- **Für ein Projekt:** `"options": ["--kit", "NAME"]` in seiner `.sandbox-ai.json`. In der App wählen Sie das Kit auf der Seite Kits & Plugins und *Im aktuellen Projekt verwenden* (Anwenden des Boards schreibt es). Entfernen Sie das `--kit` wieder, um es auszuschalten.
- **Hooks** bleiben aus: Kein Kit führt einen aus, außer `hallmark-hook` nach `sandbox-ai kits trust-hooks hallmark-hook`.
- **Telemetrie** dieser Skills ist in jeder Sandbox aus (siehe [Telemetrie der Agenten](observe.md#telemetrie-der-agenten)).
- Die Werkzeuge, die manche Skills steuern, sind nicht in den Agent-Images und werden von einer Sandbox nie heruntergeladen; bauen Sie sie einmal in eine Variante:

```bash
sandbox-ai images recipe hyperframes --from claude && sandbox-ai build hyperframes   # the hyperframes CLI 0.8.214
sandbox-ai claude --image-variant hyperframes --kit hyperframes                      # (and hallmark's render tier)
sandbox-ai images recipe playwright --from claude && sandbox-ai build playwright     # Playwright 1.65.2
sandbox-ai claude --image-variant playwright --kit playwright-skill
```

- Beide Rezepte installieren aus den eigenen Lockfiles von sandbox-ai (`sandbox/recipes/`, jedes npm-Paket per SHA-512 gepinnt, `npm ci --ignore-scripts`) mit Chromium und FFmpeg aus Debian. Der signierte MCP-Server `playwright` ist der andere Weg zu einem Browser.
- ffuf: `sandbox-ai images extend AGENT --add-apt ffuf`.
- bughunter (`--kit bughunter`) ist für Hosts, die Sie testen dürfen: Erlauben Sie nur diese (`--allow-host`). Seine Befehle sind für Claude Code und OpenCode; `sandbox-ai mcp add burp` und die Katalog-Server ffuf, nuclei, nmap und sqlmap passen zu seinen Skills; was er den Agenten zu installieren heißt, geht durch den Paketwächter (sein Review listet die Namen, denen man misstrauen sollte).
- cloudflare (`--kit cloudflare`) liest die Dokumentation von Cloudflare und ruft deren API auf; ein Start braucht daher die Hosts, die er erreichen soll (`--allow-host`): `developers.cloudflare.com` für jeden Skill; `api.cloudflare.com` (mit einem Token von Ihnen, `--secret-env`) für `wrangler`, `cf-cli`, `basin`, `cloudflare-email-service` und die Skripte von `turnstile-spin`; `challenges.cloudflare.com` und `dash.cloudflare.com` für `turnstile-spin`; `api.sql.cloudflarestorage.com` für `basin`-SQL; `--allow-npm` für `cf` und `wrangler`; `github.com` für `nextjs-on-cloudflare`. Der MCP-Server von Cloudflare (`https://mcp.cloudflare.com/mcp`, den mehrere Skills nutzen, wenn er da ist) gehört nicht zum Kit: Fügen Sie ihn mit `sandbox-ai mcp` und dem nötigen Netzwerk hinzu. Weggelassen: `persist-skill.sh` von turnstile-spin (es klont zur Laufzeit den HEAD des Upstreams); überspringen Sie dessen Schritt 11, der auch eine gehostete `prompt.md` aus dem Web installieren würde.
- trailofbits (`--kit trailofbits`): die Skills erwarten Werkzeuge, die nicht installiert sind (semgrep, codeql, uv, trailmark, clang, AFL++, slither, yara-x, Burp Suite, apktool, gh, codex oder agy ...): Ergänzen Sie, was Sie brauchen, mit `sandbox-ai images extend` oder dem Paketwächter, und erlauben Sie nur die Hosts, die eine Aufgabe braucht. Skills, die die Subagenten, Skripte oder Workflows ihres Plugins brauchen (19, zum Beispiel patching-bugs, regression-hunt, c-review, rust-review, zeroize-audit), sind weggelassen, ebenso `supply-chain-risk-auditor` (es liest bei jedem Lauf den `gh`-Login mit `gh auth token` und sendet ihn ohne Rückfrage an api.github.com) und `yara-rule-authoring` (es verweist auf eine README, die nicht im Kit liegt); `semgrep-rule-variant-creator` arbeitet von Hand (sein Plugin-Workflow ist nicht dabei), und `{baseDir}` in etwa einem Dutzend Skills ersetzt nur Claude Code (sonst ist es der Ordner des Skills); `firebase-apk-scanner` prüft die Endpunkte eines Firebase-Projekts, nur für autorisierte Ziele; die Dateien stehen unter CC BY-SA 4.0 (Weitergabe unter gleichen Bedingungen), siehe `THIRD-PARTY.md`.
- specterops (`--kit specterops`) ist, wie bughunter, für Hosts und Systeme, die Sie testen dürfen. 21 der 81 Skills des Upstreams fehlen (`docs/skills-review.md`#specterops): `go-review`, die `bloodhound`/`openhound`-Familie (auch `bloodhound-analysis`) und die fünf Phishing-/Vishing-Pretext-Skills samt `phishing-campaign-builder` verweisen auf Dateien ihres Plugins, die ein flaches Kit nicht mitnehmen kann; die Funktionsdokumentation zu Cobalt Strikes Aggressor (`cobalt-strike-aggressor-development`) und die Malleable-C2-Referenzen (`cobalt-strike-malleable-c2-development`) stammen von Fortra und stehen nicht unter einer offenen Lizenz, darum werden sie nicht weitergegeben; 13 OWASP-basierte Zusammenfassungen stehen unter CC BY-SA 4.0 (`NOTICE`); die `bloodhound-development`-Skills sind Installer für ein privates SpecterOps-Repository. `com-proxy-triage` fehlen seine `.exe`/`.dll`-Binärdateien (nie mitgeliefert) - bauen Sie sie selbst aus monoxgas/Koppeling.
- osint (`--kit osint`) ist für Domains, die Sie testen dürfen: Erlauben Sie nur die Hosts des Ziels und der Abfragen, die es macht (`--allow-host`; rdap.org, crt.sh, api.certspotter.com, login.microsoftonline.com, cavalier.hudsonrock.com). Es scannt und prüft ohne Rückfrage, außer Stufe 6, die es nie ausführt. Es bringt sieben Skills mit: osint-autopilot und sechs Leitfäden (cloud-saas-exposure, continuous-exposure-monitoring, email-domain-security, exposure-risk-quantification, identity-provider-recon, org-attack-surface); Beschreibungen über 1024 Zeichen werden in der Kopie für jeden Agenten außer Claude Code gekürzt (der Start sagt, welche). Nennen Sie zusätzlich `--kit bughunter` für die Begleiter osint-methodology und offensive-osint (`--kit osint --kit bughunter`). Zwei Eigenheiten seiner unveränderten Skripte: Die nmap-Zielliste stammt aus DNS-Antworten (ein CNAME wie `169.254.169.254.nip.io.` wird gescannt; die Firewall der Sandbox ist der einzige Rahmen), und die Arbeitsmappe übernimmt die Header `Server` und `Location` des Ziels als Zellentext (beginnt ein Wert mit `=`, wird er zur Formel: öffnen Sie sie mit ausgeschalteten Formeln). Seine Werkzeuge (subfinder, gau, ffuf, nmap ...) sind nicht in den Images.
- elevenlabs (`--kit elevenlabs`) ruft api.elevenlabs.io mit Ihrem Schlüssel auf: `sandbox-ai secrets set ELEVENLABS_API_KEY`, dann `--api-key api.elevenlabs.io=ELEVENLABS_API_KEY` (der Agent bekommt einen Platzhalter, der Proxy setzt den Schlüssel in den Header `xi-api-key` und öffnet den Host; ein Start mit dem Kit und ohne den Schlüssel sagt das und bietet die Option an - Terminal, `--fix-only`, App und Web -, `sandbox-ai kits show elevenlabs` auch). Die WebSocket-Beispiele von text-to-speech, die den Schlüssel in der ersten Nachricht senden, brauchen die Header-Form oder `--secret-env ELEVENLABS_API_KEY --allow-host api.elevenlabs.io`. Die SDKs und die CLI (`npx -y @elevenlabs/cli@latest`, nicht gepinnt) kommen von npm oder PyPI (`--allow-npm`, `--allow-pypi`); überspringen Sie die Browser-Anmeldung von `onboarding` und den Installer `curl ... | sh`, den es als Ausweg nennt. Jede Anfrage verbraucht Ihre Credits; `agents` kann echte Telefonanrufe starten; Audio und Video für dubbing, voice-changer, voice-isolator oder speech-to-text gehen an ElevenLabs. Sein MCP-Server: [MCP](mcp.md) (der `elevenlabs` des Katalogs oder der gehostete Endpunkt).
- Die vollständigen Audits von security-audit schreiben nach `~/security-audit-skill/`, also in das behaltene HOME des Starts (`~/.local/state/sandbox-ai/sessions/ID/home/` auf dem Host); mit `--no-keep` oder dem Modus `paranoid` geben Sie ihm stattdessen einen git-ignorierten Ordner des Workspace.
- **Nicht ausgeliefert:** **claude-d3js-skill** hat keine Lizenz und darf nicht weiterverbreitet werden; fügen Sie Ihre eigene Kopie mit `sandbox-ai kits new d3js` und `sandbox-ai kits add-skill d3js PATH --as d3-viz` hinzu. Das vollständige Review jeder Datei (was läuft, was sie dem Agenten sagt, was ins Netz geht, was weggelassen wurde): [docs/skills-review.md](../../../docs/skills-review.md).

**OpenCode** bekommt die npm-Pakete aus `opencode/marketplaces.json` (`{"plugins": ["name@1.2.3"]}`) als sein `plugin`-Setting; OpenCode installiert sie selbst, was `--allow-host registry.npmjs.org` braucht.

**Plugins für Codex und OpenCode 2.** Die `codex/marketplaces.json` und `opencode2/marketplaces.json` eines Kits haben dasselbe Format wie Claudes: Marktplätze im Format von Claude und Plugins als `NAME@MARKETPLACE`.

- Ein Plugin-Speicher für alle drei Agenten: `sandbox-ai plugins codex` (oder `opencode2`, `claude`, `all`) installiert hinein, was die Kits deklarieren, mit Claude Code in der Sandbox des Speichers wie oben. Bei einem Start wird nichts geholt; ein Plugin aus dem eigenen Marktplatz von sandbox-ai ist der gepinnte Commit.
- Jede Sandbox bekommt nur die Plugins ihrer Kits, schreibgeschützt, so wie das geprüfte Release sie liest.

```bash
sandbox-ai kits add-plugin mine superpowers@sandbox-ai --agent codex
sandbox-ai plugins codex                    # install what the kits declare for Codex
sandbox-ai codex --kit mine
sandbox-ai plugins codex trust-hooks superpowers@sandbox-ai      # a Codex plugin's hooks, once reviewed
sandbox-ai plugins opencode2 trust-hooks superpowers@sandbox-ai  # an OpenCode 2 plugin, once reviewed
```

**Codex** (gegen Codex 0.169.0 geprüft, `codex-rs/core-plugins`; ein älteres Codex als 0.169.0 wird für einen Start mit Kit-Plugins abgelehnt):

- Der installierte Ordner des Plugins wird schreibgeschützt unter `~/.codex/plugins/cache/MARKETPLACE/NAME/local` gemountet (die Version, die Codex jeder anderen vorzieht, eine daneben untergeschobene Kopie wird also nie genommen) und in Codex' verwalteter Konfiguration aktiviert (`/etc/codex/managed_config.toml`, über jeder `config.toml` und `-c`).
- Codex liest `.codex-plugin/plugin.json`, sonst `.claude-plugin/plugin.json`: Skills, Hooks, MCP-Server und ChatGPT-Apps des Plugins.
- Seine Requirements (`/etc/codex/requirements.toml`, schreibgeschützt) beschränken Marktplatz-Quellen auf die, die sandbox-ai nennt, Codex holt beim Start also keinen anderen Marktplatz, auch nicht OpenAIs kuratierten. Plugins des ChatGPT-Kontos bleiben aus (`features.remote_plugin`: sie würden ungepinnt geladen).
- **Hooks** laufen erst nach Freigabe mit `sandbox-ai plugins codex trust-hooks PLUGIN` (der ganze installierte Ordner, wie bei einem Claude-Plugin). Solange eines der Plugins des Starts Hooks hat, laufen nur verwaltete Hooks (`allow_managed_hooks_only`); die freigegebenen kommen nach den Regel- und Kit-Hooks dazu.
- **MCP-Server** eines Plugins laufen nicht (Codex' Requirements erlauben keine): sandbox-ai führt MCP-Server nur hinter seinem Gateway aus, definieren Sie einen also mit `sandbox-ai mcp` und geben Sie ihn mit `--mcp`.
- **ChatGPT-Apps** (Connectors, die bei chatgpt.com laufen) werden nicht gegeben.
- Mit `--telemetry strict` (und dem Modus `paranoid`) ist Codex' Plugin-System aus (`features.plugins`), und damit auch die Plugins der Kits.
- Slash-Befehle, die ein Plugin mitbringt, werden für Codex nicht umgewandelt (Codex tut das nur, wenn es ein Plugin selbst installiert).

**OpenCode 2** (gegen 2.5.1 geprüft): Ein Plugin ist ein V2-Plugin-Ordner, dessen Modul `server` oder `index` (oder `package.json` `exports`) OpenCode 2 in seinem eigenen Prozess mit dem ganzen Plugin-Kontext lädt (Tools und ihre Hooks, Skills, Sitzungen, MCP-Server, die Shell).

- Das **ganze Plugin** läuft daher erst nach Ihrer Freigabe: `sandbox-ai plugins opencode2 trust-hooks PLUGIN` zeigt das Modul und die Dateien, die es importiert, vollständig; jede Änderung nimmt die Freigabe weg.
- Ein freigegebenes Plugin wird schreibgeschützt unter `/sandbox/plugins/MARKETPLACE/NAME` gemountet und in `OPENCODE_CONFIG_CONTENT` nach dem Regel-Plugin von sandbox-ai genannt: Die Regeln prüfen jeden Aufruf zuerst und frieren ihn ein, und jedes Plugin ist eine eigene Aktivierung, eines, das scheitert, wird also allein abgeschaltet, nie das Regel-Plugin.

**Eingebautes Kit `superpowers-plugin`:** das Superpowers-7.0.1-Plugin von Upstream (`superpowers@sandbox-ai`, der Commit seines Tags) für Claude Code, Codex und OpenCode 2. Codex bekommt seine Skills über das Codex-Manifest von Upstream (das keine Hooks deklariert); OpenCode 2 bekommt das V2-Plugin von Upstream, das die Skills registriert und den Bootstrap `using-superpowers` zur ersten Nachricht einer Sitzung hinzufügt, nach Freigabe. Nutzen Sie es oder das Kit `superpowers` (dieselben Skills, mitgeliefert, kein Plugin), nicht beide.

```bash
sandbox-ai plugins all --kit superpowers-plugin    # fetches the pinned commit from GitHub once
sandbox-ai opencode2 --kit superpowers-plugin
```

- Kits, Memory und Plugins bleiben bei `--probe`, den Sandboxen von MCP-Servern und der Login-Sandbox außen vor. `--copy` in einen Pfad, den sie füllen, wird abgelehnt.
- Ein Kit oder Speicher in einem Workspace wird mit Warnung gegeben (der Agent kann ändern, was jede Sandbox daraus bekommt).
- Restrisiko: Ein Plugin führt in jeder Sandbox, die es aktiviert, Code aus (Hooks, MCP-Server); installieren Sie nur Plugins, denen Sie trauen.

### Kits verwalten: `sandbox-ai kits`

`sandbox-ai kits` zeigt jedes Kit und ändert Ihre eigenen, ohne Dateien von Hand zu bearbeiten:

```bash
sandbox-ai kits                                  # every kit and what it brings, per agent
sandbox-ai kits show review                      # one kit (also: default, built-in, a built-in kit)
sandbox-ai kits new review                       # kits/review/AGENT/skills; --agent A for fewer agents
sandbox-ai kits new elevenlabs --from elevenlabs   # eine eigene Kopie eines eingebauten Kits (sie ersetzt es dann)
sandbox-ai kits add-skill review ~/skills/lint   # copy a skill folder (SKILL.md at its top); --as NAME, --allow-findings
sandbox-ai kits new-skill review lint-fix --description "Fixes lint errors; use after edits"
sandbox-ai kits add-plugin review sandcastle@sandbox-ai           # declares sandbox-ai's marketplace too
sandbox-ai kits add-plugin review tool@team --source team/plugins # declares the marketplace team (GitHub)
sandbox-ai kits add-plugin review some-plugin@1.2.3 --agent opencode
sandbox-ai kits add-marketplace review team https://git.example.org/team/plugins.git
sandbox-ai kits import-marketplace review acme --with-plugins     # one Claude already knows here, with its plugins
sandbox-ai kits disable-plugin review lint@acme  # declared (and installed) but off; enable-plugin turns it on
sandbox-ai kits remove-marketplace review acme --with-plugins
sandbox-ai kits add-plugin default tool@team     # the default kit's plugins and marketplaces change too
sandbox-ai kits remove-skill review lint-fix     # remove-plugin review PLUGIN works alike
sandbox-ai kits add-hook review ~/hooks/check.sh --matcher Bash   # a PreToolUse hook (--event, --timeout)
sandbox-ai kits trust-hooks review               # review the kit's hooks, then approve them
sandbox-ai kits delete review --yes
```

- **`list --json` und `show NAME --json`** geben das Inventar für Programme aus (die Desktop-App liest es): jedes Kit mit seiner Art (`always` für den eingebauten Skill, `default`, `builtin`, `user`), Pfad und ob `sandbox-ai kits` es ändern darf; je Agent seine Skills, Agenten, Befehle, Prompts, Memory-Vorlage, Marktplätze, Plugins (aktiviert, und `disabled`: deklariert, aber aus), Hinweise und Fehler; der eigene Marktplatz von sandbox-ai mit den Kits, die jedes Plugin nennen; was der Plugin-Speicher hält. Ein beschädigtes Kit wird für diesen Agenten gemeldet und stoppt die Liste nicht.
- **Was sich ändert:** nur Ihre Kits in `~/.local/share/sandbox-ai/kits` und die Plugins und Marktplätze des Standard-Kits (die Plugin- und Marktplatz-Befehle nehmen `default`; es wird vorher aus seinen Beispielen angelegt, wenn es fehlt). Die eingebauten Kits und der Skill sind schreibgeschützt (ein Kit von Ihnen mit demselben Namen ersetzt ein eingebautes für seine Agenten: `kits new NAME --from NAME` legt diese Kopie an, und eine Änderung eines eingebauten oder eines nicht vorhandenen Kits bietet sie im Terminal an, ebenso Entfernen in App und Web); der Rest des Standard-Kits wird von Hand bearbeitet.
- **Symlinks:** Durch einen wird nichts geändert. Ein Kit, Agent-Verzeichnis, `skills/`-Verzeichnis oder `marketplaces.json`, das ein Symlink ist (etwa auf einen Checkout), wird abgelehnt: Ändern Sie es dort, wo es liegt. `delete` und `remove-skill` entfernen nur einen solchen Link.
- **`add-skill` macht einen Snapshot:** Der Ordner selbst darf kein Symlink sein; darin werden Symlinks, FIFOs, Sockets und Geräte mit Hinweis übersprungen, nie verfolgt oder geöffnet (`.git` bleibt auch draußen). Die Kit-Grenzen (5000 Dateien, 64 MiB, 16 Ebenen) gelten, und die Kopie erscheint erst, wenn sie vollständig ist. Liegt der Ordner in einem Workspace oder einem anderen Ordner, den eine Sandbox beschreiben kann oder konnte, sagt es der Befehl: Prüfen Sie die Kopie, ein Agent kann sie geschrieben haben.
- `marketplaces.json` wird wie bei einem Start geprüft und atomar geschrieben; `$comment` und andere Einträge bleiben.
- **Eine Marktplatz-Quelle** ist `OWNER/REPO` (GitHub), `https://...` (Git oder die URL einer `marketplace.json`) oder `sandbox-ai`. Ein Ordner auf diesem Rechner wird abgelehnt (Sandboxen bekommen nur den eigenen Marktplatz von sandbox-ai als Verzeichnis): Veröffentlichen Sie Ihren auf einem Git-Server oder GitHub.
- Die Plugin- und Marktplatz-Befehle nehmen `--agent codex` oder `--agent opencode2` für die Plugins dieser Agenten (Claudes Format, derselbe Speicher).

### Die Plugin-Marktplätze: `sandbox-ai plugins marketplaces`

`sandbox-ai plugins marketplaces` listet jeden Plugin-Marktplatz auf diesem Rechner mit seinen Plugins und dem Zustand jedes Plugins: den eigenen von sandbox-ai, die, die die Kits deklarieren (Ihre, die des Standard-Kits, die der eingebauten Kits), die im Plugin-Speicher von sandbox-ai, die Vorschläge des Standard-Kits und die, die die Agenten schon selbst kennen:

- **Claude**: `~/.claude/plugins/known_marketplaces.json` (mit den Kopien, die Claude geholt hat), `extraKnownMarketplaces` und `enabledPlugins` in `~/.claude/settings.json`, `~/.claude/plugins/installed_plugins.json` (`CLAUDE_CONFIG_DIR` wird beachtet).
- **Codex**: `[marketplaces.NAME]` und `[plugins."NAME@MARKETPLACE"] enabled` in `~/.codex/config.toml`, die Kopien unter `~/.codex/.tmp/marketplaces`, der kuratierte Marktplatz unter `~/.codex/.tmp/plugins` und die installierten Plugins unter `~/.codex/plugins/cache` (`CODEX_HOME` wird beachtet), gezeigt, wie Codex sie hat; ein Git-Marktplatz, dessen Kopie in Claudes Format ist, lässt sich importieren. Ein Kit gibt Codex stattdessen Plugins der Marktplätze in Claudes Format (der eigene von sandbox-ai, die der Kits): Ihre Plugins zeigen, welche Kits sie auch für Codex und OpenCode 2 aktivieren (`agent_kits` in `--json`).
- **OpenCode** hat keine Marktplätze: Seine Plugins sind npm-Pakete (`plugin` in `opencode.json` oder `opencode.jsonc`), gelistet mit den Kits, die sie nennen, und die Plugin-Module in seinem Ordner `plugin/` (ein Kit nimmt eines als Hook).

```bash
sandbox-ai plugins marketplaces                 # every marketplace, its plugins in use
sandbox-ai plugins marketplaces acme            # one marketplace with every plugin and its description
sandbox-ai plugins marketplaces --agent codex   # only Codex's; --json for programs (the web and the app)
sandbox-ai plugins claude --marketplaces-only   # fetch the kits' marketplaces, so their plugin lists show
```

- Die Liste holt, führt aus oder ändert nichts, auch die eigene Konfiguration der Agenten nicht: Ihre Dateien werden nur gelesen (eine reguläre Datei, höchstens 4 MiB, die Liste eines Marktplatzes höchstens 16 MiB; eine fehlende oder beschädigte ist ein Hinweis, nie ein Fehler).
- Eine Plugin-Liste kommt aus einer früher geholten Kopie (der eigene von sandbox-ai, der des Plugin-Speichers oder der des Agenten). `sandbox-ai plugins claude --marketplaces-only` holt die Marktplätze der Kits in der Sandbox des Plugin-Speichers mit Netzzugang nur zu ihren Hosts und installiert nichts.
- Was Sie auswählen, ändert ein Kit mit den obigen Befehlen: `add-plugin`, `remove-plugin`, `enable-plugin`, `disable-plugin`, `add-marketplace`, `remove-marketplace` und `import-marketplace KIT MARKETPLACE [--from claude|codex] [--with-plugins]` (deklariert einen Marktplatz, den der Agent kennt, mit der Quelle, die er dort hat; `--with-plugins`: und die Plugins, die der Agent daraus aktiviert). Ein Marktplatz in einem Ordner auf diesem Rechner kann nicht in ein Kit (die Liste sagt warum).
- Die `marketplaces.json` eines Kits listet in `plugins`, was es aktiviert, und in `disabled`, was es deklariert, aber aus lässt: `sandbox-ai plugins claude` installiert beide, ein Start aktiviert nur das erste. Von den Kits eines Starts entscheidet das letzte, das ein Plugin nennt, ein mit `--kit` gegebenes Kit kann also ein Plugin abschalten, das das Standard-Kit aktiviert (`sandbox-ai kits disable-plugin KIT PLUGIN`).
- Die Kits-Seite des Webs ist ein Browser darüber: einen Marktplatz wählen, seine Plugins mit Zustand sehen, eines einem Kit hinzufügen, aktivieren, deaktivieren oder entfernen, einen Marktplatz hinzufügen oder entfernen oder einen importieren, den Claude oder Codex auf jenem Host kennt.

### Während eine Sandbox läuft: `sandbox-ai kits attach`, `plugins attach`

Die Kits eines Starts erreichen seine Sandbox als schreibgeschützter Snapshot: Jede Art (Skills, Subagenten, Befehle, Prompts) wird in den Lauf-Ordner auf diesem Host kopiert und schreibgeschützt an ihrem Platz im HOME der Sandbox eingebunden (bei Podman und Bubblewrap gleich, jede Art des Layouts des Agenten, ein leerer Ordner, wo die Kits keine haben). Ein danach geändertes Kit erreicht eine laufende Sandbox nicht von selbst; diese Befehle tun es:

```bash
sandbox-ai kits attach api review                       # the kit review's skills, subagents, commands
sandbox-ai kits attach api --skill ~/skills/pdf         # one skill folder (with its SKILL.md)
sandbox-ai kits attach api --command ~/review.md        # a command (Codex: a prompt)
sandbox-ai kits attach api --agent-file ~/tester.md     # a subagent
sandbox-ai kits attach api review --keep                # also for its later starts (--kit review in its options)
sandbox-ai kits detach api pdf                          # out again (a kit's name: all it gave)
sandbox-ai kits detach api one --this-run               # one part of a kept kit: out of this run only (or --whole-kit)
sandbox-ai plugins attach api sandcastle@sandbox-ai     # a plugin of the plugin store, enabled now
sandbox-ai plugins detach api sandcastle@sandbox-ai
sandbox-ai kits restart-agent api                       # the agent started again inside the sandbox
```

- **Die Prüfungen eines Starts:** Das Kit wird gelesen, wie ein Start es liest, nichts unterhalb eines Eintrags wird als Symlink verfolgt, ein Link in einem Ordner, den eine Sandbox beschreiben kann, wird abgelehnt, die Größengrenzen der Kits gelten für den ganzen Snapshot, und ein Name, den die Sandbox schon hat, wird nie ersetzt. Die Kopie wird erst ganz angelegt und dann in einem Schritt in den schreibgeschützten Ordner verschoben. Der Agent kann das Ankommende weder ändern noch entfernen.
- **Verborgener Text:** Was gegeben wird, durchläuft die Prüfung auf verborgenen Text (siehe [Verborgener Text in dem, was Agenten lesen](approvals.md#verborgener-text-in-dem-was-agenten-lesen)). Bei Funden lehnen `kits attach` und `plugins attach` es ab, mit Escapes gelistet, außer mit `--allow-findings` (ein Plugin liegt dann im Speicher, ist aber nicht aktiviert). Die App zeigt die Funde und fragt, ob es trotzdem gegeben werden soll; die Weboberfläche hat ein Kästchen dafür. Ein eingebautes Kit wird nie geprüft (durch die Hashes seines `kit.json` gepinnt und in docs/skills-review.md geprüft, wie `--kit` bei einem Start es nimmt); das richtet sich nach dem Ort seiner Dateien, ein Kit von Ihnen mit dem Namen eines eingebauten wird also geprüft, und die Ausgabe sagt es bei einem eingebauten.
- **Im Lauf nicht gegeben:** die Hooks eines Kits (Teil der verwalteten Konfiguration des Agenten, bei einem Start gesetzt, nur nach Freigabe ausgeführt), seine Memory-Vorlage und seine Plugins (dafür `plugins attach`). Ein Kit nur mit diesen (das eingebaute `hallmark-hook` hat nur einen Hook) wird abgelehnt, mit dem, was es bringt, und warum; mit `--keep` geht es in die Optionen des Starts, und der nächste Start (`sandbox-ai resume START --restart`) gibt sie.
- **`--keep`:** Ein Kit geht in die Optionen des Starts (`--kit KIT`); ein einzelner Skill, Befehl, Subagent oder ein Plugin in Ihr Kit `start-NAME`, das die Optionen des Starts dann nennen. `detach` nimmt es aus beidem wieder heraus. Ein so behaltener Teil eines Kits (`detach START NAME` mit dem Namen des Teils) fragt: `--this-run` nimmt ihn nur aus diesem Lauf (das Kit bleibt in späteren Starts, die ihn wieder geben), `--whole-kit` nimmt das Kit auch aus späteren Starts; ohne eines von beiden wird abgelehnt, mit beiden genannt. Das Entfernen von Skills/Plugins… der App fragt dasselbe.
- **Plugins:** Die Sandbox von Claude Code hat den ganzen Plugin-Speicher schreibgeschützt gemountet, `plugins attach` installiert das Plugin also dort, wenn nötig (die eigene Installation des Speichers, in einer eigenen Sandbox nur mit den Hosts des Marktplatzes), zeigt, was es bringt, und aktiviert es in der `~/.claude/settings.json` des Sandbox-HOME (von sandbox-ai geschrieben, nicht vom Agenten). Ein Plugin, dessen Hooks nicht freigegeben sind, wird abgelehnt, wo Claude Code sie selbst ausführen würde (ein Lauf ohne verwaltete Hooks); mit verwalteten Hooks laufen sie erst bei einem Start. Codex und OpenCode 2 bekommen jedes Plugin als eigenen Mount bei ihrem Start, ebenso ein Claude-Start ohne den Speicher: `plugins attach START P` bietet `--keep` an (behalten in seinem Kit `start-NAME`), dann bringt `sandbox-ai resume START --restart` es hinein.
- **`kits restart-agent START`** (oder `--restart` bei attach und detach) startet den Agenten in seinem tmux-Fenster in der Sandbox neu, über das Shell-Relay der Sandbox: Die Sandbox, ihr Netz, MCP-Server und Kits bleiben, die Unterhaltung geht weiter (der Start schrieb den Befehl mit den Fortsetzungs-Flags des Agenten nach `/sandbox/session/agent-restart.sh`). Nur auf Verlangen; für einen behaltenen Start mit Terminal (keine Aufgabe, kein `--no-tmux`).
- **Nicht möglich für:** einen Start mit `--no-default-kit` und ohne `--kit` (kein Kit-Ordner ist gemountet, die eigenen Ordner des HOME bleiben also die des Agenten), einen auf einer anderen Maschine (`--podman-url`), einen von einem älteren sandbox-ai gestarteten.

Was jeder Agent aus einer Ergänzung im Lauf macht (aus seiner Dokumentation oder Quelle, in der Version, die sandbox-ai pinnt):

| Agent | Skills | Subagenten, Befehle, Prompts | Plugins |
|---|---|---|---|
| Claude Code | von selbst (es beobachtet `~/.claude/skills`) | Subagenten von selbst; Befehle: `/reload-skills` tippen | `/reload-plugins` tippen |
| Codex | von selbst | Prompts: den Agenten neu starten | die Sandbox neu starten (`resume --restart`) |
| OpenCode, OpenCode 2 | den Agenten neu starten | den Agenten neu starten | OpenCode 2: die Sandbox neu starten |
| Hermes | `/reload-skills` tippen (der Skill-Index der Unterhaltung: `/new` oder ein Neustart) | - | - |
| DeepSeek Harness, Qwen Code, nanobot, Letta Code | von selbst | - | - |
| Goose, oh-my-pi, Mistral Vibe, ZCode | den Agenten neu starten | - | - |
| OpenHands | eine neue Unterhaltung beginnen (eine fortgesetzte behält ihre Skills) | - | - |
| Pi | `/reload` tippen | - | - |

- Auf einem Mac (podman machine) löst eine Änderung auf dem Mac in der VM kein Datei-Ereignis aus: Claude Code braucht dann `/reload-skills` für einen Skill und einen Neustart für einen Subagenten. Die Antwort jedes Befehls sagt es (`--json`: `reload`).
- **App:** das **An laufende Sandbox übergeben…** der Kits-Seite (ein Kit, oder ein in Was es bringt gewählter Skill oder Plugin, an einen laufenden Start dieses Rechners oder eines Hosts) und das **Skills/Plugins hinzufügen…** und **Skills/Plugins entfernen…** der Sitzungen-Seite (auch per Rechtsklick), jeweils vorher gefragt, mit dem Neustart des Agenten angeboten, wo er einen braucht; läuft dort nichts, startet sein **Eine Sitzung starten…** das Board dort (ein Kit kommt in den Start), und der Dialog kommt wieder, sobald es läuft. **Web:** die Karte eines laufenden Starts, **Skills und Plugins**.

### Aus Ihren Agenten: `sandbox-ai kits host-list`

Ihre Agenten auf diesem Rechner haben eigene Skills, Befehle, Subagenten und eigenes Memory. `sandbox-ai kits host-list` zeigt sie, nur lesend, und `host-import` kopiert die Teile, die Sie nennen, in ein Kit von Ihnen oder in das Memory eines Projekts:

```bash
sandbox-ai kits host-list                       # per agent and kind, each part with an id AGENT:KIND:NAME
sandbox-ai kits host-show claude:skill:pdf      # its files, scripts, secret-looking lines (masked), text, conversions
sandbox-ai kits host-import claude:skill:pdf claude:command:review --kit mine        # --new creates the kit
sandbox-ai kits host-import claude:command:review --kit mine --agent codex           # as a Codex prompt
sandbox-ai kits host-import claude:memory:-home-me-app/feedback.md --project ~/app   # into that project's memory
sandbox-ai kits host-list --host build1         # a host of `sandbox-ai hosts`, over SSH; host-import --host too
```

Was gelesen wird, je Agent (sein eigener Ordner; `CLAUDE_CONFIG_DIR`, `CODEX_HOME`, `HERMES_HOME`, `DSH_HOME` und `XDG_CONFIG_HOME` werden beachtet):

| Agent | Teilweise importiert | Nur gezeigt |
| --- | --- | --- |
| Claude Code (`~/.claude`) | `skills/`, `commands/` (auch Unterordner), `agents/`, `CLAUDE.md`, Auto-Memory `projects/*/memory/*.md` | `output-styles/`, Hooks in `settings.json` und `settings.local.json`, installierte Plugins, bekannte Marktplätze, MCP-Server in `~/.claude.json` |
| Codex (`~/.codex`) | `skills/`, `prompts/`, `AGENTS.md`, `AGENTS.override.md` | MCP-Server in `config.toml` |
| gemeinsam (`~/.agents/skills`) | Skills (in die Agenten des Kits) | |
| OpenCode 1 und 2 (`~/.config/opencode`) | `skills/`, `agents/`, `commands/` (auch die Singular-Ordner), `AGENTS.md`; `plugins/`-Module in die Hooks des Kits | MCP-Server in `opencode.json` |
| Qwen Code (`~/.qwen`), Gemini CLI (`~/.gemini`) | `skills/`, `commands/*.toml`, `agents/`, `QWEN.md` / `GEMINI.md` | Hooks und MCP-Server in `settings.json` |
| Hermes (`~/.hermes`) | `skills/` (in Kategorie-Ordnern), `memories/MEMORY.md`, `memories/USER.md` | |
| DeepSeek Harness, Goose, OpenHands, Letta Code | `skills/`, `AGENTS.md` (Goose: auch `.goosehints`) | |
| nanobot (`~/.nanobot/workspace`) | `skills/`, `memory/MEMORY.md`, `AGENTS.md`, `USER.md`, `SOUL.md` | |
| Pi (`~/.pi/agent`) | `skills/`, `prompts/`, `AGENTS.md`; `extensions/`-Module (`.js`, `.mjs`) in die Hooks des Kits | |
| oh-my-pi (`~/.omp/agent`) | `skills/`, `AGENTS.md` | |
| Mistral Vibe (`~/.vibe`) | Skills (nach `~/.agents/skills`), `AGENTS.md` | |
| ZCode (`~/.zcode`) | Skills (nach `~/.agents/skills`), `AGENTS.md` | |

- **Nichts wird importiert, wenn nicht genannt**, und das Auflisten ändert nichts. Hooks, Plugins, Marktplätze und MCP-Server führen Programme dieses Rechners aus: Sie werden mit ihren Befehlen gezeigt, nie importiert (der Hook eines Kits wird mit `add-hook` hinzugefügt, ein Marktplatz mit `import-marketplace`). Ein Plugin-Modul geht in die Hooks des Kits, die erst nach `sandbox-ai kits trust-hooks` laufen; die eigenen `hooks:` eines Skills, Befehls oder Subagenten werden herausgenommen (ein Skill behält sie als `hooks.disabled.yaml`, die nichts ausführt). Skills, die Skripte enthalten, sagen es.
- **Symlinks:** Ein Eintrag, der ein Symlink ist, zählt nur, wenn er an einen Ort im selben Agent-Ordner führt; einer, der hinausführt, wird als abgelehnt gelistet und nie geöffnet. In einem Teil wird nichts verfolgt. Die Kit-Grenzen gelten (5000 Dateien, 64 MiB, 16 Ebenen; eine einzelne Datei 1 MiB).
- **Geheimnisse:** Zeilen, die wie Zugangsdaten aussehen (die eingebauten Regeln der Datenschutzprüfung und `KEY = value`-Zeilen mit einem geheimnis-artigen Schlüssel und einem literalen Wert), werden in der Liste gezählt, in `host-show` maskiert und lehnen den Import ab, außer mit `--allow-secrets`. Memory- und Anweisungsdateien sind als privat markiert: Sie können Notizen über Sie und Ihre Projekte enthalten, und die Kopie eines Kits erreicht jede Sandbox dieses Kits.
- **Verborgener Text:** Was die Prüfung auf verborgenen Text findet (unsichtbare oder bidirektionale Zeichen, Tag-Zeichen, die verborgenes ASCII buchstabieren, an das Modell gerichtete Anweisungsformulierungen; siehe [Verborgener Text in dem, was Agenten lesen](approvals.md#verborgener-text-in-dem-was-agenten-lesen)), wird in der Liste gezählt, in `host-show` mit Escapes und dem dekodierten verborgenen Text gezeigt und lehnt den Import ab, außer mit `--allow-findings`. `kits add-skill` lehnt einen solchen Skill-Ordner genauso ab.
- **Umwandlung:** Ein Skill geht unverändert in das Kit jedes Agenten. Ein Befehl oder Prompt geht in die Befehle von Claude oder OpenCode oder die Prompts von Codex, wo die Formate passen (Front Matter behalten oder mit Hinweis verworfen; `{{args}}` und `$@` werden `$ARGUMENTS`); einer, der Shell-Befehle ausführt (`` !`...` ``, `!{...}`) oder Dateien einfügt (`@{...}`), bleibt bei den Agenten, die das können, und die Ablehnung sagt es. Ein Subagent, der seine Tools begrenzt, wird nicht umgewandelt (die Agenten benennen Tools unterschiedlich: Die Begrenzung ginge verloren). `host-show` listet, was ein Teil im Kit jedes Agenten wird.
- **Memory:** In ein Kit wird ein Memory-Teil an die Memory-Vorlage des Kits angehängt (`CLAUDE.md`, `AGENTS.md`, ...; sie speist das Memory eines Projekts bei seinem ersten Start mit dem Kit). Mit `--project DIR` geht es in das Memory, das sandbox-ai für dieses Projekt hält: Claudes Auto-Memory als Dateien in `~/.claude/projects/-work/memory` der Sandbox mit einer Zeile in ihrer `MEMORY.md`, alles andere an die Memory-Datei des Agenten angehängt; eine Datei dieses Namens mit anderem Inhalt wird nie ersetzt. Jeder spätere Start oder jede fortgesetzte Sitzung dieses Projekts hat es (eine jetzt laufende behält ihre Kopie, bis sie endet); ein Projekt ohne Memory bekommt bei seinem ersten Start trotzdem die Vorlage seiner Kits.
- **Ein Host:** `--host HOST` listet, zeigt und importiert von einem Host von `sandbox-ai hosts` über SSH (sein sandbox-ai 0.1.98 oder neuer); die Teile, die er sendet, werden hier als Daten geprüft, in das Kit oder Projekt dieses Rechners. Die Seite Kits & Plugins der Desktop-App hat einen Tab dafür (Agenten dieses Rechners oder des oben gewählten Hosts), die Kits-Seite des Webs einen Abschnitt.

### Hooks in Kits

Ein Kit kann die Hooks des Agenten in `AGENT/hooks/` mitbringen. Sie laufen erst, nachdem Sie sie geprüft und freigegeben haben, und nur, solange sich nichts darin ändert.

| Agent | Hook-Format |
|---|---|
| Claude Code, Codex | `hooks.json` im Format des `"hooks"`-Objekts der Claude-Code-Einstellungen, neben den Skripten, die sie ausführen. Ein Befehl nennt eine Datei des Ordners als `${HOOK_DIR}/FILE`. Aus einem Kit laufen nur Hooks mit `"type": "command"`. |
| Qwen Code, Letta Code, Goose, Hermes | dieselbe `hooks.json`. Jeder Agent bekommt die Ereignisse, die er hat (Hermes: `PreToolUse`, `PostToolUse`, `SessionStart`, `SessionEnd`, `SubagentStart`, `SubagentStop`, als seine Shell-Hooks `pre_tool_call` usw.). Ein `matcher` sind die eigenen Tool-Namen des Agenten (`run_shell_command`, `terminal`, `developer__shell`, `Bash`); jeder Hook bekommt die eigene Hook-Eingabe des Agenten. |
| OpenCode | Plugin-Module (`*.js`, `*.mjs`, `*.ts`) oben im Ordner, mit ihren Hilfsdateien daneben |
| OpenCode 2, Pi, oh-my-pi | Module (`*.js`, `*.mjs`) oben im Ordner: ein V2-Plugin von OpenCode 2 (`export default {id, setup}`) oder eine Pi- oder oh-my-pi-Extension (`export default function (pi)`); das eigene Plugin oder die Extension von sandbox-ai lädt sie nach seiner Regelprüfung |
| DeepSeek Harness, OpenHands, nanobot | keine Kit-Hooks (DSHs Bridge für Claude-Code-Hooks ist experimentell und nicht in seinem Image; OpenHands nimmt Hooks nur je Unterhaltung von seinem Client; nanobot nur von Programmen, die sein SDK nutzen). Ein solcher Ordner ist ein Fehler, der dies nennt. |

```json
{"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
  {"type": "command", "command": "${HOOK_DIR}/check.sh", "timeout": 30}]}]}}
```

**`sandbox-ai kits add-hook KIT FILE`** fügt einen Hook hinzu:

- ein Skript, mit `--event` (Standard `PreToolUse`), `--matcher` (Standard: jedes Tool) und `--timeout`;
- eine `.json`-Datei mit Hook-Definitionen;
- ein Plugin-Modul (OpenCode, OpenCode 2, Pi).

Ein Hook dieses Namens im Kit wird mit `--replace` ersetzt (im Terminal wird gefragt; App und Web fragen auch). `remove-hook KIT FILE` nimmt einen Hook wieder heraus. `kits show KIT` listet jeden Hook (Ereignis, Matcher, Befehl, die Dateien, die er ausführt) und ob er freigegeben ist. `list --json` und `show --json` tragen dasselbe unter `"hooks"`: `hooks`, `files` (mit Größe, SHA-256 und Ausführbit), `sha256`, `trusted`, `notes`, `errors`.

**Freigabe.** `sandbox-ai kits trust-hooks KIT` zeigt jeden Hook und den vollen Text jeder Datei im Ordner. Nach Ihrer Bestätigung (oder mit `--yes`) hält es den SHA-256 des ganzen Ordners fest: Pfad, Inhalt und Ausführbit jeder Datei. KIT ist der Name eines Kits, `default` oder ein `--kit-dir`-Ordner. `--revoke` nimmt die Freigabe zurück.

- Freigaben werden in `~/.config/sandbox-ai/trusted-hooks.json` gehalten, neben Ihren Regeln. Ein Start lehnt ein Konfigurationsverzeichnis ab, das eine Sandbox beschreiben kann.
- Jede Änderung am Ordner nimmt die Freigabe weg, wer sie auch macht.
- Eine Freigabe gilt nur für ihr Kit: Dieselben Hooks in einem anderen Kit (etwa dem `--kit-dir` eines Projekts) brauchen eine eigene.
- Ein Symlink oder eine Spezialdatei im Ordner heißt, dass seine Hooks nie laufen und sich nicht freigeben lassen.
- Nichts in einem Kit oder einer Projektdatei gibt etwas frei: Eine Projektdatei mit eigener Freigabe wird wie jeder unbekannte Schlüssel abgelehnt.

**Beim Start** wird der Hooks-Ordner jedes Kits in den Lauf kopiert und die Kopie gehasht: Was läuft, ist genau das Freigegebene, auch wenn sich das Kit ändert, während der Lauf startet. Hooks ohne Freigabe laufen nicht; der Start nennt sie mit dem Befehl, der sie freigibt:

```text
agent-sandbox: kit review: 1 hook(s) for claude not approved (new, or changed since they were
approved): they do not run; review and approve them with: sandbox-ai kits trust-hooks review --agent claude
```

Freigegebene Hooks werden Teil der verwalteten Konfiguration des Agenten, am selben Ort wie die [Hooks der Regeln für seine eigenen Tools](approvals.md#regelwerke):

| Agent | Wo |
|---|---|
| Claude Code | `/etc/claude-code/managed-settings.json` |
| Codex | `/etc/codex/requirements.toml` (ein Codex älter als 0.131.0 würde sie ignorieren, der Start wird also abgelehnt, mit oder ohne Tool-Regeln) |
| OpenCode | seine Plugin-Liste |
| Qwen Code | seine Systemeinstellungen `/etc/qwen-code/settings.json` |
| Hermes | seine verwaltete Konfiguration `/etc/hermes/config.yaml` (Shell-Hooks) |
| Letta Code | `~/.letta/settings.json`, vom Start von sandbox-ai angelegt, die `PreToolUse`-Hooks der Kits vor dem Regel-Hook |
| Goose | das Plugin von sandbox-ai `/etc/goose/sandbox-ai-hooks` |
| OpenCode 2, Pi, oh-my-pi | vom Plugin oder der Extension von sandbox-ai geladen |

- `${HOOK_DIR}` wird die schreibgeschützte Kopie im Lauf. Zuerst kommen die Regel-Hooks, dann die Hooks der Kits in Kit-Reihenfolge.
- Kit-Hooks laufen mit oder ohne Tool-Regeln: ein Mechanismus. Die eigenen Einstellungen des Agenten führen dann keine Hooks aus (`allowManagedHooksOnly`, `allow_managed_hooks_only`; bei Hermes ist jedes andere Shell-Hook-Ereignis in seiner verwalteten Konfiguration leer).

**Eine umgeschriebene Tool-Eingabe wird auch von den Regeln geprüft.** Ein Kit-Hook darf mit `updatedInput` antworten, einer neuen Eingabe für das Tool.

- Mit Tool-Regeln läuft jeder `PreToolUse`-Hook eines Kits durch einen Wrapper (`runtime.py --internal-kit-hook`): Er führt den Hook innerhalb seines eigenen Timeouts aus und fragt die Regeln nach der neuen Eingabe, bevor der Agent sie bekommt. Lehnen die Regeln sie ab, wird der Aufruf blockiert. Eine Antwort, die `updatedInput` nennt, aber nicht lesbar ist, wird ebenfalls abgelehnt.
- OpenCode: Das Regel-Plugin läuft ein zweites Mal nach den Plugins der Kits und fragt nur bei einem Aufruf erneut, dessen Argumente ein Plugin änderte.
- Das Plugin von sandbox-ai für OpenCode 2 und seine Extension für Pi tun dasselbe nach den Modulen der Kits und frieren dann den Aufruf ein. In Hermes fragt der Wächter von sandbox-ai erneut nach Argumenten, die das `modify` eines Hooks änderte.

**Hooks von Claude-Plugins.** Die eigenen Hooks eines Plugins (`hooks/hooks.json` oder `"hooks"` in `.claude-plugin/plugin.json`) laufen nicht, solange die verwalteten Hooks an sind. `sandbox-ai plugins claude trust-hooks NAME@MARKETPLACE` gibt sie wie die Hooks eines Kits frei:

- Es zeigt jeden Hook und den vollen Text der Dateien, die seine Befehle nennen, und hält den SHA-256 des ganzen installierten Ordners des Plugins fest, seine Links eingeschlossen (ihre Ziele, nie verfolgt).
- Der Start legt sie dann nach die Hooks der Kits, mit `CLAUDE_PLUGIN_ROOT` gesetzt, wie Claude Code es setzt: auf eine für den Lauf angelegte Kopie des Plugin-Ordners (`/sandbox/session/kits/plugin-hooks/N`, neu gelesen und durch ihren eigenen Hash freigegeben), nie den Plugin-Speicher, der sich ändern kann, nachdem der Start ihn geprüft hat. Ein Plugin, das sich beim Kopieren änderte, läuft nicht.
- Nur Hooks mit `"type": "command"` lassen sich freigeben. Ohne verwaltete Hooks führt Claude Code die Hooks eines Plugins selbst aus, wie bisher.

**Hooks von Codex-Plugins, OpenCode-2-Plugins.** Die Hooks eines Codex-Plugins (wie Codex sie liest: `"hooks"` in seinem Manifest, sonst `hooks/hooks.json`) laufen nie ohne Freigabe.

- Ein Start, dessen Kits Codex ein Plugin mit Hooks geben, schaltet verwaltete Hooks ein (`allow_managed_hooks_only`). `sandbox-ai plugins codex trust-hooks NAME@MARKETPLACE` gibt sie frei, mit `PLUGIN_ROOT`, `CLAUDE_PLUGIN_ROOT`, `PLUGIN_DATA` und `CLAUDE_PLUGIN_DATA` gesetzt, wie Codex sie setzt.
- Ein OpenCode-2-Plugin ist Code im eigenen Prozess von OpenCode 2: `sandbox-ai plugins opencode2 trust-hooks NAME@MARKETPLACE` gibt das ganze Plugin frei; bis dahin wird es gar nicht geladen.
- Eine Freigabe für einen Agenten gibt das Plugin nicht für einen anderen frei ([Plugins für Codex und OpenCode 2](#kits-projekt-memory-und-plugins)).
- Ein freigegebenes Codex-Plugin mit Hooks und ein freigegebenes OpenCode-2-Plugin erreichen die Sandbox als beim Start angelegte und geprüfte Kopie, wie die von Claude.

**Grenzen**

- Claude Code führt die Hooks, die zu einem Aufruf passen, parallel aus. Ein Kit-Hook kann daher für einen Aufruf laufen, den die Regeln ablehnen, aber seine Antwort überstimmt nie eine Ablehnung.
- OpenCode-Plugins laufen im Prozess des Agenten und können alles, was er kann. Die zweite Prüfung fängt geänderte Argumente, kein Plugin, das sie umgeht. Geben Sie nur Hooks frei, denen Sie trauen.

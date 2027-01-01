# Andere Hosts

[English](../hosts.md) · [Übersicht der Anleitung](README.md) · [README](../../../README_DE.md)

Andere Rechner und LXC-Container über SSH verwalten.

**Auf dieser Seite**

- [Andere Hosts](#andere-hosts)
  - [Die Hosts aktualisieren](#die-hosts-aktualisieren)
  - [Auf einem Host deinstallieren](#auf-einem-host-deinstallieren)

**Auf einen Blick**

- **Host hinzufügen:** `sandbox-ai hosts add NAME user@host`, dann prüft `sandbox-ai hosts test NAME` SSH, die sandbox-ai-Version und den Doctor des Hosts.
- **Host ändern:** `sandbox-ai hosts set NAME --ssh user@neu --port N --identity DATEI --description TEXT` (`""` nimmt eine optionale Angabe heraus); `hosts add` mit einem Namen, der schon da ist, fragt, ob er geändert werden soll.
- **Ein Host, der nicht antwortet:** `sandbox-ai hosts test NAME` nennt, woran es liegt (ein abgelehnter oder gesperrter Schlüssel, ein geänderter oder unbekannter Host-Schlüssel, kein sandbox-ai dort); im Terminal fragt es einmal, behebt es und testet erneut, `--fix` tut es ungefragt, `--json` trägt die Behebung.
- **Jeder Befehl, der einen Host erreicht, tut dasselbe:** `hosts run`, `hosts update`, `session copy|move`, `presets`, `mcp copy`, `secrets send`, `login`, `kits`, `monitor` fragen einmal, beheben die Verbindung (Schlüssel, Host-Schlüssel, sandbox-ai dort) und laufen erneut; `hosts run NAME --fix -- …` tut es ungefragt. Ein Host ohne sandbox-ai heißt „nicht installiert“, nicht SSH-Fehler.
- **Seine Schlüssel:** `sandbox-ai hosts trust-key NAME` zeigt den Fingerabdruck des alten und des neuen Host-Schlüssels und fragt (`--seen FINGERPRINT` vertraut genau dem, den Sie gesehen haben, `--json` zeigt nur); `sandbox-ai hosts key NAME` entsperrt Ihren Schlüssel oder bringt ihn auf den Host.
- **Was einem Host fehlt:** `hosts run NAME -- AGENT …`, `session copy` und `session move` (`--fix` ungefragt) stellen es dort her - ein Image, eine Toolchain, einen MCP-Server, eine Identität - und senden ein Geheimnis erst nach dessen eigener Frage; `secrets send` setzt das Hauptpasswort des Hosts an Ort und Stelle.
- **Ordner dort:** `sandbox-ai hosts ls NAME [PFAD]` listet einen Ordner des Hosts (standardmäßig sein HOME; `--files`, `--hidden`, `--json`) - das, was Wählen… in der App und im Web für einen Pfad auf diesem Host zeigt; Links werden genannt, nie verfolgt.
- **Dort arbeiten:** `sandbox-ai hosts run NAME -- list` führt jeden `sandbox-ai`-Befehl dort aus, `attach` und `shell` öffnen ein Terminal über SSH.
- **Ein Start eines Hosts als HOST:NAME:** `attach`, `shell`, `pause`, `resume`, `stop`, `delete`, `rename`, `why`, `keep`, `limits`, `usage`, `devices`, `checkpoint`, `service` und `session attach|pause|resume|stop|delete|status|options|parts|duplicate|memory|files` laufen für `HOST:NAME` auf dem Host (`sandbox-ai stop ct1:web` ist `hosts run ct1 -- stop web`); ebenso `net` (`net allow ct1:web --allow-host H`), `secrets give|revoke|list --run`, `git-logins give|revoke|list --run`, `approvals blocked|decided|kinds|profile|all|allow|deny|history`, `mode` und `login give` (sein `--host`). Nur der eigene Name des Starts zählt, nie der Wert einer Option (`--allow-host ct1:8443`); `stop USER:NAME` von root für einen Benutzer dieses Rechners bleibt dessen Start.
- **Installieren und aktualisieren:** `sandbox-ai hosts install NAME` bringt sandbox-ai auf den Host, `sandbox-ai hosts update NAME` (oder `--all`) aktualisiert ihn ([Die Hosts aktualisieren](#die-hosts-aktualisieren)).
- **Die App und die Weboberfläche** zeigen Sitzungen und Freigaben jedes Hosts neben Ihren eigenen.

## Andere Hosts

`sandbox-ai hosts` verwaltet andere Rechner (oder Proxmox-LXC-Container, siehe
[PROXMOX_LXC_DE.md](../../../PROXMOX_LXC_DE.md)), deren sandbox-ai dieses über SSH
steuert. Die Desktop-App und die Web-Oberfläche nutzen dieselbe Liste.

```bash
sandbox-ai hosts add ct1 user@ct1.lan --description "Proxmox 101"
sandbox-ai hosts test ct1                 # SSH, seine sandbox-ai-Version, sein doctor
sandbox-ai hosts run ct1 -- list          # sandbox-ai list auf ct1
sandbox-ai hosts run ct1 -- attach web    # in eine Sitzung dort (ein Terminal über SSH)
sandbox-ai hosts run ct1 -- shell web     # eine eigene Shell darin, unter ihren Regeln
sandbox-ai hosts list                     # die sandbox-ai-Version jedes Hosts und ob ein Update da ist
sandbox-ai hosts install ct1              # sandbox-ai auf ct1 (die Kopie dieser Maschine; --download: das signierte Release)
sandbox-ai hosts install ct1 --system     # für alle Benutzer dort: als root über SSH, sonst mit sudo
sandbox-ai hosts update ct1               # sandbox-ai update auf ct1: alte -> neue Version
sandbox-ai hosts update --all             # jeder Host der Liste, einer nach dem anderen, und eine Zusammenfassung
sandbox-ai hosts update ct1 --from-here   # die Kopie dieser Maschine statt des Releases (kein Release-Server nötig)
sandbox-ai hosts update ct1 --mode auto  # der eigene Update-Modus von ct1 (sandbox-ai update mode dort); hosts list zeigt ihn
sandbox-ai hosts uninstall ct1 --installation user   # das eigene sandbox-ai des Benutzers dort; ein systemweites bleibt
sandbox-ai hosts remove ct1
sandbox-ai llm share lms --key-to ct1   # ein LLM-Server dieser Maschine für jeden Host ([Für alle Hosts](#ein-llm-server-fuer-alle-hosts))
```

<a id="eine-sitzung-auf-einen-anderen-host"></a>
**Eine Sitzung auf einen anderen Host, mit ihrem Zustand.** `sandbox-ai session
copy NAME HOST` bringt eine Sitzung mit einem Befehl auf einen Host der Liste,
so dass der Agent sein Gespräch dort fortsetzt: ihre Konfiguration (ihre
Optionen samt dem, was ihre vertraute Projektdatei ergänzt hat, mit
`--no-config` übergeben, damit dort genau das startet), ihr HOME mit den
Sitzungsdateien des Agenten, das Agenten-Gedächtnis des Projekts (`CLAUDE.md`,
`AGENTS.md`, ..., Claudes Auto-Gedächtnis), die Checkpoints ihres Workspace
(`--no-checkpoints`: nicht) und ihre Netzwerk-Freigaben. Eine laufende Sitzung
wird für den Moment der Aufnahme pausiert (eingefroren), damit alles
zusammenpasst. Das Archiv geht über SSH als Standardeingabe von `sandbox-ai
session import -` an den Host (der braucht nur sshd und ein sandbox-ai mit
`session import`, ab 0.1.193 - kein rsync oder scp), der es wie unten prüft,
zuerst mit seinem eigenen Probelauf, und `session resume` startet sie dort.
`session move` tut dasselbe, hält die Sitzung hier pausiert, bis sie dort läuft,
und stoppt sie dann hier (ihr HOME bleibt bis `sandbox-ai session delete`); ein
Umzug, der dort scheitert, taut sie wieder auf. `--as NAME`: ein anderer Name
dort. Ordner, die dort woanders liegen, werden mit `--map
/home/ich/src=/srv/src` umgesetzt (mehrfach möglich; jeder Ordner einer
`--workspace`-Liste, Mounts, Kopien, Regelwerke und Ordner eines Presets
ebenso). Der Workspace wird standardmäßig umgesetzt (der Ordner dieses Pfads
dort, ein Klon oder ein geteilter Ordner); `--with-workspace` nimmt seine
Dateien mit (Links, Sockets und Geräte ausgelassen und gelistet), in einen
Ordner dort, den es noch nicht gibt oder der leer ist. Logins und Schlüssel
gehen nur mit `--include-secrets` mit, jedes Mal gefragt (`--yes` für Skripte):
Wer sie hat, kann sich als Sie anmelden; sonst nutzt der Host seine eigene
Anmeldung (`sandbox-ai hosts run HOST login AGENT`). Die Netzwerk-Freigaben -
was Sie mit `sandbox-ai net allow` erlaubt haben, die für ihren Lauf
beantworteten Freigaben und was für ihr Projekt "immer" erlaubt wurde - werden
gezeigt und dort nur mit `--grant-approvals` wieder erteilt (gefragt; als
Optionen `--allow-host` und `--allow-tcp` dieser einen Sitzung, nie für das
Projekt dort). Was ihr Lauf *für den Lauf* freigegeben und das Stoppen nicht
gespeichert hat (die Liste, nach der ihr nächstes Fortsetzen fragt), geht
ebenfalls mit und wird dort beim nächsten `resume` gefragt (`--again` gibt es
frei, `--no-again` vergisst es). `--check` prüft nur, und leicht: Ein kleines Archiv der Konfiguration geht hin (nie
das HOME), mit den Größen dessen, was kommt; der Host prüft die Ordner, die er braucht (der, an dem es scheitert, wird
genannt - kein nacktes "Permission denied: '/mnt/ext'" eines Ordners weit darüber), den Platz auf seinen Platten (was
gebraucht wird und was frei ist), den Namen und den Probelauf des Launchers, in begrenzter Zeit (180 s); nichts wird
pausiert, nichts bleibt dort. Die echte Kopie prüft vorher genauso, bevor die Sitzung pausiert oder ein Byte ihres
HOME gesendet wird. Der Zustand wird in einem Durchgang gepackt und gesendet (hier bleibt kein Archiv, hier wird kein
Platz gebraucht; eine Übertragung, die zehn Minuten lang nichts bewegt, wird beendet); `--via-file` schreibt ihn
zuerst in eine Datei hier - der Platz dafür wird gemessen, und die Sitzung bleibt nur pausiert, solange sie
geschrieben wird. Was die Werkzeuge wieder holen oder bauen - die Download-Caches (`~/.cache/pip`, uv ...,
npm, Cargo-Registry, Go-Module, Gradle-Downloads) und Build-Ausgaben (`node_modules`, `__pycache__` ...) - wird nicht
kopiert (der Großteil eines großen HOME): Der Befehl sagt, wie viel er ausließ, `--include-caches` nimmt es mit.
Modelle (Hugging Face, PyTorch Hub) und Werkzeugketten (die Pythons von uv, rustup, nvm, die Browser der Testwerkzeuge ...) gehen mit, denn der Host
ist vielleicht offline, und `gc` lässt sie stehen, wenn man es nicht verlangt. Ein HOME, das `gc --pack` gepackt hat, wird zuerst
entpackt. `--progress json` sagt die Phase (checking, transferring, importing, starting, cleaning) und die erledigten
Bytes und Dateien auf der Standardfehlerausgabe, ein Objekt pro Zeile, so wie die Desktop-App es für ihren
Fortschrittsbalken liest; `--progress text` ist der Standard auf einem Terminal. Auf dem Host prüft `session import
--expect-bytes N --expect-workspace-bytes M` den Platz vorher. Eine Kopie oder Verschiebung einer Sitzung läuft zur
Zeit; mit SIGTERM oder Strg-C beendet (Abbrechen der App) beendet sie die Verbindung und alles, was sie dort begann,
entfernt ihre halben Dateien und taut die Sitzung auf, und was eine getötete hinterließ (ein Staging-Ordner, eine
Pause), nimmt die nächste Kopie, Verschiebung, ein Import oder Duplikat weg. Eine Sitzung dieses Namens auf dem Host
wird abgelehnt; `--replace`
löscht sie dort zuerst (eine gestoppte), ihr HOME dort auch. `--config-only` kopiert nur die
Konfiguration, wie vor 0.1.193: dort neu gestartet, ein neues Gespräch, nichts
aus ihrem HOME (`session plan NAME --json` zeigt, womit sie startet und welche
Pfade dieses Rechners sie nennt); ein Start dort, der scheitert, hinterlässt
keine Sitzung.

Was ihr Start nennt, geht mit (0.2.91) - die Kopie startet dort mit `--no-config`, nichts davon bleibt der Projektdatei des anderen Rechners überlassen:

- **Die eigenen MCP-Server des Projekts** (`"mcp_servers"` seiner vertrauten `.sandbox-ai.json`, die sein Start mit `--mcp` nennt) werden vor der Prüfung dort als Server dieses Benutzers eingetragen (`mcp import`, geprüft wie `mcp add` einen prüft): unter ihrem Namen, oder `NAME-PROJEKT`, wenn der Host einen anderen Server dieses Namens hat (nie ersetzt; die Optionen `--mcp` und `--mcp-*` der Kopie nennen ihn so). Einer, der dort gleich definiert ist, wird so verwendet. Gesagt: `registered on HOST: fetch, search`.
- **Ihre eigenen MCP-Server** (`mcp.json`), die der Start nennt, werden dort eingetragen, wenn der Host keinen dieses Namens hat.
- Ihre Ordner folgen Ihrem `--map`; das Image eines Image-Servers wird dort per Digest gezogen oder von hier gesendet, wenn es sich nicht ziehen lässt; ein Geheimnis, das sie brauchen, wird angeboten wie eines des Starts (nach eigener Frage gesendet oder dort eingegeben).
- **Das Regelwerk des Projekts** und eine `--rules`-Datei dieses Rechners (die eines Board-Starts) werden dort abgelegt (`rules receive`) und als `--rules` gegeben.
- `--check` plant die Server dort und trägt nichts ein (sein Probelauf lässt sie aus). Ein Archiv (`session export`, eine über diesen Rechner weitergereichte Kopie) trägt sie mit: sein Import trägt sie dort ein, wo er die Sitzung ablegt (Archivversion 4: ein älteres sandbox-ai lehnt es ab, und eine Kopie bietet sein Update an).

Wohin ihre Ordner dort kommen, wird geklärt, bevor etwas gesendet wird (0.2.87):

- Der Zielhost wird zu jedem Ordner gefragt, den die Sitzung nennt (`session import - --place`, nichts wird angelegt).
- Ein Ordner, der dort nicht an seinem Pfad liegen kann (keine solche Platte, nicht schreibbar), bekommt einen Platz unter dem HOME dieses Benutzers: derselbe Pfad unter HOME, wenn er unter Ihrem lag, sonst seine letzten Teile; ein Ordner dort mit Dateien wird für `--with-workspace` nie genommen - ein freier daneben (`NAME-2`) wird vorgeschlagen.
- Am Terminal: eine Frage mit allen Plätzen, Enter übernimmt sie, oder ein getippter `PFAD` wählt einen anderen (auf dem Host erneut geprüft).
- Ohne Terminal: ein eindeutiger, schreibbarer Platz wird genommen und in einer Zeile gesagt; sonst wird nichts gesendet und das eine `--map` genannt.
- `--plan-folders` gibt nur den Plan als JSON aus; `--map` legt einen Ordner vorab fest (Skripte).
- Dieselbe Kopie oder Verschiebung noch einmal (nach einem Abbruch oder mit `--replace`) geht an den Ort, den ihr erster Lauf angelegt hat, nie in einen zweiten Ordner daneben: der Import merkt sich den Ort (`transfer-places.json` im Zustandsordner); `--replace` ersetzt dort die Dateien des Arbeitsordners, schlägt es fehl, kommen die vorigen zurück; ein Ordner mit anderem Inhalt wird nie befüllt.
- Die Zeitpläne des Arbeitsordners (`sandbox-ai schedule`, workdir darin oder darunter) gehen mit, sobald die Sitzung dort läuft: ein Verschieben legt sie dort an und pausiert sie hier (ein pausierter bleibt pausiert), ein Kopieren legt sie pausiert an; einer dieses Namens dort bleibt; einer eines Boards, eines Presets oder einer, der auf Pushes anderswo wartet, wird genannt, mit dem, was ihn anlegt; ein Timer, der dort aus ist, wird mit `--fix` oder einem Ja eingeschaltet.
- Die Dateien eines Arbeitsordners behalten, wer sie lesen und ausführen darf (nie setuid, innerhalb Ihrer umask dort; sie gehören dem Benutzer, der importiert); eine Datei mit Löchern (ein Disk-Image) bleibt eine.
- Ein Host, dessen sandbox-ai dafür zu alt ist (bis 0.2.86 ohne `session export -`/`import -`), wird an Ort und Stelle aktualisiert: eine Frage am Terminal, `--fix` ohne, dann geht dieselbe Kopie oder Verschiebung weiter; die App und die Weboberfläche bieten dort Aktualisieren an.
- Netzwerkfreigaben, die erneut erteilt werden sollen, stehen in der Frage; was dort erneut gefragt wird (Antworten "für den Lauf"), wird gesagt.
- Ein zu kleiner Datenträger sagt, was nicht passte, wie viel frei ist und was es weglässt (`--map PFAD=ORDNER`, `--no-checkpoints`).
- Eine Sitzung dieses Namens dort: am Terminal gefragt (anderer Name oder ersetzen); ohne Terminal abgelehnt, bevor etwas gesendet wird (`--as`, `--replace`).
- `session move --delete-source` löscht die Sitzung hier, sobald sie dort läuft (jede Datei wurde dort geprüft); am Terminal wird am Ende gefragt, Nein zuerst; ein Skript lässt sie hier gestoppt.
- Links, die im Workspace oder im HOME bleiben, gehen als Links mit; einer, der nach außen zeigt, eine unlesbare Datei und ein Name, den die Platte des Ziels nicht von einem anderen unterscheidet (macOS: `Case.txt`, `case.txt`), werden genannt.
- `session move --delete-source` behält ein HOME, dessen Einträge nicht alle mitgingen: am Terminal mit diesem Hinweis gefragt, ohne Terminal gestoppt und behalten.
- `session move|copy ... --finish` startet, was ein früheres Verschieben oder Kopieren dort importiert und nicht gestartet hat (sein Start schlug fehl oder die Verbindung brach ab), dann stoppt ein Verschieben sie hier; nichts wird erneut gesendet.
- Ihre Kits (`--kit NAME`) gehen mit: gepackt, wo die Sitzung ist (`kits pack NAME --json`), vom Ziel behalten (`kits receive --json`); ein Kit dieses Namens dort mit anderem Inhalt bleibt und wird genannt.
- `HOST:NAME`: Ein Secret, das nur der Host der Sitzung hält, wird nach eigener Frage von dort gesendet (`secrets send NAME ZIEL --from HOST`: eine Pipe dieser Maschine zwischen `secrets relay NAME` dort und `secrets set` am Ziel - nie Platte, Argumente oder Logs dieser Maschine). Ein gesperrter Speicher dort und ein fehlendes Primärpasswort am Ziel werden vom Senden gefragt und erledigt.
- Ein gesperrter Secret-Speicher am Ziel wird geöffnet, bevor etwas gesendet wird (Passwort hier getippt, in jenen Host); ohne Terminal: abgelehnt mit dem `secrets unlock` jenes Hosts.
- Ein weitergereichtes Verschieben hält die Sitzung auf ihrem Host pausiert, bis sie dort gestoppt wird (`session export NAME - --hold`); schlägt etwas fehl, läuft sie wieder.
- Älteres sandbox-ai: Eine Quelle vor 0.2.87 kann keinen Zustand senden und wird abgelehnt, bevor etwas läuft (`hosts update HOST`); ein älteres Ziel behält den Zustand, legt aber keine Links an - wird gesagt.
- Was der Host sagt, während die Sitzung dort startet (ein Image wird zuerst gebaut), wird laufend weitergegeben.
- App: Die Felder des Dialogs zeigen die vorgeschlagenen Plätze, änderbar oder aus den Ordnern des Hosts gewählt (…). Verschieben bietet *Danach hier löschen*. Web: Starts, Auf Host… - derselbe Plan, ein Feld je Ordner mit Wählen… (Ordner des Ziels), dann Kopieren oder Verschieben; fehlende Secrets, ein gesperrter Speicher und ein älterer Host werden in der Karte behoben, dann geht es weiter.

**Läuft eine Sandbox auf einem Host weiter, wenn die App weg ist?** Ja. Ein Start auf einem Host (der Terminal-Tab
der App ist `ssh -tt HOST sandbox-ai AGENT ...`, eine Kopie oder Verschiebung setzt ihn mit `session resume` fort)
läuft als Sitzung: Sein Supervisor wird in einer eigenen Session gestartet, ohne Terminal und ohne Pipe der Verbindung
(seine Ausgabe geht in sein `supervisor.log`), und der Tab hängt sich nur an sein tmux. Das Schließen der App, des
Tabs oder der Verbindung legt das Anhängen auf, nie die Sandbox; `sandbox-ai hosts run HOST -- list` zeigt sie laufen,
`attach` holt das Terminal zurück. Nur ein Start, der keine Sitzung ist (`--no-tmux`, eine einmalige `-p`-Aufgabe),
endet mit seinem Terminal. Beenden kann sie noch der Host selbst: Ohne *linger* beendet systemd Ihre
Benutzersitzung beim letzten Logout dort - und rootless Podman mit ihr. Ein über SSH gemachter Start auf so einem Host
sagt es einmal (`loginctl enable-linger BENUTZER` auf dem Host behebt es; `sandbox-ai doctor` dort prüft es auch).

Der Zustand ist der Standard von copy und move, weil "eine Sandbox auf ein
anderes System umziehen" heißt, dass der Agent dort weitermacht, wo er war: eine
Kopie nur der Konfiguration beginnt ein neues Gespräch und lässt Gedächtnis und
Checkpoints zurück.

Das Gespräch geht von selbst weiter, wo der Agent ein eigenes "das letzte
fortsetzen" hat (`sandbox-ai resume`: Claude Code, Codex, OpenCode, OpenCode 2,
Hermes, Qwen Code, Goose, Pi, oh-my-pi, Mistral Vibe, ZCode; Letta Code macht ohnehin mit dem letzten des
Projekts weiter). DeepSeek Harness, OpenHands und nanobot haben keines: Ihre
Sitzungen gehen im HOME mit und stehen dort in ihrer eigenen Sitzungsliste zur
Wahl.

<a id="eine-sitzung-als-archiv"></a>
**Eine Sitzung als Archiv, überall importiert.** `sandbox-ai session export
NAME AUS.tar.gz` schreibt denselben Zustand in ein Archiv (siehe unten; für
eine Sitzung mit Konfiguration, Gedächtnis, Checkpoints, Freigaben und mit
`--with-workspace` den Dateien ihres Workspace) mit einer `manifest.json`, die
seine Version und jede Datei mit Größe und SHA-256 nennt. `sandbox-ai session
import DATEI [--as NAME] [--map LOKAL=REMOTE]...` nimmt es auf jedem Rechner,
auch einem, der nicht in Ihren Hosts ist (`-` liest die Standardeingabe), als
gestoppte Sitzung, die `sandbox-ai resume NAME` fortsetzt, samt Gespräch. Das
Archiv ist nicht vertrauenswürdige Eingabe, woher es auch kommt: Es wird als
Strom gelesen und nie von tar selbst entpackt - nur Ordner und reguläre Dateien
unter seinem einen obersten Ordner werden genommen (ein absoluter Pfad, `..`,
ein Link, harter Link, ein Gerät, FIFO oder eine Sparse-Datei lehnt das ganze
Archiv ab); jede Datei wird mit `O_EXCL` und `O_NOFOLLOW` in einen privaten
Zwischenordner geschrieben, ihr Modus auf Ihre eigenen Lese-, Schreib- und
Ausführrechte gekürzt (kein setuid, setgid oder Sticky-Bit), in den Grenzen des
Exports (eine Datei 4 GiB, 64 GiB und 500 000 Dateien insgesamt, tar-Köpfe
1 MiB) und mit 512 MiB, die auf der Platte frei bleiben; jede Datei muss zum
Manifest passen, jeder Inhalt eines Checkpoints zu seinem SHA-256-Namen. Seine
Konfiguration wird wie ein Start geprüft: ein Agent, den dieses sandbox-ai hat,
Optionen, die sich lesen lassen, keine Option, die eine Sitzung nie speichert
(`--state-dir`, Sockets, ihr Pod, ihr Name: abgelehnt), ihre Ordner umgesetzt,
und der eigene Probelauf des Launchers (die Richtlinie des Administrators, der
Sicherheitsmodus, private Orte, Geräte, das Netz), bevor etwas bleibt.
Optionen, die der Sandbox Geheimnisse dieses Rechners geben (`--api-key`,
`--env`, `--secret-env`, `--git-token-*`, `--auth-file`, `--copy`, ...) oder
Ordner davon außer ihrem Workspace, werden gelistet und zuerst gefragt (`--yes`
für Skripte). Das Gedächtnis kommt in den Gedächtnisspeicher des Projekts dort,
wo der eine Datei nicht hat (eine, die das Projekt dort anders hat, bleibt: Sie
gehört dem Projekt und wird genannt); die Checkpoints in den Checkpoint-Speicher
dieses Projekts als die der neuen Sitzung (`sandbox-ai checkpoint list NAME`).
`--check` prüft und behält nichts; `--no-workspace` lässt die Workspace-Dateien
des Archivs aus (sie startet auf dem Ordner dort); `--replace` ersetzt eine
gestoppte Sitzung dieses Namens; `--grant-approvals` wie oben. Die in ihrem HOME
ausgelegten Köder (Canaries) gehen nie mit (die Sandbox dort bekommt eigene).

<a id="ein-duplikat-einer-sitzung"></a>
**Ein Duplikat hier.** `sandbox-ai session duplicate NAME NEU` macht eine
zweite Sitzung dieses Rechners aus dem Zustand von NAME, über denselben Export
und Import: ihr eigenes HOME (eine Kopie, mit den Sitzungsdateien des Agenten:
Sie setzt dasselbe Gespräch fort) und ihr eigener Name, ihr Gedächtnis und ihre
Checkpoints; beide können laufen. Was die eine ändert, sieht die andere nicht:
das HOME, das Gespräch, die gespeicherten Optionen (`resume`, `session options`),
die Checkpoints und das Gedächtnis des Agenten gehören jeder für sich (ein
Duplikat im Ordner des Originals behält ein eigenes Gedächtnis, kopiert aus dem
des Projekts; das des Originals und des Projekts bleiben, wie sie sind). Der
Arbeitsordner ist Ihre Wahl (Dialoge und Web bieten die drei an): derselbe Ordner,
gemeinsam (Standard; eine Zeile auf der Fehlerausgabe sagt, dass beide Agenten
dieselben Dateien ändern); `--with-workspace` kopiert ihn (daneben als
`WORKSPACE-NEU` oder `--folder ORDNER`); `--folder ORDNER` allein nutzt einen
anderen Ordner, nichts wird kopiert. Ein fehlender Ordner wird zuerst angelegt,
bevor etwas pausiert wird, und bei einem Fehler wieder entfernt; was den alten
Ordner nannte (`--workspace`, `--mount`, `--mcp-mount`, `--preset-value`) folgt.
Geteilt ist, solange beide in einem Ordner arbeiten, was zum *Ordner* gehört: seine
Dateien, seine Projektdatei `.sandbox-ai.json` (was das Übernehmen des Boards
schreibt) und die Immer-Freigaben und Erlaubnislisten des Projekts; der Start sagt
es. Das Board zeigt von zwei Sitzungen eines Ordners jeder ein eigenes Board, gemacht
aus den Optionen, mit denen sie startet. Nicht gestartet: `sandbox-ai resume NEU`.
Logins und Freigaben wie oben (`--include-secrets`, `--grant-approvals`,
gefragt).

Die Seiten *Sitzungen* und *Board* der Desktop-App haben *Auf Host kopieren…*,
*Auf Host umziehen…* (das Kästchen *Mit ihrem Zustand*), *Duplizieren…*, *Mit Zustand exportieren…*
und *Importieren…*; die Weboberfläche bei einem Start *Duplizieren* und
*Exportieren*, bei ihren Sitzungen *Importieren*.

```bash
sandbox-ai session move web ct1 --map /home/ich/src=/srv/src  # Gespräch, Gedächtnis, Checkpoints dort; hier gestoppt
sandbox-ai session copy web ct1 --with-workspace --check     # ihre Dateien auch mit: nur geprüft
sandbox-ai session copy web ct1 --config-only                # nur ihre Konfiguration, ein neues Gespräch dort
sandbox-ai session copy ct1:web local                        # die Sitzung eines Hosts auf diesen Rechner (hier vermittelt: Export dort | Import hier)
sandbox-ai session move ct1:web ct2 --as web2                # Host zu Host über diesen Rechner: keiner braucht den Schlüssel des anderen
sandbox-ai session export web ~/web.tar.gz --with-workspace
sandbox-ai session export web - | ssh box sandbox-ai session import -   # AUS -: das Archiv auf der Standardausgabe
sandbox-ai session import ~/web.tar.gz --as web --map /home/ich/src=/srv/src --check
sandbox-ai session import ~/web.tar.gz --as web --yes --checked SHA256   # genau das Archiv, das die Prüfung las (ihr manifest_sha256)
sandbox-ai session import ~/web.tar.gz --as web --map /home/ich/src=/srv/src --grant-approvals
sandbox-ai session duplicate web web-versuch --with-workspace  # eine zweite daneben
sandbox-ai session duplicate web web-versuch --folder ~/arbeit/web-versuch  # arbeitet dort (angelegt), ohne Kopie
```

<a id="eine-neue-sandbox-aus-einer-sitzung"></a>
**Eine neue Sandbox oder ein Preset aus einer Sitzung.** Womit eine Sitzung
gestartet wurde - Agent, Optionen, was ihre vertraute Projektdatei hinzufügt,
MCP-Server, Toolchains, Kits, Limits, Workspaces - sind ihre Einstellungen.
`sandbox-ai session new-from NAME` gibt die Kommandozeile einer *neuen* Sitzung
damit aus (mit eigenem HOME und eigener Unterhaltung: `duplicate` nimmt beides
mit): `--name NEU` (Vorgabe `NAME-2` ...), die Workspaces von NAME, oder
`--without-workspaces` (sie arbeitet in dem Ordner, in dem Sie sie starten),
oder `--workspace VERZ` (wiederholbar) statt der von NAME; `--start` startet
sie. Die Projektdatei wird nicht noch einmal gelesen (`--no-config`: ihre
Einstellungen stehen in der Zeile). Weggelassen und genannt wird, was zum alten
Lauf gehört (Name, Sockets, Pod, HOME-Ordner); ein von einem anderen Lauf
geliehenes VPN wird abgelehnt. `sandbox-ai session preset NAME --as ID` schreibt
aus demselben Start ein eigenes Preset (`~/.config/sandbox-ai/presets/ID.json`):
jeder Ordner - die Workspaces (nicht mit `--without-workspaces`), Mounts, Ordner
der MCP-Server - wird ein Wert (`{workspace}`, `{mount}` ...) mit dem Pfad dieses
Rechners als Vorgabe, sodass es hier unverändert startet und anderswo nach einem
anderen Ordner fragt; ein Regelwerk liegt daneben (`ID.rules.json`). Nie darin:
Anmeldungen und was ein Preset nicht setzen darf, ein Wert, der wie ein
Zugangsdatum aussieht (ein Secret wird genannt, nie gegeben); was fehlt, wird
gesagt und im Preset vermerkt. Beide nehmen `--host HOST` (die Sitzung dort, die
neue Sitzung oder das Preset dort) und `--json`. In der Desktop-App hat der
Rechtsklick auf eine Sitzung (Seite Sitzungen) oder einen Terminal-Tab *Neu aus
dieser Sandbox*: dieselben beiden, ein neues Projekt auf dem Board mit ihrem Start
und *Als Vorlage speichern…*. Die Weboberfläche hat *Neu daraus…* in der Zeile einer Sitzung:
zuerst ihre Kommandozeile, dann *Starten* (ihre Workspaces oder ein Ordner dort) oder *Als Vorlage speichern*.

```bash
sandbox-ai session new-from web --workspace ~/src/other --name web-other      # eine Zeile zum Ausführen, oder --start
sandbox-ai session preset web --as web-setup --title "Web-Setup"               # danach: sandbox-ai codex --preset web-setup
```

<a id="gedaechtnis-und-dateien-einer-sitzung"></a>
**Gedächtnis und Dateien einer Sitzung.** Nur lesend, für einen Start, der
läuft, pausiert ist oder mit aufbewahrtem HOME gestoppt wurde (`sandbox-ai
list`); dasselbe in der App (Seite Sitzungen: *Gedächtnis…*,
*Sitzungsdateien…*) und in der Weboberfläche (die Zeile eines Starts:
*Gedächtnis*, *Sitzungsdateien*).

- `sandbox-ai session memory NAME` listet das Gedächtnis des Agenten: seine
  Gedächtnisdatei (`CLAUDE.md`, `AGENTS.md`, `QWEN.md`, ...) und sein
  Auto-Gedächtnis (Claudes Index `MEMORY.md` und jede Gedächtnisdatei), mit
  Größe und Zeit. Solange der Start läuft oder pausiert ist, ist es die lebende
  Kopie in seinem HOME; nachdem er gestoppt wurde, was in den
  Gedächtnisspeicher des Projekts zurückging (`~/.local/state/sandbox-ai/memory/`);
  die erste Zeile sagt, welches. `--from home|store` wählt, `--file F` zeigt
  eine Datei (ihr Name wie gelistet), `--all` jede, `--raw` nur den Text,
  `--json` alles als JSON.
- `sandbox-ai session files NAME` listet die eigenen Sitzungsdateien der
  Agenten in seinem HOME: Claude Codes `~/.claude/projects/*/*.jsonl`, Codex'
  `~/.codex/sessions`, OpenCodes Datenbank und Ablage, Pis
  `~/.pi/agent/sessions` - und, als nicht geprüft markiert (der Ordner, den die
  Prüfung des jeweiligen Agenten nennt, die Dateien so genommen, wie sie
  aussehen), DeepSeek Harness, nanobot, Letta Code, OpenHands, Hermes, Qwen
  Code und Goose. `--file F` zeigt eine als Gespräch: Benutzer, Assistent,
  Werkzeugaufrufe und ihre Ergebnisse mit ihren Zeiten, lange Werkzeugein- und
  -ausgaben gekürzt, außer mit `--full`; `--raw` die Datei, wie sie ist.
- `sandbox-ai session files NAME --search MUSTER [--text TEXT] [--case]`
  durchsucht sie dort, wo der Start ist (mit `--host` dort): die Namen nach den
  Mustern des Dateimanagers der Desktop-App - `*` beliebige Zeichen, `?` eines,
  `[abc]` eines davon, `**` beliebige Ordner (`.claude/**/*.jsonl`), ohne
  Platzhalter ein Teil des Namens - und mit `--text` die Dateien, die ihn
  enthalten, jede mit ihrer Zeile und dem Teil davon um den Text. Begrenzt
  (1000 Dateien, 16 MiB einer Datei, 256 MiB insgesamt, 60 s; jede erreichte
  Grenze wird gesagt), in binäre Dateien wird nicht hineingeschaut, eine als
  Anmeldung oder Schlüssel markierte Datei wird nur über ihren Namen gefunden.
  *Sitzungsdateien…* der Weboberfläche hat die Suche.
- **Logins und Schlüssel sind standardmäßig sichtbar.** Eine Datei, die wie
  eines aussieht - nach ihrem Namen (`~/.git-credentials`, `.netrc`, die
  Login-Datei eines Agenten, die Logins von gh, Docker und Kubernetes, Lettas
  Anbieterschlüssel, ein Name mit token, secret, credential oder password)
  oder, im Gedächtnis, nach ihrem Inhalt (ein privater Schlüssel, ein
  Platzhalter eines Geheimnisses, das der Launcher gab) -, wird wie jede andere
  Datei mit Name, Größe und Datum gelistet und markiert (*LOGIN OR KEY*,
  `"secret"` im JSON: warum). Ihr Text wird nur auf Nachfrage gezeigt:
  `--file F --show-secret` (auch `--raw`; ohne es fragen ein Terminal, App und
  Weboberfläche zuerst, Nein zuerst, mit einer Warnung). `--hide-secrets` oder `sandbox-ai defaults set
  hide_secrets true` (Einstellungen > Datenschutz: *Anmeldungen und Schlüssel
  in Dateiansichten ausblenden*, in App und Weboberfläche) lässt sie wie
  früher aus den Listen weg; die Liste sagt, wie viele. Die Seite *Dateien*
  der App listet immer jede Datei eines Ordners, Logins und Schlüssel
  eingeschlossen.
- `sandbox-ai session export NAME AUS.tar.gz` schreibt `session.json`,
  `exit.json`, `supervisor.log` und das aufbewahrte HOME des Starts in ein
  neues Archiv (nie über eine Datei, die da ist) - bei einer Sitzung auch ihren
  Zustand: Konfiguration, Gedächtnis, Checkpoints (`--no-checkpoints`: nicht),
  Netzwerk-Freigaben, mit `--with-workspace` die Dateien ihres Workspace, und
  eine `manifest.json` mit dem SHA-256 jeder Datei ([eine Sitzung als
  Archiv](#eine-sitzung-als-archiv); eine laufende Sitzung wird so lange
  pausiert, Logins und Schlüssel auch aus den Checkpoints ausgelassen: dort
  übersprungen, damit eine Wiederherstellung sie behält). Ein Archiv ist zum
  Weitergeben gemacht, darum standardmäßig ausgelassen und mit Namen in der
  Ausgabe und in `export.json` des Archivs gelistet: die Logins der Agenten,
  Schlüssel und alles, was wie ein Login heißt, Dateien mit einem Platzhalter
  eines Geheimnisses, das der Launcher gab - und immer Links, Sockets und
  FIFOs. `--include-secrets` nimmt die Logins und Schlüssel auf (am Terminal
  zuerst gefragt; `--yes` für Skripte; *Mit Anmeldungen und Schlüsseln* in App
  und Weboberfläche fragt ebenso): Wer ein solches Archiv hat, kann sich als
  Sie anmelden.
- `--host HOST`: ein Start eines Hosts von `sandbox-ai hosts` (export: AUS
  wird dort geschrieben).

Das HOME gehört dem Agenten: Es wird gelesen, ohne einem Link zu folgen (jeder
Teil mit `O_NOFOLLOW` geöffnet), nur reguläre Dateien, in Grenzen je Datei
(16 MiB gezeigt), insgesamt und an Zahl; jeder Text wird mit maskierten
Steuerzeichen gezeigt, nie als Markup; `--file` nimmt einen Namen der Liste,
nie einen Pfad.

```bash
sandbox-ai session memory web                                   # seine Gedächtnisdateien
sandbox-ai session memory web --file .claude/CLAUDE.md --raw    # eine, wie sie ist
sandbox-ai session files web --file .claude/projects/-work/1f2e.jsonl --full
sandbox-ai session files web --file .letta/lc-local-backend/providers/auth.json --show-secret
sandbox-ai session export web ~/web-sitzung.tar.gz
sandbox-ai session export web ~/web-voll.tar.gz --include-secrets   # fragt zuerst
```

<a id="ein-board-oder-eine-sitzung-als-eine-datei"></a>
**Ein Board oder eine Sitzung als eine Datei.** `sandbox-ai board export
--session NAME AUS` (oder `--board DATEI`: eine Board-Datei, etwa das Board der
App) schreibt eine Datei, ein Paket, das auf einem anderen Rechner - oder auf
diesem nach einer Neuinstallation - alles wieder anlegt, was der Start braucht
und nur hier existiert, ohne diesen Rechner:

- den Start (Agent, Optionen samt dem, was die vertraute Projektdatei hinzufügt,
  Argumente des Agenten) und beim Board der App das Board selbst (Teile, Plätze,
  Beschriftungen, Brücken, Team);
- jeden Ordner als Platzhalter `<folder:NAME>` mit seinem Pfad als Vorgabewert,
  beim Import erfragt (`--map ALT=NEU`), nie seinen Inhalt;
- was er von Ihnen nutzt: Vorlagen, MCP-Server (wie `mcp export` sie schreibt,
  Images mit Digest gepinnt; die eigenen Server eines Projekts werden Ihre),
  LLM-Server (ohne Schlüssel), Regelsätze (ihr Inhalt), Kits (ihre Dateien),
  Image-Varianten (ihre Erweiterung, nicht das Image), die Einträge Ihrer
  Images, den Schleifenschutz Ihrer Standardwerte;
- nur mit Namen: Geheimnisse, Host-Variablen (`--env`), Identitäten,
  VPN-Profile;
- mit `--images`: die Images der MCP-Server und Ihre Images (`podman save`),
  damit es offline funktioniert - dann ist das Paket ein tar-Archiv
  (`bundle.json` zuerst, dann `images/N.tar`); die eigenen Images der Agenten
  nie (jeder Rechner baut sie).

Format: ein JSON-Dokument `{"schema": "sandbox-ai-bundle", "version": 1, "start",
"board", "folders", "values", "secrets", "env", "by_name", "withheld", "parts",
"images", ...}`. Nie darin: der Wert eines Geheimnisses, ein Token, ein Passwort,
eine Anmeldung (`--copy-auth`, `--auth-file`, `--git-credentials`,
`--git-token-file`, `--local-config` und eine hineinkopierte Anmeldedatei werden
weggelassen und genannt), eine versiegelte VPN-Datei, Cookies oder der Inhalt
eines HOME; ein Wert, der wie ein Zugangsdatum aussieht, wird zurückgehalten
(`<text:NAME>`) und beim Import erfragt (`--value NAME=WERT`). Es enthält die
Pfade und Namen dieses Rechners: Geben Sie es bewusst weiter.

`sandbox-ai board import DATEI` übernimmt es als weitergegeben, nicht als Ihres:
Was eine weitergegebene Vorlage nicht enthalten darf, wird abgelehnt (ein Login
oder Token, aus einer Datei gelesen, die internen Optionen eines Starts,
`--llm-traffic all`, `--vpn-bypass-*`, versteckte Zeichen, ein Ordner, der kein
Platzhalter ist, ein Pfad zu einem Regelsatz), MCP-Server werden geprüft wie bei
`mcp import`, Archiveinträge sind Daten (nur `bundle.json` und `images/N.tar`,
reguläre Dateien, Größe und Digest geprüft; kein eigener Pfad, kein Link), und
ein Image-Archiv, das andere Images als seine eigenen nennt, wird nie geladen.
Zuerst kommt der Plan (`--check` schreibt nichts): was angelegt, wiederverwendet
(dasselbe ist hier), ersetzt wird, welche Geheimnisse, Identitäten, VPN-Profile
und Images diesem Rechner fehlen (mit dem Befehl, der jedes gibt), und eine
Warnung für jedes Geheimnis dieses Rechners, das der Start weitergibt, und wohin
(`--api-key` an einen Host, `--git-token-secret` für einen Server,
`--secret-env` in die Sandbox, `--mcp-env`, `--service`, der Schlüssel eines
mitgebrachten LLM-Servers): Diese Hosts hat gewählt, wer das Bundle gemacht hat. Nichts wird
geschrieben, bevor es bestätigt ist (`--yes`, wo nichts fragen kann). Ein
gleichnamiges, anders definiertes Teil wird abgelehnt, außer es wird umbenannt
(`--rename mcp:ALT=NEU`) oder ersetzt (`--replace mcp:NAME`); ein Ordner, dessen
Vorgabe ein privater Ort ist, nur wenn Sie ihn selbst angeben (`--map`, mit
Warnung). Das importierte Board liegt in `~/.config/sandbox-ai/boards/NAME.json`:
`board list`, `board show NAME` (seine Befehlszeile; `--check`: der Probelauf
des Launchers dort), `board delete NAME`; das Board der App zeigt es. `--host
HOST` exportiert die Sitzung eines Hosts (die Datei wird hier geschrieben) oder
importiert auf einem Host.

```bash
sandbox-ai board export --session web web.json             # eine Sitzung, laufend oder nicht
sandbox-ai board export --session web web.tar --images     # mit ihren Images: funktioniert offline
sandbox-ai board import web.json --check                   # der Plan: nichts wird geschrieben
sandbox-ai board import web.json --map '<folder:proj>=/srv/proj' --yes
sandbox-ai board show web --check                          # ihre Befehlszeile und der Probelauf hier
```

Die Liste liegt in `~/.config/sandbox-ai/hosts.json`, neben `local` (diesem
Rechner). Jeder Host wird mit Ihren SSH-Schlüsseln erreicht:

- `BatchMode`: nie eine Passwortabfrage, die hängen bleibt;
- der Host-Schlüssel wird beim ersten Kontakt gemerkt (in
  `~/.config/sandbox-ai/known_hosts`, `~/.ssh/known_hosts` wird auch gelesen)
  und danach streng geprüft;
- jedes Argument wird einzeln gequotet, für `/bin/sh`, über seinen Pfad
  gestartet: Die Zeile, die ssh Ihrer Login-Shell dort gibt, ist
  `/bin/sh -c '...'` mit dem Skript darin in Zeichen, die jede Shell gleich
  liest (die übrigen als `\0NNN`, die das eigene `printf %b` von sh zurückwandelt),
  sodass eine Login-Shell, die nicht POSIX ist (fish, csh, tcsh), nie ein
  Argument zerlegt;
- `--identity DATEI` wählt einen Schlüssel, `--port N` einen Port.

ssh lehnt eine Schlüsseldatei ab, die andere lesen können ("UNPROTECTED
PRIVATE KEY FILE"). `hosts add` und `hosts test` (und die Hosts-Seiten der
App und der Web-Oberfläche) machen einen solchen Schlüssel privat (`chmod
600`), nennen die Datei und ihren alten Modus und versuchen die Verbindung
erneut: den `--identity` des Hosts, sonst Ihre `~/.ssh/id_*`, und einen
Schlüssel, den ssh als zu offen nennt. Geändert werden nur reguläre Dateien,
die Ihnen gehören, nie über einen symbolischen Link (der wird mit dem Befehl
genannt); ein `~/.ssh`, in das andere schreiben können, wird genannt, nicht
geändert.

Auf den Hosts lauscht nichts ins Netz: Sie brauchen nur sshd und sandbox-ai.
Jeder Befehl für einen Host führt dort `~/.local/bin/sandbox-ai` aus, wenn es
das gibt (die eigene Installation des SSH-Benutzers, wo `install.sh` sie
ablegt), sonst das `sandbox-ai` im PATH des SSH-Befehls: Ein Terminal dort
findet dasselbe, denn der PATH-Block von `install.sh` in `~/.bashrc` stellt
`~/.local/bin` nach vorn - ein nicht interaktiver SSH-Befehl liest aber keine
`~/.bashrc` und fand stattdessen eine systemweite Installation in
`/usr/local/bin`, sodass die Befehle der App und ihr Aktualisieren ein anderes
sandbox-ai trafen als das, das ein Terminal dort ausführt. `--command PFAD`
nennt einen anderen Ort.

**Mehrere Installationen auf einem Host.** Ein Host kann die eigene
Installation des Benutzers und eine systemweite haben (`install.sh` als root:
`/usr/local/lib/sandbox-ai`, die Befehle in `/usr/local/bin`), oder daneben
eine von pip, pipx oder ein Paket. `hosts list` nennt jede (`--json`:
`installations`, jede mit Art, Version und Ort, welche ein Terminal dort
ausführt und welche die Befehle ausführen; `differ`, wenn das zwei
verschiedene sind): Die Versionsspalte ist die, die die Befehle ausführen, die
anderen folgen, z. B. `0.1.188 (Benutzer), aktuell; System 0.1.234`, und ein
Terminal, das eine andere ausführt, wird genannt.

### Die Hosts aktualisieren

`sandbox-ai hosts update NAME...` (oder `--all`) führt auf jedem Host dessen
eigenes `sandbox-ai update` aus: das Update von install.sh, geprüft gegen die
Release-Schlüssel der Installation dort, als dieselbe Art Installation. Es
zeigt pro Host die alte und die neue Version, was schiefging, und eine
Zusammenfassung; `--version X.Y.Z` wählt ein Release (ein älteres als das
installierte: mit `--allow-downgrade`, auf einem Terminal einmal gefragt), `--jobs N` aktualisiert
N Hosts gleichzeitig, `--json` ist für Programme. `hosts list` zeigt die
Version jedes Hosts und ob ein neueres Release da ist (das eigene `update
--check` des Hosts, 10 Minuten gemerkt; `--refresh` fragt sofort, `--cached`
fragt keinen Host). Nach einem Update wird die Version des Hosts sofort neu
gelesen und gemerkt: `hosts list --cached`, die Seite Hosts der App und die
Web-Oberfläche zeigen die neue (vorher blieb die Spalte bis zum nächsten Blick
leer). Ein Host mit der eigenen Installation des Benutzers und einer
systemweiten aktualisiert die, die seine Befehle ausführen (die eigene, wie
ein Terminal dort sie findet); `--installation user|system` nimmt die andere,
`--installation all` beide; jedes Ergebnis nennt die aktualisierte
Installation.

| Installation auf dem Host | Was `hosts update` tut |
|---|---|
| install.sh für einen Benutzer (`~/.local/share/sandbox-ai`) | `sandbox-ai update --user` als dieser Benutzer |
| install.sh als root (`PREFIX/lib/sandbox-ai`) | `sudo -n sandbox-ai update --system --prefix PREFIX` mit `--sudo` oder der Einstellung des Hosts (`hosts set NAME --update-sudo on`, oder `hosts add ... --update-sudo`); ohne sie sagt es das |
| ein Git-Checkout | `sandbox-ai update --yes` dort, als dessen Benutzer: `git pull --ff-only`, dann `./install.sh --from .` (kein `--version`: ein Checkout folgt seinem Branch) |
| pip, ein Paket (pyz, AppImage), das sich selbst ersetzt | sein eigenes `sandbox-ai update`; eines, das das nicht tut: nichts - es nennt die Installation und den Weg, sie zu aktualisieren (pip, die Release-Seite), oder sie mit install.sh zu installieren |

`sudo -n` fragt nie nach einem Passwort. Will sudo dort eines, sagt `hosts
update` das und führt das Update aus einem Terminal heraus dort mit `ssh -t
... sudo` aus, wo sudo fragt; die App und die Web-Oberfläche öffnen es in
einem Terminal-Tab. Eine Regel in sudoers (`NOPASSWD` für genau diesen
Befehl) erspart die Frage. `--no-sudo` nutzt nie sudo, gleich, was der Host eingestellt hat (`hosts update` lässt es ohnehin weg, wenn der SSH-Benutzer root ist), und
`hosts install NAME --dry-run` sagt nur, was es täte: für den Benutzer oder das System, als root oder mit sudo. Dieser Rechner aktualisiert sich mit `sandbox-ai
update` (`--all` lässt ihn aus).

`sandbox-ai hosts update NAME --from-here` installiert dort die Kopie von
sandbox-ai dieser Maschine statt des signierten Releases, als dieselbe Art
Installation (die eigene des Benutzers, oder für alle Benutzer unter ihrem
Präfix, mit sudo wie oben): für einen Host, der den Release-Server nicht
erreicht, oder bevor ein Release veröffentlicht ist. Es nimmt kein
`--version` (es ist die Version dieser Maschine); `hosts install NAME
--from-here` tut dasselbe für einen Host ohne sandbox-ai. Ist die Kopie dieser
Maschine eine pip-Installation (kein install.sh-Baum zum Senden), wird das signierte Release
ihrer Version hier geladen, geprüft und stattdessen gesendet (`--download`: sein install.sh und
seine Schlüssel).

Auf einem Terminal fragt `hosts update` einmal und macht weiter, wenn der Host
sudo braucht (`--sudo`) oder kein veröffentlichtes Release zu nehmen hat
(`--from-here`); `--mode` auf einem Host ohne Update-Modi aktualisiert ihn
zuerst. `hosts install` installiert nach einer Frage die Werkzeuge, die dem
Host fehlen (bash, tar, gzip, python3), mit seinem Paketmanager; `hosts test`
und `hosts add` bieten die Korrekturen an, die der Doctor des Hosts fand,
`hosts list` die der SSH-Probleme, die es zeigt.

### Auf einem Host deinstallieren

`sandbox-ai hosts uninstall NAME` entfernt sandbox-ai dort mit dem eigenen
`sandbox-ai uninstall` des Hosts, ausgeführt vom Befehl der gewählten
Installation (damit genau diese geht): `--installation user` die eigene des
SSH-Benutzers (ihre Befehls-Links, ihr Ordner, ihr PATH-Block in `~/.bashrc`;
eine systemweite Installation bleibt und ist von da an die, die läuft),
`--installation system` die systemweite (die von root: mit `sudo -n`, wenn der
SSH-Benutzer nicht root ist; will sudo ein Passwort, fragt es aus einem
Terminal heraus dort, und die App und die Web-Oberfläche öffnen einen
Terminal-Tab). Ein Host mit einer Installation braucht kein `--installation`;
bei zweien nennt es beide und entfernt nichts. Zuerst die eigene Tabelle des
Hosts dazu, was geht (sein `uninstall --dry-run`; `--dry-run` zeigt nur sie),
dann eine Frage hier (`--yes` beantwortet sie; ohne Terminal wird ohne
`--yes` nichts entfernt). `--purge`, `--secrets`, `--mcp-data` und
`--stop-running` sind die eigenen Optionen von `uninstall` dort: `--purge`
entfernt auch die sandbox-ai-Daten des SSH-Benutzers dort, `--secrets` (mit
`--purge`) seine Geheimnisse und Anmeldungen, die sich nicht wiederherstellen
lassen; `--purge` wird mit sudo abgelehnt (es entfernte die Daten von root).
Der Host bleibt in der Liste (wieder installieren mit `hosts install`), außer
mit `--remove-from-list`. Dieser Rechner wird so nie entfernt (die App läuft
aus ihm): `sandbox-ai uninstall` in einem Terminal hier. In der App:
Deinstallieren… auf der Seite Hosts (und im Rechtsklick-Menü der Liste), mit
der Installation, den Optionen und der Tabelle des Hosts in einem Dialog; in
der Web-Oberfläche: Deinstallieren… in der Zeile des Hosts. Ein Host, dessen
sandbox-ai nur eine pip-Installation oder ein Paket ist: sein eigenes `sandbox-ai uninstall`
läuft dort in einem Terminal (einmal gefragt; es fragt, bevor es das Programm entfernt).

# GUI-Apps, Toolchains und Hardware

[English](../environment.md) · [Übersicht der Anleitung](README.md) · [README](../../../README_DE.md)

Browser und GUI-Apps in der Sandbox, eingebundene Build-Werkzeuge sowie Geräte und GPUs.

**Auf dieser Seite**

- [GUI-Programme und Browser](#gui-programme-und-browser)
  - [Der eigene Browser der Sandbox (`--browser`)](#der-eigene-browser-der-sandbox---browser)
- [Toolchains: Bauwerkzeuge zum Einhängen](#toolchains-bauwerkzeuge-zum-einhängen)
- [Hardware: Geräte und GPUs](#hardware-geräte-und-gpus)
  - [1. Ein Dienst auf dem Host (am sichersten)](#1-ein-dienst-auf-dem-host-am-sichersten)
  - [2. `--device PFAD`](#2---device-pfad)
  - [3. `--gpu`](#3---gpu)

**Auf einen Blick**

- **GUI-Apps und Browser:** `--gui` gibt ein virtuelles Display, `--gui-vnc DIR` einen VNC-Socket zum Zuschauen, `--browser` den eigenen Browser der Sandbox ([GUI-Programme und Browser](#gui-programme-und-browser)).
- **Toolchains:** Build-Werkzeuge (Go, Rust, ein JDK und mehr) werden aus einem signierten Katalog mit `sandbox-ai toolchain add NAME` eingebunden ([Toolchains](#toolchains-bauwerkzeuge-zum-einhängen)).
- **Hardware:** Geräte und GPUs werden nach Regel übergeben, nach Rückfrage; am sichersten ist ein Dienst auf dem Host ([Hardware](#hardware-geräte-und-gpus)).

## GUI-Programme und Browser

| Option | Wirkung |
|---|---|
| `-gu`, `--gui` | Virtuelles X-Display `:99` (Xvfb); `DISPLAY` gesetzt, `/dev/shm` für Chromium vergrößert. |
| `-gs`, `--gui-screen BxHxT` | Bildschirmgröße, Standard `1920x1080x24`. |
| `-gv`, `--gui-vnc VERZ` | Impliziert `--gui`; VNC auf dem Unix-Socket `VERZ/vnc.sock` (Modus `0700`, kein TCP). |
| `-gw`, `--gui-wayland` | Wayland-Socket des Hosts freigeben: Fenster erscheinen auf Ihrem Desktop. |

Xvfb und x11vnc laufen im Supervisor ohne jede Capability; das VNC-Verzeichnis
ist für den Agenten ausgeblendet und muss außerhalb der Workspaces liegen. Das
Display mit einem Client betrachten, der Unix-Sockets kann, z. B.
`vncviewer VERZ/vnc.sock` (TigerVNC), oder
`socat TCP-LISTEN:5901,bind=127.0.0.1 UNIX-CONNECT:VERZ/vnc.sock` plus
beliebigem Viewer auf `127.0.0.1:5901`. `--gui-wayland` gibt dem Agenten
Zugriff auf Ihren Compositor und gibt eine Warnung aus; X11-Durchreichung gibt
es bewusst nicht, weil X11 Tastatureingaben und Bildschirminhalte aller
Host-Fenster offenlegt.

Browser sind nicht im Image; Playwright lädt sie (Netz nötig):

```bash
./sandbox-ai codex --workspace "$HOME/src/app" --gui --egress-all-allow \
  --state-dir "$HOME/.local/state/sandbox-ai/pw" --binary /bin/bash
# darin: uvx --from playwright playwright install chromium
#        uv run --with playwright python mein_browsertest.py   # headless=False funktioniert
```

**Ton** (`--audio virtual`): ein PulseAudio-Server in der Sandbox mit einem
Null-Sink: Was Programme abspielen, lässt sich von seinem Monitor aufnehmen
(Sprachausgabe, Bildschirmvideos mit Ton, `ffmpeg -f pulse -i sandbox.monitor`),
und nichts erreicht Ihre Soundkarte oder Ihre Mikrofone. Er läuft als eigener
Benutzer ohne Capabilities; die Programme des Agenten finden ihn über
`PULSE_SERVER`. Das Image braucht PulseAudio: `sandbox-ai images recipe media
--from claude` legt die Variante `media` an (ffmpeg, PulseAudio, SoX, espeak-ng,
ImageMagick, scrot, Piper), `sandbox-ai build media` baut sie,
`--image-variant media` startet sie. Ohne PulseAudio im Image sagt der Start das
und läuft ohne Ton weiter. Abspielen über Ihre eigenen Lautsprecher gibt es
nicht: Ihr Soundserver gäbe der Sandbox auch Ihre Mikrofone.

### Der eigene Browser der Sandbox (`--browser`)

| Option | Wirkung |
|---|---|
| `-bw`, `--browser [chromium\|firefox\|torbrowser]` | Podman: ein Browser in einem eigenen Container neben dem Agenten, im Pod der Sandbox; Chromium, wenn keine Art genannt ist. `torbrowser`: der [Tor Browser](#tor-browser---browser-torbrowser), nur mit einem Tor-Profil. |
| `-bc`, `--browser-control human\|agent\|both` | Wer ihn steuert: `human` (Standard: Sie, in der App; der Agent erreicht nichts davon), `agent` (der Agent, auf `127.0.0.1:9222` im Pod: Chromiums DevTools-Protokoll, WebDriver BiDi von Firefox und Tor Browser mit dem MCP-Server `sandbox-browser`), `both`. |
| `-bp`, `--browser-profile fresh\|session\|VERZ` | Sein Profil: `fresh` (Standard: bei jedem Start neu, geht mit dem Lauf), `session` (mit der Sitzung behalten, neben ihrem HOME und nie darin) oder ein absoluter Ordner von Ihnen (außerhalb der Workspaces). Ein behaltenes Profil wird nur Ihres (0700) und von einem Lauf zur Zeit benutzt. |
| `-bt`, `--browser-tor-security standard\|safer\|safest` | Die Sicherheitsstufe des Tor Browsers (`--browser torbrowser`): standardmäßig `safer`, bei jedem seiner Starts gesetzt. |

```bash
sandbox-ai build browser                          # einmal: localhost/sandbox-ai-browser
sandbox-ai claude --browser                       # Chromium für Sie; der Knopf Browser der App zeigt ihn
sandbox-ai claude --browser --browser-control agent   # der Browser des Agenten (Playwright connect_over_cdp)
sandbox-ai claude -bw firefox -bp session         # Firefox ESR, seine Anmeldungen mit der Sitzung behalten
```

**Wo er läuft.** Ein eigener Container (`POD-service-browser`) von
`localhost/sandbox-ai-browser`, den `sandbox-ai build browser` aus Debians
eigenen Paketen baut (chromium, firefox-esr, Xvfb, x11vnc, certutil von NSS);
seine Debian-Basis wird einmal geholt und per Digest festgelegt (das Image
trägt das Label `sandbox-ai.base=docker.io/library/debian@sha256:...`). Er
startet wie ein [Service](install.md#eigene-images-services-neben-dem-agenten-basis-von-varianten):
angelegt, initialisiert, als im Benutzer-Namensraum des Pods nachgewiesen und -
mit `--vpn` - hinter dem Notaus des VPN, erst dann gestartet, sobald Firewall
und Proxy des Supervisors stehen. Seine Laufzeit läuft als root des Pods (Ihr
Benutzer auf dem Host, wie die Prozesse des Agenten), damit der Ordner des
Anzeige-Sockets und ein behaltenes Profil Ihnen gehören; ohne neue Rechte, mit
schreibgeschütztem Root und `/tmp` als tmpfs. Chromium und Firefox mit frischem
Profil (der Standard) laufen als eigener Benutzer (uid 953) ohne
Capabilities: ihr Container teilt mit dem Agenten nur das Netz des Pods, darum
können die Freigabefragen ihre Abfragen und Verbindungen nur an diesem Benutzer
erkennen - "asked by the session's browser" -, nie als die des Agenten. Nur
dafür hat seine Laufzeit die Capabilities, zu diesem Benutzer zu wechseln und
den Browser zu beenden (`setuid`, `setgid`, `kill`, und `setpcap`, mit dem die
Prozesse der Anzeige jede Capability abgeben); Anzeige und Browser haben keine.
Ein behaltenes Profil (`session`, ein Ordner von Ihnen) und Tor Browser laufen
als root des Pods ohne Capabilities (Dateien eines anderen Benutzers in Ihrem
Ordner gehörten auf dem Host nicht Ihnen). Ebenso ein Browser, der doch nicht
sein eigener Benutzer werden kann (ein Container eines älteren sandbox-ai, ein
Kernel, der den Wechsel ablehnt): er startet trotzdem, ohne Capabilities, seine
Laufzeit gibt dann ihre eigenen ab, und `sandbox-ai browser status` und die
Ansicht des Browsers in der App sagen, warum. Eine Datei eines Workspaces, die nur
Sie lesen dürfen (Modus 0600), öffnet sich in einem Browser mit eigenem
Benutzer nicht. Chromiums eigene Sandbox läuft nicht (die Grenze ist der
Container; Chromium zeigt einen Hinweis zu `--no-sandbox`); Firefox und Tor Browser behalten
ihre seccomp-Sandbox ohne eigenen User-Namespace (`MOZ_ASSUME_USER_NS=0`: im Container
stürzte damit jeder Tab ab). Bubblewrap hat keinen Pod: `--browser` wird dort
abgelehnt.

**Ein Browser, der endet, wird gesagt.** Seine Laufzeit startet ihn neu, wenn er
endet (ein geschlossenes Fenster, ein Absturz), und sagt, wie er endete (`signal
SIGSEGV`, `exit status 1`); nach 20 Enden in 10 Minuten wird er nicht mehr
gestartet, und das wird gesagt. Ein x11vnc, der endete, wird allein neu
gestartet (der Browser behält seine Seiten); endete sein X-Server, wird der
Browser mit ihm neu gestartet und das ebenso gesagt - auch für einen Browser
auf einem anderen Host (sein `sandbox-ai list --json` nennt es). Ein Container, der endete (seine Laufzeit
beendet, etwa vom Out-of-Memory-Killer an der 2-GiB-Grenze des Browsers, oder
der Container gestoppt oder entfernt), wird auch gesagt, mit seinem
Exit-Status. `sandbox-ai browser status NAME` und die Ansicht des Browsers in
der App zeigen all das (die App: „Sein Browser läuft nicht: …“ und *Neu
starten* statt neu zu verbinden); `sandbox-ai browser start NAME` startet ihn
neu. Ein Browser-Tab schließt sich nur von selbst, wenn seine Sitzung endete
(vorher im Tab gesagt), nie während seine Sitzung läuft - auch für eine
Sitzung auf einem anderen Host und für eine, die ohne ihren Supervisor
weiterläuft (verwaist). Auf einem macOS-Host startet die Ansicht ihr Relais,
das endete, neu (über `sandbox-ai browser status`).

**Wo die Logs des Browsers sind.** RUNS ist `$XDG_RUNTIME_DIR/sandbox-ai/runs`
(Linux, z. B. `/run/user/1000/sandbox-ai/runs`), sonst
`$XDG_STATE_HOME/sandbox-ai/runs` (`~/.local/state/sandbox-ai/runs`, auch auf
macOS); RUN ist die Kennung des Laufs (`sandbox-ai browser status NAME
--json`: `run`, `container`).

- `sandbox-ai browser status NAME` (`--json`: `display`, `container` mit
  Exit-Code und `oom_killed`) - wie er endete, und wie es weitergeht.
- `podman logs RUN-POD-service-browser` (der `container` des Status) - die
  eigene Ausgabe des Browsers, solange der Lauf dauert; `podman inspect` sagt
  seinen Exit-Code und `OOMKilled`.
- `~/.local/state/sandbox-ai/logs/PROJEKT-HASH/service-browser-RUN.log` - diese
  Ausgabe, aufbewahrt, sobald der Browser gestoppt wurde oder der Lauf endete
  (`sandbox-ai logs NAME` zeigt den Ordner).
- `RUNS/RUN.browser-vnc/display.json` - was die Laufzeit zu ihrem Display sagt:
  `ended` (wie er zuletzt endete, wie oft), `gone` (warum er nicht neu gestartet
  wird), `refused`, `root`, seine Größe.
- Nur macOS: `RUNS/RUN.browser-view/relay.log` - das Relais zwischen der App und
  dem Container des Browsers (`podman exec` in podman machine) und was es nicht
  tun konnte.
- `sandbox-ai logs NAME --supervisor` (das `supervisor.log` der Sitzung, in
  `~/.local/state/sandbox-ai/sessions/NAME/`) und `sandbox-ai logs --launcher`
  (`~/.local/state/sandbox-ai/launcher.log`: jedes `browser start`/`stop`).
- Die App: `~/.local/state/sandbox-ai/app.log` (die `[browser]`-Zeilen:
  geöffnet, verbunden, verloren, beendet, geschlossen und warum).

**Nichts Eigenes im Netz.** Jeder eigene Ruf des Browsers nach Hause wäre eine
Freigabefrage (und hinter Tor eine Verbindung zwischen Ihren Besuchen), darum
sind sie aus: Chromiums Schalter (kein Hintergrund-Netzwerk, keine
Komponenten-Updates, Pings, Netzwerkzeit) und seine Richtlinien (kein Sync und
keine Anmeldung, Metriken, Safe Browsing, Variationen, Netzwerkzeit,
Passwort-Leak-Prüfung, DNS über HTTPS, QUIC, und keine Erweiterung darf
installiert werden) - die Richtlinien werden bei jedem Start aus dem Ordner der
Sitzung eingebunden, ein Image von vor einer neuen Richtlinie hat sie also auch;
Firefox' `user.js` (kein DNS über HTTPS, HTTP/3, Vorausladen,
Safe-Browsing-Listen, Telemetrie, Studien, Push-Dienst, keine Installation und
kein Update von Erweiterungen, keine Warnungen zu Datenlecks) und seine
Richtlinien. Der Browser der Sitzung hat keine Erweiterungen.

**Ein Browser auf einem anderen Host.** Die App zeigt den Browser eines Starts auf einem [Host](hosts.md) wie einen lokalen (*Browser*, *Browser ▸* im Menü eines Terminal-Tabs): Der Socket der Anzeige liegt auf jenem Host, darum leitet die App ihn mit `ssh -N -L` (die eigenen SSH-Einstellungen des Hosts, eine eigene Verbindung, `ExitOnForwardFailure`) auf einen Socket in einem privaten Ordner von Ihnen weiter (0700, unter `$XDG_RUNTIME_DIR/sandbox-ai/fwd`, ein Pfad, kurz genug für macOS). Sie endet mit dem Tab oder Fenster des Browsers und mit der App; eine abgebrochene Weiterleitung steht im Tab, und *Neu verbinden* baut sie neu auf. Der Host braucht ein sandbox-ai, das die Anzeige seines Browsers nennt (*sandbox-ai aktualisieren*); die Weboberfläche zeigt keine Anzeige eines Browsers.

**Die Steuerung durch den Agenten.** Mit `agent` oder `both` lauschen
Chromiums DevTools auf `127.0.0.1:9222` des Pods, und der Agent erfährt es
(`SANDBOX_AI_BROWSER_CDP=http://127.0.0.1:9222`; der sandbox-ai-Skill erklärt
es): Playwrights `chromium.connect_over_cdp("http://127.0.0.1:9222")` oder ein
Playwright-MCP-Server, gestartet mit `--cdp-endpoint http://127.0.0.1:9222`.
Was im Pod läuft, erreicht diesen Port (auch Ihre Services); darum wird er als
Host-Port (`--allow-host-port 9222`) oder als Port eines Service daneben abgelehnt. Mit `both` kann
der Agent nutzen, wo Sie sich dort anmelden. Mit `human` gibt es gar keinen
Steuerungs-Port.

**Firefox und Tor Browser, vom Agenten gesteuert.** Sie sprechen kein
DevTools-Protokoll (Firefox hat es mit Version 129 entfernt), aber WebDriver
BiDi, das W3C-Protokoll, über ihren eigenen Remote Agent: Mit `agent` oder
`both` wird der Browser mit `--remote-debugging-port 9222` gestartet, und BiDi
antwortet unter `ws://127.0.0.1:9222/session` - daneben wird nichts installiert
(kein geckodriver, kein Selenium). Der Harness des Agenten bekommt den
MCP-Server **`sandbox-browser`** (`browser_mcp.py`, in den Sitzungsordner des
Laufs gelegt und vom Harness als stdio-Server gestartet): die Werkzeuge, die
der Playwright-MCP-Server für Chromium bietet - `browser_navigate`,
`browser_snapshot` (die Seite als Gliederung, deren Elemente Refs tragen),
`browser_click`, `browser_type`, `browser_select_option`, `browser_press_key`,
`browser_take_screenshot`, `browser_evaluate`, `browser_tabs`,
`browser_wait_for`, `browser_console_messages`, `browser_handle_dialog`. Der
Agent erfährt `SANDBOX_AI_BROWSER_BIDI` und `SANDBOX_AI_BROWSER_MCP`; aus einer
Shell (oder für einen während des Laufs hinzugefügten Browser, dessen Server
sein Harness noch nicht kennt) macht `python3 /sandbox/session/browser_mcp.py
--call WERKZEUG '{...}'` einen Aufruf. Was wie bei Chromium gilt: Der Agent
erreicht diesen Port und sonst nichts vom Browser - nicht seine Anzeige, nicht
seinen VNC-Socket. Und der Remote Agent gibt ohne
`--remote-allow-system-access`, das nie übergeben wird, keinen privilegierten
Zugriff: Der Agent steuert Seiten, nie den eigenen Code, die Dateien oder den
Container des Browsers (geprüft mit Tor Browser 16.0.1: "System access is
required"). Eine Seite kann den Port nicht öffnen (ein Origin oder ein fremder
Host wird abgelehnt). Firefox hält eine BiDi-Sitzung zur Zeit: Der Server
beendet seine, wenn er endet. Solange der Agent ihn steuert, ist
`navigator.webdriver` in seinen Seiten wahr - Websites können es erkennen.

**Modi und Plattformen.** `paranoid` lehnt `--browser` ab (wie `--gui`); `high`
lehnt einen eigenen Ordner als Profil eines Browsers ab, den der Agent steuert.
Die Richtlinie des Administrators kann `--browser` oder einen seiner Werte
verbieten. Unter macOS (podman machine) liegt der Socket in der VM der
Maschine, mit der sich macOS über einen geteilten Ordner nicht verbinden kann:
Ein Hilfsprozess des Starts reicht die Ansicht aus der VM heraus (`podman exec`
in den Container des Browsers, einer je Betrachter) und endet mit dem Start -
die App, die Weboberfläche und ein eigener Viewer verbinden sich wie unter
Linux.
Tor Browser läuft unter macOS gar nicht: Kein Tor-Start öffnet dort seinen
SocksPort.

**Im Lauf.** Ein Start ohne `--browser` bekommt ihn auch später, denselben
Container in seinem Pod - dieselben Prüfungen, dasselbe Image, Netz,
Zertifikat, derselbe Bildschirm-Socket, dieselben Grenzen und Labels; er geht
mit dem Lauf:

```bash
sandbox-ai browser start NAME                     # seine eigene Art, sonst gefragt, welcher startet; die App zeigt ihn
sandbox-ai browser start NAME --control agent     # der des Agenten (auf 127.0.0.1:9222: DevTools oder WebDriver BiDi)
sandbox-ai browser start NAME firefox --profile session --keep   # auch für seine späteren Starts
sandbox-ai browser status NAME                    # was er hat; browser stop NAME beendet ihn
sandbox-ai browser size NAME 1920x1080            # seine Anzeige selbst in dieser Größe (nicht nur skaliert)
sandbox-ai browser start NAME --size 1600x1000    # dasselbe, sobald er läuft (Standard: 1280x800)
sandbox-ai browser open NAME ./bericht.html       # eine Datei seines Arbeitsordners (oder eine http(s)-Adresse) in seinem Browser
```

Ohne ART nimmt er den Browser, den die Sitzung vorgibt - ihre eigenen
`--browser`-Optionen (der Baustein Browser des Boards hat sie vielleicht nach
dem Beginn des Laufs hinzugefügt), sonst die Art, die beim letzten `browser
start` gewählt wurde (bei der Sitzung gespeichert). Ist keine gesetzt, fragt er,
**welcher Browser jetzt startet**: im Terminal eine nummerierte Auswahl, jede Art
mit der Zeile, die sie unterscheidet (wer ihn steuern kann, was Websites sehen);
ohne Terminal, mit `--yes` oder `--json` nimmt er Chromium und sagt es. App und
Web fragen dasselbe in einem Dialog (`--dry-run`: die Prüfungen und der Plan;
`--json` für Programme). Der Agent
wurde ohne ihn gestartet: Seine Umgebung nennt den Browser nicht; mit `agent`
oder `both` wird sein Intro (`/sandbox/session/INTRO.md`) mit der
DevTools-Adresse neu geschrieben - sagen Sie ihm, dass er nachsehen soll. Er
steht in der Geschichte des Starts, in Aktivität und Bericht des Laufs und in
der Liste von `sandbox-ai keep` (die Frage beim Stoppen bietet `--browser` für
die Projektdatei an); `--keep` schreibt ihn sofort in die Optionen des Starts.
Eine Ablehnung sagt, warum und was hilft: angehalten (erst fortsetzen),
Bubblewrap oder ein Lauf eines älteren sandbox-ai (der Neustart, der ihn gibt),
das Image fehlt (`sandbox-ai build browser`, im Terminal und in der App
angeboten), der DevTools-Port ist in der Sandbox schon belegt (ein Programm des
Agenten lauscht dort).

**Eine Datei darin öffnen.** Der Browser hat die Arbeitsordner des Starts
**nur lesbar** unter den Pfaden eingehängt, die der Agent sieht (`/work`,
`/workspaces/NAME`) - dieselben Dateien im selben Netz hinter derselben Firewall,
es kommt also nichts Neues hinein (nicht mit `--hide`, das Dateien vor dem Agenten
verbirgt, die der Browser sähe: dann bekommt er keinen Arbeitsordner, auch wenn
die `--hide`-Liste des Laufs nicht leer ist; ein nach dem Browserstart mit
`workspace add` hinzugefügter Ordner ist erst nach Stoppen und Neustart des
Browsers darin). **`workspace remove` erreicht den Browser:** ein Mount lässt
sich einem laufenden Container nicht wegnehmen (und ein vom Agenten gesteuertes
Chromium könnte den entfernten Ordner weiter lesen); ein Browser, der den Ordner
eingehängt hat, wird deshalb ohne ihn neu gemacht - `browser stop` und `browser
start` mit seinen bisherigen Einstellungen -, und eine Zeile sagt, dass er neu
gestartet wurde und seine Tabs zu sind; lässt er sich nicht neu starten (der Lauf
kann keinen aufnehmen, das Image fehlt), bleibt er gestoppt und die Zeile sagt
warum. `sandbox-ai browser open NAME PFAD` (auch
`--dry-run`, `--json`) öffnet dort eine Datei oder einen Ordner: PFAD ist ein Pfad
auf diesem Rechner, der Pfad des Agenten (`/work/a.html`) oder eine
`file:///`-URL davon; eine http(s)-Adresse geht ebenfalls. Alles außerhalb der
Arbeitsordner wird abgelehnt (`..`, ein Link nach draußen, Steuerzeichen,
`file:///etc/passwd`), zuerst vom Starter und noch einmal von der Laufzeit des
Browsers, die Links im Container auflöst. Die `file:///`-Form wird auf diesem
Rechner genauso geprüft wie ein Pfad (ein Link nach draußen, eine Datei, die es
nicht gibt). Chromium öffnet einen neuen Tab;
Firefox und Tor Browser werden damit neu gestartet (ihre offenen Tabs gehen zu).
Eine Seite im Arbeitsordner führt Skripte im Browser der Sandbox aus, nie im
eigenen; bei Tor Browser kommt, was eine Seite nachlädt, durch Tor. Ein Browser
eines älteren sandbox-ai hat keinen Arbeitsordner - ebenso einer, dessen Eintrag
den Ordner seiner Mounts auf diesem Rechner nicht nennt, oder dessen Mount an
einem Pfad ein anderer Ordner ist als der, den der Lauf dort jetzt hat (entfernt,
neu hinzugefügt): die Ablehnung nennt
`sandbox-ai browser stop NAME`, dann `browser start NAME`. Die Dateien-Seite der
App hat es im Menü einer Datei: **Im Browser der Sitzung öffnen** (und **Im
System-Browser öffnen**: Ihr eigener Standardbrowser außerhalb der Sandbox, mit
Ihrem Profil - für eine Datei dieses Rechners; die Statuszeile warnt bei HTML).
Übergeben wird nur, was ein Browser darstellt - eine Seite (HTML, XHTML, SVG), ein
Bild, ein PDF, Text (JSON, XML, CSS, JS, einfacher Text), Ton und Video, die ein
Browser abspielt - und nur eine reguläre Datei ohne Ausführungs- oder
Set-ID-Bit: alles andere würde das System ausführen oder installieren (`.command`
und `.terminal` öffnen sich im Terminal, `.jar`, `.pkg`, `.dmg`); dafür ist der
Eintrag deaktiviert und sein Tooltip sagt warum.

**Wo 127.0.0.1 ist.** Der Browser teilt den Netz-Namensraum des Pods: 127.0.0.1
ist in ihm das eigene Loopback der Sandbox - was der Agent, Cairn (sein Board
unter 127.0.0.1:8000) oder ein Dienst dort anbietet -, nie das Ihres Rechners;
nur die mit `--allow-host-port` freigegebenen Ports erreichen den Ihres Rechners,
und die Hinweise des Starts und die Ansicht der App nennen sie. Mit `--cairn`
öffnet er sich auf Cairns Board; die Hinweise sagen es („127.0.0.1:8000 ist
diese Sandbox, nicht Ihr Rechner“).

**Größer, maximiert, immer mit Rahmen.** In der App sitzt die Ansicht des
Browsers in einem farbigen Rahmen der App (die Akzentfarbe des Themes),
dessen Titelleiste sagt, was das ist - „KI-Sandbox NAME: ihr Browser
(Chromium)“, hinter Tor ein Abzeichen und eine zweite Linie in Tors Lila,
und ein Symbol dafür, wer ihn steuert (nur Sie, Sie und der Agent, nur der
Agent: die Worte beim Darüberfahren; auch die Verbindung zur Anzeige ist ein
Symbol, eine Textzeile nur beim Verbinden oder wenn etwas nicht stimmt) - in
jeder Größe. Den Rahmen zeichnet die App außerhalb der
Fläche, in die die Anzeige gemalt wird: Eine Seite kann nicht darüber
zeichnen. Maximieren (oder Umschalt+F11, das der Browser nie bekommt; F11
allein bleibt der Seite) füllt das Fenster der App mit ihm - im Operator
dessen Fenster, die anderen Bereiche kommen mit Wiederherstellen zurück,
das gespeicherte Layout bleibt unberührt; ein Browser in einem eigenen
Fenster wird maximiert oder Vollbild. Anzeigegröße macht die Anzeige selbst
größer, nicht nur skaliert: Anzeige an die Ansicht anpassen, eine gängige Größe
(1024×768 bis 2560×1440) oder getippt mit Andere Größe…, je Sitzung gespeichert
(`sandbox-ai browser size NAME BREITExHÖHE` im Terminal, `browser start NAME
--size BREITExHÖHE` beim Start). Neu verbinden verbindet von der ersten
Verbindung an neu mit der Anzeige und sagt, dass es das tut und wie es ausging.
Der Rechtsklick auf einen Terminal-Tab (und auf den Tab des Browsers, seine
Zeile unter dem, was eine Sitzung betreibt, auf der Sitzungsseite und der
Baustein Browser des Boards) hat Browser: Öffnen, Neu verbinden, Anderer
Browser… (der eine Dialog: Chromium, Firefox ESR oder Tor Browser und wer ihn
steuert; ein laufender Browser wird ersetzt) und Seinen Browser stoppen. Sein Xvfb startet in der größten Größe,
2560×1600 - Xvfbs RandR ändert die Größe nur innerhalb der Startgröße - und
wird sofort auf 1280×800 gesetzt; Bildschirm und Browserfenster folgen dann
der gewünschten Größe, und x11vnc sagt es dem Betrachter. Die größte kostet
von Anfang an Speicher: 16 MiB für Xvfbs Bildschirm (4 MiB bei 1280×800),
eine Kopie der gezeigten Größe in x11vnc und die eigenen Puffer des Browsers
für ein Fenster dieser Größe; die Grenzen des Containers bleiben. Die Größe
wird über den Anzeigeordner des Laufs angefordert, den nur Sie und der
Container des Browsers erreichen - nie der Agent; Größen außerhalb von
640×480 bis 2560×1600 werden abgelehnt. Ein Browser, den ein älteres
sandbox-ai gestartet hat, behält seine Größe (weich skaliert; stoppen und neu
starten). Die Weboberfläche startet den Browser nur: Sie hat keine Ansicht
von ihm.
#### Tor Browser (`--browser torbrowser`)

```bash
sandbox-ai build tor && sandbox-ai build torbrowser   # einmal (beim Bauen archive.torproject.org)
sandbox-ai vpn add anon --tor                         # ein Tor-Profil (kein --socks nötig)
sandbox-ai claude --vpn anon --browser torbrowser     # der Tor Browser neben dem Agenten, für Sie
sandbox-ai claude --vpn anon -bw torbrowser -bt safest   # seine Sicherheitsstufe: gar kein JavaScript
```

**Was er ist.** Der eigene Tor Browser des Tor Project für Linux (x86_64 und
aarch64: das Tor Project baut beide; eine andere Architektur wird beim Bauen
abgelehnt), in der Version, die `sandbox/torbrowser_fetch.py` mit ihrem
Release-Datum und ihrer SHA-256 je Architektur festlegt. `sandbox-ai build
torbrowser` lädt ihn von archive.torproject.org (dist.torproject.org als
zweites) und installiert ihn nur, wenn seine SHA-256 die festgelegte ist
**und** seine Signatur mit gpgv gegen den Signaturschlüssel der Tor Browser
Developers stimmt, der daneben liegt (`sandbox/torbrowser-signing-key.asc`,
Hauptschlüssel `EF6E 286D DA85 EA2A 4BA7 DE68 4E2C 6E87 9329 8290`, per
Fingerabdruck und Datei-Hash festgelegt). Sein eigenes tor und die Pluggable
Transports werden aus dem Image entfernt; Updater, Telemetrie und
Erweiterungs-Updates sind aus (seine Richtlinien). Im Image eines Agenten ist
er nie.

**Nur mit Tor.** Er läuft nur mit einem Tor-Profil als `--vpn`; sonst wird der
Start mit dem Grund abgelehnt: Ohne Tor würde er entweder scheitern oder ein
eigenes tor durch die Firewall starten, und ein eigenes tor ist nie erlaubt. Er
startet keines (`TOR_PROVIDER=none`, `TOR_SKIP_LAUNCH=1`, sein Launcher aus)
und nutzt einen SocksPort des Tor-Containers, `127.0.0.1:9150` (mit den Flags
des Tor Browsers: Circuits je Website getrennt). Sein Container läuft mit einer
eigenen Gruppe (951): Die Firewall des Agenten lässt nur diese Gruppe an den
Port und sonst nichts dieser Gruppe hinaus - der Agent erreicht den Port des
Tor Browsers nicht, und der Tor Browser erreicht nichts außer Tor, nicht das
Loopback des Pods, keine Namensabfrage.

**Im Lauf.** Jeder Tor-Start, in dem der Tor Browser laufen kann, hat diesen
SocksPort bereit - nicht in den Modi `high` und `paranoid`, nicht unter einer
Richtlinie, die `--browser` verbietet, nicht auf macOS oder mit `--podman-url` -,
genauso geschützt:
Solange kein Tor Browser läuft, hat nichts im Pod die Gruppe 951 (Agent und
Proxy können sie nicht annehmen, ein `--service` mit ihr wird abgelehnt),
also erreicht nichts den Port, und nur tor darf dort antworten. Daher startet
`sandbox-ai browser start NAME torbrowser` - die Schaltfläche Browser der App,
der Operator, der Baustein Browser des Boards - ihn in einer laufenden
Tor-Sitzung ohne Neustart (vorher gefragt, welcher Browser startet, dort der
Tor Browser zuerst); ein Tor-Lauf eines älteren sandbox-ai (oder einer ohne
den Port gestartete) bietet den Neustart an, ein Lauf ohne Tor wird abgelehnt,
mit Ihren Tor-Profilen (oder `sandbox-ai vpn add NAME --tor`).
`--allow-host-port 9150` wird in jedem Tor-Start mit dem Port abgelehnt.

**Nicht untersucht.** Seine Verbindungen gehen direkt zu Tors SocksPort, am
Verbindungs-Proxy vorbei, mit Absicht: Eine TLS-Prüfung würde seinen
TLS-Fingerabdruck ändern und zerstören, was Tor-Browser-Nutzer gleich aussehen
lässt. Was durch ihn geht, wird also **nicht untersucht** und nicht einzeln
protokolliert (das Verbindungsprotokoll sagt es einmal: `"event":
"tor-browser"`, "Tor Browser, not inspected"), die **Datenschutzprüfung von
Uploads sieht es nicht**, und Rückfragen und Canaries gelten nicht - es ist
Ihr Browser, nicht der des Agenten. Der Start, der Probelauf und der
Browser-Tab der App sagen das. Der Notaus gilt trotzdem: `sandbox-ai net cut`
(jeder Modus außer `local`) hält ihn an, auch offene Verbindungen. Keine CA des
Laufs kommt in ihn.

**Ihrer, oder der des Agenten, wenn Sie es so wählen.** `--browser-control
agent` oder `both` lässt den Agenten ihn über sein WebDriver BiDi steuern, wie
Firefox oben - Ihre Wahl, nie abgelehnt, und vor dem Start gesagt: Was der
Agent über ihn sendet, wird ebenfalls nicht untersucht (es geht am
Verbindungs-Proxy, an der Datenschutzprüfung, an Rückfragen und Canaries
vorbei, wie Ihr eigenes Surfen dort); der Agent kann seine Einstellungen ändern
(seine Einstellungsseite, auch die Sicherheitsstufe - jeder Start setzt die
Stufe wieder); und Websites können einen gesteuerten Tor Browser erkennen
(`navigator.webdriver`), was schwächt, was Tor-Browser-Nutzer gleich aussehen
lässt. Lassen Sie die Sicherheitsstufe auf `safer` oder `safest`. Die Gruppe
seines Containers antwortet dem Agenten auf diesem Port und sonst nichts (nur
Antworten, vom Loopback zum Loopback). Sein Profil ist standardmäßig frisch;
`session` oder ein Ordner behält eines, und der Start warnt, dass Websites die
Läufe dann verknüpfen können. *Neue Identität* in seinem Tab der App startet
ihn neu auf neuen Circuits für jede Website, ein frisches Profil wird vorher
geleert. `--browser-tor-security` setzt seine Sicherheitsstufe bei jedem seiner
Starts (`safer` standardmäßig: kein JIT für JavaScript, JavaScript nur auf
HTTPS-Seiten; `safest`: gar keines; `standard`: der eigene Standard des Tor
Browsers). Der Modus `high` lehnt ihn ab (wie `--no-inspect`), `paranoid` jeden
Browser; eine Seite aus dem Loopback des Pods (Cairns Brett) ist nichts für
ihn, deshalb wird `--cairn` mit ihm abgelehnt. Das Preset `tor-browser` ist das
Preset `tor` mit dem Tor Browser.

## Toolchains: Bauwerkzeuge zum Einhängen

Die Agenten-Images sind klein: kein Go, kein Rust, kein JDK. Eine **Toolchain** ist ein Compiler oder Interpreter
mit seinem Paketmanager, liegt in einem Lager auf dem Host und wird **nur lesbar** unter `/opt/toolchains/NAME` in
eine Sandbox eingehängt, ihre Befehle im PATH des Agenten. Der Agent baut in seiner eigenen Shell, unter den Regeln
der Sandbox; nichts von einer Toolchain läuft auf dem Host. Jeder Agent, Podman und Bubblewrap.

```bash
sandbox-ai toolchain catalog                 # was der signierte Katalog für diese Maschine anbietet
sandbox-ai toolchain add go                  # herunterladen, prüfen, ins Lager entpacken
sandbox-ai claude --toolchain go             # beim Start (mehrfach: --toolchain jdk --toolchain node)
sandbox-ai toolchain attach go               # in die laufende Sandbox (LAUF kann genannt werden: attach LAUF go)
sandbox-ai toolchain detach go               # und wieder heraus
sandbox-ai toolchain list                    # das Lager; list --run [LAUF]: die Toolchains einer laufenden Sandbox
sandbox-ai toolchain show go                 # Befehle, Variablen, Registrys, was sie braucht, ihre Quellen
sandbox-ai toolchain remove go               # aus dem Lager
sandbox-ai toolchain update                  # die neueste Version jeder installierten Linie (vorher gefragt)
```

In einer Projektdatei ist es eine der `"options"`: `["--toolchain", "go"]`.

**Versionen.** Der Katalog hat neben der neuesten ältere Versionen mehrerer Toolchains (JDK 17 und 11, Node.js 24
und 22, Python 3.13, 3.12 und 3.11, Go 1.26, Rust 1.98 und 1.97: die Linien, die ihre Projekte noch pflegen), und das
Lager hält Versionen nebeneinander. `NAME` ist die neueste - des Katalogs bei `toolchain add`, des Lagers bei einem
Start oder Attach -; `NAME@VERSION` ist diese Version oder die neueste, deren Version bis zu einem `.`, `+`, `-` oder
`_` so beginnt: eine Hauptversion oder eine Linie.

```bash
sandbox-ai toolchain catalog                 # Spalte NAME: jdk (21.0.13+9), jdk@17 (17.0.21+9), jdk@11 ...
sandbox-ai toolchain add jdk@17              # die neueste 17.x des Katalogs, neben jdk 21 im Lager
sandbox-ai claude --toolchain jdk@17         # diese; --toolchain jdk ist die neueste im Lager
sandbox-ai claude --toolchain python@3.12 --toolchain node@22
```

Jede Version wird unter `/opt/toolchains/NAME` eingehängt, eine Sandbox hat also eine Version einer Toolchain: zwei
eines Namens bei einem Start (`--toolchain jdk --toolchain jdk@17`) werden mit dem Grund abgelehnt, und `attach`
einer anderen Version als der eingehängten sagt, diese zuerst zu lösen. Eine Toolchain, die eine andere braucht, ist
deren neueste, außer der Start nennt eine Version von ihr (`--toolchain rust@1.98` bringt das neueste `cc`).
`toolchain list` und `catalog` zeigen jede Version mit dem, was für sie anzugeben ist (`jdk@17`); `remove jdk@17`
nimmt diese Versionen heraus, `remove jdk` alle. Ein Lager eines älteren sandbox-ai (eine Version je Name) wird
gelesen, wie es ist.

**Updates einer Linie.** `sandbox-ai toolchain update [NAME[@LINIE]...]` liest den Katalog (seine Signatur wie bei
`add` geprüft) und gibt jeder installierten Linie ihre neueste Version: `jdk` 17.0.20 -> 17.0.21, nie 17 -> 21 (eine
andere Linie ist eine Wahl: `toolchain add jdk@21`). Eine Linie ist, was die Versionen eines Namens im Katalog
unterscheidet (JDK 21/17/11: die Hauptversion; Python 3.14/3.13: zwei Zahlen; ein Name mit einer Version: alles außer
seinem Patch-Stand). Die neue Version kommt neben die alte, und neue Starts nehmen sie (`jdk@17` ist die neueste 17);
die alte wird entfernt, sobald keine laufende Sandbox sie eingehängt hat (jetzt, oder bei einem späteren Update oder
`sandbox-ai outdated --check`; `--keep` behält sie). Dieselbe Version neu gebaut im Katalog (ein anderer SHA-256: ein
Rezept änderte sich) wird an ihrer Stelle genommen, sobald keine Sandbox sie eingehängt hat. `--check` sagt es nur,
`--yes` für Skripte, `--unsigned` für eine unsigniert hinzugefügte (nie in high und paranoid), `--json`; die Lizenz
von android-sdk gilt als angenommen, wenn sie es für die Version war, die ersetzt wird. Was das von selbst tut: [was
läuft](install.md#was-läuft-mcp-server-toolchains-images-sandbox-ai-outdated).

Die Sprach-Presets bringen ihre mit (`--preset python`, `node`, `rust`, `go`, `jvm`, `dotnet`, `c-cpp`, `zig`,
`qt-python`, `qt-cpp`;
`development` bringt python und node, `data-ml` python). Nennt ein Start eine Toolchain, die im Lager fehlt,
bietet er an, sie aus dem signierten Katalog hinzuzufügen: im Terminal fragt er, `--fix` fügt sie hinzu,
`--fix-plan` führt sie auf, die App fragt in ihrem Fenster.

**Qt für Python.** `pyside6` ist PySide6 mit Qt selbst - die eigenen Wheels der Qt Company von PyPI: alle Module der
Open-Source-Ausgabe (Core, Gui, Widgets, Qml, Quick und Quick Controls, Network, Sql mit SQLite, Svg, WebSockets,
Charts, Graphs, 3D, Quick 3D, Multimedia, WebEngine, Pdf ...), die Plattformen offscreen, xcb und wayland und die
Werkzeuge `pyside6-uic`, `pyside6-rcc`, `pyside6-designer`, `pyside6-linguist`, `pyside6-assistant`,
`pyside6-lupdate`, `pyside6-lrelease`, `pyside6-qmllint`, `pyside6-qmlformat`, `pyside6-qmlls`. `pyside6` ist Qt
6.12, `pyside6@6.11` die Langzeit-Linie. Sie bringt die Toolchain `python` mit.

```bash
sandbox-ai toolchain add pyside6             # etwa 175 MB Download, 660 MB im Lager (und python)
sandbox-ai claude --toolchain pyside6        # python3 -c "from PySide6 import QtWidgets, QtQuick" geht
sandbox-ai claude --preset qt-python         # dasselbe als Preset; seine Registries zu, bis man sie öffnet
sandbox-ai claude --toolchain pyside6 --gui  # ein echtes Fenster auf dem Bildschirm der Sandbox (Designer, das eigene Programm)
```

**Qt für C++.** `qt` ist das Qt-SDK - die Open-Source-Builds von download.qt.io, die der Qt-Installer installiert:
Header, Bibliotheken, CMake-Pakete, mkspecs, Plugins, QML-Module und die Werkzeuge `qmake`, `qt-cmake`, `moc`, `uic`,
`rcc`, `lupdate`, `lrelease`, `designer`, `linguist`, `assistant`, `qmllint`, `qmlformat`, `qmlls`, alle Module wie
in `pyside6`. `qt` ist Qt 6.12, `qt@6.11` die Langzeit-Linie; sie bringt `pyside6` mit (und damit `python`):
`--toolchain qt` ist Qt für C++ und für Python.

```bash
sandbox-ai images recipe gcc --from claude && sandbox-ai build gcc   # einmal: GCC, make, CMake, Ninja
sandbox-ai claude --preset qt-cpp                                    # --toolchain qt, --image-variant gcc
sandbox-ai claude --toolchain qt --image-variant gcc --gui           # von Hand, mit Bildschirm
```

**Sicherheitswerkzeuge.** `security` ist eine Befehlszeilen-Toolchain für autorisierte Tests, mit genau diesen
Werkzeugen: **ffuf** (Web-Fuzzer), **WhatWeb** (Web-Fingerprinting), **gowitness** und **aquatone** (Screenshots von
Seiten) und **sqlmap** (SQL-Injection). WhatWeb läuft auf einem portablen Ruby, das in der Toolchain steckt, mit
mitgelieferten Gems; die beiden Screenshot-Werkzeuge nutzen Chrome for Testings `chrome-headless-shell`, das die
Toolchain mit `--no-sandbox` startet (Chromes eigene Sandbox braucht User-Namespaces, die ein Prozess in der rootless
Sandbox von sandbox-ai nicht bekommt: der ganze Browser läuft bereits in dieser Sandbox, mit ihrer Firewall und ihrem
Dateibereich); sqlmap läuft auf dem `python3` des Images und schreibt unter `~/.local/share/sqlmap`. Kein Werkzeug
aktualisiert sich selbst oder meldet sich nach Hause, nichts wird zur Laufzeit geholt, und die Toolchain öffnet keinen
Host: die Werkzeuge erreichen, was die Freigabeliste des Laufs öffnet (`--allow-host`), sonst nichts. aquatone wird
seit 2019 nicht mehr gepflegt (seine letzte Version). x86_64 und aarch64; etwa 140 MB zum Herunterladen, 520 MB im
Speicher. Sie braucht glibc 2.25 und die Laufzeitbibliotheken von Chromium, die jedes Agenten-Image hat.

```bash
sandbox-ai toolchain add security
sandbox-ai claude --toolchain security --allow-host target.example   # ffuf, whatweb, gowitness, aquatone, sqlmap im PATH
```

**Woher sie kommen.** `toolchains.json` von
[sandbox-ai-mcp](https://github.com/c0decave/sandbox-ai-mcp), signiert mit demselben Schlüssel wie dessen
MCP-Katalog (`sandbox/mcp-signers`; siehe [Server aus einem MCP-Katalog](mcp.md#server-aus-einem-mcp-katalog)). Jeden
Eintrag baut die CI dieses Repositorys aus dem Release des Herstellers, festgelegt mit URL und SHA-256 (und dessen
Signatur, wo eine veröffentlicht ist; jedes Release mindestens 14 Tage alt); bevor der Katalog signiert wurde, ist
damit über sandbox-ais eigenen Mount unter Podman und unter Bubblewrap ein Hello World übersetzt und ausgeführt
worden. `toolchain add` nimmt einen Eintrag nur aus einem Katalog, dessen Signatur stimmt, prüft das Archiv gegen
die SHA-256 des Eintrags, bevor etwas entpackt wird, und entpackt es, ohne ihm zu trauen (kein Pfad aus dem Baum
hinaus, kein Gerät, kein Set-User-ID-Bit), nach `~/.local/share/sandbox-ai/toolchains/`, nur lesbar.
`--catalog DATEI_ODER_URL` liest einen anderen Katalog; `--unsigned` nimmt einen Eintrag aus einem Katalog, den
niemand signiert hat (dem eigenen) - nie aus einem mit falscher Signatur -, und jeder Start mit einer solchen
Toolchain sagt das.

**Eine Toolchain, die auf Ihrem Rechner gebaut wird: das Android SDK.** `android-sdk` steht im Katalog als
signiertes **Rezept**, nicht als Archiv. Das Android SDK wird unter dem Android Software Development Kit License
Agreement veröffentlicht (https://developer.android.com/studio/terms), dessen Abschnitt 3.4 das Kopieren und
Weitergeben des SDK und jedes Teils davon verbietet: niemand außer Google darf es Ihnen geben, also liefern
sandbox-ai und sein Katalog nichts davon aus. Signiert ist die Liste von Googles eigenen Dateien, jede mit Größe und
SHA-256 (und Googles SHA-1).

```bash
sandbox-ai toolchain add android-sdk         # nennt die Lizenz und fragt; lädt dann, prüft, baut den Baum
sandbox-ai toolchain add android-sdk --accept-android-sdk-license     # für ein Skript: Sie akzeptieren mit der Option
sandbox-ai toolchain add android-sdk@36      # ein anderes API-Level (36, 35), daneben im Lager
sandbox-ai claude --toolchain android-sdk    # ANDROID_HOME, ANDROID_NDK_HOME, adb ...; bringt die Toolchain jdk mit
```

`toolchain add` prüft die Signatur des Katalogs, nennt die Lizenz und fragt - im Terminal; die App fragt in ihrem
Fenster; ohne beides akzeptiert nur die Option; die Sicherheitsmodi `high` und `paranoid` fragen nie (die Option oder
nichts). Dann wird jede Datei auf Ihrem Rechner von `dl.google.com` geladen, vor dem Entpacken an Größe und Hashes
des Rezepts gemessen, entpackt, ohne ihr zu trauen, und nur lesbar in Ihrem Lager behalten: etwa 1,1 GB zu laden, 3 GB
im Lager, nur x86_64 (Google liefert die Linux-Werkzeuge des SDK für keine andere Architektur). Eine Linie ist ein
API-Level - `android-sdk`: die Plattform `android-37.0` mit den build-tools 37.0.0; `android-sdk@36`,
`android-sdk@35` - mit platform-tools (adb, fastboot), den Kommandozeilen-Werkzeugen, dem NDK r30 und CMake 4.1.2 und
3.22.1. Sie braucht die Toolchain `jdk` (JDK, Gradle, Kotlin), die mit ihr hinzugefügt und eingehängt wird, und
öffnet `dl.google.com` und `maven.google.com` neben den Registrys des jdk.

**Was eine Toolchain braucht.** Unter Podman ist `/usr` der Sandbox das des Agenten-Images, unter Bubblewrap das
des Hosts. Eine Toolchain bringt alles mit außer dem Kernel, der C-Bibliothek und den wenigen Bibliotheken, die
ihr Eintrag nennt (`sandbox-ai toolchain show NAME`: `needs: glibc 2.28+, libstdc++.so.6`). Ein Host darunter wird
mit dem Grund abgelehnt, bevor etwas eingehängt wird; ein eigenes Image (`--image`) ist nicht bekannt und bekommt
einen Hinweis. Eine Bibliothek, die dem Agenten-Image fehlt, wird im Image selbst nachgesehen (`ldconfig -p`, ohne
Netz); eine, die wirklich fehlt, wird als Erweiterung des Images mit ihrem Debian-Paket und einem Neubau angeboten
(`images extend AGENT --add-os PKG`, dann der Build), und ein Bubblewrap-Start auf einem zu alten Host unter Podman
(`--backend podman`).

**In der Sandbox.** `/opt/toolchains` ist ein Ordner des Laufs auf dem Host, in der Sandbox nur lesbar: sandbox-ai
schreibt je Befehl einen kleinen Wrapper nach `/opt/toolchains/bin` (vorn im PATH des Agenten; die eigenen Prozesse
des Supervisors nutzen ihn nicht) und die Variablen der Toolchains (`JAVA_HOME` ...) nach
`/opt/toolchains/env.sh`. Der Befehl einer Toolchain steht vor dem gleichnamigen des Images (`node`, `python3`);
der des Images bleibt über seinen Pfad erreichbar. Paketmanager halten ihre Caches wie immer im HOME der Sandbox
(`~/go`, `~/.cargo`, `~/.m2`, `~/.npm` ...): in eine Toolchain wird nie geschrieben. Die Variablen einer
Toolchain steuern nie Code, den sie nicht selbst mitbringt: ein Eintrag, der eine setzt, die bestimmt, was der
Loader, ein Interpreter, eine Shell, git, die Agenten oder sandbox-ais eigene Hooks laden oder lesen (`LD_*`,
`GCONV_PATH`, `LOCPATH`, `GLIBC_TUNABLES`, `PYTHON*`, `NODE_*`, `PERL5*`, `RUBY*`, `BASH_ENV`, `PATH`, `GIT_*`,
`XDG_*`, `CLAUDE_*`, `CODEX_*`, einen Proxy oder eine Zertifikatsdatei ...), wird abgelehnt - im Katalog und bei
Start oder Attach für einen früher hinzugefügten (`toolchain list` nennt ihn, `toolchain remove` entfernt ihn).
Die eine Ausnahme: `PYTHONPATH` als ein Ordner des eigenen, nur lesbaren Baums der Toolchain (`pyside6`: ihre
Python-Pakete); jeder andere Wert davon wird abgelehnt.

**In eine laufende Sandbox.** `toolchain attach` führt nichts in der Sandbox aus: ein Helfer des eigenen
Benutzers - derselbe wie bei `devices add` und `workspace add` - betritt den User-Namespace der Sandbox, klont den
Baum aus dem Lager, macht den Klon nur lesbar, `nosuid`, `nodev` und hängt ihn in jeden eigenen Mount-Namespace der
Sandbox ein (Linux 5.12 oder neuer). Ein Befehl, den der Agent danach startet, findet die Toolchain sofort (der
Ordner stand von Anfang an in seinem PATH); jedes neue `bash -c` hat auch ihre Variablen (`BASH_ENV`), eine schon
offene Shell liest sie mit `. /opt/toolchains/env.sh`. `detach` nimmt zuerst die Befehle weg, dann den Mount -
abgelehnt, solange ein Prozess der Sandbox noch aus der Toolchain läuft oder eine ihrer Dateien offen hat
(`--force` löst sie trotzdem). Eine beim Start gegebene Toolchain bleibt für den Lauf; `detach` nimmt sie aus den
Optionen der Sitzung und bietet den Neustart ohne sie an. Eine an eine Sitzung eingehängte steht in deren Optionen,
ein Neustart beginnt also mit ihr. Eine Toolchain, die eine andere braucht (`jdk` für `android-sdk`), wird nach
dieser gelöst, vorher gefragt; `toolchain remove` einer, die eine laufende Sandbox nutzt, fragt, ob sie dort zuerst
gelöst (oder bei einer beim Start gegebenen der Lauf gestoppt) wird. Unter macOS gibt es eine Toolchain nur bei
einem Start (die Namespaces der Sandbox liegen in der VM von `podman machine`), ebenso für einen Lauf eines älteren
sandbox-ai oder auf einem anderen Podman-Dienst: Dort behält `attach` `--toolchain NAME` in den Optionen der Sitzung
und sagt es - der Neustart `sandbox-ai resume NAME --restart` beginnt mit ihr (ein Lauf ohne aufbewahrte Sitzung:
`sandbox-ai resume NAME --restart --toolchain NAME`).

**Das Netz.** Die Registrys, die eine Toolchain nennt (`proxy.golang.org`, Maven Central, `registry.npmjs.org`
...), werden mit ihr geöffnet, so wie `--allow-host` und die Host-Sets (`--allow-github` ...) Hosts öffnen; der Start
sagt welche, der Plan (`--dry-run`) führt sie unter `toolchain_hosts`, und bei einer laufenden Sandbox geht
`attach` über `sandbox-ai net allow`. In den Modi `high` und `paranoid`, die jede Option ablehnen, die einen Host
öffnet, wird die Toolchain eingehängt und ihre Registrys bleiben zu - eine Verbindung dorthin wird gefragt oder
abgelehnt wie jede andere in diesem Modus. `--toolchain-offline` (und `toolchain attach --offline`) hängt ein, ohne
etwas zu öffnen; `--offline` ebenso. Paketwächter und Secret-Wächter gelten für diese Hosts wie für alle anderen.

## Hardware: Geräte und GPUs

Ohne weitere Optionen sieht eine Sandbox keine Hardware des Hosts: Podman und
Bubblewrap geben ihr ein eigenes, minimales `/dev`, und `--mount` lehnt
Gerätedateien ab. Es gibt drei Wege, dem Agenten Hardware zu geben, der
sicherste zuerst:

| Weg | Wie | Isolation | Funktioniert ohne Vorarbeit? |
|---|---|---|---|
| 1. Dienst auf dem Host | Das Gerät bleibt auf dem Host; ein Programm dort bietet es über TCP an, die Sandbox darf diesen Port erreichen | Kein Treiber des Hosts erreichbar, Ab- und Anstecken stört nicht | Sie starten und richten den Dienst ein |
| 2. `--device PFAD` | Die Gerätedatei selbst | Der Agent spricht mit dem Treiber des Geräts im Kernel Ihres Hosts | Oft (siehe Tabelle unten) |
| 3. `--gpu nvidia\|dri\|rocm` | Alle GPU-Geräte mit einer Option | Wie `--device` | Ja für NVIDIA mit CDI; Intel/AMD brauchen GPU-Bibliotheken im Image |

`sandbox-ai claude --help` fasst das am Ende zusammen.

### 1. Ein Dienst auf dem Host (am sichersten)

Der Agent bekommt einen Netzwerkport, kein Gerät. Mit Podman sorgt
`--allow-host-port PORT` dafür, dass `127.0.0.1:PORT` in der Sandbox denselben
Port auf dem Loopback des Hosts erreicht; mit Bubblewrap
`--allow-tcp HOST_IP:PORT`.

| Hardware | Auf dem Host | In der Sandbox |
|---|---|---|
| Serielle Schnittstelle (Mikrocontroller) | `ser2net` mit RFC 2217 oder `socat TCP-LISTEN:4000,bind=127.0.0.1,fork,reuseaddr FILE:/dev/ttyACM0,raw,echo=0` | `--allow-host-port 4000`; esptool und pyserial sprechen `rfc2217://127.0.0.1:4000` (ser2net) oder `socket://127.0.0.1:4000` (socat) |
| Debug-Probe (JTAG/SWD) | `openocd` (GDB-Port 3333) oder ein GDB-Server | `--allow-host-port 3333`; `target extended-remote 127.0.0.1:3333` |
| Android-Gerät | `adb start-server` (Port 5037) | `--allow-host-port 5037`; `adb -H 127.0.0.1 -P 5037 ...` (die Image-Variante `android` bringt adb, fastboot, apktool, smali, jadx und Frida mit: `sandbox-ai images recipe android --from AGENT`; das Preset `android-debugging` richtet alles ein). Ein Gerät stattdessen für einen adb-Server neben der Sandbox - der Agent bekommt kein USB-Gerät: `--service adb:device=usb:VID:PID` (`sandbox-ai devices scan`; der Wert `device` des Presets `android-debugging`); an die Sandbox des Agenten selbst übergeben: `--device usb:VID:PID`. Ein MCP-Server erreicht **weder** Port 5037 des Rechners noch dessen weitergeleitete Ports: geben Sie dem frida-Server die Adresse des Geräts selbst (`--env FRIDA_DEVICE=IP:27042` und `sandbox-ai mcp set frida --allow-tcp IP:27042`) |
| GPU für Modelle | Ollama, llama.cpp oder vLLM | `--llm NAME` oder `--allow-host-port 11434` o. ä., siehe [LLM-Server](llm.md#llm-server-lokal-und-entfernt) |

Nur das Protokoll dieses Dienstes erreicht den Host. Das Gerät kann beliebig
ab- und angesteckt werden, weil der Dienst es öffnet, nicht die Sandbox.

**Das Android-Image.** `sandbox-ai images recipe android --from AGENT` erzeugt die Variante `android`,
`sandbox-ai build android` baut sie: adb und fastboot, aapt, zipalign und apksigner von Debian und - jeweils eine
Release-Datei, mit ihrer SHA-256 festgelegt und nur beim Bauen geholt - apktool 3.0.3 mit eigenem aapt2 und
Framework, baksmali und smali 3.0.10, jadx 1.5.7 und die Python-Bindings von Frida 17.31.0, dazu `frida-server` und
`frida-gadget` für jede Android-ABI in `/opt/frida/android` (etwa 140 MB, wie veröffentlicht). Dieselben Versionen
wie die MCP-Server `smali` und `frida`, damit der Agent so oder so dieselben Werkzeuge sieht. `frida-tools` ist nicht
dabei (`sandbox/recipes/android/requirements.txt` sagt, warum und wie Sie es nachrüsten). Das Preset
`android-debugging` benutzt diese Variante, die vier MCP-Server und ein Regelwerk, das vor jeder Installation auf ein
Gerät, jedem Löschen und jedem Flashen fragt.

**Das Android-Entwicklungs-Image.** `sandbox-ai images recipe android-dev --from AGENT` erzeugt die Variante
`android-dev`, `sandbox-ai build android-dev` baut sie: alles der Variante `android` (das Rezept schließt es ein),
JDK 17 von Debian (was das Android-Gradle-Plugin braucht) und in `/opt/android-sdk` (`ANDROID_HOME`) das Android SDK -
cmdline-tools 23.0 (`sdkmanager`, `avdmanager`), platform-tools 37.0.1, die Plattformen `android-37.0`, `android-36`
und `android-35` mit den Build-Tools 37.0.0, 36.0.0 und 35.0.0 (das aktuelle stabile API-Level und die zwei davor),
das NDK r30 (30.0.16248370, `ANDROID_NDK_HOME`), CMake 4.1.2 und 3.22.1 (die Vorgabe des Android-Gradle-Plugins), der
Emulator 37.2.13 und das System-Image `system-images;android-37.0;google_apis;x86_64` - Gradle 9.8.2 in `/opt/gradle`
(Projekte nehmen ihren Wrapper) und der Kotlin-Compiler 2.4.21 für Skripte; Jetpack Compose kommt je Projekt über
Gradle. Jede Version war beim Festlegen mindestens 14 Tage alt und ist auf Googles stabilem Kanal.

**Android ohne das große Image: eine Toolchain und zwei Services.** Das SDK als Toolchain
[`android-sdk`](#toolchains-bauwerkzeuge-zum-einhängen) (`--toolchain android-sdk`: nur lesbar eingehängt, etwa 3 GB
im Lager statt 10 GB in einem Image, dieselben gepinnten Dateien), der Emulator als Service `android-emulator`
(`--service android-emulator`: neben der Sandbox, `/dev/kvm` nur für den Service, `adb connect
android-emulator:5555`) und ein Telefon über den Service `adb` (`--service adb:device=usb:VENDOR:PRODUCT`: ein
adb-Server neben der Sandbox bekommt das USB-Gerät, der Agent nur `adb`) - siehe
[die eigenen Services von sandbox-ai](install.md#eigene-images-services-neben-dem-agenten-basis-von-varianten). Die Sandbox des
Agenten hält dann gar kein Gerät.

Das Preset `android-development` startet damit: Das Projekt ist der Arbeitsordner, die Toolchain `android-sdk` mit
dem `jdk` (der Wert `sdk`; `android-sdk@36` für ein anderes API-Level), offen sind nur `dl.google.com`,
`maven.google.com`, `services.gradle.org`, `downloads.gradle.org`, `plugins.gradle.org`,
`plugins-artifacts.gradle.org`, `repo.maven.apache.org` und `repo1.maven.org` (ein anderes Repository, das ein
Projekt nennt: `--allow-host NAME`), der adb-Server des Rechners über Port 5037, ein USB-Gerät für den Service `adb`
auf Port 5038 (der Wert `device`: `adb -P 5038 devices`) und der Emulator als Service `android-emulator` mit
`/dev/kvm` (der Wert `kvm`, vorgegeben `/dev/kvm`; ein Rechner ohne lässt den Emulator mit einem Hinweis weg, und
alles andere geht): `adb -P 5038 connect android-emulator:5555`, dann `adb -P 5038 install -r
app/build/outputs/apk/debug/app-debug.apk`. Was noch fehlt - die Toolchain, die Service-Images -, bietet der Start an
hinzuzufügen und zu bauen; nach Googles Lizenz wird jedes Mal eigens gefragt. Die Image-Variante funktioniert
weiterhin: `--preset-value variant=android-dev --preset-value sdk= --preset-value kvm=` und, für ihren eigenen
Emulator in der Sandbox, `--device /dev/kvm` (`android-emulator start`; `--gui`: auf dem Bildschirm der Sandbox; ihr
adb-Server auf Port 5038). Die
MCP-Server von `android-debugging` sind optionale Werte (`jadx`, `smali`, `frida`); ist `frida` angegeben und der
Emulator da, ist er mit dem adb-Server des Emulators verbunden (`--mcp-service
frida:FRIDA_ADB_SERVER=android-emulator:5039`). Sein Regelwerk fragt, bevor eine
App auf ein Gerät oder den Emulator installiert wird (`adb install`, `./gradlew installDebug`, die Connected-Tests),
entfernt oder ihre Daten gelöscht werden, bevor der Emulator gelöscht oder ein AVD entfernt wird und bevor etwas
geflasht oder entsperrt wird.

**Frida gegen den Emulator.** Das Preset `android-debugging` nimmt den Wert `kvm`, vorgegeben `/dev/kvm`: Der
Emulator läuft neben der Sandbox, und der MCP-Server `frida` ist mit dessen eigenem
adb-Server an Port 5039 verbunden, an dem der Emulator `emulator-5554` ist - `list_devices` zeigt ihn, ohne dass Sie
eine Adresse eingeben; `push_server` (mit `FRIDA_WRITE=1`) bringt den x86_64-`frida-server` darauf. Für diesen Start
erreicht frida die Verbindung und nur die Ziele, die Sie freigegeben haben (sein Netzwerk ist dann `targets`; im Modus
high nur die Verbindung - dort seit 0.2.25 erlaubt, in paranoid abgelehnt; high nimmt aber kein Gerät eines Service,
der Emulator selbst braucht also `--mode medium`; in high: `--preset-value kvm=`). `--preset-value kvm=` startet ohne
Emulator, mit der Warnung, dass dann keiner starten kann; ein Host ohne `/dev/kvm` lässt den Emulator weg und sagt es
(und welcher Wert absichtlich ohne ihn startet). Der Agent erreicht
denselben adb-Server (`adb -P 5039 devices`). Ein echtes Gerät braucht weiterhin seine Adresse (`frida_device`, `mcp
set frida --allow-tcp`; während er läuft: `sandbox-ai mcp allow frida --allow-tcp IP:27042`). Ein Emulator-Image, das vor 0.2.21 gebaut wurde, wird dafür neu gebaut (`images build-image
android-emulator --builtin android-emulator --replace`).

### 2. `--device PFAD`

```bash
sandbox-ai claude --device /dev/serial/by-id/usb-Raspberry_Pi_Pico_E660-if00
sandbox-ai claude --device usb:2e8a:000a       # dasselbe Board über seine USB-IDs, egal unter welchem Knoten
sandbox-ai claude --device /dev/kvm            # Emulatoren, QEMU
sandbox-ai claude --device /dev/bus/usb        # USB direkt, später angesteckte Geräte erscheinen mit
```

- Angenommen werden zeichenorientierte Geräte unter `/dev` und die
  Verzeichnisse `/dev/bus/usb`, `/dev/dri` und `/dev/snd` (oder eines darunter).
  Symlinks wie `/dev/serial/by-id/...` werden aufgelöst; der Agent sieht den
  echten Namen (`/dev/ttyACM0`).
- Immer abgelehnt: Block-Geräte (Festplatten), `/dev/mem`, `/dev/kmem`,
  `/dev/port`, Konsolen (`/dev/console`, `/dev/tty`, `/dev/tty1`, `/dev/vcs*`),
  Eingabegeräte (`/dev/input/*`, `/dev/uinput`, `/dev/hidraw*`, darunter auch
  Security-Keys), direkter Plattenzugriff (`/dev/sg*`, `/dev/nvme0`,
  `/dev/vfio`, `/dev/mapper/control`, `/dev/loop-control`), Interna des Hosts
  (`/dev/kmsg`, Watchdog, TPM, Intel ME, `/dev/cpu`, MTD-Flash) und Kanäle an
  der Firewall vorbei (`/dev/vsock`, `/dev/vhost-*`).
- Kameras (`/dev/video*`) und Sound (`/dev/snd`) werden mit Warnung
  durchgereicht: Der Agent kann Bilder aufnehmen und über Ihre Mikrofone
  mithören.
- Der Start listet jedes Gerät auf. Mit Podman werden einzelne Geräte zu
  `--device`, Verzeichnisse zu Bind-Mounts; mit Bubblewrap beides zu
  `--dev-bind`.

**Zugriffsrechte.** Die Sandbox behält keine Ihrer Zusatzgruppen (Firejail
verwirft sie). Der Agent kann ein Gerät nur öffnen, wenn Ihr Benutzer es als
Eigentümer, über seine primäre Gruppe, als „alle“ oder über einen ACL-Eintrag
darf; letzteren setzt eine Desktop-Sitzung für Geräte, die udev mit `uaccess`
markiert. Der Launcher prüft das und warnt sonst.

| Gerät | Übliche Rechte | Ohne Vorarbeit? |
|---|---|---|
| `/dev/kvm` | `0666` (systemd) | Ja |
| `/dev/dri/renderD*`, `/dev/kfd` | `0666` (systemd, `kfd` in neueren Versionen) | Ja |
| `/dev/nvidia*` | `0666` (NVIDIA-Treiber) | Ja |
| `/dev/video*`, `/dev/snd/*` | ACL für den Benutzer am Desktop (`uaccess`) | Am Desktop, nicht über SSH |
| `/dev/ttyUSB*`, `/dev/ttyACM*` | Gruppe `dialout` oder `uucp` | Nein: udev-Regel |
| `/dev/bus/usb/...` | `0664` root, ACL für manche Geräte | Hängt von den udev-Regeln des Geräts ab |

Eine udev-Regel gibt Ihrem Benutzer ein einzelnes Gerät (die IDs zeigt `lsusb`):

```bash
# /etc/udev/rules.d/70-sandbox-ai.rules (vor 73-seat-late.rules, das uaccess anwendet)
SUBSYSTEM=="tty", ATTRS{idVendor}=="2e8a", ATTRS{idProduct}=="000a", TAG+="uaccess"
SUBSYSTEM=="usb", ATTRS{idVendor}=="0483", ATTRS{idProduct}=="3748", TAG+="uaccess"
# auf einem Server ohne Desktop-Sitzung stattdessen: ..., OWNER="ihrbenutzer"
```

Danach `sudo udevadm control --reload && sudo udevadm trigger` und das Gerät
neu anstecken.

**Über die USB-Identität.** `--device usb:HERSTELLER:PRODUKT[:SERIENNUMMER]`
(die IDs, wie `lsusb` sie zeigt) findet das Gerät über sysfs und übergibt seine
Knoten: seine serielle Schnittstelle, Kamera- oder Sound-Knoten und seinen
USB-Rohknoten (`/dev/bus/usb/BBB/DDD`). Knoten, die `--device` abweist
(`hidraw`, `input`), bleiben weg, ebenso der Rohknoten eines Geräts mit einer
HID-, Massenspeicher-, Smartcard- oder Bluetooth-Schnittstelle: Über rohes USB
könnte der Agent ein solches Gerät seinem Kerneltreiber wegnehmen. Mehrere
Geräte mit denselben IDs werden abgewiesen, wenn keine Seriennummer sie
unterscheidet, ebenso zwei, die dieselbe Seriennummer angeben.

**Was ein Host hat.** `sandbox-ai devices scan [--json]` listet die Geräte
dieses Rechners, die eine Sandbox bekommen könnte, nur lesend und ohne root:
USB-Geräte mit ihren IDs und Namen (`FTDI FT232R USB UART (usb:0403:6001) -
/dev/ttyUSB0`; zwei gleiche nach Seriennummer), serielle Schnittstellen mit
ihren udev-Links, Kameras, Render-Knoten, `/dev/kvm`, Ton (`/dev/snd`), die
GPU-Arten von `--gpu` und, was der Launcher abweist (Tastaturen,
Eingabegeräte), mit Grund. Auf einem anderen Host läuft es dort (`sandbox-ai
hosts run HOST -- devices scan --json`). Das Board der App bietet sie in der
Auswahlliste seines Teils Geräte an, nach Art gruppiert, für den Host des
Boards (die eines anderen Hosts werden über SSH gelesen, nie die dieses
Rechners; eine gewählte GPU-Art setzt `--gpu`; ein Pfad oder `usb:...` kann
weiter eingegeben werden; nichts gefunden oder der Host antwortet nicht: eine
Zeile sagt es); Gerät hinzufügen… der Seite Sitzungen und die
Karte Ressourcen der Weboberfläche bieten sie für einen laufenden Start an,
ohne die Geräte, die er hat.

**Während eines Laufs.** `sandbox-ai devices add [LAUF] PFAD|usb:HERSTELLER:PRODUKT[:SERIENNUMMER]`
gibt einer laufenden Sandbox ein Gerät, mit denselben Prüfungen wie `--device`
(abgelehnte Geräte, udev-Regel, Bluetooth, Richtlinie des Administrators, die
[Geräteregeln](approvals.md#regelwerke)); `devices remove [LAUF] PFAD|usb:...|ID` nimmt ein
hinzugefügtes wieder weg. `devices list [LAUF] [--json]` zeigt jedes Gerät des
Laufs, beim Start übergeben oder hinzugefügt: seine Knoten, was es ist (IDs,
Produktname, die Seriennummer als kurzer Hash, USB-Port), die Regel, die
entschieden hat, und seinen Zustand (`attached`, `held` für eine Rückfrage,
`gone`, `dropped`, `refused`, `removed`). In der Sandbox läuft dafür nichts:
Ein Helfer Ihres Benutzers betritt den User-Namespace der Sandbox, der Ihnen
gehört, und hängt den Knoten in jeden Mount-Namespace der Sandbox ein, den des
Agenten unter Firejail eingeschlossen (ab Linux 5.2). Beim Start übergebene
Geräte bleiben.
Während ein Start des Projekts eines Boards läuft, zeigt der Teil Geräte des
Boards seine Geräte jetzt mit ihrem Zustand, fügt mit *Gerät jetzt
hinzufügen…* eines der Geräte seines Hosts hinzu (erst gefragt, dann ob die
späteren Starts des Boards es auch bekommen) und nimmt mit *Aus dem Lauf
entfernen* eines weg, das während des Laufs hinzugefügt wurde; er wird bei
Neu laden und beim Ein- oder Ausstecken eines USB-Geräts neu gelesen. `--gpu`
kann sich nicht ändern, während eine Sandbox läuft: dort wird sie als
Neustart nötig angeboten.

**Ab- und Anstecken.** Solange die Sandbox läuft, beobachtet der Starter jedes
einzelne USB-Gerät, das sie bekommen hat, einmal pro Sekunde über sysfs:

- Abgesteckt, oder ein anderes Gerät hat jetzt seinen Knoten: Seine Knoten
  werden der Sandbox weggenommen (`detach`). Ein dort verbliebener Knoten würde
  das Gerät öffnen, das als nächstes seine Gerätenummer bekommt.
- Über die Identität übergeben (`usb:...`): Kommt ein Gerät mit diesen IDs (und
  dieser Seriennummer) zurück, unter welchem Knoten auch immer (`ttyACM1`, ein
  Bootloader-Modus), und erlauben die Geräteregeln es weiterhin, werden seine
  Knoten wieder eingehängt (`replug`). Bei mehreren Kandidaten wird der am
  selben USB-Port genommen, sonst keiner. Über den Pfad übergeben: nur dasselbe
  Gerät (IDs und Seriennummer) am selben Pfad.
- Länger als 5 Minuten fort: verworfen (`drop`); später angesteckt, geschieht
  nichts mehr.

Verzeichnisse (`/dev/bus/usb`, `/dev/dri`, `/dev/snd`) werden als Ganzes
eingebunden, später angesteckte Geräte erscheinen darin, unbeobachtet.

**Geräteregeln.** Die `"devices"`-Regeln der [Regelwerke](approvals.md#regelwerke)
beurteilen jedes Gerät beim Start, bei `devices add` und bei jedem
Neuanstecken. Ein deny weist es ab (der Start bricht ab). Ein ask hält es an:
Die Sandbox startet ohne das Gerät, die Rückfrage (Art `device`: seine Knoten,
IDs, Produkt, der Hash der Seriennummer, die Regel) erscheint in `sandbox-ai
approvals`, in der App und als Desktop-Benachrichtigung, und nach der Erlaubnis
wird das Gerät eingehängt. *Allow always* gilt für den Lauf, und mit `run` wird
beim Neuanstecken nicht erneut gefragt. Mit `--ask off` wird ein Start mit einem
Gerät, das eine ask-Regel anhält, abgewiesen; `devices add` stellt die Frage im
Terminal gleich dort (Nein zuerst), sonst wartet es auf die Antwort.

**Das Log.** Mit einem Log-Verzeichnis (Standard mit dem Proxy) hält
`devices.jsonl` jede Freigabe, Ablehnung, Rückfrage, Antwort sowie jedes
Einhängen, Aushängen, Neuanstecken, Verwerfen und Entfernen fest, mit IDs,
Produkt, Port, Regel und Regelwerk des Geräts. Seriennummern stehen dort als
kurzer Hash (`sha256:...`; mit `--log-debug` vollständig): Sie können das Gerät
einer Person erkennbar machen. Öffnungen der Knoten zählt inotify auf dem Host,
geschrieben höchstens alle 10 Sekunden je Knoten (`open`: wie oft geöffnet, wie
oft nach dem Schreiben geschlossen). Die Überwachung sitzt am Inode des
Geräteknotens, den der Bind-Mount der Sandbox teilt, und sieht daher Öffnungen
in der Sandbox; sie sieht auch die des Hosts selbst (ModemManager,
udev-Proben), ohne sie unterscheiden zu können, und nichts davon, was ein
Prozess mit einem offen gehaltenen Knoten tut.

**Was USB-IDs wert sind.** USB-IDs, Seriennummern, Produktnamen und die
`/dev/serial/by-id`-Links, die udev daraus macht, sind Angaben des Geräts über
sich selbst. Ein dafür gebautes Gerät kann jede davon vortäuschen: Ein Treffer
identifiziert, er authentifiziert nicht. Der Beobachter unterscheidet ein
Anstecken vom nächsten an dem, was der Kernel vergibt (die Gerätenummer des
Knotens, Bus- und Gerätenummer des USB-Geräts, bei jedem Anstecken neu), und
liest sysfs nur unterhalb von `/sys/devices`, ohne einem Symlink zu folgen, der
anstelle eines Attributs liegt.

**Bluetooth** funktioniert nicht über `--device`: Der Kerneltreiber des Hosts
(`btusb`) belegt den Adapter, sein `/dev/bus/usb`-Knoten nützt dem Agenten also
nichts, und Bluetooth selbst läuft über BlueZ am System-D-Bus des Hosts, den
eine Sandbox nie bekommt. Lassen Sie den Bluetooth-Teil auf dem Host laufen und
den Agenten ihn übers Netz erreichen (`--allow-host-port PORT`). Der Starter
weist darauf hin, wenn ein übergebenes Gerät ein Bluetooth-Adapter ist, und
nennt für ein Gerät, das Ihr Benutzer nicht öffnen kann, die udev-Regel mit
dessen USB-IDs.

**Was es kostet.** Jedes Gerät ist Kernelcode Ihres Hosts, den der Agent an
beiden Sandbox-Schichten vorbei aufrufen kann. USB direkt (`/dev/bus/usb`)
erreicht jedes USB-Gerät, das Ihr Benutzer öffnen darf, auch später
angesteckte. Ein Modem, WLAN-Adapter oder SDR kann außerdem Daten an der
Egress-Firewall vorbei senden. Geben Sie nur, was die Aufgabe braucht, und
bevorzugen Sie Weg 1.

### 3. `--gpu`

| Wert | Podman | Bubblewrap | GPU-Bibliotheken |
|---|---|---|---|
| `nvidia` | CDI-Gerät `nvidia.com/gpu=all`; vorher `sudo nvidia-ctk cdi generate --output=/etc/cdi/nvidia.yaml` (NVIDIA Container Toolkit) | `/dev/nvidia0...`, `/dev/nvidiactl`, `/dev/nvidia-uvm*`, `/dev/nvidia-modeset` | CDI bringt die Bibliotheken des Treibers und `nvidia-smi` mit; mit Bubblewrap kommen sie aus `/usr` des Hosts |
| `dri` | `/dev/dri` (Render-Knoten von Intel/AMD) | wie Podman | Mesa, Vulkan, VA-API oder OpenCL sind nicht in den Images: eigenes Image darauf bauen und mit `--image` starten |
| `rocm` | `/dev/dri` und `/dev/kfd` | wie Podman | ROCm ebenso im eigenen Image |

```dockerfile
# Containerfile.gpu, gebaut mit: podman build -t localhost/claude-gpu -f Containerfile.gpu .
FROM localhost/claude-sandbox:latest
RUN apt-get update && apt-get install -y --no-install-recommends \
      mesa-vulkan-drivers mesa-opencl-icd vainfo && rm -rf /var/lib/apt/lists/*
```

`sandbox-ai claude --gpu dri --image localhost/claude-gpu`, oder dieselben Pakete als
[Variante](install.md#erweiterungen-und-varianten) (`images new gpu --from claude`, `--image-variant gpu`). Mit `--podman-url`
geht nur `--gpu nvidia` (das CDI der Gegenseite); `--device` und
`--gpu dri|rocm` benennen Geräte dieses Hosts.

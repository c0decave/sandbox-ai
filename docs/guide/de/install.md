# Installation und Images

[English](../install.md) · [Übersicht der Anleitung](README.md) · [README](../../../README_DE.md)

Voraussetzungen, die vier Wege zur Installation, Updates, der Befehl `sandbox-ai` und die Images der Agenten.

**Auf dieser Seite**

- [Voraussetzungen](#voraussetzungen)
- [Installation und Updates](#installation-und-updates)
  - [Vier Wege zur Installation](#vier-wege-zur-installation)
  - [Updates, für jede Art der Installation](#updates-für-jede-art-der-installation)
  - [install.sh](#installsh)
  - [Was läuft: MCP-Server, Toolchains, Images (`sandbox-ai outdated`)](#was-läuft-mcp-server-toolchains-images-sandbox-ai-outdated)
- [Der Befehl sandbox-ai](#der-befehl-sandbox-ai)
- [Images bauen und aktualisieren](#images-bauen-und-aktualisieren)
  - [Installieren: alles, nichts oder einen Teil](#installieren-alles-nichts-oder-einen-teil)
  - [Erweiterungen und Varianten](#erweiterungen-und-varianten)
  - [Eigene Images: Services neben dem Agenten, Basis von Varianten](#eigene-images-services-neben-dem-agenten-basis-von-varianten)

**Auf einen Blick**

- **Am einfachsten:** `install.sh` installiert die Kommandozeile und die Desktop-App; `sandbox-ai update` hält beide aktuell, signiert. Weitere Wege: `pip install sandbox-ai-app`, die Ein-Datei-Version `sandbox-ai.pyz`, das AppImage (Linux) oder `sandbox-ai.app` (macOS) - siehe [Vier Wege zur Installation](#vier-wege-zur-installation).
- **Voraussetzung:** Linux mit rootless Podman oder mit Bubblewrap und Firejail; macOS mit einer rootless `podman machine`. Als gewöhnlicher Benutzer arbeiten, nie mit `sudo` ([Voraussetzungen](#voraussetzungen)).
- **Zuerst, immer:** `sandbox-ai doctor` sagt, was auf diesem Host fehlt, und den Befehl, der es behebt.
- **Dann:** `sandbox-ai build claude` baut das Image eines Agenten (oder `codex`, `opencode`, `all`; [Images](#images-bauen-und-aktualisieren)).
- **Updates:** `sandbox-ai update --check` schaut nur nach, `sandbox-ai update` installiert, `sandbox-ai update --rollback` geht zurück ([Updates](#updates-für-jede-art-der-installation)).
- **Ein Git-Checkout:** `sandbox-ai update` fragt im Terminal und führt dann `git pull --ff-only` und `./install.sh --from .` aus; `--yes` tut beides ungefragt.

## Voraussetzungen

Als normaler Host-Benutzer ohne `sudo` ausführen. Die Starter brauchen Bash,
Python 3.9 oder neuer und `readlink`.

- **Podman (Standard-Backend):** funktionierendes rootless Podman, delegierte
  UID/GID-Bereiche, `pasta` und ein vorgebautes Image je Agent.
- **Bubblewrap:** auf dem Host installierte Agenten, `bwrap`, `firejail`, `nft`,
  `setpriv`, `newuidmap`, `newgidmap` und für Netzwerk `slirp4netns`.
  `/etc/subuid` und `/etc/subgid` brauchen einen delegierten Bereich von
  mindestens 65536 IDs. Bubblewrap nutzt `/usr` des Hosts; Werkzeuge wie `tmux`,
  `Xvfb` oder `x11vnc` müssen für die jeweiligen Funktionen auf dem Host
  installiert sein. Bubblewrap behält Ihr Terminal und startet daher nicht
  interaktiv auf Kerneln, die Eingabe-Injektion per `TIOCSTI` erlauben
  (`dev.tty.legacy_tiocsti` ungleich 0 oder Kernel vor 6.2). Eine
  NVM-Installation braucht eventuell ein explizites,
  schreibgeschütztes `--runtime`-Verzeichnis.

## Installation und Updates

### Vier Wege zur Installation

| Weg | Für | Braucht auf dem Host | Updates |
|---|---|---|---|
| `install.sh` | Befehlszeile und App, aktuell gehalten (empfohlen) | Bash, Python 3.9+, `readlink`; für die App PySide6 (holt der Installer) | `sandbox-ai update`, signiert |
| `pip install sandbox-ai-app` | Befehlszeile und Weboberfläche in einer Python-Umgebung; `pip install 'sandbox-ai-app[gui]'` fügt die Desktop-App hinzu | Python 3.9+; die App: PySide6 (bringt das Extra mit) | `sandbox-ai update` (das Wheel des Releases, signiert) oder `pip install -U sandbox-ai-app` |
| `sandbox-ai.pyz` | die Befehlszeile in einer Datei, nichts installiert | Python 3.9+ | `./sandbox-ai.pyz update` ersetzt die Datei, signiert |
| AppImage (Linux) / `sandbox-ai.app` (macOS) | die App mit der Befehlszeile darin, eigenem Python und Qt | Linux: glibc 2.34+ (aarch64: 2.39+) und die OpenGL/EGL-, xkbcommon- und fontconfig-Bibliotheken des Desktops; macOS 14+ | Einstellungen › Updates in der App oder `… cli update`: ersetzt die Datei bzw. `sandbox-ai.app`, signiert |

Jeder Weg startet die Sandboxen gleich und braucht dasselbe Backend: unter Linux rootless **Podman** oder
**Bubblewrap mit Firejail** (siehe [Voraussetzungen](#voraussetzungen)); unter macOS **Podman** mit einer
rootless `podman machine`, die `/Users` freigibt (`sandbox-ai doctor` prüft das und nennt die Befehle), und
Homebrews Bash für `sandbox-ai build` (`brew install bash`). Die Release-Dateien liegen auf der
[Release-Seite](https://github.com/c0decave/sandbox-ai/releases); `latest/download/NAME` nennt immer die neueste.

**sandbox-ai.pyz** - eine Datei, jedes Python ab 3.9:

```bash
mkdir -p ~/.local/bin && cd ~/.local/bin   # nicht in einen Projektordner: dort könnte ein Agent sie umschreiben
curl -fLO https://github.com/c0decave/sandbox-ai/releases/latest/download/sandbox-ai.pyz
chmod +x sandbox-ai.pyz
./sandbox-ai.pyz doctor                       # oder: python3 -I sandbox-ai.pyz doctor (jedes Python ab 3.9)
./sandbox-ai.pyz build claude
./sandbox-ai.pyz claude -w ~/src/myproject
```

- Ein Workspace, ein rw-Mount oder `--state-dir`, der die `.pyz` (oder das AppImage) oder ihre ausgepackte Kopie enthält,
  wird verweigert.
- **Erster Start:** sie packt sich nach `~/.cache/sandbox-ai/pyz/VERSION-DIGEST-PYTHON/` aus (etwa eine Sekunde; privat,
  schreibgeschützt, jede Datei gegen das Manifest in der `.pyz` geprüft) und läuft von dort.
- **Jeder spätere Start** prüft diese Kopie und verweigert sie, sobald sich darin etwas geändert hat (entfernen mit dem
  `chmod -R u+w ... && rm -rf ...` aus der Meldung, der nächste Start packt neu aus). Eine Kopie, der Dateien fehlen
  (ein Cache-Aufräumer), wird neu ausgepackt.
- **Die Prüfung findet Schäden,** keine absichtliche Änderung mit den Rechten Ihres eigenen Benutzers (der Nachweis
  liegt neben der Kopie). Sandboxen bekommen `~/.cache/sandbox-ai` nie (für den Starter ein privater Ort), und ein
  Cache in einem Baum, den ein früherer Lauf einer Sandbox gegeben hat, wird verweigert.
- **Alte Kopien:** ein Start entfernt die Kopien anderer Versionen, aus denen nichts mehr läuft (unter Linux; unter
  macOS selbst löschen: `chmod -R u+w ~/.cache/sandbox-ai/pyz && rm -rf ~/.cache/sandbox-ai/pyz`).
- `./sandbox-ai.pyz` startet `python3 -I` (die Datei beginnt mit einer Shell-Zeile); ein anderes Python starten Sie
  selbst mit `-I`.

**AppImage (Linux, x86_64 und aarch64)** - die App, mit der Befehlszeile darin:

```bash
mkdir -p ~/.local/bin && cd ~/.local/bin   # nicht in einen Projektordner (siehe oben)
curl -fLO https://github.com/c0decave/sandbox-ai/releases/latest/download/sandbox-ai-x86_64.AppImage
chmod +x sandbox-ai-x86_64.AppImage
./sandbox-ai-x86_64.AppImage                  # die App
./sandbox-ai-x86_64.AppImage cli doctor       # die Befehlszeile: cli ARGUMENTE...
ln -s sandbox-ai-x86_64.AppImage ~/.local/bin/sandbox-ai   # als sandbox-ai aufgerufen ist es die Befehlszeile
```

- Auf ARM heißt die Datei `sandbox-ai-aarch64.AppImage`.
- **Ohne FUSE** (Container, manche Minimalsysteme) so starten: `TMPDIR=$(mktemp -d) ./sandbox-ai-x86_64.AppImage
  --appimage-extract-and-run ...`: Die Laufzeit packt nach `$TMPDIR/appimage_extracted_<hash>` aus und verwendet einen
  Ordner dieses Namens wieder, also nie das gemeinsame `/tmp` (AppRun verweigert einen Ordner, der einem anderen
  Benutzer gehört oder den andere schreiben können).
- **Erster Start:** er kopiert sein Python und sandbox-ai nach `~/.cache/sandbox-ai/appimage/` (etwa 70 MB, geprüft wie
  bei der `.pyz`), damit Sitzungen und aufbewahrte Starts weiterlaufen, wenn das AppImage beendet ist; PySide6 bleibt im
  AppImage.
- **OpenGL/EGL** kommt vom System, wie bei jedem Qt-Programm (Debian/Ubuntu: `libegl1 libgl1 libopengl0
  libxkbcommon0 libfontconfig1 libglib2.0-0 libdbus-1-3 libgssapi-krb5-2`, auf einem Desktop schon da; das
  Netzwerkmodul von Qt braucht das letzte auch für die lokalen Sockets der App).
- **Eine X11-Sitzung** braucht außerdem Qts xcb-Bibliotheken (`libxcb-cursor0 libxkbcommon-x11-0 libxcb-icccm4
  libxcb-image0 libxcb-keysyms1 libxcb-render-util0 libxcb-xkb1`; Qt nennt eine fehlende); eine Wayland-Sitzung braucht
  keine davon.
- Die Terminal-Tabs der App (QtWebEngine) sind nicht enthalten: Terminals öffnen sich in einem Terminalfenster. Ein
  Start bei der Anmeldung, in der App eingerichtet, startet das AppImage.

**macOS (Apple Silicon und Intel, ab macOS 14)** - `sandbox-ai-arm64.dmg` oder `sandbox-ai-x86_64.dmg`: öffnen und
`sandbox-ai.app` nach Programme ziehen. Die App ist nicht mit einer Apple-Developer-ID signiert und nicht
notarisiert, deshalb verweigert macOS den ersten Start: unter macOS 14 Rechtsklick auf die App > **Öffnen** >
**Öffnen**; ab macOS 15 einmal öffnen, dann Systemeinstellungen > Datenschutz & Sicherheit > **Dennoch öffnen**.
Oder die Quarantäne-Markierung des Downloads selbst entfernen:

```bash
xattr -dr com.apple.quarantine /Applications/sandbox-ai.app
open /Applications/sandbox-ai.app
sudo mkdir -p /usr/local/bin && sudo ln -sf /Applications/sandbox-ai.app/Contents/MacOS/sandbox-ai /usr/local/bin/sandbox-ai   # die Befehlszeile (der Ordner fehlt auf einem neuen Apple-silicon-Mac)
sandbox-ai doctor                             # podman machine: läuft, rootless, /Users freigegeben
```

Auf einem Mac:

- **Bei der Anmeldung starten** (die Einstellung der App) schreibt einen LaunchAgent
  (`~/Library/LaunchAgents/org.sandbox-ai.app.plist`, bei der nächsten Anmeldung gelesen; abgewählt wird er entfernt
  und entladen).
- **Terminalfenster** öffnen sich im Terminal (`SANDBOX_AI_TERMINAL=iTerm`: iTerm).
- **Benachrichtigungen:** eine App, die mit einem eigenen Python läuft (install.sh, pip), benachrichtigt über `osascript`.
- **Claude Code** hält seine Anmeldung im Schlüsselbund, außer Reichweite einer Sandbox: melden Sie sich einmal mit
  `sandbox-ai login claude` an.

**Download prüfen.** `SHA256SUMS` listet jede Release-Datei, `SHA256SUMS.sig` signiert sie mit dem
Release-Schlüssel (Fingerabdruck `SHA256:4Of0GsID4w0KNilg2VbymVRcyopNJbbq7K1P1qXg+Ug`; ab 0.1.92) ([Signierte Updates](#installation-und-updates), [RELEASING.md](../../../RELEASING.md#check-a-release-by-hand)):

```bash
curl -fLO https://github.com/c0decave/sandbox-ai/releases/latest/download/SHA256SUMS
curl -fLO https://github.com/c0decave/sandbox-ai/releases/latest/download/SHA256SUMS.sig
printf 'release@sandbox-ai namespaces="sandbox-ai-release" %s\n' "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAINQqX1NPqPNC4m+fXyuksr4RrbfFyhT/s+amAm8ABjTJ" > signers
ssh-keygen -Y verify -f signers -I release@sandbox-ai -n sandbox-ai-release -s SHA256SUMS.sig < SHA256SUMS
sha256sum -c --ignore-missing SHA256SUMS      # macOS: shasum -a 256 -c --ignore-missing SHA256SUMS
```

**Von PyPI** - das Paket heißt `sandbox-ai-app` (der Name `sandbox-ai` auf
PyPI ist nicht dieses Projekt), sein Befehl bleibt `sandbox-ai`:

```bash
pipx install sandbox-ai-app                    # Befehlszeile und Weboberfläche (sandbox-ai web)
pipx install 'sandbox-ai-app[gui]'             # mit der Desktop-App: sandbox-ai-app (PySide6)
python3 -m pip install 'sandbox-ai-app[gui]'   # dasselbe mit pip, in einer virtuellen Umgebung
sandbox-ai update                              # aktualisieren: das Wheel des Releases, signiert (oder von
pipx upgrade sandbox-ai-app                    #   PyPI: pipx upgrade, pip install -U 'sandbox-ai-app[gui]')
```

Das Extra `[gui]` legt PySide6 genau fest (6.12.0 ab Python 3.12; ältere
Pythons bekommen das Release, das dort läuft). Ohne das Extra gestartet, sagt
`sandbox-ai-app`, wie es hinzukommt. Die App findet das `sandbox-ai` ihrer
eigenen Installation. Ein Checkout funktioniert
auch ohne Installation (`./sandbox-ai claude`), darf aber selbst kein Workspace
sein: Der Agent könnte den Starter umschreiben. Wie Releases gebaut und
veröffentlicht werden, steht in [RELEASING.md](../../../RELEASING.md).

### Updates, für jede Art der Installation

- **Quelle:** die Release-Dateien auf GitHub (`https://github.com/c0decave/sandbox-ai`; ein anderes Repository mit `--source URL` oder `sandbox-ai update mode MODE --source URL`).
- **Die Prüfung, überall:** `SHA256SUMS.sig` muss eine gültige Signatur von `SHA256SUMS` durch einen Release-Schlüssel sein, dem die installierte Kopie vertraut (`sandbox-ai version --verbose` listet sie); die heruntergeladene Datei muss das dort genannte SHA-256 haben; ein Release, der älter ist als der installierte, wird abgelehnt.
- **Eine Kopie, die neuer ist als das neueste Release** (Checkout, andere Quelle, dort noch nicht veröffentlichtes Release), hat nichts zu aktualisieren und sagt es: `update --check` endet mit "result: sandbox-ai 0.1.193 is newer than the newest release 0.1.188: nothing to update"; `sandbox-ai update` sagt dasselbe mit Status 0; ebenso die App, die Weboberfläche und `hosts list`.
- **Ein möglicher Replay:** Ein älteres Release wird nur abgelehnt ("an old release served again?"), wenn diese Installation vorher ein neueres derselben Quelle gesehen hat (je Quelle gemerkt).
- **In der App:** **Einstellungen > Updates**: Jetzt prüfen, Jetzt installieren… (im Hintergrund geladen, geprüft und installiert), Zurückrollen…, dann **App neu starten**.

| Installiert als | Update | Es lädt | Die Version davor |
|---|---|---|---|
| `install.sh`, für Sie | `sandbox-ai update` | `sandbox-ai-bundle-X.Y.Z.tar.gz` | bleibt in `versions/` (die letzten 2): `sandbox-ai update --rollback` |
| `install.sh --system` | `sudo sandbox-ai update` (die App: Jetzt aktualisieren… führt es in einem Terminal aus, sudo fragt dort) | dasselbe | dasselbe, als root |
| `./install.sh --from .` (ein Checkout, installiert) | `sandbox-ai update` nimmt das nächste Release; wieder aus dem Checkout: `git pull && ./install.sh --from .` | dasselbe | dasselbe |
| `sandbox-ai.pyz` | `./sandbox-ai.pyz update` | `sandbox-ai.pyz` (ersetzt die Datei, aus der sie gestartet wurde) | bleibt in `~/.cache/sandbox-ai/update-previous`: `update --rollback` |
| AppImage | die App oder `./sandbox-ai-x86_64.AppImage cli update` | `sandbox-ai-x86_64.AppImage` oder `sandbox-ai-aarch64.AppImage` (ersetzt die Datei) | dasselbe |
| `sandbox-ai.app` (macOS) | die App oder `/Applications/sandbox-ai.app/Contents/MacOS/sandbox-ai update` | `sandbox-ai-arm64.dmg` oder `sandbox-ai-x86_64.dmg` (die App darin ersetzt `sandbox-ai.app`; eine vom Disk-Image gestartete wird vorher nach Programme kopiert, einmal gefragt) | dasselbe |
| pip, pipx | `sandbox-ai update` (auch die App) | `sandbox_ai_app-X.Y.Z-py3-none-any.whl`, installiert mit dem pip der Umgebung | `update --rollback` installiert das Release davor erneut |
| ein anderer Host | `sandbox-ai hosts update NAME` startet das eigene Update dieses Hosts | was seine Art lädt | auf dem Host |
| ein Git-Checkout (nicht installiert) | `git pull` (`./sandbox-ai update --check` zeigt das neueste Release) | nichts | git |

- `sandbox-ai update --all` erledigt alles in einem Zug - zuerst der Plan, einmal gefragt (`--yes`: ohne Frage; `--dry-run`: nur der Plan; `--json` für Programme, mit `--yes` oder `--dry-run`):
  1. sandbox-ai selbst, das neueste signierte Release; die neue Version erledigt dann den Rest (ein Git-Checkout oder eine Systeminstallation, die Sie nicht schreiben können, wird genannt und ausgelassen).
  2. Die Kataloge jetzt gelesen, Signaturen geprüft; die hier installierten MCP-Server und Toolchains aktualisiert.
  3. Nur die Images in Benutzung: hier gebaut und von einem Start genannt, der läuft oder aufbewahrt ist (Agent, Variante, team, browser, torbrowser, artex, cairn, ssh, vpn, tor) - nie `build all`. Agenten im geprüften Release und nur, wenn ein Neubau angeraten ist (`--newest`: Claude Code, Codex, OpenCode und team im neuesten npm-Release); Browser immer neu.
  4. `--hosts` (`--hosts mac,nas`, oder allein für alle): dasselbe auf diesen Hosts, mit ihrem eigenen Update.
  5. Die laufenden Sitzungen, die noch ein älteres Image nutzen, werden aufgelistet und einmal erfragt (`--no-restart`: bleiben; `--yes`: ohne Frage neu gestartet) - `resume NAME --restart`.
  - Ein fehlgeschlagener Schritt wird zuerst genannt, die anderen laufen trotzdem; am Ende steht, was aktualisiert wurde, fehlschlug und ausgelassen wurde; Exit-Status 1, wenn etwas fehlschlug.
  - Die App: Einstellungen > Updates, Alles aktualisieren… (der Plan, eine Frage, der Fortschritt je Schritt, die Neustart-Frage, eine Host-Auswahl).
- `sandbox-ai update --check` sieht nur nach; `--version X.Y.Z` nimmt dieses Release; `--install` ist, was Jetzt installieren… der App ausführt (laden, prüfen, installieren; nie, während eine Sandbox oder Sitzung läuft, außer mit `--while-running`).
- Ein neues Paket wird einmal gestartet (`--version`), bevor es den Platz des alten einnimmt; eine Datei, die nicht läuft, ersetzt also nichts.
- Eine Kopie in einem Ordner, den Sie nicht schreiben können, nennt den Befehl, der es kann (`sudo -H /opt/sandbox-ai-x86_64.AppImage cli update`, `sudo -H .../venv/bin/sandbox-ai update`); ein entpacktes AppImage und ein Paket für eine Maschine, für die keines gebaut wird, sagen, was herunterzuladen ist.
- Pakete und pip-Installationen von 0.1.98 oder älter ersetzen sich nicht selbst: Laden Sie die neue Datei einmal herunter (der Hinweis der App und `sandbox-ai update` nennen sie). Eine pip-Installation von 0.1.94 oder älter ist das Paket `sandbox-ai`: `pip uninstall sandbox-ai`, dann `pip install sandbox-ai-app`.

### install.sh

`install.sh` installiert die neueste Version oder aktualisiert darauf und hält
den Starter aus allen Workspaces heraus:

```bash
./install.sh                    # aus einem Checkout: neuestes Release der eingestellten Quelle
./install.sh --from .           # genau diesen Checkout
sandbox-ai-update               # später: auf das neueste Release aktualisieren (Installation aus einem Release)
sandbox-ai-update --check       # installierte und neueste Version, ihre Signatur und die vertrauten Schlüssel; ohne Änderung
                                # (das sandbox-ai-update einer Installation wirkt auf diese Installation: eine
                                # Systeminstallation unter ihrem Präfix, auch wenn ein Benutzer oder root es ausführt)
sandbox-ai version --verbose    # wo es installiert ist und welchen Release-Schlüsseln es vertraut
./install.sh --uninstall        # Befehle und Installation entfernen (Geheimnisse, Logins, Kits, Sitzungen und Einstellungen bleiben)
sandbox-ai uninstall            # dasselbe mit dem installierten Befehl; --purge: auch seine Daten (siehe unten)
```

| Modus | Dateien | Befehle |
|---|---|---|
| Benutzer (Standard) | `~/.local/share/sandbox-ai/versions/X.Y.Z`, Link `current` | Links in `~/.local/bin` und, falls vorhanden, `~/.bin` |
| System (`--system` oder als root) | `/usr/local/lib/sandbox-ai` (`--prefix`) | `/usr/local/bin` |

- Eine Benutzerinstallation setzt das Befehlsverzeichnis in Ihren `PATH`: `~/.bashrc` (und die `.zshrc`, die zsh liest - in `$ZDOTDIR`, wenn gesetzt, und angelegt, wenn zsh Ihre Login-Shell ist) erhält einen Block zwischen `# >>> sandbox-ai >>>` und `# <<< sandbox-ai <<<`, nur hinzugefügt, wenn das Verzeichnis nicht schon im `PATH` ist.
- Erneut installieren ändert nichts; ein anderes `--bin-dir` ersetzt den Block; `--uninstall` entfernt ihn. `--no-modify-rc` lässt die Dateien in Ruhe und gibt die Zeile zum Hinzufügen aus; ebenso eine Datei, die sich nicht schreiben lässt (ein schreibgeschützter Dotfiles-Link): sie wird genannt, mit der Zeile zum Selbst-Eintragen. Unter macOS kommt der Block in `~/.zshrc` (angelegt, falls es fehlt) und, wo vorhanden, in `~/.bash_profile` und `~/.bashrc`. Ein neues Terminal (oder `source ~/.bashrc`) findet die Befehle.
- **Die bekannt bösartigen Pakete:** Eine Benutzerinstallation baut auch die Kopie des Paketwächters davon, wenn es keine gibt (`sandbox-ai packages update --if-missing`, als der Benutzer; eine Systeminstallation überlässt es jedem Benutzer).
  - Sie nimmt die signierte Kopie, wenn die Release-Quelle eine veröffentlicht, sonst OSVs Dumps: ein Download von einigen hundert MB mit angezeigtem Fortschritt, nach dem Bau gelöscht.
  - Sie legt auch den Update-Timer an, der die Kopie einmal am Tag auffrischt.
  - Offline sagt sie es in einer Zeile und macht weiter.
  - Übersprungen wird sie mit `--no-packages`, `SANDBOX_AI_NO_PACKAGES=1` oder mit `packages_sync` aus.
  - `sandbox-ai install` listet sie als `data:malicious-packages`, das Erste, was `--all` baut.
- **Alles auf einmal:** `install.sh --full` installiert auch den Rest - die Images der Agenten, die MCP-Server des signierten Katalogs, die Toolchains ([Installieren: alles, nichts oder einen Teil](#installieren-alles-nichts-oder-einen-teil)).
  - `--full=images,toolchains` nimmt nur diese Gruppen (`images`, `mcp`, `toolchains`, `data`).
  - Zuerst zeigt es, was der Rest herunterlädt und auf der Platte belegt, und den freien Platz (`sandbox-ai install --plan`); auf einem Terminal fragt es dann einmal (`--yes`: nicht), sonst (`curl | bash`, ein Skript) tut es, was ihm gesagt wurde.
  - Es läuft als Sie, also nicht in einer `--system`-Installation; ein Fehler ist eine Zeile, nie ein Fehler der Installation: `sandbox-ai install --all` macht, was übrig ist.
  - Es lässt aus, was eine Entscheidung von Ihnen braucht: das Image des Tor Browsers, MCP-Server, die ein Geheimnis brauchen, und alles unter einer Lizenz (CodeQL, das Android SDK), außer Sie sagen `--accept-license codeql`.

**Deinstallieren.** `sandbox-ai uninstall` entfernt die Installation, aus der es läuft (Ihre eigene; eine System-Installation als root, was ein Terminal mit sudo anbietet), genau wie `install.sh --uninstall`:

- Es entfernt die installierten Versionen, Befehlslinks, den `PATH`-Block, die Tab-Vervollständigung, den Menüeintrag und den Login-Eintrag der App.
- Der Timer der Zeitpläne (`sandbox-ai schedule enable`: systemd-Benutzertimer oder LaunchAgent) wird zuerst abgeschaltet und seine Dateien entfernt (nur die, die sandbox-ai schrieb; die Zeitpläne selbst bleiben, außer mit `--purge`). Der Update-Timer (`sandbox-ai update mode`) geht genauso, mit einem geladenen Release-`download` (`update-pending`).
- Es zeigt zuerst eine Tabelle dessen, was geht, wo und wie viel Platz es belegt; dann fragt es (`y` tippen). `--dry-run` zeigt nur die Tabelle; `--yes` antwortet für ein Skript (ohne Terminal wird sonst nichts entfernt).

```bash
sandbox-ai uninstall --dry-run            # was entfernt würde, ohne etwas zu entfernen
sandbox-ai uninstall --purge              # auch die Daten von sandbox-ai und seine eigenen Podman-Images
sandbox-ai uninstall --purge --secrets    # auch die Geheimnisse und Logins (nicht wiederherstellbar)
sandbox-ai uninstall --purge --mcp-data   # auch die eigenen Ordner der MCP-Server (der Graph eines Memory-Servers): sonst bleiben sie
```

- `--purge` entfernt auch sandbox-ais eigene Daten Ihres Benutzers: behaltene Starts und ihre HOMEs, Logs und Zustand (`~/.local/state/sandbox-ai`), Kits, Plugins und andere Daten (`~/.local/share/sandbox-ai`), Einstellungen (`~/.config/sandbox-ai`), Caches, Laufverzeichnisse, die Dateien der Weboberfläche und die Podman-Images, -Volumes, -Netze und gestoppten Container, die sandbox-ai gebaut oder markiert hat (nie die eines anderen Programms).
- Secrets und Logins bleiben, außer Sie fügen `--secrets` hinzu: die Einträge des Schlüsselbunds (macOS: Keychain) und der Dateispeicher, Git- und Registry-Logins, die Logins der Agenten, VPN-Profile und -Schlüssel, der Login-Browser der App.
- Laufende Starts lehnen die Deinstallation ab (sie werden aufgelistet), außer `--stop-running` stoppt sie zuerst; ein Terminal fragt einmal, ob es sie stoppen soll.
- Nie angefasst: Ihre Workspaces und gemounteten Ordner, alles außerhalb von sandbox-ais Ordnern (einer, der einen gemounteten Ordner enthält oder ein Link anderswohin ist, bleibt und wird genannt) und andere Hosts (`sandbox-ai hosts` listet sie; dort deinstallieren).
- Eine pip- oder pipx-Installation und die Pakete (AppImage, macOS-App, `.pyz`) entfernt es nicht: schlicht sagt es wie und entfernt nichts; mit `--purge` entfernt es die Daten (eine daneben liegende install.sh-Installation bleibt) und nennt, wie das Programm selbst geht (`/pfad/python -m pip uninstall sandbox-ai-app`, `pipx uninstall sandbox-ai-app`, `rm` des Pfads von AppImage oder `.pyz` und der Links darauf); ein Terminal fragt einmal und entfernt es. Ein Git-Checkout oder ein loser Ordner: schlicht entfernt es nichts; mit `--purge` gehen die Daten ebenso, und den Ordner selbst löschen Sie, wenn Sie wollen.

- **Quelle:** `https://github.com/c0decave/sandbox-ai`, außer `--source URL` oder `SANDBOX_AI_SOURCE` nennt ein anderes Gitea-, Forgejo- oder GitHub-Repository.
- Der Installer lädt `sandbox-ai-bundle-X.Y.Z.tar.gz`, `SHA256SUMS` und `SHA256SUMS.sig`, prüft die Signatur, lehnt eine abweichende Prüfsumme ab, entpackt nur reguläre Dateien unterhalb eines Verzeichnisses und schaltet den Link `current` atomar um; die vorherige Version bleibt für ein Zurückrollen.
- **Ein privates Repository:** ein Token in `SANDBOX_AI_TOKEN`; es geht nur an den eigenen Host des Repositorys, nie über einfaches http außer an localhost. Bei GitHub hebt ein Token auch das API-Limit von 60 Anfragen pro Stunde und Adresse (der Installer sagt, wenn es erreicht ist).
- Vorhandene Dateien in den bin-Verzeichnissen, die nicht zu sandbox-ai gehören, bleiben unberührt (`--force` ersetzt sie).

**Signierte Updates.** Ein Release signiert sein `SHA256SUMS` mit einem SSH-Schlüssel (`ssh-keygen -Y sign`, `SHA256SUMS.sig`); `sandbox/release-signers` im installierten Baum listet die Schlüssel, denen es vertraut.

- Sobald diese Datei einen Schlüssel listet, wird ein Update nur mit einer gültigen Signatur eines davon installiert, mit `ssh-keygen` (OpenSSH 8.1 oder neuer) geprüft, bevor etwas entpackt wird. Abgelehnt: ein unsigniertes Release, eine Signatur eines anderen Schlüssels oder für einen anderen Zweck, ein verändertes `SHA256SUMS`.
- Ein Release kann die Schlüssel nur ändern (Rotation), wenn ein jetzt vertrauter Schlüssel es signierte.
- Eine Erstinstallation vertraut den Schlüsseln, die mit `install.sh` kamen (Trust on first use): Vergleichen Sie den Fingerabdruck, den `sandbox-ai version --verbose` zeigt, mit dem, den das Projekt veröffentlicht (`SHA256:4Of0GsID4w0KNilg2VbymVRcyopNJbbq7K1P1qXg+Ug`).
- Releases älter als die installierte Version werden abgelehnt; ein älteres „neuestes“ Release als ein früher gesehenes wird angemerkt.

| Option | Wirkung |
|---|---|
| `--allow-downgrade` | ein Release installieren, das älter als das installierte ist |
| `--allow-unsigned` | ein Release ohne gültige Signatur installieren, mit deutlicher Warnung; die vertrauten Schlüssel ändern kann es trotzdem nicht |
| `--from BUNDLE.tar.gz --verify` | ein heruntergeladenes Bundle gegen die `SHA256SUMS` und `SHA256SUMS.sig` daneben prüfen |

Ein Administrator kann Signaturen mit `"require_signed_updates": true` in
`/etc/sandbox-ai/policy.json` verlangen ([Richtlinie](security.md#richtlinie-des-administrators)):
`--allow-unsigned` und `--from VERZEICHNIS` werden abgelehnt, `--from BUNDLE`
wird immer geprüft, und eine Installation, die keinem Schlüssel vertraut, kann
nicht aktualisieren. Schlüssel, Rotation, Widerruf und die Grenzen stehen in
[RELEASING.md](../../../RELEASING.md#signed-releases).

**Update-Modus.** Eine Einstellung, `sandbox-ai update mode` (als `update_mode` in `~/.config/sandbox-ai/defaults.json` gehalten; App: Einstellungen > Updates; Weboberfläche: die Seite Doctor; ein anderer Host: `sandbox-ai hosts update NAME --mode MODE`), bestimmt, was eine Installation von selbst mit neuen Releases tut:

| Modus | Macht |
|---|---|
| `off` | nichts wird geprüft, außer auf Anfrage (`sandbox-ai update --check`, Auf Updates prüfen der App) |
| `notify` (die Vorgabe) | eine Prüfung am Tag; ein neueres, von einem vertrauten Schlüssel signiertes Release wird angekündigt: eine Desktop-Benachrichtigung, die Statuszeile der App (mit Jetzt aktualisieren…, wo sich die Kopie selbst ersetzt), eine Benachrichtigung in der App je Version, eine Zeile auf der Kommandozeile (höchstens einmal am Tag, auf der Standardfehlerausgabe, nie mit `--json` oder in einer Pipe) und das Ereignis `update` der Notify-Kanäle. Die App fragt stündlich, ob die Tagesprüfung fällig ist. Ein neueres Release, das kein vertrauter Schlüssel signierte, wird nicht angeboten, und die Statuszeile sagt warum; eine fehlgeschlagene Prüfung sagt warum auf der Seite System und in Einstellungen > Updates (offline, GitHubs Rate-Limit) |
| `download` | lädt es auch herunter und prüft es vollständig (`SHA256SUMS` und seine Signatur durch einen vertrauten Schlüssel; `install.sh --fetch`): `sandbox-ai update --apply` oder Jetzt installieren der App installiert es, vorher wird nichts umgeschaltet |
| `auto` | installiert es auch, in seinem Fenster (`--at HH:MM[-HH:MM]`, Vorgabe `03:00-05:00` Ortszeit) und nur, solange keine Sandbox, Sitzung, kein MCP-Server und kein geplanter Lauf dieser Installation läuft oder binnen der Stunde fällig ist (ein pausierter oder behaltener ist in Ordnung); sonst wartet es auf das nächste Fenster und sagt es. Danach nennt eine Benachrichtigung die alte und die neue Version und die Release-Notes |

```bash
sandbox-ai update mode                        # der Modus, die letzte Prüfung und ihr Ergebnis, die nächste Prüfung
sandbox-ai update mode auto --at 02:00-04:00  # neue signierte Releases nachts installieren
sandbox-ai update --apply                     # installieren, was download geholt hat (vorher erneut geprüft)
sandbox-ai update --install                   # das neueste signierte Release jetzt laden, prüfen, installieren
sandbox-ai update --rollback                  # zurück zur vorher behaltenen Version (die letzten 2 bleiben)
sandbox-ai update mode off                    # nie von selbst nachsehen (der Timer bleibt für die täglichen Auffrischungen, außer packages_sync und images_refresh sind aus)
sandbox-ai defaults set images_refresh off    # die benutzten Images nur auf Ihr Wort neu bauen
```

Nie ein Downgrade, nie unsigniert, nie an `require_signed_updates` vorbei: Ein Update nimmt nur den signierten Weg (`install.sh --fetch`, dann `install.sh --from BUNDLE --verify`), führt keinen Code aus einem Workspace aus, und die Prüfung spricht nur mit der Release-Quelle (`--source URL`, sonst `SANDBOX_AI_SOURCE`, sonst GitHub).

- `--apply` und `--rollback` lehnen ab, solange etwas dieser Installation läuft (sie nennen es; `--while-running` macht trotzdem weiter: Was läuft, läuft mit der Version weiter, mit der es startete). Eine Version, von der zurückgerollt wurde, nehmen `download` oder `auto` nicht wieder.
- **Der Update-Timer:** `update mode` legt einen Timer neben dem der Zeitpläne an, dieselbe Maschinerie: ein systemd-Benutzertimer oder ein LaunchAgent (`sandbox-ai-update`, alle 15 Minuten, als Sie; nie root für Ihre Installation), der `sandbox-ai update --scheduled` ausführt. `sandbox-ai uninstall` entfernt ihn; `sandbox-ai doctor` meldet ihn.
  - **Derselbe Timer-Lauf frischt die Kopie der bekannt bösartigen Pakete des Paketwächters einmal am Tag auf:** Die Einstellung `packages_sync`, `daily` (Vorgabe) oder `off`, gilt, welcher Update-Modus auch gesetzt ist.
  - **Er baut auch die benutzten Images neu, sobald sie veraltet sind:** die Einstellung `images_refresh`, `daily` (Vorgabe) oder `off` (auch in `sandbox-ai update mode`, in der App unter Einstellungen > Updates, im Web auf der Doctor-Seite).
    - Nur die Agent-Images, Varianten und das Image von ARTEX, die ein aufbewahrter oder laufender Start nutzt und die `sandbox-ai outdated` nennt (Build-Hash, Erweiterung, Basis); nie `build all`, nie `--newest`, im geprüften Release.
    - Höchstens einmal am Tag je Image, nie während es gerade gebaut wird; jeder Schritt in `~/.local/state/sandbox-ai/image-refresh.log`.
    - Ein gescheiterter Build lässt das alte Image stehen und wird einmal gesagt; `doctor`, `outdated`, die App und das Web zeigen ihn.
    - Das ersetzte Image behält den Namen `IMAGE:previous`, bis das neue einmal gestartet ist (`podman tag localhost/codex-sandbox:previous localhost/codex-sandbox:latest` holt es zurück); danach wird es entfernt, sobald kein Container es mehr nutzt - nie eines, das ein Container oder Pod nutzt.
    - Nie mit `SANDBOX_AI_NO_AUTO_BUILD=1` (eine Testkopie, nichts gebaut oder entfernt); ein Start mit `--image` oder `--offline` stößt keinen Neubau an.
    - Eine laufende Sitzung behält ihr Image bis zu ihrem Neustart: `sandbox-ai list` sagt „runs on an older image“ (`older_image` in `--json`), App und Web haben **Damit neu starten**.
  - `update mode off` beendet das Nachsehen nach Releases; der Timer bleibt für diese Auffrischungen, außer `packages_sync` und `images_refresh` sind aus.
  - Ohne Timer (`notify` nie gesetzt) laufen die Tagesprüfung und diese Auffrischungen, wenn sandbox-ai in einem Terminal benutzt wird oder die App startet.
- `download` und `auto` sind für eine Kopie, die sich selbst ersetzt: eine eigene Installation von `install.sh`, das `.pyz`, das AppImage, die macOS-App und eine pip- oder pipx-Installation, jeweils in einem Ordner, den Sie schreiben dürfen (ihr Timer führt die Datei des Pakets selbst aus).
- Ein Git-Checkout und eine Kopie, die Sie nicht schreiben können, erhalten `notify`, das den Befehl nennt, der sie aktualisiert (`git pull` und `./install.sh --from .`, `sudo -H ... update`; von PyPI: `pipx upgrade sandbox-ai-app`). Eine Systeminstallation ist Sache von root (`sudo sandbox-ai update`) und erhält `notify` für jeden Benutzer.
- Releases markieren keine Vorabversionen (jedes veröffentlichte Release ist stabil): Es gibt keinen Kanal zu wählen.

### Was läuft: MCP-Server, Toolchains, Images (`sandbox-ai outdated`)

Das eigene Update von sandbox-ai ist das eine; was es laufen lässt, hat eigene Updates. `sandbox-ai outdated` zeigt
sie in einer Übersicht, nach dem, was die Kataloge beim letzten Lesen gepinnt haben (kein Netz; `--refresh` liest
sie jetzt, jede Signatur geprüft; `--json` für Programme):

| Art | Veraltet, wenn | Genommen mit |
|---|---|---|
| MCP-Server | sein signierter Katalog ein neueres Image (oder rootfs) pinnt, als Ihre Definition laufen lässt | `sandbox-ai mcp update NAME` |
| ältere Instanz | eine Instanz noch das Image von vor ihrem Update laufen lässt | `sandbox-ai mcp restart NAME` |
| Toolchain | der Katalog eine neuere Version einer installierten Linie hat (`jdk` 17.0.20 -> 17.0.21) oder Ihre neu gebaut hat (ein Rezept änderte sich) | `sandbox-ai toolchain update NAME@LINIE` |
| Image | ein Agent-Image aus einem anderen Containerfile von sandbox-ai gebaut wurde als dem dieser Version (Basis, gepinnte Werkzeuge oder Wächter änderten sich; das Label `sandbox-ai.build-hash`), oder dessen Erweiterung oder Basis sich seitdem änderte | `sandbox-ai build AGENT` |
| Burp-Erweiterung | das Jar, das Ihr Burp geladen hat, vom Image vor dem Update des Servers ist | `sandbox-ai mcp burp extension` |

`sandbox-ai outdated --update` nimmt alles auf einmal (vorher gefragt, `--yes` für Skripte; `--restart` startet die
laufenden Instanzen der aktualisierten Server und die Sitzungen auf einem neu gebauten Image neu) und baut jedes
aufgeführte Image neu, eines nach dem anderen (je einige Minuten; eine laufende Sitzung behält ihr Image und wird
genannt, ein Terminal fragt einmal, ob sie neu starten; `--no-images` lässt die Images aus). Danach liest es die Liste
erneut. Im Terminal fragt `sandbox-ai outdated` am Ende, ob es sie jetzt nehmen soll, und zuerst, ob es nie gelesene
Kataloge lesen soll. `--only mcp,toolchain,image` nimmt nur diese Arten; `--hosts HOST[,HOST|all]` listet und aktualisiert auch
andere Hosts (jeder über `hosts run`, einmal für alle gefragt; einem zu alten Host wird zuerst sein Update angeboten).
Alle aktualisieren… in der App (Einstellungen > Updates, darüber ein Host gewählt; auf der Seite Hosts Aktualisieren,
was dort läuft…, auf der Seite Images Veraltete neu bauen (N)…) und in der Weboberfläche (Seite Doctor; Hosts, Images)
tun dasselbe und zeigen den Fortschritt jedes Images (Image 3 von 14) und das Gescheiterte zuerst. Es läuft immer nur
ein Update: ein zweites folgt dem laufenden und nimmt danach, was übrig ist. App und Weboberfläche lassen es im
Hintergrund laufen (`--background`): Fenster oder Terminal schließen beendet es nie, die Zeile des Hosts sagt, was es
gerade tut, und wieder geöffnet zeigt es sich (`outdated --follow`; Abbrechen: `outdated --stop`). Zwei Einstellungen
entscheiden, was von selbst geschieht, `mcp_update_mode` und `toolchain_update_mode` in Ihren Defaults
(`sandbox-ai defaults set mcp_update_mode auto`; die App: Einstellungen > Updates; die Weboberfläche: die Seite
Doctor):

| Modus | Tut |
|---|---|
| `off` | nichts wird gelesen oder gesagt, außer auf Nachfrage |
| `notify` (Voreinstellung) | eine Desktop-Benachrichtigung je neuer Version, die Statuszeile der App, `sandbox-ai doctor` |
| `ask` | dasselbe und die Frage "jetzt aktualisieren?" - im Terminal (`outdated --check`) und in der App |
| `auto` | im Update-Fenster genommen (`update_window`, voreingestellt `03:00-05:00`), wenn nichts es nutzt: ein MCP-Server, sobald keine seiner Instanzen läuft (sein letzter Start endete), eine Toolchain neben der alten Version, die entfernt wird, sobald keine Sandbox sie eingehängt hat. Nie in den Sicherheitsmodi high und paranoid, nie unsigniert, nie bei schlechter Signatur; ein Image nur vom Update-Timer (`images_refresh`) |

Es zählt nur, was die signierten Kataloge pinnen, wie bei `mcp update` und `toolchain add`: Ein Eintrag, dessen
Signatur nicht stimmt, wird nie angeboten, einer eines unsignierten Katalogs nur für das, was unsigniert hinzugefügt
wurde (`--unsigned`, von Hand, nie in high und paranoid). Die Prüfung läuft von selbst, während die App läuft (die
Kataloge höchstens alle 6 Stunden gelesen), mit dem Update-Timer von `sandbox-ai update mode` oder aus Ihrem eigenen
cron- oder systemd-Timer: `sandbox-ai outdated --check` (liest die Kataloge, wenn 6 Stunden um sind, dann Hinweis,
Frage oder Update je Modus). `sandbox-ai version --verbose` nennt die letzte Zahl (`outdated: N`), `sandbox-ai hosts
list` zeigt sie je Host, `sandbox-ai hosts run HOST -- outdated` listet die eines Hosts.

```bash
sandbox-ai outdated                          # was ein Update hat (wie die Kataloge zuletzt gelesen wurden)
sandbox-ai outdated --refresh                # vorher die Kataloge jetzt lesen
sandbox-ai outdated --update                 # alles nehmen, die aufgeführten Images neu gebaut (vorher gefragt)
sandbox-ai outdated --update --hosts all     # hier und auf jedem Host von sandbox-ai hosts (einmal gefragt)
sandbox-ai outdated --update --only image    # nur die veralteten Images
sandbox-ai outdated --follow                 # das Update, das hier gerade läuft (eines anderen Terminals, der App)
sandbox-ai update --all                      # auch sandbox-ai, die genutzten Images neu gebaut, Sitzungen neu gestartet
sandbox-ai defaults set mcp_update_mode auto # MCP-Server nachts aktualisiert, sobald keine Instanz läuft
0 */6 * * *  sandbox-ai outdated --check     # (crontab) die Prüfung im Hintergrund ohne die App
```

## Der Befehl sandbox-ai

`sandbox-ai` bündelt alle Werkzeuge. Die älteren Einzelbefehle
(`claude-sandbox`, `codex-sandbox`, `opencode-sandbox`, `sandbox-session`,
`sandbox-mcp`, `sandbox-wizard`, `sandbox-build-image`), seit 0.1.30 veraltet,
sind **entfernt**: Stattdessen `sandbox-ai claude`, `sandbox-ai codex`, `sandbox-ai opencode`, `sandbox-ai
session` (oder `list`, `attach`, `pause`, `resume`, `stop`, `delete`),
`sandbox-ai mcp`, `sandbox-ai wizard` und `sandbox-ai build`. Ein Update mit
`install.sh` entfernt ihre Links aus einer früheren Installation.

`sandbox-ai --help` listet jeden Befehl in einer kurzen Zeile, in Gruppen wie
`docker --help`: die Agenten, die häufigen Befehle, die Verwaltungsbefehle
(die mit Unterbefehlen: `net`, `llm`, `mcp` ...) und die übrigen.
`sandbox-ai BEFEHL --help` zeigt die Syntax eines Befehls; die Hilfe eines
Verwaltungsbefehls listet seine Unterbefehle wie `docker network --help`, und
`sandbox-ai net allow --help` die Optionen eines davon, so wie
`docker run --help`: `Usage:  sandbox-ai net allow [OPTIONS] [RUN]`, eine
Zeile Beschreibung, jede Option in einer Zeile mit ihrem Wert einmal
(`-A, --allow-host HOST`), die Optionen eines Agentenstarts nach Themen
(Workspace and files, Network, VPN and Tor, Agent, Model server, MCP servers
and helpers, Hardware and limits ...), am Ende einige Beispiele und wo die
übrigen Befehle stehen. Jede Hilfeseite bleibt in 100 Spalten.

**Tab-Vervollständigung** für bash, zsh und fish ergänzt jeden Befehl,
Unterbefehl und jede Option, die Werte von Optionen (`--mode`, `--telemetry`,
`--backend` …) und die Namen, die Sie haben: Starts (`attach`, `shell`, `stop`, `resume`),
laufende Sandboxen (`net`, `devices`, `canaries`), MCP-Server, LLM-Server,
VPN-Profile und Kits; Pfade ergänzt die Shell. `install.sh` richtet sie für
alle drei ein (die Skripte in `~/.local/share/bash-completion/completions/`,
`~/.local/share/zsh/site-functions/` und `~/.config/fish/completions/`, dazu die
Zeilen, die bash und zsh im Block der `~/.bashrc`/`~/.zshrc` brauchen); eine
Systeminstallation (`--system`) legt sie unter `PREFIX/share` ab
(`bash-completion/completions`, `zsh/site-functions`, `fish/vendor_completions.d`),
wo die Shells aller Benutzer suchen. `sandbox-ai update` schreibt sie neu (auch
wenn nichts Neueres kam) und setzt einen von Hand entfernten Block wieder ein.
Von Hand: `sandbox-ai completion install` (mit einem markierten Block in
`~/.bashrc` und `~/.zshrc`, der sie lädt; `--no-rc`: ohne), oder
`sandbox-ai completion bash|zsh|fish` für das Skript selbst. Ein Programm kann
eine schon laufende Shell nicht ändern: das Ende einer Installation, eines
Updates und von `completion install` nennt die Zeile für ein schon offenes
Terminal (`source ~/.bashrc`, oder die Datei der Vervollständigung); neue
Terminals haben sie. Die Vorschläge kommen aus den Parsern der Befehle selbst
und passen so immer zur installierten Version; außer den Namen oben kennen sie
Bridges (`bridge show|revoke|resume`, eine Seite von `bridge add`: ein Start
oder `HOST:`), Identitäten, Git-Logins, Web-Benutzer, die Schlüssel von
`defaults`, die Modi von `net cut`, die Läufe von `workspace` und `devices`, die
Agenten und Varianten von `images`, die Modelle, die `llm profiles` kennt, und
`--color`/`--no-color`/`--debug` nach jedem Befehl. Ein Test geht jeden Parser jedes
Befehls durch und verlangt für jedes Argument und jeden Optionswert eine
Vervollständigung oder einen Grund, warum es keine geben kann (eine Größe, eine
Adresse, ein eigener Text; Secrets werden nie gelistet, ein Tab darf den
Schlüsselbund nicht entsperren).

| Befehl | Ältere Form | Macht |
|---|---|---|
| `sandbox-ai claude\|codex\|opencode\|opencode2\|hermes\|dsh\|qwen\|goose\|openhands\|nanobot\|letta\|pi\|omp\|vibe\|zcode [Optionen] [-- Argumente]` | | einen Agenten starten; mit `--session NAME` einer Sitzung, die schon läuft, in einem Terminal: mit ihr verbinden |
| `sandbox-ai list [--stopped] [--mcp] [--all] [--flat] [--no-color] [--json]` | `sandbox-ai ps` | was läuft, wie `docker ps`: die Starts, die laufen, pausiert oder verwaist sind, jeder mit seinen Helfern darunter ([jeder Start](sessions.md#jeder-start-namen-lösen-aufbewahren-fortsetzen)) |
| `sandbox-ai list --history NAME [--json]`, `sandbox-ai rename ALT [NEU]` | | was mit einem Start geschah (Start, Ende mit Status, Pause, Fortsetzen, Stopp, Wiedergeburt, Umbenennung); einem Start einen anderen Namen geben, ohne NEU einen frischen Codenamen (seine Run-ID bleibt) |
| `sandbox-ai list --json --watch [--since STAMP] [--timeout SEKUNDEN]` | | Long Poll: wartet (höchstens 25 s), bis sich die Starts oder ihre Zustände von STAMP unterscheiden, und gibt dann `{"stamp", "entries"}` aus (die Einträge sind, was `list --json` ausgibt); so fragt die App einen anderen Host: ein SSH-Befehl je Änderung statt alle 10 s |
| `sandbox-ai help [BEFEHL]` | | die Befehle mit dem, was jeder tut; mit BEFEHL dessen Hilfe (dasselbe wie `sandbox-ai BEFEHL --help`) |
| `sandbox-ai attach\|pause\|resume\|stop\|delete NAME` | `sandbox-ai session …` | jeden Start per Name oder Run-ID: dieses Terminal verbinden (lösen mit Ctrl-b d oder durch Schließen; auf eine Sitzung, die noch startet, wird gewartet), einfrieren und auftauen, beenden, einen gestoppten samt HOME entfernen |
| `sandbox-ai shell NAME [-n] [-- BEFEHL ...]` | | eine eigene Shell in einem laufenden Start (einem in tmux), oder BEFEHL dort ausgeführt und sein Exit-Status weitergegeben ([eine Shell im Start](sessions.md#eine-shell-in-einem-laufenden-start)) |
| `sandbox-ai stop --all [--yes] [--wait SEKUNDEN]` | | jeden Start von Ihnen auf diesem Host, der läuft, pausiert oder verwaist ist (Sitzungen, Läufe, Aufgaben; nicht die MCP-Server), einen nach dem anderen, zuerst mit der Liste gefragt; am Ende eine Zusammenfassung, Exit-Status 1, wenn einer nicht stoppte |
| `sandbox-ai stop NAME [--keep\|--no-keep]`, `sandbox-ai keep NAME [--json] [--yes [--only ID]... [--all]]`, `sandbox-ai keep NAME --last-run`, `sandbox-ai resume NAME [--again\|--again-only ID\|--no-again]` | | bevor ein Start endet: was er während seines Laufs bekam und seiner Projektdatei fehlt (erlaubte Hosts, Workspaces, Geräte, MCP-Server, Kits, Toolchains, Agenten, Limits), gefragt oder gespeichert, wie `keep_at_stop` es sagt ([Speichern, was ein Lauf bekam](network.md#speichern-was-ein-lauf-bekam-wenn-er-endet)) |
| `sandbox-ai resume NAME [--restart] --workspace DIR` / `--mount QUELLE:ZIEL[:ro\|rw]` | | einen aufbewahrten Start (neu) mit einem weiteren Workspace oder Mount starten (ein Mount ohne `:rw` ist schreibgeschützt) |
| `sandbox-ai resume NAME [--restart] [OPTIONEN] [--drop-option OPTION[=WERT]]` | | einen aufbewahrten Start (neu) mit anderen Starter-Optionen starten (`--gui`, `--cpus 4`, `--allow-host H` ...) ([jeder Start](sessions.md#jeder-start-namen-lösen-aufbewahren-fortsetzen)) |
| `sandbox-ai resume NAME [--restart] --last-config` | | ihn einmal mit seiner Projektdatei starten, wie sein letzter Start sie las: seine Datei änderte sich seitdem (durch seinen Agenten?) und ist nicht vertraut ([eine laufende Sandbox behält ihre Projektdatei](sessions.md#projektkonfiguration-und-wizard)) |
| `sandbox-ai resume NAME --review-home [--json]` | | was sich in den Startdateien eines aufbewahrten HOME (Shell, Git, SSH, Einstellungen, Hooks, Plugins des Agenten) seit seinem letzten Start geändert hat; startet nichts ([jeder Start](sessions.md#jeder-start-namen-lösen-aufbewahren-fortsetzen)) |
| `sandbox-ai resume NAME --restore-home [--path PFAD] [--yes] [--json]` | | den Text, den diese Dateien beim letzten Start hatten, wie aufgezeichnet zurücklegen (kleine Textdateien, nie Schlüssel oder Tokens); je Datei gefragt oder `--yes`; startet nichts |
| `sandbox-ai gc [--older-than TAGE] [--logs-older-than TAGE] [--caches] [--images[=unnamed\|old\|prune]] [--no-compact] [--dry-run] [--json]` | | Reste entfernen und die Logs beendeter Läufe komprimieren; mit TAGE auch die gestoppten aufbewahrten Starts, die so lange unbenutzt sind, samt HOME (ohne keep_days: 90 Tage, vorher angekündigt); `--logs-older-than` die Log-Ordner, die so lange nicht geschrieben wurden; `--caches` die Download-Caches in ihren HOMEs ([Speicherplatz](sessions.md#speicherplatz-was-sandbox-ai-aufbewahrt-und-gc)) |
| `sandbox-ai gc --usage [--no-color] [--json]` | | wie groß jeder Teil dessen ist, was sandbox-ai hier aufbewahrt, die größten Posten, und was gc freigäbe |
| `sandbox-ai gc --usage --detail [NAME] [--json]` | | was in den aufbewahrten HOMEs groß ist, nach Art (Download-Caches, Werkzeugketten, Agentenzustand, Build-Ausgaben, die Arbeit des Agenten); NAME: ein HOME im Detail |
| `sandbox-ai gc --build-output \| --toolchains \| --transcripts TAGE [--home NAME] [--yes]` | | auch das aus den gestoppten aufbewahrten HOMEs entfernen: Build-Ausgaben und Temporäres, Werkzeugketten, Transkripte älter als TAGE (nie das neueste); zuerst aufgelistet und gefragt |
| `sandbox-ai gc --pack [--older-than TAGE] [--home NAME] [--yes]`, `gc --unpack NAME` | | gestoppte aufbewahrte HOMEs in je ein Archiv packen (geprüft, bevor das HOME geht; beim Fortsetzen wieder entpackt) |
| `sandbox-ai gc --compact-transcripts TAGE [--home NAME] [--yes]` | | die Transkripte der Agenten, älter als TAGE, an Ort und Stelle komprimieren (nie das neueste; geprüft; sicher, während ein Start läuft) |
| `sandbox-ai gc --check [--home NAME] [--dry-run] [--json]` | | die Speicher-Prüfung: Regeln angewendet, ein Plan dessen, was frei werden könnte (Befehl, sicher beim Laufen), das Wachstum jedes Starts |
| `sandbox-ai gc --only --caches \| --build-output \| --compact-transcripts TAGE ... [--home NAME]` | | das und nichts sonst (was der Plan der Prüfung ausführt) |
| `sandbox-ai checkpoint RUN [--label TEXT] [--json]` | | ein Sicherungspunkt der Workspaces eines Starts, jetzt (einer entsteht, wenn ein Start beginnt); [Sicherungspunkte](workspace.md#sicherungspunkte-rueckgaengig-machen-was-ein-agent-getan-hat) |
| `sandbox-ai checkpoint restore RUN\|ID [--path P] [--dry-run] [--yes] [--json]` | | die Workspaces auf den Stand zurücksetzen, mit dem der letzte Start von RUN begann (oder den Sicherungspunkt ID): was sich ändert, wird gezeigt und erfragt; zuerst wird ein Sicherungspunkt des jetzigen Stands angelegt |
| `sandbox-ai checkpoint list [RUN] [--project DIR] [--json]`, `checkpoint show ID [--files] [--json]`, `checkpoint diff ID [ID2] [--path P] [--json]`, `checkpoint delete ID... [--yes]` | | die Sicherungspunkte, einer im Detail, was sich seit einem geändert hat, sie entfernen |
| `sandbox-ai session …` | | dasselbe für Sitzungen, in der älteren Form |
| `sandbox-ai session status NAME [--json]` | | was es unter dem Namen einer Sitzung gerade gibt: ihr Agent, ihr Zustand, ob ihr Supervisor läuft, wie weit ihr Terminal ist (`ready`, `starting`, `missing`, `ended`), ob ihr Relay antwortet und Podman ihren Pod listet, ob ihr HOME ein Login hält - worauf ein Start unter diesem Namen träfe |
| `sandbox-ai session options NAME [--drop-option OPTION[=WERT]]... [--dry-run] [--json]` | | die gespeicherten Optionen einer Sitzung (Langformen; was ihre Projektdatei setzt, ist nicht darunter) |
| `sandbox-ai session copy\|move NAME HOST [--as NAME] [--map LOKAL=REMOTE] [--with-workspace] [--no-checkpoints] [--include-secrets] [--grant-approvals] [--yes] [--check] [--replace] [--config-only] [--include-caches] [--via-file] [--progress none\|text\|json]` | | eine Sitzung mit ihrem Zustand (HOME, Gespräch des Agenten, Gedächtnis, Checkpoints, Freigaben) auf einen anderen Host, dort fortgesetzt (move: danach hier gestoppt); `--config-only`: nur ihre Konfiguration ([Eine Sitzung auf einen anderen Host](hosts.md#eine-sitzung-auf-einen-anderen-host)) |
| `sandbox-ai session import DATEI\|- [--as NAME] [--map LOKAL=REMOTE] [--no-workspace] [--check] [--replace] [--grant-approvals] [--yes] [--json] [--progress MODUS] [--expect-bytes N] [--expect-workspace-bytes N]`, `session duplicate NAME NEU [--with-workspace] [--map ...] [--no-checkpoints] [--include-caches] [--include-secrets] [--grant-approvals] [--yes] [--json] [--progress MODUS]` | | ein Archiv von `session export` (als nicht vertrauenswürdige Eingabe geprüft) als Sitzung zum Fortsetzen; eine zweite Sitzung hier aus dem Zustand einer Sitzung; [Eine Sitzung als Archiv](hosts.md#eine-sitzung-als-archiv) |
| `sandbox-ai session new-from NAME [--name NEU] [--without-workspaces \| --workspace VERZ ...] [--start] [--json] [--host HOST]`, `session preset NAME --as PRESET_ID [--title T] [--description D] [--category ID] [--without-workspaces] [--replace] [--json] [--host HOST]` | | eine neue Sandbox mit den Einstellungen einer Sitzung (eigenes HOME und Gespräch; nicht `duplicate`), mit ihren Code-Workspaces oder ohne, als ihre Start-Kommandozeile ausgegeben (`--start` startet sie) ([Eine neue Sandbox oder ein Preset aus einer Sitzung](hosts.md#eine-neue-sandbox-aus-einer-sitzung)) |
| `sandbox-ai session memory NAME [--file F \| --all] [--from auto\|home\|store] [--raw] [--show-secret] [--hide-secrets] [--json] [--host HOST]` | | das Gedächtnis des Agenten eines Starts: seine Gedächtnisdatei und sein Auto-Gedächtnis - die lebende Kopie, solange er läuft, sonst was in den Gedächtnisspeicher des Projekts zurückging; [Gedächtnis und Dateien einer Sitzung](hosts.md#gedaechtnis-und-dateien-einer-sitzung) |
| `sandbox-ai session files NAME [--file F [--full]] [--raw] [--show-secret] [--hide-secrets] [--json] [--host HOST]`, `session files NAME --search MUSTER [--text TEXT] [--case]`, `session export NAME AUS [--with-workspace] [--no-checkpoints] [--include-caches] [--include-secrets [--yes]] [--json] [--progress MODUS] [--host HOST]` | | die Sitzungsdateien der Agenten in seinem HOME, eine als Gespräch gezeigt (Logins und Schlüssel gelistet und markiert, mit `--show-secret` gezeigt); der Start mit seinem Zustand als ein tar.gz mit Manifest (Logins und Schlüssel ausgelassen und genannt, außer mit `--include-secrets`) |
| `sandbox-ai board export (--session NAME \| --board DATEI\|NAME\|-) AUS [--images] [--host HOST]` | | eine Sitzung (laufend oder nicht) oder ein Board als eine eigenständige Datei: nie der Wert eines Geheimnisses; [Ein Board oder eine Sitzung als eine Datei](hosts.md#ein-board-oder-eine-sitzung-als-eine-datei) |
| `sandbox-ai board import DATEI [--check] [--as NAME] [--map ALT=NEU] [--value NAME=WERT] [--rename ART:ALT=NEU] [--replace ART:NAME] [--images] [--pull] [--yes] [--host HOST]` | | eine solche Datei übernommen: zuerst ihr Plan, dann ihre Teile geschrieben und das Board behalten (im Terminal wird danach nach seinem Start gefragt); `board list`, `board show NAME [--check]`, `board delete NAME` |
| `sandbox-ai schedule add NAME (--every SPEC \| --at ZEIT \| --cron SPEC) [--on-push REPO] [--prompt TEXT] ... -- AGENT [OPTIONEN]` | | ein Agent nach Zeitplan oder auf ein Ereignis hin gestartet, mit einem Bericht jedes Laufs; `schedule list\|show\|history\|report\|pause\|resume\|run-now\|remove`, `schedule enable\|disable` (der Timer des Benutzers); [Geplante Läufe](observe.md#geplante-läufe) |
| `sandbox-ai mcp list\|catalog\|add\|set\|show\|check\|update\|restart\|start\|stop\|attach\|detach\|copy\|export\|import …` | | MCP-Server in eigenen Sandboxen: aus den Katalogen oder Ihre eigenen, geprüft, aktualisiert, an einen laufenden Start gehängt ([Lokale MCP-Server](mcp.md#lokale-mcp-server)) |
| `sandbox-ai bridge add\|list\|show\|revoke\|resume …` | | eine laufende Sitzung eine andere erreichen lassen (message, ask, files, watch); [eine Brücke zwischen zwei laufenden Sitzungen](mcp.md#eine-brücke-zwischen-zwei-laufenden-sitzungen) |
| `sandbox-ai wizard [new\|edit\|trust\|forget\|models] …` | | Projekt einrichten, bearbeiten und vertrauen |
| `sandbox-ai login claude\|codex\|opencode\|hermes\|qwen\|pi` | | in einer Sandbox anmelden; das Login gilt für alle Sandboxen dieses Agenten ([Login-Speicher](workspace.md#login-speicher-für-sandboxen)) |
| `sandbox-ai login --status [--json] [--host HOST]`, `sandbox-ai login AGENT --logout` | | welches Login die Sandboxen jedes Agenten bekommen (`--json`: je Agent `where` - store oder host -, `problem` - missing, expired oder keines -, die Datei); gespeichertes Login vergessen |
| `sandbox-ai login --status --sessions [--json] [--host HOST]`, `sandbox-ai login AGENT --from-session NAME [--yes] [--replace] [--dry-run] [--expect FINGERPRINT] [--json] [--host HOST]`, `sandbox-ai login give LAUF [AGENT] [--from-session NAME] [--setup-token] [--yes] [--restart] [--dry-run] [--expect FINGERPRINT] [--json] [--host HOST]`, `sandbox-ai login claude --setup-token [--from-secret NAME \| --make] [--logout] [--host HOST]` | | welches Login jede laufende oder behaltene Sitzung nutzt (nie ein Token, ein Fingerabdruck); das Login einer Sitzung als zentrales Login importiert, sein Konto gezeigt und vorher gefragt ([Logins der Sitzungen](workspace.md#logins-der-sitzungen-aus-einer-sitzung-in-den-login-speicher-oder-einen-neuen-start)) |
| `sandbox-ai plugins claude\|codex\|opencode2\|all [--update] [--marketplaces-only]`, `sandbox-ai plugins --status`, `sandbox-ai plugins marketplaces [MARKTPLATZ] [--agent A] [--json]`, `sandbox-ai plugins claude -- ARGS`, `sandbox-ai plugins claude\|codex\|opencode2 trust-hooks PLUGIN` | | die Plugins installieren, die die Kits für Claude, Codex oder OpenCode 2 deklarieren (ein Speicher) ([Plugins](workspace.md#kits-projekt-memory-und-plugins)) |
| `sandbox-ai kits [list\|show\|new\|add-skill\|new-skill\|add-plugin\|enable-plugin\|disable-plugin\|add-marketplace\|remove-marketplace\|import-marketplace\|remove-skill\|remove-plugin\|add-hook\|remove-hook\|trust-hooks\|host-list\|host-show\|host-import\|delete] …` | | jedes Kit und was es bringt (`--json` für Programme); Kits anlegen, Skills kopieren oder schreiben, Plugins und Marktplätze deklarieren, ein- und ausschalten, Hooks hinzufügen und bestätigen ([Kits](workspace.md#kits-verwalten-sandbox-ai-kits), [Hooks in Kits](workspace.md#hooks-in-kits)) |
| `sandbox-ai build [--pin V] [--extension-only] AGENT\|all\|VARIANTE\|NAME@AGENT`, `sandbox-ai build --variant NAME`, `sandbox-ai build team [--with AGENT,...]\|cairn\|artex\|vpn\|tor\|browser\|torbrowser` | | die Images und ihre Erweiterungen bauen ([Erweiterungen](#erweiterungen-und-varianten)), das Team-Image für `--with` ([Andere Agenten in derselben Sandbox](mcp.md#andere-agenten-in-derselben-sandbox)), Cairns, ARTEXs ([ARTEX](start.md#artex-eine-ki-pentest-plattform-neben-dem-agenten)), den VPN-Container ([VPN](network.md#vpn)), den Tor-Container ([Tor](network.md#tor)) oder den eigenen Browser der Sandbox |
| `sandbox-ai install [--list] [--plan] [--all] [--groups G] [--only N] [--skip N] [--accept-license N] [--progress json] [ITEM...] [--dry-run] [--json]` | | Agenten-Images, MCP-Server, Toolchains und was ein Preset braucht: alles, nichts oder einen Teil ([Installieren](#installieren-alles-nichts-oder-einen-teil)) |
| `sandbox-ai doctor [--backend podman\|bwrap\|both] [--plain] [--no-color] [--json] [--fix]` | | eine Tabelle nach Abschnitt (System, Engine, Agenten, Projekt), im Terminal farbig (`--no-color` oder `NO_COLOR` ohne; `--plain` eine Zeile je Prüfung). Zuerst sandbox-ai selbst (Version, wo und wie installiert, sein Python; in `--json` der erste Eintrag `"id": "sandbox-ai-version"`), dann der Host: Benutzer, Python, User-Namespaces, Podman (rootless), pasta, catatonit, subuid/subgid, Images mit Agent-Versionen, Bubblewrap-Werkzeuge, TIOCSTI, Host-Logins (nur Ablauf), Kits, Claude-Plugins, Projektgedächtnis, Git-Identität, Projektvertrauen, beschädigte Einstellungsdateien und behaltene Sitzungen. Jedes Problem kommt mit dem, was es behebt: im Terminal fragt der Doctor und erledigt es (ein fehlendes Host-Paket mit dem Befehl Ihrer Distribution unter sudo, das selbst nach dem Passwort fragt) und fragt gleich danach, was dadurch möglich wurde (Podman, dann seine Machine auf einem Mac, dann die Images); ohne Terminal ein Block zum Kopieren; `--fix` (`-f`) baut die nicht gebauten Images ohne Rückfrage (in `--json` hat eine solche Prüfung ein `"fix"`); Exit 1 bei einem Fehler |
| `sandbox-ai logs [VERZ\|--project P] [--json]` | | blockierte Verbindungen und Dateizugriffe eines Log-Verzeichnisses (jeder Start hat eines) zusammenfassen und je blockiertem Ziel die passende Option vorschlagen (`--allow-pypi`, `--allow-host`, `--allow-tcp`, `--allow-host-port` …) |
| `sandbox-ai logs NAME --supervisor\|--launcher\|--mcp-calls [--errors] [-f\|--follow] [-n\|--lines N] [--since BYTES] [--json]`, `sandbox-ai logs [VERZ] --connections [--wire\|--parsed\|--as-sent\|--upstream\|--response\|--proxy] [--part P] [--grep TEXT] [--host H] [--method M] [--status S] [-n N]`, `sandbox-ai logs [VERZ] --connections --as curl\|python\|ruby [--id ID]`, `sandbox-ai logs NAME --list [--json]` | | eines der eigenen Logs eines Starts: sein supervisor.log, das launcher.log dieses Rechners oder seine MCP-Tool-Aufrufe als Zeilen - die neuesten Zeilen der letzten 8 MiB, Geheimnisse maskiert, Steuerzeichen maskiert dargestellt, beim Wachsen verfolgt ([die eigenen Logs eines Starts](observe.md#die-eigenen-logs-eines-starts)) |
| `sandbox-ai activity [LAUF\|--session NAME\|--project P\|--log-dir VERZ] [-f] [--since Z] [-k ART] [--json]` | | was die Agenten getan haben: Eingaben, Antworten, Tool-Aufrufe, Befehle, Dateiänderungen, Netzwerk, Rückfragen, Tokens ([Aktivität der Agenten](observe.md#aktivität-der-agenten)) |
| `sandbox-ai net list\|show\|allow\|revoke\|untaint\|cut …` | | ändern, was eine laufende Sandbox erreichen darf ([Netzwerkänderungen](network.md#netzwerk-einer-laufenden-sandbox-ändern)), es sofort kappen ([der Kill-Switch](network.md#der-kill-switch-das-netz-einer-laufenden-sandbox-kappen)); beendet wird sie mit `sandbox-ai stop NAME` |
| `sandbox-ai toolchain catalog\|add\|list\|show\|remove\|update NAME[@VERSION]`, `toolchain attach\|detach [LAUF] NAME` | | Toolchains (Go, Rust, ein JDK ...) aus dem signierten Katalog, nur lesbar in eine Sandbox eingehängt; ältere Versionen als `jdk@17`; das Android SDK (`android-sdk`) auf Ihrem Rechner aus Googles Downloads gebaut, sobald Sie deren Lizenz akzeptiert haben ([Toolchains](environment.md#toolchains-bauwerkzeuge-zum-einhängen)) |
| `sandbox-ai cairn workers [AGENT...] [--json]` | | wie weit jedes Harness als Worker von Cairn unterstützt ist: seine Ampel, eine Zeile je Harness; für die genannten AGENTs die Befehlszeile einer Aufgabe, der Beleg, seine Grenzen ([Cairn](start.md#cairn-ein-brett-für-mehrere-agenten-experimentell)) |
| `sandbox-ai agents list\|add\|remove START [AGENT] [--helper] [--dry-run]`, `agents swap START AGENT [--yes] [--dry-run]` | | mehr Agenten für einen laufenden Start: in seiner Sandbox (jeder in einem eigenen Terminal: `attach START --agent AGENT`) oder als Helfer ([Mehr Agenten, während eine Sitzung läuft](mcp.md#mehr-agenten-während-eine-sitzung-läuft)); der eigene Agent eines aufbewahrten Starts ersetzt, sein altes HOME für den Rücktausch aufbewahrt ([Andere Agenten in derselben Sandbox](mcp.md#andere-agenten-in-derselben-sandbox)) |
| `sandbox-ai artex console [RUN] [--json]` | | die Konsole eines laufenden ARTEX: Adresse, Benutzer und Passwort, oder dass es startet bzw. warum sie nicht weitergeleitet ist; `--json`: das Objekt von RUN, ohne RUN eine Liste ([ARTEX](start.md#artex-eine-ki-pentest-plattform-neben-dem-agenten)) |
| `sandbox-ai artex data list\|delete [VOLUME...] [--json] [--yes]` | | die behaltenen Daten von ARTEX (seine Funde): jedes Volume mit Größe und Sitzung; eines einer gelöschten Sitzung entfernen ([ARTEX](start.md#artex-eine-ki-pentest-plattform-neben-dem-agenten)) |
| `sandbox-ai artex data send\|receive SESSION` | | die Daten von ARTEX einer Sitzung auf die Standardausgabe, oder von der Standardeingabe in das eigene Volume einer gestoppten Sitzung (was Kopieren, Verschieben und Duplizieren tun) |
| `sandbox-ai models [--agent AGENT] [--json]` | | die Cloud-Modelle jedes Agenten und ihre Effort-Stufen ([Cloud-Modelle](start.md#cloud-modelle-und-ihr-effort-sandbox-ai-models)) |
| `sandbox-ai devices list\|add\|remove [LAUF] PFAD\|usb:VID:PID`, `sandbox-ai limits [LAUF] …` | | Geräte und Limits einer laufenden Sandbox ([Hardware](environment.md#hardware-geräte-und-gpus), [Limits](security.md#ressourcenlimits)) |
| `sandbox-ai usage [LAUF\|--all] [--json] [--follow]` | | was eine laufende Sandbox gerade verbraucht: CPU, Speicher, Prozesse, ihre größten Prozesse ([Limits](security.md#ressourcenlimits)) |
| `sandbox-ai top [--sort cpu\|mem\|io\|net\|pids] [--watch]` | | der Systemmonitor: was jede laufende Sandbox gerade verbraucht, nach Projekt, mit Warnungen und was hilft ([Systemmonitor](security.md#systemmonitor)) |
| `sandbox-ai stats usage [--since 7d] [--by project\|run\|agent]` | | was die Läufe über einen Zeitraum verbrauchten: Durchschnitte, Spitzen, Summen, untätige Läufe mit Speicher |
| `sandbox-ai browser start\|stop\|status NAME` | | der eigene Browser der Sandbox für einen laufenden Start, jetzt ([Zu einer laufenden Sandbox hinzufügen](sessions.md#zu-einer-laufenden-sandbox-hinzufügen)) |
| `sandbox-ai tor status\|new-identity\|log NAME [--circuits] [--json]` | | ob das Tor eines laufenden Starts funktioniert: Bootstrap, Schaltkreise mit ihren Relays und Ländern, Streams und Warnungen, von Tor selbst gelesen ([Funktioniert Tor gerade?](network.md#tor-status)) |
| `sandbox-ai service add\|remove NAME ...` | | ein Service neben einem laufenden Start, jetzt ([Zu einer laufenden Sandbox hinzufügen](sessions.md#zu-einer-laufenden-sandbox-hinzufügen)) |
| `sandbox-ai workspace list\|add\|remove [LAUF] VERZ\|DATEI [--ro] [--name NAME] [--force]` | | ein Host-Verzeichnis (oder eine einzelne Datei), einer laufenden Sandbox unter `/workspaces/<name>` (oder `/workspaces/NAME`) hinzugefügt, mit den Prüfungen eines Starts, und wieder weggenommen |
| `sandbox-ai approvals list\|watch\|show\|allow\|deny\|ask-again\|blocked\|decided\|history\|remembered\|forget …` | | beantworten, was laufende Sandboxen fragen, eine Antwort während des Laufs ändern, sehen, was ein Lauf abgelehnt hat; was immer erlaubt wurde ([Rückfragen](approvals.md#rückfragen-und-browser-anfragen)) |
| `sandbox-ai mode [RUN] [MODUS] [--restart] [--dry-run] [--yes] [--json]` | | der Sicherheitsmodus einer laufenden Sandbox: gezeigt, im Lauf geändert (strenger sofort, lockerer gefragt) oder mit einem Neustart ([Modus ändern](security.md#den-modus-einer-laufenden-sandbox-ändern-sandbox-ai-mode)) |
| `sandbox-ai rules check\|show\|reload …` | | Regelwerk-Dateien prüfen, die Regelwerke eines Starts mit ihrer Herkunft zeigen, einen laufenden Start seine HTTP-Regeln neu lesen lassen ([Regelwerke](approvals.md#regelwerke)) |
| `sandbox-ai canaries list [LAUF]`, `sandbox-ai canaries resume LAUF` | | die Köderdateien der Läufe und was mit ihnen geschah; eine Sandbox fortsetzen, die ein Köder angehalten hat ([Köderdateien](security.md#köderdateien-canaries)) |
| `sandbox-ai dns-lists [catalog\|enable\|disable\|sync\|status\|check\|allow\|forget\|list\|mute\|hits] …` | | DNS-Sperrlisten, die man nur anhakt: laden (`sync`), nachsehen, eigene Ausnahmen, was ein Lauf abgelehnt bekam ([DNS-Sperrlisten](network.md#dns-sperrlisten)) |
| `sandbox-ai packages [status\|update\|sync\|check\|allow\|forget\|list] …` | | der Paketwächter: die Offline-Kopie der bekannt bösartigen Pakete (ihr Alter, `update`, `sync`), ein lokales Nachsehen, die Pakete, die Sie je Projekt erlauben ([Paketwächter](network.md#paketwächter)) |
| `sandbox-ai supply-chain check [VERZEICHNIS] [--json] [--online] [--fail-on block\|warn\|never]` | | liest die Abhängigkeitsdateien eines Projekts und meldet bösartige Versionen, Quellen außerhalb der Registry, nicht festgelegte Abhängigkeiten, Installationsskripte und riskante GitHub Actions ([Lieferketten-Prüfung](network.md#lieferketten-prüfung)) |
| `sandbox-ai secret-guard [status\|allow\|forget\|list] …` | | der Geheimniswächter: wonach der Proxy in ausgehenden Anfragen sucht, was Sie je Projekt wohin erlauben ([Geheimniswächter](network.md#geheimniswächter)) |
| `sandbox-ai safeguards [LAUF\|--all] [--follow] [--json]` | | was die Schutzmaßnahmen abgelehnt oder beendet haben, warum, und die Abhilfe ([Warnungen der Schutzmaßnahmen](approvals.md#warnungen-der-schutzmaßnahmen)) |
| `sandbox-ai scan PFAD... [--json]` | | verborgener Text und Anweisungen an das Modell in Dateien oder Ordnern, bevor ein Agent sie liest; Exit-Code 1 bei Funden ([verborgener Text](approvals.md#verborgener-text-in-dem-was-agenten-lesen)) |
| `sandbox-ai report [NAME ...\|--all] [-f\|--format md\|html\|pdf] [-o\|--output DATEI]` | | ein Bericht über Läufe, laufend oder gestoppt: Statistik, Netzwerk und warum, der Sicherheitsbericht ([Berichte](observe.md#berichte)) |
| `sandbox-ai secrets list\|set\|delete\|rename\|send\|backend\|status\|password\|unlock\|lock\|give\|revoke` | | API-Schlüssel und Tokens im System-Schlüsselbund oder in privaten Dateien, mit einem Hauptpasswort verschlüsselt; ein anderer Name für eines, nachgezogen in allem, was es nennt; eines auch auf einem anderen Host speichern; einer laufenden Sandbox einen als API-Schlüssel geben ([Geheimnisse](security.md#geheimnisse)) |
| `sandbox-ai ssh-keys add\|list\|show\|remove\|log\|attach\|sessions\|watch\|inject\|kill\|replay …` | | SSH-Schlüssel, die der Agent nie sieht: der Schlüssel bleibt in Ihren Geheimnissen und in einem eigenen Container; standardmäßig ein SSH-Proxy (das gewöhnliche ssh des Agenten, alles aufgezeichnet, von Ihnen beobachtet und gesteuert), oder die Werkzeuge eines MCP-Servers, oder ein Agent-Socket ([SSH-Schlüssel](ssh.md)) |
| `sandbox-ai git-logins add\|list\|edit\|remove\|check\|give\|revoke …` | | die Logins Ihrer Git-Server, vom Verbindungs-Proxy eingesetzt, nie in einer Sandbox; einen an Ort und Stelle ändern; einer laufenden Sandbox einen geben ([Git-Logins](network.md#git-logins-im-proxy-sandbox-ai-git-logins)) |
| `sandbox-ai publish-logins add\|list\|edit\|remove\|check\|kinds\|give …` | | Ihre Logins für npm, PyPI, crates.io, GitLab und GitHub, für `--publish` ([Veröffentlichen](network.md#veröffentlichen-in-registries-und-forges-sandbox-ai-publish-logins---publish)) |
| `sandbox-ai notify add\|list\|remove\|test\|link\|events …` | | Fragen und Alarme aufs Telefon: ntfy, Telegram, WhatsApp, ein Webhook ([Benachrichtigungen aufs Telefon](approvals.md#benachrichtigungen-aufs-telefon-sandbox-ai-notify)) |
| `sandbox-ai spend [--by …] [--since …]`, `sandbox-ai spend run\|raise\|prices\|limit …` | | was die Modellanfragen der Läufe kosten, nach Lauf, Projekt, Agent, Anbieter, Modell oder Tag; Budgets, die einen Lauf anhalten ([Kostengrenzen](approvals.md#kostengrenzen-sandbox-ai-spend---budget)) |
| `sandbox-ai identities add\|set\|login\|logout\|publish\|unpublish\|list\|show\|check\|remove …` | | Commit-Name und -Adresse, Git- und Publish-Logins unter einem Namen, für `--identity` ([Identitäten](network.md#identitäten-sandbox-ai-identities---identity)) |
| `sandbox-ai presets list\|categories\|show\|check\|dirs …`, `sandbox-ai demo-device start\|serve\|status\|stop` | | fertige Einrichtungen für `--preset`; ein nachgebildetes serielles Gerät zum Üben ([Presets](start.md#presets)) |
| `sandbox-ai team start\|list\|show\|post\|stop\|delete\|from-session\|add-member\|remove-member …` | | ein Team von Agenten, je eine Sandbox, mit einem Aufgabenbrett ([Ein Team von Agenten](mcp.md#ein-team-von-agenten)); ein laufender Start als Leiter eines Teams, Mitglieder hinzugefügt und entfernt, während es läuft ([Mehr Agenten, während eine Sitzung läuft](mcp.md#mehr-agenten-während-eine-sitzung-läuft)) |
| `sandbox-ai hosts list\|add\|set\|remove\|test\|install\|update\|uninstall\|run …` | | andere Rechner (oder LXC-Container), deren sandbox-ai dieses über SSH verwaltet und aktualisiert ([Andere Hosts](hosts.md#andere-hosts)) |
| `sandbox-ai web user\|vendor\|serve\|cert …`, `sandbox-ai defaults show\|set\|unset …` | | die Weboberfläche; Ihre Vorgaben für jeden Start in `~/.config/sandbox-ai/defaults.json` ([Weboberfläche](interfaces.md#weboberfläche)) |
| `sandbox-ai completion bash\|zsh\|fish\|install` | | Tab-Vervollständigung (siehe oben) |
| `sandbox-ai llm add\|providers\|set\|params\|list\|show\|remove\|models\|status\|loaded\|load\|unload\|check\|detect …` | | LLM-Server, lokal oder entfernt, für `--llm NAME[:MODELL[,MODELL...]]`, mit Sampling-Parametern und dem Schleifenschutz je Modell ([LLM-Server](llm.md#llm-server-lokal-und-entfernt)) |
| `sandbox-ai llm traffic [LAUF\|--session NAME] [--follow] [--full] [--request N] [--json\|--summary\|--markdown]` | | was ein Agent und sein Modell austauschten, Anfrage für Anfrage: was in jeder neu ist, die Antwort, die Änderungen des Relays ([das LLM-Verkehrsprotokoll](llm.md#llm-server-lokal-und-entfernt)) |
| `sandbox-ai vpn add\|set\|list\|show\|remove\|check\|rotate …` | | VPN-Profile für `--vpn` (WireGuard, OpenVPN, Mullvad, Tailscale, Tor); ihre Schlüssel bleiben in `sandbox-ai secrets` ([VPN](network.md#vpn)) |
| `sandbox-ai images [packages\|extend\|check\|recipe\|new\|remove\|history\|pull\|build-image\|list\|os\|search\|derive] [--json]` | | die Agent-Images und Varianten mit Agent-Version, Alter, Größe und ob sie zu ihrer Erweiterung passen ([Erweiterungen](#erweiterungen-und-varianten)) |
| `sandbox-ai update [--check] [--version X.Y.Z] [--allow-downgrade]` | `sandbox-ai-update` | diese Installation aktualisieren, welcher Art sie auch ist (install.sh, `.pyz`, AppImage, macOS-App, pip); nur signierte Releases ([Updates](#updates-für-jede-art-der-installation)) |
| `sandbox-ai update mode [off\|notify\|download\|auto] [--at HH:MM-HH:MM]`, `update --apply`, `update --rollback` | - | der Update-Modus (voreingestellt einmal am Tag eine Prüfung), installieren, was er geladen hat, zurückgehen ([Installation](#installation-und-updates)) |
| `sandbox-ai outdated [--refresh\|--check\|--update [--yes] [--restart]] [--no-images] [--only KINDS] [--hosts [HOSTS]] [--json]` | - | was läuft und ein Update hat: MCP-Server, ältere Instanzen, Toolchains, Images, das Burp-Jar; die Modi `mcp_update_mode` und `toolchain_update_mode` ([was läuft](#was-läuft-mcp-server-toolchains-images-sandbox-ai-outdated)) |
| `sandbox-ai uninstall [--dry-run] [--purge [--secrets] [--mcp-data]] [--stop-running] [--yes]` | | diese Installation entfernen; `--purge`: auch ihre Daten ([Deinstallieren](#installsh)) |
| `sandbox-ai privacy-check [PATH ...] [--all]` | | was der nächste Push veröffentlichen würde, das privat bleiben soll ([Datenschutzprüfung](observe.md#datenschutzprüfung-vor-dem-veröffentlichen)) |
| `sandbox-ai version [--verbose]` | `-V`, `--version` | Version; `--verbose`: wo es installiert ist und die Fingerabdrücke der vertrauten Release-Schlüssel |

## Images bauen und aktualisieren

```bash
./sandbox-ai build all                 # JEDES Image: die fünfzehn Agenten (Claude Code, Codex, OpenCode in der
                                       # neuesten Version; OpenCode 2, Hermes, DSH, Qwen Code, Goose, OpenHands,
                                       # nanobot, Letta Code, Pi, oh-my-pi, Mistral Vibe, ZCode in der geprüften), Team, Cairn, ARTEX, Browser, SSH, VPN, Tor
                                       # und jede Ihrer Varianten; scheitert eines, laufen die anderen weiter
./sandbox-ai build claude              # ein Image, neuestes Claude Code
./sandbox-ai build --pin 1.0.42 claude # genau diese Agent-Version
```

Jeder Agent hat ein eigenes `sandbox/Containerfile.<agent>` und das Image
`localhost/<agent>-sandbox:latest`; ein Image enthält nur die eigene CLI. Die
Ein Start lädt nie ein Image. Ein Image von sandbox-ai selbst, das er braucht
und das Podman nicht hat (das des Agenten, seine Variante, Team, Cairn, ARTEX, der
Browser), baut er zuerst, genau wie `sandbox-ai build ...`, und sagt das -
nicht bei einem Probelauf, nicht für ein entferntes Podman (`--podman-url`),
nicht mit `SANDBOX_AI_NO_AUTO_BUILD=1`; ein Build, der scheitert, oder jedes
andere fehlende Image ist ein Problem, das der Start mit seiner Abhilfe nennt,
bevor etwas angelegt wird (mit dem Image-Speicher und Benutzer von Podman, denn
rootless Podman hat einen Speicher je Benutzer: `sandbox-ai build` als root baut
in den Speicher von root, was es sagt).
Ein veraltetes Image (was `sandbox-ai outdated` nennt) hält keinen Start auf: Er macht mit dem vorhandenen Image
weiter, sagt in einer Zeile, dass ein neueres gebaut wird, und baut es im Hintergrund (unter derselben Sperre wie der
Update-Timer); der nächste Neustart nimmt es. Unter `sudo` bauen `build`, `outdated --update` und `update --all` in
Ihren eigenen Speicher (als `SUDO_USER`), nie in den von root; wo diese Kopie nicht als Sie laufen kann, wird nichts
gebaut, und sie bietet an, es als Sie auszuführen.

`./sandbox-ai build vpn`
baut `localhost/sandbox-ai-vpn:latest` aus `sandbox/Containerfile.vpn`, den
Container von [`--vpn`](network.md#vpn) mit einem WireGuard-, Mullvad-, OpenVPN- oder
Tailscale-Profil (Debian mit WireGuard-Werkzeugen, OpenVPN und nftables,
wireguard-go v0.0.20231211 aus den Quellen gebaut, die Programme von Tailscale
aus dessen offiziellem Image, fest auf v1.106.4: `--build-arg
TAILSCALE_IMAGE=…:vX.Y.Z` für eine andere). wireguard-go ist nur der Ersatz für einen Host
ohne das Kernel-Modul `wireguard`: Ist Gos Modul-Proxy nicht erreichbar, wird
das Image ohne es gebaut, und der Bau sagt es am Ende (dann das Modul laden
oder mit Netzwerk neu bauen; `--build-arg GOPROXY=URL` nennt einen anderen
Proxy, `WIREGUARD_GO_VERSION=none` lässt es weg). `./sandbox-ai build tor`
baut `localhost/sandbox-ai-tor:latest` aus `sandbox/Containerfile.tor`, den
Container eines [Tor](network.md#tor)-Profils (Debians tor, obfs4proxy, die
GeoIP-Dateien und nftables). Tor ist kein VPN: Die beiden Images teilen keine
Software. `./sandbox-ai build browser` baut
`localhost/sandbox-ai-browser:latest` aus `sandbox/Containerfile.browser`, den
[eigenen Browser](environment.md#der-eigene-browser-der-sandbox---browser) der Sandbox
(Debians chromium und firefox-esr, Xvfb, x11vnc; die Debian-Basis per Digest
festgelegt). `./sandbox-ai build ssh` baut `localhost/sandbox-ai-ssh:latest` aus
`sandbox/Containerfile.ssh`, den Container eines
[SSH-Schlüssels](ssh.md)
(Debians OpenSSH-Client und Python mit dem MCP-Server und dem SSH-Proxy von sandbox-ai dafür - asyncssh und cryptography
per Hash festgelegt, liboqs aus seinem festgelegten Release gebaut für `sntrup761x25519-sha512`; kein Schlüssel; die Debian-Basis per
Digest festgelegt, das Image mit dem Hash der Dateien beschriftet, aus denen es gebaut ist, damit ein neueres
sandbox-ai sagt, es neu zu bauen). `./sandbox-ai build torbrowser` baut
`localhost/sandbox-ai-torbrowser:latest` aus `sandbox/Containerfile.torbrowser`:
den [Tor Browser](environment.md#tor-browser---browser-torbrowser) als Browser der Sandbox,
den eigenen Build des Tor Project in der Version, die sandbox-ai festlegt,
installiert nur, wenn SHA-256 und Signatur stimmen (beim Bauen braucht er
archive.torproject.org; `build all` lässt ihn aus).

**Standard: neueste Version, fixieren auf Wunsch.** Jeder Build fragt zuerst
für jeden gewählten Agenten die neueste Version bei der npm-Registry ab (per
`npm view`, ohne npm per Python) und übergibt sie als `<AGENT>_VERSION`; der
zwischengespeicherte `npm install`-Layer wird so bei jeder neuen Version neu
gebaut. Schlägt eine Abfrage fehl, wird nichts gebaut. Zum Fixieren:

| Option | Fixiert |
|---|---|
| `--pin VERSION` (oder `--build-arg CLAUDE_VERSION=…`) | den Agenten (ein Agent pro Build) |
| `--uv VERSION` | den Tag des uv-Images (Standard `latest`) |
| `--node IMAGE` | das Node.js-Basis-Image, als Tag oder `@sha256:`-Digest |

### Installieren: alles, nichts oder einen Teil

`sandbox-ai install` listet und installiert an einer Stelle, was Starts brauchen: die Images der Agenten (und Team,
Cairn, ARTEX, Browser, VPN, Tor), die MCP-Server der signierten Kataloge, die Toolchains des signierten Katalogs und was
jedes Preset braucht (das Image seines Agenten, seine MCP-Server, seine Toolchains). Jeder Eintrag führt den Befehl
aus, der ihn erledigt - `build`, `mcp add`, `toolchain add` - mit dessen eigenen Prüfungen; nichts Unsigniertes wird
angeboten.

```bash
sandbox-ai install --list                       # jeder Eintrag: installiert oder nicht, seine Größe (~: geschätzt)
sandbox-ai install --plan                       # was alles herunterlädt und auf der Platte belegt, und der freie Platz
sandbox-ai install --all                        # das sagen, dann alles Signierte installieren, das noch fehlt
sandbox-ai install --all --groups images,mcp    # nur diese Gruppen (images, mcp, toolchains, data)
sandbox-ai install --all --skip team,openhands  # diese nicht (nach ID oder Name); --only NAMEN: nur diese
sandbox-ai install image:claude toolchain:go mcp:duckduckgo   # diese, einer nach dem anderen
sandbox-ai install preset:rust                  # was das Preset braucht (hier: ein Agent-Image und Rust)
sandbox-ai install --all --dry-run              # die Befehle, die --all ausführen würde
sandbox-ai install --all --progress json        # Ereignisse auf der Standardfehlerausgabe, für Programme (die App nutzt es)
```

- **Die Größe kommt zuerst.** `--plan` (und der Beginn von `--all`) sagt, was heruntergeladen wird und was es auf der Platte belegt, je Gruppe, und den freien Platz dort, wo jedes hingeht: Podmans Image-Speicher (Images und MCP-Server; auf einem Mac in der `podman machine`) und der Toolchain-Speicher. Orte auf einer Platte werden zusammen gezählt.
  - Toolchains: die Größen des Katalogs. MCP-Server: das Rootfs-Archiv im Katalog, entpackt etwa das Dreifache. Images: eine Schätzung (gebaute zeigen ihre wirkliche Größe) - mit "etwa" und `~` gekennzeichnet.
  - Wo es nicht passt, gibt es eine Warnung, nie eine Weigerung: Sie entscheiden.
- **Nur die neueste.** Von den Toolchains nimmt `--all` die neueste jedes Namens; `--all-versions` nimmt jede Linie des Katalogs.
- **Was `--all` auslässt** und mit dem Grund auflistet: das Image des Tor Browsers (`image:torbrowser`, bauen Sie es, wenn Sie ihn nutzen), einen MCP-Server ohne signiertes Image (`mcp:NAME` baut ihn nach der eigenen Rückfrage von `mcp add --build` aus seinem geprüften Quelltext), einen, der ein Geheimnis von Ihnen braucht (setzen Sie es, dann nennen Sie ihn), und alles unter einer Lizenz, die Sie nicht akzeptiert haben.
  - Eine Lizenz (CodeQL, das Android SDK) wird mit Namen und Adresse aufgelistet und von niemandem außer Ihnen akzeptiert: `--accept-license codeql,android-sdk` sagt, dass Sie sie akzeptieren; der Befehl bekommt dann seine eigene Option.
- **Der Lauf.** Was installiert ist, wird übersprungen; scheitert einer, laufen die anderen weiter, und am Ende steht, was installiert, übersprungen und gescheitert ist (und warum). Ein zweiter Lauf macht, was übrig ist. Strg-C oder ein Signal (das Abbrechen der App) beendet den laufenden Schritt mit dem, was er gestartet hat, und sagt, was nicht lief.
- **Auf einem Host:** `sandbox-ai hosts run HOST -- install --all ...`. Das Menü *Installieren* der App ist dasselbe als Checkliste - *Alles installieren…* kreuzt an, was `--all` nimmt - für diesen Rechner oder einen Host: die Größen und der freie Platz unter der Liste, *Installieren…* im Hintergrund mit Fortschrittsbalken und *Abbrechen*, *In einem Terminal…* wo eine Frage gestellt werden muss. Die Seite Images der Weboberfläche listet es und startet es in einem Terminal.

### Erweiterungen und Varianten

Die Images bleiben klein; was ein Projekt braucht, kommt als **Erweiterung**
dazu, statt die Rezepte zu ändern. Eine Erweiterung gehört zum Image eines
Agenten oder zu einer benannten **Variante** davon und enthält Debian-Pakete,
globale npm-Pakete, Python-Werkzeuge (mit `uv tool` installiert), Dateien zum
Hineinkopieren und optional ein rohes Containerfile-Fragment:

```bash
sandbox-ai images extend claude --add-apt build-essential --add-pip ruff==0.6.9
sandbox-ai images extend claude --add-file ./lint.sh:/usr/local/bin/lint:0755
sandbox-ai images extend claude --fragment mein.fragment   # oder - für die Standardeingabe
sandbox-ai images check claude      # Befunde und das fertige Containerfile
sandbox-ai build claude             # Basis-Image, dann die Erweiterungsschicht

sandbox-ai images new gpu --from claude    # eine Variante: localhost/claude-sandbox-gpu
sandbox-ai images extend gpu --add-apt mesa-vulkan-drivers
sandbox-ai build gpu                       # die Basis von claude, dann diese Variante
sandbox-ai claude --image-variant gpu      # oder "-iv gpu" in den options einer Projektdatei
```

| Befehl | Tut |
|---|---|
| `images extend AGENT\|VARIANTE` | `--add-os/--remove-os PAKET` (dasselbe wie `--add-apt/--remove-apt`: die Agenten-Images und ihre Varianten sind Debian 12), `--add-npm/--remove-npm PAKET`, `--add-pip/--remove-pip PAKET`, `--add-file QUELLE:ZIEL[:MODUS]`, `--remove-file ZIEL`, `--fragment DATEI\|-`, `--clear-fragment`; ohne Änderung (oder mit `--show`) zeigt es die Erweiterung; `--json` |
| `images check AGENT\|VARIANTE [--fragment DATEI\|-]` | prüfen (auch ein ungespeichertes Fragment) und das fertige Containerfile ausgeben; Exit 1 bei Fehlern |
| `images recipe NAME --from AGENT [--as V]` | eine Variante mit fertiger Erweiterung: `media`, `gcc`, `dev`, `django`, `hyperframes`, `playwright`, `android`, `android-dev` (`images recipe --help` sagt, was jede enthält) |
| `images packages AGENT\|VARIANT [--json]` | die Debian-Pakete, globalen npm-Pakete und Werkzeuge eines Images |
| `images new NAME --from AGENT [--empty] [--base IMAGE]` | eine Variante von AGENT (NAME so, wie Podman ihn taggen kann: Kleinbuchstaben und Ziffern, verbunden durch `.`, `_`, `__` oder Bindestriche), ausgehend von der Erweiterung des Agenten, außer mit `--empty`; `--base`: auf einem Ihrer Images gebaut ([eigene Images](#eigene-images-services-neben-dem-agenten-basis-von-varianten)) |
| `images remove AGENT\|VARIANTE [--keep-image]` | eine Erweiterung entfernen; das Image einer Variante mit |
| `images history [AGENT\|VARIANTE] [--json]` | jede Änderung und jeder Build, mit dem Hash der Erweiterung |
| `build [-e\|--extension-only] AGENT\|all\|VARIANTE` | `--extension-only` baut nur die Schichten neu, auf dem vorhandenen Basis-Image |

**Wie gebaut wird.** `sandbox-ai build AGENT` baut das Basis-Image wie bisher
und taggt es `localhost/AGENT-sandbox:base`. Ohne Erweiterung ist es auch
`:latest`; mit einer wird eine Schicht `FROM localhost/AGENT-sandbox:base`
(`--pull=never`) zu `:latest`, und die Varianten des Agenten entstehen auf
derselben Basis als `localhost/AGENT-sandbox-NAME:latest`. Jede Schicht trägt
die Labels `sandbox-ai.extension-hash` (erzeugtes Containerfile und Dateien),
`sandbox-ai.base-id` und, geerbt, `sandbox-ai.agent-version`; der Build-Cache
verwendet unveränderte Schichten wieder. `sandbox-ai images` zeigt je Image,
ob es **aktuell** ist (`current`), **veraltet** (`outdated`: die Erweiterung
hat sich geändert), auf einer **neueren Basis** fußen sollte (`base-changed`)
oder **ungültig** ist (`invalid`). Das Containerfile endet immer mit
`USER root` und `WORKDIR /work`, wie der Launcher es erwartet.
`--image-variant NAME` prüft, dass NAME eine Variante des Agenten ist, gilt
nur für Podman und schließt `--image` aus; ein `forbid: ["--image"]` des
Administrators lehnt jedes Image außer dem Standard ab, Varianten
eingeschlossen. Jeder Agent hat eigene Varianten (in
`~/.config/sandbox-ai/images/variants/AGENT/NAME`): Die Variante eines Rezepts
wie `media` lässt sich für claude und für dsh machen, jede mit eigenem Image; ist
ein Name eine Variante mehrerer Agenten, listet `images` sie als `NAME@AGENT`,
und so nehmen ihre Befehle sie (`sandbox-ai build media@dsh`).
Varianten von vorher werden beim ersten Lesen dorthin verschoben.

**Die Prüfung** (`images check`, und bei jeder Änderung und jedem Build):
Fehler verhindern Speichern und Bauen, Warnungen werden angezeigt.

| Regel | Stufe | Was |
|---|---|---|
| `from` | Fehler | `FROM` - die Basis ist immer das Image des Agenten |
| `entrypoint` | Fehler | `ENTRYPOINT`, `CMD` |
| `volume`, `onbuild` | Fehler | `VOLUME` (ein beschreibbares Host-Volume am schreibgeschützten Root vorbei), `ONBUILD` |
| `setuid`, `setcap` | Fehler | `chmod u+s`/`4755`, `install -m 4755`, `COPY --chmod=4755`, ein Dateimodus mit setuid/setgid; `setcap` |
| `protected` | Fehler | Schreiben, Überlinken oder Entfernen dessen, was die Einrichtung der Sandbox als root ausführt: `python3`, `nft`, `firejail`, `setpriv`, `tmux`, `sh`, `bash` (auch verdeckt in `/usr/local/bin`), `/etc/ld.so.preload`, `/sandbox`, das CA-Bündel |
| `remove-protected` | Fehler | `apt-get remove/purge` von firejail, nftables, python3, util-linux, tmux, bash, ca-certificates, ... |
| `add-url`, `add-git` | Fehler | `ADD` von einer URL ohne `--checksum=sha256:…`; `ADD` eines Git-Repositorys |
| `copy-from`, `copy-source` | Fehler | `COPY --from`; eine Quelle, die nicht `files/NAME` dieser Erweiterung ist |
| `loader` | Fehler | `ENV`/`ARG` `LD_PRELOAD`, `LD_AUDIT`, `LD_LIBRARY_PATH` |
| `label` | Fehler | Labels `sandbox-ai.*` |
| `heredoc`, `control`, `syntax`, `unknown`, `size` | Fehler | Here-Dokumente, Steuer- oder Bidi-Zeichen, unlesbare Zeilen, unbekannte Anweisungen, über 64 KiB |
| `package`, `agent-package`, `file`, `mode` | Fehler | ungültige Paketnamen (keine URLs, Pfade oder Git-Quellen), das npm-Paket des Agenten selbst, fehlerhafte Dateieinträge, für alle beschreibbare Modi |
| `pipe-shell`, `ca-trust` | Warnung | `curl … \| sh`; neue vertrauenswürdige CAs |
| `user`, `workdir`, `shell`, `env` | Warnung | `USER`, `WORKDIR`, `SHELL`; `ENV PATH`, `HOME`, Proxy- und CA-Variablen, die der Launcher setzt |
| `masked`, `add-local`, `no-effect`, `unknown-flag` | Warnung | Dateien nach `/work`, `/root`, `/tmp` … (beim Start überdeckt); `ADD` einer lokalen Datei; `EXPOSE`, `HEALTHCHECK` …; unbekannte Optionen |

### Fertige Dienste: eine Datenbank mit einem Wort

```bash
sandbox-ai service list                          # die fertigen Dienste: Version, Ports, Variablen des Agenten, hier gebaut?
sandbox-ai claude --service postgres             # PostgreSQL neben dem Agenten: DATABASE_URL, PGHOST ... in seiner Umgebung
sandbox-ai claude --service postgres --service db2:postgres   # ein zweiter: Port 5433, DB2_DATABASE_URL ...
sandbox-ai claude --service postgres:env=POSTGRES_DB=app,keep=yes   # ein Standard ersetzt, Daten mit dem Start behalten
```

- **Arten:** `postgres`, `mariadb`, `mysql`, `redis`, `valkey`, `mongodb`, `clickhouse`, `opensearch`, `rabbitmq`,
  `minio`: sandbox-ais eigene Containerfiles (`sandbox/service-images/ART`), jedes `FROM` ein genaues Release, per
  Digest fixiert, UNGEPRÜFT wie jedes Image; aus seiner Registry geholt, nie weitergegeben (MinIO: aus dem Quelltext
  gebaut, seine Community-Ausgabe liefert kein Image). Beim ersten Gebrauch gebaut, vorher gefragt (App, Web,
  Terminal, ein entfernter Host).
- **Jeder läuft** als numerischer Benutzer seines Images, Root nur lesbar, ohne Capabilities, Daten im Speicher;
  `keep=yes` behält sie mit dem Start (ein Podman-Volume, entfernt von `sandbox-ai delete`).
- **Kleine Vorgaben** für die Daten eines Agenten im Speicher: MySQL ohne Performance Schema, MySQL/MariaDB/MongoDB
  mit kleinen Redo-Logs und Journalen, das WAL von PostgreSQL höchstens 64 MB, ClickHouse ohne seine sekündlichen
  Systemtabellen; Ihr `cmd=` ersetzt die Befehlszeile (`postgres:cmd=postgres -c max_wal_size=1GB`).
- **Der Agent bekommt** die Variablen der Art (`sandbox-ai service list` nennt sie): `DATABASE_URL` und `PG*`,
  `MYSQL_*` (Host `127.0.0.1`), `REDIS_URL`, `VALKEY_URL`, `MONGODB_URI`, `CLICKHOUSE_*`, `OPENSEARCH_URL`,
  `AMQP_URL`, `S3_*`; alle auch in `/sandbox/session/services.env` (`. /sandbox/session/services.env`; von
  `service add` neu geschrieben). Eine Variable, die Sie mit `--env` geben, gewinnt.
- **Passwort:** für den Lauf erzeugt (in jedem seiner Prozesse dasselbe; ein behaltener Start behält es für seine
  Daten); Ihres mit `secret=POSTGRES_PASSWORD=NAME` oder `env=...`. Redis, Valkey und OpenSearch haben keins: nur die
  Sandbox erreicht sie.
- **Ein zweiter** (`NAME:ART`, kurz für `NAME:image=ART`) nimmt die nächsten freien Ports und seine Variablen mit
  seinem Namen davor (`DB2_DATABASE_URL`); `mongodb` und `rabbitmq` laufen einmal je Start (ihre Ports sind fest).
- **App:** Fertige Dienste im „+“ von `--service` im Startformular, in der Image-Liste des Boards und bei Add a
  service…; Web: die Karte des laufenden Starts.

### Eigene Images: Services neben dem Agenten, Basis von Varianten

Images aus einer Registry (Docker Hub, quay.io, ghcr.io, jede Registry) oder
aus einem eigenen Containerfile lassen sich auf zwei Arten nutzen: als
**Service** neben dem Agenten (eine Datenbank, ein Cache, eine Suchmaschine,
ein Testziel) oder als **Basis einer Variante** (der Agent läuft auf diesem
Image, mit sandbox-ais eigenen Schichten darauf).

```bash
sandbox-ai images pull docker.io/library/postgres:16 --as postgres   # einmal geholt, jetzt, per Digest gepinnt
sandbox-ai images build-image tools --file ./Containerfile             # jedes FROM einmal geholt und gepinnt
sandbox-ai images list                                                 # jedes als UNCHECKED markiert

sandbox-ai claude --service db:image=postgres,port=5432,env=POSTGRES_PASSWORD=dev,env=PGDATA=/var/lib/postgresql/data/pg,data=/var/lib/postgresql/data,user=999
sandbox-ai claude --service cache:image=redis,port=6379,user=999:1000,data=/data

sandbox-ai images pull python:3.12-bookworm --as py312
sandbox-ai images new py --from claude --base py312    # eine Variante auf Ihrem Image
sandbox-ai build py                                    # die Schichten des Agenten darauf, dann ihre Erweiterung
sandbox-ai claude --image-variant py
```

**Im Lauf.** `sandbox-ai service add NAME SPEC [--keep] [--json]` gibt einem
laufenden Start denselben Container, den ein Start mit `--service SPEC` bekommt
(dieselben Prüfungen, das Image nach seiner ID, Benutzer, Ports, Geräte,
Geheimnisse, Grenzen, Labels; in seinem Pod hinter dem Kill-Switch seines VPN;
er endet mit dem Lauf): Sein Name kommt in `/etc/hosts` der Sandbox
(`NAME:PORT` geht wie `localhost:PORT`), er steht in `sandbox-ai list`, in
Geschichte, Aktivität und Bericht, und die Liste von keep bietet `--service
SPEC` für die Projektdatei an (`--keep`: sofort in die Optionen des Starts).
SPEC als bloßer Name nimmt das eigene `--service NAME:...` des Starts (das Board
hat es vielleicht nach dem Beginn des Laufs hinzugefügt). Der Agent wurde ohne
ihn gestartet: `$SANDBOX_AI_SERVICES` nennt ihn nicht, sein Intro schon - sagen
Sie es ihm. Abgelehnt wie bei einem Start (Bubblewrap, Tor, ein nicht
verzeichnetes Image) und ein Port, auf dem schon ein Programm des Agenten
lauscht. `service remove NAME SERVICE` beendet einen im Lauf hinzugefügten.
Die App: Hinzufügen… › Service hinzufügen… auf der Seite Sitzungen (und im
Menü eines Terminal-Tabs), Services im Operator; die Weboberfläche: die Karte
des laufenden Starts.

**Beim Hinzufügen gepinnt, beim Start nie geholt.** `images pull REFERENZ`
holt einmal und hält das Image in `~/.config/sandbox-ai/user-images.json`
mit seinem Digest (`repository@sha256:…`) und seiner Image-ID fest, dazu den
Benutzer, als der es läuft (ein Name über die eigene `/etc/passwd` des Images
zur Zahl aufgelöst), seine Ports und sein Betriebssystem - gelesen, ohne
etwas vom Image auszuführen. `images build-image NAME --file CONTAINERFILE
[--context DIR]` holt jedes `FROM`- und `COPY --from`-Image einmal, baut eine
Kopie Ihres Containerfiles, in der jedes durch seinen Digest ersetzt ist
(`podman build --pull=never`), und hält das Ergebnis
(`localhost/sandbox-ai-image-NAME:latest`) mit seiner ID fest; eine Variable in
einer Image-Referenz oder `RUN --mount=…,from=IMAGE` lässt sich nicht pinnen
und wird abgelehnt, ebenso ein anderes Escape-Zeichen (`# escape=`). Seine
`RUN`-Schritte haben **kein Netz** (`--network=none`): `--build-network`
gibt ihnen das dieses Rechners, außerhalb von Firewall, VPN und Tor der
Sandbox, mit Ihrer eigenen Adresse. Ein Containerfile oder Build-Kontext, wo
eine Sandbox schreiben kann (ein Arbeitsordner, ein rw-Mount, ein
Sandbox-HOME), wird abgelehnt - ein Agent könnte es geändert haben, und sein
Build läuft auf diesem Rechner -, außer `--trust-agent-written` sagt, dass Sie
es geprüft haben (der Eintrag hält beides fest). `--replace` pinnt ein Image
dieses Namens neu. `images build-image NAME --builtin VORLAGE` baut eines der eigenen
Containerfiles von sandbox-ai (`sandbox/service-images/VORLAGE`, sein Ordner als
Kontext) genauso, ungeprüft wie Ihre (`showcase-web`, `android-emulator`, `adb`, `pcap`: die Tabelle
unten); `images templates [--json]` listet sie mit den
Images von Ihnen, die aus jedem gebaut sind. Das Board der App bietet sie in
der Image-Liste eines Service auf dem Host des Boards an („eigenes von
sandbox-ai, wird bei Bedarf gebaut"), und ein Start aus der App, der eines
nutzt, das dort noch nicht gebaut ist, baut es zuerst als
`images build-image VORLAGE --builtin VORLAGE`, nach Rückfrage (die Ausgabe im
Tab Start vorbereiten); ein Start im Terminal bietet denselben Bau an
([Was einem Start fehlt](start.md#was-einem-start-fehlt-angeboten-nicht-nur-abgelehnt)),
ohne Terminal nennt er diesen Befehl. Das Image eines Agenten oder eine Variante ist kein Service-Image: es
startet den eigenen Supervisor der Sandbox, dessen Firewall und Proxy
Capabilities brauchen, die ein Service nie bekommt. Ein beschädigter Eintrag
in `user-images.json` (von Hand geändert, ein Name, der inzwischen der eines
Agenten ist) wird ausgelassen und auf der Standardfehlerausgabe genannt; die
anderen Images bleiben gelistet und nutzbar. Jeder Start
läuft mit `--pull=never` und prüft, dass die festgehaltene ID in Podmans
Speicher liegt. Das Alter eines Images spielt keine Rolle. **Niemand hat diese
Images geprüft**: jedes ist beim Hinzufügen, in `images list`, bei jedem
Start, der es nutzt, im Dry-Run und auf dem Board als UNCHECKED markiert.

**Services** (`--service NAME[:SCHLÜSSEL=WERT,...]`, wiederholbar; auch in
den options einer Projektdatei und auf dem Board):

| Schlüssel | Bedeutung |
|---|---|
| `image=IMAGE` | eines Ihrer Images (Standard: NAME); eine Registry-Referenz (`postgres:16`) wird einmal als Ihr Image ihres Namens geholt, nach einer Frage |
| `port=PORT` | ein TCP-Port, auf dem es lauscht (wiederholbar); der Agent erreicht es unter `localhost:PORT` |
| `ready=PORT\|none`, `ready-timeout=S` | der Agent startet, sobald PORT Verbindungen annimmt (Standard: der erste Port, 60 s) |
| `env=KEY=WERT`, `env=KEY` | eine Variable (sichtbar auf dem Board und in der Projektdatei: nichts Geheimes), oder Ihre Variable KEY weitergereicht |
| `secret=KEY[=NAME]` | KEY aus dem Secret NAME von `sandbox-ai secrets` (Standard KEY); der Wert wird nie gezeigt oder geschrieben |
| `data=PFAD`, `keep=yes` | ein beschreibbarer Ordner (wiederholbar): ein tmpfs, der mit dem Lauf geht; mit `keep=yes` bei einem behaltenen Start ein Podman-Volume, das mit dem Start bleibt (`sandbox-ai delete` entfernt es) |
| `user=UID[:GID]` | der Benutzer, als der es läuft (Standard: der des Images, als Zahl) |
| `read-only=no` | ein beschreibbares Root-Dateisystem (Standard: schreibgeschützt) |
| `memory=`, `cpus=`, `pids=` | seine Limits (Standard `512m`, `1`, `256`) |
| `device=GERÄT` | ein Gerät dieses Rechners **nur für den Service** - die Sandbox des Agenten bekommt es nicht (wiederholbar): ein Pfad unter `/dev` oder `usb:VENDOR:PRODUCT[:SERIAL]`, geprüft wie `--device` |
| `cap=CAP[+CAP...]` | Linux-Capabilities **nur für den Service** (`podman --cap-add` nach `--cap-drop=ALL`; der Container des Agenten bekommt sie nie), jede aus `man 7 capabilities` oder `ALL`, mit oder ohne `CAP_`; keine wird wegen dessen abgelehnt, was sie erlaubt - der Start, `service add`, die App und das Web sagen einmal, was jede erlaubt (`NET_RAW`: jedes Paket des Netzes der Sandbox, und rohe Pakete an ihrer Firewall vorbei); ein Name, der keine ist, wird mit den ähnlichen abgelehnt; `sandbox-ai list --json` und der Plan nennen sie |
| `files=PFAD` | ein Ordner des Service, dessen Dateien in einen Ordner des Laufs auf diesem Rechner gehen (`LOGDIR/service-files/START/NAME-DATUM-ZEIT`, bleibt nach dem Lauf): `sandbox-ai service files START`, `service get START DATEI [--to PFAD\|-]` |
| `cmd=WÖRTER`, `entrypoint=WÖRTER` | Kommando (oder Entrypoint) des Images ersetzt: Wörter, wie eine Shell sie trennt (`cmd=redis-server --port 7000`), keine Shell führt sie aus, keine Kommas |
| `filter=BPF` | der Mitschnitt-Filter des Service `pcap` (`pcap:filter=tcp port 443`) |

Werte enthalten keine Kommas. Ein Service ist ein Container **im Podman-Pod
der Sandbox**: er teilt ihren Netzwerk-Namespace, also trifft alles, was er
sendet, auf dieselbe Firewall, denselben Verbindungs-Proxy, dieselbe
Allow-List, dieselben Rückfragen, denselben Kill Switch (`sandbox-ai net
cut`) und dasselbe VPN wie die Verbindungen des Agenten; seine Namensauflösung
geht an den Resolver und die hosts-Datei der Sandbox. Er bekommt im Netz
nichts, was der Agent nicht bekommt, und der Agent von ihm nichts als seine
Ports (eigene Prozesse, Dateien und Capabilities); was ein Netzwerk-Namespace
außer Adressen enthält, teilen sie ebenfalls: abstrakte Unix-Sockets (mit
`--gui` den des virtuellen Displays); und er teilt den IPC-Namespace des Pods
mit dem Container des Agenten (System-V-IPC, POSIX-Message-Queues). Er
startet **nachdem** der Supervisor der Sandbox Firewall und Proxy eingerichtet
hat (der Supervisor wartet auf ihn und seinen Ready-Port, bevor der Agent
läuft), und erst, wenn geprüft ist, dass er im User-Namespace des Pods liegt
(mit `--vpn` auch im Netzwerk-Namespace des VPNs mit dessen Kill Switch): Er
wird zuerst angelegt und initialisiert, nichts aus seinem Image läuft vorher;
er wird mit dem Lauf entfernt; seine Ausgabe bleibt im Log-Verzeichnis
(`service-NAME-LAUF.log`); `sandbox-ai logs START --service NAME [--follow]
[--lines N] [--json]` zeigt sie (während er läuft: `podman logs`, auf dem Rechner
des Starts). `sandbox-ai list` zeigt ihn mit seinem Zustand - `starting`,
`ready`, `exited` mit seinem Code (und seinen letzten Zeilen in den Teilen des
Starts), `restarting`, `gone` -; `sandbox-ai service restart START NAME`
startet seinen Container neu und wartet auf seinen Ready-Port. Die App (die
Zeile eines Service auf der Seite Sitzungen, sein Teil auf dem Board, während
er läuft) und das Web (die Teile des Starts) bieten Protokolle…, Service neu
starten und, mit `files=`, Mitschnitte… (Ordner öffnen, speichern unter,
Wireshark, wenn installiert; die Datei eines Hosts wird erst geholt). Er läuft
mit `--cap-drop=ALL` (nur `cap=` fügt welche hinzu),
`no-new-privileges`, schreibgeschütztem Root, den Volumes des Images als
tmpfs, eigenen Limits und immer mit einem numerischen Benutzer, der keine der
IDs ist, die die Firewall an ihren Prüfungen vorbeilässt (die des Proxys, des
Soundservers, von tor), und nicht die des Browsers der Sitzung (953, dessen
Sockets die Fragen als die des Browsers nennen); seine Ports können nicht die des Proxys, von DNS, von
Tor oder ein weitergeleiteter Host-Port sein. Die meisten Images laufen als
ihr eigener Benutzer ohne die Capabilities von root (`user=` der Benutzer des
Images; das Postgres-Image braucht `PGDATA` unterhalb des Datenordners).
Abgelehnt mit Bubblewrap (kein Pod), mit `--podman-url` (Ihre Images sind in
Podman dieser Maschine gepinnt), hinter Tor (ein ungeprüftes Image neben dem
Agenten, unter Podmans Systemaufruf-Filter statt dem von Firejail), für
Sandboxen von MCP-Servern und Helfern und im Sicherheitsmodus `paranoid`.
macOS: genauso, in der VM von podman machine.

**Die eigenen Services von sandbox-ai** (`sandbox-ai images templates`):
Containerfiles, die sandbox-ai mitbringt, einmal auf Ihrem Rechner gebaut
(`sandbox-ai images build-image NAME --builtin NAME`; ein Start, der eines
braucht, bietet den Build an, die App nach Rückfrage), UNCHECKED wie Ihre
Images. Jedes kann die Schlüssel mitbringen, mit denen sein Service startet -
`--service NAME` genügt dann; was Sie selbst angeben, ersetzt sie Schlüssel
für Schlüssel.

| Service | Was er ist | Er startet mit |
|---|---|---|
| `android-emulator` | Der Android-Emulator ohne Fenster (API 37, x86_64) mit `/dev/kvm` **nur für sich**: die Sandbox des Agenten bekommt kein Gerät. Der Agent startet, sobald Android gebootet hat, und erreicht ihn mit `adb connect android-emulator:5555` (der Name eines Service ist in der Sandbox das Loopback, wie `localhost`; mit `--allow-host-port 5037` daneben: `adb -P 5038 connect android-emulator:5555`, ein eigener adb-Server der Sandbox). Sein eigener adb-Server bleibt an Port 5039, mit dem Emulator darauf (`adb -P 5039 devices`; ein damit verbundener MCP-Server: `--mcp-service`). Sein AVD liegt in `/avd`: weg mit dem Lauf, oder mit einem behaltenen Start behalten (`keep=yes`). Sein Image wird aus Googles Emulator, einem Systemabbild und den platform-tools gebaut - die Pins aus `sandbox/recipes/android-dev/sdk.lock`, vom Build von `dl.google.com` geladen, etwa 2,7 GB - unter dem Android Software Development Kit License Agreement, das Sie beim Bauen akzeptieren (gefragt im Terminal und in der App; `--accept-android-sdk-license` für ein Skript; in den Modi `high` und `paranoid` wird nie gefragt). Nur x86_64-Rechner mit KVM: Google veröffentlicht in seinem SDK-Repository keinen Emulator für Linux arm64, und `podman machine` (macOS) hat kein `/dev/kvm` - dort ein Gerät verwenden, oder den Emulator des Rechners selbst über dessen adb-Server (`--allow-host-port 5037`) | `port=5555,port=5554,port=5550,port=5039,ready=5550,ready-timeout=600,data=/avd,memory=6g,cpus=2,pids=1024,device=/dev/kvm` |
| `adb` | Ein adb-Server für das USB-Gerät, das Sie ihm geben: `--service adb:device=usb:VENDOR:PRODUCT` (`sandbox-ai devices scan` zeigt sie). Der Agent bekommt `adb devices` unter `localhost:5037`, nie das USB-Gerät. Debians eigenes adb: nichts aus Googles SDK, keine Lizenz zu akzeptieren. Sein Schlüssel (den das Telefon Sie erlauben lässt) ist bei jedem Start neu, außer der Start wird behalten (`keep=yes`). Nicht zusammen mit `--allow-host-port 5037`; neben dem adb-Server des Rechners einen anderen Port geben: `--service adb:port=5038,env=ADB_PORT=5038,device=...`, dann `adb -P 5038 devices` | `port=5037,data=/adb,memory=256m,pids=128` |
| `pcap` | tcpdump 4.99.3 (Debian 12.12) neben dem Agenten: jedes Paket des Netzes der Sandbox (`-i any`, ohne Promiscuous-Modus) in rotierenden pcap-Dateien im Ordner des Laufs - `sandbox-ai service files START`, Mitschnitte… der App (Wireshark), der Download im Web. Läuft als eigener Benutzer (10001) nur mit `NET_RAW`, das ihm auch erlaubt, rohe Pakete an der Firewall vorbei zu senden. Größe: die Einstellung `pcap_limit` (MiB insgesamt, Standard 100, in höchstens 10 Dateien; `sandbox-ai defaults set pcap_limit 500`); `filter=` sein BPF-Filter; ein Neustart beginnt neue Dateien. Die Dateien enthalten, was über die Leitung ging: TLS bleibt verschlüsselt (was der Verbindungs-Proxy geöffnet hat, steht in seinem Verbindungs-Log, nicht hier) | `cap=NET_RAW,files=/pcap,memory=256m,pids=64` |
| `bench` | Eine Werkbank: Debian 13 (trixie, slim) mit root in einem eigenen Container, in der der Agent alles installiert, was seiner Sandbox fehlt - `apt-get install -y`, `pip install`, `npm install -g`, `cargo`. Der Agent erreicht sie mit `ssh bench` (auch `scp`, `sftp`, `rsync` nach `bench:`): sandbox-ai erzeugt für jeden Start ein Schlüsselpaar und einen Host-Schlüssel, legt den privaten Schlüssel, einen Eintrag `Host bench` und den festgelegten Host-Schlüssel in `~/.ssh` des Agenten (bei jedem Start neu geschrieben; der Rest der Dateien bleibt Ihrer) und den öffentlichen Schlüssel in den Service - kein Passwort, keine Agent-Weiterleitung, keine Port-Weiterleitung (dropbear, unter `127.0.0.1:2222`). `/work` ist dort der Workspace des Agenten, eingebunden wie beim Agenten (schreibgeschützt bleibt schreibgeschützt, `--hide` verbirgt auch dort). Ihr Netz ist genau das des Agenten: Firewall, Proxy (die CA des Laufs gilt dort), Freigaben, Notaus, VPN; eine Frage nach einer Paketquelle (Debian, PyPI, npm, crates.io) bietet **Die Paketquellen für diesen Lauf erlauben** - alle Quellen in einem Schritt (`sandbox-ai approvals allow ID --mirrors`, die App, das Web). Was installiert ist, bleibt bei einem behaltenen Start (Volumes über `/etc`, `/usr`, `/var`, `/opt`, `/root`, `/home`, `/srv`; `sandbox-ai delete START` entfernt sie); sonst geht es mit dem Lauf. root nur seines eigenen User-Namespaces, mit `CHOWN`, `DAC_OVERRIDE`, `FOWNER`, `FSETID` und ohne `SETUID`/`SETGID` (damit könnte er zum Benutzer des Proxys werden, an der Firewall vorbei): apt läuft als root, ein Paket-Skript, das den Benutzer wechselt, scheitert (fügen Sie `cap=SETUID+SETGID` selbst hinzu, wenn Sie das hinnehmen) | `port=2222,keep=yes,read-only=no,memory=2g,cpus=2,pids=1024,cap=CHOWN+DAC_OVERRIDE+FOWNER+FSETID,data=/var,data=/opt,data=/root,data=/home,data=/srv` |
| `showcase-web` | nginx 1.28.0 für die Showcase-Presets | - |

**Eine Variante auf einem eigenen Basis-Image** (`images new NAME --from
AGENT --base IMAGE`, `images extend VARIANTE --base IMAGE|--no-base`):
`sandbox-ai build VARIANTE` bereitet zuerst Ihr Image vor (root,
`/etc/ld.so.preload` abgelehnt, was die Einrichtung der Sandbox als root
ausführt - Python, bash, util-linux, libc - aus Debians Archiv neu
installiert, Node.js 18 oder neuer ergänzt, wenn es fehlt), baut das
Containerfile des Agenten darauf (`localhost/AGENT-sandbox-VARIANTE:base`,
nichts geholt außer dem Image von uv) und dann die Erweiterung der Variante.
Die Schichten des Agenten sind für **Debian 12 (bookworm)** gemacht, wie das
Standard-Image: andere Systeme werden schon bei der Wahl der Basis abgelehnt
(die meisten Images haben ein `-bookworm`-Tag), ebenso Images, deren
Konfiguration Loader-Variablen setzt. **Vertrauen**: der Supervisor der
Sandbox selbst - ihre Firewall, ihr Verbindungs-Proxy und ihre Rückfragen -
läuft mit den Programmen dieses Images, ein darauf angelegtes Image könnte sie
also aushebeln; nutzen Sie nur Images, denen Sie wie dem Standard-Image
vertrauen. Der Kill Switch eines VPN (sein eigener Container) und Podmans
Isolation halten trotzdem. Die Sicherheitsmodi `high` und `paranoid` lehnen
eine solche Variante ab; jeder Start mit ihr sagt UNCHECKED.

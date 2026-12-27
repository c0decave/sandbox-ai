# SSH-Schlüssel, die der Agent nie sieht

[English](../ssh.md) · [Übersicht der Anleitung](README.md) · [README](../../../README_DE.md)

Ein mit `sandbox-ai ssh-keys` verwahrter SSH-Schlüssel bleibt im Speicher eines Containers, nie beim Agenten. Standard seit 0.2.78: der **SSH-Proxy** - gewöhnliches `ssh`, `scp`, `sftp`, `git`; alles aufgezeichnet, live beobachtet, mit Eingaben versehen und von Ihnen beendet.

- [Die drei Modi](#die-drei-modi)
- [Schnellstart](#schnellstart)
- [Was aufgezeichnet wird: alles, nicht geschwärzt](#was-aufgezeichnet-wird-alles-nicht-geschwärzt)
- [Zusehen, tippen, beenden: live](#zusehen-tippen-beenden-live)
- [Shells und Weiterleitungen](#shells-und-weiterleitungen)
- [Hostschlüssel und Kryptografie](#hostschlüssel-und-kryptografie)
- [So funktioniert es](#so-funktioniert-es)
- [Grenzen](#grenzen)

## Die drei Modi

| Modus | Was der Agent bekommt | Was Sie sehen |
|---|---|---|
| `proxy` (Standard) | gewöhnliches `ssh`, `scp`, `sftp`, `git`, `rsync -e ssh` zu den Zielen des Schlüssels, kein Werkzeug, kein Schlüssel | alles: Eingaben und Ausgaben, Befehle, Dateien, Weiterleitungen; Live-Ansicht, Tippen und Beenden |
| `mcp` | die Werkzeuge `ssh_exec`, `ssh_upload`, `ssh_download`, ... eines MCP-Servers ([MCP-Server](mcp.md#ssh-schlüssel-die-der-agent-nie-sieht-sandbox-ai-ssh-keys)) | jeden Aufruf, mit Regeln und Fragen (was nur liest, läuft sofort, der Rest wird erfragt) |
| `agent` | einen SSH-Agent-Socket ([Schlüssel-Container](mcp.md#ssh-schlüssel-modus-agent-ein-schlüssel-container-mit-agent-socket-nur-auf-wunsch)) | jede Signatur; nicht die Sitzung (sie ist verschlüsselt) |

- Ein vor 0.2.78 verwahrter Schlüssel behält seinen Modus; ein Eintrag ohne Modus bekommt `proxy`. Ändern: `ssh-keys add ... --replace --mode ...`.
- `ssh-keys add NAME --secret GEHEIMNIS --for ZIEL --key-file DATEI` legt die Datei des Schlüssels selbst als dieses Geheimnis ab (kein `base64 … | secrets set` vorher); ein schon vorhandenes Geheimnis dieses Namens wird abgelehnt.
- Der Modus ist eine Wahl pro Schlüssel; ein Start kann Schlüssel verschiedener Modi benutzen.

## Schnellstart

```bash
base64 < ~/.ssh/deploy_ed25519 | tr -d '\n' | sandbox-ai secrets set DEPLOY_KEY    # der private Schlüssel als Geheimnis (ohne Passphrase)
sandbox-ai ssh-keys add deploy --secret DEPLOY_KEY --for deploy@www.example.org \
    --known-host "www.example.org ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIExampleExampleExampleExampleExampleExample"
sandbox-ai build ssh                                                    # das Image, einmal (asyncssh, liboqs)
sandbox-ai claude --ssh-key deploy                                      # darin: ssh www.example.org, scp, git ... wie gewohnt
```

- Der Agent schreibt `ssh www.example.org`, mehr ändert sich für ihn nicht: Seine Sandbox hat zwei schreibgeschützte Dateien, `/etc/ssh/ssh_config.d/sandbox-ai.conf` (der Name jedes Ziels führt zu `127.0.0.1:221NN`) und `/etc/ssh/ssh_known_hosts` (der Schlüssel des Proxys dieses Laufs).
- Ein Start braucht Podman (der Proxy ist ein Container im Pod der Sandbox; Bubblewrap und `--podman-url` haben keinen Pod: dort Modus `mcp`) und das Log-Verzeichnis des Laufs.
- Die Ziele werden für den Proxy und den Agenten auf ihren Ports geöffnet (`--allow-tcp`, Quelle „ssh key NAME" in Freigaben › Jetzt erlaubt); ein öffentlicher Git-Host ist nie ein Ziel (dorthin führt HTTPS mit einem [Git-Login](network.md#git-logins-im-proxy-sandbox-ai-git-logins)).

## Was aufgezeichnet wird: alles, nicht geschwärzt

- **Shells und Befehle:** getippte Eingaben *und* Ausgaben, als [asciicast v2](https://docs.asciinema.org/manual/asciicast/v2/) pro Sitzung (`s0001.cast`; `asciinema play` spielt sie ab). Ein an einer Eingabeaufforderung getipptes Passwort steht nicht darin (ein Terminal gibt es nicht aus); ein Geheimnis, das das Ziel ausgibt, schon.
- **Befehle (`ssh host cmd`, `git` über ssh):** der Befehl, seine Ausgabe, seine Eingabe, sein Exit-Status.
- **SFTP und `scp`:** jede Operation, und jede Datei **einmal** (Pfad, Hoch- oder Herunterladen, Bytes, Sekunden), nicht jeder Block; der Inhalt wird nicht aufbewahrt.
- **Weiterleitungen:** jede Anforderung und jede Verbindung, und die Bytes je Richtung am Ende; der Inhalt wird nicht aufbewahrt.
- **Nicht geschwärzt, auch mit `redact_activity` an nicht.** Das ist eine Entscheidung: alles, keine Maskierung. Die Aufzeichnungen sind Dateien Ihres Benutzers im Log-Verzeichnis des Laufs (`ssh-ZEIT-LAUF/`, neben `connections-ZEIT-LAUF.jsonl`), für die Sandbox so unsichtbar wie dieses Log, und sie bleiben auf diesem Rechner.
- Die Aufzeichnung einer Sitzung ist begrenzt (16 MiB; der Rest wird gezählt, ein Ereignis sagt es) und die eines Laufs auch (1 GiB) sowie ihre Anzahl (5000: eine Schleife von Sitzungen würde die Platte mit kleinen Dateien füllen). Der Proxy nimmt 64 Verbindungen des Agenten gleichzeitig an; die nächste wird abgewiesen.
- Was ein Terminal von einer Aufzeichnung bekommt (`watch`, `replay`), läuft als ein Strom durch den strengen Terminalfilter der Sandbox: kein Titel, keine Zwischenablage, kein Link und keine Antwortanforderung des Ziels, wie auch immer es in Stücke geteilt ist.
- `sandbox-ai ssh-keys log [LAUF]` listet die Verwendungen (Anmeldungen, Befehle, Übertragungen, Weiterleitungen, die Fragen, die Sie beantwortet haben).

## Zusehen, tippen, beenden: live

```bash
sandbox-ai ssh-keys sessions brisk-otter-lantern                  # laufende und beendete Sitzungen (auch eines beendeten Laufs; ohne Namen: jede laufende Sandbox)
sandbox-ai ssh-keys watch brisk-otter-lantern s0001               # was die Sitzung zeigt, von Anfang an, dann live
sandbox-ai ssh-keys watch brisk-otter-lantern s0001 --type        # ... und was Sie tippen, geht hinein (Strg-] beendet)
sandbox-ai ssh-keys inject brisk-otter-lantern s0001 "ls -l" --enter
sandbox-ai ssh-keys kill brisk-otter-lantern s0001                # oder --all
sandbox-ai ssh-keys replay brisk-otter-lantern s0001 --speed 2    # oder --text: ein Protokoll
```

- Was Sie tippen, ist in der Aufzeichnung **als Ihres markiert** (eine Markierung davor; `replay --text` sagt „human typed").
- Die Seite Sitzungen der App hat ein Feld **SSH-Sitzungen** (sichtbar, solange eine laufende Sandbox einen SSH-Proxy mit Sitzungen hat): Zusehen und Zusehen und tippen und Abspielen öffnen je einen Terminal-Tab der App, Tippen… schreibt eine Zeile in die Sitzung, Sitzung beenden… beendet sie; das Rechtsklick-Menü hat dieselben Befehle. Die Weboberfläche hat die Seite **SSH-Sitzungen**: sie listet die Sitzungen und spielt eine Aufzeichnung ab (als Text, ohne Steuersequenzen); Zusehen und Zusehen und tippen öffnen einen Terminal-Tab der Seite, Tippen… und Beenden… gibt es dort auch.
- Ein Abspielen schreibt den aufgezeichneten Text ohne die Sequenzen, die ein Terminal etwas tun lassen (Titel, Zwischenablage), in Ihr Terminal; `--raw` schreibt ihn unverändert.
- Eine Sitzung beenden schließt das ssh des Agenten (er sieht eine geschlossene Verbindung); nichts zu beenden lässt alles wie es war.

## Shells und Weiterleitungen

- Interaktive Shells, `-L`, `-D` und `-R` sind **alle erlaubt und nur aufgezeichnet**: keine Frage, keine Ablehnung.
- Eine `-L`- oder `-D`-Verbindung wird **von der Seite des Ziels** geöffnet (nicht von der Sandbox): Der Agent erreicht, was das Ziel erreicht.
- Eine `-R`-Weiterleitung lässt das **Ziel lauschen**; was sich dorthin verbindet, erreicht den Loopback der Sandbox (wohin das ssh des Agenten dort verbindet). Beides wird so aufgezeichnet.
- Abgelehnt: Agent-Weiterleitung, X11-Weiterleitung, jedes Subsystem außer `sftp` und Unix-Socket-Listener.
- Ein eigenes `ProxyJump`/`ProxyCommand` des Agenten ist seine Sache; die beiden Dateien von sandbox-ai setzen keines.

## Hostschlüssel und Kryptografie

- Der Hostschlüssel des Ziels wird mit `--known-host "HOST SCHLÜSSELTYP SCHLÜSSEL"` **festgehalten** (was `ssh-keyscan` ausgibt). Ohne ihn fragt die erste Verbindung Sie mit dem Fingerabdruck (`ssh-pin-host`; für den Lauf gemerkt): nie Vertrauen beim ersten Mal ohne Frage.
- **Standardmäßig nur modern.** Schlüsselaustausch `mlkem768x25519-sha256`, `sntrup761x25519-sha512` (über liboqs), `curve25519-sha256`; Chiffren `chacha20-poly1305@openssh.com`, `aes256-gcm@openssh.com`, `aes128-gcm@openssh.com`; Hostschlüssel ed25519, ecdsa, `rsa-sha2-512/256`.
- Der Container des Proxys hat einen eigenen Ordner für seine Fragen, nicht den Freigabe-Ordner des Laufs: Der Launcher trägt seine zwei Arten (`ssh-pin-host`, `ssh-legacy-crypto`) unter IDs des Laufs hinüber und Ihre Antwort zurück, ein kompromittierter Proxy kann also die Fragen des Verbindungsproxys oder des Supervisors nicht beantworten.
- Ein **Legacy-Ziel** (ohne curve25519-Schlüsselaustausch oder ohne AEAD-Chiffre) wird **einmal pro Lauf und Host gefragt** (Art `ssh-legacy-crypto@HOST`); erlaubt, wird nur mit SHA-2, ECDH/DH und AES-CTR gesprochen (nie SHA-1 oder CBC) und jede Verbindung mit einer Warnung protokolliert.
- Die Seite des Agenten hat **keine Anmeldung** (der Proxy lauscht nur auf dem eigenen Loopback der Sandbox); die Anmeldung beim Ziel geschieht mit dem echten Schlüssel, wenn das ssh des Agenten sich verbindet - eine fehlgeschlagene Anmeldung ist für den Agenten eine fehlgeschlagene Verbindung.

## So funktioniert es

- Ein Container pro Schlüssel (`POD-service-sp-NAME`) des SSH-Images neben dem Agenten: schreibgeschütztes Root, keine Capabilities, no-new-privileges, im Netz der Sandbox (deren Firewall, Erlaubnisliste, Notschalter und VPN gelten auch für ihn).
- Der Schlüssel kommt in der Umgebung des Containers beim Start an, wird in den Speicher gelesen und aus der Umgebung entfernt; er ist nie eine Datei dieses Rechners oder der Sandbox.
- Die Aufzeichnungen und ein Steuer-Socket sind Ordner dieses Rechners, nur in diesen Container eingehängt; unter macOS liegt der Steuer-Socket im eigenen tmpfs des Containers (in einem in die VM geteilten Ordner lässt sich kein Socket anlegen), die Befehle laufen dort über `podman exec`.
- Der Proxy ist [asyncssh](https://github.com/ronf/asyncssh) (EPL-2.0 OR GPL-2.0+), per Hash festgelegt mit `cryptography`; liboqs wird aus seinem festgelegten Release gebaut ([THIRD-PARTY.md](../../../THIRD-PARTY.md)). Entwurf: [docs/design/ssh-proxy.md](../../design/ssh-proxy.md).

## Grenzen

- Der Proxy parst, was der Agent sendet (SSH, SFTP, scp); asyncssh ist eine junge Abhängigkeit mit häufigen Sicherheitskorrekturen, das Image wird deshalb neu gebaut (`sandbox-ai build ssh`), wenn eine festgelegt wird.
- Eine Shell lässt sich nicht Befehl für Befehl beurteilen: Sie entscheiden pro Sitzung (zusehen, tippen, beenden).
- SFTP-Erweiterungen (copy-data, hardlink) werden nicht weitergegeben (Clients weichen aus); kein `ProxyJump` durch den Proxy; Schlüssel mit Passphrase und Hardware-Schlüssel werden nicht unterstützt.
- `ssh-keys attach` kann einer laufenden Sandbox keinen Proxy geben (Pod und Einhängungen stehen mit dem Start fest): neu starten mit `--ssh-key NAME`, oder Modus `mcp` benutzen.
- Ein Aufzeichnungsordner pro Lauf; die Aufzeichnungen beendeter Läufe bleiben beim Log-Verzeichnis, bis Sie es löschen.

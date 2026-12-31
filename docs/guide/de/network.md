# Netzwerk, VPN und Proxy

[English](../network.md) · [Übersicht der Anleitung](README.md) · [README](../../../README_DE.md)

Was der Agent erreichen darf: Netzwerkrichtlinie, VPN und Tor und der Verbindungs-Proxy, der jede Anfrage prüft.

**Auf dieser Seite**

- [Netzwerkregeln](#netzwerkregeln)
  - [Git-Logins im Proxy (sandbox-ai git-logins)](#git-logins-im-proxy-sandbox-ai-git-logins)
  - [Veröffentlichen in Registries und Forges (sandbox-ai publish-logins, --publish)](#veröffentlichen-in-registries-und-forges-sandbox-ai-publish-logins---publish)
  - [Identitäten (sandbox-ai identities, --identity)](#identitäten-sandbox-ai-identities---identity)
  - [Netzwerk einer laufenden Sandbox ändern](#netzwerk-einer-laufenden-sandbox-ändern)
  - [Speichern, was ein Lauf bekam, wenn er endet](#speichern-was-ein-lauf-bekam-wenn-er-endet)
  - [Der Kill-Switch: das Netz einer laufenden Sandbox kappen](#der-kill-switch-das-netz-einer-laufenden-sandbox-kappen)
- [VPN](#vpn)
- [Verbindungs-Proxy](#verbindungs-proxy)
  - [Paketwächter](#paketwächter)
  - [Lieferketten-Prüfung](#lieferketten-prüfung)
  - [DNS-Sperrlisten](#dns-sperrlisten)
  - [Geheimniswächter](#geheimniswächter)

**Auf einen Blick**

- **Standardmäßig gesperrt:** jeder Start hat ein eigenes Netzwerk-Namespace mit nftables; erlaubt sind nur die Provider-Hosts des Agenten, auf TCP/443, und es gibt kein DNS ([Netzwerkregeln](#netzwerkregeln)).
- **Mehr öffnen, per Option:** `--allow-pypi`, `--allow-github`, `--allow-npm`, `--allow-host NAME`, `--allow-domain DOMAIN` oder ein Bündel mit `--profile development`; `--offline` schließt alles, `--egress-all-allow` öffnet alles.
- **Alles andere wird zur Frage** auf Ihrem Desktop statt zu einem stillen Fehler ([Freigaben](approvals.md#rückfragen-und-browser-anfragen)).
- **Laufende Sandbox:** ihr Netzwerk ohne Neustart ändern ([Netzwerk einer laufenden Sandbox ändern](#netzwerk-einer-laufenden-sandbox-ändern)); sofort kappen mit dem [Kill-Switch](#der-kill-switch-das-netz-einer-laufenden-sandbox-kappen).
- **Tor- und VPN-Profile:** [VPN](#vpn). **Der Verbindungs-Proxy** protokolliert jede Anfrage, prüft jeden `git push` und setzt Geheimnisse erst auf der Leitung ein: [Verbindungs-Proxy](#verbindungs-proxy).

## Netzwerkregeln

Jeder Aufruf erhält einen eigenen Netzwerk-Namespace mit nftables,
**standardmäßig gesperrt**. Nur die Provider-Hosts des Agenten werden beim
Start aufgelöst, in `/etc/hosts` festgeschrieben und auf **TCP/443** erlaubt.
Standardmäßig gibt es in der Sandbox kein DNS.

| Agent | Standardziele für HTTPS |
|---|---|
| Codex | `api.openai.com`, `chatgpt.com`, `auth.openai.com` |
| Claude | `api.anthropic.com`, `console.anthropic.com`, `claude.ai`, `claude.com`, `platform.claude.com` |
| OpenCode, OpenCode 2 | `opencode.ai` |
| Hermes | `portal.nousresearch.com`, `inference-api.nousresearch.com` |
| DSH | `api.deepseek.com`, `platform.deepseek.com` |
| Qwen Code | `chat.qwen.ai`, `portal.qwen.ai`, `dashscope.aliyuncs.com`, `dashscope-intl.aliyuncs.com` |
| Mistral Vibe | `api.mistral.ai` (seine Konto-Hosts console, auth und chat auf mistral.ai: `--vibe-enable account`) |
| ZCode | `api.z.ai` (die OpenAI-kompatible API des Coding Plans; `--zcode-enable catalog\|account\|packages` öffnen `zcode.z.ai`, `cdn-zcode.z.ai`, seine Login-Hosts, GitHub und npm für Plugins - nie seine Ereignis- und Feedback-Pfade) |
| Goose, OpenHands, nanobot, Letta Code, Pi, oh-my-pi | keine: ihr Modell kommt mit `--api-key` oder `--llm`, die seinen Host öffnen |

Sobald `api.anthropic.com` erlaubt ist, werden auch Anthropics veröffentlichte
Ingress-Netze `160.79.104.0/23` und `2607:6bc0::/48` auf TCP/443 freigegeben;
so bleibt die API bei DNS-Wechseln während langer Sitzungen erreichbar. OpenAI
veröffentlicht keine festen Netze; diese Ziele bleiben per DNS festgeschrieben.

| Option | Wirkung |
|---|---|
| `-p`, `--profile NAME` | Ein benanntes Bündel (mehrfach): `development` = Anbieter + PyPI + GitHub + APIs von OpenAI und Anthropic; `frontier` = `--frontier`; `dns`, `egress-all`, `offline` = die Optionen unten. Der Wizard nutzt dieselben Profile. |
| `-f`, `--frontier` | Zusätzlich alle OpenAI- und Anthropic-Ziele oben erlauben, für jeden Agenten. |
| `-y`, `--allow-pypi` | `pypi.org`, `files.pythonhosted.org` |
| `-g`, `--allow-github` | `github.com`, `api.github.com`, `codeload.github.com`, `raw.githubusercontent.com`, `objects.githubusercontent.com`, `release-assets.githubusercontent.com` |
| `-gl`, `--allow-gitlab` | `gitlab.com`, `registry.gitlab.com` |
| `-ak`, `--allow-kernel-org` | `kernel.org`, `www.kernel.org`, `git.kernel.org`, `cdn.kernel.org`, `mirrors.kernel.org`, `lore.kernel.org` |
| `-dd`, `--allow-duckduckgo` | `duckduckgo.com`, `html.duckduckgo.com`, `lite.duckduckgo.com`, `links.duckduckgo.com`, `api.duckduckgo.com` |
| `-an`, `--allow-npm` | `registry.npmjs.org` |
| `-A`, `--allow-host NAME` | Namen auflösen und festschreiben; TCP/443 erlauben. Groß- und Kleinschreibung zählen nicht (`Example.org` ist `example.org`). `*.DOMAIN` erlaubt jeden Namen unter DOMAIN (siehe unten). |
| `-ad`, `--allow-domain DOMAIN` | DOMAIN und jeden Namen darunter: genau `--allow-host DOMAIN --allow-host '*.DOMAIN'`, mit denselben Prüfungen (siehe unten). |
| `-sw`, `--allow-shared-wildcard '*.DOMAIN'` | Eine Wildcard unter einem geteilten Dienst, bei dem jeder einen Namen mieten kann (`*.blob.core.windows.net`): Die Angabe hier ist Ihre Bestätigung dieses Risikos (siehe unten). |
| `-ys`, `--yes` | Die Risikofrage des Starts mit Ja beantworten, für Skripte (eine Wildcard unter einem geteilten Dienst, mit `--allow-host` angegeben). |
| `-a`, `--allow-net IP_ODER_CIDR` | Jeder Port und jedes Protokoll einer Adresse oder eines Netzes; `--allow` ist sein älterer Name (gilt weiter überall: Befehlszeile, Projektdateien, Vorlagen, Board-Dateien). |
| `-t`, `--allow-tcp IP:PORT` | Genau einen TCP-Port auf einer Adresse (IPv6: `[ADR]:PORT`). `NAME:PORT`: diesen Port auf jeder Adresse, auf die der Name zeigt, jetzt und später (er folgt dem Namen; auch einer privaten - Sie haben ihn genannt). |
| `-u`, `--allow-udp IP:PORT` | Einen UDP-Port auf einer Adresse (`[ADR]:PORT`; `IP:ERSTER-LETZTER`, bis 64 Ports), durch das UDP-Relay des Verbindungsproxys: jedes Datagramm mitgeschnitten (siehe [UDP-Ziele](#udp-ziele)). |
| `-P`, `--allow-host-port PORT` | Podman: `127.0.0.1:PORT` in der Sandbox erreicht denselben Port am Host-Loopback (mehrfach). |
| `-R`, `--dns` | Echtes DNS über `1.1.1.1` und `8.8.8.8` (nur UDP/TCP 53 zu diesen). |
| `-ns`, `--nameserver IP` | Stattdessen diesen Resolver nutzen (mehrfach; impliziert `--dns`). |
| `-E`, `--egress-all-allow` | Jedes ausgehende Ziel und jeden Port erlauben; impliziert `--dns`. |
| `-nd`, `--no-provider-defaults` | Standardziele des Agenten entfernen. |
| `-o`, `--offline` | Überhaupt kein externes Netz. |
| `-sn`, `--subnet CIDR` | Das eigene IPv4-Netz der Sandbox im Standardnetz (beide Backends): die Sandbox `.100`, Gateway `.2`; siehe unten. |
| `-s6`, `--subnet6 CIDR` | Podman: das eigene IPv6-`/64` der Sandbox (`::100`, Gateway `::2`). |
| `-nw`, `--network NAME`, `-ip`, `--ip`, `-i6`, `--ip6` | Podman: bestehendes privates Netz, statische Adressen. |

**Ein Name, der beim Start nicht aufgelöst wird.** Jeder erlaubte Name wird einzeln abgefragt (bei ausbleibender Antwort mehrfach wiederholt, insgesamt etwa 12 Sekunden). Danach:

- **Nötige Namen** (die Provider-Hosts des Agenten, der Host eines `--api-key`, der `--llm`-Server): Der Start wird in einem Block abgelehnt. Er nennt die Namen, den Fehler in Worten ("no answer from the resolver", "the name does not exist"), ob die anderen aufgelöst wurden und was hilft.
- **Jeder andere erlaubte Name** (`--allow-host`, eine Host-Gruppe, die Projektdatei, immer genehmigte Namen): Der Start geht weiter und sagt einmal "N of M allowed names do not resolve now".
  - Der Name ist freigegeben, aber nicht festgeschrieben. Bei der ersten Abfrage des Agenten löst der Launcher ihn auf dem Host auf und schreibt ihn fest (nur öffentliche Adressen; mit `--ask off` antwortet niemand, dann öffnet `net allow` ihn).
  - `net show` und *Jetzt erlaubt* der App markieren ihn als "noch nicht aufgelöst".
  - Ein Name, den es nicht gibt (NXDOMAIN), wird so genannt (Tippfehler oder verschwundener Host) und im Lauf nicht erneut abgefragt.
- **Kein Name löst sich auf:** kein DNS im Netz von Podman (oder auf diesem Host). Eine Meldung, auch ob der eigene Resolver dieses Hosts antwortet (dann erreicht pasta ihn nicht: ein Stub auf 127.0.0.53, ein VPN, das den Resolver übernommen hat). `sandbox-ai doctor` prüft beides (*DNS*).

Ein Neustart (`resume --restart`, Neu starten in der App, `mode --restart`, `agents add --restart`) löst die nötigen Namen auf, bevor er die laufende Sitzung stoppt; lösen sie sich nicht auf, läuft sie weiter wie bisher.

**Aufweitung, kurz**

- `--dns` löst Namen auf, öffnet aber keine Adressen. Resolver können Daten in Abfragenamen hinaustragen, deshalb ist es eine bewusste Aufweitung.
- `--egress-all-allow` hält eingehenden Verkehr und Weiterleitung geschlossen und diesen Host selbst verborgen, aber das lokale Netz ist erreichbar, auch Dienste, die der Host an seinen LAN-Adressen anbietet.
- **Dieser Host selbst, in jedem Modus außer `open`:** sein Loopback und die Adressen, die zu ihm führen - `host.containers.internal` von Podman (`169.254.1.2`), das Gateway von slirp4netns (`10.0.2.2`, die `.2` von `--subnet`), auf einem Mac `192.168.127.254` von podman machine (das eigene `127.0.0.1` des Macs) und sein Gateway `192.168.127.1` (gvproxy, dessen API Ports zum Mac weiterleitet). Weder `--egress-all-allow` noch ein Bereich (`--allow 0.0.0.0/0`, beim Start oder während des Laufs) erreicht sie, für den Agenten, den Proxy und die MCP-Server der Sitzung gleich: nur `--allow-host-port PORT` und ein Paar, das Sie nennen (`--allow-tcp ADRESSE:PORT`, eine beantwortete Rückfrage). Eine Ablehnung ist ein geschlossener Port, festgehalten in `egress-denied.jsonl`.
- **Namen im Modus `open`** löst der eigene Resolver dieses Hosts auf, wie auf dem Host (auch LAN-Namen): der Weiterleiter von pasta `169.254.1.1` (in podman machine der Resolver der VM, gvproxy, der den des Macs fragt), der von slirp4netns `10.0.2.3` (mit `--subnet` dessen `.3`); jeder schickt die Anfrage an die Nameserver aus `/etc/resolv.conf` dieses Hosts, auch an ein systemd-resolved `127.0.0.53`. `--nameserver` gewinnt; `lax` und `--dns` fragen `1.1.1.1` und `8.8.8.8`. Der Plan zeigt ihn als `host_resolver`.
- Der Sicherheitsmodus `open` zeigt auch den Loopback des Hosts: `169.254.1.3` mit Podman unter Linux (pasta 2024_08_21 oder neuer), das Gateway `10.0.2.2` mit Bubblewrap, `192.168.127.254` (das eigene `127.0.0.1` des Macs) über podman machine ([Sicherheitsmodi](security.md#sicherheitsmodi)).
- `127.0.0.1` ist die Sandbox selbst, außer Ports, die mit `--allow-host-port` geöffnet sind.
- Die IP-Filterung kann Domains nicht unterscheiden, die sich CDN-Adressen teilen; der Verbindungsproxy schon: Eine TLS-Verbindung zu einer Adresse, die für die Hosts des Laufs geöffnet ist, muss einen von ihnen nennen (ein anderer Name wird nachgefragt oder abgelehnt), ebenso der Host-Header jeder Anfrage. Auf einer Adresse, die Sie selbst geöffnet haben (`--allow-tcp`, `--allow-net`, eine von Ihnen genehmigte Verbindung), wird ein dort neuer Name (der TLS-Servername oder der Host von einfachem HTTP; nicht der Name, den die Frage der genehmigten Verbindung zeigte) einmal nachgefragt - einmal, für diesen Lauf oder immer erlauben (immer merkt sich den Namen, nicht die Adresse); eine Ablehnung bekommt der Client gesagt (`403`, `sandbox-ai: refused: ...`; bei TLS in einem Handshake der Sitzungs-CA), nie ein bloßes Schließen. `--decide address-names[@ADRESSE]=allow` lässt dort jeden Namen ohne Rückfrage durch, protokolliert (die Pentest-Profile *everything* setzen das: eine Host-Header-Injection ist der Test), und die Frage bietet das für ihre Adresse an (`sandbox-ai approvals allow ID --all-of-kind --host`, für den Lauf oder mit `--keep` gemerkt); mit `--ask off`, `--ask allow` oder bei erlaubtem gesamtem ausgehendem Verkehr wird nichts gefragt, und das Verbindungsprotokoll nennt jeden dort benutzten Namen. Ohne Proxy (`--no-proxy`) entscheidet allein die Adresse.
- Podman nutzt `pasta`, Bubblewrap `slirp4netns`; es werden keine Ports veröffentlicht.
- **Ein Ziel, das niemand erlaubt hat, schließt nie einen Handschlag mit dem Proxy ab** (das SYN-Tor): sein SYN wird gehalten, während Sie gefragt werden (`connecting`, nie `established`), und mit einem Reset beantwortet, sobald es abgelehnt oder nicht gefragt wird. Ohne Fragen (`--ask off`) wird die Ablehnung trotzdem festgehalten: das Ziel steht in `egress-denied.jsonl` (Seite Aktivität, `sandbox-ai logs`) - nicht im Verbindungsprotokoll des Proxys, der es nie sah. Mit einem Wildcard und echtem DNS (`--dns`, `--nameserver`) ist das Tor für den Lauf aus und der Start sagt es.
- **Ein Scan einer Adresse, die niemand erlaubt hat, ist eine Frage** (0.2.84): die Ports, die dort gerade warten, sind eine Frage für die Adresse (die Antwort, auch "immer", gilt für jeden genannten Port; einer, der kommt, während sie offen ist, wird mit der nächsten gefragt), und das Tor hält höchstens 8 Fragen offen, damit eine Anfrage oder ein Push des Laufs noch gefragt wird. Nach den 512 Abfragen unter einem Wildcard (Subdomain-Suche) scheitern die nächsten Namen dort (`SERVFAIL`, nicht "kein solcher Name"), und die Blockiert-Liste des Laufs sagt es einmal.
- **Ein Portscan einer erlaubten Adresse sieht den echten Zustand jedes Ports** (zuerst wählen, 0.2.84): eine Verbindung zu dem, was `--allow-net`, `--allow-tcp` oder eine genehmigte Adresse mit Port durchlassen, wird gehalten, bis der Proxy das Ziel selbst angewählt hat - offen: der Handschlag wird fertig (der Proxy nimmt seine eigene Verbindung, das Ziel sieht eine); geschlossen: `connection refused`; nicht erreichbar: `no route to host`; keine Antwort in 5 s: sie bleibt gehalten (gefiltert). Jede Antwort gilt 30 s (offen: eine Stunde, korrigiert vom nächsten abgelehnten Anwählen). Die erste Verbindung zu einer neuen Adresse mit Port wartet etwa eine Sekunde (der Client schickt sein SYN erneut); HTTPS eines erlaubten Namens, der Server von `--llm`, Nameserver und Host-Ports werden nicht zuerst angewählt, und ein Lauf hinter Tor wählt nie zuerst (tor beantwortet jeden Handschlag selbst). Keine Raw-Sockets: `nmap -sS`/`-sU` laufen nicht, nehmen Sie `nmap -sT -Pn` (ohne `-Pn` pingt nmap zuerst die Ports 80 und 443). Ohne das Tor (Wildcard mit echtem DNS, siehe oben) zeigt jeder erlaubte Port offen.
- **Ein Scan nimmt der Modellverbindung nicht ihren Platz** (0.2.84): der Proxy bedient 512 Verbindungen zugleich; 32 davon sind für die benannten Ziele des Laufs reserviert (HTTPS eines erlaubten Namens - das des Modellanbieters -, `--allow-tcp`, Host-Ports), und eine Adresse hält höchstens 256. Darüber hinaus wird eine Verbindung sofort zurückgesetzt, das Verbindungsprotokoll sagt wie viele, und beim ersten Mal sagt es eine Ressourcenwarnung (Sicherheitsprüfungen). Halten Sie Scanner darunter (weniger parallele Proben für nmap, weniger Threads für ffuf oder gobuster).
- **Ein Bereich mit einer eigenen Adresse dieses Rechners wird beim Start gesagt** (0.2.84): `--allow 192.168.1.0/24`, während dieser Rechner 192.168.1.11 hat (eine zweite Adresse, eine Container-Bridge), lässt die Sandbox erreichen, was dort auf diesem Rechner lauscht, an `--allow-host-port` vorbei. Der Start warnt und nennt beides; engen Sie den Bereich ein, wenn das nicht gewollt ist.
- **Ein Metadatendienst einer Cloud, den Sie öffnen, wird gesagt** (0.2.91): `--allow-net 169.254.0.0/16` (jeder Bereich und jede Schreibweise, die 169.254.169.254, fd00:ec2::254 oder die Metadaten-Adresse einer anderen Cloud enthält) und `--allow-tcp 169.254.169.254:80` bleiben offen - Sie haben sie genannt - mit einer Warnung beim Start, bei `net allow` und in der Bestätigung der App und der Weboberfläche: auf einer Cloud-VM kann die Sandbox dort die Cloud-Zugangsdaten dieses Rechners nehmen (seine Instanzrolle, Tokens). Einem Namen wird dorthin nie gefolgt. MCP-Server folgen derselben Regel (siehe die MCP-Anleitung).
- **Ein erfolgreiches `connect()` beweist keine Erreichbarkeit** (ein Fund des Containment-Tests 2026-12, PENT-02). Bei `slirp4netns` (Bubblewrap) wird der TCP-Handshake lokal abgeschlossen, daher gelingt `connect()` zu einer verbotenen Adresse oder einem verbotenen Port - aber kein Byte erreicht das Ziel: Firewall und Verbindungs-Proxy lehnen es hinter dem Handshake ab; der lokale Handshake von slirp4netns ist seine eigene Sache, nicht die des Proxys. Ein Portscanner innen meldet jeden Port als offen; prüfen Sie mit Daten (`curl`, ein Lesen) und lesen Sie die Blocked-Liste, was abgelehnt wurde.

**Ein Name folgt seinen Adressen (`-ab follow`, der Standard, 0.2.84).** Viele Hosts haben mehrere Adressen, und ein CDN wechselt sie. Ein Name, den Sie freigaben, öffnet jede Adresse, auf die er zeigt, jetzt und später, für das, wofür er freigegeben ist (HTTPS auf 443 bei `--allow-host`, den Port bei `--allow-tcp NAME:PORT`) - Sie geben den Namen einmal frei, nicht jede Adresse:

- **Woher die Adressen kommen:** der Start (jeder A- und AAAA-Eintrag, festgeschrieben), jede Antwort, die der DNS-Stub der Sandbox für den Namen weiterleitet (geöffnet, bevor die Antwort den Agenten erreicht), und der Resolver dieses Rechners, wenn der Agent eine selbst gefundene Adresse anspricht (über den Launcher gefragt, binnen 2 s; mit `--ask off` nur Gelerntes).
- **Private Adressen** (genau 10/8, 172.16/12, 192.168/16, ULA fc00::/7, CGNAT 100.64/10) nur für einen Namen, den *Sie* beim Namen nannten: `--allow-host NAME`, `--allow-tcp NAME:PORT`, die Projektdatei, `net allow`. Ein Name unter einem Wildcard, der einer Host-Gruppe, des Providers, einer genehmigten Abfrage: nur öffentliche Adressen (DNS-Rebinding).
- **Nie, außer im Modus open:** im Sicherheitsmodus `open` folgt jeder Name in private und Link-local-Adressen und zu den Metadaten-Diensten der Clouds (der Start sagt es einmal); der Rest dieser Zeile gilt dort auch. Sonst nie: Loopback, Link-local, die Metadaten-Dienste der Clouds (169.254.169.254, fd00:ec2::254 ...), NAT64, 6to4 (2002::/16), Teredo (2001::/32), Site-local (fec0::/10), 0/8, die Dokumentations-Bereiche, die eigenen Adressen, Netze und das Gateway der Sandbox (auch beim Start und bei `net allow`), was der Notschalter kappt, was `allow_within` des Administrators auslässt. Modus `paranoid` und ein im Lauf verschärfter Modus folgen nichts; Ihr "für diesen Lauf ablehnen" (oder "immer blockieren") einer Adresse und eines Ports gilt vor dem Folgen, auch eines, das kam, nachdem der Name dorthin folgte.
- **Begrenzt:** höchstens 64 Adressen je Name; 2048 Paare aus Adresse und Port je Lauf für die Namen, die Sie nannten, ein eigener Anteil von 512 für jeden anderen Namen (unter einem Wildcard, einer Host-Gruppe), sodass diese Ihre nie aufbrauchen. Eine Adresse, die 30 Minuten lang keine Antwort dem Namen gab, wird wieder geschlossen (eine Festschreibung bleibt).
- **Mit dem Namen zurückgenommen:** `net revoke --allow-tcp NAME:PORT` schließt, wohin er auf diesem Port folgte, `--allow-host NAME` nur auf 443 (seine `--allow-tcp`-Ports bleiben).
- **Wo man es sieht:** der Start sagt `--allow-tcp NAME:PORT → Adressen, followed`; `sandbox-ai net show` listet *Names that follow their addresses* (`NAME → Adressen, followed`, mit Herkunft jeder Adresse: festgeschrieben, ihre DNS-Antwort, der Resolver dieses Rechners); jede Öffnung steht in `dns.jsonl` (`followed`, `proof`).
- Eine Adresse, auf die kein freigegebener Name zeigt, wird weiter gefragt (SYN-Gate), und Dial-first gilt auch für gefolgte Adressen.
- `--address-by-name verified` (oder `address_by_name` in Ihren Standardwerten, den Einstellungen der App, den Standardwerten der Weboberfläche) schaltet das Folgen ab; `ask` fragt jede solche Adresse. Entwurf: [docs/design/name-follows-addresses.md](../../../docs/design/name-follows-addresses.md).

**Adressen eines freigegebenen Namens (`-ab verified`).** Mit `verified` wird ein freigegebener Name (`--allow-host`, eine Host-Gruppe, ein Wildcard, der des Providers, einer im Lauf erlaubter) auf die Adressen festgeschrieben, die er damals hatte. Ein CDN gibt einem Namen viele wechselnde Adressen, und ein Programm mit eigenem Resolver (DoH, `--dns`) bekommt andere. Eine Verbindung zu einer solchen Adresse passiert ohne Rückfrage, sobald sie den Namen beweist (mit `follow` gilt diese Prüfung für das, was das Folgen nicht öffnet):

| Verbindung | Was gelten muss |
|---|---|
| TLS, das der Proxy öffnet | Die Adresse gibt der Resolver dieses Hosts dem Namen jetzt, oder sie liegt neben einer (gleiches /24 oder /48 wie eine festgeschriebene oder aufgelöste Adresse); nirgendwo sonst hin wird gesendet. Das Zertifikat des Servers gilt für den Namen (sonst wird die Verbindung geschlossen). Jede Anfrage nennt ihn als `Host` (kein Domain-Fronting). Nach 8 Zertifikaten eines Laufs, die ihren Namen nicht bewiesen, passieren nur Adressen des Resolvers. |
| Ungeöffnetes TLS (`--no-inspect`), einfaches HTTP | Der Resolver dieses Hosts gibt dem Namen diese Adresse jetzt (über den Launcher erfragt, eine Minute gemerkt; mit `--ask off` wacht kein Launcher, also abgelehnt). |

- **Nie per Name** (der Modus `open` öffnet ohnehin jede Adresse): private, Loopback-, Link-Local-, CGNAT-, NAT64- oder Metadaten-Adressen (DNS-Rebinding), was der Kill-Switch kappt, ein Name mit Canary-Token, ein anderer Port als 443, ein Lauf ohne Proxy. Der Modus `paranoid` nimmt nur das Zertifikat.
- Die Adresse wird nur für diesen Namen geöffnet; jede spätere Verbindung beweist ihren Namen neu.
- **Wo man es sieht:** Das Verbindungs-Log verzeichnet jeden Durchlass (`by_name`: der Name, wie er bewiesen wurde); `sandbox-ai net show` listet sie unter *Passed by name (not released by you)* (App: Freigaben › Inspektion › Jetzt erlaubt; Web: Karte Netzwerk); `sandbox-ai report` sagt, warum. `doctor` und die Start-Zusammenfassung nennen die Einstellung. `ask` fragt bei jeder solchen Adresse.
- Entwurf und Bedrohungsmodell: [docs/design/address-by-name.md](../../../docs/design/address-by-name.md).

**Host-Wildcards.** `--allow-host '*.example.com'` (beim Start oder mit `sandbox-ai net allow` im Lauf) erlaubt jeden Namen unterhalb von `example.com` (`api.example.com`, `a.b.example.com`), nicht `example.com` selbst: für beides beides angeben.

- Beim Start wird nichts festgeschrieben. Fragt der Agent einen Namen ab, hält der DNS-Stub die Abfrage und legt eine Frage ab; der Launcher beantwortet sie sofort auf dem Host (nur öffentliche Adressen, innerhalb des `allow_hosts` des Administrators), der Stub gibt die Adressen zurück, und der Name ist festgeschrieben und für den Lauf offen.
- Braucht zwei Labels darunter (`*.com` wird abgelehnt) und eine Sandbox, die fragt (nicht `--ask off`, nicht `--no-proxy`).
- `net revoke` nimmt ein Wildcard zurück; schon geöffnete Namen darunter bleiben für den Lauf offen.

**Wildcards und echtes DNS.** Mit `--dns`, `--nameserver` oder dem Profil `dns` fragen die Programme des Agenten die echten Nameserver, nie den Stub; keine Abfrage öffnet also einen Wildcard-Namen. Mit `address_by_name follow` (Standard) oder `verified` öffnet ihn stattdessen der Verbindungs-Proxy: Eine Verbindung zu `api.example.com` passiert, sobald sie den Namen beweist (HTTPS auf 443; das Zertifikat des Namens, bei einem `--no-inspect`-Host die eigene Abfrage dieses Hosts; an einer Adresse, die diese Abfrage liefert oder neben einer). Der Start sagt das einmal.

- Andere Ports und einfaches HTTP (80) werden nie per Name geöffnet: Dort wird Adresse für Adresse gefragt.
- Mit `address_by_name ask` öffnet nichts diese Adressen; der Start lehnt das Wildcard mit echtem DNS ab und nennt die Auswege: `--dns` weglassen, die Hosts einzeln nennen (`--allow-host api.example.com`) oder `--address-by-name verified`. Im Terminal fragt er, welcher; das Board der App bietet Schaltflächen.
- Die Ablehnung sagt, woher Domain, DNS und Einstellung kamen (Startoptionen, Optionen einer Sitzung, Projektdatei, Ihre Standardwerte).
- `sandbox-ai net allow` hält sich im Lauf an dieselbe Regel.

**Wildcards unterhalb eines geteilten Dienstes.** Unterhalb eines Hosting-, Cloud- oder Tunnel-Dienstes kann jeder einen Namen mieten: `*.blob.core.windows.net` erreicht jedes Azure-Speicherkonto, der Agent könnte also jeden dort gemieteten Server öffnen und Daten dorthin senden. Ein solches Wildcard erlaubt erst Ihre Bestätigung dieses Risikos. Es ist eines von:

- ein Suffix aus dem PRIVATE-Abschnitt der Public Suffix List;
- ein Eintrag aus sandbox-ais eigener Liste von Hosting-, Tunnel- und Request-Catcher-Diensten;
- ein Name oberhalb eines solchen, etwa `*.amazonaws.com`.

So bestätigen Sie:

| Wo | Wie |
|---|---|
| Start | `--allow-shared-wildcard '*.blob.core.windows.net'` (die Option ist die Bestätigung); oder `--allow-host` im Terminal, das das Risiko nennt und "allow anyway? [y/N]" fragt (`--yes` antwortet ja, für Skripte). Anderswo lehnt `--allow-host` ab und nennt `--allow-shared-wildcard`. |
| Laufend | `sandbox-ai net allow RUN` nimmt dieselben Optionen; App und Weboberfläche fragen zuerst und nennen das geteilte Suffix. |

- Der Start warnt; der Lauf hält es fest (`run.json` `shared_wildcards`); `net show` markiert es mit seinem Risiko; `sandbox-ai report` listet es als Befund.
- Die Sicherheitsmodi high und paranoid lehnen es ab (wie jedes `--allow-host`). Die Richtlinie des Administrators kann es verbieten (`forbid_shared_wildcards: true` oder `--allow-shared-wildcard` in `forbid`), wie auch immer es angegeben wird.
- Immer abgelehnt, bestätigt oder nicht: eine Top-Level-Domain (`*.com`), das öffentliche Suffix einer Registry (ICANN-Abschnitt der Liste: `*.co.uk`, `*.kyoto.jp`) und jedes Wildcard, solange die Liste nicht lesbar ist.
- `--allow-domain` eines geteilten Dienstes bleibt abgelehnt (nennen Sie das Wildcard selbst).

**Ganze Domains.** `--allow-domain example.com` ist `--allow-host example.com --allow-host '*.example.com'`: die Domain und jeder Name darunter.

- Es wird gleich nach dem Lesen der Optionen aufgelöst, daher wie die beiden geprüft, angezeigt und durchgesetzt (`net show` und der Plan listen Namen und Wildcard).
- Der Wert ist eine Domain in Kleinbuchstaben und ASCII (andere Schriften in `xn--`-Form); `*.example.com`, `.example.com` und `example.com.` meinen ebenfalls `example.com`.
- Abgelehnt, wie beim Wildcard: ein öffentliches Suffix (`com`, `co.uk`) und ein geteilter Hosting-Dienst (`github.io`, `herokuapp.com`, ein Name darunter).
- Die strengen Modi (high, paranoid) lehnen es wie `--allow-host` ab, ebenso eine Richtlinie, die `--allow-host` verbietet.
- Es funktioniert überall, wo `--allow-host` funktioniert: Kommandozeile, Projektdatei, Preset, `sandbox-ai net allow` und `revoke` (`--keep` schreibt `--allow-domain DOMAIN` in die Projektdatei).

**Mehrere in einem Wert.** `--allow-net`, `--allow-host`, `--allow-domain`, `--allow-tcp`, `--allow-host-port`, `--nameserver`, `--no-inspect` und `--vpn-bypass-tcp` nehmen in einem Wert einen oder mehrere Einträge, getrennt durch Kommas und/oder Leerzeichen (einen Wert mit Leerzeichen in Anführungszeichen setzen):

- `--allow-host "pypi.org, files.pythonhosted.org *.example.com"`
- `--allow-tcp 10.0.0.5:22,[2001:db8::5]:443`
- `--allow "10.0.0.0/8 192.168.1.0/24"`
- `--allow-host-port 8080,11434`

Regeln:

- Dasselbe wie die Option einmal je Eintrag: Jeder Eintrag wird einzeln geprüft, ein schlechter Eintrag lehnt die ganze Option ab und wird genannt (`--allow-host "pypi.org,*.co.uk"` wird wegen `*.co.uk` abgelehnt), ein doppelter Eintrag zählt einmal, leere Einträge (`a,,b`) entfallen.
- Es gilt überall, wo diese Optionen gelesen werden: Kommandozeile, Projektdatei (`.sandbox-ai.json`), Optionen eines Presets, Optionen eines MCP-Servers, `sandbox-ai resume`, `sandbox-ai net allow` und `revoke` (`--keep` schreibt eine Option je Eintrag), die Felder der App (eines oder mehrere je Zeile), die Netzwerk-Karte der Weboberfläche.
- Optionen, deren Werte von Bedeutung wegen ein Komma oder Leerzeichen enthalten, bleiben je ein Wert: `--api-key HOST=NAME[=SECRET]`, `--allow-http 'HOST METHODS PATH'` (`GET,HEAD`), Pfade und Mounts (`--mount`, `--copy`, `--rules`), `NAME=VALUE`-Paare, `--profile` (wiederholen).
- Jede Option nimmt genau ein Wort: `--allow-host a.example b.example` fügt `b.example` nicht hinzu (der Start lehnt das überzählige Wort ab; in `sandbox-ai net allow -A a.example RUN` ist das nächste Wort der Lauf). Setzen Sie die Liste in Anführungszeichen.

**Dienste auf Ihrem eigenen Host** (ein lokaler Git-Server, eine Datenbank): `pasta` gibt der Sandbox die eigene IP-Adresse des Hosts, diese Adresse führt also zurück in die Sandbox (das vermeidet Kollisionen mit anderen Rechnern, verbirgt aber den Host). Ein `--allow-tcp` oder `--allow-net` genau dieser Adresse (oder ein erlaubter Host, der zu ihr auflöst) gibt der Sandbox stattdessen ein eigenes Netz - `10.231.0.0/24` oder das nächste freie, beim Start genannt, als hätte `--subnet` es gewählt -, sodass der genannte Port (bei `--allow-net` jeder Port) auf dem Host erreicht wird; ein `--allow-net`-Bereich, der sie enthält, lässt den Host verborgen. `sandbox-ai net allow LAUF --allow-net ADRESSE` (oder `--allow-tcp`, `--allow-udp`) dieser Adresse in einer laufenden Sandbox ohne ein solches Netz sagt das und bietet den Neustart an, der es ihr gibt (das Gespräch geht weiter). Auf den Ports 80 und 443 einer erlaubten Adresse gehen nur HTTP und TLS durch (ein anderes Protokoll trüge dort HTTP an den Prüfungen vorbei); die Ablehnung nennt den Schalter, der es durchlässt, `sandbox-ai approvals kinds LAUF parse-safety@ADRESSE=off`. UDP an Port 443 geht zum HTTP/3-Gateway; ein anderes Protokoll dort braucht `--allow-udp ADRESSE:443`. Für das Loopback des Hosts nutzen Sie `--allow-host-port PORT`:

- pasta leitet `127.0.0.1:PORT` in der Sandbox an denselben Port im Loopback des Hosts weiter; sonst wird nichts auf dem Host erreichbar.
- Ein Remote wie `http://localhost:3080/...` funktioniert unverändert. Mit `--podman-url` ist "der Host" jener Rechner.
- Nur das Podman-Backend mit seinem Standardnetz; kollidiert mit `--offline`, `--network` und `--backend bwrap`.

```bash
./sandbox-ai claude --workspace "$HOME/src/demo" --allow-host-port 3080
```

**Die eigenen Adressen der Sandbox** (`--subnet`, `--subnet6`). Ohne sie gibt Podmans `pasta` der Sandbox die Adressen des Hosts, und Bubblewraps `slirp4netns` nutzt `10.0.2.0/24` (Sandbox `10.0.2.100`, Gateway `10.0.2.2`, DNS-Weiterleiter `10.0.2.3`) und `fd00::/64`.

- `-sn`, `--subnet CIDR`: ein anderes IPv4-Netz bei beiden Backends (etwa wenn ein VPN oder LAN `10.0.2.0/24` nutzt). Aufgebaut wie bei slirp4netns: Sandbox `.100`, Gateway `.2`, DNS-Weiterleiter `.3` (Podman: `pasta -a .100 -n PREFIX -g .2 --dns-forward .3`; Bubblewrap: `slirp4netns --cidr`).
- `-s6`, `--subnet6 CIDR`: dasselbe für IPv6 mit Podman, ein `/64` in `fc00::/7` (Sandbox `::100`, Gateway `::2`). slirp4netns nutzt immer `fd00::/64`, Bubblewrap lehnt es daher ab.

```bash
./sandbox-ai claude --subnet 10.20.0.0/24 --subnet6 fd20::/64
```

Abgelehnt werden:

- Netze außerhalb der privaten Bereiche (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `100.64.0.0/10`, `fc00::/7`), also auch Loopback, Link-Local und Multicast;
- eine Adresse statt des Netzes (`10.20.0.100/24`);
- IPv4-Präfixe außerhalb von `/8` bis `/25` (die Sandbox nimmt die 100. Adresse) und andere IPv6-Präfixe als `/64`;
- ein Netz, das ein vom Host geroutetes überlappt (`/proc/net/route`, `/proc/net/ipv6_route`; mit `--podman-url` nicht geprüft, dort sind es die Routen eines anderen Rechners);
- ein Netz, das ein vom Lauf erlaubtes Ziel enthält (`--allow-net`, `--allow-tcp`, ein Resolver, die Adresse eines festgeschriebenen Hosts): Es würde stattdessen den eigenen Link, das Gateway oder den DNS-Weiterleiter der Sandbox erreichen. Die einzige Ausnahme ist `--nameserver` auf `.3`, der Weiterleiter des Backends zu den Resolvern des Hosts.

Außerdem:

- Gemerkte Freigaben innerhalb des Netzes werden mit Hinweis übersprungen; `sandbox-ai net allow` lehnt Ziele darin ab.
- `--subnet` kollidiert mit `--offline`; mit `--network NAME` entscheidet das Podman-Netz (dort `--ip`/`--ip6` nutzen).
- Firewall, Verbindungs-Proxy (leitet auf Loopback um), `/etc/resolv.conf` und `--allow-host-port` bleiben gleich.
- Mit `--subnet` teilt die Podman-Sandbox die Adresse des Hosts nicht mehr: Die LAN-Adresse des Hosts führt zum Host (wie bei Bubblewrap), nur erreichbar, wo die Optionen es erlauben.
- Der Plan von `--dry-run` zeigt die Adressen als `sandbox_network`; der Start nennt ein gewähltes Netz.

**Ihre Standardwerte:** `~/.config/sandbox-ai/defaults.json` legt das Netz für jeden Start fest, der keines wählt (Optionen und Projektdateien haben Vorrang):

```json
{"version": 1, "subnet": "10.20.0.0/24", "subnet6": "fd20::/64", "keep_days": 90}
```

| Schlüssel | Wirkung |
|---|---|
| `log_days` | Logs, die älter als so viele Tage sind, werden entfernt (Standard 30, 0: nie). |
| `file_reads` | `folders` (Standard), `files` oder `off`. |
| `connection_bodies` | `all` (Standard): binäre Antworten werden wie Text bis `response_body_limit` protokolliert; `text`: nur ihre Größe, SHA-256 und ersten Bytes. |
| `response_body_limit` | KiB vom Body einer Antwort, die das Verbindungs-Log behält, 1 bis 65536 (Standard 512). |
| `response_media` | `true`: Antworten mit Bildern, Videos und Audio werden auch gespeichert; `false` (Standard): nur Typ, Größe und SHA-256. |
| `tls_debug` | `true`: der Debug-Eintrag des TLS-Proxys in jedem Eintrag des Verbindungs-Logs (TLS-Details, Entscheidungen, Zeiten, eigene Antworten); `false` (Standard). Ab dem nächsten Start ([Beobachten](observe.md#die-antwort-des-servers-und-der-tls-proxy)). |
| `redact_activity` | `false` (Standard) oder `true`: die Einträge schwärzen (Verbindungs-Log, LLM-Verkehr, MCP-Aufrufe, Prozesse, Aktivität), auch die Schlüssel des Proxys, die Geheimnisse des Starts und die Canary-Token; aus, bleiben sie, wie gesendet. Ab dem nächsten Start; `--redact-activity` und `--no-redact-activity` gewinnen ([Beobachten](observe.md#schwärzung-der-einträge)). |
| `keep_days` | Gestoppte Starts, die so viele Tage ungenutzt sind, entfernt jeder neue Start und `sandbox-ai gc` (ohne `--older-than`). Ohne Wert: `gc` und sein täglicher Durchlauf nehmen 90 Tage, 14 Tage nachdem das zuerst gesagt wurde. `0` behält sie, bis Sie sie entfernen. |
| `name_style` | `"codename"` (Standard) oder `"project"`: Starts ohne `--name` heißen `AGENT-PROJEKT-xxxx` wie vor 0.1.78. |
| `mode` | Der [Sicherheitsmodus](security.md#sicherheitsmodi) jedes Starts, der keinen wählt. |
| `usage_limits` | Die Limits, die ein Konto oder ein API-Schlüssel noch hat: ein Objekt `{"passive", "warn", "interval", "show", "poll", "subscription", "admin"}` ([Nutzung und Limits](llm.md)). |
| `pentest_profile` | Der Name eines [Pentest-Profils](#pentest-profile), das jeder Start ohne `--pentest-profile` anwendet. |
| `instructions` | Der Name eines [Prompts Ihrer Bibliothek](prompts.md) (oder der absolute Pfad einer `.md`-Datei), den jeder Start ohne `--instructions` bekommt. |

- Siehe [Speicherplatz](sessions.md#speicherplatz-was-sandbox-ai-aufbewahrt-und-gc), [jeder Start](sessions.md#jeder-start-namen-lösen-aufbewahren-fortsetzen) und [die Logs](observe.md#egress--und-dateizugriffs-logs).
- Sie wird nur gelesen, wenn sie außerhalb jedes Workspace, rw-Mounts und `--state-dir` liegt, und nicht bei `--offline` oder `--network`; bei Bubblewrap entfällt `subnet6`.
- Die Richtlinie des Administrators kann einen Standard und eine Obergrenze setzen ([Richtlinie des Administrators](security.md#richtlinie-des-administrators)).

**Nach GitHub pushen:** `--git-token-env https://github.com=NAME` gibt das Token aus der Host-Variable `NAME` nur für `https://github.com` an Git (über einen Credential-Helper per `GIT_CONFIG_*`; auch als `GH_TOKEN` für `gh`) und impliziert `--allow-github`.

- Nichts wird ins HOME der Sandbox geschrieben; Helper aus einer dortigen `~/.gitconfig` werden für GitHub ignoriert.
- `--git-identity` committet als `user.name` und `user.email` des Hosts.
- **Der Agent kann das Token lesen** und könnte es über GitHub selbst weitergeben (etwa in einem Gist). Nehmen Sie ein **feingranulares Token** nur für die nötigen Repositories, nur mit `Contents: Read and write` und kurzer Laufzeit; schützen Sie wichtige Branches.
- Damit das Token nicht in die Sandbox gelangt: `--token-proxy` (unten) oder [`sandbox-ai git-logins`](#git-logins-im-proxy-sandbox-ai-git-logins).
- Noch offen: dieser Proxy auf dem Host statt im Pod der Sandbox, und eine Ref-Richtlinie (welche Branches ein Push ändern darf); siehe [TODO.md](../../../TODO.md).

```bash
export SANDBOX_GH_TOKEN=github_pat_...   # fine-grained, selected repositories only
./sandbox-ai claude --git-token-env https://github.com=SANDBOX_GH_TOKEN --git-identity
```

**Auf Ihren eigenen Git-Server pushen** (Gitea, Forgejo, GitLab, ...): `--git-token-env URL=NAME` gibt das Token in `NAME` genau für diese `URL` an Git (Schema, Host, Port, kein Pfad; wiederholbar).

- Den Benutzer als `https://USER@HOST:PORT` schreiben; ohne ihn sendet Git `x-access-token`, das Gitea, Forgejo und GitLab mit einem Token akzeptieren.
- **Loopback** (`localhost`, `127.0.0.1`, `[::1]`): impliziert `--allow-host-port PORT`, braucht Podman mit Standardnetz; einfaches `http` nur dort.
- **Andere Hosts:** nur `https`; impliziert `--allow-host HOST` (festgeschrieben, TCP/443); ein anderer Port braucht zusätzlich `--allow-tcp IP:PORT`.
- Die URL muss zum Host des Remotes genau passen: Ein Token für `http://localhost:3080` gilt nicht für `http://127.0.0.1:3080`.
- Helper aus einer `~/.gitconfig` in der Sandbox werden für diese URL ignoriert. Der Agent kann das Token lesen (als `SANDBOX_GIT_TOKEN_0`, ...): auf die nötigen Repositories beschränken.

```bash
export SANDBOX_GITEA_TOKEN=...   # Gitea: Settings -> Applications, scope repository
./sandbox-ai claude --git-token-env https://alice@git.example.internal=SANDBOX_GITEA_TOKEN --git-identity
```

**Weitere Token-Quellen**

- `--git-token-file URL=FILE`: eine Datei, die Ihnen gehört, Modus `0600`, kein Symlink, außerhalb jedes Workspace (eine einfache Datei: der Start sagt es einmal).
- `--git-token-secret URL=NAME`: verschlüsselt in `sandbox-ai secrets` gehalten.
- Ein in `sandbox-ai wizard` eingegebenes Token (Eingabe verdeckt) wird seit 0.1.98 als Geheimnis `GIT_TOKEN_HOST` gehalten; die Projektkonfiguration nennt nur das Geheimnis, nie das Token.
- Token-Dateien, die ein älterer Wizard unter `~/.config/sandbox-ai/tokens/` schrieb, wandern in die Geheimnisse (mit Hauptpasswort beim nächsten Entsperren, sonst bei der ersten Nutzung). Jede Datei nennt dann ihr Geheimnis, eine Projektdatei mit `--git-token-file` funktioniert also weiter, und der Start sagt einmal, welches `--git-token-secret` stattdessen zu schreiben ist.

**Token, die der Agent nie sieht:** mit `--token-proxy` (`-tp`) bleiben die Token von `--git-token-env`, `--git-token-file` und `--git-token-secret` aus der Sandbox.

- Sie gehen nur an den Verbindungs-Proxy (sein Verzeichnis ist für den Agenten unlesbar). Er setzt sie in Gits eigene Anfragen (`info/refs`, `git-upload-pack`, `git-receive-pack`) an genau den HTTPS-Server ein, dessen Zertifikat er geprüft hat.
- Der Agent klont und pusht wie gewohnt, durch die Datenschutzprüfung, kann aber kein Token lesen, für die API des Servers nutzen oder anderswohin senden. Das Token erscheint nie im Verbindungs-Log.
- Einfaches `http` nur zu einem Server im Loopback dieses Hosts (ein lokales Gitea, über `--allow-host-port`). `--git-credentials` wird so nicht unterstützt; `gh` bekommt kein `GH_TOKEN`.

```bash
sandbox-ai claude --git-token-secret https://github.com=GH_PUSH --token-proxy --git-identity
```

**Ihre vorhandenen Git-Logins:** `--git-credentials FILE` übernimmt Logins aus einer Datei im Format von Gits `store`-Helper, meist `~/.git-credentials` (je Zeile eine URL: `https://` dann `USER:PASSWORD@HOST[:PORT]`).

- Jeder Login gilt für seinen Server wie eine `--git-token-*`-Option, mit denselben Netzregeln: `http://localhost:3080` impliziert `--allow-host-port 3080`, `https://github.com` impliziert `--allow-github` und `GH_TOKEN`, andere `--allow-host HOST`.
- Die Datei gehört Ihnen, hat Modus `0600`, ist kein Symlink und liegt außerhalb jedes Workspace; sie wird auf dem Host gelesen und nie gemountet.
- Wie in Git gewinnt die erste Zeile für einen Server, ein Pfad engt nicht ein; eine `--git-token-*`-Option für denselben Server gewinnt gegen die Datei.
- Unbrauchbare Zeilen (einfaches `http` zu einem anderen Host, ein Loopback-Server ohne Podman-Standardnetz, fehlerhafte) werden mit Hinweis auf die Zeilennummer, nie den Inhalt, übersprungen. Eine Datei ohne brauchbaren Login wird abgelehnt.
- **Der Agent kann jeden Login lesen, den er bekommt** (`SANDBOX_GIT_USER_0`/`SANDBOX_GIT_TOKEN_0`, ...): Halten Sie nur Token in der Datei, keine Konto-Passwörter, oder nehmen Sie eine eigene Datei.

```bash
./sandbox-ai claude --git-credentials ~/.git-credentials --git-identity
```

### UDP-Ziele

Seit 0.2.84 erreicht ein Lauf UDP-Ports, die Sie nennen: SNMP (161), DNS zum eigenen Nameserver eines Ziels, NTP,
TFTP, SIP, IKE, beliebiges Unicast-UDP. `--allow-udp 192.0.2.10:161` beim Start (mehrere:
`192.0.2.10:161,192.0.2.53:53`, ein kurzer Bereich `192.0.2.10:5060-5061`), `sandbox-ai net allow LAUF --allow-udp
IP:PORT` während er läuft (`net revoke` nimmt es zurück; die Netzwerk-Karte der App und des Webs: *IP:PORT (UDP)*),
die Pentest-Presets mit `--preset-value udp=161,53`.

- **Durch das Relay, mitgeschnitten**: die Firewall leitet die Datagramme jedes Paars auf einen eigenen Port am
  Loopback des Proxys um (ab 15100, höchstens 128 Paare; das Relay bindet sie alle beim Start des Proxys, und nur
  es darf von ihnen antworten); das Relay schickt sie von seinem eigenen Socket weiter und die Antworten zurück.
  Jedes Datagramm steht mit Richtung, Zeit und Bytes im Verbindungsprotokoll (`event` `udp`, die ersten 256 KiB je
  Richtung und Fluss: die Einstellung `tcp_capture_limit`; höchstens 4096 Datagramme je Fluss und 16 MiB für alle
  Flüsse zusammen, bis sie geschrieben sind - darüber hinaus gezählt als `not_kept`) - die Seite Verbindungen, *Anfragen
  und Antworten* im Web und `sandbox-ai logs --connections` zeigen die Datagramme jedes Flusses als Hex-Dump,
  *Geparst* liest SNMP (Version, Community, PDU, OIDs und Werte) und DNS (Frage, Antworten); ein Fluss heißt `snmp`,
  `dns`, `ntp`, `tftp`, `sip`, `ike`, `dtls`, `quic` nach seinen ersten Bytes, sonst nach dem Port. *Als
  Python-Skript kopieren* schickt die Datagramme des Clients erneut.
- **Sonst verlässt kein UDP die Sandbox**: kein anderer Port, keine andere Adresse, auch nicht das Relay selbst zu
  einem Port, der kein Paar ist. Die Datagramme von ARTEX nehmen denselben Weg und heißen ARTEX.
- **Kill-Switch, ein strengerer Modus und ein Zurücknehmen** schließen ein Paar sofort (das Relay prüft den
  Kill-Switch auch für jedes Datagramm); `high` und `paranoid` lehnen `--allow-udp` ab wie `--allow-tcp`.
- **Nicht mit** `--no-proxy`, dem Bubblewrap-Backend (es hat keinen Proxy) oder Tor (Tor trägt kein UDP): der Start
  sagt es. `--pentest-all` erweitert die Ziele nicht. Der DNS-Stub bleibt, wie er ist.
- **Netze von `--allow-net`**: UDP zu einem erlaubten Netz geht weiter direkt, nicht durch das Relay, und wird nicht
  mitgeschnitten (das Relay muss sein Ziel vorher kennen: der Proxy darf nicht lesen, wohin ein Datagramm sonst
  wollte). Für mitgeschnittenes UDP zu einem solchen Host nennen Sie seine Ports zusätzlich mit `--allow-udp`: das
  Paar geht dann durch das Relay.
- Kein Broadcast oder Multicast, kein Loopback; eine Antwort von einem anderen Port oder einer anderen Adresse als
  der des Paars erreicht den Agenten nicht (eine TFTP-Übertragung von einem neuen Port des Servers: diesen Port auch
  erlauben).
- **Ein Paar auf Port 443** geht als rohe Datagramme durch das Relay und wird mitgeschnitten wie jedes andere; das
  übrige UDP/443 gehört HTTP/3 (unter [Verbindungs-Proxy](#verbindungs-proxy): das Gateway oder *port unreachable*).

### Git-Logins im Proxy (sandbox-ai git-logins)

Die Logins Ihrer Git-Server können außerhalb jeder Sandbox liegen. Tragen Sie jeden Server einmal ein; der Verbindungs-Proxy jeder Sandbox setzt sein Token auf der Leitung in Gits Smart-HTTP-Anfragen an diesen Server ein (clone, fetch, push) und nirgends sonst.

- Das Git des Agenten braucht keine Zugangsdaten; kein Token gelangt in die Sandbox; die Datenschutzprüfung von Pushes kennt die Token.
- Gits Anfragen erkennt man an ihrer ganzen Form: `info/refs?service=...` oder ein `POST` an `git-upload-pack` oder `git-receive-pack` mit Gits eigenem `Content-Type`, nie unterhalb von `/api/` des Servers (Giteas Contents-API schreibt unter einer solchen URL eine Datei namens `git-upload-pack`, und dieser Commit würde keine Datenschutzprüfung durchlaufen).
- Git-LFS-Anfragen bekommen keinen Login: Ein LFS-Upload zu einem Server, der einen verlangt, schlägt fehl, seine Dateien verlassen die Sandbox also nie ungeprüft.

```bash
sandbox-ai secrets set GITEA_TOKEN                        # the token, from standard input
sandbox-ai git-logins add http://localhost:3080 --secret GITEA_TOKEN --user you
sandbox-ai secrets set GH_PUSH
sandbox-ai git-logins add https://github.com --secret GH_PUSH
sandbox-ai git-logins list | check | remove URL
sandbox-ai git-logins edit https://github.com --user you --secret GH_NEW   # change one in place
sandbox-ai git-logins edit http://localhost:3080 --url http://localhost:3081
```

- `git-logins edit URL [--url NEW [--replace]] [--user USER] [--secret NAME]` ändert Adresse des Servers, Benutzer oder das Geheimnis mit dem Token (hat die neue Adresse schon eine Anmeldung: diese wird nach einer Frage ersetzt, oder mit `--replace`). Das Token gehört dem Geheimnis: `sandbox-ai secrets set NAME` ersetzt seinen Wert, `sandbox-ai secrets rename OLD NEW` seinen Namen, überall.
- Es gilt für spätere Starts. Eine laufende Sandbox behält den Login, mit dem ihr Proxy gestartet wurde; `edit` nennt die laufenden mit dem Befehl, der ihr den aktuellen Login gibt (`git-logins give`). Ändert sich die Adresse, sagt er, was die alte noch nennt (eine Identität, das `--git-token-*` einer Projektdatei oder eines behaltenen Starts).
- `publish-logins edit KIND [--secret NAME] [--url URL|default]` und `vpn set NAME ...` (unten) tun dasselbe für ihre Arten.
- **Die Liste** (`~/.config/sandbox-ai/git-logins.json`, Modus `0600`) enthält Server, Benutzer und Namen von Geheimnissen, nie ein Token.
- **Einfaches http** nur für den Loopback dieses Hosts (ein lokales Gitea). Der Proxy setzt das Token nur auf den Loopback-Port ein, der als Port des Hosts erreicht wird (`--allow-host-port 3080`, im Lauf `sandbox-ai net allow --allow-host-port 3080`). Ein HTTPS-Login geht nur an den Server, dessen Zertifikat der Proxy geprüft hat.
- Die Logins öffnen die Server nicht: Sie müssen wie üblich erreichbar sein (`--allow-github`, `--allow-host`).
- Eine `--git-token-*`-Option für denselben Server gewinnt für ihren Start. `--git-logins off` startet ohne sie. Läufe ohne Verbindungs-Proxy und die Sandboxen von MCP-Servern bekommen sie nie. Mit `--token-proxy` stoßen die `--git-token-*`-Token im Proxy dazu, auch das des lokalen Gitea.

### Veröffentlichen in Registries und Forges (sandbox-ai publish-logins, --publish)

npm, PyPI, TestPyPI, crates.io, GitLab und GitHub funktionieren gleich: Das Token bleibt bei Ihnen, der Proxy setzt es auf der Leitung ein. Anders als Git-Logins nutzt ein Start sie nur, wenn er es sagt, weil ein veröffentlichtes Paket sich nicht zurücknehmen lässt:

```bash
sandbox-ai secrets set PYPI_TOKEN
sandbox-ai publish-logins add pypi --secret PYPI_TOKEN
sandbox-ai publish-logins add gitlab --secret GL_TOKEN --url https://git.example.org   # your own server
sandbox-ai publish-logins kinds                       # what each kind opens, sets and asks about
sandbox-ai claude --publish pypi,npm                  # this start may publish there
```

- `--publish KIND[,KIND]` öffnet die Upload- und API-Hosts dieser Art. Die Werkzeuge des Agenten bekommen ihre üblichen Variablen mit nur einem Platzhalter: `TWINE_USERNAME`/`TWINE_PASSWORD`, `UV_PUBLISH_TOKEN`, `POETRY_PYPI_TOKEN_PYPI`, `HATCH_INDEX_AUTH`, `FLIT_PASSWORD` (PyPI), `NPM_TOKEN` mit einer npm-Konfiguration, die es nutzt, `CARGO_REGISTRY_TOKEN`, `GITLAB_TOKEN`, `GH_TOKEN`.
- Der Proxy tauscht das Token nur in einem Credential-Header von HTTPS-Anfragen an die Hosts dieser Art ein (auch PyPIs Basic-Login).
- Das Regelwerk `publish` fragt vor jeder Anfrage, die veröffentlicht oder etwas zurücknimmt:
  - ein Upload, ein npm-Publish, Dist-Tag oder Unpublish, ein Crate-Publish, Yank oder Owner-Wechsel, ein GitHub- oder GitLab-Release oder -Paket;
  - eine über die API geschriebene Datei oder ein Commit, was die Datenschutzprüfung eines Pushes nicht sähe (die REST-API, eine GraphQL-Mutation wie `createCommitOnBranch` oder `commitCreate`, ein GitLab-Projekt mit seinem Pfad `group%2Fproject`, das `/api/v3` eines GitHub-Enterprise-Servers);
  - ein öffentlich gemachtes Repository oder Projekt.
- Mit `--ask off` werden diese Anfragen abgelehnt.
- `--publish github` zusammen mit einer `--git-token-*`-Option für github.com braucht `--token-proxy` (diese Option gäbe dem Agenten selbst `GH_TOKEN`).
- Die Liste (`~/.config/sandbox-ai/publish-logins.json`, Modus `0600`) enthält Arten, Hosts und Namen von Geheimnissen, nie ein Token.
- `publish-logins edit KIND [--secret NAME] [--url URL|default]` ändert einen Login (`default`: der öffentliche Server des Dienstes).
- **Nicht in eine laufende Sandbox:** Die Variablen ihrer Werkzeuge werden beim Start gesetzt, und die Fragen vor jedem Upload sind Regeln dieses Starts. `publish-logins give RUN KIND` sagt das, mit dem Neustart, der den Login bringt (`sandbox-ai resume NAME --restart --publish KIND`), und wie man das Token allein als API-Schlüssel der laufenden Sandbox gibt (`secrets give`), ohne diese Fragen.

### Identitäten (sandbox-ai identities, --identity)

Eine Identität ist, als wer eine Sandbox arbeitet: Commit-Name und -Adresse, Git-Logins und Publish-Logins unter einem Namen. Wählen Sie sie je Start, in einem Preset oder in der `.sandbox-ai.json` des Projekts (`"options": ["--identity", "c0decave"]`):

```bash
sandbox-ai identities add c0decave --name dash --email c0decave@users.noreply.github.com
sandbox-ai identities login c0decave https://github.com --secret GH_C0DECAVE --user c0decave
sandbox-ai identities publish c0decave pypi --secret PYPI_C0DECAVE
sandbox-ai identities add investigation --description "OSINT, no accounts"
sandbox-ai identities list | show NAME | check | logout NAME URL | unpublish NAME KIND | remove NAME
sandbox-ai claude --identity c0decave --publish pypi
```

| Start | Arbeitet als |
|---|---|
| Ohne `--identity` | `default`: die Logins von `sandbox-ai git-logins` und `publish-logins`; mit `--git-identity` `user.name` und `user.email` Ihres Hosts. |
| `--identity NAME` | nur NAME: sein Commit-Name und seine Adresse (als `GIT_CONFIG_*`, daher wird `--git-identity` daneben abgelehnt), seine Git-Logins statt denen von default, und mit `--publish` seine Publish-Logins. |

- Eine Identität ohne Logins hat gar keine: Eine Sandbox für eine Untersuchung trägt keines Ihrer Konten. Zwei Konten auf einem Server sind zwei Identitäten.
- Die Token bleiben in `sandbox-ai secrets` und erreichen nur den Verbindungs-Proxy. Die Liste (`~/.config/sandbox-ai/identities.json`, Modus `0600`) enthält Namen, Adressen, Server und Namen von Geheimnissen.
- Eine URL mit Passwort wird überall abgelehnt, wo ein Git-Server genannt wird.

**Antworten.** Hat der Proxy eine Zugangsdate eingesetzt (einen Git-Login, einen `--llm`- oder `--api-key`-Schlüssel, ein Publish-Token), verlangt er eine unkomprimierte Antwort und maskiert die Zugangsdate darin (Header und Body, auch chunked) mit gleich vielen Sternen. Ein Server, der trotzdem komprimiert, bekommt seine Antwort unverändert durchgereicht; das Log vermerkt sie als `unscrubbed`.

### Netzwerk einer laufenden Sandbox ändern

Netzwerkoptionen werden beim Start gelesen, aber eine laufende Sandbox kann ohne Neustart mehr (oder weniger) bekommen:

```bash
sandbox-ai net list                                    # running sandboxes: what each may reach, in short
sandbox-ai net allow --allow-host pypi.org --allow-github
sandbox-ai net allow --allow-domain example.com          # example.com and every name below it
sandbox-ai net allow --allow-shared-wildcard '*.blob.core.windows.net'   # below a shared service: your confirmation
sandbox-ai net allow claude-1a2b3c4d --allow-tcp 192.0.2.10:5432
sandbox-ai net show                                    # what it may reach and why: its start, then the run
sandbox-ai net revoke --allow-host pypi.org
sandbox-ai net allow --dns                             # real DNS lookups (or --nameserver IP)
sandbox-ai git-logins give claude-1a2b3c4d http://localhost:3080 --secret GITEA_TOKEN   # a Git login
sandbox-ai secrets give claude-1a2b3c4d DEVTO_API_KEY --api-key dev.to   # an API key the proxy puts in (see Geheimnisse)
sandbox-ai net allow --allow-host-port 3080                               # the host's 127.0.0.1:3080
sandbox-ai stop claude-1a2b3c4d                        # end it; its launcher cleans up
sandbox-ai net untaint claude-1a2b3c4d                 # take back the run's taint (see Rulesets)
sandbox-ai net allow --allow-host api.osv.dev --keep   # and for the next starts too (.sandbox-ai.json)
sandbox-ai net allow --allow-host files.example.org --public-only   # only the name's public addresses
```

- **RUN:** die Lauf-ID oder der Name des Starts (`$SANDBOX_AI_RUN` in der Sandbox, `list` zeigt ihn). Er darf fehlen, wenn nur eine Sandbox läuft (oder eine für das aktuelle Verzeichnis); laufen mehrere, fragt ein Terminal, welche (`mode`, `secrets give`, `git-logins give`, `approvals blocked` ... ebenso).
- Nur Sie können das tun: Der Control-Socket liegt in `$XDG_RUNTIME_DIR/sandbox-ai/runs/RUN` (Modus `0700`), vor dem Agenten verborgen.
- `--allow-host`-Namen werden auf dem Host aufgelöst und in `/etc/hosts` eingetragen; der Supervisor trägt die Adressen in Firewall und Proxy ein.
- Änderungen gelten bis zum Ende der Sandbox; die Optionen, die sie behalten, zeigt `--debug`. Was einen Neustart braucht (ein Wildcard in einem Lauf ohne Rückfragen oder mit echtem DNS), wird im Terminal, als Knopf in App und Web und mit `--json` als JSON angeboten (`net allow|revoke`). Schon offene Verbindungen zu dem, was ein `revoke` zurücknimmt, enden ebenfalls (die des Proxys, binnen einer Sekunde). Einen Namen, den sein Start geöffnet hat, behält der Lauf bis zu seinem Ende: `revoke` sagt, was ihn geöffnet hat (seine Optionen, seine Projektdatei, eine Freigabe "immer", sein Fortsetzen), und bietet für seine eigenen Optionen den Neustart ohne ihn an (`resume NAME --restart --drop-option --allow-host=NAME`).
- `--public-only` (mit `--allow-host NAME` allein: kein Wildcard, keine andere Option) öffnet nur die öffentlichen Adressen des Namens, wie eine beantwortete Abfrage: Ein vom Agenten gewählter Name kann auf diesen Host, Ihr Netz oder ein VPN zeigen, und diese Adressen bleiben zu; keine öffentliche wird abgelehnt. Mit `--keep` wird es als Freigabe gemerkt (`approved.json`: die öffentlichen Adressen des Namens bei jedem Start), nicht in der Projektdatei.

**`net show RUN`** beantwortet, was die Sandbox erreichen darf und warum.

- Zuerst, was ihr Start öffnete, je mit Quelle und Dauer: der Provider des Agenten, ein Netzprofil, eine Host-Gruppe wie `--allow-github`, die Optionen des Starts, die Projektdatei, immer gemerkte Freigaben oder was eine andere Option braucht (die Registries eines Toolchains, der Server eines Git-Logins, der Host eines API-Schlüssel, `--llm`, eine Agent-Funktion). Dann, was im Lauf erlaubt wurde.
- `--json` ergänzt `started`. Ein Lauf eines älteren sandbox-ai hat die Erlaubnisse seines Starts nicht festgehalten (wird gesagt).
- Die App (Freigaben › Inspektion › Jetzt erlaubt, geöffnet von Sitzungen › Was sie erreichen darf…, mit Untaint…, Für spätere Starts behalten… und Als Text kopieren) und die Karte Netzwerk der Weboberfläche zeigen dieselbe Liste.
- Die Richtlinie des Administrators, der Sicherheitsmodus, der Kill-Switch und der Taint engen sie nur ein. Analyse und Modell: [docs/design/network-allowances.md](../../../docs/design/network-allowances.md).

**`net list`** ist eine Zeile je laufender Sandbox, die neueste zuerst: Sicherheitsmodus, Netzprofile, VPN, Freigaben (mit wartenden Fragen), seit dem Start hinzugefügte Hosts und, solange irgendwo ein Kill-Switch hält, die Kappung. `--wide` ergänzt Lauf-ID und Workspace; `net show RUN` hat die Einzelheiten; `--json` ist unverändert.

```
NAME          AGENT   MODE    PROFILE      VPN             APPROVALS      ADDED    CUT  STARTED
review-otter  codex   high    development  home-tor (tor)  on, 1 waiting  3 hosts  api  5 minutes ago
web           claude  medium  provider     -               on             -        -    2 hours ago
```

**Logins und Schlüssel für eine laufende Sandbox** haben eigene Befehle:

- `sandbox-ai git-logins give RUN URL --secret NAME|--env VAR|--file PATH [--user USER] [--keep] [--in-sandbox]`, `git-logins revoke RUN URL`, `git-logins list --run RUN`;
- `sandbox-ai secrets give RUN NAME --api-key HOST [--as VARIABLE] [--keep]`, `secrets revoke RUN NAME`, `secrets list --run RUN`.
- Sie sind derselbe Schritt wie die älteren `sandbox-ai net allow RUN --git-token-env|--git-token-secret|--git-token-file URL=REF` und `--api-key HOST=NAME=SECRET`, die weiter funktionieren. `net show` listet, was ein Lauf bekam; jede Meldung nennt Lauf-ID und Startnamen.
- Login oder Schlüssel werden geschrieben, bevor das Netz geändert wird, und zurückgenommen, wenn das scheitert: nie nur die Hälfte.

Jede Art von Zugangsdaten für eine laufende Sandbox:

| Art | Gegeben mit | Wo sie dann liegt |
|---|---|---|
| Git-Login | `git-logins give RUN URL --secret NAME` | beim Verbindungs-Proxy des Laufs, der auf der Leitung einloggt; kein Token in der Sandbox |
| API-Schlüssel | `secrets give RUN NAME --api-key HOST` | beim Verbindungs-Proxy des Laufs; der Agent sendet einen Platzhalter |
| Ein Geheimnis als Variable (`--secret-env`) | `secrets give RUN NAME --env [--as VARIABLE]` | sein echter Wert, für neue Shells der Sandbox (die Umgebung des laufenden Agenten lässt sich nicht ändern); die Logs schwärzen ihn |
| Agent-Login (Claude, Codex, OpenCode, Hermes, Qwen Code, Pi) | `login give RUN [AGENT] [--from-session NAME]` | im HOME der Sandbox, wie ein Start ihn dort ablegt ([Logins der Sitzungen](workspace.md#logins-der-sitzungen-aus-einer-sitzung-in-den-login-speicher-oder-einen-neuen-start)) |
| Ein Geheimnis dieses Rechners für eine Sandbox auf einem anderen Host | `secrets send NAME HOST`, dann `hosts run HOST -- secrets give ...` (oder `git-logins give ...`) | im Geheimnisspeicher jenes Hosts (vorher gefragt), dann dort wie oben ([Geheimnisse](security.md#geheimnisse)) |
| Publish-Login | nicht im Lauf: `publish-logins give RUN KIND` sagt warum und was zu tun ist | Neustart mit `--publish KIND`; sein Token allein als API-Schlüssel (`secrets give`), ohne die Fragen vor einem Upload |
| Identität | nicht im Lauf | Neustart mit `--identity NAME`; einer ihrer Git-Logins: `git-logins give` |
| VPN-Profil | nicht im Lauf | Neustart mit `--vpn PROFILE` (Tunnel und Kill-Switch werden vor dem Agenten eingerichtet) |

**In der App** ist die Seite Zugangsdaten der eine Ort für Git-Logins und API-Schlüssel, während eine Sandbox läuft (der Dialog Erlauben… der Seite Sitzungen hat dafür keine eigenen Felder; sein *Git-Login oder API-Schlüssel…* führt hierher):

- *An laufende Sandbox übergeben…* auf jedem Reiter (ausgegraut, mit Grund, wo die Art in einer laufenden Sandbox nicht gegeben werden kann). Ohne gewählten Git-Login gibt es einen, dessen Token in einer Variable, einem Geheimnis oder einer Datei liegt (`--env`, `--secret`, `--file`).
- *An Sandbox auf anderem Host übergeben…* für die Geheimnisse und Git-Logins dieses Rechners oder des gewählten Hosts - das Geheimnis eines Hosts wird von diesem Host gesendet (Rechtsklick und im Dialog Übergeben).
- Der Tab *An Sandboxen übergeben*: was jede laufende Sandbox bekam, je mit Zurücknehmen… zurückgenommen (Sitzungen › Geheimnisse und Logins… öffnet ihn für den gewählten Start).
- Läuft auf dem Host nichts: der Start des Boards wird gleich dort angeboten - ein VPN, eine Identität oder ein Publish-Login kommt in seine Startzeile - und ein Git-Login oder API-Schlüssel wird gegeben, sobald eine Sitzung läuft; das Web bietet *Einen damit starten…* an (das Formular eines neuen Starts mit der Option).
- Die Weboberfläche hat dasselbe auf ihrer Seite Anmeldungen (*An laufende Sandbox übergeben*; die Karte Netzwerk eines Starts führt dorthin) und Geheimnisse.

**`--keep`** schreibt die Optionen auch in die `.sandbox-ai.json` des Projekts (im Haupt-Workspace des Laufs) und vertraut der neuen Datei sofort, sodass der nächste Start sie hat.

- Nur solange die Datei genau die ist, der Sie vertraut haben (der Agent kann den Workspace schreiben; seine Änderung wird nie mit vertraut), oder sie legt eine für den Agenten des Laufs an. Geht das nicht, ändert sich nichts, nicht einmal der Lauf.
- Ein Git-Login wird als Verweis behalten (`--git-token-env URL=VAR`), nie als Token.
- Eine Token-Datei (`--file PATH`, `--git-token-file URL=FILE`) wird behandelt wie bei einem Start: eine über einen Link in einem Ordner erreichte, den eine Sandbox schreiben könnte, wird abgelehnt, eine in einem Workspace mit Warnung gegeben, ein relativer Pfad bleibt (und wird im Hinweis genannt) als die Datei, die er nannte.
- `sandbox-ai net show [RUN] --keep` behält, was der Lauf bisher bekam: was Sie mit `net allow` gaben, Wildcards, Netze, DNS, Host-Ports, Geräte, hinzugefügte Workspaces und was "immer" genehmigt wurde. Was eine Frage nur einmal oder für den Lauf öffnete, bleibt draußen (und wird genannt); `--keep-all` behält es auch. Beide zeigen jede Option vor dem Schreiben und werden abgelehnt, solange die Richtlinie des Administrators Antworten unterhalb von "immer" deckelt.
- Im Lauf gegebene Git-Logins und API-Schlüssel werden so nicht behalten (ein Hinweis nennt jeden Schlüssel mit der Option, die ihn zurückbringt): Geben Sie sie mit ihrem eigenen `--keep`.
- Ein Stopp fragt dasselbe und mehr ([Speichern, was ein Lauf bekam](#speichern-was-ein-lauf-bekam-wenn-er-endet)).

**Echtes DNS im Lauf:** `--dns` (oder `--nameserver IP`, wiederholbar) lässt den DNS-Stub der Sandbox jeden nicht festgeschriebenen Namen an diese Nameserver weiterleiten und jede Abfrage protokollieren (`dns.jsonl` im Log-Verzeichnis).

- Nur die eigenen Fragen des Stubs erreichen sie (UDP 53); die Adressen, auf die die Namen auflösen, bleiben zu, außer Sie erlauben sie auch.
- Ein Name mit Canary-Token wird nie weitergeleitet - außer `canaries=report` des Laufs lässt ihn durch (die Pentest-Vorlagen): gemeldet, geht er dann weiter wie jeder Name. Der Stub leitet nur Abfragen weiter, die den einen angesehenen Namen tragen: mehrere Fragen, ein komprimierter oder überlanger Name oder Einträge neben der Frage werden abgelehnt (`FORMERR`, in `egress-denied.jsonl` protokolliert, jeder Name auf Canary-Token durchsucht).
- Ein Programm, das diese Nameserver selbst fragt (`dig @SERVER`, UDP oder TCP), wird abgelehnt. Der Agent läuft als Benutzer des Supervisors, die Firewall erkennt die Fragen des Stubs also an einer Markierung auf seinen Sockets (nur ein Prozess mit `CAP_NET_ADMIN` setzt eine; der Agent hat keine), und der Verbindungs-Proxy listet sie nicht.
- Namen können den Stub weiter verlassen, protokolliert. Er braucht den Stub, den jeder Lauf mit Verbindungs-Proxy oder `--log-dir` hat.
- `--dns` beim Start ist etwas anderes: Dort nennt `resolv.conf` die Nameserver selbst, und sie sind ihm offen.

**Host-Ports im Lauf:** `--allow-host-port PORT` (wiederholbar) lässt die laufende Sandbox `127.0.0.1:PORT` des Hosts über ein Relay erreichen (pasta kann einer laufenden Sandbox keine Weiterleitung hinzufügen).

- Ein kleiner Prozess auf dem Host lauscht auf einem Unix-Socket im Lauf-Verzeichnis (Modus `0700`, vor dem Agenten verborgen) und verbindet jede Verbindung mit `127.0.0.1:PORT` des Hosts, nie anderswohin. In der Sandbox lauscht der Supervisor auf `127.0.0.1:PORT` und `[::1]:PORT`.
- Die Verbindungen passieren zuerst den Verbindungs-Proxy, wie beim Start (ein Push zu einem lokalen Git-Server trifft die Datenschutzprüfung).
- Nur Sie können ein Relay starten. Höchstens 16 Ports und 64 Verbindungen je Port gleichzeitig. `revoke --allow-host-port PORT` beendet es; es endet mit dem Lauf.
- Abgelehnt: ein seit dem Start weitergeleiteter Port oder einer, auf dem in der Sandbox schon etwas lauscht. Für Läufe ab sandbox-ai 0.1.37. Die Richtlinie des Administrators und die Modi `high` und `paranoid` lehnen es ab wie die Startoption.

**Ein Git-Login im Lauf:** `--git-token-env URL=NAME`, `--git-token-file URL=FILE` und `--git-token-secret URL=SECRET` lesen das Token auf dem Host (Ihre Variable, eine Datei von Ihnen mit Modus `0600` oder `sandbox-ai secrets`) und geben es über den Supervisor an den Verbindungs-Proxy des Laufs, wie einen `git-logins`-Eintrag beim Start.

- Der Proxy setzt es auf der Leitung in Gits Smart-HTTP-Anfragen an diesen Server ein, bis der Lauf endet. Kein Token gelangt in die Sandbox; das Git des Agenten braucht keines.
- Für einen Server, für den der Lauf schon einen Login hat (den der Liste, einer Identität, von `--token-proxy`), gilt der gegebene, wie eine `--git-token-*`-Option des Starts gegen die Liste gewinnt.
- Die eigene Liste des Laufs ist eine private Datei in seinem Lauf-Verzeichnis (Modus `0600`, vor dem Agenten verborgen, mit dem Lauf weg). `show` listet Server und Benutzer, nie das Token; `revoke --git-token-env URL=ANY` nimmt einen Login zurück.
- Ein mit `--token-proxy` gestarteter Lauf nimmt auch einen Login für seinen Proxy (vor 0.1.99 abgelehnt).
- `gh` sieht einen so hinzugefügten Login nicht (`GH_TOKEN` wird nur beim Start gesetzt). Die Datenschutzprüfung von Pushes kennt sein Token nur an der Form.
- Der Server öffnet wie beim Start: `https://github.com` die Host-Gruppe GitHub, ein anderer HTTPS-Server seinen Namen. Ein Loopback-Server (`http://localhost:3080`) ist erreichbar, wenn der Lauf seinen Port weiterleitet (`--allow-host-port` oder ein Login dafür beim Start) oder per Relay (`net allow --allow-host-port PORT`).
- Ein Lauf im Modus `high` oder `paranoid` bekommt nichts, was sein Modus ablehnt ([Sicherheitsmodi](security.md#sicherheitsmodi)).

**Wo der Proxy nicht einloggen kann** (ein Lauf ohne Verbindungs-Proxy `--no-proxy`, ein Server, den der Lauf nicht prüft `--no-inspect HOST`, ein Lauf eines älteren sandbox-ai): Ein Login kann stattdessen in das Sitzungsverzeichnis des Laufs geschrieben werden (für die Sandbox nur lesbar, mit dem Lauf entfernt); ein Git-Helper, den jeder Start einrichtet, antwortet Git damit.

- **Der Agent kann dort das Token lesen.** Es wird abgelehnt, solange Sie es nicht sagen: `git-logins give ... --in-sandbox` (`net allow ... --git-token-in-sandbox`); App und Weboberfläche stellen eine zweite Frage, die das sagt.
- `net show` und `git-logins list --run` kennzeichnen einen solchen Login ("in the sandbox").

**Stoppen:** `sandbox-ai stop NAME` beendet eine Sandbox aus einem anderen Terminal, gleich welche Art Start (Lauf, Sitzung, MCP-Server).

- Bei einem Lauf sendet es SIGTERM an den Launcher, der aufräumt wie nach einem normalen Ende, nachdem er geprüft hat, dass die PID noch dieser Launcher ist (Ihrer, mit der gemerkten Startzeit, `agent_sandbox.py`), und wartet bis zu `--wait SECONDS` (Standard 30).
- `sandbox-ai stop --all` stoppt jeden Start von Ihnen auf diesem Host, der läuft, pausiert ist oder ohne Launcher weiterläuft (Sitzungen, Läufe, Aufgaben; keine MCP-Server), nacheinander mit demselben Aufräumen, nach Rückfrage mit der Liste (`--yes`: ohne Rückfrage; in einer Sandbox abgelehnt). Es endet mit der Zahl der Gestoppten und mit Fehlercode, wenn einer nicht stoppte.
- `sandbox-ai net stop RUN` ist die ältere Form für Läufe; für eine Session oder einen MCP-Server führt es `sandbox-ai stop NAME` bzw. `mcp stop NAME` aus.
- `list` findet auch Sandboxen, die mit anderem `XDG_RUNTIME_DIR` (oder keinem, z. B. aus cron oder `su`) gestartet wurden: Es liest auch `/run/user/UID/sandbox-ai/runs` und `~/.local/state/sandbox-ai/runs`.

### Speichern, was ein Lauf bekam, wenn er endet

Was Sie einer Sandbox im Lauf geben, gilt bis sie endet. Beim Stoppen listet sandbox-ai, was sie bekam und ihre Projektdatei (`.sandbox-ai.json` ihres ersten Workspace) noch nicht hat, und fragt, ob es dort gespeichert werden soll:

```text
$ sandbox-ai stop web
web: what it got during its run that /home/me/app/.sandbox-ai.json lacks
  [x] host pypi.org (net allow)  id host:pypi.org
  [ ] host cdn.example (approved once)  id host:cdn.example
  [x] MCP server fetch (mcp attach; also kept in the session)  id mcp:fetch
  never saved: security mode low (mode): laxer than at its start (medium): ...
Save the ticked ones into /home/me/app/.sandbox-ai.json? [Y/n/choose]
```

| Gruppe | Einträge |
|---|---|
| **Angehakt** (mit Absicht für den Lauf oder länger gegeben) | `net allow`, Freigaben mit Antwort "für den Lauf" oder "immer", Geräte, Workspaces, MCP-Server und Helfer, Begleiter (`agents add`), Kits, Toolchains, Limits (`sandbox-ai limits`), ein strengerer Sicherheitsmodus |
| **Gelistet, nicht angehakt** | was eine Freigabe "einmal" erlaubte, was `--ask allow` von selbst erlaubte, was keinen Vermerk hat, wer es öffnete (`choose` fragt je Eintrag) |
| **Nie gespeichert** (mit Grund gelistet) | Git-Logins, API-Schlüssel und andere Geheimnisse; ein lockerer gewordener Sicherheitsmodus; ein Wildcard unterhalb eines geteilten Dienstes, das Sie nicht bestätigt haben; eine als Workspace hinzugefügte Datei oder ein schreibgeschützter Ordner; ein Ordner oder Plugin, das kein Kit ist; Optionen, die die Richtlinie des Administrators verbietet |

- Eine Richtlinie, die höchstens "für den Lauf" genehmigt, speichert nichts. In den Modi `high` und `paranoid` wird nichts angeboten, was der Modus bei einem Start ablehnt (es würde den nächsten Start stoppen). Gibt es nichts zu speichern, wird nichts gefragt.
- Die Datei wird geschrieben wie von `sandbox-ai net show --keep`: nur solange sie genau das ist, dem Sie vertraut haben (oder als neue Datei für den Agenten des Laufs), und danach wieder vertraut. Die Zeile nach dem Schreiben sagt, wie man es zurücknimmt.
- **Standardwert `keep_at_stop`:** `ask` (Standard), `save` (die angehakten Einträge, ungefragt, in einer Zeile gesagt) oder `off` (nichts). Setzen mit `sandbox-ai defaults set keep_at_stop save` oder in den Einstellungen der App. Ohne Terminal speichert `ask` nichts und sagt, wie.
- `sandbox-ai stop NAME --keep` speichert die angehakten Einträge; `--no-keep` speichert nichts, gleich welche Einstellung.
- Dieselbe Frage kommt am Ende eines Terminal-Starts, dessen Agent von selbst endete, und bei `net stop` und `session stop`. Stopp in App und Weboberfläche zeigen die Liste mit einem Häkchen je Eintrag (bei einem Start auf einem anderen Host dessen Datei dort). Der Notstopp fragt nichts.
- **`sandbox-ai keep NAME`** zeigt jederzeit die Liste eines laufenden Starts (`--json` für Programme). `--yes` speichert die angehakten Einträge, `--only ID` genau die genannten (auch nicht angehakte), `--all` jeden angebotenen.
- **Teams:** `sandbox-ai keep TEAM --team` listet jedes Mitglied eines laufenden Teams (Lead zuerst, ein Eintrag, den zwei Mitglieder bekamen, einmal). `sandbox-ai team stop TEAM` fragt einmal für alle Mitglieder (die Datei einmal genannt, die Einträge je Mitglied); `team remove-member` fragt für das Mitglied, das es stoppt; beide nehmen auch `--keep` und `--no-keep`.

**Was ein Lauf "für den Lauf" freigab** (eine Antwort *Für diesen Lauf erlauben*, `net allow` ohne `--keep`: Hosts, Namen, Adressen, Netze, DNS (`--dns`, `--nameserver IP`), Host-Ports) und der Stopp nicht speicherte, bleibt bei der Sitzung (in ihrem eigenen Verzeichnis, nie in der Projektdatei). Ihr nächstes Fortsetzen oder Neustarten fragt einmal:

```text
web: its last run released these for the run (not saved):
  host cdn.example.net (approved for the run)  id host:cdn.example.net
  address 93.184.216.34:8443 (approved for the run)  id address:93.184.216.34:8443
Release these again for this run? [Y/n/choose]
```

- Ja gibt sie nur für diesen Lauf wieder frei, als Startoptionen dieses Laufs (nie in die Optionen der Sitzung gespeichert; beim Fortsetzen danach wieder gefragt). *choose* fragt Eintrag für Eintrag; nein vergisst sie.
- Ohne Terminal wird nichts wieder freigegeben, und eine Zeile nennt `sandbox-ai resume NAME --again` (`--again-only ID` für einige, `--no-again` vergisst sie). `mcp attach --restart`, `mode --restart`, `agents add --restart` und `agents swap` nehmen dieselben drei Wörter. Fortsetzen und Neu starten in App und Weboberfläche fragen dasselbe; ein Neustart in einem Terminal-Tab fragt in diesem Terminal.
- **Nie angeboten:** was einmal erlaubt wurde, durch `--ask allow` oder ohne Vermerk; ein Login, Schlüssel oder anderes Geheimnis; ein Gerät, Workspace oder MCP-Server; was die Richtlinie des Administrators verbietet; was der Sicherheitsmodus bei einem Start ablehnt (`high` und `paranoid` lehnen `--allow-host` und `--allow-tcp` ab: jedes wird mit Grund gelistet).
- `sandbox-ai keep NAME --last-run [--json]` listet es für eine gestoppte Sitzung (bei einer laufenden oder pausierten: was ihr Neustart anböte, aus ihrem Lauf-Ordner gelesen).
- Ihr Standardwert `again_at_resume` entscheidet, wenn keine Option es tut: `ask` (Standard), `yes` (ungefragt wieder freigegeben, gesagt) oder `off` (nichts).
- Was wieder freigegeben wurde: die Historie der Sitzung (`sandbox-ai list --history NAME`) und das Log des Launchers.

### Was Sie auf „immer“ gestellt haben und ein Start nicht liest

- Zwei Orte halten ein „immer“: die Projektdatei (`net allow --keep`, Immer erlauben: `--allow-host`, `--allow-tcp`, eine Entscheidungsart, eine TLS-Ausnahme ...) und `approved.json` (Immer erlauben einer Frage). `approved.json` gilt für jeden Start des Projekts; die Projektdatei nur für einen Start, der sie **liest**.
- Ein Start, der sie nicht liest - `--no-config`, ein anderes `--config`, `resume NAME --last-config` (die Datei, wie sie sein letzter Start las) -, hat nicht, was die Datei behielt. Er **sagt es**: „N Freigaben, die Sie für dieses Projekt auf ‚immer‘ gestellt haben, gehören nicht zu diesem Start (Grund): ...“, mit den genauen Optionen, die sie hinzufügen. `--take-kept` übernimmt sie für diesen Start (nie gespeichert, die Datei bleibt unverändert), `--no-take-kept` startet ohne sie und ohne den Hinweis.
- `sandbox-ai resume NAME [--restart]` fragt in einem Terminal einmal (J übernimmt); ohne Terminal sagt es der Supervisor. Jeder Neustart nimmt auch `--take-kept` / `--no-take-kept`: `mode --restart`, `mcp attach|start --restart`, `agents add --restart`, `agents swap`. Die App (Neu starten, Fortsetzen, Fortsetzen mit..., Fortsetzen mehrerer, ein Moduswechsel oder ein MCP-Server mit Neustart, ein mit Neustart hinzugefügter oder getauschter Agent) und die Weboberfläche fragen dasselbe, einmal: Übernehmen, Ohne starten, Abbrechen. Ein Host, dessen sandbox-ai älter ist als diese Antworten, bekommt den Neustart ohne sie (in einem Terminal-Tab mit dessen eigenen Fragen), und App und Weboberfläche sagen, dass er älter ist.
- `sandbox-ai keep NAME --kept-always [--json]` listet, was für das Projekt einer Sitzung behalten wurde und ob ihr nächster Start es hat; `sandbox-ai net show LAUF` (und das Fenster der Netzfreigaben der App) listet es für einen Lauf, mit dem Grund, warum ihm eines fehlt.
- Eine Projektdatei, die sich seit Ihrer Vertrauensentscheidung geändert hat, verweigert den Start; die Absage nennt, was Sie darin behalten haben (aus der Kopie seines letzten Starts), und die Auswege. Ein Modus oder eine Richtlinie, die weniger als immer erlaubt, hält zurück, was immer erlaubt war (beim Start gesagt); ein strenger Modus verweigert das `--allow-host` der Datei und nennt die Option. Ein Keep, dessen Projektdatei nicht geschrieben werden kann, sagt „nicht behalten: gilt nur für diesen Lauf“.

### Der Kill-Switch: das Netz einer laufenden Sandbox kappen

`sandbox-ai net cut` kappt das Netz einer laufenden Sandbox sofort, für jedes Preset und jeden Agenten, ohne Neustart:

```bash
sandbox-ai net cut claude-1a2b3c4d remote   # cut the internet: only the local network and the host's ports stay
sandbox-ai net cut claude-1a2b3c4d local    # cut the local network and the host's ports: only the internet stays
sandbox-ai net cut claude-1a2b3c4d api      # only the model API stays (its provider, or its --llm server)
sandbox-ai net cut claude-1a2b3c4d all      # everything, the model API too
sandbox-ai net cut claude-1a2b3c4d off      # lifted: it reaches again what it may reach
sandbox-ai net cut --all-runs all           # the emergency stop: every running sandbox of yours at once
sandbox-ai net cut --all-runs off
```

**Was eine Kappung tut**

- Sie nimmt nur weg: Jeder Modus behält einen Teil dessen, was der Lauf erreichen darf (Startoptionen, im Lauf Erlaubtes, was Freigaben öffneten), nie mehr. `off` gibt genau das zurück.
- `api` behält die Hosts des Providers mit den Adressen, die der Start festgeschrieben hat (eine TLS-Verbindung zu einer solchen Adresse muss einen dieser Hosts nennen: ein anderer Name hinter demselben CDN wird abgelehnt), oder den `--llm`-Server mit Adresse und Port, oder auf dem Port des Hosts, auf dem er lauscht.
- Abfragen zählen als Internet: `remote`, `api` und `all` stoppen sie, außer für vom Start festgeschriebene Namen.
- Hinter Tor ist nur das Ziel von `--vpn-bypass-tcp` das lokale Netz; alles andere liegt jenseits von Tor, und `api` ist der Provider über Tor. Nie wird etwas jenseits von Tor oder einem VPN geöffnet.

**Wo sie hält (außerhalb der Reichweite des Agenten, dreifach)**

- Die Firewall des Supervisors: eine eigene Kette, vor jeder anderen Regel geprüft, die jedes Paket nach dem Ziel beurteilt, für das die Verbindung geöffnet wurde, sodass auch offene Verbindungen stoppen, UDP eingeschlossen.
- Der Verbindungs-Proxy: lehnt neue Verbindungen ab und schließt die offenen, die die Kappung verbietet.
- Seine eigenen Relays der Host-Ports und sein DNS-Stub. Fragen zu dem, was die Kappung verbietet, werden ohne Rückfrage abgelehnt.
- Nur Sie erreichen den Control-Socket; die Firewall zu ändern braucht eine Capability, die der Agent nicht hat; die Dateien des Proxys sind vor ihm verborgen.

**Wen sie umfasst**

- MCP-Server, Helfer und Team-Mitglieder des Laufs (jedes hat eigene Sandbox und eigenen Supervisor; `--only` lässt sie aus), auch spätere (`mcp attach --live`): Sie werden gekappt, bevor ihr Agent läuft.
- Ein verliehener WireGuard-, Mullvad- oder Tailscale-Tunnel ([ein Schlüssel, ein Tunnel](#mcp-lent-tunnel)): Die Verbindungen des VPN-Containers für die MCP-Server treffen auf die Kappung wie der eigene Verkehr des Agenten zum selben Ziel; offene enden sofort.
- Ein Katalog-MCP-Server (ein Image mit Netz, ein Container je Verbindung, hinter einem VPN oder nicht) hat keinen Supervisor, den eine Kappung erreicht: Solange der Lauf gekappt ist (jeder Modus), lehnt das Relay des Laufs seine Anfragen ab (Tool-Aufrufe, Ressourcen; Handshake und Listen passieren). Server ohne Netz laufen weiter.
- Ein Server, den sich zwei Läufe teilen, bleibt gekappt, solange einer von ihnen es ist (nur was jede Kappung behält, bleibt erreichbar, z. B. `remote+api`); das Aufheben einer Kappung sagt, welche andere dort noch hält, und fragt auf einem Terminal einmal, ob auch diese aufgehoben wird. `net cut --all-runs off` hebt alle auf.
- Eine pausierte Sandbox behält die Kappung für ihr Fortsetzen, das sie setzt, bevor es zurückkehrt.

**Dauer und Sichtbarkeit**

- Sie gilt, bis sie aufgehoben wird oder der Lauf endet. `net list` und `sandbox-ai list --json` zeigen sie (`cut`); `net show` nennt sie.
- Läufe eines sandbox-ai vor 0.1.94 oder mit mehr als 64 Host-Ports oder 512 Modell-API-Adressen haben keinen Kill-Switch (der Start sagt es): stoppen oder neu starten.
- **App:** Sitzungen › Kill-Switch (auch für mehrere gewählte). Datei › Notaus (`Ctrl+Shift+X` aus jedem Fenster, die Schaltfläche in der Kopfzeile) kappt jede Sandbox hier und auf jedem Host von `sandbox-ai hosts` auf einmal, ohne Rückfrage, und nennt jeden Host oder jede Sandbox, die es nicht erreichte. Datei › Jede Kappung aufheben… fragt zuerst.
- **Web-Oberfläche:** die Karte Netzwerk… eines Starts hat den Kill-Switch (ein Modus und Kappen, oder Kappung aufheben, solange eine gilt); ihre Liste der in diesem Lauf abgelehnten Ziele hebt eine Kappung, einen Taint oder eine Antwort von Ihnen auf (Kappung aufheben, Taint aufheben…, Wieder fragen) und öffnet den Sicherheitsmodus (Sicherheitsmodus…) aus der Zeile.

## VPN

Ein VPN kann vor einer Sandbox sitzen (Podman-Backend):

- Der Tunnel läuft in einem eigenen Container im Netzwerk-Namespace des Pods.
- Ein **Kill-Switch** lässt sonst nichts hinaus (IPv4 und IPv6).
- Bevor der Agent startet, werden die von außen gesehenen Adressen und das DNS **geprüft**.
- Firewall, Verbindungs-Proxy und Freigaben von sandbox-ai arbeiten wie immer; ihre Verbindungen verlassen die Sandbox durch den Tunnel.

```bash
sandbox-ai build vpn                                        # once: localhost/sandbox-ai-vpn (WireGuard, OpenVPN, Tailscale)
sandbox-ai build tor                                        # once, for Tor profiles: localhost/sandbox-ai-tor
sandbox-ai vpn add home --wireguard ~/Downloads/wg-home.conf  # any wg-quick file: your own server, Proton, IVPN, AirVPN ...
sandbox-ai vpn add mv --mullvad --location se-sto           # asks for the account number (not shown, not kept)
sandbox-ai vpn add office --openvpn office.ovpn --auth-secret OFFICE_LOGIN
sandbox-ai vpn add ts --tailscale --auth-key-secret TS_KEY --exit-node exit-1
sandbox-ai vpn add anon --tor --socks --exit-country de     # Tor; --bridges FILE for obfs4 bridges
sandbox-ai vpn list                                         # also: show NAME, remove NAME, --json
sandbox-ai vpn set ts --exit-node exit-2 --auth-key-secret TS_NEW   # change a profile in place (its keys stay)
sandbox-ai vpn check mv                                     # bring it up alone, check it, take it down
sandbox-ai claude --vpn mv                                  # or "options": ["--vpn", "mv"] in .sandbox-ai.json
```

**`sandbox-ai vpn set NAME`** ändert ein Profil an Ort und Stelle (Schlüssel bleiben, werden nie gezeigt):

| Profil | Optionen |
|---|---|
| jedes | `--provider NAME` |
| OpenVPN | `--auth-secret SECRET` |
| Mullvad | `--account-secret SECRET` |
| Tailscale | `--auth-key-secret SECRET`, `--exit-node HOST`, `--login-server URL`, `--hostname NAME` |
| Tor | `--exit-country CC` und Bootstrap-Einstellungen |

- `none` leert einen Wert, der fehlen darf; was nicht zur Art des Profils passt, wird abgelehnt.
- Für spätere Starts: Ein VPN wird eingerichtet, bevor der Agent startet; eine laufende Sandbox behält also ihr VPN (Neustart mit `--vpn PROFILE`).
- Neue Schlüssel- oder Konfigurationsdatei: `vpn add NAME ... --force`.
- `vpn show NAME --json` nennt unter `"settings"`, was `set` ändert (Bearbeiten… in App und Weboberfläche füllt seine Felder daraus).

| Typ | Profil aus | Tunnel |
|---|---|---|
| WireGuard | `--wireguard FILE`: jede wg-quick-Konfiguration: mehrere Peers, Endpunkte als Namen oder IPv4/IPv6-Adressen, Teilmengen von `AllowedIPs` (ein Split-Tunnel), `PresharedKey`, `PersistentKeepalive`, `MTU`, `DNS`. Abgelehnt: `PreUp`/`PostUp`/`PreDown`/`PostDown` (wg-quick führt sie als root aus), `Table`, `SaveConfig = true` | `wg0`: das WireGuard des Kernels, wenn der Host sein Modul geladen hat, sonst wireguard-go über `/dev/net/tun` (ein Image ohne wireguard-go sagt es: Modul mit `sudo modprobe wireguard` laden) |
| Mullvad | `--mullvad [--account-secret SECRET] [--location se\|se-sto\|RELAY] [--no-ipv6] [--endpoint-ipv6]`: Ein neuer WireGuard-Schlüssel wird bei Mullvads API registriert (ein Gerät Ihres Kontos), ein Relay aus dessen Liste gewählt. Die Kontonummer kommt aus `sandbox-ai secrets` oder wird eingetippt, dient dieser einen Anfrage und wird nie geschrieben oder ausgegeben; `sandbox-ai vpn rotate NAME` gibt dem Gerät einen neuen Schlüssel | wie WireGuard, DNS `10.64.0.1`; die Prüfung fragt `am.i.mullvad.net`, das einen Mullvad-Ausgang bestätigt |
| Proton VPN | Proton hat keine einfache Schlüssel-API (sein Login ist SRP): WireGuard-Konfiguration im Proton-Konto herunterladen und mit `--wireguard` hinzufügen | wie WireGuard |
| OpenVPN | `--openvpn FILE [--auth-secret SECRET] [--split]`: eine Client-`.ovpn`. Dateien, die sie daneben nennt (`ca`, `cert`, `key`, `tls-auth`, `tls-crypt` ...), werden übernommen; Benutzername und Passwort (`auth-user-pass FILE` daneben oder inline) wandern als `USER:PASSWORD` in `sandbox-ai secrets`. Abgelehnt: was Programme ausführt (`up`, `down`, `script-security`, `plugin` ...), andere Dateien liest oder schreibt (`config`, `log`, `management`, `askpass` ...), Proxys, tap-Geräte, `<connection>`-Blöcke und unbekannte Direktiven | `tun0`, ein voller Tunnel, außer mit `--split` (dann die Routen des Servers; der Rest bleibt gesperrt) |
| Tailscale, Headscale | `--tailscale [--auth-key-secret SECRET] [--exit-node HOST] [--login-server URL] [--ephemeral] [--tailnet-allow CIDR]` | `tailscale0`: tailscaled im tun-Modus |
| Tor | `--tor [--bridges FILE \| --bridge-secret SECRET] [--exit-country CC[,CC]] [--socks] [--bootstrap-timeout SECONDS] [--bootstrap-attempts N] [--bootstrap-stall SECONDS]`: Bridges sind obfs4- oder einfache Zeilen, wie bridges.torproject.org sie gibt, aus einer `0600`-Datei (in `sandbox-ai secrets` gehalten) oder einem Geheimnis von Ihnen | keine Schnittstelle: tors TransPort nimmt jede TCP-Verbindung, sein DNSPort jede Abfrage ([Tor](#tor)) |

**Wie es läuft.** Der Launcher legt den Pod an; der VPN-Container tritt ihm bei: `localhost/sandbox-ai-vpn` (WireGuard-Werkzeuge, wireguard-go, OpenVPN, Tailscale, nftables) oder für Tor `localhost/sandbox-ai-tor` (tor, obfs4proxy, nftables).

- Schreibgeschützt; keine Capability außer `NET_ADMIN` (plus `NET_RAW` für tailscaled; bei Tor `SETUID`, `SETGID` und `NET_BIND_SERVICE` statt `/dev/net/tun`: tor bindet Port 53 und wird dann `debian-tor`), `/dev/net/tun` und vom Host nichts außer seinem Laufzeit-Skript (und dem Node-Zustand von Tailscale). Profil und Schlüssel kommen über seine Standardeingabe.
- Ablauf: Endpunkte einmal auflösen, Kill-Switch laden, Tunnel hochfahren, Prüfungen laufen lassen, die erlaubten Host-Namen des Agenten über den Resolver des VPN auflösen; dann startet der Container des Agenten im selben Pod. Der Tunnel besteht, bis der Agent endet.

**Kill-Switch** (nftables-Tabelle `sandbox_ai_vpn`, IPv4 und IPv6 gleich):

- Pakete verlassen die Sandbox nur über `lo`, die Schnittstelle des Tunnels und als eigene Pakete des Tunnels (markiert: WireGuards fwmark und OpenVPNs `--mark` `0xca6c`; tailscaleds `0x80000`) zu den beim Start aufgelösten Endpunkt-Adressen, -Ports und -Protokollen. Eine Markierung zu setzen braucht `CAP_NET_ADMIN`, das weder Agent noch Proxy haben. Der Name des Endpunkts wird nicht erneut abgefragt.
- Eine Verbindung wird nicht nach ihrem Zustand durchgelassen: Nichts, was durch den Tunnel ging, läuft über den Uplink weiter, wenn der Tunnel wegfällt.
- Eine Familie, von der der Tunnel keine Adresse hat (ein reines IPv4-VPN), wird gesperrt, nicht durchgelassen. Ein Split-Tunnel routet nur seine Netze; der Rest wird abgelehnt.
- Ein Tunnel, der stirbt, hinterlässt den Kill-Switch (der Lauf sagt es); nichts kommt hinaus, bis die Sandbox endet.
- Tailscale mit Exit-Node lässt den markierten Verkehr von tailscaled (Koordinationsserver, DERP-Relays, Peers) überallhin; alles andere nur über `tailscale0`.

**Prüfungen** vor dem Start des Agenten (und mit `sandbox-ai vpn check NAME`), für IPv4 und IPv6 getrennt, aus dem Namespace:

- **Adresse:** Was die Echo-Dienste sehen (Standard `api64.ipify.org` und `ifconfig.co`; bei Mullvad zuerst `am.i.mullvad.net`), muss sich von der öffentlichen Adresse dieses Hosts unterscheiden, zur selben Zeit vom Host erfragt (mit `--podman-url`: die des Rechners der Engine, dort aus einem einfachen Container des VPN-Images erfragt). Mullvad muss seinen Ausgang bestätigen. Eine Familie, die der Tunnel nicht trägt, muss unerreichbar bleiben.
- **DNS:** Jeder VPN-Resolver muss über die Schnittstelle des Tunnels erreicht werden und antworten; `whoami.akamai.net` (antwortet mit der Adresse des fragenden Resolvers) darf die eigene Adresse dieses Hosts nicht zeigen (ein DNS-Leck).

Wie eine fehlgeschlagene Prüfung wirkt:

- Sie stoppt den Start mit den Gründen; `--vpn-check warn` warnt nur. Ein VPN, das dort endet, wo dieser Host ist (Ihr eigener Server zu Hause, von zu Hause genutzt), scheitert an der Adressprüfung absichtlich: Nehmen Sie dort `--vpn-check warn`.
- Die Ergebnisse gehen ins Terminal und nach `vpn.jsonl` im Log-Verzeichnis des Laufs (keine Schlüssel).
- Echo-Dienste je Profil: `vpn add ... --check-url URL`, `--no-dns-probe`; `--provider mullvad` ergänzt Mullvads eigene Prüfung (aus dem Resolver einer WireGuard-Datei erraten). Für jedes Profil: `~/.config/sandbox-ai/vpn/checks.json` (`{"urls": [...], "dns_probe": "whoami.akamai.net", "timeout": 8, "recheck": 600, "attempts": 2}`).
- Ein eben hochgefahrener Tunnel antwortet vielleicht nicht sofort: Die Adressprüfung versucht es erneut (`attempts`, 1-6; Standard 2, bei Tor 4; 3, 6 und 12 s Abstand, innerhalb der Wartezeit des Starts) nach einem gescheiterten Austausch oder ausbleibender Antwort. Nie bei dem, was der Kill-Switch oder eine fehlende Route ablehnt (hinter Tor nach jedem Fehler außer einer fehlenden Adresse), und nie nach einer Antwort.

**Im Lauf** werden Adresse und Resolver alle `recheck` Sekunden erneut geprüft (Standard 600, `0`: nur beim Start), gegen die dann aktuelle öffentliche Adresse dieses Hosts; jede Prüfung geht nach `vpn.jsonl` (`"recheck": true`).

- Ein Leck (die eigene Adresse dieses Hosts außen gesehen, eine Adresse einer Familie, die der Tunnel nicht trägt, ein am Tunnel vorbei erreichter Resolver) beendet den Lauf; `--vpn-check warn` sagt es nur.
- Ein Tunnel, der stockt, wird gesagt, nicht gestoppt: Der Kill-Switch hält alles drinnen.
- Diese Prüfungen (und Abfragen im Lauf erlaubter Namen) passieren die eigene Firewall des Agenten: Ihre Sockets tragen die Markierung `0xca6d` (nur ein Prozess mit `CAP_NET_ADMIN` kann sie setzen), sie messen also den Tunnel, nicht Proxy oder Allow-Liste; der Kill-Switch hält sie wie alles andere.
- Bei Tor kommt die erste Prüfung eine Minute nach dem Start, `recheck` `0` zählt als Standard, eine Adresse, die kein Tor-Exit ist, ist ein Leck, und dieser Host fragt check.torproject.org im Lauf nichts.

**DNS.** Ohne `--dns` bleiben die erlaubten Namen festgeschrieben, beim Start über das VPN aufgelöst. Mit `--dns` sind die Resolver der Sandbox die des VPN, über den Tunnel erreicht: das `DNS` der Konfiguration, Mullvads `10.64.0.1`, was der OpenVPN-Server pusht, Tailscales `100.100.100.100`. `--nameserver` kollidiert mit `--vpn`; andere wählen Sie im Profil (`vpn add NAME ... --dns IP --force`).

**Tailscale.**

- Mit `--exit-node` geht jede Verbindung durch den Exit-Node. Ohne ihn geht nur das Tailnet durch Tailscale: Der Agent darf `100.64.0.0/10` und `fd7a:115c:a1e0::/48` erreichen (oder was `--tailnet-allow` nennt; die ACLs des Tailnets gelten auch); alles andere folgt den eigenen Regeln der Sandbox über das normale Netz, ohne Adressprüfung.
- Der Zustand des Nodes liegt je Profil in `~/.local/share/sandbox-ai/vpn/NAME` (nur der VPN-Container mountet ihn), ein Profil läuft also immer nur einmal. `--ephemeral` (mit Auth-Key) gibt jedem Start einen eigenen Node.
- Ohne Auth-Key gibt der erste Start eine Login-URL aus. `--login-server` nutzt einen Headscale-Server.

<a id="tor"></a>**Tor.** Tor ist kein VPN: tor läuft als Client in einem eigenen Container, `localhost/sandbox-ai-tor` (`sandbox-ai build tor`; obfs4proxy und GeoIP-Dateien; keine VPN-Software), anstelle des VPN-Containers.

*Wie der Verkehr läuft*

- Keine Tunnel-Schnittstelle: Jede TCP-Verbindung des Namespace wird auf tors TransPort umgeleitet (`127.0.0.1:9040`). Die eigenen des Agenten erreichen zuerst den Verbindungs-Proxy, es gelten also Allow-Liste, Freigaben, TLS-Inspektion und Verbindungs-Log.
- Jede Abfrage auf Port 53 geht an tors DNSPort (`127.0.53.1`), nur IPv4-Antworten (eine AAAA-Frage bekommt keine Adresse: nichts hier erreicht IPv6).
- Alles verlässt die Sandbox über Tor, auch die eigenen API-Verbindungen des Agenten.
- `.onion`-Namen lösen auf `10.192.0.0/10` auf (AutomapHostsOnResolve), das die Sandbox erreichen darf, sofern das `allow_within` der Richtlinie es nicht ausschließt: mit `--dns` jeder `.onion`, den der Agent abfragt, ohne es die `.onion`-Namen seiner Allow-Liste.
- Nur hinter einem Tor-Profil bekommen die Sandbox des Agenten, die eines Command-Servers und der Container eines MCP-Servers `SANDBOX_AI_TOR=1` und `SANDBOX_AI_TOR_VIRTUAL_NETWORK=10.192.0.0/10`, damit ein Fetcher, der private Adressen ablehnt, genau dieses Netz nimmt.

*Kill-Switch*

- Hinaus darf nur der eigene Benutzer von tor (`debian-tor`, uid 950, im Image fest; nur ein Prozess mit `CAP_SETUID` könnte ihn annehmen), über IPv4-TCP, nur zu seinen Bridges, wenn er welche hat. Anderes UDP und alles IPv6 wird verworfen.
- Ein MCP-Server hinter einem Tor-Profil, dessen Image als uid 950, als tor-Benutzername oder als Name läuft, den sein eigenes `/etc/passwd` auf uid 950 abbildet, wird abgelehnt (er teilte diese Ausnahme). Die Datei wird aus dem Image gelesen, ohne es zu starten; ein Name, dessen uid sich nicht finden lässt, wird ebenfalls abgelehnt.

*SocksPort*

- `--socks` fügt in der Sandbox einen SocksPort bei `127.0.0.1:9050` hinzu (`IsolateDestAddr`) für Programme, die SOCKS sprechen: Chromium oder Playwright mit `--proxy-server=socks5://127.0.0.1:9050`, `curl --socks5-hostname`, torsocks.
- Was hindurchgeht, umgeht den Verbindungs-Proxy (keine Allow-Liste, Freigaben oder Verbindungs-Log; Tor allein trägt es), deshalb ist er aus, solange man ihn nicht verlangt.
- Der Tor Browser braucht nichts davon: `--browser torbrowser` stellt ihn neben den Agenten auf einen eigenen SocksPort, den der Agent nicht erreicht ([Tor Browser](environment.md#tor-browser---browser-torbrowser)).

*Bootstrap und Prüfungen*

- Die Bridges erscheinen nie im Profil, im Plan, in den Logs oder in einer Meldung, nur ihre Anzahl.
- tor muss auf 100 % bootstrappen. Jeder Versuch hat 300 s, bis zum Doppelten, solange sein Prozentsatz noch steigt. Einer ohne neuen Prozentsatz seit 90 s ist festgefahren: tor startet in seinem Container neu (neuer Guard, frische Circuits) hinter demselben Kill-Switch, der zwischen den Versuchen geladen bleibt. Insgesamt 3 Versuche, jeder gesagt ("Tor bootstrap stalled at 69% (Loading relay descriptors) for 90 s; trying again (2 of 3)"); im Terminal zeigt der Balken des Starts tors Prozentsatz und den Versuch.
- Danach sagt der Fehler, was versucht wurde, die letzte Bootstrap-Zeile und was hilft (Bridges, ein anderes Netz, die Uhr des Hosts).
- Die Einstellungen gehören dem Profil: `vpn add NAME --tor ... --bootstrap-timeout SECONDS --bootstrap-attempts N --bootstrap-stall SECONDS` oder `sandbox-ai vpn set NAME --bootstrap-timeout 600 --bootstrap-attempts 5` (`default` setzt eine zurück).
- Der Start einer Sitzung wartet, solange er neue Schritte meldet (tor nennt seinen Prozentsatz, und alle 30 s einen, der bleibt), und gibt erst nach 120 s ohne einen oder 20 Minuten insgesamt auf (mehr, wenn das Profil mehr erlaubt) und sagt welches. Auf einen MCP-Server hinter eigenem Tor wird ebenso gewartet.
- Dann: `check.torproject.org/api/ip` muss für die außen gesehene Adresse `"IsTor": true` antworten; tors DNSPort muss antworten und einen `.onion`-Namen abbilden; eine an `1.1.1.1` gesendete Abfrage muss ihn ebenfalls erreichen; eine IPv6-Literal-Adresse muss unerreichbar bleiben.
- Die eigenen Abfragen des Tor-Containers (diese Prüfungen, die Prüfungen im Lauf, ein im Lauf erlaubter Name) gehen direkt an tors DNSPort, nicht durch den Resolver davor, der 256 Abfragen der Sandbox auf einmal annimmt: Ein Agent, der DNS flutet (`--dns`), kann sie nicht aushungern. Eine Prüfung im Lauf sagt, wie viele Abfragen dieser Resolver verwarf; eine gescheiterte Prüfung wird gesagt und protokolliert; nur ein Leck beendet den Lauf.

*Grenzen*

- Im Image des Agenten wird nichts gebraucht: Der Tor-Container trägt alles (für Seiten: der eigene Browser der Sandbox, `--browser`).
- Nur TCP (kein UDP, also kein QUIC: Browser weichen auf TCP aus; kein Ping oder NTP), nur IPv4, langsamer. Viele Seiten, auch der Provider des Agenten, können Tor-Exits ablehnen oder herausfordern.
- Das Exit-Relay sieht, was nicht verschlüsselt ist: Nutzen Sie HTTPS. Der Verbindungs-Proxy öffnet in der Sandbox weiter TLS zur Inspektion (ein Programm hinter dem SocksPort trifft die echten Zertifikate).
- `--no-proxy` wird abgelehnt.
- tors DNSPort ist für den Agenten geschlossen, außer der Start hat `--dns` oder `--egress-all-allow`. `sandbox-ai net allow --dns` im Lauf öffnet ihn nicht; ein im Lauf erlaubter Name wird über tor im Tor-Container des Laufs abgefragt. Für `.onion`-Namen mit ihnen starten oder mit `--dns`.

<a id="tor-nutzen"></a>**So nutzt man Tor in einem Tor-Lauf.** Nichts einzurichten: Tor ist transparent, kein Proxy zu konfigurieren, kein `127.0.0.1:9050` nötig.

- Jede TCP-Verbindung in der Sandbox (die des Agenten, einfaches `curl`, `git`, `pip` oder `npm`, MCP-Server, der Sitzungs-Browser) geht von selbst durch tors TransPort, nach dem Verbindungs-Proxy (Allow-Liste, Freigaben und Log wie immer). `https://check.torproject.org/api/ip` antwortet `"IsTor": true`.
- Abfragen gehen durch tor; `.onion`-Namen lösen auf (jeder mit `--dns`, sonst die der Allow-Liste) und werden wie üblich verbunden.
- Kein UDP außer DNS, kein IPv6: kein Ping, Traceroute, NTP oder QUIC. tor nimmt eine Verbindung an, bevor sein Exit das Ziel erreicht, ein geschlossener Port zeigt sich also als Reset, nicht als "connection refused".
- Der SocksPort `socks5h://127.0.0.1:9050` existiert nur mit `--socks` eines Profils (`curl --socks5-hostname`, torsocks) und umgeht den Verbindungs-Proxy.
- **Jeder Agent erfährt das von Anfang an:** ein kurzer Hinweis mit den eigenen Fakten des Laufs (SocksPort oder keiner, `.onion`-Abfragen, `--vpn-bypass-tcp`, die Exit-Prüfung), auch als `/sandbox/session/network.md`; ein VPN-Profil bekommt einen Zwei-Zeilen-Hinweis. Der Probelauf zeigt ihn (`network_note`). Wo jeder Agent ihn bekommt:

| Agent | Träger |
|---|---|
| Claude Code | verwaltete `/etc/claude-code/CLAUDE.md` |
| Codex | `-c developer_instructions` (nach Ihren aus `config.toml` angefügt) |
| OpenCode, OpenCode 2 | `instructions` |
| Qwen Code | `--append-system-prompt` |
| DSH | System-Prompt |
| Goose | Top-Of-Mind-Datei |
| Hermes | ein in jeder Sitzung geladener Skill |
| OpenHands | Suffix der System-Nachricht |
| Pi | ein Abschnitt seines System-Prompts |
| oh-my-pi | ein Abschnitt seines System-Prompts |
| Mistral Vibe | ein Skill `sandbox-ai-run` (Name und Beschreibung stehen im System-Prompt von Vibe) |
| ZCode | ein Skill `sandbox-ai-run` (Name und Beschreibung stehen im System-Prompt von ZCode) |
| nanobot | ein immer geladener Skill (jede Runde in seinem System-Prompt) |
| Letta Code | ein Mod von sandbox-ai (eine System-Erinnerung vor der ersten Nachricht jeder Unterhaltung) |

<a id="tor-status"></a>**Funktioniert Tor gerade?** `sandbox-ai tor status NAME [--circuits] [--json]` fragt das tor eines laufenden Tor-Starts, von tor selbst, nie von einem Dienst im Internet: seine Bootstrap-Phase (`Bootstrapped 100%`), ob ein Circuit steht, seine Streams, Version und die neuesten Warnungen seines eigenen Logs. `--circuits` ergänzt Zweck jedes Circuits und das Relay jedes Hops (Nickname, Adresse, Land aus tors eigener GeoIP-Datei).

| `state` | Bedeutung |
|---|---|
| `ready` | bootstrapped, ein Circuit steht |
| `bootstrapping` | noch nicht |
| `no-circuits` | bootstrapped, keiner steht: das Netz ist weggefallen |
| `down` | tor antwortet nicht (Grund und tors letzte Warnungen kommen mit) |

- `sandbox-ai tor new-identity NAME` sendet tor `SIGNAL NEWNYM`: Ab jetzt geöffnete Verbindungen nutzen neue Circuits (eine offene Seite behält ihre bis zum Neuladen; tor begrenzt das Signal auf eines je 10 s und sagt es).
- `sandbox-ai tor log NAME [--lines N] [--since END] [--json]` zeigt tors eigene Log-Zeilen.
- Auf einem anderen Rechner: `sandbox-ai hosts run HOST -- tor status NAME` (die App tut das für die Starts eines Hosts).
- Nichts davon erreicht das Internet: kein `check.torproject.org` von der App oder sandbox-ai, nichts, was eine Anfrage als die von sandbox-ai kennzeichnete. (Eine eigene Prüfung aus dem Browser der Sandbox, `https://check.torproject.org`, öffnen Sie selbst; die eigene Adressprüfung des Starts geht durch Tor, siehe oben.)
- tors `ControlPort` bleibt geschlossen (`ControlPort 0`): Der Agent teilt den Loopback des Pods, ein TCP-Control-Port wäre auch seiner. tors `ControlSocket` ist ein Unix-Socket im tmpfs des Tor-Containers, den der Container des Agenten nicht erreicht; `sandbox-ai tor ...` nutzt `podman exec` in diesen Container als tors eigener Benutzer.
- Ein Tor-Start eines älteren sandbox-ai hat keinen Control-Socket (tor läuft, kann aber nicht gefragt werden): Der Status sagt es, und `sandbox-ai resume NAME --restart` gibt ihm einen.

**In der App:** Hinter Tor sitzt in der Titelleiste der Browser-Ansicht ein kleines rundes Symbol: grün tor funktioniert, gelb startet oder kein Circuit, rot antwortet nicht, grau unbekannt. Sein Tooltip sagt, wie weit tor gebootstrappt ist und wie viele Circuits es hat; die Tor-Zeile der Seite Sitzungen sagt es auch, ebenso der VPN-Teil des Boards bei einem aktiven Board.

- Ein Klick öffnet das Tor-Fenster: jeder Circuit mit dem Relay jedes Hops (Entry, Middle, Exit) und seinem Land, tors Warnungen, **Neue Circuits** (`tor new-identity`) und **Tor-Log** (auch Einsehen > Logs).
- Die *Neue Identität* des Tor Browsers (die auch den Browser neu startet und sein Profil leert) bleibt die Schaltfläche der Browser-Ansicht.

<a id="nichts-an-tor-vorbei"></a>**Nichts an Tor vorbei.** Ein Tor-Start erreicht nichts von Ihrer eigenen Adresse aus.

- Seine MCP-Server mit Netz laufen ebenfalls hinter Tor (unten; auch für `mcp start --for` und `mcp attach --live`).
- Keine URL des Agenten öffnet sich in Ihrem Browser: `xdg-open` der Sandbox erreicht kein Relay (öffnen Sie die Seite im Tor Browser: `--browser torbrowser`).
- Im Lauf erlaubte Namen werden über tor abgefragt. Der Launcher fragt keinen `--llm`-Server von diesem Host nach seinem Kontextfenster.
- **Loopback-Ports des Hosts werden abgelehnt:** `--allow-host-port`, ein `--llm`-Server auf diesem Rechner, ein Git-Server auf localhost und `sandbox-ai net allow --allow-host-port` im Lauf, denn was dort lauscht (ein Proxy, Ihr eigener Tor- oder VPN-Client, ein URL-abrufender Server), erreicht das Internet von Ihrer Adresse aus. `--vpn-bypass-host-ports` lässt sie hinein, wenn Sie es meinen.
- **Ein `--llm`-Server in Ihrem lokalen Netz** wird abgelehnt (Tors Exits lehnen private Adressen ab, und sonst verlässt nichts die Sandbox), außer `--vpn-bypass-tcp ADDRESS:PORT` nennt ihn: Genau diese IPv4-Adresse und dieser TCP-Port (10/8, 172.16/12, 192.168/16, 169.254/16) wird dann an Tor vorbei erreicht, durch den Verbindungs-Proxy wie alles andere. Der Rest Ihres Netzes bleibt zu; was dort lauscht, könnte das Internet von Ihrer Adresse aus erreichen.
- **Weiter von Ihrer eigenen Adresse:** die Grundlinie des Starts (eine Anfrage an check.torproject.org zum Vergleich) und was Sie selbst ausführen: `sandbox-ai llm status` (der Status des `--llm`-Servers des Starts in der App; einen Internet-Server mit `llm add ... --vpn PROFILE` hinzufügen, damit er durch dieses Profil gelesen wird), `mcp add` und `build`, die Images ziehen.

**Geheimnisse.** Private und Preshared-Schlüssel, OpenVPN-Zugangsdaten und Auth-Keys liegen in `sandbox-ai secrets` (Keyring oder `0600`-Dateien); die Profile in `~/.config/sandbox-ai/vpn` (`0600`) halten den Rest, und die Konfiguration eines OpenVPN-Profils mit ihrem Client-Schlüssel (ebenfalls `0600`).

- Nur der VPN-Container bekommt sie, über seine Standardeingabe: nie die Dateien, die Umgebung oder Logs des Agenten oder eines MCP-Servers, und nie den Plan des Probelaufs (er zeigt Profil, Endpunkte, Schnittstelle und Prüfungen).
- Sobald es Profile gibt, darf kein Workspace, Mount (auch schreibgeschützte), Kit, `--copy` oder keine Datei-Option diese Verzeichnisse oder Geheimnis-Dateien einer Sandbox zeigen; ein Workspace oder Mount, mit dem der Agent ein Profil ändern könnte, wird abgelehnt.

**MCP-Server.** Mit `--vpn` laufen die MCP-Server des Starts, die das Netz erreichen, ebenfalls hinter seinem VPN, je in einem eigenen Container.

- Ein Server ohne Netz braucht keines. Einer mit eigenem VPN behält es (bei Tor muss es ebenfalls ein Tor-Profil sein). Ein reiner Bubblewrap-Server mit Netz wird abgelehnt. Einer, der schon ohne das VPN des Starts läuft, muss vorher gestoppt werden: `sandbox-ai mcp stop NAME`.
- `mcp start NAME --for START` und `mcp attach NAME START --live` stellen sie ebenfalls hinter das VPN des Starts. Ein dahinter gestellter Server stoppt bei einer gescheiterten Prüfung, was sein eigenes `--vpn-check` auch sagt.
- Ein Server mit Befehl nimmt `--vpn PROFILE` in seinen `options`; ein Katalog-Server mit Netz bekommt eines mit `sandbox-ai mcp add NAME --network egress-all --vpn PROFILE` (oder `"vpn": "PROFILE"` in `mcp.json`); `sandbox-ai mcp start NAME --vpn PROFILE` stellt eines für diesen Start davor.
- Die Container eines Katalog-Servers treten dem Namespace des VPN-Containers bei (`--network container:...`); eine gescheiterte Prüfung stoppt den Server. Sein Netz wird dort gehalten wie ohne VPN: Der VPN-Container lädt seine Egress-Regeln (das Internet, nicht die Netze neben oder hinter dem Tunnel wie die Adressen eines Tailnets oder des Providers; die Hosts eines Allowlist-Servers durch den Tunnel aufgelöst und festgeschrieben), und jede Verbindung prüft sie.

<a id="mcp-lent-tunnel"></a>**Ein Schlüssel, ein Tunnel: Der Start leiht seinen Tunnel.** Ein WireGuard-Schlüssel (auch Mullvads) und ein dauerhafter Tailscale-Node funktionieren nur in einer Sandbox zugleich. Ein MCP-Server mit Netz hinter einem solchen `--vpn` baut daher keinen eigenen Tunnel auf (derselbe Schlüssel zweimal): Der VPN-Container des Starts leiht seinen Tunnel. `sandbox-ai claude --vpn mullvad --mcp fetch` baut einen Tunnel auf; der Agent und seine Server verlassen die Sandbox durch ihn.

*Wie es funktioniert*

- Der Server behält seine eigene Sandbox, Firewall und Regeln; nur sein Weg hinaus ist der Tunnel des Starts.
- Sein VPN-Container borgt ihn: kein Tunnel, kein Schlüssel, kein tun-Gerät; ein Kill-Switch, durch den nichts außer über Loopback hinausgeht (wie hinter Tor: jede IPv4-TCP-Verbindung geht an sein Relay, jede Abfrage auf Port 53 an den Resolver des Relays; anderes UDP und IPv6 wird verworfen).
- Das Relay reicht jede Verbindung über einen Unix-Socket in einem privaten Ordner, den nur diese VPN-Container mounten, an den VPN-Container des Starts weiter, der sie durch den Tunnel nur zu öffentlichen IPv4-Adressen öffnet (nie zur eigenen Sandbox des Starts, zu Loopback oder den Netzen neben dem Tunnel).
- Der Socket bedient nur die eigenen Server des Laufs: Jede Anfrage trägt das Token des Laufs (256 Zufallsbits, je Lauf neu, diesen Containern über die Standardeingabe übergeben, nie in Umgebung, Kommandozeile oder Log). Eine ohne es (ein Container, den ein anderer Lauf zurückließ, alles andere, das den Ordner bekam) wird verweigert und endet.
- Unter macOS ist der Ordner des Sockets ein Podman-Volume in der VM von podman machine, in der alle diese Container laufen.

*Lebenslauf*

- Ein solcher Server kommt hoch, sobald der Tunnel des Starts steht, ist eine Instanz dieses Laufs allein (`NAME.HASH`, nie mit einem anderen Start geteilt) und stoppt, wenn der Start endet; ohne den Tunnel erreicht er nichts.
- Dasselbe gilt für einen Server, dessen eigene Definition das Profil des Starts nennt, und für `mcp start NAME --for START` und `mcp attach NAME START --live`, solange START läuft (für einen START, der nicht läuft, kommt der Server mit seinem nächsten Start hoch).
- Ein Server, dessen Definition ein anderes Profil nennt, behält einen eigenen Tunnel dieses Profils; ebenso Tor (jede Sandbox ihr eigenes Tor), OpenVPN und ein ephemeres Tailscale-Profil.
- `mcp start NAME --vpn PROFILE` mit einem Profil, das eine andere Sandbox hält, wird abgelehnt und nennt den Halter (starten Sie ihn stattdessen mit `--for` dieses Starts).
- Kann der VPN-Container des Starts nicht verleihen (sein Socket lässt sich nicht anlegen), wird ein Start mit solchen Servern abgelehnt (sie erreichten nichts); ein Start ohne sie geht mit Warnung weiter. Ein später angehängter Server (`mcp attach NAME START --live`, `mcp start NAME --for START`) wird mit diesem Grund abgelehnt, bis der Start neu gestartet wird.
- Ein getöteter Start (SIGKILL, ein Neustart) hinterlässt `~/.local/share/sandbox-ai/vpn/.lend/RUN` (macOS: auch das Volume `sandbox-ai-lend-RUN`): `sandbox-ai gc` entfernt die beendeter Läufe, nie die eines Laufs, der noch läuft.

*Was ein geliehener Tunnel trägt, und Grenzen*

- TCP-Verbindungen zu öffentlichen IPv4-Adressen (jeder Port) und Abfragen über den Resolver des Tunnels. Sonst kein UDP, kein IPv6, nichts aus den privaten, Carrier-Grade-NAT- (eines Tailnets), Link-Local-, Multicast- oder reservierten Netzen.
- Das Relay eines Servers gibt dem VPN-Container des Starts höchstens 256 Verbindungen und Abfragen auf einmal (der Start bedient 512 für alle seine Server; der Rest wird geschlossen oder verworfen). Eine Verbindung, bei der eine Seite geschlossen hat, wird nach 120 s Stille geschlossen.
- Ein Start, dessen Verbindungen alle belegt sind, ist beschäftigt, nicht fort: Seine Server bleiben oben. Er antwortet weiter dem VPN-Container eines Servers, der nach ihm sucht (8 eigene Plätze), ein startender Server kommt also hoch. Einer, dessen Suche abgelehnt wird, fragt erneut (nach 0,5, 1, 2, 4, dann alle 5 s, bis zu 60 s) und sagt dann, der Tunnel des Starts sei beschäftigt, nicht dass er nicht verliehen werde.

*Der Kill-Switch (`sandbox-ai net cut`) und ein geliehener Tunnel*

- Geliehene Verbindungen werden wie der eigene Verkehr des Agenten zum selben Ziel gehalten: Sie passieren die Firewall des Starts erst nach ihrer Kappungs-Kette.
- `all` und `remote` stoppen sie. `api` behält nur die zur eigenen Modell-API des Starts, ein Helfer mit anderem Provider verliert also sein Netz, solange diese Kappung hält (die Firewall beurteilt eine geliehene Verbindung nach ihrer Adresse; die Namensprüfung von `api` macht der Verbindungs-Proxy, den ein Command-Server und ein Helfer in ihrer eigenen Sandbox haben).
- `local` lässt sie, außer einer Abfrage, bei der der Resolver des Tunnels eine private Adresse hat (Mullvads `10.64.0.1`): Das ist für den Kill-Switch das lokale Netz, auch für die eigenen Abfragen des Agenten.
- Eine offene geliehene Verbindung endet sofort (die Kappung beantwortet ihre Pakete mit einem Reset; eine, die nichts sagt, endet bei der nächsten Keepalive-Probe, binnen etwa 15 s). Neue und Abfragen werden abgelehnt; `off` gibt alles zurück.
- Die Kappung erreicht einen solchen Server wie jeden anderen des Laufs: Ein Server mit Befehl und ein Helfer werden auch in ihrer eigenen Sandbox gekappt, ein Katalog-Server über das Relay des Laufs, das seine Anfragen ablehnt.

<a id="mcp-hinter-tor"></a>**MCP-Server hinter Tor.** Tor ist dort transparent: Jede TCP-Verbindung geht an tors TransPort (der sie sofort annimmt und dann einen Exit das Ziel versuchen lässt); jede Abfrage auf Port 53 geht an seinen DNSPort, der nur A, AAAA (nie mit Adresse) und PTR beantwortet; sonst kommt nichts hinaus (kein UDP, ICMP oder Raw-Sockets). Jeder Katalog-Server wird daran gemessen (`tests/test_mcp_tor_matrix.py`; ein neuerer Katalogeintrag sagt seinen eigenen, als `tor` in `mcp catalog --json`):

| Hinter Tor | Server |
|---|---|
| Funktionieren (nur TCP) | bluesky, brave-search, duckduckgo, gowitness, playwright, signal, telegram, telegram-user, web-fetch, whatsapp, whatweb, youtube, crtsh, ffuf, sqlmap |
| Funktionieren teilweise (`mcp add ... --vpn TOR`, `mcp set --vpn TOR` und jeder Start sagen, was nicht) | osint-mcp, openosint, dnstwist, nuclei: DNS für andere Eintragstypen (MX, TXT, NS ...) beantwortet tors Resolver nicht; die Netzwerk-Templates von nuclei sähen jeden Port offen. searxng: braucht eine `SEARXNG_URL`, die ein Tor-Exit erreicht (eine öffentliche oder `.onion`-Instanz, keine aus Ihrem Netz) |
| Abgelehnt, mit Grund | nmap: seine Connect-Scans durch tors TransPort sähen jeden Port offen, kein gemeldeter Port-Zustand stimmte also (stellen Sie stattdessen ein VPN-Profil eines anderen Typs davor) |

Server ohne Netz bekommen gar kein VPN.

**Was garantiert ist, und wie es geprüft wird.** Ein MCP-Server, dessen VPN sein eigenes, das des Starts oder das von `mcp start --vpn` ist, erreicht das Netz nur durch dieses VPN, auf jedem Weg, auf dem er hochkommt (`--mcp` eines Starts, ein Helfer, ein Team-Mitglied, `mcp start [--for]`, `mcp attach [--live]`, ein Neustart, ein von mehreren Starts geteilter Server, die App und das Board), oder er läuft nicht.

- Eine Funktion entscheidet das Netz jedes Servers (`mcp.server_network`); jeder Befehl, der einen startet, wird daraus gebaut.
- **Katalog-Server:** Seine Verbindung ist ein Container, angelegt, nicht gestartet, im Namespace seines VPN-Containers über dessen ID (nicht Namen). Nur solange der VPN-Container mit seinem Kill-Switch läuft, nur wenn `podman inspect` genau `container:ID` als sein Netz zeigt, und nach seinem Start noch einmal geprüft; alles andere entfernt ihn ungestartet.
- **Server mit Befehl (oder ein Helfer):** läuft in einem Pod mit dem VPN-Container; nach seinem Start muss `podman inspect` den Server und den VPN-Container im Namespace des Pods zeigen, mit Kill-Switch, sonst wird der Server gestoppt.
- Ein schon laufender Server wird erneut geprüft, bevor ein weiterer Start ihn nutzt. Endet sein VPN-Container oder fällt sein Tunnel aus, wird der Server gestoppt (der Kill-Switch hält inzwischen alles drinnen; kein Ausweichen auf ein anderes Netz).
- Seine Abfragen gehen durch den Tunnel an den Resolver des VPN, welchen Resolver er auch fragt. IPv6 und Loopback oder weitergeleitete Ports des Hosts werden nicht erreicht. Ein Tailscale-Profil ohne Exit-Node (es trägt nur das Tailnet) wird als Weg hinaus eines Servers abgelehnt.
- Eine Instanz mit eigenen Limits (`--mcp-limits`, `NAME.HASH`) hat einen eigenen VPN-Container und Pod, auf dieselbe Weise belegt. Ein Dienst (`--service`) in einem Start mit `--vpn` muss nach dem Start den Namespace des VPN-Containers mit Kill-Switch zeigen, sonst wird er entfernt und der Lauf startet nicht.
- **Tests:** jeder Weg hoch x Serverart x VPN-Art (`tests/test_mcp_vpn.py`, jeder Testlauf); ein WireGuard-Tunnel im Kernel zwischen Netzwerk-Namespaces (`tests/test_mcp_vpn_live.py`); echte Container mit einem Stand-in-VPN-Container, dem Pod eines Command-Servers und einem Tor-Profil durchgängig (`tests/test_mcp_vpn_podman_live.py`) im Killswitch-Job der CI, der scheitert, wenn sie übersprungen werden.

**LLM-Server.** Ein [LLM-Server](llm.md#llm-server-lokal-und-entfernt), hinzugefügt mit `sandbox-ai llm add NAME ... --vpn PROFILE`, bringt sein VPN mit: `--llm NAME` impliziert `--vpn PROFILE`, und der Name des Servers wird wie andere erlaubte Namen durch den Tunnel aufgelöst. `sandbox-ai llm check|models|status NAME` bauen das Profil in einem eigenen Container auf (geprüft wie bei einem Start) und senden Abfragen, Verbindungen und Anfragen durch ihn: Ein Server, den nur das VPN erreicht, wird von dort geprüft, wo der Agent ihn erreicht.

**Grenzen.**

- Bubblewrap wird nicht unterstützt (`--vpn` mit `--backend bwrap` wird abgelehnt, siehe TODO.md).
- `--allow-host-port` erreicht weiter den Loopback des Hosts, am Tunnel vorbei, wie verlangt (bei Tor nur mit `--vpn-bypass-host-ports`).
- Im Lauf erlaubte Namen (`sandbox-ai net allow --allow-host`, Freigaben) werden von den eigenen Resolvern des VPN in seinem laufenden Container abgefragt.
- Auf dem Board der Desktop-App sind diese Optionen der VPN-Teil (`--vpn`, `--vpn-check`, `--vpn-bypass-host-ports`, `--vpn-bypass-tcp`).

## Verbindungs-Proxy

Jede TCP-Verbindung des Agenten läuft durch einen Proxy, den sandbox-ai mit der Sandbox startet. Er ist standardmäßig an; `--no-proxy` schaltet ihn ab (`--offline` hat nichts zu proxyen).

- **Transparent:** Die Firewall leitet jede Verbindung um (nftables-NAT im Namespace der Sandbox); Programme brauchen keine Proxy-Einstellungen. Der Proxy verbindet sich selbst mit dem ursprünglichen Ziel, weiter hinter der Allow-Liste der Firewall, und lehnt sofort ab, was die Netzwerkoptionen nicht erlauben.
- **TLS wird geöffnet** mit einer CA, die nur für diesen Lauf erzeugt wird (Schlüssel und Zertifikate bleiben im privaten Verzeichnis des Proxys und verschwinden mit dem Lauf).
  - Der Agent vertraut ihr über das System-Bundle und `SSL_CERT_FILE`, `REQUESTS_CA_BUNDLE`, `CURL_CA_BUNDLE`, `GIT_SSL_CAINFO`, `PIP_CERT`, `CARGO_HTTP_CAINFO`, `NODE_EXTRA_CA_CERTS` und ähnliche.
  - Der Proxy prüft den echten Server gegen die CAs des Systems. Über TCP wird nur HTTP/1.1 angeboten; WebSockets funktionieren; HTTP/3 siehe unten.
- **HTTP/3 (QUIC, UDP-Port 443):**
  - Jedes Backend: UDP an Port 443, das der Lauf nicht erlaubt, wird sofort mit *port unreachable* beantwortet, so dass ein Programm, das zuerst HTTP/3 versucht, sofort auf HTTPS über TCP ausweicht (wo der Proxy und die Freigaben es sehen). Jeder Versuch ist ein abgelehntes Paket mit `"quic": true`.
  - Podman auf diesem Rechner, sobald die Pakete des Gateways da sind: Der Proxy nimmt auch HTTP/3 an. `sandbox-ai build` und `sandbox-ai doctor --fix` laden sie (aioquic und was es braucht, per SHA-256 festgelegt in `sandbox/quic.lock`) nach `~/.local/share/sandbox-ai/extras/quic-HASH/`, bei jedem Start Datei für Datei gegen diese Wheels geprüft (etwas geändert, hinzugefügt oder fehlend: neu geladen, sonst das Ausweichen) und schreibgeschützt eingebunden; ohne sie sagt ein Start das einmal und bleibt beim Ausweichen.
  - Ein Gateway-Prozess des Proxys beendet QUIC mit der Sitzungs-CA; jede Anfrage durchläuft dieselben Regeln, Prüfungen, Zugangsdaten und Protokolle wie über TCP und geht als HTTP/1.1 über TLS an den Server. Die Einträge haben `"protocol": "h3"`; die Wire-Ansicht zeigt zuerst die HTTP/3-Frames, dann was weitergeschickt wurde. Die `:authority` einer Anfrage ist ihr Host-Header: Auf einer Adresse, die nur für die Namen des Laufs offen ist, ist eine, die eine andere Seite als den Servernamen nennt, ein 403, wie über TCP.
  - Über QUIC wird nichts gefragt: Eine Verbindung, die gefragt oder abgelehnt würde, wird sofort geschlossen (ein QUIC-CONNECTION_CLOSE, `quic-refused`), und das Programm weicht auf TCP aus, wo gefragt wird.
  - Das Gateway läuft als eigener Benutzer (uid 952, gestartet von einem Starter, den der Proxy startet, solange er noch den Benutzer wechseln darf), dem die Firewall gar kein Netz gibt und der nichts vom Proxy lesen (Schlüssel, Erlaubnisliste, Logins) und ihm kein Signal schicken kann; es ist mit Landlock eingeschränkt (nur lesend Python und seine Pakete, nichts schreibbar), nicht dumpbar, und sein eigener seccomp-Filter (unabhängig von `SANDBOX_AI_SYSCALL_FILTER`: kein io_uring, keine neuen Namespaces, kein Aufruf, den der Filter nicht kennt) erlaubt keinen Socket außer dem zum Proxy; ein Rechner ohne Tabelle seiner Aufrufe hat kein Gateway. Stirbt es mehr als dreimal in 10 Minuten, bleibt der Lauf beim Ausweichen. Nicht mit Bubblewrap, Tor oder entferntem Podman; der Browser lässt QUIC nur an, wenn das Gateway da ist.
- **Protokolliert:** jede HTTP-Anfrage (Methode, volle URL, Status, Header, Bodys: die ersten 64 KiB der Anfrage, die ersten 512 KiB der Antwort, gzip/deflate entpackt), jede andere Verbindung (Ziel, Bytes, Dauer) und alles Abgelehnte.
  - **Wie auf der Leitung:** der Kopf jeder Anfrage genau so, wie der Proxy ihn an den Server schrieb, und der Kopf jeder Antwort, wie er kam, mit der Chunk-Rahmung ihrer Inhalte: die vorgegebene Ansicht (App, Web, `sandbox-ai logs VERZ --connections`), durchsuchbar und filterbar, und *Als curl / Python / Ruby kopieren*. Die Zugangsdaten, die der Proxy einsetzte, sind dort Sternchen ([die Ansicht wie auf der Leitung](observe.md#die-ansicht-wie-auf-der-leitung-suche-und-kopieren-als)).
  - Ein Body, den das Log schon enthält (eine Modell-Anfrage wiederholt ihren System-Prompt und die Tools), wird ein Verweis (`"same_as"`: Verbindung, Zeit, Digest). Eine binäre Antwort (ein Download) wird bis zur selben Grenze protokolliert; Bilder, Videos und Audio nur mit Typ, Größe und SHA-256, außer `response_media` ist true; `connection_bodies text` hält Downloads nur mit Größe, Digest und ersten 64 Bytes. Was gesendet wurde (ein binärer Upload), wird bis 64 KiB protokolliert.
  - Geschwärzt mit `redact_activity` an (standardmäßig aus: die Einträge behalten genau, was gesendet und empfangen wurde, auch Anmeldungen, die eigenen Schlüssel des Proxys und die Geheimnisse des Starts - die Logs enthalten dann Zugangsdaten im Klartext, in Dateien, die die Sandbox nicht erreicht, [siehe](observe.md#schwärzung-der-einträge)): die Schlüssel und Token, die der Proxy einsetzt, die Geheimnisse des Starts, die Canary-Token, Header mit Namen wie Schlüssel, Token oder Geheimnisse, tokenartige Query-Parameter und JSON-Felder, bekannte Token-Formate.
  - Datei: `connections-ZEIT-RUN.jsonl` in `--log-dir`, sonst `~/.local/state/sandbox-ai/logs/PROJEKT-HASH`; eine je Lauf, die ältesten werden über 1 GiB gelöscht. Nach dem Lauf gibt sandbox-ai eine Zusammenfassung aus.
- **Push-Prüfung im Netz:** Ein Git-Push über HTTP(S) wird gehalten, bis die Datenschutzprüfung ihn gesehen hat.
  - Der Proxy liest die Ref-Updates; ein Prüfer (ohne Capability, außerhalb von Firejail) findet die Commits in den Workspaces und durchsucht, was dem Remote fehlt, mit den vollen Regeln einschließlich Ihrer eigenen (die der Agent nie sieht).
  - Ein blockierender Fund lehnt den Push ab, wie ein Git-Server es täte, die Funde als `remote:`-Zeilen. Hooks, `--no-verify` oder ein anderer `core.hooksPath` ändern nichts.
  - Ein Push, den der Prüfer nicht prüfen kann (Commits aus einem Klon außerhalb der Workspaces, ein unbekanntes Format, mehr als 100 Push-Optionen), wird ebenfalls abgelehnt. Push-Optionen (`git push -o`; GitLab macht daraus Titel und Beschreibungen von Merge Requests) werden wie Commits geprüft.
  - Durchsucht wird nur, was ein Ref-Update erreicht: Objekte im Pack, die kein gepushter Ref erreicht (ein hängender Commit oder Blob), speichert der Server ungeprüft.
- **Publish-Prüfung:** Was der Agent über eine API statt per Push veröffentlicht (Issues, Pull und Merge Requests, Kommentare, Reviews, Releases, Gists, Snippets, Wiki-Seiten, Commit-Status, über eine Contents-API geschriebene Dateien, Paket-Uploads), trifft dieselben Regeln, auch Ihre ([was der Agent über eine API veröffentlicht](observe.md#was-der-agent-über-eine-api-veröffentlicht)).
- **Git-LFS-Uploads** (`git lfs push`, der Pre-Push-Hook von `git lfs install`) senden die Dateien vor Gits Push, der nur Pointer-Dateien trägt: Die Prüfung liest sie nie. Solange sie an ist, wird ein Upload (eine Batch-Anfrage der Operation `upload`, ein `PUT` eines Objekts an LFS-Pfade von Gitea, GitHub oder GitLab) gefragt (`--ask`; mit `--ask off` abgelehnt); Downloads gehen weiter. `--privacy-check off` lässt Uploads ungefragt durch.
- **SSH** wird abgelehnt, außer zu mit `--allow-net` erlaubten Bereichen und zum mit `--allow-tcp IP:PORT` genannten Port (beim Start oder mit `sandbox-ai net allow`). Nie zu einem öffentlichen Git-Host oder einem Bereich, der einen enthält, und nie zu dem, was nur genehmigt wurde: Ein Push über SSH umginge die Prüfung. Mit `--privacy-check off` werden weder Pushes noch SSH geprüft.

Die Push-Prüfung findet, was ihre Regeln beschreiben; sie verhindert versehentliche Veröffentlichung, keinen entschlossenen Agenten: Absichtlich kodierte Daten (base64, ein Archiv, Verschlüsselung) passieren jede Mustersuche. Das Verbindungs-Log hält fest, was gesendet wurde, so oder so.

**Programme, die Zertifikate pinnen oder eine eigene CA-Liste mitbringen**, lehnen die Sitzungs-CA ab; der Proxy protokolliert eine solche Verbindung als `tls-refused` mit Hinweis. Ein Programm, das nur während des Handshakes verschwand (ein kurzer Befehl, der mit offener Anfrage endete: Reset oder EOF, kein TLS-Alert), wird als `tls-refused` mit `"abandoned": true` protokolliert; es hat nichts abgelehnt und braucht keine Ausnahme.

`--no-inspect HOST` (oder `'*.example.org'`) reicht TLS zu diesem Host ungeöffnet durch:

- Nur sein Name und die Bytes werden protokolliert; Pushes dorthin werden nicht geprüft, öffentliche Git-Hosts lassen sich also nicht ausnehmen, solange die Datenschutzprüfung an ist.
- Der vom Programm genannte Name (SNI) muss der dieses Hosts sein: Die Adresse hat der Lauf dafür festgelegt (`--allow-host`), oder die eigene Abfrage des Hosts liefert sie, oder - als letzter Ausweg - sein Zertifikat belegt sie (die System-CAs, `--upstream-ca`). Die Anfrage darin nennt die Site, und ein Front-End, das auch andere Sites bedient (ein CDN), trägt die Verbindung zu jeder von ihnen weiter; der Start sagt es.
- Ein Server, dessen Zertifikat das System nicht vertraut (selbstsigniert, interne CA), geht so durch, sobald sein Host erlaubt ist: Für die Adresse braucht es nichts am Zertifikat.
- Live: `sandbox-ai net allow RUN --no-inspect HOST` (neue Verbindungen; `net revoke` nimmt es zurück), mit den Prüfungen des Starts (kein öffentlicher Git-Host bei eingeschalteter Datenschutzprüfung, kein Host mit Schlüssel oder Regeln).

**Ein Server, dessen Zertifikat das System nicht vertraut** (selbstsigniert, abgelaufen, anderer Name, private CA), setzt das Programm nicht mehr zurück. Der Proxy zeigt ihm ein Zertifikat einer zweiten CA des Laufs, der nichts vertraut, mit den Namen des Servers: Ein Programm, das prüft, scheitert wie am Server selbst (`curl`: certificate verify failed), `curl -k` funktioniert und die Anfrage wird wie jede andere geprüft. Das Log sagt warum (`tls-upstream-failed`: selbstsigniert, abgelaufen, Hostname passt nicht, unbekannter Aussteller; Subject, Issuer, Gültigkeit und sha256 des Zertifikats; `mirrored`). Nicht für den Modell-Provider, einen `--llm`-Server (eigenes `--ca`) oder einen Host, für den der Proxy einen Schlüssel hält, außer Sie wählen es ausdrücklich (unten). Pro Host oder für den ganzen Lauf heben Sie es auf, beim Start oder während der Lauf läuft (ohne Neustart):

- **Erlauben:** `--decide untrusted-certs@HOST=allow` (oder `sandbox-ai approvals kinds RUN untrusted-certs@HOST=allow`, `--keep` für spätere Starts; `ask` stellt eine Frage; `deny`, der Standard, spiegelt den Fehler). Das Programm sieht ein Zertifikat der Sitzungs-CA und funktioniert ohne `-k`; dann prüft nichts diesen Server. Die Richtlinie des Administrators kann es zurückhalten (`forbid_decide`).
- **Jeder Host des Laufs:** `--decide untrusted-certs=allow` (laufend `sandbox-ai approvals kinds RUN untrusted-certs=allow`); eine Entscheidung für einen Host geht ihr vor.
- **Mit Logins und Schlüsseln:** `allow` fügt einem solchen Server kein Git-Login, keinen `--api-key`- und keinen `--llm`-Schlüssel hinzu (eine Anfrage, die einen braucht, bekommt ein `403`, das es sagt), und ein Host, für den der Proxy einen hält, bleibt geprüft. `--decide untrusted-certs@HOST=allow-logins` (oder `untrusted-certs=allow-logins` für jeden Host; laufend `sandbox-ai approvals kinds RUN untrusted-certs@HOST=allow-logins`, `--keep`) erlaubt es und fügt sie hinzu wie bei einem geprüften Server. Start und Änderung geben eine Warnzeile aus; `forbid_decide` hält es ebenfalls zurück.
- **Der Modell-Provider oder ein `--llm`-Server:** nur, wo die Entscheidung genau diesen Host nennt: `--decide untrusted-certs@api.example.com=allow` (sein Verkehr geht an den ungeprüften Server), `allow-logins` sendet auch den Schlüssel des Proxys dafür. Der Wert für den ganzen Lauf und eine Domain darüber decken ihn nie. Eine Warnzeile beim Start und bei der Änderung.
- **Seiner CA vertrauen:** `--upstream-ca HOST=DATEI` (eine PEM-Datei von Ihnen; Projektdatei, Standard `upstream_ca` oder `sandbox-ai net allow RUN --upstream-ca HOST=DATEI`, `net revoke RUN --upstream-ca HOST`): Der Host wird wirklich geprüft. Die Datei wird in das Verzeichnis des Proxys kopiert, nie in die Sandbox.
- **Ungeöffnet durchreichen:** `--no-inspect HOST`, oben.
- In der App: Netzwerkfreigaben › Zertifikate und TLS… (auch in Terminals › Solange sie läuft), die Blockiert-Liste und das Rechtsklick-Menü eines Verbindungs-Eintrags; für spätere Starts der Teil Verbindungs-Proxy des Boards.

**Ein Zertifikat, das seine CA zurückgezogen hat (gesperrt).** Python und die meisten Programme prüfen keine Sperrung, ein gesperrtes, sonst gültiges Zertifikat würde also durchgehen. Der Proxy fragt die CA (Entscheidung `revocation`): den OCSP-Responder aus dem Zertifikat (die Anfrage wird mit `openssl` gebaut, die Antwort allein gegen den Aussteller geprüft), sonst die CRL seiner Verteilungspunkte (geprüft, je URL bis zu ihrem nächsten Update behalten). Er holt nur die Adressen, die das Zertifikat nennt (http, https; 5 Sekunden, 64 KiB je Antwort, 8 MiB je CRL; eine private Adresse nur für einen Server, der selbst auf einer liegt, nie eine Link-Local-Adresse wie der Metadatendienst der Cloud, nie eine NAT64-Adresse), nie über die Entscheidungen Ihrer Erlaubnisliste und nie vom Agenten gesehen; jeder Abruf ist ein Eintrag `revocation-fetch` im Verbindungslog (nach seinen Abfragen dieser Namen wird nie gefragt, und sie werden nie für den Agenten erlaubt: ein nicht erlaubter Name wird für den Proxy sofort abgewiesen, der Status ist unbekannt, und `dns.jsonl` hält ihn als eigene Abfrage des Proxys fest), und ein Status wird je Zertifikat (sha256) bis zum nächsten Update der Antwort behalten, höchstens einen Tag (ein unbekannter fünf Minuten).

- **Gesperrt** wird wie ein nicht vertrauenswürdiges Zertifikat gespiegelt (`why`: `revoked (keyCompromise, since ...)`): Jeder Client scheitert mit seinem eigenen Zertifikatsfehler und entscheidet mit seinem eigenen Schalter; `untrusted-certs@HOST=allow` hebt es auf (die Frage sagt „revoked").
- **Unbekannt** (niemand antwortet, keine Adresse im Zertifikat) geht durch wie bei einem Browser (Soft-Fail), und der Eintrag sagt `revocation: unknown (Grund)`. `--decide revocation@HOST=hard` (oder `revocation=hard` für den Lauf; live `sandbox-ai approvals kinds RUN revocation@HOST=hard`, `--keep`) macht es auch zum Fehler; `off` fragt die CA nichts. Ein *must-staple*-Zertifikat mit unbekanntem Status scheitert auch bei soft: Der Proxy sieht keine geheftete Antwort. Den Modellanbieter, einen `--llm`-Server und einen Host, für den der Proxy einen Schlüssel hält, hält es nie auf, außer Sie wählen `hard` für sie. In der App: Zertifikate und TLS… › Sperrprüfung.
- **Jeder Client, nicht nur curl:** Die Spiegelung liegt auf der TLS-Schicht, also bekommen curl, wget, git, `openssl s_client`, Python (`urllib`, `requests`) und Node bei einem selbstsignierten, abgelaufenen, falsch benannten, von unbekannter CA ausgestellten oder gesperrten Zertifikat jeweils ihren eigenen Zertifikatsfehler und entscheiden mit ihrem eigenen Schalter (`curl -k`, `wget --no-check-certificate`, `git -c http.sslVerify=false`, `s_client` ohne `-verify_return_error`, `verify=False`, `NODE_TLS_REJECT_UNAUTHORIZED=0`); mit `untrusted-certs@HOST=allow` laufen sie ohne.
- **Was die Abfangung verbirgt**, wird stattdessen aufgezeichnet: TLS-Version und Cipher des Servers, eine schwache Signatur (SHA-1, MD5), ein kurzer Schlüssel (RSA unter 2048 Bit) im Anfrage-Eintrag (`upstream_tls`) und im TLS-Debug-Bereich. **Certificate Pinning in einem Programm kann über eine geöffnete Verbindung nicht funktionieren** (es sieht das Zertifikat des Proxys): Nehmen Sie `--no-inspect HOST` für den Host eines solchen Programms.

**Anfragen je Host.** Einen Host zu erlauben, erlaubt jede Anfrage an ihn: Mit `--allow-github` könnte ein Agent über `api.github.com` auch Gists oder Issues anlegen. `--allow-http 'HOST METHODS PATH'` engt das ein:

- Hat ein Host (oder `*.DOMAIN`) Regeln, erreichen ihn nur passende Anfragen; alles andere bekommt ein `403`, das der Agent lesen kann, und eine `denied`-Zeile im Log.
- Im Pfad passt `*` innerhalb eines Segments, `**` über Segmente. Pfade werden verglichen, wie der Server sie auflöst: dekodiert, ohne Query und `;Parameter`, `..` und doppelte Schrägstriche aufgelöst. Eine Anfrage mit zwei `Host`-Headern wird abgelehnt.

```bash
sandbox-ai claude --allow-github \
  --allow-http 'api.github.com GET,HEAD /**' \
  --allow-http 'api.github.com POST /repos/me/app/pulls'
```

- Regeln gelten für jeden Namen, den eine Anfrage erreichen könnte: den geprüften Servernamen, den `Host`-Header (ein Zertifikat deckt oft viele Namen, und Server wie GitHub routen nach `Host`) und die festgeschriebenen Adressen des Hosts. Ein anderer Name oder die nackte IP ist kein Weg daran vorbei; ein anderer `Host` als der geprüfte Name wird abgelehnt, wo Regeln gelten.
- Sie brauchen den Proxy; ein Host unter `--no-inspect` kann keine haben.
- `--allow-http` ist ein [Regelwerk](approvals.md#regelwerke) unter anderen: Regeldateien ergänzen `deny` und `ask`, Bedingungen auf Query, Header und JSON-Body und Regel-IDs im Log.

| Protokolliert als | Bedeutung |
|---|---|
| `http` | Eine Anfrage und ihre Antwort (`push` enthält das Urteil der Prüfung) |
| `tls-passthrough` | TLS ungeöffnet durchgereicht (`--no-inspect`) |
| `tls`, `tcp` | Andere Protokolle, in TLS oder einfach: `protocol` (postgres, mysql, mssql, redis, mongodb, ldap, smb, ftp, smtp, pop3, imap, ssh, tcp; an den ersten Bytes erkannt, sonst am Port) und `capture`: beide Richtungen, wie sie gingen ([die Aufzeichnung](observe.md#verbindungen-die-kein-http-sind)) |
| `upgraded` | Ein WebSocket nach dem Upgrade |
| `denied` | Von den Netzwerkoptionen oder einer Regel nicht erlaubt, oder SSH abgelehnt; mit Prozess und dem, was der Client sandte ([Logs](observe.md#egress--und-dateizugriffs-logs)) |
| `revocation-fetch` | Die eigene Frage des Proxys an eine CA (OCSP-Responder, CRL-Server): `method`, `url`, `status`, `bytes`, `ms`, der `host` und die `connection`, für die sie war |
| `tls-refused`, `tls-upstream-failed` | Das Programm lehnte die Sitzungs-CA ab, oder das Zertifikat des Servers wird nicht vertraut (`why`, `certificate`, `mirrored`; eine Anfrage darauf trägt `upstream_certificate`) |

**Der Proxy-Prozess** läuft als eigener Benutzer in der Sandbox, ohne Capabilities und mit `no_new_privs`; die Umleitung der Firewall überspringt nur diesen Benutzer. Er parst, was der Agent sendet, bleibt aber in den Namespaces der Sandbox. Er braucht die nftables-NAT-Module auf dem Host (`nft_chain_nat`, `nft_redir`; auf den meisten Systemen geladen, sonst `sudo modprobe -a nft_chain_nat nft_redir`) und `openssl` im Image (enthalten) oder bei Bubblewrap auf dem Host.

### Paketwächter

Agenten installieren Pakete (`npm install`, `pip install`, `cargo add`, `go get`). Ein bösartiges Paket, ein Typosquat oder ein erfundener Name, den ein Angreifer registrierte ("Slopsquatting": Modelle erfinden Namen), führt seine Installationsskripte in der Sandbox aus: eingedämmt, aber mit Workspace und jedem erlaubten Host in Reichweite. Der Proxy beurteilt deshalb, was geladen wird von:

- **npm** (`registry.npmjs.org`, `registry.yarnpkg.com`, `registry.npmjs.com`): npm, pnpm, yarn, bun;
- **PyPI** (`pypi.org`, `files.pythonhosted.org`): pip, uv, poetry;
- **crates.io** (`index.crates.io`, `static.crates.io` und dessen CDN-Namen `fastly-static.crates.io`, `cloudfront-static.crates.io`, `crates.io`): cargo;
- **Gos Modul-Proxy** (`proxy.golang.org`) - und das Repository eines gelisteten Moduls, wenn Go es direkt holt;
- **RubyGems** (`rubygems.org`, `index.rubygems.org`, `bundler.rubygems.org`): gem, bundler;
- **NuGet** (`api.nuget.org`, `www.nuget.org`, `globalcdn.nuget.org`, `packages.nuget.org`): dotnet, nuget;
- **Maven-Repositories** (`repo1.maven.org`, `repo.maven.apache.org`, `plugins.gradle.org`, `plugins-artifacts.gradle.org`, Googles `dl.google.com/dl/android/maven2` und dessen Spiegel von Maven Central, `maven-central[-eu|-asia].storage-download.googleapis.com`): mvn, gradle;
- **Packagist** (`repo.packagist.org`) und Composers Archive bei GitHub (`api.github.com/repos/.../zipball`, `codeload.github.com`, `github.com/.../archive/...`);
- **verbreitete öffentliche Spiegel** davon (npmmirror, die Spiegel von TUNA, Aliyun, Tencent, Huawei und USTC, goproxy.io/.cn, test.pypi.org ...) und die **Registrys, die Sie nennen** (`--package-registry`, unten).

Die URL-Formen sind die, die die echten Clients anfragen: von jedem Client hinter dem Proxy aufgezeichnet und als Test-Fixtures aufbewahrt (`tests/fixtures/package_clients`, `scripts/record_package_clients.py`).

Er erkennt Paket und Version an der Anfrage und prüft sie, bevor etwas geholt wird:

| Prüfung | Was | Was geschieht |
|---|---|---|
| Bekannt bösartig | die Version steht in OSVs Advisories zu bösartigen Paketen (`MAL-...` und Advisories, die als eingebetteter Schadcode markiert sind) oder, für npm und PyPI, in Datadogs malicious-software-packages-dataset - in der **Offline-Kopie auf diesem Rechner** | abgelehnt, mit dem Advisory, oder mit "Datadog's malicious-software-packages-dataset", wo das Urteil von dort kommt. Sie dürfen diesen einen Download in seiner Frage erlauben: einmal, nie für den Lauf oder immer, nie per `--ask allow` oder Liste |
| Mindestalter der Version | die Version ist jünger als 14 Tage (die eigene Regel des Projekts für gepinnte Releases) | gefragt, mit dem Alter ("released 2 days ago") |
| Neuer oder unbekannter Name | die Registry kennt den Namen nicht (404), oder die erste Veröffentlichung des Pakets ist jünger als 30 Tage | als möglicherweise halluzinierter oder geslopsquatteter Name festgehalten ([Schutzwarnungen](approvals.md#warnungen-der-schutzmaßnahmen), Art `package`); sein Download wird in den Modi `high` und `paranoid` gefragt |

**Über die Pakete einer Registry wird nichts nachgeschlagen.** Bösartige Pakete werden nur in der lokalen Kopie gesucht. Veröffentlichungsdaten werden aus den eigenen Antworten der Registry auf die Anfragen des Agenten gelesen, während sie vorbeigehen (npms Paketdokument, PyPIs JSON-Index, der crates.io-Index, Gos `.info`). Keine Anfrage verlässt den Rechner, die der Agent nicht stellte; kein Paketname geht irgendwohin, wohin er nicht ging. Damit diese Antworten Daten tragen, wird die Anfrage eines npm-Clients nach dem kurzen Paketdokument als Anfrage nach dem vollen weitergereicht (dieselbe Anfrage, ein anderer `Accept`-Header).

**Die eine Frage, die der Wächter selbst stellt,** ist, welches Composer-Paket ein Archiv von GitHub ist, das keine Antwort von Packagist nannte - `composer install` aus einer Lock-Datei fragt Packagist nichts. Er fragt GitHub, woher das Archiv kommt: `GET api.github.com/repos/OWNER/REPO/contents/composer.json?ref=REF`, und nennt dabei nur, was die Anfrage des Agenten selbst nennt (bei `api.github.com` an dieselbe Adresse, mit der `Authorization` der Anfrage; bei `codeload.github.com` nur, wo der Lauf `api.github.com` erreichen darf). Nach jedem solchen Archiv wird einmal gefragt, nur solange die Kopie Packagist-Pakete listet, und es steht als `package-lookup` im Protokoll.

```sh
sandbox-ai packages                         # the copy: its age, entries, who signed it
sandbox-ai packages update [--source URL] [--if-missing|--if-due] [--json]   # build or refresh the copy now
sandbox-ai packages sync                    # fetch the signed copy and check it
sandbox-ai packages check npm:left-pad@1.3.0 pypi:requests    # on the list? looked up here, nothing is sent
sandbox-ai packages allow npm:left-pad@1.3.2                  # this project: not asked about again
sandbox-ai packages allow pypi:idna@3.22 --everywhere         # this exact version in every project
sandbox-ai packages list [--all] | forget SPEC
sandbox-ai claude --allow-package pypi:requests@2.32.0        # this start only
sandbox-ai claude --no-package-guard                          # this start without the guard
```

Ein Paket heißt `ECOSYSTEM:NAME` oder `ECOSYSTEM:NAME@VERSION`, das Ökosystem eines von `npm`, `pypi`, `crates`, `go`, `rubygems`, `nuget`, `maven`, `packagist`: `npm:@scope/name@1.2.3`, `crates:serde`, `go:github.com/x/y@v1.2.3`, `rubygems:rake@13.0.6`, `nuget:Newtonsoft.Json@13.0.3`, `maven:org.apache.commons:commons-lang3@3.14.0`, `packagist:monolog/monolog@3.5.0`.

**Spiegel und eigene Registrys**

```sh
sandbox-ai claude --package-registry nexus.example.org/repository/npm-all=npm   # HOST[/PREFIX]=ECOSYSTEM, repeatable
sandbox-ai defaults set package_registries '{"pkgs.example.org/pypi": "pypi"}'  # for every start
```

- Der Wächter liest diesen Host dann (unterhalb des Präfixes, wo er mehr als Pakete ausliefert) als Registry dieses Ökosystems. Die App (Startoptionen) und die Weboberfläche (Standards) haben das Feld.
- Die Option öffnet keinen Host (das tut `--allow-host`), und das TLS des Hosts muss geöffnet werden (nicht `--no-inspect`).
- **Eine Registry, deren TLS ungeöffnet durchgeht, sieht der Wächter nicht.** Das entscheiden Sie, also wird es getan und gesagt: vom Start (`--no-inspect`), von `sandbox-ai net allow RUN --no-inspect HOST` während des Laufs mit denselben Worten, und einmal je Lauf und Host im Protokoll (`sandbox-ai safeguards`, `not-seen`; im Eintrag der Verbindung: `"package": {"unseen": true}`).
- Eine Registry, die der Wächter kennt, bleibt, was sie ist: `registry.npmjs.org=pypi` wird abgelehnt.
- Ein Download von einem Host, den der Wächter nicht als Registry kennt, wird nicht beurteilt: Nennen Sie ihn.
- Eine eigene Registry mit eigenen Download-Adressen (nicht den üblichen des Ökosystems): Der Wächter beurteilt auch die Adressen, die ihre Paketlisten nennen (npms `dist.tarball`). Ein Download dort, den er keinem Paket zuordnen kann, wird **nicht beurteilt** - gesagt beim Start und einmal pro Lauf im Protokoll (`sandbox-ai safeguards`, `not-judged`; im Eintrag des Downloads: `"unjudged": true`).

**Was beurteilt wird und was nicht**

| Ökosystem | Beurteilt | Nicht beurteilt |
|---|---|---|
| npm, PyPI, crates.io | Name und Version jedes Downloads; ein begrenzter Bereich eines Advisorys markiert die Versionen darin, nicht jede Version | Pakete von einer Git-URL oder einem anderen Host |
| Go | Module vom Modul-Proxy, ein gelistetes Modul in jeder Groß-/Kleinschreibung seines Pfads; das Repository eines **gelisteten** Moduls (`.../info/refs?service=git-upload-pack`, `?go-get=1` - auch bei einem Pfad aus einem Teil, `HOST/NAME` - und sein Archiv bei GitHub), wenn der Proxy 404/410 antwortet oder `GOPROXY=direct` gilt: nach dem Namen, jede Version | die Versionen eines direkten Abrufs (Git nennt keine); Repositories über SSH; Hosts, deren TLS nicht geöffnet wird |
| RubyGems | `.gem`-Downloads nach Name und Version | Gems aus einer Git-Quelle |
| NuGet | `.nupkg` aus dem Flat Container, der v2-API (`api/v2/package/NAME[/VERSION]`, ohne Rücksicht auf Groß-/Kleinschreibung; ohne Version lehnt jede Meldung zum Namen ab) und `/packages/NAME.VERSION.nupkg` | - |
| Maven | jede Datei eines Versionsordners (`.jar`, `.aar`, eine `.exe` oder `.so` eines Classifiers ...) nach `GROUP:ARTIFACT` und Version; `.pom`/`.module` sind Metadaten, Prüfsummen und Signaturen keins von beidem | Repositories, die Sie nicht nannten (JitPack, das Nexus einer Firma: `--package-registry`) |
| Packagist | GitHub-Archive, als die Version, die Packagists Antwort für diesen Commit nannte (auch ein abgekürzter Commit). Ohne diese Antwort - die Installation aus einer Lock-Datei, ein Tag, ein Branch -: nach dem Namen, jede Version abgelehnt (eine Referenz `refs/tags/VERSION` nennt ihre Version) - der Name des Repositorys selbst, das Paket, das Packagists Antworten für das Repository nannten, sonst das Paket, das die `composer.json` des Repositorys an dieser Referenz nennt, wonach der Wächter GitHub fragt. Wo GitHub nicht antwortet (kein Weg, ein Rate-Limit, ein Timeout), ist das Archiv **nicht beurteilt**: Es wird gefragt (`not-judged`; eine Antwort für den Lauf gilt für dessen weitere) und festgehalten. Ein Tag, der sich als eine Version liest, die Packagists Antwort nannte, ist diese Version, beurteilt wie das Archiv nach seinem Commit (auch ihr Alter); solange ein Archiv im Lauf abgelehnt ist, wird jede andere Referenz seines Repositorys, die keine solche Version nennt (ein Branch, ein anderer Tag), mit abgelehnt. Git zuerst (`--prefer-source`): Ein Repository, das Packagists Antworten des Laufs für ein Paket mit einem Release nannten, das jünger als das Mindestalter ist, wird als dieses Release beurteilt - Git nennt keine Version -, und ein Ja gilt für den Klon. Git über HTTPS (Composers Ausweg nach einem abgelehnten Archiv, `--prefer-source`): Das Repository eines gelisteten Pakets - wie Packagists Antworten dieses Laufs es nannten - wird abgelehnt, ebenso das Repository eines in diesem Lauf abgelehnten oder verweigerten Archivs (auch eines jungen Pakets), mit demselben Grund und einem Eintrag | Archive anderer Hosts (GitLab, Bitbucket); ein Archiv, dessen `composer.json` an dieser Referenz ein anderes Paket nennt als das gelistete (ein Fork unter anderem Namen); einzelne Dateien (`raw.githubusercontent.com`); ein Klon eines nicht gelisteten Pakets ohne junges Release in Packagists Antworten des Laufs, dessen Archiv nicht abgelehnt wurde; ein Klon, bevor eine Antwort von Packagist durchging (ein einfaches `git clone`); ein Archiv nach einem Branch oder einem Tag, den keine Antwort nannte, eines jungen Releases, solange nichts davon abgelehnt wurde; Git über SSH; Hosts, deren TLS nicht geöffnet wird |

- **Wie viele gelistet sind**, unterscheidet sich stark: npm etwa 233.000 Einträge, PyPI 13.600, RubyGems 4.400, NuGet 270, crates.io 34, Go 27, Maven 2, Packagist 2 (ein Paket) (2026-12-25). Wenige Einträge heißen wenige bekannte Fälle bei OSV, nicht ein sicheres Ökosystem.
- **Datadogs Datensatz** (Apache-2.0, `github.com/DataDog/malicious-software-packages-dataset`) ist in die npm- und PyPI-Listen der veröffentlichten Kopie gemischt: Ein als Schadsoftware gebautes Paket steht ganz darin, eine kompromittierte Version eines echten Pakets nur als diese Version; was OSV schon listet, steht nicht doppelt. Eine auf diesem Rechner gebaute Kopie (`--osv`) enthält nur OSVs Einträge.

**Die Kopie** liegt in `~/.local/share/sandbox-ai/osv-malicious`: `osv-malicious.json` (wann sie erstellt wurde, der SHA-256 jeder Liste), seine Signatur und eine sortierte Liste je Ökosystem, an Ort und Stelle durchsucht (keine Ladezeit, kein eigener Speicher).

- `sandbox-ai packages sync` holt sie aus der Release-Quelle (`update_source`, wie `sandbox-ai update`; `--source URL` oder `--from DIR` für einen anderen Ort; eine private Quelle (ein Gitea, das seine Releases nur einem Login zeigt) wird mit `SANDBOX_AI_TOKEN` gelesen: jede Anfrage geht zuerst ohne es, und nur ein 404 des eigenen Hosts der Quelle wird einmal damit wiederholt, an diesen Host und an keinen anderen). Es vertraut nichts blind: Die Signatur muss die eines Release-Schlüssels sein (in einem eigenen Namensraum, die Signatur eines Releases ist also keine einer Kopie), jede Liste muss zur Prüfsumme in der signierten Datei passen und sortiert sein, und eine Kopie, die älter ist als die vorhandene, wird abgelehnt.
- `sandbox-ai packages update` baut oder erneuert die Kopie jetzt: die signierte Kopie, wenn die Release-Quelle eine neuere veröffentlicht, sonst aus OSVs Dumps gebaut. `packages sync` holt die signierte Kopie und prüft sie.
- **Eigene Kopie**, die kein Release-Schlüssel signierte (ein Mirror in Ihrem Netz, mit `packages build` erstellt), wird nur genommen, wenn Sie den SHA-256 ihrer `osv-malicious.json` selbst nennen (`--sha256 HEX`), und als "not signed" gezeigt. Unter `require_signed_updates` eines Administrators wird nur die signierte Kopie genommen: `--sha256` und `--osv` werden abgelehnt.
- `sandbox-ai packages sync --osv` baut die Kopie auf diesem Rechner aus OSVs eigenen Dumps (`osv-vulnerabilities.storage.googleapis.com/ECOSYSTEM/all.zip`, je ein ganzes Ökosystem: kein Paket von Ihnen wird genannt; `--osv --from DIR` liest Dumps, die Sie geholt haben). Niemand signiert sie: `sandbox-ai packages`, `sandbox-ai doctor` und die App sagen "not signed".
- **Ohne Kopie oder ohne die Liste eines Ökosystems werden Downloads nicht nachgeschlagen - und das wird gesagt:** Ein Start, der eine Registry öffnet, holt die signierte Kopie sofort (mit `packages_sync` off fragt er einmal), sagt, was er nicht bekam, und der erste solche Download eines Laufs ist ein Eintrag der Schutzmaßnahmen (`no-list`); der Eintrag jedes Downloads trägt `"malicious_checked": false`. `sandbox-ai packages check` antwortet `NOT CHECKED` und endet mit 2; im Terminal bietet es an, die Kopie zu bauen, und prüft dann erneut (`--fix`: ohne Frage), wie `packages status`. Eine Release-Quelle, die keine Kopie veröffentlicht: `packages sync` bietet den Bau aus den Dumps von OSV an.
- **Die Kopie wird bei jedem Lesen geprüft:** `sandbox-ai packages`, `check`, ein Start und der Proxy vergleichen jede Liste mit der Prüfsumme in der signierten Datei. Eine nach dem Sync veränderte Liste ist "damaged": gesagt, nicht durchsucht, und vom nächsten Start oder Update neu geholt. Der Proxy kann die Signatur in der Sandbox nicht prüfen: Der Start reicht ihm das Manifest, das er las, und was er fand (`proxy.json` `packages.copy`); so sagt auch der Wächter eine Kopie, die samt Manifest verändert wurde oder deren Manifest nicht lesbar ist (`"unchecked": "damaged"`).
- Eine signierte Kopie, die älter als 30 Tage ist, nimmt ein Sync nicht (`--old` nimmt sie), ebenso keine im Format 1 über eine gute Kopie im Format 2 (`--old`: sie hat vier Listen weniger und keine Bereiche) und keine, die mehr als einen Tag vor der Uhr dieses Rechners datiert ist, und keine, die älter ist als die neueste Kopie, die dieser Rechner genommen hat (neben der Kopie vermerkt: auch nachdem jene beschädigt oder gelöscht wurde; `--old` nimmt sie); eine hier gebaute Kopie ersetzt nie eine signierte, die jünger als 14 Tage ist, und keine mit weit mehr Einträgen (`--shrink` entscheidet anders).
- **Zwei Formate werden nebeneinander veröffentlicht.** `osv-malicious-2.json` (Format 2: Versionsbereiche, acht Ökosysteme, Datadogs Einträge) nimmt diese Version. `osv-malicious.json` (Format 1: npm, PyPI, crates.io, Go; OSVs `MAL-`-Advisories; ein Bereich als "jede Version") bleibt für sandbox-ai bis 0.2.86, das ein unbekanntes Format ablehnt. Ein neuerer Client fragt zuerst nach Format 2 und fällt auf Format 1 zurück.
- `sandbox-ai doctor` zeigt das Alter der Kopie und warnt, wenn sie älter als 14 Tage ist.
- Maintainer: `sandbox-ai packages build --from DUMPS --out DIR --sign KEY`. Jedes sandbox-ai-Release veröffentlicht die signierte Kopie als Release `osv-malicious` (`scripts/publish_osv.py`).

**Von selbst gebaut und erneuert**

- **Bei der Installation:** Eine Benutzer-Installation baut die Kopie, wenn es keine gibt (`packages update --if-missing`, als Benutzer). Eine System-Installation überlässt das jedem Benutzer. Übersprungen mit `--no-packages`, `SANDBOX_AI_NO_PACKAGES=1` oder `packages_sync` aus.
- **Täglich:** Der Update-Timer (ein systemd-Benutzer-Timer oder ein LaunchAgent, alle 15 Minuten) erneuert sie höchstens einmal am Tag, gleich welcher Update-Modus. Im Update-Modus `off` bleibt der Timer dafür und fragt das Netz nach nichts anderem.
- **Einstellung `packages_sync`** in `defaults.json`: `daily` (Standard) oder `off` (`sandbox-ai defaults set packages_sync off`).
- **Bei einem Fehler** (offline, ein schlechter Dump, eine volle Platte): Die alte Kopie bleibt, und der Versuch wird festgehalten (letzter Versuch, letzter Erfolg, letzter Fehler; gezeigt von `sandbox-ai packages` und doctor). Neuer Versuch nach 1 Stunde; nach einem Erfolg wird 24 Stunden gewartet.
- **Ressourcen:** Die Dumps werden einzeln gelesen und jeder nach Gebrauch gelöscht. Etwa 2 GiB müssen frei sein. Es läuft ein Bau zugleich (eine Sperre).
- **Ersetzung:** Die neue Kopie ersetzt die alte in einem Schritt. Eine laufende Sandbox behält die Listen, die sie gemappt hat; der nächste Start sieht die neue Kopie.
- `SANDBOX_AI_OSV_DUMPS` nennt Ihren eigenen Mirror der Dumps.
- Ein Start ohne Kopie holt die signierte selbst; wo er es nicht kann (offline), sagt er es und wann der nächste Versuch ist.

**Die Fragen** kommen wie alle anderen ([Freigaben](approvals.md#rückfragen-und-browser-anfragen)): die Seite Freigaben der App, die Weboberfläche und `sandbox-ai approvals list` zeigen Paket, Version, Alter, Advisory und den Befehl, der es für das Projekt erlaubt.

- Eine junge Version oder ein neuer Name kann einmal oder für den Lauf erlaubt werden; "für den Lauf" deckt diese Version (jede ihrer Dateien von dieser Paketquelle), nicht nur die eine URL. "Immer" setzt genau diese Version auf die Allow-Liste aller Projekte (`sandbox-ai packages allow SPEC@VERSION --everywhere`; je Projekt: `sandbox-ai packages allow SPEC`; beides in `~/.config/sandbox-ai/packages.json`, außerhalb jedes Workspace): Eine einmal geprüfte Version wird in einem anderen Projekt nicht mehr gefragt. Ein Eintrag der Allow-Liste deckt nie eine Version auf der Liste bösartiger Pakete.

**Eine Entscheidung für viele Fragen.** `--decide CATEGORY=VALUE` entscheidet eine ganze Art von Fragen für den Lauf, sodass hundert Pakete oder eine Reihe von Pushes nicht einzeln beantwortet werden müssen.

| Kategorie | Art der Frage |
|---|---|
| `young-packages` | eine Version, jünger als das Mindestalter |
| `new-packages` | ein Name, dessen erste Veröffentlichung neu ist, wo neue Namen gefragt werden |
| `pushes` | ein Git-Push oder Publish-Schreibzugriff, zu dem die [Datenschutzprüfung](observe.md#datenschutzprüfung-vor-dem-veröffentlichen) Warnungen hat |

Werte: `ask` (Standard: Sie werden gefragt), `allow` (passiert ohne Frage), `deny` (ohne Frage abgelehnt).

- Jeder Durchlass und jede Ablehnung wird festgehalten: Das Verbindungs-Log sagt `"approval": {"decide": "young-packages", ...}`, die Ablehnung nennt die Einstellung, und das Ende des Laufs listet sie ("proxy: 100 young-packages passed without a question (--decide young-packages=allow): ...").
- `pushes=allow` nimmt nur die Frage weg: Die blockierenden Funde der Datenschutzprüfung, der Geheimniswächter, die Git-Logins und die Push-Ziel-Regeln gelten wie bisher.

```sh
sandbox-ai claude --decide young-packages=allow --decide pushes=deny      # repeatable; -dk is the short form
sandbox-ai defaults set decide '{"young-packages": "allow"}'              # the base of every start
sandbox-ai approvals allow ID --all-of-kind                               # this answer for every question of its kind
sandbox-ai approvals kinds RUN [young-packages=ask ...]                   # a running sandbox's decisions: look, change
sandbox-ai claude --decide pushes@github.com=allow                        # pushes to github.com never asked (below)
sandbox-ai approvals kinds RUN pushes@github.com=allow --keep             # the same, now, and kept in the project file
sandbox-ai approvals allow ID --all-of-kind --host --keep                 # what the push question's third answer does
sandbox-ai approvals allow ID --scope run --name --every-address        # ein CDN-Name an jeder Adresse (jede zeigt sein Zertifikat)
sandbox-ai approvals allow ID --scope run --address                     # jeder Port der Adresse der Frage (Port-Scans)
```

**Pushes zu einem Host, nie gefragt.** `--decide pushes@HOST=allow|deny|ask` beschränkt die Entscheidung auf einen Host: ein Push, dessen Repository auf HOST oder darunter liegt, und ein Publish-Schreibzugriff dorthin (`pushes@github.com` deckt `api.github.com` und `uploads.github.com`, nicht `evilgithub.com`).

- HOST ist ein DNS-Name in Kleinbuchstaben ohne Schema, Port oder Pfad (eine IPv4-Adresse deckt nur sich). Er gewinnt gegen das einfache `pushes` für seinen Host, der längste deckende Name zuerst: `--decide pushes=ask --decide pushes@github.com=allow` fragt bei jedem Push außer denen zu GitHub; `pushes=allow` mit `pushes@gitlab.com=ask` fragt nur bei GitLab.
- Unberührt: die blockierenden Funde der Datenschutzprüfung, der Geheimniswächter, die Git-Logins, die Netz-Allow-Liste, die Taint-Regeln. Nur die Frage zu Warnungen entfällt.
- Gilt überall, wo `--decide` gilt: Kommandozeile, Projektdatei, Preset, das `decide` Ihrer Standardwerte (`{"pushes@github.com": "allow"}`: jedes Projekt) und im Lauf `sandbox-ai approvals kinds RUN pushes@github.com=allow` (das auch die offenen Fragen zu diesem Host beantwortet).
- **`--keep` macht es dauerhaft für diese Sandbox:** Die Entscheidung wird auch als `--decide pushes@github.com=allow` in die Projektdatei des Laufs geschrieben (wie geschrieben vertraut, in einer Zeile gesagt). Zuerst abgelehnt, ohne etwas zu ändern, wo die Richtlinie des Administrators weniger als "immer" genehmigt oder die Datei nicht die ist, der Sie vertraut haben. Jeder spätere Start des Projekts fragt dann nie zu diesen Pushes.
- Eine Push-Frage (und die eines Publish-Schreibzugriffs) bietet es als eine weitere Antwort an, **Pushes zu HOST ohne Rückfrage erlauben (dieses Projekt)**, neben Alle dieser Art in diesem Lauf erlauben: `sandbox-ai approvals allow ID --all-of-kind --host --keep` (das Menü Alle dieser Art der App, der Rechtsklick und die Benachrichtigung; die Frage der Weboberfläche).
- Zurücknehmen für den Lauf mit `approvals kinds RUN pushes@HOST=ask`, dauerhaft, indem Sie die Option aus `.sandbox-ai.json` nehmen.

**Wo man es einstellt**

- Eine Projektdatei oder ein Preset: eine ihrer `options` (`"--decide", "young-packages=allow"`; ein `allow` ist eine Abschwächung, die die Vertrauensfrage kennzeichnet).
- Die App: eine Auswahl je Art (Fragen / Erlauben / Ablehnen) auf der Seite Start und im Teil Freigaben und Regeln des Boards. Jede Frage einer Art hat Alle dieser Art in diesem Lauf erlauben und Alle dieser Art in diesem Lauf ablehnen (Schaltflächenmenü, Rechtsklick, Benachrichtigung; auch die Weboberfläche): Es beantwortet die Frage, die anderen offenen ihrer Art und den Rest des Laufs auf einmal; der Proxy liest die Änderung ohne Neustart.
- `sandbox-ai net show` und Jetzt erlaubt der Seite Freigaben listen die Entscheidungen des Laufs.

**Nichts schwächt den Rest:** Ein bekannt bösartiges Paket (`MAL-...`) ist nie erfasst, seine eigene Frage bleibt; das `deny` eines Regelwerks oder des Modus und eine Richtlinie des Administrators, die nur einmal genehmigt (`max_approval_scope`), bleiben strenger (der Start sagt, was gewinnt). In den Modi `high` und `paranoid` wird ein `allow` nicht abgelehnt (Sie entscheiden), aber der Start warnt in einer eigenen Zeile (das Board zeigt es als Fund).

**Die Entscheidungen** sind ein eigener Regelwerks-Abschnitt, damit Ihre Regeln, die des Projekts, die Richtlinie des Administrators und der Sicherheitsmodus sie verschärfen können (das Strengste gewinnt, keines kann ein anderes lockern):

```json
{"version": 1, "packages": {"malicious": "deny", "min_age": "ask", "min_age_days": 14, "new_names": "report"}}
```

| Schlüssel | Werte |
|---|---|
| `malicious` | `deny` (abgelehnt, außer Sie erlauben diesen einen Download) oder `block` (abgelehnt, nie gefragt) |
| `min_age`, `new_names` | `report` (nur festgehalten), `ask` oder `deny` |
| `min_age_days` | 0 bis 3650, der längste aller Regelwerke. Basis 14, oder `package_min_age_days` Ihrer `defaults.json` (`sandbox-ai defaults set package_min_age_days 7`; `0`: keine Altersprüfung). Der Abschnitt eines Audit-Regelwerks wird als das festgehalten, was er entschiede |

- Die Modi `high` und `paranoid` setzen `new_names` auf `ask`, halten das Mindestalter bei mindestens 14 Tagen und lehnen `--no-package-guard` ab.
- Der Modus `lax`, der nichts fragt, hält eine junge Version fest, statt sie anzuhalten (eine bekannt bösartige wird auch dort abgelehnt). Mit `--ask off` in einem anderen Modus wird abgelehnt, was gefragt würde, wie bei jeder Regel, die fragt.
- Der Eintrag jedes Downloads im Verbindungs-Log trägt `package`: `{"ecosystem", "name", "version", "age_days", "malicious"}`. `sandbox-ai safeguards --kind package` listet, was angehalten wurde; `sandbox-ai report` zählt es.

**Grenzen**

- Beurteilt werden nur Registry-Downloads: Eine Git-Abhängigkeit, eine Tarball-URL, ein mitgeliefertes Paket oder ein Registry-Mirror, den der Proxy nicht kennt (`--allow-host` eines Mirrors), nicht. Ein Host unter `--no-inspect` wird nicht gesehen (der Start sagt es).
- Ein Download, dessen Metadaten der Proxy in diesem Lauf nicht sah (eine Installation aus zwischengespeicherter Lock-Datei, ein älteres pip, das PyPIs HTML-Index fragt, crates.io-Index-Einträge ohne Veröffentlichungszeit, `go` ohne seine `.info`-Anfrage), wird allein von der Liste bösartiger Pakete beurteilt: Sein Eintrag sagt `"age_days": null`. Dasselbe gilt für ein Programm, das eine Paketdatei holt, ohne ihre Metadaten zu fragen.
- Go-Clients proben jedes Präfix eines Import-Pfads, ein 404 vom Modul-Proxy wird also nicht als unbekannter Name festgehalten.
- Ein Advisory mit einem Versionsbereich ohne Auflistung der Versionen zählt für jede Version des Pakets.
- Die Kopie ist so aktuell wie ihr letzter Abgleich; die Altersprüfung deckt einen Teil der Lücke bei neuer Malware.
- Einstellungen und Listen des Wächters sind die des Starts: `sandbox-ai rules reload`, `sandbox-ai packages allow` und ein Abgleich im Lauf gelten ab dem nächsten Start (die Antwort "für diesen Lauf" einer Frage gilt sofort).

### Lieferketten-Prüfung

Der [Paketwächter](#paketwächter) hält, was ein Agent herunterlädt. `sandbox-ai supply-chain check` schaut auf das, wovon ein Projekt schon abhängt: Es liest die Abhängigkeitsdateien eines Ordners und meldet, was falsch aussieht (eine bekannt bösartige Version in einer Lock-Datei, eine Abhängigkeit, die nicht aus der Registry kommt, ungepinnte Requirements, GitHub-Actions-Workflows, die ungeprüften Code ausführen). Es liest die Dateien nur, führt sie nie aus und läuft auf dem Host.

```bash
sandbox-ai supply-chain check                        # this folder, offline
sandbox-ai supply-chain check ~/src/app --json       # one JSON document
sandbox-ai supply-chain check . --fail-on warn       # for CI: exit 1 for a warning too
sandbox-ai supply-chain check . --online             # also ask osv.dev and the registries (says what it sends first)
```

**Was es liest** (ohne `node_modules`, `.git`, virtuelle Umgebungen oder symbolische Links zu betreten):

| Ökosystem | Dateien |
|---|---|
| npm | `package-lock.json` v1 bis v3, `npm-shrinkwrap.json`, `pnpm-lock.yaml`, `yarn.lock` v1 und Berry, `package.json` |
| PyPI | `requirements*.txt` (mit `-r`-Dateien im Ordner), `poetry.lock`, `uv.lock`, `Pipfile.lock`, `pyproject.toml` (die TOML-Dateien brauchen Python 3.11+ und werden davor mit Hinweis übersprungen) |
| Andere | `Cargo.lock`, `go.mod`, `go.sum`, `.github/workflows` |

Jeder Fund hat eine ID, einen Schweregrad, eine Art, Paket und Version, Datei und Zeile, warum es zählt und die Abhilfe:

| Schweregrad | Arten |
|---|---|
| `block` | `malicious`: die Version steht auf OSVs Liste bekannt bösartiger Pakete (die Offline-Kopie des Paketwächters; mit `--online` auch ein Advisory `MAL-...`, das OSV seither ergänzt hat, oder eine `CRITICAL`-Schwachstelle, `vulnerable`); `ci-pr-target-checkout`: ein `pull_request_target`-Workflow, der den eigenen Code des Pull Requests auscheckt |
| `warn` | `url-source`: eine Abhängigkeit von einer Git-URL, einer Tarball-URL oder einem Pfad außerhalb des Ordners; `unpinned`: ein Requirement ohne `==` oder eine Manifest-Abhängigkeit, die keine Lock-Datei pinnt; `ci-unpinned`: eine Action, die nicht auf einen vollen Commit-SHA gepinnt ist (lokale `./`-Actions und Image-Digests sind in Ordnung); `ci-pipe-to-shell`: `curl ... \| sh`; mit `--online`: `young` (veröffentlicht vor weniger als dem Mindestalter des Paketwächters, 14 Tage, außer `package_min_age_days` sagt anderes), `new` (die Registry kennt den Namen nicht), `vulnerable` |
| `note` | `install-script`: npm-Pakete, die bei der Installation ein Skript ausführen; `no-integrity`: Lock-Einträge ohne Prüfsumme; `no-lockfile`: ein Manifest mit Abhängigkeiten ohne Lock-Datei; `offline-copy`: die Kopie der bekannt bösartigen Pakete fehlt oder ist alt (`sandbox-ai packages update`); `ci-write-all`: `permissions: write-all` |

**Offline, außer Sie sagen `--online`:** Bösartige Pakete werden in der lokalen Kopie des Paketwächters nachgeschlagen.

- Mit `--online` gehen Namen und Versionen der Registry-Pakete an osv.dev (bekannte Schwachstellen) und an ihre Registries (npm, PyPI, crates.io, den Go-Modul-Proxy: Veröffentlichungsdaten). Der Befehl sagt es, bevor er etwas sendet. Eine gescheiterte Anfrage ist ein Hinweis, kein Fehler.
- **Nie gesendet:** ein Paket aus einer privaten Registry oder einem privaten Index, eine Git-URL oder ein Pfad. Das umfasst die eigenen Quellen der Lock-Dateien, ein `--index-url` oder `--find-links` einer Requirements-Datei (für jedes PyPI-Paket des Projekts), eine Registry in `.npmrc` oder `.yarnrc.yml`, einen `[[tool.poetry.source]]`- oder `[tool.uv]`-Index und die Namen von `[tool.uv.sources]`. Ein Name oder eine Version, die keine Registry nutzt, wird ebenfalls nicht gesendet.
- **Nicht gesehen:** eine Registry, die nur die Umgebung oder Ihre globale pip- oder npm-Konfiguration nennt, und ein privates Go-Modul auf einem öffentlichen Host (GOPRIVATE).
- **Begrenzt:** Dateigrößen (und alle zusammen), Datei- und Paketzahlen, Ordnereinträge, Hinweise, aufgelistete Funde, gestellte Anfragen, die Zeit, die eine Antwort brauchen darf.
- **Das Projekt ist nicht vertrauenswürdige Eingabe:** Links werden nie verfolgt, `-r`-Dateien außerhalb des Ordners nicht gelesen, eine nicht lesbare Datei (oder ein Leser, der an ihr scheitert) ist ein Hinweis, und was Dateien sagen, wird von Steuerzeichen und URL-Zugangsdaten bereinigt, bevor es ausgegeben oder in `--json` gesetzt wird.

**Ausgabe und Exit-Status**

- Text: Funde nach Schweregrad gruppiert, am Ende eine Zusammenfassungszeile.
- `--json` gibt `{"version": 1, "directory", "checked", "online", "files", "packages": {"npm": N, ...}, "findings": [{"id", "severity", "kind", "ecosystem", "package", "version", "file", "line", "why", "fix"}], "summary": {"block", "warn", "note"}, "notes": [...]}` aus.
- Exit 1, wenn ein Fund auf oder über `--fail-on` (`block` Standard, `warn` oder `never`) existiert, sonst 0, 2 bei einem Aufruffehler oder einem nicht lesbaren Ordner.
- Das eingebaute Kit `supply-chain` (aus, außer genannt: `--kit supply-chain`) gibt einem Agenten die Methode, dasselbe in der Sandbox zu prüfen. Der Agent kann diesen Befehl nicht ausführen; Sie tun es, auf dem Host.

### DNS-Sperrlisten

Andere führen Listen von Namen, die eine Sandbox nicht abfragen sollte: Werbung und Tracker, Malware- und Phishing-Hosts, die Telemetrie eines Betriebssystems, DNS-over-HTTPS- und VPN-Dienste, die einen DNS-Stub umgehen, Cryptominer. Sie **haken** nur die Listen **an**, die Sie wollen; jeder Start lehnt dann einen Namen auf einer von ihnen ab (den Namen oder jeden darunter) und **zeigt**, wenn eine Sandbox ihn abfragte.

- Die Listen beurteilen **Namen**. Nicht erfasst: ein CNAME, der einen gelisteten Namen hinter einem ungelisteten versteckt, und eine rohe TCP-Verbindung zu einer Adresse, die eine Allow-Liste öffnet (und ein vom Agenten gesteuerter Tor Browser überspringt sie ganz).

```sh
sandbox-ai dns-lists catalog                 # the lists, by category, with what is ticked
sandbox-ai dns-lists enable --recommended    # HaGeZi Pro and HaGeZi Threat Intelligence Feeds (Medium)
sandbox-ai dns-lists enable oisd-big stevenblack-unified
sandbox-ai dns-lists sync                    # download the ticked lists here (on this machine, never in a sandbox)
sandbox-ai dns-lists status                  # what is ticked, how old each copy is, how many names
sandbox-ai dns-lists check ads.example.com   # which ticked list has it? looked up here, nothing is sent
sandbox-ai dns-lists allow cdn.example.com   # your exception for this project (--everywhere: every project)
sandbox-ai dns-lists hits claude-1           # the names that run asked for and a list refused, with counts
sandbox-ai claude --dns-lists hagezi-pro     # this start enforces these lists instead of the ticked ones
sandbox-ai claude --no-dns-lists             # this start without any
```

**Der Katalog** (`sandbox/dns_lists.json`, 85 Listen) nennt je Liste Kategorie, Projekt und Startseite, Download-Adresse, Format (Hosts-Datei, einfache Domains, Adblock `||name^`: alle drei werden gelesen), Lizenz und eine kurze Risikonotiz ("can break Apple push messages, sync and diagnostics", "also blocks legitimate crypto services").

| Kategorie | Beispiele |
|---|---|
| Alles-in-einem | HaGeZi Light bis Ultimate, OISD Small und Big, StevenBlack, 1Hosts, AdGuard, hBlock |
| Sicherheit | HaGeZi Threat Intelligence Feeds, Fake-Shops, Phishing Army, URLhaus, Malware- und Phishing-Listen, Stalkerware |
| Werbung, Tracking, Datenschutz | |
| Telemetrie von Betriebssystem und Hersteller | Windows und Office, Apple, Samsung, Xiaomi, Huawei, OPPO/Realme, Vivo, Amazon, TikTok, LG webOS, Roku, Android, Smart-TVs |
| DNS-Umgehung | DoH, VPN, Tor- und Proxy-Dienste, dynamisches DNS und zwei Adresslisten |
| Cryptomining | |
| Inhalte | Erwachseneninhalte, Glücksspiel, soziale Netze, Streaming |

- HaGeZis Hauptvarianten (Light, Normal, Pro, Pro++, Ultimate und ihre Mini-Formen) und OISDs Small und Big schließen einander aus: Eine zweite anzuhaken ersetzt die erste und sagt es.
- **Eine Liste gehört sandbox-ai selbst: `sandbox-ai-telemetry`** (`sandbox/dns_telemetry.txt`). Die Telemetrie der Agenten ist aus, also werden die Annahme-Namen von Telemetrie, Absturzberichten und Analyse (`events.data.microsoft.com`, `dc.services.visualstudio.com`, `statsig.anthropic.com`, `ingest.sentry.io`, `google-analytics.com`, ...) ohne Frage abgelehnt. Sie ist standardmäßig angehakt, wird mit sandbox-ai ausgeliefert (nichts herunterzuladen oder zu synchronisieren; sie veraltet nie) und enthält keine API, keine Anmeldung, keine Paketquelle, keinen Code-Host und keinen Update-Host, den ein Agent braucht. Abhaken mit `sandbox-ai dns-lists disable sandbox-ai-telemetry`; ein Name kommt durch mit `sandbox-ai dns-lists allow NAME`.
- Die anderen Listen sind **nicht Teil von sandbox-ai**: Sie laden jede von ihrem Projekt (Lizenz im Katalog und in [THIRD-PARTY.md](../../../THIRD-PARTY.md)). Jede Adresse im Katalog wurde geholt, als der Katalog erstellt wurde.

`enable` und `status` bieten an, zu synchronisieren, was angehakt, aber nicht da, zu alt oder beschädigt ist (einmal im Terminal gefragt; `--fix` ohne Frage); `sync` ohne angehakte Liste bietet die empfohlenen an.

**Das Herunterladen** geschieht nur auf dem Host, durch `sandbox-ai dns-lists sync` (und `sandbox-ai update`, das es sagt, höchstens einmal am Tag), nie bei einem Start oder aus einer Sandbox.

- Ein Download hat ein Größenlimit und ein Timeout. Die Liste wird normalisiert (Kommentare übersprungen, Namen kleingeschrieben, Namen unterhalb eines anderen Namens derselben Liste weggelassen), sortiert, als `~/.local/share/sandbox-ai/dns-lists/ID.list` abgelegt, mit SHA-256, Abruftag und Namenszahl in `state.json`. Ein gescheiterter Download behält die alte Kopie.
- `status` und `sandbox-ai doctor` warnen vor einer Kopie, die älter als 14 Tage oder nicht auf diesem Rechner ist; ein Start sagt es.
- Der Proxy durchsucht die sortierte Datei an Ort und Stelle (gemappt, binäre Suche): Eine Million Namen kosten keinen eigenen Speicher.

**Was ein Start tut.** Die angehakten Listen (oder `--dns-lists ID,ID`; das `dns_lists` Ihrer Standardwerte; keine mit `--no-dns-lists`) werden für den Proxy und den DNS-Stub schreibgeschützt gemountet, vor dem Agenten verborgen.

- Ein Name auf einer Liste bekommt vom DNS-Stub keine Adresse (auch keine in `/etc/hosts` festgeschriebene, unter einem Wildcard oder weitergeleitete). Seine Verbindung wird am TLS-Servernamen oder am `Host`-Header abgelehnt, vor jeder Regel, Frage oder jedem Zertifikat, mit dem Grund `on the DNS blocklist NAME (CATEGORY)`. Eine Adressliste lehnt eine Verbindung zu einer solchen Adresse ab. Auch der DNS-Resolver eines Tor-Starts lehnt die Namen ab.
- Es gilt für den Agenten, seine MCP-Server und Dienste, die durch Proxy und DNS von sandbox-ai gehen. Ein MCP-Server mit Befehl (und ein Helfer) ist eine eigene Sandbox und bekommt die Einstellung des Starts (`--dns-lists`, `--no-dns-lists`, das `dns_lists` Ihrer Standardwerte: eine für den ganzen Start, die eigenen Optionen eines Servers weichen); seine Ablehnungen werden als Schutzwarnung `dns-list` mit dem Fragenden `MCP server NAME` festgehalten. Ein Katalog-Server (ein Container-Image) hat keinen eigenen DNS-Stub oder Proxy, wird nicht geprüft, und der Start sagt es.
- **Nur Ihre eigene Entscheidung lässt durch:** `dns-lists allow NAME` (für das Projekt oder `--everywhere`; deckt die Namen unterhalb von NAME) und ein Host, den Sie genau mit `--allow-host NAME` nennen. Eine Allow-Regel, ein Preset, ein Profil, ein Wildcard oder die Antwort auf eine Frage tut es nicht.
- In den Modi `high` und `paranoid` schlägt ein Start ohne angehakte Liste die empfohlenen vor: eine Zeile, nie eine Ablehnung.

**Was Sie sehen.** Jede Ablehnung wird je Lauf festgehalten mit Name, Liste und Kategorie, wer fragte (der Agent, ein MCP-Server mit Namen, ein Dienst) und wie oft, als [Schutzwarnung](approvals.md#warnungen-der-schutzmaßnahmen) `dns-list`.

- Die App zeigt sie live (eine Art in den Einstellungen stummschalten, eine Liste mit `sandbox-ai dns-lists mute ID`); die Weboberfläche und `sandbox-ai safeguards` listen sie; `sandbox-ai dns-lists hits [RUN]` summiert die Namen; die Sitzungsdetails der App haben einen Abschnitt "DNS-Sperrlisten" (Treffer je Liste, die meistabgefragten Namen); das Ende eines Laufs sagt, wie viele Namen abgelehnt wurden.
- `INTRO.md` und Skill des Agenten sagen ihm, eine solche Ablehnung sei Ihre Entscheidung, kein Fehler: Er fragt Sie und umgeht sie nicht.
- `sandbox-ai hosts run HOST -- dns-lists ...` tut dasselbe auf einem anderen Host; die App und die Weboberfläche haben eine Seite dafür.

### Geheimniswächter

Ein Geheimnis, das ein Start dem Agenten gibt, oder eines, das der Agent aus Ihrem Workspace liest (eine `.env`, eine Schlüsseldatei), kann unbemerkt in jeder Anfrage an einen vom Lauf erlaubten Host hinausgehen: ein Upload, ein Gist, ein Issue, eine Paste-Seite, ein Argument eines entfernten MCP-Tools. Die [Datenschutzprüfung](observe.md#datenschutzprüfung-vor-dem-veröffentlichen) schaut nur auf Git-Pushes, die [Canaries](security.md#köderdateien-canaries) nur auf ihre eigenen Köder. Der Proxy durchsucht daher **jede Anfrage, die er öffnet** (URL, Header, Body) nach zwei Dingen:

| Gesucht | Was | Wie gefunden |
|---|---|---|
| Werte, die der Start herausgab | `--secret-env`; `--env`-Variablen, deren Name Geheimnis sagt (`*TOKEN*`, `*SECRET*`, `*PASSW*`, `*API_KEY*`, `*AUTH*`, `*CREDENTIAL*` ...: die Regel des Aktivitäts-Logs) oder deren Wert die Form eines Tokens hat; ein Git-Token, das in die Sandbox gelangt (`--git-token-env`, `-file`, `-secret`, `--git-credentials` ohne `--token-proxy`); die Geheimnis-Variablen der MCP-Image-Server des Laufs; ein in eine laufende Sandbox gegebener Git-Login (`--in-sandbox`) | wie sie sind und URL-, JSON-, hex- und base64-kodiert (bei jedem der drei Offsets, die ein Wert in einem kodierten Strom haben kann), in einem gzip- oder deflate-Body, über zwei Teile eines Bodys hinweg - registriert wie [Canary](security.md#köderdateien-canaries)-Token |
| Token-Formen | was wie ein GitHub-, GitLab-, AWS-, Anthropic-, OpenAI-, Slack-, Google-, Stripe-, npm-, PyPI- oder Hugging-Face-Token oder ein privater Schlüssel aussieht: die blockierenden Formen der Datenschutzprüfung | wie sie sind, in einem gzip-Body und in base64 (eine Datei in einem JSON-Feld wie GitHubs Contents-API, ein Anhang, eine Data-URL) |

Was geschieht, hängt vom Ziel der Anfrage ab:

| Ziel | Was geschieht |
|---|---|
| Der Host, für den der Wert gegeben wurde | nichts: ein Git-Token an seinen eigenen Server (und die Namen darunter), eine bekannte Variable an ihren Dienst (`OPENAI_API_KEY` an `api.openai.com`, `GH_TOKEN` an GitHub, `HF_TOKEN` an Hugging Face ...), ein Token bekannter Form in einem Header oder der URL seines eigenen Dienstes (ein GitHub-Token in `Authorization` an `api.github.com`). In einem Body ist es Inhalt: ein GitHub-Token in einem Gist ist ein Fund |
| Jeder andere Host | **gemeldet** (Standard): eine [Schutzwarnung](approvals.md#warnungen-der-schutzmaßnahmen) der Art `secret-send` - "the value of API_TOKEN (--secret-env) went to paste.example (POST, in the body, base64)" - einmal je Fund und Host, und ein Feld `secret` im Eintrag der Anfrage. **Gefragt** (`ask`): Die Anfrage wartet auf Ihre Antwort wie jede Frage. **Abgelehnt** (`block`): 403, bevor etwas der Anfrage den Server erreicht |
| Der eigene Modell-Provider des Laufs | die Unterhaltung des Agenten: Ein Geheimnis in ihrem Body **gelangte in den Kontext des Modells**. Einmal je Geheimnis festgehalten (Art `secret-context`), nie angehalten, nie gefragt. Die Header sind der Login beim Provider und werden nicht durchsucht, und ein Token des eigenen Dienstes des Providers ist in einer Anfrage an ihn nirgends eines (sein Login erneuert sich so) |

- **Nichts wird je geschwärzt oder verändert.** Geheimnisse aus dem herauszuschneiden, was das Modell sieht, zerstört legitime Arbeit (eine Konfiguration debuggen) und verbirgt, was geschah. Eine Anfrage geht durch, wie der Agent sie sandte, oder gar nicht, und Sie sehen, welche Art Geheimnis wohin ging.
- **Kein Wert wird irgendwo gezeigt:** Fragen, Einträge, Ablehnungen und Logs nennen die Variable oder Form, die Kodierung und die Stelle, nie den Wert. Die Logs des Proxys maskieren jede Form der Werte, die er kennt, und dessen, was eine Form traf.

```sh
sandbox-ai secret-guard                                   # what is looked for, what this project allows
sandbox-ai secret-guard allow google-api-key@paste.example  # this project: that kind of value may go to that host
sandbox-ai secret-guard list [--all] | forget SPEC
sandbox-ai claude --allow-send env:API_TOKEN@api.example.com   # this start only
sandbox-ai safeguards --kind secret-send,secret-context         # what was found
```

**Ein Eintrag der Allow-Liste ist `WHAT@HOST`.**

- `WHAT`: die ID einer Form (`github-token`, `google-api-key`, `private-key` ...: `sandbox-ai secret-guard` listet sie), die ID eines Werts, wie der Eintrag sie nennt (`env:NAME`, `git-token:HOST`, `git-login:HOST`, `mcp:SERVER:NAME`), oder `*`.
- `HOST`: ein Name, `*.DOMAIN` oder `*`.
- So sagen Sie, dass ein Fund keiner ist (ein Test-Fixture, das wie ein Schlüssel aussieht, ein Token, das zu einem Host von Ihnen gehört) und in den strengen Modi, wohin ein von Ihnen herausgegebenes Geheimnis gehen darf.
- Die Liste wird je Projekt in `~/.config/sandbox-ai/secret-guard.json` gehalten, außerhalb jedes Workspace; die Frage und der Eintrag nennen den genauen Befehl.

**Die Entscheidungen** sind ein eigener Regelwerks-Abschnitt; das Strengste aller Regelwerke und des Sicherheitsmodus gewinnt:

```json
{"version": 1, "secrets": {"on_send": "block", "on_shape": "ask"}}
```

- `on_send` (ein vom Start herausgegebener Wert) und `on_shape` (eine Token-Form): `report`, `ask` oder `block`.
- Die Modi `high` und `paranoid` setzen `on_send` auf `block`; `high` fragt bei einer Form, `paranoid` blockiert sie; beide lehnen ein `--allow-send` mit `*` ab.
- Eine Frage wird einmal oder für den Lauf erlaubt (derselbe Wertetyp zum selben Host wird dann nicht wieder gefragt); "immer" ist die Allow-Liste.
- `--ask allow` beantwortet sie nicht (niemand erlaubte den Weg eines Geheimnisses vorher: Nennen Sie ihn mit `--allow-send`). Mit `--ask off` wird abgelehnt, was gefragt würde.

**Kosten.** Mit dem Standard (`report`) wird ein Body durchsucht, nachdem er hinausging, während der Server an seiner Antwort arbeitet: Vor dem Erreichen des Servers wird nichts hinzugefügt.

- Wo der Lauf fragt oder blockiert, wird das erste Mebibyte eines Bodys gelesen und durchsucht, bevor etwas gesendet wird (wie bei einer Regel mit Body-Bedingung); ein längerer Body wird beim Durchgang durchsucht: blockiert: abgeschnitten, wo das Geheimnis kommt; gefragt: festgehalten, nicht angehalten.
- Das Suchen kostet 3 bis 10 ms je Mebibyte Body, gleich wie viele Werte (etwa 0,1 ms für eine übliche Anfrage von ein paar Kilobyte). Es verlängert eine Round-Trip-Zeit nur, wo der Server schneller antwortet, als die Suche dauert.

**Grenzen**

- Gesehen wird nur, was der Proxy öffnet. Nicht gesehen: ein Host, dessen TLS ungeöffnet durchgeht (`--no-inspect`: der Start sagt es, wenn er Geheimnisse herausgibt), einfaches TCP (`--allow-tcp`), ein Lauf ohne Proxy, was dem Handshake eines WebSockets folgt, die eigenen Verbindungen eines MCP-Image-Servers.
- Eine Anfrage, deren `Host`-Header einen anderen Server nennt als den, den der Proxy geprüft hat, ist nirgends zu Hause: kein Eigenwert eines Hosts, kein Login eines Dienstes, nicht die Unterhaltung des Providers.
- Ein auf eigene Weise kodiertes Geheimnis (verschlüsselt, zerteilt, anders als mit gzip oder deflate komprimiert) wird nicht gefangen: Der Wächter ist für Versehen und für eingeschleuste Anweisungen, die den direkten Weg nehmen, kein Beweis gegen ein entschlossenes Programm in der Sandbox.
- Ein gzip- oder deflate-Body wird ganz durchsucht (jedes Mitglied einer gzip-Datei, auch ein roher deflate-Strom, gleich wie lang die Nullen vor dem Geheimnis sind); einer, der zu mehr als 256 MiB entpackt, wird abgebrochen. Ein Body in einer Kodierung, die der Proxy nicht entpacken kann (`br`, `zstd`, `compress`, mehrere Kodierungen), wird dort nicht gesendet, wo der Lauf Anfragen anhält (`block`/`ask`), und dort als ungesucht vermerkt (`secret_error`), wo er nur meldet.
- Die Formen sind die eingebauten der Datenschutzprüfung; ein Wert kürzer als 8 Zeichen wird nicht registriert (der Start sagt es).
- Der Kontext des Modells wird als Text durchsucht: base64 in einer Modell-Anfrage (Bilder) bleibt unberührt. Welche Datei oder welcher Befehl ein Geheimnis in den Kontext brachte, wird nicht gesagt; die [Aktivitäts-Zeitleiste](observe.md#aktivität-der-agenten) derselben Minute zeigt, was der Agent las.
- Die Einstellungen sind die des Starts: `secret-guard allow` und `rules reload` im Lauf gelten ab dem nächsten Start (die Antwort "für diesen Lauf" einer Frage gilt sofort).

### Proxy-Anfragen, URLs in Anfragen, Relays und Exfiltrationsdienste

Der Proxy sieht auch, was eine Anfrage außer ihrem Zielhost trägt. Vier Arten davon sind eine **Entscheidung** (`--decide
ART[@HOST]=WERT`), die Sie lockern können - je Host, für den Lauf, mit der Antwort auf eine Rückfrage oder im Projekt - und nie
eine Sackgasse: jede Ablehnung nennt die genaue Entscheidung, die sie aufhebt, und die Liste Abgelehnt bietet **Das
erlauben…**.

- **Eine Proxy-Anfrage** bittet den erreichten Server, sie weiterzuleiten: ein Ziel, das mit `schema://` *beginnt* (`GET
  http://anderer/ HTTP/1.1`), oder `CONNECT`. Ein `://` an anderer Stelle - `GET /pfad?redirect=https://...` - ist eine
  gewöhnliche Anfrage (vor 0.2.76 wurde sie abgelehnt, eine kodierte URL ging durch). Der Host in `ART@HOST` ist der
  erreichte Server (`X`, etwa ein Proxy auf `X:3128`).
- **URLs in Anfragen** (`embedded-urls`, die Testaktion `ssrf`): eine URL im Pfad, in der Query, in einem Formular- oder
  JSON-Body (die ersten 256 KiB) oder in einem anderen als den Standard-Headern - im Klartext, prozentkodiert (bis zu fünfmal),
  base64 oder hex, mit aufgelösten HTML- und JavaScript-Escapes und Vollbreiten-Buchstaben, auch `http:/host`, `http:\\host` und
  `//host` ohne Schema sowie die Schemata, die einen Server erreichen (`redis://`, `smb://`, `ssh://`, `mysql://` ...). Ein Body
  eines Typs, der nicht sagt, was er ist (octet-stream, `+json`), wird gelesen, wenn er wie Text aussieht; ein gzip- oder
  deflate-Body wird entpackt. Der Host in `ART@HOST` ist der Server, an den die Anfrage geht. Nicht angesehen werden: der Modell-Anbieter
  des Laufs und die Modell-APIs, die der Proxy mit Namen kennt (OpenAI, Anthropic, OpenRouter, Mistral, Melious ...: eine
  Unterhaltung trägt URLs als ihre Worte), die APIs der Code-Hosts und Registries (GitHub, GitLab, Bitbucket, Codeberg, npm,
  PyPI, crates.io, Hugging Face, die Container-Registries: die Beschreibung eines Pull Requests verlinkt die Doku), ein Host,
  für den der Lauf einen Schlüssel oder ein Token hält (`--api-key`, `--token-proxy`, Git-Logins), eine URL zurück zum Server
  selbst und ein OAuth-`redirect_uri` (`redirect_uris` in einem JSON-Body und Ähnliches) zu einem Host, den der Lauf ohnehin
  erreichen darf, oder zu diesem Rechner (`localhost`, `127.0.0.1`). Bei jedem anderen Host wird eine URL in einem Body
  erfragt, auch die Nachricht an einen Chat-Webhook mit Link: einmal für den Host beantworten oder mit
  `--decide embedded-urls@HOST=report` lockern.
- **Relay-Dienste** (`relays`) rufen jede URL für ihren Aufrufer ab (`r.jina.ai`, das Speichern des Internet Archive,
  `*.translate.goog`, Screenshot- und Scraping-Dienste): die Liste ist `sandbox/relay_hosts.json`, 31 Einträge, je mit Quelle.
- **Exfiltrations- und Tunneldienste** (`exfil`): Paste-Seiten, anonyme Dateiübertragung, Request-Catcher,
  Out-of-Band-Callback-Dienste (interactsh, Burp Collaborator: Kategorie `oob-callback`), öffentliche Tunnel (ngrok, serveo,
  trycloudflare ...), Mining-Pools: `sandbox/exfil_hosts.json`, 81 Einträge, je mit Quelle. Abgelehnt, **was die Erlaubnisliste
  auch sagt** - auch unter `--egress-all-allow` oder einem Wildcard - und protokolliert.
- **Was ein Host ist** (ein Etikett, nie eine Entscheidung): eine Frage, eine Ablehnung im Protokoll, *Abgelehnt*,
  *Jetzt erlaubt*, `net show` und `sandbox-ai why` sagen, was ein bekannter Host ist, in einem kurzen Zusatz dahinter -
  `o1.ingest.sentry.io [crash reporting (Sentry)]`. Die Liste ist `sandbox/host_kinds.json`, 116 Einträge mit Quelle:
  Telemetrie, Analyse, Absturzberichte, Werbung, Tracker, Modellanbieter, Paket-Registrys, Code-Hosts, CDNs,
  Systemupdates, Anmeldung, Websuche-APIs. Ein Host, den sie nicht kennt, hat keinen Zusatz; **ein Name, den der Agent nur behauptet, auch nicht** - der Name
  einer Verbindung (ihr TLS-Servername, „named ... by the agent (not verified)“), ein Name auf einer von Ihnen geöffneten
  Adresse, ein Host-Header: ein Zusatz dort läse sich wie ein Beweis, wer an der Adresse ist; das Verbindungsprotokoll
  etikettiert nur den Host, den sandbox-ai geprüft hat. Erlaubnisliste,
  Sicherheitsmodus, Notschalter und Exfiltrationsschutz entscheiden wie ohne sie
  (`tests/test_host_kinds_decide_nothing.py`); dafür wird nichts nach außen gesendet. Die App und die Weboberfläche
  nennen die Kategorie in ihrer Sprache.

| Entscheidung | Werte | Standard | Was die Werte tun |
|---|---|---|---|
| `proxy-requests@HOST` | `deny`, `ask`, `allow-inner`, `allow` | `deny` | `allow-inner` lässt sie nur durch, wo der innere Host ohnehin erreichbar ist (empfohlen: die Erlaubnisliste gilt weiter); `allow` lässt jeden Host durch (der Proxy sieht dann nicht, wohin es geht); `ask` stellt eine Rückfrage mit der inneren URL und dem Host. Das innere Ziel wird protokolliert (`proxy_request`) |
| `embedded-urls@HOST` | `report`, `ask`, `block`, `allow` | je nach Modus: gemeldet, wo der Host der URL erreichbar ist, gefragt, wo nicht, dort in `high` und `paranoid` **gesperrt** | `report` lässt durch und protokolliert; `ask` fragt, wo der Host nicht erreichbar ist; `block` lehnt dort ab; `allow` sieht nicht hin |
| `relays@HOST` | `deny`, `ask`, `allow` | `deny` | HOST ist das Relay |
| `exfil@HOST` | `deny`, `ask`, `allow`, `allow-oob` | `deny` | HOST ist der Dienst (und die Namen darunter); `allow-oob` erlaubt nur die Callback-Gruppe, für blinde SSRF-, XXE- und RCE-Tests |
| `parse-safety@HOST` | `on`, `off` | `on` | eine Anfrage, die der Proxy nicht eindeutig so lesen kann wie der Server - mehrdeutige Rahmung (`Content-Length` mit `Transfer-Encoding`, ein verschleiertes `Transfer-Encoding`), ein zweiter `Host`, `#` oder ein Leerzeichen im Ziel, ein einzelnes CR, ein `Connection`-Header, der ein Hop-by-Hop-Feld nennt, ein Ziel über 8000 Zeichen, ein Kopf über 64 KiB, ein `h2c`-Upgrade, ein Server, der auf 80/443 vor jeder Anfrage spricht: `on` lehnt sie ab (`400`/`431`, `sandbox-ai: refused: ...` mit dem Grund; ein `h2c`-Upgrade wird entfernt; der zuerst sprechende Server: `502`), `off` gibt sie weiter, wie sie kam, Byte für Byte, und leitet den Rest dieser Verbindung ungelesen weiter (`raw` im Protokoll). **Mit off können Geheimniswächter, Köder (Canaries) und Push-Prüfung nicht mehr sicher sein, eine solche Anfrage zu sehen** |
| `canaries@HOST` | `block`, `report` | die Canary-Entscheidung des Laufs (`on_send`) | ein [Canary-Token](security.md#köderdateien-canaries) auf dem Weg hinaus (Anfrage, Git-Push, DNS-Abfrage) und ein Body, den der Proxy nicht danach durchsuchen kann (`br`, `zstd`): `report` lässt es durch, gemeldet (die Pentest-Vorlagen), `block` lehnt ab; das eigene `on_send` eines Regelwerks, des Modus oder der Richtlinie bleibt |
| `address-names@ADRESSE` | `ask`, `allow` | `ask` | ein neuer TLS-Servername oder `Host`-Header auf einer Adresse, die Sie geöffnet haben (`--allow-tcp IP:PORT` ...): `ask` stellt die Frage, `allow` lässt jeden Namen durch, protokolliert (`address_name` im Protokoll) |
| `proxy-connections` | eine Zahl, 16 bis 65536 | `512` | die gleichzeitigen Verbindungen des Verbindungs-Proxys für den Lauf (darüber: die nächste wird zurückgesetzt, das Protokoll nennt diesen Schalter); `approvals kinds RUN proxy-connections=2048` hebt sie sofort an, `=default` setzt 512 zurück; kein `@HOST` |
| `xss`, `sqli`, `path-traversal`, `command-injection`, `destructive-http`, `destructive-sql` `[@HOST]` | `allow`, `report`, `ask`, `block`, danach optional `+except=` und `+allow=` | `off`: nichts wird gesucht | die [Sicherheitstest-Muster](#sicherheitstest-muster-sql-injection-erlaubt-zerstörerisches-sql-nicht) unten |
| `test-actions[@HOST]` | `all`, `none` oder `ssrf,proxy-requests,relays,oob-callback,exfil,xss,sqli,...` | none | die Menge auf einmal: `all` sind `ssrf`, `proxy-requests` (als `allow-inner`), `relays`, `oob-callback` und - als `report` - `xss`, `sqli`, `path-traversal` und `command-injection`; **nicht** `exfil`, `destructive-http` und `destructive-sql`, die absichtlich einzeln genannt werden (sie zu nennen erlaubt sie). Die Entscheidung der Art ist genauer und gilt vor der Menge; ein Host vor dem Lauf ([Entwurf](../../design/test-actions.md)) |

```sh
sandbox-ai claude --decide proxy-requests@x.example.org=allow-inner --decide embedded-urls@app.example.org=allow
sandbox-ai claude --decide test-actions=ssrf,proxy-requests --decide exfil=allow-oob   # ein blinder SSRF-Test
sandbox-ai approvals kinds LAUF relays@r.jina.ai=allow           # jetzt, in der laufenden Sandbox; --keep: auch in die Projektdatei
sandbox-ai approvals kinds LAUF exfil=default                      # zurück zum Standard der Art
```

- **In der App:** die Gruppe Netzwerk des Laufmenüs (Terminals › Solange sie läuft, Sitzungen) hat **Freigaben für
  Sicherheitstests…**: ein Schalter für alle Testaktionen, eine Wahl je Aktion, die Callback-Dienste als eigener Schalter, der
  Geltungsbereich (dieser Lauf oder Hosts der Erlaubnisliste des Laufs), was jede öffnet, **Pentest-Vorlage**, Anwenden und
  Für spätere Starts behalten. Was die Richtlinie der Administration verbietet, ist ausgegraut, mit Grund. Eine Rückfrage dazu
  hat die Knöpfe *für diesen Host in diesem Lauf*, *immer (dieses Projekt)* und *ablehnen*.
- **Die Pentest-Vorlagen** (`artex-pentest`, `pentest-lab`, `cairn-pentest-board`) erlauben URLs in Anfragen und Proxy-Anfragen
  (`allow-inner`) für die Hosts des Umfangs und setzen die Sicherheitstest-Muster unten (SQL-Injection erlaubt, zerstörerisches
  SQL blockiert ...); die Callback-Dienste bleiben aus, bis Sie sie erlauben. Ein austretendes Canary-Token wird gemeldet, nicht
  abgelehnt (`canaries=report`).
- **Die Administration** kann das Lockern einer Art verbieten: `"forbid_decide": ["exfil", "relays", "embedded-urls",
  "proxy-requests", "sqli", "destructive-sql", "test-actions"]` (jede hier genannte Art, auch die Sicherheitstest-Muster) in der
  Richtlinie. Ein Start mit einem solchen `--decide` wird abgelehnt, die laufende
  Sandbox lehnt es ab, die App graut es aus - und die Ablehnung sagt, dass es die Richtlinie ist.
- **Was der Agent sieht:** `403` und ein Text, der mit `proxy request refused`, `embedded URL refused`, `relay service
  refused`, `exfiltration service refused` oder `security test pattern refused` beginnt, mit der Entscheidung, um die der Mensch
  zu bitten ist. Die Liste Abgelehnt nennt die Arten *proxy-request*, *embedded-url*, *relay*, *exfil*, *test-action* und
  *malformed* (eine kaputte Anfragezeile, mehrere `Host`-Header ...: `400` mit dem Grund und dem Schalter, `parse-safety@HOST=off`).
- **Die eigenen Verbindungen des Ziels sieht und begrenzt sandbox-ai gar nicht**: was ein SSRF das Ziel tun lässt, verlässt das
  Ziel, nicht die Sandbox. Beurteilt wird hier nur die Anfrage des Agenten, die die URL trägt.

**Grenzen.** Eine URL, die der Agent auf eigene Art baut (verschlüsselt, über Felder verteilt), wird nicht gefunden; ein Body
über 256 KiB wird nur bis dorthin gelesen; die Mining-Pools und Tunnel werden am Namen erkannt (ein TLS-Name oder `Host`-Header),
nicht an einer Adresse; die Strenge des Sicherheitsmodus ist die des Starts (`sandbox-ai mode` während eines Laufs ändert sie hier
nicht).

#### Sicherheitstest-Muster: SQL-Injection erlaubt, zerstörerisches SQL nicht

Ein Sicherheitstest sendet Nutzlasten: `' OR 1=1`, `<script>`, `../../etc/passwd`, `;id`. Sechs Kategorien suchen sie in den
Anfragen des Agenten, jede ist eine Entscheidung (`--decide ART[@HOST]=WERT`) wie die anderen. **Gesucht wird nur, wenn ein
Start, eine Vorlage oder eine Entscheidung im laufenden Betrieb eine davon nennt** (oder `test-actions` gegeben ist): das
`DELETE` eines gewöhnlichen Agenten an die API eines Code-Hosts ist rechtmäßig, und ein `DROP TABLE` in einer Datei, die er
eincheckt, ist kein Angriff - keine Kosten, keine Fehlalarme.

Die Anfrage wird so durchsucht wie bei URLs: der Pfad, die Query, ein Formular-, JSON- oder Multipart-Body (die ersten
256 KiB eines Text-Bodys; gzip und deflate entpackt; ein Body eines Typs, der nicht sagt, was er ist, wird gelesen, wenn er wie Text
aussieht), die Header, die nicht Standard sind (und `User-Agent`, `Referer`, `Accept`, `Origin`, `Host`, `Authorization`), und die Cookies
- in jeder Form: ein- bis fünfmal prozent-kodiert, `+` für ein Leerzeichen, `\uXXXX`, `\xNN`, `%uXXXX` und HTML-Entitäten,
Vollbreiten-Buchstaben, base64- (auch verschachtelt) und Hex-Läufe; SQL wird auch nach Kommentaren, Zeilenkommentaren,
`'DR'+'OP'`, `CHAR(68,82,...)` und `0x44524f50` gelesen, ein Shell-Befehl auch nach Anführungszeichen in Wörtern, `${IFS}`,
`$'\x72m'` und `{rm,-rf,/}`. Mit Grenzen: insgesamt 256 KiB Text, eine halbe Sekunde je Anfrage, 16 Funde im Eintrag; was hinter einer Grenze
liegt, geht ungelesen durch, und der Eintrag sagt es. Der eigene Modellanbieter des Laufs (die Unterhaltung), die Modell-APIs,
die der Proxy mit Namen kennt, die APIs der Code-Hosts und Registries und ein Host, für den der Lauf einen Schlüssel oder ein
Token hält, werden nie durchsucht.

**Werte:** `allow` (nichts wird gesucht), `report` (geht durch, wird aufgezeichnet), `ask` (der Mensch wird mit dem Fund
gefragt), `block` (mit `403` abgelehnt). **Feinere Regeln stehen im Wert**, nach einem `+`:

- `+except=UNTERREGEL[:ask]` - die Kategorie geht durch, aber die genannte Unterregel wird zurückgehalten (blockiert, mit
  `:ask` gefragt). `sqli@app.example.org=allow+except=destructive-sql` heißt *SQL-Injection erlaubt, aber kein DROP, DELETE ...*;
  `command-injection=allow+except=destructive-commands`. Eine Entscheidung der Kategorie der Unterregel selbst ersetzt die
  Ausnahme (`destructive-sql@app.example.org=allow` hebt nur diese auf).
- `+allow=LABEL,...` - nach `report`, `ask` oder `block`: diese Labels gehen durch.
  `destructive-sql=block+allow=update-with-where` blockiert zerstörerisches SQL außer einem `UPDATE ... WHERE`;
  `destructive-http=ask+allow=put,patch` fragt nur bei `DELETE` und WebDAV.

```sh
sandbox-ai claude --decide 'sqli@app.example.org=allow+except=destructive-sql' --decide destructive-http@app.example.org=ask
sandbox-ai approvals kinds LAUF sqli@app.example.org=allow          # jetzt aufheben: das einfache allow hat keine Ausnahme
sandbox-ai approvals kinds LAUF destructive-sql@app.example.org=report   # durchlassen, aufgezeichnet
```

| Kategorie (`--decide`) | Was sie trifft (Labels) | Werte | Unterregeln und Labels | Pentest-Vorlage |
|---|---|---|---|---|
| `sqli` | lesende Injection: `tautology` (`' OR 1=1`), `comment-terminator`, `union-select`, `time-based` (SLEEP, BENCHMARK, pg_sleep, WAITFOR), `error-based` (extractvalue, updatexml ...), `schema-probe` (information_schema, @@version), `boolean-blind`, `order-by-probe` | `allow` `report` `ask` `block` | `+except=destructive-sql` | `allow+except=destructive-sql` |
| `destructive-sql` | SQL, das Daten oder die Datenbank ändert oder zerstört, auch hinter einem `;`, in jeder Schreibweise, mit `/**/`- oder `--`-Tricks: `drop`, `truncate`, `delete` (DELETE FROM), `alter`, `user` (CREATE/DROP/ALTER USER), `grant` (GRANT, REVOKE), `update` (ohne WHERE), `update-with-where`, `insert`, `admin` (xp_cmdshell, sp_configure, SET GLOBAL), `file` (INTO OUTFILE/DUMPFILE, LOAD DATA, COPY ... TO PROGRAM), `shutdown` | gleich | `+allow=` eines dieser Labels | `block` |
| `xss` | `script-tag`, `event-handler` (`onerror=` in einem Tag oder nach einem Anführungszeichen), `svg-onload`, `javascript-url`, `html-injection` (iframe srcdoc, meta refresh ...), `js-call` (`alert(1)`), `polyglot` | gleich | `+allow=` | `allow` |
| `path-traversal` | `dot-dot` (`../`, `..\`, `....//`, `..;/`, jede Kodierung, überlanges UTF-8), `sensitive-file` (`/etc/passwd`, `/proc/self/environ`, `win.ini` ...), `wrapper` (`php://filter`), `null-byte` | gleich | `+allow=` | `allow` |
| `command-injection` | `separator-command` (`;id`, `\|whoami`, `&& curl`), `command-substitution` (`` `id` ``, `$(id)`), `reverse-shell`, `shell-evasion` (`${IFS}`), und als eigene Unterregel `destructive-commands` (`rm -rf`, auch als `r''m`, `rm${IFS}-rf`, `$'\x72m'`; `rm` eines Pfads außerhalb von `/tmp`, `find -delete`, `mkfs`, `dd if=`, `shutdown`, eine Fork-Bombe, `kubectl delete`, `terraform destroy`) | gleich | `+except=destructive-commands`, `+allow=` | `allow+except=destructive-commands` |
| `destructive-http` | die Methoden `delete` (auch PURGE), `put`, `patch` und `webdav` (PROPFIND, MOVE, COPY, MKCOL, PROPPATCH, LOCK); auch über `X-HTTP-Method-Override` oder `_method` (Query, Formular, JSON, Multipart); und `post-paths`: ein POST an einen Pfad mit einem Segment, das mit delete, remove, destroy, drop, purge, wipe, truncate oder erase beginnt oder sie nach `-` `_` `.` hat (`bulk-delete`, `deleteuser.php`; nicht, wenn sein letztes Wort sagt, dass es nur ansieht: `delete-preview`, `delete-dry-run`, `purge-cache-status`, `/delete/preview`, `drop-down`), oder mit `action=delete` in Query oder Body | gleich | `+allow=delete,put,patch,webdav,post-paths` (welche Methoden zählen: lassen Sie die weg, die durchgehen) | `ask` |

Die **Pentest-Vorlagen** (`pentest-lab`, `artex-pentest`, `cairn-pentest-board`) setzen genau die letzte Spalte für die Hosts des
Umfangs und `canaries=report` für den ganzen Lauf (ein austretendes Canary-Token wird gemeldet, nie abgelehnt:
[Köderdateien](security.md#köderdateien-canaries)); `pentest-burp` sendet keine Anfragen über den Proxy der Sandbox (Burp tut es und fragt vorher)
und setzt nur `canaries=report`. `test-actions=all`
schaltet `xss`, `sqli`, `path-traversal` und `command-injection` als `report` für den Lauf ein und lässt die beiden
zerstörerischen in Ruhe: sie werden absichtlich einzeln genannt.

**Nie eine Sackgasse.** Eine Ablehnung sagt, was gefunden wurde (Kategorie, Label, wo in der Anfrage, ein kurzer Auszug -
Geheimnisse sind maskiert), und nennt die Entscheidung, die sie aufhebt, für jede Kategorie, die entschieden hat:
`--decide sqli@HOST=allow` beim Start, `sandbox-ai approvals kinds LAUF sqli@HOST=allow` in der laufenden Sandbox, **Freigaben
für Sicherheitstests…** in der App (*Das erlauben…* der Liste Abgelehnt öffnet sie mit dieser Kategorie und diesem Host) oder die
Antwort auf die Rückfrage. Der Fund steht im Verbindungsprotokoll (`attack_patterns`) und auf der Seite Aktivität. Nur
`forbid_decide` der Administration kann sagen, dass der Mensch es nicht aufheben darf - und die Ablehnung sagt es dann.

Dasselbe gilt für die anderen vier: Eine Proxy-Anfrage an einen inneren Host, den der Lauf nicht erreichen darf, nennt
`proxy-requests@HOST=allow` (`allow-inner` lässt nur einen inneren Host durch, den der Lauf ohnehin erreichen darf; die
Ablehnung sagt auch, dass man diesen Host zuerst mit `sandbox-ai net allow LAUF --allow-host HOST` öffnen kann), und eine
Rückfrage, die abgelehnt wurde, sagt weiterhin, wie man es aufhebt. Ein Ziel heißt ein einzelnes Label (`juice-shop`), ein Name mit
Unterstrich (`web_1`) oder eine IPv6-Adresse in Kurzform (`2001:db8::1`) ebenso wie ein DNS-Name; *Das erlauben…* der Liste
Abgelehnt gibt es für jedes. `test-actions@HOST=none` beendet die `test-actions`-Menge des Laufs für diesen Host (es bleibt
bestehen, solange der Lauf eine Menge hat). Eine Richtlinie, die nicht gelesen werden kann, hält das Lockern jeder Art zurück und
nie einen strengeren Wert; `approvals kinds LAUF --json` listet dann jede Art als verboten (`policy_unreadable`), was die App
ausgraut.

**Was nicht gesehen wird** (jedes ist eine Grenze, kein Fehler: eine Nutzlast, die sich nicht am Text einer Anfrage beurteilen lässt):

- Eine über mehrere Anfragen verteilte Nutzlast (gespeicherte Injection) oder eine, die der Server aus mehreren Werten desselben
  Parameternamens zusammensetzt (`a=DR&a=OP TABLE`).
- Alles hinter den Grenzen oben: Füllmaterial von mehr als 256 KiB (oder 0,5 s Suchzeit) vor der Nutzlast lässt sie ungelesen
  durch - das Protokoll sagt `truncated`.
- Ein mit `br` oder `zstd` komprimierter Body (gzip und deflate werden entpackt), ein binäres Protokoll (gRPC), WebSocket-Frames
  nach dem Handshake, ein Host, dessen TLS nicht geöffnet wird (`--no-inspect`).
- Eine Nutzlast in einer eigenen Kodierung (eine Chiffre), ein Shell-Befehl aus Variablen, die in einer anderen Anfrage gesetzt
  wurden, oder aus Globs (`/???/p?sswd`), SQL, das die Datenbank aus gespeicherten Daten baut.
- `destructive-http` beurteilt Methode, Override (Header, `_method`, ein Parameter `action=delete`) und Pfad: ein GET, das löscht
  (`/delete?id=1`), eine GraphQL-Mutation oder ein RPC-Verb im Body werden nicht gesehen.
- URLs: ein Host ohne Schema (`/fetch/a.example.org`), ein UNC-Pfad und was in `Referer`, `Origin`, `Cookie` und `Authorization`
  steht, werden nicht durchsucht.

Eine Nutzlast ist eine *Form*: Deutsch oder Englisch, das die Wörter benutzt (`delete from the list`), ist keine, aber SQL-Text,
den ein Agent mit Absicht sendet (`WHERE name = 'x' AND y = 2`), sieht aus wie das, was er ist - deshalb wird standardmäßig nichts
gesucht.


#### Pentest-Profile

Ein **Pentest-Profil** ist ein benannter Satz der obigen Entscheidungen für einen ganzen Test: eine Entscheidung je Kategorie
(mit `+except=` und `+allow=`), ein **Geltungsbereich** (die Hosts, für die es gilt), eine **Ratenbegrenzung** je Zielhost und ein
**Einsatzzeitfenster**. Außerhalb des Geltungsbereichs bleiben die strengen Standardwerte; außerhalb des Zeitfensters sind seine
Freigaben von selbst aus. Alles lässt sich ändern, während der Lauf geht.

- **Eingebaut** (schreibgeschützte Vorlagen; `approvals profiles save NAME --from NAME2 [--set ART=WERT] [--unset ART]` passt eine an): `recon-passive` (nichts
  gelockert, jedes Muster gemeldet), `web-app-standard` (was die Pentest-Vorlagen setzen), `web-app-aggressive` (dazu SSRF,
  Proxy-Anfragen zu jedem Host, Callback-Dienste, `DELETE`/`PUT`/`PATCH` erlaubt; zerstörerisches SQL und zerstörerische Befehle
  bleiben gesperrt), `lab-everything` und `pentest-everything` (alles erlaubt, auch zerstörerisches SQL, Befehle, HTTP und
  Exfiltrationsdienste, und jeder `Host`-Header oder Servername auf einem geöffneten Ziel ohne Rückfrage: `address-names=allow`;
  was der Proxy nicht eindeutig lesen kann, geht Byte für Byte weiter: `parse-safety=off`; ein austretendes Canary-Token wird
  gemeldet: `canaries=report`). *Alles* ist eine einzige Wahl: keine zusätzliche Bestätigung, kein Pflicht-Geltungsbereich, keine
  Nur-Labor-Regel - nur das `forbid_decide` des Administrators hält etwas zurück, und die Antwort sagt genau das.
- **Pentest-Modus (`sandbox-ai pentest RUN`):** alles oben auf einmal, jeder Host, und über `--pentest-all` hinaus: Proxy-Anfragen zu jedem Host, Anmeldungen zu nicht vertrauten Servern, keine Widerrufsprüfung, keine Fragen - [security.md](security.md#pentest-modus-sandbox-ai-pentest).
- **Fein abgestuft oder alles (`--pentest-all`):**
  - *Fein abgestuft* (der Standard, und was die Pentest-Vorlagen setzen): eine Entscheidung je Art - was der Proxy aufhält,
    erfragt oder durchlässt.
  - *Alles* - `--pentest-all` (`-pa`), `pentest-everything` und `lab-everything`, `--preset-value mode=all` der Vorlagen,
    `sandbox-ai approvals all LAUF on|off`, in der App **Pentest: keine Anfragefilterung (alles erlaubt)**: keine
    Beschränkung des Verbindungs-Proxys - keine Regel über den Inhalt einer Anfrage (Methoden, Pfade, Bodys), keine Rückfrage
    zu einer Anfrage, Ihr eigenes `--decide` einer Art überstimmt, Secret-Guard und Canaries melden nur, ein Zertifikat des
    Ziels, dem das System nicht vertraut, wird genommen, was der Proxy nicht lesen kann, geht Byte für Byte weiter (roh).
  - **`mode=all` der Pentest-Vorlagen gilt nur für ihr Ziel (und ihre Domain):** es gibt `--pentest-scope` mit ihnen mit,
    so behält der Host eines Modellanbieters, den Sie für die Konsole von ARTEX erlaubt haben, jede Prüfung
    (`--pentest-scope` mehrfach gegeben addiert sich; eine Auswahl einer Vorlage darf `"options"` mitbringen:
    `--pentest-scope`, `--pentest-rate`, `--pentest-window`).
  - **Auch im Lauf mit Scope:** `approvals all LAUF on` (und das Kästchen der App, und `approvals profile LAUF
    pentest-everything`) nimmt den Scope des Laufs (das `--pentest-scope` des Starts oder den letzten, den er hatte), sonst
    die eigenen Ziele des Laufs (`--allow-tcp`, `--allow-net`, `--allow-domain`, ohne den Modellanbieter, `--llm` und Hosts
    mit Schlüssel); keins davon: abgelehnt, mit `--scope PATTERNS` (`--scope all`: jeder Host, Ihr ausdrückliches Wort).
  - **Nie darunter, welcher Scope auch immer:** der Modellanbieter, ein `--llm`-Server, ein Host, für den der Proxy einen
    Schlüssel oder Login hält, und die Code-Hosts (GitHub, GitLab, Codeberg, ...) behalten jede Prüfung; ein Git-Push in
    einer darunter roh weitergereichten Verbindung wird beendet (die Datenschutzprüfung der Pushes bleibt).
  - **Weiter durch den Proxy und protokolliert:** jede Anfrage mit Methode, URL, Headern und Body (`"pentest_all"` im
    Eintrag); ein rohes Weiterreichen mit Bytes, Dauer und den ersten Bytes je Richtung.
  - **Welche Ziele, bleibt:** die Freigabeliste, die Rückfragen zu einem neuen Ziel, eine Regel nur über Hosts, die Telemetrie
    der Agenten, die Datenschutzprüfung von Pushes und Schreibzugriffen, ein bekannt bösartiges Paket, der Notschalter und
    die Richtlinie des Administrators (`forbid_decide: ["pentest-all"]` hält es zurück). Ein Ziel, das ein Proxy ist
    (CONNECT, eine absolute URL), leitet nur zu einem Host weiter, den der Lauf selbst erreichen darf (`proxy-requests`
    bleibt `allow-inner`; Ihr eigenes `--decide proxy-requests@HOST=allow` öffnet mehr).
- **Das eigene TLS des Ziels:** der Proxy öffnet das HTTPS eines Ziels, daher sehen testssl.sh, sslscan oder die
  `ssl-*`-Skripte von nmap das TLS des Proxys. Das echte TLS des Ziels steht in jedem Eintrag: `upstream_tls` (Protokoll,
  Cipher, Schlüssel, Signatur, was schwach ist) und, bei einem Zertifikat, dem nichts vertraut, `upstream_certificate` -
  `sandbox-ai logs RUN --connections --parsed --host ZIEL`. Altes TLS (TLS 1.0/1.1, alte Cipher, 1024-Bit-Schlüssel,
  SHA-1) wird mit Legacy-Einstellungen erreicht (nie beim Modellanbieter oder einem Host mit Schlüssel). Ein Werkzeug,
  das das TLS des Ziels selbst sehen muss: `--no-inspect HOST`, oder `--no-inspect ADRESSE` für einen Client ohne
  Servernamen (`sandbox-ai net allow RUN --no-inspect ...` während des Laufs) - dann wird nur die Verbindung
  protokolliert, nicht ihre Anfragen.
- **Bekannte Grenzen:** einem Ziel nur mit HTTP/2 (gRPC) wird nur HTTP/1.1 angeboten; HTTP/2 im Klartext (h2c) wird
  abgelehnt (unter `--pentest-all` roh weitergereicht); WebSocket-Frames gehen durch, werden aber nicht einzeln
  protokolliert.
- **Geltungsbereich:** Namen (`example.org`: er und die Namen darunter), `*.example.org` (nur die Namen darunter), Adressen,
  Netze (`192.0.2.0/24`, `2001:db8::/32`) und Adressbereiche (`192.0.2.5-192.0.2.9`); leer: jeder Host.
  - Ein Bereich mit **Namen** passt nicht auf eine Klartext-HTTP-Anfrage (ihr Ursprung ist die Adresse): die Adresse dazunehmen.
  - Ein Bereich mit Hosts deckt keinen Relay- oder Exfiltrationsdienst ab: `relays` und `exfil` des Profils gelten dort
    nicht (er bleibt abgelehnt; `--decide relays@HOST=allow`).
  - Beides scheitert geschlossen: eine Anfrage außerhalb des Bereichs beurteilen die strengen Standardwerte.
- **Ratenbegrenzung:** `--pentest-rate N` Anfragen pro Sekunde je Zielhost. Eine Anfrage darüber wird **verzögert, nie still
  verworfen** (der Protokolleintrag sagt `pentest_profile.delayed_ms`); eine, die länger als 30 Sekunden warten müsste, wird mit
  einem `429` abgelehnt, der das sagt. Der Modellanbieter des Laufs wird nie begrenzt; ein Tunnel, den der Proxy nicht öffnet, zählt als
  eine Anfrage.
- **Zeitfenster:** Datum und Uhrzeit mit Zeitzone, `2026-12-12T09:00:00+01:00,2026-12-14T18:00:00+01:00` (ein Ende darf leer sein).
  Davor und danach sind die Entscheidungen des Profils aus, und Anfragen an seinen Geltungsbereich werden vermerkt
  (`pentest_profile.inactive`); die App und `approvals profile LAUF` zeigen, wo das Fenster steht.
- **Unter Ihren eigenen Entscheidungen:** ein `--decide`, ein `approvals kinds LAUF ART@HOST=...` oder eine Zeile der App für
  eine Art oder einen Host ist genauer und gilt vor dem Profil (nicht unter `--pentest-all`: dort gilt das Profil). Ein Profil auf eine laufende Sandbox anzuwenden *ersetzt* die
  eigenen Entscheidungen des Laufs für die Arten, die es setzt (der Unterschied listet sie als "dropped"); nur Geltungsbereich,
  Rate oder Zeitfenster zu ändern lässt sie.
- **Je Benutzer gespeichert** in `~/.config/sandbox-ai/pentest-profiles/` (Modus `0600`), für alle Projekte; **auf ein Projekt
  angewendet** mit `--keep` (schreibt `--pentest-profile NAME` mit Geltungsbereich, Rate und Zeitfenster in die Projektdatei);
  **Export und Import** als JSON-Datei mit `"format": "sandbox-ai pentest profile"` und `"version": 1`, streng geprüft und nie
  ausgeführt.

```sh
sandbox-ai claude --pentest-profile web-app-standard --pentest-scope '*.example.org,192.0.2.0/24' --pentest-rate 5
sandbox-ai approvals profiles list                                   # die eingebauten Profile und Ihre
sandbox-ai approvals profile LAUF web-app-aggressive --dry-run       # was das Anwenden ändern würde
sandbox-ai approvals profile LAUF pentest-everything                 # jetzt anwenden
sandbox-ai approvals profile LAUF --rate 2 --window 2026-12-12T09:00:00+01:00,   # im Lauf anpassen
sandbox-ai approvals profile LAUF --off                              # entfernen (Ihre eigenen Entscheidungen bleiben)
sandbox-ai claude --preset pentest-lab --preset-value target=192.0.2.10 --preset-value mode=all   # keine Anfragefilterung
sandbox-ai approvals all LAUF on [--scope PATTERNS|all]               # dasselbe im Lauf (off: wieder weg)
sandbox-ai approvals profiles save "Shop-Test" --from-run LAUF       # den Stand des Laufs als eigenes Profil behalten
sandbox-ai approvals profiles save "Shop-Test" --from web-app-standard --set xss=allow --unset sqli   # seine Entscheidungen ändern (ART=WERT; --set und --unset wiederholbar)
sandbox-ai approvals profiles export shop-test shop-test.json && sandbox-ai approvals profiles import shop-test.json
```

In der App öffnet **Freigaben für Sicherheitstests…** auf dem Reiter *Pentest-Profil*: eine Auswahl, **Profil anwenden** (ein
Knopf; der Unterschied steht daneben, nichts anzukreuzen), die Felder für Geltungsbereich, Rate und Zeitfenster mit **Geltungsbereich,
Rate und Zeitfenster ändern**, **Profil entfernen**, **Speichern unter…**, **Exportieren…**, **Importieren…**, **Löschen** und die
Entscheidungen je Host (Ihre und die des Profils). Ein Start nennt ein Profil mit `--pentest-profile NAME` (auch in einer
Projektdatei, einer Vorlage und dem `pentest_profile` Ihrer Voreinstellungen).

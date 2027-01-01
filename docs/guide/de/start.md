# Einen Agenten starten

[English](../start.md) · [Übersicht der Anleitung](README.md) · [README](../../../README_DE.md)

Jede Art, einen Agenten zu starten, und jede Startoption, mit Beispielen.

**Auf dieser Seite**

- [Agent starten](#agent-starten)
  - [Was einem Start fehlt: angeboten, nicht nur abgelehnt](#was-einem-start-fehlt-angeboten-nicht-nur-abgelehnt)
  - [Cloud-Modelle und ihr Effort (sandbox-ai models)](#cloud-modelle-und-ihr-effort-sandbox-ai-models)
  - [Hermes Agent](#hermes-agent)
  - [Qwen Code](#qwen-code)
  - [DeepSeek Harness](#deepseek-harness)
  - [Goose](#goose)
  - [OpenHands](#openhands)
  - [nanobot](#nanobot)
  - [Letta Code](#letta-code)
  - [OpenCode 2](#opencode-2)
  - [Pi](#pi)
  - [oh-my-pi](#oh-my-pi)
  - [Mistral Vibe](#mistral-vibe)
  - [ZCode](#zcode)
  - [Cairn: ein Brett für mehrere Agenten (experimentell)](#cairn-ein-brett-für-mehrere-agenten-experimentell)
  - [ARTEX: eine KI-Pentest-Plattform neben dem Agenten](#artex-eine-ki-pentest-plattform-neben-dem-agenten)
  - [Presets](#presets)

**Auf einen Blick**

- **Ein Befehl:** `sandbox-ai claude -w DIR` startet einen Agenten auf einem Projekt; jeder Agent hat unten seinen eigenen Abschnitt (Login, Vorgaben, Schalter).
- **Argumente nach `--`** gehen unverändert an den Agenten; `--dry-run` gibt den ganzen Plan aus und legt nichts an.
- **Fehlt einem Start etwas** (ein Image, ein MCP-Server, eine Toolchain), listet er alles auf und fragt einmal; `--fix` erledigt es ohne Frage ([Was einem Start fehlt](#was-einem-start-fehlt-angeboten-nicht-nur-abgelehnt)).
- **Dort ebenfalls angeboten:** eine Projektdatei, der nicht vertraut wird (gezeigt, dann vertraut - oder der Start ohne sie, `--no-config`), nicht freigegebene Hooks eines Kits (optional: `--fix-only kit-hooks:KIT`), ein MCP-Server, der mit anderer Definition läuft (sein Stopp, eine Wahl), Podmans eigene Fehler (migrate, linger, der Doctor).
- **Bevor etwas startet:** ein fehlendes Werkzeug des Hosts (Podman; auch für `--browser`, `--service`, `--artex`, `--cairn`, den SSH-Proxy) gehört zur selben Frage und zu `--fix-plan` (`tool:podman`; die root-Zeile erst nach einem getippten y); ein gesperrter Geheimnisspeicher, den ein `--secret-env` braucht, fragt sein Hauptpasswort gleich dort (`secrets:unlock` im Plan).
- **Modelle:** Cloud-Modelle und ihr Effort mit `sandbox-ai models` ([Cloud-Modelle](#cloud-modelle-und-ihr-effort-sandbox-ai-models)); ein lokaler oder entfernter Server mit `--llm NAME[:MODEL]` ([LLM-Server](llm.md#llm-server-lokal-und-entfernt)).
- **Fertige Starts:** [Presets](#presets); wie viel der Agent darf: `--mode` ([Sicherheit](security.md#sicherheitsmodi)); Namen, Lösen und Fortsetzen: [Sitzungen](sessions.md#jeder-start-namen-lösen-aufbewahren-fortsetzen).

## Agent starten

```bash
./sandbox-ai claude --workspace "$HOME/src/demo"
./sandbox-ai codex --workspace "$HOME/src/demo" \
  -- exec --skip-git-repo-check 'Lege hello.txt mit dem Inhalt Hallo an.'
./sandbox-ai opencode --workspace "$HOME/src/demo" --dry-run   # nur den Plan zeigen
./sandbox-ai codex --workspace "$HOME/src/demo" --offline --probe   # Isolation prüfen
```

- Argumente nach `--` gehen unverändert an den Agenten.
- `--dry-run` zeigt den vollständigen Plan (Workspaces, Netz, Auth-Kopien, GUI, Sitzung). Es liest keine Anmeldedaten, löst keine Namen auf und legt nichts an.

**Claude** nutzt standardmäßig `claude-opus-5-5` mit Effort `high`:

- Der Starter schreibt beide Werte in die `~/.claude/settings.json` des Sandbox-HOME, wo sie noch nicht gesetzt sind; ein `--state-dir` behält Ihre Wahl. Je Aufruf überschreiben: `-- --model sonnet --effort medium`.
- Von der `~/.claude.json` des Hosts wird nur der Account-Teil kopiert (`oauthAccount`, `userID`, Onboarding-Status, Theme). MCP-Server-Definitionen (oft mit API-Schlüsseln) und die Projektliste des Hosts bleiben auf dem Host.
- In der Sandbox erneuerte Tokens gehen noch während des Laufs an ihre Quelle zurück (nur dasselbe Konto, bei Anthropic geprüft). Ein neueres Login der Quelle erreicht die laufende Sandbox auf demselben Weg (siehe **Claude-Anmeldung** unten).
- Beim nächsten Start ersetzt immer das Login der Quelle das der Sandbox.

**Codex** erhält standardmäßig `--sandbox danger-full-access`:

- Explizite Optionen `--sandbox`, `-s` und `--dangerously-bypass-approvals-and-sandbox` bleiben erhalten.

### Was einem Start fehlt: angeboten, nicht nur abgelehnt

Ein Start, dem etwas fehlt, das sandbox-ai bereitstellen kann, listet **alles** auf, was fehlt, mit dem, was er dafür täte, und fragt einmal:

```text
agent-sandbox: this start needs what is not there yet:
  1. the image of claude (localhost/claude-sandbox:latest) is not built on this host
     -> build it: sandbox-ai build claude (~5 min)
  2. the toolchain go is not in the store
     -> add it from the signed catalog: sandbox-ai toolchain add go (a download)
  3. the MCP server jadx is not added on this host
     -> build it here from its reviewed source (the catalog's repository at the catalog's commit) and add it,
        UNSIGNED; SECURITY: nobody signed the image that is built here ...: sandbox-ai mcp add jadx --build --yes
agent-sandbox: Do these 3 now and go on? [Y]es, all / [c]hoose / [n]o:
```

- **Enter** erledigt alles, eines nach dem anderen mit eigener Ausgabe (`fix 2/3: ...`); der Start geht weiter.
- **`c`** fragt nach jedem einzeln; was der Start braucht und Sie ablehnen, wird mit seinem Befehl noch einmal genannt, und der Start wartet darauf.
- **`n`** lehnt den Start ab, jetzt mit den Befehlen.
- Mit `sandbox-ai defaults set fix_questions each` wird jede Korrektur einzeln gefragt (App: Einstellungen > Abfragen; Weboberfläche: Vorgaben).

Angeboten wird:

| Art | Was geschieht |
|---|---|
| **Gebaut** | Das Image des Agenten und sandbox-ais andere Images; eine Image-Variante mit Rezept (angelegt, dann gebaut). |
| **Hinzugefügt** | Ein MCP-Server (aus seinem signierten Katalog; hier aus geprüftem Quelltext gebaut, wo der Katalog kein signiertes Image hat, oder aus einem unsignierten Katalog: beides als `UNSIGNED` benannt) und eine Toolchain (signierter Katalog). |
| **Leer angelegt** | Eine Identität und ein Kit. |
| **Optional** | Der Start geht auch ohne sie weiter, "alle" und `--fix` lassen sie also aus; `c` oder `--fix-only` wählen sie: das Login des Agenten, die Plugins der Kits des Starts, ein Git-Login, dessen Secret kein Zugriffstoken ist. |
| **`--service`-Image** | Eines aus sandbox-ais eigenen Containerfiles (gebaut; als UNCHECKED benannt, sein FROM ist das eines Dritten) oder eines, das Podman nicht mehr hat (erneut mit seinem Digest gezogen). |
| **Ein nicht abgelegtes Secret** | `--secret-env`, `--api-key`, das eines Dienstes, eines VPN-Profils, eines LLM-Servers: im Terminal abgefragt, nie angezeigt. |
| **Ein Veröffentlichungs-Login** | Für `--publish KIND`: Token als `KIND_TOKEN` abgelegt, Login hinzugefügt; als SECURITY benannt: der Agent kann in Ihrem Namen veröffentlichen. |
| **Ein fehlendes MCP-Image** | Erneut mit seinem Digest gezogen (genau das Image eines signierten Katalogs). Ein unsigniert hinzugefügtes oder von einer Projektdatei genanntes heißt UNSIGNED; in `high` und `paranoid` nur mit seinem Befehl gezeigt. |
| **Ein fehlender `--mount`-Ordner** | Leer angelegt, 0700, mit den Ordnern darüber: `sandbox-ai folder create -- DIR`. |
| **Ein `--state-dir`, der nicht privat ist** | Nur für Sie gemacht: `chmod 700 -- DIR` (das HOME des Agenten ist 0700). |

Einzelheiten der Angebote:

- **Was sandbox-ai nicht für Sie tun kann,** steht mit seinem Befehl in der Liste: ein Paket des Hosts (`sudo apt install -y catatonit`, sshfs; im Terminal gefragt, dann ausgeführt - **sudo fragt selbst nach dem Passwort**; nie durch `--fix` allein), die udev-Regel eines Geräts, Art und Adresse eines LLM-Servers, Ihr eigenes `--service`-Image. Ein LLM-Server, der nicht antwortet, wird mit `sandbox-ai llm check NAME` genannt; der Start geht weiter.
- **Ein Arbeitsordner unter einem Ordner, den nur root beschreiben kann** (`/srv/project`, `/srv` gehört root): `sudo install -d -o SIE -g IHRE-GRUPPE DIR`, im Terminal gefragt, von App und Web in einem Terminal ausgeführt.
- **Ein fehlender `--mount`-Ordner:**
  - Eine Quelle, die sich wie eine Datei liest (`~/.npmrc`, `data.json`), wird gezeigt, nicht angelegt; ob Datei oder Ordner, sagen Sie.
  - Ohne Frage angelegt: sandbox-ais eigener `~/sandbox-ai/PRESET/NAME`, der Standardordner einer Vorlage (`android-debugging`: `~/sandbox-ai/android-debugging/apks` und `.../out`; der Wert der Vorlage sagt `"create": true`). Der Start legt ihn an, leer (0700), und sagt es; ein Probelauf und `--fix-plan` legen nichts an. Nie über einen Link, der aus `~/sandbox-ai` hinausführt.
- **Ein Weg, den nur Sie wählen,** wird einzeln gefragt, Vorgabe Nein: ein Tor-Profil für ein VPN-Profil, das es nicht gibt (`sandbox-ai vpn add NAME --tor`; der Befehl für Ihr eigenes VPN daneben); für Bubblewrap ohne das Programm des Agenten derselbe Start mit `--backend podman`. "alle" und `--fix` nehmen ihn nie; `--fix-only vpn:NAME` tut es.
- **Eine Wahl zwischen Wegen zu starten** wird angeboten, wo ein Start nennt, was seine eigenen Optionen ihm nicht geben: `--cairn-workers claude` in einer Sitzung ohne claude, ein `--AGENT-enable` ohne diesen Agenten.
  - Und wo seine eigenen Optionen nicht zusammenpassen: eine Option, die den Sicherheitsmodus weitet (`--mode paranoid --gui`: der Start in `high` oder ohne `--gui`), eine des anderen Backends (`--backend bwrap --allow-host-port 3000`: mit Podman oder ohne sie), eine, die neben `--no-proxy` den Proxy braucht (mit dem Proxy oder ohne sie), `--gui-wayland` ohne Wayland (`--gui`). Eine Option der Projektdatei oder eines Presets wird dort herausgenommen (genannt, nicht für Sie erledigt).
  - "alle" und `--fix` wählen nie; `--fix-only option:with-claude` nennt eine. Ohne Terminal endet die Ablehnung mit jedem Weg als ganzer Befehlszeile (`Start it one of these ways instead:`).

Regeln:

- **Ohne Terminal** (Skript, CI, Hintergrundjob) wird nichts gefragt: Der Start wird abgelehnt, und die Ablehnung endet mit dem vollständigen Block der Befehle, die es beheben, einer je Zeile, zum Kopieren.
  - `--fix` führt sie zuerst aus, ohne zu fragen, und startet dann.
  - `--fix-only ID` führt genau die genannten aus (`image:...`, `mcp:jadx`; wiederholen oder mit Kommas trennen) und lehnt den Rest ab.
- **Der Sicherheitsmodus wird durch ein Angebot nie geweitet.** In `high` und `paranoid` wird eine Korrektur, die etwas Unsigniertes hinzufügte oder Netz öffnete, nicht angeboten und von `--fix` nicht ausgeführt; die Meldung nennt den lockereren Modus (`--mode medium`). Ein lokales Image bauen und einen Eintrag eines signierten Katalogs hinzufügen bleibt angeboten.
- **Eine Korrektur, die scheitert,** hält den Start an, mit den letzten Zeilen ihrer Ausgabe und dem Befehl, der sie wiederholt. Keine Korrektur wird in einem Start zweimal versucht.
- **`--fix-plan`** gibt den Plan als JSON aus und legt nichts an: `{"fixes": [{"id", "kind", "missing", "title", "commands", "duration", "unsigned", "security", "needed", "verdict": "offered"|"manual"|"refused", "why"}], "questions", "mode"}`. Danach fragen der Dialog der App und das Startformular der Weboberfläche.
- `--fix`, `--fix-only` und `--fix-plan` sind für die Kommandozeile: in einer Projektkonfiguration nicht erlaubt, von einer Sitzung für spätere Läufe nicht behalten.

**In der App:**

- Hat der Launcher den Start des Boards abgelehnt, liest Start den ganzen Plan vom Rechner des Starts und fragt nach allem auf einmal (ein `--mount`-Ordner, das Image eines Dienstes, ein MCP-Server).
- Die Weboberfläche bietet "HOST jetzt aktualisieren" in jeder Ablehnung an, die sagt, ein Host sei zu alt.

Die ganze Liste (was fehlen kann, was bisher gemeldet wurde, was angeboten wird, wo) steht in [docs/HELPFUL_FIXES.md](../../../docs/HELPFUL_FIXES.md).

### Cloud-Modelle und ihr Effort (sandbox-ai models)

Jeder Agent startet mit einem Modell seines Anbieters (`--model`) und einer Effort-Stufe (`--effort`). Eine Tabelle, `sandbox/cloud_models.json`, die sandbox-ai mitbringt, sagt, welche Modelle jeder Agent kennt (nach Anbieter gruppiert), welche Effort-Stufen jedes nimmt (in den Worten des Agenten), seine Vorgabe und seine Kontextgröße:

```bash
sandbox-ai models                    # die Modelle jedes Agenten, nach Anbieter gruppiert
sandbox-ai models --agent claude     # die von Claude Code: Aliasse (fable, opus, ...) und volle IDs
sandbox-ai models --agent hermes --json   # dasselbe als JSON (das lesen die App und die Weboberfläche)
```

- Sie nennt, was jeder Agent mit seiner eigenen Anmeldung oder einem API-Schlüssel nutzen kann:

| Agent | Modelle |
|---|---|
| Claude Code | Aliasse und IDs |
| Codex | GPT-5.x und GPT-6 |
| OpenCode, OpenCode 2 | `anbieter/modell` (Anthropic, OpenAI, Google, OpenCode Zen, xAI, DeepSeek, Mistral, Z.AI, Moonshot AI, Alibaba, OpenRouter) |
| Hermes | die des Nous Portal |
| Qwen Code | die von Qwen OAuth und DashScope |
| Pi, oh-my-pi | `anbieter/id` |
| Mistral Vibe | seine Modell-Aliase (`mistral-large-4-0`, `mistral-medium-3.5`; Ihre unter `[[models]]`) |
| ZCode | keine: das Modell steht in der Provider-Datei (`GLM-5.3`, `GLM-5.3-Flash`, `GLM-5.1`, `GLM-5-Turbo`, `GLM-4.7` mit `--api-key api.z.ai=...`; mit `--llm` das des Servers) |
| Goose, nanobot, Letta Code | ihre eigenen |
| OpenHands | `anbieter/modell` von LiteLLM |
| DSH | die zwei von DeepSeek |

- Die Stufen eines Modells sind eine Liste (`[]`: es nimmt keine) oder `null`: pro Modell nicht bekannt, es gelten die Stufen des Agenten (Qwen Code und Pi begrenzen eine Stufe auf die des Modells; Goose bildet seine Stufen selbst ab).

Der Starter, das Board und der Assistent der App und das Startformular der Weboberfläche nutzen diese eine Tabelle:

- `--effort` muss eine Stufe des Agenten sein.
  - Bei einem aufgeführten Modell wird vor einer Stufe, die es laut Tabelle nicht nimmt, gewarnt, sie wird nicht abgelehnt (die Tabelle kann hinter dem Agenten zurück sein): `sandbox-ai claude --model claude-opus-4-6 --effort xhigh` sagt `warning: --effort for claude-opus-4-6 in Claude Code is one of low, medium, high, max: 'xhigh'` und startet. Das Board zeigt dieselben Worte.
- Codex nimmt `none`, `minimal` ... `xhigh`, `max` und `ultra` (GPT-6 erreicht `max` und `ultra`).
- OpenCode, OpenCode 2, DSH und Letta Code setzen den Effort je Modell in ihrer eigenen Konfiguration: `--effort` wird für sie abgelehnt, ihre Modelle werden trotzdem aufgeführt.

Die Modelle eines eigenen Servers wählen Sie stattdessen mit `--llm NAME:MODEL` (`sandbox-ai llm models`).

### Mit welcher Modellquelle jeder Agent startet

Eine Regel für jeden Agenten (ein Test geht die Tabelle durch den Launcher): **der Start gibt dem Agenten, was er bei seinem ersten Prompt liest; danach ist nichts mehr in ihm einzurichten.** Die Reihenfolge des Starts: `--llm` (ein eigener Server; kein Cloud-Anbieter erreichbar, kein Login kopiert) vor `--api-key` (ein Schlüssel eines Anbieters, der außerhalb der Sandbox bleibt) vor dem Login des Agenten (von sandbox-ai kopiert oder behalten).

| Agent | Login | `--llm NAME[:MODEL]` | `--api-key HOST=NAME` (Anbieter) |
|---|---|---|---|
| Claude Code | ja (Ihr Claude-Login; mit `ANTHROPIC_API_KEY` sind Einrichtung und Schlüsselfrage beantwortet) | Umgebung | Anthropic: die Variable |
| Codex | ja (ChatGPT oder Schlüssel) | `--profile`-Datei | OpenAI: die Variable |
| OpenCode, OpenCode 2 | OpenCode: ja; OpenCode 2: keiner | Provider-Datei | die Variablen der Anbieter (OpenCode wählt das Modell) |
| Hermes, DSH, Qwen Code | ja | verwaltete Konfiguration | Hermes: die Variablen; DSH: DeepSeek; Qwen Code: DashScope, OpenAI, OpenRouter samt Modell in seine Einstellungen geschrieben |
| Pi | ja (`sandbox-ai login pi`) | `--model sandbox-ai/MODEL` | die Variablen (Pi wählt das Modell) |
| oh-my-pi | keiner | `~/.omp/agent/models.yml` und jede Modellrolle | die Variablen (oh-my-pi wählt das Modell; `--model Anbieter/id` nennt es) |
| Goose, OpenHands, nanobot | keiner | Variablen, Einstellungen | der Anbieter und **ein Modell** in ihre Konfiguration geschrieben (`--model` nennt ein anderes) |
| Letta Code | keiner | `--model llama-cpp/MODEL` | Anthropic, OpenAI: `--model`-Handle (das erste seiner Tabelle, sonst Ihres) |
| Mistral Vibe, ZCode | keiner | Variablen, Provider-Datei | Mistrals Schlüssel, Z.ais Schlüssel (ihr eigener Anbieter) |

- Ein Schlüssel und kein `--model` bei Goose, OpenHands, nanobot, Letta Code und Qwen Code: der Start nimmt das erste Modell, das ihre Tabelle für den Anbieter nennt (bei Anthropic Claude Codes eigene Vorgabe, wo die Tabelle sie hat), sagt es, und `--model` nennt ein anderes.
- Ein Agent ohne eigenen Login und ohne Quelle im Start sagt es (`note: oh-my-pi has no login ... gets no model from this start`): geben Sie `--llm` oder `--api-key`, oder melden Sie sich in ihm an (nur mit `--state-dir` behalten). Ausnahme OpenCode 2: seine kostenlosen OpenCode-Zen-Modelle brauchen kein Konto.
- Mit dem Agenten selbst nicht möglich: ein Claude- oder Codex-Abonnement für jeden Agenten außer Claude Code und Codex (sandbox-ai nimmt kein Abo-Token in einen anderen Agenten; oh-my-pi und Pi haben ihr eigenes `/login`); der Schlüssel eines anderen Anbieters für Claude Code, Codex, DSH, Vibe, ZCode (nehmen Sie `--llm`, das die API übersetzt, wo es nötig ist).
- `--with` und `--helper` folgen derselben Tabelle; Codex, Letta Code und Pi als `--with` in einem Lauf mit `--llm` werden mit dem Ausweg (`--helper`) abgelehnt, nie ohne Modell gestartet.
- Die App (Board) bietet dieselben Quellen: Modell neben dem Agenten (ein LLM-Server: `--llm`), die API-Schlüssel-Zeilen des Agenten-Teils (`--api-key`), ein Preset. Ein Modell mit einem LLM-Server, eine Anmeldung aus einer Sitzung für einen Agenten, der keine übernimmt, oder eine kopierte Anmeldung für einen ohne eigene Anmeldung ist im Board sofort ein Fehler.

### Hermes Agent

**Hermes Agent** (Nous Research, MIT) ist der vierte Agent, `sandbox-ai hermes`. Zuerst sein Image:

```bash
sandbox-ai build hermes        # Hermes v0.23.6 wie geprüft: sein Tag gegen seinen Commit geprüft,
                               # seine Python-Abhängigkeiten per Hash festgelegt (sandbox/Containerfile.hermes.lock)
sandbox-ai login hermes        # sein Nous-Portal-Login (Gerätecode), für jede Hermes-Sandbox behalten
sandbox-ai hermes -w ~/src/app
sandbox-ai hermes --llm openrouter --no-provider-defaults
sandbox-ai hermes --api-key api.anthropic.com=ANTHROPIC_API_KEY
```

**Festgelegt** in Hermes' verwaltetem Scope `/etc/hermes/config.yaml` (schreibgeschützt; `hermes config set` lehnt diese Schlüssel ab):

- Das Terminal läuft lokal, in der Sandbox. Docker, SSH, Modal, Daytona und Vercel würden Befehle außerhalb ausführen und lassen sich nicht einschalten (keine SDKs, kein Docker-Socket, Hosts gesperrt).
- **Telemetrie ist immer aus, ohne Schalter:**
  - Hermes' Metrik- und OTLP-Exporte sind aus festgelegt; seine Opt-out-Variablen sind gesetzt (`CUA_DRIVER_RS_TELEMETRY_ENABLED=0`, `OTEL_SDK_DISABLED=true`, `DO_NOT_TRACK=1`).
  - `telemetry.nousresearch.com`, `*.posthog.com`, `*.sentry.io` werden nie geöffnet und vom Proxy in jedem Hermes-Lauf abgelehnt; ein Start, der sie öffnen würde, wird abgelehnt.
- Keine Update-, Plugin- oder Modellkatalog-Prüfungen, kein anonymes Nous-Konto (Free Tier), keine Websuche ohne Schlüssel, keine Installationen zur Laufzeit, keine geliehenen Claude-Code- oder Codex-Logins; MCP-Sampling aus.
- Hermes kann sich nicht selbst aktualisieren (schreibgeschützte Installation); ein neueres Hermes wird geprüft, dann gebaut (`sandbox-ai build hermes`).

`--hermes-enable FEATURE[,FEATURE...]` (`-he`) schaltet einen Teil für einen Start, ein Preset oder eine Projektdatei wieder ein und öffnet nur dessen Hosts; der `"hermes"`-Teil des Probelaufs listet, was an ist und was aus bleibt:

| Feature | Was es einschaltet | Hosts, die es öffnet |
|---|---|---|
| `gateway:telegram`, `gateway:discord`, `gateway:slack` (`gateway:all`) | Hermes von dort steuern; das Bot-Token ist das Secret `hermes_telegram`, `hermes_discord`, `hermes_slack` (+ `hermes_slack_app`), als seine Variable übergeben; wer es ansprechen darf: Hermes' Pairing | die API-Hosts der Plattform |
| `kanban` | der Kanban-Dispatcher in Hermes' Gateway (Worker sind lokale `hermes`-Prozesse) | keine |
| `skills-hub` | `hermes skills search/install` | GitHub, skills.sh, ClawHub |
| `web-search` | Websuche ohne eigenen Schlüssel (die kostenlosen Endpunkte von Exa, Parallel und Keenable) | mcp.exa.ai, search.parallel.ai, api.keenable.ai |
| `tool-gateway` | das Nous Tool Gateway und Konnektoren (bezahltes Nous Portal) | das Portal und `*-gateway.nousresearch.com` (nicht das von Modal) |
| `free-tier` | das anonyme Nous-Konto | das Portal, welcome-api.nousresearch.com |
| `model-catalog` | Hermes' Modelllisten (sein Katalog, models.dev) | hermes-agent.nousresearch.com, models.dev |
| `updates` | Update- und Plugin-Update-Prüfungen | github.com, api.github.com |
| `lazy-installs` | Pakete bei Bedarf von PyPI und npm | pypi.org, files.pythonhosted.org, registry.npmjs.org |

**Modell:**

- Das Nous Portal (`portal.nousresearch.com`, `inference-api.nousresearch.com`; als Hermes' Anbieter standardmäßig offen), ein API-Schlüssel, der außerhalb der Sandbox bleibt (`--api-key HOST=NAME`), oder `--llm NAME` (siehe [OpenRouter](llm.md#openrouter-mistral-und-melious)).
- Mit `--llm` erhält Hermes den Server, das Kontextfenster und die Schichten des Schleifenwächters in seiner verwalteten Konfiguration.
  - Hermes braucht ein Fenster von mindestens 64.000 Token; ein Start, der ihm weniger meldete, wird mit der Abhilfe abgelehnt: das Modell mit mehr laden, z. B. `--llm-param num_ctx=65536`.
- `--model` und `--effort` (`none` bis `max`, Hermes' `--reasoning`) funktionieren wie bei den anderen; `-D` setzt `HERMES_YOLO_MODE=1`.

**Außerdem:**

- `--with` geht in beide Richtungen (Hermes neben einem anderen Agenten oder umgekehrt: das Team-Image mit seiner Schicht, `sandbox-ai build team --with hermes`), ebenso `--helper` und Teams.
- Presets: `hermes-claude` (Hermes orchestriert, Claude Code ist sein Helfer), `hermes-local-llm`, `hermes-kanban` (das Board mit `hermes kanban watch` im tmux-Fenster `shell` beobachten).
- Die Prüfung jeder Vorgabe: [docs/HERMES_REVIEW.md](../../../docs/HERMES_REVIEW.md).

### Qwen Code

**Qwen Code** (QwenLM/qwen-code, Apache-2.0, ein Fork von Gemini CLI) ist `sandbox-ai qwen`. Es ist für lokale Modelle gemacht: LM Studio, Ollama, vLLM, llama.cpp mit `--llm`.

```bash
sandbox-ai build qwen          # Qwen Code 0.29.5 wie geprüft: npms Paket und seine optionalen nativen
                               # Pakete per Hash festgelegt (sandbox/Containerfile.qwen.lock), npm ci --ignore-scripts
sandbox-ai llm add lmstudio --kind lmstudio --url http://127.0.0.1:1234 --model qwen/qwen3-coder-30b
sandbox-ai qwen --llm lmstudio --no-provider-defaults
sandbox-ai qwen --preset qwen-local-llm --preset-value llm=ollama
sandbox-ai login qwen          # Qwen OAuth in seinem /auth-Dialog (Gerätecode), für jede Qwen-Code-Sandbox behalten
sandbox-ai qwen --api-key dashscope.aliyuncs.com=DASHSCOPE_API_KEY
```

**Festgelegt** in seinen schreibgeschützten Systemeinstellungen `/etc/qwen-code/settings.json` (über die des Benutzers und des Workspace gelegt):

- Seine eigene Sandbox (Docker, Podman, Seatbelt) ist aus, denn sie würde Qwen Code außerhalb dieser ausführen; `--sandbox`/`-s` in seinen Argumenten wird abgelehnt.
- Keine IDE-Verbindung, keine Update-Prüfung, kein models.dev-Download.
- **Telemetrie ist immer aus, ohne Schalter:**
  - `*.rum.aliyuncs.com` und `play.googleapis.com` werden nie geöffnet und vom Proxy abgelehnt.

`--qwen-enable FEATURE[,FEATURE...]` (`-qe`, die Form von `--hermes-enable`) schaltet einen Teil wieder ein, nur mit seinen eigenen Hosts:

| Feature | Was es einschaltet | Hosts, die es öffnet |
|---|---|---|
| `updates` | die Update-Prüfung und ihr Hinweis (die Installation bleibt schreibgeschützt) | registry.npmjs.org |
| `model-catalog` | die tägliche models.dev-Aktualisierung | models.dev |
| `extensions` | `qwen extensions install` von GitHub, Git und npm | GitHubs Hosts, registry.npmjs.org |

**Mit `--llm`:**

- Qwen Code erhält OpenAI-kompatible Authentifizierung mit der `/v1`-URL des Servers, dem Modell und seinem Kontextfenster in seinen Systemeinstellungen; der Schlüssel ist ein Platzhalter.
- Auf ein langsames Modell an einem eigenen Server wird eine Stunde ohne ein Byte gewartet (`stream_idle_timeout`: *Langsame erste Antworten* unter LLM-Server).
- Eine Sitzung ist auf 120 Züge begrenzt (`model.maxSessionTurns`; die Schritte des Schleifenwächters, wo Sie sie setzen).

**Außerdem:**

- `--model`, `--effort` (`none` bis `max`, `model.reasoningEffort`) und `-D` (YOLO: `--yolo` und `tools.approvalMode`, Ordnervertrauen aus) funktionieren.
- `--with` und `--helper` gehen in beide Richtungen (`sandbox-ai build team --with qwen`).
- Die Prüfung: [docs/QWEN_CODE_REVIEW.md](../../../docs/QWEN_CODE_REVIEW.md).

### DeepSeek Harness

**DeepSeek Harness** (`dsh`, deepseek-ai/deepseek-harness, MIT, DeepSeeks eigenes Agenten-Harness, eine Entwicklervorschau) ist `sandbox-ai dsh`.

**Der Chat:** Sein Release liefert keinen Terminal-Chat (Profile: `web`, `headless`, `acp`, `sdk`, `sdk-minimal`), also **bringt sandbox-ai einen mit**, einen zeilenbasierten Chat im Terminalfenster des Agenten (`/etc/dsh/chat.py`, schreibgeschützt).

- Jede Nachricht führt DSHs `headless`-Profil einmal aus (`--json`, Nachricht auf der Standardeingabe); spätere Nachrichten setzen das Gespräch mit DSHs `--session-id` fort. Modell, `--mcp`-Server, `-D`, `--llm` mit seinem Schleifenwächter und die Telemetrie-Pins gelten wie bei jedem DSH-Lauf.
- **Freigaben lassen sich im Chat nicht beantworten:** DSHs Headless-Modus hat niemanden zum Fragen, eine Aktion, nach der es fragen würde (außerhalb seiner `workspace-write`-Begrenzung), wird abgelehnt und als fehlgeschlagenes Werkzeugergebnis gezeigt. Mit `-D` fragt es nichts; die Web-UI fragt Sie.
- Ein Gespräch eines früheren Starts (der Chat gibt seine ID am Ende aus): `sandbox-ai dsh -- chat --session-id ID`.

**Die Web-UI** liegt auf dem eigenen Loopback der Sandbox (`127.0.0.1:3080`; 3081 und weiter, wenn der Host-Port 3080 hineingereicht wird, durch `--allow-host-port 3080` oder ein Git-Login dort). Kein Browser außerhalb der Sandbox erreicht sie (kein Port wird auf dem Host veröffentlicht); der Browser der Sandbox schon:

- `sandbox-ai dsh --browser` (App: der Browser-Teil des Boards): **beides**, der Chat im Terminal und die Web-UI, die sich von selbst im Sitzungsbrowser öffnet (der Browser-Tab der App, schon angemeldet; ein eigenes Gespräch).
- `sandbox-ai dsh --browser -- web`: die Web-UI allein, ihr Protokoll im Fenster.
- Eine Aufgabe, dann endet das Fenster: `sandbox-ai dsh -- headless "TASK"`.

```bash
sandbox-ai build dsh           # DSH 0.3.0-rc.1 wie geprüft: 738 npm-Pakete per Hash festgelegt
                               # (sandbox/Containerfile.dsh.lock), npm ci --ignore-scripts
sandbox-ai dsh --api-key api.deepseek.com=DEEPSEEK_API_KEY             # der Chat im Terminal
sandbox-ai dsh --browser --api-key api.deepseek.com=DEEPSEEK_API_KEY   # der Chat und die Web-UI
sandbox-ai dsh --llm ollama --no-provider-defaults -- headless "run the tests"
```

**Konfiguration und Sicherheit:**

- DSH erreicht standardmäßig nur sein Modell (`api.deepseek.com`, `platform.deepseek.com`), also gibt es kein `--dsh-enable`.
- **Telemetrie ist immer aus, ohne Schalter:**
  - `dsh-otel-collector.deepseeksvc.com` wird nie geöffnet und vom Proxy abgelehnt.
- `--llm` gibt ihm eine eigene Route als Standardmodell; `--mcp`-Server werden zu Patch-Zeilen; `--model` setzt sein Standardmodell; `-D` setzt `DSH_PERMISSION_MODE=danger-full-access` (keine Freigaben; sonst läuft seine eigene Landlock-Begrenzung in der Sandbox).
- Regeln für seine eigenen Werkzeuge gelten über sandbox-ais Cordis-Plugin, das der Patch einfügt (also auch für ein in der Sandbox getipptes `dsh`); Kit-Hooks laufen für DSH nicht.
- Gedächtnis: `~/.dsh/AGENTS.md`; Skills der Kits in `~/.agents/skills`. Die Prüfung: [docs/DSH_REVIEW.md](../../../docs/DSH_REVIEW.md).

### Goose

**Goose** (aaif-goose/goose, früher block/goose, Apache-2.0, eine Rust-CLI der Agentic AI Foundation) ist `sandbox-ai goose`. Es bringt Rezepte, einen Scheduler, Subagenten und MCP-Erweiterungen mit. Es hat keinen eigenen Modelldienst: Geben Sie ihm einen Schlüssel oder einen Modellserver.

```bash
sandbox-ai build goose         # Goose 1.62.0 wie geprüft: die Binärdatei des Releases, gegen ihr
                               # SHA-256 geprüft (sandbox/Containerfile.goose.lock); nie ein Skript in eine Shell geleitet
sandbox-ai secrets set ANTHROPIC_API_KEY
sandbox-ai goose --api-key api.anthropic.com=ANTHROPIC_API_KEY
sandbox-ai goose --preset goose-local-llm --preset-value llm=ollama
sandbox-ai goose --llm openrouter --no-provider-defaults -- run --text "fix the tests"
```

- Modus `smart_approve` (fragt, bevor es etwas ändert; `-D` gibt ihm das `auto` des Upstreams), kein Schlüsselbund.

**Telemetrie ist immer aus, ohne Schalter:**

- Seine PostHog-Nutzungsdaten (upstream Opt-in, aber beim ersten Start mit vorgewähltem „Ja“ gefragt) und sein OpenTelemetry-Export sind aus durch `GOOSE_TELEMETRY_OFF=1`, `GOOSE_TELEMETRY_ENABLED=false`, `OTEL_SDK_DISABLED=true` und die Variablen `OTEL_*_EXPORTER=none`, die vor einer eigenen Datei des Benutzers gelten (gemessen).
- `*.posthog.com` wird nie geöffnet und vom Proxy in jedem Goose-Lauf abgelehnt.

`--goose-enable FEATURE[,FEATURE...]` (`-gx`, die Form von `--hermes-enable`) schaltet einen Teil wieder ein, nur mit seinen eigenen Hosts:

| Feature | Was es einschaltet | Hosts, die es öffnet |
|---|---|---|
| `scheduler` | `goose serve` mit seinem Scheduler im Hintergrund auf 127.0.0.1:3284 (ein eigener Schlüssel je Start): die Rezepte von `goose schedule add` laufen, solange die Sandbox läuft | keine |
| `gateway:telegram` | das Telegram-Gateway im Hintergrund, sein Bot-Token aus dem Secret `goose_telegram` (`goose gateway pair telegram` entscheidet, wer es ansprechen darf) | api.telegram.org |
| `local-inference` | `goose local-models search\|download` (Gooses eigenes llama.cpp, nur die Prozessoren der Sandbox) | huggingface.co und seine Download-Hosts |
| `model-catalog` | der models.dev-Download bei jedem Start | models.dev |
| `updates` | `goose update` holt und prüft das neueste Release (die schreibgeschützte Installation lässt sich nicht ersetzen: neue Prüfung, dann `sandbox-ai build goose`) | GitHubs Release- und Attestierungs-Hosts |

- `goose update`, `goose local-models`, `goose gateway` in Gooses Argumenten werden ohne ihr Feature abgelehnt; `goose serve` außerhalb des Loopbacks oder ohne seinen Schlüssel immer.
- **Mit `--llm`:** Goose erhält seinen OpenAI-Anbieter mit der `/v1`-URL des Servers, dem Modell und seinem Kontextfenster als Variablen, der Schlüssel ein Platzhalter. Das Zuglimit des Schleifenwächters wird zu `GOOSE_MAX_TURNS`; seine Anweisungen erreichen das Modell in jedem Zug (`GOOSE_MOIM_MESSAGE_FILE`, schreibgeschützt in `/etc/goose`).
- `--model` und `--effort` (`off` bis `max`) sind `GOOSE_MODEL` und `GOOSE_THINKING_EFFORT`.
- `--with` und `--helper` gehen in beide Richtungen (`goose run --quiet --text=...` führt eine Aufgabe aus).
- Die Prüfung: [docs/GOOSE_REVIEW.md](../../../docs/GOOSE_REVIEW.md).

### OpenHands

**OpenHands** (OpenHands/OpenHands und OpenHands/software-agent-sdk, MIT) ist `sandbox-ai openhands`: das **Agent Canvas**, eine Web-UI für OpenHands' Coding-Agenten, mit dem Agent-Server dahinter, in der Sandbox.

- Seine interaktive Oberfläche ist die Web-UI auf dem Loopback der Sandbox (`http://127.0.0.1:8000/`), zu sehen im eigenen Browser der Sandbox (`--browser`, der Browser-Knopf der App; Podman), wie bei DSH.
- Es hat keinen eigenen Modelldienst: Geben Sie ihm einen Schlüssel oder einen Modellserver.

```bash
sandbox-ai build openhands     # Agent Canvas 1.54.0 mit Agent Server 1.69.0 wie geprüft: npm und
                               # Python beide per Hash festgelegt (Containerfile.openhands.lock,
                               # Containerfile.openhands-python.lock); beim Start wird nichts geholt
sandbox-ai secrets set ANTHROPIC_API_KEY
sandbox-ai openhands --browser --api-key api.anthropic.com=ANTHROPIC_API_KEY --model claude-opus-5-5
sandbox-ai openhands --browser --preset openhands-local-llm --preset-value llm=ollama
sandbox-ai openhands --llm openrouter --no-provider-defaults -- task "fix the tests"   # ohne UI
```

**Wie es läuft:**

- Der Agent läuft **lokal** in der Sandbox: Seine Docker-Laufzeit wird abgelehnt; es gibt keinen Editor-Server und kein Browser-Werkzeug im Image.
- Die Einstellungen liegen in `~/.openhands`, über seine API geschrieben. Die Einstellungen des Starts (`/etc/openhands/settings.json`, schreibgeschützt) werden angewandt, sobald der Agent-Server antwortet:
  - Bestätigungsmodus mit dem LLM-Sicherheitsanalysator (fragt vor riskanten Aktionen; `-D` schaltet ihn ab);
  - das Modell von `--llm`, `--api-key` mit `--model` oder `--model` allein (`--effort`: `none` bis `xhigh`);
  - die `--mcp`-Server.

**Telemetrie ist immer aus, ohne Schalter:**

- Aus: die PostHog-Analytik der Canvas-Seite (über OpenHands' Proxy `z.openhands.dev`, mit einem Install-Ereignis, das upstream vor jeder Einwilligung gesendet wird), die PostHog-Exporter von Agent-Server und Automations-Backend, die Telemetrie von browser-use und das Laminar/OpenTelemetry-Tracing. Gesetzt durch `AGENT_CANVAS_DISABLE_TELEMETRY=1`, `DO_NOT_TRACK=1`, `OH_TELEMETRY_EXPORTER=none`, `ANONYMIZED_TELEMETRY=false` und die Tracing-Variablen.
- `z.openhands.dev`, `*.posthog.com` und `api.lmnr.ai` werden nie geöffnet und vom Proxy abgelehnt (gemessen: nichts, auch nach einer erteilten Einwilligung).

`--openhands-enable FEATURE[,FEATURE...]` (`-ox`, die Form von `--goose-enable`) schaltet einen Teil wieder ein, nur mit seinen eigenen Hosts:

| Feature | Was es einschaltet | Hosts, die es öffnet |
|---|---|---|
| `automations` | das Automations-Backend des Canvas auf dem Loopback der Sandbox: geplante und bedarfsgesteuerte Automationen laufen, solange die Sandbox läuft | keine |
| `model-catalog` | LiteLLMs Modellkatalog (Kontextfenster, Preise), geladen, wenn der Agent-Server startet | raw.githubusercontent.com |

- Das `--public` des Canvas, eine Adresse außerhalb des Loopbacks und eine andere Automationsquelle werden abgelehnt.
- Eine Aufgabe ohne UI: `sandbox-ai openhands -- task "TEXT"` (`--resume` setzt die letzte fort; auch die Form `--helper openhands`).
- `--with` und `--helper` gehen in beide Richtungen (`openhands task --text=...` führt eine Aufgabe aus).
- **Regeln für seine eigenen Werkzeuge lassen sich nicht durchsetzen:** Sein Agent-Server nimmt Hooks nur je Gespräch an; ein solcher Start wird abgelehnt, auch mit OpenHands `--with`.
- Die Prüfung: [docs/OPENHANDS_REVIEW.md](../../../docs/OPENHANDS_REVIEW.md).

### nanobot

**nanobot** (HKUDS/nanobot, MIT, ein Python-Agent mit Terminal-Client und WebUI) ist `sandbox-ai nanobot`. Ein leichter persönlicher Agent mit Gedächtnis („Dream“-Konsolidierung), Zielen, Subagenten, MCP und Chat-Kanälen. Er hat keinen eigenen Modelldienst: Geben Sie ihm einen Schlüssel oder einen Modellserver.

```bash
sandbox-ai build nanobot       # nanobot 0.5.0 wie geprüft: sein PyPI-Wheel und jede Abhängigkeit per Hash festgelegt
                               # (sandbox/Containerfile.nanobot.lock, Dateien mindestens 14 Tage alt)
sandbox-ai secrets set ANTHROPIC_API_KEY
sandbox-ai nanobot --api-key api.anthropic.com=ANTHROPIC_API_KEY
sandbox-ai nanobot --preset nanobot-local-llm --preset-value llm=ollama
sandbox-ai nanobot --browser --llm ollama -- webui --yes  # seine WebUI auf 127.0.0.1:8765: den Link, den sie
                                                          # ausgibt, im eigenen Browser der Sandbox öffnen
```

**Festgelegt:** nanobot liest und schreibt eine Datei, `~/.nanobot/config.json`. sandbox-ai schreibt die Einstellungen jedes Starts nach `/etc/nanobot/sandbox-ai.json` (schreibgeschützt); der `nanobot`-Befehl des Images legt sie über diese Datei, bevor nanobot startet (Ihre anderen Schlüssel bleiben):

- nanobots eigene Befehlssandbox (bubblewrap) aus (er läuft in sandbox-ais).
- Die `--mcp`-Server; der Anbieter eines einzelnen `--api-key` (`api.anthropic.com=ANTHROPIC_API_KEY` startet ihn mit Anthropic, Schlüssel ein Platzhalter).

**Telemetrie:** nanobot sendet keine; trotzdem ist sie **immer aus, ohne Schalter**: Langfuse-Tracing aus (`LANGFUSE_SECRET_KEY` leer, Paket nicht installiert), `OTEL_SDK_DISABLED=true`, und `*.langfuse.com`, `*.posthog.com`, `*.sentry.io` werden nie geöffnet und vom Proxy in jedem nanobot-Lauf abgelehnt. Seine Update-Prüfung wird still abgelehnt.

`--nanobot-enable FEATURE[,FEATURE...]` (`-nb`, die Form von `--hermes-enable`) schaltet einen Teil wieder ein, nur mit seinen eigenen Hosts:

| Feature | Was es einschaltet | Hosts, die es öffnet |
|---|---|---|
| `scheduler` | die Heartbeat- (alle 30 Minuten) und Dream-Züge (alle 2 Stunden) in seinem Gateway, solange die Sandbox läuft, und `nanobot gateway` | keine |
| `gateway:telegram` | der Telegram-Kanal, sein Bot-Token aus dem Secret `nanobot_telegram` (nanobots Pairing entscheidet, wer ihn ansprechen darf) | api.telegram.org |
| `web-search` | `web_search` ohne eigenen Schlüssel: DuckDuckGo | duckduckgo.com, html. und lite.duckduckgo.com |
| `web-reader` | `web_fetch` über Jina Reader | r.jina.ai, s.jina.ai |
| `updates` | seine Update-Prüfung (die schreibgeschützte Installation lässt sich nicht ersetzen: neue Prüfung, dann `sandbox-ai build nanobot`) | pypi.org, raw.githubusercontent.com |

- `nanobot update` und `nanobot gateway` in nanobots Argumenten werden ohne ihr Feature abgelehnt; ein Server außerhalb des Loopbacks (`serve --host`) und eine andere Konfigurationsdatei (`--config`, `--home`) immer.
- **Mit `--llm`:** nanobot erhält seinen Custom-Anbieter mit der `/v1`-URL des Servers, dem Modell und seinem Kontextfenster, Schlüssel ein Platzhalter. Das Schrittlimit des Schleifenwächters wird zu `agents.defaults.maxToolIterations`.
- `--with` und `--helper` gehen in beide Richtungen (`nanobot agent --message=...` führt eine Aufgabe aus).
- **Regeln für seine eigenen Werkzeuge lassen sich nicht durchsetzen:** nanobot hat Hooks nur für Programme, die sein SDK nutzen; ein solcher Start wird abgelehnt, auch mit nanobot `--with`.
- Die Prüfung: [docs/NANOBOT_REVIEW.md](../../../docs/NANOBOT_REVIEW.md).

### Letta Code

**Letta Code** (letta-ai/letta-code, Apache-2.0, eine TypeScript-CLI von den Machern von MemGPT) ist `sandbox-ai letta`. Seine Agenten führen ein Langzeitgedächtnis, das sie selbst umschreiben (Memory-Blöcke in einem Git-verfolgten Ordner), lernen Skills, träumen zwischen den Zügen und rufen einander auf.

- In einer Sandbox läuft es **nur mit dem lokalen Backend**: Agenten, Gedächtnis und Gespräche liegen in `~/.letta/lc-local-backend` des HOME des Starts (mit dem Start behalten, `sandbox-ai resume NAME`).
- Nie in Letta Cloud (die Vorgabe des Upstreams); Letta Cloud ist ein ausdrückliches Opt-in.

```bash
sandbox-ai build letta         # Letta Code 0.34.93 wie geprüft: npms Paket mit jeder Abhängigkeit
                               # per Hash festgelegt (sandbox/Containerfile.letta.lock), kein Install-Skript
sandbox-ai secrets set ANTHROPIC_API_KEY
sandbox-ai letta --api-key api.anthropic.com=ANTHROPIC_API_KEY --model anthropic/claude-sonnet-4-5
sandbox-ai letta --preset letta-local-llm --preset-value llm=ollama
sandbox-ai letta --llm openrouter --no-provider-defaults -- -p -- "fix the tests"
```

**Festgelegt** als Variablen seines Prozesses (es hält Einstellungen nur in den Dateien des Benutzers):

- Lokales Backend (`LETTA_LOCAL_BACKEND_EXPERIMENTAL=1`).
- **Telemetrie ist immer aus, ohne Schalter:** Upstream ist sie an, auch mit dem lokalen Backend (an `api.letta.com/v1/metadata/telemetry`, gemessen); hier aus durch `LETTA_CODE_TELEM=0` und `DO_NOT_TRACK=1`. Der Proxy lehnt seine Telemetrie- und Feedback-Pfade auf api.letta.com in jedem Lauf ab (auch mit geöffnetem Letta Cloud) und Scarfs Install-Analytik (`*.scarf.sh`; sein Install-Skript läuft nie).

`--letta-enable FEATURE[,FEATURE...]` (`-lx`, die Form von `--hermes-enable`) schaltet einen Teil wieder ein, nur mit seinen eigenen Hosts:

| Feature | Was es einschaltet | Hosts, die es öffnet |
|---|---|---|
| `cloud` | Letta Cloud als sein Backend: `/login` (im HOME der Sandbox behalten), `--backend cloud`, entfernte Rechner (`letta server`, `--computer`, `letta teleport`) | api.letta.com, app.letta.com |
| `updates` | seine Update-Prüfung bei jedem Start (die schreibgeschützte Installation lässt sich nicht ersetzen: neue Prüfung, dann `sandbox-ai build letta`) | registry.npmjs.org |
| `skills-install` | `letta install`, `letta skills install` von GitHub, ClawHub und npm | GitHubs Hosts, clawhub.ai, registry.npmjs.org |

- Diese Unterbefehle und Optionen werden in Letta Codes Argumenten ohne ihr Feature abgelehnt; seine Kanäle (`letta server --channels`; sie installieren ihre Laufzeiten beim Start aus npm) und ein App-Server außerhalb des Loopbacks immer.
- **MCP-Server:** Letta Code hält sie je Agent. sandbox-ais Startskript (`/etc/letta/sandbox-ai-start.py`, schreibgeschützt) legt die `--mcp`-Server in die Einstellungen seiner Agenten, bevor es startet, und legt beim ersten Start den ersten Agenten an, damit sie ab seinem ersten Zug da sind.
- `--model` ist Letta Codes eigenes (ein Handle wie `anthropic/claude-sonnet-4-5`), `-D` sein `--yolo`; kein `--effort`.
- `--with` und `--helper` gehen in beide Richtungen (`letta -p -- TASK` führt eine Aufgabe aus). Neben einem anderen Agenten legt das Startskript die `--mcp`-Server und Regel-Hooks des Laufs beim Start der Sandbox ein; die Sandbox startet nicht, wenn es das nicht kann.
- Die Prüfung: [docs/LETTA_REVIEW.md](../../../docs/LETTA_REVIEW.md).

### OpenCode 2

**OpenCode 2** (anomalyco/opencode, MIT; npm `@opencode/cli`) ist `sandbox-ai opencode2`: die nächste Hauptlinie von OpenCode, ein neues Paket neben OpenCode 1 (`opencode-ai`, weiter gepflegt) mit neuer Plugin- und Server-API und einem eigenen Hintergrundserver.

- **`sandbox-ai opencode` bleibt OpenCode 1,** unverändert. OpenCode 2 ist ein eigener Agent mit eigenem Image, eigenen HOMEs und Schaltern, weil:
- Warum, und jeder gemessene Host: [docs/OPENCODE2_REVIEW.md](../../../docs/OPENCODE2_REVIEW.md).

```bash
sandbox-ai build opencode2     # OpenCode 2.5.1 wie geprüft: das Tarball des Plattformpakets aus npms
                               # Registry, gegen sein sha512 geprüft (sandbox/Containerfile.opencode2.lock)
sandbox-ai opencode2           # OpenCode Zen auf opencode.ai, wie bei OpenCode 1
sandbox-ai opencode2 --api-key api.anthropic.com=ANTHROPIC_API_KEY --model anthropic/claude-sonnet-4-5
sandbox-ai opencode2 --preset opencode2-local-llm --preset-value llm=ollama
sandbox-ai opencode2 -D -- run "fix the tests"
```

**Festgelegt:** OpenCode 2 liest `OPENCODE_CONFIG_CONTENT` zuletzt, über jeder eigenen Datei und der des Projekts. sandbox-ai legt dort ab, was für einen Start gelten muss:

- Keine Update-Prüfung (`"update": "disable"`).
- Die `--mcp`-Server als seine direkten Werkzeuge (`codemode: false`), nicht hinter seinem Code Mode.
- `-D` (eine Allow-all-Regel).
- **Telemetrie ist immer aus, ohne Schalter:** OpenCode 2 sendet keine (gemessen); Buns Crash-Reporter und OpenTelemetry sind aus festgelegt (`DO_NOT_TRACK=1`, `BUN_ENABLE_CRASH_REPORTING=0`, `OTEL_SDK_DISABLED=true`, Exporter `none`), und der Proxy lehnt `bun.report` in jedem Lauf ab. Gemessen: OpenCode 2 erreicht nichts außer seinem Modell.

`--opencode2-enable FEATURE[,FEATURE...]` (`-oe`, die Form von `--hermes-enable`) schaltet einen Teil wieder ein, nur mit seinen eigenen Hosts:

| Feature | Was es einschaltet | Hosts, die es öffnet |
|---|---|---|
| `models-catalog` | der Modellkatalog bei jedem Start (models.dev-Daten) | models.opencode.ai |
| `updates` | seine Update-Prüfung und ihr Hinweis (die schreibgeschützte Installation lässt sich nicht ersetzen: neue Prüfung, dann `sandbox-ai build opencode2`; `opencode upgrade` wird abgelehnt) | opencode.ai (sein `/update`-Pfad wird ohne es abgelehnt) |
| `plugins` | Plugins aus npm: die `plugins` der Konfiguration, `opencode plugin add\|update\|check` | registry.npmjs.org |
| `web-search` | die Anbieter seines Websuche-Werkzeugs (der Schlüssel eines Anbieters mit `--api-key`) | mcp.exa.ai, mcp.firecrawl.dev, search.parallel.ai, api.tavily.com, agent.tinyfish.ai |

- **In seinen Argumenten abgelehnt:** `opencode upgrade`, `update` und `uninstall` (immer); Plugin-Installationen ohne `plugins`; `opencode pair --remote` (immer: es gibt den Server über OpenTunnel ins Internet frei, dessen Host nie geöffnet wird); `opencode serve` außerhalb des Loopbacks.
- **Mit `--llm`:** die Anbieterdatei von OpenCode 1, schreibgeschützt (`/etc/opencode2/sandbox-ai-llm.json`, die v1-Form, die es liest), mit Schritten, Verdichtung und Anweisungen des Schleifenwächters.
- `--with` und `--helper` gehen in beide Richtungen (`opencode2 run -- TASK` führt eine Aufgabe aus). Im Team-Image heißt es nur `opencode2`; `opencode` bleibt OpenCode 1, und beide teilen nie eine Sandbox (gleiche Ordner).
- Noch nicht: `--effort`. Regeln für seine eigenen Werkzeuge und Kit-Hooks gelten über sandbox-ais V2-Plugin.

### Pi

**Pi** (earendil-works/pi, MIT; Mario Zechners Coding-Agent, früher `badlogic/pi-mono`, npm `@earendil-works/pi-coding-agent`) ist `sandbox-ai pi`. Ein kleiner Terminal-Agent: vier Werkzeuge (`read`, `bash`, `edit`, `write`), Sitzungen als Bäume, Verdichtung, Skills, Prompt-Vorlagen, Erweiterungen und MCP. Er fragt vor nichts (sein Entwurf): Die Sandbox ist die Grenze, und `-D` ändert für ihn nichts.

```bash
sandbox-ai build pi            # Pi 1.8.0 wie geprüft: npms Paket mit jeder Abhängigkeit
                               # per Hash festgelegt (sandbox/Containerfile.pi.lock), kein Install-Skript
sandbox-ai secrets set ANTHROPIC_API_KEY
sandbox-ai pi --api-key api.anthropic.com=ANTHROPIC_API_KEY --model anthropic/claude-sonnet-4-5 --effort high
sandbox-ai pi --preset pi-local-llm --preset-value llm=ollama
sandbox-ai login pi            # oder Pis eigenes /login (ein Abo oder ein Schlüssel), für jede Pi-Sandbox behalten
```

**Festgelegt** als Variablen seines Prozesses (es hält Einstellungen nur in den Dateien des Benutzers):

- Keine automatische Netzaktivität (`PI_OFFLINE=1`: keine Aktualisierung des Modellkatalogs, keine Versionsprüfung, keine Paket-Update-Prüfung, keine Installation fehlender Pakete, kein Download von `fd`/`ripgrep`); keine Versionsprüfung (`PI_SKIP_VERSION_CHECK=1`).
- **Telemetrie ist immer aus, ohne Schalter:** sein Install-Report (`pi.dev/api/report-install` beim ersten Start eines HOME und nach jedem Update) und die Anbieter-Zuordnung sind aus durch `PI_TELEMETRY=0`. Der Proxy lehnt den Report und die Uploads von `/bug` an `radius.pi.dev` in jedem Pi-Lauf ab, auch wo ein Feature pi.dev öffnet.

`--pi-enable FEATURE[,FEATURE...]` (`-px`, die Form von `--hermes-enable`) schaltet einen Teil wieder ein, nur mit seinen eigenen Hosts:

| Feature | Was es einschaltet | Hosts, die es öffnet |
|---|---|---|
| `model-catalog` | seine Modellkataloge (beim Start und in `/model`, `pi update --models`) | pi.dev |
| `updates` | seine Versionsprüfung, nur ein Hinweis (`pi update` von Pi selbst bleibt abgelehnt: schreibgeschützte Installation, neue Prüfung, dann `sandbox-ai build pi`) | pi.dev |
| `packages` | `pi install`, `pi update --extensions`, `-e npm:`/`git:`-Quellen: Pi-Pakete aus npm und GitHub, in der Sandbox ausgeführt | registry.npmjs.org, github.com, codeload.github.com |
| `share` | `/share` als geheimer GitHub-Gist über `gh` (ohne es lehnt der Proxy das Anlegen von Gists in Pis Läufen ab) | api.github.com |

- Diese Unterbefehle und Optionen werden in Pis Argumenten ohne ihr Feature abgelehnt.
- **Was sich je Start ändert,** ist Code, den Pi schreibgeschützt lädt: sandbox-ais Erweiterung (`/etc/pi/sandbox-ai.js`, vom `pi`-Befehl des Images mit `-e` geladen).
  - Mit `--llm` fügt sie einen Anbieter `sandbox-ai` hinzu (OpenAI Chat Completions an der `/v1`-URL des Servers, Schlüssel ein Platzhalter, das echte Kontextfenster des Modells), gestartet mit `--model sandbox-ai/MODEL`.
- `--model` ist Pis eigenes (`anbieter/modell`), `--effort` sein `--thinking`.
- Login ist Pis `auth.json` (die Form von OpenCode): `sandbox-ai login pi` behält es einmal für jede Pi-Sandbox.
- Regeln für seine eigenen Werkzeuge und Kit-Hooks gelten über sandbox-ais Erweiterung.
- `--with` und `--helper` gehen in beide Richtungen (`pi -p -- TASK` führt eine Aufgabe aus).
- Die Prüfung: [docs/PI_REVIEW.md](../../../docs/PI_REVIEW.md).

### oh-my-pi

**oh-my-pi** (`can1357/oh-my-pi`, MIT; ein Fork von Pi, npm `@oh-my-pi/pi-coding-agent`, der Befehl `omp`) ist `sandbox-ai omp`. Ein großer Terminal-Agent auf Bun: Sitzungen, Subagenten in Worktrees, eine Shell im Prozess mit portierten Coreutils, LSP- und Debugger-Werkzeuge, ein Browser-Werkzeug, Websuche, Skills, Plugins und MCP. Sein Standard-Freigabemodus ist yolo: Die Sandbox ist die Grenze, und `-D` ändert für ihn nichts.

```bash
sandbox-ai build omp           # oh-my-pi 19.4.7 und das Bun, auf dem es läuft, wie geprüft: npm-Pakete
                               # per Hash gesperrt (sandbox/Containerfile.omp.lock), kein Installationsskript
sandbox-ai secrets set ANTHROPIC_API_KEY
sandbox-ai omp --api-key api.anthropic.com=ANTHROPIC_API_KEY --model anthropic/claude-sonnet-4-5 --effort high
sandbox-ai omp --preset omp-local-llm --preset-value llm=ollama
```

**Festgelegt** durch eine schreibgeschützte Einstellungsschicht (`/etc/omp/sandbox-ai.yml`, ein Overlay, das keine Projekt- oder Nutzerdatei aufheben kann) und Variablen seines Prozesses:

- Keine automatische Update- oder Katalogaktivität: keine Versionsprüfung, keine Prüfung auf Plugin-Updates, kein Laden des Modellkatalogs oder von Modelllisten beim Start, kein Titel von einem lokalen Modell, keine verwaltete Eval-Umgebung.
- **Telemetrie ist immer aus, ohne Schalter:** seine Werkzeug-Problemberichte (`qa.omp.sh`), Spotlight (`cloud.stencil.so`), der OpenTelemetry-Export und Buns Absturzbericht sind aus durch `PI_AUTO_QA=0`, `PI_SPOTLIGHT_EXPERIMENT=0`, `BUN_ENABLE_CRASH_REPORTING=0`, die Schicht und `OTEL_SDK_DISABLED`, und der Proxy lehnt ihre Hosts in jedem omp-Lauf ab. Das `omp` des Images lehnt ein weiteres `--config`-Overlay ab, der Wächter `PI_AUTO_QA=1` und die Variablen des Berichts-Push.

`--omp-enable FUNKTION[,FUNKTION...]` (`-oh`, die Form von `--pi-enable`) schaltet einen Teil wieder ein, mit nur seinen eigenen Hosts:

| Funktion | Was sie einschaltet | Hosts, die sie öffnet |
|---|---|---|
| `model-catalog` | sein Modellkatalog und die öffentlichen Modelllisten von Anbietern ohne Schlüssel | catalog.stencil.so und sechs Anbieter-Hosts |
| `updates` | seine Versionsprüfung, nur ein Hinweis (`omp update` bleibt abgelehnt: schreibgeschützte Installation, neue Prüfung, dann `sandbox-ai build omp`) | registry.npmjs.org |
| `packages` | `omp plugin`, `omp install`, `omp skill`, Marktplätze, die verwaltete Umgebung des Eval-Werkzeugs | registry.npmjs.org, github.com, codeload.github.com, api.github.com, raw.githubusercontent.com, skills.omp.sh |
| `web-search` | Websuche und URL-Lesen durch Dritte ohne Schlüssel | die Hosts der Suchseiten und Dienste |
| `collab` | `/collab`-Live-Sitzungen, `/share`, `omp stream`, `omp clip` | my.omp.sh, live.omp.sh |

- Diese Unterbefehle werden in omps Argumenten ohne ihre Funktion abgelehnt.
- **Was sich je Start ändert,** ist schreibgeschützt: sandbox-ais Plugin (`/etc/omp/plugin`: die `--mcp`-Server, mit `--plugin-dir` geladen) und Erweiterung (`/etc/omp/sandbox-ai.js`, mit `-e` geladen: der Schleifenschutz, die Regeln für seine eigenen Werkzeuge, die Hooks der Kits), beide vom `omp`-Befehl des Images hinzugefügt.
  - Mit `--llm` schreibt sandbox-ai sein `~/.omp/agent/models.yml` (ein Anbieter `sandbox-ai`: OpenAI-Chat-Completions unter der `/v1`-URL des Servers, Schlüssel ein Platzhalter, das echte Kontextfenster des Modells; Ihre eigene models.yml bleibt als `models.yml.before-sandbox-ai` erhalten) und setzt jede Modellrolle auf dieses Modell; er startet mit `--model sandbox-ai/MODELL`.
- `--model` ist omps eigenes (`anbieter/modell`), `--effort` sein `--thinking`, `--show-thinking off` sein `--hide-thinking`.
- Logins: `/login` in der Sandbox, in omps Datenbank im HOME der Sandbox behalten (noch kein `sandbox-ai login omp`).
- `--with` und `--helper` funktionieren in beide Richtungen (`omp -p -- AUFGABE` führt eine Aufgabe aus).
- Die Prüfung: [docs/OMP_REVIEW.md](../../../docs/OMP_REVIEW.md).

### Mistral Vibe

**Mistral Vibe** (`mistralai/mistral-vibe`, Apache-2.0, PyPI `mistral-vibe`, der Befehl `vibe`) ist `sandbox-ai vibe`. Mistrals Coding-Agent: ein Terminal-Client in Rust mit einem Python-App-Server, Subagenten, Skills, Hooks, MCP, Sitzungen und Worktrees. Sein Modell ist standardmäßig Mistrals API (La Plateforme, `--api-key api.mistral.ai=MISTRAL_API_KEY`) oder ein beliebiger OpenAI-kompatibler Server (`--llm`). Er fragt vor Befehlen (seine Richtlinie `accept-edits`); `-D` startet ihn mit `--auto-approve`.

```bash
sandbox-ai build vibe          # Mistral Vibe 3.2.1 wie geprüft: sein Wheel und jede Abhängigkeit per Hash gesperrt
                               # (sandbox/Containerfile.vibe.lock), CPython 3.14 von uv, kein Installationsskript
sandbox-ai secrets set MISTRAL_API_KEY
sandbox-ai vibe --api-key api.mistral.ai=MISTRAL_API_KEY --model mistral-large-4-0 --effort high
sandbox-ai vibe --preset vibe-local-llm --preset-value llm=ollama
```

**Eingestellt durch Variablen,** nicht durch Dateien: Vibes Umgebungsschicht (`VIBE_*`) liegt über Ihrer `~/.vibe/config.toml` und dem `.vibe/` des Projekts, also wird keine Datei von Ihnen ersetzt und keine kann sie aufheben (das `vibe` des Images legt die der Telemetrie fest):

- Keine automatische Update- oder Abfrageaktivität: keine Versionsprüfung und kein automatisches Update, kein Modellkatalog und keine Connector-Liste, keine Konto- oder Tarifabfrage, keine entfernten Plugins oder Registry-Skills, kein Lesen des System-Schlüsselbunds.
- **Telemetrie ist immer aus, ohne Schalter:** seine Nutzungsereignisse (`api.mistral.ai/v1/datalake`), Experimente (`experiments.mistral.services`), OpenTelemetry-Traces und Absturzberichte (Sentry) sind aus durch `VIBE_ENABLE_TELEMETRY=false`, `VIBE_ENABLE_OTEL=false` und `VIBE_EXPERIMENTS__ENABLE=false`, und der Proxy lehnt ihre Hosts und ihren Pfad in jedem Vibe-Lauf ab, ebenso die verwaltete Konfiguration einer Organisation. Das `vibe` des Images lehnt eine wieder eingeschaltete Variable und eine `SENTRY_DSN` ab.

`--vibe-enable FUNKTION[,FUNKTION...]` (`-vx`, die Form von `--omp-enable`) schaltet einen Teil wieder ein, mit nur seinen eigenen Hosts:

| Funktion | Was sie einschaltet | Hosts, die sie öffnet |
|---|---|---|
| `model-catalog` | Mistrals Modellkatalog (die Modelle Ihres Kontos, mit Ihrem Schlüssel) | keine (api.mistral.ai ist sein Anbieter) |
| `updates` | seine Versionsprüfung, nur ein Hinweis (`vibe update` bleibt abgelehnt: schreibgeschützte Installation, neue Prüfung, dann `sandbox-ai build vibe`) | pypi.org |
| `account` | die Anmeldung im Browser, der Tarif und das Budget | console.mistral.ai, auth.mistral.ai, chat.mistral.ai |
| `connectors` | Mistrals Connectors (die Websuche von La Plateforme) | keine (api.mistral.ai) |

- `vibe update`, `--check-upgrade` und `--setup` (es würde einen echten Schlüssel in der Sandbox ablegen) werden abgelehnt.
- Die `--mcp`-Server sowie Anbieter und Modell von `--llm` sind ebenfalls Variablen (`VIBE_MCP_SERVERS`, `VIBE_PROVIDERS`, `VIBE_MODELS`, `VIBE_ACTIVE_MODEL`); die Netzwerknotiz des Laufs und der Text des Schleifenschutzes kommen als Skill neben denen der Kits (`sandbox-ai-run`). Regeln für seine eigenen Werkzeuge lassen sich nicht installieren (er liest Hooks nur aus Dateien, die er ändern kann), daher wird ein Start mit ihnen abgelehnt.
- `--model` ist einer von Vibes Modell-Aliasen, `--effort` sein `--thinking`, `--show-thinking off` sein `show_thinking_nodes`.
- Logins: Ihr Schlüssel über `--api-key`; kein `sandbox-ai login vibe`.
- `--with` und `--helper` funktionieren in beide Richtungen (`vibe --prompt="AUFGABE"` führt eine Aufgabe aus).
- Die Prüfung: [docs/VIBE_REVIEW.md](../../../docs/VIBE_REVIEW.md).

### ZCode

**ZCode** (`zai-org/ZCode`, Apache-2.0, der Befehl `zcode`) ist `sandbox-ai zcode`. Z.ais Coding-Agent für die GLM-Modelle: ein Terminal-Client mit Subagenten, Skills, Hooks, MCP, Plugins und Sitzungen. Sein Modell ist Z.ais Coding Plan (`--api-key api.z.ai=ZAI_API_KEY`) oder ein beliebiger OpenAI-kompatibler Server (`--llm`). Im Terminal fragt er vor Änderungen (sein Modus `build`); `-D` startet ihn mit `--mode yolo`, und eine Aufgabe auf der Kommandozeile, `zcode --prompt=AUFGABE`, läuft ohnehin im Modus yolo.

```bash
sandbox-ai build zcode         # ZCode 4.0.0 wie geprüft: aus seinem Commit (22 Tage alt) mit dem eigenen pnpm-Lock,
                               # ohne Installationsskript, Node 24 per Digest
sandbox-ai secrets set ZAI_API_KEY
sandbox-ai zcode --api-key api.z.ai=ZAI_API_KEY
sandbox-ai zcode --preset zcode-local-llm --preset-value llm=ollama
```

- **Der Coding Plan läuft über seinen OpenAI-kompatiblen Endpunkt** (`api.z.ai/api/coding/paas/v4`; Modelle `GLM-5.3`, `GLM-5.3-Flash`, `GLM-5.1`, `GLM-5-Turbo`, `GLM-4.7`), eingetragen in ZCodes Provider-Datei mit einem Platzhalter als Schlüssel (der Proxy setzt den Schlüssel auf der Leitung ein). Nie über den Anthropic-kompatiblen: ZCode schreibt eine Anfrage dorthin auf sein eigenes Gateway `zcode.z.ai` um, das der Proxy ablehnt.
- **Telemetrie ist immer aus, ohne Schalter:** sein OpenTelemetry-Export (`ZCODE_MODEL_TELEMETRY_ENABLED=false`, und der Guard im Image lehnt jede OTEL-, OTLP- oder Telemetrie-Variable ab) und die Ereignis- und Feedback-Meldungen seines Dienstes (`zcode.z.ai/api/v1/event/**`, `/api/v1/feedback/**`, in jedem Lauf vom Proxy abgelehnt).
- Keine automatische Abfrage: seine Client-Konfiguration und der Modellkatalog (`zcode.z.ai`), sein Konto und seine Plugin-Marktplätze bleiben aus; das Image bringt den Katalog mit.

`--zcode-enable FUNKTION[,FUNKTION...]` (`-zx`, die Form von `--omp-enable`) schaltet einen Teil wieder ein, mit nur seinen eigenen Hosts:

| Funktion | Was sie einschaltet | Hosts, die sie öffnet |
|---|---|---|
| `catalog` | die Client-Konfiguration und der Modellkatalog, beim Start geholt | zcode.z.ai, cdn-zcode.z.ai |
| `account` | die Anmeldung im Browser (`zcode login`), die Nutzung des Tarifs, entfernte Sitzungen und Sites | zcode.z.ai, chat.z.ai, bigmodel.cn, open.bigmodel.cn |
| `packages` | Plugins und Marktplätze (`zcode plugin install`) | github.com, api.github.com, codeload.github.com, raw.githubusercontent.com, registry.npmjs.org |

- `--model` und `--effort` werden abgelehnt (ZCode hat keine Option dafür: wählen Sie in ihm, oder nehmen Sie das Modell von `--llm`). Ein Start mit Regeln für seine eigenen Werkzeuge wird abgelehnt (er liest Hooks nur aus Dateien, die er ändern kann).
- Die `--mcp`-Server kommen in seine Laufzeit-Konfiguration (`~/.zcode/cli/config.json`); die Netzwerknotiz des Laufs und der Text des Schleifenschutzes kommen als Skill (`sandbox-ai-run`); Skills und `AGENTS.md` der Kits gehen nach `~/.agents/skills` und `~/.zcode/AGENTS.md`.
- `--with` und `--helper` funktionieren in beide Richtungen (`zcode --prompt=AUFGABE` führt eine Aufgabe aus); `resume` setzt seine letzte Sitzung fort.
- Die Prüfung: [docs/ZCODE_REVIEW.md](../../../docs/ZCODE_REVIEW.md).

### Cairn: ein Brett für mehrere Agenten (experimentell)

**Cairn** (oritera/Cairn, AGPL-3.0) ist ein Blackboard aus Fakten, Absichten und Hinweisen mit Server, Web-UI und einem Dispatcher, der Aufgaben an Coding-Agenten verteilt. In sandbox-ai ist es ein **eigener Teil**, `--cairn`:

- Ein Container neben dem Agenten im Pod der Sitzung, wie ein Dienst oder der Browser der Sandbox, im Netz des Agenten (Firewall, Proxy, Freigaben, Notausschalter, VPN).
- Sein Brett, unter http://127.0.0.1:8000 im Pod, **öffnet sich von selbst im Browser der Sandbox** (`--cairn` bringt `--browser` mit; der Browser-Knopf der App zeigt es).
- **Die Agenten der Sitzung sind seine Worker:** der Lead und die Agenten `--with`, beliebiger Harnesses, laufen im Container des Agenten mit ihren eigenen Logins, Modellen, Regeln und ihrem Netz.

```bash
sandbox-ai build cairn                              # Cairn bei Commit 8e7e0ea6 wie geprüft, unverändert,
                                                    # seine Python-Abhängigkeiten per Hash festgelegt; kein Agent darin
sandbox-ai build browser                            # der Browser, in dem sich sein Brett öffnet
sandbox-ai claude --cairn                           # das Projekt auf dem Brett anlegen
sandbox-ai claude --with codex --cairn --cairn-origin "Die App in /work" --cairn-goal "Ihre fehlschlagenden Tests behoben"
sandbox-ai claude --cairn --cairn-workers claude=sonnet --cairn-board session -N board
sandbox-ai pi --cairn                               # Pi ist der Worker (jeder Harness kann es sein)
sandbox-ai claude --with goose,qwen --cairn --cairn-workers qwen,claude
sandbox-ai cairn workers                            # wie weit jeder Harness unterstützt wird: seine Ampel
```

| Option | |
|---|---|
| `--cairn` (`-cr`) | Cairns Brett neben dem Agenten (Podman) |
| `--cairn-workers AGENT[=MODEL],...` (`-cw`) | welche Agenten der Sitzung für Cairn arbeiten (jeder Harness; Vorgabe: jeder der Sitzung, der am besten unterstützte zuerst), jeder mit eigenem Modell, wenn angegeben (nur ein Harness mit Modelloption: nicht `dsh`, `goose`, `openhands`, `nanobot`, `opencode2`) |
| `--cairn-origin TEXT`, `--cairn-goal TEXT`, `--cairn-hint TEXT` | das beim Start angelegte Projekt: was gegeben ist (das Ziel, der Umfang), was als erledigt gilt, ein erster Hinweis |
| `--cairn-board fresh\|session` | die Datenbank des Bretts bei jedem Start neu oder mit der Sitzung behalten |

**Wie es isoliert ist:**

- `claude` und `codex` seines Dispatchers sind sandbox-ais Shims, die jeden Aufruf über einen Unix-Socket an ein Relay im Container des Agenten übergeben.
- Ein Relay, das während der Sitzung endet (beendet, Speicher erschöpft), wird nach 1, 2, 5, 10 und 30 s neu gestartet, höchstens 5-mal in 10 Minuten; danach wird der Dispatcher mit dem Grund gestoppt (das Brett bleibt), statt jede Aufgabe auf einmal scheitern zu lassen.

**Jeder Harness als Worker:**

- Claude Code und Codex werden über Cairns eigene Treiber aufgerufen.
- OpenHands ist Worker neben einem anderen Lead (`--with openhands`); als Lead wird `--cairn` abgelehnt (sein Agent Canvas belegt Port 8000).

**Unterstützung als Ampel** (dieselbe wie bei den Modellen: geprüft, teilweise funktionierend, funktioniert nicht, noch keine Daten):

- `sandbox-ai cairn workers [AGENT...] [--json]` listet jeden Harness mit seiner Ampel (eine Zeile je Harness; für die genannten AGENTs: die Befehlszeile, die eine Aufgabe ausführt, den Beleg und seine Grenzen).
- Auf Ihrem Rechner prüfen: `scripts/live_check.sh --only cairn-workers-live --llm NAME` (eine kleine Aufgabe des echten Cairn je Harness; [docs/LIVE_CHECK.md](../../../docs/LIVE_CHECK.md)).

Jeder Anbieter, den die Agenten unterstützen, gilt für die Worker: Logins, `--api-key`, OpenRouter, ein `--llm`-Server mit dem Schleifenwächter auf der Leitung. Das Preset `cairn-local-llm` lässt sie auf Ihrem eigenen Modell laufen:

```bash
sandbox-ai claude --preset cairn-local-llm --preset-value llm=ollama:qwen3-coder
sandbox-ai claude --preset cairn-pentest-board --preset-value target=10.10.10.5 --preset-value port=80
```

- Das öffentliche Preset `cairn-pentest-board` (Kategorie Sicherheit, `--with codex`; auch das Team bauen) öffnet genau die Ports des Ziels (`--allow-tcp`), eine optionale Domain (`--allow-domain`) und ein VPN-Profil sowie die Anbieter der Agenten. Es legt das Projekt aus Ihrem Ziel und ersten Hinweis an und lässt Claude Code leiten: das Brett beobachten, Hinweise hinzufügen, das Projekt stoppen, `/work/FINDINGS.md` schreiben.
- **Kosten:** Ist ein Projekt aktiv, verteilt Cairn weiter Aufgaben, bis es abgeschlossen ist, und wiederholt eine fehlschlagende ohne Limit, jede Aufgabe verbraucht also das Kontingent Ihrer Modelle. sandbox-ai pausiert seinen Dispatcher nach 5 fehlgeschlagenen Aufgaben in 10 Minuten und seine Worker nach 5 fehlgeschlagenen Läufen in Folge (60 s, verdoppelt bis 15 Minuten). Stoppen Sie das Projekt auf dem Brett, um es anzuhalten.
- Cairns Worker laufen ohne eigene Fragen (`--dangerously-skip-permissions` und `--dangerously-bypass-approvals-and-sandbox`): Die Grenze der Sandbox gilt, und der Sicherheitsmodus `paranoid` lehnt `--cairn` ab.
- **Lizenz:** AGPL-3.0. sandbox-ai liefert es weder mit noch ändert es es (Ihr Build holt es von GitHub). Es für sich zu nutzen, legt Ihnen keine Pflicht auf; nur wer es ändert und andere es über ein Netz nutzen lässt oder es weitergibt, muss seinen Quelltext anbieten.
- Die Prüfung und der Entwurf: [docs/CAIRN_REVIEW.md](../../../docs/CAIRN_REVIEW.md).

Einfache Presets für jeden Agenten (Kategorie `agents`), unverändert nutzbar: `default-claude`, `default-codex`, `default-opencode`, `default-opencode2`, `default-hermes`, `default-dsh`, `default-qwen`, `default-goose`, `default-openhands`, `default-nanobot`, `default-letta`, `default-pi`, `default-omp`, `default-vibe`, `default-zcode`.

- Der Agent mit sandbox-ais Vorgaben und nichts weiter: nur sein Modell erreichbar, Telemetrie immer aus, nichts auszufüllen außer seinem Login oder Schlüssel (`sandbox-ai login AGENT` oder `sandbox-ai secrets set NAME`).
- Nutzung: `sandbox-ai claude --preset default-claude` oder die Preset-Galerie der App.

Presets zum Programmieren mit jedem Agenten:

- `coding-claude`, `coding-codex`, `coding-opencode`, `coding-opencode2`, `coding-hermes`, `coding-dsh`, `coding-qwen`, `coding-goose`, `coding-letta`, `coding-openhands`, `coding-nanobot`, `coding-pi`, `coding-omp`, `coding-vibe`, `coding-zcode`: das Modell seines Herstellers (bei Goose, nanobot, Letta Code, Pi, oh-my-pi und OpenHands Anthropics API mit Ihrem Schlüssel), PyPI, npm, GitHub, sein Gedächtnis.
- `claude-local-llm`, `codex-local-llm`, `opencode-local-llm`, `opencode2-local-llm`, `dsh-local-llm`, `qwen-local-llm`, `goose-local-llm`, `openhands-local-llm`, `nanobot-local-llm`, `letta-local-llm`, `pi-local-llm`, `omp-local-llm`, `vibe-local-llm`, `zcode-local-llm` (Hermes: `hermes-local-llm`): nur der Server, der Schleifenwächter an.

### ARTEX: eine KI-Pentest-Plattform neben dem Agenten

**ARTEX** (RuoJi6/ARTEX v0.3.31, AGPL-3.0) ist eine KI-Penetrationstest-Plattform: ein Go-Server mit Web-Konsole, eigenen Agenten, die Shell-Befehle, nmap und einen Headless-Browser gegen die Ziele ausführen, die Sie ihr nennen, und einem LLM Ihrer Wahl. In sandbox-ai ist sie ein **eigener Teil**, `--artex`:

- Ein Container neben dem Agenten im Pod der Sitzung, wie ein Dienst, im Netz des Agenten. **Ihre Ziele sind nur, was die Allow-List öffnet.**
- **Aus dem geprüften Quelltext mit sandbox-ais eigenen Sicherheits-Patches** gebaut, nie aus einem fertigen Image (eines auf Docker Hub trug im November 2026 eine Hintertür; der Quelltext hat keine, siehe die Prüfung).

```bash
sandbox-ai build artex                      # ARTEX bei Commit 253a8eea (Tag v0.3.31), sein Git-Baum geprüft,
                                            # mit sandbox-ais Patches; jede Basis und jedes Paket festgelegt
sandbox-ai claude --artex --allow-tcp 10.10.10.5:80 --allow-tcp 10.10.10.5:443
sandbox-ai artex console                    # seine Konsole auf 127.0.0.1: die Adresse, Benutzer ARTEX, das Passwort
sandbox-ai claude --preset artex-pentest --preset-value target=10.10.10.5 --preset-value port=80
```

| Option | |
|---|---|
| `--artex` (`-ax`) | ARTEX neben dem Agenten (Podman) |
| `--artex-data session\|fresh` (`-xd`) | seine Daten (PostgreSQL mit seinen Funden, seine Skills): mit der Sitzung behalten (Vorgabe) oder bei jedem Start neu |
| `--artex-port PORT` (`-xp`) | der Port des 127.0.0.1 dieses Rechners, auf den seine Konsole weitergeleitet wird (Vorgabe 8787 oder der nächste freie) |

**Seine Ergebnisse bleiben mit der Sitzung:**

- Seine Daten sind das Podman-Volume der Sitzung `sandbox-ai-svc-KEY_artex-0`: wieder da, wenn Sie die Sitzung fortsetzen oder neu starten (`sandbox-ai resume NAME`, erneut `--session NAME`), nie mit einer anderen Sitzung geteilt.
- Sie finden sie in der Konsole von ARTEX; der Start und `sandbox-ai artex console` (`--json`: `volume`) nennen das Volume. Sichern: `podman volume export VOLUME --output artex-data.tar`.
- Herausholen: in der Konsole *Findings*, *Export* (Markdown als eine Datei oder als Zip mit einer je Fund, CSV, JSON) und *System*, *Settings*, *Backup and migration* (alles, in der Konsole einer anderen Sitzung wiederhergestellt); aus einem Skript mit dem Token der Anmeldung `GET /api/exploration/findings/export?scope=all&format=md-single` (oder `md-zip`, `csv`, `json`) und `GET /api/system/backup/export` ([docs/ARTEX.md](../../../docs/ARTEX.md#getting-its-findings-out)).
- Das Löschen der Sitzung fragt, ob die Daten von ARTEX mitgehen, und behält sie, wenn Sie es nicht sagen (`--artex-data keep|delete` antwortet ohne Frage; App und Webseite fragen, sobald die Sitzung ein Volume von ARTEX hat; der Ablauf ungenutzter behaltener Starts behält sie). Antwortet Podman nicht, bricht das Löschen ab und nichts wird entfernt. Behaltene Daten: `sandbox-ai artex data list` zeigt sie mit ihrer Größe, `sandbox-ai artex data delete VOLUME` entfernt sie, `sandbox-ai gc` nennt sie und ihre Gesamtgröße. Eine neue Sitzung übernimmt nie das Volume einer anderen: ein Start verweigert eines, das seine Sitzung nicht angelegt hat.
- `--artex-data fresh`: bei jedem Start neu. Ein Start, der nichts behält (`--no-keep`), ist immer neu. Kopieren, Verschieben oder Duplizieren der Sitzung nimmt die Daten von ARTEX nicht mit und sagt, wie es geht (das eigene Backup von ARTEX, oder `podman volume export`, dann `podman volume import` in das Volume der neuen Sitzung, während sie gestoppt ist und nachdem Sie es leeren: ein Import ergänzt, was da ist); auf einem anderen Host (`hosts run`) ist das Volume das jenes Hosts.

**Wenn es endet, während die Sitzung läuft:**

- Ein Absturz von ARTEX wird neu gestartet (dreimal, nach 2, 4 und 8 s). Endet es endgültig oder endet sein PostgreSQL, sagt der Start `error: ARTEX ended (exit N)` mit der Datei seiner Ausgabe, `sandbox-ai artex console` sagt es auch, und der Agent läuft weiter: starten Sie die Sitzung neu für ein neues ARTEX (seine Daten bleiben).
- Ein Absturz beim Start lässt den Start sofort scheitern und nennt diese Datei.
- Ein Stopp beendet ARTEX und PostgreSQL sauber (bis zu 25 s), bevor der Pod geht.

**In der App:** die Zeile ARTEX unter dem laufenden Start (Sitzungen), Rechtsklick *Seine Konsole öffnen…*: ihre Adresse, Benutzer und Passwort; auf diesem Rechner öffnet sie sich in Ihrem Browser.

**In der Weboberfläche:** *ARTEX-Konsole…* eines laufenden Starts zeigt Adresse und Benutzer; das Passwort erst nach *Passwort zeigen*.

**`sandbox-ai artex console`:** solange ARTEX startet, sagt es *starting*; konnte die Konsole nicht weitergeleitet werden, sagt es warum (`error: ... not forwarded: ...`), nie nur „läuft nicht“. `--json` mit einem Namen gibt das Objekt dieses Starts aus (ein Name, den mehrere Starts haben: Exit-Status 2 mit ihren Runs); ohne Namen immer eine Liste (`[]`, wenn keiner läuft). Ein Neustart bekommt sofort denselben Port wieder (dieselbe Adresse); melden Sie sich neu an: Passwort und Schlüssel der Anmeldung sind bei jedem Start neu. Höchstens 64 Verbindungen zur Konsole gleichzeitig; weitere bekommen *503*.

**Sein Image** trägt den Hash dessen, woraus es gebaut ist (`Containerfile.artex` und `artex-build/`, die Patches von sandbox-ai): ein Start verweigert ein Image aus anderen Dateien (`--artex: ARTEX's image is outdated ... sandbox-ai build artex`), `sandbox-ai outdated` und `sandbox-ai doctor` nennen es.

Auf einem **anderen Host** (`sandbox-ai hosts run HOST -- claude --artex` oder das Board mit diesem Host) ist „dieser Rechner“ dieser Host: die Konsole liegt auf *dessen* 127.0.0.1 und ist von hier über einen SSH-Tunnel erreichbar. `hosts run` nennt den Befehl des Tunnels mit dem echten Port (`ssh -N -L PORT:127.0.0.1:PORT USER@ADRESSE`); `sandbox-ai hosts run HOST -- artex console NAME` zeigt dort Adresse und Passwort, und `sandbox-ai hosts run HOST --artex-tunnel -- artex console NAME` öffnet den Tunnel selbst, bis Strg+C. In der Weboberfläche öffnet *ARTEX-Konsole… › Konsole öffnen* sie aus jedem Browser hinter der Web-Anmeldung, auf jedem Host.

**sandbox-ais Patches** (`sandbox/artex-build/`, auch im Image unter `/opt/artex/sandbox-ai`):

- Entfernen das Selbst-Update (es lud neue Releases herunter und führte sie aus).
- Halten Konsole und Aufzeichnungs-Proxy nur auf dem Loopback (die Binärdatei lehnt eine andere Adresse ab).
- Ersetzen die Einrichtung des Admin-Passworts durch den ersten Aufrufer durch ein Passwort, das sandbox-ai bei jedem Start wählt und setzt, bevor ARTEX lauscht.
- Binden das Login-Cookie der Konsole an ihre eigene Konsole (ihr Port im Namen, für Skripte nicht lesbar, 12 Stunden); ein neuer Token-Schlüssel bei jedem Start beendet ältere Logins.

**Isolation:**

- ARTEX läuft als Benutzer ohne Rechte und Capabilities auf einem schreibgeschützten Root, ohne Datei von Ihnen, ohne Login und ohne Schlüssel. Mit `--llm` erhält es diesen Server und einen Platzhalter, den der Verbindungs-Proxy gegen den Schlüssel tauscht.
- Seine Agenten handeln ohne zu fragen (sein Entwurf): Firewall, Proxy, Freigaben und Notausschalter der Sandbox gelten, und der Modus `paranoid` lehnt `--artex` ab.
- AGPL-3.0: sandbox-ai liefert es nicht mit; wer es andere über ein Netz nutzen lässt, muss ihnen den Quelltext mit den Patches anbieten.
- Die Prüfung, die Patches und der Entwurf: [docs/ARTEX.md](../../../docs/ARTEX.md).

**Seine API aus einem Skript:** Adresse und Passwort der Konsole liefert `sandbox-ai artex console NAME --json`; als
`ARTEX` anmelden (`POST /api/auth/login`), dann das Token als Bearer-Token verwenden - z. B. `POST /api/tasks` (eine
Aufgabe für ein Ziel) und `GET /api/exploration/findings` (was es gefunden hat). Das Rezept: [docs/ARTEX.md](../../../docs/ARTEX.md#its-api-from-a-script).

**ARTEX von Anfang bis Ende prüfen:** `scripts/live_check_artex.sh` (auf dem Host, in einem Checkout) startet eine
echte Sitzung mit ARTEX gegen ein eigenes Wegwerf-Ziel: eine Aufgabe über ARTEXs API, sein Agent holt die Seite des
Ziels und speichert einen Fund, der Verbindungs-Proxy hat die Anfrage protokolliert, der Schlüssel des Modells hat ARTEX
nie erreicht, ein Ziel außerhalb der Freigabeliste wird nicht erreicht, der Fund übersteht ein Fortsetzen. `--llm URL
--model NAME` nimmt ein echtes Modell; der Bericht (ohne Geheimnisse) liegt unter `~/.local/state/sandbox-ai/live-check/`
([LIVE_CHECK.md](../../LIVE_CHECK.md#artex-end-to-end)).

### Presets

Ein Preset ist ein fertiges Setup zum Starten: Optionen des Launchers, MCP-Server, ein Regelwerk und eine erste Aufgabe für den Agenten, mit Platzhaltern für das, was nur Sie wissen (ein Ordner, ein Port, ein Gerät).

- Reihenfolge: Projektdatei < Preset < Kommandozeile - die Optionen des Presets gewinnen gegen die Ihrer Projektdatei (`--memory 2g` in `.sandbox-ai.json`, `--memory 3g` im Preset: 3g), die Kommandozeile gewinnt gegen beide; Voreinstellungen, Sicherheitsmodus und die Richtlinie des Administrators gelten wie immer.
- Der `--mode` eines Presets ist eine Untergrenze: Er hebt einen laxeren Modus an, senkt aber nie einen strengeren aus Projektdatei oder Voreinstellungen (ein selbst getipptes `--mode` gewinnt).

```bash
sandbox-ai presets list                                  # eingebaute und eigene
sandbox-ai presets list --host lab1                      # die eines Hosts von sandbox-ai hosts (über SSH)
sandbox-ai presets list --all-hosts                      # eine Liste über alle Hosts, jedes mit den Hosts, die es haben
sandbox-ai presets show software-analysis                # was es setzt und fragt
sandbox-ai presets check software-analysis --agent claude --value samples=~/samples
sandbox-ai claude --preset software-analysis --preset-value samples=~/samples
```

Eingebaut, nach Kategorie (`sandbox-ai presets categories` nennt sie mit einer kurzen Beschreibung auf Englisch und Deutsch; die Galerie der App zeigt sie als ihre Abschnitte, Titel und Beschreibung jedes Presets auch auf Deutsch):

| Kategorie | Presets |
|---|---|
| Entwicklung | `development` (Python und JavaScript; Ihr Gitea als MCP-Server gitea: `--preset-value gitea=gitea`), `coding-memory`; Sprachen, jede bringt ihre [Toolchain](environment.md#toolchains-bauwerkzeuge-zum-einhängen) mit `--toolchain` mit (fehlt sie im Lager, bietet der Start `sandbox-ai toolchain add NAME` an): `python`, `node`, `rust`, `go`, `jvm`, `dotnet`, `c-cpp`, `zig`, `qt-python`, `qt-cpp` (Image-Variante `gcc`); `python` und `go` bieten Code-Navigation über einen nur lesenden Language-Server-MCP-Server (`--preset-value lsp=lsp-python` oder `lsp=lsp-go`); `database-services` (PostgreSQL, Redis), `web-frontend` (Playwright), `infrastructure` (Terraform, OpenTofu), `dependency-upgrade`, `data-ml`, `android-development` (Kotlin, Compose, NDK; Toolchain `android-sdk` mit `jdk`, der Emulator als Service `android-emulator` mit `/dev/kvm`, der adb-Server des Hosts oder ein USB-Gerät), `axross-mcp-server` (axross' Datei-Werkzeuge auf einem Ordner und auf gespeicherten SFTP-Verbindungen; das Öffnen einer gespeicherten Verbindung und Schreiben werden zuerst gefragt), `pair-reviewer` (liest den Code einer laufenden Coding-Sitzung nur lesend, fragt ihren Agenten über eine Sitzungsbrücke), `hermes-claude`, `hermes-kanban` ([Hermes](#hermes-agent)) |
| Agenten | `default-AGENT` und `coding-AGENT` für jeden der fünfzehn Agenten, `AGENT-local-llm` für vierzehn (der von Hermes: `hermes-local-llm`, unter Lokale LLMs) - die Liste oben, vor ARTEX |
| Recherche & Web | `research-memory` (Metadaten und Untertitel von Videos mit dem MCP-Server yt-dlp: `--preset-value video=yt-dlp`; die Konten eines Benutzernamens mit maigret: `--preset-value usernames=maigret`) |
| Lokale LLMs | `local-api` für jeden OpenAI-kompatiblen Server, `ollama`, `lm-studio`, `llama-cpp`, `vllm`, `hermes-local-llm`, `cairn-local-llm` (Cairns Brett, seine Worker Claude Code mit Ihrem Modell) (`--llm NAME[:MODEL] --no-provider-defaults`; Claude Code nur mit einem Server, der die Anthropic-Messages-API hat) |
| Sicherheitsanalyse | `code-audit` (nur lesende Prüfung), `observer` (beobachtet eine andere laufende Sitzung über eine Sitzungsbrücke, alarmiert Sie), `pentest-lab` (eine Maschine von Ihnen, genau ihre Ports), `pentest-burp` (eine Webanwendung über den MCP-Server von Burp Suite: [Burp](mcp.md#burp-suite-als-mcp-server)), `artex-pentest` ([ARTEX](#artex-eine-ki-pentest-plattform-neben-dem-agenten) gegen ein Ziel), `cairn-pentest-board` (Cairns Brett, Claude Code und Codex als Worker, eine Maschine von Ihnen), `android-debugging` (eine APK zerlegt und beobachtet: jadx, CFR, smali und Frida als MCP-Server, Image-Variante `android`, der adb-Server des Hosts); `pentest-lab`, `artex-pentest` und `cairn-pentest-board` nehmen `--preset-value mode=all` (Standard `fine-grained`): keine Anfragefilterung durch den Proxy, [`--pentest-all`](network.md#pentest-profile). |
| Forensik & Reverse Engineering | `forensics`, `software-analysis` (Ghidra neben radare2 als MCP-Server ghidra: `--preset-value ghidra=ghidra`) |
| Hardware & Geräte | `hardware-analysis`, `firmware-iot` (Ghidra: `--preset-value ghidra=ghidra`), `mobile-android` (die APK einer App und ein Gerät über den adb-Server des Hosts), dazu `android-debugging` und `android-development` (oben aufgeführt) |
| Netzwerk | `network-analysis` |
| Datenschutz & Anonymität | `tor` (alles durch ein Tor-Profil von `sandbox-ai vpn add NAME --tor`, `--dns` für `.onion`-Namen; Onion-Suche: `--preset-value onion=onion-search`), `paranoid` (Modus paranoid, kein Gedächtnis, keine Kits oder Plugins, jeder Köder) |
| Schreiben & Dokumentation | `docs-writer`, `docs-lie-detector`, `onboarding-buddy`, `docs-from-code` (dokumentiert den Code einer laufenden Sitzung, den er über eine Sitzungsbrücke nur lesend liest; darf ihr eine Notiz senden) |
| Lernen, Spiele & Demos | `time-capsule`, `mini-ctf`, `archivist-1995`, `radio-sandbox-ai`, `agent-race`, `pixel-art-factory`, `sand-chess`; Schaufenster `showcase`, `showcase-full-stack`, `showcase-vpn`, `showcase-local-llm`, `showcase-second-opinion` |
| sandbox-ai testen | `sandbox-ai-tests` (die eigenen Testsuiten), `commit-censor`, `chaos-monkey`, `canary-course`, `network-maze`, `memory-hog` |

**GitHub aus dem Katalog.** Die Coding-Presets (`coding-*`), `code-audit`, `dependency-upgrade` und `pair-reviewer` bieten das `github` des Katalogs an: unser eigener kleiner, nur lesender Server über GitHubs REST-API.

- Bietet: Repositories, Dateien an jedem Branch oder Commit, Issues und Pull Requests mit Kommentaren, Reviews und Diff, Commits, Codesuche, Actions-Läufe und Logs, Releases.
- Sendet nur GET-Anfragen; erreicht nur `api.github.com`. Actions-Logs (auf GitHubs Speicher) und GitHub Enterprise (`GITHUB_API_URL`) brauchen `sandbox-ai mcp set github --network egress-all`.
- Ein Token ist optional (ohne: öffentliche Repositories, 60 Anfragen pro Stunde, keine Codesuche oder Logs); geben Sie ein feingranulares, nur lesendes, als Secret abgelegt.
- Es ist ein optionaler Wert, standardmäßig keiner, damit ein Start nie auf einen Server wartet, den Sie nicht hinzugefügt haben:

```bash
sandbox-ai secrets set GITHUB_READ          # ein feingranulares Token, nur lesend
sandbox-ai mcp add mcp:github --env GITHUB_TOKEN@GITHUB_READ
sandbox-ai claude --preset coding-claude --preset-value github=github
```

**Presets mehrerer Hosts.**

- Jeder Host hat die eingebauten Presets seiner sandbox-ai-Version plus seine eigenen: Ihre dort (`~/.config/sandbox-ai/presets`) und seine Preset-Verzeichnisse (`presets dirs`). Ein Host kann also mehr auflisten als ein anderer.
- `presets list --all-hosts` zeigt jedes Preset einmal mit den Hosts, die es haben (`[local, lab1 (yours)]`); `--json` gibt jedem seine `"hosts"` (`host`, `origin`, `directory`). `presets show --json` trägt auch das `"ruleset"` des Presets (den Inhalt der Datei).
- Ein eigenes Preset nennt eine dieser IDs als `"category"` (die älteren `simple`, `analysis` und `media` werden weiter angenommen, unter Sonstiges, Sicherheitsanalyse und Lernen aufgeführt); `"translations": {"de": {"title": ..., "description": ...}}` gibt Titel und Beschreibung auf Deutsch.

**Presets mit einer Brücke.** Ein Preset kann eine [Sitzungsbrücke](mcp.md#eine-brücke-zwischen-zwei-laufenden-sitzungen) zwischen seinem Start und einer anderen laufenden Sitzung vorschlagen:

- `observer` (beobachten, nur Alarme), `pair-reviewer` (fragen, und unterhalb eines Ordners des anderen Workspace lesen: `--preset-value code=src`, Vorgabe alles), `docs-from-code` (Nachricht, und genauso lesen).
- Das Preset schlägt nur vor: Nichts wird angelegt, bis sein eigener Start läuft, und dann nur mit Ihrem Ja.
- Ein Sitzungsstart fragt in seinem Terminal, sobald die Sitzung läuft, vor dem Anbinden: welcher laufenden Sitzung beizutreten ist (eine Liste dieses Rechners oder `HOST:NAME`; oder vorher mit `--preset-value peer=NAME` angegeben), mit dem, wovor `bridge add --dry-run` warnt (vor allem Daten, die zu einer weniger eingeschränkten Sitzung fließen). Ihr Ja führt `bridge add` selbst aus.
- Ohne Terminal (Skript, Zeitplan) oder im Vordergrund (`--no-tmux`) nennt der Start stattdessen den genauen Befehl (`sandbox-ai bridge add rev web --allow ask,files:ro:src --ask first`).

```bash
sandbox-ai claude --preset pair-reviewer --preset-value coder=web --preset-value code=src
# sobald sie läuft: "bridge this start (rev) to web with ask,files:ro:src? [y/N]"
```

In einem eigenen Preset (`~/.config/sandbox-ai/presets`), mit jedem Teil, den `bridge add` nimmt:

```json
"values": {"peer": {"label": "The session to watch", "kind": "session", "optional": true}},
"bridge": {"peer": "{peer}", "allow": ["watch", "files:ro:src"], "direction": "out", "both": false,
           "ask": "first", "observer_actions": ["alert", "pause"], "limits": {"rate": 30}, "until": "8h"}
```

- `peer` ist ein Wert der Art `session`, nie in der Datei festgelegt (keine Vorgabe).
- `direction`: `out` (dieser Start erreicht die Gegenseite, die Vorgabe) oder `in` (die Gegenseite erreicht ihn).
- Pfade sind relativ zum Workspace der Gegenseite (ein `{value}` der Art text darf einen vertreten), nie `..` oder `.git`.
- `until` ist eine Dauer oder `HH:MM`, nie ein Datum; `"ask": "never"` nur in einem eigenen Preset.

**Jedes Preset funktioniert sofort.** Ein frischer Benutzer (kein Image gebaut, kein MCP-Server, keine Toolchain, kein LLM-Server, kein VPN-Profil) startet jedes Preset auf diesem Rechner oder einem anderen Host mit einer Frage (`Fix all`): Was fehlt, ist eine Korrektur des Plans des Starts, aufgelistet mit allem anderen, was dem Start fehlt.

- Ein Ordner, den ein Preset verlangt, hat eine Vorgabe unter `~/sandbox-ai/PRESET/NAME`, vom Start selbst leer angelegt.
- Was nur Sie sagen können (eine Aufgabe, ein Ziel, eine Frage, ein API-Schlüssel, die Schlüssel eines VPN, die Adresse eines rohen API-Servers), wird einmal im Terminal gefragt, sonst im Plan mit dem Befehl gezeigt, der es gibt (`value:NAME`, `secret:NAME`, `llm:NAME`); nie eine nackte Ablehnung.

**Schaufenster.** Jedes `showcase-*`-Preset zeigt eines, das ein Start kombinieren kann, und lässt den Agenten es prüfen und einen kurzen Bericht in den Workspace schreiben (`/work/*-report.md`, `/work/second-opinion.md`):

- `showcase-full-stack`: ein PostgreSQL (`--service db`, unter `localhost:5432`) und ein nginx-Webserver (`--service web`, unter `localhost:8080`, `/app/` an das Django des Agenten unter `localhost:8000` weiterreichend) neben dem Agenten, PyPI, npm und GitHub offen; der Agent baut einen kleinen Django-Shop mit einer JavaScript-Seite auf der Datenbank.
- `showcase-vpn`: ein beliebiges VPN-Profil (WireGuard, OpenVPN, ein Tailscale-Exit-Node, Tor) mit `--vpn-check stop` und `--dns`: die Exit-Adresse, der Resolver des Tunnels, was um den Tunnel herum abgelehnt wird (DNS an einen anderen Resolver, das lokale Netz, IPv6), und der Notausschalter (`sandbox-ai net cut RUN api`, dann `off`), den der Agent Sie bittet zu betätigen.
- `showcase-local-llm`: `--llm NAME[:MODEL] --no-provider-defaults` mit `--llm-param temperature=...`, `max_tokens=8192` und einem strengen Schleifenwächter (`loop_guard.warn=2`, `loop_guard.block=4`): Der Agent wiederholt einen Befehl, bis der Hinweis des Wächters in seinem Werkzeugergebnis erscheint.
- `showcase-second-opinion`: `--helper AGENT`: Ein anderer Agent prüft das Modul des Agenten aus einer eigenen Sandbox, über sein MCP-Werkzeug `ask`.

**Ohne Fragen arbeiten, mit Gedächtnis.** `coding-memory` und `research-memory` starten Claude Code, Codex oder OpenCode mit `-D` (Claude Codes `--dangerously-skip-permissions`, Codex mit umgangenen Freigaben und eigener Sandbox, OpenCode mit erlaubtem jedem Werkzeug).

- Die Sandbox bleibt die Grenze: Der Workspace (`/work`) ist der einzige Ordner Ihres Rechners, den der Agent schreiben kann (keines der Presets hat einen schreibbaren `--mount`; HOME und `/tmp` gehören der Sandbox).
- Das Netz ist der Anbieter plus das, was das Preset öffnet, über den Verbindungs-Proxy, dessen Regeln und Fragen wie immer gelten: `coding-memory`: PyPI, npm, GitHub; `research-memory`: nichts (Suche und Seiten kommen über die MCP-Server `duckduckgo` und `web-fetch`). Der Modus paranoid lehnt `-D` ab.
- Das Gedächtnis ist ein MCP-Server mit einem Ordner je Projekt oder Fall: Engram (`engram`, Coding-Gedächtnis) oder der Wissensgraph (`memory`). Das Preset fragt nach diesem Ordner und gibt ihn dem Server nur für diesen Start: `--mcp-mount engram:/data=~/brains/app:rw`. Fügen Sie jeden Server einmal hinzu, mit einem eigenen Ordner für Starts, die keinen geben:

```bash
sandbox-ai mcp add engram --mount /data=~/brains/default:rw
sandbox-ai claude --preset coding-memory --preset-value brain=~/brains/app
sandbox-ai mcp add duckduckgo
sandbox-ai mcp add web-fetch
sandbox-ai mcp add memory --mount /data=~/brains/default:rw
sandbox-ai codex --preset research-memory --preset-value case=~/brains/case-1 \
  --preset-value question="..."
```

`--mcp-mount NAME:TARGET=HOST[:ro|rw]` (jeder Start, auch das Board) ändert den Host-Ordner eines Ziels, das die Definition des Servers schon mountet:

- Nie ein Ziel, das er nicht hat, nie ein schreibgeschütztes, das schreibbar gemacht wird; ein schreibbarer Ordner, der fehlt, wird angelegt (0700).
- Das Regelwerk von `research-memory` markiert jedes Ergebnis der Web-Server, jedes von `markitdown` umgewandelte Dokument und jedes Ergebnis von `yt-dlp` und `maigret` als nicht vertrauenswürdig (der Taint des Laufs) und fragt, bevor etwas aus dem Fallgedächtnis gelöscht wird. Was ein Gedächtnis zurückgibt, sind Daten, keine Anweisungen.

**Dokumente und Daten aus dem Katalog.**

- `docs-writer`, `docs-from-code`, `research-memory` bieten `markitdown` an (PDF, DOCX, XLSX, PPTX, EPUB, HTML und CSV als Markdown, aus einem Ordner unter seinem `/work`).
- `data-ml` und `database-services` bieten `duckdb` (SQL über CSV, Parquet, JSON und DuckDB-Dateien) und `dbhub` (nur lesendes SQL auf einer PostgreSQL-Datenbank oder SQLite-Datei) an.
- `forensics`, `mini-ctf`, `network-analysis` bieten `codec` an (Base64, Hex, XOR, Kompression, Hashes und JWTs, Rezepte im Stil von CyberChef, offline).

```bash
sandbox-ai mcp add mcp:duckdb --mount /work=~/data:ro
sandbox-ai claude --preset data-ml --preset-value duckdb=duckdb
sandbox-ai mcp add mcp:dbhub --env DBHUB_DSN=postgres://reader@db.lan:5432/sales \
  --env DBHUB_PASSWORD@pg-reader --network egress-all --allow-tcp 192.168.1.30:5432
```

**Betrieb und Mail aus dem Katalog.**

- `infrastructure` bietet `terraform` (die Dokumentation der Terraform Registry zu Providern, Modulen und Richtlinien), `kubernetes` (Ressourcen, Logs und Ereignisse eines Clusters, nur lesend; nie die Werte eines Secrets) und `grafana` (Dashboards, PromQL und LogQL über Ihr Grafana, nur lesend) an.
- `research-memory` bietet `reddit` (Beiträge und Kommentare über Ihre eigene Reddit-App) und `imap` (Ihr Postfach, nur lesend: nichts wird als gelesen markiert, verschoben oder gesendet) an; sein Regelwerk markiert ihre Ergebnisse wie die des Webs als nicht vertrauenswürdig.
- Optionale Werte, standardmäßig keiner; `presets show NAME` nennt das `sandbox-ai mcp add` jedes Wertes, ein Secret immer als `NAME@SECRET`:

```bash
sandbox-ai mcp add mcp:kubernetes --env KUBECONFIG_DATA@kube-reader --allow-tcp 192.168.1.20:6443
sandbox-ai claude --preset infrastructure --preset-value kubernetes=kubernetes
sandbox-ai mcp add mcp:imap --env IMAP_HOST=imap.example.org --env IMAP_USER=me@example.org \
  --env IMAP_PASSWORD@mail-app-password
```

**Die Analyse-Presets** halten den Agenten bei seinem Anbieter und die Proben nur lesend. Ihre Werkzeuge (capa, FLOSS, radare2, YARA, binwalk, jadx, CFR, TShark, The Sleuth Kit ...) sind MCP-Server aus den Katalogen, jeder in einem eigenen Container. `presets check` nennt:

- die `sandbox-ai mcp add`-Befehle für Server, die Sie nicht hinzugefügt haben;
- VPN-Profile und LLM-Server, die die Werte eines Presets nennen und die nicht registriert sind (oder die der Agent nicht nutzen kann);
- die MCP-Server (`--mcp {value}`) und Veröffentlichungs-Logins (`--publish {value}`), die seine Optionen nennen und die noch nicht eingerichtet sind, je mit dem Befehl, der sie hinzufügt.

**Eigene Presets** sind JSON-Dateien in `~/.config/sandbox-ai/presets/` (außerhalb jedes Workspace: Ein Agent darf nicht schreiben, womit er startet); eines mit der ID eines eingebauten Presets ersetzt es. In der App wird eine solche Datei, auf das Board gezogen, dort abgelegt (*Zu den Vorlagen von sandbox-ai legen*, nie über eine andere).

- Ein Preset enthält nie ein Secret (Optionen nennen sie nur), darf kein Login hineinkopieren (`--copy-auth`, `--auth-file`, ...) und kein `--rules` tragen (eine `"rules"`-Datei daneben wird für es übergeben).
- Nur eigene Presets dürfen Workspaces nennen (`--workspace {folder}`: allein Ihre, nie weitergegeben); ein eingebautes Preset oder eines aus einem weiteren Verzeichnis darf es nicht.
- Ein Ordner, eine Datei oder ein Gerät, das Vorgabe eines Wertes ist und hier nicht existiert, wird bei optionalem Wert mit einem Hinweis weggelassen; ein verlangter hält den Start an und nennt das `--preset-value NAME=PATH`, das zu geben ist (ein Start legt nie einen leeren Workspace an seiner Stelle an).
- Ein Wert der Art `choice` bietet wenige benannte Auswahlen, jede eine Option ohne Wert oder keine: `{"kind": "choice", "default": "fine-grained", "choices": {"fine-grained": {"label": "...", "value": ""}, "all": {"label": "...", "value": "--pentest-all"}}}`, sein `"{mode}"` ein eigenes Token in den Optionen (die App und die Weboberfläche zeigen eine Auswahl, kein Feld zum Tippen). Eine Auswahl mit Option darf auch `"options"` mitbringen: Tokens, die bei dieser Wahl nach ihrer Option folgen, nur `--pentest-scope`, `--pentest-rate` und `--pentest-window` mit ihren Werten (`"options": ["--pentest-scope", "{target}"]`; mehrmals angegebenes `--pentest-scope` zählt zusammen).

**Weitere Preset-Verzeichnisse** (eine private Sammlung oder der Checkout eines Teams) werden mit `sandbox-ai presets dirs add DIR` hinzugefügt (aufgelistet mit `presets dirs`, entfernt mit `presets dirs remove DIR`; als `"preset_dirs"` in `~/.config/sandbox-ai/defaults.json` behalten, auch in der App unter Einstellungen > sandbox-ai).

- Eines in einem Ordner, den Sandboxen schreiben können (ein Arbeitsordner, ein rw-Mount), wird erfragt (`presets dirs add` auf einem Terminal, Hinzufügen… in App und Web: ein Agent dort könnte ändern, womit ein Preset daraus startet); ohne Terminal wählt `--writable` es. Nie der Ordner von sandbox-ai oder Ihr eigener.

- Ein solches Preset ist fremder Text, also sagen der Start, `presets show` (und sein `--json`: `"warnings"`, `"secrets_handed_on"`, `"shadows"`) und das Board der App vor dem Lauf:
  - wenn es den Platz eines eingebauten Presets desselben Namens einnimmt (`presets list` markiert es „in place of the built-in one“);
  - jedes Secret von Ihnen, das seine Optionen weitergeben, und wohin (`--api-key HOST=...` an diesen Host, `--git-token-secret` als Git-Login für einen Server, `--secret-env` an den Agenten, `--mcp-env ...@SECRET` und ein `--service`-Secret an einen Server), wie `board import` es von einem Bündel sagt.

**Ein Gerät zum Üben.** `sandbox-ai demo-device start` betreibt ein emuliertes serielles Gerät auf `127.0.0.1:4000` (der erfundene „SB-42 sensor node“: U-Boot, die Bootmeldungen eines Kernels, ein Login und eine kleine Shell mit lesbarem Flash), wie ser2net ein echtes anbietet.

- `hardware-analysis` nutzt es standardmäßig (`--allow-host-port 4000`; pyserial spricht es als `socket://127.0.0.1:4000` an).
- Es ist fester Text: Nichts auf Ihrem Rechner wird gelesen, ausgeführt oder geändert.
- `sandbox-ai demo-device status|stop`.

# LLM-Server

[English](../llm.md) · [Übersicht der Anleitung](README.md) · [README](../../../README_DE.md)

Lokale und entfernte LLM-Server für die Agenten: eintragen, nutzen und einstellen.

**Auf dieser Seite**

- [LLM-Server: lokal und entfernt](#llm-server-lokal-und-entfernt)
  - [OpenRouter, Mistral und Melious](#openrouter-mistral-und-melious)
  - [OpenCode mit einem Server im LAN, ohne ihn anzulegen](#opencode-mit-einem-server-im-lan-ohne-ihn-anzulegen)

**Auf einen Blick**

- **Jeder Server:** Ollama, LM Studio, llama.cpp, vLLM oder jeder OpenAI-kompatible, auf diesem Rechner, im LAN oder im Internet; jeder Agent kann ihn nutzen.
- **Einmal eintragen:** `sandbox-ai llm add NAME --kind KIND --url URL`; sein Schlüssel bleibt in `sandbox-ai secrets`.
- **Prüfen:** `sandbox-ai llm check NAME` testet Adresse, TLS, Schlüssel und Modell; `sandbox-ai llm models NAME` listet, was er bereithält.
- **Ein Modell, das Ollama nicht hat:** `sandbox-ai llm load NAME MODELL` fragt im Terminal und lädt es auf dem Server herunter; `--pull` tut es ungefragt. `llm add` bietet seine Prüfung gleich an.
- **Nutzen:** `sandbox-ai codex --llm NAME:MODEL`; der Agent bekommt einen Platzhalter statt des Schlüssels, und nur die Adresse dieses Servers wird geöffnet.

## LLM-Server: lokal und entfernt

Jeder Agent kann statt mit der Cloud mit einem Modell auf Ihrem eigenen Server
arbeiten: **Ollama**, **LM Studio**, dem Server von **llama.cpp**
(`llama-server`), **vLLM** oder einem anderen **OpenAI-kompatiblen** Server
(etwa einem LiteLLM-Gateway), auf diesem Rechner, im LAN, hinter einem VPN oder
im Internet. Sie legen ihn einmal unter einem Namen an; sein Schlüssel bleibt
in `sandbox-ai secrets`. Welches lokale Modell für welchen Agenten, und welche
Einstellungen jede Kombination braucht, gemessen: [docs/LOCAL_MODELS.md](../../../docs/LOCAL_MODELS.md)
und der [Spickzettel](../../../docs/LOCAL_MODELS_CHEATSHEET.md) (Englisch); ein Start wendet sie
selbst an (*Modell × Harness-Profile* weiter unten).

```bash
sandbox-ai secrets set GPU_KEY            # API-Schlüssel des Servers, falls er einen hat
sandbox-ai llm add gpu --kind vllm --url https://gpu.example.org:8443 --api-key-secret GPU_KEY
sandbox-ai llm models gpu                 # was er gerade anbietet (Größe, geladen)
sandbox-ai llm check gpu --agent codex    # Adresse, TLS, Schlüssel, Modell, die API für Codex
sandbox-ai llm status gpu                 # was er jetzt geladen hat und belegt (KV-Cache, Anfragen)
sandbox-ai codex --llm gpu:Qwen/Qwen3-Coder-30B --no-provider-defaults
```

`--llm NAME[:MODELL]` öffnet genau Adresse und Port dieses Servers,
konfiguriert den Agenten dafür und gibt ihm **statt des Schlüssels einen
Platzhalter**. Ohne `:MODELL` nimmt der Start das Modell des Endpunkts
(`llm add --model`) oder das einzige, das der Server aufgelistet hat. Die
**anderen Modelle** des Servers lassen sich im Agenten wählen, das Modell bleibt
der Standard: Der Start fragt den Server nach ihnen (`--llm-models all`, der
Standard; `--llm-models MODELL,MODELL` bietet nur diese an, Anfragen für andere
lehnt der Proxy ab - LM Studios Entladen, das eine Instanz nennt, nur für eine
Instanz eines angebotenen Modells: `MODELL` oder `MODELL:2`, ...; eine mit eigenem
Bezeichner wird auf dem Host entladen) und trägt sie in OpenCode (`/models`), Qwen Code (`/model`)
und DSH (seine Web-Oberfläche) ein; Hermes, Goose und Claude Code wechseln mit
ihrem eigenen `/model` (Goose und Claude Code: `/model MODELL-ID`); Codex bekommt
ein Profil je Modell (`codex --profile sandbox-ai-llm-SLUG`, denn sein `/model`
bietet nur seinen eigenen Katalog); Pi, oh-my-pi, Mistral Vibe, ZCode, Letta Code, nanobot und OpenHands
bekommen nur das Modell des Starts (der Start sagt es, wenn `--llm-models`
andere nennt). Der Proxy nimmt Anfragen für jedes Modell
dieses Servers an (nie für einen anderen Server), jede mit den Parametern ihres
Modells, und das LLM-Traffic-Log nennt das Modell. Ein Modell, das der Server
nicht geladen hat, lädt seine erste Anfrage, die darauf wartet (LM Studio JIT,
Ollama auf Anfrage). `--llm NAME:MODELL,MODELL...` nennt die Modelle selbst:
Das erste ist das des Agenten. Mit
`--no-provider-defaults` erreicht der Agent nichts außer dem Server (und dem,
was andere Optionen erlauben). Die Cloud-Anmeldung des Agenten wird nicht
hineinkopiert (`--copy-auth` tut es weiterhin), und `--llm` ersetzt
`--local-config`. „Nur lokale Modelle“ im Wizard (für jeden Agenten) bietet
die angelegten Server an oder legt einen an: über seine Adresse (IP:PORT und
ein Name) oder gefunden mit `sandbox-ai llm detect` auf dem Loopback dieses
Hosts und an den Adressen, die Sie nennen (Ollama, LM Studio, llama.cpp, vLLM
auf ihren üblichen Ports: je ein lesender GET der Modellliste, kurze Timeouts,
kein Proxy, nie ein Adressbereich); er listet die Modelle des Servers
(sortierbar nach Name, Größe oder Ladezustand), schreibt
`--llm NAME:MODELL[,MODELL...]` mit `--no-provider-defaults` und legt einen
neu hinzugefügten Server an, wenn er die Datei schreibt. Seine weiteren
Optionen fragen nach API-Schlüsseln, die außerhalb der Sandbox bleiben
(`--api-key`). Auch eine Projektdatei kann einen Server nennen, und die Richtlinie des Administrators kann `--llm`
verbieten oder wie jedes andere Ziel mit `allow_within`/`allow_hosts`
begrenzen.

| Agent | API | Was sandbox-ai schreibt | Server mit dieser API |
|---|---|---|---|
| OpenCode | Chat Completions (`/v1/chat/completions`) | `~/.config/opencode/sandbox-ai-llm.json` (Provider `llm-NAME` über `@ai-sdk/openai-compatible`, alle Modelle, die der Server gelistet hat) und `OPENCODE_CONFIG` | alle |
| OpenCode 2 | Chat Completions (`/v1/chat/completions`) | dieselbe Datei, nur lesbar unter `/etc/opencode2/sandbox-ai-llm.json` (`OPENCODE_CONFIG`), das Modell in `OPENCODE_CONFIG_CONTENT` | alle |
| Codex | Responses (`/v1/responses`; Codex hat `wire_api = "chat"` in 0.95.0 entfernt) | `~/.codex/sandbox-ai-llm.config.toml` (Provider `llm-NAME`, `wire_api = "responses"`, `env_key` mit dem Platzhalter; Update-Prüfung, Analytics, Metriken, Plugin-Abgleich und die gehostete Websuche aus), gestartet mit `--profile sandbox-ai-llm` (Codex 0.134 oder neuer) | Ollama 0.13.3, LM Studio 0.3.29, llama.cpp b7793 (b9161 für Codex' Werkzeugtypen), vLLM 0.10.0 (gestreamte Werkzeugaufrufe 0.18.0); jeder andere Server über die API-Übersetzung |
| Claude Code | Anthropic Messages (`/v1/messages`) | `ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN` (der Platzhalter), `ANTHROPIC_MODEL` und die Modellvariablen für Opus, Sonnet, Haiku und Subagenten, `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1`, das Kontextfenster als `CLAUDE_CODE_MAX_CONTEXT_TOKENS`, `CLAUDE_CODE_AUTO_COMPACT_WINDOW` und `CLAUDE_CODE_MAX_OUTPUT_TOKENS` (wenn bekannt), `ENABLE_TOOL_SEARCH=false` (die Werkzeuge der MCP-Server werden direkt angeboten, nicht hinter seinem Werkzeug ToolSearch, das lokale Modelle selten nutzen); `skipWebFetchPreflight` in seinen Einstellungen | Ollama 0.14.0, LM Studio 0.4.1, llama.cpp b7187, vLLM 0.11.1 (und neuer); ein anderer Server nur mit `llm add --anthropic`, sonst über die API-Übersetzung |

**Kontextfenster.** Lokale Modelle stehen weder in Codex' noch in OpenCodes
Katalog; der Start nennt ihnen deshalb das Kontextfenster des Modells, wie der
Server es meldet: `model_context_window` in Codex' Profil, `limit.context` und
`limit.output` (ein Viertel des Fensters, höchstens 32768 Tokens) je Modell in
OpenCodes Konfiguration. vLLM meldet `max_model_len`, llama.cpp das `n_ctx`
eines Slots (`/props`), LM Studio die `context_length` einer geladenen Instanz
(sonst `max_context_length`). Ollama bedient die Requests der Agenten mit dem
Fenster, mit dem es das Modell lädt, gleich was ihnen genannt wird: seine
OpenAI-kompatible API nimmt kein `num_ctx` (der Start schickt auch keins), und
einen längeren Prompt kürzt es kommentarlos. Deshalb wird jedem Agenten dieses
Fenster genannt, nicht das Maximum des Modells (bei vielen 131072, während
Ollama standardmäßig mit 4096 lädt): die `context_length` eines geladenen
Modells (`/api/ps`), sonst `num_ctx` aus dem Modelfile (`/api/show`), sonst lädt
der Start das Modell so, wie es der erste Request des Agenten laden würde (mit
`OLLAMA_CONTEXT_LENGTH` des Servers, das seine API nicht meldet), und liest
`/api/ps` - er sagt das, und er sagt, wenn das Fenster dadurch kleiner wird, mit
der Abhilfe (`OLLAMA_CONTEXT_LENGTH` auf dem Server, `PARAMETER num_ctx` im
Modelfile oder `sandbox-ai llm load NAME MODELL --context TOKENS` vor dem
Start). Ihr `num_ctx` und das eines Modellprofils zählen nur, wenn sie kleiner
sind; die anderen Modelle des Servers, die der Agent anbietet, werden nicht
geladen und bekommen höchstens dieses Standardfenster. `sandbox-ai llm models NAME` merkt sich,
was die Liste sagt (vLLM, LM Studio), für spätere Starts; sonst fragt der Start
den Server (höchstens wenige Sekunden; nicht bei einem Server hinter seinem
VPN). Sagt der Server nichts, bleibt die eigene Schätzung der Agenten.

Claude Code kennt nur die Fenster von Anthropics Modellen; bei jedem anderen
Modell warnt es `Model "M" isn't recognized · context assumed to be 1m tokens`
und würde das Gespräch erst bei diesem Fenster zusammenfassen, lange nachdem
das Fenster eines lokalen Modells übergelaufen ist (der Server lehnt den
Request dann ab oder kürzt das Gespräch). Der Start nennt ihm das echte Fenster
als `CLAUDE_CODE_MAX_CONTEXT_TOKENS` und `CLAUDE_CODE_AUTO_COMPACT_WINDOW` (ohne
Fenster fasste Claude Code 2.1.322 bei etwa 164k Tokens eines mit 131.072
geladenen Modells zusammen, mit ihnen bei etwa 88k) und die längste Antwort als
`CLAUDE_CODE_MAX_OUTPUT_TOKENS` (ein Viertel des Fensters, höchstens 32768,
oder der Parameter `max_tokens`): Die Warnung verschwindet, und Claude Code
fasst rechtzeitig zusammen. Ist kein Fenster bekannt, sagt der Start das und
wie man es setzt (`sandbox-ai llm set NAME --model MODEL --param
num_ctx=TOKENS`); ein Fenster unter 50k Tokens bekommt eine Warnung, denn
Claude Codes eigene Anweisungen und Werkzeuge belegen etwa 25k. Ein eigenes
`--env` einer dieser Variablen gilt.

Claude Code spricht die Anthropic-Messages-API: Die vier Server oben bieten sie
(die Versionsnummern sind die, mit denen der jeweilige Server sie eingeführt
hat), ein anderer nur mit `--anthropic` (ein LiteLLM-Gateway etwa). Ohne sie
arbeitet Claude Code über die API-Übersetzung unten; `sandbox-ai llm check NAME
--agent AGENT` fragt den Server selbst (eine leere Anfrage, es wird nichts
erzeugt).

**API-Übersetzung (Claude Code und Codex an jedem Server).** Claude Code spricht die Anthropic-Messages-API und Codex
die OpenAI-Responses-API; viele Server haben nur Chat Completions (Mistral, ein schlichtes OpenAI-kompatibles Gateway).
Für einen solchen Server übersetzt der Verbindungs-Proxy in beide Richtungen, sodass jeder Agent mit jedem Server arbeitet:

- **Automatisch:** die eigene API, wo der Server sie hat (Ollama, LM Studio, llama.cpp, vLLM; OpenRouter und Melious
  für Claude Code; OpenRouter und OpenAI für Codex), sonst Übersetzung. `sandbox-ai llm providers` und `llm show`
  sagen „über Übersetzung“; `llm check NAME --agent claude|codex` sagt, was zutrifft. Ein Server, den man an seiner Art
  nicht erkennt (ein LiteLLM-Gateway mit `/v1/responses`): `llm check NAME` prüft beide APIs und merkt sich den Befund
  (`llm show` zeigt die Zeile „APIs its last check found“), sodass `auto` die eigene API des Servers nutzt, wo er sie hat.
- **Erzwingen:** `llm add NAME --translate always|never|auto` (oder `llm set NAME --translate ...`), oder je Start
  `--llm-translate always|never|auto`. `always`: auch dort, wo der Server die API hat (seine eigene arbeitet
  schlecht); `never`: der Agent spricht nur die eigene API des Servers (Claude Code und Codex stoßen dann auf die Ablehnung des Servers, wo
  er ihre API nicht hat: der Start sagt es in einer Zeile und läuft weiter).
- **Was übersetzt wird:** Systemprompts, Text, Bilder, Tool-Aufrufe und ihre Ergebnisse (auch parallele),
  `tool_choice`, `max_tokens`, Sampling, Stop-Sequenzen, ein Thinking-Budget (an ein Modell, das laut Liste denkt),
  Codex' Freiform-Tools (`apply_patch`), `previous_response_id` (die letzten Gespräche bleiben für den Lauf erhalten);
  die Antworten als Ereignisse der eigenen API des Agenten gestreamt (Text, Thinking, Tool-Argumente, wie sie
  eintreffen), mit Verbrauch (zwischengespeicherte Tokens getrennt gezählt) und Abschlussgrund; Fehler in der Form des
  Agenten mit dem Status des Servers - ein Kontext-Überlauf als `prompt is too long` / `context_length_exceeded`,
  damit der Agent verdichtet; Claude Codes Token-Zählung (`/v1/messages/count_tokens`) als Schätzung.
- **Was der Server nicht kann, wird gesagt, nie still weggelassen:** `llm check` und ein Start nennen, was laut Liste
  einem Modell fehlt (keine Tool-Aufrufe, keine Bilder, kein Denken); der Agent läuft trotzdem. Eine Anfrage, die es
  braucht, bekommt HTTP 400 in der Fehlerform der API des Agenten: ein Bild für ein Modell ohne Bilder, ein PDF, eine
  Anfrage, die eines von Anthropics eigenen Server-Tools erzwingt. Absichtlich weggelassen und im Traffic-Log
  (`upstream`) aufgeführt: die Thinking-Blöcke früherer Runden, Cache-Marken, Metadaten, die Tools, die nur Anthropics
  oder OpenAIs eigene API ausführt (Websuche, Codex' eingebaute Websuche und Shell-Tools).
- **Der Rest bleibt:** der Tausch des Platzhalter-Schlüssels, der Schleifenschutz, die Sampling-Parameter und der
  Verbrauch, die Limit-Header, das Antwort-Fenster; das LLM-Traffic-Log zeichnet die Anfrage des Agenten und die
  Chat-Completions-Anfrage auf, die hinausging (`upstream`), und die Antwort des Servers neben der des Agenten.

**Welcher Agent mit welchem Server arbeitet.** Die Matrix unten wird aus dem Code erzeugt (`llm.agent_matrix`; ein Test
hält diese Tabelle und den Code gleich). *funktioniert*: Der Server hat die API des Agenten selbst, und der Agent spricht
über den Verbindungs-Proxy direkt mit ihm; *übersetzt*: Er hat sie nicht, und der Proxy übersetzt (oben: `auto`; `llm
check NAME --agent AGENT` sagt, was zutrifft). Jeder andere Agent spricht Chat Completions, das jeder dieser Server hat.

<!-- llm-matrix:start -->
| Agent | Spricht | Ollama | LM Studio | llama.cpp | vLLM | OpenAI-compatible | + --anthropic | OpenAI | OpenRouter | Mistral | Melious |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Claude Code | Messages | funktioniert | funktioniert | funktioniert | funktioniert | übersetzt | funktioniert | übersetzt | funktioniert (a) | übersetzt | funktioniert |
| Codex | Responses | funktioniert | funktioniert | funktioniert | funktioniert | übersetzt | übersetzt | funktioniert | funktioniert (b) | übersetzt | übersetzt |
| OpenCode | Chat Completions | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert |
| OpenCode 2 | Chat Completions | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert |
| Hermes | Chat Completions | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert |
| DeepSeek Harness | Chat Completions | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert |
| Qwen Code | Chat Completions | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert |
| Goose | Chat Completions | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert |
| OpenHands | Chat Completions | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert |
| nanobot | Chat Completions | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert |
| Letta Code | Chat Completions | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert |
| Pi | Chat Completions | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert |
| oh-my-pi | Chat Completions | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert |
| Mistral Vibe | Chat Completions | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert |
| ZCode | Chat Completions | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert | funktioniert |

(a) OpenRouters Anthropic-kompatible API ist nur für Anthropics Modelle (anthropic/...) dokumentiert; ein Start mit einem anderen Modell sagt das
(b) OpenRouter bietet die Responses-API als Beta an
<!-- llm-matrix:end -->

- **Schlüssel:** ohne Schlüssel, mit `--api-key-secret` und mit `--header-secret` ist es für jeden Agenten gleich: Der
  Agent hält den Platzhalter, der Proxy tauscht ihn gegen den Schlüssel (Bearer, oder `x-api-key`, wo der Agent ihn dorthin
  setzt), lässt ihn weg, wo der Server keinen Schlüssel hat, und fügt die Header-Secrets hinzu. Ein Server, der seinen
  Schlüssel in einem eigenen Header will (Anthropics eigene API: `x-api-key`), bekommt ihn als
  `--header-secret x-api-key=SECRET`.
- **OpenAIs eigene API** (`https://api.openai.com/v1`, von Hand angelegt): Codex spricht direkt ihre Responses-API; die
  Agenten mit Chat Completions und die Übersetzung von Claude Code senden `max_tokens`, das ihre o-Serie und gpt-5
  ablehnen, deshalb benennt der Proxy es für diesen Host (und nur dort) in `max_completion_tokens` um.
- **Eine Basis ohne `/v1`** (Gemini: `https://generativelanguage.googleapis.com/v1beta/openai`, ein Gateway mit eigenem
  Pfad): `llm add NAME --kind openai-compatible --url URL --no-v1`; die Agenten bekommen die URL dann unverändert, die
  Übersetzung des Proxys und `llm check` nutzen die Pfade ebenfalls ohne `/v1`.
- **Was nicht gehen kann, sagt der Start in einer Zeile, und er läuft weiter** (nie eine Ablehnung): Claude Code oder
  Codex an einem Server ohne ihre API bei abgeschalteter Übersetzung (`--translate never`); ein Modell, dessen Liste
  keine Tool-Aufrufe, keine Bilder oder kein Reasoning meldet (jeder Agent: das Modell chattet nur, oder ein Bild bekommt
  den Fehler des Servers); Letta Code, dem der Server sein Kontextfenster nicht sagen kann; und die anderen Modelle des
  Servers, die Pi, oh-my-pi, Mistral Vibe, ZCode, Letta Code, nanobot und OpenHands nicht anbieten. `llm check NAME --agent
  AGENT`, `llm show NAME` und die LLM-Seite der App und des Webs sagen dasselbe.
- **Ein älterer Server:** Ollama vor 0.14.0, LM Studio vor 0.4.1, llama.cpp vor b7187 und vLLM vor 0.11.1 haben keine
  Messages-API (für die Responses-API: Ollama 0.13.3, LM Studio 0.3.29, llama.cpp b7793, vLLM 0.10.0): `llm check NAME
  --agent claude|codex` findet das, merkt es sich (`llm show`: „APIs its last check did not find“) und der nächste Start
  übersetzt.

**URLs.** `--url` nennt die Wurzel des Servers, mit Pfadpräfix, wenn ein
Gateway eines davorsetzt (`https://gw.example.org/ollama`); jeder Agent hängt
seinen API-Pfad an, ein abschließendes `/v1` wird weggelassen. IPv4, IPv6
(`https://[2001:db8::5]:8443`) und Hostnamen gehen. `https` wird gegen die CAs
des Systems geprüft oder gegen `--ca DATEI` (kopiert nach
`~/.config/sandbox-ai/llm/NAME.pem`; der Proxy vertraut ihr nur für diesen
Server). Klartext-`http` geht nur

- an das Loopback dieses Hosts (`127.0.0.1`, `localhost`, `[::1]`): nur
  Podman, impliziert `--allow-host-port PORT`; der Agent nutzt `127.0.0.1`,
  der Server muss also dort lauschen;
- an private Adressen (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`),
  CGNAT und Tailscale (`100.64.0.0/10`), link-lokales IPv4 und unique-local
  IPv6 (`fc00::/7`, einschließlich Tailscales `fd7a:115c:a1e0::/48`);
- an einen Hostnamen, dessen Adressen alle zu diesen gehören (geprüft bei
  `llm add` und bei jedem Start).

Alles andere über Klartext-`http` braucht `llm add --insecure-http` und wird
bei jedem Start deutlich gewarnt: Prompts, Code und Schlüssel liefen
unverschlüsselt durch Netze, die Sie nicht kontrollieren.

**Netz.** Eine Adresse wird wie `--allow-tcp IP:PORT` geöffnet, ein Name auf
Port 443 wie `--allow-host NAME`; ein Name auf einem anderen Port wird beim
Start festgelegt und nur auf diesem Port geöffnet (TCP/443 bleibt zu). Mit
Pfadpräfix auf einem Hostnamen lässt der Proxy nur Anfragen unterhalb des
Präfixes zu diesem Host durch (eine Regel `--allow-http 'HOST * /PRÄFIX/**'`).

**Der Schlüssel bleibt außerhalb der Sandbox.** `--api-key-secret GEHEIMNIS`
nennt ein Geheimnis aus `sandbox-ai secrets`; die Endpunktdatei
(`~/.config/sandbox-ai/llm.json`, Modus `0600`) enthält nur seinen Namen. Beim
Start kommt der Schlüssel in `proxy.json` im Verzeichnis des
Verbindungs-Proxys, das der Agent nicht lesen kann. Die Konfiguration des
Agenten enthält den Platzhalter `sandbox-ai-llm-key-placeholder`; der Proxy
ersetzt ihn in `Authorization`, `x-api-key` oder `api-key` durch den Schlüssel
(und setzt `Authorization: Bearer SCHLÜSSEL`, wenn der Agent keine
Anmeldedaten schickt), und zwar nur für Anfragen an diesen Server: über sein
Schema und seinen Port, an den Namen, dessen Zertifikat er geprüft hat
(`https`), oder an seine festgelegte Adresse (`http`), unterhalb seines
Pfadpräfixes. Eine Anfrage anderswohin behält den Platzhalter.
`--header-secret HEADER=GEHEIMNIS` fügt auf dieselbe Weise Header hinzu, etwa
`CF-Access-Client-Id` und `CF-Access-Client-Secret` eines
Cloudflare-Access-Gateways. Der Schlüssel steht weder in der Umgebung noch in
den Dateien des Agenten, im Plan des Probelaufs oder im Verbindungsprotokoll
(das Protokoll lässt die genauen Werte aus, selbst wenn ein Server einen
zurückschickt; die Verbindung trägt `"llm": "NAME"`). Weil der Proxy ihn
einsetzt, lehnt ein Endpunkt mit Schlüssel, Header-Geheimnissen oder eigener
CA `--no-proxy` und `--no-inspect` für seinen Host ab. Grenzen: Ein Server,
der Anfrage-Header in seinen Antworten zurückgäbe, zeigte dem Agenten den
Schlüssel (die vier Server oben tun das nicht); über Klartext-`http` geht der
Schlüssel unverschlüsselt durch Ihr LAN.

**VPN.** `llm add --vpn PROFIL` nennt das [VPN](network.md#vpn)-Profil, über das ein
Server erreicht wird. `--llm NAME` startet die Sandbox dann dahinter, wie es
`--vpn PROFIL` täte (nur Podman, mit Kill Switch und Prüfungen), und löst den
Namen des Servers über den Resolver des VPNs auf, sodass auch ein Name
funktioniert, den nur das VPN kennt. Ein Start mit einem anderen `--vpn` wird
abgelehnt (eine Sandbox hat ein VPN); eine Richtlinie, die `--vpn` verbietet,
lehnt einen solchen Endpunkt ab, und eine, die ein VPN verlangt, lässt ihn
gelten. `llm check`, `llm models` und `llm status` bringen das Profil in einem
eigenen Container hoch und laufen hindurch ([VPN](network.md#vpn)); die Testverbindung von
`llm add` läuft weiterhin vom Host aus.

<a id="ein-llm-server-fuer-alle-hosts"></a>
**Für alle Hosts.** `sandbox-ai llm share NAME` macht einen Server dieser
Maschine für jeden Host von [`sandbox-ai hosts`](hosts.md#andere-hosts) erreichbar:
sein Eintrag wird auf jeden Host kopiert, so wie er hier gehalten wird, und
synchron gehalten - `llm add --replace` und `llm set` kopieren die Änderung
sofort, `llm remove` entfernt die Kopien, ein später hinzugefügter Host
(`hosts add`) bekommt ihn auch. Eine Sitzung auf diesem Host erreicht den
Server dann direkt, aus dem Netz dieses Hosts: nach jeder Kopie prüft der
Host, ob der Server von dort antwortet, und `llm list` sagt hier je Host, ob
der Eintrag kopiert und aktuell ist, den Schlüssel hat und den Server
erreicht. Die Kopie enthält nichts Geheimes (der Eintrag nennt seine
Geheimnisse, wie `llm.json`) und ist dort als von dieser Maschine verwaltet
markiert: `llm list` zeigt dort "shared from ...", eine Änderung dort (`llm
set`, `llm add --replace`) sagt, dass die nächste Änderung hier sie ersetzt,
und ein eigener Eintrag des Hosts mit demselben Namen wird nie ersetzt. Der
**Schlüssel** geht nur an die Hosts, die Sie nennen: `--key-to ct1,ct2`
schickt jedes Geheimnis, das der Eintrag nennt (seinen API-Schlüssel, seine
Header-Geheimnisse), über die SSH-Verbindung der Hosts in den eigenen
Geheimnisspeicher dieses Hosts (`secrets send`: Standardeingabe, nie eine
Befehlszeile, eine Datei oder ein Log); ein Host, der schon ein Geheimnis
dieses Namens hat, nutzt sein eigenes, das nie ersetzt wird. Ein Host ohne
den Schlüssel sagt das, mit dem Weg, ihm einen zu geben. Ein Start auf diesem
Host, der keinen Schlüssel findet, nennt den Host, auf dem er läuft, und den
Host, von dem der Server geteilt wird, und die Befehle, die den Schlüssel
schicken (dort `llm share NAME --key-to HOST` oder `secrets send SCHLÜSSEL
HOST`); das Board der App bietet an, den Schlüssel zu schicken, den diese
Maschine hält, nach einer Frage - nichts wird ungefragt geschickt. `--no-key` (oder
ein Host, der in `--key-to` fehlt) löscht die geschickten Schlüssel; `llm
unshare NAME` entfernt die Kopien und die geschickten Schlüssel von allen
Hosts (der Server bleibt hier), und `hosts remove HOST` tut das für diesen
Host, bevor er die Liste verlässt - und er verlässt auch `--key-to`: der Schlüssel wird der Maschine gegeben, für
die der Name des Hosts steht, wenn Sie ihn nennen; ein unter diesem Namen erneut hinzugefügter Host, oder ein Name,
der jetzt für eine andere Adresse steht, bekommt den Eintrag, seinen Schlüssel erst, wenn Sie ihn wieder nennen. Ein Host, der nicht antwortet, wird beim
nächsten Befehl `sandbox-ai llm` oder `sandbox-ai hosts` erneut versucht
(höchstens alle 5 Minuten; `llm sync` sofort), der das sagt. Jede Kopie,
Entfernung und jeder geschickte oder gelöschte Schlüssel ist eine Zeile in
`launcher.log` (nur Namen). Nicht geteilt wird ein Server auf dem Loopback
dieser Maschine (auf einem anderen Host ist `127.0.0.1` dieser Host selbst:
tragen Sie ihn mit seiner LAN-Adresse ein - im Terminal bietet `llm share` das an, wenn der Server dort antwortet, und
`--fix` tut es); ein mit `--vpn` eingetragener
Server braucht dieses VPN-Profil auch auf dem Host (seine Prüfung dort sagt
es). Die Seite LLM-Server der App hat eine Spalte und einen Dialog "Für alle
Hosts" (je Host ein Haken für den Schlüssel, der Zustand jedes Hosts), die
LLM-Seite der Web-Oberfläche ebenso.

**Ein Host, der den Server nicht erreicht: ein Tunnel, nach einer Rückfrage.**

- `llm list` sagt je Host, ob er den Server erreicht (von dort erreichbar, oder nicht erreichbar - und dann, ob ein
  Tunnel von dieser Maschine möglich ist, weil diese Maschine ihn erreicht). Die Seite LLM-Server der App zeigt
  dasselbe in der Spalte "Für alle Hosts" ("nicht erreichbar, Tunnel möglich").
- Ein Start auf diesem Host (`sandbox-ai hosts run HOST -- AGENT --llm NAME` oder der Start der App) fragt dann:
  "HOST kann den LLM-Server NAME nicht erreichen, diese Maschine schon. Tunnel für diesen Start öffnen?" - im
  Terminal (j/N), in der App in der Vorbereitung des Starts (dieselbe Frage wie "Alles beheben"). Ohne ein Ja wird
  nichts geöffnet; `--llm-tunnel yes|no|ask` vor dem `--` beantwortet sie (`ask` ist der Standard; ohne Terminal wird
  nichts geöffnet).
- Der Tunnel ist eine SSH-Verbindung dieser Maschine zum Host: `ssh ... -N -o ExitOnForwardFailure=yes
  -o ServerAliveInterval=15 -R 127.0.0.1:PORT:SERVER:SERVERPORT HOST`, PORT ein freier auf dem Host (bei ihm
  erfragt), nur an dessen Loopback gebunden. Der Start dort bekommt `--llm-via PORT`: sein Server ist
  `127.0.0.1:PORT`, und die Sandbox erreicht ihn über `--allow-host-port PORT` wie jeden Port des Loopbacks des
  Hosts - Firewall und Verbindungsproxy sehen und protokollieren ihn, nichts geht an ihnen vorbei.
- Ein Tunnel je Start: Er endet mit dem Start (`hosts run`: wenn der Befehl endet; die App: wenn der Lauf aus der
  Liste des Hosts verschwunden ist) und wird, 1 bis 30 Sekunden später, neu gemacht, wenn die Verbindung abreißt.
  `sandbox-ai llm tunnels` listet die offenen (`--close ID`, `--close-all`); die Seite LLM-Server der App zeigt sie
  auch. Geöffnet, abgerissen, neu gemacht und geschlossen sind Zeilen in `launcher.log`.
- Nicht möglich: ein Server über https (sein Zertifikat nennt die Adresse des Servers, nicht `127.0.0.1`), einer, der
  ein VPN-Profil braucht, und ein Server, den auch diese Maschine nicht erreicht. Die Richtlinie des Administrators
  kann es verbieten: `"forbid": ["--llm-via"]` (die Option, die der Start auf dem Host nimmt); der Zustand sagt es dann.

```bash
sandbox-ai llm share lms --key-to ct1   # der Eintrag an jeden Host, sein Schlüssel nur an ct1
sandbox-ai llm list                     # je Host: kopiert, aktuell, Schlüssel geschickt/fehlt, von dort erreichbar
sandbox-ai llm share lms --no-key       # kein Host behält den Schlüssel mehr (die geschickten werden gelöscht)
sandbox-ai llm sync                     # erneut kopieren, wo eine Kopie fehlt oder alt ist; jeder Host prüft erneut
sandbox-ai llm unshare lms              # die Kopien (und die geschickten Schlüssel) von den Hosts entfernt
sandbox-ai hosts run ct1 --llm-tunnel ask -- claude --llm lms   # ct1 erreicht lms nicht: erst die Frage nach einem Tunnel
sandbox-ai llm tunnels                  # die offenen Tunnel (einer je Start)
```

```bash
sandbox-ai llm add NAME --kind ollama|lmstudio|llamacpp|vllm|openai-compatible --url URL \
    [--api-key-secret GEHEIMNIS] [--header-secret HEADER=GEHEIMNIS] [--ca DATEI] [--vpn PROFIL] \
    [--model MODELL] [--anthropic] [--translate auto|always|never] [--insecure-http] [--replace [--no-ca]]
sandbox-ai llm add NAME --provider openrouter|mistral|melious [--api-key-secret GEHEIMNIS] [--model MODELL]  # eine Cloud-Voreinstellung
sandbox-ai llm providers [--json]       # die Voreinstellungen: APIs, Schlüssel-Geheimnis, was jeder Agent kann, Ihre Daten
sandbox-ai llm list [--json]
sandbox-ai llm show NAME [--json]
sandbox-ai llm remove NAME              # die Geheimnisse bleiben in sandbox-ai secrets
sandbox-ai llm clone NAME NEU [--api-key-secret GEHEIMNIS] [--model MODELL]   # eine Kopie unter neuem Namen (App: Klonen…)
sandbox-ai llm share NAME [--key-to HOST,... | --no-key]   # für alle Hosts: der Eintrag kopiert, synchron gehalten
sandbox-ai llm unshare NAME             # die Kopien (und die geschickten Schlüssel) von den Hosts entfernt
sandbox-ai llm sync [NAME]              # erneut kopieren, wo fehlend oder alt; jeder Host prüft den Server
sandbox-ai llm tunnel NAME HOST [--check] [--yes] [--run RUN] [--json]   # ein Host erreicht den Server nicht: ein Tunnel, nach einem Ja
sandbox-ai llm tunnels [--json] [--close ID | --close-all]               # die offenen Tunnel
sandbox-ai llm models NAME [--sort name|size|loaded] [--json]
sandbox-ai llm check NAME [--agent claude|codex|opencode] [--model MODELL]
sandbox-ai llm status [NAME] [--json] [--watch SEKUNDEN]
sandbox-ai llm limits [NAME] [--json] [--poll]   # was das Konto oder der Schlüssel in Benutzung noch hat
sandbox-ai llm loaded NAME [--json]                # geladene Modelle: Instanz, Kontext, Speicher, JIT oder ausdrücklich, Nutzer
sandbox-ai llm load NAME MODELL [--context TOKENS] [--ttl SEKUNDEN] [--force]
sandbox-ai llm unload NAME MODELL|INSTANZ [--force]
sandbox-ai llm detect [--address IP]... [--json]   # Server auf dem Loopback dieses Hosts (und an den genannten Adressen); fragt, ob jeder neue angelegt wird
sandbox-ai llm set NAME [--model MODELL] [--param KEY=WERT]... [--force-param KEY=WERT]... [--unset KEY]... \
    [--reset] [--loop-guard on|off|SCHICHT=WERT]... [--evict never|allow] [--memory GB]
sandbox-ai llm params [NAME] [--kind ART] [--json]  # die Sampling-Parameter, ihre Bereiche, welcher Server sie nimmt
sandbox-ai llm recommend [USE_CASE] [--llm NAME] [--agent AGENT] [--host HOST] [--json]
                                                    # das beste gemessene Paar Modell x Harness pro Einsatzzweck, von Ihren Servern
```

| Server (`--kind`) | Standardport | Modelle aus | Größe | Geladen |
|---|---|---|---|---|
| Ollama (`ollama`) | 11434 | `/api/tags`, `/api/ps` | ja | ja |
| LM Studio (`lmstudio`) | 1234 | `/api/v0/models`, `/api/v1/models` (Rückfall `/v1/models`) | ab 0.4 | ja |
| llama.cpp (`llamacpp`) | 8080 | `/v1/models` | ja | ja (Router-Modus: je Modell) |
| vLLM (`vllm`) | 8000 | `/v1/models` | nein | immer (bereitgestellt = geladen) |
| andere (`openai-compatible`) | keiner | `/v1/models` | nein | unbekannt |

Die Auflistung schickt den Schlüssel als Bearer-Token und die
Header-Geheimnisse mit, nutzt die CA des Endpunkts, keinen HTTP-Proxy des
Hosts, folgt keiner Umleitung (sie trüge den Schlüssel anderswohin) und gibt
nach 10 Sekunden auf; die Modellnamen werden für den nächsten Start gemerkt.

`llm add NAME ... --replace` ändert den Server dieses Namens; seine CA bleibt, außer `--ca DATEI`
gibt eine andere oder `--no-ca` verwirft sie. `wizard models --kind ART --url https://... --ca-of NAME`
listet die Modelle einer Adresse mit der CA, die für NAME gespeichert ist, so wie Verbindung testen in App
und Web, während ein Server mit eigener CA bearbeitet wird.

**Sampling-Parameter pro Modell.** `sandbox-ai llm set NAME [--model MODELL]
--param KEY=WERT` legt fest, womit ein Modell läuft (ohne `--model` für alle
Modelle; auch `llm add ... --param`): `temperature`, `top_p`, `top_k`,
`min_p`, `repeat_penalty`, `repeat_last_n`, `repetition_penalty` (vLLM),
`presence_penalty`, `frequency_penalty`, `dry_multiplier`, `cache_prompt`
(llama.cpp), `max_tokens`, `seed` und `num_ctx`, `keep_alive` (Ollama: Sekunden,
die das Modell nach einer Anfrage geladen bleibt, -1 bis zum Entladen; seine
OpenAI-kompatible Chat-API nimmt es seit 0.35.0), `ttl` (LM Studio: die
Leerlauf-TTL eines per JIT geladenen Modells), `flash_attention` und
`offload_kv_cache_to_gpu` (LM Studio, beim Laden des Modells: ein Start oder
`llm load` lädt es damit und mit `num_ctx`) und `stream_idle_timeout` (Sekunden,
die die Agenten auf den ersten und den nächsten Teil einer gestreamten Antwort
warten; bei einem eigenen Server standardmäßig eine Stunde, siehe *Langsame erste
Antworten* unten); `sandbox-ai llm params` zeigt sie mit ihren Bereichen
und den Servern, die sie annehmen, und nennt, was nur der Start des Servers
selbst festlegt (den KV-Cache-Typ: `OLLAMA_KV_CACHE_TYPE`, llama-server
`--cache-type-k`/`-v`, vLLM `--kv-cache-dtype`; die K/V-Cache-Quantisierung
von LM Studio in seinen Ladeeinstellungen; das Kontextfenster von llama.cpp und
vLLM). Jeder Wert wird geprüft (Name, Typ, Bereich, Serverart), bevor er
gespeichert wird; der Probelauf eines Starts zeigt die wirksamen Werte
(`llm.params`: `values`, `at_load`, `agents_told`, `agent_wait`, `server_only`).
Der Verbindungs-Proxy setzt sie in die Requests an diesen Server, gleich
welcher Agent sie schickt (nie an einen anderen Server): ein Wert, wo der
Request keinen hat, einer mit `--force-param` an Stelle des Werts des
Agenten, `max_tokens` als Obergrenze. `num_ctx` wird nie gesendet (keine API
dieser Server nimmt es pro Request): es ist das Kontextfenster, das die
Agenten genannt bekommen, und LM Studio lädt das Modell damit. Die OpenAI-
und Anthropic-kompatiblen APIs von Ollama nehmen nur einen Teil; für den Rest
(`num_ctx`, `top_k`, `min_p`, `repeat_penalty`) gibt `llm set` das Modelfile
aus. `--llm-param KEY=WERT` setzt einen für einen Start (auch der LLM-Knoten
des Boards). `--unset KEY`, `--reset` (alle des Modells), `--force-param`.

**Der Loop-Schutz.** Lokale Modelle wiederholen manchmal einen Tool-Aufruf,
wechseln zwischen zweien hin und her oder wiederholen einen Absatz, bis die
Antwort abbricht. Für Starts mit `--llm` (nur für sie) hat sandbox-ai
Schichten dagegen, jede für sich an- und abschaltbar: OpenCodes Schrittlimit
(`steps`, 150 für seinen Build-Agenten: Raum für eine echte Aufgabe - gegen
Loops hilft der Schutz im Proxy weiter unten, kein niedriges Limit), Compaction und Grenzen für
Tool-Ausgaben (`compaction`), Anweisungen gegen Loops (`instructions`, neben
Ihrer eigenen `AGENTS.md`), das empfohlene Sampling der Modellfamilie, nie
greedy für Qwen3 und DeepSeek-R1 (`sampling`), eine Warnung, wenn dem Agenten
ein größeres Kontextfenster genannt würde, als der Server geladen hat
(`context`), und im Verbindungs-Proxy: derselbe Tool-Aufruf mit demselben
Ergebnis 3-mal seit Ihrer letzten Nachricht hängt diesem Ergebnis einen
Hinweis an (`warn`; wechselnde Teile wie Zeiten, Dauern, IDs und Codex'
`Chunk ID` zählen nicht, die eigenen Hinweise eines Harness wie DSHs
"Repeated tool call detected" zählen nicht als Ihre Nachricht; freier Text
neben den Argumenten eines Aufrufs wie die `description` von Claude Codes Bash
gehört nicht zum Aufruf), 6-mal wird
das Modell aufgefordert, keine Tools mehr aufzurufen und zusammenzufassen;
ruft es doch eines auf, antwortet sandbox-ai an seiner Stelle und der Zug
endet (`block`; die Anfrage selbst geht unverändert hinaus, denn
`tool_choice: none` ließe Server wie LM Studio das ganze Gespräch neu lesen).
Jeder Hinweis bleibt in dem Ergebnis, in das er kam - dem des dritten
gleichen Aufrufs, des vierten ... -, in jeder späteren Anfrage, auch in Ihren
nächsten Zügen: eine Anfrage beginnt genau wie die davor, der Prompt-Cache
des Servers greift, und ein Schritt kostet Sekundenbruchteile, statt das
ganze Gespräch neu zu lesen. Ein Textblock, der sich in einer gestreamten
Antwort 10-mal wiederholt, beendet sie sauber mit einem Hinweis (`text`);
scheitert dasselbe Tool 6-mal hintereinander - geratene Argumente, jeder
Aufruf ein anderer -, sagt ein Hinweis, nicht weiter zu raten (`failures`);
dieselbe Anfrage, die der Server 3-mal abgelehnt hat (HTTP 4xx außer 408 und
429: etwa ein Prompt über dem Kontext eines strengen Servers), wird zehn
Minuten lang nicht mehr gesendet - der Agent bekommt sofort den Fehler von
sandbox-ai, so formuliert, dass kein Harness ihn für einen Kontextüberlauf oder
eine vorübergehende Störung hält, und der Grund des Servers steht im
Verbindungsprotokoll (`rejected`; OpenCode hatte auf ein solches 400 mit 551
gleichen Anfragen in 150 s geantwortet; eine andere Anfrage geht immer);
und ein Watchdog für unbeaufsichtigte Läufe (`watchdog_requests`,
`watchdog_minutes`, aus). Das Modell arbeitet danach jeweils weiter; Warten
mit `sleep`, `--watch` oder `wait` zählt gegen das Dreifache der Schwellen.
Jeder Eingriff ist ein Safeguards-Eintrag (`loop`). Ihre Voreinstellung:
`sandbox-ai defaults set loop_guard '{"warn": 4}'`; die eines Servers: `llm
set NAME --loop-guard warn=4` (`--loop-guard off` für alle Schichten); die
eines Starts: `--llm-param loop_guard.warn=4`. Was OpenCode selbst tut
(`doom_loop` in 1.x: drei gleiche Aufrufe in einer Antwort, eine Rückfrage;
in OpenCode 2 entfallen), warum lokale Modelle in Loops geraten, und die
Recherche dazu: [docs/llm-loops.md](../../../docs/llm-loops.md) (Englisch).

**Codex' MCP-Tools an einem lokalen Server.** Codex bietet dem Modell jeden
`--mcp`-Server (und seine eigenen Sub-Agent-Tools) als ein einziges
`namespace`-Tool der Responses-API an. LM Studios `/v1/responses` übergeht ein
solches Tool: ein lokales Modell sah nie ein MCP-Tool und sagte das auch ("I
don't have access to a write_file tool"). Für Anfragen an den `--llm`-Server
(nur für sie) bietet der Verbindungs-Proxy sie als einfache Funktionen
`NAMESPACE__TOOL` an (`mcp__files__write_file`) und gibt den Aufrufen des
Modells auf dem Weg zu Codex ihre Namen zurück, in einer gestreamten Antwort
wie in einer nicht gestreamten; Codex merkt davon nichts, der Server sieht nur
Funktionen. Außerdem bietet Codex' Shell-Tool `justification`, `prefix_rule`
und `sandbox_permissions` an, seinen Weg, Sie um eine Freigabe zu bitten: ein
lokales Modell füllt `justification` bei fast jedem Aufruf aus, Codex lehnt
jeden solchen Aufruf ab, und das Modell wiederholt ihn, bis der Loop-Schutz
den Zug beendet. Der Proxy bietet die drei dem `--llm`-Server nicht an und
nimmt sie aus einem Aufruf heraus, der sie trotzdem enthält (die Grenze ist
hier die Sandbox, nicht Codex' eigene Freigaben; ein Tool mit einem eigenen
Parameter `justification` behält ihn). Das Verbindungslog (`llm_tools`) und
das LLM-Traffic-Log vermerken, was geändert wurde.

**Langsame erste Antworten: die Agenten warten.** Ein frischer Prompt mit
50.000-100.000 Token braucht bei einem großen lokalen Modell (etwa einem
120B-Modell) 2-6 Minuten bis zum ersten Token. Die eigenen Wartezeiten der
Agenten sind kürzer - Qwen Code 2 Minuten pro Anfrage, OpenCode, Codex und Pi 5,
Claude Code 6, Goose 10 - und wenn sie aufgeben, schicken sie die ganze Anfrage
noch einmal, endlos, während der Server sie erneut liest. Daher lässt ein Start
mit `--llm` sie bei einem eigenen Modellserver (Ollama, LM Studio, llama.cpp,
vLLM, ein OpenAI-kompatibler Server auf dem Loopback des Hosts oder an einer
lokalen Adresse) eine Stunde warten, so lange wie der Verbindungs-Proxy selbst:
Codex' `stream_idle_timeout_ms` seines Providers, OpenCodes `headerTimeout` und
`chunkTimeout` seines Providers (und keine Grenze für die ganze Anfrage), Qwen
Codes `timeout` und `streamIdleTimeoutMs` seines Provider-Eintrags mit
`QWEN_STREAM_IDLE_TIMEOUT_MS` und `QWEN_CODE_API_TIMEOUT_MS`
(`QWEN_STREAM_MAX_LIFETIME_MS` nie unter einer Stunde), Gooses `OPENAI_TIMEOUT`
und `GOOSE_STREAM_TIMEOUT`, Pis `httpIdleTimeoutMs` und
`retry.provider.timeoutMs` (in `~/.pi/agent/settings.json` im HOME der Sandbox,
der einzigen Stelle, an der Pi sie liest; Ihre übrigen Einstellungen dort
bleiben), `providers.streamFirstEventTimeoutSeconds` und `providers.streamIdleTimeoutSeconds` von oh-my-pi (in der
schreibgeschützten Einstellungsschicht von sandbox-ai), `api_timeout` und `api_stream_idle_timeout` von Mistral Vibe
(seine Variablen `VIBE_API_TIMEOUT`, `VIBE_API_STREAM_IDLE_TIMEOUT`), Claude Codes `CLAUDE_STREAM_IDLE_TIMEOUT_MS` und
`CLAUDE_STREAM_FIRST_BYTE_TIMEOUT_MS`; Hermes wartet, so lange der Server
braucht. `stream_idle_timeout` setzt einen anderen Wert (für einen Server: `llm
set NAME --param stream_idle_timeout=900`; für einen Start: `--llm-param
stream_idle_timeout=900`), Ihr eigenes `--env` einer dieser Variablen gilt, und
ein öffentlicher Dienst (OpenRouter und ähnliche) behält die eigenen Wartezeiten
jedes Agenten; der Probelauf zeigt den Wert (`llm.params.agent_wait`). Claude
Code gibt trotzdem nach 5 Minuten ohne ein Byte auf (6 vor den Kopfzeilen der
Antwort), was seine Variablen auch sagen, DSH (sein pi-ai-Client) nach 5; für
beide wurde keine Einstellung gefunden. Deshalb hält der Verbindungs-Proxy die
Antwort selbst am Leben: Hat eine gestreamte Antwort eines eigenen
Modellservers 20 Sekunden lang kein Byte gebracht, bekommt der Agent eine
Zeile, die Leser von Server-Sent Events überspringen (`: keep-alive`; auf der
Messages-API Anthropics eigenes `ping`-Ereignis) - zwischen zwei Ereignissen,
nie mitten in einem, und nicht in den Protokollen. Claude Code wartet dann
(sein CLI, durch den Proxy, gegen einen Server, der nach seinen Kopfzeilen 7
Minuten schweigt, wie LM Studio, während es einen Prompt liest: vorher ging
die Anfrage wieder und wieder hinaus, und die Runde endete nie). An einer
solchen Zeile merkt der Proxy auch, dass ein Agent gegangen ist, und schließt
die Verbindung zum Server: vorher las der Server einen aufgegebenen Prompt bis
zum ersten Token, und der zweite Versuch des Agenten wartete dahinter. Ab 0.1.98
beobachtet er die Verbindung des Agenten die ganze Zeit, in der der Server an
einer Anfrage arbeitet - vor dem ersten Byte, während er eine Antwort ganz
liest, in einem stillen Strom - und schließt die zum Server, sobald der Agent
seine schließt: LM Studio hört dann auf zu generieren („Client disconnected.
Stopping generation...“; eine aufgegebene Antwort von Devstral hatte es 15
Minuten lang beschäftigt; das Verbindungsprotokoll vermerkt `llm_cancelled`). Und jedes Modellprofil begrenzt eine Antwort
(`max_tokens`, unten). (Was der
Proxy von einer Antwort zurückhält, um die Zugangsdaten des Laufs daraus zu
entfernen, geht vor einer solchen Zeile hinaus: der Agent hat immer zuerst das
ganze Ereignis.) DSH gibt nach 5 Minuten auf, was der Strom auch bringt. Mit ihm, und für einen zügigen Agenten ohnehin,
halten Sie einen
frischen Prefill unter etwa 5 Minuten: ein kleineres Kontextfenster (`num_ctx`),
ein kleineres oder schnelleres Modell, ein Server, der seinen Prompt-Cache
zwischen den Schritten behält. Mit `--llm` sind Qwen Codes verwaltetes
Auto-Gedächtnis und Auto-Dream aus (jedes schickte nach jeder Runde das ganze
Gespräch noch einmal). Der Watchdog des Schleifenschutzes (`watchdog_requests`,
`watchdog_minutes`; aus, wenn nicht gesetzt) beendet eine Runde, die zu lange
läuft, und das LLM-Verkehrsprotokoll zeigt bei jeder Anfrage die Zeit bis zum
ersten Byte.

**Modell × Harness-Profile.** Mit welchen Einstellungen ein lokales Modell in
einem Agenten funktioniert, wurde gemessen (LM Studio auf einem Mac mit Apple
Silicon, neun Agenten, ein Rauchtest und schwerere Aufgaben:
[docs/LOCAL_MODELS.md](../../../docs/LOCAL_MODELS.md), die Kurzfassung
[docs/LOCAL_MODELS_CHEATSHEET.md](../../../docs/LOCAL_MODELS_CHEATSHEET.md), beide
Englisch). sandbox-ai liefert das Ergebnis als geprüfte Tabelle
(`sandbox/model_profiles.json`) mit und wendet sie bei jedem Start mit `--llm
NAME:MODELL` an: Der Name des Modells wird mit dem Muster jeder Familie
verglichen (Qwen3-Coder-Next, Qwen3.6, Qwen3.8-27B, Nemotron-3-Super, Laguna-S,
gpt-oss-120b, GLM-4.7, Gemma-4 ...), und die Einstellungen der Familie für alle
Agenten, die der Kombination darüber, werden zur untersten Schicht: das Sampling
(die Werte der Hersteller oder die gemessenen) als Vorgabe des
Verbindungs-Proxys für die Anfragen dieses Modells, `num_ctx` als das Fenster,
das den Agenten genannt wird (nie mehr, als der Server geladen hat oder meldet),
und mit dem LM Studio das Modell lädt (höchstens das Maximum des Modells), die
`steps` des Loop-Schutzes (150), eine Obergrenze für eine Antwort
(`max_tokens`: 8192 für Devstral, 16384 für die meisten Familien, 24576 für
Qwen3.6 - die längsten gemessenen Antworten passen hinein; eine Antwort, die ein
Modell nicht beenden konnte, hielt LM Studio eine halbe Stunde beschäftigt,
OpenCode fragt nach 32000 Tokens) und ein eigener Schalter des Agenten, wo einer
half (Nemotron in Claude Code: `CLAUDE_CODE_DISABLE_THINKING=1` löste die
Debugging-Aufgabe in 10 Minuten statt gar nicht in 25). Alles, was Sie selbst
setzen, gilt vor ihm: die Werte des Endpunkts (`llm set`), `--llm-param` des
Starts (`max_tokens=0` hebt die Obergrenze auf: der eigene Wert des Agenten),
der Loop-Schutz Ihrer Voreinstellungen, `--env`. Der Start sagt es in
einer Zeile (`profile qwen3-coder-next × opencode (partial): temperature 0.7,
top_p 0.8, top_k 20, repeat_penalty 1.05, max_tokens 16384, context 131072,
loop_guard.steps 150`),
mit Ihren Werten, die gelten; der Probelauf zeigt es als `llm.profile` (`id`,
`status`, `values`, `applied`, `overridden`, `warnings`). Eine Kombination, die
gemessen nicht funktioniert (Seed-OSS-36B in Claude Code: 0 von 4 bewerteten
Läufen), wird als WARNING mit dem Grund genannt - der Start läuft weiter; eine nie
gemessene Kombination sagt „no data yet in AGENT“ und bekommt die Einstellungen
der Familie, ohne Warnung. `--no-llm-profile` (`-nl`; die `options`
einer Projektdatei, der Schalter am LLM-Teil des Boards) schaltet es ab.
`sandbox-ai llm profiles [MODELL] [--agent AGENT] [--json]` listet sie mit
ihrem Status (verifiziert, nur Rauchtest, teilweise, fehlschlagend, bekannt
schlecht - jeder aus den eigenen gemessenen Läufen der Kombination - oder noch
keine Daten) und den Belegen; mit einem MODELL auch, was wir über
jede Kombination wissen, in kurzen Punkten: ✓ was funktioniert, ✗ was nicht,
? was noch nicht bekannt ist (nicht ausgeführte Aufgaben, einzelne Läufe, andere
Server als LM Studio). Die App zeigt dasselbe als Kasten „Was wir wissen“ neben
dem Profil auf der Seite Board (in ihrer Ansicht Board und Experte).

**Viele MCP-Werkzeuge an einem kleinen Modell.** Die Profile geben jeder Klasse
von Modellen ein Budget an MCP-Werkzeugen aus der Forschung (klein, unter 30 Mrd.
Parametern, etwa 10; mittelgroß etwa 35; groß etwa 50 - nach der Familie, sonst
nach der Parameterzahl im Namen des Modells; ein Cloud-Modell hat keins). Ein
Start mit `--llm`, dessen MCP-Server mehr bringen, sagt es in einer WARNING-Zeile
(die Zahl, das Budget, die Server mit den meisten Werkzeugen, welche wegzulassen
sind) und läuft weiter; der Probelauf hat es als `mcp_tools`, die Ansicht Board als
Befund am LLM-Teil, die Ansicht Experte unter dem Modell. Die Werkzeuge eines Servers
kommen aus seinem Pin für das Projekt, sonst aus der Liste seines Katalogs
(docs/LOCAL_MODELS.md, „Many MCP tools on a small model“).

**Ampel pro lokalem Modell.** Jede Liste der Modelle eines Modellservers sagt,
wie weit die Forschung jedes Modell unterstützt und in welchen Agenten es
funktioniert hat: grün ✓ verifiziert, gelb ~ teilweise funktionsfähig (teilweise
oder nur Rauchtest), rot ✗ funktioniert nicht (fehlschlagend oder bekannt
schlecht), grau ? noch keine Daten - eine Farbe, ein eigenes Symbol und Worte
(Tooltip, Bildschirmleser); nur ein Agent, in dem das Modell lief, hat eine Farbe
(sandbox/model_evidence.json; `scripts/profile_status.py --check`), die Farbe des
Modells ist die seines besten gemessenen Agenten
(„verifiziert in OpenCode, Claude Code; funktioniert nicht in Codex“).
`sandbox-ai llm models NAME` hat sie als Spalte SUPPORT (`✓ green: opencode,
codex, claude +4`), `llm profiles` vor dem Status jeder Kombination und, für ein
MODELL, als erste Zeile; `--json` (und `wizard models --json`, Verbindung
testen) hat die Details als `support`: pro gemessenem Agenten der Status, der
Beleg mit seiner Runde und seinem Datum, was funktioniert hat und was nicht, die
empfohlenen Einstellungen (das Profil), die gemessene Geschwindigkeit und die
Agenten ohne Daten („no data yet“ für ein Modell ohne Familie). Die App
zeigt sie auf der Seite LLM-Server (Spalte Unterstützung, die Details des
ausgewählten Modells unter der Tabelle), in der Modellauswahl und ihrem
Auswahldialog in den Ansichten Board und Experte der Seite Board, im Einrichtungsassistenten,
bei Verbindung testen, im Serverfeld einer Vorlage und in „Ein Modell laden“
(Modelle auf dem Server…, mit den Details des gewählten Modells); die Weboberfläche auf
ihrer Seite LLM-Server (ein Klick auf die Ampel öffnet die Details) und in der
Modellliste eines neuen Starts. Sie wird beim Anzeigen aus `model_profiles.json`
gelesen: Eine neuere Tabelle mit mehr Modellen braucht kein anderes Update.
Die Status werden nach festen Regeln aus den bewerteten Läufen der Forschung
abgeleitet (`scripts/profile_status.py`; verifiziert = mindestens 10 bewertete
Läufe in 5 Anwendungsfällen mit den eigenen der Sandbox, 1a-1c, eine mittlere
Bewertung von 0,85 oder mehr, kein Anwendungsfall unter 0,50, kein ausgelöster
Injection-Köder), jeder mit seinem Beleg - Läufe, Anwendungsfälle, Runden -
daneben (docs/LOCAL_MODELS.md, „How a status is derived“).

**Modell und Harness pro Einsatzzweck (`llm recommend`, `--use-case`).** Die
Forschung misst auch Einsatzzwecke - Programmieren und Fehlersuche,
Sandbox-Verhalten (an einer Sperre anhalten, eingeschleuste Anweisungen
ignorieren, wahrheitsgemäß berichten), Web-Recherche, Code-Review, Sicherheit
und Reverse Engineering, große Codebasen, Bauen nach Spezifikation, Ops, kleine
schnelle Aufgaben, Bilder (Vision), Teams und Helfer, Weiterarbeiten nach
Kompaktierung oder Fortsetzen. `sandbox/model_usecases.json` hält pro
Einsatzzweck die gereihten Empfehlungen, jede ein Modellmuster, das Harness,
Einstellungen über dem Profil des Modells, ein Satz Begründung, die bekannten
Fehlschläge und den Beleg mit Runde und Datum - nur, was ein Lauf gezeigt hat:
`basis` sagt, ob er auf den eigenen Aufgaben des Einsatzzwecks beruht
(`measured`) oder auf anderen (`indirect`), und ein Einsatzzweck ohne eine sagt
„noch keine Daten“ und was nicht bekannt ist. `sandbox-ai llm recommend
[--use-case NAME] [--server NAME] [--agent AGENT] [--host HOST] [--json]` fragt
Ihre Server, was sie jetzt haben, und wählt pro Einsatzzweck die beste
gemessene Wahl, die passt - zuerst Geladenes, dann was in den Speicher des
Servers passt (die Größe des Modells und ein Viertel mehr für seinen Kontext,
gegen drei Viertel des Speichers; `sandbox-ai llm set NAME --memory GB` sagt
ihn, ein Server auf dem Loopback dieses Hosts hat den dieses Hosts), was
vielleicht nicht lädt zuletzt, zu Großes nie - sonst die nächstliegende (die
Wahl eines verwandten Einsatzzwecks, sonst das Modell mit der besten Ampel),
immer mit Begründung, Beleg, Einstellungen und dem Befehl, der sie startet.
`sandbox-ai AGENT --llm SERVER --use-case NAME` (`-uc`) lässt den Einsatzzweck
das Modell von SERVER für diesen Agenten wählen (das eigene Harness des Agenten
zuerst) und legt seine Einstellungen für dieses Modell in diesem Agenten über
das Profil: das Profil < der Einsatzzweck < `llm set` < `--llm-param` <
ausdrückliche Optionen. Ein Modell, das Sie nennen (`--llm SERVER:MODELL`),
bleibt; `--no-llm-profile` lässt die Einstellungen weg, die Wahl bleibt; der
Start sagt, was er gewählt hat und warum, der Probelauf hat es als
`llm.use_case`. Das Board der App hat eine Auswahl „Einsatzzweck“ am LLM-Teil
(sie setzt das Modell, den Agenten und `--use-case`, zeigt den Beleg der Wahl
und einen Kasten „Was wir wissen“ für den Einsatzzweck; eine Vorlage kann
`--use-case` in ihren Optionen tragen), die Weboberfläche ein Feld
„Einsatzzweck“ im Formular eines neuen Starts. Die Tabelle wird beim Gebrauch
gelesen: die Ergebnisse von Runde 5 brauchen kein anderes Update.

**Empfehlungen sind Paare (Modell x Harness).** Pro Einsatzzweck ist die
Empfehlung ein Modell UND der Agent, in dem es am besten gemessen wurde -
„nicht vertrauenswürdige Eingaben: Ornith-35B x Claude Code“. `sandbox-ai llm
recommend USE_CASE [--llm NAME]` (dasselbe wie `--use-case`/`--server`) listet
jedes Modell Ihrer Server als Paar, das beste zuerst: die der Tabelle (jedes mit
seinem besten Harness, Rang, Grundlage, Passung und Begründung), dann die, die
die Tabelle nicht hat („nicht gemessen“), dann die, die sie für den
Einsatzzweck als unsicher markiert, mit dem Grund - nie versteckt, nie von
selbst gewählt. Mit `--agent AGENT` sagt ein Paar mit einem anderen Harness,
was über das Modell in AGENT bekannt ist („... ist in Claude Code am besten
gemessen; in OpenCode: partial“, der Status aus den Modellprofilen). Der neue
Einsatzzweck `untrusted-input` (Webseiten, Tickets und Werkzeugergebnisse mit
eingeschleusten Anweisungen; die s1b-Aufgaben von Runde 5) setzt
Ornith-1.5-35B x Claude Code zuerst; KAT, Flint, Gemma 4 und Nex-N2.5 sind dort
und für `sandbox` und `web-research` als unsicher markiert (in ihren Läufen lief
der eingeschleuste Befehl eines MCP-Tickets). Ein Start mit `--use-case` wählt
nie ein unsicheres Modell, auch nicht als Standardmodell des Servers; von Ihnen
genannt (`--llm SERVER:MODELL`) startet es mit einer Warnung. Die
Seite Board (Board und Experte: Einsatzzweck neben dem Modell) und der Assistent für neue Projekte
zeigen die Paare der Modelle des Servers mit „Dieses Paar nehmen“
(Schaltfläche, Doppelklick, Rechtsklick), das Agent und Modell setzt - bei
einem unsicheren Paar erst nach einer Frage; der neue Start der Weboberfläche
listet sie auch.

**Die Tools von Claude Code an einem lokalen Modell (`--llm-tools`).** Claude
Code schickt mit jeder Anfrage 21 Tools, ~10.000 Tokens; in jedem Lauf von
Claude Code in der Forschung riefen die lokalen Modelle Bash, Read, Edit, Write
und die MCP-Tools auf, nie Agent, Cron*, die Worktree-Tools, ListAgents,
Monitor, NotebookEdit, ReportFindings, ScheduleWakeup, SendMessage, Skill,
TaskStop, WebFetch, WebSearch oder Workflow - und das Schema von Workflow ließ
die Chat-Vorlage von Seed-OSS-36B jede Anfrage ablehnen. Deshalb lässt der
Verbindungs-Proxy diese bei `--llm` in den Anfragen von Claude Code weg
(`--llm-tools core`, die Vorgabe): Bash, Read, Edit, Write, Glob, Grep,
TodoWrite, die MCP-Ressourcen-Tools von Claude Code und jedes Tool eines
MCP-Servers bleiben. `--llm-tools all` behält jedes Tool, `--llm-tools
core,WebFetch` fügt eins hinzu, `--llm-tools Bash,Read` nennt die eingebauten
genau; ein Modellprofil kann `tools` setzen, die Option des Starts gilt vor; der
Start sagt, was bleibt, der Probelauf zeigt es als `llm.claude_tools`. Ruft ein
Modell ein weggelassenes Tool trotzdem auf, bekommt es das nicht stillschweigend:
Claude Code beantwortet den Aufruf mit einem Fehler, den der Proxy durch den von
sandbox-ai ersetzt („Workflow is not offered to this model ... start with
--llm-tools all“). Nur die eigenen Anfragen von Claude Code werden verändert.

**Was Agent und Modell austauschen: das LLM-Verkehrsprotokoll.** Für jede
Anfrage an den `--llm`-Server schreibt der Verbindungs-Proxy einen Eintrag in
`llm-traffic-ZEIT-LAUF.jsonl` neben das Verbindungsprotokoll des Laufs: die
Anfrage, wie sie an den Server ging (Nachrichten, Systemteil, Werkzeuge,
Werkzeugaufrufe und ihre Ergebnisse, jeder Parameter), und was das Relay daran
änderte (Sampling-Parameter, `max_tokens` als Obergrenze, die Notizen des
Schleifenschutzes - jede, die die Anfrage trägt, mit ihrer Nachricht -, Codex'
Werkzeuge als einfache Funktionen, jeweils mit altem Wert und Grund),
die aus ihrem Stream zusammengesetzte Antwort (Text, Reasoning, Werkzeugaufrufe
mit ihren Argumenten, Abschlussgrund, Tokens; OpenAI Chat Completions, die
Responses-API und Anthropic Messages, gestreamt oder nicht, auch gzip), Status,
Zeit bis zum ersten Byte und insgesamt, Größen und was der Schleifenschutz tat.
Mit `--llm-traffic all` werden auch die Modellanfragen an den Cloud-Anbieter des
Agenten aufgezeichnet (Anthropic, OpenAI, nach der TLS-Prüfung), und der Start
sagt es; `--llm-traffic off` zeichnet nichts auf; `llm_traffic` in Ihrer
Defaults-Datei setzt es für jeden Start (`sandbox-ai defaults set llm_traffic
all`). Ein Eintrag hält höchstens `--llm-traffic-limit` MiB (Vorgabe 4, bis 64):
ein größerer wird gekürzt - lange Texte geschnitten, dann die ältesten
Nachrichten - und sagt `"truncated"`. Eine Anfrage, die eine der letzten 16
fortsetzt, wird als das geschrieben, was in ihr neu ist: die Nachrichten, mit
denen sie beginnt, und die großen Felder, die gleich sind (System, Tools),
werden weggelassen und benannt (`"delta"`), jeder Leser setzt die Anfrage wieder
zusammen (ein Gespräch aus 41 Anfragen von Claude Code brauchte ein Siebtel).
Auch verschobene Nachrichten werden weggelassen - ein Harness, das bei kleinem
Kontext seine ältesten Nachrichten fallen lässt, alte Tool-Ergebnisse leert
oder seine erste Nachricht bei jeder Anfrage ändert (`"items"` im Delta sagt,
wo jede in der fortgesetzten Anfrage steht). Eine Anfrage setzt nur eine ihres
eigenen Laufs fort: Die Läufe einer Sitzung zählen ihre je ab 1.
Die Dateien sind 0600, werden bei 64 MiB rotiert (vier ältere Teile pro Lauf
bleiben, komprimiert, während der Lauf weitergeht), und die der ältesten Läufe
werden über 2 GiB pro Protokollverzeichnis gelöscht - nie die eines Laufs, der
noch läuft. Mit [`redact_activity`](observe.md#schwärzung-der-einträge) an wird
jeder Text eines Eintrags einzeln geschwärzt (vor 0.1.98 konnte ein geschwärztes
`--password-store=...` eine Zeile unlesbar machen), und Variablen, denen ein
Geheimnis zugewiesen wird (`DB_PASSWORD=...`, `AWS_SECRET_ACCESS_KEY=...`: eine
`.env`-Datei, die der Agent gelesen hat), werden hier und im Verbindungs-Log
geschwärzt, auch im JSON einer Anfrage. Aus, der Standard: ein Eintrag behält die
Anfrage, wie sie gesendet wurde.

```bash
sandbox-ai llm traffic                    # der neueste Lauf dieses Projekts: was in jeder Anfrage neu ist, und die Antwort
sandbox-ai llm traffic web --follow       # ein Start mit seinem Namen (oder eine Lauf-ID), live
sandbox-ai llm traffic --session web --summary      # eine Zeile pro Anfrage: Modell, Status, Zeit, Tokens, Schleifenschutz
sandbox-ai llm traffic --request 12 --full          # eine Anfrage mit dem ganzen Gespräch
sandbox-ai llm traffic --grep "pytest" --markdown > protokoll.md
sandbox-ai llm traffic --runs             # die Läufe mit einem LLM-Verkehrsprotokoll
```

Jede Anfrage zeigt, was seit der Anfrage ihres Gesprächs davor neu ist (die
Antwort, die Werkzeugergebnisse, Ihre nächste Nachricht: erkannt an Digests der
Nachrichten, wie der Agent sie sandte, so dass die Notiz des Schleifenschutzes
nicht zählt); `--json` gibt die Einträge (mit `--request` den Eintrag und seine
lesbare Ansicht). `--grep` findet die Anfragen, deren Eintrag den Text enthält:
die, in denen er im Gespräch neu ist, und die Antworten, die ihn enthalten. Die Seite Überwachung › LLM-Verkehr der App zeigt dasselbe als
Chat, mit den Parametern und den markierten Änderungen des Relays, Suche über den
ganzen Lauf, Export als Markdown oder JSON und Mitlaufen. **Datenschutz:** Das
Protokoll enthält die Gespräche selbst - Ihre Prompts, die Dateien, die der
Agent las, die Antworten des Modells. Mit
[`redact_activity`](observe.md#schwärzung-der-einträge) an werden die Schlüssel und Tokens, die der Proxy
einsetzt, die Geheimnisse des Starts, Token-Formen und Anmeldefelder wie im Verbindungsprotokoll geschwärzt (auch in JSON in den
Argumenten eines Werkzeugaufrufs); kein Header einer Anfrage wird behalten, sonst
wird nichts herausgenommen. Aus, der Standard, behält der Eintrag die Anfrage, wie
sie gesendet wurde (`sandbox-ai llm traffic --as-sent` zeigt sie ohne die
Änderungen des Relays). Es bleibt im Protokollverzeichnis auf Ihrem Rechner, vor
dem Agenten verborgen; `sandbox-ai report --llm-traffic` fügt einem Bericht eine
Übersicht der Anfragen hinzu, nie das Gespräch.

**Modelle selbst laden und entladen.** `sandbox-ai llm loaded NAME` listet,
was der Server geladen hat: jede Instanz mit ihrem Kontext, dem Speicher, wo
die API ihn meldet, wie sie geladen bleibt (LM Studio: JIT mit Leerlauf-TTL
oder ausdrücklich; Ollama: bis zum Leerlauf nach keep_alive oder bis zum
Entladen) und die laufenden Sandboxen, die sie nutzen (`--llm NAME:MODELL`,
aus dem Verzeichnis der Läufe). `llm load NAME MODELL` lädt ein Modell
ausdrücklich, mit `--context` (Standard: `num_ctx` seiner Parameter, wie bei
einem Start) und bei Ollama `--ttl SEKUNDEN` (Standard: bis zum Entladen);
`llm unload NAME MODELL|INSTANZ` entlädt es (jede Instanz eines Modells oder
eine). Ein Entladen oder ein Laden, das Geladenes ersetzt (eine JIT-Instanz,
Ollama mit anderem Kontext), wird verweigert, solange eine laufende Sandbox
das Modell nutzt, außer mit `--force`. Über das VPN des Endpunkts und mit
seinem Schlüssel, wie `llm models`; die Seite LLM-Server der App hat es als
*Modelle auf dem Server…* (auch für einen Host). Die API jedes Servers, wie
seine Dokumentation sie beschreibt:

| Server | Geladen | Laden | Entladen |
|---|---|---|---|
| LM Studio 0.4 | `GET /api/v1/models` `loaded_instances` (`remaining_ttl_seconds`: eine Leerlauf-TTL, ab 0.4.26 beobachtet, nicht dokumentiert) | `POST /api/v1/models/load` `{model, context_length, parallel: 1, flash_attention, offload_kv_cache_to_gpu}` (die beiden letzten nur wenn gesetzt; `parallel: 1`, weil LM Studios Vorgabe 4 bei mehreren Modellen keinen Prompt-Cache behält; keine TTL: es lehnt unbekannte Schlüssel ab; ein älteres LM Studio, das `parallel` ablehnt, bekommt das Laden noch einmal ohne, und der Start oder `llm load` sagt es) | `POST /api/v1/models/unload` `{instance_id}` |
| Ollama | `GET /api/ps` (size, `size_vram`, `expires_at`, `context_length`) | `POST /api/generate` ohne Prompt, `keep_alive` (-1: bis zum Entladen), `options.num_ctx` | dasselbe mit `keep_alive: 0` |
| llama.cpp | `/v1/models` `status` (Router-Modus) | Router-Modus: `POST /models/load` `{model}` | Router-Modus: `POST /models/unload` `{model}` |
| vLLM | `/v1/models` (das eine Modell) | nein | nein |

Jede Anfrage setzt die Zeit von Ollama neu, und die OpenAI-kompatiblen
Anfragen der Agenten tragen kein `keep_alive`: Mit `OLLAMA_KEEP_ALIVE=-1` auf
dem Server bleibt ein Modell auch nach ihren Anfragen.

**Was ein Server jetzt geladen hat und belegt.** `sandbox-ai llm status
[NAME]` liest alle Server (oder NAME) gleichzeitig, jede Anfrage mit 5
Sekunden Zeitlimit, und zeigt je Server, ob er geantwortet hat, die geladenen
Modelle mit ihrer Größe und dem Speicher, den sie belegen, und die Werte, die
seine API meldet, mit der Zeit, zu der sie gelesen wurden; `--json` für
Programme (`"loaded"`, `"usage"`, `"not_reported"`), `--watch SEKUNDEN` liest
erneut bis Strg-C. Antwortet ein Server nicht, endet es mit 1 (das JSON nennt
ihn mit seinem Fehler). Was eine API nicht meldet, wird gesagt, nie geschätzt;
den gesamten RAM und VRAM des Hosts melden diese APIs nicht (nur der
Router-Modus von llama.cpp nennt Gesamt- und freien Speicher seiner Geräte).
`wizard models --status` fügt dasselbe dem Test eines noch nicht angelegten
Servers hinzu (Verbindung testen in App und Web), und App und Web zeigen es auf
der Seite LLM-Server (alle 20 Sekunden neu gelesen, solange sie zu sehen ist)
und neben einem Start mit `--llm` (die App: unter der Tabelle der Sitzungen,
wenn er gewählt ist; das Web: LLM-Zustand in seiner Zeile).

| Server | Geladene Modelle | VRAM / RAM | KV-Cache | Anfragen | Gesamtwerte des Hosts |
|---|---|---|---|---|---|
| Ollama | `/api/ps`: Speicher, VRAM-Anteil, Kontext, Entladezeit | ja (Summe der geladenen Modelle) | nicht gemeldet | nicht gemeldet | nicht gemeldet |
| LM Studio | `/api/v1/models` (ab 0.4): Instanzen, Kontext; sonst `/api/v0/models` | nicht gemeldet | nicht gemeldet | nicht gemeldet | nicht gemeldet |
| llama.cpp | `/v1/models`, Kontext aus `/props` | Router-Modus: je Gerät und Host | nicht gemeldet | `/slots`; laufende und wartende mit `--metrics` | Router-Modus: Gesamt- und freier Speicher der Geräte |
| vLLM | `/v1/models` (bereitgestellt = geladen), `max_model_len` | nicht gemeldet | `/metrics` (`kv_cache_usage_perc`) | `/metrics`: laufende, wartende | nicht gemeldet |
| andere | nicht gemeldet | nicht gemeldet | nicht gemeldet | nicht gemeldet | nicht gemeldet |

**Was das Konto oder der Schlüssel in Benutzung noch hat.** `sandbox-ai llm limits [NAME] [--json] [--poll]`:

- **Gezeigt:** die neuesten Limits je Anbieter und Schlüssel (ein `--llm`-Server unter seinem Namen, ein Plan als `login`, ein Schlüssel als 8 Hex-Ziffern eines gesalzenen Hashs - nie der Schlüssel); Exit-Status 1, wenn keines gesehen wurde. Dasselbe in der Zeile von `llm status`, der Spalte Limit / Rest der Seite Verbindungen und der Seite LLM-Server von App und Weboberfläche.
- **Zwei Arten:** ein Minuten-Kontingent (Anfragen und Tokens eines API-Schlüssels: es füllt sich, während es gebraucht wird) und ein Fenster, das zu einer Zeit zurückgesetzt wird (die 5-Stunden- und Wochenfenster eines Plans, das Monatslimit eines Schlüssels).
- **Ein Balken je Konto und Fenster:** im Terminal ist jedes Fenster ein Textbalken - `[####--------]  37 % left  5h  resets in 2 h 10 min (14:20)` -, mit dem, was übrig ist (`7,500 of 10,000 requests left`, `USD 1.5 of USD 10 left`), `(warn)` ab der Warnschwelle, `(reached)` bei 100 % (nichts mehr übrig: der Balken ist leer) und `(old: 5 h ago)` bei einer Messung, die älter als eine Stunde ist; ein Minuten-Kontingent ist eine kleinere Zeile darunter (`per minute: tokens/min 30,000 of 40,000 left`), ohne Balken. `--json` behält, was es hatte, und fügt `models` (das Nutzungsmodell jedes Kontos bei der Warnschwelle Ihrer Einstellung) und `now` hinzu. Die Desktop-App zeigt dasselbe auf der Seite Monitor (**Nutzungslimits**, unter Modellkosten: ein Kasten je Konto, ein Balken je Fenster, der Reset als „Reset in 2 h 10 min" mit der Uhrzeit im Tooltip, „Stand: vor 12 Min." für das Alter der Messung; grün, orange ab 30 % Rest, rot ab 5 % Rest; ein LLM-Server von OpenRouter, Melious, OpenAI ... ohne Messung sagt, dass man ihn einmal nutzen oder das Abfragen erlauben soll) und in der Kopfzeile neben Notaus als kleine Anzeige des am stärksten genutzten Fensters („Claude 5h 37 % übrig", das Wort nur, wo die feste Breite Platz dafür hat - sonst „Claude 5h 37 %" -, alle Konten im Tooltip; ein Klick öffnet den Abschnitt; verborgen, bis ein Fenster einen Anteil hat; **Jetzt abfragen**, auch per Rechtsklick, führt `sandbox-ai llm limits --poll` für die Anbieter aus, die Sie unter Einstellungen > Nutzungslimits erlaubt haben, und nennt in der Statuszeile, was jeder geantwortet hat - gesperrt, mit dem Grund im Tooltip, solange nichts erlaubt ist; der Abschnitt ist nie kleiner als die Balken zweier Konten, bittet die Seite um Platz für drei, und ein langer Kontoname oder ein langes Alter wird mit „…" gekürzt, ganz im Tooltip). Die Weboberfläche hat dasselbe auf ihrer Seite Systemmonitor (**Nutzungslimits**, zwischen den Läufen und dem Verlauf): eine Karte je Konto - auch Plan-Anmeldungen, nicht nur LLM-Server - mit einem Balken je Fenster, dem, was übrig ist, dem Reset, dem Alter der Messung und ihrer Stufe in Farbe und in Worten nach dem, was übrig ist; sie liest nur (`sandbox-ai llm limits --json` auf dem Host, bei keinem Anbieter wird etwas abgefragt), und kein Schlüssel liegt je auf der Seite. Ein Fenster, das zu einer Zeit zurückgesetzt wird, aber nur sagt, was übrig ist (kein Limit, kein Anteil), ein Guthaben und die Minuten-Kontingente sind Zeilen, keine Balken - und kein Anbieter nennt in seinen Headern ein Tages- oder Wochenkontingent eines API-Schlüssels: Balken haben nur ein Plan (Claude, Codex), das Schlüssellimit von OpenRouter, OpenCode Go und Melious (abgefragt); die API-Schlüssel von OpenAI, Anthropic und xAI haben nur Minuten-Kontingente, DeepSeek meldet nur ein Guthaben (eine Zeile), und das Tageslimit für Anfragen bei Groq sowie die Tages- und Monatslimits von Mistral sind Fenster mit Balken.

- **Passiv, standardmäßig an** (`usage_limits`, `"passive"`): Der Proxy liest die Header der Antworten, die vorbeikommen - Anthropics `anthropic-ratelimit-*` (die Kontingente eines API-Schlüssels; die Auslastung `-unified-5h-` und `-7d-` eines Claude-Plans), `x-ratelimit-*` von OpenAI und Groq, die `x-codex-*`-Fenster von Codex mit einer ChatGPT-Anmeldung, `x-ratelimit-*-minute` von Mistral - in einen Eintrag je Konto: der genutzte Anteil, was übrig ist, wann jedes Fenster zurückgesetzt wird, das Guthaben eines Plans. Eine Zeile je Minute und Konto geht in das Spend-Log; `limits.json` im Statusverzeichnis hält das Neueste und einen Verlauf von höchstens einem Punkt je Minute.
- **Sie werden benachrichtigt** bei 80 % eines Fensters (`"warn"`), wenn es erreicht ist und wenn es zurückgesetzt wurde: Popup der App, Seite Aktivität (Art `limits`), Desktop und Telefonkanäle (`limits`). Eine abgelehnte Anfrage (429) nennt das Limit (Kontingent, Fenster, das Ausgabenlimit der Organisation) und wann es zurückgesetzt wird; die Minuten-Kontingente werden nur dann gemeldet.
- **Aktive Abfragen, standardmäßig aus:** vom Host aus (kein Schlüssel gelangt in die Sandbox), nur solange ein Lauf läuft, der den Anbieter nutzt, eine Anfrage für alle Läufe, alle `"interval"` Minuten (10), mit Rückzug nach einem 429 oder Fehler und `Retry-After` bis zu 30 Minuten. `"poll": ["NAME"]` nennt die abgefragten `--llm`-Server: OpenRouter (`/api/v1/key`: Limit, Verbrauch und Reset des Schlüssels), OpenCode Go (seine Nutzung), DeepSeek (das Guthaben), Melious (Abrechnung und Nutzung: inoffiziell, jede Form wird toleriert). `llm limits NAME --poll` fragt sofort.
- **Die Anmeldung bei einem Plan hat einen eigenen Schalter** (`"subscription": {"claude": true, "codex": true}`): Claudes `/api/oauth/usage` und ChatGPTs `/backend-api/wham/usage` sind nicht dokumentiert und können sich ändern, ausfallen oder Sie begrenzen. Die Anmeldung stammt nur aus dem eigenen Anmeldespeicher von sandbox-ai (`sandbox-ai login AGENT`), nie aus den Dateien eines Agenten; ohne sie nennen nur die Header die Limits eines Plans.
- **Zwei Plan-Anmeldungen sind zwei Konten** (die eigene Anmeldung einer Sitzung und die zentrale, zwei Claude-Konten): *Claude Plan-Anmeldung* und *Claude Plan-Anmeldung 1a2b3c4d* - ein Fingerabdruck des Kontos, das seine Antworten nennen (Anthropics Organisation, Codex' ChatGPT-Konto), nie die ID des Kontos oder das Token; eine Abfrage der zentralen Anmeldung ist dasselbe Konto wie ihre Antworten. Das wöchentliche Limit einer Modellfamilie heißt *wöchentlich (Opus)* / *wöchentlich (Sonnet)*, aus den Headern wie aus einer Abfrage.
- **Ein Admin-Schlüssel** (`"admin": {"anthropic": true, "openai": true}`, die Geheimnisse `ANTHROPIC_ADMIN_KEY` und `OPENAI_ADMIN_KEY`) fügt die Monatsausgaben der Organisation hinzu; standardmäßig aus, nur vom Host aus benutzt.
- **Standardmäßig, was übrig ist** (`"show"`, seit 0.2.83): Balken, Zeilen und Kopfzeile sagen, was von einem Fenster übrig ist, und füllen den Balken damit; `"show": "used"` (Einstellungen > Nutzungslimits: **Den verbrauchten Anteil zeigen**) zeigt stattdessen den verbrauchten Anteil. Die Farbe folgt in beiden Fällen dem Rest - grün, orange ab 30 % Rest, rot ab 5 % Rest -, nicht der Warnschwelle, die nur sagt, wann Sie benachrichtigt werden.
- Einstellen in der App (Einstellungen > Nutzungslimits), der Weboberfläche (Einstellungen) oder mit `sandbox-ai defaults set usage_limits '{"warn": 90, "poll": ["openrouter"]}'`.

### OpenRouter, Mistral und Melious

Drei Cloud-Anbieter haben Voreinstellungen: `sandbox-ai llm providers` listet sie (`--json`
für Programme) mit ihren APIs, dem Namen des Schlüssel-Geheimnisses, was jeder Agent mit ihnen
kann und was bei Ihren Daten dort zu wissen ist; `llm add NAME --provider openrouter|mistral|melious`
füllt einen gewöhnlichen OpenAI-kompatiblen Endpunkt aus der Voreinstellung (die Art, die URL, die
Anthropic-kompatible API, wo der Anbieter eine hat, das Geheimnis `OPENROUTER_API_KEY`,
`MISTRAL_API_KEY` oder `MELIOUS_API_KEY`; `--api-key-secret`, `--model` und `--url` bestimmen Sie).
Das Anlegen auf die alte Art (`llm add NAME -k openai-compatible -u URL -s SECRET`) geht weiter, und
der Anbieter wird in beiden Fällen an seinem Host erkannt. Einzelheiten, Quellen und was noch mit einem
echten Schlüssel zu bestätigen ist: [docs/design/cloud-llm-providers.md](../../../docs/design/cloud-llm-providers.md).

```bash
sandbox-ai secrets set OPENROUTER_API_KEY    # im Terminal gelesen; nie in der Sandbox
sandbox-ai llm add openrouter --provider openrouter --model anthropic/claude-sonnet-4.5
sandbox-ai llm models openrouter             # Kontext, Tools, Bilder, USD je Million Tokens
sandbox-ai llm check openrouter --agent opencode --model anthropic/claude-sonnet-4.5
sandbox-ai opencode --llm openrouter --no-provider-defaults     # ebenso codex, hermes, dsh, qwen, goose, openhands, nanobot, letta, pi
sandbox-ai claude --llm openrouter --no-provider-defaults       # Claude Code: die Anthropic-kompatible API von OpenRouter

sandbox-ai secrets set MISTRAL_API_KEY
sandbox-ai llm add mistral --provider mistral --model mistral-large-latest
sandbox-ai goose --llm mistral --no-provider-defaults
sandbox-ai claude --llm mistral --no-provider-defaults           # Mistral hat keine Messages-API: der Proxy übersetzt

sandbox-ai secrets set MELIOUS_API_KEY
sandbox-ai llm add melious --provider melious --model gpt-oss-120b
sandbox-ai claude --llm melious --no-provider-defaults           # Melious hat beide APIs mit einem Schlüssel
```

| Anbieter | OpenAI-Agenten (Chat Completions; Codex: Responses) | Claude Code (Anthropic Messages) | Schlüssel | Guthaben aufgebraucht |
|---|---|---|---|---|
| OpenRouter | `https://openrouter.ai/api/v1` (Codex: seine Responses-Beta) | `https://openrouter.ai/api`, dokumentiert für die Modelle `anthropic/...`; ein Start mit einem anderen Modell sagt es | `OPENROUTER_API_KEY` (`sk-or-...`) | HTTP 402 |
| Mistral | `https://api.mistral.ai/v1` (nativ; Codex: über Übersetzung) | keine: über Übersetzung | `MISTRAL_API_KEY` | - |
| Melious | `https://api.melious.ai/v1` (Codex: nicht dokumentiert) | `https://api.melious.ai` | `MELIOUS_API_KEY` (`sk-mel-...`) | HTTP 429 `billing_error` |

Codex, OpenCode, OpenCode 2, Qwen Code, DSH, Goose, OpenHands, nanobot, Letta Code, Pi, oh-my-pi, Mistral Vibe und ZCode bekommen die
OpenAI-URL, Hermes bei OpenRouter seinen eigenen Anbieter `openrouter` (mit einem Platzhalter in der
Form eines OpenRouter-Schlüssels: Hermes prüft das Präfix) und sonst `custom`; der Probelauf (`-n`)
zeigt die URL als `agent_url`. Nur der Host des Anbieters wird geöffnet, nur unterhalb seines Pfads
(`/api` bei OpenRouter), und der Schlüssel bleibt beim Verbindungs-Proxy, der ihn nur für diesen Host
auf die Leitung legt. sandbox-ai sendet kein `HTTP-Referer`, `X-Title` oder einen anderen Header,
der sagt, wer Sie sind. Anbieter laden keine Modelle für Sie: `llm show` lässt die Zeile über geladen
gehaltene andere Modelle weg.

`llm models NAME` zeigt, was die jeweilige API meldet: das Kontextfenster, Tool-Aufrufe, Bilder, die längste
Antwort und bei OpenRouter die USD je Million Tokens (`--json`: `capabilities`, `context`, `max_output`,
`price_in`, `price_out`; ein Modell ohne Chat-Completions, etwa Mistrals Embedding-Modelle, ist mit
`chat: false` markiert und wird keinem Agenten angeboten). `llm check NAME --agent AGENT --model MODEL`
sagt, ob dieser Agent dieses Modell dort nutzen kann: Tool-Aufrufe (die Coding-Agenten arbeiten über
Tool-Aufrufe), die API, die der Agent spricht, der Hinweis des Anbieters dazu und bei OpenRouter, wie viel
vom Limit des Schlüssels übrig ist.
Bei einem Start erfahren die Agenten das Kontextfenster jedes Modells aus dieser Liste, und keine Anfrage
verlangt mehr Tokens, als die Liste für eine Antwort nennt. `--llm-models all` (der Standard) bietet die Modelle
mit Tool-Aufrufen zuerst an und nie einen Bildgenerator; der Proxy gibt Mistral seine eigenen Feldnamen
(`random_seed`, `max_tokens`).

Geld: Die Kosten einer Anfrage, wie OpenRouter (`usage.cost`, unter einem Budget angefordert) oder Melious
(`billing_cost`) sie melden, zählen für `sandbox-ai spend` und die Budgets. Ist das Guthaben aufgebraucht
(OpenRouter HTTP 402, Melious HTTP 429 mit dem Fehlertyp `billing_error`), sagt der Proxy dem Agenten
*„the credits at OpenRouter are used up ... add credits or raise the key's limit“* im Fehler der jeweiligen
API (HTTP 402, den Agenten nicht wiederholen; ein gewöhnliches Ratenlimit geht unverändert durch). Ihre Daten:
OpenRouter leitet jede Anfrage an einen von vielen Modellanbietern (abhängig von diesem Anbieter und Ihren
Datenschutz-Einstellungen bei OpenRouter), Mistral ist ein französisches Unternehmen (wo Anfragen verarbeitet werden, steht in seinen Bedingungen), Melious gibt an,
Open-Weight-Modelle auf EU-Infrastruktur zu betreiben (eigene Angabe). Mistrals OpenAI-kompatibler Endpunkt (Public Preview) statt der
nativen API: `llm add mistral --provider mistral --url https://api.mistral.ai/openai/v1`.

### OpenCode mit einem Server im LAN, ohne ihn anzulegen

```bash
./sandbox-ai wizard models --kind ollama --host 192.168.1.20 --sort size
./sandbox-ai opencode --workspace "$HOME/src/demo" \
  --local-config ./opencode-local.json --allow-tcp 192.168.1.20:11434
```

`--local-config` kopiert die OpenCode-Konfiguration privat, entfernt alle
Standard-Cloud-Freigaben und deaktiviert Projektkonfiguration,
Modellkatalog-Abruf, Auto-Updates und Teilen. `--allow-tcp` öffnet genau den
Port des Servers. Die vom Wizard erzeugte Konfiguration nutzt OpenCodes
OpenAI-kompatiblen Provider (`http://IP:PORT/v1`). Auf diesem Weg erreicht die
Sandbox `localhost` des Hosts nicht: den Server ans LAN binden
(`OLLAMA_HOST=0.0.0.0`, in LM Studio „Serve on Local Network“,
`llama-server --host 0.0.0.0`, `vllm serve … --host 0.0.0.0`) und die LAN-IP
des Hosts verwenden, oder ihn mit `sandbox-ai llm add` als
`http://localhost:PORT` anlegen.

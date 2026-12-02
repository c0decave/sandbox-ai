# English read of the app's texts, chunks app-11 to app-15 (reader en-c, 2026-11-26)

Every English text of the five chunks read one by one, with its German, Polish and Finnish beside it (the code that
shows it looked up where the text alone did not tell what it is for; every label a text quotes checked against the
widget's real text, by script and by hand). Chunk = `i18n_catalog.chunk_of("app", key)` of the key as it was before
this read.

| Chunk | Read | Changed (English) | German only |
|---|---|---|---|
| app-11 | 453 of 453 | 9 | 1 |
| app-12 | 413 of 413 | 7 | 1 |
| app-13 | 409 of 409 | 6 | 2 |
| app-14 | 362 of 362 | 4 | 0 |
| app-15 | 440 of 440 | 7 | 1 |
| all | 2077 of 2077 | 33 | 5 |

Spelling: British with -ize, as en-a and en-b found; "license" (noun) became "licence" in the two texts of these
chunks. "directory" became "folder" (the glossary: never "directory" words): the setting "Preset directories" (now
"Preset folders", with its (?) text in help_texts.py and the web interface's heading), "the preset directories of
{host}" and "the sandbox's session directory".

## Changes

A changed English text keeps its Polish and Finnish line where it was (re-keyed in place, the merge rule of this
read), even where its new key hashes to another chunk. The same literal was changed in the code (tr(), N_()); the
web interface's copy of the four texts it shares ("Preset directories", "{percent} % busy of {cpus}", "low
(warning)", the bridge text "The sessions run on {a} and {b}: …") was changed with it (app.js, i18n.js, lang/pl.js,
lang/fi.js).

| Chunk | Key (60) | Before | After | Why | de/pl/fi |
|---|---|---|---|---|---|
| app-11 | medium | medium (a preset's difficulty) | difficulty\|medium (shown: medium) | unclear: Polish and Finnish had kept "medium" as the security mode's name | de/pl/fi re-keyed; re-translated: pl (średni), fi (keskivaikea) |
| app-11 | The preset's texts hold control, direction or zero-width ch… | The preset's texts hold control, direction or zero-width characters: it would show as something else than it is. | The preset's texts hold control, direction or zero-width characters: it would show as something other than it is. | grammar | de/pl/fi re-keyed |
| app-11 | calls per minute and side (1 to 600) | calls per minute and side (1 to 600) | calls per minute from each side (1 to 600) | unclear | de/pl/fi re-keyed; re-translated: de, pl, fi |
| app-11 | Take back the taint of {run}? Untrusted content entered it;… | Take back the taint of {run}? Untrusted content entered it; the rules for tainted runs (what it may reach, what is asked) no longer hold until such content enters it again. Only when you checked what came in. | Lift the taint of {run}? Untrusted content entered it; the rules for tainted runs (what it may reach, what is asked) no longer hold until such content enters it again. Only when you checked what came in. | term | de/pl/fi re-keyed; re-translated: de |
| app-11 | The sandbox-ai on {host} is too old for this: `sandbox-ai {… | The sandbox-ai on {host} is too old for this: `sandbox-ai {command}` there does not know {options}. Update the host (Hosts › Update), then try again. | The sandbox-ai on {host} is too old for this: `sandbox-ai {command}` there does not know {options}. Update the host (Hosts › Update sandbox-ai), then try again. | wrong | de/pl/fi re-keyed; re-translated: de, pl |
| app-11 | As a helper in a sandbox of its own: the lead asks it (its … | DE: Als Helfer in einer eigenen Sandbox: die Leitung fragt ihn (sein MCP-Tool ask) | DE: Als Helfer in einer eigenen Sandbox: die Leitung fragt ihn (sein MCP-Werkzeug ask) | term (de) | de re-translated (English, pl, fi unchanged) |
| app-11 | {name} is not a server of yours (built in, a team's board o… | {name} is not a server of yours (built in, a team's board or a project's): it is not changed here. | {name} is not a server of yours (built in, a team's task board or a project's): it is not changed here. | term | de/pl/fi re-keyed |
| app-11 | Downloaded and checked: {version} (Install now installs it) | Downloaded and checked: {version} (Install now installs it) | Downloaded and checked: {version} (Install now… installs it) | wrong | de/pl/fi re-keyed; re-translated: de, pl, fi |
| app-11 | Stop every member of team {name} on {host} and its board? W… | Stop every member of team {name} on {host} and its board? What runs in them ends now. | Stop every member of team {name} on {host} and its task board? What runs in them ends now. | term | de/pl/fi re-keyed |
| app-11 | Files on | Files on | Files on: | fragment | de/pl/fi re-keyed; re-translated: de, pl, fi |
| app-12 | {percent} % busy of {cpus} | {percent} % busy of {cpus} | {percent} % busy (CPUs: {cpus}) | unclear | de/pl/fi re-keyed; re-translated: de, pl, fi |
| app-12 | The record of team {name} on {host} is damaged. Delete it w… | The record of team {name} on {host} is damaged. Delete it with every member of its name ({members})? They are stopped, then their HOMEs and the board are removed for good; the workspace stays. | The record of team {name} on {host} is damaged. Delete it with every member of its name ({members})? They are stopped, then their HOMEs and the task board are removed for good; the workspace stays. | term | de/pl/fi re-keyed |
| app-12 | Cannot go along: {problem} | Cannot go along: {problem} | Cannot be taken along: {problem} | unclear | de/pl/fi re-keyed |
| app-12 | What could be freed, each with how much, whether it is safe… | What could be freed, each with how much, whether it is safe while starts run, and the exact command (hover a row). Tick what to do and Apply selected: it is asked first, then each command runs on its own. Nothing is removed before. | What could be freed, each with how much, whether it is safe while starts run, and the exact command (hover a row). Tick what to do and Apply selected…: it is asked first, then each command runs on its own. Nothing is removed before. | wrong | de/pl/fi re-keyed; re-translated: de, pl, fi |
| app-12 | a sandbox of its own, the agent's tool ask | DE: eine eigene Sandbox, das Tool ask des Agenten | DE: eine eigene Sandbox, das Werkzeug ask des Agenten | term (de) | de re-translated (English, pl, fi unchanged) |
| app-12 | android-dev: Android development (everything of android, th… | android-dev: Android development (everything of android, the SDK for API 37, 36 and 35, NDK, emulator, Gradle, Kotlin; about 4.1 GB; building it accepts Google's Android SDK license) | android-dev: Android development (everything of android, the SDK for API 37, 36 and 35, NDK, emulator, Gradle, Kotlin; about 4.1 GB; building it accepts Google's Android SDK licence) | spelling | de/pl/fi re-keyed |
| app-12 | board: {error} | board: {error} | task board: {error} | term | de/pl/fi re-keyed; re-translated: fi |
| app-12 | Preset directories | Preset directories | Preset folders | term | de/pl/fi re-keyed |
| app-13 | The one that reaches observes the other and alerts you. | The one that reaches observes the other and alerts you. | The session that reaches the other observes it and alerts you. | unclear | de/pl/fi re-keyed; re-translated: fi |
| app-13 | Show the (?) help buttons (the Help page, the tours and F1 … | DE: Die (?)-Hilfeknöpfe zeigen (die Hilfe-Seite, die Touren und F1 bleiben) | DE: Die (?)-Hilfe-Schaltflächen zeigen (die Hilfe-Seite, die Touren und F1 bleiben) | term (de) | de re-translated (English, pl, fi unchanged) |
| app-13 | A bridge lets session A reach session B through a broker on… | DE: Eine Brücke lässt Sitzung A Sitzung B über einen Broker auf ihrem Host erreichen (nie ein Weg zwischen den Sandboxen): Jede bekommt einen MCP-Server bridge-PEER. Nur Sie legen eine an, erweitern oder beenden sie. | DE: Eine Brücke lässt Sitzung A Sitzung B über einen Vermittler auf ihrem Host erreichen (nie ein Weg zwischen den Sandboxen): Jede bekommt einen MCP-Server bridge-PEER. Nur Sie legen eine an, erweitern oder beenden sie. | term (de) | de re-translated (English, pl, fi unchanged) |
| app-13 | {host}'s sandbox-ai is too old for this log: update it (Hos… | {host}'s sandbox-ai is too old for this log: update it (Hosts page: Update). | {host}'s sandbox-ai is too old for this log: update it (Hosts › Update sandbox-ai). | wrong | de/pl/fi re-keyed; re-translated: de, pl, fi |
| app-13 | It works in a sandbox of its own on the team's workspace an… | It works in a sandbox of its own on the team's workspace and takes its tasks from the team's board. A security mode laxer than the others' is flagged: they share the workspace. | It works in a sandbox of its own on the team's workspace and takes its tasks from the team's task board. A security mode laxer than the others' is flagged: they share the workspace. | term | de/pl/fi re-keyed |
| app-13 | A SOCKS port at 127.0.0.1:9050 in every sandbox with {name}… | A SOCKS port at 127.0.0.1:9050 in every sandbox with {name}: what goes through it passes the connection proxy by (no allow-list, no questions, no log of its requests). Add it? | A SOCKS port at 127.0.0.1:9050 in every sandbox with {name}: what goes through it bypasses the connection proxy (no allow-list, no questions, no log of its requests). Add it? | grammar | de/pl/fi re-keyed |
| app-13 | What the member should do; it reports back on the board. | What the member should do; it reports back on the board. | What the member should do; it reports back on the task board. | term | de/pl/fi re-keyed |
| app-13 | An MCP server waits for calls between them: if no running s… | An MCP server waits for calls between them: if no running sandbox uses it any more, sandbox-ai mcp stop {server} (it ends it for every sandbox that uses it) | An MCP server waits between calls: if no running sandbox uses it any more, stop it with sandbox-ai mcp stop {server} (that ends it for every sandbox that uses it) | unclear | de/pl/fi re-keyed; re-translated: pl, fi |
| app-14 | Loaded JIT (at its first request), with an idle TTL: LM Stu… | Loaded JIT (at its first request), with an idle TTL: LM Studio may unload it when another sandbox's model is loaded: Auto-Evict; see Help > Keeping models loaded. | Loaded JIT (at its first request), with an idle TTL: LM Studio may unload it when another sandbox's model is loaded: Auto-Evict; see Help > Keeping models loaded on the server. | wrong | de/pl/fi re-keyed; re-translated: pl, fi |
| app-14 | The sessions run on {a} and {b}: each host runs its half of… | The sessions run on {a} and {b}: each host runs its half of the bridge, and this machine passes their messages on over two SSH connections (the hosts never connect to each other). When this machine sleeps or loses a host, it re-establishes the bridge with the same grant once both sessions still run (sandbox-ai 0.1.99 or later on both; else it ends); both need sandbox-ai 0.1.98 or later. | The sessions run on {a} and {b}: each host runs its half of the bridge, and this machine passes their messages on over two SSH connections (the hosts never connect to each other). When this machine sleeps or loses a host, it re-establishes the bridge with the same grant if both sessions still run (sandbox-ai 0.1.99 or later on both; else it ends); both need sandbox-ai 0.1.98 or later. | grammar | de/pl/fi re-keyed; re-translated: de |
| app-14 | low (warning) | low (warning) | low-memory warning | unclear | de/pl/fi re-keyed; re-translated: de, pl, fi |
| app-15 | LM Studio may unload {models} when another sandbox's model … | LM Studio may unload {models} when another sandbox's model is loaded: Auto-Evict; see Help > Keeping models loaded. Keep loaded loads it explicitly. | LM Studio may unload {models} when another sandbox's model is loaded: Auto-Evict; see Help > Keeping models loaded on the server. Keep loaded loads it explicitly. | wrong | de/pl/fi re-keyed; re-translated: pl, fi |
| app-15 | sandbox-ai keeps memory per project (its first workspace): … | DE: sandbox-ai führt das Gedächtnis je Projekt (sein erster Arbeitsordner): Jeder spätere Start und jede fortgesetzte Sitzung davon bekommt diese Dateien; eine jetzt laufende Sitzung behält ihre eigene Kopie, bis sie endet. Claudes Auto-Memory kommt als Dateien hinzu (mit einer Zeile in MEMORY.md), alles andere wird an die Gedächtnisdatei des Agenten angehängt; eine Datei dieses Namens mit anderem Inhalt wird nie ersetzt. | DE: sandbox-ai führt das Gedächtnis je Projekt (sein erster Arbeitsordner): Jeder spätere Start und jede fortgesetzte Sitzung davon bekommt diese Dateien; eine jetzt laufende Sitzung behält ihre eigene Kopie, bis sie endet. Claudes Auto-Gedächtnis kommt als Dateien hinzu (mit einer Zeile in MEMORY.md), alles andere wird an die Gedächtnisdatei des Agenten angehängt; eine Datei dieses Namens mit anderem Inhalt wird nie ersetzt. | term (de) | de re-translated (English, pl, fi unchanged) |
| app-15 | A VPN is set up before the agent starts (its tunnel and kil… | A VPN is set up before the agent starts (its tunnel and kill switch are the sandbox's network): a running sandbox cannot be given one. Restart it with --vpn PROFILE (Sessions › Resume with options…). | A VPN is set up before the agent starts (its tunnel and kill switch are the sandbox's network): a running sandbox cannot be given one. Restart it with --vpn PROFILE (Sessions › Resume with…). | wrong | de/pl/fi re-keyed; re-translated: de, pl |
| app-15 | {run} cannot be given the Git login for {url} through its c… | {run} cannot be given the Git login for {url} through its connection proxy.  The only other way puts the token into the sandbox's session directory for its Git: the agent can read it there. Give it so?  {why} | {run} cannot be given the Git login for {url} through its connection proxy.  The only other way puts the token into the sandbox's session folder for its Git: the agent can read it there. Give it so?  {why} | term | de/pl/fi re-keyed; re-translated: de, pl |
| app-15 | It is built in the store first from {by}'s downloads ({size… | It is built in the store first from {by}'s downloads ({size} MiB, each checked against the signed catalog's recipe); its license is asked next. | It is built in the store first from {by}'s downloads ({size} MiB, each checked against the signed catalog's recipe); its licence is asked next. | spelling | de/pl/fi re-keyed |
| app-15 | Add {path} to the preset directories of {host}? Every later… | Add {path} to the preset directories of {host}? Every later start there reads presets from it too: whoever can write that folder chooses what a preset there sets. | Add {path} to the preset folders of {host}? Every later start there reads presets from it too: whoever can write that folder chooses what a preset there sets. | term | de/pl/fi re-keyed |
| app-15 | Its own MCP servers and ruleset belong in the project's fil… | Its own MCP servers and ruleset belong in the project's file: create it on the Board (New from preset) to have them; only its options are here. | Its own MCP servers and ruleset belong in the project's file: create it on the Board (New from preset…) to have them; only its options are here. | wrong | de/pl/fi re-keyed; re-translated: de, pl, fi |
| app-15 | Teams of agents on one workspace, on this machine or a host… | Teams of agents on one workspace, on this machine or a host: one sandbox per agent, the lead hands the others tasks on the team's board. | Teams of agents on one workspace, on this machine or a host: one sandbox per agent, the lead hands the others tasks on the team's task board. | term | de/pl/fi re-keyed |
| app-14 | the start’s workspace | the start’s workspace (a curly apostrophe) | (removed: the code uses the existing "the start's workspace", same in all four) | style | entry removed in all four |

## Read and left as they are (decided, not overlooked)

- "model server" (25 texts across the app, labels "Model server", "Model servers" among them) is the app's own
  general word beside the page name "LLM servers"; only a text that names the page must say "LLM servers". Not
  changed here (it would touch every chunk); a glossary decision (below).
- Form labels that read as one sentence with their field: "Use the checkout at" + a path, "HOME kept in" + a path,
  "To host" + a host chooser (a form row), "Start from" (a wizard page's title), "Disconnect from" (a submenu).
- Column headers "Token from", "As", "To allow it" (also shared with the web interface): clear above their column.
- "Help > Videos", "Help > Show the log": the app writes every Help reference with ">" (10 texts, none with "›").
- "The Team part is for the next start: {start} cannot lead a team while it runs (paused, a member already, or
  started by an older sandbox-ai)." (app-13): "while it runs" is narrower than the truth (a running session can
  lead a team without a restart: Make it a team now…), but its twin in app-10 says the same and the reasons in
  brackets make it clear; left so that both stay one wording.
- "a folder of {host} (the same path keeps it)" (placeholder) and its Help line say the same; not changed alone.
- "the Images page, New variant, makes one" quotes the button without its "…" ("New variant…"), as its twin "None
  yet - the Images page, New variant, makes one" (another chunk) does: left so that both stay one wording.
- "right click" (4 texts) and "right-click" (4 texts) both stand in the app: not unified here (churn).
- Counting texts flagged for the plural machinery (i18n_catalog.counted), not changed: "{requests} HTTP requests,
  {processes} processes; pushes: {ok} checked, {refused} refused" (four counts; Finnish counts by "n": processes),
  "Put the workspaces of {name} back as they were at {time}? Files changed since then: {changed} …" (label: number
  forms, fine), "{shown} of {total} models" (Polish counts by "n": total).

## Left for others (outside these chunks or outside the app's table: not changed here, so that the branches merge)

- "preset directories" stays in two app texts of other chunks: app-16 "This sandbox-ai has no extra preset
  directories yet; update it.", app-20 "Cannot list the preset directories: {error}"; and in the Help:
  help_content.py line 3164 (English "from its extra preset directories"). The setting is now "Preset folders".
- The web interface's own texts with the same faults (not shared with the app, so not changed here): i18n.js
  "android-dev: Android development - … Google's Android SDK license)" (licence), "{name} on {host} cannot be given
  the Git login for {url} … session directory …" (folder), "a SOCKS port in the sandbox (passes the connection proxy
  by)" and "Give the sandboxes of {profile} on {host} a SOCKS port? What goes through it passes the connection proxy
  by: …" (bypasses), "What the member should do (it reports back on the board)" (task board), "… Tick what to do
  and Apply selected: …" (the button is "Apply selected…"), "Take back the taint of {name} on {host}? …" (the
  glossary's "lift the taint").
- app-17 "A member works in a sandbox of its own on the team's workspace and takes its tasks from the team board."
  (operator_window.py) and app-17 "… a member's task on the team board" say "team board" (the glossary: "the task
  board").
- The core's own monitor text "an MCP server waits for calls between them: …" (tests/test_monitor.py line 616, the
  CLI side) has the wording this read changed in the app.
- Tests that failed before this read too (checked on the base be950e0a7 in a worktree of its own):
  test_error_lines.py::test_no_message_goes_through_the_names_printable (backend.py lines 5886 and 5900, files.py
  2206: printable() of a message) and test_help_hover.py::test_terms_explain_themselves_on_hover_with_or_without_
  question_marks (the setting keep_at_stop has no (?) text).

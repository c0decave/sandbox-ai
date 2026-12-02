# English read of the app's texts, chunks app-06 to app-10 (reader en-b, 2026-11-26)

Every English text of the five chunks read one by one, with its German, Polish and Finnish beside it (the code that
shows it looked up where the text alone did not tell what it is for, and every quoted label checked against the
widget's real text). Chunk = `i18n_catalog.chunk_of("app", key)` of the key as it was before this read.

| Chunk | Read | Changed (English) | German only |
|---|---|---|---|
| app-06 | 410 of 410 | 8 | 2 |
| app-07 | 387 of 387 | 8 | 4 |
| app-08 | 423 of 423 | 14 | 1 |
| app-09 | 415 of 415 | 9 | 2 |
| app-10 | 413 of 413 | 9 | 1 |
| all | 2048 of 2048 | 48 | 10 |

Spelling: British with -ize, as en-a found. "license" (noun) became "licence" in the four texts of these chunks
(the dialog title "Licence" too); "SIL Open Font License" and the Android SDK's "License Agreement" are product
names and stay. "directory" (twice, "a system directory", "a directory every user can write", "Its run directory")
became "folder" (the glossary: never "directory" words); "Unchecked:" became "Unticked:" as the app's other check box
explanations say (Ticked / Unticked).

## Changes

A changed English text keeps its Polish and Finnish line where it was (re-keyed in place, the merge rule of this
read), even where its new key hashes to another chunk. The same literal was changed in the code (tr(), N_()), and
the web interface's copy of the two texts it shares ("Or: the URL is the secret", "leads": app.js, i18n.js,
lang/pl.js, lang/fi.js).

| Chunk | Key (60) | Before | After | Why | de/pl/fi |
|---|---|---|---|---|---|
| app-06 | A server named {name} is registered on this host already: c… | A server named {name} is registered on this host already: check Replace below, or cancel and use Edit… in the list. | A server named {name} is registered on this host already: tick “Replace an LLM server of that name” below, or cancel and use Edit… in the list. | wrong | re-keyed; re-translated: pl, fi |
| app-06 | Sandboxes of | Sandboxes of | Sandboxes from: | fragment | re-keyed; re-translated: de, pl, fi |
| app-06 | Rulesets allow, ask or deny each request and tool call ({co… | (English unchanged) | DE: Regelwerke erlauben jede Anfrage und jeden Werkzeugaufruf, fragen nach oder lehnen ab ({count}) | term (de) | de re-translated |
| app-06 | Delete these {count} teams on {host}? Their members are sto… | Delete these {count} teams on {host}? Their members are stopped, then their HOMEs and the boards are removed for good; the workspaces stay. | Delete these {count} teams on {host}? Their members are stopped, then their HOMEs and task boards are removed for good; the workspaces stay. | term | de/pl/fi re-keyed |
| app-06 | The newest release published on {source}: its videos are ch… | The newest release published on {source}: its videos are checked as these would have been | The newest release published on {source}: its videos are checked the same way | unclear | de/pl/fi re-keyed |
| app-06 | Give the team a name: its board is shown here once it runs. | Give the team a name: its board is shown here once it runs. | Give the team a name: its task board is shown here once it runs. | term | de/pl/fi re-keyed |
| app-06 | The team's name: its members are the sessions NAME-AGENT, i… | The team's name: its members are the sessions NAME-AGENT, its board the MCP server team-NAME. | The team's name: its members are the sessions NAME-AGENT, its task board the MCP server team-NAME. | term | de/pl/fi re-keyed |
| app-06 | {host} runs a sandbox-ai that cannot change a running sandb… | {host} runs a sandbox-ai that cannot change a running sandbox's security mode yet (sandbox-ai mode): update it (Hosts › Update), or restart the session with --mode there. | {host} runs a sandbox-ai that cannot change a running sandbox's security mode yet (sandbox-ai mode): update it (Hosts › Update sandbox-ai), or restart the session with --mode there. | wrong | re-keyed; re-translated: de, pl |
| app-06 | Which member of team {team} stops and leaves it? Its tasks … | Which member of team {team} stops and leaves it? Its tasks not done yet are closed on the board; its session is kept. | Which member of team {team} stops and leaves it? Its tasks not done yet are closed on the task board; its session is kept. | term | de/pl/fi re-keyed |
| app-06 | Another agent in a sandbox of its own on the same /work (--… | (English unchanged) | DE: Ein weiterer Agent in einer eigenen Sandbox auf demselben /work (--helper): Der Agent gibt ihm mit seinem Werkzeug ask Aufgaben. Läuft das Projekt, kann er sofort hinzukommen | term (de) | de re-translated |
| app-07 | sandbox-ai team delete: stopped, then its members' HOMEs an… | sandbox-ai team delete: stopped, then its members' HOMEs and the board removed | sandbox-ai team delete: stopped, then its members' HOMEs and the task board removed | term | de/pl/fi re-keyed |
| app-07 | Delete team {name} on {host}? Its members are stopped, then… | Delete team {name} on {host}? Its members are stopped, then their HOMEs and the board are removed for good; the workspace stays. | Delete team {name} on {host}? Its members are stopped, then their HOMEs and the task board are removed for good; the workspace stays. | term | de/pl/fi re-keyed |
| app-07 | {run}: {count} more safeguard events | (English unchanged) | DE: {run}: {count} weitere Ereignisse der Schutzmaßnahmen | grammar (de) | de re-translated |
| app-07 | Attach to {name} in a terminal tab (detach with Ctrl-b d: i… | (English unchanged) | DE: Mit {name} in einem Terminal-Tab verbinden (trennen mit Strg-b d: er läuft weiter) | term (de) | de re-translated |
| app-07 | The same tool call with the same result this many times: a … | (English unchanged) | DE: So oft derselbe Werkzeugaufruf mit demselben Ergebnis: Ein Hinweis sagt es dem Modell (0: aus) | term (de) | de re-translated |
| app-07 | The sandbox-ai on {host} does not have this yet: update it … | The sandbox-ai on {host} does not have this yet: update it (Hosts: Update, or sandbox-ai hosts update {host}). | The sandbox-ai on {host} does not have this yet: update it (Hosts › Update sandbox-ai, or sandbox-ai hosts update {host}). | wrong | re-keyed; re-translated: de, pl, fi |
| app-07 | {what}: allowed always for this project, as an answer to th… | {what}: allowed always for this project, as an answer to the lookup is: only the name's public addresses are opened, now and at every later start. | {what}: allowed always for this project as a name: only its public addresses are opened, now and at every later start. | unclear | re-keyed; re-translated: de, pl, fi |
| app-07 | Whose parameters: every model's, or one model's (over every… | Whose parameters: every model's, or one model's (over every model's) | Whose parameters: every model's, or one model's (they override every model's) | unclear | re-keyed; re-translated: de, pl, fi |
| app-07 | One file with everything its start needs that exists only h… | One file with everything its start needs that exists only here: its options, the board, the MCP and LLM servers, rulesets, kits, presets and image recipes it uses. Folders become placeholders, asked for where it is imported (their contents are not in it). | One file with everything its start needs that exists only here: its options, the board, the MCP and LLM servers, rulesets, kits, presets and image recipes it uses. Folders become placeholders that the import asks for (their contents are not in it). | unclear | de/pl/fi re-keyed |
| app-07 | Its MCP tool calls, one row each: time, server, tool, decis… | (English unchanged) | DE: Seine MCP-Werkzeugaufrufe, einer je Zeile: Zeit, Server, Werkzeug, Entscheidung, Grund, Argumente ({command}) | term (de) | de re-translated |
| app-07 | Its run directory is not there (any more). | Its run directory is not there (any more). | Its run folder is not there (any more). | term | de/pl/fi re-keyed |
| app-07 | {start} leads the team {team} now. Tell it about its team (… | {start} leads the team {team} now. Tell it about its team (the board's instructions say it too): | {start} leads the team {team} now. Tell it about its team (the task board's instructions say it too): | term | de/pl/fi re-keyed |
| app-08 | Service image {names}: not built - its license was not acce… | Service image {names}: not built - its license was not accepted (sandbox-ai images build-image NAME --builtin NAME asks for it). | Service image {names}: not built - its licence was not accepted (sandbox-ai images build-image NAME --builtin NAME asks for it). | spelling | de/pl/fi re-keyed |
| app-08 | The sandbox-ai there does not know llm status yet: update t… | The sandbox-ai there does not know llm status yet: update the host (Hosts › Update). | The sandbox-ai there does not know llm status yet: update the host (Hosts › Update sandbox-ai). | wrong | re-keyed; re-translated: de, pl |
| app-08 | Runs scripts/vendor_xterm.py: the pinned xterm.js from regi… | Runs scripts/vendor_xterm.py: the pinned xterm.js from registry.npmjs.org, checked before it is used | Downloads the pinned xterm.js from registry.npmjs.org and checks it before it is used (scripts/vendor_xterm.py) | developer note | re-keyed; re-translated: de, pl, fi |
| app-08 | xterm.js is not vendored ({files}); run scripts/vendor_xter… | xterm.js is not vendored ({files}); run scripts/vendor_xterm.py | xterm.js is missing ({files}): scripts/vendor_xterm.py downloads it | developer note | re-keyed; re-translated: de, pl, fi |
| app-08 | a directory every user can write | a directory every user can write | a folder every user can write | term | de/pl/fi re-keyed |
| app-08 | Posted on the board of team {team}. | Posted on the board of team {team}. | Posted on the task board of team {team}. | term | de/pl/fi re-keyed |
| app-08 | One short video per page of the app, with sound, in the ord… | (English unchanged) | DE: Ein kurzes Video je Seite der App, mit Ton, in der Reihenfolge der Navigation. Ein Klick spielt es in der App ab; die Schaltfläche neben dem (?) einer Seite spielt das Video zu ihr. | term (de) | de re-translated |
| app-08 | JIT: LM Studio may unload it when another sandbox's model i… | JIT: LM Studio may unload it when another sandbox's model is loaded (Auto-Evict; Help > Keeping models loaded) | JIT: LM Studio may unload it when another sandbox's model is loaded (Auto-Evict; Help > Keeping models loaded on the server) | wrong | re-keyed; re-translated: pl, fi |
| app-08 | The lead talks to you and hands the others tasks on the tea… | The lead talks to you and hands the others tasks on the team's board | The lead talks to you and hands the others tasks on the team's task board | term | de/pl/fi re-keyed |
| app-08 | No model server of yours read yet (Model servers page), or … | No model server of yours read yet (Model servers page), or this sandbox-ai has no use cases (sandbox-ai llm recommend) | No model server of yours read yet (LLM servers page), or this sandbox-ai has no use cases (sandbox-ai llm recommend) | wrong | re-keyed; re-translated: de, pl, fi |
| app-08 | Or: the URL is the secret | Or: the URL is the secret | URL secret (instead of the URL) | fragment | re-keyed; re-translated: de, pl, fi |
| app-08 | resolve | resolve | {text} (fix: {fix}) | fragment | re-keyed; re-translated: de, pl, fi |
| app-08 | Its tasks not done yet are closed on the board. Its session… | Its tasks not done yet are closed on the board. Its session {session} and its HOME are kept, stopped: `sandbox-ai delete {session} --yes` deletes them. | Its tasks not done yet are closed on the task board. Its session {session} and its HOME are kept, stopped: `sandbox-ai delete {session} --yes` deletes them. | term | de/pl/fi re-keyed |
| app-08 | {start} leads a new team now, without a restart: its task b… | {start} leads a new team now, without a restart: its task board is attached to it. Add members afterwards (Agents ▸ Add member…). | {start} leads a new team now, without a restart: its task board is attached to it. Add members afterwards (Agents › Add member…). | style | re-keyed; re-translated: de, pl, fi |
| app-08 | Rule {rule} of the ruleset {ruleset} denies it. The network… | Rule {rule} of the ruleset {ruleset} denies it. The network settings do not change what a ruleset decides; “Allow always” adds an exception to a ruleset of yours. | Rule {rule} of the ruleset {ruleset} denies it. The network settings do not change what a ruleset decides; “Always, also for later sessions…” adds an exception to a ruleset of yours. | wrong | re-keyed; re-translated: de, pl, fi |
| app-09 | Restart {instances} of {name} with the image its definition… | (English unchanged) | DE: {instances} von {name} mit dem Image neu starten, das seine Definition nennt? Ihre offenen MCP-Verbindungen enden jetzt (ein laufender Werkzeugaufruf schlägt fehl); die Starts, denen sie dienen, erreichen das neue Image mit ihrer nächsten Verbindung (Claude Code: /mcp, Reconnect). | term (de) | de re-translated |
| app-09 | {name} {version} (built on the host first, from its publish… | {name} {version} (built on the host first, from its publisher's downloads: the start offers it and asks for its license) | {name} {version} (built on the host first, from its publisher's downloads: the start offers it and asks for its licence) | spelling | de/pl/fi re-keyed |
| app-09 | License | License | Licence | spelling | de/pl/fi re-keyed |
| app-09 | {name} {version} (built on this machine from its publisher'… | {name} {version} (built on this machine from its publisher's downloads first: a license to accept) | {name} {version} (built on this machine from its publisher's downloads first: a licence to accept) | spelling | de/pl/fi re-keyed |
| app-09 | The sandbox-ai on {host} is {version}: sandbox-ai shell nee… | The sandbox-ai on {host} is {version}: sandbox-ai shell needs 0.1.97 or later. Update it first (Hosts: Update, or sandbox-ai hosts update {host}). | The sandbox-ai on {host} is {version}: sandbox-ai shell needs 0.1.97 or later. Update it first (Hosts › Update sandbox-ai, or sandbox-ai hosts update {host}). | wrong | re-keyed; re-translated: de, pl, fi |
| app-09 | Update or Update all: each host's own sandbox-ai update, si… | Update or Update all: each host's own sandbox-ai update, signed, as install.sh installed it there. | Update sandbox-ai or Update all: each host's own sandbox-ai update, signed, as install.sh installed it there. | wrong | re-keyed; re-translated: de, pl |
| app-09 | OpenCode: automatic compaction, old tool output pruned, lon… | (English unchanged) | DE: OpenCode: automatische Compaction, alte Werkzeugausgaben entfernt, lange Werkzeugausgaben gekürzt | term (de) | de re-translated |
| app-09 | What it was refused and why, its MCP servers' and helpers' … | What it was refused and why, its MCP servers' and helpers' too, with Allow for this run, Always, Ask again and Deny (sandbox-ai approvals blocked) | What it was refused and why, its MCP servers' and helpers' too: allow it for this run or always, ask again or deny it for this run (sandbox-ai approvals blocked) | wrong | re-keyed; re-translated: de, pl, fi |
| app-09 | image | image | image generation | unclear | de/pl/fi re-keyed |
| app-09 | A publish login cannot be given to a sandbox that runs: its… | A publish login cannot be given to a sandbox that runs: its tools' variables are set when it starts, and the questions before every upload are rules of that start. Restart it with --publish KIND (Sessions › Resume with options…); the token alone, without those questions: the Secrets tab's Give to a running sandbox… (as an API key). | A publish login cannot be given to a sandbox that runs: its tools' variables are set when it starts, and the questions before every upload are rules of that start. Restart it with --publish KIND (Sessions › Resume with…); the token alone, without those questions: the Secrets tab's Give to a running sandbox… (as an API key). | wrong | re-keyed; re-translated: de, pl |
| app-09 | Waits kept from the last start of the app that cannot be us… | Waits kept from the last start of the app that cannot be used were dropped: {list} | Bridge waits kept from the app's last start could not be used and were dropped: {list} | unclear | re-keyed; re-translated: de, pl, fi |
| app-10 | sandbox-ai team stop: every member and the board end | sandbox-ai team stop: every member and the board end | sandbox-ai team stop: every member and the task board end | term | de/pl/fi re-keyed |
| app-10 | {action} the emulated device | {action} the emulated device | Emulated device: {action} | fragment | de/pl/fi re-keyed |
| app-10 | leads | leads | (removed: the role column uses the existing "lead") | grammar | entry removed in all four |
| app-10 | Ask you | Ask you | (removed: the field's accessible name is its label "Ask you about") | fragment | entry removed in all four |
| app-10 | a system directory | a system directory | a system folder | term | de/pl/fi re-keyed |
| app-10 | Switch the project: the Board page, the Board, Connections,… | Switch the project: the Board page, the Board, Connections, Statistics, Files and Approvals follow it | Switch the project: the Board page, Connections, Statistics, the File manager and Approvals follow it | wrong | re-keyed; re-translated: de, pl, fi |
| app-10 | Start now starts this setup as the new session {name} (or t… | Start now starts this setup as the new session {name} (or the name you type). | Press Start: this setup starts as the new session {name} (or under the name you type). | unclear | re-keyed; re-translated: de, pl, fi |
| app-10 | Search for preset, then start the tour that builds and save… | Search for preset, then start the tour that builds and saves a preset of your own. | Search for “preset”, then start the tour that builds and saves a preset of your own. | unclear | re-keyed; re-translated: de, fi |
| app-10 | Change the profile in place (sandbox-ai vpn set): its provi… | (English unchanged) | DE: welches Geheimnis seinen Login oder Auth-Key hält → welches Geheimnis seine Anmeldung oder seinen Auth-Key hält | term (de) | de re-translated |
| app-10 | Unchecked: kept starts never expire (keep_days 0). Without … | Unchecked: kept starts never expire (keep_days 0). Without keep_days on the host they go after 90 days unused (sandbox-ai's default: Clean up… and the daily pass) | Unticked: kept starts never expire (keep_days 0). Without keep_days on the host they go after 90 days unused (sandbox-ai's default: Clean up… and the daily pass) | term | de/pl/fi re-keyed |

## Read and left as they are (decided, not overlooked)

- "{mode} is {direction} than {was}." (security_mode.plan_text, {direction} = "stricter"/"laxer"): a comparative
  adjective as the value reads right in all four languages (German strenger/lockerer, Polish surowszy/łagodniejszy
  agree with the masculine "tryb", Finnish tiukempi/löysempi); not split.
- Label + chooser sentences: "Remove kept starts unused for" + a duration; column headers "Frees", "A may", "B may",
  "Tried by", "not seen since" + a time: clear where they stand.
- "board" in lower case where it is the diagram built on the Board page ("Save the board as a preset…", "Create
  the board with every placeholder", "opens the board"): the app's button and menu texts say it so.
- "Allow always" (the title of the warning that the button "Always, also for later sessions…" can show): a title
  that names the action; the quoted label in the explanation of a rule's refusal was fixed instead.
- "Read once: Reload reads it anew." (the log window has a button "Reload"), "Check URLs", "Take one now", "Board:
  Board view", "Board: Expert view": right.
- Counting texts flagged for the plural machinery (i18n_catalog.counted), not changed: "compressed, nothing removed:
  {count} log(s) of ended runs and the older part of {split} large shared log(s), {size}" (two counts), "The logs of
  its project: {size}; {count} file(s) not written for {days} days ({old})" (two counts), "Other programs get
  {count} of the {total} item(s) dragged: …" (the noun follows {total}; Finnish already counts by "n": "total").

## Left for others (outside these chunks or outside the app's table: not changed here, so that the branches merge)

- The Help quotes a label changed here: help_content.py line 1671 (English "Sandboxes of (above the panes)") and line
  1822 (German "Sandboxen von (über den Bereichen)"): the label is now "Sandboxes from:" / "Sandboxen von:"; the
  Help's Polish and Finnish lines follow their English line (lang/*_help.py).
- "license" stands in four more app texts (British noun: "licence"): app-12 "android-dev: Android development (…;
  building it accepts Google's Android SDK license)", app-15 "It is built in the store first from {by}'s downloads
  (…); its license is asked next.", app-16 "{what} is built on this machine … Do you accept that license?" (the text
  of the dialog whose title is now "Licence"), app-17 "It is built from {by}'s downloads, … You are asked to accept
  that license before it is built." (tests/test_board_service_images.py lines 374 and 396 quote the last two).
- Two more texts quote the Help section as "Help > Keeping models loaded": its title is "Keeping models loaded on
  the server" (app-14 "Loaded JIT (at its first request), with an idle TTL: …", app-15 "LM Studio may unload
  {models} when another sandbox's model is loaded: Auto-Evict; see Help > Keeping models loaded. …").
- app-05 "{start} leads no team: Agents ▸ Make it a team… first." uses "▸" where every other path in the app uses
  "›" (changed here in "{start} leads a new team now, …").

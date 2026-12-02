# English read of the app's texts, chunks app-16 to app-20 (reader en-d, 2026-11-26)

Every English text of the five chunks read one by one, with its German, Polish and Finnish beside it (the code that
shows it looked up where the text alone did not tell what it is for; every quoted page, tab, button and menu path
checked against the widget's real text). Chunk = `i18n_catalog.chunk_of("app", key)` of the key as it was before
this read.

| Chunk | Read | Changed (English) | German only | Polish/Finnish only |
|---|---|---|---|---|
| app-16 | 394 of 394 | 5 | 0 | 0 |
| app-17 | 443 of 443 | 9 | 1 | 0 |
| app-18 | 428 of 428 | 6 | 2 | 1 (pl) |
| app-19 | 391 of 391 | 6 | 0 | 0 |
| app-20 | 429 of 429 | 4 | 0 | 2 (fi) |
| all | 2085 of 2085 | 30 | 3 | 3 |

Spelling: British with -ize, as en-a found; the two "license" nouns of these chunks became "licence". "directory"
became "folder" in the six texts of these chunks (the glossary: never "directory" words). Menu and page paths use
"›" (five texts had ">"; LM Studio's own "Developer > Server Settings" stays as LM Studio writes it).

## Changes

A changed English text keeps its Polish and Finnish line where it was (re-keyed in place), even where its new key
hashes to another chunk. The same literal was changed in the code (tr(), N_()); the web interface's copies of the
two texts it shares ("Rules folder", "Only while it runs: its questions go with its run folder.": app.js, i18n.js,
lang/pl.js, lang/fi.js) too. "Limits used now" is also the title of the System monitor's (?) (help_texts.py
`monitor.gauges`, English and German).

| Chunk | Key (60) | Before | After | Why | de/pl/fi |
|---|---|---|---|---|---|
| app-16 | {what} is built on this machine from its publisher's downlo… | {what} is built on this machine from its publisher's downloads. {said}\n\nsandbox-ai ships nothing of it: each file is fetched from its publisher, checked against sandbox-ai's signed pins and kept on this machine.\n\nDo you accept that license? | {what} is built on this machine from its publisher's downloads. {said}\n\nsandbox-ai ships nothing of it: each file is fetched from its publisher, checked against sandbox-ai's signed pins and kept on this machine.\n\nDo you accept that licence? | spelling | de/pl/fi re-keyed |
| app-16 | This sandbox-ai has no extra preset directories yet; update… | This sandbox-ai has no extra preset directories yet; update it. | This sandbox-ai has no extra preset folders yet; update it. | term | de/pl/fi re-keyed |
| app-16 | Now of the limits | Now of the limits | Limits used now | unclear | de/pl/fi re-keyed |
| app-16 | Stop every member of these {count} teams on {host} and thei… | Stop every member of these {count} teams on {host} and their boards? What runs in them ends now. | Stop every member of these {count} teams on {host} and their task boards? What runs in them ends now. | term | de/pl/fi re-keyed |
| app-16 | Only while it runs: its questions go with its run directory. | Only while it runs: its questions go with its run directory. | Only while it runs: its questions go with its run folder. | term | de/pl/fi re-keyed |
| app-17 | It is built from {by}'s downloads, published under the {tit… | It is built from {by}'s downloads, published under the {title} ({url}), which forbids passing them on: sandbox-ai ships nothing of them, the build fetches and checks each file on {host}. You are asked to accept that license before it is built. | It is built from {by}'s downloads, published under the {title} ({url}), which forbids passing them on: sandbox-ai ships nothing of them, the build fetches and checks each file on {host}. You are asked to accept that licence before it is built. | spelling | de/pl/fi re-keyed |
| app-17 | Members and board | Members and board | Members and task board | term | de/pl/fi re-keyed |
| app-17 | Terminal tabs show a web view, and Chromium's sandbox for i… | Terminal tabs show a web view, and Chromium's sandbox for it cannot start right now: {why}. Making the view now would end the whole app, so the command opens in a terminal window instead.\n\nWhat you can do: end sandboxes you no longer need, or raise the limit (sysctl user.max_user_namespaces); the next terminal checks again. Or switch on Settings > Window > "Use web views without Chromium's sandbox" (applies at the next start). | Terminal tabs show a web view, and Chromium's sandbox for it cannot start right now: {why}. Making the view now would end the whole app, so the command opens in a terminal window instead.\n\nWhat you can do: end sandboxes you no longer need, or raise the limit (sysctl user.max_user_namespaces); the next terminal checks again. Or switch on Settings › Window › "Use web views without Chromium's sandbox" (applies at the next start). | style | re-keyed; re-translated: de, pl, fi |
| app-17 | This start goes through the VPN profile {name}, which is no… | DE: Dieser Start geht über das VPN-Profil {name}, das es auf {host} nicht gibt. Ein Tor-Profil braucht keine Angaben und wird jetzt angelegt; eine andere Art (WireGuard, OpenVPN, Mullvad, Tailscale) braucht ihre Schlüssel oder ihr Login auf der Seite VPN. | DE: Dieser Start geht über das VPN-Profil {name}, das es auf {host} nicht gibt. Ein Tor-Profil braucht keine Angaben und wird jetzt angelegt; eine andere Art (WireGuard, OpenVPN, Mullvad, Tailscale) braucht ihre Schlüssel oder ihre Anmeldung auf der Seite VPN. | term (de) | de re-translated (English unchanged) |
| app-17 | The task to each agent that takes one: typed into the lead'… | The task to each agent that takes one: typed into the lead's terminal, a companion's one-shot run, a member's task on the team board | The task to each agent that takes one: typed into the lead's terminal, a companion's one-shot run, a member's task on the team's task board | term | de/pl/fi re-keyed |
| app-17 | A member works in a sandbox of its own on the team's worksp… | A member works in a sandbox of its own on the team's workspace and takes its tasks from the team board. | A member works in a sandbox of its own on the team's workspace and takes its tasks from the team's task board. | term | de/pl/fi re-keyed |
| app-17 | Show the refusals of | Show the refusals of | Which refusals to show, by their reason | wrong | re-keyed; re-translated: de, pl, fi |
| app-17 | {profile} would run in {count} members at once ({members}):… | {profile} would run in {count} members at once ({members}): a Tailscale node runs once at a time. Use an ephemeral profile (vpn add … --ephemeral) or one per member. | {profile} would run in {count} members at once ({members}): a Tailscale node can run in only one place at a time. Use an ephemeral profile (vpn add … --ephemeral) or one per member. | unclear | re-keyed; re-translated: de, fi |
| app-17 | Destroying shell commands: rm -rf outside /tmp, force pushe… | Destroying shell commands: rm -rf outside /tmp, force pushes, hard resets, DROP TABLE, terraform destroy | Destructive shell commands: rm -rf outside /tmp, force pushes, hard resets, DROP TABLE, terraform destroy | grammar | de/pl/fi re-keyed |
| app-17 | Open the log's folder on the Files page | Open the log's folder on the Files page | Open the log's folder in the File manager | wrong | re-keyed; re-translated: de, pl, fi |
| app-18 | Rules directory | Rules directory | Rules folder | term | de/pl/fi re-keyed |
| app-18 | Double-click: its own row, whose buttons act on it. | DE: Doppelklick: seine eigene Zeile, deren Knöpfe auf ihn wirken. | DE: Doppelklick: seine eigene Zeile, deren Schaltflächen auf ihn wirken. | term (de) | de re-translated (English unchanged) |
| app-18 | A preset may not carry {options}: it copies a login in or b… | A preset may not carry {options}: it copies a login in or belongs to one start. | A preset may not carry {options}: it copies a login into the sandbox or belongs to one start. | unclear | re-keyed; re-translated: de, pl, fi |
| app-18 | Quit the app the usual way and start it again: the new vers… | Quit the app the usual way and start it again: the new version | Quit the app the usual way and start it again, with the new version | unclear | re-keyed; re-translated: de, pl, fi |
| app-18 | A helper answers its lead's questions (its MCP tool ask): g… | DE: Ein Helfer beantwortet die Fragen seiner Leitung (sein MCP-Tool ask): Geben Sie die Aufgabe der Leitung. | DE: Ein Helfer beantwortet die Fragen seiner Leitung (sein MCP-Werkzeug ask): Geben Sie die Aufgabe der Leitung. | term (de) | de re-translated (English unchanged) |
| app-18 | What {name} has loaded now, as its API reports it, and the … | PL: Co {name} ma teraz załadowane według swojego API i działające piaskownice używające każdego modelu. Model JIT (LM Studio) może zostać zwolniony, gdy ładowany jest model innej piaskownicy: Trzymaj załadowany ładuje go jawnie. | PL: Co {name} ma teraz załadowane według swojego API i działające piaskownice używające każdego modelu. Model JIT (LM Studio) może zostać zwolniony, gdy ładowany jest model innej piaskownicy: Trzymaj wczytany ładuje go jawnie. | wrong (pl) | pl re-translated (English unchanged) |
| app-18 | The sandbox-ai of {host} has no llm loaded yet: update it t… | The sandbox-ai of {host} has no llm loaded yet: update it there (Hosts › Update). | The sandbox-ai of {host} has no llm loaded yet: update it there (Hosts › Update sandbox-ai). | wrong | re-keyed; re-translated: de, pl |
| app-18 | The sandbox-ai on {host} is older than 0.1.95: it does not … | The sandbox-ai on {host} is older than 0.1.95: it does not say which folders and variables this entry takes. Type each folder as TARGET=FOLDER - TARGET the path inside the server's container, FOLDER one of {host} (read-only; FOLDER:rw writable). Update {host} (Hosts › Update) to get the fields instead. | The sandbox-ai on {host} is older than 0.1.95: it does not say which folders and variables this entry takes. Type each folder as TARGET=FOLDER - TARGET the path inside the server's container, FOLDER one of {host} (read-only; FOLDER:rw writable). Update {host} (Hosts › Update sandbox-ai) to get the fields instead. | wrong | re-keyed; re-translated: de, pl |
| app-18 | Restore: not possible here - {why}; the start's checkpoint … | Restore: not possible here - {why}; the start's checkpoint may have it (Sessions > Checkpoints…) | Restore: not possible here - {why}; the start's checkpoint may have it (Sessions › Checkpoints…) | style | re-keyed; re-translated: de, pl, fi |
| app-19 | One sandbox per agent on one workspace; the lead talks to y… | One sandbox per agent on one workspace; the lead talks to you and hands the others tasks on the team's board. | One sandbox per agent on one workspace; the lead talks to you and hands the others tasks on the team's task board. | term | de/pl/fi re-keyed |
| app-19 | From the preset directory {path} | From the preset directory {path} | From the preset folder {path} | term | de/pl/fi re-keyed |
| app-19 | Mute kinds: Settings > Window (they are still listed here). | Mute kinds: Settings > Window (they are still listed here). | Mute kinds: Settings › Window (they are still listed here). | style | re-keyed; re-translated: de, pl, fi |
| app-19 | TLS not opened for | TLS not opened for | Hosts whose TLS is not opened | fragment | re-keyed; re-translated: de, pl, fi |
| app-19 | The login of the session {name} is copied in | The login of the session {name} is copied in | The login of the session {name} is copied into the sandbox | unclear | re-keyed; re-translated: de, pl, fi |
| app-19 | No file of its own: it is read from its log directory. | No file of its own: it is read from its log directory. | No file of its own: it is read from its log folder. | term | de/pl/fi re-keyed |
| app-20 | Cannot list the preset directories: {error} | Cannot list the preset directories: {error} | Cannot list the preset folders: {error} | term | de/pl/fi re-keyed |
| app-20 | Kinds: {kinds}. All of them: Activity > Safeguards | Kinds: {kinds}. All of them: Activity > Safeguards | Kinds: {kinds}. All of them: Activity › Safeguards | style | re-keyed; re-translated: de, pl, fi |
| app-20 | Unticked kinds are never announced, here or on the desktop,… | Unticked kinds are never announced, here or on the desktop, for every start (safeguard_mute in {path}); they are still recorded: Activity > Safeguards, sandbox-ai safeguards. | Unticked kinds are never announced, here or on the desktop, for every start (safeguard_mute in {path}); they are still recorded: Activity › Safeguards, sandbox-ai safeguards. | style | re-keyed; re-translated: de, pl, fi |
| app-20 | Ollama unloads it when it was idle for its keep_alive (Expi… | FI: Ollama poistaa sen muistista, kun se on ollut joutilaana keep_alive-ajan (Expires) tai kun muisti käy vähiin; jokainen pyyntö asettaa ajan uudelleen. | FI: Ollama poistaa sen muistista, kun se on ollut joutilaana keep_alive-ajan (Vanhenee) tai kun muisti käy vähiin; jokainen pyyntö asettaa ajan uudelleen. | wrong (fi) | fi re-translated (English unchanged) |
| app-20 | Several agents, a sandbox each with this board's settings, … | Several agents, a sandbox each with this board's settings, on its project folder: the lead talks to you and hands the others tasks on the team's board (sandbox-ai team). With it the board's Start starts the team; its board is shown here | Several agents, a sandbox each with this board's settings, on its project folder: the lead talks to you and hands the others tasks on the team's task board (sandbox-ai team). With it the board's Start starts the team; its task board is shown here | term | de/pl/fi re-keyed |
| app-20 | The workspace's files go into the archive too (--with-works… | FI: Työkansion tiedostot menevät myös arkistoon (--with-workspace); ilman niitä tuonti käynnistyy siellä sen polun kansiossa tai siinä, mihin se on kuvattu. | FI: Työkansion tiedostot menevät myös arkistoon (--with-workspace); ilman niitä tuonti käynnistyy siellä sen polun kansiossa tai siinä, mihin se on kuvattu | style (fi) | fi re-translated (English unchanged) |
## Read and left as they are (decided, not overlooked)

- Labels that stand before their field or chooser and read with it ("Holds for", "Ready when", "Connect with" (a
  submenu), "A message says" + minimal/normal/full, "For", "Kept in", "Remembered on", "The observer may", "Which
  questions"): clear where they stand; the Help quotes "A message says".
- "Runs" (the MCP part's row "Runs: image/command" and the MCP servers table's column): both mean what the server
  runs, all four languages say it so (Führt aus / Uruchamia / Suorittaa); no list named "Runs" uses this key.
- "the VPN page adds one", "… on the VPN page" (two texts here): VPN is a tab of Credentials, not a page, but 14 texts
  of the app say "the VPN page" (and a button "Open the VPN page"); not changed in two of them alone (below).
- "model server(s)" (several texts): the generic word for an LLM server; the page is quoted as "LLM servers" where a
  text names it.
- “I reviewed this agent-written Containerfile” (the Images page's explanation): the start of the check box's label
  ("… and every file it copies: build it anyway"), recognisable as it is.
- Counting texts flagged for the plural machinery (i18n_catalog.counted), not changed: "{count} canary event(s) in
  {runs} run(s)", "{count} record(s) in {runs} run(s)" (two counts each), "{count} of the {total} item(s) from {source}
  already exist in {target}. …", "{solved} of {runs} runs solved", "{name} has {current} of {limit} processes and
  threads" (the noun follows the second number; Polish and Finnish solved them with "label: number" forms or "n").

## Left for others (outside these chunks: not changed here, so that the branches merge)

- "the VPN page" / "the Identities page": both are tabs of Credentials (credentials_page.py TAB_TITLES). 14 app texts
  say "VPN page" (app-02 "I make it on the VPN page", "VPN profile {names}: make it on the VPN page …", app-15 the
  button "Open the VPN page", app-11 "None yet - the VPN page adds one", app-04 "… made on the VPN page", app-17 two
  here) and app-07 "the Identities page adds one": one decision for all ("Credentials › VPN"?).
- "directory" in other chunks: app-12 "Preset directories" (the Settings label beside the texts changed here), app-15
  "Add {path} to the preset directories of {host}? …", app-01 "Run directories", app-05 "Run directory", app-04 "An
  MCP server has no log directory of its own: see its MCP calls.", app-15 "… the session directory …".
- ">" in menu paths of other chunks: "Debug mode is off (Settings > Window): …", "The log: {path} (Help > Show the
  log)", "Close the panel (View > Panels brings it back)", "Play the video about this page, … (Help > Videos lists
  them all)" and the three "Help > Keeping models loaded …" texts (en-b changed one of them, keeping ">").
- No Help, tour or README line quotes a label changed here (grepped: help_content.py, help_texts.py, tours.py,
  help_pages.py, README*.md, docs/*.md).

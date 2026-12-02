# English read of the app's texts, chunks app-01 to app-05 (reader en-a, 2026-11-26)

Every English text of the five chunks read one by one, with its German, Polish and Finnish beside it (the code that
shows it looked up where the text alone did not tell what it is for). Chunk = `i18n_catalog.chunk_of("app", key)`
of the key as it was before this read.

| Chunk | Read | Changed (English) | German only |
|---|---|---|---|
| app-01 | 377 of 377 | 7 | 1 |
| app-02 | 452 of 452 | 5 | 2 |
| app-03 | 392 of 392 | 7 | 3 |
| app-04 | 406 of 406 | 7 | 1 |
| app-05 | 387 of 387 | 4 | 0 |
| all | 2014 of 2014 | 30 | 7 |

Spelling: the app writes British spelling with -ize (Oxford): colour, behaviour, cancelled, analyse, but optimize,
organization, summarize; "catalog" is the program's term (glossary) and stays. The texts of these chunks keep to it.

## Changes

A changed English text keeps its Polish and Finnish line where it was (re-keyed in place, as the merge rule of
this read asks), even where its new key hashes to another chunk.

| Chunk | Key (60) | Before | After | Why | de/pl/fi |
|---|---|---|---|---|---|
| app-01 | Key to: {hosts} | Key to: {hosts} | Key sent to: {hosts} | fragment | re-keyed; re-translated: de, pl, fi |
| app-01 | Tool call ({match}): {summary}  [{time}, activity {id}] | DE: Tool-Aufruf ({match}): {summary}  [{time}, Aktivität {id}] | DE: Werkzeugaufruf ({match}): {summary}  [{time}, Aktivität {id}] | term (de) | de re-translated (English, pl, fi unchanged) |
| app-01 | --copy {source} copies a login in | --copy {source} copies a login in | --copy {source} copies a login into the sandbox | fragment | re-keyed; re-translated: de, pl, fi |
| app-01 | Watch it | Watch it | Watch it over VNC | unclear | re-keyed; re-translated: de, pl, fi |
| app-01 | Questions of | Questions of | Questions from: | fragment | re-keyed; re-translated: de, pl, fi |
| app-01 | Folders asked for where it is imported: {count} | Folders asked for where it is imported: {count} | Folders the import asks for: {count} | unclear | re-keyed; re-translated: de, pl, fi |
| app-01 | Not connected to {host}: a folder is made once one of its f… | Not connected to {host}: a folder is made once one of its folders is listed. | Not connected to {host}: list one of its folders first, then make the new folder. | unclear | re-keyed; re-translated: de, pl, fi |
| app-01 | Go back to sandbox-ai {version} (the version kept before)? … | Go back to sandbox-ai {version} (the version kept before)? download and auto leave the version you leave out from then on. | Go back to sandbox-ai {version} (the version kept before)? From then on, the update modes download and auto skip the version you leave. | unclear | re-keyed; re-translated: de, pl, fi |
| app-02 | Select a team to see its members and its board. | Select a team to see its members and its board. | Select a team to see its members and its task board. | term | de/pl/fi re-keyed |
| app-02 | VPN profile {names}: make it on the VPN page (it needs its … | DE: VPN-Profil {names}: Legen Sie es auf der Seite VPN an (es braucht seine Schlüssel oder sein Login), dann starten Sie erneut. | DE: VPN-Profil {names}: Legen Sie es auf der Seite VPN an (es braucht seine Schlüssel oder seine Anmeldung), dann starten Sie erneut. | term (de) | de re-translated (English, pl, fi unchanged) |
| app-02 | The same tool call this many times: tool use is paused for … | DE: So oft derselbe Tool-Aufruf: Die Tool-Nutzung wird für diese Antwort pausiert (0: aus) | DE: So oft derselbe Werkzeugaufruf: Die Werkzeugnutzung wird für diese Antwort pausiert (0: aus) | term (de) | de re-translated (English, pl, fi unchanged) |
| app-02 | sandbox-ai's default (no keep_days there), 14 days after it… | sandbox-ai's default (no keep_days there), 14 days after it is first said; switch it off: keep_days 0 in the host's defaults | sandbox-ai's default (no keep_days there): removed only from 14 days after this is first shown; switch it off: keep_days 0 in the host's defaults | unclear | re-keyed; re-translated: de, pl, fi |
| app-02 | Also on a push to (a repository of that host) | Also on a push to (a repository of that host) | Also run on each push to this repository (a path on that host) | fragment | re-keyed; re-translated: de, pl, fi |
| app-02 | of session {name} | of session {name} | the login of session {name} | fragment | re-keyed; re-translated: de, pl, fi |
| app-02 | Its state along: HOME, the agent's conversation, memory, ch… | Its state along: HOME, the agent's conversation, memory, checkpoints | With its state: HOME, the agent's conversation, memory, checkpoints | grammar | re-keyed; re-translated: de, pl, fi |
| app-03 | The sandbox-ai on {host} has no marketplace browser yet (it… | The sandbox-ai on {host} has no marketplace browser yet (it came with 0.1.78): update the host (Hosts › Update). Its kits on the tab Kits work as before. | The sandbox-ai on {host} has no marketplace browser yet (it came with 0.1.78): update the host (Hosts › Update sandbox-ai). Its kits on the tab Kits work as before. | wrong | re-keyed; re-translated: de, pl |
| app-03 | Or a secret with bridges | Or a secret with bridges | Bridges secret (instead of the file) | fragment | re-keyed; re-translated: de, pl, fi |
| app-03 | History of | History of | Answers from: | fragment | re-keyed; re-translated: de, pl, fi |
| app-03 | The same tool failed this many times in a row (guessed argu… | DE: Dasselbe Tool so oft hintereinander gescheitert (geratene Argumente): Ein Hinweis sagt dem Modell, anders vorzugehen (0: aus) | DE: Dasselbe Werkzeug so oft hintereinander gescheitert (geratene Argumente): Ein Hinweis sagt dem Modell, anders vorzugehen (0: aus) | term (de) | de re-translated (English, pl, fi unchanged) |
| app-03 | Unattended runs: tool use paused after this many model requ… | DE: Unbeaufsichtigte Läufe: Tool-Nutzung pausiert nach so vielen Modellanfragen in einer Runde (0: aus) | DE: Unbeaufsichtigte Läufe: Werkzeugnutzung pausiert nach so vielen Modellanfragen in einer Runde (0: aus) | term (de) | de re-translated (English, pl, fi unchanged) |
| app-03 | A browser in its own container beside the agent (Podman), o… | DE: Ein Browser in einem eigenen Container neben dem Agenten (Podman), im Netz des Agenten: Firewall, Proxy, Rückfragen, Kill-Switch, VPN oder Tor. Für Sie (der Knopf Browser zeigt ihn), für den Agenten (er steuert ihn über Chromes DevTools) oder beide | DE: Ein Browser in einem eigenen Container neben dem Agenten (Podman), im Netz des Agenten: Firewall, Proxy, Rückfragen, Kill-Switch, VPN oder Tor. Für Sie (die Schaltfläche Browser zeigt ihn), für den Agenten (er steuert ihn über Chromes DevTools) oder beide | term (de) | de re-translated (English, pl, fi unchanged) |
| app-03 | Team {name}: {count} tasks on its board | Team {name}: {count} tasks on its board | Team {name}: {count} tasks on its task board | term | de/pl/fi re-keyed |
| app-03 | An identity is chosen when a sandbox starts (--identity NAM… | An identity is chosen when a sandbox starts (--identity NAME): its commit name, its Git logins and its publish logins are set up then. Restart the sandbox with it (Sessions › Resume with options…); one of its Git logins for a running sandbox: the Git logins tab's (or the Secrets tab's) Give to a running sandbox…. | An identity is chosen when a sandbox starts (--identity NAME): its commit name, its Git logins and its publish logins are set up then. Restart the sandbox with it (Sessions › Resume with…); one of its Git logins for a running sandbox: the Git logins tab's (or the Secrets tab's) Give to a running sandbox…. | wrong | re-keyed; re-translated: de, pl |
| app-03 | {host} keeps its sandbox-ai for now: the start goes on, and… | {host} keeps its sandbox-ai for now: the start goes on, and the launcher there says what it does not know (Hosts › Update). | {host} keeps its sandbox-ai for now: the start goes on, and the launcher there says what it does not know (Hosts › Update sandbox-ai). | wrong | re-keyed; re-translated: de, pl |
| app-03 | Searched round the end. | Searched round the end. | Searched again from the other end. | unclear | re-keyed; re-translated: de, pl, fi |
| app-04 | An MCP server's sandbox: an agent is added to an agent's st… | An MCP server's sandbox: an agent is added to an agent's start. | An MCP server's sandbox: agents are added only to an agent's start. | unclear | re-keyed; re-translated: de, pl, fi |
| app-04 | Only the extension layers, on the base image there is | Only the extension layers, on the base image there is | Only the extension layers, on the existing base image | grammar | re-keyed; re-translated: pl |
| app-04 | Teams of agents (sandbox-ai team): one sandbox per agent on… | Teams of agents (sandbox-ai team): one sandbox per agent on a shared workspace, started and stopped together; the lead hands the others tasks on the team's board, an MCP server of its own without network. | Teams of agents (sandbox-ai team): one sandbox per agent on a shared workspace, started and stopped together; the lead hands the others tasks on the team's task board, an MCP server of its own without network. | term | de/pl/fi re-keyed |
| app-04 | Every host answered is up to date. | Every host answered is up to date. | Every host that answered is up to date. | grammar | de/pl/fi re-keyed |
| app-04 | Unattended runs: tool use paused after this many minutes in… | DE: Unbeaufsichtigte Läufe: Tool-Nutzung pausiert nach so vielen Minuten in einer Runde (0: aus) | DE: Unbeaufsichtigte Läufe: Werkzeugnutzung pausiert nach so vielen Minuten in einer Runde (0: aus) | term (de) | de re-translated (English, pl, fi unchanged) |
| app-04 | The team's board | The team's board | The team's task board | term | de/pl/fi re-keyed |
| app-04 | Team {name} starts in the terminal on {host}; the Team part… | Team {name} starts in the terminal on {host}; the Team part shows its board. | Team {name} starts in the terminal on {host}; the Team part shows its task board. | term | de/pl/fi re-keyed |
| app-04 | Open the Board with this session's login for the start (Log… | Open the Board with this session's login for the start (Login from: a session; --auth-from-session) | Open the Board with this session's login for the start (Login from: From a session…; --auth-from-session) | wrong | re-keyed; re-translated: de, fi |
| app-05 | Times | Times | Count (the existing key, same German; the entry Times removed in all four) | unclear | pl/fi: Count's |
| app-05 | Answers | Answers | Reachable | unclear | re-keyed; re-translated: de, pl, fi |
| app-05 | from | from | {name} — from {source} | fragment | re-keyed; re-translated: de, pl, fi |
| app-05 | sandbox-ai's default (no keep_days there); from {time} on; … | sandbox-ai's default (no keep_days there); from {time} on; switch it off: keep_days 0 in the host's defaults | sandbox-ai's default (no keep_days there): removed from {time} on; switch it off: keep_days 0 in the host's defaults | unclear | re-keyed; re-translated: de, pl, fi |

## Read and left as they are (decided, not overlooked)

- Settings' label + chooser sentences ("Open sign-in links of the agents in" + the browser, "A device sign-in ...
  opens its page in", "Commands such as builds and logins run" + "in a tab of the app"): each reads as one sentence
  with its values in all four languages (the German and Polish values are in the dative/locative for it); a new
  label would need every value re-translated as well.
- "At most one message per" + the seconds field ("60 s"): reads as one sentence with its field; the Help and the
  web interface quote it.
- "Ready-made…" (the rulesets' button that opens the built-in ones): the Help, README and the agents' skills
  quote it; its tooltip says what it is.
- "Which" (two form labels), "For the start", "Its model", "Look inside" (a menu group), "Set group ID" (the
  set-GID check box): clear where they stand.
- "{count} change(s) in {runs} run(s), {open} open", "{count} kits ({user} of yours) in {path}", "{count} pinned
  server(s), {differ} whose last list differs", "{count} hosts: {updated} updated, {current} up to date, {failed}
  not updated": they count two or more things; Polish and Finnish solved them with "label: number" forms. Flagged
  for the plural machinery (i18n_catalog.counted), not changed.

## Left for others (outside these chunks: not changed here, so that the branches merge)

- The Help quotes two labels changed here: help_content.py "(Questions of: only this machine's or one host's)"
  (English line 955, German line 1025 "Fragen von:") and "without Its state along only its configuration" (English
  567, German 743 "ohne Ihr Zustand mit"); README.md line 238 too ("Its state along"). New: "Questions from:",
  "With its state". The Help's Polish and Finnish lines follow their English line (lang/*_help.py).
- Two more texts quote "Sessions › Resume with options…" (app-09: the publish login; app-15: the VPN): the button
  is "Resume with…".
- `i18n_catalog.worded()` takes a word with a full stop ("Undone.", "Checked.", "Copied.", "Saved.", "Created.",
  "{name} saved.", "{name} removed.", "{count} files.", "{count} sessions.", "{run} resumed.") for a path
  (`NOTHING_TO_SAY`'s `\S*[/.@]\S*`): such texts are never listed, so Polish and Finnish show them in English
  (21 in the whole app table, also "Done.", "Cancelled.", "Refused.", "Revoked.", "Exported.", "Failed."). Not
  changed here: a guard other readers' checks run on.

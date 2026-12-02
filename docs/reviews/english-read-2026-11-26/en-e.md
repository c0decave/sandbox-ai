# English read of the Help, chunks help-01 and help-02 (reader en-e, 2026-11-26)

Every English line of the two chunks read one by one - section titles, summaries, the "How do I…" steps and
every paragraph and bullet of the bodies - with its German, Polish and Finnish beside it. Every quoted label was
looked up in the app's table (i18n.py, labels.py; a few in the code that shows them), commands and options in
`./sandbox-ai … --help`, numbers in the code. Chunk = `i18n_catalog.chunk_of("help", line)` of the line as it was
before this read.

| Chunk | Read | Changed (English) | German only |
|---|---|---|---|
| help-01 | 350 of 350 | 30 | 1 |
| help-02 | 315 of 315 | 10 | 2 |
| all | 665 of 665 | 40 | 3 |

Spelling: British with -ize, as en-a found (colour, behaviour, but optimize, summarize); "licence" for the noun
(option names such as `--accept-android-sdk-license` stay); "catalog" is the program's term. "log directory"
became "log folder" (the glossary: never "directory" words; the Help's German, Polish and Finnish said folder
already).

## Changes

A changed English line keeps its Polish and Finnish entry where it was (re-keyed in place), even where its new
text hashes to another chunk. Before/after give the changed part of the line; the whole line is the key.

| Chunk | Line (60) | Before | After | Why | de/pl/fi |
|---|---|---|---|---|---|
| help-01 | - Drag a part from the parts list onto the board: it lands w… | A part a board has once is greyed out | A part a board can have only once is greyed out | unclear | re-keyed; de re-worded (haben kann); pl/fi already said it |
| help-02 | The Agent part's check box Tell the agent what its sandbox h… | Tell the agent what its sandbox has is on: / Cleared, the start goes without | Tell the agent what its sandbox has is ticked: / Unticked, the start goes without | term (check box: ticked/unticked) | re-keyed; de, fi re-translated; pl already said it |
| help-01 | This page lists every sandbox-ai instance of your account as… | or, in red, without an agent once its agent ended | or, in red, “no agent: its tmux session ended (see log)” once the agent and its shell window ended | wrong (the state's real text) | re-keyed; re-translated: de, pl, fi |
| help-02 | - Agents ▸ (also in a terminal tab's While it runs): Add age… | (its board attached to it: | (its task board attached to it: | term (task board) | re-keyed (de/pl/fi already said it) |
| help-02 | - Allowed and Refused can be changed during the run: Always … | Deny for the run, Ask again. | Deny for this run, Ask again. | wrong (label) | re-keyed; fi re-translated (de, pl already right) |
| help-01 | - Allowed now: everything the sandbox may reach and why - wh… | (and Keep everything…) | (and Keep everything for later starts…) | wrong (label) | re-keyed; pl re-translated (de, fi already right) |
| help-01 | What is recorded: by default the requests to the `--llm` ser… | 2 GiB per log directory | 2 GiB per log folder | term (folder) | re-keyed (de/pl/fi already said folder) |
| help-01 | Privacy: the log holds the conversations themselves - your p… | It stays in the log directory on your machine | It stays in the log folder on your machine | term (folder) | re-keyed |
| help-02 | Statistics sums up a project's log directory: model calls an… | Statistics sums up a project's log directory: | Statistics sums up a project's log folder: | term (folder) | re-keyed |
| help-01 | Pick a project's log directory, then compare two runs, for e… | Pick a project's log directory, then compare | Pick a project's log folder, then compare | term (folder) | re-keyed |
| help-02 | Tokens, requests and tool calls of a project's runs, per run… | DE: Tokens, Anfragen und Tool-Aufrufe der Läufe eines Projekts | DE: Tokens, Anfragen und Werkzeugaufrufe der Läufe eines Projekts | term (de) | de re-translated (English, pl, fi unchanged) |
| help-02 | History draws CPUs and memory of the run or project selected… | and Do what it suggests does it after asking | and Do what it suggests… does it after asking | wrong (label has …) | re-keyed; de re-translated (pl/fi already right) |
| help-01 | - The left chooser also lists the sandboxes of sandbox-ai's … | Sandboxes of (above the panes) | Sandboxes from: (above the panes) | stale quote (Sandboxes from:) | re-keyed; re-translated: de, pl, fi |
| help-01 | - Replace existing files allows overwriting a file of the sa… | of the same name; off, nothing is ever replaced | of the same name; unticked, nothing is ever replaced | term (check box) | re-keyed; re-translated: de, pl, fi |
| help-01 | Board: switch off Apply the model profile, or --no-llm-profi… | Board: switch off Apply the model profile | Board: untick Apply the model profile | term (check box) | re-keyed; re-translated: de, pl |
| help-01 | - Select a team to see its members (each a session NAME-AGEN… | with its state) and its board. | with its state) and its task board. | term (task board) | re-keyed (de/pl/fi already said it) |
| help-01 | - Stop… ends every member and the board; Delete… also remove… | - Stop… ends every member and the board; Delete… also removes the members' HOMEs and the board, for good. | - Stop… ends every member and the task board; Delete… also removes the members' HOMEs and the task board, for good. | term (task board) | re-keyed (de/pl/fi already said it) |
| help-01 | Open Secrets, press Add, type name and value. | Open Secrets, press Add, type name and value. | Open Secrets, type name and value, press Add. | wrong (order of the steps: the value is typed, then Add) | re-keyed; re-translated: de, pl, fi |
| help-01 | The current project's name is shown large at the top, and it… | Start (in both its views, Board and Expert), Connections, Statistics, Files, | The Board page (both its views, Board and Expert), Connections, Statistics, the File manager, | stale quote (the page is Board, Files is the File manager) | re-keyed; re-translated: de, pl, fi |
| help-01 | - sandbox-ai's presets: those of the command line on each ho… | (sandbox-ai: Development, Research & web, | (sandbox-ai: Development, Agents, Research & web, | wrong (the category Agents was missing) | re-keyed; re-translated: de, pl, fi |
| help-01 | The pages: project folder, agent, preset (the gallery) or yo… | The presets offered are the catalogue of the host | The presets offered are the catalog of the host | spelling (catalog is the program's term) | re-keyed |
| help-01 | - Network › What it refused: what it was refused and why, wi… | with Allow for this run, Always, Ask again and Deny. | with Allow for this run, Always, also for later sessions…, Ask again and Deny for this run. | wrong (the buttons' real labels) | re-keyed; re-translated: de, pl, fi |
| help-01 | - A session's name that is taken: before a start under a ses… | Start as a fresh codename, or Cancel | Start as NAME (a fresh codename), or Cancel | wrong (the button is Start as NAME) | re-keyed; re-translated: de, pl, fi |
| help-01 | Logins and keys are visible by default: a file that looks li… | The Files page always lists every file of a folder | The File manager page always lists every file of a folder | stale quote (File manager) | re-keyed; re-translated: de, pl, fi |
| help-02 | A name lookup is asked about only for a name that may exist:… | DE: sofort abgewiesen und unter Blockiert aufgeführt | DE: sofort abgewiesen und unter Gesperrt aufgeführt | term (de: the tab is Gesperrt) | de re-translated (English, pl, fi unchanged) |
| help-01 | - `sandbox-ai presets list` shows the built-in presets and y… | the categories (Development, Research & web, / games & demos, Testing sandbox-ai), `presets show NAME` | the categories (Development, Agents, Research & web, / games & demos, Testing sandbox-ai, Other), `presets show NAME` | wrong (presets categories lists Agents and Other too) | re-keyed; re-translated: de, pl, fi |
| help-01 | - The Kits page is a marketplace browser: every marketplace … | - The Kits page is a marketplace browser: | - The Kits & plugins page's tab Marketplaces is a marketplace browser: | wrong (the page is Kits & plugins, the browser is its tab Marketplaces) | re-keyed; re-translated: de, pl, fi |
| help-01 | - What the agents on this machine (or on a host) have set up… | (the Kits page: its section of the agents there) | (the Kits & plugins page: its tab This machine's agents) | wrong (the tab is This machine's agents) | re-keyed; re-translated: de, pl, fi |
| help-02 | - **The SDK as a toolchain:** `android-sdk` (API 37; `androi… | The preset brings it (the value sdk). Google's license forbids | The preset brings it (the value sdk). Google's licence forbids | spelling (licence) | re-keyed |
| help-01 | Get the SDK once (Google's license is asked) | Get the SDK once (Google's license is asked) | Get the SDK once (Google's licence is asked) | spelling (licence) | re-keyed |
| help-02 | - Built on your machine: `android-sdk` (the Android SDK; `an… | not as an archive - Google's license forbids passing / after you accepted that license: a question | not as an archive - Google's licence forbids passing / after you accepted that licence: a question | spelling (licence; the option keeps license) | re-keyed |
| help-01 | Credentials › VPN profiles › Add…. | Credentials › VPN profiles › Add…. | Credentials › VPN › Add…. | wrong (the tab is VPN) | re-keyed; re-translated: de, pl, fi |
| help-02 | - `--goose-enable FEATURE` turns a part on again with only i… | On the Board it is an option of the agent node. | On the Board it is an option of the Agent part. | term (part, not node) | re-keyed; re-translated: pl, fi (de already Teil) |
| help-01 | - `--openhands-enable FEATURE` turns a part on again with on… | On the Board it is an option of the agent node. | On the Board it is an option of the Agent part. | term (part, not node) | re-keyed; re-translated: pl, fi |
| help-01 | - `--nanobot-enable FEATURE` turns a part on again with only… | On the Board it is an option of the agent node. | On the Board it is an option of the Agent part. | term (part, not node) | re-keyed; re-translated: pl, fi |
| help-01 | - `--opencode2-enable FEATURE` turns a part on again with on… | On the Board it is an option of the agent node. | On the Board it is an option of the Agent part. | term (part, not node) | re-keyed; re-translated: pl, fi |
| help-01 | - `--pi-enable FEATURE` turns a part on again with only its … | On the Board it is an option of the agent node. | On the Board it is an option of the Agent part. | term (part, not node) | re-keyed; re-translated: pl, fi |
| help-01 | - `team show` lists members, their state and the board; `tea… | - `team show` lists members, their state and the board; / `team stop` ends every member and the board, `team delete` | - `team show` lists members, their state and the task board; / `team stop` ends every member and the task board, `team delete` | term (task board) | re-keyed (de/pl/fi already said it) |
| help-01 | The board is an MCP server in a sandbox of its own, without … | The board is an MCP server in a sandbox of its own, without network; / The board does not taint the run that reads it. / Done tasks make room on a full board, | The task board is an MCP server in a sandbox of its own, without network; / The task board does not taint the run that reads it. / Done tasks make room on a full task board, | term (task board); de grammar (es) | re-keyed; de grammar |
| help-02 | - At 85 % it tells you (a desktop notification, and `memory.… | and `memory.jsonl` in the log directory) and the agent | and `memory.jsonl` in the log folder) and the agent | term (folder) | re-keyed |
| help-01 | - Events: questions and alarms (the default), safeguard even… | DE: Ereignisse der Schutzmechanismen, erreichte Grenzen | DE: Ereignisse der Schutzmaßnahmen, erreichte Grenzen | term (de: Schutzmaßnahmen) | de re-translated (English, pl, fi unchanged) |
| help-01 | Every run with the connection proxy writes logs into a log d… | writes logs into a log directory: / `~/.local/state/sandbox-ai/logs/PROJECT-HASH`. The directory is hidden from the agent. | writes logs into a log folder: / `~/.local/state/sandbox-ai/logs/PROJECT-HASH`. The folder is hidden from the agent. | term (folder) | re-keyed |
| help-02 | Each refusal names the process behind it. `--log-debug` adds… | `sandbox-ai logs` summarizes a directory and suggests | `sandbox-ai logs` summarizes a log folder and suggests | term (folder) | re-keyed |

README.md and README_DE.md: "(with *Its state along*)" / "(mit *Ihr Zustand mit*)" → "(the check box *With its
state*)" / "(das Kästchen *Mit ihrem Zustand*)" (the label changed in the app's table).

## Read and left as they are (decided, not overlooked)

- "model server(s)" as a generic noun (the LLM servers page's summary "Model servers of your own", "a model server
  of yours"): it names the kind of program, not the page; the page is quoted as LLM servers everywhere.
- "Agents ▸" (a terminal tab's submenu): the arrow marks a submenu, not a path.
- Partial quotes of long labels ("Apply the model profile", "Claude Code's tools for the local model", "Start its
  agent again inside the sandbox", "Show explanations"): the label's own words up to its explanation in brackets.
- Settings › Window's list ("a tab for each start", "debug mode"): a summary of the tab, not quotes.
- The monitor's two example warnings differ between English (the session's) and German (the run's): both are
  texts the launcher writes.
- "Only refused and errors" (the label is lower case "only refused and errors"): capital at a sentence's start.

## Wrong in the PROGRAM (the Help was right; not fixed here)

- Activity's button "Show in Files" (and "Show in Files" elsewhere) while the page is "File manager".
- File › "Lift every cut" asks first but has no "…", where "Stop…", "Stop all…" do.

## Left for the other Help reader (chunks help-03 and help-04: not changed here)

- help-04: "(Questions of: only this machine's or one host's)" → "Questions from:"; "without Its state along only
  its configuration" → "With its state" (and the German "Fragen von:", "Ihr Zustand mit").
- help-04: "On the Board they are/it is an option of the agent node" (three lines: Hermes, Qwen Code, OpenHands'
  first): "Agent part", as changed here for Goose, nanobot, OpenHands' --openhands-enable, OpenCode 2 and Pi.
- help-03/04: "license" (noun) in four lines (the Android emulator, "Google's license" heading and two more).
- help-03/04: "log directory" in five lines ("Pick the log directory of the project", "Sum up a log directory",
  "The timeline needs a log directory", "the agent's working directory" may stay).
- help-03: "the team's board" (Teams page body), "Post a task… puts a task for one member on the board", "goes
  onto the team board" (Operator): "task board".
- help-03/04: "checked or unchecked on the Team part", "(unchecked on the Hosts page)", "keep_days: checked with 90
  days … unchecked is never": "ticked"/"unticked".
- help-03: the page-launch body's first paragraph says "the navigation has one entry (Start, Ctrl+1 …)": the
  navigation's entry is "Board".

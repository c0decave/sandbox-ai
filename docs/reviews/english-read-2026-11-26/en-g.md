# English read of the Help, chunks help-03 and help-04 (reader en-g, 2026-11-26)

Every English line and paragraph of the two chunks read one by one - section titles, bodies, first views and "How do
I…" steps (`i18n_catalog.entries("help")`) - with its German, Polish and Finnish beside it. Chunk =
`i18n_catalog.chunk_of("help", line)` of the line as it was before this read. Facts checked against the program: commands
and options against `./sandbox-ai … --help`, every quoted page, tab, button, menu and setting against the label the
app shows (i18n.py, labels.py, the code that builds the widget), defaults against the code, what a section should say
today against docs/releases/v0.2.16.md.

| Chunk | Read | Changed (English) | German only | Polish only |
|---|---|---|---|---|
| help-03 | 333 of 333 | 29 | 3 | 0 |
| help-04 | 332 of 332 | 23 | 6 | 1 |
| all | 665 of 665 | 52 | 9 | 1 |

Spelling: British with -ize, as en-a found; the three "license" nouns of these chunks became "licence" (the option
`--accept-android-sdk-license` stays). "directory" became "folder" where the user sees it; "checked/unchecked" for a
box became "ticked/unticked"; menu paths use "›" (13 lines had ">"); the team's "board" is the "task board", Cairn's
"Cairn's board"; a part of the Board is a "part", never a "node"; "model server" became "LLM server" (the glossary's
term, the page's name).

A changed line keeps its Polish and Finnish entry where it was (re-keyed in place), even where its new text hashes to
another chunk. help_pages.py's "Pick the project's log directory." stands twice (two views): both changed.
Before/after show the changed part of the line (a Help paragraph is long); the full lines are in the commit.

## Changes

| Chunk | Section | Line (60) | Before | After | Why | de/pl/fi |
|---|---|---|---|---|---|---|
| help-03 | page-launch.body | The Board page starts one agent in one sandbox. It shows tha… | the navigation has one entry (Start, Ctrl+1; | the navigation has one entry (Board, Ctrl+1; | wrong (the navigation's entry is Board) | re-keyed; re-translated: de, pl, fi |
| help-04 | page-launch.body | - Agent (Claude Code, Codex, OpenCode, OpenCode 2, Hermes Ag… | or a model server registered | or an LLM server registered | term | re-keyed; re-translated: de, pl, fi |
| help-04 | page-board.body | - A Team part makes the board a team (sandbox-ai team): its … | The part shows the team's board as it is; Start as another name or Cancel | The part shows the team's task board as it is; Start as NAME (a free name) or Cancel | term; stale quote | re-keyed; re-translated: de, pl, fi |
| help-03 | page-board.body | - While a start of the board's project runs (on the board's … | A member checked or unchecked on the Team part | A member ticked or unticked on the Team part | term | de/pl/fi re-keyed |
| help-04 | page-board.body | - What the start needs and is not there yet is said on its p… | DE: mit dem Knopf, der es anlegt; eines Basis-Presets | DE: mit der Schaltfläche, die es anlegt; einer Basis-Vorlage | term (de) | de re-translated (English unchanged) |
| help-03 | page-board.body | - The agent part asks whether the agent shows its model's th… | With a model server of yours, | With an LLM server of yours, | term | re-keyed; re-translated: de, pl, fi |
| help-04 | page-sandboxes.body | - Session: Attach (in a window), Attach in the app, Shell, P… | without Its state along only its configuration goes | with With its state unticked, only its configuration goes | stale quote | re-keyed; re-translated: de, pl, fi |
| help-03 | page-sandboxes.body | - Rename… gives a start another name (its run id stays, and … | (unchecked on the Hosts page) | (unticked on the Hosts page) | term | re-keyed; re-translated: de |
| help-04 | page-approvals.body | One table lists the questions of this machine and of every h… | (Questions of: only | (Questions from: only | stale quote | re-keyed; re-translated: de |
| help-04 | page-connections.body | Connections shows the connection proxy's log of a project an… | Pick the log directory of the project | Pick the log folder of the project | term | de/pl/fi re-keyed |
| help-04 | help_pages.VIEWS | Pick the project's log directory. | Pick the project's log directory. | Pick the project's log folder. | term | de/pl/fi re-keyed |
| help-03 | page-activity.body | Everything here may quote the agent, so it is shown as plain… | The timeline needs a log directory, | The timeline needs a log folder, | term | de/pl/fi re-keyed |
| help-04 | page-kits.body | ## Your kits | PL: ## twoje zestawy | PL: ## Własne zestawy | grammar (pl) | pl re-translated (English unchanged) |
| help-03 | llm-traffic-light.body | Every list of a model server's models shows how far sandbox-… | Every list of a model server's models | Every list of an LLM server's models | term | re-keyed; re-translated: de, pl, fi |
| help-03 | llm-traffic-light.body | A model's colour is its best measured agent's; where an agen… | DE: (Board, Seite Start) | DE: (Board, Seite Board) | stale quote (de) | de re-translated (English unchanged) |
| help-04 | page-images.body | - Your images lists the images you added from a registry or … | DE: Registries durchsuchen …; OS-Pakete hinzufügen … | DE: Registrys durchsuchen…; OS-Pakete hinzufügen… | stale quote (de) | de re-translated (English unchanged) |
| help-03 | page-team.body | Teams lists the teams of `sandbox-ai team`: two or more agen… | tasks on the team's board, an MCP server | tasks on the team's task board, an MCP server | term | de/pl/fi re-keyed |
| help-03 | page-team.body | - Talk to the lead attaches to the lead's session in a termi… | puts a task for one member on the board, from you. | puts a task for one member on the task board, from you. | term | re-keyed; re-translated: pl |
| help-04 | page-hosts.body | - Update and Update all run each host's own signed `sandbox-… | - Update and Update all run; in a terminal tab. Check versions | - Update sandbox-ai and Update all run; in a terminal tab. Update mode… sets what the host's sandbox-ai does by itself (`sandbox-ai update mode` there: off, notify, download or auto). Check versions | stale quote; missing fact (Update mode…) | re-keyed; re-translated: de, pl, fi |
| help-03 | page-hosts.body | - Update from here… puts this machine's sandbox-ai on the ch… | as chosen beside Update): | as chosen beside Update sandbox-ai): | stale quote | re-keyed; re-translated: de, pl, fi |
| help-04 | page-hosts.body | The tabs on the right are about the chosen host: Doctor show… | (keep_days: checked with 90 days is sandbox-ai's default, unchecked is never) | (keep_days: ticked with 90 days is sandbox-ai's default, unticked is never) | term | de/pl/fi re-keyed |
| help-03 | app-projects-tabs.body | - The log window at the bottom of every page (folded at firs… | Help > Show the log | Help › Show the log | style (›) | re-keyed; re-translated: de, pl, fi |
| help-03 | app-projects-tabs.body | - Panels: the Board's parts, inspector and findings and the … | View > Panels | View › Panels | style (›) | re-keyed; re-translated: de, pl, fi |
| help-03 | app-presets-gallery.body | Save as preset… (on the Board, its context menu, the File me… | or would copy a login in. | or would copy a login into the sandbox. | unclear | re-keyed; re-translated: de, pl, fi |
| help-04 | app-wizard.body | The wizard sets up a new or existing project in a few pages … | File > New project… | File › New project… | style (›) | re-keyed; re-translated: de, pl, fi |
| help-04 | help_pages.VIEWS | Finish: it asks, then writes and trusts the file. | DE: Fertigstellen fragt, dann | DE: Fertig: Es fragt, dann | stale quote (de) | de re-translated (English unchanged) |
| help-03 | app-settings.body | The app's own themes (as the system, light, dark, hacker, ha… | View > Theme | View › Theme | style (›) | re-keyed; re-translated: de, pl, fi |
| help-04 | app-videos.body | - Help > Videos > Videos about the pages (the entry Videos i… | Help > Videos > Videos about | Help › Videos › Videos about | style (›) | re-keyed; re-translated: de, pl, fi |
| help-03 | app-videos.body | - The button with the film beside the (?) at the top right o… | Help > Videos > Watch | Help › Videos › Watch | style (›) | re-keyed; re-translated: de, pl, fi |
| help-04 | app-browser.body | - It uses the login browser's profile: a sign-in made here i… | Settings > Forget | Settings › Forget | style (›) | re-keyed; re-translated: de, pl, fi |
| help-03 | app-operator.body | - Agents: the lead, its companions (`--with`), helpers and t… | goes onto the team board for a member | goes onto the team's task board for a member | term | de/pl/fi re-keyed |
| help-04 | app-tours.body | - Area tours: a few steps on one page, each outlining the co… | Help > Tours > Area tours | Help › Tours › Area tours | style (›) | re-keyed; re-translated: de, pl, fi |
| help-03 | sandbox.body | - `/work` is the first workspace, the agent's working direct… | the agent's working directory. | the folder the agent works in. | term | re-keyed; re-translated: de, fi |
| help-04 | workspaces-mounts.body | - You decide what a sandbox gets: a workspace or mount that … | DE: oder den Starter von sandbox-ai | DE: oder den Launcher von sandbox-ai | term (de) | de re-translated (English unchanged) |
| help-03 | network.body | The network settings decide where connections may go, not wh… | on the Approvals page (Blocked), or with | on the Approvals page (its tab Refused), or with | wrong (the Blocked list is now the tab Refused) | re-keyed; re-translated: de, pl, fi |
| help-04 | approvals.body | - A request waits up to 60 seconds for the answer (`--ask-ti… | Settings > Polling | Settings › Polling | style (›) | re-keyed; re-translated: de, pl, fi |
| help-04 | rulesets.body | In the app, the ruleset files field (the Approvals and rules… | Ruleset file on the Start page) | Ruleset file in the Expert view) | stale quote (Start page) | re-keyed; re-translated: de, pl, fi |
| help-03 | hidden-text.body | - Kits: importing from your agents (Kits & plugins, From the… | (Kits & plugins, From the agents); "Also the parts with hidden text" | (Kits & plugins › This machine's agents); "Also the parts with hidden text, or not checked whole yet" | stale quote | re-keyed; re-translated: de, pl, fi |
| help-04 | hidden-text.body | - MCP tool definitions are pinned per project: a new or chan… | (Always, also for later sessions); (Activity > MCP tool pins) | (Always, also for later sessions…); (Activity › MCP tool pins) | stale quote; style (›) | re-keyed; re-translated: de, pl, fi |
| help-04 | services.body | - One of sandbox-ai's own may bring what its service starts … | under their license: | under their licence: | spelling | de/pl/fi re-keyed |
| help-04 | android-dev.body | - **Google's license** (developer.android.com/studio/terms) … | **Google's license** | **Google's licence** | spelling | de/pl/fi re-keyed |
| help-03 | android-dev.body | - **The image variant instead:** `sandbox-ai images recipe a… | accept the same license. | accept the same licence. | spelling | de/pl/fi re-keyed |
| help-03 | axross-files.body | - **Network:** none by default - the local disk only. For a … | --network full --allow-tcp; needs `--network full`. | --network egress-all --allow-tcp; needs `--network egress-all`. | stale (old option value) | re-keyed; re-translated: de, pl, fi |
| help-03 | browser.body | `--browser` starts a browser in a container of its own besid… | DE: den Notaus, das VPN | DE: den Kill-Switch, das VPN | term (de) | de re-translated (English unchanged) |
| help-04 | vpn-tor.body | What goes through the VPN: everything the sandbox sends, and… | a model server in your own network | an LLM server in your own network | term | re-keyed; re-translated: de, pl, fi |
| help-03 | vpn-tor.body | A VPN or Tor decides the way out, not what is allowed: hosts… | on the Approvals page, Blocked) | on the Approvals page, tab Refused) | wrong (the Blocked list is now the tab Refused) | re-keyed; re-translated: de, pl, fi |
| help-04 | hermes.body | - `--hermes-enable FEATURE` turns each of those parts on aga… | `kanban` (the board's dispatcher); an option of the agent node. | `kanban` (the dispatcher of its kanban board); an option of the agent part. | unclear; term (part) | re-keyed; re-translated: pl, fi |
| help-04 | qwen.body | - `--qwen-enable FEATURE` turns a part on again with only it… | an option of the agent node. | an option of the agent part. | term (part) | re-keyed; re-translated: pl, fi |
| help-03 | openhands.body | No login of its own. `--with` and `--helper` work in both di… | work in both directions (`--with`: the team image with its layer, `sandbox-ai build team --with openhands`). | work both ways - OpenHands beside another agent, or another agent beside OpenHands (`--with` needs the team image with its layer: `sandbox-ai build team --with openhands`). | unclear | re-keyed; re-translated: de, pl, fi |
| help-04 | letta.body | - `--letta-enable FEATURE` turns a part on again with only i… | an option of the agent node. | an option of the agent part. | term (part) | re-keyed; re-translated: pl, fi |
| help-03 | letta.body | No login sandbox-ai takes in. Rules for its own tools and ki… | work in both directions (`--with`: the team image with its layer, `sandbox-ai build team --with letta`). | work both ways - Letta Code beside another agent, or another agent beside Letta Code (`--with` needs the team image with its layer: `sandbox-ai build team --with letta`). | unclear | re-keyed; re-translated: de, pl, fi |
| help-04 | cairn.body | - The part's fields: the workers and their models (`--cairn-… | and the board's database ( | and the database of Cairn's board ( | term (Cairn's board) | re-keyed; re-translated: pl, fi |
| help-03 | cairn.body | - What Cairn does on its own: once a project is active it ha… | stop the project on the board to stop it. | stop the project on Cairn's board to stop it. | term (Cairn's board) | re-keyed; re-translated: pl, fi |
| help-04 | artex.body | - What it does on its own: its agents act without asking (it… | DE: Freigaben und Notaus der Sandbox | DE: Freigaben und Kill-Switch der Sandbox | term (de) | de re-translated (English unchanged) |
| help-04 | teams.body | - Any agent can be a member: claude, codex, opencode, openco… | waits for the board's tasks; | waits for the task board's tasks; | term | re-keyed; re-translated: pl |
| help-03 | teams.body | - A team of that name there, as a start meets a session of i… | - A team of that name there, as a start meets a session of its name: with the same members (the same lead first) its stopped or paused members continue (`sandbox-ai resume`, with the options they were made with); one that runs is attached to its lead on a terminal, else refused naming what is seen of each member - as one of other members or with a member gone is. | - A team of that name there is handled as a start handles a session of its name: with the same members (the same lead first) its stopped or paused members continue (`sandbox-ai resume`, with the options they were made with), and one that runs is attached to its lead on a terminal; without a terminal, with other members or with a member gone it is refused, naming what is seen of each member. | grammar; unclear | re-keyed; re-translated: de, pl, fi |
| help-03 | bridges.body | Across hosts (HOST:NAME, a host of `sandbox-ai hosts`): each… | DE: was jeder Seite gewährt wurde, und die sandbox-ai 0.1.98 oder neuer auf beiden. | DE: was jeder Seite gewährt wurde (sandbox-ai 0.1.98 oder neuer auf beiden). | grammar (de) | de re-translated (English unchanged) |
| help-03 | phone-notifications.body | Away from the computer, a sandbox's question or a canary's a… | Settings > Notifications | Settings › Notifications | style (›) | re-keyed; re-translated: de, pl, fi |
| help-03 | help_pages.VIEWS | Sum up a log directory | Sum up a log directory | Sum up a log folder | term | de/pl/fi re-keyed |
| help-04 | limits.body | `none` removes a limit. `sandbox-ai limits RUN --memory 16g … | DE: mit Grenzen…, | DE: mit Hardware-Limits…, | stale quote (de) | de re-translated (English unchanged) |
| help-03 | policy.body | The app greys out everything the policy forbids, on the Boar… | System > Administrator policy | System › Administrator policy | style (›) | re-keyed; re-translated: de, pl, fi |
| help-03 | releases-update.body | In the app, System > Check for updates runs `sandbox-ai upda… | System > Check for updates; Help > Update sandbox-ai…; Settings > Updates > Install now… | System › Check for updates; Help › Update sandbox-ai…; Settings › Updates › Install now… | style (›) | re-keyed; re-translated: de, pl, fi |

## Facts found wrong in the program (the Help is right; not fixed here)

- `sandbox-ai mcp set --help` (and `mcp add`): `--allow-private CIDR` says "A network of yours a full or allowlist
  server may reach too" - `full` is the old name of `egress-all` (the same help lists `egress-all` as the name).
- docs/OPENHANDS_REVIEW.md "Not (yet) for OpenHands" still says `--with` is not possible (OpenHands not in the team
  image); the Help, README and `sandbox-ai build team --with openhands` say it is.
- The Settings dialog's "keep_at_stop" choice (settings.py) has no hover text: tests/test_help_hover.py
  `test_terms_explain_themselves_on_hover_with_or_without_question_marks` fails on it (4 cases) - not a Help text.
- ui.py's comments still call the Board page "the Start page" (developer notes, not shown).

## Left as they are

- "Questions" tab: the German tab is "Fragen" (tab|Questions); the filter "Questions from:" is "Rückfragen von:" -
  the German Help now quotes each as the app shows it.
- Quoted labels shortened in a sentence ("Keep the key…" for "Keep the key NAME…", "Apply the model profile",
  "Plugin store") read as the label and were kept.
- The preset title "Cairn: Pentest-Brett mit mehreren Agenten" (German) is the preset's own title (glossary question 8).

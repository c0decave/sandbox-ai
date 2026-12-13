"""Tours of single areas: for each page, a few steps that show how to use it, each pointing at the control it
is about (an attribute of the page: the window outlines it). Start one from Help > Area tours, with F1 on the page,
from the navigation's context menu or from the guided tour's step of that page. No Qt.

The texts are kept here in both languages (say() picks the app's language); tests check that every step has
both, that every control a step points at exists on its page, and that every page has a tour.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import i18n


@dataclass(frozen=True)
class Text:
    en: str
    de: str


@dataclass(frozen=True)
class AreaStep:
    target: str | None   # the page's attribute this step is about (None: the page as a whole)
    title: Text
    text: Text
    try_: Text


def say(text):
    """TEXT in the app's language (an added language's translation, else English: i18n.say)."""
    return i18n.say(text)


def step(target, title, text, try_):
    return AreaStep(target, Text(*title), Text(*text), Text(*try_))


AREA_TOURS = {
    # The Start page has two views of one start (start_link.py): "launch" is its Expert view, "board" its Board
    # view; view_switch is the window's switch between them (an attribute of both pages).
    "launch": (
        step(None, ("Start a sandbox: the Expert view", "Eine Sandbox starten: die Ansicht Experte"),
             ("The Board page starts one agent in one sandbox. It shows the start in two views: Board (parts and "
              "connections; the page opens with it) and Expert, this one - every option a field, and the exact "
              "command as text you can edit. Both are always the same start.",
              "Die Seite Board startet einen Agenten in einer Sandbox. Sie zeigt den Start in zwei Ansichten: Board "
              "(Teile und Verbindungen; damit öffnet sich die Seite) und Experte, diese hier - jede Option ein Feld "
              "und der genaue Befehl als Text, den Sie bearbeiten können. Beide sind immer derselbe Start."),
             ("Open a project folder first (File › Open project folder…).",
              "Öffnen Sie zuerst einen Projektordner (Datei › Projektordner öffnen…).")),
        step("view_switch", ("The switch: Board or Expert", "Der Schalter: Board oder Experte"),
             ("Above the page: Board shows the start as parts, Expert as fields and its command line. Switching "
              "loses nothing - what you set here is on the Board at once, and what you build there is here. F6 "
              "switches too; the page opens in the view you chose last.",
              "Über der Seite: Board zeigt den Start als Teile, Experte als Felder und seine Befehlszeile. Beim "
              "Umschalten geht nichts verloren - was Sie hier einstellen, ist sofort auf dem Board, und was Sie dort "
              "bauen, steht hier. F6 schaltet ebenfalls um; die Seite öffnet sich in der zuletzt gewählten Ansicht."),
             ("Choose Board, look at the parts, and come back with Expert.",
              "Wählen Sie Board, sehen Sie sich die Teile an und kommen Sie mit Experte zurück.")),
        step("agent", ("The agent", "Der Agent"),
             ("The coding agent to run - Claude Code, Codex, OpenCode, Goose …. Each has its own image; the System page "
              "says whether it is built.",
              "Der Coding-Agent, der läuft - Claude Code, Codex, OpenCode, Goose …. Jeder hat sein eigenes Image; die "
              "Seite System sagt, ob es gebaut ist."),
             ("Pick the agent you are logged in to.", "Wählen Sie den Agenten, bei dem Sie angemeldet sind.")),
        step("host_choice", ("Where it starts", "Wo es startet"),
             ("This machine or a host of sandbox-ai hosts (over SSH). The Model choice, the Preset list beside "
              "Gallery… and the form's choosers (VPN profiles, kits, identities, MCP servers, image variants) are "
              "that host's; what its sandbox-ai does not know is greyed out.",
              "Dieser Rechner oder ein Host von sandbox-ai hosts (über SSH). Die Modellwahl, die Liste Vorlage neben "
              "Galerie… und die Auswahllisten des Formulars (VPN-Profile, Kits, Identitäten, MCP-Server, "
              "Image-Varianten) sind die dieses Hosts; was sein sandbox-ai nicht kennt, ist ausgegraut."),
             ("Choose a host and watch the command line begin with hosts run.",
              "Wählen Sie einen Host und sehen Sie, wie die Befehlszeile mit hosts run beginnt.")),
        step("model_choice", ("The model", "Das Modell"),
             ("The agent's own provider, or an LLM server registered on the chosen host (NAME or NAME:MODEL): --llm, "
              "without --model. Ticked, “only this server” lets the agent reach nothing but that server. The models "
              "are listed by their traffic light for the agent chosen: green first, then yellow, red and grey.",
              "Der eigene Anbieter des Agenten oder ein auf dem gewählten Host registrierter LLM-Server (NAME oder "
              "NAME:MODELL): --llm, ohne --model. Angehakt lässt „nur dieser Server“ den Agenten nichts als diesen "
              "Server erreichen. Die Modelle stehen nach ihrer Ampel für den gewählten Agenten: zuerst grün, dann "
              "gelb, rot und grau."),
             ("Choose a server of yours, then the agent's provider again.",
              "Wählen Sie einen Ihrer Server, dann wieder den Anbieter des Agenten.")),
        step("profile", ("Your saved settings", "Ihre gespeicherten Einstellungen"),
             ("A profile here is a set of this form's settings you saved (Save as profile…): agent, options and "
              "agent arguments. Load brings them back. Network profiles such as development are in the form's "
              "Network group.",
              "Ein Profil ist hier ein Satz Einstellungen dieses Formulars, den Sie gespeichert haben (Als Profil "
              "speichern…): Agent, Optionen und Agent-Argumente. Laden holt sie zurück. Netzwerkprofile wie "
              "development stehen in der Gruppe Netzwerk des Formulars."),
             ("Save your settings once with Save as profile…, then Load them for the next start.",
              "Speichern Sie Ihre Einstellungen einmal mit Als Profil speichern… und laden Sie sie beim nächsten "
              "Start mit Laden.")),
        step("form", ("Every other option", "Alle weiteren Optionen"),
             ("The launcher's options in groups: network, proxy and privacy, Git, logins, kits, display, hardware. "
              "Each field says what it does; the ones that widen the sandbox are marked. The mouse wheel scrolls the "
              "page: a drop-down or a number field takes it only once you clicked it.",
              "Die Optionen des Launchers in Gruppen: Netzwerk, Proxy und Datenschutz, Git, Logins, Kits, Anzeige, "
              "Hardware. Jedes Feld sagt, was es tut; die, die die Sandbox erweitern, sind markiert. Das Mausrad "
              "scrollt die Seite: Eine Auswahlliste oder ein Zahlenfeld nimmt es erst, wenn Sie sie angeklickt haben."),
             ("Open the Network group and look at --allow-host.", "Öffnen Sie die Gruppe Netzwerk und sehen Sie sich "
              "--allow-host an.")),
        step("preview", ("The command line", "Die Befehlszeile"),
             ("The whole start as the command line the app will run - and a field you can type into: edit an "
              "option or paste a whole line, and once it can be read the fields above and the Board show it. A "
              "line that cannot be read changes nothing; the reason is below it. Copy command copies it for a "
              "terminal.",
              "Der ganze Start als die Befehlszeile, die die App ausführt - und ein Feld, in das Sie tippen können: "
              "Bearbeiten Sie eine Option oder fügen Sie eine ganze Zeile ein; sobald sie lesbar ist, zeigen die "
              "Felder darüber und das Board sie. Eine Zeile, die sich nicht lesen lässt, ändert nichts; der Grund "
              "steht darunter. Befehl kopieren kopiert sie für ein Terminal."),
             ("Type --offline into the line and watch the Network group's Offline follow.",
              "Tippen Sie --offline in die Zeile und sehen Sie, wie Offline in der Gruppe Netzwerk folgt.")),
        step("line_note", ("What is wrong", "Was nicht stimmt"),
             ("Below the command line: why a line as typed is not taken, what the board finds wrong with the start, "
              "or the launcher's verdict of its last check. Show on the Board leads to the view that lists every "
              "finding.",
              "Unter der Befehlszeile: warum eine getippte Zeile nicht übernommen wird, was das Board am Start "
              "falsch findet, oder das Urteil des Launchers aus seiner letzten Prüfung. Auf dem Board zeigen führt "
              "zur Ansicht, die jeden Befund auflistet."),
             ("Type --memory lots into the line and read what the launcher says; then Undo.",
              "Tippen Sie --memory lots in die Zeile und lesen Sie, was der Launcher sagt; dann Rückgängig.")),
        step("undo_redo", ("Undo and Redo", "Rückgängig und Wiederholen"),
             ("One history for both views: a change made on the Board is undone here, and the other way round. A "
              "value typed letter by letter is one step.",
              "Ein Verlauf für beide Ansichten: Eine Änderung auf dem Board wird hier rückgängig gemacht und "
              "umgekehrt. Ein Buchstabe für Buchstabe getippter Wert ist ein Schritt."),
             ("Change a field, press Undo, then Redo.",
              "Ändern Sie ein Feld, drücken Sie Rückgängig, dann Wiederholen.")),
        step("dry_button", ("Check before starting", "Vor dem Start prüfen"),
             ("A dry run: the launcher checks everything (options, policy, images, network) and shows its plan, "
              "without starting anything. It is the same check as the Board's, of the same start.",
              "Ein Probelauf: Der Launcher prüft alles (Optionen, Richtlinie, Images, Netzwerk) und zeigt seinen "
              "Plan, ohne etwas zu starten. Es ist dieselbe Prüfung wie die des Boards, desselben Starts."),
             ("Press it once before your first start.", "Drücken Sie ihn einmal vor Ihrem ersten Start.")),
        step("start_controls", ("Start", "Starten"),
             ("Start runs the command line above, in a terminal tab of the app or a terminal window, as a session if "
              "you like - the same start whichever view you press it in.",
              "Start führt die Befehlszeile oben aus, in einem Terminal-Tab der App oder einem Terminalfenster, auf "
              "Wunsch als Sitzung - derselbe Start, in welcher Ansicht Sie ihn auch drücken."),
             ("Press Start once Dry run shows a plan.",
              "Drücken Sie Start, sobald der Probelauf einen Plan zeigt.")),
    ),
    "board": (
        step(None, ("The Board page: the Board", "Die Seite Board: das Board"),
             ("The Board page opens as its Board: one start as parts you connect - the agent, its folders, the "
              "network, MCP servers, rules. It starts the sandbox and writes the project's .sandbox-ai.json. The "
              "Expert view shows the same start as fields and a command line.",
              "Die Seite Board öffnet sich als ihr Board: ein Start als Teile, die Sie verbinden - der Agent, seine "
              "Ordner, das Netzwerk, MCP-Server, Regeln. Es startet die Sandbox und schreibt die .sandbox-ai.json des "
              "Projekts. Die Ansicht Experte zeigt denselben Start als Felder und eine Befehlszeile."),
             ("Open a project, or start from a preset of the gallery.", "Öffnen Sie ein Projekt oder beginnen Sie mit "
              "einer Vorlage aus der Galerie.")),
        step("view_switch", ("The switch: Board or Expert", "Der Schalter: Board oder Experte"),
             ("Above the page: Expert shows this very start as text - every option a field, and its command line "
              "to edit or paste. Both views are always in step, Undo covers both, and F6 switches.",
              "Über der Seite: Experte zeigt genau diesen Start als Text - jede Option ein Feld und seine "
              "Befehlszeile zum Bearbeiten oder Einfügen. Beide Ansichten sind immer im Gleichschritt, Rückgängig "
              "gilt für beide, und F6 schaltet um."),
             ("Choose Expert, read the command line, and come back with Board.",
              "Wählen Sie Experte, lesen Sie die Befehlszeile und kommen Sie mit Board zurück.")),
        step("palette", ("Parts", "Teile"),
             ("Everything you can add, in categories; Other options takes any option no part shows, one per line. "
              "Double-click a part: the guide asks the few things it needs and explains each.",
              "Alles, was Sie hinzufügen können, in Kategorien; Weitere Optionen nimmt jede Option, die kein Teil "
              "zeigt, eine pro Zeile. Doppelklicken Sie ein Teil: Der Guide fragt das Wenige, das es braucht, und "
              "erklärt jedes."),
             ("Add an Extra folder, read-only.", "Fügen Sie einen Zusatzordner hinzu, nur lesbar.")),
        step("palette", ("Build toolchains", "Bau-Toolchains"),
             ("A toolchain brings a compiler or SDK of the signed catalog - Go, Rust, a JDK, Node …: read-only at "
              "/opt/toolchains/NAME, its commands on the agent's PATH; nothing is installed in the image or on your "
              "host. The start opens the package registries it needs (crates.io for Rust) - the part Toolchains "
              "lists them; Keep the package registries closed leaves them shut.",
              "Eine Toolchain bringt einen Compiler oder ein SDK aus dem signierten Katalog - Go, Rust, ein JDK, "
              "Node …: nur lesbar unter /opt/toolchains/NAME, ihre Befehle im PATH des Agenten; nichts wird im Image "
              "oder auf Ihrem Host installiert. Der Start öffnet die Paket-Registrys, die sie braucht (crates.io für "
              "Rust) - das Teil Toolchains listet sie; der Haken Paket-Registrys geschlossen halten lässt sie zu."),
             ("Add Toolchains and choose go from the list.",
              "Fügen Sie Toolchains hinzu und wählen Sie go aus der Liste.")),
        step("view", ("Parts and connections", "Teile und Verbindungen"),
             ("Drag from a part's right port onto the agent to connect them: a folder, a server or a device counts "
              "only while it is connected. Every change is one step of Undo.",
              "Ziehen Sie vom rechten Anschluss eines Teils auf den Agenten, um sie zu verbinden: Ein Ordner, ein "
              "Server oder ein Gerät zählt nur, solange er verbunden ist. Jede Änderung ist ein Schritt von "
              "Rückgängig."),
             ("Connect the folder you added to the agent.", "Verbinden Sie den hinzugefügten Ordner mit dem Agenten.")),
        step("side", ("A part's settings", "Die Einstellungen eines Teils"),
             ("Select a part: its settings are here. The agent's part lists the models of a server by their traffic "
              "light for that agent - green first, then yellow, red and grey.",
              "Wählen Sie ein Teil: Hier stehen seine Einstellungen. Das Teil des Agenten listet die Modelle eines "
              "Servers nach ihrer Ampel für diesen Agenten - zuerst grün, dann gelb, rot und grau."),
             ("Select the agent and look at its models.",
              "Wählen Sie den Agenten und sehen Sie sich seine Modelle an.")),
        step("findings", ("What is wrong", "Was nicht stimmt"),
             ("The board checks itself after every change: a missing value, a part that is not connected, an "
              "option the policy refuses. Click a finding to see the part.",
              "Das Board prüft sich nach jeder Änderung: ein fehlender Wert, ein nicht verbundenes Teil, eine "
              "Option, die die Richtlinie ablehnt. Klicken Sie einen Befund an, um das Teil zu sehen."),
             ("Make the list empty before you apply.", "Leeren Sie die Liste, bevor Sie übernehmen.")),
        step("new_project_button", ("A new project", "Ein neues Projekt"),
             ("New project… sets a project up step by step: its folder, the agent, a preset or your own setup, the "
              "network, Git, MCP servers, devices and limits. It ends on this board, which you can still change.",
              "Neues Projekt… richtet ein Projekt Schritt für Schritt ein: seinen Ordner, den Agenten, eine Vorlage "
              "oder eine eigene Einrichtung, das Netzwerk, Git, MCP-Server, Geräte und Limits. Es endet auf diesem "
              "Board, das Sie danach noch ändern können."),
             ("Press New project… and choose an empty folder.",
              "Drücken Sie Neues Projekt… und wählen Sie einen leeren Ordner.")),
        step("gallery_button", ("Start from a preset", "Mit einer Vorlage beginnen"),
             ("New from preset… opens the gallery: tested setups as cards, sandbox-ai's own and yours, each with its "
              "board and what it leaves to fill in. Create builds the board from one.",
              "Neu aus Vorlage… öffnet die Galerie: erprobte Setups als Karten, die von sandbox-ai und Ihre eigenen, "
              "jede mit ihrem Board und dem, was noch auszufüllen ist. Anlegen baut das Board daraus."),
             ("Open the gallery and search for offline.", "Öffnen Sie die Galerie und suchen Sie nach offline.")),
        step("save_preset_button", ("Save it as a preset", "Als Vorlage speichern"),
             ("Save as preset… keeps this board under a title of yours, without workspaces and secrets, under My "
              "presets of the gallery. Save (Ctrl+S) keeps it where it came from.",
              "Als Vorlage speichern… bewahrt dieses Board unter einem Titel Ihrer Wahl auf, ohne Arbeitsordner und "
              "Geheimnisse, unter Meine Vorlagen der Galerie. Speichern (Strg+S) legt es dort ab, woher es kam."),
             ("Save the board as a preset and find it in New from preset….",
              "Speichern Sie das Board als Vorlage und finden Sie es unter Neu aus Vorlage….")),
        step("dry_button", ("Ask the launcher", "Den Launcher fragen"),
             ("A dry run of what the board says, by the launcher itself: its verdict is the one a start would give.",
              "Ein Probelauf dessen, was das Board sagt, durch den Launcher selbst: Sein Urteil ist das eines Starts."),
             ("Run it after each larger change.", "Starten Sie ihn nach jeder größeren Änderung.")),
        step("apply_button", ("Apply", "Übernehmen"),
             ("Shows the .sandbox-ai.json it will write, then writes and trusts it: the next start of the project "
              "uses it.",
              "Zeigt die .sandbox-ai.json, die es schreiben wird, schreibt und vertraut ihr dann: Der nächste Start "
              "des Projekts nutzt sie."),
             ("Apply, then press Start below the board.",
              "Übernehmen Sie und drücken Sie dann Start unter dem Board.")),
        step("start_controls", ("Start", "Starten"),
             ("Start runs exactly this board, in a terminal tab of the app or a terminal window, as a session if you "
              "like. Copy command (beside CLI command) puts its command line on the clipboard.",
              "Start führt genau dieses Board aus, in einem Terminal-Tab der App oder einem Terminalfenster, auf "
              "Wunsch als Sitzung. Befehl kopieren (neben CLI-Befehl) legt seine Befehlszeile in die Zwischenablage."),
             ("Press Start once the findings are empty.", "Drücken Sie Start, sobald die Befunde leer sind.")),
    ),
    "sandboxes": (
        step("table", ("What runs and what is kept", "Was läuft und was bleibt"),
             ("A tree: each host, under it its one-off runs, sessions that keep running when you close the app and "
              "MCP servers, with their state and project, and under each start the MCP servers, helpers and pod it "
              "has. A host that did not answer has its rows greyed (last seen N s ago); a start with an open "
              "question is marked asking.",
              "Ein Baum: jeder Host, darunter seine einmaligen Läufe, Sitzungen, die weiterlaufen, wenn Sie die App "
              "schließen, und MCP-Server mit Zustand und Projekt, und unter jedem Start seine MCP-Server, Helfer und "
              "sein Pod. Die Zeilen eines Hosts, der nicht antwortete, sind ausgegraut (zuletzt gesehen vor N s); "
              "ein Start mit offener Frage ist als fragt markiert."),
             ("Select a row to see its options and history.", "Wählen Sie eine Zeile, um Optionen und Verlauf zu "
              "sehen.")),
        step("only_project", ("Only the current project", "Nur das aktuelle Projekt"),
             ("Limits the list to the sandboxes of the project that is open.",
              "Beschränkt die Liste auf die Sandboxen des geöffneten Projekts."),
             ("Switch it off to see everything on this computer.", "Schalten Sie es aus, um alles auf diesem Rechner "
              "zu sehen.")),
        step("show_ended", ("What ended", "Was beendet ist"),
             ("Ended also lists the starts that ended. History… shows what happened to one, Clean up… removes what "
              "is left over after showing it first.",
              "Beendete listet auch die beendeten Starts. Verlauf… zeigt, was mit einem geschah, Aufräumen… entfernt "
              "Übriggebliebenes, nachdem es dies zuerst gezeigt hat."),
             ("Switch it on and look at the history of an old start.", "Schalten Sie es ein und sehen Sie sich den "
              "Verlauf eines alten Starts an.")),
        step("host_filter", ("Whose starts", "Wessen Starts"),
             ("Once there are hosts, Host lists all starts, this machine's or one host's. Each host is read on its "
              "own; one that does not answer keeps its rows greyed.",
              "Sobald es Hosts gibt, listet Host alle Starts, die dieses Rechners oder die eines Hosts. Jeder Host "
              "wird für sich gelesen; einer, der nicht antwortet, behält seine Zeilen ausgegraut."),
             ("Choose one host to see only what runs there.", "Wählen Sie einen Host, um nur zu sehen, was dort "
              "läuft.")),
        step("rename_button", ("Rename, history, clean up", "Umbenennen, Verlauf, Aufräumen"),
             ("Rename… gives the selected start another name; its run id, its row and its tab stay. History… shows "
              "what happened to it; Clean up… removes what is left over after showing it, and only that.",
              "Umbenennen… gibt dem gewählten Start einen anderen Namen; Lauf-ID, Zeile und Tab bleiben. Verlauf… "
              "zeigt, was mit ihm geschah; Aufräumen… entfernt Übriggebliebenes, nachdem es dies gezeigt hat, und "
              "nur das."),
             ("Look at the history of a start.", "Sehen Sie sich den Verlauf eines Starts an.")),
        step("session_label", ("Session", "Sitzung"),
             ("The icons above the list act on the selected start; pointing at one shows its name and what it does "
              "(Settings › Show button texts puts the texts beside them). This row is the session's own: attach in a "
              "window or in the app, a shell, pause, resume, delete, resume with more, copy or move to a host, "
              "export, checkpoints, its memory and session files. The right-click menu of a row has them too.",
              "Die Symbole über der Liste wirken auf den gewählten Start; Zeigen auf eines zeigt seinen Namen und "
              "was es tut (Einstellungen › Beschriftungen der Schaltflächen neben den Symbolen zeigen stellt die Texte "
              "daneben). Diese Reihe gehört der Sitzung: im Fenster oder in der App verbinden, eine Shell, "
              "pausieren, fortsetzen, löschen, mit mehr fortsetzen, auf einen Host kopieren oder verschieben, "
              "exportieren, Sicherungspunkte, ihr Gedächtnis und ihre Sitzungsdateien. Das Kontextmenü einer Zeile hat "
              "sie auch."),
             ("Point at the icons to read their names.", "Zeigen Sie auf die Symbole, um ihre Namen zu lesen.")),
        step("run_label", ("While it runs", "Während sie läuft"),
             ("For a running start: allow or revoke destinations, devices and limits until it ends; Add workspace… "
              "mounts a folder or a single file of its host (with a name of its own); Add MCP server… gives it a "
              "server or a helper agent now, without a restart, and keeps it for its later starts, offering the "
              "agent's restart where it needs one; Remove MCP server… takes one away; Add toolchain… mounts a build "
              "toolchain.",
              "Für einen laufenden Start: Ziele, Geräte und Grenzen erlauben oder zurücknehmen, bis er endet; "
              "Arbeitsordner hinzufügen… bindet einen Ordner oder eine einzelne Datei seines Hosts ein (mit eigenem "
              "Namen); MCP-Server hinzufügen… gibt ihm sofort und ohne Neustart einen Server oder einen "
              "Helfer-Agenten, behält ihn für die späteren Starts und bietet den Neustart des Agenten an, wo er "
              "einen braucht; MCP-Server entfernen… nimmt einen weg; Toolchain hinzufügen… hängt eine Bau-Toolchain "
              "ein."),
             ("Select a running session and add a read-only folder.",
              "Wählen Sie eine laufende Sitzung und fügen Sie einen nur lesbaren Ordner hinzu.")),
        step("toolchain_button", ("Add a toolchain", "Eine Toolchain hinzufügen"),
             ("Add toolchain… mounts a build toolchain of its host's store - Go, Rust, a JDK, Node … - read-only into "
              "the selected running sandbox, its commands on the agent's PATH, without a restart; Remove toolchain… "
              "takes one out again. A toolchain of the signed catalog that the store lacks is fetched first.",
              "Toolchain hinzufügen… hängt eine Bau-Toolchain aus dem Speicher seines Hosts - Go, Rust, ein JDK, "
              "Node … - nur lesbar in die gewählte laufende Sandbox ein, ihre Befehle im PATH des Agenten, ohne "
              "Neustart; Toolchain entfernen… nimmt eine wieder heraus. Eine Toolchain des signierten Katalogs, die "
              "dem Speicher fehlt, wird zuerst geholt."),
             ("Give a running session the Go toolchain.", "Geben Sie einer laufenden Sitzung die Go-Toolchain.")),
        step("resume_with_button", ("Resume with", "Fortsetzen mit"),
             ("Starts a kept start again with workspaces, mounts or MCP servers added (kept for its later starts), "
              "or restarts a running one now; the agent continues its conversation.",
              "Startet einen aufbewahrten Start erneut mit hinzugefügten Arbeitsordnern, Mounts oder MCP-Servern (für "
              "seine späteren Starts behalten) oder startet einen laufenden sofort neu; der Agent setzt sein "
              "Gespräch fort."),
             ("Resume a stopped session with one more workspace.",
              "Setzen Sie eine gestoppte Sitzung mit einem weiteren Arbeitsordner fort.")),
        step("stop_button", ("Stop", "Stoppen"),
             ("Ends the selected sandbox; its launcher cleans up. A session can also be paused and resumed.",
              "Stoppt die gewählte Sandbox; ihr Launcher räumt auf. Eine Sitzung lässt sich auch pausieren und "
              "fortsetzen."),
             ("Stop a run you no longer need.", "Stoppen Sie einen Lauf, den Sie nicht mehr brauchen.")),
        step("cut_button", ("Cut its network", "Das Netz kappen"),
             ("Kill switch cuts the network of the selected sandboxes at once, without a question: the internet, the "
              "local network, all but the model API, or everything - their MCP servers and helpers too. Lift the cut "
              "gives back exactly what they had; the emergency stop (Ctrl+Shift+X) cuts every sandbox on every host.",
              "Kill-Switch kappt das Netz der gewählten Sandboxen sofort, ohne Rückfrage: das Internet, das lokale "
              "Netz, alles außer der Modell-API oder alles - auch ihrer MCP-Server und Helfer. Kappung aufheben gibt "
              "genau das zurück, was sie hatten; der Notaus (Strg+Umschalt+X) kappt jede Sandbox auf jedem Host."),
             ("Open its menu and read the cuts it offers.", "Öffnen Sie sein Menü und lesen Sie die angebotenen "
              "Kappungen.")),
        step("schedules_box", ("Schedules", "Zeitpläne"),
             ("The tab Schedules lists the scheduled runs of this machine or a host: an agent started on a "
              "timetable or a trigger, with a report of each run. Add…, Run now, Pause, History… and the timer that "
              "starts them are there.",
              "Der Tab Zeitpläne listet die geplanten Läufe dieses Rechners oder eines Hosts: ein Agent, nach "
              "Zeitplan oder Auslöser gestartet, mit einem Bericht jedes Laufs. Hinzufügen…, Jetzt ausführen, "
              "Pausieren, Verlauf… und der Timer, der sie startet, sind dort."),
             ("Add a nightly review of your project.", "Fügen Sie eine nächtliche Durchsicht Ihres Projekts hinzu.")),
    ),
    "approvals": (
        step("open", ("Open questions", "Offene Fragen"),
             ("A sandbox waits here when its agent wants something not allowed yet: a destination, a push with "
              "warnings, an MCP tool, a page to open. Unanswered within a minute, the request fails, but the question "
              "stays open: allowed later, its next try goes through; a page to open waits for its answer.",
              "Eine Sandbox wartet hier, wenn ihr Agent etwas noch nicht Erlaubtes will: ein Ziel, einen Push mit "
              "Warnungen, ein MCP-Werkzeug, eine zu öffnende Seite. Ohne Antwort innerhalb einer Minute scheitert die "
              "Anfrage, aber die Frage bleibt offen: später erlaubt, geht ihr nächster Versuch durch; eine zu "
              "öffnende Seite wartet auf ihre Antwort."),
             ("Keep this page open while an agent works, or let the tray tell you.",
              "Lassen Sie die Seite offen, während ein Agent arbeitet, oder lassen Sie sich vom Infobereich benachrichtigen.")),
        step("host_filter", ("Whose questions", "Wessen Fragen"),
             ("The questions of this machine and of every host are listed together; here you narrow them to this "
              "machine or one host.",
              "Die Fragen dieses Rechners und jedes Hosts stehen zusammen; hier beschränken Sie sie auf diesen "
              "Rechner oder einen Host."),
             ("Choose This machine.", "Wählen Sie Dieser Rechner.")),
        step("allow_run_button", ("For how long", "Für wie lange"),
             ("One button per scope: Allow once (Ctrl+Enter), Allow for this run - every same request until this "
              "sandbox stops (Ctrl+Shift+Enter) - and Allow always - remembered for the project (Ctrl+Shift+A). "
              "The security mode decides what is offered; a button that is off says why.",
              "Eine Schaltfläche je Geltung: Einmal erlauben (Strg+Eingabe), Für diesen Lauf erlauben - jede gleiche "
              "Anfrage, bis diese Sandbox stoppt (Strg+Umschalt+Eingabe) - und Immer erlauben - für das Projekt gemerkt "
              "(Strg+Umschalt+A). Der Sicherheitsmodus bestimmt, was angeboten wird; eine abgeschaltete Schaltfläche "
              "sagt, warum."),
             ("Allow once while you are unsure.", "Erlauben Sie einmal, solange Sie unsicher sind.")),
        step("allow_button", ("Allow, deny, block", "Erlauben, ablehnen, sperren"),
             ("Allow once lets it through this time; for another host's page it reads Open here and allow and opens "
              "the page in your browser here. Deny for this run (Ctrl+Shift+D) refuses it until the run ends, Deny "
              "once only this time, Block always (Ctrl+Shift+K) at every later start too - each at once, Undo takes it "
              "back for a few seconds.",
              "Einmal erlauben lässt es dieses Mal durch; für eine Seite eines anderen Hosts heißt es Hier öffnen und "
              "erlauben und öffnet die Seite hier in Ihrem Browser. Für diesen Lauf ablehnen (Strg+Umschalt+D) weist "
              "es bis zum Ende des Laufs ab, Einmal ablehnen nur dieses Mal, Immer sperren (Strg+Umschalt+K) auch "
              "bei jedem späteren Start - jedes sofort, Rückgängig nimmt es einige Sekunden lang zurück."),
             ("Answer the next question here.", "Beantworten Sie die nächste Frage hier.")),
        step("page_tabs", ("Questions and Inspection", "Fragen und Inspektion"),
             ("The page has two tabs. Questions - what is asked now; its title counts the open ones, and a new "
              "question never switches the tab. Inspection - one sandbox at a time: the active tab's or one you "
              "choose.",
              "Die Seite hat zwei Tabs. Fragen - was jetzt gefragt wird; ihr Titel zählt die offenen, und eine neue "
              "Frage wechselt den Tab nie. Inspektion - eine Sandbox nach der anderen: die des aktiven Tabs oder eine, "
              "die Sie wählen."),
             ("Open Inspection.", "Öffnen Sie Inspektion.")),
        step("allowed", ("What it may reach", "Was sie erreichen darf"),
             ("Inspection › Allowed now: everything the sandbox may reach, each with why and how long it holds - what "
              "its start opened and what was added during the run. Revoke… takes back what the run added.",
              "Inspektion › Jetzt erlaubt: alles, was die Sandbox erreichen darf, jeweils mit Grund und Dauer - was "
              "ihr Start öffnete und was während des Laufs dazukam. Zurücknehmen… nimmt zurück, was der Lauf bekam."),
             ("Choose a sandbox that runs.", "Wählen Sie eine laufende Sandbox.")),
        step("always", ("What you allowed always", "Was Sie immer erlaubt haben"),
             ("Inspection › Remembered: your standing answers, of this machine or of a host you choose below. "
              "Forget… one and it is asked again; Ask again does the same for what a run decided.",
              "Inspektion › Gemerkt: Ihre dauerhaften Antworten, die dieses Rechners oder eines Hosts, den Sie "
              "darunter wählen. Nach Vergessen… wird wieder gefragt; Wieder fragen tut dasselbe für das, was ein "
              "Lauf entschied."),
             ("Look through them now and then.", "Sehen Sie sie ab und zu durch.")),
    ),
    "terminals": (
        step("tabs", ("Terminals in the app", "Terminals in der App"),
             ("The sandboxes started in the app, builds and logins, each in a tab. The agent runs in tmux window 0, a "
              "shell in window 1. Right-click a tab for its session: Rename…, Restart, its files, a shell, Add "
              "folder… and While it runs - allow, devices, MCP servers, toolchains.",
              "Die in der App gestarteten Sandboxen, Builds und Anmeldungen, jede in einem Tab. Der Agent läuft in "
              "tmux-Fenster 0, eine Shell in Fenster 1. Ein Rechtsklick auf einen Tab für seine Sitzung: "
              "Umbenennen…, Neu starten, ihre Dateien, eine Shell, Ordner hinzufügen… und Während sie läuft - "
              "erlauben, Geräte, MCP-Server, Toolchains."),
             ("Ctrl-b d detaches from a session: it keeps running.", "Strg-b d trennt sich von einer Sitzung: Sie "
              "läuft weiter.")),
        step("starts", ("Sessions", "Sitzungen"),
             ("Below the terminals, folded until you open it: what runs on this machine (or a host), however it was "
              "started: the command line, the app, the web interface. A start in tmux opens with one click; the "
              "others say why there is nothing to attach.",
              "Unter den Terminals, zugeklappt, bis Sie es öffnen: was auf diesem Rechner (oder einem Host) läuft, "
              "gleich wie es gestartet wurde: Befehlszeile, App, Weboberfläche. Ein Start in tmux öffnet sich mit "
              "einem Klick; die anderen sagen, warum es nichts zum Verbinden gibt."),
             ("Open the terminal of a start you began in a terminal.",
              "Öffnen Sie das Terminal eines Starts, den Sie in einem Terminal begonnen haben.")),
        step("fetch", ("No terminal tabs?", "Keine Terminal-Tabs?"),
             ("The tabs need xterm.js, fetched once and checked against its pinned digest; without it commands open "
              "in a terminal window.",
              "Die Tabs brauchen xterm.js, einmal geladen und gegen seinen festgelegten Digest geprüft; ohne es "
              "öffnen Befehle in einem Terminalfenster."),
             ("Fetch it if the page offers it.", "Laden Sie es, wenn die Seite es anbietet.")),
    ),
    "connections": (
        step("directory", ("Which logs", "Welche Protokolle"),
             ("Every connection the proxy saw, from the log folder of a project or of all runs.",
              "Jede Verbindung, die der Proxy sah, aus dem Protokollordner eines Projekts oder aller Läufe."),
             ("Pick the project you work on.", "Wählen Sie das Projekt, an dem Sie arbeiten.")),
        step("filter", ("Find a host", "Einen Host finden"),
             ("Filter by host, path or method; “only refused and errors” shows only what was not let through or "
              "failed.",
              "Filtern Sie nach Host, Pfad oder Methode; „nur Abgelehntes und Fehler“ zeigt nur, was nicht "
              "durchgelassen wurde oder scheiterte."),
             ("Type a host your agent used.", "Geben Sie einen Host ein, den Ihr Agent nutzte.")),
        step("refused", ("What was refused", "Was abgewiesen wurde"),
             ("Each refusal comes with the option that would allow it.",
              "Jede Abweisung kommt mit der Option, die sie erlauben würde."),
             ("Switch it on after a failed download.", "Schalten Sie es nach einem fehlgeschlagenen Download ein.")),
        step("detail", ("One request", "Eine Anfrage"),
             ("Method, URL, headers and bodies (credentials redacted), the rule that decided and the answer.",
              "Methode, URL, Header und Bodies (Anmeldedaten geschwärzt), die Regel, die entschied, und die Antwort."),
             ("Select a row to see it.", "Wählen Sie eine Zeile, um sie zu sehen.")),
    ),
    "activity": (
        step("source", ("Which run", "Welcher Lauf"),
             ("What happened in a run, in order: prompts, replies, tool calls, commands, files, connections, "
              "questions, the taint.",
              "Was in einem Lauf geschah, der Reihe nach: Prompts, Antworten, Werkzeugaufrufe, Befehle, Dateien, "
              "Verbindungen, Fragen, der Taint."),
             ("Pick the run you want to follow.", "Wählen Sie den Lauf, dem Sie folgen wollen.")),
        step("kinds_button", ("Only some kinds", "Nur manche Arten"),
             ("Show only prompts, or only commands and file changes.",
              "Zeigen Sie nur Prompts oder nur Befehle und Dateiänderungen."),
             ("Leave only commands ticked.", "Lassen Sie nur Befehle angehakt.")),
        step("follow", ("Live", "Live"),
             ("New events appear as they happen, nothing is lost between the list and the live view.",
              "Neue Ereignisse erscheinen, wenn sie geschehen; zwischen Liste und Live-Ansicht geht nichts verloren."),
             ("Switch it on while an agent works.", "Schalten Sie es ein, während ein Agent arbeitet.")),
        step("detail", ("One event", "Ein Ereignis"),
             ("Everything about the selected event; from there to its connection or file.",
              "Alles zum gewählten Ereignis; von dort zu seiner Verbindung oder Datei."),
             ("Select a tool call.", "Wählen Sie einen Werkzeugaufruf.")),
    ),
    "traffic": (
        step("source", ("Which run", "Welcher Lauf"),
             ("Every run with an LLM traffic log: the requests to the --llm server, and with --llm-traffic all also "
              "the cloud provider's.",
              "Jeder Lauf mit einem LLM-Verkehrsprotokoll: die Anfragen an den --llm-Server, mit --llm-traffic all auch "
              "die an den Cloud-Anbieter."),
             ("Pick a run that used a local model.", "Wählen Sie einen Lauf, der ein lokales Modell nutzte.")),
        step("table", ("Each request", "Jede Anfrage"),
             ("Model, tokens, time taken, status, how many messages were new, and what the loop guard did.",
              "Modell, Tokens, Dauer, Status, wie viele Nachrichten neu waren und was der Schleifenschutz tat."),
             ("Select the last request.", "Wählen Sie die letzte Anfrage.")),
        step("new_only", ("What is new", "Was neu ist"),
             ("Only what this request added to the conversation: the tool results and the user's message since the "
              "answer before.",
              "Nur was diese Anfrage dem Gespräch hinzufügte: die Werkzeugergebnisse und die Nachricht des Nutzers "
              "seit der Antwort davor."),
             ("Switch it off to read the whole conversation.", "Schalten Sie es aus, um das ganze Gespräch zu lesen.")),
        step("tabs", ("Parameters and raw", "Parameter und Rohdaten"),
             ("The parameters as sent, the relay's changes marked; the raw record for everything else. Export… "
              "writes this request or the whole run as Markdown or JSON.",
              "Die Parameter wie gesendet, die Änderungen des Relays markiert; der rohe Eintrag für alles Weitere. "
              "Exportieren… schreibt diese Anfrage oder den ganzen Lauf als Markdown oder JSON."),
             ("Open Parameters.", "Öffnen Sie Parameter.")),
    ),
    "statistics": (
        step("directory", ("Tokens and calls", "Tokens und Aufrufe"),
             ("Tokens, requests and tool calls per run and per agent, from a project's logs. Report… writes them as "
              "PDF, HTML or Markdown.",
              "Tokens, Anfragen und Werkzeugaufrufe pro Lauf und pro Agent, aus den Protokollen eines Projekts. "
              "Bericht… schreibt sie als PDF, HTML oder Markdown."),
             ("Pick a project and compare two runs.", "Wählen Sie ein Projekt und vergleichen Sie zwei Läufe.")),
    ),
    "monitor": (
        step("tree", ("What runs, by project", "Was läuft, nach Projekt"),
             ("Each running sandbox with its CPU, memory of its limit, disk IO, network and processes, grouped by "
              "project, the heaviest first.",
              "Jede laufende Sandbox mit CPU, Speicher ihrer Grenze, Platten-IO, Netzwerk und Prozessen, nach "
              "Projekt gruppiert, die schwerste zuerst."),
             ("Sort by Memory.", "Sortieren Sie nach Speicher.")),
        step("chart", ("History", "Verlauf"),
             ("CPUs and memory over the window chosen, of the run or project selected, else of the host.",
              "CPUs und Speicher über den gewählten Zeitraum, des gewählten Laufs oder Projekts, sonst des Hosts."),
             ("Choose 7 days.", "Wählen Sie 7 Tage.")),
        step("warnings", ("Warnings", "Warnungen"),
             ("What needs a look, and what helps: a higher limit, or stopping an idle run. Do what it suggests… does "
              "it, after asking.",
              "Was einen Blick braucht, und was hilft: eine höhere Grenze oder einen untätigen Lauf stoppen. "
              "Vorschlag ausführen… tut es, nach Rückfrage."),
             ("Select a warning.", "Wählen Sie eine Warnung.")),
    ),
    "files": (
        step("roots", ("Whose files", "Wessen Dateien"),
             ("The HOME and workspaces of a sandbox: look into them without opening a shell in it.",
              "HOME und Arbeitsordner einer Sandbox: hineinsehen, ohne eine Shell darin zu öffnen."),
             ("Pick a running sandbox.", "Wählen Sie eine laufende Sandbox.")),
        step("table", ("Two panes: copy in and out", "Zwei Bereiche: hinein- und herauskopieren"),
             ("The sandbox on the left, this machine on the right. Copy (F5) or Move (F6) takes what is selected in "
              "one pane into the other's folder, without giving the sandbox a mount; Tab switches panes. Links "
              "inside are never followed.",
              "Links die Sandbox, rechts dieser Rechner. Kopieren (F5) oder Verschieben (F6) bringt das in einem "
              "Bereich Gewählte in den Ordner des anderen, ohne der Sandbox ein Mount zu geben; Tab wechselt den "
              "Bereich. Links darin werden nie verfolgt."),
             ("Copy a small file in.", "Kopieren Sie eine kleine Datei hinein.")),
        step("replace", ("Replace", "Ersetzen"),
             ("Allows overwriting a file of the same name; off, nothing is ever replaced.",
              "Erlaubt das Überschreiben einer gleichnamigen Datei; aus, wird nie etwas ersetzt."),
             ("Leave it off unless you mean it.", "Lassen Sie es aus, außer Sie meinen es so.")),
    ),
    "kits": (
        step("table", ("Kits", "Kits"),
             ("Skills, agents, commands, prompts, memory templates, hooks and plugins, in kits a project uses with "
              "--kit. New kit… makes one of your own.",
              "Skills, Agenten, Befehle, Prompts, Gedächtnis-Vorlagen, Hooks und Plugins, in Kits, die ein Projekt mit "
              "--kit nutzt. Neues Kit… legt ein eigenes an."),
             ("Select a kit to see what it holds.", "Wählen Sie ein Kit, um zu sehen, was es enthält.")),
        step("add_menu_button", ("Your own skill", "Ein eigener Skill"),
             ("Add to the kit › New skill…: a SKILL.md in a kit of yours, which the agent reads when it fits the "
              "task. The same menu adds a plugin, a marketplace or a hook.",
              "Zum Kit hinzufügen › Neuer Skill…: eine SKILL.md in einem Ihrer Kits, die der Agent liest, wenn sie zur "
              "Aufgabe passt. Dasselbe Menü fügt ein Plugin, einen Marktplatz oder einen Hook hinzu."),
             ("Create one with a short description.", "Legen Sie einen mit kurzer Beschreibung an.")),
        step("use_button", ("Use it", "Verwenden"),
             ("Adds the kit to the current project's configuration.",
              "Fügt das Kit der Konfiguration des aktuellen Projekts hinzu."),
             ("Use your kit in the open project.", "Verwenden Sie Ihr Kit im offenen Projekt.")),
        step("trust_button", ("Hooks need your approval", "Hooks brauchen Ihre Freigabe"),
             ("A hook runs code at the agent's events; none runs before you approved its exact text.",
              "Ein Hook führt Code bei Ereignissen des Agenten aus; keiner läuft, bevor Sie seinen genauen Text "
              "freigegeben haben."),
             ("Read a kit's hooks before approving them.", "Lesen Sie die Hooks eines Kits, bevor Sie sie "
              "freigeben.")),
        step("market", ("Marketplaces", "Marktplätze"),
             ("Every plugin marketplace of the host with its plugins and their state: add a plugin to the kit chosen "
              "(the default kit or one of yours), turn it on or off, or take it out; the agents' own configuration "
              "is only read. Install the kits' plugins installs what the kits name.",
              "Jeder Plugin-Marktplatz des Hosts mit seinen Plugins und deren Zustand: ein Plugin zum gewählten Kit "
              "(dem Standard-Kit oder einem Ihrer Kits) hinzufügen, ein- oder ausschalten oder herausnehmen; die "
              "eigene Konfiguration der Agenten wird nur gelesen. Plugins der Kits installieren installiert, was die "
              "Kits nennen."),
             ("Pick a marketplace and look at its plugins.", "Wählen Sie einen Marktplatz und sehen Sie seine "
              "Plugins an.")),
    ),
    "mcp": (
        step("servers", ("Your MCP servers", "Ihre MCP-Server"),
             ("Each runs in a sandbox or container of its own, with only the network and folders its definition "
              "names; agents reach it through a relay that applies your rules.",
              "Jeder läuft in einer eigenen Sandbox oder einem eigenen Container, nur mit dem Netzwerk und den "
              "Ordnern, die seine Definition nennt; Agenten erreichen ihn über ein Relay, das Ihre Regeln anwendet."),
             ("Select one to see its definition.", "Wählen Sie einen, um seine Definition zu sehen.")),
        step("catalog", ("The catalogs", "Die Kataloge"),
             ("Audited servers pinned by digest (search, web pages as text, analysis tools). Adding one defines it; "
              "a start names it with --mcp.",
              "Geprüfte Server, per Digest festgelegt (Suche, Webseiten als Text, Analysewerkzeuge). Hinzufügen "
              "definiert ihn; ein Start nennt ihn mit --mcp."),
             ("Add a search server and connect it on the Board.", "Fügen Sie einen Suchserver hinzu und verbinden "
              "Sie ihn auf dem Board.")),
        step("properties_button", ("Its properties", "Seine Eigenschaften"),
             ("Properties… (or a double-click) sets the selected server's limits for every start, its network, VPN, "
              "folders and variables, each checked as you type.",
              "Eigenschaften… (oder ein Doppelklick) setzt die Grenzen des gewählten Servers für jeden Start, sein "
              "Netzwerk, VPN, seine Ordner und Variablen, jedes beim Tippen geprüft."),
             ("Open the properties of a server and look at its folders.",
              "Öffnen Sie die Eigenschaften eines Servers und sehen Sie sich seine Ordner an.")),
        step("attach_button", ("Give it to a start", "Einem Start geben"),
             ("Attach to… connects the selected server to an agent start; on Sessions, Add MCP server… "
              "gives one to a running sandbox without a restart.",
              "Verbinden mit… verbindet den gewählten Server mit einem Start eines Agenten; unter Sitzungen gibt "
              "MCP-Server hinzufügen… einer laufenden Sandbox einen ohne Neustart."),
             ("Attach a server to a running start.", "Verbinden Sie einen Server mit einem laufenden Start.")),
        step("copy_button", ("From another host", "Von einem anderen Host"),
             ("From another host… copies a server of another host to the one shown (sandbox-ai mcp copy): a catalog "
              "server is added from its catalog here, one of your own is checked first; what it takes is shown "
              "before anything is copied.",
              "Von einem anderen Host… kopiert einen Server eines anderen Hosts auf den gezeigten (sandbox-ai mcp "
              "copy): Ein Katalog-Server wird hier aus seinem Katalog hinzugefügt, ein eigener zuerst geprüft; was "
              "er braucht, wird gezeigt, bevor etwas kopiert wird."),
             ("Copy a server of a host here, then Check it.", "Kopieren Sie einen Server eines Hosts hierher und "
              "prüfen Sie ihn dann.")),
        step("copy_to_button", ("To another host", "Auf einen anderen Host"),
             ("Copy NAME to another host… copies the server selected to a host you choose (sandbox-ai mcp copy): "
              "checked there first, and what it takes is shown before anything is copied. The right-click menu of "
              "a server has it too.",
              "NAME auf einen anderen Host kopieren… kopiert den gewählten Server auf einen Host Ihrer Wahl "
              "(sandbox-ai mcp copy): dort zuerst geprüft, und was er braucht, wird gezeigt, bevor etwas kopiert "
              "wird. Das Kontextmenü eines Servers hat es auch."),
             ("Select a server and copy it to one of your hosts.",
              "Wählen Sie einen Server und kopieren Sie ihn auf einen Ihrer Hosts.")),
    ),
    "llm": (
        step("host_box", ("Whose servers", "Wessen Server"),
             ("This machine or a host of sandbox-ai hosts: the list and every button act there.",
              "Dieser Rechner oder ein Host von sandbox-ai hosts: die Liste und jede Schaltfläche wirken dort."),
             ("Keep this machine for now.", "Bleiben Sie vorerst bei diesem Rechner.")),
        step("servers", ("Your LLM servers", "Ihre LLM-Server"),
             ("LLM servers of your own, kept by name: Ollama, LM Studio, llama.cpp, vLLM or another OpenAI-compatible "
              "one, local or behind a VPN. A start uses one with --llm NAME and reaches only its address.",
              "Eigene LLM-Server, unter einem Namen aufbewahrt: Ollama, LM Studio, llama.cpp, vLLM oder ein anderer "
              "OpenAI-kompatibler, lokal oder hinter einem VPN. Ein Start nutzt einen mit --llm NAME und erreicht nur "
              "seine Adresse."),
             ("Select a server to act on it.", "Wählen Sie einen Server, um mit ihm zu arbeiten.")),
        step("add_button", ("Add one", "Einen hinzufügen"),
             ("Its name, kind and URL, optionally a model, a VPN profile and a key; the key is kept as a secret of "
              "sandbox-ai, and the agent only ever sees a placeholder.",
              "Name, Art und URL, optional ein Modell, ein VPN-Profil und ein Schlüssel; der Schlüssel wird als "
              "Geheimnis von sandbox-ai aufbewahrt, und der Agent sieht immer nur einen Platzhalter."),
             ("Add the Ollama on this machine: http://127.0.0.1:11434.", "Fügen Sie das Ollama auf diesem Rechner "
              "hinzu: http://127.0.0.1:11434.")),
        step("check_button", ("Check it", "Prüfen"),
             ("Reachability, TLS, the key, the model and the API the chosen agent needs, before a start depends "
              "on it.",
              "Erreichbarkeit, TLS, der Schlüssel, das Modell und die API, die der gewählte Agent braucht, bevor ein "
              "Start davon abhängt."),
             ("Check the server for the agent you use.", "Prüfen Sie den Server für den Agenten, den Sie nutzen.")),
        step("models_button", ("Its models", "Seine Modelle"),
             ("What the server offers now, each with its traffic light for the agent chosen beside Check - green "
              "first, then yellow, red and grey; a start picks one with --llm NAME:MODEL.",
              "Was der Server gerade anbietet, jedes mit seiner Ampel für den neben Prüfen gewählten Agenten - zuerst "
              "grün, dann gelb, rot und grau; ein Start wählt eines mit --llm NAME:MODELL."),
             ("List the models and note one for your next start.", "Listen Sie die Modelle auf und merken Sie sich "
              "eines für Ihren nächsten Start.")),
        step("loaded_button", ("What it has loaded", "Was er geladen hat"),
             ("Models on the server… shows what the server has loaded now and which running sandboxes use each "
              "model: load or unload one, or Keep loaded so that two sandboxes do not unload each other's model.",
              "Modelle auf dem Server… zeigt, was der Server gerade geladen hat und welche laufenden Sandboxen jedes "
              "Modell nutzen: eines laden oder entladen oder Geladen halten, damit zwei Sandboxen einander nicht das "
              "Modell entladen."),
             ("Keep the model you use loaded.", "Halten Sie das Modell geladen, das Sie nutzen.")),
        step("share_button", ("For all hosts", "Für alle Hosts"),
             ("For all hosts… makes the selected server reachable from every host of sandbox-ai hosts: its entry is "
              "copied there and kept in sync, its key only to the hosts you tick, with each host's state. The column "
              "For all hosts says it for every server.",
              "Für alle Hosts… macht den gewählten Server von jedem Host von sandbox-ai hosts aus erreichbar: Sein "
              "Eintrag wird dorthin kopiert und abgeglichen, sein Schlüssel nur an die Hosts, die Sie ankreuzen, mit "
              "dem Stand jedes Hosts. Die Spalte Für alle Hosts sagt es für jeden Server."),
             ("Share a server with your hosts, its key with one of them.",
              "Teilen Sie einen Server mit Ihren Hosts, seinen Schlüssel mit einem davon.")),
    ),
    "images": (
        step("images", ("The images", "Die Images"),
             ("Each agent's image and your variants: built or not, when, how big, and whether their extension "
              "changed since.",
              "Das Image jedes Agenten und Ihre Varianten: gebaut oder nicht, wann, wie groß und ob sich ihre "
              "Erweiterung seitdem geändert hat."),
             ("Select the image of your agent.", "Wählen Sie das Image Ihres Agenten.")),
        step("build_button", ("Build", "Bauen"),
             ("Builds the base image, then the extension layer; once per agent, again after an update.",
              "Baut das Basis-Image, dann die Erweiterungsschicht; einmal pro Agent, wieder nach einem Update."),
             ("Build the image you use.", "Bauen Sie das Image, das Sie nutzen.")),
        step("new_button", ("A variant", "Eine Variante"),
             ("A copy of an agent's image with its own extension (more tools, a media recipe); start it with "
              "--image-variant.",
              "Eine Kopie des Images eines Agenten mit eigener Erweiterung (mehr Werkzeuge, ein Media-Rezept); "
              "starten Sie sie mit --image-variant."),
             ("Make a variant for a project that needs more.", "Legen Sie eine Variante für ein Projekt an, das mehr "
              "braucht.")),
        step("editor_tabs", ("The extension", "Die Erweiterung"),
             ("Debian packages, npm packages, Python tools, files and a Containerfile fragment, checked as you type; "
              "the final Containerfile is shown too.",
              "Debian-Pakete, npm-Pakete, Python-Werkzeuge, Dateien und ein Containerfile-Fragment, beim Tippen "
              "geprüft; das fertige Containerfile wird auch gezeigt."),
             ("Add one Debian package.", "Fügen Sie ein Debian-Paket hinzu.")),
        step("save_button", ("Save, then build", "Speichern, dann bauen"),
             ("Saving changes the extension; the image changes only when you build it again.",
              "Speichern ändert die Erweiterung; das Image ändert sich erst, wenn Sie es neu bauen."),
             ("Save, then build.", "Speichern Sie, dann bauen Sie.")),
    ),
    "credentials": (
        step("tabs", ("Logins, secrets, VPN", "Anmeldungen, Geheimnisse, VPN"),
             ("Everything a sandbox may be handed, by kind: agents' logins, secrets, VPN profiles, Git logins and "
              "identities, each on a tab of its own.",
              "Alles, was eine Sandbox bekommen darf, nach Art: Anmeldungen der Agenten, Geheimnisse, VPN-Profile, "
              "Git-Logins und Identitäten, jedes auf einem eigenen Tab."),
             ("Open each tab once to see what is kept.", "Öffnen Sie jeden Tab einmal, um zu sehen, was aufbewahrt "
              "wird.")),
        step("logins", ("Agent logins", "Logins der Agenten"),
             ("Each agent's login, kept on this computer; a sandbox gets it when it starts, never more. Sign in to a "
              "cloud subscription… opens the provider's sign-in in the app's browser; Give to a running sandbox… "
              "hands a login to one that runs already.",
              "Die Anmeldung jedes Agenten, auf diesem Rechner aufbewahrt; eine Sandbox bekommt sie beim Start, "
              "nie mehr. Bei einem Cloud-Abo anmelden… öffnet die Anmeldung des Anbieters im Browser der App; An "
              "laufende Sandbox übergeben… gibt eine Anmeldung einer, die schon läuft."),
             ("Log in to your agent once.", "Melden Sie sich einmal bei Ihrem Agenten an.")),
        step("secrets", ("Secrets", "Geheimnisse"),
             ("API keys and tokens in your keyring (or private files). A start names them; with --api-key or "
              "--publish they never enter the sandbox at all. Give to a running sandbox… hands one over later.",
              "API-Schlüssel und Tokens in Ihrem Schlüsselbund (oder privaten Dateien). Ein Start nennt sie; mit "
              "--api-key oder --publish kommen sie nie in die Sandbox. An laufende Sandbox übergeben… gibt eines "
              "später."),
             ("Keep one secret by name.", "Bewahren Sie ein Geheimnis unter einem Namen auf.")),
        step("vpn", ("VPN profiles", "VPN-Profile"),
             ("WireGuard, OpenVPN, Mullvad, Tailscale or Tor in front of a sandbox; keys and configs stay here.",
              "WireGuard, OpenVPN, Mullvad, Tailscale oder Tor vor einer Sandbox; Schlüssel und Konfigurationen "
              "bleiben hier."),
             ("Add a profile from a WireGuard file.", "Legen Sie ein Profil aus einer WireGuard-Datei an.")),
    ),
    "team": (
        step("hosts", ("Whose teams", "Wessen Teams"),
             ("This machine or a host of sandbox-ai hosts: the list and every button act there.",
              "Dieser Rechner oder ein Host von sandbox-ai hosts: die Liste und jede Schaltfläche wirken dort."),
             ("Keep this machine for now.", "Bleiben Sie vorerst bei diesem Rechner.")),
        step("table", ("The teams", "Die Teams"),
             ("Each team with its members and its workspace; select one to see its task board.",
              "Jedes Team mit seinen Mitgliedern und seinem Arbeitsordner; wählen Sie eines, um sein Aufgaben-Board "
              "zu sehen."),
             ("Select a team.", "Wählen Sie ein Team.")),
        step("start_button", ("Start one", "Eines starten"),
             ("Two or more agents on one workspace, the first leads; each member starts in a sandbox of its own. Talk "
              "to the lead opens the lead's terminal.",
              "Zwei oder mehr Agenten auf einem Arbeitsordner, der erste leitet; jedes Mitglied startet in einer "
              "eigenen Sandbox. Mit der Leitung sprechen öffnet das Terminal der Leitung."),
             ("Start Claude Code with Codex on the current project.", "Starten Sie Claude Code mit Codex auf dem "
              "aktuellen Projekt.")),
        step("board", ("The task board", "Das Aufgaben-Board"),
             ("The tasks between the members, and those you post with Post a task…: who for, their state, what they "
              "ask.",
              "Die Aufgaben zwischen den Mitgliedern und die, die Sie mit Aufgabe stellen… stellen: für wen, ihr "
              "Stand, was sie verlangen."),
             ("Post a task for a member and watch it change to done.", "Stellen Sie einem Mitglied eine Aufgabe und "
              "sehen Sie zu, wie sie erledigt wird.")),
    ),
    "prompts": (
        step("list", ("The prompt library", "Die Prompt-Bibliothek"),
             ("The built-in templates (read-only) and your own prompts, each with its kind and whether it replaces the "
              "agent's built-in prompt.",
              "Die eingebauten Vorlagen (schreibgeschützt) und Ihre eigenen Prompts, je mit Art und der Angabe, ob er "
              "den eingebauten Prompt des Agenten ersetzt."),
             ("Select Code review and read it.", "Wählen Sie Code review und lesen Sie ihn.")),
        step("save_button", ("Keep your own", "Einen eigenen speichern"),
             ("Duplicate a template, change the text, press Save: a file of your user. Start an agent with "
              "--instructions NAME or --prompt NAME, or choose it on the Board.",
              "Duplizieren Sie eine Vorlage, ändern Sie den Text, drücken Sie Speichern: eine Datei Ihres Benutzers. "
              "Starten Sie einen Agenten mit --instructions NAME oder --prompt NAME oder wählen Sie ihn auf dem Board."),
             ("Pick an agent in the preview to see where it reads the prompt.",
              "Wählen Sie in der Vorschau einen Agenten, um zu sehen, wo er den Prompt liest.")),
    ),
    "system": (
        step("checks", ("What sandbox-ai needs", "Was sandbox-ai braucht"),
             ("Podman or Bubblewrap, the images, the network, the keyring: each check with what fixes it. Beside "
              "Administrator policy, Show… says what the administrator's policy allows.",
              "Podman oder Bubblewrap, die Images, das Netzwerk, der Schlüsselbund: jede Prüfung mit dem, was sie "
              "behebt. Neben Richtlinie des Administrators sagt Anzeigen…, was dessen Richtlinie erlaubt."),
             ("Run the checks and fix the first red one.", "Führen Sie die Prüfungen aus und beheben Sie die erste "
              "rote.")),
        step("theme", ("Look and language", "Aussehen und Sprache"),
             ("The app's theme and language; the theme also follows your desktop when set to system. All settings… "
              "has every other setting: fonts, notifications, the tray.",
              "Farbschema und Sprache der App; das Farbschema folgt Ihrem Desktop, wenn es auf System steht. Alle "
              "Einstellungen… hat jede weitere Einstellung: Schriften, Benachrichtigungen, den Infobereich."),
             ("Try another theme.", "Probieren Sie ein anderes Farbschema.")),
        step("update_button", ("Update", "Aktualisieren"),
             ("Check for updates looks for a newer sandbox-ai and app; Update sandbox-ai installs it, and the old "
              "version stays until the new one works.",
              "Auf Updates prüfen sucht ein neueres sandbox-ai und eine neuere App; sandbox-ai aktualisieren "
              "installiert es, und die alte Version bleibt, bis die neue funktioniert."),
             ("Look for an update.", "Suchen Sie nach einem Update.")),
    ),
    "hosts": (
        step("table", ("Other machines", "Andere Rechner"),
             ("Machines whose sandbox-ai this app manages over SSH, such as LXC containers: whether each answered, "
              "its sandbox-ai version, the starts running and the questions waiting there.",
              "Rechner, deren sandbox-ai diese App über SSH verwaltet, etwa LXC-Container: ob jeder antwortete, "
              "seine sandbox-ai-Version, die dort laufenden Starts und die wartenden Fragen."),
             ("Add… a host with its SSH address.", "Fügen Sie mit Hinzufügen… einen Host mit seiner SSH-Adresse "
              "hinzu.")),
        step("test_button", ("Test it", "Testen"),
             ("SSH, the host's sandbox-ai and its doctor: whether everything a sandbox needs is there.",
              "SSH, das sandbox-ai des Hosts und sein doctor: ob alles da ist, was eine Sandbox braucht."),
             ("Test the host you added.", "Testen Sie den Host, den Sie hinzugefügt haben.")),
        step("starts_button", ("Its starts", "Seine Starts"),
             ("Show starts opens Sessions with only this host's starts: attach, pause and stop them "
              "there.",
              "Starts zeigen öffnet Sitzungen nur mit den Starts dieses Hosts: Verbinden, pausieren und "
              "stoppen Sie sie dort."),
             ("Show the starts of a host.", "Zeigen Sie die Starts eines Hosts.")),
        step("questions_button", ("Its questions", "Seine Fragen"),
             ("Show questions opens the Approvals page with only this host's questions.",
              "Fragen zeigen öffnet die Seite Freigaben nur mit den Fragen dieses Hosts."),
             ("Answer a host's question there.", "Beantworten Sie dort eine Frage des Hosts.")),
        step("tabs", ("Doctor, updates, defaults", "Doctor, Updates, Standards"),
             ("The chosen host's doctor, its updates and its defaults for every start there: security mode, "
              "canaries, how long kept starts stay, telemetry. A step down in security is asked first. Update "
              "sandbox-ai runs its own signed update.",
              "Doctor, Updates und Standards des gewählten Hosts für jeden Start dort: Sicherheitsmodus, Canaries, "
              "wie lange aufbewahrte Starts bleiben, Telemetrie. Ein Schritt zu weniger Sicherheit wird vorher "
              "erfragt. sandbox-ai aktualisieren führt sein eigenes signiertes Update aus."),
             ("Open Defaults and look at the host's security mode.", "Öffnen Sie Standards und sehen Sie sich den "
              "Sicherheitsmodus des Hosts an.")),
    ),
    "help": (
        step("index", ("Every topic", "Jedes Thema"),
             ("Every page and feature of the app, and the ideas behind sandbox-ai: sandbox, network, proxy, "
              "approvals, presets, kits and more.",
              "Jede Seite und Funktion der App und die Ideen hinter sandbox-ai: Sandbox, Netzwerk, Proxy, "
              "Freigaben, Vorlagen, Kits und mehr."),
             ("Select Presets under Concepts.", "Wählen Sie Vorlagen unter Konzepte.")),
        step("search", ("Search", "Suchen"),
             ("Finds every section that contains all the words you type, in any language of the help.",
              "Findet jeden Abschnitt, der alle eingegebenen Wörter enthält, in jeder Sprache der Hilfe."),
             ("Type proxy.", "Geben Sie proxy ein.")),
        step("language", ("Language", "Sprache"),
             ("The help follows the app's language; switch it here without restarting.",
              "Die Hilfe folgt der Sprache der App; wechseln Sie sie hier ohne Neustart."),
             ("Switch to another language and back.", "Wechseln Sie in eine andere Sprache und zurück.")),
        step("tours", ("Tours", "Touren"),
             ("Walks through whole tasks across pages: the first start, your own board saved as a preset, "
              "approvals, the preset gallery, and this help.",
              "Wege durch ganze Aufgaben über mehrere Seiten: der erste Start, ein eigenes Board als Vorlage, "
              "Freigaben, die Vorlagen-Galerie und diese Hilfe."),
             ("Start the tour of your own board.", "Starten Sie die Tour zum eigenen Board.")),
        step("tour_about_button", ("A tour about a topic", "Eine Tour zu einem Thema"),
             ("Tour about… (Ctrl+F1) asks for a topic - network, presets, toolchains - and lists the best tours and "
              "sections on it first.",
              "Tour zu… (Strg+F1) fragt nach einem Thema - Netzwerk, Vorlagen, Toolchains - und listet die besten "
              "Touren und Abschnitte dazu zuerst."),
             ("Ask for a tour about toolchains.", "Fragen Sie nach einer Tour zu Toolchains.")),
    ),
}


def tour_of(page):
    """The steps of PAGE's tour (KeyError for a page without one)."""
    return AREA_TOURS[page]


# -- tours through whole tasks, across pages --
#
# A step names the page it happens on and the control it is about (an attribute of that page, outlined while the
# step is shown), and optionally a CHECK the window evaluates to tick the step off when it is done (guide_view
# CHECKS: "project", "page:KEY", "board-has:KIND", "board-connected:KIND", "board-option:KIND:OPTION",
# "board-no-errors", "board-applied", "preset-mine", "help-search", "tip-opened").

@dataclass(frozen=True)
class TaskStep:
    page: str
    target: str | None
    title: Text
    text: Text
    try_: Text
    check: str = ""


@dataclass(frozen=True)
class TaskTour:
    id: str
    title: Text
    summary: Text
    steps: tuple


def task(page, target, title, text, try_, check=""):
    return TaskStep(page, target, Text(*title), Text(*text), Text(*try_), check)


TASK_TOURS = {tour.id: tour for tour in (
    TaskTour("first-start", Text("First start: run an agent", "Erster Start: einen Agenten ausführen"),
             Text("From a fresh installation to an agent working in a sandbox: check the host, build the image, "
                  "log in, open a project, choose what the agent may reach, and start it.",
                  "Von einer frischen Installation zu einem Agenten, der in einer Sandbox arbeitet: Host prüfen, "
                  "Image bauen, anmelden, Projekt öffnen, wählen, was der Agent erreichen darf, und starten."), (
        task("system", "checks", ("Check this computer", "Diesen Rechner prüfen"),
             ("sandbox-ai needs rootless Podman or Bubblewrap and a few more things. The host check (sandbox-ai "
              "doctor) lists each with what fixes it.",
              "sandbox-ai braucht ein rootloses Podman oder Bubblewrap und einiges mehr. Die Host-Prüfung (sandbox-ai "
              "doctor) nennt alles mit dem, was es behebt."),
             ("Run the check and fix the first red line.", "Führen Sie die Prüfung aus und beheben Sie die erste "
              "rote Zeile."), "page:system"),
        task("images", "build_button", ("Build the agent's image", "Das Image des Agenten bauen"),
             ("Each agent runs from its own image. Build it once; again after an update.",
              "Jeder Agent läuft aus seinem eigenen Image. Bauen Sie es einmal; wieder nach einem Update."),
             ("Select your agent's image and press Build.", "Wählen Sie das Image Ihres Agenten und drücken Sie "
              "Bauen."), "page:images"),
        task("credentials", "logins", ("Log in once", "Einmal anmelden"),
             ("The agent's login is kept here, outside every sandbox; each start gets a copy.",
              "Die Anmeldung des Agenten wird hier aufbewahrt, außerhalb jeder Sandbox; jeder Start bekommt eine "
              "Kopie."),
             ("Log in to your agent.", "Melden Sie sich bei Ihrem Agenten an."), "page:credentials"),
        task("board", "view_switch", ("The Board page", "Die Seite Board"),
             ("The Board page opens as a Board: the start as parts. This tour uses its other view, Expert - every "
              "option a field and the command line as text. Both show the same start; the switch above the page "
              "(or F6) changes the view.",
              "Die Seite Board öffnet sich als Board: der Start als Teile. Diese Tour nutzt ihre andere Ansicht, "
              "Experte - jede Option ein Feld und die Befehlszeile als Text. Beide zeigen denselben Start; der "
              "Schalter über der Seite (oder F6) wechselt die Ansicht."),
             ("Choose Expert above the page.", "Wählen Sie Experte über der Seite."), "page:launch"),
        task("launch", "open_button", ("Open the project", "Das Projekt öffnen"),
             ("The project folder becomes /work in the sandbox; nothing else of your home is visible.",
              "Der Projektordner wird in der Sandbox zu /work; sonst ist nichts von Ihrem Home-Ordner sichtbar."),
             ("Open a project folder.", "Öffnen Sie einen Projektordner."), "project"),
        task("launch", "agent", ("Choose the agent", "Den Agenten wählen"),
             ("The coding agent to run - Claude Code, Codex, OpenCode …: the form below shows its options.",
              "Der Coding-Agent, der läuft - Claude Code, Codex, OpenCode …: Das Formular darunter zeigt seine "
              "Optionen."),
             ("Pick the agent you logged in to.", "Wählen Sie den Agenten, bei dem Sie angemeldet sind."),
             "page:launch"),
        task("launch", "form", ("What it may reach", "Was er erreichen darf"),
             ("Without more, only the agent's provider is reachable. A profile such as development opens package "
              "registries and GitHub; single hosts go into --allow-host.",
              "Ohne mehr ist nur der Anbieter des Agenten erreichbar. Ein Profil wie development öffnet "
              "Paketquellen und GitHub; einzelne Hosts kommen in --allow-host."),
             ("Choose the profile development in the Network group.", "Wählen Sie das Profil development in der "
              "Gruppe Netzwerk.")),
        task("launch", "dry_button", ("Check before starting", "Vor dem Start prüfen"),
             ("A dry run asks the launcher about exactly these options; nothing starts.",
              "Ein Probelauf fragt den Launcher nach genau diesen Optionen; nichts startet."),
             ("Press Dry run and read the plan.", "Drücken Sie Probelauf und lesen Sie den Plan.")),
        task("launch", "session", ("Start", "Starten"),
             ("Start opens a terminal tab (or a terminal window); as a session the sandbox keeps running when you "
              "close the app.",
              "Start öffnet einen Terminal-Tab (oder ein Terminalfenster); als Sitzung läuft die Sandbox weiter, wenn "
              "Sie die App schließen."),
             ("Press Start.", "Drücken Sie Start.")),
        task("terminals", "tabs", ("The agent works", "Der Agent arbeitet"),
             ("The agent runs in tmux window 0, a shell in window 1. Questions it asks appear on Approvals.",
              "Der Agent läuft in tmux-Fenster 0, eine Shell in Fenster 1. Seine Fragen erscheinen unter "
              "Freigaben."),
             ("Give the agent a first task.", "Geben Sie dem Agenten eine erste Aufgabe."), "page:terminals"),
    )),
    TaskTour("own-construct", Text("Your own board, saved as a preset",
                                   "Ein eigenes Board, als Vorlage gespeichert"),
             Text("Build a sandbox on the board part by part: add and connect parts, set network, folders and "
                  "devices, check it, apply it, save it as your own preset and start from it again.",
                  "Bauen Sie eine Sandbox auf dem Board Teil für Teil: Teile hinzufügen und verbinden, Netzwerk, "
                  "Ordner und Geräte einstellen, prüfen, übernehmen, als eigene Vorlage speichern und wieder davon "
                  "starten."), (
        task("board", None, ("The board", "Das Board"),
             ("The board starts with the agent, the connection proxy and the network: the parts every sandbox "
              "has. Open a project first: its folder becomes the first workspace.",
              "Das Board beginnt mit Agent, Verbindungs-Proxy und Netzwerk: den Teilen, die jede Sandbox hat. Öffnen "
              "Sie zuerst ein Projekt: Sein Ordner wird der erste Arbeitsordner."),
             ("Open a project folder (File › Open project folder…).", "Öffnen Sie einen Projektordner (Datei › "
                                                                     "Projektordner öffnen…)."), "project"),
        task("board", "palette", ("Add a folder", "Einen Ordner hinzufügen"),
             ("Drag Extra folder from the parts onto the board: it lands where you drop it, and the guide asks for "
              "the host folder, the path in the sandbox and whether it may be written.",
              "Ziehen Sie Zusatzordner aus den Teilen auf das Board: Er landet, wo Sie ihn ablegen, und der Guide "
              "fragt nach dem Ordner des Hosts, dem Pfad in der Sandbox und ob er beschreibbar sein darf."),
             ("Drag Extra folder onto the board (or select it and press Enter).",
              "Ziehen Sie Zusatzordner auf das Board (oder wählen Sie ihn und drücken Sie Enter)."), "board-has:mount"),
        task("board", "view", ("Connect it", "Verbinden"),
             ("A folder counts only while it is connected to the agent. Drag from the folder's right port onto the "
              "agent; a dashed line follows and valid targets light up.",
              "Ein Ordner zählt nur, solange er mit dem Agenten verbunden ist. Ziehen Sie vom rechten Anschluss des "
              "Ordners auf den Agenten; eine gestrichelte Linie folgt, und gültige Ziele werden umrandet."),
             ("Connect the folder to the agent.", "Verbinden Sie den Ordner mit dem Agenten."),
             "board-connected:mount"),
        task("board", "side", ("Set it up", "Einrichten"),
             ("The inspector shows the selected part's settings. Each change is one step of Undo.",
              "Der Inspektor zeigt die Einstellungen des gewählten Teils. Jede Änderung ist ein Schritt von "
              "Rückgängig."),
             ("Select it and choose the host folder and the mode.", "Wählen Sie ihn und legen Sie Ordner und Modus "
                                                                       "fest.")),
        task("board", "view", ("Open a host", "Einen Host öffnen"),
             ("Select the Network part: --allow-host lists single hosts the agent may reach, one per line; a "
              "profile opens a set at once.",
              "Wählen Sie das Teil Netzwerk: --allow-host nennt einzelne Hosts, die der Agent erreichen darf, "
              "einen pro Zeile; ein Profil öffnet mehrere auf einmal."),
             ("Add one host to --allow-host.", "Tragen Sie einen Host in --allow-host ein."),
             "board-option:network:--allow-host"),
        task("board", "palette", ("A device or limits", "Ein Gerät oder Grenzen"),
             ("Devices and GPU hands host devices to the agent (it weakens the isolation); Limits caps memory, "
              "CPUs and processes.",
              "Geräte und GPU gibt dem Agenten Geräte des Hosts (das schwächt die Isolation); Grenzen begrenzt "
              "Speicher, CPUs und Prozesse."),
             ("Add Limits and set a memory limit.", "Fügen Sie Grenzen hinzu und setzen Sie eine "
              "Speichergrenze."), "board-has:limits"),
        task("board", "findings", ("Nothing wrong left", "Nichts Falsches mehr"),
             ("The board checks itself after every change. Errors (✘) stop Apply and Start; double-click one to "
              "select its part.",
              "Das Board prüft sich nach jeder Änderung. Fehler (✘) verhindern Übernehmen und Starten; doppelklicken "
              "Sie einen, um sein Teil zu wählen."),
             ("Fix every error.", "Beheben Sie jeden Fehler."), "board-no-errors"),
        task("board", "dry_button", ("Ask the launcher", "Den Launcher fragen"),
             ("A dry run of exactly this board; the verdict under the command line follows every change too.",
              "Ein Probelauf genau dieses Boards; das Urteil unter der Befehlszeile folgt auch jeder Änderung."),
             ("Press Dry run.", "Drücken Sie Probelauf.")),
        task("board", "apply_button", ("Apply", "Übernehmen"),
             ("Writes .sandbox-ai.json into the project after showing it, and trusts exactly that.",
              "Schreibt .sandbox-ai.json ins Projekt, nachdem es sie gezeigt hat, und vertraut genau dieser."),
             ("Press Apply… and confirm.", "Drücken Sie Übernehmen… und bestätigen Sie."), "board-applied"),
        task("launch", "preview", ("The same start as text", "Derselbe Start als Text"),
             ("The Expert view of the page shows what you built as fields and one command line - the extra folder, "
              "the host, the limit. Edit the line and the Board follows; Copy command takes it to a terminal.",
              "Die Ansicht Experte der Seite zeigt, was Sie gebaut haben, als Felder und eine Befehlszeile - den "
              "Zusatzordner, den Host, die Grenze. Bearbeiten Sie die Zeile, und das Board folgt; Befehl kopieren "
              "nimmt sie mit ins Terminal."),
             ("Choose Expert above the page (or F6) and find --mount in the command line.",
              "Wählen Sie Experte über der Seite (oder F6) und finden Sie --mount in der Befehlszeile."),
             "page:launch"),
        task("board", "save_preset_button", ("Save it as your preset", "Als Ihre Vorlage speichern"),
             ("Save as preset… keeps this board under a title of yours, without workspaces and secrets, under My "
              "presets of the gallery (New from preset…).",
              "Als Vorlage speichern… bewahrt dieses Board unter einem Titel Ihrer Wahl auf, ohne Arbeitsordner und "
              "Geheimnisse, unter Meine Vorlagen der Galerie (Neu aus Vorlage…)."),
             ("Press Save as preset… and give it a title.", "Drücken Sie Als Vorlage speichern… und geben Sie ihr "
                                                            "einen Titel."), "preset-mine"),
        task("board", "gallery_button", ("Start from your preset", "Von Ihrer Vorlage starten"),
             ("In any project, open the gallery, select your preset under My presets and press Create: the board "
              "is built from it. Then Start.",
              "Öffnen Sie in einem beliebigen Projekt die Galerie, wählen Sie Ihre Vorlage unter Meine Vorlagen und "
              "drücken Sie Anlegen: Das Board wird daraus gebaut. Dann Start."),
             ("Create a board from your preset and start it.", "Legen Sie ein Board aus Ihrer Vorlage an und starten"
                                                               " Sie es.")),
    )),
    TaskTour("approvals-network", Text("Approvals and network: allow a host during a run",
                                       "Freigaben und Netzwerk: einen Host während eines Laufs erlauben"),
             Text("What happens when a running agent wants a host that is not allowed, how you answer, and how "
                  "you change the network of a running sandbox.",
                  "Was passiert, wenn ein laufender Agent einen nicht erlaubten Host will, wie Sie antworten und "
                  "wie Sie das Netzwerk einer laufenden Sandbox ändern."), (
        task("launch", "form", ("Ask instead of refusing", "Fragen statt abweisen"),
             ("With --ask (on by default in most security modes) a connection that is not allowed waits for your "
              "answer instead of failing.",
              "Mit --ask (in den meisten Sicherheitsmodi Standard) wartet eine nicht erlaubte Verbindung auf Ihre "
              "Antwort, statt zu scheitern."),
             ("Start an agent and ask it to fetch a page from a new host.", "Starten Sie einen Agenten und bitten "
              "Sie ihn, eine Seite von einem neuen Host zu laden.")),
        task("approvals", "open", ("The question", "Die Frage"),
             ("The question shows the sandbox, the host and how long it still waits. Unanswered in time, the request "
              "fails; the question stays open.",
              "Die Frage zeigt die Sandbox, den Host und wie lange sie noch wartet. Ohne rechtzeitige Antwort "
              "scheitert die Anfrage; die Frage bleibt offen."),
             ("Select the question.", "Wählen Sie die Frage."), "page:approvals"),
        task("approvals", "allow_run_button", ("For how long", "Für wie lange"),
             ("One button per scope: Allow once, Allow for this run (every same request until this sandbox stops) or "
              "Allow always (remembered for the project). Allow once while you are unsure.",
              "Eine Schaltfläche je Geltung: Einmal erlauben, Für diesen Lauf erlauben (jede gleiche Anfrage, bis diese "
              "Sandbox stoppt) oder Immer erlauben (für das Projekt gemerkt). Erlauben Sie einmal, solange Sie "
              "unsicher sind."),
             ("Click Allow for this run.", "Klicken Sie auf Für diesen Lauf erlauben.")),
        task("approvals", "allow_button", ("Answer", "Antworten"),
             ("Allow once lets it through this time. Deny for this run refuses it until the run ends, Deny once only "
              "this request, Block always at every later start too.",
              "Einmal erlauben lässt es dieses Mal durch. Für diesen Lauf ablehnen weist es bis zum Ende des Laufs ab, "
              "Einmal ablehnen nur diese Anfrage, Immer sperren auch bei jedem späteren Start."),
             ("Answer the next question.", "Beantworten Sie die nächste Frage.")),
        task("sandboxes", "table", ("Change a running sandbox", "Eine laufende Sandbox ändern"),
             ("Without waiting for a question: select a running sandbox; While it runs allows or revokes a host "
              "until it ends (sandbox-ai net allow).",
              "Ohne auf eine Frage zu warten: Wählen Sie eine laufende Sandbox; Während sie läuft erlaubt oder "
              "entzieht einen Host, bis sie endet (sandbox-ai net allow)."),
             ("Allow a host for a running sandbox.", "Erlauben Sie einen Host für eine laufende Sandbox."),
             "page:sandboxes"),
        task("connections", "refused", ("What was refused", "Was abgewiesen wurde"),
             ("Each refused connection comes with the option that would allow it, so the next start needs no "
              "question.",
              "Jede abgelehnte Verbindung kommt mit der Option, die sie erlauben würde, damit der nächste Start keine"
              " Frage braucht."),
             ("Tick “only refused and errors”.", "Haken Sie „nur Abgelehntes und Fehler“ an."), "page:connections"),
        task("approvals", "always", ("Standing answers", "Dauerhafte Antworten"),
             ("Inspection › Remembered: what you allowed always, per project. Forget one and it is asked again.",
              "Inspektion › Gemerkt: was Sie immer erlaubt haben, pro Projekt. Nach Vergessen… wird wieder gefragt."
              ""),
             ("Look through them.", "Sehen Sie sie durch."), "page:approvals"),
    )),
    TaskTour("presets-gallery", Text("The preset gallery: import, edit and delete your own",
                                     "Die Vorlagen-Galerie: eigene importieren, bearbeiten und löschen"),
             Text("Find a preset, import one from a file, change one of yours, pass it on and delete it.",
                  "Eine Vorlage finden, eine aus einer Datei importieren, eine Ihrer eigenen ändern, weitergeben "
                  "und löschen."), (
        task("board", "gallery_button", ("Open the gallery", "Die Galerie öffnen"),
             ("New from preset… shows every preset as a card: simple and complex ones, sandbox-ai's own and yours. "
              "The search box filters (vpn, mcp, offline, llm, gpu).",
              "Neu aus Vorlage… zeigt jede Vorlage als Karte: einfache und komplexe, die Vorlagen von sandbox-ai und "
              "Ihre eigenen. Das Suchfeld filtert (vpn, mcp, offline, llm, gpu)."),
             ("Open it and search for offline.", "Öffnen Sie sie und suchen Sie nach offline.")),
        task("board", "gallery_button", ("Import", "Importieren"),
             ("Import… adds a preset from a JSON file to My presets. The file is checked: options by the "
              "launcher's parser, servers and rules by sandbox-ai; anything that looks like a secret is refused. "
              "You can also drop the file onto the board.",
              "Importieren… fügt eine Vorlage aus einer JSON-Datei zu Meine Vorlagen hinzu. Die Datei wird geprüft: "
              "Optionen vom Parser des Launchers, Server und Regeln von sandbox-ai; alles, was wie ein Geheimnis "
              "aussieht, wird abgelehnt. Sie können die Datei auch auf das Board ziehen."),
             ("Import a preset file someone gave you.",
              "Importieren Sie eine Vorlagen-Datei, die Sie bekommen haben."), "preset-mine"),
        task("board", "view", ("Edit", "Bearbeiten"),
             ("A preset is edited on the board: create a board from it, change it, then save the board as a preset "
              "under the same title. The new one replaces the old one.",
              "Eine Vorlage wird auf dem Board bearbeitet: Legen Sie daraus ein Board an, ändern Sie es und "
              "speichern Sie das Board unter demselben Titel als Vorlage. Die neue ersetzt die alte."),
             ("Create a board from your preset, add a part, save it under the same title.",
              "Legen Sie ein Board aus Ihrer Vorlage an, fügen Sie ein Teil hinzu, speichern Sie es unter demselben"
              " Titel.")),
        task("board", "gallery_button", ("Export", "Exportieren"),
             ("Export… writes the selected preset to a JSON file to pass on; it is checked once more so nothing "
              "secret leaves.",
              "Exportieren… schreibt die gewählte Vorlage in eine JSON-Datei zum Weitergeben; sie wird noch einmal "
              "geprüft, damit nichts Geheimes hinausgeht."),
             ("Export one of yours.", "Exportieren Sie eine Ihrer eigenen.")),
        task("board", "gallery_button", ("Delete", "Löschen"),
             ("Delete removes the selected preset, after asking; only your own can be deleted.",
              "Löschen entfernt die gewählte Vorlage nach Rückfrage; nur Ihre eigenen lassen sich löschen."),
             ("Delete a preset you no longer need.", "Löschen Sie eine Vorlage, die Sie nicht mehr brauchen.")),
        task("board", "gallery_button", ("sandbox-ai's presets", "Die Vorlagen von sandbox-ai"),
             ("The section sandbox-ai's presets lists the launcher's own presets (sandbox-ai presets list); on "
              "the command line a start uses one with --preset NAME.",
              "Der Abschnitt mit den Vorlagen von sandbox-ai zeigt die eigenen Vorlagen des Launchers (sandbox-ai "
              "presets list); auf der Befehlszeile nutzt ein Start eine mit --preset NAME."),
             ("Look at one of them.", "Sehen Sie sich eine davon an.")),
    )),
    TaskTour("operator", Text("Operator mode: one window for one sandbox", "Operator-Modus: ein Fenster für eine "
                                                                           "Sandbox"),
             Text("One running sandbox in a window of its own: its agents, shell, browser, files, network and "
                  "questions in panes you arrange, its kill switch always in view.",
                  "Eine laufende Sandbox in einem eigenen Fenster: ihre Agenten, Shell, Browser, Dateien, Netzwerk und "
                  "Fragen in Bereichen, die Sie anordnen, ihr Kill-Switch immer im Blick."), (
        task("sandboxes", "table", ("Choose the sandbox", "Die Sandbox wählen"),
             ("Every start that runs is a row here. The operator window is for one of them.",
              "Jeder laufende Start ist hier eine Zeile. Das Operator-Fenster ist für einen davon."),
             ("Select a running session.", "Wählen Sie eine laufende Sitzung."), "page:sandboxes"),
        task("sandboxes", "operator_button", ("Operator mode", "Operator-Modus"),
             ("Opens the window of the sandbox selected (also in a start's right click, a terminal tab's menu, the "
              "Board's agent part and the tray). One window per sandbox; several at once, one per monitor.",
              "Öffnet das Fenster der gewählten Sandbox (auch im Kontextmenü eines Starts, im Menü eines "
              "Terminal-Tabs, am Agenten-Teil des Boards und im Infobereich). Ein Fenster pro Sandbox; mehrere zugleich, "
              "eines pro Monitor."),
             ("Press Operator mode.", "Drücken Sie Operator-Modus.")),
        task("sandboxes", None, ("Its strip and its left bar", "Seine Leiste oben und links"),
             ("The strip at the top always shows its questions, Layout, Security mode, its Kill switch and the "
              "Emergency stop. The left bar folds: Agents, Files, Network, Approvals, Browser, Security, Resources, "
              "Monitoring, Session & evidence - each opens a pane or acts for this sandbox alone.",
              "Die Leiste oben zeigt immer ihre Fragen, Anordnung, Sicherheitsmodus, ihren Kill-Switch und den Notaus. "
              "Die Leiste links klappt auf: Agenten, Dateien, Netzwerk, Freigaben, Browser, Sicherheit, Ressourcen, "
              "Monitoring, Sitzung & Belege - jeder Abschnitt öffnet einen Bereich oder handelt nur für diese "
              "Sandbox."),
             ("Open the Network section and look at what it may reach.",
              "Öffnen Sie den Abschnitt Netzwerk und sehen Sie, was sie erreichen darf.")),
        task("sandboxes", None, ("Panes and layouts", "Bereiche und Anordnungen"),
             ("Drag a pane by its title: onto another to tab them, to an edge to split, out of the window to float it. "
              "Layout has four ready ones; what you arrange is kept for this sandbox.",
              "Ziehen Sie einen Bereich an seinem Titel: auf einen anderen, um sie als Tabs zu stapeln, an einen Rand, "
              "um zu teilen, aus dem Fenster hinaus, um ihn zu lösen. Anordnung hat vier fertige; was Sie anordnen, "
              "wird für diese Sandbox gemerkt."),
             ("Choose Layout › Analysis: Agent + Files + Network.",
              "Wählen Sie Anordnung › Analyse: Agent + Dateien + Netzwerk.")),
        task("sandboxes", None, ("Agents and their tasks", "Agenten und ihre Aufgaben"),
             ("Each agent of the sandbox has a pane with a task field: typed into the lead's terminal, a companion's "
              "one-shot run, a member's task on the team's task board. Add agent… adds one live into this sandbox (it "
              "must be in the image) or as a helper beside it.",
              "Jeder Agent der Sandbox hat einen Bereich mit einem Aufgabenfeld: in das Terminal der Leitung getippt, "
              "als Einmal-Lauf eines Begleiters, als Aufgabe eines Mitglieds auf dem Aufgaben-Board. Agent hinzufügen… "
              "bringt einen live in diese Sandbox (er muss im Image sein) oder als Helfer daneben."),
             ("Send a short task to all agents.", "Senden Sie eine kurze Aufgabe an alle Agenten.")),
        task("sandboxes", None, ("By keyboard", "Mit der Tastatur"),
             ("At first the agent's terminal has the keyboard. Alt+Q (macOS: Control+Q) goes to its questions - Enter "
              "allows once, Delete denies - and back once none waits; Ctrl+Tab goes from pane to pane; F1 its Help.",
              "Zuerst hat das Terminal des Agenten die Tastatur. Alt+Q (macOS: Control+Q) führt zu ihren Fragen - "
              "Eingabe erlaubt einmal, Entf lehnt ab - und zurück, sobald keine mehr wartet; Strg+Tab geht von "
              "Bereich zu Bereich; F1 ihre Hilfe."),
             ("Press Alt+Q in its window.", "Drücken Sie Alt+Q in ihrem Fenster.")),
    )),
    TaskTour("help-and-tips", Text("The Help area and the (?) buttons", "Die Hilfe und die (?)-Schaltflächen"),
             Text("Where every explanation is: the (?) next to each area and part, the Help page with every topic "
                  "and the tours.",
                  "Wo jede Erklärung ist: das (?) neben jedem Bereich und Teil, die Seite Hilfe mit jedem Thema "
                  "und die Touren."), (
        task("board", "view", ("A (?) everywhere", "Überall ein (?)"),
             ("Each page, area and board part has a small (?). It says what the thing is, what it is for, what "
              "happens when you use it, and the command-line option behind it.",
              "Jede Seite, jeder Bereich und jedes Teil des Boards hat ein kleines (?). Es sagt, was das Ding ist, "
              "wozu es dient, was passiert, wenn Sie es benutzen, und welche Option der Befehlszeile dahintersteht."),
             ("Click the (?) in the corner of the board, or the one in a part's title band.",
              "Klicken Sie das (?) in der Ecke des Boards oder das im Titelband eines Teils."), "tip-opened"),
        task("help", "index", ("More in Help", "Mehr in der Hilfe"),
             ("More in Help in an explanation opens this page at the matching section.",
              "Mehr in der Hilfe in einer Erklärung öffnet diese Seite beim passenden Abschnitt."),
             ("Pick a section on the left.", "Wählen Sie links einen Abschnitt."), "page:help"),
        task("help", "search", ("Search", "Suchen"),
             ("Type words: sections with all of them remain, in any language of the help.",
              "Geben Sie Wörter ein: Abschnitte mit allen bleiben übrig, in jeder Sprache der Hilfe."),
             ("Search for canary.", "Suchen Sie nach canary."), "help-search"),
        task("help", "language", ("Language", "Sprache"),
             ("The help follows the app's language; switch it here at any time.",
              "Die Hilfe folgt der Sprache der App; wechseln Sie sie hier jederzeit."),
             ("Read a section in another language.", "Lesen Sie einen Abschnitt in einer anderen Sprache.")),
        task("help", "tours", ("Tours", "Touren"),
             ("Start any tour from here; F1 starts the tour of the page you are on.",
              "Starten Sie hier jede Tour; F1 startet die Tour der Seite, auf der Sie sind."),
             ("Start the tour of your own board.", "Starten Sie die Tour zum eigenen Board.")),
    )),
)}


def task_tour(ident):
    """The TaskTour IDENT (KeyError for an unknown one)."""
    return TASK_TOURS[ident]


def control(page, target):
    """The name of PAGE's control TARGET as the tours call it (Text): its step in the page's tour, else the first
    step of a task tour that points at it; None for a control no tour names. The Help's screenshots number and name
    the controls by this, and its "Show me" outlines the same attribute as the tours: one definition for both."""
    for one in AREA_TOURS.get(page, ()):
        if one.target == target:
            return one.title
    for tour in TASK_TOURS.values():
        for one in tour.steps:
            if one.page == page and one.target == target:
                return one.title
    return None

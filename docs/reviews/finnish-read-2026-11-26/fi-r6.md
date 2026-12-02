# Finnish read of the Help, chunks help-03 and help-04 (reader fi-r6, 2026-11-26)

Every entry under the markers `# == help-03 ==` and `# == help-04 ==` of
`projects/sandbox-ai-app/sandbox_ai_app/lang/fi_help.py` read one by one, in full to its last word, against its English
(the key) and the matching German line of the same section (`i18n_catalog.entries("help")`); every quoted page, tab,
button, menu, setting and part name looked up in `lang/fi.py` (and `fi_labels.py`, the code where a text alone did not
say what the screen shows), key names against Qt's own Finnish (`qtbase_fi`: `QKeySequence.toString(NativeText)`).

| Chunk | Read | Changed |
|---|---|---|
| help-03 | 329 of 329 | 58 |
| help-04 | 334 of 334 | 70 |

Kinds of fault (170 changes in 128 entries): term 30, quoted name 25, typo 22 (the comma before "ennen kuin", "kumpi",
a decimal point for a comma), key names 22, quotation marks 20 (straight "…" → ”…”, outside `code`), meaning 19,
grammar 18, style 12, kept 2.

Patterns:
- Quoted labels still in their old wording (the app's table changed): "Anna käynnissä olevalle hiekkalaatikolle…"
  (5 quotes → Anna hiekkalaatikolle…), "Lataa katalogit uudelleen", "MCP-työkalujen kiinnitykset", "Asenna
  työkalupakkien laajennukset", "Agenttien kirjautumiset" (3), "Työkansion tarkastus" (3, the section title too),
  "Kopioi polku hiekkalaatikossa"; app texts quoted in English or in another form: "bridged with PEER" (the app says
  "yhdistetty: PEER"), "NAME on HOST" (NAME isännällä HOST), "name (copy)" (nimi (kopio)), the traffic light's words
  ("varmennettu agenteissa …"), "12,3 GiB / 250 GiB vapaana", "ready in N s" (sandbox-ai's own English output, kept),
  the backend value "both" (the chooser shows it untranslated), the heading "Sen ollessa käynnissä" (the icon group).
- Key names as Qt's Finnish shows them: Shift → Vaihto (19), Backspace → Askelpalautin, Alt+Up/Down → Alt+Ylänuoli /
  Alt+Alanuoli, Tab → Sarkain (Ctrl+Sarkain, the hex editor's Tab). Insert stays Insert (as lang/fi.py writes it; Qt
  says Ins), Delete and Escape as the English.
- Terms: "takes" (a level, a server's setting, an argument) = tukee (hyväksyy, ottaa: 5); a chooser on screen =
  valinta, a picker dialog = valintaikkuna (valitsin: 7); "keeps running" = pysyy käynnissä (jatkaa käyntiään: 3);
  keep a key = säilyttää; Expert view = Asiantuntijanäkymä (no hyphen: 4); idle TTL = joutoajan TTL; name lookup =
  nimihaku; verdict = arvio, as "team startin arvio" (tuomio: 2); "on HOST" = isännällä; the traffic light =
  liikennevalo, as the app's texts (valo: 2); "with other members" = eri jäsenet (muut jäsenet reads "the other members": 3).
- Re-keyed lines of the English read (en-g): all read to the end with care; changed among them: the Team part's line
  ("sillä on eri jäsenet"), the Sessions line ("Tiloineen", "agentin kirjautuminen siellä", a comma), the Workspace
  review title, "Activity › MCP tool pins", the Hosts page's Update lines (right), the Apply-the-model-profile line (right),
  the hidden-text kits line (right), the OpenHands and Letta "both ways" lines (right).

The five worst (before → after):

- help-03 "New from preset… … with a host of sandbox-ai hosts it asks where": "sandbox-ai hosts -isännän ollessa
  valittuna se kysyy" (while such a host is selected) → "jos sandbox-ai hosts -isäntiä on, se kysyy" (when there is one).
- help-04 "Compacting transcripts compresses the agents' conversation files older than the days given": "annettua
  päivämäärää vanhemmat" (older than the given date) → "jotka ovat annettua päivien määrää vanhempia".
- help-04 "Clear the findings below the board.": "Tyhjennä löydökset Boardin alta." (empty them out from under the
  board) → "Korjaa Boardin alla olevat löydökset."
- help-03 "Preparing the start, each step numbered and timed": "numeroituna ja ajastettuna" (scheduled) → "numeroituna
  ja kestoineen".
- help-04 "When: away … sends only while neither this app nor the web interface watches the questions": "kun tämä
  sovellus tai verkkokäyttöliittymä ei seuraa" (when either one does not) → "kun kysymyksiä ei seuraa tämä sovellus
  eikä verkkokäyttöliittymä".

## Found outside my chunks (not changed)

- help-01/help-02 (fi-r5's chunks): the five `--…-enable FEATURE` lines say "Boardilla se on Agenttiosan valitsin";
  help-04's three say "Agentti-osan" (a part's name uninflected + "-osa", as Tiimi-osa, Palvelu-osa, Laitteet-osa).
  One spelling either way.
- lang/fi.py "Apply the model profile (its settings under yours)" vs the Help's quote "Käytä malliprofiilia": a partial
  quote of the label, as en-e decided for English; fine.

## Glossary: proposals

| Term | Proposal | Why |
|---|---|---|
| keys (the row) | add Tab = Sarkain, Up/Down = Ylänuoli/Alanuoli (with Shift = Vaihto, Backspace = Askelpalautin, Space = Välilyönti); Insert: "Insert" as fi.py writes it, though Qt shows "Ins" (and "Del" for Delete) | the readers of the app and of the Help changed them text by text; the row still says "Ctrl, Shift, Enter, Delete" |
| escaped (control characters) | a word: "näkyviksi muutetut" (or keep the loan "escapattu", which the Help uses 6 times) | "escapattuina" is developer slang next to otherwise plain Finnish; decide once |
| verdict (the launcher's) | arvio | "team startin arvio" in the app, "tuomio" was in the Help twice |
| wins over (your value, the command line, a variable) | ohittaa / on etusijalla; the app's label "your value wins" = "sinun arvosi voittaa" could become "arvosi ohittaa" | "voittaa" reads as a game; changed where nothing quotes the label, kept beside the label's quote |
| takes (an argument, a value a field accepts) | tukee | extends fi-r1/fi-r4's note on levels and options |

## English texts that are wrong or unclear

| Key (60) | Why |
|---|---|
| - Models: whatever the agents use - a login, `--api-key`, Ope… | "(`cairn-local-llm`, Local LLMs)" names the category by its title, "(`cairn-pentest-board`, security)" by its id: the screen says "Security analysis" |
| - What it does on its own: its agents act without asking (it… | the same: "(`artex-pentest`, security)" |
| Clear the findings below the board. / … Empty the findings before you apply. | "clear"/"empty" means "resolve" (German "Beheben"): "Empty" reads as deleting the list |
| The page is read every second, also while the window is clos… | "Choose once while you are unsure.": "once" is the answer (Allow once / once); quote or capitalise it |
| - With the keyboard alone: on the board the arrow keys choose… | "Enter opens its properties with the keyboard in them": "with the focus in them" says it |

## Changes

Before/after give the changed part of the line (Help paragraphs are long; the key is the whole English line). A quoted label written with straight quotes in the Before column now stands in ”…”.

| Chunk | Key (60) | Before | After | Why |
|---|---|---|---|---|
| help-03 | The Board page starts one agent in one sandbox. It shows th… | Asiantuntija-näkymän | Asiantuntijanäkymän | term |
| help-03 | - Profile with Load and Save as profile… keeps a whole star… | Board kysyy ennen kuin | Board kysyy, ennen kuin | typo |
| help-03 | - The agent part asks whether the agent shows its model's t… | vain mitä sen tyyppinen palvelin hyväksyy | vain mitä sen tyyppinen palvelin tukee | term |
| help-03 | New from preset… opens the preset gallery of the board's ho… | sandbox-ai hosts -isännän ollessa valittuna se kysyy | jos sandbox-ai hosts -isäntiä on, se kysyy | meaning |
| help-03 | New from preset… opens the preset gallery of the board's ho… | Hylkää pudottaa ne | Hylkää poistaa ne | style |
| help-03 | New from preset… opens the preset gallery of the board's ho… | Tyhjennä löydökset ennen kuin | Tyhjennä löydökset, ennen kuin | typo |
| help-03 | Details below the answers says for the selected question wh… | (Ctrl, Shift) | (Ctrl, Vaihto) | key names |
| help-03 | - Ctrl-b d detaches from a session: it keeps running, and A… | se jatkaa käyntiään | se pysyy käynnissä | term |
| help-03 | - Closing the tab of a running session asks: Close tab (the… | (istunto jatkaa) | (istunto pysyy käynnissä) | term |
| help-03 | - What a start needs that takes minutes (an image variant b… | numeroituna ja ajastettuna | numeroituna ja kestoineen | meaning |
| help-03 | - What a start needs that takes minutes (an image variant b… | edistymispalkkina ennen kuin | edistymispalkkina, ennen kuin | typo |
| help-03 | - What a start needs that takes minutes (an image variant b… | (valmis N s:ssa) | (ready in N s) | kept |
| help-03 | - Paste: Ctrl+Shift+V (Cmd+V), Shift+Insert, a middle click… | Ctrl+Shift+V (Cmd+V), Shift+Insert | Ctrl+Vaihto+V (Cmd+V), Vaihto+Insert | key names |
| help-03 | Credentials › Agent logins › Log in… | Agenttien kirjautumiset | Agenttikirjautumiset | quoted name |
| help-03 | - Two panes, as in a two-pane file manager: a sandbox's fol… | (nuoli; Backspace, Alt+Up) | (nuoli; Askelpalautin, Alt+Ylänuoli) | key names |
| help-03 | - Two panes, as in a two-pane file manager: a sandbox's fol… | Enter tai Backspace) | Enter tai Askelpalautin) | key names |
| help-03 | - Two panes, as in a two-pane file manager: a sandbox's fol… | Ctrl- tai Shift-näppäimellä | Ctrl- tai Vaihto-näppäimellä | key names |
| help-03 | - Recent, the arrow at the end of the path field (or Alt+Do… | (tai Alt+Down siinä) | (tai Alt+Alanuoli siinä) | key names |
| help-03 | - Recent, the arrow at the end of the path field (or Alt+Do… | ("12,3 GiB vapaana / 250 GiB") | ("12,3 GiB / 250 GiB vapaana") | quoted name |
| help-03 | - A double click (or Enter) on a file opens it in the app's… | Tab vaihtaa saraketta | Sarkain vaihtaa saraketta | key names |
| help-03 | - Add… registers one: name, kind, URL (the server's root), … | sinulta kysytään ennen kuin | sinulta kysytään, ennen kuin | typo |
| help-03 | - Advanced settings… are the server's defaults for every st… | LM Studion idle TTL | LM Studion joutoajan TTL | term |
| help-03 | - Advanced settings… are the server's defaults for every st… | vain mitä sen tyyppinen palvelin hyväksyy | vain mitä sen tyyppinen palvelin tukee | term |
| help-03 | - Advanced settings… are the server's defaults for every st… | Boardin arvot voittavat sen käynnistyksessä | Boardin arvot ovat etusijalla sen käynnistyksessä | style |
| help-03 | Every list of an LLM server's models shows how far sandbox-… | Malli-valinta ja sen valitsin Board-sivun Board- ja Asiantuntija-näkymässä | Malli-valinta ja sen valintaikkuna Board-sivun Board- ja Asiantuntijanäkymässä | term |
| help-03 | A model's colour is its best measured agent's; where an age… | sen agentin oma valo tulee ensin | sen agentin oma liikennevalo tulee ensin | term |
| help-03 | A model's colour is its best measured agent's; where an age… | ("varmennettu: OpenCode, Claude Code; ei toimi: Codex") | ("varmennettu agenteissa OpenCode, Claude Code; ei toimi agenteissa Codex") | quoted name |
| help-03 | A model's colour is its best measured agent's; where an age… | (LLM-palvelimet-sivu, valitsin) tai napsauta sen valoa | (LLM-palvelimet-sivu, valintaikkuna) tai napsauta sen liikennevaloa | term |
| help-03 | - Start a team… asks for a name, the lead, the members (any… | tiimi, jolla on muut jäsenet, hylätään | tiimi, jolla on eri jäsenet, hylätään | meaning |
| help-03 | - Start a team… asks for a name, the lead, the members (any… | Jäsenkohtaisesti (lisäasetus) ottaa myös kunkin jäsenen roolin (lisätään sen ensimmäiseen kehotteeseen) ja sen oman mallin, LLM-palvelimen ja tilan tiimin asetusten sijaan. | Jäsenkohtaisesti (lisäasetus) -kohdassa annetaan myös kunkin jäsenen rooli (lisätään sen ensimmäiseen kehotteeseen) ja sen oma malli, LLM-palvelin ja tila tiimin asetusten sijaan. | style |
| help-03 | - Talk to the lead attaches to the lead's session in a term… | asettaa tehtävän yhdelle jäsenelle tehtävätaululle sinulta. | lisää tehtävätaululle sinulta tehtävän yhdelle jäsenelle. | style |
| help-03 | Open Agent logins, select the agent, press Log in…. | Avaa Agenttien kirjautumiset, | Avaa Agenttikirjautumiset, | quoted name |
| help-03 | Select the secret, press Give to a running sandbox…. | Anna käynnissä olevalle hiekkalaatikolle…. | Anna hiekkalaatikolle…. | quoted name |
| help-03 | - The list on the left holds the sections, grouped into the… | kielellä), jäävät. | kielellä), jäävät näkyviin. | style |
| help-03 | - The log window at the bottom of every page (folded at fir… | Ctrl+Shift+L | Ctrl+Vaihto+L | key names |
| help-03 | - sandbox-ai: the checkout to use (`SANDBOX_AI_HOME` wins w… | (`SANDBOX_AI_HOME` voittaa, kun se on asetettu) | (`SANDBOX_AI_HOME` on etusijalla, kun se on asetettu) | style |
| help-03 | - The button with the film beside the (?) at the top right … | Shift+F2 | Vaihto+F2 | key names |
| help-03 | Credentials › Agent logins › Sign in to a cloud subscriptio… | Agenttien kirjautumiset | Agenttikirjautumiset | quoted name |
| help-03 | - sandbox-ai records every tree a sandbox could write; a pa… | agentti on voinut istuttaa sen, et sinä valinnut sitä. | agentti on voinut istuttaa sen, etkä sinä ole valinnut sitä. | grammar |
| help-03 | Tasks (`-p`, `codex exec`, `opencode run`, a start without … | katso ennen kuin jatkat | katso, ennen kuin jatkat | typo |
| help-03 | Every start has a name; a session keeps running when its te… | istunto jatkaa käyntiään | istunto pysyy käynnissä | term |
| help-03 | The network settings decide where connections may go, not w… | täällä sallitun isännän pyynnöistä sääntöjoukko voi silti kysyä tai hylätä ne | sääntöjoukko voi silti kysyä täällä sallitun isännän pyynnöistä tai hylätä ne | grammar |
| help-03 | Package downloads are checked against known malware and the… | niiden ikää vasten ennen kuin | niiden ikää vasten, ennen kuin | typo |
| help-03 | Activity › tab Workspace review. | Työkansion tarkastus | Työkansion tarkistus | quoted name |
| help-03 | - Nobody has reviewed these images: each is marked UNCHECKE… | kukin merkitään TARKISTAMATON, kun se lisätään, | kukin merkitään merkinnällä TARKISTAMATON, kun se lisätään, | grammar |
| help-03 | The agent decides what a server does: a fetch or browser se… | lähettää mitä tahansa agentti pyytää. | lähettää kaiken, mitä agentti pyytää. | grammar |
| help-03 | - **The emulator as a service:** `android-emulator` runs be… | (noin 2.7 GB) | (noin 2,7 GB) | typo |
| help-03 | - **The image variant instead:** `sandbox-ai images recipe … | Noin 4.1 GB ladattavaa | Noin 4,1 GB ladattavaa | typo |
| help-03 | - **The image variant instead:** `sandbox-ai images recipe … | Pohja ottaa sen arvoilla variant=android-dev ja tyhjä sdk. | Pohja käyttää sitä arvoilla variant=android-dev ja tyhjä sdk. | meaning |
| help-03 | The MCP server **axross** gives an agent axross's file tool… | tiedostotyökalut: luettele, lue, etsi, greppaa ja laske tiiviste omasta kansiostasi | tiedostotyökalut: luetella, lukea, etsiä, greppata ja laskea tiivisteitä omasta kansiostasi | grammar |
| help-03 | The MCP server **axross** gives an agent axross's file tool… | (silloin jokainen työkalu ottaa `backend='profile:NAME'`) | (silloin jokainen työkalu tukee argumenttia `backend='profile:NAME'`) | term |
| help-03 | The agent images are small: no Go, no Rust, no JDK. A toolc… | Työkaluketju on kääntäjä tai tulkki paketinhallintoineen, säilytetään isännän varastossa ja liitetään vain luku -tilassa hiekkalaatikkoon polkuun `/opt/toolchains/NAME`, sen komennot agentin PATHissa. | Työkaluketju on kääntäjä tai tulkki paketinhallintoineen; se säilytetään isännän varastossa ja liitetään vain luku -tilassa hiekkalaatikkoon polkuun `/opt/toolchains/NAME`, ja sen komennot ovat agentin PATHissa. | grammar |
| help-03 | A VPN or Tor decides the way out, not what is allowed: host… | sääntöjoukko voi yhä kysyä niille meneviä pyyntöjä tai hylätä ne | sääntöjoukko voi yhä kysyä niille menevistä pyynnöistä tai hylätä ne | grammar |
| help-03 | No login of its own. `--with` and `--helper` work in both d… | (tällainen käynnistys hylätään, myös nanobotilla `--with`) | (tällainen käynnistys hylätään, myös kun nanobot on mukana valitsimella `--with`) | meaning |
| help-03 | - Its own agent and its own HOMEs: OpenCode 1 and 2 share t… | OpenCode 1:n kirjautumista ei oteta käyttöön | OpenCode 1:n kirjautumista ei siirretä | meaning |
| help-03 | Every agent can be started with a model of its provider (`-… | mitä tasoja kukin niistä hyväksyy | mitä tasoja kukin niistä tukee | term |
| help-03 | - What Cairn does on its own: once a project is active it h… | jokainen tehtävä kuluttaa malliesi käyttöä | jokainen tehtävä kuluttaa malliesi käyttökiintiötä | meaning |
| help-03 | - Its console: on this computer's 127.0.0.1 (8787, `--artex… | joka asetetaan ennen kuin ARTEX | joka asetetaan, ennen kuin ARTEX | typo |
| help-03 | - A team of that name there is handled as a start handles a… | ilman päätettä, muilla jäsenillä tai jäsenen puuttuessa | ilman päätettä, eri jäsenillä tai jäsenen puuttuessa | meaning |
| help-03 | - watch: an observer sees the peer's activity, a summary of… | ja hälyttää sinulle. | ja hälyttää sinut. | grammar |
| help-03 | The launcher watches a sandbox's memory and steps in before… | puuttuu asiaan ennen kuin | puuttuu asiaan, ennen kuin | typo |
| help-03 | - Two panes, as in a two-pane file manager: a sandbox's fol… | Vasemman ruudun valitsin luettelee | Vasemman ruudun valinta luettelee | term |
| help-03 | Away from the computer, a sandbox's question or a canary's … | (valitsin taulukon yläpuolella) | (valinta taulukon yläpuolella) | term |
| help-03 | A schedule starts an agent on a timetable or when a reposit… | (valitsin luettelon yläpuolella) | (valinta luettelon yläpuolella) | term |
| help-03 | The private files are encrypted with a primary password, as… | `sandbox-ai secrets unlock` pitää avaimen muistissa 8 tuntia | `sandbox-ai secrets unlock` säilyttää avaimen muistissa 8 tuntia | term |
| help-03 | Every kind updates itself from the release's files on GitHu… | kukin käynnistetään kerran ennen kuin se korvaa vanhan | kukin käynnistetään kerran, ennen kuin se korvaa vanhan | typo |
| help-03 | - Rename… gives a start another name (its run id stays, and… | "ei vielä" | ”ei vielä” | typo (quotation marks) |
| help-03 | - Recent, the arrow at the end of the path field (or Alt+Do… | "12,3 GiB / 250 GiB vapaana" | ”12,3 GiB / 250 GiB vapaana” | typo (quotation marks) |
| help-03 | - SSH… shows a remote system in its pane: one of sandbox-ai… | "." ".." "Agentin tiedostot" | ”.” ”..” ”Agentin tiedostot” | typo (quotation marks) |
| help-03 | - Check (the servers selected) and Check all start each ser… | "ended before it answered" | ”ended before it answered” | typo (quotation marks) |
| help-03 | A model's colour is its best measured agent's; where an age… | "varmennettu agenteissa OpenCode, Claude Code; ei toimi agenteissa Codex" "ei vielä dataa" | ”varmennettu agenteissa OpenCode, Claude Code; ei toimi agenteissa Codex” ”ei vielä dataa” | typo (quotation marks) |
| help-03 | Terminal tabs show a web view (Chromium). Its sandbox needs… | "Käytä verkkonäkymiä ilman Chromiumin hiekkalaatikkoa" | ”Käytä verkkonäkymiä ilman Chromiumin hiekkalaatikkoa” | typo (quotation marks) |
| help-03 | - Kits: importing from your agents (Kits & plugins › This m… | "Myös osat, joissa on piilotettua tekstiä tai joita ei ole vielä tarkistettu kokonaan" | ”Myös osat, joissa on piilotettua tekstiä tai joita ei ole vielä tarkistettu kokonaan” | typo (quotation marks) |
| help-03 | - Every session ends after 120 turns (`model.maxSessionTurn… | "Agentti ilman hyväksyntäkyselyjä" | ”Agentti ilman hyväksyntäkyselyjä” | typo (quotation marks) |
| help-03 | Across hosts (HOST:NAME, a host of `sandbox-ai hosts`): eac… | "yhdistetään uudelleen" | ”yhdistetään uudelleen” | typo (quotation marks) |
| help-04 | - With the keyboard alone: on the board the arrow keys choo… | Enter avaa sen ominaisuudet näppäimistö niissä (OK tai Peruuta palauttaa sen Boardille) | Enter avaa sen ominaisuudet ja vie näppäimistön niihin (OK tai Peruuta palauttaa sen Boardille) | grammar |
| help-04 | - With the keyboard alone: on the board the arrow keys choo… | saavat vapaan paikan sarakkeestaan, eivät koskaan toisen osan päältä. | saavat vapaan paikan sarakkeestaan eivätkä koskaan joudu toisen osan päälle. | grammar |
| help-04 | - A Team part makes the board a team (sandbox-ai team): its… | (se on käynnissä, sillä on muut jäsenet, jäsen puuttuu) | (se on käynnissä, sillä on eri jäsenet, jäsen puuttuu) | meaning |
| help-04 | - What the start needs and is not there yet is said on its … | tuomion yläpuolella oleva paneeli | arvion yläpuolella oleva paneeli | term |
| help-04 | - What the start needs and is not there yet is said on its … | Agentin vaihtaminen pudottaa sen, minkä vain edellinen agentti hyväksyi | Agentin vaihtaminen poistaa sen, mitä vain edellinen agentti tuki | term |
| help-04 | Clear the findings below the board. | Tyhjennä löydökset Boardin alta. | Korjaa Boardin alla olevat löydökset. | meaning |
| help-04 | - Session: Attach (in a window), Attach in the app, Shell, … | sen kirjautuminen agenttiin, samanniminen istunto siellä | agentin kirjautuminen siellä, samanniminen istunto siellä | meaning |
| help-04 | - Session: Attach (in a window), Attach in the app, Shell, … | tarkistettuna siellä ennen kuin mitään säilytetään | tarkistettuna siellä, ennen kuin mitään säilytetään | typo |
| help-04 | ## While it runs: network, folders, servers, skills | ## Ajon aikana: verkko, kansiot, palvelimet, taidot | ## Sen ollessa käynnissä: verkko, kansiot, palvelimet, taidot | quoted name |
| help-04 | - Kill switch cuts the network of the selected sandboxes at… | (Ctrl+Shift+X) | (Ctrl+Vaihto+X) | key names |
| help-04 | - Bridges lists the session bridges of this machine (`sandb… | Tila-sarake sanoo "bridged with PEER" | Tila-sarake sanoo "yhdistetty: PEER" | quoted name |
| help-04 | - Bridges lists the session bridges of this machine (`sandb… | files vain luku tai kirjoitettavana kansiovalitsimella | files vain luku tai kirjoitettavana kansion valintaikkunalla | term |
| help-04 | - Bridges lists the session bridges of this machine (`sandb… | valintaikkuna kertoo kumpi) | valintaikkuna kertoo, kumpi) | typo |
| help-04 | - Timed out: nobody answered in time. The request failed (t… | vastaamatta seuraava yritys odottaa taas samaa kysymystä | jos siihen ei vastata, seuraava yritys odottaa taas samaa kysymystä | grammar |
| help-04 | - Compacting transcripts compresses the agents' conversatio… | pakkaa agenttien annettua päivämäärää vanhemmat keskustelutiedostot | pakkaa agenttien keskustelutiedostot, jotka ovat annettua päivien määrää vanhempia, | meaning |
| help-04 | - Compacting transcripts compresses the agents' conversatio… | luetaan takaisin ja verrataan ennen kuin | luetaan takaisin ja verrataan, ennen kuin | typo |
| help-04 | The page has two tabs: Questions - what is asked now - and … | Se avautuu Kysymyksiin; | Se avautuu Kysymykset-välilehteen; | quoted name |
| help-04 | The tab Inspection is about one sandbox: the active tab's (… | koskee yhtä hiekkalaatikkoa: aktiivisen välilehden (näytetty päätevälilehti tai istunto tai välilehden projektin uusin ajo), toinen valittuna kohdassa Hiekkalaatikko, tai kaikkia. | koskee yhtä hiekkalaatikkoa: aktiivisen välilehden hiekkalaatikkoa (näytetty päätevälilehti tai istunto tai välilehden projektin uusin ajo), toista kohdassa Hiekkalaatikko valittua tai kaikkia. | grammar |
| help-04 | The tab Inspection is about one sandbox: the active tab's (… | luetellaan muodossa NAME on HOST: | luetellaan muodossa NAME isännällä HOST: | quoted name |
| help-04 | - Copy: Ctrl+Shift+C (Cmd+C on macOS), Ctrl+Insert, or Copy… | Ctrl+Shift+C | Ctrl+Vaihto+C | key names |
| help-04 | - The agent's login before a start: when the start's host h… | kun käynnistyksen isännällä ei ole kirjautumista sen agenttiin (tai --with-agenttiin) | kun käynnistyksen isännällä ei ole sen agentin (tai --with-agentin) kirjautumista | meaning |
| help-04 | Copy: Ctrl+Shift+C (Cmd+C on macOS). | Ctrl+Shift+C | Ctrl+Vaihto+C | key names |
| help-04 | Paste: Ctrl+Shift+V (Cmd+V) or a middle click. | Ctrl+Shift+V | Ctrl+Vaihto+V | key names |
| help-04 | - The Workspace review tab lists what each run changed in f… | Työkansion tarkastus -välilehti | Työkansion tarkistus -välilehti | quoted name |
| help-04 | - The Workspace review tab lists what each run changed in f… | Tiedostokohtaisesti: Säilytä kirjaa, että muutos on haluttu; | Tiedostokohtaisesti: Säilytä merkitsee muutoksen halutuksi; | meaning |
| help-04 | - Either pane can list somewhere else: its chooser offers T… | sen valitsin tarjoaa Tämä kone | sen valinta tarjoaa Tämä kone | term |
| help-04 | - Drag and drop: drag what is selected into the other pane … | pudotus kopioi, Shift-näppäimen kanssa siirtää | pudotus kopioi, Vaihto-näppäimen kanssa siirtää | key names |
| help-04 | - Drag and drop: drag what is selected into the other pane … | ruudun valitsimen päälle pudotettaessa | ruudun valinnan päälle pudotettaessa | term |
| help-04 | - The editor's buttons: Save (Ctrl+S), Reload and Cancel - … | (Shift+Enter, Shift+F3) | (Vaihto+Enter, Vaihto+F3) | key names |
| help-04 | - The context menu (a right click, the menu key or Shift+F1… | valikkonäppäin tai Shift+F10) | valikkonäppäin tai Vaihto+F10) | key names |
| help-04 | - The context menu (a right click, the menu key or Shift+F1… | (Ctrl+Shift+C: suhteessa | (Ctrl+Vaihto+C: suhteessa | key names |
| help-04 | - The context menu (a right click, the menu key or Shift+F1… | Kopioi polku hiekkalaatikossa (kuten agentti | Kopioi hiekkalaatikon sisäinen polku (kuten agentti | quoted name |
| help-04 | Symbolic links are shown with their target and never follow… | lue ne ennen kuin käytät | lue ne, ennen kuin käytät | typo |
| help-04 | - A kit declares plugins, the plugin store holds them: addi… | Asenna työkalupakkien laajennukset (ylhäällä | Asenna pakkien laajennukset (ylhäällä | quoted name |
| help-04 | - Give to a running sandbox… gives the selected kit - or th… | - Anna käynnissä olevalle hiekkalaatikolle… antaa | - Anna hiekkalaatikolle… antaa | quoted name |
| help-04 | - The context menu (a right click, the menu key or Shift+F1… | kopio nimetään "name (copy)") | kopio nimetään "nimi (kopio)") | quoted name |
| help-04 | - Catalog servers are audited and pinned by digest. Add… as… | Lataa katalogit uudelleen lukee ne uudelleen | Päivitä katalogit lukee ne uudelleen | quoted name |
| help-04 | - Secrets travel by name only. For one this host lacks, Kee… | säilytä salaisuus täällä ennen kuin palvelin | säilytä salaisuus täällä, ennen kuin palvelin | typo |
| help-04 | Variables: Properties… lists those the server's catalog ent… | määritelmään säilytetystä arvosta | määritelmässä säilytetystä arvosta | grammar |
| help-04 | Variables: Properties… lists those the server's catalog ent… | tarkistetaan ennen kuin mitään käynnistyy | tarkistetaan, ennen kuin mitään käynnistyy | typo |
| help-04 | - the sampling (temperature, top P, top K, repeat penalty: … | (temperature, top P, top K, repeat penalty: | (lämpötila, top P, top K, toistorangaistus: | term |
| help-04 | For every model of your own sandbox-ai also gives OpenCode'… | Jokaiselle omalle mallillesi sandbox-ai myös antaa | Jokaiselle omalle mallillesi sandbox-ai antaa myös | style |
| help-04 | Many MCP tools on a small model: in the research Gemma 4 12… | ja Asiantuntija-näkymässä mallin alla | ja Asiantuntijanäkymässä mallin alla | term |
| help-04 | Credentials keeps what sandboxes may log in with. A value k… | myös Anna käynnissä olevalle hiekkalaatikolle…, joka | myös Anna hiekkalaatikolle…, joka | quoted name |
| help-04 | - Secrets: API keys and tokens by name, kept for good in yo… | Salaisuuden valikko (tai Anna käynnissä olevalle hiekkalaatikolle…) | Salaisuuden valikko (tai Anna hiekkalaatikolle…) | quoted name |
| help-04 | - Secrets: API keys and tokens by name, kept for good in yo… | ei ole valittu, Anna käynnissä olevalle hiekkalaatikolle… antaa | ei ole valittu, Anna hiekkalaatikolle… antaa | quoted name |
| help-04 | - Host check (sandbox-ai doctor): choose the backend (podma… | (podman, bwrap tai molemmat) | (podman, bwrap tai both) | kept |
| help-04 | The gallery offers ready boards to start from. Open it with… | Hae ruudulla; | Hae hakukentällä; | term |
| help-04 | - Appearance: theme, language, the help that sets up each n… | sivujen ja valintaikkunoiden infotekstit | sivujen ja valintaikkunoiden tietotekstit | term |
| help-04 | File › Browser (Ctrl+Shift+O), type the address. | (Ctrl+Shift+O) | (Ctrl+Vaihto+O) | key names |
| help-04 | - Keys: at first the agent's terminal has the keyboard. Alt… | Ctrl+Tab ja Ctrl+Shift+Tab siirtyvät | Ctrl+Sarkain ja Ctrl+Vaihto+Sarkain siirtyvät | key names |
| help-04 | - You decide what a sandbox gets: a workspace or mount that… | (sen varoitus Boardin tuomiossa, | (sen varoitus Boardin arviossa, | term |
| help-04 | Every start of an agent has a name: what `--name` gives, el… | tai oletus-`name_style` `project` nimeää | tai oletuksissa `name_style` `project` nimeää | grammar |
| help-04 | When a start begins, sandbox-ai takes a checkpoint of its w… | ja se valmistuu ennen kuin agentti | ja se valmistuu, ennen kuin agentti | typo |
| help-04 | Memory… (Sessions page: a start's buttons and right-click m… | valintaikkuna kertoo kumpi, Mikä kopio valitsee. | valintaikkuna kertoo, kumpi; Mikä kopio valitsee sen. | typo |
| help-04 | In the web interface, Session files… also searches them, wh… | Istuntotiedostot… myös hakee niistä siellä | Istuntotiedostot… hakee niistä myös siellä | style |
| help-04 | File › Emergency stop (Ctrl+Shift+X). | (Ctrl+Shift+X) | (Ctrl+Vaihto+X) | key names |
| help-04 | With the proxy on, a sandbox asks you instead of failing si… | Se kysyy yhteydestä tai nimikyselystä, jota | Se kysyy yhteydestä tai nimihausta, jota | term |
| help-04 | - In `high`, content from any host but the provider taints … | sisältö mistä tahansa muusta isännästä kuin palveluntarjoajalta | sisältö miltä tahansa muulta isännältä kuin palveluntarjoajalta | grammar |
| help-04 | - Start with `--preset NAME --preset-value KEY=VALUE`. The … | Komentorivi voittaa pohjan; | Komentorivi ohittaa pohjan; | style |
| help-04 | In the app, the ruleset files field (the Approvals and rule… | Asiantuntija-näkymän sääntöjoukkotiedosto) | Asiantuntijanäkymän Sääntöjoukkotiedosto) | quoted name |
| help-04 | Hidden text, pinned tools, the workspace review | työkansion tarkastus | työkansion tarkistus | quoted name |
| help-04 | - MCP tool definitions are pinned per project: a new or cha… | (Toiminta › MCP-työkalujen kiinnitykset) | (Toiminta › MCP-kiinnitykset) | quoted name |
| help-04 | - Files to hide: `--hide GLOB` (the Approvals and rules par… | Board-sivun agentilta piilotetut tiedostot, | Board-sivun Agentilta piilotetut tiedostot, | quoted name |
| help-04 | - One of sandbox-ai's own may bring what its service starts… | erikseen ennen kuin se rakennetaan | erikseen, ennen kuin se rakennetaan | typo |
| help-04 | An Android app is taken apart in the sandbox and watched wh… | kansion rakennettaville ja valinnaisesti | kansion rakennettaville tiedostoille ja valinnaisesti | style |
| help-04 | - **Google's licence** (developer.android.com/studio/terms)… | ei koskaan kohdalla "Korjaa kaikki" | ei koskaan toiminnolla "Korjaa kaikki" | grammar |
| help-04 | `sandbox-ai devices add` and `remove` change the devices of… | (uudelleenkäynnistys ottaa sen) | (uudelleenkäynnistys ottaa sen käyttöön) | meaning |
| help-04 | - Who drives it: `--browser-control human` (the default) - … | sinä ja agentti: mihin tahansa kirjaudut siellä, agentti voi käyttää. | sinä ja agentti: agentti voi käyttää kaikkea, mihin kirjaudut siellä. | grammar |
| help-04 | Claude Code speaks only the Anthropic Messages API, so a ge… | kaikki muu tarvitsee valitsimen `llm add --insecure-http` | kaikki muu tarvitsee komennon `llm add --insecure-http` | term |
| help-04 | - sandbox-ai sets its pins as variables, which win over eve… | muuttujina, jotka voittavat jokaisen Goosen tiedoston | muuttujina, jotka ohittavat jokaisen Goosen tiedoston | style |
| help-04 | - sandbox-ai sets its pins as variables, which win over eve… | (se kysyy ennen kuin muuttaa jotain; | (se kysyy, ennen kuin muuttaa jotain; | typo |
| help-04 | - Its model: OpenCode Zen on opencode.ai (open as for OpenC… | jokaisen projektin tiedoston yläpuolelle. | kaikkien projektin tiedostojen yläpuolelle. | meaning |
| help-04 | Podman only; on macOS no browser comes along (its live view… | macOS:ssä selainta ei tule mukana | macOS:ssä selain ei tule mukaan | grammar |
| help-04 | - What it does on its own: its agents act without asking (i… | sen agentit toimivat kysymättä (sen suunnittelu); | sen agentit toimivat kysymättä (se on suunniteltu niin); | style |
| help-04 | In the app, a folder or file for something on a host (the B… | valitaan sen isännän kansioista: valitsin luettelee ne | valitaan sen isännän kansioista: valintaikkuna luettelee ne | term |
| help-04 | In the app, a folder or file for something on a host (the B… | kysyy ennen kuin luottaa | kysyy, ennen kuin luottaa | typo |
| help-04 | In the app, a folder or file for something on a host (the B… | Ctrl+Shift+N) | Ctrl+Vaihto+N) | key names |
| help-04 | In the app, a folder or file for something on a host (the B… | (Ylös Alt+Up, Koti Alt+Home, Päivitä Ctrl+R) | (Ylös Alt+Ylänuoli, Koti Alt+Home, Päivitä Ctrl+R) | key names |
| help-04 | Budgets: --budget USD for one start (also "budget" in your … | puhelinkanavat, jotka ottavat budget-tapahtuman | puhelinkanavat, jotka vastaanottavat budget-tapahtuman | meaning |
| help-04 | - Sent by the host the sandboxes run on (its launcher, a se… | se ei koskaan pysäytä ajoa. | se ei koskaan viivytä ajoa. | meaning |
| help-04 | - When: away (the default) sends only while neither this ap… | lähettää vain, kun tämä sovellus tai verkkokäyttöliittymä ei seuraa kysymyksiä; | lähettää vain, kun kysymyksiä ei seuraa tämä sovellus eikä verkkokäyttöliittymä; | meaning |
| help-04 | - What: the agent with its start options (as on the Board p… | tai pohja tai sille isännälle säilytetty Board. | tai pohja tai sillä isännällä säilytetty Board. | term |
| help-04 | - The extension editor has tabs for Debian packages, npm pa… | ja Containerfile-katkelmalle syntaksikorostuksineen | ja Containerfile-fragmentille syntaksikorostuksineen | quoted name |
| help-04 | - Bridges lists the session bridges of this machine (`sandb… | "yhdistetty: PEER" | ”yhdistetty: PEER” | typo (quotation marks) |
| help-04 | Cost says what each run's model requests cost so far (`sand… | "subscription" | ”subscription” | typo (quotation marks) |
| help-04 | - The context menu (a right click, the menu key or Shift+F1… | "nimi (kopio)" | ”nimi (kopio)” | typo (quotation marks) |
| help-04 | Variables: Properties… lists those the server's catalog ent… | "Tallenna palvelimen oletuksiksi…" | ”Tallenna palvelimen oletuksiksi…” | typo (quotation marks) |
| help-04 | For every model of your own sandbox-ai also gives OpenCode'… | "rejected" | ”rejected” | typo (quotation marks) |
| help-04 | Everything you set yourself wins: the server's parameters (… | "sinun arvosi voittaa" "Käytä malliprofiilia" | ”sinun arvosi voittaa” ”Käytä malliprofiilia” | typo (quotation marks) |
| help-04 | Many MCP tools on a small model: in the research Gemma 4 12… | "ei vielä tiedossa" "noin" | ”ei vielä tiedossa” ”noin” | typo (quotation marks) |
| help-04 | Nothing in the window is of another sandbox: the file manag… | "päivitä se" | ”päivitä se” | typo (quotation marks) |
| help-04 | - The hidden-text checker finds Unicode tag characters that… | "ignore previous instructions" "without telling the user" | ”ignore previous instructions” ”without telling the user” | typo (quotation marks) |
| help-04 | - **Google's licence** (developer.android.com/studio/terms)… | "Korjaa kaikki" | ”Korjaa kaikki” | typo (quotation marks) |
| help-04 | Budgets: --budget USD for one start (also "budget" in your … | "budget" | ”budget” | typo (quotation marks) |

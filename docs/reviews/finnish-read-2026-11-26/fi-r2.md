# Finnish read of the app's texts, chunks app-06 to app-10 (reader fi-r2, 2026-11-26)

Every entry under the markers `# == app-06 ==` … `# == app-10 ==` of `projects/sandbox-ai-app/sandbox_ai_app/lang/fi.py`
read one by one against its English and German (the code looked up where the text alone did not say where it is shown).

| Chunk | Read | Changed |
|---|---|---|
| app-06 | 407 of 407 | 29 |
| app-07 | 386 of 386 | 19 |
| app-08 | 424 of 424 | 21 |
| app-09 | 412 of 412 | 20 |
| app-10 | 410 of 410 | 17 |

Kinds of fault (106 changes): term 33, style 21, meaning 13, grammar 13, typo 8 (the comma before "ennen kuin",
"miten", "miksi", "minne"), key names 8, quoted name 6, layout (shortened) 4.

Patterns: "keep" (a secret, a key, a value, a CA) said with tallentaa where the buttons say Säilytä (15); "päätteen
välilehti" where the glossary says päätevälilehti (10); Shift written in texts where Qt's own menus say Vaihto, and
Backspace/Up where they say Askelpalautin/Ylänuoli (8); a host case with -ssa/-ään ("jossa se käynnistetään",
"asentaa isäntiin", "rekisteröity tähän isäntään"); "takes" (a level) = tuntea/ottaa where fi-r1 settled on tukee;
"käynnin aikana" for "while it runs" (3).

The five worst (before → after):

- "Tried by" (Approvals, a column): Yrittäjä (an entrepreneur) → Yrittänyt.
- "my-kit" (placeholder of the kit name field): oma-työkalupakki → oma-pakki. A kit name is `[A-Za-z0-9][A-Za-z0-9_.-]`
  (sandbox/kits.py KIT_NAME): the example with ö is one sandbox-ai refuses.
- "Tags" (the registry browser's image tags and the model picker's column): Ominaisuudet (that is Properties) → Tagit.
- "More" (Images page, the variants' menu button; the Expert view's last option group): Lisää (reads as Add, beside the
  Add… buttons) → Muut; its tooltip "More for variants: …" → "Muut muunnelmien toiminnot: …".
- "Check every server of the host shown (sandbox-ai mcp check --all)": "jokaisen näytetyn isännän palvelimen" (the
  server of every host shown) → "näytetyn isännän jokaisen palvelimen".

Re-keyed entries (the English read's log en-b): all 48 of these chunks read with special care; changed among them:
"Sandboxes from:" (already Kenen hiekkalaatikot:, kept), "A server named {name} is registered on this host already…"
(tähän isäntään → tällä isännällä), "The newest release published on {source}…" (kept), "Whose parameters…" (kept),
"Bridge waits kept from the app's last start…" (pudotettiin → hylättiin), "A publish login cannot be given…" (the
shortened button Anna hiekkalaatikolle…). The others read right.

Checked over all five chunks besides the reading: no "tallennetaan salaisuudeksi" left, no "Anna käynnissä olevalle
hiekkalaatikolle…", "Lataa katalogit uudelleen", "MCP-työkalujen kiinnitykset" or "Välityspalvelin ja tietosuoja";
every "valitsin" is a command-line option; "taulu" only in tehtävätaulu (and taulukko); no "Shift" or "Backspace" left;
every plural dict has the partitive after the number in its other form.

Not changed on purpose: "Omia levykuviasi ei voitu lukea ({host})" (two texts, app-06 and app-07): their {host} is
"tämä kone" on this machine (board_view.host_words, board_view line 8042), so "isännällä {host}" would read
"isännällä tämä kone" - the glossary's parentheses rule. fi-r1 changed the same pattern in app-02 ("Your images on
{host} could not be read (sandbox-ai images list), so the services' images are not checked: {error}" →
"Omia levykuviasi isännällä {host} …"), filled by ui.py line 1970 with tr("this computer"): it now reads "Omia
levykuviasi isännällä tämä kone ei voitu lukea" locally - to be put back in parentheses (not in my chunks).

## Texts shortened for their place (docs/reviews/l10n-layout-2026-11-26.md)

| # | Key | Before | After | Chunk |
|---|---|---|---|---|
| 1 | Kits, memory, plugins | Työkalupakit, muisti, laajennukset | Pakit, muisti, laajennukset | app-10 |
| 2 | Install the kits' plugins | Asenna työkalupakkien laajennukset | Asenna pakkien laajennukset | app-08 |
| 6 | Replace existing files | Korvaa olemassa olevat tiedostot | Korvaa nykyiset tiedostot | app-09 |
| 8 | Agent logins (Credentials' tab) | Agenttien kirjautumiset | Agenttikirjautumiset | app-08 |
| 11 | The folder above (Backspace, Alt+Up) | Yläkansio (Backspace, Alt+Up) | Yläkansio (Askelpalautin, Alt+Ylänuoli) | app-06 |
| 10 | the Shift texts of these chunks | Shift | Vaihto (Ctrl+Vaihto+A, Ctrl+Vaihto+Enter twice, Vaihto+F4, "Ctrl, Vaihto useille", "Vaihto-näppäimellä: siirrä") | 06, 07, 08 |

Also: "Play (Space)" = Toista (Välilyönti), as Qt names the key. Inside these chunks the texts that quote them follow:
"Replace existing files?" (app-07: Korvataanko nykyiset tiedostot?), "No central {agent} login is stored on this
host…" (app-06: Agenttikirjautumiset), "sandbox-ai kits add-plugin NAME@MARKETPLACE: the kit declares…" (app-09: Asenna
pakkien laajennukset).

Quotes of these labels outside my chunks (still the old text - for their readers or the lead):

- "Asenna työkalupakkien laajennukset": fi.py app-16 ("sandbox-ai kits add-plugin: every later start with the kit
  enables it; Install the kits' plugins downloads it"); fi_help.py "- Install the kits' plugins and Update installed
  plugins run …", "Press Install the kits' plugins.", "- A kit declares plugins, the plugin store holds them: …";
  fi_tips.py "A skill (a SKILL.md the agent reads …"; fi_tours.py "Every plugin marketplace of the host with its
  plugins …"; the web's copy of the button (sandbox/web/lang/fi.js, from i18n_web_from_app.py).
- "Agenttien kirjautumiset" (the tab): fi_help.py "File > Browser (Ctrl+Shift+O), the globe in the header and
  Credentials > Agent logins > Sign in…", "Credentials › Agent logins › Log in…", "Open Agent logins, select the
  agent, press Log in….", "Credentials › Agent logins › Sign in to a cloud subscription…."; the Help section "## Agent
  logins" is named after the tab (follow or keep). Not quotes: fi.py app-17 "Agent logins for sandboxes" (its own
  label: Agenttien kirjautumiset hiekkalaatikoille), fi_tips "Agent logins, secrets, Git and publish logins, …".
- "Korvaa olemassa olevat tiedostot": fi_help.py "- Replace existing files allows overwriting a file of the same name; …".
- "Työkalupakit, muisti, laajennukset": not quoted; fi_help.py's section title "Kits, memory, plugins and hooks" is a
  text of its own (may stay).
- "Yläkansio (Backspace)": fi.py app-20 "The folder above (Backspace)" → Yläkansio (Askelpalautin).
- "Lisää" for "More": quoted nowhere else in Finnish.

## Glossary: proposals

| Term | Proposal | Why |
|---|---|---|
| kit, in a tight label | note "Pakit / pakkien" as the short form of työkalupakki where the place is short (now two labels: Pakit, muisti, laajennukset; Asenna pakkien laajennukset - the layout review's proposals) | so a later pass does not lengthen them back; elsewhere työkalupakki stays |
| cancelled / revoked | cancelled = Peruutettu (cancel = Peruuta, the button), revoked = Peruttu (revoke = peru) | "Cancelled." and "Revoked." are both "Peruttu." today (app-12, app-10), and "Haku peruttu", "Peruttu: …" in these chunks: one word for two acts; not changed here (the app-wide texts are in other chunks) |
| More (a menu button, an option group) | Muut, never Lisää | Lisää is Add |
| takes (a level, a parameter, a setting a server accepts) | tukee | as fi-r1 decided for the levels; changed here in two texts |
| X's settings "under yours" / "over" | "omat asetuksesi ohittavat ne" / "ohittavat" | "omiesi alla", "päällä" read as places |

## English texts that are wrong or unclear

| Key | Why |
|---|---|
| Tags | one key for the registry browser's image tags (registry_browser.py) and the model picker's column (model_picker.py): German "Merkmale" fits only the models; the registry needs "Tags" - a `context|` would part them |
| not seen since | shown alone in a cell (trust_views.seen_text, a pin never seen again): "since" names nothing; "not seen since pinned" or "never seen" |
| Load the catalogs to see the variables its catalog entry takes. | names no control: the button is "Reload catalogs" |
| Your images on {host} could not be read … (three texts) | {host} is filled with tr("this computer") (board_view.host_words, ui.py line 1970): a language that inflects the host (fi "isännällä {host}") cannot say it; "on this computer" needs its own text, as the device-code window's "another host" (fi-r1) |

## Tests

After each chunk `scripts/i18n_coverage.py --check --language fi`: every area 100 %, no problem.
`tests/test_i18n_languages.py tests/test_i18n.py tests/test_explanations.py`: 69 passed.


## Changes

| Chunk | Key (60) | Before | After | Why |
|---|---|---|---|---|
| app-06 | Tick what to install. Each item runs its own command (build,… | Valitse asennettavat. Jokainen kohde ajaa oman komentonsa (build, mcp add, toolchain add) tarkistuksineen päätteen välilehdellä; tarjolla on vain allekirjoitettuja kohteita. | Valitse asennettavat. Jokainen kohde ajaa oman komentonsa (build, mcp add, toolchain add) tarkistuksineen päätevälilehdellä; tarjolla on vain allekirjoitettuja kohteita. | term |
| app-06 | hosts run needs the name of the host it starts on: sandbox-a… | hosts run tarvitsee sen isännän nimen, jossa se käynnistetään: sandbox-ai hosts run HOST -- AGENT [valitsimet] | hosts run tarvitsee sen isännän nimen, jolla se käynnistyy: sandbox-ai hosts run HOST -- AGENT [valitsimet] | grammar |
| app-06 | {path} is not in the workspace of the other session ({worksp… | {path} ei ole toisen istunnon työkansiossa ({workspace}): polku on suhteessa siihen | {path} ei ole toisen istunnon työkansiossa ({workspace}): polku on suhteellinen siihen nähden | style |
| app-06 | A server named {name} is registered on this host already: ti… | Palvelin nimeltä {name} on jo rekisteröity tähän isäntään: valitse alta ”Korvaa samanniminen LLM-palvelin” tai peruuta ja käytä luettelon Muokkaa…-toimintoa. | Palvelin nimeltä {name} on jo rekisteröity tällä isännällä: valitse alta ”Korvaa samanniminen LLM-palvelin” tai peruuta ja käytä luettelon Muokkaa…-toimintoa. | term |
| app-06 | what is loaded is not reported | ladattuja ei ilmoiteta | ladattuja malleja ei ilmoiteta | style |
| app-06 | Start {name} for {start} and restart {start} now? What runs … | Käynnistetäänkö {name} kohteelle {start} ja {start} nyt uudelleen? Siinä käynnissä oleva päättyy; agentti jatkaa keskusteluaan. | Käynnistetäänkö {name} käynnistykselle {start} ja käynnistetäänkö {start} nyt uudelleen? Siinä käynnissä oleva päättyy; agentti jatkaa keskusteluaan. | style |
| app-06 | Your secret {secret} is handed on by this preset ({option} {… | Tämä pohja välittää salaisuutesi {secret} eteenpäin ({option} {target}): sen kirjoittaja päätti minne. | Tämä pohja välittää salaisuutesi {secret} eteenpäin ({option} {target}): sen kirjoittaja päätti, minne. | typo |
| app-06 | A download is allowed at most for this run. To allow the pac… | Lataus sallitaan enintään tälle ajolle. Salliaksesi paketin projektin jokaisessa ajossa: {command} | Lataus sallitaan enintään tälle ajolle. Paketin salliminen projektin jokaisessa ajossa: {command} | style |
| app-06 | Trusted: {path}. The form starts in that folder; the launche… | Luotettu: {path}. Lomake käynnistyy siinä kansiossa; käynnistin soveltaa tiedoston valitsimet itse. | Luotettu: {path}. Lomake käynnistyy siinä kansiossa; käynnistin soveltaa tiedoston valitsimia itse. | grammar |
| app-06 | Copy the login or copy none: not both. | Kopioi kirjautuminen tai älä mitään: ei molempia. | Kopioi joko kirjautuminen tai ei mitään: ei molempia. | grammar |
| app-06 | typed here (kept as a secret) | kirjoitettu tähän (tallennetaan salaisuutena) | kirjoitettu tähän (säilytetään salaisuutena) | term |
| app-06 | The folder above (Backspace, Alt+Up) | Yläkansio (Backspace, Alt+Up) | Yläkansio (Askelpalautin, Alt+Ylänuoli) | kept (key name) |
| app-06 | If you did not make these changes, check them before it star… | Jos et tehnyt näitä muutoksia, tarkista ne ennen kuin se käynnistyy uudelleen ({command}). | Jos et tehnyt näitä muutoksia, tarkista ne, ennen kuin se käynnistyy uudelleen ({command}). | typo |
| app-06 | Start the web interface in a terminal tab; it runs as long a… | Käynnistä verkkokäyttöliittymä päätteen välilehdellä; se toimii niin kauan kuin pääte (sandbox-ai web serve) | Käynnistä verkkokäyttöliittymä päätevälilehdellä; se toimii niin kauan kuin pääte (sandbox-ai web serve) | term |
| app-06 | {name} was not added | {name} ei lisätty | {name} jäi lisäämättä | grammar |
| app-06 | Tried by | Yrittäjä | Yrittänyt | meaning |
| app-06 | Qt Multimedia has no media backend here (its FFmpeg plugin i… | Qt Multimedialla ei ole täällä mediataustaa (sen FFmpeg-laajennus puuttuu) | Qt Multimedialla ei ole täällä mediataustajärjestelmää (sen FFmpeg-laajennus puuttuu) | term |
| app-06 | Ollama unloads the model after this many seconds without a r… | Ollama poistaa mallin muistista näin monen sekunnin jälkeen ilman pyyntöä; tyhjä: se pysyy, kunnes se poistetaan | Ollama poistaa mallin muistista, kun pyyntöä ei ole tullut näin moneen sekuntiin; tyhjä: se pysyy, kunnes se poistetaan muistista | style |
| app-06 | Loaded on {name}: {count} | Ladattu palvelimeen {name}: {count} | Ladattu palvelimelle {name}: {count} | grammar |
| app-06 | Tags | Ominaisuudet | Tagit | meaning |
| app-06 | The start needs the secret {name}, which is not kept yet: ty… | Käynnistys tarvitsee salaisuuden {name}, jota ei ole vielä tallennettu: kirjoita sen arvo salasanakenttään ja tallenna se (sandbox-ai secrets set {name}; arvo menee komennon vakiosyötteeseen, eikä sitä koskaan näytetä tai kirjata lokiin), sitten Board tarkistetaan uudelleen | Käynnistys tarvitsee salaisuuden {name}, jota ei ole vielä säilytetty: kirjoita sen arvo salasanakenttään ja säilytä se (sandbox-ai secrets set {name}; arvo menee komennon vakiosyötteeseen, eikä sitä koskaan näytetä tai kirjata lokiin), sitten Board tarkistetaan uudelleen | term |
| app-06 | {path} on {host} is not trusted: the board shows it; Start a… | {path} isännällä {host} ei ole luotettu: Board näyttää sen; Käynnistä kysyy ennen kuin käynnistää sen siellä näytetyllä tavalla. | {path} isännällä {host} ei ole luotettu: Board näyttää sen; Käynnistä kysyy, ennen kuin käynnistää sen siellä näytetyllä tavalla. | typo |
| app-06 | No central {agent} login is stored on this host: sandbox-ai … | Tälle isännälle ei ole tallennettu keskitettyä {agent}-kirjautumista: sandbox-ai login {agent} (Tunnistetiedot-sivu, Agenttien kirjautumiset) tallentaa sellaisen | Tällä isännällä ei ole tallennettu keskitettyä {agent}-kirjautumista: sandbox-ai login {agent} (Tunnistetiedot-sivu, Agenttikirjautumiset) säilyttää sellaisen | quoted name |
| app-06 | A new folder in the folder listed ({shortcut}) | Uusi kansio luetteloituun kansioon ({shortcut}) | Uusi kansio näytettyyn kansioon ({shortcut}) | style |
| app-06 | --gpu cannot change while it runs: set it on the part and st… | --gpu ei voi muuttua käynnin aikana: aseta se osaan ja käynnistä uudelleen | --gpu ei voi muuttua ajon aikana: aseta se osaan ja käynnistä uudelleen | term |
| app-06 | Ctrl+Shift+A | Ctrl+Shift+A | Ctrl+Vaihto+A | kept (key name) |
| app-06 | Not searched: {error} | Ei haettu: {error} | Ei käyty läpi: {error} | meaning |
| app-06 | Its HOME with the agent's conversation, the project's agent … | Sen HOME agentin keskusteluineen, projektin agenttimuisti, palautuspisteet ja sen verkkohyväksynnät siirtyvät mukana ja tarkistetaan siellä ennen kuin mitään säilytetään; käynnissä oleva istunto keskeytyy tilannevedoksen ajaksi. Pois: vain sen määritys, käynnistetään siellä alusta (--config-only) | Sen HOME agentin keskusteluineen, projektin agenttimuisti, palautuspisteet ja sen verkkohyväksynnät siirtyvät mukana ja tarkistetaan siellä, ennen kuin mitään säilytetään; käynnissä oleva istunto keskeytyy tilannevedoksen ajaksi. Pois: vain sen määritys, käynnistetään siellä alusta (--config-only) | typo |
| app-06 | {agent} joins this sandbox now, in a terminal tab of its own… | {agent} liittyy nyt tähän hiekkalaatikkoon omalla päätteen välilehdellään. | {agent} liittyy nyt tähän hiekkalaatikkoon omalla päätevälilehdellään. | term |
| app-07 | The start as its command line: sandbox-ai AGENT [options] [-… | Käynnistys komentorivinä: sandbox-ai AGENT [valitsimet] [-- agentin argumentit]. Muokkaa tai liitä rivi tähän: kun se on luettavissa, yllä olevat kentät (ja Board) näyttävät sen; rivi, jota ei voi lukea, ei muuta mitään ja kertoo alla miksi. | Käynnistys komentorivinä: sandbox-ai AGENT [valitsimet] [-- agentin argumentit]. Muokkaa tai liitä rivi tähän: kun se on luettavissa, yllä olevat kentät (ja Board) näyttävät sen; rivi, jota ei voi lukea, ei muuta mitään ja kertoo alla, miksi. | typo |
| app-07 | Registered on this computer by name (another one needs them … | Rekisteröity tälle koneelle nimellä (toinenkin tarvitsee niitä): {names}. | Rekisteröity tällä koneella nimellä (toinenkin tarvitsee niitä): {names}. | term |
| app-07 | Keep this board where it belongs (Ctrl+S): in the preset of … | Tallenna tämä Board sinne, minne se kuuluu (Ctrl+S): omaan pohjaasi, josta se tehtiin, muuten projektinsa tiedostoon, muuten uudeksi omaksi pohjaksi | Säilytä tämä Board siellä, minne se kuuluu (Ctrl+S): omassa pohjassasi, josta se tehtiin, muuten projektinsa tiedostossa, muuten uutena omana pohjanasi | term |
| app-07 | the value (passed on standard input; a kept one is never rea… | arvo (välitetään vakiosyötteessä; tallennettua ei koskaan lueta takaisin) | arvo (välitetään vakiosyötteessä; säilytettyä ei koskaan lueta takaisin) | term |
| app-07 | Replace existing files? | Korvataanko olemassa olevat tiedostot? | Korvataanko nykyiset tiedostot? | quoted name |
| app-07 | Moving {count} item(s) to {target} through this machine… | one: Siirretään {count} kohde kohteeseen {target} tämän koneen kautta… / other: Siirretään {count} kohdetta kohteeseen {target} tämän koneen kautta… | one: Siirretään {count} kohde sijaintiin {target} tämän koneen kautta… / other: Siirretään {count} kohdetta sijaintiin {target} tämän koneen kautta… | style |
| app-07 | What belongs to the start above it: select the start itself … | Kuuluu yllä olevaan käynnistykseen: valitse itse käynnistys toimiaksesi sille. | Kuuluu yllä olevaan käynnistykseen: valitse itse käynnistys, kun haluat käsitellä sitä. | style |
| app-07 | Attach to {name} in a terminal tab (detach with Ctrl-b d: it… | Liitä istuntoon {name} päätteen välilehdellä (irrota Ctrl-b d: se jatkaa toimintaansa) | Liitä istuntoon {name} päätevälilehdellä (irrota Ctrl-b d: se jatkaa toimintaansa) | term |
| app-07 | my-kit | oma-työkalupakki | oma-pakki | meaning |
| app-07 | Restored the changes not applied when the app was last close… | Palautettu muutokset, joita ei otettu käyttöön, kun sovellus viimeksi suljettiin: Kumoa palaa projektin tiedostoon, Hylkää pudottaa ne. | Muutokset, joita ei ollut otettu käyttöön, kun sovellus viimeksi suljettiin, palautettiin: Kumoa palaa projektin tiedostoon, Hylkää hävittää ne. | grammar |
| app-07 |   {host}: the update runs in a terminal tab, where sudo asks… |   {host}: päivitys ajetaan päätteen välilehdellä, jossa sudo kysyy salasanaa |   {host}: päivitys ajetaan päätevälilehdellä, jossa sudo kysyy salasanaa | term |
| app-07 | A running sandbox cannot take a new MCP server while it runs… | Käynnissä oleva hiekkalaatikko ei voi ottaa uutta MCP-palvelinta käynnin aikana: sen agentti lukee palvelimensa käynnistyessään, ja palvelimen soketti liitetään käynnistyksessä. Palvelin säilyy käynnistyksen valitsimissa: ilman uudelleenkäynnistystä se on mukana seuraavasta käynnistyksestä alkaen. | Käynnissä oleva hiekkalaatikko ei voi ottaa uutta MCP-palvelinta kesken ajon: sen agentti lukee palvelimensa käynnistyessään, ja palvelimen soketti liitetään käynnistyksessä. Palvelin säilyy käynnistyksen valitsimissa: ilman uudelleenkäynnistystä se on mukana seuraavasta käynnistyksestä alkaen. | style |
| app-07 | This sandbox-ai cannot install on hosts yet: update it. | Tämä sandbox-ai ei vielä osaa asentaa isäntiin: päivitä se. | Tämä sandbox-ai ei vielä osaa asentaa isännille: päivitä se. | term |
| app-07 | {words} in {agents} | {words} kohteissa {agents} | {words} agenteissa {agents} | style |
| app-07 | What the agents on this machine set up themselves - skills, … | Mitä tämän koneen agentit ovat itse ottaneet käyttöön - taidot, komennot, aliagentit, muisti- ja ohjetiedostot; niiden koukut, laajennukset ja MCP-palvelimet vain näytetään. Valitse osia (Ctrl, Shift useille) tuodaksesi ne omaan työkalupakkiisi tai projektin muistiin. | Mitä tämän koneen agentit ovat itse ottaneet käyttöön - taidot, komennot, aliagentit, muisti- ja ohjetiedostot; niiden koukut, laajennukset ja MCP-palvelimet vain näytetään. Valitse osia (Ctrl, Vaihto useille) tuodaksesi ne omaan työkalupakkiisi tai projektin muistiin. | kept (key name) |
| app-07 | The secret {name} is kept on {host} now. | Salaisuus {name} on nyt tallennettu isännälle {host}. | Salaisuus {name} on nyt säilytetty isännällä {host}. | term |
| app-07 | Change the selected login: its server, its user, which secre… | Muuta valittua kirjautumista: sen palvelin, käyttäjä ja mikä salaisuus sisältää tokenin (sandbox-ai {command} edit); Korvaa arvo… ottaa uuden tokenin - tallennettua ei koskaan näytetä | Muuta valittua kirjautumista: sen palvelin, käyttäjä ja mikä salaisuus sisältää tokenin (sandbox-ai {command} edit); Korvaa arvo… ottaa uuden tokenin - säilytettyä ei koskaan näytetä | term |
| app-07 | Ctrl+Shift+Enter; Enter in the list | Ctrl+Shift+Enter; Enter luettelossa | Ctrl+Vaihto+Enter; Enter luettelossa | kept (key name) |
| app-07 | {how}: the start's workspace at {target} ({mode}) | {how}: käynnistyksen työkansio kohteessa {target} ({mode}) | {how}: käynnistyksen työkansio polussa {target} ({mode}) | style |
| app-08 | The app downloads no fonts: the reading fonts come with it; … | Sovellus ei lataa fontteja: lukufontit tulevat sen mukana; ei asennetuksi merkitty käyttöliittymä- tai tasalevyinen fontti kertoo, miten sen saa (osoita sitä luettelossa). Tästä lähtien avatut päätteen välilehdet käyttävät tasalevyistä fonttia. | Sovellus ei lataa fontteja: lukufontit tulevat sen mukana; ei asennetuksi merkitty käyttöliittymä- tai tasalevyinen fontti kertoo, miten sen saa (osoita sitä luettelossa). Tästä lähtien avatut päätevälilehdet käyttävät tasalevyistä fonttia. | term |
| app-08 | The key ({names}) kept in the secret store of {host} as well… | Avain ({names}) tallennetaan myös isännän {host} salaisuusvarastoon (SSH:n kautta, ei koskaan komentorivillä); isäntä, jolla on jo samanniminen salaisuus, käyttää omaansa | Avain ({names}) säilytetään myös isännän {host} salaisuusvarastossa (SSH:n kautta, ei koskaan komentorivillä); isäntä, jolla on jo samanniminen salaisuus, käyttää omaansa | term |
| app-08 | bridge {id}: {a} wrote {path} of {b} ({n} bytes, allowed by … | one: silta {id}: {a} kirjoitti tiedoston {path} kohteeseen {b} ({n} tavu, sinun sallimasi) / other: silta {id}: {a} kirjoitti tiedoston {path} kohteeseen {b} ({n} tavua, sinun sallimasi) | one: silta {id}: {a} kirjoitti istunnon {b} tiedostoon {path} ({n} tavu, sinun sallimasi) / other: silta {id}: {a} kirjoitti istunnon {b} tiedostoon {path} ({n} tavua, sinun sallimasi) | style |
| app-08 | A server of sandbox-ai mcp list there, or another agent as a… | Siellä olevan sandbox-ai mcp list -luettelon palvelin tai toinen agentti apulaisena (MCP-palvelin omassa hiekkalaatikossaan samalla päätyökansiolla) | Siellä olevan sandbox-ai mcp list -luettelon palvelin tai toinen agentti apulaisena (MCP-palvelin omassa hiekkalaatikossaan samassa päätyökansiossa) | grammar |
| app-08 | The configuration is a file with its absolute path. | Määritys on tiedosto absoluuttisella polullaan. | Määritys annetaan tiedostona absoluuttisella polulla. | style |
| app-08 | Terminal tabs draw with Chromium, whose own sandbox keeps a … | Päätteen välilehdet piirtää Chromium, jonka oma hiekkalaatikko pitää sen renderöijän viat erossa tiedostoistasi ja istunnostasi. Se tarvitsee vapaita käyttäjänimiavaruuksia, joita käynnissä olevat hiekkalaatikot kuluttavat. Päällä: välilehdet toimivat ilman suojaa, kun vapaita ei ole. Pois (oletus): sovellus avaa silloin pääteikkunan. Tulee voimaan sovelluksen uudelleenkäynnistyksen jälkeen. | Päätevälilehdet piirtää Chromium, jonka oma hiekkalaatikko pitää sen renderöijän viat erossa tiedostoistasi ja istunnostasi. Se tarvitsee vapaita käyttäjänimiavaruuksia, joita käynnissä olevat hiekkalaatikot kuluttavat. Päällä: välilehdet toimivat ilman suojaa, kun vapaita ei ole. Pois (oletus): sovellus avaa silloin pääteikkunan. Tulee voimaan sovelluksen uudelleenkäynnistyksen jälkeen. | term |
| app-08 | A mount is read-only (ro) or writable (rw). | Liitos on vain luku (ro) tai kirjoitettava (rw). | Liitos on vain luettava (ro) tai kirjoitettava (rw). | grammar |
| app-08 | TLS not inspected for {host} | TLS:ää ei tarkasteta isännälle {host} | Isännän {host} TLS-liikennettä ei tarkasteta | grammar |
| app-08 | Apply these limits to {run} now | Käytä nämä rajat ajoon {run} nyt | Ota nämä rajat nyt käyttöön ajossa {run} | style |
| app-08 | Install the kits' plugins | Asenna työkalupakkien laajennukset | Asenna pakkien laajennukset | layout |
| app-08 | A program in a terminal tab may put text on the clipboard (O… | Päätteen välilehden ohjelma saa kopioida tekstiä leikepöydälle (OSC 52) | Päätevälilehden ohjelma saa kopioida tekstiä leikepöydälle (OSC 52) | term |
| app-08 | Drop: copy {count} item(s) into {folder} (with Shift: move). | one: Pudota: kopioi {count} kohde kansioon {folder} (Shiftillä: siirrä). / other: Pudota: kopioi {count} kohdetta kansioon {folder} (Shiftillä: siirrä). | one: Pudota: kopioi {count} kohde kansioon {folder} (Vaihto-näppäimellä: siirrä). / other: Pudota: kopioi {count} kohdetta kansioon {folder} (Vaihto-näppäimellä: siirrä). | kept (key name) |
| app-08 | New file (Shift+F4) | Uusi tiedosto (Shift+F4) | Uusi tiedosto (Vaihto+F4) | kept (key name) |
| app-08 | Agent logins | Agenttien kirjautumiset | Agenttikirjautumiset | layout |
| app-08 | The agents' own logins (sandbox-ai login AGENT): kept once, … | Agenttien omat kirjautumiset (sandbox-ai login AGENT): tallennetaan kerran, ja jokainen sen agentin hiekkalaatikko käyttää niitä; ilman sitä hiekkalaatikko käyttää isännän kirjautumista. | Agenttien omat kirjautumiset (sandbox-ai login AGENT): säilytetään kerran, ja jokainen sen agentin hiekkalaatikko käyttää niitä; ilman sellaista hiekkalaatikko käyttää isännän kirjautumista. | term |
| app-08 | Trust exactly this content (see the details: the changes aga… | Luotetaanko juuri tähän sisältöön (katso tiedot: muutokset viimeksi luotettuun versioon ja koko tiedosto)? Käynnistin hylkää tiedoston, jos se muuttuu sen jälkeen. | Luotetaanko juuri tähän sisältöön (katso tiedot: muutokset verrattuna viimeksi luotettuun versioon ja koko tiedosto)? Käynnistin hylkää tiedoston, jos se muuttuu sen jälkeen. | meaning |
| app-08 | The server's defaults for every start (sandbox-ai llm set): … | Palvelimen oletukset jokaiselle käynnistykselle (sandbox-ai llm set): näytteistys, tulostetokenit, kontekstin pituus, mallin pitäminen ladattuna, LM Studion latausasetukset, silmukkavahti - vain mitä tämäntyyppinen palvelin ottaa - kaikille malleille tai alla valitulle | Palvelimen oletukset jokaiselle käynnistykselle (sandbox-ai llm set): näytteistys, tulostetokenit, kontekstin pituus, mallin pitäminen ladattuna, LM Studion latausasetukset, silmukkavahti - vain se, mitä tämäntyyppinen palvelin tukee - kaikille malleille tai alla valitulle | term |
| app-08 | Team: --effort {level} goes to every member, and {agents} ta… | Tiimi: --effort {level} menee jokaiselle jäsenelle, eivätkä {agents} tunne sellaista tasoa (niiden käynnistys hylätään). Palauta Agentti-osan päättelytaso agentin oletukseen tai valitse jäsenet, jotka tuntevat sen. | Tiimi: --effort {level} menee jokaiselle jäsenelle, eivätkä {agents} tue sellaista tasoa (niiden käynnistys hylätään). Palauta Agentti-osan päättelytaso agentin oletukseen tai valitse jäsenet, jotka tukevat sitä. | term |
| app-08 | Ctrl+Shift+Enter | Ctrl+Shift+Enter | Ctrl+Vaihto+Enter | kept (key name) |
| app-08 | {size} could be freed on {host}: Optimize… shows how. | Isännällä {host} voisi vapauttaa {size}: Optimoi… näyttää miten. | Isännällä {host} voisi vapauttaa {size}: Optimoi… näyttää, miten. | typo |
| app-08 | Do it now {place}? | Tehdäänkö nyt {place}? | Tehdäänkö se nyt {place}? | grammar |
| app-09 | Check every server of the host shown (sandbox-ai mcp check -… | Tarkistaa jokaisen näytetyn isännän palvelimen (sandbox-ai mcp check --all): yksi kerrallaan, kukin muutaman sekunnin | Tarkistaa näytetyn isännän jokaisen palvelimen (sandbox-ai mcp check --all): yksi kerrallaan, kukin muutaman sekunnin | meaning |
| app-09 | Add OS packages to {name} | Lisää järjestelmäpaketteja kohteeseen {name} | Lisää järjestelmäpaketteja levykuvaan {name} | style |
| app-09 | The bridge lines are a file with its absolute path (mode 060… | Siltarivit ovat tiedosto absoluuttisella polullaan (tila 0600). | Siltarivit annetaan tiedostona absoluuttisella polulla (tila 0600). | style |
| app-09 | Replace existing files | Korvaa olemassa olevat tiedostot | Korvaa nykyiset tiedostot | layout |
| app-09 | More | Lisää | Muut | meaning |
| app-09 | sandbox-ai kits add-plugin NAME@MARKETPLACE: the kit declare… | sandbox-ai kits add-plugin NAME@MARKETPLACE: työkalupakki ilmoittaa laajennuksen, sen hiekkalaatikot ottavat sen käyttöön. Mitään ei ladata: sen tekee Asenna työkalupakkien laajennukset. Valitse luettelosta: Kauppapaikat-välilehti. | sandbox-ai kits add-plugin NAME@MARKETPLACE: työkalupakki ilmoittaa laajennuksen, sen hiekkalaatikot ottavat sen käyttöön. Mitään ei ladata: sen tekee Asenna pakkien laajennukset. Valitse luettelosta: Kauppapaikat-välilehti. | quoted name |
| app-09 | Ask before the [x] of a part removes it | Kysy ennen kuin osan [x] poistaa sen | Kysy, ennen kuin osan [x] poistaa sen | typo |
| app-09 | Only the first {count} of {total} lines are rendered: more w… | one: Vain ensimmäiset {count} / {total} rivistä renderöidään: enempi hidastaisi ikkunaa ({why}). Teksti näyttää ne kaikki. / other: Vain ensimmäiset {count} / {total} rivistä renderöidään: enempi hidastaisi ikkunaa ({why}). Teksti näyttää ne kaikki. | one: Vain ensimmäiset {count} / {total} rivistä renderöidään: useampi rivi hidastaisi ikkunaa ({why}). Teksti näyttää ne kaikki. / other: Vain ensimmäiset {count} / {total} rivistä renderöidään: useampi rivi hidastaisi ikkunaa ({why}). Teksti näyttää ne kaikki. | grammar |
| app-09 | A typed key or password needs the name of the secret to keep… | Kirjoitettu avain tai salasana tarvitsee sen salaisuuden nimen, jona se tallennetaan. | Kirjoitettu avain tai salasana tarvitsee sen salaisuuden nimen, jona se säilytetään. | term |
| app-09 | A typed key needs the name of the secret to keep it as. | Kirjoitettu avain tarvitsee sen salaisuuden nimen, jona se tallennetaan. | Kirjoitettu avain tarvitsee sen salaisuuden nimen, jona se säilytetään. | term |
| app-09 | A secret {name} is kept already: the key typed replaces its … | Salaisuus {name} on jo tallennettu: kirjoitettu avain korvaa sen arvon kaikelle, mikä sen nimeää. Korvataanko? | Salaisuus {name} on jo säilytetty: kirjoitettu avain korvaa sen arvon kaikelle, mikä sen nimeää. Korvataanko? | term |
| app-09 | a folder on {host}, typed in | kansio isännällä {host}, kirjoitettu | kansio isännällä {host}, käsin kirjoitettu | style |
| app-09 | did not answer from the host: connection {failure}{detail} -… | ei vastannut isännästä: yhteys {failure}{detail} - hiekkalaatikko ei hylännyt sitä | ei vastannut, kun yritettiin isännältä: yhteys {failure}{detail} - hiekkalaatikko ei hylännyt sitä | meaning |
| app-09 | Apply the model profile (its settings under yours) | Käytä malliprofiilia (sen asetukset omiesi alla) | Käytä malliprofiilia (omat asetuksesi ohittavat sen asetukset) | meaning |
| app-09 | Questions and alarms to your phone while you are away (sandb… | Kysymykset ja hälytykset puhelimeesi, kun olet poissa (sandbox-ai notify): ntfy, Telegram, WhatsApp tai webhook. Lähettää isäntä, jossa hiekkalaatikot toimivat - ei koskaan hiekkalaatikon sisältä - ja tokenit ovat sen salaisuuksien niminä. | Kysymykset ja hälytykset puhelimeesi, kun olet poissa (sandbox-ai notify): ntfy, Telegram, WhatsApp tai webhook. Lähettää isäntä, jolla hiekkalaatikot toimivat - ei koskaan hiekkalaatikon sisältä - ja tokenit ovat sen salaisuuksien niminä. | grammar |
| app-09 | Give the plugin {what} to {start} now, while it runs? It is … | Annetaanko laajennus {what} käynnistykselle {start} nyt, sen ollessa käynnissä? Se asennetaan tarvittaessa laajennusvarastoon; sen koodi toimii agenttina, sen koukut vasta hyväksynnän jälkeen. | Annetaanko laajennus {what} käynnistykselle {start} nyt, sen ollessa käynnissä? Se asennetaan tarvittaessa laajennusvarastoon; sen koodi ajetaan agentin oikeuksin, sen koukut vasta hyväksynnän jälkeen. | meaning |
| app-09 | A publish login cannot be given to a sandbox that runs: its … | Julkaisukirjautumista ei voi antaa käynnissä olevalle hiekkalaatikolle: sen työkalujen muuttujat asetetaan käynnistyksessä, ja kysymykset ennen jokaista latausta ovat sen käynnistyksen sääntöjä. Käynnistä se uudelleen valitsimella --publish KIND (Istunnot › Jatka käyttäen…); pelkkä token ilman noita kysymyksiä: Salaisuudet-välilehden Anna käynnissä olevalle hiekkalaatikolle… (API-avaimena). | Julkaisukirjautumista ei voi antaa käynnissä olevalle hiekkalaatikolle: sen työkalujen muuttujat asetetaan käynnistyksessä, ja kysymykset ennen jokaista latausta ovat sen käynnistyksen sääntöjä. Käynnistä se uudelleen valitsimella --publish KIND (Istunnot › Jatka käyttäen…); pelkkä token ilman noita kysymyksiä: Salaisuudet-välilehden Anna hiekkalaatikolle… (API-avaimena). | quoted name |
| app-09 | For a sandbox on another host of sandbox-ai hosts: the secre… | Hiekkalaatikolle toisessa sandbox-ai hosts -isännässä: salaisuus lähetetään ensin sinne (kysytään ensin; sen arvo kulkee SSH:n kautta vakiosyötteessä tuon isännän salaisuusvarastoon, ei koskaan komentorivillä tai tiedostossa - sandbox-ai secrets send NAME HOST), sitten annetaan siellä | Hiekkalaatikolle toisella sandbox-ai hosts -isännällä: salaisuus lähetetään ensin sinne (kysytään ensin; sen arvo kulkee SSH:n kautta vakiosyötteessä tuon isännän salaisuusvarastoon, ei koskaan komentorivillä tai tiedostossa - sandbox-ai secrets send NAME HOST), sitten annetaan siellä | term |
| app-09 | Bridge waits kept from the app's last start could not be use… | Sovelluksen viime käynnistyksestä säilytetyt siltojen odotukset eivät olleet käytettävissä, ja ne pudotettiin: {list} | Sovelluksen viime käynnistyksestä säilytetyt siltojen odotukset eivät olleet käytettävissä, ja ne hylättiin: {list} | style |
| app-09 | {description}. sandbox-ai's own Containerfile ({template}): … | {description}. sandbox-ai:n oma Containerfile ({template}): rakennetaan isännällä {host}, kun käynnistys tarvitsee sitä (sinulta kysytään ensin; tuloste on välilehdellä Käynnistyksen valmistelu), sen FROM kiinnitetty tiivisteellä. TARKISTAMATON kuten omat levykuvasi. | {description}. sandbox-ai:n oma Containerfile ({template}): rakennetaan isännällä {host}, kun käynnistys tarvitsee sitä (sinulta kysytään ensin; tuloste on Käynnistyksen valmistelu -välilehdellä), sen FROM kiinnitetty tiivisteellä. TARKISTAMATON kuten omat levykuvasi. | quoted name |
| app-10 | bridge {id}: {a} read {path} of {b} ({n} bytes) | one: silta {id}: {a} luki tiedoston {path} kohteesta {b} ({n} tavu) / other: silta {id}: {a} luki tiedoston {path} kohteesta {b} ({n} tavua) | one: silta {id}: {a} luki istunnon {b} tiedoston {path} ({n} tavu) / other: silta {id}: {a} luki istunnon {b} tiedoston {path} ({n} tavua) | style |
| app-10 | the CA kept now | nyt tallennettu CA | nyt säilytetty CA | term |
| app-10 | A secret name (e.g. PYPI_TOKEN) is how sandbox-ai keeps a to… | Salaisuuden nimellä (esim. PYPI_TOKEN) sandbox-ai tallentaa tokenin: kirjautuminen vain nimeää sen, itse token pysyy sandbox-ai secretsissä. | Salaisuuden nimellä (esim. PYPI_TOKEN) sandbox-ai säilyttää tokenin: kirjautuminen vain nimeää sen, itse token pysyy sandbox-ai secretsissä. | term |
| app-10 | More for variants: make one from a recipe, see the extension… | Lisää muunnelmille: tee sellainen reseptistä, katso lisäkerrosten historia, anna sandbox-ai:n tarkistaa lisäkerros, poista lisäkerros | Muut muunnelmien toiminnot: tee sellainen reseptistä, katso lisäkerrosten historia, anna sandbox-ai:n tarkistaa lisäkerros, poista lisäkerros | quoted name |
| app-10 | To allow the package in every run of the project: {command} | Salliaksesi paketin projektin jokaisessa ajossa: {command} | Paketin salliminen projektin jokaisessa ajossa: {command} | style |
| app-10 | Kept in: {store} | Tallennettu: {store} | Säilytyspaikka: {store} | term |
| app-10 | Kits, memory, plugins | Työkalupakit, muisti, laajennukset | Pakit, muisti, laajennukset | layout |
| app-10 | A terminal tab of this window (Terminals), or your terminal … | Tämän ikkunan päätteen välilehti (Päätteet) tai pääteohjelmasi | Tämän ikkunan päätevälilehti (Päätteet) tai pääteohjelmasi | term |
| app-10 | LLM servers (sandbox-ai llm) the agents can use: start one w… | LLM-palvelimet (sandbox-ai llm), joita agentit voivat käyttää: käynnistä valitsimella --llm NAME. Avaimet pysyvät sandbox-ai:n salaisuuksina; yhteyksien välityspalvelin lisää ne matkalla, joten agentti näkee vain paikkamerkin. | LLM-palvelimet (sandbox-ai llm), joita agentit voivat käyttää: käynnistys käyttää yhtä niistä valitsimella --llm NAME. Avaimet pysyvät sandbox-ai:n salaisuuksina; yhteyksien välityspalvelin lisää ne matkalla, joten agentti näkee vain paikkamerkin. | meaning |
| app-10 | Play (Space) | Toista (välilyönti) | Toista (Välilyönti) | kept (key name) |
| app-10 | It sets (under your own values): | Se asettaa (omien arvojesi alle): | Se asettaa (omat arvosi ohittavat nämä): | meaning |
| app-10 | Turn the timer of this host off? No schedule starts by itsel… | Poistetaanko isännän ajastin käytöstä? Mikään ajastus ei käynnisty itsestään ennen kuin se on taas päällä. | Poistetaanko isännän ajastin käytöstä? Mikään ajastus ei käynnisty itsestään, ennen kuin se on taas päällä. | typo |
| app-10 | The secret is kept on that host first (asked next), then giv… | Salaisuus tallennetaan ensin tuolle isännälle (kysytään seuraavaksi), sitten annetaan siellä toimivalle hiekkalaatikolle. | Salaisuus säilytetään ensin tuolla isännällä (kysytään seuraavaksi), sitten annetaan siellä toimivalle hiekkalaatikolle. | term |
| app-10 | A start named {name} runs {place} in the foreground of anoth… | Käynnistys nimeltä {name} on käynnissä {place} toisen päätteen tai skriptin edustalla ({theirs}; tehtävä tai --no-tmux): sillä ei ole päätettä, johon liittyä. | Käynnistys nimeltä {name} on käynnissä {place} toisen päätteen tai skriptin etualalla ({theirs}; tehtävä tai --no-tmux): sillä ei ole päätettä, johon liittyä. | meaning |
| app-10 | Another agent for the selected running session now: in its s… | Toinen agentti valitulle käynnissä olevalle istunnolle nyt: sen hiekkalaatikossa (seuralainen, oma päätteen välilehti) tai apulaisena omassa hiekkalaatikossaan (sandbox-ai agents add) | Toinen agentti valitulle käynnissä olevalle istunnolle nyt: sen hiekkalaatikossa (seuralainen, oma päätevälilehti) tai apulaisena omassa hiekkalaatikossaan (sandbox-ai agents add) | term |
| app-10 | {agent} joins {start} only with a restart: the session is st… | {agent} liittyy käynnistykseen {start} vain uudelleenkäynnistyksellä: istunto pysäytetään ja käynnistetään uudelleen {agent} agenttinsa rinnalla (keskustelu jatkuu; tiimin levykuva rakennetaan, jos sitä ei ole). | {agent} liittyy käynnistykseen {start} vain uudelleenkäynnistyksellä: istunto pysäytetään ja käynnistetään uudelleen niin, että {agent} on sen agentin rinnalla (keskustelu jatkuu; tiimin levykuva rakennetaan, jos sitä ei ole). | grammar |
| app-10 | {start} cannot lead a team while it runs (paused, a member a… | {start} ei voi vetää tiimiä käynnin aikana (keskeytetty, jo jäsen tai vanhemman sandbox-ai:n käynnistämä). | {start} ei voi vetää tiimiä ollessaan käynnissä (keskeytetty, jo jäsen tai vanhemman sandbox-ai:n käynnistämä). | style |

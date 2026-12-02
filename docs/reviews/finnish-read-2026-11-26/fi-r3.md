# Finnish read of the app's texts, chunks app-11 to app-15 (reader fi-r3, 2026-11-26)

Every entry under the markers `# == app-11 ==` … `# == app-15 ==` of `projects/sandbox-ai-app/sandbox_ai_app/lang/fi.py`
read one by one against its English and German (the code looked up where the text alone did not say where it is shown).

| Chunk | Read | Changed |
|---|---|---|
| app-11 | 447 of 447 | 21 |
| app-12 | 411 of 411 | 19 |
| app-13 | 408 of 408 | 18 |
| app-14 | 356 of 356 | 17 |
| app-15 | 434 of 434 | 18 |

Kinds of fault (93 changes): meaning 25, grammar 25, style 12, term 9, key names 8, typo 6 (the comma before
"miten", "miksi", "ennen kuin"; a compound written apart), quoted name 5, kept 2 (the update mode's name off),
layout (shortened) 1.

Patterns: "jatkaa käynnissä" for "keeps running" (= pysyy käynnissä, 4); "käynnistin ei käynnisty" for "the launcher
refuses to start" (the launcher is not what starts: ei suostu käynnistämään, 2); Shift, Space, Down written where Qt's
own Finnish menus say Vaihto, Välilyönti, Alanuoli (8); a counted text whose one-form said "kutakin", "jokin niistä"
or kept the partitive (5); a fragment whose Finnish needs a case the filled-in value cannot take (`this machine`,
`this board`): put in parentheses (2); review = tarkistaa where two texts said tarkastaa (4, the tab Workspace review
says Työkansion tarkistus); build (noun) = koonti; option = valitsin, not valinta.

The five worst (before → after):

- "Only the starts of agents have a name to change": "Vain agenttien käynnistyksillä on muutettava nimi" (a name that
  must be changed) → "Vain agenttien käynnistysten nimen voi muuttaa."
- "The agent starts without the notes it kept for this project": "…muistiinpanoja, joita se piti tästä projektista"
  (the notes it liked this project with) → "…muistiinpanoja, jotka se on säilyttänyt tätä projektia varten."
- "Ask you about" (the bridge's row label): "Kysy sinulta" (imperative: ask yourself) → "Kysytään sinulta".
- "loaded first" (the LLM page's sort order): "ladataan ensin" (is loaded first) → "ladatut ensin".
- "Nothing could be freed." (the storage check): "Mitään ei voitu vapauttaa" (freeing failed) → "Vapautettavaa ei ole."

Re-keyed entries (the English read's logs): the 32 of these chunks read with special care; changed among them:
"android-dev: Android development (…building it accepts Google's Android SDK licence)" (the builder accepts, not the
building), "The session that reaches the other observes it and alerts you" (hälyttää sinut), "What could be freed…
Tick what to do and Apply selected…" (paina Käytä valitut…), "The sessions run on {a} and {b}…" (the hosts never
connect to each other = eivät muodosta yhteyttä toisiinsa). The others read right.

Checked over all five chunks besides the reading: no "tallennetaan salaisuudeksi", no "Anna käynnissä olevalle
hiekkalaatikolle…" quoted (one text fixed), no "Lataa katalogit uudelleen", "MCP-työkalujen kiinnitykset",
"Välityspalvelin ja tietosuoja", "ajoittain" (one fixed), Shift or Backspace left; "valitsin" only for options.
"Give to a running sandbox on {host}" (a menu entry of its own) keeps "Anna käynnissä olevalle hiekkalaatikolle
isännällä {host}": it is not the shortened button.

Text too long for its place (the layout review's app-12 entry): "Start at login, in the tray" (System page, a check
box, +97 px) = Kirjautuessa ilmoitusalueelle (was Käynnistä kirjautuessa, ilmoitusalueelle). No other Finnish text
quotes it (fi_help, fi_tips, fi_tours, fi_labels, fi.js searched); the dialog title "Start at login" is a key of its own.

## Quotes of changed labels outside my chunks (for their readers or the lead)

- "Workspace review" (Activity's tab) is now Työkansion tarkistus, as its tab key "Workspace review ({count})" (app-02)
  already said. Still "tarkastus" in fi_help.py: "Open the tab Workspace review.", "Activity › tab Workspace review.",
  "Hidden text, pinned tools, the workspace review" (a section title); sandbox/web/lang/fi.js "Workspace review"
  (shared: i18n_web_from_app.py brings it).
- "Set user ID" (file properties' special bit) is now Setuid; its siblings in the same row: "Set group ID" (app-02,
  "Aseta ryhmän ID" → Setgid) and "Sticky" (kept).
- "Live check failed on {date}…" now says Reaaliaikainen tarkistus (the glossary's live check); its pair "Live check
  passed on {date} (sandbox-ai {version})" (app-17) still says Live-tarkistus.
- Not quotes, the same fault in other chunks: the prerequisite rows "the MCP server {name} is not added on {host} →
  added…" (app-01) and "the VPN profile {name} is not on {host} → made a Tor profile…" (app-04) get
  host = tr("this machine") (prerequisites.py `where`): "isännälle tämä kone" - put the host in parentheses, as done
  here for "the image of {name} is not built on {host} → built".
- The web's shared copies of the texts changed here ("Every run's memory", "Ask you about", "loaded first", …) follow
  when the lead runs i18n_web_from_app.py.

## Glossary: proposals

| Term | Proposal | Why |
|---|---|---|
| keys (the row) | add Space = Välilyönti, Down/Up = Alanuoli/Ylänuoli, Shift = Vaihto, Backspace = Askelpalautin | the row still says "Ctrl, Shift, Enter, Delete" for Finnish; Qt's own Finnish menus beside these texts say Vaihto, Välilyönti |
| live check | live-tarkistus (or keep reaaliaikainen tarkistus) | "reaaliaikainen tarkistus" reads as a real-time check, not a test against a live model; the app's texts were split (2 Live-tarkistus, 1 reaaliaikainen); changed here to the glossary's word |
| Polling (Settings' tab) | Kyselyväli | "Kysely" alone reads as a survey or a query; the tab sets how often things are read; Help quotes it twice (not changed) |
| Cancelled | Peruutettu (as fi-r2 proposed) | "Cancelled." is "Peruttu." in app-12, the same as "Revoked."; not changed |
| review (a person reviewed it) | add the noun: tarkistus (Workspace review = Työkansion tarkistus) | the tab and two texts said tarkastus, the glossary's word for Inspection |

## English texts that are wrong or unclear

| Key | Why |
|---|---|
| the MCP server {name}'s folder {host} | the placeholder {host} holds a folder path, not a host: German had to write "den Ordner {host}"; {path} would say it |
| on your image {name} (UNCHECKED) | shown after a variant's image (images_page.py): "on" means "built on"; "based on your image {name}" |
| the image of {name} is not built on {host} → built (about 5 minutes, room on the disk) | {host} is tr("this machine") here: "not built on this machine" cannot be said in a language that inflects the host; "→ built" reads as a state, it means "→ it is built" |
| Set user ID | the special bit's usual name is setuid (set-user-ID); "Set user ID" reads as a command |
| Not while it is {state}. | {state} is a word of STATE_TITLES ("paused"): fine in English, but a language needs "while its state is {state}" |

## Tests

After each chunk `scripts/i18n_coverage.py --check --language fi`: every area 100 %, no problem.
`tests/test_i18n_languages.py tests/test_i18n.py tests/test_explanations.py`: 69 passed. No text the tests quote changed.
i18n_web_from_app.py not run (the lead runs it once after all readers are merged).

## Changes

| Chunk | Key (60) | Before | After | Why |
|---|---|---|---|---|
| app-11 | The disk holds it back: run fewer builds or tests at once, … | Levy jarruttaa sitä: aja vähemmän käännöksiä tai testejä kerralla, pidä välimuistit kansiossa /tmp (muistissa) tai siirrä työkansio nopeammalle levylle | Levy jarruttaa sitä: aja vähemmän koonteja tai testejä kerralla, pidä välimuistit kansiossa /tmp (muistissa) tai siirrä työkansio nopeammalle levylle | term |
| app-11 | bridge {id}: {a} asks to write {path} of {b} | silta {id}: {a} pyytää kirjoittaa polkuun {path} kohteessa {b} | silta {id}: {a} pyytää lupaa kirjoittaa polkuun {path} kohteessa {b} | grammar |
| app-11 | its broker is gone without closing it: sandbox-ai bridge re… | sen välittäjä katosi sulkematta sitä: sandbox-ai bridge revoke {id} sulkee sen, mitä jäi | sen välittäjä katosi sulkematta sitä: sandbox-ai bridge revoke {id} sulkee sen, mitä se jätti jälkeensä | meaning |
| app-11 | reviewed | tarkastettu | tarkistettu | term |
| app-11 | It appears at /workspaces/NAME until the sandbox ends; a se… | Se näkyy polussa /workspaces/NAME, kunnes hiekkalaatikko päättyy; istunto säilyttää kansion seuraavaan käynnistykseensä (ellei se ole vain luku), tiedoston vain tämän ajon ajan. Se tarkistetaan kuten käynnistyksessä: yksityiset paikat, pakettivarastot ja käytännön kieltämä hylätään. | Se näkyy polussa /workspaces/NAME, kunnes hiekkalaatikko päättyy; istunto säilyttää kansion seuraavaan käynnistykseensä (ellei se ole vain luku -tilassa), tiedoston vain tämän ajon ajan. Se tarkistetaan kuten käynnistyksessä: yksityiset paikat, pakettivarastot ja käytännön kieltämä hylätään. | grammar |
| app-11 | loaded first | ladataan ensin | ladatut ensin | meaning |
| app-11 | Whether it runs, and where | Onko se käynnissä, ja missä | Onko se käynnissä ja missä | typo |
| app-11 | Every run's memory | Jokaisen ajon muisti | Kaikkien ajojen muisti | meaning |
| app-11 | sandbox-ai login store | sandbox-ai login store | sandbox-ai:n kirjautumisvarasto | meaning |
| app-11 | {title}: not started - another change began while it was as… | {title}: ei käynnistetty – toinen muutos alkoi, kun tästä kysyttiin. Käynnistä se uudelleen, kun se on päättynyt. | {title}: ei käynnistetty – toinen muutos alkoi, kun tästä kysyttiin. Käynnistä se uudelleen, kun toinen muutos on päättynyt. | meaning |
| app-11 | HOME kept in | HOME säilytetty kohteessa | HOME säilytetään kansiossa | style |
| app-11 | Ctrl-b d detaches from a session; it keeps running. | Ctrl-b d irrottaa istunnosta; se jatkaa käynnissä. | Ctrl-b d irrottaa istunnosta; se jää käyntiin. | style |
| app-11 | Every sandbox's network cut at once, the model API too, her… | Jokaisen hiekkalaatikon verkko katkaistaan kerralla, myös malli-API, täällä ja jokaisella isännällä (Ctrl+Shift+X; Tiedosto › Poista kaikki katkaisut palauttaa sen) | Jokaisen hiekkalaatikon verkko katkaistaan kerralla, myös malli-API, täällä ja jokaisella isännällä (Ctrl+Vaihto+X; Tiedosto › Poista kaikki katkaisut palauttaa sen) | kept (key name) |
| app-11 | {name} is not listed in Sessions (yet). | {name} ei ole (vielä) Istunnot-luettelossa. | {name} ei ole (vielä) Istunnot-sivulla. | quoted name |
| app-11 | Presence penalty | Presence penalty | Läsnäolorangaistus | term |
| app-11 | The selected schedule goes on; what was due meanwhile is no… | Valittu ajastus jatkuu; välillä erääntyneitä ei korvata | Valittu ajastus jatkuu; välillä erääntyneitä ajoja ei ajeta jälkikäteen | meaning |
| app-11 | This is for this machine's credentials (choose This machine… | Tämä koskee tämän koneen tunnistetietoja (valitse yllä Tämä kone). Isännällä {host} säilytetty annetaan siellä olevalle hiekkalaatikolle valinnalla Anna käynnissä olevalle hiekkalaatikolle…. | Tämä koskee tämän koneen tunnistetietoja (valitse yllä Tämä kone). Isännällä {host} säilytetty annetaan siellä olevalle hiekkalaatikolle painikkeella Anna hiekkalaatikolle…. | quoted name |
| app-11 | the image variant {name} of {agent} is not built → built{ma… | agentin {agent} levykuvan muunnelmaa {name} ei ole rakennettu → rakennettu{made} (muutama minuutti, tilaa levyllä) | agentin {agent} levykuvan muunnelmaa {name} ei ole rakennettu → rakennetaan{made} (muutama minuutti, tilaa levyllä) | meaning |
| app-11 | the image of {name} is not built on {host} → built (about 5… | kohteen {name} levykuvaa ei ole rakennettu isännällä {host} → rakennettu (noin 5 minuuttia, tilaa levyllä) | kohteen {name} levykuvaa ei ole rakennettu ({host}) → rakennetaan (noin 5 minuuttia, tilaa levyllä) | grammar |
| app-11 | Uninstalling sandbox-ai on {host}… | Poistetaan sandbox-ai isännältä {host}… | Poistetaan sandbox-ai:n asennus isännältä {host}… | term |
| app-11 | {agent} is on the Board for the next start. {start} cannot … | {agent} on Boardissa seuraavaa käynnistystä varten. {start} ei voi ottaa sitä nyt: {why} | {agent} on Boardilla seuraavaa käynnistystä varten. {start} ei voi ottaa sitä nyt: {why} | grammar |
| app-12 | What the running sandboxes use now and over time: CPU, memo… | Mitä käynnissä olevat hiekkalaatikot käyttävät nyt ja ajan mittaan: CPU, muisti rajasta, levyn IO, verkko ja prosessit ajoittain ja projekteittain, isännän kokonaismäärät, varoitukset ja mikä auttaa. | Mitä käynnissä olevat hiekkalaatikot käyttävät nyt ja ajan mittaan: CPU, muisti suhteessa rajaan, levyn IO, verkko ja prosessit ajoa ja projektia kohden, isännän kokonaismäärät, varoitukset ja mikä niihin auttaa. | meaning |
| app-12 | Not while it is {state}. | Ei tilassa {state}. | Ei, kun tila on {state}. | grammar |
| app-12 | android-dev: Android development (everything of android, th… | android-dev: Android-kehitys (kaikki androidin, SDK API-tasoille 37, 36 ja 35, NDK, emulaattori, Gradle, Kotlin; noin 4,1 GB; sen rakentaminen hyväksyy Googlen Android SDK -lisenssin) | android-dev: Android-kehitys (kaikki androidin sisältö, SDK API-tasoille 37, 36 ja 35, NDK, emulaattori, Gradle, Kotlin; noin 4,1 GB; rakentamalla sen hyväksyt Googlen Android SDK -lisenssin) | meaning |
| app-12 | bridge {bridge}: {source} wants to {tool} on {target}: {arg… | silta {bridge}: {source} haluaa suorittaa {tool} kohteessa {target}: {arguments} | silta {bridge}: {source} haluaa kutsua työkalua {tool} kohteessa {target}: {arguments} | grammar |
| app-12 | Start at login, in the tray | Käynnistä kirjautuessa, ilmoitusalueelle | Kirjautuessa ilmoitusalueelle | layout |
| app-12 | It stops every start: {problem} | Se pysäyttää jokaisen käynnistyksen: {problem} | Se estää jokaisen käynnistyksen: {problem} | meaning |
| app-12 | Playwright is a candidate: `npx playwright install chromium… | Playwright on ehdokas: `npx playwright install chromium` sisällä hakee selaimen; hyväksynnät kysyvät ennen jokaista uutta sivustoa. | Playwright on ehdokas: hiekkalaatikossa ajettu `npx playwright install chromium` hakee selaimen; hyväksynnät kysyvät ennen jokaista uutta sivustoa. | style |
| app-12 | Only the starts of agents have a name to change. | Vain agenttien käynnistyksillä on muutettava nimi. | Vain agenttien käynnistysten nimen voi muuttaa. | meaning |
| app-12 | Its security mode now, changed while it runs or with a rest… | Sen suojaustila nyt, muutettu käytön aikana tai uudelleenkäynnistyksellä | Sen suojaustila nyt, muutettu sen ollessa käynnissä tai uudelleenkäynnistyksellä | style |
| app-12 | Pause (Space) | Tauko (välilyönti) | Tauko (Välilyönti) | kept (key name) |
| app-12 | The browser of {name} (its own container in the sandbox's p… | Kohteen {name} selain (oma konttinsa hiekkalaatikon podissa); hiiren oikea painike: Avaa omassa ikkunassaan, Sulje välilehti | Kohteen {name} selain (oma konttinsa hiekkalaatikon podissa); hiiren oikea painike: Avaa omaan ikkunaan, Sulje välilehti | quoted name |
| app-12 | {name} keeps running when only its tab is closed (attach it… | {name} jatkaa käynnissä, kun vain sen välilehti suljetaan (liitä se uudelleen Istunnot-sivulta tai päätteiden alla olevasta Istunnot-luettelosta). Pysäytetäänkö myös istunto? | {name} pysyy käynnissä, kun vain sen välilehti suljetaan (liitä se uudelleen Istunnot-sivulta tai päätteiden alla olevasta Istunnot-luettelosta). Pysäytetäänkö myös istunto? | style |
| app-12 | {size} could be freed (the notice comes above {threshold}). | {size} voitaisiin vapauttaa (ilmoitus tulee, kun yli {threshold}). | {size} voitaisiin vapauttaa (ilmoitus tulee, kun määrä ylittää {threshold}). | grammar |
| app-12 | Nothing could be freed. | Mitään ei voitu vapauttaa. | Vapautettavaa ei ole. | meaning |
| app-12 | What could be freed, each with how much, whether it is safe… | Mitä voitaisiin vapauttaa, kustakin kuinka paljon, onko se turvallista käynnistysten ollessa käynnissä ja tarkka komento (vie osoitin rivin päälle). Valitse tehtävät ja Käytä valitut…: ensin kysytään, sitten kukin komento ajetaan erikseen. Mitään ei poisteta ennen sitä. | Mitä voitaisiin vapauttaa, kustakin kuinka paljon, onko se turvallista käynnistysten ollessa käynnissä ja tarkka komento (vie osoitin rivin päälle). Valitse tehtävät ja paina Käytä valitut…: ensin kysytään, sitten kukin komento ajetaan erikseen. Mitään ei poisteta ennen sitä. | grammar |
| app-12 | Only a kept start (a session) has a HOME to look at. | Vain säilytetyllä käynnistyksellä (istunnolla) on katsottava HOME. | Vain säilytetyllä käynnistyksellä (istunnolla) on HOME, jota voi katsoa. | meaning |
| app-12 | {size} could be freed on this machine: Optimize… shows how. | Tällä koneella voitaisiin vapauttaa {size}: Optimoi… näyttää miten. | Tällä koneella voitaisiin vapauttaa {size}: Optimoi… näyttää, miten. | typo |
| app-12 |   {host}: the uninstall runs in a terminal tab, where sudo … |   {host}: asennuksen poisto toimii päätevälilehdellä, jossa sudo kysyy salasanaa |   {host}: asennuksen poisto ajetaan päätevälilehdellä, jossa sudo kysyy salasanaa | style |
| app-12 | The match before (Shift+F3, Shift+Enter) | Edellinen osuma (Shift+F3, Shift+Enter) | Edellinen osuma (Vaihto+F3, Vaihto+Enter) | kept (key name) |
| app-13 | The session that reaches the other observes it and alerts y… | Tavoittava istunto tarkkailee toista ja hälyttää sinulle. | Tavoittava istunto tarkkailee toista ja hälyttää sinut. | grammar |
| app-13 | on your image {name} (UNCHECKED) | omalla levykuvallasi {name} (TARKISTAMATON) | pohjana oma levykuvasi {name} (TARKISTAMATON) | meaning |
| app-13 | Stop trusting the configuration: its project's starts stop … | Lopeta määrityksen luottaminen: sen projektin käynnistykset pysähtyvät, kunnes siihen luotetaan taas (sandbox-ai wizard forget) | Lakkaa luottamasta määritykseen: sen projektin käynnistykset pysähtyvät, kunnes siihen luotetaan taas (sandbox-ai wizard forget) | grammar |
| app-13 | The project's .sandbox-ai.json is not trusted yet: the laun… | Projektin .sandbox-ai.json-tiedostoon ei vielä luoteta: käynnistin ei käynnisty, ennen kuin tarkistat sen. | Projektin .sandbox-ai.json-tiedostoon ei vielä luoteta: käynnistin ei suostu käynnistämään, ennen kuin tarkistat sen. | meaning |
| app-13 | Keeps running when its terminal or the app closes; attach i… | Jatkaa käynnissä, kun sen pääte tai sovellus suljetaan; liitä se uudelleen Istunnot- tai Päätteet-sivulta. Pois: se päättyy päätteensä mukana. | Pysyy käynnissä, kun sen pääte tai sovellus suljetaan; liitä se uudelleen Istunnot- tai Päätteet-sivulta. Pois: se päättyy päätteensä mukana. | style |
| app-13 | The agent starts without the notes it kept for this project. | Agentti käynnistyy ilman muistiinpanoja, joita se piti tästä projektista. | Agentti käynnistyy ilman muistiinpanoja, jotka se on säilyttänyt tätä projektia varten. | meaning |
| app-13 | {path} could be read by others (mode {was}), which ssh refu… | Muut voisivat lukea tiedoston {path} (tila {was}), minkä ssh hylkää: tehty yksityiseksi ({now}) | Muut pystyivät lukemaan tiedostoa {path} (tila {was}), minkä ssh hylkää: tehty yksityiseksi ({now}) | meaning |
| app-13 | These changes were made to a version of the project file th… | Nämä muutokset tehtiin projektitiedoston versioon, johon ei luoteta tai jota ei enää ole: Käytä (se näyttää kaiken luotettavaksi tulevan ja kysyy) ennen kuin käynnistät ne. | Nämä muutokset tehtiin projektitiedoston versioon, johon ei luoteta tai jota ei enää ole: Käytä (se näyttää kaiken luotettavaksi tulevan ja kysyy), ennen kuin käynnistät ne. | typo |
| app-13 | The file changed since you trusted it: the launcher refuses… | Tiedosto on muuttunut sen jälkeen, kun luotit siihen: käynnistin ei käynnisty täällä, ennen kuin tarkistat sen ja luotat siihen uudelleen (Tarkista ja luota… Board-sivulla). | Tiedosto on muuttunut sen jälkeen, kun luotit siihen: käynnistin ei suostu käynnistämään täällä, ennen kuin tarkistat sen ja luotat siihen uudelleen (Tarkista ja luota… Board-sivulla). | meaning |
| app-13 | a line break in its name (not sent to a remote system) | rivinvaihto sen nimessä (ei lähetetty etäjärjestelmään) | rivinvaihto sen nimessä (ei lähetetä etäjärjestelmään) | grammar |
| app-13 | connection\|failed otherwise | epäonnistui muuten | epäonnistui muusta syystä | meaning |
| app-13 | Its database and findings: new at every start, or kept with… | Sen tietokanta ja löydökset: uudet jokaisessa käynnistyksessä tai säilytetty istunnon mukana. | Sen tietokanta ja löydökset: uudet jokaisessa käynnistyksessä tai säilytetyt istunnon mukana. | grammar |
| app-13 | Live check failed on {date} (sandbox-ai {version}): {why} | Live-tarkistus epäonnistui {date} (sandbox-ai {version}): {why} | Reaaliaikainen tarkistus epäonnistui {date} (sandbox-ai {version}): {why} | term |
| app-13 | {agent} (leads) | {agent} (vetää) | {agent} (vetäjä) | style |
| app-13 | {count} folder(s) or file(s) could not be read: {names} | one: {count} kansiota tai tiedostoa ei voitu lukea: {names} / other: {count} kansiota tai tiedostoa ei voitu lukea: {names} | one: {count} kansio tai tiedosto jäi lukematta: {names} / other: {count} kansiota tai tiedostoa jäi lukematta: {names} | grammar |
| app-13 | {count} folder(s) with another file system mounted in them … | one: {count} kansiota, johon on liitetty toinen tiedostojärjestelmä, ei haettu: {names} / other: {count} kansiota, joihin on liitetty toinen tiedostojärjestelmä, ei haettu: {names} | one: {count} kansio, johon on liitetty toinen tiedostojärjestelmä, jätettiin hakematta: {names} / other: {count} kansiota, joihin on liitetty toinen tiedostojärjestelmä, jätettiin hakematta: {names} | grammar |
| app-13 | Unticked, the host stays in the list: install sandbox-ai th… | Ilman valintaa isäntä jää luetteloon: asenna sandbox-ai sinne uudelleen valinnalla Asenna… tai Päivitä täältä… | Ilman valintaa isäntä jää luetteloon: asenna sandbox-ai sinne uudelleen painikkeella Asenna… tai Päivitä täältä… | style |
| app-13 | The most the sandbox may use: memory, CPUs, processes and t… | Enintään, mitä hiekkalaatikko saa käyttää: muisti, CPU:t, prosessit ja /tmp-kansion koko | Mitä hiekkalaatikko saa enintään käyttää: muisti, CPU:t, prosessit ja /tmp-kansion koko | style |
| app-14 | Show this session's whole start on the Board page, with wha… | Näytä tämän istunnon koko käynnistys Board-sivulla tässä lisätyn kanssa: Boardina tai kenttinä ja komentorivinä, katsottavaksi, muutettavaksi ja käynnistettäväksi uutena käynnistyksenä. Itse istuntoa ei muuteta (sen tekee vain OK); Ota ulos ei koske sitä. | Näytä tämän istunnon koko käynnistys Board-sivulla tässä lisätyn kanssa: Boardina tai kenttinä ja komentorivinä, katsottavaksi, muutettavaksi ja käynnistettäväksi uutena käynnistyksenä. Itse istuntoa ei muuteta (sen tekee vain OK); Ota pois ei vaikuta siellä. | quoted name |
| app-14 | Until: 30m, 2h, 1d, HH:MM or an ISO time (empty: until eith… | Asti: 30m, 2h, 1d, HH:MM tai ISO-aika (tyhjä: kunnes jompikumpi istunto päättyy) | Kunnes: 30m, 2h, 1d, HH:MM tai ISO-aika (tyhjä: kunnes jompikumpi istunto päättyy) | quoted name |
| app-14 | Ask you about | Kysy sinulta | Kysytään sinulta | meaning |
| app-14 | {path} was not listed: {count} listings of this pane still … | one: Kohdetta {path} ei lueteltu: tämän ruudun {count} luettelo odottaa yhä tiedostojärjestelmää, joka ei vastaa (jumittunut?). Yritä uudelleen, kun jokin niistä on tullut. / other: Kohdetta {path} ei lueteltu: tämän ruudun {count} luetteloa odottaa yhä tiedostojärjestelmää, joka ei vastaa (jumittunut?). Yritä uudelleen, kun jokin niistä on tullut. | one: Kohdetta {path} ei lueteltu: tämän ruudun {count} luettelointi odottaa yhä tiedostojärjestelmää, joka ei vastaa (jumittunut?). Yritä uudelleen, kun se on valmistunut. / other: Kohdetta {path} ei lueteltu: tämän ruudun {count} luettelointia odottaa yhä tiedostojärjestelmää, joka ei vastaa (jumittunut?). Yritä uudelleen, kun jokin niistä on valmistunut. | grammar |
| app-14 | A clone of {old}: Apply writes .sandbox-ai.json into {new}. | Kohteen {old} klooni: Käytä kirjoittaa .sandbox-ai.json-tiedoston kohteeseen {new}. | Klooni ({old}): Käytä kirjoittaa .sandbox-ai.json-tiedoston kansioon {new}. | grammar |
| app-14 | The match before (Shift+Enter, Shift+F3) | Edellinen osuma (Shift+Enter, Shift+F3) | Edellinen osuma (Vaihto+Enter, Vaihto+F3) | kept (key name) |
| app-14 | A remote folder has no local descriptor. | Etäkansiolla ei ole paikallista kuvaajaa. | Etäkansiolla ei ole paikallista tiedostokuvaajaa. | meaning |
| app-14 | {count} question(s); each can be changed later in the inspe… | one: {count} kysymys; kutakin voi muuttaa myöhemmin tarkastimessa. / other: {count} kysymystä; kutakin voi muuttaa myöhemmin tarkastimessa. | one: {count} kysymys; sitä voi muuttaa myöhemmin tarkastimessa. / other: {count} kysymystä; kutakin voi muuttaa myöhemmin tarkastimessa. | grammar |
| app-14 | The app keeps running; restart it afterwards to use the new… | Sovellus jatkaa käynnissä; käynnistä se myöhemmin uudelleen, niin uusi versio otetaan käyttöön. | Sovellus pysyy käynnissä; käynnistä se myöhemmin uudelleen, niin uusi versio otetaan käyttöön. | style |
| app-14 | Emergency stop: every sandbox's network is cut | Hätäpysäytys: jokaisen hiekkalaatikon verkko katkaistaan | Hätäpysäytys: jokaisen hiekkalaatikon verkko on katkaistu | meaning |
| app-14 | {path} has a project file of its own that this board does n… | Polussa {path} on oma projektitiedosto, jota tämä Board ei näytä: Käytä kirjoittaa Boardin sinne (se näyttää muutokset ja kysyy) ennen kuin käynnistät sen. | Polussa {path} on oma projektitiedosto, jota tämä Board ei näytä: Käytä kirjoittaa Boardin sinne (se näyttää muutokset ja kysyy), ennen kuin käynnistät sen. | typo |
| app-14 | The sessions run on {a} and {b}: each host runs its half of… | Istunnot ovat käynnissä isännillä {a} ja {b}: kumpikin isäntä ajaa oman puolikkaansa sillasta, ja tämä kone välittää niiden viestit kahden SSH-yhteyden yli (isännät eivät koskaan yhdistä toisiinsa). Kun tämä kone nukkuu tai menettää isännän, se muodostaa sillan uudelleen samalla luvalla, jos molemmat istunnot ovat yhä käynnissä (sandbox-ai 0.1.99 tai uudempi molemmissa; muuten se päättyy); molemmat tarvitsevat sandbox-ai 0.1.98:n tai uudemman. | Istunnot ovat käynnissä isännillä {a} ja {b}: kumpikin isäntä ajaa oman puolikkaansa sillasta, ja tämä kone välittää niiden viestit kahden SSH-yhteyden yli (isännät eivät koskaan muodosta yhteyttä toisiinsa). Kun tämä kone nukkuu tai menettää isännän, se muodostaa sillan uudelleen samalla luvalla, jos molemmat istunnot ovat yhä käynnissä (sandbox-ai 0.1.99 tai uudempi molemmissa; muuten se päättyy); molemmat tarvitsevat sandbox-ai 0.1.98:n tai uudemman. | grammar |
| app-14 | A budget is used up: its model requests are refused until i… | Budjetti on käytetty: sen mallipyynnöt hylätään, kunnes sitä nostetaan. | Budjetti on käytetty loppuun: sen mallipyynnöt hylätään, kunnes sitä nostetaan. | meaning |
| app-14 | Options that seldom need to be set; Enter or Space shows or… | Harvoin tarvittavat asetukset; Enter tai välilyönti näyttää tai piilottaa ne | Harvoin tarvittavat asetukset; Enter tai Välilyönti näyttää tai piilottaa ne | kept (key name) |
| app-14 | Drop: choose where to copy {count} item(s) - this pane's pl… | one: Pudotus: valitse, minne {count} kohde kopioidaan – tämän ruudun paikat ja viimeisimmät kansiot (Shiftillä: siirto). / other: Pudotus: valitse, minne {count} kohdetta kopioidaan – tämän ruudun paikat ja viimeisimmät kansiot (Shiftillä: siirto). | one: Pudotus: valitse, minne {count} kohde kopioidaan – tämän ruudun paikat ja viimeisimmät kansiot (Vaihto-näppäimellä: siirto). / other: Pudotus: valitse, minne {count} kohdetta kopioidaan – tämän ruudun paikat ja viimeisimmät kansiot (Vaihto-näppäimellä: siirto). | kept (key name) |
| app-14 | Workspace review | Työkansion tarkastus | Työkansion tarkistus | term |
| app-14 | Reading the workspace reviews… | Luetaan työkansioiden tarkastuksia… | Luetaan työkansioiden tarkistuksia… | term |
| app-15 | OpenDyslexic (for dyslexia) | OpenDyslexic (lukihäiriöön) | OpenDyslexic (lukihäiriöisille) | style |
| app-15 | Why the options are not taken | Miksi valitsimia ei oteta | Miksi valitsimia ei oteta käyttöön | meaning |
| app-15 | Refused now and at every later start of this project, witho… | Hylätty nyt ja jokaisessa tämän projektin myöhemmässä käynnistyksessä kysymättä (Ctrl+Shift+K) | Hylätty nyt ja jokaisessa tämän projektin myöhemmässä käynnistyksessä kysymättä (Ctrl+Vaihto+K) | kept (key name) |
| app-15 | Raw JSON | Raaka JSON | Raaka-JSON | typo |
| app-15 | Looking up on PyPI… (the first search downloads PyPI's list… | Haetaan PyPI:stä… (ensimmäinen haku lataa PyPI:n projektinimien luettelon, noin 30 MB, säilytetään päivän) | Haetaan PyPI:stä… (ensimmäinen haku lataa PyPI:n projektinimien luettelon, noin 30 MB, joka säilytetään päivän) | grammar |
| app-15 | Type a topic: the tours and Help sections about it, best fi… | Kirjoita aihe: siitä kertovat esittelyt ja ohjeen osiot, paras ensin (Ctrl+F1) | Kirjoita aihe: siitä kertovat esittelyt ja ohjeen osiot, parhaat ensin (Ctrl+F1) | grammar |
| app-15 | let the agent answer {tool} of the MCP server {server}: {re… | salli agentille MCP-palvelimen {server} työkalun {tool} vastaus: {reason} ({rule}) | salli agentin vastata MCP-palvelimen {server} työkalulle {tool}: {reason} ({rule}) | grammar |
| app-15 | A Claude plugin marketplace from GitHub (OWNER/REPO) or a G… | Clauden laajennusten kauppapaikka GitHubista (OWNER/REPO) tai Git-palvelimelta (https://…). Hiekkalaatikot saavat kansiona vain sandbox-ai:n oman kauppapaikan; sandbox-ai hylkää muut ja kertoo miksi. | Clauden laajennusten kauppapaikka GitHubista (OWNER/REPO) tai Git-palvelimelta (https://…). Hiekkalaatikot saavat kansiona vain sandbox-ai:n oman kauppapaikan; sandbox-ai hylkää muut ja kertoo, miksi. | typo |
| app-15 | Set user ID | Aseta käyttäjän ID | Setuid | meaning |
| app-15 | Folders visited recently in this pane, the latest first (Al… | Tässä ruudussa äskettäin käydyt kansiot, uusin ensin (Alt+Down) | Tässä ruudussa äskettäin käydyt kansiot, uusin ensin (Alt+Alanuoli) | kept (key name) |
| app-15 | An LLM server registered with --vpn brings its VPN along: t… | Valinnalla --vpn rekisteröity LLM-palvelin tuo VPN:nsä mukanaan: tämän profiilin on oltava sama. | Valitsimella --vpn rekisteröity LLM-palvelin tuo VPN:nsä mukanaan: tämän profiilin on oltava sama. | term |
| app-15 | Starts: {count}, running: {running}, paused: {paused} | Käynnistyksiä: {count}, käynnissä: {running}, keskeytetty: {paused} | Käynnistyksiä: {count}, käynnissä: {running}, keskeytettynä: {paused} | grammar |
| app-15 | The secrets{where} are encrypted. Type their primary passwo… | Salaisuudet{where} on salattu. Kirjoita niiden pääsalasana: ne pysyvät avattuina 8 tuntia tai kunnes Lukitse. | Salaisuudet{where} on salattu. Kirjoita niiden pääsalasana: ne pysyvät avattuina 8 tuntia tai kunnes painat Lukitse. | grammar |
| app-15 | Let the MCP server {name} reach your local network and this… | Annetaanko MCP-palvelimen {name} tavoittaa paikallisverkkosi ja tämä isäntä, ei vain internetiä (internet + LAN)? | Annetaanko MCP-palvelimen {name} tavoittaa paikallisverkkosi ja tämän isännän, ei vain internetiä (internet + LAN)? | grammar |
| app-15 | off - nothing is checked unless asked | pois – mitään ei tarkisteta pyytämättä | off – mitään ei tarkisteta pyytämättä | kept |
| app-15 | Next check: none (mode off) | Seuraava tarkistus: ei mitään (tila pois) | Seuraava tarkistus: ei mitään (tila off) | kept |
| app-15 | {count} folder(s) more than {depth} deep were not searched:… | one: {count} kansiota yli {depth} tason syvyydessä ei haettu: {names} / other: {count} kansiota yli {depth} tason syvyydessä ei haettu: {names} | one: {count} kansio yli {depth} tason syvyydessä jätettiin hakematta: {names} / other: {count} kansiota yli {depth} tason syvyydessä jätettiin hakematta: {names} | grammar |
| app-15 | MCP server {name}: not built - its catalog has no signed im… | MCP-palvelin {name}: ei rakennettu – sen katalogissa ei vielä ole sen allekirjoitettua levykuvaa (sandbox-ai mcp add {name} --build rakentaa sen tarkastetusta lähteestään ja lisää sen allekirjoittamattomana, kysytään ensin). | MCP-palvelin {name}: ei rakennettu – sen katalogissa ei vielä ole sen allekirjoitettua levykuvaa (sandbox-ai mcp add {name} --build rakentaa sen tarkistetusta lähteestään ja lisää sen allekirjoittamattomana, kysytään ensin). | term |

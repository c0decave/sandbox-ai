# Glossary: the program's own words in English, German, Polish and Finnish

Decided once (2026-11-26, step 1 of Polish and Finnish, docs/design/i18n-languages.md); a translator uses these
words and no others for these things. German is what the app and the web interface say (their tests check the
main words: projects/sandbox-ai-app/tests/test_i18n.py, tests/test_web_i18n.py GLOSSARY). Polish and Finnish are
proposals: **?** marks one a native speaker should confirm before step 2 writes it a thousand times.

Never translated, in any language: the names of commands, options, files, folders, environment variables,
products (Claude Code, Codex, Podman, Cairn, Burp ...), the agents' names, the security modes (**lax, low,
medium, high, paranoid**), `HOME`, and what a server or host answers.

| English | Deutsch | Polski | Suomi | Note |
|---|---|---|---|---|
| sandbox, sandboxes | Sandbox, Sandboxen | piaskownica, piaskownice | hiekkalaatikko, hiekkalaatikot | fi: "sandbox" is common in Finnish IT too; pick one; fi decided (review 2026-11-26): hiekkalaatikko, used throughout |
| Fit, Fit the board (the Board's view) | Zentrieren, Board zentrieren | Dopasuj | Sovita | de: the USER's own word (2026-11-10, again 2026-11-27 after a read had made it Einpassen): never changed by a read; tests/test_i18n.py USERS_GERMAN holds such words |
| session | Sitzung | sesja | istunto | a kept start that runs: the page Sessions / Sitzungen / Sesje / Istunnot |
| part (of the Board) | Teil (das); the palette's list: Bausteine | element (a file manager's item is an element too: no page shows both) | osa | the Help, the tours and most texts say Teil; some say Baustein **?** (one word: open) |
| Board (the app's page and view) | Board | Board, inflected as a masculine noun (Boardu, Boardowi, Boardem, na Boardzie, Boardy); after a noun that names it, as a name, uninflected: strona Board, widok Board | Board | a name: the user renamed Tafel to Board; stays Board in every language **?** (pl Tablica, fi Taulu if a word is wanted); fi decided: Board, as a name; inflected Boardilla, Boardin, Board-sivu |
| the team's task board | Aufgaben-Board | tablica zadań | tehtävätaulu | one word everywhere (was Brett, Aufgabenbrett, Aufgaben-Board, Board des Teams); never just "Board" |
| Cairn's board | Cairn-Board | tablica Cairn | Cairn-taulu | Cairn's own board of facts (--cairn-board) |
| Project (the navigation's section) | Projekt | Projekt | Projekti |  |
| project folder | Projektordner | folder projektu | projektikansio |  |
| workspace | Arbeitsordner | folder roboczy | työkansio | every workspace, also /work |
| Approvals | Freigaben | Zatwierdzenia; the answers: Zezwól raz, Zawsze zezwalaj, Zawsze, także dla późniejszych sesji; Odrzuć na ten przebieg, Odrzuć raz, Zawsze blokuj | Hyväksynnät | its tabs: Questions = Rückfragen / Pytania / Kysymykset; Inspection = Inspektion / Inspekcja / Tarkastus |
| allow / deny / block (an approval) | erlauben / ablehnen / sperren | zezwól / odrzuć / zablokuj | salli / hylkää / estä |  |
| start (noun: one start of an agent) | Start | uruchomienie | käynnistys | the Board page's button "Start": Start / Uruchom / Käynnistä |
| run (a start that keeps no HOME) | Lauf | przebieg (Dry run: przebieg próbny) | ajo |  |
| kept start | aufbewahrter Start | zachowane uruchomienie | säilytetty käynnistys | German had behaltener, gehaltener and aufbewahrter: aufbewahrter (the most) |
| agent | Agent | agent | agentti |  |
| companion (--with) | Begleiter | towarzysz | seuralainen **?** | another agent in the same sandbox; fi: seuralainen used throughout |
| helper (--helper) | Helfer | pomocnik | apulainen | an agent in a sandbox of its own on the same /work |
| team, lead, member | Team, Leitung (the role) / Leiter (the agent), Mitglied | zespół, lider, członek | tiimi, vetäjä, jäsen |  |
| MCP server | MCP-Server | serwer MCP | MCP-palvelin |  |
| LLM server | LLM-Server | serwer LLM | LLM-palvelin |  |
| toolchain | Toolchain | toolchain | työkaluketju |  |
| registry (a package registry, a container registry) | Registry | rejestr | rekisteri |  |
| image (a container image) | Image | obraz | levykuva **?** | fi: "kontti-image" is used too; fi: kept by the lead's decision; open for a native reviewer: konttikuva or the loan word image read more naturally to the translators |
| kit | Kit | zestaw (unmistakable since ruleset = zbiór reguł) | työkalupakki; Kits = Työkalupakit | Kits & plugins = Kits & Plugins / Zestawy i wtyczki / Paketit ja laajennukset; fi decided by the lead: paketti collided with software packages; Kits & plugins = Työkalupakit ja laajennukset; paketti = a software package only (npm-paketti, Debian-paketit, järjestelmäpaketit = OS packages) |
| plugin, marketplace | Plugin, Marktplatz | wtyczka, marketplace | laajennus, kauppapaikka | fi decided; an agent's own extensions (Pi) = lisäosat |
| identity | Identität | tożsamość | identiteetti |  |
| preset | Vorlage | szablon (a memory template: szablon pamięci; a skill's template: wzór) | pohja |  |
| allowance (a network allowance: what a sandbox may reach) | Freigabe (Netzwerkfreigabe) | dostęp (dostęp sieciowy) | lupa (verkkolupa) **?** | fi: lupa (mihin sillä on lupa) used |
| security mode | Sicherheitsmodus | tryb bezpieczeństwa | suojaustila | the five names stay lax, low, medium, high, paranoid |
| kill switch | Kill-Switch | wyłącznik awaryjny (Emergency stop: zatrzymanie awaryjne) | hätäkatkaisin |  |
| canary (a decoy file, token or key) | Canary; the decoy itself: Köder (Köderdatei, Köder-Token) | canary (plik-przynęta) | canary; the decoy: syötti (syöttitiedosto, syöttitoken, syöttiavain) | fi decided: canary stays, the decoy is a syötti |
| taint, untrusted | Taint, nicht vertrauenswürdig | taint, niezaufane | taint, epäluotettava **?** | lift the taint = Taint aufheben / zdejmij taint / poista taint |
| Operator (the operator mode) | Operator-Modus | tryb operatora | operaattoritila |  |
| host | Host | host | isäntä | this machine = dieser Rechner / ten komputer / tämä kone |
| logs | Protokolle | logi | lokit |  |
| ruleset | Regelwerk | zbiór reguł (was zestaw reguł: kit is zestaw) | sääntöjoukko | German had Regelsatz too |
| loop guard | Schleifenschutz | ochrona przed pętlą | silmukkavahti | fi decided: every guard is a vahti (pakettivahti, salaisuusvahti); the safeguards = suojaukset |
| launcher | Launcher | launcher | käynnistin | German had Starter too |
| Git login, publish login | Git-Login, Veröffentlichungs-Login | login Git, login publikacji (a web interface user's login: login) | Git-kirjautuminen, julkaisukirjautuminen | an agent's own login is an Anmeldung |
| download / pull (an image) | herunterladen / holen | pobierz / pobierz | lataa / nouda | laden is load (a model) |
| pin (an image, a version) | pinnen | przypiąć, przypięcie | kiinnittää | the MCP tool pins say festhalten **?**; fi: MCP tool pins = MCP-työkalujen kiinnitykset |
| login (to a provider) | Anmeldung | logowanie; central login = logowanie centralne, Login from = Logowanie z | kirjautuminen |  |
| provider | Anbieter | dostawca | palveluntarjoaja |  |
| credentials | Zugangsdaten | dane logowania | tunnistetiedot |  |
| theme | Farbschema | motyw | teema |  |
| privacy | Datenschutz | prywatność | tietosuoja |  |
| folder | Ordner | folder | kansio | never "directory" words |
| pause / resume / attach / stop | Pausieren / Fortsetzen / Verbinden / Stoppen | Wstrzymaj / Wznów / Podłącz / Zatrzymaj | Keskeytä / Jatka / Liitä / Pysäytä | the buttons |
| button | Schaltfläche (never Knopf, Button) | przycisk | painike |  |
| tool (an agent's or an MCP server's) | Werkzeug, Werkzeugaufruf | narzędzie, wywołanie narzędzia | työkalu, työkalukutsu | "Tools von Claude Code" is the label's own name |
| memory (an agent's) | Gedächtnis, Auto-Gedächtnis, Gedächtnisdatei | pamięć | muisti | never Memory |
| command line | Befehlszeile | wiersz poleceń | komentorivi | never Kommandozeile |
| system tray | Infobereich | zasobnik systemowy | ilmoitusalue | never Tray |
| detach (a terminal) | trennen | odłącz | irrota (a terminal only); out of a run: Ota … pois | Strg-b d trennt; fi: irrota is only detach; taking a workspace, device, toolchain or MCP server out of a run = Ota … pois |
| revoke | zurücknehmen | cofnij (lift the cut is zdejmij, never cofnij) | peru (peruttu); cancel = Peruuta, cancelled = peruutettu | never widerrufen |
| smoke test | Smoke-Test | smoke test (Polish developers do not say test dymny; smoke testu, smoke testem) | savutesti | the status "nur Smoke-Test" |
| broker (a bridge's) | Vermittler | pośrednik | välittäjä |  |
| Service (the Board's part) | Service | usługa | palvelu | never Dienst for the part |
| keys | Strg, Umschalt, Eingabe, Entf | Ctrl, Shift, Enter, Delete | Ctrl, Vaihto, Enter, Del; Askelpalautin, Välilyönti, Sarkain, Ins, Esc, Ylänuoli, Alanuoli, Vasen nuoli, Oikea nuoli | macOS: Cmd; fi: Return is Enter too (Ctrl+Enter); fi: as Qt's Finnish shows them (QKeySequence NativeText: Ctrl+Vaihto+K, Alt+Vasen nuoli); Qt writes Ins and Del, so the texts do |
| secret, secrets (sandbox-ai secrets) | Geheimnis, Geheimnisse | sekret, sekrety; magazyn sekretów; stored (a secret, key, login, CA, central login) = zapisany, Zapisz (Zapisz klucz…); retained (a running sandbox keeps its login) = zachowuje | salaisuus, salaisuudet; the secret store = salaisuusvarasto |  |
| token | Token | – | token (tokenit, tokenin) | the loan word, as in Finnish developer use |
| push (git push) | – | – | push (pushit, pushiin) | loan word; the privacy check of pushes = pushien tietosuojatarkistus |
| mount, mounted | Einbindung, eingebunden | – | liitos, liittää (liitetty) | attach a terminal is Liitä too: the object tells them apart |
| wizard | Wizard, Assistent… | – | ohjattu toiminto | New project (wizard)… = Uusi projekti (ohjattu)… |
| tour, guided tour | Tour, geführte Tour | – | esittely, opastettu esittely |  |
| item(s) (files, entries) | – | – | kohde, kohteet |  |
| bridge (a session bridge) | Brücke | – | silta (istuntosilta); observer = tarkkailija |  |
| relay (an MCP or port relay) | – | – | välitin; a VPN's relay (a Mullvad server) = VPN-palvelin |  |
| bundle (export file) | Paket, Paketdatei | – | nippu; Bundle file = Nipputiedosto | fi decided: nippu (paketti is a software package) |
| dry run | Probelauf | przebieg próbny | kuiva-ajo; the button Dry run = Kuiva-ajo | fi decided (kuivaharjoitus dropped) |
| skill, hook, subagent | Skill, Hook, Subagent(en) | skill (skille), hook (hooki), subagent | taito, koukku, aliagentti | fi decided; the folder and command names (skills, hooks.json, add-hook) stay |
| checkpoint (of the workspaces) | Sicherungspunkt | – | palautuspiste; Checkpoints = Palautuspisteet | fi decided: a point to restore to (tarkistus is a check) |
| proxy: connection proxy, token proxy | Proxy | proxy, neuter (proxy połączeń, proxy tokenów: przechodzi przez nie, wyłącz je) | yhteyksien välityspalvelin; the proxy = välityspalvelin; token-välityspalvelin | fi decided; on the wire = matkalla |
| backend | Backend | – | taustajärjestelmä; the secrets backend = salaisuusvarasto |  |
| policy (the administrator's) | – | – | käytäntö (ylläpitäjän käytäntö) |  |
| effort (reasoning effort, --effort) | Effort | – | päättelytaso (päättelytasot) | fi decided (panostus dropped) |
| use case (--use-case) | Einsatzzweck | – | käyttötarkoitus | fi decided (käyttötapaus is the UML term) |
| safeguards; package guard, secret guard | Schutzmaßnahmen; Paketwächter | – | suojaukset; pakettivahti, salaisuusvahti | fi decided: suojaus for the safeguards, vahti for each guard |
| unsafe (a model for a use case) | unsicher | – | vaarallinen |  |
| exit status | Exit-Status | – | paluuarvo | fi decided (poistumiskoodi, poistumistila dropped) |
| pane, panel | Bereich | – | ruutu (Panes = Ruudut); a dockable panel = paneeli (Panels = Paneelit) | fi decided |
| tab, terminal tab | – | – | välilehti, päätevälilehti |  |
| terminal, shell | Terminal, Shell | – | pääte, komentotulkki | the Shell pane = Komentotulkki-ruutu; the layout Agent + Shell = Agentti + Komentotulkki |
| option (command line), options | Option | – | valitsin, valitsimet | fi decided; a form section's Advanced options / More options = Lisäasetukset |
| extension (an image extension), extension layer | Erweiterung | – | lisäkerros | fi decided: distinct from plugin = laajennus; drop an extension = poista lisäkerros |
| variant (an image variant) | Variante | – | muunnelma (levykuvan muunnelma) | fi decided (variantti dropped) |
| UNCHECKED (your images) | UNCHECKED | – | TARKISTAMATON | fi decided: said in Finnish, capitals kept |
| catalog (MCP, toolchains) | Katalog | – | katalogi | fi decided: luettelo is a list |
| schedule | Zeitplan | – | ajastus | fi decided (aikataulu dropped) |
| harness (an agent harness) | – | harness (harnessu, harnessy), never uprząż | ajoympäristö |  |
| template | – | – | mallipohja; memory template = muistipohja; WhatsApp template = viestimalli | pohja is a preset |
| build (verb / noun) | bauen (Bauen) | – | rakentaa (Rakenna, Rakenna nyt) / koonti | fi decided: kokoaa, koottu, Koosta dropped (final pass 2026-11-26) |
| Refresh, Update | Neu laden, Aktualisieren | – | Päivitä, Päivitä | fi: both Päivitä; the Hosts page's Update is Päivitä sandbox-ai, quoted so |
| Remove, Delete, take out | Entfernen, Löschen | – | Poista, Poista, Ota … pois | fi: what leaves a run (workspace, device, MCP server) is Ota … pois; a list row's × = Poista luettelosta |
| Expert view | Ansicht Experte | – | Asiantuntijanäkymä | no hyphen |
| Approvals' tabs: Open, Allowed, Refused, Timed out, All; Allowed now, Blocked, Remembered | Offen, Erlaubt, Abgelehnt, Zeit abgelaufen, Alle; Jetzt erlaubt, Gesperrt, Gemerkt | – | Avoimet, Sallitut, Hylätyt, Aikakatkaistut, Kaikki; Nyt sallittu, Estetty, Muistettu | fi decided: the state tabs plural adjectives |
| Roll back…, Lift the cut, Lift every cut | Zurückrollen…, Kappung aufheben, Jede Kappung aufheben | – | Palauta edellinen…, Poista katkaisu, Poista kaikki katkaisut | fi decided |
| configuration (a project's, a VPN's) | Konfiguration | – | määritys; project configuration = projektimääritys | konfiguraatio dropped |
| log window | Protokollfenster | – | loki-ikkuna |  |
| context window | – | – | konteksti-ikkuna |  |
| store (the plugin store), recipe, digest | –, Rezept, – | – | varasto (laajennusvarasto), resepti, tiiviste |  |
| supervisor, firewall | Supervisor, – | – | valvoja, palomuuri |  |
| snapshot, duplicate, clean up | –, –, Aufräumen | – | tilannevedos, monista / kaksoiskappale, siivoa |  |
| transcript, prompt, placeholder, variable | –, –, –, Variablen | – | transkripti, kehote, paikkamerkki, muuttuja | fi: never keskusteluhistoria or keskusteluloki for a transcript |
| storage, cache | Speicher, Cache | – | tallennustila, välimuisti |  |
| notification, alarm, popup | Benachrichtigung, –, – | – | ilmoitus, hälytys, ponnahdusikkuna |  |
| device, emulated device, display | Gerät, –, Bildschirm | – | laite, emuloitu laite, näyttö |  |
| central login | zentrale Anmeldung | – | keskitetty kirjautuminen |  |
| on {host} / from / to a host | auf {host} | na {host} (a name, uninflected); to a host: na {host} (accusative: Skopiuj na ten komputer); from: z {host} only where a host name alone comes in | isännällä {host} / isännältä / isännälle | fi decided, like tällä koneella; a connection to a host and trusting one keep isäntään; a host or this computer named before a colon or in parentheses where a case ending would not fit; fi (close 2026-11-26): where {host} may be filled with tämä kone or toinen isäntä (tr("this computer"), tr("this machine"), tr("another host")), the host goes in brackets or after a colon, never with isännällä/isännälle/isännän before it: Laitteita ei voitu lukea ({host}), Kopioidaanko MCP-palvelin {name} ({source} → {host})? |
| review (a person reviewed it) | prüfen | – | tarkistaa; the noun: tarkistus (Code review = Koodin tarkistus) | Inspection (the tab) = Tarkastus |
| emergency stop (File › Emergency stop) |  | zatrzymanie awaryjne |  | pl: the kill switch is wyłącznik awaryjny |
| lift the cut, lift every cut, lifted |  | zdejmij odcięcie, zdejmij wszystkie odcięcia, zdjęto |  | pl: never cofnij (that is revoke) |
| checkpoint |  | punkt kontrolny, punkty kontrolne |  |  |
| secret, secret store, secrets backend |  | sekret, magazyn sekretów |  |  |
| push (git) |  | wypchnięcie, wypchnąć / wypychać |  | pl: never the loan word pusha/pushe; git push, force push as commands |
| mount |  | montowanie, zamontować |  |  |
| wizard (a new project's) |  | kreator, kreator projektu |  |  |
| guide (a Board part's questions; its button says Wizard) |  | kreator, kreator elementu |  | pl: two different words from tour |
| tour, area tour, task tour, guided tour, Tours |  | przewodnik, przewodnik po obszarze, przewodnik po zadaniu, przewodnik po aplikacji, Przewodniki |  |  |
| item (a file manager's) |  | element |  | pl: a Board part is an element too; no page shows both |
| bridge, relay |  | most, przekaźnik | silta, välitin |  |
| bundle (a board's or session's export file) |  | paczka |  | pl: never pakiet (packages: npm, Debian); --profile's bundle: zbiór dostępów |
| effort (--effort) |  | poziom rozumowania | päättelytaso | pl: Wysiłek reads unnaturally; it is the model's reasoning level. fi: a level the model takes = tukee |
| thinking, reasoning |  | rozumowanie | ajattelu, päättely (Show thinking = Näytä ajattelu) | pl: Show thinking = Pokaż rozumowanie; the verb think stays myśleć |
| policy, Administrator policy |  | zasady (plural), Zasady administratora | käytäntö, Ylläpitäjän käytäntö | pl: as Windows says Zasady grupy; rules = reguły |
| findings |  | znaleziska | löydökset (löydös); security score = turvallisuuspisteet | fi: havainto and tietoturvapisteet dropped |
| storage, storage check, storage rules |  | miejsce na dysku, kontrola miejsca na dysku, reguły miejsca na dysku | tallennustila, tallennustilan tarkistus |  |
| privacy check, live check |  | kontrola prywatności, test na żywo | tietosuojatarkistus, live-tarkistus (Live-tarkistus) |  |
| transcript |  | transkrypt | transkripti |  |
| video (Help > Videos) |  | film, Filmy | video, Videot | pl: wideo only for a camera's or media's video |
| request (HTTP, model) |  | żądanie | pyyntö | pl: a URL's query is zapytanie |
| load / unload (a model) |  | wczytaj / zwolnij (never załaduj, wyładuj) | lataa / poista muistista |  |
| cache, KV cache |  | pamięć podręczna, KV cache | välimuisti, KV-välimuisti |  |
| firewall, name lookup |  | zapora, rozwiązywanie nazw | palomuuri, nimihaku |  |
| draft, placeholder, digest |  | szkic, symbol zastępczy, digest | luonnos, paikkamerkki, tiiviste |  |
| link (a file system's), hex editor |  | dowiązanie (dowiązanie symboliczne), edytor szesnastkowy | linkki (symbolinen linkki), heksaeditori | pl: link only for a URL; fi: hex-editori dropped |
| uninstall |  | odinstalować, odinstalowanie | Poista asennus, asennuksen poisto |  |
| web interface |  | interfejs webowy | verkkokäyttöliittymä |  |
| Cairn's worker, approval prompts (an agent's own) |  | wykonawca, pytania o zgodę | työntekijä, hyväksyntäkyselyt | fi: sandbox-ai's own questions stay kysymykset (hyväksyntäkysymykset) |
| View (menu) / View (the file manager's, F3) |  | Widok / Podgląd | Näytä / Näytä |  |
| Post, Post a task… |  | Zleć, Zleć zadanie… | Lähetä, Lähetä tehtävä… |  |
| Clean up…, Clean up with the caches… |  | Posprzątaj…, Posprzątaj z pamięcią podręczną… | Siivoa…, Siivoa myös välimuistit… |  |
| Make it a team… |  | Przekształć w zespół… | Tee siitä tiimi… |  |
| Focus in Sessions / Show in Sessions |  | Zaznacz w Sesjach / Pokaż w Sesjach | Valitse Istunnot-sivulla / Näytä Istunnot-sivulla | fi: every Show in PAGE = Näytä X-sivulla, Go to PAGE = Siirry X-sivulle (Siirry Päätteet-sivulle) |
| Next (a wizard's) / Forward (a browser's) |  | Dalej / Naprzód | Seuraava / Eteenpäin |  |
| sandbox-ai (the program) |  | sandbox-ai, masculine: Ten sandbox-ai ..., starszy, zaktualizuj go; Ta wersja sandbox-ai …, zaktualizuj ją is the accepted way round; never neuter (sandbox-ai zgłosiło) |  |  |
| your (Twój) |  | twój, twoje ... in lower case |  | pl: capital only at a sentence's start; a section named Your images is Własne obrazy |
| this computer (filled in for {host}) |  | tym komputerze (tr("this computer"), locative); ten komputer (tr("this machine"), nominative); local (ten komputer) (host_choice) | tämä kone, in brackets or after a colon: (tämä kone), kohde: tämä kone | pl: the code slots in both (scripted list: pl-final 2026-11-26): a text that gets the nominative says ({host}) or {host}: where a place is meant (Zajętość dysku: {host}, obraz … nie jest zbudowany ({host})), na {host} only for motion (Kopiowanie {name} na {host}); a text that gets the locative says na {host}, never z {host} or {host} as a subject; local (ten komputer) reads after na as a name with its bracket |
| fingerprint |  | odcisk palca (never odcisk alone) |  | pl decided in the final pass (pl-final) |
| traffic light (a model's support colour) |  | sygnalizacja świetlna (never światło, sygnalizator) |  | pl decided in the final pass (pl-final) |
| prompt injection |  | wstrzyknięcie promptu |  | pl decided in the final pass (pl-final) |
| in place (write, change in place) |  | bezpośrednio (Nadpisz bezpośrednio, Zmień profil bezpośrednio); never w miejscu, na miejscu; checked there = sprawdzony tam |  | pl decided in the final pass (pl-final) |
| compact (old transcripts) |  | kompresuj, kompresja, skompresowane (an agent's context compaction stays kompaktowanie) |  | pl decided in the final pass (pl-final) |
| follow (a link, '..', a symbolic link) |  | przechodzić przez (nie przechodzi się przez dowiązania); follow a run or a log = śledzić |  | pl decided in the final pass (pl-final) |
| checked against (SHA256SUMS, a pin, a key, a recipe) |  | sprawdzany względem |  | pl decided in the final pass (pl-final) |
| right-click |  | kliknięcie prawym przyciskiem; its menu = menu prawego przycisku; never prawy przycisk na X, pod prawym przyciskiem |  | pl decided in the final pass (pl-final) |
| asked first, after asking |  | najpierw pyta, najpierw pytając, pada pytanie, z pytaniem; a chooser's value: z pytaniem; never po pytaniu, o X jest pytanie; a host asked (queried) = odpytywany |  | pl decided in the final pass (pl-final) |
| card (the preset gallery's) |  | kafelek (karta is a tab) |  | pl decided in the final pass (pl-final) |
| writable (a folder, a mount) |  | z prawem zapisu; a short web button may say z zapisem; never zapisywalny |  | pl decided in the final pass (pl-final) |
| list (the verb) |  | wyświetl, pokaż, wypisz, wymienia; never wylistuj, listuje |  | pl decided in the final pass (pl-final) |
| host set (--allow-NAME groups) |  | zbiór hostów (zestaw is the kit only) |  | pl decided in the final pass (pl-final) |
| set (of settings, options) |  | zbiór (zbiór ustawień, zbiory opcji); w zestawie (included) is fine |  | pl decided in the final pass (pl-final) |
| a URL's root (http(s)://HOST/PREFIX) |  | adres bazowy (never katalog główny) |  | pl decided in the final pass (pl-final) |
| trust, trusted |  | zaufaj, ufa; trusted = zaufany (an adjective: nie jest zaufany); no passive of ufać (never zostanie zaufana): czemu zostanie przyznane zaufanie |  | pl decided in the final pass (pl-final) |
| the agent's default (a chooser's value) |  | ustawienie domyślne agenta (never domyślne agenta alone); sandbox-ai's default = domyślne w sandbox-ai |  | pl decided in the final pass (pl-final) |
| a page named in a text |  | strona + the page's name exactly and uninflected: na stronie Serwery MCP, strona Menedżer plików, na stronie Sesje (the web's Starts page too) |  | pl decided in the final pass (pl-final) |
| the reader (gender) |  | no male-only forms: Nie wylogowuj, sesja trwa dalej (never zalogowany, pozostań zalogowany addressed to the reader) |  | pl decided in the final pass (pl-final) |

The user is addressed formally: German Sie (never du); Polish and Finnish as their software does - the
imperative without a pronoun (pl "Wybierz plik", fi "Valitse tiedosto"), never "Pan/Pani".

## Open questions for step 2

0. German: one word for a part of the Board - Teil (most texts, the Help, the tours) or Baustein (the palette's list, the 0.2.13 audit's texts)? Step 1 left both and changed none.

1. Board as a name in Polish and Finnish, or Tablica / Taulu? (German keeps "Board" by the user's choice.)
2. Finnish "sandbox": hiekkalaatikko or the loan word? (fi: hiekkalaatikko, used throughout)
3. Finnish "image": levykuva, kuva or image?
4. Polish "run" (Lauf) as a noun: przebieg, uruchomienie bez zachowania?
5. Companion (pl towarzysz, fi seuralainen) and kit (fi paketti) read naturally? (fi: kit = työkalupakki, the lead's decision)
6. Allowance, canary, taint in Polish and Finnish: keep the English word with an explanation, as German does for
   Taint and Canary?
7. Toolchain in Polish and Finnish.
8. German: the preset cairn-pentest-board's own title (sandbox/presets, not read in step 1) says "Pentest-Brett"; the
   Help quotes it as it is. Board, as Cairn's board is everywhere else?
9. German Login or Anmeldung: the web interface's test forbids a bare "Login" (tests/test_web_i18n.py GLOSSARY); the
   app says Git-Login and Veröffentlichungs-Login, an agent's or a person's login is an Anmeldung. The option label of
   --publish says "Mit Ihren Anmeldungen veröffentlichen" (publish logins): one word for both?

### Finnish: open for a native reviewer (after the review of 2026-11-26)

10. image = levykuva (the lead's decision, kept): the four translators find konttikuva or the loan word image more natural for a container image; levykuva reads as a disk image.
11. Loan words kept as Finnish developers say them: token, push, commit, canary, taint, Board, offline, loopback. Confirm, or name a Finnish word.
12. companion = seuralainen and allowance = lupa ("mihin sillä on lupa") read naturally? (used throughout; glossary still marks them **?**)
13. list: decided in the final pass (2026-11-26): luettelo everywhere (lista dropped; the verb lists = luettelee, luetella), allow-list = sallittujen luettelo; catalog stays katalogi. A native reviewer may prefer lista: one word either way.
14. Refresh and Update are both Päivitä (as the platform says); only the Hosts page has both side by side, where Update is Päivitä sandbox-ai.

### Finnish: the final pass (2026-11-26, fi-final)

- A page named in a text keeps its name uninflected and takes the case on -sivu: Istunnot-sivulla, Päätteet-sivulta,
  Järjestelmän valvonta -sivulla (never Istunnoissa, Päätteistä). Show in PAGE = Näytä X-sivulla, Go to PAGE = Siirry
  X-sivulle; Focus in Sessions = Valitse Istunnot-sivulla (two commands, two labels).
- The host filters "Questions of", "History of" (the answers) and "Sandboxes of" = Kenen kysymykset, Kenen vastaukset,
  Kenen hiekkalaatikot, as their tooltips say "Whose …".
- Keep (a secret, a key, NAME on HOST…) = Säilytä; Save = Tallenna; "for later starts" = myöhempiä käynnistyksiä varten.
- Session files… = Istuntotiedostot…; records (a start's folder) = tietueet; idle = joutilas, the idle TTL = joutoajan TTL.
- chooser (a host's, a pane's) = valitsin; where the options are named beside it (the form's choosers) = valintaluettelot;
  the picker of the … button = valintaikkuna.
- sandbox-ai's own preset titles and categories (sandbox/presets) have no Finnish: the gallery shows them in English, and
  the Help quotes them in English (Hermes with Claude Code as its helper); the app's own presets are Finnish.
- Agents, members and servers are ne/niiden, never he/heidän.
- The web interface's Approvals tabs share the keys Allowed, Refused, Timed out with other texts (singular: Sallittu,
  Hylätty, Aikakatkaistu): its Open is Avoin so that the row agrees; the app's tabs (tab|…) are plural as decided.

## Polish: decided in the review of 2026-11-26 (one translation from seven)

- 1. Board stays the name, inflected as a masculine noun (Boardu, na Boardzie); a name after the noun that names it is
  not inflected (strona Board, widok Board). 4. run = przebieg. 5. companion = towarzysz. 6. canary and taint stay
  loan words (canary: plik-przynęta where it is explained), allowance = dostęp. 7. toolchain stays (toolchainy).
- kit = zestaw, and ruleset became zbiór reguł so that "zbiory reguł, zestawy" in one list cannot be mistaken; preset =
  szablon (memory template: szablon pamięci; the template of a new skill: wzór); bundle = paczka (pakiet is a package).
- Open for a native reviewer: Research (an app preset category) is left as the English word; "Request" vs "Question"
  for an approval (pytanie) and an HTTP request (żądanie) are kept apart, check that no text uses zapytanie for an
  approval again; the shared English key "The board" (tours: the team's task board and the Board) has one Polish text
  (tablica zadań) for both: the English keys need to differ; kept (secrets) is zapisany, kept (starts) zachowany.

## Polish: the final pass (2026-11-26, pl-final)

The seven readers' lists closed on the final labels; every row marked "pl decided in the final pass" above was checked
with a script that lists every text still using the rejected form, and each hit fixed by hand.

- The approval answers: the Help quotes the app's buttons in „…” (as the German Help quotes its buttons): „Zezwól raz”,
  „Zawsze zezwalaj”, „Zawsze, także dla późniejszych sesji”; „Odrzuć na ten przebieg”, „Zawsze blokuj”. The CLI's
  scope values (once, run, always) appear only where a text gives them in `code`.
- {host} fillers: see the row "this computer"; the scripted list of the texts that get a filler is in the final pass's
  report (about 100 keys: 35 get ten komputer, 39 local (ten komputer), 28 tym komputerze or innym hoście).
- Page names after strona: exact and uninflected; Show in Files = Pokaż w Menedżerze plików (the page's name).
- The option label of `--workspace-ro` has its verb: Montuj wszystkie foldery robocze tylko do odczytu (the English has
  one; tests/test_i18n_languages.py quotes it).
- The Hosts tab and the web page Defaults = Domyślne, also in the dialog title Domyślne ({host}); the concept "defaults"
  stays ustawienia domyślne.

Open for a native reviewer:

- zaufany as an adjective (Plik projektu nie jest zaufany) is kept; only the passive (zostanie zaufana) was removed.
- Two patterns for the Give buttons: Przekaż do działającej piaskownicy… and Przekaż piaskownicy na innym hoście…; one
  of them could follow the other.
- The monitor's legend "CPU busy" = CPU zajęte, while prose says zajętość CPU or obciążenie CPU: one word?
- local (ten komputer) after na (Serwery LLM na local (ten komputer)) reads as a name with its bracket: acceptable?
- An agent's context compaction stays kompaktowanie (OpenCode: automatyczne kompaktowanie; Wznawianie: kompaktowanie i
  kontynuacja), while sandbox-ai's own transcript compaction is kompresja.
- The Help's quoted answers in „…” are long in one bullet; a reviewer may prefer the scope words (raz, na przebieg,
  zawsze) with the buttons named once.

## Finnish: notes of the closing pass (2026-11-26)

15. review = tarkistus (the close, 2026-11-26): Code review = Koodin tarkistus, though Finnish developers know
    koodikatselmointi; one word was wanted beside Inspection = Tarkastus. Confirm, or allow katselmointi for code review only.
16. live-tarkistus: the loan prefix live- as Finnish IT writes it (live-lähetys); confirm against "tarkistus oikealla palvelimella".
17. The texts write the keys as Qt's Finnish menus show them, Ins and Del included (Vaihto+Ins, paina Del): Finnish users
    may know Insert and Delete from their keyboards.
18. A text whose {host} may be "tämä kone" says it in brackets ("Laitteita ei voitu lukea (tämä kone): …"): correct
    everywhere, but stiff; better English keys (one text for this machine, one for a host) would let Finnish say tällä koneella.
- chooser on screen (a host's, a pane's, the form's) = valinta / valintaluettelo; the picker of the … button =
  valintaikkuna; valitsin is a command-line option only (changed by fi-close).
### Finnish: the close (2026-11-26, fi-close, after the full read)
Each applied to every Finnish file (a script listed the rejected form, each hit fixed by hand):
- keep (a secret, a key, a value, notes, a HOME, the login a sandbox was started with) = säilyttää, never tallentaa or
  pitää; stored = tallennettu; keep in a state stays pitää (pidä suljettuina, pidä ladattuna, pitää ajan tasalla).
- keeps running = pysyy käynnissä (never jatkaa toimintaansa, jää käyntiin).
- cancel = Peruuta, cancelled = peruutettu, Cancelling… = Peruutetaan…; revoke = peru, revoked = peruttu.
- detach: irrota is a terminal's (Ctrl-b d) and an undocked panel's only; an MCP server, toolchain, workspace or device
  out of a run, live or for its later starts = Ota … pois (Otetaanko … pois?, otettu pois, Kyllä, ota se pois): the web's
  "Detach {server}" (now: its relay closes) and "Take {server} out of" (its later starts) differ by nyt and what follows.
- live check = live-tarkistus, at a sentence's start or as a column Live-tarkistus (a test run against a live server; the
  reading "reaaliaikainen tarkistus" was a real-time check).
- a Board part named in a text: its name uninflected + -osa: Agentti-osa, Tiimi-osa, Palvelu-osa, Laitteet-osa.
- a chooser on screen = valinta / valintaluettelo; valitsin = a command-line option only.
- More (a menu button, an option group) = Muut; More in Help = Lisätietoja ohjeessa (Lisää reads as Add).
- tag (an image's, a model's) = tagi, Tags = Tagit; a macOS file tag stays tunniste (Finder's word).
- takes (an option, a level, a value a server accepts) = tukee.
- per run and per agent = ajoa ja agenttia kohden; per host = isäntää kohden (never kohti); by project = projekteittain.
- read-only: vain luku as a label, in brackets after a name and with -tila; in a sentence vain luettavana, vain luettava,
  vain luettavissa, vain lukien.
- review (the noun) = tarkistus, reviewed = tarkistettu (Code review = Koodin tarkistus); Inspection = Tarkastus.
- Polling (the Settings tab) = Kyselyväli.
- dispatcher (Cairn's, Hermes' kanban) = työnjakaja; välittäjä is the broker, välitin the relay.
- kit in a tight label: pakki (Pakit, muisti, laajennukset; Asenna pakkien laajennukset; oma-pakki); elsewhere
  työkalupakki.
- verdict (the launcher's) = arvio; wins over (an option, your value) = on etusijalla / ohittaa; the strictest decision
  wins = tiukin päätös ratkaisee; the model profile's "your value wins" = arvosi on etusijalla.
- escaped (control characters) = ohjausmerkit näkyviksi muutettuina (escapattu dropped).
- Agent logins for sandboxes = Agenttikirjautumiset hiekkalaatikoille, as the tab Agenttikirjautumiset.
- Give to a running sandbox…: the button Anna hiekkalaatikolle… (shortened for the Kits page); the web's card heading and
  its quotes follow it (Anna hiekkalaatikolle: Git-kirjautuminen tai API-avain); the app's dialog title Give to a running
  sandbox keeps Anna käynnissä olevalle hiekkalaatikolle.
- Set user ID / Set group ID = Setuid / Setgid.
- quotation marks ”…” (never "…" or “…” outside code; a JSON key in code stays "rules").
- a comma before ennen kuin, kunnes, miten, miksi, minne, kumpi when they start a clause (not in minne tahansa, kumman
  tahansa).
- never translated: the update modes (off, notify, download, ask, auto), a value typed into a field or option (none, on,
  off, default, full, minimal, normal ...), the launcher's and a server's own English output (quoted in ”…”), product UI
  of another program (LM Studio: Developer > Server Settings).

## The English closing pass (2026-11-26, en-final)

- this computer / this machine is no longer slotted into {host}: every text that could get it has a whole text of its
  own for this computer (… on this computer / on this machine), its {host} text gets a host's name only. Polish and
  Finnish say both without brackets: na tym komputerze / tällä koneella, na ten komputer / tälle koneelle, z tego
  komputera / tältä koneelta, tego komputera / tämän koneen; a host: na {host}, z {host} / isännällä, isännälle,
  isännältä, isännän {host}. tests/test_host_texts.py keeps it so; its LEFT list names the five texts that read
  naturally with the phrase as a subject or in brackets. The rows "this computer (filled in for {host})" above and the
  Finnish note 18 describe the state before.
- one word: folder (never directory), LLM server (model server went), menu paths with ›, Credentials › VPN and
  Credentials › Identities (tabs, not pages), licence, Questions from; the buttons Show in the File manager and
  Lift every cut… (it asks first).
- keys with a context where one English word meant two things: column|New (the LLM traffic's new messages),
  target|For (what a login or key is for), task|From (who posted a task), model|Tags (a model's; Tags is an image's),
  column|Check, column|Review, row|Start, column|Login (a login name).
- counting texts that counted two things say label: number (Canary events: {count}; runs: {runs}).

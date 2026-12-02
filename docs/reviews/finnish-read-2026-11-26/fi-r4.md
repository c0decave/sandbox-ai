# Finnish read of the app's texts, chunks app-16 to app-20 (reader fi-r4, 2026-11-26)

Every entry under the markers `# == app-16 ==` … `# == app-20 ==` of `projects/sandbox-ai-app/sandbox_ai_app/lang/fi.py`
read one by one against its English (and the German of the short texts, and of a longer one where the English left a
doubt), the code looked up where the text alone did not say where it is shown or what fills its placeholders.

| Chunk | Read | Changed |
|---|---|---|
| app-16 | 395 of 395 | 14 |
| app-17 | 438 of 438 | 17 |
| app-18 | 428 of 428 | 22 |
| app-19 | 387 of 387 | 12 |
| app-20 | 425 of 425 | 18 |

Outside these chunks (asked by the lead): app-02 "Your images on {host} could not be read (sandbox-ai images list), so
the services' images are not checked: {error}" (ui.py about line 1970 fills {host} with tr("this computer")): back to
"Omia levykuviasi ei voitu lukea ({host}) (sandbox-ai images list), …", as its siblings in app-06 and app-07 say it
(it read "isännällä tämä kone").


## Changes

| Chunk | Key (60) | Before | After | Why |
|---|---|---|---|---|
| app-16 | KEY=SECRET per line: KEY gets the secret SECRET of sandbox-a… | KEY=SECRET riville: KEY saa sandbox-ai secretsin salaisuuden SECRET (vain sen nimi säilytetään) | KEY=SECRET, yksi riville: KEY saa salaisuuden SECRET (sandbox-ai secrets; vain sen nimi säilytetään) | style |
| app-16 | Take an MCP server from the selected start now and from its … | Irrota MCP-palvelin valitusta käynnistyksestä nyt ja sen myöhemmistä käynnistyksistä (sandbox-ai mcp detach --live) | Ota MCP-palvelin pois valitusta käynnistyksestä nyt ja sen myöhemmistä käynnistyksistä (sandbox-ai mcp detach --live) | term |
| app-16 | Copy to {host}? | Kopioidaanko kohteeseen {host}? | Kopioidaanko isännälle {host}? | term |
| app-16 | sandbox-ai kits add-plugin: every later start with the kit e… | sandbox-ai kits add-plugin: jokainen myöhempi käynnistys työkalupakin kanssa ottaa sen käyttöön; Asenna työkalupakkien laajennukset lataa sen | sandbox-ai kits add-plugin: jokainen myöhempi käynnistys tällä työkalupakilla ottaa sen käyttöön; Asenna pakkien laajennukset lataa sen | quoted name |
| app-16 | Back (Alt+Left) | Takaisin (Alt+Left) | Takaisin (Alt+Vasen nuoli) | key names |
| app-16 | With --socks, 127.0.0.1:9050 is Tor's SocksPort (curl --sock… | Valinnalla --socks 127.0.0.1:9050 on Torin SocksPort (curl --socks5-hostname); agentin levykuvaan ei tarvita mitään: vieressä oleva Tor-kontti sisältää kaiken. | Valitsimella --socks 127.0.0.1:9050 on Torin SocksPort (curl --socks5-hostname); agentin levykuvaan ei tarvita mitään: vieressä oleva Tor-kontti sisältää kaiken. | term |
| app-16 | Select parts that can be imported (Ctrl, Shift for several) | Valitse tuotavat osat (Ctrl, Shift useita varten) | Valitse tuotavat osat (Ctrl, Vaihto useille) | key names |
| app-16 | An MCP server the bundle names from a catalog whose signatur… | MCP-palvelin, jonka nippu nimeää katalogista, jonka allekirjoitusta ei tarkisteta, hylätään, ellei sitä valita tässä (--unsigned, kuten sandbox-ai mcp import sen ottaa) | MCP-palvelin, jonka nippu nimeää katalogista, jonka allekirjoitusta ei tarkisteta, hylätään, ellei sitä valita tässä (--unsigned, kuten komennossa sandbox-ai mcp import) | style |
| app-16 | No running or kept session of an agent whose login sandbox-a… | Ei käynnissä olevaa tai säilytettyä istuntoa agentilta, jonka kirjautumista sandbox-ai säilyttää. | Ei käynnissä olevaa tai säilytettyä istuntoa agentilla, jonka kirjautumisen sandbox-ai säilyttää. | grammar |
| app-16 | Download sandbox-ai {version} now, check it (SHA256SUMS and … | Ladataanko sandbox-ai {version} nyt, tarkistetaan (SHA256SUMS ja sen allekirjoitus luotetulla avaimella) ja asennetaan? Edellinen versio säilytetään toimintoa Palauta edellinen… varten; käynnissä oleva sovellus tai hiekkalaatikko jatkaa versiolla, jolla se käynnistyi. | Ladataanko sandbox-ai {version} nyt, tarkistetaanko se (SHA256SUMS ja sen allekirjoitus luotetulla avaimella) ja asennetaanko se? Edellinen versio säilytetään toimintoa Palauta edellinen… varten; käynnissä oleva sovellus tai hiekkalaatikko jatkaa versiolla, jolla se käynnistyi. | grammar |
| app-16 | compacted transcripts of {name} ({size}) | agentin {name} tiivistetyt transkriptit ({size}) | tiivistettiin kohteen {name} transkriptit ({size}) | meaning |
| app-16 | {agent} was given at the start of {start}: only a restart ta… | {agent} annettiin käynnistyksen {start} alussa: vain uudelleenkäynnistys poistaa sen. Istunto pysäytetään ja käynnistetään uudelleen ilman sitä (sen keskustelu jatkuu). | {agent} annettiin käynnistyksen {start} alussa: vain uudelleenkäynnistys ottaa sen pois. Istunto pysäytetään ja käynnistetään uudelleen ilman sitä (sen keskustelu jatkuu). | term |
| app-17 | {title}: cancelled. | {title}: peruttu. | {title}: peruutettu. | term |
| app-17 | {count} from its start | {count} sen käynnistyksestä | {count} käynnistyksestä lähtien | meaning |
| app-17 | A folder of the other session's workspace (the path is taken… | Toisen istunnon työkansion kansio (polku on suhteessa siihen) | Toisen istunnon työkansion kansio (polku on suhteellinen siihen nähden) | style |
| app-17 | The variant {name} is built on your image {base}, UNCHECKED:… | Muunnelma {name} rakennetaan omaan levykuvaasi {base}, TARKISTAMATON: hiekkalaatikon oma valvoja (sen palomuuri, yhteyksien välityspalvelin ja hyväksynnät) toimii sen levykuvan ohjelmilla. Suojaustilat high ja paranoid hylkäävät sen. | Muunnelma {name} rakennetaan oman levykuvasi {base} päälle, TARKISTAMATON: hiekkalaatikon oma valvoja (sen palomuuri, yhteyksien välityspalvelin ja hyväksynnät) toimii sen levykuvan ohjelmilla. Suojaustilat high ja paranoid hylkäävät sen. | meaning |
| app-17 | Drop | Hylkää | Poista | meaning |
| app-17 | Group {gid} is not one of your groups. | Ryhmä {gid} ei ole ryhmiäsi. | Ryhmä {gid} ei kuulu ryhmiisi. | grammar |
| app-17 | For | Kenelle | Kohde | meaning |
| app-17 | cannot run | ei voi suorittaa | ei voida suorittaa | grammar |
| app-17 | {model} (named with the server) | {model} (nimetty palvelimen kanssa) | {model} (nimetty palvelimen yhteydessä) | style |
| app-17 | These end with the app: {list}. Sessions keep running (attac… | Nämä päättyvät sovelluksen mukana: {list}. Istunnot jatkavat (liitä uudelleen Päätteet-sivulta tai komennolla sandbox-ai attach NAME). Lopetetaanko? | Nämä päättyvät sovelluksen mukana: {list}. Istunnot jäävät käyntiin (liitä uudelleen Päätteet-sivulta tai komennolla sandbox-ai attach NAME). Lopetetaanko? | style |
| app-17 | Let {run} use more of its host until it ends: {changes}? | Annetaanko ajon {run} käyttää enemmän isännälleen sen loppuun asti: {changes}? | Annetaanko ajon {run} käyttää isäntänsä resursseja enemmän sen loppuun asti: {changes}? | grammar |
| app-17 | Refused now and at every later start of this project, withou… | Hylätään nyt ja tämän projektin jokaisessa myöhemmässä käynnistyksessä kysymättä (Tarkastus › Muistettu › Unohda… poistaa sen; Ctrl+Shift+K) | Hylätään nyt ja tämän projektin jokaisessa myöhemmässä käynnistyksessä kysymättä (Tarkastus › Muistettu › Unohda… poistaa sen; Ctrl+Vaihto+K) | key names |
| app-17 | Refused; not asked again in this run (Ctrl+Shift+D) | Hylätty; ei kysytä uudelleen tässä ajossa (Ctrl+Shift+D) | Hylätty; ei kysytä uudelleen tässä ajossa (Ctrl+Vaihto+D) | key names |
| app-17 | Take {name} out of {start}'s options? Its later starts go wi… | Poistetaanko {name} käynnistyksen {start} valitsimista? Sen myöhemmät käynnistykset ovat ilman sitä. | Otetaanko {name} pois käynnistyksen {start} valitsimista? Sen myöhemmät käynnistykset tehdään ilman sitä. | term |
| app-17 | Forward (Alt+Right) | Eteenpäin (Alt+Right) | Eteenpäin (Alt+Oikea nuoli) | key names |
| app-17 | Live check passed on {date} (sandbox-ai {version}) | Live-tarkistus läpäisty {date} (sandbox-ai {version}) | Reaaliaikainen tarkistus läpäisty {date} (sandbox-ai {version}) | term |
| app-18 | Answer within (seconds) | Vastaus ajassa (sekuntia) | Vastausaika (sekuntia) | style |
| app-18 | its broker had ended without closing it (killed, or the mach… | sen välittäjä oli päättynyt sulkematta sitä (tapettu, tai kone käynnistettiin uudelleen) | sen välittäjä oli päättynyt sulkematta sitä (tapettu tai kone käynnistettiin uudelleen) | typo |
| app-18 | Replace my preset “{name}” (the board came from it) | Korvaa oma pohjani ”{name}” (Board tuli siitä) | Korvaa oma pohjani ”{name}” (Board on luotu siitä) | style |
| app-18 | sandbox-ai kits disable-plugin: declared (and installed) but… | sandbox-ai kits disable-plugin: ilmoitettu (ja asennettu) mutta pois päältä työkalupakin kanssa; voi poistaa käytöstä oletustyökalupakin käyttöön ottaman laajennuksen | sandbox-ai kits disable-plugin: ilmoitettu (ja asennettu), mutta pois käytöstä tällä työkalupakilla; voi poistaa käytöstä oletustyökalupakin käyttöön ottaman laajennuksen | grammar |
| app-18 | sandbox-ai kits enable-plugin: on again in every start with … | sandbox-ai kits enable-plugin: taas käytössä jokaisessa käynnistyksessä työkalupakin kanssa | sandbox-ai kits enable-plugin: taas käytössä jokaisessa käynnistyksessä tällä työkalupakilla | style |
| app-18 | Take this name instead (the characters a name cannot hold as… | Käytä tätä nimeä sen sijaan (merkit, joita nimessä ei voi olla, muotoon '-') | Käytä tätä nimeä sen sijaan (merkit, joita nimessä ei voi olla, korvattu merkillä '-') | meaning |
| app-18 | {host}: cancelled | {host}: peruttu | {host}: peruutettu | term |
| app-18 | Privacy check off: pushes and SSH are not checked | Tietosuojatarkistus pois: pusheja ja SSH:ta ei tarkisteta | Tietosuojatarkistus pois käytöstä: pusheja ja SSH:ta ei tarkisteta | style |
| app-18 | Not opened: {host} is {address}, on this machine or the loca… | Ei avattu: {host} on {address}, tällä koneella tai paikallisverkossa, jota kirjautumisselain ei koskaan tavoita. | Ei avattu: {host} on {address} tällä koneella tai paikallisverkossa, eikä kirjautumisselain tavoita sitä koskaan. | meaning |
| app-18 | the system browser | järjestelmän selaimessa | järjestelmän selain | grammar |
| app-18 | {free} free of {total} | {free} vapaana / {total} | {free} / {total} vapaana | style |
| app-18 | How a token gets here: keep it once with  sandbox-ai secrets… | Miten token tulee tänne: säilytä se kerran komennolla  sandbox-ai secrets set GH_PUSH  (se lukee sen vakiosyötteestä; työpöydällä ilman avainnippua: SANDBOX_AI_SECRETS=file sandbox-ai secrets set GH_PUSH), valitse sitten "tallennettu salaisuus" ja sen nimi. Vielä parempi kaikille projekteille: sandbox-ai git-logins add https://github.com --secret GH_PUSH (välityspalvelin lisää sen, ei tokenia missään hiekkalaatikossa). Julkaisu PyPI:hin, npm:ään, crates.io:hon: sandbox-ai publish-logins add pypi --secret PYPI_TOKEN, sitten käynnistä valitsimella --publish pypi. Useita tilejä: sandbox-ai identities, sitten --identity NAME. | Miten token tulee tänne: säilytä se kerran komennolla  sandbox-ai secrets set GH_PUSH  (se lukee sen vakiosyötteestä; työpöydällä ilman avainnippua: SANDBOX_AI_SECRETS=file sandbox-ai secrets set GH_PUSH), valitse sitten ”tallennettu salaisuus” ja sen nimi. Vielä parempi kaikille projekteille: sandbox-ai git-logins add https://github.com --secret GH_PUSH (välityspalvelin lisää sen, ei tokenia missään hiekkalaatikossa). Julkaisu PyPI:hin, npm:ään, crates.io:hon: sandbox-ai publish-logins add pypi --secret PYPI_TOKEN, sitten käynnistä valitsimella --publish pypi. Useita tilejä: sandbox-ai identities, sitten --identity NAME. | typo |
| app-18 | Not a session the app knows (yet): see Sessions | Ei sovelluksen (vielä) tuntema istunto: katso Istunnot | Ei sovelluksen (vielä) tuntema istunto: katso Istunnot-sivu | quoted name |
| app-18 | Set on the server only (shown, not set by sandbox-ai): | Asetettu vain palvelimella (näytetään, sandbox-ai ei aseta): | Asetettavissa vain palvelimella (näytetään, sandbox-ai ei aseta): | meaning |
| app-18 | No data yet for this model in this agent: its settings for e… | Tälle mallille ei ole vielä dataa tässä agentissa: sen kaikkien agenttien asetukset pätevät. | Tälle mallille ei ole vielä dataa tässä agentissa: sen kaikille agenteille yhteiset asetukset pätevät. | meaning |
| app-18 | The sandbox-ai on {host} is older than 0.1.95: it does not s… | Isännän {host} sandbox-ai on vanhempi kuin 0.1.95: se ei kerro, mitä kansioita ja muuttujia tämä merkintä ottaa. Kirjoita kukin kansio muodossa TARGET=FOLDER – TARGET on polku palvelimen kontin sisällä, FOLDER yksi isännän {host} kansioista (vain luku; FOLDER:rw kirjoitettava). Päivitä {host} (Isännät › Päivitä sandbox-ai) saadaksesi kentät sen sijaan. | Isännän {host} sandbox-ai on vanhempi kuin 0.1.95: se ei kerro, mitä kansioita ja muuttujia tämä merkintä tukee. Kirjoita kukin kansio muodossa TARGET=FOLDER – TARGET on polku palvelimen kontin sisällä, FOLDER yksi isännän {host} kansioista (vain luku; FOLDER:rw kirjoitettava). Päivitä {host} (Isännät › Päivitä sandbox-ai) saadaksesi kentät sen sijaan. | term |
| app-18 | nearest: the choice for {use_case} | lähin: valinta käyttötapaukselle {use_case} | lähin: käyttötarkoituksen {use_case} valinta | term |
| app-18 | Renewable to | Uusittavissa asti | Uusinnan takaraja | style |
| app-18 | The folders could not be created on {host}: {error} | Kansioita ei voitu luoda isännälle {host}: {error} | Kansioita ei voitu luoda isännällä {host}: {error} | term |
| app-16 | A server of your own of another host, copied to {host}: a ca… | Toisen isännän oma palvelimesi, kopioitu isännälle {host}: katalogipalvelin lisätään sinne katalogistaan (sen allekirjoitus tarkistetaan siellä), oma palvelin tarkistetaan siellä kuten mcp.json. Salaisuudet kulkevat vain nimellä; toisen isännän kansiota ei koskaan liitetä sinne kysymättä. | Toisen isännän oma palvelimesi, kopioitu (kohde: {host}): katalogipalvelin lisätään sinne katalogistaan (sen allekirjoitus tarkistetaan siellä), oma palvelin tarkistetaan siellä kuten mcp.json. Salaisuudet kulkevat vain nimellä; toisen isännän kansiota ei koskaan liitetä sinne kysymättä. | host phrase |
| app-16 | A folder of {host}; the other host's {path} is never mounted… | Isännän {host} kansio; toisen isännän polkua {path} ei koskaan liitetä sinne kysymättä (sinä päätät: nimeämäsi kansio liitetään tavallisin varoituksin) | Kansio ({host}); toisen isännän polkua {path} ei koskaan liitetä sinne kysymättä (sinä päätät: nimeämäsi kansio liitetään tavallisin varoituksin) | host phrase |
| app-17 | It is built from {by}'s downloads, published under the {titl… | Se rakennetaan julkaisijan {by} latauksista, jotka on julkaistu lisenssillä {title} ({url}), joka kieltää niiden edelleen jakamisen: sandbox-ai ei toimita niistä mitään, koonti hakee ja tarkistaa jokaisen tiedoston isännällä {host}. Sinua pyydetään hyväksymään lisenssi ennen rakentamista. | Se rakennetaan julkaisijan {by} latauksista, jotka on julkaistu lisenssillä {title} ({url}), joka kieltää niiden edelleen jakamisen: sandbox-ai ei toimita niistä mitään, koonti hakee ja tarkistaa jokaisen tiedoston siellä, missä se rakennetaan ({host}). Sinua pyydetään hyväksymään lisenssi ennen rakentamista. | host phrase |
| app-18 | Add one that {host} has | Lisää sellainen, joka isännällä {host} on | Lisää olemassa oleva ({host}) | host phrase |
| app-18 | Its value is typed here and kept on {host} only (sandbox-ai … | Sen arvo kirjoitetaan tähän ja säilytetään vain isännällä {host} (siellä sandbox-ai secrets set); toisen isännän arvoa ei koskaan lueta | Sen arvo kirjoitetaan tähän ja säilytetään vain siellä ({host}; sandbox-ai secrets set); toisen isännän arvoa ei koskaan lueta | host phrase |
| app-18 | Storage of {name} on {host} | Kohteen {name} tallennustila isännällä {host} | Kohteen {name} tallennustila ({host}) | host phrase |
| app-19 | rule {rule} of {ruleset} | sääntö {rule} joukosta {ruleset} | sääntöjoukon {ruleset} sääntö {rule} | term |
| app-19 | The token proxy takes --git-token-env, --git-token-file or -… | Token-välityspalvelin ottaa valitsimen --git-token-env, --git-token-file tai --git-token-secret, ei --git-credentials. | Token-välityspalvelin tukee valitsimia --git-token-env, --git-token-file ja --git-token-secret, ei valitsinta --git-credentials. | term |
| app-19 | The log in a window of its own, usable while a dialog is ope… | Loki omassa ikkunassaan, käytettävissä myös dialogin ollessa auki (Ctrl+Shift+L) | Loki omassa ikkunassaan, käytettävissä myös dialogin ollessa auki (Ctrl+Vaihto+L) | key names |
| app-19 | Could not add {name} on {host}. | Kohdetta {name} ei voitu lisätä isännälle {host}. | Kohdetta {name} ei voitu lisätä isännällä {host}. | term |
| app-19 | Only while the session runs (a session the app knows: see Se… | Vain istunnon ollessa käynnissä (sovelluksen tuntema istunto: katso Istunnot) | Vain istunnon ollessa käynnissä (sovelluksen tuntema istunto: katso Istunnot-sivu) | quoted name |
| app-19 | Refused; not asked again in this run (Delete, Ctrl+Shift+D) | Hylätty; ei kysytä uudelleen tässä ajossa (Delete, Ctrl+Shift+D) | Hylätty; ei kysytä uudelleen tässä ajossa (Delete, Ctrl+Vaihto+D) | key names |
| app-19 | Open the app's browser (Ctrl+Shift+O), to sign in to a cloud… | Avaa sovelluksen selain (Ctrl+Shift+O) kirjautuaksesi pilvitilaukseen | Avaa sovelluksen selain (Ctrl+Vaihto+O) kirjautuaksesi pilvitilaukseen | key names |
| app-19 | This session's options have the browser (--browser), but the… | Tämän istunnon valitsimissa on selain (--browser), mutta nyt käynnissä oleva ajo käynnistettiin ilman sitä (selain lisättiin myöhemmin – esimerkiksi Boardilla – tai vanhempi sandbox-ai käynnisti sen). Käynnistä istunto uudelleen, jotta se käynnistyy selaimensa kanssa: Käynnistä uudelleen sen päätevälilehden oikean napsautuksen valikosta, tai Pysäytä ja Jatka. | Tämän istunnon valitsimissa on selain (--browser), mutta nyt käynnissä oleva ajo käynnistettiin ilman sitä (selain lisättiin myöhemmin – esimerkiksi Boardilla – tai vanhempi sandbox-ai käynnisti sen). Käynnistä istunto uudelleen, jotta se käynnistyy selaimensa kanssa: Käynnistä uudelleen sen päätevälilehden oikean napsautuksen valikosta tai Pysäytä ja Jatka. | typo |
| app-19 | Copy a server of another host here (sandbox-ai mcp copy): a … | Kopioi toisen isännän palvelin tänne (sandbox-ai mcp copy): katalogipalvelin lisätään täällä katalogistaan, oma palvelin tarkistetaan kuten mcp.json; mitä se ottaa, näytetään ennen kuin mitään kopioidaan | Kopioi toisen isännän palvelin tänne (sandbox-ai mcp copy): katalogipalvelin lisätään täällä katalogistaan, oma palvelin tarkistetaan kuten mcp.json; mitä se vaatii, näytetään, ennen kuin mitään kopioidaan | meaning |
| app-19 | Type the primary password: the secrets stay unlocked for 8 h… | Kirjoita pääsalasana: salaisuudet pysyvät avattuina 8 tuntia tai kunnes Lukitse (sandbox-ai secrets unlock) | Kirjoita pääsalasana: salaisuudet pysyvät avattuina 8 tuntia tai kunnes valitset Lukitse (sandbox-ai secrets unlock) | grammar |
| app-19 | A bundle from elsewhere is passed on, not yours: what a pass… | Muualta tullut nippu on välitetty, ei sinun: mitä välitetty pohja ei saa sisältää, hylätään, eikä mitään kirjoiteta ennen kuin näet sen suunnitelman ja vahvistat sen. Boardia ei käynnistetä. | Muualta tullut nippu on välitetty, ei sinun: mitä välitetty pohja ei saa sisältää, hylätään, eikä mitään kirjoiteta, ennen kuin näet sen suunnitelman ja vahvistat sen. Boardia ei käynnistetä. | typo |
| app-19 | Write the start's folder - its records and its HOME as its a… | Kirjoita käynnistyksen kansio – sen tiedot ja sen HOME sellaisena kuin sen agentti jätti sen – uudeksi arkistoksi; kirjautumiset ja avaimet jätetään pois ja luetellaan ({command}) | Kirjoita käynnistyksen kansio – sen tietueet ja sen HOME sellaisena kuin sen agentti jätti sen – uudeksi arkistoksi; kirjautumiset ja avaimet jätetään pois ja luetellaan ({command}) | term |
| app-20 | Given from Credentials: Git logins › Give to a running sandb… | Annetaan Tunnistetiedot-sivulta: Git-kirjautumiset › Anna käynnissä olevalle hiekkalaatikolle… (tallennettu kirjautuminen tai muuttujasta, salaisuudesta tai tiedostosta) ja Salaisuudet › Anna käynnissä olevalle hiekkalaatikolle… (API-avaimena). Sulkee tämän dialogin; tähän kirjoittamasi säilyy. | Annetaan Tunnistetiedot-sivulta: Git-kirjautumiset › Anna hiekkalaatikolle… (tallennettu kirjautuminen tai muuttujasta, salaisuudesta tai tiedostosta) ja Salaisuudet › Anna hiekkalaatikolle… (API-avaimena). Sulkee tämän dialogin; tähän kirjoittamasi säilyy. | quoted name |
| app-20 | Not reopened (its agent ended, its sandbox runs on: see Sess… | Ei avattu uudelleen (sen agentti päättyi, sen hiekkalaatikko jatkaa: katso Istunnot): {names} | Ei avattu uudelleen (sen agentti päättyi, sen hiekkalaatikko jatkaa: katso Istunnot-sivu): {names} | quoted name |
| app-20 | Type a folder on {host} and press Enter. | Kirjoita kansio isännällä {host} ja paina Enter. | Kirjoita isännän {host} kansio ja paina Enter. | style |
| app-20 | The folder above (Backspace) | Yläkansio (Backspace) | Yläkansio (Askelpalautin) | key names (layout list #11) |
| app-20 | This MCP server serves {name}: it reaches it while it runs o… | Tämä MCP-palvelin palvelee kohdetta {name}: se tavoittaa sen sen ollessa käynnissä tai seuraavassa käynnistyksessä. | Tämä MCP-palvelin palvelee kohdetta {name}, joka tavoittaa palvelimen ollessaan käynnissä tai seuraavassa käynnistyksessään. | style |
| app-20 | cancelled | peruttu | peruutettu | term |
| app-20 | Project: {name} (every run) | Projekti: {name} (jokainen ajo) | Projekti: {name} (kaikki ajot) | style |
| app-20 | The whole loop guard: off switches every layer off | Koko silmukkavahti: pois kytkee jokaisen kerroksen pois | Koko silmukkavahti: off kytkee jokaisen kerroksen pois | kept |
| app-20 | OpenCode: the most steps of its agents before it asks for a … | OpenCode: sen agenttien askelten enimmäismäärä ennen kuin se pyytää tekstivastausta (0: OpenCoden oma) | OpenCode: sen agenttien askelten enimmäismäärä, ennen kuin se pyytää tekstivastausta (0: OpenCoden oma) | typo |
| app-20 | Refused; not asked again in this run (Ctrl+Shift+D, Delete i… | Hylätty; ei kysytä uudelleen tässä ajossa (Ctrl+Shift+D, Delete luettelossa) | Hylätty; ei kysytä uudelleen tässä ajossa (Ctrl+Vaihto+D, Delete luettelossa) | key names |
| app-20 | Not opened: {host} is {address}, on this machine or the loca… | Ei avattu: {host} on {address}, tällä koneella tai paikallisverkossa, jota selain ei koskaan tavoita. | Ei avattu: {host} on {address} tällä koneella tai paikallisverkossa, eikä selain tavoita sitä koskaan. | meaning |
| app-20 | Esc closes this window; Shift+Esc sends Esc to the browser. | Esc sulkee tämän ikkunan; Shift+Esc lähettää Escin selaimelle. | Esc sulkee tämän ikkunan; Vaihto+Esc lähettää Escin selaimelle. | key names |
| app-20 | Registered on {host} by name (another host needs them too): … | Rekisteröity isännälle {host} nimellä (toinen isäntä tarvitsee niitä myös): {names}. | Rekisteröity isännällä {host} nimellä (toinen isäntä tarvitsee niitä myös): {names}. | term |
| app-20 | Its agent is started again inside the sandbox: what it does … | Sen agentti käynnistetään uudelleen hiekkalaatikon sisällä: mitä se juuri nyt tekee, päättyy, sen keskustelu jatkuu. | Sen agentti käynnistetään uudelleen hiekkalaatikon sisällä: mitä se juuri nyt tekee, päättyy; sen keskustelu jatkuu. | style |
| app-20 | Rename the secret {old} to {new}?\n\nIts name is changed in … | Nimetäänkö salaisuus {old} uudelleen: {new}?\n\nSen nimi muutetaan kaikkeen, mitä sandbox-ai säilyttää ja mikä nimeää sen: Git- ja julkaisukirjautumiset, identiteetit, VPN-profiilit, luotettujen projektitiedostojen ja säilytettyjen käynnistysten valitsimet. Mikä nimeää yhä nimen {old} sen jälkeen, kerrotaan (LLM-palvelin, MCP-palvelin, luottamuksesi jälkeen muuttunut projektitiedosto). Käynnissä olevalla hiekkalaatikolla on jo arvo: sille ei muutu mitään. | Nimetäänkö salaisuus {old} uudelleen: {new}?\n\nSen nimi muutetaan kaikessa, mitä sandbox-ai säilyttää ja mikä nimeää sen: Git- ja julkaisukirjautumiset, identiteetit, VPN-profiilit, luotettujen projektitiedostojen ja säilytettyjen käynnistysten valitsimet. Mikä nimeää yhä nimen {old} sen jälkeen, kerrotaan (LLM-palvelin, MCP-palvelin, luottamuksesi jälkeen muuttunut projektitiedosto). Käynnissä olevalla hiekkalaatikolla on jo arvo: sille ei muutu mitään. | grammar |
| app-20 | The new value is for the starts from now on: a sandbox that … | Uusi arvo koskee tästä eteenpäin tehtäviä käynnistyksiä: käynnissä oleva hiekkalaatikko pitää sille annetun (Anna käynnissä olevalle hiekkalaatikolle… antaa sille uuden). | Uusi arvo koskee tästä eteenpäin tehtäviä käynnistyksiä: käynnissä oleva hiekkalaatikko pitää sille annetun (Anna hiekkalaatikolle… antaa sille uuden). | quoted name |
| app-20 | Optimize on {host} | Optimoi isännällä {host} | Optimoi ({host}) | host phrase |
| app-20 | Uninstall sandbox-ai on {host} | Poista sandbox-ai isännältä {host} | Poista sandbox-ai:n asennus isännältä {host} | term |

## Kinds of fault (83 changes in app-16..20)

term 18, style 15, meaning 11, key names 11 (one of them the layout list's #11), grammar 9, host phrase 7, quoted name 6,
typo 5 (the comma before "ennen kuin", a comma before "tai", quotation marks), kept 1.

Patterns: {host} filled with "tämä kone" / "this machine" (board_view.host_words, mcp_copy_view.where,
name_fields.where, ui.py line 667, storage_view, presets.host_label - found by reading every tr() call of these chunks'
keys with an AST script) written with a case ending ("isännällä tämä kone", "Isännän tämä kone kansio") - 7, put in
brackets or "(kohde: {host})"; Shift / Alt+Left / Alt+Right / Backspace written in English where Qt's Finnish menus say
Vaihto, Vasen nuoli, Oikea nuoli, Askelpalautin (10); "on {host}" said "isännälle" (copied / registered / added /
created on a host: 4); the old button "Anna käynnissä olevalle hiekkalaatikolle…" and "Asenna työkalupakkien
laajennukset" quoted (3 texts, 4 quotes); "katso Istunnot" for the page (3); "takes" (an option, an entry's folders)
said "ottaa" (2, now tukee); "Irrota" for taking an MCP server out of a start (Ota … pois, as the glossary says);
"cancelled" = peruutettu (3, below).

The five worst (before → after):

- "Add one that {host} has" (ui.py fills {host} with tr("this computer")), and six more texts of the kind: "Lisää
  sellainen, joka isännällä {host} on" (reads "joka isännällä tämä kone on") → "Lisää olemassa oleva ({host})";
  "Storage of {name} on {host}" → "Kohteen {name} tallennustila ({host})"; "A folder of {host}; …" (Isännän tämä kone
  kansio) → "Kansio ({host}); …"; "Optimize on {host}" → "Optimoi ({host})".
- "The variant {name} is built on your image {base}, UNCHECKED: …": "rakennetaan omaan levykuvaasi {base}" (built
  INTO your image) → "rakennetaan oman levykuvasi {base} päälle".
- "Drop" (the button of "Drop the extension of {name}?", images_page.py): Hylkää (that is Deny / Discard) → Poista, as
  its title "Poista lisäkerros" says.
- "For" (the Credentials' Given-to-sandboxes column, whose cells are the URL or secret a login is for; also the agents
  row of the agent-parts import): Kenelle (to whom) → Kohde.
- "Let {run} use more of its host until it ends: {changes}?": "Annetaanko ajon {run} käyttää enemmän isännälleen"
  (no sense: "more to its host") → "Annetaanko ajon {run} käyttää isäntänsä resursseja enemmän sen loppuun asti".

Re-keyed entries of the English read (en-d: 31 in these chunks): all read with special care. Changed among them:
"Live check passed on {date}" (not re-keyed, but see below), "The sandbox-ai on {host} is older than 0.1.95 …" (ottaa
→ tukee), "Not a session the app knows (yet): see Sessions" (Istunnot-sivu). The Finnish of the others reads right
("Limits used now" = Rajojen käyttö nyt, "Members and task board" = Jäsenet ja tehtävätaulu, "Which refusals to show,
by their reason", "Hosts whose TLS is not opened", "Destructive shell commands", "Open the log's folder in the File
manager" = … Tiedostonhallinta-sivulla (the page rule), the two team's-task-board texts, the Tailscale node text).

Checked over all five chunks besides the reading (scan script): no "Shift", "Backspace", "Alt+Left/Right" left; no old
button wording; every "valitsin" is a command-line option; "taulu" only in tehtävätaulu, Cairn-taulu and taulukko; no
"tallentaa" for keep (a stored secret / login stays "tallennettu": stored); every plural dict has the partitive in
its other form.

## Cancelled and revoked

Changed here (cancelled = peruutettu, from Peruuta): "{title}: cancelled." (app-17), "{host}: cancelled" (app-18),
"cancelled" (app-20). Revoked stays peruttu ("Take back the answer just given" = Peru …, "Take the approval back" = Peru
hyväksyntä). Still "peruttu" for cancelled in other chunks (for their readers or the lead):

- app-06 "Cancelled after the copy: the source was kept." (Peruttu kopioinnin jälkeen: …)
- app-06 "Cancelled: the step still waits for the file system; …" (Peruttu: …)
- app-08 "Search cancelled." (Haku peruttu.)
- app-09 "Cancelled: what was found until then is listed." (Peruttu: …)
- app-12 "Cancelled." (Peruttu.) - beside app-10 "Revoked." (Peruttu.), the pair the lead named
- app-12 "Cancelled: the connection to {host} was ended; SSH… connects again." (Peruttu: …)
- app-13 "{title}: cancelled. What sandbox-ai did up to then stays; …" ({title}: peruttu. …)

app-04 "Copies are cancelled …" already says peruutetaan.

## Found outside my chunks (not changed)

- {host} = tr("this machine") with a case ending: app-11 "the image of {name} is not built on {host} → built (about 5
  minutes, …)" (kohteen {name} levykuvaa ei ole rakennettu isännällä {host} …) and app-05 "the VPN profile {name} is
  not on {host} → made a Tor profile …" (VPN-profiilia {name} ei ole isännällä {host} …): prerequisites.py line 1068
  fills both with `where = tr("this machine") if host == LOCAL`, so they read "isännällä tämä kone" for a local start.
- app-13 "Live check failed on {date} (sandbox-ai {version}): {why}" says Live-tarkistus; the glossary (and app-02
  "live check") say reaaliaikainen tarkistus, which its sibling "Live check passed on {date}" (app-17) says now.
- app-15 "Folders visited recently in this pane, the latest first (Alt+Down)": Alt+Down → Alt+Alanuoli (Qt's name).
- fi_help.py "Alt+Left, or the mouse's back button." = "Alt+Vasen …": Qt says "Alt+Vasen nuoli"; the line above it
  ("- Back and Forward: … Alt+Left and Alt+Right …") too.
- sandbox/web/lang/fi.js "Renewable to" (Uusittavissa asti), "Optimize on {host}" (Optimoi isännällä {host}), "For"
  (Kenelle): the web's copies of app texts changed here - they follow when i18n_web_from_app.py runs; its own "For
  (empty: each part's own agent)" = Kenelle … may stay (there it is only the agents).

## Glossary: proposals

| Term | Proposal | Why |
|---|---|---|
| key names | add Left/Right/Down = Vasen nuoli, Oikea nuoli, Alanuoli (Alt+Vasen nuoli), as Qt's qtbase_fi names them | fi-r1/fi-r2 settled Up, Backspace, Space, Shift; the arrows were left |
| cancelled / revoked | cancelled = peruutettu (Peruuta), revoked = peruttu (peru) | the lead's decision for this read: write it into the glossary so later texts follow |
| takes (an option, an entry's folders and variables, a level) | tukee | extends fi-r1's note on levels; "ottaa" reads as "takes away" |
| live check | Live-tarkistus? | "reaaliaikainen tarkistus" (decided, applied here) says "real-time check"; the check is a test run against a live server. Not changed: one word either way |
| records (a start's folder) | tietueet (decided) - used now in "Write the start's folder - its records …" | was "tiedot" |

## English texts that are wrong or unclear

| Key | Why |
|---|---|
| Add one that {host} has; Storage of {name} on {host}; Optimize on {host}; A folder of {host}; …; A server of your own of another host, copied to {host}: …; It is built from {by}'s downloads … each file on {host}; Its value is typed here and kept on {host} only … | {host} is filled with tr("this computer") / tr("this machine") for a local one: a language with cases cannot say "on {host}" for both; fi uses brackets now. "on this machine" needs its own text (as fi-r2 asked for the "Your images on {host}" texts) |
| For | one key for the Credentials' column (what a login or key is for: a URL, a host) and the agent-parts import's row (which agents): German "Für" fits both, Finnish needs two words - a `context|` would part them |
| {count} from its start | shown after "{count} destinations allowed during this run, ": "from its start" means "since its start" (allowed at its start) - say "{count} given at its start" |
| Renewable to | a label before a date: "Renewable until" |
| Not known how much was saved on {host}: {error}. … | "saved" (written? kept?) is unclear without the dialog: the defaults saved on the host |

## Tests

After each chunk `scripts/i18n_coverage.py --check --language fi`: every area 100 %, no problem. At the end
`tests/test_i18n_languages.py tests/test_i18n.py tests/test_explanations.py`: 69 passed.

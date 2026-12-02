# Polish full read of the Help, chunks help-01 and help-02 (reader pl-r5, 2026-11-26)

Every entry under the markers `# == help-01 ==` and `# == help-02 ==` of projects/sandbox-ai-app/sandbox_ai_app/lang/pl_help.py read in full, to its last word, against its English line and the German line that `i18n_catalog.entries("help")` pairs with it. Every label the English quotes (page, tab, button, menu, setting, part, column, state, use case) was looked up in i18n.TEXTS → lang/pl.py (and labels.py → lang/pl_labels.py) as they are now; Help section titles in lang/pl_help.py. Glossary decisions applied, not reopened. Before/after give the changed part of the line (the whole line is the key).

| Chunk | Read | Changed |
|---|---|---|
| help-01 | read 353 of 353 | changed 67 |
| help-02 | read 314 of 314 | changed 57 |
| all | read 667 of 667 | changed 124 |

## Changes

| Chunk | Key (60) | Before | After | Why |
|---|---|---|---|---|
| help-01 | - The agents that run are marked on their parts (● live); t… | proponują Także na Boardzie | proponują Dodaj też do Boardu | quoted name |
| help-01 | The buttons act on the selected start row and follow its ki… | te same polecenia, z nazwy, | te same polecenia, z nazwami, | meaning (z nazwy = nominally) |
| help-01 | - Add workspace… mounts a folder or a single file of the st… | (o zapis jest pytanie) | (wtedy najpierw pyta) | style |
| help-01 | - Security mode (the right-click menu of a running start, a… | jako "… i uruchom ponownie" | jako „… i uruchom ponownie” | typo (quotation marks) |
| help-01 | - Security mode (the right-click menu of a running start, a… | pokazuje wtedy "tryb high" | pokazuje wtedy „tryb high” | typo (quotation marks) |
| help-01 | - Optimize… (Sessions, beside Disk usage…; on the Hosts pag… | Zaznacz, co zrobić, i Zastosuj wybrane… | Zaznacz, co zrobić, i naciśnij Zastosuj wybrane… | grammar (verb missing) |
| help-01 | - Deny for this run refuses it until the run ends; Deny onc… | więc następna próba zostanie zapytana | więc przy następnej próbie znów pyta | meaning (a try is not asked) |
| help-01 | - Browser: NAME is the sandbox's own browser (`--browser`) … | jej prawy przycisk otwiera ją | kliknięcie prawym przyciskiem otwiera ją | meaning (its right click) |
| help-01 | In a session (tmux): tmux's mouse support is off, so the mo… | kładzie to do schowka | umieszcza to w schowku | style |
| help-01 | - The Safeguards tab lists everything a safeguard refused o… | kontrola prywatności pushy | kontrola prywatności wypchnięć | term (push = wypchnięcie) |
| help-01 | - The left chooser also lists the sandboxes of sandbox-ai's… | - Lewy wybór pokazuje | - Lista wyboru po lewej pokazuje | style |
| help-01 | - The left chooser also lists the sandboxes of sandbox-ai's… | przy wyświetleniu strony i po Odśwież; | przy wyświetleniu strony i po naciśnięciu Odśwież; | grammar |
| help-01 | Kits & plugins shows every kit: sandbox-ai's own kit and th… | O każdą zmianę jest pytanie z nazwą hosta i zestawu; | Przed każdą zmianą aplikacja pyta, podając host i zestaw; | style |
| help-01 | The tab This machine's agents (Agents of HOST with a host c… | Zaznacz kilka z Ctrl lub Shift, | Zaznacz kilka, trzymając Ctrl lub Shift, | style |
| help-01 | The tab This machine's agents (Agents of HOST with a host c… | a o każdy import jest pytanie. | a przed każdym importem aplikacja pyta. | style |
| help-01 | The tab This machine's agents (Agents of HOST with a host c… | Dowiązanie symboliczne wychodzące z folderu agenta nigdy nie jest śledzone; | Przez dowiązanie symboliczne wychodzące z folderu agenta aplikacja nigdy nie przechodzi; | term (follow a link = przechodzić przez) |
| help-01 | The tab This machine's agents (Agents of HOST with a host c… | na sekrety idzie tylko wtedy, | na sekrety jest importowany tylko wtedy, | style |
| help-01 | From another host… copies a server of yours from another ho… | a o kopię jest pytanie: | a przed kopiowaniem aplikacja pyta: | style |
| help-01 | Models on the server… on the LLM servers page (also for a h… | num_ctx z jego parametrów; Ollama także czas, | num_ctx z jego parametrów; w Ollamie także czas, | grammar |
| help-01 | - Claude Code's tools: those local models never used (Agent… | pole elementu LLM "Narzędzia Claude Code dla lokalnego modelu": | pole elementu LLM „Narzędzia Claude Code dla lokalnego modelu”: | typo (quotation marks) |
| help-01 | Beside it the box "What we know" says in short bullets what… | ramka "Co wiemy" mówi | ramka „Co wiemy” mówi | typo (quotation marks) |
| help-01 | Beside it the box "What we know" says in short bullets what… | prawy przycisk ją kopiuje | kliknięcie prawym przyciskiem ją kopiuje | meaning (right-click) |
| help-01 | See the light of your models | Zobacz światła swoich modeli | Zobacz sygnalizację świetlną swoich modeli | term (traffic light, as the section title) |
| help-01 | sandbox-ai's local-model research also measures use cases: … | kodowanie i debugowanie, zachowanie w piaskownicy | programowanie i debugowanie, zachowanie piaskownicy | quoted name (the use cases' labels) |
| help-01 | sandbox-ai's local-model research also measures use cases: … | niezaufane dane wejściowe (strony | niezaufane wejście (strony | quoted name (the use cases' labels) |
| help-01 | sandbox-ai's local-model research also measures use cases: … | research w sieci, code review, | wyszukiwanie w sieci, przegląd kodu, | quoted name (the use cases' labels) |
| help-01 | sandbox-ai's local-model research also measures use cases: … | "zmierzone" opiera się | „zmierzone” opiera się | typo (quotation marks) |
| help-01 | sandbox-ai's local-model research also measures use cases: … | "z innych zadań" na innych | „z innych zadań” na innych | typo (quotation marks) |
| help-01 | sandbox-ai's local-model research also measures use cases: … | mówi "jeszcze brak danych" | mówi „jeszcze brak danych” | typo (quotation marks) |
| help-01 | A recommendation is a pair: a model and the agent (harness)… | "niezaufane dane: Ornith-35B × Claude Code" | „niezaufane wejście: Ornith-35B × Claude Code” | quoted name / quotation marks |
| help-01 | A recommendation is a pair: a model and the agent (harness)… | tabela "Polecane pary" | tabela „Polecane pary” | typo (quotation marks) |
| help-01 | A recommendation is a pair: a model and the agent (harness)… | ("niezmierzone dla tego zastosowania", w agencie, w którym ich światło jest najlepsze) | („niezmierzone dla tego zastosowania”, w agencie, w którym ich sygnalizacja świetlna wypada najlepiej) | term (traffic light) / quotation marks |
| help-01 | A recommendation is a pair: a model and the agent (harness)… | przy niezaufanych danych (untrusted-input | przy niezaufanym wejściu (untrusted-input | quoted name (the use case) |
| help-01 | A recommendation is a pair: a model and the agent (harness)… | ("... najlepiej zmierzony w Claude Code; w OpenCode: częściowo" | („... ma najlepszy wynik pomiaru w Claude Code; w OpenCode: częściowo” | quoted name (the note's text) / quotation marks |
| help-01 | - New variant… makes a copy of an agent's image with its ow… | a Zbuduj buduje wariant jako jeden ( | a Zbuduj buduje wariant pod tą nazwą ( | meaning |
| help-01 | - Stop… ends every member and the task board; Delete… also … | kończy każdego członka i tablicę zadań | zatrzymuje wszystkich członków i tablicę zadań | style |
| help-01 | - Administrator policy: one line on `/etc/sandbox-ai/policy… | Pokaż… otwiera go w całości | Pokaż… pokazuje je w całości | grammar (zasady: plural) |
| help-01 | Press a Start button below the text, or F1 on any page. | Naciśnij przycisk Uruchom pod tekstem | Naciśnij przycisk Rozpocznij pod tekstem | quoted name (Start: {tour} = Rozpocznij: …) |
| help-01 | The current project's name is shown large at the top, and i… | zaufany, zmieniony od zaufania, niezaufany | zaufany, zmieniony od czasu zaufania, niezaufany | style (as the app's state) |
| help-01 | - Lists and tables: Ctrl+click adds a row to the selection,… | nieaktywne mówi dlaczego) | nieaktywne polecenie mówi, dlaczego) | grammar |
| help-01 | - A download is asked about first: the bar names the file, … | - O pobieranie jest najpierw pytanie: | - Przed pobraniem aplikacja najpierw pyta: | style |
| help-01 | Operator mode opens a window of its own for ONE sandbox: on… | (przycisk lub prawy przycisk na uruchomieniu) | (przycisk lub kliknięcie uruchomienia prawym przyciskiem) | style |
| help-01 | - Network › What it refused: what it was refused and why, w… | z Zezwól na ten przebieg, Zawsze | z Zezwól na czas tego przebiegu, Zawsze | quoted name |
| help-01 | Seeing `root` inside is expected: it maps to your user on t… | Widok `root` w środku jest oczekiwany: | To, że w środku widać `root`, jest normalne: | style |
| help-01 | - `medium` (default): the agent's provider only; exactly a … | dokładnie uruchomienie bez `--mode`. | to samo co uruchomienie bez `--mode`. | meaning |
| help-01 | - A session's name that is taken: before a start under a se… | sesja bez terminala: mówione przed czymkolwiek, z Podłącz | sesja bez terminala: aplikacja mówi o tym, zanim cokolwiek się uruchomi, z Podłącz | grammar |
| help-01 | - When the launcher refuses a start all the same, its own w… | jego własne słowa stoją w wierszu nad terminalem | jego własne słowa widać w wierszu nad terminalem | style |
| help-01 | - by name only: secrets, host variables, identities and VPN… | - tylko z nazwy: sekrety | - tylko jako nazwy: sekrety | meaning (z nazwy = nominally) |
| help-01 | - by name only: secrets, host variables, identities and VPN… | jak je tam utrzymać ( | jak je tam zapisać ( | term (keep a secret = zapisz) |
| help-01 | Never in a bundle: a secret's value, a token, a password, a… | są pomijane i wymieniane z nazwy) | są pomijane i wymieniane) | style |
| help-01 | Never in a bundle: a secret's value, a token, a password, a… | jest wstrzymywana i pytana przy imporcie. | jest pomijana, a import o nią pyta. | grammar (a value is not asked) |
| help-01 | Logins and keys are visible by default: a file that looks l… | Zaznaczenie go najpierw pyta, z ostrzeżeniem, i dopiero wtedy pokazuje | Po jego zaznaczeniu aplikacja najpierw pyta, z ostrzeżeniem, i dopiero wtedy pokazuje | grammar |
| help-01 | A cut only takes away: it never opens anything the run may … | a wyszukiwania nazw liczą się jako internet. | a rozwiązywanie nazw liczy się jako internet. | term (name lookup) |
| help-01 | A cut only takes away: it never opens anything the run may … | nic nie jest otwierane poza Torem czy VPN. | nic nie jest otwierane z pominięciem Tora czy VPN. | meaning (past Tor = bypassing it) |
| help-01 | `--ask allow` (Always allow everything) asks nothing: every… | "dozwolone automatycznie" | „allowed automatically” | kept (sandbox-ai records it in English) / quotation marks |
| help-01 | `--ask allow` (Always allow everything) asks nothing: every… | blokujące ustalenia kontroli prywatności | blokujące znaleziska kontroli prywatności | term (findings = znaleziska) |
| help-01 | A canary is a decoy: a file that looks like a credential, p… | prompt injection, złośliwy | wstrzyknięcie promptu, złośliwy | term (prompt injection) |
| help-01 | See what was touched | Zobacz, co zostało ruszone | Zobacz, czego dotknięto | style |
| help-01 | - **A name the registry does not know, or a package younger… | o jego pobranie jest pytanie w trybach | o jego pobranie pada pytanie w trybach | style |
| help-01 | - What the agents on this machine (or on a host) have set u… | nic nie jest śledzone poza folder agenta; | nigdy nie wychodzi się poza folder agenta; | term (follow, never śledzić) |
| help-01 | Each ruleset decides on its own and the strictest decision … | odrzuć przed pytaj przed zezwól. | deny przed ask przed allow. | kept (the rules' values) |
| help-01 | Each ruleset decides on its own and the strictest decision … | Reguły egzekwuje proxy połączeń i przekaźnik | Reguły egzekwują proxy połączeń i przekaźnik | grammar |
| help-01 | - Pushes: invisible characters and changed CI workflows, ed… | więc push najpierw pyta. | więc przed wypchnięciem pada pytanie. | term (push = wypchnięcie) |
| help-01 | A sandbox has no screen unless you give it one: a virtual d… | dopóki go nie dasz: | dopóki jej go nie dasz: | grammar |
| help-01 | - Its display: a virtual screen whose VNC server listens on… | (Sesje: przycisk lub prawy przycisk na działającym uruchomieniu; prawy przycisk na karcie jego sesji) pokazuje go jako kartę Terminali, "Przeglądarka: NAME", | (Sesje: przycisk lub kliknięcie działającego uruchomienia prawym przyciskiem; kliknięcie karty jego sesji prawym przyciskiem) pokazuje go jako kartę na stronie Terminale, „Przeglądarka: NAME”, | quoted name / style / quotation marks |
| help-01 | - Its display: a virtual screen whose VNC server listens on… | Prawy przycisk na tej karcie otwiera ją | Kliknięcie tej karty prawym przyciskiem otwiera ją | style |
| help-01 | What you type in it, passwords too, passes the run's connec… | strony mogą ją rozpoznać po odcisku i powiązać | strony mogą ją rozpoznać po odcisku palca i powiązać | term (fingerprint = odcisk palca) |
| help-01 | Keep your key | Zachowaj swój klucz | Zapisz swój klucz | term (keep a key = zapisz) |
| help-01 | - Its model: its Nous Portal login (`sandbox-ai login herme… | zachowane dla każdej piaskownicy Hermesa | zapisane dla każdej piaskownicy Hermesa | term (a kept login = zapisany) |
| help-01 | - sandbox-ai pins part of its settings in `/etc/qwen-code/s… | (w upstreamie do Alibaba Cloud RUM) | (w upstreamie włączone, wysyłane do Alibaba Cloud RUM) | meaning (on upstream: missing) |
| help-01 | - How the workers are reached: Cairn's dispatcher, in its o… | - Jak osiągani są wykonawcy: | - Jak dociera się do wykonawców: | style |
| help-01 | - `sandbox-ai web serve` runs it on `https://localhost:8443… | i wypisuje odcisk jego certyfikatu. | i wypisuje odcisk palca jego certyfikatu. | term (fingerprint = odcisk palca) |
| help-01 | It serves HTTPS only, on `127.0.0.1` unless `--listen` says… | każdy argument cytowany osobno. | każdy argument osobno ujęty w cudzysłów. | style |
| help-01 | `sandbox-ai hosts` manages other machines, or Proxmox LXC c… | których sandbox-ai ten steruje przez SSH. | których sandbox-ai jest sterowany stąd przez SSH. | grammar |
| help-01 | - `team show` lists members, their state and the task board… | `team stop` kończy każdego członka i tablicę zadań | `team stop` zatrzymuje wszystkich członków i tablicę zadań | style |
| help-01 | - Before the first member starts, a member's agent without … | agent członka bez logowania tutaj (w magazynie logowań sandbox-ai lub na tym komputerze) jest pytany w terminalu - `sandbox-ai login AGENT`, zachowane dla każdej późniejszej piaskownicy tego agenta, logowanie urządzenia Codex z jego stroną i kodem - inaczej wymieniany z nazwy; | o logowanie agenta członka, którego tu brak (w magazynie logowań sandbox-ai lub na tym komputerze), pada pytanie w terminalu - `sandbox-ai login AGENT`, zapisane dla każdej późniejszej piaskownicy tego agenta, logowanie urządzenia Codex z jego stroną i kodem - inaczej jest ono wymieniane; | meaning (the login is asked for, not the agent) / term (zapisane) |
| help-01 | - files:ro:PATH and files:rw:PATH: the peer's files below P… | O każdy zapis jest pytanie na stronie Zatwierdzenia, | O każdy zapis pada pytanie na stronie Zatwierdzenia, | style |
| help-01 | Only you make, widen or end a bridge; it never reaches a th… | Tworzenie ostrzega, gdy dane | Przy tworzeniu pada ostrzeżenie, gdy dane | style |
| help-01 | - In the sandbox, Git hooks warn at commit and refuse a pus… | też wstrzymuje każdy push przez HTTP(S) | też wstrzymuje każde wypchnięcie przez HTTP(S) | term (push = wypchnięcie) |
| help-01 | Two kinds of file move under it too: OpenVPN profiles (`~/.… | przy keyringu kluczem w nim trzymanym | przy keyringu kluczem w nim zapisanym | term (a kept key = zapisany) |
| help-01 | Two kinds of file move under it too: OpenVPN profiles (`~/.… | tokeny do wypychania zachowane przez kreator | tokeny do wypychania zapisane przez kreator | term (kept = zapisany) |
| help-01 | Changing one: a value is replaced by keeping its name again… | i przenosi ją przez każde logowanie, tożsamość, profil VPN, zaufany plik projektu i zachowane uruchomienie, które go wskazuje | i zmienia ją w każdym logowaniu, tożsamości, profilu VPN, zaufanym pliku projektu i zachowanym uruchomieniu, które go wskazuje | meaning |
| help-01 | Changing one: a value is replaced by keeping its name again… | zmieniają wpis na miejscu. | zmieniają wpis bezpośrednio. | term (in place = bezpośrednio) |
| help-01 | Keys, tokens and logins kept on this computer and handed to… | Klucze, tokeny i logowania z tego komputera; | Klucze, tokeny i logowania zapisane na tym komputerze; | meaning (kept) |
| help-01 | - `egress-denied.jsonl`: each dropped destination and each … | i każde wyszukanie niedozwolonej nazwy. | i każda próba rozwiązania niedozwolonej nazwy. | term (name lookup) |
| help-01 | `sandbox-ai gc` and its daily pass remove the logs older th… | pobieranie przez rozmiar i digest | pobrany plik - przez rozmiar i digest | meaning |
| help-01 | What runs has updates of its own (`sandbox-ai outdated`, Se… | (Uruchom ponownie na stronie MCP, | (Uruchom ponownie na stronie Serwery MCP, | quoted name (page) |
| help-01 | Logins and keys are visible by default: a file that looks l… | - z nazwy (~/.git-credentials | - po nazwie (~/.git-credentials | meaning (z nazwy = nominally) |
| help-01 | Logins and keys are visible by default: a file that looks l… | albo, w pamięci, z treści ( | albo, w pamięci, po treści ( | style |
| help-01 | - a ceiling for one answer (max_tokens: 8,192 for Devstral,… | której model nie umiał zakończyć | której model nie potrafił zakończyć | style |
| help-01 | - **What is asked:** the preset's ruleset asks before anyth… | - **O co jest pytanie:** | - **O co pyta:** | style |
| help-01 | - **What is asked:** the preset's ruleset asks before an ap… | - **O co jest pytanie:** | - **O co pyta:** | style |
| help-02 | - Stop, Stop all, a terminal tab's Close, a team's Stop and… | Zatrzymaj zespołu i Usuń członka pokazują | Zatrzymaj i Usuń członka w zespole pokazują | grammar |
| help-02 | - Preset, with Gallery… beside it: the presets of the chose… | to, co szablon zostawia do uzupełnienia, jest pytane w krótkim formularzu, który proponuje | o to, co szablon zostawia do uzupełnienia, pyta krótki formularz, który proponuje | grammar |
| help-02 | - Start starts it in a terminal tab of the app or in your t… | (domyślnie włączone, nazwana nazwą kodową, | (domyślnie włączona, z nazwą kodową, | grammar |
| help-02 | - Start starts it in a terminal tab of the app or in your t… | ponownie podłączyć z Sesji lub Terminali. | ponownie podłączyć ze strony Sesje lub Terminale. | quoted name (pages) |
| help-02 | - The inspector edits the selected part with the launcher's… | Kliknij ustalenie, aby | Kliknij znalezisko, aby | term (findings = znaleziska) |
| help-02 | - The inspector edits the selected part with the launcher's… | a ustalenie dotyczące jednej | a znalezisko dotyczące jednej | term (findings = znaleziska) |
| help-02 | - The inspector edits the selected part with the launcher's… | przesunięty lub zmieniony wraca | przesunięty lub o zmienionym rozmiarze wraca | meaning (resized) |
| help-02 | The Agent part's check box Tell the agent what its sandbox … | Po przejściu z sesji w Terminalach lub Sesjach Board | Po przejściu z sesji na stronie Terminale lub Sesje Board | quoted name (pages) |
| help-02 | The hosts are read about every 10 seconds while the page is… | z “ostatnio widziany N s temu” | z „ostatnio widziany N s temu” | typo (quotation marks) |
| help-02 | - While it runs: Allow… and Revoke… change what the sandbox… | prowadzi tam do Danych logowania, które je dają) | prowadzi tam do strony Dane logowania, która je daje) | quoted name (page) |
| help-02 | - Agents ▸ (also in a terminal tab's While it runs): Add ag… | (także w W trakcie działania karty terminala) | (także w menu W trakcie działania karty terminala) | grammar |
| help-02 | - Agents ▸ (also in a terminal tab's While it runs): Add ag… | co otwiera, jest mówione najpierw; | najpierw pada, co otworzy; | grammar |
| help-02 | - Allowed and Refused can be changed during the run: Always… | (tam, gdzie to się zachowuje: | (gdzie to jest zachowywane: | style |
| help-02 | - Allowed and Refused can be changed during the run: Always… | twoje własne reguły na miejscu, | twoje własne reguły bezpośrednio, | term (in place = bezpośrednio) |
| help-02 | - Allowed and Refused can be changed during the run: Always… | ani niczego poza Torem. | ani niczego z pominięciem Tora. | meaning (past Tor = bypassing it) |
| help-02 | - Codex (its device sign-in, `--device-auth`; also Hermes' … | terminal potem kończy sam, a okno | terminal potem sam kończy logowanie, a okno | meaning |
| help-02 | - Codex (its device sign-in, `--device-auth`; also Hermes' … | przeglądarka jest tego komputera. | przeglądarka należy do tego komputera. | style |
| help-02 | - The MCP tool pins tab lists the tool definitions pinned p… | Karta Przypięcia narzędzi MCP wymienia | Karta Przypięcia MCP wymienia | quoted name (the tab, shortened) |
| help-02 | History draws CPUs and memory of the run or project selecte… | i Wszystkie przebiegi (CPU i pamięć | i Wszystkie (CPU i pamięć | quoted name (the tab, shortened) |
| help-02 | History draws CPUs and memory of the run or project selecte… | "zwiększ --memory do 12g: szczyt 7,8 z 8 GiB", "zatrzymaj bezczynną sesję web: 3,2 GiB przez 2 h; jest zachowana" | „zwiększ --memory do 12g: szczyt 7,8 z 8 GiB”, „zatrzymaj bezczynną sesję web: 3,2 GiB od 2 h; zostaje zachowana” | quoted name (the warning's text) / quotation marks |
| help-02 | A right click on a run leads on: Go to Terminals shows its … | Prawy przycisk na przebiegu prowadzi dalej: | Kliknięcie przebiegu prawym przyciskiem prowadzi dalej: | style |
| help-02 | - Search (Ctrl+Shift+F, the magnifying glass beside a pane'… | są pod listą i pod jej prawym przyciskiem. | są pod listą i w jej menu prawego przycisku. | style |
| help-02 | - Search (Ctrl+Shift+F, the magnifying glass beside a pane'… | Dowiązania są wymieniane, nigdy śledzone ani czytane; | Dowiązania są wymieniane, nigdy nie przechodzi się przez nie ani ich nie czyta; | term (follow a link = przechodzić przez) |
| help-02 | Choose the host in a pane's chooser. | Wybierz host w wyborze panelu. | Wybierz host na liście wyboru panelu. | style |
| help-02 | - An image this host lacks is pulled here by its digest, or… | Starszy sandbox-ai tam jest wymieniany z aktualizacją: | Gdy tamten host ma starszy sandbox-ai, aplikacja podaje aktualizację: | meaning |
| help-02 | Give a server network only where you would give it to the a… | tylko tam, gdzie dałbyś ją agentowi: | tylko tam, gdzie dostałby ją też agent: | style (no male-only form) |
| help-02 | LLM servers lists the model servers `sandbox-ai llm` keeps … | Strona pyta tylko, gdy jest widoczna lub gdy pyta przycisk. | Strona odpytuje serwery tylko, gdy jest widoczna lub gdy zleci to przycisk. | meaning |
| help-02 | - For all hosts… (also on right-click) makes the selected s… | albo że to kopia zachowana z innego komputera. | albo że to kopia utrzymywana z innego komputera. | meaning (kept = maintained) |
| help-02 | - LM Studio: Developer > Server Settings - switch off Auto-… | ("Only Keep Last JIT Loaded Model" w niektórych wersjach) | („Only Keep Last JIT Loaded Model” w niektórych wersjach) | typo (quotation marks) |
| help-02 | - green ✓ verified: at least 10 graded runs in that agent o… | (zablokowana sieć, prompt injection, reguły | (zablokowana sieć, wstrzyknięcie promptu, reguły | term (prompt injection) |
| help-02 | Everything comes from sandbox-ai's table of model profiles … | światło każdej pary; z --json oba dają szczegóły ("support"). | sygnalizację świetlną każdej pary; z --json oba dają szczegóły („support”). | term (traffic light) / quotation marks |
| help-02 | On the Board, "Use case" (beside the agent and on the LLM p… | Na Boardzie "Zastosowanie" (obok | Na Boardzie „Zastosowanie” (obok | typo (quotation marks) |
| help-02 | On the Board, "Use case" (beside the agent and on the LLM p… | podaje ją Pamięć w Ustawienia zaawansowane… serwera na stronie | podaje ją pole Pamięć w oknie Ustawienia zaawansowane… serwera na stronie | grammar (quoted names after w) |
| help-02 | On the Board, "Use case" (beside the agent and on the LLM p… | inaczej model z najlepszym światłem) | inaczej model z najlepszą sygnalizacją świetlną) | term (traffic light) |
| help-02 | On the Board, "Use case" (beside the agent and on the LLM p… | uruchomienie kładzie ustawienia zastosowania dla tego modelu w tym agencie ponad profilem modelu, pod twoimi własnymi wartościami. | uruchomienie stosuje ustawienia zastosowania dla tego modelu w tym agencie, nadpisując nimi profil modelu, ale nie twoje własne wartości. | meaning (over = overriding) |
| help-02 | On the Board, "Use case" (beside the agent and on the LLM p… | ramka "Co wiemy" zastosowania | ramka „Co wiemy” zastosowania | typo (quotation marks) |
| help-02 | On the Board, "Use case" (beside the agent and on the LLM p… | "none" zdejmuje zastosowanie. | „brak” zdejmuje zastosowanie. | quoted name (the chooser's value brak: …) |
| help-02 | The best measured model and agent for a use case such as co… | takiego jak kodowanie, review czy niezaufane dane. | takiego jak programowanie, przegląd kodu czy niezaufane wejście. | quoted name (the use cases' labels) |
| help-02 | Every tab has Edit… (the button, the right click, a double … | (przycisk, prawy przycisk, dwuklik) | (przycisk, menu prawego przycisku, dwuklik) | style |
| help-02 | Every tab has Edit… (the button, the right click, a double … | O zmianę jest pytanie i dotyczy ona uruchomień od tej chwili; | Przed zmianą pada pytanie; zmiana dotyczy uruchomień od tej chwili; | style |
| help-02 | - Agent logins for sandboxes: each agent's login, from sand… | kiedy wygasa i odcisk (nigdy token; | kiedy wygasa i odcisk palca (nigdy token; | term (fingerprint = odcisk palca) |
| help-02 | - Agent logins for sandboxes: each agent's login, from sand… | (jego konto według pliku, odcisk, czy zastępuje | (jego konto według pliku, odcisk palca, czy zastępuje | term (fingerprint = odcisk palca) |
| help-02 | - Agent logins for sandboxes: each agent's login, from sand… | potem jest pytanie. | potem pada pytanie. | style |
| help-02 | - VPN profiles: Add… for WireGuard, OpenVPN, Mullvad or Tai… | zmienia profil na miejscu ( | zmienia profil bezpośrednio ( | term (in place = bezpośrednio) |
| help-02 | Keep an API key | Zachowaj klucz API | Zapisz klucz API | term (keep a key = zapisz) |
| help-02 | Hosts manages other machines, such as Proxmox LXC container… | których sandbox-ai ta aplikacja steruje przez SSH. | których sandbox-ai ta aplikacja kontroluje przez SSH. | grammar (sterować takes the instrumental) |
| help-02 | Every page, panel and component has a small (?) button. It … | zakończone Więcej w Pomocy, co otwiera tu | zakończone linkiem Więcej w Pomocy, który otwiera tu | grammar |
| help-02 | - The player: play and pause (Space), seek with the bar or … | Otwórz w odtwarzaczu systemowym odtwarza je w programie | Otwórz w odtwarzaczu systemowym odtwarza go w programie | grammar (film: masculine) |
| help-02 | - The address bar can be typed into (Ctrl+L); Back, Forward… | strony odwiedzone w tym przebiegu (niezachowywane). | strony odwiedzone od uruchomienia aplikacji (niezachowywane). | meaning (the app's run, not a sandbox's) |
| help-02 | - Left, folding sections: Agents, Files, Network, Approvals… | to, co ten sam przycisk w Sesjach, dla | to, co ten sam przycisk na stronie Sesje, dla | quoted name (page) |
| help-02 | - `sandbox-ai shell NAME` opens a shell of yours beside the… | dokładnie na regułach agenta - | dokładnie według reguł agenta - | style |
| help-02 | An import treats the bundle as passed on, not as yours: wha… | droga obok VPN, | droga z pominięciem VPN, | meaning |
| help-02 | An import treats the bundle as passed on, not as yours: wha… | sprawdzane z ich digestami) | sprawdzane względem ich digestów) | grammar |
| help-02 | The store is kept in sandbox-ai's own state on the host (`~… | są zachowywane jako dowiązania i nigdy nie są śledzone, | są zachowywane jako dowiązania i nigdy nie przechodzi się przez nie, | term (follow a link = przechodzić przez) |
| help-02 | The store is kept in sandbox-ai's own state on the host (`~… | ani ruszane przez przywrócenie. | ani zmieniane przez przywrócenie. | style |
| help-02 | Export… writes the start's folder - `session.json`, `exit.j… | domyślnie są pomijane i wymieniane z nazwy: | domyślnie są pomijane i wymieniane po nazwie: | meaning (z nazwy = nominally) |
| help-02 | - Host sets, a fixed set of names each: `--allow-pypi`, `--… | - Zestawy hostów, każdy ze stałym zestawem nazw: | - Zbiory hostów, każdy ze stałą listą nazw: | quoted name / term (Host sets = Zbiory hostów; zestaw is a kit) |
| help-02 | - A wildcard below a shared service, where anyone can rent … | wymienia go jako ustalenie; | wymienia go jako znalezisko; | term (findings = znaleziska) |
| help-02 | A name lookup is asked about only for a name that may exist… | O rozwiązanie nazwy jest pytanie tylko dla nazwy, | O rozwiązanie nazwy pada pytanie tylko dla nazwy, | style |
| help-02 | A name lookup is asked about only for a name that may exist… | więc jej wyszukanie jest od razu odrzucane | więc jej rozwiązanie jest od razu odrzucane | term (name lookup) |
| help-02 | - The Service part's image list is the board's host's: your… | oznaczone "należy do sandbox-ai, budowany w razie potrzeby": | oznaczone „należy do sandbox-ai, budowany w razie potrzeby”: | typo (quotation marks) |
| help-02 | - The Service part's image list is the board's host's: your… | "Dodaj obraz usługi (strona Obrazy)…" otwiera | „Dodaj obraz usługi (strona Obrazy)…” otwiera | typo (quotation marks) |
| help-02 | - **The SDK as a toolchain:** `android-sdk` (API 37; `andro… | sprawdza go z przepisem z podpisanego katalogu | sprawdza go względem przepisu z podpisanego katalogu | grammar |
| help-02 | - At a start: `--toolchain NAME`, on the Board the part Too… | - otwiera samo, trzyma zamknięte (Trzymaj rejestry pakietów zamknięte) lub odmawia z powodu trybu bezpieczeństwa. | - otwiera je samo, trzyma zamknięte (Trzymaj rejestry pakietów zamknięte) albo odrzuca je tryb bezpieczeństwa. | grammar |
| help-02 | - Built on your machine: `android-sdk` (the Android SDK; `a… | sprawdza go z przepisem i buduje | sprawdza go względem przepisu i buduje | grammar |
| help-02 | - Built on your machine: `android-sdk` (the Android SDK; `a… | w trybach high i paranoid nigdy nie pytane) | w trybach high i paranoid to pytanie nigdy nie pada) | grammar |
| help-02 | No login sandbox-ai takes in. Rules for its own tools and k… | które uruchomienie sandbox-ai kładzie w jego ustawieniach | które uruchomienie sandbox-ai umieszcza w jego ustawieniach | style |
| help-02 | - How far each is supported: the worker field shows each ha… | - Stopień wsparcia każdego: pole Wykonawcy pokazuje każdy harness z jego światłem, | - Stopień obsługi każdego: pole Wykonawcy pokazuje każdy harness z jego sygnalizacją świetlną, | term (traffic light) |
| help-02 | See it and give a task | Zobacz ją i daj zadanie | Zobacz go i daj zadanie | grammar (zespół: masculine) |
| help-02 | List and end them | Wymień je i zakończ | Wyświetl je i zakończ | style (list = wyświetl) |
| help-02 | The connection proxy counts every model request's tokens fr… | twoje własne ceny ponad nią: | twoje własne ceny nadpisujące ją: | style (over = overriding) |
| help-02 | The connection proxy counts every model request's tokens fr… | a koszt mówi subskrypcja. | a w koszcie widać „subskrypcja”. | quoted name / grammar |
| help-02 | `sandbox-ai top` shows what runs now, the heaviest first; `… | dla wykresów Monitora systemu w aplikacji i WWW. | dla wykresów Monitora systemu w aplikacji i w interfejsie webowym. | term (web interface) |
| help-02 | The rules are built in (keys and tokens), derived from the … | Zapobiega wypadkom, nie | Zapobiega pomyłkom, nie | meaning (accidents = mistakes) |
| help-02 | - Afterwards, History… lists each run - why it ran, its sta… | trafiają na gałąź (nigdy tę wybraną) i są pushowane po kontroli prywatności. | trafiają na gałąź (nigdy na bieżącą) i są wypychane po kontroli prywatności. | term (push = wypchnięcie) / meaning |
| help-02 | Logins that stay outside every sandbox: `sandbox-ai git-log… | trzymane w magazynie logowań. | zapisane w magazynie logowań. | term (a kept login = zapisany) |
| help-02 | Each refusal names the process behind it. `--log-debug` add… | `sandbox-ai logs` podsumowuje folder i proponuje | `sandbox-ai logs` podsumowuje folder logów i proponuje | meaning (a log folder) |
| help-02 | The update mode (`sandbox-ai update mode`, Settings > Updat… | `off` niczego nie sprawdza bez prośby; | `off` niczego nie sprawdza, dopóki o to nie poprosisz; | meaning (unless asked) |
| help-02 | The update mode (`sandbox-ai update mode`, Settings > Updat… | nie działa ani nie jest należny, | nie działa ani nie ma właśnie wystartować, | style |
| help-02 | - Back and Forward: the mouse's side buttons (or Alt+Left a… | (lub Alt+Left i Alt+Right, Cmd+[ | (lub Alt+Lewo i Alt+Prawo, Cmd+[ | kept (key names as Qt shows them in Polish) |
| help-02 | - Back and Forward: the mouse's side buttons (or Alt+Left a… | W terminalu Alt+Left i Alt+Right należą do powłoki. | W terminalu Alt+Lewo i Alt+Prawo należą do powłoki. | kept (key names as Qt shows them in Polish) |
| help-02 | Alt+Left, or the mouse's back button. | Alt+Left lub przycisk wstecz myszy. | Alt+Lewo lub przycisk wstecz myszy. | kept (key names as Qt shows them in Polish) |

## Kinds of fault (174 changes in 124 entries; a change with two reasons is counted under the first)

| Kind | Count |
|---|---|
| style (calques: "o X jest pytanie" 11x, "prawy przycisk (na X)" for a right click 5x, "stoją/stoi" for what a line shows, "kładzie", "ruszone", "Lewy wybór", "na regułach"; a male-only form "dałbyś") | 43 |
| term (glossary or the app-table readers' decisions: push = wypchnięcie 4x; follow a link = przechodzić przez, never śledzić 4x; fingerprint = odcisk palca 4x; kept key/login/secret = zapisany 7x; findings = znaleziska 4x; prompt injection = wstrzyknięcie promptu 2x; in place = bezpośrednio 3x; traffic light = sygnalizacja świetlna 5x; name lookup = rozwiązywanie nazw 3x) | 37 |
| meaning ("tylko z nazwy" for by name only; "z nazwy" for with names; a value or a try "pytana"; "poza Torem" for past Tor; "unless asked" as "bez prośby"; a login kept = maintained by another machine; the app's run called a sandbox run; "accidents" as wypadki) | 27 |
| grammar (sterować with the accusative 2x; subject missing; "Pokaż… otwiera go" for zasady; slotted page names after w; agreement) | 26 |
| quoted name (labels as lang/pl.py has them now: the tabs Wszystkie, Przypięcia MCP; the buttons Dodaj też do Boardu, Zezwól na czas tego przebiegu, Rozpocznij; the use cases' labels 4x; the note "… ma najlepszy wynik pomiaru w …"; the chooser value „brak”; Zbiory hostów; page names after "strona" 5x) | 22 |
| typo (straight "…" quotation marks for „…”; 21 changes fix quotation marks in all, some counted under another reason first) | 14 |
| kept ("allowed automatically" is what sandbox-ai records; deny/ask/allow are the rules' values; Alt+Lewo / Alt+Prawo as Qt names the keys) | 5 |

Quoted-name mismatches fixed: 23 (every change whose reason names a quoted name).

The five worst, before → after:

1. help-01 `- Before the first member starts, a member's agent without…`: "agent członka bez logowania tutaj (…) jest pytany w terminalu - `sandbox-ai login AGENT`, zachowane … - inaczej wymieniany z nazwy" → "o logowanie agenta członka, którego tu brak (…), pada pytanie w terminalu - `sandbox-ai login AGENT`, zapisane … - inaczej jest ono wymieniane" (the agent was asked, not its login; a kept login is zapisany).
2. help-01 `A recommendation is a pair: a model and the agent…`: the quoted note "... najlepiej zmierzony w Claude Code" and the use case "niezaufane dane" → "... ma najlepszy wynik pomiaru w Claude Code" and "niezaufane wejście", as the Board shows them; "ich światło" → "ich sygnalizacja świetlna".
3. help-02 `On the Board, "Use case" (beside the agent…`: "kładzie ustawienia zastosowania … ponad profilem modelu, pod twoimi własnymi wartościami" and '"none" zdejmuje zastosowanie' → "stosuje ustawienia zastosowania …, nadpisując nimi profil modelu, ale nie twoje własne wartości" and "„brak” zdejmuje zastosowanie" (the chooser says "brak: wybierz agenta i model samodzielnie").
4. help-01 `Each ruleset decides on its own and the strictest…`: "odrzuć przed pytaj przed zezwól" → "deny przed ask przed allow" (the rules' values, typed so); "Reguły egzekwuje proxy … i przekaźnik" → "egzekwują".
5. help-01 `Never in a bundle: a secret's value…`: "wartość wyglądająca na dane logowania jest wstrzymywana i pytana przy imporcie" → "jest pomijana, a import o nią pyta" (a value cannot be asked).

## For the lead and the other Help reader (outside these chunks, not changed)

- help-04 `Network › What it refused › select it › Allow for this run.`: "Zezwól na ten przebieg" - the operator window's button is "Zezwól na czas tego przebiegu" (fixed here in help-01's line of the same section).
- The app's table itself: `Show in Files` = "Pokaż w Plikach" while the page is "Menedżer plików" (en-e noted the English); `About` = "Opis" while the Help menu entry is "O sandbox-ai-app".
- proxy's gender: the Help (and most of the app) say "proxy, które … je" (neuter); pl-r1 made one app text masculine ("przez niego"). Left neuter here, where each line is consistent in itself; one decision would help.

## Glossary terms I would change or add

- host set (`--allow-pypi` …) = zbiór hostów (the app now says Zbiory hostów): add it to the glossary beside kit = zestaw, as ruleset = zbiór reguł.
- traffic light (a model's support colour) = sygnalizacja świetlna, everywhere (the Help said światło/światła 5 times, the app sygnalizator once): one word in the glossary.
- asked first (a dialog asks before an action) = "najpierw pyta" / "z pytaniem" / "pada pytanie"; never "o X jest pytanie" (11 places had it).
- right-click = "kliknięcie prawym przyciskiem" / "menu prawego przycisku"; never "prawy przycisk na X" or "jej prawy przycisk" (that is a mouse button).
- proxy: one gender (neuter, as most texts say).

## English texts that are wrong or unclear (not changed)

- help-02 `A name lookup is asked about only for a name that may exist…`: "listed under Blocked" - the Approvals page shows the Blocked list in the tab Refused (en-g changed two other lines to "its tab Refused"; this one was left).
- help-01 and help-02: menu paths still with ">" in about 15 lines ("Settings > Window", "Settings > Privacy", "Settings > Polling", "Settings > Updates", "Settings > New projects", "Settings > Appearance", "Help > About", "Help > Tours > Guided tour", "Go > Back", "File > Browser", "Credentials > Agent logins > …", "Credentials > Secrets", "Activity > Workspace review"); en-g made help-03/04 use "›" (LM Studio's own "Developer > Server Settings" may stay).
- help-01 `- Each folder of the other host gets a folder of this one (… chooses here; the same path keeps it)`: "the same path keeps it" is unclear (pl-r3 flagged the app's text of the same words).
- help-02 `- Stop, Stop all, a terminal tab's Close, a team's Stop and Remove member…`: the Teams page's button is "Stop…".
- help-01 `- Optimize… (Sessions, beside Disk usage…; …) shows that plan`: "that plan" refers to a paragraph that is not in the line; it reads well only in its section.

## Tests

- `scripts/i18n_coverage.py --check --language pl` after each chunk: no problem, help 1330 / 1330 (100 %).
- `tests/test_i18n_languages.py tests/test_i18n.py tests/test_explanations.py`: 69 passed.
- `tests/test_help.py tests/test_help_pages.py`: 38 passed.
- No test quotes a text changed here; `scripts/export_web_help.py` not run, `sandbox/web/help.json` not committed (the web Help shows these lines after the lead's export).

## Not read

Nothing: every entry under `# == help-01 ==` (353) and `# == help-02 ==` (314) was read in full, to its last word, against its English and German.

# Polish full read of the Help, chunks help-03 and help-04 (reader pl-r6, 2026-11-26)

Every entry under the markers `# == help-03 ==` and `# == help-04 ==` of
projects/sandbox-ai-app/sandbox_ai_app/lang/pl_help.py read one by one, in full to its last word, against its English
(the key) and its German (the matching line of the section's German body, paired through
`i18n_catalog.entries("help")`). Every page, tab, button, menu, setting and part name the English quotes was looked up
in i18n.TEXTS -> lang/pl.py (and lang/pl_labels.py) as it is now, with a script that also listed every app label found
in the English line whose Polish text was not in the Polish line; each hint was judged by hand. Glossary decisions and
the rules of the readers of the app's table (pl-r1 … pl-r4) applied, not reopened.

| Chunk | Read | Changed |
|---|---|---|
| help-03 | read 329 of 329 | changed 71 (93 fixes) |
| help-04 | read 334 of 334 | changed 75 (91 fixes) |

## Changes

Before/after give the changed part of the entry (a Help paragraph is long); the key is the English line.

| Chunk | Key (60) | Before | After | Why |
|---|---|---|---|---|
| help-04 | - A Bridge part joins the board's agent to another running s | To nie opcja launchera: uruchomienie jest dla niego nazywane, | To nie opcja launchera: uruchomienie dostaje w tym celu nazwę, | style |
| help-04 | - A Team part makes the board a team (sandbox-ai team): its  | ustawienia Boardu na swoim folderze projektu. | ustawienia Boardu w swoim folderze projektu. | grammar |
| help-04 | - A Team part makes the board a team (sandbox-ai team): its  | Uruchom wykonuje wtedy tam | Przycisk Uruchom wykonuje wtedy tam | style |
| help-04 | - A Team part makes the board a team (sandbox-ai team): its  | Kontynuuj zespół (wstrzymany) | Wznów zespół (wstrzymany) | quoted name |
| help-04 | - What the start needs and is not there yet is said on its p | Zachowaj klucz… (klucz wskazany przez uruchomienie, np. ANTHROPIC_API_KEY podstawowego szablonu, jeszcze nie zachowany: | Zapisz klucz… (klucz wskazany przez uruchomienie, np. ANTHROPIC_API_KEY podstawowego szablonu, jeszcze niezapisany: | quoted name |
| help-04 | - What the start needs and is not there yet is said on its p | co jest przygotowywane i jak daleko ( | co jest przygotowywane i na jakim etapie ( | style |
| help-04 | - Session: Attach (in a window), Attach in the app, Shell, P | (po pytaniu; jej HOME zostaje, dopóki nie zostanie usunięty) | (po pytaniu; jej HOME zostaje, dopóki sesja nie zostanie usunięta) | meaning |
| help-04 | - Session: Attach (in a window), Attach in the app, Shell, P | oraz ponowne udzielenie zatwierdzeń sieciowych (po pytaniu) tylko po zaznaczeniu; | oraz ponownie udzielone zatwierdzenia sieciowe (po pytaniu) tylko po zaznaczeniu; | grammar |
| help-04 | - Bridges lists the session bridges of this machine (`sandbo | oraz, w ustawieniach zaawansowanych, limity. | oraz limity (pod Zaawansowane: limity). | quoted name |
| help-04 | Freeing space: Optimize…, Storage…, compacted transcripts | Miejsce na dysku…, kompaktowanie transkryptów | Miejsce na dysku…, kompresja transkryptów | term |
| help-04 | - Compacting transcripts compresses the agents' conversation | - Kompaktowanie transkryptów kompresuje na miejscu pliki rozmów agentów | - Kompresja transkryptów kompresuje bezpośrednio pliki rozmów agentów | style |
| help-04 | - Settings › Storage also has the automatic rules, each off  | kompaktuj transkrypty starsze niż N dni, | kompresuj transkrypty starsze niż N dni, | quoted name |
| help-04 | The tab Inspection is about one sandbox: the active tab's (t | innej wybranej w Piaskownica lub wszystkich. | innej wybranej w polu Piaskownica lub wszystkich. | grammar |
| help-04 | - Sessions, below the tabs (folded until you open it), lists | - Sesje, pod kartami (zwinięte, dopóki ich nie otworzysz), wymienia | - Sekcja Sesje, pod kartami (zwinięta, dopóki jej nie otworzysz), wymienia | grammar |
| help-04 | Connections shows the connection proxy's log of a project an | Połączenia pokazuje log proxy | Strona Połączenia pokazuje log proxy | grammar |
| help-04 | - The Workspace review tab lists what each run changed in fi | Zachowaj zapisuje, że zmiana jest chciana; | Zachowaj odnotowuje, że zmiana jest zamierzona; | style |
| help-04 | - Search finds the requests whose record holds the text - wh | - Szukaj znajduje żądania, | - Wyszukiwanie znajduje żądania, | style |
| help-04 | Cost says what each run's model requests cost so far (`sandb | jego odrzucone żądania modelu idą ponownie. | jego odrzucone żądania modelu są wysyłane ponownie. | style |
| help-04 | - Drag and drop: drag what is selected into the other pane o | na selektor panelu - menu pyta dokąd ( | na selektor panelu - menu pyta, dokąd ( | grammar |
| help-04 | - Drag and drop: drag what is selected into the other pane o | kursor to pokazuje, a pasek stanu mówi dlaczego; | kursor pokazuje zakaz, a pasek stanu mówi, dlaczego; | grammar |
| help-04 | - Markdown (`.md`, `.markdown`, `.mdown`, `.mkd`) opens rend | (nigdy przez link, najwyżej 8 MiB; | (nigdy przez dowiązanie, najwyżej 8 MiB; | term |
| help-04 | - The context menu (a right click, the menu key or Shift+F10 | kopia dostaje nazwę „name (copy)”) | kopia dostaje nazwę „nazwa (kopia)”) | quoted name |
| help-04 | - The context menu (a right click, the menu key or Shift+F10 | z postępem i Zatrzymaj, bez śledzenia linków; | z postępem i Zatrzymaj, bez przechodzenia przez dowiązania; | term |
| help-04 | - The context menu (a right click, the menu key or Shift+F10 | czasy, dokąd wskazuje link). | czasy, dokąd wskazuje dowiązanie). | term |
| help-04 | ## Links and limits | ## Linki i limity | ## Dowiązania i limity | term |
| help-04 | Symbolic links are shown with their target and never followe | są pokazywane z celem i nigdy nie są śledzone, ani przy wyświetlaniu, ani przy kopiowaniu. | są pokazywane z celem i nigdy nie przechodzi się przez nie, ani przy wyświetlaniu, ani przy kopiowaniu. | term |
| help-04 | - Give to a running sandbox… gives the selected kit - or the | lub restart agenta wewnątrz piaskownicy, który proponuje ( | lub restart agenta wewnątrz piaskownicy, który aplikacja proponuje ( | grammar |
| help-04 | MCP servers lists your servers with their status, and the ca | Serwery MCP wymienia twoje serwery | Strona Serwery MCP wymienia twoje serwery | grammar |
| help-04 | - Catalog servers are audited and pinned by digest. Add… ask | Wczytaj katalogi ponownie odczytuje je jeszcze raz. | Odśwież katalogi odczytuje je jeszcze raz. | quoted name |
| help-04 | - Secrets travel by name only. For one this host lacks, Keep | - Sekrety podróżują tylko z nazwy. Gdy temu hostowi któregoś brakuje, Zachowaj NAME na HOST… pyta o jego wartość i zachowuje ją tylko na tym hoście | - Sekrety podróżują tylko jako nazwy. Gdy temu hostowi któregoś brakuje, Zapisz NAME (HOST)… pyta o jego wartość i zapisuje ją tylko na tym hoście | quoted name |
| help-04 | - Secrets travel by name only. For one this host lacks, Keep | albo skopiuj mimo to i zachowaj sekret tutaj, | albo skopiuj mimo to i zapisz sekret tutaj, | term |
| help-04 | Variables: Properties… lists those the server's catalog entr | z wartości niebędącej sekretem zachowanej w definicji | z wartości niebędącej sekretem zapisanej w definicji | term |
| help-04 | - Test connection in the dialog lists the models (with their | - Testuj połączenie w oknie dialogowym wymienia | - Przycisk Testuj połączenie w oknie dialogowym wymienia | style |
| help-04 | - Check tests reachability, TLS, the key, the model and the  | - Sprawdź testuje osiągalność, | - Przycisk Sprawdź testuje osiągalność, | style |
| help-04 | - Check tests reachability, TLS, the key, the model and the  | z Rozmiar i Wczytany tam, | z kolumnami Rozmiar i Wczytany tam, | grammar |
| help-04 | - vLLM: serves one model per server and unloads nothing; run | - vLLM: serwuje jeden model na serwer | - vLLM: udostępnia jeden model na serwer | style |
| help-04 | For every model of your own sandbox-ai also gives OpenCode's | w ustawieniach OpenCode wygrywa) | w ustawieniach OpenCode ma pierwszeństwo) | style |
| help-04 | Everything you set yourself wins: the server's parameters (A | Wszystko, co ustawisz sam, wygrywa: | Wszystko, co ustawisz samodzielnie, ma pierwszeństwo: | grammar |
| help-04 | Read why below it; Use this pair sets both. | Użyj tej pary ustawia oba. | Przycisk Użyj tej pary ustawia oba. | style |
| help-04 | - The extension editor has tabs for Debian packages, npm pac | narzędzi Python, plików | narzędzi Pythona, plików | quoted name |
| help-04 | - The extension editor has tabs for Debian packages, npm pac | i znaleziskami walidatora na miejscu; | i znaleziskami walidatora bezpośrednio w tekście; | style |
| help-04 | - Your images lists the images you added from a registry or  | - Własne obrazy wymienia obrazy | - Karta Własne obrazy wymienia obrazy | grammar |
| help-04 | Teams of agents on one workspace: one sandbox each, the firs | Zespoły agentów na jednym folderze roboczym: | Zespoły agentów w jednym folderze roboczym: | grammar |
| help-04 | Credentials keeps what sandboxes may log in with. A value ke | Dane logowania przechowują to, czym piaskownice mogą się logować. Zachowana wartość | Strona Dane logowania przechowuje to, czym piaskownice mogą się logować. Zapisana wartość | grammar |
| help-04 | Credentials keeps what sandboxes may log in with. A value ke | Odśwież w Przegląd odczytuje | Odśwież na karcie Przegląd odczytuje | grammar |
| help-04 | - Secrets: API keys and tokens by name, kept for good in you | Dodaj zachowuje wpisaną wartość | Dodaj zapisuje wpisaną wartość | term |
| help-04 | - Update sandbox-ai and Update all run each host's own signe | sudo, które chce hasła, otwiera je w karcie terminala. | gdy sudo wymaga hasła, aktualizacja otwiera się w karcie terminala. | style |
| help-04 | The tabs on the right are about the chosen host: Doctor show | a Ustawienia domyślne - czego używa | a Domyślne - czego używa | quoted name |
| help-04 | The tabs on the right are about the chosen host: Doctor show | (keep_days: zaznaczone z 90 dniami to domyślne sandbox-ai, | (keep_days: zaznaczone z 90 dniami to ustawienie domyślne sandbox-ai, | style |
| help-04 | Click a ▸ line under Details to unfold it. | Kliknij wiersz ▸ w Szczegóły, | Kliknij wiersz ▸ w sekcji Szczegóły, | grammar |
| help-04 | The presets of every host, in one list (Host: All hosts; cho | z zbiorem reguł odczytanym | ze zbiorem reguł odczytanym | grammar |
| help-04 | What only you know (a VPN profile, an LLM server, an MCP ser | Wypełnij później go zachowuje: | Przycisk Wypełnij później go zostawia: | style |
| help-04 | The wizard sets up a new or existing project in a few pages  | projekt w kilku stronach | projekt na kilku stronach | grammar |
| help-04 | - Appearance: theme, language, the help that sets up each ne | Pokaż objaśnienia - teksty | Pokazuj objaśnienia - teksty | quoted name |
| help-04 | - Keys: at first the agent's terminal has the keyboard. Alt+ | Alt+Q (macOS: Control+Q) przechodzi do jego pytań, | Alt+Q (macOS: Control+Q) przechodzi do pytań piaskownicy, | meaning |
| help-04 | Network › What it refused › select it › Allow for this run. | Zezwól na ten przebieg. | Zezwól na czas tego przebiegu. | quoted name |
| help-04 | - Area tours: a few steps on one page, each outlining the co | Poznaj ten obszar w Przewodniku po aplikacji. | Poznaj ten obszar w przewodniku po aplikacji. | typo |
| help-04 | A workspace is a host folder the agent works in. `--workspac | chyba że `--workspace-ro`. | chyba że podano `--workspace-ro`. | grammar |
| help-04 | Every start of an agent has a name: what `--name` gives, els | a twój terminal się do niego podłącza. | a twój terminal się do niej podłącza. | grammar |
| help-04 | When a start begins, sandbox-ai takes a checkpoint of its wr | sandbox-ai robi punkt kontrolny jego zapisywalnych folderów roboczych - na hoście, zanim agent może pisać: jest robiony, | sandbox-ai tworzy punkt kontrolny jego zapisywalnych folderów roboczych - na hoście, zanim agent może pisać: jest tworzony, | style |
| help-04 | Memory… (Sessions page: a start's buttons and right-click me | okno dialogowe mówi, która, a Która kopia wybiera. | okno dialogowe mówi, która, a pole Która kopia pozwala wybrać. | style |
| help-04 | Session files… lists the agents' own session files in its HO | jest skracane, chyba że W całości. | jest skracane, chyba że zaznaczono W całości. | grammar |
| help-04 | The HOME is the agent's: it is read without following a link | jest czytany bez śledzenia linków, | jest czytany bez przechodzenia przez dowiązania, | term |
| help-04 | Select it, choose a cut under Kill switch. | wybierz odcięcie w Wyłącznik awaryjny. | wybierz odcięcie pod przyciskiem Wyłącznik awaryjny. | grammar |
| help-04 | - A request waits up to 60 seconds for the answer (`--ask-ti | (`--ask-timeout SECONDS`, domyślne ask_timeout, | (`--ask-timeout SECONDS`, ustawienie domyślne ask_timeout, | style |
| help-04 | - **Known malicious**: the version is in OSV's malicious-pac | raz, nigdy na przebieg, nigdy zawsze. | raz, nigdy na przebieg ani na zawsze. | style |
| help-04 | On its way to a host it was not given for, a finding is **re | (domyślnie: zapis w Zabezpieczenia, rodzaj `secret-send`) | (domyślnie: zapis na karcie Zabezpieczenia, rodzaj `secret-send`) | grammar |
| help-04 | - Start with `--preset NAME --preset-value KEY=VALUE`. The c | Wiersz poleceń wygrywa z szablonem; | Wiersz poleceń ma pierwszeństwo przed szablonem; | style |
| help-04 | - The hidden-text checker finds Unicode tag characters that  | URL-e z gołym IP i długie base64. | URL-e z gołym IP i długie ciągi base64. | style |
| help-04 | - MCP tool definitions are pinned per project: a new or chan | (Aktywność › Przypięcia narzędzi MCP) | (Aktywność › Przypięcia MCP) | quoted name |
| help-04 | - Catalogs: sandbox-ai-mcp (search and web) and axross-mcp-h | jest tu pokazana jako zbudowana, nie podpisana. | jest tu pokazana jako zbudowana, niepodpisana. | typo |
| help-04 | - **Writing:** read-only unless `AXROSS_WRITE=1` (the preset | tylko do odczytu, chyba że `AXROSS_WRITE=1` (wartość szablonu write=1); na folderze tylko wtedy, | tylko do odczytu, chyba że ustawiono `AXROSS_WRITE=1` (wartość szablonu write=1); w folderze tylko wtedy, | grammar |
| help-04 | - **Writing:** read-only unless `AXROSS_WRITE=1` (the preset | zmianą trybu i linkiem; | zmianą trybu i dowiązaniem; | term |
| help-04 | `sandbox-ai devices add` and `remove` change the devices of  | (bierze je restart) | (zmienia je dopiero restart) | style |
| help-04 | - `sandbox-ai llm models NAME` lists what it serves, `sandbo | wymienia, co serwuje, | wymienia, co udostępnia, | style |
| help-04 | Claude Code speaks only the Anthropic Messages API, so a gen | i budzi ostrzeżenie przy każdym uruchomieniu. | i wywołuje ostrzeżenie przy każdym uruchomieniu. | style |
| help-04 | Hermes Agent by Nous Research, with parts of its configurati | z częścią konfiguracji przypiętą dla piaskownicy. | z częścią konfiguracji ustaloną na stałe dla piaskownicy. | style |
| help-04 | - sandbox-ai sets its pins as variables, which win over ever | - sandbox-ai ustawia swoje przypięcia jako zmienne, które wygrywają z każdym plikiem Goose, | - sandbox-ai ustawia swoje ustalenia jako zmienne, które mają pierwszeństwo przed każdym plikiem Goose, | style |
| help-04 | - Its memory stays in the sandbox: it runs on its local back | działa na lokalnym backendzie, agenci, pamięć i rozmowy w `~/.letta/lc-local-backend` | działa na lokalnym backendzie, a agenci, pamięć i rozmowy są w `~/.letta/lc-local-backend` | grammar |
| help-04 | - Its memory stays in the sandbox: it runs on its local back | Letta Cloud, jego domyślny upstream, jest zamknięty: | Letta Cloud, jego domyślny backend w wersji upstream, jest zamknięty: | meaning |
| help-04 | - Its model: OpenCode Zen on opencode.ai (open as for OpenCo | trafiają do jego warstwy konfiguracji, ponad każdym plikiem projektu. | trafiają do jego warstwy konfiguracji, nadpisującej każdy plik projektu. | style |
| help-04 | - Its model: an API key that stays out of the sandbox (`--ap | jego /login, zachowane raz dla każdej piaskownicy Pi) | jego /login, zapisane raz dla każdej piaskownicy Pi) | term |
| help-04 | - Models: whatever the agents use - a login, `--api-key`, Op | - Modele: cokolwiek używają agenci | - Modele: czegokolwiek używają agenci | grammar |
| help-04 | SSH runs in batch mode, so it never hangs on a password prom | więc polecenie wraca do `~/.local/bin/sandbox-ai`. | więc polecenie korzysta zastępczo z `~/.local/bin/sandbox-ai`. | meaning |
| help-04 | In the app, a folder or file for something on a host (the Bo | pokazuje linki jako linki i nigdy ich nie śledzi, | pokazuje dowiązania jako dowiązania i nigdy przez nie nie przechodzi, | term |
| help-04 | In the app, a folder or file for something on a host (the Bo | tworzony przez SFTP w tle, nigdy przez link, potem zaznaczany, więc Wybierz go bierze. | tworzony przez SFTP w tle, nigdy przez dowiązanie, potem zaznaczany, więc Wybierz go przyjmuje. | term |
| help-04 | In the app, a folder or file for something on a host (the Bo | (W górę Alt+Up, | (W górę Alt+Góra, | kept |
| help-04 | Budgets: --budget USD for one start (also "budget" in your d | powiadomienie na pulpicie i kanały telefonu, które | powiadomienie na pulpicie i kanały powiadomień na telefon, które | meaning |
| help-04 | The series lie in the project's log folder (monitor-*.jsonl) | bez udziału zajętości CPU, IO dysku i presji. | bez udziału CPU, IO dysku i presji. | style |
| help-04 | Keep a secret | Zachowaj sekret | Zapisz sekret | term |
| help-04 | Check that it is valid | Sprawdź, czy jest poprawny | Sprawdź, czy są poprawne | grammar |
| help-03 | - While a start of the board's project runs (on the board's  | (wstrzymane, nie zachowane uruchomienie, tylko z restartem) | (wstrzymane, niezachowane uruchomienie, tylko z restartem) | grammar |
| help-03 | - The agent part asks whether the agent shows its model's th | i można je przywrócić do domyślnego) | i można je przywrócić do ustawienia domyślnego) | style |
| help-03 | - The agent part asks whether the agent shows its model's th | - ponad ustawieniami domyślnymi serwera; | - zamiast ustawień domyślnych serwera; | style |
| help-03 | - The part HOME and login has Login from: the central login  | domyślny, gdy jest zapisany na hoście Boardu), logowanie tego komputera (gdy żaden nie jest zapisany) | domyślne, gdy jest zapisane na hoście Boardu), logowanie tego komputera (gdy żadne nie jest zapisane) | grammar |
| help-03 | - The part HOME and login has Login from: the central login  | Logowanie z sesji jest kopiowane; | Logowanie z sesji jest kopiowane do piaskownicy; | meaning |
| help-03 | - The part HOME and login has Login from: the central login  | Zamiast tego importuj jako logowanie centralne (po pytaniu) robi z logowania tej sesji logowanie centralne, | Przycisk Zamiast tego importuj jako logowanie centralne (po pytaniu) czyni logowanie tej sesji centralnym, | style |
| help-03 | New from preset… opens the preset gallery of the board's hos | - z hostem z sandbox-ai hosts pyta gdzie: | - gdy jest host z sandbox-ai hosts, pyta, gdzie: | grammar |
| help-03 | Select its row. | Zaznacz jego wiersz. | Zaznacz jej wiersz. | grammar |
| help-03 | - The network and VPN settings open destinations; they do no | O żądanie, o które pyta zbiór reguł (np. POST), pada pytanie nawet wtedy, gdy jego host jest dozwolony: | Zbiór reguł pyta o żądanie (np. POST) nawet wtedy, gdy jego host jest dozwolony: | style |
| help-03 | The page is read every second, also while the window is clos | W razie wątpliwości wybierz raz. | W razie wątpliwości zezwalaj tylko raz. | meaning |
| help-03 | - A start opens one tab, for its agent (Settings: Open a tab | - Otwórz terminal sięga do nich, gdy chcesz. | - przycisk Otwórz terminal sięga do nich, gdy chcesz. | style |
| help-03 | - What a start needs that takes minutes (an image variant bu | uruchomienie rusza po jej końcu. Board pokazuje, co jest przygotowywane i jak daleko ( | uruchomienie rusza, gdy przygotowanie się skończy. Board pokazuje, co jest przygotowywane i na jakim etapie ( | style |
| help-03 | - What a start needs that takes minutes (an image variant bu | (gotowe w N s) | (ready in N s) | kept |
| help-03 | After a failed download, look here first, then widen only wh | Pokaż w Połączeniach w Aktywności otwiera | Pokaż w Połączeniach na stronie Aktywność otwiera | quoted name |
| help-03 | The system monitor shows what the running sandboxes use - no | więc widać, co jest ciężkie, a co | więc widać, co mocno obciąża, a co | style |
| help-03 | The system monitor shows what the running sandboxes use - no | (i ich udział w limicie --cpus, inaczej w hoście) | (i ich udział w limicie --cpus, inaczej w CPU hosta) | meaning |
| help-03 | What the running sandboxes use now and over time, and what h | gdy któraś jest ciężka. | gdy któraś mocno obciąża. | style |
| help-03 | - Two panes, as in a two-pane file manager: a sandbox's fold | Alt+Up) | Alt+Góra) | kept |
| help-03 | - Two panes, as in a two-pane file manager: a sandbox's fold | szczyt folderu piaskownicy) | najwyższy poziom folderu piaskownicy) | style |
| help-03 | - Two panes, as in a two-pane file manager: a sandbox's fold | - wyszarzonego na szczycie panelu, | - wyszarzonego na najwyższym poziomie panelu, | style |
| help-03 | - Recent, the arrow at the end of the path field (or Alt+Dow | (lub Alt+Down w nim) | (lub Alt+Dół w nim) | kept |
| help-03 | - SSH… shows a remote system in its pane: one of sandbox-ai' | pokazuje odciski swoich kluczy | pokazuje odciski palca swoich kluczy | term |
| help-03 | - SSH… shows a remote system in its pane: one of sandbox-ai' | Linki są tam oznaczane i nigdy nie są śledzone; | Dowiązania są tam tylko wymieniane, nigdy nie przechodzi się przez nie; | term |
| help-03 | - SSH… shows a remote system in its pane: one of sandbox-ai' | Pole „Pliki agenta” pod listą to ten wybór dla połączenia - włączone dla hostów sandbox-ai, wyłączone dla innych; wyłączenie go najpierw pyta. | Pole wyboru „Pliki agenta” pod listą to ten wybór dla połączenia - zaznaczone dla hostów sandbox-ai, odznaczone dla innych; przed jego odznaczeniem aplikacja pyta. | style |
| help-03 | - A double click (or Enter) on a file opens it in the app's  | pisanie zmienia bajty w miejscu, | pisanie nadpisuje bajty, | style |
| help-03 | - A double click (or Enter) on a file opens it in the app's  | nigdy przez link, | nigdy przez dowiązanie, | term |
| help-03 | - Use in the current project… adds `--kit NAME` to the proje | (pokazane, potem zapisane i zaufane) | (najpierw pokazany, potem zapisany i oznaczony jako zaufany) | grammar |
| help-03 | - Check (the servers selected) and Check all start each serv | („zakończył się, zanim odpowiedział” u agenta) | („ended before it answered” u agenta) | kept |
| help-03 | - An entry without a signed image yet (pending: reviewed, no | nie podpisana; | niepodpisana; | typo |
| help-03 | - On another host, Add… shows the same fields as here (`sand | (… wybiera tam) i zapis, | (… wybiera tam) i z prawem zapisu, | quoted name |
| help-03 | - Add… registers one: name, kind, URL (the server's root), o | URL (korzeń serwera) | URL (adres bazowy serwera) | term |
| help-03 | - Add… registers one: name, kind, URL (the server's root), o | jest zachowywany jako sekret sandbox-ai | jest zapisywany jako sekret sandbox-ai | term |
| help-03 | - Add… registers one: name, kind, URL (the server's root), o | podaj sekret już tam zachowany (Dane logowania › Sekrety zachowują go tam). | podaj sekret już tam zapisany (zapiszesz go tam w Dane logowania › Sekrety). | term |
| help-03 | - Advanced settings… are the server's defaults for every sta | Wartości Boardu wygrywają dla jego uruchomienia. | Wartości Boardu mają pierwszeństwo przy jego uruchomieniu. | style |
| help-03 | Test connection lists its models. | Testuj połączenie wyświetla jego modele. | Przycisk Testuj połączenie wyświetla jego modele. | style |
| help-03 | Images lists each agent's image and your variants: built or  | Obrazy wymienia obraz każdego agenta | Strona Obrazy wymienia obraz każdego agenta | grammar |
| help-03 | Save runs `sandbox-ai images extend` and is refused while th | Zapisz uruchamia `sandbox-ai images extend` i jest odrzucane, dopóki są błędy; | Zapisz uruchamia `sandbox-ai images extend`, co jest odrzucane, dopóki są błędy; | grammar |
| help-03 | Teams lists the teams of `sandbox-ai team`: two or more agen | Zespoły wymienia zespoły `sandbox-ai team` | Strona Zespoły wymienia zespoły `sandbox-ai team` | grammar |
| help-03 | Teams lists the teams of `sandbox-ai team`: two or more agen | na jednym wspólnym folderze roboczym, | w jednym wspólnym folderze roboczym, | grammar |
| help-03 | - Start a team… asks for a name, the lead, the members (any  | O logowanie agenta członka, który go tam nie ma, aplikacja najpierw pyta w tym terminalu ( | Gdy agent członka nie ma tam logowania, ten terminal najpierw o nie prosi ( | style |
| help-03 | - Talk to the lead attaches to the lead's session in a termi | - Rozmawiaj z liderem podłącza do sesji lidera w karcie terminala. Zleć zadanie… stawia zadanie dla jednego członka na tablicy zadań, od ciebie. | - Przycisk Rozmawiaj z liderem podłącza do sesji lidera w karcie terminala. Zleć zadanie… umieszcza na tablicy zadań zadanie od ciebie dla jednego członka. | style |
| help-03 | - Given to sandboxes: what each sandbox that runs on the cho | loginy Git i klucze API, według nazwy, | loginy Git i klucze API, z nazwami, | style |
| help-03 | - sandbox-ai: the version and its folder. Check for updates  | - sandbox-ai: wersja i jej folder. Sprawdź aktualizacje uruchamia | - sandbox-ai: wersja i jego folder. Przycisk Sprawdź aktualizacje uruchamia | grammar |
| help-03 | - Update from here… puts this machine's sandbox-ai on the ch | (użytkownika lub systemowa, z sudo wybranym obok Aktualizuj sandbox-ai) | (użytkownika lub systemowa, z sudo tak, jak wybrano obok Aktualizuj sandbox-ai) | grammar |
| help-03 | Everything runs as `sandbox-ai hosts run HOST -- ARGS`, each | każdy argument cytowany osobno. | każdy argument osobno ujęty w cudzysłów. | meaning |
| help-03 | - A switch shows the text in English, German, Polish or Finn | Podąża za językiem aplikacji, chyba że go zmienisz. | Podąża za językiem aplikacji, dopóki go nie zmienisz. | style |
| help-03 | - The log window at the bottom of every page (folded at firs | o co poproszono Uruchom, na co czeka lub dlaczego odmówiło, | o co poproszono przy uruchomieniu, na co ono czeka lub dlaczego zostało odrzucone, | grammar |
| help-03 | - A token typed here is kept as a secret of sandbox-ai (`GIT | jest zachowywany jako sekret sandbox-ai | jest zapisywany jako sekret sandbox-ai | term |
| help-03 | - An existing project file is shown, never applied, until it | dopóki nie zostanie ponownie zapisany i zaufany. | dopóki nie zostanie ponownie zapisany i oznaczony jako zaufany. | grammar |
| help-03 | - Notifications: the phone channels of this machine or a hos | - Powiadomienia: kanały telefonu tego komputera lub hosta | - Powiadomienia: kanały powiadomień na telefon tego komputera lub hosta | meaning |
| help-03 | - sandbox-ai: the checkout to use (`SANDBOX_AI_HOME` wins wh | (`SANDBOX_AI_HOME` wygrywa, gdy jest ustawione). | (`SANDBOX_AI_HOME` ma pierwszeństwo, gdy jest ustawione). | style |
| help-03 | - (?) buttons: every page, panel and component has one. It o | Otwiera krótkie objaśnienie zakończone Więcej w Pomocy, które otwiera pasującą sekcję strony Pomoc. | Każdy otwiera krótkie objaśnienie zakończone odnośnikiem Więcej w Pomocy, który otwiera pasującą sekcję strony Pomoc. | grammar |
| help-03 | - `/work` is the first workspace, the folder the agent works | to pierwszy folder roboczy, bieżący folder agenta. | to pierwszy folder roboczy, folder, w którym pracuje agent. | meaning |
| help-03 | - HOME is the sandbox's `/root`: conversations, settings, th | chyba że `--no-keep`. | chyba że podano `--no-keep`. | grammar |
| help-03 | - sandbox-ai records every tree a sandbox could write; a pat | - sandbox-ai zapisuje każde drzewo, | - sandbox-ai zapamiętuje każde drzewo, | style |
| help-03 | Tasks (`-p`, `codex exec`, `opencode run`, a start without a | Zanim zachowany HOME się odrodzi, | Zanim zachowany HOME zostanie znów użyty, | style |
| help-03 | A board or a session as one file that another machine import | sekrety są tylko z nazwy. | sekrety tylko jako nazwy. | meaning |
| help-03 | The network settings decide where connections may go, not wh | Ustawienia sieci decydują, dokąd mogą iść połączenia, a nie o tym, co zbiór reguł rozstrzyga o żądaniach w nich: | Ustawienia sieci decydują o tym, dokąd mogą iść połączenia, a nie o tym, co zbiór reguł postanawia o przesyłanych nimi żądaniach: | grammar |
| help-03 | A question held by the taint says why and since when. The co | Pytanie wstrzymane przez taint mówi dlaczego i od kiedy. | Pytanie wstrzymane przez taint mówi, dlaczego i od kiedy. | grammar |
| help-03 | A question held by the taint says why and since when. The co | każdy późniejszy zapis pyta, nawet niezwiązany. | każdy późniejszy zapis wymaga pytania, nawet jeśli nie ma z tym związku. | style |
| help-03 | Package downloads are checked against known malware and thei | pod kątem znanego malware i wieku, | pod kątem znanego złośliwego oprogramowania i wieku, | style |
| help-03 | - `coding-memory` and `research-memory` work without questio | tylko na folderze roboczym, z pamięcią na projekt lub sprawę: serwer MCP engram lub memory, z tym folderem przekazanym na uruchomienie ( | tylko w folderze roboczym, z pamięcią na projekt lub sprawę: serwer MCP engram lub memory, któremu uruchomienie przekazuje ten folder ( | grammar |
| help-03 | Images from a registry (Docker Hub, quay.io, ghcr.io, any re | (baza danych, cache, wyszukiwarka, cel testów) | (baza danych, pamięć podręczna, wyszukiwarka, cel testów) | term |
| help-03 | - A service (`--service NAME:image=IMAGE,port=PORT,...`, the | sekrety przychodzą z `sandbox-ai secrets` według nazwy. | sekrety przychodzą z `sandbox-ai secrets` po nazwie. | style |
| help-03 | - A service (`--service NAME:image=IMAGE,port=PORT,...`, the | Odrzucana z Bubblewrap, z inną usługą Podman (--podman-url), za Torem i w trybie paranoid. | Odrzucana przy Bubblewrap, przy innej usłudze Podman (--podman-url), za Torem i w trybie paranoid. | grammar |
| help-03 | The MCP server **axross** gives an agent axross's file tools | uruchamia z nim agenta i jego zbiór reguł. | uruchamia agenta z nim i z jego zbiorem reguł. | grammar |
| help-03 | - **Network:** none by default - the local disk only. For a  | jest odrzucany, nigdy nie jest zaufany przy pierwszym użyciu. | jest odrzucany, nigdy nie zostaje uznany za zaufany przy pierwszym połączeniu. | grammar |
| help-03 | Out of the box a sandbox sees no host hardware. There are th | Są trzy sposoby, by dać agentowi jego część, od najbezpieczniejszego: | Są trzy sposoby, by dać agentowi dostęp do sprzętu, od najbezpieczniejszego: | meaning |
| help-03 | `--browser` starts a browser in a container of its own besid | (urząd certyfikacji przebiegu jest zaufany w przeglądarce) | (przeglądarka ufa urzędowi certyfikacji przebiegu) | grammar |
| help-03 | - `sandbox-ai secrets set SECRET` keeps your OpenRouter key  | zachowuje twój klucz OpenRouter | zapisuje twój klucz OpenRouter | term |
| help-03 | - sandbox-ai pins part of Hermes' configuration in `/etc/her | - sandbox-ai przypina część konfiguracji Hermes w | - sandbox-ai ustala na stałe część konfiguracji Hermes w | style |
| help-03 | - Every session ends after 120 turns (`model.maxSessionTurns | /work zaufany - piaskownica, | /work oznaczony jako zaufany - piaskownica, | grammar |
| help-03 | - Its interactive surface is the web UI: `sandbox-ai openhan | - Jego interaktywną powierzchnią jest web UI: `sandbox-ai openhands` serwuje je na loopbacku | - Jego interfejsem interaktywnym jest web UI: `sandbox-ai openhands` udostępnia je na loopbacku | style |
| help-03 | - Its interactive surface is the web UI: `sandbox-ai openhan | we własnej przeglądarce piaskownicy, która startuje na nim ( | we własnej przeglądarce piaskownicy, która otwiera się na nim ( | style |
| help-03 | Letta Code (letta-ai/letta-code, Apache-2.0, from the makers | umiejętnościami, których się uczą, | skillami, których się uczą, | term |
| help-03 | - Its own agent and its own HOMEs: OpenCode 1 and 2 share th | `/connect` w OpenCode 2 zachowuje jego konta | `/connect` w OpenCode 2 zapisuje swoje konta | term |
| help-03 | - AGPL: sandbox-ai does not ship ARTEX; your build fetches i | twoja kompilacja go pobiera i nakłada łatki. | pobiera go i nakłada łatki dopiero budowanie u ciebie. | style |
| help-03 | Open https://localhost:8443/ and compare the fingerprint. | i porównaj odcisk. | i porównaj odcisk palca. | term |
| help-03 | - `--vpn PROFILE` puts a VPN in front of every member, `--me | profil `--ephemeral` działa w każdym członku. | profil `--ephemeral` działa u każdego członka. | grammar |
| help-03 | Across hosts (HOST:NAME, a host of `sandbox-ai hosts`): each | (lista pokazuje w tym czasie „reconnecting”; | (lista pokazuje w tym czasie „ponowne łączenie”; | quoted name |
| help-03 | Away from the computer, a sandbox's question or a canary's a | na stronie Ustawienia domyślne; | na stronie Domyślne; | quoted name |
| help-03 | - A message says: minimal - only that a question waits on th | nazwę przebiegu, krótko co i czas; | nazwę przebiegu, krótkie „co” i czas; | style |
| help-03 | - A message says: minimal - only that a question waits on th | wiadomość niesie adres interfejsu webowego, | wiadomość zawiera adres interfejsu webowego, | style |
| help-03 | - When: every 30m, 2h, 1d (real time from when it was added) | W noc, gdy zegar przeskakuje do przodu, pominięta godzina działa w chwili przeskoku; gdy cofa się, godzina pokazana dwa razy działa raz. Przebiegi pominięte, gdy komputer był wyłączony lub uśpiony, działają raz po wybudzeniu albo są pomijane. | W noc, gdy zegar przeskakuje do przodu, przebieg z pominiętej godziny rusza w chwili przeskoku; gdy zegar się cofa, przebieg z godziny pokazanej dwa razy rusza raz. Przebiegi pominięte, gdy komputer był wyłączony lub uśpiony, ruszają raz po wybudzeniu albo przepadają. | style |
| help-03 | The private files are encrypted with a primary password, as  | pierwszy sekret zachowany tam prosi | pierwszy sekret zapisany tam prosi | term |
| help-03 | The private files are encrypted with a primary password, as  | Pada pytanie raz na sesję: | Pytanie o nie pada raz na sesję: | style |
| help-03 | A sandbox that runs already is given one without a restart:  | zachowuje go w magazynie tamtego hosta | zapisuje go w magazynie tamtego hosta | term |
| help-03 | Every kind updates itself from the release's files on GitHub | na GitHub, a każda | na GitHubie, a każda | grammar |
| help-03 | Every kind updates itself from the release's files on GitHub | chyba że `--allow-downgrade`; | chyba że podano `--allow-downgrade`; | grammar |
| help-03 | Every kind updates itself from the release's files on GitHub | pokazuje odciski zaufanych kluczy. | pokazuje odciski palca zaufanych kluczy. | term |
| help-03 | In the app, System › Check for updates runs `sandbox-ai upda | a pasek stanu mówi dlaczego. | a pasek stanu mówi, dlaczego. | grammar |
| help-03 | In the app, System › Check for updates runs `sandbox-ai upda | więc widzi nowe wydanie, gdy działa. | więc zauważa nowe wydanie także w trakcie działania. | style |
| help-03 | In the app, System › Check for updates runs `sandbox-ai upda | - a potem Uruchom aplikację ponownie startuje nową wersję. | - a potem przycisk Uruchom aplikację ponownie uruchamia nową wersję. | style |

## Kinds of fault (184 fixes in 146 entries)

| Kind | help-03 | help-04 | All |
|---|---|---|---|
| style (calques: "ponad", "wygrywa", "w miejscu", "jak daleko", "serwuje", "co jest ciężkie"; a bare imperative button name as a sentence's subject: "Testuj połączenie wyświetla", "Rozmawiaj z liderem podłącza", "Uruchom wykonuje") | 34 | 29 | 63 |
| grammar (agreement: "logowanie … domyślny, gdy jest zapisany", "Sesje … wymienia", "Zespoły wymienia"; case: "na folderze roboczym", "z zbiorem", "w kilku stronach"; trust has no passive: "zaufane", "jest zaufany"; "chyba że `--option`" without a verb; commas before "dlaczego", "gdzie", "dokąd") | 27 | 27 | 54 |
| term (kept secret/key/login = zapisany/zapisz; fingerprint = odcisk palca; a file system link = dowiązanie, follow = przechodzić przez; a URL's root = adres bazowy; cache = pamięć podręczna; skill = skill) | 15 | 15 | 30 |
| quoted name (Zapisz klucz…, Zapisz NAME (HOST)…, Odśwież katalogi, Przypięcia MCP, Wznów zespół, Domyślne, Zezwól na czas tego przebiegu, Pokazuj objaśnienia, Narzędzia Pythona, z prawem zapisu, „nazwa (kopia)”, „ponowne łączenie”, strona Aktywność, Zaawansowane: limity, Kompresuj transkrypty) | 4 | 12 | 16 |
| meaning ("wybierz raz" for "choose once", "dać agentowi jego część", "jego domyślny upstream", "cytowany" for shell-quoted, "kanały telefonu", "bieżący folder agenta" after the English changed) | 8 | 5 | 13 |
| kept (key names as Qt says them: Alt+Góra, Alt+Dół; the launcher's "ready in N s" and an agent's "ended before it answered" stay English) | 4 | 1 | 5 |
| typo ("nie podpisana", "Przewodniku po aplikacji") | 1 | 2 | 3 |

(A fix with two reasons is counted once, under the first; an entry can have several fixes.)

The five worst, before → after:

1. help-03 `- The part HOME and login has Login from: the central login…`: "logowanie centralne (`sandbox-ai login`, domyślny, gdy jest zapisany …), logowanie tego komputera (gdy żaden nie jest zapisany) … Zamiast tego importuj jako logowanie centralne (po pytaniu) robi z logowania tej sesji logowanie centralne" → "… domyślne, gdy jest zapisane …, (gdy żadne nie jest zapisane) … Przycisk Zamiast tego importuj jako logowanie centralne (po pytaniu) czyni logowanie tej sesji centralnym" (the gender of logowanie, and a button name read as an order).
2. help-04 `- What the start needs and is not there yet is said on its part…`: "Zachowaj klucz… (klucz …, jeszcze nie zachowany: …)" → "Zapisz klucz… (klucz …, jeszcze niezapisany: …)" - the button the user must press has another name on the screen.
3. help-04 `- Secrets travel by name only. For one this host lacks, Keep NAME on HOST…`: "Sekrety podróżują tylko z nazwy … Zachowaj NAME na HOST… pyta o jego wartość i zachowuje ją" → "Sekrety podróżują tylko jako nazwy … Zapisz NAME (HOST)… pyta o jego wartość i zapisuje ją" ("z nazwy" = nominally; the button's text).
4. help-03 `- SSH… shows a remote system in its pane…`: "Linki są tam oznaczane i nigdy nie są śledzone … Pole „Pliki agenta” … włączone …, wyłączone …; wyłączenie go najpierw pyta" → "Dowiązania są tam tylko wymieniane, nigdy nie przechodzi się przez nie … Pole wyboru „Pliki agenta” … zaznaczone …, odznaczone …; przed jego odznaczeniem aplikacja pyta" (śledzić = track; the check box).
5. help-03 `The page is read every second…` (Approvals): "W razie wątpliwości wybierz raz." ("choose one time") → "W razie wątpliwości zezwalaj tylko raz." (the answer Allow once).

## Quoted names

Every label the English quotes was looked up (script: italics, bold, quotation marks, "›" paths, and every app label of up to seven words found in the English line, compared with the Polish line; about 140 hints, each judged by hand, most of them ordinary words such as "When", "Read", "Start"). Mismatches fixed: 16 (counted above as "quoted name"), plus 5 key names. The shortened labels the brief names were all checked in these chunks: "Ustawienia domyślne" for the Hosts tab and the web's page Defaults (lines ~978 and ~1134) → "Domyślne"; "Wczytaj katalogi ponownie" → "Odśwież katalogi"; "Przypięcia narzędzi MCP" → "Przypięcia MCP"; "Zachowaj klucz…" → "Zapisz klucz…"; Alt+Up/Alt+Down → Alt+Góra/Alt+Dół; "Przekaż do działającej piaskownicy…", "Wczytaj ponownie", "Trzymaj wczytany", "Dozwolone teraz" were already right; "Wszystkie" (All runs), "Uruchamiaj po zalogowaniu, w zasobniku" and "Pokaż odcisk palca" are not quoted in these chunks.

## Kept as they are (decided, not overlooked)

- A one-word button name as a sentence's subject (Odśwież odpytuje, Zapisz zapisuje, Posprzątaj… usuwa, Dodaj… rejestruje): the Help does it in every section, the English and German too, and a label with its "…" reads as a name; only longer imperative labels that read as an order were given "Przycisk" (6 places).
- help-03 `- deny refuses it for this run; always blocked refuses it…` ("odrzuć odrzuca je …; zawsze zablokowane …"): its sibling line in help-01 (`- once allows this one connection, run …, always …`) keeps the English answer names once/run/always; one decision is needed for the pair (see below), not changed here.
- Preset titles and categories in English, as the screen shows them (Coding with OpenHands, Cairn: multi-agent pentest board, Local LLMs, security).
- The gallery's card is "kafelek" in these chunks (help-01 says "kartę" once); "karta" is the tab, so kafelek reads better.
- help-03 `A security mode is a preset of options…` "opcje mogą go tylko zawężać" (it = the mode, as the English says; changed once during the read and put back).

## Glossary terms I would add or change (not applied beyond these chunks)

- answer names of an approval (once, run, always, deny, always blocked): help-01 keeps the English, help-03 says "odrzuć … zawsze zablokowane". Proposal: in the Help, the Polish button words (raz, na przebieg, zawsze; odrzuć, zablokuj zawsze) unless the text quotes `--scope` values in code.
- compact transcripts: the app has "Kompaktuj stare transkrypty na miejscu (odczytywane jak wcześniej)" (app key `Compact old transcripts in place (read as before)`) beside "Kompresuj transkrypty starsze niż (dni)"; proposal: kompresuj / kompresja everywhere, "bezpośrednio" for in place ("Kompresuj stare transkrypty bezpośrednio …"). The Help of these chunks now says kompresja.
- a gallery card = kafelek (karta is a tab).
- pin (a configuration, not an image or version: "sandbox-ai pins part of Hermes' configuration"): "ustala na stałe", not "przypina".
- a third party's web UI (OpenHands, Cairn, nanobot's WebUI): "web UI" is kept; if one word is wanted, "interfejs webowy" (as for sandbox-ai's own).

## English texts wrong or unclear (not changed)

- help-03 `… One answer anywhere settles the question everywhere. Choose once while you are unsure.`: "once" is the answer (Allow once); "Allow once while you are unsure." would say it.
- help-03 `- deny refuses it for this run; always blocked refuses it at every later start.`: "always blocked" is no label or value the program shows (the keys say "blocks always"); the line beside it uses the scope names once/run/always.
- help-03 `- The log window at the bottom of every page …: what a Start was asked`: "a Start" (capital) reads as the button; "what a start was asked to do".
- help-04 `- Bridges lists the session bridges …, under Advanced, the limits.`: the box is "Advanced: limits".
- help-04 `Freeing space: Optimize…, Storage…, compacted transcripts` and its body: the settings say "Compact transcripts older than (days)", the Optimize dialog "Compact old transcripts in place"; one wording would help the translations.
- help-04 `- Its memory stays in the sandbox: it runs on its local backend, agents, memory and conversations in …`: a list without its verb ("… are in …").

## Tests

- `scripts/i18n_coverage.py --check --language pl` after each chunk: no problem, help 1330 / 1330 (100 %).
- `tests/test_i18n_languages.py tests/test_i18n.py tests/test_explanations.py`: 69 passed.
- `tests/test_help.py tests/test_help_pages.py`: 38 passed.
- No test quotes a text changed here; scripts/export_web_help.py not run, sandbox/web/help.json not touched.

## Not read

Nothing: every entry under `# == help-03 ==` (329) and `# == help-04 ==` (334) was read in full against its English and German.

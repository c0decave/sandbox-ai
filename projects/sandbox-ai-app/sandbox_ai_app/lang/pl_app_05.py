"""Polish (Polski): the app's texts, part 5 of 5 (see pl.py)."""

TEXTS = {
    # Agent logins: Start the agent again, asked first (0.2.92)
    'Start the agent of {name} again inside the sandbox now? What it does right now ends, its conversation continues.': 'Uruchomić teraz ponownie agenta {name} w piaskownicy? To, co teraz robi, się kończy, jego rozmowa trwa dalej.',
    # the Canaries tab: Resume… of a start that ended under the canary's pause (review 0.2.92 app2 r2)
    "{run} has ended: the canary's pause is taken off it.": '{run} zakończył się: pauza kanarka została zdjęta.',
    'Its agent still has the token: it was not started again.': 'Jego agent wciąż ma token: nie został uruchomiony ponownie.',
    'Not read for {name}: {error}': 'Nie odczytano dla {name}: {error}',
    # the Sessions page's commands side by side, each row held alone (row_work, 0.2.92)
    'stopping…': 'zatrzymywanie…',
    'starting…': 'uruchamianie…',
    'restarting…': 'ponowne uruchamianie…',
    'pausing…': 'wstrzymywanie…',
    'deleting…': 'usuwanie…',
    'stopping and deleting…': 'zatrzymywanie i usuwanie…',
    'renaming…': 'zmiana nazwy…',
    'restoring its HOME…': 'przywracanie jego HOME…',
    'unpacking its HOME…': 'rozpakowywanie jego HOME…',
    'reading…': 'odczytywanie…',
    '{doing} - its buttons work again once that is done.': '{doing} - jego przyciski znów działają, gdy to się zakończy.',
    'A start of this host is {doing} Clean up waits until that is done.': 'Start tego hosta: {doing} Sprzątanie czeka, aż to się zakończy.',
    '{doing} ({state})': '{doing} ({state})',
    # review 0.2.92 app1 r2: an older release asked for on the Hosts page, the shells that end with a closed tab
    '{error}\n\nInstall that older release on {host} anyway? Only when you know why the newer one is not offered.': '{error}\n\nZainstalować mimo to to starsze wydanie na {host}? Tylko jeśli wiesz, dlaczego nowsze nie jest oferowane.',
    'Install the older release': 'Zainstaluj starsze wydanie',
    'an older release than the installed one': 'wydanie starsze niż zainstalowane',
    'These shells in the tab end with it:': 'Te powłoki w karcie zakończą się razem z nią:',
    'The release offered to these {count} hosts is older than the one installed there. Install that older release anyway? Only when you know why the newer one is not offered.': 'Wydanie oferowane tym {count} hostom jest starsze niż zainstalowane na nich. Zainstalować mimo to starsze wydanie? Tylko jeśli wiesz, dlaczego nowsze nie jest oferowane.',
    'Connected again: {width}×{height} - its browser had ended ({why}) and was started again.': 'Połączono ponownie: {width}×{height} - jego przeglądarka zakończyła się ({why}) i została uruchomiona ponownie.',
    'Its session ended: its browser ended with it.': 'Jego sesja się zakończyła: jego przeglądarka zakończyła się razem z nią.',
    '{title} (paused)': '{title} (wstrzymana)',
    'Its session is paused: its browser stands still until the session is resumed.': 'Jego sesja jest wstrzymana: jego przeglądarka stoi, dopóki sesja nie zostanie wznowiona.',
    'It is made again by itself in {seconds} s (try {count} of {total}).': 'Zostanie nawiązane ponownie samo za {seconds} s (próba {count} z {total}).',
    "{host} does not answer: its browser's display is forwarded again once it does.": '{host} nie odpowiada: ekran jego przeglądarki zostanie ponownie przekazany, gdy tylko odpowie.',
    '{name}: its browser is starting - it opens here once it is there.': '{name}: jego przeglądarka się uruchamia - otworzy się tutaj, gdy tylko będzie gotowa.',
    'Its run is not listed with its browser after {seconds} s.': 'Po {seconds} s jego uruchomienie nadal nie jest wymienione z przeglądarką.',
    'The browser of {name} did not come: {why}': 'Przeglądarka {name} się nie pojawiła: {why}',
}

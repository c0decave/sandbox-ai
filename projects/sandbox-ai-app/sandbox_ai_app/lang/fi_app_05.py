"""Finnish (Suomi): the app's texts, part 5 of 5 (see fi.py)."""

TEXTS = {
    # Agent logins: Start the agent again, asked first (0.2.92)
    'Start the agent of {name} again inside the sandbox now? What it does right now ends, its conversation continues.': '{name}: käynnistetäänkö sen agentti nyt uudelleen hiekkalaatikossa? Sen meneillään oleva työ päättyy, sen keskustelu jatkuu.',
    # the Canaries tab: Resume… of a start that ended under the canary's pause (review 0.2.92 app2 r2)
    "{run} has ended: the canary's pause is taken off it.": '{run} on päättynyt: kanarian tauko on poistettu.',
    'Its agent still has the token: it was not started again.': 'Sen agentilla on yhä tunnus: sitä ei käynnistetty uudelleen.',
    'Not read for {name}: {error}': 'Ei luettu kohteelle {name}: {error}',
    # the Sessions page's commands side by side, each row held alone (row_work, 0.2.92)
    'stopping…': 'pysäytetään…',
    'starting…': 'käynnistetään…',
    'restarting…': 'käynnistetään uudelleen…',
    'pausing…': 'keskeytetään…',
    'deleting…': 'poistetaan…',
    'stopping and deleting…': 'pysäytetään ja poistetaan…',
    'renaming…': 'nimetään uudelleen…',
    'restoring its HOME…': 'sen HOMEa palautetaan…',
    'unpacking its HOME…': 'sen HOMEa puretaan…',
    'reading…': 'luetaan…',
    '{doing} - its buttons work again once that is done.': '{doing} - sen painikkeet toimivat taas, kun se on valmis.',
    'A start of this host is {doing} Clean up waits until that is done.': 'Tämän isännän käynnistys: {doing} Siivous odottaa, kunnes se on valmis.',
    '{doing} ({state})': '{doing} ({state})',
    # review 0.2.92 app1 r2: an older release asked for on the Hosts page, the shells that end with a closed tab
    '{error}\n\nInstall that older release on {host} anyway? Only when you know why the newer one is not offered.': '{error}\n\nAsennetaanko tämä vanhempi julkaisu silti isäntään {host}? Vain, jos tiedät, miksi uudempaa ei tarjota.',
    'Install the older release': 'Asenna vanhempi julkaisu',
    'an older release than the installed one': 'asennettua vanhempi julkaisu',
    'These shells in the tab end with it:': 'Nämä välilehden komentotulkit päättyvät sen mukana:',
    'The release offered to these {count} hosts is older than the one installed there. Install that older release anyway? Only when you know why the newer one is not offered.': 'Näille {count} isännälle tarjottu julkaisu on vanhempi kuin niihin asennettu. Asennetaanko vanhempi julkaisu silti? Vain, jos tiedät, miksi uudempaa ei tarjota.',
    'Its session ended: its browser ended with it.': 'Sen istunto päättyi: sen selain päättyi sen mukana.',
}

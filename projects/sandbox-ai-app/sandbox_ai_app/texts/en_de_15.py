"""English and German texts of the app, part 15 (i18n.TEXTS: every entry has both). The Connections page's flows of
the UDP relay (--allow-udp: datagram_view.py).

See texts/__init__.py: the parts are merged in order; a key may be in one part only."""

TEXTS = {
    # == Connections: the flows of the UDP relay (--allow-udp: datagram_view.notes) ==
    'The capture keeps {limit} bytes each way per flow: {cut} datagram(s) kept in part, {more} more only counted.': {
        'en': 'The capture keeps {limit} bytes each way per flow: {cut} datagram(s) kept in part, {more} more only counted.',
        'de': 'Der Mitschnitt behält {limit} Bytes je Richtung und Fluss: {cut} Datagramm(e) nur teilweise behalten, {more} weitere nur gezählt.'},
    "+{ms} ms: {error} (an ICMP error to the relay's datagram; the client saw none).": {
        'en': "+{ms} ms: {error} (an ICMP error to the relay's datagram; the client saw none).",
        'de': '+{ms} ms: {error} (ein ICMP-Fehler auf das Datagramm des Relays; der Client sah keinen).'},
    'The flow ended: {why}.': {
        'en': 'The flow ended: {why}.',
        'de': 'Der Fluss endete: {why}.'},
    # == Network dialog and the Allowances list: UDP targets (--allow-udp) ==
    'IP:PORT (UDP)': {
        'en': 'IP:PORT (UDP)',
        'de': 'IP:PORT (UDP)'},
    "UDP targets: each datagram goes through sandbox-ai's relay, which records it (Connections); separated by commas or spaces": {
        'en': "UDP targets: each datagram goes through sandbox-ai's relay, which records it (Connections); separated by commas or spaces",
        'de': 'UDP-Ziele: jedes Datagramm geht über das Relay von sandbox-ai, das es mitschneidet (Verbindungen); getrennt durch Kommas oder Leerzeichen'},
    'UDP port (relayed, recorded)': {
        'en': 'UDP port (relayed, recorded)',
        'de': 'UDP-Port (über das Relay, mitgeschnitten)'},
    'One line per row': {
        'en': 'One line per row',
        'de': 'Einzeilig (eingeklappt)'},
    'Every question and answer on one line, long texts cut (their whole text on hover and in Details); unchecked, on two lines': {
        'en': 'Every question and answer on one line, long texts cut (their whole text on hover and in Details); unchecked, on two lines',
        'de': 'Jede Frage und Antwort in einer Zeile, lange Texte gekürzt (der ganze Text beim Darüberfahren und unter Details); ohne Häkchen zweizeilig'},
    # == Approvals: the again note per address, a release's close, this address only (0.2.85) ==
    'allowed by a release meanwhile (not answered)': {
        'en': 'allowed by a release meanwhile (not answered)',
        'de': 'durch eine Freigabe inzwischen erlaubt (nicht beantwortet)'},
    '({name} again at this address: use Allow the name to end these questions)': {
        'en': '({name} again at this address: use Allow the name to end these questions)',
        'de': '({name} schon wieder unter dieser Adresse: Mit „Namen erlauben“ enden diese Rückfragen)'},
    '({name} again, at another address: use Allow the name to end these questions)': {
        'en': '({name} again, at another address: use Allow the name to end these questions)',
        'de': '({name} schon wieder, unter einer anderen Adresse: Mit „Namen erlauben“ enden diese Rückfragen)'},
    '({name} again at this address: a name opens HTTPS (port 443) only, so this address has to be allowed itself)': {
        'en': '({name} again at this address: a name opens HTTPS (port 443) only, so this address has to be allowed itself)',
        'de': '({name} schon wieder unter dieser Adresse: Ein Name öffnet nur HTTPS (Port 443), diese Adresse muss also selbst erlaubt werden)'},
    '({name} again, at another address: a name opens HTTPS (port 443) only, so this address has to be allowed itself)': {
        'en': '({name} again, at another address: a name opens HTTPS (port 443) only, so this address has to be allowed itself)',
        'de': '({name} schon wieder, unter einer anderen Adresse: Ein Name öffnet nur HTTPS (Port 443), diese Adresse muss also selbst erlaubt werden)'},
    '(the {nth} question for it at this address)': {
        'en': '(the {nth} question for it at this address)',
        'de': '(die {nth} Rückfrage dazu unter dieser Adresse)'},
    '(the {nth} address for this name)': {
        'en': '(the {nth} address for this name)',
        'de': '(die {nth} Adresse zu diesem Namen)'},
    # == Approvals: what each Allow keeps, automatic answers, the name allowed, History (0.2.85, review r2) ==
    "Allow the {count} open questions of {what} - {scope}?\n\nEach is answered as its own Allow would answer it: {connection}; a looked-up name is opened, a request, a tool call or a push goes through (at most for the run). A canary's alarm, a page to open and a known malicious package stay open for you.\n\n{list}": {
        'en': "Allow the {count} open questions of {what} - {scope}?\n\nEach is answered as its own Allow would answer it: {connection}; a looked-up name is opened, a request, a tool call or a push goes through (at most for the run). A canary's alarm, a page to open and a known malicious package stay open for you.\n\n{list}",
        'de': 'Die {count} offenen Rückfragen von {what} erlauben - {scope}?\n\nJede wird so beantwortet, wie ihr eigenes Erlauben sie beantworten würde: {connection}; ein nachgeschlagener Name wird geöffnet, eine Anfrage, ein Tool-Aufruf oder ein Push geht durch (höchstens für den Lauf). Der Alarm eines Canary, eine zu öffnende Seite und ein bekannt bösartiges Paket bleiben für Sie offen.\n\n{list}'},
    'This address only: {name} at another address is asked about again (Allow the name opens HTTPS (port 443) of every address that proves to be it).': {
        'en': 'This address only: {name} at another address is asked about again (Allow the name opens HTTPS (port 443) of every address that proves to be it).',
        'de': 'Nur diese Adresse: {name} unter einer anderen Adresse wird erneut erfragt („Namen erlauben“ öffnet HTTPS (Port 443) jeder Adresse, die sich als dieser Name erweist).'},
    'This address only: a name opens HTTPS (port 443) only, so {name} at this port is asked about at each address.': {
        'en': 'This address only: a name opens HTTPS (port 443) only, so {name} at this port is asked about at each address.',
        'de': 'Nur diese Adresse: Ein Name öffnet nur HTTPS (Port 443), daher wird {name} an diesem Port an jeder Adresse erfragt.'},
    'Allow always remembers {name} for the project and releases it for this run (every address that proves to be it, HTTPS port 443) if its certificate proves it on this connection; else this address only.': {
        'en': 'Allow always remembers {name} for the project and releases it for this run (every address that proves to be it, HTTPS port 443) if its certificate proves it on this connection; else this address only.',
        'de': '„Immer erlauben“ merkt {name} für das Projekt und gibt den Namen für diesen Lauf frei (jede Adresse, die sich als dieser Name erweist, HTTPS Port 443), wenn sein Zertifikat ihn auf dieser Verbindung beweist; sonst nur diese Adresse.'},
    'Allow always remembers {name} for the project and releases it for this run: every address that proves to be it (HTTPS, port 443).': {
        'en': 'Allow always remembers {name} for the project and releases it for this run: every address that proves to be it (HTTPS, port 443).',
        'de': '„Immer erlauben“ merkt {name} für das Projekt und gibt den Namen für diesen Lauf frei: jede Adresse, die sich als dieser Name erweist (HTTPS, Port 443).'},
    'Allow always remembers {name} for the project (sandbox-ai pinned it to this address).': {
        'en': 'Allow always remembers {name} for the project (sandbox-ai pinned it to this address).',
        'de': '„Immer erlauben“ merkt {name} für das Projekt (sandbox-ai hat den Namen auf diese Adresse festgeschrieben).'},
    'Allow always remembers this address only: {name} at another address is asked about again.': {
        'en': 'Allow always remembers this address only: {name} at another address is asked about again.',
        'de': '„Immer erlauben“ merkt nur diese Adresse: {name} unter einer anderen Adresse wird erneut erfragt.'},
    'allowed automatically (--ask allow)': {
        'en': 'allowed automatically (--ask allow)',
        'de': 'automatisch erlaubt (--ask allow)'},
    'refused automatically (--ask allow)': {
        'en': 'refused automatically (--ask allow)',
        'de': 'automatisch abgelehnt (--ask allow)'},
    'allowed automatically (released at the start: {what})': {
        'en': 'allowed automatically (released at the start: {what})',
        'de': 'automatisch erlaubt (beim Start freigegeben: {what})'},
    'refused automatically (released at the start: {what})': {
        'en': 'refused automatically (released at the start: {what})',
        'de': 'automatisch abgelehnt (beim Start freigegeben: {what})'},
    'the name {name}, once': {
        'en': 'the name {name}, once',
        'de': 'der Name {name}, einmal'},
    'the name {name}, for this run': {
        'en': 'the name {name}, for this run',
        'de': 'der Name {name}, für diesen Lauf'},
    'the name {name}, always': {
        'en': 'the name {name}, always',
        'de': 'der Name {name}, immer'},
    'answered, being applied': {
        'en': 'answered, being applied',
        'de': 'beantwortet, wird angewendet'},
    'released meanwhile: its address': {
        'en': 'released meanwhile: its address',
        'de': 'inzwischen freigegeben: seine Adresse'},
    'released meanwhile: {name} ({what})': {
        'en': 'released meanwhile: {name} ({what})',
        'de': 'inzwischen freigegeben: {name} ({what})'},
    'released meanwhile: {name}': {
        'en': 'released meanwhile: {name}',
        'de': 'inzwischen freigegeben: {name}'},
    'too many questions': {
        'en': 'too many questions',
        'de': 'zu viele Rückfragen'},
    'blocked always for this project': {
        'en': 'blocked always for this project',
        'de': 'für dieses Projekt immer blockiert'},
    'unreadable answer': {
        'en': 'unreadable answer',
        'de': 'unlesbare Antwort'},
    'the answer could not be handled': {
        'en': 'the answer could not be handled',
        'de': 'die Antwort konnte nicht verarbeitet werden'},
    'allowed with its connection question': {
        'en': 'allowed with its connection question',
        'de': 'mit ihrer Verbindungsrückfrage erlaubt'},
    'an address of a name you allowed (the name follows its addresses)': {
        'en': 'an address of a name you allowed (the name follows its addresses)',
        'de': 'eine Adresse eines Namens, den Sie erlaubt haben (der Name folgt seinen Adressen)'},
    "a connection's address is opened and remembered - where it names a host on HTTPS (port 443), the name instead if its certificate proves it on that connection: remembered and released for the run, every address that proves to be it": {
        'en': "a connection's address is opened and remembered - where it names a host on HTTPS (port 443), the name instead if its certificate proves it on that connection: remembered and released for the run, every address that proves to be it",
        'de': 'die Adresse einer Verbindung wird geöffnet und gemerkt - wo sie einen Host auf HTTPS (Port 443) nennt, stattdessen der Name, wenn sein Zertifikat ihn auf dieser Verbindung beweist: gemerkt und für den Lauf freigegeben, jede Adresse, die sich als dieser Name erweist'},
    "a connection's address is opened (that address only, not the name it claims: Allow the name on its question opens HTTPS (port 443) of every address of the name)": {
        'en': "a connection's address is opened (that address only, not the name it claims: Allow the name on its question opens HTTPS (port 443) of every address of the name)",
        'de': 'die Adresse einer Verbindung wird geöffnet (nur diese Adresse, nicht der Name, den sie angibt: „Namen erlauben“ an ihrer Rückfrage öffnet HTTPS (Port 443) jeder Adresse des Namens)'},
    'Allow the name at every address': {
        'en': 'Allow the name at every address',
        'de': 'Namen an jeder Adresse erlauben'},
    "{name} at any address until this sandbox stops: the agent picks the address (not checked before the connection); each connection must show the name's certificate": {
        'en': "{name} at any address until this sandbox stops: the agent picks the address (not checked before the connection); each connection must show the name's certificate",
        'de': '{name} an jeder Adresse, bis diese Sandbox endet: der Agent wählt die Adresse (vor der Verbindung nicht geprüft); jede Verbindung muss das Zertifikat des Namens zeigen'},
    'Offered where the name keeps asking at new addresses.': {
        'en': 'Offered where the name keeps asking at new addresses.',
        'de': 'Angeboten, wo der Name unter neuen Adressen immer wieder fragt.'},
    '({name} again, at an address that did not prove to be it: the name is released; use Allow the name at every address to end these questions)': {
        'en': '({name} again, at an address that did not prove to be it: the name is released; use Allow the name at every address to end these questions)',
        'de': '({name} schon wieder, unter einer Adresse, die sich nicht als dieser Name erwies: Der Name ist freigegeben; mit „Namen an jeder Adresse erlauben“ enden diese Rückfragen)'},
    '({name} again, at another address: use Allow the name at every address to end these questions)': {
        'en': '({name} again, at another address: use Allow the name at every address to end these questions)',
        'de': '({name} schon wieder, unter einer anderen Adresse: Mit „Namen an jeder Adresse erlauben“ enden diese Rückfragen)'},
    'Every port of {address}': {
        'en': 'Every port of {address}',
        'de': 'Jeder Port von {address}'},
    'Every port of {address} for {run}': {
        'en': 'Every port of {address} for {run}',
        'de': 'Jeder Port von {address} für {run}'},
    'Allow every port of {address} for {run}? Its next ports are not asked about any more (as --allow-net {address}).': {
        'en': 'Allow every port of {address} for {run}? Its next ports are not asked about any more (as --allow-net {address}).',
        'de': 'Jeden Port von {address} für {run} erlauben? Nach seinen nächsten Ports wird nicht mehr gefragt (wie --allow-net {address}).'},
    "Also for its later starts: written into the project's trusted .sandbox-ai.json (--allow-net {address}).": {
        'en': "Also for its later starts: written into the project's trusted .sandbox-ai.json (--allow-net {address}).",
        'de': 'Auch für spätere Starts: in die vertraute .sandbox-ai.json des Projekts geschrieben (--allow-net {address}).'},
    'As --allow-net {address}: no port of it is asked about any more.': {
        'en': 'As --allow-net {address}: no port of it is asked about any more.',
        'de': 'Wie --allow-net {address}: nach keinem seiner Ports wird mehr gefragt.'},
    # == whose names the proxy reads first, per part (net peek; ARTEX off, 2026-12-24) ==
    'Name before the question…': {
        'en': 'Name before the question…',
        'de': 'Name vor der Frage…'},
    'It reads no name first: every connection it was not allowed is asked about by its address.': {
        'en': 'It reads no name first: every connection it was not allowed is asked about by its address.',
        'de': 'Es liest zuerst keinen Namen: Nach jeder Verbindung, die ihm nicht erlaubt ist, wird anhand ihrer Adresse gefragt.'},
    'The proxy reads the name an HTTPS or HTTP connection sends before it asks; off: it is asked about by its address, and a port scan sees what is really open (sandbox-ai net peek). Now: {parts}': {
        'en': 'The proxy reads the name an HTTPS or HTTP connection sends before it asks; off: it is asked about by its address, and a port scan sees what is really open (sandbox-ai net peek). Now: {parts}',
        'de': 'Der Proxy liest den Namen, den eine HTTPS- oder HTTP-Verbindung sendet, bevor er fragt; aus: Es wird nach ihrer Adresse gefragt, und ein Portscan sieht, was wirklich offen ist (sandbox-ai net peek). Jetzt: {parts}'},
    '{part}: turn off': {
        'en': '{part}: turn off',
        'de': '{part}: ausschalten'},
    '{part}: turn on': {
        'en': '{part}: turn on',
        'de': '{part}: einschalten'},
    'Name before the question: {run}': {
        'en': 'Name before the question: {run}',
        'de': 'Name vor der Frage: {run}'},
    'Now: {parts}. On, the proxy reads the name an HTTPS or HTTP connection sends before it asks; off, it is asked about by its address, and a port scan sees what is really open.': {
        'en': 'Now: {parts}. On, the proxy reads the name an HTTPS or HTTP connection sends before it asks; off, it is asked about by its address, and a port scan sees what is really open.',
        'de': 'Jetzt: {parts}. An: Der Proxy liest den Namen, den eine HTTPS- oder HTTP-Verbindung sendet, bevor er fragt; aus: Es wird nach ihrer Adresse gefragt, und ein Portscan sieht, was wirklich offen ist.'},
}

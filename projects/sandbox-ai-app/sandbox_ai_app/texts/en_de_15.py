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
}

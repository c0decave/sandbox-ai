"""English and German texts of the app, part 14 (i18n.TEXTS: every entry has both). HTTP/3 in the wire view.

See texts/__init__.py: the parts are merged in order; a key may be in one part only."""

TEXTS = {
    # == HTTP/3 in the wire view (wire_view.py: the note "h3") ==
    "HTTP/3 (QUIC connection {connection}, stream {stream}): first the frames as the proxy's gateway received them, then the HTTP/1.1 it sent on to the server.": {
        'en': "HTTP/3 (QUIC connection {connection}, stream {stream}): first the frames as the proxy's gateway received them, then the HTTP/1.1 it sent on to the server.",
        'de': 'HTTP/3 (QUIC-Verbindung {connection}, Stream {stream}): zuerst die Frames, wie das Gateway des Proxys sie empfing, dann das HTTP/1.1, das er an den Server weiterschickte.',
    },
    "HTTP/3 (QUIC connection {connection}, stream {stream}): the frames as the proxy's gateway received them.": {
        'en': "HTTP/3 (QUIC connection {connection}, stream {stream}): the frames as the proxy's gateway received them.",
        'de': 'HTTP/3 (QUIC-Verbindung {connection}, Stream {stream}): die Frames, wie das Gateway des Proxys sie empfing.',
    },
    'The stream was reset ({code}).': {
        'en': 'The stream was reset ({code}).',
        'de': 'Der Stream wurde abgebrochen ({code}).',
    },
}

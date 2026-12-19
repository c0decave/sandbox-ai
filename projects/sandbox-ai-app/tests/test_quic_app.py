"""HTTP/3 in the app's Connections page: the wire view's note "h3" (wire_view.py) in the app's words."""


def test_the_h3_note_in_the_apps_words(qapp):
    from sandbox_ai_app.response_panes import note_text
    assert note_text({"kind": "h3", "quic_conn": 3, "stream": 4, "sent_on": True, "text": "x"}) == \
        "HTTP/3 (QUIC connection 3, stream 4): first the frames as the proxy's gateway received them, then the " \
        "HTTP/1.1 it sent on to the server."
    assert note_text({"kind": "h3", "quic_conn": 3, "stream": 0, "sent_on": False, "reset": 270, "text": "x"}) == \
        "HTTP/3 (QUIC connection 3, stream 0): the frames as the proxy's gateway received them. The stream was " \
        "reset (0x10e)."


def test_the_h3_note_in_german_finnish_and_polish(qapp):
    from sandbox_ai_app import i18n
    from sandbox_ai_app.response_panes import note_text
    before = i18n.language()
    try:
        i18n.set_language("de")
        assert note_text({"kind": "h3", "quic_conn": 1, "stream": 0, "sent_on": True}).startswith(
            "HTTP/3 (QUIC-Verbindung 1, Stream 0)")
        for code in ("fi", "pl"):
            i18n.set_language(code)
            assert not note_text({"kind": "h3", "quic_conn": 1, "stream": 0, "sent_on": True}).startswith(
                "HTTP/3 (QUIC connection")
    finally:
        i18n.set_language(before)

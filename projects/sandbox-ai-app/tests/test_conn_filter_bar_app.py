"""The filter bar of the Connections page, reworked (0.2.86; the user, 2026-12-21: "das Filtersystem in Verbindungen
überarbeiten und übersichtlicher machen"): one bar - a text (words, -word/!word to hide, *.example.org, host:NAME),
Outcome (with Problems in place of "only refused and errors"), Method, Status, Kind; More filters (protocol, content
type, size and time as one range each); the active filters as chips that remove themselves, one Reset filters, "N of
M shown" and what hides the rest; the search clearly a search (its scope named, Next across requests, "searching…");
shortcuts; a narrow window wraps without cutting anything off; 50,000 records stay responsive; the old state file's
filters are taken over. Offscreen, the real ConnectionsPage."""
import json
import os
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from sandbox_ai_app import backend, i18n, widgets  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

from test_conn_search_app import RECORDS, env, http, page_with, shown_urls  # noqa: E402,F401

TCP = {"time": "2026-12-19T12:00:00Z", "event": "tcp", "protocol": "redis", "destination": "192.0.2.6:6379",
       "connection": 7, "capture": {"file": "capture.bin"}, "bytes_out": 10, "bytes_in": 20}
UDP = {"time": "2026-12-19T12:01:00Z", "event": "udp", "protocol": "snmp", "destination": "192.0.2.5:161"}
FAILED = {"time": "2026-12-19T12:02:00Z", "event": "tls-upstream-failed", "host": "down.example", "failure": "refused",
          "error": "connect: refused", "destination": "192.0.2.9:443"}
MORE = RECORDS + [TCP, UDP, FAILED]


def targets(page):
    return [page.record_of(row).get("url") or page.record_of(row).get("destination")
            for row in range(page.table.rowCount())]


def put(widget, value):
    (widget.setEditText if isinstance(widget, QtWidgets.QComboBox) else widget.setText)(value)


def pick(combo, data):
    combo.setCurrentIndex(combo.findData(data))


def settle(page, qapp):
    page.filter_timer.stop()
    page.show_records()
    qapp.processEvents()


# -- each filter, alone and combined --


def test_the_text_takes_words_hides_with_minus_and_matches_host_patterns(qapp, env):
    page = page_with(qapp, MORE)
    for text, expected in (
            ("example.org", [0, 1, 4]), ("github", []), ("item 404", [2]), ("-example.org", [2, 3, 5, 6, 7]),
            ("!evil -redis -snmp -down", [0, 1, 2, 4]), ("*.example.net", [2, 3]), ("host:api.example.org", [0, 4]),
            ("-host:api.example.org example", [1, 2, 3, 7]), ('"item/3"', [2]), ("REDIS", [5])):
        page.filter.setText(text)
        settle(page, qapp)
        assert targets(page) == [targets_of(MORE[i]) for i in expected], (text, targets(page))
    page.deleteLater()


def targets_of(record):
    return record.get("url") or record.get("destination")


def test_outcome_problems_replaces_only_refused_and_errors(qapp, env):
    """Problems: the red and amber rows (refused, an error, a destination that did not answer, credits used up) -
    what "only refused and errors" showed; one combo, so "only refused" and outcome "allowed" no longer contradict."""
    page = page_with(qapp, MORE)
    assert not hasattr(page, "refused"), "the check box is gone: Outcome › Problems"
    assert page.f_outcome.itemData(1) == "problems"
    pick(page.f_outcome, "problems")
    qapp.processEvents()
    assert targets(page) == [targets_of(MORE[i]) for i in (3, 7)]
    pick(page.f_outcome, "allowed")
    qapp.processEvents()
    assert targets_of(MORE[3]) not in targets(page) and targets_of(MORE[0]) in targets(page)
    page.deleteLater()


def test_method_status_and_kind(qapp, env):
    page = page_with(qapp, MORE)
    put(page.f_method, "redis")  # (the Method column shows a connection's protocol: the filter reads the same)
    settle(page, qapp)
    assert targets(page) == [TCP["destination"]]
    put(page.f_method, "post, get")
    settle(page, qapp)
    assert targets(page) == [targets_of(MORE[i]) for i in range(5)]
    put(page.f_method, "")
    assert [page.f_status.itemText(i) for i in range(page.f_status.count())] == ["", "2xx", "3xx", "4xx", "5xx", "none"]
    put(page.f_status, "4xx")
    settle(page, qapp)
    assert targets(page) == [targets_of(MORE[i]) for i in (2, 4)]
    put(page.f_status, "")
    for kind, expected in (("http", [0, 1, 2, 3, 4]), ("tcp", [5]), ("udp", [6]), ("connection", [7])):
        pick(page.f_kind, kind)
        qapp.processEvents()
        assert targets(page) == [targets_of(MORE[i]) for i in expected], kind
    put(page.f_status, "4xx")
    put(page.f_method, "GET")
    pick(page.f_kind, "http")
    settle(page, qapp)
    assert targets(page) == [targets_of(MORE[4])], "combined: each narrows further"
    page.deleteLater()


def test_more_filters_are_ranges_with_labels_and_a_count(qapp, env):
    page = page_with(qapp, MORE)
    assert page.more_row.isHidden() and page.more_filters.text() == "More filters"
    page.more_filters.click()
    assert not page.more_row.isHidden()
    for widget, value, expected in ((page.f_size, "50k-", [1]), (page.f_size, "<1102", [0, 5]),
                                    (page.f_time, "10:03-11:00", [2, 3, 4]), (page.f_type, "image", [1]),
                                    (page.f_protocol, "snmp", [6])):
        page.clear_filters.click()
        widget.setText(value)
        settle(page, qapp)
        assert targets(page) == [targets_of(MORE[i]) for i in expected], value
    page.f_size.setText("1k-")
    settle(page, qapp)
    assert page.more_filters.text() == "More filters (2)"
    labels = [label.text() for label in page.more_row.findChildren(QtWidgets.QLabel)]
    assert labels == ["Protocol", "Content type", "Size", "Time"], "each field says what it is, also when filled"
    page.deleteLater()


def test_a_time_range_across_midnight(qapp, env):
    night = [http(n, host="a.example") for n in range(3)]
    for record, stamp in zip(night, ("2026-12-19T23:00:00Z", "2026-12-20T00:45:00Z", "2026-12-20T03:00:00Z")):
        record["time"] = stamp
    page = page_with(qapp, night)
    page.f_time.setText("00:30-02:00")
    settle(page, qapp)
    assert targets(page) == [night[1]["url"]]
    page.deleteLater()


def test_a_wrong_value_marks_its_field_with_a_translated_tooltip_and_the_rest_still_filter(qapp, env):
    page = page_with(qapp, MORE)
    page.f_size.setText("lots")
    put(page.f_method, "POST")
    settle(page, qapp)
    assert page.f_size.property("invalid") is True and "10k-2M" in page.f_size.toolTip()
    assert targets(page) == [targets_of(MORE[i]) for i in (2, 3)]
    put(page.f_status, "refused")  # (refusals are an outcome: Status takes numbers and classes)
    settle(page, qapp)
    assert page.f_status.lineEdit().property("invalid") is True and "Outcome" in page.f_status.toolTip()
    i18n.set_language("de")
    try:
        settle(page, qapp)
        assert "10k-2M" in page.f_size.toolTip() and page.f_size.toolTip() != tooltip_en(page)
    finally:
        i18n.set_language("en")
    page.f_size.setText("10k-")
    put(page.f_status, "")
    settle(page, qapp)
    assert page.f_size.property("invalid") is False and page.f_size.toolTip() == tooltip_en(page)
    assert not hasattr(page, "filter_note"), "no line below everything: the field itself says it"
    page.deleteLater()


def tooltip_en(page):
    return page.size_tip


# -- chips, reset and the count --


def test_chips_name_each_active_filter_and_remove_it(qapp, env):
    page = page_with(qapp, MORE)
    assert page.count_label.text() == "All 8 shown" and not page.chip_texts()
    assert not page.clear_filters.isEnabled(), "nothing narrows: nothing to reset"
    page.filter.setText("example")
    pick(page.f_outcome, "problems")
    page.f_time.setText("10:00-")
    page.search.setText("hello")
    page.search_only.setChecked(True)
    settle(page, qapp)
    assert page.chip_texts() == ["Text: example", "Outcome: problems (refused, errors, failed)", "Time: 10:00-",
                                 "Search: hello (only matching)"]
    assert page.clear_filters.isEnabled()
    chip = page.chip_buttons()[1]
    assert chip.toolTip() and chip.accessibleName()
    chip.click()
    qapp.processEvents()
    assert page.f_outcome.currentData() == "" and "Outcome" not in " ".join(page.chip_texts())
    page.clear_filters.click()
    qapp.processEvents()
    assert page.chip_texts() == [] and page.table.rowCount() == 8 and not page.search_only.isChecked()
    assert page.filter.text() == "" and page.f_time.text() == "" and page.search.text() == "hello", \
        "Reset clears all that narrows the table; the search text stays (it only marks now)"
    assert not page.clear_filters.isEnabled()
    page.deleteLater()


def test_the_count_and_what_hides_the_rest(qapp, env):
    page = page_with(qapp, MORE)
    put(page.f_status, "4xx")
    settle(page, qapp)
    assert page.count_label.text() == "2 of 8 shown"
    pick(page.f_kind, "udp")
    qapp.processEvents()
    assert page.table.rowCount() == 0
    assert page.count_label.text() == "None of 8 shown – hidden by: Status, Kind"
    page.records, page.base = [], 100
    page.show_records()
    assert page.count_label.text() == ""
    page.deleteLater()


def test_the_count_follows_appended_records(qapp, env):
    page = page_with(qapp, RECORDS)
    put(page.f_method, "GET")
    settle(page, qapp)
    assert page.count_label.text() == "3 of 5 shown"
    page.append(("log", 2), [http(9), http(10, method="POST")])
    qapp.processEvents()
    assert page.count_label.text() == "4 of 7 shown" and page.table.rowCount() == 4
    page.deleteLater()


def test_the_rows_menu_shows_only_or_hides_a_host(qapp, env):
    page = page_with(qapp, MORE)
    page.table.selectRow(0)
    entries = {entry[0]: entry for entry in page.table.menu_entries() if entry}
    assert "Show only api.example.org" in entries and "Hide api.example.org" in entries
    entries["Hide api.example.org"][3]()
    settle(page, qapp)
    assert page.filter.text() == "-host:api.example.org" and targets_of(MORE[0]) not in targets(page)
    page.filter.setText("")
    settle(page, qapp)
    page.table.selectRow(0)
    entries = {entry[0]: entry for entry in page.table.menu_entries() if entry}
    entries["Show only api.example.org"][3]()
    settle(page, qapp)
    assert page.filter.text() == "host:api.example.org" and targets(page) == [targets_of(MORE[i]) for i in (0, 4)]
    page.deleteLater()


# -- the search --


def test_the_search_names_its_scope_and_next_goes_to_the_next_request(qapp, env, wait):
    page = page_with(qapp, RECORDS)
    page.search.setText("not found")
    page.apply_search()
    assert wait(lambda: page.search_job is None)
    assert page.search_count.text() == "requests found: 1", "(no request chosen: nothing said of one)"
    page.search_next.click()  # (from no request chosen: to the one that has it)
    qapp.processEvents()
    assert page.record_of(widgets.selected_rows(page.table)[0])["url"] == RECORDS[2]["url"]
    assert page.search_count.text() == "in this request: 1 of 2 · requests found: 1"
    page.search.setText("PNG")
    page.apply_search()
    assert wait(lambda: page.search_job is None)
    page.table.selectRow(0)
    qapp.processEvents()
    page.search_next.click()
    qapp.processEvents()
    assert page.record_of(widgets.selected_rows(page.table)[0])["url"] == RECORDS[1]["url"]
    page.deleteLater()


def test_searching_is_said_while_the_table_waits(qapp, env, monkeypatch):
    page = page_with(qapp, RECORDS)
    started = []
    monkeypatch.setattr("sandbox_ai_app.conn_page_filters.background", lambda *a, **k: started.append(k))
    page.search.setText("hello")
    page.search_only.setChecked(True)
    page.apply_search()
    assert started and page.table.rowCount() == 0
    assert "searching…" in page.search_count.text() and "searching…" in page.count_label.text()
    page.deleteLater()


def test_case_and_regex_are_check_boxes_with_tooltips(qapp, env):
    """Check boxes, as every on/off of the app (tests/test_buttons.py: no button that stays pressed)."""
    page = page_with(qapp, RECORDS)
    for button in (page.search_case, page.search_regex):
        assert isinstance(button, QtWidgets.QCheckBox) and button.toolTip() and button.accessibleName()
    assert page.more_filters.property("disclosure")
    labels = [label.text() for label in page.findChildren(QtWidgets.QLabel)]
    assert "Search" in labels and "Filter" in labels
    page.deleteLater()


def test_records_appended_while_narrowing_are_searched_with_their_captured_bytes(qapp, env, wait):
    """Bug: an appended record was searched with hits(record), the background search with hits(captured(record)): a
    connection that was no HTTP arriving live was never found by its bytes. Both go through the same reader now."""
    page = page_with(qapp, RECORDS)
    page.captured_reader = lambda: (lambda record: {**record, "_capture": [[0, "out", b"AUTH s3cret-token"]]}
                                    if "capture" in record else record)
    page.search.setText("s3cret-token")
    page.search_only.setChecked(True)
    page.apply_search()
    assert wait(lambda: page.search_job is None and page.table.rowCount() == 0)
    page.append(("log", 2), [TCP])
    assert wait(lambda: page.table.rowCount() == 1)
    assert page.record_of(0)["destination"] == TCP["destination"]
    page.deleteLater()


# -- keyboard --


def shown_page(qapp, records):
    page = page_with(qapp, records)
    page.load = lambda *a, **k: None  # (no log chosen: the records stay)
    page.resize(1280, 800)
    page.show()
    page.activateWindow()
    QtWidgets.QApplication.setActiveWindow(page)
    qapp.processEvents()
    page.records, page.base = list(records), 0
    page.show_records()
    return page


def test_shortcuts_focus_the_search_and_the_filter_and_esc_clears(qapp, env, wait):
    page = shown_page(qapp, RECORDS)
    page.table.setFocus()
    QTest.keyClick(page.table, Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier)
    assert wait(lambda: page.search.hasFocus(), 2), "Ctrl+F: the search"
    QTest.keyClick(page.search, Qt.Key.Key_L, Qt.KeyboardModifier.ControlModifier)
    assert wait(lambda: page.filter.hasFocus(), 2), "Ctrl+L: the filter"
    page.table.setFocus()
    QTest.keyClick(page.table, Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
    assert wait(lambda: page.filter.hasFocus(), 2), "Ctrl+Shift+F: the filter"
    page.filter.setText("example")
    QTest.keyClick(page.filter, Qt.Key.Key_Escape)
    assert page.filter.text() == ""
    page.search.setText("hello")
    QTest.keyClick(page.search, Qt.Key.Key_Escape)
    assert page.search.text() == ""
    put(page.f_status, "4xx")
    QTest.keyClick(page.f_status.lineEdit(), Qt.Key.Key_Escape)
    assert page.f_status.currentText() == ""
    page.close()
    page.deleteLater()


def test_f3_and_shift_f3_step_through_the_matches(qapp, env, wait):
    page = shown_page(qapp, RECORDS)
    page.search.setText("hello")
    page.apply_search()
    assert wait(lambda: page.search_job is None)
    page.table.selectRow(0)
    qapp.processEvents()
    assert page.search_count.text().startswith("in this request: 1 of 3")
    QTest.keyClick(page.table, Qt.Key.Key_F3)
    assert page.search_count.text().startswith("in this request: 2 of 3")
    QTest.keyClick(page.table, Qt.Key.Key_F3, Qt.KeyboardModifier.ShiftModifier)
    assert page.search_count.text().startswith("in this request: 1 of 3")
    page.close()
    page.deleteLater()


# -- narrow windows --


@pytest.mark.parametrize("language", ["en", "de"])
@pytest.mark.parametrize("width", [1280, 900, 640])
def test_nothing_is_cut_off_and_the_bar_wraps(qapp, env, wait, language, width):
    i18n.set_language(language)
    try:
        from sandbox_ai_app.ui import ConnectionsPage
        page = ConnectionsPage(backend.SandboxAI())
        page.listing += 1
        page.load = lambda *a, **k: None
        page.more_filters.setChecked(True)
        page.resize(width, 800)
        page.show()
        qapp.processEvents()
        page.records, page.base = list(MORE), 0
        page.filter.setText("example")
        pick(page.f_outcome, "problems")
        settle(page, qapp)
        page.search.setText("example")  # (the search's count, as long as it gets, wraps too)
        page.apply_search()
        page.table.selectRow(0)
        assert wait(lambda: page.search_job is None and "·" in page.search_count.text())
        wait(lambda: False, 0.2)  # (the rows laid out again)
        controls = [w for w in page.filter_controls() if w.isVisible()]
        assert page.search_count in controls and page.count_label in controls
        assert len(controls) > 15
        boxes = []
        for widget in controls:
            top_left = widget.mapTo(page, QPoint(0, 0))
            box = (top_left.x(), top_left.y(), widget.width(), widget.height())
            assert top_left.x() >= 0 and top_left.x() + widget.width() <= page.width(), (widget, box, width)
            assert widget.width() >= min(widget.minimumSizeHint().width(), widget.sizeHint().width()), (widget, box)
            boxes.append((widget, box))
        for i, (one, a) in enumerate(boxes):  # (no two overlap)
            for other, b in boxes[i + 1:]:
                if one.isAncestorOf(other) or other.isAncestorOf(one):
                    continue
                assert a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0] or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1], \
                    (one, other, a, b)
        if width == 1280:  # the main bar in one line
            bar = [page.filter, page.f_outcome, page.f_method, page.f_status, page.f_kind, page.more_filters]
            middles = [w.mapTo(page, w.rect().center()).y() for w in bar]
            assert max(middles) - min(middles) <= 4, middles
        for label in page.findChildren(QtWidgets.QLabel):  # a label stays with its field (same line) when it wraps
            field = label.buddy()
            if field is not None and label.isVisible() and field.isVisible():
                assert abs(field.mapTo(page, field.rect().center()).y() - label.mapTo(page, label.rect().center()).y()) \
                    <= 4, (label.text(), width)
                assert field.mapTo(page, QPoint(0, 0)).x() > label.mapTo(page, QPoint(0, 0)).x()
        page.close()
        page.deleteLater()
    finally:
        i18n.set_language("en")


# -- remembered, also from an old state file --


def test_new_filters_are_remembered(qapp, env, tmp_path):
    from sandbox_ai_app import state
    page = page_with(qapp, MORE)
    kept = state.State(tmp_path / "state.json", delay=10 ** 6)
    page.keep_search_state(kept)
    page.filter.setText("-evil")
    pick(page.f_kind, "tcp")
    put(page.f_status, "5xx")
    page.more_filters.setChecked(True)
    page.f_size.setText("1k-2M")
    page.f_time.setText("10:00-11:00")
    kept.flush()
    again = page_with(qapp, MORE)
    again.keep_search_state(state.State(tmp_path / "state.json"))
    assert again.filter.text() == "-evil" and again.f_kind.currentData() == "tcp"
    assert again.f_status.currentText() == "5xx" and again.more_filters.isChecked()
    assert again.f_size.text() == "1k-2M" and again.f_time.text() == "10:00-11:00"
    page.deleteLater()
    again.deleteLater()


def test_an_old_state_file_is_taken_over(qapp, env, tmp_path):
    """0.2.85's keys: "only refused and errors" ticked becomes Outcome › Problems; the host field goes into the text
    (host:NAME), min./max. size and from/to into one range each. A damaged value is left out, not an error."""
    from sandbox_ai_app import state
    (tmp_path / "state.json").write_text(json.dumps({
        "texts": {"connections-filter": "pypi", "connections-f-host": "*.example.org", "connections-f-min": "10k",
                  "connections-f-max": "2M", "connections-f-since": "10:15", "connections-f-until": "",
                  "connections-f-status": "4xx", "connections-f-method": "GET"},
        "checks": {"connections-refused": True, "connections-search-regex": "yes"},
        "choices": {"connections-f-outcome": 42}}))
    kept = state.State(tmp_path / "state.json", delay=10 ** 6)
    page = page_with(qapp, MORE)
    page.keep_search_state(kept)
    assert page.filter.text() == "pypi host:*.example.org" and page.f_outcome.currentData() == "problems"
    assert page.f_size.text() == "10k-2M" and page.f_time.text() == "10:15-"
    assert page.f_status.currentText() == "4xx" and page.f_method.currentText() == "GET"
    assert page.more_filters.isChecked(), "a remembered More filter is shown"
    assert not page.search_regex.isChecked()
    kept.flush()
    saved = json.loads((tmp_path / "state.json").read_text())
    assert "connections-refused" not in saved["checks"] and "connections-f-host" not in saved["texts"]
    assert saved["choices"]["connections-f-outcome"] == "problems"
    page.deleteLater()


# -- 50,000 records --


def test_fifty_thousand_records_stay_responsive(qapp, env, wait):
    records = [http(n, host=f"h{n % 50}.example.org", status=(200, 404, 500)[n % 3]) for n in range(50000)]
    page = page_with(qapp, records)  # (the rows are made once here: kept in the row cache)
    assert page.table.rowCount() == 50000
    keys, longest = "h7.example", 0.0
    for at in range(1, len(keys) + 1):  # typing: each key only restarts the pause
        started = time.perf_counter()
        page.filter.setText(keys[:at])
        qapp.processEvents()
        longest = max(longest, time.perf_counter() - started)
    assert longest < 0.03, f"a key took {longest * 1000:.1f} ms"
    assert page.table.rowCount() == 50000, "nothing filtered before the pause"
    started = time.perf_counter()
    page.filter_timer.timeout.emit()  # (the pause is over)
    applied = time.perf_counter() - started
    assert page.table.rowCount() == 1000
    steps = {"type": longest, "apply text": applied}
    for name, change in (("status", lambda: put(page.f_status, "4xx")), ("outcome", lambda: pick(page.f_outcome, "allowed")),
                         ("reset", lambda: page.clear_filters.click())):
        started = time.perf_counter()
        change()
        page.filter_timer.stop()
        page.show_records()
        steps[name] = time.perf_counter() - started
    print("50k:", {name: f"{value * 1000:.0f} ms" for name, value in steps.items()})
    assert page.table.rowCount() == 50000
    assert max(steps.values()) < 0.3, steps  # (here: 30-90 ms; all 50,000 rows shown again is the most)
    page.deleteLater()


# -- review 0.2.86 (an independent pass): bugs found, each kept as a regression test --


def test_a_time_range_from_a_round_hour_before_the_first_record(qapp, env):
    """The log's first record is at 10:01; 10:00-10:02 (a round hour, a little before it) showed nothing: 10:00 was
    taken as the next day's. An impossible time (25:00) is a wrong value (the field red), not an empty table."""
    page = page_with(qapp, RECORDS)
    page.more_filters.setChecked(True)
    page.f_time.setText("10:00-10:02")
    settle(page, qapp)
    assert shown_urls(page) == [RECORDS[0]["url"], RECORDS[1]["url"]]
    page.f_time.setText("25:00-")
    settle(page, qapp)
    assert page.f_time.property("invalid") is True and page.table.rowCount() == len(RECORDS)
    page.deleteLater()


def test_the_logs_start_is_its_first_record_with_a_time(qapp, env):
    """A first record without a time (a record of an older sandbox-ai) left the page without the log's start: a
    range past midnight then found nothing."""
    night = [{"event": "http", "url": "https://a.example/none"}] + [http(n, host="a.example") for n in range(3)]
    for record, stamp in zip(night[1:], ("2026-12-19T23:00:00Z", "2026-12-20T00:45:00Z", "2026-12-20T03:00:00Z")):
        record["time"] = stamp
    page = page_with(qapp, night)
    page.f_time.setText("23:30-02:00")
    settle(page, qapp)
    assert shown_urls(page) == [night[2]["url"]]
    page.deleteLater()


def test_show_only_a_host_replaces_the_host_shown_only_before(qapp, env):
    """Show only cdn…, then Show only api…: both host: terms stayed, each excluding the other - an empty table."""
    page = page_with(qapp, MORE)
    page.filter.setText("-evil host:cdn.example.org")
    settle(page, qapp)
    page.filter.setText("-evil")
    settle(page, qapp)
    page.table.selectRow(0)
    entries = {entry[0]: entry for entry in page.table.menu_entries() if entry}
    page.filter.setText("-evil host:cdn.example.org")  # (shown only before; the row chosen is api.example.org's)
    entries["Show only api.example.org"][3]()
    settle(page, qapp)
    assert page.filter.text() == "-evil host:api.example.org"
    assert targets(page) == [targets_of(MORE[i]) for i in (0, 4)]
    page.deleteLater()


def test_records_appended_while_searching_are_found_without_only_matching(qapp, env, wait):
    """Only matching off: a record that came while following was never searched - "requests found" stayed and Next
    never reached it."""
    page = page_with(qapp, RECORDS)
    page.search.setText("needle-xyz")
    page.apply_search()
    assert wait(lambda: page.search_job is None)
    assert page.search_count.text() == "none found"
    page.append(("log", 2), [http(9, body="a needle-xyz here")])
    assert wait(lambda: page.search_count.text() == "requests found: 1")
    page.search_next.click()
    qapp.processEvents()
    assert page.record_of(widgets.selected_rows(page.table)[0])["url"].endswith("/item/9")
    page.deleteLater()


def test_a_filter_an_older_sandbox_ai_lacks_is_named_as_the_field_is(qapp, env, monkeypatch):
    """The tooltip said "cannot filter by content_type" - the code's name, untranslated; now the field's label."""
    page = page_with(qapp, RECORDS)
    real = page.finder()

    class Older:
        host_of, outcome_of, Search = real.host_of, real.outcome_of, real.Search

        @staticmethod
        def Filters(content_type=None, **given):  # noqa: N802
            if content_type is not None:
                raise TypeError("content_type")
            return real.Filters(**given)
    monkeypatch.setattr(page, "finder", lambda: Older)
    page.f_type.setText("image")
    settle(page, qapp)
    assert "Content type" in page.f_type.toolTip() and "content_type" not in page.f_type.toolTip()
    i18n.set_language("de")
    try:
        settle(page, qapp)
        assert "Inhaltstyp" in page.f_type.toolTip()
    finally:
        i18n.set_language("en")
    page.deleteLater()


def test_an_old_status_refused_becomes_the_outcome_refused(qapp, env, tmp_path):
    """0.2.84/0.2.85's Status took "refused"; 0.2.86's says refusals are an Outcome - a kept "refused" came back as a
    red field. Now it is taken over as Outcome › refused (the field empty)."""
    from sandbox_ai_app import state
    (tmp_path / "state.json").write_text(json.dumps({"texts": {"connections-f-status": " Refused "}}))
    kept = state.State(tmp_path / "state.json", delay=10 ** 6)
    page = page_with(qapp, MORE)
    page.keep_search_state(kept)
    assert page.f_status.currentText() == "" and page.f_outcome.currentData() == "refused"
    assert page.f_status.lineEdit().property("invalid") is not True
    kept.flush()
    saved = json.loads((tmp_path / "state.json").read_text())
    assert saved["texts"].get("connections-f-status", "") == "" and saved["choices"]["connections-f-outcome"] == "refused"
    page.deleteLater()

"""Search and filters of the Connections page (sandbox-ai 0.2.84; the user, 2026-12-19: "Bei 'Verbindungen' noch suchen
und filtern mit einbauen"): a full-text search over the wire message of request and answer, case-insensitive unless
asked, a regular expression on request, its matches marked in the request and the response with next, previous and a
count, the table narrowed to the records that hold it (in the background: thousands of records stay smooth); filters by
host (*.example.org), method, status (4xx, none, refused), outcome, content type, size and time, combinable, cleared
with one button and remembered. Offscreen.

Changed on purpose in 0.2.86 (the filter bar reworked, test_conn_filter_bar_app.py): the host field is the text's
host:NAME or *.example.org, min./max. size and from/to one range field each, status "refused" is Outcome › refused, a
wrong value marks its field (no line below), and the search names its scope ("in this request: 1 of 3") and steps
across the requests."""
import os
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, widgets  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture
def env(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    return tmp_path


def http(n, host="api.example.org", method="GET", status=200, body="hello", ctype="text/plain", **more):
    return {"time": f"2026-12-19T10:{n % 60:02d}:00Z", "event": "http", "method": method, "status": status,
            "url": f"https://{host}/item/{n}", "bytes_out": 100, "bytes_in": 1000 + n,
            "request": {"headers": [["Host", host]], "body": None,
                        "wire": {"head": f"{method} /item/{n} HTTP/1.1\r\nHost: {host}\r\nX-Note: hello"}},
            "response": {"status_line": f"HTTP/1.1 {status} X", "headers": [["Content-Type", ctype]],
                         "body": {"size": len(body), "text": body},
                         "wire": {"head": f"HTTP/1.1 {status} X\r\nContent-Type: {ctype}"}}, **more}


RECORDS = [http(1), http(2, host="cdn.example.org", ctype="image/png", body="PNG", bytes_in=90000),
           http(3, host="shop.example.net", method="POST", status=404, body="Not Found"),
           {"time": "2026-12-19T11:00:00Z", "event": "denied", "method": "POST", "url": "https://evil.example.net/x",
            "reason": "no", "request": {"headers": [["Host", "evil.example.net"]]}},
           http(5, status=403, pentest_all={"profile": "pentest-everything", "was": "deny"})]


def page_with(qapp, records):
    from sandbox_ai_app.ui import ConnectionsPage
    page = ConnectionsPage(backend.SandboxAI())
    page.listing += 1  # (the listing of this machine's log folders still on its way is dropped: these records stay)
    page.records, page.base = list(records), 0
    page.show_records()
    qapp.processEvents()
    return page


def shown_urls(page):
    return [page.record_of(row).get("url") for row in range(page.table.rowCount())]


def test_each_filter_narrows_the_table_and_they_combine(qapp, env):
    page = page_with(qapp, RECORDS)
    assert page.table.rowCount() == 5
    for widget, value, expected in (
            (page.filter, "*.example.org", [0, 1, 4]), (page.filter, "host:shop.example.net", [2]),
            (page.f_method, "post", [2, 3]), (page.f_status, "4xx", [2, 4]),
            (page.f_type, "image", [1]), (page.f_size, "50k-", [1]), (page.f_size, "-1103", [0, 2]),
            (page.f_time, "10:03-", [2, 3, 4]), (page.f_time, "-10:02", [0, 1])):
        page.clear_filters.click()
        (widget.setEditText if isinstance(widget, QtWidgets.QComboBox) else widget.setText)(value)
        page.show_records()
        assert shown_urls(page) == [RECORDS[i]["url"] for i in sorted(set(expected))], (value, shown_urls(page))
    page.clear_filters.click()
    page.f_outcome.setCurrentIndex(page.f_outcome.findData("pentest-all"))
    page.show_records()
    assert shown_urls(page) == [RECORDS[4]["url"]]
    page.f_outcome.setCurrentIndex(page.f_outcome.findData("refused"))
    page.filter.setText("*.example.net")
    page.show_records()
    assert shown_urls(page) == [RECORDS[3]["url"]]
    page.clear_filters.click()
    page.show_records()
    assert page.table.rowCount() == 5 and page.filter.text() == "" and page.f_outcome.currentData() == ""
    page.deleteLater()


def test_a_wrong_filter_is_said_and_the_others_still_apply(qapp, env):
    page = page_with(qapp, RECORDS)
    page.f_status.setEditText("2x")
    page.f_method.setEditText("POST")
    page.show_records()
    assert page.f_status.lineEdit().property("invalid") is True and "status" in page.f_status.toolTip()
    assert shown_urls(page) == [RECORDS[2]["url"], RECORDS[3]["url"]]
    page.deleteLater()


def test_the_filters_and_the_search_are_remembered(qapp, env, tmp_path):
    from sandbox_ai_app import state
    page = page_with(qapp, RECORDS)
    kept = state.State(tmp_path / "state.json", delay=10 ** 6)
    page.keep_search_state(kept)
    page.filter.setText("*.example.org")
    page.f_outcome.setCurrentIndex(page.f_outcome.findData("asked"))
    page.search.setText("hello")
    page.search_regex.setChecked(True)
    kept.flush()
    again = page_with(qapp, RECORDS)
    again.keep_search_state(state.State(tmp_path / "state.json"))
    assert again.filter.text() == "*.example.org" and again.f_outcome.currentData() == "asked"
    assert again.search.text() == "hello" and again.search_regex.isChecked()
    page.deleteLater()
    again.deleteLater()


def test_the_search_marks_its_matches_with_next_previous_and_a_count(qapp, env, wait):
    page = page_with(qapp, RECORDS)
    page.search.setText("HELLO")
    page.table.selectRow(0)
    qapp.processEvents()
    page.apply_search()
    assert wait(lambda: page.search_job is None)
    # "X-Note: hello" in the request, "hello" in the answer's All, Headers has none, Body "hello"; every request but the
    # refused one has an X-Note: hello
    assert page.search_count.text() == "in this request: 1 of 3 · requests found: 4"
    assert len(page.detail.extraSelections()) == 1 and len(page.response.all.extraSelections()) == 1
    page.search_next.click()
    assert page.search_count.text().startswith("in this request: 2 of 3")
    page.search_previous.click()
    page.search_previous.click()  # (before the first match of the first request: the last request's last match)
    assert page.search_count.text().startswith("in this request: 3 of 3")
    assert page.record_of(widgets.selected_rows(page.table)[0])["url"] == RECORDS[4]["url"]
    page.search_next.click()  # (round: the first request again)
    assert page.search_count.text().startswith("in this request: 1 of 3")
    assert page.record_of(widgets.selected_rows(page.table)[0])["url"] == RECORDS[0]["url"]
    page.search_case.setChecked(True)
    page.apply_search()
    assert wait(lambda: page.search_job is None)
    assert page.search_count.text() == "none found" and not page.detail.extraSelections()
    page.search_case.setChecked(False)
    page.search_regex.setChecked(True)
    page.search.setText("hel+o|PNG")
    page.apply_search()
    assert page.search_count.text().startswith("in this request: 1 of 3")
    page.search.setText("(")
    page.apply_search()
    assert "regular expression" in page.search_count.toolTip() and page.search_count.text() == "not a regular expression"
    page.deleteLater()


def test_only_matching_narrows_the_table_in_the_background(qapp, env, wait):
    page = page_with(qapp, RECORDS)
    page.search.setText("not found")
    page.search_only.setChecked(True)
    page.apply_search()
    assert wait(lambda: shown_urls(page) == [RECORDS[2]["url"]])
    page.search.setText("")
    page.apply_search()
    assert wait(lambda: page.table.rowCount() == 5)
    page.deleteLater()


def test_five_thousand_records_are_filtered_and_searched_without_holding_up_the_window(qapp, env, wait):
    records = [http(n, host=f"h{n % 50}.example.org", body=("lorem ipsum " * 150) + (" needle" if n % 997 == 0 else ""))
               for n in range(5000)]
    page = page_with(qapp, records)
    started = time.perf_counter()
    page.filter.setText("host:h7.example.org")
    page.f_status.setEditText("2xx")
    page.show_records()
    assert page.table.rowCount() == 100 and time.perf_counter() - started < 1.5
    page.clear_filters.click()
    page.show_records()
    page.search.setText("needle")
    page.search_only.setChecked(True)
    started = time.perf_counter()
    page.apply_search()
    assert time.perf_counter() - started < 0.3  # (the search of the bodies runs in a thread)
    assert wait(lambda: page.table.rowCount() == 6, timeout=10)
    assert time.perf_counter() - started < 6
    page.deleteLater()

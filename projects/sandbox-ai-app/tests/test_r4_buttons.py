"""Buttons instead of pointers and commands (dead-end audit r4 P8-P11): a GPU in Add device… restarts the session
with it after the one restart question; a team whose board uses MCP servers the project defines registers them on
the team's host and starts; the usage poll's "allow … in Settings > Usage limits first" opens that setting; a
damaged path the clean-up left alone is removed after one question."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402

from sandbox_ai_app import backend, restart_question, short_notices, ui, widgets  # noqa: E402
from test_devices_dialog import CT1, LISTING, backend_entries, rows  # noqa: E402
from test_ui import env, window  # noqa: E402,F401


# -- P8: a GPU in Add device… ------------------------------------------------------------------------------------------

def test_a_gpu_can_be_chosen_where_the_session_can_restart_with_it(qapp):
    dialog = ui.DeviceDialog(None, [], "Add device to web on ct1", host="ct1", scanned=backend_entries(),
                             listing=LISTING, restart=True)
    found = rows(dialog)
    chosen = {value: enabled for _, value, enabled in found if value}
    assert chosen["nvidia"], "not greyed: choosing it asks the one restart question"
    assert any(text.endswith("(restart needed)") for text, value, _ in found if value == "nvidia")
    assert dialog.gpu() is None
    dialog.list.setCurrentRow([value for _, value, _ in found].index("nvidia"))
    assert dialog.gpu() == "nvidia"
    dialog.list.setCurrentRow([value for _, value, _ in found].index("/dev/kvm"))
    assert dialog.gpu() is None and dialog.path() == "/dev/kvm"
    dialog.deleteLater()


def test_e2e_a_gpu_chosen_in_add_device_restarts_the_session_with_it_on_its_host(window, monkeypatch, wait):  # noqa: F811
    page = window.sandboxes
    there = backend.Instance("session", backend.remote_key("ct1", "web"), "web", session="web", agent="claude",
                             state="running", host="ct1", record={})
    monkeypatch.setattr(page, "current", lambda: there)
    asked, restarted = [], []
    answers = {("devices", "scan", "--json"): (0, json.dumps(CT1), ""),
               ("devices", "list", "web", "--json"): (0, json.dumps(LISTING), "")}

    def host_run(name, *args, timeout=120, input=None, **kw):
        asked.append((name, args))
        return answers.get(tuple(args), (0, "", ""))
    monkeypatch.setattr(window.sai, "host_run", host_run)
    monkeypatch.setattr(restart_question, "restart_in_tab", lambda page_, sai, host, name, words:
                        restarted.append((host, name, list(words))))

    def exec_(dialog):
        values = [value for _, value, _ in rows(dialog)]
        dialog.list.setCurrentRow(values.index("nvidia"))
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(ui.DeviceDialog, "exec", exec_)
    page.add_device()
    assert wait(lambda: restarted and not widgets.busy(page), 15)
    assert restarted == [("ct1", "web", ["resume", "web", "--restart", "--gpu", "nvidia"])]
    assert not [entry for entry in asked if entry[1][:2] == ("devices", "add")], "no devices add of a GPU"
    assert any("web" in text for _title, text, *_ in widgets.SHOWN), "the one restart question"


# -- P11: a damaged session folder the clean-up left alone ---------------------------------------------------------------

def damaged_folder(env, name="broken"):  # noqa: F811
    folder = env / "state" / "sandbox-ai" / "sessions" / name
    folder.mkdir(parents=True)
    (folder / "session.json").write_text("{not json")
    (folder / "home").mkdir()
    return folder


def test_the_clean_ups_lines_name_a_damaged_folder_as_what_goes_never_by_hand(env):  # noqa: F811
    from sandbox_ai_app import ui_sessions_data as data
    folder = damaged_folder(env)
    result = {"damaged": [str(folder), "/etc", "relative/sandbox-ai/sessions/x", str(folder) + "/../other"]}
    assert data.damaged_folders(result) == [str(folder)], "only a session's folder, as sandbox-ai names it"
    lines = data.gc_lines(result)
    assert any(str(folder) in line and "by hand" not in line for line in lines)
    assert not any("the damaged session folder" in line for line in data.gc_lines(result, damaged=False))


def test_clean_up_removes_a_damaged_folder_of_this_machine_after_its_one_question(window, env, monkeypatch, wait):  # noqa: F811
    page = window.sandboxes
    folder = damaged_folder(env)
    other = env / "state" / "sandbox-ai" / "sessions" / "fine"
    other.mkdir()
    (other / "session.json").write_text("{}")
    found = {"removed": [], "leftovers": [], "histories": [], "skipped": [], "damaged": [str(folder)], "days": None,
             "dry_run": True}
    monkeypatch.setattr(window.sai, "collect", lambda host="local", dry_run=True, days=None, caches=False:
                        {**found, "dry_run": dry_run})
    page.clean_previewed("local", "Clean up on this machine", found, None)
    assert wait(lambda: not folder.exists() and not widgets.busy(page), 15), "removed after the question"
    assert other.exists(), "nothing else of the sessions"
    asked = [text for _title, text, *_ in widgets.SHOWN if str(folder) in str(text)]
    assert asked and "by hand" not in asked[0]
    assert wait(lambda: any("Removed" in str(text) and str(folder) in str(text)
                            for _title, text, *_ in short_notices.SHOWN)), short_notices.SHOWN


def test_a_folder_that_is_not_a_damaged_session_of_this_machine_is_never_removed(env, tmp_path):  # noqa: F811
    from sandbox_ai_app import ui_sessions_data as data
    elsewhere = tmp_path / "x" / "sandbox-ai" / "sessions" / "s"
    elsewhere.mkdir(parents=True)
    fine = env / "state" / "sandbox-ai" / "sessions" / "fine"
    fine.mkdir(parents=True)
    (fine / "session.json").write_text("{}")
    removed, failed = data.remove_damaged([str(elsewhere), str(fine)])
    assert removed == [] and len(failed) == 2 and elsewhere.exists() and fine.exists()


def test_on_a_host_the_damaged_folder_is_deleted_by_sandbox_ai_there(window, env, monkeypatch, wait):  # noqa: F811
    """`sandbox-ai delete NAME --damaged --yes` on the host, after the clean-up's own question (0.2.87; before: rm -r
    in a terminal there - no command took a damaged session by name). An older sandbox-ai there: said, with the
    update."""
    page = window.sandboxes
    path = "/home/u/.local/state/sandbox-ai/sessions/broken"
    found = {"removed": [], "leftovers": [], "histories": [], "skipped": [], "damaged": [path], "days": None,
             "dry_run": True}
    monkeypatch.setattr(window.sai, "collect", lambda host="local", dry_run=True, days=None, caches=False:
                        {**found, "dry_run": dry_run})
    sent, terminals = [], []
    answer = {"now": (0, "", "agent-sandbox: the damaged start broken was deleted")}
    monkeypatch.setattr(window.sai, "host_run", lambda host, *args, **kw: sent.append((host, *args)) or answer["now"])
    monkeypatch.setattr(window, "in_terminal", lambda *a, **k: terminals.append(a) or True)
    monkeypatch.setattr(page, "refresh_remote", lambda hosts=None: None)
    widgets.SHOWN.clear()
    page.clean_previewed("ct1", "Clean up on ct1", found, None)
    assert wait(lambda: sent and not widgets.busy(page), 15)
    assert sent == [("ct1", "delete", "broken", "--damaged", "--yes")] and terminals == []
    del sent[:]
    answer["now"] = (2, "", "usage: sandbox-ai delete [-h] NAME\nsandbox-ai delete: error: unrecognized arguments: "
                            "--damaged")
    page.clean_previewed("ct1", "Clean up on ct1", found, None)
    assert wait(lambda: sent and not widgets.busy(page), 15)
    assert wait(lambda: any("Not removed" in shown[1] and "broken" in shown[1] for shown in widgets.SHOWN), 5)
    assert terminals == [], "never rm -r in a terminal"
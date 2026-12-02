"""The app's operator window of a real session, driven as a human does it - for the live check operator-live
(tests/test_live_gaps.py::test_live_the_operator_window_of_a_real_session), with a Python that has PySide6:

    python3 -I live_operator_app_driver.py CHECKOUT SESSION

The app's real window (offscreen: QT_QPA_PLATFORM), against the sandbox-ai of CHECKOUT (SANDBOX_AI_HOME) and the
environment it is given (the live check's own folders, where the session runs): the session's Operator mode opened
from Sessions; its agents read through operator_agents (the live-agents API when this sandbox-ai has it, else the
stand-in); what it may reach read in its Network pane (the real `net show`); Add agent… in this sandbox for an agent
its image does not hold - the restart with the team image offered, declined, nothing added; when the API is there and
the image holds another agent, that agent added live and listed; the kill switch of the window cutting the internet
and lifting it again (the real `net cut`). Each step is a JSON line ({"step", ...}); the last line is APP_RESULT
{"opened", "source", "agents", "reach", "offered", "added", "cut", "lifted", "problem"}.

drive() is the whole of it on a window given; the app's tests run it on their window with a stand-in session
(projects/sandbox-ai-app/tests/test_operator_window.py), so what the live check runs is tested there too.
"""
import json
import sys
import time


def drive(qt, window, name, say=lambda **fields: None, seconds=180, cut_state=None):
    """Operator mode for the session NAME on WINDOW (its Sessions page lists it running): the result (APP_RESULT's).
    CUT_STATE(): the kill switch's state of the run now ("" for none) - the live check reads it from `net show`."""
    from sandbox_ai_app import operator_agents as OA, widgets

    result = {"opened": False, "source": None, "agents": [], "reach": None, "offered": None, "added": None,
              "cut": None, "lifted": None, "problem": None}

    def wait(condition, limit):
        end = time.monotonic() + limit
        while time.monotonic() < end:
            qt.processEvents()
            if condition():
                return True
            time.sleep(0.05)
        qt.processEvents()
        return bool(condition())

    window.show()
    page = window.sandboxes

    def listed():
        found = OA.find_start(page.instances, name, "local")
        if found is None or found.state != "running":
            page.refresh_soon(again=True)
            return None
        return found
    if not wait(lambda: listed() is not None, seconds):
        result["problem"] = f"the Sessions page did not list {name} as running"
        return result
    operator = window.open_operator(listed())
    result["opened"] = operator is not None and operator.isVisible()
    if not result["opened"]:
        result["problem"] = "no operator window"
        return result
    say(step="opened", title=operator.windowTitle())
    if not wait(lambda: not operator.agents_reading, seconds):
        result["problem"] = "its agents were not read"
        return result
    result["source"] = operator.agents_source
    result["agents"] = [(a.kind, a.agent) for a in operator.agents]
    say(step="agents", source=result["source"], agents=result["agents"], note=operator.agents_note)
    network = operator.open_pane("network").widget()
    wait(lambda: network.allowed.rows_run is not None or "Cannot read" in network.allowed.summary.text(), 120)
    result["reach"] = len(network.allowed.rows)
    say(step="reach", rows=result["reach"], summary=network.allowed.summary.text())
    # An agent the image does not hold, into this sandbox: the restart with the team image is offered (declined).
    held = OA.image_agents(window.sai, operator.instance) or []
    missing = next((agent for agent in OA.AGENTS if agent not in held and agent != operator.instance.agent
                    and agent not in ("opencode", "opencode2")), None)
    before = list(widgets.SHOWN)
    widgets.AUTO_ANSWER = False
    try:
        operator.agent_chosen(missing, "here")  # (its image read in the background, then the question)
        wait(lambda: len(widgets.SHOWN) > len(before), 60)
    finally:
        widgets.AUTO_ANSWER = True
    asked = [entry for entry in widgets.SHOWN if entry not in before]
    result["offered"] = {"agent": missing, "held": held,
                         "asked": [str(entry[1])[:300] for entry in asked]}
    say(step="offered", **result["offered"])
    # Live, when sandbox-ai has the API and the image holds another agent: added and listed.
    other = next((agent for agent in held if agent != operator.instance.agent
                  and agent not in [a.agent for a in operator.agents]), None)
    if result["source"] == "api" and other:
        operator.agent_chosen(other, "here")
        operator.read_agents()
        added = wait(lambda: not operator.agents_reading and other in [a.agent for a in operator.agents
                                                                       if a.kind == "companion"], 300)
        result["added"] = other if added else False
        say(step="added", agent=other, ok=added)
    # The window's kill switch: the internet cut, then lifted.
    if cut_state is not None:
        operator.cut("remote")
        result["cut"] = wait(lambda: "remote" in (cut_state() or ""), 120)
        operator.cut("off")
        result["lifted"] = wait(lambda: (cut_state() or "") == "", 120)
        say(step="kill switch", cut=result["cut"], lifted=result["lifted"])
    operator.close()
    qt.processEvents()
    return result


def main(argv):
    checkout, name = argv[:2]
    sys.path[0:0] = [f"{checkout}/projects/sandbox-ai-app"]
    from PySide6.QtWidgets import QApplication
    qt = QApplication(["sandbox-ai-app"])
    from sandbox_ai_app import backend, terminal, widgets
    widgets.collect_on_gui_thread()  # as the app does (main.py)
    widgets.nonblocking_dialogs()
    terminal.available = lambda web=None: (False, "not in the live check")  # (no terminal pane is opened)
    widgets.AUTO_ANSWER = True
    widgets.SHOWN = []
    from sandbox_ai_app.ui import MainWindow

    def say(**fields):
        print(json.dumps(fields, default=str), flush=True)
    sai = backend.SandboxAI()

    def cut_state():
        status, out, _err = sai.call("net", "show", name, "--json", timeout=60)
        try:
            return str(json.loads(out).get("cut") or "") if status == 0 else None
        except ValueError:
            return None
    window = MainWindow(sai, check_updates=False, approvals_interval=0)
    if window.tray is not None:
        window.tray.hide()
    try:
        result = drive(qt, window, name, say, cut_state=cut_state)
    except Exception as exc:  # noqa: BLE001 - said in the result
        result = {"opened": False, "problem": f"{type(exc).__name__}: {exc}"}
    print("APP_RESULT " + json.dumps(result), flush=True)
    window.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

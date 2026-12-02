"""This computer is said in whole texts of its own (en-final 2026-11-26): a text that names another host has {host}
filled with that host's name, never with "this computer", "this machine" or "another host" - Polish and Finnish
inflect the host ("na tym komputerze", "tällä koneella", "isännällä ct1") and cannot slot such a phrase into one
sentence for both. The few texts left so read naturally with the phrase as a subject or in brackets (LEFT)."""
import ast
from pathlib import Path

from sandbox_ai_app import device_picker, i18n, mcp_copy_view, prerequisites

PACKAGE = Path(__file__).resolve().parents[1] / "sandbox_ai_app"
FILLERS = {"this computer", "this machine", "another host"}
# Read naturally with the phrase slotted in, in all four languages: a subject, or the host in brackets by nature.
LEFT = {
    "Check says what is copied, what changes, and what {host} cannot take as it is.",  # (a subject)
    "{target} in the container (on {host}: {path})",  # (in brackets by nature)
    "{path} (on {host})",
    "{host} (yours there)",  # (a preset's place, as a name)
    "{host} (from {folder})",
    "Operator: {what}",  # (the window's title: name · host · agent, a row of words)
}


def filler_of(node, variables):
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call):
            name = sub.func.attr if isinstance(sub.func, ast.Attribute) else getattr(sub.func, "id", None)
            if name == "tr" and sub.args and isinstance(sub.args[0], ast.Constant) and sub.args[0].value in FILLERS:
                return sub.args[0].value
            if name == "label" and isinstance(sub.func, ast.Name) and variables.get("<module>") == "mcp_copy_view":
                return "this machine"  # (mcp_copy_view.label: a chooser's name of a host)
        if isinstance(sub, ast.Name) and sub.id in variables:
            return variables[sub.id]
    return None


def slotted():
    """(file, line, key) of every tr() whose placeholder may get one of the FILLERS."""
    found = []
    for path in sorted(PACKAGE.glob("*.py")):
        if path.name == "i18n.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for func in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
            variables = {"<module>": path.stem}
            nodes = list(ast.walk(func))
            for node in sorted((n for n in nodes if isinstance(n, ast.Assign)), key=lambda n: n.lineno):
                filler = filler_of(node.value, variables)
                for target in node.targets:
                    if filler and isinstance(target, ast.Name):
                        variables[target.id] = filler
            for node in nodes:
                if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "tr" and node.args and \
                        isinstance(node.args[0], ast.Constant):
                    if any(filler_of(kw.value, variables) for kw in node.keywords):
                        found.append((path.name, node.lineno, node.args[0].value))
    return found


def test_no_text_gets_this_computer_slotted_into_its_host():
    wrong = sorted({(name, line, key[:90]) for name, line, key in slotted() if key not in LEFT})
    assert not wrong, f"give this computer a whole text of its own (tr(... on this computer) if local else ...): {wrong}"
    assert "another host" not in i18n.TEXTS, "a filler nobody slots in any more"


def test_this_computer_and_a_host_each_have_their_own_sentence_in_every_language():
    pairs = [
        (device_picker.note("local", []), "No devices detected on this computer: type a path or "
                                          "usb:VENDOR:PRODUCT[:SERIAL]."),
        (device_picker.note("ct1", []), "No devices detected on ct1: type a path or usb:VENDOR:PRODUCT[:SERIAL]."),
        (mcp_copy_view.copy_question("local", "fetch", "ct1", None, {}), "Copy the MCP server fetch from this machine "
                                                                       "to ct1?"),
        (mcp_copy_view.copy_question("ct1", "fetch", "local", None, {}), "Copy the MCP server fetch from ct1 to this "
                                                                       "machine?"),
        (prerequisites.mcp_row("fetch", "local", {}, "fetch")[1], "the MCP server fetch is not added on this computer "
                                                                  "→ added from its catalog"),
        (prerequisites.mcp_row("fetch", "ct1", {}, "fetch")[1], "the MCP server fetch is not added on ct1 → added "
                                                                "from its catalog"),
    ]
    for text, start in pairs:
        assert text.startswith(start), (text, start)
    try:
        i18n.set_language("fi")
        assert device_picker.note("local", []).startswith("Tällä koneella ei löytynyt laitteita")
        assert device_picker.note("ct1", []).startswith("Isännällä ct1 ei löytynyt laitteita")
        assert "tältä koneelta isännälle ct1" in mcp_copy_view.copy_question("local", "fetch", "ct1", None, {})
        i18n.set_language("pl")
        assert device_picker.note("local", []).startswith("Nie wykryto urządzeń na tym komputerze")
        assert "z ct1 na ten komputer" in mcp_copy_view.copy_question("ct1", "fetch", "local", None, {})
    finally:
        i18n.set_language("en")

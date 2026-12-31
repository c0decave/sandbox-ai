"""Weekly bug-class review 2026-12-27, R1-C (MCP catalog and runtime), B14: the questions before the tools that run the
agent's code (G-03: playwright's browser_run_code_unsafe, chrome-devtools' evaluate_script, exec's shell, sqlmap's
sql_dump) live in sandbox/mcp_catalog_tools.json's "asks", which scripts/catalog_tools.py makes from the catalogs'
tools.json "ask_tools". The published catalog (GitHub main 4713886) has no "ask_tools" at all: the next regeneration
of the snapshot would have dropped every question silently, and the tools would run unasked again. A regeneration
that would drop a question now refuses unless --drop-asks says so."""
import importlib.util
import json
from pathlib import Path

from test_mcp import isolated  # noqa: F401  (fixture)

ROOT = Path(__file__).resolve().parents[1]


def script():
    spec = importlib.util.spec_from_file_location("catalog_tools_r1c", ROOT / "scripts" / "catalog_tools.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def checkout(folder, asks=None):
    (folder / "servers" / "exec").mkdir(parents=True)
    (folder / "catalog.json").write_text(json.dumps({"entries": [{"id": "mcp:exec", "name": "exec"}]}))
    record = {"tools": ["list_jobs", "run_command"], **({"ask_tools": asks} if asks else {})}
    (folder / "servers" / "exec" / "tools.json").write_text(json.dumps(record))
    return folder


def test_a_regeneration_that_drops_a_question_refuses(tmp_path, monkeypatch, capsys):
    ct = script()
    target = tmp_path / "snapshot.json"
    old = {"version": 1, "sources": {}, "servers": {"mcp:exec": ["list_jobs", "run_command"]},
           "asks": {"mcp:exec": {"run_command": "runs a shell command in /work (code execution)"}}}
    target.write_text(json.dumps(old))
    monkeypatch.setattr(ct, "TARGET", target)
    bare = checkout(tmp_path / "bare")
    assert ct.main(["--mcp", str(bare), "--hub", str(tmp_path / "none")]) == 1
    said = capsys.readouterr()
    assert "mcp:exec run_command" in said.out + said.err and "--drop-asks" in said.out + said.err
    assert json.loads(target.read_text()) == old  # (nothing written)
    # The catalog that keeps the question: written.
    kept = checkout(tmp_path / "kept", {"run_command": "runs a shell command in /work (code execution)"})
    assert ct.main(["--mcp", str(kept), "--hub", str(tmp_path / "none")]) == 0
    assert json.loads(target.read_text())["asks"] == old["asks"]
    # Dropped on purpose: --drop-asks.
    assert ct.main(["--mcp", str(bare), "--hub", str(tmp_path / "none"), "--drop-asks"]) == 0
    assert json.loads(target.read_text())["asks"] == {}


def test_playwrights_evaluate_is_asked_as_chrome_devtools_evaluate_script_is():
    """chrome-devtools' evaluate_script (JavaScript the agent wrote, run in the page) was asked before each call since
    G-03, playwright's browser_evaluate - the same thing - ran unasked. Both are asked now (the catalog's ask_tools,
    the snapshot's asks); a run with --ask allow, --pentest-all or --ask off answers or leaves them out as before."""
    import test_mcp as tm
    m = tm.m
    asks = m.launcher().load_mcp_budget_module().catalog_asks()
    assert "browser_evaluate" in asks["mcp:playwright"] and "evaluate_script" in asks["mcp:chrome-devtools"]
    assert "browser_evaluate" in m.launcher().load_mcp_budget_module().catalog_tools()["mcp:playwright"]


def test_a_run_that_asks_is_asked_before_playwrights_evaluate(isolated):
    import test_mcp as tm
    s, rt = tm.s, tm.m.launcher().RUNTIME
    config = s.mcp_gateway(s.parse_args(["claude"]), "playwright", "/x/approvals",
                           definition={"image": f"x@{tm.DIGEST}", "source": "mcp:playwright"})
    assert rt.Ruleset(config["rules"]).mcp("playwright", "browser_evaluate", {})["decision"] == "ask"
    assert rt.Ruleset(config["rules"]).mcp("playwright", "browser_navigate", {})["decision"] == "allow"


def test_a_metadata_address_released_in_a_definition_is_said_with_its_warning(isolated, capsys, monkeypatch):
    """B19/B11 (R1-C): `mcp set x --allow-tcp 169.254.169.254:80` said "x reaches only the targets you release for it:
    169.254.169.254:80" - but the egress table refused it: the line promised what never happens. Since 0.2.89 the
    address you name is opened, since 0.2.90 a network you name that holds one too (the user's decision 2026-12-28;
    this test said the network "stays refused" before): each is said with the warning of what it hands the server."""
    monkeypatch.setenv("SANDBOX_AI_NOTES", "1")  # (a risk you chose: a note, said in debug mode - quiet on success)
    from test_mcp_robust import DIGEST, define, m
    define({"x": {"image": f"ghcr.io/c0decave/sandbox-ai-mcp-time@{DIGEST}", "network": "targets"}})
    assert m.cli(["set", "x", "--allow-tcp", "169.254.169.254:80,192.168.1.20:8080"]) == 0
    said = capsys.readouterr()
    text = said.out + said.err
    assert "169.254.169.254:80 is a cloud's metadata service" in text and "192.168.1.20:8080 is" not in text, text
    assert m.cli(["set", "x", "--allow-private", "169.254.0.0/16"]) == 0
    said = capsys.readouterr()
    assert "WARNING: 169.254.0.0/16 holds a cloud's metadata service" in said.out + said.err
    assert "stays refused" not in said.out + said.err

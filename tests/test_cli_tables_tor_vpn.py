"""sandbox-ai tor status and vpn list/show as a human reads them (cli-tables review 2026-12-30, slice D): tor status
the start and its tor's state as the heading (in its colour), its figures as aligned fields, the circuits a table,
tor's warnings yellow; vpn list a table, vpn show the profile as the heading with words for its facts (yes/no, not
True/False) - before: one sentence of every figure, "NAME  TYPE ..." lines, "key: True" lines."""
import importlib.util
from pathlib import Path

import pytest

from cli_render_helpers import coloured, plain, terminal, widest
from test_vpn_tor import home, v  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]


def tor_live():
    spec = importlib.util.spec_from_file_location("sandbox_tor_live_cli_tables", ROOT / "sandbox" / "tor_live.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


RESULT = {"ok": True, "start": "web", "state": "ready", "version": "0.4.8.12", "circuits_built": 2, "streams": 3,
          "bootstrap": {"percent": 100, "tag": "done", "summary": "Done", "warning": None},
          "traffic": {"read": 123456, "written": 7890}, "warnings": ["Your guard Guardian is failing an extremely "
                                                                     "large amount of circuits."],
          "circuits": [{"id": "11", "purpose": "GENERAL", "status": "BUILT", "streams": 2, "hops": [
              {"nickname": "Guardian", "fingerprint": "A" * 40, "country": "de", "address": "203.0.113.10",
               "flags": ["Guard"]},
              {"nickname": "Exiter", "fingerprint": "B" * 40, "country": None, "address": "203.0.113.30",
               "flags": ["Exit"]}]}]}


@pytest.mark.parametrize("colour", [False, True])
def test_tor_status_is_a_heading_fields_and_a_table_of_circuits(monkeypatch, colour):
    terminal(monkeypatch, colour, columns=80)
    lines = tor_live().status_lines(RESULT)
    shown = [plain(line) for line in lines]
    assert shown[:5] == ["web  Tor ready", "  bootstrapped  100% (Done)", "  circuits      2 built", "  streams       3",
                         "  version       tor 0.4.8.12"]
    assert shown[5] == "  traffic       read 120.6 KiB, written 7.7 KiB (since tor started)"
    head = shown.index("circuits")
    assert shown[head + 1].split() == ["ID", "PURPOSE", "STATUS", "STREAMS", "HOPS"]
    assert shown[head + 2].split()[:4] == ["11", "GENERAL", "BUILT", "2"]
    assert "1. Guardian (DE) 203.0.113.10 guard -> 2. Exiter (?) 203.0.113.30 exit" in " ".join(
        " ".join(shown[head + 2:head + 5]).split())
    assert shown[shown.index("tor's warnings  newest last") + 1].startswith("  Your guard Guardian is failing")
    assert widest(shown) <= 80
    if colour:
        assert coloured(lines[0], "32", "Tor ready") and coloured("\n".join(lines), "33", "  Your guard")
    else:
        assert "\x1b" not in "".join(lines)


def test_tor_status_of_a_tor_that_does_not_answer(monkeypatch):
    terminal(monkeypatch, True)
    down = {**RESULT, "state": "down", "problem": {"code": "no-control", "error": "tor has no control socket here"},
            "warnings": [], "circuits": []}
    lines = tor_live().status_lines(down)
    assert [plain(line) for line in lines] == ["web  Tor does not answer", "  tor has no control socket here"]
    assert coloured(lines[0], "31", "Tor does not answer") and coloured(lines[1], "31", "  tor has no control")


@pytest.mark.parametrize("colour", [False, True])
def test_vpn_list_is_a_table_and_show_words_its_facts(home, capsys, monkeypatch, colour):  # noqa: F811
    terminal(monkeypatch, colour)
    assert v.main(["add", "anon", "--tor"]) == 0
    assert v.main(["add", "onion", "--tor", "--socks"]) == 0
    capsys.readouterr()
    assert v.main(["list"]) == 0
    lines = [plain(line) for line in capsys.readouterr().out.splitlines()]
    assert lines[0].split() == ["PROFILE", "TYPE", "PROVIDER", "ENDPOINTS"]
    assert lines[1].split() == ["anon", "tor", "tor", "the", "Tor", "network"]
    assert lines[1].index("tor") == lines[0].index("TYPE")
    assert v.main(["show", "anon"]) == 0
    text = capsys.readouterr().out
    shown = [plain(line) for line in text.splitlines()]
    assert shown[0] == "anon  tor, tor"
    fields = {line.split("  ")[1].strip(): line for line in shown[1:] if line.startswith("  ") and line[2] != " "}
    assert {"dns", "ipv6", "endpoints", "tunnel"} <= set(fields), fields
    assert fields["ipv6"].split()[-1] == "no" and "True" not in text and "False" not in text
    starts = {len(line) - len(line[2:].split("  ", 1)[1].lstrip()) for line in fields.values()}
    assert len(starts) == 1, fields  # the values in one column
    if colour:
        assert coloured(text, "36", "anon")
    else:
        assert "\x1b" not in text

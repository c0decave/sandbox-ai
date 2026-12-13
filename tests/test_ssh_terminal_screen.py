"""What the human's terminal gets of an SSH recording (sandbox/ssh_proxy.py: terminal_safe, TerminalScreen): the target's output is
the agent's to shape (a shell on the target prints what it likes), so a sequence that does something beyond drawing is judged as a
terminal would parse it - in one stream, so that one cut between two recorded chunks is judged whole, and with the C1 controls
too. (Review 0.2.78 B: the replay and the watch judged each chunk alone and knew only the 7-bit forms.)"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("ssh_proxy_screen_under_test", ROOT / "sandbox" / "ssh_proxy.py")
P = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(P)

CLIPBOARD = "\x1b]52;c;ZXZpbA==\x07"


def played(*chunks):
    screen = P.TerminalScreen()
    return "".join(screen(chunk) for chunk in chunks)


def test_a_sequence_cut_between_two_chunks_is_judged_whole():
    # the finding: ESC at the end of one chunk, "]52;..." at the start of the next, each harmless alone
    assert "\x1b]52" not in played("before\x1b", "]52;c;ZXZpbA==\x07after") and "before" in played("before\x1b", "]52;c;ZXZpbA==\x07after")
    assert "ZXZpbA" not in played("a\x1b]5", "2;c;ZXZp", "bA==", "\x07b")
    assert "\x1b]0;" not in played("\x1b]0;ti", "tle\x07")
    assert played("plain ", "text\r\n") == "plain text\r\n"
    assert played("\x1b[3", "1mred") == "\x1b[31mred"           # (drawing passes, cut or not)


def test_the_c1_forms_do_nothing_either():
    for text in ("\u009d52;c;ZXZpbA==\u0007", "\u009dlclipboard\u009c", "\u0090qpayload\u009c", "\u009f1;x\u009c", "\u009b6n", "\u009bc"):
        out = played("a", text, "b")
        assert all(not 0x80 <= ord(c) <= 0x9f for c in out), repr(out)   # (what is left is text: no introducer, no string)


def test_what_the_terminal_would_answer_is_never_passed_on():
    # a report is typed back into the session by `watch --type`: the target must not be able to ask for one
    for query in ("\x1b[6n", "\x1b[c", "\x1b[>q", "\x1b[21t", "\x1b[?u", "\x05", "\x1bZ"):
        assert played("x", query, "y") == "xy", repr(query)


def test_drawing_passes_and_the_one_shot_form_still_works():
    assert played("\x1b[2J\x1b[H\x1b[1;32mok\x1b[0m\r\n") == "\x1b[2J\x1b[H\x1b[1;32mok\x1b[0m\r\n"
    assert P.terminal_safe("a\x1b]0;owned\x07b\x1b]52;c;ZXZpbA==\x07c") == "abc"
    assert P.terminal_safe("tail\x1b") == "tail"                  # (a lone ESC at the very end is not passed on)


def test_the_transcript_and_the_replay_judge_one_stream(tmp_path):
    events = [[0.1, "o", "x\x1b"], [0.2, "o", "]52;c;ZXZpbA==\x07y"]]
    lines = P.transcript(events)
    assert "ZXZpbA" not in "".join(lines) and "\x1b]" not in "".join(lines)

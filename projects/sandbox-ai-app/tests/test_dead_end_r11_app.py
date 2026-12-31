"""Dead-end round R11 (0.2.90 gate, starting agents): what the app says of a fix of a start that failed keeps the
command's own error and its fix block - not the last 600 characters of its error and its output run together, which
lost both behind a long build log (the "copy these lines" block cut off, or the error itself)."""
from sandbox_ai_app import fix_step, said_fix


class Sai:
    def __init__(self, answer):
        self.answer = answer

    def host_run(self, host, *args, timeout=120):
        return self.answer


ITEM = {"id": "image:claude", "missing": "the image of claude is not built", "commands": [["sandbox-ai", "build",
                                                                                           "claude"]]}


def test_a_failed_fix_keeps_its_error_and_block_behind_a_long_output():
    error = ("sandbox-ai build: the build of claude failed: no space left on the disk of Podman's store\n"
             "What fixes it (copy these lines), then run it again:\n  sandbox-ai gc\n")
    failed = fix_step.run_fixes(Sai((1, "STEP 1/40\n" + "x" * 5000 + "\nSTEP 40/40\n", error)), [("local", ITEM)])
    (_host, _item, said), = failed
    assert "no space left" in said and said_fix.MARK in said and "sandbox-ai gc" in said, said
    assert "x" * 50 not in said


def test_a_failed_fix_without_an_error_says_the_end_of_its_output():
    failed = fix_step.run_fixes(Sai((2, "a" * 2000 + "the last words", "")), [("local", ITEM)])
    assert failed[0][2].endswith("the last words") and len(failed[0][2]) <= 600
    failed = fix_step.run_fixes(Sai((3, "", "")), [("local", ITEM)])
    assert failed[0][2] == "exit status 3"

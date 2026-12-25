"""sandbox-ai's own init (pid1.py) holds no capability once its program runs (review round 2, R2 #2): the browser's
container carries SETUID, SETGID, SETPCAP and KILL for its runtime (to run the browser as its own user); PID 1 - its
parent, which only passes signals on to it and reaps - kept them for the whole run (the live check reads PID 1's
CapEff: 0). drop_capabilities empties the bounding set while it may (CAP_SETPCAP) and clears the own sets (capset);
the browser's runtime uses it too, once its browser runs as the pod's root. In a container without capabilities
(Cairn's, ARTEX's: --cap-drop=ALL) it does nothing at all."""
import ctypes
import importlib.util
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PID1 = ROOT / "sandbox" / "pid1.py"
spec = importlib.util.spec_from_file_location("pid1_capabilities_tests", PID1)
pid1 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pid1)

OWN_USER = (1 << 5) | (1 << 6) | (1 << 7) | (1 << 8)  # kill, setgid, setuid, setpcap


def status(tmp_path, prm=0, eff=0, bnd=0, inh=0, amb=0):
    path = tmp_path / "status"
    path.write_text(f"Name:\tpython3\nCapInh:\t{inh:016x}\nCapPrm:\t{prm:016x}\nCapEff:\t{eff:016x}\n"
                    f"CapBnd:\t{bnd:016x}\nCapAmb:\t{amb:016x}\nNoNewPrivs:\t1\n")
    return path


class Libc:
    """prctl and capset as the kernel gets them: recorded, each a success."""

    def __init__(self):
        self.dropped, self.cleared = [], []

    def prctl(self, option, value, *rest):
        assert option == pid1.PR_CAPBSET_DROP and rest == (0, 0, 0)
        self.dropped.append(value)
        return 0

    def capset(self, header, data):
        header = header._obj
        self.cleared.append((header.version, header.pid, [(d.effective, d.permitted, d.inheritable) for d in data]))
        return 0


def test_the_containers_capabilities_leave_the_bounding_set_and_the_own_sets(tmp_path):
    libc = Libc()
    pid1.drop_capabilities(status(tmp_path, OWN_USER, OWN_USER, OWN_USER), libc)
    assert libc.dropped == [5, 6, 7, 8]  # (each one the bounding set holds, while CAP_SETPCAP lets it)
    assert libc.cleared == [(pid1.CAPABILITY_VERSION_3, 0, [(0, 0, 0), (0, 0, 0)])]


def test_without_setpcap_the_bounding_set_stays_and_the_own_sets_are_cleared_all_the_same(tmp_path):
    libc = Libc()
    pid1.drop_capabilities(status(tmp_path, 1 << 6, 1 << 6, OWN_USER), libc)
    assert libc.dropped == [] and len(libc.cleared) == 1


def test_a_process_without_capabilities_of_its_own_loads_and_calls_nothing(tmp_path):
    """Cairn's and ARTEX's PID 1 (--cap-drop=ALL), a user's process on a CI runner (a full bounding set, nothing of its
    own): nothing to drop, no libc called."""
    class Untouchable:
        def __getattr__(self, name):
            raise AssertionError(f"libc.{name} called")
    assert pid1.drop_capabilities(status(tmp_path), Untouchable())["CapPrm"] == 0
    assert pid1.drop_capabilities(status(tmp_path, bnd=(1 << 41) - 1), Untouchable())["CapBnd"] == (1 << 41) - 1


def test_a_refusal_of_the_kernel_is_an_oserror(tmp_path):
    class Refusing(Libc):
        def capset(self, header, data):
            ctypes.set_errno(1)
            return -1
    try:
        pid1.drop_capabilities(status(tmp_path, OWN_USER, OWN_USER, 0), Refusing())
    except OSError as exc:
        assert "could not be cleared" in str(exc)
    else:
        raise AssertionError("no OSError")


def test_the_kernel_takes_its_capset(tmp_path):
    """The real libc and kernel (in a process of its own: never this test's): the header and sets as capset(2) wants
    them - a wrong version or layout is EINVAL or EFAULT. Clearing what a process holds is always allowed."""
    held = status(tmp_path, prm=1)  # (says it holds one: the drop is not skipped)
    program = (f"import importlib.util, sys\nspec = importlib.util.spec_from_file_location('p', {str(PID1)!r})\n"
               "p = importlib.util.module_from_spec(spec)\nspec.loader.exec_module(p)\n"
               f"p.drop_capabilities({str(held)!r})\n"
               "sets = p.capability_sets()\n"
               "print(sets['CapPrm'], sets['CapEff'], sets['CapInh'], sets['CapAmb'])\n")
    done = subprocess.run([sys.executable, "-I", "-c", program], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert done.stdout.split() == ["0", "0", "0", "0"]


def test_pid1_runs_its_program_as_before_and_says_nothing_of_capabilities():
    done = subprocess.run([sys.executable, "-I", str(PID1), sys.executable, "-c", "print('ran')"],
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0 and done.stdout == "ran\n" and "capabilities" not in done.stderr


def test_pid1_drops_its_own_after_its_program_is_started(monkeypatch):
    """The order: fork first (the program keeps what the container gave it), then PID 1's own are dropped."""
    events = []
    monkeypatch.setattr(pid1.os, "fork", lambda: events.append("fork") or 4242)
    monkeypatch.setattr(pid1, "drop_capabilities", lambda: events.append("drop"))
    monkeypatch.setattr(pid1.signal, "signal", lambda *args: None)
    monkeypatch.setattr(pid1.os, "wait", lambda: (4242, 0))
    assert pid1.main(["program"]) == 0 and events == ["fork", "drop"]

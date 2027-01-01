"""The CPU limit as a CPU count for the agent's tools (cpu_count.py; user 2026-12-31): ceil(--cpus), at least 1, in
the start's environment (OMP_NUM_THREADS ... MAKEFLAGS -jN, JAVA_TOOL_OPTIONS appended, SANDBOX_AI_CPUS) where you
set none yourself, and a file every new shell reads that follows `limits --cpus N` - changing only what sandbox-ai
set. The shell file is run here by dash and bash as the sandbox's shells read it."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_cpu_count_test", ROOT / "sandbox/cpu_count.py")
cc = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cc)

SHELLS = [shell for shell in ("dash", "bash") if shutil.which(shell)]


def test_the_count_is_the_limit_rounded_up_and_at_least_one():
    assert cc.count("1.5") == 2 and cc.count("2") == 2 and cc.count(4) == 4 and cc.count("0.01") == 1
    assert cc.count("0.5") == 1 and cc.count("3.25") == 4
    assert cc.count("none") is None and cc.count(None) is None and cc.count("0") is None
    assert cc.count("x") is None and cc.count("-1") is None and cc.count("1e3") is None
    assert cc.limit_text("1.50") == "1.5" and cc.limit_text("2.0") == "2" and cc.limit_text("none") is None


def test_the_environment_of_a_start_says_the_count_and_yours_wins():
    env = cc.environment("1.5")
    assert {env[name] for name in cc.VARIABLES} == {"2"} and env["OMP_NUM_THREADS"] == "2"
    assert env["MAKEFLAGS"] == "-j2" and env["JAVA_TOOL_OPTIONS"] == "-XX:ActiveProcessorCount=2"
    assert env["SANDBOX_AI_CPUS"] == "1.5" and env["GOMAXPROCS"] == "2" and env["CARGO_BUILD_JOBS"] == "2"
    assert cc.environment("none") == {} and cc.environment(None) == {}
    # yours: --env MAKEFLAGS stays (no -j of ours), OMP_NUM_THREADS too; JAVA_TOOL_OPTIONS gets ours appended
    mine = cc.environment("4", {"MAKEFLAGS": "-k", "OMP_NUM_THREADS": "1", "JAVA_TOOL_OPTIONS": "-Xmx1g"})
    assert "MAKEFLAGS" not in mine and "OMP_NUM_THREADS" not in mine and mine["MKL_NUM_THREADS"] == "4"
    assert mine["JAVA_TOOL_OPTIONS"] == "-Xmx1g -XX:ActiveProcessorCount=4"
    # a JAVA_TOOL_OPTIONS that names its own count is never changed
    assert "JAVA_TOOL_OPTIONS" not in cc.environment("4", {"JAVA_TOOL_OPTIONS": "-XX:ActiveProcessorCount=8"})
    assert cc.own_names({"MAKEFLAGS": "-k", "HOME": "/root", "JAVA_TOOL_OPTIONS": "x"}) == ["MAKEFLAGS"]


def shell_env(shell, text, env, tmp_path):
    """The environment a new SHELL has after it sourced TEXT (the shell file), started with ENV."""
    script = tmp_path / "cpus.sh"
    script.write_text(text)
    out = subprocess.run([shell, "-c", f". {script}; env"], env={"PATH": os.environ["PATH"], **env},
                         capture_output=True, text=True, timeout=10, check=True).stdout
    return dict(line.split("=", 1) for line in out.splitlines() if "=" in line)


@pytest.mark.parametrize("shell", SHELLS)
def test_new_shells_follow_a_live_change_and_keep_what_is_not_sandbox_ais(shell, tmp_path):
    start = cc.environment("2", {"JAVA_TOOL_OPTIONS": "-Xmx1g"})
    # the limit as the start set it: nothing changes
    same = shell_env(shell, cc.shell_text("2"), start, tmp_path)
    assert {name: same.get(name) for name in start} == start
    # limits --cpus 3.5: every variable sandbox-ai set gets 4; one a process changed stays
    changed = shell_env(shell, cc.shell_text("3.5"), {**start, "GOMAXPROCS": "16"}, tmp_path)
    assert changed["OMP_NUM_THREADS"] == "4" and changed["MAKEFLAGS"] == "-j4" and changed["GOMAXPROCS"] == "16"
    assert changed["JAVA_TOOL_OPTIONS"] == "-Xmx1g -XX:ActiveProcessorCount=4" and changed["SANDBOX_AI_CPUS"] == "3.5"
    assert not any(name.startswith("_sai_") for name in changed)
    # limits --cpus none: sandbox-ai's go, yours stay
    gone = shell_env(shell, cc.shell_text("none"), {**changed, "MKL_NUM_THREADS": "7"}, tmp_path)
    assert "OMP_NUM_THREADS" not in gone and "MAKEFLAGS" not in gone and gone["MKL_NUM_THREADS"] == "7"
    assert gone["JAVA_TOOL_OPTIONS"] == "-Xmx1g" and gone["SANDBOX_AI_CPUS"] == "none"
    # a start without a limit, then limits --cpus 0.5: the unset ones get 1, a value of yours stays
    later = shell_env(shell, cc.shell_text("0.5"), {"OMP_NUM_THREADS": "3"}, tmp_path)
    assert later["OMP_NUM_THREADS"] == "3" and later["GOMAXPROCS"] == "1" and later["MAKEFLAGS"] == "-j1"
    assert later["JAVA_TOOL_OPTIONS"] == "-XX:ActiveProcessorCount=1"
    # names you set at the start are never in the file
    text = cc.shell_text("4", own=["MAKEFLAGS"])
    assert "MAKEFLAGS" not in text and "OMP_NUM_THREADS" in text


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize("odd", ["", "x", "08", ".5", "1.2.3", "$(touch pwned)", "0"])
def test_an_odd_sandbox_ai_cpus_never_breaks_a_shell(shell, odd, tmp_path):
    found = shell_env(shell, cc.shell_text("2"), {"SANDBOX_AI_CPUS": odd, "GOMAXPROCS": "9"}, tmp_path)
    assert found["SANDBOX_AI_CPUS"] == "2" and found["GOMAXPROCS"] == "9" and found["OMP_NUM_THREADS"] == "2"
    assert not (tmp_path / "pwned").exists()


@pytest.mark.parametrize("shell", SHELLS)
def test_a_shell_with_errexit_and_nounset_reads_it(shell, tmp_path):
    script = tmp_path / "cpus.sh"
    script.write_text(cc.shell_text("2"))
    done = subprocess.run([shell, "-eu", "-c", f". {script}; echo ok $OMP_NUM_THREADS"],
                          env={"PATH": os.environ["PATH"]}, capture_output=True, text=True, timeout=10)
    assert done.returncode == 0 and done.stdout.strip() == "ok 2", done.stderr


def test_nproc_follows_omp_num_threads():
    if not shutil.which("nproc"):
        pytest.skip("no nproc")
    said = subprocess.run(["nproc"], env={"PATH": os.environ["PATH"], "OMP_NUM_THREADS": "2"}, capture_output=True,
                          text=True, timeout=10).stdout.strip()
    assert said == "2"


def test_the_files_of_a_start_and_of_a_live_change(tmp_path):
    cc.write_start(tmp_path, "1.5", {"MAKEFLAGS": "-k"})
    assert json.loads((tmp_path / cc.OWN_FILE).read_text()) == {"own": ["MAKEFLAGS"]}
    text = (tmp_path / cc.SHELL_FILE).read_text()
    assert "'1.5'" in text and "MAKEFLAGS" not in text and oct((tmp_path / cc.SHELL_FILE).stat().st_mode)[-3:] == "644"
    assert cc.write_live(tmp_path, "4") and "'4'" in (tmp_path / cc.SHELL_FILE).read_text()
    assert "MAKEFLAGS" not in (tmp_path / cc.SHELL_FILE).read_text()  # (yours at the start: left alone)
    empty = tmp_path / "none"
    empty.mkdir()
    cc.write_start(empty, "none", {})
    assert not (empty / cc.SHELL_FILE).exists() and (empty / cc.OWN_FILE).exists()
    (empty / cc.OWN_FILE).write_text("{damaged")
    assert cc.write_live(empty, "2") and "MAKEFLAGS" in (empty / cc.SHELL_FILE).read_text()
    assert cc.write_live(tmp_path / "missing", "2") is False

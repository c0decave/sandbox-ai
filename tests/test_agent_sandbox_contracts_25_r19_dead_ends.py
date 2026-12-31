"""Happy/sad/edge contracts of the launcher functions dead-end round R19 (0.2.90) added: gpu_ways."""
import pytest

from test_agent_sandbox_contracts import (  # noqa: F401
    isolated_host, one_claude_account, s, scenario,
)


def started(*options):
    a = s.parse_args(["claude", *options])
    a.typed_tokens = ["claude", *options]
    return a


def test_gpu_ways(scenario):
    if scenario == "happy":  # no driver: the start without --gpu, offered (a choice)
        found = s.gpu_ways(started("--gpu", "dri"), ValueError("--gpu dri: no /dev/dri; is a graphics driver loaded?"))
        assert isinstance(found, s.FIXES.Missing) and "no /dev/dri" in str(found)
        (item,) = found.fixes
        assert item["id"] == "option:without---gpu" and item["verdict"] == "offered" and item["choice"] == "gpu"
        assert item["missing"] == "--gpu dri: no /dev/dri"
    elif scenario == "sad":  # --gpu of the project file (not typed): the way is yours to take there - manual
        found = s.gpu_ways(s.parse_args(["claude", "--gpu", "dri"]), ValueError("--gpu dri: no /dev/dri"))
        assert found.fixes[0]["verdict"] == "manual"
    else:  # the refusal's own fixes (the CDI specification) stay, one answer of the same question
        error = s.FIXES.Missing("--gpu nvidia: no CDI specification", s.nvidia_cdi_fixes(which=lambda tool: tool))
        found = s.gpu_ways(started("--gpu", "nvidia"), error)
        assert [item["id"] for item in found.fixes] == ["tool:nvidia-cdi", "option:without---gpu"]
        assert {item["choice"] for item in found.fixes} == {"gpu"}


def test_check_platform_gpu_nvidia_on_macos(scenario, monkeypatch):
    monkeypatch.setattr(s.sys, "platform", "darwin")
    if scenario == "happy":  # a Mac has no NVIDIA GPU: the start without --gpu
        with pytest.raises(s.FIXES.Missing) as refused:
            s.check_platform(started("--gpu", "nvidia"))
        assert "option:without---gpu" in {item["id"] for item in refused.value.fixes}
    elif scenario == "sad":  # a remote Podman's GPU is its own: not refused here
        s.check_platform(started("--gpu", "nvidia", "--podman-url", "unix:///example/podman.sock"))
    else:  # no --gpu at all
        s.check_platform(started())


def test_check_swap_ways(scenario):
    if scenario == "happy":  # --memory none --swap 2g: the default memory or no swap limit of its own, one question
        with pytest.raises(s.FIXES.Missing) as refused:
            s.check_swap(started("--backend", "podman", "--memory", "none", "--swap", "2g"))
        fixes = {item["id"]: item for item in refused.value.fixes}
        assert set(fixes) == {"option:without---memory", "option:without---swap"}
        assert {item["choice"] for item in fixes.values()} == {"swap"}
    elif scenario == "sad":  # a memory limit: nothing refused
        s.check_swap(started("--backend", "podman", "--memory", "4g", "--swap", "2g"))
    else:  # Bubblewrap takes the swap alone
        s.check_swap(started("--backend", "bwrap", "--memory", "none", "--swap", "2g"))

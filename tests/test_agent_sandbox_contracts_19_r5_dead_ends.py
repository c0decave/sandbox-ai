"""Happy/sad/edge contracts of the launcher functions the dead-end audit round 5 added (class-review/r5-cli-web.md):
T5, `--gpu nvidia` without a CDI specification is a fix of the start's plan, root's line run after a yes."""
import pytest

from test_agent_sandbox_contracts import (  # noqa: F401
    ROOT, isolated_host, one_claude_account, s, scenario,
)


def test_nvidia_cdi_fixes(scenario, monkeypatch):
    if scenario == "happy":  # nvidia-ctk is there: the generate line, root's - shown, offered on a terminal
        fixes = s.nvidia_cdi_fixes(which=lambda tool: f"/usr/bin/{tool}")
        assert [item["id"] for item in fixes] == ["tool:nvidia-cdi"] and fixes[0]["verdict"] == "manual"
        assert fixes[0]["commands"] == [["sudo", "nvidia-ctk", "cdi", "generate", "--output=/etc/cdi/nvidia.yaml"]]
        offered = s.FIXES.with_root(fixes, True)
        assert offered[0]["verdict"] == "offered" and offered[0]["terminal"]  # (asked, then sudo asks itself)
        assert s.FIXES.with_root(fixes, True, fix_all=True)[0]["verdict"] == "manual"  # (never by --fix alone)
    elif scenario == "sad":  # no toolkit: NVIDIA's own repository is yours to add - said, with the line that follows
        fixes = s.nvidia_cdi_fixes(which=lambda tool: None)
        assert fixes[0]["id"] == "tool:nvidia-ctk" and fixes[0]["verdict"] == "manual"
        assert "NVIDIA's own package repository" in fixes[0]["why"]
    else:  # the start's check carries it: a Missing with the plan entry, the refusal's words as before
        a = s.parse_args(["claude", "--gpu", "nvidia"])
        a.backend, a.podman_url = "podman", None
        monkeypatch.setattr(s, "nvidia_cdi_available", lambda: False)
        with pytest.raises(s.FIXES.Missing) as refused:
            s.gpu_devices(a)
        assert "no CDI specification for NVIDIA GPUs" in str(refused.value)
        assert refused.value.fixes[0]["kind"] == "tool"
        monkeypatch.setattr(s, "nvidia_cdi_available", lambda: True)
        assert s.gpu_devices(a) == [("nvidia.com/gpu=all", "cdi")]

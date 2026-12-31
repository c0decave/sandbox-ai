"""Happy/sad/edge contracts and an end-to-end run for the project wizard."""
import http.server
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import threading

import pytest
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()  # tests write logins: never into the real HOME, also when conftest.py was not run

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_wizard_test", ROOT / "sandbox/wizard.py")
w = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(w)

OLLAMA = {"/api/tags": {"models": [
              {"name": "llama3.2:3b", "size": 2019393189, "details": {"parameter_size": "3.2B", "quantization_level": "Q4_K_M"}},
              {"name": "qwen2.5-coder:14b", "size": 8988124069, "details": {"parameter_size": "14.8B", "quantization_level": "Q4_K_M"}},
              {"name": "all-minilm", "size": 45960996, "details": {}}]},
          "/api/ps": {"models": [{"name": "qwen2.5-coder:14b"}]}}
LMSTUDIO = {"/api/v0/models": {"data": [
                {"id": "qwen2.5-7b-instruct", "type": "llm", "state": "loaded", "quantization": "Q4_K_M"},
                {"id": "text-embedding-nomic", "type": "embeddings", "state": "not-loaded"},
                {"id": "gemma-3-12b", "type": "vlm", "state": "not-loaded", "quantization": "Q8_0"}]}}
VLLM = {"/v1/models": {"data": [{"id": "meta-llama/Llama-3.1-8B-Instruct", "max_model_len": 32768}]}}


@pytest.fixture(params=["happy", "sad", "edge"])
def scenario(request):
    return request.param


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))  # kits of whoever runs the tests
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")  # typed tokens are kept as secrets: here, not in a keyring
    # A ~/.git-credentials of whoever runs the tests would add a question.
    monkeypatch.setattr(w, "git_credentials_path", lambda: tmp_path / "no-home" / ".git-credentials")


def fake_fetch(routes, seen=None):
    def fetch(url, timeout=5):
        if seen is not None:
            seen.append(url)
        path = "/" + url.split("/", 3)[3]
        if path not in routes:
            raise OSError(f"404 {path}")
        return routes[path]
    return fetch


def test_discover(scenario):
    if scenario == "sad":
        with pytest.raises(ValueError, match="Cannot reach ollama at 10.0.0.9:11434"):
            w.discover("ollama", "10.0.0.9", 11434, fetch=fake_fetch({}))
        return
    if scenario == "happy":
        seen = []
        models = w.discover("ollama", "10.0.0.9", 11434, fetch=fake_fetch(OLLAMA, seen))
        assert seen == ["http://10.0.0.9:11434/api/tags", "http://10.0.0.9:11434/api/ps"]
        assert [(m["name"], m["size"], m["loaded"]) for m in models] == [
            ("llama3.2:3b", 2019393189, False), ("qwen2.5-coder:14b", 8988124069, True), ("all-minilm", 45960996, False)]
        assert models[0]["details"] == "3.2B Q4_K_M"
        lm = w.discover("lmstudio", "10.0.0.9", 1234, fetch=fake_fetch(LMSTUDIO))
        assert [(m["name"], m["loaded"]) for m in lm] == [("qwen2.5-7b-instruct", True), ("gemma-3-12b", False)]
        vl = w.discover("vllm", "10.0.0.9", 8000, fetch=fake_fetch(VLLM))
        assert vl == [{"name": "meta-llama/Llama-3.1-8B-Instruct", "size": None, "loaded": True,
                       "details": "max_model_len 32768", "context": 32768}]
    else:
        # Ollama without /api/ps: loaded unknown. Old LM Studio: OpenAI listing only. IPv6 hosts are bracketed.
        seen = []
        models = w.discover("ollama", "fd00::5", 11434, fetch=fake_fetch({"/api/tags": OLLAMA["/api/tags"]}, seen))
        assert seen[0] == "http://[fd00::5]:11434/api/tags" and {m["loaded"] for m in models} == {None}
        lm = w.discover("lmstudio", "10.0.0.9", 1234, fetch=fake_fetch({"/v1/models": {"data": [{"id": "m1"}]}}))
        assert lm == [{"name": "m1", "size": None, "loaded": None, "details": ""}]


def test_sort_models(scenario):
    models = [{"name": "b", "size": 5, "loaded": False}, {"name": "a", "size": None, "loaded": True},
              {"name": "c", "size": 9, "loaded": None}]
    if scenario == "sad":
        with pytest.raises(ValueError, match="name, size or loaded"):
            w.sort_models(models, "speed")
    elif scenario == "happy":
        assert [m["name"] for m in w.sort_models(models, "name")] == ["a", "b", "c"]
        assert [m["name"] for m in w.sort_models(models, "size")] == ["c", "b", "a"]
    else:
        assert [m["name"] for m in w.sort_models(models, "loaded")] == ["a", "b", "c"]
        assert w.sort_models([], "size") == []


def test_format_size(scenario):
    value = {"happy": 2019393189, "sad": None, "edge": 999}[scenario]
    assert w.format_size(value) == {"happy": "2.0 GB", "sad": "-", "edge": "999 B"}[scenario]


def test_model_table(scenario):
    models = [] if scenario == "sad" else [{"name": "x" * (60 if scenario == "edge" else 3), "size": 2 ** 30,
                                            "loaded": True, "details": "8B"}]
    lines = w.model_table(models)
    # Only the columns some model fills (a server that reports no sizes gets no SIZE column).
    assert lines[0].split()[:2] == ["#", "NAME"]
    if scenario == "sad":  # no models: the name column alone
        assert lines[1] == "(no models found)" and lines[0].split() == ["#", "NAME"]
    else:
        shown = models[0]["name"][:47] + "…" if scenario == "edge" else models[0]["name"]
        assert lines[1].split()[:2] == ["1", shown] and "yes" in lines[1] and "1.1 GB" in lines[1]
        assert "8B" in lines[1] and "SIZE" in lines[0] and "LOADED" in lines[0]


def test_opencode_config(scenario):
    host = {"happy": "192.168.1.20", "sad": "192.168.1.20", "edge": "fd00::5"}[scenario]
    kind = {"happy": "ollama", "sad": "vllm", "edge": "lmstudio"}[scenario]
    config = w.opencode_config(kind, host, 1234, "my/model:1")
    provider = config["provider"][kind]
    assert provider["npm"] == "@ai-sdk/openai-compatible"
    assert provider["options"]["baseURL"] == ("http://[fd00::5]:1234/v1" if scenario == "edge" else "http://192.168.1.20:1234/v1")
    assert provider["models"] == {"my/model:1": {"name": "my/model:1"}}
    assert config["model"] == config["small_model"] == f"{kind}/my/model:1"
    assert config["enabled_providers"] == [kind] and config["share"] == "disabled" and config["autoupdate"] is False


def test_build_document(scenario, tmp_path):
    answers = {"agent": "opencode", "backend": "podman", "workspaces": [], "network": "default",
               "danger": False, "gui": False, "tmux": True, "log_dir": None, "local": None}
    if scenario == "happy":
        answers.update(local={"config": str(tmp_path / "oc.json"), "host": "192.168.1.20", "port": 11434})
        doc = w.build_document(answers)
        assert doc["options"] == ["--local-config", str(tmp_path / "oc.json"), "--allow-tcp", "192.168.1.20:11434"]
    elif scenario == "sad":
        assert w.build_document(answers) == {"version": 1, "agent": "opencode", "options": [], "workspaces": [],
                                             "description": "Created by sandbox-ai wizard"}
    else:
        answers.update(agent="claude", backend="bwrap", workspaces=["/x"], network="frontier", danger=True, gui=True,
                       tmux=False, log_dir="/logs")
        doc = w.build_document(answers)
        assert doc["options"] == ["--backend", "bwrap", "--profile", "frontier", "--dangerously-skip-permissions",
                                  "--gui", "--no-tmux", "--log-dir", "/logs"]
        assert doc["workspaces"] == ["/x"]


def scripted(answers):
    queue = list(answers)
    def prompt(text):
        assert queue, f"unexpected question: {text}"
        return queue.pop(0)
    return prompt


def servers_fetch(servers, seen=None):
    """A fetch that answers as the servers at "HOST:PORT" do (routes by path); every other address refuses. SEEN
    records each URL asked for."""
    def fetch(url, timeout=5):
        if seen is not None:
            seen.append(url)
        where, path = url.split("/", 3)[2], "/" + url.split("/", 3)[3]
        routes = servers.get(where)
        if routes is None or path not in routes:
            raise OSError(f"connection refused: {where}{path}")
        return routes[path]
    return fetch


def test_run_local_models_only_finds_a_server_and_offers_exactly_the_chosen_models(tmp_path):
    project = tmp_path / "proj"
    out, seen = [], []
    # Local models only -> look at 127.0.0.1 and one LAN address -> the server found there -> its name -> sorted by
    # size, models 2 and 1 -> nothing but this server.
    path = w.run(prompt=scripted([str(project), "", "", "opencode", "podman", "y", "127.0.0.1,192.168.1.20", "", "",
                                  "size", "2,1", "", "", "n", "n", "", "n", "n", "n", "n", "y"]),
                 out=out.append, fetch=servers_fetch({"192.168.1.20:11434": OLLAMA}, seen))
    assert path == project / ".sandbox-ai.json"
    document = json.loads(path.read_text())
    # Sorted by size: qwen2.5-coder:14b, llama3.2:3b; the first chosen is the agent's.
    assert document["options"] == ["--llm", "ollama-20:llama3.2:3b,qwen2.5-coder:14b", "--no-provider-defaults"]
    # Only the addresses named, only the model listings, each on the usual ports.
    assert {url.split("/")[2].split(":")[0] for url in seen} == {"127.0.0.1", "192.168.1.20"}
    assert {"/" + url.split("/", 3)[3] for url in seen} <= {"/api/tags", "/api/ps", "/v1/models", "/api/v0/models"}
    # Registered with sandbox-ai llm once written, with the models it listed.
    endpoint = w.llm().endpoint("ollama-20")
    assert endpoint["url"] == "http://192.168.1.20:11434" and endpoint["kind"] == "ollama"
    assert "qwen2.5-coder:14b" in endpoint["models"] and any("Registered the LLM server ollama-20" in l for l in out)
    assert not any("would refuse" in line for line in out)
    launcher = w.launcher()
    a = launcher.parse_args(["opencode", "--workspace", str(project)])
    assert launcher.load_project_config(a)[1] == document
    # OpenCode offers exactly the two models, and no other provider.
    config = w.llm().opencode_config(endpoint, "llama3.2:3b", only=True,
                                     allowed=w.llm().parse_models(document["options"][1])[1])
    assert list(config["provider"]["llm-ollama-20"]["models"]) == ["llama3.2:3b", "qwen2.5-coder:14b"]
    assert config["enabled_providers"] == ["llm-ollama-20"] and config["model"] == "llm-ollama-20/llama3.2:3b"
    answers, notes = w.answers_from_document(document)
    assert answers["llm"] == "ollama-20:llama3.2:3b,qwen2.5-coder:14b" and answers["llm_only"] and notes == []


def test_run_local_models_typed_address_loopback_and_errors(scenario, tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    out = []
    if scenario == "sad":
        (project / ".sandbox-ai.json").write_text("{}")
        assert w.run(prompt=scripted([str(project), "cancel"]), out=out.append, fetch=servers_fetch({})) is None
        assert (project / ".sandbox-ai.json").read_text() == "{}"
    elif scenario == "edge":
        # Bubblewrap does not reach this host's loopback: refused, then a LAN address; nothing found by the search.
        path = w.run(prompt=scripted([str(project), "", "", "opencode", "bwrap", "y", "127.0.0.1", "127.0.0.1:8000",
                                      "10.1.1.1:8000", "gpu", "1", "", "", "n", "n", "", "n", "n", "n", "n", "y"]),
                     out=out.append, fetch=servers_fetch({"10.1.1.1:8000": VLLM}))
        assert any("No LLM server answered" in line for line in out)
        assert any("Podman backend only" in line for line in out)
        assert json.loads(path.read_text())["options"][:3] == ["--backend", "bwrap", "--llm"]
        assert w.llm().endpoint("gpu")["kind"] == "vllm"
    else:
        # Unreachable server: the error is shown and the address asked again.
        path = w.run(prompt=scripted([str(project), "", "", "opencode", "podman", "y", "-", "10.9.9.9:8000",
                                      "10.1.1.1:8000", "", "1", "", "", "n", "n", "", "n", "n", "n", "n", "y"]),
                     out=out.append, fetch=servers_fetch({"10.1.1.1:8000": VLLM}))
        assert any("no LLM server answers at 10.9.9.9:8000" in line for line in out)
        assert json.loads(path.read_text())["options"][:2] == ["--llm", "vllm-1:meta-llama/Llama-3.1-8B-Instruct"]
        assert not any("would refuse" in line for line in out)


def test_cancelled_wizard_registers_no_server(tmp_path):
    project = tmp_path / "proj"
    w.run(prompt=scripted([str(project), "", "", "opencode", "podman", "y", "-", "10.1.1.1:8000", "", "1", "", "",
                           "n", "n", "", "n", "n", "n", "n", "n"]), out=lambda line: None,
          fetch=servers_fetch({"10.1.1.1:8000": VLLM}))
    assert not (project / ".sandbox-ai.json").exists() and w.taken_names() == set()


def test_run_cloud_agent_without_local_llm(tmp_path):
    project = tmp_path / "p"
    path = w.run(prompt=scripted([str(project), "", f"{tmp_path}/lib", "claude", "bwrap", "n", "frontier", "", "y", "y", "y", "y", "n", "n", "n", "y"]),
                 out=lambda line: None, fetch=fake_fetch({}))
    document = json.loads(path.read_text())
    assert document["agent"] == "claude" and document["workspaces"] == [f"{tmp_path}/lib"]
    assert document["options"][:6] == ["--backend", "bwrap", "--profile", "frontier", "--dangerously-skip-permissions",
                                       "--gui"]
    # tmux is the launcher's default: only "no" is written down (as --no-tmux).
    assert "--tmux" not in document["options"] and "--no-tmux" not in document["options"]
    assert "--log-dir" in document["options"]


class Prompts:
    """Scripted Prompter that records what it showed; SECRETS answer the hidden token prompts."""
    def __init__(self, answers, secrets=()):
        self.lines = []
        self.p = w.Prompter(scripted(answers), self.lines.append, scripted(secrets))


def git_config(project, text):
    (project / ".git").mkdir(parents=True)
    (project / ".git" / "config").write_text(text)


def test_git_remote_origin(scenario, tmp_path):
    project = tmp_path / "proj"
    if scenario == "happy":
        git_config(project, '[core]\n\tbare = false\n[remote "upstream"]\n\turl = https://example.org/x.git\n'
                            '[remote "origin"]\n\turl = http://alice@localhost:3080/alice/sandbox-ai.git\n')
        assert w.git_remote_origin(project) == "http://alice@localhost:3080"
    elif scenario == "sad":
        assert w.git_remote_origin(project) is None
        git_config(project, '[remote "origin"]\n\turl = git@github.com:owner/repo.git\n')
        assert w.git_remote_origin(project) is None
    else:
        # The repository is agent-writable: a symlinked config or odd URL text is never offered.
        (project / ".git").mkdir(parents=True)
        (tmp_path / "elsewhere").write_text('[remote "origin"]\n\turl = https://example.org/x.git\n')
        (project / ".git" / "config").symlink_to(tmp_path / "elsewhere")
        assert w.git_remote_origin(project) is None
        (project / ".git" / "config").unlink()
        (project / ".git" / "config").write_text('[remote "origin"]\n\turl = https://a\x1b]0;x@host/x\n')
        assert w.git_remote_origin(project) is None


def test_ask_network_extra(scenario):
    answers = {"agent": "claude", "backend": "podman" if scenario != "edge" else "bwrap"}
    if scenario == "happy":
        prompts = Prompts(["github, pypi", "docs.example.org", "192.0.2.10:11434", "192.0.2.0/28", "3000"])
        assert w.ask_network_extra(prompts.p, answers) == [
            "--allow-github", "--allow-pypi", "--allow-host", "docs.example.org",
            "--allow-tcp", "192.0.2.10:11434", "--allow", "192.0.2.0/28", "--allow-host-port", "3000"]
    elif scenario == "sad":
        # Each invalid entry is explained and asked again.
        prompts = Prompts(["github,nope", "", "a..b", "", "host:0", "", "10.0.0.0/33", "", "70000", ""])
        assert w.ask_network_extra(prompts.p, answers) == []
        assert any("Unknown preset 'nope'" in line for line in prompts.lines)
        assert any("hostname" in line.lower() for line in prompts.lines)
        assert len([line for line in prompts.lines if line.startswith("  ")]) == 5
    else:
        # bwrap cannot reach the host loopback, so it is not offered.
        prompts = Prompts(["", "", "", ""])
        assert w.ask_network_extra(prompts.p, answers) == []


GH = "github_pat_" + "A1b2" * 10
GITEA = "0123456789abcdef0123456789abcdef01234567"


def test_ask_git(scenario, tmp_path, monkeypatch):
    project = tmp_path / "proj"
    for name in ("SANDBOX_GIT_TOKEN", "SANDBOX_GH_TOKEN", "GH_TOKEN", "GITHUB_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("CONTRACT_GH", "set")
    if scenario == "happy":
        # Tokens typed (hidden) for github.com and for the project's origin: only the secrets' names reach the
        # options (the tokens are kept in sandbox-ai secrets once the configuration is confirmed).
        git_config(project, '[remote "origin"]\n\turl = http://localhost:3080/alice/sandbox-ai.git\n')
        pending = []
        prompts = Prompts(["", "enter", "y", "", ""], secrets=[GH, GITEA])
        options = w.ask_git(prompts.p, {"backend": "podman", "network": "default"}, project, pending)
        assert options == ["--git-identity", "--git-token-secret", "https://github.com=GIT_TOKEN_GITHUB_COM",
                           "--git-token-secret", "http://localhost:3080=GIT_TOKEN_LOCALHOST_3080"]
        assert pending == [("GIT_TOKEN_GITHUB_COM", GH), ("GIT_TOKEN_LOCALHOST_3080", GITEA)]
        assert GH not in "\n".join(prompts.lines) and GITEA not in "\n".join(prompts.lines)
        # A host variable instead: suggested name, note when it is not set.
        prompts = Prompts(["n", "variable", "", "http://localhost:3080", "variable", "", ""])
        options = w.ask_git(prompts.p, {"backend": "podman", "network": "default"}, tmp_path / "none")
        assert options == ["--git-token-env", "https://github.com=SANDBOX_GH_TOKEN",
                           "--git-token-env", "http://localhost:3080=SANDBOX_GIT_TOKEN"]
        assert any("SANDBOX_GIT_TOKEN is not set" in line for line in prompts.lines)
    elif scenario == "sad":
        # Bad names, plain http to a remote host, loopback with bwrap and malformed tokens are refused;
        # the malformed token is never echoed.
        prompts = Prompts(["n", "variable", "GH=x", "CONTRACT_GH", "http://git.example.org", "http://localhost:3080",
                           "https://git.example.org", "enter", "", "n"], secrets=["bad token\nx", ""])
        assert w.ask_git(prompts.p, {"backend": "bwrap", "network": "default"}, project) == [
            "--git-token-env", "https://github.com=CONTRACT_GH"]
        shown = "\n".join(prompts.lines)
        assert "unencrypted" in shown and "Podman" in shown and "does not look like an access token" in shown
        assert "bad token" not in shown
    else:
        # Offline: no tokens are asked for, only the identity.
        prompts = Prompts(["y"])
        assert w.ask_git(prompts.p, {"backend": "podman", "network": "offline"}, project) == ["--git-identity"]
        # The agent can rewrite origin: pressing Enter everywhere must never add a token (or a host) for it.
        git_config(project, '[remote "origin"]\n\turl = https://attacker.example/x.git\n')
        prompts = Prompts(["", "", "", ""])
        assert w.ask_git(prompts.p, {"backend": "podman", "network": "default"}, project) == ["--git-identity"]
        # GH_TOKEN of the gh CLI is suggested when it is set.
        monkeypatch.delenv("SANDBOX_GH_TOKEN", raising=False)
        monkeypatch.setenv("GH_TOKEN", GH)
        prompts = Prompts(["n", "variable", "", "", ""])  # Enter at the last question: --token-proxy (default yes)
        assert w.ask_git(prompts.p, {"backend": "podman", "network": "default"}, tmp_path / "none") == [
            "--git-token-env", "https://github.com=GH_TOKEN", "--token-proxy"]


def test_ask_git_more_ways(tmp_path, monkeypatch):
    """Tokens from sandbox-ai secrets, a credentials file named at the server prompt, and --token-proxy."""
    # (the secrets named are kept: one that is not is offered to be typed in - test_dead_end_r9_s1)
    monkeypatch.setattr(w.launcher(), "load_secret_store_module",
                        lambda: type("Kept", (), {"get": staticmethod(lambda name, ask=False: "kept")}))
    store = tmp_path / "creds"
    store.write_text("https://u:t@git.example.org\n")
    prompts = Prompts(["n", "secret", "GH_PUSH", "https://git.example.org", "secret", "", str(tmp_path / "missing"),
                       str(store), "", "y"])
    options = w.ask_git(prompts.p, {"backend": "podman", "network": "default"}, tmp_path / "none")
    assert options == ["--git-token-secret", "https://github.com=GH_PUSH",
                       "--git-token-secret", "https://git.example.org=GIT_PUSH", "--git-credentials", str(store)]
    assert any("is not a regular file" in line for line in prompts.lines)
    # Without a credentials file and with HTTPS tokens only, --token-proxy is offered (default yes).
    prompts = Prompts(["n", "secret", "", "", ""])
    assert w.ask_git(prompts.p, {"backend": "podman", "network": "default"}, tmp_path / "none") == [
        "--git-token-secret", "https://github.com=GH_PUSH", "--token-proxy"]
    # Editing keeps a secret and the proxy choice.
    current = ["--git-token-secret", "https://github.com=GH_PUSH", "--token-proxy"]
    prompts = Prompts(["n", "", "", ""])
    assert w.ask_git(prompts.p, {"backend": "podman", "network": "default"}, tmp_path / "none", current=current) == [
        "--git-token-secret", "https://github.com=GH_PUSH", "--token-proxy"]


def test_ask_git_credentials(scenario, tmp_path, monkeypatch):
    """~/.git-credentials is offered when it exists, with "no" as default: every login in it reaches the agent."""
    store = tmp_path / "home" / ".git-credentials"
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(w, "git_credentials_path", lambda: Path.home() / ".git-credentials")
    project = tmp_path / "none"

    def asked(answers):
        prompts, questions = Prompts(answers), []
        prompt = prompts.p.prompt
        prompts.p.prompt = lambda text: questions.append(text) or prompt(text)
        return prompts, questions
    if scenario == "happy":
        store.parent.mkdir()
        store.write_text("https://u:t@github.com\n")
        prompts, questions = asked(["n", "y", "none", ""])
        options = w.ask_git(prompts.p, {"backend": "podman", "network": "default"}, project)
        assert options == ["--git-credentials", "~/.git-credentials"]
        assert any("agent can read every login" in q and q.endswith("[y/N]: ") for q in questions)
        # The path is one the project configuration accepts.
        assert w.launcher().relative_paths(options) == []
        assert w.launcher().relative_paths(["--git-credentials", "git-credentials"]) != []
    elif scenario == "sad":
        # No file: no question; Enter on an existing file keeps it out.
        prompts, questions = asked(["n", "none", ""])
        assert w.ask_git(prompts.p, {"backend": "podman", "network": "default"}, project) == []
        assert not any("--git-credentials" in q for q in questions)
        store.parent.mkdir()
        store.write_text("https://u:t@github.com\n")
        prompts = Prompts(["n", "", "none", ""])
        assert w.ask_git(prompts.p, {"backend": "podman", "network": "default"}, project) == []
    else:
        # Editing: the configured file is the default (also when ~/.git-credentials is missing); offline drops it.
        current = ["--git-credentials", "/private/git-credentials"]
        prompts, questions = asked(["n", "", "none", ""])
        assert w.ask_git(prompts.p, {"backend": "podman", "network": "default"}, project, current=current) == current
        assert any("/private/git-credentials" in q and q.endswith("[Y/n]: ") for q in questions)
        prompts = Prompts(["n"])
        assert w.ask_git(prompts.p, {"backend": "podman", "network": "offline"}, project, current=current) == []
        assert any("Git credentials file are dropped" in line for line in prompts.lines)
        answers, notes = w.answers_from_document({"agent": "claude", "options": current})
        assert answers["git"] == current and notes == []


def test_write_token(scenario, tmp_path):
    path = tmp_path / "cfg" / "sandbox-ai" / "tokens" / "github.com"
    if scenario == "sad":
        path.parent.mkdir(parents=True)
        path.symlink_to(tmp_path / "elsewhere")
        with pytest.raises(ValueError, match="symlink"):
            w.write_token(path, GH)
        assert not (tmp_path / "elsewhere").exists()
        return
    if scenario == "edge":
        path.parent.mkdir(parents=True, mode=0o755)
        path.write_text("old")
        path.chmod(0o644)
    w.write_token(path, GH)
    assert path.read_text() == GH + "\n"
    assert path.stat().st_mode & 0o777 == 0o600 and path.parent.stat().st_mode & 0o777 == 0o700
    # The launcher accepts exactly this file.
    assert w.launcher().read_token_file(path, w.launcher().GIT_TOKEN, "--git-token-file") == GH


def test_token_path(scenario):
    label = {"happy": "github.com", "sad": "http://localhost:3080", "edge": "https://[::1]:8443"}[scenario]
    path = w.token_path(label)
    assert path.parent == w.token_store() and "/" not in path.name and ".." not in path.name
    assert path.name == {"happy": "github.com", "sad": "http-localhost-3080", "edge": "https-1-8443"}[scenario]


def test_ask_extra(scenario, tmp_path):
    project = tmp_path / "proj"
    state = tmp_path / "state"
    source = tmp_path / "data"
    source.mkdir()
    if scenario == "happy":
        prompts = Prompts(["y", "y", f"{source}:/mnt/data:ro", "FOO, BAR", "api.example.org=EX_KEY=EX_SECRET",
                           "demo", "1280x720x24", "y",
                           "--allow-gitlab --gui-wayland"])
        options = w.ask_extra(prompts.p, {"agent": "claude", "gui": True}, project, state)
        home, vnc = options[2], options[-3]
        assert options[:2] == ["--workspace-ro", "--state-dir"] and home.startswith(str(state / "sandbox-ai/home"))
        assert options[3:] == ["--mount", f"{source}:/mnt/data:ro", "--env", "FOO", "--env", "BAR",
                               "--api-key", "api.example.org=EX_KEY=EX_SECRET", "--mcp", "demo",
                               "--gui-screen", "1280x720x24", "--gui-vnc", vnc, "--allow-gitlab", "--gui-wayland"]
        assert vnc.startswith(str(state / "sandbox-ai/vnc"))
    elif scenario == "sad":
        # Missing sources, bad names, unknown servers and options a project file may not set are asked again.
        prompts = Prompts(["n", "n", "/missing:/mnt/x:ro", "", "1BAD", "", "10.0.0.1=KEY", "", "nope", "",
                           "--session s", "--unknown",
                           "'unclosed", ""])
        assert w.ask_extra(prompts.p, {"agent": "codex", "gui": False}, project, state) == []
        shown = "\n".join(prompts.lines)
        assert "Mount source unavailable" in shown and "Not a variable name" in shown
        assert "--api-key expects HOST=NAME" in shown
        assert "Unknown MCP server" in shown and "Not allowed in a project configuration: --session" in shown
        assert "does not accept" in shown and "quotation" in shown
    else:
        # The default screen size adds nothing; a bad size is asked again.
        prompts = Prompts(["n", "n", "", "", "", "", "big", "", "n", ""])
        assert w.ask_extra(prompts.p, {"agent": "codex", "gui": True}, project, state) == []


def test_run_with_optional_blocks_then_launcher_plan(tmp_path, monkeypatch, capsys):
    project = tmp_path / "proj"
    git_config(project, '[remote "origin"]\n\turl = http://localhost:3080/alice/sandbox-ai.git\n')
    out = []
    path = w.run(prompt=scripted([str(project), "", "", "claude", "podman", "n", "default", "", "n", "n", "", "n",
                                  "y", "pypi", "", "", "", "",
                                  "y", "n", "", "y", "variable", "SANDBOX_GITEA_TOKEN", "",
                                  "n", "y"]), out=out.append, fetch=fake_fetch({}))
    document = json.loads(path.read_text())
    assert document["options"] == ["--allow-pypi", "--git-token-env", "http://localhost:3080=SANDBOX_GITEA_TOKEN"]
    # The token is not exported yet: the wizard says the launcher would refuse, and writes anyway.
    assert any("would refuse" in line and "SANDBOX_GITEA_TOKEN" in line for line in out)
    monkeypatch.setenv("SANDBOX_GITEA_TOKEN", "0123456789abcdef0123456789abcdef01234567")
    launcher = w.launcher()
    assert launcher.launch(["claude", "--workspace", str(project), "--dry-run"]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["host_ports"] == [3080] and "pypi.org" in plan["https_hosts"]
    assert plan["git_credentials"] == [{"url": "http://localhost:3080", "user": "x-access-token",
                                        "env": "SANDBOX_GITEA_TOKEN"}]


def test_cli_trust_and_models(scenario, tmp_path, capsys, monkeypatch):
    path = tmp_path / ".sandbox-ai.json"
    path.write_text(json.dumps({"version": 1, "agent": "codex", "options": ["--dns"]}))
    if scenario == "happy":
        assert w.cli(["trust", str(path), "--yes"]) == 0
        assert str(path) in w.launcher().trusted_configs()
        assert '"--dns"' in capsys.readouterr().out
    elif scenario == "sad":
        monkeypatch.setattr("builtins.input", lambda text: "n")
        assert w.cli(["trust", str(path)]) == 1
        assert str(path) not in w.launcher().trusted_configs()
    else:
        monkeypatch.setattr(w, "fetch_json", fake_fetch(OLLAMA))
        assert w.cli(["models", "--kind", "ollama", "--host", "10.0.0.9", "--sort", "loaded"]) == 0
        lines = capsys.readouterr().out.splitlines()
        assert lines[1].split()[1] == "qwen2.5-coder:14b"


class OllamaHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps(OLLAMA.get(self.path, {})).encode()
        self.send_response(200 if self.path in OLLAMA else 404)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def test_end_to_end_wizard_script_then_launcher_plan(tmp_path):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), OllamaHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        port = server.server_address[1]
        project = tmp_path / "proj"
        answers = "\n".join([str(project), "", "", "opencode", "podman", "y", "-", f"127.0.0.1:{port}", "", "1,2",
                             "", "n", "n", "n", "n", "n", "n", "n", "n", "y"]) + "\n"
        env = {**os.environ, "XDG_CONFIG_HOME": str(tmp_path / "cfg")}
        result = subprocess.run([str(ROOT / "sandbox-ai"), "wizard"], input=answers, capture_output=True, text=True, env=env,
                                timeout=60)
        assert result.returncode == 0, result.stdout + result.stderr
        assert "qwen2.5-coder:14b" in result.stdout
        plan = subprocess.run([str(ROOT / "sandbox-ai"), "opencode", "--workspace", str(project), "--dry-run"],
                              capture_output=True, text=True, env=env, timeout=60)
        assert plan.returncode == 0, plan.stderr
        plan = json.loads(plan.stdout)
        # Loaded first: qwen2.5-coder:14b, then by name: all-minilm. Only this server's port, no provider.
        assert plan["llm"]["models"] == ["qwen2.5-coder:14b", "all-minilm"] and plan["llm"]["name"] == "ollama"
        assert plan["host_ports"] == [port] and plan["https_hosts"] == []
        assert plan["project_config"] == str(project / ".sandbox-ai.json")
    finally:
        server.shutdown()


def test_review_trust_hashes_exactly_the_bytes_shown(tmp_path):
    (tmp_path / "proj").mkdir()  # the trust store (tmp_path/cfg) must not lie in the workspace
    path = tmp_path / "proj" / ".sandbox-ai.json"
    path.write_text(json.dumps({"version": 1, "agent": "codex", "options": ["--dns"]}))
    shown = []
    def prompt(text):
        # Content swapped while the human reads the prompt.
        path.write_text(json.dumps({"version": 1, "agent": "codex", "options": ["--egress-all-allow"]}))
        return "y"
    assert w.trust(path, prompt=prompt, out=shown.append) == 0
    assert any("--dns" in line for line in shown)
    launcher = w.launcher()
    with pytest.raises(ValueError, match="changed since it was trusted"):
        launcher.load_project_config(launcher.parse_args(["codex", "--workspace", str(tmp_path / "proj")]))


def test_review_wizard_never_writes_through_symlinks(scenario, tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("keep")
    link = w.llm().store_path() if scenario != "sad" else project / ".sandbox-ai.json"
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(outside)
    answers = [str(project), "", "", "opencode", "podman", "y", "-", "192.168.1.20:11434", "", "1", "", "", "n",
               "n", "", "n", "n", "n", "n", "y"]
    out = []
    if scenario == "sad":
        with pytest.raises(ValueError, match="symlink"):
            w.run(prompt=scripted(answers), out=out.append, fetch=servers_fetch({"192.168.1.20:11434": OLLAMA}))
    else:
        # The endpoints file is a symlink: the server is not registered through it, and nothing is written.
        assert w.run(prompt=scripted(answers), out=out.append,
                     fetch=servers_fetch({"192.168.1.20:11434": OLLAMA})) is None
        assert any("Could not register" in line and "symlink" in line for line in out)
        assert not (project / ".sandbox-ai.json").exists()
    assert outside.read_text() == "keep"
    assert str(outside) not in w.launcher().trusted_configs()


def test_review_trust_refuses_hidden_characters(scenario, tmp_path):
    path = tmp_path / ".sandbox-ai.json"
    visible = '{"version": 1, "agent": "codex", "description": "harmless"}'
    hidden = {"happy": visible,
              # A carriage return lets the terminal overwrite the dangerous part with spaces.
              "sad": '{"version": 1, "agent": "codex", "options": ["--egress-all-allow"],\r' + " " * 80 + "}",
              "edge": '{"version": 1, "agent": "codex", "description": "\u202eharmless"}'}[scenario]
    path.write_bytes(hidden.encode() if scenario != "edge" else hidden.replace("\\u202e", "\u202e").encode())
    shown = []
    result = w.trust(path, yes=True, out=shown.append)
    if scenario == "happy":
        assert result == 0 and any('"harmless"' in line for line in shown)
    else:
        assert result == 1 and str(path) not in w.launcher().trusted_configs()
        assert all("\r" not in line and "\u202e" not in line for line in shown)


def test_clean_models(scenario):
    raw = {"happy": [{"name": "llama3.2:3b", "size": 2_000_000_000, "loaded": True, "details": "3B Q4"}],
           "sad": [{"name": "evil\x1b]52;c;cGF5bG9hZA==\x07", "size": 1}, {"name": 5}, {"size": 1}],
           "edge": [{"name": "org/Model-GGUF", "size": "big", "loaded": "yes", "details": "x\x1b[2Jy"},
                    {"name": "m", "size": True, "loaded": None, "details": None}]}[scenario]
    models = w.clean_models(raw)
    if scenario == "happy":
        assert models == raw
    elif scenario == "sad":
        assert models == []
    else:
        assert models == [{"name": "org/Model-GGUF", "size": None, "loaded": None, "details": "x\\x1b[2Jy"},
                          {"name": "m", "size": None, "loaded": None, "details": ""}]


def test_forget(scenario, tmp_path):
    path = tmp_path / ".sandbox-ai.json"
    path.write_text("{}")
    if scenario == "sad":
        assert w.cli(["forget", str(path)]) == 1
        return
    w.launcher().trust_config(path)
    if scenario == "edge":
        path.unlink()  # forgetting works for a file that is already gone
    assert w.cli(["forget", str(path)]) == 0
    assert str(path) not in w.launcher().trusted_configs()


def test_complete_path(scenario, tmp_path, monkeypatch):
    (tmp_path / "project").mkdir()
    (tmp_path / "progress.txt").write_text("")
    (tmp_path / "odd [name]").mkdir()

    def all_matches(text):
        result, state = [], 0
        while (match := w.complete_path(text, state)) is not None:
            result.append(match)
            state += 1
        return result
    if scenario == "happy":
        # Directories end in "/", files do not.
        assert all_matches(f"{tmp_path}/pro") == [f"{tmp_path}/progress.txt", f"{tmp_path}/project/"]
    elif scenario == "sad":
        assert all_matches(f"{tmp_path}/nothing") == []
    else:
        # "~" stays as typed, and glob characters in names are taken literally.
        monkeypatch.setenv("HOME", str(tmp_path))
        assert all_matches("~/proj") == ["~/project/"]
        assert all_matches("~/odd [") == ["~/odd [name]/"]


def test_line_editing_in_a_real_terminal(scenario):
    """Backspace as ^H or DEL, cursor keys and Ctrl-U edit the line instead of ending up in the answer."""
    import pty
    import select
    import sys
    import time
    keys, expected = {"happy": (b"das\x08\x08ir\r", "dir"),
                      "sad": (b"wrong\x15right\r", "right"),
                      "edge": (b"dir\x7f\x7fx\x1b[DY\r", "dYx")}[scenario]
    master, slave = pty.openpty()
    code = (f"import sys; sys.path.insert(0, {str(ROOT / 'sandbox')!r}); import wizard; "
            "print('editing', wizard.enable_line_editing()); print('answer', repr(input('Q: ')))")
    proc = subprocess.Popen([sys.executable, "-I", "-c", code], stdin=slave, stdout=slave, stderr=slave, close_fds=True)
    os.close(slave)
    output = b""

    def read_until(marker, timeout=10):
        nonlocal output
        deadline = time.monotonic() + timeout
        while marker not in output and time.monotonic() < deadline:
            if select.select([master], [], [], 0.1)[0]:
                try:
                    output += os.read(master, 4096)
                except OSError:
                    break
    try:
        read_until(b"Q: ")
        if b"editing False" in output:
            pytest.skip("no readline module")
        os.write(master, keys)
        read_until(b"answer")
        read_until(b"\n", timeout=2)
        proc.wait(10)
    finally:
        os.close(master)
        if proc.poll() is None:
            proc.kill()
    assert f"answer {expected!r}".encode() in output, output


def test_line_editing_off_without_terminal(monkeypatch):
    monkeypatch.setattr(w.sys.stdin, "isatty", lambda: False)
    assert w.enable_line_editing() is False


def test_run_keeps_typed_token_as_a_secret_then_launcher_plan(tmp_path, capsys):
    project = tmp_path / "proj"
    git_config(project, '[remote "origin"]\n\turl = http://localhost:3080/alice/sandbox-ai.git\n')
    out = []
    path = w.run(prompt=scripted([str(project), "", "", "claude", "podman", "n", "development", "", "n", "n", "", "n",
                                  "n", "y", "n", "none", "y", "enter", "", "n", "y"]),
                 out=out.append, fetch=fake_fetch({}), secret=scripted([GITEA]))
    text = path.read_text()
    # The token is kept as a secret (since 0.1.98; no token file), not in the project configuration, and the check
    # did not complain.
    assert GITEA not in text and GITEA not in "\n".join(out)
    assert w.secret_store().get("GIT_TOKEN_LOCALHOST_3080") == GITEA and not w.token_store().exists()
    assert any("Kept the token as the secret GIT_TOKEN_LOCALHOST_3080" in line for line in out)
    assert not any("would refuse" in line for line in out)
    options = json.loads(text)["options"]
    assert options[:2] == ["--profile", "development"]
    assert ["--git-token-secret", "http://localhost:3080=GIT_TOKEN_LOCALHOST_3080"] == options[-2:]
    assert w.launcher().launch(["claude", "--workspace", str(project), "--dry-run"]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["git_credentials"] == [{"url": "http://localhost:3080", "user": "x-access-token",
                                        "secret": "GIT_TOKEN_LOCALHOST_3080"}]
    assert plan["host_ports"] == [3080] and "pypi.org" in plan["https_hosts"] and "api.openai.com" in plan["https_hosts"]


def test_run_writes_nothing_when_the_secrets_refuse_the_token(tmp_path, monkeypatch):
    """No primary password and nobody to set one (no terminal), plain files not chosen: the token is not kept, and
    neither is the configuration that would name it."""
    monkeypatch.delenv("SANDBOX_AI_SECRETS_PLAIN", raising=False)
    project = tmp_path / "proj"
    git_config(project, '[remote "origin"]\n\turl = http://localhost:3080/alice/sandbox-ai.git\n')
    out = []
    path = w.run(prompt=scripted([str(project), "", "", "claude", "podman", "n", "development", "", "n", "n", "", "n",
                                  "n", "y", "n", "none", "y", "enter", "", "n", "y"]),
                 out=out.append, fetch=fake_fetch({}), secret=scripted([GITEA]))
    text = "\n".join(out)
    assert path is None and "Could not keep the token" in text and "sandbox-ai secrets password set" in text
    assert not (project / ".sandbox-ai.json").exists() and GITEA not in text
    assert GITEA.encode() not in b"".join(f.read_bytes() for f in tmp_path.rglob("*") if f.is_file())


def test_run_cancel_writes_no_token(tmp_path):
    project = tmp_path / "proj"
    path = w.run(prompt=scripted([str(project), "", "", "claude", "podman", "n", "default", "", "n", "n", "", "n",
                                  "n", "y", "n", "enter", "", "n", "n", "n"]),
                 out=lambda line: None, fetch=fake_fetch({}), secret=scripted([GH]))
    assert path is None and not w.token_store().exists() and w.secret_store().get("GIT_TOKEN_GITHUB_COM") is None


def test_review_github_origin_after_github_token(tmp_path, monkeypatch):
    """Review finding: a github.com token and the github.com origin gave two tokens for one URL."""
    project = tmp_path / "proj"
    git_config(project, '[remote "origin"]\n\turl = https://github.com/owner/repo.git\n')
    prompts = Prompts(["", "enter", "https://github.com", "", "n"], secrets=[GH])
    options = w.ask_git(prompts.p, {"backend": "podman", "network": "default"}, project, [])
    assert options.count("--git-token-secret") == 1
    assert any("has a token already" in line for line in prompts.lines)
    # The origin is not offered again: the launcher accepts the result.
    assert not any("origin" in line for line in prompts.lines)


# --- editing an existing configuration -----------------------------------------------------------


def write_trusted(project, document):
    project.mkdir(parents=True, exist_ok=True)
    path = project / ".sandbox-ai.json"
    path.write_text(json.dumps(document, indent=2) + "\n")
    w.launcher().trust_config(path)
    return path


def test_option_groups(scenario):
    if scenario == "happy":
        assert w.option_groups(["--gui", "--mount", "/a:/mnt/a:ro", "--allow-github"]) == [
            ("--gui", None, ["--gui"]), ("--mount", "/a:/mnt/a:ro", ["--mount", "/a:/mnt/a:ro"]),
            ("--allow-github", None, ["--allow-github"])]
    elif scenario == "sad":
        # Unknown tokens stay as they are; a value option at the end has no value.
        assert w.option_groups(["--nonsense", "x", "--env"]) == [
            ("--nonsense", None, ["--nonsense"]), ("x", None, ["x"]), ("--env", None, ["--env"])]
    else:
        assert w.option_groups(["--log-dir=/l", "--gui=1"]) == [("--log-dir", "/l", ["--log-dir=/l"]),
                                                                 ("--gui=1", None, ["--gui=1"])]


def test_answers_from_document(scenario, tmp_path):
    if scenario == "happy":
        document = {"version": 1, "agent": "claude", "workspaces": ["/w"], "description": "mine",
                    "agent_args": ["--model", "opus"],
                    "options": ["--backend", "bwrap", "--profile", "development", "--dangerously-skip-permissions",
                                "--no-tmux", "--log-dir", "/l", "--allow-pypi", "--allow-host", "x.org",
                                "--git-identity", "--git-token-env", "https://github.com=GH", "--mcp", "demo",
                                "--gui-vnc", "/v", "--copy", "/a:.b"]}
        answers, notes = w.answers_from_document(document)
        assert notes == []
        assert (answers["backend"], answers["network"], answers["danger"], answers["tmux"], answers["gui"],
                answers["log_dir"]) == ("bwrap", "development", True, False, True, "/l")
        assert answers["network_extra"] == ["--allow-pypi", "--allow-host", "x.org"]
        assert answers["git"] == ["--git-identity", "--git-token-env", "https://github.com=GH"]
        assert answers["extra"] == ["--mcp", "demo", "--gui-vnc", "/v", "--copy", "/a:.b"]
        # Building it again keeps every option (in the wizard's order) and the other keys.
        rebuilt = w.build_document(answers)
        assert sorted(rebuilt["options"]) == sorted(document["options"]) and rebuilt["description"] == "mine"
        assert rebuilt["agent_args"] == ["--model", "opus"]
    elif scenario == "sad":
        answers, notes = w.answers_from_document({"version": 1, "agent": "codex",
                                                  "options": ["--session", "x", "--workspace", "/y"]})
        assert answers["extra"] == [] and len(notes) == 2 and "not allowed" in notes[0]
    else:
        # A local LLM pair is recognized; profiles next to it stay as further options (review finding: they
        # were dropped), and an explicit --tmux stays explicit.
        document = {"version": 1, "agent": "opencode", "options": [
            "--local-config", "/c.json", "--allow-tcp", "10.0.0.2:11434", "--profile", "dns", "--profile", "frontier",
            "--tmux"]}
        answers, _ = w.answers_from_document(document)
        assert answers["local"] == {"config": "/c.json", "target": "10.0.0.2:11434"}
        assert answers["network"] == "default" and answers["extra"] == ["--profile", "dns", "--profile", "frontier"]
        assert answers["tmux"] and answers["tmux_forced"]
        rebuilt = w.build_document(answers)
        assert rebuilt["options"][:4] == ["--local-config", "/c.json", "--allow-tcp", "10.0.0.2:11434"]
        assert w.changes(document, rebuilt) == []


def test_edit_changes_parts_and_shows_the_difference(tmp_path, monkeypatch):
    project = tmp_path / "proj"
    monkeypatch.setenv("SANDBOX_GH", "x")
    path = write_trusted(project, {"version": 1, "agent": "claude", "description": "Created by sandbox-wizard",
                                   "options": ["--profile", "frontier", "--allow-pypi", "--git-identity",
                                               "--git-token-env", "https://github.com=SANDBOX_GH", "--copy", "/a:.b"],
                                   "workspaces": []})
    out = []
    answers = ["4", "n", "development", "",              # network: no LLM server, a profile, no own addresses
               "5", "y", "n", "n", "y",                  # behaviour: no prompts, no display, no tmux, logging
               "6", "-", "", "", "", "",                 # network extras: drop pypi, keep the rest empty
               "7", "", "y", "", "n",                    # git: identity, keep the GitHub token, no own server, no proxy
               "s", "y"]
    assert w.run(prompt=scripted(answers), out=out.append, project=project, mode="edit") == path
    document = json.loads(path.read_text())
    assert document["options"] == ["--profile", "development", "--dangerously-skip-permissions", "--no-tmux",
                                   "--log-dir", str(w.launcher().default_log_dir(project)), "--git-identity",
                                   "--git-token-env", "https://github.com=SANDBOX_GH", "--copy", "/a:.b"]
    text = "\n".join(out)
    assert "  - --profile frontier" in text and "  + --profile development" in text and "  - --allow-pypi" in text
    # Written and trusted: the launcher accepts it as it is.
    args = w.launcher().parse_args(["claude", "--workspace", str(project)])
    assert w.launcher().load_project_config(args)[1] == document


def test_the_start_names_and_the_kept_home_are_asked_and_kept(scenario, tmp_path):
    """The project keys "name" and "keep": asked with the further options and in the edit menu (n); an edit of
    other parts keeps them (they were dropped before), a bad name is asked again."""
    project = tmp_path / "proj"
    if scenario == "happy":
        path = write_trusted(project, {"version": 1, "agent": "codex", "options": ["--dns"]})
        out = []
        assert w.run(prompt=scripted(["n", "web-app", "n", "s", "y"]), out=out.append, project=project,
                     mode="edit") == path
        document = json.loads(path.read_text())
        assert document["name"] == "web-app" and document["keep"] is False
        assert any('name: null -> "web-app"' in line for line in out) and any("keep" in line for line in out)
        assert w.launcher().load_project_config(w.launcher().parse_args(["codex", "--workspace", str(project)]))[1] \
            == document
    elif scenario == "sad":
        answers = {"name": None, "keep_home": None, "agent": "codex"}
        prompts = Prompts(["-bad", "a" * 41, "ok.name", "y"])
        w.ask_start(prompts.p, answers)
        assert answers["name"] == "ok.name" and answers["keep_home"] is None
        assert sum("1-40 letters" in line for line in prompts.lines) == 2
    else:
        # Another part edited: the keys stay as the file had them, "keep": true included.
        path = write_trusted(project, {"version": 1, "agent": "codex", "options": [], "name": "api", "keep": True})
        assert w.run(prompt=scripted(["2", "bwrap", "s", "y"]), out=lambda line: None, project=project,
                     mode="edit") == path
        document = json.loads(path.read_text())
        assert document["name"] == "api" and document["keep"] is True and "--backend" in document["options"]
        answers, _ = w.answers_from_document(document)
        assert dict((key, text) for key, _, text in w.summary(answers))["n"] == "name api, HOME kept"


def test_edit_quit_or_untrusted_writes_nothing(scenario, tmp_path):
    project = tmp_path / "proj"
    path = write_trusted(project, {"version": 1, "agent": "codex", "options": ["--profile", "dns"]})
    before = path.read_text()
    out = []
    if scenario == "happy":
        assert w.run(prompt=scripted(["2", "bwrap", "q"]), out=out.append, project=project, mode="edit") is None
    elif scenario == "sad":
        # The agent changed the file after it was trusted: shown in full, used only after a yes.
        path.write_text(json.dumps({"version": 1, "agent": "codex", "options": ["--profile", "egress-all"]}))
        before = path.read_text()
        assert w.run(prompt=scripted(["n"]), out=out.append, project=project, mode="edit") is None
        assert any("changed since it was trusted" in line for line in out)
        assert any("egress-all" in line for line in out)
    else:
        path.write_text('{"version": 1, "agent": "codex", "options": "--dns"}')
        before = path.read_text()
        # (asked whether to replace it with a new one - r9 slice 1 - and declined: nothing written)
        assert w.run(prompt=scripted(["n"]), out=out.append, project=project, mode="edit") is None
        assert any("options must be a list of strings" in line for line in out)
    assert path.read_text() == before


def test_edit_untrusted_after_yes_trusts_reviewed_content(tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    path = project / ".sandbox-ai.json"
    path.write_text(json.dumps({"version": 1, "agent": "codex", "options": ["--profile", "dns"]}))
    out = []
    assert w.run(prompt=scripted(["y", "s", "y"]), out=out.append, project=project, mode="edit") == path
    assert any("No changes." in line for line in out)
    args = w.launcher().parse_args(["codex", "--workspace", str(project)])
    assert w.launcher().load_project_config(args)[1]["options"] == ["--profile", "dns"]


def test_edit_expert_line_and_agent_arguments(scenario, tmp_path):
    project = tmp_path / "proj"
    path = write_trusted(project, {"version": 1, "agent": "claude", "options": ["--gui", "--allow-github"],
                                   "agent_args": ["--model", "opus"]})
    if scenario == "happy":
        answers = ["0", "--allow-github --mount /x:/mnt/x:ro", "9", "-", "s", "y"]
    elif scenario == "sad":
        # Forbidden, unknown and relative values are refused and asked again.
        answers = ["0", "--session x", "0", "--nonsense", "--log-dir rel", "", "s", "y"]
    else:
        answers = ["9", "--model sonnet --effort high", "s", "y"]
    assert w.run(prompt=scripted(answers), out=lambda line: None, project=project, mode="edit") == path
    document = json.loads(path.read_text())
    if scenario == "happy":
        assert document["options"] == ["--allow-github", "--mount", "/x:/mnt/x:ro", "--no-tmux"] or \
            document["options"] == ["--allow-github", "--mount", "/x:/mnt/x:ro"]
        assert "agent_args" not in document
    elif scenario == "sad":
        assert document["options"] == ["--gui", "--allow-github"]
    else:
        assert document["agent_args"] == ["--model", "sonnet", "--effort", "high"]


def test_new_offers_edit_for_an_existing_configuration(tmp_path):
    project = tmp_path / "proj"
    path = write_trusted(project, {"version": 1, "agent": "codex", "options": []})
    out = []
    assert w.run(prompt=scripted([str(project), "", "1", "claude", "s", "y"]), out=out.append) == path
    assert json.loads(path.read_text())["agent"] == "claude"
    assert any("The options are checked for the new agent" in line for line in out)


def test_cli_edit(scenario, tmp_path, monkeypatch):
    project = tmp_path / "proj"
    calls = []
    monkeypatch.setattr(w, "run", lambda **kwargs: calls.append(kwargs) or project / ".sandbox-ai.json")
    monkeypatch.setattr(w, "enable_line_editing", lambda: False)
    if scenario == "happy":
        assert w.cli(["edit", str(project)]) == 0
    elif scenario == "sad":
        monkeypatch.setattr(w, "run", lambda **kwargs: None)
        assert w.cli(["edit", str(project)]) == 1
        return
    else:
        assert w.cli(["edit", str(project / ".sandbox-ai.json")]) == 0
    assert calls == [{"project": project, "mode": "edit"}]


def test_prompter_edit(scenario):
    if scenario == "happy":
        # In a terminal the current text is put on the line for editing.
        seen = []
        p = w.Prompter(scripted([]), print, prefill=lambda prompt, text: seen.append(text) or text + " --gui")
        assert p.edit("Options", "--dns") == "--dns --gui" and seen == ["--dns"]
    elif scenario == "sad":
        p = w.Prompter(scripted(["-"]), print)
        assert p.edit("Options", "--dns") == ""
    else:
        p = w.Prompter(scripted(["", ""]), print)
        assert p.edit("Options", "--dns") == "--dns" and p.edit("Options", "") == ""


@pytest.fixture
def no_routes(monkeypatch):
    """The host's routes as the launcher sees them for --subnet: one LAN (the test machine's own stay out)."""
    l = w.launcher()
    monkeypatch.setattr(l, "host_routes", lambda files=None: [l.ipaddress.ip_network("192.168.1.0/24")])


def test_ask_subnet(scenario, no_routes):
    """Advanced, default no: the sandbox's own addresses; IPv6 only with Podman; the launcher's checks."""
    if scenario == "happy":
        answers = {"agent": "claude", "backend": "podman"}
        prompts = Prompts(["y", "10.20.0.0/24", "fd20::/64"])
        w.ask_subnet(prompts.p, answers)
        assert answers["subnet"] == ["--subnet", "10.20.0.0/24", "--subnet6", "fd20::/64"]
        answers = {"agent": "claude", "backend": "podman"}
        w.ask_subnet(Prompts([""]).p, answers)  # Enter: the backend's own addresses, nothing written
        assert answers["subnet"] == []
    elif scenario == "sad":  # each refusal is explained and asked again; Enter leaves it out
        answers = {"agent": "claude", "backend": "podman"}
        prompts = Prompts(["y", "192.168.0.0/16", "10.0.0.0/26", "8.8.8.0/24", "10.20.0.100/24", "", "fd20::/48", ""])
        w.ask_subnet(prompts.p, answers)
        assert answers["subnet"] == []
        shown = "\n".join(prompts.lines)
        for message in ("overlaps 192.168.1.0/24", "/8 to /25", "not a private range", "give the network address",
                        "must be /64"):
            assert message in shown, message
    else:  # bwrap: no IPv6 question; an edited file's --subnet6 is dropped with a note, its --subnet kept
        answers = {"agent": "claude", "backend": "bwrap", "subnet": ["--subnet", "10.20.0.0/24", "--subnet6", "fd20::/64"]}
        prompts = Prompts(["", ""])
        w.ask_subnet(prompts.p, answers, editing=True)
        assert answers["subnet"] == ["--subnet", "10.20.0.0/24"]
        assert any("Dropped --subnet6" in line for line in prompts.lines)


def test_subnet_in_new_and_edited_configurations(tmp_path, no_routes):
    project = tmp_path / "proj"
    path = w.run(prompt=scripted([str(project), "", "", "claude", "podman", "n", "default", "y", "10.20.0.0/24", "",
                                  "n", "n", "", "n", "n", "n", "n", "y"]), out=lambda line: None, fetch=fake_fetch({}))
    document = json.loads(path.read_text())
    assert document["options"][:2] == ["--subnet", "10.20.0.0/24"]
    answers, notes = w.answers_from_document(document)
    assert answers["subnet"] == ["--subnet", "10.20.0.0/24"] and notes == [] and "--subnet" not in answers["extra"]
    assert "--subnet 10.20.0.0/24" in dict((key, text) for key, _, text in w.summary(answers))["4"]
    # Offline: the addresses go with the network.
    out = []
    assert w.run(prompt=scripted(["4", "n", "offline", "s", "y"]), out=out.append, project=project,
                 mode="edit") == path
    assert "--subnet" not in json.loads(path.read_text())["options"]
    assert any("Dropped --subnet/--subnet6" in line for line in out)
    # Switching to bwrap drops only --subnet6.
    answers = {"agent": "claude", "backend": "podman", "local": None, "network_extra": [],
               "subnet": ["--subnet", "10.20.0.0/24", "--subnet6", "fd20::/64"]}
    w.edit_part(Prompts(["bwrap"]).p, "2", answers, project, fake_fetch({}), [])
    assert answers["subnet"] == ["--subnet", "10.20.0.0/24"]


def registered(monkeypatch, models):
    """Endpoints in sandbox-ai llm's store; listing their models answers MODELS without a server."""
    module = w.llm()
    module.save_store({"version": 1, "endpoints": {
        "gpu": {"kind": "vllm", "url": "http://10.0.0.5:8000", "models": ["listed-earlier"]},
        # (gw: no Anthropic API, and no API translation either: Claude Code cannot use it)
        "gw": {"kind": "openai-compatible", "url": "https://gw.example.org", "model": "gpt-oss-20b",
               "translate": "never"}}})
    monkeypatch.setattr(module, "endpoint_models", lambda endpoint: models(endpoint))
    return module


def test_run_with_a_registered_llm_server(tmp_path, monkeypatch):
    registered(monkeypatch, lambda endpoint: [{"name": "a-model", "size": None, "loaded": True, "details": ""},
                                              {"name": "b-model", "size": None, "loaded": False, "details": ""}])
    project, out = tmp_path / "p", []
    # Claude: only the server with the Anthropic API (vLLM) is offered; model 2, nothing but this server.
    path = w.run(prompt=scripted([str(project), "", "", "claude", "podman", "y", "", "2", "", "n", "n", "n", "", "n", "n",
                                  "n", "n", "y"]), out=out.append, fetch=fake_fetch({}))
    document = json.loads(path.read_text())
    assert document["options"] == ["--llm", "gpu:b-model", "--no-provider-defaults"]
    listed = [line.split() for line in out if line.startswith("  1  ") or line.startswith("  2  ")]
    assert ["1", "gpu", "vllm", "http://10.0.0.5:8000"] in listed and not any("gw" in row for row in listed)
    assert not any("would refuse" in line for line in out)
    answers, notes = w.answers_from_document(document)
    assert answers["llm"] == "gpu:b-model" and answers["llm_only"] and notes == []
    assert w.build_document(answers)["options"] == document["options"]
    assert dict((key, text) for key, _, text in w.summary(answers))["4"] == "LLM server gpu:b-model, nothing else"


def test_registered_llm_server_offline_listing_and_agent_change(tmp_path, monkeypatch):
    def unreachable(endpoint):
        raise ValueError("http://10.0.0.5:8000/v1/models: timed out")
    registered(monkeypatch, unreachable)
    prompts = Prompts(["y", "1", "my-own:7b", "n", "n"])  # the last: no own sandbox addresses (--subnet)
    answers = {"agent": "codex", "network": "default", "local": None, "backend": "podman"}
    w.ask_network(prompts.p, answers, tmp_path, fake_fetch({}))
    # The server does not answer: the models it listed last time are offered, a name can be typed.
    assert any("timed out" in line for line in prompts.lines) and any("listed-earlier" in l for l in prompts.lines)
    assert answers["llm"] == "gpu:my-own:7b" and answers["llm_only"] is False
    answers = {"agent": "codex", "network": "default", "local": None, "llm": "gw:gpt-oss-20b", "llm_only": True}
    w.edit_part(Prompts(["claude"]).p, "1", answers, tmp_path, None, [])
    assert answers["llm"] is None and answers["agent"] == "claude"  # gw has no Anthropic API
    document = {"agent": "codex", "options": ["--no-provider-defaults", "--allow-pypi"]}
    answers, _ = w.answers_from_document(document)
    assert answers["llm"] is None and answers["extra"][:1] == ["--no-provider-defaults"]


def test_cli_models_of_a_registered_server(monkeypatch, capsys):
    registered(monkeypatch, lambda endpoint: [{"name": f"{endpoint['name']}-m", "size": 2 ** 30, "loaded": True,
                                               "details": ""}])
    assert w.cli(["models", "--llm", "gpu"]) == 0
    assert capsys.readouterr().out.splitlines()[1].split()[:2] == ["1", "gpu-m"]
    with pytest.raises(SystemExit):
        w.cli(["models", "--kind", "ollama"])


def test_cli_models_of_a_url_with_the_ca_a_registered_server_keeps(monkeypatch, capsys):
    """Review 5 M7: the web's Test connection of an edited server with a CA of its own: --ca-of NAME tests the URL
    in the form with the CA stored for NAME (the form cannot send the file again); a server without one says so."""
    module = registered(monkeypatch, lambda endpoint: [])
    module.save_store({"version": 1, "endpoints": {
        "lan": {"kind": "openai-compatible", "url": "https://lan.example.org", "ca": "lan.pem"},
        "gpu": {"kind": "vllm", "url": "http://10.0.0.5:8000"}}})
    seen = []
    monkeypatch.setattr(module, "ca_text", lambda endpoint: "PEM of " + endpoint["name"] if endpoint.get("ca") else None)
    monkeypatch.setattr(module, "discover_url", lambda kind, url, **kw: seen.append((kind, url, kw["ca"], kw["ca_text"])) or [])
    assert w.cli(["models", "--kind", "openai-compatible", "--url", "https://lan2.example.org", "--ca-of", "lan",
                  "--json"]) == 0
    assert seen == [("openai-compatible", "https://lan2.example.org", None, "PEM of lan")]
    with pytest.raises(ValueError, match="gpu has no CA of its own"):
        w.cli(["models", "--kind", "vllm", "--url", "https://x.example.org", "--ca-of", "gpu"])
    with pytest.raises(SystemExit):
        w.cli(["models", "--kind", "vllm", "--url", "https://x.example.org", "--ca-of", "lan", "--ca", "/x.pem"])
    capsys.readouterr()


def recorded(answers, asked):
    """scripted(), keeping every question in ASKED."""
    prompt = scripted(answers)

    def ask(text):
        asked.append(text)
        return prompt(text)
    return ask


def test_mode_first_and_the_questions_respect_it(tmp_path):
    """The security mode is the first question; high offers only the networks it allows and no further hosts,
    paranoid also skips the permission and display questions and refuses a writable mount."""
    project, asked, out = tmp_path / "high", [], []
    path = w.run(prompt=recorded([str(project), "high", "", "claude", "podman", "frontier", "default", "", "n", "",
                                  "", "n", "n", "n", "y"], asked), out=out.append, fetch=fake_fetch({}))
    document = json.loads(path.read_text())
    assert document["mode"] == "high" and document["options"] == []
    assert asked[1].startswith("Security mode (open/lax/low/medium/high/paranoid) [medium]")
    assert any(q.startswith("Network (default/offline)") for q in asked)
    assert any("Please choose one of: default, offline" in line for line in out)
    assert any("opens nothing beyond the agent's provider" in line for line in out)
    assert not any("Allow further network destinations" in q for q in asked)
    assert any("without permission prompts" in q for q in asked)  # high keeps -D
    project, asked, out = tmp_path / "paranoid", [], []
    path = w.run(prompt=recorded([str(project), "paranoid", "", "claude", "podman", "default", "", "", "n", "n", "y",
                                  "n", f"{tmp_path}:/mnt/x:rw", "", "", "", "", "", "", "y"], asked),
                 out=out.append, fetch=fake_fetch({}))
    document = json.loads(path.read_text())
    assert document["mode"] == "paranoid" and "--workspace-ro" not in document["options"]
    assert not any("permission prompts" in q or "Virtual display" in q or "--workspace-ro" in q for q in asked)
    assert any("keeps the agent's permission prompts" in line for line in out)
    assert any("mounts the workspaces read-only" in line for line in out)
    assert any("widens the security mode paranoid" in line for line in out)


def test_mode_enter_inherits_and_the_floor(tmp_path, monkeypatch):
    project = tmp_path / "p"
    path = w.run(prompt=scripted([str(project), "", "", "claude", "podman", "n", "", "", "n", "n", "", "n", "n", "n",
                                  "n", "y"]), out=lambda line: None, fetch=fake_fetch({}))
    assert "mode" not in json.loads(path.read_text())  # Enter: the inherited mode, nothing written
    monkeypatch.setattr(w.launcher(), "load_policy", lambda path=None: {"version": 1, "min_mode": "high"})
    asked = []
    path.unlink()
    w.run(prompt=recorded([str(project), "", "", "claude", "podman", "", "", "n", "", "", "n", "n", "n", "y"], asked),
          out=lambda line: None, fetch=fake_fetch({}))
    assert asked[1].startswith("Security mode (high/paranoid) [high]")
    assert "mode" not in json.loads(path.read_text())


def test_edit_the_mode(tmp_path):
    project = tmp_path / "p"
    path = write_trusted(project, {"version": 1, "agent": "claude", "options": ["--allow-pypi"], "workspaces": []})
    out = []
    assert w.run(prompt=scripted(["m", "high", "s", "y"]), out=out.append, project=project, mode="edit") == path
    assert json.loads(path.read_text())["mode"] == "high"
    assert any("would refuse" in line and "--allow-pypi widens the security mode high" in line for line in out)
    assert any("Security mode" in line and "medium (inherited)" in line for line in out)
    # The expert line keeps the mode.
    assert w.run(prompt=scripted(["0", "--offline", "s", "y"]), out=out.append, project=project, mode="edit") == path
    assert json.loads(path.read_text())["mode"] == "high"


def test_trust_show_json_trusts_nothing_and_digest_trusts_only_what_was_reviewed(tmp_path, capsys):
    """trust --show --json: {path, digest, document} of the file as it is, nothing trusted; trust --digest SHA256:
    trusted only while the file is exactly what was reviewed (a changed file, a malformed digest: refused)."""
    import hashlib
    (tmp_path / "proj").mkdir()
    path = tmp_path / "proj" / ".sandbox-ai.json"
    text = json.dumps({"version": 1, "agent": "codex", "options": ["--dns"]})
    path.write_text(text)
    assert w.cli(["trust", str(path), "--show", "--json"]) == 0
    shown = json.loads(capsys.readouterr().out)
    digest = hashlib.sha256(text.encode()).hexdigest()
    assert shown["path"] == str(path) and shown["digest"] == digest and shown["document"]["options"] == ["--dns"]
    assert shown["trusted"] is False and shown["problem"] is None
    assert str(path) not in w.launcher().trusted_configs(), "--show trusts nothing"
    # The file changed after the review: the digest of the review does not fit, nothing is trusted.
    path.write_text(json.dumps({"version": 1, "agent": "codex", "options": ["--egress-all-allow"]}))
    assert w.cli(["trust", str(path), "--digest", digest]) == 1
    assert "not what was reviewed" in capsys.readouterr().out
    assert str(path) not in w.launcher().trusted_configs()
    for bad in ("x" * 64, digest[:10], digest.upper()):
        assert w.cli(["trust", str(path), "--digest", bad]) == 2
        assert str(path) not in w.launcher().trusted_configs()
    # As reviewed: trusted without a question, with exactly that digest; the launcher accepts it.
    path.write_text(text)
    assert w.cli(["trust", str(path), "--digest", digest]) == 0
    assert w.launcher().trusted_configs()[str(path)] == digest
    launcher = w.launcher()
    assert launcher.load_project_config(launcher.parse_args(["codex", "--workspace", str(tmp_path / "proj")]))[0] == path
    capsys.readouterr()
    assert w.cli(["trust", str(path), "--show", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["trusted"] is True


def test_trust_digest_refuses_hidden_characters_and_list_names_the_state(tmp_path, capsys):
    import hashlib
    path = tmp_path / ".sandbox-ai.json"
    data = '{"version": 1, "agent": "codex", "description": "\u202eharmless"}'.encode()
    path.write_bytes(data)
    assert w.cli(["trust", str(path), "--show", "--json"]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown["problem"] and "control or invisible" in shown["problem"]
    assert w.cli(["trust", str(path), "--digest", hashlib.sha256(data).hexdigest()]) == 1
    assert str(path) not in w.launcher().trusted_configs()
    good, gone = tmp_path / "a.json", tmp_path / "b.json"
    good.write_text("{}")
    gone.write_text("{}")
    w.launcher().trust_config(good)
    w.launcher().trust_config(gone)
    gone.unlink()
    changed = tmp_path / "c.json"
    changed.write_text("{}")
    w.launcher().trust_config(changed)
    changed.write_text('{"x": 1}')
    capsys.readouterr()
    assert w.cli(["trust", "--list", "--json"]) == 0
    listed = {e["path"]: e["state"] for e in json.loads(capsys.readouterr().out)}
    assert listed == {str(good): "trusted", str(gone): "missing", str(changed): "changed"}
    with pytest.raises(SystemExit):
        w.cli(["trust", str(good), "--list"])
    with pytest.raises(SystemExit):
        w.cli(["trust", str(good), "--show", "--digest", "0" * 64])


def test_trust_show_json_says_why_on_errors(tmp_path, capsys):
    """trust --show --json of a file that cannot be read: the same object with "error" (and "problem") set, digest
    and document null, exit status 1, so a front end never mistakes it for a reviewable file."""
    missing = tmp_path / "gone.json"
    assert w.cli(["trust", str(missing), "--show", "--json"]) == 1
    shown = json.loads(capsys.readouterr().out)
    assert shown["path"] == str(missing) and shown["digest"] is None and shown["document"] is None
    assert shown["trusted"] is False and shown["error"] and shown["problem"] == shown["error"]
    (tmp_path / "real.json").write_text("{}")
    (tmp_path / "link.json").symlink_to(tmp_path / "real.json")
    assert w.cli(["trust", str(tmp_path / "link.json"), "--show", "--json"]) == 1
    assert "symlink" in json.loads(capsys.readouterr().out)["error"]
    with pytest.raises(OSError):  # without --json the error goes the usual way (sandbox-wizard: ... on stderr)
        w.cli(["trust", str(missing), "--show"])


@pytest.mark.parametrize("store", [["a", "b"], "text", 5, None])
def test_trust_list_tolerates_a_damaged_trusted_list(store, tmp_path, capsys):
    """A trusted list that holds no JSON object: --list says so on stderr and lists nothing; --show still works."""
    w.launcher().config_store().parent.mkdir(parents=True, exist_ok=True)
    w.launcher().config_store().write_text(json.dumps(store))
    assert w.cli(["trust", "--list", "--json"]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out) == [] and "damaged" in captured.err
    assert w.cli(["trust", "--list"]) == 0 and "No trusted project configurations" in capsys.readouterr().out
    (tmp_path / "p.json").write_text("{}")
    assert w.cli(["trust", str(tmp_path / "p.json"), "--show", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["trusted"] is False


def test_trust_list_skips_damaged_entries(tmp_path, capsys):
    good = tmp_path / "a.json"
    good.write_text("{}")
    w.launcher().trust_config(good)
    store = json.loads(w.launcher().config_store().read_text())
    store.update({"/x/bad.json": 5, "/x/worse.json": ["d"], "/x/short.json": "abc"})
    w.launcher().config_store().write_text(json.dumps(store))
    capsys.readouterr()
    assert w.cli(["trust", "--list", "--json"]) == 0
    captured = capsys.readouterr()
    assert [e["path"] for e in json.loads(captured.out)] == [str(good)]
    assert captured.err.count("skipped a damaged entry") == 3


def test_trust_refuses_what_every_start_would_refuse(tmp_path):
    """Review 5 (correctness L4): `{}`, `{"version": 1}` and a file with an option the launcher does not know were
    trusted without a word ("problem": null), and the next start failed. The launcher's checks come first now."""
    for text, why in (("{}", "expected version 1"), ('{"version": 1}', "agent must be"),
                      ('{"version": 1, "agent": "claude", "options": ["--bogus-option"]}', "do not parse"),
                      ('{"version": 1, "agent": "claude", "options": ["--mode", "lax"]}', "not allowed")):
        path = tmp_path / ".sandbox-ai.json"
        path.write_text(text)
        out = []
        assert w.trust(str(path), yes=True, out=out.append) == 1 and why in out[0], (text, out)
        assert not w.launcher().is_trusted_config(path) if hasattr(w.launcher(), "is_trusted_config") else True
        shown = []
        w.show(str(path), as_json=True, out=shown.append)
        assert why in json.loads(shown[0])["problem"]
    path.write_text('{"version": 1, "agent": "claude", "options": ["--allow-pypi"]}')
    assert w.trust(str(path), yes=True, out=[].append) == 0


def test_wizard_errors_name_sandbox_ai_wizard_and_models_usage(tmp_path):
    """Review 6 L6: `sandbox-ai wizard models` errors said sandbox-wizard:, and --url without --kind printed the usage
    of the whole wizard instead of that of `wizard models`."""
    env = {**os.environ, "XDG_CONFIG_HOME": str(tmp_path / "cfg"), "XDG_STATE_HOME": str(tmp_path / "state"),
           "XDG_DATA_HOME": str(tmp_path / "data"), "HOME": str(tmp_path / "home")}
    result = subprocess.run([sys.executable, str(ROOT / "sandbox/wizard.py"), "models", "--kind", "ollama", "--url",
                             "https://127.0.0.1:9", "--ca-of", "nope"], capture_output=True, text=True, env=env, timeout=60)
    assert result.returncode == 1 and "sandbox-wizard" not in result.stderr
    assert result.stderr.startswith("sandbox-ai wizard: "), result.stderr
    result = subprocess.run([sys.executable, str(ROOT / "sandbox/wizard.py"), "models", "--url", "http://127.0.0.1:9"],
                            capture_output=True, text=True, env=env, timeout=60)
    assert result.returncode == 2 and "usage: sandbox-ai wizard models" in result.stderr
    assert "--url needs --kind" in result.stderr


def test_trust_of_a_broken_project_file_offers_to_edit_it_in_place(scenario, tmp_path, monkeypatch):
    # Dead-end round R11: a start offers "look at it and trust it" for a project file that is not trusted; when that
    # file is broken (no JSON, no version), trust refused with "not trusted, fix it first" - a dead end on the start's
    # own terminal (CLI, the app's and the web's start terminals alike). It now offers the wizard's edit right there.
    project = tmp_path / "proj"
    project.mkdir()
    path = project / ".sandbox-ai.json"
    path.write_text({"happy": '{"options": ["--offline",', "sad": '{"options": ["--offline",',
                     "edge": '{"agent": "codex"}'}[scenario])
    asked = []

    def offered(what, command, **kwargs):
        asked.append((what, list(command)))
        return None if scenario == "sad" else 0  # (sad: declined - the refusal stands)
    monkeypatch.setattr(w.launcher().FIXES, "next_offered", offered)
    shown = []
    result = w.trust(path, out=shown.append)
    assert asked == [("edit it", ["sandbox-ai", "wizard", "edit", str(path)])]
    assert any("fix it first" in line or "not valid" in line for line in shown)
    assert result == (1 if scenario == "sad" else 0)
    # (a file reviewed elsewhere - the web's --digest - is never edited on the way: nobody to ask)
    asked.clear()
    assert w.trust(path, out=shown.append, digest="0" * 64) == 1 and asked == []

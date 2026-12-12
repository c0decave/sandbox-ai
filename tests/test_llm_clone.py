"""LLM servers cloned (user 2026-12-11: "LLM-Server, vorhandene Einträge klonen als Feature"): `sandbox-ai llm clone
SOURCE NEW` copies an entry under a new name - kind, URL, key secret (by name: the key itself stays one secret),
headers, VPN, model, flags, the parameters - with a copy of its own CA; a clone is yours (not managed from the host
that shared the source); the new name must be free; --api-key-secret and --model change the copy."""
import json

import pytest

from test_llm import llm, run  # noqa: F401  (the store isolated per test: test_llm's autouse fixture)
from test_llm import isolated  # noqa: F401

PEM = None


def store():
    return llm.load_store()["endpoints"]


def test_a_clone_copies_the_entry_under_the_new_name():
    assert run("add", "melious-1", "--kind", "openai-compatible", "--url", "https://api.example.org/v1",
               "--api-key-secret", "MELIOUS_KEY_1", "--model", "glm-5", "--param", "temperature=0.3")[0] == 0
    status, out = run("clone", "melious-1", "melious-2", "--api-key-secret", "MELIOUS_KEY_2")
    assert status == 0, out
    one, two = store()["melious-1"], store()["melious-2"]
    assert two["api_key_secret"] == "MELIOUS_KEY_2" and one["api_key_secret"] == "MELIOUS_KEY_1"
    assert {k: v for k, v in two.items() if k != "api_key_secret"} == {k: v for k, v in one.items()
                                                                       if k != "api_key_secret"}
    assert "melious-2" in out and "melious-1" in out
    status, out = run("clone", "melious-1", "melious-3", "--model", "glm-5.3")
    assert status == 0 and store()["melious-3"]["model"] == "glm-5.3"
    assert store()["melious-3"]["api_key_secret"] == "MELIOUS_KEY_1"
    assert "same key" in out  # (said: both use one secret; a key of its own with --api-key-secret)


def test_a_clone_never_overwrites_and_needs_a_source_and_a_valid_name():
    run("add", "a", "--kind", "ollama", "--url", "http://127.0.0.1:11434")
    run("add", "b", "--kind", "ollama", "--url", "http://127.0.0.1:11435")
    before = json.dumps(store(), sort_keys=True)
    assert run("clone", "a", "b")[0] == 1
    assert run("clone", "missing", "c")[0] == 1
    assert run("clone", "a", "bad name!")[0] == 1
    assert run("clone", "a", "c", "--api-key-secret", "not a secret")[0] == 1
    assert json.dumps(store(), sort_keys=True) == before


def test_a_clone_of_a_shared_entry_is_your_own_and_its_ca_is_copied():
    run("add", "src", "--kind", "ollama", "--url", "http://127.0.0.1:11434")
    data = llm.load_store()
    data["endpoints"]["src"]["shared_from"] = "workstation"
    llm.ca_dir().mkdir(parents=True, exist_ok=True)
    llm.write_private(llm.ca_dir() / "src.pem", b"-----BEGIN CERTIFICATE-----\nx\n-----END CERTIFICATE-----\n")
    data["endpoints"]["src"]["ca"] = "src.pem"
    llm.save_store(data)
    status, out = run("clone", "src", "mine")
    assert status == 0, out
    assert "shared_from" not in store()["mine"] and store()["mine"]["ca"] == "mine.pem"
    assert (llm.ca_dir() / "mine.pem").read_bytes() == (llm.ca_dir() / "src.pem").read_bytes()
    run("remove", "src")
    assert (llm.ca_dir() / "mine.pem").exists()  # (the clone's own copy)

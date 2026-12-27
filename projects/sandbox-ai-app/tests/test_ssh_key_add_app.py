"""ssh_key_add: a key made here (ssh-keygen, ed25519, no passphrase) or a key file becomes the one-line secret value
(the base64 of its file, as sandbox/ssh_mcp.key_text reads it); a key with a passphrase is refused - PEM's headers and
OpenSSH's own format, whose cipher is named in the file."""
import base64
import shutil
import subprocess

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import ssh_key_add  # noqa: E402

KEYGEN = shutil.which("ssh-keygen")


@pytest.mark.skipif(not KEYGEN, reason="ssh-keygen is not installed")
def test_a_new_key_is_one_line_of_base64_and_a_key_with_a_passphrase_is_refused(tmp_path):
    path, public = ssh_key_add.generate(str(tmp_path))
    assert public.startswith("ssh-ed25519 ") and public.endswith(" sandbox-ai")
    value = ssh_key_add.key_value(path)
    assert "\n" not in value and b"OPENSSH PRIVATE KEY" in base64.b64decode(value)
    locked = tmp_path / "locked"
    subprocess.run([KEYGEN, "-q", "-t", "ed25519", "-N", "fake-passphrase", "-f", str(locked)], check=True,
                   stdin=subprocess.DEVNULL)
    with pytest.raises(ValueError, match="passphrase"):
        ssh_key_add.key_value(str(locked))


def test_what_is_no_private_key_is_refused(tmp_path):
    other = tmp_path / "notes.txt"
    other.write_text("hello\n")
    with pytest.raises(ValueError, match="no private key"):
        ssh_key_add.key_value(str(other))
    with pytest.raises(ValueError, match="cannot be read"):
        ssh_key_add.key_value(str(tmp_path / "missing"))
    with pytest.raises(ValueError):
        ssh_key_add.checked_targets("a b")
    assert ssh_key_add.checked_targets(" u@h.example.org , 10.0.0.5:2222 ") == "u@h.example.org,10.0.0.5:2222"

"""The sandbox-ai defaults of another host, behind the names the Settings dialog reads this machine's with
(sandbox_defaults, save_sandbox_default, sandbox_defaults_file and what reads them): `sandbox-ai defaults show --json`,
`defaults set KEY JSON` and `defaults unset KEY` on the host (sandbox-ai hosts run) - that host checks each value
itself. Everything else is the app's own backend."""
import json
import types
from pathlib import PurePosixPath

# The backend's readers of the defaults file: asked of a host's defaults they answer for that host.
READERS = ("muted_safeguards", "keep_at_stop", "fix_questions", "tls_debug_here", "redact_activity_here",
           "hide_secrets_here")


def load(sai, host):
    """(values, path, problem) of HOST's defaults (in a thread): `sandbox-ai defaults show --json` there. Not
    reached, an older sandbox-ai: the problem, nothing editable."""
    try:
        data = sai.host_json(host, "defaults", "show", "--json", timeout=60)
        if not isinstance(data, dict) or not isinstance(data.get("values"), dict):
            raise ValueError("sandbox-ai defaults show --json: not the defaults")
        return dict(data["values"]), str(data.get("path") or "defaults.json"), None
    except Exception as exc:  # noqa: BLE001 - said in the dialog
        return {}, "defaults.json", f"{host}: {exc}"


def send(sai, host, key, value):
    """KEY of HOST's defaults set to VALUE, or removed for None (in a thread). ValueError: that host's refusal."""
    words = ("defaults", "unset", key) if value is None else ("defaults", "set", key, json.dumps(value))
    status, out, err = sai.host_run(host, *words, timeout=60)
    if status != 0:
        raise ValueError((err or out).strip()[-500:] or f"exit status {status}")


class DefaultsOn:
    """LOADED: load()'s answer. A value saved counts at once and is sent in the background, one after another
    (SENDER(key, value, done(error)): the dialog's); a refusal takes it back and is said through REFUSED(key, error)."""

    def __init__(self, sai, host, loaded, sender=None, refused=None):
        self.app, self.host = sai, host
        self.values, self.path, self.problem = dict(loaded[0]), loaded[1], loaded[2]
        self.sender, self.refused, self.waiting, self.sending = sender, refused, [], False

    def __getattr__(self, name):
        found = getattr(type(self.app), name, None) if name in READERS else None
        if isinstance(found, types.FunctionType):
            return types.MethodType(found, self)
        return getattr(self.app, name)

    def sandbox_defaults(self):
        return dict(self.values), self.problem

    def sandbox_defaults_file(self):
        return PurePosixPath(self.path)

    def save_sandbox_default(self, key, value):
        missing = object()
        before = self.values.get(key, missing)
        if value is None:
            self.values.pop(key, None)
        else:
            self.values[key] = value
        self.waiting.append((key, value, before, missing))
        self.send_next()

    def send_next(self):
        if self.sending or not self.waiting:
            return
        key, value, before, missing = self.waiting.pop(0)
        self.sending = True

        def done(error):
            self.sending = False
            if error is not None:
                if not any(entry[0] == key for entry in self.waiting):  # (a later value of it is on its way)
                    if before is missing:
                        self.values.pop(key, None)
                    else:
                        self.values[key] = before
                if self.refused:
                    self.refused(key, error)
            self.send_next()

        if self.sender is None:  # (no dialog: sent here, in the caller's thread)
            try:
                send(self.app, self.host, key, value)
            except ValueError as exc:
                done(exc)
                raise
            done(None)
            return
        self.sender(key, value, done)

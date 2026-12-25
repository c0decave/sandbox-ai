"""The URL guard's embedded URLs: an identifier URI is a constant that names something (a protocol, a namespace, a
licence) and is never fetched - OpenID 2.0's namespace and identifier_select, the AX/SREG/PAPE namespaces, Launchpad's
openid-teams namespace, a Creative Commons licence, an SPDX licence, an XML namespace of the W3C. A login at
login.ubuntu.com/+openid and a Launchpad form were asked about as "a URL to specs.openid.net, a host this run may not
reach" (review D 2026-12-20, D7). Exempt: the exact constant as the whole value of a parameter (or a quoted value of a
body), nothing else - any added path, query, fragment or text is a finding as before, and another URL to the same host
beside it is still found."""
import importlib.util
from pathlib import Path
import urllib.parse

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_runtime_identifier_uris", ROOT / "sandbox/runtime.py")
rt = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rt)
FORM = "application/x-www-form-urlencoded"


def findings(body, kind=FORM, target="/+openid"):
    found = rt.embedded_urls(target, [("Content-Type", kind)], body, kind, judge=lambda item: True)
    return [(item["host"], item["url"]) for item in found if item["matters"]]


def form(**fields):
    return urllib.parse.urlencode(fields).encode()


def test_the_ubuntu_sso_openid_login_carries_no_finding():
    body = form(**{"openid.ns": "http://specs.openid.net/auth/2.0", "openid.mode": "checkid_setup",
                   "openid.claimed_id": "http://specs.openid.net/auth/2.0/identifier_select",
                   "openid.identity": "http://specs.openid.net/auth/2.0/identifier_select",
                   "openid.ns.sreg": "http://openid.net/extensions/sreg/1.1", "openid.ns.ax": "http://openid.net/srv/ax/1.0",
                   "openid.ns.pape": "http://specs.openid.net/extensions/pape/1.0",
                   "openid.ns.lp": "http://ns.launchpad.net/2007/openid-teams",
                   "openid.ax.type.email": "http://axschema.org/contact/email",
                   "field.license": "https://creativecommons.org/licenses/by-sa/4.0/",
                   "field.licence2": "https://spdx.org/licenses/MIT.html"})
    assert findings(body) == []


def test_the_review_d_proof_body_carries_no_finding():
    body = (b"openid.ns=http%3A%2F%2Fspecs.openid.net%2Fauth%2F2.0&openid.mode=checkid_setup"
            b"&openid.claimed_id=http%3A%2F%2Fspecs.openid.net%2Fauth%2F2.0%2Fidentifier_select"
            b"&field.license=https%3A%2F%2Fcreativecommons.org%2Flicenses%2Fby-sa%2F4.0%2F")
    assert findings(body) == []


def test_xml_namespaces_in_a_body_are_no_finding():
    body = (b'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink">'
            b'<rect/></svg>')
    assert findings(body, "image/svg+xml", "/upload") == []
    body = b'{"license": "https://spdx.org/licenses/Apache-2.0.html", "$schema": "x"}'
    assert findings(body, "application/json", "/api") == []


@pytest.mark.parametrize("value", [
    "http://specs.openid.net/auth/2.0/evil",                        # a path added
    "http://specs.openid.net/auth/2.0?u=secret",                    # a query added
    "http://specs.openid.net/auth/2.0#x",                           # a fragment added
    "http://specs.openid.net/auth/2.0 http://specs.openid.net/x",   # more text in the value
    "https://creativecommons.org/licenses/by-sa/4.0/legalcode?x=1",
    "https://creativecommons.org/licenses/by-sa/4.0/../../x",
    "https://spdx.org/licenses/" + "A" * 80,
    "https://spdx.org/licenses/MIT.html?leak=1",
    "http://www.w3.org/2000/svg/../../exfil",
    "https://specs.openid.net.evil.example/auth/2.0",              # another host that begins alike
])
def test_anything_beyond_the_exact_constant_is_still_a_finding(value):
    assert findings(form(**{"openid.ns": value})) != []


def test_the_constant_does_not_hide_another_url_to_the_same_host():
    body = b'{"ns": "http://specs.openid.net/auth/2.0", "x": "see http://specs.openid.net/fetch?d=secret now"}'
    assert ("specs.openid.net", "http://specs.openid.net/fetch?d=secret") in findings(body, "application/json", "/a")
    body = form(**{"a": "http://www.w3.org/2000/svg", "b": "http://www.w3.org/x?leak=1"})
    assert ("www.w3.org", "http://www.w3.org/x?leak=1") in findings(body)


def test_a_constant_in_base64_or_in_the_path_is_judged_as_before():
    import base64
    hidden = base64.b64encode(b"http://specs.openid.net/auth/2.0").decode()
    assert findings(form(blob=hidden)) != []
    assert findings(b"", FORM, "/http://specs.openid.net/auth/2.0") != []


@pytest.mark.parametrize("value", [
    "https://spdx.org/licenses/c2VjcmV0LXRva2VuLWZyb20tdGhlLWFnZW50.html",  # 34 characters of the agent's own
    "https://spdx.org/licenses/QWxsIHlvdXIgYmFzZQ",
    "https://spdx.org/licenses/GPL-2.0+",                                   # (no "+": ids of the shipped list only)
    "https://spdx.org/licenses/MIT-secret.html",
    "https://spdx.org/licenses/mit.html",                                   # (an id is as SPDX writes it)
])
def test_an_spdx_url_of_no_shipped_licence_is_a_finding(value):
    """Review round 2 (R2 #6): spdx.org/licenses/ took any 48 characters of [A-Za-z0-9.+-] - a channel out of the
    sandbox for what the agent chose, one parameter at a time. Only the ids of EMBED_SPDX_LICENSES are exempt."""
    assert findings(form(**{"field.licence": value})) != []


@pytest.mark.parametrize("licence", ["MIT", "Apache-2.0", "GPL-3.0-or-later", "BSD-3-Clause", "CC0-1.0", "MPL-2.0"])
@pytest.mark.parametrize("ending", ["", ".html", ".json"])
def test_the_common_spdx_licences_stay_exempt(licence, ending):
    assert licence in rt.EMBED_SPDX_LICENSES
    assert findings(form(**{"field.licence": f"https://spdx.org/licenses/{licence}{ending}"})) == []


def test_every_shipped_spdx_id_is_short_and_has_no_plus():
    assert all(len(licence) <= 20 and "+" not in licence for licence in rt.EMBED_SPDX_LICENSES)

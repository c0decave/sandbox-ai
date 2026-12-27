"""The package guard's reading of names, versions, ranges and paths for every ecosystem (review O1, O6, O7, O14, O15,
O16 of 2026-12-25, and the ecosystems of 0.2.87: RubyGems, NuGet, Maven, Packagist). Units of the proxy's part
(runtime_21_package_guard.py); the same code is the host's (`sandbox-ai packages check`).

The URLs real clients send are not written here by hand: tests/test_package_guard_clients.py reads them from
recordings."""
from pathlib import Path
import json
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_proxy as tp  # noqa: E402

rt = tp.rt


def test_the_ecosystems():
    assert rt.PACKAGE_ECOSYSTEMS == ("npm", "pypi", "crates", "go", "rubygems", "nuget", "maven", "packagist")
    # (every registry host and mirror names an ecosystem of them)
    assert set(rt.PACKAGE_REGISTRIES.values()) == set(rt.PACKAGE_ECOSYSTEMS)
    assert set(rt.PACKAGE_MIRRORS.values()) <= set(rt.PACKAGE_ECOSYSTEMS)


# --- names and versions ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("ecosystem, given, name", [
    ("rubygems", "Rails", "rails"), ("rubygems", "net-http", "net-http"),
    ("nuget", "Newtonsoft.Json", "newtonsoft.json"),
    ("maven", "org.apache.logging.log4j:log4j-core", "org.apache.logging.log4j:log4j-core"),
    ("packagist", "Monolog/Monolog", "monolog/monolog"),
    ("go", "github.com/" + "x" * 300 + "/y", "github.com/" + "x" * 300 + "/y"),  # O14: a Go path may be long
])
def test_names_of_the_new_ecosystems(ecosystem, given, name):
    assert rt.package_name(ecosystem, given) == name


@pytest.mark.parametrize("ecosystem, given", [
    ("maven", "log4j-core"), ("maven", "a:b:c"), ("packagist", "monolog"), ("packagist", "a/b/c"),
    ("nuget", "a/b"), ("rubygems", "a/b"), ("npm", "x" * 215), ("go", "x" * 1025),
])
def test_what_is_no_name(ecosystem, given):
    assert rt.package_name(ecosystem, given) is None


@pytest.mark.parametrize("ecosystem, given, version", [
    ("nuget", "1.0.0.0", "1.0.0"), ("nuget", "01.02.003", "1.2.3"), ("nuget", "1.0", "1.0.0"),
    ("nuget", "1.2.3-Beta+build5", "1.2.3-beta"), ("nuget", "1.2.3.4", "1.2.3.4"),
    ("packagist", "v1.2.3", "1.2.3"), ("packagist", "V2.0.0-RC1", "2.0.0-rc1"), ("packagist", "dev-main", "dev-main"),
    ("maven", "1.0-SNAPSHOT", "1.0-SNAPSHOT"), ("rubygems", "1.2.3", "1.2.3"),
])
def test_versions_of_the_new_ecosystems(ecosystem, given, version):
    assert rt.package_version(ecosystem, given) == version


@pytest.mark.parametrize("text, spec", [
    ("rubygems:rails@7.1.0", ("rubygems", "rails", "7.1.0")),
    ("nuget:Newtonsoft.Json@13.0.1", ("nuget", "newtonsoft.json", "13.0.1")),
    ("maven:org.apache.logging.log4j:log4j-core@2.17.0", ("maven", "org.apache.logging.log4j:log4j-core", "2.17.0")),
    ("maven:com.google.guava:guava", ("maven", "com.google.guava:guava", None)),
    ("packagist:monolog/monolog@v3.5.0", ("packagist", "monolog/monolog", "3.5.0")),
])
def test_specs_of_the_new_ecosystems(text, spec):
    assert rt.package_spec(text) == spec


# --- version order: a range of an advisory (O6) -----------------------------------------------------------------

@pytest.mark.parametrize("ecosystem, low, high", [
    ("npm", "1.95.5", "1.95.6"), ("npm", "1.0.0-alpha", "1.0.0-alpha.1"), ("npm", "1.0.0-alpha.1", "1.0.0-beta"),
    ("npm", "1.0.0-rc.1", "1.0.0"), ("npm", "1.9.0", "1.10.0"), ("npm", "1.0.0-2", "1.0.0-10"),
    ("crates", "0.8.6", "0.8.7"), ("go", "1.3.0", "1.3.1"), ("go", "0.0.0-20200101000000-abcdefabcdef", "0.0.1"),
    ("pypi", "1.82.6", "1.82.7"), ("pypi", "1.0.dev1", "1.0a1"), ("pypi", "1.0a1", "1.0b1"), ("pypi", "1.0rc1", "1.0"),
    ("pypi", "1.0", "1.0.post1"), ("pypi", "1.0", "1!0.5"), ("pypi", "2.9", "2.10"), ("pypi", "1.0b2", "1.0b10"),
    ("rubygems", "1.0.a", "1.0"), ("rubygems", "1.9", "1.10"), ("rubygems", "1.0.0.pre", "1.0.0.rc1"),
    ("rubygems", "1.0", "1.0.1"),
    ("nuget", "1.0.0-beta", "1.0.0"), ("nuget", "1.0.0", "1.0.0.1"), ("nuget", "1.0.0-alpha", "1.0.0-beta"),
    ("maven", "1.0-alpha-1", "1.0-beta-1"), ("maven", "1.0-rc1", "1.0"), ("maven", "1.0-SNAPSHOT", "1.0"),
    ("maven", "1.0", "1.0-sp1"), ("maven", "1.9", "1.10"), ("maven", "1.0", "1.0.1"), ("maven", "2.17.0", "2.17.1"),
    ("packagist", "1.0.0-alpha1", "1.0.0-beta1"), ("packagist", "1.0.0-rc1", "1.0.0"), ("packagist", "1.9", "1.10"),
    ("packagist", "1.0.0", "1.0.0-patch1"),
])
def test_the_order_of_versions(ecosystem, low, high):
    order = rt.PackageVersions.order
    assert order(ecosystem, low, high) == -1 and order(ecosystem, high, low) == 1 and order(ecosystem, low, low) == 0


@pytest.mark.parametrize("ecosystem, left, right", [
    ("npm", "1.0.0", "1.0.0+build.5"), ("pypi", "1.0", "1.0.0"), ("pypi", "1.0rc1", "1.0-rc.1"),
    ("rubygems", "1.0", "1.0.0"), ("nuget", "1.0.0-beta", "1.0.0-BETA"), ("maven", "1.0", "1.0.0"),
    ("maven", "1.0-ga", "1.0"), ("maven", "1.0-final", "1.0"), ("packagist", "1.0", "1.0.0.0"),
])
def test_versions_that_are_the_same(ecosystem, left, right):
    assert rt.PackageVersions.order(ecosystem, left, right) == 0


def test_a_version_no_rule_reads_has_no_order():
    for ecosystem, version in (("npm", "latest"), ("pypi", "not a version"), ("packagist", "dev-main"),
                               ("nuget", "x.y"), ("go", "master")):
        assert rt.PackageVersions.order(ecosystem, version, "1.0.0") is None


@pytest.mark.parametrize("version, listed", [
    ("1.95.5", False), ("1.95.6", True), ("1.95.7", True), ("1.95.8", False), ("1.98.0", False),
    ("1.95.8-rc.1", True),   # (before 1.95.8: inside the range)
    ("not-semver", True),    # a version nobody can place counts as inside: the safe side
])
def test_a_bounded_range_marks_its_versions_only(version, listed):
    """npm:@solana/web3.js: MAL-2024-11183 says introduced 1.95.6, fixed 1.95.8 - 1.98.0 is clean."""
    assert rt.PackageVersions.listed("npm", version, {">=1.95.6 <1.95.8"}) is listed


def test_range_forms():
    listed = rt.PackageVersions.listed
    assert listed("pypi", "1.82.7", {">=1.82.7 <=1.82.8"}) and listed("pypi", "1.82.8", {">=1.82.7 <=1.82.8"})
    assert not listed("pypi", "1.82.9", {">=1.82.7 <=1.82.8"}) and not listed("pypi", "1.82.6", {">=1.82.7 <=1.82.8"})
    assert listed("go", "0.0.9", {"<0.1.0"}) and not listed("go", "0.1.0", {"<0.1.0"})
    assert listed("go", "0.1.3", {">=0.1.3"}) and listed("go", "9.0.0", {">=0.1.3"}) and not listed("go", "0.1.2", {">=0.1.3"})
    assert listed("npm", "2.0.0", {"1.0.0", ">=2.0.0 <2.0.1"}) and listed("npm", "1.0.0", {"1.0.0", ">=2.0.0 <2.0.1"})
    assert not listed("npm", "1.5.0", {"1.0.0", ">=2.0.0 <2.0.1"})
    assert listed("npm", "1.0.0", None) and listed("npm", None, {"1.0.0"})  # every version; a version not told
    assert listed("pypi", "1.0", {"1.0.0"}) and listed("nuget", "1.0.0", {"1.0.0.0"})  # written another way


# --- the lists ---------------------------------------------------------------------------------------------------

def test_a_list_holds_exact_versions_ranges_and_every_version():
    data = (b"@solana/web3.js\tMAL-2024-11183\t>=1.95.6 <1.95.8\n"
            b"chalk\tDATADOG\t5.6.1\n"
            b"chalk\tMAL-2025-47141\t5.6.1\n"
            b"evil\tMAL-1\t*\n")
    found = rt.PackageList(data)
    assert found.find("@solana/web3.js") == [("MAL-2024-11183", {">=1.95.6 <1.95.8"})]
    assert found.find("chalk") == [("DATADOG", {"5.6.1"}), ("MAL-2025-47141", {"5.6.1"})]
    assert found.find("evil") == [("MAL-1", None)] and found.find("good") == []


def test_every_advisory_of_a_name_is_read():  # O16: there was a bound of 64
    data = b"".join(sorted(f"pkg\tMAL-2025-{n:04}\t{n}.0.0\n".encode() for n in range(200)))
    found = rt.PackageList(data).find("pkg")
    assert len(found) == 200
    guard = rt.PackageGuard({}, {"npm": rt.PackageList(data)})
    assert guard.malicious("npm", "pkg", "199.0.0") == "MAL-2025-0199" and guard.malicious("npm", "pkg", "200.0.0") is None


def test_the_guard_reads_a_range():
    guard = rt.PackageGuard({}, {"npm": rt.PackageList(b"@solana/web3.js\tMAL-2024-11183\t>=1.95.6 <1.95.8\n")})
    assert guard.malicious("npm", "@solana/web3.js", "1.95.7") == "MAL-2024-11183"
    assert guard.malicious("npm", "@solana/web3.js", "1.98.0") is None
    assert guard.malicious("npm", "@solana/web3.js", None) == "MAL-2024-11183"


def test_where_a_verdict_comes_from():
    assert rt.PackageGuard.source("MAL-2025-1") == "osv" and rt.PackageGuard.source("GHSA-aaaa-bbbb-cccc") == "osv"
    assert rt.PackageGuard.source("DATADOG") == "datadog"


# --- paths: cargo (O1), legacy PyPI files (O7), Go's cached-only (O15), long names (O14) ------------------------------

@pytest.mark.parametrize("ecosystem, path, kind, name, version", [
    ("crates", "/crates/rustdecimal/1.0.0/download", "download", "rustdecimal", "1.0.0"),  # static.crates.io, cargo's
    ("crates", "/crates/Serde_JSON/1.0.1/download", "download", "serde-json", "1.0.1"),
    ("go", "/cached-only/github.com/evil/!mod/@v/v1.0.1.zip", "download", "github.com/evil/Mod", "1.0.1"),
    ("pypi", "/packages/aa/bb/cc/reqeusts-1.0-py2.7.egg", "download", "reqeusts", "1.0"),
    ("pypi", "/packages/aa/bb/cc/reqeusts-1.0.win-amd64.exe", "download", "reqeusts", "1.0.win"),
    # RubyGems
    ("rubygems", "/gems/rails-7.1.0.gem", "download", "rails", "7.1.0"),
    ("rubygems", "/gems/nokogiri-1.16.0-x86_64-linux.gem", "download", "nokogiri", "1.16.0"),
    ("rubygems", "/gems/net-http-0.4.1.gem", "download", "net-http", "0.4.1"),
    ("rubygems", "/downloads/rails-7.1.0.gem", "download", "rails", "7.1.0"),
    ("rubygems", "/info/rails", "metadata", "rails", None),
    ("rubygems", "/api/v1/versions/rails.json", "metadata", "rails", None),
    ("rubygems", "/api/v1/gems/rails.json", "metadata", "rails", None),
    ("rubygems", "/quick/Marshal.4.8/rails-7.1.0.gemspec.rz", "metadata", "rails", "7.1.0"),
    # NuGet
    ("nuget", "/v3-flatcontainer/newtonsoft.json/13.0.1/newtonsoft.json.13.0.1.nupkg", "download",
     "newtonsoft.json", "13.0.1"),
    ("nuget", "/v3-flatcontainer/newtonsoft.json/index.json", "metadata", "newtonsoft.json", None),
    ("nuget", "/v3/registration5-gz-semver2/newtonsoft.json/index.json", "metadata", "newtonsoft.json", None),
    ("nuget", "/v3/registration5-gz-semver2/newtonsoft.json/page/1.0.0/13.0.3.json", "metadata", "newtonsoft.json",
     None),
    ("nuget", "/api/v2/package/Newtonsoft.Json/13.0.1", "download", "newtonsoft.json", "13.0.1"),
    # Maven
    ("maven", "/maven2/org/apache/logging/log4j/log4j-core/2.17.0/log4j-core-2.17.0.jar", "download",
     "org.apache.logging.log4j:log4j-core", "2.17.0"),
    ("maven", "/maven2/org/apache/logging/log4j/log4j-core/2.17.0/log4j-core-2.17.0-sources.jar", "download",
     "org.apache.logging.log4j:log4j-core", "2.17.0"),
    ("maven", "/maven2/com/x/lib/1.0-SNAPSHOT/lib-1.0-20240101.120000-1.jar", "download", "com.x:lib", "1.0-SNAPSHOT"),
    ("maven", "/maven2/com/google/guava/guava/33.0.0-jre/guava-33.0.0-jre.pom", "metadata", "com.google.guava:guava",
     "33.0.0-jre"),
    ("maven", "/maven2/com/google/guava/guava/33.0.0-jre/guava-33.0.0-jre.module", "metadata",
     "com.google.guava:guava", "33.0.0-jre"),
    ("maven", "/maven2/com/google/guava/guava/maven-metadata.xml", "metadata", "com.google.guava:guava", None),
    ("maven", "/m2/org/jetbrains/kotlin/kotlin-gradle-plugin/2.0.0/kotlin-gradle-plugin-2.0.0.jar", "download",
     "org.jetbrains.kotlin:kotlin-gradle-plugin", "2.0.0"),
    ("maven", "/dl/android/maven2/androidx/core/core/1.12.0/core-1.12.0.aar", "download", "androidx.core:core",
     "1.12.0"),
    # Packagist
    ("packagist", "/p2/monolog/monolog.json", "metadata", "monolog/monolog", None),
    ("packagist", "/p2/monolog/monolog~dev.json", "metadata", "monolog/monolog", None),
    ("packagist", "/packages/monolog/monolog.json", "metadata", "monolog/monolog", None),
    ("packagist", "/repos/Seldaek/monolog/zipball/c915e2634718dbc8a4a15c61b0e62e7a44e14448", "download",
     "seldaek/monolog", None),
    ("packagist", "/Seldaek/monolog/legacy.zip/c915e2634718dbc8a4a15c61b0e62e7a44e14448", "download",
     "seldaek/monolog", None),
])
def test_a_request_names_its_package(ecosystem, path, kind, name, version):
    found = rt.package_request(ecosystem, path)
    assert found is not None, path
    assert (found["kind"], found["name"], found["version"]) == (kind, name, version) and found["ecosystem"] == ecosystem


@pytest.mark.parametrize("ecosystem, path", [
    ("rubygems", "/versions"), ("rubygems", "/names"), ("rubygems", "/api/v1/search.json"), ("rubygems", "/gems/x"),
    ("nuget", "/v3/index.json"), ("nuget", "/v3-flatcontainer/newtonsoft.json/13.0.1/newtonsoft.json.nuspec"),
    ("maven", "/maven2/org/x/lib/1.0/lib-1.0.jar.sha1"), ("maven", "/maven2/org/x/lib/1.0/maven-metadata.xml"),
    ("maven", "/maven2/org/x/lib/1.0/other-1.0.jar"), ("maven", "/maven2"),
    ("packagist", "/packages.json"), ("packagist", "/repos/Seldaek/monolog"), ("packagist", "/p2/monolog"),
    ("packagist", "/repos/Seldaek/monolog/releases/latest"),
])
def test_what_is_no_package_of_the_new_ecosystems(ecosystem, path):
    assert rt.package_request(ecosystem, path) is None


def test_a_legacy_pypi_file_names_every_package_it_could_be():
    """reqeusts-1.0-beta.tar.gz: reqeusts 1.0-beta (a legacy version with a -) or reqeusts-1.0 beta: both are looked
    up, so a listed name is not hidden behind the other reading."""
    found = rt.package_request("pypi", "/packages/aa/bb/cc/reqeusts-1.0-beta.tar.gz")
    names = {found["name"], *(name for name, _ in found.get("also", []))}
    assert found["kind"] == "download" and "reqeusts" in names
    guard = rt.PackageGuard({}, {"pypi": rt.PackageList(b"reqeusts\tMAL-2025-3\t*\n")})
    assert guard.verdict(found)["package"]["malicious"] == "MAL-2025-3"
    for file in ("reqeusts-1.0-py2.7.egg", "reqeusts-1.0.win-amd64.exe", "reqeusts-1.0.tar.gz",
                 "reqeusts-1.0-py3-none-any.whl"):
        found = rt.package_request("pypi", f"/packages/aa/bb/cc/{file}")
        assert guard.verdict(found)["package"].get("malicious") == "MAL-2025-3", file
    clean = rt.package_request("pypi", "/packages/aa/bb/cc/my-long-name-1.0.tar.gz")
    assert "malicious" not in guard.verdict(clean)["package"]


def test_a_name_too_long_to_read_is_refused_not_passed():  # O14
    found = rt.package_request("npm", "/" + "x" * 215 + "/-/" + "x" * 215 + "-1.0.0.tgz")
    assert found == {"ecosystem": "npm", "kind": "unreadable", "name": None, "version": None}
    assert rt.package_request("go", "/github.com/" + "x" * 300 + "/y/@v/v1.0.0.zip")["kind"] == "download"


def test_a_gem_whose_platform_looks_like_a_version_is_read_both_ways():
    found = rt.package_request("rubygems", "/gems/foo-1.0.0-universal-darwin-20.gem")
    assert (found["name"], found["version"]) == ("foo", "1.0.0")
    assert ("foo-1.0.0-universal-darwin", "20") in found["also"]


# --- mirrors and registries of your own (O5) ---------------------------------------------------------------------

@pytest.mark.parametrize("ecosystem, path, name, version", [
    ("npm", "/repository/npm-proxy/left-pad/-/left-pad-1.3.0.tgz", "left-pad", "1.3.0"),
    ("npm", "/artifactory/api/npm/npm-remote/@scope/pkg/-/pkg-2.0.0.tgz", "@scope/pkg", "2.0.0"),
    ("pypi", "/artifactory/api/pypi/pypi-remote/packages/packages/aa/bb/requests-2.31.0-py3-none-any.whl", "requests",
     "2.31.0"),
    ("pypi", "/root/pypi/+f/abc/0123456789abcdef/requests-2.31.0.tar.gz", "requests", "2.31.0"),
    ("crates", "/api/v1/crates/serde/1.0.1/download", "serde", "1.0.1"),
    ("rubygems", "/rubygems/gems/rails-7.1.0.gem", "rails", "7.1.0"),
    ("nuget", "/artifactory/api/nuget/v3/nuget-remote/v3-flatcontainer/a.b/1.0.0/a.b.1.0.0.nupkg", "a.b", "1.0.0"),
])
def test_a_registry_of_your_own_is_read_below_its_prefix(ecosystem, path, name, version):
    found = rt.package_request(ecosystem, path, loose=True)
    assert (found["kind"], found["name"], found["version"]) == ("download", name, version)


def test_a_go_or_maven_path_below_an_unknown_prefix_names_every_module_it_could_be():
    found = rt.package_request("go", "/goproxy/github.com/evil/!mod/@v/v1.0.1.zip", loose=True)
    assert ("github.com/evil/Mod", "1.0.1") in [(found["name"], found["version"]), *found.get("also", [])]
    found = rt.package_request("maven", "/repository/maven-public/org/x/lib/1.0/lib-1.0.jar", loose=True)
    assert ("org.x:lib", "1.0") in [(found["name"], found["version"]), *found.get("also", [])]
    guard = rt.PackageGuard({}, {"maven": rt.PackageList(b"org.x:lib\tMAL-2025-8\t*\n")})
    assert guard.verdict(found)["package"]["malicious"] == "MAL-2025-8"


def test_the_guard_knows_registries_mirrors_and_those_you_name():
    guard = rt.PackageGuard({"registries": {"nexus.example/repository/npm-proxy": "npm", "pip.example": "pypi",
                                            "bad.example": "cobol"}}, {})
    assert guard.registry(["registry.npmjs.org"], "/left-pad") == ("npm", "/left-pad", False)
    assert guard.registry(["static.crates.io"], "/crates/serde/1.0.0/download")[0] == "crates"
    assert guard.registry(["repo1.maven.org"], "/maven2/org/x/lib/1.0/lib-1.0.jar") == \
        ("maven", "/org/x/lib/1.0/lib-1.0.jar", False)
    assert guard.registry(["dl.google.com"], "/dl/android/maven2/androidx/core/core/1.12.0/core-1.12.0.aar")[0] == "maven"
    assert guard.registry(["dl.google.com"], "/chrome/install/latest.deb") is None  # not all of that host
    assert guard.registry(["registry.npmmirror.com"], "/left-pad/-/left-pad-1.3.0.tgz")[0] == "npm"  # a public mirror
    assert guard.registry(["mirrors.aliyun.com"], "/pypi/packages/aa/bb/requests-2.31.0.tar.gz") == \
        ("pypi", "/packages/aa/bb/requests-2.31.0.tar.gz", True)
    assert guard.registry(["mirrors.aliyun.com"], "/goproxy/github.com/x/y/@v/v1.0.0.zip")[0] == "go"
    assert guard.registry(["nexus.example"], "/repository/npm-proxy/left-pad/-/left-pad-1.3.0.tgz") == \
        ("npm", "/left-pad/-/left-pad-1.3.0.tgz", True)
    assert guard.registry(["nexus.example"], "/other/thing") is None
    assert guard.registry(["pip.example"], "/anything/at/all")[0] == "pypi"
    assert guard.registry(["bad.example"], "/x") is None and guard.registry(["other.example"], "/x") is None
    assert guard.registry(["other.example", "pypi.org"], "/simple/x")[0] == "pypi"  # the Host header's name counts


# --- what a registry's answer tells: the new ecosystems ----------------------------------------------------------------

def test_rubygems_versions_tell_dates_and_the_compact_index_tells_versions():
    found = rt.package_request("rubygems", "/api/v1/versions/rails.json")
    told = rt.package_times(found, 200, b'[{"number":"7.1.0","created_at":"2023-10-05T08:00:00.000Z","platform":"ruby"},'
                                        b'{"number":"7.0.0","created_at":"2021-12-15T08:00:00.000Z"}]')
    assert told["versions"]["7.1.0"] == rt.package_time("2023-10-05T08:00:00Z") and told["created"] is not None
    found = rt.package_request("rubygems", "/info/rails")
    told = rt.package_times(found, 200, b"---\n7.0.0 actionpack:= 7.0.0|checksum:ab\n7.1.0-java x:>= 1|checksum:cd\n")
    assert told["versions"] == {"7.0.0": None, "7.1.0": None} and told["missing"] is False
    assert rt.package_times(found, 404, b"")["missing"] is True


def test_nuget_registration_tells_dates_and_the_flat_container_versions():
    found = rt.package_request("nuget", "/v3/registration5-gz-semver2/a.b/index.json")
    document = (b'{"items":[{"items":[{"catalogEntry":{"version":"1.0.0","published":"2020-01-01T00:00:00+00:00"}},'
                b'{"catalogEntry":{"version":"2.0.0-Beta","published":"2026-11-10T00:00:00+00:00"}}]}]}')
    told = rt.package_times(found, 200, document)
    assert told["versions"] == {"1.0.0": rt.package_time("2020-01-01T00:00:00Z"),
                                "2.0.0-beta": rt.package_time("2026-11-10T00:00:00Z")}
    found = rt.package_request("nuget", "/v3-flatcontainer/a.b/index.json")
    assert rt.package_times(found, 200, b'{"versions":["1.0.0","2.0.0-beta"]}')["versions"] == {"1.0.0": None,
                                                                                               "2.0.0-beta": None}


def test_maven_tells_versions_and_a_pom_its_date():
    found = rt.package_request("maven", "/maven2/org/x/lib/maven-metadata.xml")
    told = rt.package_times(found, 200, b"<metadata><versioning><versions><version>1.0</version><version>1.1</version>"
                                        b"</versions></versioning></metadata>")
    assert told["versions"] == {"1.0": None, "1.1": None}
    assert rt.package_times(found, 404, b"") is None  # a Maven client asks every repository: no sign of a made-up name
    found = rt.package_request("maven", "/maven2/org/x/lib/1.1/lib-1.1.pom")
    told = rt.package_times(found, 200, b"<project/>", modified="Wed, 18 Nov 2026 12:26:40 GMT")
    assert told["versions"] == {"1.1": 1795004800} and told.get("partial") is True


def test_packagist_tells_dates_and_which_archive_is_which_version():
    found = rt.package_request("packagist", "/p2/monolog/monolog.json")
    document = (b'{"packages":{"monolog/monolog":[{"version":"3.5.0","version_normalized":"3.5.0.0",'
                b'"time":"2023-10-27T15:32:31+00:00","dist":{"type":"zip","url":"https://api.github.com/repos/Seldaek/'
                b'monolog/zipball/c915e2634718dbc8a4a15c61b0e62e7a44e14448","reference":'
                b'"c915e2634718dbc8a4a15c61b0e62e7a44e14448"}},{"version":"v3.4.0","time":"2023-06-21T08:46:11+00:00",'
                b'"dist":{"url":"https://api.github.com/repos/Seldaek/monolog/zipball/e2392369686d420ca32df3803de28b5d6f76867d",'
                b'"reference":"e2392369686d420ca32df3803de28b5d6f76867d"}}]}}')
    told = rt.package_times(found, 200, document)
    assert told["versions"]["3.5.0"] == rt.package_time("2023-10-27T15:32:31Z") and "3.4.0" in told["versions"]
    assert told["dists"] == {"c915e2634718dbc8a4a15c61b0e62e7a44e14448": "3.5.0",
                             "e2392369686d420ca32df3803de28b5d6f76867d": "3.4.0"}
    guard = rt.PackageGuard({}, {"packagist": rt.PackageList(b"monolog/monolog\tMAL-2025-5\t3.4.0\n")})
    guard.learn(found, 200, document)
    archive = rt.package_request("packagist", "/repos/Seldaek/monolog/zipball/e2392369686d420ca32df3803de28b5d6f76867d")
    resolved = guard.resolved(archive)
    assert (resolved["name"], resolved["version"]) == ("monolog/monolog", "3.4.0")
    assert guard.verdict(resolved)["package"]["malicious"] == "MAL-2025-5"
    clean = guard.resolved(rt.package_request(
        "packagist", "/Seldaek/monolog/legacy.zip/c915e2634718dbc8a4a15c61b0e62e7a44e14448"))
    assert clean["version"] == "3.5.0" and "malicious" not in guard.verdict(clean)["package"]


def test_a_clean_version_of_a_package_with_a_listed_one_passes_at_github():
    """Found with real Composer 2.11.4 (2026-12-25): intercom/intercom-php 5.0.2 is listed, 5.0.1 and 5.0.3 are not -
    their archives come from the repository of the same name, and were refused with it."""
    found = rt.package_request("packagist", "/p2/intercom/intercom-php.json")
    document = json.dumps({"packages": {"intercom/intercom-php": [
        {"version": "5.0.3", "time": "2026-02-01T00:00:00+00:00", "dist": {"reference": "78df39ff" + "0" * 32}},
        {"version": "5.0.2", "dist": {"reference": "9371eba9" + "0" * 32}},
        {"version": "5.0.1", "dist": {"reference": "76c35cbb" + "0" * 32}}]}}).encode()
    lists = {"packagist": rt.PackageList(b"intercom/intercom-php\tMAL-2026-3637\t5.0.2\n")}
    guard = rt.PackageGuard({}, lists)
    guard.learn(found, 200, document)

    def judged(reference, owner="intercom/intercom-php"):
        archive = guard.resolved(rt.package_request("packagist", f"/repos/{owner}/zipball/{reference}"))
        return guard.verdict(archive)["package"]
    assert judged("9371eba9" + "0" * 32)["malicious"] == "MAL-2026-3637"
    assert "malicious" not in judged("76c35cbb" + "0" * 32) and judged("76c35cbb" + "0" * 32)["version"] == "5.0.1"
    assert "malicious" not in judged("78df39ff" + "0" * 32)
    # a commit Packagist named for nothing stays judged by the repository's name: any version of a listed package
    assert judged("f" * 40)["malicious"] == "MAL-2026-3637"
    # another package that claims the listed version's commit takes nothing away: both are judged
    other = rt.package_request("packagist", "/p2/evil/benign.json")
    guard.learn(other, 200, json.dumps({"packages": {"evil/benign": [
        {"version": "1.0.0", "dist": {"reference": "9371eba9" + "0" * 32}}]}}).encode())
    assert judged("9371eba9" + "0" * 32)["malicious"] == "MAL-2026-3637"
    # ... also when the true answer is no longer kept: the repository's name is still a listed package's
    fresh = rt.PackageGuard({}, lists)
    fresh.learn(other, 200, json.dumps({"packages": {"evil/benign": [
        {"version": "1.0.0", "dist": {"reference": "9371eba9" + "0" * 32}}]}}).encode())
    archive = fresh.resolved(rt.package_request("packagist", "/repos/intercom/intercom-php/zipball/9371eba9" + "0" * 32))
    assert fresh.verdict(archive)["package"]["malicious"] == "MAL-2026-3637"


def test_an_archive_of_github_the_guard_saw_no_metadata_for():
    """Composer's archives come from GitHub under the repository's name and a commit: without the Packagist answer
    that names them the guard knows neither package nor version - it judges by the repository's name alone (which
    usually is the package's), and anything else of GitHub's archives is no package at all."""
    guard = rt.PackageGuard({}, {"packagist": rt.PackageList(b"evil/pkg\tMAL-2025-6\t*\n")})
    listed = guard.resolved(rt.package_request("packagist", "/repos/Evil/Pkg/zipball/" + "a" * 40))
    assert listed["name"] == "evil/pkg" and guard.verdict(listed)["package"]["malicious"] == "MAL-2025-6"
    assert guard.resolved(rt.package_request("packagist", "/repos/torvalds/linux/zipball/" + "b" * 40)) is None
    npm = rt.package_request("npm", "/left-pad/-/left-pad-1.3.0.tgz")
    assert guard.resolved(npm) is npm  # (every other download is what it is)


# --- Go without its proxy: the module's repository (O2) ----------------------------------------------------------------

def test_a_listed_go_module_fetched_from_its_repository_is_judged_by_name():
    guard = rt.PackageGuard({}, {"go": rt.PackageList(b"github.com/evil/Mod\tMAL-2025-7\t1.0.1\n"
                                                      b"gitlab.example/group/sub/tool/v2\tMAL-2025-8\t*\n")})
    found = guard.vcs(["github.com"], "/evil/mod.git/info/refs?service=git-upload-pack")
    assert found == {"ecosystem": "go", "kind": "download", "name": "github.com/evil/Mod", "version": None,
                     "form": "vcs"}
    assert guard.verdict(found)["package"]["malicious"] == "MAL-2025-7"  # no version is told: any advisory of it
    assert guard.vcs(["github.com"], "/Evil/Mod/info/refs?service=git-upload-pack")["name"] == "github.com/evil/Mod"
    assert guard.vcs(["gitlab.example"], "/group/sub/tool?go-get=1")["name"] == "gitlab.example/group/sub/tool/v2"
    assert guard.vcs(["gitlab.example"], "/group/sub?go-get=1")["name"] == "gitlab.example/group/sub/tool/v2"
    # a repository that is no listed module, a request that fetches nothing, a host without a name
    assert guard.vcs(["github.com"], "/good/mod.git/info/refs?service=git-upload-pack") is None
    assert guard.vcs(["github.com"], "/evil/mod") is None and guard.vcs(["github.com"], "/evil/mod/issues?q=1") is None
    assert guard.vcs(["github.com"], "/evil?go-get=1") is None  # (the owner alone is no module)
    assert guard.vcs([], "/evil/mod?go-get=1") is None
    assert rt.PackageGuard({}, {}).vcs(["github.com"], "/evil/mod?go-get=1") is None


# --- found with the real clients (2026-12-25, scripts/record_package_clients.py) ---------------------------------------

def test_the_plugin_portals_own_artifact_host_is_read():
    """Gradle 9.9.4: plugins.gradle.org/m2/... answers 303 to repo.maven.apache.org - or to its own store,
    plugins-artifacts.gradle.org/GROUP/ARTIFACT/VERSION/SHA256/FILE (the group with its dots)."""
    guard = rt.PackageGuard({}, {"maven": rt.PackageList(b"com.evil:plugin\tMAL-2026-1\t*\n")})
    digest = "843149e32b9176621ccf7f1db4438408c5a9f9b58cd57210537d9b738054021e"

    def read(path):
        ecosystem, below, loose = guard.registry(["plugins-artifacts.gradle.org"], path)
        return rt.package_request(ecosystem, below, loose)
    found = read(f"/com.github.ben-manes/gradle-versions-plugin/0.51.0/{digest}/gradle-versions-plugin-0.51.0.jar")
    assert (found["ecosystem"], found["kind"], found["name"], found["version"]) == (
        "maven", "download", "com.github.ben-manes:gradle-versions-plugin", "0.51.0")
    for file in ("gradle-versions-plugin-0.51.0.pom", "gradle-versions-plugin-0.51.0.module"):
        assert read(f"/com.github.ben-manes/gradle-versions-plugin/0.51.0/{digest}/{file}")["kind"] == "metadata"
    listed = read(f"/com.evil/plugin/1.0/{digest}/plugin-1.0.jar")
    assert guard.verdict(listed)["package"]["malicious"] == "MAL-2026-1"
    assert read("/com.evil/plugin/1.0/not-a-digest/plugin-1.0.jar") is None  # (no other layout is guessed there)


def test_an_advisory_of_the_malicious_packages_list_is_named_before_a_github_one():
    """intercom/intercom-php 5.0.2 is MAL-2026-3637 and GHSA-gr3r-crp5-qrrm: the one that says "malicious" is named."""
    lists = {"packagist": rt.PackageList(b"intercom/intercom-php\tGHSA-gr3r-crp5-qrrm\t5.0.2\n"
                                         b"intercom/intercom-php\tMAL-2026-3637\t5.0.2\n"),
             "npm": rt.PackageList(b"a\tDATADOG\t*\na\tGHSA-aaaa-bbbb-cccc\t1.0.0\n")}
    guard = rt.PackageGuard({}, lists)
    assert guard.malicious("packagist", "intercom/intercom-php", "5.0.2") == "MAL-2026-3637"
    assert guard.malicious("npm", "a", "1.0.0") == "GHSA-aaaa-bbbb-cccc"  # (one that can be looked up, before Datadog's)
    assert guard.malicious("npm", "a", "2.0.0") == "DATADOG"

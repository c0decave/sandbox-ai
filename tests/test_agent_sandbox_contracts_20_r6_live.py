"""Happy/sad/edge contracts of the runtime functions the live audit round 6 added (class-review/r6-live.md G3,
osv-review-2-live.md L1, L2): the repository Packagist names for a package (Composer's Git fallback), and the
download address a named registry's package list names."""
from test_agent_sandbox_contracts import ROOT, s, scenario  # noqa: F401

rt = s.RUNTIME


def test_package_address(scenario):
    if scenario == "happy":  # npm's dist.tarball of a registry with its own shape: host and path as servers read it
        assert rt.package_address("https://npm.jsr.io/~/11/@jsr/std__path/1.1.6.tgz") == \
            ("npm.jsr.io", "/~/11/@jsr/std__path/1.1.6.tgz")
        assert rt.package_address("https://CDN.Example.org:8443/a/%62.tgz?x=1") == ("cdn.example.org", "/a/b.tgz")
    elif scenario == "sad":  # nothing that is no URL of a download
        for value in (None, 7, "", "ftp://example.org/a.tgz", "https://example.org", "https:///a.tgz",
                      "git@github.com:a/b.git", "https://example.org/a b.tgz", "https://example.org/" + "a" * 3000):
            assert rt.package_address(value) is None, value
    else:  # a dot segment is read as the server reads it: no second name for the same file
        assert rt.package_address("https://example.org/x/../a.tgz") == ("example.org", "/a.tgz")


def test_package_repository(scenario):
    if scenario == "happy":  # source.url, and the archive's own repository at GitHub
        assert rt.package_repository("https://github.com/PHP-HTTP/Discovery.git") == ("github.com", "php-http/discovery")
        assert rt.package_repository("https://api.github.com/repos/php-http/discovery/zipball/8fdd81fe", dist=True) == \
            ("github.com", "php-http/discovery")
        assert rt.package_repository("https://codeload.github.com/php-http/discovery/legacy.zip/8fdd", dist=True) == \
            ("github.com", "php-http/discovery")
        assert rt.package_repository("https://git.example.org/group/sub/repo.git") == \
            ("git.example.org", "group/sub/repo")
    elif scenario == "sad":  # SSH and file URLs are nothing the proxy sees; a bare host names no repository
        for value in ("git@github.com:php-http/discovery.git", "ssh://git@github.com/a/b.git", "file:///srv/a/b",
                      "https://github.com/", "https://github.com/onlyowner", None, 7):
            assert rt.package_repository(value) is None, value
    else:  # an archive address of another host than GitHub's names no repository (only source.url does there)
        assert rt.package_repository("https://gitlab.example/api/v4/projects/a%2Fb/repository/archive.zip",
                                     dist=True) is None

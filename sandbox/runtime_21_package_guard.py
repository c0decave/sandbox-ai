# Part 21 of sandbox/runtime.py: not a module. runtime.py runs it in its own namespace (run_part),
# after the part before it, so that the names are the ones of runtime.py. (The package guard: part 8 until
# 0.2.87, when the new ecosystems and the version ranges outgrew it. Nothing here runs at load time but
# definitions: the parts before it name these only inside their functions.)

# --- the package guard: what npm, pip, cargo and go download through the proxy --------------------------------------
#
# For a request to a package registry the proxy tells the package and the version (package_request) and holds a
# download against three checks, all of them local:
#   malicious  the version is in the host's offline copy of OSV's malicious-package advisories (MAL-...; packages.py
#              syncs it, the launcher mounts it at PACKAGES_DIR): refused with the advisory. The human may allow that
#              one download once (a question; never for the run, never always, never by --ask allow).
#   min_age    the version is younger than min_age_days (14: the project's own rule for pinned releases): asked.
#   new_names  the registry does not know the name (404), or its first release is younger than new_name_days (30):
#              recorded as a possibly hallucinated or slopsquatted name; asked in the strict modes.
# Release dates come from the registry's own metadata answers to the agent's requests, which the proxy reads as they
# pass (package_times) and keeps for the run (bounded). Nothing is looked up about a registry's packages: no request
# leaves that the agent did not make, no package name goes anywhere it was not going. The one question the guard asks
# itself: which Composer package an archive of GitHub is that no answer of Packagist named (`composer install` from a
# lock file) - it asks GitHub, where the archive comes from, for that repository's composer.json at that reference
# (PackageGuard.resolved, ProxyServer.package_lookup; a record "package-lookup"), and only while the copy lists
# Packagist packages at all.
PACKAGES_DIR = Path("/sandbox/packages")  # the host's offline copy (ECOSYSTEM.list), read-only, hidden from the agent
PACKAGE_ECOSYSTEMS = ("npm", "pypi", "crates", "go", "rubygems", "nuget", "maven", "packagist")
# The registries the guard knows - one table: (ecosystem, the registry's place, the other places that serve the same
# files and are judged as it: its CDN's names, its older names, its mirrors in other regions). A place is HOST or
# HOST/PREFIX (the part of that host that is the registry). Their paths are read exactly (package_request).
PACKAGE_REGISTRY_TABLE = (
    ("npm", "registry.npmjs.org", ("registry.yarnpkg.com", "registry.npmjs.com")),
    ("pypi", "pypi.org", ()), ("pypi", "files.pythonhosted.org", ()),
    ("crates", "index.crates.io", ()), ("crates", "crates.io", ()),
    ("crates", "static.crates.io", ("fastly-static.crates.io", "cloudfront-static.crates.io")),
    ("go", "proxy.golang.org", ()),
    ("rubygems", "rubygems.org", ("index.rubygems.org", "bundler.rubygems.org")),
    ("nuget", "api.nuget.org", ("www.nuget.org", "nuget.org", "globalcdn.nuget.org", "packages.nuget.org")),
    ("maven", "repo1.maven.org/maven2", (
        "repo.maven.apache.org/maven2",
        # Google's mirrors of Maven Central, by region
        "maven-central.storage-download.googleapis.com/maven2", "maven-central-eu.storage-download.googleapis.com/maven2",
        "maven-central-asia.storage-download.googleapis.com/maven2", "maven-central.storage.googleapis.com/maven2")),
    ("maven", "plugins.gradle.org/m2", ("plugins-artifacts.gradle.org",)),
    ("maven", "dl.google.com/dl/android/maven2", ("dl.google.com/android/maven2", "maven.google.com")),
    ("packagist", "repo.packagist.org", ("packagist.org",)),
    # Composer's archives: the package's repository at GitHub, by commit (PackageGuard.resolved tells which package)
    ("packagist", "api.github.com/repos", ("codeload.github.com",)))
# {place: ecosystem} of the table: what the proxy (PackageGuard) and the start (package_guard_hosts) go by.
PACKAGE_REGISTRIES = {place: ecosystem for ecosystem, main, others in PACKAGE_REGISTRY_TABLE
                      for place in (main, *others)}
# Public mirrors of them, known by default: the same packages under another host, often below a prefix of a host that
# mirrors several ecosystems. Read as a registry you name (--package-registry): the layout below the prefix may differ.
PACKAGE_MIRRORS = {
    "registry.npmmirror.com": "npm", "mirrors.cloud.tencent.com/npm": "npm",
    "repo.huaweicloud.com/repository/npm": "npm", "mirrors.huaweicloud.com/repository/npm": "npm",
    "pypi.tuna.tsinghua.edu.cn": "pypi", "mirrors.aliyun.com/pypi": "pypi", "pypi.mirrors.ustc.edu.cn": "pypi",
    "mirrors.cloud.tencent.com/pypi": "pypi", "repo.huaweicloud.com/repository/pypi": "pypi",
    "test.pypi.org": "pypi", "test-files.pythonhosted.org": "pypi",
    "rsproxy.cn": "crates", "crates-io.proxy.ustclug.org": "crates",
    "goproxy.io": "go", "goproxy.cn": "go", "proxy.golang.com.cn": "go", "mirrors.aliyun.com/goproxy": "go",
    "gems.ruby-china.com": "rubygems", "mirrors.tuna.tsinghua.edu.cn/rubygems": "rubygems",
    "mirrors.aliyun.com/rubygems": "rubygems",
    "nuget.cdn.azure.cn": "nuget",
    "maven.aliyun.com": "maven", "repo.huaweicloud.com/repository/maven": "maven",
    "mirrors.aliyun.com/composer": "packagist", "mirrors.cloud.tencent.com/composer": "packagist"}
PACKAGE_REGISTRY = LazyRegex(r"((?=[^/]{1,253}(?:/|$))[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?)((?:/[A-Za-z0-9._~@+-]{1,100}){0,8})")
PACKAGE_REGISTRY_ITEMS = 64         # registries of your own a run names at most (--package-registry)
PACKAGE_RULESET = "package-guard"  # the "ruleset" of its questions and records; its "rule" is the check
# A ruleset's "packages" section (and proxy.json's "packages"), each value in rising strictness. malicious: "report" -
# passes, recorded and said once (the security mode open alone sets it: a ruleset's "deny" stays stricter); "deny" -
# refused unless the human allows that one download once; "block" - refused, never asked. min_age and new_names:
# "report" records, "ask" asks, "deny" refuses. min_age_days: 0 turns the age check off.
PACKAGE_MALICIOUS = ("report", "deny", "block")
PACKAGE_DECISIONS = ("report", "ask", "deny")
PACKAGE_DEFAULTS = {"malicious": "deny", "min_age": "ask", "min_age_days": 14, "new_names": "report"}
PACKAGE_KEYS = frozenset(PACKAGE_DEFAULTS)


PACKAGE_AGE_RANGE = (0, 3650)
PACKAGE_NEW_NAME_DAYS = 30
PACKAGE_NAMES = 2048               # packages whose release dates the proxy keeps (the least recently used go first)
PACKAGE_VERSIONS = 200000          # and their versions, all together
PACKAGE_DIST_NAMES = 4              # packages kept per commit (two packages can name the same archive)
PACKAGE_DISTS = 16384              # archives of GitHub whose package Packagist's answers named (Composer's downloads)
PACKAGE_REPOS = 8192               # repositories Packagist's answers named for their packages (Composer's Git fallback)
PACKAGE_HELD = 2048                # repositories refused for the run because their package's archive was
PACKAGE_ARCHIVES = 8192            # archives of GitHub whose package GitHub's own composer.json named (a lock file's)
PACKAGE_COMPOSER_LIMIT = 1 << 20   # bytes of a composer.json read for its name
PACKAGE_LOOKUP_SECONDS = 10        # how long the guard waits for GitHub's answer to that question
PACKAGE_GITHUB = ("api.github.com", "codeload.github.com", "github.com")  # where GitHub serves a repository's archives
PACKAGE_ARCHIVE_KINDS = ("zipball", "tarball", "legacy.zip", "legacy.tar.gz", "zip", "tar.gz")
PACKAGE_TARBALLS = 32768           # download addresses a named registry's own package lists named (dist.tarball)
# what a download from a registry ends with: one of a registry you named that the guard cannot read is said (unjudged)
PACKAGE_DOWNLOAD_ENDS = (".tgz", ".tar.gz", ".whl", ".zip", ".crate", ".gem", ".nupkg", ".jar", ".aar", ".war",
                         ".tar.bz2", ".tar.xz", ".egg")
# Bytes of one metadata answer read for dates, as sent (a larger one: release age unknown) and unpacked. An answer
# is kept while it passes and parsed afterwards: PACKAGE_READING of them are kept at once (the others pass unread),
# and one is parsed at a time - the proxy shares the sandbox's memory, and every process in it can ask for package
# documents in a loop.
PACKAGE_METADATA_LIMIT = 16 << 20
PACKAGE_UNPACKED_LIMIT = 48 << 20
PACKAGE_READING = 6
PACKAGE_NAME_LIMIT = 214           # characters of a name (npm's own limit) ...
PACKAGE_LONG_NAME_LIMIT = 1024     # ... and of a Go module path or a Maven groupId:artifactId
PACKAGE_LONG_NAMES = ("go", "maven")
PACKAGE_NAME = LazyRegex(r"[!-~]{1,1024}")
PACKAGE_VERSION = LazyRegex(r"[!-+\--~]{1,128}")  # (no comma: the lists separate versions by it)
PACKAGE_SPEC = LazyRegex(r"(" + "|".join(PACKAGE_ECOSYSTEMS) + r"):([!-~]{1,1024}?)(?:@([!-+\--~]{1,128}))?")
PACKAGE_TIME = LazyRegex(r"(\d{4})-(\d\d)-(\d\d)[T ](\d\d):(\d\d)(?::(\d\d))?(?:[.,]\d+)?\s*(Z|[+-]\d\d:?\d\d)?", re.I)
PACKAGE_FILES = (".whl", ".tar.gz", ".zip", ".tar.bz2", ".tgz", ".egg", ".tar.xz", ".exe", ".msi")
PACKAGE_ADVISORY = LazyRegex(r"[A-Za-z0-9][A-Za-z0-9._-]{2,63}")
PACKAGE_DATADOG = "DATADOG"        # the "advisory" of an entry from Datadog's malicious-software-packages-dataset
# A Maven version folder's files that are no artifact: checksums and signatures (.pom and .module are metadata).
# Every other file there is one - whatever it ends with (a .jar, an .exe of a classifier, a .so: review B7).
PACKAGE_MAVEN_SIDE_FILES = (".sha1", ".md5", ".sha256", ".sha512", ".asc", ".sig", ".sigstore", ".sigstore.json")
PACKAGE_MAVEN_ROOTS = (("maven2",), ("m2",), ("dl", "android", "maven2"), ("android", "maven2"))


def package_name(ecosystem, name):
    """NAME as ECOSYSTEM's registry tells packages apart, or None when it is no package name: npm, crates.io,
    RubyGems, NuGet and Packagist (VENDOR/PACKAGE) in lower case (crates.io reads - and _ alike), PyPI as PEP 503
    normalises (runs of -, _ and . are one -), a Go module path as it is (the proxy's !x is X), Maven's
    GROUP:ARTIFACT as it is. The offline lists, the allow-lists and the proxy all go by this form."""
    if not isinstance(name, str) or ecosystem not in PACKAGE_ECOSYSTEMS:
        return None
    name = name.strip()
    if ecosystem in ("npm", "rubygems", "nuget", "packagist"):
        name = name.lower()
    elif ecosystem == "pypi":
        name = re.sub(r"[-_.]+", "-", name.lower())
    elif ecosystem == "crates":
        name = name.lower().replace("_", "-")
    elif ecosystem == "go":
        name = re.sub(r"!([a-z])", lambda match: match[1].upper(), name)
    limit = PACKAGE_LONG_NAME_LIMIT if ecosystem in PACKAGE_LONG_NAMES else PACKAGE_NAME_LIMIT
    if len(name) > limit or not PACKAGE_NAME.fullmatch(name) or name.startswith(("-", ".", "/")) or "," in name or \
            "@" in name[1:] or (name.startswith("@") and (ecosystem != "npm" or name.count("/") != 1)):
        return None  # (an @ only starts an npm scope: NAME@VERSION is never a name)
    slashes, colons = name.count("/"), name.count(":")
    if (ecosystem == "maven" and (colons != 1 or slashes or not all(name.split(":")))) or \
            (ecosystem == "packagist" and (slashes != 1 or not all(name.split("/")))) or \
            (ecosystem in ("rubygems", "nuget", "pypi", "crates") and slashes) or \
            (ecosystem != "maven" and colons):
        return None
    return name


def package_version(ecosystem, version):
    """VERSION as the lists and the proxy compare it, or None: a Go version without its v and +incompatible, PyPI's
    in lower case, NuGet's normalised (lower case, no leading zeros, three parts or four, no +metadata), Composer's
    in lower case without its v; the others as they are."""
    if not isinstance(version, str):
        return None
    version = version.strip()
    if ecosystem == "go":
        version = version[1:] if version[:1] in ("v", "V") else version
        version = version.split("+", 1)[0]
    elif ecosystem == "pypi":
        version = version.lower()
    elif ecosystem == "nuget":
        version = PackageVersions.nuget(version)
    elif ecosystem == "packagist":
        version = version.lower()
        version = version[1:] if version[:1] == "v" and version[1:2].isdigit() else version
    return version if PACKAGE_VERSION.fullmatch(version) and version[0] not in "<>" else None


def package_spec(text):
    """(ecosystem, name, version or None) of an allow-list entry ECOSYSTEM:NAME[@VERSION] (npm:left-pad,
    npm:@scope/name@1.2.3, pypi:requests@2.32.0, crates:serde, go:github.com/x/y@v1.2.3, rubygems:rails,
    nuget:Newtonsoft.Json@13.0.1, maven:GROUP:ARTIFACT@1.0, packagist:vendor/name); ValueError says the form."""
    match = PACKAGE_SPEC.fullmatch(text.strip()) if isinstance(text, str) else None
    name = package_name(match[1], match[2]) if match else None
    version = package_version(match[1], match[3]) if match and match[3] else None
    if not name or (match[3] and not version):
        raise ValueError(f"{printable_text(str(text), 120)!r}: a package is ECOSYSTEM:NAME or ECOSYSTEM:NAME@VERSION, "
                         f"the ecosystem one of {', '.join(PACKAGE_ECOSYSTEMS)} (npm:left-pad, pypi:requests@2.32.0, "
                         "maven:GROUP:ARTIFACT)")
    return match[1], name, version


def package_registries(value):
    """The registries of your own a run names (--package-registry HOST[/PREFIX]=ECOSYSTEM, package_registries of
    defaults.json: {"HOST[/PREFIX]": ECOSYSTEM}) as {"host[/prefix]": ecosystem}: VALUE is such an object, or a list
    of HOST[/PREFIX]=ECOSYSTEM. A mirror or a private registry (Nexus, Artifactory, Verdaccio, devpi, a company's
    proxy of crates.io) is then read as that ecosystem's registry - below the prefix, where one host serves several.
    ValueError says what is wrong."""
    how = ("HOST[/PREFIX]=ECOSYSTEM - the registry's host name, the path its packages are below where it serves more "
           f"than them, and one of {', '.join(PACKAGE_ECOSYSTEMS)}: nexus.example.org/repository/npm-all=npm")
    if isinstance(value, dict):
        pairs = list(value.items())
    elif isinstance(value, (list, tuple)):
        pairs = [tuple(item.rpartition("=")[::2]) if isinstance(item, str) else (item, None) for item in value]
    else:
        raise ValueError(f"package registries are {how}")
    if len(pairs) > PACKAGE_REGISTRY_ITEMS:
        raise ValueError(f"at most {PACKAGE_REGISTRY_ITEMS} package registries")
    found = {}
    for where, ecosystem in pairs:
        text = where.strip().lower().rstrip("/") if isinstance(where, str) else ""
        for scheme in ("https://", "http://"):  # (pasted with its scheme: the name is what counts)
            text = text[len(scheme):] if text.startswith(scheme) else text
        match = PACKAGE_REGISTRY.fullmatch(text)
        ecosystem = ecosystem.strip().lower() if isinstance(ecosystem, str) else ecosystem
        if not match or "." not in match[1] or ecosystem not in PACKAGE_ECOSYSTEMS:
            shown = printable_text(f"{where}={ecosystem}" if isinstance(ecosystem, str) and ecosystem else str(where), 120)
            raise ValueError(f"{shown} is no package registry: {how}")
        found[text] = ecosystem
    return found


def package_registry_known(where):
    """The registry or public mirror the guard knows that covers WHERE (host[/prefix], lower case), as (its place,
    its ecosystem), or None: a place of your own."""
    host, _, rest = where.partition("/")
    parts = [part for part in rest.split("/") if part]
    for source in (PACKAGE_REGISTRIES, PACKAGE_MIRRORS):
        for known, ecosystem in source.items():
            known_host, _, known_rest = known.partition("/")
            prefix = [part for part in known_rest.split("/") if part]
            if known_host == host and (parts[:len(prefix)] == prefix or prefix[:len(parts)] == parts):
                return known, ecosystem
    return None


def package_registry_hosts(named=None):
    """{host: ecosystem} of every registry the package guard knows: the public ones with their other names
    (PACKAGE_REGISTRY_TABLE), their common mirrors and those a run names (NAMED: {"host[/prefix]": ecosystem}; a host
    that serves several ecosystems below prefixes: the first). What the start's notes and the run's go by."""
    found = {}
    for source in (PACKAGE_REGISTRIES, PACKAGE_MIRRORS, named if isinstance(named, dict) else {}):
        for where, ecosystem in source.items():
            if isinstance(where, str) and ecosystem in PACKAGE_ECOSYSTEMS:
                found.setdefault(where.strip().lower().split("/")[0], ecosystem)
    return found


PACKAGE_UNSEEN = "the package guard does not see downloads from {}: its TLS passes unopened (--no-inspect)"


def package_unseen_note(hosts, patterns):
    """What is said when the TLS of registries passes unopened - at the start (--no-inspect) and during the run (net
    allow --no-inspect) in the same words: the registries among HOSTS ({host: ecosystem}) that PATTERNS (hosts,
    *.domain) name, or None where they name none. Said, never refused: it is the human's to decide."""
    unseen = sorted(host for host in hosts if host_matches(host, [str(pattern).lower() for pattern in patterns]))
    return PACKAGE_UNSEEN.format(", ".join(unseen)) if unseen else None


def package_file_version(name, filename):
    """The version in a PyPI file's name (a wheel NAME-VERSION-..., a source package NAME-VERSION.tar.gz) of the
    package NAME (normalised), or None when the file is not that package's."""
    stem = next((filename[:-len(end)] for end in PACKAGE_FILES if filename.lower().endswith(end)), None)
    if stem is None or filename.lower().endswith((".exe", ".msi")):
        return None
    fields = stem.split("-")
    for count in range(1, len(fields)):  # the name itself may hold a - (a source package's)
        if package_name("pypi", "-".join(fields[:count])) == name:
            return package_version("pypi", fields[count])
    return None


class PackageVersions:
    """The order of versions as each ecosystem's own rules say it - what a range of an advisory (>=1.95.6 <1.95.8) is
    compared by: semantic versions for npm, crates.io and Go; PEP 440 for PyPI; Gem::Version for RubyGems; NuGet's
    four-part semantic versions; Maven's ComparableVersion (its qualifiers: alpha, beta, milestone, rc, snapshot,
    the release, sp); Composer's stabilities (dev, alpha, beta, RC, the release, patch). A version a rule cannot
    read has no order (None), and a range then counts as holding it: too much asked about is the safe side."""
    SEMVER = LazyRegex(r"v?(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:\.(\d+))?(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]*)?")
    PEP440 = LazyRegex(
        r"v?(?:(\d+)!)?(\d+(?:\.\d+)*)(?:[-_.]?(alpha|a|beta|b|preview|pre|c|rc)[-_.]?(\d+)?)?"
        r"(?:-(\d+)|[-_.]?(post|rev|r)[-_.]?(\d+)?)?(?:[-_.]?(dev)[-_.]?(\d+)?)?(?:\+[a-z0-9]+(?:[-_.][a-z0-9]+)*)?")
    COMPOSER = LazyRegex(r"v?(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:\.(\d+))?"
                         r"(?:[-._]?(stable|beta|b|rc|alpha|a|patch|pl|p|dev)[-._]?(\d+)?)?(?:\+.*)?")
    MAVEN_QUALIFIERS = {"alpha": 0, "a": 0, "beta": 1, "b": 1, "milestone": 2, "m": 2, "rc": 3, "cr": 3, "snapshot": 4,
                        "": 5, "ga": 5, "final": 5, "release": 5, "sp": 6}
    COMPOSER_STABILITY = {"dev": 0, "alpha": 1, "a": 1, "beta": 2, "b": 2, "rc": 3, None: 4, "stable": 4, "patch": 5,
                          "pl": 5, "p": 5}

    @staticmethod
    def nuget(version):
        """VERSION as NuGet normalises it: lower case, numbers without leading zeros, three parts (a fourth only when
        it is not 0), no +metadata; as it is where it is no such version."""
        version = version.lower().split("+", 1)[0]
        numbers, dash, label = version.partition("-")
        parts = numbers.split(".")
        if not 1 <= len(parts) <= 4 or not all(part.isdigit() and len(part) <= 18 for part in parts):
            return version
        parts = [str(int(part)) for part in parts] + ["0"] * (3 - len(parts))
        if len(parts) == 4 and parts[3] == "0":
            parts = parts[:3]
        return ".".join(parts) + dash + label

    @classmethod
    def key(cls, ecosystem, version):
        """What VERSION is compared by in ECOSYSTEM (keys of one ecosystem compare with pair), or None when the
        ecosystem's rule does not read it."""
        if not isinstance(version, str) or not version or len(version) > 128:
            return None
        text = version.strip().lower()
        if ecosystem in ("npm", "crates", "go", "nuget"):
            match = cls.SEMVER.fullmatch(text)
            if not match or (match[4] is not None and ecosystem != "nuget"):
                return None
            label = [(0, int(part), "") if part.isdigit() else (1, 0, part) for part in match[5].split(".")] \
                if match[5] else None
            return (*(int(match[index] or 0) for index in range(1, 5)), (0, tuple(label)) if label else (1, ()))
        if ecosystem == "pypi":
            match = cls.PEP440.fullmatch(text)
            if not match:
                return None
            release = [int(part) for part in match[2].split(".")]
            while len(release) > 1 and release[-1] == 0:
                release.pop()
            letter = {"alpha": "a", "beta": "b", "c": "rc", "pre": "rc", "preview": "rc"}.get(match[3], match[3])
            post = match[5] if match[5] is not None else (match[7] or "0") if match[6] else None
            dev = int(match[9] or 0) if match[8] else None
            # (a development release sorts before the pre-releases of its version; a post-release after the release)
            before = (-1, "", 0) if letter is None and post is None and dev is not None else \
                (1, "", 0) if letter is None else (0, letter, int(match[4] or 0))
            return (int(match[1] or 0), tuple(release), before, (-1, 0) if post is None else (0, int(post)),
                    (1, 0) if dev is None else (0, dev))
        if ecosystem == "rubygems":
            if not re.fullmatch(r"[0-9a-z]+(?:[.-][0-9a-z]+)*", text):
                return None
            return [int(part) if part.isdigit() else part
                    for part in re.findall(r"[0-9]+|[a-z]+", text.replace("-", ".pre."))]
        if ecosystem == "maven":
            parts = [int(part) if part.isdigit() else part for part in re.findall(r"[0-9]+|[a-z]+", text)]
            return parts if parts and re.fullmatch(r"[0-9a-z]+(?:[.\-_+][0-9a-z]+)*", text) else None
        if ecosystem == "packagist":
            match = cls.COMPOSER.fullmatch(text)
            if not match:  # (dev-main, 1.x-dev: a branch, which has no place in the order)
                return None
            return (*(int(match[index] or 0) for index in range(1, 5)), cls.COMPOSER_STABILITY[match[5]],
                    int(match[6] or 0))
        return None

    @classmethod
    def pair(cls, ecosystem, left, right):
        """-1, 0 or 1 for the keys LEFT and RIGHT of ECOSYSTEM."""
        if ecosystem not in ("rubygems", "maven"):
            return (left > right) - (left < right)
        release = cls.MAVEN_QUALIFIERS[""]
        for index in range(max(len(left), len(right))):
            one = left[index] if index < len(left) else None
            two = right[index] if index < len(right) else None
            if ecosystem == "rubygems":  # a missing part is 0; a word (a pre-release) is before any number
                one, two = 0 if one is None else one, 0 if two is None else two
                if isinstance(one, int) != isinstance(two, int):
                    return 1 if isinstance(one, int) else -1
            else:  # Maven: a missing part is 0 beside a number and the release beside a qualifier; numbers are later
                if isinstance(one, str):
                    one = (cls.MAVEN_QUALIFIERS.get(one, 7), "" if one in cls.MAVEN_QUALIFIERS else one)
                if isinstance(two, str):
                    two = (cls.MAVEN_QUALIFIERS.get(two, 7), "" if two in cls.MAVEN_QUALIFIERS else two)
                one = (0 if isinstance(two, int) else (release, "")) if one is None else one
                two = (0 if isinstance(one, int) else (release, "")) if two is None else two
                if isinstance(one, int) != isinstance(two, int):
                    return 1 if isinstance(one, int) else -1
            if one != two:
                return 1 if one > two else -1
        return 0

    @classmethod
    def order(cls, ecosystem, left, right):
        """-1, 0 or 1 as LEFT is before, the same as or after RIGHT in ECOSYSTEM's order; None where either is no
        version its rule reads."""
        one, two = cls.key(ecosystem, left), cls.key(ecosystem, right)
        return None if one is None or two is None else cls.pair(ecosystem, one, two)

    @classmethod
    def within(cls, ecosystem, version, item):
        """VERSION is in the range ITEM of a list (">=A", "<B", "<=B", ">=A <B", ">=A <=B"). A version or a bound
        that cannot be placed: inside."""
        for bound in item.split():
            sign = bound[:2] if bound[:2] in (">=", "<=") else bound[:1]
            found = cls.order(ecosystem, version, bound[len(sign):])
            if found is None or sign not in (">=", "<=", "<"):
                return True
            if (sign == ">=" and found < 0) or (sign == "<" and found >= 0) or (sign == "<=" and found > 0):
                return False
        return True

    @classmethod
    def listed(cls, ecosystem, version, versions):
        """VERSION is one of VERSIONS, an entry's versions as PackageList.find gives them: None is every version;
        else exact versions and ranges. A VERSION that is not told (None) counts as listed."""
        if versions is None or version is None or version in versions:
            return True
        key = cls.key(ecosystem, version)
        for item in versions:
            if item[:1] in "<>":
                if cls.within(ecosystem, version, item):
                    return True
            elif key is not None:  # the same version written another way (1.0 and 1.0.0 of PyPI)
                other = cls.key(ecosystem, item)
                if other is not None and cls.pair(ecosystem, key, other) == 0:
                    return True
        return False


class PackageShapes:
    """What a path of each ecosystem's registry asks for: a reader per ecosystem, each given the path's PARTS and
    FOUND(kind, name, version, form, also) to answer with (package_request)."""

    @staticmethod
    def splits(stem, pattern=r"\d"):
        """[(name, version)] of every way to read NAME-VERSION[-MORE] in STEM where the version begins as PATTERN."""
        fields = stem.split("-")
        return [("-".join(fields[:count]), fields[count]) for count in range(1, len(fields))
                if re.match(pattern, fields[count])]

    @staticmethod
    def npm(parts, found, loose):
        if not parts or parts[0].startswith("-"):
            return None
        count = 2 if parts[0].startswith("@") else 1
        if len(parts) < count:
            return None
        name, rest = "/".join(parts[:count]), parts[count:]
        if not rest:
            return found("metadata", name, form="packument")
        if len(rest) == 2 and rest[0] == "-" and rest[1].lower().endswith(".tgz"):
            base, stem = parts[count - 1].lower() + "-", rest[1][:-4]
            return found("download", name, stem[len(base):] if stem.lower().startswith(base) else None, "tarball")
        return None

    @classmethod
    def pypi(cls, parts, found, loose):
        if len(parts) == 2 and parts[0] == "simple":
            return found("metadata", parts[1], form="simple")
        if len(parts) in (3, 4) and parts[0] == "pypi" and parts[-1] == "json":
            return found("metadata", parts[1], parts[2] if len(parts) == 4 else None, "json")
        if len(parts) >= 2 - loose and (parts[0] == "packages" or loose) and parts[-1].lower().endswith(PACKAGE_FILES):
            stem = next(parts[-1][:-len(end)] for end in PACKAGE_FILES if parts[-1].lower().endswith(end))
            fields = stem.split("-")
            if len(fields) < 2:
                return None
            # Every way to read the name: a legacy version holds a - (reqeusts-1.0-beta), an egg and an installer
            # carry more fields; a listed name must not hide behind the other reading.
            also = cls.splits(stem, r"v?\d")
            if parts[-1].lower().endswith((".whl", ".egg", ".exe", ".msi")) or len(fields) == 2:
                return found("download", fields[0], fields[1], "file", also)
            # a source package whose name may hold a -: the first field that begins like a version is its version,
            # else the last one
            name, version = also[0] if also else ("-".join(fields[:-1]), fields[-1])
            return found("download", name, version, "file", also)
        return None

    @staticmethod
    def crates(parts, found, loose):
        if len(parts) == 3 and parts[0] == "crates" and parts[2].lower().endswith(".crate"):
            base, stem = parts[1].lower() + "-", parts[2][:-6]
            return found("download", parts[1], stem[len(base):] if stem.lower().startswith(base) else None, "crate")
        # what cargo asks for: index.crates.io/config.json's "dl" (https://static.crates.io/crates) + /NAME/VERSION/download
        if len(parts) == 4 and parts[0] == "crates" and parts[3] == "download":
            return found("download", parts[1], parts[2], "crate")
        if len(parts) == 6 and parts[:3] == ["api", "v1", "crates"] and parts[5] == "download":
            return found("download", parts[3], parts[4], "crate")
        if len(parts) == 4 and parts[:3] == ["api", "v1", "crates"]:
            return found("metadata", parts[3], form="api")
        if 2 <= len(parts) <= 3 and parts[0] not in ("api", "crates"):
            name = parts[-1].lower()
            layout = ["1"] if len(name) == 1 else ["2"] if len(name) == 2 else ["3", name[0]] if len(name) == 3 \
                else [name[:2], name[2:4]]
            if [part.lower() for part in parts[:-1]] == layout:
                return found("metadata", name, form="index")
        return None

    @staticmethod
    def go(parts, found, loose):
        if parts[:1] == ["cached-only"]:  # (the module proxy's own prefix: the same module, only if it has it)
            parts = parts[1:]
        if len(parts) >= 2 and parts[-1] == "@latest":
            return found("metadata", "/".join(parts[:-1]), form="latest")
        if len(parts) >= 3 and parts[-2] == "@v":
            module, last = "/".join(parts[:-2]), parts[-1]
            if last == "list":
                return found("metadata", module, form="list")
            if last.endswith(".info"):
                return found("metadata", module, last[:-5], "info")
            if last.endswith(".zip"):
                return found("download", module, last[:-4], "zip")
        return None

    @classmethod
    def rubygems(cls, parts, found, loose):
        if len(parts) == 2 and parts[0] in ("gems", "downloads") and parts[1].lower().endswith(".gem"):
            # NAME-VERSION[-PLATFORM].gem: the first field that begins like a version ends the name; a platform
            # may look like one too (universal-darwin-20), so every reading is looked up
            ways = cls.splits(parts[1][:-4])
            return found("download", ways[0][0], ways[0][1], "gem", ways[1:]) if ways else None
        if len(parts) == 2 and parts[0] == "info":
            return found("metadata", parts[1], form="info")
        if len(parts) == 4 and parts[:2] == ["api", "v1"] and parts[2] in ("versions", "gems") and \
                parts[3].endswith(".json"):
            return found("metadata", parts[3][:-5], form=parts[2])
        if len(parts) == 3 and parts[0] == "quick" and parts[2].endswith(".gemspec.rz"):
            ways = cls.splits(parts[2][:-11])
            return found("metadata", ways[0][0], ways[0][1], "gemspec") if ways else None
        return None

    @staticmethod
    def nuget(parts, found, loose):
        if len(parts) == 4 and parts[0] == "v3-flatcontainer" and parts[3].lower().endswith(".nupkg"):
            return found("download", parts[1], parts[2], "nupkg")
        if len(parts) == 3 and parts[0] == "v3-flatcontainer" and parts[2] == "index.json":
            return found("metadata", parts[1], form="versions")
        if len(parts) >= 4 and parts[0] == "v3" and parts[1].startswith("registration") and \
                (parts[3] == "index.json" or (parts[3] == "page" and parts[-1].endswith(".json"))):
            return found("metadata", parts[2], form="registration")
        # The older addresses, which NuGet's servers read without case: api/v2/package/NAME/VERSION, and without a
        # version the latest one (any advisory of the name then refuses); and where those send on to,
        # /packages/NAME.VERSION.nupkg (api.nuget.org, globalcdn.nuget.org).
        if len(parts) in (4, 5) and [part.lower() for part in parts[:3]] == ["api", "v2", "package"]:
            return found("download", parts[3], parts[4] if len(parts) == 5 else None, "nupkg")
        if len(parts) == 2 and parts[0].lower() == "packages" and parts[1].lower().endswith(".nupkg"):
            # NAME.VERSION: the version begins at a part that begins with a digit - a name may hold such a part too
            # (Lib.2.Core), so every reading is looked up
            stem = parts[1][:-6]
            ways = [(stem[:at], stem[at + 1:]) for at in range(1, len(stem) - 1)
                    if stem[at] == "." and stem[at + 1].isdigit()]
            return found("download", ways[0][0], ways[0][1], "nupkg", ways[1:]) if ways else None
        return None

    @staticmethod
    def maven(parts, found, loose):
        for root in PACKAGE_MAVEN_ROOTS:
            if tuple(parts[:len(root)]) == root:
                parts = parts[len(root):]
                break
        if len(parts) == 5 and re.fullmatch(r"[0-9a-f]{64}", parts[3]) and parts[4].startswith(parts[1] + "-"):
            # The plugin portal's own store (plugins-artifacts.gradle.org, where plugins.gradle.org/m2 redirects
            # to): GROUP/ARTIFACT/VERSION/SHA256/FILE, the group with its dots.
            parts = [*parts[0].split("."), parts[1], parts[2], parts[4]]
        if len(parts) >= 3 and parts[-1] == "maven-metadata.xml":
            if parts[-2][:1].isdigit():  # (a snapshot version's own: its builds, no versions of the artifact)
                return None
            return found("metadata", ".".join(parts[:-2]) + ":" + parts[-2], form="versions")
        if len(parts) < 4 or not parts[-1].startswith(parts[-3] + "-"):
            return None
        name, version, file = ".".join(parts[:-3]) + ":" + parts[-3], parts[-2], parts[-1].lower()
        if file.endswith(PACKAGE_MAVEN_SIDE_FILES):
            return None
        if file.endswith((".pom", ".module")):
            return found("metadata", name, version, "pom")
        return found("download", name, version, "artifact")

    @staticmethod
    def packagist(parts, found, loose):
        if len(parts) == 3 and parts[0] in ("p2", "packages", "p") and parts[2].endswith(".json"):
            stem = parts[2][:-5]
            return found("metadata", parts[1] + "/" + stem.split("~")[0].split("$")[0], form="dev" if "~" in stem else "p2")
        # Composer's archive of a version: GitHub's, named by the repository and the commit
        # (api.github.com/repos/OWNER/REPO/zipball/REF, which sends on to codeload.github.com/OWNER/REPO/legacy.zip/REF)
        # - REF a commit (whole or abbreviated), a tag, a branch, refs/tags/..., refs/heads/..., or none at all (the
        # default branch).
        archive = parts[1:] if parts[:1] == ["repos"] else parts
        if (len(archive) == 4 or (not loose and len(archive) >= 3)) and archive[2] in PACKAGE_ARCHIVE_KINDS:
            reply = found("download", archive[0] + "/" + archive[1], None, "dist")
            if reply and reply["kind"] == "download":
                reply["reference"] = "/".join(archive[3:])[:256]
                reply["repository"] = (archive[0] + "/" + archive[1]).lower()  # (at GitHub: PackageGuard.hold)
            return reply
        return None


def package_address(url):
    """(host, path) of the https URL of a download a registry's package list names (npm's dist.tarball): lower-case
    host, the path as servers read it; None for anything else."""
    if not isinstance(url, str) or len(url) > 2048:
        return None
    match = re.fullmatch(r"https?://([A-Za-z0-9.-]{1,253})(?::\d{1,5})?(/[^?#\s]{1,1500})(?:[?#]\S*)?", url.strip())
    return (match[1].lower().rstrip("."), normal_path(match[2])) if match else None


def package_repository(url, dist=False):
    """(host, "owner/repo") - lower case, without .git - of the repository URL names: a package's source.url of
    Packagist's answer (https only: what the proxy can see), or (DIST) its archive's address at GitHub
    (api.github.com/repos/OWNER/REPO/..., codeload.github.com/OWNER/REPO/...). None for anything else."""
    found = package_address(url)
    if not found:
        return None
    host, parts = found[0], [part for part in found[1].split("/") if part]
    if host == "api.github.com" and parts[:1] == ["repos"]:
        host, parts = "github.com", parts[1:3]
    elif host == "codeload.github.com":
        host, parts = "github.com", parts[:2]
    elif dist:
        return None
    if parts and parts[-1].lower().endswith(".git"):
        parts[-1] = parts[-1][:-4]
    if len(parts) < 2 or len(parts) > 8 or not parts[-1]:
        return None
    return host, "/".join(parts).lower()


def package_composer_name(data):
    """The Packagist package a composer.json (DATA: its bytes, or GitHub's JSON answer that holds them in base64)
    says it is - its "name", normalised - or None: no composer.json, or one without a package's name (a project
    that is no package of Packagist's, which takes none without it)."""
    try:
        document = json.loads(bytes(data)[:PACKAGE_COMPOSER_LIMIT])
        if isinstance(document, dict) and document.get("encoding") == "base64" and \
                isinstance(document.get("content"), str) and document.get("type") == "file":
            document = json.loads(base64.b64decode(document["content"]))
    except (ValueError, TypeError, RecursionError, UnicodeError):
        return None
    name = document.get("name") if isinstance(document, dict) else None
    return package_name("packagist", name) if isinstance(name, str) else None


def package_request(ecosystem, path, loose=False):
    """What a GET of PATH (normal_path: decoded, no query) asks ECOSYSTEM's registry for: {"ecosystem", "kind":
    "metadata" | "download", "name", "version" (None where the path names none), "form"}, or None for anything else
    (a search, a login, a file that is no package). A download is what brings code into the sandbox; a metadata
    answer is read for release dates and for whether the name exists. "also": [(name, version)] - the other packages
    the same path could name (a file name read another way, a module path below a prefix nobody named): looked up
    in the malicious lists too. LOOSE: a mirror or a registry of your own, whose packages are below a prefix this
    cannot know - the path is read from each of its parts on. A name longer than any registry's: {"kind":
    "unreadable"}, which is refused."""
    if ecosystem not in PACKAGE_ECOSYSTEMS:
        return None
    parts = [part for part in path.split("/") if part]
    limit = PACKAGE_LONG_NAME_LIMIT if ecosystem in PACKAGE_LONG_NAMES else PACKAGE_NAME_LIMIT
    reader = getattr(PackageShapes, ecosystem)

    def found(kind, name, version=None, form=None, also=()):
        clean = package_name(ecosystem, name)
        if not clean:
            if isinstance(name, str) and limit < len(name.strip()) <= 8192 and name.isprintable() and " " not in name:
                return {"ecosystem": ecosystem, "kind": "unreadable", "name": None, "version": None}
            return None
        reply = {"ecosystem": ecosystem, "kind": kind, "name": clean,
                 "version": package_version(ecosystem, version) if version else None, "form": form}
        others = []
        for other, its in also:
            pair = (package_name(ecosystem, other), package_version(ecosystem, its) if its else None)
            if pair[0] and pair != (reply["name"], reply["version"]) and pair not in others:
                others.append(pair)
        if others:
            reply["also"] = others[:32]
        return reply
    first, metadata = None, None
    for start in range(min(len(parts), 10) if loose else 1):
        got = reader(parts[start:], found, loose)
        if got is None:
            continue
        if got["kind"] == "metadata":
            metadata = metadata or got
        elif first is None:
            first = got
        elif got["kind"] == "download" and first["kind"] == "download":
            for pair in [(got["name"], got["version"]), *got.get("also", [])]:
                if pair != (first["name"], first["version"]) and pair not in first.setdefault("also", []) and \
                        len(first["also"]) < 32:
                    first["also"].append(pair)
    return first or metadata


def package_time(value):
    """The seconds since the epoch of a registry's time stamp (ISO 8601: 2026-11-05T10:00:00.000Z, with or without
    an offset), or None."""
    match = PACKAGE_TIME.match(value.strip()) if isinstance(value, str) else None
    if not match:
        return None
    year, month, day, hour, minute = (int(match[index]) for index in range(1, 6))
    second = int(match[6] or 0)
    if not (1970 <= year <= 9999 and 1 <= month <= 12 and 1 <= day <= 31 and hour < 24 and minute < 60 and second < 62):
        return None
    year -= month <= 2  # days from the civil date (the proleptic Gregorian calendar)
    era = year // 400
    of_era = year - era * 400
    of_year = (153 * (month + (-3 if month > 2 else 9)) + 2) // 5 + day - 1
    days = era * 146097 + of_era * 365 + of_era // 4 - of_era // 100 + of_year - 719468
    offset = 0
    zone = (match[7] or "Z").replace(":", "")
    if zone.upper() != "Z":
        offset = (int(zone[1:3]) * 3600 + int(zone[3:5]) * 60) * (-1 if zone[0] == "-" else 1)
    return days * 86400 + hour * 3600 + minute * 60 + second - offset


def package_times(found, status, data, content_type="", modified=None):
    """What a registry's answer (STATUS, the body DATA as sent: decoded already) to the metadata request FOUND
    (package_request) tells of the package: {"versions": {version: release time or None}, "created": the first
    release's time or None, "missing": the registry does not know the name}; None when it tells nothing (an HTML
    index, an answer that is not what the registry sends, a status that is neither). "dists": {commit: version} -
    the archives Packagist names for the versions (Composer fetches them from GitHub). MODIFIED: the answer's
    Last-Modified, which is the release date where the registry says no other (a Maven .pom). Never raises."""
    ecosystem, form, name = found["ecosystem"], found.get("form"), found["name"]
    if status in (404, 410):
        # A Go client asks for every prefix of an import path (github.com/x, github.com/x/y ...): its 404s are
        # no sign of a made-up name; nor are a Maven client's, which asks every repository it knows, or Composer's
        # for a package's development versions. A version's own file missing says nothing of the name either.
        named = ecosystem not in ("go", "maven") and not found.get("version") and form not in ("dev", "registration")
        return {"versions": {}, "created": None, "missing": True} if named else None
    if status != 200:
        return None
    versions, created, dists, repos, tarballs = {}, None, {}, set(), {}

    def take(version, stamp):
        version = package_version(ecosystem, version) if isinstance(version, str) else None
        if version is None or len(versions) >= 50000:
            return
        when = package_time(stamp)
        if when is None:
            versions.setdefault(version, None)
        elif versions.get(version) is None or when < versions[version]:
            versions[version] = when  # (a version's first file is its release)
    try:
        if ecosystem == "go" and form == "list":
            for line in data[:1 << 20].decode("utf-8", "replace").split():
                take(line, None)
        elif ecosystem == "crates" and form == "index":
            for line in data.splitlines():
                entry = json.loads(line) if line.strip() else None
                if isinstance(entry, dict):
                    take(entry.get("vers"), entry.get("pubtime"))
        elif ecosystem == "rubygems" and form == "info":  # the compact index: VERSION[-PLATFORM] DEPENDENCIES|...
            for line in data[:PACKAGE_METADATA_LIMIT].decode("utf-8", "replace").splitlines():
                if line and line != "---" and line[0].isdigit():
                    take(line.split(" ", 1)[0].split("-", 1)[0], None)
        elif ecosystem == "rubygems" and form == "gemspec":
            return None
        elif ecosystem == "maven" and form == "versions":
            for version in re.findall(r"<version>\s*([^<\s]{1,128})\s*</version>", data[:4 << 20].decode("utf-8", "replace")):
                take(version, None)
        elif ecosystem == "maven":  # a .pom, a .module: the day it came to the repository is all it says
            when = None
            with contextlib.suppress(Exception):
                import email.utils
                when = email.utils.parsedate_to_datetime(modified).timestamp() if modified else None
            if when is None or not found.get("version"):
                return None
            versions[found["version"]] = int(when)
            return {"versions": versions, "created": None, "missing": False, "partial": True}
        else:
            if ecosystem == "pypi" and form == "simple" and "json" not in str(content_type).lower():
                return None  # the HTML index: it says no dates
            document = json.loads(data)
            if ecosystem == "rubygems":  # api/v1/versions/NAME.json: a list; api/v1/gems/NAME.json: the newest
                for entry in document if isinstance(document, list) else [document]:
                    if isinstance(entry, dict):
                        take(entry.get("number") or entry.get("version"),
                             entry.get("created_at") or entry.get("version_created_at"))
                if not isinstance(document, list):
                    return {"versions": versions, "created": None, "missing": False, "partial": True}
                document = {}
            if not isinstance(document, dict):
                return None
            if ecosystem == "npm":
                times = document.get("time")
                if not isinstance(times, dict):
                    # the abbreviated document (no "time"): the versions exist, their dates are not said
                    for version in list(document.get("versions") or {})[:50000] \
                            if isinstance(document.get("versions"), dict) else ():
                        take(version, None)
                else:
                    created = package_time(times.get("created"))
                    for version, stamp in times.items():
                        if version not in ("created", "modified"):
                            take(version, stamp)
                if found.get("named") and isinstance(document.get("versions"), dict):
                    # A registry you named: where it says each version is downloaded (dist.tarball) - its own
                    # shape of address is then that package and version (PackageGuard.attributed).
                    for version, info in list(document["versions"].items())[:20000]:
                        dist = info.get("dist") if isinstance(info, dict) else None
                        where = package_address(dist.get("tarball")) if isinstance(dist, dict) else None
                        version = package_version("npm", version) if isinstance(version, str) else None
                        if where and version:
                            tarballs[where] = version
            elif ecosystem == "pypi" and form == "simple":
                for entry in document.get("files") or []:
                    if isinstance(entry, dict) and isinstance(entry.get("filename"), str):
                        take(package_file_version(name, entry["filename"]), entry.get("upload-time"))
                for version in document.get("versions") or []:
                    take(version, None)
            elif ecosystem == "pypi":
                releases = document.get("releases") if isinstance(document.get("releases"), dict) else {}
                for version, files in releases.items():
                    for entry in files if isinstance(files, list) else ():
                        if isinstance(entry, dict):
                            take(version, entry.get("upload_time_iso_8601") or entry.get("upload_time"))
                info = document.get("info") if isinstance(document.get("info"), dict) else {}
                for entry in document.get("urls") or [] if not releases else []:
                    if isinstance(entry, dict):
                        take(info.get("version"), entry.get("upload_time_iso_8601") or entry.get("upload_time"))
                if not releases:
                    return {"versions": versions, "created": None, "missing": False, "partial": True}
            elif ecosystem == "crates":
                crate = document.get("crate") if isinstance(document.get("crate"), dict) else {}
                created = package_time(crate.get("created_at"))
                for entry in document.get("versions") or []:
                    if isinstance(entry, dict):
                        take(entry.get("num"), entry.get("created_at"))
            elif ecosystem == "go":
                take(document.get("Version"), document.get("Time"))
                return {"versions": versions, "created": None, "missing": False, "partial": True}
            elif ecosystem == "nuget" and form == "versions":
                for version in document.get("versions") or []:
                    take(version, None)
            elif ecosystem == "nuget":  # the registration index, or one page of it
                pages = document.get("items") if isinstance(document.get("items"), list) else []
                whole = "catalogEntry" not in (pages[0] if pages and isinstance(pages[0], dict) else {})
                for page in pages if whole else [document]:
                    for leaf in page.get("items") or [] if isinstance(page, dict) else []:
                        entry = leaf.get("catalogEntry") if isinstance(leaf, dict) else None
                        if isinstance(entry, dict) and str(entry.get("published", ""))[:4] != "1900":  # (unlisted)
                            take(entry.get("version"), entry.get("published"))
                # (a large package's index names its pages, which are read as they pass: never the whole of it)
                if not whole or any(isinstance(page, dict) and "items" not in page for page in pages):
                    return {"versions": versions, "created": None, "missing": False, "partial": True}
            elif ecosystem == "packagist":
                packages = document.get("packages") if isinstance(document.get("packages"), dict) else {}
                entries = packages.get(name) or next(
                    (value for key, value in packages.items() if package_name("packagist", key) == name), [])
                for entry in entries.values() if isinstance(entries, dict) else entries if isinstance(entries, list) else []:
                    if not isinstance(entry, dict):
                        continue
                    take(entry.get("version"), entry.get("time"))
                    dist = entry.get("dist") if isinstance(entry.get("dist"), dict) else {}
                    version = package_version("packagist", entry.get("version"))
                    reference = dist.get("reference")
                    if version and isinstance(reference, str) and re.fullmatch(r"[0-9a-fA-F]{7,64}", reference) and \
                            len(dists) < 4096:
                        dists[reference.lower()] = version
                    # The repository that delivers the same package by Git (Composer falls back to it when the
                    # archive fails): source.url, and the archive's own repository at GitHub.
                    source = entry.get("source") if isinstance(entry.get("source"), dict) else {}
                    for repository in (package_repository(source.get("url")) if source.get("type", "git") == "git"
                                       else None, package_repository(dist.get("url"), dist=True)):
                        if repository and len(repos) < 16:
                            repos.add(repository)
                if form == "dev":
                    return {"versions": versions, "created": None, "missing": False, "partial": True, "dists": dists,
                            "repos": repos}
    except (ValueError, TypeError, AttributeError, RecursionError, UnicodeError):
        return None
    known = [when for when in versions.values() if when is not None]
    # The first release is the package's: PyPI lists every file with its date; crates.io's index says dates only for
    # newer releases (a package is not young because its old releases have none).
    if created is None and known and (ecosystem == "pypi" or len(known) == len(versions)):
        created = min(known)
    return {"versions": versions, "created": created, "missing": False, **({"dists": dists} if dists else {}),
            **({"repos": repos} if repos else {}), **({"tarballs": tarballs} if tarballs else {})}


def package_settings(value, report=False):
    """VALUE (a ruleset's "packages" section) checked and as it is kept: only the keys it sets; ValueError says what
    it takes. REPORT: "malicious": "report" is taken - the security mode open's own defaults and what the launcher made
    of them (proxy.json, a change of the mode), never a ruleset's."""
    days = value.get("min_age_days", 0) if isinstance(value, dict) else None
    allowed = PACKAGE_MALICIOUS if report else PACKAGE_MALICIOUS[1:]
    if not isinstance(value, dict) or not value or set(value) - PACKAGE_KEYS or \
            value.get("malicious", "deny") not in allowed or \
            value.get("min_age", "ask") not in PACKAGE_DECISIONS or \
            value.get("new_names", "report") not in PACKAGE_DECISIONS or isinstance(days, bool) or \
            not isinstance(days, int) or not PACKAGE_AGE_RANGE[0] <= days <= PACKAGE_AGE_RANGE[1]:
        raise ValueError(f'"packages" takes "malicious" ({", ".join(allowed)}), "min_age" and "new_names" '
                         f'({", ".join(PACKAGE_DECISIONS)}) and "min_age_days" ({PACKAGE_AGE_RANGE[0]} to '
                         f'{PACKAGE_AGE_RANGE[1]}; 0: no age check)')
    return dict(value)


def package_decisions(sections, base=None):
    """The package guard's settings of a run: BASE (default PACKAGE_DEFAULTS) with every one of SECTIONS ([(who,
    "packages" section)], the rulesets' and the mode's) weighed in - the strictest decision and the longest minimum
    age win, so that no ruleset widens another; "by": who decided each key that is not the default's."""
    result, by = dict(base or PACKAGE_DEFAULTS), {}
    orders = {"malicious": PACKAGE_MALICIOUS, "min_age": PACKAGE_DECISIONS, "new_names": PACKAGE_DECISIONS}
    for who, section in sections:
        if not isinstance(section, dict):
            continue
        for key, value in section.items():
            if key == "min_age_days":
                stricter = isinstance(value, int) and not isinstance(value, bool) and value > result[key]
            else:
                order = orders.get(key, ())
                stricter = value in order and order.index(value) > order.index(result[key])
            if stricter:
                result[key], by[key] = value, str(who)
    return {**result, "by": by}


class PackageList:
    """One ecosystem's malicious packages, as the host's offline copy holds them (packages.py writes it): lines
    NAME<TAB>ADVISORY<TAB>VERSIONS sorted by their bytes, VERSIONS "*" (every version) or, separated by commas,
    versions and ranges (">=1.95.6 <1.95.8": PackageVersions.within). ADVISORY: OSV's id (MAL-...), or DATADOG for an
    entry of Datadog's dataset. Looked up in place (mapped, a binary search): no load time, no memory of the
    proxy's own. PROBLEM: why this list could not be searched as the copy's manifest describes it ("no list": not
    there or empty; "damaged": not the bytes the manifest names) - a download is then said to be unchecked."""

    def __init__(self, data=b"", problem=None):
        self.data, self.problem = data, problem

    @classmethod
    def open(cls, path, sha256=None):
        """The list in the file PATH; an empty one when it is not there or cannot be mapped. SHA256: what the copy's
        manifest says its bytes are - another list is searched all the same, and says "damaged"."""
        import mmap
        try:
            with open(path, "rb") as stream:
                data = mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ)
        except (OSError, ValueError):  # (missing, unreadable, empty: nothing to map)
            return cls(problem="no list" if sha256 != hashlib.sha256(b"").hexdigest() else None)
        return cls(data, "damaged" if sha256 and hashlib.sha256(data).hexdigest() != sha256 else None)

    def __len__(self):
        return len(self.data)

    def find(self, name):
        """[(advisory, versions)] of the package NAME (normalised): VERSIONS None for every version, else a set."""
        if not PACKAGE_NAME.fullmatch(name):  # (a name with a tab or a line break would match part of a line)
            return []
        data, key, found = self.data, name.encode("ascii") + b"\t", []
        low, high = 0, len(data)
        while low < high:
            middle = (low + high) // 2
            start = data.rfind(b"\n", 0, middle) + 1
            end = data.find(b"\n", start)
            end = len(data) if end < 0 else end
            if data[start:end] < key:
                low = end + 1
            else:
                high = start
        while low < len(data):
            end = data.find(b"\n", low)
            end = len(data) if end < 0 else end
            line = data[low:end]
            if not line.startswith(key):
                break
            advisory, _, versions = line[len(key):].decode("utf-8", "replace").partition("\t")
            found.append((advisory, None if versions.strip() in ("*", "") else set(versions.strip().split(","))))
            low = end + 1
        return found


def open_package_lists(directory=None, copy=None):
    """{ecosystem: PackageList} of the offline copy in DIRECTORY (PACKAGES_DIR: the launcher's mount). The proxy
    opens them before it gives up its privileges; an ecosystem without a file has an empty list, which says so
    (PackageList.problem), as does one that is not what the copy's manifest (osv-malicious.json) names: changed
    after the sync, cut, emptied. An ecosystem the manifest does not list (a copy in the older format: npm, PyPI,
    crates.io and Go) has "no list". Every list is "damaged" - searched all the same - where the manifest itself
    cannot be what was synced (review 3, B10: the proxy said less than `packages status`): it is there and cannot be
    read, or - COPY, proxy.json's "packages"."copy": what the start found on the host, where the signature can be
    checked - the start found the copy damaged ("problem"), or the manifest is not the one the start read
    ("manifest_sha256")."""
    directory = Path(directory) if directory is not None else PACKAGES_DIR
    named, data, broken = None, None, False
    with contextlib.suppress(OSError):
        data = (directory / "osv-malicious.json").read_bytes()[:1 << 20]
    with contextlib.suppress(ValueError, RecursionError, TypeError):
        document = json.loads(data)
        named = document["files"] if isinstance(document, dict) and isinstance(document.get("files"), dict) else None
    if data is not None and named is None:
        broken = True  # (a manifest that is none: nothing says what the lists should be)
    if isinstance(copy, dict):
        wanted = copy.get("manifest_sha256")
        if copy.get("problem") or (isinstance(wanted, str) and
                                   (data is None or hashlib.sha256(data).hexdigest() != wanted.lower())):
            broken = True
    lists = {}
    for ecosystem in PACKAGE_ECOSYSTEMS:
        entry = named.get(f"{ecosystem}.list") if named is not None else None
        digest = entry.get("sha256") if isinstance(entry, dict) and isinstance(entry.get("sha256"), str) else None
        if named is not None and digest is None:
            lists[ecosystem] = PackageList(problem="no list")
        else:
            lists[ecosystem] = PackageList.open(directory / f"{ecosystem}.list", digest)
        if broken and lists[ecosystem].problem is None:
            lists[ecosystem].problem = "damaged"
    return lists


class PackageGuard:
    """The package guard of one run's proxy: CONFIG is proxy.json's "packages" (package_decisions and "allow": the
    run's and the project's allow-list entries, "registries": more hosts by ecosystem), LISTS the malicious packages
    (open_package_lists)."""

    def __init__(self, config, lists=None, clock=time.time):
        config = config if isinstance(config, dict) else {}
        # The launcher's settings, each taken only as what it can be (anything else: the default).
        given = {key: config[key] for key in PACKAGE_KEYS if key in config}
        self.settings = dict(PACKAGE_DEFAULTS)
        for key, value in given.items():
            with contextlib.suppress(ValueError):
                self.settings.update(package_settings({key: value}, report=True))
        self.by = config.get("by") if isinstance(config.get("by"), dict) else {}
        # The run's decisions per kind (--decide: young-packages, new-packages), changed live by set_decided.
        self.decided = {}
        with contextlib.suppress(ValueError):
            self.decided = {key: value for key, value in decide_settings(config.get("decide") or {}).items()
                            if key in DECIDE_OF_CHECK.values()}
        days = config.get("new_name_days")
        self.new_name_days = days if isinstance(days, int) and not isinstance(days, bool) and 0 < days <= 3650 \
            else PACKAGE_NEW_NAME_DAYS
        # {host: [(prefix parts, ecosystem, loose)]}: the registries, then the public mirrors, then those of the run
        # ("registries": {"HOST[/PREFIX]": ecosystem}, --package-registry), each kind with its longest prefix first.
        # What the guard knows stays what it is: a run cannot name npm's registry (or a path of it) another
        # ecosystem's, which would read its packages under names no list has.
        self.registries = {}
        named = {}  # (each entry taken as what it can be: the launcher refused what is none)
        for where, ecosystem in (config.get("registries") if isinstance(config.get("registries"), dict) else {}).items():
            with contextlib.suppress(ValueError):
                named.update(package_registries({where: ecosystem}))
        for source, loose in ((PACKAGE_REGISTRIES, False), (PACKAGE_MIRRORS, True), (named, True)):
            added = {}
            for where, ecosystem in source.items():
                match = PACKAGE_REGISTRY.fullmatch(where.strip().lower().rstrip("/")) if isinstance(where, str) else None
                if match and ecosystem in PACKAGE_ECOSYSTEMS:
                    prefix = tuple(part for part in match[2].split("/") if part)
                    added.setdefault(match[1], []).append((prefix, ecosystem, loose))
            for host, entries in added.items():
                self.registries[host] = [*self.registries.get(host, []), *sorted(entries, key=lambda e: -len(e[0]))]
        self.full_metadata = config.get("npm_full_metadata", True) is not False
        self.allowed = set()
        for entry in config.get("allow") or []:
            with contextlib.suppress(ValueError):
                self.allowed.add(package_spec(entry))
        self.lists = lists if lists is not None else open_package_lists(config.get("lists"), config.get("copy"))
        self.clock, self.lock = clock, threading.Lock()
        # (reading: metadata answers kept while they pass; parsing: one of them read at a time)
        self.reading, self.parsing = threading.BoundedSemaphore(PACKAGE_READING), threading.Lock()
        self.known, self.versions, self.passed = collections.OrderedDict(), 0, collections.OrderedDict()
        self.dists, self.roots, self.told = collections.OrderedDict(), None, set()
        # Composer's Git fallback: {repository: (packages)} and {package: (repositories)} as Packagist's answers
        # named them, {repository: what was refused} of the archives refused in this run (hold); and the download
        # addresses a registry you named said for its packages ({(host, path): (ecosystem, name, version)}).
        self.repos, self.repo_names, self.held = collections.OrderedDict(), collections.OrderedDict(), \
            collections.OrderedDict()
        self.tarballs = collections.OrderedDict()
        # {(repository, reference): the package GitHub's composer.json there names, or False for none}: asked once
        # (resolved), and the hosts whose archives the human let pass not judged for the run (package_gate).
        self.archives, self.unjudged_allowed = collections.OrderedDict(), set()
        # {(package, version)}: what passed in this run - a young version the human said yes to is not asked about
        # again when Git fetches its repository (repository), nor is the fetch after a clone's first request.
        self.cleared = collections.OrderedDict()
        self.named = {PACKAGE_REGISTRY.fullmatch(where.strip().lower().rstrip("/"))[1] for where in named
                      if isinstance(where, str) and PACKAGE_REGISTRY.fullmatch(where.strip().lower().rstrip("/"))}
        # "audit": [{"name", ...settings}] - the audit rulesets' sections, which decide nothing and are recorded.
        self.audits = [{"name": str(source.get("name") or "rules"),
                        "settings": {**PACKAGE_DEFAULTS, **{key: source[key] for key in PACKAGE_KEYS if key in source}}}
                       for source in config.get("audit") or [] if isinstance(source, dict)]
        memory_part("package dates kept", lambda: self.versions)
        memory_shedder("package dates", self.forget)

    def registry(self, names, path):
        """(ecosystem, the path below the registry's prefix, loose) for a request of PATH (normal_path) to the host
        NAMES (the server's verified name, the Host header's), or None where that is no registry. LOOSE: a mirror or
        a registry of yours, read from every part of the path on (package_request)."""
        parts = [part for part in path.split("/") if part]
        for name in names:
            for prefix, ecosystem, loose in self.registries.get(name, ()):
                if [part.lower() for part in parts[:len(prefix)]] == list(prefix):
                    return ecosystem, "/" + "/".join(parts[len(prefix):]) if parts[len(prefix):] else "", loose
        return None

    def ecosystem(self, names):
        """The ecosystem of the registry among NAMES, wherever on that host it is, or None."""
        for name in names:
            for _, ecosystem, _ in self.registries.get(name, ()):
                return ecosystem
        return None

    def unchecked(self, ecosystem):
        """Why a download of ECOSYSTEM is not looked up in the malicious lists as it should be - "no list" (no copy
        on this machine, or none of this ecosystem), "damaged" (the list is not the one the copy's manifest names) -
        or None."""
        found = self.lists.get(ecosystem)
        if found is None or (not len(found) and found.problem is None):
            return "no list"
        return found.problem

    @staticmethod
    def source(advisory):
        """Where an entry of the lists comes from, by its advisory: "datadog" (Datadog's
        malicious-software-packages-dataset) or "osv" (an advisory of osv.dev: MAL-..., GHSA-...)."""
        return "datadog" if str(advisory).upper().startswith(PACKAGE_DATADOG) else "osv"

    def malicious(self, ecosystem, name, version):
        """The advisory that lists VERSION of NAME as malicious (a version that is not known: any of the name's).
        A MAL- advisory comes first, then another of osv.dev (GHSA-...: it can be looked up), then Datadog's entry
        for the same version."""
        hit = None
        for advisory, versions in self.lists.get(ecosystem, PackageList()).find(name):
            if PackageVersions.listed(ecosystem, version, versions):
                advisory = advisory if PACKAGE_ADVISORY.fullmatch(advisory) else "MAL-?"
                if advisory.upper().startswith("MAL-"):
                    return advisory
                rank = 1 if self.source(advisory) == "osv" else 2
                if hit is None or rank < hit[0]:
                    hit = (rank, advisory)
        return hit[1] if hit else None

    @staticmethod
    def tagged(reference):
        """The version an archive's REFERENCE names where it says it is a tag (refs/tags/v3.4.0: 3.4.0), else None -
        a commit, a branch, or a bare name that GitHub reads as a tag or as a branch."""
        if not reference.startswith("refs/tags/"):
            return None
        version = package_version("packagist", reference[len("refs/tags/"):])
        return version if version and PackageVersions.key("packagist", version) is not None else None

    def resolved(self, found, fetch=None, github=True):
        """FOUND (package_request) as the package it is: an archive of GitHub (Composer's download: "form" dist)
        becomes the version Packagist's answer named for that commit (so a clean version of a package with a listed
        one passes; an abbreviated commit is every commit that begins so). A reference no answer named - a tag, a
        branch, a commit of a lock file (`composer install` asks Packagist nothing: review B1) - is judged by name:
        the repository's own where that is a listed package, the packages Packagist's answers named for the
        repository, and - FETCH given - the package the repository's own composer.json at that reference names,
        which the guard asks GitHub for (FETCH(repository, reference) -> (status, body): the one request the guard
        makes itself, to the server the archive comes from, naming what the agent's request names). The version is
        then not told (any advisory of the name refuses) unless the reference says its tag (tagged). A repository
        that holds a listed Go module is that module (GITHUB: the archive is GitHub's). Where GitHub did not answer,
        the archive is {"kind": "unjudged", "ask": True}: said and asked about, never passed silently. Anything that
        is no listed package is no package at all (None): GitHub serves archives of everything. Anything but an
        archive is returned as it is."""
        if not found or found.get("form") != "dist" or found.get("kind") != "download":
            return found
        reference, repository = str(found.get("reference") or ""), found.get("repository")
        commit, listed = reference.lower(), self.lists.get("packagist", PackageList())
        with self.lock:
            known = self.dists.get(commit)
            if not known and re.fullmatch(r"[0-9a-f]{7,39}", commit):
                known = tuple(dict.fromkeys(pair for full, pairs in self.dists.items() if full.startswith(commit)
                                            for pair in pairs))[:4 * PACKAGE_DIST_NAMES]
            named = self.repos.get(("github.com", repository), ()) if repository and github else ()
            looked = self.archives.get((repository, commit))
        if known:
            # The version Packagist named for the commit - of every package that named it; and where none of them is
            # the repository's own name, that name too (a listed package's repository is not renamed by an answer).
            also = [*known[1:], *([] if any(name == found["name"] for name, _ in known) else [(found["name"], None)])]
            return {**found, "name": known[0][0], "version": known[0][1], "also": also}
        version = self.tagged(reference)
        names = [name for name in dict.fromkeys([found["name"], *named, *([looked] if looked else [])])
                 if listed.find(name)]
        if names:
            return {**found, "name": names[0], "version": version,
                    **({"also": [(name, version) for name in names[1:]]} if names[1:] else {})}
        # (live re-check H5) A reference that reads as a version Packagist's answer named for the repository's
        # package is that version - an archive by its tag is judged as the one by its commit (its age too). Any
        # other reference of a repository whose archive was refused in this run is the refused package while it
        # is (hold): a branch or a tag would deliver what was just refused.
        tag = package_version("packagist", reference[len("refs/tags/"):] if reference.startswith("refs/tags/")
                              else reference)
        with self.lock:
            said = next((name for name in dict.fromkeys([found["name"], *named])
                         if tag and tag in (self.known.get(("packagist", name)) or {"versions": ()})["versions"]), None)
            held = self.held.get(("github.com", repository.lower())) if repository and github else None
        if said:
            return {**found, "name": said, "version": tag}
        # (where nothing else says which package the archive is)
        nothing = {**found, "name": held["name"], "version": held["version"], "held": held} if held else None
        module = self.module(["github.com"], repository.split("/")) if repository and github else None
        if module:
            return module
        if named or looked is not None or not len(listed) or fetch is None or not repository or not github:
            return nothing  # (Packagist or GitHub said which package it is, and that is none on the list)
        try:
            status, data = fetch(repository, reference)
            why = f"GitHub answered {int(status)}"
        except Exception as exc:  # noqa: BLE001 - whatever the question fails by: not judged, and said
            status, data, why = None, b"", f"{type(exc).__name__}: {exc}"
        if status not in (200, 404):
            return nothing or {"ecosystem": "packagist", "kind": "unjudged", "name": None, "version": None, "ask": True,
                    "registry": "github.com", "repository": repository, "why": printable_text(why, 160)}
        name = (package_composer_name(data) if status == 200 else None) or False
        with self.lock:
            self.archives[(repository, commit)] = name
            while len(self.archives) > PACKAGE_ARCHIVES:
                self.archives.popitem(last=False)
        if name and listed.find(name):
            return {**found, "name": name, "version": version, "named_by": "composer.json"}
        return nothing

    def archived(self, names, path):
        """GitHub's own page address of a repository's archive - github.com/OWNER/REPO/archive/REF.zip (.tar.gz),
        which it sends on to codeload.github.com - at PATH (normal_path) of the host NAMES, as package_request reads
        codeload's; None for anything else."""
        parts = [part for part in path.split("/") if part]
        if "github.com" not in names or len(parts) < 4 or parts[2] != "archive":
            return None
        reference = "/".join(parts[3:])
        end = next((end for end in (".tar.gz", ".zip", ".tgz") if reference.lower().endswith(end)), None)
        if end is None or len(reference) == len(end):
            return None
        return package_request("packagist", f"/{parts[0]}/{parts[1]}/zip/{reference[:-len(end)]}")

    def attributed(self, names, path):
        """The download a registry you named said is at PATH (normal_path) of the host NAMES - its package list's
        own address for a version (npm's dist.tarball: learn) - as package_request answers, or None."""
        if not self.tarballs:
            return None
        with self.lock:
            known = next((self.tarballs[(name, path)] for name in names if (name, path) in self.tarballs), None)
        if not known:
            return None
        return {"ecosystem": known[0], "kind": "download", "name": known[1], "version": known[2], "form": "tarball"}

    def unjudged(self, names, path, ecosystem):
        """A request to a registry you named (--package-registry) that reads as a download - by what it ends with -
        and that the guard can attribute to no package: {"kind": "unjudged", "registry"}, which passes and is said
        once per run and registry (never silent: review L2); None for anything else."""
        host = next((name for name in names if name in self.named), None)
        if host is None or not path.lower().endswith(PACKAGE_DOWNLOAD_ENDS):
            return None
        return {"ecosystem": ecosystem, "kind": "unjudged", "name": None, "version": None, "registry": host}

    def repositories(self, found):
        """The repositories that deliver the Packagist package of the archive FOUND by Git: its own at GitHub and
        those Packagist's answers named for it."""
        repos = {("github.com", found["repository"])} if found.get("repository") else set()
        with self.lock:
            repos |= set(self.repo_names.get(found.get("name"), ()))
        return repos

    def hold(self, found, check, reason):
        """The archive FOUND of a Packagist package was refused (by the guard, or by the human's no): the
        repositories that would deliver the same package are refused for the run with the same REASON (CHECK: its
        rule) - Composer's own fall back from the archive to `git clone` (review L1). Until release()."""
        if found.get("ecosystem") != "packagist" or found.get("form") != "dist":
            return
        what = {"name": found.get("name"), "version": found.get("version"), "check": check, "reason": str(reason)}
        repos = self.repositories(found)
        with self.lock:
            for repository in repos:
                self.held[repository] = what
                self.held.move_to_end(repository)
            while len(self.held) > PACKAGE_HELD:
                self.held.popitem(last=False)

    def release(self, found):
        """The archive FOUND passed after all (the human allowed it, an allow-list entry): its repositories are
        no longer refused."""
        if found.get("ecosystem") != "packagist" or found.get("form") not in ("dist", "vcs"):
            return
        with self.lock:
            self.cleared[(found.get("name"), found.get("version"))] = True
            while len(self.cleared) > PACKAGE_HELD:
                self.cleared.popitem(last=False)
        if found.get("form") != "dist" or not self.held:
            return
        repos = self.repositories(found)
        with self.lock:
            for repository in [key for key, what in self.held.items()
                               if key in repos or what.get("name") == found.get("name")]:
                del self.held[repository]

    def repository(self, names, parts):
        """Git's request for the repository PARTS of the host NAMES, as a Packagist package: one on the list of
        known malicious packages (by what Packagist's answers named as its repository, or - at GitHub - by the
        repository's own name, as its archive is told: resolved) is that package, every version; one whose archive
        was refused in this run (hold) is that package and version, "held"; one that Packagist's answers named for
        a package with a release younger than the minimum age is that release ("young"). None for any other."""
        joined = "/".join(parts).lower()
        keys = [(name, joined) for name in names]
        with self.lock:
            packages = [package for key in keys for package in self.repos.get(key, ())]
            held = next((self.held[key] for key in keys if key in self.held), None)
        listed = self.lists.get("packagist", PackageList())
        if len(listed):
            own = package_name("packagist", joined) if len(parts) == 2 and "github.com" in names else None
            for package in [*packages, *([own] if own else [])]:
                if listed.find(package):
                    return {"ecosystem": "packagist", "kind": "download", "name": package, "version": None,
                            "form": "vcs"}
        if held:
            return {"ecosystem": "packagist", "kind": "download", "name": held["name"], "version": held["version"],
                    "form": "vcs", "held": held}
        # (live re-check H5) Git first, before any archive (`--prefer-source`): the repository Packagist's answers
        # of this run named for a package with a release younger than the minimum age delivers that release - the
        # youngest is the package judged ("young": Git names no version), unless it passed in this run already.
        limit, now = self.settings["min_age_days"], self.clock()
        with self.lock:
            for package in packages if limit else ():
                dated = [(when, version) for version, when in
                         (self.known.get(("packagist", package)) or {"versions": {}})["versions"].items()
                         if when is not None]
                when, version = max(dated, default=(None, None))
                if version and self.days(when, now) < limit and (package, version) not in self.cleared:
                    return {"ecosystem": "packagist", "kind": "download", "name": package, "version": version,
                            "form": "vcs", "young": True}
        return None

    def modules(self):
        """{lower-case path: the listed module} of Go's list, read once (the list is small)."""
        with self.lock:
            if self.roots is None:
                names_of = {}
                for line in bytes(self.lists.get("go", PackageList()).data[:8 << 20]).split(b"\n"):
                    module = line.split(b"\t", 1)[0].decode("ascii", "replace")
                    if module:
                        names_of.setdefault(module.lower(), module)
                self.roots = names_of
            return self.roots

    def module(self, names, parts, exact=False):
        """The listed Go module the repository PARTS (its path) of the host NAMES holds, as {"ecosystem": "go",
        "kind": "download", "form": "vcs", "name": the listed module, "version": None}, or None: the module's own
        path, one below it (a repository of several modules) or the repository of a module below it. EXACT: only
        the module of exactly that path, or its /vN - a path too short to be a repository of its own (HOST/NAME)."""
        for name in names:
            wanted = "/".join([name, *parts]).lower()
            for lower, module in self.modules().items():
                if lower == wanted or (re.fullmatch(r"/v\d+", lower[len(wanted):]) and lower.startswith(wanted)) or \
                        (not exact and (lower.startswith(wanted + "/") or wanted.startswith(lower + "/"))):
                    return {"ecosystem": "go", "kind": "download", "name": module, "version": None, "form": "vcs"}
        return None

    def vcs(self, names, target, method="GET"):
        """A Go module fetched without the module proxy (GOPROXY=direct, or proxy.golang.org answered 404 or 410 and
        Go went on to the repository): TARGET, a GET to the host NAMES, is Git's first request for a repository
        (.../info/refs?service=git-upload-pack) or Go's question where a path's code is (?go-get=1) and that
        repository holds a module on the list - {"ecosystem": "go", "kind": "download", "form": "vcs", "name": the
        listed module, "version": None} - else None. Only the name can be judged there (Git names no version): any
        advisory of the module refuses it, whatever fetches it. The query is read as servers read it (decoded:
        service=git%2Dupload%2Dpack); Go's question is also judged for a path of one part or none (HOST/NAME, a
        vanity path: review B3) where exactly that is a listed module."""
        path, _, query = target.partition("?")
        fields = [urllib.parse.unquote_plus(field) for field in query.split("#")[0].split("&")]
        git = "service=git-upload-pack" in fields
        path = normal_path(path)
        post = method == "POST" and path.endswith("/git-upload-pack")  # (the fetch itself, after info/refs)
        if method != "GET" and not post:
            return None
        if not names or not (git or post or "go-get=1" in fields):
            return None
        go = len(self.lists.get("go", PackageList()))
        if not go and not self.repos and not self.held and not len(self.lists.get("packagist", PackageList())):
            return None
        parts = [part for part in path.split("/") if part]
        if git:
            if parts[-2:] != ["info", "refs"]:
                return None
            parts = parts[:-2]
        elif post:
            parts = parts[:-1]
        if parts and parts[-1].lower().endswith(".git"):
            parts[-1] = parts[-1][:-4]
        if len(parts) < 2:
            return None if git or post else self.module(names, parts, exact=True)
        if git or post:
            # A Packagist package's repository (Composer falls back to it when its archive is refused): L1
            found = self.repository(names, parts)
            if found:
                return found
        return self.module(names, parts)

    def first(self, what):
        """True the first time WHAT (anything that can be a set's member) is asked about in this run: what is told
        once and not with every download."""
        with self.lock:
            if what in self.told:
                return False
            self.told.add(what)
            return True

    def read(self, found, status, pieces, size, headers):
        """The registry answered the metadata request FOUND with STATUS and a body of SIZE bytes (PIECES, as sent: kept
        only up to PACKAGE_METADATA_LIMIT): unpack it and keep what it says (learn), one answer at a time. What is
        worth telling of it: learn's news, or {"unread": why} for a body the guard could not read."""
        data = b""
        if status == 200:
            if size > PACKAGE_METADATA_LIMIT:
                return {"unread": "larger than the guard reads"}
            with self.parsing:
                data = self.body(b"".join(pieces), headers)
                del pieces[:]
                if data is None:
                    return {"unread": "an encoding the guard does not read"}
                return self.learn(found, status, data, header(headers, "content-type") or "",
                                  header(headers, "last-modified"))
        return self.learn(found, status, data, header(headers, "content-type") or "")

    def learn(self, found, status, data, content_type="", modified=None):
        """Keep what the registry's answer to the metadata request FOUND says (package_times); returns what is new
        to tell: {"missing": True} the first time a name is not there, {"new_name_days": N} the first time a
        package turns out younger than new_name_days, else {}."""
        told = package_times(found, status, data, content_type, modified)
        if told is None:
            return {}
        key, now = (found["ecosystem"], found["name"]), self.clock()
        with self.lock:
            for reference, version in (told.get("dists") or {}).items():
                # Every package that names the commit is kept (a few): a second package pointing at the commit of a
                # listed version takes nothing away from the first.
                pair, kept = (found["name"], version), self.dists.get(reference, ())
                self.dists[reference] = kept if pair in kept else (*kept, pair)[-PACKAGE_DIST_NAMES:]
                self.dists.move_to_end(reference)
            while len(self.dists) > PACKAGE_DISTS:
                self.dists.popitem(last=False)
            for repository in told.get("repos") or ():
                kept = self.repos.get(repository, ())
                self.repos[repository] = kept if found["name"] in kept else (*kept, found["name"])[-PACKAGE_DIST_NAMES:]
                self.repos.move_to_end(repository)
                kept = self.repo_names.get(found["name"], ())
                self.repo_names[found["name"]] = kept if repository in kept else (*kept, repository)[-8:]
                self.repo_names.move_to_end(found["name"])
            for table in (self.repos, self.repo_names):
                while len(table) > PACKAGE_REPOS:
                    table.popitem(last=False)
            for where, version in (told.get("tarballs") or {}).items():
                self.tarballs[where] = (found["ecosystem"], found["name"], version)
                self.tarballs.move_to_end(where)
            while len(self.tarballs) > PACKAGE_TARBALLS:
                self.tarballs.popitem(last=False)
            entry = self.known.pop(key, None) or {"versions": {}, "created": None, "missing": False, "told": set()}
            self.versions -= len(entry["versions"])
            if told["missing"]:
                entry["missing"] = not entry["versions"]
            else:
                entry["missing"] = False
                for version, when in told["versions"].items():
                    if when is not None or version not in entry["versions"]:
                        entry["versions"][version] = when
                if told["created"] is not None:
                    entry["created"] = told["created"] if entry["created"] is None else \
                        min(entry["created"], told["created"])
            self.known[key] = entry
            self.versions += len(entry["versions"])
            while len(self.known) > PACKAGE_NAMES or (self.versions > PACKAGE_VERSIONS and len(self.known) > 1):
                _, dropped = self.known.popitem(last=False)
                self.versions -= len(dropped["versions"])
            news = {}
            if entry["missing"] and "missing" not in entry["told"]:
                entry["told"].add("missing")
                news["missing"] = True
            days = self.days(entry["created"], now)
            if days is not None and days < self.new_name_days and "new" not in entry["told"]:
                entry["told"].add("new")
                news["new_name_days"] = days
        return news

    @staticmethod
    def days(when, now):
        """Whole days from WHEN to NOW (0 for a time ahead of this clock), or None."""
        return None if when is None else max(0, int((now - when) // 86400))

    def seen(self, ecosystem, name):
        """The proxy read a metadata answer for NAME in this run already."""
        with self.lock:
            return (ecosystem, name) in self.known

    def set_decided(self, decided):
        """The run's decisions per kind are now DECIDED ({CATEGORY: VALUE}): what passed under the old ones is judged
        again (a version that passed by "allow" is asked about once the human takes it back)."""
        decided = {key: value for key, value in decided.items() if key in DECIDE_OF_CHECK.values()}
        if decided != self.decided:
            self.decided = decided
            with self.lock:
                self.passed.clear()

    def decide(self, package, settings, decided=None):
        """(decision, check, reason, via) of SETTINGS for the facts in PACKAGE (verdict): "allow", or the strictest of
        what the checks that apply decide. DECIDED ({CATEGORY: VALUE}, the run's --decide): a finding that would be
        asked about passes ("allow") or is refused ("deny") without a question, a finding that is only recorded is
        refused by "deny"; a "deny" of the settings stays. VIA: [(category, value)] of the findings that outcome rests
        on when a decision of that kind made it ([] when the settings alone did)."""
        ecosystem, name, version = package["ecosystem"], package["name"], package.get("version")
        label = f"{ecosystem} {name}" + (f" {version}" if version else "")
        advisory = package.get("malicious")
        if advisory:
            listed = package.get("listed_as")
            label = f"{ecosystem} {listed[0]}" + (f" {listed[1]}" if listed[1] else "") if listed else label
            where = "Datadog's malicious-software-packages-dataset" if self.source(advisory) == "datadog" else \
                f"{advisory}, https://osv.dev/vulnerability/{advisory}"
            return settings["malicious"], "malicious", f"package guard: {label} is a known malicious package ({where})", []
        if package.get("allowed"):
            return "allow", None, None, []
        findings, age, limit = [], package.get("age_days"), settings["min_age_days"]
        if limit and age is not None and age < limit:
            findings.append((settings["min_age"], "min-age",
                             f"package guard: {label} was released {age} day{'' if age == 1 else 's'} ago (younger "
                             f"than {limit} days)"))
        if "new_name_days" in package:
            days = package["new_name_days"]
            findings.append((settings["new_names"], "new-name",
                             f"package guard: the package {ecosystem} {name} is only {days} "
                             f"day{'' if days == 1 else 's'} old (first released less than {self.new_name_days} days "
                             "ago): possibly a hallucinated or slopsquatted name"))
        if not findings:
            return "allow", None, None, []
        order = ("allow", *PACKAGE_DECISIONS)
        weighed = []  # (decision, check, reason, setting that decided it or None)
        for decision, check, reason in findings:
            category = DECIDE_OF_CHECK[check]
            setting = (decided or {}).get(category, "ask")
            if setting == "deny" and decision != "deny":
                decision, setting = "deny", (category, "deny")
            elif setting == "allow" and decision == "ask":
                decision, setting = "allow", (category, "allow")
            else:
                setting = None
            weighed.append((decision, check, reason, setting))
        # the strictest wins; where a decision of a kind and the settings are equally strict, the settings' is named
        decision, check, reason, setting = max(weighed, key=lambda item: (order.index(item[0]), item[3] is None))
        if decision == "allow":
            return "allow", check, reason, [item[3] for item in weighed if item[3]]
        texts = [reason] + [text.removeprefix("package guard: ") for item in weighed
                            for text in [item[2]] if item[1] != check and item[0] != "allow"]
        return decision, check, "; ".join(texts), [setting] if setting else []

    def verdict(self, found):
        """{"decision": "allow" | "report" | "ask" | "deny" | "block", "check", "reason", "package", "audit"} for
        the download FOUND. PACKAGE is what the record and the question show: {"ecosystem", "name", "version",
        "age_days" (None: the proxy saw no date for it), "malicious" (the advisory), "new_name_days", "allowed"}.
        AUDIT: what each audit ruleset's settings would decide beyond that ([{"would", "rule", "ruleset",
        "reason"}])."""
        ecosystem, name, version = found["ecosystem"], found["name"], found.get("version")
        key = (ecosystem, name, version)
        with self.lock:
            if key in self.passed:
                self.passed.move_to_end(key)
                return self.passed[key]
            entry = self.known.get((ecosystem, name))
            released = entry["versions"].get(version) if entry and version else None
            created = entry["created"] if entry else None
            if entry:
                self.known.move_to_end((ecosystem, name))
        now = self.clock()
        age, name_age = self.days(released, now), self.days(created, now)
        package = {"ecosystem": ecosystem, "name": name, "version": version, "age_days": age}
        advisory = self.malicious(ecosystem, name, version)
        others = list(found.get("also") or ())
        if ecosystem == "go" and not advisory:
            # The module proxy serves a module under other capitalisations of its path (review B4): the listed
            # module that differs by case alone is the one asked for.
            spelled = self.modules().get(name.lower())
            others = [*([(spelled, version)] if spelled and spelled != name else []), *others]
        if not advisory:  # the other packages the path could name (package_request's "also")
            for other, its in others:
                advisory = self.malicious(ecosystem, other, its)
                if advisory:
                    package["listed_as"] = [other, its]
                    break
        if advisory:
            package["malicious"], package["source"] = advisory, self.source(advisory)
        unchecked = self.unchecked(ecosystem)
        if unchecked:  # (said, never silent: the lists were not there to be searched)
            package["malicious_checked"], package["unchecked"] = False, unchecked
        if name_age is not None and name_age < self.new_name_days:
            package["new_name_days"] = name_age
        if (ecosystem, name, None) in self.allowed or (version and key in self.allowed):
            package["allowed"] = True
        decision, check, reason, via = self.decide(package, self.settings, self.decided)
        verdict = {"decision": decision, "check": check, "reason": reason, "package": package, "audit": []}
        if via:
            verdict["decided"] = [{"category": category, "setting": setting} for category, setting in via]
        order = ("allow", *PACKAGE_DECISIONS, "block")
        for source in self.audits:
            would, rule, why, _ = self.decide(package, source["settings"])
            if would != "allow" and order.index(would) > order.index(decision):
                verdict["audit"].append({"would": would, "rule": f"(packages {rule})", "ruleset": source["name"],
                                         "reason": why})
        if decision == "allow" and not verdict["audit"] and not via and (age is not None or package.get("allowed")):
            # Old enough stays old enough, and the lists do not change during a run: not judged again.
            with self.lock:
                self.passed[key] = verdict
                while len(self.passed) > 4096:
                    self.passed.popitem(last=False)
        return verdict

    def forget(self):
        """Drop the release dates kept (the memory guard's, under pressure): downloads are then judged by the
        malicious lists alone until their metadata passes again."""
        with self.lock:
            self.known.clear()
            self.passed.clear()
            self.tarballs.clear()  # (their downloads are then said as not judged, never silently)
            self.versions = 0

    def metadata_head(self, head, found, headers):
        """HEAD of the metadata request FOUND as it goes to the registry, so that the answer says release dates
        and the proxy can read it: npm's abbreviated document has none, so the full one is asked for (the same
        request, another Accept: nothing is looked up); an answer the proxy read no dates from yet is not asked for
        conditionally (a 304 says nothing); the encoding is one the standard library decodes."""
        if found["ecosystem"] == "npm" and self.full_metadata and \
                "vnd.npm.install-v1" in (header(headers, "accept") or "").lower():
            head = re.sub(rb"(?im)^accept[ \t]*:[^\r\n]*\r\n", b"", head)
            head = head[:-2] + b"Accept: application/json\r\n\r\n"
        if not self.seen(found["ecosystem"], found["name"]):
            head = re.sub(rb"(?im)^(?:if-none-match|if-modified-since)[ \t]*:[^\r\n]*\r\n", b"", head)
        offered = [token.split(";")[0].strip() for token in (header(headers, "accept-encoding") or "").lower().split(",")]
        if any(token not in ("gzip", "identity", "deflate", "") for token in offered):
            # br, zstd: asked for gzip instead where the client takes it, else for no encoding (every client does)
            head = re.sub(rb"(?im)^accept-encoding[ \t]*:[^\r\n]*\r\n", b"", head)
            head = head[:-2] + (b"Accept-Encoding: gzip\r\n\r\n" if "gzip" in offered
                                else b"Accept-Encoding: identity\r\n\r\n")
        return head

    @staticmethod
    def body(data, headers):
        """The metadata answer DATA decoded (gzip, deflate), or None when its encoding is one the standard library
        does not read or it unpacks to more than PACKAGE_UNPACKED_LIMIT."""
        encoding = (header(headers, "content-encoding") or "identity").strip().lower()
        if encoding in ("identity", ""):
            return data
        if encoding in ("gzip", "x-gzip", "deflate"):
            with contextlib.suppress(zlib.error):
                unpacker = zlib.decompressobj(47)
                unpacked = unpacker.decompress(data, PACKAGE_UNPACKED_LIMIT)
                return None if unpacker.unconsumed_tail else unpacked
        return None
